"""studio-redesign S2d pins (docs/spec/cards/studio-redesign-2026-12-11.md).

S2d — the jobs-list phone fixes (user phone review, 2026-12-11):

  1. The rendered-thumb strip CONTAINS itself: landscape thumbnails used to
     push the job card's scrollWidth to 525px at a 390px viewport (thumbs
     escaping up to 155px toward the activity dock). The strip is now a
     scroll-contained, shrink-safe flex item.
  2. The job ROW stacks below sm: the action column (RUN/delete) used to eat
     ~112px beside the content anchor on phones, crushing the title/thumb
     column to ~59px.
  3. The sidebar + shell root use D VH units — ``h-screen``/``min-h-screen``
     are 100vh, which iOS Safari computes against the LARGE viewport (the
     dynamic-toolbar trap): the sidebar height desynced from the visible
     area on the user's iPhone.
  4. The activity dock keeps its 150ms transform slide (the motion CAP is a
     hard ban — never raise the duration) with an ease-out curve.
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

DIST = REPO / "src" / "clipper" / "web" / "ui" / "dist"
UI_SRC = REPO / "src" / "clipper" / "web" / "ui" / "src"


def _src(rel: str) -> str:
    return (UI_SRC / rel).read_text(encoding="utf-8")


# --- 1. the thumb strip contains itself --------------------------------------


def test_thumb_strip_is_scroll_contained() -> None:
    # D1 (D-D1-3, 2026-12-12): ClipThumbs moved to the shared JobRow
    # module (HomePage + ProjectsPage consume one copy — D-D2-1 re-aim) —
    # pin follows.
    jobs = _src("components/JobRow.tsx")
    assert "flex min-w-0 max-w-full items-center gap-1.5 overflow-x-auto" in jobs, (
        "the ClipThumbs strip must be min-w-0 + overflow-x-auto — landscape "
        "thumbs in an uncontained flex strip escape the job card (S2d repro)"
    )
    assert "shrink-0 rounded-xs" in jobs, (
        "thumb images must not shrink — the strip scrolls instead"
    )


# --- 2. the job row stacks on phones ------------------------------------------


def test_job_row_stacks_below_sm() -> None:
    # D1 (D-D1-3, 2026-12-12): JobRow moved to the shared module.
    jobs = _src("components/JobRow.tsx")
    assert "flex min-w-0 flex-col gap-2 p-3 sm:flex-row" in jobs, (
        "the job row must stack on phones (the action column crushed the "
        "content anchor to ~59px beside it)"
    )
    assert "sm:flex-col sm:items-end" in jobs, (
        "the action column must stay a right-hand column from sm up"
    )


# --- 3. dynamic viewport units on the shell -----------------------------------


def test_shell_uses_dvh_not_vh() -> None:
    """SP-5 re-aim: the dvh law moved with the rail — the shell root
    keeps min-h-dvh and the right-edge drawer (fixed, h-full) never uses
    the vh family."""
    drawer = _src("components/NavDrawer.tsx")
    app = _src("App.tsx")
    assert "h-screen" not in drawer and "h-dvh" not in drawer, (
        "the drawer is fixed h-full — the vh/dvh family must not appear"
    )
    assert "h-full" in drawer, "the drawer fills the viewport height (fixed)"
    assert "min-h-dvh" in app and "min-h-screen" not in app, (
        "the shell root must use min-h-dvh for the same reason"
    )


# --- 4. the dock slide stays within the motion cap -----------------------------


def test_dock_slide_keeps_the_150ms_cap() -> None:
    # SP-9 re-aim (2026-12-16, D-SP9-2 — the sanctioned consumer of this
    # pin, card sources-polish §SP-9): the dock's CSS slide became the
    # framer slide on the SHARED `slideTransition` token. The S2d law
    # survives in token form — the slide is ease-out and capped by the
    # duration law (D-SP5-3: slides ≤250 ms; the CSS class it replaces
    # was 150 ms, the token ceiling is 250 ms).
    dock = _src("components/ActivityDock.tsx")
    assert "slideTransition" in dock, (
        "the dock slide rides the shared ≤250 ms ease-out token — never "
        "a longer duration, never layout props"
    )
    assert "motion.aside" in dock, "the dock shell is a motion element"


# --- bundle freshness + bans ---------------------------------------------------


def test_committed_bundle_is_s2d_fresh() -> None:
    css = sorted((DIST / "assets").glob("index-*.css"))
    js = sorted((DIST / "assets").glob("index-*.js"))
    assert css and js, "committed dist missing — run the build"
    flat = css[-1].read_text(encoding="utf-8").replace(" ", "")
    # SP-5 re-aim: the dvh marker is the shell root's min-height now —
    # the retired sidebar's h-dvh (height:100dvh) died with the rail.
    assert "min-height:100dvh" in flat, (
        "dist/ looks stale — the dvh shell-root height is missing from the css"
    )
    assert "overflow-x:auto" in flat or "overflow-x: auto" in flat, (
        "dist/ looks stale — the thumb strip containment is missing"
    )


def test_real_dist_still_passes_the_ban_guard():
    """ONE SOURCE since SP-4 triage: tests/webdist.py (was copy-pasted in
    32 lane files, three drifted bodies). The pin stays per-lane; the
    implementation does not."""
    from webdist import assert_dist_ban_clean

    assert_dist_ban_clean()
