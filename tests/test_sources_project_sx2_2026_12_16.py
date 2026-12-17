"""SX-2 — start projects from sources (card sources-vault-2026-12-16
§SX-2 + lane decisions D-SX2-1…8, recorded before code).

A vault source becomes a PROJECT through ONE service half
(`vault.start_project_from_source` — validation early, the ONE existing
`sources.upload_and_ingest` lock/ingest copy, additive `jobs.source_id`
link), ONE task kind (`source_job`, O2 handoff via `set_task_job`), and
ONE mirror (`POST /api/ui/sources/{id}/job` — `parse_job_knobs` ONE
copy, 404 unknown / 422 file-gone / 200 duplicate-with-existing-task).
Envelopes stay additive (`source_id` on the jobs list + the studio
`job` head); the SPA gains the source-card actions, the Projects
"new project from this source" trigger, and the `#/sources?source=`
deep link the studio head renders.

CPU-only: FixtureDownloader/FixtureMediaAdapter throughout.
"""

# ruff: noqa: F811
from __future__ import annotations

import json
from pathlib import Path

import pytest

from clipper.config import Config

URL = "https://example.com/watch?v=sx2test"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)


def _cfg(tmp_path) -> Config:
    cfg = Config()
    cfg.paths.data_dir = str(tmp_path)
    cfg.sources.dir = str(tmp_path / "sources")
    return cfg


@pytest.fixture
def web(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from clipper import adapters
    from clipper.adapters.download import FixtureDownloader
    from clipper.adapters.media import FixtureMediaAdapter
    from clipper.web.app import create_app

    cfg = _cfg(tmp_path)
    monkeypatch.setattr(
        "clipper.adapters.download.get_downloader", lambda c: FixtureDownloader()
    )
    monkeypatch.setattr(
        adapters.media, "get_adapter", lambda *a, **kw: FixtureMediaAdapter()
    )
    app = create_app(cfg)
    app.state.task_queue.stop()  # drain deterministically via run_pending
    return {"client": TestClient(app), "app": app, "cfg": cfg}


def _conn(app):
    return app.state.db.get_connection()


def _import_source(web) -> dict:
    """Seed one vault source through the SX-1 mirror + runner."""
    r = web["client"].post("/api/ui/sources/import", json={"url": URL})
    assert r.status_code == 200
    assert web["app"].state.task_queue.run_pending() is True
    return web["client"].get("/api/ui/sources").json()["sources"][0]


def _job_rows(app):
    conn = _conn(app)
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM jobs")]
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# D-SX2-1 — the service half.
# ---------------------------------------------------------------------------


def test_start_project_from_source_creates_linked_job(web, tmp_path):
    from clipper import vault

    src = _import_source(web)
    job_id = vault.start_project_from_source(
        web["cfg"], src["id"], mode="quick", format="square"
    )
    rows = _job_rows(web["app"])
    assert len(rows) == 1
    job = rows[0]
    assert job["job_id"] == job_id
    assert job["source_id"] == src["id"], "the v10 link is written"
    assert "sources" in job["source_path"]
    assert job["mode"] == "quick" and job["format"] == "square"
    # the ingest artifacts exist (fixture adapter) — the job is real
    job_dir = tmp_path / "jobs" / job_id
    assert (job_dir / "proxy.mp4").is_file()


def test_start_project_unknown_source_typed_error(web):
    from clipper import sources as source_svc
    from clipper import vault

    with pytest.raises(source_svc.SourceValidationError):
        vault.start_project_from_source(web["cfg"], "nope123")
    assert _job_rows(web["app"]) == [], "no phantom job on unknown source"


def test_start_project_missing_file_typed_error_no_job(web):
    from clipper import sources as source_svc
    from clipper import vault

    src = _import_source(web)
    # the API row does not ship the path — pull it from the db
    rows = _conn(web["app"])
    try:
        p = rows.execute(
            "SELECT path FROM sources WHERE id = ?", (src["id"],)
        ).fetchone()["path"]
    finally:
        rows.close()
    Path(p).unlink()
    with pytest.raises(source_svc.SourceValidationError):
        vault.start_project_from_source(web["cfg"], src["id"])
    assert _job_rows(web["app"]) == [], "a gone file never starts a project"


def test_start_project_reuses_content_hash_job_and_rebinds(web):
    """M1 dedupe semantics preserved: the SAME source twice yields the
    SAME job (existing M1 contract) and the link stays bound."""
    from clipper import vault

    src = _import_source(web)
    j1 = vault.start_project_from_source(web["cfg"], src["id"])
    j2 = vault.start_project_from_source(web["cfg"], src["id"])
    assert j1 == j2
    assert len(_job_rows(web["app"])) == 1


# ---------------------------------------------------------------------------
# D-SX2-2 — the task kind + runner.
# ---------------------------------------------------------------------------


def test_source_job_runner_registered():
    from clipper.web.queue import default_runners

    assert "source_job" in default_runners()


# ---------------------------------------------------------------------------
# D-SX2-3/4 — the mirror: 404 / 422 / knobs / dedupe / end-to-end.
# ---------------------------------------------------------------------------


def test_mirror_unknown_source_404(web):
    r = web["client"].post("/api/ui/sources/zzzz/job", json={})
    assert r.status_code == 404
    assert r.json()["error"]


def test_mirror_missing_file_422_no_task(web):
    src = _import_source(web)
    rows = _conn(web["app"])
    try:
        p = rows.execute(
            "SELECT path FROM sources WHERE id = ?", (src["id"],)
        ).fetchone()["path"]
    finally:
        rows.close()
    Path(p).unlink()
    r = web["client"].post(f"/api/ui/sources/{src['id']}/job", json={})
    assert r.status_code == 422 and r.json()["error"]
    conn = _conn(web["app"])
    try:
        n = conn.execute(
            "SELECT COUNT(*) FROM tasks WHERE kind = 'source_job'"
        ).fetchone()[0]
    finally:
        conn.close()
    assert n == 0, "a gone source never enqueues a task"


def test_mirror_parses_knobs_via_the_shared_copy(web):
    src = _import_source(web)
    r = web["client"].post(
        f"/api/ui/sources/{src['id']}/job",
        json={"mode": "quick", "format": "square", "niche": "gaming",
              "captions": "no", "client": "Acme"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True and body["task"]
    conn = _conn(web["app"])
    try:
        row = conn.execute(
            "SELECT * FROM tasks WHERE id = ?", (body["task"],)
        ).fetchone()
    finally:
        conn.close()
    assert row["kind"] == "source_job"
    payload = json.loads(row["payload"])
    assert payload["source_id"] == src["id"]
    # parse_job_knobs is the ONE copy — its exact output rides the payload
    assert payload["mode"] == "quick"
    assert payload["format"] == "square"
    assert payload["niche"] == "gaming"
    assert payload["captions"] is False
    assert payload["client"] == "Acme"


def test_mirror_defaults_are_honest(web):
    src = _import_source(web)
    r = web["client"].post(f"/api/ui/sources/{src['id']}/job", json={})
    assert r.status_code == 200
    conn = _conn(web["app"])
    try:
        row = conn.execute(
            "SELECT payload FROM tasks WHERE id = ?", (r.json()["task"],)
        ).fetchone()
    finally:
        conn.close()
    payload = json.loads(row["payload"])
    assert payload["mode"] == "smart"
    assert payload["format"] == "tiktok"
    assert payload["captions"] is True


def test_mirror_duplicate_submit_returns_existing_task_200(web):
    src = _import_source(web)
    r1 = web["client"].post(f"/api/ui/sources/{src['id']}/job", json={})
    r2 = web["client"].post(f"/api/ui/sources/{src['id']}/job", json={})
    assert r1.status_code == 200 and r2.status_code == 200
    assert r2.json()["task"] == r1.json()["task"], "dedupe → the SAME task"
    assert "already queued" in r2.json()["message"]
    conn = _conn(web["app"])
    try:
        n = conn.execute(
            "SELECT COUNT(*) FROM tasks WHERE kind = 'source_job'"
        ).fetchone()[0]
    finally:
        conn.close()
    assert n == 1, "one submit = one task"


def test_end_to_end_mirror_runner_lands_a_linked_job(web):
    src = _import_source(web)
    r = web["client"].post(
        f"/api/ui/sources/{src['id']}/job", json={"mode": "quick"}
    )
    assert r.status_code == 200
    assert web["app"].state.task_queue.run_pending() is True
    rows = _job_rows(web["app"])
    assert len(rows) == 1 and rows[0]["source_id"] == src["id"]
    # O2 handoff: the task row surfaces the created job for the watcher
    conn = _conn(web["app"])
    try:
        task = conn.execute(
            "SELECT status, job_id FROM tasks WHERE id = ?",
            (r.json()["task"],),
        ).fetchone()
    finally:
        conn.close()
    assert task["status"] == "done"
    assert task["job_id"] == rows[0]["job_id"]


# ---------------------------------------------------------------------------
# D-SX2-5 — additive envelope honesty.
# ---------------------------------------------------------------------------


def test_jobs_envelope_rows_carry_source_id(web):
    src = _import_source(web)
    web["client"].post(f"/api/ui/sources/{src['id']}/job", json={})
    web["app"].state.task_queue.run_pending()
    jobs = web["client"].get("/api/ui/jobs").json()["jobs"]
    assert len(jobs) == 1
    assert jobs[0]["source_id"] == src["id"]


def test_studio_envelope_job_head_carries_source_id(web):
    src = _import_source(web)
    web["client"].post(f"/api/ui/sources/{src['id']}/job", json={})
    web["app"].state.task_queue.run_pending()
    job_id = _job_rows(web["app"])[0]["job_id"]
    env = web["client"].get(f"/api/ui/jobs/{job_id}/studio").json()
    assert env["job"]["source_id"] == src["id"]


def test_jobs_without_source_carry_null(web):
    """Pre-SX-2 job intake is untouched: its rows ship source_id null."""
    r = web["client"].post("/api/ui/jobs/new", json={"url": URL})
    assert r.status_code == 200
    web["app"].state.task_queue.run_pending()
    jobs = web["client"].get("/api/ui/jobs").json()["jobs"]
    assert len(jobs) == 1
    assert jobs[0]["source_id"] is None


# ---------------------------------------------------------------------------
# D-SX2-4 — the db dedupe helper.
# ---------------------------------------------------------------------------


def test_queued_task_by_payload_helper(web):
    db = web["app"].state.db
    assert db.queued_task_by_payload("source_job", "source_id", "x") is None
    task_id = db.create_task(
        "source_job", {"source_id": "x", "mode": "smart"}, label="l"
    )
    row = db.queued_task_by_payload("source_job", "source_id", "x")
    assert row is not None and row["id"] == task_id
    assert db.queued_task_by_payload("source_job", "source_id", "y") is None
    db.cancel_task(task_id)
    assert db.queued_task_by_payload("source_job", "source_id", "x") is None


# ---------------------------------------------------------------------------
# D-SX2-6/7/8 — the SPA surface (source-level pins, established pattern).
# ---------------------------------------------------------------------------

UI_SRC = (
    Path(__file__).parent.parent / "src" / "clipper" / "web" / "ui" / "src"
)
DIST_DIR = UI_SRC.parent / "dist"


def _u(name: str) -> str:
    return (UI_SRC / name).read_text(encoding="utf-8")


def test_source_project_actions_component_contract():
    src = _u("components/SourceProjectActions.tsx")
    assert "/api/ui/sources/" in src and "/job" in src, (
        "submits ONLY through the SX-2 mirror (ONE endpoint)"
    )
    assert "RECIPES" in src, "recipe pills/select read lib/recipes.ts (ONE list)"
    # SP-1 (card sources-polish-2026-12-16): the hand button is "Manual"
    # (label + tooltip + toast label) — the old long label broke the
    # card's visual rhythm. The mode=quick SUBMIT payload stays frozen.
    assert "Manual" in src
    assert "Make clips by hand" not in src
    assert "Auto-clip" in src
    assert "quick" in src, "the manual path submits mode=quick (SX-3 law)"
    assert "/api/ui/tasks" in src, "O2 watcher discipline"
    assert "useSourceProject" in src, "the shared hook is exported beside it"


def test_sources_page_mounts_the_actions_and_gates_on_exists():
    src = _u("pages/SourcesPage.tsx")
    assert "SourceProjectActions" in src
    assert "exists" in src, "a vanished file disables the actions"
    assert "?source=" in src or "source=" in src, (
        "the ?source= deep link seeds the focus (D-SX2-6)"
    )


def test_app_routes_sources_query_form():
    src = _u("App.tsx")
    assert 'startsWith("#/sources?' in src or "startsWith('#/sources?" in src


def test_projects_surface_offers_new_project_from_source():
    row = _u("components/JobRow.tsx")
    page = _u("pages/ProjectsPage.tsx")
    assert "onFromSource" in row, "the row/card stay dumb (callback prop)"
    assert "new project from this source" in page.lower() or (
        "new project from source" in page.lower()
    )
    assert "useSourceProject" in page, "ONE hook copy — no second endpoint"


def test_studio_head_links_back_to_the_source():
    src = _u("pages/StudioPage.tsx")
    assert "#/sources?source=" in src
    assert "source_id" in src


def test_api_types_additive_source_id():
    src = _u("lib/api.ts")
    assert "source_id?: string | null" in src


def test_committed_dist_carries_the_sx2_hooks():
    blobs = [
        p.read_text(encoding="utf-8", errors="ignore")
        for p in DIST_DIR.rglob("*.js")
    ]
    joined = "\n".join(blobs)
    # SP-1 re-aim: "Manual" is the shipped label (old "Make clips by
    # hand" string must be GONE from a fresh bundle).
    assert '"Manual"' in joined, "dist is stale — rebuild (SP-1)"
    assert "Make clips by hand" not in joined, "dist is stale — rebuild (SP-1)"


def test_real_dist_still_passes_the_ban_guard():
    """ONE SOURCE since SP-4 triage: tests/webdist.py (was copy-pasted in
    32 lane files, three drifted bodies). The pin stays per-lane; the
    implementation does not."""
    from webdist import assert_dist_ban_clean

    assert_dist_ban_clean()
