"""G1 (manual-crop card 2026-12-13) — contract + pure core pins.

RED-FIRST: `ManualCrop`/`ManualCropWindow` on `ClipPlan` (additive M9
pattern, schema_version stays 1) + pure `clipper.manualcrop`
(`ManualCropError`, `validate_manual_crop`, `merge_manual_path`,
D-MC-1..3 + the card §G1 lane verdicts). PURE — no I/O, no GPU.
"""
from __future__ import annotations

import pytest

from clipper.layouts import _track_window
from clipper.manualcrop import (
    ManualCropError,
    merge_manual_path,
    validate_manual_crop,
)
from clipper.models import (
    ClipPlan,
    CropKey,
    FormatPreset,
    Layout,
    ManualCrop,
    ManualCropWindow,
)
from clipper.models.selection_artifacts import ClipPlansArtifact

# ---------------------------------------------------------------------------
# contract — additive field, M9 pattern, zero-is-valid
# ---------------------------------------------------------------------------

def _plan(**kw) -> ClipPlan:
    base = {
        "clip_id": "c1", "job_id": "j1", "start": 0.0, "end": 60.0,
        "layout": Layout.face_track, "crop_path": [], "weighted_score": 1.0,
        "title": "t", "hook_overlay": "h", "description": "d", "hashtags": [],
    }
    base.update(kw)
    return ClipPlan(**base)


def test_clipplan_manual_crop_defaults_to_none():
    assert _plan().manual_crop is None


def test_manual_crop_roundtrips_through_clipplan():
    mc = ManualCrop(windows=[ManualCropWindow(
        start_s=0.0, end_s=10.0, center_x=0.5, center_y=0.4)])
    plan = _plan(manual_crop=mc)
    again = ClipPlan.model_validate(plan.model_dump())
    assert again.manual_crop == mc


def test_old_artifact_without_manual_crop_reads_back_none():
    """Additive-with-default: a pre-G1 clip_plans.json row parses with
    manual_crop None (schema_version stays 1 — no bump)."""
    plan = _plan()
    art = ClipPlansArtifact(schema_version=1, plans=[plan])
    assert art.schema_version == 1
    again = ClipPlansArtifact.model_validate(art.model_dump())
    assert again.plans[0].manual_crop is None


def test_manual_crop_rejects_unknown_keys():
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        ManualCrop.model_validate({"windows": [], "bogus": 1})


# ---------------------------------------------------------------------------
# validation — overlaps are a HARD error, bounds are concrete
# ---------------------------------------------------------------------------

def _win(start: float, end: float, cx: float = 0.5, cy: float = 0.5):
    return ManualCropWindow(
        start_s=start, end_s=end, center_x=cx, center_y=cy)


def test_validate_accepts_empty_windows():
    validate_manual_crop(ManualCrop(windows=[]))  # zero-is-valid


def test_validate_accepts_sorted_disjoint_windows():
    validate_manual_crop(ManualCrop(windows=[_win(0, 5), _win(5, 10)]))


def test_validate_rejects_overlap():
    mc = ManualCrop(windows=[_win(0, 6), _win(5, 10)])
    with pytest.raises(ManualCropError, match="overlap"):
        validate_manual_crop(mc)


def test_validate_rejects_unsorted():
    mc = ManualCrop(windows=[_win(5, 10), _win(0, 5)])
    with pytest.raises(ManualCropError, match="sorted"):
        validate_manual_crop(mc)


def test_validate_rejects_inverted_window():
    with pytest.raises(ManualCropError, match="start"):
        validate_manual_crop(ManualCrop(windows=[_win(5, 5)]))


def test_validate_rejects_negative_start():
    with pytest.raises(ManualCropError):
        validate_manual_crop(ManualCrop(windows=[_win(-1, 5)]))


def test_validate_rejects_center_out_of_range():
    with pytest.raises(ManualCropError, match="center"):
        validate_manual_crop(ManualCrop(windows=[_win(0, 5, cx=1.2)]))
    with pytest.raises(ManualCropError, match="center"):
        validate_manual_crop(ManualCrop(windows=[_win(0, 5, cy=-0.1)]))


def test_validate_duration_bound_is_optional():
    mc = ManualCrop(windows=[_win(0, 70)])
    validate_manual_crop(mc)  # no duration -> in-bounds check skipped
    with pytest.raises(ManualCropError, match="duration"):
        validate_manual_crop(mc, duration_s=60.0)


def test_validate_rejects_nan_center():
    with pytest.raises(ManualCropError):
        validate_manual_crop(ManualCrop(windows=[_win(0, 5, cx=float("nan"))]))


# ---------------------------------------------------------------------------
# merge_manual_path — D-MC-3 per-KEY semantics
# ---------------------------------------------------------------------------

SRC_W, SRC_H = 1920, 1080  # landscape source, tiktok crop window 608x1080


def _ai_path(n: int = 11, fps: float = 10.0) -> list[CropKey]:
    """A synthetic AI-grid path at tiktok geometry over SRC_W x SRC_H."""
    w, h = _track_window(SRC_W, SRC_H, *FormatPreset.tiktok.rational)
    return [
        CropKey(t=i / fps, x=100 + i * 10, y=0, w=w, h=h) for i in range(n)
    ]


def test_merge_none_returns_input_unchanged_identity():
    path = _ai_path()
    assert merge_manual_path(path, None, source_w=SRC_W, source_h=SRC_H) is path


def test_merge_empty_windows_returns_input_unchanged():
    path = _ai_path()
    mc = ManualCrop(windows=[])
    assert merge_manual_path(path, mc, source_w=SRC_W, source_h=SRC_H) is path


def test_merge_validates_before_merging():
    path = _ai_path()
    mc = ManualCrop(windows=[_win(0, 6), _win(5, 10)])
    with pytest.raises(ManualCropError, match="overlap"):
        merge_manual_path(path, mc, source_w=SRC_W, source_h=SRC_H)


def test_merge_window_covers_keys_replaces_x_y_only():
    path = _ai_path()
    mc = ManualCrop(windows=[_win(0.0, 0.5, cx=0.5, cy=0.5)])
    merged = merge_manual_path(path, mc, source_w=SRC_W, source_h=SRC_H)
    w, h = path[0].w, path[0].h
    for i, key in enumerate(merged):
        t = i / 10.0
        if t <= 0.5:
            # centered: x = 0.5*1920 - w/2 = 960 - 304 = 656 (even)
            assert key.x == 656 and key.y == 0
        else:
            assert key.x == 100 + i * 10  # untouched AI value
        assert (key.t, key.w, key.h) == (path[i].t, w, h)


def test_merge_gap_falls_back_to_ai_byte_identical():
    path = _ai_path(n=21)  # t = 0.0 .. 2.0
    mc = ManualCrop(windows=[_win(0.0, 0.5, cx=0.2), _win(1.5, 2.0, cx=0.8)])
    merged = merge_manual_path(path, mc, source_w=SRC_W, source_h=SRC_H)
    for i, (a, b) in enumerate(zip(path, merged, strict=False)):
        t = i / 10.0
        if 0.5 < t < 1.5:  # the gap
            assert b == a
    # the covered ranges DID change (center 0.2 -> x = 384 - 304 = 80)
    assert merged[2].x == 80
    assert merged[2] != path[2]


def test_merge_window_beyond_last_key_is_noop():
    path = _ai_path()
    mc = ManualCrop(windows=[_win(50.0, 60.0)])
    assert merge_manual_path(path, mc,
                             source_w=SRC_W, source_h=SRC_H) == path


def test_merge_clamps_and_rounds_to_even():
    path = _ai_path(n=1)  # single key at t=0
    w = path[0].w
    # center at the right edge -> x would be 1920 - 304 = 1616 (fits)
    mc = ManualCrop(windows=[_win(0.0, 1.0, cx=1.0, cy=1.0)])
    merged = merge_manual_path(path, mc, source_w=SRC_W, source_h=SRC_H)
    assert merged[0].x == SRC_W - w  # clamp hi, even (608 -> 1312 even)
    # full-height window: y clamp = SRC_H - h = 0
    assert merged[0].y == 0
    # odd-derived center: cx such that x is odd -> floored to even
    mc2 = ManualCrop(windows=[_win(0.0, 1.0, cx=(305 / SRC_W), cy=0.5)])
    # x = 305 - 304 = 1 -> odd -> 0
    merged2 = merge_manual_path(path, mc2, source_w=SRC_W, source_h=SRC_H)
    assert merged2[0].x == 0 and merged2[0].x % 2 == 0


def test_merge_even_rounding_pinned_across_centers():
    path = _ai_path(n=1)
    for num in range(0, 40):
        cx = num / 39.0
        mc = ManualCrop(windows=[_win(0.0, 1.0, cx=cx, cy=0.0)])
        merged = merge_manual_path(path, mc, source_w=SRC_W, source_h=SRC_H)
        x = merged[0].x
        assert x % 2 == 0
        assert 0 <= x <= SRC_W - path[0].w


def test_merge_whole_clip_window_all_keys_manual():
    path = _ai_path(n=11)
    mc = ManualCrop(windows=[_win(0.0, 1.0, cx=0.5, cy=0.5)])
    merged = merge_manual_path(path, mc, source_w=SRC_W, source_h=SRC_H)
    assert all(k.x == 656 for k in merged)


def test_merge_adjacent_windows_first_match_wins():
    path = _ai_path(n=11)
    # window A covers [0,0.5] at cx=0.2 (x=80); window B [0.5,1.0] at cx=0.8
    # (x=1536-304=1232... 0.8*1920=1536, -304 = 1232). Key t=0.5 is inside
    # BOTH boundary-inclusive windows -> first list-order match wins (A).
    mc = ManualCrop(windows=[_win(0.0, 0.5, cx=0.2), _win(0.5, 1.0, cx=0.8)])
    merged = merge_manual_path(path, mc, source_w=SRC_W, source_h=SRC_H)
    assert merged[5].x == 80  # t=0.5 -> window A, not B


def test_merge_keeps_ai_format_derived_w_h():
    """Lane verdict 5: merged keys keep the input w/h; when the path is
    current for the format they equal `_track_window` for that format."""
    for fmt in FormatPreset:
        aw, ah = fmt.rational
        w, h = _track_window(SRC_W, SRC_H, aw, ah)
        path = [CropKey(t=0.0, x=0, y=0, w=w, h=h),
                CropKey(t=0.1, x=10, y=0, w=w, h=h)]
        mc = ManualCrop(windows=[_win(0.0, 0.1, cx=0.5, cy=0.5)])
        merged = merge_manual_path(path, mc, source_w=SRC_W, source_h=SRC_H)
        for key in merged:
            assert (key.w, key.h) == (w, h)


def test_merge_source_smaller_than_window_degrades_to_zero():
    """Defensive: a window wider than the source (degenerate probe) must
    not produce a negative/invalid x — pinned to 0, never a broken crop."""
    path = [CropKey(t=0.0, x=0, y=0, w=1920, h=1080)]
    mc = ManualCrop(windows=[_win(0.0, 1.0, cx=0.9, cy=0.9)])
    merged = merge_manual_path(path, mc, source_w=1920, source_h=1080)
    assert merged[0].x == 0 and merged[0].y == 0


def test_merge_does_not_mutate_input_path():
    path = _ai_path()
    snapshot = [k.model_dump() for k in path]
    mc = ManualCrop(windows=[_win(0.0, 1.0, cx=0.5, cy=0.5)])
    merge_manual_path(path, mc, source_w=SRC_W, source_h=SRC_H)
    assert [k.model_dump() for k in path] == snapshot
