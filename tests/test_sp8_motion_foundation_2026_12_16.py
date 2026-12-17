"""SP-8 (2026-12-16) — motion foundation: framer-motion install + tokens.

The user-approved motion dependency (D-SP5-1, sources-polish card) lands
as FOUNDATION ONLY: the package is installed, the app-wide motion
language lives in a PURE ``lib/motion.ts`` (durations + shared
enter/exit variants, zero imports/JSX so the suite runs the REAL TS
through node), and ``MotionConfig reducedMotion="user"`` wraps the App
root so framer honors the OS reduced-motion preference (audit M16
extension — pairs with the index.css kill-switch, both honestly).

NO component consumes framer yet — SP-5 (drawer), SP-9 (showcase) and
SP-10 (grid reflow) are the consumers; the import-inventory fence below
is what keeps this lane's promise mechanical.

Pins: dependency in package.json, token laws over the REAL TS via node
(values + compositor-only prop whitelist + stagger arithmetic), motion.ts
purity (zero imports), App-root MotionConfig fence, the framer-import
inventory fence (App.tsx + lib only), dist freshness, ban guard.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
UI = REPO / "src" / "clipper" / "web" / "ui"
SRC = UI / "src"
DIST_DIR = UI / "dist"
PKG = UI / "package.json"
MOTION = SRC / "lib" / "motion.ts"
APP = SRC / "App.tsx"


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


# -- dependency law -----------------------------------------------------------


def test_framer_motion_is_an_installed_dependency():
    pkg = json.loads(_read(PKG))
    deps = pkg.get("dependencies", {})
    assert "framer-motion" in deps, (
        "framer-motion missing from package.json — SP-8 install (D-SP5-1 "
        "GO) must be a declared dependency"
    )
    # the lockfile must carry it too (reproducible installs)
    lock = UI / "package-lock.json"
    if lock.exists():
        assert "framer-motion" in _read(lock)


# -- token laws over the REAL TS (node --experimental-strip-types) ------------


@pytest.fixture(scope="module")
def motion_tokens(tmp_path_factory):  # noqa: ANN001, ANN201
    tmp = tmp_path_factory.mktemp("sp8")
    harness = tmp / "harness.ts"
    harness.write_text(
        f"import {{ DUR_SLIDE, DUR_MICRO, STAGGER, EASE_OUT, "
        f"slideTransition, microTransition, staggerDelay, drawerVariants, "
        f"slideUpVariants, fadeIn, fadeOut, listVariants, "
        f"listItemVariants, tabPillTransition }} from {str(MOTION)!r};\n"
        "const out = {\n"
        "  durSlide: DUR_SLIDE, durMicro: DUR_MICRO, stagger: STAGGER,\n"
        "  ease: EASE_OUT,\n"
        "  slide: slideTransition, micro: microTransition,\n"
        "  delays: [0, 1, 2, 5].map(staggerDelay),\n"
        "  drawer: drawerVariants, slideUp: slideUpVariants,\n"
        "  fadeIn: fadeIn, fadeOut: fadeOut,\n"
        "  list: listVariants, listItem: listItemVariants,\n"
        "  tabPill: tabPillTransition,\n"
        "};\n"
        "process.stdout.write(JSON.stringify(out));\n",
        encoding="utf-8",
    )
    r = subprocess.run(
        ["node", "--experimental-strip-types", str(harness)],
        capture_output=True, text=True, timeout=60,
    )
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_duration_laws(motion_tokens):  # noqa: ANN001
    # D-SP5-3: slides ≤250 ms; standing law: micro ≤150 ms
    assert motion_tokens["durSlide"] == 0.25
    assert motion_tokens["durMicro"] == 0.15
    assert motion_tokens["stagger"] == 0.03
    assert motion_tokens["slide"]["duration"] == 0.25
    assert motion_tokens["micro"]["duration"] == 0.15
    assert list(motion_tokens["ease"]) == [0, 0, 0.2, 1]


def test_stagger_arithmetic(motion_tokens):  # noqa: ANN001
    # same IEEE-754 doubles in both languages — computed, not guessed
    assert motion_tokens["delays"] == [i * 0.03 for i in (0, 1, 2, 5)]


_COMPOSITOR_OK = {"opacity", "x", "y", "scale", "rotate", "transition"}
_LAYOUT_BANNED = {"width", "height", "left", "right", "top", "bottom",
                  "marginTop", "marginBottom", "padding"}


def _walk_states(variant: dict) -> list[dict]:
    """Every state object inside a variants map (or the object itself)."""
    states = []
    for key, val in variant.items():
        if key == "transition" or not isinstance(val, dict):
            continue
        states.append(val)
        states.extend(_walk_states(val))
    return states


def test_variants_are_compositor_only(motion_tokens):  # noqa: ANN001
    # The 120fps law (audit §2): framer animates transform/opacity ONLY —
    # a layout property in any variant fails this pin.
    for name in ("drawer", "slideUp", "list", "listItem"):
        variant = motion_tokens[name]
        assert isinstance(variant, dict) and variant, f"{name} missing"
        for state in _walk_states(variant):
            props = set(state) - _COMPOSITOR_OK
            assert not props, (
                f"{name} touches banned layout props: {sorted(props)}"
            )
    for name in ("fadeIn", "fadeOut"):
        state = motion_tokens[name]
        props = set(state) - _COMPOSITOR_OK
        assert not props, f"{name} touches banned props: {sorted(props)}"


def test_shared_variants_shape(motion_tokens):  # noqa: ANN001
    drawer = motion_tokens["drawer"]
    assert drawer["hidden"]["x"] == "100%"  # right-edge grammar, D-SHAFT-1
    assert drawer["open"]["x"] == 0
    slide_up = motion_tokens["slideUp"]
    assert slide_up["hidden"]["y"] == "100%"
    assert slide_up["show"]["y"] == 0
    assert motion_tokens["list"]["show"]["transition"]["staggerChildren"] == 0.03


# -- purity + import-inventory fences ------------------------------------------


def test_motion_module_is_pure():
    src = _read(MOTION)
    # zero imports of ANY kind — the module must stay node-runnable with
    # no resolution (the SU-2 harness pattern depends on it)
    assert not re.search(r"^\s*import\s", src, re.M), (
        "lib/motion.ts must stay a PURE module (zero imports)"
    )
    assert "from \"" not in src.replace("from '", ""), (
        "lib/motion.ts must not import anything"
    )


def test_framer_imports_restricted_to_the_app_root():
    # SP-8 promise: NO component consumes framer beyond the lanes that
    # were planned consumers. SP-5 landed components/NavDrawer.tsx
    # (IN-LANE allowlist extension, card note §SP-8); SP-9/SP-10 add
    # theirs the same way when they land.
    allowlist = {
        "App.tsx",
        "components/NavDrawer.tsx",
        # SP-9 motion-showcase consumers (D-SP9-5 in-lane extension,
        # card sources-polish-2026-12-16 §SP-9)
        "components/bits.tsx",
        "components/Toaster.tsx",
        "components/BulkDeleteBar.tsx",
        "components/ActivityDock.tsx",
        "pages/ProjectsPage.tsx",
        "pages/AssetLibraryPage.tsx",
        # SP-10 grid-motion consumers (D-SP10-2 in-lane extension,
        # card sources-polish-2026-12-16 §SP-10)
        "components/JobRow.tsx",
        "pages/SourcesPage.tsx",
    }
    offenders = []
    for p in sorted(SRC.rglob("*.ts")) + sorted(SRC.rglob("*.tsx")):
        if p.name == "motion.ts":
            continue  # purity pin covers it (it must have NO imports)
        if re.search(r"from\s+[\"']framer-motion[\"']", _read(p)):
            rel = str(p.relative_to(SRC))
            if rel not in allowlist:
                offenders.append(rel)
    assert not offenders, (
        f"framer-motion imported outside the App root: {offenders} — "
        "SP-8 is foundation-only; consumers land in SP-5/SP-9/SP-10 "
        "(update this allowlist IN-LANE when they do)"
    )


def test_app_root_configures_reduced_motion():
    src = _read(APP)
    assert 'from "framer-motion"' in src
    assert "MotionConfig" in src
    assert 'reducedMotion="user"' in src, (
        "MotionConfig reducedMotion=\"user\" must wrap the App root "
        "(audit M16 extension — framer must honor the OS preference "
        "alongside the index.css kill-switch)"
    )
    # the provider must actually WRAP the shell (not sit unused)
    assert re.search(
        r"<MotionConfig[^>]*>\s*<Shell\s*/>", src, re.S
    ), "MotionConfig must wrap <Shell /> at the App root"


# -- dist freshness + ban guard --------------------------------------------------


def test_committed_dist_carries_the_motion_foundation():
    blobs = [
        p.read_text(encoding="utf-8", errors="ignore")
        for p in DIST_DIR.rglob("*.js")
    ]
    joined = "\n".join(blobs)
    # the framer runtime marker survives minification (the MotionConfig
    # prop name). NOTE: lib/motion.ts is TREE-SHAKEN out of this build BY
    # DESIGN — SP-8 ships zero consumers, so the token literals only
    # enter the bundle when SP-5/SP-9/SP-10 wire them up.
    assert "reducedMotion" in joined, (
        "dist is stale — rebuild (SP-8): MotionConfig not in the bundle"
    )


def test_real_dist_still_passes_the_ban_guard():
    """ONE SOURCE since SP-4 triage: tests/webdist.py (was copy-pasted in
    32 lane files, three drifted bodies). The pin stays per-lane; the
    implementation does not."""
    from webdist import assert_dist_ban_clean

    assert_dist_ban_clean()
