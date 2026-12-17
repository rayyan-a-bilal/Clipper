"""Dashboard-evolution D1 — My Projects page (loop lane D1, 2026-12-12).

Pins the D1 decisions (card `docs/spec/dashboard-evolution-2026-12-12.md`
§D1, D-D1-1…5): `#/projects` upgrades to a dedicated ProjectsPage while
`#/` was the JobsPage until D2 reworked it into Home (D-D2-1 re-aimed
these pins); the ONE sanctioned additive
envelope field (`client`, D-D1-2); the shared JobRow/actions module
(D-D1-3 — no second behavior copy); the client-side filter/sort vocabulary
(D-D1-4); and the committed-dist freshness guard (prod runs no Node).
"""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from clipper.config import Config, PathsConfig
from clipper.db import Database
from clipper.web import create_app

UI_SRC = Path("src/clipper/web/ui/src")
DIST_DIR = Path("src/clipper/web/ui/dist")
# D-D2-1: JobsPage.tsx is retired — the landing absorbed its Create
# panel + Needs-you sections; the shared-module pins follow HomePage.
JOBS_PAGE = (UI_SRC / "pages" / "HomePage.tsx").read_text(encoding="utf-8")
APP = (UI_SRC / "App.tsx").read_text(encoding="utf-8")
API = (UI_SRC / "lib" / "api.ts").read_text(encoding="utf-8")
JOB_ROW = (UI_SRC / "components" / "JobRow.tsx").read_text(encoding="utf-8")
PROJECTS_PAGE = (UI_SRC / "pages" / "ProjectsPage.tsx").read_text(encoding="utf-8")


# ---------------------------------------------------------------- D-D1-2 envelope


def _cfg(tmp_path) -> Config:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    cfg = Config(paths=PathsConfig(data_dir=str(data_dir)))
    cfg.web.auth = False
    return cfg


def test_api_ui_jobs_ships_client(tmp_path):
    # D-D1-2: lane-time verification found `client` missing from the
    # envelope while the jobs table HAS the column — the ONE sanctioned
    # additive field (the projects grid chips + search need it).
    cfg = _cfg(tmp_path)
    client = TestClient(create_app(cfg))
    db = Database(cfg)  # seed AFTER create_app (startup reconcile)
    assert db.create_job("job-d1-a", "/tmp/d1-a.mp4", "client-acme", "science")

    row = next(
        j for j in client.get("/api/ui/jobs").json()["jobs"]
        if j["job_id"] == "job-d1-a"
    )
    assert row["client"] == "client-acme"


def test_uijob_type_carries_client_optionally():
    # Optional so a stale server degrades to no-chip, never a blank page
    # (the rendered_count/thumbs precedent).
    assert "client?" in API


# ---------------------------------------------------------------- D-D1-1 routing


def test_projects_route_renders_projects_page_and_root_stays_jobs():
    assert '"#/projects"' in APP
    assert "<ProjectsPage" in APP, "App.tsx must render ProjectsPage at #/projects"
    # D-D2-1 (re-aim): the root fallback is now the real Home.
    assert "<HomePage" in APP


# ---------------------------------------------------------------- D-D1-3 shared module


def test_job_row_is_one_shared_copy():
    # The row + actions live in ONE module both pages consume — no second
    # copy of the RUN/RE-RUN/delete behavior (drift fence). SP-10
    # (D-SP10-7): JobRow is now `export const JobRow = forwardRef<…>`
    # (the framer grid-item conversion) — the ONE-SHARED-COPY law is
    # unchanged: it is still exported from THIS module and nowhere else.
    assert "export const JobRow = forwardRef" in JOB_ROW
    assert "export function ClipThumbs" in JOB_ROW
    assert "export function useJobActions" in JOB_ROW
    assert 'from "../components/JobRow"' in JOBS_PAGE
    assert 'from "../components/JobRow"' in PROJECTS_PAGE
    # the old inline copies are GONE from the consuming pages:
    assert "function JobRow(" not in JOBS_PAGE
    assert "function ClipThumbs(" not in JOBS_PAGE
    # the delete mirror endpoint exists in exactly the shared module:
    assert "/delete" in JOB_ROW
    assert "jobs/${encodeURIComponent(job.job_id)}/delete" not in JOBS_PAGE


def test_run_action_state_is_shared():
    # The RUN-gating derivation (C1/P5c: queued-and-not-enqueued, waiting
    # badge, RE-RUN on failed) is ONE pure helper; the grid card consumes
    # the shared JobActions component that sits on top of it.
    assert "export function runActionState" in JOB_ROW
    assert "JobActions" in PROJECTS_PAGE


# ---------------------------------------------------------------- D-D1-4 view layer


def test_projects_page_view_toggle_persists():
    assert "clipper.ui.projectsview" in PROJECTS_PAGE
    assert '"grid"' in PROJECTS_PAGE and '"list"' in PROJECTS_PAGE


def test_projects_page_filter_vocabulary():
    # D-D1-4: the attention groups become filters — same state-set
    # vocabulary as the old jobs-list groupJobs (unknown states stay under
    # All — the D2 re-aim kept the discipline).
    for label in ("All", "Needs you", "In flight", "Done", "Failed"):
        assert label in PROJECTS_PAGE, f"missing filter chip {label!r}"
    for state in ("awaiting_qc", "failed", "queued", "running", "done"):
        assert state in PROJECTS_PAGE, f"missing state {state!r} in filters"


def test_projects_page_sort_and_search():
    for label in ("Newest", "Oldest", "Most clips"):
        assert label in PROJECTS_PAGE, f"missing sort option {label!r}"
    # client-side search over title/client/niche (D-D1-4)
    assert "niche" in PROJECTS_PAGE and "client" in PROJECTS_PAGE


def test_projects_page_has_no_intake_form():
    # D-D1-4: intake is Home's job (D2); Projects is management-only.
    assert "NewJobForm" not in PROJECTS_PAGE


def test_projects_page_has_honest_empty_states():
    # zero-is-valid: "no projects yet" (links to the #/ intake) AND the
    # filter-miss state — never a blank page, never fabricated rows.
    lowered = PROJECTS_PAGE.lower()
    assert "no projects yet" in lowered
    assert "no projects match" in lowered


def test_projects_page_keeps_polling_discipline():
    # M12-5: 2.5 s cadence ONLY while a run is in flight (dbBusy || runq).
    assert "2500" in PROJECTS_PAGE
    assert "runq" in PROJECTS_PAGE


# ---------------------------------------------------------------- dist freshness


def test_committed_dist_carries_the_projects_page():
    blobs = [
        p.read_text(encoding="utf-8", errors="ignore") for p in DIST_DIR.rglob("*.js")
    ]
    joined = "\n".join(blobs)
    assert "clipper.ui.projectsview" in joined, "dist is stale — rebuild"
    assert "Most clips" in joined, "dist is stale — rebuild (sort options)"
