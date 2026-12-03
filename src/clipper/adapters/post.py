"""M10b — PostAdapter implementations (docs/spec/m10.md m10-3 adapter
boundary; the platform-adapter card m10-4 + m10-10 anticipated: "each
platform is its own card" — this IS that carded surface).

Protocol (this card):
    publish(payload: PostPayload, dry_run: bool) -> PostResult
    name() -> str

Rules bound by the record:
- `PostResult` keeps the m10-3/m10-10 shape VERBATIM
  (`ok, posted_at, post_url, error`) — the dry-run result is
  `PostResult(ok=True)`; the card's `dry_run=True` marker lives on
  `PostRecord.dry_run` / the m10-6 artifact per NN-4, NOT on
  `PostResult` (never re-defined).
- HTTP status maps through `clipper.posting.classify_error` (m10-10):
  the concrete verdict prefix ("retryable:" / "blocked:") rides in
  `PostResult.error`; retrying stays EXPLICIT (m10-5) — the adapter
  never retries itself.
- NEVER raises raw httpx errors to callers: every failure returns a
  concrete, redacted `PostResult(ok=False, error=...)` (m10-7
  clean-error discipline).
- Secrets (client_id/client_secret/refresh_token/access_token) are
  redacted from every error string and log record (`_redact`).
  Credentials are never written to DB / artifacts (m10-4).
- `dry_run=True` is a ZERO-network validation pass on every adapter
  (even the client is not constructed).
- `httpx.Client(timeout=cfg.posting.timeout_s)` — httpx is already
  in-tree from M5a (card-authorized), so NO new dependency (m10-9).
- Tests stay CPU-only via injectable `client_factory` +
  `httpx.MockTransport` (m10-3 fixture rule).
"""

from __future__ import annotations

import json
import logging
import shutil
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

import httpx

from clipper.adapters.credentials import REDACTED, CredentialError, load_youtube
from clipper.config import Config
from clipper.models import PostPayload, PostResult
from clipper.posting import classify_error

logger = logging.getLogger(__name__)

# Platform endpoints (module constants — stable for tests + the record).
OAUTH_TOKEN_URL = "https://oauth2.googleapis.com/token"
UPLOAD_URL = (
    "https://www.googleapis.com/upload/youtube/v3/videos"
    "?uploadType=multipart&part=snippet,status"
)


class NotPostedError(Exception):
    """Internal adapter failure — always converted to PostResult(ok=False).

    Carries the `classify_error` verdict so `PostResult.error` starts
    with a machine-checkable prefix (`retryable:` / `blocked:`)."""

    def __init__(self, verdict: str, detail: str) -> None:
        self.verdict = verdict
        self.detail = detail
        super().__init__(f"{verdict}: {detail}")


@runtime_checkable
class PostAdapter(Protocol):
    """The posting adapter protocol (card; m10-3 I/O-boundary pattern)."""

    def publish(self, payload: PostPayload, dry_run: bool) -> PostResult: ...

    def name(self) -> str: ...


def _default_client_factory(timeout_s: float) -> httpx.Client:
    """Real network client — tests inject a MockTransport factory instead
    (m10-3 fixture rule: zero network in the suite)."""
    return httpx.Client(timeout=timeout_s)


def _redact(text: str, secrets: list[str]) -> str:
    """Strip every non-empty secret value from an error/log string."""
    out = text
    for secret in secrets:
        if secret:
            out = out.replace(secret, REDACTED)
    return out


def _exc_kind(exc: BaseException) -> str:
    """Map an exception class name onto a classify_error exc_kind hint.

    Unknown kinds fail CLOSED (→ blocked) per posting.classify_error."""
    name = type(exc).__name__.lower()
    if "timeout" in name:
        return "timeout"
    if "connect" in name or "dns" in name or "network" in name:
        return "connection"
    if "reset" in name or "unreachable" in name:
        return "unreachable"
    return "unknown"


def _classify_http(status_code: int) -> str:
    return classify_error(status_code, "")


def _classify_transport(exc: BaseException) -> str:
    return classify_error(None, _exc_kind(exc))


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _validate_media(payload: PostPayload) -> str | None:
    """Concrete failure detail if the payload is not postable, else None.

    m10-1: the export's media is the ONLY media source — a missing file
    is a hard block, never a re-render/re-derive."""
    if not payload.title.strip():
        return "blocked: payload.title is empty — a post needs a title"
    media = Path(payload.media_path)
    if not media.is_file():
        return (
            "blocked: media file missing: "
            f"{payload.media_path} (m10-1: posting consumes the M9d "
            "export set only — never re-render)"
        )
    return None


def _secrets_of(creds, access_token: str | None) -> list[str]:
    vals = [
        creds.client_id,
        creds.client_secret,
        creds.refresh_token,
    ]
    if access_token:
        vals.append(access_token)
    return [v for v in vals if v]


def _build_multipart(
    boundary: str, meta_bytes: bytes, media_bytes: bytes, media_ct: str
) -> bytes:
    """Multipart/related body: JSON metadata part + binary media part
    (the `uploadType=multipart&part=snippet,status` format)."""
    buf = bytearray()
    buf += f"--{boundary}\r\n".encode()
    buf += b"Content-Type: application/json; charset=UTF-8\r\n"
    buf += f"Content-Length: {len(meta_bytes)}\r\n".encode()
    buf += b"\r\n"
    buf += meta_bytes
    buf += b"\r\n"
    buf += f"--{boundary}\r\n".encode()
    buf += f"Content-Type: {media_ct}\r\n".encode()
    buf += f"Content-Length: {len(media_bytes)}\r\n".encode()
    buf += b"\r\n"
    buf += media_bytes
    buf += b"\r\n"
    buf += f"--{boundary}--\r\n".encode()
    return bytes(buf)


# ---------------------------------------------------------------------------
# YouTube Shorts
# ---------------------------------------------------------------------------


class YouTubeShortsAdapter:
    """Live YouTube upload — the carded live-adapter surface (m10-4's
    "own task card").

    dry_run=True  → validate payload + media exists; ZERO network calls
    (the http client is not even constructed).
    dry_run=False → (1) exchange the refresh token at the OAuth token
    endpoint, (2) ONE multipart POST to the videos upload endpoint with
    snippet(title/description/categoryId) + status(privacyStatus).

    Every failure → concrete, redacted `PostResult(ok=False,
    error="<verdict>: ...")`. Never raises raw httpx errors."""

    def __init__(
        self,
        cfg: Config,
        client_factory: Callable[[float], httpx.Client] = _default_client_factory,
    ) -> None:
        self.cfg = cfg
        self._client_factory = client_factory
        self._timeout_s = cfg.posting.timeout_s

    def name(self) -> str:
        return "youtube_shorts"

    # -- internals (only reachable through publish) ----------------------
    def _fail(
        self, verdict: str, detail: str, payload: PostPayload, secrets: list[str]
    ) -> PostResult:
        error = _redact(f"{verdict}: {detail}", secrets)
        logger.warning(
            "youtube_shorts publish failed (clip=%s, platform=%s): %s",
            payload.clip_id,
            payload.platform,
            error,  # already redacted — safe to log
        )
        return PostResult(ok=False, error=error)

    def _exchange_token(
        self, client: httpx.Client, secrets: list[str]
    ) -> tuple[str | None, NotPostedError | None]:
        creds = load_youtube(self.cfg)  # may raise CredentialError (handled above)
        secrets.extend(_secrets_of(creds, None))
        try:
            r = client.post(
                OAUTH_TOKEN_URL,
                data={
                    "client_id": creds.client_id,
                    "client_secret": creds.client_secret,
                    "refresh_token": creds.refresh_token,
                    "grant_type": "refresh_token",
                },
            )
        except httpx.HTTPError as e:
            verdict = _classify_transport(e)
            detail = f"token exchange transport: {type(e).__name__}: {e}"
            return None, NotPostedError(verdict, _redact(detail, secrets))
        if r.status_code != 200:
            verdict = _classify_http(r.status_code)
            body = _redact(r.text[:300], secrets)
            return None, NotPostedError(
                verdict, f"token exchange HTTP {r.status_code}: {body}"
            )
        try:
            data = r.json()
        except ValueError:
            return None, NotPostedError(
                "blocked", "token exchange returned invalid JSON"
            )
        token = data.get("access_token")
        if not token:
            return None, NotPostedError(
                "blocked", "token exchange response missing 'access_token'"
            )
        return (str(token), None)

    def _upload(
        self,
        client: httpx.Client,
        access_token: str,
        payload: PostPayload,
        secrets: list[str],
    ) -> tuple[str | None, NotPostedError | None]:
        media_bytes = Path(payload.media_path).read_bytes()
        boundary = f"clipper-{uuid.uuid4().hex}"
        snippet: dict[str, Any] = {
            "title": payload.title,
            "description": payload.description,
        }
        if payload.category_id:
            snippet["categoryId"] = payload.category_id
        meta = {"snippet": snippet, "status": {"privacyStatus": payload.privacy}}
        body = _build_multipart(
            boundary,
            json.dumps(meta).encode("utf-8"),
            media_bytes,
            "video/mp4",
        )
        try:
            r = client.post(
                UPLOAD_URL,
                content=body,
                headers={
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": f"multipart/related; boundary={boundary}",
                },
            )
        except httpx.HTTPError as e:
            detail = f"upload transport: {type(e).__name__}: {e}"
            return None, NotPostedError(
                _classify_transport(e), _redact(detail, secrets)
            )
        if r.status_code != 200:
            body_ = _redact(r.text[:300], secrets)
            return None, NotPostedError(
                _classify_http(r.status_code),
                f"upload HTTP {r.status_code}: {body_}",
            )
        try:
            data = r.json()
        except ValueError:
            return None, NotPostedError(
                "blocked", "upload returned 200 but invalid JSON"
            )
        video_id = data.get("id")
        if not video_id:
            body_ = _redact(r.text[:300], secrets)
            return None, NotPostedError(
                "blocked", f"upload 200 response missing video id: {body_}"
            )
        return (str(video_id), None)

    # -- protocol ---------------------------------------------------------
    def publish(self, payload: PostPayload, dry_run: bool) -> PostResult:
        problem = _validate_media(payload)
        if problem:
            return PostResult(ok=False, error=problem)

        if dry_run:
            # ZERO network: no client is even constructed. The card's
            # `PostResult(dry_run=True)` marker lives on PostRecord.dry_run
            # per the m10-10/NN-4 contract — PostResult is NOT extended.
            logger.info(
                "youtube_shorts dry-run OK (clip=%s, media=%s) — zero requests sent",
                payload.clip_id,
                payload.media_path,
            )
            return PostResult(ok=True)

        secrets: list[str] = []
        client = None
        try:
            # Constructing the client is part of the "never raise raw"
            # boundary: a bad factory fails into a PostResult, not a traceback.
            client = self._client_factory(self._timeout_s)
            token, token_err = self._exchange_token(client, secrets)
            if token_err is not None:
                return self._fail(
                    token_err.verdict, token_err.detail, payload, secrets
                )
            assert token is not None
            if token and token not in secrets:
                secrets.append(token)
            video_id, up_err = self._upload(client, token, payload, secrets)
            if up_err is not None:
                return self._fail(
                    up_err.verdict, up_err.detail, payload, secrets
                )
            assert video_id is not None
            post_url = f"https://www.youtube.com/shorts/{video_id}"
            posted_at = _utc_now()
            logger.info(
                "youtube_shorts published (clip=%s) -> %s",
                payload.clip_id,
                post_url,
            )
            return PostResult(ok=True, posted_at=posted_at, post_url=post_url)
        except NotPostedError as e:
            return self._fail(e.verdict, e.detail, payload, secrets)
        except CredentialError as e:
            # A credential rules-out is permanent for this invocation →
            # blocked (m10-7: concrete error; retry stays EXPLICIT).
            return self._fail("blocked", f"credentials: {e}", payload, secrets)
        except Exception as e:  # never raise raw to callers (m10-3/m10-7)
            detail = f"unexpected {type(e).__name__}: {e}"
            return self._fail("blocked", detail, payload, secrets)
        finally:
            if client is not None:
                client.close()


# ---------------------------------------------------------------------------
# Manual package (local copy, zero network)
# ---------------------------------------------------------------------------


class ManualPackageAdapter:
    """`manual` platform: copy the M9d export set into
    `data/exports/<job_id>/manual/<clip_id>/` and report ok.

    Zero network, zero credentials. dry_run=True validates only — no
    files are written."""

    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg

    def name(self) -> str:
        return "manual"

    def _dirs(self, payload: PostPayload) -> tuple[Path, Path]:
        src_dir = Path(payload.media_path).parent  # .../exports/<job>/<clip>
        job_dir = src_dir.parent  # .../exports/<job>
        return src_dir, job_dir

    def publish(self, payload: PostPayload, dry_run: bool) -> PostResult:
        src_dir, job_dir = self._dirs(payload)
        final = src_dir / "final.mp4"
        if not final.is_file():
            return PostResult(
                ok=False,
                error=(
                    f"blocked: final.mp4 missing at {final} (m10-1: the "
                    "M9d export set is the only media source)"
                ),
            )
        if dry_run:
            logger.info(
                "manual dry-run OK (clip=%s, src=%s) — nothing copied",
                payload.clip_id,
                src_dir,
            )
            return PostResult(ok=True)

        dest_dir = job_dir / "manual" / payload.clip_id
        dest_dir.mkdir(parents=True, exist_ok=True)
        copied = ["final.mp4"]
        shutil.copy2(final, dest_dir / "final.mp4")
        for optional in ("thumbnail.jpg", "metadata.json"):
            candidate = src_dir / optional
            if candidate.is_file():
                shutil.copy2(candidate, dest_dir / optional)
                copied.append(optional)
        post_url = str(dest_dir)
        posted_at = _utc_now()
        logger.info(
            "manual package written (clip=%s) -> %s (%s)",
            payload.clip_id,
            post_url,
            ", ".join(copied),
        )
        return PostResult(ok=True, posted_at=posted_at, post_url=post_url)


# ---------------------------------------------------------------------------
# Not-yet-implemented platforms (clear, carded surface)
# ---------------------------------------------------------------------------


class TikTokAdapter:
    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg

    def name(self) -> str:
        return "tiktok"

    def publish(self, payload: PostPayload, dry_run: bool) -> PostResult:
        raise NotImplementedError(
            "tiktok posting requires app review — not implemented in v1 "
            "(its own M10x card: dependency/credential/API approval first)"
        )


class InstagramAdapter:
    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg

    def name(self) -> str:
        return "instagram"

    def publish(self, payload: PostPayload, dry_run: bool) -> PostResult:
        raise NotImplementedError(
            "instagram posting requires app review — not implemented in v1 "
            "(its own M10x card: dependency/credential/API approval first)"
        )


# ---------------------------------------------------------------------------
# Factory
# ---------------------------------------------------------------------------

_ADAPTERS: dict[str, type] = {
    "youtube_shorts": YouTubeShortsAdapter,
    "manual": ManualPackageAdapter,
    "tiktok": TikTokAdapter,
    "instagram": InstagramAdapter,
}


def get_post_adapter(platform: str, cfg: Config) -> PostAdapter:
    """Factory (tests monkeypatch this — exactly the llm/media pattern).

    Always returns a fully-constructed adapter; a concrete ValueError
    names the unknown platform (never a mis-wired adapter)."""
    try:
        cls = _ADAPTERS[platform]
    except KeyError:
        raise ValueError(
            f"unknown post platform '{platform}' — expected one of: "
            + ", ".join(sorted(_ADAPTERS))
        ) from None
    return cls(cfg)
