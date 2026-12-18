"""CF-3 (clip-flow simplify, 2026-12-18) — subject pick on EVERY clip,
gated by TRACKING not RENDER. Binding discovery:
docs/spec/clipflow-audit-2026-12-18.md F3/D-CF-0c; lane verdicts
D-CF-3-1…6 in docs/spec/cards/clip-flow-simplify-2026-12-18.md.

The user's live complaint: "I can't pick the subject on the second
clip. It's greyed out." — the pick gate demanded a RENDERED preview
instead of tracking data, and the zero-track / detector-not-run states
answered with the wrong (model-install) sentences.

CPU-only: the UR-4a seed harness family + source fences. No GPU, no
model, no network, no LLM.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from clipper import qc_edits
from clipper.models import SubjectSelection
from tests import test_m9g_mutations as m9g  # noqa: E402
from tests.test_m9g_mutations import C1 as M_C1  # noqa: E402
from tests.test_m9g_mutations import JOB as M_JOB  # noqa: E402
from tests.test_m9g_mutations import _clip_row  # noqa: E402
from tests.test_subjects_ur4a_2026_12_15 import (  # noqa: E402
    CLIP01,
    _layout_artifact,
    _setup,
)

REPO = Path(__file__).resolve().parent.parent
UI_SRC = REPO / "src" / "clipper" / "web" / "ui" / "src"
PICK = UI_SRC / "components" / "SubjectPickPanel.tsx"
REFRAME = UI_SRC / "components" / "ReframeStage.tsx"

M_URL = f"/api/ui/clips/{M_C1}/selection"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)


# ---------------------------------------------------------------------------
# D-CF-3-1 — the selection chain is tracking-gated, never render-gated
# ---------------------------------------------------------------------------


class TestSelectionNeverNeedsRender:
    def test_selection_never_requires_a_render(self, tmp_path):
        """THE CF-3 acceptance law, named: a clip with persisted tracks
        but NO render artifacts of any kind accepts a selection — the
        crop math is timeline data, not pixels."""
        cfg, conn, db, job_dir, clip_dir = _setup(tmp_path)
        # the seed's own proof: the clip has layout.json + tracks and
        # NOTHING else — no render.json, no final.mp4, no proxy.
        assert (clip_dir / "layout.json").is_file()
        assert not (clip_dir / "render.json").exists()
        assert not (clip_dir / "final.mp4").exists()

        updated = qc_edits.set_selection(
            CLIP01, SubjectSelection(track_ids=[0]), cfg, conn
        )
        assert updated.selection == SubjectSelection(track_ids=[0])
        # persisted to BOTH stores (artifact + clips row)
        row = conn.execute(
            "SELECT plan_json FROM clips WHERE clip_id = ?", (CLIP01,)
        ).fetchone()
        assert json.loads(row[0])["selection"]["track_ids"] == [0]
        plans = json.loads(
            (job_dir / "clip_plans.json").read_text(encoding="utf-8")
        )
        assert plans["plans"][0]["selection"]["track_ids"] == [0]
        # and STILL unrendered — the selection changed no render state
        assert not (clip_dir / "render.json").exists()

    @pytest.fixture
    def menv(self, tmp_path: Path, monkeypatch):
        return m9g.env.__wrapped__(tmp_path, monkeypatch)

    def test_unrendered_clip_selection_mirror_200(self, menv):
        """Mirror-level twin of the law above: the POST rides 200 with
        the clip provably unrendered (no render.json/proxy on disk)."""
        clip_dir = menv["data"] / "jobs" / M_JOB / "clips" / M_C1
        clip_dir.mkdir(parents=True, exist_ok=True)
        (clip_dir / "layout.json").write_text(
            _layout_artifact(clip_id=M_C1).model_dump_json(indent=2) + "\n",
            encoding="utf-8",
        )
        # the m9g seed ships a RENDERED clip — strip the render state
        # so the POST rides a provably UNRENDERED clip (the CF-3 law).
        for stale in clip_dir.glob("render*.json"):
            stale.unlink()
        for stale in (clip_dir / "final.mp4", clip_dir / "thumbnail.jpg"):
            if stale.exists():
                stale.unlink()
        assert not (clip_dir / "render.json").exists()
        with TestClient(menv["app"]) as client:
            r = client.post(M_URL, json={"track_ids": [0]})
        assert r.status_code == 200
        assert _clip_row(menv, M_C1)["plan"].selection == \
            SubjectSelection(track_ids=[0])


# ---------------------------------------------------------------------------
# D-CF-3-2 — the zero-track refusal is its OWN honest sentence
# ---------------------------------------------------------------------------


class TestZeroTrackHonesty:
    def test_zero_track_refusal_names_zero_detection(
        self, tmp_path
    ):  # candidates == [] — the detector RAN and found nothing
        cfg, conn, db, job_dir, clip_dir = _setup(tmp_path)
        (clip_dir / "layout.json").write_text(
            _layout_artifact(candidates=[]).model_dump_json() + "\n",
            encoding="utf-8",
        )
        with pytest.raises(qc_edits.QCEditsError) as exc:
            qc_edits.set_selection(
                CLIP01, SubjectSelection(track_ids=[0]), cfg, conn
            )
        text = str(exc.value)
        assert "detected no subjects" in text
        assert "re-layout" in text
        # the model-install lie is GONE from this state
        assert "not installed" not in text
        # nothing written
        row = conn.execute(
            "SELECT plan_json FROM clips WHERE clip_id = ?", (CLIP01,)
        ).fetchone()
        assert json.loads(row[0])["selection"] is None

    def test_detector_not_run_keeps_the_model_install_sentence(
        self, tmp_path
    ):  # candidates is None — the detector did NOT run
        cfg, conn, db, job_dir, clip_dir = _setup(tmp_path)
        # NB: _layout_artifact(None) falls back to the DEFAULT
        # candidate set — the None state needs an explicit copy.
        art = _layout_artifact(candidates=[]).model_copy(
            update={"candidates": None}
        )
        (clip_dir / "layout.json").write_text(
            art.model_dump_json() + "\n", encoding="utf-8"
        )
        with pytest.raises(qc_edits.QCEditsError) as exc:
            qc_edits.set_selection(
                CLIP01, SubjectSelection(track_ids=[0]), cfg, conn
            )
        text = str(exc.value)
        assert "not installed" in text
        assert "detected no subjects" not in text


# ---------------------------------------------------------------------------
# D-CF-3-3/4 — the frontend fences: the dead grey button dies
# ---------------------------------------------------------------------------


def test_reframe_pick_toggle_is_never_candidates_gated():
    """D-CF-3-3a: the mode toggle is no longer disabled on candidates —
    a clip with no candidate set opens the picker's honest state."""
    src = REFRAME.read_text(encoding="utf-8")
    assert "!hasCandidates" not in src, (
        "the pick toggle must NOT be candidates-disabled (D-CF-3-3)"
    )
    assert "no candidate tracks persisted" not in src
    # the re-run action rides the EXISTING relayout mirror — ONE copy
    assert "onRelayout" in src
    assert 'relayout: "true"' in src


def test_pick_panel_is_a_three_state_machine():
    """D-CF-3-3b/4: picker (candidates) / no-subjects-detected ([]) /
    not-run-yet (null) — each honest, the empty states carrying the
    re-run action; the render-pointing copy is dead."""
    src = PICK.read_text(encoding="utf-8")
    # the three states (token membership — the empty state rides the
    # panel's data-role as a SECOND token, the [data-role~=…] idiom)
    assert 'data-role="subject-pick-panel subject-pick-empty"' in src
    assert 'data-role="subject-rerun"' in src
    assert "no subjects detected" in src  # the [] state
    assert "has not run" in src  # the null state
    # the re-run action calls through the parent's ONE mirror copy
    assert "onRelayout" in src
    # D-CF-3-4: the preview gate demotes — no dead disabled open button,
    # no render-pointing copy anywhere in the pick panel
    assert "needs the preview proxy" not in src
    assert "run the pipeline first" not in src


def test_panel_open_button_disables_only_on_busy():
    """D-CF-3-4: the open button's disabled expression carries busy /
    stageBusy ONLY — never hasPreview."""
    src = PICK.read_text(encoding="utf-8")
    assert "disabled={busy || stageBusy || !hasPreview}" not in src


def test_candidates_stay_at_the_subject_stage_only():
    """D-CF-3-5 observation pin: the subject-candidate vocabulary lives
    ONLY in the pick panel, its stage host, and the API types — a new
    candidate surface elsewhere fails this pin (the user directive:
    candidates at the subject stage only)."""
    allowed = {"SubjectPickPanel.tsx", "ReframeStage.tsx", "api.ts"}
    offenders = []
    for path in sorted(UI_SRC.rglob("*")):
        if path.suffix not in (".ts", ".tsx") or path.name in allowed:
            continue
        src = path.read_text(encoding="utf-8")
        if (
            "subject-candidate" in src
            or "CandidateTrack" in src
            or ".candidates" in src
        ):
            offenders.append(path.name)
    assert offenders == []


# ---------------------------------------------------------------------------
# Shipped-UI gates
# ---------------------------------------------------------------------------


def test_dist_fresh_and_ban_clean():
    """Shipped-UI law: the built dist is fresh AND passes the ban guard
    (the ONE webdist.py implementation — SP-4 law, thin call)."""
    from tests.webdist import UI_DIST, assert_dist_ban_clean

    assert UI_DIST.is_dir(), "web ui dist missing — run the build"
    dist_mtime = max(
        p.stat().st_mtime for p in UI_DIST.rglob("*") if p.is_file()
    )
    newest_src = max(
        p.stat().st_mtime
        for p in UI_SRC.rglob("*")
        if p.is_file()
    )
    assert dist_mtime >= newest_src, "dist is stale — rebuild the UI"
    assert_dist_ban_clean()
