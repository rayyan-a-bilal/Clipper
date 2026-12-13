"""Product-refinement F2 (2026-12-13) — Projects open the studio directly.

Card: docs/spec/cards/product-refinement-2026-12-13.md §F2 + §0.2 ("The
studio is the assembly place. Opening a project opens the studio.").
User directive (2026-12-13 review): the PRIMARY click/title on a project
opens `#/job/<id>/studio`; the QC/job-detail surface stays reachable via
an EXPLICIT secondary action ("QC / job detail") — its retirement is a
separate user-validation lane, so JobDetailPage and the `#/job/<id>`
route are NOT touched here.

Pins are source-level fences (the established pattern) + a dist
freshness guard (prod runs no Node).
"""

from __future__ import annotations

from pathlib import Path

UI_SRC = Path(__file__).parent.parent / "src" / "clipper" / "web" / "ui" / "src"
DIST_DIR = Path(__file__).parent.parent / "src" / "clipper" / "web" / "ui" / "dist"
PROJECTS_PAGE = (UI_SRC / "pages" / "ProjectsPage.tsx").read_text(
    encoding="utf-8"
)
JOB_ROW = (UI_SRC / "components" / "JobRow.tsx").read_text(encoding="utf-8")
HOME_PAGE = (UI_SRC / "pages" / "HomePage.tsx").read_text(encoding="utf-8")
APP_TSX = (UI_SRC / "App.tsx").read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# The grid card: primary IS the studio; QC is the explicit secondary.
# ---------------------------------------------------------------------------

def test_project_card_primary_target_is_the_studio():
    """F2 core: the ProjectCard's primary anchors (media thumbs, clip-count
    tile, title) all point at `#/job/<id>/studio` through ONE named
    variable — no per-anchor drift."""
    assert "const primary = `#/job/${job.job_id}/studio`" in PROJECTS_PAGE
    assert PROJECTS_PAGE.count("href={primary}") >= 3, (
        "thumbs + tile + title must all route through `primary`"
    )


def test_project_card_keeps_qc_as_explicit_secondary():
    """The QC/job-detail surface stays reachable via an explicit named
    secondary action — never deleted here (retirement is user-gated)."""
    assert "const qc = `#/job/${job.job_id}`" in PROJECTS_PAGE
    assert "href={qc}" in PROJECTS_PAGE
    assert "QC / job detail" in PROJECTS_PAGE


def test_project_card_no_duplicate_open_studio_link():
    """The old separate 'open studio →' link is ABSORBED into the primary
    (a card whose primary IS the studio does not also carry a studio
    link — one destination, one copy)."""
    assert "open studio" not in PROJECTS_PAGE


# ---------------------------------------------------------------------------
# The list row: same behavior (JobRow is the Projects list view — it is
# used ONLY by ProjectsPage; Home imports ClipThumbs/RunqSummary, not
# the row), so grid and list agree: primary = studio, secondary = QC.
# ---------------------------------------------------------------------------

def test_job_row_primary_is_studio_with_qc_secondary():
    assert "const primary = `#/job/${job.job_id}/studio`" in JOB_ROW
    assert "const qc = `#/job/${job.job_id}`" in JOB_ROW
    assert "href={primary}" in JOB_ROW
    assert "href={qc}" in JOB_ROW
    assert "QC / job detail" in JOB_ROW


# ---------------------------------------------------------------------------
# Home's recent-projects cards follow §0.2: opening a project (from
# anywhere in the app) opens the studio. Home stays routing-only.
# ---------------------------------------------------------------------------

def test_home_recent_projects_open_the_studio():
    assert (
        "#/job/${encodeURIComponent(j.job_id)}/studio" in HOME_PAGE
    ), "recent-project cards must route to the studio (§0.2)"


# ---------------------------------------------------------------------------
# The retirement gate: the QC surface + its route survive untouched.
# ---------------------------------------------------------------------------

def test_job_detail_surface_and_route_untouched():
    """F2 does NOT retire the QC surface (separate user-validation lane):
    the job-detail route family and the JobDetailPage stay wired."""
    assert "/^#\\/job\\/([^/]+)$/" in APP_TSX or "#/job/" in APP_TSX
    job_detail = (UI_SRC / "pages" / "JobDetailPage.tsx")
    assert job_detail.is_file(), "JobDetailPage must not be deleted by F2"


# ---------------------------------------------------------------------------
# Committed dist freshness (prod runs no Node).
# ---------------------------------------------------------------------------

def test_committed_dist_carries_the_f2_navigation():
    blobs = [
        p.read_text(encoding="utf-8", errors="ignore")
        for p in DIST_DIR.rglob("*.js")
    ]
    joined = "\n".join(blobs)
    assert "QC / job detail" in joined, "dist is stale — rebuild"
    assert "/studio" in joined, "dist is stale — rebuild (studio targets)"
