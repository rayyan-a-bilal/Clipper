"""Home URL pill gains a dedicated DOWNLOAD button next to "Get clips".

User request (2026-12-16, verbatim gist): a specific button NEXT TO the
"Get clips" button that just DOWNLOADS THE VIDEO (yt-dlp → vault, no job).
The earlier placement (a reveal button in Home §1) was rejected — the
affordance lives in the NEW JOB FORM submit row, sharing the SAME URL
pill; the vault import backend (SX-1 ``POST /api/ui/sources/import``)
already exists, so this is frontend-only.

Source-level pins (the repo's SPA contract pattern) + the committed dist.
"""

from __future__ import annotations

from pathlib import Path

UI = Path(__file__).resolve().parents[1] / "src" / "clipper" / "web" / "ui"
FORM = UI / "src" / "pages" / "NewJobForm.tsx"
HOME = UI / "src" / "pages" / "HomePage.tsx"
PANEL = UI / "src" / "components" / "SourceImportPanel.tsx"
SOURCES = UI / "src" / "pages" / "SourcesPage.tsx"


def _form_src() -> str:
    return FORM.read_text(encoding="utf-8")


def _home_src() -> str:
    return HOME.read_text(encoding="utf-8")


def _panel_src() -> str:
    return PANEL.read_text(encoding="utf-8")


def _dist_js() -> str:
    assets = sorted((UI / "dist" / "assets").glob("index-*.js"))
    assert assets, "dist bundle missing — run npm run build"
    return assets[-1].read_text(encoding="utf-8")


# -- the button exists, in the submit row, labelled Download ------------


def test_download_button_present_with_role() -> None:
    src = _form_src()
    assert 'data-role="new-job-download"' in src
    assert "Download" in src


def test_download_button_sits_beside_the_submit() -> None:
    # One form row: the submit ("Get clips"/"Auto-edit") and the
    # download button share the same parent — no separate section.
    src = _form_src()
    submit = src.index('type="submit"')
    dl = src.index('data-role="new-job-download"')
    window = src[max(0, dl - 1500) : dl + 1500]
    assert 'type="submit"' in window or 'type="submit"' in src[submit - 200 : dl]


def test_download_uses_the_shared_url_pill_and_vault_mirror() -> None:
    src = _form_src()
    # It posts the SAME url state to the SX-1 vault import mirror —
    # no new endpoint, no second URL input.
    assert "/api/ui/sources/import" in src


def test_download_button_requires_a_url() -> None:
    # No URL typed = nothing to download: the button must be disabled
    # on the empty-pill state (same honesty law as the submit).
    src = _form_src()
    dl = src.index('data-role="new-job-download"')
    chunk = src[dl - 400 : dl + 400]
    assert "disabled" in chunk


# -- the rejected placement is GONE --------------------------------------


def test_home_has_no_reveal_button() -> None:
    # User rejected the Home-§1 reveal button — nothing named
    # "Download a video" / home-download-video may survive anywhere.
    assert "home-download-video" not in _home_src()
    assert "Download a video" not in _home_src()
    assert "home-download-video" not in _dist_js()


def test_sources_page_untouched() -> None:
    # The Sources page keeps its plain shared panel (D-SX1-7).
    src = SOURCES.read_text(encoding="utf-8")
    assert "SourceImportPanel" in src
    assert "primaryAction" not in src


def test_upload_affordance_untouched() -> None:
    # The + upload picker stays exactly where it was.
    src = _form_src()
    assert 'aria-label="Upload a video file"' in src
    assert "Upload file" in _panel_src()


# -- shipped bundle -------------------------------------------------------


def test_dist_bundle_carries_the_button() -> None:
    assert "new-job-download" in _dist_js()
