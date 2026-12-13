"""GPU monitor web lane (gpu-roles card W3 — docs/spec/cards/gpu-roles-2026-12-10.md).

UI-RETIREMENT T1b (card ui-retirement-2026-12-12): the classic
``POST /api/gpu/power`` HTMX wrapper is DELETED — the SPA's
``POST /api/ui/gpu/power`` JSON mirror (web/uimutate.py) is the only
power surface; both call the SAME ``apply_power_limit`` shared half
below.

One route, one adapter (``app.state.gpu_adapter`` — real NvidiaSmi in
prod, Fixture in tests; swapped, never imported per-request):

- ``GET  /api/gpu``        — JSON snapshot, ANY signed-in user (S7:
  telemetry is not sensitive). Server-side cache <1 s (S3 DoS).

Security checklist references (card §Security): S1 admin gate per-request
(mirrors), S2 argv-list/no-shell + validated ints, S3 cache, S4 audit,
S5 the JS renders driver strings via textContent only, S6 gate pinned
both ways.
"""

from __future__ import annotations

import json
import time
from collections import deque
from datetime import datetime

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

from clipper import hostmon, occupancy
from clipper.adapters.gpu import GpuError
from clipper.config import Config
from clipper.db import Database
from clipper.gpumon import validate_power_watts
from clipper.web import authsec
from clipper.web.routes import pretty_title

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


# Host telemetry (user ask 2026-12-11 — the "strata monitor" addition):
# CPU/RAM/load ride the SAME cache-miss path as the GPU history (zero extra
# polls, no background task). cpu_pct is a DELTA between consecutive real
# samples — the first poll after boot reports null, never a fake 0.
def _host_state(app: FastAPI) -> dict:
    if not hasattr(app.state, "host_state"):
        app.state.host_state = {"last_totals": None}
    return app.state.host_state


def _host_history(app: FastAPI) -> deque:
    if not hasattr(app.state, "host_hist"):
        app.state.host_hist = deque(maxlen=_HISTORY_MAX)
    return app.state.host_hist


def _host_snapshot(app: FastAPI) -> dict:
    """One host sample (cache-miss path only) → the rendered envelope +
    a history row [ts, cpu_pct, mem_used_mib]."""
    state = _host_state(app)
    raw = hostmon.sample()
    cur = raw.get("stat_totals")
    cpu_pct = hostmon.cpu_percent(state.get("last_totals"), cur)
    state["last_totals"] = cur
    mem = raw.get("mem") or {}
    load = raw.get("load")
    host = {
        "cpu_pct": cpu_pct,
        "load_1": load[0] if load else None,
        "load_5": load[1] if load else None,
        "load_15": load[2] if load else None,
        **{k: mem.get(k) for k in (
            "mem_total_mib", "mem_available_mib", "mem_used_mib",
            "swap_total_mib", "swap_free_mib",
        )},
    }
    _host_history(app).append(
        [round(time.time(), 3), cpu_pct, mem.get("mem_used_mib")]
    )
    app.state.host_last = host
    return host


def _enrich_processes(payload: dict) -> dict:
    """Copy-with-enrichment: every GPU process gains ``user``/``cmdline``
    from /proc (best effort — a vanished/unreadable pid stays an honest
    null) plus the ADDITIVE ``label`` (F4 D-F4-2: a human-readable identity
    derived from the cmdline by the pure ``hostmon.process_label``, falling
    back to the driver name when the cmdline is gone). The cached payload
    is NEVER mutated in place."""
    gpus = []
    for gpu in payload.get("gpus", []):
        procs = []
        for p in gpu.get("processes", []):
            info = hostmon.describe_pid(p.get("pid", -1)) or {}
            cmdline = info.get("cmdline")
            procs.append(
                {
                    **p,
                    "user": info.get("user"),
                    "cmdline": cmdline,
                    "label": hostmon.process_label(cmdline, p.get("name", "")),
                }
            )
        gpus.append({**gpu, "processes": procs})
    return {**payload, "gpus": gpus}


def _snapshot_cached(app: FastAPI) -> dict:
    """Snapshot with a <1 s per-process cache (S3). Raises GpuError."""
    cache = getattr(app.state, "gpu_cache", None)
    now = time.monotonic()
    if cache is not None and now - cache["at"] < _CACHE_TTL_S:
        return cache["payload"]
    payload = app.state.gpu_adapter.snapshot().model_dump()
    app.state.gpu_cache = {"at": now, "payload": payload}
    _record_history(app, payload)
    _host_snapshot(app)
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

    The ``/api/ui/gpu/power`` JSON mirror calls THIS (T1b deleted the
    classic ``/api/gpu/power`` wrapper) — one copy of the S2 order
    (validated ints before ANY subprocess) and the S4 detail audit
    (success AND failure). Raises HTTPException with the real status
    (422 refusal / 503 driver failure); returns (gpu_index, watts)."""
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


def _occupancy_payload(app: FastAPI) -> dict | None:
    """P5d (multigpu card D-P5d-1): the additive ``occupancy`` field on
    the EXISTING /api/gpu envelope — which clipper job/stage holds which
    GPU right now. Computed PER REQUEST OUTSIDE the <1 s driver cache
    (queue/stage state changes faster than telemetry; the reads are a
    few indexed selects + one progress file + flock probes). Collection
    failure yields ``None`` (honest) — never a fake empty, never a 503:
    the telemetry contract stays the driver's. ``title`` is decorated
    here with the route helper's ``pretty_title`` (the core module keeps
    the raw path — no web imports below the web layer)."""
    try:
        cfg: Config = app.state.cfg
        conn = Database(cfg).get_connection()
        try:
            data = occupancy.collect_occupancy(cfg, conn)
        finally:
            conn.close()
        return {
            **data,
            "jobs": [
                {**j, "title": pretty_title(j.get("title")) or ""}
                for j in data.get("jobs", [])
            ],
        }
    except Exception:  # noqa: BLE001 — occupancy is garnish, not the contract
        return None


def register(app: FastAPI) -> None:
    @app.get("/api/gpu", include_in_schema=False)
    async def api_gpu(request: Request) -> JSONResponse:
        # This telemetry endpoint keeps its OWN error contract —
        # {"error": <driver text>} at 503 — because the SPA's #/gpu page
        # renders it inline; driver text only, argv/env never surface (S2).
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
        # 2026-12-11: + host CPU/RAM/load and the /proc-enriched process
        # list (same web-layer rule — models untouched).
        # 2026-12-12 P5d: + additive `occupancy` (pipeline job/stage →
        # GPU attribution; D-P5d-1 — zero new endpoint families).
        return JSONResponse({
            **_enrich_processes(payload),
            "history": {u: list(dq) for u, dq in _history(app).items()},
            "host": dict(getattr(app.state, "host_last", {}) or {}),
            "host_history": list(_host_history(app)),
            "occupancy": _occupancy_payload(app),
        })
