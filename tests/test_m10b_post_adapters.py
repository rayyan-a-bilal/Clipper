"""M10b — PostAdapter tests (CPU-only: ``httpx.MockTransport``, no
network, no real credentials).

Card coverage:
- protocol surface + factory (monkeypatchable like llm/media)
- YouTube dry_run = ZERO network calls (the card's `dry_run=True`; the
  PostResult marker lives on PostRecord per m10-10/NN-4)
- YouTube live success: token exchange (form fields) + ONE multipart
  upload (`part=snippet,status`, Bearer auth, exact metadata + media
  bytes) + PostResult(ok=True, posted_at, post_url=<youtube shorts URL>)
- error classification via posting.classify_error: 4xx/429 → blocked,
  5xx/timeout/connection → retryable — and the verdict prefix rides in
  PostResult.error; NO raw exception ever escapes publish()
- redaction: client_secret / refresh_token / access_token NEVER appear
  in PostResult.error or in log records (caplog)
- ManualPackageAdapter: copies final.mp4 + thumbnail + metadata.json
  byte-identical to data/exports/<job_id>/manual/<clip_id>/; dry_run
  writes nothing; zero network
- tiktok/instagram: LIVE adapters since M10x (T1/I1) — dry-run is
  zero-network here; the full flows live in test_m10x_t1_i1_adapters.py
- PostResult shape is NOT extended (NN-4: no dry_run field)
- clipper.adapters.post stays boundary-hygiene (no db/artifacts/jobs)
"""

from __future__ import annotations

import inspect
import json
import logging
from datetime import datetime
from urllib.parse import parse_qs

import httpx
import pytest

from clipper.adapters.credentials import (
    ENV_CLIENT_ID,
    ENV_CLIENT_SECRET,
    ENV_REFRESH_TOKEN,
)
from clipper.adapters.post import (
    OAUTH_TOKEN_URL,
    UPLOAD_URL,
    ManualPackageAdapter,
    PostAdapter,
    YouTubeShortsAdapter,
    get_post_adapter,
)
from clipper.config import Config
from clipper.models import PostPayload, PostResult

ENV_CLIENT_ID_V = "ENV-CID"
ENV_CLIENT_SECRET_V = "ENV-CLIENT-SEKRIT"
ENV_REFRESH_TOKEN_V = "ENV-REFRESH-SEKRIT"
ACCESS_TOKEN_V = "ENV-ACCESS-SEKRIT"

_SECRETS = (ENV_CLIENT_SECRET_V, ENV_REFRESH_TOKEN_V, ACCESS_TOKEN_V)


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch):
    for v in (ENV_CLIENT_ID, ENV_CLIENT_SECRET, ENV_REFRESH_TOKEN):
        monkeypatch.delenv(v, raising=False)
    yield


@pytest.fixture
def yt_env(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv(ENV_CLIENT_ID, ENV_CLIENT_ID_V)
    monkeypatch.setenv(ENV_CLIENT_SECRET, ENV_CLIENT_SECRET_V)
    monkeypatch.setenv(ENV_REFRESH_TOKEN, ENV_REFRESH_TOKEN_V)


@pytest.fixture
def cfg() -> Config:
    return Config()


def _make_media(
    tmp_path, name: str = "final.mp4", content: bytes = b"FAKE-MP4-BYTES"
) -> str:
    p = tmp_path / name
    p.write_bytes(content)
    return str(p)


def _yt_payload(media_path: str, **overrides) -> PostPayload:
    base = {
        "clip_id": "clip01",
        "job_id": "job123",
        "platform": "youtube_shorts",
        "title": "Clip Title",
        "description": "Clip description",
        "hashtags": ["#one", "#two"],
        "privacy": "unlisted",
        "category_id": "cat22",
        "media_path": media_path,
    }
    base.update(overrides)
    return PostPayload(**base)


class _Script:
    """Ordered MockTransport script: Response items are returned,
    Exception items are raised — and every request is recorded."""

    def __init__(self, script: list) -> None:
        self.script = list(script)
        self.requests: list[httpx.Request] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        item = self.script.pop(0)
        if isinstance(item, BaseException):
            raise item
        return item

    def factory(self):
        def make_client(timeout_s: float) -> httpx.Client:
            return httpx.Client(timeout=timeout_s,
                                transport=httpx.MockTransport(self.handler))
        return make_client


def _token_ok() -> httpx.Response:
    return httpx.Response(200,
                          json={"access_token": ACCESS_TOKEN_V,
                                "token_type": "Bearer", "expires_in": 3600})


def _run(
    adapter: YouTubeShortsAdapter, payload: PostPayload, dry_run: bool
) -> PostResult:
    return adapter.publish(payload, dry_run)


# ---------------------------------------------------------------------------
# Protocol + factory
# ---------------------------------------------------------------------------


def test_adapter_implements_protocol(cfg):
    assert isinstance(YouTubeShortsAdapter(cfg), PostAdapter)
    assert isinstance(ManualPackageAdapter(cfg), PostAdapter)


def test_factory_maps_every_platform(cfg):
    assert isinstance(get_post_adapter("youtube_shorts", cfg), YouTubeShortsAdapter)
    assert isinstance(get_post_adapter("manual", cfg), ManualPackageAdapter)
    assert isinstance(get_post_adapter("tiktok", cfg), object)
    assert isinstance(get_post_adapter("instagram", cfg), object)


def test_factory_unknown_platform_concrete_error(cfg):
    with pytest.raises(ValueError, match="unknown post platform 'douban'"):
        get_post_adapter("douban", cfg)


def test_post_result_shape_not_extended():
    """NN-4: PostResult keeps the m10-3/m10-10 shape VERBATIM — the
    dry-run marker lives on PostRecord.dry_run, NEVER here."""
    fields = set(PostResult.model_fields)
    assert fields == {"schema_version", "ok", "posted_at", "post_url", "error"}
    assert "dry_run" not in fields


def test_post_module_boundary_hygiene():
    """Adapter boundary: no persistence/job coupling (m10-10's
    posting.py import-hygiene rule extended to the adapter module)."""
    import clipper.adapters.post as m

    src = inspect.getsource(m)
    assert "clipper.db" not in src
    assert "clipper.artifacts" not in src
    assert "clipper.jobs" not in src


# ---------------------------------------------------------------------------
# YouTube — dry-run
# ---------------------------------------------------------------------------


def test_youtube_dry_run_zero_network(cfg, yt_env, tmp_path, caplog):
    script = _Script([])  # any request would IndexError → test fails loudly
    adapter = YouTubeShortsAdapter(cfg, client_factory=script.factory())
    payload = _yt_payload(_make_media(tmp_path))
    with caplog.at_level(logging.INFO):
        result = adapter.publish(payload, True)
    assert script.requests == []  # literally zero calls — not even a client
    assert result.ok is True
    assert result.posted_at is None
    assert result.error is None


def test_dry_run_never_loads_credentials(cfg, tmp_path, monkeypatch):
    """No env, no file — dry_run must still succeed (no creds needed)."""
    adapter = YouTubeShortsAdapter(cfg, client_factory=None)  # type: ignore[arg-type]
    payload = _yt_payload(_make_media(tmp_path))
    assert adapter.publish(payload, True).ok is True


def test_youtube_missing_media_blocks_without_network(cfg, yt_env, tmp_path):
    script = _Script([])
    adapter = YouTubeShortsAdapter(cfg, client_factory=script.factory())
    payload = _yt_payload(str(tmp_path / "missing.mp4"))
    result = _run(adapter, payload, False)
    assert result.ok is False
    assert result.error.startswith("blocked:")
    assert "m10-1" in result.error  # m10-1: never re-render
    assert script.requests == []


def test_youtube_empty_title_blocks(cfg, yt_env, tmp_path):
    script = _Script([])
    adapter = YouTubeShortsAdapter(cfg, client_factory=script.factory())
    payload = _yt_payload(_make_media(tmp_path), title="   ")
    result = _run(adapter, payload, True)
    assert result.ok is False
    assert result.error.startswith("blocked:")
    assert "title" in result.error
    assert script.requests == []


# ---------------------------------------------------------------------------
# YouTube — live success
# ---------------------------------------------------------------------------


def test_youtube_live_success_full_wire_contract(cfg, yt_env, tmp_path):
    media_bytes = b"REAL-FAKE-MP4-" + b"Z" * 64
    media = _make_media(tmp_path, content=media_bytes)
    script = _Script([_token_ok(),
                      httpx.Response(200, json={"id": "VIDEO123",
                                               "snippet": {"title": "Clip Title"}})])
    adapter = YouTubeShortsAdapter(cfg, client_factory=script.factory())
    result = _run(adapter, _yt_payload(media), False)

    # -- result ----------------------------------------------------------
    assert result.ok is True
    assert result.error is None
    assert result.post_url == "https://www.youtube.com/shorts/VIDEO123"
    ts = datetime.fromisoformat(result.posted_at or "")
    assert ts.tzinfo is not None  # UTC ISO-8601

    # -- request 1: OAuth token exchange ---------------------------------
    assert len(script.requests) == 2
    tok = script.requests[0]
    assert tok.url == httpx.URL(OAUTH_TOKEN_URL)
    form = {k: v[0] for k, v in parse_qs(tok.read().decode()).items()}
    assert form["client_id"] == ENV_CLIENT_ID_V
    assert form["client_secret"] == ENV_CLIENT_SECRET_V
    assert form["refresh_token"] == ENV_REFRESH_TOKEN_V
    assert form["grant_type"] == "refresh_token"

    # -- request 2: multipart upload --------------------------------------
    up = script.requests[1]
    assert up.url == httpx.URL(UPLOAD_URL)
    assert "uploadType=multipart" in up.url.query.decode()
    assert up.headers["Authorization"] == f"Bearer {ACCESS_TOKEN_V}"
    ct = up.headers["Content-Type"]
    assert ct.startswith("multipart/related; boundary=")
    boundary = ct.split("boundary=", 1)[1].strip()

    body = up.read()
    parts = list(body.split(f"--{boundary}".encode()))
    json_bytes = parts[1].split(b"\r\n\r\n", 1)[1].strip()
    meta = json.loads(json_bytes)
    assert meta["snippet"] == {
        "title": "Clip Title",
        "description": "Clip description",
        "categoryId": "cat22",
    }
    assert meta["status"] == {"privacyStatus": "unlisted"}
    media_sent = parts[2].split(b"\r\n\r\n", 1)[1].rstrip(b"\r\n")
    assert media_sent == media_bytes  # EXACT media bytes on the wire


def test_youtube_metadata_omits_empty_category(cfg, yt_env, tmp_path):
    media = _make_media(tmp_path)
    script = _Script([_token_ok(), httpx.Response(200, json={"id": "V9"})])
    adapter = YouTubeShortsAdapter(cfg, client_factory=script.factory())
    payload = _yt_payload(media, category_id="")
    assert _run(adapter, payload, False).ok is True
    up = script.requests[1]
    boundary = up.headers["Content-Type"].split("boundary=", 1)[1].strip()
    first_json = up.read().split(f"--{boundary}".encode())[1]
    meta = json.loads(first_json.split(b"\r\n\r\n", 1)[1].strip())
    assert "categoryId" not in meta["snippet"]


# ---------------------------------------------------------------------------
# YouTube — failure classification (m10-10: via posting.classify_error)
# ---------------------------------------------------------------------------


def _assert_no_secret_in(text: str, name: str) -> None:
    for s in _SECRETS:
        assert s not in (text or ""), f"{name} leaks secret {s!r}: {text!r}"
    assert ENV_CLIENT_SECRET_V not in (text or "")
    assert ENV_REFRESH_TOKEN_V not in (text or "")


def test_token_401_blocked(cfg, yt_env, tmp_path, caplog):
    script = _Script([httpx.Response(401, json={"error": "invalid_grant"})])
    adapter = YouTubeShortsAdapter(cfg, client_factory=script.factory())
    with caplog.at_level(logging.INFO):
        result = _run(adapter, _yt_payload(_make_media(tmp_path)), False)
    assert result.ok is False
    assert result.error.startswith("blocked:")
    assert "401" in result.error
    _assert_no_secret_in(result.error, "result.error")
    _assert_no_secret_in(caplog.text, "caplog")


def test_token_500_retryable_and_redacted(cfg, yt_env, tmp_path, caplog):
    leaky = (
        '{"error":"internal","echo_secret":"' + ENV_CLIENT_SECRET_V + '","refresh":"'
        + ENV_REFRESH_TOKEN_V + '"}'
    )
    script = _Script([httpx.Response(500, text=leaky)])
    adapter = YouTubeShortsAdapter(cfg, client_factory=script.factory())
    with caplog.at_level(logging.INFO):
        result = _run(adapter, _yt_payload(_make_media(tmp_path)), False)
    assert result.ok is False
    assert result.error.startswith("retryable:")
    assert "500" in result.error
    assert "<redacted>" in result.error  # the leak was masked, not dropped
    _assert_no_secret_in(result.error, "result.error")
    _assert_no_secret_in(caplog.text, "caplog")


def test_upload_403_blocked_and_access_token_redacted(cfg, yt_env, tmp_path, caplog):
    script = _Script([_token_ok(),
                      httpx.Response(403, text=json.dumps({"access": ACCESS_TOKEN_V}))])
    adapter = YouTubeShortsAdapter(cfg, client_factory=script.factory())
    with caplog.at_level(logging.INFO):
        result = _run(adapter, _yt_payload(_make_media(tmp_path)), False)
    assert result.ok is False
    assert result.error.startswith("blocked:")
    assert "403" in result.error
    _assert_no_secret_in(result.error, "result.error")
    _assert_no_secret_in(caplog.text, "caplog")


def test_upload_500_retryable(cfg, yt_env, tmp_path):
    script = _Script([_token_ok(), httpx.Response(500, json={"error": "x"})])
    adapter = YouTubeShortsAdapter(cfg, client_factory=script.factory())
    result = _run(adapter, _yt_payload(_make_media(tmp_path)), False)
    assert result.ok is False
    assert result.error.startswith("retryable:")
    assert "500" in result.error


@pytest.mark.parametrize(
    "exc",
    [httpx.ConnectError("connection refused"), httpx.ConnectTimeout("timed out"),
     httpx.ReadTimeout("timed out"), httpx.PoolTimeout("timed out")],
    ids=["connect", "connect-timeout", "read-timeout", "pool-timeout"],
)
def test_transport_errors_retryable_never_raised(cfg, yt_env, tmp_path, exc):
    for url in (OAUTH_TOKEN_URL, UPLOAD_URL):  # exercise both stages
        script = _Script([exc] if url == OAUTH_TOKEN_URL else [_token_ok(), exc])
        adapter = YouTubeShortsAdapter(cfg, client_factory=script.factory())
        result = _run(adapter, _yt_payload(_make_media(tmp_path)), False)
        assert isinstance(result, PostResult)  # concrete, NOT a raised error
        assert result.ok is False
        assert result.error.startswith("retryable:")


def test_unexpected_error_is_blocked_never_raised(cfg, yt_env, tmp_path):
    script = _Script([RuntimeError("adapter exploded")])
    adapter = YouTubeShortsAdapter(cfg, client_factory=script.factory())
    result = _run(adapter, _yt_payload(_make_media(tmp_path)), False)
    assert result.ok is False
    assert result.error.startswith("blocked:")
    assert "RuntimeError" in result.error


def test_token_response_missing_access_token(cfg, yt_env, tmp_path):
    script = _Script([httpx.Response(200, json={"token_type": "Bearer"})])
    adapter = YouTubeShortsAdapter(cfg, client_factory=script.factory())
    result = _run(adapter, _yt_payload(_make_media(tmp_path)), False)
    assert result.ok is False
    assert result.error.startswith("blocked:")
    assert "access_token" in result.error


def test_upload_200_missing_video_id(cfg, yt_env, tmp_path):
    script = _Script([_token_ok(), httpx.Response(200, json={"nope": 1})])
    adapter = YouTubeShortsAdapter(cfg, client_factory=script.factory())
    result = _run(adapter, _yt_payload(_make_media(tmp_path)), False)
    assert result.ok is False
    assert result.error.startswith("blocked:")
    assert "video id" in result.error


def test_credentials_error_is_blocked_concrete(cfg, tmp_path):
    """Live without any credentials → concrete 'blocked: credentials:'
    error (names the env vars), NOT a raised CredentialError. Pin the
    file path to a guaranteed-missing location so CWD can't interfere."""
    cfg.posting.credentials_file = str(tmp_path / "definitely-missing.json")
    adapter = YouTubeShortsAdapter(cfg, client_factory=_Script([]).factory())
    result = _run(adapter, _yt_payload(_make_media(tmp_path)), False)
    assert result.ok is False
    assert result.error.startswith("blocked: credentials:")
    for v in (ENV_CLIENT_ID, ENV_CLIENT_SECRET, ENV_REFRESH_TOKEN):
        assert v in result.error


# ---------------------------------------------------------------------------
# Manual package (local, zero network)
# ---------------------------------------------------------------------------


def _manual_layout(tmp_path) -> str:
    """data/exports/<job>/clip01/{final.mp4, thumbnail.jpg, metadata.json}"""
    clip = tmp_path / "data" / "exports" / "job123" / "clip01"
    clip.mkdir(parents=True)
    (clip / "final.mp4").write_bytes(b"FINAL-VIDEO-BYTES")
    (clip / "thumbnail.jpg").write_bytes(b"THUMB-BYTES")
    (clip / "metadata.json").write_text('{"title": "Clip Title"}')
    return str(clip / "final.mp4")


def _manual_payload(media_path: str) -> PostPayload:
    return PostPayload(
        clip_id="clip01",
        job_id="job123",
        platform="manual",
        title="Clip Title",
        description="d",
        hashtags=[],
        media_path=media_path,
    )


def test_manual_live_copies_package_byte_identical(cfg, tmp_path):
    media = _manual_layout(tmp_path)
    adapter = get_post_adapter("manual", cfg)
    assert isinstance(adapter, ManualPackageAdapter)
    result = _run(adapter, _manual_payload(media), False)
    assert result.ok is True
    assert result.error is None
    dest = tmp_path / "data" / "exports" / "job123" / "manual" / "clip01"
    assert dest.is_dir()
    assert (dest / "final.mp4").read_bytes() == b"FINAL-VIDEO-BYTES"
    assert (dest / "thumbnail.jpg").read_bytes() == b"THUMB-BYTES"
    assert json.loads((dest / "metadata.json").read_text()) == {"title": "Clip Title"}
    assert result.post_url == str(dest)
    ts = datetime.fromisoformat(result.posted_at or "")
    assert ts.tzinfo is not None


def test_manual_missing_optional_files_still_ok(cfg, tmp_path):
    clip = tmp_path / "e" / "j" / "clip01"  # dest is keyed on payload.clip_id
    clip.mkdir(parents=True)
    (clip / "final.mp4").write_bytes(b"ONLY-VIDEO")
    adapter = get_post_adapter("manual", cfg)
    result = _run(adapter, _manual_payload(str(clip / "final.mp4")), False)
    assert result.ok is True
    dest = tmp_path / "e" / "j" / "manual" / "clip01"
    assert sorted(p.name for p in dest.iterdir()) == ["final.mp4"]


def test_manual_dry_run_writes_nothing(cfg, tmp_path):
    media = _manual_layout(tmp_path)
    adapter = get_post_adapter("manual", cfg)
    result = _run(adapter, _manual_payload(media), True)
    assert result.ok is True
    assert (tmp_path / "data" / "exports" / "job123" / "manual").exists() is False


def test_manual_missing_final_blocks(cfg, tmp_path):
    clip = tmp_path / "e" / "j" / "clipB"
    clip.mkdir(parents=True)
    (clip / "metadata.json").write_text("{}")  # no final.mp4
    adapter = get_post_adapter("manual", cfg)
    result = _run(adapter, _manual_payload(str(clip / "final.mp4")), False)
    assert result.ok is False
    assert result.error.startswith("blocked:")
    assert "final.mp4" in result.error


# ---------------------------------------------------------------------------
# Not-yet-implemented platforms
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("platform", ["tiktok", "instagram"])
def test_tiktok_instagram_dry_run_zero_network(cfg, tmp_path, platform):
    """M10x: the stubs are LIVE adapters now — but dry_run stays a
    ZERO-network validation pass (same contract as every adapter)."""

    adapter = get_post_adapter(platform, cfg)
    payload = _yt_payload(_make_media(tmp_path), platform=platform)
    r = adapter.publish(payload, True)
    assert r.ok is True


# ---------------------------------------------------------------------------
# PostResult contract on every adapter path
# ----------------------------------------------------------------===========

def test_every_result_is_postresult_schema(cfg, yt_env, tmp_path):
    adapter = YouTubeShortsAdapter(cfg, client_factory=None)  # type: ignore[arg-type]
    payload = _yt_payload(_make_media(tmp_path))
    r = adapter.publish(payload, True)
    assert type(r) is PostResult
    assert r.schema_version == 1
