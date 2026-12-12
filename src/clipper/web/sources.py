"""M11 — new-job-from-URL lane (docs/spec/m11.md m11-6) + Q6 rewire.

Q6 (docs/spec/cards/quickclip-2026-12-09.md): `POST /jobs/new` NO LONGER
runs the minutes-long download inside the request. The URL is validated
HERE (422 on empty/bad — the old contract, unchanged), then a `download`
task is enqueued into the durable `tasks` table and the browser is
redirected to `/jobs`; the Activity tray shows the task, and the new job
appears in the list the moment the download lands. The old shape blocked
the event loop for the whole download and 409'd whenever worker.lock was
held — queued tasks now WAIT for the lock inside the task.

`SourceValidationError` subclasses `SourceError` (one handler covers
both); the service-level `StageError`/`WorkerError` handlers stay for any
route that still calls those services inline — a FAILED download now
surfaces as a failed task row in the tray, not a request error.

HTMX contract identical to M9g/M10d:
    success           → 200 + `HX-Redirect: /jobs`
    validation error  → 422 + `HX-Retarget: #flash` (form values kept)
"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse

from clipper import sources as source_svc
from clipper.adapters.download import SourceError
from clipper.stages import StageError
from clipper.worker import WorkerError

__all__ = ["register", "submit_url_job"]


def _err(message: str, status: int) -> HTMLResponse:
    text = message.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return HTMLResponse(
        f"<p class=\"flash-err\">{text}</p>",
        status_code=status,
        headers={"HX-Retarget": "#flash"},
    )


def _respond(status: int):
    def _handler(request: Request, exc: Exception):
        return _err(str(exc), status)

    return _handler


def _redirect(path: str) -> HTMLResponse:
    return HTMLResponse("ok", status_code=200, headers={"HX-Redirect": path})


def submit_url_job(app: FastAPI, data: dict) -> str:
    """O0 shared half — validate + parse knobs + enqueue; returns the task id.

    ONE copy of the URL-intake rules: the classic `POST /jobs/new` route and
    the JSON mirror `POST /api/ui/jobs/new` (web/uiintake.py) both call THIS
    function, so the two surfaces cannot drift (opus-intake card §O0).
    """
    # Validate BEFORE enqueueing — a bad URL is answered 422, never as a
    # failed task minutes later.
    url = source_svc.validate_source_url(data.get("url"))
    # Q3/Q4 knobs (mode/captions/format) — ONE shared parser with the
    # S3U upload lane (sources.parse_job_knobs), the lanes cannot drift.
    knobs = source_svc.parse_job_knobs(data)
    return app.state.task_queue.submit(
        "download",
        {"url": url, **knobs},
        label=f"download {url[:60]}",
    )


def register(app: FastAPI) -> None:
    """Wire the M11 new-job POST route (M9f GET routes stay intact).

    Q6: the route VALIDATES + ENQUEUES only — the download itself runs on
    the task-queue supervisor thread (the M11 service is unchanged; the
    runners in web/queue.py call it verbatim). O0: the body is the shared
    `submit_url_job` half (web/uiintake.py mirrors it as JSON).
    """
    app.add_exception_handler(SourceError, _respond(422))
    app.add_exception_handler(StageError, _respond(422))
    app.add_exception_handler(WorkerError, _respond(409))

    @app.post("/jobs/new", include_in_schema=False)
    async def new_job_from_url(request: Request):
        data = dict(await request.form())
        submit_url_job(app, data)
        # 2026-12-10 bugfix: jobs list is "/" — "/jobs" 404s.
        return _redirect("/")
