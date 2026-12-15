# Card — subject-track-2026-12-14: universal subject reframe ("track what I pick") + active-speaker awareness

**Status: IN PROGRESS — UR-1 SHIPPED (2026-12-14, branch
`subject-track-ur1-2026-12-14`).** User GO given for the DOCS only
(2026-12-14); build lanes start on explicit confirm — the 2026-12-14
/next-lane session launch IS that confirm for UR-1. Investigation:
`docs/spec/studio-subject-track.md` (scope amended 2026-12-14 below).
Supersedes the earlier ST-1…ST-4 lane list in this file (narrow
"non-face box" framing — replaced after user correction the same day).

## 0. Why (user, 2026-12-14, verbatim gist)

> "this reframe tool is meant to automatically track the subjects we select
> … if there's an animal running across the screen it would auto track that
> animal as it ran — the tracking stays on the subject and the crop should
> be following that … It's not necessarily a non-face box, it should be
> smart selection where the user highlights some subject of interest or even
> multiple, subjects to queue the next cut."

Today's reframe auto-picks one of five layout enums and follows the most
persistent FACE track (YuNet faces only). The user's intent: **select a
subject (face OR animal OR object, one or many) and the crop locks onto it
for the whole clip; multiple subjects queue cuts.** Plus (2026-12-14 add):
**audio-side active-speaker awareness** so talking-head/podcast clips focus
the person actually speaking, not merely the most persistent face.

External input on record: two AI-assisted breakdowns of the OpusClip-style
feature (2026-12-14, user-supplied) — shot detection → subject/ASD →
smoothing → layout rules → sendcmd render. §2 maps them onto what we
already have; the card builds only the delta.

## 1. Verified current state (2026-12-14, code-read)

**Already exists (rebuild NOT needed — but IMPROVEMENTS ARE IN SCOPE,
2026-12-14 user ruling: "if we do a review of our code and find better ways
to do things, we should not restrict ourselves" — M3 shots, the pan law and
M7 render may each gain review-driven improvements in their own lanes; the
rule is only that no lane silently rewrites them and the persisted
contracts stay stable):**
- **Shot boundaries**: PySceneDetect via the scenes adapter → `shots.json`
  (M3); the pan law already hard-resets at every boundary. Google's step 1
  IS our M3.
- **Smoothing**: EMA (τ 0.8/0.5 s) + dead zone (10–20%) + velocity clamp
  (30–40%/s) in `layouts.py` — functionally the One-Euro/EMA family. No
  Kalman needed; Google's step 3 IS our `build_tracks`.
- **Layout rules**: five-value enum incl. side-by-side pair → stacked
  split_screen and facecam composite (`layouts.build_tracks`, Q4 format
  cells). Google's step 4 exists for faces; OCR screen-share detection does
  NOT (later tier).
- **Render + audio sync**: sendcmd-driven dynamic crop, NVDEC/NVENC,
  loudnorm'd AAC audio untouched by the crop (M7). Google's step 5 IS our
  M7.
- **Override precedents**: `manualcrop.py` (user window wins, AI fills
  gaps), `forced_layout`/`layout_source="manual"`, M6h freshness cache
  (knob-only re-layout skips the vision re-cut), `tracking_overlay.py`
  (boxes already surface in the studio editor).

**Missing (the actual work):**
1. Universal detection — YuNet is faces-only; no animals/objects.
2. Selection — no channel for a human to pick WHO/W HAT is followed.
3. Association quality — greedy IoU 0.3 + 3-frame gap dies on fast motion
   and occlusion (the "running animal" case).
4. Active speaker — no audio-visual focus decision; F9's "speech-linked
   crop focus" is co-presence only and is ADVISORY (frozen, separate lane).
5. Multi-subject — `summarize` collapses to dominant/persistent/pair; no
   "track these two, cut between them, queue the next one".
6. Cross-clip identity — tracks die with the clip; no project registry.

**GPU reality (verified 2026-12-14, `nvidia-smi` + multigpu card matrix):**
- GPU0 2080S: ORT CUDA EP + NVDEC/NVENC OK; **config `devices.vision:
  "cuda:0"`, and strata holds ~7/8 GB of it while serving** (it also serves
  the coding agent — BLOCKED.md GPU0-note pattern applies).
- GPU1/2 P100 (cc 6.0): NVDEC/NVENC + Ollama OK (proven), **ORT CUDA EP
  rejected** (proven 2026-12-10), ctranslate2 fp16/int8 rejected.
  **Nothing is dedicated to audio today — all audio work is CPU.**
- ASD-on-P100 (PyTorch sm_60 kernels in current wheels) is **UNVERIFIED** —
  lane UR-5 must verify or fall back to CPU; never assume.

## 2. Decisions (D-UR-1…8, recorded BEFORE any code per spec-before-code)

- **D-UR-1 — Detector: YOLO-class ONNX through the ALREADY-INSTALLED
  onnxruntime; no new Python packages for detection.** YuNet stays (faces
  are its strength); YOLO adds person/animal/object classes. Unified
  additive `Detection {box, conf, class_label, source}` feeds the existing
  pure association. **Model download: user-approved 2026-12-14** (YOLO11n
  ~6 MB / YOLO11s ~19 MB ONNX; install via the `scripts/install_models.sh`
  pattern, checksum pinned, no auto-download in code).
- **D-UR-2 — Association: ByteTrack's IDEA in pure Python, not BoxMOT.**
  Two-stage matching (high-conf first, then low-conf recovery) + longer
  gap tolerance in `tracking.py`'s existing idiom (no numpy, no torch,
  CPU-only tests). BoxMOT/BoT-SORT drag torch+numpy into a deliberately
  pure-Python core — rejected for the base lane.
- **D-UR-3 — Prompts: csrt first, SAM 2 gated.** Click-to-track on an
  UNtracked object = nearest YOLO detection to the click (or no-box →
  OpenCV CSRT from the clicked rect, already installed) propagated over the
  clip → synthetic track id. SAM 2.1 / GroundingDINO are a **user-gated
  tier** (torch + model downloads) built only on eval evidence.
- **D-UR-4 — Active speaker: separate additive lane, audio-first honesty.**
  Full ASD (TalkNet/Light-ASD class) needs model downloads + a framework
  whose Pascal support is unverified ⇒ UR-5 is gated and its GPU target is
  **GPU2 (P100) iff torch-sm_60 verifies on this box, else CPU**, with
  strata-contention rules (GPU jobs in a GPU-free window or small-batch
  CPU). Until ASD exists, "active speaker" copy stays the F9-honest
  "speech-linked co-presence" (D-F9-2 binds). The cheap intermediate
  (audio VAD × face presence — both artifacts already exist: `energy.json`,
  `words.json`) is the UR-5 fallback and is honest by construction.
- **D-UR-5 — Selection channel: `selection.json`-style ADDITIVE override,
  manualcrop precedence pattern.** Per clip: `{track_ids?: [...],
  prompt?: {...}} | null`. Unset ⇒ today's behaviour byte-identical
  (pinned). `track_ids` pinning re-lays-out from EXISTING artifacts
  (<2 s, M6h cache — no re-decode, no re-inference); prompt mode runs the
  UR-3 propagation pass first and REPORTS PROGRESS (never promised <2 s).
- **D-UR-6 — Multi-subject = resolve_targets + compile_crop_law.** Split
  `decide_layout`'s role: a pure `resolve_targets(tracks, summary,
  selection, shots)` → ordered timeline of
  `(start_s, end_s, target_track_ids, mode)`; a pure
  `compile_crop_law(timeline, tracks, shots, fmt)` feeds EACH segment
  through the EXISTING pan law. **Subject switches reuse the shot-boundary
  hard-reset semantics** (jump, no pan) — cut, never average.
  `decide_layout` itself keeps its enum signature (additive wrapper).
- **D-UR-7 — Persist ALL candidate tracks** (class labels + box histories
  + peak-conf thumbnail refs) in the layout artifact (additive field;
  default-null; old artifacts revalidate). The selection UI pins ids from
  this persisted set; no re-inference to browse candidates.
- **D-UR-8 — Cross-clip registry LAST, stats-first.** `subjects.json`
  project index keyed by class + appearance stats + spatial continuity;
  Re-ID embeddings are an eval-gated add-on (D-UR-4 discipline), not a
  launch requirement. "Queue the next cut of dog_01" ships on stats
  matching; embeddings only if eval shows stats lose identity.

- **D-UR-9 — contract stability is the Rust port's bridge (user, 2026-
  12-14: "we might want to do a rewrite in Rust").** Every artifact this
  card touches (Detection, selection, SubjectFocus, resolve_targets
  timeline) is plain validated data with pure functions over it — keep it
  that way: no behavior hiding inside adapters, no implicit state. A Rust
  rewrite of the pure core stays a port, not a redesign. (No Rust work is
  proposed or scheduled by this card.)

### UR-1 lane verdicts (recorded 2026-12-14, BEFORE code — spec-first)

1. **Time base:** the pure core takes CLIP-RELATIVE shot boundaries
   (the `build_tracks` convention), not absolute `Shot` objects — the
   card's `resolve_targets(…, shots)` sketch is refined to
   `shot_boundaries: list[float]`; a stage later converts with the
   existing `_shot_boundaries_in_window`. `duration_s` is a REQUIRED
   keyword (segments need the clip's tail).
2. **Unset semantics (D-UR-5 pin):** `selection is None` OR
   `track_ids == []` AND `prompt is None` ⇒ AUTO timeline
   (`[(0, duration, (dominant,) | (), "auto")]`) — today's behaviour
   byte-identical; auto-mode degradation is SILENT (faceless is
   normal — zero-is-valid; the M6c/M6f precedent).
3. **Queue-order presence (D-UR-6):** multi-id selection splits the
   clip at the shot boundaries inside `(0, duration)`; each segment's
   `target_track_ids` = the queue-order ids that have ≥1 box with
   `seg.start <= t < seg.end` (the timeline is self-describing —
   "why did it cut there" is answerable from it). A segment where NO
   queue id is present keeps `[]` (the compiler degrades it, verdict 5).
4. **Validation:** unknown track id / duplicate id / any non-None
   `prompt` in this lane ⇒ `SubjectError(ValueError)` with a concrete
   message (the UR-4a mirror coerces verbatim to 422 — manualcrop
   precedent). A prompt is NEVER silently ignored (D-ST-4 honesty):
   the message names UR-3 (propagation pass) as its producer; UR-3
   replaces the raise with the real path.
5. **Compile = reuse, never rewrite (D-UR-6):** each segment is built
   through the EXISTING pan law — `build_tracks(Layout.face_track, …)`
   on a synthetic single-target summary over the target's in-segment
   boxes, keys shifted to clip time. Segment boundaries are HARD CUTS
   (each build initializes fresh on its first detection = the
   shot-boundary jump semantics — cut, never average). The followed
   target per segment = the FIRST queue-order present id.
6. **Degradation (D-ST-4, honest + named):** followed target with a
   coverage gap longer than `LOSS_GAP_S` (= `tracking.BRIDGE_MAX_GAP_S`
   1.0 s — M6g's FROZEN "dropout vs loss" bar, NOT a new constant)
   emits `DegradedSpan(reason="drift_forward")` per uncovered run
   (leading / interior / trailing); a segment with NO present target
   emits `DegradedSpan(reason="no_detections")` and falls back to the
   M6f-J1 static centered window (the existing faceless face_follow
   fallback — reused, not reinvented; its aspect quirk is pre-existing
   and untouched). Auto-mode segments never emit spans (verdict 2).
7. **`decide_layout` is UNTOUCHED** (D-UR-6 frozen-core; the additive
   wrapper ships with the wiring lane, not UR-1 — no abstraction for
   a caller that does not exist yet).
8. **Contract placement:** new `models/subject_models.py` (m9-module
   precedent) re-exported from `clipper.models`; additive fields:
   `ClipPlan.selection`, `ClipLayoutArtifact.subject`,
   `ClipLayoutArtifact.candidates` (D-UR-7 field NOW, its writer is
   UR-3). `schema_version` stays 1 everywhere; pre-UR artifacts
   revalidate with the fields None (pinned).
9. **`Detection` is contract-only in UR-1** (D-UR-1 shape exactly:
   `box` normalized tuple + `conf` + `class_label` + `source`);
   UR-2 produces it, no validators beyond pydantic types here
   (validation lives with the producer, manualcrop discipline).

### UR-2 lane verdicts (recorded 2026-12-15, BEFORE code — spec-first)

1. **Model + source + checksum pin.** Official Ultralytics export
   `yolo11n.onnx` from the `ultralytics/assets` GitHub release
   **v8.4.0** — the ONLY first-party ONNX source (no `ultralytics`
   package needed for export, honoring D-UR-1's no-new-packages
   rule). 10,930,182 bytes; sha256
   `634279b40c07c6391472c51ad45b81ebc48706a9a1fe72dd3396322acd0c053b`
   — pinned in `scripts/install_models.sh`, which now VERIFIES the
   checksum after download (the YuNet section stays byte-identical).
   No auto-download anywhere in code; missing model ⇒
   `SubjectDetectorError` naming the exact installer command (the
   YuNet pattern). Contract verified against REAL ORT CPU inference
   before pinning: input `images` (1,3,640,640) float32 0..1;
   output `output0` (1,84,8400) — rows 0..3 = box cx,cy,w,h in INPUT
   pixels; rows 4..83 = 80 sigmoid class scores; a real TED-stage
   frame detects `person` @ 0.52/0.58 (>0.5).
2. **Pure decode → NEW pure module `src/clipper/yolodetect.py`**
   (the `facedec.py` pattern; the YuNet-specific module stays
   untouched). Frozen `COCO_CLASS_NAMES` (80) + `decode_yolo`
   (accepts (1,4+nc,N) and (N,4+nc); wrong channel count ⇒
   ValueError; score-filtered raw (x1,y1,x2,y2,conf,label) in INPUT
   pixels, deterministic anchor order) + pure letterbox geometry
   (`letterbox_params` / `unletterbox_box` — the Ultralytics
   fit-square + centered-pad convention, pad offsets left/top) + the full per-frame
   mapping `yolo_detections(output, frame_w, frame_h, ...)` =
   decode → unletterbox → NMS → normalize → `Detection` rows
   (source="yolo"). NMS REUSES `facedec.nms` (the existing
   deterministic greedy NMS — reuse-before-write, codegen rule 2).
3. **Unified mapping (D-UR-1) lives in the same pure module:**
   `unify_detections(faces, objects, *, duplicate_iou=0.3)` →
   list[Detection]. A `FaceDetection` maps to
   `Detection(source="yunet", class_label="face", conf=score)`;
   a YOLO object whose box IoU vs ANY face box >= `duplicate_iou`
   is DROPPED — "face class wins ties". The 0.3 duplicate bar is
   deliberately LOWER than the 0.5 NMS bar: a YuNet face box vs a
   full-body person box have low IoU (both may coexist as distinct
   candidates), while near-duplicate boxes are picker noise.
   Deterministic output order: faces (input order) then surviving
   objects (input order). Zero-is-valid: empty inputs → `[]`.
4. **Adapter → NEW `src/clipper/adapters/subjects.py`** (the
   `adapters/faces.py` pattern: LAZY ort/cv2 imports so the package
   import stays light, Protocol + Fixture + factory, not re-exported
   from `adapters/__init__.py` — the faces precedent): 
   `SubjectDetectorError(RuntimeError)`; `SubjectDetector`
   protocol (`detect(frame_bgr, t) -> list[Detection]`, `close()`,
   `name()`); `YoloOnnxDetector` — **CPU inference DEFAULT**
   (`CPUExecutionProvider`); the GPU0 path ONLY when
   `cfg.subjects.device == "cuda:<i>"`, behind
   `cuda_env.apply_cuda_env()` (the M12 in-process pattern) and
   FAILING LOUDLY if the CUDA EP is unavailable or not selected —
   never silent downgrade, never silent upgrade (D-UR-1: P100s never
   run ORT — the config default is cpu, so nothing changes for
   production until the operator opts in); letterboxed preprocessing;
   `name()` = `"yolo-onnx-cpu"` / `"yolo-onnx-cuda"`; 
   `FixtureSubjectDetector` (canned `Detection` rows keyed by frame
   index = round(t·fps) — the `FixtureFaceDetector` shape — records
   calls, returns copies, no rows = `[]`); factory
   `get_subject_detector(cfg)` (cpu default; fresh instance per call).
5. **Frame supply: "540p proxy, fps-capped" is INHERITED, not new.**
   The subject detector consumes the EXISTING M6a vision-segment
   frames (960x540 fit, fps ≤ `faces.vision_fps_cap`). UR-2 adds NO
   sampling knob and NO consumer wiring — UR-3/UR-4a own the wiring;
   a `detection_fps`-style cap belongs to the lane that drives
   detection over whole clips.
6. **Config:** NEW `SubjectsConfig` section `subjects:` (the
   `posting`/`sources` new-section pattern): `model_path: str =
   "data/models/yolo11n.onnx"`, `device: str = "cpu"` (cpu default —
   D-UR-1), `score_threshold: float = 0.3` (candidate-rich default
   for D-UR-7 — the picker UI browses candidates; consumers may
   re-filter), `iou_threshold: float = 0.5` (NMS), `det_size: int =
   640`. A `config.yaml` entry mirrors the faces-block style.
7. **No contract change, no artifact writes.** `Detection` already
   exists (UR-1); nothing persists in UR-2; `schema_version` stays
   1 everywhere. GPU bench/eval untouched (CPU proof only here).

### UR-3 lane verdicts (recorded 2026-12-15, BEFORE code — spec-first)

1. **Home + shape.** NEW pure `tracking.associate_subjects(
   detections_by_frame, *, high_conf=0.5, iou_threshold=0.3,
   max_gap_frames=5) -> list[CandidateTrack]` — the card names
   `tracking.py` for the association upgrade. It consumes the UR-1
   `Detection` rows (the UR-2 output vocabulary). The FACE path
   `associate` stays BYTE-UNCHANGED (the G2 face-regression bar):
   unified association is a NEW sibling, not a rewrite of the frozen
   M6c function.
2. **ByteTrack's IDEA in pure Python (D-UR-2).** Two-stage matching
   per frame: stage A matches HIGH-conf detections (`conf >=
   high_conf`) to active tracks; stage B uses LOW-conf detections ONLY
   to recover tracks stage A left unmatched — a low-conf detection
   NEVER creates a track (noise discipline). Greedy highest-IoU-first
   with the existing `associate` tie-break idiom (-iou, tid asc, det
   index asc); one detection matches at most one track and vice versa.
3. **Constant-velocity prediction** (the pure-Python stand-in for
   ByteTrack's Kalman): per track an EMA of centroid displacement
   (`VEL_EMA_ALPHA = 0.5`); matching runs against the last box SHIFTED
   by `vel * (gap + 1)`, shift capped at `PREDICT_MAX_SHIFT =
   BRIDGE_MAX_CENTROID_DIST` (0.30 — the M6g bar, reused not
   reinvented). This is what makes the fast-motion cases work: IoU-only
   matching splits a subject whose per-frame motion exceeds its own box
   width (the "running animal" case); last-box greedy also SWAPS ids on
   crossing subjects (pinned as a synthetic trap in the tests).
   AMENDMENT (mid-lane, recorded before the fix): a brand-new track
   starts at vel=0, so its FIRST motion frame has zero prediction and
   IoU 0 — velocity can never bootstrap. Acceptance gate therefore =
   `IoU(pred, det) >= iou_threshold` OR predicted-centroid distance
   `<= PREDICT_MAX_SHIFT` (the M6g bridge bar, same idiom as
   `bridge_tracks`); greedy ranking key gains distance as the secondary
   `(-iou, dist, tid, det_idx)` so centroid-only links order by
   proximity. Determinism + the crossing/id traps are re-pinned.
4. **Class coherence.** A match requires EQUAL `class_label` — a person
   track never absorbs a dog that crosses it (card §0's core case).
5. **Gap tolerance.** Default `max_gap_frames=5` vs the face path's 3
   ("longer gap tolerance", D-UR-2); gap counting/finalization is the
   same idiom as `associate` (gap > max ⇒ finalized; re-appearance
   after finalization = a NEW track — honest). `bridge_tracks` remains
   available downstream for >1.0 s rejoins (unchanged).
6. **Return shape.** `CandidateTrack` rows: `track_id` in
   first-appearance order, `class_label` from the track's first
   detection, `boxes` as (t, x, y, w, h) normalized, `thumbnail=None`
   (honest — thumbnail FILES are UR-4a's serving lane; the model is
   FROZEN, no contract change in this lane).
7. **Writer (D-UR-7).** NEW pure `subjects.attach_candidates(artifact,
   candidates) -> ClipLayoutArtifact` — the D-UR-7 write path: a NEW
   artifact with `candidates` attached (sorted by track_id); the input
   artifact is NEVER mutated. **Producer wiring** (running the unified
   detector over the clip's vision frames in the layout stage and
   calling the writer) is **UR-4a** — this lane's own line says "no
   model work", so the layout stage is NOT touched here and prod is
   unaffected; UR-4a's card/queue entries carry that scope explicitly.
8. **Tests (CPU-only, synthetic).** Fast-motion suite: crossing
   subjects (ids preserved through the naive-last-box swap trap),
   fast translation (one track where IoU-only association splits),
   brief occlusion (same id), leave-and-return (short absence keeps the
   id; absence beyond `max_gap_frames` = honest new id), class
   coherence, two-stage recovery + never-new-track-from-low-conf, the
   longer-gap-vs-face-path differential (a 4-frame gap keeps a subject
   track but splits the face path), determinism, and writer
   non-mutation + dump/validate round-trip.

### UR-4a lane verdicts (recorded 2026-12-15, BEFORE code — spec-first)

1. **Setter (`qc_edits.set_selection`)** — the trim/manual-crop setter
   discipline: `worker_lock`, validate BEFORE any write (a rejected
   selection leaves `clip_plans.json` AND the `clips` row byte-identical),
   then artifact + DB row under the lock. Validation reads the clip's
   OWN `layout.json`: missing artifact → a concrete `QCEditsError`
   ("run the layout stage first"); candidates absent/empty → a concrete
   error naming the subject detector + model install (honest, D-ST-4);
   unknown or duplicate track id → the `SubjectError` text VERBATIM via
   `QCEditsError` (the ManualCropError precedent — no new exception type
   joins the 422 dispatcher); a `prompt` is refused concretely (same
   verdict-4 message family as `resolve_targets` — never persisted, the
   dishonest-UX class). Duration bound = the clip's EFFECTIVE-CUT length
   (the `set_manual_crop` G1-verdict-4 rule); an invalid cut refuses
   exactly like `set_manual_cut`. `selection=None` IS the clear path
   (persists `selection=None` — back to automatic, byte-identical).
2. **Body parse (`mutations.apply_selection` + `_selection_from_body`)**
   — ONE copy; NOT the `_flat_form` scalar vocabulary (`track_ids` is a
   list). Field vocabulary DERIVED from `SubjectSelection.model_fields`
   (`_SELECTION_FIELDS` — a contract change surfaces here). Track ids
   must be JSON integers (bools/strings/floats refuse concretely);
   unknown keys refuse (extra="forbid" discipline — a typo'd field is
   never a silently dropped instruction); `clear: true` ≡ empty
   `track_ids` ≡ absent all mean CLEAR → `None` (one semantic state,
   clear wins if both are sent — the G2-verdict-3 normalization).
   404 (unknown clip) BEFORE any 422.
3. **Mirrors** — `POST /api/ui/clips/{id}/selection` (set/replace or
   clear) AND `DELETE /api/ui/clips/{id}/selection` (≡ clear — the
   loop-plan's named surface). A SAVED write enqueues the EXISTING Q6
   rerender task with `{"relayout": false, "cpu_render": false}` — the
   subject compile rides the persisted artifacts (verdict 4), NEVER the
   layout stage re-run. Dedupe honesty (the G4-verdict-6 precedent): a
   pre-queued rerender turns the task clause into "already queued" at
   200 — a 409 would misreport a selection that IS saved.
4. **Rerender consumption — the "pin → re-layout <2 s" clause.** NEW
   `"selection"` dirty token in `overrides.dirty_set` (its OWN
   invalidation, NOT a `"layout"` alias; zero-is-valid normalization:
   `None` ≡ `SubjectSelection(track_ids=[], prompt=None)`, so moving
   between the two spellings of unset never dirties). The video-pass
   condition gains `"selection"`. In the video pass, when the selection
   is SET: compile FROM THE CLIP'S OWN ARTIFACTS — persisted candidates
   → `FaceTrack` (`persistence=1.0`, `corner_affinity=None` — the UR-1
   test construction) → `summarize` (auto fallback) → `resolve_targets`
   → `compile_crop_law` (fmt = the plan's format) → `render_plan.crop_path`
   REPLACED with the compiled keys (the input plan is NEVER mutated —
   the manual-crop merge discipline; when BOTH selection and manual
   windows are set, the manual merge rides OVER the subject-compiled
   path — manual wins where set, the D-MC precedence). TIME AXIS:
   candidate box `t` is window-relative (0 = `plan.start`, the vision
   segment convention); the compiled keys live on the EFFECTIVE axis
   (0 = `cut_start`, the output-file convention the manual windows and
   `crop_cmd_from_path` already use) — boxes and shot boundaries shift
   by `cut_start − plan.start`. The compiled `SubjectFocus(track_ids,
   degraded)` is persisted into the clip's `layout.json` `subject` field
   (the D-MC-5 honesty precedent — `layout.json` is the ONE stage
   artifact a rerender may rewrite); degraded spans are ALSO logged as
   warnings. Unset selection → the AI path stands BYTE-IDENTICAL
   (pinned). `_FIRST_RENDER_CLEARED_FIELDS` gains `"selection": None`
   and the preview-staleness check gains the token.
5. **The <2 s bar is structural, not hopeful.** The compile reads ONLY
   persisted artifacts (`layout.json` + `shots.json`): zero decode, zero
   detector, zero vision-adapter calls. Pinned by (a) a <2 s wall-clock
   assertion over a seeded multi-candidate artifact and (b) a
   no-vision-call record in the fake-adapter harness.
6. **Producer wiring (UR-2/UR-3 into the layout stage).** `run_layout`
   gains an injected `subject_detector` parameter (the existing
   `detector`/`frame_reader` injection discipline); `None` = auto: build
   via `get_subject_detector(cfg)` IFF `cfg.subjects.model_path` exists
   on disk, else log ONE warning and keep candidates `None` (honest
   degradation — the model is NEVER auto-downloaded; prod has no model
   today, so every existing layout run stays byte-identical). Per frame:
   YOLO detections unify with the face detections (`unify_detections`,
   face-wins-ties) → after the loop `associate_subjects(unified,
   iou_threshold=cfg.subjects.iou_threshold)` → best-effort peak-conf
   thumbnails → `attach_candidates` BEFORE the artifact write. NO new
   config knobs (the gate is model-file presence). The face path
   (`associate`) stays BYTE-UNCHANGED — the G2 bar.
7. **Peak-conf thumbnails (serving lane, UR-3 verdict 6).** Bounded
   second pass: ONE `cv2.VideoCapture` seek per candidate at its
   peak-confidence time, the peak box cropped (padded, clamped to the
   frame) → JPEG at `clips/<id>/candidates/<tid>.jpg`; the candidate's
   `thumbnail` field = the clip-relative ref (`candidates/<tid>.jpg`).
   **AMENDED 2026-12-15 mid-lane (impl reality):** persisted
   `CandidateTrack` rows carry no per-box confidences (only the optional
   `peak_conf`), so there is no "peak time" to seek to — the shipped
   writer seeks the MIDDLE box of each track (the representative frame)
   and writes thumbnails for ALL candidates with one VideoCapture. The
   honesty bar is unchanged: best-effort, warn-and-None on any failure,
   never mutates the caller's candidates.
   ANY failure (undecodable segment, missing file) = warn + `thumbnail`
   stays `None` — thumbnails NEVER fail the stage (best-effort, the
   zero-is-valid rule).
8. **Serving (studio envelope — zero new endpoints).** Additive
   per-region fields on the EXISTING `GET /api/ui/jobs/{id}/studio`
   envelope (the S3/F5/F8 additive precedent): `selection` (the plan's
   dump or null), `candidates` (CandidateTrack JSON rows with
   `thumbnail` rewritten to a `/media/...` URL when — and ONLY when —
   the referenced file exists on disk; null list when the artifact or
   candidates are absent — honest, never fabricated) and `subject` (the
   persisted `SubjectFocus` dump or null — UR-4b's amber-span source).
   A stale server omits the fields; UR-4b types them optional and
   degrades honestly.
9. **Deliberate non-addition (scope guard).** NO new `render.json`
   flag this lane: the `layout.json` `subject` record IS the honesty
   record for the subject pass (the D-MC-5 `manual_crop` bool is NOT
   duplicated). Producer thumbnails for pre-existing artifacts are NOT
   back-filled (they appear on the next layout run — honest gap, no
   silent re-decode of old clips).
10. **Tests (CPU-only, one file `tests/test_subjects_ur4a_2026_12_15.py`).**
    Setter persistence + every verbatim 422 + nothing-written; dirty-token
    normalization; rerender E2E through the G3 fake-adapter harness
    (compiled crop path reaches the mezzanine plan; `subject` focus
    persisted with honest span names; unset = byte-identical; clear =
    back to auto; selection + manual-crop precedence); the <2 s +
    zero-vision structural pins; producer wiring with the injected
    FixtureSubjectDetector (candidates persisted, thumbnails written or
    honestly None; face path untouched) + the model-missing warn-and-skip
    path; mirror pins on the m9g seed harness (set/clear/DELETE/dedupe/
    404-before-422/body-shape); studio-envelope additive fields +
    thumbnail-URL honesty.

### UR-4b lane verdicts (recorded 2026-12-15, BEFORE code — spec-first)

1. **One additive SERVER field carries the cut markers — the client
   never reimplements resolution.** The card's "multi-subject cut
   markers on the timeline (resolved switch points)" needs the
   `resolve_targets` output, which no artifact persists today. The
   studio regions gain `subject_segments`: the resolved
   `TargetSegment` dumps, computed ONLY when the region's plan has a
   SET selection AND persisted candidates exist — same persisted-artifact
   reads as verdict 8 (`layout.json` + `shots.json`, zero decode,
   zero detector). ONE copy of the timeline build: the new
   `rerender.resolve_subject_timeline` helper is extracted from
   `_compile_subject_path` (shift + shot bounds + summarize +
   resolve) and BOTH the compile lane and the envelope call it —
   the envelope never grows a second parser beside the render path.
   Time axis = the EFFECTIVE axis (0 = `cut_start`), the same axis the
   compiled render lives on; the UI maps to source seconds via
   `effective_cut`. ANY failure (SubjectError, malformed artifact, no
   effective cut) → `null` — the envelope NEVER fails on the subject
   fields (the verdict-8 honesty rule extended).
2. **The mode toggle is mount-exclusion, not visibility.** "adjust
   crop" (ManualCropPanel) vs "pick subject" (the new
   `SubjectPickPanel`) — EXACTLY ONE panel is ever MOUNTED (the
   card's binding "never simultaneous" is structural: the other
   gesture's pointer handlers cannot exist while unmounted). Default
   "adjust crop"; the pick button is disabled with a concrete reason
   when the selected clip has NO candidates (prod today: no YOLO
   model ⇒ every clip honestly disabled — the lane ships inert in
   prod by construction, like UR-4a's producer).
3. **Drag-pick semantics (the card's "same pointer-capture drag rect,
   different semantics").** In pick mode a pointer drag draws a FREE
   rect over the native-aspect proxy; on release it SNAPS to the
   nearest persisted candidate's active box at the stage playhead
   (hold-step sampling — the TrackingBoundary discipline, not new
   inference) and pins that track id into the LOCAL draft queue.
   No candidate near the rect / no detections at all → an honest note,
   never a fabricated pin (D-ST-4). The prompt channel stays OUT of
   this lane: UR-4a verdict 1 refuses prompts concretely, so a prompt
   UI would be dishonest-UX — the card's ActivityDock-progress bullet
   ships when prompt mode does (UR-3 propagation + a setter change).
4. **Chip/overlay color parity from ONE palette.** A fixed queue
   palette lives in the pure `lib/subjectpick.ts` (module-level
   constant, cycled by queue index — cyan/violet/blue/fuchsia/soft
   rose; amber stays RESERVED for degraded spans, D-ST-4). The chip
   border, the candidate-strip pin state, the segment bands on the
   subject timeline, and the workspace-player overlay boxes all read
   the SAME `queueColor(index)` — chip color == overlay box color by
   construction, not by discipline.
5. **The subject timeline strip carries BOTH honesty layers.** Inside
   the panel (the manual-crop segment-strip idiom — not the workspace
   source timeline, which stays shot-markers-only): segment bands
   colored by the followed subject (first queue-order present id) with
   band edges = the cut markers (hover title answers "why did it cut
   there": time + switch target); degraded spans (`subject.degraded`)
   render OVERLAYING as amber segments with the reason in the title.
   The strip reads ONLY saved state (`subject_segments` + `subject`)
   — the render truth; the local draft queue is shown by the chips,
   never painted as if rendered.
6. **Two-phase commit through the UR-4a mirrors.** APPLY (disabled
   until a real interaction made the draft dirty — the G5 touched
   discipline) POSTs `{"track_ids": [...]}` to the existing selection
   mirror; RESET POSTs `{"clear": true}` (≡ the DELETE route's
   semantics through the ONE body-parse copy — no second delete
   client needed). Orphan saved ids (saved ∉ candidates — artifact
   replaced since) BLOCK apply with a concrete note (the G5 >1-window
   block pattern — the server would 422, the UI says why first).
   Success → envelope reload; the badge/strip/overlay flip from the
   RELOADED state, never the response text (G5 verdict 1).
7. **Overlay extension is additive and honest.** `TrackingHostState`
   gains an optional `subjects` list (track_id, class_label, color,
   boxes) lifted by ReframeStage from the region's SAVED selection +
   candidates; `TrackingBoundary` renders them with the SAME
   hold-step + window-clamp + downsampling discipline as the crop
   boundary (boxes are persisted truth — zero fabrication), labeled
   `class · #id` in the queue color. Unset/stale server → no subject
   boxes, the green crop boundary untouched.
8. **Tests.** Server: envelope `subject_segments` pins (present with
   real switches over a seeded two-candidate artifact; null for unset
   selection / no candidates / invalid selection — never a 500) + the
   refactor stays byte-green under the UR-4a compile pins. Client:
   source-level pins (mount-exclusion, mirror bodies `{track_ids}` /
   `{clear: true}`, thumbnail onerror-hide, amber data-roles, palette
   parity) + the `lib/subjectpick.ts` pure helpers run through node
   against REAL Python `resolve_targets` output (the G5 node-harness
   pattern — drift fails the suite). Web gates: ruff + ban-guard +
   tsc + build; CDP acceptance on a seeded throwaway server (pick →
   apply → persisted selection + reloaded badge; clear path; 390px;
   console clean).

### UR-6a lane verdicts (recorded 2026-12-15, BEFORE code — spec-first)

Lane: **UR-6a — eval harness build (CPU)** (queued in the loop plan 2026-12-15,
session 37). The runner does NOT run the eval verdict — UR-6 stays
user-gated on the FROZEN held-out labels (`docs/spec/ur6-labels.md` is
generated, UNFILLED). UR-6a ships the harness so the verdict is ONE
command away once labels exist. Verdicts:

1. **D-UR6A-1 — read-only over prod artifacts.** The runner NEVER writes
   into the data root: detections, candidate tracks, and the pinned
   selection all live IN MEMORY (`ClipPlan.model_copy`); the only file it
   writes is the `--out` report. No re-layout, no `clip_plans.json`
   rewrite, no thumbnails on disk.
2. **D-UR6A-2 — the path under test IS the production path.** Compile goes
   through the REAL `rerender._compile_subject_path` (the UR-4a
   artifacts-only path: persisted candidates → shifted boxes →
   `resolve_subject_timeline` → `compile_crop_law`), never a reimplementation.
   G5 measures wall time around exactly that call (pin → crop_path).
3. **D-UR6A-3 — candidate sourcing hierarchy.** Per labeled clip: (a)
   persisted `layout.json` candidates when present (prod truth, zero
   inference); else (b) an in-process detection pass mirroring the
   producer loop — YuNet face + YOLO object detections per vision.mp4
   frame, `unify_detections` (face wins ties), `associate_subjects` with
   the cfg thresholds — results held in memory only; else (c) honest
   "cannot compute" for that clip (no model installed → the report says
   so and names `scripts/install_models.sh`; it NEVER downloads).
4. **D-UR6A-4 — the pin is DERIVED from the labels, honestly named.**
   The runner pins the candidate track whose box-time coverage best
   overlaps the user's PRESENT ranges (normalized overlap mass);
   CATEGORY `two-person` pins the top TWO in coverage order (queue
   order = priority, D-UR-6). The report shows the pin + its coverage
   fraction — a pin that matches the labels poorly is VISIBLE, never
   papered over (it drags G1, which is the honest signal).
5. **D-UR6A-5 — G1 lock-on measurement.** Samples every 0.5 s inside the
   labeled PRESENT ranges; per sample the pinned subject's box = its
   nearest detection within 0.5 s (NONE = a MISS, counted against the
   clip — detection failure is an eval failure, never an exemption);
   locked = the box center falls inside the compiled crop window
   (hold-step lookup of the compiled keys, px vs normalized conversion
   through the layout's source dims). Bar: ≥ 90% (card §4 G1; fast-motion
   clips reported separately per the bar's own honesty clause).
6. **D-UR6A-6 — G3 honest loss.** Every labeled LOST range LONGER than
   `subjects.LOSS_GAP_S` must overlap a compiled `DegradedSpan`
   (`drift_forward`/`no_detections`); shorter gaps are association
   jitter, exempt. "Zero silent garbage" = compiled keys finite and
   in-bounds — any violation is reported as a hard G3 failure.
7. **D-UR6A-7 — G4 switch alignment.** For two-pinned clips: the cut
   timeline's interior switch points must land within 0.5 s of a shot
   boundary OR inside a parseable labeled SPEAKER range. Free-form
   SPEAKER text that does not parse to ranges → alignment measured
   against shot boundaries ONLY, with an honest note (the bar's
   ≥ 80% still applies). Single-pin clips: G4 = N/A per clip, listed.
8. **D-UR6A-8 — NO-GO-safe + honest gates.** An UNFILLED worksheet
   (all `____`) produces a report stating the verdict is **PENDING**
   (labels owed by the user) — never a fabricated NO-GO, never a crash.
   Every gate that cannot be computed says so concretely (missing
   candidates / missing model / unparseable labels). G2 (face
   regression) and G6 (cost/honesty) are reported from the EXISTING
   suite pins (file references + facts); `--pins` upgrades those rows
   by actually running the UR test subset and pasting the counts.
9. **D-UR6A-9 — `--dry-run` = plumbing proof, never a verdict.** A
   synthetic in-memory scenario (two moving subjects + a loss gap + a
   shot boundary + filled synthetic labels) runs through the REAL
   parse → pin → resolve → compile → gate machinery with NO model, NO
   disk artifacts, NO user labels. The report is stamped
   "DRY-RUN — plumbing proof, NOT a verdict".

Mid-lane discovery (2026-12-15, session 37): **the YOLO model IS
installed on this box** — `/mnt/rai-storage/clips/models/yolo11n.onnx`,
sha256 `634279b4…053b` = EXACTLY the `install_models.sh` pinned hash,
and `config.yaml` `subjects.model_path` already points at it. The
"prod has no model / pick UI inert" fact in AGENTS.override.md + the
skills is now STALE for any FUTURE layout run (those auto-construct the
detector from model presence — UR-4a verdict 6); already-rendered clips
are unaffected (their `layout.json` candidates stay null until a
re-layout). The UR-6a real mode therefore exercises hierarchy branch
(b) today and (a) after any re-layout.

### UR-6a outcome (SHIPPED 2026-12-15, session 37)

All 9 verdicts shipped as specced. Spec-first verdicts `1b7d870` → feat
`1f52676` (branch `subject-track-ur6a-2026-12-15`). NEW
`scripts/ur6_eval.py` (worksheet parse → derived pin → REAL
`rerender._compile_subject_path`/`resolve_subject_timeline` → G1/G3/G4/G5
metrics → §8-ready markdown; `--dry-run` synthetic plumbing proof through
a THROWAWAY temp shots.json; `--pins` runs the UR test subset for the
G2/G6 rows; `--clip`/`--stride` scoping knobs; read-only fence: no
`write_text_file` anywhere, selection rides `ClipPlan.model_copy`). 20
red-first pins `tests/test_ur6_eval_harness_2026_12_15.py`; suite
**2361 passed / 1 skipped**, ruff clean. Review 0 hard / 3 judgements
(`evaluate_label` length — single-reason orchestrator; `assert` fence in
the dry-run path; one in-lane fix: the report G3 cell now counts silent
garbage as FAIL, not only uncovered LOST). Mid-lane contract refinement
(recorded): `loss_metrics.passed` = the LOST-coverage half ONLY —
`garbage` is reported separately and every consumer (verdict math +
report) counts it as a hard failure, per D-UR6A-6. Real-mode smoke over
the REAL data root: worksheet parses 31 clips, verdict **PENDING** with
the explicit "NOT a NO-GO" line, G6 model-hash row **MATCHES** the
install_models.sh pin. UR-6 remains user-gated on the FILLED worksheet:
`python scripts/ur6_eval.py --labels docs/spec/ur6-labels.md --out
/tmp/ur6-eval.md` then paste into `studio-subject-track.md` §8.

## 3. Lanes (order frozen; one lane per session per the session-loop rule)

- [x] **UR-1 — contracts + pure core.** Additive `Detection`/`SubjectFocus`
      (+degraded spans)/`selection` fields on the layout & clip-plan
      artifacts; `resolve_targets` + `compile_crop_law` pure functions with
      shot-boundary-style target switching; old artifacts revalidate
      unchanged (pinned by tests). CPU-only.
      **SHIPPED 2026-12-14** (branch `subject-track-ur1-2026-12-14`,
      verdicts `d98b186` spec-first → feat `82c2741`): new
      `models/subject_models.py` (Detection/DegradedSpan/SubjectFocus/
      SubjectPrompt/SubjectSelection/CandidateTrack/TargetSegment,
      all extra="forbid") re-exported from `clipper.models`; additive
      `ClipPlan.selection` + `ClipLayoutArtifact.subject`/`.candidates`
      (defaults None, schema_version stays 1, pre-UR payloads pinned
      revalidating); NEW pure `clipper/subjects.py` (`LOSS_GAP_S =`
      `tracking.BRIDGE_MAX_GAP_S`, `SubjectError(ValueError)`,
      `resolve_targets`, `compile_crop_law`) — compile REUSES
      `build_tracks(face_track)` (byte-identity to the existing
      face_track build pinned key-for-key); 27 red-first pins
      (`tests/test_subjects_ur1_2026_12_14.py`), m9 ClipPlan field-set
      fence re-aimed (G1 precedent); suite 2177/1, ruff + ban-guard
      clean. No consumer yet — unset selection is byte-identical by
      construction (wiring is UR-4a).
- [x] **UR-2 — universal detection adapter.** YOLO ONNX through ORT
      (model install script + checksum pin, D-UR-1); unified Detection
      mapping (YuNet ∪ YOLO, face class wins ties); CPU inference default
      (540p proxy, fps-capped); GPU0 path behind existing `cuda_env.py`
      discipline. Tests use Fixture detectors (no model, no GPU).
      **SHIPPED 2026-12-15** (session 31, branch
      `subject-track-ur2-2026-12-14`, verdicts `978eccb` spec-first →
      feat `14f468a`): NEW pure `src/clipper/yolodetect.py` (official
      ultralytics `yolo11n.onnx`, sha256-pinned; numpy+only decode of the
      1×84×8400 output; 640 centered letterbox + unmap; per-frame
      zero-is-valid with warning; `unify_detections` face-wins-ties at
      IoU 0.3, deterministic, reuses `facedec.nms`) + NEW
      `src/clipper/adapters/subjects.py` (`SubjectDetector` protocol;
      `YoloOnnxDetector` CPU-first default, `cuda:<i>` opt-in failing
      LOUD with the cuDNN/cuBLAS cause; lazy cached ORT session; frames
      INHERITED per detection, never sought; `FixtureSubjectDetector`
      scripted per-frame) + `SubjectsConfig` + `subjects:` config block +
      install_models.sh YOLO section (checksum verified fresh AND
      already-present; YuNet section untouched; no new Python packages).
      Model verified pre-pin: 10,930,182 bytes, real ORT CPU inference on
      a real TED frame → `person` @ 0.52. 27 red-first pins
      (`tests/test_subjects_ur2_2026_12_15.py`; real-model smoke
      skipif-gated on the installed onnx). Suite 2204/1, ruff + ban-guard
      clean; manual smoke: real adapter `person` @ 0.891 + synthetic face
      unified as SEPARATE candidates. Review 0 hard. NO consumer wiring
      (UR-4a owns it) — prod unaffected. NEXT lane: UR-3 (association
      upgrade; ASD is UR-5, gated).
- [x] **UR-3 — association upgrade.** Two-stage high/low-conf matching +
      gap tolerance in `tracking.py` (pure Python, D-UR-2); fast-motion
      synthetic tests (crossing subject, brief occlusion, leave-and-return);
      persist-all-candidates writer (D-UR-7).
      **SHIPPED 2026-12-15 (session 32, branch `subject-track-ur3-2026-12-15`):**
      NEW pure `tracking.associate_subjects` (two-stage high/low-conf
      matching, EMA constant-velocity prediction capped at the M6g 0.30
      bar, class coherence, 5-frame gap; face `associate` byte-unchanged)
      + `subjects.attach_candidates` (pure writer, input never mutated).
      Mid-lane amendment recorded in verdict 3: centroid-distance
      acceptance gate bootstraps velocity (new tracks start vel=0).
      17 red-first pins; suite 2221/1, ruff+ban-guard clean. Verdicts
      `a1cec40` → feat `6ed22ad`. NO producer wiring (UR-4a) — prod
      unaffected. NEXT lane: UR-4a.
- [x] **UR-4a — selection API + candidate persistence.** `POST/DELETE
      /clips/{id}/selection` (manualcrop mirror: typed 422, json fetch
      family); candidate tracks + peak-conf thumbnails served for the UI;
      pin → re-layout <2 s from artifacts (M6h cache, no re-decode).
      **SHIPPED 2026-12-15** (branch `subject-track-ur4a-2026-12-15`,
      verdicts `81d3c78` spec-first → feat `8f7b62a`): `qc_edits.
      set_selection` (worker-lock + validate-before-write; every 422
      verbatim; clear path), `mutations.apply_selection` (ONE body-parse
      copy, model-derived `_SELECTION_FIELDS`, int-strict ids, 404
      before 422), mirrors `POST`+`DELETE /api/ui/clips/{id}/selection`
      (Q6 task `{"relayout": false, "cpu_render": false}`, dedupe →
      "already queued" at 200), `"selection"` dirty token (own
      invalidation + preview staleness + first-render clear), rerender
      compile lane (candidates → `candidate_face_tracks` → `summarize`
      → `resolve_targets` → `compile_crop_law`; TIME shift by
      `cut_start − plan.start` on box `t` AND shot boundaries; manual
      crop merges OVER the subject path; `SubjectFocus(track_ids,
      degraded)` persisted into `layout.json` `subject` + warning
      lines; unset byte-identical pinned; clear = auto), producer wiring
      (`run_layout(subject_detector=None)` auto-constructs from
      `cfg.subjects.model_path` presence, warn-and-skip otherwise —
      model NEVER auto-downloaded; per-frame `unify_detections` +
      `associate_subjects` + `attach_candidates`; face path untouched),
      thumbnails (ONE cv2.VideoCapture for ALL candidates, best-effort,
      AMENDMENT: representative MIDDLE box — persisted CandidateTrack
      rows carry no per-box confidence, so the card's "peak-conf" wording
      is amended here + in the loop plan), additive per-region studio
      envelope fields (`selection`/`candidates`/`subject` +
      existence-checked thumbnail URLs; zero new endpoints). 37
      red-first pins (`tests/test_subjects_ur4a_2026_12_15.py`) incl.
      the <2 s + zero-vision structural pins (0.41 s measured) and the
      model-missing warn-and-skip path. Suite 2258/1, ruff + ban-guard
      clean. NO UI in this lane (UR-4b); prod has no YOLO model so the
      producer lane stays inert until the user installs it.
      **AMENDMENT (2026-12-15, mid-lane):** verdict-7 thumbnails use the
      MIDDLE box of each track as the representative frame, not
      "peak-conf" (CandidateTrack persists no per-box scores); verdict-4
      clear-semantics refined: the layout.json `subject` record is
      rewritten on the SAME video pass that clears a selection (the
      stale-record honesty path), pinned by the clear-test's move-cut
      render. Both recorded before merge.
- [x] **UR-4b — studio subject-pick UI — SHIPPED 2026-12-15 (session 34,
      branch `subject-track-ur4b-2026-12-15`).** Lane verdicts above are
      the binding record; outcome summary:
      * **Server**: ONE additive studio-region field `subject_segments`
        (resolved `TargetSegment` dumps, effective time axis) via NEW
        `rerender.resolve_subject_timeline` — extracted so the compile
        path and the envelope share ONE timeline build; computed only
        when the plan has a SET selection AND persisted candidates
        exist; ANY failure → null (never fails the page).
      * **UI**: ReframeStage mode toggle (MOUNT EXCLUSION —
        `ManualCropPanel` vs `SubjectPickPanel`, exactly one mounted,
        default adjust); NEW `SubjectPickPanel.tsx` — candidate strip
        (thumbnails + class labels + queue-palette chips), drag-snap pick
        over the native-aspect proxy (release snaps to the nearest
        persisted box at the playhead, hold-step, honest miss note),
        subject timeline strip (segment bands + amber degraded spans with
        reasons, saved-state only), two-phase APPLY/RESET through the
        UR-4a mirrors, orphan-saved-id BLOCK note; pick mode disabled
        with the install pointer when the clip has no candidates (prod
        today — inert by construction).
      * **Overlay**: additive `TrackingHostState.subjects?` — queue-
        colored labeled boxes on the workspace player, SAME hold-step +
        downsampling discipline; unset/stale server → no boxes.
      * **Pure**: `lib/subjectpick.ts` — ONE palette (`QUEUE_PALETTE`),
        amber reserved for degraded (D-ST-4), `activeBoxes`/`nearestPick`/
        `followedAt`/`togglePin`.
      * Prompt channel: OUT of this lane (per verdict 3). Multi-subject
        cut markers: delivered as the subject timeline strip's segment
        boundaries (the resolved switch points), not separate timeline
        furniture.
      Evidence: 20 pins `tests/test_subjects_ur4b_2026_12_15.py`
      (red-first `51adbc1`); suite **2278/1**; ruff + ban-guard + tsc +
      build clean; **CDP 19/19** on a seeded throwaway server (m9g tree +
      person/dog candidates + real proxy: defaults → toggle → strip →
      pin → APPLY persisted `[0]` + segments computed → badge/strip →
      RESET → 390px → console clean). Review 0 hard / 2 judgements
      (double shot-bounds read in the compile path; envelope `subject`
      null until a re-layout compiles it — honest). NEXT: UR-5/UR-6 are
      user-gated SKIPs.
      <details><summary>original lane spec (kept for the record)</summary>
      Frontend design verified against
      `web/ui/src/` 2026-12-14 — the primitives exist:
      * **mode toggle on ReframeStage**: "adjust crop" (today's
        ManualCropPanel gesture) vs "pick subject" — the SAME pointer-
        capture drag rect, different semantics. The two gestures are NEVER
        simultaneous: mode is explicit, never gesture-ambiguous (design
        risk, binding).
      * **candidate strip** (new component): thumbnails + class labels from
        UR-3; click to pin/unpin, multi-select.
      * **pinned-subject chips** with drag-to-reorder = the cut queue;
        chip color == overlay box color.
      * **overlay**: pinned subjects persistently colored/labeled
        (TrackingBoundary already hosts boxes); **degraded spans render as
        amber timeline segments** (D-ST-4 honesty made visible).
      * **multi-subject cut markers** on the timeline (resolved switch
        points, like shot markers) — "why did it cut there" answerable.
      * prompt-mode progress rides **ActivityDock** (exists).
      * "clear selection" restores automatic byte-identically.
      Web gates: ban-guard/tsc/build.
      </details>
- [ ] **UR-5 — active-speaker lane (GATED).** Verify torch sm_60 on GPU2
      (one command, record result); if verified → ASD model on GPU2 in a
      GPU-free window; else CPU ASD or the VAD×presence fallback (D-UR-4).
      Model downloads: separate explicit user approval. Until then F9-honest
      copy only.
- [x] **UR-6a — eval harness build (CPU).** `scripts/ur6_eval.py` consumes
      the filled `docs/spec/ur6-labels.md` worksheet + the clip artifacts:
      derived pins (D-UR6A-4), the REAL production compile path
      (D-UR6A-2), G1/G3/G4/G5 computed, G2/G6 reported from existing
      pins, §8-ready report, NO-GO-safe on unfilled labels (D-UR6A-8),
      `--dry-run` plumbing proof (D-UR6A-9). Verdicts D-UR6A-1…9 above
      bind. The human G-criteria in §4 stay FROZEN/untouched.
      **SHIPPED 2026-12-15** (branch `subject-track-ur6a-2026-12-15`,
      verdicts `1b7d870` spec-first → feat `1f52676`): see the UR-6a
      outcome block above. 20 pins; suite 2361/1, ruff clean.
- [ ] **UR-6 — eval + verdict.** Run the FROZEN bar (§4) via the UR-6a
      harness (`python scripts/ur6_eval.py --labels docs/spec/ur6-labels.md
      --out /tmp/ur6-eval.md`, then paste into `studio-subject-track.md`
      §8); flip GO/PARTIAL/NO-GO honestly; propose D-UR-3-SAM2 /
      D-UR-8-embeddings ONLY on evidence. Hard-gated on the FILLED
      worksheet (human labels) — not loop-workable until then.

## 4. Evaluation bar (FROZEN before any run — GO requires ALL)

Held-out: ≥ 8 clips — ≥ 2 non-face subjects (animal/vehicle), ≥ 2
fast-motion, ≥ 2 talking-head/podcast (two-person), ≥ 2 face-clips
(regression). Human labels: subject-present frames, loss frames, actual
speaker where audible.

- **G1 lock-on:** user-pinned subject inside crop ≥ 90% of labeled visible
  frames (fast-motion measured separately, honest sub-bar named).
- **G2 face regression:** clips with NO selection produce byte-identical
  artifacts + crops to pre-build (pinned).
- **G3 honest loss:** every loss event emits a degraded span; zero silent
  garbage windows.
- **G4 multi-subject:** two pinned subjects in one wide shot ⇒ clean
  stabilized CUTS between them (no split-the-difference pan); switch points
  align to shot boundaries or labeled speech/motion activity ≥ 80%.
- **G5 prompt latency:** track_id pin → new crop_path < 2 s (measured);
  prompt mode reports progress and completes without blocking other jobs.
- **G6 cost/honesty:** UR-1…UR-4 add ZERO downloads beyond the approved
  YOLO file and ZERO new Python packages; tests 100% CPU-only; ASD lane
  records its GPU-verification verdict either way.

## 5. Hard rules for this card

- No new Python dependencies without asking (standing rule) — ORT/opencv
  already installed are the sanctioned stack; torch (UR-5 gated) and
  SAM2/GroundingDINO (D-UR-3 gated) each need explicit approval + their own
  lane.
- Model downloads: YOLO approved 2026-12-14 (UR-2 only); ASD models and
  everything else need SEPARATE approval.
- Tests CPU-only (Fixture detectors); GPU jobs (bench/eval) follow the
  BLOCKED.md GPU0-note pattern — strata stopped or CPU path; P100s never
  run ORT (proven) and never assume torch-sm_60.
- Layout core (`decide_layout` enum semantics) FROZEN — additive wrapper
  only (D-UR-6, D-F9-4 lineage).
- `manualcrop` composition: manual windows still WIN at render; this card
  changes where the AI crop comes from, not the override precedence.
- Acceptance per lane: pytest + ruff green before/after; pre-landing-review
  on the diff; docs sync at the end (AGENTS.md, milestones.md, this card,
  skills).