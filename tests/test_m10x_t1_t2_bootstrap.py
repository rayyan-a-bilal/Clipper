"""M10x (T1/I1) — TikTok OAuth bootstrap + Instagram token store tests.

CPU-only: the token exchange goes through httpx.MockTransport; the CLI
tests use typer's CliRunner with the run functions monkeypatched (the
Y1 pattern). The Instagram command is a pure 0600-file writer (no
network by contract — asserted here).
"""

from __future__ import annotations

import json
import stat
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from clipper.adapters import tiktok_auth
from clipper.adapters.credentials import CredentialError, load_tiktok
from clipper.adapters.tiktok_auth import (
    AUTHORIZE_URL,
    DEFAULT_SCOPES,
    TOKEN_URL,
    build_auth_url,
    exchange_code,
    run_tiktok_auth,
)
from clipper.config import Config

CK = "ttck-client-key"
CSEC = "ttck-client-secret"
CODE = "ttck-once-code"
REFRESH = "ttck-refresh-token"
OPEN_ID = "7301234567890"


def _client(script: list) -> httpx.Client:
    def handler(request: httpx.Request) -> httpx.Response:
        item = script.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item

    return httpx.Client(transport=httpx.MockTransport(handler))


# ---------------------------------------------------------------------------
# Pure: build_auth_url
# ---------------------------------------------------------------------------


def test_build_auth_url_shape():
    url = build_auth_url(CK, redirect_uri="http://localhost")
    parsed = urlparse(url)
    assert parsed.scheme == "https"
    assert f"{parsed.netloc}{parsed.path}" == "www.tiktok.com/v2/auth/authorize/"
    q = parse_qs(parsed.query)
    assert q["client_key"] == [CK]
    assert q["response_type"] == ["code"]
    assert q["scope"] == [",".join(DEFAULT_SCOPES)]
    assert q["redirect_uri"] == ["http://localhost"]
    assert q["state"]


# ---------------------------------------------------------------------------
# exchange_code (MockTransport)
# ---------------------------------------------------------------------------


def test_exchange_code_urlencoded_form_and_result():
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(
            200,
            json={
                "open_id": OPEN_ID,
                "access_token": "short-lived",
                "expires_in": 86400,
                "refresh_token": REFRESH,
                "refresh_expire_in": 31536000,
                "scope": "user.info.basic,video.publish",
            },
        )

    client = httpx.Client(transport=httpx.MockTransport(handler))
    out = exchange_code(
        client, client_key=CK, client_secret=CSEC, code=CODE, token_url=TOKEN_URL
    )
    assert out["refresh_token"] == REFRESH
    assert out["open_id"] == OPEN_ID
    assert out["client_key"] == CK
    assert str(seen[0].url) == TOKEN_URL
    form = {k: v[0] for k, v in parse_qs(seen[0].content.decode()).items()}
    assert form["grant_type"] == "authorization_code"
    assert form["code"] == CODE
    assert form["client_key"] == CK
    assert form["client_secret"] == CSEC


def test_exchange_code_data_wrapped_response_accepted():
    client = _client(
        [
            httpx.Response(
                200, json={"data": {"refresh_token": REFRESH, "open_id": OPEN_ID}}
            )
        ]
    )
    out = exchange_code(client, client_key=CK, client_secret=CSEC, code=CODE)
    assert out["refresh_token"] == REFRESH


def test_exchange_code_http_error_concrete_and_redacted():
    client = _client([httpx.Response(400, json={"error": f"bad {CSEC}"})])
    with pytest.raises(CredentialError) as ei:
        exchange_code(client, client_key=CK, client_secret=CSEC, code=CODE)
    assert "HTTP 400" in str(ei.value)
    assert CSEC not in str(ei.value)


def test_exchange_code_missing_refresh_explains():
    client = _client([httpx.Response(200, json={"access_token": "x"})])
    with pytest.raises(CredentialError, match="refresh_token"):
        exchange_code(client, client_key=CK, client_secret=CSEC, code=CODE)


def test_exchange_code_transport_retry_concrete():
    client = _client([httpx.ConnectError("no route")])
    with pytest.raises(CredentialError, match="transport"):
        exchange_code(client, client_key=CK, client_secret=CSEC, code=CODE)


# ---------------------------------------------------------------------------
# run_tiktok_auth end-to-end + refuse-clobber ordering
# ---------------------------------------------------------------------------


@pytest.fixture
def cfg(tmp_path) -> Config:
    c = Config()
    c.posting.tiktok_credentials_file = str(tmp_path / "tiktok.json")
    return c


def test_run_tiktok_auth_end_to_end(cfg):
    client = _client(
        [httpx.Response(200, json={"refresh_token": REFRESH, "open_id": OPEN_ID})]
    )
    p = run_tiktok_auth(
        cfg,
        client_key=CK,
        client_secret=CSEC,
        code=f"http://localhost/?code={CODE}&state=clipper-post-auth",
        client_factory=lambda _t: client,
    )
    assert p.is_file()
    assert stat.S_IMODE(p.stat().st_mode) == 0o600
    stored = json.loads(p.read_text())
    assert stored["refresh_token"] == REFRESH
    assert stored["open_id"] == OPEN_ID
    # loads back through the real loader
    assert load_tiktok(cfg).require("refresh_token") == REFRESH


def test_run_tiktok_auth_refuses_existing_before_network(cfg, tmp_path):
    p = tmp_path / "tiktok.json"
    p.write_text("{}")
    p.chmod(0o600)
    called = False

    def factory(_t):
        nonlocal called
        called = True
        raise AssertionError("must refuse BEFORE any client construction")

    with pytest.raises(CredentialError, match="--force"):
        run_tiktok_auth(
            cfg, client_key=CK, client_secret=CSEC, code=CODE, client_factory=factory
        )
    assert not called


# ---------------------------------------------------------------------------
# CLI: post-auth tiktok / post-auth instagram
# ---------------------------------------------------------------------------


def test_cli_post_auth_tiktok_happy_path(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from clipper import cli

    p = tmp_path / "tiktok.json"
    seen: dict = {}

    def fake_run(cfg, *, client_key, client_secret, code, **kw):
        seen.update(client_key=client_key, code=code)
        from clipper.adapters.credentials import write_secrets_file

        return write_secrets_file(
            p,
            {
                "client_key": client_key,
                "client_secret": client_secret,
                "refresh_token": REFRESH,
            },
            overwrite=kw.get("overwrite", False),
        )

    monkeypatch.setattr(tiktok_auth, "run_tiktok_auth", fake_run)
    result = CliRunner().invoke(
        cli.app,
        [
            "post-auth", "tiktok",
            "--client-key", CK, "--client-secret", CSEC, "--file", str(p),
        ],
        input=f"{CODE}\n",
    )
    assert result.exit_code == 0, result.output
    assert seen["client_key"] == CK
    assert "tiktok.com/v2/auth/authorize" in result.output  # consent URL printed
    assert CSEC not in result.output
    assert REFRESH not in result.output


def test_cli_post_auth_tiktok_print_url():
    from typer.testing import CliRunner

    from clipper import cli

    result = CliRunner().invoke(
        cli.app, ["post-auth", "tiktok", "--client-key", CK, "--print-url"]
    )
    assert result.exit_code == 0, result.output
    assert AUTHORIZE_URL.split("/v2/")[0] in result.output
    assert f"scope={','.join(DEFAULT_SCOPES)}".replace(",", "%2C") in result.output


def test_cli_post_auth_tiktok_error_exits_1(tmp_path, monkeypatch):
    from typer.testing import CliRunner

    from clipper import cli

    def fake_run(cfg, **kw):
        raise CredentialError("token exchange HTTP 400: invalid_grant")

    monkeypatch.setattr(tiktok_auth, "run_tiktok_auth", fake_run)
    result = CliRunner().invoke(
        cli.app,
        [
            "post-auth", "tiktok",
            "--client-key", CK, "--client-secret", CSEC,
            "--file", str(tmp_path / "t.json"),
        ],
        input=f"{CODE}\n",
    )
    assert result.exit_code == 1
    assert "invalid_grant" in result.output


def test_cli_post_auth_instagram_writes_0600_and_is_network_free(tmp_path):
    from typer.testing import CliRunner

    from clipper import cli

    p = tmp_path / "instagram.json"
    result = CliRunner().invoke(
        cli.app,
        [
            "post-auth", "instagram",
            "--access-token", "IG-token", "--ig-user-id", "1784",
            "--file", str(p),
        ],
    )
    assert result.exit_code == 0, result.output
    assert stat.S_IMODE(p.stat().st_mode) == 0o600
    assert json.loads(p.read_text())["ig_user_id"] == "1784"
    # refuse-clobber on re-run
    result2 = CliRunner().invoke(
        cli.app,
        [
            "post-auth", "instagram",
            "--access-token", "IG-token", "--ig-user-id", "1784",
            "--file", str(p),
        ],
    )
    assert result2.exit_code == 1
    assert "--force" in result2.output
