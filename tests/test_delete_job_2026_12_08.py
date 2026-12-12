"""Job deletion (2026-12-08 — user: "a way to delete jobs as well cleanly").

Same conventions as the `delete_clip` precedent (test_dashboard_fixes_
2026_12_08.py): the service `qc_edits.delete_job` runs under
`worker.worker_lock`, answers typed errors (`QCEditsNotFound` /
`QCEditsConflict`), purges the job's artifact files, and refuses while
the job has unfinished outbox posts. The route
`POST /jobs/{id}/delete` only DELEGATES (mutations.py) — 404/409 come
from the exception handlers registered there.

Extra convention vs delete_clip: the downloaded SOURCE file is purged
too — but ONLY when it lives under the configured sources dir
(containment guard; a `source_path` pointing anywhere else is never
touched). Safe because `jobs.content_hash` is UNIQUE (m1 migration v2):
one source file can belong to at most one job.
"""

import pytest

from clipper import qc_edits
from clipper.config import Config, PathsConfig, SourcesConfig
from clipper.db import Database

JOB = "job-del-0808"
CLIP = "clip-del-0808"


def _cfg(tmp_path) -> Config:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    sources = tmp_path / "sources"
    sources.mkdir(parents=True, exist_ok=True)
    return Config(
        paths=PathsConfig(data_dir=str(data_dir)),
        sources=SourcesConfig(dir=str(sources)),
    )


def _mkjob_full(cfg: Config, job_id: str = JOB, clip_id: str = CLIP) -> None:
    """A job with one clip, a stage row, a candidate, a report, a
    terminal (published) post, an export file, and a real source file
    under the sources dir."""
    src_dir = _sources_dir(cfg)
    src_dir.mkdir(parents=True, exist_ok=True)
    source = src_dir / "downloaded.mp4"
    source.write_bytes(b"SOURCEVIDEO")

    db = Database(cfg)
    assert db.create_job(job_id, str(source), "client", "talks")
    assert db.create_clip(clip_id, job_id, "{}", status="rendered")
    assert db.create_candidate("cand-1", job_id, "{}", "{}")
    conn = db.get_connection()
    try:
        conn.execute(
            "INSERT OR REPLACE INTO job_reports (job_id, report_json, "
            "updated_at) VALUES (?, '{}', 't')",
            (job_id,),
        )
        conn.commit()
    finally:
        conn.close()

    clip_dir = cfg.resolved_data_dir / "jobs" / job_id / "clips" / clip_id
    clip_dir.mkdir(parents=True, exist_ok=True)
    (clip_dir / "final.mp4").write_bytes(b"FAKEVIDEO")
    exports_dir = cfg.resolved_data_dir / "exports" / job_id
    exports_dir.mkdir(parents=True, exist_ok=True)
    (exports_dir / "final.mp4").write_bytes(b"EXPORTED")

    conn = db.get_connection()
    try:
        conn.execute(
            "INSERT INTO stages (job_id, name, state) VALUES (?, ?, ?)",
            (job_id, "ingest", "done"),
        )
        conn.execute(
            "INSERT INTO posts (id, clip_id, platform, state, payload_json, "
            "created_at, updated_at) "
            "VALUES ('p1', ?, 'youtube', 'published', '{}', 't', 't')",
            (clip_id,),
        )
        conn.commit()
    finally:
        conn.close()
    return source


def _sources_dir(cfg: Config):
    from pathlib import Path

    p = Path(cfg.sources.dir)
    return p if p.is_absolute() else p.resolve()


def _rows(conn, sql, *args):
    return conn.execute(sql, args).fetchall()


# ---------------------------------------------------------------------------
# 1. service — rows + files
# ---------------------------------------------------------------------------


def test_delete_job_removes_rows_and_files(tmp_path):
    cfg = _cfg(tmp_path)
    source = _mkjob_full(cfg)
    conn = Database(cfg).get_connection()
    try:
        qc_edits.delete_job(JOB, cfg, conn)
    finally:
        conn.close()

    conn = Database(cfg).get_connection()
    try:
        assert _rows(conn, "SELECT * FROM jobs WHERE job_id = ?", JOB) == []
        assert _rows(conn, "SELECT * FROM clips WHERE job_id = ?", JOB) == []
        assert _rows(conn, "SELECT * FROM stages WHERE job_id = ?", JOB) == []
        assert _rows(conn, "SELECT * FROM candidates WHERE job_id = ?", JOB) == []
        assert _rows(conn, "SELECT * FROM job_reports WHERE job_id = ?", JOB) == []
        assert _rows(conn, "SELECT * FROM posts WHERE clip_id = ?", CLIP) == []
    finally:
        conn.close()

    assert not (cfg.resolved_data_dir / "jobs" / JOB).exists()
    assert not (cfg.resolved_data_dir / "exports" / JOB).exists()
    assert not source.exists()


def test_delete_job_unknown_is_not_found(tmp_path):
    cfg = _cfg(tmp_path)
    conn = Database(cfg).get_connection()
    try:
        with pytest.raises(qc_edits.QCEditsNotFound):
            qc_edits.delete_job("nope", cfg, conn)
    finally:
        conn.close()


def test_delete_job_refused_while_post_unfinished(tmp_path):
    cfg = _cfg(tmp_path)
    _mkjob_full(cfg)
    conn = Database(cfg).get_connection()
    try:
        conn.execute(
            "INSERT INTO posts (id, clip_id, platform, state, payload_json, "
            "created_at, updated_at) "
            "VALUES ('p2', ?, 'tiktok', 'pending', '{}', 't', 't')",
            (CLIP,),
        )
        conn.commit()
        with pytest.raises(qc_edits.QCEditsConflict):
            qc_edits.delete_job(JOB, cfg, conn)
        # a cancelled post does NOT block (same rule as delete_clip)
        conn.execute("UPDATE posts SET state = 'cancelled' WHERE id = 'p2'")
        conn.commit()
        qc_edits.delete_job(JOB, cfg, conn)
    finally:
        conn.close()


def test_delete_job_keeps_source_outside_sources_dir(tmp_path):
    """Containment guard: a source_path outside the sources dir is NEVER
    purged (the job rows/artifacts still go)."""
    cfg = _cfg(tmp_path)
    outsider = tmp_path / "keep-me.mp4"
    outsider.write_bytes(b"NOTMINE")

    db = Database(cfg)
    assert db.create_job(JOB, str(outsider), "client", "talks")
    conn = db.get_connection()
    try:
        qc_edits.delete_job(JOB, cfg, conn)
    finally:
        conn.close()
    assert outsider.exists()


# ---------------------------------------------------------------------------
# 2. route — delegation + error mapping (registered handlers: 404/409)
# ---------------------------------------------------------------------------


def test_delete_job_route_maps_errors(tmp_path):
    """T1b re-aim: the classic /jobs/{id}/delete is deleted — the
    /api/ui mirror keeps the SAME error mapping (200/404)."""
    from fastapi.testclient import TestClient

    from clipper.web import create_app

    cfg = _cfg(tmp_path)
    _mkjob_full(cfg)
    client = TestClient(create_app(cfg))

    r = client.post(f"/api/ui/jobs/{JOB}/delete")
    assert r.status_code == 200
    assert r.json()["redirect"] == "/"  # jobs list
    assert not (cfg.resolved_data_dir / "jobs" / JOB).exists()

    r = client.post("/api/ui/jobs/nope/delete")
    assert r.status_code == 404
