"""M11 — yt-dlp EJS JS-runtime fix (2026-12-07, branch `m11-ytdlp-js-runtime`).

yt-dlp's YouTube extractor requires a JavaScript runtime and enables only
`deno` by default. This host has node (v22) but no deno, so the real
downloader warns "No supported JavaScript runtime could be found" (and newer
videos fail extraction) — the dashboard "download a YouTube video" lane was
broken. The fix threads `cfg.sources.js_runtimes` (default `["node"]`)
through `YtDlpDownloader` into the yt-dlp `js_runtimes` parameter.

CPU-only: assertions on the opts dict seen by the injected fake `YoutubeDL`,
same pattern as `tests/test_m11_sources.py`.
"""

from __future__ import annotations

from pathlib import Path

from clipper.adapters import download as dl
from clipper.config import Config


def _cfg(tmp_path: Path) -> Config:
    cfg = Config()
    cfg.sources.dir = str(tmp_path / "sources")
    return cfg


class _CaptureYDL:
    """Records the exact opts dict, then behaves as the minimal contract."""

    last_opts: dict | None = None

    def __init__(self, opts):
        _CaptureYDL.last_opts = dict(opts)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def extract_info(self, url, download=True):
        # yt-dlp writes the formatted path (str) — same wrap as
        # tests/test_m11_sources.py::_FakeYDL
        out = Path(self.prepare_filename(dict(self._info)))
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"x" * 10)
        return self._info

    _info = {"title": "t", "id": "a", "extractor_key": "youtube"}

    def prepare_filename(self, info):
        tmpl = self.__class__.last_opts["outtmpl"]["default"]
        return tmpl % {"title": "t", "id": "a", "ext": "mp4", **info}


class TestJsRuntimesParam:
    def test_default_config_enables_node(self):
        # The bug: default (pre-fix) sent NO js_runtimes param → yt-dlp
        # fell back to deno-only → "No supported JavaScript runtime".
        assert Config().sources.js_runtimes == ["node"]
        assert Config().sources.remote_components == ["ejs:github"]

    def test_downloader_passes_js_runtimes_to_ytdlp(self, tmp_path):
        d = dl.YtDlpDownloader(js_runtimes=["node"], youtube_dl_cls=_CaptureYDL)
        d.download("https://x/v", tmp_path)
        assert _CaptureYDL.last_opts["js_runtimes"] == {"node": {}}

    def test_multiple_runtimes_preserve_order(self, tmp_path):
        d = dl.YtDlpDownloader(js_runtimes=["node", "deno"], youtube_dl_cls=_CaptureYDL)
        d.download("https://x/v", tmp_path)
        param = _CaptureYDL.last_opts["js_runtimes"]
        assert list(param.keys()) == ["node", "deno"]
        assert all(v == {} for v in param.values())

    def test_empty_list_omits_param_ytdlp_default_stays(self, tmp_path):
        d = dl.YtDlpDownloader(js_runtimes=[], youtube_dl_cls=_CaptureYDL)
        d.download("https://x/v", tmp_path)
        assert "js_runtimes" not in _CaptureYDL.last_opts

    def test_none_means_no_param(self, tmp_path):
        d = dl.YtDlpDownloader(youtube_dl_cls=_CaptureYDL)
        d.download("https://x/v", tmp_path)
        assert "js_runtimes" not in _CaptureYDL.last_opts
        assert d.js_runtimes == []

    def test_factory_threads_config_runtimes(self, tmp_path):
        cfg = _cfg(tmp_path)
        d = dl.get_downloader(cfg)
        assert d.js_runtimes == ["node"]
        cfg.sources.js_runtimes = ["quickjs"]
        d2 = dl.get_downloader(cfg)
        assert d2.js_runtimes == ["quickjs"]

    def test_unsupported_runtime_name_still_threads_through(self, tmp_path):
        # Validation is yt-dlp's job (it warns "Ignoring unsupported…");
        # the adapter never filters — the config value is the operator's.
        d = dl.YtDlpDownloader(
            js_runtimes=["node", "bogus"], youtube_dl_cls=_CaptureYDL
        )
        d.download("https://x/v", tmp_path)
        assert set(_CaptureYDL.last_opts["js_runtimes"]) == {"node", "bogus"}


class TestRemoteComponentsParam:
    def test_default_config_allows_ejs_github(self):
        assert Config().sources.remote_components == ["ejs:github"]

    def test_downloader_passes_remote_components_to_ytdlp(self, tmp_path):
        d = dl.YtDlpDownloader(
            remote_components=["ejs:github"], youtube_dl_cls=_CaptureYDL
        )
        d.download("https://x/v", tmp_path)
        assert _CaptureYDL.last_opts["remote_components"] == {"ejs:github"}

    def test_empty_list_omits_param(self, tmp_path):
        d = dl.YtDlpDownloader(remote_components=[], youtube_dl_cls=_CaptureYDL)
        d.download("https://x/v", tmp_path)
        assert "remote_components" not in _CaptureYDL.last_opts
        assert d.remote_components == []

    def test_factory_threads_config_components(self, tmp_path):
        cfg = _cfg(tmp_path)
        d = dl.get_downloader(cfg)
        assert d.js_runtimes == ["node"]
        assert d.remote_components == ["ejs:github"]
        cfg.sources.js_runtimes = ["quickjs"]
        cfg.sources.remote_components = []
        d2 = dl.get_downloader(cfg)
        assert d2.js_runtimes == ["quickjs"]
        assert d2.remote_components == []
