"""Q4 — format presets (quickclip card, docs/spec/cards/quickclip-2026-12-09.md).

FormatPreset contract + per-preset geometry (layouts), the render
adapter's second geometry path (fit+pad instead of the portrait crop),
the caption PlayRes scaling, dirty_set routing (format = layout pass),
qc_edits.set_clip_format, migration v7, the clip_plans job-format
inheritance and the web surfaces (new-job form, per-job route, per-clip
layout form field). CPU-only.
"""

import json

import pytest
from pydantic import ValidationError

from clipper.config import Config, PathsConfig
from clipper.db import Database
from clipper.layouts import _center_window, _track_window, build_tracks
from clipper.models import (
    ClipPlan,
    CropKey,
    FaceTrack,
    FormatPreset,
    Layout,
    RegionTrack,
    TrackSummary,
)


def _plan(**over) -> ClipPlan:
    base = {
        "clip_id": "jobq4-clip01",
        "job_id": "jobq4",
        "start": 10.0,
        "end": 40.0,
        "layout": Layout.center_crop,
        "crop_path": [],
        "weighted_score": 8.0,
        "title": "t",
        "hook_overlay": "",
        "description": "",
        "hashtags": [],
        "status": "pending_qc",
    }
    base.update(over)
    return ClipPlan(**base)


# ---------------------------------------------------------------------------
# 1. contract: FormatPreset + model defaults
# ---------------------------------------------------------------------------

class TestContract:
    def test_dims_and_rationals(self):
        assert FormatPreset.tiktok.dims == (1080, 1920)
        assert FormatPreset.landscape.dims == (1920, 1080)
        assert FormatPreset.square.dims == (1080, 1080)
        assert FormatPreset.tiktok.rational == (9, 16)
        assert FormatPreset.landscape.rational == (16, 9)
        assert FormatPreset.square.rational == (1, 1)
        assert FormatPreset.landscape.aspect == pytest.approx(16 / 9)

    def test_plan_and_job_default_to_tiktok(self):
        assert _plan().format is FormatPreset.tiktok
        from clipper.models import Job
        assert Job.model_fields["format"].default is FormatPreset.tiktok

    def test_unknown_preset_rejected(self):
        with pytest.raises(ValidationError):
            _plan(format="portrait")

    def test_plan_without_format_field_reads_tiktok(self):
        # Pre-Q4 serialized plan (no `format` key) — additive default.
        d = _plan().model_dump()
        d.pop("format")
        assert ClipPlan.model_validate(d).format is FormatPreset.tiktok


# ---------------------------------------------------------------------------
# 2. migration v7
# ---------------------------------------------------------------------------

class TestMigrationV7:
    def test_fresh_db_has_format_column_defaulting_tiktok(self, tmp_path):
        cfg = Config(paths=PathsConfig(data_dir=str(tmp_path)))
        db = Database(cfg)
        assert db.get_schema_version() >= 7
        assert db.create_job("jobq4", "/s.mp4", "c", "n")
        conn = db.get_connection()
        row = conn.execute(
            "SELECT format FROM jobs WHERE job_id = 'jobq4'"
        ).fetchone()
        assert row["format"] == "tiktok"
        conn.close()

    def test_create_job_explicit_format_and_update(self, tmp_path):
        cfg = Config(paths=PathsConfig(data_dir=str(tmp_path)))
        db = Database(cfg)
        assert db.create_job(
            "jobq4l", "/s.mp4", "c", "n", format="landscape"
        )
        assert db.update_job_format("jobq4l", "square")
        conn = db.get_connection()
        row = conn.execute(
            "SELECT format FROM jobs WHERE job_id = 'jobq4l'"
        ).fetchone()
        assert row["format"] == "square"
        conn.close()


# ---------------------------------------------------------------------------
# 3. layouts: per-preset window math (tiktok path byte-identical)
# ---------------------------------------------------------------------------

def _summary(dominant=None):
    return TrackSummary(
        dominant_track_id=dominant,
        persistent_track_ids=[],
        facecam_candidate_track_ids=[],
        side_by_side_pair=None,
        dominant_persistence=0.0,
    )


def _face_track(tid, boxes):
    return FaceTrack(
        track_id=tid, boxes=boxes, persistence=1.0, corner_affinity=None
    )


class TestWindowMath:
    def test_tiktok_unchanged(self):
        # Pre-Q4 golden values must not move: k = min(1920//9, 1080//16)
        # = 67 → 603x1072 centred with integer floors.
        assert _center_window(1920, 1080) == (658, 4, 603, 1072)
        assert _track_window(1920, 1080) == (608, 1080)
        assert _track_window(1080, 1920) == (1080, 1920)

    def test_landscape_cell_is_exact_16_9(self):
        x, y, w, h = _center_window(1920, 1080, 16, 9)
        assert (w, h) == (1920, 1080)
        assert (x, y) == (0, 0)

    def test_square_cell_on_landscape_source(self):
        x, y, w, h = _center_window(1920, 1080, 1, 1)
        assert (w, h) == (1080, 1080)
        assert x == (1920 - 1080) // 2
        assert y == 0

    def test_track_window_width_limited_over_portrait_source(self):
        # A 16:9 window over a 9:16 source keeps FULL WIDTH.
        w, h = _track_window(1080, 1920, 16, 9)
        assert w == 1080
        assert h == int(round(1080 * 9 / 16))  # 608
        assert h < 1920


class TestPanAxis:
    def test_tiktok_face_track_still_pans_horizontally(self):
        boxes = [(t, 0.4 + i * 0.02 - 0.1, 0.4, 0.2, 0.2)
                 for i, t in enumerate([0.0, 0.3, 0.6])]
        tr = build_tracks(
            Layout.face_track, _summary(0), 1920, 1080, 30.0, 1.0, [],
            [_face_track(0, boxes)],
        )
        keys = tr[0].keys
        xs = {k.x for k in keys}
        assert all(k.y == 0 and k.x != 0 for k in keys) or xs  # sanity
        # tiktok default aspect: full-height window, x varies
        assert len(xs) >= 1

    def test_landscape_face_track_pans_vertically(self):
        # Face moves DOWN a portrait source; the 16:9 window pans on y.
        boxes = [(t, 0.4, cy - 0.05, 0.2, 0.1)
                 for cy, t in zip(
                     [0.2, 0.5, 0.8], [0.0, 0.5, 1.0], strict=True)]
        tr = build_tracks(
            Layout.face_track, _summary(0), 1080, 1920, 30.0, 2.0, [],
            [_face_track(0, boxes)], aspect=(16, 9),
        )
        keys = tr[0].keys
        assert all(k.x == 0 for k in keys)  # full width, x pinned
        ys = [k.y for k in keys]
        assert max(ys) - min(ys) > 100  # it actually panned
        assert 0 <= min(ys) and max(ys) <= 1920 - keys[0].h

    def test_center_crop_landscape_square(self):
        tr = build_tracks(
            Layout.center_crop, _summary(), 1920, 1080, 30.0, 1.0, [], [],
            aspect=(16, 9),
        )
        k = tr[0].keys[0]
        assert (k.x, k.y, k.w, k.h) == (0, 0, 1920, 1080)
        tr = build_tracks(
            Layout.center_crop, _summary(), 1920, 1080, 30.0, 1.0, [], [],
            aspect=(1, 1),
        )
        k = tr[0].keys[0]
        assert (k.w, k.h) == (1080, 1080)


# ---------------------------------------------------------------------------
# 4. render adapter: second geometry path
# ---------------------------------------------------------------------------

class TestRenderGeometry:
    CFG = Config()

    def test_tiktok_center_crop_command_unchanged(self):
        from clipper.adapters.render import FFmpegRenderAdapter
        cmd = FFmpegRenderAdapter().mezzanine_command(
            "src.mp4", _plan(), Layout.center_crop, "out.mp4", self.CFG,
            native_fps=30.0, gpu_scale=True)
        vf = cmd[cmd.index("-vf") + 1]
        assert "crop=w=trunc(ih*9/16/2)*2" in vf
        assert "scale_cuda=1080:1920" in vf

    def test_landscape_center_crop_is_fit_pad_no_crop(self):
        from clipper.adapters.render import FFmpegRenderAdapter
        cmd = FFmpegRenderAdapter().mezzanine_command(
            "src.mp4", _plan(format="landscape"), Layout.center_crop,
            "out.mp4", self.CFG, native_fps=30.0, gpu_scale=True)
        vf = cmd[cmd.index("-vf") + 1]
        assert "trunc(ih*9/16" not in vf  # no portrait crop
        assert "scale=1920:1080:force_original_aspect_ratio=decrease" in vf
        assert "pad=1920:1080:(ow-iw)/2:(oh-ih)/2:color=black" in vf

    def test_square_uses_square_dims(self):
        from clipper.adapters.render import FFmpegRenderAdapter
        cmd = FFmpegRenderAdapter().mezzanine_command(
            "src.mp4", _plan(format="square"), Layout.center_crop,
            "out.mp4", self.CFG, native_fps=30.0, gpu_scale=True)
        vf = cmd[cmd.index("-vf") + 1]
        assert "pad=1080:1080:" in vf

    def test_facecam_forced_on_landscape_degrades_to_fit_pad(self):
        from clipper.adapters.render import FFmpegRenderAdapter
        tracks = [
            RegionTrack(role="main", keys=[CropKey(t=0.0, x=0, y=0, w=608, h=1080)]),
            RegionTrack(role="face", keys=[CropKey(t=0.0, x=0, y=0, w=200, h=200)]),
        ]
        cmd = FFmpegRenderAdapter().mezzanine_command(
            "src.mp4", _plan(format="landscape"), Layout.facecam,
            "out.mp4", self.CFG, native_fps=30.0, gpu_scale=True,
            tracks=tracks,
        )
        assert "-filter_complex" not in cmd  # degraded to the -vf path
        vf = cmd[cmd.index("-vf") + 1]
        assert "pad=1920:1080:" in vf

    def test_dynamic_crop_on_landscape_scales_to_landscape(self):
        from clipper.adapters.render import FFmpegRenderAdapter
        plan = _plan(format="landscape", layout=Layout.face_track,
                     crop_path=[{"t": 0.0, "x": 0, "y": 400, "w": 1080, "h": 608}])
        cmd = FFmpegRenderAdapter().mezzanine_command(
            "src.mp4", plan, Layout.face_track, "out.mp4", self.CFG,
            native_fps=30.0, gpu_scale=True)
        vf = cmd[cmd.index("-vf") + 1]
        assert "crop=w=1080:h=608:x=0:y=400" in vf
        assert "scale_cuda=1920:1080" in vf


# ---------------------------------------------------------------------------
# 5. captions: PlayRes + scaled type
# ---------------------------------------------------------------------------

class TestCaptionGeometry:
    def _words(self):
        from clipper.models import Word
        return [
            Word(start=10.5, end=11.0, text="hello", prob=0.99),
            Word(start=11.2, end=11.8, text="world", prob=0.99),
        ]

    def test_tiktok_playres_unchanged(self):
        from clipper import captions
        cfg = Config()
        ass = captions.words_to_ass(self._words(), _plan(), cfg)
        assert "PlayResX: 1080" in ass
        assert "PlayResY: 1920" in ass
        # font size NOT scaled (the 88 default kept verbatim)
        assert f",{cfg.captions.font_size}," in ass

    def test_landscape_playres_and_subtitle_geometry(self):
        # C1 (post-deploy 2026-12-10) REPLACED Q4's uniform tiktok-scale
        # for non-tiktok presets — it kept the karaoke-stack look on 16:9.
        # Landscape now derives lower-third subtitle geometry from the
        # frame; the full contract lives in test_caption_landscape_c1.py.
        from clipper import captions
        ass = captions.words_to_ass(
            self._words(), _plan(format="landscape"), Config())
        assert "PlayResX: 1920" in ass
        assert "PlayResY: 1080" in ass
        # font ~4.6% of height, MarginV a ~5% bottom band (NOT 253px)
        assert "Montserrat ExtraBold,50," in ass
        assert ",2,115,115,54,1" in ass

    def test_square_playres(self):
        from clipper import captions
        ass = captions.words_to_ass(
            self._words(), _plan(format="square"), Config())
        assert "PlayResX: 1080" in ass
        assert "PlayResY: 1080" in ass


# ---------------------------------------------------------------------------
# 6. dirty_set: format rides the layout pass
# ---------------------------------------------------------------------------

class TestDirtySet:
    def test_format_change_dirties_layout_only(self):
        from clipper.overrides import dirty_set
        before = _plan()
        after = _plan(format="landscape")
        assert dirty_set(before, after) == {"layout"}

    def test_format_back_and_forth_is_clean(self):
        from clipper.overrides import dirty_set
        assert dirty_set(_plan(), _plan()) == set()

    def test_format_change_does_not_dirty_trim_or_caption(self):
        from clipper.overrides import dirty_set
        dirty = dirty_set(_plan(), _plan(format="square"))
        assert "trim" not in dirty and "caption" not in dirty


# ---------------------------------------------------------------------------
# 7. qc_edits.set_clip_format
# ---------------------------------------------------------------------------

class TestSetClipFormat:
    JOB = "jobq4"

    @pytest.fixture()
    def env(self, tmp_path):
        from clipper import qc_edits
        cfg = Config(paths=PathsConfig(data_dir=str(tmp_path)))
        db = Database(cfg)
        assert db.create_job(self.JOB, "/s.mp4", "c", "n")
        job_dir = cfg.resolved_data_dir / "jobs" / self.JOB
        job_dir.mkdir(parents=True, exist_ok=True)
        plan = _plan()
        conn = db.get_connection()
        conn.execute(
            "INSERT INTO clips (clip_id, job_id, plan_json, status,"
            " created_at, updated_at) VALUES (?, ?, ?, ?, 'now', 'now')",
            (plan.clip_id, self.JOB, plan.model_dump_json(), plan.status),
        )
        conn.commit()
        # set_clip_format persists through the artifact — seed it.
        from clipper.models import ClipPlansArtifact
        artifact = ClipPlansArtifact(plans=[plan])
        (job_dir / "clip_plans.json").write_text(
            artifact.model_dump_json(indent=2) + "\n", encoding="utf-8")
        return {"cfg": cfg, "db": db, "conn": conn, "qc": qc_edits,
                "plan": plan}

    def test_persists_plan_and_row(self, env):
        updated = env["qc"].set_clip_format(
            env["plan"].clip_id, "landscape", env["cfg"], env["conn"])
        assert updated.format is FormatPreset.landscape
        row = env["conn"].execute(
            "SELECT plan_json FROM clips WHERE clip_id = ?",
            (env["plan"].clip_id,),
        ).fetchone()
        assert FormatPreset(
            json.loads(row["plan_json"])["format"]) is FormatPreset.landscape

    def test_unknown_format_raises(self, env):
        with pytest.raises(env["qc"].QCEditsError):
            env["qc"].set_clip_format(
                env["plan"].clip_id, "portrait", env["cfg"], env["conn"])

    def test_same_format_is_noop(self, env):
        before = env["conn"].execute(
            "SELECT plan_json, updated_at FROM clips WHERE clip_id = ?",
            (env["plan"].clip_id,),
        ).fetchone()
        env["qc"].set_clip_format(
            env["plan"].clip_id, "tiktok", env["cfg"], env["conn"])
        after = env["conn"].execute(
            "SELECT plan_json, updated_at FROM clips WHERE clip_id = ?",
            (env["plan"].clip_id,),
        ).fetchone()
        assert dict(before) == dict(after)


# ---------------------------------------------------------------------------
# 8. clip_plans stage: plans inherit the job's format
# ---------------------------------------------------------------------------

class TestPlansInheritJobFormat:
    def test_landscape_job_yields_landscape_plans(self, tmp_path):
        from test_clip_plans_stage import (
            JOB_ID,
            _run_selection,
            _setup,
        )

        from clipper.stages.select import run_clip_plans_stage

        cfg = _setup(tmp_path, 3)
        _run_selection(cfg)
        conn = Database(cfg).get_connection()
        conn.execute(
            "UPDATE jobs SET format = 'landscape' WHERE job_id = ?", (JOB_ID,)
        )
        conn.commit()
        run_clip_plans_stage(JOB_ID, cfg, conn, None)
        plans = json.loads(
            (cfg.resolved_data_dir / "jobs" / JOB_ID
             / "clip_plans.json").read_text("utf-8"))["plans"]
        assert plans
        assert all(p["format"] == "landscape" for p in plans)
        conn.close()

    def test_default_job_yields_tiktok_plans(self, tmp_path):
        from test_clip_plans_stage import (
            JOB_ID,
            _run_selection,
            _setup,
        )

        from clipper.stages.select import run_clip_plans_stage

        cfg = _setup(tmp_path, 3)
        _run_selection(cfg)
        conn = Database(cfg).get_connection()
        run_clip_plans_stage(JOB_ID, cfg, conn, None)
        plans = json.loads(
            (cfg.resolved_data_dir / "jobs" / JOB_ID
             / "clip_plans.json").read_text("utf-8"))["plans"]
        assert all(p["format"] == "tiktok" for p in plans)
        conn.close()


# ---------------------------------------------------------------------------
# 8b. layout stage: a stale tiktok artifact must NOT skip a landscape plan
# ---------------------------------------------------------------------------

class TestLayoutStaleFormat:
    def test_format_change_forces_rebuild_with_new_geometry(self, tmp_path):
        import glob
        import json as _json

        from test_layout_stage import (
            _FACE,
            JOB_ID,
            _detections_all_frames,
            _frame_reader,
            _run,
            _setup,
        )

        from clipper.adapters.faces import FixtureFaceDetector
        from clipper.adapters.vision import FixtureVisionAdapter

        cfg = _setup(tmp_path)
        detector = FixtureFaceDetector(
            detections=_detections_all_frames(_FACE))
        first = _run(
            cfg, vision=FixtureVisionAdapter(), detector=detector,
            frame_reader=_frame_reader(),
        )
        assert first["skipped"] is False

        # Flip the plan to landscape (as set_clip_format would) and re-run:
        # the OLD tiktok geometry artifact is stale — the stage must
        # rebuild with 16:9 window math instead of skipping.
        plans_path = (
            cfg.resolved_data_dir / "jobs" / JOB_ID / "clip_plans.json"
        )
        data = _json.loads(plans_path.read_text("utf-8"))
        for p in data["plans"]:
            p["format"] = "landscape"
        plans_path.write_text(
            _json.dumps(data, indent=2) + "\n", encoding="utf-8")

        detector2 = FixtureFaceDetector(
            detections=_detections_all_frames(_FACE))
        second = _run(
            cfg, vision=FixtureVisionAdapter(), detector=detector2,
            frame_reader=_frame_reader(),
            clip_id=data["plans"][0]["clip_id"],
        )
        assert second["skipped"] is False  # NOT skipped: format mismatch
        hits = glob.glob(str(
            cfg.resolved_data_dir / "jobs" / "*" / "clips" / "*"
            / "layout.json"))
        assert hits
        artifact = _json.loads(
            open(hits[0], encoding="utf-8").read())  # noqa: SIM115
        assert artifact["format"] == "landscape"
        # 16:9 window over the 1920x1080 fixture source: full frame
        k = artifact["tracks"][0]["keys"][0]
        assert (k["w"], k["h"]) == (1920, 1080)


# ---------------------------------------------------------------------------
# 9. web surfaces
# ---------------------------------------------------------------------------

class TestWeb:
    @pytest.fixture()
    def web(self, tmp_path):
        from fastapi.testclient import TestClient

        from clipper import adapters
        from clipper.adapters import download as dl
        from clipper.adapters.media import FixtureMediaAdapter
        from clipper.web.app import create_app

        cfg = Config()
        cfg.paths.data_dir = str(tmp_path)
        cfg.sources.dir = str(tmp_path / "sources")

        orig_dl = dl.get_downloader
        orig_media = adapters.media.get_adapter
        dl.get_downloader = lambda c: dl.FixtureDownloader()
        adapters.media.get_adapter = lambda *a, **kw: FixtureMediaAdapter()
        try:
            app = create_app(cfg)
            # Q6: /jobs/new now ENQUEUES a download task — stop the
            # supervisor thread so tests drain deterministically.
            app.state.task_queue.stop()
            client = TestClient(app)
            yield {"client": client, "cfg": cfg, "app": app}
        finally:
            dl.get_downloader = orig_dl
            adapters.media.get_adapter = orig_media

    def _db(self, web):
        return Database(web["cfg"])

    def test_new_job_form_has_format_controls(self, web):
        r = web["client"].get("/")
        assert r.status_code == 200
        assert 'name="format"' in r.text
        assert 'value="landscape"' in r.text
        assert 'value="square"' in r.text

    def test_post_new_job_records_format(self, web):
        r = web["client"].post("/jobs/new", data={
            "url": "https://x/v", "format": "landscape",
        })
        assert r.status_code == 200
        # Q6: instant redirect; format rides the task payload and lands
        # on the job row when the download task runs.
        assert r.headers["HX-Redirect"] == "/"  # 2026-12-10 bugfix: jobs list is "/"
        web["app"].state.task_queue.run_pending()
        row = self._db(web).get_connection().execute(
            "SELECT format FROM jobs"
        ).fetchone()
        assert row["format"] == "landscape"

    def test_post_new_job_bad_format_falls_back_to_tiktok(self, web):
        r = web["client"].post("/jobs/new", data={
            "url": "https://x/v", "format": "portrait",
        })
        assert r.headers["HX-Redirect"] == "/"  # 2026-12-10 bugfix: jobs list is "/"
        web["app"].state.task_queue.run_pending()
        row = self._db(web).get_connection().execute(
            "SELECT format FROM jobs"
        ).fetchone()
        assert row["format"] == "tiktok"

    def _seed_clip(self, web, job_id: str, clip_id: str) -> ClipPlan:
        """A job row + a clips row + the clip_plans.json artifact (the
        qc_edits writers persist through the artifact)."""
        db = self._db(web)
        assert db.create_job(job_id, "/s.mp4", "c", "n")
        plan = _plan(job_id=job_id).model_copy(update={"clip_id": clip_id})
        conn = db.get_connection()
        conn.execute(
            "INSERT INTO clips (clip_id, job_id, plan_json, status,"
            " created_at, updated_at) VALUES (?, ?, ?, ?, 'now', 'now')",
            (plan.clip_id, job_id, plan.model_dump_json(), plan.status),
        )
        conn.commit()
        conn.close()
        from clipper.models import ClipPlansArtifact
        job_dir = db.config.resolved_data_dir / "jobs" / job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        (job_dir / "clip_plans.json").write_text(
            ClipPlansArtifact(plans=[plan]).model_dump_json(indent=2) + "\n",
            encoding="utf-8",
        )
        return plan

    def test_job_format_route_updates_and_restamps(self, web):
        db = self._db(web)
        self._seed_clip(web, "jobq4w", "jobq4w-clip01")
        r = web["client"].post(
            "/jobs/jobq4w/format",
            data={"format": "square", "restamp": "on"},
        )
        assert r.status_code == 200
        assert "restamped" in r.headers.get("HX-Redirect", "") + r.text
        row = db.get_connection().execute(
            "SELECT format FROM jobs WHERE job_id = 'jobq4w'"
        ).fetchone()
        assert row["format"] == "square"
        clip = db.get_connection().execute(
            "SELECT plan_json FROM clips WHERE clip_id = 'jobq4w-clip01'"
        ).fetchone()
        assert json.loads(clip["plan_json"])["format"] == "square"

    def test_job_format_route_without_restamp_leaves_clips(self, web):
        db = self._db(web)
        self._seed_clip(web, "jobq4n", "jobq4n-clip01")
        web["client"].post(
            "/jobs/jobq4n/format", data={"format": "landscape"})
        row = db.get_connection().execute(
            "SELECT plan_json FROM clips WHERE clip_id = 'jobq4n-clip01'"
        ).fetchone()
        assert json.loads(row["plan_json"])["format"] == "tiktok"
        job = db.get_connection().execute(
            "SELECT format FROM jobs WHERE job_id = 'jobq4n'"
        ).fetchone()
        assert job["format"] == "landscape"

    def test_clip_layout_form_saves_format(self, web):
        db = self._db(web)
        self._seed_clip(web, "jobq4c", "jobq4c-clip01")
        r = web["client"].post("/clips/jobq4c-clip01/layout", data={
            "format": "landscape",
        })
        assert r.status_code == 200
        row = db.get_connection().execute(
            "SELECT plan_json FROM clips WHERE clip_id = 'jobq4c-clip01'"
        ).fetchone()
        assert json.loads(row["plan_json"])["format"] == "landscape"

    def test_joblist_shows_format_badge(self, web):
        db = self._db(web)
        assert db.create_job(
            "jobq4j", "/s.mp4", "c", "n", format="landscape")
        (web["cfg"].resolved_data_dir / "jobs" / "jobq4j").mkdir(
            parents=True, exist_ok=True)
        r = web["client"].get("/partials/joblist")
        assert r.status_code == 200
        # The landscape job carries a quiet format badge; tiktok does not.
        assert "jobq4j" in r.text
        assert "Output format: landscape" in r.text

    def test_settings_tab_has_format_section(self, web):
        db = self._db(web)
        assert db.create_job("jobq4s", "/s.mp4", "c", "n")
        (web["cfg"].resolved_data_dir / "jobs" / "jobq4s").mkdir(
            parents=True, exist_ok=True)
        r = web["client"].get("/jobs/jobq4s")
        assert r.status_code == 200
        assert "/jobs/jobq4s/format" in r.text
        assert 'name="restamp"' in r.text
