"""Subject-track pure core — timeline resolution + crop-law compile (UR-1).

subject-track card `docs/spec/cards/subject-track-2026-12-14.md` §UR-1
(lane verdicts 1–9, recorded BEFORE code). PURE — imports only
`clipper.models` / `clipper.layouts` / `clipper.tracking` (all pure);
no I/O, no detector, no GPU (the `manualcrop.py` / `layouts.py`
discipline). The detector adapters (UR-2), the association upgrade
(UR-3) and the API/UI lanes (UR-4a/b) build on this module; none exist
yet — `ClipPlan.selection` is NOT yet consumed by any stage, so unset
selection leaves every shipped behaviour byte-identical.

Product contract (card §0 + D-UR-5/6, binding):
  - Automatic is the DEFAULT: selection unset (None / empty track_ids
    and no prompt) -> an "auto" timeline mirroring today's summary.
  - The user's queue WINS where set: pinned track ids are followed for
    the clip (single) or cut between at shot boundaries (multi).
  - Subject switches reuse the shot-boundary hard-reset semantics —
    CUT, never average (D-UR-6).
  - Loss is honest and named (D-ST-4): coverage gaps beyond the M6g
    loss bar emit `drift_forward` spans; an absent target emits a
    `no_detections` span + the M6f-J1 static centered window.
"""
from __future__ import annotations

from clipper.layouts import build_tracks
from clipper.models import (
    CandidateTrack,
    ClipLayoutArtifact,
    CropKey,
    DegradedSpan,
    FaceTrack,
    FormatPreset,
    Layout,
    RegionTrack,
    SubjectSelection,
    TargetSegment,
    TrackSummary,
)
from clipper.tracking import BRIDGE_MAX_GAP_S

# Verdict 6: the "dropout vs loss" bar is M6g's FROZEN constant — a gap
# longer than this is a LOSS EVENT (drift-forward evidence), a shorter
# one is normal association jitter and stays silent.
LOSS_GAP_S = BRIDGE_MAX_GAP_S


def candidate_face_tracks(candidates: list[CandidateTrack]) -> list[FaceTrack]:
    """UR-4a: persisted `CandidateTrack` rows → the `FaceTrack` shape
    `resolve_targets` / `compile_crop_law` consume.

    PURE. `persistence=1.0` / `corner_affinity=None` — the UR-1 test
    construction (the persisted rows carry no per-track confidence;
    `summarize` recomputes persistence from the boxes + frame count).
    """
    return [
        FaceTrack(
            track_id=c.track_id,
            boxes=[tuple(b) for b in c.boxes],  # type: ignore[misc]
            persistence=1.0,
            corner_affinity=None,
        )
        for c in candidates
    ]


class SubjectError(ValueError):
    """A subject-selection/timeline contract violation (the UR-4a mirror
    coerces it to a verbatim 422 — the `ManualCropError` precedent)."""


def attach_candidates(
    artifact: ClipLayoutArtifact,
    candidates: list[CandidateTrack],
) -> ClipLayoutArtifact:
    """D-UR-7 write path (UR-3 verdict 7): attach the persisted candidate
    tracks to a layout artifact.

    PURE — returns a NEW artifact (`model_copy`); the input is NEVER
    mutated. Candidates are stored sorted by `track_id` (deterministic
    artifact bytes). `thumbnail` stays None here (honest — the thumbnail
    FILES + serving are UR-4a's lane).

    The PRODUCER wiring (running the unified detector over the clip's
    vision frames in the layout stage and calling this) is UR-4a — this
    lane ships the writer only ("no model work", card §UR-3).
    """
    ordered = sorted(candidates, key=lambda c: c.track_id)
    return artifact.model_copy(update={"candidates": list(ordered)})


def _selection_unset(selection: SubjectSelection | None) -> bool:
    """Verdict 2: None OR empty track_ids with no prompt == unset."""
    return (
        selection is None
        or (not selection.track_ids and selection.prompt is None)
    )


def _auto_segment(duration_s: float, summary: TrackSummary) -> TargetSegment:
    targets = (
        [summary.dominant_track_id]
        if summary.dominant_track_id is not None
        else []
    )
    return TargetSegment(
        start_s=0.0, end_s=duration_s, target_track_ids=targets, mode="auto"
    )


def resolve_targets(
    tracks: list[FaceTrack],
    summary: TrackSummary,
    selection: SubjectSelection | None,
    shot_boundaries: list[float],
    *,
    duration_s: float,
) -> list[TargetSegment]:
    """Resolve the clip's subject timeline (D-UR-6, verdicts 1–4).

    Args:
        tracks: the clip's (possibly universal) tracks — clip-relative
            box times.
        summary: the automatic `TrackSummary` (the auto timeline's
            dominant fallback).
        selection: the clip's `ClipPlan.selection` (None = unset).
        shot_boundaries: CLIP-RELATIVE boundaries (the `build_tracks`
            convention); only those strictly inside (0, duration_s)
            count (verdict 1).
        duration_s: the clip's effective-cut length (required — the
            timeline needs the clip's tail).

    Returns an ordered, contiguous timeline. Unset selection -> one
    "auto" segment (today's behaviour). Single pinned id -> one
    "follow" segment. Multiple ids -> "cut" segments split at the shot
    boundaries; each segment's `target_track_ids` = the queue-order ids
    present in it (>=1 box with `seg.start <= t < seg.end`); a segment
    where nobody is present keeps `[]` (the compiler degrades it).

    Raises:
        SubjectError: negative duration; a prompt (UR-3 not implemented
            — never silently ignored); duplicate or unknown track ids.
    """
    if duration_s < 0:
        raise SubjectError(f"duration_s must be >= 0, got {duration_s!r}")
    if selection is not None and selection.prompt is not None:
        # Verdict 4: a prompt is a CONCRETE error until UR-3 ships the
        # propagation pass — never silently ignored (D-ST-4 honesty).
        raise SubjectError(
            "prompt mode is not implemented yet — the UR-3 propagation "
            "pass produces it; pin track_ids or clear the selection"
        )
    if _selection_unset(selection):
        return [_auto_segment(duration_s, summary)]

    ids = list(selection.track_ids)  # type: ignore[union-attr]
    by_id = {t.track_id: t for t in tracks}
    seen: set[int] = set()
    for tid in ids:
        if tid in seen:
            raise SubjectError(
                f"selection track_ids contain duplicate id {tid} — the "
                "queue order IS the priority, an id appears once"
            )
        seen.add(tid)
        if tid not in by_id:
            raise SubjectError(
                f"selection references unknown track id {tid} — not in "
                "the clip's tracks"
            )

    if len(ids) == 1:
        return [
            TargetSegment(
                start_s=0.0, end_s=duration_s, target_track_ids=ids,
                mode="follow",
            )
        ]

    bounds = sorted(b for b in shot_boundaries if 0.0 < b < duration_s)
    edges = [0.0, *bounds, duration_s]
    segments: list[TargetSegment] = []
    for start, end in zip(edges, edges[1:], strict=False):
        if end <= start:
            continue
        present = [
            tid
            for tid in ids
            if any(start <= b[0] < end for b in by_id[tid].boxes)
        ]
        segments.append(
            TargetSegment(
                start_s=start, end_s=end, target_track_ids=present,
                mode="cut",
            )
        )
    if not segments:
        # Degenerate zero-length clip: one empty segment, never a crash.
        segments = [
            TargetSegment(
                start_s=0.0, end_s=duration_s, target_track_ids=[],
                mode="cut",
            )
        ]
    return segments


def _shift(key: CropKey, offset: float) -> CropKey:
    """A segment-local key moved to clip time (x/y/w/h unchanged)."""
    return CropKey(
        t=key.t + offset, x=key.x, y=key.y, w=key.w, h=key.h
    )


def _coverage_spans(
    segment: TargetSegment, boxes: list[tuple]
) -> list[DegradedSpan]:
    """Verdict 6: uncovered runs (leading / interior / trailing) longer
    than LOSS_GAP_S are loss events -> named drift-forward spans."""
    ts = sorted(b[0] for b in boxes)
    spans: list[DegradedSpan] = []

    def add(start: float, end: float) -> None:
        if end - start > LOSS_GAP_S:
            spans.append(
                DegradedSpan(
                    start_s=start, end_s=end, reason="drift_forward"
                )
            )

    add(segment.start_s, ts[0])
    for a, b in zip(ts, ts[1:], strict=False):
        add(a, b)
    add(ts[-1], segment.end_s)
    return spans


def _validate_timeline(timeline: list[TargetSegment]) -> None:
    for i, seg in enumerate(timeline):
        if seg.end_s <= seg.start_s:
            raise SubjectError(
                f"segment {i}: end_s ({seg.end_s!r}) must be > start_s "
                f"({seg.start_s!r})"
            )
    for a, b in zip(timeline, timeline[1:], strict=False):
        if b.start_s < a.start_s:
            raise SubjectError(
                f"timeline must be sorted by start_s, got {a.start_s!r} "
                f"before {b.start_s!r}"
            )
        if b.start_s < a.end_s:
            raise SubjectError(
                f"timeline segments overlap: [{a.start_s!r}, {a.end_s!r}]"
                f" and [{b.start_s!r}, {b.end_s!r}]"
            )


def compile_crop_law(
    timeline: list[TargetSegment],
    tracks: list[FaceTrack],
    *,
    source_w: int,
    source_h: int,
    native_fps: float,
    shot_boundaries: list[float],
    fmt: FormatPreset = FormatPreset.tiktok,
) -> tuple[RegionTrack, list[DegradedSpan]]:
    """Compile a resolved timeline into one crop path (D-UR-6, verdicts
    5–6) — the EXISTING pan law, never a rewrite.

    Each segment is built through `build_tracks(Layout.face_track, …)`
    on a synthetic single-target summary over the followed target's
    IN-SEGMENT boxes (`seg.start <= t < seg.end`), keys shifted to clip
    time. Segment boundaries are HARD CUTS: each build initializes
    fresh on its first detection — the shot-boundary jump semantics
    (cut, never average). The followed target per segment = the FIRST
    queue-order present id.

    Degradation (D-ST-4): a followed target whose coverage gaps run
    longer than LOSS_GAP_S emits `drift_forward` spans (the pan law
    extrapolates the last good box — never garbage); a segment with NO
    present target emits a `no_detections` span and falls back to the
    M6f-J1 static centered window (the existing faceless face_follow
    fallback — reused; its aspect quirk is pre-existing, untouched).
    "auto" segments never emit spans (verdict 2).

    Returns `(RegionTrack(role="main"), degraded_spans)`. Times are
    non-decreasing; the duplicate key exactly at a segment boundary is
    dropped (it belongs to the earlier segment).
    """
    _validate_timeline(timeline)
    by_id = {t.track_id: t for t in tracks}
    keys: list = []
    spans: list[DegradedSpan] = []

    for segment in timeline:
        seg_len = segment.end_s - segment.start_s
        seg_bounds = [
            b - segment.start_s
            for b in shot_boundaries
            if segment.start_s < b < segment.end_s
        ]
        # First queue-order present id (verdict 5).
        chosen: tuple[FaceTrack, list[tuple]] | None = None
        for tid in segment.target_track_ids:
            track = by_id.get(tid)
            if track is None:
                raise SubjectError(
                    f"timeline references unknown track id {tid} — not "
                    "in the clip's tracks"
                )
            in_seg = [
                b for b in track.boxes
                if segment.start_s <= b[0] < segment.end_s
            ]
            if in_seg:
                chosen = (track, in_seg)
                break

        if chosen is not None:
            track, in_seg = chosen
            local = FaceTrack(
                track_id=track.track_id,
                boxes=[
                    (b[0] - segment.start_s, b[1], b[2], b[3], b[4])
                    for b in in_seg
                ],
                persistence=track.persistence,
                corner_affinity=track.corner_affinity,
            )
            synth = TrackSummary(
                dominant_track_id=track.track_id,
                persistent_track_ids=[],
                facecam_candidate_track_ids=[],
                side_by_side_pair=None,
                dominant_persistence=1.0,
            )
            built = build_tracks(
                Layout.face_track, synth, source_w, source_h, native_fps,
                seg_len, seg_bounds, [local], aspect=fmt.rational,
            )[0]
            keys.extend(_shift(k, segment.start_s) for k in built.keys)
            if segment.mode != "auto":
                spans.extend(_coverage_spans(segment, in_seg))
        else:
            # No present target: the M6f-J1 static centered window
            # (face_follow with no dominant track) — honest fallback.
            built = build_tracks(
                Layout.face_follow,
                TrackSummary(
                    dominant_track_id=None, persistent_track_ids=[],
                    facecam_candidate_track_ids=[], side_by_side_pair=None,
                    dominant_persistence=0.0,
                ),
                source_w, source_h, native_fps, seg_len, [], [],
                aspect=fmt.rational,
            )[0]
            keys.extend(
                _shift(k, segment.start_s) for k in built.keys
            )
            if segment.mode != "auto":
                spans.append(
                    DegradedSpan(
                        start_s=segment.start_s, end_s=segment.end_s,
                        reason="no_detections",
                    )
                )

    # Drop the duplicate key exactly at a segment boundary (it belongs
    # to the earlier segment) — times stay strictly ascending.
    deduped = []
    for k in keys:
        if deduped and k.t <= deduped[-1].t:
            continue
        deduped.append(k)
    return RegionTrack(role="main", keys=deduped), spans
