"""Always-on edge hardening (2026-12-09 second security pass).

Two defenses here apply REGARDLESS of ``web.auth`` — the loopback /
SSH-tunnel deployment gets them too:

1. **URL id-format gate (H1).** Every id-bearing URL segment must satisfy a
   *character-set contract*: ``[A-Za-z0-9][A-Za-z0-9_.-]{0,63}``. That kills
   the whole realistic injection class at the edge — path traversal
   (``/`` or encoded ``%2f`` / ``..``), quotes, angle brackets, control
   characters, whitespace, percent-encoding games, and absurdly long paths —
   without coupling the gate to whichever id grammar the generators happen
   to emit today (job ids are 32-hex hex today, but fixtures, legacy rows
   and future generators legitimately vary; the DB existence check is the
   authority on identity — the gate is the contract on shape).
   Rejected ids get the same 404 the DB-miss path returns, plus an
   ``X-Clipper-Gate: denied`` header so behavior is testable.

2. **Content-Security-Policy (H3).** The dashboard previously sent no CSP,
   so any stored-XSS or template bug could exfiltrate data or load
   third-party code freely. The policy allows ``'unsafe-inline'`` for
   scripts/styles because the app legitimately uses inline handlers and
   Google Fonts, but it closes the classes that matter: ``connect-src
   'self'`` (no beaconing stolen content anywhere), ``frame-ancestors
   'none'`` (no clickjacking), ``object-src 'none'`` (no plugin surface),
   ``base-uri``/``form-action 'self'`` (no form hijack / base-tag tricks).
"""

from __future__ import annotations

import re

from fastapi import FastAPI
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import PlainTextResponse

#: Header marking a gate rejection (so tests/ops can distinguish it from a
#: genuine DB 404).
GATE_HEADER = "X-Clipper-Gate"

#: URL segments that are ids must match this contract. First char alnum,
#: then alnum/underscore/dot/dash, 48 chars max total — covers the longest
#: real id (candidate ids are 32-hex + "-cNNNN-NNNN" = 44) with headroom,
#: and is impossible to confuse with a traversal/encoding payload.
ID_SEGMENT_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,47}$")

#: URL prefixes whose path segments are ids that must pass the contract.
#: Segment-wise on purpose: checking only the first id would wave through
#: ``/jobs/<good>/force-select/<bad>`` — EVERY segment after the family
#: word is validated.
_GATED_PREFIXES = (
    "/jobs/",
    "/clips/",
    "/partials/jobdetail/",
    "/partials/jobdetail_clips/",
    "/partials/jobtabs/",  # redesign R1 — job-tab partials (id + tab segment)
    "/candidates/",
    "/tasks/",  # Q6 — task-queue ids (cancel route)
    # ui-react R2 — the JSON mirror families carry the same id segments
    # ("ui"/"jobs"/"clips" satisfy the grammar; the id after them is
    # validated like everywhere else).
    "/api/ui/jobs/",
    "/api/ui/clips/",
    # T1mirror (G5) — the task-cancel mirror carries task ids.
    "/api/ui/tasks/",
)

#: H3. See module docstring for the trade-offs.
CSP = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
    "font-src https://fonts.gstatic.com; "
    "img-src 'self' data: blob:; "
    "media-src 'self' blob:; "
    "connect-src 'self'; "
    "frame-ancestors 'none'; "
    "base-uri 'self'; "
    "form-action 'self'; "
    "object-src 'none'"
)


def id_path_allowed(path: str) -> bool:
    """True when every id segment of ``path`` satisfies the contract.

    Segment-wise on purpose: a rule that only checked the first segment
    would wave through ``/jobs/<good-id>/force-select/<bad-id>``.
    """
    if not path.startswith(_GATED_PREFIXES):
        return True
    segs = [s for s in path.split("/") if s]
    # segs[0] is the family word; "/partials/jobdetail/<id>" skips two.
    skip = 2 if segs and segs[0] == "partials" else 1
    return all(ID_SEGMENT_RE.match(s) for s in segs[skip:])


class HardeningMiddleware(BaseHTTPMiddleware):
    """Id-format gate + CSP on every response, auth-independent."""

    async def dispatch(self, request, call_next):  # noqa: ANN001
        # NB: use scope["path"], NOT request.url.path — the latter
        # re-normalizes (e.g. drops control characters), so the gate could
        # bless a path the router then dispatches differently. scope["path"]
        # is the canonical string the router matches on.
        path = request.scope["path"]
        if path.startswith(_GATED_PREFIXES) and not id_path_allowed(path):
            # Same status as a DB miss: do not confirm the route family or
            # hint at what a "valid" id looks like.
            return PlainTextResponse(
                "Not Found", status_code=404, headers={GATE_HEADER: "denied"}
            )
        response = await call_next(request)
        response.headers.setdefault("Content-Security-Policy", CSP)
        return response


def install(app: FastAPI) -> None:
    app.add_middleware(HardeningMiddleware)
