"""Pipeline-speed P4 (2026-12-10) — the SILENT CPU fallback becomes loud.

Card: docs/spec/cards/pipeline-speed-2026-12-10.md §P4.

Measured on the box (2026-12-10): when GPU0 is full, faster-whisper's
cuda attempts raise OutOfMemoryError inside the adapter's attempt loop and
the job silently runs int8 on CPU — 4-7x slower than the fp16 GPU path
(job 269d71c4: 351 s). Nobody noticed for a week; the dashboard showed
nothing. This lane pins:

- the adapter RECORDS which attempt actually served the load
  (`last_load_note`, None when the first/GPU attempt succeeds);
- run_transcribe mirrors it into `<job>/asr_note.txt` (tiny, poll-cheap);
- the job head surfaces the note as a warn line — and shows nothing when
  there is no note (the common case).
"""

import sys
import types

import pytest
from fastapi.testclient import TestClient

from clipper.adapters.asr import FasterWhisperASR
from clipper.config import Config, PathsConfig
from clipper.db import Database
from clipper.stages.transcribe import run_transcribe
from clipper.web.app import create_app

JOB = "job-p4-a"

HTML_ACCEPT = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)


# ------------------------------------------------------------- adapter -------


class _StubModel:
    pass


def _fake_faster_whisper(monkeypatch, fail_devices):
    """Install a fake faster_whisper whose WhisperModel raises for the
    listed device names and succeeds for the rest."""
    calls: list[str] = []
    module = types.ModuleType("faster_whisper")

    class WhisperModel:
        def __init__(self, *args, **kwargs):
            device = kwargs.get("device", "cpu")
            compute_type = kwargs.get("compute_type")
            calls.append(f"{device}/{compute_type}")
            if device in fail_devices:
                raise RuntimeError("CUDA failed with error out of memory")
            self.device = device

    module.WhisperModel = WhisperModel
    monkeypatch.setitem(sys.modules, "faster_whisper", module)
    return calls


def test_adapter_records_note_when_gpu_attempts_fail(monkeypatch):
    calls = _fake_faster_whisper(monkeypatch, {"cuda"})
    cfg = Config()
    asr = FasterWhisperASR(cfg)
    assert asr.last_load_note is None
    asr._load_model()
    assert calls[0].startswith("cuda/")  # auto mode tried the GPU first
    assert asr.last_load_note is not None
    assert "CPU" in asr.last_load_note
    assert "out of memory" in asr.last_load_note.lower()
    asr.close()


def test_adapter_note_stays_none_when_gpu_succeeds(monkeypatch):
    _fake_faster_whisper(monkeypatch, set())
    asr = FasterWhisperASR(Config())
    asr._load_model()
    assert asr.last_load_note is None
    asr.close()


def test_explicit_cpu_is_not_a_warning(monkeypatch):
    _fake_faster_whisper(monkeypatch, {"cuda"})
    cfg = Config(asr={"device": "cpu"})
    asr = FasterWhisperASR(cfg)
    asr._load_model()
    # cpu is the DECLARED device, not a fallback — no note.
    assert asr.last_load_note is None
    asr.close()


# --------------------------------------------------------------- stage -------


class _NoteASR:
    def __init__(self, note):
        self.last_load_note = note

    def transcribe(self, wav_path, **kwargs):
        return []

    def close(self):
        pass


def _transcribe_setup(tmp_path, job_id=JOB):
    data = tmp_path / "data"
    job_dir = data / "jobs" / job_id
    job_dir.mkdir(parents=True)
    cfg = Config(paths=PathsConfig(data_dir=str(data)))
    Database(cfg).create_job(job_id, "/tmp/x.mp4", "client", "niche")
    (job_dir / "audio.wav").write_bytes(b"RIFF....WAVE")
    return cfg, job_dir


def test_stage_writes_note_when_fallback_happened(tmp_path):
    cfg, job_dir = _transcribe_setup(tmp_path)
    ok = run_transcribe(JOB, cfg, asr=_NoteASR("ASR ran on CPU int8 — "
                                               "GPU attempts failed first"))
    assert ok is True
    note = (job_dir / "asr_note.txt").read_text()
    assert "CPU" in note


def test_stage_writes_no_note_on_the_happy_path(tmp_path):
    cfg, job_dir = _transcribe_setup(tmp_path)
    assert run_transcribe(JOB, cfg, asr=_NoteASR(None)) is True
    assert not (job_dir / "asr_note.txt").exists()


def test_stage_removes_a_stale_note_on_rerun(tmp_path):
    # A rerun that succeeds on the GPU must CLEAR an old fallback note.
    cfg, job_dir = _transcribe_setup(tmp_path)
    (job_dir / "asr_note.txt").write_text("stale note from last run")
    assert run_transcribe(JOB, cfg, asr=_NoteASR(None)) is True
    assert not (job_dir / "asr_note.txt").exists()


# ----------------------------------------------------------------- web -------


@pytest.fixture
def app(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    cfg = Config(paths=PathsConfig(data_dir=str(data)))
    application = create_app(cfg, assets_dir=tmp_path / "no-assets")
    Database(cfg).create_job(JOB, "/tmp/p4.mp4", "client", "niche")
    job_dir = data / "jobs" / JOB
    job_dir.mkdir(parents=True)
    return application


def _note_path(app):
    import pathlib
    return (pathlib.Path(app.state.cfg.paths.data_dir)
            / "jobs" / JOB / "asr_note.txt")


def test_job_head_surfaces_the_note(app):
    _note_path(app).write_text(
        "ASR ran on CPU int8 — GPU attempts failed first (out of memory)"
    )
    client = TestClient(app)
    r = client.get(f"/jobs/{JOB}", headers=HTML_ACCEPT)
    assert r.status_code == 200
    assert "asrnote" in r.text
    assert "CPU" in r.text


def test_job_head_silent_without_note(app):
    client = TestClient(app)
    r = client.get(f"/jobs/{JOB}", headers=HTML_ACCEPT)
    assert r.status_code == 200
    assert "asrnote" not in r.text


def test_partial_head_carries_the_note_too(app):
    _note_path(app).write_text("ASR ran on CPU int8")
    client = TestClient(app)
    r = client.get(f"/partials/jobdetail/{JOB}", headers={**HTML_ACCEPT,
                                                          "HX-Request": "true"})
    assert r.status_code == 200
    assert "CPU" in r.text
