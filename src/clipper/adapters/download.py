"""M11 — download adapter (docs/spec/m11.md m11-1…m11-3, m11-10).

The single I/O boundary for URL → local file. `yt_dlp` is imported
lazily inside `YtDlpDownloader` (the `adapters/scenes.py` pattern —
keeps the `clipper` package import light) and the `YoutubeDL` class is
injectable, so tests never touch the installed library or the network.
CPU-only fixture in the same module (`FixtureDownloader`).
"""

from __future__ import annotations

import os
from abc import ABC, abstractmethod
from collections.abc import Callable
from pathlib import Path

from clipper.config import Config
from clipper.models import DownloadedSource

#: Progress callback: receives an integer percent 0–100 (100 = finished).
ProgressFn = Callable[[int], None]

__all__ = [
    "SourceError",
    "SourceDownloadError",
    "Downloader",
    "ProgressFn",
    "YtDlpDownloader",
    "FixtureDownloader",
    "get_downloader",
]


class SourceError(Exception):
    """Typed failure in the download lane (message names the concrete gap)."""


class SourceDownloadError(SourceError):
    """The URL could not be downloaded (message names the URL)."""


class Downloader(ABC):
    @abstractmethod
    def download(
        self,
        url: str,
        dest_dir: str | Path,
        progress: ProgressFn | None = None,
    ) -> DownloadedSource:
        """Download `url` into `dest_dir`; return the local file record.

        Q6 (quickclip card): `progress`, when given, is called with the
        integer percent as the download advances (throttled to whole
        numbers). Implementations MAY ignore it — it is informational
        only, never part of the contract's success path.
        """
        raise NotImplementedError


class YtDlpDownloader(Downloader):
    """Real downloader: ONE video via `yt_dlp.YoutubeDL` (m11-3 format pick).

    `youtube_dl_cls` overrides the `YoutubeDL` class (test injection);
    otherwise `yt_dlp` is imported lazily on first download (m11-10 names
    the dependency when it is missing).
    """

    def __init__(self, max_height: int = 1080,
                 js_runtimes: list[str] | None = None,
                 remote_components: list[str] | None = None,
                 youtube_dl_cls: type | None = None):
        self.max_height = int(max_height)
        # 2026-12-07 (yt-dlp EJS fix): yt-dlp-only-deno-by-default leaves
        # YouTube extraction broken where deno is absent; the config
        # defaults are `node` + the `ejs:github` challenge solver.
        # Empty/None → parameter omitted → yt-dlp defaults (visible errors).
        self.js_runtimes = list(js_runtimes) if js_runtimes else []
        self.remote_components = list(remote_components) if remote_components else []
        self._youtube_dl_cls = youtube_dl_cls

    def _ydl_cls(self) -> type:
        if self._youtube_dl_cls is not None:
            return self._youtube_dl_cls
        try:
            import yt_dlp
        except ImportError as exc:  # m11-10 — concrete, names the dependency
            raise SourceDownloadError(
                "yt-dlp is not installed in this venv "
                f"(pip install yt-dlp): {exc}"
            ) from exc
        return yt_dlp.YoutubeDL

    def download(
        self,
        url: str,
        dest_dir: str | Path,
        progress: ProgressFn | None = None,
    ) -> DownloadedSource:
        dest = Path(dest_dir)
        dest.mkdir(parents=True, exist_ok=True)
        YoutubeDL = self._ydl_cls()
        opts = {
            "format": (
                f"bv*[height<={self.max_height}]+ba"
                f"/b[height<={self.max_height}]/b"
            ),
            "merge_output_format": "mp4",
            "noplaylist": True,
            "quiet": True,
            "noprogress": True,
            "retries": 3,
            "outtmpl": {"default": str(dest / "%(title).60s [%(id)s].%(ext)s")},
        }
        if progress is not None:
            # Q6: yt-dlp progress hook → integer percent, throttled to
            # whole numbers (the hook fires many times per second; the
            # tray only ever shows "42%"-style text). A broken callback
            # must NEVER sink the download.
            last = {"pct": -1}

            def _hook(d: dict) -> None:
                try:
                    if d.get("status") != "downloading":
                        return
                    total = d.get("total_bytes") or d.get("total_bytes_estimate")
                    got = d.get("downloaded_bytes") or 0
                    if not total:
                        return
                    pct = min(100, int(got * 100 / total))
                    if pct != last["pct"]:
                        last["pct"] = pct
                        progress(pct)
                except Exception:
                    pass

            opts["progress_hooks"] = [_hook]
        if self.js_runtimes:
            opts["js_runtimes"] = {name: {} for name in self.js_runtimes}
        if self.remote_components:
            opts["remote_components"] = set(self.remote_components)
        info: dict = {}
        try:
            with YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=True) or {}
                if info.get("_type") in ("playlist", "contextual_playlist"):
                    raise SourceDownloadError(
                        f"{url} is a playlist — v1 downloads one video at a "
                        "time; open the specific video instead"
                    )
                final = ydl.prepare_filename(info)
        except SourceDownloadError:
            raise
        except Exception as exc:
            raise SourceDownloadError(f"download failed for {url}: {exc}") from exc

        final_path = Path(final)
        if not final_path.is_file():
            raise SourceDownloadError(
                f"download for {url} finished but the file is missing: {final_path}"
            )
        return DownloadedSource(
            url=url,
            site=str(info.get("extractor_key") or ""),
            title=str(info.get("title") or ""),
            path=str(final_path),
            size_bytes=int(os.path.getsize(final_path)),
        )


class FixtureDownloader(Downloader):
    """CPU-only test double: writes a small fake file (zero network).

    `raise_error`, when set, is raised in place of the download (for
    failure-path tests) — the call is recorded first, so tests can prove
    the service reached the adapter.
    """

    def __init__(self, title: str = "fixture video",
                 raise_error: Exception | None = None):
        self.title = title
        self.raise_error = raise_error
        self.calls: list[tuple[str, str]] = []

    def download(
        self,
        url: str,
        dest_dir: str | Path,
        progress: ProgressFn | None = None,
    ) -> DownloadedSource:
        self.calls.append((url, str(dest_dir)))
        if self.raise_error is not None:
            raise self.raise_error
        if progress is not None:
            # Q6: emulate a two-step advance so tests can prove the
            # callback is wired (100 = finished, same as the real hook).
            progress(50)
            progress(100)
        dest = Path(dest_dir)
        dest.mkdir(parents=True, exist_ok=True)
        out = dest / f"{self.title} [fixture01].mp4"
        out.write_bytes(b"fake-video-bytes")
        return DownloadedSource(
            url=url,
            site="fixture",
            title=self.title,
            path=str(out),
            size_bytes=out.stat().st_size,
        )


def get_downloader(cfg: Config) -> Downloader:
    """Factory (default for this lane): yt-dlp with the configured height cap,
    JS runtimes and remote components (EJS fix 2026-12-07; `cfg.sources`)."""
    return YtDlpDownloader(
        max_height=cfg.sources.max_height,
        js_runtimes=cfg.sources.js_runtimes,
        remote_components=cfg.sources.remote_components,
    )
