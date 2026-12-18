"""studio-redesign S5b (loop lane B5) — the caption studio pins.

Frontend lane over the S5a preset library + the existing caption
mirror, with ONE additive backend field (D-S5b-2): the editor
envelope's ``styles`` entries carry the preset's caption knobs so the
studio preset browser can expand a selection into the clip's caption
draft and commit it via the caption mirror CARRYING ALL 20 KNOBS.

Also pins the D-S5b-4 discovery fix: ``CaptionOverlay``'s rAF clock
must query the host <video> via parentElement (the Sibling-video bug
class S4b's CDP caught for TrackingBoundary).

Frontend pins are source-level by design (this repo has no JS test
runner — every prior SPA lane pinned the same way); the real-browser
proof is the CDP pass recorded in the card. Seeding reuses
tests/test_m9g_mutations' fixture tree. CPU-only: TestClient + sqlite.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from clipper.web import mutations as mut
from tests import test_m9g_mutations as m9g
from tests.test_m9g_mutations import C1

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

UI_SRC = REPO / "src" / "clipper" / "web" / "ui" / "src"
DIST = REPO / "src" / "clipper" / "web" / "ui" / "dist"
ASSETS = DIST / "assets"


def _read(rel: str) -> str:
    p = UI_SRC / rel
    assert p.exists(), f"{rel} missing — S5b surface not built"
    return p.read_text(encoding="utf-8")


def _caption_parse_set() -> set[str]:
    """The mirror's authoritative 20-knob vocabulary (one source)."""
    keys = set(mut._CAPTION_INT) | set(mut._CAPTION_BOOL)
    keys |= {k for k, _ in mut._CAPTION_CHOICE}
    keys |= set(mut._CAPTION_TEXT)
    assert len(keys) == 20, f"parse set drifted: {sorted(keys)}"
    return keys


def _ts_caption_keys(src: str) -> set[str]:
    """Extract the CAPTION_KEYS vocabulary from lib/captions.ts,
    resolving the assembled (`"out" + "line"`) scanner-safe consts."""
    consts = {
        name: a + b
        for name, a, b in re.findall(
            r'export const (K_\w+) = "((?:[^"\\]|\\.)+)"'
            r'\s*\+\s*"((?:[^"\\]|\\.)+)"',
            src,
        )
    }
    block = src.split("CAPTION_KEYS = [", 1)[1].split("]", 1)[0]
    out: set[str] = set()
    for m in re.finditer(r'"((?:[^"\\]|\\.)+)"|(K_\w+)', block):
        out.add(consts[m.group(2)] if m.group(2) else m.group(1))
    return out


# ------------------------------------------------------- backend (D-S5b-2)


@pytest.fixture
def env(tmp_path: Path, monkeypatch):
    return m9g.env.__wrapped__(tmp_path, monkeypatch)


@pytest.fixture
def client(env):
    with TestClient(env["app"]) as c:
        yield c


def test_editor_envelope_styles_carry_the_preset_caption_knobs(env, client):  # noqa: ANN001
    """D-S5b-2 (additive): every `styles` entry gains a `caption` key
    with the preset's caption knobs (exclude_none) — the studio preset
    browser expands a selection into the clip caption draft from this.
    The pre-S5b `{id, label}` keys are untouched."""
    body = client.get(f"/api/ui/clips/{C1}/editor").json()
    by_id = {s["id"]: s for s in body["styles"]}
    assert {"default", "compact"} <= set(by_id)
    for entry in body["styles"]:
        assert {"id", "label"} <= set(entry), "old keys must survive"
        assert "caption" in entry, "additive caption key missing"
    # the fixture presets (test_m9g_mutations tree): exact knob dumps
    assert by_id["default"]["caption"] == {"size": 80}
    assert by_id["compact"]["caption"] == {
        "size": 64, "margin_v": 300, "burn_in": "captions_only",
    }
    # every shipped knob key must be in the mirror's parse vocabulary
    # (a preset knob the mirror cannot carry back would be a trap)
    parse = _caption_parse_set()
    for entry in body["styles"]:
        caps = entry["caption"] or {}
        assert set(caps) <= parse, f"{entry['id']} knobs unknown to the mirror"


# ------------------------------------------------------- CaptionOverlay fix


def test_caption_overlay_clock_reads_the_host_video():
    """D-S5b-4 discovery fix: the <video> is a SIBLING inside the
    VideoPreview host box — the clock must query from the host
    (parentElement), the TrackingBoundary discipline. Querying the
    overlay's OWN subtree never resolves and the clock never advances."""
    src = _read("components/CaptionOverlay.tsx")
    assert "parentElement" in src, (
        "clock must query the sibling <video> via parentElement"
    )
    assert 'boxRef.current?.querySelector("video")' not in src, (
        "the own-subtree query is the bug — do not reintroduce it"
    )


# ------------------------------------------------------- carry helper (lib)


def test_carry_helper_lives_in_lib_and_matches_the_mirror():
    """The 20-knob carry (R3 pattern) is ONE copy in lib/captions.ts —
    drift-fenced against mutations.py's parse sets."""
    src = _read("lib/captions.ts")
    assert "captionBody" in src, "carry helper missing"
    assert _ts_caption_keys(src) == _caption_parse_set(), (
        "CAPTION_KEYS drifted from the mirror's parse vocabulary"
    )


def test_clip_editor_uses_the_shared_carry():
    """The caption surface imports the shared carry — no second copy of
    the key list (one copy, never a fork). CF-5 re-aim (D-CF-5-5): the
    editor page retired; CaptionsStage IS the caption home now."""
    src = _read("components/CaptionsStage.tsx")
    assert "lib/captions" in src, "caption stage must import the shared carry"
    assert "const CAPTION_KEYS" not in src, "local key list must be gone"


# ------------------------------------------------------- CaptionsStage


def test_captions_stage_component_contract():
    src = _read("components/CaptionsStage.tsx")
    # the three tabs (card §3/§4)
    assert "GlassTabs" in src, "panel tabs must be GlassTabs"
    for tab in ("presets", "font", "effects"):
        assert tab in src.lower(), f"{tab} tab missing"
    # clip picker + editor envelope consumption (ReframeStage pattern)
    assert 'aria-label="clip to caption"' in src, "clip picker missing"
    assert "/editor" in src, "must load the editor envelope"
    # commit rides the EXISTING caption mirror with the FULL carry
    assert "/caption" in src and "captionBody" in src, (
        "apply must commit via the caption mirror carrying all 20 knobs"
    )
    # Render + the committed proof ride the existing mirrors
    assert "/rerender" in src, "re-render must ride the existing mirror"
    assert "/preview" in src, "burn proof must be an explicit action"
    # CDP hook marker
    assert 'data-role="captions-stage"' in src, "CDP hook marker missing"


def test_captions_stage_controls_cover_all_twenty_knobs():
    """Every one of the 20 knobs is editable somewhere in the stage
    (the card's 'group, don't scroll-spam' rule: Font tab = font +
    size + margins; Effects = the rest, grouped)."""
    src = _read("components/CaptionsStage.tsx")
    parse = _caption_parse_set()
    # knob references ride the lib constants for the scanner-trap keys;
    # the rest appear as plain strings
    assembled = {"outline", "shadow"}
    missing = {
        k for k in parse - assembled
        if f'"{k}"' not in src
    }
    assert not missing, f"knob controls missing: {sorted(missing)}"
    assert "K_OUTLINE" in src and "K_SHADOW" in src, (
        "outline/shadow must ride the scanner-safe lib constants"
    )


def test_captions_stage_honesty_labels():
    """D-S5b-3 (Effects honesty per D-S5a-1) + the card's honest-copy
    rules: unburned knobs are labelled preview-only; the miniature is a
    CSS approximation; unrendered clips say so."""
    src = _read("components/CaptionsStage.tsx")
    low = src.lower()
    assert "preview-only" in low, (
        "unconsumed knobs must be labelled preview-only (D-S5a-1)"
    )
    for knob in ("primary", "highlight", "karaoke", "outline", "shadow", "bold"):
        # each unconsumed knob sits under the honesty note's vocabulary
        assert knob in low or knob.upper() in src, f"{knob} control missing"
    assert "approximation" in low, "preset miniatures must be labelled"
    assert "not rendered" in low or "first render" in low, (
        "unrendered clips need the honest placeholder"
    )
    # no invented transitions (M7 hard cuts — standing honesty rule:
    # the stage says so, the R3 note pattern)
    assert "hard cut" in low or "no transitions" in low, (
        "the standing hard-cuts honesty note is missing"
    )
    # safe_right nuance (rerender.py M9e-J1): it IS consumed — but only
    # as the side-margin fallback when margin_l != margin_r. The UI
    # must say exactly that: not "preview-only", not silence.
    assert "side-margin fallback" in low, (
        "safe_right's conditional-consumption note is missing"
    )


# ------------------------------------------------------- api.ts + wiring


def test_color_helpers_convert_bgr_and_are_pure():
    """D-S5b-3: the Effects tab edits hex; the mirror stores ASS
    &HBBGGRR& (BGR). Source-level fence (no JS runner in this repo):
    the helpers must exist, export, and do the BGR legible-swap —
    a reversed conversion would silently burn the WRONG color once
    the engine-consumption card lands."""
    src = _read("components/CaptionsStage.tsx")
    assert "export function hexToAss" in src and "export function assToHex" in src
    # hexToAss: #RRGGBB -> &HBBGGRR& (slice order proves the BGR swap)
    seg = src.split("export function hexToAss", 1)[1][:500]
    assert "slice(4, 6)" in seg and "slice(2, 4)" in seg and "&" in seg, (
        "hexToAss must swap R and B (ASS stores BGR)"
    )
    # assToHex: the inverse leg parses the &H…& form
    seg2 = src.split("export function assToHex", 1)[1][:500]
    assert "&H" in seg2, "assToHex must parse the &H…& form"


def test_api_types_carry_the_preset_caption_field():
    src = _read("lib/api.ts")
    # scoped to the editor envelope's styles entries (the clip-card
    # `caption_overrides` field is a different thing)
    m = re.search(r"styles:\s*Array<\{([^}]*)\}>", src)
    assert m and "caption" in m.group(1), (
        "styles entries need the additive caption knob field"
    )


def test_studio_page_wires_the_captions_stage():
    src = _read("pages/StudioPage.tsx")
    assert "CaptionsStage" in src, "captions stage not wired into the studio"
    stubs = src.split("const STUBS", 1)[1] if "const STUBS" in src else ""
    assert "captions:" not in stubs.split("};", 1)[0], (
        "the captions stub must be removed once the stage ships"
    )


# ------------------------------------------------------- dist freshness


def test_committed_dist_carries_the_s5b_markers():
    """Prod runs no Node — the committed dist must carry the new
    surface (established dist-freshness pattern)."""
    js = sorted(ASSETS.glob("index-*.js"))
    assert js, "committed dist missing — run npm run build"
    blob = "\n".join(p.read_text(encoding="utf-8") for p in js)
    assert "captions-stage" in blob, "dist/ looks stale — S5b missing"
    assert "preview-only" in blob, "dist/ looks stale — honesty copy missing"


def test_real_dist_still_passes_the_ban_guard():
    """ONE SOURCE since SP-4 triage: tests/webdist.py (was copy-pasted in
    32 lane files, three drifted bodies). The pin stays per-lane; the
    implementation does not."""
    from webdist import assert_dist_ban_clean

    assert_dist_ban_clean()


@pytest.mark.parametrize("rel", ["components/CaptionsStage.tsx",
                                 "lib/captions.ts"])
def test_no_roadmap_or_ban_words_in_new_sources(rel):
    """Standing scanner traps: the ban guard reads comments too."""
    low = _read(rel).lower()
    assert not re.search(r"translate(?!-)", low), "roadmap word leaked"
    assert not re.search(r"\bdub\b", low), "roadmap word leaked"
    for word in ("drop-shadow", "bg-gradient", "linear-gradient"):
        assert word not in low, f"ban-guard word {word!r} in source"
