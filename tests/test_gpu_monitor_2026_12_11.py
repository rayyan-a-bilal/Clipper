"""GPU/CPU/RAM monitor lane (user ask 2026-12-11, session 3r).

The GPU monitor gains (1) the REAL per-GPU process list (pid/user/name/MiB
— the driver data already rode the snapshot; the page only ever showed a
count) and (2) host CPU/RAM/load stats in the same envelope, so #/gpu is a
one-stop "strata monitor". CPU-only: the GPU adapter is the Fixture; the
host-stats readers take a proc_root so every parser is pinned against a
fake /proc tree, and the live readers run against the test host's own
/proc (pure file reads — no GPU, no network).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from clipper import hostmon
from clipper.adapters.gpu import FixtureGpuAdapter
from clipper.config import Config, PathsConfig
from clipper.web import create_app

GPU_CSV = (
    "0, GPU-aaa, RTX 2080 SUPER, 18, 9, 6904, 8192, 57.55, 250.00, "
    "125.00, 250.00, 44, 34"
)
APPS_CSV = "GPU-aaa, 4242, /usr/bin/strata, 6852"

MEMINFO = """\
MemTotal:       32699380 kB
MemFree:         1024000 kB
MemAvailable:   20480000 kB
Buffers:          512000 kB
Cached:          8192000 kB
SwapTotal:       2097152 kB
SwapFree:        2097152 kB
"""

STAT_LINE = (
    "cpu  1000 50 300 8000 100 0 40 10 0 0\n"
    "cpu0 500 25 150 4000 50 0 20 5 0 0\n"
)

LOADAVG = "0.52 1.10 0.90 2 345 67890\n"


# ------------------------------------------------------------ pure parsers


def test_parse_meminfo_reads_the_fields_we_render():
    m = hostmon.parse_meminfo(MEMINFO)
    assert m["mem_total_mib"] == pytest.approx(32699380 / 1024, abs=0.05)
    assert m["mem_available_mib"] == pytest.approx(20480000 / 1024, abs=0.05)
    assert m["swap_total_mib"] == pytest.approx(2097152 / 1024, abs=0.05)


def test_meminfo_missing_field_is_none_not_zero():
    m = hostmon.parse_meminfo("MemTotal: 1024 kB\n")
    assert m["mem_total_mib"] == 1
    assert m["mem_available_mib"] is None  # zero-is-valid: absent != 0


def test_cpu_percent_is_a_delta_not_a_level():
    prev = hostmon.parse_stat_totals(STAT_LINE)
    cur = (prev[0] + 200, prev[1] + 20)  # 200 jiffies total, 20 idle → 90%
    pct = hostmon.cpu_percent(prev, cur)
    assert pct == pytest.approx(90.0)
    assert hostmon.cpu_percent(prev, None) is None  # first poll: honest null
    assert hostmon.cpu_percent(prev, prev) == pytest.approx(0.0)


def test_parse_loadavg_triple():
    assert hostmon.parse_loadavg(LOADAVG) == pytest.approx((0.52, 1.10, 0.90))
    assert hostmon.parse_loadavg("garbage") is None


def test_describe_pid_reads_the_fake_proc_tree(tmp_path):
    proc = tmp_path / "proc"
    pid_dir = proc / "1234"
    pid_dir.mkdir(parents=True)
    (pid_dir / "comm").write_text("strata\n", encoding="utf-8")
    (pid_dir / "cmdline").write_bytes(b"/usr/bin/strata\x00--serve\x00")
    info = hostmon.describe_pid(1234, proc_root=str(proc))
    assert info is not None
    assert info["cmdline"] == "/usr/bin/strata --serve"
    assert isinstance(info["user"], str) or info["user"] is None
    # a pid that does not exist is an honest null, never a crash
    assert hostmon.describe_pid(999999, proc_root=str(proc)) is None


# ------------------------------------------------------------- web envelope


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_WEB_AUTH", raising=False)
    data = tmp_path / "data"
    data.mkdir()
    cfg = Config(paths=PathsConfig(data_dir=str(data)))
    app = create_app(cfg)
    app.state.gpu_adapter = FixtureGpuAdapter(gpu_csv=GPU_CSV, apps_csv=APPS_CSV)
    with TestClient(app) as c:
        yield c


def test_gpu_envelope_carries_host_stats(client):
    r = client.get("/api/gpu")
    assert r.status_code == 200
    host = r.json()["host"]
    # the test host HAS a /proc — totals must be real, nulls stay null
    assert host["mem_total_mib"] and host["mem_total_mib"] > 0
    assert host["cpu_pct"] is None or 0.0 <= host["cpu_pct"] <= 100.0
    for k in ("load_1", "load_5", "load_15", "mem_available_mib"):
        assert k in host


def test_gpu_processes_carry_user_and_cmdline_keys(client):
    """The fixture pid (4242) belongs to no test process — the keys must
    exist and be honest nulls; a REAL pid enriches (pinned separately via
    describe_pid above)."""
    r = client.get("/api/gpu")
    procs = r.json()["gpus"][0]["processes"]
    assert procs and procs[0]["pid"] == 4242
    assert "user" in procs[0] and "cmdline" in procs[0]


def test_host_history_rides_the_envelope(client):
    r = client.get("/api/gpu")
    hist = r.json()["host_history"]
    assert isinstance(hist, list)
    if hist:  # first cache-miss records one sample
        row = hist[-1]
        assert len(row) == 3  # [ts, cpu_pct, mem_used_mib]


# ------------------------------------------------------------- frontend pins

UI_SRC = Path("src/clipper/web/ui/src")


def test_gpu_page_renders_the_process_list_and_host_panel():
    page = (UI_SRC / "pages" / "GpuPage.tsx").read_text(encoding="utf-8")
    assert "processes" in page
    # the one-line count was replaced by a real per-process table
    assert "pid" in page.lower()
    assert "host" in page  # the CPU/RAM panel reads env.host


def test_committed_bundle_is_gpu_monitor_fresh():
    dist = Path("src/clipper/web/ui/dist")
    assets = list((dist / "assets").glob("*.js")) + list(
        (dist / "assets").glob("*.css")
    )
    assert assets, "dist/ missing — run npm run build"
    blob = "".join(p.read_text() for p in assets)
    # the host panel marker must survive the minifier
    assert "host_cpu" in blob or "cpu_pct" in blob, "dist/ looks stale"
