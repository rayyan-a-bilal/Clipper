"""Shared mutation service halves (M9g heritage → UI-retirement T1b).

HISTORY: this file was the M9g HTMX mutation-route lane (docs/spec/m9.md
M9g). UI-RETIREMENT T1b (card ui-retirement-2026-12-12, 2026-12-12)
DELETED every classic POST route and the flash-fragment error contract —
the React SPA's `/api/ui/*` JSON mirrors (``web/uimutate.py``) are the
ONLY mutation surface.

What SURVIVES here is the ONE copy of the mutation plumbing the mirrors
consume (the card's KEEP list — "the ROUTES go, the services stay"):

- the form-coercion helpers (``_bool``/``_int``/``_float``/``_choice`` —
  the JSON body flattens INTO this classic string vocabulary, R5 rule:
  never a second knob parser beside it),
- ``_caption_from_data`` / ``_layout_from_data`` (all 20 caption + 3
  layout knobs, bounds via the pydantic models),
- the ``apply_*`` service halves (caption / layout / job-format /
  force-select) — validation included, so a mirror can never drift,
- ``_current_clip_layer`` / ``_picker_state`` (shared read state).
"""

from __future__ import annotations

from fastapi import FastAPI
from pydantic import ValidationError

from clipper import qc_actions, qc_edits
from clipper.models import (
    CaptionOverrides,
    ClipPlan,
    FormatPreset,
    LayoutOverrides,
    ManualCrop,
    ManualCropWindow,
    SubjectSelection,
)

from . import routes as ro

#: The allowed output-format vocabulary — DERIVED FROM THE ENUM (S4a,
#: D-S4a-1): one source, no drifting hardcoded tuples.
_FORMAT_VALUES = tuple(f.value for f in FormatPreset)

# Caption knobs by parse kind (m9-1 field set — mirrors CaptionOverrides).
_CAPTION_INT = (
    "size",
    "margin_v",
    "margin_l",
    "margin_r",
    "safe_top",
    "safe_right",
    "max_words",
    "max_line_chars",
    "max_lines",
    "outline",
    "shadow",
)
_CAPTION_BOOL = ("enabled", "hook_enabled", "bold", "karaoke")
_CAPTION_CHOICE = (
    ("burn_in", ("full", "captions_only", "none")),
    ("safe_zone_platform", ("tiktok", "shorts", "reels", "none")),
)
_CAPTION_TEXT = ("primary", "highlight", "font")


def _bool(data: dict, key: str) -> bool | None:
    value = (data.get(key) or "").strip()
    if value == "":
        return None
    if value in ("true", "on", "1", "yes"):
        return True
    if value in ("false", "off", "0", "no"):
        return False
    raise qc_edits.QCEditsError(f"{key} must be true/false (got {value!r})")


def _int(data: dict, key: str) -> int | None:
    value = (data.get(key) or "").strip()
    if value == "":
        return None
    try:
        return int(value)
    except ValueError as exc:
        raise qc_edits.QCEditsError(
            f"{key} must be an integer (got {value!r})"
        ) from exc


def _float(data: dict, key: str) -> float | None:
    value = (data.get(key) or "").strip()
    if value == "":
        return None
    try:
        return float(value)
    except ValueError as exc:
        raise qc_edits.QCEditsError(f"{key} must be a number (got {value!r})") from exc


def _choice(data: dict, key: str, allowed: tuple[str, ...]) -> str | None:
    value = (data.get(key) or "").strip()
    if value == "":
        return None
    if value not in allowed:
        raise qc_edits.QCEditsError(
            f"{key} must be one of {list(allowed)} (got {value!r})"
        )
    return value


def _caption_from_data(data: dict) -> CaptionOverrides:
    """All 20 caption knobs from the form (empty = `None` = inherit).

    Bounds/Literal/colour validation is the `CaptionOverrides` model's job
    (M9a) — a `ValidationError` becomes a concrete 422 in the handler."""
    fields: dict = {}
    for key in _CAPTION_INT:
        fields[key] = _int(data, key)
    for key in _CAPTION_BOOL:
        fields[key] = _bool(data, key)
    for key, allowed in _CAPTION_CHOICE:
        fields[key] = _choice(data, key, allowed)
    for key in _CAPTION_TEXT:
        fields[key] = (data.get(key) or "").strip() or None
    try:
        return CaptionOverrides(**fields)
    except ValidationError as exc:
        lines = "; ".join(
            f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()
        )
        raise qc_edits.QCEditsError(f"caption knob rejected — {lines}") from exc


def _layout_from_data(data: dict) -> LayoutOverrides:
    fields = {
        "score_threshold": _float(data, "score_threshold"),
        "face_follow_enabled": _bool(data, "face_follow_enabled"),
        "follow_persistence_min": _float(data, "follow_persistence_min"),
    }
    try:
        return LayoutOverrides(**fields)
    except ValidationError as exc:
        lines = "; ".join(
            f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()
        )
        raise qc_edits.QCEditsError(f"layout knob rejected — {lines}") from exc


def _all_none(overrides: object) -> bool:
    dump = overrides.model_dump()  # type: ignore[attr-defined]
    return all(v is None for v in dump.values())


def _current_clip_layer(app: FastAPI, clip_id: str):
    """The clip's CURRENT style/caption layers (read-only) so the layout
    form can MERGE font/platform onto the existing clip layer instead of
    silently resetting the other caption knobs (those live on the caption
    form)."""
    with ro._conn(app) as conn:
        row = conn.execute(
            "SELECT job_id, plan_json FROM clips WHERE clip_id = ?", (clip_id,)
        ).fetchone()
    if row is None:
        raise qc_edits.QCEditsNotFound(
            f"unknown clip {clip_id!r}: no row in the clips table"
        )
    try:
        plan = ClipPlan.model_validate_json(row[1])
    except Exception as exc:
        raise qc_edits.QCEditsError(f"invalid clip row for {clip_id!r}: {exc}") from exc
    return str(row[0]), plan.style_id, plan.caption_overrides


def _picker_state(app: FastAPI):
    """(cfg, styles, fonts, safe_zones) — the picker inventories every
    edit service takes. Module-level so the /api/ui JSON mirror lane
    (web/uimutate.py) and the extracted apply_* helpers share ONE source."""
    return (app.state.cfg, app.state.styles, app.state.fonts,
            app.state.safe_zones)


# ---------------------------------------------------------------------------
# Service halves (R2, card ui-react-2026-12-10): the BODY of the caption /
# layout / job-format / force-select mutations. T1b deleted the classic
# HTMX routes — these halves are now consumed ONLY by the /api/ui JSON
# mirrors (web/uimutate.py), and remain the ONE copy of every validation.
# ---------------------------------------------------------------------------


def apply_caption(app: FastAPI, clip_id: str, data: dict) -> str:
    _current_clip_layer(app, clip_id)  # 404 (unknown clip) before any 422
    cfg, styles, fonts, safe_zones = _picker_state(app)
    overrides_obj = _caption_from_data(data)
    with ro._conn(app) as conn:
        qc_edits.set_caption_overrides(
            clip_id, overrides_obj, cfg, conn,
            styles=styles, fonts=fonts, safe_zones=safe_zones,
        )
    return "caption knobs saved"


def apply_layout(app: FastAPI, clip_id: str, data: dict) -> str:
    cfg, styles, fonts, safe_zones = _picker_state(app)
    _job_id, _current_style, current_caps = _current_clip_layer(app, clip_id)
    with ro._conn(app) as conn:
        # 1) style (picker: a value sets it, empty/"none" clears it —
        #    the form always submits the current selection)
        style = (data.get("style") or "").strip() or None
        qc_edits.set_style(
            clip_id, style, cfg, conn,
            styles=styles, safe_zones=safe_zones, fonts=fonts,
        )
        # 2) font + platform MERGED onto the clip's caption layer (the
        #    other caption knobs are untouched — they live on the
        #    dedicated caption form)
        base = current_caps.model_dump() if current_caps else {}
        base.update(
            {
                "font": (data.get("font") or "").strip() or None,
                "safe_zone_platform": (
                    (data.get("safe_zone_platform") or "").strip() or None
                ),
            }
        )
        merged = CaptionOverrides(**dict(base))
        qc_edits.set_caption_overrides(
            clip_id, merged, cfg, conn,
            styles=styles, fonts=fonts, safe_zones=safe_zones,
        )
        # 3) m9-8 face/layout knobs
        qc_edits.set_layout_overrides(
            clip_id, _layout_from_data(data), cfg, conn, styles=styles
        )
        # 4) Q4 output-format preset (optional field — absent in old
        #    cached forms; tiktok keeps the pre-Q4 behaviour). A
        #    change dirties the layout pass via overrides.dirty_set.
        fmt = (data.get("format") or "").strip()
        if fmt and fmt in _FORMAT_VALUES:
            qc_edits.set_clip_format(clip_id, fmt, cfg, conn)
    return "style / layout saved (re-render to apply)"


def apply_job_format(app: FastAPI, job_id: str, data: dict) -> str:
    """Q4 (quickclip card): the JOB-level output-format preset.

    Writes jobs.format (new plans inherit it from clip_plans) and,
    when the restamp checkbox is set, re-stamps every existing clip's
    plan (dirties the layout pass — applied by the existing rerender
    flow, no new machinery)."""
    cfg = _picker_state(app)[0]
    fmt = (data.get("format") or "tiktok").strip()
    if fmt not in _FORMAT_VALUES:
        raise qc_edits.QCEditsError(
            "unknown format "
            f"{fmt!r} — expected {' / '.join(_FORMAT_VALUES)}"
        )
    restamp = (data.get("restamp") or "").strip().lower() in (
        "true", "on", "1", "yes",
    )
    from datetime import datetime as _dt
    with ro._conn(app) as conn:
        row = conn.execute(
            "SELECT job_id FROM jobs WHERE job_id = ?", (job_id,)
        ).fetchone()
        if row is None:
            raise qc_edits.QCEditsNotFound(
                f"unknown job {job_id!r}: no row in the jobs table"
            )
        conn.execute(
            "UPDATE jobs SET format = ?, updated_at = ? WHERE job_id = ?",
            (fmt, _dt.now().isoformat(), job_id),
        )
        conn.commit()  # ro._conn never commits — J3 per-request conn
        restamped = 0
        if restamp:
            for crow in conn.execute(
                "SELECT clip_id FROM clips WHERE job_id = ?", (job_id,)
            ).fetchall():
                qc_edits.set_clip_format(str(crow[0]), fmt, cfg, conn)
                restamped += 1
    message = f"format saved ({fmt})"
    message += (
        f" — {restamped} existing clip(s) restamped, re-render to apply"
        if restamp else " — new clips only"
    )
    return message


def apply_force_select(app: FastAPI, job_id: str, cand_id: str,
                       data: dict) -> str:
    """Q2 (quickclip card): one-click "make clip". The reason is OPTIONAL
    now — an empty submit defaults to "manual pick" so the audit trail
    still records that a human forced it. (Was: 422 on empty reason.)"""
    reason = (data.get("reason") or "").strip() or "manual pick"
    cfg = _picker_state(app)[0]
    with ro._conn(app) as conn:
        row = conn.execute(
            "SELECT job_id FROM candidates WHERE cand_id = ?", (cand_id,)
        ).fetchone()
        if row is None:
            raise qc_edits.QCEditsNotFound(
                f"unknown candidate {cand_id!r}: not in the candidates "
                "registry of any job"
            )
        if str(row[0]) != job_id:
            raise qc_edits.QCEditsNotFound(
                f"candidate {cand_id!r} belongs to job {str(row[0])!r}, "
                f"not {job_id!r}"
            )
        qc_actions.force_select(cand_id, reason, cfg, conn)
    return f"forced {cand_id}"


def apply_window_clip(app: FastAPI, job_id: str, data: dict) -> str:
    """V0 (video-editor card, D-V0-1): "create clip from window" — the
    user picked in/out on the FULL-source timeline. The window IS the
    selection (quickclip semantics: no candidate, no scoring). The ONE
    copy of every rule lives in the core
    (``qc_actions.create_clip_from_window`` → strict
    ``overrides.effective_cut``); this half only coerces + routes — the
    JSON mirror flattens its body INTO the classic coercion helpers
    (the R5 rule), never a second parser beside it."""
    cfg = _picker_state(app)[0]
    start = _float(data, "start")
    end = _float(data, "end")
    if start is None or end is None:
        raise qc_edits.QCEditsError("window needs both `start` and `end`")
    reason = (data.get("reason") or "").strip() or None
    with ro._conn(app) as conn:
        plan = qc_actions.create_clip_from_window(
            job_id, start, end, reason, cfg, conn
        )
    return f"clip {plan.clip_id} created from window"


def apply_clip_format(app: FastAPI, clip_id: str, data: dict) -> str:
    """V0 (video-editor card, D-V0-3): the DEDICATED per-clip
    output-format mirror half — the Q4 apply-half
    (``qc_edits.set_clip_format``) was previously reachable only
    through the layout form (which merges the whole caption layer).
    One validation copy: the core raises the concrete QCEditsError on
    an unknown preset; a no-op change stays a no-op (the core returns
    the unchanged plan)."""
    _current_clip_layer(app, clip_id)  # 404 (unknown clip) before any 422
    cfg = _picker_state(app)[0]
    fmt = (data.get("format") or "").strip()
    if not fmt:
        raise qc_edits.QCEditsError(
            "format is required — expected "
            + " / ".join(_FORMAT_VALUES)
        )
    with ro._conn(app) as conn:
        qc_edits.set_clip_format(clip_id, fmt, cfg, conn)
    return f"format saved ({fmt}) — re-render to apply"


# ---------------------------------------------------------------------------
# G4 (manual-crop card) — human crop-window overrides
# ---------------------------------------------------------------------------

#: The window fields of `ManualCropWindow` (the body vocabulary — one
#: copy, DERIVED FROM THE MODEL so a contract change surfaces here).
_MC_WINDOW_FIELDS = tuple(f for f in ManualCropWindow.model_fields)


def _manual_crop_from_body(body: dict) -> ManualCrop | None:
    """Structured JSON body → `ManualCrop | None` (G4 verdict 3).

    NOT the `_flat_form` scalar vocabulary — `windows` is a nested list,
    so this lane parses its own body with CONCRETE errors: numeric
    fields must be JSON numbers (bools/strings/missing refuse), unknown
    window keys hit the model's `extra="forbid"`. `clear: true` OR an
    empty/absent `windows` list BOTH mean clear → `None` (G2 verdict 3:
    None ≡ empty is one semantic state; clear wins if both are sent)."""
    clear = (body.get("clear") or "")
    if isinstance(clear, str):
        clear = clear.strip().lower() in ("true", "on", "1", "yes")
    else:
        clear = bool(clear)
    windows = body.get("windows")
    if windows is None:
        windows = []
    if not isinstance(windows, list):
        raise qc_edits.QCEditsError(
            "`windows` must be a list of {start_s, end_s, center_x, "
            "center_y} objects"
        )
    parsed: list[ManualCropWindow] = []
    for i, win in enumerate(windows):
        if not isinstance(win, dict):
            raise qc_edits.QCEditsError(
                f"window {i}: must be an object with "
                + "/".join(_MC_WINDOW_FIELDS)
            )
        unknown = sorted(set(win) - set(_MC_WINDOW_FIELDS))
        if unknown:
            # extra="forbid" discipline (M9 pattern) — an unknown key is
            # a typo'd field, never a silently dropped instruction.
            raise qc_edits.QCEditsError(
                f"manual crop rejected — window {i}: unexpected "
                f"field(s) {unknown} (allowed: "
                + "/".join(_MC_WINDOW_FIELDS) + ")"
            )
        fields: dict = {}
        for field in _MC_WINDOW_FIELDS:
            value = win.get(field)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise qc_edits.QCEditsError(
                    f"window {i}: {field} must be a number (got {value!r})"
                )
            fields[field] = value
        try:
            parsed.append(ManualCropWindow(**fields))
        except ValidationError as exc:
            lines = "; ".join(
                f"{'.'.join(map(str, e['loc']))}: {e['msg']}"
                for e in exc.errors()
            )
            raise qc_edits.QCEditsError(f"manual crop rejected — {lines}") from exc
    if clear or not parsed:
        return None
    return ManualCrop(windows=parsed)


# ---------------------------------------------------------------------------
# UR-4a (subject-track card) — human SUBJECT selection mirror body
# ---------------------------------------------------------------------------

#: The fields of `SubjectSelection` (the body vocabulary — one copy,
#: DERIVED FROM THE MODEL so a contract change surfaces here; UR-4a
#: verdict 2).
_SELECTION_FIELDS = tuple(f for f in SubjectSelection.model_fields)


def _selection_from_body(body: dict) -> SubjectSelection | None:
    """Structured JSON body → `SubjectSelection | None` (UR-4a verdict 2).

    NOT the `_flat_form` scalar vocabulary — `track_ids` is a nested
    list, so this lane parses its own body with CONCRETE errors: ids
    must be JSON integers (bools/strings/floats refuse), unknown keys
    hit the model's `extra="forbid"` discipline, `prompt` refuses
    concretely (the UR-3 propagation pass owns it — same message
    family as `resolve_targets`). `clear: true` OR an empty/absent
    `track_ids` list BOTH mean clear → `None` (the D-MC-4 idiom; clear
    wins if both are sent)."""
    clear = (body.get("clear") or "")
    if isinstance(clear, str):
        clear = clear.strip().lower() in ("true", "on", "1", "yes")
    else:
        clear = bool(clear)
    unknown = sorted(set(body) - set(_SELECTION_FIELDS) - {"clear"})
    if unknown:
        raise qc_edits.QCEditsError(
            "selection rejected — unexpected field(s) "
            f"{unknown} (allowed: {'/'.join(_SELECTION_FIELDS)}/clear)"
        )
    prompt = body.get("prompt")
    if prompt is not None:
        # Verdict 2: the honest refusal, same family as the resolver's
        # message (UR-3 propagation owns the prompt mode).
        raise qc_edits.QCEditsError(
            "prompt mode is not implemented yet — the UR-3 propagation "
            "pass produces it; pin track_ids or clear the selection"
        )
    track_ids = body.get("track_ids")
    if track_ids is None:
        track_ids = []
    if not isinstance(track_ids, list):
        raise qc_edits.QCEditsError(
            "`track_ids` must be a list of integer track ids"
        )
    ids: list[int] = []
    for i, value in enumerate(track_ids):
        if isinstance(value, bool) or not isinstance(value, int):
            raise qc_edits.QCEditsError(
                f"track_ids[{i}]: must be an integer (got {value!r})"
            )
        ids.append(value)
    if clear or not ids:
        return None
    return SubjectSelection(track_ids=ids)


def apply_manual_crop(app: FastAPI, clip_id: str, body: dict) -> str:
    """G4 (manual-crop card, §G4 lane verdict 4): set/replace the clip's
    human crop windows, or clear them (back to the AI crop — the reset
    path persists `manual_crop=None`). ONE copy of the body parsing +
    routing; the validation/write discipline lives in the service core
    (`qc_edits.set_manual_crop` — verbatim 422s, nothing written on
    refusal). The task clause is appended by the MIRROR (it owns the
    durable rerender enqueue)."""
    _current_clip_layer(app, clip_id)  # 404 (unknown clip) before any 422
    manual = _manual_crop_from_body(body)
    cfg = _picker_state(app)[0]
    with ro._conn(app) as conn:
        qc_edits.set_manual_crop(clip_id, manual, cfg, conn)
    if manual is None:
        return "manual crop cleared — back to the AI crop"
    return f"manual crop saved ({len(manual.windows)} window(s))"


def apply_selection(app: FastAPI, clip_id: str, body: dict) -> str:
    """UR-4a (subject-track card, §UR-4a lane verdicts 2–3): set/replace
    the clip's SUBJECT selection, or clear it (back to the AI crop —
    the reset path persists `selection=None`). ONE copy of the body
    parsing + routing; the validation/write discipline lives in the
    service core (`qc_edits.set_selection` — verbatim 422s, nothing
    written on refusal). The task clause is appended by the MIRROR (it
    owns the durable rerender enqueue)."""
    _current_clip_layer(app, clip_id)  # 404 (unknown clip) before any 422
    selection = _selection_from_body(body)
    cfg = _picker_state(app)[0]
    with ro._conn(app) as conn:
        qc_edits.set_selection(clip_id, selection, cfg, conn)
    if selection is None:
        return "selection cleared — back to the automatic subject crop"
    return f"selection saved ({len(selection.track_ids)} subject(s))"


# T1b: the classic route lane (`register`) is DELETED — every route above
# had a JSON mirror in web/uimutate.py; the apply_*/coercion helpers are
# the ONE surviving copy (card KEEP list). No exception handlers are
# registered here anymore: web/uimutate.py owns the JSON-only dispatcher.
