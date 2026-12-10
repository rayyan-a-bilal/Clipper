"""M12 — dashboard run lane: web routes (POST /jobs/{id}/run|rerun) +
RUN/RE-RUN buttons + auto-refresh while running.

CPU-only: TestClient, fake `run_fn`, temp dirs/DB, zero pipeline, zero
network. Contract = M9g (200 + HX-Redirect / 404 / 409 + HX-Retarget: #flash).
Spec: `docs/spec/m12.md` (m12-4…m12-6).
"""

import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from clipper import runsvc
from clipper.config import Config, PathsConfig
from clipper.db import Database, get_job, set_job_state
from clipper.web.app import create_app

pytestmark = [pytest.mark.cpu_only]

JOB = "job-m12-web"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)
    monkeypatch.setenv("CLIPPER_WEB_HOST", "127.0.0.1")


def _cfg(tmp_path: Path) -> Config:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    return Config(
        paths=PathsConfig(data_dir=str(data_dir)),
        devices={"vision": "cpu"},
    )


def _make_job(cfg: Config, job_id: str = JOB, state: str = "queued") -> None:
    db = Database(cfg)
    db.create_job(job_id, "/tmp/m12-web.mp4", "Acme", "talks")
    conn = db.get_connection()
    try:
        if state != "queued":
            set_job_state(conn, job_id, state)
            conn.commit()
    finally:
        conn.close()


class _FakeRun:
    """(job_id, retry) -> None — moves the job running → awaiting_qc."""

    def __init__(self, cfg: Config, hold: threading.Event | None = None) -> None:
        self.cfg = cfg
        self.hold = hold
        self.started = threading.Event()
        self.calls: list[tuple[str, bool]] = []

    def __call__(self, job_id: str, retry: bool) -> None:
        self.calls.append((job_id, retry))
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


@pytest.fixture
def web(tmp_path):
    cfg = _cfg(tmp_path)
    app = create_app(cfg)
    box = {"cfg": cfg, "app": app}

    def swap(hold: threading.Event | None = None):
        fake = _FakeRun(cfg, hold)
        q = runsvc.RunQueue(cfg, run_fn=fake)
        app.state.run_queue = q
        return q, fake

    with TestClient(app) as client:
        box["client"] = client
        box["swap"] = swap
        yield box


# ---------------------------------------------------------------- tests


def test_run_accepted_redirects_and_job_progresses(web):
    _make_job(web["cfg"])
    q, fake = web["swap"]()
    try:
        r = web["client"].post(f"/jobs/{JOB}/run")
        assert r.status_code == 200
        assert r.headers.get("HX-Redirect") == f"/jobs/{JOB}"
        q.wait_done(timeout=10.0)
        conn = Database(web["cfg"]).get_connection()
        try:
            assert get_job(conn, JOB)["state"] == "awaiting_qc"
        finally:
            conn.close()
        page = web["client"].get("/").text
        assert "state-awaiting_qc" in page
        assert f'"/jobs/{JOB}/run"' not in page
        assert f'"/jobs/{JOB}/rerun"' not in page
    finally:
        q.stop()


def test_run_busy_is_409_flash(web):
    _make_job(web["cfg"], JOB)
    _make_job(web["cfg"], "job-m12-b")
    release = threading.Event()
    q, fake = web["swap"](hold=release)
    try:
        assert web["client"].post(f"/jobs/{JOB}/run").status_code == 200
        assert fake.started.wait(5.0)
        r2 = web["client"].post("/jobs/job-m12-b/run")
        assert r2.status_code == 409
        assert r2.headers.get("HX-Retarget") == "#flash"
        assert "flash-err" in r2.text
        release.set()
        q.wait_done(timeout=10.0)
    finally:
        q.stop()


def test_run_unknown_job_is_404_flash(web):
    q, fake = web["swap"]()
    try:
        r = web["client"].post("/jobs/no-such-job/run")
        assert r.status_code == 404
        assert r.headers.get("HX-Retarget") == "#flash"
        assert "flash-err" in r.text
        assert fake.calls == []
    finally:
        q.stop()


def test_rerun_route_drives_retry_web(web):
    _make_job(web["cfg"], state="failed")
    q, fake = web["swap"]()
    try:
        r = web["client"].post(f"/jobs/{JOB}/rerun")
        assert r.status_code == 200
        assert r.headers.get("HX-Redirect") == f"/jobs/{JOB}"
        q.wait_done(timeout=10.0)
        assert fake.calls == [(JOB, True)]
    finally:
        q.stop()


def test_list_buttons_run_for_queued_rerun_for_failed_only(web):
    _make_job(web["cfg"], JOB, state="queued")
    _make_job(web["cfg"], "job-m12-failed", state="failed")
    _make_job(web["cfg"], "job-m12-qc", state="awaiting_qc")
    q, _ = web["swap"]()
    try:
        page = web["client"].get("/").text
        assert f"hx-post=\"/jobs/{JOB}/run\"" in page
        assert "hx-post=\"/jobs/job-m12-failed/rerun\"" in page
        assert "hx-post=\"/jobs/job-m12-qc/run\"" not in page
        assert "hx-post=\"/jobs/job-m12-qc/rerun\"" not in page
    finally:
        q.stop()


def test_job_detail_head_has_run_control(web):
    _make_job(web["cfg"])
    q, _ = web["swap"]()
    try:
        page = web["client"].get(f"/jobs/{JOB}").text
        assert f"hx-post=\"/jobs/{JOB}/run\"" in page
    finally:
        q.stop()


def _joblist_poll_armed(html: str) -> bool:
    """Q6 note: the Activity tray carries its own (always-on, tiny)
    2500 ms poller, so a whole-page substring check no longer proves the
    JOBLIST is polling. Scope the check to the joblist element's own tag."""
    tag = html.split('id="joblist"', 1)[1][:500]
    return "every 2500ms" in tag


def test_list_auto_refreshes_while_running_or_queued(web):
    """2026-12-09 freshness fix: the list polled ONLY while a job was
    literally `running` at render time — a page rendered during `queued`
    never armed its poller, so the run starting was invisible until a
    manual reload ("updates take a minute"). Queued now counts as
    in-flight; terminal states stay quiet."""
    _make_job(web["cfg"], state="running")
    q, _ = web["swap"]()
    try:
        assert _joblist_poll_armed(web["client"].get("/").text)
    finally:
        q.stop()

    conn = Database(web["cfg"]).get_connection()
    try:
        set_job_state(conn, JOB, "queued")
        conn.commit()
    finally:
        conn.close()
    q2, _ = web["swap"]()
    try:
        assert _joblist_poll_armed(web["client"].get("/").text)
    finally:
        q2.stop()

    conn = Database(web["cfg"]).get_connection()
    try:
        set_job_state(conn, JOB, "done")
        conn.commit()
    finally:
        conn.close()
    q3, _ = web["swap"]()
    try:
        assert not _joblist_poll_armed(web["client"].get("/").text)
    finally:
        q3.stop()


def test_no_route_shadowing_of_existing_lanes(web):
    """M11/M9f/M10d routes stay intact next to the M12 routes."""
    _make_job(web["cfg"])
    q, _ = web["swap"]()
    try:
        # M11: new-job-from-URL still validates (422 without url)
        assert (
            web["client"].post("/jobs/new", data={"client": "X"}).status_code == 422
        )
        # M9f: job detail + outbox still resolve
        assert web["client"].get(f"/jobs/{JOB}").status_code == 200
        assert web["client"].get("/posts").status_code == 200
    finally:
        q.stop()
