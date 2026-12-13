"""Host telemetry contracts (user ask 2026-12-11 — the "strata monitor"
addition to the GPU page): CPU / RAM / load parsed from /proc, and a
best-effort /proc enrichment for GPU compute processes.

Pure core + thin I/O edge, per the project rules: every parser is a pure
function of TEXT (pinned against canned /proc excerpts); the only file
access takes an injectable ``proc_root`` so tests run against a fake tree.
No psutil, no new dependencies — /proc is the whole contract on Linux.

Honesty rules (zero-is-valid): a field the kernel didn't report is None,
never a fabricated zero; cpu_percent is a DELTA between two samples — the
first poll after boot returns None, not 0%.
"""

from __future__ import annotations

import os
import pwd

__all__ = [
    "parse_meminfo",
    "parse_stat_totals",
    "cpu_percent",
    "parse_loadavg",
    "describe_pid",
    "process_label",
    "sample",
]

_KIB_PER_MIB = 1024


def _kib_to_mib(kib: int | None) -> float | None:
    return None if kib is None else round(kib / _KIB_PER_MIB, 1)


def parse_meminfo(text: str) -> dict[str, float | None]:
    """``/proc/meminfo`` → the rendered subset, in MiB. Missing fields are
    None (the parser never invents zeros)."""
    raw: dict[str, int] = {}
    for line in text.splitlines():
        key, _, rest = line.partition(":")
        parts = rest.split()
        if parts and parts[0].isdigit():
            raw[key.strip()] = int(parts[0])  # kB by contract
    total = raw.get("MemTotal")
    avail = raw.get("MemAvailable")
    used = None
    if total is not None:
        # "used" the way free/htop report it: total − available (buffers and
        # page cache are reclaimable; counting them as used lies).
        used = total - (avail if avail is not None else 0)
    return {
        "mem_total_mib": _kib_to_mib(total),
        "mem_available_mib": _kib_to_mib(avail),
        "mem_used_mib": _kib_to_mib(used),
        "swap_total_mib": _kib_to_mib(raw.get("SwapTotal")),
        "swap_free_mib": _kib_to_mib(raw.get("SwapFree")),
    }


def parse_stat_totals(text: str) -> tuple[int, int] | None:
    """``/proc/stat`` aggregate line → (total_jiffies, idle_jiffies), or
    None when the file doesn't carry a cpu line."""
    for line in text.splitlines():
        if not line.startswith("cpu "):
            continue
        fields = [int(x) for x in line.split()[1:]]
        if len(fields) < 4:
            return None
        idle = fields[3] + (fields[4] if len(fields) > 4 else 0)  # idle + iowait
        return (sum(fields), idle)
    return None


def cpu_percent(
    prev: tuple[int, int] | None, cur: tuple[int, int] | None
) -> float | None:
    """Busy-percent between two (total, idle) samples. Either missing →
    None (the first poll after boot has no delta — honest null)."""
    if prev is None or cur is None:
        return None
    d_total = cur[0] - prev[0]
    d_idle = cur[1] - prev[1]
    if d_total <= 0:
        return 0.0
    return round(max(0.0, min(100.0, 100.0 * (d_total - d_idle) / d_total)), 1)


def parse_loadavg(text: str) -> tuple[float, float, float] | None:
    parts = text.split()
    if len(parts) < 3:
        return None
    try:
        return (float(parts[0]), float(parts[1]), float(parts[2]))
    except ValueError:
        return None


def describe_pid(pid: int, proc_root: str = "/proc") -> dict | None:
    """Best-effort /proc enrichment for one pid: ``{"user", "cmdline"}``.

    None when the pid is gone (or not ours to read) — the driver's own
    pid/name stay authoritative; this only ADDS context, never replaces
    it. cmdline is NUL-separated; rendered as space-joined text."""
    pid_dir = os.path.join(proc_root, str(pid))
    try:
        uid = os.stat(pid_dir).st_uid
        try:
            user: str | None = pwd.getpwuid(uid).pw_name
        except KeyError:
            user = None
        cmdline: str | None = None
        try:
            with open(os.path.join(pid_dir, "cmdline"), "rb") as fh:
                raw = fh.read().decode("utf-8", "replace")
            cmdline = " ".join(part for part in raw.split("\x00") if part) or None
        except OSError:
            pass
        return {"user": user, "cmdline": cmdline}
    except OSError:
        return None


#: Interpreter-like first tokens: the process identity is the interpreter
#: PLUS the script it runs (`python3 worker.py`), not the bare binary.
#: `python*` is a prefix test so versioned names (python3.11 — what the
#: project venv runs) count too.
_LABEL_INTERPRETERS = frozenset(
    {"node", "bash", "sh", "zsh", "uvicorn", "gunicorn"}
)


def _is_interpreter(basename: str) -> bool:
    return basename in _LABEL_INTERPRETERS or basename.startswith("python")


def _label_truncate(text: str, max_len: int) -> str:
    if max_len < 2:
        return text[:max_len]
    return text if len(text) <= max_len else text[: max_len - 1] + "\u2026"


def process_label(
    cmdline: str | None, name: str = "", max_len: int = 40
) -> str:
    """Human-readable process label from a /proc cmdline (F4 D-F4-2).

    PURE. Accepts the raw NUL-joined /proc form OR the space-joined form
    ``describe_pid`` ships. First MEANINGFUL token (flags skipped); the
    basename kills long path prefixes; an interpreter-like first token
    (or a ``.py`` path) joins the next meaningful token's basename.
    Empty/None/all-flag cmdline → the driver ``name`` (dead pid = honest
    null enrichment; the driver string stays the fallback, never blank).
    Truncated with ``\u2026`` at ``max_len``.
    """
    tokens = [t for t in (cmdline or "").replace("\x00", " ").split() if t]
    meaningful = [t for t in tokens if not t.startswith("-")]
    if not meaningful:
        return _label_truncate(name, max_len)
    first = meaningful[0].rsplit("/", 1)[-1]
    if _is_interpreter(first) or meaningful[0].endswith(".py"):
        if len(meaningful) > 1:
            script = meaningful[1].rsplit("/", 1)[-1]
            return _label_truncate(f"{first} {script}", max_len)
    return _label_truncate(first, max_len)


def sample(proc_root: str = "/proc") -> dict:
    """One host read (the I/O edge): raw stat totals + parsed meminfo +
    loadavg. The CALLER owns the delta (cpu_percent needs two samples);
    this function stays stateless and pure of side effects."""
    out: dict = {"stat_totals": None, "mem": {}, "load": None}
    try:
        with open(os.path.join(proc_root, "stat"), encoding="utf-8") as fh:
            out["stat_totals"] = parse_stat_totals(fh.read())
    except OSError:
        pass
    try:
        with open(os.path.join(proc_root, "meminfo"), encoding="utf-8") as fh:
            out["mem"] = parse_meminfo(fh.read())
    except OSError:
        pass
    try:
        with open(os.path.join(proc_root, "loadavg"), encoding="utf-8") as fh:
            out["load"] = parse_loadavg(fh.read())
    except OSError:
        pass
    return out
