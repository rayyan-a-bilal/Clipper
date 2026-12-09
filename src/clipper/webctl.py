"""Dashboard process control (web-ctl, docs/spec/web-daemon.md).

The one owner of every process fact about the QC dashboard: pidfile,
/proc discovery, termination, port probes and the detached spawn. Pure
stdlib; the CLI stays thin and uvicorn stays unaware.

Why this exists: `clipper web --stop` used to POST /api/shutdown, which
under `web.auth: true` requires a session — stop ALWAYS answered 401.
Stopping is a PROCESS concern, never an HTTP one.

Discovery reads /proc/*/cmdline and matches the SERVING argv shape
(`clipper` + `web` + `--port <port>`, no control verb) — control verbs
identify the CALLER (`clipper web --stop …`), which must never be
mistaken for the server. A recycled pid is re-verified against the same
matcher before any signal is sent.
"""

from __future__ import annotations

import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

#: verbs that mark a `clipper web …` invocation as a CONTROLLER, not the
#: server (the caller must never match discovery or be terminated).
_CONTROL_VERBS = ("--daemon", "--stop", "--status", "--restart")


# ---- pidfile ---------------------------------------------------------------


def pidfile_path(cfg: Any) -> Path:
    # resolved_data_dir — NOT cfg.paths.data_dir: the CLIPPER_DATA_DIR env
    # override lives in the property (config.py), and a pidfile written to
    # the raw field would orphan every other reader under the override
    # (caught 2026-12-09: a test clobbered the LIVE pidfile this way).
    return Path(cfg.resolved_data_dir) / "run" / "web.pid"


def write_pidfile(cfg: Any, pid: int, port: int) -> None:
    p = pidfile_path(cfg)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(f"{pid}\n{port}\n", encoding="utf-8")


def read_pidfile(cfg: Any) -> tuple[int, int] | None:
    """(pid, port) or None (missing/garbage — a stale pidfile is normal)."""
    try:
        lines = pidfile_path(cfg).read_text(encoding="utf-8").split()
        if len(lines) >= 2:
            return int(lines[0]), int(lines[1])
    except (OSError, ValueError):
        pass
    return None


def clear_pidfile(cfg: Any) -> None:
    try:
        pidfile_path(cfg).unlink(missing_ok=True)
    except OSError:
        pass


def clear_pidfile_if(cfg: Any, pid: int) -> None:
    """Clear ONLY when the pidfile names `pid` (audit A2, 2026-12-09): a
    server that loses a bind race must not delete the healthy instance's
    pidfile it just clobbered."""
    entry = read_pidfile(cfg)
    if entry and entry[0] == pid:
        clear_pidfile(cfg)


# ---- argv matching (pure) ----------------------------------------------------


def cmdline_matches(argv: list[str], port: int) -> bool:
    """True when argv is a clipper dashboard SERVER on `port`.

    Shape: a `clipper` entry (module `-m clipper` or the console script),
    the `web` subcommand, `--port <port>` — and NO control verb (those
    mark the caller, e.g. `clipper web --stop --port 8000`).
    """
    if any(v in argv for v in _CONTROL_VERBS):
        return False
    try:
        i = argv.index("web")
    except ValueError:
        return False
    has_clipper = any(a == "clipper" or a.endswith("/clipper") for a in argv)
    if not has_clipper:
        return False
    rest = argv[i + 1 :]
    return "--port" in rest and port == _port_value(rest)


def _port_value(argv: list[str]) -> int | None:
    try:
        i = argv.index("--port")
        return int(argv[i + 1])
    except (ValueError, IndexError):
        return None


def _read_cmdline(pid: int) -> list[str] | None:
    try:
        raw = Path(f"/proc/{pid}/cmdline").read_bytes()
    except OSError:
        return None
    if not raw:
        return None
    return [a for a in raw.decode("utf-8", "replace").split("\0") if a]


def find_dashboard_pids(port: int) -> list[int]:
    """Live clipper web servers on `port` (own pid excluded)."""
    me = os.getpid()
    found: list[int] = []
    try:
        entries = os.listdir("/proc")
    except OSError:
        return found
    for name in entries:
        if not name.isdigit():
            continue
        pid = int(name)
        if pid == me:
            continue
        argv = _read_cmdline(pid)
        if argv and cmdline_matches(argv, port):
            found.append(pid)
    return found


# ---- termination -------------------------------------------------------------


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True  # exists, not ours
    # An UNREAPED CHILD is a zombie: it has EXITED (kill(0) still
    # succeeds) — treat it as dead or terminate() would wait out the
    # full grace period on a process that is already gone.
    try:
        state = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
        return state != "Z"
    except (OSError, IndexError):
        return True


def terminate(pid: int, grace: float = 10.0) -> bool:
    """SIGINT (graceful: uvicorn drains) → wait → SIGTERM. False if the
    pid is not a live process."""
    if not _alive(pid):
        return False
    try:
        os.kill(pid, signal.SIGINT)
    except ProcessLookupError:
        return False
    deadline = time.monotonic() + grace
    while time.monotonic() < deadline:
        if not _alive(pid):
            return True
        time.sleep(0.1)
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        return True
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline:
        if not _alive(pid):
            return True
        time.sleep(0.1)
    return not _alive(pid)


def stop_dashboard(cfg: Any, port: int, grace: float = 10.0) -> list[int]:
    """Stop every dashboard on `port` (pidfile first, /proc as backup —
    legacy manual instances have no pidfile). Returns the stopped pids.
    Never touches a pid that fails argv re-verification."""
    stopped: list[int] = []
    cand: set[int] = set(find_dashboard_pids(port))
    entry = read_pidfile(cfg)
    if entry and entry[1] == port and entry[0] in cand:
        pass  # pidfile pid already discovered
    elif entry and entry[1] == port:
        argv = _read_cmdline(entry[0])
        if argv and cmdline_matches(argv, port):
            cand.add(entry[0])
    for pid in sorted(cand):
        if terminate(pid, grace=grace):
            stopped.append(pid)
    clear_pidfile(cfg)  # stale after a stop, whether or not we killed it
    return stopped


# ---- port probes -------------------------------------------------------------


def port_open(port: int, host: str = "127.0.0.1", timeout: float = 0.5) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def wait_port_closed(port: int, timeout: float = 15.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not port_open(port):
            return True
        time.sleep(0.2)
    return not port_open(port)


def wait_port_open(port: int, timeout: float = 15.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if port_open(port):
            return True
        time.sleep(0.2)
    return port_open(port)


# ---- detached spawn ------------------------------------------------------------


def daemon_log_path(cfg: Any) -> Path:
    # resolved field — the env override lives there (audit A1, 2026-12-09;
    # same bug class as the pidfile one). Logs sit next to the pidfile.
    return Path(cfg.resolved_data_dir) / "run" / "web.log"


_LOG_MAX_BYTES = 8 * 1024 * 1024


def _rotate_log_if_big(log: Path) -> None:
    """Audit A4: web.log appended forever. Single-generation rotation at
    8 MiB — enough history to diagnose, bounded disk."""
    try:
        if log.exists() and log.stat().st_size > _LOG_MAX_BYTES:
            log.replace(log.with_suffix(".log.1"))
    except OSError:
        pass


def spawn_daemon(cfg: Any, host: str, port: int, log: Path | None = None) -> Path:
    """Re-exec self detached; wait for the port; return the log path.

    Raises RuntimeError when the child dies before the port opens (the
    log tail is the caller's to surface)."""
    log = Path(log) if log else daemon_log_path(cfg)
    log.parent.mkdir(parents=True, exist_ok=True)
    _rotate_log_if_big(log)
    cmd = [
        sys.executable,
        "-m",
        "clipper",
        "web",
        "--host",
        host,
        "--port",
        str(port),
        "--foreground",
    ]
    with open(log, "ab") as fh:
        proc = subprocess.Popen(
            cmd,
            stdout=fh,
            stderr=fh,
            stdin=subprocess.DEVNULL,
            start_new_session=True,  # survives the parent shell/ssh session
            cwd=str(Path.cwd()),
        )
    if not wait_port_open(port, timeout=20.0):
        tail = ""
        try:
            tail = "\n".join(
                log.read_text(encoding="utf-8", errors="replace")
                .splitlines()[-15:]
            )
        except OSError:
            pass
        raise RuntimeError(
            f"dashboard did not come up on port {port} "
            f"(child pid {proc.pid}) — log tail:\n{tail}"
        )
    return log
