"""SX-3 (sources-vault card, 2026-12-16): studio manual clipping.

Red-first pins for the SX-3 lane (verdicts D-SX3-1…6, card §0.3):
  - NODE behaviour tests run the REAL ``lib/manualclip.ts`` through
    ``node --experimental-strip-types`` (the G5/UX-1/UX-2/UX-3
    pattern). CF-1 re-aim (D-CF-1-5, 2026-12-18): the 30–180 s fence
    mirror is DEAD — the frozen-constants parity pin retired with it;
    the surviving laws are clamp/nudge geometry + the click-law
    backstop verdict.
  - Purity fence: manualclip.ts stays pure logic (no React, no JSX).
  - Source-level fences on StudioPage: the Manual-clip toggle
    (aria-pressed), the drag track, the draft readout + Create clip,
    the EXISTING clip-from-window mirror (ZERO backend change — the
    endpoint-fence check), the auto-clip run/rerun affordance, and the
    quiet 2.5 s poll that closes the SX-2 handoff dead-end.
  - dist freshness + the ban guard on the REAL dist (prod runs no Node).
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

SRC = Path(__file__).parent.parent / "src" / "clipper" / "web" / "ui" / "src"
DIST_DIR = SRC.parent / "dist"
LIB = SRC / "lib" / "manualclip.ts"
STUDIO_PAGE = SRC / "pages" / "StudioPage.tsx"
WEB_DIR = Path(__file__).parent.parent / "src" / "clipper" / "web"


# -- node harness over the REAL TS module -------------------------------------


@pytest.fixture(scope="module")
def node_mc(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("sx3")
    harness = tmp / "harness.ts"
    harness.write_text(
        f"import {{ MIN_DRAG_S, clampWindow, "
        f"pctToSec, secToPct, nudgeEdge, windowVerdict }} "
        f"from {str(LIB)!r};\n"
        "const out = {\n"
        "  minDrag: MIN_DRAG_S,\n"
        "  clamp: [\n"
        "    clampWindow(7, 2, 100),      // unsorted -> sorted\n"
        "    clampWindow(-10, 500, 100),  // beyond span -> clamped\n"
        "    clampWindow(30, 60, 0),      // zero span -> degenerate\n"
        "  ],\n"
        "  pct: [pctToSec(25, 200), secToPct(50, 200), pctToSec(10, 0)],\n"
        "  nudge: [\n"
        "    nudgeEdge({ start: 10, end: 50 }, 'start', 1, 200),   // +1\n"
        "    nudgeEdge({ start: 10, end: 50 }, 'start', -20, 200), // clamp 0\n"
        "    nudgeEdge({ start: 10, end: 50 }, 'start', 60, 200),  // stops AT end\n"
        "    nudgeEdge({ start: 10, end: 50 }, 'end', -5, 200),    // -5\n"
        "    nudgeEdge({ start: 10, end: 199 }, 'end', 5, 200),    // stops at span\n"
        "  ],\n"
        "  verdict: [\n"
        "    windowVerdict(0, 30),        // ok\n"
        "    windowVerdict(0, 0.4),       // too-short (sub-click drag)\n"
        "    windowVerdict(0, 180),       // ok\n"
        "    windowVerdict(0, 180.5),     // ok (no cap, ever — CF-1)\n"
        "    windowVerdict(10, 40),       // ok (offset window)\n"
        "    windowVerdict(50, 50.2),     // too-short (offset, sub-click)\n"
        "  ],\n"
        "};\n"
        "process.stdout.write(JSON.stringify(out));\n",
        encoding="utf-8",
    )
    r = subprocess.run(
        ["node", "--experimental-strip-types", str(harness)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


# -- behaviour: the frozen gate law (D-SX3-2/4) --------------------------------


def test_gate_constants_match_the_python_core(node_mc):  # noqa: ANN001
    """CF-1 re-aim (D-CF-1-5): the fence-constant parity pin is DEAD —
    nothing is mirrored anymore; only MIN_DRAG_S (a pure UI law) stays."""
    assert node_mc["minDrag"] == 0.5


def test_clamp_window_law(node_mc):  # noqa: ANN001
    c = node_mc["clamp"]
    assert c[0] == {"start": 2, "end": 7}          # unsorted -> sorted
    assert c[1] == {"start": 0, "end": 100}        # beyond span -> clamped
    assert c[2] == {"start": 0, "end": 0}          # zero span -> degenerate


def test_pct_sec_round_trip(node_mc):  # noqa: ANN001
    p = node_mc["pct"]
    assert p[0] == pytest.approx(50.0)   # 25% of 200 s
    assert p[1] == pytest.approx(25.0)   # 50 s of 200 s = 25%
    assert p[2] == pytest.approx(0.0)    # zero span -> honest zero


def test_nudge_edge_law(node_mc):  # noqa: ANN001
    n = node_mc["nudge"]
    assert n[0] == {"start": 11, "end": 50}   # arrow +1 s
    assert n[1] == {"start": 0, "end": 50}    # clamps at 0
    assert n[2] == {"start": 50, "end": 50}   # an edge never passes its partner
    assert n[3] == {"start": 10, "end": 45}
    assert n[4] == {"start": 10, "end": 200}  # clamps at the span


def test_window_verdict_law(node_mc):  # noqa: ANN001
    v = node_mc["verdict"]
    # CF-1 re-aim (D-CF-1-5): only a sub-click drag fails; no cap.
    assert v == [
        "ok", "too-short", "ok", "ok", "ok", "too-short",
    ]


# -- purity fence (D-SX3-2: pure, node-runnable) -------------------------------


def test_manualclip_is_pure():
    src = LIB.read_text(encoding="utf-8")
    assert "react" not in src
    # no JSX: no element open appears in the code
    assert not re.search(r"<[a-zA-Z]+[ />]", src), "manualclip.ts must stay JSX-free"


# -- source fences: StudioPage (D-SX3-1/3/4/5/6) -------------------------------


def test_manual_toggle_exists_with_honest_state():
    src = STUDIO_PAGE.read_text(encoding="utf-8")
    assert "data-role=\"manual-clip-toggle\"" in src
    # the toggle is a real state (aria-pressed) — D-SX3-1
    assert "aria-pressed={manual" in src
    assert "Scissors" in src  # lucide icon (the card's manual affordance)


def test_drag_track_and_draft_readout():
    src = STUDIO_PAGE.read_text(encoding="utf-8")
    # the drag track IS the timeline (data-role only while the toggle is
    # on — a conditional attribute, hence the bare-string pin)
    assert '"manual-track"' in src
    assert "onPointerDown" in src
    assert "data-role=\"manual-draft\"" in src
    # D-SX3-2: pointer capture + keyboard-nudgeable edge handles
    assert "setPointerCapture" in src
    assert 'role="slider"' in src
    assert "ArrowLeft" in src and "ArrowRight" in src


def test_commit_rides_the_existing_mirror_only():
    src = STUDIO_PAGE.read_text(encoding="utf-8")
    # D-SX3-3: the EXISTING V0 mirror — body {start, end}, nothing new
    assert "clip-from-window" in src
    assert "postJson" in src


def test_spa_introduces_no_unbacked_endpoints():
    """D-SX3-3's zero-backend fence: every /api/ui literal in the page
    must be backed by a server route (the static path segments)."""
    src = STUDIO_PAGE.read_text(encoding="utf-8")
    server = "\n".join(
        p.read_text(encoding="utf-8")
        for p in WEB_DIR.glob("*.py")
    )
    literals = re.findall(r"`(/api/ui/[^`]*)`", src)
    assert literals, "the page lost its endpoint literals — re-aim this pin"
    for lit in literals:
        # drop the ${...} interpolations (ids, the run/rerun ternary),
        # then every remaining static path segment must exist server-side
        static = re.sub(r"\$\{[^{}]*\}", "", lit)
        for seg in [s for s in static.split("/") if s]:
            assert seg in server, (
                f"endpoint segment {seg!r} (from {lit!r}) is not backed server-side"
            )


def test_auto_clip_affordance_and_quiet_poll():
    src = STUDIO_PAGE.read_text(encoding="utf-8")
    # D-SX3-6: auto-clip rides the EXISTING G3 run/rerun mirrors
    # (the page builds the tail with a `retry ? "rerun" : "run"` ternary)
    assert "data-role=\"auto-clip\"" in src
    assert '"rerun"' in src and '"run"' in src
    # quiet poll: 2.5 s cadence, wake-on-visible, studio envelope
    assert "2500" in src
    assert "hidden" in src


def test_readiness_gates_on_transcribe():
    src = STUDIO_PAGE.read_text(encoding="utf-8")
    # D-SX3-5: the V0 core needs sentences.json -> the transcribe stage
    assert '"transcribe"' in src


# -- dist freshness + ban guard --------------------------------------------------


def test_committed_dist_carries_the_sx3_hooks():
    blobs = [
        p.read_text(encoding="utf-8", errors="ignore")
        for p in DIST_DIR.rglob("*.js")
    ]
    joined = "\n".join(blobs)
    assert "manual-clip-toggle" in joined, "dist is stale — rebuild (SX-3)"
    assert "manual-draft" in joined, "dist is stale — rebuild (SX-3)"


def test_real_dist_still_passes_the_ban_guard():
    """ONE SOURCE since SP-4 triage: tests/webdist.py (was copy-pasted in
    32 lane files, three drifted bodies). The pin stays per-lane; the
    implementation does not."""
    from webdist import assert_dist_ban_clean

    assert_dist_ban_clean()
