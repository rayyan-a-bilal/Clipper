"""M13 — accounts + sessions for the public dashboard (docs/spec/m13.md
DECIDED 2026-12-08, m13-3 amended).

Zero new dependencies (project rule): password hashing is stdlib
``hashlib.scrypt``; session tokens are ``secrets.token_urlsafe`` and stored
HASHED (SHA-256, m13-8) — a DB leak yields no usable sessions.

Contract:
- ``hash_password`` / ``verify_password`` — scrypt with a per-password salt,
  constant-time comparison; the stored form is self-describing
  (``scrypt$n$r$p$salt_hex$hash_hex``) so parameters can evolve.
- User management is CLI-ONLY (``clipper user add|list|remove``) — there is
  no signup route (authorized users, by definition).
- Sessions: fixed TTL (``cfg.web.session_ttl_days``), no sliding; revoking a
  user's sessions = delete their rows (``revoke_user_sessions``).
- Everything is pure-logic or thin SQLite helpers — the web layer
  (``web/authsec.py``) owns cookies/HTTP; tests are CPU-only.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import sqlite3
from datetime import datetime, timedelta

# H5 (2026-12-09 hardening): the username contract. Lowercase alphanumerics
# plus . _ - only, 1–32 chars, must start alnum. Enforced in the CORE (not
# just the CLI) so no code path can put control characters, path-ish names
# or unicode lookalikes into the users table / audit log.
USERNAME_RE = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,31}$")

# Password length bounds (2026-12-09). scrypt cost scales linearly with
# input length, so an unbounded password is a CPU-amplification DoS vector:
# creation caps at MAX, and ``authenticate`` refuses oversize input BEFORE
# hashing. Minimum 8 — a floor without complexity theatre.
MIN_PASSWORD_LEN = 8
MAX_PASSWORD_LEN = 1024

__all__ = [
    "CSRF_COOKIE",
    "CSRF_HEADER",
    "SESSION_COOKIE",
    "ROLES",
    "AuthError",
    "authenticate",
    "create_session",
    "create_user",
    "get_user_role",
    "hash_password",
    "list_users",
    "list_users_full",
    "new_csrf_token",
    "new_session_token",
    "purge_expired_sessions",
    "remove_user",
    "resolve_session",
    "revoke_user_sessions",
    "set_user_role",
    "token_hash",
    "verify_password",
]

# gpu-roles W1 (docs/spec/cards/gpu-roles-2026-12-10.md): the role domain.
# Enforced in the CORE — every write path validates against this set.
ROLES = ("admin", "user")

# scrypt parameters — 2026-12-08 picks (recorded per spec-before-code):
# N=2**14 (standard interactive-login cost), r=8, p=1, 32-byte key.
_SCRYPT_N = 1 << 14
_SCRYPT_R = 8
_SCRYPT_P = 1
_SCRYPT_DKLEN = 32
_SALT_BYTES = 16

SESSION_COOKIE = "clipper_session"
CSRF_COOKIE = "clipper_csrf"
CSRF_HEADER = "x-csrf-token"


class AuthError(Exception):
    """Clean auth failure (duplicate user, bad credentials, ...)."""


def hash_password(password: str) -> str:
    """scrypt hash, self-describing: ``scrypt$n$r$p$salt_hex$hash_hex``."""
    if not password:
        raise AuthError("password must not be empty")
    salt = secrets.token_bytes(_SALT_BYTES)
    dk = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=_SCRYPT_N,
        r=_SCRYPT_R,
        p=_SCRYPT_P,
        dklen=_SCRYPT_DKLEN,
        maxmem=_SCRYPT_N * _SCRYPT_R * 128 * 2,
    )
    return (
        f"scrypt${_SCRYPT_N}${_SCRYPT_R}${_SCRYPT_P}$"
        f"{salt.hex()}${dk.hex()}"
    )


def verify_password(password: str, stored: str) -> bool:
    """Constant-time verification against a ``hash_password`` string.

    Any malformed stored value → False (never raises: a corrupt row must
    not 500 the login route, it just fails authentication).
    """
    try:
        scheme, n_s, r_s, p_s, salt_hex, hash_hex = stored.split("$")
        if scheme != "scrypt":
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
        dk = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(n_s),
            r=int(r_s),
            p=int(p_s),
            dklen=len(expected),
            maxmem=int(n_s) * int(r_s) * 128 * 2,
        )
        return hmac.compare_digest(dk, expected)
    except (ValueError, TypeError):
        return False


def token_hash(token: str) -> str:
    """SHA-256 hex of a session token (what the DB stores — m13-8)."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_session_token() -> str:
    return secrets.token_urlsafe(32)


def new_csrf_token() -> str:
    return secrets.token_urlsafe(32)


# --- SQLite helpers (thin edge; the crypto above is the pure core) ---------


def create_user(
    conn: sqlite3.Connection, username: str, password: str, role: str = "user"
) -> None:
    """Create one operator account. Duplicate username → ``AuthError``.

    gpu-roles W1: ``role`` is validated against ``ROLES`` in the CORE —
    new accounts default to 'user' (least privilege).
    """
    if role not in ROLES:
        raise AuthError(f"role must be one of {', '.join(ROLES)}")
    username = (username or "").strip()
    if not USERNAME_RE.match(username):
        raise AuthError(
            "username must be 1-32 chars — lowercase letters, digits, '.', "
            "'_' or '-' only, starting with a letter or digit"
        )
    password = password or ""
    if len(password) < MIN_PASSWORD_LEN or len(password) > MAX_PASSWORD_LEN:
        raise AuthError(
            f"password must be {MIN_PASSWORD_LEN}-{MAX_PASSWORD_LEN} characters"
        )
    row = conn.execute(
        "SELECT 1 FROM users WHERE username = ?", (username,)
    ).fetchone()
    if row is not None:
        raise AuthError(f"user {username!r} already exists")
    conn.execute(
        "INSERT INTO users (username, password_hash, created_at, role) "
        "VALUES (?, ?, ?, ?)",
        (username, hash_password(password), datetime.now().isoformat(), role),
    )
    conn.commit()


def get_user_role(conn: sqlite3.Connection, username: str) -> str:
    """The user's role, read FRESH from the DB every call (S1: roles are
    never cached in sessions — a demotion takes effect on the next request).
    Unknown user → ``AuthError``.
    """
    row = conn.execute(
        "SELECT role FROM users WHERE username = ?", (username,)
    ).fetchone()
    if row is None:
        raise AuthError(f"no user {username!r}")
    return str(row[0])


def _count_admins(conn: sqlite3.Connection) -> int:
    row = conn.execute(
        "SELECT COUNT(*) FROM users WHERE role = 'admin'"
    ).fetchone()
    return int(row[0])


def set_user_role(conn: sqlite3.Connection, username: str, role: str) -> None:
    """Promote/demote. LAST-ADMIN GUARD (S1, in the core): refusing to
    demote the only remaining admin is what makes lockout impossible —
    CLI, web UI and any future path all inherit it."""
    if role not in ROLES:
        raise AuthError(f"role must be one of {', '.join(ROLES)}")
    current = get_user_role(conn, username)
    if current == "admin" and role != "admin" and _count_admins(conn) <= 1:
        raise AuthError(
            "refusing: that would demote the only admin — promote another "
            "admin first"
        )
    conn.execute(
        "UPDATE users SET role = ? WHERE username = ?", (role, username)
    )
    conn.commit()


def list_users_full(conn: sqlite3.Connection) -> list[dict]:
    """(username, role, created_at) dicts, ordered by username — the web
    users page + `clipper user list` read this."""
    rows = conn.execute(
        "SELECT username, role, created_at FROM users ORDER BY username"
    ).fetchall()
    return [
        {"username": str(r[0]), "role": str(r[1]), "created_at": r[2]}
        for r in rows
    ]


def list_users(conn: sqlite3.Connection) -> list[str]:
    rows = conn.execute("SELECT username FROM users ORDER BY username").fetchall()
    return [str(r[0]) for r in rows]


def remove_user(conn: sqlite3.Connection, username: str) -> bool:
    """Delete the account AND its sessions. True if the user existed.

    LAST-ADMIN GUARD (S1): deleting the only admin is refused in the core.
    """
    row = conn.execute(
        "SELECT role FROM users WHERE username = ?", (username,)
    ).fetchone()
    if row is not None and str(row[0]) == "admin" and _count_admins(conn) <= 1:
        raise AuthError(
            "refusing: that would delete the only admin — promote another "
            "admin first"
        )
    cur = conn.execute("DELETE FROM users WHERE username = ?", (username,))
    conn.execute("DELETE FROM sessions WHERE username = ?", (username,))
    conn.commit()
    return cur.rowcount > 0


def authenticate(conn: sqlite3.Connection, username: str, password: str) -> bool:
    """Check credentials; constant-time even on unknown users (a row miss
    still runs a dummy verify so timing does not reveal account existence).

    Oversize passwords (> MAX_PASSWORD_LEN) are refused BEFORE any hashing
    and BEFORE the user lookup, so the fast path is identical for known and
    unknown users (no timing signal) and a giant body can't burn CPU.
    """
    if len(password or "") > MAX_PASSWORD_LEN:
        return False
    row = conn.execute(
        "SELECT password_hash FROM users WHERE username = ?", (username,)
    ).fetchone()
    if row is None:
        verify_password(password, "scrypt$16384$8$1$00$00")  # dummy, result discarded
        return False
    return verify_password(password, str(row[0]))


def create_session(
    conn: sqlite3.Connection, username: str, ttl_days: int
) -> str:
    """Insert a session row and return the PLAIN token (shown to the
    caller once, for the cookie; only the hash is ever stored)."""
    token = new_session_token()
    now = datetime.now()
    conn.execute(
        "INSERT INTO sessions (token_hash, username, created_at, expires_at) "
        "VALUES (?, ?, ?, ?)",
        (
            token_hash(token),
            username,
            now.isoformat(),
            (now + timedelta(days=ttl_days)).isoformat(),
        ),
    )
    conn.commit()
    return token


def resolve_session(conn: sqlite3.Connection, token: str) -> str | None:
    """Return the username for a valid, unexpired session token, else None."""
    if not token:
        return None
    row = conn.execute(
        "SELECT username, expires_at FROM sessions WHERE token_hash = ?",
        (token_hash(token),),
    ).fetchone()
    if row is None:
        return None
    try:
        expires = datetime.fromisoformat(str(row[1]))
    except ValueError:
        return None
    if expires <= datetime.now():
        return None
    return str(row[0])


def revoke_user_sessions(conn: sqlite3.Connection, username: str) -> int:
    """Delete all sessions for a user; returns the number revoked."""
    cur = conn.execute("DELETE FROM sessions WHERE username = ?", (username,))
    conn.commit()
    return cur.rowcount


def purge_expired_sessions(conn: sqlite3.Connection) -> int:
    """Housekeeping (called at login): drop expired rows."""
    cur = conn.execute(
        "DELETE FROM sessions WHERE expires_at < ?", (datetime.now().isoformat(),)
    )
    conn.commit()
    return cur.rowcount
