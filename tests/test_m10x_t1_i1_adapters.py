"""M10x (T1/I1) — TikTok + Instagram live adapters, CPU-only.

``httpx.MockTransport`` scripts stand in for both platforms (and the
R2 media host) — the suite never touches the network, GPU, or real
credentials.

TikTok (T1): token refresh (form fields + ROTATED-refresh persistence
back to the 0600 file), FILE_UPLOAD init (privacy mapping, size cap),
PUT upload with Content-Range, status polling (PUBLISH_COMPLETE /
FAILED / exhaustion→retryable), API-level error codes→blocked,
redaction of client_secret/refresh_token/access_token.

Instagram (I1): R2 signed PUT (x-amz-content-sha256 + Authorization),
presigned video_url into the REELS container, caption building,
container status polling (FINISHED / ERROR→blocked / exhaustion→
retryable), media_publish, permalink, best-effort R2 DELETE cleanup.

Shared contract: dry_run = ZERO network (no client constructed);
every failure returns PostResult(ok=False, error="<verdict>: ...");
no raw exception escapes publish(); PostResult shape unchanged.
"""

from __future__ import annotations

import hashlib
import json
import logging
import stat
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import httpx
import pytest

from clipper.adapters.post import (
    GRAPH_BASE,
    TIKTOK_TOKEN_URL,
    InstagramAdapter,
    PostAdapter,
    TikTokAdapter,
    _ig_caption,
    _tiktok_privacy,
    get_post_adapter,
)
from clipper.config import Config
from clipper.models import PostPayload, PostResult

TT_KEY = "tt-client-key-SEKRIT"
TT_SECRET = "tt-client-secret-SEKRIT"
TT_REFRESH = "tt-refresh-SEKRIT"
TT_ACCESS = "tt-access-token-SEKRIT"
TT_ROTATED = "tt-refresh-ROTATED-SEKRIT"
IG_TOKEN = "IG-token-SEKRIT"
R2_AK = "r2-access-key-SEKRIT"
R2_SK = "r2-secret-key-SEKRIT"
MEDIA = b"TIKTOK-FAKE-MP4"


@pytest.fixture
def cfg(tmp_path) -> Config:
    c = Config()
    tt = tmp_path / "tiktok.json"
    tt.write_text(
        json.dumps(
            {
                "client_key": TT_KEY,
                "client_secret": TT_SECRET,
                "refresh_token": TT_REFRESH,
            }
        )
    )
    tt.chmod(0o600)
    ig = tmp_path / "instagram.json"
    ig.write_text(json.dumps({"access_token": IG_TOKEN, "ig_user_id": "17841400"}))
    ig.chmod(0o600)
    r2 = tmp_path / "r2.json"
    r2.write_text(
        json.dumps(
            {
                "account_id": "acct42",
                "access_key_id": R2_AK,
                "secret_access_key": R2_SK,
                "bucket": "clipper-media",
            }
        )
    )
    r2.chmod(0o600)
    c.posting.tiktok_credentials_file = str(tt)
    c.posting.instagram_credentials_file = str(ig)
    c.posting.r2_credentials_file = str(r2)
    return c


class _Script:
    def __init__(self, script: list) -> None:
        self.script = list(script)
        self.requests: list[httpx.Request] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        item = self.script.pop(0)
        if isinstance(item, BaseException):
            raise item
        if callable(item):
            return item(request)
        return item

    def factory(self):
        def make(timeout_s: float) -> httpx.Client:
            return httpx.Client(
                timeout=timeout_s, transport=httpx.MockTransport(self.handler)
            )

        return make


def _payload(tmp_path, platform: str, media: bytes = MEDIA, **over) -> PostPayload:
    p = tmp_path / "final.mp4"
    p.write_bytes(media)
    base = {
        "clip_id": "job7-clip01",
        "job_id": "job7",
        "platform": platform,
        "title": "Demo Clip",
        "description": "A test clip",
        "hashtags": ["#demo"],
        "privacy": "private",
        "media_path": str(p),
    }
    base.update(over)
    return PostPayload(**base)


def _tt_token_resp(rotated: bool = False) -> httpx.Response:
    body = {"access_token": TT_ACCESS, "expires_in": 86400}
    if rotated:
        body["refresh_token"] = TT_ROTATED
        body["open_id"] = "7301-open-id"
    return httpx.Response(200, json=body)


def _tt_init(
    publish_id: str = "v_pub_file~v2-1.99",
    url: str = "https://open-upload.tiktokapis.com/video/?upload_id=x&upload_token=y",
):
    return httpx.Response(
        200,
        json={
            "error": {"code": "ok"},
            "data": {"publish_id": publish_id, "upload_url": url},
        },
    )


def _tt_status(status: str, post_id: str = "7412345678901") -> httpx.Response:
    data: dict = {"status": status}
    if status == "PUBLISH_COMPLETE":
        data["publicaly_available_post_id"] = [post_id]
    if status == "FAILED":
        data["fail_reason"] = "content_check_failed"
    return httpx.Response(200, json={"error": {"code": "ok"}, "data": data})


def _tt_adapter(cfg, script) -> TikTokAdapter:
    return TikTokAdapter(
        cfg, client_factory=script.factory(), status_attempts=3, status_interval_s=0.0
    )


# ---------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------


def test_tiktok_privacy_mapping():
    assert _tiktok_privacy("public") == "PUBLIC_TO_EVERYONE"
    assert _tiktok_privacy("PUBLIC") == "PUBLIC_TO_EVERYONE"
    for p in ("private", "unlisted", "", None, "weird"):
        assert _tiktok_privacy(p) == "SELF_ONLY"


def test_ig_caption_prefers_description_appends_tags_and_caps():
    p = PostPayload(
        clip_id="c", job_id="j", platform="instagram", title="T",
        description="Body text", hashtags=["#a", "#b"], privacy="private",
        media_path="/nonexistent",
    )
    assert _ig_caption(p) == "Body text\n\n#a #b"
    long = PostPayload(
        clip_id="c", job_id="j", platform="instagram", title="",
        description="x" * 3000, hashtags=[], privacy="private",
        media_path="/nonexistent",
    )
    assert len(_ig_caption(long)) == 2200
    empty = PostPayload(
        clip_id="c", job_id="j", platform="instagram", title="Only Title",
        description="   ", hashtags=["#t"], privacy="private",
        media_path="/nonexistent",
    )
    assert _ig_caption(empty) == "Only Title\n\n#t"


# ---------------------------------------------------------------------------
# TikTok — protocol + dry run
# ---------------------------------------------------------------------------


def test_tiktok_implements_protocol(cfg):
    assert isinstance(get_post_adapter("tiktok", cfg), TikTokAdapter)
    assert isinstance(TikTokAdapter(cfg), PostAdapter)


def test_tiktok_dry_run_zero_network(cfg, tmp_path):
    script = _Script([])  # any request → IndexError → loud failure
    payload = _payload(tmp_path, "tiktok")
    r = _tt_adapter(cfg, script).publish(payload, True)
    assert script.requests == []
    assert r.ok is True


def test_tiktok_missing_media_blocks(cfg, tmp_path):
    script = _Script([])
    payload = _payload(tmp_path, "tiktok")
    r = _tt_adapter(cfg, script).publish(
        payload.model_copy(update={"media_path": "/nope.mp4"}), False
    )
    assert not r.ok and r.error.startswith("blocked:")
    assert script.requests == []


# ---------------------------------------------------------------------------
# TikTok — live success
# ---------------------------------------------------------------------------


def test_tiktok_live_success_full_flow(cfg, tmp_path):
    script = _Script(
        [
            _tt_token_resp(),
            _tt_init(),
            httpx.Response(200, json={"data": {"received_bytes": len(MEDIA)}}),
            _tt_status("PROCESSING_UPLOAD"),
            _tt_status("PUBLISH_COMPLETE"),
            httpx.Response(200, json={"data": {"creator_username": "rbilal_demo"}}),
        ]
    )
    payload = _payload(tmp_path, "tiktok")
    r = _tt_adapter(cfg, script).publish(payload, False)
    assert r.ok is True
    assert r.post_url == "https://www.tiktok.com/@rbilal_demo/video/7412345678901"
    assert r.posted_at

    token_req, init_req, upload_req, status_req = (
        script.requests[0], script.requests[1], script.requests[2], script.requests[3]
    )
    # token refresh: urlencoded form with all four fields
    assert str(token_req.url) == TIKTOK_TOKEN_URL
    form = parse_qs(token_req.content.decode())
    assert form["client_key"] == [TT_KEY]
    assert form["client_secret"] == [TT_SECRET]
    assert form["grant_type"] == ["refresh_token"]
    assert form["refresh_token"] == [TT_REFRESH]
    # init: Bearer + FILE_UPLOAD shape + privacy mapping (private→SELF_ONLY)
    assert init_req.headers["authorization"] == f"Bearer {TT_ACCESS}"
    init_body = json.loads(init_req.content)
    assert init_body["post_info"]["privacy_level"] == "SELF_ONLY"
    assert init_body["post_info"]["title"] == "Demo Clip"
    assert init_body["source_info"] == {
        "source": "FILE_UPLOAD",
        "video_size": len(MEDIA),
        "chunk_size": len(MEDIA),
        "total_chunk_count": 1,
    }
    # upload: PUT with Content-Range + raw bytes
    assert upload_req.method == "PUT"
    expected_range = f"bytes 0-{len(MEDIA) - 1}/{len(MEDIA)}"
    assert upload_req.headers["content-range"] == expected_range
    assert upload_req.content == MEDIA
    # status poll payload
    assert json.loads(status_req.content) == {"publish_id": "v_pub_file~v2-1.99"}


def test_tiktok_public_privacy_maps_public(cfg, tmp_path):
    script = _Script(
        [
            _tt_token_resp(),
            _tt_init(),
            httpx.Response(200, json={}),
            _tt_status("PUBLISH_COMPLETE"),
            httpx.Response(200, json={"data": {}}),
        ]
    )
    payload = _payload(tmp_path, "tiktok", privacy="public")
    r = _tt_adapter(cfg, script).publish(payload, False)
    assert r.ok
    init_body = json.loads(script.requests[1].content)
    assert init_body["post_info"]["privacy_level"] == "PUBLIC_TO_EVERYONE"


def test_tiktok_rotated_refresh_token_persisted(cfg, tmp_path):
    script = _Script(
        [
            _tt_token_resp(rotated=True),
            _tt_init(),
            httpx.Response(200, json={}),
            _tt_status("PUBLISH_COMPLETE"),
            httpx.Response(200, json={"data": {}}),
        ]
    )
    payload = _payload(tmp_path, "tiktok")
    r = _tt_adapter(cfg, script).publish(payload, False)
    assert r.ok
    stored = json.loads(
        open(cfg.posting.tiktok_credentials_file, encoding="utf-8").read()
    )
    assert stored["refresh_token"] == TT_ROTATED
    assert stored["open_id"] == "7301-open-id"
    p = Path(cfg.posting.tiktok_credentials_file)
    assert stat.S_IMODE(p.stat().st_mode) == 0o600


def test_tiktok_no_username_fallback_url(cfg, tmp_path):
    script = _Script(
        [
            _tt_token_resp(),
            _tt_init(),
            httpx.Response(200, json={}),
            _tt_status("PUBLISH_COMPLETE"),
            httpx.Response(500, text="boom"),  # creator_info best-effort fails
        ]
    )
    payload = _payload(tmp_path, "tiktok")
    r = _tt_adapter(cfg, script).publish(payload, False)
    assert r.ok and r.post_url == "https://www.tiktok.com/video/7412345678901"


def test_tiktok_complete_without_post_id_uses_publish_marker(cfg, tmp_path):
    script = _Script(
        [
            _tt_token_resp(),
            _tt_init(),
            httpx.Response(200, json={}),
            httpx.Response(
                200,
                json={"error": {"code": "ok"}, "data": {"status": "PUBLISH_COMPLETE"}},
            ),
            httpx.Response(200, json={"data": {}}),
        ]
    )
    payload = _payload(tmp_path, "tiktok")
    r = _tt_adapter(cfg, script).publish(payload, False)
    assert r.ok and r.post_url == "tiktok-publish:v_pub_file~v2-1.99"


# ---------------------------------------------------------------------------
# TikTok — failure classification + redaction
# ---------------------------------------------------------------------------


def test_tiktok_token_refresh_blocked_on_400(cfg, tmp_path, caplog):
    script = _Script(
        [
            httpx.Response(
                400,
                json={
                    "error": {"error_description": "bad secret", "error": TT_SECRET}
                },
            )
        ]
    )
    payload = _payload(tmp_path, "tiktok")
    with caplog.at_level(logging.WARNING):
        r = _tt_adapter(cfg, script).publish(payload, False)
    assert r.error.startswith("blocked:")
    assert "HTTP 400" in r.error
    assert TT_SECRET not in r.error and TT_SECRET not in caplog.text


def test_tiktok_token_refresh_retryable_on_5xx(cfg, tmp_path):
    script = _Script([httpx.Response(503, text="down")])
    r = _tt_adapter(cfg, script).publish(_payload(tmp_path, "tiktok"), False)
    assert r.error.startswith("retryable:")


def test_tiktok_api_level_error_code_is_blocked(cfg, tmp_path):
    script = _Script(
        [
            _tt_token_resp(),
            httpx.Response(
                200,
                json={
                    "error": {
                        "code": "access_token_invalid",
                        "message": "token gone",
                        "log_id": "LOG123",
                    },
                    "data": None,
                },
            ),
        ]
    )
    r = _tt_adapter(cfg, script).publish(_payload(tmp_path, "tiktok"), False)
    assert r.error.startswith("blocked:")
    assert "access_token_invalid" in r.error and "LOG123" in r.error


def test_tiktok_publish_failed_reason_blocks(cfg, tmp_path):
    script = _Script(
        [
            _tt_token_resp(),
            _tt_init(),
            httpx.Response(200, json={}),
            _tt_status("FAILED"),
        ]
    )
    r = _tt_adapter(cfg, script).publish(_payload(tmp_path, "tiktok"), False)
    assert r.error.startswith("blocked:")
    assert "content_check_failed" in r.error


def test_tiktok_poll_exhaustion_is_retryable(cfg, tmp_path):
    script = _Script(
        [_tt_token_resp(), _tt_init(), httpx.Response(200, json={})]
        + [_tt_status("PROCESSING_UPLOAD") for _ in range(3)]
    )
    r = _tt_adapter(cfg, script).publish(_payload(tmp_path, "tiktok"), False)
    assert r.error.startswith("retryable:")
    assert "still processing" in r.error


def test_tiktok_upload_http_error_blocked(cfg, tmp_path):
    script = _Script([_tt_token_resp(), _tt_init(), httpx.Response(403, text="nope")])
    r = _tt_adapter(cfg, script).publish(_payload(tmp_path, "tiktok"), False)
    assert r.error.startswith("blocked:")
    assert "upload HTTP 403" in r.error


def test_tiktok_oversize_media_blocked(cfg, tmp_path):
    script = _Script([_tt_token_resp()])
    payload = _payload(tmp_path, "tiktok", media=b"x" * 10)
    import clipper.adapters.post as m

    monkey = getattr(m, "TIKTOK_MAX_DIRECT_BYTES", None)
    assert monkey == 64 * 1024 * 1024
    # patch the cap for the test instead of writing 64MB (payload is 10 bytes)
    m.TIKTOK_MAX_DIRECT_BYTES = 5
    try:
        r = _tt_adapter(cfg, script).publish(payload, False)
    finally:
        m.TIKTOK_MAX_DIRECT_BYTES = 64 * 1024 * 1024
    assert r.error.startswith("blocked:")
    assert "single-chunk" in r.error
    assert len(script.requests) == 1  # refused before init


def test_tiktok_missing_credentials_blocked(cfg, tmp_path):
    cfg.posting.tiktok_credentials_file = "/nope/tiktok.json"
    script = _Script([])
    r = _tt_adapter(cfg, script).publish(_payload(tmp_path, "tiktok"), False)
    assert r.error.startswith("blocked: credentials:")
    assert script.requests == []


def test_tiktok_transport_error_retryable(cfg, tmp_path):
    script = _Script([httpx.ConnectError("dns down")])
    r = _tt_adapter(cfg, script).publish(_payload(tmp_path, "tiktok"), False)
    assert r.error.startswith("retryable:")


# ---------------------------------------------------------------------------
# Instagram — protocol + dry run
# ---------------------------------------------------------------------------


def test_instagram_implements_protocol(cfg):
    assert isinstance(get_post_adapter("instagram", cfg), InstagramAdapter)


def test_instagram_dry_run_zero_network(cfg, tmp_path):
    script = _Script([])
    payload = _payload(tmp_path, "instagram")
    r = InstagramAdapter(
        cfg, client_factory=script.factory(), status_attempts=2, status_interval_s=0.0
    ).publish(payload, True)
    assert script.requests == []
    assert r.ok is True


def _ig_adapter(cfg, script) -> InstagramAdapter:
    return InstagramAdapter(
        cfg, client_factory=script.factory(), status_attempts=3, status_interval_s=0.0
    )


def _graph_ok(obj: dict) -> httpx.Response:
    return httpx.Response(200, json=obj)


def _ig_full_script(post_id: str = "1790001"):
    return _Script(
        [
            httpx.Response(200),  # R2 PUT
            _graph_ok({"id": "container_9"}),  # container create
            _graph_ok({"status_code": "FINISHED"}),  # container status
            _graph_ok({"id": post_id}),  # media_publish
            _graph_ok(
                {"permalink": "https://www.instagram.com/reel/Codable1/"}
            ),  # permalink
            httpx.Response(200),  # R2 cleanup DELETE
        ]
    )


def test_instagram_live_success_full_flow(cfg, tmp_path):
    script = _ig_full_script()
    payload = _payload(tmp_path, "instagram")
    r = _ig_adapter(cfg, script).publish(payload, False)
    assert r.ok is True
    assert r.post_url == "https://www.instagram.com/reel/Codable1/"
    assert r.posted_at

    put_req, create_req, status_req, publish_req = script.requests[:4]
    # R2 PUT: signed, hashed body, right path/key
    assert put_req.method == "PUT"
    parsed = urlparse(str(put_req.url))
    assert parsed.netloc == "acct42.r2.cloudflarestorage.com"
    assert parsed.path == "/clipper-media/clipper-post/job7-clip01/final.mp4"
    assert put_req.content == MEDIA
    assert put_req.headers["x-amz-content-sha256"] == hashlib.sha256(MEDIA).hexdigest()
    assert put_req.headers["authorization"].startswith("AWS4-HMAC-SHA256 Credential=")
    auth = put_req.headers["authorization"]
    assert "AWS4-HMAC-SHA256" in auth
    assert "content-type;host;x-amz-content-sha256;x-amz-date" in auth
    # container create: REELS + presigned URL + caption + token
    assert str(create_req.url) == f"{GRAPH_BASE}/17841400/media"
    form = {k: v[0] for k, v in parse_qs(create_req.content.decode()).items()}
    assert form["media_type"] == "REELS"
    assert form["caption"] == "A test clip\n\n#demo"
    assert form["access_token"] == IG_TOKEN
    presigned = urlparse(form["video_url"])
    assert presigned.netloc == "acct42.r2.cloudflarestorage.com"
    assert "X-Amz-Signature=" in presigned.query
    assert "X-Amz-Expires=3600" in presigned.query
    # status poll
    assert "container_9" in str(status_req.url)
    assert "fields=status_code" in str(status_req.url)
    # publish
    assert str(publish_req.url) == f"{GRAPH_BASE}/17841400/media_publish"
    pform = {k: v[0] for k, v in parse_qs(publish_req.content.decode()).items()}
    assert pform["creation_id"] == "container_9"
    # cleanup DELETE happened against the same key
    delete_req = script.requests[-1]
    assert delete_req.method == "DELETE"
    assert delete_req.url.path == "/clipper-media/clipper-post/job7-clip01/final.mp4"


def test_instagram_container_error_blocks(cfg, tmp_path):
    script = _Script(
        [
            httpx.Response(200),
            _graph_ok({"id": "c1"}),
            _graph_ok({"status_code": "ERROR", "status": "video fetch failed"}),
        ]
    )
    r = _ig_adapter(cfg, script).publish(_payload(tmp_path, "instagram"), False)
    assert r.error.startswith("blocked:")
    assert "video fetch failed" in r.error


def test_instagram_container_exhaustion_retryable(cfg, tmp_path):
    script = _Script(
        [httpx.Response(200), _graph_ok({"id": "c1"})]
        + [_graph_ok({"status_code": "IN_PROGRESS"}) for _ in range(3)]
    )
    r = _ig_adapter(cfg, script).publish(_payload(tmp_path, "instagram"), False)
    assert r.error.startswith("retryable:")
    assert "still processing" in r.error


def test_instagram_graph_401_blocked_and_redacted(cfg, tmp_path, caplog):
    script = _Script(
        [
            httpx.Response(200),
            httpx.Response(
                401,
                json={
                    "error": {
                        "message": "OAuthAccessTokenException",
                        "type": "OAuthException",
                        "code": 190,
                    }
                },
            ),
        ]
    )
    with caplog.at_level(logging.WARNING):
        r = _ig_adapter(cfg, script).publish(_payload(tmp_path, "instagram"), False)
    assert r.error.startswith("blocked:")
    assert "code=190" in r.error
    assert IG_TOKEN not in r.error and IG_TOKEN not in caplog.text


def test_instagram_r2_upload_5xx_retryable(cfg, tmp_path):
    script = _Script([httpx.Response(500, text="r2 down")])
    r = _ig_adapter(cfg, script).publish(_payload(tmp_path, "instagram"), False)
    assert r.error.startswith("retryable:")
    assert "R2 upload HTTP 500" in r.error


def test_instagram_cleanup_failure_never_fails_publish(cfg, tmp_path, caplog):
    script = _Script(
        [
            httpx.Response(200),
            _graph_ok({"id": "c1"}),
            _graph_ok({"status_code": "FINISHED"}),
            _graph_ok({"id": "med9"}),
            httpx.ConnectError("cleanup net down"),  # permalink fetch fails
            httpx.ConnectError("cleanup net down"),  # cleanup DELETE fails
        ]
    )
    with caplog.at_level(logging.WARNING):
        r = _ig_adapter(cfg, script).publish(_payload(tmp_path, "instagram"), False)
    assert r.ok is True
    assert r.post_url == "instagram-media:med9"  # permalink fallback marker


def test_instagram_missing_credentials_blocked(cfg, tmp_path):
    cfg.posting.instagram_credentials_file = "/nope/ig.json"
    script = _Script([])
    r = _ig_adapter(cfg, script).publish(_payload(tmp_path, "instagram"), False)
    assert r.error.startswith("blocked: credentials:")
    assert script.requests == []


def test_instagram_missing_r2_credentials_blocked(cfg, tmp_path):
    cfg.posting.r2_credentials_file = "/nope/r2.json"
    script = _Script([])
    r = _ig_adapter(cfg, script).publish(_payload(tmp_path, "instagram"), False)
    assert r.error.startswith("blocked: credentials:")
    assert script.requests == []


def test_web_gate_no_longer_marks_platforms_unimplemented(cfg):
    """M10x: every platform in the vocabulary now has a live adapter —
    the fail-closed 'not implemented' gate must be empty."""
    from clipper.web import posts as web_posts

    assert web_posts.UNIMPLEMENTED_NOW == ()
    for platform in web_posts.POST_PLATFORMS:
        assert isinstance(get_post_adapter(platform, cfg), PostAdapter)


def test_instagram_result_shape_unchanged(cfg, tmp_path):
    r = _ig_full_script()
    res = _ig_adapter(cfg, r).publish(_payload(tmp_path, "instagram"), False)
    assert type(res) is PostResult
    assert set(PostResult.model_fields) == {
        "schema_version", "ok", "posted_at", "post_url", "error",
    }
