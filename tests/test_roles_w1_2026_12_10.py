"""gpu-roles lane W1 — roles core (card §W1 + security S1).

- migration v9 adds `users.role` (additive, default 'user');
- auth.py: create_user(role=...), get_user_role, set_user_role, list_users_full;
- last-admin guard lives in the CORE (S1): set_user_role/remove_user refuse to
  remove the only admin — no code path can lock everyone out of admin;
- role values validated against {admin, user} everywhere.

CPU-only: temp data dir + real Database.
"""

import sqlite3

import pytest

from clipper import auth as A
from clipper.config import Config, PathsConfig
from clipper.db import Database


@pytest.fixture
def conn(tmp_path):
    cfg = Config(paths=PathsConfig(data_dir=str(tmp_path)))
    db = Database(cfg)
    db.init_db()
    c = db.get_connection()
    yield c
    c.close()


def _mk(conn, name, role="user", pw="password123"):
    A.create_user(conn, name, pw, role=role)


# -- migration -------------------------------------------------------------


def test_schema_version_is_9(conn):
    # RE-AIMED (SX-1, sources-vault-2026-12-16): v10 (additive sources
    # vault) landed after this card — the W1 invariant is now "v9's role
    # column exists" (pinned below), not "v9 is the newest".
    row = conn.execute(
        "SELECT MAX(version) FROM schema_migrations"
    ).fetchone()
    assert row[0] >= 9


def test_role_column_defaults_to_user(conn):
    _mk(conn, "alice")
    row = conn.execute(
        "SELECT role FROM users WHERE username = 'alice'"
    ).fetchone()
    assert row[0] == "user"


# -- create_user(role=...) ---------------------------------------------------


def test_create_user_with_role(conn):
    _mk(conn, "root-user", role="admin")
    assert A.get_user_role(conn, "root-user") == "admin"
    _mk(conn, "plain")
    assert A.get_user_role(conn, "plain") == "user"


def test_create_user_rejects_bad_role(conn):
    with pytest.raises(A.AuthError):
        _mk(conn, "x1", role="superuser")
    with pytest.raises(A.AuthError):
        _mk(conn, "x2", role="")


def test_get_user_role_unknown_user(conn):
    with pytest.raises(A.AuthError):
        A.get_user_role(conn, "nobody")


# -- set_user_role + last-admin guard (S1) ------------------------------------


def test_set_user_role_roundtrip(conn):
    _mk(conn, "keeper", role="admin")  # a second admin so demotion is legal
    _mk(conn, "bob")
    A.set_user_role(conn, "bob", "admin")
    assert A.get_user_role(conn, "bob") == "admin"
    A.set_user_role(conn, "bob", "user")
    assert A.get_user_role(conn, "bob") == "user"


def test_set_user_role_unknown_user(conn):
    with pytest.raises(A.AuthError):
        A.set_user_role(conn, "ghost", "admin")


def test_last_admin_cannot_be_demoted(conn):
    _mk(conn, "solo", role="admin")
    with pytest.raises(A.AuthError, match="only"):
        A.set_user_role(conn, "solo", "user")
    # still admin
    assert A.get_user_role(conn, "solo") == "admin"


def test_last_admin_cannot_be_removed(conn):
    _mk(conn, "solo", role="admin")
    with pytest.raises(A.AuthError, match="only"):
        A.remove_user(conn, "solo")
    assert A.list_users(conn) == ["solo"]


def test_second_admin_can_remove_first(conn):
    _mk(conn, "a1", role="admin")
    _mk(conn, "a2", role="admin")
    assert A.remove_user(conn, "a1") is True
    assert A.list_users(conn) == ["a2"]


def test_demote_ok_when_another_admin_exists(conn):
    _mk(conn, "a1", role="admin")
    _mk(conn, "a2", role="admin")
    A.set_user_role(conn, "a1", "user")
    assert A.get_user_role(conn, "a1") == "user"


# -- list_users_full ----------------------------------------------------------


def test_list_users_full_shape(conn):
    _mk(conn, "zed")
    _mk(conn, "amy", role="admin")
    rows = A.list_users_full(conn)
    assert [r["username"] for r in rows] == ["amy", "zed"]  # ordered
    assert rows[0]["role"] == "admin"
    assert rows[1]["role"] == "user"
    assert rows[1]["created_at"]
    # the old flat list_users contract is untouched
    assert A.list_users(conn) == ["amy", "zed"]


# -- migration on an EXISTING (pre-v9) database --------------------------------


def test_migration_is_additive_on_old_db(tmp_path):
    # Simulate a pre-v9 DB: drop the role column is impossible in sqlite pre-3.35
    # ALTER, so instead simulate by building the v5-era schema by hand in a
    # fresh file and running init_db over it.
    import os

    path = tmp_path / "old.db"
    raw = sqlite3.connect(path)
    raw.execute(
        "CREATE TABLE users (username TEXT PRIMARY KEY, "
        "password_hash TEXT NOT NULL, created_at TEXT)"
    )
    raw.execute(
        "CREATE TABLE schema_migrations "
        "(version INTEGER PRIMARY KEY, applied_at TEXT)"
    )
    raw.execute("INSERT INTO schema_migrations (version, applied_at) VALUES (8, 'x')")
    raw.execute("INSERT INTO users VALUES ('olduser', 'scrypt$1$1$1$00$00', 't')")
    raw.commit()
    raw.close()

    cfg = Config(paths=PathsConfig(data_dir=str(tmp_path)))
    # point the Database at the existing file: it opens <data_dir>/clipper.db —
    # so move our hand-built file into place.
    os.replace(path, tmp_path / "clipper.db")
    db = Database(cfg)
    db.init_db()
    c = db.get_connection()
    row = c.execute("SELECT role FROM users WHERE username = 'olduser'").fetchone()
    assert row[0] == "user"  # additive default
    ver = c.execute(
        "SELECT MAX(version) FROM schema_migrations"
    ).fetchone()[0]
    # RE-AIMED (SX-1): additive migrations keep converging an old DB —
    # v10 (sources vault) landed after W1.
    assert ver >= 9
    c.close()
