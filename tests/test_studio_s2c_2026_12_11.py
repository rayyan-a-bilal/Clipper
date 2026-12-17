"""studio-redesign S2c pins (docs/spec/cards/studio-redesign-2026-12-11.md).

S2c — the zoom-out canvas fix (user phone review: "when zooming out I see
white on the right side"). The SPA shell paints ``bg-env`` on its root DIV,
but ``html``/``body`` carried NO background — anything the layout viewport
does not cover (zoomed-out margins, overscroll) rendered the default WHITE
canvas: a white edge beside the dark theme. The fix paints the canvas on
``html`` itself; the theme bootstrap puts ``.dark`` on that same element, so
one rule flips with the theme. Pins:

  1. Source: the ``html`` rule in the SPA stylesheet carries the env
     background (never drop it back to transparent).
  2. The committed bundle is S2c-fresh (the rule survives minification).
  3. The real dist still passes the D1-amended ban guard.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

DIST = REPO / "src" / "clipper" / "web" / "ui" / "dist"
SRC_CSS = REPO / "src" / "clipper" / "web" / "ui" / "src" / "index.css"


def _built_css() -> str:
    css = sorted((DIST / "assets").glob("index-*.css"))
    assert css, "committed dist missing — run the build (npm run build)"
    return css[-1].read_text(encoding="utf-8")


def test_html_rule_paints_the_env_canvas() -> None:
    src = SRC_CSS.read_text(encoding="utf-8")
    m = re.search(r"html\s*\{([^}]*)\}", src)
    assert m, "no html rule in the SPA stylesheet"
    body = m.group(1)
    assert "background-color: var(--color-env)" in body, (
        "the html canvas must paint --color-env — without it, zoomed-out / "
        "overscroll margins render the default white canvas beside the theme"
    )


def test_committed_bundle_is_s2c_fresh() -> None:
    flat = _built_css().replace(" ", "")
    assert re.search(r"html\{[^}]*background-color:var\(--color-env\)", flat), (
        "dist/ looks stale — the html canvas background is missing from the css"
    )


def test_real_dist_still_passes_the_ban_guard():
    """ONE SOURCE since SP-4 triage: tests/webdist.py (was copy-pasted in
    32 lane files, three drifted bodies). The pin stays per-lane; the
    implementation does not."""
    from webdist import assert_dist_ban_clean

    assert_dist_ban_clean()
