"""Dashboard process control contract (web-ctl, docs/spec/web-daemon.md).

`clipper web --stop` used to POST /api/shutdown — with auth ON that route
requires a session, so stop ALWAYS 401'd. Process control is now a pure
stdlib module (clipper.webctl): pidfile, /proc discovery, SIGINT→SIGTERM
termination, port probes, detached spawn. These tests pin the mechanics
without booting uvicorn (CPU-only, no GPU, no network beyond localhost).
"""

from __future__ import annotations

import socket
import subprocess
import sys
from pathlib import Path

import pytest

from clipper import webctl

# ---- argv matching (pure) ------------------------------------------------


def test_serving_shapes_match():
    # the manual invocation from the incident + the daemon child + venv script
    assert webctl.cmdline_matches(
        ["python", "-m", "clipper", "web", "--port", "8000"], 8000
    )
    assert webctl.cmdline_matches(
        ["/home/rbilal/clipper/.venv/bin/python", "-m", "clipper", "web",
         "--host", "127.0.0.1", "--port", "8000"], 8000
    )
    assert webctl.cmdline_matches(
        ["/home/rbilal/clipper/.venv/bin/clipper", "web", "--port", "8000"], 8000
    )


def test_control_verbs_and_other_ports_do_not_match():
    # the CALLER of --daemon/--stop/... is not the server
    for verb in ("--daemon", "--stop", "--status", "--restart"):
        assert not webctl.cmdline_matches(
            ["clipper", "web", verb, "--port", "8000"], 8000
        ), verb
    # a server on ANOTHER port must not match
    assert not webctl.cmdline_matches(
        ["python", "-m", "clipper", "web", "--port", "9000"], 8000
    )
    # unrelated processes
    assert not webctl.cmdline_matches(["vim", "clipper", "web"], 8000)
    assert not webctl.cmdline_matches(
        ["python", "-m", "other.web", "--port", "8000"], 8000)


# ---- pidfile -------------------------------------------------------------


class _Cfg:
    """Mirrors the real Config contract webctl relies on: raw paths.data_dir
    plus the env-aware resolved_data_dir property."""

    def __init__(self, tmp: Path):
        self._tmp = tmp
        self.paths = type("P", (), {"data_dir": str(tmp)})()

    @property
    def resolved_data_dir(self) -> Path:
        import os

        return Path(os.environ.get("CLIPPER_DATA_DIR", str(self._tmp)))


def test_pidfile_roundtrip(tmp_path):
    cfg = _Cfg(tmp_path)
    assert webctl.read_pidfile(cfg) is None
    webctl.write_pidfile(cfg, 4242, 8000)
    assert webctl.read_pidfile(cfg) == (4242, 8000)
    webctl.clear_pidfile(cfg)
    assert webctl.read_pidfile(cfg) is None
    # clearing a missing pidfile is a no-op, not an error
    webctl.clear_pidfile(cfg)


def test_pidfile_tolerates_garbage(tmp_path):
    cfg = _Cfg(tmp_path)
    p = tmp_path / "run" / "web.pid"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text("not-a-pidfile", encoding="utf-8")
    assert webctl.read_pidfile(cfg) is None


# ---- port probe + termination mechanics -----------------------------------


def test_port_open_probe():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen(1)
    port = s.getsockname()[1]
    try:
        assert webctl.port_open(port) is True
        # a definitely-closed port (bind, note, close)
        s2 = socket.socket()
        s2.bind(("127.0.0.1", 0))
        dead = s2.getsockname()[1]
        s2.close()
        assert webctl.port_open(dead) is False
    finally:
        s.close()


def test_terminate_stops_a_process():
    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"])
    try:
        assert webctl.terminate(proc.pid, grace=5) is True
        proc.wait(timeout=5)
        assert proc.poll() is not None
    finally:
        if proc.poll() is None:
            proc.kill()


def test_terminate_missing_pid_is_false():
    # a pid that cannot exist: allocate then reap
    proc = subprocess.Popen([sys.executable, "-c", "pass"])
    proc.wait()
    assert webctl.terminate(proc.pid, grace=1) is False


# ---- waiters ---------------------------------------------------------------


def test_wait_port_closed(tmp_path):
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen(1)
    port = s.getsockname()[1]
    assert webctl.wait_port_closed(port, timeout=0.2) is False  # still open
    s.close()
    assert webctl.wait_port_closed(port, timeout=2) is True


def test_wait_port_open():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen(1)
    port = s.getsockname()[1]
    try:
        assert webctl.wait_port_open(port, timeout=2) is True
    finally:
        s.close()


# ---- CLI surface -----------------------------------------------------------


def test_cli_exposes_the_control_flags():
    import inspect

    import clipper.cli as cli

    # typer's @app.command() returns the original function; its signature
    # IS the flag surface.
    sig = inspect.signature(cli.web)
    for name in ("stop", "status", "daemon", "restart", "foreground"):
        assert name in sig.parameters, f"clipper web is missing --{name}"


# ---- daemon-branch semantics (idempotent start; restart forces) ----------


def test_daemon_is_noop_when_already_running(monkeypatch, capsys):
    """Live-test catch (2026-12-09): the first implementation treated ANY
    running instance as stale and bounced it. `--daemon` must be a no-op
    unless `--restart` forces — the @reboot line and a manual clipup must
    never restart a healthy dashboard."""
    import typer

    from clipper import cli
    from clipper import webctl as w

    spawned = []
    monkeypatch.setattr(w, "find_dashboard_pids", lambda port: [4242])
    monkeypatch.setattr(
        w, "spawn_daemon", lambda cfg, host, port: spawned.append(port) or Path("x")
    )
    with pytest.raises(typer.Exit):
        cli.web(stop=False, status=False, daemon=True, restart=False,
                foreground=False, host="127.0.0.1", port=8000)
    assert not spawned
    assert "Already running" in capsys.readouterr().out


def test_daemon_restart_forces_even_when_running(monkeypatch):
    import typer

    from clipper import cli
    from clipper import webctl as w

    spawned = []
    stopped = []
    monkeypatch.setattr(w, "find_dashboard_pids", lambda port: [4242])
    monkeypatch.setattr(
        w, "stop_dashboard", lambda cfg, port: stopped.append(port) or [4242]
    )
    monkeypatch.setattr(w, "wait_port_closed", lambda port, timeout=15.0: True)
    monkeypatch.setattr(
        w, "spawn_daemon", lambda cfg, host, port: spawned.append(port) or Path("x")
    )
    with pytest.raises(typer.Exit):
        cli.web(stop=False, status=False, daemon=True, restart=True,
                foreground=False, host="127.0.0.1", port=8000)
    assert stopped == [8000] and spawned == [8000]


def test_bare_web_refuses_occupied_port_without_killing(monkeypatch):
    """2026-12-09 incident reversal: silent takeover was REMOVED after it
    killed the live dashboard from a stray test run (and, in the field,
    couples the server's life to whatever terminal typed `clipper web`).
    Bare web must REFUSE and point at --restart; it must never stop a
    running instance."""
    import typer

    from clipper import cli
    from clipper import webctl as w

    killed = []
    monkeypatch.setattr(w, "port_open", lambda port: True)
    monkeypatch.setattr(w, "find_dashboard_pids", lambda port: [4242])
    monkeypatch.setattr(
        w, "stop_dashboard", lambda cfg, port: killed.append(port) or []
    )
    with pytest.raises(typer.Exit):
        cli.web(stop=False, status=False, daemon=False, restart=False,
                foreground=False, host="127.0.0.1", port=8000)
    assert killed == []  # refused, did NOT kill


# ---- audit 2026-12-09 (pass 2) --------------------------------------------


def test_daemon_log_path_honors_env_override(tmp_path, monkeypatch):
    """FINDING A1: daemon_log_path read the RAW cfg.paths.data_dir,
    bypassing the CLIPPER_DATA_DIR override — same bug class as the
    pidfile one. Logs must land next to the pidfile, wherever that is."""
    monkeypatch.setenv("CLIPPER_DATA_DIR", str(tmp_path / "override"))
    cfg = _Cfg(tmp_path)  # raw field says tmp_path; env says override
    assert webctl.daemon_log_path(cfg) == tmp_path / "override" / "run" / "web.log"
    assert webctl.pidfile_path(cfg) == tmp_path / "override" / "run" / "web.pid"


def test_clear_pidfile_if_only_ours(tmp_path):
    """FINDING A2: a server that fails to bind must NOT delete a pidfile
    belonging to the healthy instance it raced with. The cli finally-block
    uses clear_pidfile_if(cfg, os.getpid()): clear only our own."""
    cfg = _Cfg(tmp_path)
    webctl.write_pidfile(cfg, 4242, 8000)  # someone else's pidfile
    webctl.clear_pidfile_if(cfg, 9999)     # we are 9999
    assert webctl.read_pidfile(cfg) == (4242, 8000)  # untouched
    webctl.clear_pidfile_if(cfg, 4242)     # we ARE the owner
    assert webctl.read_pidfile(cfg) is None


def test_spawn_daemon_rotates_oversize_log(tmp_path):
    """FINDING A4: web.log grew unbounded (append forever). >8 MiB is
    rotated to web.log.1 (single generation) before the child opens it."""
    log = tmp_path / "run" / "web.log"
    log.parent.mkdir(parents=True)
    log.write_bytes(b"x" * (9 * 1024 * 1024))
    # call the rotation seam directly (spawn itself needs a real child)
    webctl._rotate_log_if_big(log)
    assert not log.exists()
    assert (tmp_path / "run" / "web.log.1").stat().st_size == 9 * 1024 * 1024
    # and a small log is never rotated
    log.write_bytes(b"tiny")
    webctl._rotate_log_if_big(log)
    assert log.read_bytes() == b"tiny"


def test_status_works_without_config(monkeypatch):
    """FINDING A3: `--status` needs NO config (pure /proc scan), and the
    other branches must answer a StorageError cleanly — a missing/unmounted
    storage root is exactly when the operator reaches for clipstat/clipdown,
    so they must never get a traceback or a hard dependency on the mount."""
    from typer.testing import CliRunner

    from clipper import cli
    from clipper.config import StorageError

    def boom():
        raise StorageError("storage root unavailable")

    monkeypatch.setattr(cli, "get_config", boom)
    result = CliRunner().invoke(cli.app, ["web", "--status"])
    # exit 0 (running) or 1 (stopped) — but NEVER an unhandled exception
    assert result.exit_code in (0, 1)
    assert result.exception is None or isinstance(result.exception, SystemExit)
