"""UX-3 (studio-ux card, 2026-12-16): in-studio clip navigation.

Red-first pins for the UX-3 lane (verdicts D-UX3-1…8):
  - NODE behaviour tests run the REAL ``lib/studionav.ts`` through
    ``node --experimental-strip-types`` (the G5/UX-1/UX-2 pattern):
    the studio route grammar with the clip tail, the hash builder, and
    the frozen destination law (rendered -> export / unrendered ->
    reframe).
  - Source-level fences: App consumes the parser and passes the clip id
    down; StudioPage owns the clip rail (``data-role="clip-rail"``) and
    the select->URL write; the three clip-bearing stages take
    ``selectedClipId``/``onSelectClip`` (URL is the ONE source of
    truth); CandidatesStage links IN-STUDIO (no ``#/clip/``); the
    source-stage region click selects + seeks without navigating;
    VideoPreview grows the additive ``onMediaRef`` report; the editor
    page and job page stay untouched; ZERO backend change.
  - dist freshness + the ban guard on the REAL dist (prod runs no Node).
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

SRC = Path(__file__).parent.parent / "src" / "clipper" / "web" / "ui" / "src"
DIST_DIR = SRC.parent / "dist"
LIB = SRC / "lib" / "studionav.ts"
APP = SRC / "App.tsx"
STUDIO_PAGE = SRC / "pages" / "StudioPage.tsx"
CANDIDATES_STAGE = SRC / "components" / "CandidatesStage.tsx"
REFRAME_STAGE = SRC / "components" / "ReframeStage.tsx"
CAPTIONS_STAGE = SRC / "components" / "CaptionsStage.tsx"
EXPORT_STAGE = SRC / "components" / "ExportStage.tsx"
VIDEO_PREVIEW = SRC / "components" / "VideoPreview.tsx"
CLIP_EDITOR = SRC / "pages" / "ClipEditorPage.tsx"
JOB_DETAIL = SRC / "pages" / "JobDetailPage.tsx"


@pytest.fixture(scope="module")
def node_nav(tmp_path_factory):
    """Run the REAL studionav.ts through node over the frozen cases."""
    tmp = tmp_path_factory.mktemp("ux3")
    harness = tmp / "harness.ts"
    harness.write_text(
        f"import {{ parseStudioRoute, studioClipHash, clipDestination }} "
        f"from {str(LIB)!r};\n"
        "const hashes = JSON.parse(process.argv[2] ?? '[]');\n"
        "const out = hashes.map((h) => parseStudioRoute(h));\n"
        "process.stdout.write(JSON.stringify({\n"
        "  parsed: out,\n"
        "  built: [\n"
        "    studioClipHash('job1', 'source'),\n"
        "    studioClipHash('job1', 'export', 'clip 2/x'),\n"
        "    studioClipHash('j/ob', 'reframe', 'c1'),\n"
        "  ],\n"
        "  dest: [clipDestination({ rendered: true }), "
        "clipDestination({ rendered: false })],\n"
        "}));\n",
        encoding="utf-8",
    )
    hashes = [
        # non-studio routes -> null
        "#/",
        "#/projects",
        "#/job/abc",
        "#/clip/c1",
        "#/clip/c1/posting",
        # the studio family
        "#/job/abc/studio",
        "#/job/abc/studio/source",
        "#/job/abc/studio/export",
        "#/job/abc/studio/export/clip/c1",
        "#/job/abc/studio/clip/c9",  # clip tail WITHOUT a stage -> the
        # reserved 'clip/' slot: default stage + clip selection
        # (a stage-less deep link)
        # percent-encoded ids decode
        "#/job/job%2Fx/studio/reframe/clip/c%201",
        # malformed tails -> null
        "#/job/abc/studio/bogus",  # stage regex is [a-z]+ — 'bogus' matches!
    ]
    r = subprocess.run(
        ["node", "--experimental-strip-types", str(harness), json.dumps(hashes)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


# -- behaviour: the route grammar (D-UX3-1) ----------------------------------


def test_non_studio_routes_parse_to_null(node_nav):  # noqa: ANN001
    parsed = node_nav["parsed"]
    for i in (0, 1, 2, 3, 4):
        assert parsed[i] is None, f"hash {i} must not parse as studio"


def test_studio_family_parses(node_nav):  # noqa: ANN001
    parsed = node_nav["parsed"]
    assert parsed[5] == {"jobId": "abc", "stage": "source", "clipId": None}
    assert parsed[6] == {"jobId": "abc", "stage": "source", "clipId": None}
    assert parsed[7] == {"jobId": "abc", "stage": "export", "clipId": None}
    assert parsed[8] == {"jobId": "abc", "stage": "export", "clipId": "c1"}
    # the reserved 'clip/' stage slot: stage-less deep link -> default
    # stage + clip selection
    assert parsed[9] == {"jobId": "abc", "stage": "source", "clipId": "c9"}
    # percent-decoding rides the same discipline as the old inline regex
    assert parsed[10] == {"jobId": "job/x", "stage": "reframe", "clipId": "c 1"}
    # 'bogus' DOES match [a-z]+ (the old grammar never validated stage
    # words — StudioPage's fallback stub handles unknown stages); parity
    assert parsed[11] == {"jobId": "abc", "stage": "bogus", "clipId": None}


def test_hash_builder_round_trips(node_nav):  # noqa: ANN001
    built = node_nav["built"]
    assert built[0] == "#/job/job1/studio/source"
    assert built[1] == "#/job/job1/studio/export/clip/clip%202%2Fx"
    assert built[2] == "#/job/j%2Fob/studio/reframe/clip/c1"


# -- behaviour: the destination law (D-UX3-2) --------------------------------


def test_destination_law(node_nav):  # noqa: ANN001
    rendered, unrendered = node_nav["dest"]
    assert rendered == "export"
    assert unrendered == "reframe"


# -- source fences: App consumes the parser (D-UX3-1) -------------------------


def test_app_routes_the_studio_family_through_studionav():
    src = APP.read_text(encoding="utf-8")
    assert "parseStudioRoute" in src
    assert "studionav" in src
    # the inline studio regex is GONE — ONE copy of the grammar
    assert "/studio(?:/" not in src
    # and the parsed clip id rides into the page
    assert "clipId=" in src


def test_studio_page_owns_the_selection_channel():
    src = STUDIO_PAGE.read_text(encoding="utf-8")
    assert "studioClipHash" in src
    assert "window.location.hash" in src
    # the rail exists with its CDP hook
    assert 'data-role="clip-rail"' in src
    # the full editor stays reachable from the studio (D-UX3-6)
    assert "full editor" in src
    # the three clip-bearing stages are wired to the shared channel
    assert "selectedClipId" in src
    assert "onSelectClip" in src


def test_clip_bearing_stages_take_the_shared_channel():
    for path in (REFRAME_STAGE, CAPTIONS_STAGE, EXPORT_STAGE):
        src = path.read_text(encoding="utf-8")
        assert "selectedClipId" in src, f"{path.name} must seed from the URL"
        assert "onSelectClip" in src, f"{path.name} must report picker changes"


def test_candidates_stage_links_in_studio():
    """D-UX3-3: joined selected rows land INSIDE the studio via the
    destination law — the ``#/clip/`` editor hijack is gone; the QC
    fallback for rows without a clip stays."""
    src = CANDIDATES_STAGE.read_text(encoding="utf-8")
    assert "#/clip/" not in src, "candidates must not deep-link the editor"
    assert "clipDestination" in src
    assert "studioClipHash" in src
    assert "#/job/" in src  # the manage-in-QC fallback survives


def test_source_region_clicks_select_and_seek():
    """D-UX3-3.2: the source timeline/list select + seek WITHOUT
    navigating; the editor remains an explicit secondary link."""
    src = STUDIO_PAGE.read_text(encoding="utf-8")
    # the region anchor no longer navigates to the editor as the primary
    assert "open the clip editor" not in src
    # ...but the secondary full-editor link survives (D-UX3-6)
    assert "full editor" in src


def test_video_preview_media_ref_is_additive():
    src = VIDEO_PREVIEW.read_text(encoding="utf-8")
    assert "onMediaRef" in src
    # zero-change fence: the audio-sync law markers are untouched
    assert "AUDIO_DRIFT_SNAP_S" in src
    assert 'data-role="source-audio"' in src


def test_editor_and_job_pages_are_out_of_scope():
    """The lane does NOT touch the kept editor page or the job page
    (retirement gate; UX-4 owns the editor surface later)."""
    ed = CLIP_EDITOR.read_text(encoding="utf-8")
    jd = JOB_DETAIL.read_text(encoding="utf-8")
    assert "studionav" not in ed
    assert "clip-rail" not in ed
    assert "studionav" not in jd
    assert "clip-rail" not in jd


def test_zero_backend_change():
    """D-UX3 hard constraint: the studio envelope already ships
    clips[].rendered + the registry join fields — no backend file in
    the web package mentions this lane's surface."""
    web = SRC.parent.parent  # src/clipper/web
    for py in web.glob("*.py"):
        assert "studionav" not in py.read_text(encoding="utf-8")
        assert "clip_destination" not in py.read_text(encoding="utf-8")


# -- dist freshness + ban guard (established pattern; prod runs no Node). -----


def test_committed_dist_carries_the_ux3_surface():
    joined = "\n".join(
        p.read_text(encoding="utf-8", errors="ignore")
        for p in DIST_DIR.rglob("*.js")
    )
    assert "clip-rail" in joined, "dist is stale — rebuild (UX-3)"


def test_real_dist_still_passes_the_ban_guard():
    """ONE SOURCE since SP-4 triage: tests/webdist.py (was copy-pasted in
    32 lane files, three drifted bodies). The pin stays per-lane; the
    implementation does not."""
    from webdist import assert_dist_ban_clean

    assert_dist_ban_clean()
