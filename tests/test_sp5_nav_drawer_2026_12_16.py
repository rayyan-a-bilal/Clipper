"""SP-5 (2026-12-16) — shell drawer: ONE right-hand click drawer (D-SHAFT-1).

Binding verdicts: D-SP5-1…4 (card §0.5) + the SP-7 audit's shell verdict
D-SHAFT-1 (``docs/spec/design-audit-2026-12-16.md`` §4). The persistent
LEFT rail is retired; its content moves into a right-edge nav drawer
(w-72, click-only, BOTH breakpoints); a top-right trigger opens it; the
drawer and the ActivityDock are mutually exclusive (one right-hand
surface at a time). Motion is framer-motion (SP-8 foundation) with the
compositor-only law: transform/opacity, slides ≤250 ms (D-SP5-3).

Pins: rail retired (no Sidebar.tsx, no ``clipper.ui.sidebar`` key, no
``transition-[width]``), the drawer grammar, the trigger contract,
mutual-exclusion wiring in the App shell, the keyboard law (Esc closes,
focus trap + focus return), verbatim content carry-over (identity chip /
sections / admin gating / theme toggle), no-hover-open, dist freshness.
"""
from __future__ import annotations

from pathlib import Path

UI_SRC = Path("src/clipper/web/ui/src")
DIST_DIR = Path("src/clipper/web/ui/dist")


def _read(rel: str) -> str:
    return (UI_SRC / rel).read_text(encoding="utf-8")


def _nav() -> str:
    return _read("components/NavDrawer.tsx")


def _app() -> str:
    return _read("App.tsx")


# -- the left rail is RETIRED (D-SHAFT-1, honest removal) ----------------------


def test_left_rail_file_is_gone():
    assert not (UI_SRC / "components" / "Sidebar.tsx").exists(), (
        "D-SHAFT-1 retires the persistent left rail — Sidebar.tsx must be "
        "deleted, its content lives in components/NavDrawer.tsx"
    )
    assert "Sidebar" not in _app(), "App.tsx still renders the retired rail"


def test_collapse_machinery_is_gone():
    # a fixed-width drawer has nothing to collapse — the persistence key
    # and the width transition die with the rail (no dangling state).
    for rel in ("App.tsx", "components/NavDrawer.tsx"):
        src = _read(rel)
        assert "clipper.ui.sidebar" not in src, (
            f"{rel}: the retired collapse key must not survive"
        )
        assert "transition-[width]" not in src, (
            f"{rel}: animating width is the banned layout-thrash pattern"
        )


def test_no_width_animation_anywhere_in_the_shell():
    for rel in ("components/NavDrawer.tsx", "components/ActivityDock.tsx"):
        src = _read(rel)
        assert "transition-[width]" not in src
        assert "transition-all" not in src, (
            f"{rel}: transition-all can catch layout props (audit M6 law)"
        )


# -- the drawer grammar (D-SHAFT-1, verbatim) ----------------------------------


def test_drawer_grammar():
    src = _nav()
    assert "fixed right-0 top-0" in src, "drawer is fixed to the right edge"
    assert "w-72" in src and "max-w-[85vw]" in src, (
        "drawer width grammar: w-72 max-w-[85vw] (D-SHAFT-1)"
    )
    assert "border-l border-glass-edge" in src, "glass edge on the LEFT side"
    assert "bg-glass-2 glass-surface-strong" in src, (
        "LEVEL-3 floating surface material (dock parity, S1 law)"
    )
    assert 'aria-label="primary"' in src, "the aria-label=\"primary\" contract survives"
    assert 'data-role="sidebar-nav"' in src, "the nav data-role hook survives"
    assert 'aria-label="pages"' in src, "the inner nav aria-label survives"


def test_scrim_closes_on_click():
    src = _nav()
    assert "fixed inset-0" in src, "the scrim covers the viewport"
    # click-outside-to-close at ALL breakpoints (no md:-only scrim)
    assert "onClick={onClose}" in src, "scrim click closes the drawer"


def test_content_moved_verbatim():
    src = _nav()
    # identity chip on the EXISTING /api/ui/me fetch (D-D0-2 contract)
    assert "/api/ui/me" in src
    assert "me?.username" in src or "me.username" in src
    assert "ClipperQC" in src
    # the three sections + the six nav items (D-D0-1 grammar)
    for heading in ("Create", "Post", "System"):
        assert heading in src, f"missing section heading {heading!r}"
    for href in ('"#/"', '"#/sources"', '"#/projects"', '"#/assets"',
                 '"#/posts"', '"#/gpu"', '"#/users"'):
        assert href in src, f"missing nav href {href}"
    # R4 admin gating + theme toggle ride the content unchanged
    assert "me?.admin" in src, "admin gating must survive"
    assert "toggleTheme" in src or "useTheme" in src, "theme toggle must survive"
    # F1 deep-link query forms stay honored (re-aimed pin contract)
    assert 'route.startsWith("#/projects?")' in src


def test_nav_item_click_navigates_and_closes():
    src = _nav()
    assert "onClick={onClose}" in src
    # every nav anchor closes the drawer on click (navItem carries onClose)
    assert "onClose" in src.split("navItem")[1], (
        "navItem must close the drawer when a nav item is clicked"
    )


# -- the trigger cluster (D-SHAFT-1) -------------------------------------------


def test_trigger_contract():
    src = _nav()
    assert 'data-role="nav-trigger"' in src
    assert "PanelRight" in src, "the trigger uses the PanelRight icon"
    assert "aria-expanded={open}" in src, "trigger exposes open state"
    assert "aria-controls" in src, "trigger names the drawer it controls"
    # top-right, fixed, above the drawers
    assert "fixed right-4 top-4" in src, "trigger cluster sits top-right"
    assert "z-[60]" in src, "trigger stays reachable above drawer + dock"


def test_trigger_translates_for_an_open_dock():
    # D-SHAFT-1: while the dock is OPEN the trigger translates left by the
    # dock width — transform-only (compositor law), keeping it reachable.
    src = _nav()
    assert "-translate-x-80" in src, (
        "dock-open state must translate the trigger by the dock width "
        "(w-80 == -translate-x-80, one vocabulary)"
    )
    assert "transition-transform" in src, "the translate is transform-only"


def test_click_only_never_hover():
    # D-SP5-2 reading C: hover must not OPEN or expand anything — the
    # hover-open mechanisms are pointerenter-style handlers. (hover: COLOR
    # classes on buttons stay legal — micro-interaction law, SP-6 owns
    # them; the CDP check proves hover does not open the drawer.)
    for rel in ("components/NavDrawer.tsx", "components/ActivityDock.tsx"):
        src = _read(rel)
        for banned in ("onMouseEnter", "onPointerEnter", "onMouseOver"):
            assert banned not in src, (
                f"{rel}: {banned!r} — the drawer/trigger grammar is "
                "CLICK-ONLY (D-SP5-2 reading C)"
            )


# -- motion law (framer via the SP-8 foundation, compositor-only) --------------


def test_drawer_motion_uses_the_shared_tokens():
    src = _nav()
    assert 'from "framer-motion"' in src, "drawer motion rides framer-motion"
    assert "AnimatePresence" in src, "enter/exit via AnimatePresence"
    assert "drawerVariants" in src, (
        "the drawer consumes the SHARED lib/motion.ts variant (one "
        "vocabulary — compositor-only props are fence-pinned in SP-8)"
    )
    assert "../lib/motion" in src


# -- mutual exclusion (the D-SHAFT-1 collision rule) ---------------------------


def test_shell_wires_the_mutual_exclusion():
    app = _app()
    # the App shell owns BOTH drawer states — opening one closes the other
    assert "navOpen" in app and "dockOpen" in app
    assert "setDockOpen(false)" in app, "opening the nav closes the dock"
    assert "setNavOpen(false)" in app, "opening the dock closes the nav"
    # the dock is CONTROLLED by the shell now (no private open state)
    dock = _read("components/ActivityDock.tsx")
    assert "const [open, setOpen] = useState(false)" not in dock, (
        "ActivityDock open state is lifted to the shell for exclusion"
    )
    assert "onToggle" in dock and "onClose" in dock


def test_dock_slide_stays_transform_based():
    # RE-AIMED by SP-9 (2026-12-16, D-SP9-2, card sources-polish
    # §SP-9 — the SP-9 lane was the sanctioned consumer of this pin):
    # the dock's CSS transform slide became the framer `motion.aside`
    # slide on the SHARED `slideTransition` token — still transform-only
    # (compositor law), never layout props, still ≤250 ms (D-SP5-3).
    dock = _read("components/ActivityDock.tsx")
    assert "motion.aside" in dock, "the dock shell is a motion element"
    assert "slideTransition" in dock, (
        "the slide rides the shared ≤250 ms token (one vocabulary)"
    )
    assert "transition-transform duration-150 ease-out" not in dock, (
        "the CSS slide was REPLACED by the token slide in SP-9"
    )
    assert "translate-x-full" not in dock, (
        "the closed state is x:'100%' via framer now, not a class swap"
    )


# -- keyboard law (card SP-5 acceptance) ---------------------------------------


def test_keyboard_law_esc_trap_focus_return():
    src = _nav()
    assert '"Escape"' in src or "'Escape'" in src, "Esc closes the drawer"
    assert '"Tab"' in src or "'Tab'" in src, "Tab is trapped inside the drawer"
    # focus moves INTO the drawer on open and RETURNS to the trigger on close
    assert "drawerRef" in src and "triggerRef" in src
    assert "triggerRef.current" in src and ".focus()" in src
    assert "tabIndex={-1}" in src, "the drawer container can take focus"


# -- dist freshness -------------------------------------------------------------


def test_committed_dist_carries_the_drawer():
    blobs = [
        p.read_text(encoding="utf-8", errors="ignore")
        for p in DIST_DIR.rglob("*.js")
    ]
    joined = "\n".join(blobs)
    assert "nav-trigger" in joined, "dist is stale — the trigger hook is absent"
    assert "Asset Library" in joined, "dist is stale — the nav grammar is absent"
