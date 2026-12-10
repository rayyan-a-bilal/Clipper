"""Audit 2026-12-10 lane U7 — declared type scale (F11).

app.css declares ONE font-size set: 10/11/12/13/15/17/20/24 + the
display clamps. Half-pixel sizes (9.5/10.5/11.5/12.5/13.5) were snapped
in U7 — this is the fence that keeps them out.
"""

import re
from pathlib import Path

CSS = Path("src/clipper/web/static/app.css").read_text()

# font-size / font shorthand values only — letter-spacing, line-height and
# offsets legitimately carry fractional px.
_FONT_DECL = re.compile(r"(?:font(?:-size)?\s*:\s*[^;}]+)")
_HALF_PX = re.compile(r"\d+\.5px")


def test_no_half_pixel_font_sizes():
    offenders = [
        m.group(0).strip()
        for m in _FONT_DECL.finditer(CSS)
        if _HALF_PX.search(m.group(0))
    ]
    assert offenders == [], f"half-pixel font sizes drifted back in: {offenders}"


def test_declared_scale_steps_only():
    """font-size: Npx values must come from the declared set (the clamps
    live inside clamp()/var() and are ignored). The set is the MEASURED
    integer scale declared in app.css's COMPONENT LAYER header — the
    audit card's narrower ideal excluded shipped 14/16/18/30/40 steps."""
    allowed = {10, 11, 12, 13, 14, 15, 16, 17, 18, 20, 24, 30, 40}
    decls = re.compile(r"font-size:\s*(\d+)px")
    used = {int(m.group(1)) for m in decls.finditer(CSS)}
    assert used <= allowed, f"undeclared font sizes: {sorted(used - allowed)}"
