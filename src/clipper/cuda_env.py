"""Runtime user-local CUDA environment for in-process GPU face detection.

Background (debug 2026-12-06, dashboard RE-RUN failing at `layout`):

`scripts/cuda_env.sh` is a shell ritual. It prepends the user-local cuBLAS 13
+ cuDNN 9 library dirs (they live in the comfy-cli venv's `nvidia/`
site-packages — the system has no CUDA toolkit/cuDNN, no sudo) to
`LD_LIBRARY_PATH`, and pins `CUDA_VISIBLE_DEVICES=0`. It only takes effect in
a shell that SOURCES it.

The M12 dashboard runs the pipeline IN-PROCESS inside `clipper web`
(`runsvc.RunQueue` → `default_run_fn` → `worker.run_job`, no subprocess, no
shell). A web server started from a plain shell therefore never had those
dirs on `LD_LIBRARY_PATH`: onnxruntime's CUDA EP failed to `dlopen` cuBLAS /
cuDNN and silently selected `CPUExecutionProvider`, and
`YuNetOnnxDetector` failed loudly (by design, docs/spec/m6.md).

Two in-process mechanics, learned empirically on this host 2026-12-06:

1. `os.environ["LD_LIBRARY_PATH"]` after process start is IGNORED by glibc's
   dynamic loader for later `dlopen` calls — ld.so parses `LD_LIBRARY_PATH`
   once at process startup. (Verified: env set at runtime, onnxruntime STILL
   fails with "libcublasLt.so.13: cannot open shared object file".)
   We still PREPEND it (harmless, and useful for any child process), but it
   is NOT the mechanism that fixes in-process loading.
2. The mechanism that works: preload every `*.so*` under the resolved dirs
   with `ctypes.CDLL(path, mode=RTLD_GLOBAL)`. Once an object is mapped into
   the process, every later `dlopen` by soname (e.g. onnxruntime's
   `libonnxruntime_providers_cuda.so` needing `libcublasLt.so.13`) reuses it.
   Preloading is best-effort per file; a genuinely missing dependency is
   still surfaced LOUDLY by onnxruntime at session creation, which
   `adapters/faces.py` reports with diagnostics (`AppliedEnv.describe()`).

`CUDA_LIB_BASE` is honored exactly like `scripts/cuda_env.sh`
(`${CUDA_LIB_BASE:-<comfy-cli default>}`), which also keeps tests hermetic.

`CUDA_VISIBLE_DEVICES` is deliberately NOT mutated here: the ORT session is
already pinned to device 0 via `provider_options={"device_id": 0}`
(faces.py), mutating it mid-process is unreliable, and an inherited change
could leak into spawned child processes (e.g. the managed Ollama runtime).

Stdlib-only; `resolve_lib_dirs` is pure; CPU-only testable (tests patch
`_load_one`).
"""

from __future__ import annotations

import ctypes
import dataclasses
import os

__all__ = [
    "DEFAULT_LIB_BASE",
    "AppliedEnv",
    "apply_cuda_env",
    "preload_libs",
    "resolve_lib_dirs",
]

#: User-local CUDA libs (cuBLAS 13 / cuDNN 9) under the comfy-cli venv.
#: Same default as `scripts/cuda_env.sh`.
DEFAULT_LIB_BASE: str = (
    "/home/rbilal/.local/share/comfy-cli/lib/python3.10/site-packages/nvidia"
)

#: Keep ctypes handles alive for the process lifetime (a preloaded object
#: must stay mapped so later dlopens keep resolving against it).
_HANDLES: dict = {}


def _base_path(base: str | os.PathLike[str] | None = None) -> str:
    """Resolve the lib base: explicit arg → `$CUDA_LIB_BASE` → default."""
    if base is not None:
        return os.fspath(base)
    return os.environ.get("CUDA_LIB_BASE") or DEFAULT_LIB_BASE


def resolve_lib_dirs(
    base: str | os.PathLike[str] | None = None,
) -> list[str]:
    """Pure: the existing `cu13/lib` + `cudnn/lib` dirs under `base`, in
    loader order (cu13 before cudnn, matching `cuda_env.sh`), or `[]`."""
    base_path = _base_path(base)
    wanted = (
        os.path.join(base_path, "cu13", "lib"),
        os.path.join(base_path, "cudnn", "lib"),
    )
    return [d for d in wanted if os.path.isdir(d)]


def _load_one(path: str) -> ctypes.CDLL:
    """Load one shared library into the process, globally visible.

    Patched out in CPU tests (fake handles)."""
    handle = ctypes.CDLL(path, mode=ctypes.RTLD_GLOBAL)
    _HANDLES[path] = handle
    return handle


def preload_libs(dirs: list[str]) -> tuple[list[str], list[str]]:
    """Best-effort `RTLD_GLOBAL` preload of every shared object in `dirs`.

    Returns `(loaded, skipped)` as SORTED bare filenames
    (skipped entries carry the `OSError` reason, e.g.
    `libx.so.1(no such file)`). Order: dirs as given, names ascending."""
    loaded: list[str] = []
    skipped: list[str] = []
    for d in dirs:
        try:
            entries = sorted(os.listdir(d))
        except OSError as e:
            skipped.append(f"{d}(dir unreadable: {e})")
            continue
        for name in entries:
            if not (name.endswith(".so") or ".so." in name):
                continue
            path = os.path.join(d, name)
            if not os.path.isfile(path):
                continue
            try:
                _load_one(path)
                loaded.append(name)
            except OSError as e:
                skipped.append(f"{name}({e})")
    return loaded, skipped


@dataclasses.dataclass(frozen=True)
class AppliedEnv:
    """Result of `apply_cuda_env` — doubles as a diagnostics string."""

    dirs: tuple[str, ...] = ()
    loaded: tuple[str, ...] = ()
    skipped: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return bool(self.dirs) and bool(self.loaded)

    def describe(self) -> str:
        """Compact, message-safe summary for `FaceDetectorError` text."""
        if not self.dirs:
            return (
                "NONE found — verify the base dir `scripts/cuda_env.sh` "
                "uses (comfy-cli nvidia site-packages cu13/lib + cudnn/lib) "
                "or set CUDA_LIB_BASE"
            )
        parts = [
            f"dirs={len(self.dirs)}",
            f"preloaded={len(self.loaded)}",
            f"skipped={len(self.skipped)}"
            + (f" [{', '.join(self.skipped[:4])}]" if self.skipped else ""),
        ]
        return " ".join(parts)


def apply_cuda_env(
    base: str | os.PathLike[str] | None = None,
) -> AppliedEnv:
    """Make the user-local CUDA libs available in this process.

    1. Idempotently prepend the resolved dirs to `LD_LIBRARY_PATH`
       (child-process benefit; inert for this process under glibc).
    2. `RTLD_GLOBAL`-preload every shared object from them (the step that
       actually lets onnxruntime's CUDA EP `dlopen` succeed in-process).

    Returns an `AppliedEnv` (safe for error-message text). Idempotent:
    re-running never duplicates path entries or double-loads libraries."""
    dirs = resolve_lib_dirs(base)
    if not dirs:
        return AppliedEnv()

    current = os.environ.get("LD_LIBRARY_PATH", "")
    parts = [p for p in current.split(os.pathsep) if p]
    for d in reversed(dirs):  # result order: cu13, cudnn, then pre-existing
        if d not in parts:
            parts.insert(0, d)
    os.environ["LD_LIBRARY_PATH"] = os.pathsep.join(parts)

    loaded, skipped = preload_libs(dirs)
    return AppliedEnv(
        dirs=tuple(dirs), loaded=tuple(loaded), skipped=tuple(skipped)
    )
