"""M10x (T1/I1) — additive platform secrets channels.

The card ("Extend `credentials.py` additively — same 0600-file
discipline") adds per-platform secret files for tiktok / instagram /
r2:

- a shared 0600 loader rule: missing file / wrong mode / bad JSON all
  raise a CONCRETE `CredentialError` (never a raw error);
- `PlatformSecrets` never leaks a secret key in repr/str;
- the config gained the three additive keys with safe defaults
  (config.yaml ships the absolute /mnt paths);
- `write_secrets_file` refuses clobber unless overwrite=True.
"""

from __future__ import annotations

import json
import os
import stat

import pytest

from clipper.adapters.credentials import (
    CredentialError,
    load_instagram,
    load_r2,
    load_tiktok,
    write_secrets_file,
)
from clipper.config import Config


@pytest.fixture()
def cfg(tmp_path) -> Config:
    return Config()


def _write(path, data, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    os.chmod(path, mode)


def test_tiktok_loads_0600_file(tmp_path, cfg):
    f = tmp_path / "tt.json"
    _write(
        f,
        {
            "client_key": "sbaw33t-key",
            "client_secret": "sUp3r-secret",
            "refresh_token": "fr3sh-token",
            "open_id": "7301...",
        },
    )
    cfg.posting.tiktok_credentials_file = str(f)
    s = load_tiktok(cfg)
    assert s.require("client_key") == "sbaw33t-key"
    assert s.require("refresh_token") == "fr3sh-token"
    assert s.get("open_id") == "7301..."
    assert s.source == f"file:{f.resolve()}"


def test_instagram_and_r2_load(tmp_path, cfg):
    ig = tmp_path / "ig.json"
    _write(ig, {"access_token": "IGAA-token", "ig_user_id": "178414..."})
    r2 = tmp_path / "r2.json"
    _write(
        r2,
        {
            "account_id": "acct123",
            "access_key_id": "AKID",
            "secret_access_key": "SHHH",
            "bucket": "clips",
        },
    )
    cfg.posting.instagram_credentials_file = str(ig)
    cfg.posting.r2_credentials_file = str(r2)
    assert load_instagram(cfg).require("ig_user_id") == "178414..."
    assert load_r2(cfg).require("secret_access_key") == "SHHH"


def test_missing_file_is_concrete(cfg):
    cfg.posting.tiktok_credentials_file = "/nope/tiktok.json"
    with pytest.raises(CredentialError, match="does not exist"):
        load_tiktok(cfg)


def test_non_0600_refused(tmp_path, cfg):
    f = tmp_path / "ig.json"
    _write(f, {"access_token": "t", "ig_user_id": "1"}, mode=0o644)
    cfg.posting.instagram_credentials_file = str(f)
    with pytest.raises(CredentialError, match="mode 0o644|0o644"):
        load_instagram(cfg)


def test_missing_keys_listed(tmp_path, cfg):
    f = tmp_path / "r2.json"
    _write(f, {"bucket": "clips"})
    cfg.posting.r2_credentials_file = str(f)
    with pytest.raises(CredentialError) as ei:
        load_r2(cfg)
    msg = str(ei.value)
    for k in ("account_id", "access_key_id", "secret_access_key"):
        assert k in msg


def test_disabled_platform_is_concrete(cfg):
    cfg.posting.tiktok_credentials_file = None
    with pytest.raises(CredentialError, match="posting.tiktok_credentials_file"):
        load_tiktok(cfg)


def test_repr_redacts_secrets_only(tmp_path, cfg):
    f = tmp_path / "r2.json"
    _write(
        f,
        {
            "account_id": "acct123",
            "access_key_id": "AKID",
            "secret_access_key": "SHHH",
            "bucket": "clips",
        },
    )
    cfg.posting.r2_credentials_file = str(f)
    s = load_r2(cfg)
    r = repr(s)
    assert "SHHH" not in r and "AKID" not in r
    assert "acct123" in r and "clips" in r  # non-secret keys visible
    assert str(s) == r


def test_write_secrets_file_0600_and_refuse_clobber(tmp_path):
    f = tmp_path / "sub" / "x.json"
    p = write_secrets_file(f, {"a": "b"})
    assert p.is_file()
    assert stat.S_IMODE(p.stat().st_mode) == 0o600
    with pytest.raises(CredentialError, match="--force"):
        write_secrets_file(f, {"a": "c"})
    write_secrets_file(f, {"a": "c"}, overwrite=True)
    assert json.loads(f.read_text())["a"] == "c"


def test_config_defaults_ship_the_new_keys():
    c = Config()
    assert c.posting.tiktok_credentials_file == "data/credentials/tiktok.json"
    assert c.posting.instagram_credentials_file == "data/credentials/instagram.json"
    assert c.posting.r2_credentials_file == "data/credentials/r2.json"


def test_production_config_yaml_ships_absolute_paths():
    """The repo config.yaml (the prod config) must point the new files
    at the storage root, never the SSD default."""
    import yaml

    raw = yaml.safe_load(open("config.yaml", encoding="utf-8"))
    p = raw["posting"]
    root = "/mnt/rai-storage/clips/credentials"
    assert p["tiktok_credentials_file"] == f"{root}/tiktok.json"
    assert p["instagram_credentials_file"] == f"{root}/instagram.json"
    assert p["r2_credentials_file"] == f"{root}/r2.json"
