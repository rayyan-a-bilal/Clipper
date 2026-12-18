"""UX-4 (studio-ux card, 2026-12-16): clip editor glass restyle.

Red-first pins for the UX-4 lane (verdicts D-UX4-1…7) — the LAST
Phase UX lane. The kept ``#/clip/<id>`` page (D-UX3-6) is restyled on
the S0 primitives with a CLASS-ONLY diff:

  - D-UX4-2: the player / trim / caption surfaces are GlassCard
    containers; the error state keeps the bordered notice treatment
    (D-F3-1 precedent).
  - D-UX4-3: buttons use the ONE glass-ctl material (CaptionsStage
    precedent); the approve primary keeps its pending_qc conditionality
    and stays the only accent-filled button.
  - D-UX4-4: headline convention + data-role hooks.
  - D-UX4-5: form controls take the glass treatment at native density
    (D-F3-3).
  - D-UX4-6: the behaviour fence — same mirrors, same two-phase trim,
    same caption carry, same VideoPreview props, same copy.
  - D-UX4-7: dist freshness + the ban guard on the REAL dist.
"""
from __future__ import annotations

from pathlib import Path

import pytest

SRC = Path(__file__).parent.parent / "src" / "clipper" / "web" / "ui" / "src"
DIST_DIR = SRC.parent / "dist"
EDITOR = SRC / "pages" / "ClipEditorPage.tsx"
CAPTIONS_STAGE = SRC / "components" / "CaptionsStage.tsx"
JOB_DETAIL = SRC / "pages" / "JobDetailPage.tsx"
STUDIO_PAGE = SRC / "pages" / "StudioPage.tsx"


@pytest.fixture(scope="module")
def ed() -> str:
    return EDITOR.read_text(encoding="utf-8")


# -- D-UX4-1/2: surface + GlassCard containers -------------------------------


def test_page_restyle_not_a_fold_in(ed):
    """D-UX4-1: the lane restyles the KEPT page — it does not fold the
    editor into the studio and does not touch the route tree."""
    # the editor page still renders its own full surface (not a redirect)
    assert "TrimTrack" in ed
    # and the studio route tree is untouched by this lane
    app = (SRC / "App.tsx").read_text(encoding="utf-8")
    assert "ClipEditorPage" in app


def test_surfaces_are_glass_cards(ed):
    """D-UX4-2: player + trim + caption sections are GlassCard."""
    assert "GlassCard" in ed, "editor surfaces must use the S0 GlassCard"
    assert ed.count("<GlassCard") >= 3, (
        "expected GlassCard on the player, trim and caption surfaces"
    )
    # the pre-glass bordered containers are gone from those sections
    assert 'border-line bg-panel p-3' not in ed
    assert 'border-line bg-card p-3' not in ed


def test_error_notice_keeps_the_bordered_treatment(ed):
    """D-UX4-2 (D-F3-1 precedent): notices are not surfaces — the
    error state keeps the small bordered treatment."""
    assert "border-err/40" in ed


# -- D-UX4-3: buttons ---------------------------------------------------------


def test_buttons_use_the_established_glass_material(ed):
    """D-UX4-3, SP-11 AMENDED (D-SP11-1): the per-file btnCls copy is
    RETIRED — every action button rides the GlassButton primitive, which
    owns the ONE glass material (it IS the CaptionsStage precedent,
    promoted to the app)."""
    assert "const btnCls" not in ed, (
        "the per-file glass string copy is retired (D-SP11-5)"
    )
    assert "GlassButton" in ed, "editor buttons ride GlassButton (D-SP11-1)"
    # the primitive owns the material
    prim = (SRC / "components" / "GlassButton.tsx").read_text(encoding="utf-8")
    assert "glass-ctl" in prim and "bg-glass-2" in prim
    assert "glass-surface-strong" in prim


def test_approve_is_the_only_primary(ed):
    """D-UX4-3, SP-11 AMENDED (D-SP11-1/D-SP11-3): the accent fill IS
    the primary variant — approve stays conditional on pending_qc and
    exactly ONE button in the page is variant=primary."""
    assert 'variant="primary"' in ed
    assert '"pending_qc"' in ed, "approve must stay conditional on pending_qc"
    assert ed.count('variant="primary"') == 1, "more than one primary button"
    # the raw accent-fill pattern is retired app-wide (D-SP11-5)
    raw_accent = [
        c for c in ed.split("<button")[1:] if "bg-accent-deep" in c[:600]
    ]
    assert not raw_accent, "raw accent-filled buttons survive (D-SP11-3)"


def test_delete_stays_ghost_until_hover(ed):
    """D-UX4-3, SP-11 AMENDED (D-SP11-1): delete rides the danger
    variant — the destructive grammar now lives in the primitive."""
    assert 'variant="danger"' in ed, "delete rides the danger primitive (D-SP11-1)"
    assert "hover:border-err/40" not in ed, "the bespoke delete class copy is retired"


# -- D-UX4-4: headline + hooks -------------------------------------------------


def test_headline_and_data_role_conventions(ed):
    """D-UX4-4: page hook + the F3/F4 headline convention."""
    assert 'data-role="clip-editor-page"' in ed
    assert "text-2xl font-medium tracking-tight" in ed, (
        "h1 must use the new-page headline convention"
    )
    assert 'data-role="trim-track"' in ed, "trim track CDP hook missing"


# -- D-UX4-5: form controls ----------------------------------------------------


def test_form_controls_are_glass_at_native_density(ed):
    """D-UX4-5: select + number inputs take the glass treatment
    (UsersPage pattern) — still native elements, same handlers."""
    assert "glass-surface-strong" in ed
    # native controls survive (no fake inputs)
    assert "<select" in ed and 'type="number"' in ed


# -- D-UX4-6: behaviour-identical fence ----------------------------------------


def test_behaviour_fence_mirrors_and_carry(ed):
    """D-UX4-6: the diff is CLASS-ONLY — every mirror URL, the caption
    carry and the delete confirm are untouched. CF-1 re-aim (D-CF-1-4):
    the gate.max_s/gate.min_s trim-clamp markers retired WITH the fence
    — the surviving clamp law is the window-bounds clamp (D-CF-1-4)."""
    for frag in (
        "${base}/approve",
        "${base}/reject",
        "${base}/rerender",
        "${base}/trim",
        "${base}/caption",
        "${base}/delete",
        "${base}/preview",
        "captionBody(caps",
        "window.confirm(",
    ):
        assert frag in ed, f"behaviour marker missing: {frag}"
    assert "clamp(s, wStart, hi)" in ed  # the window-bounds clamp law
    # the shared carry import survives (S5b one-copy law)
    assert "lib/captions" in ed
    assert "const CAPTION_KEYS" not in ed


def test_behaviour_fence_player_props(ed):
    """D-UX4-6: VideoPreview props unchanged — the R3 editor passes no
    audio state channel (final.mp4 carries audio natively) and the
    download anchor keeps the G7 contract."""
    assert "audioSrc" not in ed and "onAudioState" not in ed
    assert "?download=1" in ed and "download" in ed
    assert "placeholderLabel" in ed


def test_other_surfaces_untouched():
    """The lane is scoped to the editor page — the job page and the
    studio keep their shipped shapes."""
    for p in (JOB_DETAIL, STUDIO_PAGE):
        src = p.read_text(encoding="utf-8")
        assert "clip-editor-page" not in src


# -- D-UX4-7: dist freshness + ban guard ---------------------------------------


def test_committed_dist_carries_the_ux4_surface():
    joined = "\n".join(
        p.read_text(encoding="utf-8", errors="ignore")
        for p in DIST_DIR.rglob("*.js")
    )
    assert "clip-editor-page" in joined, "dist is stale — rebuild (UX-4)"


def test_real_dist_still_passes_the_ban_guard():
    """ONE SOURCE since SP-4 triage: tests/webdist.py (was copy-pasted in
    32 lane files, three drifted bodies). The pin stays per-lane; the
    implementation does not."""
    from webdist import assert_dist_ban_clean

    assert_dist_ban_clean()
