"""O0 (opus-intake card, docs/spec/cards/opus-intake-2026-12-12.md) —
intake JSON mirrors for the React SPA.

The O1 unified landing must never call the classic HTMX intake POSTs
(ui-retirement card gaps G1/G2, moved here by the 2026-12-12 amendment):
this lane adds

    POST /api/ui/jobs/new       JSON twin of POST /jobs/new
    POST /api/ui/jobs/upload    multipart twin of POST /jobs/upload

Contract discipline: BOTH routes call the SHARED halves in the lane
files (``sources.submit_url_job`` / ``uploads.submit_upload``) — one copy
of every rule (validation, allowlist, size cap, knob parsing,
server-derived spool names, durable task enqueue). UI-retirement T1b
deleted the classic POST wrappers, so these mirrors are the ONLY intake
surface; the response shape is ``{"ok": true, "task": <id>, "message",
"redirect"}`` on success; ``{"error": text}`` at 422 (SourceError /
StageError — dispatched below).

The SourceError/StageError dispatcher is JSON-ONLY since T1b — the
classic flash-fragment branch died with the classic routes (the SPA is
the only client).

CPU-only, no new dependencies; auth/CSRF inherited (authsec covers every
unsafe method app-wide; AuthMiddleware gates /api/*).
"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from clipper.adapters.download import SourceError
from clipper.stages import StageError

from . import sources as sourcesweb
from . import uploads as uploads_lane

__all__ = ["register"]


def _register_error_dispatch(app: FastAPI) -> None:
    """JSON-ONLY (T1b): SourceError/StageError answer ``{"error": text}``
    at 422 under ANY path — the classic fragment branch is gone.
    """

    def _handler(request: Request, exc: Exception):
        return JSONResponse({"error": str(exc)}, status_code=422)

    for exc_type in (SourceError, StageError):
        app.add_exception_handler(exc_type, _handler)


def _ok(task_id: str, message: str) -> JSONResponse:
    return JSONResponse(
        {"ok": True, "task": task_id, "message": message, "redirect": "/"}
    )


def register(app: FastAPI) -> None:
    """Wire the two intake JSON mirrors (T1b: the ONLY intake surface —
    the classic POST wrappers died)."""
    _register_error_dispatch(app)

    @app.post("/api/ui/jobs/new", include_in_schema=False)
    async def new_job_from_url_json(request: Request):
        try:
            body = await request.json()
        except Exception:  # noqa: BLE001 — junk body reads as "no url"
            body = None
        data = body if isinstance(body, dict) else {}
        task_id = sourcesweb.submit_url_job(request.app, data)
        return _ok(task_id, "download queued")

    @app.post("/api/ui/jobs/upload", include_in_schema=False)
    async def new_job_from_upload_json(request: Request):
        form = await request.form()
        task_id = await uploads_lane.submit_upload(request.app, form)
        return _ok(task_id, "upload queued")
