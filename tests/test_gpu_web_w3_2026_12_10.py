"""W3 — GPU web surface: /api/gpu, /gpu page, power control (card S1–S7).

CPU-only: the GPU adapter is ALWAYS the FixtureGpuAdapter (injected via
app.state.gpu_adapter after create_app) — no nvidia-smi, no GPU, no network.
Auth-off tests pin the loopback-dev gate (S6); auth-on tests pin the admin
gate and the CSRF path through the real middleware.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from clipper import auth as auth_mod
from clipper.adapters.gpu import FixtureGpuAdapter
from clipper.config import Config, PathsConfig
from clipper.db import Database
from clipper.web import create_app

GPU_CSV = (
    "0, GPU-aaa, RTX 2080 SUPER, 18, 9, 6904, 8192, 57.55, 250.00, "
    "125.00, 250.00, 44, 34"
)
APPS_CSV = "GPU-aaa, 4242, /usr/bin/strata, 6852"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_WEB_AUTH", raising=False)


def _cfg(tmp_path, auth: bool) -> Config:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    cfg = Config(paths=PathsConfig(data_dir=str(data_dir)))
    cfg.web.auth = auth
    return cfg


def _app_with_fixture(
    tmp_path, auth: bool, fx: FixtureGpuAdapter | None = None
) -> tuple[Config, TestClient, FixtureGpuAdapter]:
    cfg = _cfg(tmp_path, auth)
    app = create_app(cfg)
    fx = fx or FixtureGpuAdapter(gpu_csv=GPU_CSV, apps_csv=APPS_CSV)
    app.state.gpu_adapter = fx
    return cfg, TestClient(app), fx


def _conn(cfg: Config) -> sqlite3.Connection:
    return Database(cfg).get_connection()


def _add_user(cfg: Config, username: str, role: str = "user") -> None:
    conn = _conn(cfg)
    try:
        auth_mod.create_user(conn, username, "correct horse", role=role)
    finally:
        conn.close()


def _login(client: TestClient, username: str = "op") -> None:
    r = client.post(
        "/login",
        data={"username": username, "password": "correct horse", "next": "/"},
        follow_redirects=False,
    )
    assert r.status_code == 303


def _csrf(client: TestClient) -> dict[str, str]:
    return {"X-CSRF-Token": client.cookies.get("clipper_csrf", "")}


# ---------------------------------------------------------------------------
# /api/gpu — any signed-in user (S7 accepted: telemetry is not sensitive)
# ---------------------------------------------------------------------------


def test_api_gpu_snapshot_json(tmp_path):
    _, client, _ = _app_with_fixture(tmp_path, auth=False)
    r = client.get("/api/gpu")
    assert r.status_code == 200
    body = r.json()
    assert body["schema_version"] == 1
    assert len(body["gpus"]) == 1
    assert body["gpus"][0]["name"] == "RTX 2080 SUPER"
    assert body["gpus"][0]["processes"][0]["pid"] == 4242


def test_api_gpu_server_side_cache_under_one_second(tmp_path):
    """S3 DoS: repeated polls within the TTL hit the adapter ONCE."""
    _, client, fx = _app_with_fixture(tmp_path, auth=False)
    calls = {"n": 0}
    inner = fx.snapshot

    def counted():
        calls["n"] += 1
        return inner()

    fx.snapshot = counted
    a = client.get("/api/gpu").json()
    b = client.get("/api/gpu").json()
    assert calls["n"] == 1
    assert a["taken_at"] == b["taken_at"]


def test_api_gpu_driver_error_is_503_with_driver_text(tmp_path):
    fx = FixtureGpuAdapter(snapshot_error="Insufficient Permissions")
    _, client, _ = _app_with_fixture(tmp_path, auth=False, fx=fx)
    r = client.get("/api/gpu")
    assert r.status_code == 503
    assert "Insufficient Permissions" in r.json()["error"]


# ---------------------------------------------------------------------------
# /gpu page + admin gate (S1, S6)
# ---------------------------------------------------------------------------


def test_gpu_page_renders_auth_off(tmp_path):
    """S6: auth off = loopback dev parity — the page is reachable."""
    _, client, _ = _app_with_fixture(tmp_path, auth=False)
    r = client.get("/gpu")
    assert r.status_code == 200
    assert 'id="gpumon"' in r.text
    assert "gpumon.js" in r.text


def test_gpu_page_admin_only_when_auth_on(tmp_path):
    cfg, client, _ = _app_with_fixture(tmp_path, auth=True)
    _add_user(cfg, "op", role="user")
    _add_user(cfg, "root", role="admin")
    _login(client, "op")
    r = client.get("/gpu", follow_redirects=False)
    # U1 contract: HTML navigations get the designed 403 page — real status,
    # never a fake 200 and no GPU surface.
    assert r.status_code == 403
    assert "gpumon" not in r.text
    client2 = TestClient(client.app)
    _login(client2, "root")
    assert client2.get("/gpu").status_code == 200


def test_sidebar_gpu_link_is_admin_only(tmp_path):
    """Cosmetic layer: the GPU nav link only shows for admins (the GATE
    on /gpu is the server-side check above, not this)."""
    cfg, client, _ = _app_with_fixture(tmp_path, auth=True)
    _add_user(cfg, "op", role="user")
    _add_user(cfg, "root", role="admin")
    _login(client, "op")
    assert 'href="/gpu"' not in client.get("/").text
    client2 = TestClient(client.app)
    _login(client2, "root")
    assert 'href="/gpu"' in client2.get("/").text


# ---------------------------------------------------------------------------
# POST /api/gpu/power — admin-only mutation, validated, audited (S2, S4)
# ---------------------------------------------------------------------------


def test_power_post_admin_ok_and_audited(tmp_path):
    cfg, client, fx = _app_with_fixture(tmp_path, auth=False)
    client.get("/api/gpu")  # warm the cache so the envelope is known
    r = client.post("/api/gpu/power", data={"gpu_index": "0", "watts": "220"})
    assert r.status_code == 200
    assert fx.power_calls == [(0, 220)]
    audit = Path(cfg.resolved_data_dir) / "run" / "audit.log"
    lines = [json.loads(x) for x in audit.read_text().splitlines()]
    pw = [x for x in lines if x.get("path") == "/api/gpu/power"]
    assert pw and pw[-1]["status"] == 200
    assert "gpu=0" in pw[-1].get("detail", "") and "220" in pw[-1]["detail"]


def test_power_post_out_of_envelope_rejected_before_adapter(tmp_path):
    """S2/S3: validation happens BEFORE any subprocess — 300 W > 250 max."""
    _, client, fx = _app_with_fixture(tmp_path, auth=False)
    client.get("/api/gpu")
    r = client.post("/api/gpu/power", data={"gpu_index": "0", "watts": "300"})
    assert r.status_code == 422
    assert fx.power_calls == []


def test_power_post_non_admin_denied(tmp_path):
    cfg, client, fx = _app_with_fixture(tmp_path, auth=True)
    _add_user(cfg, "op", role="user")
    _login(client, "op")
    r = client.post(
        "/api/gpu/power", data={"gpu_index": "0", "watts": "220"},
        headers=_csrf(client),
    )
    assert r.status_code in (403,)
    assert fx.power_calls == []


def test_power_post_driver_failure_surfaced_verbatim(tmp_path):
    fx = FixtureGpuAdapter(gpu_csv=GPU_CSV, power_error="Insufficient Permissions")
    _, client, _ = _app_with_fixture(tmp_path, auth=False, fx=fx)
    client.get("/api/gpu")
    r = client.post("/api/gpu/power", data={"gpu_index": "0", "watts": "220"})
    assert r.status_code == 503
    assert "Insufficient Permissions" in r.text


# ---------------------------------------------------------------------------
# S5 XSS pin
# ---------------------------------------------------------------------------


def test_gpumon_js_never_uses_innerhtml():
    js = (
        Path(__file__).resolve().parents[1]
        / "src/clipper/web/static/gpumon.js"
    ).read_text()
    # Real sinks only — the htmx ATTRIBUTE value hx-swap="innerHTML" is
    # declarative (the flash fragment it swaps in is server-escaped), not a
    # place where this file injects driver-sourced HTML.
    assert ".innerHTML" not in js.replace('"innerHTML"', "")
    assert "insertAdjacentHTML" not in js
    assert "outerHTML" not in js
