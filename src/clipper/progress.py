"""m14-2 — intra-stage progress publication (docs/spec/m14-ux-motion.md).

A long stage (scoring: LLM batches; render: per clip) publishes its
position as a tiny ``progress.json`` artifact in the job directory; the
dashboard's polled head fragment renders it under the stepper while that
stage is in flight.

Contract:
- writers are BEST-EFFORT: progress must never fail a stage — the write
  is atomic (tmp + ``os.replace``) and OSError is swallowed;
- readers NEVER raise (corrupt/missing/partial file → ``None``);
- the UI matches ``stage`` against the coarse stage that actually has an
  in-flight fine, so a stale file can never leak into the wrong stage;
  ``worker.run_job`` deletes the file when a run starts.

Pure stdlib; no pipeline knowledge beyond the file shape.
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

PROGRESS_NAME = "progress.json"


def write_progress(
    job_dir: Path, stage: str, done: int, total: int, label: str = ""
) -> None:
    """Publish ``done/total`` for ``stage``. Never raises."""
    payload = {
        "stage": stage,
        "done": int(done),
        "total": int(total),
        "label": label,
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
    }
    try:
        job_dir = Path(job_dir)
        tmp = job_dir / (PROGRESS_NAME + ".tmp")
        tmp.write_text(json.dumps(payload), encoding="utf-8")
        os.replace(tmp, job_dir / PROGRESS_NAME)
    except (OSError, ValueError, TypeError):
        pass


def read_progress(job_dir: Path) -> dict[str, Any] | None:
    """The published progress, or ``None`` (missing/corrupt/wrong shape)."""
    try:
        data = json.loads((Path(job_dir) / PROGRESS_NAME).read_text("utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or not isinstance(data.get("stage"), str):
        return None
    return data


def clear_progress(job_dir: Path) -> None:
    """Drop a stale file when a run starts. Never raises."""
    try:
        (Path(job_dir) / PROGRESS_NAME).unlink(missing_ok=True)
    except OSError:
        pass
