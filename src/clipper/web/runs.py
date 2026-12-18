"""M12 run lane — shared halves + /api/shutdown (UI-retirement T1b).

HISTORY (docs/spec/m12.md m12-4…m12-6 + 2026-12-07 dashboard controls):
the classic POST routes ``/jobs/{id}/run|rerun|stop|gate-override|
asr-override|reselect`` are DELETED in T1b (card
ui-retirement-2026-12-12) — the React SPA drives all of them through
the ``/api/ui/*`` JSON mirrors (``POST /api/ui/jobs/{id}/run|rerun|stop``
+ the R4 gate/asr/reselect mirrors).

What SURVIVES here:

- ``POST /api/shutdown`` — the graceful server quit (the
  ``clipper web --stop`` CLI + the kept-route contract; the card KEEP
  list — no SPA caller today, a future exit-control lane may reshape
  the response);
- the T1mirror SHARED HALVES (one copy of the logic AND the texts):
  ``submit_run`` / ``stop_run`` + the ``*_MSG`` constants, the
  gate/ASR persistence helpers (``_parse_and_save_gate`` /
  ``_parse_and_save_asr`` / ``_reset_stages``) the R4 mirrors consume.

All runs execute off-thread via `worker.run_job` (see `clipper.runsvc`).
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


def _safe_id(job_id: str) -> str:
    """Reject path-odd ids before they reach error messages."""
    clean = "".join(c for c in job_id if c.isalnum() or c in "-_:.")
    if not clean or clean != job_id or len(job_id) > 128:
        raise runsvc.RunUnknownJob("unknown job")
    return clean


# ---------------------------------------------------------------------------
# UI-retirement T1mirror (card ui-retirement-2026-12-12, gaps G3/G4): the
# shared halves the /api/ui JSON mirrors call — ONE copy of the
# enqueue/stop logic and of the message texts (the classic wrappers died
# in T1b; the texts are still the ONE user-facing copy, rendered by the
# SPA toasts).
# ---------------------------------------------------------------------------

#: User-facing message texts — the JSON mirror emits these strings
#: (pinned in tests/test_ui_retirement_t1mirror_*).
RUN_QUEUED_MSG = "Run queued — the pipeline starts when the worker is free."
RERUN_QUEUED_MSG = "Re-run queued — it resumes from the last completed stage."
# CF-2 (D-CF-2-4, clip-flow simplify 2026-12-18): "Generate transcript"
# becomes a TRANSCRIPT-ONLY run (stop_after="transcribe"): no candidates,
# no clips. The message says exactly that — the UI carries the same copy
# in the button tooltip (D-CF-2-5).
TRANSCRIBE_QUEUED_MSG = (
    "Transcription queued — transcript only; no candidates, no clips. "
    "Auto-clip still runs the full pipeline."
)

#: The ONE stop-after knob value the transcript mirror uses (D-CF-2-4).
TRANSCRIBE_STOP_AFTER = "transcribe"
STOP_REQUESTED_MSG = (
    "Stop requested — the current stage is finishing, then the "
    "pipeline stops. RE-RUN resumes where it left off."
)
STOP_IDLE_MSG = (
    "No pipeline run is in flight — nothing to stop. (A CLI "
    "`clipper run` is stopped with Ctrl-C in its own terminal.)"
)


def submit_run(app: FastAPI, job_id: str, *, retry: bool) -> str:
    """G3 shared half: safe id + unknown-job check + enqueue onto the M12
    RunQueue. Raises ``runsvc.RunUnknownJob`` / ``runsvc.RunBusy`` — the
    uimutate dispatcher maps them to JSON 404/409."""
    clean = _safe_id(job_id)
    conn = Database(app.state.cfg).get_connection()
    try:
        if get_job(conn, clean) is None:
            raise runsvc.RunUnknownJob(f"unknown job {clean!r}")
    finally:
        conn.close()
    app.state.run_queue.enqueue(clean, retry=retry)
    return clean


def submit_transcribe(app: FastAPI, job_id: str) -> str:
    """CF-2 (D-CF-2-4) shared half: "Generate transcript" is a run that
    ENDS after the transcribe stage (no candidates, no clips). Enqueues
    ``retry=False, stop_after="transcribe"`` and returns the ONE message
    copy. Raises ``runsvc.RunUnknownJob`` / ``RunBusy`` — the dispatcher
    maps them to 404/409, identical to the /run mirror. The /run and
    /rerun mirrors deliberately stay knob-free (SU-3 D-SU3-3)."""
    clean = _safe_id(job_id)
    conn = Database(app.state.cfg).get_connection()
    try:
        if get_job(conn, clean) is None:
            raise runsvc.RunUnknownJob(f"unknown job {clean!r}")
    finally:
        conn.close()
    app.state.run_queue.enqueue(
        clean, retry=False, stop_after=TRANSCRIBE_STOP_AFTER
    )
    return clean


def stop_run(app: FastAPI, job_id: str) -> tuple[bool, str]:
    """G4 shared half: unknown-job check + ``RunQueue.request_stop()``.
    Returns ``(stopped, message)`` — the message is the ONE copy the JSON
    mirror renders (an idle stop is an honest no-op, never a fake
    success)."""
    clean = _safe_id(job_id)
    conn = Database(app.state.cfg).get_connection()
    try:
        if get_job(conn, clean) is None:
            raise runsvc.RunUnknownJob(f"unknown job {clean!r}")
    finally:
        conn.close()
    stopped = app.state.run_queue.request_stop()
    return stopped, (STOP_REQUESTED_MSG if stopped else STOP_IDLE_MSG)


def register(app: FastAPI) -> None:
    """T1b: the ONLY surviving route of this lane — /api/shutdown (card
    KEEP list). The classic run/rerun/stop/gate/asr/reselect POSTs died
    here; their /api/ui mirrors + the shared halves below are the
    surface. RunUnknownJob/RunBusy are dispatched JSON-only by
    web/uimutate.py."""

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


