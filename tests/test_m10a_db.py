"""M10a — posts migration-v4 + `clipper.db` posts-helper tests.

CPU-only, temp DB (no network). Covers docs/spec/m10.md M10-0 record
**m10-10** (posts migration-v4 additive column set + `idx_posts_clip_platform`)
and the additive `clipper.db` helpers: `upsert_post`, `get_post`,
`list_posts`, `set_post_state`, `due_posts`, `count_published_since`.

Verified:
- fresh init converges to schema version 4, posts gains the six M10
  columns + the unique index, and gains NO `scheduled_at` column (NN-1);
- simulated legacy v1/v2/v3 DBs migrate up to 4 with the M0 baseline
  columns (and rows) intact, old rows defaulting to
  `attempts=0 / dry_run=1 / rest NULL`;
- upsert is idempotent and conflict-stable (keeps the existing row's `id`,
  updates mutable fields — identity is (clip_id, platform));
- due_posts honours the explicit-retry `next_attempt_at` backoff gate
  (m10-5) at a frozen ISO-8601 clock; count_published_since feeds the
  daily-cap safety check (m10-10).
"""

import sqlite3

import pytest

from clipper.config import Config, PathsConfig
from clipper.db import (
    Database,
    count_published_since,
    due_posts,
    get_post,
    list_posts,
    set_post_state,
    upsert_post,
)
from clipper.models import PostPayload, PostRecord

T0 = "2026-12-02T00:00:00"
T_LATER = "2026-12-02T05:00:00"

M10_POSTS_COLS = {
    "platform_post_id", "attempts", "last_error", "published_at",
    "dry_run", "next_attempt_at",
}
BASE_POSTS_COLS = {"id", "clip_id", "platform", "state", "payload_json",
                   "created_at", "updated_at"}


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)


@pytest.fixture
def env(tmp_path):
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    return {"cfg": Config(paths=PathsConfig(data_dir=str(data_dir))),
            "data_dir": data_dir, "tmp": tmp_path}


def _payload(clip_id="abc-123") -> PostPayload:
    return PostPayload(
        clip_id=clip_id,
        platform="youtube_shorts",
        title="T",
        description="D",
        hashtags=["#a"],
        media_path="data/exports/j1/abc-123/final.mp4",
    )


def _record(**over) -> PostRecord:
    base = {
        "id": "P1",
        "clip_id": "abc-123",
        "platform": "youtube_shorts",
        "state": "pending",
        "payload": _payload(),
        "created_at": T0,
        "updated_at": T0,
    }
    base.update(over)
    return PostRecord(**base)


def _cols(conn, table):
    return {row[1] for row in conn.execute(f"PRAGMA table_info({table})")}


def _max_v(conn):
    return conn.execute("SELECT MAX(version) FROM schema_migrations").fetchone()[0]


# ---------------------------------------------------------------------------
# fresh init → schema v4 with the authoritative m10-10 column set
# ---------------------------------------------------------------------------

def test_fresh_init_converges_to_v4_with_m10_columns(env):
    db = Database(env["cfg"])
    conn = db.get_connection()
    try:
        # v5 (M13 users/sessions) is ADDITIVE — v4's contract is the columns.
        assert db.get_schema_version() >= 4
        posts = _cols(conn, "posts")
        assert BASE_POSTS_COLS | M10_POSTS_COLS <= posts
        # NN-1: no `scheduled_at` column anywhere in posts
        assert "scheduled_at" not in posts
        # unique identity index from the m10-10 record
        idx = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='index' "
            "AND name='idx_posts_clip_platform'"
        ).fetchone()
        assert idx is not None
    finally:
        conn.close()


def test_fresh_init_is_idempotent_reconverges_to_v4(env):
    first = Database(env["cfg"])
    assert first.get_schema_version() >= 4
    # second init on the same file must be a no-op (version unchanged)
    second = Database(env["cfg"])
    assert second.get_schema_version() == first.get_schema_version()
    conn = second.get_connection()
    try:
        assert "scheduled_at" not in _cols(conn, "posts")
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# simulated legacy v1 / v2 / v3 DBs migrate up to v4, old rows intact
# ---------------------------------------------------------------------------

def _seed_legacy_db(data_dir, version):
    """Build a pre-M10 `clipper.db` at the given schema version.

    Mirrors the REAL base schema (M0 tables) plus the v2/v3 additive
    artifacts so the migration ladder has something legitimate to apply.
    """
    db_path = data_dir / "clipper.db"
    conn = sqlite3.connect(db_path)
    cur = conn.cursor()
    cur.execute(
        "CREATE TABLE schema_migrations "
        "(version INTEGER PRIMARY KEY, applied_at TEXT)"
    )
    cur.execute(
        "INSERT INTO schema_migrations (version, applied_at) "
        "VALUES (?, '2026-01-01T00:00:00')",
        (version,),
    )
    cur.execute(
        "CREATE TABLE jobs (job_id TEXT PRIMARY KEY, source_path TEXT, "
        "client TEXT, niche TEXT, state TEXT, created_at TEXT, updated_at TEXT"
        + (", content_hash TEXT" if version >= 2 else "")
        + ")"
    )
    cur.execute(
        "CREATE TABLE stages (job_id TEXT, name TEXT, state TEXT, "
        "artifact_path TEXT, error TEXT, started_at TEXT, finished_at TEXT)"
    )
    cur.execute(
        "CREATE TABLE clips (clip_id TEXT PRIMARY KEY, job_id TEXT, "
        "plan_json TEXT, status TEXT, created_at TEXT, updated_at TEXT)"
    )
    cur.execute(
        "CREATE TABLE candidates (cand_id TEXT PRIMARY KEY, job_id TEXT, "
        "candidate_json TEXT, score_json TEXT)"
    )
    cur.execute(
        "CREATE TABLE posts (id TEXT PRIMARY KEY, clip_id TEXT, platform TEXT, "
        "state TEXT, payload_json TEXT, created_at TEXT, updated_at TEXT)"
    )
    if version >= 3:
        cur.execute(
            "CREATE TABLE job_reports (job_id TEXT PRIMARY KEY, "
            "report_json TEXT, updated_at TEXT)"
        )
    # a pre-M10 posts row (payload NULL) that must survive migration
    cur.execute(
        "INSERT INTO posts (id, clip_id, platform, state, payload_json, "
        "created_at, updated_at) VALUES ("
        "'OLD1', 'old-clip', 'manual', 'pending', NULL, "
        "'2026-01-01T00:00:00', '2026-01-01T00:00:00')"
    )
    conn.commit()
    conn.close()


@pytest.mark.parametrize("start_version", [1, 2, 3])
def test_legacy_db_migrates_to_v4_old_rows_intact(env, start_version):
    _seed_legacy_db(env["data_dir"], start_version)
    db = Database(env["cfg"])
    assert db.get_schema_version() >= 4  # v5 (M13) is additive
    conn = db.get_connection()
    try:
        posts = _cols(conn, "posts")
        # baseline untouched + M10 columns added, still no scheduled_at
        assert BASE_POSTS_COLS <= posts
        assert M10_POSTS_COLS <= posts
        assert "scheduled_at" not in posts
        # legacy row survived with column defaults applied
        row = conn.execute(
            "SELECT attempts, dry_run, platform_post_id, last_error, "
            "published_at, next_attempt_at FROM posts WHERE id='OLD1'"
        ).fetchone()
        assert tuple(row) == (0, 1, None, None, None, None)
        # and it is readable through the helper layer
        got = get_post(conn, "old-clip", "manual")
        assert got is not None
        assert got.payload.clip_id == "old-clip"
        assert got.attempts == 0 and got.dry_run is True
        # upsert works on the migrated legacy row (same identity)
        upsert_post(conn, _record(
            id="NEW", clip_id="old-clip", platform="manual",
            state="posting",
            payload=PostPayload(
                clip_id="old-clip", platform="manual", title="", description="",
                hashtags=[], media_path="",
            ),
            created_at=T0, updated_at=T0,
        ))
        assert len(list_posts(conn)) == 1
        assert get_post(conn, "old-clip", "manual").state == "posting"
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# upsert / get / list — idempotency + conflict-stable identity
# ---------------------------------------------------------------------------

def test_upsert_is_idempotent_and_conflict_stable(env):
    db = Database(env["cfg"])
    conn = db.get_connection()
    try:
        rec = _record()
        upsert_post(conn, rec)
        upsert_post(conn, rec)  # same record again → still one row
        assert len(list_posts(conn)) == 1

        # conflict on (clip_id, platform) with a DIFFERENT id:
        # the existing row's stable `id` is KEPT, mutable fields update
        upsert_post(conn, _record(id="OTHER", attempts=7))
        assert len(list_posts(conn)) == 1
        got = get_post(conn, "abc-123", "youtube_shorts")
        assert got.id == "P1"          # stable handle preserved
        assert got.attempts == 7       # mutable field updated

        assert get_post(conn, "nope", "manual") is None
    finally:
        conn.close()


def test_get_list_state_and_roundtrip(env):
    db = Database(env["cfg"])
    conn = db.get_connection()
    try:
        upsert_post(conn, _record())
        upsert_post(conn, _record(
            id="P2", clip_id="def-456", platform="tiktok", state="published",
            platform_post_id="https://youtu.be/def",
            published_at=T_LATER,
            payload=PostPayload(
                clip_id="def-456", platform="tiktok", title="t",
                description="d", hashtags=[], media_path="m",
            ),
        ))

        # list_posts filters
        assert len(list_posts(conn)) == 2
        assert len(list_posts(conn, state="pending")) == 1
        assert len(list_posts(conn, state="published")) == 1
        assert list_posts(conn, state="failed") == []
        assert len(list_posts(conn, clip_id="def-456")) == 1
        assert list_posts(conn, clip_id="other") == []

        # get_post round-trips the nested payload faithfully
        got = get_post(conn, "abc-123", "youtube_shorts")
        assert got.state == "pending"
        assert got.payload.clip_id == "abc-123"
        assert got.payload.privacy == "private"
        assert got.platform_post_id is None

        # set_post_state transitions the row (rule-halves live in posting.py)
        set_post_state(conn, "abc-123", "youtube_shorts", "posting")
        assert get_post(conn, "abc-123", "youtube_shorts").state == "posting"
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# due_posts — explicit-retry backoff gate (frozen ISO-8601 clock)
# ---------------------------------------------------------------------------

def test_due_posts_honours_next_attempt_at_gate(env):
    db = Database(env["cfg"])
    conn = db.get_connection()
    try:
        # no backoff set → due at any now
        upsert_post(conn, _record(id="P-noback"))
        assert [r.id for r in due_posts(conn, T0)] == ["P-noback"]

        # a backoff in the future is NOT due before it elapses…
        upsert_post(conn, _record(id="P-noback", next_attempt_at=T_LATER))
        early = "2026-12-02T01:00:00"
        assert due_posts(conn, early) == []
        # …and IS due once now >= next_attempt_at
        assert [r.id for r in due_posts(conn, T_LATER)] == ["P-noback"]

        # non-pending rows never surface
        upsert_post(conn, _record(id="P-noback", state="failed"))
        assert due_posts(conn, T_LATER) == []
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# count_published_since — feeds the daily-cap safety check (m10-10)
# ---------------------------------------------------------------------------

def test_count_published_since_window_and_scope(env):
    db = Database(env["cfg"])
    conn = db.get_connection()
    try:
        upsert_post(conn, _record(
            state="published", platform_post_id="https://youtu.be/abc",
            published_at=T_LATER,
        ))
        # inside the window
        assert count_published_since(conn, "youtube_shorts", T0) == 1
        # window starts after the publish → 0
        assert count_published_since(conn, "youtube_shorts", "2026-12-03T00:00:00") == 0
        # platform-scope isolation
        assert count_published_since(conn, "tiktok", T0) == 0
        # non-published states don't count
        upsert_post(conn, _record(id="P-g", clip_id="g", platform="tiktok",
                                  state="failed",
                                  payload=PostPayload(
                                      clip_id="g", platform="tiktok",
                                      title="t", description="d",
                                      hashtags=[], media_path="m"),
                                  published_at=T_LATER))
        assert count_published_since(conn, "youtube_shorts", T0) == 1
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
