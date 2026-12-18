"""studio-redesign S4b (loop lane B3) — the reframe stage UI pins.

Frontend lane over the S4a backend (D-S4a-1…4) + the V0 format mirror:
source-level pins for the new surface (TrackingBoundary + ReframeStage),
the enum-derived format-vocabulary drift fence, the api.ts contract
types, the StudioPage wiring (the reframe stub is GONE), and the
established dist-freshness + ban-guard pattern (prod runs no Node).

The behavior pins are source-level by design — the overlay sampling
logic is TS and the real-browser proof is the CDP pass recorded in the
card (this repo has no JS test runner; every prior SPA lane pinned the
same way).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

UI_SRC = REPO / "src" / "clipper" / "web" / "ui" / "src"
DIST = REPO / "src" / "clipper" / "web" / "ui" / "dist"
ASSETS = DIST / "assets"


def _read(rel: str) -> str:
    p = UI_SRC / rel
    assert p.exists(), f"{rel} missing — S4b surface not built"
    return p.read_text(encoding="utf-8")


# ------------------------------------------------------- TrackingBoundary


def test_tracking_boundary_component_contract():
    """The overlay component: rAF-synced to the HOST video (the same
    discipline as CaptionOverlay — it queries the <video> inside its own
    box, so it rides ANY VideoPreview without new player plumbing),
    zero-is-valid (null overlay renders nothing), and it carries the
    CDP hook marker."""
    src = _read("components/TrackingBoundary.tsx")
    assert "requestAnimationFrame" in src, "rAF sync discipline missing"
    assert 'querySelector("video")' in src, (
        "must sync off the host <video> (CaptionOverlay discipline)"
    )
    assert 'data-role="tracking-boundary"' in src, "CDP hook marker missing"
    # normalized 0..1 boxes → percentage placement
    assert "100" in src, "normalized boxes must map to % placement"
    # the display downsampling rule is pinned in-source (card risk note)
    assert "KEY_STEP_S" in src, "display-downsampling rule not pinned in source"


def test_tracking_boundary_never_invents_motion():
    """Hold-step display: the active box is the LATEST key at or before
    the clock — no interpolation between keys (honesty: the pipeline
    pans continuously, the overlay must not fake a smoother path)."""
    src = _read("components/TrackingBoundary.tsx")
    assert "interpolat" not in src.lower(), "no invented interpolation"


# ------------------------------------------------------- ReframeStage


def test_reframe_stage_consumes_the_s4a_contract():
    src = _read("components/ReframeStage.tsx")
    # overlay data from the editor envelope (S4a D-S4a-2)
    assert "tracking_overlay" in src, "must consume the S4a overlay field"
    # format commit rides the V0 dedicated mirror (JSON body)
    assert "/format" in src and "postJson" in src, (
        "aspect selection must commit via the V0 format mirror"
    )
    # re-layout rides the EXISTING rerender mirror (form body, relayout)
    assert "/rerender" in src and "relayout" in src, (
        "re-layout must ride the existing rerender mirror"
    )
    # the committed proof is the EXPLICIT tier-2 burn (standing render-cost
    # rule: never per-keystroke)
    assert "/preview" in src, "preview-frame burn must be an explicit action"


def test_reframe_stage_honest_copy():
    src = _read("components/ReframeStage.tsx")
    low = src.lower()
    assert "computed offline" in low, "the card's honest copy is missing"
    # CF-4 (D-CF-4-2, 2026-12-18) re-aim: the CSS crop-approximation
    # FIGURE died with the one-player law — the stage must not claim a
    # CSS preview any more (the workspace player IS the surface).
    assert "css crop approximation" not in low, (
        "the retired CSS crop-preview claim must not come back"
    )
    # no real-time tracking claims
    assert "real-time" not in low or "no real-time" in low


def test_reframe_stage_aspect_vocabulary_matches_the_enum():
    """Drift fence: the aspect selector's ids are EXACTLY the server's
    FormatPreset vocabulary (D-S4a-1 — the enum is the single source;
    the SPA mirror must not drift off it in either direction)."""
    from clipper.models import FormatPreset

    src = _read("components/ReframeStage.tsx")
    ids = set(re.findall(r'id:\s*"([a-z0-9_]+)"', src))
    assert ids, "no aspect options found in ReframeStage"
    assert ids == {f.value for f in FormatPreset}, (
        f"aspect ids {sorted(ids)} drifted from the FormatPreset enum "
        f"{sorted(f.value for f in FormatPreset)}"
    )
    # ratio labels per the card's visual spec
    for label in ("9:16", "4:5", "1:1", "16:9"):
        assert label in src, f"ratio label {label} missing"


# ------------------------------------------------------- api.ts contract


def test_api_types_carry_the_s4a_fields():
    src = _read("lib/api.ts")
    assert "UiTrackingOverlay" in src, "tracking-overlay type missing"
    assert "tracking_overlay" in src, "editor envelope field missing"
    # studio regions carry format (D-V0-3 assignment, additive)
    assert re.search(r"format\??:", src), "region/clip format field missing"


# ------------------------------------------------------- StudioPage wiring


def test_studio_page_wires_the_reframe_stage():
    src = _read("pages/StudioPage.tsx")
    assert "ReframeStage" in src, "reframe stage not wired into the studio"
    assert "TrackingBoundary" in src, (
        "the tracking boundary must ride the workspace player"
    )
    # the reframe stub is GONE (replaced by the real stage)
    stubs = src.split("const STUBS", 1)[1] if "const STUBS" in src else ""
    assert "reframe:" not in stubs.split("};", 1)[0], (
        "the reframe stub must be removed once the stage ships"
    )


def test_video_preview_gains_object_fit_additively():
    """The crop preview needs object-fit:cover inside an aspect-ratio
    box (the CSS crop approximation). Additive optional prop — the R3
    editor and the workspace player keep the default."""
    src = _read("components/VideoPreview.tsx")
    assert "objectFit" in src, "VideoPreview needs an additive objectFit prop"


# ------------------------------------------------------- dist freshness


def test_committed_dist_carries_the_s4b_markers():
    """Prod runs no Node — the committed dist must carry the new
    surface (established dist-freshness pattern)."""
    js = sorted(ASSETS.glob("index-*.js"))
    assert js, "committed dist missing — run npm run build"
    blob = "\n".join(p.read_text(encoding="utf-8") for p in js)
    assert "tracking-boundary" in blob, "dist/ looks stale — S4b missing"
    assert "computed offline" in blob, "dist/ looks stale — honest copy missing"


def test_real_dist_still_passes_the_ban_guard():
    """ONE SOURCE since SP-4 triage: tests/webdist.py (was copy-pasted in
    32 lane files, three drifted bodies). The pin stays per-lane; the
    implementation does not."""
    from webdist import assert_dist_ban_clean

    assert_dist_ban_clean()


@pytest.mark.parametrize("rel", ["components/TrackingBoundary.tsx",
                                 "components/ReframeStage.tsx"])
def test_no_roadmap_or_ban_words_in_new_sources(rel):
    """Standing scanner traps: the O1 honesty fence bans bare
    'translate'/'dub' app-wide; the ban guard reads comments too."""
    low = _read(rel).lower()
    assert not re.search(r"translate(?!-)", low), "roadmap word leaked"
    assert not re.search(r"\bdub\b", low), "roadmap word leaked"
    for word in ("drop-shadow", "bg-gradient", "linear-gradient"):
        assert word not in low, f"ban-guard word {word!r} in source"
