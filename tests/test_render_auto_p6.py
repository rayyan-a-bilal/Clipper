"""Post-deploy lane P6 (2026-12-10) — render workers that strain the GPU
only when there IS headroom.

User ask after the P1–P4 deploy: "there was still headroom on the GPU ...
each ffmpeg process took about 200-400mb of memory and usage didn't spike
all the way ... we can also increase how much we strain gpu0 since it will
be free during actual testing."

New semantics: ``render.render_workers = 0`` means AUTO — the stage probes
GPU0 free VRAM through the existing GPU adapter and decides:

    workers = min(VRAM headroom / 450 MiB, cpu cores / 2, 4)

(450 MiB/worker: the user's measured 200-400; cores/2: the P3 measurement
showed two ffmpegs saturating ~300% CPU on this 6-core box). Unknown
telemetry (driver error / None fields) keeps the safe default of 2 —
the value P3 shipped and measured. Explicit 1/2/3/4 stays exactly as
before; nothing about the serial or fixed paths changes.

CPU-only: the probe is injected/faked; no nvidia-smi, no ffmpeg.
"""

import json
import threading

from clipper.adapters.render import FixtureRenderAdapter
from clipper.config import Config, PathsConfig
from clipper.db import Database
from clipper.gpumon import auto_render_workers
from clipper.models import (
    ClipPlan,
    ClipPlansArtifact,
    GpuInfo,
    GpuSnapshot,
    Layout,
    ProbeResult,
    Word,
    WordsArtifact,
)
from clipper.stages import render as render_mod
from clipper.stages.render import resolve_render_workers, run_render

JOB_ID = "job-p6"


# ------------------------------------------------------------ pure function --


def test_auto_cpu_bound_on_this_box():
    # GPU0 free (7.9 GB) but 6 cores → CPU budget wins: 3.
    assert auto_render_workers(7900.0, 6) == 3


def test_auto_vram_bound_when_occupied():
    # strata-style occupancy: ~1.1 GB free → 2 workers (the P3 value).
    assert auto_render_workers(1100.0, 6) == 2


def test_auto_single_worker_when_nearly_full():
    assert auto_render_workers(600.0, 6) == 1


def test_auto_clamped_by_max():
    assert auto_render_workers(100_000.0, 64, max_workers=4) == 4


def test_auto_unknown_headroom_is_the_safe_default():
    assert auto_render_workers(None, 6) == 2


# ------------------------------------------------------ snapshot → decision --


def _snap(free_mib=None, total=8192.0, used=292.0, error=None):
    gpu = GpuInfo(
        index=0, uuid="GPU-test", name="NVIDIA GeForce RTX 2080 SUPER",
        mem_total_mib=total,
        mem_used_mib=None if free_mib is None else total - free_mib,
    )
    return GpuSnapshot(schema_version=1, taken_at="2026-12-10T00:00:00Z",
                       gpus=[gpu], error=error)


def test_resolve_reads_gpu0_headroom(monkeypatch):
    monkeypatch.setattr(render_mod.os, "cpu_count", lambda: 6)
    cfg = Config(render={"render_workers": 0})
    # GPU0 has 1.1 GB free (GPU1 is huge — must NOT be consulted).
    snap = GpuSnapshot(
        schema_version=1, taken_at="t",
        gpus=[
            GpuInfo(index=0, uuid="g0", name="gpu", mem_total_mib=8192.0,
                    mem_used_mib=7100.0),
            GpuInfo(index=1, uuid="g1", name="gpu", mem_total_mib=16384.0,
                    mem_used_mib=100.0),
        ],
    )
    assert resolve_render_workers(cfg, gpu_snapshot=snap) == 2


def test_resolve_driver_error_keeps_safe_default(monkeypatch):
    monkeypatch.setattr(render_mod.os, "cpu_count", lambda: 6)
    cfg = Config(render={"render_workers": 0})
    snap = _snap(error="nvidia-smi failed")
    assert resolve_render_workers(cfg, gpu_snapshot=snap) == 2


def test_resolve_explicit_worker_count_ignores_the_probe(monkeypatch):
    monkeypatch.setattr(render_mod.os, "cpu_count", lambda: 6)
    cfg = Config(render={"render_workers": 1})
    assert resolve_render_workers(
        cfg, gpu_snapshot=_snap(free_mib=8000.0)) == 1
    cfg2 = Config(render={"render_workers": 4})
    assert resolve_render_workers(
        cfg2, gpu_snapshot=_snap(free_mib=100.0)) == 4


def test_resolve_default_config_is_auto(monkeypatch):
    # P5b (multigpu-2026-12-10): the DEFAULT config flipped to
    # render_workers=0 (AUTO) — the probe decides; 6 cores + 8000 MiB
    # free → min(8000//450, 6//2, 4) = 3. Unknown telemetry still falls
    # back to 2 (the P3 measured safe value).
    monkeypatch.setattr(render_mod.os, "cpu_count", lambda: 6)
    assert resolve_render_workers(Config(),
                                  gpu_snapshot=_snap(free_mib=8000.0)) == 3
    assert resolve_render_workers(Config(),
                                  gpu_snapshot=_snap(error="nvidia-smi gone")) == 2


def test_resolve_auto_probes_when_no_snapshot_injected(monkeypatch):
    calls = []

    def fake_probe():
        calls.append(1)
        return _snap(free_mib=7900.0)

    monkeypatch.setattr(render_mod, "_probe_gpu_snapshot", fake_probe)
    monkeypatch.setattr(render_mod.os, "cpu_count", lambda: 6)
    cfg = Config(render={"render_workers": 0})
    assert resolve_render_workers(cfg) == 3
    assert len(calls) == 1


# ------------------------------------------------------- end-to-end wiring ---


class _BarrierRender:
    """Rendezvous proof that N clips are truly in flight."""

    def __init__(self, parties: int, timeout: float = 10.0):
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


def _setup(tmp_path, n_clips: int):
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True)
    cfg = Config(paths=PathsConfig(data_dir=str(data_dir)),
                 render={"render_workers": 0})
    db = Database(cfg)
    assert db.create_job(JOB_ID, "/tmp/fake.mp4", "c", "n")
    job_dir = cfg.resolved_data_dir / "jobs" / JOB_ID
    job_dir.mkdir(parents=True)
    (job_dir / "probe.json").write_text(
        ProbeResult(duration_s=60.0, width=1920, height=1080, fps=30.0,
                    vcodec="h264", acodec="aac", has_audio=True,
                    size_bytes=1000).model_dump_json())
    (job_dir / "words.json").write_text(
        WordsArtifact(schema_version=1, words=[
            Word(start=10.0, end=10.5, text="hi", prob=0.9)]
        ).model_dump_json())
    plans = [
        ClipPlan(clip_id=f"{JOB_ID}-clip{i:02d}", job_id=JOB_ID,
                 start=10.0 + i * 10, end=14.0 + i * 10,
                 layout=Layout.center_crop, crop_path=[],
                 weighted_score=8.0, title=f"c{i}", hook_overlay="",
                 description="", hashtags=[], status="pending_qc")
        for i in range(n_clips)
    ]
    (job_dir / "clip_plans.json").write_text(
        ClipPlansArtifact(plans=plans).model_dump_json())
    keys = [{"t": round(i * 0.1, 3), "x": 657, "y": 0, "w": 606, "h": 1080}
            for i in range(25)]
    for p in plans:
        cd = job_dir / "clips" / p.clip_id
        cd.mkdir(parents=True)
        (cd / "layout.json").write_text(json.dumps({
            "schema_version": 1,
            "clip_id": p.clip_id,
            "layout": "center_crop",
            "source_width": 1920,
            "source_height": 1080,
            "native_fps": 30.0,
            "face_track_count": 0,
            "detector": "fixture-face-detector",
            "layout_source": "auto",
            "tracks": [{"role": "main", "keys": keys}],
        }))
    return cfg, plans


def test_auto_mode_actually_launches_three_workers(tmp_path, monkeypatch):
    """6 cores + free GPU0 → 3 workers → a 3-party barrier MUST pass.
    If resolve returned 2 the third task would block and fail."""
    monkeypatch.setattr(render_mod, "_probe_gpu_snapshot",
                        lambda: _snap(free_mib=7900.0))
    monkeypatch.setattr(render_mod.os, "cpu_count", lambda: 6)
    cfg, plans = _setup(tmp_path, 3)
    conn = Database(cfg).get_connection()
    try:
        out = run_render(JOB_ID, cfg, conn, _BarrierRender(parties=3))
    finally:
        conn.close()
    assert len(out["clips"]) == 3
