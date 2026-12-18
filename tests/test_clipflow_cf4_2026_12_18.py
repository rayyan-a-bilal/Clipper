"""CF-4 (clip-flow simplify, 2026-12-18) — ONE player reframe flow.
Binding discovery: docs/spec/clipflow-audit-2026-12-18.md F4/F6/F8/
D-CF-0b; lane verdicts D-CF-4-1…8 in
docs/spec/cards/clip-flow-simplify-2026-12-18.md (D-CF-4-1 records the
F6 repro: the boundary is a pointer-events-none display overlay, the
crop-preview figure is passive, and each panel mounted its OWN player —
the measured "3 players popup" census).

The redesign law (D-CF-0b): overlays may CONTROL the workspace player;
they never mount their own. The editors ride the workspace player
through ONE portal host (`player-editor-host`), the panels keep their
draft/two-phase logic, and the boundary lift gains the edge fix that
keeps subject boxes visible on clips WITHOUT a region track.

CPU-only: source fences over the REAL TS + the dist gates. No GPU, no
model, no network, no LLM, no browser (the CDP acceptance is the
session's manual proof per D-CF-4-8).
"""

from __future__ import annotations

from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
UI_SRC = REPO / "src" / "clipper" / "web" / "ui" / "src"
STUDIO = UI_SRC / "pages" / "StudioPage.tsx"
REFRAME = UI_SRC / "components" / "ReframeStage.tsx"
PICK = UI_SRC / "components" / "SubjectPickPanel.tsx"
CROP = UI_SRC / "components" / "ManualCropPanel.tsx"


def _read(p: Path) -> str:
    assert p.is_file(), f"missing {p.name}"
    return p.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# D-CF-4-2/4-3 — the one-player law at the source level
# ---------------------------------------------------------------------------


def test_reframe_stage_mounts_no_player_of_its_own():
    """D-CF-4-2: the CSS crop-preview figure DIES — the reframe stage
    must not mount a second <video>; the workspace player is the ONE
    player (D-CF-0b)."""
    src = _read(REFRAME)
    assert "VideoPreview" not in src, (
        "ReframeStage must not mount its own player (one-player law)"
    )
    assert "css crop approximation" not in src.lower()


def test_panels_mount_no_player_of_their_own():
    """D-CF-4-3: both editors lose their own VideoPreview — the
    interactive overlay rides the workspace player via the portal."""
    for panel in (PICK, CROP):
        src = _read(panel)
        assert "VideoPreview" not in src, (
            f"{panel.name} must not mount its own player (one-player law)"
        )


def test_studio_page_mounts_the_one_editor_host():
    """D-CF-4-3: StudioPage mounts ONE additive host div inside the
    workspace VideoPreview and reports the player's intrinsic dims
    (D-CF-4-5) — the host is a CHILD of the player, never a player."""
    src = _read(STUDIO)
    assert 'data-role="player-editor-host"' in src
    assert "setEditorHost" in src  # the ref-callback report
    assert "editorHost" in src and "videoDims" in src
    # dims come from the workspace player's metadata (additive prop)
    assert "onLoadedMetadata" in src
    # no new <video> anywhere in the shell (the player stays mounted once)
    assert src.count("<VideoPreview") == 1


def test_panels_portal_into_the_host():
    """D-CF-4-3: the panels render their interactive overlay through
    createPortal into the host element — draft/two-phase logic stays
    panel-local (no logic lift)."""
    for panel in (PICK, CROP):
        src = _read(panel)
        assert "createPortal" in src, f"{panel.name} must portal"
        assert "editorHost" in src, f"{panel.name} must take the host"


def test_reframe_stage_threads_host_and_dims():
    """D-CF-4-3/5 wiring: ReframeStage receives editorHost + videoDims
    and passes them to BOTH panels."""
    src = _read(REFRAME)
    assert "editorHost" in src and "videoDims" in src
    assert src.count("editorHost={editorHost}") == 2


def test_manual_crop_dims_come_from_the_workspace_player():
    """D-CF-4-5: the panel's cell math is unchanged but the dims are
    the WORKSPACE player's report — no local metadata capture."""
    src = _read(CROP)
    assert "videoDims" in src
    assert "onLoadedMetadata" not in src


# ---------------------------------------------------------------------------
# D-CF-4-4 — the boundary lift keeps subject boxes without a region track
# ---------------------------------------------------------------------------


def test_subject_boxes_lift_even_without_a_region_track():
    """D-CF-4-4 edge fix: candidates WITHOUT a face/region track still
    lift host state (the env's empty-track overlay + the clip window),
    so the workspace player shows the subject boxes the panel player
    used to show. The lift merges hostState ?? fallback; the CDP proof
    (clip03 = candidates + tracks[]) is the session's manual step."""
    src = _read(REFRAME)
    assert "hostState ??" in src, "the lift must fall back when no boundary"
    assert "env.tracking_overlay" in src
    assert "subjects: subjectTracks" in src


# ---------------------------------------------------------------------------
# D-CF-4-7 — honesty copy re-aims (the drag lives on the player above)
# ---------------------------------------------------------------------------


def test_drag_copy_points_at_the_workspace_player():
    crop = _read(CROP).lower()
    pick = _read(PICK).lower()
    assert "workspace player" in crop
    assert "player above" in pick or "workspace player" in pick


def test_no_lying_preview_gate_copy_in_the_panels():
    """The pick panel's proxy gate copy stays honest (CF-3 law); the
    manual-crop gate may reference the proxy (the editor genuinely
    needs the player) but never 'run the pipeline' as a dead end
    pointing at the wrong surface."""
    pick = _read(PICK)
    assert "needs the preview proxy" not in pick


# ---------------------------------------------------------------------------
# Shipped-UI gates
# ---------------------------------------------------------------------------


def test_dist_fresh_and_ban_clean():
    """Shipped-UI law: the built dist is fresh AND passes the ban guard
    (the ONE webdist.py implementation — SP-4 law, thin call)."""
    from tests.webdist import UI_DIST, assert_dist_ban_clean

    assert UI_DIST.is_dir(), "web ui dist missing — run the build"
    dist_mtime = max(
        p.stat().st_mtime for p in UI_DIST.rglob("*") if p.is_file()
    )
    newest_src = max(
        p.stat().st_mtime
        for p in UI_SRC.rglob("*")
        if p.is_file()
    )
    assert dist_mtime >= newest_src, "dist is stale — rebuild the UI"
    assert_dist_ban_clean()


def test_committed_dist_carries_the_editor_host():
    bundle = "\n".join(
        p.read_text(encoding="utf-8", errors="ignore")
        for p in (REPO / "src" / "clipper" / "web" / "ui" / "dist").rglob(
            "*.js"
        )
    )
    assert "player-editor-host" in bundle
