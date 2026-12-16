"""SX-1 — the sources vault web lane (card sources-vault-2026-12-16).

Two intake JSON mirrors that put a file in the VAULT without ever
creating a job (D-SX1-2 — the download→auto-job coupling dies for this
path; SX-2 wires `jobs.source_id` later):

    POST /api/ui/sources/import   JSON {"url": ...}   → source_import task
    POST /api/ui/sources/upload   multipart file      → source_upload task

Contract discipline (D-SX1-8): the upload mirror reuses ONE spool half
(`uploads.spool_upload` — allowlist, size cap, server-derived name) so
the vault lane and the job-intake lane cannot drift. Validation errors
ride the EXISTING app-wide SourceError → 422 `{"error": text}` dispatch
registered by uiintake (this lane registers AFTER it in create_app).
Response shape matches the O0 mirrors: `{"ok": true, "task": <id>,
"message": ...}`.

The heavy work runs on the task supervisor (queue runners
`source_import`/`source_upload` → `clipper.vault`); the request answers
instantly. No new dependencies, no new media surface — thumbnails are
served through the existing `/media/{path}` route (D-SX1-4).
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from clipper import sources as source_svc

from . import uploads as uploads_lane

__all__ = ["register", "submit_source_import", "submit_source_upload"]


def submit_source_import(app: FastAPI, data: dict) -> str:
    """Validate the URL (actionable 422 BEFORE the task row) + enqueue
    a durable `source_import` task. Returns the task id."""
    url = source_svc.validate_source_url(data.get("url"))
    return app.state.task_queue.submit(
        "source_import",
        {"url": url},
        label=f"import {url[:60]}",
    )


async def submit_source_upload(app: FastAPI, form) -> str:
    """Spool via the SHARED half (D-SX1-8) + enqueue a durable
    `source_upload` task. The user filename rides as a DISPLAY-ONLY
    title hint (D-SX1-3) — it never touches the disk name. Returns the
    task id."""
    cfg = app.state.cfg
    file = form.get("file")
    filename = getattr(file, "filename", None)
    staged = await uploads_lane.spool_upload(cfg, file, filename)
    title = Path(filename or staged.name).name[:200]
    return app.state.task_queue.submit(
        "source_upload",
        {"path": str(staged), "title": title},
        label=f"import {title[:60]}",
    )


def register(app: FastAPI) -> None:
    """Wire the two vault intake mirrors (register AFTER uiintake so the
    app-wide SourceError → 422 JSON dispatch is already installed)."""

    @app.post("/api/ui/sources/import", include_in_schema=False)
    async def import_source_from_url(request: Request):
        try:
            body = await request.json()
        except Exception:  # noqa: BLE001 — junk body reads as "no url"
            body = None
        data = body if isinstance(body, dict) else {}
        task_id = submit_source_import(request.app, data)
        return JSONResponse(
            {"ok": True, "task": task_id, "message": "import queued"}
        )

    @app.post("/api/ui/sources/upload", include_in_schema=False)
    async def import_source_from_upload(request: Request):
        form = await request.form()
        task_id = await submit_source_upload(request.app, form)
        return JSONResponse(
            {"ok": True, "task": task_id, "message": "import queued"}
        )
