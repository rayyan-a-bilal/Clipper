"""
M9f — server-hosted QC dashboard (m9-7, docs/spec/m9.md).

UI-RETIREMENT T1a (card ui-retirement-2026-12-12): the classic Jinja/HTMX
UI is RETIRED. The only server-rendered pages left are ``/login`` and the
designed error pages; everything else is the React SPA at ``/ui``
(``web/ui``, dist committed — prod runs no Node).

Surface:
- ``create_app(cfg)``  — FastAPI app factory (bind ``127.0.0.1`` by
  default — reach it via tailscale serve; auth via ``authsec``);
- SPA + JSON twins: ``/ui``, ``/api/ui/*`` (uispa.py + uimutate.py) —
  read-only envelopes + mutation mirrors;
- kept server-rendered: ``/login`` (+ logout), designed error pages,
  ``/media/<path>`` (data-dir-only, Range-capable file serving),
  ``/api/fonts`` + ``/api/styles`` (inventories), ``/`` → 307 ``/ui``;
- classic POST mutation lanes (mutations.py, users.py, posts.py,
  queue.py cancel, gpu.py power) still exist until the T1mirror/T1b
  lanes retire them — every service half they call is the ONE copy the
  JSON mirrors use too.
"""

from .app import create_app

__all__ = ["create_app"]
