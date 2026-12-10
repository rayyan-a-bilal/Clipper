"""M10x (I1) — pure SigV4 signer.

The headline test pins the OFFICIAL AWS SigV4 test-suite "get-vanilla"
vector: if this implementation reproduces AWS's published signature
byte-for-byte, the signer follows the spec. Everything else is
deterministic pure-logic checks (no clock, no network).
"""

from __future__ import annotations

import hashlib

import pytest

from clipper.s3sign import (
    ALGORITHM,
    UNSIGNED_PAYLOAD,
    authorization_header,
    canonical_request,
    presigned_url,
    sign,
    string_to_sign,
)

# --- Official AWS test-suite vector (get-vanilla) ---------------------------
_ACCESS = "AKIDEXAMPLE"
_SECRET = "wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY"
_REGION = "us-east-1"
_SERVICE = "service"
_AMZ_DATE = "20150830T123600Z"
_EMPTY_SHA = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
_EXPECTED_SIG = (
    "5fa00fa31553b73ebf1942676e86291e8372ff2a2260956d9b8aae1d763fbf31"
)


def test_official_get_vanilla_vector():
    """Reproduces the published AWS signature exactly."""
    sig = sign(
        _SECRET,
        "20150830",
        _REGION,
        _SERVICE,
        _AMZ_DATE,
        "GET",
        "/",
        {},
        {"host": "example.amazonaws.com", "x-amz-date": _AMZ_DATE},
        _EMPTY_SHA,
    )
    assert sig == _EXPECTED_SIG


def test_canonical_request_shape_get_vanilla():
    cr, sh = canonical_request(
        "GET",
        "/",
        {},
        {"host": "example.amazonaws.com", "x-amz-date": _AMZ_DATE},
        _EMPTY_SHA,
    )
    assert cr == (
        "GET\n/\n\nhost:example.amazonaws.com\nx-amz-date:20150830T123600Z\n"
        f"\nhost;x-amz-date\n{_EMPTY_SHA}"
    )
    assert sh == "host;x-amz-date"


def test_string_to_sign_shape():
    cr, _ = canonical_request(
        "GET", "/", {}, {"host": "h", "x-amz-date": _AMZ_DATE}, _EMPTY_SHA
    )
    sts = string_to_sign(_AMZ_DATE, "20150830/us-east-1/service/aws4_request", cr)
    lines = sts.split("\n")
    assert lines[0] == ALGORITHM
    assert lines[1] == _AMZ_DATE
    assert lines[3] == hashlib.sha256(cr.encode()).hexdigest()


def test_query_params_are_sorted_and_encoded():
    cr, _ = canonical_request(
        "PUT",
        "/bucket/my clip.mp4",
        {"b": "2", "a": "hello world", "c": "x=y"},
        {"host": "h"},
        UNSIGNED_PAYLOAD,
    )
    lines = cr.split("\n")
    assert lines[1] == "/bucket/my%20clip.mp4"
    assert lines[2] == "a=hello%20world&b=2&c=x%3Dy"


def test_host_is_mandatory():
    with pytest.raises(ValueError, match="host"):
        canonical_request("GET", "/", {}, {"x-amz-date": "t"}, UNSIGNED_PAYLOAD)


def test_sign_changes_with_every_input():
    base = {
        "secret": _SECRET,
        "date_stamp": "20150830",
        "region": _REGION,
        "service": _SERVICE,
        "amz_date": _AMZ_DATE,
        "method": "PUT",
        "path": "/b/k.mp4",
        "query": {},
        "signed_headers": {"host": "h", "x-amz-date": _AMZ_DATE},
        "payload_hash": _EMPTY_SHA,
    }
    sig0 = sign(**base)
    for field, value in [
        ("secret", "other"),
        ("amz_date", "20150831T123600Z"),
        ("method", "GET"),
        ("path", "/b/other.mp4"),
    ]:
        kw = dict(base)
        kw[field] = value
        assert sign(**kw) != sig0, field


def test_authorization_header_full_shape():
    headers, auth = authorization_header(
        access_key=_ACCESS,
        secret_key=_SECRET,
        region="auto",
        service="s3",
        host="acct.r2.cloudflarestorage.com",
        method="PUT",
        path="/clips/j1/final.mp4",
        query={},
        amz_date=_AMZ_DATE,
        payload_hash=_EMPTY_SHA,
        extra_headers={"content-type": "video/mp4"},
    )
    assert headers["host"] == "acct.r2.cloudflarestorage.com"
    assert headers["x-amz-content-sha256"] == _EMPTY_SHA
    assert headers["content-type"] == "video/mp4"
    assert auth.startswith(
        f"{ALGORITHM} Credential={_ACCESS}/20150830/auto/s3/aws4_request, "
    )
    assert "SignedHeaders=content-type;host;x-amz-content-sha256;x-amz-date" in auth
    assert "Signature=" in auth and len(auth.split("Signature=")[1]) == 64


def test_presigned_url_structure():
    url = presigned_url(
        scheme="https",
        host="acct.r2.cloudflarestorage.com",
        access_key=_ACCESS,
        secret_key=_SECRET,
        region="auto",
        service="s3",
        method="GET",
        path="/clips/j1/final.mp4",
        expires_s=3600,
        amz_date=_AMZ_DATE,
    )
    assert url.startswith("https://acct.r2.cloudflarestorage.com/clips/j1/final.mp4?")
    q = url.split("?", 1)[1]
    for needle in (
        "X-Amz-Algorithm=AWS4-HMAC-SHA256",
        "X-Amz-Credential=AKIDEXAMPLE%2F20150830%2Fauto%2Fs3%2Faws4_request",
        "X-Amz-Date=20150830T123600Z",
        "X-Amz-Expires=3600",
        "X-Amz-SignedHeaders=host",
        "X-Amz-Signature=",
    ):
        assert needle in q, needle


def test_presigned_signature_is_deterministic_and_input_sensitive():
    kw = {
        "scheme": "https",
        "host": "h.example",
        "access_key": _ACCESS,
        "secret_key": _SECRET,
        "region": "auto",
        "service": "s3",
        "method": "GET",
        "path": "/k",
        "expires_s": 60,
        "amz_date": _AMZ_DATE,
    }
    a = presigned_url(**kw)
    b = presigned_url(**kw)
    assert a == b
    kw["expires_s"] = 61
    assert presigned_url(**kw) != a
