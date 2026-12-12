"""W4 — users admin UI + shell identity (docs/spec/cards/gpu-roles-2026-12-10.md).

Security pins (card S1): every mutation is admin-gated SERVER-SIDE, the
last-admin guard surfaces as a real error (422), an admin cannot delete
themself through the web, and the identity/role in the shell is rendered
per-request (never baked into a session).
"""

from __future__ import annotations

import sqlite3

import pytest
from fastapi.testclient import TestClient

from clipper import auth as auth_mod
from clipper.adapters.gpu import FixtureGpuAdapter
from clipper.config import Config, PathsConfig
from clipper.db import Database
from clipper.web import create_app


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


def _csrf(client: TestClient) -> dict[str, str]:
    return {"X-CSRF-Token": client.cookies.get("clipper_csrf", "")}


# ---------------------------------------------------------------------------
# page + gate
# ---------------------------------------------------------------------------


def test_users_page_admin_only(tmp_path):
    """T1a re-aim: the classic /users PAGE is retired — the same admin
    contract now rides the SPA users envelope (server-side gate, real 403)."""
    cfg, client = _app(tmp_path, auth=True)
    _add(cfg, "op")
    _add(cfg, "root", role="admin")
    _login(client, "op")
    assert client.get("/api/ui/users").status_code == 403
    client2 = TestClient(client.app)
    _login(client2, "root")
    r = client2.get("/api/ui/users")
    assert r.status_code == 200
    names = [u["username"] for u in r.json()["users"]]
    assert "op" in names and "root" in names


def test_role_buttons_carry_declarative_role_vals(tmp_path):
    """The role buttons live outside any <form> — the role rides hx-vals
    (declarative JSON). Pins the bug the live probe caught: a bare
    hx-post with no role field answered 'role must be one of admin, user'."""
    cfg, client = _app(tmp_path, auth=True)
    _add(cfg, "root", role="admin")
    _add(cfg, "op")
    _add(cfg, "peer")  # stays a user — keeps a "make admin" row in the table
    _login(client, "root")
    # T1a: the table fragment now ships via the POST mutation response
    # (the classic page that rendered it is retired) — same template,
    # same declarative hx-vals contract.
    r = client.post(
        "/users/op/role", data={"role": "admin"}, headers=_csrf(client)
    )
    assert r.status_code == 200
    html = r.text
    assert "hx-vals" in html
    # demote (for the admin rows) and make-admin (for user rows) both pinned
    assert '{"role": "user"}' in html
    assert '{"role": "admin"}' in html


def test_users_page_auth_off_dev_parity(tmp_path):
    """S6: loopback dev — no accounts exist, but the surface answers.
    T1a re-aim: the SPA users envelope (the page's data source)."""
    _, client = _app(tmp_path, auth=False)
    assert client.get("/api/ui/users").status_code == 200


# UI-RETIREMENT T1a: test_users_nav_link_admin_and_auth_gated +
# test_shell_shows_username_and_role died with the classic shell — the SPA
# nav/identity chrome is pinned by the R4 tests. The per-request identity
# FACT (S1) survives, re-aimed at the JSON twin:


def test_identity_is_per_request_not_cached(tmp_path):
    """S1: demote the signed-in admin (via a second admin) — the very next
    identity read must say 'user', no logout needed."""
    cfg, client = _app(tmp_path, auth=True)
    _add(cfg, "root", role="admin")
    _add(cfg, "root2", role="admin")
    _login(client, "root")
    assert client.get("/api/ui/me").json()["role"] == "admin"
    conn = _conn(cfg)
    try:
        auth_mod.set_user_role(conn, "root", "user")
    finally:
        conn.close()
    me = client.get("/api/ui/me").json()
    assert me["role"] == "user"
    assert me["admin"] is False


# ---------------------------------------------------------------------------
# mutations: add / role / remove — all admin-gated, all re-render the table
# ---------------------------------------------------------------------------


def test_add_user_via_web(tmp_path):
    cfg, client = _app(tmp_path, auth=True)
    _add(cfg, "root", role="admin")
    _login(client, "root")
    r = client.post(
        "/users/add",
        data={"username": "newop", "password": "long enough pw", "role": "user"},
        headers=_csrf(client),
    )
    assert r.status_code == 200
    assert "newop" in r.text  # refreshed table fragment
    conn = _conn(cfg)
    try:
        assert auth_mod.get_user_role(conn, "newop") == "user"
    finally:
        conn.close()


def test_add_user_validation_errors_are_real_status(tmp_path):
    cfg, client = _app(tmp_path, auth=True)
    _add(cfg, "root", role="admin")
    _login(client, "root")
    r = client.post(
        "/users/add",
        data={"username": "root", "password": "long enough pw", "role": "user"},
        headers=_csrf(client),
    )
    assert r.status_code == 422  # duplicate — never a fake 200
    r2 = client.post(
        "/users/add",
        data={"username": "BAD NAME", "password": "long enough pw", "role": "user"},
        headers=_csrf(client),
    )
    assert r2.status_code == 422


def test_role_change_and_last_admin_guard(tmp_path):
    cfg, client = _app(tmp_path, auth=True)
    _add(cfg, "root", role="admin")
    _add(cfg, "op")
    _login(client, "root")
    r = client.post(
        "/users/op/role", data={"role": "admin"}, headers=_csrf(client)
    )
    assert r.status_code == 200 and "admin" in r.text
    # self-demote is allowed WHILE another admin exists (two admins now):
    r2 = client.post(
        "/users/root/role", data={"role": "user"}, headers=_csrf(client)
    )
    assert r2.status_code == 200
    # …but with op now the ONLY admin, op cannot demote themself (core guard):
    client2 = TestClient(client.app)
    _login(client2, "op")
    r3 = client2.post(
        "/users/op/role",
        data={"role": "user"},
        headers={"X-CSRF-Token": client2.cookies.get("clipper_csrf", "")},
    )
    assert r3.status_code == 422  # refused by the core last-admin guard


def test_remove_user_and_self_delete_refusal(tmp_path):
    cfg, client = _app(tmp_path, auth=True)
    _add(cfg, "root", role="admin")
    _add(cfg, "op")
    _login(client, "root")
    r = client.post("/users/op/remove", headers=_csrf(client))
    assert r.status_code == 200 and "op" not in r.text
    r2 = client.post("/users/root/remove", headers=_csrf(client))
    assert r2.status_code in (403, 422)  # admins cannot delete themself
    conn = _conn(cfg)
    try:
        assert auth_mod.get_user_role(conn, "root") == "admin"
    finally:
        conn.close()


def test_mutations_require_admin_even_with_valid_csrf(tmp_path):
    cfg, client = _app(tmp_path, auth=True)
    _add(cfg, "root", role="admin")
    _add(cfg, "op")
    _login(client, "op")
    r = client.post(
        "/users/add",
        data={"username": "sneak", "password": "long enough pw", "role": "admin"},
        headers=_csrf(client),
    )
    assert r.status_code == 403
    conn = _conn(cfg)
    try:
        from clipper.auth import AuthError

        with pytest.raises(AuthError):
            auth_mod.get_user_role(conn, "sneak")
    finally:
        conn.close()
