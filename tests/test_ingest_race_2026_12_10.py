"""Ingest race fix (2026-12-10, prod incident on yt-download jobs).

Root cause (jobs 5b7d2e6b + b3dca00c, journal 18:44/18:47): the M11
download task creates the jobs row + runs `ingest`/`probe` and THEN
spends ~a minute extracting proxy.mp4/audio.wav. A pipeline RUN pressed
inside that window hit `run_ingest`'s content-hash early return ("row
exists and state != failed ⇒ done") — prep completed in ~166 ms with
NO artifacts and transcribe failed with "Audio file not found".
Before P5b the global worker.lock accidentally excluded this (both the
download lane and run_job held it); P5b's per-job locks removed that,
so the latent race became real.

Fix (two parts, both pinned here):
1. The early return must VERIFY readiness: all four fine stages
   completed AND the artifact files on disk. Anything else falls
   through to the retry path (reuse job, re-run stages).
2. A per-job `ingest.lock` flock (non-blocking) makes a second ingest
   of the SAME job refuse cleanly instead of double-writing files —
   the download lane and the pipeline prep can never collide, in any
   concurrency mode.

CPU-only: FixtureMediaAdapter + temp dirs.
"""

import fcntl
import os
import tempfile

import pytest

from src.clipper.adapters.media import FixtureMediaAdapter
from src.clipper.config import Config
from src.clipper.db import Database
from src.clipper.stages import StageError
from src.clipper.stages.ingest import run_ingest

STAGES = ("ingest", "probe", "proxy", "audio")


def _env(tmpdir):
    config = Config.load_config()
    config.paths.data_dir = tmpdir
    db = Database(config)
    conn = db.get_connection()
    source = os.path.join(tmpdir, "source.mp4")
    with open(source, "w") as f:
        f.write("fake source video")
    return config, conn, source


def _stage_states(conn, job_id):
    return {
        r[0]: r[1]
        for r in conn.execute(
            "SELECT name, state FROM stages WHERE job_id = ?", (job_id,)
        )
    }


def _full_ingest(tmpdir):
    config, conn, source = _env(tmpdir)
    job_id, is_new, _ = run_ingest(
        source=source, client="c", niche="n",
        cfg=config, conn=conn, media=FixtureMediaAdapter(),
    )
    return config, conn, source, job_id


# ------------------------------------------------------- 1. verify readiness ---


def test_early_return_verifies_artifact_files_exist(tmp_path):
    """All four stage rows say completed, but audio.wav is GONE (crash
    mid-write / purged file): the next run_ingest must NOT early-return
    — it re-runs and recreates the artifact."""
    with tempfile.TemporaryDirectory() as tmpdir:
        config, conn, source, job_id = _full_ingest(tmpdir)
        job_dir = os.path.join(tmpdir, "jobs", job_id)
        os.unlink(os.path.join(job_dir, "audio.wav"))
        # rows still say completed — the old code trusted them
        assert _stage_states(conn, job_id)["audio"] == "completed"

        jid, _is_new, _retry = run_ingest(
            source=source, client="c", niche="n",
            cfg=config, conn=conn, media=FixtureMediaAdapter(),
        )
        assert jid == job_id
        assert os.path.exists(os.path.join(job_dir, "audio.wav")), (
            "artifacts must be re-created when the early return's "
            "file check fails"
        )
        conn.close()


def test_partial_ingest_rows_rerun_not_early_return(tmp_path):
    """The download-window state: ingest+probe completed, proxy/audio
    still pending (extraction in flight elsewhere / died). run_ingest
    must re-run the missing stages instead of claiming done."""
    with tempfile.TemporaryDirectory() as tmpdir:
        config, conn, source, job_id = _full_ingest(tmpdir)
        conn.execute(
            "UPDATE stages SET state = 'pending', artifact_path = NULL "
            "WHERE job_id = ? AND name IN ('proxy', 'audio')",
            (job_id,),
        )
        conn.commit()
        job_dir = os.path.join(tmpdir, "jobs", job_id)
        os.unlink(os.path.join(job_dir, "proxy.mp4"))
        os.unlink(os.path.join(job_dir, "audio.wav"))

        jid, _is_new, _retry = run_ingest(
            source=source, client="c", niche="n",
            cfg=config, conn=conn, media=FixtureMediaAdapter(),
        )
        assert jid == job_id
        states = _stage_states(conn, job_id)
        assert all(states[s] == "completed" for s in STAGES)
        assert os.path.exists(os.path.join(job_dir, "proxy.mp4"))
        assert os.path.exists(os.path.join(job_dir, "audio.wav"))
        conn.close()


def test_ready_job_still_early_returns_fast(tmp_path):
    """The happy path is unchanged: all rows completed AND files exist
    → early return, artifacts NOT rewritten (mtime pinned)."""
    with tempfile.TemporaryDirectory() as tmpdir:
        config, conn, source, job_id = _full_ingest(tmpdir)
        job_dir = os.path.join(tmpdir, "jobs", job_id)
        wav = os.path.join(job_dir, "audio.wav")
        before = os.stat(wav).st_mtime_ns

        jid, is_new, retry = run_ingest(
            source=source, client="c", niche="n",
            cfg=config, conn=conn, media=FixtureMediaAdapter(),
        )
        assert (jid, is_new, retry) == (job_id, False, False)
        assert os.stat(wav).st_mtime_ns == before  # not re-extracted
        conn.close()


# ------------------------------------------------------- 2. ingest lock --------


def test_second_ingest_refuses_while_lock_held(tmp_path):
    """While another executor holds the job's ingest.lock (the M11
    download lane mid-extraction), run_ingest on the same source raises
    a CLEAN StageError — and never marks the job/stages failed (the
    other executor owns that bookkeeping)."""
    with tempfile.TemporaryDirectory() as tmpdir:
        config, conn, source, job_id = _full_ingest(tmpdir)
        # back to the download-window state so the early return can't
        # short-circuit before the lock is even tried
        conn.execute(
            "UPDATE stages SET state = 'pending', artifact_path = NULL "
            "WHERE job_id = ? AND name IN ('proxy', 'audio')",
            (job_id,),
        )
        conn.commit()
        lock_path = os.path.join(tmpdir, "jobs", job_id, "ingest.lock")
        held = open(lock_path, "a+")
        fcntl.flock(held.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            with pytest.raises(StageError, match="already in progress"):
                run_ingest(
                    source=source, client="c", niche="n",
                    cfg=config, conn=conn, media=FixtureMediaAdapter(),
                )
        finally:
            fcntl.flock(held.fileno(), fcntl.LOCK_UN)
            held.close()
        # the running executor's bookkeeping is untouched
        assert _stage_states(conn, job_id)["proxy"] == "pending"
        job_state = conn.execute(
            "SELECT state FROM jobs WHERE job_id = ?", (job_id,)
        ).fetchone()[0]
        assert job_state != "failed"
        conn.close()
