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

import hashlib
import json
import logging
import shutil
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

import httpx

from clipper import s3sign
from clipper.adapters.credentials import (
    REDACTED,
    CredentialError,
    load_instagram,
    load_r2,
    load_tiktok,
    load_youtube,
    write_secrets_file,
)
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
# M10x T1 — TikTok Content Posting API (Direct Post, dev mode first).
TIKTOK_TOKEN_URL = "https://open.tiktokapis.com/v2/oauth/token/"
TIKTOK_INIT_URL = "https://open.tiktokapis.com/v2/post/publish/video/init/"
TIKTOK_STATUS_URL = "https://open.tiktokapis.com/v2/post/publish/status/fetch/"
TIKTOK_CREATOR_INFO_URL = (
    "https://open.tiktokapis.com/v2/post/publish/creator_info/query/"
)
# Single-chunk FILE_UPLOAD cap — clips are always far below this; larger
# media needs TikTok's chunked protocol (carded as its own lane).
TIKTOK_MAX_DIRECT_BYTES = 64 * 1024 * 1024

# M10x I1 — Instagram Graph Content Publishing + Cloudflare R2 media host.
GRAPH_BASE = "https://graph.facebook.com/v21.0"
IG_R2_KEY_FMT = "clipper-post/{clip_id}/final.mp4"
IG_R2_REGION = "auto"  # R2 SigV4 region
IG_R2_SERVICE = "s3"
IG_CAPTION_MAX = 2200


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


def _tiktok_privacy(privacy: str) -> str:
    """Pure privacy mapping: only 'public' goes PUBLIC_TO_EVERYONE;
    private/unlisted/anything else → SELF_ONLY (m10-10 hard-default-
    private discipline)."""
    return (
        "PUBLIC_TO_EVERYONE"
        if str(privacy).strip().lower() == "public"
        else "SELF_ONLY"
    )


class TikTokAdapter:
    """Live TikTok Content Posting (Direct Post) — M10x T1.

    Flow: refresh the short-lived access token at v2/oauth/token
    (TikTok ROTATES the refresh token — a rotated token is persisted
    back to the 0600 file), init a FILE_UPLOAD publish (privacy mapped
    by `_tiktok_privacy`), PUT the bytes to the returned upload_url,
    poll status/fetch until PUBLISH_COMPLETE, then build the post URL
    (best-effort creator username via creator_info/query).

    dry_run=True → validate payload + media; ZERO network (no client).
    Every failure → concrete, redacted PostResult (same discipline as
    YouTubeShortsAdapter). Status-poll exhaustion is RETRYABLE; API-
    level error codes are BLOCKED (retry stays explicit, m10-5)."""

    def __init__(
        self,
        cfg: Config,
        client_factory: Callable[[float], httpx.Client] = _default_client_factory,
        status_attempts: int = 10,
        status_interval_s: float = 3.0,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.cfg = cfg
        self._client_factory = client_factory
        self._timeout_s = cfg.posting.timeout_s
        self._status_attempts = status_attempts
        self._status_interval_s = status_interval_s
        self._sleep = sleep

    def name(self) -> str:
        return "tiktok"

    # -- internals ---------------------------------------------------------
    def _fail(
        self, verdict: str, detail: str, payload: PostPayload, secrets: list[str]
    ) -> PostResult:
        error = _redact(f"{verdict}: {detail}", secrets)
        logger.warning(
            "tiktok publish failed (clip=%s, platform=%s): %s",
            payload.clip_id,
            payload.platform,
            error,
        )
        return PostResult(ok=False, error=error)

    def _persist_refresh(self, new_refresh: str, open_id: str | None) -> None:
        """TikTok rotates refresh tokens (~every 24h of use). Persist the
        rotated value back into the 0600 file — best effort: a write
        failure warns but never fails the post (the old token still
        works until TTL)."""
        try:
            path = self.cfg.posting.tiktok_credentials_file
            if not path:
                return
            sec = load_tiktok(self.cfg)
            values = dict(sec.values)
            values["refresh_token"] = new_refresh
            if open_id:
                values["open_id"] = open_id
            write_secrets_file(path, values, overwrite=True)
            logger.info("tiktok refresh token rotated and persisted")
        except Exception as e:  # never fatal
            logger.warning("tiktok refresh-token persist failed: %s", e)

    def _refresh_access_token(
        self, client: httpx.Client, secrets: list[str]
    ) -> str:
        sec = load_tiktok(self.cfg)  # may raise CredentialError (handled above)
        client_key = sec.require("client_key")
        client_secret = sec.require("client_secret")
        refresh_token = sec.require("refresh_token")
        secrets.extend(
            v
            for v in (client_key, client_secret, refresh_token, sec.get("open_id"))
            if v
        )
        try:
            r = client.post(
                TIKTOK_TOKEN_URL,
                data={
                    "client_key": client_key,
                    "client_secret": client_secret,
                    "grant_type": "refresh_token",
                    "refresh_token": refresh_token,
                },
            )
        except httpx.HTTPError as e:
            verdict = _classify_transport(e)
            detail = f"token refresh transport: {type(e).__name__}: {e}"
            raise NotPostedError(verdict, _redact(detail, secrets)) from None
        if r.status_code != 200:
            verdict = _classify_http(r.status_code)
            body = _redact(r.text[:300], secrets)
            raise NotPostedError(
                verdict, f"token refresh HTTP {r.status_code}: {body}"
            )
        try:
            data = r.json()
        except ValueError:
            raise NotPostedError(
                "blocked", "token refresh returned invalid JSON"
            ) from None
        token = data.get("access_token")
        if not token:
            raise NotPostedError(
                "blocked", "token refresh response missing 'access_token'"
            )
        new_refresh = data.get("refresh_token")
        if new_refresh and new_refresh != refresh_token:
            self._persist_refresh(str(new_refresh), data.get("open_id"))
        return str(token)

    @staticmethod
    def _api_data(
        r: httpx.Response, secrets: list[str], what: str
    ) -> dict[str, Any]:
        """TikTok answers 200 + {error:{code,...}} for API-level errors;
        transport-level errors ride real status codes."""
        if r.status_code >= 300:
            raise NotPostedError(
                _classify_http(r.status_code),
                f"{what} HTTP {r.status_code}: {_redact(r.text[:300], secrets)}",
            )
        try:
            body = r.json()
        except ValueError:
            raise NotPostedError(
                "blocked", f"{what} returned 200 but invalid JSON"
            ) from None
        err = (body.get("error") or {}) if isinstance(body, dict) else {}
        code = str(err.get("code") or "")
        if code and code != "ok":
            raise NotPostedError(
                "blocked",
                f"{what} API error {code}: {err.get('message', '')} "
                f"(log_id={err.get('log_id', '?')})",
            )
        return (body.get("data") or {}) if isinstance(body, dict) else {}

    def _creator_username(
        self, client: httpx.Client, access_token: str, secrets: list[str]
    ) -> str | None:
        """Best-effort display-only username for the canonical post URL;
        any failure just yields None (never fails the post)."""
        try:
            r = client.post(
                TIKTOK_CREATOR_INFO_URL,
                json={},
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if r.status_code == 200:
                data = r.json().get("data") or {}
                for key in ("creator_username", "username"):
                    if data.get(key):
                        return str(data[key])
        except Exception as e:
            logger.warning("tiktok creator_info best-effort failed: %s", e)
        return None

    def _publish(
        self,
        client: httpx.Client,
        access_token: str,
        payload: PostPayload,
        secrets: list[str],
    ) -> PostResult:
        media = Path(payload.media_path)
        size = media.stat().st_size
        if size <= 0:
            raise NotPostedError(
                "blocked", f"media file is empty: {payload.media_path}"
            )
        if size > TIKTOK_MAX_DIRECT_BYTES:
            raise NotPostedError(
                "blocked",
                f"media {size} bytes exceeds the single-chunk FILE_UPLOAD "
                f"cap ({TIKTOK_MAX_DIRECT_BYTES}); TikTok's chunked upload "
                "protocol is a carded lane of its own",
            )
        media_bytes = media.read_bytes()
        auth = {"Authorization": f"Bearer {access_token}"}
        init_body = {
            "post_info": {
                "title": payload.title[:2200],
                "privacy_level": _tiktok_privacy(payload.privacy),
                "disable_duet": False,
                "disable_comment": False,
                "disable_stitch": False,
            },
            "source_info": {
                "source": "FILE_UPLOAD",
                "video_size": size,
                "chunk_size": size,
                "total_chunk_count": 1,
            },
        }
        try:
            r = client.post(TIKTOK_INIT_URL, json=init_body, headers=auth)
        except httpx.HTTPError as e:
            raise NotPostedError(
                _classify_transport(e), f"init transport: {type(e).__name__}: {e}"
            ) from None
        data = self._api_data(r, secrets, "init")
        publish_id = data.get("publish_id")
        upload_url = data.get("upload_url")
        if not publish_id or not upload_url:
            raise NotPostedError(
                "blocked",
                "init response missing publish_id/upload_url: "
                f"{_redact(r.text[:300], secrets)}",
            )
        try:
            up = client.put(
                str(upload_url),
                content=media_bytes,
                headers={
                    "Content-Type": "video/mp4",
                    "Content-Range": f"bytes 0-{size - 1}/{size}",
                },
            )
        except httpx.HTTPError as e:
            raise NotPostedError(
                _classify_transport(e), f"upload transport: {type(e).__name__}: {e}"
            ) from None
        if up.status_code >= 300:
            raise NotPostedError(
                _classify_http(up.status_code),
                f"upload HTTP {up.status_code}: {_redact(up.text[:300], secrets)}",
            )
        status = ""
        for _ in range(max(1, self._status_attempts)):
            try:
                r = client.post(
                    TIKTOK_STATUS_URL,
                    json={"publish_id": str(publish_id)},
                    headers=auth,
                )
            except httpx.HTTPError as e:
                raise NotPostedError(
                    _classify_transport(e),
                    f"status transport: {type(e).__name__}: {e}",
                ) from None
            data = self._api_data(r, secrets, "status")
            status = str(data.get("status") or "")
            if status == "PUBLISH_COMPLETE":
                break
            if status == "FAILED":
                raise NotPostedError(
                    "blocked",
                    "TikTok publish FAILED: "
                    f"{data.get('fail_reason') or 'no fail_reason given'}",
                )
            self._sleep(self._status_interval_s)
        else:
            raise NotPostedError(
                "retryable",
                f"TikTok publish still processing after "
                f"{self._status_attempts} polls (publish_id={publish_id}, "
                f"last status={status or '?'}) — explicit retry re-checks",
            )
        ids = data.get("publicaly_available_post_id") or []  # TikTok's own spelling
        post_id = str(ids[0]) if ids else None
        username = self._creator_username(client, access_token, secrets)
        if post_id and username:
            post_url = f"https://www.tiktok.com/@{username}/video/{post_id}"
        elif post_id:
            post_url = f"https://www.tiktok.com/video/{post_id}"
        else:
            post_url = f"tiktok-publish:{publish_id}"
        return PostResult(ok=True, posted_at=_utc_now(), post_url=post_url)

    # -- protocol -----------------------------------------------------------
    def publish(self, payload: PostPayload, dry_run: bool) -> PostResult:
        problem = _validate_media(payload)
        if problem:
            return PostResult(ok=False, error=problem)
        if dry_run:
            logger.info(
                "tiktok dry-run OK (clip=%s, media=%s) — zero requests sent",
                payload.clip_id,
                payload.media_path,
            )
            return PostResult(ok=True)
        secrets: list[str] = []
        client = None
        try:
            client = self._client_factory(self._timeout_s)
            access_token = self._refresh_access_token(client, secrets)
            if access_token and access_token not in secrets:
                secrets.append(access_token)
            return self._publish(client, access_token, payload, secrets)
        except NotPostedError as e:
            return self._fail(e.verdict, e.detail, payload, secrets)
        except CredentialError as e:
            return self._fail("blocked", f"credentials: {e}", payload, secrets)
        except Exception as e:  # never raise raw to callers (m10-3/m10-7)
            return self._fail(
                "blocked", f"unexpected {type(e).__name__}: {e}", payload, secrets
            )
        finally:
            if client is not None:
                client.close()


def _ig_caption(payload: PostPayload) -> str:
    """Pure caption builder: description (else title) + any hashtags not
    already contained, capped at Instagram's 2200-char limit."""
    cap = (payload.description or "").strip() or (payload.title or "").strip()
    tags = [h for h in (payload.hashtags or []) if h and h not in cap]
    if tags:
        cap = f"{cap}\n\n{' '.join(tags)}" if cap else " ".join(tags)
    return cap[:IG_CAPTION_MAX]


class InstagramAdapter:
    """Live Instagram Reels via Graph Content Publishing + the Cloudflare
    R2 public-URL strategy — M10x I1 (card option A).

    Flow: PUT final.mp4 to R2 (signed via `clipper.s3sign`), build a
    short-lived presigned GET URL (Instagram's servers fetch it), create
    a REELS container, poll its status, media_publish, fetch the
    permalink, then DELETE the R2 object (best effort — a cleanup
    failure never fails a published post).

    dry_run=True → validate payload + media; ZERO network. Every
    failure → concrete, redacted PostResult (same discipline as
    YouTubeShortsAdapter)."""

    def __init__(
        self,
        cfg: Config,
        client_factory: Callable[[float], httpx.Client] = _default_client_factory,
        status_attempts: int = 24,
        status_interval_s: float = 5.0,
        presign_expires_s: int = 3600,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.cfg = cfg
        self._client_factory = client_factory
        self._timeout_s = cfg.posting.timeout_s
        self._status_attempts = status_attempts
        self._status_interval_s = status_interval_s
        self._presign_expires_s = presign_expires_s
        self._sleep = sleep

    def name(self) -> str:
        return "instagram"

    # -- internals ---------------------------------------------------------
    def _fail(
        self, verdict: str, detail: str, payload: PostPayload, secrets: list[str]
    ) -> PostResult:
        error = _redact(f"{verdict}: {detail}", secrets)
        logger.warning(
            "instagram publish failed (clip=%s, platform=%s): %s",
            payload.clip_id,
            payload.platform,
            error,
        )
        return PostResult(ok=False, error=error)

    @staticmethod
    def _graph_data(
        r: httpx.Response, secrets: list[str], what: str
    ) -> dict[str, Any]:
        """Graph API error convention: {error:{message,type,code,...}}.
        Non-2xx → classify_error on the status; the body's message
        (redacted) rides in the detail."""
        if r.status_code >= 300:
            message = ""
            try:
                body = r.json()
                err = body.get("error") or {}
                message = (
                    f"{err.get('message', '')} (code={err.get('code', '?')}, "
                    f"type={err.get('type', '?')})"
                ).strip()
            except ValueError:
                message = r.text[:300]
            raise NotPostedError(
                _classify_http(r.status_code),
                f"graph {what} HTTP {r.status_code}: "
                f"{_redact(message or 'empty error body', secrets)}",
            )
        try:
            body = r.json()
        except ValueError:
            raise NotPostedError(
                "blocked", f"graph {what} returned 200 but invalid JSON"
            ) from None
        if not isinstance(body, dict):
            raise NotPostedError("blocked", f"graph {what}: unexpected JSON shape")
        return body

    def _r2_put(
        self,
        client: httpx.Client,
        r2,
        key: str,
        media_bytes: bytes,
        secrets: list[str],
    ) -> None:
        host = f"{r2.require('account_id')}.r2.cloudflarestorage.com"
        bucket = r2.require("bucket")
        amz_date = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        payload_hash = hashlib.sha256(media_bytes).hexdigest()
        headers, authz = s3sign.authorization_header(
            access_key=r2.require("access_key_id"),
            secret_key=r2.require("secret_access_key"),
            region=IG_R2_REGION,
            service=IG_R2_SERVICE,
            host=host,
            method="PUT",
            path=f"/{bucket}/{key}",
            query={},
            amz_date=amz_date,
            payload_hash=payload_hash,
            extra_headers={"content-type": "video/mp4"},
        )
        headers["Authorization"] = authz
        try:
            r = client.put(
                f"https://{host}/{bucket}/{key}", content=media_bytes, headers=headers
            )
        except httpx.HTTPError as e:
            raise NotPostedError(
                _classify_transport(e), f"R2 upload transport: {type(e).__name__}: {e}"
            ) from None
        if r.status_code >= 300:
            raise NotPostedError(
                _classify_http(r.status_code),
                f"R2 upload HTTP {r.status_code}: {_redact(r.text[:300], secrets)}",
            )

    def _r2_cleanup(
        self, client: httpx.Client, r2, key: str, secrets: list[str]
    ) -> None:
        """Best-effort DELETE of the just-published object — the public
        URL must not linger (card: 'delete the object after publish').
        Never fatal: a leaked object expires via the bucket lifecycle
        rule the card recommends; a failed cleanup is a warning."""
        try:
            host = f"{r2.require('account_id')}.r2.cloudflarestorage.com"
            bucket = r2.require("bucket")
            amz_date = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
            headers, authz = s3sign.authorization_header(
                access_key=r2.require("access_key_id"),
                secret_key=r2.require("secret_access_key"),
                region=IG_R2_REGION,
                service=IG_R2_SERVICE,
                host=host,
                method="DELETE",
                path=f"/{bucket}/{key}",
                query={},
                amz_date=amz_date,
                payload_hash=hashlib.sha256(b"").hexdigest(),
            )
            headers["Authorization"] = authz
            r = client.delete(f"https://{host}/{bucket}/{key}", headers=headers)
            if r.status_code >= 300:
                logger.warning(
                    "instagram R2 cleanup HTTP %s for key=%s (non-fatal)",
                    r.status_code,
                    key,
                )
        except Exception as e:  # never fatal
            logger.warning("instagram R2 cleanup failed (non-fatal): %s", e)

    def _publish(
        self,
        client: httpx.Client,
        payload: PostPayload,
        secrets: list[str],
    ) -> PostResult:
        ig = load_instagram(self.cfg)
        r2 = load_r2(self.cfg)
        token = ig.require("access_token")
        user_id = ig.require("ig_user_id")
        secrets.extend(v for v in (token,) if v)
        secrets.extend(
            v for v in (r2.get("access_key_id"), r2.get("secret_access_key")) if v
        )
        media_bytes = Path(payload.media_path).read_bytes()
        key = IG_R2_KEY_FMT.format(clip_id=payload.clip_id)
        account_id = r2.require("account_id")
        bucket = r2.require("bucket")
        host = f"{account_id}.r2.cloudflarestorage.com"
        amz_date = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")

        # 1) upload the export to R2 (the card's public-URL strategy A)
        self._r2_put(client, r2, key, media_bytes, secrets)
        video_url = s3sign.presigned_url(
            scheme="https",
            host=host,
            access_key=r2.require("access_key_id"),
            secret_key=r2.require("secret_access_key"),
            region=IG_R2_REGION,
            service=IG_R2_SERVICE,
            method="GET",
            path=f"/{bucket}/{key}",
            expires_s=self._presign_expires_s,
            amz_date=amz_date,
        )

        # 2) REELS container
        try:
            r = client.post(
                f"{GRAPH_BASE}/{user_id}/media",
                data={
                    "media_type": "REELS",
                    "video_url": video_url,
                    "caption": _ig_caption(payload),
                    "access_token": token,
                },
            )
        except httpx.HTTPError as e:
            raise NotPostedError(
                _classify_transport(e),
                f"container transport: {type(e).__name__}: {e}",
            ) from None
        container_id = str(
            self._graph_data(r, secrets, "container create").get("id") or ""
        )
        if not container_id:
            raise NotPostedError(
                "blocked",
                f"container create returned no id: {_redact(r.text[:300], secrets)}",
            )

        # 3) poll container status (Instagram fetches the video_url)
        status = ""
        for _ in range(max(1, self._status_attempts)):
            try:
                r = client.get(
                    f"{GRAPH_BASE}/{container_id}",
                    params={"fields": "status_code,status", "access_token": token},
                )
            except httpx.HTTPError as e:
                raise NotPostedError(
                    _classify_transport(e),
                    f"status transport: {type(e).__name__}: {e}",
                ) from None
            data = self._graph_data(r, secrets, "container status")
            status = str(data.get("status_code") or "")
            if status == "FINISHED":
                break
            if status in ("ERROR", "EXPIRED"):
                raise NotPostedError(
                    "blocked",
                    f"IG container {status}: {data.get('status') or 'no detail'}",
                )
            self._sleep(self._status_interval_s)
        else:
            raise NotPostedError(
                "retryable",
                f"IG container still processing after "
                f"{self._status_attempts} polls (id={container_id}, "
                f"last status={status or '?'})",
            )

        # 4) publish
        try:
            r = client.post(
                f"{GRAPH_BASE}/{user_id}/media_publish",
                data={"creation_id": container_id, "access_token": token},
            )
        except httpx.HTTPError as e:
            raise NotPostedError(
                _classify_transport(e),
                f"publish transport: {type(e).__name__}: {e}",
            ) from None
        media_id = str(self._graph_data(r, secrets, "publish").get("id") or "")
        if not media_id:
            raise NotPostedError(
                "blocked",
                f"media_publish returned no id: {_redact(r.text[:300], secrets)}",
            )

        # 5) permalink (best effort)
        post_url = f"instagram-media:{media_id}"
        try:
            r = client.get(
                f"{GRAPH_BASE}/{media_id}",
                params={"fields": "permalink", "access_token": token},
            )
            permalink = str(
                self._graph_data(r, secrets, "permalink").get("permalink") or ""
            )
            if permalink:
                post_url = permalink
        except Exception as e:  # display-only
            logger.warning("instagram permalink best-effort failed: %s", e)

        # 6) cleanup the public object (card: never linger)
        self._r2_cleanup(client, r2, key, secrets)
        return PostResult(ok=True, posted_at=_utc_now(), post_url=post_url)

    # -- protocol -----------------------------------------------------------
    def publish(self, payload: PostPayload, dry_run: bool) -> PostResult:
        problem = _validate_media(payload)
        if problem:
            return PostResult(ok=False, error=problem)
        if dry_run:
            logger.info(
                "instagram dry-run OK (clip=%s, media=%s) — zero requests sent",
                payload.clip_id,
                payload.media_path,
            )
            return PostResult(ok=True)
        secrets: list[str] = []
        client = None
        try:
            client = self._client_factory(self._timeout_s)
            return self._publish(client, payload, secrets)
        except NotPostedError as e:
            return self._fail(e.verdict, e.detail, payload, secrets)
        except CredentialError as e:
            return self._fail("blocked", f"credentials: {e}", payload, secrets)
        except Exception as e:  # never raise raw to callers (m10-3/m10-7)
            return self._fail(
                "blocked", f"unexpected {type(e).__name__}: {e}", payload, secrets
            )
        finally:
            if client is not None:
                client.close()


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
