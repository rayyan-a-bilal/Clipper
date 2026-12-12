"""2026-12-07 evening-audit fixes (CPU-only, no GPU/network/model).

Covers the four items from docs/AUDIT-2026-12-07.md §2/§4/§5:

* M3d — ASR knobs: ``cfg.asr.beam_size`` (new) + ``vad_filter`` (wired),
  per-call kwargs on ``ASRAdapter.transcribe``, job-scoped
  ``asr_override.json`` honored by the transcribe stage, and the
  ``POST /jobs/{id}/asr-override`` web lane + job-page panel.
* M6h — vision-segment freshness cache (``vision.manifest.json``):
  knob-only re-layouts skip the ``make_segment`` re-cut; any
  parameter/source change re-cuts.
* Ingest error fan-out: a failing sub-stage marks ONLY that stage.
* Pipewrap deep links: ``/api/status`` already returns full ``job_id``
  (the JS rows now link to ``/jobs/{id}``) — asserted here so a future
  route change can't silently break the widget's navigation.
"""

from __future__ import annotations

import json

import pytest

from clipper.adapters.asr import FixtureASR
from clipper.adapters.media import FixtureMediaAdapter, MediaError
from clipper.config import Config, PathsConfig
from clipper.db import Database
from clipper.models import Word, WordsArtifact
from clipper.stages import StageError
from clipper.stages.ingest import run_ingest
from clipper.stages.transcribe import _load_asr_override, run_transcribe

# ---------------------------------------------------------------------------
# M3d — adapter kwargs resolution
# ---------------------------------------------------------------------------

class _FakeWhisper:
    """Captures the transcribe() kwargs (mirrors tests/test_asr.py style)."""

    def __init__(self):
        self.calls: list[dict] = []

    def transcribe(self, path, **kwargs):
        self.calls.append(kwargs)
        return iter(()), None  # no segments


def _whisper_cfg(tmp_path, **asr_updates):
    cfg = Config(paths=PathsConfig(data_dir=str(tmp_path / "data")))
    for k, v in asr_updates.items():
        setattr(cfg.asr, k, v)
    return cfg


def test_faster_whisper_uses_config_defaults(tmp_path):
    from clipper.adapters.asr import FasterWhisperASR

    cfg = _whisper_cfg(tmp_path)
    a = FasterWhisperASR(cfg)
    fake = _FakeWhisper()
    a._model = fake  # skip the device ladder
    a.transcribe(tmp_path / "a.wav")
    assert fake.calls[0]["beam_size"] == cfg.asr.beam_size == 5
    assert fake.calls[0]["vad_filter"] is cfg.asr.vad_filter is True


def test_faster_whisper_call_kwargs_override_config(tmp_path):
    from clipper.adapters.asr import FasterWhisperASR

    cfg = _whisper_cfg(tmp_path)
    a = FasterWhisperASR(cfg)
    a._model = _FakeWhisper()
    a.transcribe(tmp_path / "a.wav", beam_size=1, vad_filter=False)
    call = a._model.calls[0]
    assert call["beam_size"] == 1
    assert call["vad_filter"] is False


def test_config_beam_size_default_preserves_old_behavior():
    cfg = Config()
    assert cfg.asr.beam_size == 5
    assert cfg.asr.vad_filter is True


def test_fixture_asr_accepts_and_records_kwargs(tmp_path):
    a = FixtureASR(fixture_path="tests/fixtures/words.json")
    words = a.transcribe(tmp_path / "a.wav", beam_size=1, vad_filter=False)
    assert a.last_call_kwargs == {"beam_size": 1, "vad_filter": False}
    assert words  # fixture words still load


# ---------------------------------------------------------------------------
# M3d — stage honors asr_override.json
# ---------------------------------------------------------------------------

class _RecordingASR:
    def __init__(self):
        self.kwargs: list[dict] = []

    def transcribe(self, wav_path, *, beam_size=None, vad_filter=None):
        self.kwargs.append({"beam_size": beam_size, "vad_filter": vad_filter})
        return [Word(start=0.0, end=0.5, text="hi", prob=0.9)]

    def close(self):
        pass


def _transcribe_setup(tmp_path, job_id="j-asr"):
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    cfg = Config(paths=PathsConfig(data_dir=str(data_dir)))
    db = Database(cfg)
    assert db.create_job(job_id, "/tmp/never.mp4", "client", "saas")
    job_dir = cfg.resolved_data_dir / "jobs" / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    (job_dir / "audio.wav").write_bytes(b"RIFF....WAVE")
    return cfg, job_dir


def test_load_asr_override_missing_and_valid(tmp_path):
    job_dir = tmp_path / "job"
    job_dir.mkdir()
    assert _load_asr_override(job_dir) == (None, None)
    (job_dir / "asr_override.json").write_text(
        json.dumps({"beam_size": 1, "vad_filter": False})
    )
    assert _load_asr_override(job_dir) == (1, False)


def test_load_asr_override_sanitizes_bad_values(tmp_path):
    job_dir = tmp_path / "job"
    job_dir.mkdir()
    p = job_dir / "asr_override.json"
    # out-of-bounds / wrong-typed beam, wrong-typed vad → all ignored
    p.write_text(json.dumps({"beam_size": 99, "vad_filter": "yes"}))
    assert _load_asr_override(job_dir) == (None, None)
    p.write_text(json.dumps({"beam_size": True}))  # bool is not an int here
    assert _load_asr_override(job_dir) == (None, None)
    p.write_text("{not json")  # corrupt file can never break the pipeline
    assert _load_asr_override(job_dir) == (None, None)


def test_run_transcribe_passes_override_to_adapter(tmp_path):
    cfg, job_dir = _transcribe_setup(tmp_path)
    (job_dir / "asr_override.json").write_text(
        json.dumps({"beam_size": 1, "vad_filter": False})
    )
    asr = _RecordingASR()
    assert run_transcribe("j-asr", cfg, asr=asr) is True
    assert asr.kwargs == [{"beam_size": 1, "vad_filter": False}]
    # artifact still written normally
    words = json.loads((job_dir / "words.json").read_text())
    assert WordsArtifact.model_validate(words).words[0].text == "hi"


def test_run_transcribe_without_override_passes_none(tmp_path):
    cfg, _job_dir = _transcribe_setup(tmp_path)
    asr = _RecordingASR()
    assert run_transcribe("j-asr", cfg, asr=asr) is True
    assert asr.kwargs == [{"beam_size": None, "vad_filter": None}]


# ---------------------------------------------------------------------------
# M3d — web lane
# ---------------------------------------------------------------------------

def _app(tmp_path):
    from fastapi.testclient import TestClient

    from clipper.web import create_app

    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    cfg = Config(paths=PathsConfig(data_dir=str(data_dir)))
    return cfg, TestClient(create_app(cfg))


def _mkjob(cfg, job_id: str) -> None:
    db = Database(cfg)
    assert db.create_job(job_id, "/tmp/never-source.mp4", "client", "saas")
    (cfg.resolved_data_dir / "jobs" / job_id).mkdir(parents=True, exist_ok=True)


def test_asr_override_saves_file_and_answers_ok(tmp_path):
    # T1b re-aim: the /api/ui asr-override mirror is the only surface —
    # the SAME shared parse/persist half (runs._parse_and_save_asr).
    cfg, client = _app(tmp_path)
    _mkjob(cfg, "j-asr")
    r = client.post(
        "/api/ui/jobs/j-asr/asr-override",
        data={"beam_size": "1", "vad_filter": "off"},
    )
    assert r.status_code == 200
    assert r.json()["ok"] is True and "beam_size=1" in r.json()["message"]
    payload = json.loads(
        (cfg.resolved_data_dir / "jobs" / "j-asr" / "asr_override.json").read_text()
    )
    assert payload["beam_size"] == 1
    assert payload["vad_filter"] is False
    assert payload["schema_version"] == 1


def test_asr_override_validation(tmp_path):
    cfg, client = _app(tmp_path)
    _mkjob(cfg, "j-asr")
    # empty SAVE → honest 400 (same rule as the gate form)
    assert client.post("/api/ui/jobs/j-asr/asr-override", data={}).status_code == 400
    # bounds + types
    assert client.post(
        "/api/ui/jobs/j-asr/asr-override", data={"beam_size": "99"}
    ).status_code == 400
    assert client.post(
        "/api/ui/jobs/j-asr/asr-override", data={"beam_size": "abc"}
    ).status_code == 400
    assert client.post(
        "/api/ui/jobs/j-asr/asr-override", data={"vad_filter": "maybe"}
    ).status_code == 400
    # nothing was written by the failures
    assert not (cfg.resolved_data_dir / "jobs" / "j-asr" / "asr_override.json").exists()


def test_asr_override_unknown_job_404(tmp_path):
    _cfg, client = _app(tmp_path)
    r = client.post("/api/ui/jobs/nope/asr-override", data={"beam_size": "1"})
    assert r.status_code == 404


def test_job_page_renders_asr_panel_with_override(tmp_path):
    """T1a re-aim: the classic job page is retired — the SAME override
    read path is pinned through the SPA's job envelope (the _asr_view
    helper the panel was fed from)."""
    cfg, client = _app(tmp_path)
    _mkjob(cfg, "j-asr")
    body = client.get("/api/ui/jobs/j-asr").json()
    # no override yet → defaults from config, not overridden
    assert body["asr"]["overridden"] is False
    client.post("/api/ui/jobs/j-asr/asr-override", data={"beam_size": "2"})
    body2 = client.get("/api/ui/jobs/j-asr").json()
    assert body2["asr"]["overridden"] is True
    assert "beam_size=2" in body2["asr"]["summary"]


# ---------------------------------------------------------------------------
# Pipewrap deep links — the endpoint the widget navigates to must exist
# ---------------------------------------------------------------------------

def test_api_status_job_ids_resolve_to_job_pages(tmp_path):
    """T1a re-aim: /api/status + pipewrap.js are retired — the jobs feed
    the SPA lists from is /api/ui/jobs (the json twin discipline)."""
    cfg, client = _app(tmp_path)
    _mkjob(cfg, "j-link")
    s = client.get("/api/ui/jobs").json()
    ids = [j["job_id"] for j in s["jobs"]]
    assert "j-link" in ids


# ---------------------------------------------------------------------------
# M6h — vision-segment freshness cache
# ---------------------------------------------------------------------------

def _vision_setup(tmp_path, job_id="j-vis"):
    from clipper.models import (
        ClipPlan,
        ClipPlansArtifact,
        Layout,
        ProbeResult,
        Shot,
        ShotsArtifact,
    )

    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    cfg = Config(paths=PathsConfig(data_dir=str(data_dir)))
    db = Database(cfg)
    assert db.create_job(job_id, "/tmp/fake-source.mp4", "client", "saas")
    job_dir = cfg.resolved_data_dir / "jobs" / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    (job_dir / "probe.json").write_text(
        ProbeResult(
            duration_s=200.0, width=1920, height=1080, fps=30.0,
            vcodec="h264", acodec="aac", has_audio=True, size_bytes=1,
        ).model_dump_json(indent=2) + "\n",
        encoding="utf-8",
    )
    (job_dir / "shots.json").write_text(
        ShotsArtifact(shots=[Shot(start=0.0, end=200.0)]).model_dump_json(
            indent=2
        ) + "\n",
        encoding="utf-8",
    )
    plan = ClipPlan(
        clip_id=f"{job_id}-clip01", job_id=job_id, start=10.0, end=40.0,
        layout=Layout.center_crop, crop_path=[], weighted_score=8.5,
        title="T", hook_overlay="H", description="D", hashtags=[],
        status="pending_qc",
    )
    (job_dir / "clip_plans.json").write_text(
        ClipPlansArtifact(plans=[plan]).model_dump_json(indent=2) + "\n",
        encoding="utf-8",
    )
    return cfg, job_dir, plan


class _CountingVision:
    """FixtureVisionAdapter + call counter (test_layout_stage pattern)."""

    def __init__(self):
        from clipper.adapters.vision import FixtureVisionAdapter

        self.calls = 0
        self._impl = FixtureVisionAdapter()

    def make_segment(self, source_path, dst_path, start_s, end_s,
                     fps, width, height, clip_id="unknown"):
        self.calls += 1
        return self._impl.make_segment(
            source_path, dst_path, start_s, end_s, fps, width, height,
            clip_id=clip_id,
        )


class _NoFaceDetector:
    def detect(self, frame, t):
        return []

    def name(self):
        return "fixture-no-faces"

    def close(self):
        pass


def _run_layout(cfg, vision, job_id="j-vis", clip_id=None):
    from clipper.stages.layout import run_layout

    conn = Database(cfg).get_connection()
    try:
        return run_layout(
            job_id, cfg, conn,
            detector=_NoFaceDetector(),
            vision=vision,
            frame_reader=lambda path, fps: iter(()),
            clip_id=clip_id,
        )
    finally:
        conn.close()


def _reset_layout_stage(cfg, job_dir, clip_dir):
    """Force the layout stage to reprocess (the M6e skip rule would
    otherwise short-circuit the whole stage — this test targets the
    per-clip segment cache, not the stage skip). vision.mp4 + the
    manifest STAY on disk: that's the cache under test."""
    conn = Database(cfg).get_connection()
    try:
        conn.execute(
            "UPDATE stages SET state = 'pending', error = NULL, "
            "finished_at = NULL, artifact_path = NULL WHERE name = 'layout'"
        )
        conn.commit()
    finally:
        conn.close()
    for lj in clip_dir.glob("layout.json"):
        lj.unlink()


def test_vision_cache_skips_recut_on_second_run(tmp_path):
    from clipper.stages.layout import _MANIFEST_NAME

    cfg, job_dir, plan = _vision_setup(tmp_path)
    vision = _CountingVision()
    _run_layout(cfg, vision)
    assert vision.calls == 1
    clip_dir = job_dir / "clips" / plan.clip_id
    manifest = json.loads((clip_dir / _MANIFEST_NAME).read_text())
    assert manifest["clip_id"] == plan.clip_id
    assert manifest["start"] == plan.start and manifest["end"] == plan.end

    # second per-clip pass, same parameters → NO re-cut (cache hit)
    _reset_layout_stage(cfg, job_dir, clip_dir)
    _run_layout(cfg, vision, clip_id=plan.clip_id)
    assert vision.calls == 1

    # changed window → re-cut + fresh manifest
    plans = json.loads((job_dir / "clip_plans.json").read_text())
    plans["plans"][0]["start"] = 12.0
    (job_dir / "clip_plans.json").write_text(json.dumps(plans, indent=2))
    _reset_layout_stage(cfg, job_dir, clip_dir)
    _run_layout(cfg, vision, clip_id=plan.clip_id)
    assert vision.calls == 2
    manifest2 = json.loads((clip_dir / _MANIFEST_NAME).read_text())
    assert manifest2["start"] == 12.0


def test_vision_cache_corrupt_manifest_recuts(tmp_path):
    from clipper.stages.layout import _MANIFEST_NAME

    cfg, job_dir, plan = _vision_setup(tmp_path)
    vision = _CountingVision()
    _run_layout(cfg, vision)
    clip_dir = job_dir / "clips" / plan.clip_id
    (clip_dir / _MANIFEST_NAME).write_text("{corrupt")
    _reset_layout_stage(cfg, job_dir, clip_dir)
    _run_layout(cfg, vision, clip_id=plan.clip_id)
    assert vision.calls == 2


# ---------------------------------------------------------------------------
# Ingest error fan-out — only the failing sub-stage is marked failed
# ---------------------------------------------------------------------------

class _ProxyFailingMedia(FixtureMediaAdapter):
    def make_proxy(self, src, dst):
        raise MediaError("simulated proxy failure")


def test_ingest_marks_only_the_failing_stage(tmp_path):
    src = tmp_path / "source.mp4"
    src.write_bytes(b"0" * 64)
    (tmp_path / "data").mkdir()
    cfg = Config(paths=PathsConfig(data_dir=str(tmp_path / "data")))
    conn = Database(cfg).get_connection()
    try:
        with pytest.raises(StageError):
            run_ingest(
                source=str(src), client="c", niche="n",
                cfg=cfg, conn=conn, media=_ProxyFailingMedia(),
            )
        rows = dict(conn.execute(
            "SELECT name, state FROM stages WHERE job_id = ( "
            "SELECT job_id FROM stages LIMIT 1)"
        ))
    finally:
        conn.close()
    # ingest + probe completed; ONLY proxy failed; audio untouched
    assert rows.get("ingest") == "completed"
    assert rows.get("probe") == "completed"
    assert rows.get("proxy") == "failed"
    assert "audio" not in rows
