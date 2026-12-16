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
    # SX-6 (hookline removal, 2026-12-16): OPTIONAL — always None going
    # forward; pre-SX-6 rows may carry a legacy string (additive-removal).
    "hook_overlay": str | None = None,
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

## M10-0 — M10 posting contracts (decisions recorded 2026-12-02; **m10-1…m10-10 SHIPPED — M10a/M10b on `main`; M10c card (2026-12-03) adds m10-11 below**)

Authority: `docs/spec/m10.md` — m10-1 … m10-9 (recorded 2026-12-03,
authoritative names: `OutboxItem` / `OutboxArtifact` m10-2,
`PostResult` / `PostingAdapter` m10-3) **+ m10-10** (M10-0 record:
persistence & override layer; the supplied draft was audited and
stripped per the NN-1 … NN-6 resolutions in `m10.md` — this mirror is
the resolved form). **STATUS: decisions only — no models, migration,
adapters, CLI, or config exist on `main` yet; M10a (build card)
implements.**

New type aliases + models (additive; build-time home: new module,
e.g. `src/clipper/models/posting_artifacts.py`, re-exported from
`clipper.models`):

```python
PostPlatform = Literal["youtube_shorts", "manual", "tiktok", "instagram"]
PostPrivacy  = Literal["private", "unlisted", "public"]
PostState    = Literal["pending", "posting", "published", "failed",
                       "blocked", "cancelled", "dry_run",
                       "scheduled"]   # + "scheduled" per m10-11 (M10c card)

class PostPayload(BaseModel):
    clip_id: str
    platform: PostPlatform
    title: str
    description: str
    hashtags: list[str]
    privacy: PostPrivacy = "private"
    category_id: str | None = None
    media_path: str

class PostRecord(BaseModel):
    schema_version: int = 1
    id: str
    clip_id: str
    platform: PostPlatform
    state: PostState
    payload: PostPayload
    platform_post_id: str | None = None
    attempts: int = 0
    last_error: str | None = None
    next_attempt_at: str | None = None
    published_at: str | None = None
    dry_run: bool = True
    created_at: str
    updated_at: str

class PostingOverrides(BaseModel):
    model_config = ConfigDict(extra="forbid")
    daily_cap: int | None = None        # Field(ge=1, le=50)
    privacy: PostPrivacy | None = None
    title: str | None = None
    description: str | None = None
    hashtags: list[str] | None = None
```

Notes (m10-10):
- `PostPlatform` = payload target NAMES only; v1 adapter path is
  staging-only (m10-4) — no live platform adapter in v1.
- `PostState`: m10-11 (M10c card, 2026-12-03 — later card supersedes)
  ADDED `"scheduled"` (explicit `--at` per-post due time; NN-1's
  "NO scheduled" is superseded by that card). `scheduled_at` /
  `min_spacing_s` field names still do not exist. The m10-5
  `OutboxItem` state vocabulary stays authoritative for the outbox
  artifact. (Old text: "`PostState` has NO `'scheduled'` (m10-7
  stands)" — replaced.)
- `attempts` / `next_attempt_at` = explicit-retry bookkeeping (m10-5);
  `platform_post_id` ≙ m10-2/m10-3 `post_url` at the persistence layer.
- `PostRecord` is the only model in this set with `schema_version`;
  `PostPayload` / `PostingOverrides` are nested value objects.
- `PostResult` is **NOT redefined** — m10-3 shape (`ok`, `posted_at`,
  `post_url`, `error`) on `post(item: OutboxItem, dest)` stands
  unchanged; the draft's `retryable` / `dry_run` fields do not enter
  the v1 contract (retry bookkeeping = `PostRecord` fields; dry-run =
  `PostRecord.dry_run` + m10-6 marker).

Additive field on an existing model:

```
JobOverrides.posting: PostingOverrides | None = None   # old value: absent
```

**NOT extended (explicit, per the M10-0 card):** **`ClipPlan` is
unchanged — no `"published"` literal in `ClipPlan.status`** (tops out
at `"exported"`); publishing state is authoritative only in the
`posts` table (m10-1/m10-2). All M0–M9 contracts
(`OutboxItem` / `OutboxArtifact`, `PostResult`, `RenderArtifact`,
`RenderHistory`, `RenderVersion`, `WordsArtifact`, `SentencesArtifact`,
`ScoresArtifact`, `SelectionArtifact`, `CandidatesArtifact`,
`ClipLayoutArtifact`, `JobReport`, `StageReport`, `CaptionOverrides`,
`LayoutOverrides`, `ResolvedCaption`, `ResolvedLayout`, `StylePreset`,
`FontInventory`, `FontEntry`, `QcUndoSnapshot`) are unchanged except
for the additive `JobOverrides.posting` field.

`posts` migration v4 (additive; v1–v3 never edited; baseline = the M0
columns on `main`'s `db.py`, verified 2026-12-02: `id, clip_id,
platform, state, payload_json, created_at, updated_at`):

```
Added columns:  platform_post_id TEXT
                attempts INTEGER NOT NULL DEFAULT 0
                last_error TEXT
                published_at TEXT
                dry_run INTEGER NOT NULL DEFAULT 1
                next_attempt_at TEXT

Added index:    CREATE UNIQUE INDEX IF NOT EXISTS idx_posts_clip_platform
                ON posts(clip_id, platform);
```

Persistence mapping: `payload_json` ← `PostPayload.model_dump_json()`;
`dry_run` INTEGER 0/1 ↔ `PostRecord.dry_run` bool; `state` ← `PostState`
TEXT. Invariants: no credential surface in v1 (staging-only, m10-4;
env/`.env` `CLIPPER_`-prefixed rule applies only if a live adapter is
carded); no new pip deps (m10-9); no network in tests (m10-3).

## S4a — reframe backend contracts (studio-redesign card, 2026-12-12; see the card's §S4a decisions D-S4a-1…4)

### FormatPreset — portrait45 (D4, additive)

```python
class FormatPreset(StrEnum):
    tiktok = "tiktok"        # 9:16  — 1080x1920, rational (9, 16)  (default)
    landscape = "landscape"  # 16:9  — 1920x1080, rational (16, 9)
    square = "square"        # 1:1   — 1080x1080, rational (1, 1)
    portrait45 = "portrait45"  # 4:5 — 1080x1350, rational (4, 5)   (S4a, D4)
```

Additive member — the Q4 additive-default pattern holds (everything
pre-portrait45 reads back `tiktok`; byte-identical behavior). The
allowed-format vocabulary is DERIVED FROM THE ENUM at every validation
site (intake `parse_job_knobs` / `_ingest_body`, the job-format and
layout-form mirrors) — `tuple(f.value for f in FormatPreset)`; no
hardcoded tuples remain. `ClipLayoutArtifact.format` (vision
artifacts) is a Literal that gains `"portrait45"` — additive; old
`layout.json` files validate unchanged.

### Tracking overlay — transient API view (D-S4a-2)

`clipper.overlay.tracking_overlay(artifact: ClipLayoutArtifact) -> dict`
serializes the per-clip layout artifact's region tracks for the studio
reframe overlay (editor envelope field `tracking_overlay`; null when
layout.json is absent/unusable). NOT a persisted artifact (no
`schema_version` — same status as `captions.ass_to_events` output):

```python
{
    "source_width": int,
    "source_height": int,
    "tracks": [
        {
            "role": "main" | "top" | "bottom" | "face",
            "boxes": [  # one per RegionTrack key, clip-relative seconds
                {"t": float, "x": float, "y": float, "w": float, "h": float}
            ]
        }
    ]
}
```

`x/y/w/h` are normalized 0..1 by the source dims (the `FaceDetection`
convention, no `score`), rounded to 4 decimals; `t` is the clip-relative
key time (native-fps density). Zero tracks or zero keys → empty lists
(zero-is-valid); non-positive source dims → `{"tracks": [], ...}` with
the raw dims echoed (normalization undefined — honest, never raises).

### center_crop render geometry per format (D-S4a-4)

- `tiktok` + center_crop → `_CENTER_CROP_VF` (exact 9:16 source-relative
  crop) — byte-identical to M7b/Q4.
- PORTRAIT presets (`portrait45`) + center_crop → static crop of the
  clip's exact M6e window (first `crop_path` key), scaled to `fmt.dims`;
  empty `crop_path` → `MediaError` naming the M6e producer.
- `landscape` / `square` + center_crop → Q4 fit+pad (letterbox) —
  byte-identical.
- face_track / face_follow crop via `crop_path` for every format —
  unchanged (Q4).

## UR — subject-track contracts (subject-track card, 2026-12-14; see the card's decisions D-UR-1…9 + §UR-1 lane verdicts)

UR-1 SHIPPED the contracts + pure core ONLY (`src/clipper/subjects.py`,
`src/clipper/models/subject_models.py`). Additive fields; every
`schema_version` stays 1; pre-UR artifacts revalidate unchanged.

### Detection (D-UR-1 — contract-only in UR-1; UR-2 produces it)

```python
class Detection(BaseModel):        # extra="forbid"
    t: float                        # clip-relative seconds
    box: tuple[float, float, float, float]  # x, y, w, h normalized 0..1
    conf: float
    class_label: str                # "face", "dog", "person", …
    source: str                     # detector provenance ("yunet", "yolo", "csrt", …)
```

### SubjectSelection + SubjectPrompt (D-UR-5 — per-clip, on ClipPlan)

```python
class SubjectPrompt(BaseModel):     # extra="forbid"
    t: float                        # clip-relative seconds of the pick
    box: tuple[float, float, float, float]  # normalized 0..1 clicked rect

class SubjectSelection(BaseModel):  # extra="forbid"
    track_ids: list[int] = []       # ORDERED = the cut queue (priority order)
    prompt: SubjectPrompt | None = None  # UR-3 propagation (UR-1: raises, never silent)
```

`ClipPlan.selection: SubjectSelection | None = None` (additive). UNSET
(`None`, or empty track_ids and no prompt) ⇒ today's behaviour
byte-identical (pinned).

### SubjectFocus + DegradedSpan (D-ST-4 — on ClipLayoutArtifact)

```python
class DegradedSpan(BaseModel):      # extra="forbid"
    start_s: float
    end_s: float
    reason: str                     # "drift_forward" | "no_detections" | …

class SubjectFocus(BaseModel):      # extra="forbid"
    track_ids: list[int] = []       # followed/pinned queue
    degraded: list[DegradedSpan] = []  # honest loss evidence, never silent
```

`ClipLayoutArtifact.subject: SubjectFocus | None = None` (additive).

### CandidateTrack (D-UR-7 — field in UR-1; the writer ships in UR-3)

```python
class CandidateTrack(BaseModel):    # extra="forbid"
    track_id: int
    class_label: str
    boxes: list[tuple[float, float, float, float, float]]  # t, x, y, w, h (FaceTrack shape)
    thumbnail: str | None = None    # peak-conf thumbnail ref (served in UR-4a)
```

`ClipLayoutArtifact.candidates: list[CandidateTrack] | None = None`
(additive; default None — old artifacts revalidate).

### TargetSegment (pure in-memory timeline — no schema_version, TrackSummary status)

```python
class TargetSegment(BaseModel):     # extra="forbid"
    start_s: float
    end_s: float
    target_track_ids: list[int] = []  # queue-order ids present in the segment ([] = degraded)
    mode: Literal["auto", "follow", "cut"]
```

### Pure core — `clipper.subjects` (UR-1)

- `SubjectError(ValueError)` — the typed lane error (UR-4a coerces verbatim to 422).
- `resolve_targets(tracks, summary, selection, shot_boundaries, *, duration_s) -> list[TargetSegment]`
  — clip-relative boundaries; unset ⇒ one auto segment; single id ⇒ one
  follow segment; multi ids ⇒ shot-boundary split with queue-order
  presence assignment (card §UR-1 verdicts 1–4).
- `compile_crop_law(timeline, tracks, *, source_w, source_h, native_fps,
  shot_boundaries, fmt=FormatPreset.tiktok) -> tuple[RegionTrack, list[DegradedSpan]]`
  — per segment, the EXISTING M6d pan law via `build_tracks(face_track)`
  on the in-segment boxes (segment boundaries = hard cuts, D-UR-6);
  `LOSS_GAP_S = tracking.BRIDGE_MAX_GAP_S` coverage gaps emit
  `drift_forward` spans; absent target ⇒ M6f-J1 static centered window
  + `no_detections` span (verdicts 5–6).
