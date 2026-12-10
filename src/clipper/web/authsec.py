"""M13a/b/c — auth + CSRF + audit for the public dashboard
(docs/spec/m13.md DECIDED 2026-12-08).

ONE middleware + two routes, installed by `create_app` ONLY when
`cfg.web.auth` is true. With the knob false NOTHING here runs and the
loopback/tunnel behaviour is byte-identical to today (m13 acceptance,
test-pinned).

What it enforces (in order):
1. **Session auth (m13-3 amended)** — every path except `/login`,
   `/logout`, `/static/*` needs a valid session cookie; HTML → 303 to
   `/login?next=…`, htmx/`/api/*` → 401 (auth.js redirects the page).
2. **Origin check (m13-4)** — unsafe methods must carry an `Origin`
   header that matches the request `Host` (or `cfg.web.allowed_hosts`);
   a missing Origin on a browser form post is impossible, so this only
   blocks cross-site drivers (DNS-rebinding included). `/login` is
   Origin-checked too (login CSRF), CSRF-token-exempt (pre-session).
3. **CSRF double-submit (m13-4)** — unsafe methods need the
   `X-CSRF-Token` header (or `_csrf` form field) equal to the
   `clipper_csrf` cookie; set by the login response, echoed by
   `static/auth.js` via `htmx:configRequest`. Mismatch → 422 +
   `HX-Retarget: #flash` (existing HTMX contract).
4. **Audit log (m13-5)** — every unsafe-method request appends one JSONL
   line (`<data_dir>/run/audit.log`: ts, user, method, path, status).
   NEVER form bodies (secrets rule, M10d precedent).
5. **Shutdown rate limit (m13-5)** — `POST /api/shutdown` at most 1/min
   (process-global; 429 + flash beyond).
6. **Minimal security headers (m13-7, app-side half)** — nosniff,
   frame-deny, referrer-policy on every response. CSP stays at the
   proxy (base.html inline handlers would need `unsafe-inline` scripts —
   the Caddyfile pins the real policy).
"""

from __future__ import annotations

import json
import sqlite3
import time
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.types import ASGIApp

from clipper import auth
from clipper.config import Config
from clipper.db import Database

__all__ = ["install", "current_username", "is_admin"]

# Paths reachable WITHOUT a session (login page + static assets).
_EXEMPT_PREFIXES = ("/login", "/logout", "/static/")

_SHUTDOWN_MIN_INTERVAL_S = 60.0
_last_shutdown_at = 0.0  # process-global; one server = one limiter

# H2 (2026-12-09 hardening): login brute-force throttle — 5 failed
# sign-ins per (client, username) per 5 minutes → 429. Keyed per username
# so tailscale-serve's single source IP (127.0.0.1) cannot lock one user
# out for everyone; the 429 also fires on a CORRECT password while the
# window is hot, so the limit is not a password-validity oracle.
_LOGIN_MAX_FAILURES = 5
_LOGIN_WINDOW_S = 300.0
_login_fails: dict[tuple[str, str], list[float]] = {}


def _audit_path(cfg: Config) -> Path:
    return cfg.resolved_data_dir / "run" / "audit.log"


def _audit(cfg: Config, user: str | None, method: str, path: str, status: int) -> None:
    """Append one JSONL line. Never raises — an audit-write failure must
    not take the request down (and never contains bodies)."""
    try:
        entry = {
            "ts": datetime.now().isoformat(),
            "user": user or "-",
            "method": method,
            "path": path,
            "status": status,
        }
        p = _audit_path(cfg)
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry) + "\n")
    except OSError:
        pass


def _origin_ok(request, cfg: Config) -> bool:
    """Origin (when present) must match Host or an allowed host. A missing
    Origin on an unsafe method is allowed through ONLY if there is also no
    Sec-Fetch-Site: cross-site header (non-browser clients: curl tests,
    the CLI --stop path)."""
    origin = request.headers.get("origin")
    if origin is None:
        fetch_site = request.headers.get("sec-fetch-site", "")
        return fetch_site not in ("cross-site", "same-site")
    allowed = set(cfg.web.allowed_hosts)
    if not allowed:
        allowed.add(request.headers.get("host", ""))
    # Origin is "scheme://host[:port]" — compare the authority part.
    authority = origin.split("://", 1)[-1].rstrip("/")
    return authority in allowed


def _csrf_ok(request) -> bool:
    cookie = request.cookies.get(auth.CSRF_COOKIE, "")
    if not cookie:
        return False
    token = request.headers.get(auth.CSRF_HEADER) or ""
    return bool(token) and token == cookie


# ---------------------------------------------------------------------------
# gpu-roles W3 (docs/spec/cards/gpu-roles-2026-12-10.md §Security S1/S6):
# request identity + the admin gate. The role is resolved from the DB on
# EVERY call — never cached in the session or a cookie (a demoted user
# loses admin rights on their very next request, no logout needed).
# ---------------------------------------------------------------------------


def current_username(request: Request) -> str | None:
    """Signed-in username for this request, or None.

    Set by AuthMiddleware.dispatch; with web.auth=false the middleware
    never runs and this is None (the loopback-dev boundary, S6)."""
    return getattr(request.state, "clipper_user", None)


def is_admin(app: FastAPI, request: Request) -> bool:
    """The single admin gate (S6 pinned both ways by tests).

    web.auth=FALSE  → True: the app only binds loopback, so the operator
                      at the terminal IS the admin (dev parity). This is
                      ONLY safe because of the loopback bind invariant —
                      tailscale exposure requires web.auth=true.
    web.auth=TRUE   → the session user's DB role is exactly 'admin'.
    """
    if not bool(getattr(app.state, "web_auth", False)):
        return True
    username = current_username(request)
    if not username:
        return False
    conn = app.state.db.get_connection()
    try:
        return auth.get_user_role(conn, username) == "admin"
    finally:
        conn.close()


def _flash(message: str, status: int) -> HTMLResponse:
    text = message.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return HTMLResponse(
        f"<p class=\"flash-err\">{text}</p>",
        status_code=status,
        headers={"HX-Retarget": "#flash"},
    )


class AuthMiddleware(BaseHTTPMiddleware):
    """The single gate. `dispatch` returns None (pass through) or a
    response that short-circuits the request."""

    def __init__(self, app: ASGIApp, cfg: Config):
        super().__init__(app)
        self.cfg = cfg
        # ONE Database instance (its init_db runs once, not per request —
        # the J3 pattern: fresh CONNECTION per request, shared manager).
        self._db = Database(cfg)

    def _conn(self) -> sqlite3.Connection:
        return self._db.get_connection()

    async def dispatch(self, request, call_next):
        path = request.url.path
        cfg = self.cfg
        unsafe = request.method not in ("GET", "HEAD", "OPTIONS")

        # -- 6. security headers on EVERY response (m13-7 app-side half) --
        def with_headers(resp: Response) -> Response:
            resp.headers.setdefault("X-Content-Type-Options", "nosniff")
            resp.headers.setdefault("X-Frame-Options", "DENY")
            resp.headers.setdefault("Referrer-Policy", "same-origin")
            return resp

        if path.startswith(_EXEMPT_PREFIXES):
            response = await call_next(request)
            return with_headers(response)

        conn = self._conn()
        try:
            username = auth.resolve_session(
                conn, request.cookies.get(auth.SESSION_COOKIE, "")
            )

            # gpu-roles W3: expose the identity to routes (S1 — the role
            # itself is NEVER stored here; is_admin() re-reads the DB).
            request.state.clipper_user = username

            # -- 1. session required ------------------------------------------------
            if username is None:
                if unsafe:
                    _audit(cfg, None, request.method, path, 401)
                if request.headers.get("hx-request") or path.startswith("/api/"):
                    return with_headers(_flash("sign in required", 401))
                resp = RedirectResponse(
                    f"/login?next={path}", status_code=303
                )
                return with_headers(resp)

            # -- 2/3. unsafe methods: Origin + CSRF --------------------------------
            if unsafe:
                if not _origin_ok(request, cfg):
                    _audit(cfg, username, request.method, path, 403)
                    return with_headers(_flash("cross-origin request refused", 403))
                if path != "/login" and not _csrf_ok(request):
                    _audit(cfg, username, request.method, path, 422)
                    return with_headers(
                        _flash(
                            "security token mismatch — reload the page and retry",
                            422,
                        )
                    )

            # -- 5. shutdown rate limit (m13-5) -------------------------------------
            global _last_shutdown_at
            if path == "/api/shutdown":
                now = time.monotonic()
                if now - _last_shutdown_at < _SHUTDOWN_MIN_INTERVAL_S:
                    _audit(cfg, username, request.method, path, 429)
                    return with_headers(
                        _flash("shutdown rate-limited (1/min)", 429)
                    )
                _last_shutdown_at = now

            # -- run the request, then audit (m13-5) --------------------------------
            response = await call_next(request)
            if unsafe:
                _audit(cfg, username, request.method, path, response.status_code)
            return with_headers(response)
        finally:
            conn.close()


def register(app: FastAPI, cfg: Config) -> None:
    """Wire the middleware + login/logout routes (create_app, auth=true only)."""
    db = Database(cfg)  # ONE manager; per-request connections via get_connection

    @app.get("/login", include_in_schema=False)
    def login_page(request: Request, next: str = "/"):  # noqa: A002 — query name is the contract
        # Already signed in? Skip the form.
        conn = db.get_connection()
        try:
            if auth.resolve_session(
                conn, request.cookies.get(auth.SESSION_COOKIE, "")
            ):
                return RedirectResponse(_safe_next(next), status_code=303)
        finally:
            conn.close()
        from fastapi.templating import Jinja2Templates

        templates: Jinja2Templates = app.state.templates
        return templates.TemplateResponse(
            request, "login.html", {"next": next, "error": None}
        )

    @app.post("/login", include_in_schema=False)
    async def login(request: Request):  # noqa: A002 — route name is the contract
        form = await request.form()
        username = str(form.get("username", ""))
        password = str(form.get("password", ""))
        next_path = str(form.get("next", "/")) or "/"

        # Login CSRF: Origin-check even without a session yet.
        if not _origin_ok(request, cfg):
            return HTMLResponse("cross-origin login refused", status_code=403)

        # H2: brute-force throttle (per client+username, see _login_fails).
        client_ip = request.client.host if request.client else "-"
        key = (client_ip, username)
        now = time.monotonic()
        window = [t for t in _login_fails.get(key, []) if now - t < _LOGIN_WINDOW_S]
        if len(window) >= _LOGIN_MAX_FAILURES:
            _login_fails[key] = window
            _audit(cfg, None, "POST", "/login", 429)
            return _flash(
                "too many failed sign-in attempts — wait 5 minutes and retry", 429
            )

        conn = db.get_connection()
        try:
            auth.purge_expired_sessions(conn)
            ok = auth.authenticate(conn, username, password)
            if not ok:
                window.append(now)
                _login_fails[key] = window
                from fastapi.templating import Jinja2Templates

                templates: Jinja2Templates = app.state.templates
                return templates.TemplateResponse(
                    request,
                    "login.html",
                    {"next": next_path, "error": "invalid username or password"},
                    status_code=401,
                )
            _login_fails.pop(key, None)  # success clears the counter
            token = auth.create_session(conn, username, cfg.web.session_ttl_days)
            csrf = auth.new_csrf_token()
        finally:
            conn.close()

        resp = RedirectResponse(_safe_next(next_path), status_code=303)
        # H4: tailscale serve terminates TLS and proxies http, so the app
        # must also honour X-Forwarded-Proto for the Secure cookie flag.
        secure = (
            request.url.scheme == "https"
            or request.headers.get("x-forwarded-proto", "").lower() == "https"
        )
        resp.set_cookie(
            auth.SESSION_COOKIE,
            token,
            httponly=True,
            samesite="lax",
            secure=bool(secure),
            max_age=cfg.web.session_ttl_days * 86400,
            path="/",
        )
        # CSRF cookie is JS-readable BY DESIGN (double-submit pattern).
        resp.set_cookie(
            auth.CSRF_COOKIE,
            csrf,
            httponly=False,
            samesite="lax",
            secure=bool(secure),
            max_age=cfg.web.session_ttl_days * 86400,
            path="/",
        )
        return resp

    @app.get("/logout", include_in_schema=False)
    def logout(request: Request):
        token = request.cookies.get(auth.SESSION_COOKIE, "")
        if token:
            conn = db.get_connection()
            try:
                conn.execute(
                    "DELETE FROM sessions WHERE token_hash = ?",
                    (auth.token_hash(token),),
                )
                conn.commit()
            finally:
                conn.close()
        resp = RedirectResponse("/login", status_code=303)
        resp.delete_cookie(auth.SESSION_COOKIE, path="/")
        resp.delete_cookie(auth.CSRF_COOKIE, path="/")
        return resp


def _safe_next(next_path: str) -> str:
    """Open-redirect guard: only same-site relative paths."""
    if next_path.startswith("/") and not next_path.startswith("//"):
        return next_path
    return "/"


def install(app: FastAPI, cfg: Config) -> None:
    """Mount everything (called from create_app when cfg.web.auth)."""
    app.add_middleware(AuthMiddleware, cfg=cfg)
    register(app, cfg)
