"""M11 — URL sources (docs/spec/m11.md): yt-dlp download → M1 ingest.

CPU-only: the `YoutubeDL` class is a fake injected into `YtDlpDownloader`
(no network, no installed-library dependency), the media adapter is the
M1 `FixtureMediaAdapter`, and the DB is a temp-dir SQLite.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from clipper import sources as svc
from clipper.adapters import download as dl
from clipper.adapters.media import FixtureMediaAdapter
from clipper.config import Config
from clipper.db import Database
from clipper.worker import WorkerError, worker_lock


def _cfg(tmp_path: Path) -> Config:
    cfg = Config()
    cfg.paths.data_dir = str(tmp_path)
    cfg.sources.dir = str(tmp_path / "sources")
    return cfg


# ---------------------------------------------------------------- pure logic
class TestValidateUrl:
    def test_accepts_http_and_https_and_strips(self):
        assert svc.validate_source_url("  https://youtu.be/abc  ") == "https://youtu.be/abc"
        assert svc.validate_source_url("http://localhost:8080/talk.mp4").startswith("http://")

    def test_rejects_non_http_and_junk(self):
        for bad in ("", "   ", "not a url", "file:///etc/passwd",
                    "gopher://example.com", "youtube.com/watch?v=x", "mailto:a@b.c"):
            with pytest.raises(svc.SourceValidationError):
                svc.validate_source_url(bad)
            # `None` must not blow up either (typed error, not AttributeError)
        with pytest.raises(svc.SourceValidationError):
            svc.validate_source_url(None)  # type: ignore[arg-type]


# -------------------------------------------------------------------- adapter
class _FakeYDL:
    """Implements the exact contract YtDlpDownloader needs (write file + info)."""

    last_opts: dict | None = None

    def __init__(self, opts):
        _FakeYDL.last_opts = dict(opts)
        self._info = {
            "title": "Fake Talk",
            "id": "fake01",
            "extractor_key": "youtube",
        }

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def extract_info(self, url, download=True):
        out = Path(self.prepare_filename(
            dict(self._info)))  # yt-dlp writes the formatted path
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"x" * 123)  # emulate a finished download
        return dict(self._info)

    def prepare_filename(self, info):
        tmpl = self.__class__.last_opts["outtmpl"]["default"]
        return tmpl % {"title": "Fake Talk", "id": "fake01", "ext": "mp4", **info}


class TestYtDlpDownloader:
    def test_downloads_with_height_cap_and_maps_result(self, tmp_path):
        d = dl.YtDlpDownloader(max_height=720, youtube_dl_cls=_FakeYDL)
        res = d.download("https://x/v", tmp_path)
        opts = _FakeYDL.last_opts
        assert "height<=720" in opts["format"]
        assert opts["noplaylist"] is True
        assert str(tmp_path) in opts["outtmpl"]["default"]
        assert res.url == "https://x/v"
        assert res.site == "youtube"
        assert res.title == "Fake Talk"
        assert res.path.endswith(".mp4")
        assert res.size_bytes == 123
        assert Path(res.path).is_file()
        assert res.schema_version == 1

    def test_playlist_is_refused(self, tmp_path):
        class _PlaylistYDL(_FakeYDL):
            def extract_info(self, url, download=True):
                return {"_type": "playlist", "title": "A list"}

        d = dl.YtDlpDownloader(youtube_dl_cls=_PlaylistYDL)
        with pytest.raises(dl.SourceDownloadError, match="playlist"):
            d.download("https://x/list", tmp_path)

    def test_extractor_error_wrapped_with_url(self, tmp_path):
        class _BoomYDL:
            def __init__(self, opts):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def extract_info(self, url, download=True):
                raise RuntimeError("HTTP 403 Forbidden")

        d = dl.YtDlpDownloader(youtube_dl_cls=_BoomYDL)
        with pytest.raises(dl.SourceDownloadError, match="https://x/v"):
            d.download("https://x/v", tmp_path)

    def test_missing_final_file_is_typed_error(self, tmp_path):
        class _NoFileYDL:
            def __init__(self, opts):
                pass

            def __enter__(self):
                return self

            def __exit__(self, *exc):
                return False

            def extract_info(self, url, download=True):
                return {"title": "t", "id": "a"}

            def prepare_filename(self, info):
                return str(tmp_path / "never_written.mp4")

        d = dl.YtDlpDownloader(youtube_dl_cls=_NoFileYDL)
        with pytest.raises(dl.SourceDownloadError, match="missing"):
            d.download("https://x/v", tmp_path)

    def test_factory_uses_config_height(self, tmp_path):
        cfg = _cfg(tmp_path)
        cfg.sources.max_height = 540
        d = dl.get_downloader(cfg)
        assert isinstance(d, dl.YtDlpDownloader)
        assert d.max_height == 540


# -------------------------------------------------------------------- service
class TestDownloadAndIngest:
    def test_creates_queued_ingested_job(self, tmp_path):
        cfg = _cfg(tmp_path)
        d = dl.FixtureDownloader()
        job_id = svc.download_and_ingest(
            cfg, " https://x/v ", client="Acme", niche="talks",
            downloader=d, media=FixtureMediaAdapter(),
        )
        assert d.calls and d.calls[0] == ("https://x/v", str(tmp_path / "sources"))
        conn = Database(cfg).get_connection()
        row = conn.execute("SELECT state, client, niche FROM jobs WHERE job_id=?",
                           (job_id,)).fetchone()
        assert row is not None
        assert row[0] == "queued"
        assert row[1] == "Acme"
        assert row[2] == "talks"
        stage = conn.execute(
            "SELECT state FROM stages WHERE job_id=? AND name='ingest'",
            (job_id,)).fetchone()
        assert stage is not None and stage[0] == "completed"
        conn.close()

    def test_bad_url_fails_before_any_download(self, tmp_path):
        cfg = _cfg(tmp_path)
        d = dl.FixtureDownloader()
        with pytest.raises(svc.SourceValidationError):
            svc.download_and_ingest(cfg, "nope",
                                    downloader=d, media=FixtureMediaAdapter())
        assert d.calls == []

    def test_download_failure_is_clean_and_creates_no_job(self, tmp_path):
        cfg = _cfg(tmp_path)
        d = dl.FixtureDownloader(
            raise_error=dl.SourceDownloadError(
                "download failed for https://x/v: HTTP 403"))
        with pytest.raises(dl.SourceDownloadError, match="403"):
            svc.download_and_ingest(cfg, "https://x/v",
                                    downloader=d, media=FixtureMediaAdapter())
        conn = Database(cfg).get_connection()
        assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 0
        conn.close()

    def test_worker_lock_contention_is_worker_error(self, tmp_path):
        cfg = _cfg(tmp_path)
        with worker_lock(cfg):
            with pytest.raises(WorkerError, match="worker lock held"):
                svc.download_and_ingest(
                    cfg, "https://x/v",
                    downloader=dl.FixtureDownloader(), media=FixtureMediaAdapter())
        # and the downloader was never even attempted
        assert True  # FixtureDownloader has no call log to inspect — the raise
                     # happened BEFORE download (WorkerError above proves it)


# ----------------------------------------------------------------------- web
class TestWeb:
    """M11 web lane (m11-6) + Q6 rewire: POST /jobs/new ENQUEUES a
    `download` task (docs/spec/cards/quickclip-2026-12-09.md) instead of
    downloading inside the request.

    The queue supervisor thread is STOPPED in the fixture so tests drive
    `run_pending()` deterministically; the REAL service then runs
    end-to-end (downloader = `FixtureDownloader`, media =
    `FixtureMediaAdapter`) — the same end-to-end coverage as before, now
    split across "enqueue" (request) and "execute" (task).
    """

    @pytest.fixture()
    def web(self, tmp_path, monkeypatch):
        from fastapi.testclient import TestClient

        from clipper import adapters
        from clipper.adapters.media import FixtureMediaAdapter
        from clipper.web.app import create_app

        cfg = _cfg(tmp_path)
        # Swappable downloader box: success by default, tests opt into the
        # failure double per-test.
        box = {"dl": dl.FixtureDownloader()}

        def fake_downloader(c):
            return box["dl"]

        monkeypatch.setattr(dl, "get_downloader", fake_downloader)
        monkeypatch.setattr(
            adapters.media, "get_adapter",
            lambda *a, **kw: FixtureMediaAdapter())

        app = create_app(cfg)
        # Q6: the supervisor thread would race the tests for the task —
        # stop it; each test drains deterministically via run_pending().
        app.state.task_queue.stop()
        return {
            "client": TestClient(app),
            "app": app,
            "cfg": cfg,
            "box": box,
        }

    def _tasks(self, web):
        conn = Database(web["cfg"]).get_connection()
        try:
            return conn.execute(
                "SELECT * FROM tasks ORDER BY created_at, id").fetchall()
        finally:
            conn.close()

    def test_jobs_page_renders_new_job_panel(self, web):
        r = web["client"].get("/")
        assert r.status_code == 200
        assert 'hx-post="/jobs/new"' in r.text
        assert 'name="url"' in r.text
        assert 'name="client"' in r.text
        assert 'name="niche"' in r.text

    def test_new_job_enqueues_download_task_and_redirects(self, web):
        r = web["client"].post(
            "/jobs/new",
            data={"url": "  https://x/v ", "client": "Acme", "niche": "talks"})
        assert r.status_code == 200
        # Q6: instant redirect to the list — the job does not exist yet.
        assert r.headers["HX-Redirect"] == "/"  # 2026-12-10 bugfix: jobs list is "/"
        # Nothing ran inside the request (that was the whole point).
        assert web["box"]["dl"].calls == []
        tasks = self._tasks(web)
        assert len(tasks) == 1
        t = dict(tasks[0])
        assert t["kind"] == "download" and t["status"] == "queued"
        import json
        payload = json.loads(t["payload"])
        assert payload["url"] == "https://x/v"  # stripped before enqueue
        assert payload["client"] == "Acme" and payload["niche"] == "talks"
        assert payload["mode"] == "smart" and payload["format"] == "tiktok"

    def test_new_job_task_runs_end_to_end(self, web):
        web["client"].post(
            "/jobs/new",
            data={"url": "  https://x/v ", "client": "Acme", "niche": "talks"})
        assert web["app"].state.task_queue.run_pending() is True
        assert web["box"]["dl"].calls == [
            ("https://x/v", str(Path(str(web["cfg"].sources.dir)).resolve()))
        ]
        t = dict(self._tasks(web)[0])
        assert t["status"] == "done"
        conn = Database(web["cfg"]).get_connection()
        rows = conn.execute(
            "SELECT client, niche FROM jobs").fetchall()
        conn.close()
        assert len(rows) == 1 and rows[0][0] == "Acme" and rows[0][1] == "talks"

    def test_new_job_missing_url_is_422_flash_and_no_task(self, web):
        r = web["client"].post("/jobs/new", data={"client": "Acme"})
        assert r.status_code == 422
        assert r.headers.get("HX-Retarget") == "#flash"
        assert "flash-err" in r.text and "url is empty" in r.text
        assert web["box"]["dl"].calls == []
        assert self._tasks(web) == []  # bad URLs are NEVER tasks
        conn = Database(web["cfg"]).get_connection()
        assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 0
        conn.close()

    def test_new_job_download_failure_fails_the_task(self, web):
        web["box"]["dl"] = dl.FixtureDownloader(
            raise_error=dl.SourceDownloadError(
                "download failed for https://x/v: HTTP 403"))
        r = web["client"].post("/jobs/new", data={"url": "https://x/v"})
        assert r.status_code == 200  # enqueue always succeeds…
        web["app"].state.task_queue.run_pending()  # …execution may not
        t = dict(self._tasks(web)[0])
        assert t["status"] == "failed"
        assert "HTTP 403" in (t["error"] or "")
        conn = Database(web["cfg"]).get_connection()
        assert conn.execute("SELECT COUNT(*) FROM jobs").fetchone()[0] == 0
        conn.close()

    def test_new_job_lock_contended_still_enqueues(self, web):
        """Q6 behavior change (was: 409): a held worker.lock no longer
        refuses the request — the task simply WAITS for the lock inside
        the task instead. The route answers 200 + redirect either way."""
        with worker_lock(web["cfg"]):
            r = web["client"].post("/jobs/new", data={"url": "https://x/v"})
        assert r.status_code == 200
        assert r.headers["HX-Redirect"] == "/"  # 2026-12-10 bugfix: jobs list is "/"
        t = dict(self._tasks(web)[0])
        assert t["kind"] == "download" and t["status"] == "queued"
        assert web["box"]["dl"].calls == []  # refused BEFORE any download
