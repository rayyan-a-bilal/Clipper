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

UI-RETIREMENT T1b (card ui-retirement-2026-12-12): the classic POST
routes (``/users/add`` + ``/users/{name}/role|remove``) are DELETED —
the SPA admin surface writes through the /api/ui JSON mirrors
(web/uimutate.py). What survives: the ``_guard`` admin gate + ``_conn``
helper the mirrors call (one copy of the admin check), and the CLI stays
the primary tool.
"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request

from clipper import auth
from clipper.web import authsec

__all__: list[str] = []


def _conn(app: FastAPI):
    return app.state.db.get_connection()


def _guard(app: FastAPI, request: Request, method: str, path: str) -> None:
    """Admin gate + audit for one mutation (the /api/ui mirrors call this
    — hiding the nav is cosmetic, the gate is here)."""
    if not authsec.is_admin(app, request):
        authsec._audit(
            app.state.cfg, authsec.current_username(request), method, path, 403
        )
        raise HTTPException(403, "Admin only")
