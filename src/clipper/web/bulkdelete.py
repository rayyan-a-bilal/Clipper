"""SX-4 — premium delete + bulk select (card sources-vault-2026-12-16
§SX-4, D-SX4-3).

The TWO bulk-delete mirrors — ONE body-parse copy each, the SAME
``{"ids": [...]}`` grammar:

    POST /api/ui/jobs/bulk-delete      JSON {"ids": [job_id, …]}
    POST /api/ui/assets/bulk-delete    JSON {"ids": [asset_id, …]}

Validation is EARLY and zero-write (empty / non-list / non-string /
oversized / traversal-shaped → 422 ``{"error": text}``, no task row).
The heavy work runs on the task supervisor (``bulk_delete`` kind →
``clipper.bulkdelete``); the request answers instantly with the O0
grammar ``{"ok": true, "task": <id>, "message": …}``. Per-item failures
are NOT enqueue-time errors — bulk semantics keep them as verbatim
lines on the task row (D-SX4-1).

Source deletion is NOT here — it is the explicit per-source mirror in
``web/vault.py`` (D-SX4-4), and the asset lane refuses ``source:*`` ids
per-item (D-SX1-9 fence: deleting an asset never deletes a source).
"""

from __future__ import annotations

import re
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

__all__ = ["register", "parse_bulk_ids"]

#: id grammar for BOTH targets — job ids and asset ids are identifier
#: shaped (asset ids carry ':' between grammar parts); the hardening
#: middleware's segment gate never sees a ':' (it is inside one segment
#: of /assets/bulk-delete's BODY, never a URL).
_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,119}$")

#: bulk selections are bounded — a 501-id body is a mistake, not a queue.
MAX_IDS = 500


def parse_bulk_ids(data: Any) -> list[str]:
    """The ONE body-parse copy: ``{"ids": [str, …]}`` → deduped
    (first-appearance order). ``ValueError`` carries the verbatim
    human message the mirror answers as 422."""
    if not isinstance(data, dict):
        raise ValueError("expected a JSON body like {\"ids\": [...]}")
    ids = data.get("ids")
    if not isinstance(ids, list) or not ids:
        raise ValueError("nothing selected — send a non-empty list of ids")
    if any(not isinstance(i, str) or not i for i in ids):
        raise ValueError("every id must be a non-empty string")
    if any(not _ID_RE.match(i) for i in ids):
        raise ValueError("an id has an unsupported shape")
    if len(ids) > MAX_IDS:
        raise ValueError(f"at most {MAX_IDS} ids per deletion — split it up")
    return list(dict.fromkeys(ids))


def register(app: FastAPI) -> None:
    """Wire the bulk-delete mirrors (register with the other /api/ui
    lanes in create_app)."""

    async def _submit(request: Request, target: str, noun: str) -> JSONResponse:
        try:
            body = await request.json()
        except Exception:  # junk body reads as "nothing selected"
            body = None
        try:
            ids = parse_bulk_ids(body)
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=422)
        task_id = request.app.state.task_queue.submit(
            "bulk_delete",
            {"target": target, "ids": ids},
            label=f"delete {len(ids)} {noun}",
        )
        return JSONResponse(
            {"ok": True, "task": task_id, "message": "deletion queued"}
        )

    @app.post("/api/ui/jobs/bulk-delete", include_in_schema=False)
    async def bulk_delete_jobs(request: Request):
        return await _submit(request, "projects", "projects")

    @app.post("/api/ui/assets/bulk-delete", include_in_schema=False)
    async def bulk_delete_assets(request: Request):
        return await _submit(request, "assets", "assets")
