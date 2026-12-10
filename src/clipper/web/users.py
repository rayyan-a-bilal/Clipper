"""Users admin lane (gpu-roles card W4 — docs/spec/cards/gpu-roles-2026-12-10.md).

Admin-only surface over the M13 accounts (CLI stays the primary tool; this
is the in-dashboard equivalent). Security pins (card S1):

- EVERY route checks ``authsec.is_admin`` server-side — hiding the nav is
  cosmetic, the gate is here;
- role changes + deletions delegate to ``clipper.auth`` so the CORE
  last-admin guard is the only lockout protection anywhere (no web-only
  re-implementations);
- an admin cannot delete themself (403) — no self-footgun through the UI;
- validation failures raise ``HTTPException`` with a real status (the U1
  contract — never a fake 200); the middleware audit logs every mutation;
- NO signup route, NO password-change route, NO self-service anything:
  accounts are created/managed by admins only (m13-3 amended).

Mutations return the refreshed ``#userstable`` fragment (hx-target +
outerHTML) so the page updates without a reload.
"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse

from clipper import auth
from clipper.web import authsec

__all__ = ["register"]


def _conn(app: FastAPI):
    return app.state.db.get_connection()


def _table_html(app: FastAPI, request: Request) -> str:
    conn = _conn(app)
    try:
        users = auth.list_users_full(conn)
    finally:
        conn.close()
    return app.state.templates.get_template("partials/usertable.html").render(
        users=users, current=authsec.current_username(request) or ""
    )


def _guard(app: FastAPI, request: Request, method: str, path: str) -> None:
    """Admin gate + audit for one mutation (the GET page guards itself)."""
    if not authsec.is_admin(app, request):
        authsec._audit(
            app.state.cfg, authsec.current_username(request), method, path, 403
        )
        raise HTTPException(403, "Admin only")


def register(app: FastAPI) -> None:
    @app.get("/users", response_class=HTMLResponse, include_in_schema=False)
    async def users_page(request: Request) -> HTMLResponse:
        if not authsec.is_admin(app, request):
            authsec._audit(
                app.state.cfg, authsec.current_username(request), "GET", "/users", 403
            )
            raise HTTPException(403, "Admin only")
        conn = _conn(app)
        try:
            users = auth.list_users_full(conn)
        finally:
            conn.close()
        return app.state.templates.TemplateResponse(
            request=request,
            name="users.html",
            context={
                "users": users,
                "current": authsec.current_username(request) or "",
            },
        )

    @app.post("/users/add", include_in_schema=False)
    async def users_add(request: Request) -> HTMLResponse:
        _guard(app, request, "POST", "/users/add")
        form = await request.form()
        conn = _conn(app)
        try:
            try:
                auth.create_user(
                    conn,
                    str(form.get("username", "")),
                    str(form.get("password", "")),
                    role=str(form.get("role", "user")),
                )
            except auth.AuthError as exc:
                raise HTTPException(422, str(exc)) from None
        finally:
            conn.close()
        return HTMLResponse(_table_html(app, request))

    @app.post("/users/{username}/role", include_in_schema=False)
    async def users_role(request: Request, username: str) -> HTMLResponse:
        _guard(app, request, "POST", f"/users/{username}/role")
        form = await request.form()
        conn = _conn(app)
        try:
            try:
                auth.set_user_role(conn, username, str(form.get("role", "")))
            except auth.AuthError as exc:
                raise HTTPException(422, str(exc)) from None
        finally:
            conn.close()
        return HTMLResponse(_table_html(app, request))

    @app.post("/users/{username}/remove", include_in_schema=False)
    async def users_remove(request: Request, username: str) -> HTMLResponse:
        _guard(app, request, "POST", f"/users/{username}/remove")
        # S1: no self-deletion through the web — revoke-sessions or CLI
        # remain the ways to deal with your own account.
        if authsec.current_username(request) == username:
            raise HTTPException(403, "you cannot delete your own account")
        conn = _conn(app)
        try:
            try:
                auth.remove_user(conn, username)
            except auth.AuthError as exc:
                raise HTTPException(422, str(exc)) from None
        finally:
            conn.close()
        return HTMLResponse(_table_html(app, request))
