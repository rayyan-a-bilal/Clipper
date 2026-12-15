# Subject-locked reframe ("track what I pick") — investigation, options & contract draft

> **SCOPE AMENDED 2026-12-14 (same day, after user correction + external
> analysis review):** "non-face box" framing below is too narrow. The agreed
> scope is **smart selection** (faces AND non-faces, single or multiple
> subjects, cut queueing) **plus an audio-side active-speaker lane**
> (gated). The authoritative build plan is the card
> `docs/spec/cards/subject-track-2026-12-14.md` (decisions D-UR-1…8,
> lanes UR-1…UR-6) — it supersedes the ST lane list and extends this
> doc's Option A/B ladder (csrt prompt bridge, ByteTrack-idea in pure
> Python, ASD on GPU2-iff-verified). This doc remains the capability map
> and honesty-limits reference.

Status: **INVESTIGATION COMPLETE (2026-12-14, user-reported product gap).**
This doc is the investigation deliverable: the honest gap, the capability
map verified against code, the options, the frozen contract draft and a
frozen eval bar. BUILD is the card `docs/spec/cards/subject-track-2026-12-14.md`
— **PLANNED, not started**; the user asked for docs first and a confirm
before any loop work (2026-12-14).

Same discipline as `studio-reframe.md` (F9) and `studio-discovery.md`
(S6a): design decided + contract frozen + eval bar frozen BEFORE any build.

**Scope note:** this is NOT the F9 lane. F9 (`studio-reframe.md`) is layout
*intelligence* (genre heuristics, panel segmentation, speech-linked focus —
advisory fields over existing artifacts). This doc is a different feature:
**the user selects a subject; the pipeline tracks THAT subject for the whole
clip and the crop follows it.** The two are complementary and share the
track/crop machinery mapped below.

---

## 1. The honest gap (user-reported 2026-12-14)

Intended behaviour (user's words): "if there's an animal running across the
screen it would auto track that animal as it ran — the tracking stays on the
subject and the crop should be following that."

What ships today (verified against code, §2):

1. **Detection is faces-only.** `facedec.py` runs YuNet (face detection).
   Animals, objects, and non-face subjects are invisible to the pipeline.
2. **There is no subject-selection channel.** Tracks come from automatic
   face association (`tracking.associate` → `bridge_tracks` → `summarize`);
   the layout decision (`layouts.decide_layout`) picks from five enum values
   driven by the most persistent FACE track. Nothing in the product lets a
   human say "track THAT".
3. **The crop-following law is good but face-fed.** `layouts.build_tracks`
   (EMA pan law, dead zone, velocity clamp, hard reset at shot boundaries,
   aspect-aware windows per `FormatPreset`) is exactly the "crop stays on the
   subject" machinery — it just consumes face tracks.

So the gap is precise: **selection + non-face subject tracking**; the
follow-the-subject crop law already exists and can be reused.

## 2. What the existing stack gives us (verified against code, 2026-12-14)

| Capability | Where it lives | Reuse for subject tracking |
|---|---|---|
| Pan law / crop windows | `layouts.py` `build_tracks`, `_build_face_track` (EMA τ=0.8 s, dead zone, velocity clamp, shot-boundary hard reset, aspect-aware window per `FormatPreset`) | **Direct reuse** — a subject track is just another track of boxes over time; feed it here |
| Track association | `tracking.py` `associate` (IoU), `bridge_tracks` (M6g gap bridging), `summarize` | **Direct reuse** for detector-driven options (B); generic over box lists |
| Track artifact shape | `models/` `FaceTrack`-shaped records persisted in `layout.json` (`tracks` + `layout` + `format`) | Subject tracks need an additive sibling field (D-ST-3), same shape |
| User override precedent | `manualcrop.py` (G1 pure core): "automatic is DEFAULT; manual WINS where set; AI fills the gaps" | **The product pattern for this feature**: subject tracking unset → today's behaviour byte-identical |
| Boxes in the editor | `overlay/tracking_overlay.py` (S4a) — normalized boxes already surface in the studio | The natural home for "click to pick the subject" (G3 of the card) |
| OpenCV (classic trackers) | `opencv-python-headless 5.1.0` — **already a dependency** (`cv2.TrackerCSRT`, `TrackerKCF`, `TrackerMIL` available; no download) | Option A's tracker. CPU-only ⇒ test-compatible |
| Face detector (GPU) | `facedec.py` + `cuda_env.py` (ORT 1.32 CUDA EP, 2080S only — cc 7.5; P100 unsupported) | Not reusable for animals; only relevant if option B picks a generic detector |
| Speech timing / shots | `words.json`, `shots.json` | Shot-boundary resets already ride the pan law; unchanged |

**Key structural fact:** everything a subject-locked crop needs downstream
of "a box per frame over time" already exists and is persisted. The new work
is (a) producing that box sequence for a USER-CHOSEN non-face subject and
(b) the selection UX + additive contract.

## 3. Options

- **Option A — user-initialized classic tracker (cv2 CSRT). RECOMMENDED
  FIRST BUILD.** The user picks the subject once (dashboard click → box at
  time t); `cv2.TrackerCSRT` follows it from there. Zero new dependencies
  (opencv already installed), zero model downloads, CPU-only ⇒ tests stay
  CPU-only per AGENTS.md, runs while strata holds the GPUs.
  **Honest limits (must ship in UI copy):** CSRT degrades on fast motion,
  occlusion, scale change and leaves-frame/returns; on tracker confidence
  collapse the crop must degrade to the LAST GOOD box + the existing pan
  law (drift-forward), never to a garbage window; shot boundaries reset the
  law (already the case). No re-detection after a real loss — that is
  option B's job.
- **Option B — generic object detector + existing association. USER-GATED.**
  A general detector (YOLO-class ONNX or YuNet-family) produces per-frame
  boxes; `tracking.associate` + `bridge_tracks` (already generic) locks onto
  the user's initial box by IoU at t_init and survives brief occlusions via
  re-detection. Costs: **a model download (forbidden without asking —
  standing rule)**, GPU on 2080S only (ORT CUDA EP; P100 unsupported), and
  it is the F9 doc's "Tier 2 — heavy new inference (USER-GATED)". Built
  only if A's eval (G1 below) shows loss-rate is the binding failure.
- **Option C — video object segmentation (SAM2-class). RECORDED ONLY.**
  Most robust, heaviest (model download + GPU budget). Not proposed.

- **Rejected — reusing face tracks with a "subject" label.** Cosmetic
  rename; an animal has no face box. Recorded so it does not come back.

## 4. Decisions (D-ST-1…5, recorded BEFORE any build per spec-before-code)

- **D-ST-1 — Option A first; B is a user-gated upgrade decided by eval.**
  A ships with zero new deps/downloads; B is built only on G1 evidence
  (loss rate) AND explicit user approval of the model download.
- **D-ST-2 — Selection is explicit and per-clip.** The subject is chosen by
  the user (studio overlay: click/scrub to a frame, drag a box); a clip with
  no subject selection behaves EXACTLY as today (the `manualcrop.py`
  "automatic default, user wins where set" pattern, D-MC lineage).
- **D-ST-3 — Additive contract; layout core untouched.** New additive
  optional fields on the layout artifact (old artifacts validate
  unchanged): `subject: SubjectFocus | None`. When set, the layout stage
  feeds the subject track through the EXISTING `build_tracks` pan law for
  that clip's window(s) instead of the face-driven law; `decide_layout`
  itself is not modified (F9's frozen-core rule extends here).
- **D-ST-4 — Honest degradation, named.** Tracker confidence collapse ⇒
  drift-forward on the last good box + a degraded evidence token in the
  artifact (e.g. `"subject_track:drift_forward@12.4s"`); never silent.
  UI copy states the limits from §3-A verbatim.
- **D-ST-5 — Eval bar frozen BEFORE any run** (§6). PARTIAL/NO-GO are
  successful outcomes.

## 5. Contract draft (for the BUILD card — nothing ships without eval GO)

Additive, optional, default-null — old `layout.json` files validate
unchanged (additive-default pattern):

- `subject: SubjectFocus | None = None` on the layout artifact, where

  ```
  SubjectFocus = {
    init_box: [x, y, w, h],      # normalized 0..1, at init_t
    init_t: float,               # clip-relative seconds of the pick
    tracker: str,                # "csrt" (A) | detector track id (B)
    end_t: float | None,         # None = to clip end
    degraded: list[DegradedSpan]  # D-ST-4 evidence spans, default []
  }
  ```

- The produced subject box sequence persists INSIDE the existing layout
  artifact (additive `subject_boxes` list, same shape as face track boxes)
  so `build_tracks` consumes it with no new stage plumbing; a separate
  `subject.json` writer is the fallback if the layout-stage call gets
  ugly — the build card decides, fenced by D-ST-3.
- Dashboard surface: one new field per clip in the studio (pick subject /
  clear subject); HTTP shape follows the `manualcrop` mirror precedent
  (typed 422 on invalid boxes, verbatim message).

## 6. Evaluation bar (FROZEN before any run — GO requires ALL)

Held-out set: ≥ 6 existing jobs' clips with at least 2 non-face-subject
clips (animal/motion subjects) + 2 fast-motion clips + 2 face clips
(regression). One-page human labels file: subject presence per clip +
the frames where a human would say "it lost it". CPU-only eyeball work.

- **G1 lock-on & hold:** for user-picked subjects, the crop contains the
  labeled subject in ≥ 90 % of labeled visible frames (fast-motion clips
  measured separately — honest sub-bar allowed there, named in the report).
- **G2 honest degradation:** 100 % of loss events emit a degraded span
  (D-ST-4); zero silent garbage windows.
- **G3 no regression:** clips WITHOUT a subject selection produce
  byte-identical artifacts and crops to pre-build (pinned, D-ST-2/3).
- **G4 schema integrity:** 100 % of produced artifacts validate under §5;
  every pre-build artifact on disk revalidates unchanged.
- **G5 cost:** Option A adds ZERO downloads and ZERO GPU; ≤ real-time CPU
  per clip at 540p proxy (measure, do not trust).

## 7. Verdict & next step (honesty record)

INVESTIGATION COMPLETE — BUILD PENDING. The build card
(`docs/spec/cards/subject-track-2026-12-14.md`) is PLANNED and waits on:
(1) the user's GO (asked 2026-12-14: "confirm with me before starting the
loop"), and (2) the user's ruling on Option A vs A-then-B (A needs no
approval — zero downloads; B needs a model-download decision per the
standing rule).

## 8. Evaluation results

(to be filled by whoever runs §6 — labels file path, per-axis numbers,
GO/PARTIAL/NO-GO verdict, then flip the card.)