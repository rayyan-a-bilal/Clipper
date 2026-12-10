"""P2 (pipeline-speed-2026-12-10) — clip-parallel layout stage.

CPU-only (FixtureVisionAdapter + fixture detectors + injected frame
readers; NO GPU/ffmpeg/model). Pins:

- multiple clips process CONCURRENTLY when ``faces.layout_workers >= 2``
  (barrier proof — a serial implementation deadlocks and fails);
- ``layout_workers == 1`` keeps the stage strictly serial (the barrier
  detector must NOT pass — stage fails cleanly);
- parallel output is IDENTICAL to serial output (same artifacts, same
  record order — determinism preserved);
- a failure in ONE clip fails the stage cleanly and still closes the
  detector (M6e rule);
- config default + env knob.
"""

import json
import threading

import pytest

from clipper.adapters.faces import FixtureFaceDetector
from clipper.adapters.vision import FixtureVisionAdapter
from clipper.config import Config, FacesConfig, PathsConfig
from clipper.db import Database
from clipper.models import (
    ClipPlan,
    ClipPlansArtifact,
    Layout,
    ProbeResult,
    Shot,
    ShotsArtifact,
)
from clipper.stages import StageError
from clipper.stages.layout import run_layout

JOB_ID = "job-p2"
START, END = 10.0, 12.0
N_FRAMES = 24
_FACE = {"t": 0.0, "x": 0.35, "y": 0.35, "w": 0.30, "h": 0.30, "score": 0.9}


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


def _frame_reader(n_frames: int = N_FRAMES):
    def reader(path: str, fps: float):
        return iter(("FRAME", i / fps) for i in range(n_frames))

    return reader


def _setup(tmp_path, plans: list[ClipPlan], workers: int | None = None):
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    faces = {"layout_workers": workers} if workers is not None else {}
    cfg = Config(
        paths=PathsConfig(data_dir=str(data_dir)), faces=faces,
    )
    db = Database(cfg)
    assert db.create_job(JOB_ID, "/tmp/fake-source.mp4", "client", "saas")
    job_dir = cfg.resolved_data_dir / "jobs" / JOB_ID
    job_dir.mkdir(parents=True, exist_ok=True)
    (job_dir / "probe.json").write_text(
        _probe().model_dump_json(indent=2) + "\n", encoding="utf-8",
    )
    (job_dir / "shots.json").write_text(
        ShotsArtifact(shots=[Shot(start=0.0, end=200.0)]).model_dump_json(
            indent=2
        )
        + "\n",
        encoding="utf-8",
    )
    (job_dir / "clip_plans.json").write_text(
        ClipPlansArtifact(plans=plans).model_dump_json(indent=2) + "\n",
        encoding="utf-8",
    )
    return cfg


def _run(cfg: Config, detector, reader=None, **kw) -> dict:
    if reader is None:
        reader = _frame_reader()
    conn = Database(cfg).get_connection()
    try:
        return run_layout(
            JOB_ID, cfg, conn, FixtureVisionAdapter(), detector,
            frame_reader=reader, **kw,
        )
    finally:
        conn.close()


class _BarrierDetector:
    """Every detect() call must rendezvous with another thread — proof of
    true concurrency. A serial run trips the barrier timeout."""

    name_ = "barrier-detector"

    def __init__(self, parties: int = 2, timeout: float = 10.0):
        self._barrier = threading.Barrier(parties, timeout=timeout)
        self.close_calls = 0

    def detect(self, frame, t):
        self._barrier.wait()
        return FixtureFaceDetector().detect(frame, t)

    def name(self) -> str:
        return self.name_

    def close(self) -> None:
        self.close_calls += 1


def _three_plans():
    return [
        _plan(f"{JOB_ID}-clip01", 10.0, 12.0),
        _plan(f"{JOB_ID}-clip02", 20.0, 22.0),
        _plan(f"{JOB_ID}-clip03", 30.0, 32.0),
    ]


# --- the knob ---------------------------------------------------------------

def test_layout_workers_defaults_to_2():
    assert FacesConfig().layout_workers == 2


def test_layout_workers_env_override(monkeypatch):
    # repo convention: FacesConfig fields map to CLIPPER_<FIELD> (the
    # env_prefix is CLIPPER_, not CLIPPER_FACES_).
    monkeypatch.setenv("CLIPPER_LAYOUT_WORKERS", "3")
    assert FacesConfig().layout_workers == 3


# --- concurrency proof -------------------------------------------------------

def test_clips_run_concurrently_with_two_workers(tmp_path):
    # TWO clips + TWO workers: every detect() call has a partner, so the
    # barrier only completes if the two clips truly run at the same time.
    plans = _three_plans()[:2]
    cfg = _setup(tmp_path, plans, workers=2)
    det = _BarrierDetector(parties=2)
    summary = _run(cfg, det)
    assert summary["skipped"] is False
    assert [r["clip_id"] for r in summary["clips"]] == [
        f"{JOB_ID}-clip01", f"{JOB_ID}-clip02",
    ]
    assert det.close_calls == 1


def test_one_worker_stays_serial(tmp_path):
    """With workers=1 the barrier detector must NOT rendezvous — the
    stage fails cleanly (BrokenBarrierError wrapped in StageError)."""
    cfg = _setup(tmp_path, _three_plans(), workers=1)
    det = _BarrierDetector(parties=2, timeout=2.0)
    with pytest.raises(StageError):
        _run(cfg, det)
    assert det.close_calls == 1


# --- determinism: parallel == serial ----------------------------------------

def test_parallel_output_identical_to_serial(tmp_path):
    plans = _three_plans()
    cfg_par = _setup(tmp_path / "par", plans, workers=3)
    cfg_ser = _setup(tmp_path / "ser", plans, workers=1)
    # _setup uses tmp_path/"data"; make the parallel variant distinct
    sum_par = _run(cfg_par, FixtureFaceDetector())
    sum_ser = _run(cfg_ser, FixtureFaceDetector())
    assert sum_par["clips"] == sum_ser["clips"] or all(
        {k: v for k, v in a.items() if k != "elapsed_seconds"}
        == {k: v for k, v in b.items() if k != "elapsed_seconds"}
        for a, b in zip(sum_par["clips"], sum_ser["clips"], strict=True)
    )
    for clip in (p.clip_id for p in plans):
        a = json.loads(
            (cfg_par.resolved_data_dir / "jobs" / JOB_ID / "clips" / clip
             / "layout.json").read_text()
        )
        b = json.loads(
            (cfg_ser.resolved_data_dir / "jobs" / JOB_ID / "clips" / clip
             / "layout.json").read_text()
        )
        assert a == b, f"{clip}: parallel layout.json != serial"


# --- failure semantics -------------------------------------------------------

class _ExplodingOnClip02:
    def __init__(self):
        self.close_calls = 0

    def detect(self, frame, t):
        raise RuntimeError("detector blew up")

    def name(self) -> str:
        return "exploding"

    def close(self) -> None:
        self.close_calls += 1


def test_clip_failure_fails_stage_and_closes_detector(tmp_path):
    cfg = _setup(tmp_path, _three_plans(), workers=2)

    def reader(path: str, fps: float):
        if "clip02" in path:
            raise RuntimeError("decode exploded on clip02")
        return iter(("FRAME", i / fps) for i in range(N_FRAMES))

    class _CountingFixture:
        def __init__(self):
            self.close_calls = 0
            self._d = FixtureFaceDetector()

        def detect(self, frame, t):
            return self._d.detect(frame, t)

        def name(self):
            return self._d.name()

        def close(self):
            self.close_calls += 1

    det = _CountingFixture()
    with pytest.raises(StageError):
        _run(cfg, det, reader=reader)
    assert det.close_calls == 1
    conn = Database(cfg).get_connection()
    try:
        row = conn.execute(
            "SELECT state, error FROM stages WHERE job_id = ? AND name = ?",
            (JOB_ID, "layout"),
        ).fetchone()
    finally:
        conn.close()
    assert row is not None and row[0] == "failed"
    assert "clip02" in (row[1] or "")
