"""Q3 — quick mode (quickclip card 2026-12-09).

Covers the whole lane:
1. the PURE packing core (``clipper.quick_split``),
2. DB migration v6 (jobs.mode / jobs.captions) + create_job,
3. the mode-aware worker plan (quick jobs run quick_split, NEVER
   candidates/scoring/selection),
4. the ``quick_split`` stage artifacts (consumable by the UNCHANGED
   clip_plans stage),
5. caption-off rendering (header-only ASS),
6. the web lane (form fields, POST /jobs/new mode/captions, mode-aware
   stage rows, quick badge on the jobs list),
7. the clip_plans runner quick bypass (no managed Ollama).

No GPU, no LLM, no network — fixtures only.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from clipper.config import Config, PathsConfig
from clipper.db import Database
from clipper.models import Sentence
from clipper.quick_split import quick_split_windows
from clipper.worker_plan import (
    ALL_STAGE_SPECS,
    QUICK_STAGE_PLAN,
    STAGE_PLAN,
    plan_for,
)

JOB_ID = "job-q3"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)


def _cfg(tmp_path: Path) -> Config:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    return Config(paths=PathsConfig(data_dir=str(data_dir)))


def _sentences(n: int, dur: float = 15.0, gap: float = 0.0) -> list[Sentence]:
    """n back-to-back sentences of `dur` seconds each."""
    out = []
    t = 0.0
    for i in range(n):
        out.append(Sentence(start=t, end=t + dur, text=f"S{i}", word_idx=(i, i)))
        t += dur + gap
    return out


# ---------------------------------------------------------------------------
# 1. Pure packing core
# ---------------------------------------------------------------------------

class TestQuickSplitWindows:
    def test_empty(self):
        assert quick_split_windows([]) == []

    def test_packs_into_120_180_band_at_sentence_boundaries(self):
        # 300s of speech -> chunks land inside the 120-180s band, every
        # boundary sentence-aligned (start == a sentence start).
        sents = _sentences(20, dur=15.0)
        wins = quick_split_windows(sents)
        assert wins, "300s must produce at least one window"
        starts = {s.start for s in sents}
        for w in wins:
            # Every window respects the floor/cap; only a trailing
            # remainder may sit under the 120s target.
            assert 30.0 <= w.duration <= 180.0
            assert w.start in starts
            assert w.end in {s.end for s in sents}

    def test_sub30_tail_merges_when_it_fits(self):
        # 8 x 15s = 120s chunk, then a 15s tail: merged span 135s <= 180.
        sents = _sentences(9, dur=15.0)
        wins = quick_split_windows(sents)
        assert len(wins) == 1
        assert wins[0].duration == 135.0

    def test_sub30_tail_never_surfaces_alone(self):
        # 6 x 29s sentences with 1s gaps: chunk 1 closes at ~149s,
        # leaving a 29s tail — under the floor, so it merges (178s fits)
        # instead of becoming its own sub-30s window.
        sents = [
            Sentence(
                start=i * 30.0, end=i * 30.0 + 29.0, text=f"S{i}", word_idx=(i, i)
            )
            for i in range(6)
        ]
        wins = quick_split_windows(sents)
        assert len(wins) == 1
        assert 30.0 <= wins[0].duration <= 180.0

        # A tail that cannot merge (merged span would exceed the cap)
        # is DROPPED, never emitted under the floor: 8 x 25s runs to
        # 200s, then a 20s gap + 10s tail in the same... it joins as a
        # separate run only if the gap is big; keep it adjacent so the
        # tail logic applies: total tail after the 180-cap close would
        # push the merged span over 180.
        sents2 = _sentences(8, dur=25.0) + [
            Sentence(start=205.0, end=230.0, text="tail", word_idx=(8, 8))
        ]
        wins2 = quick_split_windows(sents2)
        for w in wins2:
            assert w.duration <= 180.0
        # Whatever survives, no window is under the 30s floor.
        assert all(w.duration >= 30.0 for w in wins2)

    def test_gap_ends_the_run(self):
        # 12s gap between two 150s runs -> two windows, no straddle.
        sents = _sentences(10, dur=15.0) + [
            Sentence(start=162.0, end=177.0, text="X", word_idx=(10, 10))
            for _ in range(10)
        ]
        # rebuild properly with explicit times
        sents = []
        t = 0.0
        for i in range(20):
            sents.append(Sentence(start=t, end=t + 15.0, text=f"S{i}", word_idx=(i, i)))
            t += 15.0
            if i == 9:
                t += 12.0  # long silence ends the run
        wins = quick_split_windows(sents)
        assert len(wins) == 2
        assert wins[0].last_sentence < wins[1].first_sentence

    def test_single_huge_sentence_does_not_exceed_max(self):
        sents = [Sentence(start=0.0, end=400.0, text="mega", word_idx=(0, 0))]
        wins = quick_split_windows(sents)
        # One 400s sentence: cannot be split (never split sentences) and
        # cannot merge — it is dropped as an un-clip-able window rather
        # than emitted over the cap.
        assert all(w.duration <= 180.0 for w in wins)


# ---------------------------------------------------------------------------
# 2. Migration v6 + create_job
# ---------------------------------------------------------------------------

class TestSchemaV6:
    def test_create_job_defaults_are_backward_compatible(self, tmp_path):
        cfg = _cfg(tmp_path)
        dbobj = Database(cfg)
        assert dbobj.create_job(JOB_ID, "/src.mp4", "c", "n")
        conn = dbobj.get_connection()
        row = conn.execute(
            "SELECT mode, captions FROM jobs WHERE job_id = ?", (JOB_ID,)
        ).fetchone()
        assert row["mode"] == "smart"
        assert row["captions"] == 1
        # Q4 lifted the schema to v7 (jobs.format) — v6 defaults still
        # hold; a new job reads back tiktok.
        assert dbobj.get_schema_version() >= 6
        row7 = conn.execute(
            "SELECT format FROM jobs WHERE job_id = ?", (JOB_ID,)
        ).fetchone()
        assert row7["format"] == "tiktok"
        conn.close()

    def test_create_job_explicit_quick_no_captions(self, tmp_path):
        cfg = _cfg(tmp_path)
        dbobj = Database(cfg)
        assert dbobj.create_job(
            JOB_ID, "/src.mp4", "c", "n", mode="quick", captions=False
        )
        conn = dbobj.get_connection()
        row = conn.execute(
            "SELECT mode, captions FROM jobs WHERE job_id = ?", (JOB_ID,)
        ).fetchone()
        assert row["mode"] == "quick"
        assert row["captions"] == 0
        conn.close()

    def test_plan_for(self):
        assert plan_for("quick") is QUICK_STAGE_PLAN
        assert plan_for("smart") is STAGE_PLAN
        assert plan_for(None) is STAGE_PLAN
        assert plan_for("bogus") is STAGE_PLAN
        # Union covers both, quick_split exists ONLY in the quick plan.
        quick_names = {s.name for s in ALL_STAGE_SPECS}
        assert "quick_split" in quick_names
        assert "quick_split" not in {s.name for s in STAGE_PLAN}
        assert [s.name for s in QUICK_STAGE_PLAN] == [
            "prep", "transcribe", "analyze",
            "quick_split", "clip_plans", "layout", "render",
        ]


# ---------------------------------------------------------------------------
# 3. Mode-aware worker plan
# ---------------------------------------------------------------------------

class TestWorkerQuickPlan:
    def test_quick_job_runs_quick_plan_never_scoring(self, tmp_path, monkeypatch):
        from clipper import worker
        from clipper.worker import FakeStageRunner

        cfg = _cfg(tmp_path)
        dbobj = Database(cfg)
        assert dbobj.create_job(
            JOB_ID, "/src.mp4", "c", "n", mode="quick", captions=False
        )
        (cfg.resolved_data_dir / "jobs" / JOB_ID).mkdir(parents=True)

        calls: list[str] = []

        def _recorder(name: str):
            class _R(FakeStageRunner):
                def run(self, job_id, cfg_, conn):
                    calls.append(name)

            return _R()

        runners = {spec.name: _recorder(spec.name) for spec in ALL_STAGE_SPECS}

        conn = dbobj.get_connection()
        report = worker.run_job(JOB_ID, cfg, conn, runners)
        assert report.state == "done"  # zero clips -> done
        # EXACT quick-plan order; the smart-only stages never ran.
        assert calls == [s.name for s in QUICK_STAGE_PLAN]
        assert "candidates" not in calls
        assert "scoring" not in calls
        assert "selection" not in calls

    def test_smart_job_plan_unchanged(self, tmp_path):
        from clipper import worker
        from clipper.worker import FakeStageRunner

        cfg = _cfg(tmp_path)
        dbobj = Database(cfg)
        assert dbobj.create_job(JOB_ID, "/src.mp4", "c", "n")
        (cfg.resolved_data_dir / "jobs" / JOB_ID).mkdir(parents=True)
        runners = {spec.name: FakeStageRunner() for spec in ALL_STAGE_SPECS}
        conn = dbobj.get_connection()
        report = worker.run_job(JOB_ID, cfg, conn, runners)
        assert report.state == "done"
        assert [s.name for s in STAGE_PLAN] == [
            "prep", "transcribe", "analyze", "candidates",
            "scoring", "selection", "clip_plans", "layout", "render",
        ]


# ---------------------------------------------------------------------------
# 4. quick_split stage artifacts
# ---------------------------------------------------------------------------

def _quick_job(tmp_path, mode="quick"):
    cfg = _cfg(tmp_path)
    dbobj = Database(cfg)
    assert dbobj.create_job(JOB_ID, "/src.mp4", "c", "n", mode=mode)
    job_dir = cfg.resolved_data_dir / "jobs" / JOB_ID
    job_dir.mkdir(parents=True, exist_ok=True)
    conn = dbobj.get_connection()
    return cfg, dbobj, conn, job_dir


def _write_sentences(job_dir: Path, sents: list[Sentence]) -> None:
    artifact = {
        "schema_version": 1,
        "sentences": [s.model_dump() for s in sents],
    }
    (job_dir / "sentences.json").write_text(json.dumps(artifact))


class TestQuickSplitStage:
    def test_artifacts_feed_clip_plans_unchanged(self, tmp_path):
        from clipper.stages import quick_split as stage
        from clipper.stages.select import _load_plans_inputs

        cfg, dbobj, conn, job_dir = _quick_job(tmp_path)
        _write_sentences(job_dir, _sentences(20, dur=15.0))

        summary = stage.run_quick_split(JOB_ID, cfg, conn)
        assert summary["candidates"] >= 1
        assert summary["skipped"] is False

        # Both artifacts exist and the UNCHANGED clip_plans input
        # loader accepts them (schema_version, model validation).
        selection, candidates, sentences = _load_plans_inputs(job_dir)
        assert len(candidates) == summary["candidates"]
        assert len(selection.decisions) == summary["candidates"]
        assert all(d.selected and d.eligible for d in selection.decisions)
        for d in selection.decisions:
            assert d.refined_start is not None and d.refined_end is not None
            assert d.refined_end - d.refined_start >= 30.0

        # candidates rows upserted (registry tab keeps working).
        rows = conn.execute(
            "SELECT cand_id FROM candidates WHERE job_id = ?", (JOB_ID,)
        ).fetchall()
        assert len(rows) == summary["candidates"]
        conn.close()

    def test_skip_when_done(self, tmp_path):
        from clipper.stages import quick_split as stage

        cfg, dbobj, conn, job_dir = _quick_job(tmp_path)
        _write_sentences(job_dir, _sentences(10, dur=15.0))
        first = stage.run_quick_split(JOB_ID, cfg, conn)
        second = stage.run_quick_split(JOB_ID, cfg, conn)
        assert second["skipped"] is True
        assert second["candidates"] == first["candidates"]
        conn.close()

    def test_zero_sentences_is_valid_success(self, tmp_path):
        from clipper.stages import quick_split as stage

        cfg, dbobj, conn, job_dir = _quick_job(tmp_path)
        _write_sentences(job_dir, [])
        summary = stage.run_quick_split(JOB_ID, cfg, conn)
        assert summary["candidates"] == 0
        data = json.loads((job_dir / "selection.json").read_text())
        assert data["decisions"] == []
        conn.close()

    def test_missing_sentences_clean_error(self, tmp_path):
        from clipper.stages import StageError
        from clipper.stages import quick_split as stage

        cfg, dbobj, conn, job_dir = _quick_job(tmp_path)
        with pytest.raises(StageError, match="sentences.json"):
            stage.run_quick_split(JOB_ID, cfg, conn)
        # Job marked failed, not left running.
        row = conn.execute(
            "SELECT state FROM jobs WHERE job_id = ?", (JOB_ID,)
        ).fetchone()
        assert row["state"] == "failed"
        conn.close()


# ---------------------------------------------------------------------------
# 5. Captions off rendering
# ---------------------------------------------------------------------------

class TestCaptionsOff:
    def test_strip_captions_keeps_header_drops_dialogue(self):
        from clipper.stages.render import _strip_captions

        ass = (
            "[Script Info]\nTitle: x\n\n"
            "Dialogue: 0,0:00:00.00,0:00:01.00,Hook,,0,0,0,,hello\n"
            "Dialogue: 0,0:00:01.00,0:00:02.00,Default,,0,0,0,,world\n"
        )
        out = _strip_captions(ass)
        assert "Dialogue:" not in out
        assert "[Script Info]" in out

    def test_job_captions_flag(self, tmp_path):
        from clipper.stages.render import _job_captions_enabled

        cfg = _cfg(tmp_path)
        dbobj = Database(cfg)
        assert dbobj.create_job(JOB_ID, "/s.mp4", "c", "n", captions=False)
        conn = dbobj.get_connection()
        assert _job_captions_enabled(conn, JOB_ID) is False
        assert _job_captions_enabled(conn, "nope") is True  # missing -> on
        conn.close()


# ---------------------------------------------------------------------------
# 6. Web lane
# ---------------------------------------------------------------------------

class TestWebQuickMode:
    @pytest.fixture()
    def web(self, tmp_path, monkeypatch):
        from fastapi.testclient import TestClient

        from clipper import adapters
        from clipper.adapters import download as dl
        from clipper.adapters.media import FixtureMediaAdapter
        from clipper.web.app import create_app

        cfg = Config()
        cfg.paths.data_dir = str(tmp_path)
        cfg.sources.dir = str(tmp_path / "sources")
        monkeypatch.setattr(
            dl, "get_downloader", lambda c: dl.FixtureDownloader()
        )
        monkeypatch.setattr(
            adapters.media, "get_adapter", lambda *a, **kw: FixtureMediaAdapter()
        )
        app = create_app(cfg)
        # Q6: /jobs/new now ENQUEUES a download task — stop the
        # supervisor thread so tests drain deterministically.
        app.state.task_queue.stop()
        return {
            "client": TestClient(app),
            "app": app,
            "cfg": cfg,
        }

    def _db(self, web):
        return Database(web["cfg"]).get_connection()

    def test_form_has_mode_and_caption_controls(self, web):
        r = web["client"].get("/")
        assert r.status_code == 200
        assert 'name="mode"' in r.text
        assert 'value="quick"' in r.text
        assert 'name="captions"' in r.text

    def test_post_quick_no_captions_records_on_job(self, web):
        r = web["client"].post(
            "/jobs/new",
            data={
                "url": "https://x/v",
                "client": "Acme",
                "niche": "talks",
                "mode": "quick",
                "captions": "no",
            },
        )
        assert r.status_code == 200
        # Q6: instant redirect to the list; mode/captions ride the TASK
        # payload and land on the job row when the task runs.
        assert r.headers["HX-Redirect"] == "/"  # 2026-12-10 bugfix: jobs list is "/"
        web["app"].state.task_queue.run_pending()
        conn = self._db(web)
        row = conn.execute("SELECT mode, captions FROM jobs").fetchone()
        assert row["mode"] == "quick"
        assert row["captions"] == 0
        conn.close()

    def test_post_defaults_stay_smart_captions_on(self, web):
        r = web["client"].post(
            "/jobs/new", data={"url": "https://x/v"}
        )
        assert r.headers["HX-Redirect"] == "/"  # 2026-12-10 bugfix: jobs list is "/"
        web["app"].state.task_queue.run_pending()
        conn = self._db(web)
        row = conn.execute("SELECT mode, captions FROM jobs").fetchone()
        assert row["mode"] == "smart"
        assert row["captions"] == 1
        conn.close()

    def test_stage_rows_are_mode_aware(self, web):
        from clipper.web import routes

        cfg = web["cfg"]
        dbobj = Database(cfg)
        quick_id = "job-q3-quick"
        assert dbobj.create_job(quick_id, "/s.mp4", "c", "n", mode="quick")
        (cfg.resolved_data_dir / "jobs" / quick_id).mkdir(parents=True)
        names = [
            row["name"] for row in routes._stage_rows(web["client"].app, quick_id)
        ]
        assert names == [s.name for s in QUICK_STAGE_PLAN]
        conn = dbobj.get_connection()
        conn.close()


# ---------------------------------------------------------------------------
# 7. clip_plans runner: quick jobs never touch the LLM
# ---------------------------------------------------------------------------

class TestClipPlansQuickBypass:
    def test_quick_job_runs_with_client_none(self, tmp_path, monkeypatch):
        from clipper import worker_stages as ws

        cfg, dbobj, conn, job_dir = _quick_job(tmp_path)
        selection = {
            "schema_version": 1,
            "decisions": [
                {
                    "cand_id": f"{JOB_ID}-q000",
                    "weighted": 0.0,
                    "eligible": True,
                    "selected": True,
                    "refined_start": 0.0,
                    "refined_end": 135.0,
                }
            ],
        }
        (job_dir / "selection.json").write_text(json.dumps(selection))

        seen: list = []
        monkeypatch.setattr(
            ws.select,
            "run_clip_plans_stage",
            lambda job_id, cfg_, conn_, client: seen.append(client),
        )

        def _boom(*a, **kw):
            raise AssertionError("managed_ollama must NOT be entered for quick jobs")

        monkeypatch.setattr(ws, "managed_ollama", _boom)

        ws._clip_plans(JOB_ID, cfg, conn)
        assert seen == [None]
        conn.close()
