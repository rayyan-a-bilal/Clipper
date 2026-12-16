"""SX-4 — premium delete + bulk select (card sources-vault-2026-12-16
§SX-4, decisions D-SX4-1…8).

ONE service half for BOTH bulk-delete targets, built on the EXISTING
deletion semantics ONE-for-ONE (D-SX4-1): projects go through
``qc_edits.delete_job``, clips through ``qc_edits.delete_clip`` (its
artifact-dir purge covers the clip's final/thumbnail/captions), and the
remaining single files (proxy.mp4, orphan thumbnail/caption files) are
plain unlinks. NO second copy of any deletion rule lives here.

Split per the pure-core law:
  * ``resolve_asset_ids`` — PURE (no I/O, no cfg): the asset-id grammar
    ``{clip|thumbnail|caption}:<job>:<clip>`` / ``proxy:<job>`` /
    ``source:<job>`` resolves into clip deletions, single-file unlinks,
    per-item refusals (the D-SX1-9 source fence: deleting an asset NEVER
    deletes a source) and unknown ids;
  * ``run_bulk_delete`` — the I/O half (worker-lock discipline: ONE
    lock acquisition around the unlinks; ``delete_clip``/``delete_job``
    keep self-locking per call — flock is not re-entrant, never nest).

The runner (``web/queue.py`` ``_run_bulk_delete``) turns the returned
summary into the task row: ``progress`` = the human sentence ("7 projects
deleted · 2 failed"), ``error`` = the joined per-item verbatims (the dock
row carries the detail — D-SX4-1/D-SX4-5).
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from clipper import qc_edits, worker
from clipper.config import Config
from clipper.db import Database

__all__ = [
    "resolve_asset_ids",
    "run_bulk_delete",
]

#: The asset-id grammar mirrors ``uispa._collect_assets`` exactly.
_CLIP_ASSET_RE = re.compile(r"^(clip|thumbnail|caption):([^:]+):([^:]+)$")
_PROXY_ASSET_RE = re.compile(r"^proxy:([^:]+)$")
_SOURCE_ASSET_RE = re.compile(r"^source:([^:]+)$")

SOURCE_FENCE_MSG = (
    "sources are deleted from the Sources page — deleting an asset "
    "never deletes a source"
)


@dataclass(frozen=True)
class ResolvedAssets:
    """Pure resolution of the selected asset ids (D-SX4-2)."""

    #: unique (job_id, clip_id) pairs → whole-clip deletion
    clip_ids: list[tuple[str, str]] = field(default_factory=list)
    #: (asset_id, kind, job_id, clip_id) → single-file unlinks
    unlinks: list[tuple[str, str, str, str]] = field(default_factory=list)
    #: thumbnail/caption ids whose clip IS selected — covered by the
    #: clip's artifact-dir purge (counted deleted, never deleted twice)
    covered: list[str] = field(default_factory=list)
    #: (asset_id, reason) — the source fence and friends
    refused: list[tuple[str, str]] = field(default_factory=list)
    #: (asset_id, reason) — malformed / unknown grammar
    unknown: list[tuple[str, str]] = field(default_factory=list)


def resolve_asset_ids(ids: list[Any]) -> ResolvedAssets:
    """PURE: group + dedupe selected asset ids (first-appearance order).

    A non-string id is an unknown line (the mirror 422s first — this is
    the belt). ``thumbnail``/``caption`` of a SELECTED clip are covered
    by the clip purge and drop out of the unlink list.
    """
    r = ResolvedAssets()
    seen_clips: set[tuple[str, str]] = set()
    seen_ids: set[str] = set()
    for raw in ids:
        if not isinstance(raw, str) or not raw:
            r.unknown.append((repr(raw), "not an asset id"))
            continue
        if raw in seen_ids:
            continue
        seen_ids.add(raw)
        m = _CLIP_ASSET_RE.match(raw)
        if m:
            kind, job_id, clip_id = m.groups()
            if kind == "clip":
                if (job_id, clip_id) not in seen_clips:
                    seen_clips.add((job_id, clip_id))
                    r.clip_ids.append((job_id, clip_id))
            else:  # thumbnail / caption
                if (job_id, clip_id) in seen_clips:
                    r.covered.append(raw)
                else:
                    r.unlinks.append((raw, kind, job_id, clip_id))
            continue
        m = _PROXY_ASSET_RE.match(raw)
        if m:
            r.unlinks.append((raw, "proxy", m.group(1), ""))
            continue
        if _SOURCE_ASSET_RE.match(raw):
            r.refused.append((raw, SOURCE_FENCE_MSG))
            continue
        r.unknown.append((raw, "unknown asset id"))
    return r


def _unlink_path(cfg: Config, kind: str, job_id: str, clip_id: str) -> Path:
    root = Path(cfg.resolved_data_dir)
    if kind == "proxy":
        return root / "jobs" / job_id / "proxy.mp4"
    fname = "thumbnail.jpg" if kind == "thumbnail" else "captions.ass"
    return root / "jobs" / job_id / "clips" / clip_id / fname


def _summary(n: int, noun: str, m: int) -> str:
    text = f"{n} {noun}{'' if n == 1 else 's'} deleted"
    return f"{text} · {m} failed" if m else text


def run_bulk_delete(
    cfg: Config,
    target: str,
    ids: list[Any],
    *,
    progress: Callable[[int, int], None] | None = None,
) -> dict[str, Any]:
    """Delete a bulk selection; returns the summary the queue writes.

    ``{"deleted": n, "failed": m, "errors": [...], "summary": "..."}`` —
    ``deleted`` counts SELECTED ids that ended up gone (an asset covered
    by its clip's purge counts), per-item failures never sink the rest
    (bulk semantics). ``progress(done, total)`` rides the task row.
    """
    if target not in ("projects", "assets"):
        raise ValueError(f"unknown bulk-delete target {target!r}")
    db = Database(cfg)
    errors: list[str] = []
    deleted = 0
    noun = "project" if target == "projects" else "asset"

    if target == "projects":
        unique: list[str] = list(dict.fromkeys(i for i in ids if isinstance(i, str)))
        total = len(unique)
        for n, job_id in enumerate(unique, start=1):
            try:
                conn = db.get_connection()
                try:
                    qc_edits.delete_job(job_id, cfg, conn)
                finally:
                    conn.close()
                deleted += 1
            except Exception as exc:  # verbatim per-item line
                errors.append(str(exc) or repr(exc))
            if progress:
                progress(n, total)
        return {
            "deleted": deleted,
            "failed": len(errors),
            "errors": errors,
            "summary": _summary(deleted, noun, len(errors)),
        }

    # -- assets ---------------------------------------------------------
    r = resolve_asset_ids(ids)
    unique = list(dict.fromkeys(i for i in ids if isinstance(i, str)))
    total = (
        len(r.clip_ids)
        + len(r.unlinks)
        + len(r.covered)
        + len(r.refused)
        + len(r.unknown)
    )
    done = 0

    # single-file unlinks under ONE lock acquisition (D-SX4-2)
    if r.unlinks:
        with worker.worker_lock(cfg):
            for asset_id, kind, job_id, clip_id in r.unlinks:
                done += 1
                try:
                    _unlink_path(cfg, kind, job_id, clip_id).unlink(
                        missing_ok=True
                    )
                    deleted += 1
                except Exception as exc:
                    errors.append(f"{asset_id}: {exc}")
                if progress:
                    progress(done, total)

    # whole-clip deletions — delete_clip self-locks per call (never nest)
    covered_left = list(r.covered)
    for job_id, clip_id in r.clip_ids:
        done += 1
        clip_asset = f"clip:{job_id}:{clip_id}"
        suffix = f":{job_id}:{clip_id}"
        try:
            conn = db.get_connection()
            try:
                qc_edits.delete_clip(clip_id, cfg, conn)
            finally:
                conn.close()
            mine = [c for c in covered_left if c.endswith(suffix)]
            deleted += 1 + len(mine)
            covered_left = [c for c in covered_left if not c.endswith(suffix)]
        except Exception as exc:
            errors.append(f"{clip_asset}: {exc}")
        if progress:
            progress(done, total)
    # a covered id only counts when its clip's purge actually ran
    for c in covered_left:
        errors.append(f"{c}: its clip was not deleted — file kept")

    for asset_id, reason in r.refused:
        done += 1
        errors.append(f"{asset_id}: {reason}")
    for asset_id, reason in r.unknown:
        done += 1
        errors.append(f"{asset_id}: {reason}")
    return {
        "deleted": deleted,
        "failed": total - deleted,
        "errors": errors,
        "summary": _summary(deleted, noun, total - deleted),
    }
