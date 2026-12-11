"""M10d — dashboard POSTING surface (docs/spec/m10.md m10-2/m10-3/m10-4/
m10-6 + the M10d card).

Read surface (GET, like M9f):
- ``GET /posts`` — the OUTBOX: every ``posts`` row with state, platform,
  attempts, ``next_attempt_at``, ``last_error`` (redacted), and a
  DRY-RUN / LIVE mode badge (m10-3: dry-run must be visibly distinct).
- ``GET /clips/{clip_id}/posting`` — eligibility (concrete reasons,
  pure ``posting.is_eligible`` — the same rule half ``enqueue`` uses),
  the clip's existing post row(s), and the payload PREVIEW
  (title/description/hashtags/privacy/media — the payload ONLY; no
  credential surface exists in v1, m10-10/NN-5).

Mutation surface (HTMX POST, like M9g — every state change DELEGATES to
``clipper.post_worker``; the routes add form parsing + error→HTTP only):
- ``POST /clips/{clip_id}/post`` — ``enqueue`` (DRY-RUN by default;
  LIVE requires the explicit two-step confirmation — the separate
  ``Post LIVE`` button AND the clip id typed into the confirmation
  field) and then ``process_due`` attempts it right away under
  ``data/run/post.lock``.
- ``POST /posts/{post_id}/retry`` — ``retry_post`` (explicit re-attempt,
  m10-5) + ``process_due``.
- ``POST /posts/{post_id}/cancel`` — ``cancel_post`` (terminal; a human
  re-enqueues to post again).

Error → HTTP (the M9g convention, same shape as ``mutations.py``):
- success            → **200** + ``HX-Redirect: <page>`` (full reload;
                       the single source of truth is the DB/records);
- failure            → **4xx** + ``HX-Retarget: #flash`` fragment:
  * ``post lock held`` (``PostWorkerError``) → **409**, holder info
    (pid) in the body — never a hang (the lock is NON-BLOCKING);
  * unknown clip/post/job          → **404**;
  * ineligible clip / duplicate slot / live without confirmation /
    invalid platform / illegal retry-canc → **422**, concrete text;
- unexpected         → **500** (Starlette default).

Credentials: NEVER rendered anywhere. ``last_error`` values are passed
through ``redact()`` before any template/fragment sees them — the M10b
adapters already redact their own errors, but rows written by other
paths (CLI, manual DB) get a second deterministic pass here.

Platform adapters are built LAZILY per request through the
``get_post_adapter`` factory (the llm/media/M10c monkeypatch pattern —
tests inject fakes; dry-run issues zero network calls inside).
"""

from __future__ import annotations

import fcntl
import re
from datetime import UTC, datetime
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse

from clipper import db, post_worker, posting
from clipper.adapters.credentials import REDACTED
from clipper.adapters.post import get_post_adapter
from clipper.models import ClipPlan, PostRecord

from . import routes as ro

__all__ = ["POST_PLATFORMS", "register", "redact"]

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
# M9g response conventions (same fragments as mutations.py)
# ---------------------------------------------------------------------------

def _err(message: str, status: int) -> HTMLResponse:
    """The failure fragment (M9g-J2: HX-Retarget #flash — the page stays)."""
    text = message.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return HTMLResponse(
        f"<p class=\"flash-err\">{text}</p>",
        status_code=status,
        headers={"HX-Retarget": "#flash"},
    )


def _redirect(path: str, message: str = "ok") -> HTMLResponse:
    """Success (M9g-J2): HTMX full-reloads `path` — state is read fresh
    from the DB outbox by the reloaded page."""
    return HTMLResponse(message, status_code=200, headers={"HX-Redirect": path})


def post_error_status(msg: str) -> int:
    """The error→status map for every PostWorkerError failure (shared by
    the HTML handler below and the R4 /api/ui JSON mirror)."""
    if "post lock held" in msg:
        return 409
    if msg.startswith(("unknown clip", "unknown post", "unknown job")):
        return 404
    return 422


def _post_worker_error(request: Request, exc: post_worker.PostWorkerError):
    """Error → HTTP map for every post_worker failure (concrete text in).

    - lock contention → 409 with the holder (never a hang);
    - unknown clip/post/job → 404;
    - everything else (ineligible, duplicate slot, live without
      confirmation, invalid platform, illegal retry/cancel) → 422."""
    msg = redact(str(exc))
    return _err(msg, post_error_status(msg))


def enqueue_post(app: FastAPI, clip_id: str, data: dict):
    """ONE (clip, platform) enqueue — the shared rule half (R4): the Jinja
    route and the /api/ui JSON mirror call THIS, never a copy.

    DRY-RUN by default (m10-3). LIVE requires the explicit two-step
    confirmation (the separate `Post LIVE` button submits `live=1`, AND
    the clip id typed into `live_confirm`) — a live request without the
    confirmation fails CLOSED (PostWorkerError → 422, no row): never
    silently downgraded, never live. Raises PostWorkerError on any
    refusal (ineligible, duplicate slot, unknown ids)."""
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
        record = post_worker.enqueue(clip_id, platform, cfg, conn, live=live)
        post_worker.process_due(cfg, conn, _adapters(cfg), _now_iso())
        return db.get_post_by_id(conn, record.id) or record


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


# ---------------------------------------------------------------------------
# routes
# ---------------------------------------------------------------------------

def register(app: FastAPI) -> None:
    """Wire the M10d posting routes (M9f GET routes untouched)."""
    app.add_exception_handler(post_worker.PostWorkerError, _post_worker_error)

    # --------------------------------------------------------------- outbox
    @app.get("/posts", response_class=HTMLResponse, include_in_schema=False)
    def posts_page(request: Request):
        """The outbox table (M10d card): state, platform, attempts,
        next_attempt_at, last_error (redacted), dry-run badge."""
        with ro._conn(app) as conn:
            records = db.list_posts(conn)
        context = {
            "records": [_post_row(r) for r in records],
            "states": list(POST_STATES),
            "redacted_marker": REDACTED,
            "postlocks": post_lock_state(app.state.cfg),
        }
        return app.state.templates.TemplateResponse(
            request=request, name="posts.html", context=context
        )

    # -------------------------------------------------------- clip posting
    @app.get(
        "/clips/{clip_id}/posting",
        response_class=HTMLResponse,
        include_in_schema=False,
    )
    def clip_posting(request: Request, clip_id: str):
        """Eligibility reasons (concrete), the existing post row(s),
        and the payload preview (payload only — no credentials)."""
        cfg = app.state.cfg
        with ro._conn(app) as conn:
            row = conn.execute(
                "SELECT job_id, plan_json FROM clips WHERE clip_id = ?",
                (clip_id,),
            ).fetchone()
            if row is None:
                raise HTTPException(
                    status_code=404,
                    detail=f"unknown clip '{clip_id}': no row in the "
                    "clips table",
                )
            job_id_raw = str(row[0])
            try:
                plan = ClipPlan.model_validate_json(row[1])
            except Exception as exc:
                raise HTTPException(
                    status_code=500,
                    detail=f"invalid clip row for '{clip_id}': {exc}",
                ) from exc
            # Same rule half as enqueue (single source of truth in the
            # service — missing job row → PostWorkerError → 404 handler).
            job = post_worker._job_model(conn, job_id_raw)
            # m10-1 media check — the SAME expression post_worker.enqueue
            # uses (the export final is the only media source).
            final_path = (
                cfg.resolved_data_dir / "exports" / job_id_raw / clip_id
                / "final.mp4"
            )
            eligible, reasons = posting.is_eligible(
                plan, job, final_path.is_file(),
                exports_root=cfg.resolved_data_dir,
            )
            records = db.list_posts(conn, clip_id=clip_id)
        payload = posting.build_payload(
            plan, "youtube_shorts", None, None,
            exports_root=cfg.resolved_data_dir,
        )
        context = {
            "clip_id": clip_id,
            "job_id": job_id_raw,
            "plan": plan,
            "job_state": job.state,
            "eligible": eligible,
            "reasons": reasons,
            "posts": [_post_row(r) for r in records],
            # Payload preview (m10-1: the export's metadata IS the
            # posting metadata; `privacy` hard-defaults "private").
            "payload": payload,
            "payload_media_path": final_path,
            "platforms": POST_PLATFORMS,
            "unimplemented_now": UNIMPLEMENTED_NOW,
            "redacted_marker": REDACTED,
            "postlocks": post_lock_state(app.state.cfg),
        }
        return app.state.templates.TemplateResponse(
            request=request, name="clip_posting.html", context=context
        )

    # ------------------------------------------------------------ mutations
    @app.post("/clips/{clip_id}/post", include_in_schema=False)
    async def post_clip(request: Request, clip_id: str):
        data = dict(await request.form())
        fresh = enqueue_post(app, clip_id, data)
        return _redirect("/posts", _outcome_message(fresh))

    @app.post("/posts/{post_id}/retry", include_in_schema=False)
    async def post_retry(request: Request, post_id: str):
        """Explicit retry (m10-5: the ONLY retry surface) + immediate
        re-attempt under post.lock. `published` is refused by the
        service (never re-posted)."""
        cfg = app.state.cfg
        with ro._conn(app) as conn:
            record = post_worker.retry_post(conn, post_id)
            post_worker.process_due(cfg, conn, _adapters(cfg), _now_iso())
            fresh = db.get_post_by_id(conn, record.id) or record
        return _redirect("/posts", _outcome_message(fresh))

    @app.post("/posts/{post_id}/cancel", include_in_schema=False)
    async def post_cancel(request: Request, post_id: str):
        """Cancel a not-yet-published post (terminal). A published post
        is refused by the service (m10-5)."""
        with ro._conn(app) as conn:
            post_worker.cancel_post(conn, post_id)
        return _redirect(
            "/posts", "cancelled (terminal — re-enqueue to post again)"
        )
