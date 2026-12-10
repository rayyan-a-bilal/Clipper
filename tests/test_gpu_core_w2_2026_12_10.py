"""W2 — GPU core: pure parser + adapter vs REAL captured nvidia-smi output.

The fixtures below are verbatim `nvidia-smi --format=csv,noheader,nounits`
captures from the 3-GPU dev box (2026-12-10), INCLUDING the awkward bits:
`[N/A]` fan speed on the P100s and a comma-containing process PATH.
CPU-only; nothing here touches a GPU (project testing rule).
"""

from __future__ import annotations

import subprocess

import pytest

from clipper.adapters.gpu import (
    QUERY_APPS_FIELDS,
    QUERY_GPU_FIELDS,
    FixtureGpuAdapter,
    GpuError,
    NvidiaSmiGpuAdapter,
)
from clipper.gpumon import (
    assemble_snapshot,
    parse_compute_apps,
    parse_gpu_rows,
    validate_power_watts,
)
from clipper.models.gpu import GpuSnapshot

GPU_CSV = (
    "0, GPU-ea40700f-ccac-9af3-7dca-8c4e9bff7ba1, NVIDIA GeForce RTX 2080 SUPER, "
    "18, 9, 6904, 8192, 57.55, 250.00, 125.00, 250.00, 44, 34\n"
    "1, GPU-daf1f98e-b5f5-d9c5-d77b-c7c1ab95d333, Tesla P100-PCIE-16GB, "
    "69, 18, 15597, 16384, 47.17, 250.00, 125.00, 250.00, 43, [N/A]\n"
    "2, GPU-f09eaa4c-309f-d155-70d7-99750ab02f36, Tesla P100-PCIE-16GB, "
    "13, 3, 6355, 16384, 35.76, 250.00, 125.00, 250.00, 34, [N/A]"
)
APPS_CSV = (
    "GPU-ea40700f-ccac-9af3-7dca-8c4e9bff7ba1, 509425, "
    "/home/rbilal/.local/share/strata/components/shapes/q4_lite/engine/"
    "0.1.77-linux-x86_64-cuda-cuda12/strata, 6852\n"
    "GPU-daf1f98e-b5f5-d9c5-d77b-c7c1ab95d333, 509425, "
    "/home/rbilal/.local/share/strata/components/shapes/q4_lite/engine/"
    "0.1.77-linux-x86_64-cuda-cuda12/strata, 15546"
)


def test_parse_real_gpu_rows():
    gpus = parse_gpu_rows(GPU_CSV)
    assert len(gpus) == 3
    g0 = gpus[0]
    assert g0.index == 0
    assert g0.name == "NVIDIA GeForce RTX 2080 SUPER"
    assert g0.util_gpu_pct == 18
    assert g0.mem_used_mib == 6904.0
    assert g0.power_draw_w == 57.55
    assert g0.temp_c == 44
    assert g0.fan_pct == 34


def test_na_fields_parse_to_none_not_zero():
    gpus = {g.index: g for g in parse_gpu_rows(GPU_CSV)}
    # The P100 fan speed is [N/A] — must be None (missing), never a fake 0.
    assert gpus[1].fan_pct is None
    assert gpus[2].fan_pct is None


def test_parse_compute_apps_joins_comma_paths():
    by_uuid = parse_compute_apps(APPS_CSV)
    procs = by_uuid["GPU-ea40700f-ccac-9af3-7dca-8c4e9bff7ba1"]
    assert len(procs) == 1
    assert procs[0].pid == 509425
    assert procs[0].name.endswith("strata")
    assert "/" in procs[0].name  # full path preserved, commas inside names safe
    assert procs[0].used_mib == 6852.0


def test_assemble_snapshot_attaches_processes_by_uuid():
    snap = assemble_snapshot(GPU_CSV, APPS_CSV, "2026-12-10T10:00:00+00:00")
    assert isinstance(snap, GpuSnapshot)
    by_index = {g.index: g for g in snap.gpus}
    assert len(by_index[0].processes) == 1
    assert by_index[2].processes == []  # uuid absent from apps output
    assert snap.error is None


def test_garbage_lines_are_skipped_never_guessed():
    junk = "not,a,valid,row\n\n0, GPU-x, Name, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10\n"
    gpus = parse_gpu_rows(junk)
    assert len(gpus) == 1  # only the well-formed row survives
    assert parse_compute_apps(",,,\nGPU-x, abc, name, 1\n") == {}


def test_validate_power_watts_envelope():
    assert validate_power_watts(250, 125, 250) == 250
    assert validate_power_watts(125, 125, 250) == 125
    with pytest.raises(ValueError, match="whole number"):
        validate_power_watts(250.5, 125, 250)
    with pytest.raises(ValueError, match="below"):
        validate_power_watts(100, 125, 250)
    with pytest.raises(ValueError, match="above"):
        validate_power_watts(300, 125, 250)
    with pytest.raises(ValueError):
        validate_power_watts("lots", 125, 250)


def test_fixture_adapter_snapshot_and_power():
    fx = FixtureGpuAdapter(gpu_csv=GPU_CSV, apps_csv=APPS_CSV)
    snap = fx.snapshot()
    assert len(snap.gpus) == 3
    fx.set_power_limit(0, 220)
    assert fx.power_calls == [(0, 220)]


def test_fixture_adapter_scripted_errors():
    fx = FixtureGpuAdapter(snapshot_error="Insufficient Permissions")
    with pytest.raises(GpuError, match="Insufficient"):
        fx.snapshot()
    fx2 = FixtureGpuAdapter(power_error="Insufficient Permissions")
    with pytest.raises(GpuError):
        fx2.set_power_limit(0, 200)


def test_real_adapter_uses_argv_list_no_shell(monkeypatch):
    """S2 pin: subprocess.run receives an argv LIST and shell is never True."""
    calls = {}

    def fake_run(argv, **kwargs):
        calls["argv"] = argv
        calls["kwargs"] = kwargs
        return subprocess.CompletedProcess(argv, 0, stdout=GPU_CSV + "\n", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)
    ad = NvidiaSmiGpuAdapter(binary="nvidia-smi")
    snap = ad.snapshot()
    assert isinstance(calls["argv"], list)
    assert calls["argv"][0] == "nvidia-smi"
    assert calls["kwargs"].get("shell") is not True
    assert len(snap.gpus) == 3


def test_query_field_constants_match_driver_contract():
    # The pinned query IS the parser contract — both sides must agree.
    assert QUERY_GPU_FIELDS == (
        "index,uuid,name,utilization.gpu,utilization.memory,memory.used,"
        "memory.total,power.draw,power.limit,power.min_limit,power.max_limit,"
        "temperature.gpu,fan.speed"
    )
    assert QUERY_APPS_FIELDS == "gpu_uuid,pid,process_name,used_memory"
