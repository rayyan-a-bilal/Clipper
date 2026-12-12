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


def _csrf(client: TestClient) -> dict[str, str]:
    return {"X-CSRF-Token": client.cookies.get("clipper_csrf", "")}


def _login(client: TestClient, username: str, pw: str = "correct horse") -> None:
    r = client.post(
        "/login", data={"username": username, "password": pw, "next": "/"},
        follow_redirects=False,
    )
    assert r.status_code == 303


# ---------------------------------------------------------------------------
# P1 — sidebar identity chip: monogram collapse for rail/phone
# ---------------------------------------------------------------------------


# UI-RETIREMENT T1a: the sidebar identity chip died with the classic shell
# — SPA identity chrome is pinned by the R4 tests (/api/ui/me).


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


# UI-RETIREMENT T1a: gpumon.js is retired — the GPU surface is the SPA
# #/gpu page; the envelope facts it rendered are pinned by the
# gpu-monitor + W3 API tests.


# ---------------------------------------------------------------------------
# P3 — users table: self-marking + contract intact
# ---------------------------------------------------------------------------


def test_users_envelope_marks_current_user(tmp_path):
    """T1b re-aim: the usertable FRAGMENT died with the classic routes —
    the self-marking contract lives in the /api/ui/users JSON envelope,
    which ships the ``current`` username the SPA marks rows with."""
    cfg, client = _app(tmp_path, auth=True)
    _add(cfg, "boss", role="admin")
    _add(cfg, "peer")
    _login(client, "boss")
    r = client.post(
        "/api/ui/users/peer/role", data={"role": "admin"},
        headers=_csrf(client),
    )
    assert r.status_code == 200
    assert r.json()["ok"] is True
    # the refreshed envelope (GET twin — what the SPA re-renders from)
    # identifies the signed-in user exactly once.
    r = client.get("/api/ui/users")
    body = r.json()
    assert body["current"] == "boss"
    assert sum(1 for u in body["users"] if u["username"] == "boss") == 1


# UI-RETIREMENT T1a: test_role_option_names_unchanged died with the classic
# add-user FORM (the role VALUES are the API — pinned by the POST-route
# validation tests + the SPA users page pins).
