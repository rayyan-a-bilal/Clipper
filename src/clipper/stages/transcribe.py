"""
Transcription stage implementation for clipper pipeline.
"""

import json
import logging
from pathlib import Path

from ..adapters.asr import ASRAdapter, get_adapter
from ..config import Config
from ..db import Database
from ..models import SentencesArtifact, Word, WordsArtifact
from ..sentences import build_sentences

logger = logging.getLogger(__name__)


def _load_asr_override(job_dir: Path) -> tuple[int | None, bool | None]:
    """Read the job's `asr_override.json` (M3d) → (beam_size, vad_filter).

    Each value is None (= use the adapter's configured default) when the
    file is missing, unreadable, malformed, or omits/invalidates the key.
    Returns the SANITIZED pair; validation mirrors the web form's bounds
    (beam_size 1–10) so a hand-edited file can't smuggle bad parameters.
    """
    p = job_dir / "asr_override.json"
    if not p.is_file():
        return None, None
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        logger.warning("asr_override.json unreadable (%s) — using config defaults", e)
        return None, None
    beam = data.get("beam_size")
    if beam is not None:
        if isinstance(beam, bool) or not isinstance(beam, int) or not (1 <= beam <= 10):
            logger.warning(
                "asr_override.json beam_size=%r invalid (need int 1-10) — ignored", beam
            )
            beam = None
    vad = data.get("vad_filter")
    if vad is not None and not isinstance(vad, bool):
        logger.warning(
            "asr_override.json vad_filter=%r invalid (need bool) — ignored", vad
        )
        vad = None
    return beam, vad


def run_transcribe(job_id: str, cfg: Config, asr: ASRAdapter = None) -> bool:
    """
    Run the transcribe and sentences stages for a job.

    Args:
        job_id: The job ID to process
        cfg: Configuration object
        asr: ASR adapter (if None, uses get_adapter to create one)

    Returns:
        True if successful

    Raises:
        Exception: If the operation fails
    """
    db = Database(cfg)

    # Load the job data
    job = db.get_job(job_id)
    if not job:
        raise ValueError(f"Job {job_id} not found in database")

    # Get the audio path produced by the M1 audio stage
    job_dir = cfg.resolved_data_dir / "jobs" / job_id
    audio_wav_path = job_dir / "audio.wav"

    if not audio_wav_path.exists():
        raise FileNotFoundError(f"Audio file not found: {audio_wav_path}")

    # Get adapter if not provided
    if asr is None:
        asr = get_adapter(cfg)

    transcribe_stage_name = "transcribe"
    sentences_stage_name = "sentences"
    current_stage = transcribe_stage_name

    try:
        # Stage 1: transcribe (skip if already completed with an existing artifact)
        transcribe_stage = db.get_stage(job_id, transcribe_stage_name)
        words_json_path = job_dir / "words.json"

        if (transcribe_stage
                and transcribe_stage["state"] == "completed"
                and transcribe_stage.get("artifact_path")
                and Path(transcribe_stage["artifact_path"]).exists()):
            words_json_path = Path(transcribe_stage["artifact_path"])
        else:
            db.create_stage(job_id, transcribe_stage_name)
            # M3d (2026-12-07, docs/spec/m3.md): the job-scoped
            # `asr_override.json` (written by POST /jobs/{id}/asr-override)
            # overrides the ASR decode knobs for THIS job — same precedent
            # as the selection stage's gate_override.json. Malformed file
            # can never break the pipeline (config defaults + a logged note).
            beam_size, vad_filter = _load_asr_override(job_dir)
            words = asr.transcribe(
                audio_wav_path, beam_size=beam_size, vad_filter=vad_filter
            )

            words_artifact = WordsArtifact(schema_version=1, words=words)
            with open(words_json_path, "w") as f:
                json.dump(words_artifact.model_dump(), f, indent=2)

            db.update_stage(job_id, transcribe_stage_name, "completed",
                            artifact_path=str(words_json_path))

        # Stage 2: build sentences from words (deterministic, cheap to redo)
        current_stage = sentences_stage_name
        db.create_stage(job_id, sentences_stage_name)

        with open(words_json_path) as f:
            words_data = json.load(f)

        words = [Word(**word_dict) for word_dict in words_data["words"]]
        sentences = build_sentences(words)

        sentences_artifact = SentencesArtifact(schema_version=1, sentences=sentences)
        sentences_json_path = job_dir / "sentences.json"
        with open(sentences_json_path, "w") as f:
            json.dump(sentences_artifact.model_dump(), f, indent=2)

        db.update_stage(job_id, sentences_stage_name, "completed",
                        artifact_path=str(sentences_json_path))

        # P4 (2026-12-10): mirror the adapter's CPU-fallback note into a
        # tiny sidecar the job head can read cheaply (words.json is MBs —
        # never poll that). A successful rerun CLEARS a stale note.
        note_path = job_dir / "asr_note.txt"
        note = getattr(asr, "last_load_note", None)
        if note:
            note_path.write_text(note + "\n")
        elif note_path.exists():
            note_path.unlink()

        # Job continues to the next pipeline stages
        db.update_job_state(job_id, "queued")
        return True

    except Exception as e:
        # Mark the failing stage and the job
        try:
            db.update_stage(job_id, current_stage, "failed", error=str(e))
        except Exception:
            pass  # make sure the job is still marked failed
        db.update_job_state(job_id, "failed")
        raise

    finally:
        # Always close the adapter
        try:
            asr.close()
        except Exception:
            pass


__all__ = ["run_transcribe"]
