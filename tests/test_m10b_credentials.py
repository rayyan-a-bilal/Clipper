"""M10b — credential loading tests (CPU-only, no network).

Covers the docs/spec/m10.md m10-4 credential rule as carded:
- env-var precedence (CLIPPER_YT_CLIENT_ID/_CLIENT_SECRET/_REFRESH_TOKEN)
- 0600-JSON-file fallback (posting.credentials_file)
- CONCRETE errors (never a raw traceback) for missing/incomplete/bad creds
- redacted repr/str: secret values NEVER appear in ``repr()``/``str()``
- a 0644 (group/world-readable) file is REFUSED
"""

from __future__ import annotations

import json
import os

import pytest

from clipper.adapters.credentials import (
    ENV_CLIENT_ID,
    ENV_CLIENT_SECRET,
    ENV_REFRESH_TOKEN,
    CredentialError,
    Credentials,
    load_youtube,
)
from clipper.config import Config

_ENV_VARS = (ENV_CLIENT_ID, ENV_CLIENT_SECRET, ENV_REFRESH_TOKEN)


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch):
    """Isolate: clear the YT credential env vars for every test."""
    for v in _ENV_VARS:
        monkeypatch.delenv(v, raising=False)
    yield


def _cfg_with_file(path: str | None) -> Config:
    cfg = Config()
    cfg.posting.credentials_file = path
    return cfg


def _write_creds_file(path, values: dict):
    path.write_text(json.dumps(values), encoding="utf-8")


# ---------------------------------------------------------------------------
# env-var channel
# ---------------------------------------------------------------------------


def test_env_precedence_wins_over_file(tmp_path, monkeypatch):
    f = tmp_path / "creds.json"
    _write_creds_file(
        f,
        {"client_id": "file-CID", "client_secret": "file-S", "refresh_token": "file-R"},
    )
    os.chmod(f, 0o600)
    monkeypatch.setenv(ENV_CLIENT_ID, "env-CID")
    monkeypatch.setenv(ENV_CLIENT_SECRET, "env-S")
    monkeypatch.setenv(ENV_REFRESH_TOKEN, "env-R")
    c = load_youtube(_cfg_with_file(str(f)))
    assert c.client_id == "env-CID"
    assert c.client_secret == "env-S"
    assert c.refresh_token == "env-R"
    assert c.source == "env"


def test_file_channel_when_no_env(tmp_path):
    f = tmp_path / "creds.json"
    _write_creds_file(
        f,
        {"client_id": "file-CID", "client_secret": "file-S", "refresh_token": "file-R"},
    )
    os.chmod(f, 0o600)
    c = load_youtube(_cfg_with_file(str(f)))
    assert c.client_id == "file-CID"
    assert c.client_secret == "file-S"
    assert c.refresh_token == "file-R"
    assert c.source.startswith("file:")


def test_partial_env_falls_back_to_file(tmp_path, monkeypatch):
    """2 of 3 env vars set = a misconfiguration → the file channel decides."""
    f = tmp_path / "creds.json"
    _write_creds_file(
        f,
        {"client_id": "file-CID", "client_secret": "file-S", "refresh_token": "file-R"},
    )
    os.chmod(f, 0o600)
    monkeypatch.setenv(ENV_CLIENT_ID, "env-CID")
    monkeypatch.setenv(ENV_CLIENT_SECRET, "env-S")
    # REFRESH_TOKEN intentionally NOT set
    c = load_youtube(_cfg_with_file(str(f)))
    assert c.client_id == "file-CID"
    assert c.source.startswith("file:")


def test_partial_env_no_file_raises_concrete_error(tmp_path, monkeypatch):
    monkeypatch.setenv(ENV_CLIENT_ID, "env-CID")
    monkeypatch.setenv(ENV_CLIENT_SECRET, "env-S")
    with pytest.raises(CredentialError) as ei:
        load_youtube(_cfg_with_file(None))
    msg = str(ei.value)
    for v in _ENV_VARS:
        assert v in msg


# ---------------------------------------------------------------------------
# file-channel hardening
# ---------------------------------------------------------------------------


def test_file_wrong_mode_refused(tmp_path):
    f = tmp_path / "creds.json"
    _write_creds_file(
        f,
        {"client_id": "CID", "client_secret": "S", "refresh_token": "R"},
    )
    os.chmod(f, 0o644)  # group/world readable → refuse
    with pytest.raises(CredentialError) as ei:
        load_youtube(_cfg_with_file(str(f)))
    assert "mode" in str(ei.value)
    assert "chmod 600" in str(ei.value)


def test_file_missing_raises_concrete(tmp_path):
    with pytest.raises(CredentialError) as ei:
        load_youtube(_cfg_with_file(str(tmp_path / "nope.json")))
    assert "does not exist" in str(ei.value)


def test_file_missing_key_raises_named(tmp_path):
    f = tmp_path / "creds.json"
    _write_creds_file(f, {"client_id": "CID", "client_secret": "S"})  # no refresh
    os.chmod(f, 0o600)
    with pytest.raises(CredentialError) as ei:
        load_youtube(_cfg_with_file(str(f)))
    assert "refresh_token" in str(ei.value)


def test_file_invalid_json_raises_concrete(tmp_path):
    f = tmp_path / "creds.json"
    f.write_text("{not valid json", encoding="utf-8")
    os.chmod(f, 0o600)
    with pytest.raises(CredentialError) as ei:
        load_youtube(_cfg_with_file(str(f)))
    assert "JSON" in str(ei.value)


def test_no_source_at_all_raises_and_names_vars(tmp_path):
    with pytest.raises(CredentialError) as ei:
        load_youtube(_cfg_with_file(None))
    msg = str(ei.value)
    for v in _ENV_VARS:
        assert v in msg


# ---------------------------------------------------------------------------
# redaction (secrets never surface)
# ---------------------------------------------------------------------------


def test_repr_and_str_never_expose_secrets():
    c = Credentials(
        client_id="CID",
        client_secret="SEKRIT-CLIENT",
        refresh_token="SEKRIT-REFRESH",
        source="env",
    )
    text = f"{c} {c!r}"
    assert "SEKRIT-CLIENT" not in text
    assert "SEKRIT-REFRESH" not in text
    # identity surface survives
    assert "CID" in text
    assert "Credentials" in text
    assert "<redacted>" in text


def test_credentials_dataclass_fields_readable():
    """The adapter needs the actual values via attributes — only repr hides."""
    c = Credentials(
        client_id="CID",
        client_secret="S",
        refresh_token="R",
        source="env",
    )
    assert c.client_secret == "S"
    assert c.refresh_token == "R"
