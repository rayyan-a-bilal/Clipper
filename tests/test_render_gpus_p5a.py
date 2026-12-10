"""Post-deploy lane P5a (2026-12-10) — render spreads across GPUs.

User direction after the P1-P4 deploy: "we can probably use all 3 GPUs
for the service when they are free ... multiple videos or pipelines even
running on a specific GPU, despite older architecture."

Capability matrix PROVEN on this box 2026-12-10 (see the card):
- NVENC h264 ENCODE works on GPU0 AND both P100s (testsrc → h264_nvenc,
  exit 0 on all three; NVDEC decode too) — render is NOT cc-6.0-bound.
- ORT 1.32 CUDA EP and ctranslate2 both REJECT the P100s (cc 6.0) —
  layout and ASR stay on GPU0. Only render moves.

This lane: ``render.gpu_indices`` (env CLIPPER_RENDER_GPU_INDICES, comma
separated, default "0") + the stage assigns each parallel render task to
``indices[i % len]`` via the adapter's optional ``set_gpu(index)``
(thread-local CUDA_VISIBLE_DEVICES for the ffmpeg subprocess ONLY — never
os.environ mutation, which would race across worker threads).

Blast radius notes: the RenderAdapter PROTOCOL is untouched (set_gpu is
optional; the stage guards with hasattr), FixtureRenderAdapter and every
injected fake keep working, and the default "0" reproduces today's
behaviour exactly (env inherited from the service).
"""

import threading

from clipper.adapters import render as render_adapter_mod
from clipper.adapters.render import FFmpegRenderAdapter
from clipper.config import Config, PathsConfig

# ------------------------------------------------------------- config knob ---


def test_default_gpu_indices_uses_every_gpu():
    # P5b (multigpu-2026-12-10): default flipped "0" → "0,1,2" — NVENC/
    # NVDEC proven on all three GPUs (card §1), and the box must spread
    # renders without any env management.
    cfg = Config()
    assert cfg.render.gpu_indices == "0,1,2"


def test_gpu_indices_env_knob():
    cfg = Config(render={"gpu_indices": "0,1,2"})
    assert cfg.render.gpu_indices == "0,1,2"


# ------------------------------------------------------- adapter env layer ---


def _capture_run(monkeypatch):
    calls: list[dict] = []

    def fake_run(cmd, **kwargs):
        calls.append({"cmd": cmd, "env": kwargs.get("env")})

        class _P:
            returncode = 0
            stdout = b""
            stderr = b""

        return _P()

    monkeypatch.setattr(render_adapter_mod.subprocess, "run", fake_run)
    return calls


def test_run_ffmpeg_inherits_env_without_pin(monkeypatch):
    calls = _capture_run(monkeypatch)
    adapter = FFmpegRenderAdapter()
    adapter._run_ffmpeg(["ffmpeg", "-version"])
    assert calls[0]["env"] is None  # service env untouched — today's behaviour


def test_run_ffmpeg_pins_cuda_visible_devices(monkeypatch):
    calls = _capture_run(monkeypatch)
    adapter = FFmpegRenderAdapter(gpu_index=2)
    adapter._run_ffmpeg(["ffmpeg", "-version"])
    assert calls[0]["env"]["CUDA_VISIBLE_DEVICES"] == "2"


def test_set_gpu_is_thread_local(monkeypatch):
    calls = _capture_run(monkeypatch)
    adapter = FFmpegRenderAdapter(gpu_index=0)
    seen: list[str | None] = []

    def worker():
        adapter.set_gpu(1)
        adapter._run_ffmpeg(["ffmpeg", "-version"])
        seen.append(calls[-1]["env"]["CUDA_VISIBLE_DEVICES"])

    t = threading.Thread(target=worker)
    t.start()
    t.join()
    assert seen == ["1"]
    # the main thread NEVER saw index 1 — no os.environ-style race
    adapter._run_ffmpeg(["ffmpeg", "-version"])
    assert calls[-1]["env"]["CUDA_VISIBLE_DEVICES"] == "0"


# -------------------------------------------------------- stage assignment ---

import json  # noqa: E402

from clipper.db import Database  # noqa: E402
from clipper.models import (  # noqa: E402
    ClipPlan,
    ClipPlansArtifact,
    GpuInfo,
    GpuSnapshot,
    Layout,
    ProbeResult,
    Word,
    WordsArtifact,
)
from clipper.stages import render as render_mod  # noqa: E402
from clipper.stages.render import run_render  # noqa: E402

JOB_ID = "job-p5a"


def _snap_free(free_mib: float) -> GpuSnapshot:
    return GpuSnapshot(
        schema_version=1, taken_at="t",
        gpus=[GpuInfo(index=0, uuid="g0", name="gpu",
                      mem_total_mib=8192.0,
                      mem_used_mib=8192.0 - free_mib)],
    )


class _GpuRecordingRender:
    """Records which GPU each clip's work ran on (set_gpu is thread-local,
    the same thread that runs _process_clip)."""

    def __init__(self):
        self._impl = __import__(
            "clipper.adapters.render", fromlist=["FixtureRenderAdapter"]
        ).FixtureRenderAdapter()
        self._local = threading.local()
        self.assignments: dict[str, int] = {}

    def set_gpu(self, index: int) -> None:
        self._local.index = index

    def _note(self, clip_id_hint=None):
        idx = getattr(self._local, "index", None)
        return idx

    def render_mezzanine(self, source, plan, layout, dst, cfg,
                         native_fps=None, tracks=None):
        self.assignments[plan.clip_id] = self._note()
        return self._impl.render_mezzanine(
            source, plan, layout, dst, cfg,
            native_fps=native_fps, tracks=tracks)

    def extract_audio(self, source, start_s, end_s, dst):
        return self._impl.extract_audio(source, start_s, end_s, dst)

    def compose_final(self, mezzanine, audio, ass_path, dst, cfg):
        return self._impl.compose_final(mezzanine, audio, ass_path, dst, cfg)

    def make_thumbnail(self, final, dst):
        return self._impl.make_thumbnail(final, dst)


def _setup(tmp_path, n_clips: int, gpu_indices: str = "0"):
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True)
    cfg = Config(
        paths=PathsConfig(data_dir=str(data_dir)),
        render={"render_workers": 0, "gpu_indices": gpu_indices},
    )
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
            "schema_version": 1, "clip_id": p.clip_id,
            "layout": "center_crop", "source_width": 1920,
            "source_height": 1080, "native_fps": 30.0,
            "face_track_count": 0, "detector": "fixture",
            "layout_source": "auto",
            "tracks": [{"role": "main", "keys": keys}],
        }))
    return cfg, plans


def test_auto_workers_spread_across_three_gpus(tmp_path, monkeypatch):
    monkeypatch.setattr(render_mod, "_probe_gpu_snapshot",
                        lambda: _snap_free(7900.0))
    monkeypatch.setattr(render_mod.os, "cpu_count", lambda: 6)
    cfg, _ = _setup(tmp_path, 3, gpu_indices="0,1,2")
    render = _GpuRecordingRender()
    conn = Database(cfg).get_connection()
    try:
        out = run_render(JOB_ID, cfg, conn, render)
    finally:
        conn.close()
    assert len(out["clips"]) == 3
    # 3 auto workers × 3 configured GPUs → every GPU used exactly once
    assert sorted(render.assignments.values()) == [0, 1, 2]


def test_single_gpu_config_pins_everything_to_zero(tmp_path, monkeypatch):
    monkeypatch.setattr(render_mod, "_probe_gpu_snapshot",
                        lambda: _snap_free(7900.0))
    monkeypatch.setattr(render_mod.os, "cpu_count", lambda: 6)
    cfg, _ = _setup(tmp_path, 3, gpu_indices="0")
    render = _GpuRecordingRender()
    conn = Database(cfg).get_connection()
    try:
        run_render(JOB_ID, cfg, conn, render)
    finally:
        conn.close()
    assert set(render.assignments.values()) == {0}


def test_adapters_without_set_gpu_still_work(tmp_path, monkeypatch):
    """The protocol is unchanged — a fake WITHOUT set_gpu must not break
    the parallel path (hasattr guard)."""
    monkeypatch.setattr(render_mod, "_probe_gpu_snapshot",
                        lambda: _snap_free(7900.0))
    monkeypatch.setattr(render_mod.os, "cpu_count", lambda: 6)
    from clipper.adapters.render import FixtureRenderAdapter
    cfg, _ = _setup(tmp_path, 2, gpu_indices="0,1")
    conn = Database(cfg).get_connection()
    try:
        out = run_render(JOB_ID, cfg, conn, FixtureRenderAdapter())
    finally:
        conn.close()
    assert len(out["clips"]) == 2
