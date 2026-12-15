# Card — subject-track-2026-12-14: universal subject reframe ("track what I pick") + active-speaker awareness

**Status: PLANNED — NOT STARTED.** User GO given for the DOCS only
(2026-12-14); build lanes start on explicit confirm. Investigation:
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

## 3. Lanes (order frozen; one lane per session per the session-loop rule)

- [ ] **UR-1 — contracts + pure core.** Additive `Detection`/`SubjectFocus`
      (+degraded spans)/`selection` fields on the layout & clip-plan
      artifacts; `resolve_targets` + `compile_crop_law` pure functions with
      shot-boundary-style target switching; old artifacts revalidate
      unchanged (pinned by tests). CPU-only.
- [ ] **UR-2 — universal detection adapter.** YOLO ONNX through ORT
      (model install script + checksum pin, D-UR-1); unified Detection
      mapping (YuNet ∪ YOLO, face class wins ties); CPU inference default
      (540p proxy, fps-capped); GPU0 path behind existing `cuda_env.py`
      discipline. Tests use Fixture detectors (no model, no GPU).
- [ ] **UR-3 — association upgrade.** Two-stage high/low-conf matching +
      gap tolerance in `tracking.py` (pure Python, D-UR-2); fast-motion
      synthetic tests (crossing subject, brief occlusion, leave-and-return);
      persist-all-candidates writer (D-UR-7).
- [ ] **UR-4a — selection API + candidate persistence.** `POST/DELETE
      /clips/{id}/selection` (manualcrop mirror: typed 422, json fetch
      family); candidate tracks + peak-conf thumbnails served for the UI;
      pin → re-layout <2 s from artifacts (M6h cache, no re-decode).
- [ ] **UR-4b — studio subject-pick UI.** Frontend design verified against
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
- [ ] **UR-5 — active-speaker lane (GATED).** Verify torch sm_60 on GPU2
      (one command, record result); if verified → ASD model on GPU2 in a
      GPU-free window; else CPU ASD or the VAD×presence fallback (D-UR-4).
      Model downloads: separate explicit user approval. Until then F9-honest
      copy only.
- [ ] **UR-6 — eval + verdict.** Run the FROZEN bar (§4); paste results
      into `studio-subject-track.md` §8; flip GO/PARTIAL/NO-GO honestly;
      propose D-UR-3-SAM2 / D-UR-8-embeddings ONLY on evidence.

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