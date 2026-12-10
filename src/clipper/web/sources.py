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

__all__ = ["register"]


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


def register(app: FastAPI) -> None:
    """Wire the M11 new-job POST route (M9f GET routes stay intact).

    Q6: the route VALIDATES + ENQUEUES only — the download itself runs on
    the task-queue supervisor thread (the M11 service is unchanged; the
    runners in web/queue.py call it verbatim).
    """
    app.add_exception_handler(SourceError, _respond(422))
    app.add_exception_handler(StageError, _respond(422))
    app.add_exception_handler(WorkerError, _respond(409))

    @app.post("/jobs/new", include_in_schema=False)
    async def new_job_from_url(request: Request):
        data = dict(await request.form())
        # Validate BEFORE enqueueing — a bad URL is answered 422 with the
        # form preserved, never as a failed task minutes later.
        url = source_svc.validate_source_url(data.get("url"))
        # Q3 (quickclip card): mode radio + caption toggle. Defaults are
        # the pre-Q3 behaviour (smart + captions on) so old forms/clients
        # keep working unchanged.
        mode = (data.get("mode") or "smart").strip()
        if mode not in ("smart", "quick"):
            mode = "smart"
        captions = (data.get("captions") or "yes").strip() != "no"
        # Q4 (quickclip card): output-format preset. Default tiktok so
        # old forms/clients keep the pre-Q4 behaviour.
        fmt = (data.get("format") or "tiktok").strip()
        if fmt not in ("tiktok", "landscape", "square"):
            fmt = "tiktok"
        app.state.task_queue.submit(
            "download",
            {
                "url": url,
                "client": (data.get("client") or "").strip(),
                "niche": (data.get("niche") or "").strip(),
                "mode": mode,
                "captions": captions,
                "format": fmt,
            },
            label=f"download {url[:60]}",
        )
        # 2026-12-10 bugfix: jobs list is "/" — "/jobs" 404s.
        return _redirect("/")
