"""ui-react lane R0 (docs/spec/cards/ui-react-2026-12-10.md, 2026-12-10).

The React SPA lives under ``src/clipper/web/ui/`` (Vite + React + TS +
Tailwind, built on the dev box, ``dist/`` COMMITTED — prod never runs
Node). This module is the FastAPI half:

- ``GET /ui``            — the SPA shell (``dist/index.html``).
- ``/ui/assets/*``       — the built bundle (StaticFiles mount).
- ``GET /api/ui/jobs``   — the FIRST JSON endpoint the SPA consumes:
  the jobs list with the fields the R1 jobs page needs (single-pass,
  GROUP BY clip counts — same discipline as ``routes._jobs_rows``).
  R1 follow-up (user ask 2026-12-11): per job it also ships
  ``rendered_count`` + up to 5 ``thumbs`` ({clip_id, url}) — the old
  dashboard's thumbnail strip, rendered clips only, same source of
  truth (``routes._clip_rail``).
- ``GET /api/ui/tasks``  — R1: the JSON twin of ``GET /partials/tasks``
  for the SPA Activity dock (same active-then-recent ordering as the
  tray; ``payload`` is internal plumbing and never shipped).

Auth posture (pinned by tests): the AuthMiddleware gates EVERYTHING —
unauthenticated ``/api/*`` calls get 401, unsafe methods get the Origin +
CSRF checks, so future SPA mutation endpoints inherit the M13 contract
for free. No new auth code here, ever.

Design bans (no heavy drop shadows / no neon gradients) are enforced on
the BUILT css by ``scripts/check_ui_bans.py``, not in this module.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import routes as ro

UI_DIR = Path(__file__).resolve().parent / "ui"
DIST_DIR = UI_DIR / "dist"
ASSETS_DIR = DIST_DIR / "assets"


def _dist_ready() -> bool:
    return (DIST_DIR / "index.html").is_file() and ASSETS_DIR.is_dir()


def register(app: FastAPI) -> None:
    if ASSETS_DIR.is_dir():
        app.mount(
            "/ui/assets", StaticFiles(directory=str(ASSETS_DIR)), name="ui_assets"
        )

    @app.get("/ui", include_in_schema=False)
    async def ui_shell():
        """The SPA shell. 503 (not a Jinja fallback) when dist/ is absent
        — a missing bundle is a DEPLOY problem, and saying so beats
        silently serving the old UI with a broken mount."""
        if not _dist_ready():
            return JSONResponse(
                {
                    "error": (
                        "ui bundle not built — run npm run build "
                        "in src/clipper/web/ui"
                    )
                },
                status_code=503,
            )
        return FileResponse(DIST_DIR / "index.html", media_type="text/html")

    @app.get("/api/ui/jobs", include_in_schema=False)
    async def api_ui_jobs(request: Request) -> JSONResponse:
        """Jobs list for the SPA. Single pass: jobs + clip counts + clip
        statuses via ONE connection (no per-job queries, no render-history
        reads — the R1 polling contract learned the hard way in the B1
        fix). The thumbnail strip (user ask 2026-12-11) reuses
        ``routes._clip_rail`` — the SAME rendered verdict the Jinja list
        renders — and ships only {clip_id, url} pairs, capped at 5."""
        with ro._conn(app) as conn:
            jobs = [
                dict(r)
                for r in conn.execute(
                    "SELECT job_id, source_path, client, niche, state, mode, format, "
                    "created_at, updated_at FROM jobs ORDER BY created_at DESC"
                )
            ]
            counts = {
                r["job_id"]: int(r["n"])
                for r in conn.execute(
                    "SELECT job_id, COUNT(*) AS n FROM clips GROUP BY job_id"
                )
            }
            statuses = {
                r["clip_id"]: r["status"]
                for r in conn.execute("SELECT clip_id, status FROM clips")
            }
        # C1/P5c (multigpu card D-C1-1, 2026-12-12): the run-queue state
        # rides the SAME envelope the page already polls — zero new endpoint
        # families. The DB `jobs.state` cannot express "enqueued but not yet
        # started"; the in-process RunQueue is the truth. Absent wiring →
        # null (zero-is-valid); an idle queue answers busy=false + empty lists.
        rq = getattr(request.app.state, "run_queue", None)
        runq = rq.snapshot() if rq is not None and hasattr(rq, "snapshot") else None
        for d in jobs:
            # Same normalisation as routes._jobs_rows: pre-v6 rows have no
            # mode; pre-v7 rows have no format. The CURRENT schema always
            # has both columns; the fallbacks keep old fixtures honest.
            if d.get("mode") not in ("smart", "quick"):
                d["mode"] = "smart"
            d["format"] = d.get("format") or "tiktok"
            d["clip_count"] = counts.get(d["job_id"], 0)
            # Thumbnail strip — rendered clips only (render.json + final
            # file exist), plan order, cap 5 (old dashboard parity).
            rail = ro._clip_rail(app, d, statuses=statuses, with_history=False)
            rendered = [r for r in rail if r["rendered"]]
            d["rendered_count"] = len(rendered)
            d["thumbs"] = [
                {
                    "clip_id": r["plan"].clip_id,
                    "url": f"/media/jobs/{d['job_id']}"
                    f"/clips/{r['plan'].clip_id}/thumbnail.jpg",
                }
                for r in rendered[:5]
            ]
        return JSONResponse({"schema_version": 1, "jobs": jobs, "runq": runq})

    # The tray renders exactly these fields (partials/tasktray.html); the
    # ordering matches web/queue.py (active first, recent history last).
    _TASK_FIELDS = (
        "id", "kind", "status", "label", "job_id", "clip_id",
        "error", "progress", "created_at", "started_at", "finished_at",
    )

    @app.get("/api/ui/tasks", include_in_schema=False)
    async def api_ui_tasks(request: Request) -> JSONResponse:
        """JSON twin of ``GET /partials/tasks`` (card R1) — the Activity
        dock polls this on the 2.5 s cadence. Same DB source and ordering
        as the tray lane; no HTML, no signature gate (React diffs its own
        render). ``payload`` stays server-side: the tray never showed it
        and the SPA has no use for it."""
        db = request.app.state.db
        active = db.list_tasks(statuses=("queued", "running"), limit=20)
        recent = db.list_tasks(
            statuses=("done", "failed", "cancelled"), limit=5
        )
        rows = [
            {k: t.get(k) for k in _TASK_FIELDS} for t in (active + recent)
        ]
        return JSONResponse(
            {"schema_version": 1, "tasks": rows, "has_active": bool(active)}
        )
