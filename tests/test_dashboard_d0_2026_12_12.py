"""Dashboard-evolution D0 — sidebar IA / nav refresh (loop lane D0, 2026-12-12).

Pins the nav grammar (card `docs/spec/dashboard-evolution-2026-12-12.md`
§D0 decisions D-D0-1…4): section headings, the six real nav items, the
interim route mapping (``#/projects`` + ``#/assets`` live, ``#/`` untouched),
the identity chip on real ``/api/ui/me`` data, and the fake-Opus-items fence.
Source-level pins — the sidebar is TSX; the dist freshness pin guards the
committed build (prod runs no Node).
"""

from __future__ import annotations

from pathlib import Path

import pytest

UI_SRC = Path("src/clipper/web/ui/src")
# SP-5 re-aim (D-SHAFT-1): the nav grammar moved from the retired left
# rail into the right-edge click drawer — same labels/hrefs/chip, new home.
SIDEBAR = (UI_SRC / "components" / "NavDrawer.tsx").read_text(encoding="utf-8")
APP = (UI_SRC / "App.tsx").read_text(encoding="utf-8")
DIST_DIR = Path("src/clipper/web/ui/dist")


# ---------------------------------------------------------------- D-D0-1 grammar


def test_sidebar_has_the_three_section_headings():
    for heading in ("Create", "Post", "System"):
        assert heading in SIDEBAR, f"missing section heading {heading!r}"


def test_sidebar_nav_items_and_hrefs():
    # label + href pairs — the full grammar per the card (D-D0-1).
    for label, href in [
        ("Home", '"#/"'),
        ("My Projects", '"#/projects"'),
        ("Asset Library", '"#/assets"'),
        ("Outbox", '"#/posts"'),
        ("GPUs", '"#/gpu"'),
        ("Users", '"#/users"'),
    ]:
        assert label in SIDEBAR, f"missing nav label {label!r}"
        assert href in SIDEBAR, f"missing nav href {href}"


def test_app_routes_projects_and_assets_and_keeps_root():
    # D-D0-1: new routes live; the root fallback stays valid — D-D2-1
    # reworked it from the jobs list into the real Home (re-aimed).
    assert '"#/projects"' in APP, "App.tsx must route #/projects"
    assert '"#/assets"' in APP, "App.tsx must route #/assets"
    # the catch-all renders Home (redirect-free #/, D2)
    assert "<HomePage" in APP


def test_no_fake_opus_nav_items():
    # Card §4E rule: no Calendar / Analytics / Social-accounts / API-access
    # nav entries — no backend exists for any of them. Token scan on the
    # sidebar source (labels live there; the words must not appear at all).
    lowered = SIDEBAR.lower()
    for banned in ("calendar", "analytics", "social", "api access", "api-access"):
        assert banned not in lowered, f"fake nav token {banned!r} in Sidebar.tsx"


# ---------------------------------------------------------------- D-D0-2 identity


def test_identity_chip_reads_the_existing_me_endpoint():
    # The chip rides the EXISTING /api/ui/me fetch (already used for admin
    # gating) — username + role rendered from it, never hardcoded.
    assert "/api/ui/me" in SIDEBAR
    assert "me.username" in SIDEBAR or "me?.username" in SIDEBAR
    assert "me.role" in SIDEBAR or "me?.role" in SIDEBAR
    assert "ClipperQC" in SIDEBAR  # brand survives


def test_identity_chip_fabricates_nothing():
    lowered = SIDEBAR.lower()
    for banned in ("team", "plan tier", "pro plan", "workspace plan"):
        assert banned not in lowered, f"fabricated identity token {banned!r}"


# ---------------------------------------------------------------- D-D0-4 re-aims


@pytest.mark.parametrize(
    "relpath",
    # CF-5 re-aim (D-CF-5-5): the editor page died; its redirect shim
    # is the surface that must keep sending users back to #/projects.
    ["src/pages/JobDetailPage.tsx", "src/components/ClipRedirect.tsx"],
)
def test_back_links_reaimed_at_projects(relpath: str):
    src = (UI_SRC.parent / relpath).read_text(encoding="utf-8")
    assert '"#/projects"' in src, f"{relpath}: back link not re-aimed at #/projects"
    assert 'href="#/"' not in src, f"{relpath}: stale #/ back link remains"


# ---------------------------------------------------------------- dist freshness


def test_committed_dist_carries_the_new_routes():
    # prod runs no Node — the committed bundle must contain the new routes
    # (a stale dist would ship the old nav grammar).
    blobs = [
        p.read_text(encoding="utf-8", errors="ignore") for p in DIST_DIR.rglob("*.js")
    ]
    joined = "\n".join(blobs)
    assert "#/projects" in joined, "dist is stale — rebuild (no #/projects route)"
    assert "#/assets" in joined, "dist is stale — rebuild (no #/assets route)"
    assert "My Projects" in joined, "dist is stale — rebuild (old nav labels)"
