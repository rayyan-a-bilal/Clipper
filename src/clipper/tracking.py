"""Pure face tracking and track statistics (M6c — docs/spec/m6.md).

No I/O, no detector imports, no GPU, no numpy.
Unit-testable with synthetic `FaceDetection` objects only.
"""
from __future__ import annotations

import math

from clipper.models import (
    CandidateTrack,
    Detection,
    FaceDetection,
    FaceTrack,
    TrackSummary,
)

# --- Module constants (M6c) ---
CORNER_AFFINITY_MIN_FRACTION = 0.8  # >= 80% of frames in same quadrant
CORNER_AFFINITY_MAX_AREA = 0.04     # mean_area must be < this
PERSISTENT_THRESHOLD = 0.6          # persistence >= 0.6 => "persistent"
FACECAM_PERSISTENCE = 0.8           # persistence >= 0.8 for facecam candidate
FACECAM_MAX_AREA = 0.04             # mean_area < 0.04 for facecam candidate
SIDE_BY_SIDE_MAX_RATIO = 2.0        # max/min area ratio for side_by_side pair
# --- Module constants (M6g — track bridging) ---
BRIDGE_MAX_GAP_S = 1.0              # > 1.0s gap = different person/shot, not a dropout
BRIDGE_MAX_CENTROID_DIST = 0.30     # max normalized centroid drift between segments
# --- Module constants (UR-3 — subject association, D-UR-2) ---
SUBJECT_HIGH_CONF = 0.5             # two-stage split: >= this = "high conf" (stage A)
SUBJECT_MAX_GAP_FRAMES = 5          # longer than the face path's 3 (D-UR-2)
VEL_EMA_ALPHA = 0.5                 # EMA weight of the newest centroid displacement
PREDICT_MAX_SHIFT = BRIDGE_MAX_CENTROID_DIST  # prediction shift cap (M6g bar, reused)


def _box_iou(
    a: tuple[float, float, float, float],
    b: tuple[float, float, float, float],
) -> float:
    """IoU of two (x, y, w, h) normalized boxes."""
    ax1, ay1, ax2, ay2 = a[0], a[1], a[0] + a[2], a[1] + a[3]
    bx1, by1, bx2, by2 = b[0], b[1], b[0] + b[2], b[1] + b[3]
    ix1, iy1 = max(ax1, bx1), max(ay1, by1)
    ix2, iy2 = min(ax2, bx2), min(ay2, by2)
    iw = max(0.0, ix2 - ix1)
    ih = max(0.0, iy2 - iy1)
    inter = iw * ih
    if inter <= 0.0:
        return 0.0
    aa = (ax2 - ax1) * (ay2 - ay1)
    ab = (bx2 - bx1) * (by2 - by1)
    union = aa + ab - inter
    return inter / union if union > 0.0 else 0.0


def _centroid_quadrant(cx: float, cy: float) -> str:
    """Quadrant label for a normalized centroid (cx, cy) in [0, 1]."""
    if cx < 0.5:
        return "tl" if cy < 0.5 else "bl"
    return "tr" if cy < 0.5 else "br"


def associate(
    detections_by_frame: list[list[FaceDetection]],
    iou_threshold: float = 0.3,
    max_gap_frames: int = 3,
) -> list[FaceTrack]:
    """Group per-frame detections into face tracks via greedy IoU matching.

    Track IDs are assigned 0, 1, 2, … in order of first appearance.
    A track survives up to `max_gap_frames` consecutive frames without a
    match before being finalized; any re-appearance then creates a new track.

    Args:
        detections_by_frame: list of frames; each frame is a list of
            FaceDetection (normalized x/y/w/h in [0, 1]).
        iou_threshold: minimum IoU (against the track's last box) needed to
            link a detection to an existing track.
        max_gap_frames: maximum number of consecutive unmatched frames a track
            may go through before being finalized.

    Returns:
        FaceTrack objects ordered by track_id (= first-appearance order).
    """
    if not detections_by_frame:
        return []

    # Invariant: tracks_data[tid]["boxes"] is non-empty whenever tid is in keys.
    tracks_data: dict[int, dict] = {}
    active: set[int] = set()
    next_id = 0

    for detections in detections_by_frame:
        if not detections:
            for tid in list(active):
                tracks_data[tid]["gap"] += 1
                if tracks_data[tid]["gap"] > max_gap_frames:
                    active.discard(tid)
            continue

        # Greedy IoU matching against each active track's most recent box
        candidates: list[tuple[float, int, int]] = []
        for tid in sorted(active):
            boxes = tracks_data[tid]["boxes"]
            if not boxes:
                continue
            lb = boxes[-1]  # (t, x, y, w, h)
            l_xywh = (lb[1], lb[2], lb[3], lb[4])
            for d_idx, det in enumerate(detections):
                d_xywh = (det.x, det.y, det.w, det.h)
                iou = _box_iou(l_xywh, d_xywh)
                if iou >= iou_threshold:
                    candidates.append((iou, tid, d_idx))

        # Greedy: highest IoU first; tie-break (tid asc, d_idx asc)
        candidates.sort(key=lambda c: (-c[0], c[1], c[2]))
        matched_tids: set[int] = set()
        matched_dets: set[int] = set()
        matches: dict[int, int] = {}  # d_idx -> tid

        for _, tid, d_idx in candidates:
            if tid in matched_tids or d_idx in matched_dets:
                continue
            matched_tids.add(tid)
            matched_dets.add(d_idx)
            matches[d_idx] = tid

        for d_idx, det in enumerate(detections):
            box = (det.t, det.x, det.y, det.w, det.h)
            if d_idx in matches:
                tid = matches[d_idx]
                tracks_data[tid]["boxes"].append(box)
                tracks_data[tid]["gap"] = 0
            else:
                tid = next_id
                next_id += 1
                tracks_data[tid] = {"boxes": [box], "gap": 0}
                active.add(tid)

        # Unmatched active tracks: count the gap, finalize if exceeded
        for tid in list(active):
            if tid not in matched_tids:
                tracks_data[tid]["gap"] += 1
                if tracks_data[tid]["gap"] > max_gap_frames:
                    active.discard(tid)

    return [
        FaceTrack(
            track_id=tid,
            boxes=tracks_data[tid]["boxes"],
            persistence=0.0,
            corner_affinity=None,
        )
        for tid in sorted(tracks_data)
    ]


def _centroid(box: tuple) -> tuple[float, float]:
    """(cx, cy) of a (t, x, y, w, h) box (normalized units, t ignored)."""
    _t, x, y, w, h = box
    return x + w / 2.0, y + h / 2.0


def _predicted_box(
    last: tuple[float, float, float, float],
    vx: float,
    vy: float,
    idle_frames: int,
) -> tuple[float, float, float, float]:
    """Constant-velocity prediction (UR-3 verdict 3 — the pure-Python
    stand-in for ByteTrack's Kalman): the last box shifted by
    `vel * (idle_frames + 1)`, per-axis shift capped at
    `PREDICT_MAX_SHIFT` (the M6g centroid-drift bar, reused)."""
    x, y, w, h = last
    shift = idle_frames + 1

    def _cap(d: float) -> float:
        return max(-PREDICT_MAX_SHIFT, min(PREDICT_MAX_SHIFT, d))

    return x + _cap(vx * shift), y + _cap(vy * shift), w, h


def associate_subjects(
    detections_by_frame: list[list[Detection]],
    *,
    high_conf: float = SUBJECT_HIGH_CONF,
    iou_threshold: float = 0.3,
    max_gap_frames: int = SUBJECT_MAX_GAP_FRAMES,
) -> list[CandidateTrack]:
    """Group per-frame unified detections into subject tracks (UR-3,
    card `docs/spec/cards/subject-track-2026-12-14.md` — D-UR-2: "ByteTrack's
    IDEA in pure Python, not BoxMOT"). PURE: no I/O, no detector, no numpy.

    Differences from the frozen face path `associate` (which stays
    byte-unchanged — the G2 face-regression bar):

    - TWO-STAGE MATCHING: high-conf detections (`conf >= high_conf`) match
      first (stage A); LOW-conf detections only RECOVER tracks stage A left
      unmatched (stage B). A low-conf detection NEVER creates a track —
      noise discipline.
    - CONSTANT-VELOCITY PREDICTION: matching runs against the track's last
      box shifted by its EMA centroid velocity (`_predicted_box`) — so a
      subject whose per-frame motion exceeds its own box width (fast
      motion) still associates, and crossing subjects keep their ids
      (last-box greedy swaps them).
    - CLASS COHERENCE: a match requires EQUAL `class_label` — a person
      track never absorbs a dog that crosses it.
    - LONGER GAP TOLERANCE: default `max_gap_frames=5` vs the face path's
      3. Gap counting/finalization is the same idiom as `associate`:
      gap > max ⇒ finalized; a re-appearance after finalization is a NEW
      track (honest — `bridge_tracks` can rejoin >1.0 s gaps downstream).

    Track IDs are assigned 0, 1, 2, … in order of first appearance (same
    convention as `associate`). Returns `CandidateTrack` rows with
    `thumbnail=None` (honest — thumbnail files are UR-4a's serving lane;
    the model is frozen, no contract change here).

    Args:
        detections_by_frame: per-frame lists of unified `Detection` rows
            (the UR-2 detector vocabulary; normalized boxes).
        high_conf: stage-A/stage-B confidence split.
        iou_threshold: minimum IoU (predicted box vs detection) to link.
        max_gap_frames: consecutive unmatched frames a track survives.
    """
    if not detections_by_frame:
        return []

    # Invariant: tracks_data[tid]["boxes"] is non-empty whenever tid is a key.
    tracks_data: dict[int, dict] = {}
    active: set[int] = set()
    next_id = 0

    for detections in detections_by_frame:
        high = [(i, d) for i, d in enumerate(detections) if d.conf >= high_conf]
        low = [(i, d) for i, d in enumerate(detections) if d.conf < high_conf]

        def _stage(
            pairs: list[tuple[int, Detection]],
            tids: set[int],
        ) -> dict[int, int]:
            """Greedy matching (verdict 2 + amendment) of `pairs` against
            the tracks in `tids`, against each track's PREDICTED box, same
            class_label only. Acceptance: IoU >= threshold OR predicted-
            centroid distance <= PREDICT_MAX_SHIFT (velocity bootstrap —
            a brand-new track has vel=0, so its first motion frame has
            zero IoU; the centroid bar is the M6g bridge idiom). Ranking:
            (-iou, dist, tid, det index)."""
            cands: list[tuple[float, float, int, int]] = []
            for tid in sorted(tids):
                st = tracks_data[tid]
                last = st["boxes"][-1]
                pred = _predicted_box(
                    (last[1], last[2], last[3], last[4]),
                    st["vx"],
                    st["vy"],
                    st["gap"],
                )
                pc = (pred[0] + pred[2] / 2.0, pred[1] + pred[3] / 2.0)
                for d_idx, d in pairs:
                    if d.class_label != st["label"]:
                        continue
                    iou = _box_iou(pred, d.box)
                    dc = (d.box[0] + d.box[2] / 2.0, d.box[1] + d.box[3] / 2.0)
                    dist = math.hypot(dc[0] - pc[0], dc[1] - pc[1])
                    if iou >= iou_threshold or dist <= PREDICT_MAX_SHIFT:
                        cands.append((iou, dist, tid, d_idx))
            cands.sort(key=lambda c: (-c[0], c[1], c[2], c[3]))
            matched_tids: set[int] = set()
            matched_dets: set[int] = set()
            matches: dict[int, int] = {}
            for _, _dist, tid, d_idx in cands:
                if tid in matched_tids or d_idx in matched_dets:
                    continue
                matched_tids.add(tid)
                matched_dets.add(d_idx)
                matches[d_idx] = tid
            return matches

        def _extend(tid: int, d: Detection) -> None:
            st = tracks_data[tid]
            last = st["boxes"][-1]
            c_new = (d.box[0] + d.box[2] / 2.0, d.box[1] + d.box[3] / 2.0)
            c_old = (last[1] + last[3] / 2.0, last[2] + last[4] / 2.0)
            st["vx"] = (
                1.0 - VEL_EMA_ALPHA
            ) * st["vx"] + VEL_EMA_ALPHA * (c_new[0] - c_old[0])
            st["vy"] = (
                1.0 - VEL_EMA_ALPHA
            ) * st["vy"] + VEL_EMA_ALPHA * (c_new[1] - c_old[1])
            st["boxes"].append((d.t, d.box[0], d.box[1], d.box[2], d.box[3]))
            st["gap"] = 0

        if not detections:
            for tid in list(active):
                tracks_data[tid]["gap"] += 1
                if tracks_data[tid]["gap"] > max_gap_frames:
                    active.discard(tid)
            continue

        # Stage A: high-conf detections first.
        used_dets: set[int] = set()
        matches = _stage(high, active)
        matched_tids: set[int] = set(matches.values())
        for d_idx, tid in matches.items():
            _extend(tid, detections[d_idx])
            used_dets.add(d_idx)

        # The tracks stage A left unmatched — computed BEFORE any new
        # track creation, so fresh tracks never take part in stage B.
        remaining = {tid for tid in active if tid not in matched_tids}

        # Stage B: low-conf recovery for those tracks. Low-conf detections
        # NEVER create a track (verdict 2) and unmatched ones are dropped.
        if low and remaining:
            for d_idx, tid in _stage(low, remaining).items():
                _extend(tid, detections[d_idx])
                matched_tids.add(tid)

        # Unmatched high-conf detections create NEW tracks (class from the
        # detection). New tids join `matched_tids` so the gap loop below
        # does not count their creation frame.
        for d_idx, d in high:
            if d_idx in used_dets:
                continue
            new_tid = next_id
            next_id += 1
            tracks_data[new_tid] = {
                "boxes": [(d.t, d.box[0], d.box[1], d.box[2], d.box[3])],
                "gap": 0,
                "vx": 0.0,
                "vy": 0.0,
                "label": d.class_label,
            }
            active.add(new_tid)
            matched_tids.add(new_tid)

        # Unmatched active tracks: count the gap, finalize if exceeded.
        for tid in list(active):
            if tid not in matched_tids:
                tracks_data[tid]["gap"] += 1
                if tracks_data[tid]["gap"] > max_gap_frames:
                    active.discard(tid)

    return [
        CandidateTrack(
            track_id=tid,
            class_label=tracks_data[tid]["label"],
            boxes=[tuple(b) for b in tracks_data[tid]["boxes"]],
            thumbnail=None,
        )
        for tid in sorted(tracks_data)
    ]


def bridge_tracks(
    tracks: list[FaceTrack],
    max_gap_s: float = BRIDGE_MAX_GAP_S,
    max_centroid_dist: float = BRIDGE_MAX_CENTROID_DIST,
) -> list[FaceTrack]:
    """Re-join fragmented tracks (M6g, docs/spec/m6.md M6g-1).

    `associate` finalizes a track after a short detection dropout
    (max_gap_frames) and a re-appearance starts a NEW track id. A single
    speaker split into 2+ segments then breaks `build_tracks` (it follows
    only the DOMINANT track — the crop freezes at that segment's last
    position). Merging the segments back into one track lets the crop
    path follow the speaker end-to-end.

    Deterministic greedy, tracks considered in FIRST-APPEARANCE order
    (first-box time ASC, ties track_id ASC — input order independent):
      - B merges into an already-merged M IFF `last(M).t < first(B).t`
        (strict, no time overlap), `first(B).t - last(M).t <= max_gap_s`
        AND centroid distance `dist(last(M), first(B)) <= max_centroid_dist`
        (normalized units — see `_centroid`);
      - multiple eligible M: smallest centroid distance, ties by smaller
        merged track_id; none → B stands alone;
      - result: EARLIEST segment's track_id kept, boxes concatenated in
        time order, all boxes unchanged.

    Box count is preserved across the merge (persistence math is
    unchanged; `summarize` sees one continuous track instead of several).
    """
    if not tracks:
        return []

    ordered = sorted(
        tracks,
        key=lambda t: (t.boxes[0][0] if t.boxes else float("inf"), t.track_id),
    )
    merged: list[dict] = []  # {"tid", "boxes"}

    for track in ordered:
        boxes = list(track.boxes)
        if not boxes:
            merged.append({"tid": track.track_id, "boxes": []})
            continue
        first_t = boxes[0][0]
        first_c = _centroid(boxes[0])
        best: tuple | None = None  # (dist, merged_index, tid)
        for mi, m in enumerate(merged):
            mboxes = m["boxes"]
            if not mboxes:
                continue
            if mboxes[-1][0] >= first_t:      # strict: no time overlap
                continue
            gap = first_t - mboxes[-1][0]
            if gap > max_gap_s:
                continue
            mc = _centroid(mboxes[-1])
            dist = math.hypot(first_c[0] - mc[0], first_c[1] - mc[1])
            if dist > max_centroid_dist:
                continue
            key = (dist, mi, m["tid"])
            if best is None or key < best:
                best = key
        if best is None:
            merged.append({"tid": track.track_id, "boxes": boxes})
        else:
            _dist, mi, _tid = best
            merged[mi]["boxes"].extend(boxes)

    return [
        FaceTrack(
            track_id=m["tid"],
            boxes=[(b[0], b[1], b[2], b[3], b[4]) for b in m["boxes"]],
            persistence=0.0,
            corner_affinity=None,
        )
        for m in merged
    ]


def track_stats(
    track: FaceTrack,
    frame_count: int,
    frame_w: int = 0,  # noqa: ARG001 — boxes are normalized; kept for API symmetry
    frame_h: int = 0,  # noqa: ARG001
) -> dict:
    """Compute persistence, mean_area, corner_affinity, and mean_cx for a track.

    Args:
        track: FaceTrack with boxes as (t, x, y, w, h) normalized tuples.
        frame_count: total frames in the vision segment.
        frame_w / frame_h: vision frame dimensions (unused; boxes are
            already normalized — kept for API symmetry).

    Returns:
        {
            "persistence": float,
            "mean_area": float,
            "corner_affinity": "tl" | "tr" | "bl" | "br" | None,
            "mean_cx": float,
        }
    """
    if not track.boxes or frame_count <= 0:
        return {
            "persistence": 0.0,
            "mean_area": 0.0,
            "corner_affinity": None,
            "mean_cx": 0.5,
        }

    n = len(track.boxes)
    persistence = n / frame_count

    areas = [b[3] * b[4] for b in track.boxes]
    mean_area = sum(areas) / n

    # Corner affinity: >= CORNER_AFFINITY_MIN_FRACTION in one quadrant
    # AND mean_area < CORNER_AFFINITY_MAX_AREA
    counts: dict[str, int] = {"tl": 0, "tr": 0, "bl": 0, "br": 0}
    cx_sum = 0.0
    for b in track.boxes:
        cx = b[1] + b[3] / 2.0
        cy = b[2] + b[4] / 2.0
        counts[_centroid_quadrant(cx, cy)] += 1
        cx_sum += cx

    mean_cx = cx_sum / n
    best_q, best_n = max(counts.items(), key=lambda kv: kv[1])

    corner_affinity: str | None = None
    if (
        best_n / n >= CORNER_AFFINITY_MIN_FRACTION
        and mean_area < CORNER_AFFINITY_MAX_AREA
    ):
        corner_affinity = best_q

    return {
        "persistence": persistence,
        "mean_area": mean_area,
        "corner_affinity": corner_affinity,
        "mean_cx": mean_cx,
    }


def summarize(
    tracks: list[FaceTrack],
    frame_count: int,
    frame_w: int = 0,  # noqa: ARG001
    frame_h: int = 0,  # noqa: ARG001
) -> TrackSummary:
    """Build a TrackSummary from a set of face tracks.

    Args:
        tracks: FaceTrack list (order-independent; track_id identifies each).
        frame_count: total frames in the vision segment.
        frame_w / frame_h: passed through to track_stats (unused).

    Returns:
        TrackSummary:
          dominant_track_id   — highest persistence, tie-break larger mean_area
          persistent_track_ids — persistence >= PERSISTENT_THRESHOLD
          facecam_candidate_track_ids — corner_affinity set, persistence >=
                                FACECAM_PERSISTENCE, mean_area < FACECAM_MAX_AREA
          side_by_side_pair   — two persistent tracks, horizontally separated
                                (mean_cx on opposite sides of 0.5), mean_area
                                within SIDE_BY_SIDE_MAX_RATIO; None if no pair
    """
    if not tracks or frame_count <= 0:
        return TrackSummary(
            dominant_track_id=None,
            persistent_track_ids=[],
            facecam_candidate_track_ids=[],
            side_by_side_pair=None,
            dominant_persistence=0.0,
        )

    stats: list[tuple[int, dict]] = [
        (t.track_id, track_stats(t, frame_count, frame_w, frame_h))
        for t in tracks
    ]

    # Dominant: highest persistence; tie-break: larger mean_area; then smallest tid
    dominant_tid = max(
        stats, key=lambda s: (s[1]["persistence"], s[1]["mean_area"], -s[0])
    )[0]

    # Persistent tracks (sorted by track_id for determinism)
    persistent = sorted(
        tid for tid, s in stats if s["persistence"] >= PERSISTENT_THRESHOLD
    )

    # Facecam candidates (sorted by track_id for determinism)
    facecam = sorted(
        tid
        for tid, s in stats
        if s["corner_affinity"] is not None
        and s["persistence"] >= FACECAM_PERSISTENCE
        and s["mean_area"] < FACECAM_MAX_AREA
    )

    # Side-by-side pair:
    #   both persistent,
    #   horizontally separated (one cx < 0.5, other cx >= 0.5),
    #   mean_area within SIDE_BY_SIDE_MAX_RATIO of each other.
    # Pick the pair with highest combined persistence; tie-break smallest tid sum.
    side_by_side: tuple[int, int] | None = None
    if len(persistent) >= 2:
        by_tid = dict(stats)
        pids = persistent
        best_key: tuple[float, float, int] = (-1.0, -1.0, -1)
        for i in range(len(pids)):
            for j in range(i + 1, len(pids)):
                tid_a, tid_b = pids[i], pids[j]
                sa, sb = by_tid[tid_a], by_tid[tid_b]
                if sa["mean_area"] <= 0 or sb["mean_area"] <= 0:
                    continue
                # Horizontally separated?
                sep = (
                    (sa["mean_cx"] < 0.5 and sb["mean_cx"] >= 0.5)
                    or (sa["mean_cx"] >= 0.5 and sb["mean_cx"] < 0.5)
                )
                if not sep:
                    continue
                # Area within ratio?
                lo = min(sa["mean_area"], sb["mean_area"])
                hi = max(sa["mean_area"], sb["mean_area"])
                if hi / lo > SIDE_BY_SIDE_MAX_RATIO:
                    continue
                combined_p = sa["persistence"] + sb["persistence"]
                key = (
                    combined_p,
                    min(sa["mean_area"], sb["mean_area"]),
                    -(tid_a + tid_b),
                )
                if key > best_key:
                    best_key = key
                    side_by_side = (tid_a, tid_b)

    # M6f: record the dominant track's persistence for decide_layout
    dominant_persistence = 0.0
    for tid, s in stats:
        if tid == dominant_tid:
            dominant_persistence = s["persistence"]
            break

    return TrackSummary(
        dominant_track_id=dominant_tid,
        persistent_track_ids=persistent,
        facecam_candidate_track_ids=facecam,
        side_by_side_pair=side_by_side,
        dominant_persistence=dominant_persistence,
    )
