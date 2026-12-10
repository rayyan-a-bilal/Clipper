"""GPU adapter (gpu-roles card W2) — the ONLY nvidia-smi I/O in the codebase.

Security (card S2): subprocess with an argv LIST, shell=False, always. The
only user-influenced value that reaches argv is a VALIDATED integer GPU
index and VALIDATED integer watts (gpumon.validate_power_watts runs first).
Driver failure text is surfaced verbatim (it is operator-useful: "Insufficient
Permissions") but argv/env never are.

Every adapter gets a CPU-only fixture (project rule): FixtureGpuAdapter is
scripted with canned driver output — the whole web lane tests without a GPU.
"""

from __future__ import annotations

import subprocess
from datetime import UTC, datetime

from clipper.gpumon import assemble_snapshot, validate_power_watts
from clipper.models.gpu import GpuSnapshot

QUERY_GPU_FIELDS = (
    "index,uuid,name,utilization.gpu,utilization.memory,memory.used,"
    "memory.total,power.draw,power.limit,power.min_limit,power.max_limit,"
    "temperature.gpu,fan.speed"
)
QUERY_APPS_FIELDS = "gpu_uuid,pid,process_name,used_memory"
_TIMEOUT_S = 5.0


class GpuError(RuntimeError):
    """Clean driver failure — message is the driver's own text, never argv."""


class NvidiaSmiGpuAdapter:
    """Real `nvidia-smi` (subprocess; argv list, shell=False — S2)."""

    def __init__(self, binary: str = "nvidia-smi", timeout_s: float = _TIMEOUT_S):
        self._bin = binary
        self._timeout = timeout_s

    def _run(self, *args: str) -> str:
        try:
            proc = subprocess.run(  # noqa: S603 — argv list, no shell
                [self._bin, *args],
                capture_output=True,
                text=True,
                timeout=self._timeout,
                check=False,
            )
        except FileNotFoundError:
            raise GpuError("nvidia-smi not found on this host") from None
        except subprocess.TimeoutExpired:
            raise GpuError("nvidia-smi timed out") from None
        if proc.returncode != 0:
            # Driver text only (e.g. "Insufficient Permissions"); stderr may
            # echo the argv — strip to the last informative line, drop any
            # line containing the binary path.
            lines = [
                ln.strip()
                for ln in (proc.stderr or proc.stdout or "").splitlines()
                if ln.strip() and self._bin not in ln
            ]
            fallback = f"nvidia-smi exited {proc.returncode}"
            raise GpuError(lines[-1] if lines else fallback)
        return proc.stdout

    def snapshot(self) -> GpuSnapshot:
        gpu_csv = self._run(
            f"--query-gpu={QUERY_GPU_FIELDS}", "--format=csv,noheader,nounits"
        )
        try:
            apps_csv = self._run(
                f"--query-compute-apps={QUERY_APPS_FIELDS}",
                "--format=csv,noheader,nounits",
            )
        except GpuError:
            # Some drivers/containers refuse compute-apps queries — GPU stats
            # without the process list still beats no telemetry at all.
            apps_csv = ""
        return assemble_snapshot(
            gpu_csv, apps_csv, datetime.now(UTC).isoformat(timespec="seconds")
        )

    def set_power_limit(self, index: int, watts: float) -> None:
        # Index/watts reach this method ALREADY validated by the web layer
        # (validate_power_watts against the driver envelope); re-cast here so
        # no non-int can ever be formatted into argv.
        idx = int(index)
        w = validate_power_watts(watts, None, None)
        self._run("-i", str(idx), "-pl", str(w))


class FixtureGpuAdapter:
    """CPU-only fixture (project rule). Canned driver CSV + scripted outcomes."""

    def __init__(
        self,
        gpu_csv: str = "",
        apps_csv: str = "",
        snapshot_error: str | None = None,
        power_error: str | None = None,
    ):
        self.gpu_csv = gpu_csv
        self.apps_csv = apps_csv
        self.snapshot_error = snapshot_error
        self.power_error = power_error
        self.power_calls: list[tuple[int, int]] = []

    def snapshot(self) -> GpuSnapshot:
        if self.snapshot_error:
            raise GpuError(self.snapshot_error)
        return assemble_snapshot(
            self.gpu_csv, self.apps_csv, datetime.now(UTC).isoformat(timespec="seconds")
        )

    def set_power_limit(self, index: int, watts: float) -> None:
        idx = int(index)
        w = validate_power_watts(watts, None, None)
        if self.power_error:
            raise GpuError(self.power_error)
        self.power_calls.append((idx, w))
