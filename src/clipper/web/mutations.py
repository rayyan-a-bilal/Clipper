"""M9g — dashboard mutation routes (docs/spec/m9.md M9g, M9g-J2).

Every route here is an HTMX **POST** that DELEGATES to the existing
services (M9d `clipper.qc_actions`, M9g `clipper.qc_edits`, M9e
`clipper.rerender`) — none of them re-implements service logic.  The
routes add exactly three things:

- form parsing (empty value = `None` = "reset to inherit / inherit"),
- the error → HTTP mapping (M9g-J2):
    `WorkerError` (lock held)            → **409**, holder text verbatim;
    `QCEditsNotFound` / unknown clip     → **404**;
    `QCEditsConflict` (no undo slot)     → **409**;
    `QCEditsError` / validation / M9d    → **422** (concrete text — trim
                                              errors surface VERBATIM,
                                              no silent clamping);
    unexpected                           → **500** (Starlette default);
- the HTMX response convention (M9g-J2): success → 200 +
  `HX-Redirect: <page>` (full reload — the single source of freshness is
  the DB/artifacts); failure → 4xx fragment + `HX-Retarget: #flash` so
  the page stays and the error is visible.

The M9f GET routes are untouched (they stay GET-only) — the read-only
`clipper web` surface gains these POST endpoints on top.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse
from pydantic import ValidationError
from starlette.responses import FileResponse

from clipper import qc_actions, qc_edits, rerender
from clipper.models import CaptionOverrides, ClipPlan, LayoutOverrides
from clipper.worker import WorkerError

from . import queue as queue_lane
from . import routes as ro

__all__ = ["register"]

# Caption knobs by parse kind (m9-1 field set — mirrors CaptionOverrides).
_CAPTION_INT = (
    "size",
    "margin_v",
    "margin_l",
    "margin_r",
    "safe_top",
    "safe_right",
    "max_words",
    "max_line_chars",
    "max_lines",
    "outline",
    "shadow",
)
_CAPTION_BOOL = ("enabled", "hook_enabled", "bold", "karaoke")
_CAPTION_CHOICE = (
    ("burn_in", ("full", "captions_only", "none")),
    ("safe_zone_platform", ("tiktok", "shorts", "reels", "none")),
)
_CAPTION_TEXT = ("primary", "highlight", "font")


def _err(message: str, status: int) -> HTMLResponse:
    """The failure fragment (M9g-J2: HX-Retarget #flash — the page stays)."""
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


def _qc_actions_handler(request: Request, exc: qc_actions.QCActionsError):
    text = str(exc)
    # M9g-J2: unknown job/clip/candidate → 404; validation → 422.
    status = 404 if text.startswith("unknown") else 422
    return _err(text, status)


def _redirect(path: str, message: str = "ok") -> HTMLResponse:
    """Success (M9g-J2): HTMX full-reloads `path` — state is read fresh
    from the DB/artifacts by the reloaded page."""
    return HTMLResponse(message, status_code=200, headers={"HX-Redirect": path})


def _bool(data: dict, key: str) -> bool | None:
    value = (data.get(key) or "").strip()
    if value == "":
        return None
    if value in ("true", "on", "1", "yes"):
        return True
    if value in ("false", "off", "0", "no"):
        return False
    raise qc_edits.QCEditsError(f"{key} must be true/false (got {value!r})")


def _int(data: dict, key: str) -> int | None:
    value = (data.get(key) or "").strip()
    if value == "":
        return None
    try:
        return int(value)
    except ValueError as exc:
        raise qc_edits.QCEditsError(
            f"{key} must be an integer (got {value!r})"
        ) from exc


def _float(data: dict, key: str) -> float | None:
    value = (data.get(key) or "").strip()
    if value == "":
        return None
    try:
        return float(value)
    except ValueError as exc:
        raise qc_edits.QCEditsError(f"{key} must be a number (got {value!r})") from exc


def _choice(data: dict, key: str, allowed: tuple[str, ...]) -> str | None:
    value = (data.get(key) or "").strip()
    if value == "":
        return None
    if value not in allowed:
        raise qc_edits.QCEditsError(
            f"{key} must be one of {list(allowed)} (got {value!r})"
        )
    return value


def _caption_from_data(data: dict) -> CaptionOverrides:
    """All 20 caption knobs from the form (empty = `None` = inherit).

    Bounds/Literal/colour validation is the `CaptionOverrides` model's job
    (M9a) — a `ValidationError` becomes a concrete 422 in the handler."""
    fields: dict = {}
    for key in _CAPTION_INT:
        fields[key] = _int(data, key)
    for key in _CAPTION_BOOL:
        fields[key] = _bool(data, key)
    for key, allowed in _CAPTION_CHOICE:
        fields[key] = _choice(data, key, allowed)
    for key in _CAPTION_TEXT:
        fields[key] = (data.get(key) or "").strip() or None
    try:
        return CaptionOverrides(**fields)
    except ValidationError as exc:
        lines = "; ".join(
            f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()
        )
        raise qc_edits.QCEditsError(f"caption knob rejected — {lines}") from exc


def _layout_from_data(data: dict) -> LayoutOverrides:
    fields = {
        "score_threshold": _float(data, "score_threshold"),
        "face_follow_enabled": _bool(data, "face_follow_enabled"),
        "follow_persistence_min": _float(data, "follow_persistence_min"),
    }
    try:
        return LayoutOverrides(**fields)
    except ValidationError as exc:
        lines = "; ".join(
            f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()
        )
        raise qc_edits.QCEditsError(f"layout knob rejected — {lines}") from exc


def _all_none(overrides: object) -> bool:
    dump = overrides.model_dump()  # type: ignore[attr-defined]
    return all(v is None for v in dump.values())


def _current_clip_layer(app: FastAPI, clip_id: str):
    """The clip's CURRENT style/caption layers (read-only) so the layout
    form can MERGE font/platform onto the existing clip layer instead of
    silently resetting the other caption knobs (those live on the caption
    form)."""
    with ro._conn(app) as conn:
        row = conn.execute(
            "SELECT job_id, plan_json FROM clips WHERE clip_id = ?", (clip_id,)
        ).fetchone()
    if row is None:
        raise qc_edits.QCEditsNotFound(
            f"unknown clip {clip_id!r}: no row in the clips table"
        )
    try:
        plan = ClipPlan.model_validate_json(row[1])
    except Exception as exc:
        raise qc_edits.QCEditsError(f"invalid clip row for {clip_id!r}: {exc}") from exc
    return str(row[0]), plan.style_id, plan.caption_overrides


def _picker_state(app: FastAPI):
    """(cfg, styles, fonts, safe_zones) — the picker inventories every
    edit service takes. Module-level so the /api/ui JSON mirror lane
    (web/uimutate.py) and the extracted apply_* helpers share ONE source."""
    return (app.state.cfg, app.state.styles, app.state.fonts,
            app.state.safe_zones)


# ---------------------------------------------------------------------------
# Service halves (R2, card ui-react-2026-12-10): the BODY of the caption /
# layout / job-format / force-select routes, extracted so the HTMX routes
# and the JSON mirrors under /api/ui/* share ONE validation path — the
# routes stay thin wrappers that only shape the response (fragment vs
# JSON). No behavior change; the suite's route pins are the fence.
# ---------------------------------------------------------------------------


def apply_caption(app: FastAPI, clip_id: str, data: dict) -> str:
    _current_clip_layer(app, clip_id)  # 404 (unknown clip) before any 422
    cfg, styles, fonts, safe_zones = _picker_state(app)
    overrides_obj = _caption_from_data(data)
    with ro._conn(app) as conn:
        qc_edits.set_caption_overrides(
            clip_id, overrides_obj, cfg, conn,
            styles=styles, fonts=fonts, safe_zones=safe_zones,
        )
    return "caption knobs saved"


def apply_layout(app: FastAPI, clip_id: str, data: dict) -> str:
    cfg, styles, fonts, safe_zones = _picker_state(app)
    _job_id, _current_style, current_caps = _current_clip_layer(app, clip_id)
    with ro._conn(app) as conn:
        # 1) style (picker: a value sets it, empty/"none" clears it —
        #    the form always submits the current selection)
        style = (data.get("style") or "").strip() or None
        qc_edits.set_style(
            clip_id, style, cfg, conn,
            styles=styles, safe_zones=safe_zones, fonts=fonts,
        )
        # 2) font + platform MERGED onto the clip's caption layer (the
        #    other caption knobs are untouched — they live on the
        #    dedicated caption form)
        base = current_caps.model_dump() if current_caps else {}
        base.update(
            {
                "font": (data.get("font") or "").strip() or None,
                "safe_zone_platform": (
                    (data.get("safe_zone_platform") or "").strip() or None
                ),
            }
        )
        merged = CaptionOverrides(**dict(base))
        qc_edits.set_caption_overrides(
            clip_id, merged, cfg, conn,
            styles=styles, fonts=fonts, safe_zones=safe_zones,
        )
        # 3) m9-8 face/layout knobs
        qc_edits.set_layout_overrides(
            clip_id, _layout_from_data(data), cfg, conn, styles=styles
        )
        # 4) Q4 output-format preset (optional field — absent in old
        #    cached forms; tiktok keeps the pre-Q4 behaviour). A
        #    change dirties the layout pass via overrides.dirty_set.
        fmt = (data.get("format") or "").strip()
        if fmt and fmt in ("tiktok", "landscape", "square"):
            qc_edits.set_clip_format(clip_id, fmt, cfg, conn)
    return "style / layout saved (re-render to apply)"


def apply_job_format(app: FastAPI, job_id: str, data: dict) -> str:
    """Q4 (quickclip card): the JOB-level output-format preset.

    Writes jobs.format (new plans inherit it from clip_plans) and,
    when the restamp checkbox is set, re-stamps every existing clip's
    plan (dirties the layout pass — applied by the existing rerender
    flow, no new machinery)."""
    cfg = _picker_state(app)[0]
    fmt = (data.get("format") or "tiktok").strip()
    if fmt not in ("tiktok", "landscape", "square"):
        raise qc_edits.QCEditsError(
            f"unknown format {fmt!r} — expected tiktok / landscape / square"
        )
    restamp = (data.get("restamp") or "").strip().lower() in (
        "true", "on", "1", "yes",
    )
    from datetime import datetime as _dt
    with ro._conn(app) as conn:
        row = conn.execute(
            "SELECT job_id FROM jobs WHERE job_id = ?", (job_id,)
        ).fetchone()
        if row is None:
            raise qc_edits.QCEditsNotFound(
                f"unknown job {job_id!r}: no row in the jobs table"
            )
        conn.execute(
            "UPDATE jobs SET format = ?, updated_at = ? WHERE job_id = ?",
            (fmt, _dt.now().isoformat(), job_id),
        )
        conn.commit()  # ro._conn never commits — J3 per-request conn
        restamped = 0
        if restamp:
            for crow in conn.execute(
                "SELECT clip_id FROM clips WHERE job_id = ?", (job_id,)
            ).fetchall():
                qc_edits.set_clip_format(str(crow[0]), fmt, cfg, conn)
                restamped += 1
    message = f"format saved ({fmt})"
    message += (
        f" — {restamped} existing clip(s) restamped, re-render to apply"
        if restamp else " — new clips only"
    )
    return message


def apply_force_select(app: FastAPI, job_id: str, cand_id: str,
                       data: dict) -> str:
    """Q2 (quickclip card): one-click "make clip". The reason is OPTIONAL
    now — an empty submit defaults to "manual pick" so the audit trail
    still records that a human forced it. (Was: 422 on empty reason.)"""
    reason = (data.get("reason") or "").strip() or "manual pick"
    cfg = _picker_state(app)[0]
    with ro._conn(app) as conn:
        row = conn.execute(
            "SELECT job_id FROM candidates WHERE cand_id = ?", (cand_id,)
        ).fetchone()
        if row is None:
            raise qc_edits.QCEditsNotFound(
                f"unknown candidate {cand_id!r}: not in the candidates "
                "registry of any job"
            )
        if str(row[0]) != job_id:
            raise qc_edits.QCEditsNotFound(
                f"candidate {cand_id!r} belongs to job {str(row[0])!r}, "
                f"not {job_id!r}"
            )
        qc_actions.force_select(cand_id, reason, cfg, conn)
    return f"forced {cand_id}"


def register(app: FastAPI) -> None:
    """Wire the M9g mutation POST routes (M9f GET routes untouched)."""

    # -- error → HTTP mapping (Starlette resolves by MRO, so the more
    #    specific QCEditsNotFound wins over its QCEditsError base).
    #    R2 (2026-12-11): web/uimutate.py RE-registers these same types
    #    with a dispatcher that answers JSON on /api/ui/* paths and
    #    delegates here for everything else — the Jinja contract is
    #    byte-identical (its suite pins are the fence).
    app.add_exception_handler(WorkerError, _respond(409))
    app.add_exception_handler(qc_edits.QCEditsNotFound, _respond(404))
    app.add_exception_handler(qc_edits.QCEditsConflict, _respond(409))
    app.add_exception_handler(qc_actions.QCActionsError, _qc_actions_handler)
    app.add_exception_handler(qc_edits.QCEditsError, _respond(422))
    app.add_exception_handler(rerender.RerenderError, _respond(422))
    # Q6: duplicate rerender enqueue → 409 (the clip already has one
    # queued; two rerenders of the same clip would just serialize anyway).
    app.add_exception_handler(
        queue_lane.TaskAlreadyQueued, _respond(409)
    )

    def _state():
        return _picker_state(app)

    # ------------------------------------------------------------- clip page
    @app.post("/clips/{clip_id}/approve", include_in_schema=False)
    def approve(request: Request, clip_id: str):
        cfg, *_ = _state()
        with ro._conn(app) as conn:
            qc_actions.approve(clip_id, cfg, conn)
        return _redirect(f"/clips/{clip_id}", "approved")

    @app.post("/clips/{clip_id}/reject", include_in_schema=False)
    def reject(request: Request, clip_id: str):
        cfg, *_ = _state()
        with ro._conn(app) as conn:
            qc_actions.reject(clip_id, cfg, conn)
        return _redirect(f"/clips/{clip_id}", "rejected")

    @app.post("/clips/{clip_id}/trim", include_in_schema=False)
    async def trim(request: Request, clip_id: str):
        _current_clip_layer(app, clip_id)  # 404 (unknown clip) before any 422
        data = dict(await request.form())
        cfg, *_ = _state()
        start = _float(data, "start")
        end = _float(data, "end")
        if start is None or end is None:
            raise qc_edits.QCEditsError("trim needs both `start` and `end`")
        with ro._conn(app) as conn:
            qc_edits.set_manual_cut(clip_id, start, end, cfg, conn)
        return _redirect(f"/clips/{clip_id}", "trimmed (re-render to apply)")

    @app.post("/clips/{clip_id}/caption", include_in_schema=False)
    async def caption(request: Request, clip_id: str):
        data = dict(await request.form())
        message = apply_caption(app, clip_id, data)
        return _redirect(f"/clips/{clip_id}", message)

    @app.post("/clips/{clip_id}/layout", include_in_schema=False)
    async def layout(request: Request, clip_id: str):
        data = dict(await request.form())
        message = apply_layout(app, clip_id, data)
        return _redirect(f"/clips/{clip_id}", message)

    @app.post("/clips/{clip_id}/metadata/regen", include_in_schema=False)
    def metadata_regen(request: Request, clip_id: str):
        cfg, *_ = _state()
        with ro._conn(app) as conn:
            summary = qc_edits.regenerate_metadata(clip_id, cfg, conn)
        message = "metadata regenerated"
        if summary.get("fallback_reason"):
            message += " (LLM fallback — the job does not fail, m9-6)"
        return _redirect(f"/clips/{clip_id}", message)

    @app.post("/clips/{clip_id}/rerender", include_in_schema=False)
    async def rerender_route(request: Request, clip_id: str):
        """Q6 (quickclip card): re-render is ENQUEUED, not run in-request.

        The old shape blocked the event loop for the whole ffmpeg run and
        409'd whenever worker.lock was held. Now: 404 for unknown clips,
        409 when a rerender of this clip is ALREADY queued (dedupe),
        otherwise a durable task + instant redirect. The tray shows
        progress; failures land as failed task rows.
        """
        data = dict(await request.form())
        cfg, *_ = _state()
        relayout = _bool(data, "relayout") is True
        cpu_render = _bool(data, "cpu_render") is True
        with ro._conn(app) as conn:
            row = conn.execute(
                "SELECT job_id FROM clips WHERE clip_id = ?", (clip_id,)
            ).fetchone()
        if row is None:
            raise qc_edits.QCEditsNotFound(
                f"unknown clip {clip_id!r}: no row in the clips table"
            )
        app.state.task_queue.submit(
            "rerender",
            {"relayout": relayout, "cpu_render": cpu_render},
            label=f"re-render {clip_id.rsplit('-', 1)[-1]} · {clip_id[:8]}",
            job_id=str(row[0]),
            clip_id=clip_id,
        )
        return _redirect(
            f"/clips/{clip_id}",
            "re-render queued — watch the Activity tray",
        )

    @app.post("/clips/{clip_id}/delete", include_in_schema=False)
    def delete_clip_route(request: Request, clip_id: str):
        """2026-12-08 — delete a clip after it has been downloaded/exported
        (user request). Removes the clips row + the clip's artifact files
        (renders/versions/thumbnail); unfinished outbox posts → 409.
        Success redirects to the job page (the clip is gone from the rail)."""
        cfg, *_ = _state()
        with ro._conn(app) as conn:
            job_id = qc_edits.delete_clip(clip_id, cfg, conn)
        return _redirect(f"/jobs/{job_id}", "clip deleted (files removed)")

    @app.post("/jobs/{job_id}/delete", include_in_schema=False)
    def delete_job_route(request: Request, job_id: str):
        """2026-12-08 — delete a job for good (user request; the
        delete_clip precedent one level up). Removes every row of the job
        + its artifact tree, export set and downloaded source; unfinished
        outbox posts → 409. Success redirects to the job list."""
        cfg, *_ = _state()
        with ro._conn(app) as conn:
            qc_edits.delete_job(job_id, cfg, conn)
        # 2026-12-10 bugfix: the jobs list lives at "/" — "/jobs" was a
        # dead path (user hit the 404 right after deleting a job).
        return _redirect("/", "job deleted (files removed)")

    @app.post("/clips/{clip_id}/preview", include_in_schema=False)
    async def preview(request: Request, clip_id: str):
        _current_clip_layer(app, clip_id)  # 404 (unknown clip) before any 422
        data = dict(await request.form())
        cfg, *_ = _state()
        at = _float(data, "at")
        if at is None:
            raise qc_edits.QCEditsError("preview needs `at` (seconds)")
        with ro._conn(app) as conn:
            rerender.preview_frame(clip_id, at, cfg, conn)
        return _redirect(f"/clips/{clip_id}", "preview frame written")

    # -------------------------------------------------------------- job page
    @app.post("/jobs/{job_id}/format", include_in_schema=False)
    async def job_format(request: Request, job_id: str):
        data = dict(await request.form())
        message = apply_job_format(app, job_id, data)
        return _redirect(f"/jobs/{job_id}", message)

    @app.post("/jobs/{job_id}/force-select/{cand_id}", include_in_schema=False)
    async def force_select(request: Request, job_id: str, cand_id: str):
        data = dict(await request.form())
        message = apply_force_select(app, job_id, cand_id, data)
        return _redirect(f"/jobs/{job_id}", message)

    async def _batch_args(
        request: Request,
    ) -> tuple[object, list[str], object, object, object]:
        form = await request.form()
        form_data = dict(form)
        clip_ids = [c.strip() for c in form.getlist("clip_ids") if c.strip()]
        style = (form_data.get("style") or "").strip() or None
        caps = _caption_from_data(form_data)
        caps = None if _all_none(caps) else caps
        lc = _layout_from_data(form_data)
        lc = None if _all_none(lc) else lc
        return form_data, clip_ids, style, caps, lc

    @app.post("/jobs/{job_id}/batch-apply", include_in_schema=False)
    async def batch_diff(request: Request, job_id: str):
        """PHASE 1 — the per-key before/after RESOLVED diff (zero state
        change, no snapshot — m9-13): the fragment renders into
        `#batch-diff`; the explicit confirm button below it performs
        PHASE 2."""
        _form_data, clip_ids, style, caps, lc = await _batch_args(request)
        cfg, styles, _fonts, safe_zones = _state()
        with ro._conn(app) as conn:
            diff = qc_edits.batch_preview(
                job_id, clip_ids, style, caps, lc, cfg, conn,
                styles=styles, safe_zones=safe_zones,
            )
        return app.state.templates.TemplateResponse(
            request=request,
            name="partials/batch_diff.html",
            context={
                "job_id": job_id,
                "diff": diff,
                "style": style,
                "caps": caps,
                "lc": lc,
            },
            headers={"HX-Retarget": "#batch-diff"},
        )

    @app.post("/jobs/{job_id}/batch-apply/confirm", include_in_schema=False)
    async def batch_confirm(request: Request, job_id: str):
        """PHASE 2 — explicit confirm (`_confirm=1`): snapshot FIRST
        (m9-13), then apply exactly the PHASE-1 selection."""
        form_data, clip_ids, style, caps, lc = await _batch_args(request)
        if (form_data.get("_confirm") or "").strip() != "1":
            raise qc_edits.QCEditsError(
                "batch apply needs the explicit confirm (`_confirm=1`) — "
                "the diff preview is not an apply"
            )
        cfg, styles, fonts, safe_zones = _state()
        with ro._conn(app) as conn:
            summary = qc_edits.batch_apply(
                job_id, clip_ids, style, caps, lc, cfg, conn,
                styles=styles, fonts=fonts, safe_zones=safe_zones,
            )
        return _redirect(
            f"/jobs/{job_id}",
            f"batch-apply saved for {len(summary['applied'])} clip(s) — "
            "one-step undo available",
        )

    @app.post("/jobs/{job_id}/undo", include_in_schema=False)
    def undo(request: Request, job_id: str):
        cfg, *_ = _state()
        with ro._conn(app) as conn:
            summary = qc_edits.undo_qc(job_id, cfg, conn)
        return _redirect(
            f"/jobs/{job_id}",
            f"undone — restored {', '.join(summary['restored'])}",
        )

    # ----------------------------------------------------------------- fonts
    @app.get("/fonts/{file}", include_in_schema=False)
    def font_file(request: Request, file: str):
        """Tier-1 CSS preview: serve ONE installed font file (the
        `@font-face` source). Read-only; traversal refuses (404, J1)."""
        base = Path(app.state.assets) / "fonts"
        path = ro.safe_join(base, file)
        if not path.is_file():
            raise HTTPException(status_code=404, detail="font not found")
        return FileResponse(path, media_type="font/ttf")
