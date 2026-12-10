"""
CLI interface for clipper.
"""

import json
import os
from pathlib import Path

import typer

from . import post_worker, qc_actions, worker
from . import rerender as rerender_mod
from .adapters.media import get_adapter
from .adapters.post import get_post_adapter
from .config import Config
from .db import Database, list_posts
from .db import list_jobs as list_jobs_db
from .devices import DeviceManager
from .sources import download_and_ingest
from .stages.ingest import run_ingest
from .worker_plan import is_coarse_done, plan_for

app = typer.Typer()

# M10c posting platforms (the PostPlatform literal — m10-10/m10-11).
POST_PLATFORMS = ("youtube_shorts", "manual", "tiktok", "instagram")

def get_config() -> Config:
    """Get the configuration."""
    return Config.load_config()

def get_db(config: Config) -> Database:
    """Get the database connection."""
    return Database(config)

def get_devices(config: Config) -> DeviceManager:
    """Get device manager."""
    return DeviceManager(config)

@app.command()
def doctor():
    """
    Check system for clipper requirements.
    """
    typer.echo("Checking clipper system requirements...")

    # Load configuration
    try:
        config = get_config()
        typer.echo("✓ Configuration loaded successfully")
    except Exception as e:
        typer.echo(f"✗ Failed to load configuration: {e}")
        raise typer.Exit(1) from e

    # Check data directory
    try:
        if not config.resolved_data_dir.exists():
            config.resolved_data_dir.mkdir(parents=True, exist_ok=True)
        typer.echo("✓ Data directory is accessible")
    except Exception as e:
        typer.echo(f"✗ Data directory inaccessible: {e}")
        raise typer.Exit(1) from e

    # Check database
    try:
        db = get_db(config)
        version = db.get_schema_version()
        typer.echo(f"✓ Database initialized (schema version {version})")
    except Exception as e:
        typer.echo(f"✗ Failed to connect to database: {e}")
        raise typer.Exit(1) from e

    # Check devices
    try:
        devices = get_devices(config)
        device_info = devices.get_all_devices()

        if "nvidia" in device_info and "gpus" in device_info["nvidia"]:
            gpus = device_info["nvidia"]["gpus"]
            typer.echo(f"✓ NVIDIA GPUs detected: {len(gpus)} GPU(s)")
            for gpu in gpus:
                label = f"GPU {gpu['index']}: {gpu['name']} ({gpu['memory_total']} MB)"
            typer.echo(f"  - {label}")
        else:
            typer.echo(
                "⚠ No NVIDIA GPUs available (this is okay for CPU-only processing)"
            )

        if "ffmpeg" in device_info and device_info["ffmpeg"].get("ffmpeg_available"):
            typer.echo("✓ FFmpeg detected")
        else:
            typer.echo("⚠ FFmpeg not found (will be required for video processing)")

        if "ffmpeg" in device_info and device_info["ffmpeg"].get("error"):
            typer.echo(f"  Error: {device_info['ffmpeg']['error']}")

    except Exception as e:
        typer.echo(f"✗ Device detection error: {e}")
        raise typer.Exit(1) from e

    # Check fonts directory
    fonts_dir = Path("./assets/fonts")
    if fonts_dir.exists():
        typer.echo("✓ Fonts directory found")
    else:
        typer.echo("⚠ Fonts directory not found")

    # Check Python version
    import sys
    typer.echo(f"✓ Python {sys.version}")

    typer.echo("System check completed successfully!")

@app.command()
def ingest(
    source_path: str = typer.Option(..., help="Path to source video file"),
    client: str = typer.Option(..., help="Client name"),
    niche: str = typer.Option(..., help="Niche/topic")
):
    """
    Ingest a new video for processing.
    """
    try:
        # Load configuration
        config = get_config()

        # Get database connection
        db = get_db(config)
        conn = db.get_connection()

        # Get media adapter
        media = get_adapter()

        # Run ingestion pipeline
        job_id, is_new_job, should_retry = run_ingest(
            source=source_path,
            client=client,
            niche=niche,
            cfg=config,
            conn=conn,
            media=media
        )

        # Print results
        typer.echo(f"Job ID: {job_id}")
        if is_new_job:
            typer.echo("Created new job")
        elif should_retry:
            typer.echo("Retrying failed job")
        else:
            typer.echo("Using existing job (already completed)")

        # Print job details
        job = db.get_job(job_id)
        if job:
            typer.echo(f"Source: {job['source_path']}")
            typer.echo(f"Client: {job['client']}")
            typer.echo(f"Niche: {job['niche']}")

        conn.close()

        raise typer.Exit(0)

    except typer.Exit:
        raise
    except Exception as e:
        typer.echo(f"Error: {e}")
        raise typer.Exit(1) from e


@app.command()
def download(
    url: str = typer.Option(..., "--url",
                            help="Video URL (http/https), e.g. a YouTube watch link"),
    client: str = typer.Option("", "--client", help="Client name"),
    niche: str = typer.Option("", "--niche", help="Niche/topic"),
):
    """M11 — download a video URL (yt-dlp) and create a queued job for it."""
    try:
        config = get_config()
        job_id = download_and_ingest(config, url, client=client, niche=niche)
        typer.echo(f"Job: {job_id}  ·  state: queued (ingested, ready to run)")
        typer.echo(f"start it: clipper run {job_id}")
        raise typer.Exit(0)
    except typer.Exit:
        raise
    except Exception as e:
        typer.echo(f"Error: {e}")
        raise typer.Exit(1) from e


def db_get_job(config: Config, job_id: str) -> dict | None:
    """One job row (CLI helper)."""
    db = get_db(config)
    conn = db.get_connection()
    try:
        return db.get_job(job_id)
    finally:
        conn.close()


def _stage_runners(cfg: Config) -> dict[str, worker.StageRunner]:
    """The REAL M1–M7 stage wiring for `clipper run` (M8c).

    Returns `clipper.worker_stages.STAGE_RUNNERS` — one real runner per
    coarse stage, keyed by the exact `worker_plan.STAGE_PLAN` names
    (validated by `worker._runners_for`). Tests may still monkeypatch
    this hook to inject fake runners.
    """
    from . import worker_stages

    return worker_stages.STAGE_RUNNERS


def _print_report_summary(job_id: str, cfg: Config) -> None:
    """`clipper report JOB_ID` — path + summary (M8b task card)."""
    path: Path = cfg.resolved_data_dir / "jobs" / job_id / "report.json"
    payload: str | None
    if path.exists():
        payload = path.read_text(encoding="utf-8")
    else:
        db = get_db(cfg)
        conn = db.get_connection()
        try:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT report_json FROM job_reports WHERE job_id = ?",
                (job_id,),
            )
            row = cursor.fetchone()
        finally:
            conn.close()
        payload = row[0] if row else None
    if payload is None:
        typer.echo(f"No report found for job {job_id}")
        raise typer.Exit(1)
    data = json.loads(payload)
    if path.exists():
        typer.echo(f"report: {path}")
    else:
        typer.echo(
            "report: (database only — no report.json file; job_reports row present)"
        )
    typer.echo(f"job: {data['job_id']}")
    typer.echo(f"state: {data['state']}")
    typer.echo(f"clips: {data['clip_count']}")
    for stage in data["stages"]:
        line = f"stage {stage['name']}: {stage['state']}"
        if stage["error"]:
            line += f"  error: {stage['error']}"
        typer.echo(line)
    if data["error"]:
        typer.echo(f"error: {data['error']}")


@app.command()
def run(
    job_id: str | None = typer.Argument(None, help="Job ID to process"),
    next_job: bool = typer.Option(
        False, "--next", help="Process the oldest queued job"
    ),
    loop: bool = typer.Option(
        False, "--loop", help="Keep polling for queued jobs (with --next)"
    ),
    poll: float = typer.Option(
        2.0, "--poll", help="Poll interval in seconds (with --loop)"
    ),
    retry: bool = typer.Option(
        False, "--retry", help="Reset failed stages first (with JOB_ID)"
    ),
):
    """
    Run one job (JOB_ID) or the oldest queued job (--next [--loop]).
    """
    if bool(job_id) == next_job:
        typer.echo("error: pass exactly one of JOB_ID or --next")
        raise typer.Exit(1)
    try:
        config = get_config()
        db = get_db(config)
        conn = db.get_connection()
        runners = _stage_runners(config)
        if next_job:
            report = worker.run_next(config, conn, runners, loop=loop, poll_s=poll)
            if report is None:
                typer.echo("No queued jobs")
                raise typer.Exit(0)
            job_id = report.job_id
        else:
            assert job_id is not None
            report = worker.run_job(job_id, config, conn, runners, retry=retry)
        typer.echo(f"Job ID: {job_id}")
        typer.echo(f"state: {report.state}")
        typer.echo(f"clips: {report.clip_count}")
        typer.echo(
            f"report: {config.resolved_data_dir / 'jobs' / job_id / 'report.json'}"
        )
        conn.close()
        raise typer.Exit(0)
    except typer.Exit:
        raise
    except Exception as e:
        typer.echo(f"Error: {e}")
        raise typer.Exit(1) from e


@app.command()
def status(
    job_id: str = typer.Argument(..., help="Job ID to check status of"),
):
    """
    Show a job's state + coarse/fine stage states.
    """
    try:
        config = get_config()
        db = get_db(config)
        conn = db.get_connection()
        try:
            job = db.get_job(job_id)
            if job is None:
                typer.echo(f"Unknown job: {job_id}")
                raise typer.Exit(1)
            typer.echo(f"Job: {job_id}")
            typer.echo(f"State: {job['state']}")
            typer.echo(f"Mode: {job.get('mode') or 'smart'}")
            # Q4 (quickclip card): the job's output-format preset.
            typer.echo(f"Format: {job.get('format') or 'tiktok'}")
            typer.echo("Coarse stages:")
            cursor = conn.cursor()
            # Q3 (quickclip card): mode-aware coarse list — quick jobs
            # show the quick_split pipeline.
            for spec in plan_for(job.get("mode")):
                done = is_coarse_done(conn, job_id, spec)
                fine_bits = []
                for name in spec.required:
                    cursor.execute(
                        "SELECT state FROM stages WHERE job_id = ? AND name = ?",
                        (job_id, name),
                    )
                    row = cursor.fetchone()
                    fine_bits.append(f"{name}={row[0] if row else '-'}")
                typer.echo(
                    f"  {spec.name:<12} {'done' if done else 'pending':<8} "
                    f"({', '.join(fine_bits)})"
                )
        finally:
            conn.close()
        raise typer.Exit(0)
    except typer.Exit:
        raise
    except Exception as e:
        typer.echo(f"Error: {e}")
        raise typer.Exit(1) from e


@app.command()
def ls(
    state: str | None = typer.Option(None, "--state", help="Filter jobs by state"),
):
    """
    List all jobs in the system (oldest first).
    """
    try:
        config = get_config()
        db = get_db(config)
        conn = db.get_connection()
        try:
            jobs = list_jobs_db(conn, state=state)
        finally:
            conn.close()
        if not jobs:
            note = f" (state={state})" if state else ""
            typer.echo(f"No jobs{note}")
            raise typer.Exit(0)
        typer.echo(f"{'JOB ID':<36} {'STATE':<12} {'CREATED':<27} SOURCE")
        for row in jobs:
            typer.echo(
                f"{row['job_id']:<36} {row['state']:<12} "
                f"{row['created_at']:<27} {row['source_path']}"
            )
        raise typer.Exit(0)
    except typer.Exit:
        raise
    except Exception as e:
        typer.echo(f"Error: {e}")
        raise typer.Exit(1) from e

@app.command()
def approve(
    clip_id: str = typer.Argument(..., help="Clip ID to approve"),
):
    """
    Approve a clip for final export (M9d, m9-5).
    """
    try:
        config = get_config()
        db = get_db(config)
        conn = db.get_connection()
        try:
            plan = qc_actions.approve(clip_id, config, conn)
        finally:
            conn.close()
        typer.echo(f"{clip_id}: {plan.status}")
        raise typer.Exit(0)
    except typer.Exit:
        raise
    except Exception as e:
        typer.echo(f"Error: {e}")
        raise typer.Exit(1) from e


@app.command()
def reject(
    clip_id: str = typer.Argument(..., help="Clip ID to reject"),
):
    """
    Reject a clip (M9d, m9-5).
    """
    try:
        config = get_config()
        db = get_db(config)
        conn = db.get_connection()
        try:
            plan = qc_actions.reject(clip_id, config, conn)
        finally:
            conn.close()
        typer.echo(f"{clip_id}: {plan.status}")
        raise typer.Exit(0)
    except typer.Exit:
        raise
    except Exception as e:
        typer.echo(f"Error: {e}")
        raise typer.Exit(1) from e

@app.command()
def rerender(
    clip_id: str = typer.Argument(
        ..., help="Clip ID to re-render (M9e, m9-5)"
    ),
    relayout: bool = typer.Option(
        False,
        "--relayout",
        help=(
            "Force a layout re-run for this clip (otherwise only when the "
            "layout overrides changed)"
        ),
    ),
    cpu_render: bool = typer.Option(
        False,
        "--cpu-render",
        help="CPU render path (loud warning; explicit only, no silent substitution)",
    ),
):
    """
    Re-render ONE clip with dirty-set invalidation (M9e, m9-5).

    Caption-only change reuses the mezzanine/audio; a trim re-renders
    mezzanine + audio; a layout change re-runs layout first. Versions are
    kept as final.v<N>.mp4 (last 3) and final.mp4 is the latest.
    """
    try:
        config = get_config()
        db = get_db(config)
        conn = db.get_connection()
        try:
            result = rerender_mod.rerender_clip(
                clip_id, config, conn, relayout=relayout, cpu_render=cpu_render
            )
        finally:
            conn.close()
        if result["no_op"]:
            typer.echo(
                f"{clip_id}: nothing changed since the last render — no-op "
                f"(final.mp4 is current: {result['final_path']})"
            )
        else:
            dirty = ", ".join(result["dirty"]) or "-"
            typer.echo(
                f"{clip_id}: rendered v{result['version']} "
                f"(dirty: {dirty}; relayout: {result['relayout']})"
            )
            typer.echo(f"  final: {result['final_path']}")
            typer.echo(f"  versioned: {result['versioned_path']}")
            typer.echo(f"  thumbnail: {result['thumbnail_path']}")
            if result["removed_versions"]:
                typer.echo(
                    "  pruned: " + ", ".join(result["removed_versions"])
                )
        raise typer.Exit(0)
    except typer.Exit:
        raise
    except Exception as e:
        typer.echo(f"Error: {e}")
        raise typer.Exit(1) from e


@app.command()
def preview(
    clip_id: str = typer.Argument(..., help="Clip ID to preview"),
    at: float = typer.Option(
        ..., "--at", help="Seconds from job start (clamped into the effective cut)"
    ),
):
    """
    Burn the real ASS onto ONE frame of the mezzanine (M9e, m9-10 tier 2).

    Writes clips/<clip_id>/preview.png (overwritten each call, not
    versioned). Refuses with a concrete reason if the mezzanine is stale
    (run `clipper rerender CLIP_ID` first).
    """
    try:
        config = get_config()
        db = get_db(config)
        conn = db.get_connection()
        try:
            path = rerender_mod.preview_frame(clip_id, at, config, conn)
        finally:
            conn.close()
        typer.echo(str(path))
        raise typer.Exit(0)
    except typer.Exit:
        raise
    except Exception as e:
        typer.echo(f"Error: {e}")
        raise typer.Exit(1) from e


@app.command()
def export(
    job_id: str = typer.Argument(..., help="Job ID whose approved clips to export"),
):
    """
    Export a job's approved clips to data/exports/<job_id>/ (M9d, m9-5).
    """
    try:
        config = get_config()
        db = get_db(config)
        conn = db.get_connection()
        try:
            paths = qc_actions.export_job(job_id, config, conn)
        finally:
            conn.close()
        out_dir = config.resolved_data_dir / "exports" / job_id
        if not paths:
            typer.echo(f"No approved clips to export for job {job_id}")
        else:
            typer.echo(f"Exported {len(paths)} file(s) to {out_dir}")
            for path in paths:
                typer.echo(f"  {path}")
        raise typer.Exit(0)
    except typer.Exit:
        raise
    except Exception as e:
        typer.echo(f"Error: {e}")
        raise typer.Exit(1) from e


@app.command()
def force_select(
    cand_id: str = typer.Argument(
        ..., help="Candidate ID to force-select (no LLM)"
    ),
    reason: str | None = typer.Option(
        None, "--reason", help="Free-text reason captured on the plan"
    ),
):
    """
    Force-select a candidate as a clip WITHOUT any LLM call (M9d, m9-4).
    """
    try:
        config = get_config()
        db = get_db(config)
        conn = db.get_connection()
        try:
            plan = qc_actions.force_select(cand_id, reason, config, conn)
        finally:
            conn.close()
        typer.echo(f"{plan.clip_id}: forced selection from candidate {cand_id}")
        typer.echo(f"status: {plan.status}")
        if plan.force_reason:
            typer.echo(f"reason: {plan.force_reason}")
        raise typer.Exit(0)
    except typer.Exit:
        raise
    except Exception as e:
        typer.echo(f"Error: {e}")
        raise typer.Exit(1) from e

@app.command()
def report(
    job_id: str = typer.Argument(..., help="Job ID whose report to show"),
):
    """
    Show a job's report.json (path + summary).
    """
    try:
        config = get_config()
        if db_get_job(config, job_id) is None:
            typer.echo(f"Unknown job: {job_id}")
            raise typer.Exit(1)
        _print_report_summary(job_id, config)
        raise typer.Exit(0)
    except typer.Exit:
        raise
    except Exception as e:
        typer.echo(f"Error: {e}")
        raise typer.Exit(1) from e

@app.command()
def web(
    host: str = typer.Option(
        "127.0.0.1",
        "--host",
        help="Interface to bind (read-only dashboard; keep 127.0.0.1 in v1).",
    ),
    port: int = typer.Option(8000, "--port", help="Port to listen on."),
    stop: bool = typer.Option(
        False,
        "--stop",
        help="Stop a running dashboard on --port (process-level: SIGINT, "
             "then SIGTERM — works with auth ON; the old HTTP shutdown "
             "route required a session and always 401'd).",
    ),
    status: bool = typer.Option(
        False,
        "--status",
        help="Report whether a dashboard is running on --port (exit 0 "
             "running / 1 stopped).",
    ),
    daemon: bool = typer.Option(
        False,
        "--daemon",
        help="Start detached (survives the shell/ssh session); logs to "
             "<data_dir>/run/web.log. Idempotent: a no-op when already "
             "running (combine with --restart to force).",
    ),
    restart: bool = typer.Option(
        False,
        "--restart",
        help="Stop any running dashboard on --port first, then start "
             "(foreground, or detached with --daemon).",
    ),
    foreground: bool = typer.Option(
        False,
        "--foreground",
        help="Internal: serve in this process (used by --daemon's child "
             "and by deploy/clipper-web.service).",
    ),
):
    """
    Serve the QC dashboard (M9f, docs/spec/m9.md m9-7) with reliable
    process control (web-ctl, docs/spec/web-daemon.md):

        clipper web                 # serve here (takes over a stale instance)
        clipper web --daemon        # start detached (idempotent)
        clipper web --restart --daemon   # force-restart, detached
        clipper web --stop          # stop (SIGINT -> SIGTERM; auth-proof)
        clipper web --status        # running? exit 0/1

    Starting a server on an occupied port STOPS the stale clipper
    instance first and waits for the port; a port held by anything else
    is a clean error — a stranger's process is never killed.

    Access model (M13, docs/spec/m13.md DECIDED 2026-12-08):

    - `web.auth: false` (default): NO authentication — bind 127.0.0.1
      and reach it through an SSH tunnel: ssh -L 8000:127.0.0.1:8000 ...
    - `web.auth: true` (config.yaml): accounts + sessions + CSRF +
      audit log; `clipper user add <name>`; tailscale serve / Caddy
      terminate TLS in front of the loopback bind.
    """
    from clipper import webctl

    # Audit A3 (2026-12-09): --status is a pure /proc scan — it must work
    # with NO config and an unmounted storage root (exactly when the
    # operator reaches for it). Config loads lazily after, and a
    # StorageError there is a clean message, never a traceback.
    if status:
        pids = webctl.find_dashboard_pids(port)
        if pids:
            typer.echo(f"Running — pid {pids[0]} on port {port}.")
            raise typer.Exit(0)
        typer.echo(f"Stopped (nothing serving port {port}).")
        raise typer.Exit(1)

    try:
        config = get_config()
    except Exception as e:
        typer.echo(f"Error: {e}")
        raise typer.Exit(1) from e

    if stop:
        stopped = webctl.stop_dashboard(config, port)
        if stopped:
            typer.echo(f"Stopped dashboard pid(s) {', '.join(map(str, stopped))}.")
        elif webctl.port_open(port):
            typer.echo(
                f"Port {port} is occupied but NOT by a clipper dashboard — "
                "refusing to kill a stranger's process. Free the port or "
                "use --port."
            )
            raise typer.Exit(1)
        else:
            typer.echo("No dashboard running on port " + str(port) + ".")
        raise typer.Exit(0)

    if daemon:
        try:
            running = webctl.find_dashboard_pids(port)
            if running and not restart:
                # idempotent start: the @reboot line and a manual `clipup`
                # must not bounce a healthy instance (web-ctl decision 6).
                typer.echo(
                    f"Already running (pid {running[0]} on port {port}) — "
                    "no-op; use --restart to force."
                )
                raise typer.Exit(0)
            if restart or running:
                stopped = webctl.stop_dashboard(config, port)
                if stopped:
                    typer.echo(
                        "Stopped stale instance pid(s) "
                        + ", ".join(map(str, stopped))
                        + "."
                    )
                webctl.wait_port_closed(port, timeout=15.0)
            elif webctl.port_open(port):
                typer.echo(
                    f"Port {port} is occupied by a non-clipper process — "
                    "refusing to start (use --port, or free it)."
                )
                raise typer.Exit(1)
            log = webctl.spawn_daemon(config, host, port)
            typer.echo(
                f"Dashboard running (detached) on http://{host}:{port} — "
                f"log: {log}\nStop: clipper web --stop --port {port}"
            )
        except RuntimeError as e:
            typer.echo(f"Error: {e}")
            raise typer.Exit(1) from e
        raise typer.Exit(0)

    # ---- serving path (foreground; bare `web` and --restart land here) ----
    try:
        if webctl.port_open(port):
            # 2026-12-09 INCIDENT REVERSAL of web-ctl decision 5: silent
            # takeover of an occupied port was REMOVED. Bare `clipper web`
            # serving in THIS process must never kill a healthy instance —
            # that couples the server's life to the terminal (Ctrl-C / ssh
            # drop takes the dashboard down; a stray test run did exactly
            # that to the live server). Forced restarts are explicit:
            # `clipper web --restart` / `cliprestart`.
            stale = webctl.find_dashboard_pids(port)
            who = (
                f"a clipper dashboard (pid {stale[0]})" if stale
                else "a non-clipper process"
            )
            typer.echo(
                f"Port {port} is held by {who}. This command serves in "
                "this terminal and will NOT kill it — use "
                "`clipper web --restart` (or cliprestart) to force a "
                "restart, or --port for a second instance."
            )
            raise typer.Exit(1)

        import uvicorn

        from clipper import cuda_env
        from clipper.web import create_app

        # 2026-12-07: apply the user-local CUDA stacks to THIS process
        # before serving (job 33a01746, `transcribe`).
        applied = cuda_env.apply_runtime_cuda_env()
        typer.echo(f"CUDA libs for this process: {applied.describe()}")
        app = create_app(config)
        typer.echo(f"Serving the QC dashboard on http://{host}:{port}")
        if config.web.auth:
            typer.echo(
                "Auth ON (M13) — accounts: `clipper user add|list|remove`; "
                "audit log: <data_dir>/run/audit.log. "
                "Quit: the UI's exit link, or `clipper web --stop --port "
                + str(port)
                + "`."
            )
        else:
            typer.echo(
                "No auth — tunnel: ssh -L 8000:127.0.0.1:8000 rbilal@rai-server. "
                "Quit: the UI's exit link, or `clipper web --stop --port "
                + str(port)
                + "`."
            )
        # 2026-12-09: make runq/pipeline logs VISIBLE (uvicorn's own log
        # stays at warning). A stalled run was undebuggable because
        # `runsvc`'s "starting/finished job" + failure logs went to an
        # unconfigured root logger and vanished; the dashboard log now
        # carries them.
        import logging

        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )
        webctl.write_pidfile(config, os.getpid(), port)
        try:
            uvicorn.run(app, host=host, port=port, log_level="warning")
        finally:
            # A2: clear ONLY our own pidfile — a lost bind race must not
            # delete the healthy instance's pidfile we clobbered.
            webctl.clear_pidfile_if(config, os.getpid())
    except typer.Exit:
        raise
    except Exception as e:
        typer.echo(f"Error: {e}")
        raise typer.Exit(1) from e

# ---------------------------------------------------------------------------
# M10c — posting outbox worker + CLI (docs/spec/m10.md m10-3/m10-4/m10-
# 7/m10-8 + card decision m10-11). No web surface; the `posts` table is
# the status surface. run/status/ls/report/rerender/web are untouched.
# ---------------------------------------------------------------------------


@app.command()
def post(
    clip_id: str = typer.Argument(..., help="Clip ID to enqueue for posting"),
    platform: str = typer.Option(
        "youtube_shorts", "--platform",
        help=f"Target platform ({', '.join(POST_PLATFORMS)})",
    ),
    at: str | None = typer.Option(
        None, "--at",
        help="ISO-8601 due time (schedules the post; otherwise pending)",
    ),
    live: bool = typer.Option(
        False, "--live",
        help="LIVE posting (real adapter calls). Default is DRY-RUN.",
    ),
    title: str | None = typer.Option(
        None, "--title",
        help="Override the posting title (else ClipPlan metadata)",
    ),
    description: str | None = typer.Option(
        None, "--description",
        help="Override the posting description (else ClipPlan metadata)",
    ),
):
    """
    Enqueue ONE clip for posting (M10c). Default is dry-run; --live is
    explicit and warns loudly (m10-7 no-silent-success).
    """
    try:
        if platform not in POST_PLATFORMS:
            typer.echo(
                f"error: unknown platform {platform!r} — expected one of: "
                + ", ".join(POST_PLATFORMS)
            )
            raise typer.Exit(1)
        if live:
            typer.echo(
                f"*** LIVE POSTING ENABLED — clip '{clip_id}' will be"
                f" REALLY posted to platform '{platform}' (real network"
                " calls once `post-run` processes it). Default is DRY-RUN. ***",
                err=True,
            )
        config = get_config()
        database = get_db(config)
        conn = database.get_connection()
        try:
            record = post_worker.enqueue(
                clip_id, platform, config, conn, at=at, live=live,
                title=title, description=description,
            )
        finally:
            conn.close()
        mode = "LIVE" if live else "DRY-RUN (default — use --live for real posting)"
        typer.echo(
            f"queued post {record.id}: clip={record.clip_id} "
            f"platform={record.platform} state={record.state} mode={mode}"
        )
        if record.next_attempt_at:
            typer.echo(f"due at: {record.next_attempt_at}")
        typer.echo("process due posts with: clipper post-run")
        raise typer.Exit(0)
    except typer.Exit:
        raise
    except Exception as e:
        typer.echo(f"Error: {e}")
        raise typer.Exit(1) from e


@app.command()
def posts(
    state: str | None = typer.Option(None, "--state", help="Filter posts by state"),
    clip_id: str | None = typer.Option(None, "--clip", help="Filter posts by clip ID"),
):
    """
    List posts (the `posts` table is the posting status surface, M10c).
    """
    try:
        config = get_config()
        db = get_db(config)
        conn = db.get_connection()
        try:
            records = list_posts(conn, state=state, clip_id=clip_id)
        finally:
            conn.close()
        if not records:
            note = ""
            if state:
                note += f" (state={state})"
            if clip_id:
                note += f" (clip={clip_id})"
            typer.echo(f"No posts{note}")
            raise typer.Exit(0)
        typer.echo(
            f"{'POST ID':<34} {'CLIP ID':<30} {'PLATFORM':<16} {'STATE':<10}"
            f" {'ATTEMPTS':<9} {'NEXT ATTEMPT':<22} LAST ERROR"
        )
        for record in records:
            typer.echo(
                f"{record.id:<34} {record.clip_id:<30} {record.platform:<16} "
                f"{record.state:<10} {record.attempts:<9} "
                f"{(record.next_attempt_at or '-'):<22} {record.last_error or '-'}"
            )
        raise typer.Exit(0)
    except typer.Exit:
        raise
    except Exception as e:
        typer.echo(f"Error: {e}")
        raise typer.Exit(1) from e


@app.command("post-retry")
def post_retry(
    post_id: str = typer.Argument(..., help="Post ID to retry (failed/blocked)"),
):
    """
    Explicitly retry ONE failed/blocked post (attempts reset to 0, M10c).
    Published posts are NEVER re-posted — refused with a clear error.
    """
    try:
        config = get_config()
        db = get_db(config)
        conn = db.get_connection()
        try:
            record = post_worker.retry_post(conn, post_id)
        finally:
            conn.close()
        typer.echo(f"post {record.id}: {record.state} (attempts={record.attempts})")
        raise typer.Exit(0)
    except typer.Exit:
        raise
    except Exception as e:
        typer.echo(f"Error: {e}")
        raise typer.Exit(1) from e


@app.command("post-cancel")
def post_cancel(
    post_id: str = typer.Argument(..., help="Post ID to cancel"),
):
    """
    Cancel ONE not-yet-published post (M10c). Published posts are
    refused (never re-postable, m10-5).
    """
    try:
        config = get_config()
        db = get_db(config)
        conn = db.get_connection()
        try:
            record = post_worker.cancel_post(conn, post_id)
        finally:
            conn.close()
        typer.echo(f"post {record.id}: {record.state}")
        raise typer.Exit(0)
    except typer.Exit:
        raise
    except Exception as e:
        typer.echo(f"Error: {e}")
        raise typer.Exit(1) from e


def _post_adapters(config: Config) -> dict[str, object]:
    """The REAL posting adapters for `clipper post-run` (M10c).

    Tests monkeypatch `clipper.cli.get_post_adapter` to inject fakes
    (same hook style as `_stage_runners`)."""
    return {
        platform: get_post_adapter(platform, config) for platform in POST_PLATFORMS
    }


@app.command("post-run")
def post_run(
    loop: bool = typer.Option(
        False, "--loop", help="Keep polling for due posts"
    ),
    poll: float = typer.Option(
        2.0, "--poll", help="Poll interval in seconds (with --loop)"
    ),
):
    """
    Process due posts, one in flight under data/run/post.lock (M10c
    worker — NEVER acquires the M8 worker.lock).
    """
    try:
        config = get_config()
        db = get_db(config)
        conn = db.get_connection()
        try:
            result = post_worker.run_loop(
                config, conn, _post_adapters(config), poll, once=not loop
            )
        finally:
            conn.close()
        if result is None:
            typer.echo("No due posts")
            raise typer.Exit(0)
        if result.ok:
            typer.echo(
                f"post ok: {result.post_url or 'dry-run validated (zero network)'}"
            )
            raise typer.Exit(0)
        typer.echo(f"post attempt failed: {result.error}")
        raise typer.Exit(1)
    except typer.Exit:
        raise
    except Exception as e:
        typer.echo(f"Error: {e}")
        raise typer.Exit(1) from e


# ---------------------------------------------------------------------------
# M10x Y1 — platform credential bootstrap
# (docs/spec/cards/social-posting-2026-12-10.md lane Y1). Interactive:
# prints the Google consent URL, takes the pasted `code`, exchanges it
# for the refresh token and writes the 0600 credentials file that
# `adapters/credentials.py::load_youtube` reads. Secrets are never
# echoed (secret inputs use getpass like `user add --password`).
# ---------------------------------------------------------------------------

post_auth_app = typer.Typer(help="Platform credential bootstrap (M10x).")
app.add_typer(post_auth_app, name="post-auth")


@post_auth_app.command("youtube")
def post_auth_youtube(
    client_id: str = typer.Option(
        None, "--client-id",
        help="OAuth client ID (else $CLIPPER_YT_CLIENT_ID, else prompted).",
    ),
    client_secret: str = typer.Option(
        None, "--client-secret",
        help=(
            "OAuth client secret (avoid — visible in `ps`); else "
            "$CLIPPER_YT_CLIENT_SECRET, else prompted securely."
        ),
    ),
    file: str = typer.Option(
        None, "--file",
        help="Credentials JSON path (default: posting.credentials_file).",
    ),
    force: bool = typer.Option(
        False, "--force",
        help="Replace an existing credentials file (refused by default).",
    ),
    print_url: bool = typer.Option(
        False, "--print-url",
        help="Print ONLY the consent URL and exit (no prompts — for "
        "copy-pasting or piping to a file).",
    ),
):
    """
    Mint the YouTube OAuth refresh token and write the 0600 credentials
    file (M10x Y1). One-time interactive flow: open the printed URL in
    a browser, approve, copy the `code` from the redirect address bar
    (the page itself fails to load — that's expected), paste it here.
    """
    import getpass

    from .adapters import youtube_auth

    if print_url:
        # Diagnostic/UX lane: just the URL — no secret prompt, no flow.
        cid_only = (client_id or os.environ.get("CLIPPER_YT_CLIENT_ID") or "").strip()
        if not cid_only:
            typer.echo("Error: --client-id (or $CLIPPER_YT_CLIENT_ID) required")
            raise typer.Exit(1)
        typer.echo(youtube_auth.build_auth_url(cid_only))
        raise typer.Exit(0)

    cid = (
        client_id
        or os.environ.get("CLIPPER_YT_CLIENT_ID")
        or typer.prompt("OAuth client ID")
    ).strip()
    csec = (
        client_secret
        or os.environ.get("CLIPPER_YT_CLIENT_SECRET")
        or getpass.getpass("OAuth client secret: ")
    ).strip()
    if not cid or not csec:
        typer.echo("Error: client id and secret must not be empty")
        raise typer.Exit(1)

    typer.echo(
        "1. Open this URL in a browser and sign in with the target "
        "Google account:"
    )
    typer.echo("")
    typer.echo(f"   {youtube_auth.build_auth_url(cid)}")
    typer.echo("")
    typer.echo(
        "2. After approving, the browser redirects to a http://localhost URL "
        "that FAILS to load — that's expected."
    )
    typer.echo(
        "3. Copy the `code` value from that address bar and paste it below."
    )
    code = typer.prompt("Authorization code").strip()
    if not code:
        typer.echo("Error: empty authorization code")
        raise typer.Exit(1)

    try:
        path = youtube_auth.run_youtube_auth(
            get_config(),
            client_id=cid,
            client_secret=csec,
            code=code,
            file=file,
            overwrite=force,
        )
    except youtube_auth.YouTubeAuthError as e:
        typer.echo(f"Error: {e}")
        raise typer.Exit(1) from e
    typer.echo(
        f"wrote YouTube credentials -> {path} (mode 0600) — "
        "live posting: clipper post CLIP --platform youtube_shorts --live"
    )


@post_auth_app.command("tiktok")
def post_auth_tiktok(
    client_key: str = typer.Option(
        None, "--client-key",
        help="TikTok app client key (else prompted).",
    ),
    client_secret: str = typer.Option(
        None, "--client-secret",
        help=(
            "TikTok app client secret (avoid — visible in `ps`); "
            "prompted securely when omitted."
        ),
    ),
    redirect_uri: str = typer.Option(
        "http://localhost", "--redirect-uri",
        help="MUST match the app's registered redirect URI exactly.",
    ),
    file: str = typer.Option(
        None, "--file",
        help="Credentials JSON path (default: posting.tiktok_credentials_file).",
    ),
    force: bool = typer.Option(
        False, "--force",
        help="Replace an existing credentials file (refused by default).",
    ),
    print_url: bool = typer.Option(
        False, "--print-url",
        help="Print ONLY the authorize URL and exit (no prompts).",
    ),
):
    """
    Mint the TikTok refresh token and write the 0600 credentials file
    (M10x T1). Interactive: open the printed URL in a browser, approve
    with the TESTER-linked account (dev mode — no app review needed),
    copy the `code` from the redirect address bar (the page fails to
    load — expected), paste it here.
    """
    import getpass

    from .adapters import tiktok_auth

    if print_url:
        ck_only = (client_key or "").strip()
        if not ck_only:
            typer.echo("Error: --client-key required")
            raise typer.Exit(1)
        typer.echo(tiktok_auth.build_auth_url(ck_only, redirect_uri=redirect_uri))
        raise typer.Exit(0)

    ck = (client_key or typer.prompt("TikTok client key")).strip()
    cs = (
        client_secret
        or getpass.getpass("TikTok client secret: ")
    ).strip()
    if not ck or not cs:
        typer.echo("Error: client key and secret must not be empty")
        raise typer.Exit(1)

    typer.echo("1. Open this URL in a browser and log in with the target account:")
    typer.echo("")
    typer.echo(f"   {tiktok_auth.build_auth_url(ck, redirect_uri=redirect_uri)}")
    typer.echo("")
    typer.echo(
        "2. After approving, the browser redirects to a URL that FAILS to "
        "load — that's expected."
    )
    typer.echo("3. Copy the `code` value from that address bar and paste it below.")
    code = typer.prompt("Authorization code").strip()
    if not code:
        typer.echo("Error: empty authorization code")
        raise typer.Exit(1)

    try:
        path = tiktok_auth.run_tiktok_auth(
            get_config(),
            client_key=ck,
            client_secret=cs,
            code=code,
            redirect_uri=redirect_uri,
            file=file,
            overwrite=force,
        )
    except Exception as e:  # CredentialError and friends — concrete only
        typer.echo(f"Error: {e}")
        raise typer.Exit(1) from e
    typer.echo(
        f"wrote TikTok credentials -> {path} (mode 0600) — "
        "live posting: clipper post CLIP --platform tiktok --live"
    )


@post_auth_app.command("instagram")
def post_auth_instagram(
    access_token: str = typer.Option(
        None, "--access-token",
        help=(
            "Long-lived Graph user token (avoid — visible in `ps`); "
            "prompted securely when omitted."
        ),
    ),
    ig_user_id: str = typer.Option(
        None, "--ig-user-id",
        help="Instagram Business account ID (IG user id) the Reels post to.",
    ),
    file: str = typer.Option(
        None, "--file",
        help="Credentials JSON path (default: posting.instagram_credentials_file).",
    ),
    force: bool = typer.Option(
        False, "--force",
        help="Replace an existing credentials file (refused by default).",
    ),
):
    """
    Write the Instagram Graph credentials file (M10x I1). No network:
    the long-lived token comes from the Meta developer flow (Graph API
    Explorer / system-user token) — this command just stores it 0600.
    """
    import getpass

    from .adapters.credentials import write_secrets_file

    tok = (access_token or getpass.getpass("Graph access token: ")).strip()
    uid = (ig_user_id or typer.prompt("Instagram user id (IG business id)")).strip()
    if not tok or not uid:
        typer.echo("Error: access token and ig-user-id must not be empty")
        raise typer.Exit(1)

    cfg = get_config()
    raw = file if file is not None else cfg.posting.instagram_credentials_file
    if not raw:
        typer.echo(
            "Error: no credentials path — pass --file or set "
            "posting.instagram_credentials_file in config.yaml"
        )
        raise typer.Exit(1)
    try:
        path = write_secrets_file(
            raw, {"access_token": tok, "ig_user_id": uid}, overwrite=force
        )
    except Exception as e:  # CredentialError — refuse-clobber etc.
        typer.echo(f"Error: {e}")
        raise typer.Exit(1) from e
    typer.echo(
        f"wrote Instagram credentials -> {path} (mode 0600) — "
        "live posting: clipper post CLIP --platform instagram --live"
    )


# ---------------------------------------------------------------------------
# M13 — user management (docs/spec/m13.md DECIDED 2026-12-08).
# CLI-ONLY account management: there is NO signup route (authorized
# users, by definition). Runs against the same SQLite DB the web app
# uses (WAL — safe while the dashboard is up).
# ---------------------------------------------------------------------------

user_app = typer.Typer(help="Manage dashboard accounts (M13, web.auth).")
app.add_typer(user_app, name="user")


@user_app.command("add")
def user_add(
    username: str = typer.Argument(..., help="Login name to create."),
    password: str = typer.Option(
        None, "--password", "-p",
        help="Password (avoid — visible in `ps`); prompted securely when omitted.",
    ),
    admin: bool = typer.Option(
        False, "--admin",
        help="Create with the admin role (default: user — least privilege).",
    ),
):
    """Create an operator account (roles: gpu-roles W1 — admin or user)."""
    import getpass

    from clipper import auth as auth_mod

    pw = password or getpass.getpass(f"password for {username}: ")
    if not pw:
        typer.echo("Error: empty password refused")
        raise typer.Exit(1)
    db = get_db(get_config())
    conn = db.get_connection()
    try:
        auth_mod.create_user(
            conn, username, pw, role="admin" if admin else "user"
        )
    except auth_mod.AuthError as e:
        typer.echo(f"Error: {e}")
        raise typer.Exit(1) from e
    finally:
        conn.close()
    typer.echo(
        f"user {username!r} created ({'admin' if admin else 'user'})"
    )


@user_app.command("role")
def user_role(
    username: str = typer.Argument(..., help="Login whose role to change."),
    role: str = typer.Argument(..., help="New role: admin or user."),
):
    """Promote or demote an account (last-admin guard applies)."""
    from clipper import auth as auth_mod

    db = get_db(get_config())
    conn = db.get_connection()
    try:
        auth_mod.set_user_role(conn, username, role)
    except auth_mod.AuthError as e:
        typer.echo(f"Error: {e}")
        raise typer.Exit(1) from e
    finally:
        conn.close()
    typer.echo(f"user {username!r} is now {role!r}")


@user_app.command("list")
def user_list():
    """List accounts."""
    from clipper import auth as auth_mod

    db = get_db(get_config())
    conn = db.get_connection()
    try:
        full = auth_mod.list_users_full(conn)
    finally:
        conn.close()
    if not full:
        typer.echo("no users — create one with `clipper user add <name>`")
        return
    for u in full:
        typer.echo(f"{u['username']:<24} {u['role']}")


@user_app.command("remove")
def user_remove(
    username: str = typer.Argument(..., help="Login name to delete."),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation."),
):
    """Delete an account AND all of its sessions (revocation)."""
    from clipper import auth as auth_mod

    db = get_db(get_config())
    conn = db.get_connection()
    try:
        if not yes:
            answer = typer.confirm(f"delete user {username!r} and all sessions?")
            if not answer:
                raise typer.Abort()
        removed = auth_mod.remove_user(conn, username)
    finally:
        conn.close()
    if removed:
        typer.echo(f"user {username!r} removed (sessions revoked)")
    else:
        typer.echo(f"no user {username!r}")
        raise typer.Exit(1)


@user_app.command("revoke-sessions")
def user_revoke_sessions(
    username: str = typer.Argument(..., help="Login whose sessions to kill."),
):
    """Revoke all active sessions for a user (account keeps working after re-login)."""
    from clipper import auth as auth_mod

    db = get_db(get_config())
    conn = db.get_connection()
    try:
        n = auth_mod.revoke_user_sessions(conn, username)
    finally:
        conn.close()
    typer.echo(f"revoked {n} session(s) for {username!r}")


if __name__ == "__main__":
    app()
