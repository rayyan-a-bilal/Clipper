"""M10b — credential loading for platform adapters (docs/spec/m10.md
m10-4 credential rule, carded per m10-10's "credentials become a surface
when a live platform adapter is carded").

Contract (binding for every adapter + its tests):
- Source of truth, precedence: environment vars FIRST —
  ``CLIPPER_YT_CLIENT_ID`` / ``CLIPPER_YT_CLIENT_SECRET`` /
  ``CLIPPER_YT_REFRESH_TOKEN`` — else ``cfg.posting.credentials_file``
  (a JSON file). A complete env triple always wins over the file.
- The file channel is EXPLICIT and guarded: a file with mode other than
  0600 is REFUSED (group/world-readable credentials are a bug; failing
  loudly is the m10-7 discipline). Missing file / missing keys /
  partial env → a CONCRETE error naming exactly what is needed.
- ``Credentials.__repr__`` / ``__str__`` NEVER expose secret values
  (``client_secret`` / ``refresh_token`` are redacted; ``client_id`` is
  an identifier and may be shown).
- Credentials are NEVER persisted: no DB row, no log record, no artifact
  field may carry a secret value (adapters redact secrets from any error
  string they build — see ``clipper.adapters.post._redact``).
"""

from __future__ import annotations

import json
import os
import stat
from dataclasses import dataclass
from pathlib import Path

from clipper.config import Config

# Env triple (CLIPPER_-prefixed per the m10-4 rule / config.py convention).
ENV_CLIENT_ID = "CLIPPER_YT_CLIENT_ID"
ENV_CLIENT_SECRET = "CLIPPER_YT_CLIENT_SECRET"
ENV_REFRESH_TOKEN = "CLIPPER_YT_REFRESH_TOKEN"

REDACTED = "<redacted>"

class CredentialError(Exception):
    """Clean, concrete credential-load failure (never raises a raw error)."""


@dataclass
class Credentials:
    """One platform credential triple. Secrets ARE attribute-readable
    (the adapter needs them) but NEVER appear in repr/str."""

    client_id: str
    client_secret: str
    refresh_token: str
    source: str  # "env" | "file:<absolute path>" — path is not secret

    def __repr__(self) -> str:  # type: ignore[override]
        return (
            f"Credentials(client_id={self.client_id!r}, "
            f"client_secret={REDACTED!r}, refresh_token={REDACTED!r}, "
            f"source={self.source!r})"
        )

    __str__ = __repr__


def _required_env_missing() -> list[str]:
    return [name for name in (ENV_CLIENT_ID, ENV_CLIENT_SECRET, ENV_REFRESH_TOKEN)
            if not os.environ.get(name)]


def _load_from_env() -> Credentials | None:
    """ALL THREE env vars must be set for the env channel to apply
    (a partial env triple is a misconfiguration, never mixed with the
    file channel)."""
    if not _required_env_missing():
        return Credentials(
            client_id=os.environ[ENV_CLIENT_ID],
            client_secret=os.environ[ENV_CLIENT_SECRET],
            refresh_token=os.environ[ENV_REFRESH_TOKEN],
            source="env",
        )
    return None


def _load_from_file(path: str | os.PathLike[str]) -> Credentials:
    p = Path(path).expanduser()
    if not p.is_file():
        raise CredentialError(
            f"credentials_file does not exist: {p}. Set {ENV_CLIENT_ID}, "
            f"{ENV_CLIENT_SECRET} and {ENV_REFRESH_TOKEN} (all three), or "
            f"point posting.credentials_file at an existing JSON file."
        )
    mode = stat.S_IMODE(p.stat().st_mode)
    if mode != 0o600:
        raise CredentialError(
            f"credentials_file {p} has mode {oct(mode)} — refusing to "
            f"load group/world-readable credentials; run "
            f"'chmod 600 {p}'. (env vars {ENV_CLIENT_ID}, {ENV_CLIENT_SECRET}, "
            f"{ENV_REFRESH_TOKEN} are the alternative.)"
        )
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise CredentialError(
            f"credentials_file {p} is unreadable or not valid JSON: "
            f"{type(e).__name__}. Set {ENV_CLIENT_ID}, {ENV_CLIENT_SECRET}, "
            f"{ENV_REFRESH_TOKEN} instead."
        ) from e
    missing = [k for k in ("client_id", "client_secret", "refresh_token")
               if not data.get(k)]
    if missing:
        raise CredentialError(
            f"credentials_file {p} is missing key(s): {', '.join(missing)}. "
            f"Expected exactly: client_id, client_secret, refresh_token."
        )
    return Credentials(
        client_id=str(data["client_id"]),
        client_secret=str(data["client_secret"]),
        refresh_token=str(data["refresh_token"]),
        source=f"file:{p.resolve()}",
    )


# ---------------------------------------------------------------------------
# M10x (T1/I1) — additive platform secrets channels
# (docs/spec/cards/social-posting-2026-12-10.md: "extend credentials.py
# additively — same 0600-file discipline").
# ---------------------------------------------------------------------------


@dataclass
class PlatformSecrets:
    """One platform's secret file values. Secrets are attribute-readable
    via ``require()``/``get()`` but NEVER appear in repr/str (the
    ``Credentials`` redaction discipline generalized to key maps)."""

    values: dict[str, str]
    secret_keys: tuple[str, ...]
    source: str  # "file:<absolute path>" — the path is not secret

    def require(self, key: str) -> str:
        v = self.values.get(key)
        if not v:
            raise CredentialError(
                f"{self.source} is missing key '{key}' — expected keys: "
                + ", ".join(self.values.keys())
            )
        return str(v)

    def get(self, key: str, default: str | None = None) -> str | None:
        v = self.values.get(key)
        return str(v) if v else default

    def __repr__(self) -> str:  # type: ignore[override]
        shown = {
            k: (REDACTED if k in self.secret_keys else v)
            for k, v in self.values.items()
        }
        return f"PlatformSecrets({shown!r}, source={self.source!r})"

    __str__ = __repr__


def _read_secret_json(path, what: str) -> dict:
    """Shared 0600-file discipline: missing → concrete error; wrong mode
    → REFUSED (same rule as the YouTube channel); unreadable JSON →
    concrete error. Never raises a raw error."""
    p = Path(str(path)).expanduser()
    if not p.is_file():
        raise CredentialError(
            f"{what} credentials_file does not exist: {p} — run the "
            f"platform credential bootstrap (or create the file with "
            f"mode 0600)."
        )
    mode = stat.S_IMODE(p.stat().st_mode)
    if mode != 0o600:
        raise CredentialError(
            f"{what} credentials_file {p} has mode {oct(mode)} — refusing "
            f"to load group/world-readable credentials; run "
            f"'chmod 600 {p}'."
        )
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise CredentialError(
            f"{what} credentials_file {p} is unreadable or not valid JSON: "
            f"{type(e).__name__}."
        ) from e
    if not isinstance(data, dict):
        raise CredentialError(
            f"{what} credentials_file {p} must contain a JSON object."
        )
    return data


# (config attr, required keys, secret keys) per platform.
_PLATFORM_SPECS: dict[str, tuple[str, tuple[str, ...], tuple[str, ...]]] = {
    "tiktok": (
        "tiktok_credentials_file",
        ("client_key", "client_secret", "refresh_token"),
        ("client_secret", "refresh_token"),
    ),
    "instagram": (
        "instagram_credentials_file",
        ("access_token", "ig_user_id"),
        ("access_token",),
    ),
    "r2": (
        "r2_credentials_file",
        ("account_id", "access_key_id", "secret_access_key", "bucket"),
        ("access_key_id", "secret_access_key"),
    ),
}


def _load_platform(cfg: Config, platform: str) -> PlatformSecrets:
    attr, required, secret_keys = _PLATFORM_SPECS[platform]
    path = getattr(cfg.posting, attr, None)
    if not path:
        raise CredentialError(
            f"{platform} credentials missing: set posting.{attr} "
            "(a 0600 JSON file) in config.yaml."
        )
    data = _read_secret_json(path, platform)
    missing = [k for k in required if not data.get(k)]
    if missing:
        raise CredentialError(
            f"{platform} credentials_file is missing key(s): "
            + ", ".join(missing)
            + f". Expected exactly: {', '.join(required)}."
        )
    return PlatformSecrets(
        values={k: str(v) for k, v in data.items()},
        secret_keys=secret_keys,
        source=f"file:{Path(str(path)).expanduser().resolve()}",
    )


def load_tiktok(cfg: Config) -> PlatformSecrets:
    """TikTok Content Posting credential file (M10x T1). Keys:
    client_key / client_secret / refresh_token (+ optional open_id)."""
    return _load_platform(cfg, "tiktok")


def load_instagram(cfg: Config) -> PlatformSecrets:
    """Instagram Graph credential file (M10x I1). Keys: access_token /
    ig_user_id."""
    return _load_platform(cfg, "instagram")


def load_r2(cfg: Config) -> PlatformSecrets:
    """Cloudflare R2 (S3 API) credential file (M10x I1 media host). Keys:
    account_id / access_key_id / secret_access_key / bucket."""
    return _load_platform(cfg, "r2")


def write_secrets_file(path, values: dict, *, overwrite: bool = False):
    """Generic 0600 secrets writer (M10x bootstraps). Parents created;
    an existing file is REFUSED unless overwrite=True (same refuse-
    clobber discipline as the YouTube bootstrap)."""
    p = Path(str(path)).expanduser()
    if p.exists() and not overwrite:
        raise CredentialError(
            f"credentials file already exists: {p} — pass --force to "
            "replace it (the existing file keeps working as-is)."
        )
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(values, indent=2) + "\n", encoding="utf-8")
    os.chmod(p, 0o600)
    return p


def load_youtube(cfg: Config) -> Credentials:
    """Load the YouTube OAuth triple (m10-4 credential rule).

    Precedence: complete env triple FIRST; else
    ``cfg.posting.credentials_file`` (0600-enforced). Missing → a
    concrete error naming the exact env vars + file key. NEVER returns
    a partial credential set, NEVER logs/raises secret material."""
    env = _load_from_env()
    if env is not None:
        return env
    path = getattr(cfg.posting, "credentials_file", None)
    if not path:
        # The env channel needs ALL three together — name the whole triple
        # (stable, concrete) rather than only the gaps that happen to be set.
        raise CredentialError(
            "YouTube credentials missing. The env channel needs ALL of: "
            + ", ".join(
                f"${v}" for v in (ENV_CLIENT_ID, ENV_CLIENT_SECRET, ENV_REFRESH_TOKEN)
            )
            + " — or set posting.credentials_file (a 0600 JSON file with "
            + "keys client_id, client_secret, refresh_token)."
        )
    return _load_from_file(path)
