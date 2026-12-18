"""studio-followups SU-1 (2026-12-16) — generate transcript in place.

Ask 1 from the user's post-SX review: a freshly imported source says
"run the transcript first" with no way to do it from the studio. The fix
(frontend-only, ZERO backend change per D-SU1-2):

- NEW pure ``lib/runview.ts`` — ``runView(state)`` is the ONE
  state→view vocabulary (D-SU1-1): queued → a run POST is offered,
  failed → rerun semantics, running → disabled "Running…", every other
  state → NO affordance (zero-is-valid). The auto-clip button and the
  new Generate-transcript button both derive from this ONE call.
- The gate note KEEPS its honest text (D-SU1-3); beside it a
  ``data-role="transcript-run"`` button fires the page-owned
  ``onAutoClip`` — the EXISTING G3 run/rerun mirrors. When the job state
  offers no run affordance the button HIDES and today's fallback copy
  survives — the note never lies about a fix that isn't available.
- Create stays gated on ``transcribe`` done (D-SX3-5 unchanged); the
  existing 2.5 s wake-on-visible poll carries convergence (D-SU1-4).

Pins: node behaviour over the REAL TS module (the whole state vocabulary
+ the drift fence vs the real run/rerun mirror verbs), a purity fence,
source pins on ``StudioPage.tsx`` (the ONE-derivation law, the honesty
law, the unchanged Create gate, the reused endpoint family), and the
dist-freshness + ban-guard checks the SX lanes pin.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
UI = REPO / "src" / "clipper" / "web" / "ui"
SRC = UI / "src"

RUNVIEW = SRC / "lib" / "runview.ts"
PAGE = SRC / "pages" / "StudioPage.tsx"
DIST_BUNDLE = UI / "dist" / "assets"


def _page() -> str:
    return PAGE.read_text(encoding="utf-8")


def _runview_src() -> str:
    return RUNVIEW.read_text(encoding="utf-8")


def _run_view(state: str) -> dict:
    """The REAL runview.ts through node — one view for one state."""
    assert shutil.which("node") is not None, "node is required for the runview pins"
    script = (
        f"import {{ runView }} from {json.dumps(str(RUNVIEW))};\n"
        "console.log(JSON.stringify(runView(process.argv[1])));\n"
    )
    proc = subprocess.run(
        ["node", "--experimental-strip-types", "-e", script, state],
        capture_output=True, text=True, timeout=30,
    )
    assert proc.returncode == 0, f"runview.ts failed to load:\n{proc.stderr}"
    return json.loads(proc.stdout.strip())


# --------------------------------------------------------------- runview.ts

def test_runview_is_pure_typescript():
    src = _runview_src()
    assert "from \"react\"" not in src
    assert "export function runView" in src


def test_runview_offers_a_run_on_queued():
    view = _run_view("queued")
    assert view == {"available": True, "retry": False, "running": False}


def test_runview_offers_a_rerun_on_failed():
    view = _run_view("failed")
    assert view == {"available": True, "retry": True, "running": False}


def test_runview_running_is_disabled_not_offered():
    view = _run_view("running")
    assert view == {"available": False, "retry": False, "running": True}


def test_runview_other_states_offer_nothing_zero_is_valid():
    for state in ("", "awaiting_qc", "done", "unknown", "QUEUED"):
        assert _run_view(state) == {
            "available": False, "retry": False, "running": False,
        }, state


# ------------------------------------------------------------------ StudioPage

def test_page_derives_one_run_view_and_both_buttons_from_it():
    """D-SU1-1: ONE call feeds BOTH the auto-clip and transcript views."""
    src = _page()
    assert src.count("runView(job.state)") == 1
    assert "const rv = runView(job.state)" in src
    # the old inline ternaries are gone — both views read `rv`
    assert 'job.state === "queued"' not in src
    for frag in (
        "const transcriptView: ActionButtonView",
        "rv.retry", "rv.running", "rv.available",
    ):
        assert frag in src


def test_transcript_button_rides_its_own_transcribe_handler():
    """D-SU1-2 ("no new endpoint") SUPERSEDED by CF-2 D-CF-2-5
    (2026-12-18): "Generate transcript" now fires the page-owned
    transcribeOnly → the NEW /transcribe mirror (stop_after=transcribe,
    D-CF-2-4) — clicking it must NOT run the full pipeline. Re-aimed in
    the CF-2 session, same session that superseded the verdict."""
    src = _page()
    assert 'data-role="transcript-run"' in src
    # SP-6: the button rides the GlassButton primitive — the terminator
    # accepts its closing tag (same intent: the transcript-run button
    # renders and owns an onClick).
    m = re.search(r"transcript-run[\s\S]{0,600}?</(GlassButton|button)>", src)
    assert m, "the transcript button must render"
    assert "onClick={onTranscribe}" in m.group(0)
    assert "onAutoClip" not in m.group(0)


def test_note_keeps_its_text_and_the_fallback_copy_survives():
    """D-SU1-3: honesty law — the honest note text is kept verbatim."""
    src = _page()
    assert "needs the transcript first" in src
    assert "run Auto-clip (or RUN on the job page), then come back" in src


def test_transcript_view_is_honest_while_running():
    src = _page()
    assert 'rv.running ? "Running…"' in src
    assert "transcript.disabled" in src or "transcriptView.disabled" in src


def test_create_gate_unchanged_d_sx3_5():
    """D-SX3-5 survives SU-1 — RE-AIMED by SU-2 (D-SU2-7, 2026-12-16):
    the gate expression moved from the single-draft form to the OK-SET
    form (chips replaced the lone draft as the Create source); the LAW
    is identical — Create stays gated on transcribe done."""
    src = _page()
    assert "okChips(chips).length > 0 && transcribeDone && !creating" in src
    assert 'data-role="manual-create"' in src


def test_auto_clip_behaviour_is_unchanged():
    """The SX-3 affordance contract survives the extraction."""
    src = _page()
    assert 'data-role="auto-clip"' in src
    assert '"rerun" : "run"' in src  # the mirror choice is untouched
    assert "Auto-clip — retry" in src


def test_no_new_backend_surface():
    """D-SU1-2: the page introduces NO new endpoint family — the run
    mirrors already existed; nothing server-side changed in this lane."""
    src = _page()
    # every postJson/getJson literal on the page is a known family
    for m in re.finditer(r"postJson[<(][\s\S]{0,60}?[`\"'](/api[^`\"']*)", src):
        assert m.group(1).startswith(
            ("/api/ui/jobs/", "/api/ui/tasks", "/api/ui/sources/")
        ), m.group(1)
    # and the SX-3 endpoint-support law still holds
    uimut = (
        REPO / "src" / "clipper" / "web" / "uimutate.py"
    ).read_text(encoding="utf-8")
    assert '"/api/ui/jobs/{job_id}/run"' in uimut
    assert '"/api/ui/jobs/{job_id}/rerun"' in uimut


def test_built_bundle_contains_the_transcript_run_button():
    bundle = next(DIST_BUNDLE.glob("index-*.js"), None)
    assert bundle is not None, "run the UI build (npm run build) first"
    assert "transcript-run" in bundle.read_text(encoding="utf-8")


def test_no_forbidden_utilities_in_built_css():
    from scripts import check_ui_bans

    assert check_ui_bans.check_dist(UI / "dist") == []
