"""
M9f — server-hosted QC dashboard (m9-7, docs/spec/m9.md).  M9g adds the
interactive mutation surface on top of the same app.

FastAPI + Jinja2 + HTMX.  HTMX is a VENDORED STATIC ASSET
(``static/htmx.min.js``), NOT a pip dependency (m9-7 approved stack).

Surface:
- ``create_app(cfg)``  — FastAPI app factory (GET pages + M9g POST
  mutation routes; no auth, bind ``127.0.0.1`` by default — reach it via
  an SSH tunnel);
- M9f GET pages: job list ``/``, job detail ``/jobs/<id>``, clip detail
  ``/clips/<id>``, candidate registry ``/candidates/<job_id>``;
  read-only JSON APIs ``/api/fonts`` (m9-3 inventory), ``/api/styles``;
  ``/media/<path>`` — data-dir-only, Range-capable file serving;
- M9g POST mutations (`mutations.py`): clip approve/reject/trim/caption/
  layout/metadata/rerender/preview; job batch-apply (two-phase) / undo /
  force-select; ``/fonts/<file>`` static asset serving.  Errors map to
  404 / 409 / 422 with HTMX retarget conventions (M9g-J2).
"""

from .app import create_app

__all__ = ["create_app"]
