"""SP-10 (2026-12-16) — grid/list layout motion (exit + reflow).

Card sources-polish §SP-10, verdicts D-SP10-1…8; audit §2 M6/M7 + §3
row 2 (+ row 5 first-paint grids) + §6.

The conversion: the hand-rolled `leaving` class-pairs (JobRow M6,
ProjectCard M7) are REPLACED by framer exit + auto-reflow —
`gridItemVariants` (the old pair carried verbatim: 4px y-drop, .99
scale, fade, micro law) + `layout` on every item + `AnimatePresence
mode="popLayout"` around the Projects grid/list and the Sources grid.
The `useJobActions` 160 ms timer retires (presence drives the exit).
Delete mirrors, confirms, and toast copy are presentation-untouched.

Pins: node laws over the REAL motion.ts (compositor-only walk incl.
the exit variant + purity), source fences on the three surfaces + the
retired-timer law, delete-mirror survival, the SP-8 framer-import
allowlist extension (in-lane), dist freshness on the emitted
`grid-item` marker + real-dist ban guard.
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
JOB_ROW = UI_SRC / "components" / "JobRow.tsx"
PROJECTS = UI_SRC / "pages" / "ProjectsPage.tsx"
SOURCES = UI_SRC / "pages" / "SourcesPage.tsx"
SP8 = Path(__file__).resolve().parent.parent / (
    "tests/test_sp8_motion_foundation_2026_12_16.py"
)


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


# -- node harness over the REAL motion.ts (gridItemVariants laws) ------------


@pytest.fixture(scope="module")
def grid_variant_laws(tmp_path_factory):  # noqa: ANN001, ANN201
    tmp = tmp_path_factory.mktemp("sp10")
    harness = tmp / "harness.ts"
    harness.write_text(
        "import { gridItemVariants, listVariants, microTransition } from "
        f"{str(MOTION)!r};\n"
        "const ok = (v) => v && typeof v === 'object';\n"
        "const out = {\n"
        "  // the three presence states exist\n"
        "  states: ok(gridItemVariants.hidden) && ok(gridItemVariants.show)\n"
        "    && ok(gridItemVariants.exit),\n"
        "  // the retired hand-rolled pair carried VERBATIM (D-SP10-1):\n"
        "  //   translate-y-1 (4px) + scale-[.99] + opacity-0\n"
        "  exitVerbatim: gridItemVariants.exit.opacity === 0\n"
        "    && gridItemVariants.exit.y === 4\n"
        "    && gridItemVariants.exit.scale === 0.99,\n"
        "  // entrance mirrors listItemVariants (same hidden/show shape)\n"
        "  entrance: gridItemVariants.hidden.opacity === 0\n"
        "    && gridItemVariants.hidden.y === 4\n"
        "    && gridItemVariants.show.opacity === 1,\n"
        "  // micro law: every explicit duration is <= 0.15 s\n"
        "  microLaw: microTransition.duration <= 0.15\n"
        "    && gridItemVariants.show.transition.duration <= 0.15\n"
        "    && gridItemVariants.exit.transition.duration <= 0.15,\n"
        "  // the container stagger vocabulary is REUSED, not forked\n"
        "  containerReused: ok(listVariants.show.transition)\n"
        "    && listVariants.show.transition.staggerChildren > 0,\n"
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


def test_grid_item_variants_laws(grid_variant_laws):  # noqa: ANN001
    failed = [k for k, v in grid_variant_laws.items() if not v]
    assert not failed, f"gridItemVariants laws failed: {failed}"


def test_motion_ts_stays_pure_and_gains_grid_item_variants():
    src = _read(MOTION)
    assert "export const gridItemVariants" in src
    assert not re.search(r"^\s*import\s", src, re.MULTILINE), (
        "lib/motion.ts must not import anything (SP-8 purity law)"
    )
    # D-SP10-1: the exit variant touches ONLY compositor props — the
    # 120fps law (audit §2): opacity/y/scale family, never layout props.
    exit_block = re.search(
        r"exit:\s*\{([^}]*)\}", src[src.index("gridItemVariants"):]
    )
    assert exit_block, "gridItemVariants.exit not found"
    body = exit_block.group(1)
    for banned in ("width", "height", "left", "top", "right", "bottom",
                   "margin", "padding"):
        assert banned not in body, f"exit variant touches layout prop {banned}"


# -- M6: JobRow — hand-rolled pair GONE, framer item IN -----------------------


def test_job_row_item_is_a_framer_grid_item():
    src = _read(JOB_ROW)
    assert 'from "framer-motion"' in src
    assert "gridItemVariants" in src
    assert "<motion.li" in src
    # D-SP10-2: every item carries `layout` (auto-reflow) + the probe hook.
    assert re.search(r"<motion\.li[^>]*\blayout\b", src, re.S), (
        "JobRow's motion.li must carry the layout prop"
    )
    assert 'data-role="grid-item"' in src
    # D-SP10-7: forwardRef lands ON the motion element (popLayout measures it).
    assert "forwardRef" in src
    # M6: the over-broad transition-all + the hand-rolled leaving pair die.
    assert "transition-all" not in src
    assert "leaving" not in src
    assert "translate-y-1 scale-" not in src


def test_use_job_actions_timer_retires():
    src = _read(JOB_ROW)
    # D-SP10-3: the 160 ms setTimeout + leaving set are gone — presence
    # drives the exit; onDeleted fires immediately after the mirror.
    assert "setTimeout" not in src
    assert "setLeaving" not in src
    hook = src[src.index("export function useJobActions"):]
    hook = hook[: hook.index("\n/** The live queue line")]
    assert "onDeleted(job)" in hook
    # the mirrors + confirm + copy survive untouched (presentation-only).
    assert "/delete" in hook and "/${action}" in hook
    assert "Delete this job for good?" in src


# -- M7: ProjectsPage — popLayout reflow on BOTH views ------------------------


def test_projects_page_reflows_through_pop_layout():
    src = _read(PROJECTS)
    assert 'mode="popLayout"' in src, (
        "D-SP10-2: AnimatePresence must run popLayout so siblings glide "
        "while the exiting card fades"
    )
    # both the grid AND the list views are presence-wrapped
    assert src.count("<AnimatePresence") >= 2
    # D-SP10-4: container stagger vocabulary on the list containers.
    assert "listVariants" in src
    # the hand-rolled leaving pair + prop wiring are GONE (D-SP10-3)
    assert "leaving" not in src
    assert "translate-y-1 scale-" not in src
    # the grid containers are positioned so a popped item stays in its grid.
    assert re.search(
        r'class(?:Name)?="[^"]*(?:relative[^"]*grid|grid[^"]*relative)[^"]*"',
        src,
    ), "the Projects grid container needs `relative` for popLayout"
    # the SX-4 bulk-delete bar keeps its own SP-9 AnimatePresence.
    assert src.count("BulkDeleteBar") >= 1


def test_project_card_is_a_framer_grid_item():
    src = _read(PROJECTS)
    assert "forwardRef" in src
    assert re.search(r"<motion\.li[^>]*\blayout\b", src, re.S)
    assert 'data-role="grid-item project-card"' in src
    # the card's probe surface survives (SX-4 pins + CDP hooks) — the
    # role is a token list; probes use [data-role~="..."] semantics.
    assert "grid-item project-card" in src


# -- Sources grid — zero new state, presence-driven exit (D-SP10-6) -----------


def test_sources_grid_exits_through_presence():
    src = _read(SOURCES)
    assert 'from "framer-motion"' in src
    assert 'mode="popLayout"' in src
    assert "gridItemVariants" in src
    assert "forwardRef" in src
    assert re.search(r"<motion\.div[^>]*\blayout\b", src, re.S)
    assert 'data-role="grid-item"' in src
    # D-SP10-6: NO delete-flow state was added (refetch stays the truth).
    assert "setTimeout" not in src
    # the grid container tag is positioned for popLayout + staggered.
    grid = re.search(
        r'<motion\.div[^>]*data-role="sources-grid"[^>]*>', src, re.S
    )
    assert grid and "relative" in grid.group(0), (
        "the sources-grid container needs `relative` for popLayout"
    )
    # D-SP10-6: NO delete-flow state was added (refetch stays the truth).
    assert "listVariants" in src
    assert "setTimeout" not in src
    # the SX-4 delete mirror + verbatim refusal path are untouched.
    assert "/delete" in src and "window.confirm" in src


# -- the SP-8 framer-import allowlist extends IN-LANE (its own card note) -----


def test_sp8_allowlist_covers_the_sp10_consumers():
    src = _read(SP8)
    block = re.search(
        r"allowlist = \{(.*?)\}", src, re.S
    ).group(1)
    for entry in ("components/JobRow.tsx", "pages/SourcesPage.tsx"):
        assert entry in block, (
            f"SP-8 allowlist must list {entry} (in-lane extension law)"
        )


# -- zero-backend + mirror-survival fence --------------------------------------


def test_no_new_endpoint_families_and_mirrors_survive():
    # SP-10 is presentation-only: the ONLY fetch URLs in the three
    # touched surfaces are the pre-existing ones (D-SX4/R-a/T1mirror).
    for p in (JOB_ROW, PROJECTS, SOURCES):
        src = _read(p)
        for url in re.findall(r"[\"'`](/api/[^\"'`]+)", src):
            assert url.startswith(
                ("/api/ui/jobs", "/api/ui/sources")
            ), f"unexpected fetch family in {p.name}: {url}"


# -- dist freshness + ban guard (established pattern; prod runs no Node) -------


def test_committed_dist_carries_the_grid_motion():
    joined = "\n".join(
        p.read_text(encoding="utf-8", errors="ignore")
        for p in DIST_DIR.rglob("*.js")
    )
    assert "grid-item" in joined, "dist is stale — rebuild (SP-10)"


def test_real_dist_still_passes_the_ban_guard():
    """ONE SOURCE since SP-4 triage: tests/webdist.py (was copy-pasted in
    32 lane files, three drifted bodies). The pin stays per-lane; the
    implementation does not."""
    from webdist import assert_dist_ban_clean

    assert_dist_ban_clean()
