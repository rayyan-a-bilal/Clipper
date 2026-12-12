"""M10d posting lane — shared service halves (UI-retirement T1b).

HISTORY: this file was the M10d dashboard posting surface (docs/spec/m10.md
m10-2…m10-6): classic GET pages (retired in T1a) + HTMX POST routes
``POST /clips/{id}/post``, ``/posts/{id}/retry``, ``/posts/{id}/cancel``
(retired in T1b — card ui-retirement-2026-12-12).

What SURVIVES is the shared half the R4 JSON mirrors
(``/api/ui/clips/{id}/posting``, ``/api/ui/posts/{id}/retry|cancel``)
consume — ONE copy of every rule:

- ``enqueue_post`` — the (clip, platform) enqueue rule: DRY-RUN by
  default (m10-3), LIVE requires the explicit two-step confirmation
  (``live=1`` + the typed clip id) and fails CLOSED otherwise;
- ``post_error_status`` + ``redact`` — the error→status map and the
  second deterministic credential-redaction pass;
- ``post_lock_state`` / ``_post_row`` / ``_outcome_message`` / ``_adapters``
  — the read-only lock probe + render-safe row builders.

Every state change still DELEGATES to ``clipper.post_worker`` under
``data/run/post.lock`` — NEVER ``worker.lock``. Credentials are NEVER
rendered anywhere.
"""

from __future__ import annotations

import fcntl
import re
from datetime import UTC, datetime
from typing import Any

from fastapi import FastAPI

from clipper import db, post_worker, posting
from clipper.adapters.credentials import REDACTED
from clipper.adapters.post import get_post_adapter
from clipper.models import ClipPlan, PostRecord

from . import routes as ro

__all__ = ["POST_PLATFORMS", "redact"]

# The PostPlatform vocabulary (m10-10). Since M10x (T1/I1, 2026-12-10)
# every platform has a LIVE adapter — the tuple is EMPTY; a platform
# missing credentials fails CLOSED at the adapter with a concrete
# `blocked: credentials: ...` (m10-7), so the gate stays as a hook for
# any future stub platform.
POST_PLATFORMS = ("youtube_shorts", "manual", "tiktok", "instagram")
UNIMPLEMENTED_NOW: tuple[str, ...] = ()

#: The state vocabulary the outbox renders (M10d page + R4 JSON mirror
#: read the SAME list — one source of truth).
POST_STATES = (
    "pending", "scheduled", "posting", "dry_run",
    "published", "failed", "blocked", "cancelled",
)


# ---------------------------------------------------------------------------
# redaction — second deterministic pass over any error text we render
# ---------------------------------------------------------------------------

_BEARER = re.compile(r"\bBearer\s+[A-Za-z0-9._~+/=-]+")
_KV_SECRET = re.compile(
    r"(?i)\b(client_secret|refresh_token|access_token|api_key|token|secret)"
    r"\s*[=:]\s*[\"']?[A-Za-z0-9._~+/=-]+"
)


def redact(text: str) -> str:
    """Redact credential-shaped tokens out of any text we render.

    Deterministic and idempotent (safe to apply to already-redacted
    text — the adapters' own ``<redacted>`` marker is left alone).
    Never raises: redaction must never break a page."""
    if not text:
        return text
    out = _BEARER.sub(f"Bearer {REDACTED}", text)
    out = _KV_SECRET.sub(lambda m: f"{m.group(1)}={REDACTED}", out)
    return out


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def post_lock_state(cfg: Any) -> dict[str, Any]:
    """Read-only probe of the posting lock (the J5 read-only-report
    pattern, flock-EXACT — file existence would lie here: the file is
    persistent while the flock is the state).

    Tries a NON-BLOCKING exclusive acquire: acquired+released = free;
    refused = held, and the holder's pid is read from the lock file
    (best-effort — `None` when the holder predates the pid write).
    Never raises and never blocks (read-only surface)."""
    path = post_worker.lock_path(cfg)
    if not path.is_file():
        return {"held": False, "pid": None, "path": str(path)}
    handle = path.open("a+", encoding="utf-8")
    try:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.seek(0)
            raw = handle.read(64).strip()
            return {
                "held": True,
                "pid": int(raw) if raw.isdigit() else None,
                "path": str(path),
            }
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        return {"held": False, "pid": None, "path": str(path)}
    finally:
        handle.close()


def _adapters(cfg: Any) -> dict[str, object]:
    """Build the real adapters for the request (tests monkeypatch
    ``clipper.web.posts.get_post_adapter`` — same seam as M10b/M10c)."""
    return {p: get_post_adapter(p, cfg) for p in POST_PLATFORMS}


# ---------------------------------------------------------------------------
# error → status map (the R4 JSON mirror dispatches on it; T1b deleted
# the classic flash-fragment builder + the HTMX exception handler —
# web/uimutate.py owns the JSON-only PostWorkerError handler)
# ---------------------------------------------------------------------------

def post_error_status(msg: str) -> int:
    """The error→status map for every PostWorkerError failure."""
    if "post lock held" in msg:
        return 409
    if msg.startswith(("unknown clip", "unknown post", "unknown job")):
        return 404
    return 422


def enqueue_post(app: FastAPI, clip_id: str, data: dict):
    """ONE (clip, platform) enqueue — the shared rule half (R4): the
    /api/ui JSON mirror calls THIS, never a copy.

    DRY-RUN by default (m10-3). LIVE requires the explicit two-step
    confirmation (the separate `Post LIVE` button submits `live=1`, AND
    the clip id typed into `live_confirm`) — a live request without the
    confirmation fails CLOSED (PostWorkerError → 422, no row): never
    silently downgraded, never live. Raises PostWorkerError on any
    refusal (ineligible, duplicate slot, unknown ids).

    O2 (D-O2-2, 2026-12-12): optional `title`/`description` overrides
    ride the SAME body through the UNCHANGED m10-13 channel
    (`post_worker.enqueue(title=, description=)` → `PostingOverrides`
    precedence). Strip; empty/whitespace-only ⇒ `None` = no override —
    the resolved M4 metadata stands. No new pure surface."""
    cfg = app.state.cfg

    platform = (data.get("platform") or "").strip() or "youtube_shorts"
    if platform not in POST_PLATFORMS:
        raise post_worker.PostWorkerError(
            f"unknown platform '{platform}' — expected one of: "
            + ", ".join(POST_PLATFORMS)
        )
    live = _truthy(data.get("live"))
    if live and (data.get("live_confirm") or "").strip() != clip_id:
        raise post_worker.PostWorkerError(
            "LIVE posting requires the explicit two-step "
            "confirmation: the `Post LIVE` button AND the clip id "
            f"`{clip_id}` typed into the confirmation field (platform "
            f"`{platform}`). The default action is DRY-RUN (m10-3)."
        )

    with ro._conn(app) as conn:
        # Delegate: enqueue (eligibility + identity + payload), then
        # process_due (acquires post.lock NON-BLOCKING; contention
        # → PostWorkerError → 409 with the holder).
        title = (data.get("title") or "").strip() or None
        description = (data.get("description") or "").strip() or None
        record = post_worker.enqueue(
            clip_id, platform, cfg, conn, live=live,
            title=title, description=description,
        )
        post_worker.process_due(cfg, conn, _adapters(cfg), _now_iso())
        return db.get_post_by_id(conn, record.id) or record


def enqueue_all_post(app: FastAPI, clip_id: str, data: dict) -> dict:
    """Bulk "post to all eligible platforms" — the O1 shared rule half
    (D-O1-1…3, 2026-12-12): the `/post-all` JSON mirror calls THIS,
    never a copy.

    DELEGATION-ONLY: every platform enqueues through the UNCHANGED
    `post_worker.enqueue` + `process_due` (the exact `enqueue_post`
    pattern). Whole-call failures propagate for the JSON dispatcher:
    unknown clip (404), ineligible (ONE 422 — eligibility is
    clip-level, checked up front via the pure `is_eligible`, never N
    identical per-platform errors), and a bulk LIVE without the typed
    confirmation (422, fails CLOSED before ANY row is written —
    m10-3/m10-7 untouched).

    UNIQUE guard (D-O1-2): per platform, an existing `published` /
    `dry_run` row is reported `skipped` (never re-posted); any other
    live state is `skipped` naming the remedy; `cancelled` or absent
    enqueues normally. The pre-read shapes the RESPONSE only —
    enforcement stays inside `enqueue` (a lost race is caught and
    reported verbatim as `error`). Returns the response body dict:
    `{live, format_warning, results: [{platform, status, message,
    record}], summary}`.

    O2 (D-O2-2): optional `title`/`description` overrides are parsed
    ONCE and ride every per-platform enqueue through the UNCHANGED
    m10-13 channel (empty/whitespace-only ⇒ `None` = no override)."""
    cfg = app.state.cfg
    live = _truthy(data.get("live"))
    if live and (data.get("live_confirm") or "").strip() != clip_id:
        raise post_worker.PostWorkerError(
            "LIVE posting requires the explicit two-step confirmation: "
            "the bulk `Post LIVE` button AND the clip id "
            f"`{clip_id}` typed into the confirmation field. The "
            "default action is DRY-RUN (m10-3)."
        )

    with ro._conn(app) as conn:
        # Unknown clip ⇒ the SAME 404 the single route raises.
        row = conn.execute(
            "SELECT job_id, plan_json FROM clips WHERE clip_id = ?",
            (clip_id,),
        ).fetchone()
        if row is None:
            raise post_worker.PostWorkerError(
                f"unknown clip '{clip_id}': no row in the clips table"
            )
        job_id_raw = str(row[0])
        plan = ClipPlan.model_validate_json(row[1])
        job = post_worker._job_model(conn, job_id_raw)
        final_path = (
            cfg.resolved_data_dir / "exports" / job_id_raw / clip_id
            / "final.mp4"
        )
        # Eligibility is CLIP-level: one check, one honest failure.
        eligible, reasons = posting.is_eligible(
            plan, job, final_path.is_file(),
            exports_root=cfg.resolved_data_dir,
        )
        if not eligible:
            raise post_worker.PostWorkerError(
                "clip not eligible for posting: " + " | ".join(reasons)
            )

        adapters = _adapters(cfg)
        # O2 (D-O2-2): parsed ONCE — the same overrides apply to every
        # platform enqueued (empty/whitespace-only ⇒ None = no override).
        bulk_title = (data.get("title") or "").strip() or None
        bulk_description = (data.get("description") or "").strip() or None
        results: list[dict] = []
        for platform in POST_PLATFORMS:
            existing = db.get_post(conn, clip_id, platform)
            if existing is not None and existing.state in ("published", "dry_run"):
                results.append({
                    "platform": platform,
                    "status": "skipped",
                    "message": (
                        f"already '{existing.state}' (id {existing.id}) — "
                        "never re-posted; the posts table is the "
                        "authority (m10-5)"
                    ),
                    "record": _post_row(existing),
                })
                continue
            if existing is not None and existing.state != "cancelled":
                results.append({
                    "platform": platform,
                    "status": "skipped",
                    "message": (
                        f"existing post is '{existing.state}' (id "
                        f"{existing.id}) — retry it for failed/blocked, "
                        "or cancel it to free the slot; never "
                        "double-post (m10-5)"
                    ),
                    "record": _post_row(existing),
                })
                continue
            try:
                # Delegate per platform — the UNCHANGED enqueue rules
                # (the O2 overrides ride the same m10-13 channel).
                record = post_worker.enqueue(
                    clip_id, platform, cfg, conn, live=live,
                    title=bulk_title, description=bulk_description,
                )
                try:
                    post_worker.process_due(cfg, conn, adapters, _now_iso())
                except post_worker.PostWorkerError as exc:
                    if "post lock held" in str(exc):
                        # Rows commit per write — an honest deferral,
                        # not a rollback (the next sweep drains it).
                        results.append({
                            "platform": platform,
                            "status": "queued",
                            "message": (
                                "queued; processing deferred — post lock "
                                "held by another worker"
                            ),
                            "record": _post_row(
                                db.get_post_by_id(conn, record.id) or record
                            ),
                        })
                        continue
                    raise
                results.append({
                    "platform": platform,
                    "status": "queued",
                    "message": _outcome_message(
                        db.get_post_by_id(conn, record.id) or record
                    ),
                    "record": _post_row(
                        db.get_post_by_id(conn, record.id) or record
                    ),
                })
            except post_worker.PostWorkerError as exc:
                # A lost race (or a per-platform refusal) — verbatim,
                # never silently double-queued (D-O1-2).
                results.append({
                    "platform": platform,
                    "status": "error",
                    "message": redact(str(exc)),
                    "record": None,
                })

    queued = sum(1 for r in results if r["status"] == "queued")
    skipped = sum(1 for r in results if r["status"] == "skipped")
    errored = sum(1 for r in results if r["status"] == "error")
    parts = [f"{queued} queued"]
    if skipped:
        parts.append(f"{skipped} skipped")
    if errored:
        parts.append(f"{errored} failed")
    return {
        "live": live,
        "format_warning": posting.format_warning(plan.format),
        "results": results,
        "summary": " · ".join(parts),
    }


# ---------------------------------------------------------------------------
# context builders
# ---------------------------------------------------------------------------

def _post_row(record: PostRecord) -> dict:
    """Render-safe row (``last_error`` redacted; no credential surface
    exists on the record itself — m10-10/NN-5)."""
    return {
        "id": record.id,
        "clip_id": record.clip_id,
        "platform": record.platform,
        "state": record.state,
        "dry_run": record.dry_run,
        "attempts": record.attempts,
        "next_attempt_at": record.next_attempt_at,
        "last_error": redact(record.last_error or ""),
        "platform_post_id": record.platform_post_id,
        "published_at": record.published_at,
        "created_at": record.created_at,
    }


def _outcome_message(record: PostRecord) -> str:
    """What the reloaded page will confirm (readable in tests too)."""
    if record.state == "published":
        url = record.platform_post_id or ""
        return (
            f"LIVE published to {record.platform}"
            + (f" → {redact(url)}" if url else "")
        )
    if record.state == "dry_run":
        return (
            "DRY-RUN validated (zero network) — the default mode; LIVE "
            "posting needs the explicit two-step confirmation"
        )
    if record.last_error:
        return f"post left as `{record.state}`: {redact(record.last_error)}"
    return (
        f"post left as `{record.state}` (no attempt yet — daily cap or "
        "not due yet); the outbox shows it at /posts"
    )


def _truthy(value: str | None) -> bool:
    return (value or "").strip().lower() in ("1", "true", "on", "yes")


# T1b: the classic posting routes (`register`) are DELETED — the R4
# /api/ui JSON mirrors in web/uimutate.py are the only posting surface;
# ``enqueue_post`` above is the ONE surviving copy of the rules.
