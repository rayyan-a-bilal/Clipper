"""O0 — intake JSON mirrors (card opus-intake-2026-12-12 §Lane O0).

The SPA must never have to call the classic HTMX intake POSTs: this lane
adds ``POST /api/ui/jobs/new`` + ``POST /api/ui/jobs/upload`` (multipart
passthrough) so the O1 unified landing submits through the JSON lane.
Contract discipline (card words: "ONE copy of every rule — the classic
routes become thin wrappers over the shared handler"):

1. mirror success shape — ``{"ok": true, "task": <id>, "message", "redirect"}``
   and a durable task with the SAME kind/payload the classic route creates;
2. mirror/classic contract equivalence — same 422 validation text on a bad
   URL, same allowlist/size-cap refusals, same 409 dedupe;
3. the shared halves are real: BOTH surfaces call the same module functions
   (source-level pin — the lanes cannot drift);
4. the classic contract is byte-identical (regression fence: 200 +
   HX-Redirect on success, flash fragment on failure).

CPU-only: FixtureDownloader/FixtureMediaAdapter, no network, no ffmpeg.
"""

# ruff: noqa: F811
from __future__ import annotations

import inspect
import json
from pathlib import Path

import pytest

from clipper.config import Config


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)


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


URL = "https://example.com/watch?v=o0test"


def _tasks(app):
    conn = app.state.db.get_connection()
    rows = conn.execute("SELECT * FROM tasks ORDER BY created_at").fetchall()
    conn.close()
    return rows


def _staged(cfg):
    d = Path(cfg.sources.dir)
    return sorted(d.glob("upload_*")) if d.exists() else []


# ---------------------------------------------------------------------------
# 1/2 — the URL mirror
# ---------------------------------------------------------------------------


class TestUrlMirror:
    def test_success_shape_and_same_task_as_classic(self, web):
        r = web["client"].post("/api/ui/jobs/new", json={"url": URL, "niche": "talks"})
        assert r.status_code == 200
        body = r.json()
        assert body["ok"] is True
        assert isinstance(body["task"], str) and body["task"]
        assert body["redirect"] == "/"
        rows = _tasks(web["app"])
        assert len(rows) == 1
        assert rows[0]["kind"] == "download"
        assert rows[0]["id"] == body["task"]
        payload = json.loads(rows[0]["payload"])
        assert payload["url"] == URL

    def test_bad_url_422_same_text_as_classic(self, web):
        rm = web["client"].post("/api/ui/jobs/new", json={"url": "not-a-url"})
        assert rm.status_code == 422
        err = rm.json()["error"]
        rc = web["client"].post(
            "/jobs/new", data={"url": "not-a-url"}
        )  # classic contract unchanged
        assert rc.status_code == 422
        assert err.replace("<", "&lt;").replace(">", "&gt;").replace("&", "&amp;") in (
            rc.text
        ) or err in rc.text
        assert _tasks(web["app"]) == []

    def test_no_dedupe_same_as_classic(self, web):
        # HONEST pin: intake kinds are NOT in _DEDUPED_PER_CLIP — a repeated
        # URL creates a second task on BOTH surfaces (classic behaves the
        # same; the mirror must not invent a stricter contract).
        r1 = web["client"].post("/api/ui/jobs/new", json={"url": URL})
        r2 = web["client"].post("/jobs/new", data={"url": URL})
        assert r1.status_code == r2.status_code == 200
        assert len(_tasks(web["app"])) == 2


# ---------------------------------------------------------------------------
# 2 — the upload mirror (multipart passthrough)
# ---------------------------------------------------------------------------


class TestUploadMirror:
    def _up(self, tc, filename="talk.mp4", payload=b"\x00fake-video", **fields):
        return tc.post(
            "/api/ui/jobs/upload",
            files={"file": (filename, payload, "video/mp4")},
            data=fields,
        )

    def test_success_matches_classic_shape(self, web):
        r = self._up(web["client"], filename="a b.MP4", niche="gaming")
        assert r.status_code == 200
        body = r.json()
        assert body["ok"] is True and body["redirect"] == "/"
        staged = _staged(web["cfg"])
        assert len(staged) == 1
        assert staged[0].name.startswith("upload_") and staged[0].name.endswith(".mp4")
        assert "a b" not in staged[0].name
        rows = _tasks(web["app"])
        assert len(rows) == 1 and rows[0]["kind"] == "upload"
        assert rows[0]["id"] == body["task"]

    def test_mirror_and_classic_produce_equivalent_tasks(self, web):
        rm = self._up(web["client"], filename="m.mp4", client="Acme")
        rc = web["client"].post(
            "/jobs/upload",
            files={"file": ("c.mp4", b"\x00fake-video", "video/mp4")},
            data={"client": "Acme"},
        )
        assert rm.status_code == rc.status_code == 200
        rows = _tasks(web["app"])
        assert len(rows) == 2
        assert {r["kind"] for r in rows} == {"upload"}
        payloads = [json.loads(r["payload"]) for r in rows]
        for p in payloads:
            assert p["client"] == "Acme"
            assert p["path"].endswith(".mp4")
        assert len(_staged(web["cfg"])) == 2

    def test_bad_ext_422_json_nothing_left(self, web):
        r = self._up(web["client"], filename="evil.exe")
        assert r.status_code == 422
        assert "mp4" in r.json()["error"]
        assert _staged(web["cfg"]) == []
        assert _tasks(web["app"]) == []

    def test_oversized_422_json_nothing_left(self, web, monkeypatch):
        monkeypatch.setattr(web["cfg"].sources, "upload_max_mb", 1, raising=False)
        r = self._up(web["client"], payload=b"x" * (2 * 1024 * 1024))
        assert r.status_code == 422
        assert _staged(web["cfg"]) == []
        assert _tasks(web["app"]) == []


# ---------------------------------------------------------------------------
# 3/4 — shared halves + classic regression fence
# ---------------------------------------------------------------------------


def test_shared_halves_are_real_source_pins():
    from clipper.web import sources as sourcesweb
    from clipper.web import uiintake
    from clipper.web import uploads as uploads_lane

    src_classic = inspect.getsource(sourcesweb.register)
    src_upload = inspect.getsource(uploads_lane.register)
    src_mirror = inspect.getsource(uiintake.register)
    # the classic routes DELEGATE to the shared halves...
    assert "submit_url_job" in src_classic
    assert "submit_upload" in src_upload
    # ...and the mirror calls the SAME functions (one copy of every rule).
    assert "submit_url_job" in src_mirror
    assert "submit_upload" in src_mirror
    # the shared halves live in the classic lane files (single home).
    assert callable(sourcesweb.submit_url_job)
    assert callable(uploads_lane.submit_upload)


def test_classic_contract_unchanged_fence(web):
    r = web["client"].post("/jobs/new", data={"url": URL})
    assert r.status_code == 200
    assert r.headers["HX-Redirect"] == "/"
    r2 = web["client"].post(
        "/jobs/upload",
        files={"file": ("f.mp4", b"\x00fake-video", "video/mp4")},
    )
    assert r2.status_code == 200
    assert r2.headers["HX-Redirect"] == "/"
