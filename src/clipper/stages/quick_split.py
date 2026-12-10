"""
Quick-split stage (Q3, quickclip card 2026-12-09).

Replaces candidates → scoring → selection for **quick-mode** jobs:
greedy sentence-boundary packing (``clipper.quick_split``, pure) emits
the clip windows directly. The stage writes the SAME artifacts the
``clip_plans`` stage already consumes, so nothing downstream changes:

- input:  ``sentences.json``  (M2b transcribe stage)
- output: ``candidates.json`` (``CandidatesArtifact``, schema_version=1)
          ``selection.json``  (``SelectionArtifact``,  schema_version=1)
- upserts each window into the ``candidates`` table (score_json = NULL)
  so the registry tab keeps working.

Every window is selected (``selected=True``, ``eligible=True``) with the
refined cut set to the packed sentence boundaries — the deterministic
no-LLM contract of quick mode. Zero windows is a VALID success (empty
artifacts), matching the ``clip_plans`` stage's zero-selected semantics.

Stage bookkeeping is shared with ``stages/analyze.py`` (same pattern as
``stages/candidates.py``). CPU-only.
"""

import json
from pathlib import Path

from ..config import Config
from ..models import (
    Candidate,
    CandidatesArtifact,
    ClipDecision,
    SelectionArtifact,
    SentencesArtifact,
)
from ..quick_split import quick_split_windows
from . import StageError
from .analyze import (
    _finish_stage,
    _is_done,
    _set_job_state,
    _start_stage,
)

_SCHEMA_VERSION = 1
_STAGE_NAME = "quick_split"
_ARTIFACT_NAME = "candidates.json"
_SELECTION_ARTIFACT_NAME = "selection.json"


def _load_sentences(job_dir: Path):
    """Load + schema-validate ``sentences.json`` (clean StageError)."""
    path = job_dir / "sentences.json"
    if not path.exists():
        raise StageError(
            f"Missing required input {path} — produced by the M2b "
            "transcribe stage (scripts/transcribe_job.py); run that "
            "stage first"
        )
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, json.JSONDecodeError) as e:
        raise StageError(f"Failed to read sentences.json: {e}") from e
    version = data.get("schema_version") if isinstance(data, dict) else None
    if version != _SCHEMA_VERSION:
        raise StageError(
            f"sentences.json has schema_version={version!r} "
            f"(expected {_SCHEMA_VERSION})"
        )
    try:
        return SentencesArtifact.model_validate(data).sentences
    except Exception as e:
        raise StageError(f"sentences.json is not a valid artifact: {e}") from e


def _write_artifact(artifact_path: Path, artifact) -> None:
    try:
        with open(artifact_path, "w", encoding="utf-8") as f:
            f.write(artifact.model_dump_json(indent=2) + "\n")
    except OSError as e:
        raise StageError(f"Failed to write artifact {artifact_path}: {e}") from e


def _upsert_candidates(conn, job_id: str, candidates) -> None:
    """Replace the job's candidate rows (same shape as the M4b stage)."""
    conn.execute("DELETE FROM candidates WHERE job_id = ?", (job_id,))
    for cand in candidates:
        conn.execute(
            """
            INSERT OR REPLACE INTO candidates
                (cand_id, job_id, candidate_json, score_json)
            VALUES (?, ?, ?, NULL)
            """,
            (cand.cand_id, job_id, cand.model_dump_json()),
        )
    conn.commit()


def run_quick_split(job_id: str, cfg: Config, conn) -> dict:
    """Run the ``quick_split`` stage for a job.

    Args:
        job_id: The job ID (must exist in the DB).
        cfg: Configuration object (data_dir).
        conn: sqlite3 connection over the clipper database.

    Returns:
        Summary dict: job_id, candidates (count), skipped (bool),
        artifact (path to candidates.json).

    Raises:
        StageError: Clean, single-line error on any failure. The stage
            and the job are marked failed in the DB. Zero windows is a
            VALID success (empty artifacts, job still advances).
    """
    row = conn.execute(
        "SELECT job_id FROM jobs WHERE job_id = ?", (job_id,)
    ).fetchone()
    if row is None:
        raise StageError(f"Job {job_id} not found in database")

    job_dir = cfg.resolved_data_dir / "jobs" / job_id
    artifact_path = job_dir / _ARTIFACT_NAME
    selection_path = job_dir / _SELECTION_ARTIFACT_NAME

    summary: dict = {
        "job_id": job_id,
        "candidates": 0,
        "skipped": False,
        "artifact": str(artifact_path),
    }

    skip, stored = _is_done(conn, job_id, _STAGE_NAME)
    if skip:
        with open(stored, encoding="utf-8") as f:
            data = json.load(f)
        summary["candidates"] = len(data.get("candidates", []))
        summary["skipped"] = True
        return summary

    _set_job_state(conn, job_id, "running")
    try:
        _start_stage(conn, job_id, _STAGE_NAME)

        sentences = _load_sentences(job_dir)
        windows = quick_split_windows(sentences)

        candidates = [
            Candidate(
                cand_id=f"{job_id}-q{w.index:03d}",
                start=w.start,
                end=w.end,
                sentence_range=(w.first_sentence, w.last_sentence),
                cheap_score=0.0,  # no scoring in quick mode
            )
            for w in windows
        ]
        decisions = [
            ClipDecision(
                cand_id=c.cand_id,
                weighted=0.0,
                eligible=True,
                selected=True,
                refined_start=c.start,
                refined_end=c.end,
            )
            for c in candidates
        ]

        _write_artifact(
            artifact_path,
            CandidatesArtifact(
                schema_version=_SCHEMA_VERSION, candidates=candidates
            ),
        )
        _write_artifact(
            selection_path,
            SelectionArtifact(
                schema_version=_SCHEMA_VERSION, decisions=decisions
            ),
        )
        _upsert_candidates(conn, job_id, candidates)

        _finish_stage(conn, job_id, _STAGE_NAME, str(artifact_path))
        _set_job_state(conn, job_id, "queued")

        summary["candidates"] = len(candidates)
        return summary

    except Exception as e:
        clean = e if isinstance(e, StageError) else StageError(
            f"quick_split stage failed: {e}"
        )
        try:
            _finish_stage(conn, job_id, _STAGE_NAME, error=str(clean))
        except Exception:
            pass
        try:
            _set_job_state(conn, job_id, "failed")
        except Exception:
            pass
        if clean is e:
            raise
        raise clean from e
