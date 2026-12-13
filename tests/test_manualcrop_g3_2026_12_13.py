"""
G3 (manual-crop card) — render consumption (CPU only).

Covers the G3 lane per `docs/spec/cards/manual-crop-2026-12-13.md` §G3
(lane verdicts recorded BEFORE code):

- `center_crop` explicit-window static variant (D-MC-4): the tiktok
  static branch of `mezzanine_command` consumes the EFFECTIVE path's
  t=0 key when the clip resolves manual; unset -> the hardcoded
  `_CENTER_CROP_VF` byte-identically (the binding product contract);
  manual + empty crop_path -> clean MediaError naming the M6e producer;
  landscape fit_pad and the portrait45 (S4a) branch are pinned
  unchanged/flowing
- `face_track` / `face_follow`: ZERO new code — the boundary pins prove
  `crop.cmd` is byte-identical when manual is unset and carries the
  merged sendcmd lines when set (G2 lands the effective path)
- `manualcrop.clamp_notes` — the pure D-MC-5 degradation-note helper
  (edge clamps + degenerate axes noted; a clean merge returns [])
- rerender wiring: the center_crop video pass merges + the render.json
  honesty flag (`manual_crop` bool, D-MC-5) + clamp warnings logged;
  pre-G3 artifacts still validate (additive default)
- the worker first-render does NOT merge manual geometry (G3 verdict 3)
  but still records the honest flag
- REAL-ffmpeg CPU proof (skipif-guarded, NO GPU/CUDA): a red|green
  split source through the explicit-window static variant proves the
  window MOVED (average output color); the face_track sendcmd path
  consumes a merged path the same way

GPU render proof = recorded USER-SUPERVISED item (strata holds the
GPUs; per the card, NOT a blocker for these CPU pins).
"""

import logging
import shutil
import subprocess
from pathlib import Path

import pytest

import clipper.rerender as rer
from clipper.adapters.faces import FixtureFaceDetector
from clipper.adapters.media import MediaError
from clipper.adapters.render import (
    _CENTER_CROP_VF,
    CROP_CMD_FILENAME,
    FFmpegRenderAdapter,
)
from clipper.adapters.vision import FixtureVisionAdapter
from clipper.config import Config, PathsConfig
from clipper.db import Database
from clipper.manualcrop import clamp_notes, merge_manual_path
from clipper.models import (
    ClipAudioInfo,
    ClipLayoutArtifact,
    ClipPlan,
    ClipPlansArtifact,
    CropKey,
    FormatPreset,
    Layout,
    ManualCrop,
    ManualCropWindow,
    MezzanineInfo,
    ProbeResult,
    RenderArtifact,
    Shot,
    ShotsArtifact,
    Word,
    WordsArtifact,
)
from clipper.render_paths import crop_cmd_from_path
from clipper.rerender import RerenderError
from clipper.stages.layout import run_layout
from clipper.stages.render import run_render

JOB_ID = "job-mcg3"
CLIP01 = f"{JOB_ID}-clip01"

# The M6e center_crop cell for a 1920x1080 source (tiktok 9:16):
# `_center_window(1920, 1080, 9, 16)` -> k = min(213, 67) = 67 ->
# w=603, h=1072, x=(1920-603)//2=658, y=(1080-1072)//2=4.
CELL_X, CELL_Y, CELL_W, CELL_H = 658, 4, 603, 1072
AI_CELL_PATH = [
    CropKey(t=0.0, x=CELL_X, y=CELL_Y, w=CELL_W, h=CELL_H),
    CropKey(t=10.0, x=CELL_X, y=CELL_Y, w=CELL_W, h=CELL_H),
]

# A face_track-style AI path (the G2 test's shape) for the sendcmd pins.
AI_PATH = [
    CropKey(t=0.0, x=100, y=50, w=540, h=960),
    CropKey(t=10.0, x=200, y=60, w=540, h=960),
]


def _window(start_s: float = 0.0, end_s: float = 30.0,
            cx: float = 0.5, cy: float = 0.5) -> ManualCropWindow:
    return ManualCropWindow(
        start_s=start_s, end_s=end_s, center_x=cx, center_y=cy
    )


def _base_plan(**overrides) -> ClipPlan:
    defaults = {
        "clip_id": CLIP01,
        "job_id": JOB_ID,
        "start": 100.0,
        "end": 135.0,
        "layout": Layout.center_crop,
        "crop_path": [CropKey(t=k.t, x=k.x, y=k.y, w=k.w, h=k.h)
                      for k in AI_CELL_PATH],
        "weighted_score": 8.0,
        "title": "t",
        "hook_overlay": "hook line",
        "description": "",
        "hashtags": [],
        "status": "pending_qc",
    }
    defaults.update(overrides)
    return ClipPlan(**defaults)


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)


def _mk_cfg(tmp_path: Path) -> Config:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    return Config(paths=PathsConfig(data_dir=str(data_dir)))


# ---------------------------------------------------------------------------
# Chunk 1 — center_crop explicit-window static variant (command builders)
# ---------------------------------------------------------------------------


def _vf(cmd: list[str]) -> str:
    i = cmd.index("-vf")
    return cmd[i + 1]


def _center_vf(plan: ClipPlan) -> str:
    adapter = FFmpegRenderAdapter(cpu_render=True)
    cmd = adapter.mezzanine_command(
        "src.mp4", plan, Layout.center_crop, "/tmp/mcg3/mezz.mp4",
        Config(), 30.0, False,
    )
    return _vf(cmd)


class TestCenterCropStaticVariant:
    def test_unset_is_byte_identical_hardcoded_center(self):
        # The binding product contract: manual UNSET -> the exact
        # pre-G3 hardcoded-center vf, byte for byte.
        vf = _center_vf(_base_plan())
        assert vf == (
            _CENTER_CROP_VF + ",scale=1080:1920:flags=lanczos"
        )
        assert "(iw-ow)/2" in vf

    def test_manual_set_consumes_the_effective_first_key(self):
        # G2's merge output for window [0,30] center (0.9, 0.5) over the
        # M6e cell on 1920x1080 (hand-computed, even ints):
        # x: round(0.9*1920 - 603/2) = 1426 -> clamp [0, 1317] -> 1317
        #    -> odd -> 1316;  y: round(0.5*1080 - 1072/2) = 4 (even).
        merged = merge_manual_path(
            AI_CELL_PATH, ManualCrop(windows=[_window(cx=0.9)]),
            source_w=1920, source_h=1080,
        )
        assert merged[0].x == 1316 and merged[0].y == 4
        plan = _base_plan(
            crop_path=merged, manual_crop=ManualCrop(windows=[_window(cx=0.9)])
        )
        vf = _center_vf(plan)
        assert vf.startswith("crop=w=603:h=1072:x=1316:y=4,")
        assert "trunc(ih" not in vf  # NOT the hardcoded expression

    def test_manual_set_empty_crop_path_is_a_clean_media_error(self):
        plan = _base_plan(
            crop_path=[], manual_crop=ManualCrop(windows=[_window()])
        )
        with pytest.raises(MediaError, match="M6e"):
            _center_vf(plan)

    def test_landscape_fit_pad_manual_is_a_noop(self):
        # G3 verdict 2 (recorded limitation): landscape/square center_crop
        # keeps NO crop (fit+pad) — a manual window is a no-op there; the
        # vf is IDENTICAL set vs unset.
        base = _base_plan(format=FormatPreset.landscape)
        unset = _center_vf(base)
        set_ = _center_vf(base.model_copy(update={
            "manual_crop": ManualCrop(windows=[_window(cx=0.9)])
        }))
        assert unset == set_
        assert "crop=" not in unset.split(",scale")[0].split(",pad")[0] \
            or unset.startswith("scale=")

    def test_portrait45_branch_flows_manual_through_the_first_key(self):
        # The S4a portrait branch already consumes crop_path[0] — manual
        # geometry flows automatically via the merged path (G3 verdict 2).
        merged = merge_manual_path(
            AI_CELL_PATH, ManualCrop(windows=[_window(cx=0.9)]),
            source_w=1920, source_h=1080,
        )
        plan = _base_plan(
            format=FormatPreset.portrait45,
            crop_path=merged,
            manual_crop=ManualCrop(windows=[_window(cx=0.9)]),
        )
        adapter = FFmpegRenderAdapter(cpu_render=True)
        cmd = adapter.mezzanine_command(
            "src.mp4", plan, Layout.center_crop, "/tmp/mcg3/mezz.mp4",
            Config(), 30.0, False,
        )
        assert "x=1316" in _vf(cmd)


# ---------------------------------------------------------------------------
# Chunk 2 — face_track boundary pins (ZERO new code on this path)
# ---------------------------------------------------------------------------


class TestFaceTrackBoundary:
    def test_crop_cmd_byte_identical_when_manual_unset(self):
        # G3 verdict 1: the sendcmd file is generated from plan.crop_path,
        # and with manual unset that path IS the AI path — the exact
        # pre-G3 bytes.
        content = crop_cmd_from_path(AI_PATH, 30.0)
        assert content == (
            "0 crop x 100, crop y 50;\n"
            "10 crop x 200, crop y 60;\n"
        )

    def test_crop_cmd_carries_merged_lines_when_set(self):
        # Hand-computed merge (G2 test's shape, window [0,5]): t=0 key ->
        # x = round(0.5*1920 - 540/2) = 690 (even), y = round(0.5*1080 -
        # 960/2) = 60 (even); t=10 outside -> byte-identical.
        merged = merge_manual_path(
            AI_PATH, ManualCrop(windows=[_window(end_s=5.0)]),
            source_w=1920, source_h=1080,
        )
        content = crop_cmd_from_path(merged, 30.0)
        assert content == (
            "0 crop x 690, crop y 60;\n"
            "10 crop x 200, crop y 60;\n"
        )


# ---------------------------------------------------------------------------
# Chunk 3 — pure clamp_notes (D-MC-5 degradation notes)
# ---------------------------------------------------------------------------


class TestClampNotes:
    def test_clean_merge_has_no_notes(self):
        notes = clamp_notes(
            ManualCrop(windows=[_window(cx=0.5)]), AI_CELL_PATH,
            source_w=1920, source_h=1080,
        )
        assert notes == []

    def test_unset_and_empty_are_silent(self):
        assert clamp_notes(None, AI_CELL_PATH,
                           source_w=1920, source_h=1080) == []
        assert clamp_notes(ManualCrop(windows=[]), AI_CELL_PATH,
                           source_w=1920, source_h=1080) == []

    def test_left_edge_clamp_noted(self):
        # cx=0.05 over a 603px cell: intended x = 0.05*1920 - 301.5 =
        # -205.5 < 0 -> clamped to 0 (degrades, never breaks).
        notes = clamp_notes(
            ManualCrop(windows=[_window(cx=0.05)]), AI_CELL_PATH,
            source_w=1920, source_h=1080,
        )
        assert len(notes) == 1
        assert "window 0" in notes[0] and "x" in notes[0]

    def test_right_edge_clamp_noted(self):
        notes = clamp_notes(
            ManualCrop(windows=[_window(cx=0.99)]), AI_CELL_PATH,
            source_w=1920, source_h=1080,
        )
        assert len(notes) == 1
        assert "window 0" in notes[0]

    def test_degenerate_axis_noted(self):
        # A cell wider than the source: the axis pins to 0, noted.
        big = [CropKey(t=0.0, x=0, y=4, w=2000, h=1072)]
        notes = clamp_notes(
            ManualCrop(windows=[_window(cx=0.5)]), big,
            source_w=1920, source_h=1080,
        )
        assert len(notes) == 1
        assert "window 0" in notes[0]

    def test_clamped_merge_still_produces_valid_geometry(self):
        # The pinned honesty: degradation NEVER breaks the crop.
        merged = merge_manual_path(
            AI_CELL_PATH, ManualCrop(windows=[_window(cx=0.05)]),
            source_w=1920, source_h=1080,
        )
        for key in merged:
            assert 0 <= key.x and key.x + key.w <= 1920
            assert 0 <= key.y and key.y + key.h <= 1080


# ---------------------------------------------------------------------------
# Chunk 4 — rerender wiring + render.json honesty (fake adapter)
# ---------------------------------------------------------------------------


def _setup(tmp_path: Path, plan: ClipPlan | None = None):
    plan = plan if plan is not None else _base_plan()
    cfg = _mk_cfg(tmp_path)
    dbobj = Database(cfg)
    assert dbobj.create_job(JOB_ID, "/tmp/mcg3-source.mp4", "client", "sci")
    job_dir = cfg.resolved_data_dir / "jobs" / JOB_ID
    job_dir.mkdir(parents=True, exist_ok=True)
    conn = dbobj.get_connection()
    conn.execute(
        "INSERT INTO clips (clip_id, job_id, plan_json, status, "
        "created_at, updated_at) VALUES (?, ?, ?, ?, "
        "datetime('now'), datetime('now'))",
        (plan.clip_id, plan.job_id, plan.model_dump_json(), plan.status),
    )
    conn.commit()
    clip_dir = job_dir / "clips" / CLIP01
    clip_dir.mkdir(parents=True, exist_ok=True)
    return cfg, conn, job_dir, clip_dir


def _write_words(job_dir: Path) -> None:
    words = [Word(start=100.0 + i, end=100.4 + i, text=f"w{i}", prob=0.9)
             for i in range(6)]
    artifact = WordsArtifact(schema_version=1, words=words)
    (job_dir / "words.json").write_text(
        artifact.model_dump_json(indent=2) + "\n", encoding="utf-8"
    )


def _write_probe(job_dir: Path) -> None:
    probe = ProbeResult(
        duration_s=600.0, width=1920, height=1080, fps=30.0,
        vcodec="h264", acodec="aac", has_audio=True, size_bytes=1,
    )
    (job_dir / "probe.json").write_text(
        probe.model_dump_json(indent=2) + "\n", encoding="utf-8"
    )


def _write_layout(clip_dir: Path, clip_id: str = CLIP01) -> None:
    artifact = ClipLayoutArtifact(
        clip_id=clip_id,
        layout=Layout.center_crop,
        source_width=1920,
        source_height=1080,
        native_fps=30.0,
        tracks=[],
        face_track_count=0,
        detector="",
        layout_source="auto",
    )
    (clip_dir / "layout.json").write_text(
        artifact.model_dump_json(indent=2) + "\n", encoding="utf-8"
    )


class FakeAdapter:
    """Records every render call (incl. the PLAN handed to the mezzanine
    pass); writes tiny placeholder files. G2 harness pattern."""

    def __init__(self):
        self.calls: list[tuple] = []
        self.plans: list[ClipPlan] = []

    def _write(self, dst: str, tag: str) -> str:
        path = Path(dst)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(tag.encode())
        return dst

    def render_mezzanine(self, source, plan, layout, dst, cfg, **kw):
        self.calls.append(("mezzanine", layout))
        self.plans.append(plan)
        self._write(dst, "MEZZ")
        return MezzanineInfo(path=dst, width=1080, height=1920, fps=30.0,
                             duration_s=35.0)

    def extract_audio(self, source, start, end, dst):
        self.calls.append(("audio", start, end))
        self._write(dst, "AUD")
        return ClipAudioInfo(path=dst, sample_rate=48000, channels=2,
                             duration_s=35.0)

    def compose_final(self, mezz, audio, ass, dst, cfg):
        self.calls.append(("compose", ass))
        artifact = RenderArtifact(
            clip_id="placeholder",
            mezzanine_path=mezz,
            audio_path=audio,
            captions_path=ass,
            final_path=dst,
            thumbnail_path=dst + ".thumb",
            width=1080, height=1920, fps=30.0, duration_s=35.0,
            encoder="h264_nvenc", hwaccel="nvdec", render_seconds=1.0,
        )
        self._write(dst, "FINAL")
        return artifact

    def make_thumbnail(self, final, dst):
        self.calls.append(("thumbnail", final))
        return self._write(dst, "THUMB")


@pytest.fixture
def fake_adapter(monkeypatch):
    adapter = FakeAdapter()
    monkeypatch.setattr(rer, "get_render_adapter", lambda cfg: adapter)
    return adapter


def _video_pass_ready(tmp_path, conn, job_dir, clip_dir):
    src = tmp_path / "src.mp4"
    src.write_bytes(b"fake-video")
    conn.execute(
        "UPDATE jobs SET source_path=? WHERE job_id=?", (str(src), JOB_ID)
    )
    conn.commit()
    _write_words(job_dir)
    _write_probe(job_dir)
    _write_layout(clip_dir)


class TestRerenderCenterCrop:
    def test_center_crop_merges_and_flags_render_json(
        self, tmp_path, fake_adapter
    ):
        cfg, conn, job_dir, clip_dir = _setup(
            tmp_path,
            _base_plan(manual_crop=ManualCrop(windows=[_window(cx=0.9)])),
        )
        _video_pass_ready(tmp_path, conn, job_dir, clip_dir)

        result = rer.rerender_clip(CLIP01, cfg, conn)

        assert result["dirty"] == ["manual_crop"]
        mezz_plan = fake_adapter.plans[0]
        # the effective path reached the adapter (D-MC-4 via the merged
        # t=0 key — hand-computed above: x=1316 even-clamped)
        assert mezz_plan.crop_path[0].x == 1316
        assert mezz_plan.crop_path[0].y == 4
        # D-MC-5 honesty: render.json records the winning layer
        artifact = RenderArtifact.model_validate_json(
            (clip_dir / "render.json").read_text(encoding="utf-8")
        )
        assert artifact.manual_crop is True

    def test_render_json_flag_false_and_ai_path_when_unset(
        self, tmp_path, fake_adapter
    ):
        cfg, conn, job_dir, clip_dir = _setup(tmp_path)
        _video_pass_ready(tmp_path, conn, job_dir, clip_dir)
        # a trim dirties the video pass WITHOUT manual geometry
        conn.execute(
            "UPDATE clips SET plan_json=? WHERE clip_id=?",
            (_base_plan(manual_start=101.0).model_dump_json(), CLIP01),
        )
        conn.commit()

        result = rer.rerender_clip(CLIP01, cfg, conn)

        assert result["dirty"] == ["trim"]
        assert fake_adapter.plans[0].crop_path == [
            CropKey(t=k.t, x=k.x, y=k.y, w=k.w, h=k.h)
            for k in AI_CELL_PATH
        ]
        artifact = RenderArtifact.model_validate_json(
            (clip_dir / "render.json").read_text(encoding="utf-8")
        )
        assert artifact.manual_crop is False

    def test_clamped_window_logs_a_recorded_note(
        self, tmp_path, fake_adapter, caplog
    ):
        # D-MC-5: a window that no longer fits degrades (clamps) with a
        # RECORDED note — never a broken crop, never a silent one.
        cfg, conn, job_dir, clip_dir = _setup(
            tmp_path,
            _base_plan(manual_crop=ManualCrop(windows=[_window(cx=0.05)])),
        )
        _video_pass_ready(tmp_path, conn, job_dir, clip_dir)
        with caplog.at_level(logging.WARNING, logger="clipper.rerender"):
            result = rer.rerender_clip(CLIP01, cfg, conn)
        assert result["dirty"] == ["manual_crop"]  # the render SUCCEEDED
        assert any(
            "manual-crop" in r.getMessage() and "window 0" in r.getMessage()
            for r in caplog.records
        )

    def test_invalid_manual_crop_still_fails_before_render(
        self, tmp_path, fake_adapter
    ):
        overlapping = ManualCrop(windows=[
            _window(start_s=0.0, end_s=5.0),
            _window(start_s=4.0, end_s=9.0),
        ])
        cfg, conn, job_dir, clip_dir = _setup(
            tmp_path, _base_plan(manual_crop=overlapping)
        )
        _video_pass_ready(tmp_path, conn, job_dir, clip_dir)
        with pytest.raises(RerenderError, match="manual crop"):
            rer.rerender_clip(CLIP01, cfg, conn)
        assert fake_adapter.calls == []


class TestArtifactAdditiveDefaults:
    def test_pre_g3_render_json_validates_with_default_false(self):
        legacy = {
            "schema_version": 1, "clip_id": "c", "mezzanine_path": "m",
            "audio_path": "a", "captions_path": "c.ass",
            "final_path": "f", "thumbnail_path": "t", "width": 1080,
            "height": 1920, "fps": 30.0, "duration_s": 1.0,
            "encoder": "h264_nvenc", "hwaccel": "nvdec",
            "render_seconds": 0.0,
        }
        artifact = RenderArtifact.model_validate(legacy)
        assert artifact.manual_crop is False

    def test_pre_g3_layout_json_validates_with_default_false(self):
        legacy = {
            "schema_version": 1, "clip_id": "c", "layout": "center_crop",
            "source_width": 1920, "source_height": 1080, "native_fps": 30.0,
            "tracks": [], "face_track_count": 0, "detector": "",
            "layout_source": "auto",
        }
        artifact = ClipLayoutArtifact.model_validate(legacy)
        assert artifact.manual_crop is False


# ---------------------------------------------------------------------------
# Chunk 5 — stage-level pins (layout flag + worker first-render no-merge)
# ---------------------------------------------------------------------------


class _FakeRenderStageAdapter(FakeAdapter):
    pass


def _stage_setup(tmp_path: Path, plan: ClipPlan) -> tuple[Config, object]:
    cfg = _mk_cfg(tmp_path)
    dbobj = Database(cfg)
    assert dbobj.create_job(JOB_ID, str(tmp_path / "src.mp4"), "c", "sci")
    job_dir = cfg.resolved_data_dir / "jobs" / JOB_ID
    job_dir.mkdir(parents=True, exist_ok=True)
    (job_dir / "clip_plans.json").write_text(
        ClipPlansArtifact(plans=[plan]).model_dump_json(indent=2) + "\n",
        encoding="utf-8",
    )
    (job_dir / "shots.json").write_text(
        ShotsArtifact(shots=[Shot(start=0.0, end=600.0)]).model_dump_json(
            indent=2
        )
        + "\n",
        encoding="utf-8",
    )
    _write_words(job_dir)
    _write_probe(job_dir)
    return cfg, dbobj.get_connection()


class TestStageFlags:
    def test_layout_stage_records_the_manual_crop_flag(self, tmp_path):
        plan = _base_plan(
            start=10.0, end=12.0, crop_path=[],
            manual_crop=ManualCrop(windows=[_window(cx=0.5)]),
        )
        cfg, conn = _stage_setup(tmp_path, plan)
        job_dir = cfg.resolved_data_dir / "jobs" / JOB_ID

        def reader(path, fps):
            return iter(("FRAME", i / fps) for i in range(60))

        run_layout(
            JOB_ID, cfg, conn,
            vision=FixtureVisionAdapter(),
            detector=FixtureFaceDetector(detections={}),
            frame_reader=reader,
        )
        art = ClipLayoutArtifact.model_validate_json(
            (job_dir / "clips" / CLIP01 / "layout.json").read_text(
                encoding="utf-8"
            )
        )
        assert art.manual_crop is True

    def test_worker_first_render_does_not_merge_but_flags(
        self, tmp_path
    ):
        # G3 verdict 3: the M7d render stage passes the stored plan
        # through UNTOUCHED (manual is a QC-stage fix; it takes effect on
        # the rerender lane) — but render.json still records the honest
        # flag.
        plan = _base_plan(
            manual_crop=ManualCrop(windows=[_window(cx=0.9)])
        )
        cfg, conn = _stage_setup(tmp_path, plan)
        job_dir = cfg.resolved_data_dir / "jobs" / JOB_ID
        clip_dir = job_dir / "clips" / CLIP01
        clip_dir.mkdir(parents=True, exist_ok=True)
        _write_layout(clip_dir)

        adapter = _FakeRenderStageAdapter()
        run_render(JOB_ID, cfg, conn, adapter, clip_id=CLIP01)

        recorded = adapter.plans[0]
        assert recorded.crop_path == [
            CropKey(t=k.t, x=k.x, y=k.y, w=k.w, h=k.h)
            for k in AI_CELL_PATH
        ]  # the RAW AI path — no merge on the first render
        artifact = RenderArtifact.model_validate_json(
            (clip_dir / "render.json").read_text(encoding="utf-8")
        )
        assert artifact.manual_crop is True


# ---------------------------------------------------------------------------
# Chunk 6 — REAL-ffmpeg CPU proof (skipif-guarded; NO GPU/CUDA)
# ---------------------------------------------------------------------------

HAVE_FFMPEG = shutil.which("ffmpeg") is not None
HAVE_FFPROBE = shutil.which("ffprobe") is not None


def _have_sendcmd() -> bool:
    try:
        out = subprocess.run(
            ["ffmpeg", "-hide_banner", "-filters"],
            capture_output=True, text=True, timeout=30, check=True,
        ).stdout
    except Exception:
        return False
    return any(
        line.split()[1] == "sendcmd"
        for line in out.splitlines()
        if len(line.split()) > 1
    )


@pytest.fixture(scope="module")
def split_source(tmp_path_factory):
    """A 1920x1080, 2 s source: LEFT half red, RIGHT half green."""
    if not HAVE_FFMPEG:
        pytest.skip("real ffmpeg required for the CPU render proof")
    dst = tmp_path_factory.mktemp("mcg3-av") / "split.mp4"
    subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-loglevel", "error", "-y",
            "-f", "lavfi", "-i", "color=c=red:s=960x1080:r=30:d=2",
            "-f", "lavfi", "-i", "color=c=green:s=960x1080:r=30:d=2",
            "-filter_complex", "[0:v][1:v]hstack",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", str(dst),
        ],
        check=True, timeout=120,
    )
    return str(dst)


def _avg_rgb(path: str) -> tuple[int, int, int]:
    out = subprocess.run(
        [
            "ffmpeg", "-hide_banner", "-loglevel", "error",
            "-i", path, "-vf", "scale=1:1",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
        ],
        capture_output=True, check=True, timeout=60,
    ).stdout
    assert len(out) >= 3
    return out[0], out[1], out[2]


def _av_plan(crop_path: list[CropKey], **kw) -> ClipPlan:
    defaults = {
        "clip_id": CLIP01,
        "job_id": JOB_ID,
        "start": 0.0,
        "end": 2.0,
        "layout": Layout.center_crop,
        "crop_path": crop_path,
        "weighted_score": 0.0,
        "title": "t",
        "hook_overlay": "",
        "description": "",
        "hashtags": [],
        "status": "pending_qc",
    }
    defaults.update(kw)
    return ClipPlan(**defaults)


@pytest.mark.skipif(
    not (HAVE_FFMPEG and HAVE_FFPROBE),
    reason="real ffmpeg + ffprobe required for the CPU render proof",
)
class TestRealFfmpegCpuProof:
    def test_explicit_window_static_variant_moves_the_crop(self, tmp_path,
                                                           split_source):
        manual = ManualCrop(windows=[_window(cx=0.9, end_s=2.0)])
        merged = merge_manual_path(
            AI_CELL_PATH[:1], manual, source_w=1920, source_h=1080
        )
        assert merged[0].x == 1316  # fully inside the GREEN half

        adapter = FFmpegRenderAdapter(cpu_render=True)
        dst = str(tmp_path / "mezz-manual.mp4")
        adapter.render_mezzanine(
            split_source, _av_plan(merged, manual_crop=manual),
            Layout.center_crop, dst, Config(), native_fps=30.0,
        )
        r, g, b = _avg_rgb(dst)
        assert g > r + 30 and g > b + 30  # the window MOVED into green

        # control: manual UNSET -> the hardcoded center straddles the
        # split (mixed red/green average) — byte-identical geometry.
        dst2 = str(tmp_path / "mezz-ai.mp4")
        adapter.render_mezzanine(
            split_source, _av_plan(AI_CELL_PATH[:1]),
            Layout.center_crop, dst2, Config(), native_fps=30.0,
        )
        r2, g2, _ = _avg_rgb(dst2)
        assert not (g2 > r2 + 30)  # mixed — NOT a moved window

    def test_face_track_sendcmd_consumes_the_merged_path(
        self, tmp_path, split_source
    ):
        if not _have_sendcmd():
            pytest.skip("ffmpeg build lacks the sendcmd filter")
        manual = ManualCrop(windows=[_window(cx=0.1, end_s=2.0)])
        path = [
            CropKey(t=0.0, x=CELL_X, y=CELL_Y, w=CELL_W, h=CELL_H),
            CropKey(t=1.0, x=CELL_X, y=CELL_Y, w=CELL_W, h=CELL_H),
        ]
        merged = merge_manual_path(path, manual, source_w=1920,
                                   source_h=1080)
        # cx=0.1 over a 603px cell: intended x = 192 - 301.5 < 0 ->
        # clamped to 0 — fully inside the RED half (degrades, never
        # breaks; the clamp note is the recorded D-MC-5 note).
        assert merged[0].x == 0

        adapter = FFmpegRenderAdapter(cpu_render=True)
        dst = str(tmp_path / "mezz-track.mp4")
        adapter.render_mezzanine(
            split_source,
            _av_plan(merged, layout=Layout.face_track, manual_crop=manual),
            Layout.face_track, dst, Config(), native_fps=30.0,
        )
        crop_cmd = Path(dst).parent / CROP_CMD_FILENAME
        assert crop_cmd.is_file()
        assert crop_cmd.read_text(encoding="utf-8") == (
            "0 crop x 0, crop y 4;\n1 crop x 0, crop y 4;\n"
        )
        r, g, _ = _avg_rgb(dst)
        assert r > g + 30  # the merged sendcmd geometry really moved it
