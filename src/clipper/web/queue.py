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

HTMX contract (same family as M9g/M10d/M11):
    success        → 200 + HX-Redirect (page navigates; the Activity
                     tray on the target page shows the queued task)
    validation     → 422 + HX-Retarget: #flash
    already queued → 409 + HX-Retarget: #flash (dedupe per clip)
    unknown task   → 404 + HX-Retarget: #flash (cancel route)

The tray partial (``GET /partials/tasks``) is signature-gated
(``data-sig``) so livepoll's beforeSwap gate cancels no-op swaps and the
cancel button is never destroyed while idle.
"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse

from clipper.config import Config
from clipper.db import Database
from clipper.worker import worker_lock_held

__all__ = [
    "TaskAlreadyQueued",
    "TaskQueue",
    "register",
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

    return source_svc.download_and_ingest(
        cfg,
        payload["url"],
        client=payload.get("client", ""),
        niche=payload.get("niche", ""),
        mode=payload.get("mode", "smart"),
        captions=bool(payload.get("captions", True)),
        format=payload.get("format", "tiktok"),
        progress=_progress,
    )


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
    try:
        return source_svc.upload_and_ingest(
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


#: The live supervisor's stop event, keyed by task id — the runners need
#: it to abort lock-waits on shutdown without threading it through the
#: registry (keeps `default_runners()` a plain dict for test injection).
_STOP_EVENT_FOR: dict[str, threading.Event] = {}


def default_runners() -> dict[str, Callable]:
    return {
        "download": _run_download,
        "rerender": _run_rerender,
        "upload": _run_upload,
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


def _err(message: str, status: int) -> HTMLResponse:
    text = message.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return HTMLResponse(
        f"<p class=\"flash-err\">{text}</p>",
        status_code=status,
        headers={"HX-Retarget": "#flash"},
    )


def _register_tray(app: FastAPI) -> None:
    """The Activity tray partial — polled by base.html on every page."""

    @app.get("/partials/tasks", include_in_schema=False)
    def tasks_partial(request: Request):
        db: Database = app.state.db
        active = db.list_tasks(statuses=("queued", "running"), limit=20)
        recent = db.list_tasks(
            statuses=("done", "failed", "cancelled"), limit=5
        )
        tasks = active + recent
        # Signature = (id, status, progress) triples ONLY — stable while
        # nothing changes, so livepoll's data-sig gate cancels the idle
        # swap and the cancel button is never destroyed underneath a
        # click. Progress IS in the signature: a download advancing
        # 42%→43% must swap the row (that is the point of the tray).
        # PLAIN TEXT, NOT JSON: Jinja would escape the quotes to &#34;
        # and livepoll's regex compares RAW response text — the gate
        # would never match and every poll would swap (found by the
        # Q6 CDP check, 2026-12-09).
        sig = ";".join(
            f"{t['id']}:{t['status']}:{t.get('progress') or ''}"
            for t in tasks
        )
        return app.state.templates.TemplateResponse(
            request=request,
            name="partials/tasktray.html",
            context={"tasks": tasks, "sig": sig, "has_active": bool(active)},
            headers={"HX-Retarget": "#tasktray"},
        )


def register(app: FastAPI) -> None:
    """Wire the Q6 task-queue routes (GET partial + cancel POST).

    The queue SUPERVISOR itself is created in ``create_app`` (it must
    start after the orphan reconcile); this lane only registers routes.
    """

    @app.post("/tasks/{task_id}/cancel", include_in_schema=False)
    def cancel_task_route(request: Request, task_id: str):
        """Cancel a QUEUED task. A running task answers 409 (never kill
        mid-ffmpeg by click); an unknown id answers 404."""
        db: Database = app.state.db
        task = db.get_task(task_id)
        if task is None:
            return _err(f"unknown task {task_id!r}", 404)
        if task["status"] != "queued":
            return _err(
                f"task is {task['status']} — only queued tasks can be "
                "cancelled",
                409,
            )
        db.cancel_task(task_id)
        text = "task cancelled"
        esc = text.replace("&", "&amp;").replace("<", "&lt;").replace(
            ">", "&gt;"
        )
        return HTMLResponse(
            f"<p class=\"flash-ok\">{esc}</p>",
            status_code=200,
            headers={"HX-Retarget": "#flash"},
        )

    _register_tray(app)
