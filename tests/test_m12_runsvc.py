"""M12 — dashboard run lane: `runsvc` service (thread + queue) tests.

CPU-only: fake `run_fn` (records thread id + retry flag), real `RunQueue`
threads, temp dirs/DB, zero pipeline, zero GPU, zero network. Spec:
`docs/spec/m12.md` (m12-1…m12-4, m12-7).

Settled service API (tested here, built green next):
  runsvc.RunBusy / runsvc.RunUnknownJob
  runsvc.RunQueue(cfg, run_fn=None)      # run_fn: (job_id, retry) -> None
  q.enqueue(job_id, retry=False)         # raises before touching the queue
  q.is_busy() -> bool
  q.wait_done(timeout) -> bool           # True when idle + queue empty
  q.stop(timeout)                        # join the consumer thread
  runsvc.default_run_fn                  # wraps worker.run_job + prod runners
"""


import inspect
import threading
from pathlib import Path

import pytest

from clipper import runsvc
from clipper.config import Config, PathsConfig
from clipper.db import Database, get_job, set_job_state

JOB = "job-m12-svc"

pytestmark = [pytest.mark.cpu_only]


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)
    THREADS["caller"] = threading.get_ident()


THREADS: dict[str, int] = {}


def _cfg(tmp_path: Path) -> Config:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    return Config(
        paths=PathsConfig(data_dir=str(data_dir)),
        devices={"vision": "cpu"},
    )


def _make_job(cfg: Config, job_id: str = JOB, state: str = "queued") -> None:
    db = Database(cfg)
    db.create_job(job_id, "/tmp/m12-fake.mp4", "Acme", "talks")
    conn = db.get_connection()
    try:
        if state != "queued":
            set_job_state(conn, job_id, state)
            conn.commit()
    finally:
        conn.close()


def _state(cfg: Config, job_id: str) -> str | None:
    conn = Database(cfg).get_connection()
    try:
        r = get_job(conn, job_id)
        return None if r is None else r["state"]
    finally:
        conn.close()


class _FakeRun:
    """(job_id, retry) -> None. Records identity, moves running → awaiting_qc."""

    def __init__(self, hold: threading.Event | None = None) -> None:
        self.hold = hold
        self.started = threading.Event()
        self.calls: list[tuple[str, bool, int]] = []
        self.cfg: Config | None = None

    def bind(self, cfg: Config) -> "_FakeRun":
        self.cfg = cfg
        return self

    def __call__(self, job_id: str, retry: bool, stop_after: str | None = None) -> None:
        assert self.cfg is not None
        self.calls.append((job_id, retry, threading.get_ident()))
        if self.hold is not None:
            self.started.set()
            self.hold.wait(5.0)
        conn = Database(self.cfg).get_connection()
        try:
            set_job_state(conn, job_id, "running")
            conn.commit()
            set_job_state(conn, job_id, "awaiting_qc")
            conn.commit()
        finally:
            conn.close()


def test_enqueue_runs_off_the_calling_thread_and_transitions_state(tmp_path):
    cfg = _cfg(tmp_path)
    _make_job(cfg)
    fake = _FakeRun().bind(cfg)
    q = runsvc.RunQueue(cfg, run_fn=fake)
    caller = threading.get_ident()
    try:
        q.enqueue(JOB)
        assert q.is_busy()
        assert q.wait_done(timeout=10.0) is True
        assert [(j, r) for (j, r, _t) in fake.calls] == [(JOB, False)]
        assert fake.calls[0][2] != caller
        assert _state(cfg, JOB) == "awaiting_qc"
    finally:
        q.stop()


def test_busy_while_a_run_is_in_flight(tmp_path):
    cfg = _cfg(tmp_path)
    _make_job(cfg, JOB)
    _make_job(cfg, "job-m12-b")
    release = threading.Event()
    fake = _FakeRun(hold=release).bind(cfg)
    q = runsvc.RunQueue(cfg, run_fn=fake)
    try:
        q.enqueue(JOB)
        assert fake.started.wait(5.0)
        with pytest.raises(runsvc.RunBusy):
            q.enqueue("job-m12-b")
        release.set()
        assert q.wait_done(timeout=10.0) is True
        assert _state(cfg, "job-m12-b") == "queued"  # never started
    finally:
        q.stop()


def test_enqueue_unknown_job_rejected_before_any_run(tmp_path):
    cfg = _cfg(tmp_path)
    fake = _FakeRun().bind(cfg)
    q = runsvc.RunQueue(cfg, run_fn=fake)
    try:
        with pytest.raises(runsvc.RunUnknownJob):
            q.enqueue("no-such-job")
        assert not q.is_busy()
        assert fake.calls == []
    finally:
        q.stop()


def test_rerun_passes_retry_flag(tmp_path):
    cfg = _cfg(tmp_path)
    _make_job(cfg, state="failed")
    fake = _FakeRun().bind(cfg)
    q = runsvc.RunQueue(cfg, run_fn=fake)
    try:
        q.enqueue(JOB, retry=True)
        assert q.wait_done(timeout=10.0) is True
        assert [(j, r) for (j, r, _t) in fake.calls] == [(JOB, True)]
    finally:
        q.stop()


def test_default_run_fn_is_the_cli_pipeline_path():
    """m12-1: default executor drives `worker.run_job` + production runners."""
    src = inspect.getsource(runsvc.default_run_fn)
    assert "run_job" in src
    assert "worker_stages" in src or "STAGE_RUNNERS" in src


def test_rejected_rerun_never_queues(tmp_path):
    cfg = _cfg(tmp_path)
    release = threading.Event()
    fake = _FakeRun(hold=release).bind(cfg)
    _make_job(cfg, JOB)
    _make_job(cfg, "job-m12-b", state="failed")
    q = runsvc.RunQueue(cfg, run_fn=fake)
    try:
        q.enqueue(JOB)
        assert fake.started.wait(5.0)
        with pytest.raises(runsvc.RunBusy):
            q.enqueue("job-m12-b", retry=True)
        release.set()
        assert q.wait_done(timeout=10.0) is True
    finally:
        q.stop()
