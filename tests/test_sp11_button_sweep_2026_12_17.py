"""SP-11 (2026-12-17) — app-wide button sweep (census-complete fence).

Card sources-polish §SP-11, verdicts D-SP11-1…5; audit §1.2 (the
per-file census) + §5 (the style-system spec) + D-SP6-1…8.

Every remaining census pill-action site rides the SP-6 GlassButton
primitive; the documented domain-grammar keeps stay raw and are
allow-listed HERE with their exact counts (D-SP11-2). The per-file
`btnCls`/`btnPrimary` constants retire with their last raw site; the
primitive's documented icon size (size-10) actually applies; the
retired class strings are gone from src AND the built dist.

Behaviour fence: every data-role / endpoint / click contract survives
(spot pins); the submit vocabulary is untouched (the sx/su/sp pin
families keep proving the payloads — this file fences the MARKUP).
"""

from __future__ import annotations

from pathlib import Path

import pytest

UI_SRC = Path(__file__).resolve().parent.parent / "src/clipper/web/ui/src"
DIST_DIR = Path(__file__).resolve().parent.parent / "src/clipper/web/ui/dist"
PRIMITIVE = UI_SRC / "components" / "GlassButton.tsx"

#: D-SP11-2 — the documented keeps: file → exact raw `<button` count
#: that REMAINS after the sweep (domain grammar, never migrated).
CENSUS_KEEP: dict[str, int] = {
    # CF-5 (D-CF-5-5): JobDetailPage's keep died with the edit-form
    # disclosures; TrimTrack inherits the editor's trim-handle keep.
    "pages/JobDetailPage.tsx": 0,
    "components/TrimTrack.tsx": 1,  # trim handles (one JSX site, M15)
    "pages/StudioPage.tsx": 6,  # D-SP6-4 rail/timeline grammar
    "pages/StudioPreviewPage.tsx": 0,
    "pages/NewJobForm.tsx": 1,  # file-remove micro ×
    "components/SubjectPickPanel.tsx": 1,  # candidate chips
    "components/ReframeStage.tsx": 1,  # framing disclosure header (CF-5)
    "components/JobSettingsPanel.tsx": 1,  # disclosure header
    "components/CaptionsStage.tsx": 1,  # preset rows
    "pages/ClipPostingPage.tsx": 0,
    "components/ManualCropPanel.tsx": 0,
    "components/JobRow.tsx": 0,
    "components/BatchReframeSection.tsx": 1,  # warn-bordered write
    "pages/UsersPage.tsx": 0,
    "components/ExportStage.tsx": 0,
    "components/BulkDeleteBar.tsx": 0,
    "components/BatchApplyPanel.tsx": 1,  # warn-bordered write
    "pages/PostsPage.tsx": 0,
    "pages/AssetLibraryPage.tsx": 0,
    "components/Toaster.tsx": 1,  # details ghost-LINK
    "components/SourceControls.tsx": 2,  # SX-5 transport pair
    "components/ActivityDock.tsx": 2,  # edge tab + task-cancel
    "pages/ProjectsPage.tsx": 2,  # toolbar pair (D-SP6-4)
    "pages/HomePage.tsx": 1,  # recipe CARDS (card grammar)
    "pages/GpuPage.tsx": 0,
    "components/bits.tsx": 1,  # GlassTabs (F6)
    "components/NavDrawer.tsx": 1,  # theme toggle (F7 nav grammar)
    "components/ClipRedirect.tsx": 0,  # CF-5 shim — buttons-free
}

#: Files whose pill actions ALL migrated — they must import the primitive.
FULLY_MIGRATED = [
    "pages/StudioPreviewPage.tsx",
    "components/ReframeStage.tsx",
    "components/TrimTrack.tsx",
    "pages/ClipPostingPage.tsx",
    "components/ManualCropPanel.tsx",
    "components/JobRow.tsx",
    "pages/UsersPage.tsx",
    "components/ExportStage.tsx",
    "components/BulkDeleteBar.tsx",
    "pages/PostsPage.tsx",
    "pages/AssetLibraryPage.tsx",
    "pages/GpuPage.tsx",
]

#: Per-file constants whose LAST raw site migrated (D-SP11-5).
RETIRED_CONSTANTS = {
    "pages/JobDetailPage.tsx": ["btnCls"],
    # CF-5 (D-CF-5-5): the editor page died; TrimTrack never grew a
    # btnCls copy (it shipped on the primitive from day one).
    "components/ReframeStage.tsx": ["btnCls"],
    "components/JobSettingsPanel.tsx": ["btnCls", "btnPrimary"],
    "components/CaptionsStage.tsx": ["btnCls"],
    "components/ManualCropPanel.tsx": ["btnCls"],
    "components/SubjectPickPanel.tsx": ["btnCls"],
    "components/ExportStage.tsx": ["btnCls"],
    "components/BatchReframeSection.tsx": ["btnCls"],
    "pages/PostsPage.tsx": ["btnCls"],
    "pages/UsersPage.tsx": ["btnCls"],
    "pages/GpuPage.tsx": ["btnCls"],
    "pages/ClipPostingPage.tsx": ["btnCls", "btnPrimary"],
}

#: Class strings whose LAST consumer migrated — gone from src (and the
#: built dist) after the sweep (D-SP11-5).
RETIRED_STRINGS = [
    # JobDetail/JobSettings/ClipPosting card-family btnCls
    "border-line bg-card px-3 py-1.5",
    # the accent-FILL action language (D-SP11-3)
    "bg-accent-deep px-3 py-1.5",
]


def _read(p: Path) -> str:
    return p.read_text(encoding="utf-8")


# -- the census fence ---------------------------------------------------------


@pytest.mark.parametrize("rel,keep", sorted(CENSUS_KEEP.items()))
def test_census_raw_button_counts(rel: str, keep: int) -> None:
    """Every census file carries EXACTLY its documented raw-button keeps.

    A NEW raw <button> outside the keep table fails this pin — the
    census stays complete as the app grows.
    """
    src = _read(UI_SRC / rel)
    assert src.count("<button") == keep, (
        f"{rel}: expected {keep} raw <button (D-SP11-2 keep table), "
        f"found {src.count('<button')} — migrate the new site to "
        "GlassButton or extend the keep table with a verdict"
    )


@pytest.mark.parametrize("rel", FULLY_MIGRATED)
def test_fully_migrated_files_import_the_primitive(rel: str) -> None:
    src = _read(UI_SRC / rel)
    assert "GlassButton" in src, f"{rel} must ride the primitive"


@pytest.mark.parametrize(
    ("rel", "consts"), sorted(RETIRED_CONSTANTS.items())
)
def test_retired_button_constants(rel: str, consts: list[str]) -> None:
    src = _read(UI_SRC / rel)
    for c in consts:
        assert f"const {c} " not in src and f"const {c}=" not in src, (
            f"{rel}: {c} outlived its last raw site — retire it"
        )


# -- the primitive contract ----------------------------------------------------


def test_icon_variant_gets_its_documented_size() -> None:
    """D-SP11-4: the icon variant applies SIZE_BASE.icon (size-10).

    The pre-sweep source skipped the size branch for icon variants —
    the documented 'icon = size-10 glass pill' never applied.
    """
    src = _read(PRIMITIVE)
    assert "isIcon ? SIZE_BASE.icon : SIZE_BASE[size]" in src


# -- behaviour fence (markup survives; contracts untouched) -------------------


@pytest.mark.parametrize(
    ("rel", "needles"),
    [
        # CF-5 re-aim (D-CF-5-5): the editing verbs left job detail;
        # the trim contract rode the editor page into TrimTrack.
        ("pages/JobDetailPage.tsx", ["/metadata/regen", "delete job"]),
        ("components/TrimTrack.tsx", ['data-role="trim-track"', "save trim"]),
        ("components/SubjectPickPanel.tsx", ['data-role="subject-open"',
                                             'data-role="subject-apply"',
                                             'data-role="subject-reset"',
                                             'data-role="subject-close"']),
        ("components/ManualCropPanel.tsx", ['data-role="manual-crop-open"',
                                            'data-role="manual-crop-apply"',
                                            'data-role="manual-crop-reset"',
                                            'data-role="manual-crop-close"']),
        ("components/BulkDeleteBar.tsx", ['data-role="bulk-delete-go"']),
        ("components/BatchReframeSection.tsx",
         ['data-role="reframe-batch-preview"',
          'data-role="reframe-batch-apply"']),
        ("pages/NewJobForm.tsx", ['data-role="new-job-download"',
                                  'type="submit"']),
        ("components/JobRow.tsx", ['data-role="new-project-from-source"',
                                   'onAct("delete")']),
        ("components/ReframeStage.tsx", ['data-role="reframe-mode-adjust"',
                                         'data-role="reframe-mode-pick"']),
        ("pages/GpuPage.tsx", ["setPower"]),
    ],
)
def test_contracts_survive(rel: str, needles: list[str]) -> None:
    src = _read(UI_SRC / rel)
    for n in needles:
        assert n in src, f"{rel}: contract fragment lost — {n!r}"


# -- dist freshness ------------------------------------------------------------


def test_dist_is_not_older_than_src() -> None:
    """The sweep is markup-only; the built bundle must include it."""
    assert DIST_DIR.is_dir(), "web ui dist missing — run the build"
    dist_mtime = max(p.stat().st_mtime for p in DIST_DIR.rglob("*") if p.is_file())
    newest_src = max(
        p.stat().st_mtime for p in UI_SRC.rglob("*") if p.is_file()
    )
    assert dist_mtime >= newest_src, "dist is stale — rebuild the UI"


def test_retired_strings_absent_from_src_and_dist() -> None:
    offenders = []
    for p in UI_SRC.rglob("*.tsx"):
        src = _read(p)
        for s in RETIRED_STRINGS:
            if s in src:
                offenders.append(f"{p.name}: {s!r}")
    assert not offenders, "retired class strings survive: " + "; ".join(offenders)
    for js in DIST_DIR.glob("assets/*.js"):
        blob = _read(js)
        for s in RETIRED_STRINGS:
            # the class strings survive minification verbatim
            assert s not in blob, f"dist stale/banned: {js.name}: {s!r}"
