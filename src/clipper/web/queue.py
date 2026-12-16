"""Q6 — durable background-task queue lane (docs/spec/cards/quickclip-
2026-12-09.md).

USER ASK (verbatim): "i wanted the dashboard to be robust if we are
trying to do multiple things as once such as delete a clip or render
something or start downloading a yt video and rerendering something
else, everything should be able to run either need a queue system or
something else."

WHY THIS EXISTS (evidence, 2026-12-09 audit):
- ``POST /jobs/new`` ran ``sources.download_and_ingest`` INSIDE an
  ``async def`` request handler — a minutes-long yt-dlp download that
  (a) hangs the browser request, (b) BLOCKS THE EVENT LOOP (sync call in
  async def), freezing every poller on every open page, and (c) dies on
  any server restart. Same shape for ``POST /clips/{id}/rerender``.
- Both also 409'd whenever ``worker.lock`` was held (e.g. by a pipeline
  RUN) — the user could not even ASK for work while something else ran.

WHAT CHANGED: heavy operations are ENQUEUED into the durable ``tasks``
table (db migration v8) and answered instantly with a redirect + flash.
A single supervisor THREAD (one task at a time — GPU safety: exactly one
heavy thing ever touches the machine, the same invariant worker.lock
enforced, now enforced by construction) executes them off the event
loop. Tasks that need ``worker.lock`` WAIT for it inside the task
instead of failing, so "start a download and rerender something else"
queues instead of 409-ing. Pipeline runs (RUN/RERUN/RE-SELECT) keep
using the existing M12 RunQueue (it owns the STOP semantics); the tray
shows both because running jobs are visible via their own state.

DURABILITY: queued tasks survive a web restart (they live in sqlite);
tasks left 'running' by a dead server are reconciled to 'failed' at
startup (``reconcile_orphaned_tasks``) — never silently re-run.

UI-RETIREMENT T1b (card ui-retirement-2026-12-12): the classic
``POST /tasks/{id}/cancel`` route is DELETED — the SPA cancels through
the ``/api/ui/tasks/{id}/cancel`` JSON mirror, which calls the SAME
``cancel_queued`` half below (G5). What survives: the queue SUPERVISOR
thread + runners, ``cancel_queued`` + ``CANCELLED_MSG``, and the
orphan reconcile. The supervisor is created in ``create_app`` (it must
start after the reconcile); this lane file no longer registers routes.
"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from clipper.config import Config
from clipper.db import Database
from clipper.worker import worker_lock_held

__all__ = [
    "TaskAlreadyQueued",
    "TaskQueue",
    "reconcile_orphaned_tasks",
]

#: Supervisor poll cadence when the queue is empty (seconds).
POLL_SECONDS = 1.0
#: Cadence for waiting on a free worker.lock inside a task (seconds).
LOCK_WAIT_SECONDS = 5.0

#: Kinds that dedupe per clip (submitting twice is a 409, not a duplicate).
_DEDUPED_PER_CLIP = frozenset({"rerender"})

#: Tray progress note for a NO-OP rerender (m9-5: empty dirty set +
#: final.mp4 present). Without it a no-op is a bare "done" — the
#: 2026-12-10 trim incident: the operator re-rendered after a refused
#: trim, saw "done", and concluded the re-render "does nothing".
NOOP_NOTE = "no changes — nothing to re-render"

#: UI-retirement T1mirror (gap G5): the ONE success message the
#: ``/api/ui/tasks/{id}/cancel`` mirror emits (the classic wrapper died
#: in T1b).
CANCELLED_MSG = "task cancelled"


class TaskAlreadyQueued(Exception):
    """A task of this kind is ALREADY queued for this target (route → 409)."""


# --------------------------------------------------------------------- runners
# Each runner: (task_row, cfg, conn) -> result. They run ON THE SUPERVISOR
# THREAD with their own sqlite connection — never a request's. Anything
# GPU/footage-heavy takes worker.lock INSIDE the task (rerender_clip and
# download_and_ingest both acquire it themselves; we first WAIT for the
# lock instead of letting the typed WorkerError fail the task).


def _wait_for_worker(stop: threading.Event, cfg: Config) -> None:
    """Block until worker.lock is free (or the queue is stopping).

    Queued tasks WAIT their turn — that is the whole Q6 promise. The
    service called next acquires the lock itself; a microscopic race
    window (lock taken between check and acquire) surfaces as the typed
    WorkerError → the task fails with a concrete, retryable message.
    """
    while worker_lock_held(cfg) and not stop.is_set():
        time.sleep(LOCK_WAIT_SECONDS)


def _run_download(task: dict[str, Any], cfg: Config, conn) -> str:
    """yt-dlp download + M1 ingest (the M11 service, unchanged)."""
    from clipper import sources as source_svc

    payload = json.loads(task["payload"])
    _wait_for_worker(_STOP_EVENT_FOR[task["id"]], cfg)

    # Q6: live progress — yt-dlp's whole-percent hook lands in the task
    # row and the polled tray shows "running · 42%". A failing progress
    # write must never sink the download itself.
    db = Database(cfg)

    def _progress(pct: int) -> None:
        try:
            db.update_task_progress(task["id"], f"{pct}%")
        except Exception:
            pass

    job_id = source_svc.download_and_ingest(
        cfg,
        payload["url"],
        client=payload.get("client", ""),
        niche=payload.get("niche", ""),
        mode=payload.get("mode", "smart"),
        captions=bool(payload.get("captions", True)),
        format=payload.get("format", "tiktok"),
        progress=_progress,
    )
    # O2 (opus-intake): surface the created job on the task row — the
    # tasks envelope already ships job_id, and the SPA intake watcher
    # (NewJobForm) navigates to the studio the moment the job lands.
    db.set_task_job(task["id"], job_id)
    return job_id


def _run_upload(task: dict[str, Any], cfg: Config, conn) -> str:
    """S3U — M1 ingest of a staged upload (the upload lane's half).

    The multipart route already spooled + validated the file; this only
    hands it to `sources.upload_and_ingest` (worker.lock inside). On
    failure the staged file is REMOVED — a failed ingest must never
    orphan gigabytes under the sources root.
    """
    from clipper import sources as source_svc

    payload = json.loads(task["payload"])
    _wait_for_worker(_STOP_EVENT_FOR[task["id"]], cfg)
    db = Database(cfg)
    try:
        job_id = source_svc.upload_and_ingest(
            cfg,
            payload["path"],
            client=payload.get("client", ""),
            niche=payload.get("niche", ""),
            mode=payload.get("mode", "smart"),
            captions=bool(payload.get("captions", True)),
            format=payload.get("format", "tiktok"),
        )
    except Exception:
        try:
            Path(payload["path"]).unlink(missing_ok=True)
        except OSError:
            pass
        raise
    # O2 (opus-intake): same surfacing as the download lane — the watcher
    # works for BOTH intake kinds.
    db.set_task_job(task["id"], job_id)
    return job_id


def _run_rerender(task: dict[str, Any], cfg: Config, conn) -> dict:
    """One clip re-render with dirty-set invalidation (the M9e service)."""
    from clipper import rerender

    payload = json.loads(task["payload"])
    _wait_for_worker(_STOP_EVENT_FOR[task["id"]], cfg)
    return rerender.rerender_clip(
        task["clip_id"], cfg, conn,
        relayout=bool(payload.get("relayout", False)),
        cpu_render=bool(payload.get("cpu_render", False)),
    )


def _run_source_import(task: dict[str, Any], cfg: Config, conn) -> dict:
    """SX-1 — download a URL into the VAULT (no job; D-SX1-2). The vault
    service takes worker.lock itself (D-SX1-8); we first WAIT for it
    (the Q6 discipline). A file that fails the hard probe is removed by
    the vault service itself (D-SX1-3)."""
    from clipper import vault

    payload = json.loads(task["payload"])
    _wait_for_worker(_STOP_EVENT_FOR[task["id"]], cfg)
    db = Database(cfg)

    def _progress(pct: int) -> None:
        try:
            db.update_task_progress(task["id"], f"{pct}%")
        except Exception:
            pass

    return vault.import_url_to_vault(
        cfg, payload["url"], progress=_progress
    )


def _run_source_upload(task: dict[str, Any], cfg: Config, conn) -> dict:
    """SX-1 — probe + index an already-spooled upload into the VAULT
    (no job; no worker lock — D-SX1-8). On failure the staged file is
    REMOVED (same anti-orphan discipline as `_run_upload`)."""
    from clipper import vault

    payload = json.loads(task["payload"])
    try:
        return vault.import_staged_to_vault(
            cfg, payload["path"], title=payload.get("title", "")
        )
    except Exception:
        try:
            Path(payload["path"]).unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _run_source_job(task: dict[str, Any], cfg: Config, conn) -> str:
    """SX-2 (D-SX2-2) — a vault source becomes a PROJECT. Waits for the
    worker lock (Q6 discipline), then the ONE service half
    (`vault.start_project_from_source` — validation early, the existing
    `upload_and_ingest` lock/ingest copy inside). O2 handoff: the
    created job id lands on the task row for the studio watcher.
    The source file is NEVER touched on failure (it is a vault asset)."""
    from clipper import vault

    payload = json.loads(task["payload"])
    _wait_for_worker(_STOP_EVENT_FOR[task["id"]], cfg)
    db = Database(cfg)
    job_id = vault.start_project_from_source(
        cfg,
        payload["source_id"],
        client=payload.get("client", ""),
        niche=payload.get("niche", ""),
        mode=payload.get("mode", "smart"),
        captions=bool(payload.get("captions", True)),
        format=payload.get("format", "tiktok"),
    )
    db.set_task_job(task["id"], job_id)
    return job_id


def _run_bulk_delete(task: dict[str, Any], cfg: Config, conn) -> dict:
    """SX-4 (D-SX4-1) — one bulk deletion selection. Waits for the
    worker lock (Q6 discipline), then the ONE service half
    (`bulkdelete.run_bulk_delete` — EXISTING deletion semantics reused
    ONE-for-ONE). Per-item progress rides the task row; a failing
    progress write never sinks the work."""
    from clipper import bulkdelete

    payload = json.loads(task["payload"])
    _wait_for_worker(_STOP_EVENT_FOR[task["id"]], cfg)
    db = Database(cfg)

    def _progress(done: int, total: int) -> None:
        try:
            db.update_task_progress(task["id"], f"{done}/{total}")
        except Exception:
            pass

    return bulkdelete.run_bulk_delete(
        cfg, payload["target"], payload["ids"], progress=_progress
    )


#: The live supervisor's stop event, keyed by task id — the runners need
#: it to abort lock-waits on shutdown without threading it through the
#: registry (keeps `default_runners()` a plain dict for test injection).
_STOP_EVENT_FOR: dict[str, threading.Event] = {}


def default_runners() -> dict[str, Callable]:
    return {
        "download": _run_download,
        "rerender": _run_rerender,
        "upload": _run_upload,
        "source_import": _run_source_import,
        "source_upload": _run_source_upload,
        "source_job": _run_source_job,
        "bulk_delete": _run_bulk_delete,
    }


# -------------------------------------------------------------------- queue


class TaskQueue:
    """Single-threaded supervisor over the durable ``tasks`` table.

    ONE task at a time, always — that is deliberate (GPU safety), not a
    limitation to lift later. ``submit`` is pure DB work and safe to call
    from any request handler; the supervisor picks the task up within
    ``POLL_SECONDS``.
    """

    def __init__(
        self,
        cfg: Config,
        *,
        db: Database | None = None,
        runners: dict[str, Callable] | None = None,
        autostart: bool = True,
    ):
        self.cfg = cfg
        self.db = db or Database(cfg)
        self.runners: dict[str, Callable] = dict(
            runners if runners is not None else default_runners()
        )
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread: threading.Thread | None = None
        if autostart:
            self.start()

    # -- lifecycle --------------------------------------------------------
    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(
            target=self._loop, name="clipper-tasks", daemon=True
        )
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        """Signal shutdown; a task mid-flight runs to completion (killing
        ffmpeg mid-write is worse than a slow shutdown)."""
        self._stop.set()
        self._wake.set()
        if self._thread is not None:
            self._thread.join(timeout)
            self._thread = None

    @property
    def stopping(self) -> bool:
        return self._stop.is_set()

    # -- submitting ---------------------------------------------------------
    def submit(
        self,
        kind: str,
        payload: dict[str, Any],
        *,
        label: str = "",
        job_id: str | None = None,
        clip_id: str | None = None,
    ) -> str:
        """Enqueue a task; returns the task id. Raises TaskAlreadyQueued
        when a deduped kind is already queued for the same clip."""
        if kind in _DEDUPED_PER_CLIP and self.db.has_queued_task(
            kind, clip_id=clip_id
        ):
            raise TaskAlreadyQueued(
                f"a {kind} task for clip {clip_id!r} is already queued"
            )
        return self.db.create_task(
            kind, payload, label=label, job_id=job_id, clip_id=clip_id
        )

    # -- execution ------------------------------------------------------------
    def run_pending(self) -> bool:
        """Claim + run ONE task (the supervisor body, public for tests and
        manual draining). Returns False when nothing was queued."""
        task = self.db.claim_next_task()
        if task is None:
            return False
        _STOP_EVENT_FOR[task["id"]] = self._stop
        try:
            self._execute(task)
        finally:
            _STOP_EVENT_FOR.pop(task["id"], None)
        return True

    def _execute(self, task: dict[str, Any]) -> None:
        task_id = task["id"]
        kind = task["kind"]
        runner = self.runners.get(kind)
        if runner is None:
            self.db.finish_task(
                task_id, "failed", error=f"unknown task kind {kind!r}"
            )
            return
        conn = self.db.get_connection()
        try:
            result = runner(task, self.cfg, conn)
            if isinstance(result, dict) and result.get("no_op"):
                # A no-op rerender is work-shaped silence — surface it in
                # the tray instead of a bare "done" (2026-12-10 lane).
                self.db.update_task_progress(task_id, NOOP_NOTE)
            if isinstance(result, dict) and "summary" in result:
                # SX-4 (D-SX4-1): the bulk-delete summary IS the task's
                # human truth — progress carries the sentence the SPA
                # toasts verbatim, error carries the joined per-item
                # verbatims for the dock row. Partial success is `done`
                # (the summary says "· M failed"); NOTHING deleted is
                # `failed`.
                self.db.update_task_progress(task_id, str(result["summary"]))
                joined = "; ".join(str(e) for e in result.get("errors", []))
                self.db.finish_task(
                    task_id,
                    "done" if result["deleted"] else "failed",
                    error=joined or None,
                )
                return
            self.db.finish_task(task_id, "done")
        except Exception as exc:  # the task fails; the supervisor lives on
            self.db.finish_task(task_id, "failed", error=str(exc) or repr(exc))
        finally:
            conn.close()

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                if not self.run_pending():
                    self._wake.clear()
                    self._wake.wait(POLL_SECONDS)
            except Exception:
                # The supervisor must NEVER die on a bookkeeping error —
                # a dead queue is worse than one lost wake-up.
                time.sleep(POLL_SECONDS)


def reconcile_orphaned_tasks(cfg: Config) -> int:
    """Startup entry point (create_app): tasks stranded 'running' by a
    previous shutdown become 'failed' with a concrete reason."""
    return Database(cfg).reconcile_orphaned_tasks()


# --------------------------------------------------------------------- routes


def cancel_queued(db: Database, task_id: str) -> tuple[int, str]:
    """G5 shared half: cancel a QUEUED task.

    Returns ``(status, message)`` — 200 cancelled / 404 unknown / 409
    not-queued. The ``/api/ui`` JSON mirror maps the SAME pair (one copy
    of the rules + the texts; the classic flash wrapper died in T1b)."""
    task = db.get_task(task_id)
    if task is None:
        return 404, f"unknown task {task_id!r}"
    if task["status"] != "queued":
        return (
            409,
            f"task is {task['status']} — only queued tasks can be "
            "cancelled",
        )
    db.cancel_task(task_id)
    return 200, CANCELLED_MSG

