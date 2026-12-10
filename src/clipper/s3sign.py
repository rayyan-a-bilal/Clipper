"""M10x (I1) — pure AWS SigV4 request signing for the Cloudflare R2
S3 API (docs/spec/cards/social-posting-2026-12-10.md, §I1 option A:
"presigned PUT/GET via boto3 OR plain httpx + SigV4 — ZERO new deps").

PURE LOGIC: string building + hmac/hashlib only. No clock reads, no
network, no config — the caller supplies every timestamp, so tests can
pin byte-identical signatures.

Two modes, both needed by the Instagram lane:

- ``authorization_header`` — signed request for the server-side PUT
  (upload final.mp4 to R2 with x-amz-content-sha256).
- ``presigned_url`` — GET URL with the signature in the query string
  (the public ``video_url`` Instagram fetches; expires after
  ``expires_s``).

Correctness proof: ``tests/test_m10x_s3sign.py`` pins the official AWS
SigV4 test-suite "get-vanilla" vector — an implementation that
reproduces AWS's published signature reproduces the spec.
"""

from __future__ import annotations

import hashlib
import hmac
from urllib.parse import quote

ALGORITHM = "AWS4-HMAC-SHA256"
UNSIGNED_PAYLOAD = "UNSIGNED-PAYLOAD"


def _hmac(key: bytes, msg: str) -> bytes:
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _uri_encode(value: str, *, encode_slash: bool) -> str:
    # SigV4 URI encoding: unreserved marks stay; '/' stays ONLY in paths.
    return quote(str(value), safe="-._~/" if encode_slash else "-._~")


def _canonical_query(query: dict[str, str]) -> str:
    # Sorted by key, RFC3986-encoded key AND value (query: slash encoded).
    return "&".join(
        f"{_uri_encode(k, encode_slash=False)}={_uri_encode(v, encode_slash=False)}"
        for k, v in sorted(query.items())
    )


def signing_key(secret: str, date_stamp: str, region: str, service: str) -> bytes:
    k_date = _hmac(f"AWS4{secret}".encode(), date_stamp)
    k_region = _hmac(k_date, region)
    k_service = _hmac(k_region, service)
    return _hmac(k_service, "aws4_request")


def canonical_request(
    method: str,
    path: str,
    query: dict[str, str],
    signed_headers: dict[str, str],
    payload_hash: str,
) -> tuple[str, str]:
    """Return (canonical_request_string, signed_headers_string).

    ``signed_headers`` must contain a ``host`` entry; header names are
    lowercased, values trimmed, and every signed header name appears in
    the SignedHeaders list sorted alphabetically.
    """
    headers = {k.lower().strip(): str(v).strip() for k, v in signed_headers.items()}
    if "host" not in headers:
        raise ValueError("canonical_request: signed headers must include 'host'")
    if not path:
        path = "/"
    canonical_headers = "".join(f"{k}:{headers[k]}\n" for k in sorted(headers))
    signed_headers_str = ";".join(sorted(headers))
    cr = "\n".join(
        [
            method.upper(),
            _uri_encode(path, encode_slash=True),
            _canonical_query(query),
            canonical_headers,
            signed_headers_str,
            payload_hash,
        ]
    )
    return cr, signed_headers_str


def string_to_sign(
    amz_date: str, scope: str, canonical_request_str: str
) -> str:
    return "\n".join(
        [
            ALGORITHM,
            amz_date,
            scope,
            _sha256_hex(canonical_request_str.encode("utf-8")),
        ]
    )


def sign(
    secret: str,
    date_stamp: str,
    region: str,
    service: str,
    amz_date: str,
    method: str,
    path: str,
    query: dict[str, str],
    signed_headers: dict[str, str],
    payload_hash: str,
) -> str:
    """Return the hex signature for the given request."""
    scope = f"{date_stamp}/{region}/{service}/aws4_request"
    cr, _ = canonical_request(method, path, query, signed_headers, payload_hash)
    sts = string_to_sign(amz_date, scope, cr)
    return hmac.new(
        signing_key(secret, date_stamp, region, service),
        sts.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()


def authorization_header(
    *,
    access_key: str,
    secret_key: str,
    region: str,
    service: str,
    host: str,
    method: str,
    path: str,
    query: dict[str, str],
    amz_date: str,
    payload_hash: str,
    extra_headers: dict[str, str] | None = None,
) -> tuple[dict[str, str], str]:
    """Build the full signed header set for a server-side request.

    Returns (headers, authorization_value). ``amz_date`` is the full
    ``YYYYMMDD'T'HHMMSS'Z'`` stamp; ``payload_hash`` is the sha256 hex
    of the request body (R2 REQUIRES x-amz-content-sha256, so callers
    pass it both as the header and as the signing payload hash).
    """
    headers = {
        "host": host,
        "x-amz-date": amz_date,
        "x-amz-content-sha256": payload_hash,
    }
    for k, v in (extra_headers or {}).items():
        headers[k.lower()] = v
    date_stamp = amz_date[:8]
    sig = sign(
        secret_key,
        date_stamp,
        region,
        service,
        amz_date,
        method,
        path,
        query,
        headers,
        payload_hash,
    )
    scope = f"{date_stamp}/{region}/{service}/aws4_request"
    _, signed_headers_str = canonical_request(
        method, path, query, headers, payload_hash
    )
    authorization = (
        f"{ALGORITHM} Credential={access_key}/{scope}, "
        f"SignedHeaders={signed_headers_str}, Signature={sig}"
    )
    return headers, authorization


def presigned_url(
    *,
    scheme: str,
    host: str,
    access_key: str,
    secret_key: str,
    region: str,
    service: str,
    method: str,
    path: str,
    expires_s: int,
    amz_date: str,
    extra_query: dict[str, str] | None = None,
) -> str:
    """Build a SigV4-presigned URL (signature in the query string).

    The presigned request signs ONLY the host header; query parameters
    supplied in ``extra_query`` are part of the signature.
    """
    date_stamp = amz_date[:8]
    scope = f"{date_stamp}/{region}/{service}/aws4_request"
    query = dict(extra_query or {})
    query.update(
        {
            "X-Amz-Algorithm": ALGORITHM,
            "X-Amz-Credential": f"{access_key}/{scope}",
            "X-Amz-Date": amz_date,
            "X-Amz-Expires": str(int(expires_s)),
            "X-Amz-SignedHeaders": "host",
        }
    )
    sig = sign(
        secret_key,
        date_stamp,
        region,
        service,
        amz_date,
        method,
        path,
        query,
        {"host": host},
        UNSIGNED_PAYLOAD,
    )
    return (
        f"{scheme}://{host}{_uri_encode(path, encode_slash=True)}"
        f"?{_canonical_query(query)}&X-Amz-Signature={sig}"
    )
