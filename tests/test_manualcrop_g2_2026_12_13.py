"""
G2 (manual-crop card) — resolution + dirty-set + rerender wiring (CPU only).

Covers the G2 lane per `docs/spec/cards/manual-crop-2026-12-13.md` §G2
(lane verdicts recorded BEFORE code):

- pure `overrides.resolve_manual_crop` — CLIP-layer precedence with the
  m9-9 provenance shape (`sources: {"crop_path": "clip"|"ai"}`); None and
  empty windows are the SAME semantic state (AI wins, zero-is-valid)
- pure `overrides.dirty_set` — the `"manual_crop"` token: its own token
  (never an alias of `"layout"`), zero-is-valid normalization
  (None == empty windows -> NO token), combinations
- `rerender.rerender_clip` — first-render fallback clears `manual_crop`;
  the video pass consumes the EFFECTIVE path (AI merged with the human
  windows, hand-computed even-int expectation); clearing manual against a
  recorded snapshot restores the AI path byte-identically; invalid manual
  crop -> concrete `RerenderError`, zero render calls; preview staleness
  honours the pending token
- END-TO-END through the REAL `FixtureRenderAdapter`: `crop.cmd` carries
  the merged geometry when manual is set and is BYTE-IDENTICAL to the AI
  path when unset (the binding product contract at the adapter level)

CPU-only: temp data dir, temp DB, fixture adapters. No GPU, no ffmpeg,
no network, no Ollama.
"""

from pathlib import Path

import pytest

import clipper.rerender as rer
from clipper.adapters.render import CROP_CMD_FILENAME, FixtureRenderAdapter
from clipper.config import Config, PathsConfig
from clipper.db import Database
from clipper.models import (
    ClipLayoutArtifact,
    ClipPlan,
    CropKey,
    Layout,
    ManualCrop,
    ManualCropWindow,
    ProbeResult,
    RenderHistory,
    RenderVersion,
    Word,
    WordsArtifact,
)
from clipper.overrides import dirty_set, resolve_manual_crop
from clipper.rerender import RerenderError

JOB_ID = "job-mcg2"
CLIP01 = f"{JOB_ID}-clip01"

# The AI path under test: two keys, w/h = a 9:16 window on a 1920x1080
# source (tiktok rational cell). Hand-computed merge expectations below
# use source 1920x1080 (written into layout.json by `_write_layout`).
AI_PATH = [
    CropKey(t=0.0, x=100, y=50, w=540, h=960),
    CropKey(t=10.0, x=200, y=60, w=540, h=960),
]


def _window(start_s: float = 0.0, end_s: float = 5.0,
            cx: float = 0.5, cy: float = 0.5) -> ManualCropWindow:
    return ManualCropWindow(
        start_s=start_s, end_s=end_s, center_x=cx, center_y=cy
    )


def _base_plan(**overrides) -> ClipPlan:
    defaults = {
        "clip_id": CLIP01,
        "job_id": JOB_ID,
        "start": 100.0,
        "end": 135.0,  # 35s window (30s floor)
        "layout": Layout.face_track,
        "crop_path": list(AI_PATH),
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


def _setup(tmp_path: Path, plan: ClipPlan | None = None):
    """cfg + db + conn + one job + one clip row (+ job dir). Returns
    (cfg, conn, job_dir, clip_dir)."""
    plan = plan if plan is not None else _base_plan()
    cfg = _mk_cfg(tmp_path)
    dbobj = Database(cfg)
    assert dbobj.create_job(JOB_ID, "/tmp/mcg2-source.mp4", "client", "science")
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
        layout=Layout.face_track,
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


def _write_history(clip_dir: Path, versions: list[RenderVersion]) -> None:
    history = RenderHistory(schema_version=1, clip_id=CLIP01, versions=versions)
    (clip_dir / "render_history.json").write_text(
        history.model_dump_json(indent=2) + "\n", encoding="utf-8"
    )


def _version(n: int, plan: ClipPlan | None = None) -> RenderVersion:
    return RenderVersion(
        n=n,
        final_path=f"/tmp/x/clips/{CLIP01}/final.v{n}.mp4",
        created_at="2026-12-13T00:00:{n:02d}",
        plan_snapshot=plan,
    )


def _set_clip_row(conn, plan: ClipPlan) -> None:
    conn.execute(
        "UPDATE clips SET plan_json=?, status=? WHERE clip_id=?",
        (plan.model_dump_json(), plan.status, plan.clip_id),
    )
    conn.commit()


class FakeAdapter:
    """Records every render call (incl. the PLAN handed to the mezzanine
    pass); writes tiny placeholder files. m9e harness pattern."""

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
        return self._write(dst, "MEZZ")

    def extract_audio(self, source, start, end, dst):
        self.calls.append(("audio", start, end))
        return self._write(dst, "AUD")

    def compose_final(self, mezz, audio, ass, dst, cfg):
        self.calls.append(("compose", ass))
        from clipper.models import RenderArtifact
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
    """The video-pass prerequisites: real source file, words, probe,
    layout.json."""
    src = tmp_path / "src.mp4"
    src.write_bytes(b"fake-video")
    conn.execute(
        "UPDATE jobs SET source_path=? WHERE job_id=?", (str(src), JOB_ID)
    )
    conn.commit()
    _write_words(job_dir)
    _write_probe(job_dir)
    _write_layout(clip_dir)


# ---------------------------------------------------------------------------
# Chunk 1 — pure resolve_manual_crop (CLIP-layer precedence, m9-9 provenance)
# ---------------------------------------------------------------------------


class TestResolveManualCrop:
    def test_unset_resolves_to_ai(self):
        resolved = resolve_manual_crop(_base_plan())
        assert resolved.manual is False
        assert resolved.windows == []
        assert resolved.sources == {"crop_path": "ai"}

    def test_empty_windows_are_the_same_state_zero_is_valid(self):
        plan = _base_plan(manual_crop=ManualCrop(windows=[]))
        resolved = resolve_manual_crop(plan)
        assert resolved.manual is False
        assert resolved.sources == {"crop_path": "ai"}

    def test_set_windows_win_at_the_clip_layer(self):
        manual = ManualCrop(windows=[_window()])
        resolved = resolve_manual_crop(_base_plan(manual_crop=manual))
        assert resolved.manual is True
        assert resolved.sources == {"crop_path": "clip"}
        assert resolved.windows == manual.windows
        # a copy — the plan's model is never aliased into the resolution
        assert resolved.windows is not manual.windows

    def test_resolution_never_rejects(self):
        # Validation lives in manualcrop.validate_manual_crop (merge/commit
        # time) — resolution is precedence-only, even on an invalid shape.
        bad = ManualCrop(windows=[
            _window(start_s=0.0, end_s=5.0, cx=0.5, cy=0.5),
            _window(start_s=4.0, end_s=9.0, cx=0.5, cy=0.5),  # overlap
        ])
        resolved = resolve_manual_crop(_base_plan(manual_crop=bad))
        assert resolved.manual is True
        assert len(resolved.windows) == 2


# ---------------------------------------------------------------------------
# Chunk 2 — pure dirty_set: the "manual_crop" token
# ---------------------------------------------------------------------------


class TestDirtySetManualCrop:
    def test_manual_change_is_its_own_token(self):
        after = _base_plan(manual_crop=ManualCrop(windows=[_window()]))
        assert dirty_set(_base_plan(), after) == {"manual_crop"}

    def test_manual_change_is_not_a_layout_alias(self):
        # G2 verdict 2: the AI layout stage must NOT re-run for a manual
        # change — the merge rides the EXISTING path.
        after = _base_plan(manual_crop=ManualCrop(windows=[_window()]))
        assert "layout" not in dirty_set(_base_plan(), after)

    def test_none_and_empty_windows_are_the_same_state(self):
        # G2 verdict 3: zero-is-valid normalization — no pointless rerender.
        empty = _base_plan(manual_crop=ManualCrop(windows=[]))
        unset = _base_plan()
        assert dirty_set(empty, unset) == set()
        assert dirty_set(unset, empty) == set()
        assert dirty_set(empty, empty) == set()

    def test_window_content_change_dirties(self):
        a = _base_plan(manual_crop=ManualCrop(windows=[_window(cx=0.5)]))
        b = _base_plan(manual_crop=ManualCrop(windows=[_window(cx=0.2)]))
        assert dirty_set(a, b) == {"manual_crop"}
        assert dirty_set(b, a) == {"manual_crop"}

    def test_combines_with_other_tokens(self):
        after = _base_plan(
            manual_crop=ManualCrop(windows=[_window()]),
            manual_start=101.0,
        )
        assert dirty_set(_base_plan(), after) == {"manual_crop", "trim"}

    def test_unchanged_manual_never_dirties(self):
        manual = ManualCrop(windows=[_window()])
        a = _base_plan(manual_crop=manual)
        b = _base_plan(manual_crop=manual.model_copy(deep=True))
        assert dirty_set(a, b) == set()


# ---------------------------------------------------------------------------
# Chunk 3 — rerender_clip wiring (fake adapter: the recorded plan)
# ---------------------------------------------------------------------------


class TestRerenderWiring:
    def test_first_render_fallback_clears_manual_crop(self, tmp_path, fake_adapter):
        # G2 verdict 5: a never-rerendered clip's M7d render ran WITHOUT
        # manual geometry — adding windows must dirty the video pass.
        cfg, conn, job_dir, clip_dir = _setup(
            tmp_path, _base_plan(manual_crop=ManualCrop(windows=[_window()]))
        )
        _video_pass_ready(tmp_path, conn, job_dir, clip_dir)

        result = rer.rerender_clip(CLIP01, cfg, conn)

        assert result["dirty"] == ["manual_crop"]
        assert [c[0] for c in fake_adapter.calls] == [
            "mezzanine", "audio", "compose", "thumbnail",
        ]

    def test_video_pass_consumes_the_effective_path(self, tmp_path, fake_adapter):
        # Hand-computed D-MC-3 expectation (G1 merge rules, even ints):
        # window [0,5] center (0.5, 0.5) on a 1920x1080 source covers the
        # t=0 key only: x = round(0.5*1920 - 540/2) = 690 (even),
        # y = round(0.5*1080 - 960/2) = 60 (even); w/h kept; the t=10 key
        # is OUTSIDE the window -> byte-identical.
        expected = [
            CropKey(t=0.0, x=690, y=60, w=540, h=960),
            CropKey(t=10.0, x=200, y=60, w=540, h=960),
        ]
        cfg, conn, job_dir, clip_dir = _setup(
            tmp_path, _base_plan(manual_crop=ManualCrop(windows=[_window()]))
        )
        _video_pass_ready(tmp_path, conn, job_dir, clip_dir)

        result = rer.rerender_clip(CLIP01, cfg, conn)

        assert result["dirty"] == ["manual_crop"]
        mezzanine_plan = fake_adapter.plans[0]
        assert mezzanine_plan.crop_path == expected
        # the AI path objects were NOT mutated in place
        assert AI_PATH[0].x == 100 and AI_PATH[0].y == 50
        # and the stored clip row keeps the RAW fields (manual_crop intact,
        # crop_path untouched — QC state is orthogonal)
        row = conn.execute(
            "SELECT plan_json FROM clips WHERE clip_id=?", (CLIP01,)
        ).fetchone()
        stored = ClipPlan.model_validate_json(row[0])
        assert stored.crop_path == AI_PATH
        assert stored.manual_crop is not None

    def test_clearing_manual_restores_the_ai_path(self, tmp_path, fake_adapter):
        cfg, conn, job_dir, clip_dir = _setup(tmp_path)
        _video_pass_ready(tmp_path, conn, job_dir, clip_dir)
        manual_plan = _base_plan(manual_crop=ManualCrop(windows=[_window()]))
        _set_clip_row(conn, manual_plan)

        r1 = rer.rerender_clip(CLIP01, cfg, conn)
        assert r1["version"] == 1 and r1["dirty"] == ["manual_crop"]
        merged_x = fake_adapter.plans[0].crop_path[0].x
        assert merged_x == 690  # the merged geometry was really rendered

        # v2: manual cleared -> back to AI, byte-identical
        _set_clip_row(conn, _base_plan())
        r2 = rer.rerender_clip(CLIP01, cfg, conn)
        assert r2["version"] == 2
        assert r2["dirty"] == ["manual_crop"]
        assert fake_adapter.plans[1].crop_path == AI_PATH
        assert fake_adapter.plans[1].crop_path[0].x == 100

    def test_invalid_manual_crop_is_a_concrete_error(self, tmp_path, fake_adapter):
        overlapping = ManualCrop(windows=[
            _window(start_s=0.0, end_s=5.0),
            _window(start_s=4.0, end_s=9.0),  # overlap -> hard error (D-MC-2)
        ])
        cfg, conn, job_dir, clip_dir = _setup(
            tmp_path, _base_plan(manual_crop=overlapping)
        )
        _video_pass_ready(tmp_path, conn, job_dir, clip_dir)

        with pytest.raises(RerenderError, match="manual crop"):
            rer.rerender_clip(CLIP01, cfg, conn)
        assert fake_adapter.calls == []  # never reached any render pass

    def test_pending_manual_change_makes_preview_stale(self, tmp_path):
        # G2 verdict 6: the on-disk mezzanine no longer reflects the plan.
        cfg, conn, job_dir, clip_dir = _setup(tmp_path)
        (clip_dir / "mezzanine.mp4").write_bytes(b"m")
        (clip_dir / "captions.ass").write_text("ass")
        _write_history(clip_dir, [_version(1, _base_plan())])  # no manual
        _set_clip_row(
            conn, _base_plan(manual_crop=ManualCrop(windows=[_window()]))
        )
        reason = rer.preview_unavailable_reason(CLIP01, cfg, conn)
        assert reason is not None and "manual_crop" in reason
        with pytest.raises(RerenderError, match="stale"):
            rer.preview_frame(CLIP01, 103.0, cfg, conn)

    def test_no_pending_manual_keeps_preview_available(self, tmp_path):
        cfg, conn, job_dir, clip_dir = _setup(
            tmp_path, _base_plan(manual_crop=ManualCrop(windows=[_window()]))
        )
        (clip_dir / "mezzanine.mp4").write_bytes(b"m")
        (clip_dir / "captions.ass").write_text("ass")
        # snapshot carries the SAME manual state -> nothing pending
        _write_history(
            clip_dir,
            [_version(1, _base_plan(manual_crop=ManualCrop(windows=[_window()])))]
        )
        assert rer.preview_unavailable_reason(CLIP01, cfg, conn) is None


# ---------------------------------------------------------------------------
# Chunk 4 — END-TO-END through the REAL FixtureRenderAdapter (crop.cmd)
# ---------------------------------------------------------------------------


@pytest.fixture
def fixture_adapter(monkeypatch):
    adapter = FixtureRenderAdapter()
    monkeypatch.setattr(rer, "get_render_adapter", lambda cfg: adapter)
    return adapter


class TestFixtureAdapterEndToEnd:
    def test_crop_cmd_carries_the_merged_geometry(self, tmp_path, fixture_adapter):
        from clipper.render_paths import crop_cmd_from_path

        cfg, conn, job_dir, clip_dir = _setup(
            tmp_path, _base_plan(manual_crop=ManualCrop(windows=[_window()]))
        )
        _video_pass_ready(tmp_path, conn, job_dir, clip_dir)

        rer.rerender_clip(CLIP01, cfg, conn)

        crop_cmd = (clip_dir / CROP_CMD_FILENAME).read_text(encoding="utf-8")
        expected = [
            CropKey(t=0.0, x=690, y=60, w=540, h=960),
            CropKey(t=10.0, x=200, y=60, w=540, h=960),
        ]
        assert crop_cmd == crop_cmd_from_path(expected, 30.0)
        # and it is NOT the raw AI path
        assert crop_cmd != crop_cmd_from_path(AI_PATH, 30.0)

    def test_crop_cmd_byte_identical_when_unset(
        self, tmp_path, fixture_adapter
    ):
        # The binding product contract at the adapter level: unset ->
        # byte-identical render inputs.
        from clipper.render_paths import crop_cmd_from_path

        cfg, conn, job_dir, clip_dir = _setup(
            tmp_path, _base_plan(manual_start=101.0)  # trim token -> video pass
        )
        _video_pass_ready(tmp_path, conn, job_dir, clip_dir)

        result = rer.rerender_clip(CLIP01, cfg, conn)
        # the video pass ran; manual_crop stayed UNSET the whole time
        assert result["dirty"] == ["trim"]

        crop_cmd = (clip_dir / CROP_CMD_FILENAME).read_text(encoding="utf-8")
        assert crop_cmd == crop_cmd_from_path(AI_PATH, 30.0)
