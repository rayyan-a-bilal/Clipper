"""GPU monitor — PURE parsing + validation (gpu-roles card W2).

No I/O here: the adapter (adapters/gpu.py) captures `nvidia-smi` text and
calls these functions. Unit-tested against REAL captured output (both CSV
shapes, `[N/A]` fields on the P100s) without ever touching a GPU.

Driver query contract (the only shapes parsed):
  --query-gpu=index,uuid,name,utilization.gpu,utilization.memory,
            memory.used,memory.total,power.draw,power.limit,
            power.min_limit,power.max_limit,temperature.gpu,fan.speed
            --format=csv,noheader,nounits
  --query-compute-apps=gpu_uuid,pid,process_name,used_memory
            --format=csv,noheader,nounits
"""

from __future__ import annotations

from clipper.models.gpu import GpuInfo, GpuProcess, GpuSnapshot

# Parser fields, in query order. "opt" fields may be [N/A]/blank.
_GPU_FIELDS = (
    ("index", int),
    ("uuid", str),
    ("name", str),
    ("util_gpu_pct", int),
    ("util_mem_pct", int),
    ("mem_used_mib", float),
    ("mem_total_mib", float),
    ("power_draw_w", float),
    ("power_limit_w", float),
    ("power_min_limit_w", float),
    ("power_max_limit_w", float),
    ("temp_c", float),
    ("fan_pct", float),
)

NA = {"[n/a]", "n/a", "", "not supported", "none"}


def _num(text: str, cast):
    """'[N/A]'/blank → None; otherwise the cast (never raises on driver noise)."""
    t = (text or "").strip()
    if t.lower() in NA:
        return None
    try:
        return cast(float(t)) if cast is not int else int(round(float(t)))
    except ValueError:
        return None


def parse_gpu_rows(csv_text: str) -> list[GpuInfo]:
    """Parse the --query-gpu CSV (noheader) into GpuInfo (no processes)."""
    gpus: list[GpuInfo] = []
    for line in (csv_text or "").splitlines():
        if not line.strip():
            continue
        cells = [c.strip() for c in line.split(",")]
        if len(cells) < len(_GPU_FIELDS):
            continue  # short/garbled line — skip, never guess
        values = {}
        for (field, cast), cell in zip(_GPU_FIELDS, cells, strict=False):
            values[field] = _num(cell, cast) if cast is not str else (cell or None)
        if values.get("uuid") is None:
            continue
        gpus.append(GpuInfo(**values))
    return gpus


def parse_compute_apps(csv_text: str) -> dict[str, list[GpuProcess]]:
    """Parse --query-compute-apps CSV → processes keyed by GPU uuid.

    Process names are driver-supplied text — rendered downstream via
    autoescape/textContent ONLY (security S5), never interpreted.
    """
    by_uuid: dict[str, list[GpuProcess]] = {}
    for line in (csv_text or "").splitlines():
        if not line.strip():
            continue
        cells = [c.strip() for c in line.split(",")]
        if len(cells) < 4:
            continue
        # process_name is a PATH and may itself contain commas — anchor on
        # the stable ends (uuid, pid, used_memory) and join the middle.
        uuid, pid_s, mem_s = cells[0], cells[1], cells[-1]
        name = ",".join(cells[2:-1])
        pid = _num(pid_s, int)
        if not uuid or pid is None:
            continue
        by_uuid.setdefault(uuid, []).append(
            GpuProcess(pid=pid, name=name or "unknown", used_mib=_num(mem_s, float))
        )
    return by_uuid


def assemble_snapshot(
    gpu_csv: str, apps_csv: str, taken_at: str
) -> GpuSnapshot:
    """Combine the two driver outputs into one typed snapshot."""
    gpus = parse_gpu_rows(gpu_csv)
    by_uuid = parse_compute_apps(apps_csv)
    for gpu in gpus:
        gpu.processes = by_uuid.get(gpu.uuid, [])
    return GpuSnapshot(taken_at=taken_at, gpus=gpus)


def validate_power_watts(watts: float, lo: float | None, hi: float | None) -> int:
    """Power-limit input validation (S2/S3 — runs BEFORE any subprocess).

    Integer watts only; must sit inside the driver-reported envelope.
    Raises ValueError with an operator-readable message.
    """
    try:
        w = int(watts)
    except (TypeError, ValueError):
        raise ValueError("power limit must be a whole number of watts") from None
    if w != float(watts) and isinstance(watts, float):
        # 250.5 is not a whole number of watts — refuse rather than round.
        raise ValueError("power limit must be a whole number of watts")
    if lo is not None and w < int(lo):
        raise ValueError(f"power limit {w} W is below the GPU minimum ({int(lo)} W)")
    if hi is not None and w > int(hi):
        raise ValueError(f"power limit {w} W is above the GPU maximum ({int(hi)} W)")
    return w


# ---- P6 (post-deploy 2026-12-10): auto render-worker count ------------------
# PURE — no I/O. The stage probes free VRAM through adapters/gpu.py and asks
# this function how many ffmpeg workers the box can actually strain.

# Measured 2026-12-10 (user, on this box): each NVENC ffmpeg render holds
# ~200-400 MiB of VRAM. 450 is the planning number with headroom.
RENDER_VRAM_MIB_PER_WORKER = 450.0


def auto_render_workers(
    free_vram_mib: float | None,
    cpu_count: int,
    *,
    max_workers: int = 4,
    default: int = 2,
) -> int:
    """How many concurrent render workers the box can strain.

    ``min(VRAM headroom / 450 MiB, cores / 2, max_workers)`` — the cores/2
    term comes from the P3 measurement (two ffmpegs already saturated
    ~300% CPU on this 6-core box). ``free_vram_mib is None`` (driver
    error / [N/A] telemetry) keeps the safe ``default`` — the value P3
    shipped and measured.
    """
    if free_vram_mib is None:
        return default
    vram_workers = int(free_vram_mib // RENDER_VRAM_MIB_PER_WORKER)
    cpu_workers = max(1, cpu_count // 2)
    return max(1, min(vram_workers, cpu_workers, max_workers))
