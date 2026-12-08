"""M12 — dashboard run lane (docs/spec/m12.md m12-4…m12-6)
+ 2026-12-07 dashboard controls (user audit):

    POST /jobs/{job_id}/run     → enqueue(retry=False)
    POST /jobs/{job_id}/rerun   → enqueue(retry=True)  (CLI --retry semantics)
    POST /jobs/{job_id}/stop    → RunQueue.request_stop() (honest no-op if idle)
    POST /jobs/{job_id}/gate-override → `gate_override.json` in the JOB DIR
    POST /jobs/{job_id}/asr-override  → `asr_override.json` in the JOB DIR (M3d)
    POST /jobs/{job_id}/reselect      → save gate + reset selection stages + run
    GET  /api/status              → pipeline activity feed (nav dropdown)
    POST /api/shutdown            → graceful server quit (SIGINT after flush)

All runs execute off-thread via `worker.run_job` (see `clipper.runsvc`).

HTMX contract = M9g: run → **200 + `HX-Redirect: /jobs/{job_id}`**; reselect
→ 200 + `HX-Redirect`; stop/shutdown/gate-override → 200 + `HX-Retarget: #flash`;
unknown job → **404** + redacted flash; busy → **409** + flash (one job at a time).
"""

from __future__ import annotations

import os
import signal
import threading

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


def _flash_ok(message: str) -> HTMLResponse:
    """2026-12-07 audit: SUCCESS flashes render green (`.flash-ok`) — the
    same #flash slot, so the HTMX retarget contract is unchanged."""
    text = message.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return HTMLResponse(
        f"<p class=\"flash-ok\">{text}</p>",
        status_code=200,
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

    # ------------------------------------------------------------------
    # 2026-12-07 — dashboard controls the user asked for:
    #   STOP RUN · SHUTDOWN (button + CLI) · PIPELINE STATUS ·
    #   M5c GATE OVERRIDE (adjust thresholds when the gate keeps failing)
    # ------------------------------------------------------------------

    @app.post("/jobs/{job_id}/stop", include_in_schema=False)
    async def stop_job(job_id: str, request: Request):
        """Ask the in-flight/pending run to stop at the next stage
        boundary. While a run is NOT in flight this is an honest no-op
        with a clear message (never a fake success)."""
        clean = _safe_id(job_id)
        conn = Database(cfg(request)).get_connection()
        try:
            if get_job(conn, clean) is None:
                raise runsvc.RunUnknownJob(f"unknown job {clean!r}")
        finally:
            conn.close()
        stopped = request.app.state.run_queue.request_stop()
        if stopped:
            return _flash(
                "Stop requested — the current stage is finishing, then the "
                "pipeline stops. RE-RUN resumes where it left off.", 200
            )
        return _flash(
            "No pipeline run is in flight — nothing to stop. (A CLI "
            "`clipper run` is stopped with Ctrl-C in its own terminal.)", 200
        )

    @app.post("/api/shutdown", include_in_schema=False)
    async def shutdown(request: Request):
        """Graceful server quit (2026-12-07): the dashboard button and
        `clipper web --stop` both land here. SIGINT after the response
        is flushed — uvicorn exits cleanly (in-flight pipeline run is a
        worker-thread job; it is killed with the process, and RE-RUN
        resumes from the last completed stage — M12 m12-7)."""

        def _sig():
            try:
                os.kill(os.getpid(), signal.SIGINT)
            except OSError:
                pass

        threading.Timer(0.4, _sig).start()
        return HTMLResponse(
            '<p class="flash-ok">Server is shutting down…</p>',
            headers={"HX-Retarget": "#flash"},
        )

    _gpu_cache: dict = {"at": 0.0, "data": None}

    def _gpu_health(c, request: Request) -> dict:
        """Free/required VRAM on the LLM GPU (10s TTL cache; never raises
        — a broken nvidia-smi just reports unavailable)."""
        import time

        from clipper import llm_runtime

        now = time.monotonic()
        if _gpu_cache["data"] is not None and now - _gpu_cache["at"] < 10.0:
            return _gpu_cache["data"]
        out: dict = {"available": False}
        try:
            rows = llm_runtime.gpu_memory_rows(c.devices.nvidia_smi)
            idx = int(c.llm.gpu_index)
            row = rows.get(idx)
            if row is not None:
                out = {
                    "available": True,
                    "gpu_index": idx,
                    "free_mib": int(row["free"]),
                    "required_mib": llm_runtime.MIN_FREE_VRAM_MIB,
                    "ok": int(row["free"]) >= llm_runtime.MIN_FREE_VRAM_MIB,
                }
        except Exception:
            pass
        _gpu_cache["data"] = out
        _gpu_cache["at"] = now
        return out

    @app.get("/api/status", include_in_schema=False)
    async def status(request: Request):
        """Pipeline activity feed (polled by the nav dropdown, 2026-12-07):
        run-queue state + every job with its state — ongoing / pending /
        failed / passed — plus the failed reason when present."""
        c = cfg(request)
        conn = Database(c).get_connection()
        try:
            jobs = conn.execute(
                "SELECT job_id, state, updated_at, created_at FROM jobs"
                " ORDER BY updated_at DESC LIMIT 40"
            ).fetchall()
        finally:
            conn.close()
        out_jobs = []
        for jid, state, updated_at, created_at in jobs:
            entry = {
                "job_id": jid,
                "state": state,
                "updated_at": updated_at,
                "created_at": created_at,
                "error": None,
            }
            if state in ("failed", "running"):
                try:
                    jobdir = c.resolved_data_dir / "jobs" / jid
                    rep = jobdir / "report.json"
                    if rep.is_file():
                        import json as _json

                        data = _json.loads(rep.read_text(encoding="utf-8"))
                        if data.get("error"):
                            entry["error"] = str(data["error"])[:300]
                except Exception:
                    pass
            out_jobs.append(entry)
        return {
            "busy": request.app.state.run_queue.is_busy(),
            "stop_requested": bool(runsvc._stop_evt and runsvc._stop_evt.is_set()),
            "jobs": out_jobs,
            # 2026-12-09: can the pipeline actually run RIGHT NOW? Scoring
            # spawns a managed Ollama that refuses to start unless the
            # configured GPU has >= MIN_FREE_VRAM_MIB free (another app —
            # e.g. a desktop model server — holding that VRAM is the #1
            # silent stall cause). Surfaced in the status dropdown so the
            # answer is visible BEFORE pressing RUN. TTL-cached: nvidia-smi
            # costs 100-300ms and this feed is polled every 2.5s.
            "gpu": _gpu_health(c, request),
        }

    @app.post("/jobs/{job_id}/gate-override", include_in_schema=False)
    async def gate_override(job_id: str, request: Request):
        """M5c (user: quality gate must be adjustable from the dashboard).

        Writes `gate_override.json` into the JOB DIR (not the global
        config — a job-level override, visible on the page). The
        selection stage reads it on (re-)run. Empty fields keep the
        defaults. RE-SELECT &amp; RUN applies it (selection + clip_plans
        are reset so the new gate actually re-selects)."""
        clean = _safe_id(job_id)
        c = cfg(request)
        conn = Database(c).get_connection()
        try:
            if get_job(conn, clean) is None:
                raise runsvc.RunUnknownJob(f"unknown job {clean!r}")
        finally:
            conn.close()

        form = dict(await request.form())
        try:
            changed = _parse_and_save_gate(c, clean, form, required=True)
        except ValueError as e:
            return _flash(str(e), 400)
        return _flash_ok(
            "Gate override saved: " + (", ".join(changed) or "(defaults)")
            # raw "&" — _flash_ok escapes for HTML; a pre-escaped "&amp;"
            # here double-escaped and rendered literally (2026-12-07 audit).
            + " — press RE-SELECT & RUN to re-select with these gates."
        )

    @app.post("/jobs/{job_id}/asr-override", include_in_schema=False)
    async def asr_override(job_id: str, request: Request):
        """M3d (2026-12-07 audit — docs/spec/m3.md): ASR decode knobs
        (beam_size / vad_filter) adjustable per job, gate-override precedent.

        Writes `asr_override.json` into the JOB DIR (never the global
        config). The transcribe stage reads it on the NEXT transcription
        run — an already-transcribed job keeps its words until the
        transcribe stage re-runs (the panel says so honestly)."""
        clean = _safe_id(job_id)
        c = cfg(request)
        conn = Database(c).get_connection()
        try:
            if get_job(conn, clean) is None:
                raise runsvc.RunUnknownJob(f"unknown job {clean!r}")
        finally:
            conn.close()

        form = dict(await request.form())
        try:
            changed = _parse_and_save_asr(c, clean, form, required=True)
        except ValueError as e:
            return _flash(str(e), 400)
        return _flash_ok(
            "ASR override saved: " + (", ".join(changed) or "(defaults)")
            + " — applies to the next transcription run of this job."
        )

    @app.post("/jobs/{job_id}/reselect", include_in_schema=False)
    async def reselect(job_id: str, request: Request):
        """Apply the current gate form: save any gate values from the form,
        reset `selection` + `clip_plans` to pending, then enqueue a run.
        Layout/render stay cached (per-clip)."""
        clean = _safe_id(job_id)
        c = cfg(request)
        conn = Database(c).get_connection()
        try:
            if get_job(conn, clean) is None:
                raise runsvc.RunUnknownJob(f"unknown job {clean!r}")
        finally:
            conn.close()

        try:
            _parse_and_save_gate(c, clean, dict(await request.form()),
                                 required=False)
        except ValueError as e:
            return _flash(str(e), 400)
        _reset_stages(c, clean, ("selection", "clip_plans"))
        request.app.state.run_queue.enqueue(clean, retry=True)
        return _redirect(clean)


def cfg(request: Request):
    """Small accessor (route closures can't see each other's locals)."""
    return request.app.state.cfg


def _dump_json(obj) -> str:
    import json

    return json.dumps(obj, indent=2) + "\n"


def _parse_and_save_asr(c, job_id: str, form: dict, *, required: bool) -> list:
    """Parse the ASR form and persist `asr_override.json` (job dir).

    M3d (docs/spec/m3.md). Returns the changed-field strings.
    `required=True`: ValueError when no valid fields (SAVE button — an
    empty form must not silently look like "clear the override");
    `required=False`: silent no-op on a blank form. Bounds mirror
    `stages/transcribe._load_asr_override` so web and stage agree."""
    beam = None
    raw_b = (form.get("beam_size") or "").strip()
    if raw_b:
        try:
            beam = int(raw_b)
        except ValueError as e:
            raise ValueError(f"beam_size must be an integer, got {raw_b!r}") from e
        if not (1 <= beam <= 10):
            raise ValueError(f"beam_size must be 1–10, got {beam}")
    vad = None
    raw_v = (form.get("vad_filter") or "").strip().lower()
    if raw_v and raw_v != "default":
        if raw_v not in ("on", "off", "true", "false", "1", "0"):
            raise ValueError(f"vad_filter must be on or off, got {raw_v!r}")
        vad = raw_v in ("on", "true", "1")
    if beam is None and vad is None:
        if required:
            raise ValueError(
                "Enter at least one value (beam_size / vad_filter)."
            )
        return []

    from datetime import UTC, datetime
    from pathlib import Path

    jobdir = c.resolved_data_dir / "jobs" / job_id
    jobdir.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": 1,
        "updated_at": datetime.now(UTC).isoformat(),
        "beam_size": beam,
        "vad_filter": vad,
    }
    Path(jobdir / "asr_override.json").write_text(
        _dump_json(payload), encoding="utf-8"
    )
    changed = []
    if beam is not None:
        changed.append(f"beam_size={beam}")
    if vad is not None:
        changed.append(f"vad_filter={'on' if vad else 'off'}")
    return changed


def _parse_and_save_gate(c, job_id: str, form: dict, *, required: bool) -> list:
    """Parse the gate form and persist `gate_override.json` (job dir).

    Returns the changed-field strings (['weighted=5.5', ...]).
    `required=True`: ValueError when no valid fields (SAVE button);
    `required=False`: silent no-op when the form is blank (RE-SELECT with
    the existing override or pure defaults)."""
    def _f(key: str):
        raw = (form.get(key) or "").strip()
        if not raw:
            return None
        try:
            return float(raw)
        except ValueError as e:
            raise ValueError(f"{key} must be a number, got {raw!r}") from e

    gate: dict = {}
    for key in ("weighted", "hook", "self_contained"):
        v = _f(key)
        if v is not None:
            gate[key] = v
    target = None
    raw_t = (form.get("target_count") or "").strip()
    if raw_t:
        try:
            target = int(raw_t)
        except ValueError as e:
            raise ValueError(
                f"target_count must be an integer, got {raw_t!r}"
            ) from e
    if not gate and target is None:
        if required:
            raise ValueError(
                "Enter at least one threshold (weighted / hook / "
                "self_contained / target_count)."
            )
        return []

    from datetime import UTC, datetime
    from pathlib import Path

    jobdir = c.resolved_data_dir / "jobs" / job_id
    jobdir.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": 1,
        "updated_at": datetime.now(UTC).isoformat(),
        "gate": gate,
        "target_count": target,
    }
    Path(jobdir / "gate_override.json").write_text(
        _dump_json(payload), encoding="utf-8"
    )
    changed = [f"{k}={v}" for k, v in gate.items()]
    if target is not None:
        changed.append(f"target_count={target}")
    return changed


def _reset_stages(c, job_id: str, names: tuple[str, ...]) -> None:
    """Force the named stage rows back to `pending` (so the pipeline
    re-runs them even if they were `done`) + commits on its own
    connection (never a request's)."""
    conn = Database(c).get_connection()
    try:
        for name in names:
            conn.execute(
                "UPDATE stages SET state = 'pending', error = NULL, "
                "finished_at = NULL, artifact_path = NULL "
                "WHERE job_id = ? AND name = ?",
                (job_id, name),
            )
        conn.commit()
    finally:
        conn.close()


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
