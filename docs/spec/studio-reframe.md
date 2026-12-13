# Studio reframe intelligence — F9 investigation, eval protocol & contract draft

Status: **INVESTIGATION COMPLETE (2026-12-13, lane F9 / session 22).**
The investigation half of the lane is DONE and this doc is its deliverable:
the honest capability map, the design decisions, the frozen contract draft,
and the frozen GO/NO-GO eval bar. BUILD is a **future card of its own** (card
§3: pipeline-core/contract changes need their own card) — no code was
written this session. PARTIAL/NO-GO are successful outcomes per the card;
this session's honest verdict is recorded in §9.

Provenance: card `docs/spec/cards/product-refinement-2026-12-13.md` lane
**F9**; the same discipline as `docs/spec/studio-discovery.md` (S6a) —
design decided + contract frozen + eval bar frozen BEFORE any build.

**Honesty note (binding, per card §F9):** ReframeAnything™ is a proprietary
product. We build EQUIVALENT CAPABILITIES on our own stack (the inventory
below is what we have and what we would build); there is no cloning, no
reimplementation of proprietary internals, and no cloning language anywhere
in code or docs — including this one.

---

## 1. The honest gap

OpusClip-style auto-reframe asks three questions per clip:

1. **Genre/layout** — what kind of footage is this (single speaker,
   interview/debate, facecam+content, panel)? What framing rule fits?
2. **Panel/region segmentation** — when several people are on screen, where
   is each of them, and which region should the output frame favour?
3. **Active speaker / motion tracking** — when speech happens, does the
   crop follow the person who is on screen being active — not just the
   most persistent face of the whole clip?

Today our stack answers (3) COARSELY (one dominant/persistent face for the
whole clip — `face_track`/`face_follow`), answers (1) at the level of five
LAYOUT ENUM values (never a named genre), and answers (2) only for the
exact side-by-side pair case. The rest is genuinely new work — mapped below.

## 2. What the EXISTING stack already delivers (verified against code)

| Capability | Where it lives | What it gives reframe intelligence |
|---|---|---|
| Face detection (CPU+GPU) | `src/clipper/facedec.py` (YuNet ONNX, vectorized `decode_yunet`, NMS) | normalized per-frame boxes — the raw material for everything below |
| Vision segments | `adapters/vision.py` (NVDEC/NVENC 960×540) | per-clip decode the detector already consumes |
| Face tracks | `tracking.py` — `associate` (IoU), `bridge_tracks` (M6g), `summarize` | per-track timestamps+boxes, persistence, corner affinity, **side-by-side pair detection** (two persistent tracks, opposite x-halves, area ratio ≤ 2) |
| Layout decision | `layouts.decide_layout` | precedence facecam > split_screen > face_track > face_follow > center_crop — a structural readout of footage shape |
| Crop tracks | `layouts.build_tracks` | aspect-aware pan law (EMA, dead zone, velocity clamp, hard reset at shot boundaries), facecam composite, split-screen stack; `FormatPreset` carries exact rational aspect cells (tiktok/landscape/square/portrait45) |
| Shot boundaries | M3 `shots.json` (`stages/analyze.py`) | cut points — already consumed by the pan law as hard resets |
| Speech timing | M2 transcript — `WordsArtifact` (word start/end), `sentences.py` (`Sentence` groups) | WHEN speech is active, at word and sentence granularity |
| Audio energy | `audio_analysis.py` — `rms_windows` (0.5 s), `parse_silence_log` | speech-activity corroboration beyond the transcript (music/narration, non-ASR audio) |
| Studio display | `overlay/tracking_overlay.py` (S4a) | normalized boxes already surface in the editor |
| User knobs | M9 `LayoutOverrides` (3 knobs) + `layout_source="manual"` | the human-in-the-loop half already exists |
| LLM runtime | M5b `managed_ollama` + `scoring.build_context`/`pack_batches` | the only sanctioned route for any optional LLM judgement pass |

**Key structural fact:** everything in the left two columns is ALREADY
persisted per clip (`layout.json` with `tracks` + `layout` + `format`,
`words.json`, `sentences.json`, `shots.json`, `energy.json`). A "reframe
intelligence" pass can be computed **entirely from existing artifacts —
zero new inference, zero GPU** — if we keep it to correlation logic.

## 3. What is genuinely new work

- **Tier 1 — pure correlation logic (NO new inference, NO GPU, CPU-only):**
  1. **Speech-linked crop focus** ("active speaker" WITHOUT diarization):
     a pure function joining transcript sentence/word timestamps × face
     track presence and proximity → a focus timeline
     `{t_start, t_end, track_id, score}`: "while THIS sentence is spoken,
     THIS on-screen face is the plausible focus". Honest limit (must be
     stated in any UI copy): this is **who-is-present-when-speech-is-active,
     NOT who-is-speaking** — single-camera assumption, no voice-activity
     detection per speaker, degrades honestly under overlapping speech
     (score reflects co-presence only).
  2. **Deterministic genre heuristics** from `TrackSummary` + shot stats +
     speech ratio: single-speaker talk / interview-debate (side-by-side
     pair) / facecam-streamer / panel-multiperson / faceless-B-roll.
     Explainable by construction (every verdict names its evidence: pair,
     corner affinity, persistence, shot count).
  3. **Panel extension beyond the pair**: cluster co-present persistent
     tracks by x-centroid into N columns (generalizes `side_by_side_pair`);
     multi-window region tracks in `build_tracks` (N static/following
     windows). Pure math in the existing module's idiom.
- **Tier 1b — optional LLM genre pass (existing runtime only):** one
  `DISCOVERY`-style advisory pass over transcript + the heuristic readout
  (M5b `pack_batches` pattern) for free-text genre/tone when heuristics
  land in the "unknown" bucket. Only built if eval G1 shows the heuristic
  vocabulary is the binding failure — decided by the eval, not by taste.
- **Tier 2 — heavy new inference (USER-GATED, not proposed for build now):**
  true speaker diarization / active-speaker detection models, salient-object
  or person segmentation, scene-classification models. New model downloads
  (forbidden without asking), new adapters, GPU budget the strata-hostile
  hardware rules do not currently grant. Recorded as a future option ONLY.

## 4. Options considered

- **Option A — Tier 1 correlation over existing artifacts (RECOMMENDED).**
  Everything above is pure functions over persisted artifacts; additive
  advisory fields; degrade-to-absent; CPU-only; eval runnable from existing
  data on any session (no GPU gate — unlike S6a).
- **Option B — heavy-inference stack (Tier 2) (REJECTED for now).** Model
  downloads + adapters + GPU; the marginal gain over Option A's honest
  limits is unknown until the eval measures how often Option A's
  co-presence heuristic actually fails. Revisit only on eval evidence.
- **Option C — clone ReframeAnything (FORBIDDEN).** Proprietary product;
  we build equivalent capabilities on our own stack, per the honesty note.
  Recorded here so the prohibition survives in the spec.

## 5. Decisions (D-F9-1…5, recorded BEFORE any build per spec-before-code)

- **D-F9-1 — Tiering.** Tier 1 (pure correlation, existing artifacts) is
  the build candidate; Tier 1b (LLM) and Tier 2 (new models) are gated
  behind eval evidence and (for Tier 2) the standing no-downloads rule.
- **D-F9-2 — Speech-linked focus, honestly named.** The feature is
  "speech-linked crop focus", never "active speaker detection" — the latter
  implies per-speaker voice attribution we do not have. UI copy and doc
  copy must carry the honest limit from §3.
- **D-F9-3 — Genre starts deterministic.** Heuristic vocabulary first
  (§3.1 list); the LLM pass is a fallback for the unknown bucket, built
  only on eval evidence.
- **D-F9-4 — Advisory, degrade-to-absent, layout core FROZEN.** Any build
  ships as ADDITIVE advisory fields (old artifacts validate unchanged —
  the Q4 additive-default pattern); nothing alters `decide_layout` or
  render output unless the user explicitly opts a clip in via the EXISTING
  `layout_source="manual"` channel. Pipeline-core changes remain forbidden
  without their own card (product-refinement card §3).
- **D-F9-5 — Eval bar frozen BEFORE any run** (§7 below), same discipline
  as D-S6a. The loop records PENDING/PARTIAL/NO-GO honestly; **NO-GO is a
  successful outcome** (the map in §2/§3 is itself the deliverable).

## 6. Contract draft (for a future BUILD card — nothing ships without eval GO)

Additive, optional, default-null fields — old `layout.json` files validate
unchanged (additive-default pattern, `ClipLayoutArtifact`):

- `focus: list[FocusSpan] | None = None` where
  `FocusSpan = {start_s: float, end_s: float, track_id: int, score: float}`
  (clip-relative seconds; `score` in 0..1 = co-presence evidence weight).
- `genre: str | None = None` + `genre_evidence: list[str] = []`
  (the named evidence tokens, e.g. `"side_by_side_pair"`,
  `"corner_affinity:tr"`, `"shots>=8"`, `"speech_ratio=0.93"`).

A build card decides between (a) computing these INSIDE the layout stage
(next to `summarize`/`decide_layout`, one artifact) vs (b) a separate
additive `focus.json` writer — (a) is preferred for artifact-count
economy; the build card's call, fenced by D-F9-4.

## 7. Evaluation bar (FROZEN before any run — GO requires ALL five)

Held-out set: ≥ 10 existing jobs' clips spanning at least 3 footage shapes
(single speaker, interview/side-by-side, facecam or panel) with a
one-page human labels file (focus spans + genre per clip) — labelling is
CPU-only eyeball work.

- **G1 plausibility:** speech-linked focus agrees with the human-labeled
  focus ≥ 85 % of labeled speaking time (per clip, majority vote across
  clips); heuristic genre matches labels ≥ 70 % on the ≥ 4-class
  vocabulary. Below → PARTIAL with the failing axis named.
- **G2 no regression:** existing layout decisions over the already-run
  corpus are UNCHANGED by construction (advisory-only — pinned, D-F9-4).
- **G3 grounding:** every focus span and genre verdict cites evidence
  (track ids + windows + scores / evidence tokens). No unexplainable
  output ever ships.
- **G4 schema integrity:** 100 % of produced artifacts validate under the
  §6 draft; every pre-build artifact on disk revalidates unchanged.
- **G5 cost:** Tier 1 adds ZERO GPU work and ≤ 2 s CPU per clip computed
  from existing artifacts; if Tier 1b is built, it rides the existing
  managed runtime with warm-pass ≤ 5 min per job.

## 8. Latency / cost estimate (ESTIMATE — the eval must MEASURE, not trust)

Tier 1 focus join over one clip: transcript (~1 k words) × tracks (~5,
~30 fps boxes) → sub-100 ms pure Python. Genre heuristics: negligible
(in-memory summaries). A whole 20-clip job re-computed: seconds, CPU.
Tier 1b: 1–2 LLM calls per job under the existing runtime. Tier 2: not
estimated — not proposed.

## 9. Verdict & what happened in the loop session (honesty record)

This session (22, lane F9) completed the INVESTIGATION deliverable in full:
capability map verified against code (§2), new-work map (§3), decisions
(§5), frozen contract draft (§6), frozen eval bar (§7). **Verdict:
INVESTIGATION COMPLETE — BUILD PENDING (not NO-GO).** Two gates stand
between here and a build: (1) the §7 eval (runnable CPU-only from existing
artifacts once a labels file exists — NO GPU gate, a real difference from
S6a), and (2) a BUILD card of its own (card §3: contract changes need
their own card; D-F9-4 keeps the layout core frozen until then). No
BLOCKED.md entry is needed — nothing here requires sudo, credentials,
downloads, or a prod restart; it requires a planning decision by the user.

## 10. Evaluation results

(to be filled by whoever runs §7 — paste the labels file path, per-axis
numbers, and the GO/PARTIAL/NO-GO verdict here, then flip the build card.)
