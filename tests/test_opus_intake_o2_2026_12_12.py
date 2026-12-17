"""O2 — direct-to-studio handoff (card opus-intake-2026-12-12 §Lane O2, D1=A).

The intake pill gets an honest PROCESSING state and a task watcher: the
mirror answers with the durable task id, the pill watches
``GET /api/ui/tasks`` for THAT task, and navigates to
``#/job/<id>/studio`` the moment the job lands (both intake lanes —
download tasks AND upload tasks). A failed/cancelled intake resets the
pill honestly (the Activity dock carries the error).

The card's in-lane verification (O2 words): "GET /api/ui/tasks ALREADY
carries job_id on tasks whose job exists … verify in-lane; if a download
task never gets job_id before completion, O2 owns the minimal surfacing
fix." — VERIFIED: intake tasks are enqueued BEFORE the job exists (Q6/M11
semantics) and NOTHING ever wrote the job_id back, so the runner lanes
now record it (``Database.set_task_job``) — the envelope needed no change
(``_TASK_FIELDS`` already ships ``job_id``).

CPU-only: FixtureDownloader/FixtureMediaAdapter, no network, no ffmpeg.
"""

# ruff: noqa: F811
from __future__ import annotations

from pathlib import Path

import pytest

from clipper.config import Config
from clipper.db import Database

REPO = Path(__file__).resolve().parent.parent
import sys  # noqa: E402

sys.path.insert(0, str(REPO / "scripts"))

UI_SRC = REPO / "src" / "clipper" / "web" / "ui" / "src"
DIST = REPO / "src" / "clipper" / "web" / "ui" / "dist"
ASSETS = DIST / "assets"

URL = "https://example.com/watch?v=o2test"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)


@pytest.fixture
def web(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from clipper import adapters
    from clipper.adapters.download import FixtureDownloader
    from clipper.adapters.media import FixtureMediaAdapter
    from clipper.web.app import create_app

    cfg = Config()
    cfg.paths.data_dir = str(tmp_path)
    cfg.sources.dir = str(tmp_path / "sources")
    monkeypatch.setattr(
        "clipper.adapters.download.get_downloader", lambda c: FixtureDownloader()
    )
    monkeypatch.setattr(
        adapters.media, "get_adapter", lambda *a, **kw: FixtureMediaAdapter()
    )
    app = create_app(cfg)
    app.state.task_queue.stop()  # drain deterministically via run_pending
    return {"client": TestClient(app), "app": app, "cfg": cfg}


def _job_ids(app) -> set[str]:
    conn = app.state.db.get_connection()
    rows = conn.execute("SELECT job_id FROM jobs").fetchall()
    conn.close()
    return {r[0] for r in rows}


# ------------------------------------------------- backend: the surfacing fix


def test_set_task_job_helper(tmp_path):
    """The minimal additive db helper: True + persisted for a known row,
    False for an unknown id (never invents rows)."""
    cfg = Config()
    cfg.paths.data_dir = str(tmp_path)
    db = Database(cfg)
    task_id = db.create_task("download", {"url": URL})
    assert db.set_task_job(task_id, "job-xyz") is True
    assert db.get_task(task_id)["job_id"] == "job-xyz"
    assert db.set_task_job("t-nope", "job-xyz") is False


def test_download_task_surfaces_job_id(tmp_path, monkeypatch):
    """THE O2 backend fact: after a real download task runs, the task row
    carries the created job id — the watcher's navigation trigger."""
    from clipper import adapters
    from clipper.adapters.download import FixtureDownloader
    from clipper.adapters.media import FixtureMediaAdapter
    from clipper.web import queue as q

    cfg = Config()
    cfg.paths.data_dir = str(tmp_path)
    cfg.sources.dir = str(tmp_path / "sources")
    monkeypatch.setattr(
        "clipper.adapters.download.get_downloader", lambda c: FixtureDownloader()
    )
    monkeypatch.setattr(
        adapters.media, "get_adapter", lambda *a, **kw: FixtureMediaAdapter()
    )
    db = Database(cfg)
    tq = q.TaskQueue(cfg, db=db, autostart=False)
    try:
        tq.submit("download", {"url": URL})
        assert tq.run_pending() is True
        task = db.list_tasks()[0]
        assert task["status"] == "done"
        assert task["job_id"], "download task must surface the created job id"
        assert task["job_id"] in _job_ids_for(cfg)
    finally:
        tq.stop()


def _job_ids_for(cfg) -> set[str]:
    conn = Database(cfg).get_connection()
    rows = conn.execute("SELECT job_id FROM jobs").fetchall()
    conn.close()
    return {r[0] for r in rows}


def test_upload_task_surfaces_job_id(tmp_path, monkeypatch):
    """Same surfacing for the UPLOAD lane (the watcher works for BOTH
    intake kinds — the card's explicit requirement)."""
    from clipper import adapters
    from clipper.adapters.media import FixtureMediaAdapter
    from clipper.web import queue as q

    cfg = Config()
    cfg.paths.data_dir = str(tmp_path)
    cfg.sources.dir = str(tmp_path / "sources")
    monkeypatch.setattr(
        adapters.media, "get_adapter", lambda *a, **kw: FixtureMediaAdapter()
    )
    staged = Path(cfg.sources.dir) / "upload_test.mp4"
    staged.parent.mkdir(parents=True, exist_ok=True)
    staged.write_bytes(b"\x00fake-video")
    db = Database(cfg)
    tq = q.TaskQueue(cfg, db=db, autostart=False)
    try:
        tq.submit("upload", {"path": str(staged)})
        assert tq.run_pending() is True
        task = db.list_tasks()[0]
        assert task["status"] == "done"
        assert task["job_id"], "upload task must surface the created job id"
        assert task["job_id"] in _job_ids_for(cfg)
    finally:
        tq.stop()


def test_failed_intake_task_carries_no_job_id(tmp_path, monkeypatch):
    """A failed intake never fabricates a job id — the watcher's
    failed-task reset stays honest."""
    from clipper import adapters
    from clipper.adapters.download import FixtureDownloader
    from clipper.adapters.media import FixtureMediaAdapter
    from clipper.web import queue as q

    cfg = Config()
    cfg.paths.data_dir = str(tmp_path)
    cfg.sources.dir = str(tmp_path / "sources")
    monkeypatch.setattr(
        "clipper.adapters.download.get_downloader", lambda c: FixtureDownloader()
    )
    monkeypatch.setattr(
        adapters.media, "get_adapter", lambda *a, **kw: FixtureMediaAdapter()
    )
    db = Database(cfg)
    tq = q.TaskQueue(cfg, db=db, autostart=False)
    try:
        tq.submit("download", {"url": "not-a-url"})
        assert tq.run_pending() is True
        task = db.list_tasks()[0]
        assert task["status"] == "failed"
        assert task["job_id"] is None
        assert _job_ids_for(cfg) == set()
    finally:
        tq.stop()


def test_tasks_envelope_surfaces_intake_job_id(web):
    """End-to-end through the O0 mirror: submit → drain → the /api/ui/tasks
    row the watcher polls carries BOTH the terminal status and job_id."""
    tc = web["client"]
    r = tc.post("/api/ui/jobs/new", json={"url": URL})
    assert r.status_code == 200
    task_id = r.json()["task"]
    assert web["app"].state.task_queue.run_pending() is True
    env = tc.get("/api/ui/tasks").json()
    row = next(t for t in env["tasks"] if t["id"] == task_id)
    assert row["status"] == "done"
    assert row["job_id"] and row["job_id"] in _job_ids(web["app"])


# ------------------------------------------------- frontend: watcher + handoff


def _form_src() -> str:
    p = UI_SRC / "pages" / "NewJobForm.tsx"
    assert p.exists()
    return p.read_text(encoding="utf-8")


def test_pill_consumes_the_task_id_and_watches_it():
    """D1=A mechanics: the submit consumes the mirror's task id, polls
    /api/ui/tasks for THAT task, and navigates to the studio route the
    moment the job lands."""
    form = _form_src()
    assert "UiIntakeResult" in form or ".task" in form, (
        "the form must consume the mirror's task id"
    )
    assert '"/api/ui/tasks"' in form, "the watcher polls the tasks envelope"
    assert "window.location.hash" in form, "handoff = hash navigation"
    assert "/studio" in form, "the handoff target is the studio route"
    # The route template must be the studio family (job id + /studio),
    # not the bare job page — the card says DIRECT-to-studio.
    assert "job/" in form and "/studio" in form


def test_failed_or_cancelled_intake_resets_the_pill():
    """Honest failure (card O2 words): failed/cancelled terminal states
    reset the processing state; the error rides the dock + a toast."""
    form = _form_src()
    assert '"failed"' in form and '"cancelled"' in form, (
        "terminal failed/cancelled must be handled"
    )
    assert "setWatch(null)" in form, "the processing state must reset"
    # Processing state exists at all (D1=A: honest pill while waiting).
    assert "role=\"status\"" in form, "processing state needs a live region"


# ------------------------------------------------- committed-bundle pins


def test_committed_bundle_is_o2_fresh():
    """dist-freshness discipline (prod runs no Node): the committed
    bundle must carry O2's OWN copy (the O1 bundle already contained
    /api/ui/tasks + /studio — those prove nothing here)."""
    js = sorted(ASSETS.glob("index-*.js"))
    assert js, "committed dist missing — run npm run build"
    blob = js[-1].read_text(encoding="utf-8")
    assert "studio opens when the job lands" in blob, (
        "dist/ looks stale — the O2 processing/handoff copy is absent"
    )
    assert "In progress" in blob, "dist/ looks stale — O2 pill state absent"


def test_real_dist_still_passes_the_ban_guard():
    """ONE SOURCE since SP-4 triage: tests/webdist.py (was copy-pasted in
    32 lane files, three drifted bodies). The pin stays per-lane; the
    implementation does not."""
    from webdist import assert_dist_ban_clean

    assert_dist_ban_clean()


def test_runner_surfaces_are_source_pinned():
    """The surfacing lives in the queue runners (one copy — the runners
    are the only place the task↔job link is written for intake kinds)."""
    import inspect

    from clipper.web import queue as q

    for fn in (q._run_download, q._run_upload):
        src = inspect.getsource(fn)
        assert "set_task_job" in src, f"{fn.__name__} must surface the job id"
