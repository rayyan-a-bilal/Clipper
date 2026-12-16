"""M11 — URL source lane (docs/spec/m11.md).

`download_and_ingest` is the one-step mutation: validate URL → download
(download adapter) → create the queued job by reusing the M1
`stages.ingest.run_ingest` EXACTLY (m11-4 — probe/proxy/audio artifacts,
content-hash dedupe, no re-implementation). The whole transaction runs
under the EXISTING `worker.lock` (m11-5 — one mutation lane, the M9g
precedent); contended → clean `WorkerError` (route answers 409). Nothing
is spawned here.
"""

from __future__ import annotations

from pathlib import Path
from urllib.parse import urlparse

from clipper import worker
from clipper.adapters import download as download_adapters
from clipper.adapters import media as media_adapters
from clipper.config import Config
from clipper.db import Database
from clipper.models import FormatPreset
from clipper.stages.ingest import run_ingest

#: The allowed output-format vocabulary — DERIVED FROM THE ENUM (S4a,
#: D-S4a-1): one source, no drifting hardcoded tuples.
_FORMAT_VALUES = tuple(f.value for f in FormatPreset)

__all__ = [
    "SourceError",
    "SourceTargetError",
    "SourceValidationError",
    "assert_public_target",
    "validate_source_url",
    "validate_upload_name",
    "parse_job_knobs",
    "sources_dir",
    "download_and_ingest",
    "upload_and_ingest",
]

#: Fallback extension allowlist for `validate_upload_name` when the caller
#: has no config to hand (tests / scripts). The RUNTIME authority is
#: `cfg.sources.upload_extensions` — the web route always passes it.
DEFAULT_UPLOAD_EXTENSIONS = ("mp4", "mov", "mkv", "webm", "m4v", "avi")


class SourceValidationError(download_adapters.SourceError):
    """The URL is not usable by the downloader (route answers 422)."""


#: Re-exported so vault callers (and their tests) can reference the
#: BASE typed error without reaching into the adapters package.
SourceError = download_adapters.SourceError


def validate_source_url(url: str | None) -> str:
    """Return the stripped URL, or raise `SourceValidationError` (m11-10).

    v1: only http(s) with a host — no `file://`, no bare words.
    """
    candidate = (url or "").strip()
    if not candidate:
        raise SourceValidationError(
            "url is empty — paste a full video link (https://…)"
        )
    parsed = urlparse(candidate)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise SourceValidationError(
            f"not a valid video URL: {candidate!r} — expected an http(s) "
            "link like https://www.youtube.com/watch?v=…"
        )
    return candidate


def validate_upload_name(
    filename: str | None, allowed=None
) -> str:
    """S3U — validate an uploaded file's name; return the normalised ext.

    Only the EXTENSION is trusted as a hint (lowercased, dot-stripped) —
    the client content-type is ignored (untrusted; the ingest probe is the
    truth). The returned extension is used ONLY to build the server-derived
    storage name; the user-supplied filename never touches the filesystem
    (downloads-card D1 discipline).
    """
    allowed = tuple(
        e.lower().lstrip(".") for e in (allowed or DEFAULT_UPLOAD_EXTENSIONS)
    )
    name = (filename or "").strip()
    if not name:
        raise SourceValidationError(
            "no file chosen — pick a video file to upload"
        )
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in allowed:
        raise SourceValidationError(
            f"unsupported file type {name.rsplit('.', 1)[-1] or name!r} — "
            f"allowed: {', '.join(allowed)}"
        )
    return ext


class SourceTargetError(SourceValidationError):
    """The URL resolves to a non-public address (m13-10 SSRF guard)."""


def _ip_is_public(ip: str) -> bool:
    """False for loopback/private/link-local/reserved targets (m13-10)."""
    import ipaddress

    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False  # unparseable → let the downloader fail concretely
    return not (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_reserved
        or addr.is_multicast
        or addr.is_unspecified
    )


def assert_public_target(url: str, resolver=None) -> None:
    """M13-10 — SSRF guard: refuse URLs whose host resolves to a
    non-public address (loopback/private/link-local) BEFORE yt-dlp runs.

    The public dashboard makes ``POST /jobs/new`` a server-side request
    oracle; without this, ``http://127.0.0.1:…`` or cloud metadata IPs
    are fetchable. FAIL-OPEN on DNS failure: an unresolvable host is
    unusable by the downloader anyway, and tests stay network-independent
    (m13-10, docs/spec/m13.md). `resolver` is injectable (addrinfo-compatible).
    """
    import socket

    parsed = urlparse(url)
    host = parsed.hostname or ""
    if not host:
        return  # validate_source_url already refused hostless URLs
    try:
        port = parsed.port
    except ValueError:
        port = None  # malformed port — the downloader will fail concretely
    resolve = resolver or socket.getaddrinfo
    try:
        infos = resolve(host, port)
    except (OSError, socket.gaierror):
        return  # fail-open (see docstring)
    for info in infos or []:
        ip = str(info[4][0])
        if not _ip_is_public(ip):
            raise SourceTargetError(
                f"refusing to download from {url!r}: host {host!r} resolves "
                f"to non-public address {ip} (m13-10 SSRF guard)"
            )


def parse_job_knobs(data: dict) -> dict:
    """Shared intake form knobs for BOTH new-job routes (URL + upload).

    One copy of the validation so the lanes cannot drift: mode radio +
    caption toggle (Q3), output-format preset (Q4), client/niche text.
    Defaults are the pre-Q3/Q4 behaviour so old forms/clients keep
    working unchanged.
    """
    mode = (data.get("mode") or "smart").strip()
    if mode not in ("smart", "quick"):
        mode = "smart"
    captions = (data.get("captions") or "yes").strip() != "no"
    fmt = (data.get("format") or "tiktok").strip()
    if fmt not in _FORMAT_VALUES:
        fmt = "tiktok"
    return {
        "client": (data.get("client") or "").strip(),
        "niche": (data.get("niche") or "").strip(),
        "mode": mode,
        "captions": captions,
        "format": fmt,
    }


def sources_dir(cfg: Config) -> Path:
    """Absolute download destination (m11-2; CWD-relative like `paths.data_dir`)."""
    p = Path(cfg.sources.dir).expanduser()
    return p if p.is_absolute() else p.resolve()


def download_and_ingest(
    cfg: Config,
    url: str,
    client: str = "",
    niche: str = "",
    downloader: download_adapters.Downloader | None = None,
    media: media_adapters.MediaAdapter | None = None,
    mode: str = "smart",
    captions: bool = True,
    format: str = "tiktok",
    progress=None,
) -> str:
    """Download `url`, create the queued M1-ingested job, return the job id.

    Order is deliberate: validation BEFORE the lock/I-O (m11-10), download
    BEFORE job creation (a failed download leaves zero rows in `jobs`),
    and job creation is the M1 stage function itself (m11-4).

    Q3 (quickclip card): `mode` is ``smart`` (default) or ``quick``;
    `captions` records the caption choice at creation. Both flow through
    to the jobs row (migration v6). Q4: `format` (tiktok default /
    landscape / square, migration v7) is the job-level output-format
    preset new ClipPlans inherit. Q6: `progress` (an optional
    ``Callable[[int], None]`` receiving whole percents) is handed to the
    downloader so the Activity tray can show live download progress.
    """
    source_url = validate_source_url(url)
    assert_public_target(source_url)  # m13-10 — SSRF guard, before any I/O
    with worker.worker_lock(cfg):
        dest = sources_dir(cfg)
        dest.mkdir(parents=True, exist_ok=True)
        dl = (
            downloader
            if downloader is not None
            else download_adapters.get_downloader(cfg)
        )
        result = dl.download(  # SourceDownloadError on failure
            source_url, dest, progress=progress
        )
        # A failed download leaves zero rows in `jobs` — job creation only
        # happens once a real file exists (m11 ordering, preserved).
        return _ingest_body(
            cfg,
            str(result.path),
            client=client,
            niche=niche,
            mode=mode,
            captions=captions,
            format=format,
            media=media,
        )


def _ingest_body(
    cfg: Config,
    source_path: str,
    client: str = "",
    niche: str = "",
    mode: str = "smart",
    captions: bool = True,
    format: str = "tiktok",
    media: media_adapters.MediaAdapter | None = None,
) -> str:
    """The job-creation half of BOTH intake lanes — caller HOLDS worker.lock.

    S3U extraction: creates the queued job by reusing the M1
    `stages.ingest.run_ingest` EXACTLY (m11-4). One lock acquisition per
    lane (flock is not re-entrant — nesting would deadlock), so the lock
    is taken by the callers, never here.
    """
    media_adapter = (
        media if media is not None else media_adapters.get_adapter()
    )
    db = Database(cfg)
    conn = db.get_connection()
    try:
        job_id, _is_new, _retry = run_ingest(
            source=source_path,
            client=client,
            niche=niche,
            cfg=cfg,
            conn=conn,
            media=media_adapter,
            mode=mode if mode in ("smart", "quick") else "smart",
            captions=captions,
            format=(
                format if format in _FORMAT_VALUES
                else "tiktok"
            ),
        )
    finally:
        conn.close()
    return job_id


def upload_and_ingest(
    cfg: Config,
    source_path: str,
    client: str = "",
    niche: str = "",
    mode: str = "smart",
    captions: bool = True,
    format: str = "tiktok",
    media: media_adapters.MediaAdapter | None = None,
) -> str:
    """S3U — the upload lane's task-runner entry: a file that ALREADY
    sits on disk (spooled by the route) → the shared ingest half.

    A missing staged file is a typed `SourceValidationError` (the task
    fails with a concrete message; nothing is invented).
    """
    p = Path(source_path)
    if not p.is_file():
        raise SourceValidationError(
            f"uploaded file is gone before ingest could start: {source_path}"
        )
    with worker.worker_lock(cfg):
        return _ingest_body(
            cfg,
            str(p),
            client=client,
            niche=niche,
            mode=mode,
            captions=captions,
            format=format,
            media=media,
        )
