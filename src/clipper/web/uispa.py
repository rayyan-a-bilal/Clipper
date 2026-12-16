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

from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from clipper.models import ClipPlansArtifact

from . import routes as ro

UI_DIR = Path(__file__).resolve().parent / "ui"
DIST_DIR = UI_DIR / "dist"
ASSETS_DIR = DIST_DIR / "assets"

# Dashboard-evolution D2 (D-D2-2, 2026-12-12): cap for the Home page's
# recent-clips strip on the jobs envelope. Zero new endpoints — the
# accumulation rides the _clip_rail read the thumb strips already do.
RECENT_CLIPS_CAP = 8

# Dashboard-evolution D3 (D-D3-1, 2026-12-12): the Asset Library query
# vocabulary. "export" is deliberately NOT a type — exports are duplicates
# of finals and ride the clip row's `exported` flag (Deliverable 4.2).
ASSET_TYPES = ("all", "source", "proxy", "clip", "thumbnail", "caption")
ASSET_SORTS = ("recent", "oldest", "largest")
# Clips whose db status claims a render even when the file is gone get the
# honest missing-file row (D-D3-2); anything else never-rendered emits NO
# clip row — the library indexes what exists, not intentions.
_CLAIMS_RENDER = ("rendered", "approved")


def _stat_row(path: Path) -> tuple[bool, int | None, str | None]:
    """(exists, size_bytes, mtime-ISO) — stat is the truth; a missing file
    is data (the missing badge), never an error."""
    try:
        st = path.stat()
    except OSError:
        return False, None, None
    return True, st.st_size, datetime.fromtimestamp(st.st_mtime).isoformat()


def _media_rel(root: Path, path: Path) -> str | None:
    """A /media URL for `path` ONLY when it resolves under the data root —
    the /media route is root-only (safe_join, J1); a recorded path from
    outside gets url=None and is listed honestly, never served."""
    try:
        rel = path.resolve().relative_to(root)
    except ValueError:
        return None
    return f"/media/{rel.as_posix()}"


def _clip_asset_row(
    root: Path,
    atype: str,
    job_id: str,
    clip_id: str,
    clip_dir: Path,
    fname: str,
    title: str,
    client: str,
) -> dict:
    """One clip-family asset row (clip/thumbnail/caption) — module-level
    so every field binds as an argument, never a loop variable."""
    path = clip_dir / fname
    exists, size, mtime = _stat_row(path)
    return {
        "id": f"{atype}:{job_id}:{clip_id}",
        "type": atype,
        "job_id": job_id,
        "clip_id": clip_id,
        "title": title,
        "client": client,
        "url": _media_rel(root, path),
        "exists": exists,
        "size_bytes": size,
        "mtime": mtime,
    }


def _collect_assets(app: FastAPI) -> list[dict]:
    """Build the asset index (D-D3-2). ONE pass over jobs + clips, ONE
    clip_plans.json read per job that HAS clips (titles only), then stat
    on the paths those rows record. No table scans of the filesystem —
    the DB/artifacts are the census, the disk votes on existence."""
    root: Path = app.state.root
    with ro._conn(app) as conn:
        jobs = [
            dict(r)
            for r in conn.execute(
                "SELECT job_id, source_path, client FROM jobs"
            )
        ]
        clips = [
            dict(r)
            for r in conn.execute(
                "SELECT clip_id, job_id, status FROM clips"
            )
        ]
    titles: dict[str, str] = {}
    for job_id in {c["job_id"] for c in clips}:
        plans = ro._read_model(
            root / "jobs" / job_id / "clip_plans.json", ClipPlansArtifact
        )
        if plans is not None:
            for p in plans.plans:
                titles[p.clip_id] = p.title
    assets: list[dict] = []
    for job in jobs:
        job_id = job["job_id"]
        client = job.get("client") or ""
        job_dir = root / "jobs" / job_id
        # -- source: one per job row, url only under the root ------------
        src_raw = job.get("source_path") or ""
        src = Path(src_raw)
        if not src.is_absolute():
            src = root / src
        s_exists, s_size, s_mtime = _stat_row(src)
        assets.append(
            {
                "id": f"source:{job_id}",
                "type": "source",
                "job_id": job_id,
                "clip_id": None,
                "title": ro.pretty_title(src_raw) or src_raw or job_id,
                "client": client,
                "url": _media_rel(root, src) if s_exists else None,
                "exists": s_exists,
                "size_bytes": s_size,
                "mtime": s_mtime,
            }
        )
        # -- proxy: listed only while the file exists (disk truth) --------
        proxy = job_dir / "proxy.mp4"
        p_exists, p_size, p_mtime = _stat_row(proxy)
        if p_exists:
            assets.append(
                {
                    "id": f"proxy:{job_id}",
                    "type": "proxy",
                    "job_id": job_id,
                    "clip_id": None,
                    "title": f"{ro.pretty_title(src_raw) or job_id} — proxy",
                    "client": client,
                    "url": _media_rel(root, proxy),
                    "exists": True,
                    "size_bytes": p_size,
                    "mtime": p_mtime,
                }
            )
    for clip in clips:
        clip_id, job_id = clip["clip_id"], clip["job_id"]
        clip_dir = root / "jobs" / job_id / "clips" / clip_id
        title = titles.get(clip_id) or clip_id
        client = next(
            (j.get("client") or "" for j in jobs if j["job_id"] == job_id), ""
        )

        final = _clip_asset_row(
            root, "clip", job_id, clip_id, clip_dir, "final.mp4", title, client
        )
        if final["exists"] or clip.get("status") in _CLAIMS_RENDER:
            # exports ride the clip row as a FLAG — never a separate asset
            # (Deliverable 4.2: duplicates of finals, listed under the clip).
            exp = root / "exports" / job_id / clip_id / "final.mp4"
            final["exported"] = exp.is_file()
            assets.append(final)
        thumb = _clip_asset_row(
            root, "thumbnail", job_id, clip_id, clip_dir,
            "thumbnail.jpg", title, client,
        )
        if thumb["exists"]:
            assets.append(thumb)
        cap = _clip_asset_row(
            root, "caption", job_id, clip_id, clip_dir, "captions.ass",
            title, client,
        )
        if cap["exists"]:
            assets.append(cap)
    return assets


def _sort_assets(assets: list[dict], sort: str) -> list[dict]:
    """recent/oldest by mtime, largest by size — nulls (missing rows)
    always last; id asc breaks ties deterministically. Composed as three
    STABLE sorts so every rule is exact and readable."""
    ordered = sorted(assets, key=lambda a: a["id"])
    if sort == "largest":
        ordered.sort(key=lambda a: -(a["size_bytes"] or 0))
    else:
        ordered.sort(key=lambda a: a["mtime"] or "", reverse=(sort == "recent"))
    ordered.sort(key=lambda a: 0 if a["exists"] else 1)
    return ordered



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
        renders — and ships only {clip_id, url} pairs, capped at 5.
        D-D2-2 (2026-12-12) adds ``recent_clips`` — newest RENDERED clips
        across jobs (cap ``RECENT_CLIPS_CAP``, job-recency order, plan order
        within a job) — accumulated inside the same per-job ``_clip_rail``
        read, so the field costs zero extra artifact I/O. Real data only:
        the plan title, the real M5 ``weighted_score``, the job ``mode``
        (quick carries 0.0 by construction — the client gates the badge),
        render.json ``duration_s`` (null until rendered) and the cut window
        for the honest fallback. Stale servers just lack the field."""
        with ro._conn(app) as conn:
            jobs = [
                dict(r)
                for r in conn.execute(
                    "SELECT job_id, source_path, client, niche, state, mode, "
                    "format, source_id, created_at, updated_at "
                    "FROM jobs ORDER BY created_at DESC"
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
        recent_clips: list[dict] = []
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
            # D-D2-2: accumulate the recent-clips strip (rendered clips
            # only — the same rendered verdict above). jobs are already in
            # created_at DESC order, so first-8-wins IS the recency order.
            for r in rendered:
                if len(recent_clips) >= RECENT_CLIPS_CAP:
                    break
                plan = r["plan"]
                recent_clips.append(
                    {
                        "clip_id": plan.clip_id,
                        "job_id": d["job_id"],
                        "title": plan.title,
                        "weighted_score": plan.weighted_score,
                        "mode": d["mode"],
                        "duration_s": r["render"].duration_s if r["render"] else None,
                        "start": plan.start,
                        "end": plan.end,
                        "thumbnail_url": f"/media/jobs/{d['job_id']}"
                        f"/clips/{plan.clip_id}/thumbnail.jpg",
                    }
                )
        return JSONResponse(
            {
                "schema_version": 1,
                "jobs": jobs,
                "runq": runq,
                "recent_clips": recent_clips,
            }
        )

    @app.get("/api/ui/assets", include_in_schema=False)
    async def api_ui_assets(request: Request) -> JSONResponse:
        """Asset Library index (D-D3-1, D-D3-2) — the ONE new endpoint of
        the lane: read-only, db readers + stat, no writes, no filesystem
        scans beyond the paths the rows record. `type`/`q`/`sort` per
        Deliverable 4.2; unknown vocabulary is 422 (the JSON-only posture
        of the /api/ui family). The page itself fetches the whole index
        once and filters client-side (D-D3-3, the D-D1-4 precedent) —
        the server params are the contract for API consumers."""
        typ = request.query_params.get("type") or "all"
        sort = request.query_params.get("sort") or "recent"
        q = (request.query_params.get("q") or "").strip().lower()
        if typ not in ASSET_TYPES:
            return JSONResponse(
                {"error": f"unknown type: {typ!r} (one of: {', '.join(ASSET_TYPES)})"},
                status_code=422,
            )
        if sort not in ASSET_SORTS:
            return JSONResponse(
                {"error": f"unknown sort: {sort!r} (one of: {', '.join(ASSET_SORTS)})"},
                status_code=422,
            )
        assets = _collect_assets(request.app)
        if typ != "all":
            assets = [a for a in assets if a["type"] == typ]
        if q:
            assets = [
                a
                for a in assets
                if q
                in " ".join(
                    str(a.get(k) or "")
                    for k in ("title", "client", "clip_id", "job_id")
                ).lower()
            ]
        assets = _sort_assets(assets, sort)
        return JSONResponse({"schema_version": 1, "assets": assets})

    @app.get("/api/ui/sources", include_in_schema=False)
    async def api_ui_sources(request: Request) -> JSONResponse:
        """SX-1 (card sources-vault-2026-12-16) — the VAULT index: the
        ONE new read endpoint of the lane (D-SX1-6). The `sources` rows
        are the index; the FILE is the truth, so each row carries an
        honest per-row `exists` stat (a vanished file reads exists:
        false — never a fake row). Thumbnails relativise against the
        data root for the EXISTING /media route (D-SX1-4); anything
        outside — or absent — is an honest null. Search is client-side
        (D-D3-3 precedent). Zero-is-valid: an empty vault reads []."""
        from clipper import vault as vault_svc
        from clipper.db import list_sources

        cfg = request.app.state.cfg
        db = request.app.state.db
        conn = db.get_connection()
        try:
            rows = list_sources(conn)
        finally:
            conn.close()
        out = []
        for r in rows:
            p = Path(r["path"])
            out.append(
                {
                    "id": r["id"],
                    "title": r["title"],
                    "origin": r["origin"],
                    "size_bytes": r["size_bytes"],
                    "duration_s": r["duration_s"],
                    "filename": p.name,
                    "exists": p.is_file(),
                    "thumbnail_url": vault_svc.thumbnail_rel_url(
                        cfg, r["thumbnail"]
                    ),
                    "imported_at": r["imported_at"],
                }
            )
        return JSONResponse({"schema_version": 1, "sources": out})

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
