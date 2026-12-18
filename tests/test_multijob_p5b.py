"""Multigpu card lane P5b (2026-12-10) — multiple videos at once.

Card: docs/spec/cards/multigpu-2026-12-10.md §3 P5b.

The model (proven capability matrix in the card): GPU0 is the COMPUTE
GPU (ASR + face layout — ORT/ct2 reject the P100s), render is the
OVERLAP stage (NVENC/NVDEC proven on all 3 GPUs). So:

- ``cfg.worker.max_concurrent_jobs`` (default **2**) — run_job swaps the
  global ``worker.lock`` for a PER-JOB lock when > 1, so two different
  jobs run concurrently while the same job can never double-run.
- A **GPU0-compute flock** (`run/gpu0.lock`, blocking) wraps the
  ``transcribe`` and ``layout`` coarse stages of EVERY run — two jobs
  never overlap there, but everything else (prep/analyze/candidates/
  scoring/selection/clip_plans/render) overlaps freely.
- ``RunQueue(max_concurrent=N)`` runs N jobs concurrently; the DEFAULT
  stays 1 (the M12 one-at-a-time contract — pinned by test_m12_runsvc),
  and the dashboard wires N from config.
- P6/P5a defaults are BAKED IN (render_workers=0 auto, gpu_indices
  "0,1,2") — the box needs no env management to get the new behaviour.

CPU-only: FakeStageRunner-style fakes, temp data dir, no GPU/ffmpeg.
"""

import fcntl
import threading

import pytest

import clipper.runsvc as runsvc
from clipper import db as db_helpers
from clipper import worker
from clipper.config import Config, PathsConfig
from clipper.db import Database
from clipper.worker import FakeStageRunner, WorkerError
from clipper.worker_plan import STAGE_PLAN

JOB_A = "job-p5b-a"
JOB_B = "job-p5b-b"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)


def _cfg(tmp_path, **over) -> Config:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    return Config(paths=PathsConfig(data_dir=str(data_dir)), **over)


def _mk_job(cfg, job_id):
    Database(cfg).create_job(job_id, "/tmp/src.mp4", "client", "niche")
    (cfg.resolved_data_dir / "jobs" / job_id).mkdir(parents=True,
                                                      exist_ok=True)


# ------------------------------------------------------------- config pins ---


def test_worker_defaults():
    cfg = Config()
    assert cfg.worker.max_concurrent_jobs == 2
    # P6/P5a defaults are baked in (no env management needed on the box)
    assert cfg.render.render_workers == 0
    assert cfg.render.gpu_indices == "0,1,2"


# ----------------------------------------------------------- overlap fakes ---


class _Overlap:
    """Counts how many threads are inside a stage at once."""

    def __init__(self):
        self.count = 0
        self.max_overlap = 0
        self.lock = threading.Lock()

    def run(self, job_id: str, cfg, conn) -> None:
        with self.lock:
            self.count += 1
            self.max_overlap = max(self.max_overlap, self.count)
        try:
            # hold the stage long enough for a second job to collide
            threading.Event().wait(0.15)
        finally:
            with self.lock:
                self.count -= 1


class _Rendezvous:
    """A stage both jobs must reach SIMULTANEOUSLY (else the barrier
    times out and the test fails) — proof of true concurrency."""

    def __init__(self, parties: int = 2, timeout: float = 15.0):
        self.barrier = threading.Barrier(parties, timeout=timeout)

    def run(self, job_id: str, cfg, conn) -> None:
        self.barrier.wait()


def _runners(gated: dict[str, object]) -> dict:
    """FakeStageRunner per coarse stage; `gated` overrides named stages."""
    out = {}
    for spec in STAGE_PLAN:
        out[spec.name] = gated.get(spec.name) or FakeStageRunner()
    return out


def _run_in_thread(cfg, job_id, runners, errors):
    def go():
        conn = Database(cfg).get_connection()
        try:
            worker.run_job(job_id, cfg, conn, runners)
        except Exception as e:  # noqa: BLE001 — surfaced in the test
            errors.append(e)
        finally:
            conn.close()

    t = threading.Thread(target=go, daemon=True)
    t.start()
    return t


# ------------------------------------------------------------------ tests ---


def test_two_jobs_overlap_end_to_end(tmp_path):
    """Default cfg (max_concurrent_jobs=2): two jobs run CONCURRENTLY —
    a render-stage barrier between them can only pass if both are in
    flight at once (the old global worker.lock made that impossible)."""
    cfg = _cfg(tmp_path)
    _mk_job(cfg, JOB_A)
    _mk_job(cfg, JOB_B)
    rendez = _Rendezvous()
    errors: list[Exception] = []
    threads = [
        _run_in_thread(cfg, JOB_A, _runners({"render": rendez}), errors),
        _run_in_thread(cfg, JOB_B, _runners({"render": rendez}), errors),
    ]
    for t in threads:
        t.join(30)
    assert not errors, errors


def test_gpu0_compute_stages_never_overlap(tmp_path):
    """transcribe/layout are wrapped in the GPU0 compute lock: two
    concurrent jobs serialize there even though the rest of the pipeline
    overlaps (max overlap 1 on the gated stage)."""
    cfg = _cfg(tmp_path)
    _mk_job(cfg, JOB_A)
    _mk_job(cfg, JOB_B)
    overlap = _Overlap()
    errors: list[Exception] = []
    runners = _runners({"transcribe": overlap, "layout": overlap})
    threads = [
        _run_in_thread(cfg, JOB_A, runners, errors),
        _run_in_thread(cfg, JOB_B, runners, errors),
    ]
    for t in threads:
        t.join(30)
    assert not errors, errors
    assert overlap.max_overlap == 1


def test_same_job_never_double_runs(tmp_path):
    """The per-job lock replaces the global one at max_concurrent>1 —
    but a job that is ALREADY running still refuses a second run."""
    cfg = _cfg(tmp_path)
    _mk_job(cfg, JOB_A)
    assert cfg.worker.max_concurrent_jobs == 2
    # hold the per-job lock the way a running worker would
    path = worker.job_lock_path(cfg, JOB_A)
    path.parent.mkdir(parents=True, exist_ok=True)
    held = path.open("a+")
    fcntl.flock(held.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    conn = Database(cfg).get_connection()
    try:
        with pytest.raises(WorkerError, match="already running"):
            worker.run_job(JOB_A, cfg, conn, _runners({}))
    finally:
        fcntl.flock(held.fileno(), fcntl.LOCK_UN)
        held.close()
    # the job never started
    assert db_helpers.get_job(conn, JOB_A)["state"] == "queued"
    conn.close()


def test_job_lock_released_after_run(tmp_path):
    cfg = _cfg(tmp_path)
    _mk_job(cfg, JOB_A)
    conn = Database(cfg).get_connection()
    report = worker.run_job(JOB_A, cfg, conn, _runners({}))
    conn.close()
    assert report.state in ("done", "awaiting_qc")
    # the lock is free again — a rerun works
    conn = Database(cfg).get_connection()
    try:
        report2 = worker.run_job(JOB_A, cfg, conn, _runners({}))
        assert report2.state in ("done", "awaiting_qc")
    finally:
        conn.close()


def test_single_job_mode_keeps_the_global_worker_lock(tmp_path):
    """max_concurrent_jobs=1 is the M8b contract: the GLOBAL lock is
    still the gate (an externally held worker.lock still blocks)."""
    cfg = _cfg(tmp_path, worker={"max_concurrent_jobs": 1})
    _mk_job(cfg, JOB_A)
    lock_file = worker.lock_path(cfg)
    lock_file.parent.mkdir(parents=True, exist_ok=True)
    held = lock_file.open("a+")
    fcntl.flock(held.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    conn = Database(cfg).get_connection()
    try:
        with pytest.raises(WorkerError, match="worker lock"):
            worker.run_job(JOB_A, cfg, conn, _runners({}))
    finally:
        fcntl.flock(held.fileno(), fcntl.LOCK_UN)
        held.close()
    conn.close()


def test_reconcile_skips_jobs_with_a_live_per_job_lock(tmp_path):
    """Startup reconcile must NOT mark a legitimately-running job failed:
    in multi-job mode no GLOBAL worker.lock is held, the per-job lock is
    the truth (worker.job_lock_held)."""
    cfg = _cfg(tmp_path)
    _mk_job(cfg, JOB_A)
    conn = Database(cfg).get_connection()
    db_helpers.set_job_state(conn, JOB_A, "running")
    path = worker.job_lock_path(cfg, JOB_A)
    path.parent.mkdir(parents=True, exist_ok=True)
    held = path.open("a+")
    fcntl.flock(held.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    try:
        assert runsvc.reconcile_orphaned_runs(cfg) == []
        assert db_helpers.get_job(conn, JOB_A)["state"] == "running"
    finally:
        fcntl.flock(held.fileno(), fcntl.LOCK_UN)
        held.close()
    # no live lock now → the stranded run IS reconciled
    assert runsvc.reconcile_orphaned_runs(cfg) == [JOB_A]
    assert db_helpers.get_job(conn, JOB_A)["state"] == "failed"
    conn.close()


# ------------------------------------------------------------- RunQueue N ---


def test_runq_default_stays_one_at_a_time(tmp_path):
    """The M12 contract: RunQueue() without max_concurrent keeps the
    strict one-at-a-time semantics (test_m12_runsvc depends on it)."""
    cfg = _cfg(tmp_path)
    _mk_job(cfg, JOB_A)
    _mk_job(cfg, JOB_B)
    release = threading.Event()
    started = threading.Event()

    def run(job_id, retry, stop_after=None):
        started.set()
        release.wait(10.0)

    q = runsvc.RunQueue(cfg, run_fn=run)
    try:
        q.enqueue(JOB_A)
        assert started.wait(5.0)
        with pytest.raises(runsvc.RunBusy):
            q.enqueue(JOB_B)
        release.set()
        assert q.wait_done(timeout=10.0)
    finally:
        q.stop()


def test_runq_two_slots_run_two_jobs_concurrently(tmp_path):
    cfg = _cfg(tmp_path)
    _mk_job(cfg, JOB_A)
    _mk_job(cfg, JOB_B)
    lock = threading.Lock()
    calls: list[str] = []
    started = threading.Event()
    # the FIRST two runs rendezvous — they only finish together, which
    # proves two worker slots really execute concurrently
    pair = threading.Barrier(2, timeout=15.0)

    def run(job_id, retry, stop_after=None):
        with lock:
            n = len(calls)
            calls.append(job_id)
        started.set()
        if n < 2:
            pair.wait()

    q = runsvc.RunQueue(cfg, run_fn=run, max_concurrent=2)
    try:
        q.enqueue(JOB_A)
        q.enqueue(JOB_B)
        assert started.wait(5.0)
        # a THIRD job queues behind the two (queue maxsize == max_concurrent)
        _mk_job(cfg, "job-p5b-c")
        q.enqueue("job-p5b-c")
        assert q.wait_done(timeout=20.0)
        assert sorted(calls) == [JOB_A, JOB_B, "job-p5b-c"]
    finally:
        q.stop()


def test_runq_busy_when_all_slots_and_queue_full(tmp_path):
    cfg = _cfg(tmp_path)
    for j in ("j1", "j2", "j3", "j4", "j5"):
        _mk_job(cfg, j)
    release = threading.Event()
    lock = threading.Lock()
    calls: list[str] = []
    both_running = threading.Event()

    def run(job_id, retry, stop_after=None):
        with lock:
            calls.append(job_id)
            if len(calls) == 2:
                both_running.set()
        release.wait(10.0)

    q = runsvc.RunQueue(cfg, run_fn=run, max_concurrent=2)
    try:
        q.enqueue("j1")
        q.enqueue("j2")
        # wait until BOTH workers hold a job — deterministic from here
        assert both_running.wait(10.0)
        q.enqueue("j3")  # pending slot 1
        q.enqueue("j4")  # pending slot 2 — queue now FULL
        with pytest.raises(runsvc.RunBusy):
            q.enqueue("j5")  # queue full
        with pytest.raises(runsvc.RunBusy):
            q.enqueue("j1")  # already in flight
        release.set()
        assert q.wait_done(timeout=20.0)
        assert sorted(calls) == ["j1", "j2", "j3", "j4"]
    finally:
        q.stop()
