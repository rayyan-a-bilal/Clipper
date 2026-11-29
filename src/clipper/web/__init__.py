"""
M9f — server-hosted READ-ONLY QC dashboard (m9-7, docs/spec/m9.md).

FastAPI + Jinja2 + HTMX.  HTMX is a VENDORED STATIC ASSET
(``static/htmx.min.js``), NOT a pip dependency (m9-7 approved stack).

M9f surface (read-only):
- ``create_app(cfg)``  — FastAPI app factory (GET-only routes, no auth,
  bind ``127.0.0.1`` by default; reach it via an SSH tunnel);
- pages: job list ``/``, job detail ``/jobs/<id>`` (stages, report, clip
  rail, candidate registry), clip detail ``/clips/<id>`` (video +
  thumbnail + effective cut + override provenance + version history),
  candidate registry ``/candidates/<job_id>``;
- read-only JSON APIs: ``/api/fonts`` (m9-3 inventory), ``/api/styles``;
- ``/media/<path>`` — data-dir-only, Range-capable file serving.

There is NO POST/PUT/DELETE endpoint in M9f and no upload endpoint
(m9-7): mutation actions stay CLI.  See ``app.py`` / ``routes.py``.
"""

from .app import create_app

__all__ = ["create_app"]
