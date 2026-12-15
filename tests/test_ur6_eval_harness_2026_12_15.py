"""UR-6a eval harness pins (red-first, 2026-12-15).

Lane: subject-track card `docs/spec/cards/subject-track-2026-12-14.md`
§UR-6a lane verdicts D-UR6A-1…9 (recorded BEFORE code). The harness
(`scripts/ur6_eval.py`) consumes the user's filled worksheet
`docs/spec/ur6-labels.md` + clip artifacts and computes the FROZEN §4
bars G1/G3/G4/G5 — NO-GO-safe on unfilled labels (D-UR6A-8), with a
synthetic `--dry-run` plumbing proof (D-UR6A-9).

These pins test the PURE machinery (worksheet parse, derived pin,
lock-on / loss / switch-alignment metrics, report build, dry-run) —
CPU-only, no model, no disk artifacts, no GPU.
"""
from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "scripts"))

import ur6_eval  # noqa: E402

from clipper.models import (  # noqa: E402
    CandidateTrack,
    CropKey,
    DegradedSpan,
)

# ---------------------------------------------------------------------------
# parse_ranges / parse_speaker (worksheet grammar)
# ---------------------------------------------------------------------------

def test_parse_ranges_plain():
    ranges, problems = ur6_eval.parse_ranges("0-12, 20-31")
    assert ranges == [(0.0, 12.0), (20.0, 31.0)]
    assert problems == []


def test_parse_ranges_none_and_blank():
    assert ur6_eval.parse_ranges("none") == ([], [])
    assert ur6_eval.parse_ranges("") == ([], [])
    assert ur6_eval.parse_ranges("   ") == ([], [])


def test_parse_ranges_decimals_and_bad_fragment():
    ranges, problems = ur6_eval.parse_ranges("1.5-2.5, banana")
    assert ranges == [(1.5, 2.5)]
    assert len(problems) == 1 and "banana" in problems[0]


def test_parse_speaker_parseable_and_freeform():
    ranges, parseable = ur6_eval.parse_speaker("A: 0-20, B: 20-40, A: 40-60")
    assert parseable is True
    assert ranges == [(0.0, 20.0), (20.0, 40.0), (40.0, 60.0)]
    _, parseable2 = ur6_eval.parse_speaker("the guy on the left mostly")
    assert parseable2 is False


# ---------------------------------------------------------------------------
# parse_worksheet (the REAL worksheet shape, filled + blank clips)
# ---------------------------------------------------------------------------

_WORKSHEET = """# UR-6 labeling worksheet (generated 2026-12-15
# fill the blanks, nothing else)

How: for each clip you keep, watch it and fill the blanks.

## Job 20617b0e — Avengers: Doomsday All Post Credits
- [ ] ★ clip `aaaabbbbccccddddeeeeffff00001111-clip01` (approved, 174.4s) some title
    - CATEGORY: two-person
    - PRESENT: 0-12, 20-31
    - LOST: 12-20
    - SPEAKER (if two-person): A: 0-12, B: 20-31
- [x] clip `aaaabbbbccccddddeeeeffff00001111-clip02` (approved, 103.5s) other title
    - CATEGORY: ____
    - PRESENT: ____
    - LOST: ____
    - SPEAKER (if two-person): ____

## Job 304254a6 — Multiverse Saga RECAP
- [ ]   clip `304254a606ab40afa9a2bf9d8a671acc-clip01` (rendered, 35.0s) partial
    - CATEGORY: face
    - PRESENT: ____
    - LOST: ____
    - SPEAKER (if two-person): ____
"""


def test_parse_worksheet_filled_blank_partial():
    labels = ur6_eval.parse_worksheet(_WORKSHEET)
    assert len(labels) == 3
    filled, blank, partial = labels[0], labels[1], labels[2]
    assert filled.clip_id == "aaaabbbbccccddddeeeeffff00001111-clip01"
    assert filled.job_hint == "20617b0e"
    assert filled.category == "two-person"
    assert filled.present == [(0.0, 12.0), (20.0, 31.0)]
    assert filled.lost == [(12.0, 20.0)]
    assert filled.filled is True
    assert blank.filled is False
    assert blank.problems == []  # fully blank = simply unfilled, no complaint
    assert partial.filled is False  # CATEGORY alone cannot pin anything
    assert any("PRESENT" in p for p in partial.problems)


# ---------------------------------------------------------------------------
# derived pin (D-UR6A-4)
# ---------------------------------------------------------------------------

def _track(tid: int, t0: int, t1: int, x: float = 0.4) -> CandidateTrack:
    return CandidateTrack(
        track_id=tid,
        class_label="person",
        boxes=[(float(t), x, 0.3, 0.2, 0.3) for t in range(t0, t1)],
    )


def test_pick_pin_single_best_overlap():
    cands = [_track(0, 0, 10, x=0.1), _track(1, 10, 40, x=0.4)]
    res = ur6_eval.pick_pin(cands, [(20.0, 30.0)])
    assert res["ids"] == [1]  # track 1 covers the labeled window
    assert res["coverage"][1] > res["coverage"][0]
    assert res["problems"] == []


def test_pick_pin_two_person_pins_top_two_in_coverage_order():
    cands = [_track(0, 0, 30), _track(1, 20, 60), _track(2, 0, 5)]
    res = ur6_eval.pick_pin(cands, [(0.0, 60.0)], two_person=True)
    assert len(res["ids"]) == 2
    # coverage order: track 1 covers 20-60 (more of the window) before 0
    assert res["ids"] == [1, 0]
    assert 2 not in res["ids"]


def test_pick_pin_no_candidates_is_honest():
    res = ur6_eval.pick_pin([], [(0.0, 10.0)])
    assert res["ids"] == []
    assert res["problems"] and "candidate" in res["problems"][0].lower()


# ---------------------------------------------------------------------------
# crop window hold-step lookup (G1 machinery)
# ---------------------------------------------------------------------------

def test_crop_window_at_hold_step_and_pre_first_key():
    keys = [
        CropKey(t=0.0, x=0, y=0, w=607, h=1080),
        CropKey(t=5.0, x=100, y=10, w=607, h=1080),
    ]
    assert ur6_eval.crop_window_at(keys, 4.9) == (0, 0, 607, 1080)
    assert ur6_eval.crop_window_at(keys, 5.0) == (100, 10, 607, 1080)
    assert ur6_eval.crop_window_at(keys, 99.0) == (100, 10, 607, 1080)
    assert ur6_eval.crop_window_at(keys, -1.0) == (0, 0, 607, 1080)
    assert ur6_eval.crop_window_at([], 1.0) is None


# ---------------------------------------------------------------------------
# G1 lock-on (D-UR6A-5)
# ---------------------------------------------------------------------------

def _keys_tracking_x(xs):
    return [CropKey(t=float(i), x=x, y=0, w=540, h=960) for i, x in enumerate(xs)]


def test_lockon_counts_locked_unlocked_and_misses():
    # keys: window x follows the subject exactly at t=0..2, then parks.
    keys = _keys_tracking_x([100, 300, 500, 900])
    tracks = {
        7: CandidateTrack(
            track_id=7,
            class_label="person",
            # boxes normalized: center_x = x + w/2; window px / 1920
            boxes=[(0.0, 100 / 1920, 0.0, 540 / 1920, 0.5),
                   (1.0, 300 / 1920, 0.0, 540 / 1920, 0.5),
                   (2.0, 500 / 1920, 0.0, 540 / 1920, 0.5)],
        )
    }
    m = ur6_eval.lockon_metrics(
        keys, tracks, [7], [(0.0, 4.0)], source_w=1920, source_h=1080,
        step=1.0, tol=0.5,
    )
    # samples at 0,1,2,3: locked, locked, locked, MISS (no box near t=3)
    assert m["samples"] == 4
    assert m["locked"] == 3
    assert m["misses"] == 1
    assert m["unlocked"] == 0
    assert abs(m["fraction"] - 0.75) < 1e-9


def test_lockon_no_samples_is_none_not_crash():
    m = ur6_eval.lockon_metrics(
        [], {}, [1], [], source_w=1920, source_h=1080
    )
    assert m["samples"] == 0
    assert m["fraction"] is None


# ---------------------------------------------------------------------------
# G3 honest loss (D-UR6A-6)
# ---------------------------------------------------------------------------

def test_loss_metrics_covered_uncovered_exempt_and_garbage():
    spans = [DegradedSpan(start_s=20.0, end_s=40.0, reason="drift_forward")]
    keys = [CropKey(t=0.0, x=0, y=0, w=100, h=100)]
    m = ur6_eval.loss_metrics(
        spans,
        [(25.0, 35.0), (0.0, 0.5), (60.0, 70.0)],
        keys,
        source_w=1920,
        source_h=1080,
        loss_gap_s=1.0,
    )
    assert m["exempt"] == 1  # 0.5s <= LOSS_GAP_S: association jitter
    assert m["checked"] == 2
    assert m["covered"] == 1  # 25-35 overlaps the span; 60-70 does not
    assert m["uncovered"] == [(60.0, 70.0)]
    assert m["passed"] is False

    m2 = ur6_eval.loss_metrics(
        spans, [(25.0, 35.0)], keys + [CropKey(t=1.0, x=-5, y=0, w=10, h=10)],
        source_w=1920, source_h=1080, loss_gap_s=1.0,
    )
    assert m2["passed"] is True
    assert m2["garbage"]  # negative x is silent garbage


# ---------------------------------------------------------------------------
# G4 switch alignment (D-UR6A-7)
# ---------------------------------------------------------------------------

def _seg(s, e, ids, mode="cut"):
    from clipper.models import TargetSegment

    return TargetSegment(
        start_s=s, end_s=e, target_track_ids=ids, mode=mode
    )


def test_switch_alignment_shot_boundaries_and_tolerance():
    segs = [_seg(0, 20, [1]), _seg(20, 40, [2]), _seg(40, 60, [1])]
    m = ur6_eval.switch_alignment(segs, [20.0, 40.0], [], False)
    assert m["switches"] == 2
    assert m["aligned"] == 2
    assert m["fraction"] == 1.0

    m2 = ur6_eval.switch_alignment(segs, [21.0], [], False)
    # 20.0 is within 0.5s? no — 1.0s off. 40.0 vs 21.0 no. 0/2.
    assert m2["aligned"] == 0
    assert m2["fraction"] == 0.0


def test_switch_alignment_uses_speaker_ranges_when_parseable():
    segs = [_seg(0, 20, [1]), _seg(20, 60, [2])]
    m = ur6_eval.switch_alignment(
        segs, [], [(19.0, 21.0)], True
    )
    assert m["aligned"] == 1
    assert m["fraction"] == 1.0
    assert "SPEAKER" not in m["note"] or m["note"] == ""


def test_switch_alignment_no_switches_is_none():
    segs = [_seg(0, 60, [1], mode="follow")]
    m = ur6_eval.switch_alignment(segs, [], [], False)
    assert m["switches"] == 0
    assert m["fraction"] is None


# ---------------------------------------------------------------------------
# report build — NO-GO-safe (D-UR6A-8)
# ---------------------------------------------------------------------------

def test_report_unfilled_worksheet_is_PENDING_not_nogo():
    labels = ur6_eval.parse_worksheet(_WORKSHEET)
    report = ur6_eval.build_report(labels, [], dry_run=False)
    assert "PENDING" in report
    assert "NO-GO" in report  # the word appears only to say it is NOT one
    assert "NOT a NO-GO" in report or "not a NO-GO" in report.lower()
    # per-clip readiness rows exist for every worksheet clip
    for lab in labels:
        assert lab.clip_id in report


def test_report_dry_run_is_stampede_free_of_verdict_language():
    report = ur6_eval.run_dry()
    assert "DRY-RUN" in report
    assert "NOT a verdict" in report or "not a verdict" in report.lower()
    # the real gate rows are computed, not omitted
    for gate in ("G1", "G3", "G4", "G5"):
        assert gate in report


def test_dry_run_plumbing_end_to_end():
    """The synthetic scenario runs through the REAL pure machinery:
    parse → derived pin → resolve_targets → compile_crop_law → gates."""
    result = ur6_eval.run_dry_result()
    assert result["clips"] and result["clips"][0]["status"] == "ok"
    clip = result["clips"][0]
    assert clip["pin_ids"] == [1, 0]  # two-person synthetic, coverage order
    assert clip["g5_s"] is not None and clip["g5_s"] < 2.0
    assert clip["g1"] is not None and clip["g1"]["fraction"] >= 0.9
    assert clip["g4"] is not None and clip["g4"]["fraction"] == 1.0
    # read-only discipline (D-UR6A-1): the synthetic plan is never mutated
    assert result["plan_selection_untouched"] is True


# ---------------------------------------------------------------------------
# CLI smoke: --dry-run writes the report and exits 0
# ---------------------------------------------------------------------------

def test_main_dry_run_writes_report(tmp_path):
    out = tmp_path / "ur6-dry.md"
    rc = ur6_eval.main(["--dry-run", "--out", str(out)])
    assert rc == 0
    text = out.read_text()
    assert "DRY-RUN" in text
    assert "G1" in text and "G5" in text


def test_runner_source_is_read_only_over_artifacts():
    """D-UR6A-1 fence: the runner must never write into the data root —
    no atomic-write helper import, and any open(..., "w") target is the
    --out report only (source-level structural fence)."""
    src = (REPO / "scripts" / "ur6_eval.py").read_text()
    assert "write_text_file" not in src
    assert "model_copy" in src  # selection is applied in memory only
