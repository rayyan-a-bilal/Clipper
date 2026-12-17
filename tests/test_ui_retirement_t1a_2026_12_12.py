"""T1a pins — the classic GET surface is RETIRED (card ui-retirement-2026-12-12).

The React SPA (`/ui`) is the only UI. This file pins the retirement contract:

- every classic GET page/partial answers 404 (the SPA never GETs them —
  T0 §G.2 verified parity before this lane);
- ``GET /`` is a pure landing REDIRECT to ``/ui`` (judgment: the card
  deletes the jobs PAGE, not the front door — a bare-host visit must not
  404);
- the kept server-rendered surface still works: ``/login`` (auth on),
  the designed error pages, ``/media``, ``/api/fonts``, ``/api/styles``,
  ``/ui`` itself;
- the classic templates/JS are GONE from disk and the slim ``base.html``
  references nothing deleted (no htmx, no sidebar nav, no pollers).

POST routes are NOT touched here — that is T1mirror/T1b (card §B/§C).
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from clipper.config import Config, PathsConfig, WebConfig
from clipper.db import Database
from clipper.web import create_app

WEB = Path(__file__).resolve().parents[1] / "src/clipper/web"
JOB = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
CLIP = JOB + "-c0001-0001"

DEAD_GET_ROUTES = [
    f"/jobs/{JOB}",
    f"/clips/{CLIP}",
    f"/candidates/{JOB}",
    "/posts",
    f"/clips/{CLIP}/posting",
    "/gpu",
    "/users",
    "/partials/joblist",
    f"/partials/jobdetail/{JOB}",
    f"/partials/jobdetail_clips/{JOB}",
    f"/partials/jobtabs/{JOB}/clips",
    "/partials/tasks",
    "/api/status",
]

DEAD_TEMPLATES = [
    "jobs.html",
    "job_detail.html",
    "clip_detail.html",
    "clip_posting.html",
    "candidates.html",
    "posts.html",
    "gpu.html",
    "users.html",
    "partials/joblist.html",
    "partials/jobdetail_head.html",
    "partials/jobdetail_clips.html",
    "partials/jobdetail_pipeline.html",
    "partials/jobregistry.html",
    "partials/jobsettings.html",
    "partials/jobtabs_bar.html",
    "partials/newjob_mode.html",
    "partials/tasktray.html",
]

DEAD_STATIC = [
    "htmx.min.js",
    "hxflash.js",
    "mutations.js",
    "pipewrap.js",
    "gpumon.js",
    "jobtabs.js",
    "jobgroups.js",
    "viewmode.js",
    "livepoll.js",
    "registry.js",
    "users.js",
]

KEPT_STATIC = ["auth.js", "app.css", "clipperqc-favicon.svg", "clipperqc-symbol.svg"]

KEPT_TEMPLATES = ["base.html", "error.html", "login.html", "partials/_ui.html"]


def _client(auth: bool = False) -> TestClient:
    tmp = Path(tempfile.mkdtemp())
    (tmp / "data").mkdir(parents=True, exist_ok=True)
    cfg = Config(paths=PathsConfig(data_dir=str(tmp / "data")),
                 web=WebConfig(auth=auth))
    return TestClient(create_app(cfg))


def _mkjob() -> None:
    """One job row so a 404 below can never be a fixture artifact."""
    tmp = Path(tempfile.mkdtemp())
    (tmp / "data").mkdir(parents=True, exist_ok=True)
    cfg = Config(paths=PathsConfig(data_dir=str(tmp / "data")),
                 web=WebConfig(auth=False))
    db = Database(cfg)
    assert db.create_job(JOB, "/tmp/x.mp4", "c", "n")


# ---------------------------------------------------------------------------
# dead classic GET surface
# ---------------------------------------------------------------------------

def test_classic_get_routes_are_404():
    client = _client()
    for url in DEAD_GET_ROUTES:
        r = client.get(url)
        assert r.status_code == 404, f"{url} still answers {r.status_code}"


def test_root_redirects_to_the_spa():
    """The front door survives as a pure redirect — the jobs PAGE is gone."""
    client = _client()
    r = client.get("/", follow_redirects=False)
    assert r.status_code in (302, 303, 307, 308)
    assert r.headers["location"] == "/ui"


# ---------------------------------------------------------------------------
# kept surface still answers
# ---------------------------------------------------------------------------

def test_ui_shell_and_read_apis_still_answer():
    client = _client()
    assert client.get("/ui").status_code == 200
    assert client.get("/api/fonts").status_code == 200
    assert client.get("/api/styles").status_code == 200


def test_login_page_still_server_rendered():
    client = _client(auth=True)
    r = client.get("/login")
    assert r.status_code == 200
    assert "sign in" in r.text.lower()


def test_error_page_still_designed_and_htmx_free():
    client = _client()
    r = client.get("/definitely/not/here", headers={"Accept": "text/html"})
    assert r.status_code == 404
    assert "text/html" in r.headers["content-type"]
    # slim base: no htmx, no sidebar, no poller scripts
    assert "/static/htmx.min.js" not in r.text
    assert "/static/pipewrap.js" not in r.text
    assert "/static/livepoll.js" not in r.text
    # kept chrome
    assert "/static/app.css" in r.text
    assert "/static/clipperqc-favicon.svg" in r.text
    # JSON clients keep the FastAPI contract
    rj = client.get("/definitely/not/here", headers={"Accept": "application/json"})
    assert rj.status_code == 404
    assert "detail" in rj.json()


# ---------------------------------------------------------------------------
# disk contract — deleted files are gone, kept files stay
# ---------------------------------------------------------------------------

def test_dead_templates_deleted_from_disk():
    for rel in DEAD_TEMPLATES:
        assert not (WEB / "templates" / rel).exists(), f"{rel} still on disk"


def test_kept_templates_on_disk():
    for rel in KEPT_TEMPLATES:
        assert (WEB / "templates" / rel).exists(), f"{rel} missing"


def test_dead_static_deleted_from_disk():
    for name in DEAD_STATIC:
        assert not (WEB / "static" / name).exists(), f"{name} still on disk"


def test_kept_static_on_disk():
    for name in KEPT_STATIC:
        assert (WEB / "static" / name).exists(), f"{name} missing"


def test_tabs_lane_file_is_gone():
    assert not (WEB / "tabs.py").exists()


# ---------------------------------------------------------------------------
# T1a amendment (2026-12-12, user: "Remove Classic UI button on bottom
# left") — the classic-UI escape hatches are dead loops after the sweep:
# the sidebar button pointed at "/" (which 307s BACK to /ui), the job
# page's "classic page" link and the dock's "job" link pointed at
# retired routes. All three are gone or re-aimed at SPA routes.
# ---------------------------------------------------------------------------

UI_SRC = WEB / "ui" / "src"


def test_no_classic_ui_escape_hatches_in_spa_source():
    # SP-5 re-aim: the nav grammar lives in the right-edge drawer now.
    drawer = (UI_SRC / "components" / "NavDrawer.tsx").read_text()
    assert "Classic UI" not in drawer
    job_page = (UI_SRC / "pages" / "JobDetailPage.tsx").read_text()
    assert "classic page" not in job_page
    dock = (UI_SRC / "components" / "ActivityDock.tsx").read_text()
    # the dock's job link now rides the SPA route, not the retired page
    assert '#/job/' in dock
    assert "classic UI" not in dock.lower()


def test_built_bundle_has_no_classic_ui_links():
    import glob

    blobs = [open(p, encoding="utf-8", errors="replace").read()
             for p in glob.glob(str(WEB / "ui" / "dist" / "assets" / "*.js"))]
    assert blobs, "dist bundle missing — run npm run build"
    for blob in blobs:
        assert "Classic UI" not in blob
