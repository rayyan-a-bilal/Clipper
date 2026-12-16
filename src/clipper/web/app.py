"""Server-hosted QC dashboard — app factory.

Stack: FastAPI + Jinja2 (login + error pages only) + the React SPA at
``/ui`` (``web/ui`` → committed ``dist/``).  UI-RETIREMENT T1a
(card ui-retirement-2026-12-12, 2026-12-12): the classic Jinja pages and
the vendored HTMX asset are RETIRED — the SPA is the only UI; login and
the designed error pages stay server-rendered by design.

Surface:
- ``create_app(cfg) -> FastAPI`` — ``GET /`` redirects to ``/ui``;
  ``routes.py`` carries ``/media/<path>`` (Range support for ``<video>``
  seeking, NEVER serves files outside the data dir) + the inventory JSON
  APIs + the shared envelope helpers;
- ``/ui`` + ``/api/ui/*`` — the SPA and its JSON lanes;
- ``/static`` — the few assets the kept pages serve (app.css, auth.js,
  favicons).

Access rules (M13 update, 2026-12-08 — docs/spec/m13.md DECIDED):
- The app binds ``127.0.0.1`` (the ``clipper web`` CLI default); PUBLIC
  deployments put it behind a TLS reverse proxy (deploy/Caddyfile).
- ``web.auth=false`` (default): NO authentication — SSH-tunnel only:
      ssh -L 8000:127.0.0.1:8000 rbilal@rai-server  ->  http://localhost:8000
- ``web.auth=true``: accounts + sessions + CSRF + audit log enforce login
  on every route (web/authsec.py); users are managed via ``clipper user``.
- NO signup route: authorized users only (m13-3 amended).

Mutation policy (UI-retirement T1b, card ui-retirement-2026-12-12): the
classic HTMX POST routes are DELETED — the /api/ui JSON mirrors are the
ONLY mutation surface, and they share the service halves that live in the
lane files (``apply_*`` in mutations.py, ``enqueue_post`` in posts.py,
``submit_run``/``stop_run`` in runs.py — card KEEP list). One copy of
every rule; surfaces cannot drift. GET routes stay read-only (a GET route
receiving a write method answers 405 — FastAPI default).
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from clipper import runsvc
from clipper.adapters import assets as assets_mod
from clipper.config import Config
from clipper.db import Database
from clipper.models import FontInventory, StylePreset

from . import queue as queue_lane
from . import routes
from . import runs as runs_lane

__all__ = ["create_app", "assets_root", "DEFAULT_HOST"]

# web/app.py -> clipper/ -> src/ -> <repo root> (M9e-J pattern).
REPO_ROOT = Path(__file__).resolve().parents[3]
PACKAGE_DIR = Path(__file__).resolve().parent

DEFAULT_HOST = "127.0.0.1"


def assets_root(cfg: Config, assets_dir: str | Path | None = None) -> Path:
    """Where the M9c asset tree (fonts/ styles/ safe_zones.json) lives.

    Explicit ``assets_dir`` wins (injected by tests / alternate installs);
    otherwise the repo-relative ``assets/`` next to ``src/``.
    """
    if assets_dir is not None:
        return Path(assets_dir)
    return REPO_ROOT / "assets"


def _load_best_effort(fn, *args, default):
    """M9f-J4: a corrupted read-only asset shows "unavailable" in the UI,
    never a 500 — the dashboard stays readable for the pipeline state."""
    try:
        return fn(*args)
    except ValueError:
        return default


def install_error_pages(app: FastAPI) -> None:
    """Audit 2026-12-10 U1 (F10) — designed error pages.

    One contract, two clients (pinned by tests/test_error_pages_2026_12_10.py;
    UI-retirement T1b deleted the HX-Request flash-fragment branch — htmx
    is gone with the classic UI):
    - browser navigation (Accept: text/html)  → ``error.html`` on base.html
      (status kept — never a fake 200);
    - anything else                           → the FastAPI-default JSON
      ``{"detail": …}`` (API/tooling clients unchanged).
    Unhandled exceptions get the same treatment at 500; the raw exception
    text NEVER renders (message stays generic; the traceback stays in the
    server log — Starlette re-raises after sending, so uvicorn logs it).
    """
    from fastapi.responses import JSONResponse
    from starlette.exceptions import HTTPException as StarletteHTTPException

    templates = app.state.templates

    def _wants_html(request) -> bool:
        return "text/html" in request.headers.get("accept", "")

    async def http_error(request, exc):  # noqa: ANN001
        detail = str(exc.detail)
        status = int(getattr(exc, "status_code", 500))
        if _wants_html(request):
            return templates.TemplateResponse(
                request, "error.html",
                {"status": status, "message": detail},
                status_code=status,
            )
        return JSONResponse({"detail": detail}, status_code=status)

    async def unhandled_error(request, exc):  # noqa: ANN001, ARG001
        if _wants_html(request):
            return templates.TemplateResponse(
                request, "error.html",
                {
                    "status": 500,
                    "message": "Internal server error — see the server log.",
                },
                status_code=500,
            )
        return JSONResponse(
            {"detail": "internal server error"}, status_code=500
        )

    app.add_exception_handler(StarletteHTTPException, http_error)
    app.add_exception_handler(Exception, unhandled_error)


def create_app(
    cfg: Config,
    assets_dir: str | Path | None = None,
) -> FastAPI:
    """Build the read-only QC dashboard app (m9-7 stack).

    ``assets_dir`` points at the ``assets/`` tree (fonts inventory, style
    presets, safe-zone bundles) — the repo default in production, a fixture
    directory in tests (M9f-J5 — keeps the suite self-contained).
    """
    root = cfg.resolved_data_dir
    assets = assets_root(cfg, assets_dir)

    safe_zones = _load_best_effort(
        assets_mod.load_safe_zones, assets / "safe_zones.json", default={}
    )
    styles = _load_best_effort(
        assets_mod.load_styles, assets / "styles", default={}
    )
    fonts = _load_best_effort(
        assets_mod.load_font_inventory, assets / "fonts" / "inventory.json",
        default=FontInventory(fonts=[]),
    )

    app = FastAPI(
        title="clipper QC dashboard (read-only)",
        docs_url=None,
        redoc_url=None,
    )
    app.state.cfg = cfg
    app.state.root = root
    app.state.assets = assets
    app.state.safe_zones: dict = safe_zones
    app.state.styles: dict[str, StylePreset] = styles
    app.state.fonts: FontInventory = fonts
    app.state.db = Database(cfg)  # opens its connection per request
    app.state.templates = Jinja2Templates(directory=str(PACKAGE_DIR / "templates"))

    # Vendored static assets the kept pages serve (app.css, auth.js,
    # favicons — T1a deleted the classic-UI JS).
    app.mount(
        "/static",
        StaticFiles(directory=str(PACKAGE_DIR / "static")),
        name="static",
    )

    routes.register(app)
    # Hardening (2026-12-09, second security pass): ALWAYS-on edge defenses
    # — the URL ID-format gate + CSP. Independent of web.auth so the
    # loopback/tunnel deployment is hardened too.
    from . import hardening

    hardening.install(app)
    # Audit 2026-12-10 U1 (F10): designed 404/500 pages — HTML navigations
    # get error.html, everything else keeps JSON (T1b dropped the htmx
    # flash-fragment branch).
    install_error_pages(app)
    # UI-RETIREMENT T1b (card ui-retirement-2026-12-12): the classic
    # mutation routes are DELETED — the registrations for mutations /
    # posts / sources / uploads / users / queue died here. The lane
    # files survive as SHARED-HALF modules (apply_*/enqueue_post/
    # submit_url_job/submit_upload/_guard/cancel_queued) consumed by the
    # /api/ui JSON mirrors below.
    # M12: dashboard run lane — /api/shutdown survives; the run
    # halves (submit_run/stop_run) are consumed by the uimutate mirrors;
    # the pipeline executes OFF-thread via worker.run_job — m12-1…m12-6).
    # 2026-12-08: BEFORE the queue starts, reconcile jobs stranded in
    # `running` by a previous restart (only when worker.lock is free) so
    # the dashboard never claims a stage is running when nothing is.
    runsvc.reconcile_orphaned_runs(cfg)
    # P5b (multigpu-2026-12-10 §3): the queue runs cfg.worker.
    # max_concurrent_jobs (default 2) DIFFERENT jobs concurrently; the
    # GPU0-compute serialization lives in worker.run_job (gpu0.lock).
    app.state.run_queue = runsvc.RunQueue(
        cfg, max_concurrent=cfg.worker.max_concurrent_jobs
    )
    runs_lane.register(app)
    # Q6 (quickclip card): durable background-task queue — heavy
    # operations (yt-dlp download, clip re-render) are enqueued into the
    # `tasks` table and run on ONE supervisor thread off the event loop.
    # Reconcile tasks stranded 'running' by a previous restart FIRST
    # (same discipline as the run reconcile above); queued tasks survive.
    queue_lane.reconcile_orphaned_tasks(cfg)
    app.state.task_queue = queue_lane.TaskQueue(cfg, db=app.state.db)
    # gpu-roles W3 (docs/spec/cards/gpu-roles-2026-12-10.md): GPU monitor
    # lane. The adapter is INJECTED here — tests swap app.state.gpu_adapter
    # for the CPU-only FixtureGpuAdapter; nothing imports nvidia-smi per
    # request. The `is_admin` Jinja global feeds the sidebar's admin-only
    # GPU link (cosmetic — the route-level gate is authsec.is_admin).
    from clipper.adapters.gpu import NvidiaSmiGpuAdapter

    from . import gpu as gpu_lane

    app.state.gpu_adapter = NvidiaSmiGpuAdapter()
    app.state.gpu_cache = None
    gpu_lane.register(app)
    # gpu-roles W4: users admin — T1b: the classic POST routes are gone;
    # uimutate's /api/ui/users mirrors consume users_lane._guard/_conn.
    # ui-react card R0 (2026-12-10): the React SPA shell + its JSON lanes.
    # UI-RETIREMENT T1a (2026-12-12): the SPA IS the UI — the classic Jinja
    # pages are retired; only login + the designed error pages remain
    # server-rendered.
    from . import uispa

    uispa.register(app)
    # ui-react card R2 (2026-12-11): JSON parity lane — job-detail reads
    # + mutation mirrors under /api/ui/*. T1b: the ONLY mutation surface;
    # its error dispatcher is JSON-ONLY.
    from . import uimutate

    uimutate.register(app)
    # opus-intake O0 (2026-12-12): intake JSON mirrors — /api/ui/jobs/new +
    # /api/ui/jobs/upload call the SAME shared halves (sources.submit_url_job
    # / uploads.submit_upload). T1b: the ONLY intake surface; the JSON-only
    # SourceError/StageError dispatcher lives here.
    from . import uiintake

    uiintake.register(app)
    # sources-vault SX-1 (2026-12-16): vault intake mirrors —
    # /api/ui/sources/import + /api/ui/sources/upload put a file in the
    # vault WITHOUT creating a job (D-SX1-2). Registered AFTER uiintake
    # so the app-wide SourceError → 422 JSON dispatch is already in.
    from . import vault as vault_lane

    vault_lane.register(app)
    # sources-vault SX-4 (2026-12-16): premium bulk delete — the TWO
    # bulk-delete mirrors (jobs/assets) enqueuing ONE `bulk_delete`
    # task per selection (D-SX4-3). The source delete lives in vault.py.
    from . import bulkdelete as bulkdelete_lane

    bulkdelete_lane.register(app)
    # M13 (DECIDED 2026-12-08, docs/spec/m13.md): accounts + CSRF + audit
    # log, installed ONLY when web.auth is true — with the knob false the
    # loopback/tunnel behaviour is byte-identical to the M12 surface.
    app.state.web_auth = bool(cfg.web.auth)
    app.state.templates.env.globals["web_auth"] = bool(cfg.web.auth)
    if cfg.web.auth:
        from . import authsec

        authsec.install(app, cfg)
    return app
