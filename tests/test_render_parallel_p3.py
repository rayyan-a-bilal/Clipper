"""P3 (pipeline-speed-2026-12-10) — clip-parallel render stage.

CPU-only (FixtureRenderAdapter + temp DB; NO GPU/ffmpeg/fonts). Pins:

- clips render CONCURRENTLY with ``render.render_workers >= 2``
  (barrier proof — serial deadlocks and fails);
- ``render_workers == 1`` stays strictly serial (barrier must NOT pass);
- parallel output is IDENTICAL to serial (render.json + captions.ass
  byte-comparable; record order preserved);
- one clip's failure fails the stage cleanly;
- config default + env knob.
"""

import json
import threading

import pytest

from clipper.adapters.render import FixtureRenderAdapter
from clipper.config import Config, PathsConfig, RenderConfig
from clipper.db import Database
from clipper.models import (
    ClipPlan,
    ClipPlansArtifact,
    CropKey,
    Layout,
    ProbeResult,
    Word,
    WordsArtifact,
)
from clipper.stages import StageError
from clipper.stages.render import run_render

JOB_ID = "job-p3"
START, END = 10.0, 14.0


def _probe() -> ProbeResult:
    return ProbeResult(
        duration_s=200.0, width=1920, height=1080, fps=30.0,
        vcodec="h264", acodec="aac", has_audio=True, size_bytes=1000,
        schema_version=1,
    )


def _plan(clip_id: str, start: float, end: float) -> ClipPlan:
    return ClipPlan(
        clip_id=clip_id,
        job_id=JOB_ID,
        start=start,
        end=end,
        layout=Layout.center_crop,
        crop_path=[],
        weighted_score=8.5,
        title="Title",
        hook_overlay="Hook",
        description="Desc",
        hashtags=[],
        status="pending_qc",
    )


def _words_artifact() -> WordsArtifact:
    return WordsArtifact(
        schema_version=1,
        words=[Word(start=9.5, end=13.0, text="hello world", prob=0.9)],
    )


def _layout_artifact(clip_id: str) -> dict:
    keys = [
        CropKey(t=round(i * 0.1, 3), x=657, y=0, w=606, h=1080)
        for i in range(25)
    ]
    return {
        "schema_version": 1,
        "clip_id": clip_id,
        "layout": "center_crop",
        "source_width": 1920,
        "source_height": 1080,
        "native_fps": 30.0,
        "face_track_count": 0,
        "detector": "fixture-face-detector",
        "layout_source": "auto",
        "tracks": [{"role": "main", "keys": [k.model_dump() for k in keys]}],
    }


def _setup(tmp_path, plans: list[ClipPlan], workers: int | None = None):
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    render = {"render_workers": workers} if workers is not None else {}
    cfg = Config(
        paths=PathsConfig(data_dir=str(data_dir)), render=render,
    )
    db = Database(cfg)
    assert db.create_job(JOB_ID, "/tmp/fake-source.mp4", "client", "saas")
    job_dir = cfg.resolved_data_dir / "jobs" / JOB_ID
    job_dir.mkdir(parents=True, exist_ok=True)
    (job_dir / "probe.json").write_text(
        _probe().model_dump_json(indent=2) + "\n", encoding="utf-8",
    )
    (job_dir / "words.json").write_text(
        _words_artifact().model_dump_json(indent=2) + "\n",
        encoding="utf-8",
    )
    (job_dir / "clip_plans.json").write_text(
        ClipPlansArtifact(plans=plans).model_dump_json(indent=2) + "\n",
        encoding="utf-8",
    )
    for p in plans:
        clip_dir = job_dir / "clips" / p.clip_id
        clip_dir.mkdir(parents=True, exist_ok=True)
        (clip_dir / "layout.json").write_text(
            json.dumps(_layout_artifact(p.clip_id), indent=2) + "\n",
            encoding="utf-8",
        )
    return cfg


def _run(cfg: Config, render=None, **kw) -> dict:
    if render is None:
        render = FixtureRenderAdapter()
    conn = Database(cfg).get_connection()
    try:
        return run_render(JOB_ID, cfg, conn, render, **kw)
    finally:
        conn.close()


class _BarrierRender:
    """compose_final() must rendezvous with another thread — proof that
    two clips are in flight at the same time. Fixture does the work."""

    def __init__(self, parties: int = 2, timeout: float = 10.0):
        self._barrier = threading.Barrier(parties, timeout=timeout)
        self._impl = FixtureRenderAdapter()

    def render_mezzanine(self, source, plan, layout, dst, cfg,
                         native_fps=None, tracks=None):
        return self._impl.render_mezzanine(
            source, plan, layout, dst, cfg,
            native_fps=native_fps, tracks=tracks)

    def extract_audio(self, source, start_s, end_s, dst):
        return self._impl.extract_audio(source, start_s, end_s, dst)

    def compose_final(self, mezzanine, audio, ass_path, dst, cfg):
        self._barrier.wait()
        return self._impl.compose_final(mezzanine, audio, ass_path, dst, cfg)

    def make_thumbnail(self, final, dst):
        return self._impl.make_thumbnail(final, dst)


class _ExplodingOnClip02:
    def __init__(self):
        self._impl = FixtureRenderAdapter()

    def render_mezzanine(self, source, plan, layout, dst, cfg,
                         native_fps=None, tracks=None):
        return self._impl.render_mezzanine(
            source, plan, layout, dst, cfg,
            native_fps=native_fps, tracks=tracks)

    def extract_audio(self, source, start_s, end_s, dst):
        return self._impl.extract_audio(source, start_s, end_s, dst)

    def compose_final(self, mezzanine, audio, ass_path, dst, cfg):
        if "clip02" in dst:
            raise RuntimeError("nvenc exploded on clip02")
        return self._impl.compose_final(mezzanine, audio, ass_path, dst, cfg)

    def make_thumbnail(self, final, dst):
        return self._impl.make_thumbnail(final, dst)


def _two_plans():
    return [
        _plan(f"{JOB_ID}-clip01", 10.0, 14.0),
        _plan(f"{JOB_ID}-clip02", 20.0, 24.0),
    ]


# --- the knob ---------------------------------------------------------------

def test_render_workers_defaults_to_auto_0():
    # P5b (multigpu-2026-12-10): the DEFAULT flipped 2 → 0 (AUTO) so the
    # box needs no env management; 0 resolves through P6's probe and
    # falls back to 2 (the P3 measured value) without telemetry.
    assert RenderConfig().render_workers == 0


def test_render_workers_env_override(monkeypatch):
    monkeypatch.setenv("CLIPPER_RENDER_WORKERS", "3")
    assert RenderConfig().render_workers == 3


# --- concurrency proof -------------------------------------------------------

def test_clips_render_concurrently_with_two_workers(tmp_path):
    cfg = _setup(tmp_path, _two_plans(), workers=2)
    summary = _run(cfg, _BarrierRender(parties=2))
    assert summary["skipped"] is False
    assert [r["clip_id"] for r in summary["clips"]] == [
        f"{JOB_ID}-clip01", f"{JOB_ID}-clip02",
    ]


def test_one_worker_stays_serial(tmp_path):
    cfg = _setup(tmp_path, _two_plans(), workers=1)
    with pytest.raises(StageError):
        _run(cfg, _BarrierRender(parties=2, timeout=2.0))


# --- determinism: parallel == serial ----------------------------------------

def test_parallel_output_identical_to_serial(tmp_path):
    plans = _two_plans()
    cfg_par = _setup(tmp_path / "par", plans, workers=2)
    cfg_ser = _setup(tmp_path / "ser", plans, workers=1)
    sum_par = _run(cfg_par)
    sum_ser = _run(cfg_ser)

    def strip(records):
        # elapsed timing + absolute paths differ BY DESIGN (different
        # tmp roots); everything else must match exactly.
        return [
            {k: v for k, v in r.items()
             if k not in ("elapsed_seconds", "final_path")}
            for r in records
        ]

    assert strip(sum_par["clips"]) == strip(sum_ser["clips"])
    for p in plans:
        clip = cfg_par.resolved_data_dir / "jobs" / JOB_ID / "clips" / p.clip_id
        other = cfg_ser.resolved_data_dir / "jobs" / JOB_ID / "clips" / p.clip_id
        # captions.ass: byte-identical.
        assert (clip / "captions.ass").read_bytes() == \
            (other / "captions.ass").read_bytes(), f"{p.clip_id}: ass differs"
        # render.json: identical except absolute paths (different roots)
        # and the timing field.
        a = json.loads((clip / "render.json").read_text())
        b = json.loads((other / "render.json").read_text())
        a.pop("render_seconds", None)
        b.pop("render_seconds", None)
        for key, value in list(a.items()):
            if isinstance(value, str) and value.startswith(
                str(cfg_par.resolved_data_dir)
            ):
                a[key] = value[len(str(cfg_par.resolved_data_dir)):]
        for key, value in list(b.items()):
            if isinstance(value, str) and value.startswith(
                str(cfg_ser.resolved_data_dir)
            ):
                b[key] = value[len(str(cfg_ser.resolved_data_dir)):]
        assert a == b, f"{p.clip_id}/render.json: parallel != serial"


# --- failure semantics -------------------------------------------------------

def test_clip_failure_fails_stage_cleanly(tmp_path):
    cfg = _setup(tmp_path, _two_plans(), workers=2)
    with pytest.raises(StageError):
        _run(cfg, _ExplodingOnClip02())
    conn = Database(cfg).get_connection()
    try:
        row = conn.execute(
            "SELECT state, error FROM stages WHERE job_id = ? AND name = ?",
            (JOB_ID, "render"),
        ).fetchone()
    finally:
        conn.close()
    assert row is not None and row[0] == "failed"
    assert "clip02" in (row[1] or "")
