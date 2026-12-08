# Clipper security audit — 2026-12-08 (pre-public-exposure)

Scope: full-project review ahead of hosting the dashboard on a public domain
(m13-A = C, DECIDED 2026-12-08). Method: route inventory + code reading of
every web surface, adapters, credential handling, and deploy artifacts on
branch `m13-auth` from `main` @ `6d4881a`. Evidence-based; every finding
names the file/line it came from.

## 1. Internet-reachable surface (route inventory)

If the bind moves off loopback WITHOUT the M13 lanes, ALL of the following
become anonymously reachable:

| Surface | Routes | Risk today |
|---|---|---|
| Mutations (M9g) | 14 POSTs in `web/mutations.py` — approve/reject/trim/caption/layout/rerender/**delete clip**/**delete job**/force-select/batch/undo | anonymous data destruction |
| Runs (M12) | `POST /jobs/{id}/run\|rerun\|stop\|gate-override\|asr-override\|reselect`, `POST /api/shutdown` | anonymous GPU burn, server kill (T2) |
| Sources (M11) | `POST /jobs/new` (url/client/niche) | **SSRF** — server-side fetch of any http(s) target incl. internal hosts (m13-10) |
| Posting (M10d) | `POST /clips/{id}/post`, `/posts/{id}/retry\|cancel` | anonymous posting against the YouTube channel |
| Media | `GET /media/{path:path}` | traversal-rejected (`safe_join`, 5 tested forms) — OK, but streams confidential client content to anyone (T3) |
| Shutdown | `POST /api/shutdown` | unauthenticated kill, no rate limit |

Verdict: the "read-only dashboard" security model documented in `web/app.py`
is STALE — it predates M9g/M10d/M11/M12 mutations. Nothing below is a code
defect; the defect is the access model no longer matching the surface.

## 2. Findings + disposition

| # | Finding | Severity | Disposition |
|---|---|---|---|
| F1 | No authentication on any route; docstring still claims "NO auth in v1, SSH-tunnel only" | **Critical for public** | M13a: accounts + session middleware; `web.auth` knob; stale docstrings corrected |
| F2 | No CSRF protection on 20+ POST routes (DNS-rebinding / third-party page can drive a logged-in browser) | High | M13b: double-submit cookie + htmx `configRequest` header, Origin check |
| F3 | SSRF via `POST /jobs/new` — `validate_source_url` checks scheme only (`sources.py`) | High | m13-10: resolve host, refuse loopback/private/link-local |
| F4 | `POST /api/shutdown` unauthenticated + unlimited (DoS) | High | M13a covers auth; M13c adds 1/min rate limit |
| F5 | No audit trail — destructive actions (job delete, shutdown) unattributable | Medium | M13c: JSONL audit log (ts, user, route, outcome; never bodies) |
| F6 | No security headers (CSP/HSTS/frame options) — fine on loopback, not public | Medium | m13-7: Caddyfile headers + app-level when `web.auth` on |
| F7 | `deploy/clipper-llm.service` binds llama-server `0.0.0.0:8081` — unauthenticated GPU inference exposed if the box is networked | Medium | Fixed in this pass: rebind to `127.0.0.1` in the unit file |
| F8 | Storage root `/mnt/rai-storage/clips` is mode `775` (group-readable videos/transcripts/DB) | Low (single-user box) | `chmod 750` + `config.py` no longer needs change; recorded |
| F9 | `sources.remote_components: ejs:github` executes a remote-fetched solver (supply chain) | Low-Medium | m13-11: ACCEPTED + documented (YouTube extraction needs it); revisit if yt-dlp vendors it |
| F10 | Session/credential storage: posting creds already 0600-enforced + redacted (`adapters/credentials.py`, `posts.py`) — GOOD, no change | — | keep |
| F11 | Subprocess use: all list-arg, no `shell=True` (verified by grep) — GOOD | — | keep |
| F12 | LLM prompt-injection via transcript/title into scoring — bounded impact (clip selection), `validate_scores` blocks structural abuse | Low | accepted; noted |
| F13 | Path traversal on media: `safe_join` tested (raw + percent-encoded) — GOOD | — | keep; M13 tests re-assert under auth |

## 3. What stays true after M13a/b/c ship

- `web.auth=false` (default) → byte-identical loopback behavior (test-pinned);
  SSH-tunnel path never regresses.
- One-job-at-a-time `worker.lock` invariant untouched; auth adds no new gate.
- Zero new pip dependencies (scrypt = stdlib; sessions in existing SQLite).
- Residual accepted risk while m13-6 is deferred: an authenticated operator
  can still kill in-flight runs (`/api/shutdown`); the audit log attributes it.

## 4. Deployment hardening checklist (hosting runbook)

1. Caddy reverse proxy (TLS, auto-LE) → `127.0.0.1:8000`; security headers
   in `deploy/Caddyfile`.
2. `web.auth: true` in config.yaml (+ `CLIPPER_WEB_AUTH=1` env alternative).
3. `clipper user add <name>` for each authorized user; share credentials
   out-of-band; revoke = `clipper user remove` + `clipper user sessions-revoke`.
4. `chmod 750 /mnt/rai-storage/clips`.
5. llama-server unit rebound to 127.0.0.1 (F7 fix).
6. Re-run the negatives: no session → 303/401; bad CSRF → 422; shutdown
   double-hit → 429; SSRF `http://127.0.0.1/` → 422; traversal → 404.
---

## 5. Second hardening pass (2026-12-09)

Triggered by the operator asking for guaranteed no-injection / no-scope-escape
posture. Findings H1–H5, all shipped test-first (`tests/test_security_hardening.py`,
14 tests) in `src/clipper/web/hardening.py` + `authsec.py` + `auth.py`.

| # | Finding | Fix | Decision recorded |
|---|---------|-----|-------------------|
| H1 | No shape validation on URL id segments | `HardeningMiddleware` gate: **every** segment after the family word in `/jobs/`, `/clips/`, `/partials/jobdetail/`, `/candidates/` must match `^[A-Za-z0-9][A-Za-z0-9_.-]{0,47}$`; violations → 404 + `X-Clipper-Gate: denied` | **Charset contract, not generator grammar.** The gate decides *shape* (kills traversal, quotes, control chars, percent-encoding, oversize); the DB decides *existence*. Pinning today's `32-hex`/`-clipNN` grammars at the edge would break on fixtures/legacy rows/future generators for zero security gain. Max 48 chars covers the longest real id (candidate = 44). Gate reads `scope["path"]`, NOT `request.url.path` — the latter re-normalizes (drops control chars) and can bless a path the router dispatches differently (caught during testing). Gate is auth-independent (installed unconditionally in `app.py`). |
| H2 | No login brute-force throttle | 5 failures / 5 min window per (client IP, username) → 429; counter cleared on success; audited | Window is process-global in-memory; single-process app so acceptable. In-memory state resets on restart — accepted (an attacker gains minutes, not hours). |
| H3 | No CSP | `Content-Security-Policy` on every response: `connect-src 'self'`, `frame-ancestors 'none'`, `object-src 'none'`, `base-uri`/`form-action 'self'` | `'unsafe-inline'` kept for script/style: app legitimately uses inline handlers + Google Fonts; removing it is a refactor, not a hardening win, at current app size. The exfil/clickjack/plugin classes are closed. |
| H4 | `Secure` cookie flag lost behind tailscale serve | Cookie `secure` when `X-Forwarded-Proto: https` | Trust boundary = tailscale serve on the same host; header is not attacker-settable from outside the tailnet. |
| H5 | Unvalidated usernames in `create_user` | `USERNAME_RE = ^[a-z0-9][a-z0-9_.-]{0,31}$` enforced in the **core** (not just CLI) | Charset+length kills injection-adjacent and unicode-lookalike names at the source; SQL was already parameterized. |
| H6 | (operator-raised) Unbounded password length | Passwords **8–1024 chars** enforced in `create_user`; `authenticate` refuses >1024 **before** any hashing or user lookup (no timing signal, no scrypt CPU amplification) | scrypt cost scales linearly with input length; the cap converts a CPU-amplification DoS into a cheap 401. Minimum 8 = floor without complexity theatre. |

Regression evidence: full suite 1305 passed (CPU-only), ruff clean.
