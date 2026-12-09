# Security & Robustness Audit — 2026-12-09 (pass 2)

Scope: everything added since the 2026-12-08 audit (`docs/SECURITY-AUDIT-2026-12-08.md`):
`webctl.py` + the new `clipper web` CLI surface, the config fallback,
m14 motion/freshness code (`progress.py`, `livepoll.js`, clip-grid partial),
plus a re-scan of the standing surface (auth, gates, sessions, media).

Method: read the new code cold, then probe the live system (timing, auth
responses, pidfile invariants, watchdog cost). Suite baseline 1365 → 1369.

## Findings (all FIXED, each pinned by a test in `tests/test_web_ctl.py`)

### A1 — `daemon_log_path` bypassed the `CLIPPER_DATA_DIR` override (MEDIUM)
Same bug class as the pidfile one fixed the same night: it read the raw
`cfg.paths.data_dir`, so under the env override, logs would have gone to
the wrong tree (and backfill/diagnosis would look in the wrong place).
Now uses `resolved_data_dir`. Test: `test_daemon_log_path_honors_env_override`.

### A2 — pidfile clobber on a lost bind race (LOW)
Two servers starting simultaneously: the loser wrote its own pid over the
winner's, failed to bind, and its `finally` deleted the file — leaving the
healthy instance unrecorded. Now `clear_pidfile_if(cfg, pid)` clears only
when the file names OUR pid. Test: `test_clear_pidfile_if_only_ours`.

### A3 — `--status` depended on a healthy storage root (LOW)
`config = get_config()` ran before every branch and raises `StorageError`
when the storage root is unmounted/unwritable — i.e. exactly when the
operator reaches for `clipstat`/`clipdown`, they would have gotten a
traceback (and `clipdown` would have been unusable). `--status` is now a
pure `/proc` scan that needs no config at all; the other branches answer a
config failure with a clean one-line error. Test: `test_status_works_without_config`.

### A4 — `web.log` grew unbounded (LOW)
Append-forever under INFO logging. Single-generation rotation at 8 MiB
(`web.log.1`) before each daemon spawn. Test: `test_spawn_daemon_rotates_oversize_log`.

## Verified sound (no change needed)

- **ID gate covers the new partial**: `/partials/jobdetail_clips/{id}` —
  the `skip=2` rule for the `partials` family validates the id segment
  identically to `/partials/jobdetail/{id}`; violation → 404 + `X-Clipper-Gate`.
- **Auth exemption list is minimal**: `/login`, `/logout`, `/static/` only;
  every partial/API route needs a session (unauthenticated probes answered
  401/303 in <1 ms live).
- **Process control**: `/proc` discovery excludes own pid and control verbs
  (a `--stop` caller can never match and kill itself); recycled pids are
  re-verified against the argv matcher before any signal; zombie pids count
  as dead; `spawn_daemon` uses an argv list (no shell), `start_new_session`,
  stdin devnull.
- **Client side**: toast/flash use `textContent` only (no HTML injection
  surface); the change-flash never touches unchanged DOM (button-safety
  invariant holds); reduced-motion kill switch covers all m14 animation.
- **Sessions/cookies**: 14-day `max_age`, `httponly`, `samesite=lax`,
  `secure` under `X-Forwarded-Proto: https`; login throttle (5/300 s) intact.
- **Audit log** records method/path/status only — never credentials.
- **Watchdog cost**: `clipper web --status` cold = 0.32 s; the `*/5` cron
  is negligible.

## Accepted risks (documented, not changed)

- **CWD `config.yaml` wins over the repo one.** A malicious `config.yaml`
  in a directory you run `clipper` from would be honored. Threat model:
  single-operator machine; you control every directory. Do not run clipper
  commands inside untrusted/downloads directories.
- **Login throttle is process-global in-memory** (existing decision): fine
  for the single-process app; resets on restart.
- **CSP keeps `'unsafe-inline'` for script/style** (existing H3 decision):
  exfil/clickjack/plugin classes remain closed.
- **`stop_dashboard` clears the pidfile after stopping** — a microscopic
  race with a concurrently-starting server could delete the new pidfile.
  Impact nil: discovery falls back to the `/proc` scan and the watchdog
  re-heals within 5 minutes.

## Result

Suite **1369 passed**, ruff clean. Live: restart verified end-to-end
(pidfile = live pid, HTTP 200, auth gates fast). No standing HIGH/MEDIUM
findings remain.