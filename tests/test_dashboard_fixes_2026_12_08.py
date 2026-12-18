"""2026-12-08 dashboard fix tests (CPU-only, temp DB, no network/GPU).

Covers the four user-reported issues fixed on 2026-12-08:

1. STOP button was a silent no-op on an in-flight run — `_stop_evt` used
   to be created lazily by `_signal_stop()`, so a run that started before
   any stop request captured `None` and never saw the event. The event is
   now ONE persistent object (`runsvc._stop_evt`) shared by the queue and
   every run.
2. The dashboard falsely reported stages as running when nothing was:
   a) startup `runsvc.reconcile_orphaned_runs` marks jobs stranded in
      `running` (server restart mid-run) as `failed` — but ONLY when the
      worker lock is free (a CLI run holding the lock is left alone);
   b) the job-page stepper derives done / in-flight / failed / pending
      from the fine stage rows — a queued/failed job shows "pending",
      never a pulsing "in-flight";
   c) `routes.lock_state` uses a real flock probe (`worker.worker_lock_held`)
      instead of the impossible `file size > 0` check.
3. Clip deletion after download: `qc_edits.delete_clip` (row + artifact
   dir, under the worker lock; unfinished outbox posts → conflict) and
   `POST /clips/{id}/delete` (redirect to the job page; 404/409 mapping).
4. Layout: compact one-line stats bar + no-wrap pipeline widget (CSS —
   covered visually, no unit test).
"""

from __future__ import annotations

import threading

import pytest

from clipper import qc_edits, runsvc, worker
from clipper.config import Config, PathsConfig
from clipper.db import Database, get_job, set_job_state

pytestmark = [pytest.mark.cpu_only]

JOB = "job-fix-0808"
CLIP = "clip-fix-0808"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)
    runsvc._reset_stop()  # the stop event is process-global state


def _cfg(tmp_path) -> Config:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    return Config(paths=PathsConfig(data_dir=str(data_dir)))


def _mkjob(cfg: Config, job_id: str = JOB) -> None:
    db = Database(cfg)
    # idempotent: INSERT OR IGNORE → rowcount 0 when the job already exists
    assert db.create_job(job_id, "/tmp/never-source.mp4", "client", "talks") or (
        _job_state(cfg, job_id) != ""
    )


def _job_state(cfg: Config, job_id: str = JOB) -> str:
    conn = Database(cfg).get_connection()
    try:
        row = get_job(conn, job_id)
        return "" if row is None else row["state"]
    finally:
        conn.close()


def _clip_dir(cfg: Config, job_id: str = JOB, clip_id: str = CLIP):
    return cfg.resolved_data_dir / "jobs" / job_id / "clips" / clip_id


def _mkclip(cfg: Config, clip_id: str = CLIP, job_id: str = JOB) -> None:
    _mkjob(cfg, job_id)
    db = Database(cfg)
    assert db.create_clip(clip_id, job_id, "{}", status="rendered")
    d = _clip_dir(cfg, job_id, clip_id)
    d.mkdir(parents=True, exist_ok=True)
    (d / "final.mp4").write_bytes(b"FAKEVIDEO")


# ---------------------------------------------------------------------------
# 1. STOP — the event the runner sees IS the event request_stop sets
# ---------------------------------------------------------------------------


def test_stop_event_is_shared_with_the_inflight_run(tmp_path):
    cfg = _cfg(tmp_path)
    _mkjob(cfg)
    started = threading.Event()
    release = threading.Event()
    seen: dict = {}

    def run_fn(job_id, retry, stop_after=None):
        seen["evt"] = runsvc._stop_evt  # what default_run_fn would capture
        started.set()
        release.wait(timeout=5)

    q = runsvc.RunQueue(cfg, run_fn=run_fn)
    try:
        q.enqueue(JOB)
        assert started.wait(timeout=5)
        assert q.request_stop() is True
        # THE fix: the running job holds the SAME event the button sets.
        assert seen["evt"] is runsvc._stop_evt
        assert runsvc._stop_evt.is_set()
    finally:
        release.set()
        assert q.wait_done(timeout=10)
        q.stop()
    # the next enqueue starts with a clean event
    assert not runsvc._stop_evt.is_set()


def test_request_stop_idle_is_honest_noop(tmp_path):
    cfg = _cfg(tmp_path)
    _mkjob(cfg)
    q = runsvc.RunQueue(cfg, run_fn=lambda jid, retry: None)
    try:
        assert q.request_stop() is False
        assert not runsvc._stop_evt.is_set()
    finally:
        q.stop()


# ---------------------------------------------------------------------------
# 2a. reconcile — stranded `running` jobs become `failed` at startup
# ---------------------------------------------------------------------------


def _strand_running(cfg: Config, job_id: str = JOB) -> None:
    _mkjob(cfg, job_id)
    conn = Database(cfg).get_connection()
    try:
        set_job_state(conn, job_id, "running")
        conn.execute(
            "INSERT OR REPLACE INTO stages (job_id, name, state) "
            "VALUES (?, ?, 'running')",
            (job_id, "transcribe"),
        )
        conn.commit()
    finally:
        conn.close()


def test_reconcile_marks_stranded_running_failed(tmp_path):
    cfg = _cfg(tmp_path)
    _strand_running(cfg)
    stranded = runsvc.reconcile_orphaned_runs(cfg)
    assert stranded == [JOB]
    assert _job_state(cfg) == "failed"
    conn = Database(cfg).get_connection()
    try:
        row = conn.execute(
            "SELECT state, error FROM stages WHERE job_id = ? AND name = 'transcribe'",
            (JOB,),
        ).fetchone()
    finally:
        conn.close()
    assert row["state"] == "failed"
    assert "interrupted" in (row["error"] or "")


def test_reconcile_leaves_jobs_alone_when_worker_lock_held(tmp_path):
    cfg = _cfg(tmp_path)
    _strand_running(cfg)
    with worker.worker_lock(cfg):
        assert runsvc.reconcile_orphaned_runs(cfg) == []
    assert _job_state(cfg) == "running"  # a real (CLI) run — untouched


def test_create_app_reconciles_at_startup(tmp_path):
    """A stranded `running` job is `failed` the moment the dashboard boots
    — the UI then offers RE-RUN instead of claiming a stage is running."""
    from fastapi.testclient import TestClient

    from clipper.web import create_app

    cfg = _cfg(tmp_path)
    _strand_running(cfg)
    client = TestClient(create_app(cfg))
    assert _job_state(cfg) == "failed"
    # T1a re-aim: the classic job page is retired — the SPA's job
    # envelope reports the reconciled state (RE-RUN offered, never
    # "running").
    body = client.get(f"/api/ui/jobs/{JOB}").json()
    assert body["job"]["state"] == "failed"


# ---------------------------------------------------------------------------
# 2b. stepper honesty (queued job) + 2c. lock_state flock probe
# ---------------------------------------------------------------------------


def test_queued_job_stepper_shows_pending_not_inflight(tmp_path):
    """T1a re-aim: a queued job is NOT reconciled to failed at boot —
    the honesty contract now rides the SPA job envelope (the stepper
    markup itself died with the classic page)."""
    from fastapi.testclient import TestClient

    from clipper.web import create_app

    cfg = _cfg(tmp_path)
    _mkjob(cfg)
    client = TestClient(create_app(cfg))
    body = client.get(f"/api/ui/jobs/{JOB}").json()
    assert body["job"]["state"] == "queued"


def test_lock_state_uses_real_flock_probe(tmp_path):
    """T1a re-aim: the sidebar lock readout died with the classic shell —
    the FACT it reported (flock-exact probe, not file size: `worker_lock`
    creates the file EMPTY and writes nothing) stays pinned at the
    service, where the 2026-12-08 fix lives."""
    cfg = _cfg(tmp_path)
    # the lock file exists but is EMPTY and free — old size check said free
    # (correct here), but a HELD empty lock used to read "free" too:
    with worker.worker_lock(cfg):
        assert worker.worker_lock_held(cfg) is True
    assert worker.worker_lock_held(cfg) is False


# ---------------------------------------------------------------------------
# 3. delete_clip service + POST /clips/{id}/delete
# ---------------------------------------------------------------------------


def test_delete_clip_removes_row_and_files(tmp_path):
    cfg = _cfg(tmp_path)
    _mkclip(cfg)
    conn = Database(cfg).get_connection()
    try:
        job_id = qc_edits.delete_clip(CLIP, cfg, conn)
    finally:
        conn.close()
    assert job_id == JOB
    conn = Database(cfg).get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM clips WHERE clip_id = ?", (CLIP,)
        ).fetchone()
    finally:
        conn.close()
    assert row is None
    assert not _clip_dir(cfg).exists()


def test_delete_clip_unknown_is_not_found(tmp_path):
    cfg = _cfg(tmp_path)
    _mkjob(cfg)
    conn = Database(cfg).get_connection()
    try:
        with pytest.raises(qc_edits.QCEditsNotFound):
            qc_edits.delete_clip("nope", cfg, conn)
    finally:
        conn.close()


def test_delete_clip_refused_while_post_unfinished(tmp_path):
    cfg = _cfg(tmp_path)
    _mkclip(cfg)
    conn = Database(cfg).get_connection()
    try:
        conn.execute(
            "INSERT INTO posts (id, clip_id, platform, state, payload_json, "
            "created_at, updated_at) "
            "VALUES ('p1', ?, 'youtube', 'pending', '{}', 't', 't')",
            (CLIP,),
        )
        conn.commit()
        with pytest.raises(qc_edits.QCEditsConflict):
            qc_edits.delete_clip(CLIP, cfg, conn)
        # a cancelled post does NOT block
        conn.execute("UPDATE posts SET state = 'cancelled' WHERE id = 'p1'")
        conn.commit()
        assert qc_edits.delete_clip(CLIP, cfg, conn) == JOB
    finally:
        conn.close()


def test_delete_clip_route_maps_errors(tmp_path):
    """T1b re-aim: the classic /clips/{id}/delete is deleted — the
    /api/ui mirror keeps the SAME error mapping (200/404/409)."""
    from fastapi.testclient import TestClient

    from clipper.web import create_app

    cfg = _cfg(tmp_path)
    _mkclip(cfg)
    client = TestClient(create_app(cfg))

    r = client.post(f"/api/ui/clips/{CLIP}/delete")
    assert r.status_code == 200
    assert r.json()["redirect"] == f"/jobs/{JOB}"
    assert not _clip_dir(cfg).exists()

    # unknown clip → 404; unfinished post → 409
    assert client.post("/api/ui/clips/nope/delete").status_code == 404
    _mkclip(cfg, clip_id="clip-2")
    conn = Database(cfg).get_connection()
    try:
        conn.execute(
            "INSERT INTO posts (id, clip_id, platform, state, payload_json, "
            "created_at, updated_at) "
            "VALUES ('p2', 'clip-2', 'manual', 'scheduled', '{}', 't', 't')"
        )
        conn.commit()
    finally:
        conn.close()
    assert client.post("/api/ui/clips/clip-2/delete").status_code == 409
