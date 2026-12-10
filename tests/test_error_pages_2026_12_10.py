"""Audit 2026-12-10 lane U1 — designed error pages + clip-detail 404 (F1/F10).

Card: docs/spec/cards/ui-audit-2026-12-10.md §5 (P0 F1, P2 F10).

- F1: a clip DB row whose job has NO clip_plans.json must answer a designed
  404 — never the AttributeError 500 it produced before.
- F10: browser navigations (Accept: text/html) get a designed error page
  built on base.html; htmx requests keep the flash-fragment contract
  (HX-Retarget: #flash); every other client keeps the JSON contract.
- Unhandled exceptions render the designed 500 page for browsers.
- The media 404/traversal status contract is untouched.

CPU-only: temp data dir + temp DB; no assets tree needed (the loaders'
ValueError is swallowed by _load_best_effort).
"""

import pytest
from fastapi.testclient import TestClient

from clipper.config import Config, PathsConfig
from clipper.db import Database
from clipper.web.app import create_app

JOB = "job-u1-a"
CLIP = f"{JOB}-clip01"

HTML_ACCEPT = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}
HX_HEADERS = {"HX-Request": "true", **HTML_ACCEPT}


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)


@pytest.fixture
def app(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    cfg = Config(paths=PathsConfig(data_dir=str(data)))
    application = create_app(cfg, assets_dir=tmp_path / "no-assets")
    db = Database(cfg)
    assert db.create_job(JOB, "/tmp/u1.mp4", "client", "science")
    conn = db.get_connection()
    # A clip DB row with NO clip_plans.json on disk — the F1 scenario.
    conn.execute(
        "INSERT INTO clips (clip_id, job_id, status) VALUES (?, ?, 'pending_qc')",
        (CLIP, JOB),
    )
    conn.commit()
    conn.close()
    return application


# ---------------------------------------------------------------- F10 ------


def test_html_navigation_404_renders_designed_page(app):
    client = TestClient(app)
    r = client.get("/jobs/nope-none", headers=HTML_ACCEPT)
    assert r.status_code == 404
    # Designed page: base chrome + the concrete message + a way back.
    assert "unknown job: nope-none" in r.text
    assert 'href="/"' in r.text
    # Studio overhaul V1: the shell is the sidebar layout now — pin the
    # shell marker (was "topbar", which V1 replaced).
    assert 'class="shell"' in r.text  # base.html shell present


def test_default_accept_keeps_the_json_contract(app):
    client = TestClient(app)
    r = client.get("/jobs/nope-none")
    assert r.status_code == 404
    assert r.json()["detail"] == "unknown job: nope-none"


def test_htmx_request_keeps_the_flash_fragment_contract(app):
    client = TestClient(app)
    r = client.get("/jobs/nope-none", headers=HX_HEADERS)
    assert r.status_code == 404
    assert r.headers.get("HX-Retarget") == "#flash"
    assert "flash-err" in r.text
    assert "unknown job" in r.text


def test_unhandled_exception_renders_designed_500_for_browsers(app):
    @app.get("/boom-u1", include_in_schema=False)
    async def boom():  # pragma: no cover - exercised via the handler
        raise RuntimeError("kaboom")

    client = TestClient(app, raise_server_exceptions=False)
    r = client.get("/boom-u1", headers=HTML_ACCEPT)
    assert r.status_code == 500
    assert "500" in r.text
    # The raw exception text never leaks into the page.
    assert "kaboom" not in r.text


def test_media_404_status_contract_unchanged(app):
    client = TestClient(app)
    assert client.get("/media/does-not-exist.bin").status_code == 404


# ---------------------------------------------------------------- F1 -------


def test_clip_missing_clip_plans_is_designed_404_not_500(app):
    client = TestClient(app, raise_server_exceptions=False)
    r = client.get(f"/clips/{CLIP}", headers=HTML_ACCEPT)
    assert r.status_code == 404
    assert "clip_plans.json" in r.text
    # ...and the JSON contract holds for non-browser clients.
    r2 = client.get(f"/clips/{CLIP}")
    assert r2.status_code == 404
    assert "clip_plans.json" in r2.json()["detail"]
