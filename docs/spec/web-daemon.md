# web-ctl — reliable dashboard start/stop/restart (QoL, 2026-12-09)

Status: **DECIDED 2026-12-09** (user: "make `clipper web` robust — handle
restarts even if the port is occupied, a reliable way to stop it, a
restart option, and an alias that starts the dashboard automatically").

## Problems (measured, not guessed)

1. `clipper web --stop` POSTs `/api/shutdown` — with `web.auth: true`
   that route requires a session, so stop ALWAYS answers 401. Stop must
   be **process-level**, not HTTP.
2. `clipper web` blindly binds; if an old instance holds the port, uvicorn
   dies with a raw traceback.
3. Starting the dashboard correctly required a dark invocation
   (`CLIPPER_WEB_AUTH=1 setsid nohup python -m clipper web …`), because
   plain `nohup` from a tool/ssh shell does not survive. Auth now lives
   in `config.yaml` (`web.auth: true`), so the env var is no longer
   needed — the invocation can be a normal command.

## Decisions

1. **New module `clipper/webctl.py`** — pure stdlib, one owner of all
   process facts: pidfile, /proc discovery, terminate, port probes,
   daemon spawn. CLI stays thin (arg parsing → webctl calls).
2. **Pidfile** `<data_dir>/run/web.pid` (the run dir already exists for
   `audit.log`). The SERVING process writes it at startup and clears it
   in `finally`. Contents: pid + port.
3. **Discovery** — `find_dashboard_pids(port)` scans `/proc/*/cmdline`
   for a clipper web SERVING process on that port: argv must contain a
   `clipper` entry, `web`, `--port <port>`, and must NOT contain a
   control verb (`--daemon/--stop/--status/--restart`) — those are the
   CALLER, not the server. Own pid excluded. This finds legacy manually
   started instances (`python -m clipper web --port 8000`) too.
4. **`--stop`** — pidfile first (verify alive + argv match, never kill a
   recycled pid blindly), else /proc discovery. SIGINT (graceful: uvicorn
   drains), wait ≤10 s, then SIGTERM. Idempotent: "not running" is not
   an error (exit 0); a port held by a NON-clipper process is an error
   with the offending pid when discoverable.
5. **Startup port check** — before binding: if the port is open, find a
   clipper dashboard and STOP it, wait for release, then bind (this is
   the "restart even if the port is occupied" case). A non-clipper
   holder → clean error, never kill a stranger's process.
6. **`--restart`** — stop (if found), then serve. **`--daemon`** —
   re-exec self (`sys.executable -m clipper web … --foreground`) detached
   (`start_new_session=True`, stdin devnull, stdout/err →
   `<data_dir>/run/web.log`), wait ≤15 s for the port, report the URL.
   `--restart --daemon` = stop then daemonize. **`--status`** — report
   running (pid) / stopped; exit 0/1.
7. **Auto-start** — user crontab `@reboot` line running
   `.venv/bin/clipper web --daemon` (no sudo; the crontab already exists
   for fan control + the UPnP keeper). Thin aliases in `~/.bashrc`
   (`clipup/clipdown/cliprestart/clipstat`). systemd
   (`deploy/clipper-web.service`) remains the sudo-installable upgrade
   path — `--foreground` keeps that unit valid unchanged.
8. **Hosting truth** — `tailscale serve` (443 → 127.0.0.1:8000) is an
   independent tailscaled-managed forward; it survives reboots and does
   NOT need the dashboard running. The only thing that must be alive is
   the dashboard process itself.

## Contract (pinned by tests/test_web_ctl.py)

- `cmdline_matches(argv, port)` — pure; serving shapes match, control
  verbs and other ports do not.
- pidfile write/read/clear round-trip; `clear` on missing file is a no-op.
- `port_open` true for a live listener, false for a closed port.
- `terminate(pid)` — SIGINT-then-SIGTERM actually stops a spawned process.
- CLI exposes `--stop --status --daemon --restart --foreground`.