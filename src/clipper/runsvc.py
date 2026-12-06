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


def default_run_fn(cfg: Config) -> Callable[[str, bool], None]:
    """m12-1: the EXACT CLI pipeline path (`worker.run_job` +
    `worker_stages.STAGE_RUNNERS`), with its own connection per run.

    2026-12-07: also wires the queue's STOP event (if one was requested)
    so the dashboard STOP button halts the run at the next stage boundary.
    """
    from clipper import worker_stages

    def run(job_id: str, retry: bool) -> None:
        stop = _stop_evt  # capture the shared event (may be None = no stop)
        conn = Database(cfg).get_connection()
        try:
            worker.run_job(
                job_id,
                cfg,
                conn,
                worker_stages.STAGE_RUNNERS,
                retry=retry,
                stop_event=stop,
            )
        finally:
            conn.close()

    return run


# --- 2026-12-07 STOP-RUN ----------------------------------------------------
# A single shared stop event. `RunQueue.request_stop()` sets it; the
# in-flight/pending `default_run_fn` captures it and hands it to
# `worker.run_job`, which raises `RunStopped` at the next stage boundary.
# `_loop` clears it when a run finishes so a fresh enqueue starts clean.
_stop_evt: threading.Event | None = None


def _signal_stop() -> None:
    global _stop_evt
    if _stop_evt is None:
        _stop_evt = threading.Event()
    _stop_evt.set()


def _reset_stop() -> None:
    global _stop_evt
    if _stop_evt is not None:
        _stop_evt.clear()


def _job_exists(cfg: Config, job_id: str) -> bool:
    conn = Database(cfg).get_connection()
    try:
        return get_job(conn, job_id) is not None
    finally:
        conn.close()


class RunQueue:
    """One daemon consumer thread over a bounded FIFO (m12-2).

    `run_fn(job_id, retry)` executes the job; the default is
    `default_run_fn(cfg)` (the CLI pipeline path). While a run is in flight
    OR the queue is non-empty, `enqueue` raises `RunBusy` — no silent
    stacking (m12-2). `wait_done`/`stop` are for tests and clean shutdown.
    """

    def __init__(
        self,
        cfg: Config,
        run_fn: Callable[[str, bool], None] | None = None,
    ) -> None:
        self.cfg = cfg
        self.run_fn = run_fn if run_fn is not None else default_run_fn(cfg)
        self._q: _queue.Queue[tuple[str, bool]] = _queue.Queue(maxsize=1)
        self._state_lock = threading.Lock()
        self._active = False
        self._stop = threading.Event()
        self._thread = threading.Thread(
            target=self._loop, name="clipper-runq", daemon=True
        )
        self._thread.start()

    # -- API ---------------------------------------------------------------

    def enqueue(self, job_id: str, retry: bool = False) -> None:
        """Register one run. Raises `RunUnknownJob` / `RunBusy`."""
        if not _job_exists(self.cfg, job_id):
            raise RunUnknownJob(
                f"unknown job {job_id!r} (no jobs row in the database)"
            )
        with self._state_lock:
            if self._active or not self._q.empty():
                raise RunBusy(
                    "a pipeline run is already in progress — one job at a time"
                )
            self._q.put_nowait((job_id, retry))

    def is_busy(self) -> bool:
        with self._state_lock:
            return self._active or not self._q.empty()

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
                job_id, retry = self._q.get(timeout=0.25)
            except _queue.Empty:
                continue
            with self._state_lock:
                self._active = True
            try:
                log.info("runq: starting job %s (retry=%s)", job_id, retry)
                self.run_fn(job_id, retry)
                log.info("runq: finished job %s", job_id)
            except Exception as e:  # noqa: BLE001 — clean per-job failure
                log.warning("runq: job %s failed: %s", job_id, e)
            finally:
                with self._state_lock:
                    self._active = False
                self._q.task_done()
                _reset_stop()  # next enqueue starts with a clean stop event
