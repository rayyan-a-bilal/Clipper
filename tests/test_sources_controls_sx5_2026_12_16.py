"""SX-5 (sources-vault card, 2026-12-16): source player custom glass control bar.

Red-first pins for the SX-5 lane (verdicts D-SX5-1…6, card §0.5):
  - NODE behaviour tests run the REAL ``lib/playerctl.ts`` through
    ``node --experimental-strip-types`` (the manualclip/UX-1/UX-2/UX-3/
    bulk.ts pattern): the seek-clamp law and the volume vocabulary.
  - Purity fence: playerctl.ts stays pure logic (no React, no JSX, no DOM).
  - Source-level fences: VideoPreview's TWO additive props (nativeControls
    default true → byte-identical for every other consumer; onAudioRef
    element report), the StudioPage opt-out (nativeControls={false} +
    SourceControls mount), the audio-state chip law (UX-2 stays), and the
    truth-channel law (volume writes the companion AUDIO element only —
    the greyed-out video-stream icon never).
  - Zero-backend-change fence: the bar fetches nothing (no api import, no
    fetch — the studio envelope already ships audio_url/duration_s).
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
LIB = SRC / "lib" / "playerctl.ts"
COMPONENT = SRC / "components" / "SourceControls.tsx"
VIDEO_PREVIEW = SRC / "components" / "VideoPreview.tsx"
STUDIO_PAGE = SRC / "pages" / "StudioPage.tsx"
# CF-5 re-aim (D-CF-5-5): the editor page died; CaptionOverlay is the
# surviving non-studio VideoPreview consumer that keeps native controls.
EDITOR_PAGE = SRC / "components" / "CaptionOverlay.tsx"


# -- node harness over the REAL TS module -------------------------------------


@pytest.fixture(scope="module")
def node_pc(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("sx5")
    harness = tmp / "harness.ts"
    harness.write_text(
        f"import {{ clampSeek, volumeFromEl, volumeToEl }} "
        f"from {str(LIB)!r};\n"
        "const out = {\n"
        "  seek: [\n"
        "    clampSeek(5, 10),        // inside -> as-is\n"
        "    clampSeek(-3, 10),       // below floor -> 0\n"
        "    clampSeek(99, 10),       // past end -> duration\n"
        "    clampSeek(5, null),      // unknown duration -> null (never seek)\n"
        "    clampSeek(Number.NaN, 10), // NaN -> null\n"
        "    clampSeek(5, Number.POSITIVE_INFINITY), // non-finite -> null\n"
        "    clampSeek(0, 0),         // zero-length -> 0 (clamped, seekable)\n"
        "  ],\n"
        "  read: [\n"
        "    volumeFromEl(0.5, false), // plain\n"
        "    volumeFromEl(0.8, true),  // muted reads as 0\n"
        "    volumeFromEl(2, false),   // over-range -> 1\n"
        "    volumeFromEl(-1, false),  // under-range -> 0\n"
        "    volumeFromEl(Number.NaN, false), // NaN -> 0\n"
        "  ],\n"
        "  write: [\n"
        "    volumeToEl(0),      // slider-to-0 mutes\n"
        "    volumeToEl(0.5),    // plain\n"
        "    volumeToEl(1),      // full\n"
        "    volumeToEl(2),      // over-range -> 1, unmuted\n"
        "    volumeToEl(-1),     // under-range -> 0, muted\n"
        "    volumeToEl(Number.NaN), // NaN -> 0, muted\n"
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


def test_playerctl_exists():
    assert LIB.is_file(), "lib/playerctl.ts missing (SX-5)"


def test_seek_clamp_law(node_pc):
    assert node_pc["seek"] == [5, 0, 10, None, None, None, 0]


def test_volume_read_law(node_pc):
    # muted reads as 0 — the honest companion-track view (D-SX5-4)
    assert node_pc["read"] == [0.5, 0, 1, 0, 0]


def test_volume_write_law(node_pc):
    assert node_pc["write"] == [
        {"volume": 0, "muted": True},
        {"volume": 0.5, "muted": False},
        {"volume": 1, "muted": False},
        {"volume": 1, "muted": False},
        {"volume": 0, "muted": True},
        {"volume": 0, "muted": True},
    ]


def test_playerctl_is_pure():
    src = LIB.read_text()
    assert "react" not in src.lower()
    assert "import" not in src  # zero imports — no DOM, no deps
    assert "<" not in src.replace("<= 0", "").replace(">= 0", "")


# -- VideoPreview: TWO additive props, default byte-identical (D-SX5-1) --------


def test_video_preview_native_controls_defaults_true():
    src = VIDEO_PREVIEW.read_text()
    # additive prop with default true — existing renders keep the
    # `controls` attribute byte-identically
    assert re.search(r"nativeControls\s*=\s*true", src), (
        "VideoPreview: nativeControls default true missing (SX-5, D-SX5-1)"
    )
    assert "controls={nativeControls}" in src, (
        "VideoPreview: the controls attribute must ride the prop (SX-5)"
    )


def test_video_preview_reports_audio_element():
    src = VIDEO_PREVIEW.read_text()
    assert "onAudioRef" in src, "VideoPreview: onAudioRef prop missing (SX-5)"
    # the D-UX3-5 element-report pattern: ref-callback stored, effect
    # reports after DOM commit, cleanup reports null
    assert "onAudioRefRef" in src
    assert re.search(
        r"onAudioRefRef\.current\?\.\(audioRef\.current\)", src
    ), "VideoPreview: audio element report missing (SX-5, D-SX5-2)"


def test_other_consumers_keep_native_controls():
    # D-SX5-1: every other VideoPreview consumer passes NEITHER new prop
    # (default byte-identical) — the card's "clip/stage players KEEP
    # native controls" clause.
    consumers = [
        EDITOR_PAGE,
        SRC / "components" / "CaptionsStage.tsx",
        SRC / "components" / "ReframeStage.tsx",
        SRC / "components" / "ManualCropPanel.tsx",
        SRC / "components" / "SubjectPickPanel.tsx",
        SRC / "components" / "ExportStage.tsx",
    ]
    for path in consumers:
        assert path.is_file(), f"consumer moved: {path}"
        src = path.read_text()
        assert "nativeControls" not in src, (
            f"{path.name}: must NOT touch nativeControls (SX-5, D-SX5-1)"
        )
        assert "onAudioRef" not in src, (
            f"{path.name}: must NOT touch onAudioRef (SX-5, D-SX5-1)"
        )


# -- StudioPage: the ONE opt-out (D-SX5-1) + the chip law stays (D-SX5-5) -----


def test_studio_page_opts_the_source_player_out():
    src = STUDIO_PAGE.read_text()
    assert "nativeControls={false}" in src, (
        "StudioPage: the source player must opt out of native controls "
        "(SX-5, D-SX5-1)"
    )
    assert "<SourceControls" in src, (
        "StudioPage: SourceControls mount missing (SX-5)"
    )
    assert "onAudioRef=" in src, (
        "StudioPage: companion-audio element report missing (SX-5)"
    )


def test_ux2_audio_state_chip_untouched():
    src = STUDIO_PAGE.read_text()
    assert 'data-role="audio-state"' in src, (
        "StudioPage: the UX-2 audio-state chip must stay (SX-5, D-SX5-5)"
    )
    assert "AUDIO_STATE_VIEW" in src


# -- SourceControls: the truth-channel law + a11y + data roles -----------------


def test_source_controls_exists_and_is_honest():
    assert COMPONENT.is_file(), "components/SourceControls.tsx missing (SX-5)"
    src = COMPONENT.read_text()
    for role in ("source-controls", "source-scrub", "source-time", "source-volume"):
        assert f'data-role="{role}"' in src, f"SourceControls: {role} missing"
    # keyboard accessible: labelled native controls (D-SX5-6)
    assert 'aria-label="seek"' in src
    assert 'aria-label="volume"' in src
    assert 'type="range"' in src
    # the pure arithmetic comes from the ONE copy (D-SX5-4)
    assert "clampSeek" in src and "volumeToEl" in src and "volumeFromEl" in src
    # duration truth: envelope value first, element fallback, honest
    # disabled state (D-SX5-3)
    assert "unknown length" in src


def test_volume_writes_the_companion_audio_element_only():
    # D-SX5-2 (the card's core clause): volume reads/writes the
    # companion AUDIO element; the video element's stream icon is
    # greyed-out dead UI and must NEVER be touched.
    src = COMPONENT.read_text()
    assert re.search(r"audioEl\.(volume|muted)\s*=", src), (
        "SourceControls: volume must write audioEl (SX-5, D-SX5-2)"
    )
    assert not re.search(r"videoEl\.(volume|muted)\s*=", src), (
        "SourceControls: MUST NOT write videoEl.volume/muted (SX-5, D-SX5-2)"
    )
    # playback acts on the VIDEO element only — D-T2A-1 owns the glue
    assert re.search(r"videoEl\.(play|pause|currentTime)\b", src), (
        "SourceControls: playback must act on videoEl (SX-5, D-SX5-2)"
    )


def test_source_controls_fetches_nothing():
    # D-SX5-5: zero backend change — the bar is pure UI over element
    # truth; no fetch family, no api import.
    src = COMPONENT.read_text()
    assert "fetch(" not in src
    assert re.search(r'from\s+"\.\./lib/api"', src) is None


# -- dist freshness + ban guard --------------------------------------------------


def test_committed_dist_carries_the_sx5_markers():
    assets = sorted((DIST_DIR / "assets").glob("*.js"))
    assert assets, "no committed dist bundle — run the build"
    joined = "\n".join(p.read_text() for p in assets)
    assert "source-scrub" in joined, "dist is stale — rebuild (SX-5)"
    assert "source-controls" in joined, "dist is stale — rebuild (SX-5)"


def test_real_dist_still_passes_the_ban_guard():
    """ONE SOURCE since SP-4 triage: tests/webdist.py (was copy-pasted in
    32 lane files, three drifted bodies). The pin stays per-lane; the
    implementation does not."""
    from webdist import assert_dist_ban_clean

    assert_dist_ban_clean()
