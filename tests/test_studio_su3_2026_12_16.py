"""studio-followups SU-3 (2026-12-16) — layout picker on auto-clip start.

Ask 2 from the user's post-SX review: pick the output layout/format
when starting an auto-clip. The fix (frontend-only, ZERO backend change
per D-SU3-5): ONE shared PURE options list over the FormatPreset
vocabulary (D-SU3-1, drift-fenced against ``sources._FORMAT_VALUES`` —
a future enum member makes the fence RED until the list grows) mounted
on BOTH auto-clip surfaces:

- ``SourceProjectActions``: the picker rides the EXISTING SX-2 mirror
  body through the ONE ``parse_job_knobs`` validation copy (D-SU3-2 —
  sentinel "Recipe default" omits the knob = today's byte-identical
  submit; an explicit pick overrides a recipe's format knob);
- the studio auto-clip start: the picker sets the job's format through
  the EXISTING Q4/V0 job-format mirror BEFORE the EXISTING G3
  ``/run|/rerun`` (D-SU3-3 — the G3 mirrors take no knobs and stay
  frozen; pick === current skips the write; a failed format step never
  fires the run);
- DRIFT FIX (D-SU3-4): ``NewJobForm``'s Format select renders from the
  shared list — the missing ``portrait45`` appears by construction.

Pins: node behaviour over the REAL TS (list laws), the Python
drift fence vs the enum-derived validation copy, source fences on all
three surfaces (shared-list imports, no hand-written option literals,
mirror ordering + skip law, G3 body frozen, endpoint families), dist
freshness + the ban guard on the REAL dist.
"""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SRC = REPO / "src" / "clipper" / "web" / "ui" / "src"
DIST_DIR = SRC.parent / "dist"
LIB = SRC / "lib" / "formats.ts"
PAGE = SRC / "pages" / "StudioPage.tsx"
FORM = SRC / "pages" / "NewJobForm.tsx"
ACTIONS = SRC / "components" / "SourceProjectActions.tsx"


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


# -- the drift fence: the list IS the enum vocabulary (D-SU3-1) ----------------


def test_format_options_cover_the_server_vocabulary():
    """D-SU3-1: set(lib values) ⊇ sources._FORMAT_VALUES (the ONE
    enum-derived validation copy). A future FormatPreset member makes
    this fence RED until the shared list grows — never by hand."""
    from clipper.sources import _FORMAT_VALUES

    src = _read(LIB)
    values = set(re.findall(r'value:\s*"([^"]+)"', src))
    missing = set(_FORMAT_VALUES) - values
    assert not missing, (
        f"FORMAT_OPTIONS is missing server formats {sorted(missing)} — "
        "the picker would silently drop them (drift fence, D-SU3-1)"
    )
    # and nothing outside the vocabulary is offered (no lying option)
    extra = values - set(_FORMAT_VALUES)
    assert not extra, f"FORMAT_OPTIONS offers unknown formats {sorted(extra)}"


def test_node_laws_over_the_real_ts(tmp_path):
    """Node harness over the REAL module: unique values, non-empty
    labels, honest formatLabel (unknown → the value; empty → empty)."""
    harness = tmp_path / "h.ts"
    lib_posix = LIB.as_posix().replace("'", "\"")
    harness.write_text(
        "import { FORMAT_OPTIONS, formatLabel } from "
        f"'{lib_posix}';\n"
        "const vals = FORMAT_OPTIONS.map((o) => o.value);\n"
        "const uniq = new Set(vals).size === vals.length;\n"
        "const labels = FORMAT_OPTIONS.every((o) => o.label.trim().length > 0);\n"
        "const portrait = FORMAT_OPTIONS.some((o) => o.value === 'portrait45');\n"
        "const unknown = formatLabel('weird9x') === 'weird9x';\n"
        "const empty = formatLabel('') === '' && formatLabel(null) === '';\n"
        "const known = formatLabel('landscape').length > 0;\n"
        "const all = { uniq, labels, portrait, unknown, empty, known };\n"
        + "console.log(JSON.stringify(all));\n",
        encoding="utf-8",
    )
    r = subprocess.run(
        ["node", "--experimental-strip-types", str(harness)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    import json

    out = json.loads(r.stdout.strip().splitlines()[-1])
    assert out == {
        "uniq": True,
        "labels": True,
        "portrait": True,
        "unknown": True,
        "empty": True,
        "known": True,
    }, out


# -- source fences: the three surfaces share the ONE list ----------------------


@pytest.mark.parametrize("path", [FORM, ACTIONS, PAGE])
def test_surfaces_import_the_shared_list(path: Path):
    src = _read(path)
    assert "FORMAT_OPTIONS" in src, f"{path.name} must render from lib/formats"
    assert re.search(r'from "\.\./lib/formats"', src) or re.search(
        r'from "\./formats"', src
    ), f"{path.name} must import from lib/formats"


@pytest.mark.parametrize("path", [FORM, ACTIONS, PAGE])
def test_no_hand_written_format_option_literals(path: Path):
    """D-SU3-4: options come from the shared list only — a surface that
    hand-writes `<option value="tiktok">` drifts the moment the enum
    grows (the NewJobForm defect this lane fixes)."""
    src = _read(path)
    for v in ("tiktok", "portrait45", "landscape", "square"):
        assert f'<option value="{v}"' not in src, (
            f"{path.name} hand-writes a format option — render from "
            "FORMAT_OPTIONS (D-SU3-4)"
        )


# -- SourceProjectActions: the knob rides the EXISTING mirror body (D-SU3-2) ---


def test_source_actions_picker_overrides_only_when_picked():
    src = _read(ACTIONS)
    assert 'data-role="format-pick"' in src
    # the sentinel: empty = "recipe default" → the body OMITS format
    assert 'value=""' in src
    # the override lands on the SAME knobs body the recipe uses
    assert re.search(r"if \(formatPick\)[\s\S]{0,40}body\.format = formatPick", src)
    # "Manual" (SP-1 rename of the old label) is untouched — mode=quick
    # verbatim, no format
    assert re.search(r'start\(sourceId, \{ mode: "quick" \}', src)


# -- StudioPage: format mirror BEFORE the run, G3 body frozen (D-SU3-3) --------


def test_studio_auto_clip_sets_format_before_running():
    src = _read(PAGE)
    assert 'data-role="format-pick"' in src
    # the Q4/V0 job-format mirror is the ONLY channel (form body, postApi)
    assert re.search(r"postApi[<(][\s\S]{0,120}?/format`", src), (
        "the studio picker must ride the existing job-format mirror"
    )
    # pick === current skips the write (zero-diff default)
    assert re.search(r"!==\s*\(?\s*job\.format", src) or re.search(
        r"!==\s*\(data\?\.job\.format", src
    ), "the picker must skip the mirror when the pick equals the job format"
    # the G3 run mirrors stay knob-free: the run body is {}
    assert re.search(r'\$\{retry \? "rerun" : "run"\}`,\s*\{\},', src), (
        "G3 run/rerun mirrors take NO knobs (backend frozen, D-SU3-3)"
    )
    # the format step must PRECEDE the run step inside autoClip
    m = re.search(r"const autoClip = async \(\) => \{([\s\S]*?)\n  \};", src)
    assert m, "autoClip not found"
    body = m.group(1)
    i_fmt = body.find("/format`")
    i_run = body.find('"rerun" : "run"')
    assert 0 <= i_fmt < i_run, "format mirror must run BEFORE /run|/rerun"
    # a failed format step never fires the run: one try/catch wraps both
    assert "catch" in body


def test_studio_endpoint_families_unchanged():
    """D-SU3-5: every client call literal stays a known family — the
    lane adds NO endpoint family (the format mirror is an existing one)."""
    src = _read(PAGE)
    pat = r"(?:postJson|postApi)[<(][\s\S]{0,80}?[`\"'](/api[^`\"']*)"
    for m in re.finditer(pat, src):
        assert m.group(1).startswith(
            ("/api/ui/jobs/", "/api/ui/tasks", "/api/ui/sources/")
        ), m.group(1)


# -- NewJobForm drift fix (D-SU3-4) --------------------------------------------


def test_new_job_form_format_select_renders_from_the_list():
    src = _read(FORM)
    assert "FORMAT_OPTIONS.map" in src
    # the pre-existing control contract survives
    assert 'id="nj-format"' in src


# -- dist freshness + ban guard --------------------------------------------------


def test_committed_dist_carries_the_su3_hooks():
    blobs = [
        p.read_text(encoding="utf-8", errors="ignore")
        for p in DIST_DIR.rglob("*.js")
    ]
    joined = "\n".join(blobs)
    assert "format-pick" in joined, "dist is stale — rebuild (SU-3)"


def test_real_dist_still_passes_the_ban_guard():
    """ONE SOURCE since SP-4 triage: tests/webdist.py (was copy-pasted in
    32 lane files, three drifted bodies). The pin stays per-lane; the
    implementation does not."""
    from webdist import assert_dist_ban_clean

    assert_dist_ban_clean()
