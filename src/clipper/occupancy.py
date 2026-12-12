"""P5d (multigpu-2026-12-10 §P5d, lane C2 2026-12-12) — which clipper
job/stage holds which GPU right now, so "all 3 GPUs for the service" is
VISIBLE on the GPU page instead of inferred from the process table.

Design (card decisions D-P5d-1…3, dated BEFORE code):

- Attribution is DERIVED from the pipeline's own constants — never a
  parallel table: ``worker.GPU0_COMPUTE_STAGES`` (transcribe/layout are
  GPU0-only AND serialized by ``gpu0.lock``), ``cfg.llm.gpu_index``
  (scoring rides the managed runtime), ``cfg.render.gpu_indices``
  (render spreads per clip across the pool — the exact ``i % len``
  rotation in ``stages/render.py``, so the entry carries the WHOLE pool,
  never one invented index). Everything else is CPU work — an honest
  empty ``gpus: []``, never null.
- Fine → coarse mapping via ``worker_plan.ALL_STAGE_SPECS`` — the same
  module the stage runners use (ONE vocabulary).
- Liveness: a ``running`` DB row alone never claims a live run. The
  caller (web lane) supplies the flock verdicts; ``collect_occupancy``
  probes them here via ``worker`` so the rule lives in ONE place
  (D-P5d-3): ``job_lock_held(job)`` — or ``worker_lock_held`` when
  EXACTLY ONE row is running (the single-job contract, where run_job
  takes the global lock).
- The m14-2 ``progress.json`` rides along ONLY when its ``stage``
  matches the mapped coarse stage (the stepper's stale-file rule);
  ``None`` = the stage publishes no progress (honest).

Pure functions (``coarse_for_fine``, ``stage_attribution``) are
I/O-free; ``collect_occupancy`` is the thin I/O half (DB rows + one
progress file + flock probes — the same shape as ``progress.py``'s
readers: it never raises for missing data, and idle is zero-is-valid
(``{"jobs": [], "gpu0_lock_held": False}``)).
"""

from __future__ import annotations

import sqlite3

from . import progress, worker, worker_plan
from .config import Config

__all__ = [
    "coarse_for_fine",
    "collect_occupancy",
    "parse_gpu_indices",
    "stage_attribution",
]


def coarse_for_fine(fine_name: str) -> str | None:
    """The coarse stage owning a fine stage row, via the ONE plan
    vocabulary (``worker_plan.ALL_STAGE_SPECS`` — both the smart and the
    quick plan). Unknown fine name → ``None`` (honest, never a guess)."""
    for spec in worker_plan.ALL_STAGE_SPECS:
        if fine_name in spec.required:
            return spec.name
    return None


def parse_gpu_indices(raw: str) -> list[int]:
    """Parse ``render.gpu_indices`` ("0,1,2") exactly like
    ``stages/render.py`` does: comma-split, strip, ints, fallback [0]."""
    return [
        int(part) for part in str(raw).split(",") if part.strip()
    ] or [0]


def stage_attribution(
    coarse_stage: str, *, llm_gpu_index: int, render_gpu_indices: str
) -> tuple[list[int], bool]:
    """Pure attribution: ``(gpus, serialized)`` for one coarse stage.

    - GPU0 compute stages → ``([0], True)`` — GPU0-only (ORT/ct2 reject
      the P100s) AND serialized across concurrent jobs by ``gpu0.lock``.
    - scoring → ``([llm_gpu_index], False)`` — the managed runtime GPU.
    - render → the spread POOL, not serialized — per-clip rotation.
    - anything else → ``([], False)`` — CPU work (honest empty).
    """
    if coarse_stage in worker.GPU0_COMPUTE_STAGES:
        return [0], True
    if coarse_stage == "scoring":
        return [int(llm_gpu_index)], False
    if coarse_stage == "render":
        return parse_gpu_indices(render_gpu_indices), False
    return [], False


def collect_occupancy(cfg: Config, conn: sqlite3.Connection) -> dict:
    """The GPU-page occupancy contract (D-P5d-1): ``{"jobs": […],
    "gpu0_lock_held": bool}``. Reads ``jobs``/``stages`` rows, the m14-2
    progress file, and the flock state — never raises for missing data;
    a stranded row reports ``live: False`` instead of lying (D-P5d-3)."""
    rows = conn.execute(
        "SELECT job_id, source_path, mode FROM jobs "
        "WHERE state = 'running' ORDER BY job_id"
    ).fetchall()
    # Single-job contract (max_concurrent_jobs == 1): run_job takes the
    # GLOBAL worker.lock, so a held global lock + exactly one running row
    # attributes liveness to that row. Multi-job mode uses per-job locks.
    worker_held = worker.worker_lock_held(cfg) if len(rows) == 1 else False
    jobs: list[dict] = []
    for row in rows:
        job_id = str(row["job_id"])
        fine_rows = conn.execute(
            "SELECT name FROM stages WHERE job_id = ? AND state = 'running' "
            "ORDER BY name",
            (job_id,),
        ).fetchall()
        # run_job executes coarse stages SEQUENTIALLY — at most one
        # coarse stage is in flight per job (its fine rows may be
        # several, e.g. the parallel analyze trio).
        coarse = next(
            (c for c in (coarse_for_fine(str(r["name"])) for r in fine_rows) if c),
            None,
        )
        gpus, serialized = ([], False)
        if coarse is not None:
            gpus, serialized = stage_attribution(
                coarse,
                llm_gpu_index=int(cfg.llm.gpu_index),
                render_gpu_indices=str(
                    getattr(cfg.render, "gpu_indices", "0")
                ),
            )
        # m14-2 progress rides ONLY on a stage match (stale-file rule).
        snap = progress.read_progress(
            cfg.resolved_data_dir / "jobs" / job_id
        )
        entry_progress = None
        if coarse is not None and snap is not None and snap.get("stage") == coarse:
            entry_progress = {
                "stage": snap.get("stage"),
                "done": snap.get("done"),
                "total": snap.get("total"),
                "label": snap.get("label", ""),
            }
        jobs.append(
            {
                "job_id": job_id,
                # source_path is the label source; the web lane swaps in
                # pretty_title (the route-helper copy) — here it stays the
                # raw path so this module never imports the web layer.
                "title": row["source_path"] or "",
                "mode": row["mode"] or "smart",
                "stage": coarse,
                "gpus": gpus,
                "serialized": serialized,
                "progress": entry_progress,
                "live": worker.job_lock_held(cfg, job_id) or worker_held,
            }
        )
    return {"jobs": jobs, "gpu0_lock_held": worker.gpu0_lock_held(cfg)}
