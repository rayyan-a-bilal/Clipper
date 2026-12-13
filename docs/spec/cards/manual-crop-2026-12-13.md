# Manual Crop card (2026-12-13) — human-overridable reframe geometry

**Status: PLANNED — queued as Phase G in `docs/spec/loop-plan-2026-12-12.md`
(lanes G1–G5, in order). UN-SKIPS product-refinement F7 via its path (a):
the manual-crop contract card lands first.**

## 0. Why (user, 2026-12-13, verbatim gist)

"Clips often don't track correctly … clips have been messed up for face
tracking, either not following the face when it switches to a zoomed out
view … the reframe should be an automatic thing and a manual if the user
wanted the crop to be adjustable."

The AI crop is only as good as the face tracking; when tracking drifts
(scene switches, zoomed-out views, side-by-side panels) the user currently
has NO remedy short of rejecting the clip. Manual crop = the user fixes the
window; the system honors it at render time.

**Product contract (binding):**
- **Automatic is the DEFAULT.** `manual_crop` unset → render is
  byte-identical to today (pinned, zero-is-valid).
- **Manual WINS where set; AI fills the gaps.** A manual window covering a
  time range overrides the AI crop there; outside it, the AI path stands.
- **F9 (auto-reframe intelligence) improves the FALLBACK, never overrides
  manual.** The two features compose: better auto crop + human override.

## 1. Verified current state (2026-12-13, `main` @ `461e7a2`)

- **The geometry channel already exists.** `ClipPlan.crop_path` is a
  `list[CropKey]` — `CropKey(t, x, y, w, h)` on the M6d native-fps key grid
  (`models/__init__.py` L117–122). M6 layout GENERATES it from face tracks;
  the render stage CONSUMES it generically: the `face_track` path writes
  `crop.cmd` (sendcmd) from `render_paths.crop_cmd_from_path` and the crop
  filter reads x/y per key (`adapters/render.py` M7e). **A path does not
  know whether it came from tracking or a human.**
- **Additive-override precedent is established.** `ClipPlan` carries M9's
  optional overrides (`caption_overrides`, `layout_overrides`,
  `manual_start/end`, `style_id`, `format`) — all additive-with-default,
  `ClipPlansArtifact.schema_version` stays 1. A `manual_crop` field follows
  the same pattern; NO migration, old artifacts read back `None`.
- **The resolution surface is pure.** `overrides.py`: four-layer precedence
  (config → preset → job → clip) with provenance per resolved key;
  `dirty_set` tokens (`caption`/`trim`/`layout`) drive rerender
  invalidation. Manual crop slots in as a CLIP-layer field with its own
  dirty token.
- **What does NOT exist:** any geometry in `LayoutOverrides` (3 knobs,
  `extra="forbid"` — that was F7's blocker); clamp/validation logic for a
  user-authored window; the static `center_crop` path hardcodes
  `x=(iw-ow)/2:y=0` (no explicit-window variant); no UI.
- **The F7 skip evidence stands** (`loop-plan` ledger 2026-12-13 session
  20): shipping drag handles over a nonexistent channel = no-op control.
  This card BUILDS the channel first (G1–G3), the mirror (G4), then the UI
  (G5) — the UI lane is only reachable when the commit path is real.

## 2. Design decisions (spec-first; lanes record verdicts BEFORE code)

Recommended defaults (the lanes pin these or record a dated amendment):

- **D-MC-1 — coordinate system: NORMALIZED CENTER, format-derived size.**
  A manual window = `{center_x, center_y}` in 0..1 source-relative units;
  `w`/`h` derive from the clip's `format` (the same rationals the AI path
  uses — `_FORMAT_RATIONAL`). Resolution-independent (survives proxy
  changes), consistent with the AI path's w/h, and the clamp is pure
  arithmetic: window must fit inside [0,1]².
- **D-MC-2 — segments: an ordered list, gaps fall back to AI, overlaps are
  a HARD COMMIT ERROR (422), never silently resolved.** `windows:
  [{start_s, end_s, center_x, center_y}]` clip-relative; v1 ships
  whole-clip single-window editing in the UI (G5), but the CONTRACT is a
  list from day one — per-segment UI is an additive follow-up, not a
  migration.
- **D-MC-3 — merge semantics: per KEY, not per frame.** `merge_manual_path`
  walks the existing `crop_path` keys; a key inside a manual window takes
  the manual x/y (clamped, rounded to even ints like the AI grid); its w/h
  stay format-derived; keys outside stay byte-identical. The output IS a
  `list[CropKey]` — the render path needs no new vocabulary.
- **D-MC-4 — center_crop clips: explicit-window static variant.** When a
  manual window is set on a `center_crop` (quick-mode, no tracking) clip,
  the static vf takes the window's x/y instead of the hardcoded center
  (`adapters/render.py`); the clip is NOT promoted to the sendcmd path
  (keep the cheap static render). `face_track` clips ride the sendcmd path
  unchanged.
- **D-MC-5 — provenance + honesty.** `layout.json`/`render.json` record
  `manual_crop: true|false` per clip (and which layers won, the m9-9
  pattern); the studio shows an honest AUTO/MANUAL state; a manual window
  that no longer fits the source (resolution change) degrades to the AI
  path with a recorded note — never a broken crop.

## 3. Lanes (Phase G — in order; one lane per session; each merges green)

### G1 — contract + pure core  [`- [x]` — SHIPPED session 24, 2026-12-13]
- `ManualCrop` model (additive optional `ClipPlan.manual_crop`, M9
  pattern, schema_version stays 1); pure validation (windows sorted/in
  bounds, overlaps → error, center in 0..1) + `merge_manual_path`
  (D-MC-3) in the pure layer (`overrides.py` or a new `manualcrop.py` —
  lane's call, recorded).
- Zero-is-valid: `None`/empty → input path returned UNCHANGED (byte-identical
  pin). Clamp-to-even-ints pinned against the AI grid convention.
- Acceptance: red-first pure pins (merge, clamp, overlap error, gap
  fallback, format-derived w/h), suite green, docs sync. No I/O.

  **G1 lane verdicts (2026-12-13, session 24, branch `manual-crop-g1` —
  recorded BEFORE code per the lane's spec-first rule):**
  1. **Module home = NEW pure `src/clipper/manualcrop.py`** (the card's
     "`overrides.py` or a new module — lane's call"): `overrides.py` stays
     the resolution/dirty-set surface (G2 adds the CLIP-layer field +
     token THERE); the geometry/validation core follows the established
     pure-module precedent (`render_paths.py`, `layouts.py` — imports
     only `clipper.models`, no I/O).
  2. **Models live in `models/__init__.py`** beside `CropKey` (`ManualCropWindow`,
     `ManualCrop`, both `extra="forbid"` per the M9 pattern) because
     `ClipPlan` references the type directly; `m9_models.py` is NOT
     extended (it is the overrides surface, not the plan contract).
  3. **Even-rounding amendment note (D-MC-3 wording vs code):** D-MC-3
     says "rounded to even ints like the AI grid" — VERIFIED: the AI grid
     actually rounds x/y to ARBITRARY ints (`layouts.py` `_build_face_track`
     `int(round(...))`; evenness appears only in `render.py` `_fit_into` /
     the M7b crop expression). The manual path applies D-MC-3's EVEN
     rounding for real (4:2:0-chroma-safe): x/y clamped to
     `[0, source−w/h]` then floored to even. Pinned. The AI path is NOT
     changed (unset → byte-identical is the binding product contract).
  4. **Window containment:** a key `t` is inside window `w` iff
     `w.start_s <= t <= w.end_s`; on adjacent windows (allowed; only
     OVERLAP is a hard error) the FIRST list-order match wins —
     deterministic. `validate_manual_crop` rejects unsorted windows,
     overlaps, `start_s < 0`, `start_s >= end_s`, centers outside 0..1,
     and (when `duration_s` is passed) windows ending past the clip.
  5. **w/h semantics:** merged keys KEEP the input key's w/h (the AI
     path's format-derived window size — same `_FORMAT_RATIONAL` cell).
     No re-derivation: guarantees out-of-window keys byte-identical and
     is pinned equal to `_track_window(source, format.rational)` when the
     path is current.
  6. **Error type:** `ManualCropError(ValueError)` — the G4 mirror maps
     it to a verbatim 422 like the existing validation surfaces.
  7. **Zero-is-valid:** `manual_crop` None OR `windows == []` → the input
     `crop_path` is returned UNCHANGED (identity pinned), no validation
     errors possible on the unset shape.

  **G1 lane outcome (session 24, branch `manual-crop-g1`, commits
  `a44ea47` decisions → `1423bba` feat):** SHIPPED. `ManualCropWindow` +
  `ManualCrop` in `models/__init__.py` (beside `CropKey`, `extra="forbid"`)
  + additive `ClipPlan.manual_crop: ManualCrop | None = None` (schema_version
  stays 1; pre-G1 rows read back None — pinned). Pure `src/clipper/manualcrop.py`:
  `ManualCropError(ValueError)` + `validate_manual_crop` (sorted/disjoint/
  in-bounds/finite-centers/optional duration bound) + `merge_manual_path`
  (per-KEY D-MC-3, even-int clamp, gap fallback, first-match adjacency,
  degenerate-axis → 0, input never mutated). 26 red-first pins
  (`tests/test_manualcrop_g1_2026_12_13.py`); the two m9 additive-field
  fences re-aimed per the Q4 precedent. Suite **2074/1**, ruff + ban-guard
  clean. Review: 0 hard / 2 judgements (ValueError base = G4 coercion
  intent; identity-return is the pinned zero-is-valid contract) / 1 flagged
  (w/h keep-input semantics = lane verdict 5, recorded pre-code). Merged
  under the standing GO. NEXT lane: **G2 resolution + dirty-set + rerender
  wiring** (`overrides.py`: CLIP-layer precedence + `"manual_crop"` dirty
  token + effective path through the rerender lane).

### G2 — resolution + dirty-set + rerender wiring  [`- [x]` SHIPPED session 25]
- Manual crop resolves at the CLIP layer (top precedence, m9-9 provenance);
  `dirty_set` gains the `"manual_crop"` token (invalidates the layout/render
  pass like `"layout"`); the rerender lane consumes the EFFECTIVE path
  (AI merged with manual) end to end via fixture adapters.
- Acceptance: pins (precedence, provenance fields, dirty token, effective
  path on rerender), suite green. Still no GPU.

  **G2 lane verdicts (2026-12-13, session 25, branch `manual-crop-g2` —
  recorded BEFORE code per the lane's spec-first rule):**
  1. **Resolution surface = `overrides.resolve_manual_crop(plan) ->
     ResolvedManualCrop`** (G1 verdict 1: `overrides.py` stays the
     resolution/dirty-set surface). The model lives in
     `models/__init__.py` directly after `ManualCrop` — SAME FILE, no
     circularity (unlike `m9_models.py`, whose `ManualCropWindow`
     reference would need the TYPE_CHECKING/`model_rebuild` dance;
     G1 verdict 2's rationale applies). Fields: `manual: bool`,
     `windows: list[ManualCropWindow]` (a copy), and the m9-9-provenance
     `sources: {"crop_path": "clip" | "ai"}` — TWO possible winning
     layers only, because `manual_crop` is a CLIP-only field by contract
     (no config/preset/job layer exists for it; inventing one would be
     fake precedence). Resolution NEVER rejects: window validation stays
     in `manualcrop.validate_manual_crop`, called at merge/commit time.
  2. **`"manual_crop"` is its OWN dirty token, NOT an alias of
     `"layout"`.** In the rerender pass matrix it invalidates the VIDEO
     (mezzanine) pass exactly like `"layout"` — but it does NOT re-run
     the AI layout stage (no `layout.json` rewrite, no re-tracking):
     the merge happens ON TOP of the existing `crop_path` (D-MC-3), so
     re-tracking would only waste GPU and risk discarding the human
     intent mid-pass. `dirty_set` emits `{"manual_crop"}` alone for a
     manual-only change.
  3. **Zero-is-valid normalization in `dirty_set`:** `None` and
     `ManualCrop(windows=[])` are the SAME semantic state (AI wins).
     The comparison runs on the NORMALIZED form, so e.g. clearing an
     empty-windows field to `None` never fires a pointless rerender.
  4. **The rerender lane consumes the EFFECTIVE path:** on ANY video
     pass where `resolve_manual_crop(plan).manual` is True, the plan
     handed to `render_mezzanine` carries
     `merge_manual_path(plan.crop_path, plan.manual_crop, source_w=…,
     source_h=…)` — source dims from the clip's OWN `layout.json`
     (`ClipLayoutArtifact.source_width/source_height`, the artifact the
     pass already reads; no probe dependency, no new I/O). Merging
     whenever manual resolves manual (not only when the token fired) is
     idempotent on unchanged input and guarantees the render NEVER
     shows a stale geometry. `ManualCropError` → `RerenderError` with a
     concrete "fix the manual crop and rerender" message (mirrors the
     existing `CutError` wrap). The input plan is never mutated — the
     merge lands on the `render_plan` copy only.
  5. **First-render fallback clears `manual_crop`** (added to
     `_FIRST_RENDER_CLEARED_FIELDS`): a pre-G2 clip's M7d render ran
     without manual geometry, so ADDING windows later must dirty —
     without this, `dirty_set` would compare set-vs-set and miss it.
  6. **Preview staleness honours the token:** a pending `"manual_crop"`
     change makes the tier-2 preview stale (the on-disk mezzanine no
     longer reflects the plan's geometry) — same honesty as a pending
     trim/layout, same concrete "run clipper rerender" message.
  7. **Artifact honesty flags stay in G3:** `render.json`/`layout.json`
     `manual_crop` records (D-MC-5) are the G3 lane's "render.json
     honesty" item — G2 changes NO artifact contract.

  **G2 outcome (2026-12-13, session 25, branch `manual-crop-g2`, commits
  `17b6dac` decisions → `482cddc` feat):** SHIPPED per the verdicts above.
  `overrides.resolve_manual_crop(plan) -> ResolvedManualCrop` (NEW model beside
  `ManualCrop` in `models/__init__.py`, m9-9 shape: `manual` / merged
  `windows` / `sources: {"crop_path": "clip"|"ai"}` — resolution NEVER rejects;
  validation stays in `manualcrop.validate_manual_crop`, G4 owns the 422
  coercion). `"manual_crop"` = its OWN dirty token (verdict 2 — NOT a
  `"layout"` alias): triggers the video pass, never relayout. `rerender_clip`
  merges the EFFECTIVE path via `merge_manual_path` with source dims from the
  clip's OWN `layout.json` (`source_width`/`source_height`), lands the merge on
  the `render_plan` copy (input plan never mutated — verdict 4), coerces
  `ManualCropError` → concrete `RerenderError`. `None` ≡ `ManualCrop(windows=[]`
  ) — one normalized comparison (verdict 3). `"manual_crop"` added to
  `_FIRST_RENDER_CLEARED_FIELDS` (verdict 5) + preview staleness honours the
  pending token (verdict 6). 18 red-first pins
  `tests/test_manualcrop_g2_2026_12_13.py` incl. end-to-end through the REAL
  `FixtureRenderAdapter`: `crop.cmd` differs for in-window keys, BYTE-IDENTICAL
  when manual is unset (trim-only dirty proves identity), no-op error path
  never reaches the adapter. Suite **2092/1**, ruff + ban-guard clean.
  Review: 0 hard / 2 judgements (token condition duplicated between
  `rerender_clip` and `_stale_reason` — deliberately different semantics,
  caption-only never stales the mezzanine; `_normalized_manual_crop` defined
  below its caller — module style) / 1 flagged: a `center_crop` clip with
  manual windows is a geometry no-op until **G3**'s explicit-window static
  variant (the card's own lane order — merge over an empty AI crop_path is
  identity by design). Merged `--ff-only` under the standing GO. NEXT lane:
  **G3 render consumption** (center_crop static variant + D-MC-5 honesty
  flags — verdict 7 deferred them here).

### G3 — render consumption  [`- [x]`]
- `face_track`: ZERO filter changes — it consumes the effective path;
  pin byte-identical `crop.cmd` when manual is unset, correct sendcmd
  lines when set.
- `center_crop`: the explicit-window static variant (D-MC-4) in
  `adapters/render.py`; CPU-only proof through the real ffmpeg CPU path
  (the repo's fixture discipline — no GPU/CUDA in tests); GPU render proof
  = recorded user-supervised item if the loop cannot run it (strata GPU
  policy), NOT a blocker for the CPU-fixture pin.
- `render.json` honesty (D-MC-5 flag); degradation note pinned.
- Acceptance: fixture render pins (both layouts), suite green.

  **G3 lane verdicts (2026-12-13, session 26, branch `manual-crop-g3` —
  recorded BEFORE code per the lane's spec-first rule):**
  1. **face_track / face_follow: ZERO adapter changes (verified).** The
     G2 rerender lane already lands the EFFECTIVE (merged) path on
     `render_plan.crop_path`, and both the FFmpeg adapter (`_write_crop_cmd`)
     and the fixture adapter generate `crop.cmd` from exactly that path via
     the pure `crop_cmd_from_path`. G3 adds the BOUNDARY pins (byte-identical
     `crop.cmd` when manual is unset; correct sendcmd lines for in-window
     keys when set) at the command level — no new code on this path.
  2. **center_crop explicit-window static variant (D-MC-4) = the tiktok
     static branch of `mezzanine_command` consumes the effective path's
     FIRST key when the clip resolves manual** (`resolve_manual_crop(plan)`
     `.manual` is True):
     - manual set + non-empty `crop_path` → `crop=w={k.w}:h={k.h}:x={k.x}:y={k.y}`
       with `k = crop_path[0]` (t=0). The G2 merge already put the manual
       even-int geometry on in-window keys; a window that does NOT cover
       t=0 leaves the first key at AI geometry → the static render shows
       the AI cell (D-MC-3 gap semantics hold for the static variant).
     - manual set + EMPTY `crop_path` → clean `MediaError` naming the M6e
       producer (the S4a `_face_track_first_key` discipline — no silent
       fallback).
     - manual UNSET → `_CENTER_CROP_VF` hardcoded center, BYTE-IDENTICAL
       (the binding product contract, pinned).
     - **w/h = the M6e cell from the effective path** (format-derived per
       D-MC-1 — the same `_center_window` cell the layout stage writes;
       603×1072 on a 1080p source), NOT the legacy hardcoded
       `trunc(ih*9/16/2)*2 × ih` expression (606×1080). Recorded: a
       manual-set static render therefore uses the M6e window size —
       manual WINS, size format-derived, one geometry vocabulary.
     - **Static-variant limitation (recorded, not refused):** the static
       vf is driven by the t=0 key only — windows starting after t=0 have
       no visible effect on a center_crop render, and the clip is NEVER
       promoted to sendcmd (D-MC-4 keeps the cheap static render). v1's UI
       ships whole-clip windows (G5), so windows start at 0; multi-segment
       static animation is a roadmap item (card §5).
     - **Landscape/square center_crop (fit_pad, no crop exists):** a manual
       window is a no-op there — nothing to move. Recorded limitation;
       G4/G5 target portrait formats.
     - portrait45 (S4a) branch: UNCHANGED — it already consumes
       `crop_path[0]`, so manual geometry flows through automatically via
       the G2 merge (pinned).
  3. **The worker first-render does NOT merge manual geometry** (recorded):
     manual crop is a QC-stage fix on an ALREADY-rendered clip — G2 verdict
     5 (first-render fallback clears the field) + G4 (the mirror triggers
     the rerender lane) define that product flow. The M7d render stage
     passes the stored plan through untouched; a manual set pre-first-render
     takes effect on the next rerender.
  4. **D-MC-5 honesty flags — ADDITIVE bools, `schema_version` stays 1:**
     `RenderArtifact.manual_crop: bool = False` (render.json) and
     `ClipLayoutArtifact.manual_crop: bool = False` (layout.json); writers
     record `resolve_manual_crop(plan).manual` — `stages/render.py`,
     `stages/layout.py`, `rerender.py`. Pre-G3 artifacts validate unchanged
     (additive default). The bool IS the m9-9 "which layer won" record —
     `manual_crop` has a two-layer vocabulary (clip | ai), no richer
     provenance table to write.
  5. **Degradation note (D-MC-5) = new pure helper + logged warnings**:
     `manualcrop.clamp_notes(manual, crop_path, *, source_w, source_h) ->
     list[str]` — recomputes each in-window key's UNclamped intended origin
     and reports edge-clamped axes and degenerate axes (window cell ≥
     source extent) as concrete note strings; a clean merge returns `[]`.
     `rerender_clip` logs one warning per note after the merge. The pure
     behavior (clamped/degenerate geometry never breaks, G1 pins) + the
     notes are pinned. Recorded judgement: the note surface is the log
     (the project's warning discipline, cf. CPU_RENDER_WARNING); the
     artifact contract stays a minimal bool.
  6. **Real-ffmpeg CPU proof (the card's acceptance):** a skipif-guarded
     test (real ffmpeg, `cpu_render=True`, NO GPU/CUDA) renders a red|green
     split 1920×1080 source through the explicit-window static variant —
     manual window centered at 0.9 lands fully in the green half (average
     color of the output proves the window MOVED) while the unset control
     stays mixed — plus the face_track sendcmd consumption of a merged
     path. **GPU render proof = recorded USER-SUPERVISED item** (strata
     holds all GPUs; per the card, NOT a blocker).
  7. **`FixtureRenderAdapter` UNCHANGED** (placeholder discipline); the
     geometry proofs live in the command-builder pins + the real-ffmpeg
     CPU test.

  **G3 outcome (2026-12-13, session 26, branch `manual-crop-g3`, commits
  `c226755` spec-first → `6506c0a` feat, ff-merged under the standing
  GO):** ALL 7 verdicts shipped as recorded. `adapters/render.py` tiktok
  static branch now consumes the EFFECTIVE path's t=0 key (w/h = the M6e
  cell) when `resolve_manual_crop(plan).manual`; manual + empty
  `crop_path` → clean `MediaError` naming the M6e producer; manual UNSET
  → `_CENTER_CROP_VF` byte-identical (pinned); portrait45 (S4a) and the
  landscape fit_pad branches flow unchanged (both pinned). NEW pure
  `manualcrop.clamp_notes` mirrors the merge's `_even_axis` arithmetic
  exactly (one note per window per axis; degenerate axes = "pinned to 0"
  notes); `rerender_clip` logs one warning per note before merging.
  ADDITIVE `manual_crop: bool = False` on `RenderArtifact` +
  `ClipLayoutArtifact` (schema_version stays 1; pre-G3 artifacts validate
  at the default — pinned); writers: `stages/render.py` + `rerender.py`
  (render.json) + `stages/layout.py` (layout.json) record
  `resolve_manual_crop(plan).manual`. Worker first-render does NOT merge
  (verdict 3 — pinned: the adapter receives the RAW AI path, the flag is
  still honest). face_track/face_follow: ZERO adapter changes (boundary
  pins). 23 red-first pins `tests/test_manualcrop_g3_2026_12_13.py`
  including the REAL-ffmpeg CPU proof (skipif-guarded, no GPU/CUDA):
  red|green split 1920×1080 source — the cx=0.9 manual window provably
  MOVED the crop (average-output-color probe, green) vs the mixed unset
  control, plus face_track sendcmd consumption of a merged path (clamped
  x=0 lands red; the crop.cmd bytes pinned). Suite **2115 passed /
  1 skipped**, ruff + ban-guard clean. Review 0 hard / 2 judgements
  (crop_vf f-string duplication with the S4a branch — kept for
  byte-auditability; `clamp_notes` re-walks the merge matcher — the
  docstring pins the mirror, sharing would refactor the fence-pinned G1
  core). **HANDOFF — USER-SUPERVISED GPU proof still owed:** render a
  manual-windowed clip on the GPUs (`source scripts/cuda_env.sh`)
  through the real NVDEC/NVENC path and confirm the manual geometry in
  the output; per verdict 6 this is recorded-not-blocking. NEXT lane:
  **G4 mirror + service**.

### G4 — mirror + service  [`- [x] SHIPPED session 27, 2026-12-13`]
- `POST /api/ui/clips/{id}/manual-crop` (the `apply_*` mutations.py
  pattern): set/replace windows OR clear (clear = back to AI, the reset
  path); overlap/bounds errors → `{error}` 422 verbatim; triggers the
  durable rerender task (existing lane, one job/clip at a time).
- Acceptance: contract pins (success shape, 422s, clear semantics, task
  enqueue), suite green. No UI yet — the API is testable standalone.

  **G4 lane verdicts (2026-12-13, session 27, branch `manual-crop-g4` —
  recorded BEFORE code per the lane's spec-first rule):**
  1. **Service core = NEW `qc_edits.set_manual_crop(clip_id, manual,
     cfg, conn)`** beside `set_manual_cut` — the trim-lane setter
     discipline exactly: `worker.worker_lock`, 404 on unknown job,
     validate BEFORE any write (rejected edit leaves `clip_plans.json`
     and the `clips` row byte-identical), `_replace_plan_in_artifact` +
     `_upsert_clip_row` under the lock. `manual=None` IS the clear/reset
     path (the setter writes the field to None; one representation).
  2. **Validation + 422 coercion = verbatim `ManualCropError` text via
     `QCEditsError`** (the `set_manual_cut` CutError pattern): the pure
     `manualcrop.validate_manual_crop` runs with the DURATION BOUND the
     G1 verdict 4 reserved for this mirror — `duration_s` = the clip's
     EFFECTIVE-CUT length (`overrides.effective_cut(legacy_ok=True)`;
     windows are clip-relative, and a clip with an invalid cut refuses
     the same way every other setter refuses). `ManualCropError` →
     `QCEditsError(str(exc))` — the EXISTING dispatcher answers 422 with
     the text verbatim; NO new exception type joins the dispatcher
     (ManualCropError keeps its G1 ValueError base for pure callers).
  3. **Body shape = structured JSON, parsed in the apply-half** (NOT
     `_flat_form` — that vocabulary flattens scalars; `windows` is a
     nested list): `{"windows": [{"start_s": …, "end_s": …,
     "center_x": …, "center_y": …}], "clear": <bool?>}`. Numeric fields
     must be JSON numbers (bools/strings/missing → concrete
     `window {i}: {field} must be a number` errors); unknown window keys
     hit the model's `extra="forbid"` → concrete "manual crop rejected —
     …" text. `clear: true` OR an empty/absent `windows` list BOTH mean
     clear (normalize to `None`, G2 verdict 3: None ≡ empty is one
     semantic state; clear wins if both are sent).
  4. **Apply-half = `mutations.apply_manual_crop(app, clip_id, body) ->
     str`** (the ONE copy the mirror consumes): `_current_clip_layer`
     first (404 before any 422), body → `ManualCrop | None`, then
     `qc_edits.set_manual_crop`. Returns the message without the task
     clause ("manual crop saved (N window(s))" / "manual crop cleared —
     back to the AI crop").
  5. **Mirror = `POST /api/ui/clips/{id}/manual-crop` in uimutate.py** →
     apply-half → then ENQUEUE the durable rerender task through the
     EXISTING Q6 lane: kind `"rerender"`, payload
     `{"relayout": false, "cpu_render": false}` (G2 verdict 2 — a manual
     crop NEVER relayouts), the same label/job_id/clip_id shape as the
     rerender mirror, `_ok(message + task clause, "/clips/{id}")`.
     Clear also enqueues: clearing after a manual render leaves the
     mezzanine stale — the task's dirty-set/NOOP_NOTE logic decides
     honestly whether anything re-renders.
  6. **Dedupe honesty: never 409 AFTER a successful write.** The Q6
     per-clip dedupe raises `TaskAlreadyQueued` when a rerender task is
     already queued; the mirror catches it and answers 200 with
     "· re-render already queued" (a 409 here would misreport a crop
     that IS saved — the dishonest-response class). Fresh enqueue appends
     "· re-render queued".
  7. **No UI surface in this lane** (card scope: "No UI yet — the API
     is testable standalone"). G5 owns the studio-side reads it needs:
     if the ReframeStage AUTO/MANUAL badge requires the current
     `manual_crop` on an envelope (studio regions or the clip rail),
     that is an ADDITIVE field decision at G5 lane time (same rail-plan
     discipline as F8's carry fields), not a G4 expansion.

  **G4 lane outcome (2026-12-13, session 27 — SHIPPED):** spec-first
  commit `eb953eb` (the 7 verdicts above, recorded BEFORE code) → feat
  commit `0603efb`. NEW `qc_edits.set_manual_crop` (verdicts 1–2 exactly:
  worker lock, effective-cut duration bound via
  `overrides.effective_cut(legacy_ok=True)`, `ManualCropError` →
  `QCEditsError` VERBATIM, `manual=None` = the one clear representation);
  `mutations.apply_manual_crop` = the ONE body-parse copy (verdicts 3–4;
  `_MC_WINDOW_FIELDS` DERIVED from `ManualCropWindow.model_fields` so a
  contract change surfaces in the parser); `api_manual_crop` mirror in
  uimutate.py after `api_rerender` (verdicts 5–6; reuses the rerender
  task shape + the TaskAlreadyQueued dedupe clause). 15 red-first pins
  `tests/test_manualcrop_g4_2026_12_13.py`: set+persist+enqueue (payload
  `{"relayout": false, "cpu_render": false}` proven from the task row),
  verbatim overlap/sorted/bounds/duration 422s with NOTHING written to
  either store, body-shape coercion (string/bool/missing → concrete
  number errors), unknown-key refusal, clear ×3 (flag / empty list /
  absent — all → None), replace-never-merge, dedupe honesty (200 not 409
  after a saved write), unknown clip 404 before 422. Suite **2130 passed /
  1 skipped**, ruff + ban-guard clean. Review 0 hard / 3 judgements:
  (a) the parser's concrete type checks PRE-EMPT pydantic coercion by
  design — JSON-number honesty needs the error text pinned, the model
  remains the second gate (`ManualCropWindow(**fields)` still runs, so a
  model-side constraint like bounds still fires); (b) `duration_s` is
  deliberately NOT in the mirror body vocabulary (G1 made it optional in
  the model; the mirror always uses the clip's effective-cut length — a
  client-sent duration would be a SECOND truth source); (c) `clear`
  accepts JSON bool plus "true"/"on"/"1"/"yes" strings (bool is the
  contract; strings are robustness, coerced in the one parser copy).
  ONE mid-lane pin refinement: the unknown-window-key refusal is done
  EXPLICITLY in the parser (unknown keys never reach the model, so the
  model's `extra="forbid"` could not fire) — same concrete
  "manual crop rejected — …" text verdict 3 promised, pinned. Suite
  baseline 2115/1 at lane start; NEXT lane: **G5 — studio ReframeStage
  manual controls** (the last G lane; drag/resize over the proxy, CDP
  drag probe end-to-end through this mirror).

### G5 — studio UI: ReframeStage manual controls  [`- [x]` — SHIPPED 2026-12-13, session 28]
- AUTO/MANUAL state (default AUTO = today; honest badge, the caption
  preview-badge precedent). Drag + resize the window over the proxy
  preview — CSS geometry over the already-loaded proxy, ON THE FLY, zero
  inference (the user's "quick enough" bar). Keyboard-accessible handles
  (every drag action has a key path). Window edits target the segment
  containing the playhead (v1: whole-clip window; contract is list-shaped
  for the per-segment follow-up). Reset-to-AI per clip. 390px clean.
- Acceptance: CDP drag probe end-to-end (drag → commit via G4 mirror →
  rerender task → honest state), a11y pins, ban-guard, dist rebuilt.

  **G5 lane verdicts (2026-12-13, session 28, branch `manual-crop-g5` —
  recorded BEFORE code per the lane's spec-first rule):**
  1. **Envelope read = ADDITIVE `manual_crop` on the CLIP EDITOR envelope**
     (`GET /api/ui/clips/{id}/editor`): `overrides.resolve_manual_crop(plan)`
     dumped — the resolved m9-9 shape `{manual, windows, sources}`, ALWAYS
     present (resolution never fails; `manual: false` IS the AUTO state).
     This settles G4 verdict 7's deferred decision: ReframeStage already
     fetches the editor envelope per selected clip (the tracking overlay
     rides it) — zero new endpoints, zero new fetch families. The TS type
     gains an OPTIONAL `manual_crop?` field: a stale server degrades to the
     AUTO state (honest), never a blank. The studio region envelope is NOT
     touched (the picker needs no crop data).
  2. **"Resize" under the frozen contract = TIME-EXTENT resize, not
     spatial.** `ManualCropWindow` stores ONLY center + time extent
     (D-MC-1: w/h derive from the format; a spatial resize would need a
     contract change this card forbids). So the lane's "drag + resize"
     ships as: DRAG moves the window center over the proxy; RESIZE adjusts
     the window's time extent (start_s/end_s) via draggable edge handles +
     keyboard sliders on a clip-duration segment strip — exercising the
     D-MC-2 gap semantics (AI fills what the window does not cover). The
     v1 default is the WHOLE-CLIP window (the card's own v1 scope);
     per-segment/multi-window editing stays the recorded follow-up.
  3. **Editor surface + geometry = on-demand `ManualCropPanel`** inside
     ReframeStage's control column: AUTO (= today's stage, unchanged)
     shows a quiet section + an "adjust crop manually" opener; the editor
     opens on demand (or automatically when the clip is already MANUAL) —
     its own VideoPreview of the proxy at NATIVE aspect (aspect from
     `loadedmetadata`; honest fallback until then), the window rect drawn
     in source-normalized coordinates with dimmed surroundings, pointer-
     capture drag + arrow-key nudging (±0.01, shift ±0.05 — the trim
     precedent's key path). Cell size = a pure TS helper MIRRORING
     `layouts._track_window`'s fit rule (recorded parity note: same rule,
     client-side; drift would show as a preview/render mismatch and the
     CDP geometry probe pins the clamp behavior). Center clamp mirrors the
     merge's origin clamp: center ∈ [w/2, 1−w/2] per axis (degenerate axis
     → pinned at 0.5). Draft edits are LOCAL until an explicit APPLY —
     never per-drag commits (the standing render-cost rule; the F8
     two-phase precedent).
  4. **Commit + reset ride the G4 mirror, replace-never-merge.** APPLY →
     `POST /api/ui/clips/{id}/manual-crop` with
     `{"windows":[{start_s, end_s, center_x, center_y}]}` (ONE window;
     times clip-relative over the clip's EFFECTIVE-CUT length — the same
     bound G4 validates against); the server message is the toast (its
     "· re-render queued" clause is the honest durable-task report), then
     the envelope reloads (badge flips to MANUAL from real state).
     RESET TO AI → `{"clear": true}` on the SAME mirror. An envelope with
     MORE THAN ONE saved window (API-only state; the v1 UI never creates
     one) BLOCKS the editor with an honest note — committing a single
     window would silently delete the others (data loss is never the
     two-phase preview's job).
  5. **AUTO/MANUAL badge + seed + copy.** A QuietBadge shows the honest
     state (`AUTO — AI crop` / `MANUAL — N window(s)`, the caption
     preview-badge precedent). The draft seeds from the SAVED window when
     manual; otherwise from the clip's CURRENT AI position — the latest
     tracking-overlay box at/before the stage playhead (hold-step, the
     TrackingBoundary discipline) when a layout exists, else dead center
     (0.5/0.5). The S4b copy that deferred "manual framing" to the clip
     editor's layout knobs is RE-AIMED (the real manual crop now lives
     here; the layout-knobs link stays as the secondary it always was).
     data-role hooks: `manual-crop-panel/-badge/-window/-apply/-reset/
     -open/-seg/-start/-end` (CDP + a11y probes).

  **G5 lane outcome (2026-12-13, session 28, branch `manual-crop-g5`
  off `d6143e4` — verdicts above committed spec-first at `3dded75`):**

  Shipped `3609db2` (+`f3cf4f2` CDP fix, +a11y pin): editor envelope
  carries `manual_crop` = `resolve_manual_crop(plan)` (always present,
  schema_version 1; optional TS field → stale server degrades to honest
  AUTO); NEW `components/ManualCropPanel.tsx` (badge, on-demand opener,
  native-aspect proxy preview + normalized window rect over dimmed
  scrims, pointer-capture drag + arrow-key nudge, TIME-extent segment
  strip with `role="slider"` handles, two-phase LOCAL draft, APPLY /
  RESET TO AI over the G4 mirror, >1-window BLOCK note) + NEW pure
  `lib/manualcrop.ts` (JSX-free — `cropCellFractions` mirrors
  `layouts._track_window`, `clampCenter` mirrors the origin clamp,
  `r2`/`r4` floor rounding); ReframeStage wiring + S4b copy re-aim.

  **Mid-lane amendments (recorded here, the living-doc rule):**
  - **`touched` flag** (`f3cf4f2`, CDP-caught): a freshly seeded draft
    is NOT dirty — APPLY stays honestly disabled ("no changes yet")
    until a real drag/nudge/edge move; the seed itself never counts as
    an edit (the first run of the CDP probe caught the inconsistency).
  - **Parity is a REAL behaviour test**: the pure helpers live in a
    JSX-free module so the pins run them through `node
    --experimental-strip-types` and compare against the actual Python
    `layouts._track_window` across 8 (source × aspect) cases — parity
    drift can no longer hide behind string pins. Banker's-vs-half-up
    rounding noted in the module docstring (no real proxy dims hit .5).

  Evidence: 15 red-first pins `tests/test_manualcrop_g5_2026_12_13.py`
  (envelope shape ×3 incl. studio-region fence; node parity ×2; source
  pins incl. a11y key paths, mirror reuse, two-phase, blocked note;
  dist + ban-guard). Suite **2145 passed / 1 skipped**, ruff + ban-guard
  + tsc + build clean. **CDP 22/22** on a seeded throwaway server
  (:8601, fresh `/tmp/g5cdp`, auth off, real ffmpeg proxy + moving
  layout track): panel + AUTO badge; opener; window seeded OFF-CENTER
  from the AI track (left=6.3% = the seeded 0.22 center, NOT 0.5);
  REAL pointer drag Δ=120.0px with ZERO disk writes (two-phase);
  APPLY → badge MANUAL from the RELOADED envelope + disk window at the
  dragged center (0.5371) + rerender task queued; ArrowRight nudge;
  segment start-handle drag → 0:05 window; RESET → AUTO + disk cleared;
  2-window API state → honest block note, no editor; 390px; console
  clean. Review 0 hard / 3 judgements (envelope-identity reseed on
  commit = by design; apply/reset catch duplication accepted; AUTO-state
  "any interacted draft is dirty" semantics). Harness lessons: CDP mouse
  coordinates are VIEWPORT coords — a below-the-fold panel drags into
  the void (tall viewport or scroll-into-view first); a crashed smoke
  run leaves an orphan chrome still polling → its stale console errors
  land in the NEXT run's buffer (kill strays, bracket the pkill
  pattern). Prod STILL pre-restart until the user runs
  `clipwebrestart`.

## 4. Constraints (bind every G lane)

- Additive-only contract changes (M9 precedent); NO schema_version bump;
  NO rename/removal of existing fields; unset → byte-identical (pinned).
- Pure core for all geometry/validation; I/O only at the edges; every
  adapter touched has a CPU fixture proof; tests never need GPU/CUDA.
- The F9 investigation (`docs/spec/studio-reframe.md`) is the AUTO-side
  companion — this card never degrades it and vice versa.
- Standing rules: one lane per session, standing merge GO, living-doc rule,
  glass paradigm + ban-guard on touched .tsx, committed dist fresh,
  "CDP or nothing" before merge, no sudo/prod/strata.

## 5. Out of scope (roadmap records — own cards later)

- Per-segment UI editing (contract supports it; UI is additive follow-up).
- Keyframe animation between manual windows (static per segment = v1).
- 4K / upsampling, XML export (product-refinement card §5).
- Auto-reframe intelligence BUILD (F9 follow-up card; eval bar frozen in
  `studio-reframe.md`).