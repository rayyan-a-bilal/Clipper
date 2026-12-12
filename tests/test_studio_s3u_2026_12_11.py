"""S3U — local file upload intake backend (card studio-redesign-2026-12-11
§Lane S3U, user decision D3).

A local video file POSTed as multipart at intake is validated (extension
allowlist + size cap, config knobs), spooled under the sources root with a
SERVER-DERIVED filename (downloads-card D1 discipline — the user-supplied
name never touches the filesystem), then enqueued as a durable task whose
runner hands the file to the SAME M1 `run_ingest` path the URL lane uses.

Pinned here:
1. config knobs + defaults (`sources.upload_max_mb`, `upload_extensions`);
2. the pure validator (`validate_upload_name`);
3. the route contract (T1b re-aim — POST /api/ui/jobs/upload) — success
   200 JSON {ok, task, redirect}, oversized/wrong-type 422 with
   actionable text and NOTHING left behind (no staged file, no task);
4. server-derived storage names (hostile filenames contained);
5. end-to-end: task runner → job queued → ingest via the fixture media
   adapter; knobs (mode/format) ride the task payload like the URL lane;
6. failure discipline: a failed ingest removes the staged file, never
   orphans it, and fails the TASK (not the request — the request already
   answered instantly, Q6).

CPU-only: fixture media adapter, no ffmpeg, no network.
"""

# ruff: noqa: F811
from __future__ import annotations

from pathlib import Path

import pytest

from clipper import sources as svc
from clipper.config import Config


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)


# ---------------------------------------------------------------------------
# 1. config knobs
# ---------------------------------------------------------------------------


def test_config_knobs_exist_with_defaults():
    cfg = Config()
    assert cfg.sources.upload_max_mb == 4096
    assert "mp4" in cfg.sources.upload_extensions
    assert "exe" not in cfg.sources.upload_extensions


# ---------------------------------------------------------------------------
# 2. pure validator
# ---------------------------------------------------------------------------


class TestValidateUploadName:
    def test_accepts_allowed_extensions_case_insensitively(self):
        assert svc.validate_upload_name("Talk.MP4") == "mp4"
        assert svc.validate_upload_name("clip.mov") == "mov"

    def test_rejects_empty_missing_and_disallowed(self):
        for bad in (None, "", "   ", "noext", "evil.exe", "a.sh", "movie.mkv.exe"):
            with pytest.raises(svc.SourceValidationError, match=r"[aA]"):
                svc.validate_upload_name(bad)
        # the message must be ACTIONABLE (names the allowed set)
        with pytest.raises(svc.SourceValidationError) as ei:
            svc.validate_upload_name("evil.exe")
        assert "mp4" in str(ei.value)


# ---------------------------------------------------------------------------
# 3/4/5/6 — route + storage + end-to-end + failure discipline
# ---------------------------------------------------------------------------


@pytest.fixture
def web(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from clipper import adapters
    from clipper.adapters.download import FixtureDownloader
    from clipper.adapters.media import FixtureMediaAdapter
    from clipper.web.app import create_app

    cfg = Config()
    cfg.paths.data_dir = str(tmp_path)
    cfg.sources.dir = str(tmp_path / "sources")
    monkeypatch.setattr(
        "clipper.adapters.download.get_downloader", lambda c: FixtureDownloader()
    )
    monkeypatch.setattr(
        adapters.media, "get_adapter", lambda *a, **kw: FixtureMediaAdapter()
    )
    app = create_app(cfg)
    app.state.task_queue.stop()  # drain deterministically via run_pending
    return {"client": TestClient(app), "app": app, "cfg": cfg}


def _upload(tc, filename="talk.mp4", payload=b"\x00fake-video", **form_fields):
    """T1b re-aim: the classic POST /jobs/upload is deleted — the JSON
    mirror POST /api/ui/jobs/upload (same multipart passthrough) is the
    only upload surface."""
    return tc.post(
        "/api/ui/jobs/upload",
        files={"file": (filename, payload, "video/mp4")},
        data=form_fields,
    )


def _staged(cfg):
    d = Path(cfg.sources.dir)
    return sorted(d.glob("upload_*")) if d.exists() else []


def _tasks(app):
    conn = app.state.db.get_connection()
    rows = conn.execute("SELECT * FROM tasks ORDER BY created_at").fetchall()
    conn.close()
    return rows


class TestUploadRoute:
    def test_success_answers_json_and_spools_with_server_derived_name(self, web):
        r = _upload(
            web["client"],
            filename="my movie (final) v2.MP4",  # hostile-ish name, allowed ext
            client="Acme",
            niche="talks",
        )
        assert r.status_code == 200
        body = r.json()
        assert body["ok"] is True and body["redirect"] == "/" and body["task"]
        staged = _staged(web["cfg"])
        assert len(staged) == 1
        # server-derived name ONLY — the user-supplied name never lands
        name = staged[0].name
        assert name.startswith("upload_") and name.endswith(".mp4")
        assert "my movie" not in name and "(" not in name
        assert staged[0].read_bytes() == b"\x00fake-video"

    def test_oversized_rejected_422_actionable_nothing_left(self, web, monkeypatch):
        monkeypatch.setattr(web["cfg"].sources, "upload_max_mb", 1, raising=False)
        r = _upload(web["client"], payload=b"x" * (2 * 1024 * 1024))
        assert r.status_code == 422
        err = r.json()["error"]
        assert "cap" in err.lower() or "large" in err.lower()
        assert _staged(web["cfg"]) == []
        assert _tasks(web["app"]) == []

    def test_wrong_type_rejected_422_actionable_nothing_left(self, web):
        r = _upload(web["client"], filename="evil.exe")
        assert r.status_code == 422
        assert "mp4" in r.json()["error"]  # names the allowed set
        assert _staged(web["cfg"]) == []
        assert _tasks(web["app"]) == []

    def test_missing_file_part_rejected_422(self, web):
        r = web["client"].post("/api/ui/jobs/upload", data={"client": "x"})
        assert r.status_code == 422
        assert _tasks(web["app"]) == []

    def test_end_to_end_task_runner_creates_ingested_job(self, web):
        r = _upload(web["client"], mode="quick", captions="no", format="square")
        assert r.json()["redirect"] == "/"
        rows = _tasks(web["app"])
        assert len(rows) == 1 and rows[0]["kind"] == "upload"
        web["app"].state.task_queue.run_pending()
        conn = web["app"].state.db.get_connection()
        job = conn.execute("SELECT * FROM jobs").fetchone()
        assert job is not None and job["state"] == "queued"
        assert job["mode"] == "quick" and job["captions"] == 0
        assert job["format"] == "square"
        # the job's source IS the staged upload (same M1 ingest path)
        assert Path(job["source_path"]).name.startswith("upload_")
        assert Path(job["source_path"]).exists()
        task = conn.execute("SELECT * FROM tasks").fetchone()
        assert task["status"] == "done"
        conn.close()

    def test_failed_ingest_removes_staged_file_and_fails_task(self, web, monkeypatch):
        from clipper.stages import StageError

        monkeypatch.setattr(
            svc, "run_ingest",
            lambda **kw: (_ for _ in ()).throw(StageError("probe exploded")),
        )
        r = _upload(web["client"])
        assert r.status_code == 200  # request already answered (Q6)
        assert len(_staged(web["cfg"])) == 1
        web["app"].state.task_queue.run_pending()
        assert _staged(web["cfg"]) == []  # orphan cleaned
        rows = _tasks(web["app"])
        assert rows[0]["status"] == "failed"
        assert "probe exploded" in (rows[0]["error"] or "")
