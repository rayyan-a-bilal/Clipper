"""SX-1/SX-2 — the sources vault web lane (card sources-vault-2026-12-16).

Intake JSON mirrors that put a file in the VAULT (SX-1: no job created,
D-SX1-2) and the SX-2 project-start mirror that turns a vault source
into a project through the EXISTING ingest copy:

    POST /api/ui/sources/import          JSON {"url": ...}  → source_import task
    POST /api/ui/sources/upload          multipart file     → source_upload task
    POST /api/ui/sources/{id}/job        JSON knobs         → source_job task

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
from clipper import vault as vault_lane

from . import uploads as uploads_lane

__all__ = [
    "register",
    "submit_source_import",
    "submit_source_upload",
    "start_source_project",
]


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


def start_source_project(app: FastAPI, source_id: str, data: dict) -> dict:
    """SX-2 (D-SX2-3) — the project-start mirror's service half.

    Order of honesty: unknown source → 404 (JSONResponse); gone file →
    typed `SourceValidationError` (the app-wide dispatch answers 422 —
    the mirror never enqueues a doomed task); queued duplicate → 200
    carrying the EXISTING task id (D-SX2-4: one submit = one task =
    one `run_ingest`). Knobs come from the ONE `parse_job_knobs` copy.
    """
    from clipper.db import get_source

    knobs = source_svc.parse_job_knobs(data)
    db = app.state.db
    conn = db.get_connection()
    try:
        row = get_source(conn, source_id)
    finally:
        conn.close()
    if row is None:
        return JSONResponse(
            {"error": f"unknown source {source_id!r} — import it first"},
            status_code=404,
        )
    if not Path(row["path"]).is_file():
        raise source_svc.SourceValidationError(
            f"source file is gone: {row['path']}"
        )
    existing = db.queued_task_by_payload("source_job", "source_id", source_id)
    if existing is not None:
        return JSONResponse(
            {
                "ok": True,
                "task": existing["id"],
                "message": "project start already queued for this source",
            }
        )
    title = (row["title"] or "").strip()
    task_id = app.state.task_queue.submit(
        "source_job",
        {"source_id": source_id, **knobs},
        label=f"project from {title[:60]}" if title else "project from source",
    )
    return JSONResponse(
        {"ok": True, "task": task_id, "message": "project start queued"}
    )


def register(app: FastAPI) -> None:
    """Wire the vault intake mirrors (register AFTER uiintake so the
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

    @app.post("/api/ui/sources/{source_id}/job", include_in_schema=False)
    async def start_project_from_source(request: Request, source_id: str):
        try:
            body = await request.json()
        except Exception:  # noqa: BLE001 — empty body = honest defaults
            body = None
        data = body if isinstance(body, dict) else {}
        return start_source_project(request.app, source_id, data)

    @app.post("/api/ui/sources/{source_id}/delete", include_in_schema=False)
    def delete_source_mirror(request: Request, source_id: str):
        """SX-4 (D-SX4-4) — the explicit per-source delete: the ONE
        guard copy answers 404 unknown / 409 referenced (verbatim);
        otherwise the synchronous light service removes file +
        thumbnail + row (no task — row and small-file ops, D-SX4-3).
        """
        cfg = request.app.state.cfg
        refusal = vault_lane.source_delete_refusal(cfg, source_id)
        if refusal is not None:
            return JSONResponse(
                {"error": refusal[1]}, status_code=refusal[0]
            )
        vault_lane.delete_source(cfg, source_id)
        return JSONResponse(
            {"ok": True, "message": "source deleted (file removed)"}
        )
