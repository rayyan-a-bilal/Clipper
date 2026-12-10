"""M10x (T1) — TikTok credential bootstrap
(docs/spec/cards/social-posting-2026-12-10.md lane T1).

Same shape as the YouTube bootstrap (`youtube_auth.py`): print the
TikTok authorize URL → the user opens it, approves with the target
account (a TESTER-linked account in dev mode — no app review needed),
pastes the `code` from the redirect address bar → this module swaps it
for the credential triple and writes the 0600 JSON file
`adapters/credentials.py::load_tiktok` reads (keys: client_key /
client_secret / refresh_token + optional open_id).

Rules bound by the record (identical discipline to Y1):
- httpx ONLY — zero new dependencies.
- CPU tests: injectable `client_factory` (MockTransport in tests).
- Secrets never logged/echoed (`CredentialError` messages are redacted).
- Written file is 0600; an existing file is REFUSED unless
  overwrite=True — and the refusal happens BEFORE any network call.
- The one-time `code` extraction reuses `youtube_auth.extract_code`
  (bare code OR full redirect URL paste; consent-URL fragments refused
  with a concrete error — TikTok redirects have the same shape).
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from urllib.parse import urlencode

import httpx

from clipper.adapters.credentials import REDACTED, CredentialError, write_secrets_file
from clipper.adapters.youtube_auth import extract_code

# Platform endpoints (module constants — stable for tests + the record).
AUTHORIZE_URL = "https://www.tiktok.com/v2/auth/authorize/"
# The token endpoint the adapter refreshes against (single source).
TOKEN_URL = "https://open.tiktokapis.com/v2/oauth/token/"

# Loopback redirect: nothing listens here. TikTok redirects the browser
# to a http://localhost URL that fails to load — the user copies the
# `code` parameter from the address bar (same lesson as Y1). Register
# the EXACT value below as the app's redirect URI in the developer portal.
DEFAULT_REDIRECT_URI = "http://localhost"

# Minimum scopes for Direct Post: who you are + posting rights.
DEFAULT_SCOPES = ("user.info.basic", "video.publish")


def _redact(text: str, secrets: list[str]) -> str:
    out = text
    for secret in secrets:
        if secret:
            out = out.replace(secret, REDACTED)
    return out


def build_auth_url(
    client_key: str,
    redirect_uri: str = DEFAULT_REDIRECT_URI,
    state: str = "clipper-post-auth",
    scopes: tuple[str, ...] = DEFAULT_SCOPES,
) -> str:
    """The TikTok authorize URL. The redirect_uri MUST match one
    registered on the app exactly, or TikTok refuses before the user
    ever sees a consent screen."""
    params = {
        "client_key": client_key,
        "response_type": "code",
        "scope": ",".join(scopes),
        "redirect_uri": redirect_uri,
        "state": state,
    }
    return f"{AUTHORIZE_URL}?{urlencode(params)}"


def exchange_code(
    client: httpx.Client,
    *,
    client_key: str,
    client_secret: str,
    code: str,
    redirect_uri: str = DEFAULT_REDIRECT_URI,
    token_url: str = TOKEN_URL,
) -> dict[str, str]:
    """Swap the one-time auth `code` for the credential triple. Returns
    a dict with at least refresh_token (plus open_id when given).
    Raises a concrete, redacted CredentialError on every failure."""
    secrets = [s for s in (client_secret, code) if s]
    try:
        r = client.post(
            token_url,
            data={
                "client_key": client_key,
                "client_secret": client_secret,
                "code": code,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
        )
    except httpx.HTTPError as e:
        detail = f"token exchange transport: {type(e).__name__}: {e}"
        raise CredentialError(_redact(detail, secrets)) from None
    if r.status_code != 200:
        body = _redact(r.text[:300], secrets)
        raise CredentialError(f"token exchange HTTP {r.status_code}: {body}")
    try:
        raw = r.json()
    except ValueError:
        raise CredentialError("token exchange returned invalid JSON") from None
    # TikTok answers top-level or wrapped in "data" depending on the
    # endpoint generation — accept both.
    data = (
        raw.get("data")
        if isinstance(raw, dict) and isinstance(raw.get("data"), dict)
        else raw
    )
    refresh = (data or {}).get("refresh_token")
    if not refresh:
        raise CredentialError(
            "token exchange succeeded but returned NO refresh_token. "
            "Check the app's scopes include video.publish and the "
            "account consented with the user.info.basic scope — then "
            "re-run this command for a fresh code."
        )
    out = {
        "client_key": client_key,
        "client_secret": client_secret,
        "refresh_token": str(refresh),
    }
    if (data or {}).get("open_id"):
        out["open_id"] = str(data["open_id"])
    return out


def run_tiktok_auth(
    cfg,
    *,
    client_key: str,
    client_secret: str,
    code: str,
    redirect_uri: str = DEFAULT_REDIRECT_URI,
    file: str | None = None,
    client_factory: Callable[[float], httpx.Client] | None = None,
    overwrite: bool = False,
) -> Path:
    """Full bootstrap: resolve the target path (refuse-clobber FIRST —
    a bad re-auth must not burn the pasted code), exchange the code,
    write the 0600 file. Returns the written path."""
    raw = (
        file
        if file is not None
        else getattr(cfg.posting, "tiktok_credentials_file", None)
    )
    if not raw:
        raise CredentialError(
            "no credentials file path — pass --file or set "
            "posting.tiktok_credentials_file in config.yaml"
        )
    p = Path(str(raw)).expanduser()
    if p.exists() and not overwrite:
        raise CredentialError(
            f"credentials file already exists: {p} — pass --force to "
            "replace it (the existing file keeps working as-is)."
        )
    code = extract_code(code)  # bare code OR full redirect URL paste
    factory = client_factory or (lambda timeout_s: httpx.Client(timeout=timeout_s))
    client = factory(cfg.posting.timeout_s)
    try:
        values = exchange_code(
            client,
            client_key=client_key,
            client_secret=client_secret,
            code=code,
            redirect_uri=redirect_uri,
        )
    finally:
        client.close()
    return write_secrets_file(p, values, overwrite=overwrite)
