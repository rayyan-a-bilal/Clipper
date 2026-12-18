"""ui-react card R2 (docs/spec/cards/ui-react-2026-12-10.md) — the JSON
parity lane: job-detail reads + mutation mirrors for the React SPA.

Contract discipline (the card's words: "each mutation gets a JSON route
mirroring the existing fragment routes — reuse the pure qc_actions /
qc_edits core; routes stay thin"):

- **Reads**: ``GET /api/ui/jobs/{id}`` ships the job-detail envelope the
  SPA page renders (head + stages + clip rail + registry + gate + picker
  inventories), built from the SAME ``routes.py`` helpers the Jinja page
  uses — one source of truth. ``?light=1`` is the polling twin (head +
  stages ONLY — the 2.5 s in-flight poll never rebuilds the registry or
  the clip rail; the B3 discipline carried from ``_head_context``).
- **Writes**: ``/api/ui/*`` mirrors of the M9g mutation routes. Same
  service cores (``qc_actions`` / ``qc_edits`` / the task queue), same
  form-encoded bodies, same validation — the caption/layout/job-format/
  force-select bodies are SHARED functions in ``mutations.py``
  (``apply_*``), so the two surfaces cannot drift. Only the response
  shape differs: ``{"ok": true, "message", "redirect"}`` on success;
  ``{"error": text}`` at the SAME status codes as the HTMX routes
  (404 unknown / 409 lock+dedupe / 422 validation verbatim).
- **Error dispatch**: this lane RE-REGISTERS the mutation exception
  types with a JSON-ONLY dispatcher — UI-retirement T1b (card
  ui-retirement-2026-12-12) deleted the classic fragment routes, so
  there is no second surface to answer: the same exception under ANY
  path answers ``{"error": text}``.
- Auth/CSRF/H1 gate are inherited (AuthMiddleware gates ``/api/*``;
  the hardening id-gate prefixes were extended to the new families).

Deliberately NOT mirrored here (card scope): run/rerun/stop (already
consumed by the SPA as-is since R1). R5 (card §R5) added the last three
deferrals: metadata regen, preview frame, batch apply + one-step undo.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from clipper import auth as auth_mod
from clipper import (
    db,
    overrides,
    post_worker,
    qc_actions,
    qc_edits,
    rerender,
    runsvc,
    worker,
)
from clipper import posting as posting_lane
from clipper import progress as progress_mod
from clipper.adapters import qc as qc_adapters
from clipper.adapters.credentials import REDACTED
from clipper.captions import ass_to_events
from clipper.models import (
    ClipLayoutArtifact,
    ClipPlan,
    JobReport,
    ProbeResult,
    ShotsArtifact,
)
from clipper.overlay import tracking_overlay
from clipper.worker import WorkerError

from . import authsec
from . import gpu as gpu_lane
from . import mutations as mut
from . import posts as posts_lane
from . import queue as queue_lane
from . import routes as ro
from . import runs as runs_lane
from . import users as users_lane

__all__ = ["register"]

#: The URL family this lane owns — the error dispatcher keys on it.
_API_PREFIX = "/api/ui/"


def _ok(message: str, redirect: str) -> JSONResponse:
    return JSONResponse(
        {"ok": True, "message": message, "redirect": redirect}
    )


def _enqueue_subject_rerender(app: FastAPI, clip_id: str) -> str:
    """UR-4a verdict 3: the saved-selection rerender clause. Payload is
    the manual-crop one — ``relayout=false`` (the subject compile reads
    the persisted artifacts; verdict 4) — and a pre-queued task degrades
    to "already queued" at 200, never 409 after a saved write (G4
    verdict 6 dedupe honesty)."""
    with ro._conn(app) as conn:
        row = conn.execute(
            "SELECT job_id FROM clips WHERE clip_id = ?", (clip_id,)
        ).fetchone()
    try:
        app.state.task_queue.submit(
            "rerender",
            {"relayout": False, "cpu_render": False},
            label=f"re-render {clip_id.rsplit('-', 1)[-1]} · {clip_id[:8]}",
            job_id=str(row[0]) if row is not None else None,
            clip_id=clip_id,
        )
    except queue_lane.TaskAlreadyQueued:
        return "· re-render already queued"
    return "· re-render queued"


def _subject_envelope_fields(
    job_dir: Path, job_id: str, plan, effective_cut=None
) -> dict:
    """UR-4a verdict 8: the additive per-region subject fields on the
    studio envelope — ZERO new endpoints, ZERO new queries beyond the
    clip's OWN ``layout.json`` (the same file the job-detail clip rows
    read). Every field is zero-is-valid:

    - ``selection``: the plan's dump (or null — unset);
    - ``candidates``: the persisted ``CandidateTrack`` rows with
      ``thumbnail`` REWRITTEN to a ``/media/...`` URL when the JPEG
      exists on disk (null otherwise — honest, never a dead anchor);
      null list when the clip has no candidates;
    - ``subject``: the compiled ``SubjectFocus`` (or null) — UR-4b's
      amber-span source;
    - ``subject_segments`` (UR-4b verdict 1): the resolved
      ``TargetSegment`` timeline on the EFFECTIVE axis — computed ONLY
      when the plan carries a SET selection AND persisted candidates
      exist; ANY failure degrades to null (the envelope NEVER fails on
      a subject field)."""
    artifact = None
    path = job_dir / "clips" / plan.clip_id / "layout.json"
    if path.is_file():
        try:
            artifact = ClipLayoutArtifact.model_validate_json(
                path.read_text(encoding="utf-8")
            )
        except Exception:  # noqa: BLE001 — malformed → honest nulls
            artifact = None
    candidates = None
    if artifact is not None and artifact.candidates is not None:
        rows = []
        for cand in artifact.candidates:
            row = cand.model_dump(mode="json")
            # The thumbnail ref is DERIVED from the producer's naming
            # convention (`candidates/<track_id>.jpg`) — the stored field
            # stays honest-None in the artifact; the URL only appears
            # when the JPEG actually exists on disk (never a dead link).
            rel = cand.thumbnail or f"candidates/{cand.track_id}.jpg"
            url = None
            if (job_dir / "clips" / plan.clip_id / rel).is_file():
                url = f"/media/jobs/{job_id}/clips/{plan.clip_id}/{rel}"
            row["thumbnail"] = url
            rows.append(row)
        candidates = rows
    segments = None
    if (
        plan.selection is not None
        and artifact is not None
        and artifact.candidates
        and effective_cut is not None
    ):
        # UR-4b verdict 1: ONE timeline build (the same helper the
        # render compile uses) — selection set + candidates persisted.
        # Any failure (stale ids, malformed artifacts) → null: the
        # subject fields NEVER fail the studio page.
        try:
            timeline = rerender.resolve_subject_timeline(
                plan,
                artifact,
                job_dir,
                float(effective_cut[0]),
                float(effective_cut[1]),
            )
            segments = [seg.model_dump(mode="json") for seg in timeline]
        except Exception:  # noqa: BLE001 — honest null, never a 500
            segments = None
    return {
        "selection": (
            plan.selection.model_dump(mode="json")
            if plan.selection is not None
            else None
        ),
        "candidates": candidates,
        "subject": (
            artifact.subject.model_dump(mode="json")
            if artifact is not None and artifact.subject is not None
            else None
        ),
        "subject_segments": segments,
        # CF-6 / D-CF-6-2: the clip's OWN layout truth, additive on the
        # SAME artifact read (zero new queries). face_track_count null =
        # no layout artifact (zero-is-valid — never a fabricated zero);
        # gpu_fallback = the M6i-1 loud-CPU-fallback honesty flag; the
        # ReframeStage renders the zero-track / CPU-fallback notes.
        "face_track_count": (
            artifact.face_track_count if artifact is not None else None
        ),
        "gpu_fallback": bool(
            artifact is not None and artifact.gpu_fallback
        ),
        "detector": (
            (artifact.detector or None)
            if artifact is not None
            else None
        ),
    }


async def _json_body(request: Request) -> dict:
    """Best-effort JSON body — junk/missing reads as `{}` so each route
    raises its own concrete validation error (the classic form routes
    behave the same on an empty form)."""
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001 — any parse failure is "no body"
        return {}
    return body if isinstance(body, dict) else {}


def _flat_form(body: dict) -> dict:
    """JSON values → the classic form-STRING vocabulary the mutations
    coercion helpers parse (`_bool` wants "true"/"false", `_int` wants
    "42", missing reads as ""). One copy of every knob validation —
    the JSON surface flattens INTO the classic pipeline, never a second
    parser beside it."""
    out: dict = {}
    for key, value in body.items():
        if value is None:
            continue
        if isinstance(value, bool):
            out[key] = "true" if value else "false"
        else:
            out[key] = str(value)
    return out


def _batch_args_from_body(body: dict):
    """The R5 batch JSON body → (clip_ids, style, caps, lc). Phase 1 and
    phase 2 parse the SAME shape — the confirm route then re-derives the
    selection from the body exactly like the classic hidden inputs."""
    clip_ids = [
        str(c).strip() for c in (body.get("clip_ids") or []) if str(c).strip()
    ]
    style = str(body.get("style") or "").strip() or None
    caps = mut._caption_from_data(_flat_form(body.get("caption") or {}))
    caps = None if mut._all_none(caps) else caps
    lc = mut._layout_from_data(_flat_form(body.get("layout") or {}))
    lc = None if mut._all_none(lc) else lc
    return clip_ids, style, caps, lc


def _register_error_dispatch(app: FastAPI) -> None:
    """JSON-ONLY dispatcher (T1b): every mutation exception answers
    ``{"error": text}`` at its status, under ANY path — the classic
    fragment branch died with the classic routes, so there is exactly
    one response shape left.
    """

    def _dispatch(status: int):
        def _handler(request: Request, exc: Exception):
            return JSONResponse({"error": str(exc)}, status_code=status)

        return _handler

    def _qc_actions_handler(request: Request, exc: Exception):
        text = str(exc)
        status = 404 if text.startswith("unknown") else 422
        return JSONResponse({"error": text}, status_code=status)

    for exc_type, status in (
        (WorkerError, 409),
        (qc_edits.QCEditsNotFound, 404),
        (qc_edits.QCEditsConflict, 409),
        (qc_edits.QCEditsError, 422),
        (rerender.RerenderError, 422),
        (queue_lane.TaskAlreadyQueued, 409),
        # T1mirror (G3/G4): the M12 run-lane errors join the dispatcher
        # (JSON-only since T1b).
        (runsvc.RunUnknownJob, 404),
        (runsvc.RunBusy, 409),
    ):
        app.add_exception_handler(exc_type, _dispatch(status))
    app.add_exception_handler(qc_actions.QCActionsError, _qc_actions_handler)

    def _post_worker_handler(request: Request, exc: post_worker.PostWorkerError):
        """The posting lane's error map (R4) — JSON-only since T1b; the
        redaction + status mapping stay the ONE copy (posts.py)."""
        msg = posts_lane.redact(str(exc))
        return JSONResponse(
            {"error": msg}, status_code=posts_lane.post_error_status(msg)
        )

    app.add_exception_handler(post_worker.PostWorkerError, _post_worker_handler)


def _clip_row_json(rail: dict, job_id: str) -> dict:
    """One clip-rail row → the SPA's clip-card shape. Same rendered
    verdict, same effective-cut source as the Jinja rail."""
    plan = rail["plan"]
    cut = rail["effective_cut"]
    return {
        "clip_id": plan.clip_id,
        "title": plan.title,
        "status": rail["status"],
        "rendered": rail["rendered"],
        "forced": rail["forced"],
        "force_reason": rail["force_reason"],
        "start": plan.start,
        "end": plan.end,
        # S3 (studio-redesign, card §8): the gallery's score badge and
        # duration chip show REAL data only. weighted_score is the plan's
        # actual M5 weighted score (quick mode carries 0.0 by construction
        # — the UI gates the badge on the job's mode, never dresses a
        # quick clip up); duration_s is render.json's real rendered media
        # duration — null until the clip is rendered (zero-is-valid; the
        # client falls back to the cut-window length).
        "weighted_score": plan.weighted_score,
        "duration_s": rail["render"].duration_s if rail["render"] else None,
        "effective_cut": [float(cut[0]), float(cut[1])] if cut else None,
        "effective_error": rail["effective_error"],
        "latest_version": rail["latest_version"],
        "version_count": rail["version_count"],
        "style_id": plan.style_id,
        # V0 (video-editor card, D-V0-3): the per-clip output-format
        # preset (Q4 field) — the SPA's reframe stage (S4a/S4b) and the
        # clip cards show the clip's CURRENT format. Additive.
        "format": plan.format.value,
        # Current override layers — the SPA's edit forms prefill from
        # THESE (the layout route merges font/platform onto the existing
        # caption layer, so a form that doesn't carry the current font
        # would silently clear it — mutations.js has the same rule).
        "caption_overrides": (
            plan.caption_overrides.model_dump(mode="json")
            if plan.caption_overrides
            else None
        ),
        "layout_overrides": (
            plan.layout_overrides.model_dump(mode="json")
            if plan.layout_overrides
            else None
        ),
        "video_url": f"/media/jobs/{job_id}/clips/{plan.clip_id}/final.mp4",
        # S3 gallery platform marks: the shipped adapter vocabulary
        # (posts.POST_PLATFORMS — the ONE list the enqueue rule reads).
        # Adapters ship for all four; per-clip targeting is later, so
        # this states what the platform CAN do, never a post that exists.
        "platforms": list(posts_lane.POST_PLATFORMS),
        "thumbnail_url": (
            f"/media/jobs/{job_id}/clips/{plan.clip_id}/thumbnail.jpg"
        ),
    }


def register(app: FastAPI) -> None:
    """Wire the R2 JSON lane (T1b: the ONLY mutation surface — the
    classic registrations died; the dispatcher still goes first so the
    Starlette registry order keeps this lane's handlers winning)."""
    _register_error_dispatch(app)

    # ------------------------------------------------------------ reads

    @app.get("/api/ui/jobs/{job_id}", include_in_schema=False)
    async def api_ui_job_detail(request: Request, job_id: str):
        """The job-detail envelope. ``?light=1`` → head+stages only
        (the in-flight poll twin); full → rail + registry + gate +
        picker inventories for the page render."""
        light = request.query_params.get("light") in ("1", "true")
        job = ro._job_or_404(app, job_id)
        ro._decorate_job(job)
        job_dir = ro._job_dir(app, job_id)
        stages = ro._stage_rows(app, job_id)
        body: dict = {
            "schema_version": 1,
            "light": light,
            "job": job,
            "stages": stages,
            "progress": progress_mod.read_progress(job_dir),
            "has_proxy": (job_dir / "proxy.mp4").is_file(),
            "asr_note": ro._read_asr_note(job_dir),
        }
        if light:
            return JSONResponse(body)
        report = ro._read_model(job_dir / "report.json", JobReport)
        rails = ro._clip_rail(app, job)
        body["report"] = report.model_dump(mode="json") if report else None
        body["clips"] = [_clip_row_json(r, job_id) for r in rails]
        body["registry"] = ro.candidate_registry(app, job_id)
        body["gate"] = ro._gate_view(app, job_id)
        body["asr"] = ro._asr_view(app, job_id)
        body["styles"] = [
            {"id": sid, "label": s.label}
            for sid, s in app.state.styles.items()
        ]
        body["fonts"] = [f.model_dump(mode="json") for f in app.state.fonts.fonts]
        body["safe_zone_names"] = sorted(app.state.safe_zones)
        body["worker_busy"] = worker.worker_lock_held(app.state.cfg)
        return JSONResponse(body)

    # ------------------------------------------------- clip mutation mirrors

    # ------------------------------------------------ studio workspace (S2)

    @app.get("/api/ui/jobs/{job_id}/studio", include_in_schema=False)
    async def api_ui_job_studio(request: Request, job_id: str):
        """The studio workspace envelope (studio-redesign S2): job head +
        pipeline stages + the SOURCE-stage data — proxy media path, source
        duration (probe.json, null when absent), shot markers on the
        SOURCE timeline (absolute seconds) and a clip-regions summary
        (one row per draft plan). Built from the SAME routes.py helpers
        as the job-detail envelope (R2 discipline — one artifact reader);
        zero-is-valid throughout (missing artifacts → honest nulls).
        Read-only: no new mutation family."""
        job = ro._job_or_404(app, job_id)
        ro._decorate_job(job)
        job_dir = ro._job_dir(app, job_id)
        stages = ro._stage_rows(app, job_id)
        has_proxy = (job_dir / "proxy.mp4").is_file()
        # T2 item (a) / D-T2A-1 (docs/spec/pipeline.md, 2026-12-12): the
        # proxy is video-only BY M1 DESIGN (-an); the source audio rides
        # the separate audio.wav artifact over the SAME /media route.
        # Additive field — null when absent (zero-is-valid).
        has_audio = (job_dir / "audio.wav").is_file()
        probe = ro._read_model(job_dir / "probe.json", ProbeResult)
        shots = ro._read_model(job_dir / "shots.json", ShotsArtifact)
        markers = (
            [{"start": s.start, "end": s.end} for s in shots.shots]
            if shots is not None
            else []
        )
        # clip regions — the SAME rail rows the job page renders (plan
        # windows + effective cuts + rendered verdicts). Full window→clip
        # INTERACTIONS belong to the video-editor V0/S4a lane; this is
        # the summary the source stage lays over the timeline.
        regions = [
            {
                "clip_id": r["plan"].clip_id,
                "title": r["plan"].title,
                "status": r["status"],
                "rendered": r["rendered"],
                "start": r["plan"].start,
                "end": r["plan"].end,
                # S4a (video-editor D-V0-3 assigned it here): the
                # clip's CURRENT output-format preset — the reframe
                # stage (S4b) reads it per region. Additive.
                "format": r["plan"].format.value,
                # F8 (product-refinement D-F8-2): the CARRY fields the
                # studio's batch reframe section needs — the layout
                # mirror REPLACES style + the font/platform caption
                # merge + the layout layer, so a batch request must
                # carry each clip's current values. All read from the
                # SAME rail plan (one artifact reader, zero new
                # queries — the S7/F5 additive precedent). Null = the
                # clip genuinely has no override (zero-is-valid).
                "style_id": r["plan"].style_id,
                "font": (
                    r["plan"].caption_overrides.font
                    if r["plan"].caption_overrides
                    else None
                ),
                "safe_zone_platform": (
                    r["plan"].caption_overrides.safe_zone_platform
                    if r["plan"].caption_overrides
                    else None
                ),
                "layout_overrides": (
                    r["plan"].layout_overrides.model_dump(mode="json")
                    if r["plan"].layout_overrides
                    else None
                ),
                "effective_cut": (
                    [float(r["effective_cut"][0]), float(r["effective_cut"][1])]
                    if r["effective_cut"]
                    else None
                ),
                # S7 (D-S7-1): the export stage's fields — the SAME
                # values ``_clip_row_json`` computes (one artifact
                # reader, no new endpoints). duration_s is render.json
                # truth: null until the clip is rendered (zero-is-valid).
                "video_url": (
                    f"/media/jobs/{job_id}/clips/{r['plan'].clip_id}/final.mp4"
                ),
                "thumbnail_url": (
                    f"/media/jobs/{job_id}/clips/{r['plan'].clip_id}/"
                    "thumbnail.jpg"
                ),
                "duration_s": (
                    r["render"].duration_s if r["render"] else None
                ),
                "platforms": list(posts_lane.POST_PLATFORMS),
                # UR-4a verdict 8: the SUBJECT fields (additive — stale
                # clients never read them; zero-is-valid nulls). Read
                # from the SAME rail plan + the clip's OWN layout.json
                # (no new queries, no new endpoints).
                **_subject_envelope_fields(
                    job_dir, job_id, r["plan"], r.get("effective_cut")
                ),
            }
            for r in ro._clip_rail(app, job)
        ]
        return JSONResponse(
            {
                "schema_version": 1,
                "job": job,
                "stages": stages,
                "has_proxy": has_proxy,
                "proxy_url": (
                    f"/media/jobs/{job_id}/proxy.mp4" if has_proxy else None
                ),
                "audio_url": (
                    f"/media/jobs/{job_id}/audio.wav" if has_audio else None
                ),
                "duration_s": probe.duration_s if probe else None,
                "markers": markers,
                "clips": regions,
                # F5 (product-refinement D-F5-1): the candidate registry
                # for the studio's Candidates stage — the EXACT SAME
                # routes.candidate_registry payload the job-detail
                # envelope ships (one artifact reader, zero new
                # endpoints). available/note carry the zero-is-valid
                # states (pending artifacts → honest note, empty rows).
                "registry": ro.candidate_registry(app, job_id),
            }
        )

    # ------------------------------------------------- clip editor (R3)

    @app.get("/api/ui/clips/{clip_id}/editor", include_in_schema=False)
    async def api_clip_editor(request: Request, clip_id: str):
        """The player-first editor envelope (card R3): clip head +
        effective cut (fence-free since CF-1), the parsed captions.ass (the
        EXACT
        document the render burned in — null when the file is absent),
        shot markers clipped to the clip's window (clip-relative seconds)
        and the picker inventories. Same artifact readers as the Jinja
        clip page — one source of truth."""
        with ro._conn(app) as conn:
            row = conn.execute(
                "SELECT job_id, status FROM clips WHERE clip_id = ?",
                (clip_id,),
            ).fetchone()
        if row is None:
            raise qc_edits.QCEditsNotFound(
                f"unknown clip {clip_id!r}: no row in the clips table"
            )
        job_id, status = str(row[0]), str(row[1])
        job_dir = ro._job_dir(app, job_id)
        clip_dir = job_dir / "clips" / clip_id
        plans = qc_adapters.read_clip_plans(job_dir)
        plan = next((p for p in plans.plans if p.clip_id == clip_id), None)
        if plan is None:
            raise qc_edits.QCEditsNotFound(
                f"clip {clip_id!r} has a DB row but no ClipPlan in "
                "clip_plans.json"
            )
        try:
            cut = list(overrides.effective_cut(plan))
            cut_error = None
        except Exception as exc:  # CutError — surfaced verbatim (m9-2)
            cut, cut_error = None, str(exc)
        # CF-1 (2026-12-18): the client fence blob (gate {min_s, max_s})
        # is GONE — a clip may be ANY length; the client clamps trims to
        # the window bounds only (D-CF-1-4).
        # captions: parse the RENDERED document (zero-is-valid: junk in →
        # empty events out); absent file → null (nothing was burned in).
        ass_path = clip_dir / "captions.ass"
        captions = (
            ass_to_events(ass_path.read_text(encoding="utf-8"))
            if ass_path.is_file()
            else None
        )
        # shot markers clipped to the plan window, clip-relative seconds
        shots = ro._read_model(job_dir / "shots.json", ShotsArtifact)
        markers: list[dict] = []
        shots_total = 0
        if shots is not None:
            shots_total = len(shots.shots)
            for s in shots.shots:
                lo = max(s.start, plan.start)
                hi = min(s.end, plan.end)
                if hi > lo:
                    markers.append(
                        {
                            "start": round(lo - plan.start, 3),
                            "end": round(hi - plan.start, 3),
                        }
                    )
        return JSONResponse(
            {
                "schema_version": 1,
                "clip": {
                    "clip_id": clip_id,
                    "job_id": job_id,
                    "status": status,
                    "rendered": (clip_dir / "final.mp4").is_file(),
                    "start": plan.start,
                    "end": plan.end,
                    "manual_start": plan.manual_start,
                    "manual_end": plan.manual_end,
                    "effective_cut": cut,
                    "effective_error": cut_error,
                    "style_id": plan.style_id,
                    "title": plan.title,
                    # SX-6 (D-SX6-4): hook_overlay is GONE from the editor
                    # payload — no SPA consumer, and the field is retired.
                    # S4a (D-S4a-1): the clip's CURRENT output-format
                    # preset — the reframe stage (S4b) shows + commits
                    # it via the V0 format mirror. Additive.
                    "format": plan.format.value,
                    "caption_overrides": (
                        plan.caption_overrides.model_dump(mode="json")
                        if plan.caption_overrides
                        else None
                    ),
                    "layout_overrides": (
                        plan.layout_overrides.model_dump(mode="json")
                        if plan.layout_overrides
                        else None
                    ),
                    # G5 (manual-crop card, D-G5-1 — settles the read
                    # G4 verdict 7 deferred): the RESOLVED crop-geometry
                    # state, m9-9 shape {manual, windows, sources}.
                    # Always present (resolution never fails);
                    # manual=False IS the AUTO state. Additive — the
                    # client type is optional so a stale server degrades
                    # to AUTO honestly.
                    "manual_crop": overrides.resolve_manual_crop(
                        plan
                    ).model_dump(mode="json"),
                },
                "window": {"start": plan.start, "end": plan.end},
                "captions": captions,
                # S4a (D-S4a-2): the tracking overlay — the PURE
                # serializer over the clip's layout.json (normalized
                # boxes per role track). Null when the artifact is
                # absent or unusable (zero-is-valid — the reframe stage
                # hides the boundary honestly).
                "tracking_overlay": (
                    tracking_overlay(layout_artifact)
                    if (layout_artifact := ro._read_model(
                        clip_dir / "layout.json", ClipLayoutArtifact
                    ))
                    is not None
                    else None
                ),
                # CF-6 / D-CF-6-2: the clip's layout honesty trio, from
                # the SAME artifact read (the walrus above). Null/false
                # when the artifact is absent — zero-is-valid; the
                # ReframeStage renders the zero-track / CPU-fallback
                # notes from these.
                "face_track_count": (
                    layout_artifact.face_track_count
                    if layout_artifact is not None
                    else None
                ),
                "gpu_fallback": bool(
                    layout_artifact is not None and layout_artifact.gpu_fallback
                ),
                "detector": (
                    (layout_artifact.detector or None)
                    if layout_artifact is not None
                    else None
                ),
                "markers": markers,
                "shots_total": shots_total,
                "video_url": f"/media/jobs/{job_id}/clips/{clip_id}/final.mp4",
                "thumbnail_url": (
                    f"/media/jobs/{job_id}/clips/{clip_id}/thumbnail.jpg"
                ),
                "fonts": [
                    f.model_dump(mode="json") for f in app.state.fonts.fonts
                ],
                "styles": [
                    {
                        "id": sid,
                        "label": s.label,
                        # S5b (D-S5b-2, additive): the preset's caption
                        # knobs — the studio's preset browser expands a
                        # selection into the clip's caption-knob draft and
                        # commits it via the caption mirror. exclude_none:
                        # the draft only carries what the preset SETS.
                        "caption": (
                            s.caption.model_dump(mode="json", exclude_none=True)
                            if s.caption is not None
                            else None
                        ),
                    }
                    for sid, s in app.state.styles.items()
                ],
            }
        )

    @app.post("/api/ui/clips/{clip_id}/approve", include_in_schema=False)
    def api_approve(request: Request, clip_id: str):
        cfg = app.state.cfg
        with ro._conn(app) as conn:
            qc_actions.approve(clip_id, cfg, conn)
        return _ok("approved", f"/clips/{clip_id}")

    @app.post("/api/ui/clips/{clip_id}/reject", include_in_schema=False)
    def api_reject(request: Request, clip_id: str):
        cfg = app.state.cfg
        with ro._conn(app) as conn:
            qc_actions.reject(clip_id, cfg, conn)
        return _ok("rejected", f"/clips/{clip_id}")

    @app.post("/api/ui/clips/{clip_id}/trim", include_in_schema=False)
    async def api_trim(request: Request, clip_id: str):
        mut._current_clip_layer(app, clip_id)  # 404 before any 422
        data = dict(await request.form())
        cfg = app.state.cfg
        start = mut._float(data, "start")
        end = mut._float(data, "end")
        if start is None or end is None:
            raise qc_edits.QCEditsError("trim needs both `start` and `end`")
        with ro._conn(app) as conn:
            qc_edits.set_manual_cut(clip_id, start, end, cfg, conn)
        return _ok("trimmed (re-render to apply)", f"/clips/{clip_id}")

    @app.post("/api/ui/clips/{clip_id}/caption", include_in_schema=False)
    async def api_caption(request: Request, clip_id: str):
        data = dict(await request.form())
        message = mut.apply_caption(app, clip_id, data)
        return _ok(message, f"/clips/{clip_id}")

    @app.post("/api/ui/clips/{clip_id}/layout", include_in_schema=False)
    async def api_layout(request: Request, clip_id: str):
        data = dict(await request.form())
        message = mut.apply_layout(app, clip_id, data)
        return _ok(message, f"/clips/{clip_id}")

    @app.post("/api/ui/clips/{clip_id}/format", include_in_schema=False)
    async def api_clip_format(request: Request, clip_id: str):
        """V0 (video-editor card, D-V0-3): the DEDICATED per-clip format
        mirror over the Q4 apply-half (``qc_edits.set_clip_format``) —
        previously reachable only through the layout form. JSON body
        ``{"format": ...}``; the change rides the existing ``layout``
        dirty token → the rerender flow applies it."""
        data = _flat_form(await _json_body(request))
        message = mut.apply_clip_format(app, clip_id, data)
        return _ok(message, f"/clips/{clip_id}")

    @app.post("/api/ui/clips/{clip_id}/rerender", include_in_schema=False)
    async def api_rerender(request: Request, clip_id: str):
        """Q6 semantics, verbatim: enqueue a durable task (dedupe per
        clip → 409), never run ffmpeg in-request."""
        data = dict(await request.form())
        relayout = mut._bool(data, "relayout") is True
        cpu_render = mut._bool(data, "cpu_render") is True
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
        return _ok("re-render queued — watch Activity", f"/clips/{clip_id}")

    @app.post("/api/ui/clips/{clip_id}/manual-crop", include_in_schema=False)
    async def api_manual_crop(request: Request, clip_id: str):
        """G4 (manual-crop card, §G4 lane verdicts 5–6): set/replace or
        clear the clip's human crop windows, then ENQUEUE the durable
        rerender task through the existing Q6 lane (never ffmpeg
        in-request). A manual crop NEVER relayouts (G2 verdict 2), so
        the payload is ``{"relayout": false, "cpu_render": false}``.
        Dedupe honesty: a pre-queued rerender task turns the task clause
        into "already queued" at 200 — a 409 here would misreport a crop
        that IS saved."""
        body = await _json_body(request)
        message = mut.apply_manual_crop(app, clip_id, body)
        with ro._conn(app) as conn:
            row = conn.execute(
                "SELECT job_id FROM clips WHERE clip_id = ?", (clip_id,)
            ).fetchone()
        task_clause = "· re-render queued"
        try:
            app.state.task_queue.submit(
                "rerender",
                {"relayout": False, "cpu_render": False},
                label=f"re-render {clip_id.rsplit('-', 1)[-1]} · {clip_id[:8]}",
                job_id=str(row[0]),
                clip_id=clip_id,
            )
        except queue_lane.TaskAlreadyQueued:
            task_clause = "· re-render already queued"
        return _ok(f"{message} {task_clause}", f"/clips/{clip_id}")

    @app.post("/api/ui/clips/{clip_id}/selection", include_in_schema=False)
    async def api_selection_set(request: Request, clip_id: str):
        """UR-4a (subject-track card, §UR-4a lane verdict 3): set/replace
        or clear the clip's SUBJECT selection, then ENQUEUE the durable
        rerender task through the existing Q6 lane (never ffmpeg
        in-request). A selection NEVER relayouts (verdict 4: the compile
        reads the persisted artifacts), so the payload is
        ``{"relayout": false, "cpu_render": false}``. Dedupe honesty
        (G4 verdict 6): a pre-queued rerender turns the task clause into
        "already queued" at 200 — a 409 would misreport a selection
        that IS saved."""
        body = await _json_body(request)
        message = mut.apply_selection(app, clip_id, body)
        return _ok(f"{message} {_enqueue_subject_rerender(app, clip_id)}",
                   f"/clips/{clip_id}")

    @app.delete("/api/ui/clips/{clip_id}/selection", include_in_schema=False)
    async def api_selection_delete(request: Request, clip_id: str):
        """UR-4a verdict 3: DELETE ≡ clear — an empty body, the SAME
        service half (``apply_selection`` with ``{}`` → `None`), the
        same rerender enqueue. The plan's `selection` returns to unset;
        the next render is the AI path byte-identical."""
        del request
        message = mut.apply_selection(app, clip_id, {})
        return _ok(f"{message} {_enqueue_subject_rerender(app, clip_id)}",
                   f"/clips/{clip_id}")

    @app.post("/api/ui/clips/{clip_id}/delete", include_in_schema=False)
    def api_delete_clip(request: Request, clip_id: str):
        cfg = app.state.cfg
        with ro._conn(app) as conn:
            job_id = qc_edits.delete_clip(clip_id, cfg, conn)
        return _ok("clip deleted (files removed)", f"/jobs/{job_id}")

    # -------------------------------------------------- job mutation mirrors

    @app.post("/api/ui/jobs/{job_id}/delete", include_in_schema=False)
    def api_delete_job(request: Request, job_id: str):
        cfg = app.state.cfg
        with ro._conn(app) as conn:
            qc_edits.delete_job(job_id, cfg, conn)
        return _ok("job deleted (files removed)", "/")

    @app.post("/api/ui/jobs/{job_id}/format", include_in_schema=False)
    async def api_job_format(request: Request, job_id: str):
        data = dict(await request.form())
        message = mut.apply_job_format(app, job_id, data)
        return _ok(message, f"/jobs/{job_id}")

    @app.post(
        "/api/ui/jobs/{job_id}/force-select/{cand_id}",
        include_in_schema=False,
    )
    async def api_force_select(request: Request, job_id: str, cand_id: str):
        data = dict(await request.form())
        message = mut.apply_force_select(app, job_id, cand_id, data)
        return _ok(message, f"/jobs/{job_id}")

    @app.post(
        "/api/ui/jobs/{job_id}/clip-from-window",
        include_in_schema=False,
    )
    async def api_clip_from_window(request: Request, job_id: str):
        """V0 (video-editor card, D-V0-1): "create clip from window" —
        the source-timeline in/out pick becomes a real clip through the
        force-select lockstep core (quickclip semantics: the window IS
        the selection — no candidate, no scoring; start < end is the whole
        gate — the fence is DEAD since CF-1).
        JSON body ``{"start": s, "end": s, "reason": str?}``; render is
        a separate explicit rerender task (never per-keystroke)."""
        data = _flat_form(await _json_body(request))
        message = mut.apply_window_clip(app, job_id, data)
        return _ok(message, f"/jobs/{job_id}")

    # ------------------------------------------------- R4: identity chip

    @app.get("/api/ui/me", include_in_schema=False)
    def api_me(request: Request):
        """Who is signed in + is the session an admin (the nav gating is
        COSMETIC — every admin surface below re-checks server-side)."""
        username = authsec.current_username(request)
        admin = authsec.is_admin(app, request)
        role = ""
        if username:
            conn = app.state.db.get_connection()
            try:
                role = auth_mod.get_user_role(conn, username)
            finally:
                conn.close()
        return JSONResponse(
            {"username": username or "", "role": role, "admin": admin}
        )

    # ------------------------------------------------- R4: job settings

    #: Mirror-side bounds — the SAME ranges the classic form declares in
    #: min/max attributes (the classic server never range-checked; the
    #: SPA's hint must not lie, so the mirror enforces what it shows).
    _GATE_BOUNDS = {
        "weighted": (0.0, 10.0),
        "hook": (0.0, 10.0),
        "self_contained": (0.0, 10.0),
    }

    def _check_gate_bounds(data: dict) -> None:
        for key, (lo, hi) in _GATE_BOUNDS.items():
            raw = (data.get(key) or "").strip()
            if not raw:
                continue
            try:
                v = float(raw)
            except ValueError:
                return  # the shared parse raises the exact message
            if not lo <= v <= hi:
                raise ValueError(f"{key} must be {lo:g}–{hi:g}, got {raw}")
        raw_t = (data.get("target_count") or "").strip()
        if raw_t:
            try:
                t = int(raw_t)
            except ValueError:
                return
            if not 0 <= t <= 20:
                raise ValueError(f"target_count must be 0–20, got {raw_t}")

    @app.post("/api/ui/jobs/{job_id}/gate-override", include_in_schema=False)
    async def api_gate_override(request: Request, job_id: str):
        """The settings tab's gate SAVE — same shared parse/persist half
        as the classic route (runs._parse_and_save_gate); the mirror
        ADDS the form's declared bounds (the classic hint lied)."""
        ro._job_or_404(app, job_id)
        data = dict(await request.form())
        try:
            _check_gate_bounds(data)
            changed = runs_lane._parse_and_save_gate(
                app.state.cfg, job_id, data, required=True
            )
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        return _ok(
            "Gate override saved: " + (", ".join(changed) or "(defaults)")
            + " — press RE-SELECT & RUN to re-select with these gates.",
            f"/jobs/{job_id}",
        )

    @app.post("/api/ui/jobs/{job_id}/asr-override", include_in_schema=False)
    async def api_asr_override(request: Request, job_id: str):
        ro._job_or_404(app, job_id)
        data = dict(await request.form())
        try:
            changed = runs_lane._parse_and_save_asr(
                app.state.cfg, job_id, data, required=True
            )
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        return _ok(
            "ASR override saved: " + (", ".join(changed) or "(defaults)")
            + " — applies to the next transcription run of this job.",
            f"/jobs/{job_id}",
        )

    @app.post("/api/ui/jobs/{job_id}/reselect", include_in_schema=False)
    async def api_reselect(request: Request, job_id: str):
        """Classic reselect semantics verbatim: save the gate values
        (optional), reset selection + clip_plans, enqueue a run."""
        ro._job_or_404(app, job_id)
        data = dict(await request.form())
        try:
            _check_gate_bounds(data)
            runs_lane._parse_and_save_gate(
                app.state.cfg, job_id, data, required=False
            )
        except ValueError as exc:
            return JSONResponse({"error": str(exc)}, status_code=400)
        runs_lane._reset_stages(app.state.cfg, job_id, ("selection", "clip_plans"))
        app.state.run_queue.enqueue(job_id, retry=True)
        return _ok(
            "selection reset — re-run queued with the new gates", f"/jobs/{job_id}"
        )

    # ------------------------------------- T1mirror: run / rerun / stop (G3/G4)

    @app.post("/api/ui/jobs/{job_id}/run", include_in_schema=False)
    def api_run_job(job_id: str):
        """G3 mirror — the SAME shared half as the classic route
        (``runs.submit_run``): unknown job → 404, busy → 409 via the
        path-aware dispatcher, success → ``{ok, message, redirect}``."""
        clean = runs_lane.submit_run(app, job_id, retry=False)
        return _ok(runs_lane.RUN_QUEUED_MSG, f"/jobs/{clean}")

    @app.post("/api/ui/jobs/{job_id}/rerun", include_in_schema=False)
    def api_rerun_job(job_id: str):
        """G3 mirror — retry=True (the CLI ``--retry`` semantics)."""
        clean = runs_lane.submit_run(app, job_id, retry=True)
        return _ok(runs_lane.RERUN_QUEUED_MSG, f"/jobs/{clean}")

    @app.post("/api/ui/jobs/{job_id}/transcribe", include_in_schema=False)
    def api_transcribe_job(job_id: str):
        """CF-2 (D-CF-2-4) mirror — the transcript-only run: the shared
        half enqueues ``retry=False, stop_after="transcribe"`` (no
        candidates, no clips). Unknown job → 404, busy → 409 via the
        same path-aware dispatcher as /run; success → the ONE message."""
        clean = runs_lane.submit_transcribe(app, job_id)
        return _ok(runs_lane.TRANSCRIBE_QUEUED_MSG, f"/jobs/{clean}")

    @app.post("/api/ui/jobs/{job_id}/stop", include_in_schema=False)
    def api_stop_job(job_id: str):
        """G4 mirror — thin over ``runs.stop_run`` (``RunQueue.request_stop``).
        An idle stop is an honest no-op with the SAME message the classic
        flash renders (never a fake success)."""
        _, message = runs_lane.stop_run(app, job_id)
        return _ok(message, f"/jobs/{job_id}")

    @app.post("/api/ui/tasks/{task_id}/cancel", include_in_schema=False)
    def api_cancel_task(task_id: str):
        """G5 mirror — the SAME shared half as the classic cancel route
        (``queue.cancel_queued``): 200 cancelled / 404 unknown / 409
        not-queued, identical texts."""
        status, message = queue_lane.cancel_queued(app.state.db, task_id)
        if status != 200:
            return JSONResponse({"error": message}, status_code=status)
        return _ok(message, "/")

    # ------------------------------------------------- R4: outbox

    @app.get("/api/ui/posts", include_in_schema=False)
    def api_posts():
        """Outbox envelope — the SAME _post_row dicts (redacted) the
        classic table renders, plus the lock state banner's data."""
        with ro._conn(app) as conn:
            records = db.list_posts(conn)
        return JSONResponse(
            {
                "schema_version": 1,
                "states": list(posts_lane.POST_STATES),
                "redacted_marker": REDACTED,
                "locks": posts_lane.post_lock_state(app.state.cfg),
                "records": [posts_lane._post_row(r) for r in records],
            }
        )

    @app.get("/api/ui/clips/{clip_id}/posting", include_in_schema=False)
    def api_clip_posting(request: Request, clip_id: str):
        """Clip-posting sheet: eligibility reasons (concrete), existing
        rows, payload preview (payload only — no credentials)."""
        cfg = app.state.cfg
        with ro._conn(app) as conn:
            row = conn.execute(
                "SELECT job_id, plan_json FROM clips WHERE clip_id = ?",
                (clip_id,),
            ).fetchone()
            if row is None:
                raise qc_edits.QCEditsNotFound(
                    f"unknown clip '{clip_id}': no row in the clips table"
                )
            job_id_raw = str(row[0])
            try:
                plan = ClipPlan.model_validate_json(row[1])
            except Exception as exc:
                raise HTTPException(
                    status_code=500,
                    detail=f"invalid clip row for '{clip_id}': {exc}",
                ) from exc
            job = post_worker._job_model(conn, job_id_raw)
            final_path = (
                cfg.resolved_data_dir / "exports" / job_id_raw / clip_id
                / "final.mp4"
            )
            eligible, reasons = posting_lane.is_eligible(
                plan, job, final_path.is_file(),
                exports_root=cfg.resolved_data_dir,
            )
            records = db.list_posts(conn, clip_id=clip_id)
        payload = posting_lane.build_payload(
            plan, "youtube_shorts", None, None,
            exports_root=cfg.resolved_data_dir,
        )
        return JSONResponse(
            {
                "schema_version": 1,
                "clip_id": clip_id,
                "job_id": job_id_raw,
                "job_state": job.state,
                "eligible": eligible,
                "reasons": list(reasons),
                "posts": [posts_lane._post_row(r) for r in records],
                "payload": payload.model_dump(mode="json"),
                "payload_media_path": str(final_path),
                "platforms": list(posts_lane.POST_PLATFORMS),
                "unimplemented_now": list(posts_lane.UNIMPLEMENTED_NOW),
                "redacted_marker": REDACTED,
                "locks": posts_lane.post_lock_state(cfg),
                # O1 (D-O1-4): additive format + the landscape-only
                # warning (zero-is-valid: None for every other format).
                "format": str(plan.format),
                "format_warning": posting_lane.format_warning(plan.format),
            }
        )

    @app.post("/api/ui/clips/{clip_id}/post", include_in_schema=False)
    async def api_post(request: Request, clip_id: str):
        """JSON mirror of the enqueue route — SAME shared rule half
        (posts.enqueue_post): dry-run default, live two-step, fail-closed."""
        data = dict(await request.form())
        record = posts_lane.enqueue_post(app, clip_id, data)
        return JSONResponse(
            {
                "ok": True,
                "message": posts_lane._outcome_message(record),
                "record": posts_lane._post_row(record),
            }
        )

    @app.post("/api/ui/clips/{clip_id}/post-all", include_in_schema=False)
    async def api_post_all(request: Request, clip_id: str):
        """O1 bulk mirror (D-O1-1…3) — delegates to the shared
        posts.enqueue_all_post half; whole-call failures (404 unknown
        clip / 422 ineligible / 422 LIVE-without-confirm) propagate to
        the JSON dispatcher like every other mirror."""
        data = dict(await request.form())
        body = posts_lane.enqueue_all_post(app, clip_id, data)
        return JSONResponse({"ok": True, **body})

    @app.post("/api/ui/posts/{post_id}/retry", include_in_schema=False)
    def api_post_retry(post_id: str):
        cfg = app.state.cfg
        with ro._conn(app) as conn:
            record = post_worker.retry_post(conn, post_id)
            post_worker.process_due(
                cfg, conn, posts_lane._adapters(cfg), posts_lane._now_iso()
            )
            fresh = db.get_post_by_id(conn, record.id) or record
        return JSONResponse(
            {
                "ok": True,
                "message": posts_lane._outcome_message(fresh),
                "record": posts_lane._post_row(fresh),
            }
        )

    @app.post("/api/ui/posts/{post_id}/cancel", include_in_schema=False)
    def api_post_cancel(post_id: str):
        with ro._conn(app) as conn:
            record = post_worker.cancel_post(conn, post_id)
        return JSONResponse(
            {
                "ok": True,
                "message": "cancelled (terminal — re-enqueue to post again)",
                "record": posts_lane._post_row(record),
            }
        )

    # ------------------------------------------------- R4: users admin

    def _users_envelope() -> dict:
        conn = users_lane._conn(app)
        try:
            return {"users": auth_mod.list_users_full(conn)}
        finally:
            conn.close()

    @app.get("/api/ui/users", include_in_schema=False)
    def api_users_list(request: Request):
        users_lane._guard(app, request, "GET", "/api/ui/users")
        return JSONResponse(
            {
                "schema_version": 1,
                **_users_envelope(),
                "current": authsec.current_username(request) or "",
            }
        )

    @app.post("/api/ui/users/add", include_in_schema=False)
    async def api_users_add(request: Request):
        users_lane._guard(app, request, "POST", "/api/ui/users/add")
        form = await request.form()
        conn = users_lane._conn(app)
        try:
            try:
                auth_mod.create_user(
                    conn,
                    str(form.get("username", "")),
                    str(form.get("password", "")),
                    role=str(form.get("role", "user")),
                )
            except auth_mod.AuthError as exc:
                raise HTTPException(422, str(exc)) from None
        finally:
            conn.close()
        return JSONResponse(
            {"ok": True, "message": "user created", **_users_envelope()}
        )

    @app.post("/api/ui/users/{username}/role", include_in_schema=False)
    async def api_users_role(request: Request, username: str):
        users_lane._guard(app, request, "POST", f"/users/{username}/role")
        form = await request.form()
        conn = users_lane._conn(app)
        try:
            try:
                auth_mod.set_user_role(conn, username, str(form.get("role", "")))
            except auth_mod.AuthError as exc:
                raise HTTPException(422, str(exc)) from None
        finally:
            conn.close()
        return JSONResponse(
            {"ok": True, "message": f"role updated — {username}", **_users_envelope()}
        )

    @app.post("/api/ui/users/{username}/remove", include_in_schema=False)
    def api_users_remove(request: Request, username: str):
        users_lane._guard(app, request, "POST", f"/users/{username}/remove")
        # S1: no self-deletion through the web (same rule as the classic).
        if authsec.current_username(request) == username:
            raise HTTPException(403, "you cannot delete your own account")
        conn = users_lane._conn(app)
        try:
            try:
                auth_mod.remove_user(conn, username)
            except auth_mod.AuthError as exc:
                raise HTTPException(422, str(exc)) from None
        finally:
            conn.close()
        return JSONResponse(
            {"ok": True, "message": f"user removed — {username}", **_users_envelope()}
        )

    # ------------------------------------------------- R4: GPU power

    @app.post("/api/ui/gpu/power", include_in_schema=False)
    async def api_gpu_power(request: Request):
        """JSON mirror of /api/gpu/power — same admin gate, same
        validate-before-subprocess order, same detail audit (S2/S4)."""
        if not authsec.is_admin(app, request):
            authsec._audit(
                app.state.cfg,
                authsec.current_username(request),
                "POST",
                "/api/ui/gpu/power",
                403,
            )
            raise HTTPException(403, "Admin only")
        form = await request.form()
        user = authsec.current_username(request)
        # The shared `gpu.apply_power_limit` half does the S2
        # parse/validate/apply and the S4 detail audit — the SAME copy the
        # classic form route uses (one copy of a security path).
        gpu_index, watts = gpu_lane.apply_power_limit(
            app, str(form.get("gpu_index", "")), str(form.get("watts", "")), user
        )
        return JSONResponse(
            {"ok": True, "message": f"power limit set — GPU {gpu_index} → {watts} W"}
        )

    # ------------------------------- R5: the last three mutation families
    # (metadata regen, preview frame, batch apply + one-step undo) — the
    # mirrors R2 deferred as "R3/R4 owns them" and R3/R4 left on the
    # backlog. Same cores, same coercion helpers (`_caption_from_data`
    # reads a plain dict — the JSON body is flattened form-style first),
    # same error codes via the R2 dispatcher.

    @app.post("/api/ui/clips/{clip_id}/metadata/regen", include_in_schema=False)
    def api_metadata_regen(request: Request, clip_id: str) -> JSONResponse:
        cfg = mut._picker_state(app)[0]
        with ro._conn(app) as conn:
            summary = qc_edits.regenerate_metadata(clip_id, cfg, conn)
        message = "metadata regenerated"
        if summary.get("fallback_reason"):
            message += " (LLM fallback — the job does not fail, m9-6)"
        return JSONResponse(
            {"ok": True, "message": message, "redirect": f"/clips/{clip_id}"}
        )

    @app.post("/api/ui/clips/{clip_id}/preview", include_in_schema=False)
    async def api_preview(request: Request, clip_id: str) -> JSONResponse:
        mut._current_clip_layer(app, clip_id)  # 404 (unknown clip) before any 422
        body = await _json_body(request)
        at = body.get("at")
        if at is None or str(at).strip() == "":
            raise qc_edits.QCEditsError("preview needs `at` (seconds)")
        cfg = mut._picker_state(app)[0]
        with ro._conn(app) as conn:
            rerender.preview_frame(clip_id, float(at), cfg, conn)
        return JSONResponse(
            {
                "ok": True,
                "message": "preview frame written",
                "redirect": f"/clips/{clip_id}",
            }
        )

    @app.post("/api/ui/jobs/{job_id}/batch-apply", include_in_schema=False)
    async def api_batch_diff(request: Request, job_id: str) -> JSONResponse:
        """PHASE 1 — the per-key before/after RESOLVED diff as JSON
        (zero state change, no snapshot — m9-13). The classic route
        renders the batch_diff fragment; this ships the SAME dict."""
        clip_ids, style, caps, lc = _batch_args_from_body(await _json_body(request))
        cfg, styles, _fonts, safe_zones = mut._picker_state(app)
        with ro._conn(app) as conn:
            diff = qc_edits.batch_preview(
                job_id, clip_ids, style, caps, lc, cfg, conn,
                styles=styles, safe_zones=safe_zones,
            )
        return JSONResponse({"ok": True, "diff": diff})

    @app.post("/api/ui/jobs/{job_id}/batch-apply/confirm", include_in_schema=False)
    async def api_batch_confirm(request: Request, job_id: str) -> JSONResponse:
        """PHASE 2 — explicit confirm (`confirm: true` in the JSON body,
        the classic `_confirm=1`): snapshot FIRST (m9-13), then apply
        exactly the PHASE-1 selection. The service core is the same
        `qc_edits.batch_apply` — the two-phase discipline is atomic."""
        body = await _json_body(request)
        confirm = body.get("confirm")
        if confirm is not True and str(confirm).strip() not in ("1", "true"):
            raise qc_edits.QCEditsError(
                "batch apply needs the explicit confirm (`_confirm=1`) — "
                "the diff preview is not an apply"
            )
        clip_ids, style, caps, lc = _batch_args_from_body(body)
        cfg, styles, fonts, safe_zones = mut._picker_state(app)
        with ro._conn(app) as conn:
            summary = qc_edits.batch_apply(
                job_id, clip_ids, style, caps, lc, cfg, conn,
                styles=styles, fonts=fonts, safe_zones=safe_zones,
            )
        return JSONResponse(
            {
                "ok": True,
                "message": f"batch-apply saved for {len(summary['applied'])} clip(s) — "
                "one-step undo available",
                "redirect": f"/jobs/{job_id}",
            }
        )

    @app.post("/api/ui/jobs/{job_id}/undo", include_in_schema=False)
    def api_undo(request: Request, job_id: str) -> JSONResponse:
        cfg = mut._picker_state(app)[0]
        with ro._conn(app) as conn:
            summary = qc_edits.undo_qc(job_id, cfg, conn)
        return JSONResponse(
            {
                "ok": True,
                "message": f"undone — restored {', '.join(summary['restored'])}",
                "redirect": f"/jobs/{job_id}",
            }
        )
