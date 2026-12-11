"""studio-redesign card S0 pins (docs/spec/cards/studio-redesign-2026-12-11.md).

Liquid Glass foundation lane. CPU-only pins, same dist-freshness pattern as
the R4/R5/ui-polish lanes (the repo ships dist/ and prod runs no Node):

  1. Ban-guard AMENDMENT pinned in BOTH directions (D1, liquid-glass.md §6
     addendum): the single `.glass-sheen` white ≤8%-alpha gradient PASSES;
     every other gradient (rainbow utilities, low-alpha muted gradients
     outside the sanctioned rule, colored/hi-alpha sheens) still FAILS.
  2. The shadow ban is UNCHANGED except the D1 amendment-2 inset rim
     highlight (inset-only, white, alpha <=0.30): the sanctioned form
     PASSES; drop shadows, blurred glows, colored/dark rims, and hi-alpha
     rims still FAIL.
  3. The committed dist carries the glass token family, the sheen rule, the
     standard state classes, and backdrop-filter — and passes the amended
     guard on the REAL bundle.
  4. The dev gallery route `#/studio-preview` is WIRED (the string only
     survives the bundle if the route is registered — the R3 tree-shake
     lesson: an unwired page vanishes silently).
  5. Source-level pin for the full token family (including the ambient
     washes S1 consumes — unused @theme vars may be pruned from the build).
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import check_ui_bans  # noqa: E402

DIST = REPO / "src" / "clipper" / "web" / "ui" / "dist"
ASSETS = DIST / "assets"
SRC_CSS = REPO / "src" / "clipper" / "web" / "ui" / "src" / "index.css"

#: The sanctioned sheen, human-readable (guards must accept both this and
#: whatever the minifier folds it to in the real bundle).
SHEEN_CSS = (
    ".glass-sheen{background-image:linear-gradient(135deg,"
    "rgb(255 255 255 / 0.08),rgb(255 255 255 / 0) 42%)}"
)


def _bundle() -> tuple[str, str]:
    js = sorted(ASSETS.glob("index-*.js"))
    css = sorted(ASSETS.glob("index-*.css"))
    assert js and css, "committed dist missing — run the build (npm run build)"
    return (
        js[-1].read_text(encoding="utf-8"),
        css[-1].read_text(encoding="utf-8"),
    )


def _fake_dist(tmp_path: Path, css: str) -> Path:
    d = tmp_path / "dist"
    (d / "assets").mkdir(parents=True)
    (d / "assets" / "index-test.css").write_text(css, encoding="utf-8")
    return d


# --- 1. ban-guard amendment, both directions --------------------------------


def test_guard_allows_the_single_sheen_declaration(tmp_path) -> None:
    problems = check_ui_bans.check_dist(_fake_dist(tmp_path, SHEEN_CSS))
    assert problems == [], f"sanctioned sheen must pass: {problems}"


def test_guard_still_bans_gradients_outside_the_sheen_rule(tmp_path) -> None:
    """A rainbow utility AND a muted-but-unsanctioned gradient both fail —
    the whitelist is the RULE, not 'low alpha anywhere'."""
    css = (
        ".bg-gradient-to-r{background-image:linear-gradient(to right,"
        "rgb(236,72,153),rgb(59,130,246))}"
        ".muted{background-image:linear-gradient(to right,"
        "rgba(255,255,255,.05),rgba(255,255,255,0))}"
    )
    problems = check_ui_bans.check_dist(_fake_dist(tmp_path, css))
    assert len(problems) == 2, problems


def test_guard_still_bans_colored_or_hialpha_inside_the_sheen_rule(tmp_path) -> None:
    """The sanctioned class does not launder arbitrary gradients: stops must
    be white and ≤8% alpha."""
    css = (
        ".glass-sheen{background-image:linear-gradient(135deg,"
        "rgba(255,0,128,.5),rgba(255,255,255,0))}"
    )
    assert check_ui_bans.check_dist(_fake_dist(tmp_path, css)) != []


# --- 2. shadow ban: hairline + D1 amendment-2 inset rim only ----------------


def test_guard_shadow_ban_unchanged(tmp_path) -> None:
    css = (
        ".heavy{box-shadow:0 10px 30px rgba(0,0,0,.5)}"
        ".hairline{box-shadow:0 1px 2px 0 rgba(20,32,42,.08)}"
    )
    problems = check_ui_bans.check_dist(_fake_dist(tmp_path, css))
    assert len(problems) == 1 and "box-shadow" in problems[0], problems


def test_guard_allows_the_inset_rim_highlight(tmp_path) -> None:
    """D1 amendment 2: the token-reference form (what index.css ships) and
    the equivalent literal white <=30% inset both pass."""
    css = (
        ".glass-panel{box-shadow:inset 0 1px 0 var(--color-glass-rim)}"
        ".literal{box-shadow:inset 0 -1px 0 0 rgba(255,255,255,.22)}"
    )
    assert check_ui_bans.check_dist(_fake_dist(tmp_path, css)) == []


def test_guard_still_bans_glints_disguised_as_rims(tmp_path) -> None:
    """The inset whitelist does not launder glows: blurred insets, dark/colored
    rims, offset > 1px, and alpha > 0.30 all still fail."""
    css = (
        ".glow{box-shadow:inset 0 0 12px rgba(255,255,255,.4)}"
        ".dark-rim{box-shadow:inset 0 1px 0 0 rgba(0,0,0,.5)}"
        ".far{box-shadow:inset 0 4px 0 0 rgba(255,255,255,.2)}"
        ".hot{box-shadow:inset 0 1px 0 0 rgba(255,255,255,.65)}"
    )
    problems = check_ui_bans.check_dist(_fake_dist(tmp_path, css))
    assert len(problems) == 4, problems


# --- 3. the real bundle carries the glass foundation -------------------------


def test_real_dist_passes_the_amended_guard() -> None:
    assert check_ui_bans.check_dist(DIST) == []


def test_built_css_carries_glass_tokens_and_states() -> None:
    _, css = _bundle()
    flat = css.replace(" ", "")
    assert ".glass-sheen{background-image:linear-gradient(" in flat, (
        "sheen rule missing"
    )
    for token in (
        "--color-glass-1",
        "--color-glass-2",
        "--color-glass-edge",
        "--blur-glass",
        "--radius-r3",
        "--radius-pill",
        # D1 amendment 2 (concentric law + saturate + rim):
        "--pad-nest",
        "--glass-saturate",
        "--color-glass-rim",
    ):
        assert token in flat, f"{token} missing from built css"
    assert ".glass-ctl" in flat, "standard state classes missing"
    assert "backdrop-filter" in flat, "no backdrop-filter in built css"
    # D1 amendment 2: the codified backdrop carries saturate (never a bare
    # blur utility), and the concentric calc is present in the bundle.
    assert "saturate(" in flat, "glass backdrop missing the saturate leg"
    assert "--glass-outer-r" in flat and "--glass-pad" in flat, (
        "concentric-law vars missing from built css"
    )
    # (the minifier may drop the optional zero spread — accept both forms)
    assert "inset01px0var(--color-glass-rim)" in flat or "inset01pxvar(" in flat, (
        "rim highlight rule missing from built css"
    )


def test_dark_scope_retunes_the_glass_alphas() -> None:
    """Glass on near-black needs MORE opacity — the .dark scope must
    redefine the glass tokens (spec: liquid-glass.md §2)."""
    _, css = _bundle()
    flat = css.replace(" ", "")
    assert ".dark{" in flat, "no .dark scope"
    dark = flat.split(".dark{", 1)[1].split("}", 1)[0]
    assert "--color-glass-1" in dark, "dark scope does not retune glass-1"
    assert "--color-glass-edge" in dark, "dark scope does not retune glass-edge"


# --- 4. route wiring (tree-shake lesson) -------------------------------------


def test_studio_preview_route_is_wired() -> None:
    js, _ = _bundle()
    assert "studio-preview" in js, (
        "#/studio-preview not in the bundle — the gallery page tree-shook "
        "away (unwired route; the R3 lesson: CDP or nothing)"
    )
    assert "glass-ctl" in js and "rounded-pill" in js, "primitives not in bundle"


# --- 5. source-level token family (S1 consumes the ambient washes) ----------


def test_source_defines_the_full_token_family() -> None:
    src = SRC_CSS.read_text(encoding="utf-8")
    for token in (
        "--color-glass-1",
        "--color-glass-2",
        "--color-glass-edge",
        "--color-ambient-a",
        "--color-ambient-b",
        "--blur-glass",
        "--blur-glass-strong",
        "--radius-r1",
        "--radius-r2",
        "--radius-r3",
        "--radius-pill",
        # D1 amendment 2:
        "--pad-nest",
        "--glass-saturate",
        "--color-glass-rim",
        ".glass-panel",
        ".glass-nested",
        "-webkit-backdrop-filter",
    ):
        assert token in src, f"{token} missing from src/index.css"
    # the concentric law itself: nested radius = outer − pad, in calc()
    assert "calc(" in src and "--glass-outer-r" in src and "--glass-pad" in src


def test_reduced_motion_killswitch_still_present() -> None:
    """The new glass transitions must collapse under reduced motion — the
    universal kill-switch in index.css covers them (pin the rule)."""
    src = SRC_CSS.read_text(encoding="utf-8")
    assert "prefers-reduced-motion" in src
    assert "transition-duration: 0.01ms !important" in src
