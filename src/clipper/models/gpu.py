"""GPU monitor contracts (gpu-roles card W2 — docs/spec/cards/gpu-roles-2026-12-10.md).

Typed snapshot of `nvidia-smi` state. schema_version=1 per the models rule;
the web layer serialises these directly to JSON for /api/gpu.

Field discipline: everything the driver can report as `[N/A]` (fan speed on
the P100s, power.draw when idling) is Optional — the parser never invents
zeros for missing telemetry.
"""

from __future__ import annotations

from pydantic import BaseModel


class GpuProcess(BaseModel):
    """One compute context on one GPU (from --query-compute-apps)."""

    schema_version: int = 1
    pid: int
    name: str  # driver-truncated process name; rendered via textContent (S5)
    used_mib: float | None = None  # None when the driver reports [N/A]


class GpuInfo(BaseModel):
    """One physical GPU."""

    schema_version: int = 1
    index: int
    uuid: str
    name: str
    util_gpu_pct: int | None = None
    util_mem_pct: int | None = None
    mem_used_mib: float | None = None
    mem_total_mib: float | None = None
    power_draw_w: float | None = None
    power_limit_w: float | None = None
    power_min_limit_w: float | None = None
    power_max_limit_w: float | None = None
    temp_c: float | None = None
    fan_pct: float | None = None
    processes: list[GpuProcess] = []


class GpuSnapshot(BaseModel):
    """One poll of the whole machine (schema_version=1 per models rule)."""

    schema_version: int = 1
    taken_at: str  # ISO-8601, driver-poll time
    gpus: list[GpuInfo] = []
    error: str | None = None  # driver failure text (never argv/env — S2)
