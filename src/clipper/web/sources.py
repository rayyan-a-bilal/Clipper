"""M11 URL-intake shared half (web lane file; docs/spec/m11.md m11-6 + Q6).

UI-RETIREMENT T1b (card ui-retirement-2026-12-12): the classic
``POST /jobs/new`` HTMX route is DELETED — the SPA's O0 JSON mirror
``POST /api/ui/jobs/new`` (web/uiintake.py) is the only intake-by-URL
surface now. What survives: ``submit_url_job`` — the O0 shared half (ONE
copy of the URL-intake rules), consumed by the JSON mirror.

HISTORY — Q6 (docs/spec/cards/quickclip-2026-12-09.md): the intake never
runs the minutes-long download inside the request. The URL is validated
HERE (raises SourceError on empty/bad — the old 422 contract, now mapped
to JSON by uimutate's dispatcher), then a `download` task is enqueued
into the durable `tasks` table; the Activity tray shows the task, and the
new job appears in the list the moment the download lands.

`SourceValidationError` subclasses `SourceError` (one handler covers
both); a FAILED download surfaces as a failed task row in the tray, not
a request error.
"""

from __future__ import annotations

from fastapi import FastAPI

from clipper import sources as source_svc

__all__ = ["submit_url_job"]


def submit_url_job(app: FastAPI, data: dict) -> str:
    """O0 shared half — validate + parse knobs + enqueue; returns the task id.

    ONE copy of the URL-intake rules; the JSON mirror `POST
    /api/ui/jobs/new` (web/uiintake.py) calls THIS function (T1b: the
    classic `POST /jobs/new` wrapper is gone).
    """
    # Validate BEFORE enqueueing — a bad URL is answered as an error,
    # never as a failed task minutes later.
    url = source_svc.validate_source_url(data.get("url"))
    # Q3/Q4 knobs (mode/captions/format) — ONE shared parser with the
    # S3U upload lane (sources.parse_job_knobs), the lanes cannot drift.
    knobs = source_svc.parse_job_knobs(data)
    return app.state.task_queue.submit(
        "download",
        {"url": url, **knobs},
        label=f"download {url[:60]}",
    )
