"""M10x Y1 — YouTube OAuth credential bootstrap
(docs/spec/cards/social-posting-2026-12-10.md lane Y1).

The carded flow: print the Google consent URL → the user opens it in a
browser, approves, and pastes the `code` from the redirect URL back →
this module exchanges the code at the token endpoint and writes the
0600 JSON credentials file that `adapters/credentials.py::load_youtube`
reads (keys: client_id / client_secret / refresh_token).

Rules bound by the record:
- httpx ONLY — zero new dependencies (the M5a httpx is in-tree).
- CPU tests: every network touch goes through an INJECTABLE
  `client_factory` / raw `httpx.Client` (MockTransport in tests).
- Secrets (client_secret, the auth code, the refresh token) are NEVER
  logged or echoed into error strings (`_redact` at the boundary).
- The written file is 0600 or it is a bug — enforced on write, and the
  loader already refuses anything else.
- An existing credentials file is REFUSED unless `overwrite=True`
  (the CLI's `--force`) — and the refusal happens BEFORE any network
  call, so a failed re-auth never burns the pasted code for nothing.
"""

from __future__ import annotations

import json
import os
import urllib.parse
from collections.abc import Callable
from pathlib import Path

import httpx

from clipper.adapters.credentials import REDACTED

# Platform endpoints (module constants — stable for tests + the record).
AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"

# Loopback redirect: nothing listens here. Google redirects the browser
# to http://localhost/?code=... which fails to load — the user copies
# the `code` parameter from the address bar. (Google's installed-app
# flow accepts loopback redirect URIs; no server component exists.)
DEFAULT_REDIRECT_URI = "http://localhost"

# Upload scopes (the adapter uploads via videos.insert multipart).
SCOPES = (
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.force-ssl",
)


class YouTubeAuthError(Exception):
    """Clean, concrete bootstrap failure — never carries a secret."""


def _redact(text: str, secrets: list[str]) -> str:
    out = text
    for secret in secrets:
        if secret:
            out = out.replace(secret, REDACTED)
    return out


def build_auth_url(client_id: str, redirect_uri: str = DEFAULT_REDIRECT_URI) -> str:
    """The consent URL. `access_type=offline` + `prompt=consent` are the
    recipe that makes Google actually issue a refresh_token (without
    them the token endpoint returns only a short-lived access_token)."""
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "access_type": "offline",
        "prompt": "consent",
    }
    return f"{AUTH_URL}?{urllib.parse.urlencode(params)}"


def extract_code(text: str) -> str:
    """Accept either the bare authorization code OR a full redirect URL
    (users paste the whole `http://localhost/?code=...` address bar —
    extract the code param). A pasted CONSENT-URL fragment is a clear,
    concrete error — that URL never contains a code."""
    t = text.strip()
    if "code=" in t:
        seg = t.split("code=", 1)[1]
        seg = seg.split("&", 1)[0].split("#", 1)[0].strip()
        if seg:
            return seg
    _consent_markers = (
        "accounts.google.com",
        "scope=",
        "client_id=",
        "access_type=",
        "prompt=consent",
        "redirect_uri",
    )
    if any(marker in t for marker in _consent_markers):
        raise YouTubeAuthError(
            "that looks like part of the CONSENT url — the authorization "
            "code comes from the REDIRECT url (http://localhost/?code=...) "
            "the browser lands on AFTER you approve. Copy the value after "
            "'code=' from THAT address bar."
        )
    return t


def exchange_code(
    client: httpx.Client,
    *,
    client_id: str,
    client_secret: str,
    code: str,
    redirect_uri: str = DEFAULT_REDIRECT_URI,
    token_url: str = TOKEN_URL,
) -> str:
    """Swap the one-time auth `code` for the credential triple's missing
    piece: the refresh_token. Raises a concrete, redacted
    YouTubeAuthError on every failure — never a raw httpx error."""
    secrets = [s for s in (client_secret, code) if s]
    try:
        r = client.post(
            token_url,
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "code": code,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
        )
    except httpx.HTTPError as e:
        detail = f"token exchange transport: {type(e).__name__}: {e}"
        raise YouTubeAuthError(_redact(detail, secrets)) from None
    if r.status_code != 200:
        body = _redact(r.text[:300], secrets)
        raise YouTubeAuthError(
            f"token exchange HTTP {r.status_code}: {body}"
        )
    try:
        data = r.json()
    except ValueError:
        raise YouTubeAuthError("token exchange returned invalid JSON") from None
    refresh = data.get("refresh_token")
    if not refresh:
        raise YouTubeAuthError(
            "token exchange succeeded but returned NO refresh_token. Google "
            "only issues one together with access_type=offline + "
            "prompt=consent — re-open the consent URL printed by this "
            "command and complete the login. If this Google account "
            "consented to the app before, revoke it at "
            "myaccount.google.com/permissions and retry."
        )
    return str(refresh)


def write_credentials_file(
    path,
    *,
    client_id: str,
    client_secret: str,
    refresh_token: str,
    overwrite: bool = False,
) -> Path:
    """Write the 0600 JSON file `load_youtube` reads. An existing file
    is refused unless `overwrite=True` (never clobber credentials
    silently). Parents are created."""
    p = Path(path).expanduser()
    if p.exists() and not overwrite:
        raise YouTubeAuthError(
            f"credentials file already exists: {p} — pass --force to "
            "replace it (the existing file keeps working as-is)."
        )
    p.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "client_id": client_id,
        "client_secret": client_secret,
        "refresh_token": refresh_token,
    }
    p.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    os.chmod(p, 0o600)
    return p


def run_youtube_auth(
    cfg,
    *,
    client_id: str,
    client_secret: str,
    code: str,
    file: str | None = None,
    client_factory: Callable[[float], httpx.Client] | None = None,
    overwrite: bool = False,
) -> Path:
    """Full bootstrap: resolve the target path (refuse-clobber FIRST —
    a bad re-auth must not burn the pasted code), exchange the code,
    write the file. Returns the written path."""
    raw = file if file is not None else getattr(cfg.posting, "credentials_file", None)
    if not raw:
        raise YouTubeAuthError(
            "no credentials file path — pass --file or set "
            "posting.credentials_file in config.yaml"
        )
    p = Path(str(raw)).expanduser()
    if p.exists() and not overwrite:
        # Same refusal as write_credentials_file, but BEFORE the network.
        raise YouTubeAuthError(
            f"credentials file already exists: {p} — pass --force to "
            "replace it (the existing file keeps working as-is)."
        )
    code = extract_code(code)  # bare code OR full redirect URL paste
    factory = client_factory or (lambda timeout_s: httpx.Client(timeout=timeout_s))
    client = factory(cfg.posting.timeout_s)
    try:
        refresh_token = exchange_code(
            client,
            client_id=client_id,
            client_secret=client_secret,
            code=code,
        )
    finally:
        client.close()
    return write_credentials_file(
        p,
        client_id=client_id,
        client_secret=client_secret,
        refresh_token=refresh_token,
        overwrite=overwrite,
    )
