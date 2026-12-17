"""SX-1 — the sources vault (card sources-vault-2026-12-16 §SX-1 + lane
decisions D-SX1-1…9, recorded before code).

Imports land files in the VAULT (= ``cfg.sources.dir``) with probe +
best-effort thumbnail + a `sources` DB row — and create NO job (the
download→auto-job coupling dies for the vault path; D-SX1-2). New task
kinds ``source_import``/``source_upload``; ONE new read endpoint
``GET /api/ui/sources`` (D-SX1-6); migration v10 additive (D-SX1-5).
The SPA gains the Sources page + the shared SourceImportPanel (D-SX1-7).

CPU-only: FixtureDownloader/FixtureMediaAdapter; the real-ffmpeg proof
is skipif-guarded (established G3 pattern).
"""

# ruff: noqa: F811
from __future__ import annotations

import json
import shutil
import sqlite3
import subprocess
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


URL = "https://example.com/watch?v=sx1test"


def _conn(app):
    return app.state.db.get_connection()


def _source_rows(app):
    conn = _conn(app)
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM sources")]
    finally:
        conn.close()


def _job_rows(app):
    conn = _conn(app)
    try:
        return [dict(r) for r in conn.execute("SELECT * FROM jobs")]
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# D-SX1-5 — migration v10 (additive only).
# ---------------------------------------------------------------------------


def test_migration_v10_sources_table_and_jobs_link(web):
    db = web["app"].state.db
    assert db.get_schema_version() == 10
    rows = _source_rows(web["app"])  # table exists, empty = zero-is-valid
    assert rows == []
    conn = _conn(web["app"])
    try:
        cols = {r["name"] for r in conn.execute("PRAGMA table_info(jobs)")}
    finally:
        conn.close()
    assert "source_id" in cols, "jobs gains the nullable source_id link"


def test_db_helpers_round_trip(tmp_path):
    from clipper.db import Database, create_source, get_source, list_sources

    db = Database(_cfg(tmp_path))
    conn = db.get_connection()
    try:
        assert list_sources(conn) == []  # zero-is-valid
        create_source(
            conn,
            id="s1",
            path="/x/a.mp4",
            title="A",
            size_bytes=10,
            duration_s=3.5,
            thumbnail="/x/thumbs/s1.jpg",
            origin="upload",
        )
        row = get_source(conn, "s1")
        assert row is not None
        assert row["title"] == "A" and row["duration_s"] == 3.5
        assert row["origin"] == "upload" and row["imported_at"]
        assert get_source(conn, "nope") is None
        # newest first
        create_source(
            conn,
            id="s2",
            path="/x/b.mp4",
            title="B",
            size_bytes=1,
            duration_s=None,
            thumbnail=None,
            origin="url",
        )
        ids = [r["id"] for r in list_sources(conn)]
        assert ids == ["s2", "s1"]
    finally:
        conn.close()


def _cfg(tmp_path) -> Config:
    cfg = Config()
    cfg.paths.data_dir = str(tmp_path)
    cfg.sources.dir = str(tmp_path / "sources")
    return cfg


# ---------------------------------------------------------------------------
# D-SX1-2/3 — the vault service (pure-ish core).
# ---------------------------------------------------------------------------


def test_import_url_to_vault_happy_and_job_free(tmp_path, monkeypatch):
    """URL import: download → vault → row. NO job row is ever created
    (D-SX1-2: the auto-job coupling dies for the vault path)."""
    from clipper import vault
    from clipper.adapters.download import FixtureDownloader
    from clipper.adapters.media import FixtureMediaAdapter

    monkeypatch.setattr(
        "clipper.adapters.download.get_downloader", lambda c: FixtureDownloader()
    )
    monkeypatch.setattr(
        "clipper.adapters.media.get_adapter", lambda *a, **kw: FixtureMediaAdapter()
    )
    cfg = _cfg(tmp_path)
    row = vault.import_url_to_vault(cfg, URL)
    assert row["origin"] == "url"
    assert row["title"] == "fixture video"  # downloader's DownloadedSource.title
    assert row["duration_s"] == 10.0  # FixtureMediaAdapter probe
    assert row["size_bytes"] > 0
    p = Path(row["path"])
    assert p.is_file() and p.parent == Path(cfg.sources.dir)
    assert _job_rows_for(cfg) == [], "vault import must NOT create a job"


def _job_rows_for(cfg):
    db_conn = sqlite3.connect(f"{cfg.paths.data_dir}/clipper.db")
    db_conn.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in db_conn.execute("SELECT * FROM jobs")]
    except sqlite3.OperationalError:
        return []
    finally:
        db_conn.close()


def test_import_url_probe_failure_fails_without_row(tmp_path, monkeypatch):
    """D-SX1-3: a file that cannot be probed is not a source — the
    import fails with a typed error and NO phantom row exists."""
    from clipper import sources as source_svc
    from clipper import vault
    from clipper.adapters.download import FixtureDownloader

    monkeypatch.setattr(
        "clipper.adapters.download.get_downloader", lambda c: FixtureDownloader()
    )

    class BadProbe:
        def __init__(self, inner):
            self.inner = inner

        def probe(self, path):
            raise RuntimeError("moov atom not found")

        def __getattr__(self, name):
            return getattr(self.inner, name)

    from clipper.adapters.media import FixtureMediaAdapter

    monkeypatch.setattr(
        "clipper.adapters.media.get_adapter",
        lambda *a, **kw: BadProbe(FixtureMediaAdapter()),
    )
    cfg = _cfg(tmp_path)
    with pytest.raises(source_svc.SourceError):
        vault.import_url_to_vault(cfg, URL)
    db_conn = sqlite3.connect(f"{cfg.paths.data_dir}/clipper.db")
    try:
        n = db_conn.execute("SELECT COUNT(*) FROM sources").fetchone()[0]
    finally:
        db_conn.close()
    assert n == 0


def test_thumbnail_failure_is_best_effort(tmp_path, monkeypatch):
    """D-SX1-3: thumbnail ANY failure warns and ships null — the row
    still lands (the grid placeholder is the honest zero state)."""
    from clipper import vault
    from clipper.adapters import media as media_adapters
    from clipper.adapters.download import FixtureDownloader
    from clipper.adapters.media import FixtureMediaAdapter

    monkeypatch.setattr(
        "clipper.adapters.download.get_downloader", lambda c: FixtureDownloader()
    )
    monkeypatch.setattr(
        "clipper.adapters.media.get_adapter", lambda *a, **kw: FixtureMediaAdapter()
    )

    def _boom(*a, **kw):
        raise RuntimeError("ffmpeg exploded")

    monkeypatch.setattr(media_adapters, "grab_video_thumbnail", _boom)
    cfg = _cfg(tmp_path)
    row = vault.import_url_to_vault(cfg, URL)
    assert row["thumbnail"] is None


def test_import_staged_upload_origin_and_missing_file(tmp_path, monkeypatch):
    from clipper import sources as source_svc
    from clipper import vault
    from clipper.adapters.media import FixtureMediaAdapter

    monkeypatch.setattr(
        "clipper.adapters.media.get_adapter", lambda *a, **kw: FixtureMediaAdapter()
    )
    cfg = _cfg(tmp_path)
    Path(cfg.sources.dir).mkdir(parents=True, exist_ok=True)
    f = Path(cfg.sources.dir) / "upload_deadbeef.mp4"
    f.write_bytes(b"\x00fake-video-bytes")

    row = vault.import_staged_to_vault(cfg, str(f), title="My Clip.MP4")
    assert row["origin"] == "upload"
    assert row["title"] == "My Clip.MP4"  # display hint, verbatim
    assert row["path"] == str(f)

    with pytest.raises(source_svc.SourceValidationError):
        vault.import_staged_to_vault(cfg, str(f) + ".gone", title="x")


# ---------------------------------------------------------------------------
# D-SX1-8 — runners registered.
# ---------------------------------------------------------------------------


def test_vault_runners_registered():
    from clipper.web.queue import default_runners

    runners = default_runners()
    assert "source_import" in runners
    assert "source_upload" in runners


# ---------------------------------------------------------------------------
# D-SX1-2/D-SX1-6 — mirrors + the ONE new read endpoint.
# ---------------------------------------------------------------------------


def test_sources_list_empty_zero_is_valid(web):
    r = web["client"].get("/api/ui/sources")
    assert r.status_code == 200
    body = r.json()
    assert body["schema_version"] == 1
    assert body["sources"] == []


def test_import_url_mirror_validates_then_enqueues(web):
    bad = web["client"].post("/api/ui/sources/import", json={"url": "nope"})
    assert bad.status_code == 422 and bad.json()["error"]

    ok = web["client"].post("/api/ui/sources/import", json={"url": URL})
    assert ok.status_code == 200
    body = ok.json()
    assert body["ok"] is True and body["task"]
    conn = _conn(web["app"])
    try:
        row = conn.execute(
            "SELECT * FROM tasks WHERE id = ?", (body["task"],)
        ).fetchone()
    finally:
        conn.close()
    assert row["kind"] == "source_import"
    assert json.loads(row["payload"])["url"] == URL


def test_upload_mirror_spools_server_derived_and_enqueues(web):
    r = web["client"].post(
        "/api/ui/sources/upload",
        files={"file": ("My Talk.MP4", b"\x00fake-video", "video/mp4")},
    )
    assert r.status_code == 200 and r.json()["ok"] is True
    staged = sorted(Path(web["cfg"].sources.dir).glob("upload_*"))
    assert len(staged) == 1
    assert "My Talk" not in staged[0].name  # D1: name never touches disk
    conn = _conn(web["app"])
    try:
        row = conn.execute(
            "SELECT * FROM tasks WHERE id = ?", (r.json()["task"],)
        ).fetchone()
    finally:
        conn.close()
    assert row["kind"] == "source_upload"
    payload = json.loads(row["payload"])
    assert payload["path"].endswith(".mp4")
    assert payload["title"] == "My Talk.MP4"  # display hint rides


def test_upload_mirror_bad_ext_422_nothing_left(web):
    r = web["client"].post(
        "/api/ui/sources/upload",
        files={"file": ("evil.exe", b"\x00", "application/octet-stream")},
    )
    assert r.status_code == 422
    assert list(Path(web["cfg"].sources.dir).glob("upload_*")) == []


def test_end_to_end_runner_lands_a_grid_row(web):
    """POST import → run_pending (real runners, fixture adapters) →
    GET /api/ui/sources shows the row with exists + honest fields, and
    the OLD job-intake mirror still enqueues its own kind (D-SX1-2
    fence: nothing about the job lane changed)."""
    r = web["client"].post("/api/ui/sources/import", json={"url": URL})
    assert r.status_code == 200
    assert web["app"].state.task_queue.run_pending() is True

    env = web["client"].get("/api/ui/sources").json()
    assert len(env["sources"]) == 1
    row = env["sources"][0]
    assert row["title"] == "fixture video"
    assert row["origin"] == "url"
    assert row["exists"] is True
    assert row["duration_s"] == 10.0
    assert row["imported_at"]
    # thumbnail is best-effort over fake bytes → null is honest here
    assert row["thumbnail_url"] is None

    # D-SX1-2 fence: the job-intake mirror is untouched.
    r2 = web["client"].post("/api/ui/jobs/new", json={"url": URL})
    assert r2.status_code == 200
    conn = _conn(web["app"])
    try:
        kinds = {
            x["kind"]
            for x in conn.execute("SELECT kind FROM tasks").fetchall()
        }
    finally:
        conn.close()
    assert kinds == {"source_import", "download"}


def test_exists_flag_is_honest_after_file_vanishes(web):
    assert (
        web["client"].post("/api/ui/sources/import", json={"url": URL}).status_code
        == 200
    )
    web["app"].state.task_queue.run_pending()
    rows = _source_rows(web["app"])
    Path(rows[0]["path"]).unlink()
    row = web["client"].get("/api/ui/sources").json()["sources"][0]
    assert row["exists"] is False


def test_thumbnail_url_relativised_against_data_root(web, tmp_path, monkeypatch):
    """D-SX1-4: a written thumbnail ships as a /media URL under the
    sources root — no new media surface."""
    from clipper.adapters import media as media_adapters

    def _fake_grab(src, dst, *a, **kw):
        Path(dst).parent.mkdir(parents=True, exist_ok=True)
        Path(dst).write_bytes(b"\xff\xd8fake-jpeg")
        return Path(dst)

    monkeypatch.setattr(media_adapters, "grab_video_thumbnail", _fake_grab)
    assert (
        web["client"].post("/api/ui/sources/import", json={"url": URL}).status_code
        == 200
    )
    web["app"].state.task_queue.run_pending()
    row = web["client"].get("/api/ui/sources").json()["sources"][0]
    assert row["thumbnail_url"] == (
        f"/media/sources/thumbs/{row['id']}.jpg"
    )
    assert (tmp_path / "sources" / "thumbs" / f"{row['id']}.jpg").is_file()


# ---------------------------------------------------------------------------
# D-SX1-3 — real-ffmpeg proof (skipif-guarded; no GPU, no network).
# ---------------------------------------------------------------------------


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg absent")
def test_real_probe_and_thumbnail(tmp_path):
    from clipper.adapters import media as media_adapters

    src = tmp_path / "clip.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "lavfi", "-i",
            "color=c=red:s=320x240:r=5", "-t", "2", str(src),
        ],
        check=True, capture_output=True,
    )
    adapter = media_adapters.get_adapter()
    probe = adapter.probe(str(src))
    assert probe.duration_s == pytest.approx(2.0, abs=0.5)
    dst = tmp_path / "t.jpg"
    out = media_adapters.grab_video_thumbnail(str(src), dst)
    assert out is not None and dst.is_file() and dst.stat().st_size > 0


# ---------------------------------------------------------------------------
# D-SX1-7 — the SPA surface (source-level pins, established pattern).
# ---------------------------------------------------------------------------

UI_SRC = (
    Path(__file__).parent.parent / "src" / "clipper" / "web" / "ui" / "src"
)
DIST_DIR = UI_SRC.parent / "dist"


def _u(name: str) -> str:
    return (UI_SRC / name).read_text(encoding="utf-8")


def test_sidebar_has_sources_above_projects():
    # SP-5 re-aim: the nav grammar lives in the right-edge drawer now.
    src = _u("components/NavDrawer.tsx")
    assert '"#/sources"' in src
    assert "Sources" in src
    i_home = src.index('navItem("#/",')
    i_sources = src.index('navItem("#/sources"')
    i_projects = src.index('navItem("#/projects"')
    assert i_home < i_sources < i_projects, (
        "Sources sits in the Create group, above My Projects (card §SX-1)"
    )


def test_app_routes_sources_page():
    src = _u("App.tsx")
    assert "SourcesPage" in src
    assert '"#/sources"' in src or "'#/sources'" in src


def test_sources_page_shape():
    src = _u("pages/SourcesPage.tsx")
    assert 'data-role="sources-page"' in src
    assert "GlassCard" in src
    assert "grid-cols-1" in src and "sm:grid-cols-2" in src, (
        "explicit-column grid (S0 lesson — implicit grids overflow)"
    )
    assert "Import your first video" in src, "quiet empty state (card §SX-1)"
    assert "text-2xl font-medium tracking-tight" in src, (
        "h1 convention (D-F3-4)"
    )


def test_source_import_panel_contract():
    src = _u("components/SourceImportPanel.tsx")
    assert "PillInput" in src  # O1 primitive
    assert "/api/ui/sources/import" in src
    assert "/api/ui/sources/upload" in src
    assert "/api/ui/tasks" in src, "O2 watcher discipline (D-SX1-7)"


def test_home_mounts_the_import_panel():
    src = _u("pages/HomePage.tsx")
    assert "SourceImportPanel" in src, (
        "import affordance on Home as well as the Sources page (card §SX-1)"
    )


def test_api_types_optional_stale_server_degrades():
    src = _u("lib/api.ts")
    assert "UiSourceRow" in src
    assert "duration_s: number | null" in src
    assert "thumbnail_url: string | null" in src


def test_committed_dist_carries_the_sx1_hooks():
    blobs = [
        p.read_text(encoding="utf-8", errors="ignore")
        for p in DIST_DIR.rglob("*.js")
    ]
    joined = "\n".join(blobs)
    assert "sources-page" in joined, "dist is stale — rebuild (SX-1 hook)"


def test_real_dist_still_passes_the_ban_guard():
    """ONE SOURCE since SP-4 triage: tests/webdist.py (was copy-pasted in
    32 lane files, three drifted bodies). The pin stays per-lane; the
    implementation does not."""
    from webdist import assert_dist_ban_clean

    assert_dist_ban_clean()
