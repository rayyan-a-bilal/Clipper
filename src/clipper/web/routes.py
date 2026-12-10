"""M9f — read-only GET routes for the QC dashboard (docs/spec/m9.md m9-7).

Every route here is a plain GET against read-only sources (`jobs` / `stages`
/ `clips` DB rows, `<data_dir>/jobs/<job_id>/*` artifacts, the assets tree).
There is no POST/PUT/DELETE route in this module — and M9f ships no
mutation endpoint at all (mutations stay CLI: `clipper approve` / `reject`
/ `export` / `force-select` / `rerender` / `preview`).

Judgement notes (M9f-J):
- **J1 media traversal**: `/media/<path>` is a plain route (not a StaticFiles
  mount) so the data-dir boundary is enforced by `safe_join`; escaping
  paths — raw `../..` or percent-encoded — resolve back OUTSIDE the data
  dir and 404.  Only files INSIDE the data dir are ever served.
- **J2 Range support**: Starlette's `FileResponse` answers Range requests
  (206 + partial body) — the mechanism that lets `<video>` seek.
- **J3 per-request DB connection**: `Database.get_connection()` opens a
  fresh SQLite connection per request and closes it after the response —
  read-only readers never block the CLI writer (WAL) and no connection
  outlives a request.
- **J4 graceful degradation**: missing/corrupted artifacts render as
  "pending/unavailable" sections — the dashboard stays readable even
  mid-pipeline or on a half-way job.
- **J5 read-only worker lock**: the dashboard only REPORTS the presence of
  `<data_dir>/run/worker.lock` (held → the mutation CLI would refuse).
- **J6 candidates page**: the registry is rendered at its own GET
  `/candidates/{job_id}` (a judgment addition over the card's core pages,
  used by the job page link); the job page ALSO inlines the registry with
  scores + gate reasons (the card's m9-4 surface).
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from mimetypes import guess_type
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, ValidationError

from clipper import overrides, worker
from clipper import progress as progress_mod
from clipper import rerender as rerender_mod
from clipper.adapters import assets as assets_mod
from clipper.adapters import qc as qc_mod
from clipper.db import Database
from clipper.models import (
    CandidatesArtifact,
    ClipLayoutArtifact,
    ClipPlansArtifact,
    JobReport,
    RenderArtifact,
    RenderHistory,
    ScoresArtifact,
    SelectionArtifact,
    StylePreset,
)
from clipper.worker_plan import is_coarse_done, plan_for

SCHEMA_VERSION = 1


# ---------------------------------------------------------------------------
# Helpers (read-only)
# ---------------------------------------------------------------------------


def safe_join(root: Path, rel: str) -> Path:
    """Resolve ``rel`` under ``root``; refuse anything escaping it (J1)."""
    root_resolved = root.resolve()
    target = (root_resolved / rel.lstrip("/")).resolve()
    if target != root_resolved and root_resolved not in target.parents:
        raise HTTPException(status_code=404, detail="not found")
    return target


def _media_url(job_id: str, rel: str) -> str:
    """URL for a file under `<data>/jobs/<job_id>/` (for `<video>`/`<img>`)."""
    return f"/media/jobs/{job_id}/{rel}"


# Downloads (downloads-gpuhist card D1): `?download=1` on the EXISTING
# /media route adds Content-Disposition: attachment. No new route, no new
# file access (safe_join + is_file unchanged), and the FILENAME IS ALWAYS
# SERVER-DERIVED — there is no user-supplied-name parameter anywhere.
_CTRL_CHARS = re.compile(r"[\x00-\x1f\x7f]")


def _download_filename_safe(name: str) -> str:
    """Scrub control characters (CRLF-injection defense in depth — Starlette
    also percent-encodes the header value) and cap the length."""
    clean = _CTRL_CHARS.sub("", name).strip()
    return (clean[:120] or "download")


def _job_title_for_download(app: FastAPI, job_id: str) -> str:
    """Best-effort clean title for a download filename; '' on any miss."""
    try:
        with _conn(app) as conn:
            row = conn.execute(
                "SELECT source_path FROM jobs WHERE job_id = ?", (job_id,)
            ).fetchone()
        return pretty_title(row["source_path"]) if row else ""
    except Exception:
        return ""


def _download_filename(app: FastAPI, target: Path) -> str:
    """Server-derived download name for a resolved /media target:
    jobs/<jid>/clips/<cid>/final.mp4 → "<title>-<cid-tail>.mp4"
    jobs/<jid>/proxy.mp4            → "<title>-source.mp4"
    anything else                   → sanitized basename."""
    fallback = _download_filename_safe(target.name)
    try:
        parts = target.relative_to(app.state.root.resolve()).parts
    except (ValueError, AttributeError):
        return fallback
    if len(parts) < 2 or parts[0] != "jobs":
        return fallback
    title = _job_title_for_download(app, parts[1])
    if not title:
        return fallback
    if len(parts) == 5 and parts[2] == "clips" and parts[4] == "final.mp4":
        tail = parts[3].rsplit("-", 1)[-1] or parts[3]
        return _download_filename_safe(f"{title}-{tail}.mp4")
    if len(parts) == 3 and parts[2] == "proxy.mp4":
        return _download_filename_safe(f"{title}-source.mp4")
    return fallback


def _read_model(path: Path, model: type[BaseModel]):
    """Read + validate one artifact; None when absent or unusable (J4)."""
    if not path.is_file():
        return None
    try:
        return model.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, ValidationError):
        return None


def _read_asr_note(job_dir: Path) -> str | None:
    """P4 (2026-12-10): the ASR CPU-fallback sidecar, one line, None when
    absent. Tiny by contract (written only on fallback), so it is safe on
    the 2.5 s poll path."""
    p = job_dir / "asr_note.txt"
    if not p.is_file():
        return None
    try:
        text = p.read_text(encoding="utf-8").strip()
    except OSError:
        return None
    return text[:300] or None


@contextmanager
def _conn(app: FastAPI) -> Iterator[object]:
    """One fresh SQLite connection per request (J3)."""
    db: Database = app.state.db
    conn = db.get_connection()
    try:
        yield conn
    finally:
        conn.close()


def _job_or_404(app: FastAPI, job_id: str) -> dict:
    with _conn(app) as conn:
        row = conn.execute(
            "SELECT * FROM jobs WHERE job_id = ?", (job_id,)
        ).fetchone()
    if row is None:
        raise HTTPException(status_code=404, detail=f"unknown job: {job_id}")
    return dict(row)


def _job_dir(app: FastAPI, job_id: str) -> Path:
    return app.state.root / "jobs" / job_id


# ---------------------------------------------------------------------------
# Studio overhaul V1 (docs/spec/cards/studio-overhaul-2026-12-10.md): the
# app-shell context — sidebar nav counts, the recent-jobs quick-jump and
# the system-status card. Computed LAZILY per full-page render through the
# `shell` Jinja global (partials never include base.html, so polls never
# pay for it).
# ---------------------------------------------------------------------------

_YT_TAIL = re.compile(r"\s*\[[A-Za-z0-9_-]{6,}\]")


def pretty_title(source_path: str | None) -> str:
    """Clean video title from the source path (studio card §2): the download
    names are already human (`GTA 6： 10 Things … [1yBSK22csvI].mp4`) — strip
    the extension and the trailing yt-dlp [id] tag. Empty/missing → "".
    """
    if not source_path:
        return ""
    name = source_path.replace("\\\\", "/").rstrip("/").rsplit("/", 1)[-1]
    stem = name.rsplit(".", 1)[0] if "." in name.rsplit("/", 1)[-1] else name
    return _YT_TAIL.sub("", stem).strip()


def _ago(iso: str | None) -> str:
    """Compact relative time for the job-head metadata row ('14h ago').
    Unparseable/missing → the raw value (never an exception in a template)."""
    if not iso:
        return ""
    try:
        when = datetime.fromisoformat(str(iso))
        if when.tzinfo is None:
            when = when.replace(tzinfo=UTC)
    except ValueError:
        return str(iso)
    delta = datetime.now(UTC) - when
    secs = int(delta.total_seconds())
    if secs < 0:
        return "just now"
    for size, name in ((86400 * 30, "mo"), (86400, "d"), (3600, "h"), (60, "m")):
        if secs >= size:
            return f"{secs // size}{name} ago"
    return "just now"


_YT_ID = re.compile(r"\[([A-Za-z0-9_-]{6,})\]")


def _decorate_job(job: dict) -> dict:
    """Studio overhaul V2 (§2): the human fields the job head renders —
    clean video title, the yt-dlp [id] tag as a badge, and the relative
    created time. Pure derivation from the row; never raises."""
    job["title"] = pretty_title(job.get("source_path")) or (job.get("job_id") or "")[:8]
    m = _YT_ID.search(job.get("source_path") or "")
    job["yt_id"] = m.group(1) if m else None
    job["ago"] = _ago(job.get("created_at"))
    return job


def _shell_context(app: FastAPI) -> dict:
    """Sidebar data: nav badge counts + recent jobs + system status.
    One connection, tiny queries — full-page renders only (see `shell`)."""
    with _conn(app) as conn:
        attention = conn.execute(
            "SELECT COUNT(*) AS n FROM jobs WHERE state IN"
            " ('awaiting_qc', 'failed', 'queued', 'running')"
        ).fetchone()["n"]
        recent = [
            dict(r) for r in conn.execute(
                "SELECT job_id, state, source_path FROM jobs"
                " ORDER BY created_at DESC LIMIT 5"
            )
        ]
        try:
            ready = conn.execute(
                "SELECT COUNT(*) AS n FROM posts WHERE state IN"
                " ('pending', 'scheduled')"
            ).fetchone()["n"]
        except Exception:
            ready = 0  # pre-outbox DB — the badge simply hides
    for j in recent:
        j["title"] = pretty_title(j.get("source_path")) or j["job_id"][:8]
    locks = lock_state(app)
    queue = "running" if locks["held"] else "idle"
    return {
        "attention": int(attention),
        "ready": int(ready),
        "recent": recent,
        "locks": locks,
        "queue": queue,
    }


def _stage_rows(app: FastAPI, job_id: str) -> list[dict]:
    """Coarse (m9-2) + fine-grained (m9-3) stage status for ONE job.

    Q3 (quickclip card): the coarse list is MODE-AWARE — quick jobs show
    the quick_split pipeline (prep/transcribe/analyze/quick_split/
    clip_plans/layout/render), smart jobs the classic plan unchanged.
    """
    with _conn(app) as conn:
        fine = {
            r["name"]: r["state"]
            for r in conn.execute(
                "SELECT name, state, error FROM stages WHERE job_id = ?",
                (job_id,),
            )
        }
        try:
            row = conn.execute(
                "SELECT mode FROM jobs WHERE job_id = ?", (job_id,)
            ).fetchone()
            mode = row["mode"] if row else None
        except Exception:
            mode = None  # pre-v6 column missing — smart plan
        coarse = []
        for spec in plan_for(mode):
            coarse.append(
                {
                    "name": spec.name,
                    "done": bool(is_coarse_done(conn, job_id, spec)),
                    "fines": [
                        {"name": n, "state": fine.get(n, "PENDING")}
                        for n in spec.required
                    ],
                    "artifacts": list(spec.artifacts),
                }
            )
    return coarse


def lock_state(app: FastAPI) -> dict:
    """Read-only view of the worker lock (J5).  Held = another worker holds
    the flock.  2026-12-08 FIX: the old `file exists AND size > 0` check
    could never report "held" — `worker_lock` creates the file EMPTY and
    writes nothing; only the flock state is truth (see `worker.worker_lock_held`)."""
    db: Database = app.state.db
    path = worker.lock_path(db.config)
    held = worker.worker_lock_held(db.config)
    return {
        "path": str(path),
        "held": held,
        "note": (
            "the mutation CLI would refuse until it is free (one worker at a "
            "time, M8 decision 2)"
            if held
            else "no worker running"
        ),
    }


def candidate_registry(app: FastAPI, job_id: str) -> dict:
    """scores + gate decisions + selection per candidate (m9-4 registry)."""
    job_dir = _job_dir(app, job_id)
    candidates = _read_model(job_dir / "candidates.json", CandidatesArtifact)
    scores = _read_model(job_dir / "scores.json", ScoresArtifact)
    selection = _read_model(job_dir / "selection.json", SelectionArtifact)
    if candidates is None or selection is None:
        return {
            "available": False,
            "note": "pending (candidates.json / selection.json not on disk)",
            "rows": [],
        }
    score_by_cand = {s.cand_id: s for s in scores.scores} if scores else {}
    decision_by_cand = {d.cand_id: d for d in selection.decisions}
    rows = []
    for cand in candidates.candidates:
        sc = score_by_cand.get(cand.cand_id)
        dec = decision_by_cand.get(cand.cand_id)
        rows.append(
            {
                "cand_id": cand.cand_id,
                "start": cand.start,
                "end": cand.end,
                "duration": round(cand.end - cand.start, 3),
                "cheap_score": cand.cheap_score,
                "weighted": dec.weighted if dec else None,
                "scoring": {
                    "hook": sc.hook,
                    "payoff": sc.payoff,
                    "self_contained": sc.self_contained,
                    "emotion": sc.emotion,
                    "clarity": sc.clarity,
                }
                if sc
                else {},
                "suggested": (
                    (sc.suggested_in, sc.suggested_out)
                    if sc and sc.suggested_in > 0
                    else None
                ),
                "reject_reason": sc.reject_reason if sc else None,
                "eligible": bool(dec.eligible) if dec else None,
                "gate_reasons": list(dec.gate_reasons) if dec else [],
                "suppressed_by": dec.suppressed_by if dec else None,
                "cut_reject_reason": dec.cut_reject_reason if dec else None,
                "selected": bool(dec.selected) if dec else False,
                "refined": (
                    (dec.refined_start, dec.refined_end)
                    if dec and dec.refined_start is not None
                    else None
                ),
            }
        )
    return {
        "available": True,
        "note": None,
        "rows": sorted(rows, key=lambda r: r["weighted"] is None,
                       reverse=True),
    }


def _clip_rail(
    app: FastAPI,
    job: dict,
    *,
    statuses: dict | None = None,
    with_history: bool = True,
) -> list[dict]:
    """One row per DRAFT ClipPlan (source of truth: clip_plans.json).

    Redesign R1 (docs/spec/cards/redesign-2026-12-09.md, B1 fix): the
    jobs-LIST caller passes precomputed ``statuses`` (one query for ALL
    jobs instead of one per job) and ``with_history=False`` — the list only
    renders rendered/not-rendered thumbnails, so reading render_history.json
    per clip on every 2.5 s poll was pure waste. The job/clip pages keep
    the full rail (defaults).
    """
    job_id = job["job_id"]
    job_dir = _job_dir(app, job_id)
    plans = _read_model(job_dir / "clip_plans.json", ClipPlansArtifact)
    rows: list[dict] = []
    if plans is None:
        return rows
    if statuses is None:
        with _conn(app) as conn:
            statuses = {
                r["clip_id"]: r["status"]
                for r in conn.execute(
                    "SELECT clip_id, status FROM clips WHERE job_id = ?",
                    (job_id,),
                )
            }
    for plan in plans.plans:
        clip_dir = job_dir / "clips" / plan.clip_id
        render = _read_model(clip_dir / "render.json", RenderArtifact)
        if with_history:
            history = _read_model(
                clip_dir / "render_history.json", RenderHistory
            )
            latest_version = (
                history.versions[0].n if history and history.versions else None
            )
            version_count = len(history.versions) if history else 0
        else:
            history = None
            latest_version = None
            version_count = 0
        try:
            effective = overrides.effective_cut(plan, legacy_ok=True)
            effective_error = None
        except Exception as exc:  # CutError is an Exception, not ValueError
            effective = None
            effective_error = str(exc)
        rows.append(
            {
                "plan": plan,
                "status": statuses.get(plan.clip_id, "NEW"),
                "render": render,
                "rendered": bool(render and Path(render.final_path).is_file()),
                "latest_version": latest_version,
                "version_count": version_count,
                "effective_cut": effective,
                "effective_error": effective_error,
                "forced": bool(plan.forced),
                "force_reason": plan.force_reason,
            }
        )
    return rows


def _provenance(app: FastAPI, job: dict, plan) -> dict:
    """Resolved caption/layout + per-key winning layer (m9-9).

    A missing platform bundle or a corrupt `job_overrides.json` is reported
    in `resolution_error` with the raw plan values still shown (J4).
    """
    styles: dict[str, StylePreset] = app.state.styles
    safe_zones = app.state.safe_zones
    preset = styles.get(plan.style_id) if plan.style_id else None
    job_ovr = assets_mod.read_job_overrides(_job_dir(app, job["job_id"]))
    result = {
        "style_id": plan.style_id,
        "preset": preset,
        "preset_available": preset is not None,
        "job_overrides": job_ovr,
        "caption": None,
        "layout": None,
        "resolution_error": None,
    }
    try:
        result["caption"] = overrides.resolve_caption(
            app.state.cfg.captions, preset, job_ovr, plan.caption_overrides,
            safe_zones,
        )
        result["layout"] = overrides.resolve_layout(
            app.state.cfg.faces, preset, job_ovr, plan.layout_overrides,
        )
    except ValueError as exc:
        result["resolution_error"] = str(exc)
    return result


def _clip_detail(app: FastAPI, clip_id: str) -> dict:
    with _conn(app) as conn:
        row = conn.execute(
            "SELECT * FROM clips WHERE clip_id = ?", (clip_id,)
        ).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail=f"unknown clip: {clip_id}")
        job = dict(
            conn.execute("SELECT * FROM jobs WHERE job_id = ?",
                         (row["job_id"],)).fetchone()
        )
    job_id = job["job_id"]
    job_dir = _job_dir(app, job_id)
    plans = _read_model(job_dir / "clip_plans.json", ClipPlansArtifact)
    if plans is None:
        # Audit 2026-12-10 U1 (F1, P0): the artifact can legitimately be
        # absent (deleted job tree, half-cleaned data dir) — `_read_model`
        # answers None and the old code crashed with AttributeError → raw
        # 500. Honest 404 naming the missing artifact instead.
        raise HTTPException(
            status_code=404,
            detail=(
                f"clip_plans.json is missing for job {job_id} — "
                f"clip {clip_id} cannot be shown"
            ),
        )
    plan = next((p for p in plans.plans if p.clip_id == clip_id), None)
    if plan is None:
        raise HTTPException(
            status_code=404,
            detail="clip has a DB row but no ClipPlan in clip_plans.json",
        )
    clip_dir = job_dir / "clips" / clip_id
    # 2026-12-07 fix ("cannot view the clip when the pipeline finishes"):
    # `rendered` must be true for PIPELINE-rendered clips too. It was
    # computed ONLY from `render_history.json`, which the M7 render stage
    # NEVER writes (only `rerender` does) — so every freshly-finished job
    # showed "Not rendered yet" while the page below listed final.mp4.
    # Now: final.mp4 on disk OR a usable render.json (or any history
    # version on disk) all count as rendered.
    rendered = (clip_dir / "final.mp4").is_file()
    history = _read_model(clip_dir / "render_history.json", RenderHistory)
    layout = _read_model(clip_dir / "layout.json", ClipLayoutArtifact)
    render_obj = _read_model(clip_dir / "render.json", RenderArtifact)
    provenance = _provenance(app, job, plan)
    try:
        effective = overrides.effective_cut(plan, legacy_ok=True)
        effective_error = None
    except Exception as exc:  # CutError is an Exception, not ValueError
        effective = None
        effective_error = str(exc)
    if history:
        for version in history.versions:
            rendered = rendered or Path(version.final_path).is_file()
    if render_obj and Path(render_obj.final_path).is_file():
        rendered = True
    detail = {
        "clip": dict(row),
        "job_id": job_id,
        "plan": plan,
        "render": render_obj,
        "rendered": rendered,
        "layout": layout,
        "history": history,
        "provenance": provenance,
        "effective_cut": effective,
        "effective_error": effective_error,
        "video_src": _media_url(job_id, f"clips/{clip_id}/final.mp4"),
        "thumbnail_src": _media_url(job_id, f"clips/{clip_id}/thumbnail.jpg"),
        "app_config_summary": dict(app.state.cfg.captions),
        # M9g keyboard: j/k navigate the job's ordered selected rails
        "clip_order": [c["plan"].clip_id for c in _clip_rail(app, job)],
    }
    return detail


def _gate_view(app: FastAPI, job_id: str) -> dict:
    """2026-12-07 (M5c): quality-gate view for the job page.

    Defaults from config + the job-level `gate_override.json`
    (if any) + the read-only scoring weights. The panel's inputs are
    prefilled with these values; SAVE writes the override file.

    2026-12-09 (redesign R1): moved to module level so the jobtabs lane
    (web/tabs.py) can compute the settings-tab slice without the page.
    """
    from clipper import scoring

    cfg = app.state.cfg
    view = {
        "weighted": cfg.clips.gate.weighted,
        "hook": cfg.clips.gate.hook,
        "self_contained": cfg.clips.gate.self_contained,
        "target_count": cfg.clips.target_count,
        "weights": {
            "hook": scoring.W_HOOK,
            "payoff": scoring.W_PAYOFF,
            "self_contained": scoring.W_SELF_CONTAINED,
            "emotion": scoring.W_EMOTION,
            "clarity": scoring.W_CLARITY,
        },
        "overridden": False,
        "summary": "",
    }
    p = _job_dir(app, job_id) / "gate_override.json"
    if p.is_file():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return view
        g = data.get("gate") or {}
        t = data.get("target_count")
        parts: list[str] = []
        for k in ("weighted", "hook", "self_contained"):
            v = g.get(k)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                view[k] = v
                parts.append(f"{k}={v}")
        if isinstance(t, int) and not isinstance(t, bool):
            view["target_count"] = t
            parts.append(f"target={t}")
        if parts:
            view["overridden"] = True
            view["summary"] = ", ".join(parts)
    return view


def _asr_view(app: FastAPI, job_id: str) -> dict:
    """2026-12-07 audit (M3d): ASR decode-knob view for the job page —
    defaults from config + the job-level `asr_override.json` (if any).
    The panel's inputs are prefilled with these values; SAVE writes the
    override file (transcribe stage honors it on the next run).

    2026-12-09 (redesign R1): moved to module level (same reason as
    `_gate_view`).
    """
    cfg = app.state.cfg
    view = {
        "beam_size": cfg.asr.beam_size,
        "vad_filter": bool(cfg.asr.vad_filter),
        "overridden": False,
        "summary": "",
    }
    p = _job_dir(app, job_id) / "asr_override.json"
    if p.is_file():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return view
        parts: list[str] = []
        b = data.get("beam_size")
        if isinstance(b, int) and not isinstance(b, bool) and 1 <= b <= 10:
            view["beam_size"] = b
            parts.append(f"beam_size={b}")
        v = data.get("vad_filter")
        if isinstance(v, bool):
            view["vad_filter"] = v
            parts.append(f"vad_filter={'on' if v else 'off'}")
        if parts:
            view["overridden"] = True
            view["summary"] = ", ".join(parts)
    return view


def _clips_sig(rails: list[dict]) -> str:
    """Content signature of the polled clip grid (m14 addendum): the
    card set + per-card state that the grid VISUALLY encodes. Same
    contract as _head_sig — unchanged → livepoll.js cancels the swap
    and the QC buttons/checkboxes inside survive idle polls.

    2026-12-09 (redesign R1): moved to module level so the jobtabs
    lane can stamp the clips-tab fragment with the same signature.
    """
    import hashlib
    import json

    payload = [
        (
            r["plan"].clip_id,
            r["status"],
            r["rendered"],
            r["latest_version"],
            r["forced"],
        )
        for r in rails
    ]
    return hashlib.sha1(
        json.dumps(payload, sort_keys=True, default=str).encode()
    ).hexdigest()[:16]


def _relative(path: str, root: Path) -> str:
    """Artifact path (absolute on disk) → /media-relative display, best-effort."""
    if not path:
        return "-"
    try:
        return str(Path(path).resolve().relative_to(root.resolve()))
    except ValueError:
        return path


def _fmt_time(value: float | None) -> str:
    if value is None:
        return "-"
    return f"{value:.2f}s"


# ---------------------------------------------------------------------------
# Route registration
# ---------------------------------------------------------------------------


def register(app: FastAPI) -> None:
    """Wire every M9f read-only route (GET only — no mutations here)."""

    # -- media: read-only, data-dir-only, Range-capable (J1/J2) -------------

    @app.get("/media/{path:path}")
    async def media_file(path: str, request: Request) -> FileResponse:
        target = safe_join(app.state.root, path)
        if not target.is_file():
            raise HTTPException(status_code=404, detail="not found")
        media_type = guess_type(target.name)[0] or "application/octet-stream"
        # D1: ?download=1 → attachment with a server-derived filename; the
        # param is a boolean flag ONLY (truthiness) — never interpolated.
        if request.query_params.get("download"):
            return FileResponse(
                target, media_type=media_type,
                filename=_download_filename(app, target),
            )
        return FileResponse(target, media_type=media_type)

    templates = app.state.templates
    root: Path = app.state.root

    # Studio overhaul V1: the sidebar shell (nav counts, recent jobs, system
    # status) is a LAZY Jinja global — base.html calls `shell()` once per
    # full-page render; polled partials (which never extend base.html) never
    # pay for the queries.
    templates.env.globals["shell"] = lambda: _shell_context(app)

    # -- dashboard pages ----------------------------------------------------

    @app.get("/", include_in_schema=False)
    async def jobs_page(request: Request):
        rows = _jobs_rows(app)
        return templates.TemplateResponse(
            request, "jobs.html",
            {"jobs": rows, "locks": lock_state(app),
             "list_sig": _jobs_sig(rows)},
        )

    @app.get("/partials/joblist", include_in_schema=False)
    async def jobs_list_partial(request: Request):
        """M12 — the polled fragment while a run is in flight (m12-5).
        Returns the list region ALONE (never a full page into a region)."""
        rows = _jobs_rows(app)
        return templates.TemplateResponse(
            request, "partials/joblist.html",
            {"jobs": rows, "locks": lock_state(app),
             "list_sig": _jobs_sig(rows)},
        )

    def _jobs_sig(rows: list[dict]) -> str:
        """2026-12-09: content signature of the polled job list. The 2.5 s
        poller swaps outerHTML — which DESTROYS every button in the list
        (RUN included) and swallows clicks that straddle a swap (audit log:
        zero /run requests while the user was clicking RUN). livepoll.js
        cancels the swap when the signature is unchanged, so the DOM is
        only touched when something actually changed."""
        import hashlib
        import json

        payload = [
            (
                r["job_id"], r["state"], r["clip_count"],
                [bool(x.get("rendered")) for x in (r.get("rail") or [])],
            )
            for r in rows
        ]
        return hashlib.sha1(
            json.dumps(payload, sort_keys=True, default=str).encode()
        ).hexdigest()[:16]

    def _jobs_rows(app: FastAPI) -> list[dict]:
        """Redesign R1 (B1 fix): SINGLE PASS — one connection for jobs +
        clip counts (GROUP BY) + all clip statuses, and the list rail
        skips render-history reads. Was: per-job `_clip_count` (own conn)
        + full `_clip_rail` (own conn + render_history.json per clip) on
        EVERY 2.5 s poll while a run is in flight."""
        with _conn(app) as conn:
            jobs = [
                dict(r)
                for r in conn.execute(
                    "SELECT job_id, state, source_path, client, niche, created_at, "
                    # Q3 (quickclip card): the jobs list shows a
                    # quick/smart mode badge; missing column (pre-v6 DB)
                    # falls back to the smart default below.
                    "mode "
                    "FROM jobs ORDER BY created_at DESC"
                )
            ]
            # Q4 (quickclip card): format badge for non-tiktok jobs
            # (jobs.format, migration v7 — pre-v7 DBs fall back below).
            try:
                fmts = {
                    r["job_id"]: r["format"]
                    for r in conn.execute("SELECT job_id, format FROM jobs")
                }
            except Exception:
                fmts = {}
            for d in jobs:
                if d.get("mode") not in ("smart", "quick"):
                    d["mode"] = "smart"
                d["format"] = fmts.get(d["job_id"]) or "tiktok"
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
        rows = []
        for d in jobs:
            d["clip_count"] = counts.get(d["job_id"], 0)
            d["rail"] = _clip_rail(
                app, d, statuses=statuses, with_history=False
            )
            rows.append(d)
        return rows

    def _window_sentences(app: FastAPI, job_id: str, plan, cut) -> list[dict]:
        """M9g-J3 — trim helpers: the sentences overlapping the effective
        window (click-select a bound). Missing/corrupt `sentences.json` → []
        (the trim form still works with plain numbers; J4: render, don't 500)."""
        try:
            artifact = qc_mod.read_sentences(_job_dir(app, job_id))
        except ValueError:
            return []
        start, end = cut if cut else (plan.start, plan.end)
        rows = [
            {"text": s.text, "start": round(s.start, 3), "end": round(s.end, 3)}
            for s in artifact.sentences
            if s.start < end and s.end > start
        ]
        return rows[:200]

    def _head_sig(job: dict, stages: list[dict], report, prog=None) -> str:
        """Content signature of the polled job-detail head (state + stage
        progress + report error + m14-2 intra-stage progress). Unchanged
        → livepoll.js cancels the swap. `updated_at` is EXCLUDED: it
        changes on every write and would defeat the signature gate."""
        import hashlib
        import json

        payload = {
            "state": job.get("state"),
            "stages": [
                (
                    s.get("name"),
                    s.get("done"),
                    [(f.get("name"), f.get("state")) for f in s.get("fines", [])],
                )
                for s in stages
            ],
            "report_error": bool(report and getattr(report, "error", None)),
            "progress": (
                {k: v for k, v in prog.items() if k != "updated_at"}
                if prog
                else None
            ),
        }
        return hashlib.sha1(
            json.dumps(payload, sort_keys=True, default=str).encode()
        ).hexdigest()[:16]

    def _head_context(app: FastAPI, job_id: str) -> dict:
        """2026-12-09 (redesign R2): LIGHT context for the polled head
        fragment only — job + report + stage rows + progress + locks.
        The full ``_job_detail_context`` used to serve this route, which
        rebuilt the ENTIRE candidate registry (and clip rail, gate and
        ASR views) on every 2.5 s poll while a run was in flight — the
        B3 defect was also hiding in the poll path. The head template +
        its pipeline include use exactly these keys, nothing else."""
        job = _job_or_404(app, job_id)
        _decorate_job(job)
        job_dir = _job_dir(app, job_id)
        report = _read_model(job_dir / "report.json", JobReport)
        stages = _stage_rows(app, job_id)
        prog = progress_mod.read_progress(job_dir)
        return {
            "job": job,
            "report": report,
            "stages": stages,
            "head_sig": _head_sig(job, stages, report, prog),
            "progress": prog,
            "locks": lock_state(app),
            # D2: source-video download button visibility (BOTH head contexts
            # must carry it or the button flickers away on the 2.5s poll).
            "has_proxy": (job_dir / "proxy.mp4").is_file(),
            # P4: the ASR CPU-fallback sidecar (bytes are tiny — written by
            # the transcribe stage only when the GPU path failed). Not in
            # the sig: it can only change together with a stage transition,
            # which already changes the sig.
            "asr_note": _read_asr_note(job_dir),
        }

    def _job_detail_context(app: FastAPI, job_id: str) -> dict:
        job = _job_or_404(app, job_id)
        _decorate_job(job)
        job_dir = _job_dir(app, job_id)
        report = _read_model(job_dir / "report.json", JobReport)
        rails = _clip_rail(app, job)
        registry = candidate_registry(app, job_id)
        # m14-2: intra-stage progress (score/render publish it; the head
        # renders it only while that stage is actually in flight).
        prog = progress_mod.read_progress(job_dir)
        # 2026-12-09 (redesign R1, B2 fix): compute stage rows ONCE —
        # `_head_sig` used to re-run `_stage_rows` on every 2.5 s poll.
        stages = _stage_rows(app, job_id)
        return {
            "job": job,
            "report": report,
            "stages": stages,
            "has_proxy": (job_dir / "proxy.mp4").is_file(),
            # P4: ASR CPU-fallback note (same contract as the head partial).
            "asr_note": _read_asr_note(job_dir),
            # 2026-12-09: signature-gated polling (see _jobs_sig) — the
            # head fragment's RUN/STOP buttons must survive idle polls.
            "head_sig": _head_sig(job, stages, report, prog),
            "progress": prog,
            "clips": rails,
            # m14 addendum: the clip grid is a signature-gated polled
            # region of its own (the head poller disarms when terminal).
            "clips_sig": _clips_sig(rails),
            "registry": registry,
            "locks": lock_state(app),
            # M9g batch panel + M5c gate. 2026-12-07: the gate is now
            # ADJUSTABLE per job — defaults from config + the job-level
            # override file (if any) + the read-only scoring weights.
            "gate": _gate_view(app, job_id),
            # M3d (2026-12-07 audit): per-job ASR knobs (asr_override.json).
            "asr": _asr_view(app, job_id),
            "styles": [
                {"id": sid, "label": s.label}
                for sid, s in app.state.styles.items()
            ],
            "fonts": [f.model_dump() for f in app.state.fonts.fonts],
            "safe_zone_names": sorted(app.state.safe_zones),
            "relative": lambda p: _relative(p, root),
        }

    @app.get("/partials/jobdetail/{job_id}", include_in_schema=False)
    async def job_detail_partial(request: Request, job_id: str):
        """M12 — the polled head fragment (state + pipeline progress, m12-5).
        2026-12-09 R2: served from the LIGHT context — the poll must not
        rebuild the registry/rail/gate it never renders."""
        ctx = _head_context(app, job_id)
        return templates.TemplateResponse(
            request, "partials/jobdetail_head.html", ctx,
        )

    @app.get("/partials/jobdetail_clips/{job_id}", include_in_schema=False)
    async def job_detail_clips_partial(request: Request, job_id: str):
        """m14 addendum — the polled clip-grid fragment. Light context on
        purpose: the grid only needs the job + the clip rail."""
        job = _job_or_404(app, job_id)
        rails = _clip_rail(app, job)
        return templates.TemplateResponse(
            request, "partials/jobdetail_clips.html",
            {"job": job, "clips": rails, "clips_sig": _clips_sig(rails)},
        )

    @app.get("/jobs/{job_id}", include_in_schema=False)
    async def job_page(request: Request, job_id: str):
        return templates.TemplateResponse(
            request, "job_detail.html", _job_detail_context(app, job_id),
        )

    @app.get("/clips/{clip_id}", include_in_schema=False)
    async def clip_page(request: Request, clip_id: str):
        detail = _clip_detail(app, clip_id)
        detail["relative"] = lambda p: _relative(p, root)
        detail["locks"] = lock_state(app)
        # M9g editor context: installed-only pickers (J3) + trim sentence
        # rows + Tier-2 stale reason (M9g-J2, via the public M9e wrapper)
        detail["styles"] = [
            {"id": sid, "label": s.label}
            for sid, s in app.state.styles.items()
        ]
        detail["fonts"] = [f.model_dump() for f in app.state.fonts.fonts]
        detail["safe_zone_names"] = sorted(app.state.safe_zones)
        if "plan" in detail and detail["plan"] is not None:
            detail["sentences"] = _window_sentences(
                app, detail["job_id"], detail["plan"], detail.get("effective_cut")
            )
            try:
                with _conn(app) as conn:
                    detail["preview_reason"] = (
                        rerender_mod.preview_unavailable_reason(
                            clip_id, app.state.cfg, conn
                        )
                    )
            except Exception:
                detail["preview_reason"] = None
        else:
            detail["sentences"] = []
            detail["preview_reason"] = None
        return templates.TemplateResponse(
            request, "clip_detail.html", detail,
        )

    @app.get("/candidates/{job_id}", include_in_schema=False)
    async def candidates_page(request: Request, job_id: str):
        job = _job_or_404(app, job_id)
        registry = candidate_registry(app, job_id)
        return templates.TemplateResponse(
            request, "candidates.html",
            {"job": job, "registry": registry, "locks": lock_state(app)},
        )

    # -- read-only JSON APIs (m9-3 font inventory; style presets) -----------

    @app.get("/api/fonts", include_in_schema=False)
    async def fonts_api():
        fonts: object = app.state.fonts
        entries = [f.model_dump(mode="json") for f in fonts.fonts]
        return {
            "schema_version": fonts.schema_version,
            "fonts": entries,
        }

    @app.get("/api/styles", include_in_schema=False)
    async def styles_api():
        styles: dict[str, StylePreset] = app.state.styles
        return {
            "styles": [
                {"id": sid, "label": s.label, "file": f"assets/styles/{sid}.json"}
                for sid, s in styles.items()
            ]
        }
