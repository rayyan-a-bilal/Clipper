"""Loop-tooling vendoring pins (dashboard-evolution card, lane D5, 2026-12-12).

The unattended lane loop's EXECUTOR used to live only in ~/lane-loop/ (home
directory, unversioned). These pins keep the vendored copy honest:

1. the driver lives in the repo at scripts/loop/run-loop.sh and is executable;
2. the driver source keeps its safety guards (exact-line LOOP-DONE detection —
   a substring grep false-positived on "Not printing LOOP-DONE" and killed the
   2026-12-12 run after B4; a dirty-tree refusal; repo root derived from the
   script location; runtime state OUTSIDE the repo; no sudo anywhere);
3. the loop plan's queue/ledger grammar stays parseable (the living-doc rule
   is mechanical: lane checkboxes carry a bold letter+digit id, ledger lines
   start with an ISO date);
4. the README no longer claims the deleted Jinja/HTMX surface "remains as a
   fallback" (false since ui-retirement T1a/T1b);
5. the ops runbook documents the loop entry point.
"""

from __future__ import annotations

import re
import stat
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DRIVER = ROOT / "scripts" / "loop" / "run-loop.sh"
PLAN = ROOT / "docs" / "spec" / "loop-plan-2026-12-12.md"
README = ROOT / "README.md"
RUNBOOK = ROOT / "docs" / "OPS-RUNBOOK.md"


def test_driver_is_vendored_and_executable() -> None:
    assert DRIVER.is_file(), "loop driver must live in the repo (scripts/loop/)"
    mode = DRIVER.stat().st_mode
    assert mode & stat.S_IXUSR, "run-loop.sh must be executable"


def test_driver_keeps_its_safety_guards() -> None:
    src = DRIVER.read_text()
    # exact-line LOOP-DONE detection (the 2026-12-12 false-positive fix)
    assert 'grep -qx "LOOP-DONE"' in src
    # dirty-tree refusal before a session
    assert "git status --porcelain" in src
    # repo root derived from the script location, never hardcoded to a home dir
    assert "BASH_SOURCE" in src
    # runtime state stays OUTSIDE the repo (a repo-local state dir would dirty
    # the lanes' clean-tree baseline gate)
    assert "lane-loop" in src and "$HOME" in src
    # the loop never escalates: sudo never appears in command position
    # (prose like "never run sudo" in the prompt is fine)
    assert not re.search(r"(^|[;&|]\s*)sudo\b", src, flags=re.MULTILINE)
    # the driver REFUSES to launch a session when the queue has no unchecked
    # lanes (user expectation 2026-12-15: never invent work; new lanes go
    # into THE queue) and re-checks every iteration so mid-run additions land
    plan_line = [ln for ln in src.splitlines() if 'PLAN=' in ln and 'loop-plan' in ln]
    assert plan_line, "driver must name THE queue file"
    assert "grep -c '^- \\[ \\]'" in src, "driver must count unchecked lanes"
    assert src.index("unchecked=") < src.index('log="$LOGS/session-$i.log"'), (
        "the refusal check must run BEFORE a session launches"
    )


def test_loop_plan_grammar_stays_parseable() -> None:
    text = PLAN.read_text()
    lane_lines = re.findall(r"^- \[[ x]\] (.+)$", text, flags=re.MULTILINE)
    assert lane_lines, "loop plan must carry queue checkboxes"
    # lane ids: single letter+digit ("A1", "G5") or multi-letter+digit
    # ("UR-1", Phase UR queued 2026-12-15)
    lane_re = re.compile(r"^\*\*[A-Z]{1,2}-?\d+[a-z]? — ")
    for line in lane_lines:
        assert lane_re.match(line), f"unparseable queue lane: {line[:60]!r}"
    ledger = [
        ln
        for ln in text.splitlines()
        if ln.startswith("2026-") or ln.startswith("2027-")
    ]
    assert ledger, "loop plan must carry a progress ledger"
    for ln in ledger:
        assert re.match(r"^\d{4}-\d{2}-\d{2} — ", ln), f"bad ledger line: {ln[:60]!r}"


def test_readme_no_longer_claims_classic_ui_survives() -> None:
    text = README.read_text().lower()
    assert "remains as a fallback" not in text
    assert "legacy jinja" not in text or "deleted" in text


def test_runbook_documents_the_loop_entry_point() -> None:
    assert "scripts/loop/run-loop.sh" in RUNBOOK.read_text()
