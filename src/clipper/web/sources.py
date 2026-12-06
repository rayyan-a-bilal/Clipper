"""M11 — new-job-from-URL lane (docs/spec/m11.md m11-6).

One POST route: `POST /jobs/new` (form: `url`, `client`, `niche`) that
DELEGATES to `clipper.sources.download_and_ingest` — the service owns
the lock, the download, and the M1 ingest; this lane only parses the
form and maps errors. HTMX contract identical to M9g/M10d:

    success      → 200 + `HX-Redirect: /jobs/<id>`
    validation / download / ingest failure → 422 + `HX-Retarget: #flash`
    worker lock held → 409 + `HX-Retarget: #flash` (holder text)

Failure fragments are `<p class="flash-err">…</p>` into the global
`#flash` (base.html) — the page stays, form values preserved.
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

    `SourceValidationError` subclasses `SourceError` (one handler covers
    both); `StageError` is M1's ingest failure (missing audio, probe
    failure) — answered 422 with its concrete text.
    """
    app.add_exception_handler(SourceError, _respond(422))
    app.add_exception_handler(StageError, _respond(422))
    app.add_exception_handler(WorkerError, _respond(409))

    @app.post("/jobs/new", include_in_schema=False)
    async def new_job_from_url(request: Request):
        data = dict(await request.form())
        cfg = app.state.cfg
        job_id = source_svc.download_and_ingest(
            cfg,
            (data.get("url") or "").strip(),
            client=(data.get("client") or "").strip(),
            niche=(data.get("niche") or "").strip(),
        )
        return _redirect(f"/jobs/{job_id}")
