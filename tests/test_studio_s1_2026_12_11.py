"""studio-redesign card S1 pins (docs/spec/cards/studio-redesign-2026-12-11.md).

Shell reskin lane: the three-level Liquid Glass hierarchy applied to the
standing SPA shell (environment / sidebar / floating dock+toasts) with ZERO
behaviour change. CPU-only pins in the established dist-freshness pattern
(the repo ships dist/ and prod runs no Node):

  1. Source pins: the ``--color-env`` environment token exists in BOTH the
     @theme scope (light) and the ``.dark`` scope (dark is the standing
     default — the token must flip there or the light value bleeds).
  2. The committed bundle is S1-fresh: the shell markers survive minification
     (env layer ids + the glass shell classes actually wired into App/Sidebar/
     ActivityDock/Toaster), and the built CSS carries ``--color-env`` in both
     scopes.
  3. The real dist still passes the D1-amended ban guard (the washes ship as
     solid low-alpha layers blurred via ``filter: blur()`` — NOT gradients;
     the sheen whitelist stays exclusive).
  4. The shell reskin touched no behaviour surface: the R1 tasks envelope
     pins and the R4 users/gpu route pins keep passing untouched (they live
     in their own files; this file only pins what S1 introduced).
"""

from __future__ import annotations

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


# --- 1. source: the environment token flips in BOTH scopes ------------------


def test_source_defines_env_token_in_both_scopes() -> None:
    src = SRC_CSS.read_text(encoding="utf-8")
    theme = src.split(".dark {", 1)[0]
    dark = src.split(".dark {", 1)[1]
    assert "--color-env:" in theme, "--color-env missing from @theme (light)"
    assert "--color-env:" in dark, (
        "--color-env missing from the .dark scope — dark is the standing "
        "default and would bleed the light wash value"
    )


# --- 2. the committed bundle is S1-fresh ------------------------------------


def test_committed_bundle_is_s1_fresh() -> None:
    js, css = _bundle()
    flat_css = css.replace(" ", "")
    # Level-1 environment: the wash layers are wired into the shell (an
    # unwired component vanishes silently — the R3 tree-shake lesson).
    for marker in ("env-wash-a", "env-wash-b"):
        assert marker in js, f"dist/ looks stale — {marker!r} not in the bundle"
    # The shell surfaces carry the glass materials (S1 reskin markers).
    assert "glass-surface" in js, "shell glass classes missing from bundle"
    # The env token reached the built css in both scopes.
    assert "--color-env:" in flat_css, "--color-env missing from built css"
    assert ".dark{" in flat_css and "--color-env:" in flat_css.split(
        ".dark{", 1
    )[1], "--color-env missing from the .dark scope of the built css"


# --- 3. the reskin respects the amended bans --------------------------------


def test_real_dist_still_passes_the_ban_guard():
    # The S1 washes are solid low-alpha layers + filter: blur() — the
    # gradient whitelist stays sheen-exclusive; drop shadows stay banned.
    """ONE SOURCE since SP-4 triage: tests/webdist.py (was copy-pasted in
    32 lane files, three drifted bodies). The pin stays per-lane; the
    implementation does not."""
    from webdist import assert_dist_ban_clean

    assert_dist_ban_clean()


def test_env_washes_are_blurred_layers_not_gradients() -> None:
    """The D1 amendment rule for the Level-1 washes: solid colour layers
    blurred via filter — never gradient syntax. Pinned at the source so a
    future 'improvement' cannot sneak a radial-gradient into the shell."""
    app = (UI_SRC / "App.tsx").read_text(encoding="utf-8")
    for banned in (
        "bg-gradient",
        "linear-gradient",
        "radial-gradient",
        "conic-gradient",
    ):
        assert banned not in app, "the env layer must not use gradient syntax"
    assert "blur-[" in app, (
        "env washes must ship blurred (filter: blur) per liquid-glass §3/D1"
    )
    assert "bg-ambient-a" in app and "bg-ambient-b" in app, (
        "both ambient wash tokens must be consumed by the shell"
    )


# --- 4. behaviour surfaces untouched -----------------------------------------


def test_shell_theme_key_unchanged_collapse_retired() -> None:
    """SP-5 re-aim (D-SHAFT-1): the persisted collapse key DIED with the
    retired left rail (a fixed-width drawer has nothing to collapse —
    honest removal, pinned here so it cannot creep back); the theme key
    (ui-polish P1) must not drift."""
    drawer = (UI_SRC / "components" / "NavDrawer.tsx").read_text(
        encoding="utf-8"
    )
    assert '"clipper.ui.sidebar"' not in drawer, (
        "the retired collapse key must not resurrect in the drawer"
    )
    index_html = (REPO / "src" / "clipper" / "web" / "ui" / "index.html").read_text(
        encoding="utf-8"
    )
    assert '"clipper.theme"' in index_html, "pre-paint theme bootstrap drifted"
