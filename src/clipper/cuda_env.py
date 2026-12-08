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

A SECOND, INDEPENDENT CUDA STACK lives in the same process (debug
2026-12-07, job `33a01746a2964a5b8e76ae9d63b2a598` failing at `transcribe`
with `Library libcublas.so.12 is not found or cannot be loaded`):

- onnxruntime 1.32's CUDA EP is built against **CUDA 13**
  (`libcublas.so.13` / `libcublasLt.so.13` / `libcudnn.so.9`) — the dirs
  above;
- ctranslate2 4.9 (faster-whisper, `adapters/asr.py`) is built against
  **CUDA 12** and `dlopen`s `libcublas.so.12` itself (`cublas_stub.cc`,
  verified by `strings` on `ctranslate2.libs/libctranslate2-*.so.4.9.0`).

Nothing on this host put a CUDA **12** cuBLAS on the loader path: the
comfy-cli venv is cu13-only, the system has no toolkit and no sudo. The CUDA
12 bundle that DOES exist on this box is **strata's cuda12 engine dir**
(`~/.local/share/strata/components/shapes/*/engine/*cuda12*/`, `BUILD.json`
`"cuda": "12.9"`, sm_60…120) — the same 12.9 line this machine is pinned to,
already on disk and already exercised by the running strata engine. So
clipper reuses THAT (read-only mmap; many processes may map one `.so`) and
installs nothing: one CUDA 12 copy per host, no drift, no sudo, no second
cuBLAS. `ollama`'s `/usr/local/lib/ollama/cuda_v12` is the next candidate,
and the `nvidia-cublas-cu12` wheel in this venv is a last-resort fallback
(only used when neither host dir exists — install with
`pip install nvidia-cublas-cu12==12.9.3.13`). `$CLIPPER_CUDA12_LIB_DIR`
(colon-separated dirs) overrides all of it.

Those cu12 objects are preloaded `RTLD_LOCAL`, NOT `RTLD_GLOBAL`: cuBLAS 12
and 13 export the same unversioned symbols (`cublasCreate_v2`,
`cublasGemmEx`, …), and a GLOBAL cu12 would enter the global symbol scope
ahead of onnxruntime's own `libcublas.so.13` NEEDED binding. `RTLD_LOCAL` is
enough — glibc matches a later `dlopen("libcublas.so.12")` against the
already-loaded object's soname (verified 2026-12-07), which is exactly what
ctranslate2's stub does.

Only ONE cu12 source is ever used (first hit wins) — mapping two cuBLAS 12
copies into one process would just waste ~850 MB of address space.

`CUDA_LIB_BASE` is honored exactly like `scripts/cuda_env.sh`
(`${CUDA_LIB_BASE:-<comfy-cli default>}`), which also keeps tests hermetic.
The cu12 side is sealed the same way, with `CLIPPER_CUDA12_LIB_DIR`
(colon-separated dirs) overriding the wheel lookup.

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
import glob
import importlib.util
import json
import os

__all__ = [
    "DEFAULT_LIB_BASE",
    "CUDA12_LIB_DIR_ENV",
    "AppliedEnv",
    "apply_cuda12_env",
    "apply_cuda_env",
    "apply_runtime_cuda_env",
    "cuda12_version",
    "preload_libs",
    "preload_local_libs",
    "resolve_cuda12_lib_dirs",
    "resolve_lib_dirs",
]

#: User-local CUDA libs (cuBLAS 13 / cuDNN 9) under the comfy-cli venv.
#: Same default as `scripts/cuda_env.sh`.
DEFAULT_LIB_BASE: str = (
    "/home/rbilal/.local/share/comfy-cli/lib/python3.10/site-packages/nvidia"
)

#: cuBLAS 12 for ctranslate2 / faster-whisper (`adapters/asr.py`). Reuses the
#: CUDA 12 bundle already on this host (strata's cuda12 engine dir, then
#: ollama's), then the `nvidia-cublas-cu12` wheel of THIS venv;
#: `$CLIPPER_CUDA12_LIB_DIR` (colon-separated dirs) overrides all of it.
CUDA12_LIB_DIR_ENV: str = "CLIPPER_CUDA12_LIB_DIR"
_CUDA12_PIP_MODULE = "nvidia.cublas"
#: Searched in this order; the first dir holding `_CUDA12_MARKER` wins.
_CUDA12_HOST_GLOBS: tuple[str, ...] = (
    "~/.local/share/strata/components/shapes/*/engine/*cuda12*",
    "/usr/local/lib/ollama/cuda_v12",
)
_CUDA12_MARKER = "libcublas.so.12"

#: Keep ctypes handles alive for the process lifetime (a preloaded object
#: must stay mapped so later dlopens keep resolving against it).
_HANDLES: dict = {}

#: `apply_runtime_cuda_env` memo (both preloads are idempotent, but the
#: resolution + listing is not free and `run_job` calls it per job).
_RUNTIME_ENV: AppliedEnv | None = None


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


def _host_cuda12_dirs() -> list[str]:
    """First CUDA 12 bundle already installed on this host, or `[]`.

    strata's cuda12 engine dirs (pinned `"cuda": "12.9"` in `BUILD.json`),
    then ollama's `cuda_v12`. Read-only reuse — the files are only `mmap`ed,
    never modified, so a running strata engine is unaffected.
    """
    for pattern in _CUDA12_HOST_GLOBS:
        for candidate in sorted(glob.glob(os.path.expanduser(pattern))):
            if os.path.isfile(os.path.join(candidate, _CUDA12_MARKER)):
                return [candidate]
    return []


def _pip_cuda12_dirs() -> list[str]:
    """`nvidia/cublas/lib` of the `nvidia-cublas-cu12` wheel, or `[]`."""
    try:
        spec = importlib.util.find_spec(_CUDA12_PIP_MODULE)
    except (ImportError, ValueError):  # pragma: no cover - odd installers
        spec = None
    for location in getattr(spec, "submodule_search_locations", None) or ():
        candidate = os.path.join(str(location), "lib")
        if os.path.isdir(candidate):
            return [candidate]
    return []


def cuda12_version(lib_dir: str | os.PathLike[str]) -> str | None:
    """The CUDA version a bundle declares (strata's `BUILD.json` `"cuda"`),
    or `None` when unknown (e.g. a bare wheel dir). Diagnostics only."""
    build = os.path.join(os.fspath(lib_dir), "BUILD.json")
    try:
        with open(build, encoding="utf-8") as fh:
            value = json.load(fh).get("cuda")
    except (OSError, ValueError):
        return None
    return str(value) if value else None


def resolve_cuda12_lib_dirs() -> list[str]:
    """Pure: the ONE dir holding the CUDA **12** cuBLAS for ctranslate2.

    First source that yields a directory wins (never mix copies):

    1. `$CLIPPER_CUDA12_LIB_DIR` entries (explicit operator override, in the
       order given);
    2. a host bundle — strata's cuda12 engine dir, then ollama's `cuda_v12`;
    3. the `nvidia-cublas-cu12` wheel of this venv.

    `[]` means "no cuBLAS 12 here"; nothing is raised, and `adapters/asr.py`
    still fails loudly through ctranslate2's own error.
    """
    env_dirs: list[str] = []
    for part in (os.environ.get(CUDA12_LIB_DIR_ENV) or "").split(os.pathsep):
        part = part.strip()
        if part and os.path.isdir(part) and part not in env_dirs:
            env_dirs.append(part)
    if env_dirs:
        return env_dirs
    return _host_cuda12_dirs() or _pip_cuda12_dirs()


def _load_one(path: str) -> ctypes.CDLL:
    """Load one shared library into the process, globally visible.

    Patched out in CPU tests (fake handles)."""
    handle = ctypes.CDLL(path, mode=ctypes.RTLD_GLOBAL)
    _HANDLES[path] = handle
    return handle


def _load_one_local(path: str) -> ctypes.CDLL:
    """Load one shared library WITHOUT entering the global symbol scope.

    Used for the CUDA 12 cuBLAS so onnxruntime's CUDA 13 cuBLAS keeps binding
    to its own object. Patched out in CPU tests (fake handles)."""
    handle = ctypes.CDLL(path, mode=ctypes.RTLD_LOCAL)
    _HANDLES[path] = handle
    return handle


def _preload(dirs: list[str], loader) -> tuple[list[str], list[str]]:
    """Shared body of `preload_libs` / `preload_local_libs`."""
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
                loader(path)
                loaded.append(name)
            except OSError as e:
                skipped.append(f"{name}({e})")
    return loaded, skipped


def preload_libs(dirs: list[str]) -> tuple[list[str], list[str]]:
    """Best-effort `RTLD_GLOBAL` preload of every shared object in `dirs`.

    Returns `(loaded, skipped)` as SORTED bare filenames
    (skipped entries carry the `OSError` reason, e.g.
    `libx.so.1(no such file)`). Order: dirs as given, names ascending."""
    return _preload(dirs, _load_one)


def preload_local_libs(dirs: list[str]) -> tuple[list[str], list[str]]:
    """Same as `preload_libs`, but `RTLD_LOCAL` (see `_load_one_local`)."""
    return _preload(dirs, _load_one_local)


@dataclasses.dataclass(frozen=True)
class AppliedEnv:
    """Result of `apply_cuda_env` — doubles as a diagnostics string."""

    dirs: tuple[str, ...] = ()
    loaded: tuple[str, ...] = ()
    skipped: tuple[str, ...] = ()
    #: CUDA 12 cuBLAS preloaded `RTLD_LOCAL` for ctranslate2 (2026-12-07).
    local_dirs: tuple[str, ...] = ()
    local_loaded: tuple[str, ...] = ()
    local_skipped: tuple[str, ...] = ()

    @property
    def ok(self) -> bool:
        return bool(self.dirs) and bool(self.loaded)

    @property
    def ok_local(self) -> bool:
        """True when a CUDA 12 cuBLAS was found AND loaded."""
        return bool(self.local_dirs) and bool(self.local_loaded)

    def describe(self) -> str:
        """Compact, message-safe summary for `FaceDetectorError` text."""
        has_local = bool(self.local_dirs or self.local_loaded or self.local_skipped)
        if not self.dirs and not has_local:
            return (
                "NONE found — verify the base dir `scripts/cuda_env.sh` "
                "uses (comfy-cli nvidia site-packages cu13/lib + cudnn/lib) "
                "or set CUDA_LIB_BASE"
            )
        parts = []
        if self.dirs or self.loaded or self.skipped:
            parts.append(
                "cuda13="
                + f"dirs={len(self.dirs)} "
                + f"preloaded={len(self.loaded)} "
                + f"skipped={len(self.skipped)}"
                + (f" [{', '.join(self.skipped[:4])}]" if self.skipped else "")
            )
        else:
            parts.append("cuda13=NONE found (set CUDA_LIB_BASE)")
        if has_local:
            version = (
                cuda12_version(self.local_dirs[0]) if self.local_dirs else None
            )
            parts.append(
                "cuda12="
                + (f"{version} " if version else "")
                + f"dirs={len(self.local_dirs)} "
                + f"preloaded={len(self.local_loaded)} "
                + f"skipped={len(self.local_skipped)}"
                + (
                    f" [{', '.join(self.local_skipped[:4])}]"
                    if self.local_skipped
                    else ""
                )
            )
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


def apply_cuda12_env() -> AppliedEnv:
    """Make the CUDA **12** cuBLAS available to ctranslate2 in this process.

    Preloads the resolved dirs `RTLD_LOCAL` (never globally — see the module
    docstring). Returns an `AppliedEnv` carrying only the `local_*` fields;
    `AppliedEnv.ok_local` says whether a usable cuBLAS 12 was found. Does NOT
    touch `LD_LIBRARY_PATH`: the cu12 dirs belong to this venv only, and a
    child process that needs them should get them from its own venv.
    """
    dirs = resolve_cuda12_lib_dirs()
    if not dirs:
        return AppliedEnv()
    loaded, skipped = preload_local_libs(dirs)
    return AppliedEnv(
        local_dirs=tuple(dirs),
        local_loaded=tuple(loaded),
        local_skipped=tuple(skipped),
    )


def apply_runtime_cuda_env(refresh: bool = False) -> AppliedEnv:
    """Apply BOTH stacks for one process: cu13 `RTLD_GLOBAL` (onnxruntime)
    + cu12 `RTLD_LOCAL` (ctranslate2 / faster-whisper).

    Memoised: `run_job` calls this on every job, and re-listing/re-dlopening
    ~850 MB of cuBLAS per job would be silly. `refresh=True` forces a re-run
    (tests). Both halves stay idempotent on their own.
    """
    global _RUNTIME_ENV
    if _RUNTIME_ENV is not None and not refresh:
        return _RUNTIME_ENV
    cu13 = apply_cuda_env()
    cu12 = apply_cuda12_env()
    _RUNTIME_ENV = AppliedEnv(
        dirs=cu13.dirs,
        loaded=cu13.loaded,
        skipped=cu13.skipped,
        local_dirs=cu12.local_dirs,
        local_loaded=cu12.local_loaded,
        local_skipped=cu12.local_skipped,
    )
    return _RUNTIME_ENV
