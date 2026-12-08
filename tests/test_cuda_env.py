"""CPU-only tests for `clipper.cuda_env` (debug 2026-12-06).

Host hermeticity: every test passes an explicit `base` (tmp_path) or sets
`CUDA_LIB_BASE` itself — the comfy-cli default is never consulted, and the
real `ctypes` dlopen is patched out (`cuda_env._load_one`).
"""

from __future__ import annotations

import os

import pytest

import clipper.cuda_env as cuda_env


def _make_base(tmp_path, libs: dict[str, list[str]] | None = None) -> str:
    base = tmp_path / "nvidia"
    libs = libs or {"cu13/lib": [], "cudnn/lib": []}
    for subdir, names in libs.items():
        d = base / subdir
        d.mkdir(parents=True)
        for n in names:
            (d / n).write_bytes(b"dummy so bytes")
    return str(base)


# --- resolve_lib_dirs (pure) -------------------------------------------------


def test_resolve_returns_existing_dirs_in_loader_order(tmp_path):
    base = _make_base(tmp_path)
    assert cuda_env.resolve_lib_dirs(base) == [
        f"{base}/cu13/lib",
        f"{base}/cudnn/lib",
    ]


def test_resolve_filters_missing_dirs(tmp_path):
    base = tmp_path / "nvidia"
    (base / "cu13" / "lib").mkdir(parents=True)  # cudnn missing
    assert cuda_env.resolve_lib_dirs(base) == [f"{base}/cu13/lib"]


def test_resolve_missing_base_returns_empty(tmp_path):
    assert cuda_env.resolve_lib_dirs(tmp_path / "nowhere") == []


def test_resolve_explicit_arg_wins_over_env(tmp_path, monkeypatch):
    good = _make_base(tmp_path)
    monkeypatch.setenv("CUDA_LIB_BASE", str(tmp_path / "bad"))
    assert len(cuda_env.resolve_lib_dirs(good)) == 2


def test_resolve_honors_cuda_lib_base_env(tmp_path, monkeypatch):
    base = _make_base(tmp_path)
    monkeypatch.setenv("CUDA_LIB_BASE", base)
    assert len(cuda_env.resolve_lib_dirs()) == 2


# --- preload_libs (real dlopen patched out) ---------------------------------


def test_preload_loads_shared_objects_sorted_and_filters_non_so(tmp_path, monkeypatch):
    base = _make_base(
        tmp_path,
        {
            "cu13/lib": ["libcublas.so.13", "libcublasLt.so.13", "README.txt"],
            "cudnn/lib": ["libcudnn.so.9", "libcudnn_cnn_infer.so.9"],
        },
    )
    monkeypatch.setattr(cuda_env, "_load_one", lambda p: object())
    loaded, skipped = cuda_env.preload_libs(cuda_env.resolve_lib_dirs(base))
    assert loaded == [
        "libcublas.so.13",
        "libcublasLt.so.13",
        "libcudnn.so.9",
        "libcudnn_cnn_infer.so.9",
    ]
    assert skipped == []


def test_preload_reports_load_failures(tmp_path, monkeypatch):
    base = _make_base(tmp_path, {"cu13/lib": ["libgood.so.1", "libbad.so.2"]})
    calls = []

    def fake_load(path):
        calls.append(path)
        if "libbad" in path:
            raise OSError("no such file")
        return object()

    monkeypatch.setattr(cuda_env, "_load_one", fake_load)
    loaded, skipped = cuda_env.preload_libs(cuda_env.resolve_lib_dirs(base))
    assert loaded == ["libgood.so.1"]
    assert skipped == ["libbad.so.2(no such file)"]
    assert len(calls) == 2


def test_preload_empty_dirs(tmp_path, monkeypatch):
    base = _make_base(tmp_path)
    monkeypatch.setattr(cuda_env, "_load_one", lambda p: object())
    loaded, skipped = cuda_env.preload_libs(cuda_env.resolve_lib_dirs(base))
    assert loaded == [] and skipped == []


# --- apply_cuda_env (AppliedEnv) ---------------------------------------------


def _fake_load(monkeypatch, fail: bool = False):
    def fake_load(path):
        if fail:
            raise OSError("denied")
        return object()

    monkeypatch.setattr(cuda_env, "_load_one", fake_load)


def test_apply_prepends_dirs_and_reports_loads(tmp_path, monkeypatch):
    base = _make_base(
        tmp_path,
        {"cu13/lib": ["libcublasLt.so.13"], "cudnn/lib": ["libcudnn.so.9"]},
    )
    monkeypatch.setenv("LD_LIBRARY_PATH", "/opt/existing/lib")
    _fake_load(monkeypatch)
    applied = cuda_env.apply_cuda_env(base)
    assert applied.ok is True
    assert applied.dirs == (f"{base}/cu13/lib", f"{base}/cudnn/lib")
    assert applied.loaded == ("libcublasLt.so.13", "libcudnn.so.9")
    assert applied.skipped == ()
    assert os.environ["LD_LIBRARY_PATH"] == (
        f"{base}/cu13/lib:{base}/cudnn/lib:/opt/existing/lib"
    )


def test_apply_is_idempotent(tmp_path, monkeypatch):
    base = _make_base(tmp_path, {"cu13/lib": ["libx.so.1"]})
    monkeypatch.setenv("LD_LIBRARY_PATH", "")
    _fake_load(monkeypatch)
    first = cuda_env.apply_cuda_env(base)
    env_before = os.environ["LD_LIBRARY_PATH"]
    second = cuda_env.apply_cuda_env(base)
    assert os.environ["LD_LIBRARY_PATH"] == env_before
    assert first.dirs == second.dirs
    assert first.loaded == second.loaded


def test_apply_nothing_applicable_leaves_env_untouched(tmp_path, monkeypatch):
    monkeypatch.delenv("LD_LIBRARY_PATH", raising=False)
    applied = cuda_env.apply_cuda_env(tmp_path / "nowhere")
    assert applied.ok is False
    assert applied.dirs == () and applied.loaded == ()
    assert "LD_LIBRARY_PATH" not in os.environ


def test_apply_with_unset_ld_library_path(tmp_path, monkeypatch):
    base = _make_base(tmp_path, {"cu13/lib": ["libx.so.1"], "cudnn/lib": []})
    monkeypatch.delenv("LD_LIBRARY_PATH", raising=False)
    _fake_load(monkeypatch)
    applied = cuda_env.apply_cuda_env(base)
    assert os.environ["LD_LIBRARY_PATH"] == f"{base}/cu13/lib:{base}/cudnn/lib"
    assert applied.loaded == ("libx.so.1",)


def test_applied_env_describe_no_dirs():
    d = cuda_env.AppliedEnv().describe()
    assert "NONE found" in d and "CUDA_LIB_BASE" in d


def test_applied_env_describe_summary(tmp_path, monkeypatch):
    base = _make_base(tmp_path, {"cu13/lib": ["a.so.1", "b.so.2"]})
    _fake_load(monkeypatch, fail=True)
    applied = cuda_env.apply_cuda_env(base)
    assert applied.ok is False
    d = applied.describe()
    assert "dirs=1" in d and "preloaded=0" in d and "skipped=2" in d
    assert "a.so.1(denied)" in d


# --- CUDA 12 cuBLAS for ctranslate2 / faster-whisper (2026-12-07) ------------
#
# Job 33a01746a2964a5b8e76ae9d63b2a598 failed at `transcribe` with
# "Library libcublas.so.12 is not found or cannot be loaded": ctranslate2 4.9
# dlopens the CUDA **12** cuBLAS while onnxruntime's CUDA EP needs CUDA 13.


@pytest.fixture
def seal_cuda12_sources(monkeypatch):
    """Keep every real cu12 source (host bundle + venv wheel) out of a test."""
    monkeypatch.setattr(cuda_env, "_CUDA12_HOST_GLOBS", ())
    monkeypatch.setattr(cuda_env, "_CUDA12_PIP_MODULE", "clipper.no_such_mod")
    monkeypatch.delenv(cuda_env.CUDA12_LIB_DIR_ENV, raising=False)


class _FakeSpec:
    """Stands in for a `ModuleSpec` with one submodule search location."""

    def __init__(self, location: str):
        self.submodule_search_locations = (location,)


def _make_cuda12_dir(tmp_path, names: list[str], name: str = "cuda12") -> str:
    d = tmp_path / name
    d.mkdir()
    for n in names:
        (d / n).write_bytes(b"dummy so bytes")
    return str(d)


def test_resolve_cuda12_dirs_from_env_only(
    tmp_path, monkeypatch, seal_cuda12_sources
):
    d1 = _make_cuda12_dir(tmp_path, ["libcublas.so.12"])
    monkeypatch.setenv(cuda_env.CUDA12_LIB_DIR_ENV, f"{d1}:{tmp_path}/missing")
    assert cuda_env.resolve_cuda12_lib_dirs() == [d1]


def test_resolve_cuda12_dirs_empty_when_nothing_present(
    tmp_path, monkeypatch, seal_cuda12_sources
):
    monkeypatch.setenv(cuda_env.CUDA12_LIB_DIR_ENV, str(tmp_path / "nope"))
    assert cuda_env.resolve_cuda12_lib_dirs() == []


def test_resolve_cuda12_dirs_prefers_the_host_bundle(
    tmp_path, monkeypatch, seal_cuda12_sources
):
    """strata's cuda12 engine dir is the source of truth on this host — the
    venv wheel is only a fallback, and only ONE copy is ever resolved."""
    host = _make_cuda12_dir(tmp_path, ["libcublas.so.12"], name="engine-x-cuda12")
    wheel = _make_cuda12_dir(tmp_path, ["libcublas.so.12"], name="wheel-cuda12")
    marker = cuda_env._CUDA12_MARKER
    monkeypatch.setattr(
        cuda_env, "_CUDA12_HOST_GLOBS", (f"{tmp_path}/*cuda12*",)
    )
    monkeypatch.setattr(cuda_env, "_CUDA12_PIP_MODULE", "nvidia.cublas")
    monkeypatch.setattr(
        cuda_env.importlib.util, "find_spec", lambda _n: _FakeSpec(wheel)
    )
    assert cuda_env.resolve_cuda12_lib_dirs() == [host]
    assert os.path.isfile(os.path.join(host, marker))


def test_resolve_cuda12_dirs_falls_back_to_the_wheel(
    tmp_path, monkeypatch, seal_cuda12_sources
):
    site_packages = tmp_path / "site-packages" / "nvidia" / "cublas" / "lib"
    site_packages.mkdir(parents=True)
    (site_packages / "libcublas.so.12").write_bytes(b"dummy")
    monkeypatch.setattr(cuda_env, "_CUDA12_PIP_MODULE", "nvidia.cublas")
    monkeypatch.setattr(
        cuda_env.importlib.util,
        "find_spec",
        lambda _n: _FakeSpec(str(site_packages.parent)),
    )
    assert cuda_env.resolve_cuda12_lib_dirs() == [str(site_packages)]


def test_cuda12_version_reads_build_json(tmp_path):
    d = _make_cuda12_dir(tmp_path, [])
    assert cuda_env.cuda12_version(d) is None
    with open(os.path.join(d, "BUILD.json"), "w", encoding="utf-8") as fh:
        fh.write('{"cuda": "12.9"}')
    assert cuda_env.cuda12_version(d) == "12.9"
    assert cuda_env.cuda12_version(tmp_path / "nowhere") is None


def test_preload_local_libs_never_uses_the_global_loader(tmp_path, monkeypatch):
    d = _make_cuda12_dir(tmp_path, ["libcublas.so.12", "libcublasLt.so.12"])
    local_calls, global_calls = [], []
    monkeypatch.setattr(cuda_env, "_load_one_local", lambda p: local_calls.append(p))
    monkeypatch.setattr(cuda_env, "_load_one", lambda p: global_calls.append(p))
    loaded, skipped = cuda_env.preload_local_libs([d])
    assert loaded == ["libcublas.so.12", "libcublasLt.so.12"]
    assert skipped == []
    assert global_calls == []  # RTLD_GLOBAL would shadow ORT's cuBLAS 13


def test_load_one_local_uses_rtld_local(monkeypatch):
    seen = []

    def fake_cdll(path, mode=None):
        seen.append(mode)
        return object()

    monkeypatch.setattr(cuda_env.ctypes, "CDLL", fake_cdll)
    cuda_env._load_one_local("/nowhere/libcublas.so.12")
    assert seen == [cuda_env.ctypes.RTLD_LOCAL]


def test_apply_cuda12_env_reports_and_loads(
    tmp_path, monkeypatch, seal_cuda12_sources
):
    d = _make_cuda12_dir(tmp_path, ["libcublas.so.12"])
    monkeypatch.setenv(cuda_env.CUDA12_LIB_DIR_ENV, d)
    monkeypatch.setattr(cuda_env, "_load_one_local", lambda p: object())
    applied = cuda_env.apply_cuda12_env()
    assert applied.ok_local is True
    assert applied.local_dirs == (d,)
    assert applied.local_loaded == ("libcublas.so.12",)
    assert "cuda12=" in applied.describe()
    # the cu13 half stays untouched by the cu12 apply
    assert applied.dirs == () and applied.loaded == ()


def test_apply_cuda12_env_nothing_present(
    tmp_path, monkeypatch, seal_cuda12_sources
):
    monkeypatch.setenv(cuda_env.CUDA12_LIB_DIR_ENV, str(tmp_path / "nope"))
    applied = cuda_env.apply_cuda12_env()
    assert applied.ok_local is False
    assert applied.local_dirs == () and applied.local_loaded == ()
    assert "cuda12=" not in applied.describe()


def test_apply_runtime_applies_both_halves_once(tmp_path, monkeypatch):
    """`run_job` calls this per job — the memo must stop repeat work."""
    monkeypatch.setattr(cuda_env, "_RUNTIME_ENV", None)
    calls = {"cu13": 0, "cu12": 0}

    def fake_cu13():
        calls["cu13"] += 1
        return cuda_env.AppliedEnv(dirs=("/cu13",), loaded=("a.so.13",))

    def fake_cu12():
        calls["cu12"] += 1
        return cuda_env.AppliedEnv(
            local_dirs=("/cu12",), local_loaded=("b.so.12",)
        )

    monkeypatch.setattr(cuda_env, "apply_cuda_env", fake_cu13)
    monkeypatch.setattr(cuda_env, "apply_cuda12_env", fake_cu12)
    first = cuda_env.apply_runtime_cuda_env()
    second = cuda_env.apply_runtime_cuda_env()
    assert calls == {"cu13": 1, "cu12": 1}
    assert first is second
    assert first.ok is True and first.ok_local is True
    assert "cuda12=dirs=1 preloaded=1" in first.describe()
    refreshed = cuda_env.apply_runtime_cuda_env(refresh=True)
    assert calls == {"cu13": 2, "cu12": 2} and refreshed is not first


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(pytest.main([__file__, "-v"]))
