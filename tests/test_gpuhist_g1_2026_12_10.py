"""G1 — server-side GPU history (docs/spec/cards/downloads-gpuhist-2026-12-10.md).

The client ring buffer was the bug: every refresh/tab-switch restarted the
sparklines from zero. History now lives SERVER-side in web/gpu.py —
per-uuid deque(maxlen=30), appended ONLY when the driver was actually
queried (inside the 1 s cache-miss path — no extra nvidia-smi calls, no
background task), returned in the /api/gpu envelope as
``history: {uuid: [[ts, util, mem, power, temp, fan], ...]}`` oldest-first.
No model/schema change — a web-envelope concern only.
"""

import pytest
from fastapi.testclient import TestClient

from clipper.adapters.gpu import FixtureGpuAdapter
from clipper.config import Config, PathsConfig
from clipper.web import create_app
from clipper.web import gpu as gpu_lane

# the REAL captured 3-GPU CSV (same as the W2 core tests) — two P100s with
# [N/A] fan, so the null-preservation pin has real data to bite on.
GPU_CSV = (
    "0, GPU-ea40700f-ccac-9af3-7dca-8c4e9bff7ba1, NVIDIA GeForce RTX 2080 SUPER, "
    "18, 9, 6904, 8192, 57.55, 250.00, 125.00, 250.00, 44, 34\n"
    "1, GPU-daf1f98e-b5f5-d9c5-d77b-c7c1ab95d333, Tesla P100-PCIE-16GB, "
    "69, 18, 15597, 16384, 47.17, 250.00, 125.00, 250.00, 43, [N/A]\n"
    "2, GPU-f09eaa4c-309f-d155-70d7-99750ab02f36, Tesla P100-PCIE-16GB, "
    "13, 3, 6355, 16384, 35.76, 250.00, 125.00, 250.00, 34, [N/A]"
)
APPS_CSV = "GPU-ea40700f-ccac-9af3-7dca-8c4e9bff7ba1, 509425, /usr/bin/strata, 6852"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_WEB_AUTH", raising=False)


@pytest.fixture
def client(tmp_path):
    data = tmp_path / "data"
    data.mkdir(parents=True, exist_ok=True)
    cfg = Config(paths=PathsConfig(data_dir=str(data)))
    cfg.web.auth = False
    app = create_app(cfg)
    app.state.gpu_adapter = FixtureGpuAdapter(gpu_csv=GPU_CSV, apps_csv=APPS_CSV)
    return TestClient(app)


def _refresh(client):
    """Force a real driver read (bypass the 1 s cache) and fetch."""
    client.app.state.gpu_cache = None
    return client.get("/api/gpu")


def test_history_present_in_envelope(client):
    body = _refresh(client).json()
    assert "history" in body
    uuids = [g["uuid"] for g in body["gpus"]]
    assert set(body["history"]) == set(uuids)
    for _uuid, samples in body["history"].items():
        assert len(samples) == 1  # one driver read so far
        ts, util, mem, power, temp, fan = samples[0]
        assert isinstance(ts, float)


def test_history_survives_across_requests(client):
    first = _refresh(client).json()["history"]
    uuid = next(iter(first))
    # a CACHED read does not append (no extra driver calls — card G1)
    cached = client.get("/api/gpu").json()
    assert len(cached["history"][uuid]) == len(first[uuid])
    # after a real read, the PREVIOUS sample is still there
    second = _refresh(client).json()["history"][uuid]
    assert len(second) == len(first[uuid]) + 1
    assert second[-2] == first[uuid][0]  # oldest-first, append-only


def test_history_bounded_at_30(client):
    for _ in range(35):
        _refresh(client)
    body = client.get("/api/gpu").json()
    for _uuid, samples in body["history"].items():
        assert len(samples) == gpu_lane._HISTORY_MAX == 30


def test_per_uuid_isolation_and_null_fan_preserved(client):
    _refresh(client)
    body = client.get("/api/gpu").json()
    hist = body["history"]
    assert len(hist) == len(body["gpus"])  # fixture: 3 GPUs, 3 deques
    p100 = next(
        g["uuid"] for g in body["gpus"] if g.get("fan_pct") is None
    )
    assert hist[p100][-1][5] is None  # [N/A] fan stays null — never 0


# ---------------------------------------------------------------------------
# G2 pins — the client is stateless (history comes from the envelope)
# ---------------------------------------------------------------------------


def test_gpumon_js_consumes_server_history_and_has_no_client_ring():
    from pathlib import Path

    js = (
        Path(__file__).resolve().parents[1]
        / "src/clipper/web/static/gpumon.js"
    ).read_text()
    # the client-side ring buffer is GONE (that was the refresh-reset bug)
    assert "ring.push" not in js
    assert "var RING" not in js
    # server history is consumed and swapped in before render
    assert "res.body.history" in js
    assert "SAMPLE_IDX" in js
    # nulls still never plot a fake zero
    assert "continue" in js


def test_gpu_page_states_the_history_window(tmp_path):
    data = tmp_path / "data"
    data.mkdir(parents=True, exist_ok=True)
    cfg = Config(paths=PathsConfig(data_dir=str(data)))
    cfg.web.auth = False
    app = create_app(cfg)
    app.state.gpu_adapter = FixtureGpuAdapter(gpu_csv=GPU_CSV, apps_csv=APPS_CSV)
    c = TestClient(app)
    assert "last 30 samples" in c.get("/gpu").text


def test_driver_error_keeps_history_intact(client):
    _refresh(client)
    before = client.get("/api/gpu").json()["history"]
    client.app.state.gpu_adapter.snapshot_error = "boom"  # fixture raises GpuError
    client.app.state.gpu_cache = None  # expire the 1s cache so the read happens
    r = client.get("/api/gpu")
    assert r.status_code == 503
    assert "history" not in r.json()  # error contract unchanged
    client.app.state.gpu_adapter.snapshot_error = None
    after = _refresh(client).json()["history"]
    uuid = next(iter(before))
    assert len(after[uuid]) == len(before[uuid]) + 1  # nothing lost
