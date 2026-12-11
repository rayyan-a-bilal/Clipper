"""GPU monitor web lane (gpu-roles card W3 — docs/spec/cards/gpu-roles-2026-12-10.md).

Three routes, one adapter (``app.state.gpu_adapter`` — real NvidiaSmi in
prod, Fixture in tests; swapped, never imported per-request):

- ``GET  /api/gpu``        — JSON snapshot, ANY signed-in user (S7:
  telemetry is not sensitive). Server-side cache <1 s (S3 DoS).
- ``GET  /gpu``            — admin-only page (403 designed page otherwise;
  the gate is authsec.is_admin, hiding nav is cosmetic).
- ``POST /api/gpu/power``  — admin-only power-limit mutation. Validation
  (whole watts, inside the driver-reported envelope) runs BEFORE any
  subprocess (S2); success AND failure are audit-logged with detail (S4).

Security checklist references (card §Security): S1 admin gate per-request,
S2 argv-list/no-shell + validated ints, S3 cache, S4 audit, S5 the JS
renders driver strings via textContent only, S6 gate pinned both ways.
"""

from __future__ import annotations

import json
import time
from collections import deque
from datetime import datetime

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse

from clipper.adapters.gpu import GpuError
from clipper.gpumon import validate_power_watts
from clipper.web import authsec

__all__ = ["register"]

_CACHE_TTL_S = 1.0  # S3: driver polls cost real time — never per-request

# G1 (downloads-gpuhist card): SERVER-side sparkline history. The old
# client-side ring buffer reset on every refresh/tab-switch — the user
# reported charts "restarting". History now lives here: per-uuid
# deque(maxlen=30) of [ts, util, mem_used, power_draw, temp, fan],
# appended ONLY when the driver was actually queried (the cache-miss path
# below — zero extra nvidia-smi calls, no background task).
# Semantics: "last 30 OBSERVED samples", not wall-clock — gaps while no
# one polls are accepted; history dies with the process, by design.
_HISTORY_MAX = 30


def _history(app: FastAPI) -> dict:
    if not hasattr(app.state, "gpu_history"):
        app.state.gpu_history = {}
    return app.state.gpu_history


def _record_history(app: FastAPI, payload: dict) -> None:
    """Append one sample per GPU — called ONLY right after a real driver
    read, so cache hits never duplicate samples."""
    hist = _history(app)
    for gpu in payload.get("gpus", []):
        dq = hist.setdefault(gpu["uuid"], deque(maxlen=_HISTORY_MAX))
        dq.append([
            round(time.time(), 3),
            gpu.get("util_gpu_pct"), gpu.get("mem_used_mib"),
            gpu.get("power_draw_w"), gpu.get("temp_c"), gpu.get("fan_pct"),
        ])


def _snapshot_cached(app: FastAPI) -> dict:
    """Snapshot with a <1 s per-process cache (S3). Raises GpuError."""
    cache = getattr(app.state, "gpu_cache", None)
    now = time.monotonic()
    if cache is not None and now - cache["at"] < _CACHE_TTL_S:
        return cache["payload"]
    payload = app.state.gpu_adapter.snapshot().model_dump()
    app.state.gpu_cache = {"at": now, "payload": payload}
    _record_history(app, payload)
    return payload


def _detail_audit(app: FastAPI, user: str | None, status: int, detail: str) -> None:
    """S4: the middleware audits method/path/status; the power lane ALSO
    records the operand (gpu index + watts + outcome) in the same JSONL —
    never a form body, just the validated numbers."""
    try:
        p = authsec._audit_path(app.state.cfg)
        p.parent.mkdir(parents=True, exist_ok=True)
        entry = {
            "ts": datetime.now().isoformat(),
            "user": user or "-",
            "method": "POST",
            "path": "/api/gpu/power",
            "status": status,
            "detail": detail,
        }
        with p.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry) + "\n")
    except OSError:
        pass


def _envelope(app: FastAPI, gpu_index: int) -> tuple[float | None, float | None]:
    """Driver-reported (min, max) watts for one GPU — (None, None) when the
    driver didn't report an envelope (validation still enforces whole watts)."""
    try:
        payload = _snapshot_cached(app)
    except GpuError:
        return (None, None)
    for gpu in payload.get("gpus", []):
        if gpu.get("index") == gpu_index:
            return gpu.get("power_min_limit_w"), gpu.get("power_max_limit_w")
    return (None, None)


def apply_power_limit(
    app: FastAPI, raw_index: str, raw_watts: str, user: str | None
) -> tuple[int, float]:
    """The shared rule half (card R4): parse → validate → apply → audit.

    Both the classic ``/api/gpu/power`` route and the ``/api/ui/gpu/power``
    JSON mirror call THIS — one copy of the S2 order (validated ints
    before ANY subprocess) and the S4 detail audit (success AND failure).
    Raises HTTPException with the real status (422 refusal / 503 driver
    failure); returns (gpu_index, watts) on success."""
    try:
        gpu_index = int(raw_index)
    except ValueError:
        _detail_audit(app, user, 422, f"gpu={raw_index!r} watts={raw_watts!r}")
        raise HTTPException(422, "unknown GPU") from None
    try:
        lo, hi = _envelope(app, gpu_index)
        watts = validate_power_watts(raw_watts, lo, hi)
    except ValueError as exc:
        _detail_audit(app, user, 422, f"gpu={gpu_index} refused: {exc}")
        raise HTTPException(422, str(exc)) from None
    try:
        app.state.gpu_adapter.set_power_limit(gpu_index, watts)
    except GpuError as exc:
        # S4: failures are audited too, with the driver's own text.
        _detail_audit(
            app, user, 503, f"gpu={gpu_index} watts={watts} failed: {exc}"
        )
        raise HTTPException(503, str(exc)) from None
    _detail_audit(app, user, 200, f"gpu={gpu_index} watts={watts} ok")
    return gpu_index, watts


def register(app: FastAPI) -> None:
    @app.get("/api/gpu", include_in_schema=False)
    async def api_gpu(request: Request) -> JSONResponse:
        # This telemetry endpoint keeps its OWN error contract —
        # {"error": <driver text>} at 503 — because gpumon.js renders it
        # inline; driver text only, argv/env never surface (S2).
        try:
            payload = _snapshot_cached(app)
        except (GpuError, OSError) as exc:
            text = (
                str(exc)
                if isinstance(exc, GpuError)
                else "nvidia-smi not available on this host"
            )
            return JSONResponse({"error": text}, status_code=503)
        # G1: history rides the envelope (web-layer concern — the models and
        # schema_version are untouched). Copied, never mutated in place.
        return JSONResponse({
            **payload,
            "history": {u: list(dq) for u, dq in _history(app).items()},
        })

    @app.get("/gpu", response_class=HTMLResponse, include_in_schema=False)
    async def gpu_page(request: Request) -> HTMLResponse:
        if not authsec.is_admin(app, request):
            authsec._audit(
                app.state.cfg,
                authsec.current_username(request),
                "GET",
                "/gpu",
                403,
            )
            # U1 contract: designed 403 page for HTML, flash for htmx.
            raise HTTPException(403, "Admin only")
        return app.state.templates.TemplateResponse(
            request=request, name="gpu.html", context={"active": "gpu"}
        )

    @app.post("/api/gpu/power", include_in_schema=False)
    async def gpu_power(request: Request) -> HTMLResponse:
        if not authsec.is_admin(app, request):
            authsec._audit(
                app.state.cfg,
                authsec.current_username(request),
                "POST",
                "/api/gpu/power",
                403,
            )
            raise HTTPException(403, "Admin only")

        form = await request.form()
        user = authsec.current_username(request)
        # S2: the shared half parses to ints and validates BEFORE any
        # subprocess — nothing user-supplied reaches argv.
        gpu_index, watts = apply_power_limit(
            app, str(form.get("gpu_index", "")), str(form.get("watts", "")), user
        )
        msg = f"power limit set — GPU {gpu_index} → {watts} W"
        return HTMLResponse(
            f'<p class="flash-ok">{msg}</p>', headers={"HX-Retarget": "#flash"}
        )
