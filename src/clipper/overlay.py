"""PURE tracking-overlay serializer (studio-redesign S4a, D-S4a-2 —
docs/spec/cards/studio-redesign-2026-12-11.md §S4a decisions; contract
mirror in docs/spec/contracts.md §S4a).

Maps a per-clip ``ClipLayoutArtifact``'s region tracks (SOURCE-pixel
``CropKey``s at clip-relative times, native-fps density) to the studio
reframe overlay shape: boxes normalized 0..1 by the source dims (the
``FaceDetection`` convention, no ``score``), rounded to 4 decimals.

No I/O, no adapters — the editor envelope (``GET /api/ui/clips/{id}/
editor``) embeds the output directly; it is a TRANSIENT API view (same
status as ``captions.ass_to_events`` output), NOT a persisted artifact.

Zero-is-valid: zero tracks → empty list; a track with zero keys → empty
boxes; non-positive source dims → empty overlay with the dims echoed
(normalization is undefined — honest, never a ZeroDivisionError).
"""
from __future__ import annotations

from clipper.models import ClipLayoutArtifact

#: Decimal precision for normalized boxes (payload discipline: native-fps
#: keys over long clips; 1e-4 of a 1920px frame is ~0.2px — sub-pixel).
_OVERLAY_PRECISION = 4


def _norm(v: float, span: int) -> float:
    return round(v / span, _OVERLAY_PRECISION)


def tracking_overlay(artifact: ClipLayoutArtifact) -> dict:
    """``ClipLayoutArtifact`` → the tracking-overlay JSON (D-S4a-2).

    ``{"source_width", "source_height", "tracks": [{"role", "boxes":
    [{"t", "x", "y", "w", "h"}]}]}`` — ``t`` stays the clip-relative key
    time (seconds); ``x/y/w/h`` are normalized by the source dims.
    """
    sw = artifact.source_width
    sh = artifact.source_height
    if sw <= 0 or sh <= 0:
        # Normalization is undefined — echo the dims, ship an empty
        # overlay rather than raising or dividing by zero.
        return {
            "source_width": sw,
            "source_height": sh,
            "tracks": [],
        }
    tracks = [
        {
            "role": track.role,
            "boxes": [
                {
                    "t": key.t,
                    "x": _norm(key.x, sw),
                    "y": _norm(key.y, sh),
                    "w": _norm(key.w, sw),
                    "h": _norm(key.h, sh),
                }
                for key in track.keys
            ],
        }
        for track in artifact.tracks
    ]
    return {
        "source_width": sw,
        "source_height": sh,
        "tracks": tracks,
    }
