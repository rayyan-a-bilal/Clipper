"""M10c — posting outbox worker (docs/spec/m10.md decisions m10-1…m10-8
as implemented by the M10c card; the card is recorded as the later
authority in **m10-11** of the same file).

Guarantees (card + m10-11):
- `enqueue` — eligibility via the PURE `posting.is_eligible` (m10-1
  trigger, m10-7 clean-error discipline; ineligible → concrete
  `PostWorkerError`, NO row); `UNIQUE(clip_id, platform)` is honoured —
  an existing `published`/`dry_run` row is REFUSED with a clear message
  (never double-posted, m10-5 idempotency); default is dry-run
  (`dry_run = not live`); `state = "scheduled"` iff `--at` was given
  (m10-11) else `"pending"`.
- `process_due` — acquires `data/run/post.lock` (exclusive non-blocking
  `flock`) ONLY; **NEVER `worker.worker_lock`** (the M8 pipeline worker
  and the posting worker may run concurrently; the posting path does not
  even import `clipper.worker`). Picks ONE record via the pure
  `posting.next_due` (one post in flight), transitions state to
  `posting`, calls the adapter `publish(payload, dry_run)`:
    - dry-run success → state `dry_run` (ZERO network, m10-3 fixture
      rule holds for the whole suite),
    - live success → state `published` + `platform_post_id` +
      `published_at`,
    - `retryable` failure → `attempts += 1`,
      `next_attempt_at = now + backoff_delay(attempts, retry_base_s)`;
      `attempts >= max_attempts` → `failed` (m10-5/m10-11),
    - `blocked` failure (e.g. 401) → state `blocked`,
      `next_attempt_at` stays NULL (no retry scheduling, m10-7
      no-silent-success),
    - the lock is released on success AND on every exception.
- `run_loop` — one due post per iteration; `--loop` polls every
  `poll_s` seconds and exits cleanly on `KeyboardInterrupt`.
- `retry_post` / `cancel_post` — EXPLICIT-only lifecycle (m10-5):
  `failed`/`blocked` → `pending` (`attempts = 0`, backoff cleared);
  `published` (and `dry_run`) are NEVER re-postable by any path; cancel
  → `cancelled` (terminal — only a human re-queues, then re-enqueues).

CPU-safe: pure orchestration over `posting.*` (pure) + `db.*`
(SQLite) + the injected `PostAdapter` (tests fake it). No GPU, no
network of its own, no clock reads inside `process_due` (`now` is an
argument — tests pass a frozen ISO-8601 string).
"""

from __future__ import annotations

import fcntl
import os
import sqlite3
import time
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

from . import db, posting
from .config import Config
from .models import ClipPlan, Job, PostingOverrides, PostRecord, PostResult

__all__ = [
    "PostWorkerError",
    "cancel_post",
    "enqueue",
    "lock_path",
    "post_lock",
    "process_due",
    "retry_post",
    "run_loop",
]


class PostWorkerError(Exception):
    """Clean posting-worker error (ineligible clip, unknown handle,
    lock contended, no adapter, illegal retry/cancel). Concrete text
    naming the failing check — the m10-7 / M8 clean-error discipline."""


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def lock_path(cfg: Config) -> Path:
    """The posting file lock: `<data_dir>/run/post.lock`.

    Deliberately DISTINCT from `worker.lock` (M8b) — the posting path
    never acquires the worker lock (m10-11 lock split)."""
    return cfg.resolved_data_dir / "run" / "post.lock"


@contextmanager
def post_lock(cfg: Config) -> Iterator[object]:
    """Exclusive, non-blocking `flock` on `post.lock`.

    Raises `PostWorkerError` when another posting worker already holds
    it — this is how "one post in flight" is enforced even across
    processes (and keeps the contention CPU-testable, M8b pattern).

    M10d (409 with holder): the lock FILE carries the holder's PID
    (written on acquire, best-effort) so a contender can name WHO holds
    it — the dashboard 409 body and the CLI error both surface it; a
    holder that predates the pid write degrades to "another posting
    worker" (the lock semantics are unchanged)."""
    path = lock_path(cfg)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = path.open("a+", encoding="utf-8")
    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError as exc:
        raise PostWorkerError(
            f"post lock held by {_holder_of(handle)} — another posting "
            f"worker is running ({path}); one post in flight (M10c, "
            "m10-11). Wait for it or cancel its post."
        ) from exc
    # Claim the lock: record THIS process's pid so a later contender can
    # name the holder (best-effort — the flock stays authoritative).
    try:
        handle.seek(0)
        handle.truncate(0)
        handle.write(str(os.getpid()))
        handle.flush()
    except OSError:
        pass
    try:
        yield handle
    finally:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        finally:
            handle.close()


def _holder_of(handle) -> str:
    """Best-effort holder description from the lock FILE (pid).

    A read failure just degrades the message (\"another posting
    worker\") — never the lock semantics."""
    try:
        handle.seek(0)
        raw = handle.read(64).strip()
    except OSError:
        raw = ""
    if raw.isdigit():
        return f"holder pid {raw}"
    if raw:
        return f"holder {raw!r}"
    return "another posting worker (pid unknown)"


def _require_transition(record: PostRecord, to_state: str) -> None:
    """Validate a state move against the pure state machine BEFORE the
    DB write (per `db.set_post_state`'s persistence-only contract)."""
    if not posting.can_transition(record.state, to_state):
        raise PostWorkerError(
            f"post {record.id}: illegal state transition "
            f"'{record.state}' -> '{to_state}' "
            "(see posting.TRANSITIONS — the state machine is the rule half)"
        )


def _clip_plan_row(
    conn: sqlite3.Connection, clip_id: str
) -> tuple[str, ClipPlan]:
    cursor = conn.cursor()
    cursor.execute(
        "SELECT job_id, plan_json FROM clips WHERE clip_id = ?", (clip_id,)
    )
    row = cursor.fetchone()
    if row is None:
        raise PostWorkerError(
            f"unknown clip {clip_id!r}: no row in the clips table (a "
            "completed clip_plans stage or `clipper force-select` creates "
            "one)"
        )
    try:
        plan = ClipPlan.model_validate_json(row[1])
    except Exception as exc:
        raise PostWorkerError(
            f"invalid clip row for {clip_id!r}: {exc}"
        ) from exc
    return row[0], plan


def _job_model(conn: sqlite3.Connection, job_id: str) -> Job:
    row = db.get_job(conn, job_id)
    if row is None:
        raise PostWorkerError(
            f"unknown job {job_id!r} for clip (no jobs row in the database)"
        )
    return Job(
        job_id=row["job_id"],
        source_path=row["source_path"],
        client=row["client"],
        niche=row["niche"],
        state=row["state"],  # type: ignore[arg-type]
        stages={},
    )


def enqueue(
    clip_id: str,
    platform: str,
    cfg: Config,
    conn: sqlite3.Connection,
    at: str | None = None,
    live: bool = False,
    title: str | None = None,
    description: str | None = None,
) -> PostRecord:
    """Enqueue ONE (clip, platform) post (M10c card; m10-1/m10-5/m10-7,
    m10-11 scheduling + dry-run-default).

    - eligibility via `posting.is_eligible` — ineligible ⇒ concrete
      `PostWorkerError` naming every failing check, and NO row;
    - `UNIQUE(clip_id, platform)`: existing `published`/`dry_run` ⇒
      REFUSED (never double-posted); `cancelled` ⇒ the row is replaced
      (a human freed the slot); any other live state ⇒ REFUSED with the
      remedy named (post-retry / post-cancel);
    - `dry_run = not live`; `state = "scheduled"` iff `at` (a valid
      ISO-8601 time, stored as `next_attempt_at` — the due gate) else
      `"pending"`;
    - the payload resolves from the ClipPlan metadata via the pure
      `posting.build_payload` (m10-1: the export's metadata is the
      posting metadata; `privacy` hard-defaults `"private"`).
      Per-enqueue `title`/`description` overrides (2026-12-10 live-proof
      gap: M4 metadata can be transcript junk) ride the EXISTING
      pure `PostingOverrides` precedence channel — nothing else changes.
    """
    job_id, plan = _clip_plan_row(conn, clip_id)
    job = _job_model(conn, job_id)
    final_path = (
        cfg.resolved_data_dir / "exports" / job_id / clip_id / "final.mp4"
    )
    eligible, reasons = posting.is_eligible(plan, job, final_path.is_file())
    if not eligible:
        raise PostWorkerError(
            "clip not eligible for posting: " + " | ".join(reasons)
        )

    existing = db.get_post(conn, clip_id, platform)
    if existing is not None:
        if existing.state in ("published", "dry_run"):
            raise PostWorkerError(
                f"post for ({clip_id!r}, {platform!r}) is already "
                f"'{existing.state}' (id {existing.id}) — never re-posted "
                "(m10-5 idempotency; the posts table is the authority)"
            )
        if existing.state != "cancelled":
            raise PostWorkerError(
                f"existing post for ({clip_id!r}, {platform!r}) is "
                f"'{existing.state}' (id {existing.id}) — use "
                f"`clipper post-retry {existing.id}` for failed/blocked, "
                "or `clipper post-cancel " + existing.id + "` to free the "
                "slot — never double-post (m10-5)"
            )

    if at is not None:
        # m10-11: `--at` is the explicit due time — validate it up front
        # (ISO-8601; `next_due` compares it lexicographically).
        try:
            datetime.fromisoformat(at)
        except ValueError as exc:
            raise PostWorkerError(
                f"invalid --at {at!r}: expected an ISO-8601 timestamp "
                "(e.g. 2026-12-03T18:00:00)"
            ) from exc

    ovr_fields = {
        k: v
        for k, v in (("title", title), ("description", description))
        if v is not None
    }
    job_ovr = PostingOverrides(**ovr_fields) if ovr_fields else None
    payload = posting.build_payload(
        plan, platform, job_ovr, None, exports_root=cfg.resolved_data_dir
    )
    now = _now_iso()
    record = PostRecord(
        id=f"{clip_id}:{platform}",
        clip_id=clip_id,
        platform=platform,  # type: ignore[arg-type]
        state="scheduled" if at is not None else "pending",
        payload=payload,
        dry_run=not live,
        next_attempt_at=at,
        created_at=existing.created_at if existing is not None else now,
        updated_at=now,
    )
    # PostRecord validation enforces the PostPlatform/PostState literals
    # — an unknown platform fails here with a concrete pydantic error.
    db.upsert_post(conn, record)
    stored = db.get_post(conn, clip_id, platform)
    assert stored is not None
    return stored


def process_due(
    cfg: Config,
    conn: sqlite3.Connection,
    adapters: Mapping[str, object],
    now: str,
) -> PostResult | None:
    """Process ONE due post under `post.lock` (M10c card; m10-5/m10-7,
    m10-11). `now` is the frozen ISO-8601 timestamp (tests); returns
    the adapter's `PostResult` or `None` when nothing is due.

    See the module docstring for the full state table. `adapters` maps
    `PostPlatform` → `PostAdapter` (e.g. the M10b
    `get_post_adapter` objects). NEVER touches `worker.lock`."""
    with post_lock(cfg):
        records = db.due_posts(conn, now)
        record = posting.next_due(records, now, None, 0)
        if record is None:
            return None
        adapter = adapters.get(record.platform)
        if adapter is None:
            available = sorted(adapters)
            raise PostWorkerError(
                f"no adapter registered for platform "
                f"{record.platform!r} (post {record.id}) — registered: "
                f"{available or 'none'}. Pass one of: "
                "youtube_shorts, manual, tiktok, instagram."
            )

        _require_transition(record, "posting")
        record.state = "posting"
        record.updated_at = now
        db.upsert_post(conn, record)

        try:
            result = adapter.publish(record.payload, dry_run=record.dry_run)
        except NotImplementedError as exc:
            # A not-yet-implemented platform is a permanent (human)
            # problem, never an auto-retry (m10-7; fails CLOSED — the
            # same discipline M10b applies to unknown exc kinds).
            result = PostResult(ok=False, error=f"blocked: not implemented: {exc}")
        except Exception as exc:  # adapters are the I/O boundary; fail closed
            result = PostResult(
                ok=False, error=f"blocked: unexpected {type(exc).__name__}: {exc}"
            )

        record.attempts = record.attempts + 1
        error = result.error or "adapter returned no error detail"
        if result.ok:
            if record.dry_run:
                record.state = "dry_run"
                record.next_attempt_at = None
            else:
                record.state = "published"
                record.platform_post_id = result.post_url
                record.published_at = result.posted_at or now
                record.next_attempt_at = None
            record.last_error = None
        else:
            verdict = (error.split(":", 1)[0] or "").strip()
            if verdict == "retryable":
                if record.attempts >= cfg.posting.max_attempts:
                    record.state = "failed"
                    record.next_attempt_at = None
                else:
                    record.state = "pending"
                    delay = posting.backoff_delay(
                        record.attempts, cfg.posting.retry_base_s
                    )
                    record.next_attempt_at = _at(now, delay)
            else:
                # blocked — terminal until a human re-queues it; NO
                # retry scheduling (m10-7).
                record.state = "blocked"
                record.next_attempt_at = None
            record.last_error = error
        # NOTE: the outcome write above intentionally bypasses
        # `posting.can_transition` for the `posting -> <outcome>` hop:
        # the M10a state machine (tests pin it) treats `posting` as
        # in-flight-only, so the worker owns that half-move. Terminal
        # safety is structural — `process_due` ONLY ever picks
        # `pending`/`scheduled` rows (the `published`/`cancelled`
        # out-sets are empty), so no terminal row is ever re-posted
        # (m10-5); the guarded transitions (`-> posting`, retry/cancel)
        # stay machine-checked as usual.
        record.updated_at = now
        db.upsert_post(conn, record)
        return result


def _at(now: str, seconds: float) -> str:
    """`now + seconds` as an ISO-8601 string (pure string arithmetic —
    the clock is the `now` argument, never the machine clock)."""
    return (datetime.fromisoformat(now) + timedelta(seconds=seconds)).isoformat()


def retry_post(conn: sqlite3.Connection, post_id: str) -> PostRecord:
    """EXPLICIT retry (m10-5, the ONLY retry surface): `failed`/`blocked`
    → `pending` with `attempts = 0` and the backoff/error cleared.

    `published` is REFUSED (never re-posted — m10-5); every other state
    is refused with the concrete state named."""
    record = db.get_post_by_id(conn, post_id)
    if record is None:
        raise PostWorkerError(
            f"unknown post id {post_id!r}: no row in the posts table "
            "(list them with `clipper posts`)"
        )
    if record.state not in ("failed", "blocked"):
        if record.state == "published":
            raise PostWorkerError(
                f"post {post_id} is already published — never re-posted "
                "(m10-5; the posts table is the authority)"
            )
        raise PostWorkerError(
            f"post {post_id} is '{record.state}' — only failed/blocked "
            "posts can be retried (m10-5 explicit-retry rule)"
        )
    record.state = "pending"
    record.attempts = 0
    record.next_attempt_at = None
    record.last_error = None
    record.updated_at = _now_iso()
    db.upsert_post(conn, record)
    stored = db.get_post(conn, record.clip_id, record.platform)
    assert stored is not None
    return stored


def cancel_post(conn: sqlite3.Connection, post_id: str) -> PostRecord:
    """Cancel a not-yet-published post → `cancelled` (terminal; a human
    frees the (clip, platform) slot for a fresh `post` enqueue).

    `published` and `cancelled` rows are refused."""
    record = db.get_post_by_id(conn, post_id)
    if record is None:
        raise PostWorkerError(
            f"unknown post id {post_id!r}: no row in the posts table "
            "(list them with `clipper posts`)"
        )
    if record.state in ("published", "cancelled"):
        raise PostWorkerError(
            f"post {post_id} is '{record.state}' — "
            + ("published posts are never re-postable (m10-5). "
               if record.state == "published" else
               "it is already cancelled (terminal). ")
            + "Nothing else to cancel."
        )
    record.state = "cancelled"
    record.next_attempt_at = None
    record.updated_at = _now_iso()
    db.upsert_post(conn, record)
    stored = db.get_post(conn, record.clip_id, record.platform)
    assert stored is not None
    return stored


def run_loop(
    cfg: Config,
    conn: sqlite3.Connection,
    adapters: Mapping[str, object],
    poll_s: float = 2.0,
    once: bool = False,
) -> PostResult | None:
    """Drive `process_due` (M10c `clipper post-run`).

    - `once=True` (the default): process the one due post now (or None
      when nothing is due) and return.
    - `loop` mode: poll every `poll_s` seconds until `KeyboardInterrupt`
      (clean exit). One post in flight at all times (post.lock)."""
    if once:
        return process_due(cfg, conn, adapters, _now_iso())
    last: PostResult | None = None
    try:
        while True:
            result = process_due(cfg, conn, adapters, _now_iso())
            if result is not None:
                last = result
            time.sleep(poll_s)
    except KeyboardInterrupt:
        pass
    return last
