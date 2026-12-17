"""studio-redesign S7 pins (docs/spec/cards/studio-redesign-2026-12-11.md
§Lane S7; loop lane B8 — consolidation + export/publish, V4 absorbed).

S7 = the EXPORT stage that closes the unified workflow (master brief
Phase 4): final preview → export → publish, all inside the studio.

Server half (ADDITIVE only — the S2/S3 "one envelope, no new endpoint"
discipline):

  1. Studio-envelope region rows gain the export fields the stage needs:
     ``video_url`` (final.mp4 over /media — the D1 ?download=1 route
     serves the server-derived filename), ``thumbnail_url``,
     ``duration_s`` (render.json truth — null until rendered,
     zero-is-valid) and ``platforms`` (posts.POST_PLATFORMS — the ONE
     shipped-vocabulary list, drift-fenced both ways).

Frontend half (source + committed-bundle pins; the interactive
behaviour is the standing CDP full-workflow check):

  2. ``ExportStage`` — final rendered video front and center; the
     level-3 action bar rides EXISTING surfaces only: download anchor
     ``?download=1``, "Post…" deep-links to the posting sheet
     (``#/clip/<id>/posting``), re-render rides the existing rerender
     mirror, approve/reject ride the existing QC mirrors (V4
     absorption — subtitles are S5b's caption stage, posting sheet is
     the deep-link).
  3. Platform list honesty: ONLY the shipped vocabulary with per-
     platform live-proof status (YouTube = live-proven m10/Y2;
     tiktok/instagram = adapter shipped, proof pending user
     credentials); no future-platform names anywhere in the stage.
  4. StudioPage wires the stage (the export stub is GONE); retirement
     (editor redirect/deletion) is NOT this lane — user-GO gated.

Seeding reuses tests/test_m9g_mutations (C1 rendered w/ render.json,
C2 unrendered). CPU-only: TestClient + sqlite; no GPU, no browser.
"""

# ruff: noqa: F811
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from clipper.web import posts as posts_lane
from tests import test_m9g_mutations as m9g
from tests.test_m9g_mutations import C1, C2, JOB

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

UI_SRC = REPO / "src" / "clipper" / "web" / "ui" / "src"
DIST = REPO / "src" / "clipper" / "web" / "ui" / "dist"
ASSETS = DIST / "assets"

STUDIO_PAGE = UI_SRC / "pages" / "StudioPage.tsx"
EXPORT_STAGE = UI_SRC / "components" / "ExportStage.tsx"

# ruff: noqa: F811 — same fixture name as the neighbours (deliberate)
@pytest.fixture
def env(tmp_path: Path, monkeypatch):
    return m9g.env.__wrapped__(tmp_path, monkeypatch)


@pytest.fixture
def client(env):
    with TestClient(env["app"]) as c:
        yield c


def _regions(client) -> dict:
    r = client.get(f"/api/ui/jobs/{JOB}/studio")
    assert r.status_code == 200
    return {row["clip_id"]: row for row in r.json()["clips"]}


# ---------------------------------------------------------------------------
# 1. the studio envelope's export fields (additive contract)
# ---------------------------------------------------------------------------


def test_rendered_region_carries_export_fields(env, client):  # noqa: ANN001
    row = _regions(client)[C1]
    assert row["video_url"] == f"/media/jobs/{JOB}/clips/{C1}/final.mp4"
    assert row["thumbnail_url"] == (
        f"/media/jobs/{JOB}/clips/{C1}/thumbnail.jpg"
    )
    # render.json truth (the m9g seed renders 32.0 s) — the chip shows
    # the RENDERED duration, never the cut-window guess.
    assert row["duration_s"] == 32.0
    assert row["platforms"] == list(posts_lane.POST_PLATFORMS)


def test_unrendered_region_zero_is_valid(env, client):  # noqa: ANN001
    row = _regions(client)[C2]
    # duration is null until render.json exists — the client falls back
    # to the cut-window length and labels it.
    assert row["duration_s"] is None
    assert row["rendered"] is False
    # the URL convention still ships (the rendered flag gates the UI);
    # platforms are the shipped vocabulary regardless.
    assert row["video_url"].endswith(f"/clips/{C2}/final.mp4")
    assert row["platforms"] == list(posts_lane.POST_PLATFORMS)


def test_platforms_single_vocabulary(env, client):  # noqa: ANN001
    """Drift fence: EVERY region carries exactly POST_PLATFORMS — the
    one list the enqueue rule + the posting sheet read. A new platform
    appears everywhere at once or the pin fires."""
    for row in _regions(client).values():
        assert row["platforms"] == list(posts_lane.POST_PLATFORMS)


# ---------------------------------------------------------------------------
# 2. StudioPage wiring — the export stub is replaced by the stage
# ---------------------------------------------------------------------------


def test_studio_page_wires_export_stage():
    src = STUDIO_PAGE.read_text(encoding="utf-8")
    assert "ExportStage" in src, "StudioPage must import + render ExportStage"
    assert re.search(r'stage === "export"', src), (
        "the export stage must be wired into the stage panel switch"
    )
    # F6 re-aim: the table may now be EMPTY (= {}) — every stage has its
    # own lane; the regex accepts both the empty and the populated form.
    stubs = re.search(r"const STUBS[^=]*=\s*\{(.*?)\n?\};", src, re.S)
    assert stubs is not None, "the stub table (possibly empty) must still exist"
    assert "export:" not in stubs.group(1), (
        "the export stub must be REMOVED (S7 replaced it)"
    )
    # F5 (2026-12-13) replaced the candidates stub; F6 (2026-12-13)
    # replaced the discover stub with the honest EVAL-PENDING status
    # panel (card product-refinement §F6, D-F6-1). No stubs remain.
    assert "discover:" not in stubs.group(1), (
        "the discover stub must stay REMOVED (F6 replaced it)"
    )
    assert "candidates:" not in stubs.group(1), (
        "the candidates stub must stay REMOVED (F5 replaced it)"
    )


# ---------------------------------------------------------------------------
# 3. ExportStage — existing surfaces only + honesty
# ---------------------------------------------------------------------------


def test_export_stage_uses_existing_surfaces():
    src = EXPORT_STAGE.read_text(encoding="utf-8")
    # download: the D1 ?download=1 lane (server-derived filename)
    assert "?download=1" in src
    assert "download" in src
    # post: deep-link to the EXISTING posting sheet (R4 route)
    assert "/posting" in src
    # re-render: the existing rerender mirror (Q6 durable task)
    assert "/rerender" in src
    # QC actions (V4 absorption): the existing approve/reject mirrors
    assert "/approve" in src
    assert "/reject" in src
    # no new endpoint families of any kind
    assert "api/ui" not in src.replace("/api/ui/clips/", ""), (
        "ExportStage must ride EXISTING mirrors only"
    )


def test_export_stage_platform_honesty():
    src = EXPORT_STAGE.read_text(encoding="utf-8")
    # ONLY the shipped vocabulary — no future-platform names (the S3
    # honesty rule; LinkedIn/FB/X are future cards).
    # (a standalone "x" token is NOT checkable — lucide ships an `X`
    # icon; the vocabulary fence is the key-set check below + the S3
    # bundle scan on the job page.)
    for banned in ("linkedin", "facebook", "twitter"):
        assert banned not in src.lower(), f"banned platform token {banned!r}"
    # the status map's keys are EXACTLY a subset of the shipped
    # vocabulary (the list itself renders from the server's field)
    keys = re.findall(r'^  (\w+): \{$', src, re.M)
    status_keys = {k for k in keys if k in posts_lane.POST_PLATFORMS}
    assert "youtube_shorts" in status_keys
    extra = [k for k in keys if k not in posts_lane.POST_PLATFORMS]
    assert extra == [], f"unknown platform keys in the stage: {extra}"
    # YouTube carries the live-proof claim (m10 Y2 — two real uploads,
    # 2026-12-10); tiktok/instagram must NOT claim live proof (their
    # proofs are pending user credentials). Aimed at the STATUS MAP
    # entries, not the prose.
    yt = re.search(r"youtube_shorts: \{[\s\S]{0,300}?\},", src)
    assert yt is not None and "live-proof" in yt.group(0), (
        "youtube_shorts must show its live-proof status"
    )
    for plat in ("tiktok", "instagram"):
        entry = re.search(plat + r": \{[\s\S]{0,300}?\},", src)
        assert entry is not None, f"{plat} needs a status entry"
        assert "pending" in entry.group(0).lower(), (
            f"{plat}'s status must stay honest (proof PENDING)"
        )
        assert "live-proof —" not in entry.group(0), (
            f"{plat} may NOT claim a live proof that does not exist"
        )


def test_export_stage_markers_present():
    """data-role markers the CDP workflow probe keys on."""
    src = EXPORT_STAGE.read_text(encoding="utf-8")
    assert 'data-role="export-stage"' in src
    assert 'data-role="export-video"' in src
    assert 'data-role="export-download"' in src
    assert 'data-role="export-post"' in src


# ---------------------------------------------------------------------------
# 4. dist freshness (prod runs no Node) + ban guard on the built CSS
# ---------------------------------------------------------------------------


def test_dist_contains_export_stage():
    js = sorted(ASSETS.glob("*.js"))
    assert js, "committed dist missing — run npm run build"
    blob = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in js)
    assert "export-stage" in blob, "dist/ looks stale — export stage not in bundle"


def test_real_dist_still_passes_the_ban_guard():
    """ONE SOURCE since SP-4 triage: tests/webdist.py (was copy-pasted in
    32 lane files, three drifted bodies). The pin stays per-lane; the
    implementation does not."""
    from webdist import assert_dist_ban_clean

    assert_dist_ban_clean()
