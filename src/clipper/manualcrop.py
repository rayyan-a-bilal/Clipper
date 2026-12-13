"""Manual-crop pure core — contract validation + path merge (G1).

manual-crop card `docs/spec/cards/manual-crop-2026-12-13.md` §G1.
PURE — imports only `clipper.models`; no I/O, no ffmpeg, no GPU
(the `render_paths.py` / `layouts.py` discipline). The G2 resolution
(CLIP-layer precedence + `"manual_crop"` dirty token) and the G4 mirror
(HTTP surface) build on this module; neither exists yet.

Product contract (card §0, binding):
  - Automatic is the DEFAULT: `manual_crop` unset (None or empty
    windows) -> the input `crop_path` is returned UNCHANGED (identity).
  - Manual WINS where set; AI fills the gaps (D-MC-3, per KEY).
  - Overlapping manual windows are a HARD error, never silently
    resolved (D-MC-2).

Lane verdicts (card §G1, recorded BEFORE code):
  - Window containment: key `t` is inside window `w` iff
    `w.start_s <= t <= w.end_s`; on adjacent windows the FIRST
    list-order match wins (deterministic).
  - Even rounding (D-MC-3 amendment note): manual x/y are clamped to
    `[0, source - w/h]` then floored to EVEN ints (4:2:0-chroma-safe).
    The AI grid rounds x/y to ARBITRARY ints and is NOT changed —
    unset -> byte-identical is the binding contract.
  - Merged keys KEEP the input key's w/h (the AI path's format-derived
    window size); out-of-window keys are byte-identical.
  - Degenerate sources (window >= source extent) degrade that axis to
    0 — never a broken (negative) crop (D-MC-5 honesty).
"""
from __future__ import annotations

import math

from clipper.models import CropKey, ManualCrop


class ManualCropError(ValueError):
    """A manual-crop contract violation (G4 maps it to a verbatim 422,
    like the other validation surfaces)."""


def validate_manual_crop(
    manual: ManualCrop, *, duration_s: float | None = None
) -> None:
    """Validate the window list; raise :class:`ManualCropError` with a
    concrete message on the first violation. Empty windows are VALID
    (zero-is-valid no-op).

    Rules (card §G1 lane verdict 4):
      - `start_s >= 0` and `start_s < end_s` per window;
      - windows sorted by `start_s` (list order is the contract);
      - no OVERLAPS — `next.start_s >= prev.end_s` (adjacency allowed);
      - `center_x` / `center_y` finite and within 0..1 (D-MC-1);
      - when `duration_s` is given, `end_s <= duration_s` (the window
        must fit the clip — the optional bound the G4 mirror passes).
    """
    for i, w in enumerate(manual.windows):
        if not (math.isfinite(w.start_s) and math.isfinite(w.end_s)):
            raise ManualCropError(
                f"window {i}: start_s/end_s must be finite, got "
                f"({w.start_s!r}, {w.end_s!r})"
            )
        if w.start_s < 0:
            raise ManualCropError(
                f"window {i}: start_s must be >= 0, got {w.start_s!r}"
            )
        if w.start_s >= w.end_s:
            raise ManualCropError(
                f"window {i}: start ({w.start_s!r}) must be < end "
                f"({w.end_s!r})"
            )
        for name, value in (("center_x", w.center_x), ("center_y", w.center_y)):
            if not math.isfinite(value) or not (0.0 <= value <= 1.0):
                raise ManualCropError(
                    f"window {i}: {name} must be in 0..1, got {value!r}"
                )
        if duration_s is not None and w.end_s > duration_s:
            raise ManualCropError(
                f"window {i}: end_s {w.end_s!r} exceeds the clip duration "
                f"({duration_s!r})"
            )
    for a, b in zip(manual.windows, manual.windows[1:], strict=False):
        if b.start_s < a.start_s:
            raise ManualCropError(
                f"windows must be sorted by start_s, got {a.start_s!r} "
                f"before {b.start_s!r}"
            )
        if b.start_s < a.end_s:
            raise ManualCropError(
                f"manual-crop windows overlap: [{a.start_s!r}, "
                f"{a.end_s!r}] and [{b.start_s!r}, {b.end_s!r}] — overlaps "
                "are a hard error, never silently resolved (D-MC-2)"
            )


def _even_axis(center_norm: float, extent: int, win: int) -> int:
    """Normalized center -> source-pixel window origin on one axis.

    `x = round(center * extent - win / 2)`, clamped to
    `[0, extent - win]`, then floored to an EVEN int (D-MC-3 verdict 3:
    odd -> -1; the floor never goes below 0 because the clamp lower
    bound is 0). A window >= the extent on this axis (degenerate probe)
    pins to 0 — never a negative origin.
    """
    if win >= extent:
        return 0
    hi = extent - win
    v = int(round(center_norm * extent - win / 2.0))
    v = max(0, min(hi, v))
    if v % 2:
        v -= 1
    return v


def merge_manual_path(
    crop_path: list[CropKey],
    manual: ManualCrop | None,
    *,
    source_w: int,
    source_h: int,
) -> list[CropKey]:
    """Per-KEY merge of manual windows over an AI `crop_path` (D-MC-3).

    Zero-is-valid: `manual` None or `windows == []` -> the INPUT list is
    returned unchanged (identity — the render path sees today's bytes).

    Otherwise: validate first (hard errors, D-MC-2), then walk the keys
    — a key whose clip-relative `t` falls inside a window (first
    list-order match, boundary-inclusive) takes the window's clamped
    even-int x/y; its `t`/`w`/`h` are kept (the AI path's format-derived
    window size — lane verdict 5). Keys outside every window are
    returned as the SAME objects (byte-identical). The input list is
    never mutated; the output is a new list when anything merged.
    """
    if manual is None or not manual.windows:
        return crop_path
    validate_manual_crop(manual)
    if source_w <= 0 or source_h <= 0:
        raise ManualCropError(
            f"source dims must be positive, got {source_w}x{source_h}"
        )
    merged: list[CropKey] = []
    changed = False
    for key in crop_path:
        window = next(
            (
                w
                for w in manual.windows
                if w.start_s <= key.t <= w.end_s
            ),
            None,
        )
        if window is None:
            merged.append(key)
            continue
        x = _even_axis(window.center_x, source_w, key.w)
        y = _even_axis(window.center_y, source_h, key.h)
        merged.append(CropKey(t=key.t, x=x, y=y, w=key.w, h=key.h))
        changed = True
    if not changed:
        # No key fell inside any window (e.g. the windows sit beyond the
        # last key) — the AI path stands, unchanged.
        return crop_path
    return merged
