"""Read-only routes + shared envelope helpers for the QC dashboard.

UI-RETIREMENT T1a (card ui-retirement-2026-12-12, 2026-12-12): the classic
Jinja PAGES and ``/partials/*`` fragments that used to live here are RETIRED
— the React SPA at ``/ui`` is the only UI. This module now carries:

- ``GET /``            — landing redirect to ``/ui``;
- ``GET /media/{path}`` + the inventory JSON APIs (card KEEP list);
- the pure reader helpers (`_conn`, `_job_or_404`, `_clip_rail`,
  `candidate_registry`, `_gate_view`, …) — the /api/ui JSON lanes build
  their envelopes from THESE, so there is exactly ONE copy of every
  derivation (uispa/uimutate/tabs-successors import them, never fork).

There is no POST/PUT/DELETE route in this module — mutations live in the
POST lanes (``mutations.py``/``runs.py``/…) and the /api/ui mirrors.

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
- **J4 graceful degradation**: missing/corrupted artifacts read as
  "pending/unavailable" (``None``) — the JSON lanes stay readable even
  mid-pipeline or on a half-way job.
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
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import BaseModel, ValidationError

from clipper import overrides
from clipper.db import Database
from clipper.models import (
    CandidatesArtifact,
    ClipPlansArtifact,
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
# Title/time helpers (studio overhaul V2 §2) — the /api/ui job envelopes
# decorate rows with these (ONE copy of the derivation).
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




# ---------------------------------------------------------------------------
# Route registration
# ---------------------------------------------------------------------------


def register(app: FastAPI) -> None:
    """Wire the surviving read-only routes (T1a, card ui-retirement-2026-12-12).

    The classic Jinja PAGES (``/``, ``/jobs/{id}``, ``/clips/{id}``,
    ``/candidates/{id}``) and every ``/partials/*`` fragment are RETIRED —
    the React SPA at ``/ui`` is the only UI. What stays in this module:

    - ``GET /``            — pure landing redirect to ``/ui`` (the front
      door survives; the jobs page does not);
    - ``GET /media/{path}`` — read-only, data-dir-only, Range-capable
      (J1/J2) — the SPA players + download anchors;
    - ``GET /api/fonts`` / ``GET /api/styles`` — inventory JSON (card
      KEEP list).

    The helper functions ABOVE are kept because the JSON lanes
    (``uispa.py``/``uimutate.py``) and the POST service routes build
    their envelopes from the SAME readers — one copy, never a fork.
    """

    @app.get("/", include_in_schema=False)
    async def landing():
        """The old jobs page is gone; the SPA owns the front door now."""
        return RedirectResponse("/ui", status_code=307)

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
