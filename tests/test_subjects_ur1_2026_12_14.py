"""UR-1 (subject-track card 2026-12-14) — contract + pure core pins.

RED-FIRST: additive `Detection`/`SubjectFocus`(+`DegradedSpan`)/
`SubjectSelection`/`CandidateTrack`/`TargetSegment` contracts
(`models/subject_models.py`, additive fields on `ClipPlan` +
`ClipLayoutArtifact`, schema_version stays 1) + pure `clipper.subjects`
(`SubjectError`, `resolve_targets`, `compile_crop_law`, card §UR-1
lane verdicts 1–9). PURE — no I/O, no GPU, no model.
"""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from clipper.layouts import build_tracks
from clipper.models import (
    CandidateTrack,
    ClipLayoutArtifact,
    ClipPlan,
    ClipPlansArtifact,
    CropKey,
    DegradedSpan,
    Detection,
    FaceTrack,
    FormatPreset,
    Layout,
    SubjectFocus,
    SubjectPrompt,
    SubjectSelection,
    TargetSegment,
    TrackSummary,
)
from clipper.subjects import (
    LOSS_GAP_S,
    SubjectError,
    compile_crop_law,
    resolve_targets,
)

# ---------------------------------------------------------------------------
# fixtures / helpers
# ---------------------------------------------------------------------------

SW, SH = 1920, 1080
FPS = 30.0


def _ts(start_s: float, end_s: float, ids: list[int], mode: str) -> TargetSegment:
    return TargetSegment(start_s=start_s, end_s=end_s,
                         target_track_ids=ids, mode=mode)


def _track(tid: int, t0: float, t1: float, cx: float, *, step: float = 0.5):
    """A synthetic track: boxes at t0..t1 (inclusive) around centroid cx."""
    n = int(round((t1 - t0) / step))
    return FaceTrack(
        track_id=tid,
        boxes=[
            (t0 + i * step, cx - 0.05, 0.4, 0.1, 0.2) for i in range(n + 1)
        ],
        persistence=1.0,
        corner_affinity=None,
    )


def _summary(dominant: int | None, persistence: float = 0.9) -> TrackSummary:
    return TrackSummary(
        dominant_track_id=dominant,
        persistent_track_ids=[],
        facecam_candidate_track_ids=[],
        side_by_side_pair=None,
        dominant_persistence=persistence,
    )


def _compile(timeline, tracks, **kw):
    return compile_crop_law(
        timeline,
        tracks,
        source_w=kw.pop("source_w", SW),
        source_h=kw.pop("source_h", SH),
        native_fps=kw.pop("native_fps", FPS),
        shot_boundaries=kw.pop("shot_boundaries", []),
        fmt=kw.pop("fmt", FormatPreset.tiktok),
        **kw,
    )


# ---------------------------------------------------------------------------
# contract — additive fields, M9 pattern, zero-is-valid
# ---------------------------------------------------------------------------

def _plan_json() -> dict:
    return {
        "clip_id": "c1", "job_id": "j1", "start": 0.0, "end": 60.0,
        "layout": "face_track", "crop_path": [], "weighted_score": 1.0,
        "title": "t", "hook_overlay": "h", "description": "d",
        "hashtags": [],
    }


def test_clipplan_selection_defaults_to_none():
    plan = ClipPlan.model_validate(_plan_json())
    assert plan.selection is None


def test_old_clip_plan_payload_revalidates_with_selection_none():
    """Additive-with-default: a pre-UR clip_plans.json row parses with
    selection None; ClipPlansArtifact.schema_version stays 1."""
    art = ClipPlansArtifact(schema_version=1, plans=[
        ClipPlan.model_validate(_plan_json())])
    again = ClipPlansArtifact.model_validate_json(art.model_dump_json())
    assert again.schema_version == 1
    assert again.plans[0].selection is None


def test_selection_roundtrips_through_clipplan():
    sel = SubjectSelection(track_ids=[2, 0])
    plan = ClipPlan.model_validate({**_plan_json(), "selection": sel.model_dump()})
    again = ClipPlan.model_validate(plan.model_dump())
    assert again.selection == sel


def _layout_payload() -> dict:
    return {
        "schema_version": 1, "clip_id": "c1", "layout": "face_track",
        "source_width": SW, "source_height": SH, "native_fps": FPS,
        "tracks": [], "face_track_count": 0, "detector": "yunet-cpu",
        "layout_source": "auto",
    }


def test_layout_artifact_subject_and_candidates_default_none():
    art = ClipLayoutArtifact.model_validate(_layout_payload())
    assert art.subject is None
    assert art.candidates is None


def test_old_layout_json_payload_revalidates_unchanged():
    """Pre-UR layout.json (no subject/candidates keys) validates with the
    additive fields None — schema_version stays 1."""
    art = ClipLayoutArtifact.model_validate_json(
        ClipLayoutArtifact(**_layout_payload()).model_dump_json())
    assert art.schema_version == 1
    assert art.subject is None and art.candidates is None


def test_subject_focus_and_candidates_roundtrip():
    focus = SubjectFocus(
        track_ids=[1, 0],
        degraded=[DegradedSpan(start_s=2.0, end_s=4.5, reason="drift_forward")],
    )
    cand = CandidateTrack(
        track_id=0, class_label="dog",
        boxes=[(0.0, 0.1, 0.2, 0.3, 0.4)], thumbnail="thumbs/c1/0.jpg")
    art = ClipLayoutArtifact(
        **_layout_payload(), subject=focus, candidates=[cand])
    again = ClipLayoutArtifact.model_validate(art.model_dump())
    assert again.subject == focus
    assert again.candidates == [cand]


def test_subject_models_reject_unknown_keys():
    for model, payload in [
        (Detection, {"t": 0.0, "box": (0, 0, 1, 1), "conf": 0.5,
                     "class_label": "dog", "source": "yolo", "bogus": 1}),
        (SubjectSelection, {"track_ids": [], "bogus": 1}),
        (SubjectPrompt, {"t": 0.0, "box": (0, 0, 1, 1), "bogus": 1}),
        (SubjectFocus, {"track_ids": [], "bogus": 1}),
        (DegradedSpan, {"start_s": 0.0, "end_s": 1.0, "reason": "x", "bogus": 1}),
        (CandidateTrack, {"track_id": 0, "class_label": "c", "boxes": [],
                          "bogus": 1}),
        (TargetSegment, {"start_s": 0.0, "end_s": 1.0,
                         "target_track_ids": [], "mode": "auto", "bogus": 1}),
    ]:
        with pytest.raises(ValidationError):
            model.model_validate(payload)


def test_detection_contract_shape_d_ur_1():
    d = Detection(t=1.5, box=(0.1, 0.2, 0.3, 0.4), conf=0.75,
                  class_label="dog", source="yolo")
    assert d.box == (0.1, 0.2, 0.3, 0.4)
    assert d.conf == 0.75 and d.class_label == "dog" and d.source == "yolo"


# ---------------------------------------------------------------------------
# resolve_targets — auto / follow / cut timelines (verdicts 1–4)
# ---------------------------------------------------------------------------

def test_resolve_targets_unset_selection_is_auto():
    segs = resolve_targets([], _summary(7), None, [], duration_s=10.0)
    assert segs == [_ts(0.0, 10.0, [7], "auto")]


def test_resolve_targets_auto_without_dominant_is_zero_is_valid():
    segs = resolve_targets([], _summary(None, 0.0), None, [], duration_s=10.0)
    assert segs == [_ts(0.0, 10.0, [], "auto")]


def test_resolve_targets_empty_selection_equals_unset():
    segs = resolve_targets([], _summary(3), SubjectSelection(), [],
                           duration_s=8.0)
    assert segs == [_ts(0.0, 8.0, [3], "auto")]


def test_resolve_targets_single_id_is_follow():
    tr = _track(2, 0.0, 5.0, 0.5)
    segs = resolve_targets([tr], _summary(2),
                           SubjectSelection(track_ids=[2]), [],
                           duration_s=10.0)
    assert segs == [_ts(0.0, 10.0, [2], "follow")]


def test_resolve_targets_multi_id_splits_at_shot_boundaries():
    """Queue-order presence per shot window; boundaries outside
    (0, duration) are ignored (verdicts 1 + 3)."""
    a = _track(1, 0.0, 2.5, 0.2)    # present in [0, 4)
    b = _track(2, 4.0, 6.5, 0.8)    # present in [4, 7); absent in [7, 10)
    segs = resolve_targets([a, b], _summary(1),
                           SubjectSelection(track_ids=[1, 2]),
                           [0.0, 4.0, 7.0, 12.0], duration_s=10.0)
    assert segs == [
        _ts(0.0, 4.0, [1], "cut"),
        _ts(4.0, 7.0, [2], "cut"),
        _ts(7.0, 10.0, [], "cut"),  # nobody -> degraded
    ]


def test_resolve_targets_queue_order_is_priority():
    """Both present in the shot -> the FIRST queue-order id wins the
    segment (drag-to-reorder chips = the priority, UR-4b)."""
    a = _track(1, 0.0, 9.0, 0.2)
    b = _track(2, 0.0, 9.0, 0.8)
    segs = resolve_targets([a, b], _summary(1),
                           SubjectSelection(track_ids=[2, 1]), [],
                           duration_s=10.0)
    # single... no — two ids -> cut mode; no shot boundaries -> one segment
    assert segs == [_ts(0.0, 10.0, [2, 1], "cut")]


def test_resolve_targets_rejects_unknown_track_id():
    with pytest.raises(SubjectError, match="99"):
        resolve_targets([_track(1, 0, 1, 0.5)], _summary(1),
                        SubjectSelection(track_ids=[99]), [], duration_s=5.0)


def test_resolve_targets_rejects_duplicate_ids():
    with pytest.raises(SubjectError, match="duplicate"):
        resolve_targets([_track(1, 0, 1, 0.5)], _summary(1),
                        SubjectSelection(track_ids=[1, 1]), [], duration_s=5.0)


def test_resolve_targets_prompt_raises_until_ur3_never_silent():
    """A prompt in UR-1 is a concrete error naming UR-3 — never silently
    ignored (verdict 4, D-ST-4 honesty)."""
    sel = SubjectSelection(track_ids=[1], prompt=SubjectPrompt(
        t=1.0, box=(0.1, 0.1, 0.2, 0.2)))
    with pytest.raises(SubjectError, match="UR-3"):
        resolve_targets([_track(1, 0, 1, 0.5)], _summary(1), sel, [],
                        duration_s=5.0)


# ---------------------------------------------------------------------------
# compile_crop_law — reuse of the frozen pan law (verdicts 5–6)
# ---------------------------------------------------------------------------

def test_single_follow_segment_is_byte_identical_to_face_track_build():
    """Verdict 5's strongest form: a full-clip follow segment through the
    new core == the EXISTING face_track build, key-for-key."""
    dur = 6.0
    tr = _track(0, 0.0, 5.5, 0.5)
    bounds = [2.0, 4.0]
    rt, spans = _compile(
        [_ts(0.0, dur, [0], "follow")],
        [tr], shot_boundaries=bounds)
    expected = build_tracks(
        Layout.face_track, _summary(0), SW, SH, FPS, dur, bounds, [tr],
        aspect=(9, 16))
    assert rt == expected[0]
    assert spans == []


def test_two_segment_cut_jumps_and_reuses_pan_law():
    """Segment boundaries are HARD CUTS (jump, never average — D-UR-6):
    each segment reproduces the pan law on its own target."""
    a = _track(1, 0.0, 2.5, 0.2)
    b = _track(2, 3.0, 5.5, 0.8)
    timeline = [
        _ts(0.0, 3.0, [1], "cut"),
        _ts(3.0, 6.0, [2], "cut"),
    ]
    rt, _spans = _compile(timeline, [a, b])
    exp1 = build_tracks(Layout.face_track, _summary(1), SW, SH, FPS,
                        3.0, [], [a], aspect=(9, 16))[0]
    exp2 = build_tracks(Layout.face_track, _summary(2), SW, SH, FPS,
                        3.0, [], [b], aspect=(9, 16))[0]
    n1 = len(exp1.keys)
    assert rt.keys[:n1] == exp1.keys
    shifted = [CropKey(t=k.t + 3.0, x=k.x, y=k.y, w=k.w, h=k.h)
               for k in exp2.keys[1:]]  # dedup: the boundary key belongs to seg 1
    assert rt.keys[n1:] == shifted
    # times strictly ascending (the duplicate boundary key was dropped)
    ts = [k.t for k in rt.keys]
    assert ts == sorted(set(ts))
    # a JUMP at the boundary, not a pan: consecutive x differ by far more
    # than the velocity clamp could ever produce in one key step
    jump = abs(rt.keys[n1].x - rt.keys[n1 - 1].x)
    window = rt.keys[n1].w
    assert jump > 0.10 * window


def test_absent_target_degrades_honestly_no_detections():
    """A follow segment whose target has NO boxes inside degrades to the
    M6f-J1 static centered window + a named span (verdict 6)."""
    tr = _track(3, 6.0, 8.0, 0.5)  # boxes live OUTSIDE [0, 6)
    rt, spans = _compile([_ts(0.0, 6.0, [3], "follow")], [tr])
    assert spans == [DegradedSpan(start_s=0.0, end_s=6.0,
                                  reason="no_detections")]
    expected = build_tracks(
        Layout.face_follow, _summary(None, 0.0), SW, SH, FPS, 6.0, [], [],
        aspect=(9, 16))
    assert rt == expected[0]


def test_coverage_gaps_beyond_loss_bar_emit_drift_forward_spans():
    boxes = FaceTrack(
        track_id=4,
        boxes=[(0.0, 0.45, 0.4, 0.1, 0.2), (0.2, 0.45, 0.4, 0.1, 0.2),
               (4.0, 0.45, 0.4, 0.1, 0.2), (4.2, 0.45, 0.4, 0.1, 0.2)],
        persistence=0.5, corner_affinity=None)
    rt, spans = _compile([_ts(0.0, 6.0, [4], "follow")], [boxes])
    assert spans == [
        DegradedSpan(start_s=0.2, end_s=4.0, reason="drift_forward"),
        DegradedSpan(start_s=4.2, end_s=6.0, reason="drift_forward"),
    ]
    assert rt.keys  # the crop is still built — drift-forward, never garbage


def test_coverage_gaps_within_loss_bar_emit_no_spans():
    """Normal association dropouts (<= LOSS_GAP_S = M6g's frozen bar)
    are NOT loss events (verdict 6)."""
    assert LOSS_GAP_S == 1.0
    tr = _track(5, 0.0, 5.5, 0.5, step=0.5)
    _rt, spans = _compile([_ts(0.0, 6.0, [5], "follow")], [tr])
    assert spans == []


def test_auto_mode_degradation_is_silent():
    """Verdict 2: auto segments never emit spans (faceless/dropout is the
    normal state — today's behaviour stays byte-identical)."""
    boxes = FaceTrack(
        track_id=6,
        boxes=[(0.0, 0.45, 0.4, 0.1, 0.2), (4.0, 0.45, 0.4, 0.1, 0.2)],
        persistence=0.5, corner_affinity=None)
    rt, spans = _compile([_ts(0.0, 6.0, [6], "auto")], [boxes])
    assert spans == []
    assert rt.keys


def test_compile_respects_format_cell():
    """portrait45 -> the 4:5 cell (verdict 5: fmt flows into the law)."""
    tr = _track(7, 0.0, 5.5, 0.5)
    rt, _spans = _compile([_ts(0.0, 6.0, [7], "follow")], [tr],
                          fmt=FormatPreset.portrait45)
    assert rt.keys[0].w == 864 and rt.keys[0].h == 1080


def test_compile_rejects_unknown_track_id():
    with pytest.raises(SubjectError, match="99"):
        _compile([_ts(0.0, 6.0, [99], "follow")], [_track(1, 0, 5, 0.5)])


def test_compile_rejects_unsorted_timeline():
    timeline = [_ts(3.0, 6.0, [], "cut"),
                _ts(0.0, 3.0, [], "cut")]
    with pytest.raises(SubjectError, match="sorted"):
        _compile(timeline, [])


def test_compile_rejects_inverted_segment():
    with pytest.raises(SubjectError, match="start"):
        _compile([_ts(3.0, 3.0, [], "cut")], [])
