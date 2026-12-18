"""studio-followups SU-2 (2026-12-16) — multi-range manual selection.

Asks 3 + 4 from the user's post-SX review: "select multiple candidates
manually" and "dragging resets my previous selection". The fix
(frontend-only, ZERO backend change per D-SU2-6): the manual-clip drag
APPENDS to a range QUEUE instead of replacing a single draft.

- Pure queue arithmetic in the EXISTING ``lib/manualclip.ts`` (the ONE
  copy — D-SU2-1): ``RangeChip`` + append (dedupe by IDENTITY, identical
  ranges legal) / remove / okChips (creation order) / chipVerdict
  (reuses windowVerdict) / nudgeChip (reuses nudgeEdge). Node pins run
  the REAL TS through ``node --experimental-strip-types``.
- The draft is the pending chip (D-SU2-2): pointerup commits + clears
  the draft; a short click never touches the queue; a new drag never
  destroys prior selections (ask 4 fixed by construction).
- Create N clip(s) loops the EXISTING clip-from-window mirror
  SEQUENTIALLY with per-item verbatims (D-SU2-5); gate-failing chips
  are marked, excluded, honestly named (D-SU2-4).
- Re-aim (D-SU2-7): SU-1's exact-string Create-gate pin moves to the
  ok-set gate; D-SX3-5 (Create gated on transcribe done) still pinned.

Pins: node behaviour over the REAL TS (queue laws + immutability),
purity fences, source fences on StudioPage (queue wiring, sequential
loop on the ONE mirror, selected-chip nudge, remove/clear roles,
toggle-off honest zero), the SX-3 endpoint-support law, dist
freshness + the ban guard on the REAL dist.
"""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SRC = REPO / "src" / "clipper" / "web" / "ui" / "src"
DIST_DIR = SRC.parent / "dist"
LIB = SRC / "lib" / "manualclip.ts"
PAGE = SRC / "pages" / "StudioPage.tsx"
WEB_DIR = REPO / "src" / "clipper" / "web"


def _page() -> str:
    return PAGE.read_text(encoding="utf-8")


def _lib_src() -> str:
    return LIB.read_text(encoding="utf-8")


# -- node harness over the REAL TS module (the queue laws) ---------------------


@pytest.fixture(scope="module")
def queue_laws(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("su2")
    harness = tmp / "harness.ts"
    harness.write_text(
        f"import {{ appendChip, removeChip, okChips, chipVerdict, "
        f"nudgeChip }} from {str(LIB)!r};\n"
        "const w = (s: number, e: number) => ({ start: s, end: e });\n"
        "const q0: { id: number; start: number; end: number }[] = [];\n"
        "const q1 = appendChip(q0, w(36, 76), 1);\n"
        "const q2 = appendChip(q1, w(10, 40), 2);\n"
        "const out = {\n"
        "  // append: creation order + the input is NEVER mutated\n"
        "  q1: q1, q2: q2, q0untouched: q0.length === 0,\n"
        "  // dedupe by IDENTITY: same id again -> the queue is unchanged\n"
        "  dupNoop: appendChip(q2, w(90, 130), 2) === q2,\n"
        "  // identical/overlapping ranges are LEGAL (server owns semantics)\n"
        "  dupRanges: appendChip(q2, w(10, 40), 3),\n"
        "  // remove by id; unknown id -> unchanged\n"
        "  removed: removeChip(q2, 1),\n"
        "  unknownRemove: removeChip(q2, 99) === q2,\n"
        "  // CF-1 (D-CF-1-5): the fence is DEAD — the verdict law is the\n"
        "  // click-law backstop only (MIN_DRAG_S=0.5); 30/180 no longer\n"
        "  // matter, only a sub-click drag fails\n"
        "  verdicts: [\n"
        "    chipVerdict(w2c(0, 30)), chipVerdict(w2c(0, 0.4)),\n"
        "    chipVerdict(w2c(0, 180)), chipVerdict(w2c(0, 180.5)),\n"
        "  ],\n"
        "  // okChips: verdict-filtered, CREATION order preserved\n"
        "  okOfMixed: okChips([\n"
        "    { id: 5, start: 0, end: 0.2 },  // sub-click drag -> out\n"
        "    { id: 3, start: 0, end: 40 },   // ok\n"
        "    { id: 4, start: 0, end: 500 },  // ok (no cap, ever)\n"
        "    { id: 6, start: 0, end: 180 },  // ok\n"
        "  ]),\n"
        "  // nudgeChip: acts on the target id only, nudgeEdge law\n"
        "  nudged: nudgeChip(q1, 1, 'start', 5, 200),\n"
        "  nudgedEnd: nudgeChip(q1, 1, 'end', -10, 200),\n"
        "  nudgeUnknown: nudgeChip(q1, 99, 'start', 5, 200) === q1,\n"
        "  nudgeOtherUntouched: nudgeChip(q2, 2, 'start', 5, 200)[0],\n"
        "};\n"
        "function w2c(s: number, e: number) { return { id: 0, start: s, end: e }; }\n"
        "process.stdout.write(JSON.stringify(out));\n",
        encoding="utf-8",
    )
    r = subprocess.run(
        ["node", "--experimental-strip-types", str(harness)],
        capture_output=True, text=True, timeout=60,
    )
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_append_keeps_creation_order_and_never_mutates(queue_laws):  # noqa: ANN001
    assert queue_laws["q1"] == [{"id": 1, "start": 36, "end": 76}]
    assert queue_laws["q2"] == [
        {"id": 1, "start": 36, "end": 76},
        {"id": 2, "start": 10, "end": 40},
    ]
    assert queue_laws["q0untouched"] is True


def test_dedupe_is_by_identity_not_by_range(queue_laws):  # noqa: ANN001
    # same id -> the EXACT same array (no-op, D-SU2-1)
    assert queue_laws["dupNoop"] is True
    # same RANGE, new id -> appended (identical ranges are legal)
    assert queue_laws["dupRanges"][-1] == {"id": 3, "start": 10, "end": 40}
    assert len(queue_laws["dupRanges"]) == 3


def test_remove_by_id_and_unknown_id_is_a_noop(queue_laws):  # noqa: ANN001
    assert queue_laws["removed"] == [{"id": 2, "start": 10, "end": 40}]
    assert queue_laws["unknownRemove"] is True


def test_chip_verdict_reuses_the_gate_law(queue_laws):  # noqa: ANN001
    # CF-1 re-aim (D-CF-1-5): only a sub-click drag fails now.
    assert queue_laws["verdicts"] == ["ok", "too-short", "ok", "ok"]


def test_ok_chips_filters_and_preserves_creation_order(queue_laws):  # noqa: ANN001
    assert queue_laws["okOfMixed"] == [
        {"id": 3, "start": 0, "end": 40},
        {"id": 4, "start": 0, "end": 500},
        {"id": 6, "start": 0, "end": 180},
    ]


def test_nudge_chip_targets_one_id_with_the_edge_law(queue_laws):  # noqa: ANN001
    assert queue_laws["nudged"] == [{"id": 1, "start": 41, "end": 76}]
    assert queue_laws["nudgedEnd"] == [{"id": 1, "start": 36, "end": 66}]
    assert queue_laws["nudgeUnknown"] is True
    # the OTHER chips are untouched by a nudge
    assert queue_laws["nudgeOtherUntouched"] == {"id": 1, "start": 36, "end": 76}


# -- purity fences (the module stays the ONE pure copy) -------------------------


def test_manualclip_stays_pure_with_the_queue():
    src = _lib_src()
    assert "react" not in src
    assert not re.search(r"<[a-zA-Z]+[ />]", src), "manualclip.ts must stay JSX-free"
    for name in (
        "export interface RangeChip",
        "export function appendChip",
        "export function removeChip",
        "export function okChips",
        "export function chipVerdict",
        "export function nudgeChip",
    ):
        assert name in src, f"missing pure queue surface: {name}"


def test_page_imports_the_queue_from_the_one_copy():
    """D-SU2-1: StudioPage imports the queue functions — no local copy."""
    src = _page()
    assert "appendChip" in src and "removeChip" in src
    assert "okChips" in src and "nudgeChip" in src and "chipVerdict" in src
    # no re-implementation inside the page (ONE vocabulary copy)
    for name in ("appendChip", "removeChip", "okChips", "nudgeChip", "chipVerdict"):
        assert f"function {name}(" not in src, f"page re-implements {name}"


# -- source fences: the queue wiring (D-SU2-2/3/4/5) -----------------------------


def test_pointerup_commits_a_chip_and_a_click_never_touches_the_queue():
    """D-SU2-2: ask 4 fixed by construction — drags APPEND; the queue
    survives short clicks and new drags."""
    src = _page()
    assert "appendChip(q, draft, id)" in src or "appendChip(q, d, id)" in src \
        or "appendChip(" in src
    assert "setChips(" in src
    # a new drag writes only the draft (the commit is the ONLY append)
    assert src.count("appendChip(") <= 2  # import + the one call site
    # short click: the draft clears, the queue is untouched
    assert "MIN_DRAG_S" in src


def test_toggle_off_still_discards_everything_honest_zero():
    src = _page()
    assert "setChips([])" in src


def test_selected_chip_gets_the_nudge_handles():
    """D-SU2-3: handles render for the selected chip; nudge rides
    nudgeChip (the ONE nudge law)."""
    src = _page()
    assert "nudgeChip(" in src
    assert "selectedChip" in src
    assert 'role="slider"' in src
    assert "ArrowLeft" in src and "ArrowRight" in src


def test_chip_remove_and_clear_all_roles():
    src = _page()
    assert '"manual-queue"' in src or "manual-queue" in src
    assert "manual-chip-remove" in src
    assert "manual-clear-all" in src
    # the SX-3 roles survive (D-SU2-7)
    for role in ("manual-draft", "manual-track", "manual-clip-toggle", "manual-create"):
        assert role in src, f"SX-3 role lost: {role}"


def test_gate_failing_chips_are_marked_and_excluded():
    """D-SU2-4: warn tint + honest exclusion note; Create counts the
    ok set only."""
    src = _page()
    assert "text-warn" in src
    assert "excluded" in src
    assert "okChips(chips)" in src


def test_create_loops_the_existing_mirror_sequentially():
    """D-SU2-5: ONE mirror literal, a sequential loop, per-item
    verbatims, honest summary; success leaves / failure survives."""
    src = _page()
    # the mirror literal appears exactly ONCE (no second endpoint)
    assert src.count("clip-from-window") == 1
    assert "for (const chip of targets)" in src or "for (const chip of" in src
    assert "created" in src and "failed" in src
    assert "N created" not in src  # the summary is COMPUTED, not literal
    assert re.search(r"\$\{created\} created", src)
    # no fake per-chip undo
    assert "undo" not in src.lower()


def test_queue_arithmetic_no_new_endpoint_families():
    """D-SU2-6: every postJson literal stays a known family (the
    clip-from-window mirror is the ONLY manual-clip channel)."""
    src = _page()
    for m in re.finditer(r"postJson[<(][\s\S]{0,80}?[`\"'](/api[^`\"']*)", src):
        assert m.group(1).startswith(
            ("/api/ui/jobs/", "/api/ui/tasks", "/api/ui/sources/")
        ), m.group(1)


def test_transcribe_gate_note_survives_for_the_queue():
    """SU-1's honesty law is untouched: the note + fallback copy stay,
    the gate still blocks Create (D-SX3-5)."""
    src = _page()
    assert "needs the transcript first" in src
    assert "run Auto-clip (or RUN on the job page), then come back" in src
    assert 'data-role="transcript-run"' in src
    # the ok-set gate carries the transcribe law (D-SU2-7 re-aim)
    assert "okChips(chips).length > 0 && transcribeDone && !creating" in src


# -- dist freshness + ban guard --------------------------------------------------


def test_committed_dist_carries_the_su2_hooks():
    blobs = [
        p.read_text(encoding="utf-8", errors="ignore")
        for p in DIST_DIR.rglob("*.js")
    ]
    joined = "\n".join(blobs)
    for hook in ("manual-chip-remove", "manual-clear-all", "manual-queue"):
        assert hook in joined, f"dist is stale — rebuild (SU-2): {hook}"


def test_real_dist_still_passes_the_ban_guard():
    """ONE SOURCE since SP-4 triage: tests/webdist.py (was copy-pasted in
    32 lane files, three drifted bodies). The pin stays per-lane; the
    implementation does not."""
    from webdist import assert_dist_ban_clean

    assert_dist_ban_clean()
