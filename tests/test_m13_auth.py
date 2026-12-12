"""M13 — public-exposure security lane tests (CPU-only, temp DB, no network).

Covers docs/spec/m13.md DECIDED 2026-12-08:
- m13-3 amended: accounts (scrypt) + sessions + login/logout + the
  `web.auth` middleware gate
- m13-4: CSRF double-submit + Origin check on unsafe methods
- m13-5: audit log (JSONL, no bodies) + shutdown rate limit
- m13-7 (app half): minimal security headers when auth is on
- m13-10: SSRF guard in the download lane (injectable resolver)
- acceptance: `web.auth=false` keeps today's behaviour BYTE-IDENTICAL
  (the existing suite proves the rest; these tests pin the knob itself)

No GPU, no network (the SSRF guard's resolver is injected), no proxy.
"""

from __future__ import annotations

import json
import sqlite3
import time

import pytest
from fastapi.testclient import TestClient

from clipper import auth as auth_mod
from clipper.config import Config, PathsConfig
from clipper.db import Database

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_WEB_AUTH", raising=False)
    # The shutdown limiter is process-global; every test starts fresh.
    from clipper.web import authsec

    monkeypatch.setattr(authsec, "_last_shutdown_at", 0.0)


def _cfg(tmp_path, auth: bool) -> Config:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    cfg = Config(paths=PathsConfig(data_dir=str(data_dir)))
    cfg.web.auth = auth
    return cfg


def _app(tmp_path, auth: bool) -> tuple[Config, TestClient]:
    from clipper.web import create_app

    cfg = _cfg(tmp_path, auth)
    return cfg, TestClient(create_app(cfg))


def _conn(cfg: Config) -> sqlite3.Connection:
    return Database(cfg).get_connection()


def _add_user(
    cfg: Config, username: str = "op", password: str = "correct horse"
) -> None:
    conn = _conn(cfg)
    try:
        auth_mod.create_user(conn, username, password)
    finally:
        conn.close()


def _login(client: TestClient, username: str = "op", password: str = "correct horse"):
    return client.post(
        "/login",
        data={"username": username, "password": password, "next": "/"},
        follow_redirects=False,
    )


def _session(client: TestClient) -> dict[str, str]:
    """Log in and return the client's cookie jar contents."""
    assert _login(client).status_code == 303
    return dict(client.cookies)


# ---------------------------------------------------------------------------
# auth.py — pure crypto + DB helpers
# ---------------------------------------------------------------------------


class TestPasswordHashing:
    def test_roundtrip(self):
        stored = auth_mod.hash_password("s3cret-pw")
        assert stored.startswith("scrypt$")
        assert auth_mod.verify_password("s3cret-pw", stored)
        assert not auth_mod.verify_password("wrong", stored)

    def test_salt_is_per_password(self):
        a = auth_mod.hash_password("same")
        b = auth_mod.hash_password("same")
        assert a != b  # unique salts
        assert auth_mod.verify_password("same", a)
        assert auth_mod.verify_password("same", b)

    def test_corrupt_stored_value_fails_closed(self):
        assert not auth_mod.verify_password("x", "garbage")
        assert not auth_mod.verify_password("x", "bcrypt$1$2$3$4$5")
        assert not auth_mod.verify_password("x", "")

    def test_empty_password_refused(self):
        with pytest.raises(auth_mod.AuthError):
            auth_mod.hash_password("")


class TestUsersAndSessions:
    def test_create_duplicate_remove(self, tmp_path):
        cfg = _cfg(tmp_path, auth=True)
        conn = _conn(cfg)
        try:
            auth_mod.create_user(conn, "alice", "pw123456")
            assert auth_mod.list_users(conn) == ["alice"]
            with pytest.raises(auth_mod.AuthError):
                auth_mod.create_user(conn, "alice", "pw123456")
            assert auth_mod.remove_user(conn, "alice") is True
            assert auth_mod.remove_user(conn, "alice") is False
        finally:
            conn.close()

    def test_authenticate_unknown_user_is_false(self, tmp_path):
        cfg = _cfg(tmp_path, auth=True)
        conn = _conn(cfg)
        try:
            assert auth_mod.authenticate(conn, "nobody", "pw") is False
        finally:
            conn.close()

    def test_session_lifecycle(self, tmp_path):
        cfg = _cfg(tmp_path, auth=True)
        conn = _conn(cfg)
        try:
            auth_mod.create_user(conn, "bob", "pw123456")
            token = auth_mod.create_session(conn, "bob", ttl_days=1)
            assert auth_mod.resolve_session(conn, token) == "bob"
            # Only the HASH is stored (m13-8).
            row = conn.execute(
                "SELECT token_hash FROM sessions WHERE username = 'bob'"
            ).fetchone()
            assert row[0] != token
            assert auth_mod.resolve_session(conn, "bogus") is None
            # Revocation kills the session.
            assert auth_mod.revoke_user_sessions(conn, "bob") == 1
            assert auth_mod.resolve_session(conn, token) is None
        finally:
            conn.close()

    def test_expired_session_rejected(self, tmp_path):
        cfg = _cfg(tmp_path, auth=True)
        conn = _conn(cfg)
        try:
            auth_mod.create_user(conn, "carol", "pw123456")
            token = auth_mod.create_session(conn, "carol", ttl_days=1)
            # Backdate the expiry directly.
            conn.execute(
                "UPDATE sessions SET expires_at = '2020-01-01T00:00:00' "
                "WHERE token_hash = ?",
                (auth_mod.token_hash(token),),
            )
            conn.commit()
            assert auth_mod.resolve_session(conn, token) is None
        finally:
            conn.close()


# ---------------------------------------------------------------------------
# web.auth=false — the knob-off contract (acceptance: byte-identical)
# ---------------------------------------------------------------------------


class TestAuthOff:
    def test_no_middleware_no_login_route(self, tmp_path):
        cfg, client = _app(tmp_path, auth=False)
        # GET / works with no session and NO /login route exists at all.
        assert client.get("/").status_code == 200
        assert client.get("/login").status_code == 404
        # No security headers are injected when the knob is off.
        assert "x-frame-options" not in {
            k.lower() for k in client.get("/").headers
        }


# ---------------------------------------------------------------------------
# web.auth=true — the gate
# ---------------------------------------------------------------------------


class TestAuthGate:
    def test_anonymous_html_redirects_to_login(self, tmp_path):
        cfg, client = _app(tmp_path, auth=True)
        resp = client.get("/", follow_redirects=False)
        assert resp.status_code == 303
        assert resp.headers["location"].startswith("/login?next=")

    def test_anonymous_api_is_401(self, tmp_path):
        cfg, client = _app(tmp_path, auth=True)
        resp = client.get("/api/status")
        assert resp.status_code == 401

    def test_login_page_renders(self, tmp_path):
        cfg, client = _app(tmp_path, auth=True)
        resp = client.get("/login")
        assert resp.status_code == 200
        assert "sign in" in resp.text.lower()

    def test_login_wrong_password_401(self, tmp_path):
        cfg, client = _app(tmp_path, auth=True)
        _add_user(cfg)
        resp = _login(client, password="wrong")
        assert resp.status_code == 401
        assert "invalid username or password" in resp.text

    def test_login_sets_session_and_csrf_cookies(self, tmp_path):
        cfg, client = _app(tmp_path, auth=True)
        _add_user(cfg)
        resp = _login(client)
        assert resp.status_code == 303
        assert resp.headers["location"] == "/"
        session = resp.cookies.get("clipper_session")
        csrf = resp.cookies.get("clipper_csrf")
        assert session and csrf
        # Session cookie is HttpOnly; CSRF cookie is JS-readable by design.
        set_cookie = resp.headers.get_list("set-cookie")
        session_header = next(c for c in set_cookie if c.startswith("clipper_session="))
        csrf_header = next(c for c in set_cookie if c.startswith("clipper_csrf="))
        assert "httponly" in session_header.lower()
        assert "httponly" not in csrf_header.lower()

    def test_authenticated_get_passes(self, tmp_path):
        cfg, client = _app(tmp_path, auth=True)
        _add_user(cfg)
        _session(client)
        assert client.get("/").status_code == 200

    def test_open_redirect_refused(self, tmp_path):
        cfg, client = _app(tmp_path, auth=True)
        _add_user(cfg)
        resp = _login(client)
        # `next` is form-supplied; //evil.com must be pinned to /.
        client.cookies.clear()
        resp = client.post(
            "/login",
            data={"username": "op", "password": "correct horse",
                  "next": "//evil.example.com"},
            follow_redirects=False,
        )
        assert resp.status_code == 303
        assert resp.headers["location"] == "/"

    def test_logout_kills_session(self, tmp_path):
        cfg, client = _app(tmp_path, auth=True)
        _add_user(cfg)
        _session(client)
        assert client.get("/logout", follow_redirects=False).status_code == 303
        # Cookie cleared → next request is anonymous again.
        assert client.get("/api/status").status_code == 401


# ---------------------------------------------------------------------------
# m13-4 — CSRF + Origin
# ---------------------------------------------------------------------------


class TestCsrfAndOrigin:
    def _job(self, cfg: Config) -> str:
        db = Database(cfg)
        assert db.create_job("job-m13", "/tmp/x.mp4", "c", "n")
        return "job-m13"

    def test_post_without_csrf_is_422(self, tmp_path):
        cfg, client = _app(tmp_path, auth=True)
        _add_user(cfg)
        _session(client)
        job = self._job(cfg)
        resp = client.post(f"/api/ui/jobs/{job}/stop")  # no CSRF header
        assert resp.status_code == 422
        assert resp.headers.get("hx-retarget") == "#flash"

    def test_post_with_csrf_header_passes(self, tmp_path):
        cfg, client = _app(tmp_path, auth=True)
        _add_user(cfg)
        cookies = _session(client)
        job = self._job(cfg)
        resp = client.post(
            f"/api/ui/jobs/{job}/stop",
            headers={"X-CSRF-Token": cookies["clipper_csrf"]},
        )
        # Idle queue → honest no-op 200 (the CSRF gate let it through).
        assert resp.status_code == 200

    def test_csrf_mismatch_is_422(self, tmp_path):
        cfg, client = _app(tmp_path, auth=True)
        _add_user(cfg)
        _session(client)
        job = self._job(cfg)
        resp = client.post(
            f"/api/ui/jobs/{job}/stop", headers={"X-CSRF-Token": "not-the-token"}
        )
        assert resp.status_code == 422

    def test_cross_origin_post_is_403(self, tmp_path):
        cfg, client = _app(tmp_path, auth=True)
        _add_user(cfg)
        cookies = _session(client)
        job = self._job(cfg)
        resp = client.post(
            f"/api/ui/jobs/{job}/stop",
            headers={
                "X-CSRF-Token": cookies["clipper_csrf"],
                "Origin": "https://evil.example.com",
            },
        )
        assert resp.status_code == 403

    def test_same_origin_post_passes_origin(self, tmp_path):
        cfg, client = _app(tmp_path, auth=True)
        _add_user(cfg)
        cookies = _session(client)
        job = self._job(cfg)
        resp = client.post(
            f"/api/ui/jobs/{job}/stop",
            headers={
                "X-CSRF-Token": cookies["clipper_csrf"],
                "Origin": "http://testserver",
            },
        )
        assert resp.status_code == 200


# ---------------------------------------------------------------------------
# m13-5 — audit log + shutdown rate limit; m13-7 headers
# ---------------------------------------------------------------------------


class TestAuditAndLimits:
    def test_post_writes_audit_line_without_bodies(self, tmp_path):
        cfg, client = _app(tmp_path, auth=True)
        _add_user(cfg)
        cookies = _session(client)
        job = "job-audit"
        db = Database(cfg)
        db.create_job(job, "/tmp/x.mp4", "c", "n")
        client.post(
            f"/api/ui/jobs/{job}/stop",
            headers={"X-CSRF-Token": cookies["clipper_csrf"]},
            data={"password": "DO-NOT-LOG-ME"},
        )
        log = cfg.resolved_data_dir / "run" / "audit.log"
        assert log.is_file()
        lines = [json.loads(x) for x in log.read_text().splitlines()]
        post_lines = [x for x in lines if x["method"] == "POST"]
        assert post_lines, "POST must be audited"
        entry = post_lines[-1]
        assert entry["user"] == "op"
        assert entry["path"] == f"/api/ui/jobs/{job}/stop"
        assert "DO-NOT-LOG-ME" not in log.read_text()  # never bodies

    def test_anonymous_post_is_audited_as_anon(self, tmp_path):
        cfg, client = _app(tmp_path, auth=True)
        client.post("/jobs/whatever/stop")
        log = cfg.resolved_data_dir / "run" / "audit.log"
        lines = [json.loads(x) for x in log.read_text().splitlines()]
        assert any(x["user"] == "-" and x["status"] == 401 for x in lines)

    def test_shutdown_rate_limited(self, tmp_path):
        cfg, client = _app(tmp_path, auth=True)
        _add_user(cfg)
        cookies = _session(client)
        from clipper.web import authsec

        # Simulate a shutdown moments ago — the NEXT one must be 429
        # without ever reaching the real handler.
        authsec._last_shutdown_at = time.monotonic()
        resp = client.post(
            "/api/shutdown", headers={"X-CSRF-Token": cookies["clipper_csrf"]}
        )
        assert resp.status_code == 429

    def test_security_headers_present_when_auth_on(self, tmp_path):
        cfg, client = _app(tmp_path, auth=True)
        headers = client.get("/login").headers
        assert headers.get("x-content-type-options") == "nosniff"
        assert headers.get("x-frame-options") == "DENY"
        assert headers.get("referrer-policy") == "same-origin"


# ---------------------------------------------------------------------------
# m13-10 — SSRF guard (injectable resolver — zero network in tests)
# ---------------------------------------------------------------------------


def _resolver(ip: str):
    """Fake addrinfo: every answer is `ip`."""
    def resolve(host, port=None, *args, **kwargs):
        return [(None, None, None, None, (ip, 0))]
    return resolve


class TestSsrfGuard:
    def test_public_ip_passes(self):
        from clipper.sources import assert_public_target

        assert_public_target(
            "https://www.youtube.com/watch?v=x", _resolver("142.250.0.1")
        )

    @pytest.mark.parametrize(
        "ip",
        [
            "127.0.0.1",
            "10.0.0.5",
            "192.168.1.10",
            "172.16.0.1",
            "169.254.169.254",  # cloud metadata
            "[::1]",
            "[fc00::1]",
        ],
    )
    def test_private_targets_refused(self, ip):
        from clipper.sources import SourceTargetError, assert_public_target

        bare = ip.strip("[]")  # the resolver answers with the bare IP
        with pytest.raises(SourceTargetError):
            assert_public_target(f"http://{ip}/secret", _resolver(bare))

    def test_dns_failure_fails_open(self):
        from clipper.sources import assert_public_target

        def boom(host, port=None, *args, **kwargs):
            raise OSError("no dns in test env")

        assert_public_target("https://unresolvable.invalid/x", boom)  # no raise

    def test_download_lane_wires_the_guard(self):
        """download_and_ingest refuses a private target BEFORE any I/O."""
        from clipper import sources as sources_mod

        cfg = _cfg(_tmp(), auth=True)
        # Patch the guard's resolver by pointing the URL at a literal
        # private IP — no DNS needed, the literal is checked directly.
        with pytest.raises(sources_mod.SourceTargetError):
            sources_mod.download_and_ingest(cfg, "http://127.0.0.1:9/x.mp4")


def _tmp():
    import tempfile
    from pathlib import Path

    d = Path(tempfile.mkdtemp())
    return d
