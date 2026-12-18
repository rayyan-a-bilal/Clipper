"""M9g — interactive QC edit channel (docs/spec/m9.md M9g, m9-13).

Service layer for the dashboard mutation routes (`src/clipper/web/
mutations.py`). Implements the card's "dashboard mutations" over the
EXISTING contracts — no M0–M8 stage logic is changed or re-implemented:

- **One worker lock.** Every mutation holds the EXISTING M8 worker lock
  (`worker.worker_lock`) for its full duration — contended lock → the
  clean `WorkerError` refusal (the route answers 409). A service never
  acquires a second lock and never calls `worker.run_job` (the M8b loop
  stays the only runner).
- **Same persistence pattern as M9d `qc_actions`**: file I/O through
  `adapters.qc` (`read_clip_plans` / `write_clip_plans`), `clips`-row
  upsert with `plan_json` + `status`, plan in the `clips` table and the
  same-id plan in `clip_plans.json` ALWAYS updated together.
- **Validate BEFORE the write.** Trim bounds (m9-2, via
  `overrides.effective_cut` — duration bounds, concrete `CutError`, NO clamping),
  caption resolution (m9-9: installed platform bundle + installed font),
  installed style, metadata limits — any failure leaves the on-disk state
  byte-identical.
- **m9-13 one-step undo.** `batch_apply` writes the `QcUndoSnapshot`
  (full before-state `ClipPlan` per affected clip) ATOMICALLY BEFORE it
  touches any plan, replacing any previous snapshot — at most ONE step is
  ever restorable. `undo_qc` restores exactly and removes the file.
  Approve/reject/trim/caption/layout/style/metadata edits do NOT write
  snapshots (card: one-step undo covers the batch-apply surface).
- **Metadata regen (m9-6)** is batch = 1: the EXISTING `METADATA_SYSTEM`
  prompt, `build_metadata_request` (clip-window transcript, never the full
  video transcript), `MetadataResponse` + `validate_metadata`; any LLM
  failure → the deterministic `fallback_metadata` (the job NEVER fails).
  Managed Ollama is entered exactly as M8c `worker_stages._clip_plans`
  does (`managed_ollama` + `adapters.llm.get_llm_client`); `num_predict`
  caps at the M5c 512 (M5c-5 precedent).
"""

from __future__ import annotations

import logging
import shutil
from datetime import datetime
from pathlib import Path

import clipper.adapters.qc as qc
from clipper import prompts, worker
from clipper.adapters import assets as m9_assets
from clipper.adapters import llm as llm_adapters
from clipper.config import Config
from clipper.cuts import CutError
from clipper.db import get_job
from clipper.llm_runtime import managed_ollama
from clipper.manualcrop import ManualCropError, validate_manual_crop
from clipper.metadata import (
    build_metadata_request,
    fallback_metadata,
    validate_metadata,
)
from clipper.models import (
    CaptionOverrides,
    ClipLayoutArtifact,
    ClipMetadata,
    ClipPlan,
    FontInventory,
    FormatPreset,
    JobOverrides,
    LayoutOverrides,
    ManualCrop,
    MetadataResponse,
    QcUndoSnapshot,
    ResolvedCaption,
    ResolvedLayout,
    StylePreset,
    SubjectSelection,
)
from clipper.overrides import effective_cut, resolve_caption, resolve_layout
from clipper.stages.select import METADATA_NUM_PREDICT_CAP
from clipper.subjects import (
    SubjectError,
    candidate_face_tracks,
    resolve_targets,
)
from clipper.tracking import summarize

logger = logging.getLogger("clipper.qc_edits")

__all__ = [
    "QCEditsConflict",
    "QCEditsError",
    "QCEditsNotFound",
    "batch_apply",
    "batch_preview",
    "regenerate_metadata",
    "set_caption_overrides",
    "set_layout_overrides",
    "set_manual_cut",
    "set_style",
    "undo_qc",
]


class QCEditsError(Exception):
    """Edit rejected / service failure (unknown clip/job, validation,
    unknown style/font/platform). `str(error)` carries the concrete
    detail; the route answers 422."""


class QCEditsConflict(Exception):
    """A one-step slot is empty / state conflict (e.g. `undo` with no
    pending snapshot). The route answers 409."""


class QCEditsNotFound(QCEditsError):
    """Unknown clip / job / candidate (no `clips` row, no `jobs` row) —
    the route answers 404 (M9g-J2)."""


# ---------------------------------------------------------------------------
# Shared lookups / persistence (same pattern as M9d `qc_actions`; table
# access goes through the caller's connection only)
# ---------------------------------------------------------------------------


def _job_dir(cfg: Config, job_id: str) -> Path:
    return cfg.resolved_data_dir / "jobs" / job_id


def _clip_from_conn(conn, clip_id: str) -> tuple[str, ClipPlan]:
    """Resolve `(job_id, ClipPlan)` from the `clips` table (the plan is
    the CURRENT state — the edit channel's target)."""
    cursor = conn.cursor()
    cursor.execute(
        "SELECT job_id, plan_json FROM clips WHERE clip_id = ?", (clip_id,)
    )
    row = cursor.fetchone()
    if row is None:
        raise QCEditsNotFound(
            f"unknown clip {clip_id!r}: no row in the clips table (a "
            "completed clip_plans stage or `force-select` creates one)"
        )
    try:
        plan = ClipPlan.model_validate_json(row[1])
    except Exception as exc:
        raise QCEditsError(f"invalid clip row for {clip_id!r}: {exc}") from exc
    return str(row[0]), plan


def _upsert_clip_row(conn, job_id: str, plan: ClipPlan) -> None:
    """Insert or replace the `clips` row (plan_json + status; the two
    store copies stay in lockstep — the M9d `_upsert_clip_row` pattern)."""
    now = datetime.now().isoformat()
    conn.execute(
        """
        INSERT INTO clips (clip_id, job_id, plan_json, status, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(clip_id) DO UPDATE SET
            job_id = excluded.job_id,
            plan_json = excluded.plan_json,
            status = excluded.status,
            updated_at = excluded.updated_at
        """,
        (plan.clip_id, job_id, plan.model_dump_json(), plan.status, now, now),
    )
    conn.commit()


def _replace_plan_in_artifact(job_dir: Path, plan: ClipPlan) -> None:
    """Write `clip_plans.json` with `plan` replacing the same-id entry.

    The clip MUST already be in the artifact (it came from
    `clip_plans.json` / the `clips` row that mirrors it) — a missing
    entry is a concrete error, never a silent append (M9d
    `_set_clip_status` precedent)."""
    artifact = qc.read_clip_plans(job_dir)
    for index, existing in enumerate(artifact.plans):
        if existing.clip_id == plan.clip_id:
            artifact.plans[index] = plan
            break
    else:
        raise QCEditsError(
            f"clip {plan.clip_id!r} is not in "
            f"{job_dir / qc.CLIP_PLANS_FILENAME} — cannot persist the edit"
        )
    qc.write_clip_plans(job_dir, artifact)


def _style_preset(
    style_id: str | None, styles: dict[str, StylePreset] | None
) -> StylePreset | None:
    if style_id is None:
        return None
    if not styles or style_id not in styles:
        raise QCEditsError(
            f"style {style_id!r} is not installed — the style picker "
            f"offers only the assets/styles entries ({sorted(styles or {})})"
        )
    return styles[style_id]


def _check_font(font: str | None, fonts: FontInventory | None) -> None:
    """m9-3: an EXPLICIT clip-layer font must be an INSTALLED family.

    An empty / unavailable inventory cannot validate and is skipped (the
    m9-3 UI rule — installed-only picker — still holds); a set font with
    an empty inventory is refused rather than silently accepted."""
    if not fonts or not fonts.fonts:
        if font is not None:
            raise QCEditsError(
                f"font {font!r} cannot be validated: the assets/fonts "
                "inventory is unavailable"
            )
        return
    families = {f.family for f in fonts.fonts}
    if font is not None and font not in families:
        raise QCEditsError(
            f"font {font!r} is not installed — the font picker offers only "
            f"the assets/fonts inventory ({sorted(families)})"
        )


def _load_job_overrides(job_dir: Path) -> JobOverrides:
    try:
        return m9_assets.read_job_overrides(job_dir)
    except ValueError as exc:
        raise QCEditsError(
            f"cannot validate the edit: job_overrides.json is unreadable "
            f"({exc})"
        ) from exc


def _check_caption_state(
    cfg: Config,
    plan: ClipPlan,
    *,
    styles: dict[str, StylePreset] | None,
    safe_zones: dict,
    job_dir: Path,
) -> None:
    """The RESULTING caption state must resolve (m9-9) — unknown platform
    → the CONCRETE 'platform preset not installed: <name>' error — and the
    effective cut must stay valid (m9-2). Called before the write."""
    preset = _style_preset(plan.style_id, styles)
    job_ovr = _load_job_overrides(job_dir)
    resolve_caption(
        cfg.captions, preset, job_ovr, plan.caption_overrides, safe_zones
    )
    try:
        effective_cut(plan)
    except CutError as exc:
        raise QCEditsError(f"invalid cut for {plan.clip_id}: {exc}") from exc


def check_caption_font(
    caption_overrides: CaptionOverrides | None, fonts: FontInventory | None
) -> None:
    """Public guard for the explicit clip-layer font (m9-3)."""
    _check_font(
        caption_overrides.font if caption_overrides is not None else None,
        fonts,
    )


# ---------------------------------------------------------------------------
# m9-1 / m9-9 / m9-3 (M9g) — caption overrides
# ---------------------------------------------------------------------------


def set_caption_overrides(
    clip_id: str,
    caption_overrides: CaptionOverrides,
    cfg: Config,
    conn,
    *,
    styles: dict[str, StylePreset] | None = None,
    safe_zones: dict | None = None,
    fonts: FontInventory | None = None,
) -> ClipPlan:
    """Set the clip's caption knobs (m9-1) — REPLACES the clip layer
    (`None` keys = inherit from the layer below; "reset to inherit" is
    the all-None object).

    Validation before the write (m9-9 resolution + m9-3 font + m9-2 cut);
    a rejected edit leaves `clip_plans.json` and the `clips` row
    byte-identical."""
    with worker.worker_lock(cfg):
        job_id, plan = _clip_from_conn(conn, clip_id)
        if get_job(conn, job_id) is None:
            raise QCEditsNotFound(f"unknown job {job_id!r} for clip {clip_id!r}")
        updated = plan.model_copy(update={"caption_overrides": caption_overrides})
        _check_font(caption_overrides.font, fonts)
        _check_caption_state(
            cfg,
            updated,
            styles=styles,
            safe_zones=safe_zones or {},
            job_dir=_job_dir(cfg, job_id),
        )
        _replace_plan_in_artifact(_job_dir(cfg, job_id), updated)
        _upsert_clip_row(conn, job_id, updated)
    return updated


# ---------------------------------------------------------------------------
# m9-8 (M9g) — layout knobs
# ---------------------------------------------------------------------------


def set_layout_overrides(
    clip_id: str,
    layout_overrides: LayoutOverrides,
    cfg: Config,
    conn,
    *,
    styles: dict[str, StylePreset] | None = None,
) -> ClipPlan:
    """Set the clip's face/layout knobs (m9-8) — REPLACES the clip layer
    (bounds enforced by the `LayoutOverrides` validators: 0.1..0.95 /
    0.0..1.0). `resolve_layout` (m9-9) must succeed before the write.

    Layout SELECTION (center_crop / face_track / ...) is NOT set here —
    that is m6e's job (the M9 card's layout knobs are the three face-knob
    overrides)."""
    with worker.worker_lock(cfg):
        job_id, plan = _clip_from_conn(conn, clip_id)
        if get_job(conn, job_id) is None:
            raise QCEditsNotFound(f"unknown job {job_id!r} for clip {clip_id!r}")
        updated = plan.model_copy(
            update={"layout_overrides": layout_overrides}
        )
        preset = _style_preset(updated.style_id, styles)
        job_dir = _job_dir(cfg, job_id)
        resolve_layout(
            cfg.faces, preset, _load_job_overrides(job_dir),
            updated.layout_overrides,
        )
        try:
            effective_cut(updated)
        except CutError as exc:
            raise QCEditsError(f"invalid cut for {clip_id}: {exc}") from exc
        _replace_plan_in_artifact(job_dir, updated)
        _upsert_clip_row(conn, job_id, updated)
    return updated


def set_clip_format(
    clip_id: str,
    format: FormatPreset | str,
    cfg: Config,
    conn,
) -> ClipPlan:
    """Set the clip's output-format preset (Q4, quickclip card).

    REPLACES the clip's `format` field. The change dirties the LAYOUT
    render pass (``overrides.dirty_set``) — the user applies it with the
    existing rerender flow ("style / layout saved (re-render to apply)"),
    no new mutation family. Unknown presets raise QCEditsError."""
    try:
        fmt = FormatPreset(format)
    except ValueError as exc:
        raise QCEditsError(
            f"unknown format {format!r} — expected one of "
            + ", ".join(f.value for f in FormatPreset)
        ) from exc
    with worker.worker_lock(cfg):
        job_id, plan = _clip_from_conn(conn, clip_id)
        if get_job(conn, job_id) is None:
            raise QCEditsNotFound(
                f"unknown job {job_id!r} for clip {clip_id!r}"
            )
        if plan.format == fmt:
            return plan
        updated = plan.model_copy(update={"format": fmt})
        _replace_plan_in_artifact(_job_dir(cfg, job_id), updated)
        _upsert_clip_row(conn, job_id, updated)
    return updated


# ---------------------------------------------------------------------------
# m9-9 (M9g) — style preset
# ---------------------------------------------------------------------------


def set_style(
    clip_id: str,
    style_id: str | None,
    cfg: Config,
    conn,
    *,
    styles: dict[str, StylePreset] | None = None,
    safe_zones: dict | None = None,
    fonts: FontInventory | None = None,
) -> ClipPlan:
    """Set (or clear, `style_id=None`) the clip's style preset (m9-9).

    `style_id` must be an INSTALLED style — otherwise a concrete
    QCEditsError (the picker offers installed styles only). With a style
    set the result must resolve (its platform bundle must be installed)."""
    with worker.worker_lock(cfg):
        job_id, plan = _clip_from_conn(conn, clip_id)
        if get_job(conn, job_id) is None:
            raise QCEditsNotFound(f"unknown job {job_id!r} for clip {clip_id!r}")
        updated = plan.model_copy(update={"style_id": style_id})
        job_dir = _job_dir(cfg, job_id)
        _check_caption_state(
            cfg,
            updated,
            styles=styles,
            safe_zones=safe_zones or {},
            job_dir=job_dir,
        )
        font = updated.caption_overrides.font if updated.caption_overrides else None
        _check_font(font, fonts)
        _replace_plan_in_artifact(job_dir, updated)
        _upsert_clip_row(conn, job_id, updated)
    return updated


# ---------------------------------------------------------------------------
# m9-2 (M9g) — manual trims
# ---------------------------------------------------------------------------


def set_manual_cut(
    clip_id: str,
    manual_start: float,
    manual_end: float,
    cfg: Config,
    conn,
) -> ClipPlan:
    """Trim the clip (m9-2): set `manual_start` / `manual_end`.

    Validated through `overrides.effective_cut` (start < end, duration bounds,
    NO clamping) — the CONCRETE `CutError` text ("too short: 14.880s <
    15.0s" / "too long: ..." / "inverted cut: ...") is surfaced verbatim
    as `QCEditsError`; on failure NOTHING is written (plan byte-identical).
    Re-render is a separate `rerender CLIP_ID` step (m9-5 matrix:
    `trim` → mezzanine → audio → ASS → compose → thumbnail)."""
    with worker.worker_lock(cfg):
        job_id, plan = _clip_from_conn(conn, clip_id)
        if get_job(conn, job_id) is None:
            raise QCEditsNotFound(f"unknown job {job_id!r} for clip {clip_id!r}")
        updated = plan.model_copy(
            update={"manual_start": manual_start, "manual_end": manual_end}
        )
        try:
            effective_cut(updated)
        except CutError as exc:
            raise QCEditsError(str(exc)) from exc
        job_dir = _job_dir(cfg, job_id)
        _replace_plan_in_artifact(job_dir, updated)
        _upsert_clip_row(conn, job_id, updated)
    return updated


# ---------------------------------------------------------------------------
# G4 (manual-crop card) — human crop-window overrides
# ---------------------------------------------------------------------------


def set_manual_crop(
    clip_id: str,
    manual: ManualCrop | None,
    cfg: Config,
    conn,
) -> ClipPlan:
    """Set (or clear, ``manual=None``) the clip's human crop-window
    override (G4, manual-crop card §G4 lane verdicts 1–2).

    The trim-lane setter discipline: ``worker_lock``, validate BEFORE
    any write (a rejected edit leaves `clip_plans.json` and the `clips`
    row byte-identical), then artifact + DB row under the lock. The pure
    `manualcrop.validate_manual_crop` runs with the DURATION BOUND the
    G1 verdict 4 reserved for this mirror — the clip's EFFECTIVE-CUT
    length (windows are clip-relative); a clip with an invalid cut
    refuses exactly like `set_manual_cut` does. `ManualCropError` →
    `QCEditsError` with the text VERBATIM (the existing dispatcher
    answers 422; no new exception type joins it). Re-render is a
    separate step — the G4 mirror enqueues the existing rerender task."""
    with worker.worker_lock(cfg):
        job_id, plan = _clip_from_conn(conn, clip_id)
        if get_job(conn, job_id) is None:
            raise QCEditsNotFound(f"unknown job {job_id!r} for clip {clip_id!r}")
        updated = plan.model_copy(update={"manual_crop": manual})
        try:
            _cut_start, cut_end = effective_cut(updated)
        except CutError as exc:
            raise QCEditsError(str(exc)) from exc
        if manual is not None and manual.windows:
            try:
                validate_manual_crop(
                    manual, duration_s=cut_end - _cut_start
                )
            except ManualCropError as exc:
                raise QCEditsError(str(exc)) from exc
        _replace_plan_in_artifact(_job_dir(cfg, job_id), updated)
        _upsert_clip_row(conn, job_id, updated)
    return updated


# ---------------------------------------------------------------------------
# UR-4a (subject-track card) — human SUBJECT selection setter
# ---------------------------------------------------------------------------


def set_selection(
    clip_id: str,
    selection: SubjectSelection | None,
    cfg: Config,
    conn,
) -> ClipPlan:
    """Persist the user's SUBJECT selection (UR-4a lane verdict 1 — the
    `subject` setter beside the trim/manual-crop setters).

    The trim-lane setter discipline: ``worker_lock``, validate BEFORE
    any write (a rejected selection leaves `clip_plans.json` and the
    `clips` row byte-identical), then artifact + DB row under the lock.
    Validation reads the clip's OWN `layout.json`:

    - missing artifact → a concrete `QCEditsError` ("run the layout
      stage first") — never a silent "no tracks";
    - candidates absent/empty → the honest D-ST-4 message naming the
      subject detector + the model install;
    - unknown / duplicate track id + the prompt refusal → the
      `SubjectError` text VERBATIM via `QCEditsError` (the
      ManualCropError precedent; no new exception type joins the 422
      dispatcher);
    - duration bound = the clip's EFFECTIVE-CUT length (G1 verdict 4).

    `None` IS the clear path: the plan's `selection` goes back to unset
    (an empty `SubjectSelection` normalizes to the same state), and the
    rerender dirty token fires exactly like every other clear.
    Re-render is a separate step — the mirror enqueues the existing
    rerender task."""
    with worker.worker_lock(cfg):
        job_id, plan = _clip_from_conn(conn, clip_id)
        if get_job(conn, job_id) is None:
            raise QCEditsNotFound(f"unknown job {job_id!r} for clip {clip_id!r}")

        # Unset spellings all mean "clear" (D-MC-4 idiom): persist None,
        # so the artifact never carries two spellings of "automatic".
        if selection is not None and (
            not selection.track_ids and selection.prompt is None
        ):
            selection = None

        updated = plan.model_copy(update={"selection": selection})
        try:
            _cut_start, cut_end = effective_cut(updated)
        except CutError as exc:
            raise QCEditsError(str(exc)) from exc

        if selection is not None:
            artifact = _read_selection_artifact(cfg, job_id, clip_id)
            _validate_selection(updated, selection, artifact, cut_end - _cut_start)

        _replace_plan_in_artifact(_job_dir(cfg, job_id), updated)
        _upsert_clip_row(conn, job_id, updated)
    return updated


def _read_selection_artifact(
    cfg: Config, job_id: str, clip_id: str
) -> ClipLayoutArtifact:
    """UR-4a verdict 1: the clip's OWN layout artifact or a concrete,
    honest failure — a missing stage and a missing model are DIFFERENT
    sentences (D-ST-4 honesty)."""
    path = _job_dir(cfg, job_id) / "clips" / clip_id / "layout.json"
    if not path.is_file():
        raise QCEditsError(
            f"clip {clip_id!r} has no layout artifact — "
            "run the layout stage first"
        )
    try:
        return ClipLayoutArtifact.model_validate_json(
            path.read_text(encoding="utf-8")
        )
    except Exception as exc:  # noqa: BLE001 — malformed → 422 verbatim
        raise QCEditsError(
            f"invalid layout artifact for clip {clip_id!r}: {exc}"
        ) from exc


def _validate_selection(
    plan: ClipPlan,
    selection: SubjectSelection,
    artifact: ClipLayoutArtifact,
    duration_s: float,
) -> None:
    """UR-4a verdict 1: the honest D-ST-4 gate + the SubjectError
    surface, REUSED from the pure resolver (the ONE copy of the
    vocabulary — unknown/duplicate ids + the prompt refusal carry the
    EXACT core text, the ManualCropError-verbatim precedent)."""
    if artifact.candidates is not None and len(artifact.candidates) == 0:
        # CF-3 (D-CF-3-2): the detector RAN and found ZERO subjects —
        # its OWN honest sentence (the model-install message would be
        # a lie in this state).
        raise QCEditsError(
            f"clip {plan.clip_id!r} has no candidate tracks — the "
            "subject detector ran for this clip and detected no "
            "subjects; re-layout the job to run detection again"
        )
    if not artifact.candidates:
        raise QCEditsError(
            f"clip {plan.clip_id!r} has no persisted candidate tracks — "
            "the subject detector has not run for this clip (the model "
            "at `subjects.model_path` is not installed: run "
            "`bash scripts/install_models.sh`, then re-layout the job)"
        )
    try:
        tracks = candidate_face_tracks(artifact.candidates)
        summary = summarize(
            tracks,
            max(1, int(round(duration_s * artifact.native_fps))),
            artifact.source_width,
            artifact.source_height,
        )
        resolve_targets(
            tracks, summary, selection, [], duration_s=duration_s
        )
    except SubjectError as exc:
        raise QCEditsError(str(exc)) from exc


# ---------------------------------------------------------------------------
# m9-6 (M9g) — metadata regen (batch = 1, fallback, never fails the job)
# ---------------------------------------------------------------------------


def _clip_window_transcript(
    job_id: str,
    plan: ClipPlan,
    cfg: Config,
    conn,
) -> str:
    """Transcript of the CLIP WINDOW only (sentences overlapping
    `[start, end]`) — the M5c-5 / M9d rule, never the full transcript."""
    del conn
    try:
        cut_start, cut_end = effective_cut(plan)
    except CutError:
        cut_start, cut_end = plan.start, plan.end
    sentences = qc.read_sentences(_job_dir(cfg, job_id))
    in_window = [
        s for s in sentences.sentences if s.start < cut_end and s.end > cut_start
    ]
    return " ".join(s.text for s in in_window)


def _metadata_llm(
    cfg: Config,
    clip_id: str,
    transcript: str,
    niche: str,
    duration_s: float,
) -> ClipMetadata:
    """ONE metadata request for a single clip (batch = 1, m9-6).

    The existing `METADATA_SYSTEM` prompt + `build_metadata_request`
    (clip-window transcript only — whitelisted keys, never the full video
    transcript) + `MetadataResponse` / `validate_metadata` (validated
    against `[clip_id]` — the clip's `clip_id` IS the metadata key;
    ClipPlan carries no cand_id, M5c dropped it).

    `LLMError` / `ValueError` propagate — `regenerate_metadata` falls
    back to the deterministic metadata (the job NEVER fails, M5c-5 rule).
    Module-level so the CPU-only tests patch `clipper.qc_edits.
    _metadata_llm`."""
    request_json = build_metadata_request(
        [
            {
                "cand_id": clip_id,
                "transcript": transcript,
                "niche": niche,
                "duration_s": round(duration_s, 3),
            }
        ]
    )
    with managed_ollama(cfg) as base_url:
        client = llm_adapters.get_llm_client(cfg, base_url)
        _cap_num_predict(client)
        response = client.generate_json(
            prompts.METADATA_SYSTEM, request_json, MetadataResponse
        )
    return _validated_item(response, clip_id)


def _cap_num_predict(client) -> None:
    """Cap the metadata request's `num_predict` at the M5c 512 (same
    guard as `stages.select._cap_metadata_num_predict`)."""
    current = getattr(client, "num_predict", None)
    if isinstance(current, int) and not isinstance(current, bool):
        client.num_predict = min(current, METADATA_NUM_PREDICT_CAP)


def _validated_item(response: MetadataResponse, clip_id: str) -> ClipMetadata:
    items = validate_metadata(response, [clip_id])
    return items[0]


def _duration_s(plan: ClipPlan) -> float:
    """The clip's own duration (effective cut when valid, else the plan
    bounds) — carried in the m9-6 request payload like M5c."""
    try:
        start, end = effective_cut(plan)
    except CutError:
        start, end = plan.start, plan.end
    return end - start


def regenerate_metadata(
    clip_id: str,
    cfg: Config,
    conn,
) -> dict:
    """Regenerate ONE clip's metadata (m9-6, batch = 1).

    - the LLM path is the EXISTING `METADATA_SYSTEM` prompt +
      `build_metadata_request` + `MetadataResponse` / `validate_metadata`;
    - ANY LLM failure → the deterministic `fallback_metadata` (the job
      NEVER fails; `source="fallback"` + `fallback_reason` reported);
    - on success the plan's `title` / `hook_overlay` / `description` /
      `hashtags` are replaced and both store copies updated.

    Returns a summary dict: `clip_id`, `job_id`, `source`,
    `fallback_reason`."""
    with worker.worker_lock(cfg):
        job_id, plan = _clip_from_conn(conn, clip_id)
        job = get_job(conn, job_id)
        if job is None:
            raise QCEditsError(f"unknown job {job_id!r} for clip {clip_id!r}")
        niche = job.get("niche") or ""
        transcript = _clip_window_transcript(job_id, plan, cfg, conn)

        source = "llm"
        fallback_reason: str | None = None
        try:
            item = _metadata_llm(cfg, clip_id, transcript, niche, _duration_s(plan))
        except (llm_adapters.LLMError, ValueError) as exc:
            logger.warning(
                "metadata regen for %s failed (%s) — deterministic "
                "fallback metadata; the job does NOT fail (m9-6)",
                clip_id,
                exc,
            )
            source = "fallback"
            fallback_reason = str(exc)
            item = fallback_metadata(clip_id, transcript, niche)

        updated = plan.model_copy(
            update={
                "title": item.title,
                "hook_overlay": item.hook_overlay,
                "description": item.description,
                "hashtags": list(item.hashtags),
            }
        )
        job_dir = _job_dir(cfg, job_id)
        _replace_plan_in_artifact(job_dir, updated)
        _upsert_clip_row(conn, job_id, updated)
    return {
        "clip_id": clip_id,
        "job_id": job_id,
        "source": source,
        "fallback_reason": fallback_reason,
    }


# ---------------------------------------------------------------------------
# m9-13 (M9g) — batch apply + one-step undo
# ---------------------------------------------------------------------------


def _batch_updates(
    plan: ClipPlan,
    style_id: str | None,
    caption_overrides: CaptionOverrides | None,
    layout_overrides: LayoutOverrides | None,
) -> ClipPlan:
    """The batch BEFORE -> AFTER rule (M9g-J1; shared by `batch_preview`
    and `batch_apply` so the diff is EXACTLY what lands):

    - `style_id` is ALWAYS applied (the picker's "inherit" clears it);
    - `caption_overrides` (non-None) REPLACES the clip's caption layer;
    - `layout_overrides` (non-None) REPLACES the clip's layout layer."""
    update: dict = {"style_id": style_id}
    if caption_overrides is not None:
        update["caption_overrides"] = caption_overrides
    if layout_overrides is not None:
        update["layout_overrides"] = layout_overrides
    return plan.model_copy(update=update)


def _validate_batch_clip(
    cfg: Config,
    plan: ClipPlan,
    job_dir: Path,
    *,
    styles: dict[str, StylePreset] | None,
    fonts: FontInventory | None,
    safe_zones: dict,
) -> None:
    """Resulting state must resolve (m9-9 caption + m9-8 layout + m9-3
    font) and the cut must stay valid (m9-2) — called BEFORE any write."""
    preset = _style_preset(plan.style_id, styles)
    job_ovr = _load_job_overrides(job_dir)
    resolve_caption(
        cfg.captions, preset, job_ovr, plan.caption_overrides, safe_zones
    )
    resolve_layout(
        cfg.faces, preset, job_ovr, plan.layout_overrides,
    )
    _check_font(
        plan.caption_overrides.font if plan.caption_overrides else None,
        fonts,
    )
    try:
        effective_cut(plan)
    except CutError as exc:
        raise QCEditsError(f"invalid cut for {plan.clip_id}: {exc}") from exc


def _clip_diff(
    cfg: Config,
    job_dir: Path,
    before: ClipPlan,
    after: ClipPlan,
    styles: dict[str, StylePreset] | None,
    safe_zones: dict,
) -> dict:
    """One clip's resolved before/after diff (value + winning layer per
    key — the batch-apply diff table renders exactly this)."""
    job_ovr = _load_job_overrides(job_dir)

    def _resolved(plan: ClipPlan) -> tuple[ResolvedCaption, ResolvedLayout]:
        preset = _style_preset(plan.style_id, styles)
        return (
            resolve_caption(
                cfg.captions, preset, job_ovr, plan.caption_overrides, safe_zones
            ),
            resolve_layout(cfg.faces, preset, job_ovr, plan.layout_overrides),
        )

    cap_b, lay_b = _resolved(before)
    cap_a, lay_a = _resolved(after)

    def _key_diff(resolved_b, resolved_a) -> dict:
        # class-level model_fields (instance access is deprecated, Pydantic 2.11+)
        keys = [k for k in type(resolved_b).model_fields if k != "sources"]
        out: dict = {}
        for key in keys:
            b, a = getattr(resolved_b, key), getattr(resolved_a, key)
            out[key] = {
                "before": b,
                "after": a,
                "before_source": resolved_b.sources.get(key),
                "after_source": resolved_a.sources.get(key),
                "changed": b != a,
            }
        return out

    return {
        "clip_id": before.clip_id,
        "style": {
            "before": before.style_id,
            "after": after.style_id,
            "changed": before.style_id != after.style_id,
        },
        "caption": _key_diff(cap_b, cap_a),
        "layout": _key_diff(lay_b, lay_a),
    }


def batch_preview(
    job_id: str,
    clip_ids: list[str],
    style_id: str | None,
    caption_overrides: CaptionOverrides | None,
    layout_overrides: LayoutOverrides | None,
    cfg: Config,
    conn,
    *,
    styles: dict[str, StylePreset] | None = None,
    safe_zones: dict | None = None,
) -> dict:
    """PHASE 1 of the batch edit (M9g-J2): the per-clip, per-key BEFORE /
    AFTER RESOLVED diff (m9-9 provenance — value + winning layer for both
    states). PURE: reads the `clips` rows, calls the M9b resolvers;
    ZERO writes, ZERO worker lock (the confirm phase holds the lock on
    its own write). Raises `QCEditsNotFound` (unknown job/clip),
    `QCEditsError` (empty selection) and the CONCRETE validation error
    (unknown platform/style — the diff must not render for an invalid
    target state)."""
    if get_job(conn, job_id) is None:
        raise QCEditsNotFound(f"unknown job {job_id!r}")
    if not clip_ids:
        raise QCEditsError("no clips selected — pick at least one clip")
    job_dir = _job_dir(cfg, job_id)
    safe_zones = safe_zones or {}
    clips_out: list[dict] = []
    for clip_id in clip_ids:
        row_job, plan = _clip_from_conn(conn, clip_id)
        if row_job != job_id:
            raise QCEditsNotFound(
                f"clip {clip_id!r} belongs to job {row_job!r}, not {job_id!r}"
            )
        after = _batch_updates(
            plan, style_id, caption_overrides, layout_overrides
        )
        _validate_batch_clip(
            cfg, after, job_dir,
            styles=styles, fonts=None, safe_zones=safe_zones,
        )
        clips_out.append(
            _clip_diff(cfg, job_dir, plan, after, styles, safe_zones)
        )
    return {"job_id": job_id, "clips": clips_out}


def batch_apply(
    job_id: str,
    clip_ids: list[str],
    style_id: str | None,
    caption_overrides: CaptionOverrides | None,
    layout_overrides: LayoutOverrides | None,
    cfg: Config,
    conn,
    *,
    styles: dict[str, StylePreset] | None = None,
    fonts: FontInventory | None = None,
    safe_zones: dict | None = None,
) -> dict:
    """PHASE 2 of the batch edit (M9g-J2 — m9-13): confirm the apply.

    Order is the m9-13 contract: (1) collect the full BEFORE-state plans
    and (2) validate the AFTER state (m9-9 / m9-8 / m9-3 / m9-2 —
    failure writes NOTHING), (3) write the `QcUndoSnapshot` ATOMICALLY
    (replacing any previous snapshot — one step only), (4) only then
    write the updated plans (artifact entry replaced + `clips` row
    upserted, in lockstep). Everything under the EXISTING worker lock."""
    with worker.worker_lock(cfg):
        if get_job(conn, job_id) is None:
            raise QCEditsNotFound(f"unknown job {job_id!r}")
        if not clip_ids:
            raise QCEditsError("no clips selected — pick at least one clip")
        job_dir = _job_dir(cfg, job_id)
        safe_zones = safe_zones or {}

        befores: list[ClipPlan] = []
        afters: list[ClipPlan] = []
        for clip_id in clip_ids:
            row_job, plan = _clip_from_conn(conn, clip_id)
            if row_job != job_id:
                raise QCEditsNotFound(
                    f"clip {clip_id!r} belongs to job {row_job!r}, not {job_id!r}"
                )
            after = _batch_updates(
                plan, style_id, caption_overrides, layout_overrides
            )
            _validate_batch_clip(
                cfg, after, job_dir,
                styles=styles, fonts=fonts, safe_zones=safe_zones,
            )
            befores.append(plan)
            afters.append(after)

        # (3) snapshot FIRST — atomic, replaces any previous snapshot
        snapshot = QcUndoSnapshot(
            job_id=job_id,
            created_at=datetime.now().isoformat(),
            action="batch_apply",
            clips={p.clip_id: p for p in befores},
        )
        qc.write_qc_undo(job_dir, snapshot)

        # (4) apply: artifact entries replaced + rows upserted, together
        artifact = qc.read_clip_plans(job_dir)
        by_id = {p.clip_id: p for p in afters}
        applied: set[str] = set()
        for index, existing in enumerate(artifact.plans):
            if existing.clip_id in by_id:
                artifact.plans[index] = by_id[existing.clip_id]
                applied.add(existing.clip_id)
        missing = sorted(set(by_id) - applied)
        if missing:
            raise QCEditsNotFound(
                f"clip(s) {missing} are not in "
                f"{job_dir / qc.CLIP_PLANS_FILENAME} — cannot batch-apply "
                "(row and artifact must agree — m9-13 restore relies on it)"
            )
        qc.write_clip_plans(job_dir, artifact)
        for plan in afters:
            _upsert_clip_row(conn, job_id, plan)

    return {
        "job_id": job_id,
        "applied": [p.clip_id for p in afters],
        "snapshot": str(job_dir / qc.QC_UNDO_FILENAME),
    }


def undo_qc(
    job_id: str,
    cfg: Config,
    conn,
) -> dict:
    """m9-13 ONE-STEP undo — restore the stored `QcUndoSnapshot`
    EXACTLY (full before-state plans: both store copies), then remove
    the snapshot file. A second undo (or a corrupt / foreign snapshot)
    → `QCEditsConflict` (route → 409); a missing one is the same —
    NEVER a partial restore. Under the existing worker lock."""
    with worker.worker_lock(cfg):
        if get_job(conn, job_id) is None:
            raise QCEditsNotFound(f"unknown job {job_id!r}")
        job_dir = _job_dir(cfg, job_id)
        try:
            snapshot = qc.read_qc_undo(job_dir)
        except ValueError as exc:
            raise QCEditsConflict(str(exc)) from exc
        if snapshot is None:
            raise QCEditsConflict(
                f"no pending QC edit for job {job_id!r} — `batch-apply` "
                "confirm writes the one-step snapshot first"
            )
        artifact = qc.read_clip_plans(job_dir)
        restored: set[str] = set()
        for index, existing in enumerate(artifact.plans):
            if existing.clip_id in snapshot.clips:
                artifact.plans[index] = snapshot.clips[existing.clip_id]
                restored.add(existing.clip_id)
        missing = sorted(set(snapshot.clips) - restored)
        if missing:
            raise QCEditsError(
                f"cannot undo: clip(s) {missing} no longer in "
                f"{job_dir / qc.CLIP_PLANS_FILENAME} — refusing a partial "
                "restore (m9-13)"
            )
        for clip_id in sorted(snapshot.clips):
            _upsert_clip_row(conn, job_id, snapshot.clips[clip_id])
        qc.write_clip_plans(job_dir, artifact)
        qc.remove_qc_undo(job_dir)
    return {"job_id": job_id, "restored": sorted(snapshot.clips)}


# ---------------------------------------------------------------------------
# Clip deletion (2026-12-08 — user: "a way to delete clips after we
# download them"): remove a clip once its files are no longer needed.
# ---------------------------------------------------------------------------


def delete_clip(
    clip_id: str,
    cfg: Config,
    conn,
    *,
    purge_files: bool = True,
) -> str:
    """Delete one clip for good. Returns the owning `job_id`.

    Removes the `clips` row and — by default — the clip's artifact
    directory `<data>/jobs/<job>/clips/<clip_id>/` (renders, version
    history, thumbnail, mezzanine, captions). The SOURCE video, transcript,
    candidate registry and every OTHER clip are untouched; a deleted clip
    simply disappears from the job's clip rail (re-running the pipeline
    does NOT resurrect it — selection artifacts keep their own record).

    Refuses (`QCEditsConflict`) while the clip has an unfinished outbox
    post (`pending` / `scheduled` / `posting`) — cancel those first; a
    published / cancelled / failed / dry-run post does not block.

    Runs under the worker lock like every other mutation (contended lock
    → clean `WorkerError` → the route answers 409).
    """
    with worker.worker_lock(cfg):
        cursor = conn.cursor()
        cursor.execute(
            "SELECT job_id FROM clips WHERE clip_id = ?", (clip_id,)
        )
        row = cursor.fetchone()
        if row is None:
            raise QCEditsNotFound(
                f"unknown clip {clip_id!r}: no row in the clips table"
            )
        job_id = str(row[0]) if row[0] is not None else ""
        cursor.execute(
            "SELECT COUNT(*) FROM posts WHERE clip_id = ? "
            "AND state IN ('pending', 'scheduled', 'posting')",
            (clip_id,),
        )
        active = int(cursor.fetchone()[0])
        if active:
            raise QCEditsConflict(
                f"clip {clip_id!r} has {active} unfinished post(s) in the "
                "outbox — cancel them before deleting the clip"
            )
        cursor.execute("DELETE FROM clips WHERE clip_id = ?", (clip_id,))
        conn.commit()
        if purge_files and job_id:
            clip_dir = _job_dir(cfg, job_id) / "clips" / clip_id
            if clip_dir.is_dir():
                shutil.rmtree(clip_dir)
        logger.info(
            "deleted clip %s (job %s, files purged=%s)", clip_id, job_id, purge_files
        )
    return job_id


# ---------------------------------------------------------------------------
# Job deletion (2026-12-08 — user: "a way to delete jobs as well cleanly"):
# the delete_clip precedent one level up — every row of the job, its
# artifact tree, its export set, and its downloaded source.
# ---------------------------------------------------------------------------


def delete_job(
    job_id: str,
    cfg: Config,
    conn,
    *,
    purge_files: bool = True,
) -> None:
    """Delete one job for good.

    Removes EVERY row belonging to the job — `jobs`, `clips`, `stages`,
    `candidates`, `job_reports`, and the job's clips' `posts` — and by
    default the artifact tree `<data>/jobs/<job_id>/`, the export set
    `<data>/exports/<job_id>/`, and the DOWNLOADED SOURCE file. The source
    is purged only when it lives under the configured sources dir
    (containment guard — a `source_path` pointing anywhere else is never
    touched); that is safe because `jobs.content_hash` is UNIQUE
    (migration v2): one source file belongs to at most one job.

    Refuses (`QCEditsConflict`) while ANY of the job's clips has an
    unfinished outbox post (`pending` / `scheduled` / `posting`) — cancel
    those first; published / cancelled / failed / dry-run posts do not
    block (they are deleted with the job).

    Runs under the worker lock like every other mutation (contended lock
    → clean `WorkerError` → the route answers 409). A job whose pipeline
    is actually running holds that same lock, so it cannot be deleted
    mid-run either.
    """
    from clipper.sources import (
        sources_dir,  # local: avoids an import cycle at module load
    )

    with worker.worker_lock(cfg):
        cursor = conn.cursor()
        cursor.execute(
            "SELECT source_path FROM jobs WHERE job_id = ?", (job_id,)
        )
        row = cursor.fetchone()
        if row is None:
            raise QCEditsNotFound(
                f"unknown job {job_id!r}: no row in the jobs table"
            )
        source_path = str(row[0]) if row[0] is not None else ""

        cursor.execute(
            "SELECT clip_id FROM clips WHERE job_id = ?", (job_id,)
        )
        clip_ids = [str(r[0]) for r in cursor.fetchall() if r[0] is not None]
        if clip_ids:
            placeholders = ",".join("?" * len(clip_ids))
            cursor.execute(
                "SELECT COUNT(*) FROM posts "
                f"WHERE clip_id IN ({placeholders}) "
                "AND state IN ('pending', 'scheduled', 'posting')",
                clip_ids,
            )
            active = int(cursor.fetchone()[0])
            if active:
                raise QCEditsConflict(
                    f"job {job_id!r} has {active} unfinished post(s) in the "
                    "outbox — cancel them before deleting the job"
                )
            cursor.execute(
                f"DELETE FROM posts WHERE clip_id IN ({placeholders})",
                clip_ids,
            )
        cursor.execute("DELETE FROM clips WHERE job_id = ?", (job_id,))
        cursor.execute("DELETE FROM candidates WHERE job_id = ?", (job_id,))
        cursor.execute("DELETE FROM stages WHERE job_id = ?", (job_id,))
        cursor.execute("DELETE FROM job_reports WHERE job_id = ?", (job_id,))
        cursor.execute("DELETE FROM jobs WHERE job_id = ?", (job_id,))
        conn.commit()

        if purge_files:
            job_dir = _job_dir(cfg, job_id)
            if job_dir.is_dir():
                shutil.rmtree(job_dir)
            exports_dir = cfg.resolved_data_dir / "exports" / job_id
            if exports_dir.is_dir():
                shutil.rmtree(exports_dir)
            if source_path:
                src = Path(source_path)
                sroot = sources_dir(cfg)
                try:
                    inside = src.resolve().is_relative_to(sroot)
                except OSError:
                    inside = False
                if inside:
                    src.unlink(missing_ok=True)
        logger.info(
            "deleted job %s (%d clip row(s), files purged=%s)",
            job_id, len(clip_ids), purge_files,
        )
