"""ui-retirement T2 item (a) — source-stage audio pins (loop lane A2).

Decision D-T2A-1 (docs/spec/pipeline.md, DATED 2026-12-12): the studio
source player is silent BY M1 DESIGN (``make_proxy`` uses ``-an``; the
audio lives in the separate ``audio.wav`` artifact). The lane is
ADDITIVE — M1 untouched:

  1. ``GET /api/ui/jobs/{id}/studio`` gains ONE field, ``audio_url``:
     ``/media/jobs/<id>/audio.wav`` when the file exists, else ``null``
     (zero-is-valid). The file itself rides the existing Range-capable
     ``/media`` route — no new route, no new artifact.
  2. Frontend: ``VideoPreview`` gains an OPTIONAL ``audioSrc`` prop —
     a hidden companion ``<audio data-role="source-audio">`` synced to
     the video clock (snap on play/seeked, playbackRate mirrored,
     drift-correct >0.25 s on timeupdate). ``StudioPage`` passes
     ``data.audio_url``. The R3 editor is unaffected (final.mp4 has
     burned-in audio).
  3. Dist-freshness: the committed bundle must carry the companion
     audio hook (prod runs no Node).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests import test_m9g_mutations as m9g
from tests.test_m9g_mutations import JOB

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

UI_SRC = REPO / "src" / "clipper" / "web" / "ui" / "src"
DIST = REPO / "src" / "clipper" / "web" / "ui" / "dist"
ASSETS = DIST / "assets"

AUDIO_BYTES = b"RIFF----WAVEfmt fake-audio-payload"


@pytest.fixture
def env(tmp_path: Path, monkeypatch):
    out = m9g.env.__wrapped__(tmp_path, monkeypatch)
    # NOTE: the base seed does NOT create audio.wav — the "absent" half
    # of zero-is-valid is the DEFAULT state here.
    return out


@pytest.fixture
def client(env):
    with TestClient(env["app"]) as c:
        yield c


# ---------------------------------------------------------------------------
# 1. the studio envelope: audio_url (additive field, zero-is-valid)
# ---------------------------------------------------------------------------


def test_studio_envelope_audio_url_null_without_wav(env, client):  # noqa: ANN001
    """Zero-is-valid: a job whose ingest produced no audio.wav answers
    ``audio_url: null`` — never a 500, never a broken URL."""
    r = client.get(f"/api/ui/jobs/{JOB}/studio")
    assert r.status_code == 200
    body = r.json()
    assert body["audio_url"] is None


def test_studio_envelope_audio_url_with_wav(env, client):  # noqa: ANN001
    """The additive field: once ``audio.wav`` exists in the job dir the
    envelope points at it over the EXISTING /media route (server-derived
    path — no user input, no new route family)."""
    wav = env["data"] / "jobs" / JOB / "audio.wav"
    wav.write_bytes(AUDIO_BYTES)
    body = client.get(f"/api/ui/jobs/{JOB}/studio").json()
    assert body["audio_url"] == f"/media/jobs/{JOB}/audio.wav"


def test_media_serves_audio_wav(env, client):  # noqa: ANN001
    """The served artifact rides the KEEP-list /media route with the
    same Range discipline as the proxy (206 for <video>/<audio> seek)."""
    wav = env["data"] / "jobs" / JOB / "audio.wav"
    wav.write_bytes(AUDIO_BYTES)
    r = client.get(f"/media/jobs/{JOB}/audio.wav")
    assert r.status_code == 200
    assert r.content == AUDIO_BYTES
    r2 = client.get(
        f"/media/jobs/{JOB}/audio.wav", headers={"Range": "bytes=2-5"}
    )
    assert r2.status_code == 206
    assert r2.content == AUDIO_BYTES[2:6]


# ---------------------------------------------------------------------------
# 2. frontend source pins (VideoPreview companion audio + studio wiring)
# ---------------------------------------------------------------------------


def test_video_preview_syncs_companion_audio():
    """The shared player grows an OPTIONAL companion <audio>: the sync
    hooks (snap on play/seeked, drift-correct on timeupdate), the
    playbackRate mirror, and the stable CDP/data hook must all exist —
    and the element must only render when audioSrc is provided."""
    vp = (UI_SRC / "components" / "VideoPreview.tsx").read_text(encoding="utf-8")
    assert "audioSrc" in vp, "VideoPreview has no audioSrc prop"
    assert 'data-role="source-audio"' in vp, "companion audio hook missing"
    for event in ("play", "pause", "seeked", "timeupdate"):
        assert f'"{event}"' in vp, f"sync never listens for {event!r}"
    assert "playbackRate" in vp, "playbackRate is not mirrored to the audio"
    assert "0.25" in vp, "drift-correction threshold missing"
    # zero-is-valid: the element renders ONLY with audioSrc
    assert "audioSrc &&" in vp or "audioSrc ?" in vp, (
        "companion <audio> must be conditional on audioSrc"
    )


def test_studio_page_passes_audio_url():
    """StudioPage feeds the envelope's audio_url into the shared player
    (and the envelope type carries the additive field)."""
    studio = (UI_SRC / "pages" / "StudioPage.tsx").read_text(encoding="utf-8")
    assert "audioSrc={data.audio_url" in studio, (
        "studio player does not pass audio_url through"
    )
    api = (UI_SRC / "lib" / "api.ts").read_text(encoding="utf-8")
    assert "audio_url" in api, "UiStudioEnvelope type lacks audio_url"


def test_r3_editor_unaffected():
    """The rendered-clip player keeps its burned-in-audio shape: it
    must NOT grow the companion-audio prop (final.mp4 already carries
    audio). CF-5 re-aim (D-CF-5-5): the editor page retired — the
    surviving rendered-clip players are the stages."""
    for name in ("CaptionsStage.tsx", "ExportStage.tsx"):
        editor = (UI_SRC / "components" / name).read_text(encoding="utf-8")
        assert "audioSrc" not in editor, f"{name} grew audioSrc (T2-audio fence)"


# ---------------------------------------------------------------------------
# 3. dist freshness + ban guard (established pattern)
# ---------------------------------------------------------------------------


def test_committed_bundle_is_t2audio_fresh():
    """dist-freshness discipline (prod runs no Node): the committed
    bundle must carry the companion-audio hook, or a deploy ships a
    silent player."""
    js = sorted(ASSETS.glob("index-*.js"))
    assert js, "committed dist missing — run npm run build"
    blob = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in js)
    assert "source-audio" in blob, "dist/ looks stale — companion audio missing"


def test_real_dist_still_passes_the_ban_guard():
    """ONE SOURCE since SP-4 triage: tests/webdist.py (was copy-pasted in
    32 lane files, three drifted bodies). The pin stays per-lane; the
    implementation does not."""
    from webdist import assert_dist_ban_clean

    assert_dist_ban_clean()
