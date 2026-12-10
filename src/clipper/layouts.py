"""Pure layout decision and crop-track generation (M6d — docs/spec/m6.md).

No I/O, no adapters, no GPU, no numpy. Unit-testable with synthetic
`FaceTrack` objects and a `TrackSummary` only.

Layout decision (highest precedence first):
  1. facecam candidate present        -> facecam
  2. side_by_side pair                -> split_screen
  3. a persistent track (>= 0.6)      -> face_track
  4. otherwise                        -> center_crop   (NO FACE IS NORMAL)

`build_tracks` emits `RegionTrack`s whose keys are the M0 `CropKey`:
  - CLIP-RELATIVE timestamps starting at 0.0
  - round(duration_s * native_fps) + 1 keys per track (NATIVE fps grid)
  - coordinates are SOURCE pixels, integers
  - motion segments are LINEAR INTERPOLATION between computed positions
"""
from __future__ import annotations

import math

from clipper.models import CropKey, FaceTrack, Layout, RegionTrack, TrackSummary

# --- Module constants (M6d) ---
EMA_TAU_S = 0.8               # EMA time constant for face_track panning
DEAD_ZONE = 0.20              # no motion while centroid within central 20% of window
MAX_PAN_FRAC_PER_S = 0.30     # velocity clamp, fraction of window width per second
# --- Module constants (M6f) — face_follow: MORE RESPONSIVE "subtle" pan law
FOLLOW_EMA_TAU_S = 0.5
FOLLOW_DEAD_ZONE = 0.10
FOLLOW_MAX_PAN_FRAC_PER_S = 0.40
DEFAULT_FOLLOW_PERSISTENCE_MIN = 0.30  # config default (faces.follow_persistence_min)
ASPECT = 9 / 16               # output aspect (exact in binary floating point)
FACECAM_ENLARGE = 4.0         # facecam square side = max(mean face w, h) * this


def decide_layout(
    summary: TrackSummary,
    source_w: int,  # noqa: ARG001 — geometry is irrelevant to the decision
    source_h: int,  # noqa: ARG001 — kept on the card's signature
    face_follow_enabled: bool = True,
    follow_persistence_min: float = DEFAULT_FOLLOW_PERSISTENCE_MIN,
) -> Layout:
    """Decide the layout from the per-clip track summary.

    Precedence (M6f): facecam > split_screen > face_track > face_follow
    > center_crop. face_track requires a PERSISTENT track (M6c bar 0.6);
    face_follow requires `face_follow_enabled` AND the dominant track's
    persistence >= `follow_persistence_min` (default 0.30, config knob
    `faces.follow_persistence_min`). A faceless clip (empty summary) is a
    NORMAL state -> center_crop.
    """
    if summary.facecam_candidate_track_ids:
        return Layout.facecam
    if summary.side_by_side_pair is not None:
        return Layout.split_screen
    if summary.persistent_track_ids:
        return Layout.face_track
    if (
        face_follow_enabled
        and summary.dominant_track_id is not None
        and summary.dominant_persistence >= follow_persistence_min
    ):
        return Layout.face_follow
    return Layout.center_crop


# --- Geometry helpers (SOURCE pixels) ---

def _check_dims(
    source_w: int, source_h: int, native_fps: float, duration_s: float
) -> None:
    if source_w <= 0 or source_h <= 0:
        raise ValueError(f"source dims must be positive, got {source_w}x{source_h}")
    if native_fps <= 0:
        raise ValueError(f"native_fps must be positive, got {native_fps}")
    if duration_s < 0:
        raise ValueError(f"duration_s must be >= 0, got {duration_s}")


def _center_window(
    source_w: int,
    source_h: int,
    aw: int = 9,
    ah: int = 16,
) -> tuple[int, int, int, int]:
    """Largest EXACT aw:ah integer window fitting inside the source, centered.

    w = aw*k, h = ah*k, k = min(source_w // aw, source_h // ah) (Q4:
    the cell generalises the M6d exact 9:16 rule; defaults keep tiktok
    byte-identical). Centering uses integer floors; the window always
    fits: 0 <= (sw - w) // 2 and 0 <= (sh - h) // 2 (w <= sw, h <= sh).
    """
    k = min(source_w // aw, source_h // ah)
    if k < 1:
        raise ValueError(
            f"source {source_w}x{source_h} too small for one {aw}x{ah} cell"
        )
    w, h = aw * k, ah * k
    x = (source_w - w) // 2
    y = (source_h - h) // 2
    return x, y, w, h


def _track_window(
    source_w: int,
    source_h: int,
    aw: int = 9,
    ah: int = 16,
) -> tuple[int, int]:
    """Full-length window at aw:ah (Q4: aspect-aware).

    tiktok default preserved: a source at least as wide as the window
    aspect keeps full height (w = round(h * aspect), clamped to
    source_w); a source NARROWER than the aspect keeps full width and
    derives the height (new in Q4 — a 9:16 window over a 16:9 source
    would be taller than the source).
    """
    if source_w * ah >= source_h * aw:
        h = source_h
        w = min(int(round(source_h * (aw / ah))), source_w)
    else:
        w = source_w
        h = min(int(round(source_w * (ah / aw))), source_h)
    return w, h


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def _key_times(native_fps: float, duration_s: float) -> list[float]:
    n = round(duration_s * native_fps)
    return [i / native_fps for i in range(n + 1)]


def _static_track(
    role: str,
    x: int,
    y: int,
    w: int,
    h: int,
    native_fps: float,
    duration_s: float,
) -> RegionTrack:
    keys = [
        CropKey(t=t, x=x, y=y, w=w, h=h) for t in _key_times(native_fps, duration_s)
    ]
    return RegionTrack(role=role, keys=keys)


def _find_track(tracks: list[FaceTrack], track_id: int, layout: Layout) -> FaceTrack:
    for track in tracks:
        if track.track_id == track_id:
            return track
    raise ValueError(
        f"layout {layout.value} requires track {track_id} but it is not in `tracks`"
    )


def _mean_centroid_and_size(
    track: FaceTrack, source_w: int, source_h: int
) -> tuple[float, float, float, float]:
    """Mean SOURCE-pixel centroid (cx, cy) and mean SOURCE-pixel box (bw, bh)."""
    boxes = track.boxes
    n = len(boxes)
    cx = sum((b[1] + b[3] / 2.0) * source_w for b in boxes) / n
    cy = sum((b[2] + b[4] / 2.0) * source_h for b in boxes) / n
    bw = sum(b[3] for b in boxes) / n * source_w
    bh = sum(b[4] for b in boxes) / n * source_h
    return cx, cy, bw, bh


def _sample(events: list[tuple[float, float]], i: int, t: float) -> float:
    """Linear interpolation of events[(t_i, v_i)] (t increasing) at time t.

    `i` is an index with events[i][0] <= t < events[i+1][0] (caller walks a
    two-pointer).
    """
    if t <= events[0][0]:
        return events[0][1]
    if t >= events[-1][0]:
        return events[-1][1]
    e0, e1 = events[i], events[i + 1]
    if e1[0] == e0[0]:
        return e1[1]
    frac = (t - e0[0]) / (e1[0] - e0[0])
    return e0[1] + frac * (e1[1] - e0[1])


def _build_face_track(
    track: FaceTrack,
    source_w: int,
    source_h: int,
    native_fps: float,
    duration_s: float,
    shot_boundaries: list[float],
    ema_tau_s: float = EMA_TAU_S,
    dead_zone: float = DEAD_ZONE,
    max_pan_frac_per_s: float = MAX_PAN_FRAC_PER_S,
    aw: int = 9,
    ah: int = 16,
) -> RegionTrack:
    """Single aw:ah window following the dominant face centroid (Q4-aware).

    Pan axis (Q4): a height-limited window (source at least as wide as
    the aspect — the tiktok case) pans on x exactly as M6d; a width-
    limited window (e.g. a 9:16 crop over a 16:9 source) pans on y with
    the identical law.

    The window follows the per-detection target (centered on the
    centroid, clamped to the source) with:
      - EMA smoothing: alpha = 1 - exp(-dt / ema_tau_s)
      - dead zone: no motion while the centroid is within the central
        `dead_zone` fraction of the crop window
      - velocity clamp: |dx| <= max_pan_frac_per_s * w * dt
      - hard reset at shot boundaries (jump straight to the new target,
        no smoothing)
    Output keys: linear interpolation between computed positions on the
    native-fps grid. Defaults are the M6d face_track law; M6f face_follow
    passes the FOLLOW_* (more responsive) constants.
    """
    w, h = _track_window(source_w, source_h, aw, ah)
    # Pan axis: a full-width window (Q4 landscape over portrait source)
    # pans vertically; otherwise the M6d horizontal pan.
    pan_x = w < source_w
    along = float(source_w) if pan_x else float(source_h)
    win = float(w) if pan_x else float(h)
    lo, hi = 0.0, along - win

    # Per-detection centroids in SOURCE pixels, on the pan axis
    dets = sorted(
        (
            (b[0], ((b[1] + b[3] / 2.0) * source_w) if pan_x
             else ((b[2] + b[4] / 2.0) * source_h))
        )
        for b in track.boxes
    )
    bounds = sorted(b for b in shot_boundaries if b > 0 and b < duration_s)

    events: list[tuple[float, float]] = []
    state: float | None = None
    prev_t: float | None = None
    for t, cx in dets:
        target = _clamp(cx - win / 2.0, float(lo), float(hi))
        crossed = [
            b
            for b in bounds
            if (prev_t if prev_t is not None else float("-inf")) < b <= t
        ]
        if state is None:
            state = target  # initialize (hard) at the first detection
        elif crossed:
            # Hard reset AT each shot boundary: jump to the new target
            state = target
            for b in crossed:
                events.append((b, state))
        else:
            dt = t - (prev_t or 0.0)
            if dt > 0 and abs(cx - (state + win / 2.0)) > dead_zone * win / 2.0:
                alpha = 1.0 - math.exp(-dt / ema_tau_s)
                step = alpha * (target - state)
                max_step = max_pan_frac_per_s * win * dt
                if step > max_step:
                    step = max_step
                elif step < -max_step:
                    step = -max_step
                state = _clamp(state + step, float(lo), float(hi))
        events.append((t, state))
        prev_t = t

    if not events:
        # Defensive: a face_track always comes from a non-empty track;
        # fall back to a static centered window.
        events = [(0.0, float(_clamp((along - win) / 2.0, float(lo), float(hi))))]

    keys: list[CropKey] = []
    i = 0
    for t in _key_times(native_fps, duration_s):
        while i < len(events) - 1 and events[i + 1][0] < t:
            i += 1
        v = _sample(events, i, t)
        p = int(round(_clamp(v, float(lo), float(hi))))
        keys.append(
            CropKey(t=t, x=p if pan_x else 0, y=0 if pan_x else p, w=w, h=h)
        )
    return RegionTrack(role="main", keys=keys)


def _static_follow_window(
    source_w: int,
    source_h: int,
    native_fps: float,
    duration_s: float,
) -> RegionTrack:
    """M6f faceless fallback (judgment note M6f-J1): a STATIC centered
    aw:ah window (same geometry as the face_track window, centered on
    both axes — y is 0 for the tiktok full-height case) so a forced
    `face_follow` layout on a faceless clip still yields a valid crop
    path."""
    w, h = _track_window(source_w, source_h)
    x = (source_w - w) // 2
    y = (source_h - h) // 2
    return _static_track("main", x, y, w, h, native_fps, duration_s)


def _build_split_screen(
    summary: TrackSummary,
    tracks: list[FaceTrack],
    source_w: int,
    source_h: int,
    native_fps: float,
    duration_s: float,
) -> list[RegionTrack]:
    """Two STATIC full-height 9:16 windows, one per speaker.

    `top` = first member of the side_by_side pair, `bottom` = second
    (deterministic: pair order from the summary). Each window is centered
    on that speaker's mean centroid, clamped to [0, source_w - w].
    """
    pair = summary.side_by_side_pair
    assert pair is not None  # only reached via decide_layout / explicit request
    w, h = _track_window(source_w, source_h)
    hi = source_w - w
    out: list[RegionTrack] = []
    for role, tid in (("top", pair[0]), ("bottom", pair[1])):
        track = _find_track(tracks, tid, Layout.split_screen)
        cx, _cy, _bw, _bh = _mean_centroid_and_size(track, source_w, source_h)
        x = int(_clamp(round(cx - w / 2.0), 0, hi))
        out.append(_static_track(role, x, 0, w, h, native_fps, duration_s))
    return out


def _build_facecam(
    summary: TrackSummary,
    tracks: list[FaceTrack],
    source_w: int,
    source_h: int,
    native_fps: float,
    duration_s: float,
) -> list[RegionTrack]:
    """`main` = static EXACT 9:16 centered content window; `face` = STATIC
    enlarged facecam square on the candidate's mean centroid.

    Face window: square side = round(max(mean face w, h) *
    FACECAM_ENLARGE), clamped to [1, min(source_w, source_h)], centered on
    the mean centroid and clamped to stay inside the source.
    """
    tid = min(summary.facecam_candidate_track_ids)  # deterministic (ids sorted)
    track = _find_track(tracks, tid, Layout.facecam)
    cx, cy, bw, bh = _mean_centroid_and_size(track, source_w, source_h)

    s = max(1, min(int(round(max(bw, bh) * FACECAM_ENLARGE)), min(source_w, source_h)))
    fx = int(_clamp(round(cx - s / 2.0), 0, source_w - s))
    fy = int(_clamp(round(cy - s / 2.0), 0, source_h - s))

    mx, my, mw, mh = _center_window(source_w, source_h)
    return [
        _static_track("main", mx, my, mw, mh, native_fps, duration_s),
        _static_track("face", fx, fy, s, s, native_fps, duration_s),
    ]


def build_tracks(
    layout: Layout,
    summary: TrackSummary,
    source_w: int,
    source_h: int,
    native_fps: float,
    duration_s: float,
    shot_boundaries: list[float],
    tracks: list[FaceTrack],
    aspect: tuple[int, int] = (9, 16),
) -> list[RegionTrack]:
    """Build the per-layout crop tracks for one clip (pure math).

    Q4: `aspect` (an integer (aw, ah) cell, default the tiktok 9:16)
    sizes the SINGLE-window layouts (center_crop / face_track /
    face_follow). The multi-region layouts (split_screen / facecam) keep
    their 9:16 region design — the stages remap them for other formats.

    Judgment note (docs/spec/m6.md M6d): the card's signature carries only
    `summary`, but `TrackSummary` holds track IDS, not the per-frame boxes
    that face_track EMA / split-facecam centering need — so `tracks` (the
    `FaceTrack` list from `clipper.tracking.associate`) is REQUIRED as the
    last parameter.

    Every returned track has exactly `round(duration_s * native_fps) + 1`
    keys at clip-relative times `0.0, 1/fps, …`, integer SOURCE-pixel
    coords inside the source, and per-track-consistent w/h.
    """
    _check_dims(source_w, source_h, native_fps, duration_s)
    if layout == Layout.center_crop:
        x, y, w, h = _center_window(source_w, source_h, aspect[0], aspect[1])
        return [_static_track("main", x, y, w, h, native_fps, duration_s)]
    if layout == Layout.face_track:
        tid = summary.dominant_track_id
        if tid is None:
            raise ValueError("face_track layout requires a dominant track")
        return [_build_face_track(
            _find_track(tracks, tid, Layout.face_track),
            source_w, source_h, native_fps, duration_s, shot_boundaries,
            aw=aspect[0], ah=aspect[1],
        )]
    if layout == Layout.face_follow:
        # M6f: same full-height window as face_track but the MORE
        # RESPONSIVE FOLLOW_* pan law; faceless (judgment note M6f-J1)
        # degrades to a STATIC centered full-height window — never raises.
        tid = summary.dominant_track_id
        track = None
        if tid is not None:
            for tr in tracks:
                if tr.track_id == tid and tr.boxes:
                    track = tr
                    break
        if track is None:
            return [_static_follow_window(
                source_w, source_h, native_fps, duration_s)]
        return [_build_face_track(
            track, source_w, source_h, native_fps, duration_s,
            shot_boundaries,
            ema_tau_s=FOLLOW_EMA_TAU_S,
            dead_zone=FOLLOW_DEAD_ZONE,
            max_pan_frac_per_s=FOLLOW_MAX_PAN_FRAC_PER_S,
            aw=aspect[0], ah=aspect[1],
        )]
    if layout == Layout.split_screen:
        return _build_split_screen(
            summary, tracks, source_w, source_h, native_fps, duration_s)
    if layout == Layout.facecam:
        return _build_facecam(
            summary, tracks, source_w, source_h, native_fps, duration_s)
    raise ValueError(f"unknown layout: {layout!r}")  # pragma: no cover
