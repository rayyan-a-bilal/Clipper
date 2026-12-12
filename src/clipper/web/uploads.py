"""S3U — local file upload intake (studio-redesign card, user decision D3).

`POST /jobs/upload` accepts a multipart video file, validates it against
the config allowlist (`cfg.sources.upload_extensions`) and size cap
(`cfg.sources.upload_max_mb`), spools it under the sources root with a
SERVER-DERIVED filename (downloads-card D1 discipline — the user-supplied
name never touches the filesystem), then ENQUEUES a durable `upload` task
(the Q6 discipline: the request answers instantly, the heavy M1 ingest
runs on the task supervisor and converges with the URL lane at
`sources._ingest_body`). The routes.py GETs stay frozen — this is a new
lane file, sibling to web/sources.py.

Security review (recorded 2026-12-11, card §Lane S3U item 5):
- NO exec, no shell — the file is data, never run.
- No path traversal possible: the stored name is `upload_<uuid4>.<ext>`
  where ext is lowercased and allowlist-checked; nothing user-supplied is
  interpolated into a path.
- Size cap enforced DURING the spool copy (chunked) — an oversized upload
  is refused 422 and the partial file is removed (Starlette has already
  spooled the body to a temp file by then; bounded by the OS temp dir on
  this trusted single-operator dashboard — noted, not defended further).
- Extension allowlist is the type gate; the client Content-Type is IGNORED
  (untrusted header). A mislabeled file simply fails the ingest probe as a
  failed task row — honest, visible in the Activity tray.
- CSRF: the authsec middleware covers every unsafe method app-wide
  (same as POST /jobs/new); auth applies identically.
- Failed ingest removes the staged file (queue runner) — never orphans it.

HTMX contract identical to web/sources.py:
    success           → 200 + `HX-Redirect: /`
    validation error  → 422 + `HX-Retarget: #flash`
"""

from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse

from clipper import sources as source_svc
from clipper.adapters.download import SourceError
from clipper.stages import StageError
from clipper.worker import WorkerError

__all__ = ["register"]

#: Spool copy chunk size (1 MiB — boring).
_CHUNK = 1024 * 1024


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


def register(app: FastAPI) -> None:
    """Wire the S3U upload POST route (all GET routes stay frozen)."""
    app.add_exception_handler(SourceError, _respond(422))
    app.add_exception_handler(StageError, _respond(422))
    app.add_exception_handler(WorkerError, _respond(409))

    @app.post("/jobs/upload", include_in_schema=False)
    async def new_job_from_upload(request: Request):
        cfg = request.app.state.cfg
        form = await request.form()
        file = form.get("file")
        filename = getattr(file, "filename", None)
        # Validate the HINT before touching disk — actionable 422 first.
        ext = source_svc.validate_upload_name(
            filename, allowed=cfg.sources.upload_extensions
        )

        dest = source_svc.sources_dir(cfg)
        dest.mkdir(parents=True, exist_ok=True)
        # Server-derived name ONLY (D1 discipline).
        staged = dest / f"upload_{uuid.uuid4().hex}.{ext}"
        limit = int(cfg.sources.upload_max_mb) * _CHUNK
        total = 0
        try:
            with open(staged, "wb") as out:
                while True:
                    chunk = await file.read(_CHUNK)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > limit:
                        raise source_svc.SourceValidationError(
                            f"file is larger than the {cfg.sources.upload_max_mb} MB "
                            "upload cap — trim it, or raise sources.upload_max_mb "
                            "in config.yaml"
                        )
                    out.write(chunk)
        except BaseException:
            staged.unlink(missing_ok=True)
            raise
        if total == 0:
            staged.unlink(missing_ok=True)
            raise source_svc.SourceValidationError(
                "uploaded file is empty — choose a real video file"
            )

        # Same knobs as POST /jobs/new (defaults = pre-existing behaviour).
        data = {k: v for k, v in form.items() if isinstance(v, str)}
        mode = (data.get("mode") or "smart").strip()
        if mode not in ("smart", "quick"):
            mode = "smart"
        captions = (data.get("captions") or "yes").strip() != "no"
        fmt = (data.get("format") or "tiktok").strip()
        if fmt not in ("tiktok", "landscape", "square"):
            fmt = "tiktok"
        app.state.task_queue.submit(
            "upload",
            {
                "path": str(staged),
                "client": (data.get("client") or "").strip(),
                "niche": (data.get("niche") or "").strip(),
                "mode": mode,
                "captions": captions,
                "format": fmt,
            },
            # Display label only — basename + cap (the tray escapes it).
            label=f"upload {Path(filename or '').name[:60]}",
        )
        return HTMLResponse("ok", status_code=200, headers={"HX-Redirect": "/"})
