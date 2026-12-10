"""
Ingestion pipeline for clipper.
"""

import fcntl
import hashlib
import json
import os
import uuid
from datetime import datetime

from ..adapters.media import MediaAdapter, MediaError
from ..config import Config
from . import StageError


def compute_content_hash(path: str, max_bytes: int = 64 * 1024 * 1024) -> str:
    """
    Compute a content hash for the file based on size and first max_bytes of file.

    Args:
        path: Path to the file
        max_bytes: Maximum bytes to read from beginning of file

    Returns:
        Content hash string in format: "{size}:{sha256(first_max_bytes)}"
    """
    if not os.path.exists(path):
        raise StageError(f"Source file does not exist: {path}")

    size = os.path.getsize(path)

    # Read first max_bytes of file
    with open(path, 'rb') as f:
        data = f.read(max_bytes)

    # Calculate SHA256 hash of the data
    hash_obj = hashlib.sha256(data)
    hash_hex = hash_obj.hexdigest()

    return f"{size}:{hash_hex}"

def run_ingest(
    source: str,
    client: str,
    niche: str,
    cfg: Config,
    conn,
    media: MediaAdapter,
    mode: str = "smart",
    captions: bool = True,
    format: str = "tiktok",
) -> tuple[str, bool, bool]:
    """
    Run the ingest stage with idempotency checks.

    Q3 (quickclip card): ``mode`` is ``"smart"`` (default, unchanged
    behaviour) or ``"quick"``; ``captions`` records the user's caption
    choice at creation. Both are stored on the jobs row (migration v6)
    and default to backward-compatible values.

    Q4 (quickclip card): ``format`` is the job-level output-format
    preset (``tiktok`` default / ``landscape`` / ``square``, migration
    v7). New ClipPlans inherit it in the clip_plans stage.

    Returns:
        (job_id, is_new_job, should_retry)
    """
    # Check if source file exists and is readable
    if not os.path.exists(source):
        raise StageError(f"Source file does not exist: {source}")

    if not os.access(source, os.R_OK):
        raise StageError(f"Source file not readable: {source}")

    # Compute content hash
    try:
        content_hash = compute_content_hash(source)
    except Exception as e:
        raise StageError(f"Failed to compute content hash: {e}") from e

    data_dir = cfg.resolved_data_dir

    def _ingest_ready(jid: str) -> bool:
        """2026-12-10 race fix: are this job's ingest artifacts REALLY
        ready? All four fine stages completed AND the files on disk.

        Prod incident (jobs 5b7d2e6b/b3dca00c): the M11 download lane
        creates the jobs row first and extracts proxy/audio over the
        next ~minute; a RUN pressed inside that window hit the
        content-hash early return below and `prep` "completed" with no
        artifacts — transcribe then failed with "Audio file not found".
        A row-level check alone is not enough (a crashed run can leave
        rows completed with the files gone); the files are the truth.
        """
        cursor = conn.cursor()
        cursor.execute(
            "SELECT COUNT(*) FROM stages WHERE job_id = ? "
            "AND state = 'completed' AND name IN"
            " ('ingest', 'probe', 'proxy', 'audio')",
            (jid,),
        )
        if int(cursor.fetchone()[0]) < 4:
            return False
        job_dir = data_dir / "jobs" / jid
        return all(
            (job_dir / name).is_file()
            for name in ("ingest.json", "probe.json",
                         "proxy.mp4", "audio.wav")
        )

    # Check if we have a job with this content hash and state != failed
    job_id = str(uuid.uuid4().hex)
    is_retry = False
    try:
        # Query for existing job with the content hash
        cursor = conn.cursor()
        cursor.execute("""
            SELECT job_id, state FROM jobs WHERE content_hash = ?
        """, (content_hash,))
        result = cursor.fetchone()

        if result:
            existing_id, state = result

            # If it's already done or running AND its artifacts verify,
            # return existing job (2026-12-10: the readiness check is
            # what makes this safe — "row exists" alone lied during the
            # download lane's extraction window).
            if state != 'failed' and _ingest_ready(existing_id):
                # Re-submission of known content: honour the NEW request's
                # mode/captions/format so a quick re-submit still takes
                # effect.
                cursor.execute(
                    "UPDATE jobs SET mode = ?, captions = ?, format = ?, "
                    "updated_at = ? WHERE job_id = ?",
                    (
                        mode, 1 if captions else 0, format,
                        datetime.now().isoformat(), existing_id,
                    ),
                )
                conn.commit()
                return existing_id, False, False

            # If it failed (or its artifacts don't verify — 2026-12-10
            # race fix), re-use the job and re-run the pipeline below.
            # NOTE: the destructive reset (DELETE stages + queued) happens
            # AFTER the per-job ingest.lock is taken further down — a
            # refused second executor must never touch the holder's rows.
            job_id = existing_id
            is_retry = True

    except Exception as e:
        raise StageError(f"Database query failed: {e}") from e

    # Create job directory
    job_dir = data_dir / "jobs" / job_id
    job_dir.mkdir(parents=True, exist_ok=True)

    # Create the job in database
    try:
        cursor = conn.cursor()
        timestamp = datetime.now().isoformat()

        # Insert initial job with content hash
        cursor.execute("""
            INSERT OR IGNORE INTO jobs
            (
                job_id, source_path, client, niche, state,
                content_hash, mode, captions, format, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, 'queued', ?, ?, ?, ?, ?, ?)
        """, (
            job_id, os.path.abspath(source), client, niche,
            content_hash, mode, 1 if captions else 0, format,
            timestamp, timestamp
        ))

        if cursor.rowcount == 0 and not is_retry:
            # Job already exists (and we're not re-running a failed one)
            cursor.execute(
                "SELECT job_id FROM jobs WHERE content_hash = ?", (content_hash,)
            )
            existing_job_id = cursor.fetchone()[0]
            return existing_job_id, False, False

        conn.commit()
    except Exception as e:
        raise StageError(f"Failed to create job in database: {e}") from e

    def check_stage_completed(stage_name: str) -> str | None:
        """
        Check if a stage is already completed.
        Returns artifact path if completed, None otherwise.
        """
        cursor = conn.cursor()
        cursor.execute("""
            SELECT artifact_path FROM stages
            WHERE job_id = ? AND name = ? AND state = 'completed'
        """, (job_id, stage_name))
        result = cursor.fetchone()
        return result[0] if result else None

    def mark_stage_failed(stage_name: str, error: str):
        """Mark a stage as failed."""
        cursor = conn.cursor()
        timestamp = datetime.now().isoformat()
        try:
            cursor.execute("""
                INSERT OR REPLACE INTO stages
                (job_id, name, state, error, finished_at)
                VALUES (?, ?, 'failed', ?, ?)
            """, (job_id, stage_name, error, timestamp))
            conn.commit()
        except Exception as e:
            raise StageError(f"Failed to mark stage {stage_name} as failed: {e}") from e

    def mark_stage_completed(stage_name: str, artifact_path: str = None):
        """Mark a stage as completed."""
        cursor = conn.cursor()
        timestamp = datetime.now().isoformat()
        try:
            cursor.execute("""
                INSERT OR REPLACE INTO stages
                (job_id, name, state, artifact_path, finished_at)
                VALUES (?, ?, 'completed', ?, ?)
            """, (job_id, stage_name, artifact_path, timestamp))
            conn.commit()
        except Exception as e:
            raise StageError(
                f"Failed to mark stage {stage_name} as completed: {e}"
            ) from e

    # 2026-12-10 race fix (part 2): ONE ingest at a time per job. The M11
    # download lane and a pipeline `prep` can otherwise double-write
    # proxy.mp4/audio.wav (P5b removed the accidental global-lock
    # exclusion). Non-blocking: the second executor refuses CLEANLY
    # without touching job/stage state (the holder owns the bookkeeping).
    ingest_lock = (job_dir / "ingest.lock").open("a+")
    try:
        fcntl.flock(ingest_lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        ingest_lock.close()
        raise StageError(
            f"ingest already in progress for job {job_id} ({exc}) — "
            "the download/ingest is still running; wait for it to "
            "finish, then RE-RUN"
        ) from exc

    # Lock held: NOW the retry reset is safe (see note above).
    if is_retry:
        cursor = conn.cursor()
        cursor.execute("DELETE FROM stages WHERE job_id = ?", (job_id,))
        cursor.execute("""
            UPDATE jobs SET state = 'queued', client = ?, niche = ?,
                mode = ?, captions = ?, format = ?, updated_at = ?
            WHERE job_id = ?
        """, (
            client, niche, mode, 1 if captions else 0, format,
            datetime.now().isoformat(), job_id,
        ))
        conn.commit()

    # Run stages in order
    # 2026-12-07 audit fix: track the stage actually in flight so a failure
    # marks ONLY that stage (the old handler marked all four with the same
    # error string — noisy stage table; see docs/AUDIT-2026-12-07.md §5.4).
    current_stage = "ingest"
    try:
        # Stage 1: Ingest
        ingest_artifact_path = str(job_dir / "ingest.json")
        ingest_data = {
            "job_id": job_id,
            "source_path": source,
            "content_hash": content_hash,
            "client": client,
            "niche": niche,
            "schema_version": 1
        }

        with open(ingest_artifact_path, 'w') as f:
            json.dump(ingest_data, f, indent=2)

        mark_stage_completed("ingest", ingest_artifact_path)

        # Stage 2: Probe
        current_stage = "probe"
        probe_artifact_path = str(job_dir / "probe.json")

        try:
            probe_result = media.probe(source)
        except MediaError as e:
            raise StageError(f"Failed to probe source: {e}") from e

        # Verify audio exists
        if not probe_result.has_audio:
            raise StageError("Source file has no audio stream")

        probe_data = {
            "duration_s": probe_result.duration_s,
            "width": probe_result.width,
            "height": probe_result.height,
            "fps": probe_result.fps,
            "vcodec": probe_result.vcodec,
            "acodec": probe_result.acodec,
            "has_audio": probe_result.has_audio,
            "size_bytes": probe_result.size_bytes,
            "schema_version": 1
        }

        with open(probe_artifact_path, 'w') as f:
            json.dump(probe_data, f, indent=2)

        mark_stage_completed("probe", probe_artifact_path)

        # Stage 3: Proxy
        current_stage = "proxy"
        proxy_artifact_path = str(job_dir / "proxy.json")
        proxy_video_path = str(job_dir / "proxy.mp4")

        try:
            proxy_info = media.make_proxy(source, proxy_video_path)
        except MediaError as e:
            raise StageError(f"Failed to create proxy: {e}") from e

        proxy_data = {
            "width": proxy_info.width,
            "height": proxy_info.height,
            "fps": proxy_info.fps,
            "path": proxy_info.path,
            "schema_version": 1
        }

        with open(proxy_artifact_path, 'w') as f:
            json.dump(proxy_data, f, indent=2)

        mark_stage_completed("proxy", proxy_artifact_path)

        # Stage 4: Audio extraction
        current_stage = "audio"
        audio_artifact_path = str(job_dir / "audio.json")
        audio_wav_path = str(job_dir / "audio.wav")

        try:
            audio_info = media.extract_wav(source, audio_wav_path)
        except MediaError as e:
            raise StageError(f"Failed to extract audio: {e}") from e

        audio_data = {
            "sample_rate": audio_info.sample_rate,
            "channels": audio_info.channels,
            "duration_s": audio_info.duration_s,
            "path": audio_info.path,
            "schema_version": 1
        }

        with open(audio_artifact_path, 'w') as f:
            json.dump(audio_data, f, indent=2)

        mark_stage_completed("audio", audio_artifact_path)

        # Update job state to queued (pipeline continues)
        cursor = conn.cursor()
        timestamp = datetime.now().isoformat()
        cursor.execute("""
            UPDATE jobs SET state = 'queued', updated_at = ? WHERE job_id = ?
        """, (timestamp, job_id))
        conn.commit()

        return job_id, not is_retry, is_retry  # is_new_job, should_retry

    except Exception as e:
        # Mark ONLY the stage that actually failed (2026-12-07 audit fix).
        # Completed stages keep their rows; retry (`db.reset_failed_stages`)
        # resets just this one and the completed-skip logic reuses the rest.
        mark_stage_failed(current_stage, str(e))

        cursor = conn.cursor()
        timestamp = datetime.now().isoformat()
        cursor.execute("""
            UPDATE jobs SET state = 'failed', updated_at = ? WHERE job_id = ?
        """, (timestamp, job_id))
        conn.commit()

        raise StageError(f"Ingest pipeline failed: {e}") from e
    finally:
        try:
            fcntl.flock(ingest_lock.fileno(), fcntl.LOCK_UN)
        finally:
            ingest_lock.close()
