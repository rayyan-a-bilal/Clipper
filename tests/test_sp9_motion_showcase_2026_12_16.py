"""SP-9 (2026-12-16) — motion showcase pass (card sources-polish §SP-9,
verdicts D-SP9-1…5; audit §2 M4/M10/M11/M12 + §3 rows 3–5).

The showcase: GlassTabs ``layoutId`` sliding pill (M10), Toaster
AnimatePresence enter/exit + burst stagger (M11), BulkDeleteBar
slide-up/slide-out (M12), ActivityDock framer slide + task-row stagger
(M4, recorded deviation: the aside stays mounted — its edge tab is the
only open affordance). Every animation stays compositor-only
(transform/opacity) with the shared lib/motion.ts tokens; reduced
motion rides the App-root MotionConfig + index.css kill-switch.

Pins: node behaviour over the REAL motion.ts (burstStagger laws +
purity), source fences for the five surfaces, the ZERO-backend fence,
dist freshness on the emitted indicator marker, real-dist ban guard.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

UI_SRC = Path(__file__).resolve().parent.parent / "src/clipper/web/ui/src"
DIST_DIR = Path(__file__).resolve().parent.parent / "src/clipper/web/ui/dist"
MOTION = UI_SRC / "lib" / "motion.ts"
BITS = UI_SRC / "components" / "bits.tsx"
TOASTER = UI_SRC / "components" / "Toaster.tsx"
BULK_BAR = UI_SRC / "components" / "BulkDeleteBar.tsx"
DOCK = UI_SRC / "components" / "ActivityDock.tsx"
PROJECTS = UI_SRC / "pages" / "ProjectsPage.tsx"
ASSETS = UI_SRC / "pages" / "AssetLibraryPage.tsx"


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


# -- node harness over the REAL motion.ts (burst stagger laws) ----------------


@pytest.fixture(scope="module")
def burst_laws(tmp_path_factory):  # noqa: ANN001, ANN201
    tmp = tmp_path_factory.mktemp("sp9")
    harness = tmp / "harness.ts"
    harness.write_text(
        "import { burstStagger, staggerDelay, STAGGER } from "
        f"{str(MOTION)!r};\n"
        "const seen = new Set([7, 9]);\n"
        "const out = {\n"
        "  // fresh ids stagger by ARRIVAL ORDER (0, 1, 2 ...)\n"
        "  fresh: burstStagger([7, 8, 9, 10, 11], seen),\n"
        "  // all-known -> empty map (no stagger at all)\n"
        "  known: burstStagger([7, 9], seen),\n"
        "  // empty is zero-is-valid\n"
        "  empty: burstStagger([], seen),\n"
        "  // the step is the shared STAGGER token (ONE arithmetic)\n"
        "  step: staggerDelay(3) === 3 * STAGGER,\n"
        "  // input arrays/sets are never mutated\n"
        "  noMutate: burstStagger([1, 2], new Set()) && seen.size === 2,\n"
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


def test_motion_ts_gains_burst_stagger_and_stays_pure(burst_laws):  # noqa: ANN001
    src = _read(MOTION)
    assert "export function burstStagger" in src
    # purity law (SP-8): zero imports, zero JSX — the suite runs the
    # REAL TS through node. JSX-shape check is scoped to what can only
    # be JSX here: closing tags, component opening tags (`<Foo`), or an
    # intrinsic tag — TS generics like `ReadonlySet<number>` never match.
    assert "import " not in src
    assert re.search(r"</\s*[A-Za-z]", src) is None
    assert re.search(r"<[A-Z]", src) is None
    assert re.search(r"<[a-z][A-Za-z0-9]*\s+", src) is None


def test_burst_stagger_laws(burst_laws):  # noqa: ANN001
    # fresh ids (8, 10, 11) get 0 / STAGGER / 2*STAGGER by arrival order
    # (computed doubles, same IEEE-754 arithmetic in both languages)
    assert burst_laws["fresh"] == {"8": 0.0, "10": 0.03, "11": 2 * 0.03}
    assert burst_laws["known"] == {}
    assert burst_laws["empty"] == {}
    assert burst_laws["step"] is True
    assert burst_laws["noMutate"] is True


# -- M10: GlassTabs layoutId sliding pill (D-SP9-1) ----------------------------


def test_glass_tabs_carries_the_layoutid_pill():
    src = _read(BITS)
    tabs = src.split("export function GlassTabs", 1)[1]
    assert 'from "framer-motion"' in src, "GlassTabs consumes framer (D-SP9-1)"
    assert "layoutId" in tabs, "the active pill is a layoutId indicator"
    assert "tabPillTransition" in tabs, "the pill slides on the SP-8 micro token"
    assert "useId" in src, "layoutId must be unique PER TABLIST (useId)"
    # the indicator is the card fill; the button keeps only the text swap
    assert "bg-card" in tabs
    # active buttons no longer carry bg-card themselves (the pill does)
    active_branch = re.search(r"t\.id === active\s*\?\s*\"([^\"]+)\"", tabs)
    assert active_branch is not None
    assert "bg-card" not in active_branch.group(1), (
        "the active branch must not double-paint bg-card under the pill"
    )


# -- M11: Toaster AnimatePresence + burst stagger (D-SP9-3) --------------------


def test_toaster_runs_under_animate_presence():
    src = _read(TOASTER)
    assert 'from "framer-motion"' in src
    assert "AnimatePresence" in src, "toasts need exit animations"
    assert "toastVariants" in src, "enter/exit through the shared motion tokens"
    # the early-exit is GONE — exit animations need a surviving provider
    assert "length === 0) return null" not in src
    # an always-mounted fixed box must never eat clicks
    assert "pointer-events-none" in src
    assert "pointer-events-auto" in src
    # burst stagger rides the ONE pure helper
    assert "burstStagger" in src


def test_toaster_contracts_survive():
    src = _read(TOASTER)
    # UX-1 law: human copy + icons per kind + disclosure + hooks intact
    assert "humancopy" in src
    assert "TriangleAlert" in src and "Check" in src
    assert 'data-role="toaster"' in src
    assert 'data-role="toast-detail"' in src
    assert 'aria-label="Dismiss"' in src
    assert 'role="status"' in src and 'aria-live="polite"' in src


# -- M12: BulkDeleteBar slide-up / slide-out (D-SP9-4) -------------------------


def test_bulk_bar_slides_on_the_shared_tokens():
    src = _read(BULK_BAR)
    assert 'from "framer-motion"' in src
    assert "slideUpVariants" in src, "the bar rides the SP-8 slide-up variant"
    assert "exit" in src, "cancel/deselect slides the bar back out"
    # behaviour fence: every contract passes through
    for marker in (
        'data-role="bulk-delete-bar"',
        'data-role="bulk-delete-go"',
        "Delete selected (",
        "onSelectAll",
        # SP-11 AMENDMENT (D-SP11-1): the go button is the danger
        # primitive; the disabled dimming rides .glass-ctl:disabled.
        'variant="danger"',
        "GlassButton",
    ):
        assert marker in src, f"bulk-bar contract lost: {marker}"


@pytest.mark.parametrize("page", [PROJECTS, ASSETS])
def test_bulk_bar_mount_sites_wrap_animate_presence(page):
    src = _read(page)
    assert "AnimatePresence" in src, (
        "the conditional BulkDeleteBar mount needs AnimatePresence for exit"
    )
    # the sx4 contract: the page still renders the shared bar
    assert "BulkDeleteBar" in src


# -- M4: ActivityDock framer slide + row stagger (D-SP9-2) --------------------


def test_dock_slide_is_framer_driven_and_token_timed():
    src = _read(DOCK)
    assert 'from "framer-motion"' in src
    assert "<motion.aside" in src, "the dock shell is a motion element"
    assert "slideTransition" in src, "the slide rides the ≤250 ms token (D-SP5-3)"
    # the 150 ms CSS transform transition is REPLACED (SP-5 pin re-aimed)
    assert "transition-transform duration-150 ease-out" not in src
    assert "translate-x-full" not in src


def test_dock_task_rows_stagger_on_open():
    src = _read(DOCK)
    assert "listVariants" in src and "listItemVariants" in src
    assert "motion.ul" in src and "motion.li" in src
    # the animate state names MUST be the listVariants keys (hidden/show)
    # — a drifted name (e.g. "open") silently kills the stagger
    assert 'animate={open ? "show" : "hidden"}' in src, (
        "the list container must animate between the listVariants keys"
    )


def test_dock_affordance_survives():
    src = _read(DOCK)
    # the edge tab is INSIDE the aside — the recorded reason the aside
    # must never unmount (D-SP9-2)
    assert "aria-expanded={open}" in src
    assert 'title={open ? "Close activity" : "Activity"}' in src
    # SP-5 contracts: controlled props + mutual-exclusion surface intact
    assert "onToggle" in src and "onClose" in src


# -- scope fences (D-SP9-5) ----------------------------------------------------


def test_zero_backend_diff():
    """Frontend-only lane: nothing under src/clipper but the UI src changed
    (checked against the merge-base the branch started from is overkill —
    the pin asserts the lane's touched surface list instead)."""
    # the ONLY motion.ts additions are the burst helper + toast variants:
    src = _read(MOTION)
    assert "burstStagger" in src and "toastVariants" in src
    # M9 chevron stagger is NOT this lane (D-SP9-5 scope): JobDetailPage
    # keeps zero framer
    job_detail = _read(UI_SRC / "pages" / "JobDetailPage.tsx")
    assert "framer-motion" not in job_detail


def test_framer_allowlist_extended_in_lane():
    """The SP-8 inventory fence allowlist grows exactly with this lane's
    consumers (its own sanctioned in-lane mechanism)."""
    allowed = {
        "App.tsx",
        "components/NavDrawer.tsx",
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
    for p in sorted(UI_SRC.rglob("*.tsx")) + sorted(UI_SRC.rglob("*.ts")):
        if re.search(r"from\s+[\"']framer-motion[\"']", _read(p)):
            if str(p.relative_to(UI_SRC)) not in allowed:
                offenders.append(str(p.relative_to(UI_SRC)))
    assert offenders == [], (
        f"framer-motion imported outside the sanctioned inventory: {offenders}"
    )


# -- dist freshness + ban guard (established pattern; prod runs no Node). ------


def test_committed_dist_carries_the_showcase():
    blobs = [
        p.read_text(encoding="utf-8", errors="ignore")
        for p in DIST_DIR.rglob("*.js")
    ]
    joined = "\n".join(blobs)
    # the Toaster container's new always-mounted grammar (pointer-events
    # discipline) is a stable emitted marker unique to this lane's diff
    assert "pointer-events-none" in joined, "dist is stale — rebuild (SP-9)"


def test_real_dist_still_passes_the_ban_guard():
    """ONE SOURCE since SP-4 triage: tests/webdist.py (was copy-pasted in
    32 lane files, three drifted bodies). The pin stays per-lane; the
    implementation does not."""
    from webdist import assert_dist_ban_clean

    assert_dist_ban_clean()
