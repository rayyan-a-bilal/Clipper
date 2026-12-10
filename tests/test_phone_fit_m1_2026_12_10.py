"""Phone-fit card M1/M2 (2026-12-10) — shell containment + clip preview quality.

Measured blowouts at 390x844 (iPhone 14 Pro Max, iOS Safari zooms the whole session
out when scrollWidth > viewport): job detail 438px, clip page 726px. Both traced to
grid items with the default `min-width: auto` letting content min-content widen the
shell/layout column. These pins lock the fixes; the live Playwright probe (card)
verifies the rendered result.
"""

from __future__ import annotations

import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[1] / "src/clipper/web"


def _css() -> str:
    return (WEB / "static/app.css").read_text()


# ---------------------------------------------------------------------------
# M1 — shell containment
# ---------------------------------------------------------------------------


def test_shellcol_has_zero_min_width():
    """The grid-item auto-minimum is the root cause of both measured blowouts."""
    css = _css()
    m = re.search(r"\.shellcol \{([^}]*)\}", css)
    assert m, ".shellcol rule missing"
    assert "min-width: 0" in m.group(1)


def test_clip_layout_tracks_are_all_minmax_zero():
    """Base + both collapse rules must use minmax(0, ...) — never bare `1fr`/`Nrfr`."""
    css = _css()
    m = re.search(r"\.clip-layout \{([^}]*)\}", css)
    assert m and "minmax(0, 5fr)" in m.group(1) and "minmax(0, 7fr)" in m.group(1)
    # collapse rules (media query + phone view mode)
    pat = (
        r'\.clip-layout,\s*(?:html\[data-view="phone"\] )?'
        r"\.postlayout \{\s*grid-template-columns: minmax\(0, 1fr\);"
    )
    hits = re.findall(pat, css)
    assert len(hits) == 2, "expected BOTH the @media 980px rule and the phone rule"
    # no bare-fr clip-layout declaration survives anywhere
    bare_pat = r"\.clip-layout[^{]*\{[^}]*grid-template-columns: (?!minmax\(0)\d*fr"
    bare = re.search(bare_pat, css)
    assert bare is None


def test_clip_layout_children_cannot_widen_tracks():
    css = _css()
    m = re.search(r"\.clip-layout > \* \{([^}]*)\}", css)
    assert m and "min-width: 0" in m.group(1)
    m2 = re.search(r"\.clip-side \{([^}]*)\}", css)
    assert m2 and "min-width: 0" in m2.group(1)


def test_editor_heading_hints_wrap_on_phone():
    """Global `button { white-space: nowrap }` is inherited by .edtoggle .dim —
    the 667px 'drag the handles' hint must wrap (measured overflow at 390px)."""
    css = _css()
    m = re.search(r"\.edtoggle \.dim \{([^}]*)\}", css)
    assert m and "white-space: normal" in m.group(1)
    m2 = re.search(r"\.edtoggle \{([^}]*)\}", css)
    assert m2 and "flex-wrap: wrap" in m2.group(1)
    # the button's OWN text (heading label) also inherits the global nowrap —
    # measured: 'Motion & shape — output format' overflowed 38px at 390px
    assert m2 and "white-space: normal" in m2.group(1)
    m3 = re.search(r"\.scrubrow \{([^}]*)\}", css)
    assert m3 and "flex-wrap: wrap" in m3.group(1)


def test_video_is_capped_at_container_width():
    css = _css()
    m = re.search(r"\nvideo \{([^}]*)\}", css)
    assert m and "max-width: 100%" in m.group(1)


# ---------------------------------------------------------------------------
# M2 — clip preview phone quality
# ---------------------------------------------------------------------------


def test_phone_video_takes_natural_height():
    css = _css()
    m = re.search(r'html\[data-view="phone"\] video \{([^}]*)\}', css)
    assert m and "max-height: none" in m.group(1)


def test_clip_video_plays_inline_on_ios():
    """Without playsinline, iPhone forces fullscreen playback — bad for a QC loop."""
    html = (WEB / "templates/clip_detail.html").read_text()
    m = re.search(r"<video\b[^>]*>", html)
    assert m, "clip video tag missing"
    assert "playsinline" in m.group(0)
    assert "webkit-playsinline" in m.group(0)
    # unchanged contracts
    assert 'controls' in m.group(0) and 'preload="metadata"' in m.group(0)


def test_fixes_are_noop_on_desktop():
    """The containment rules only bind when something would overflow; the desktop
    two-column layout is untouched (base clip-layout keeps two fr tracks)."""
    css = _css()
    m = re.search(r"\.clip-layout \{([^}]*)\}", css)
    assert "5fr" in m.group(1) and "7fr" in m.group(1)


# ---------------------------------------------------------------------------
# M3 — job head collapse (user-reported 2026-12-10: "job title is smushed")
# ---------------------------------------------------------------------------


def test_jobhead_stacks_on_narrow_screens():
    """Measured: at 390px the .jobhead `minmax(0,1fr) auto` grid gave the 322px
    action cluster its min-content and crushed the title H1 to 16px wide × 912px
    tall (one letter per line). Narrow screens must stack acts under the title."""
    css = _css()
    # a collapse rule for .jobhead must exist (media query and/or phone mode)
    m = re.search(r"\.jobhead \{([^}]*)\}", css)
    assert m, ".jobhead rule missing"
    collapses = re.findall(
        r"\.jobhead \{[^}]*grid-template-columns: minmax\(0, 1fr\);[^}]*\}", css
    )
    assert collapses, "no single-column .jobhead collapse rule found"
    # the action cluster must be allowed to wrap once stacked
    acts_rules = re.findall(r"\.jobhead-acts \{[^}]*flex-wrap: wrap;[^}]*\}", css)
    assert acts_rules, ".jobhead-acts never wraps"


def test_jobhead_base_is_still_two_columns_on_desktop():
    css = _css()
    m = re.search(r"\.jobhead \{([^}]*)\}", css)
    assert "minmax(0, 1fr) auto" in m.group(1)
