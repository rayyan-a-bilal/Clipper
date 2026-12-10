"""M9g — interactive dashboard mutation tests (docs/spec/m9.md, M9g card).

CPU-only: temp data dir, temp DB, fixture asset tree. No GPU, no Ollama,
no real ffmpeg (render/rerender happy paths are M9e's tests; here we test
the ROUTE surface — contracts, status codes, HX headers, state round-
trips, UI presence).

Surface under test (M9g card, "route + UI" + m9-13):
- clip routes  : approve / reject / trim / caption / layout / metadata /
                 rerender / preview — status codes + HX-Redirect (OK) /
                 HX-Retarget #flash (error) + exact state round-trips
- job routes   : batch-apply (PHASE 1 diff → PHASE 2 confirm) / undo /
                 force-select — including m9-13's one-step undo +
                 atomic snapshot semantics
- status codes : 404 unknown clip/job (BEFORE form 422), 422 validation
                 text verbatim, 409 worker-lock conflict, 405 on the
                 legacy GET routes (M9f)
- UI surface   : job page (batch checkbox per clip + batch-fields +
                 gate with NO inputs + force-select + undo), clip page
                 (edit panel data-attrs, CSS stage, RESET-TO-INHERIT),
                 mutations.js shipped, /fonts/<file> traversal refused
"""

from __future__ import annotations

import json
import re
import sqlite3
from html import unescape
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from clipper.adapters import qc as qc_adapters
from clipper.config import Config, PathsConfig
from clipper.db import Database
from clipper.models import (
    Candidate,
    CandidatesArtifact,
    CaptionOverrides,
    ClipDecision,
    ClipPlan,
    ClipPlansArtifact,
    JobReport,
    Layout,
    RenderArtifact,
    RenderHistory,
    RenderVersion,
    ScoredClip,
    ScoresArtifact,
    SelectionArtifact,
    StylePreset,
)
from clipper.web import create_app
from clipper.worker import worker_lock

JOB = "jobg"
C1 = f"{JOB}-clip01"
C2 = f"{JOB}-clip02"
CAND_SELECTED = f"{JOB}-cand01"
CAND_GATED = f"{JOB}-cand02"

VIDEO_BYTES = b"0123456789ABCDEF"
THUMB_BYTES = b"THUMB-JPG-BYTES"

# ---------------------------------------------------------------------------
# Fixture builders (same shape as tests/test_m9f_web.py — CPU only)
# ---------------------------------------------------------------------------

def _write(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = payload if isinstance(payload, str) else payload.model_dump_json(indent=2)
    path.write_text(text if text.endswith("\n") else text + "\n", encoding="utf-8")

def _make_assets(assets: Path) -> None:
    (assets / "fonts").mkdir(parents=True)
    (assets / "fonts" / "inventory.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "fonts": [
                    {
                        "file": "Montserrat-ExtraBold.ttf",
                        "family": "Montserrat ExtraBold",
                        "stem": "Montserrat-ExtraBold",
                        "fallback_used": False,
                    },
                ],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (assets / "fonts" / "Montserrat-ExtraBold.ttf").write_bytes(b"\x00\x01\x02FAKETTF")
    (assets / "styles").mkdir()
    (assets / "styles" / "default.json").write_text(
        StylePreset(schema_version=1, id="default", label="Default",
                    caption=CaptionOverrides(size=80), layout=None
                    ).model_dump_json(indent=2)
        + "\n",
        encoding="utf-8",
    )
    (assets / "styles" / "compact.json").write_text(
        StylePreset(
            schema_version=1, id="compact", label="Compact",
            caption=CaptionOverrides(size=64, margin_v=300,
                                     burn_in="captions_only"),
            layout=None,
        ).model_dump_json(indent=2)
        + "\n",
        encoding="utf-8",
    )
    (assets / "safe_zones.json").write_text(
        json.dumps(
            {"tiktok": {"margin_v": 600, "safe_top": 420, "safe_right": 320},
             "shorts": {"margin_v": 500, "safe_top": 360, "safe_right": 260}},
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

def _plan(clip_id: str, start: float, end: float, score: float) -> ClipPlan:
    return ClipPlan(
        clip_id=clip_id, job_id=JOB, start=start, end=end,
        layout=Layout.center_crop, crop_path=[], weighted_score=score,
        title=f"clip {clip_id}", hook_overlay="hook",
        description="desc", hashtags=["#science"],
        style_id="compact",
        caption_overrides=CaptionOverrides(size=70),
        layout_overrides=None,
        status="pending_qc",
    )

def _seed(env_env: dict) -> None:  # noqa: ANN001 — fixture glue

    data: Path = env_env["data"]
    job_dir = data / "jobs" / JOB

    _write(
        job_dir / "candidates.json",
        CandidatesArtifact(schema_version=1, candidates=[
            Candidate(cand_id=CAND_SELECTED, start=30.0, end=62.0,
                      sentence_range=(1, 2), cheap_score=5.0),
            Candidate(cand_id=CAND_GATED, start=100.0, end=132.0,
                      sentence_range=(3, 4), cheap_score=4.0),
        ]),
    )
    _write(
        job_dir / "scores.json",
        ScoresArtifact(schema_version=1, model="fixture-llm", scores=[
            ScoredClip(cand_id=CAND_SELECTED, hook=4, payoff=4, self_contained=3,
                       emotion=4, clarity=4, suggested_in=31.0, suggested_out=45.0),
            ScoredClip(cand_id=CAND_GATED, hook=2, payoff=2, self_contained=2,
                       emotion=3, clarity=3, suggested_in=101.0, suggested_out=115.0),
        ]),
    )
    _write(
        job_dir / "selection.json",
        SelectionArtifact(schema_version=1, decisions=[
            ClipDecision(cand_id=CAND_SELECTED, weighted=0.78, eligible=True,
                         gate_reasons=[], suppressed_by=None, selected=True,
                         cut_reject_reason=None, refined_start=30.0, refined_end=62.0),
            ClipDecision(cand_id=CAND_GATED, weighted=0.31, eligible=False,
                         gate_reasons=["weighted < 0.8 (0.31)"],
                         suppressed_by=None, selected=False,
                         cut_reject_reason=None),
        ]),
    )
    plans = [_plan(C1, 30.0, 62.0, 0.78), _plan(C2, 100.0, 132.0, 0.31)]
    qc_adapters.write_clip_plans(
        job_dir, ClipPlansArtifact(schema_version=1, plans=plans)
    )

    _write(
        job_dir / "report.json",
        JobReport(schema_version=1, job_id=JOB, state="awaiting_qc",
                  clip_count=2, started_at="2026-11-28T11:00:00",
                  finished_at="2026-11-28T11:20:00", error=None),
    )

    # M2b sentences — required by metadata regeneration (LLM input)
    from clipper.models import Sentence, SentencesArtifact
    _write(
        job_dir / "sentences.json",
        SentencesArtifact(schema_version=1, sentences=[
            Sentence(
                start=30.5, end=34.0, text="Here is the hook sentence.",
                word_idx=(0, 4),
            ),
            Sentence(
                start=40.0, end=45.5, text="Here is the payoff sentence.",
                word_idx=(0, 4),
            ),
        ]),
    )

    # M9e artifacts so the clip detail page (and preview route) have a
    # render to point at.
    clip1 = job_dir / "clips" / C1
    clip1.mkdir(parents=True)
    (clip1 / "final.mp4").write_bytes(VIDEO_BYTES)
    (clip1 / "thumbnail.jpg").write_bytes(THUMB_BYTES)
    (clip1 / "mezzanine.mp4").write_bytes(VIDEO_BYTES)
    (clip1 / "captions.ass").write_text("fake ass\n", encoding="utf-8")
    _write(
        clip1 / "render.json",
        RenderArtifact(
            schema_version=1, clip_id=C1,
            mezzanine_path=str(clip1 / "mezzanine.mp4"),
            audio_path=str(clip1 / "audio.m4a"),
            captions_path=str(clip1 / "captions.ass"),
            final_path=str(clip1 / "final.mp4"),
            thumbnail_path=str(clip1 / "thumbnail.jpg"),
            width=1080, height=1080, fps=30.0, duration_s=32.0,
            encoder="libx264", hwaccel="none", render_seconds=12.3,
        ),
    )
    _write(
        clip1 / "render_history.json",
        RenderHistory(
            schema_version=1, clip_id=C1,
            versions=[RenderVersion(n=1, final_path=str(clip1 / "final.mp4"),
                                    created_at="2026-11-28T12:00:00",
                                    dirty=[], render_seconds=12.3)],
        ),
    )

    plan01 = plans[0]
    conn = env_env["db"].get_connection()
    conn.execute(
        "INSERT INTO clips (clip_id, job_id, plan_json, status, created_at, "
        "updated_at) VALUES (?, ?, ?, ?, 't0', 't0')",
        (C1, JOB, plan01.model_dump_json(), "pending_qc"),
    )
    plan02 = plans[1]
    conn.execute(
        "INSERT INTO clips (clip_id, job_id, plan_json, status, created_at, "
        "updated_at) VALUES (?, ?, ?, ?, 't0', 't0')",
        (C2, JOB, plan02.model_dump_json(), "pending_qc"),
    )
    for cand, cand_json, score_json in (
        (CAND_SELECTED,
         Candidate(cand_id=CAND_SELECTED, start=30.0, end=62.0,
                   sentence_range=(1, 2), cheap_score=5.0),
         {"weighted_score": 0.78, "score_hook": 0.78,
          "score_self_contained": 0.78}),
        (CAND_GATED,
         Candidate(cand_id=CAND_GATED, start=100.0, end=132.0,
                   sentence_range=(3, 4), cheap_score=4.0),
         {"weighted_score": 0.31, "score_hook": 0.31,
          "score_self_contained": 0.31}),
    ):
        conn.execute(
            "INSERT INTO candidates (cand_id, job_id, candidate_json, score_json) "
            "VALUES (?, ?, ?, ?)",
            (cand, JOB, json.dumps(cand_json.model_dump()), json.dumps(score_json)),
        )
    conn.commit()
    conn.close()

@pytest.fixture
def env(tmp_path: Path, monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)
    data = tmp_path / "data"
    data.mkdir()
    assets = tmp_path / "assets"
    _make_assets(assets)
    cfg = Config(paths=PathsConfig(data_dir=str(data)))
    db = Database(cfg)
    assert db.create_job(JOB, "/tmp/seed.mp4", "client", "science")
    conn = db.get_connection()
    conn.execute("UPDATE jobs SET state = 'awaiting_qc' WHERE job_id = ?", (JOB,))
    conn.commit()
    conn.close()
    out = {"tmp": tmp_path, "data": data, "assets": assets, "cfg": cfg, "db": db}
    _seed(out)
    app = create_app(cfg, assets_dir=assets)
    out["app"] = app
    return out

@pytest.fixture
def client(env):
    with TestClient(env["app"]) as c:
        yield c

# ---------------------------------------------------------------------------
# Read helpers
# ---------------------------------------------------------------------------

def _plans(env_env: dict) -> dict[str, ClipPlan]:
    art = qc_adapters.read_clip_plans(env_env["data"] / "jobs" / JOB)
    return {p.clip_id: p for p in art.plans}

def _clip_row(env_env: dict, clip_id: str) -> dict:
    conn = sqlite3.connect(str(env_env["data"] / "clipper.db"))
    try:
        row = conn.execute(
            "SELECT plan_json, status FROM clips WHERE clip_id = ?", (clip_id,)
        ).fetchone()
    finally:
        conn.close()
    return {"plan": ClipPlan.model_validate_json(row[0]), "status": row[1]}

def _undo_snapshot_path(env_env: dict) -> Path:
    return env_env["data"] / "jobs" / JOB / qc_adapters.QC_UNDO_FILENAME

# == Card item 1 — clip routes: status codes + HX contract + state round-trips ==

def test_GET_pages_still_ok(env, client):
    assert client.get("/").status_code == 200
    assert client.get(f"/jobs/{JOB}").status_code == 200
    assert client.get(f"/clips/{C1}").status_code == 200

def test_approve_and_reject_round_trip(env, client):
    r = client.post(f"/clips/{C1}/approve")
    assert r.status_code == 200
    assert r.headers["HX-Redirect"] == f"/clips/{C1}"
    assert _clip_row(env, C1)["status"] == "approved"
    assert _plans(env)[C1].status == "approved"

    r = client.post(f"/clips/{C1}/reject")
    assert r.status_code == 200
    assert _clip_row(env, C1)["status"] == "rejected"

def test_trim_valid_saves_manual_cut(env, client):
    r = client.post(f"/clips/{C1}/trim", data={"start": "30", "end": "62"})
    assert r.status_code == 200
    assert r.headers["HX-Redirect"] == f"/clips/{C1}"
    plan = _plans(env)[C1]
    assert (plan.manual_start, plan.manual_end) == (30.0, 62.0)

def test_trim_invalid_is_422_with_concrete_text(env, client):
    too_short = client.post(f"/clips/{C1}/trim",
                            data={"start": "40", "end": "42"})
    assert too_short.status_code == 422
    assert too_short.headers.get("HX-Retarget") == "#flash"
    assert "too short" in too_short.text

    not_a_number = client.post(f"/clips/{C1}/trim",
                               data={"start": "abc", "end": "45"})
    assert not_a_number.status_code == 422
    # a rejected trim must not leave the plan modified
    assert _plans(env)[C1].manual_start is None

def test_unknown_clip_is_404_on_clip_routes(env, client):
    for path, body in (
        (f"/clips/{JOB}-nope/approve", {}),
        (f"/clips/{JOB}-nope/trim",
         {"start": "1", "end": "2"}),  # invalid form: 404 still wins
        (f"/clips/{JOB}-nope/caption", {}),
        (f"/clips/{JOB}-nope/layout", {}),
        (f"/clips/{JOB}-nope/metadata/regen", {}),
        (f"/clips/{JOB}-nope/preview", {"at": "10"}),
    ):
        r = client.post(path, data=body)
        assert r.status_code == 404, (path, r.text[:200])
        assert r.headers.get("HX-Retarget") == "#flash"

def test_caption_knobs_persist_and_reset_to_inherit(env, client):
    r = client.post(f"/clips/{C1}/caption",
                    data={"size": "96", "karaoke": "true"})
    assert r.status_code == 200
    caps = _plans(env)[C1].caption_overrides
    assert caps.size == 96 and caps.karaoke is True

    # RESET-TO-INHERIT: an empty form clears the whole clip layer —
    # represented as plan.caption_overrides=None or an all-None object
    # (either resolves to pure inheritance, m9-9)
    r = client.post(f"/clips/{C1}/caption", data={"size": ""})
    assert r.status_code == 200
    caps = _plans(env)[C1].caption_overrides
    assert caps is None or all(v is None for v in caps.model_dump().values())

def test_caption_rejects_out_of_bounds_and_unknown_font(env, client):
    r = client.post(f"/clips/{C1}/caption", data={"size": "10"})
    assert r.status_code == 422
    assert "size" in r.text

    r = client.post(f"/clips/{C1}/caption",
                    data={"font": "Not-Installed Family"})
    assert r.status_code == 422
    assert "font" in r.text or "font" in r.text.lower()

def test_layout_style_and_face_knobs_persist(env, client):
    r = client.post(
        f"/clips/{C1}/layout",
        data={"style": "default", "face_follow_enabled": "true",
              "score_threshold": "0.9"},
    )
    assert r.status_code == 200
    plan = _plans(env)[C1]
    assert plan.style_id == "default"
    assert plan.layout_overrides is not None
    assert plan.layout_overrides.face_follow_enabled is True
    assert plan.layout_overrides.score_threshold == 0.9

    r = client.post(f"/clips/{C1}/layout", data={"style": "not-installed"})
    assert r.status_code == 422
    assert "not-installed" in r.text

def test_metadata_regen_fallback_does_not_fail_the_job(env, client):
    """LLM off → deterministic fallback path (m9-6); the route must 200."""
    r = client.post(f"/clips/{C1}/metadata/regen")
    assert r.status_code == 200
    assert r.headers["HX-Redirect"] == f"/clips/{C1}"
    assert "fallback" in r.text.lower() or "metadata" in r.text.lower()
    # job still awaiting_qc — a fallback is NOT a failure
    assert _plans(env)[C1].status == "pending_qc"

def test_preview_route_requires_at(env, client):
    r = client.post(f"/clips/{C1}/preview", data={})
    assert r.status_code == 422
    assert "at" in r.text

def test_worker_lock_conflict_is_409(env, client):
    with worker_lock(env["cfg"]) as _lock:
        r = client.post(f"/clips/{C1}/approve")
    assert r.status_code == 409

def test_legacy_get_routes_still_refuse_writes(env, client):
    """M9g adds POST routes; the M9f GET endpoints must not accept them."""
    assert client.post("/", json={"x": 1}).status_code == 405
    assert client.put(f"/jobs/{JOB}", json={}).status_code == 405

# == Card item 2 — batch-apply: PHASE 1 diff (zero writes) + PHASE 2 ==

def _batch_form(clip: str, size: str = "80") -> dict:
    return {"clip_ids": clip, "size": size}

def test_batch_diff_is_zero_state_change(env, client):
    before_plans = _plans(env)
    before_undo = _undo_snapshot_path(env)

    r = client.post(f"/jobs/{JOB}/batch-apply", data=_batch_form(C1))
    assert r.status_code == 200
    assert r.headers.get("HX-Retarget") == "#batch-diff"
    body = r.text
    assert C1 in body
    assert "caption.size" in body and "70" in body and "80" in body
    # the PHASE-2 confirm form is rendered (explicit confirm required)
    assert "APPLY TO 1 CLIP(S)" in body
    assert 'name="_confirm"' in body and 'value="1"' in body

    # zero state change: plans byte-identical, no snapshot written (m9-13)
    assert _plans(env) == before_plans
    assert not before_undo.exists()

def test_batch_second_phase_without_confirm_is_rejected(env, client):
    r = client.post(f"/jobs/{JOB}/batch-apply/confirm",
                    data=_batch_form(C1))
    assert r.status_code == 422
    assert "confirm" in r.text
    # nothing written, no snapshot
    assert _plans(env)[C1].caption_overrides.size == 70
    assert not _undo_snapshot_path(env).exists()

def test_batch_apply_then_undo_round_trip(env, client):
    before = _plans(env)

    r = client.post(f"/jobs/{JOB}/batch-apply/confirm",
                    data={**_batch_form(C1, size="96"), "_confirm": "1"})
    assert r.status_code == 200
    assert r.headers["HX-Redirect"] == f"/jobs/{JOB}"
    after = _plans(env)
    assert after[C1].caption_overrides.size == 96
    # C2 untouched (not in the selection)
    assert after[C2] == before[C2]
    # clip table row in lockstep with the artifact
    assert _clip_row(env, C1)["plan"].caption_overrides.size == 96
    # m9-13: the one-step snapshot EXISTS now (PHASE 2 wrote it)
    assert _undo_snapshot_path(env).exists()

    # ONE-STEP undo restores the exact before-state, then conflicts
    r = client.post(f"/jobs/{JOB}/undo")
    assert r.status_code == 200
    assert _plans(env) == before
    assert not _undo_snapshot_path(env).exists()
    assert client.post(f"/jobs/{JOB}/undo").status_code == 409

def test_batch_invalid_after_writes_nothing(env, client):
    """PHASE 2 with an invalid AFTER (size out of bounds): no plan writes,
    no snapshot — atomic (m9-13)."""
    before = _plans(env)
    r = client.post(f"/jobs/{JOB}/batch-apply/confirm",
                    data={**_batch_form(C1, size="10"), "_confirm": "1"})
    assert r.status_code == 422
    assert _plans(env) == before
    assert not _undo_snapshot_path(env).exists()

def test_batch_apply_requires_selection(env, client):
    r = client.post(f"/jobs/{JOB}/batch-apply/confirm",
                    data={"clip_ids": "", "size": "80", "_confirm": "1"})
    assert r.status_code == 422
    assert "clip" in r.text.lower()

def test_unknown_job_is_404(env, client):
    assert client.post("/jobs/no-such-job/undo").status_code == 404
    r = client.post("/jobs/no-such-job/batch-apply",
                    data={"clip_ids": C1, "size": "80"})
    assert r.status_code == 404

# == Card item 3 — force-select from the job page ==

def test_force_select_reason_optional_defaults_manual_pick(env, client):
    # Q2 (quickclip card): one-click "make clip" — an empty reason is no
    # longer a 422; the server records "manual pick" for the audit trail.
    r = client.post(
        f"/jobs/{JOB}/force-select/{CAND_GATED}", data={"reason": ""}
    )
    assert r.status_code == 200
    assert r.headers["HX-Redirect"] == f"/jobs/{JOB}"
    plans = _plans(env)
    assert len(plans) == 3
    new = [p for c, p in plans.items() if c not in (C1, C2)][0]
    assert new.forced is True
    assert new.force_reason == "manual pick"
    assert new.status == "pending_qc"

def test_force_select_creates_pending_clip(env, client):
    r = client.post(
        f"/jobs/{JOB}/force-select/{CAND_GATED}",
        data={"reason": "client request (2026-11-28)"},
    )
    assert r.status_code == 200
    assert r.headers["HX-Redirect"] == f"/jobs/{JOB}"
    plans = _plans(env)
    assert len(plans) == 3
    new = [p for c, p in plans.items() if c not in (C1, C2)][0]
    assert new.forced is True
    assert "client request" in new.force_reason
    assert new.status == "pending_qc"

def test_force_select_unknown_candidate_is_404(env, client):
    r = client.post(f"/jobs/{JOB}/force-select/{JOB}-ghost",
                    data={"reason": "x"})
    assert r.status_code == 404

# == Card item 4 — UI surface (job page / clip page / statics) ==

def test_job_ui_has_batch_and_controls(env, client):
    html = client.get(f"/jobs/{JOB}").text
    # one checkbox per clip
    assert html.count('name="clip_ids"') >= 2
    assert 'value="' + C1 + '"' in html and 'value="' + C2 + '"' in html
    # the batch panel ships: field container, installed styles, diff target,
    # PHASE-1 action, one-step undo marker
    assert 'id="batch-fields"' in html
    assert "data-styles=" in html and "compact" in html
    assert 'id="batch-diff"' in html
    assert "Preview diff" in html
    assert 'hx-post="/jobs/' + JOB + '/undo"' in html
    assert "Undo last batch-apply (one step)" in html
    # 2026-12-07 M5c: quality-gate is now ADJUSTABLE (user request) — the
    # section has per-threshold inputs + SAVE OVERRIDE / RE-SELECT &amp; RUN.
    # (Pre-2026-12-07 this asserted READ-ONLY; that contract was superseded.)
    gate = html.split('id="gate"', 1)[1].split("</section>", 1)[0]
    assert 'name="weighted"' in gate and 'name="hook"' in gate
    assert 'name="self_contained"' in gate
    assert "/gate-override" in gate
    assert "/reselect" in gate
    # Q2: one-click "make clip" button per NON-selected candidate, optional
    # reason tucked behind a details toggle
    assert f"force-select/{CAND_GATED}" in html
    assert "make clip" in html
    assert 'name="reason"' in html
    assert "forcesel-why" in html


def test_mutation_js_ships_every_control(env, client):
    r = client.get("/static/mutations.js")
    assert r.status_code == 200
    js = r.text
    # the 20 caption knobs + 3 layout knobs + style selector
    for name in (
        "enabled", "hook_enabled", "burn_in", "primary", "highlight",
        "bold", "karaoke", "size", "margin_v", "margin_l", "margin_r",
        "safe_top", "safe_right", "safe_zone_platform", "max_words",
        "max_line_chars", "max_lines", "outline", "shadow", "font",
        "score_threshold", "face_follow_enabled", "follow_persistence_min",
        "style",
    ):
        assert ('\"' + name + '\"') in js or ("'" + name + "'") in js, (
            f"missing knob {name!r} in mutations.js"
        )
    # HTMX wiring + the batch field target the JS fills (server-side
    # failures retarget to #flash via the HX-Retarget header)
    assert "hx-post" in js
    assert "#batch-fields" in js
    assert "data-reset-caption" in js  # RESET-TO-INHERIT
    # the editors are actually built
    for fn in ("buildClipEditor", "buildBatch", "setupKeys", "buildTier1"):
        assert fn in js


def test_clip_ui_has_edit_panel(env, client):
    html = client.get(f"/clips/{C1}").text
    assert 'id="edit"' in html
    assert 'data-clip-order="' in html
    rest = html.split('data-clip-order=', 1)[1].lstrip()
    order_val = rest[1 : rest.index(rest[0], 1)]
    assert C1 in order_val and C2 in order_val
    assert "data-plan=" in html  # the full plan JSON is in the DOM
    assert "data-sentences=" in html
    assert 'id="css-stage"' in html  # the Tier-1 CSS preview stage
    assert 'id="edit-forms"' in html
    # the keyboard shortcuts are documented on the page
    assert "j/k" in html
    # and the JS that fills #edit-forms ships (see control test above)
    r = client.get("/static/mutations.js")
    assert r.status_code == 200
    assert "data-reset-caption" in r.text
    assert "hx-post" in r.text

def test_clip_ui_data_plan_html_safe_on_apostrophes(env, client):
    """Regression: LLM metadata (title/hook/description) routinely contains
    apostrophes. `mutations.js` does ONE `JSON.parse` of `data-plan` to build
    the whole editor, so the attribute MUST be HTML-quote-safe (escaped via
    `| tojson` — raw `model_dump_json()` broke the attribute and left the
    editor panel unbuilt)."""
    bad = _plan(C1, 30.0, 62.0, 0.78)  # Q1: 32s window
    bad.title = "Don't miss it's hook"
    bad.hook_overlay = "It's bold & worth it"
    qc_adapters.write_clip_plans(
        env["data"] / "jobs" / JOB,
        ClipPlansArtifact(
            schema_version=1, plans=[bad, _plan(C2, 100.0, 132.0, 0.31)]
        ),
    )
    html = client.get(f"/clips/{C1}").text
    assert html.count("</section") == html.count("</section>")  # well-formed
    m = re.search(r"data-plan='([^']*)'", html)
    assert m is not None, "data-plan attribute broken by an unescaped quote"
    loaded = json.loads(unescape(m.group(1)))
    assert loaded["title"] == "Don't miss it's hook"
    assert loaded["hook_overlay"] == "It's bold & worth it"
    m_res = re.search(r"data-resolved='([^']*)'", html)
    assert m_res is not None
    assert json.loads(unescape(m_res.group(1))) is not None
    # and the Tier-1 preview JS maps ASS BGR hex (yellow = &H00FFFF&) first-as-blue
    js = client.get("/static/mutations.js").text
    assert "rgb(${n & 0xff}" in js


def test_font_asset_serving_and_traversal_refused(env, client):
    ok = client.get("/fonts/Montserrat-ExtraBold.ttf")
    assert ok.status_code == 200
    assert ok.content == b"\x00\x01\x02FAKETTF"
    # traversal: normalized path escapes the fonts dir → refused
    bad = client.get("/fonts/../../../../clipper.db", follow_redirects=False)
    assert bad.status_code in (400, 404)
    assert bad.content != (env["data"] / "clipper.db").read_bytes()

if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))

