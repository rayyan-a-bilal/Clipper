"""M12 — one-job-at-a-time pipeline runner for the dashboard (spec m12-1…4).

The dashboard never executes a pipeline inside a request: minutes of
GPU/LLM work would freeze the event loop. Instead `RunQueue` runs jobs on a
single daemon thread, OFF the web stack, with the SAME executor the CLI uses
(exactly `worker.run_job` + the production `worker_stages` runner map — one
runner, one gate; `run_job` acquires `worker.lock` itself).

Policy (m12-2/3): at most ONE run in flight, at most ONE pending; any further
`enqueue` is rejected as `RunBusy` (→ 409 in the web lane). Unknown jobs are
rejected as `RunUnknownJob` BEFORE touching the queue (no ghost entries).
The thread opens its OWN sqlite connection per job (never a request's).
The thread is daemon — `clipper web` restarts kill in-flight runs (the job
is left `running`/`failed`; rerun works from either entry point — m12-7).

Injectable `run_fn(job_id, retry)` for tests (CPU-only, no pipeline).
"""

from __future__ import annotations

import logging
import queue as _queue
import threading
from collections.abc import Callable
from datetime import datetime

from clipper import worker
from clipper.config import Config
from clipper.db import Database, get_job

__all__ = [
    "RunBusy",
    "RunQueue",
    "RunUnknownJob",
    "default_run_fn",
]

log = logging.getLogger(__name__)


class RunBusy(Exception):
    """A run is already in flight (or pending) — one job at a time."""


class RunUnknownJob(Exception):
    """No `jobs` row for this job id (checked before the queue)."""


def default_run_fn(cfg: Config) -> Callable[[str, bool, str | None], None]:
    """m12-1: the EXACT CLI pipeline path (`worker.run_job` +
    `worker_stages.STAGE_RUNNERS`), with its own connection per run.

    2026-12-07: also wires the queue's STOP event (if one was requested)
    so the dashboard STOP button halts the run at the next stage boundary.

    CF-2 (D-CF-2-1/3, 2026-12-18): the THIRD argument is the stop-after
    knob (`None` = the full pipeline, unchanged); it rides straight into
    `worker.run_job(stop_after=...)`.
    """
    from clipper import worker_stages

    def run(job_id: str, retry: bool, stop_after: str | None = None) -> None:
        stop = _stop_evt  # the ONE persistent event (see FIX note above)
        conn = Database(cfg).get_connection()
        try:
            worker.run_job(
                job_id,
                cfg,
                conn,
                worker_stages.STAGE_RUNNERS,
                retry=retry,
                stop_event=stop,
                stop_after=stop_after,
            )
        finally:
            conn.close()

    return run


# --- 2026-12-07 STOP-RUN ----------------------------------------------------
# A single shared stop event. `RunQueue.request_stop()` sets it; the
# in-flight/pending `default_run_fn` captures it and hands it to
# `worker.run_job`, which raises `RunStopped` at the next stage boundary.
# `_loop` clears it when a run finishes so a fresh enqueue starts clean.
#
# 2026-12-08 FIX (user: "stop button does not stop it"): this event used
# to be created LAZILY by `_signal_stop()` — but `default_run_fn`'s run
# captures `_stop_evt` when the job STARTS, i.e. before any stop was ever
# requested, so the in-flight `worker.run_job` held `None` and never saw
# the event the STOP button created. The button was a silent no-op on any
# in-flight run. The event is now ONE persistent object for the process
# lifetime: `request_stop()` sets THIS event, runs poll THIS event.
_stop_evt = threading.Event()


def _signal_stop() -> None:
    _stop_evt.set()


def _reset_stop() -> None:
    _stop_evt.clear()


def reconcile_orphaned_runs(cfg: Config) -> list[str]:
    """2026-12-08 FIX (user: "falsely reported that a stage was running when
    nothing was actually running").

    A server restart (or a killed process) mid-run leaves the `jobs` row
    stranded in `running` forever: the job page then claims "pipeline
    running", the stepper pulses stages that run nothing, and STOP answers
    an honest no-op because no run is actually in flight.

    Called once at dashboard startup (`create_app`): when the worker lock
    is FREE — nobody is legitimately running the job (a CLI `clipper run`
    in another terminal HOLDS the lock) — every stranded `running` job is
    marked `failed` and its `running` stage rows are marked `failed` with
    an "interrupted" reason, so the UI offers RE-RUN instead of lying.
    Returns the job ids that were reconciled.
    """
    if worker.worker_lock_held(cfg):
        return []
    conn = Database(cfg).get_connection()
    stranded: list[str] = []
    try:
        rows = conn.execute(
            "SELECT job_id FROM jobs WHERE state = 'running'"
        ).fetchall()
        for row in rows:
            job_id = str(row[0])
            # P5b: in multi-job mode the GLOBAL worker.lock is free even
            # while a CLI/dashboard run is in flight — each live run holds
            # its PER-JOB lock instead. Never reconcile a job whose lock
            # is held: it is legitimately running right now.
            if worker.job_lock_held(cfg, job_id):
                continue
            stranded.append(job_id)
            conn.execute(
                "UPDATE stages SET state = 'failed', "
                "error = 'interrupted — the dashboard restarted mid-run; "
                "RE-RUN resumes where it left off' "
                "WHERE job_id = ? AND state = 'running'",
                (job_id,),
            )
            conn.execute(
                "UPDATE jobs SET state = 'failed', updated_at = ? "
                "WHERE job_id = ?",
                (datetime.now().isoformat(), job_id),
            )
        if stranded:
            conn.commit()
    finally:
        conn.close()
    return stranded


def _job_exists(cfg: Config, job_id: str) -> bool:
    conn = Database(cfg).get_connection()
    try:
        return get_job(conn, job_id) is not None
    finally:
        conn.close()


class RunQueue:
    """Daemon consumer threads over a bounded FIFO (m12-2, P5b).

    `run_fn(job_id, retry)` executes the job; the default is
    `default_run_fn(cfg)` (the CLI pipeline path).

    max_concurrent=1 (the M12 contract, and the DEFAULT here): while a
    run is in flight OR pending, `enqueue` raises `RunBusy` — no silent
    stacking (m12-2).

    max_concurrent=N>1 (P5b, multigpu-2026-12-10 §3): N worker threads
    pull jobs off the queue; `enqueue` is rejected only when the pending
    queue is FULL or the job is already in flight/pending. The GPU0
    compute serialization lives in `worker.run_job` (gpu0.lock), not here —
    the queue happily overlaps two pipelines; run_job schedules them.
    `wait_done`/`stop` are for tests and clean shutdown.
    """

    def __init__(
        self,
        cfg: Config,
        run_fn: Callable[[str, bool, str | None], None] | None = None,
        max_concurrent: int = 1,
    ) -> None:
        self.cfg = cfg
        self.run_fn = run_fn if run_fn is not None else default_run_fn(cfg)
        self._max = max(1, int(max_concurrent))
        self._q: _queue.Queue[tuple[str, bool, str | None]] = _queue.Queue(
            maxsize=max(1, self._max)
        )
        self._state_lock = threading.Lock()
        self._active = False  # kept for the max==1 contract/tests
        self._active_count = 0
        self._inflight: set[str] = set()
        # C1/P5c (D-C1-1): `_inflight` is enqueued (running + pending);
        # `_running` narrows it to the jobs a worker thread actually pulled.
        self._running: set[str] = set()
        self._stop = threading.Event()
        self._thread = threading.Thread(
            target=self._loop, name="clipper-runq", daemon=True
        )
        self._thread.start()
        for slot in range(1, self._max):
            w = threading.Thread(
                target=self._loop, name=f"clipper-runq-{slot}", daemon=True
            )
            w.start()

    # -- API ---------------------------------------------------------------

    def enqueue(
        self, job_id: str, retry: bool = False, stop_after: str | None = None
    ) -> None:
        """Register one run. Raises `RunUnknownJob` / `RunBusy`.

        CF-2 (D-CF-2-3, 2026-12-18): `stop_after` ends the run after the
        named coarse stage ("transcript-only" runs); a bad knob is a
        caller error — `ValueError` BEFORE any queue mutation (no ghost
        entry, the queue stays idle).
        """
        if stop_after is not None:
            from clipper.worker_plan import ALL_STAGE_SPECS

            valid = sorted({spec.name for spec in ALL_STAGE_SPECS})
            if stop_after not in valid:
                raise ValueError(
                    f"unknown stop_after stage {stop_after!r}; "
                    f"expected one of {valid}"
                )
        if not _job_exists(self.cfg, job_id):
            raise RunUnknownJob(
                f"unknown job {job_id!r} (no jobs row in the database)"
            )
        with self._state_lock:
            if self._max == 1:
                if self._active_count or not self._q.empty():
                    raise RunBusy(
                        "a pipeline run is already in progress — one job "
                        "at a time"
                    )
            elif job_id in self._inflight or self._q.full():
                raise RunBusy(
                    f"the run queue is full ({self._max} concurrent runs + "
                    f"{self._q.maxsize} pending) — wait for a slot"
                    if job_id not in self._inflight
                    else f"job {job_id!r} is already running or pending"
                )
            self._inflight.add(job_id)
            self._q.put_nowait((job_id, retry, stop_after))

    def is_busy(self) -> bool:
        with self._state_lock:
            return self._active_count > 0 or not self._q.empty()

    def snapshot(self) -> dict:
        """C1/P5c (multigpu card D-C1-1, 2026-12-12): the ONE queue-state
        contract the dashboard renders — `{slots, running, pending, busy}`.

        `running` = jobs a worker thread pulled (in flight); `pending` =
        enqueued but not yet started (the DB `jobs.state` cannot express
        that distinction — "queued" is also the never-enqueued state).
        Idle is zero-is-valid: empty lists + `busy: False`, never an
        error. Pure data under the state lock — no side effects, safe to
        call from a request thread on every poll.
        """
        with self._state_lock:
            return {
                "slots": self._max,
                "running": sorted(self._running),
                "pending": sorted(self._inflight - self._running),
                "busy": self._active_count > 0 or not self._q.empty(),
            }

    def wait_done(self, timeout: float = 10.0) -> bool:
        """True when the queue is empty and no run is in flight."""
        import time

        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if not self.is_busy():
                return True
            time.sleep(0.02)
        return not self.is_busy()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        self._thread.join(timeout)

    def request_stop(self) -> bool:
        """2026-12-07: ask the in-flight/pending run to STOP.

        Returns True if a run was active/pending (stop signalled), else
        False (queue idle, nothing to stop — no-op). The signal is only
        observed at STAGE BOUNDARIES (the in-flight stage finishes first)
        and the job is then marked failed with a 'stopped by user' reason;
        RE-RUN resumes where it left off.
        """
        if not self.is_busy():
            return False
        _signal_stop()
        log.warning("runq: STOP requested — halting at the next stage boundary")
        return True

    # -- worker thread ------------------------------------------------------

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                job_id, retry, stop_after = self._q.get(timeout=0.25)
            except _queue.Empty:
                continue
            with self._state_lock:
                self._active = True
                self._active_count += 1
                self._running.add(job_id)
            try:
                log.info(
                    "runq: starting job %s (retry=%s, stop_after=%s)",
                    job_id,
                    retry,
                    stop_after,
                )
                self.run_fn(job_id, retry, stop_after)
                log.info("runq: finished job %s", job_id)
            except Exception as e:  # noqa: BLE001 — clean per-job failure
                log.warning("runq: job %s failed: %s", job_id, e)
            finally:
                with self._state_lock:
                    self._active_count -= 1
                    if self._active_count <= 0:
                        self._active = False
                    self._running.discard(job_id)
                    self._inflight.discard(job_id)
                    idle = self._active_count <= 0 and self._q.empty()
                self._q.task_done()
                if idle:
                    # only the LAST run clears the shared stop event —
                    # a concurrent run must still see the STOP request.
                    _reset_stop()
