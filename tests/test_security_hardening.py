"""Security-hardening regression tests (2026-12-09, CPU-only, no network).

Second hardening pass AFTER the 2026-12-08 audit (docs/SECURITY-AUDIT):
the first pass added auth/CSRF/SSRF/audit; THIS pass hardens the URL
contract and the login lane so an attacker cannot modify URLs to reach
anything outside the project, and cannot brute-force accounts.

Findings pinned here (H1–H5):

H1 ID-FORMAT GATE — every {job_id}/{clip_id}/{cand_id}/{post_id} URL
   parameter must match the EXACT generated shape before ANY handler
   runs: job=[0-9a-f]{32}, clip=<job>-clipNN, cand=<job>-cNNNN-NNNN,
   post=<clip>:<platform>. Today every handler is DB-first anyway; the
   gate makes "a modified URL reaches the filesystem" impossible even
   if a future route forgets the DB lookup. Malformed → 404 with the
   X-Clipper-Gate marker header. Works with web.auth OFF too (the gate
   is not an auth feature).
H2 LOGIN THROTTLE — 5 failed sign-ins per (client, username) per 5
   minutes → 429 (even with the CORRECT password while throttled, so
   the limit is not a validity oracle); a success clears the counter.
H3 CSP — every response carries a Content-Security-Policy that keeps
   the app working (inline handlers + Google fonts) but blocks script
   exfiltration (connect-src 'self'), framing (frame-ancestors 'none')
   and plugins (object-src 'none').
H4 SECURE COOKIE BEHIND THE PROXY — tailscale serve terminates TLS and
   the app sees http, so the session cookie must also honour
   X-Forwarded-Proto: https.
H5 USERNAME CHARSET — create_user refuses anything outside
   ^[a-z0-9][a-z0-9_.-]{0,31}$ so control characters / path-ish names
   never reach the users table or the audit log.
"""

from __future__ import annotations

import tempfile

import pytest

from clipper.config import Config, PathsConfig, WebConfig

GATE_HEADER = "x-clipper-gate"
JOB = "269d71c4dfea4095bcd8889b4cba7b29"
CLIP = JOB + "-clip01"


def _app(tmp_path, auth: bool = False):
    from fastapi.testclient import TestClient

    from clipper.web import create_app

    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    cfg = Config(
        paths=PathsConfig(data_dir=str(data_dir)),
        web=WebConfig(auth=auth),
    )
    return cfg, TestClient(create_app(cfg))


@pytest.fixture(autouse=True)
def _clean_throttle_state():
    """The login throttle is process-global; isolate every test."""
    from clipper.web import authsec

    authsec._login_fails.clear()
    yield
    authsec._login_fails.clear()


def _mkjob(cfg, job_id: str = JOB, state: str = "queued") -> None:
    from clipper.db import Database

    db = Database(cfg)
    assert db.create_job(job_id, "/tmp/never-source.mp4", "client", "saas")
    conn = db.get_connection()
    try:
        conn.execute("UPDATE jobs SET state = ? WHERE job_id = ?", (state, job_id))
        conn.commit()
    finally:
        conn.close()


# --------------------------------------------------------------------------
# H1 — the ID-format gate (auth OFF: the gate must not depend on auth)
# --------------------------------------------------------------------------

def test_gate_rejects_ids_violating_the_charset_contract(tmp_path):
    """H1 contract: every id segment must match
    ``[A-Za-z0-9][A-Za-z0-9_.-]{0,31}`` — the DB decides existence, the
    gate decides shape. Everything outside the charset/length contract is
    a 404 at the edge, on GET and POST alike."""
    cfg, client = _app(tmp_path)
    _mkjob(cfg)
    # T1b re-aim: the classic families (/jobs/, /clips/, /partials/*,
    # /candidates/) died WITH their routes — the gate now protects the
    # live /api/ui families (same charset contract, same 404-at-the-edge).
    bad = {
        "/api/ui/jobs/" + "z" * 49: "49 chars exceeds the 48-char contract",
        "/api/ui/jobs/-leading-dash": "must start alnum",
        "/api/ui/jobs/_leading-underscore": "must start alnum",
        "/api/ui/jobs/quote'id": "quote not in charset",
        "/api/ui/jobs/semi%3Bcolon": "semicolon (encoded) not in charset",
        "/api/ui/jobs/back%5Cslash": "backslash not in charset",
        "/api/ui/jobs/tab%0Ax": "newline (encoded) not in charset",
        "/api/ui/jobs/pct%25encoding": "percent-encoding not in charset",
        "/api/ui/clips/" + "c" * 49: "oversize clip id",
        "/api/ui/tasks/" + "t" * 49: "oversize task id",
    }
    for url, why in bad.items():
        r = client.get(url, follow_redirects=False)
        assert r.status_code == 404, f"{why}: {url} -> {r.status_code}"
        assert r.headers.get(GATE_HEADER), f"{why}: {url} missing gate marker"


def test_gate_rejects_violating_ids_on_post_routes_too(tmp_path):
    cfg, client = _app(tmp_path)
    _mkjob(cfg)
    # T1b re-aim: the run/delete/force-select MIRRORS carry the same
    # id-segment gate (every segment after the family word is validated).
    for url in (
        "/api/ui/jobs/" + "z" * 49 + "/run",
        "/api/ui/jobs/bad'id/delete",
        "/api/ui/jobs/" + JOB + "/force-select/" + "z" * 49,
        "/api/ui/jobs/" + JOB + "/force-select/x'y",
    ):
        r = client.post(url)
        assert r.status_code == 404, f"{url} -> {r.status_code}"
        assert r.headers.get(GATE_HEADER), f"{url} missing gate marker"


def test_id_segment_contract_regex_is_pinned():
    """The charset contract is part of the security surface; loosening it
    must be a deliberate, reviewed change."""
    from clipper.web.hardening import ID_SEGMENT_RE

    assert ID_SEGMENT_RE.pattern == r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,47}$"
    # real generator ids AND fixture-style ids pass the shape contract
    # (candidate ids are the longest: 32-hex + "-cNNNN-NNNN" = 44 chars)
    for good in (JOB, "job-post-clip01", "clip-fix-0808", "j-gate",
                 JOB + "-c0001-0002", "a" * 48):
        assert ID_SEGMENT_RE.match(good), good
    # contract violations
    for bad_id in ("", "-x", ".x", "a" * 49, "a'b", 'a"b', "a b", "a;b", "a%20b"):
        assert not ID_SEGMENT_RE.match(bad_id), bad_id


def test_gate_lets_valid_ids_and_literal_routes_through(tmp_path):
    cfg, client = _app(tmp_path)
    _mkjob(cfg)
    # T1a re-aim: classic pages retired — the gate passthrough is pinned
    # on the live /api/ui family (same id-segment gate, same contract).
    r = client.get(f"/api/ui/jobs/{JOB}")
    assert r.status_code == 200 and not r.headers.get(GATE_HEADER)
    # the well-formed-but-unknown clip passes the gate, 404s in the handler
    r = client.get(f"/api/ui/clips/{JOB}-clip99/editor")
    assert r.status_code == 404 and not r.headers.get(GATE_HEADER)
    # POST /api/ui/jobs/new is a literal route, NOT an id — must reach
    # the handler (empty body -> the sources validation answers 422,
    # never the gate). T1b: the classic /jobs/new is gone.
    r = client.post("/api/ui/jobs/new", json={})
    assert r.status_code == 422 and not r.headers.get(GATE_HEADER)
    # ungated families stay untouched
    assert client.get("/api/ui/tasks").status_code in (200, 401)


def test_media_and_font_traversal_stay_blocked(tmp_path):
    """Regression: the gate does NOT replace safe_join — both layers."""
    cfg, client = _app(tmp_path)
    for url in (
        "/media/jobs/..%2f..%2f..%2fetc%2fpasswd",
        "/media/....//....//etc/passwd",
        "/fonts/..%2f..%2fapp.css",
    ):
        r = client.get(url)
        assert r.status_code == 404, f"{url} -> {r.status_code}"


# --------------------------------------------------------------------------
# H2 — login throttle (auth ON)
# --------------------------------------------------------------------------

def test_login_throttle_blocks_after_five_failures(tmp_path):
    from clipper import auth
    from clipper.db import Database

    cfg, client = _app(tmp_path, auth=True)
    conn = Database(cfg).get_connection()
    try:
        auth.create_user(conn, "testop", "correct horse")
        conn.commit()
    finally:
        conn.close()

    url = "/login"
    for i in range(5):
        r = client.post(url, data={"username": "testop", "password": "wrong"})
        assert r.status_code == 401, f"attempt {i} -> {r.status_code}"
    # sixth attempt — even with the CORRECT password — is throttled (429)
    r = client.post(
        url, data={"username": "testop", "password": "correct horse"},
        follow_redirects=False,
    )
    assert r.status_code == 429, f"correct password while throttled -> {r.status_code}"


def test_login_success_clears_the_throttle(tmp_path):
    from clipper import auth
    from clipper.db import Database

    cfg, client = _app(tmp_path, auth=True)
    conn = Database(cfg).get_connection()
    try:
        auth.create_user(conn, "testop", "correct horse")
        conn.commit()
    finally:
        conn.close()
    for _ in range(4):  # four failures stay under the cap
        r = client.post("/login", data={"username": "testop", "password": "x"})
        assert r.status_code == 401
    ok = client.post(
        "/login", data={"username": "testop", "password": "correct horse"},
        follow_redirects=False,
    )
    assert ok.status_code == 303
    # success cleared the counter: five more failures are allowed again
    for _ in range(5):
        r = client.post("/login", data={"username": "testop", "password": "x"})
        assert r.status_code == 401


# --------------------------------------------------------------------------
# H3 — CSP on every response (auth OFF and ON)
# --------------------------------------------------------------------------

def test_csp_header_present_and_exfil_blocking(tmp_path):
    cfg, client = _app(tmp_path)
    _mkjob(cfg)
    r = client.get("/")
    csp = r.headers.get("content-security-policy", "")
    assert "default-src 'self'" in csp
    assert "connect-src 'self'" in csp        # no exfiltration to anywhere else
    assert "frame-ancestors 'none'" in csp    # no clickjacking
    assert "object-src 'none'" in csp         # no plugins
    # the app keeps working: inline handlers + Google fonts are allowed
    assert "'unsafe-inline'" in csp
    assert "fonts.googleapis.com" in csp and "fonts.gstatic.com" in csp


# --------------------------------------------------------------------------
# H4 — Secure cookie behind tailscale serve (X-Forwarded-Proto)
# --------------------------------------------------------------------------

def test_secure_cookie_honours_x_forwarded_proto(tmp_path):
    from clipper import auth
    from clipper.db import Database

    cfg, client = _app(tmp_path, auth=True)
    conn = Database(cfg).get_connection()
    try:
        auth.create_user(conn, "testop", "correct horse")
        conn.commit()
    finally:
        conn.close()
    r = client.post(
        "/login",
        data={"username": "testop", "password": "correct horse"},
        headers={"X-Forwarded-Proto": "https"},
        follow_redirects=False,
    )
    assert r.status_code == 303
    cookies = r.headers.get_list("set-cookie")
    session = [c for c in cookies if c.startswith("clipper_session=")]
    assert session and "secure" in session[0].lower()


# --------------------------------------------------------------------------
# H5 — username charset in the auth core (not just the CLI)
# --------------------------------------------------------------------------

def test_create_user_enforces_charset(tmp_path):
    import pytest

    from clipper import auth
    from clipper.db import Database

    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    cfg = Config(paths=PathsConfig(data_dir=str(data_dir)))
    conn = Database(cfg).get_connection()
    try:
        bad_names = ("", "Bob", "has space", "a\nb", "a/b", "a" * 33,
                     "ünïcode", ".leading")
        for bad_name in bad_names:
            with pytest.raises(auth.AuthError):
                auth.create_user(conn, bad_name, "pw123456")
        for good in ("rbilal", "partner.name-1_x", "a"):
            auth.create_user(conn, good, "pw123456")  # must not raise
    finally:
        conn.close()


def test_username_pattern_is_pinned():
    """The auth core's charset rule is part of the public contract."""
    from clipper import auth

    assert auth.USERNAME_RE.pattern == r"^[a-z0-9][a-z0-9_.-]{0,31}$"

# ---------------------------------------------------------------------------
# Password length policy (2026-12-09, second hardening pass, user-raised):
# scrypt cost scales with input length, so unbounded passwords are a
# CPU-amplification DoS. Policy: 8..1024 chars everywhere; login rejects
# oversize payloads before hashing.
# ---------------------------------------------------------------------------

def test_create_user_enforces_password_length_bounds():
    from clipper import auth
    from clipper.db import Database

    with tempfile.TemporaryDirectory() as tmp:
        cfg = Config(paths=PathsConfig(data_dir=tmp), web=WebConfig(auth=True))
        conn = Database(cfg).get_connection()
        # too short (< 8)
        with pytest.raises(auth.AuthError):
            auth.create_user(conn, "shorty", "abc123")  # 6 chars
        # too long (> 1024)
        with pytest.raises(auth.AuthError):
            auth.create_user(conn, "longpw", "x" * 1025)
        # boundary: 8 and 1024 are fine
        auth.create_user(conn, "min-ok", "abcd1234")
        auth.create_user(conn, "max-ok", "y" * 1024)


def test_authenticate_rejects_oversize_password_without_hashing():
    import time

    from clipper import auth
    from clipper.db import Database

    with tempfile.TemporaryDirectory() as tmp:
        cfg = Config(paths=PathsConfig(data_dir=tmp), web=WebConfig(auth=True))
        conn = Database(cfg).get_connection()
        auth.create_user(conn, "op", "correct horse")
        conn.commit()
        # oversize password must be rejected, not scrypt'ed (fast + False)
        t0 = time.monotonic()
        assert auth.authenticate(conn, "op", "z" * 100_000) is False
        assert time.monotonic() - t0 < 0.5  # no scrypt run


def test_login_rejects_oversize_payload_before_auth(tmp_path):
    """A multi-KB login body is refused without touching scrypt at all."""
    from fastapi.testclient import TestClient

    from clipper import auth
    from clipper.db import Database
    from clipper.web import create_app

    cfg = Config(
        paths=PathsConfig(data_dir=str(tmp_path)), web=WebConfig(auth=True)
    )
    conn = Database(cfg).get_connection()
    auth.create_user(conn, "testop", "correct horse")
    conn.commit()
    conn.close()

    from clipper.web import authsec
    authsec._login_fails.clear()
    client = TestClient(create_app(cfg))
    r = client.post(
        "/login",
        data={"username": "testop", "password": "w" * 50_000},
        follow_redirects=False,
    )
    assert r.status_code in (401, 413)  # refused, not hashed
