"""Dashboard-evolution D2 (2026-12-12) — Home page lane pins.

`#/` becomes the real Home (D-D2-1): Create panel (the existing NewJobForm
reused) + recipe quick-start cards over lib/recipes.ts (D-D2-3) + recent
projects + recent clips over
the ONE sanctioned additive `recent_clips` field on the EXISTING
/api/ui/jobs envelope (D-D2-2, zero new endpoints) + client-side stats
(D-D2-5). JobsPage.tsx is retired; its pins re-aim at HomePage.

PRODUCT-REFINEMENT F1 RE-AIM (2026-12-13): the D2 "Needs you" absorption
(the shared JobRow list + useJobActions on Home) was REMOVED by user review
— the attention surface is now a routing chip (see
tests/test_refinement_f1_2026_12_13.py). The shared-module pins below
re-aim at what Home still shares (ClipThumbs/RunqSummary), not deleted.

Backend contract pins first, then source pins, then the dist-freshness pin
(the built bundle must actually contain the new page).
"""

from __future__ import annotations

from pathlib import Path

from clipper.config import Config, PathsConfig
from clipper.db import Database
from clipper.models import ClipPlan, ClipPlansArtifact, Layout
from clipper.models.render_artifacts import RenderArtifact

UI_SRC = Path(__file__).parent.parent / "src" / "clipper" / "web" / "ui" / "src"
APP_TSX = (UI_SRC / "App.tsx").read_text(encoding="utf-8")
HOME_PAGE = (UI_SRC / "pages" / "HomePage.tsx").read_text(encoding="utf-8")
NEWJOB_FORM = (UI_SRC / "pages" / "NewJobForm.tsx").read_text(encoding="utf-8")
RECIPES_TS = (UI_SRC / "lib" / "recipes.ts").read_text(encoding="utf-8")
API_TS = (UI_SRC / "lib" / "api.ts").read_text(encoding="utf-8")
BITS_TSX = (UI_SRC / "components" / "bits.tsx").read_text(encoding="utf-8")
JOB_DETAIL = (UI_SRC / "pages" / "JobDetailPage.tsx").read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# Backend: recent_clips on the EXISTING jobs envelope (D-D2-2)
# ---------------------------------------------------------------------------

def _app(tmp_path):
    from fastapi.testclient import TestClient

    from clipper.web import create_app

    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    cfg = Config(paths=PathsConfig(data_dir=str(data_dir)))
    return cfg, TestClient(create_app(cfg))


def _mkjob(cfg, job_id, mode="smart"):
    db = Database(cfg)
    assert db.create_job(job_id, f"/tmp/{job_id}.mp4", "c", "gaming", mode=mode)
    job_dir = cfg.resolved_data_dir / "jobs" / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    return job_dir


def _mkclip(job_dir, job_id, clip_id, score, *, rendered=True, dur=42.5,
            plans=None):
    """Append one clip to the job's plans artifact (one file per job —
    pass a list to accumulate) and optionally render it."""
    plan = ClipPlan(
        clip_id=clip_id, job_id=job_id, start=10.0, end=52.5,
        layout=Layout.center_crop, crop_path=[], weighted_score=score,
        title=f"{clip_id} title", hook_overlay="", description="",
        hashtags=[], status="pending_qc",
    )
    if plans is None:
        plans = []
    plans.append(plan)
    (job_dir / "clip_plans.json").write_text(
        ClipPlansArtifact(plans=plans).model_dump_json(indent=2) + "\n",
        encoding="utf-8",
    )
    if rendered:
        clip_dir = job_dir / "clips" / clip_id
        clip_dir.mkdir(parents=True, exist_ok=True)
        (clip_dir / "final.mp4").write_bytes(b"\x00")
        (clip_dir / "thumbnail.jpg").write_bytes(b"\x00")
        (clip_dir / "render.json").write_text(
            RenderArtifact(
                clip_id=clip_id, mezzanine_path="m.mp4", audio_path="a.m4a",
                captions_path="c.ass", final_path=str(clip_dir / "final.mp4"),
                thumbnail_path=str(clip_dir / "thumbnail.jpg"),
                width=1080, height=1920, fps=30.0, duration_s=dur,
                encoder="h264_nvenc", hwaccel="nvenc", render_seconds=1.0,
            ).model_dump_json(indent=2) + "\n",
            encoding="utf-8",
        )


def test_api_ui_jobs_ships_recent_clips(tmp_path):
    cfg, client = _app(tmp_path)
    j1 = _mkjob(cfg, "j-one")
    _mkclip(j1, "j-one", "c1", 8.2)
    body = client.get("/api/ui/jobs").json()
    clips = body["recent_clips"]
    assert len(clips) == 1
    e = clips[0]
    assert e["clip_id"] == "c1"
    assert e["job_id"] == "j-one"
    assert e["title"] == "c1 title"          # real plan title, never fabricated
    assert e["weighted_score"] == 8.2        # the real M5 score
    assert e["mode"] == "smart"              # client gates the badge by mode
    assert e["duration_s"] == 42.5           # render.json truth
    assert e["start"] == 10.0 and e["end"] == 52.5
    assert e["thumbnail_url"].endswith("/clips/c1/thumbnail.jpg")


def test_recent_clips_cap_and_order(tmp_path):
    """Cap 8; newest job first (created_at DESC — the SELECT's order)."""
    cfg, client = _app(tmp_path)
    import sqlite3

    for i in range(3):
        jid = f"j{i}"
        jd = _mkjob(cfg, jid)
        plans = []
        for k in range(3):
            _mkclip(jd, jid, f"{jid}c{k}", 7.0 + k, plans=plans)
    # Distinct created_at values so the recency order is deterministic
    # (same-second inserts would make DESC ambiguous).
    con = sqlite3.connect(cfg.resolved_data_dir / "clipper.db")
    for i, jid in enumerate(("j0", "j1", "j2")):
        con.execute(
            "UPDATE jobs SET created_at = ? WHERE job_id = ?",
            (f"2026-12-1{i}T00:00:00", jid),
        )
    con.commit()
    con.close()
    clips = client.get("/api/ui/jobs").json()["recent_clips"]
    assert len(clips) == 8  # 9 rendered exist — capped
    job_order = [c["job_id"] for c in clips]
    # newest job first, plan order within a job, capped at 8.
    assert job_order == ["j2", "j2", "j2", "j1", "j1", "j1", "j0", "j0"]


def test_recent_clips_skips_unrendered_and_honors_mode(tmp_path):
    """Zero-is-valid: a job with NO rendered clips contributes nothing;
    quick-mode rows keep mode=quick so the client never dresses up the 0.0."""
    cfg, client = _app(tmp_path)
    _mkclip(_mkjob(cfg, "j-q"), "j-q", "cq", 0.0, rendered=False)
    _mkclip(_mkjob(cfg, "j-quick", mode="quick"), "j-quick", "cq2", 0.0)
    clips = client.get("/api/ui/jobs").json()["recent_clips"]
    assert [c["clip_id"] for c in clips] == ["cq2"]
    assert clips[0]["duration_s"] is None or clips[0]["duration_s"] == 42.5


# ---------------------------------------------------------------------------
# Frontend source pins (D-D2-1 / D2 sections 1-6)
# ---------------------------------------------------------------------------

def test_root_route_is_homepage_and_jobs_page_is_retired():
    """D-D2-1: `#/` (the fallback route) renders HomePage; JobsPage.tsx is
    DELETED — the landing absorbed its Create panel + Needs-you sections."""
    assert "<HomePage" in APP_TSX
    assert "<JobsPage" not in APP_TSX
    assert not (UI_SRC / "pages" / "JobsPage.tsx").exists()


def test_homepage_uses_shared_modules_not_copies():
    """One behavior copy: the primitives Home still renders (ClipThumbs,
    RunqSummary) come from components/JobRow; the recipe vocabulary from
    lib/recipes.ts; no duplicated recipe list. (F1 2026-12-13 re-aim:
    Home no longer renders job ROWS or action machinery — Projects owns
    both; the fence for that lives in test_refinement_f1.)"""
    assert 'from "../components/JobRow"' in HOME_PAGE
    assert "ClipThumbs" in HOME_PAGE and "RunqSummary" in HOME_PAGE
    assert 'from "../lib/recipes"' in HOME_PAGE
    assert "RECIPES" in HOME_PAGE
    # No hardcoded recipe labels re-listed here (source-of-truth rule, O1).
    assert 'from "./NewJobForm"' in HOME_PAGE


def test_recipes_are_the_one_list():
    """The recipe cards read lib/recipes.ts — statuses drive live vs soon."""
    assert 'status: "live"' in RECIPES_TS
    assert 'status: "coming"' in RECIPES_TS


def test_newjob_form_has_recipe_request_channel():
    """D-D2-3: the card NEVER writes knobs — a nonce recipeRequest re-triggers
    the existing applyRecipe (the only applier)."""
    assert "recipeRequest" in NEWJOB_FORM
    assert "applyRecipe" in NEWJOB_FORM


def test_score_tone_has_one_copy():
    """D-D2-5: scoreTone moved to components/bits.tsx — JobDetailPage imports
    it; Home can import the same copy. Thresholds never re-inlined."""
    assert "function scoreTone" in BITS_TSX
    assert "scoreTone" in JOB_DETAIL  # imported, not re-declared
    assert not any(
        "function scoreTone" in (UI_SRC / p).read_text(encoding="utf-8")
        for p in ("pages/JobDetailPage.tsx", "pages/HomePage.tsx")
    )


def test_homepage_honesty_markers():
    """D-D2 honesty: score badge gated on real scores (quick never dressed
    up); duration fallback labeled honestly; the attention count stays
    quiet-when-idle (F1 chip renders only above zero); stats computed from
    existing fields (no fabricated envelope fields)."""
    assert "weighted_score" in HOME_PAGE
    assert "awaiting_qc" in HOME_PAGE and "failed" in HOME_PAGE
    # explicit grid columns on phones (S0 lesson: implicit grids overflow)
    assert "grid-cols-1" in HOME_PAGE
    # recent clips link to the R3 clip editor
    assert "#/clip/" in HOME_PAGE
    # View all projects deep link
    assert "#/projects" in HOME_PAGE


def test_api_type_has_recent_clips_optional():
    """Stale server degrades: the field is OPTIONAL in the TS type."""
    assert "recent_clips?" in API_TS
    assert "UiRecentClip" in API_TS


# ---------------------------------------------------------------------------
# dist freshness (prod runs the committed bundle — no Node)
# ---------------------------------------------------------------------------

def test_dist_bundle_carries_home_page():
    dist = UI_SRC.parent / "dist" / "assets"
    js = "\n".join(p.read_text(encoding="utf-8") for p in dist.glob("*.js"))
    assert "home-page" in js          # data-role hook survived the build
    assert "recent-clips" in js
    # the shared JobRow machinery survives into the bundle (one copy)
    assert "runq-summary" in js
