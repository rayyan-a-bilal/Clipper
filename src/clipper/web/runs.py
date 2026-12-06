"""M12 — dashboard run lane (docs/spec/m12.md m12-4…m12-6).

Two POST routes that ENQUEUE the pipeline run on the app's `RunQueue`
(`app.state.run_queue`, created by `create_app`; the run itself executes
off-thread via `worker.run_job` — see `clipper.runsvc`):

    POST /jobs/{job_id}/run     → enqueue(retry=False)
    POST /jobs/{job_id}/rerun   → enqueue(retry=True)  (CLI --retry semantics)

HTMX contract = M9g: accepted → **200 + `HX-Redirect: /jobs/{job_id}`**
(the job page then shows `running` and auto-refreshes); unknown job →
**404** + redacted `HX-Retarget: #flash`; while a run is in flight or
pending → **409** + flash (one job at a time).
"""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse

from clipper import runsvc
from clipper.db import Database, get_job

__all__ = ["register"]


def _flash(message: str, status: int) -> HTMLResponse:
    text = message.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return HTMLResponse(
        f"<p class=\"flash-err\">{text}</p>",
        status_code=status,
        headers={"HX-Retarget": "#flash"},
    )


def _redirect(job_id: str) -> HTMLResponse:
    return HTMLResponse(
        "ok", status_code=200, headers={"HX-Redirect": f"/jobs/{job_id}"}
    )


def _safe_id(job_id: str) -> str:
    """Reject path-odd ids before they reach error messages."""
    clean = "".join(c for c in job_id if c.isalnum() or c in "-_:.")
    if not clean or clean != job_id or len(job_id) > 128:
        raise runsvc.RunUnknownJob("unknown job")
    return clean


def register(app: FastAPI) -> None:
    @app.post("/jobs/{job_id}/run", include_in_schema=False)
    async def run_job(job_id: str, request: Request):
        return await _enqueue(request, job_id, retry=False)

    @app.post("/jobs/{job_id}/rerun", include_in_schema=False)
    async def rerun_job(job_id: str, request: Request):
        return await _enqueue(request, job_id, retry=True)

    app.add_exception_handler(runsvc.RunUnknownJob, _unknown)
    app.add_exception_handler(runsvc.RunBusy, _busy)


async def _enqueue(request: Request, job_id: str, retry: bool) -> HTMLResponse:
    cfg = request.app.state.cfg
    clean = _safe_id(job_id)
    # unknown job → 404 BEFORE the queue (m12-4; also keeps the service's
    # guard honest — belt and braces, same typed error).
    conn = Database(cfg).get_connection()
    try:
        if get_job(conn, clean) is None:
            raise runsvc.RunUnknownJob(f"unknown job {clean!r}")
    finally:
        conn.close()
    request.app.state.run_queue.enqueue(clean, retry=retry)
    return _redirect(clean)


async def _unknown(request: Request, exc: runsvc.RunUnknownJob) -> HTMLResponse:
    return _flash(str(exc), 404)


async def _busy(request: Request, exc: runsvc.RunBusy) -> HTMLResponse:
    return _flash(str(exc), 409)
