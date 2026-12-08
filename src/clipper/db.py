"""
SQLite database interface for clipper.
"""

import sqlite3
from datetime import datetime
from typing import Any

from .config import Config
from .models import JobReport, PostPayload, PostRecord


class Database:
    """SQLite database manager for clipper."""

    def __init__(self, config: Config):
        self.config = config
        self.db_path = self.config.resolved_data_dir / "clipper.db"
        self.init_db()

    def get_connection(self) -> sqlite3.Connection:
        """Get a database connection."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row  # Enable column access by name
        return conn

    def init_db(self):
        """Initialize the database with required tables."""
        conn = self.get_connection()
        cursor = conn.cursor()

        # Create schema migration table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                applied_at TEXT
            )
        """)

        # Create jobs table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS jobs (
                job_id TEXT PRIMARY KEY,
                source_path TEXT,
                client TEXT,
                niche TEXT,
                state TEXT,
                created_at TEXT,
                updated_at TEXT
            )
        """)

        # Create stages table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS stages (
                job_id TEXT,
                name TEXT,
                state TEXT,
                artifact_path TEXT,
                error TEXT,
                started_at TEXT,
                finished_at TEXT,
                PRIMARY KEY(job_id, name)
            )
        """)

        # Create clips table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS clips (
                clip_id TEXT PRIMARY KEY,
                job_id TEXT,
                plan_json TEXT,
                status TEXT,
                created_at TEXT,
                updated_at TEXT
            )
        """)

        # Create candidates table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS candidates (
                cand_id TEXT PRIMARY KEY,
                job_id TEXT,
                candidate_json TEXT,
                score_json TEXT
            )
        """)

        # Create posts table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS posts (
                id TEXT PRIMARY KEY,
                clip_id TEXT,
                platform TEXT,
                state TEXT,
                payload_json TEXT,
                created_at TEXT,
                updated_at TEXT
            )
        """)

        # Enable WAL mode (fetch the single result row so the statement is
        # complete — an unfetched statement blocks the final commit)
        cursor.execute("PRAGMA journal_mode=WAL").fetchone()

        # Check migration version and apply updates if needed
        self._apply_migrations(conn)

        conn.commit()
        conn.close()

    def _apply_migrations(self, conn):
        """Apply database migrations."""
        cursor = conn.cursor()

        # Get current schema version
        try:
            cursor.execute("SELECT MAX(version) FROM schema_migrations")
            result = cursor.fetchone()[0]
            version = result if result is not None else 0
        except Exception:
            version = 0

        # Migration v2: Add content_hash column and unique index (M1)
        if version < 2:
            try:
                cursor.execute("ALTER TABLE jobs ADD COLUMN content_hash TEXT")
                cursor.execute(
                    "CREATE UNIQUE INDEX IF NOT EXISTS idx_jobs_content_hash "
                    "ON jobs(content_hash)"
                )
            except Exception:
                # Column/index already present (e.g. DB built by the old
                # buggy init) — the v2 change is effectively applied.
                pass
            # Record on THIS connection: no second writer, no WAL busy
            # timeout (docs/spec/cards/m0-db-init-timeout.md).
            self._record_schema_version(cursor, 2)

        # Migration v3: per-job worker report table (M8a, docs/spec/m8.md)
        if version < 3:
            try:
                cursor.execute(
                    """
                    CREATE TABLE IF NOT EXISTS job_reports (
                        job_id TEXT PRIMARY KEY,
                        report_json TEXT,
                        updated_at TEXT
                    )
                    """
                )
            except Exception:
                pass
            self._record_schema_version(cursor, 3)

        # Migration v4: posts table — M10 posting records (M10-0 record
        # m10-10, docs/spec/m10.md). Additive ONLY: the M0 baseline
        # columns (id, clip_id, platform, state, payload_json,
        # created_at, updated_at) are untouched; six columns + one
        # UNIQUE index added; migrations v1–v3 are never edited.
        if version < 4:
            for ddl in (
                "ALTER TABLE posts ADD COLUMN platform_post_id TEXT",
                "ALTER TABLE posts ADD COLUMN attempts INTEGER NOT NULL DEFAULT 0",
                "ALTER TABLE posts ADD COLUMN last_error TEXT",
                "ALTER TABLE posts ADD COLUMN published_at TEXT",
                "ALTER TABLE posts ADD COLUMN dry_run INTEGER NOT NULL DEFAULT 1",
                "ALTER TABLE posts ADD COLUMN next_attempt_at TEXT",
            ):
                try:
                    cursor.execute(ddl)
                except Exception:
                    # Column already present (e.g. DB built by a newer
                    # init) — the v4 change for this column is
                    # effectively applied (same discipline as v2).
                    pass
            cursor.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_posts_clip_platform "
                "ON posts(clip_id, platform)"
            )
            # Record on THIS connection (M0 db-init fix pattern).
            self._record_schema_version(cursor, 4)

        # Migration v5: M13 auth — accounts + sessions (docs/spec/m13.md
        # DECIDED 2026-12-08, m13-3 amended). Additive ONLY; migrations
        # v1–v4 are never edited. Session tokens are stored HASHED
        # (SHA-256, m13-8) — a DB leak yields no usable sessions.
        if version < 5:
            try:
                cursor.execute(
                    "CREATE TABLE IF NOT EXISTS users ("
                    "username TEXT PRIMARY KEY, "
                    "password_hash TEXT NOT NULL, "
                    "created_at TEXT)"
                )
                cursor.execute(
                    "CREATE TABLE IF NOT EXISTS sessions ("
                    "token_hash TEXT PRIMARY KEY, "
                    "username TEXT NOT NULL, "
                    "created_at TEXT, "
                    "expires_at TEXT)"
                )
                cursor.execute(
                    "CREATE INDEX IF NOT EXISTS idx_sessions_username "
                    "ON sessions(username)"
                )
            except Exception:
                pass
            # Record on THIS connection (M0 db-init fix pattern).
            self._record_schema_version(cursor, 5)

    def _record_schema_version(self, cursor, version: int) -> None:
        """Record a migration on the caller's open cursor/connection.

        ``init_db`` commits schema + version rows together at the end, so
        no second connection (and no WAL write-lock contention) is ever
        needed — see docs/spec/cards/m0-db-init-timeout.md.
        """
        cursor.execute(
            "INSERT OR REPLACE INTO schema_migrations "
            "(version, applied_at) VALUES (?, ?)",
            (version, datetime.now().isoformat())
        )

    def get_schema_version(self) -> int | None:
        """Get current schema version."""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT MAX(version) FROM schema_migrations")
            result = cursor.fetchone()[0]
            return result if result is not None else 0
        except Exception:
            return 0
        finally:
            conn.close()

    def set_schema_version(self, version: int):
        """Set current schema version.

        Kept for API stability; ``init_db`` records migrations on its own
        connection (see ``_record_schema_version``).
        """
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            timestamp = datetime.now().isoformat()
            cursor.execute(
                "INSERT OR REPLACE INTO schema_migrations "
                "(version, applied_at) VALUES (?, ?)",
                (version, timestamp)
            )
            conn.commit()
        finally:
            conn.close()

    def get_all_jobs(self) -> list[dict[str, Any]]:
        """Get all jobs."""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT * FROM jobs ORDER BY created_at DESC")
            return [dict(row) for row in cursor.fetchall()]
        finally:
            conn.close()

    def get_job(self, job_id: str) -> dict[str, Any] | None:
        """Get a specific job."""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,))
            row = cursor.fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def create_job(
        self, job_id: str, source_path: str, client: str, niche: str
    ) -> bool:
        """Create a new job."""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            timestamp = datetime.now().isoformat()
            cursor.execute("""
                INSERT OR IGNORE INTO jobs
                (job_id, source_path, client, niche, state, created_at, updated_at)
                VALUES (?, ?, ?, ?, 'queued', ?, ?)
            """, (job_id, source_path, client, niche, timestamp, timestamp))
            conn.commit()
            return cursor.rowcount > 0
        except Exception:
            conn.rollback()
            return False
        finally:
            conn.close()

    def update_job_state(self, job_id: str, state: str) -> bool:
        """Update job state."""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            timestamp = datetime.now().isoformat()
            cursor.execute("""
                UPDATE jobs
                SET state = ?, updated_at = ?
                WHERE job_id = ?
            """, (state, timestamp, job_id))
            conn.commit()
            return cursor.rowcount > 0
        except Exception:
            conn.rollback()
            return False
        finally:
            conn.close()

    def get_all_stages_for_job(self, job_id: str) -> list[dict[str, Any]]:
        """Get all stages for a specific job."""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                "SELECT * FROM stages WHERE job_id = ? ORDER BY name", (job_id,)
            )
            return [dict(row) for row in cursor.fetchall()]
        finally:
            conn.close()

    def get_stage(self, job_id: str, stage_name: str) -> dict[str, Any] | None:
        """Get a specific stage for a job."""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                "SELECT * FROM stages WHERE job_id = ? AND name = ?",
                (job_id, stage_name)
            )
            row = cursor.fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def create_stage(
        self, job_id: str, stage_name: str, state: str = "pending"
    ) -> bool:
        """Create a new stage for a job."""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            timestamp = datetime.now().isoformat()
            cursor.execute("""
                INSERT OR IGNORE INTO stages
                (job_id, name, state, started_at, finished_at)
                VALUES (?, ?, ?, ?, ?)
            """, (job_id, stage_name, state, timestamp, None))
            conn.commit()
            return cursor.rowcount > 0
        except Exception:
            conn.rollback()
            return False
        finally:
            conn.close()

    def update_stage(
        self,
        job_id: str,
        stage_name: str,
        state: str,
        artifact_path: str | None = None,
        error: str | None = None,
    ) -> bool:
        """Update a stage state."""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            timestamp = datetime.now().isoformat()
            if state == "completed":
                cursor.execute("""
                    UPDATE stages
                    SET state = ?, artifact_path = ?, finished_at = ?
                    WHERE job_id = ? AND name = ?
                """, (state, artifact_path, timestamp, job_id, stage_name))
            elif state == "failed":
                cursor.execute("""
                    UPDATE stages
                    SET state = ?, error = ?, finished_at = ?
                    WHERE job_id = ? AND name = ?
                """, (state, error, timestamp, job_id, stage_name))
            else:
                cursor.execute("""
                    UPDATE stages
                    SET state = ?
                    WHERE job_id = ? AND name = ?
                """, (state, job_id, stage_name))
            conn.commit()
            return cursor.rowcount > 0
        except Exception:
            conn.rollback()
            return False
        finally:
            conn.close()

    def create_clip(
        self, clip_id: str, job_id: str, plan_json: str, status: str = "pending_qc"
    ) -> bool:
        """Create a new clip."""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            timestamp = datetime.now().isoformat()
            cursor.execute("""
                INSERT OR IGNORE INTO clips
                (clip_id, job_id, plan_json, status, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (clip_id, job_id, plan_json, status, timestamp, timestamp))
            conn.commit()
            return cursor.rowcount > 0
        except Exception:
            conn.rollback()
            return False
        finally:
            conn.close()

    def update_clip_status(self, clip_id: str, status: str) -> bool:
        """Update clip status."""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            timestamp = datetime.now().isoformat()
            cursor.execute("""
                UPDATE clips
                SET status = ?, updated_at = ?
                WHERE clip_id = ?
            """, (status, timestamp, clip_id))
            conn.commit()
            return cursor.rowcount > 0
        except Exception:
            conn.rollback()
            return False
        finally:
            conn.close()

    def get_all_clips(self) -> list[dict[str, Any]]:
        """Get all clips."""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("SELECT * FROM clips ORDER BY created_at DESC")
            return [dict(row) for row in cursor.fetchall()]
        finally:
            conn.close()

    def get_clips_for_job(self, job_id: str) -> list[dict[str, Any]]:
        """Get all clips for a specific job."""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute(
                "SELECT * FROM clips WHERE job_id = ? ORDER BY created_at DESC",
                (job_id,),
            )
            return [dict(row) for row in cursor.fetchall()]
        finally:
            conn.close()

    def create_candidate(
        self, cand_id: str, job_id: str, candidate_json: str, score_json: str
    ) -> bool:
        """Create a new candidate."""
        conn = self.get_connection()
        cursor = conn.cursor()
        try:
            cursor.execute("""
                INSERT OR IGNORE INTO candidates
                (cand_id, job_id, candidate_json, score_json)
                VALUES (?, ?, ?, ?)
            """, (cand_id, job_id, candidate_json, score_json))
            conn.commit()
            return cursor.rowcount > 0
        except Exception:
            conn.rollback()
            return False
        finally:
            conn.close()


# ---------------------------------------------------------------------------
# M8a worker helpers (module-level, take an open connection — used by the
# M8 worker layer; see docs/spec/m8.md). Additive: the Database class and
# its migrations above are untouched.
# ---------------------------------------------------------------------------


def _now_iso() -> str:
    return datetime.now().isoformat()


def get_job(conn: sqlite3.Connection, job_id: str) -> dict[str, Any] | None:
    """Return one job row as a dict, or None when the job is unknown."""
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,))
    row = cursor.fetchone()
    return dict(row) if row else None


def list_jobs(
    conn: sqlite3.Connection, state: str | None = None
) -> list[dict[str, Any]]:
    """List jobs (oldest first); optionally filter by `state`."""
    cursor = conn.cursor()
    if state is None:
        cursor.execute("SELECT * FROM jobs ORDER BY created_at ASC, job_id ASC")
    else:
        cursor.execute(
            "SELECT * FROM jobs WHERE state = ? "
            "ORDER BY created_at ASC, job_id ASC",
            (state,),
        )
    return [dict(row) for row in cursor.fetchall()]


def next_queued_job(conn: sqlite3.Connection) -> dict[str, Any] | None:
    """The oldest `queued` job (one job at a time — M8), or None."""
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM jobs WHERE state = 'queued' "
        "ORDER BY created_at ASC, job_id ASC LIMIT 1"
    )
    row = cursor.fetchone()
    return dict(row) if row else None


def set_job_state(
    conn: sqlite3.Connection, job_id: str, state: str
) -> None:
    """Set a job's state (queued/running/awaiting_qc/done/failed)."""
    conn.execute(
        "UPDATE jobs SET state = ?, updated_at = ? WHERE job_id = ?",
        (state, _now_iso(), job_id),
    )
    conn.commit()


def set_stage_state(
    conn: sqlite3.Connection,
    job_id: str,
    name: str,
    state: str,
    artifact_path: str | None = None,
    error: str | None = None,
) -> None:
    """Upsert a fine-grained stage row.

    - `state == "running"`: starts the stage (`started_at` set once and
      kept on re-entry), clears `finished_at`/`error`.
    - `state in {"done", "completed"}` (M1/M2 use `completed`): stamps
      `finished_at`, stores `artifact_path` when given.
    - `state == "failed"`: stamps `finished_at`, stores `error`.
    - `state == "pending"`: a clean pending row (all fields reset).
    Omitted `artifact_path`/`error` keep (or clear) the previous values;
    calling it twice with the same arguments is idempotent.
    """
    cursor = conn.cursor()
    cursor.execute(
        "SELECT started_at, finished_at, artifact_path FROM stages "
        "WHERE job_id = ? AND name = ?",
        (job_id, name),
    )
    row = cursor.fetchone()
    prev_started = row[0] if row else None
    prev_artifact = row[2] if row else None

    now = _now_iso()
    if state == "running":
        started_at, finished_at = (prev_started or now), None
        artifact, error = artifact_path or prev_artifact, None
    elif state in ("done", "completed", "failed"):
        started_at, finished_at = prev_started, now
        if state == "failed":
            artifact, error = None, error
        else:
            artifact, error = artifact_path or prev_artifact, None
    else:  # "pending" — clean reset
        started_at, finished_at, artifact, error = None, None, None, None

    cursor.execute(
        "INSERT OR REPLACE INTO stages "
        "(job_id, name, state, artifact_path, error, started_at, finished_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (job_id, name, state, artifact, error, started_at, finished_at),
    )
    conn.commit()


def reset_failed_stages(conn: sqlite3.Connection, job_id: str) -> int:
    """Reset this job's `failed` stage rows to `pending` (M8 `--retry`).

    Only `failed` rows are touched; `done`/`completed`/`running`/`
    pending` rows are left as-is. Returns the number of rows reset.
    """
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE stages "
        "SET state = 'pending', artifact_path = NULL, error = NULL, "
        "started_at = NULL, finished_at = NULL "
        "WHERE job_id = ? AND state = 'failed'",
        (job_id,),
    )
    conn.commit()
    return cursor.rowcount


def write_job_report(
    conn: sqlite3.Connection, job_id: str, report: JobReport
) -> str:
    """Persist a `JobReport` (canonical `indent=2` JSON) for one job.

    Upserts the `job_reports` table (migration v3) and returns the
    JSON string the M8 worker also writes to `data/jobs/<job_id>/
    report.json` (M8a judgment note — the file write itself belongs
    to the worker loop, not to the DB layer).
    """
    report_json = report.model_dump_json(indent=2)
    conn.execute(
        "INSERT OR REPLACE INTO job_reports (job_id, report_json, updated_at) "
        "VALUES (?, ?, ?)",
        (job_id, report_json, _now_iso()),
    )
    conn.commit()
    return report_json


# ---------------------------------------------------------------------------
# M10a — posts-table helpers (docs/spec/m10.md m10-10; migration v4).
# Follows the M8a additive pattern (module-level `conn` first argument).
# ---------------------------------------------------------------------------

def _post_to_record(row: dict[str, Any]) -> PostRecord:
    """Map a `posts` row to a `PostRecord` (m10-10 mapping rules).

    `payload_json` is the canonical `PostPayload.model_dump_json()`;
    legacy M0-era rows (NULL payload) fall back to a minimal payload
    built from the row's own clip_id/platform so `get_post` never
    crashes on pre-v4 rows."""
    payload_json = row.get("payload_json")
    if payload_json:
        payload = PostPayload.model_validate_json(payload_json)
    else:  # M0-era row — best-effort reconstruction, no I/O
        payload = PostPayload(
            clip_id=row["clip_id"],
            platform=row["platform"],
            title="",
            description="",
            hashtags=[],
            media_path="",
        )
    return PostRecord(
        schema_version=1,
        id=row["id"],
        clip_id=row["clip_id"],
        platform=row["platform"],
        state=row["state"],
        payload=payload,
        platform_post_id=row.get("platform_post_id"),
        attempts=row.get("attempts") or 0,
        last_error=row.get("last_error"),
        published_at=row.get("published_at"),
        dry_run=bool(row.get("dry_run", 1)),
        next_attempt_at=row.get("next_attempt_at"),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def upsert_post(conn: sqlite3.Connection, record: PostRecord) -> None:
    """Insert-or-update a `PostRecord` keyed by (clip_id, platform).

    The v4 UNIQUE index `idx_posts_clip_platform` defines the identity:
    one post per clip per platform (m10-5 idempotency surface). On
    conflict the M10 mutable fields are replaced with the caller's
    values, but the EXISTING row's stable `id` and `created_at` are
    kept (m10-1: the row's handle is stable across its lifetime; the
    identity is (clip_id, platform)); `updated_at` always reflects
    this write. Calling twice with the same record is idempotent."""
    now = _now_iso()
    conn.execute(
        """
        INSERT INTO posts
            (id, clip_id, platform, state, payload_json,
             platform_post_id, attempts, last_error, published_at,
             dry_run, next_attempt_at, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(clip_id, platform) DO UPDATE SET
            state = excluded.state,
            payload_json = excluded.payload_json,
            platform_post_id = excluded.platform_post_id,
            attempts = excluded.attempts,
            last_error = excluded.last_error,
            published_at = excluded.published_at,
            dry_run = excluded.dry_run,
            next_attempt_at = excluded.next_attempt_at,
            updated_at = excluded.updated_at
        """,
        (
            record.id,
            record.clip_id,
            record.platform,
            record.state,
            record.payload.model_dump_json(),
            record.platform_post_id,
            record.attempts,
            record.last_error,
            record.published_at,
            1 if record.dry_run else 0,
            record.next_attempt_at,
            record.created_at,
            now,
        ),
    )
    conn.commit()


def get_post(
    conn: sqlite3.Connection, clip_id: str, platform: str
) -> PostRecord | None:
    """Fetch one post record by its (clip_id, platform) identity."""
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM posts WHERE clip_id = ? AND platform = ?",
        (clip_id, platform),
    )
    row = cursor.fetchone()
    return _post_to_record(dict(row)) if row else None


def get_post_by_id(conn: sqlite3.Connection, post_id: str) -> PostRecord | None:
    """Fetch one post record by its stable `id` (M10c `post-retry` /
    `post-cancel` address it by this handle)."""
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM posts WHERE id = ?", (post_id,))
    row = cursor.fetchone()
    return _post_to_record(dict(row)) if row else None


def list_posts(
    conn: sqlite3.Connection,
    state: str | None = None,
    clip_id: str | None = None,
) -> list[PostRecord]:
    """List post records, optionally filtered by `state` and/or `clip_id`."""
    sql = "SELECT * FROM posts"
    conds: list[str] = []
    args: list[Any] = []
    if state is not None:
        conds.append("state = ?")
        args.append(state)
    if clip_id is not None:
        conds.append("clip_id = ?")
        args.append(clip_id)
    if conds:
        sql += " WHERE " + " AND ".join(conds)
    sql += " ORDER BY created_at ASC, clip_id ASC"
    cursor = conn.cursor()
    cursor.execute(sql, args)
    return [_post_to_record(dict(row)) for row in cursor.fetchall()]


def set_post_state(
    conn: sqlite3.Connection, clip_id: str, platform: str, state: str
) -> None:
    """Transition a post's `state` (validate with `posting.can_transition`
    BEFORE calling — this is the persistence half, not the rule half)."""
    conn.execute(
        "UPDATE posts SET state = ?, updated_at = ? "
        "WHERE clip_id = ? AND platform = ?",
        (state, _now_iso(), clip_id, platform),
    )
    conn.commit()


def due_posts(conn: sqlite3.Connection, now: str) -> list[PostRecord]:
    """`pending` posts (and `scheduled` ones — m10-11 explicit `--at`
    due time) whose backoff/due gate has elapsed (m10-5).

    `next_attempt_at IS NULL` = never attempted / no backoff pending;
    otherwise due iff `next_attempt_at <= now` (ISO-8601 strings). NOT a
    scheduler (m10-7) — order only: earliest backoff first, then
    created order. Caller applies the daily cap / single-record pick
    (pure `posting.next_due`)."""
    cursor = conn.cursor()
    cursor.execute(
        "SELECT * FROM posts "
        "WHERE (state = 'pending' OR state = 'scheduled') "
        "AND (next_attempt_at IS NULL OR next_attempt_at <= ?) "
        "ORDER BY COALESCE(next_attempt_at, created_at) ASC, clip_id ASC",
        (now,),
    )
    return [_post_to_record(dict(row)) for row in cursor.fetchall()]


def count_published_since(
    conn: sqlite3.Connection, platform: str, since: str
) -> int:
    """Count `published` posts on `platform` at/after `since` (ISO-8601
    string compare) — feeds the `daily_cap` safety check (m10-10)."""
    cursor = conn.cursor()
    cursor.execute(
        "SELECT COUNT(*) FROM posts "
        "WHERE state = 'published' AND platform = ? AND published_at >= ?",
        (platform, since),
    )
    row = cursor.fetchone()
    return int(row[0]) if row else 0
