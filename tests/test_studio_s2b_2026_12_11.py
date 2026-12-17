"""studio-redesign S2 amendment pins (docs/spec/cards/studio-redesign-2026-12-11.md).

S2b — the phone-fit + glass-readability amendment (user phone review of the
shipped S2 workspace):

  1. The stage rail WRAPS on phones instead of hiding 670px of tabs inside a
     228px overflow scroller (the "looks shit on my phone" fix): the
     GlassTabs container ships ``flex-wrap`` + ``sm:flex-nowrap`` — one
     scrolling pill on desktop, wrapped chips on narrow screens.
  2. Dark-mode glass READS as glass: the ambient wash alphas carry a floor
     (backdrop blur over a flat near-black backdrop renders as a flat card —
     measured on the user's phone) and the dark glass-1 tint is lifted off
     the env so panels read as layers. Floors are pinned so a future "calm
     it down" cannot silently flatten the material again.
  3. The committed bundle is S2b-fresh and the real dist still passes the
     D1-amended ban guard (the rim highlight stays inset white α<=0.30).
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

DIST = REPO / "src" / "clipper" / "web" / "ui" / "dist"
ASSETS = DIST / "assets"
UI_SRC = REPO / "src" / "clipper" / "web" / "ui" / "src"
SRC_CSS = UI_SRC / "index.css"


def _bundle() -> tuple[str, str]:
    js = sorted(ASSETS.glob("index-*.js"))
    css = sorted(ASSETS.glob("index-*.css"))
    assert js and css, "committed dist missing — run the build (npm run build)"
    return (
        js[-1].read_text(encoding="utf-8"),
        css[-1].read_text(encoding="utf-8"),
    )


def _dark_scope() -> str:
    return SRC_CSS.read_text(encoding="utf-8").split(".dark {", 1)[1]


# --- 1. the stage rail wraps on phones ---------------------------------------


def test_stage_rail_wraps_on_phones() -> None:
    """The S2 phone fix: the six-tab strip must never hide behind a
    no-affordance horizontal scroller on a 390px viewport (measured:
    670px of tabs in a 228px window). Wrapped chips below sm, the
    original single-line scrolling pill from sm up."""
    bits = (UI_SRC / "components" / "bits.tsx").read_text(encoding="utf-8")
    tabs = bits.split("export function GlassTabs", 1)[1]
    assert "flex-wrap" in tabs, (
        "GlassTabs must wrap on phones (sm:flex-nowrap restores the pill)"
    )
    assert "sm:flex-nowrap" in tabs, (
        "desktop GlassTabs must stay a single-line scrolling pill"
    )


# --- 2. dark glass readability floors ----------------------------------------


def _dark_alpha(token: str) -> float:
    dark = _dark_scope()
    pat = rf"--color-{token}:\s*rgb\(\s*[\d.]+\s+[\d.]+\s+[\d.]+\s*/\s*([\d.]+)\s*\)"
    m = re.search(pat, dark)
    assert m, f"--color-{token} not found in the dark scope"
    return float(m.group(1))


def test_dark_ambient_washes_carry_a_visibility_floor() -> None:
    """Glass is blur over SOMETHING: with the S0 wash alphas (0.05/0.06)
    the dark theme rendered as flat cards — the user could not see the
    material at all. Floors pin the S2b lift so it cannot be tuned back
    into invisibility; keep them muted (D1) — this is a floor, not a cap."""
    assert _dark_alpha("ambient-a") >= 0.08, (
        "dark ambient-a alpha below the glass-readability floor"
    )
    assert _dark_alpha("ambient-b") >= 0.1, (
        "dark ambient-b alpha below the glass-readability floor"
    )


def test_dark_glass_tint_lifted_off_the_env() -> None:
    """glass-1 dark must composite measurably distinct from --color-env
    (#05070b) or the panel reads as a hole, not a layer (S2b phone review;
    CDP-computed Δ>=6/255 with the S2b values)."""
    dark = _dark_scope()
    m = re.search(r"--color-glass-1:\s*rgb\(\s*(\d+)\s+(\d+)\s+(\d+)", dark)
    assert m, "--color-glass-1 not found in the dark scope"
    r, g, b = (int(x) for x in m.groups())
    assert max(r, g, b) >= 15, (
        "dark glass-1 sits on the env value — panels stop reading as glass"
    )


# --- 3. bundle freshness + bans ----------------------------------------------


def test_committed_bundle_is_s2b_fresh() -> None:
    _js, css = _bundle()
    flat = css.replace(" ", "")
    # the lifted dark glass-1 tint (rgb(17 22 33 / 0.8) → #111621cc)
    assert "#111621cc" in flat, "dist/ looks stale — S2b dark glass tint missing"
    # the wrapping rail shipped
    assert "flex-wrap" in flat and "flex-wrap:nowrap" in flat, (
        "dist/ looks stale — the wrapping stage rail is missing from the css"
    )


def test_real_dist_still_passes_the_ban_guard():
    """ONE SOURCE since SP-4 triage: tests/webdist.py (was copy-pasted in
    32 lane files, three drifted bodies). The pin stays per-lane; the
    implementation does not."""
    from webdist import assert_dist_ban_clean

    assert_dist_ban_clean()


def test_dark_rim_stays_within_the_whitelist() -> None:
    """The S2b rim lift (0.22 → 0.26) must stay inside the ban-guard's
    inset-only white α<=0.30 whitelist — pinned at the source so the two
    rules cannot drift apart."""
    assert _dark_alpha("glass-rim") <= 0.3, "dark rim alpha above the whitelist cap"
