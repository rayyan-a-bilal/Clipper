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
    def __init__(self, tmp: Path):
        self.paths = type("P", (), {"data_dir": str(tmp)})()
        # webctl reads the RESOLVED field (env-override aware, 2026-12-09)
        self.resolved_data_dir = tmp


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
