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
