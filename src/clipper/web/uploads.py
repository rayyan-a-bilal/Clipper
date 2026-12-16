"""S3U — local file upload intake (studio-redesign card, user decision D3).

UI-RETIREMENT T1b (card ui-retirement-2026-12-12): the classic
`POST /jobs/upload` HTMX route is DELETED — the SPA's O0 JSON mirror
`POST /api/ui/jobs/upload` (web/uiintake.py) is the only upload surface
now. What survives: `submit_upload`, the S3U shared half.

The upload lane accepts a multipart video file, validates it against
the config allowlist (`cfg.sources.upload_extensions`) and size cap
(`cfg.sources.upload_max_mb`), spools it under the sources root with a
SERVER-DERIVED filename (downloads-card D1 discipline — the user-supplied
name never touches the filesystem), then ENQUEUES a durable `upload` task
(the Q6 discipline: the request answers instantly, the heavy M1 ingest
runs on the task supervisor and converges with the URL lane at
`sources._ingest_body`). This is a lane file, sibling to web/sources.py.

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
- CSRF: the authsec middleware covers every unsafe method app-wide;
  auth applies identically.
- Failed ingest removes the staged file (queue runner) — never orphans it.
"""

from __future__ import annotations

import uuid
from pathlib import Path

from fastapi import FastAPI

from clipper import sources as source_svc

__all__ = ["submit_upload", "spool_upload"]

#: Spool copy chunk size (1 MiB — boring).
_CHUNK = 1024 * 1024


async def spool_upload(cfg, file, filename) -> Path:
    """SX-1 shared half (D-SX1-8) — validate the name hint + spool the
    body under the sources root with a SERVER-DERIVED name (D1
    discipline). Returns the staged path.

    ONE copy of the upload rules; `submit_upload` (job intake) and the
    sources-vault upload mirror both call THIS — the lanes cannot drift.
    The client Content-Type is IGNORED (untrusted header); the
    allowlist on the extension is the type gate.
    """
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
    return staged


async def submit_upload(app: FastAPI, form) -> str:
    """O0 shared half — validate + spool + enqueue; returns the task id.

    ONE copy of the upload-intake rules; the JSON mirror `POST
    /api/ui/jobs/upload` (web/uiintake.py) calls THIS function — T1b
    deleted the classic `POST /jobs/upload` wrapper. `form` is the
    parsed multipart form.
    """
    cfg = app.state.cfg
    file = form.get("file")
    filename = getattr(file, "filename", None)
    staged = await spool_upload(cfg, file, filename)

    # Same knobs as POST /jobs/new — ONE shared parser
    # (sources.parse_job_knobs), the lanes cannot drift.
    data = {k: v for k, v in form.items() if isinstance(v, str)}
    knobs = source_svc.parse_job_knobs(data)
    return app.state.task_queue.submit(
        "upload",
        {"path": str(staged), **knobs},
        # Display label only — basename + cap (the tray escapes it).
        label=f"upload {Path(filename or '').name[:60]}",
    )
