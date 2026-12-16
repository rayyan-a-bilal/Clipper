"""SX-1 — the sources vault (card sources-vault-2026-12-16).

A source can be IMPORTED without ever becoming a job: download/upload →
land in the vault (= ``cfg.sources.dir``, D-SX1-1) → hard probe →
best-effort thumbnail → one `sources` row (migration v10, D-SX1-5).
The download→auto-job coupling dies for this path (D-SX1-2); SX-2 wires
`jobs.source_id` later.

Lock discipline (D-SX1-8): URL imports run under the EXISTING
``worker.lock`` (the download is the only mutation lane); the staged-
upload finalize takes NO lock (the file is already on disk, spooled by
the request half in ``web/uploads.py``).
"""

from __future__ import annotations

import logging
import uuid
from pathlib import Path

from clipper import sources as source_svc
from clipper import worker
from clipper.adapters import download as download_adapters
from clipper.adapters import media as media_adapters
from clipper.config import Config
from clipper.db import (
    Database,
    create_source,
    get_source,
    jobs_using_source,
    set_job_source,
)
from clipper.db import (
    delete_source as delete_source_row,
)

__all__ = [
    "import_url_to_vault",
    "import_staged_to_vault",
    "start_project_from_source",
    "delete_source",
    "source_delete_refusal",
    "thumbs_dir",
    "thumbnail_rel_url",
]

log = logging.getLogger(__name__)

#: Sub-directory of the sources root holding one JPEG per source
#: (D-SX1-4 — served through the EXISTING /media route, no new surface).
THUMBS_DIRNAME = "thumbs"


def thumbs_dir(cfg: Config) -> Path:
    """``<sources_dir>/thumbs`` — D-SX1-4."""
    return source_svc.sources_dir(cfg) / THUMBS_DIRNAME


def thumbnail_rel_url(cfg: Config, thumbnail_path: str | None) -> str | None:
    """Relativise a stored thumbnail path against the DATA ROOT for the
    existing ``/media/{path}`` route (D-SX1-4). Anything outside the
    data root — or no thumbnail at all — is an honest ``None``."""
    if not thumbnail_path:
        return None
    try:
        rel = Path(thumbnail_path).resolve().relative_to(
            Path(cfg.resolved_data_dir).resolve()
        )
    except (ValueError, OSError):
        return None
    return "/media/" + rel.as_posix()


def _probe_or_fail(adapter, path: Path):
    """HARD probe (D-SX1-3): a file that cannot be probed is not a
    source. Typed error, no row, no job."""
    try:
        return adapter.probe(str(path))
    except Exception as exc:  # MediaError or anything the file causes
        raise source_svc.SourceError(
            f"source file is not valid media: {path.name} ({exc})"
        ) from exc


def _best_effort_thumbnail(
    cfg: Config, source_id: str, video_path: Path
) -> str | None:
    """Write ``thumbs/<source_id>.jpg``; ANY failure is an honest null
    (D-SX1-3 — the grid placeholder is the zero state)."""
    try:
        dst = thumbs_dir(cfg) / f"{source_id}.jpg"
        dst.parent.mkdir(parents=True, exist_ok=True)
        out = media_adapters.grab_video_thumbnail(str(video_path), str(dst))
        return str(out) if out is not None else None
    except Exception as exc:
        log.warning("thumbnail failed for %s: %s", video_path.name, exc)
        return None


def _finalize(
    cfg: Config,
    path: str,
    *,
    title: str,
    origin: str,
    adapter=None,
) -> dict:
    """Probe (hard) → thumbnail (best-effort) → `sources` row. The file
    must already exist on disk."""
    db = Database(cfg)  # constructor = init_db (schema exists even on
    #                              the failure path — no phantom tables)
    p = Path(path)
    if not p.is_file():
        raise source_svc.SourceValidationError(f"source file is gone: {path}")
    if adapter is None:
        adapter = media_adapters.get_adapter()
    try:
        probe = _probe_or_fail(adapter, p)
    except Exception:
        # D-SX1-3: a file that fails the HARD probe is not a source —
        # remove what this import landed so a failed import never
        # orphans footage under the sources root.
        p.unlink(missing_ok=True)
        raise
    source_id = uuid.uuid4().hex[:12]
    thumbnail = _best_effort_thumbnail(cfg, source_id, p)
    conn = db.get_connection()
    try:
        create_source(
            conn,
            id=source_id,
            path=str(p),
            title=title or p.stem,
            size_bytes=p.stat().st_size,
            duration_s=probe.duration_s,
            thumbnail=thumbnail,
            origin=origin,
        )
        row = get_source(conn, source_id)
    finally:
        conn.close()
    assert row is not None  # just inserted; get_source cannot miss it
    return row


def import_url_to_vault(
    cfg: Config,
    url: str,
    *,
    downloader=None,
    media=None,
    progress=None,
) -> dict:
    """Download `url` into the vault and index it. NO job is created
    (D-SX1-2). Under ``worker.lock`` (D-SX1-8)."""
    source_url = source_svc.validate_source_url(url)
    source_svc.assert_public_target(source_url)  # m13-10 SSRF guard, pre-I/O
    dl = (
        downloader
        if downloader is not None
        else download_adapters.get_downloader(cfg)
    )
    adapter = media if media is not None else media_adapters.get_adapter()
    with worker.worker_lock(cfg):
        dest = source_svc.sources_dir(cfg)
        dest.mkdir(parents=True, exist_ok=True)
        result = dl.download(source_url, dest, progress=progress)
        return _finalize(
            cfg,
            str(result.path),
            title=result.title or Path(result.path).stem,
            origin="url",
            adapter=adapter,
        )


def import_staged_to_vault(cfg: Config, path: str, *, title: str = "") -> dict:
    """Index an already-spooled upload file. NO worker lock (D-SX1-8 —
    the request half already durably wrote it; the runner only probes +
    indexes). `title` is the user's filename — a display hint, never a
    disk name (D-SX1-3)."""
    Database(cfg)  # init_db side effect: schema exists before any
    #                validation can raise
    p = Path(path)
    if not p.is_file():
        raise source_svc.SourceValidationError(f"source file is gone: {path}")
    return _finalize(cfg, path, title=title, origin="upload")


def start_project_from_source(
    cfg: Config,
    source_id: str,
    *,
    client: str = "",
    niche: str = "",
    mode: str = "smart",
    captions: bool = True,
    format: str = "tiktok",
    media=None,
) -> str:
    """SX-2 (D-SX2-1) — the ONE service half: a vault source becomes a
    PROJECT (job) through the EXISTING ingest copy.

    Validation is EARLY and typed (unknown row / gone file →
    `SourceValidationError`, zero rows) so the mirror can answer 404/422
    before enqueueing; the ingest itself reuses `sources.upload_and_ingest`
    (ONE lock/ingest copy — worker.lock, M1 content-hash dedupe: the
    same source twice reuses the ready job per the M1 contract). On
    success the additive v10 link ``jobs.source_id`` is bound and the
    job id returned.
    """
    db = Database(cfg)
    conn = db.get_connection()
    try:
        row = get_source(conn, source_id)
    finally:
        conn.close()
    if row is None:
        raise source_svc.SourceValidationError(
            f"unknown source {source_id!r} — import it first"
        )
    if not Path(row["path"]).is_file():
        raise source_svc.SourceValidationError(
            f"source file is gone: {row['path']}"
        )
    job_id = source_svc.upload_and_ingest(
        cfg,
        str(row["path"]),
        client=client,
        niche=niche,
        mode=mode,
        captions=captions,
        format=format,
        media=media,
    )
    conn = db.get_connection()
    try:
        # M1 dedupe: upload_and_ingest may have REUSED a ready job for
        # identical content — bind the link either way (idempotent write).
        set_job_source(conn, job_id, source_id)
    finally:
        conn.close()
    return job_id


def source_delete_refusal(cfg: Config, source_id: str) -> tuple[int, str] | None:
    """SX-4 (D-SX4-4) — the ONE guard copy: ``(status, message)`` when
    the source CANNOT be deleted (404 unknown row / 409 referenced by a
    project), ``None`` when it can. The mirror maps the pair verbatim;
    ``delete_source`` re-raises the same message standalone."""
    db = Database(cfg)
    conn = db.get_connection()
    try:
        row = get_source(conn, source_id)
        if row is None:
            return 404, f"unknown source {source_id!r} — import it first"
        n = jobs_using_source(conn, source_id)
    finally:
        conn.close()
    if n:
        return (
            409,
            f"{n} project{'s' if n != 1 else ''} still use this source — "
            "delete those project(s) first, or keep the source",
        )
    return None


def delete_source(cfg: Config, source_id: str) -> dict:
    """SX-4 (D-SX4-4) — the explicit source delete: file (missing_ok — a
    project delete may have purged it already, D-SX4-7), thumbnail and
    index row, ONE copy of the rules. No task, no worker lock (row +
    small-file ops; the reference guard keeps it safe). Refusal →
    typed ``SourceValidationError`` with the guard's verbatim message.
    """
    refusal = source_delete_refusal(cfg, source_id)
    if refusal is not None:
        raise source_svc.SourceValidationError(refusal[1])
    db = Database(cfg)
    conn = db.get_connection()
    try:
        row = get_source(conn, source_id)
        assert row is not None  # guard just read it
        Path(row["path"]).unlink(missing_ok=True)
        if row["thumbnail"]:
            Path(row["thumbnail"]).unlink(missing_ok=True)
        delete_source_row(conn, source_id)
    finally:
        conn.close()
    return row
