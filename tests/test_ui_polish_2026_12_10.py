"""UI polish 2026-12-10 — user-reported overlap fixes + data-meaningfulness.

Pins for the three fixes shipped after gpu-roles W1–W4 went live:

1. Sidebar identity chip overflowed the ≤1100px icon rail (name + role pill
   didn't fit in 64px and collided with the system-status rows — "admin
   overlapping free | idle"). The chip now collapses to a monogram in rail
   and phone modes; desktop keeps name + pill.
2. GPU process table: the path cell used `max-width: 1px` ellipsis inside an
   auto-layout table, which did NOT clamp — long driver paths overflowed the
   mem column. Fixed with `table-layout: fixed` + explicit column widths.
3. Data meaningfulness: GPU cards show human-scale memory (GiB not raw MiB),
   a fan row (n/a when the driver says [N/A]), and the power form carries the
   driver's own allowed envelope; the users table marks the signed-in admin.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from clipper import auth as auth_mod
from clipper.adapters.gpu import FixtureGpuAdapter
from clipper.config import Config, PathsConfig
from clipper.db import Database
from clipper.web import create_app

STATIC = Path(__file__).resolve().parents[1] / "src" / "clipper" / "web" / "static"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_WEB_AUTH", raising=False)


def _app(tmp_path, auth: bool) -> tuple[Config, TestClient]:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    cfg = Config(paths=PathsConfig(data_dir=str(data_dir)))
    cfg.web.auth = auth
    app = create_app(cfg)
    app.state.gpu_adapter = FixtureGpuAdapter()
    return cfg, TestClient(app)


def _conn(cfg: Config) -> sqlite3.Connection:
    return Database(cfg).get_connection()


def _add(cfg: Config, username: str, role: str = "user", pw: str = "correct horse"):
    conn = _conn(cfg)
    try:
        auth_mod.create_user(conn, username, pw, role=role)
    finally:
        conn.close()


def _login(client: TestClient, username: str, pw: str = "correct horse") -> None:
    r = client.post(
        "/login", data={"username": username, "password": pw, "next": "/"},
        follow_redirects=False,
    )
    assert r.status_code == 303


# ---------------------------------------------------------------------------
# P1 — sidebar identity chip: monogram collapse for rail/phone
# ---------------------------------------------------------------------------


def test_identity_chip_carries_monogram_and_role_class(tmp_path):
    cfg, client = _app(tmp_path, auth=True)
    _add(cfg, "rbilal", role="admin")
    _login(client, "rbilal")
    html = client.get("/").text
    assert 'class="sbuser admin"' in html
    assert '<span class="sbmono" aria-hidden="true">R</span>' in html
    # desktop name + pill still present
    assert "sburule admin" in html
    assert ">rbilal</span>" in html


def test_identity_chip_monogram_hidden_on_desktop_shown_in_rail():
    css = (STATIC / "app.css").read_text()
    # desktop: monogram hidden
    assert ".sbmono {\n  display: none;" in css
    # rail (≤1100px): monogram shown, name + pill hidden (the overflow fix)
    assert ".sbuname, .sburule { display: none; }" in css
    assert ".sbmono { display: inline-flex; }" in css
    # phone strip: same collapse
    assert 'html[data-view="phone"] .sburule { display: none; }' in css


# ---------------------------------------------------------------------------
# P2 — GPU cards: meaningful data + the process-path clamp
# ---------------------------------------------------------------------------


def test_gpu_procs_table_uses_fixed_layout():
    css = (STATIC / "app.css").read_text()
    assert "table-layout: fixed;" in css
    # the broken 1px hack is gone
    assert "max-width: 1px;" not in css


def test_gpumon_renders_human_scale_and_fan_and_envelope():
    js = (STATIC / "gpumon.js").read_text()
    # GiB formatting helper exists and is used for process memory
    assert "function gib(" in js
    assert "td3.textContent = gib(p.used_mib)" in js
    # fan row (n/a when the driver reports [N/A])
    assert 'metricRow(card, "fan", "fan");' in js
    assert '"n/a" : gpu.fan_pct + "%"' in js
    # the driver's own envelope is surfaced next to the watts input
    assert "allowed " in js and "gpu-envelope" in js
    # compact mem string keeps the 320px minimum card width safe
    assert '"/" +' in js and "GiB" in js


# ---------------------------------------------------------------------------
# P3 — users table: self-marking + contract intact
# ---------------------------------------------------------------------------


def test_users_table_marks_current_user(tmp_path):
    cfg, client = _app(tmp_path, auth=True)
    _add(cfg, "boss", role="admin")
    _add(cfg, "peer")
    _login(client, "boss")
    html = client.get("/users").text
    assert "boss <span class=\"dim\" title=\"this is you\">· you</span>" in html
    # the peer row is NOT marked
    assert html.count("· you") == 1


def test_role_option_names_unchanged(tmp_path):
    # NAMES are the API — labels may gain explanation, values may not move.
    cfg, client = _app(tmp_path, auth=True)
    _add(cfg, "boss", role="admin")
    _login(client, "boss")
    html = client.get("/users").text
    assert '<option value="user" selected>' in html
    assert '<option value="admin">' in html
