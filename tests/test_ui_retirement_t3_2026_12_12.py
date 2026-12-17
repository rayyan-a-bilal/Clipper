"""ui-retirement T3 — video-behind-the-glass pins (loop lane A5).

Card: ``docs/spec/cards/ui-retirement-2026-12-12.md`` lane T3; perf-gate
verdict + chosen recipe recorded as decision D-T3-1 in
``docs/spec/liquid-glass.md`` (DATED 2026-12-12). The lane is
FRONTEND-ONLY — the studio envelope already ships ``proxy_url``:

  1. ``StudioAmbient`` — a FIXED level-0 layer BEHIND every glass
     surface (negative z, below the S1 env washes): the job's proxy
     video, muted/looped/playsinline, scaled to cover, dimmed by ONE
     solid token-tinted overlay. Never pointer-interactive, never
     focusable, ``aria-hidden``.
  2. PERF-GATE FENCE (the card's hard gate, measured 2026-12-12): a
     FULL-SCREEN CSS blur over the animating video FAILED the gate
     (14 fps median 66.7 ms @1920×1080 software rasterizer) and must
     never be reintroduced — the ambient video carries NO CSS blur
     utility. The glass panels' own ``backdrop-filter`` does the
     blurring where the video shows through chrome.
  3. Motion policy: the ambient video plays ONLY while the page is
     visible AND ``prefers-reduced-motion`` is not set; otherwise it
     rests on its first frame (the honest static-poster mode).
  4. Scope: studio ONLY (the card names the studio workspace); the
     other pages keep the static washes. Gated on the envelope's
     ``has_proxy && proxy_url`` — zero-is-valid (no proxy → no layer).
  5. Dist-freshness: the committed bundle must carry the ambient hook
     (prod runs no Node).
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

UI_SRC = REPO / "src" / "clipper" / "web" / "ui" / "src"
DIST = REPO / "src" / "clipper" / "web" / "ui" / "dist"

AMBIENT = UI_SRC / "components" / "StudioAmbient.tsx"
STUDIO = UI_SRC / "pages" / "StudioPage.tsx"


# ---------------------------------------------------------------------------
# 1. the ambient component exists with the right contract
# ---------------------------------------------------------------------------

def test_ambient_component_exists():
    assert AMBIENT.is_file(), "StudioAmbient.tsx missing — T3 lane not shipped"
    src = AMBIENT.read_text()
    assert 'data-role="studio-ambient"' in src
    # the layer sits BEHIND everything (below the -z-10 env washes)
    assert "-z-20" in src, "ambient layer must paint below the S1 env washes"
    assert "fixed" in src and "inset-0" in src
    # never interactive, never announced
    assert "pointer-events-none" in src
    assert "aria-hidden" in src


def test_ambient_video_is_muted_looping_playsinline():
    src = AMBIENT.read_text()
    assert "muted" in src and "loop" in src and "playsInline" in src
    # the src rides the envelope's proxy_url prop — never a literal path
    assert "proxy.mp4" not in src
    assert re.search(r"src=\{src\}", src), "video src must come from the prop"


def test_perf_gate_fence_no_css_blur_on_ambient_video():
    """D-T3-1 (liquid-glass.md, DATED): full-screen CSS blur over the
    animating video FAILED the measured perf gate — a regression fence
    keeps it out. (Glass-panel backdrop-filter is a different, shipped
    mechanism and is not fenced here.)"""
    src = AMBIENT.read_text()
    assert "blur-" not in src.replace("backdrop-blur", ""), (
        "a CSS blur utility on the ambient video re-introduces the "
        "perf-gate NO-GO recipe (D-T3-1)"
    )


def test_motion_policy_visibility_and_reduced_motion():
    src = AMBIENT.read_text()
    # reduced-motion users get the honest static-poster mode
    assert "prefers-reduced-motion" in src
    # background tabs must not keep decoding video
    assert "visibilitychange" in src


# ---------------------------------------------------------------------------
# 2. studio wiring — gated, studio-only
# ---------------------------------------------------------------------------

def test_studio_page_mounts_ambient_gated_on_proxy():
    src = STUDIO.read_text()
    assert "StudioAmbient" in src
    # gated on the envelope's zero-is-valid proxy fields
    assert re.search(r"has_proxy\s*&&\s*data\.proxy_url", src), (
        "ambient must mount only when the proxy exists (zero-is-valid)"
    )
    assert re.search(r"<StudioAmbient[^>]*src=\{data\.proxy_url\}", src)


def test_ambient_is_studio_only():
    """The card scopes T3 to the studio workspace — no other page may
    grow the ambient layer in this lane (write only what the card says).
    """
    # D-D2-1 re-aim: JobsPage.tsx is retired — HomePage inherits its slot.
    for page in ("HomePage.tsx", "JobDetailPage.tsx", "GpuPage.tsx", "UsersPage.tsx"):
        text = (UI_SRC / "pages" / page).read_text()
        assert "StudioAmbient" not in text, f"{page} must not mount the ambient layer"
    app = (UI_SRC / "App.tsx").read_text()
    assert "StudioAmbient" not in app, "ambient is a studio-page concern, not shell"


# ---------------------------------------------------------------------------
# 3. dist freshness + ban guard (established pattern)
# ---------------------------------------------------------------------------

def test_committed_dist_carries_the_ambient_hook():
    """dist-freshness discipline (prod runs no Node): the committed
    bundle must contain the ambient marker or prod serves a stale UI."""
    js = sorted((DIST / "assets").glob("*.js"))
    assert js, "committed dist missing — run npm run build"
    blob = "".join(p.read_text(errors="replace") for p in js)
    assert "studio-ambient" in blob, "dist/ looks stale — ambient layer missing"


def test_real_dist_still_passes_the_ban_guard():
    """ONE SOURCE since SP-4 triage: tests/webdist.py (was copy-pasted in
    32 lane files, three drifted bodies). The pin stays per-lane; the
    implementation does not."""
    from webdist import assert_dist_ban_clean

    assert_dist_ban_clean()
