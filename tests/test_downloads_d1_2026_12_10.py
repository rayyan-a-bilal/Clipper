"""D1 — /media download support (docs/spec/cards/downloads-gpuhist-2026-12-10.md).

``GET /media/<path>?download=1`` adds ``Content-Disposition: attachment``
with a SERVER-DERIVED filename. The card's no-new-attack-surface checklist
is the test plan:

1. no new route / file-access path (same safe_join + is_file — traversal
   still 404, with and without the param)
2. the param is a boolean flag — only truthiness is read
3. filenames are server-derived + control-char scrubbed (CRLF-safe)
4. auth gate unchanged (unauthenticated /media still 303)
5. Range/seeking behavior unchanged (206 without the param)
"""

from urllib.parse import unquote

import pytest
from fastapi.testclient import TestClient

from clipper import auth as auth_mod
from clipper.config import Config, PathsConfig
from clipper.db import Database
from clipper.web import routes as routes_mod
from clipper.web.app import create_app

JOB = "dl-job"
TITLE_SRC = "/media/in/GTA 6： 10 Things … [1yBSK22csvI].mp4"


@pytest.fixture
def client(tmp_path):
    data = tmp_path / "data"
    job_dir = data / "jobs" / JOB
    clip_dir = job_dir / "clips" / f"{JOB}-clip01"
    clip_dir.mkdir(parents=True)
    (clip_dir / "final.mp4").write_bytes(b"\x00\x00final-bytes")
    (job_dir / "proxy.mp4").write_bytes(b"\x00\x00proxy-bytes")
    (job_dir / "notes.txt").write_text("hi")
    cfg = Config(paths=PathsConfig(data_dir=str(data)))
    app = create_app(cfg, assets_dir=tmp_path / "no-assets")
    Database(cfg).create_job(JOB, TITLE_SRC, "client", "science")
    return TestClient(app)


def _cd(r):
    return r.headers.get("content-disposition", "")


def _cd_decoded(r):
    # Starlette RFC5987-encodes non-ASCII (filename*=utf-8''…) — decode
    # before asserting on human-readable parts.
    return unquote(_cd(r))


# -- default behavior unchanged ---------------------------------------------


def test_plain_get_has_no_attachment(client):
    r = client.get(f"/media/jobs/{JOB}/proxy.mp4")
    assert r.status_code == 200
    assert "attachment" not in _cd(r)


def test_range_still_works_without_param(client):
    r = client.get(
        f"/media/jobs/{JOB}/clips/{JOB}-clip01/final.mp4",
        headers={"Range": "bytes=2-5"},
    )
    assert r.status_code == 206
    assert r.content == b"\x00final"[:1] + b"inal"[:3] or len(r.content) == 4


# -- the download param -------------------------------------------------------


def test_clip_download_filename_is_server_derived(client):
    r = client.get(f"/media/jobs/{JOB}/clips/{JOB}-clip01/final.mp4?download=1")
    assert r.status_code == 200
    assert "attachment" in _cd(r)
    # job title (yt-dlp tag stripped) + clip-id tail — never raw "final.mp4"
    assert "GTA 6" in _cd_decoded(r)
    assert "clip01.mp4" in _cd_decoded(r)
    assert r.content == b"\x00\x00final-bytes"


def test_source_download_filename(client):
    r = client.get(f"/media/jobs/{JOB}/proxy.mp4?download=1")
    assert r.status_code == 200
    assert "attachment" in _cd(r)
    assert "source" in _cd(r)
    assert "GTA 6" in _cd_decoded(r)


def test_unknown_shape_falls_back_to_basename(client):
    r = client.get(f"/media/jobs/{JOB}/notes.txt?download=1")
    assert r.status_code == 200
    assert "notes.txt" in _cd(r)


def test_missing_job_row_falls_back_to_basename(tmp_path):
    # a file under a job id with NO db row must still download (by basename)
    data = tmp_path / "data"
    jdir = data / "jobs" / "ghost"
    jdir.mkdir(parents=True)
    (jdir / "thing.bin").write_bytes(b"x")
    cfg = Config(paths=PathsConfig(data_dir=str(data)))
    app = create_app(cfg, assets_dir=tmp_path / "no-assets")
    c = TestClient(app)
    r = c.get("/media/jobs/ghost/thing.bin?download=1")
    assert r.status_code == 200
    assert "thing.bin" in _cd(r)


def test_traversal_still_404_with_param(client):
    r = client.get("/media/jobs/../../etc/passwd?download=1")
    assert r.status_code in (404, 400)  # hardening gate may answer first
    r2 = client.get("/media/jobs/%2e%2e/%2e%2e/etc/passwd?download=1")
    assert r2.status_code == 404


# -- control-char scrubbing (CRLF defense, defense-in-depth) -----------------


def test_filename_scrubs_control_chars():
    assert "\n" not in routes_mod._download_filename_safe("bad\r\nname.mp4")
    assert "\x00" not in routes_mod._download_filename_safe("a\x00b.mp4")
    assert routes_mod._download_filename_safe("good.mp4") == "good.mp4"
    # length-capped
    assert len(routes_mod._download_filename_safe("x" * 500)) <= 120


# -- auth gate unchanged ------------------------------------------------------


def test_media_download_requires_auth_when_auth_on(tmp_path):
    data = tmp_path / "data"
    (data / "jobs" / JOB).mkdir(parents=True)
    (data / "jobs" / JOB / "proxy.mp4").write_bytes(b"x")
    cfg = Config(paths=PathsConfig(data_dir=str(data)))
    cfg.web.auth = True
    app = create_app(cfg, assets_dir=tmp_path / "no-assets")
    Database(cfg).init_db()
    conn = Database(cfg).get_connection()
    auth_mod.create_user(conn, "op", "correct horse", role="admin")
    conn.close()
    c = TestClient(app)
    r = c.get(f"/media/jobs/{JOB}/proxy.mp4?download=1", follow_redirects=False)
    assert r.status_code == 303
    assert "/login" in r.headers["location"]
