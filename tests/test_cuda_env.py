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


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(pytest.main([__file__, "-v"]))
