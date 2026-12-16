"""Home-page dedicated "Download a video" button (user request 2026-12-16,
post-SX-3). The vault import machinery already exists (SX-1: URL → yt-dlp →
vault via `/api/ui/sources/import`, file upload via `/api/ui/sources/upload`);
this lane makes the DOWNLOAD flow a first-class, labelled affordance on Home:

  1. Home leads with a prominent "Download a video" button (the user's exact
     ask) — clicking it reveals the shared SourceImportPanel and focuses the
     URL pill.
  2. The revealed panel runs in DOWNLOAD mode: the submit reads "Download"
     and the toasts say "Downloaded", never generic "Import" copy.
  3. The file-upload affordance STAYS (user: "we can keep the source file
     upload from the computer") — inside the panel, unchanged behaviour.
  4. ONE panel copy: SourcesPage keeps the default import mode (no label
     drift on the Sources page).

Source-level pins (the repo's established SPA convention) + dist freshness.
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UI = ROOT / "src" / "clipper" / "web" / "ui"
HOME = UI / "src" / "pages" / "HomePage.tsx"
PANEL = UI / "src" / "components" / "SourceImportPanel.tsx"
SOURCES = UI / "src" / "pages" / "SourcesPage.tsx"
DIST = UI / "dist"


def _src(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_home_has_dedicated_download_button():
    """Home leads with the labelled button the user asked for."""
    s = _src(HOME)
    assert 'data-role="home-download-video"' in s, (
        "Home must carry the dedicated 'Download a video' button "
        "(data-role probe hook)"
    )
    assert "Download a video" in s


def test_home_reveals_panel_in_download_mode():
    """The button reveals the ONE shared panel in download mode + focus."""
    s = _src(HOME)
    assert 'primaryAction="download"' in s, (
        "Home must mount SourceImportPanel in download mode"
    )
    assert "focusSignal" in s, "reveal must focus the URL pill"


def test_panel_supports_download_mode_and_focus():
    s = _src(PANEL)
    assert "primaryAction" in s and '"download"' in s
    assert "focusSignal" in s
    # the download-mode submit + toast copy exists (never silent-generic)
    assert "Download" in s


def test_sources_page_unchanged_default_mode():
    """Fence: the Sources page keeps the default import mode (one copy,
    no label drift)."""
    s = _src(SOURCES)
    assert "primaryAction" not in s
    assert "SourceImportPanel onImported" in s or "<SourceImportPanel" in s


def test_upload_affordance_kept():
    """User: file upload from the computer stays."""
    s = _src(PANEL)
    assert "Upload file" in s
    assert "/api/ui/sources/upload" in s


def test_dist_has_download_button():
    """The committed bundle carries the new affordance (prod runs no Node)."""
    blobs = [p.read_text(encoding="utf-8", errors="ignore")
             for p in (DIST / "assets").glob("*.js")]
    assert blobs, "no dist bundle found"
    assert any("Download a video" in b for b in blobs), (
        "dist is stale — rebuild (npm run build) and commit"
    )
    assert any("home-download-video" in b for b in blobs)


def test_no_banned_utilities_in_new_markers():
    """Ban-guard sanity on the touched sources (heavy shadows/neon)."""
    for p in (HOME, PANEL):
        s = _src(p)
        assert not re.search(r"shadow-(xl|2xl)", s), p.name
        assert "from-via-to" not in s, p.name
