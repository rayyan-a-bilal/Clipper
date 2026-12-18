"""CF-5 pins — page consolidation (clip-flow card
`docs/spec/cards/clip-flow-simplify-2026-12-18.md` §CF-5, verdicts
D-CF-5-1…6; audit `docs/spec/clipflow-audit-2026-12-18.md` F5/F8 +
§2 simplification target).

The verdict: `ClipEditorPage` RETIRES behind an honest redirect shim
(the frozen D-UX3-2 destination law), its two uncovered contracts FOLD
into the studio's per-clip context (trim = the M15 TrimTrack into
ReframeStage; the coarse framing knobs into a framing disclosure over
the existing /layout mirror), and `JobDetailPage` sheds its editing
verbs to management-only. NO route renders two editors for one clip.

Source-level pins (the established lane pattern): CPU only, no browser,
no network. The shipped-UI proof is the CDP walk (session report).
"""

import re
from pathlib import Path

from tests.webdist import assert_dist_ban_clean

REPO = Path(__file__).resolve().parent.parent
UI_SRC = REPO / "src" / "clipper" / "web" / "ui" / "src"
DIST = REPO / "src" / "clipper" / "web" / "ui" / "dist"

APP = UI_SRC / "App.tsx"
JOB_DETAIL = UI_SRC / "pages" / "JobDetailPage.tsx"
REFRAME = UI_SRC / "components" / "ReframeStage.tsx"
EXPORT = UI_SRC / "components" / "ExportStage.tsx"
TRIM_TRACK = UI_SRC / "components" / "TrimTrack.tsx"
EDITOR = UI_SRC / "pages" / "ClipEditorPage.tsx"


def _read(p: Path) -> str:
    assert p.is_file(), f"missing file: {p}"
    return p.read_text(encoding="utf-8")


# -- D-CF-5-1: the editor page dies; the route becomes a shim -----------


def test_clip_editor_page_file_is_deleted() -> None:
    """D-CF-5-1/D-CF-5-5: the page retires — every surviving verb has a
    named covering pin (card §CF-5 D-CF-5-2 ledger); the file is gone."""
    assert not EDITOR.exists(), (
        "ClipEditorPage.tsx must be deleted — the verbs fold into the "
        "studio (D-CF-5-2) and the route becomes the redirect shim"
    )


def test_app_renders_the_redirect_shim_not_an_editor() -> None:
    """D-CF-5-1: the App no longer imports/renders ClipEditorPage; the
    bare ``#/clip/<id>`` route renders the redirect shim, and the R4
    ordering law holds (the /posting suffix still wins)."""
    app = _read(APP)
    assert "ClipEditorPage" not in app, "the retired editor is still imported"
    assert "ClipRedirect" in app, "the bare clip route must render the shim"
    # posting precedence survives (the /posting suffix beats the bare route)
    assert app.index("postingClipId ? (") < app.index("<ClipRedirect")


def test_shim_redirects_via_the_frozen_destination_law() -> None:
    """D-CF-5-1: the shim resolves the clip's job via the EXISTING
    editor envelope and lands on the studio through ONE copy of the
    destination law (studionav.clipDestination) — never a second
    rendered?export:reframe ternary."""
    shim = UI_SRC / "components" / "ClipRedirect.tsx"
    src = _read(shim)
    assert "/editor" in src, "the shim must ride the existing editor envelope"
    assert "clipDestination" in src, "the frozen destination law is reused"
    assert "studioClipHash" in src, "the ONE hash builder is reused"
    # honest failure: unknown clip -> notice + projects link, never Home
    assert "#/projects" in src


# -- D-CF-5-2: the trim law folds into the studio (M15 preserved) -------


def test_trim_track_lives_on_as_its_own_component() -> None:
    """D-CF-5-2: TrimTrack is extracted with the M15 gesture law intact
    — drag, keyboard nudge, window-bounds clamp, start<end, dirty/reset,
    shot markers. The law pins run against the REAL component file."""
    src = _read(TRIM_TRACK)
    assert 'data-role="trim-track"' in src
    assert "onPointerDown" in src and "pointermove" in src
    assert "ArrowLeft" in src and "ArrowRight" in src  # keyboard nudge
    assert "clampMove" in src  # handles clamp to the WINDOW bounds (CF-1)
    assert "dur > 1e-9" in src  # the surviving validity law: start < end
    assert "save trim" in src and "reset" in src
    # NO duration fence resurrected (CF-1 law carries into the fold)
    assert "15s" not in src and "75 s" not in src


def test_reframe_stage_hosts_the_trim_fold() -> None:
    """D-CF-5-2: ReframeStage mounts TrimTrack and saves through the
    EXISTING /trim mirror (zero new endpoints)."""
    src = _read(REFRAME)
    assert "TrimTrack" in src
    assert "/trim" in src


# -- D-CF-5-2: the coarse framing knobs fold (no knob loses its surface)


def test_reframe_stage_hosts_the_framing_disclosure() -> None:
    """D-CF-5-2: the StyleForm field set (style / font / face threshold
    / face-follow) folds into ReframeStage as a disclosure over the
    EXISTING /layout mirror — CARRYING the current font (the merge
    rule: a partial body would clear the caption layer)."""
    src = _read(REFRAME)
    assert "/layout" in src, "the framing knobs must ride the existing mirror"
    assert "face_follow_enabled" in src
    assert "score_threshold" in src


# -- D-CF-5-3: the job page is management-only ---------------------------


def test_job_detail_sheds_every_editing_verb() -> None:
    """D-CF-5-3: the clip card carries NO per-clip editing mutations and
    NO editor link. Management verbs (metadata regen, batch, delete,
    post sheet, download) survive."""
    src = _read(JOB_DETAIL)
    # the call-site shapes (template-literal mirror URLs) — comments
    # naming the dead verbs are fine; MUTATION CALLS are not
    for dead in (
        "}/approve",
        "}/reject",
        "}/rerender",
        "}/trim",
        "}/caption",
        "}/layout",
        "TrimForm",
        "CaptionForm",
        "StyleForm",
        "edit trim",
    ):
        assert dead not in src, f"job detail still carries editing verb {dead!r}"
    # the ONLY sanctioned clip-family link is the posting sheet
    for h in re.findall(r"href=\{`#/clip/[^`]*`", src):
        assert h.endswith("/posting`"), f"dead editor link survived: {h}"
    # the management survivors stay
    for alive in ("metadata/regen", "batch", "delete", "/posting"):
        assert alive in src, f"management verb {alive!r} was lost"
    # the stale 15–75 s gate copy died with TrimForm (CF-1 law)
    assert "15s and 75s" not in src


def test_job_detail_page_itself_survives() -> None:
    """D-CF-5-3: the F2 retirement gate is honoured — the page and its
    route stay pinned present (management surface)."""
    assert JOB_DETAIL.is_file()
    app = _read(APP)
    assert "JobDetailPage" in app


# -- D-CF-5-4: no dead editor links anywhere ------------------------------


def test_no_surface_links_the_retired_editor_route() -> None:
    """D-CF-5-4: ExportStage/ReframeStage stop pointing at
    ``#/clip/<id>`` (the shim exists for OLD deep links only — in-app
    links must be destinations, not redirects). HomePage's recent-clips
    links are the sanctioned exception (they predate the fold and the
    shim is their redirect; the D2 pin keeps them)."""
    export = _read(EXPORT)
    # the ONLY sanctioned bare-clip-family link is the posting sheet
    hrefs = re.findall(r"href=\{`#/clip/[^`]*`", export)
    assert hrefs, "the posting link should still exist"
    for h in hrefs:
        assert h.endswith("/posting`"), f"dead editor link survived: {h}"
    reframe = _read(REFRAME)
    assert "open the clip editor" not in reframe
    assert "#/clip/" not in reframe


def test_export_copy_points_at_the_studio_stages() -> None:
    """D-CF-5-4: the export footer guides to the studio stages instead
    of the dead editor link."""
    src = _read(EXPORT)
    assert "reframe" in src.lower() and "caption" in src.lower()


# -- dist gates ------------------------------------------------------------


def test_dist_fresh_and_ban_clean() -> None:
    """The shipped dist carries the fold (freshness) and passes the
    app-wide ban guard (standing ship gate)."""
    dist_mtime = max(p.stat().st_mtime for p in DIST.rglob("*") if p.is_file())
    newest_src = max(
        p.stat().st_mtime for p in UI_SRC.rglob("*") if p.is_file()
    )
    assert dist_mtime >= newest_src, "dist is stale — rebuild the UI"
    assert_dist_ban_clean()
