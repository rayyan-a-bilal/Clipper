"""UX-2 (studio-ux card, 2026-12-16): source-stage audio visible state.

Red-first pins for the UX-2 lane (verdicts D-UX2-1…5):
  - NODE behaviour tests run the REAL ``lib/audiostate.ts`` through
    ``node --experimental-strip-types`` (the G5/UX-1 pattern): the
    derived-state truth table (incl. the blocked-while-paused honesty
    law) + the frozen honest-copy table.
  - Source-level fences: VideoPreview owns the element truth and grows
    the gesture-recovery retry (NotAllowedError -> blocked -> next
    user gesture re-snaps + retries); StudioPage renders the indicator
    chip from the reported state; the R3 editor keeps its
    burned-in-audio player untouched; M1 stays frozen (proxy ``-an``);
    the SERVER WIRE is byte-identical (no backend change in this lane).
  - dist freshness + the ban guard on the REAL dist (prod runs no Node).
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

SRC = Path(__file__).parent.parent / "src" / "clipper" / "web" / "ui" / "src"
DIST_DIR = SRC.parent / "dist"
LIB = SRC / "lib" / "audiostate.ts"
VIDEO_PREVIEW = SRC / "components" / "VideoPreview.tsx"
STUDIO_PAGE = SRC / "pages" / "StudioPage.tsx"


@pytest.fixture(scope="module")
def node_state(tmp_path_factory):
    """Run the REAL audiostate.ts through node over the frozen cases."""
    tmp = tmp_path_factory.mktemp("ux2")
    harness = tmp / "harness.ts"
    harness.write_text(
        f"import {{ deriveAudioState, AUDIO_STATE_VIEW }} from {str(LIB)!r};\n"
        "const cases = JSON.parse(process.argv[2] ?? '[]');\n"
        "const out = cases.map((c) => ({\n"
        "  state: deriveAudioState(c),\n"
        "  view: AUDIO_STATE_VIEW[deriveAudioState(c)],\n"
        "}));\n"
        "process.stdout.write(JSON.stringify(out));\n",
        encoding="utf-8",
    )
    def case(has, errored, playing, blocked):
        return {
            "hasTrack": has,
            "audioErrored": errored,
            "videoPlaying": playing,
            "audioBlocked": blocked,
        }

    cases = [
        # no companion track at all -> video only (zero-is-valid)
        case(False, False, False, False),
        # track present, nothing wrong -> on (ready)
        case(True, False, False, False),
        # track present and playing with the video -> on
        case(True, False, True, False),
        # THE honesty law: blocked but the video is PAUSED -> on (ready),
        # never a stuck scary badge
        case(True, False, False, True),
        # the real silent case: video playing, browser refused the audio
        case(True, False, True, True),
        # a track that failed to load is an error, never "blocked"
        # (error wins even while playing/blocked)
        case(True, True, True, True),
        case(True, True, False, False),
        # no track dominates everything (an errored/blocked flag without
        # a track is meaningless -> still video only)
        case(False, True, True, True),
    ]
    r = subprocess.run(
        ["node", "--experimental-strip-types", str(harness), json.dumps(cases)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


# -- behaviour: the derived-state truth table (D-UX2-1) ----------------------


def test_no_track_is_video_only(node_state):  # noqa: ANN001
    assert node_state[0]["state"] == "none"
    assert node_state[0]["view"]["label"] == "video only"


def test_track_ready_and_playing_are_on(node_state):  # noqa: ANN001
    assert node_state[1]["state"] == "on"
    assert node_state[2]["state"] == "on"
    assert node_state[1]["view"]["label"] == node_state[2]["view"]["label"]


def test_blocked_while_paused_is_on_not_blocked(node_state):  # noqa: ANN001
    """The frozen honesty law: a paused blocked track reports READY —
    the scary badge only exists while the video is actually playing."""
    assert node_state[3]["state"] == "on"


def test_blocked_only_while_playing(node_state):  # noqa: ANN001
    assert node_state[4]["state"] == "blocked"
    assert node_state[4]["view"]["label"] == "audio blocked — click to resume"


def test_load_failure_is_error_not_blocked(node_state):  # noqa: ANN001
    assert node_state[5]["state"] == "error"
    assert node_state[6]["state"] == "error"
    assert node_state[5]["view"]["label"] == "audio unavailable"


def test_missing_track_dominates(node_state):  # noqa: ANN001
    assert node_state[7]["state"] == "none"


def test_every_state_has_honest_copy(node_state):  # noqa: ANN001
    for row in node_state:
        assert row["view"]["label"], "a state rendered without a label"
        assert row["view"]["title"], "a state rendered without a tooltip"
        # human copy law: no spec codes / element jargon in visible copy
        low = row["view"]["label"].lower()
        for jargon in ("errno", "notallowederror", "audio element", "d-t2a"):
            assert jargon not in low


# -- source fences -----------------------------------------------------------


def test_audiostate_is_pure_and_jsx_free():
    import re

    src = LIB.read_text(encoding="utf-8")
    # no JSX tags (a `<` followed by a letter or `/` on the SAME line —
    # multi-line TS generics like `Record<\n  Foo>` are not JSX)
    assert re.search(r"<[ \t]*/?[A-Za-z]", src) is None, "must stay JSX-free"
    assert "import " not in src
    assert "fetch(" not in src


def test_video_preview_reports_audio_state():
    """VideoPreview owns the element truth and reports the DERIVED
    state through the additive callback (D-UX2-2)."""
    vp = VIDEO_PREVIEW.read_text(encoding="utf-8")
    assert "onAudioState" in vp, "no report channel on VideoPreview"
    assert "deriveAudioState" in vp, "VideoPreview must derive via the pure module"
    assert "audiostate" in vp, "VideoPreview does not consume lib/audiostate"


def test_video_preview_has_gesture_recovery():
    """D-UX2-4: a NotAllowedError refusal arms the next-user-gesture
    retry (pointerdown + keydown, capture) and any other failure is an
    honest error state — never a permanent silent 'blocked'."""
    vp = VIDEO_PREVIEW.read_text(encoding="utf-8")
    assert "NotAllowedError" in vp, "no play()-rejection classification"
    assert "pointerdown" in vp and "keydown" in vp, "gesture-recovery listeners missing"
    assert '"error"' in vp, "the companion element's error event is unhandled"


def test_video_preview_keeps_the_t2a1_drift_law():
    """The shipped sync law survives untouched (D-T2A-1)."""
    vp = VIDEO_PREVIEW.read_text(encoding="utf-8")
    for event in ("play", "pause", "seeked", "timeupdate"):
        assert f'"{event}"' in vp, f"sync never listens for {event!r}"
    assert "playbackRate" in vp
    assert "0.25" in vp


def test_studio_page_renders_the_audio_indicator():
    """StudioPage consumes the reported state and renders the chip with
    the CDP hook + per-state icons (D-UX2-3)."""
    studio = STUDIO_PAGE.read_text(encoding="utf-8")
    assert "onAudioState" in studio, "studio page does not wire the report channel"
    assert 'data-role="audio-state"' in studio, "indicator hook missing"
    for icon in ("Volume2", "VolumeX"):
        assert icon in studio, f"indicator lacks the {icon} icon"


def test_r3_editor_stays_unaffected():
    """The rendered-clip player keeps its burned-in-audio shape: it
    grows NEITHER the companion-audio prop NOR the indicator channel.
    CF-5 re-aim (D-CF-5-5): the editor page retired — the surviving
    rendered-clip players are the stages."""
    for name in ("CaptionsStage.tsx", "ExportStage.tsx"):
        editor = (SRC / "components" / name).read_text(encoding="utf-8")
        assert "audioSrc" not in editor, f"{name} grew audioSrc (UX-2 fence)"
        assert "onAudioState" not in editor, f"{name} grew onAudioState"


def test_m1_proxy_stays_video_only():
    """M1 is frozen by this lane (card §UX-2): make_proxy keeps -an."""
    media = (
        Path(__file__).parent.parent / "src" / "clipper" / "adapters" / "media.py"
    ).read_text(encoding="utf-8")
    assert '"-an"' in media, "M1 proxy contract changed — UX-2 must not touch it"


def test_server_wire_untouched():
    """D-UX2-2: zero backend change — the studio envelope keeps the
    exact additive audio_url contract from T2-audio."""
    uim = (
        Path(__file__).parent.parent / "src" / "clipper" / "web" / "uimutate.py"
    ).read_text(encoding="utf-8")
    assert '"audio_url"' in uim
    # the lane adds no new envelope field: audio_url stays the only
    # audio-related key on the studio envelope construction
    assert uim.count("audio_url") == 1


# -- dist freshness + ban guard (established pattern; prod runs no Node). ---


def test_committed_dist_carries_the_ux2_copy():
    blobs = [
        p.read_text(encoding="utf-8", errors="ignore")
        for p in DIST_DIR.rglob("*.js")
    ]
    joined = "\n".join(blobs)
    assert "audio blocked" in joined, "dist is stale — rebuild (UX-2)"


def test_real_dist_still_passes_the_ban_guard():
    """ONE SOURCE since SP-4 triage: tests/webdist.py (was copy-pasted in
    32 lane files, three drifted bodies). The pin stays per-lane; the
    implementation does not."""
    from webdist import assert_dist_ban_clean

    assert_dist_ban_clean()
