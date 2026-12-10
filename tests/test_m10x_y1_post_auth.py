"""M10x Y1 — YouTube credential bootstrap tests (CPU-only, no network).

Covers docs/spec/cards/social-posting-2026-12-10.md lane Y1:
- `build_auth_url` — the consent URL carries client_id + the upload
  scopes + offline access + prompt=consent (the refresh-token recipe)
- `exchange_code` — grant_type=authorization_code against a FAKE token
  endpoint (httpx.MockTransport); HTTP failures + a missing
  refresh_token raise a CONCRETE YouTubeAuthError; secrets NEVER appear
  in the message
- `write_credentials_file` — 0600, exact keys, load_youtube reads it
  back (the credentials-channel contract), refuses to clobber an
  existing file without overwrite=True
- `run_youtube_auth` — end-to-end through an injected client factory;
  refuses an existing file BEFORE any network call
- CLI `clipper post-auth youtube` — happy path + clean exit 1
"""

from __future__ import annotations

import json
import os
import stat
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from clipper.adapters import youtube_auth
from clipper.adapters.credentials import (
    ENV_CLIENT_ID,
    ENV_CLIENT_SECRET,
    ENV_REFRESH_TOKEN,
    load_youtube,
)
from clipper.adapters.youtube_auth import (
    DEFAULT_REDIRECT_URI,
    YouTubeAuthError,
    build_auth_url,
    exchange_code,
    run_youtube_auth,
    write_credentials_file,
)
from clipper.config import Config

_ENV_VARS = (ENV_CLIENT_ID, ENV_CLIENT_SECRET, ENV_REFRESH_TOKEN)
CID = "1234-desktop.apps.googleusercontent.com"
CSEC = "GOCSPX-super-secret"
CODE = "4/0AeuB-test-code"
REFRESH = "1//0-refresh-token-value"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch):
    for v in _ENV_VARS:
        monkeypatch.delenv(v, raising=False)
    yield


def _cfg(file: str | None) -> Config:
    cfg = Config()
    cfg.posting.credentials_file = file
    return cfg


def _mock_client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def _ok_token_handler(request: httpx.Request) -> httpx.Response:
    body = parse_qs(request.content.decode())
    assert body["grant_type"] == ["authorization_code"]
    assert body["client_id"] == [CID]
    assert body["client_secret"] == [CSEC]
    assert body["code"] == [CODE]
    assert body["redirect_uri"] == [DEFAULT_REDIRECT_URI]
    return httpx.Response(200, json={"access_token": "at", "refresh_token": REFRESH})


# ---------------------------------------------------------------------------
# build_auth_url (pure)
# ---------------------------------------------------------------------------


def test_build_auth_url_carries_the_offline_consent_recipe():
    url = build_auth_url(CID)
    q = parse_qs(urlparse(url).query)
    assert urlparse(url).netloc == "accounts.google.com"
    assert q["client_id"] == [CID]
    assert q["response_type"] == ["code"]
    assert q["access_type"] == ["offline"]
    assert q["prompt"] == ["consent"]
    assert q["redirect_uri"] == [DEFAULT_REDIRECT_URI]
    scope = q["scope"][0]
    assert "youtube.upload" in scope
    assert "youtube.force-ssl" in scope


# ---------------------------------------------------------------------------
# exchange_code (fake token endpoint)
# ---------------------------------------------------------------------------


def test_exchange_code_returns_refresh_token():
    client = _mock_client(_ok_token_handler)
    token = exchange_code(
        client, client_id=CID, client_secret=CSEC, code=CODE
    )
    assert token == REFRESH


def test_exchange_code_http_error_is_concrete_and_redacted():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            400, json={"error": "invalid_grant", "echo": CSEC}
        )

    client = _mock_client(handler)
    with pytest.raises(YouTubeAuthError) as ei:
        exchange_code(client, client_id=CID, client_secret=CSEC, code=CODE)
    msg = str(ei.value)
    assert "400" in msg
    assert "invalid_grant" in msg
    assert CSEC not in msg  # secret never leaks into the error


def test_exchange_code_missing_refresh_token_explains_the_fix():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"access_token": "at"})

    client = _mock_client(handler)
    with pytest.raises(YouTubeAuthError) as ei:
        exchange_code(client, client_id=CID, client_secret=CSEC, code=CODE)
    msg = str(ei.value)
    assert "refresh_token" in msg
    assert "offline" in msg or "consent" in msg


# ---------------------------------------------------------------------------
# extract_code (paste ergonomics)
# ---------------------------------------------------------------------------


def test_extract_code_accepts_bare_code():
    assert youtube_auth.extract_code(" 4/0AeuB-test-code ") == "4/0AeuB-test-code"


def test_extract_code_pulls_code_from_full_redirect_url():
    url = "http://localhost/?code=4/0AeuB-real&scope=https%3A%2F%2Fx&authuser=0"
    assert youtube_auth.extract_code(url) == "4/0AeuB-real"


def test_extract_code_refuses_consent_url_fragment():
    frag = (
        "https%3A%2F%2Fwww.googleapis.com%2Fauth%2Fyoutube.upload"
        "+https%3A%2F%2Fwww.googleapis.com%2Fauth%2Fyoutube.force-ssl"
        "&access_type=offline&prompt=consent"
    )
    with pytest.raises(YouTubeAuthError) as ei:
        youtube_auth.extract_code(frag)
    assert "CONSENT" in str(ei.value)
    # a full consent URL is caught too
    with pytest.raises(YouTubeAuthError):
        youtube_auth.extract_code(
            f"https://accounts.google.com/o/oauth2/v2/auth?client_id={CID}"
        )


def test_run_youtube_auth_accepts_redirect_url_paste(tmp_path):
    p = tmp_path / "youtube.json"

    def handler(request: httpx.Request) -> httpx.Response:
        body = parse_qs(request.content.decode())
        assert body["code"] == ["4/0AeuB-test-code"]  # extracted, not the URL
        return httpx.Response(200, json={"refresh_token": REFRESH})

    factory = lambda timeout_s: httpx.Client(  # noqa: E731
        transport=httpx.MockTransport(handler), timeout=timeout_s
    )
    out = run_youtube_auth(
        _cfg(str(p)),
        client_id=CID,
        client_secret=CSEC,
        code="http://localhost/?code=4/0AeuB-test-code&scope=x",
        client_factory=factory,
    )
    assert out == p


# ---------------------------------------------------------------------------
# write_credentials_file
# ---------------------------------------------------------------------------


def test_write_credentials_file_is_0600_and_loads_back(tmp_path):
    p = tmp_path / "creds" / "youtube.json"  # parent must be created
    out = write_credentials_file(
        p, client_id=CID, client_secret=CSEC, refresh_token=REFRESH
    )
    assert out == p
    assert stat.S_IMODE(p.stat().st_mode) == 0o600
    data = json.loads(p.read_text())
    assert set(data) == {"client_id", "client_secret", "refresh_token"}
    # The whole point: the credentials channel reads exactly this file.
    creds = load_youtube(_cfg(str(p)))
    assert (creds.client_id, creds.client_secret, creds.refresh_token) == (
        CID,
        CSEC,
        REFRESH,
    )


def test_write_refuses_existing_file_without_overwrite(tmp_path):
    p = tmp_path / "youtube.json"
    write_credentials_file(p, client_id="a", client_secret="b", refresh_token="r")
    with pytest.raises(YouTubeAuthError) as ei:
        write_credentials_file(
            p, client_id=CID, client_secret=CSEC, refresh_token=REFRESH
        )
    assert "--force" in str(ei.value) or "force" in str(ei.value)
    # overwrite=True replaces it
    write_credentials_file(
        p, client_id=CID, client_secret=CSEC, refresh_token=REFRESH, overwrite=True
    )
    data = json.loads(p.read_text())
    assert data["client_id"] == CID
    assert stat.S_IMODE(p.stat().st_mode) == 0o600


# ---------------------------------------------------------------------------
# run_youtube_auth (end-to-end, injected factory)
# ---------------------------------------------------------------------------


def test_run_youtube_auth_end_to_end(tmp_path):
    p = tmp_path / "youtube.json"
    factory = lambda timeout_s: httpx.Client(  # noqa: E731
        transport=httpx.MockTransport(_ok_token_handler), timeout=timeout_s
    )
    out = run_youtube_auth(
        _cfg(str(p)),
        client_id=CID,
        client_secret=CSEC,
        code=CODE,
        client_factory=factory,
    )
    assert out == p
    creds = load_youtube(_cfg(str(p)))
    assert creds.refresh_token == REFRESH


def test_run_youtube_auth_refuses_existing_before_network(tmp_path):
    p = tmp_path / "youtube.json"
    p.write_text("{}")
    os.chmod(p, 0o600)

    def boom(timeout_s):  # must NEVER be called — refusal comes first
        raise AssertionError("network attempted despite existing file")

    with pytest.raises(YouTubeAuthError):
        run_youtube_auth(
            _cfg(str(p)),
            client_id=CID,
            client_secret=CSEC,
            code=CODE,
            client_factory=boom,
        )


# ---------------------------------------------------------------------------
# CLI: clipper post-auth youtube
# ---------------------------------------------------------------------------


def test_cli_post_auth_youtube_happy_path(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from clipper import cli

    p = tmp_path / "youtube.json"
    seen: dict = {}

    def fake_run(cfg, *, client_id, client_secret, code, file=None, **kw):
        seen.update(
            client_id=client_id, client_secret=client_secret, code=code, file=file
        )
        write_credentials_file(
            p, client_id=client_id, client_secret=client_secret, refresh_token=REFRESH
        )
        return p

    monkeypatch.setattr(youtube_auth, "run_youtube_auth", fake_run)
    result = CliRunner().invoke(
        cli.app,
        [
            "post-auth",
            "youtube",
            "--client-id",
            CID,
            "--client-secret",
            CSEC,
            "--file",
            str(p),
        ],
        input=f"{CODE}\n",
    )
    assert result.exit_code == 0, result.output
    assert seen["code"] == CODE
    assert seen["client_id"] == CID
    # the consent URL is printed (so the user can open it)
    assert "accounts.google.com" in result.output
    # secrets NEVER echoed by the PROGRAM (the auth code itself appears
    # only as CliRunner echoing the user's own typed prompt input — in a
    # real terminal the user types it; the program never re-prints it).
    assert CSEC not in result.output
    assert REFRESH not in result.output


def test_cli_print_url_flag_emits_only_the_url():
    from typer.testing import CliRunner

    from clipper import cli

    result = CliRunner().invoke(
        cli.app, ["post-auth", "youtube", "--client-id", CID, "--print-url"]
    )
    assert result.exit_code == 0, result.output
    assert "response_type=code" in result.output
    assert CSEC not in result.output


def test_cli_post_auth_youtube_error_exits_1(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from clipper import cli

    def fake_run(cfg, **kw):
        raise YouTubeAuthError("token exchange HTTP 400: invalid_grant")

    monkeypatch.setattr(youtube_auth, "run_youtube_auth", fake_run)
    result = CliRunner().invoke(
        cli.app,
        [
            "post-auth",
            "youtube",
            "--client-id",
            CID,
            "--client-secret",
            CSEC,
            "--file",
            str(tmp_path / "x.json"),
        ],
        input=f"{CODE}\n",
    )
    assert result.exit_code == 1
    assert "invalid_grant" in result.output
