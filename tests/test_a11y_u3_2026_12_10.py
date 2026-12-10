"""Audit 2026-12-10 lane U3 — a11y + chrome contracts (F3/F4/F12/F13).

Pins the things a future restyle must not silently undo:
- exactly one <h1> per detail page (the .pagetitle id row);
- the job tabs are a REAL tab pattern (panels have id/role/aria-labelledby);
- the primary links live in a labelled <nav> landmark + skip-to-content;
- chrome identity: favicon + theme-color + the "clipper QC —" title prefix.

CPU-only: temp data dir + fixture job row.
"""

import pytest
from fastapi.testclient import TestClient

from clipper.config import Config, PathsConfig
from clipper.db import Database
from clipper.web.app import create_app

JOB = "job-u3-a"


@pytest.fixture
def client(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    cfg = Config(paths=PathsConfig(data_dir=str(data)))
    app = create_app(cfg, assets_dir=tmp_path / "no-assets")
    db = Database(cfg)
    assert db.create_job(JOB, "/tmp/u3.mp4", "client", "science")
    return TestClient(app)


def test_detail_pages_have_exactly_one_h1(client):
    for path in (f"/jobs/{JOB}",):
        html = client.get(path).text
        assert html.count("<h1") == 1
        # V2: the job h1 carries `pagetitle jobtitle` — pin the class
        # contract, not the exact attribute string.
        assert "pagetitle" in html.split("<h1", 1)[1][:60]


def test_topbar_nav_is_a_labelled_landmark_with_skip_link(client):
    html = client.get("/").text
    # Studio overhaul V1 (2026-12-10): the landmark moved from the topbar
    # into the sidebar — same role, same class contract (`navgroup`),
    # now with the sidebar modifier. Pin the CONTRACT, not the position.
    assert 'class="navgroup sbnav" aria-label="primary"' in html
    assert 'class="skip" href="#main"' in html
    assert '<main id="main">' in html


def test_job_tabs_wire_controls_to_panels(client):
    html = client.get(f"/jobs/{JOB}").text
    for tab in ("clips", "registry", "settings"):
        assert f'id="tabpanel-{tab}" role="tabpanel"' in html
        assert f'aria-labelledby="jobtab-{tab}"' in html
        # the tab button's aria-controls now resolves to a real element
        assert f'aria-controls="tabpanel-{tab}"' in html


def test_chrome_identity_favicon_theme_color_title(client):
    html = client.get("/").text
    # Studio V1: canvas moved #000 → #09090B (layered dark surfaces)
    assert '<meta name="theme-color" content="#09090b">' in html
    assert 'rel="icon"' in html and "image/svg+xml" in html
    assert "<title>clipper QC — jobs</title>" in html


def test_titles_share_the_brand_prefix(client):
    html = client.get(f"/jobs/{JOB}").text
    assert "<title>clipper QC — " in html


def test_logo_kit_favicon_and_sidebar_mark(client):
    """2026-12-10 logo kit: the data-URI placeholder favicon is replaced
    by the real ClipperQC asset, and the sidebar wordmark carries the
    symbol mark. Pins the CONTRACT (asset paths + element), not pixels."""
    html = client.get("/").text
    assert 'href="/static/clipperqc-favicon.svg"' in html
    assert 'class="brandmark" src="/static/clipperqc-symbol.svg"' in html
    # both assets actually serve (200 + svg)
    for name in ("clipperqc-favicon.svg", "clipperqc-symbol.svg"):
        r = client.get(f"/static/{name}")
        assert r.status_code == 200, name
        assert "svg" in r.headers.get("content-type", "")
