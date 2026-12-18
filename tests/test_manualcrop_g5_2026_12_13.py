"""G5 pins (manual-crop card `docs/spec/cards/manual-crop-2026-12-13.md`
§G5) — the studio ReframeStage manual-crop UI lane.

CPU-only: the m9g fixture tree, FastAPI TestClient, and (when node is on
PATH) the REAL pure TS helpers run through node against the real Python
`layouts._track_window` — no GPU, no ffmpeg, no browser. Covers the G5
lane per the card §G5 verdicts:

  1. read (D-G5-1) — the editor envelope ALWAYS carries the resolved
     crop state (m9-9 shape {manual, windows, sources}); manual=False
     IS the AUTO state; schema_version stays 1 (additive).
  2. the read FLIPS with the G4 mirror — set → manual/clip, clear →
     ai (the badge truth is the RELOADED envelope, never the toast).
  3. studio fence — the studio envelope regions do NOT carry
     manual_crop (the editor envelope is the ONE read; verdict 1).
  4. TS/Python PARITY — `cropCellFractions` mirrors
     `layouts._track_window` (real node run); `clampCenter` keeps the
     center inside the merge's origin-clamp bounds.
  5. source pins — data-role hooks, additive optional TS types, mirror
     reuse (no new endpoints), two-phase apply, blocked >1-window note,
     S4b copy re-aim, committed dist carries the hooks + ban-guard.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests import test_m9g_mutations as m9g
from tests.test_m9g_mutations import C1, JOB

REPO = Path(__file__).resolve().parent.parent  # noqa: F841 — repo root anchor
UI = REPO / "src" / "clipper" / "web" / "ui"
SRC = UI / "src"
DIST_DIR = UI / "dist"
PANEL = SRC / "components" / "ManualCropPanel.tsx"
LIB = SRC / "lib" / "manualcrop.ts"
API_TS = SRC / "lib" / "api.ts"
REFRAME = SRC / "components" / "ReframeStage.tsx"
UIMUTATE = REPO / "src" / "clipper" / "web" / "uimutate.py"

sys.path.insert(0, str(REPO / "scripts"))


@pytest.fixture
def env(tmp_path: Path, monkeypatch):
    # m9g's env is a plain-return fixture; delegate rather than import
    # (an import would shadow the fixture name in test signatures —
    # the G4 pins' pattern).
    return m9g.env.__wrapped__(tmp_path, monkeypatch)


@pytest.fixture
def client(env):
    with TestClient(env["app"]) as c:
        yield c


def _w(start: float, end: float, cx: float = 0.5, cy: float = 0.5) -> dict:
    return {"start_s": start, "end_s": end, "center_x": cx, "center_y": cy}


def _envelope(client, clip_id: str = C1) -> dict:
    r = client.get(f"/api/ui/clips/{clip_id}/editor")
    assert r.status_code == 200
    return r.json()


# ---------------------------------------------------------------------------
# 1. read — the editor envelope ALWAYS carries the resolved state
# ---------------------------------------------------------------------------


def test_editor_envelope_always_carries_resolved_crop(env, client):  # noqa: ANN001
    body = _envelope(client)
    # D-G5-1: the m9-9 resolution shape, verbatim — manual=False IS
    # the AUTO state (resolution never fails, so never absent)
    assert body["clip"]["manual_crop"] == {
        "manual": False,
        "windows": [],
        "sources": {"crop_path": "ai"},
    }
    # additive field: schema_version stays 1 (m9/Q4 fence discipline)
    assert body["schema_version"] == 1


def test_studio_envelope_does_not_carry_manual_crop(env, client):  # noqa: ANN001
    # verdict 1: the EDITOR envelope is the ONE read; the studio
    # regions stay untouched (fence against premature spreading)
    r = client.get(f"/api/ui/jobs/{JOB}/studio")
    assert r.status_code == 200
    regions = r.json()["clips"]
    assert regions, "the m9g seed has clip regions"
    for region in regions:
        assert "manual_crop" not in region


# ---------------------------------------------------------------------------
# 2. the read flips with the G4 mirror (badge truth = reloaded state)
# ---------------------------------------------------------------------------


def test_read_flips_manual_after_set_then_clear(env, client):  # noqa: ANN001
    r = client.post(
        f"/api/ui/clips/{C1}/manual-crop",
        json={"windows": [_w(0.0, 12.5, cx=0.8, cy=0.4)]},
    )
    assert r.status_code == 200
    body = _envelope(client)
    assert body["clip"]["manual_crop"] == {
        "manual": True,
        "windows": [
            {"start_s": 0.0, "end_s": 12.5, "center_x": 0.8, "center_y": 0.4}
        ],
        "sources": {"crop_path": "clip"},
    }
    # the RESET path — clear rides the SAME mirror (verdict 4)
    r2 = client.post(f"/api/ui/clips/{C1}/manual-crop", json={"clear": True})
    assert r2.status_code == 200
    body2 = _envelope(client)
    assert body2["clip"]["manual_crop"]["manual"] is False
    assert body2["clip"]["manual_crop"]["windows"] == []
    assert body2["clip"]["manual_crop"]["sources"] == {"crop_path": "ai"}


# ---------------------------------------------------------------------------
# 4. TS/Python PARITY — the real helpers, run through node
# ---------------------------------------------------------------------------

_CASES = [
    # (source_w, source_h, aw, ah) — wide source, narrow source,
    # square, and both portrait cases across the format vocabulary
    (1920, 1080, 9, 16),
    (1920, 1080, 16, 9),
    (1920, 1080, 4, 5),
    (1080, 1920, 9, 16),
    (1080, 1920, 16, 9),
    (640, 640, 9, 16),
    (640, 640, 1, 1),
    (1280, 720, 4, 5),
]


@pytest.fixture(scope="module")
def node_helpers(tmp_path_factory):
    """Run the REAL TS helpers through node (strip-types) — parity is
    a REAL behaviour test, not a string pin. Skips only when node is
    absent (this host has v22; CI-less local loop always runs it)."""
    if shutil.which("node") is None:
        pytest.skip("node not on PATH")
    tmp = tmp_path_factory.mktemp("g5node")
    harness = tmp / "harness.mjs"
    harness.write_text(
        f"import {{ cropCellFractions, clampCenter }} from {str(LIB)!r};\n"
        "const cases = JSON.parse(process.argv[2] ?? '[]');\n"
        "const out = { cells: [], clamps: [] };\n"
        "for (const [sw, sh, aw, ah] of cases) {\n"
        "  out.cells.push(cropCellFractions(sw, sh, aw, ah));\n"
        "}\n"
        "for (const [w, h] of [[0.3, 0.6], [1.0, 0.2], [1.0, 1.0]]) {\n"
        "  for (const v of [-0.4, 0.0, 0.2, 0.5, 0.9, 1.4]) {\n"
        "    out.clamps.push({ w, h, ...clampCenter(v, v, w, h) });\n"
        "  }\n"
        "}\n"
        "process.stdout.write(JSON.stringify(out));\n",
        encoding="utf-8",
    )
    r = subprocess.run(
        ["node", "--experimental-strip-types", str(harness),
         json.dumps(_CASES)],
        capture_output=True, text=True, timeout=60,
    )
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_crop_cell_matches_the_python_track_window(node_helpers):  # noqa: ANN001
    from clipper.layouts import _track_window

    for (sw, sh, aw, ah), cell in zip(_CASES, node_helpers["cells"],
                                      strict=True):
        pw, ph = _track_window(sw, sh, aw, ah)
        assert cell["w"] == pytest.approx(pw / sw), (sw, sh, aw, ah)
        assert cell["h"] == pytest.approx(ph / sh), (sw, sh, aw, ah)


def test_clamp_center_mirrors_the_origin_clamp(node_helpers):  # noqa: ANN001
    # the merge keeps origin = c*s − w/2 inside [0, s−w] ⇒ the center
    # lives in [w/2, 1−w/2]; a degenerate axis (frac ≥ 1) pins 0.5
    for c in node_helpers["clamps"]:
        assert 0.0 <= c["cx"] <= 1.0
        assert 0.0 <= c["cy"] <= 1.0
        if c["w"] >= 1.0:
            assert c["cx"] == pytest.approx(0.5)  # degenerate → pinned
        else:
            assert c["cx"] >= c["w"] / 2 - 1e-9
            assert c["cx"] <= 1 - c["w"] / 2 + 1e-9
        if c["h"] >= 1.0:
            assert c["cy"] == pytest.approx(0.5)
        else:
            assert c["cy"] >= c["h"] / 2 - 1e-9
            assert c["cy"] <= 1 - c["h"] / 2 + 1e-9
    # targeted endpoints (w=0.3, h=0.6): -0.4 squeezes to 0.15/0.3,
    # 1.4 to 0.85/0.7, 0.5 is the identity
    by = {(c["w"], c["h"], c["cx"]): c for c in node_helpers["clamps"]}
    # identity inside the bounds
    ident = by.get((0.3, 0.6, 0.5))
    assert ident is not None and ident["cy"] == pytest.approx(0.5)
    # squeeze endpoints for the 0.3×0.6 cell (v=-0.4 first row entry)
    squeezed = [c for c in node_helpers["clamps"]
                if c["w"] == 0.3 and c["cx"] == pytest.approx(0.15)]
    assert squeezed and squeezed[0]["cy"] == pytest.approx(0.3)
    squeezed_hi = [c for c in node_helpers["clamps"]
                   if c["w"] == 0.3 and c["cx"] == pytest.approx(0.85)]
    assert squeezed_hi and squeezed_hi[0]["cy"] == pytest.approx(0.7)


# ---------------------------------------------------------------------------
# 5. source pins — the panel contract, wiring, and honesty copy
# ---------------------------------------------------------------------------


def test_panel_exists_with_the_cdp_hooks():
    src = PANEL.read_text(encoding="utf-8")
    for role in (
        "manual-crop-panel",
        "manual-crop-badge",
        "manual-crop-open",
        "manual-crop-window",
        "manual-crop-seg",
        "manual-crop-start",
        "manual-crop-end",
        "manual-crop-apply",
        "manual-crop-reset",
    ):
        assert f'data-role="{role}"' in src, role


def test_panel_handles_are_keyboard_accessible():
    """The card's a11y bar: EVERY drag action has a key path — the
    window is a focusable group with arrow-key handling, the edge
    handles are real sliders (role/aria-value) with their own keys."""
    src = PANEL.read_text(encoding="utf-8")
    assert 'tabIndex={0}' in src
    assert 'onKeyDown={onWindowKeyDown}' in src
    assert 'role="slider"' in src
    assert src.count('role="slider"') == 2  # start + end handles
    assert "aria-valuenow=" in src
    assert "onKeyDown={onSegKeyDown(" in src


def test_panel_commits_through_the_g4_mirror_only():
    """No new endpoints: the panel POSTs the EXISTING G4 mirror with
    the structured JSON body (replace-never-merge + clear is THE
    reset path) — verdict 4."""
    src = PANEL.read_text(encoding="utf-8")
    assert "/manual-crop" in src
    assert "windows: [" in src
    assert "{ clear: true }" in src
    # JSON honesty: floor rounding so a client value never crosses the
    # server's duration bound (r2/r4 come from the pure lib)
    assert "r2(draft.start)" in src
    assert "r4(draft.cx)" in src
    # the pure helpers live in the JSX-free lib (node-runnable)
    assert 'from "../lib/manualcrop"' in src


def test_api_types_are_additive_optional():
    """A stale server degrades honestly: `manual_crop` is OPTIONAL on
    the editor clip type (the S7/F5 additive precedent) and the window
    shape mirrors the server model."""
    api = API_TS.read_text(encoding="utf-8")
    assert "export interface UiManualCropWindow" in api
    assert "export interface UiManualCrop" in api
    clip = api.split("export interface UiEditorEnvelope")[1].split("\n}")[0]
    assert "manual_crop?: UiManualCrop | null;" in clip
    # no new URL family: the mirror path is built in the panel, never
    # smuggled into api.ts
    assert "/manual-crop" not in api


def test_uimutate_serves_the_resolved_state():
    src = UIMUTATE.read_text(encoding="utf-8")
    assert "overrides.resolve_manual_crop(" in src
    assert '"manual_crop": overrides.resolve_manual_crop(' in src


def test_reframe_stage_wires_the_panel_and_aims_the_copy():
    src = REFRAME.read_text(encoding="utf-8")
    assert 'import { ManualCropPanel } from "./ManualCropPanel";' in src
    assert "<ManualCropPanel" in src
    # verdict 5: the S4b "manual framing" copy is RE-AIMED — the drag
    # window is the manual path now, the knobs stay the coarse path.
    # CF-4 (2026-12-18): the window rides the WORKSPACE player now.
    assert "Manual crop (the drag window on the player)" in src
    assert "Manual framing (forced layout, face-follow) lives in" not in src


def test_panel_blocks_more_than_one_saved_window():
    """Verdict 4 honesty: >1 saved windows (API-only state) blocks the
    editor with a note — committing one window would silently delete
    the others."""
    src = PANEL.read_text(encoding="utf-8")
    assert "savedWindows.length > 1" in src
    assert "would replace all of them" in src


def test_panel_is_two_phase():
    """The standing render-cost rule: drafts are LOCAL until the
    explicit APPLY — no per-drag commits, no silent queue."""
    src = PANEL.read_text(encoding="utf-8")
    assert "unsaved draft" in src
    # APPLY is disabled unless dirty (and while a stage action runs)
    assert "const disabled = busy || stageBusy || blocked" in src


def test_committed_dist_carries_the_g5_hooks():
    bundle = "\n".join(
        p.read_text(encoding="utf-8", errors="ignore")
        for p in DIST_DIR.rglob("*.js")
    )
    assert "manual-crop-window" in bundle
    assert "manual-crop-apply" in bundle


def test_real_dist_still_passes_the_ban_guard():
    """ONE SOURCE since SP-4 triage: tests/webdist.py (was copy-pasted in
    32 lane files, three drifted bodies). The pin stays per-lane; the
    implementation does not."""
    from webdist import assert_dist_ban_clean

    assert_dist_ban_clean()
