# Data Contracts

## Word
```python
{
    "start": float,
    "end": float,
    "text": str,
    "prob": float
}
```

## Sentence
```python
{
    "start": float,
    "end": float,
    "text": str,
    "word_idx": tuple[int, int]
}
```

## Shot
```python
{
    "start": float,
    "end": float
}
```

## FaceTrack
```python
{
    "track_id": int,
    "boxes": list[tuple[float, float, float, float, float]],  # t, x, y, w, h normalized
    "persistence": float,
    "corner_affinity": Literal["tl", "tr", "bl", "br"] | None
}
```

## Layout enum
```python
center_crop
face_track
face_follow   # M6f — zoom crop that follows a (weaker, below-bar) face;
              # rendered via the same M7e `sendcmd`+`crop` path as face_track
split_screen
facecam
```

## CropKey
```python
{
    "t": float,
    "x": int,
    "y": int,
    "w": int,
    "h": int
}
```

## Candidate
```python
{
    "cand_id": str,
    "start": float,
    "end": float,
    "sentence_range": tuple[int, int],
    "cheap_score": float
}
```

## CandidatesArtifact (M4a, candidates.json)
```python
{
    "schema_version": 1,
    "candidates": list[Candidate]  # pre-ranked via cheap_score (a PRE-RANK, NOT a quality verdict)
}
```

## ScoredClip
```python
{
    "cand_id": str,
    "hook": int,
    "payoff": int,
    "self_contained": int,
    "emotion": int,
    "clarity": int,
    "suggested_in": float,
    "suggested_out": float,
    "reject_reason": str | None = None
}
```

## CandidateContext (M5a)
```python
{
    "cand_id": str,
    "start": float,
    "end": float,
    "transcript": str,
    "context_before": str = "",   # ~10s before window (cfg.llm.context_before_s)
    "context_after": str = ""     # ~10s after window  (cfg.llm.context_after_s)
}
```

## ScoringBatch (M5a, request payload)
```python
{
    "schema_version": 1,
    "candidates": list[CandidateContext]  # up to 5 per batch (cfg.llm.batch_size)
}
```

## ScoringResponse (M5a, exact model output)
```python
{
    "scores": list[ScoredClip]  # one per candidate in the batch, same order
}
```

## ScoresArtifact (M5a, scores.json)
```python
{
    "schema_version": 1,
    "model": str,
    "scores": list[ScoredClip]
}
```

## ClipPlan
```python
{
    "clip_id": str,
    "job_id": str,
    "start": float,
    "end": float,
    "layout": Layout,
    "crop_path": list[CropKey],
    "weighted_score": float,
    "title": str,
    "hook_overlay": str,
    "description": str,
    "hashtags": list[str],
    "status": Literal["pending_qc", "approved", "rejected", "rendered", "exported"] = "pending_qc"
}
```

## Job
```python
{
    "job_id": str,
    "source_path": str,
    "client": str,
    "niche": str,
    "state": Literal["queued", "running", "awaiting_qc", "done", "failed"],
    "stages": dict[str, str]
}
```
## M6a — vision & layout contracts (`models/vision_artifacts.py`, see `docs/spec/m6.md`)

```python
# VisionSegmentInfo — one rendered per-clip vision segment (960x540 fit,
# aspect preserved, no padding, even dims; fps = min(native, 30), native
# 0/unknown -> 30). NOT a persisted artifact (no schema_version).
{
    "clip_id": str,
    "path": str,
    "width": int,
    "height": int,
    "fps": float,
    "frame_count": int,
    "source_start": float,   # clip time in the SOURCE video
    "source_end": float
}

# FaceDetection — one detection in a vision frame (x/y/w/h normalized
# 0..1 relative to the vision frame; t segment-local seconds).
{
    "t": float, "x": float, "y": float, "w": float, "h": float, "score": float
}

# RegionTrack — keys are M0 CropKey: t CLIP-RELATIVE (t=0 at clip start)
# at NATIVE fps, coordinates in SOURCE pixels.
{
    "role": Literal["main", "top", "bottom", "face"],
    "keys": list[CropKey]
}

# ClipLayoutArtifact — per-clip layout artifact (data/jobs/<job>/clips/<clip>/).
{
    "schema_version": 1,
    "clip_id": str,
    "layout": Layout,
    "source_width": int,
    "source_height": int,
    "native_fps": float,
    "tracks": list[RegionTrack],
    "face_track_count": int,
    "detector": str,
    "layout_source": Literal["auto", "manual"]
}
```

## M6c — track summary contract (`clipper.models`, see `docs/spec/m6.md` M6c)

```python
# TrackSummary — per-clip in-memory summary from tracking.summarize over
# FaceTrack lists. NOT a persisted artifact (no schema_version, mirrors
# VisionSegmentInfo); persistence/corner stats computed by tracking.track_stats.
{
    "dominant_track_id": Optional[int],          # highest persistence, tie-break larger mean_area
    "persistent_track_ids": list[int],           # persistence >= 0.6
    "facecam_candidate_track_ids": list[int],    # corner_affinity set AND persistence >= 0.8 AND mean_area < 0.04
    "side_by_side_pair": Optional[tuple[int, int]],  # two persistent tracks, horizontally separated, mean_area within 2x
    "dominant_persistence": float                # M6f — dominant track's persistence (0.0 empty); drives face_follow auto-selection
}
```

## M8a — worker report contracts (`models/worker_artifacts.py`, see `docs/spec/m8.md`)

```python
# StageReport — one coarse worker stage inside a JobReport. Embedded
# sub-record: NO schema_version of its own (M8a-J4; the JobReport is the
# versioned contract).
{
    "name": str,                      # coarse stage (prep, transcribe, ...)
    "required": list[str],            # fine-grained DB stages it orchestrates
    "state": str,                     # pending, running, done, skipped, failed
    "started_at": Optional[str],      # ISO-8601
    "finished_at": Optional[str],     # ISO-8601
    "artifact_paths": list[str],
    "error": Optional[str]
}

# JobReport — per-job report.json record (data/jobs/<job_id>/report.json),
# also persisted in the job_reports table (migration v3, db.write_job_report).
{
    "schema_version": 1,
    "job_id": str,
    "state": str,                     # queued, running, awaiting_qc, done, failed
    "clip_count": int,
    "stages": list[StageReport],
    "started_at": Optional[str],
    "finished_at": Optional[str],
    "error": Optional[str]
}

## M9 additive contract changes (recorded 2026-12-01; M9a shipped 2026-12-02)

Authority: docs/spec/m9.md decisions m9-1 … m9-11.
All additions are optional with behaviour-preserving defaults.
ClipPlan.schema_version stays 1. No existing field is renamed or removed.

**M9a status (2026-12-02):** the models below are IMPLEMENTED in
`src/clipper/models/m9_models.py` (re-exported from `clipper.models`); the
ClipPlan additions live in `src/clipper/models/__init__.py`; data assets
`assets/safe_zones.json` + `assets/styles/{default,compact}.json` are
shipped. CPU-only tests: `tests/test_m9_models.py`,
`tests/test_m9_assets.py`. Resolvers (`resolve_caption` / `resolve_layout` /`
`effective_cut` / `dirty_set`) are **SHIPPED (M9b)** — `src/clipper/overrides.py` (pure, zero I/O; CPU-only tests `tests/test_m9b_resolution.py`; judgment notes **M9b-J1…J3** in docs/spec/m9.md `## M9b judgment notes`). M9a judgment
notes (safe-zone verification, ASS colour forms, `compact` preset values,
snapshot typing) are recorded in docs/spec/m9.md.

**M9e change (recorded 2026-12-02, m9-12):** `RenderVersion` gains one
additive field — `plan_snapshot: ClipPlan | None = None` — the FULL
`ClipPlan` (as rendered) for that version. It is the recorded `before`
side of the next `dirty_set(before, after)` for `clipper rerender
CLIP_ID` (m9-5), so the dirty set is computable after the edit session
ends. Old `render_history.json` entries stay valid with it ABSENT (default
`None`); `ClipPlan` itself is unchanged, and no existing
`RenderVersion` field is renamed, removed or re-typed. M9e also ships the
implementation: `src/clipper/rerender.py` (`rerender_clip` /
`preview_frame`), the additive `RenderAdapter.preview` method
(`adapters/render.py`, the m9-10 Tier-2 command), and the CLI `rerender`
/ `preview` commands; CPU-only tests `tests/test_m9e_rerender.py` (with
`tests/test_render_adapter.py` additions for `preview`).

ClipPlan additions (old value for every field: ABSENT):
  caption_overrides: CaptionOverrides | None = None
  layout_overrides:  LayoutOverrides  | None = None
  manual_start:      float | None = None
  manual_end:        float | None = None
  forced:            bool = False
  force_reason:      str  | None = None
  style_id:          str  | None = None

New models: CaptionOverrides, LayoutOverrides, ResolvedCaption, ResolvedLayout,
StylePreset, JobOverrides, FontInventory, FontEntry, RenderHistory, RenderVersion,
QcUndoSnapshot (m9-13, M9g).
Field lists, bounds, and literals: see m9.md m9-1, m9-8, m9-9, m9-3, m9-5, m9-13.

Unchanged: RenderArtifact, WordsArtifact, SentencesArtifact, ScoresArtifact,
SelectionArtifact, CandidatesArtifact, ClipLayoutArtifact, JobReport, StageReport.

**M9f note (recorded 2026-11-28): NO contract changes.** M9f ships the
read-only web stack (`src/clipper/web/`: FastAPI + Jinja2 + vendored HTMX,
`clipper web` CLI) reading the EXISTING contract models above (ClipPlan /
SelectionArtifact / ScoresArtifact / CandidatesArtifact / RenderArtifact /
RenderHistory / JobOverrides / FontInventory / StylePreset / CaptionsConfig /
FacesConfig via the m9-1/m9-9 resolvers) — it defines no new models, writes
no new artifacts, and adds no mutation surface (GET-only; POST/PUT/DELETE →
405; the worker lock is read-reported, never acquired).

**M9g change (recorded 2026-12-03, m9-13): QC Undo Snapshot.** ONE new
additive model, `QcUndoSnapshot` (`extra="forbid"`) in
`src/clipper/models/m9_models.py` (re-exported from `clipper.models`):

```
class QcUndoSnapshot(BaseModel):
    schema_version: int = 1
    job_id: str
    created_at: str
    action: Literal["batch_apply"] = "batch_apply"
    clips: dict[str, ClipPlan] = {}        # full before-state per clip
```

Stored at `data/jobs/<job_id>/qc_undo.json` — an override channel, NOT a
stage artifact (not in the `stages` table, never a pipeline input;
I/O via `adapters.qc.read_qc_undo` / `write_qc_undo` / `remove_qc_undo`,
atomic write). Written atomically BEFORE the M9g `batch-apply` confirm
mutates any `ClipPlan` (replacing any previous snapshot → at most ONE
restorable step), and consumed by exactly one `undo`
(`POST /jobs/<job_id>/undo`), which restores the listed plans exactly
(clip_plans.json + `clips` rows) and removes the file; missing/corrupt
snapshot → clean error (HTTP 409). No existing model or artifact field is
renamed, removed, or re-typed; `ClipPlan` / `ClipPlansArtifact` and
every M0–M8 contract are unchanged (M9g adds `clipper.qc_edits` edit
services + HTMX POST routes over them, `src/clipper/web/mutations.py`;
CPU-only tests `tests/test_m9g_mutations.py`; judgment notes M9g-J1…J4
in docs/spec/m9.md).
