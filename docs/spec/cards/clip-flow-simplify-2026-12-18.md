# Card — clip-flow simplify (CF phase, 2026-12-18)

Status: **COMPLETE** — CF-1…CF-6 all SHIPPED 2026-12-18 (sessions
66–71). One OWED item survives the card: the D-CF-6-4 live proof (re-run
of the `8ee5`-class job) — a GPU-window BLOCKED.md / OPS-RUNBOOK §10 item.
Binding discovery: `docs/spec/clipflow-audit-2026-12-18.md` (findings
F1–F8 + verdicts D-CF-0a…d — read it first; it is the brief).

Origin: user live-testing on downloaded videos (2026-12-18) — the
verbatim ask is quoted in the audit header. Standing merge GO carries
(self-merge ff-only per lane); one lane per session; red-green;
spec-first verdicts per lane BEFORE code; docs sync every lane.

## Lanes (RUN ORDER: CF-1 → CF-2 → CF-3 → CF-4 → CF-5 → CF-6)

### CF-1 — Remove the clip-duration fence (any length) — backend+UI

F1/D-CF-0a. Kill the 30–180 s VALIDATION fence in ALL five enforcement
sites: `cuts.py` validation step 6 (keep `start < end` + full-sentence
for auto cuts), `overrides.effective_cut`, the `uimutate` trim/override
mirrors (+ the `min_s`/`max_s` gate blob), `ClipEditorPage` client-side
trim gate. `quick_split` KEEPS its chunking policy (config
`clips.min_duration`/`max_duration` become SPLIT targets, renamed or
re-commented, never validity). `LEGACY_MIN_CLIP_S` grandfathering dies
with the fence. Supersedes the quickclip 2026-12-09 directive — the
card/audit record it. Acceptance: a 10 s clip trims/overrides/rerenders
with zero CutError paths (CPU tests); suite + gates green; dist fresh.

#### CF-1 lane verdicts (spec-first, committed BEFORE code)

- **D-CF-1-1 — the surviving validity law is `start < end`** (plus the
  full-sentence rule in `refine_cut` for AUTO cuts). `cuts.refine_cut`
  step 6 loses the `too short`/`too long` raises; `overrides.effective_cut`
  keeps ONLY the inverted check. `CutError` survives with the reduced
  reason vocabulary (`inverted` / `no sentences` / `no full sentence`).
  Old values on record (m5.md D-M5-CF1-1): MIN 30 s / MAX 180 s /
  LEGACY floor 15 s — all dead as VALIDATION per D-CF-0a.
- **D-CF-1-2 — the constants live on as POLICY, re-commented not
  renamed.** `MIN_CLIP_S`/`MAX_CLIP_S` stay in `cuts.py` with honest
  comments: they are the quick_split PACKING target and the M4 candidate
  window GENERATION bounds — never validity. Names kept (the quickclip
  card sanctions "renamed or re-commented"; a rename ripples through
  `candidates.py`/`quick_split.py`/pins for zero behaviour). 
  `LEGACY_MIN_CLIP_S` is DELETED and the `legacy_ok` parameter dies with
  it — every call site (`qc_edits` ×8, `qc_actions` ×2, `routes` ×1,
  `rerender` ×2, `uimutate` ×1) drops the argument; the QC/rerender
  chain inherits the new law automatically (no other behaviour change).
- **D-CF-1-3 — quick_split + candidates behaviour is BYTE-IDENTICAL**
  (chunking/window policy only; docstring honesty updates only).
  DISCOVERY (recorded, not acted on): `cfg.clips.min_duration`/
  `max_duration` have ZERO consumers — quick_split takes the cuts
  constants as parameter defaults and never reads config. The knobs are
  re-commented as split-policy targets; wiring them into quick_split is
  new behaviour and NOT this lane.
- **D-CF-1-4 — the `gate` blob dies with the fence (additive-removal,
  SX-6 precedent).** The clip-editor envelope drops `gate`
  (`{min_s, max_s}`), `api.ts` drops the field, and `ClipEditorPage`
  trims clamp to the WINDOW bounds only; validity = strictly positive
  length (`dur > 0` — the handles' own law keeps lo < hi in all but the
  degenerate drag-to-past case, and Apply disables honestly). The
  "clip length must be X–Y" note dies. The UX-4 behaviour fence pin
  (`gate.min_s`/`gate.max_s` markers) is RE-AIMED to the new law.
- **D-CF-1-5 — SIXTH SITE (mid-lane scope discovery, NOT in audit F1):
  `lib/manualclip.ts` mirrors the fence client-side** (D-V0-2 law:
  `MIN_CLIP_S`/`MAX_CLIP_S` constants + `windowVerdict` too-short/
  too-long + the StudioPage draft/chip/Create copy naming "30–180 s").
  Left alone it would keep refusing 10 s drags in the studio — the user's
  verbatim ask dead on the manual path. Verdict: the mirror constants
  die; `windowVerdict` reduces to the click-law backstop (`too-short`
  only below `MIN_DRAG_S`, else `ok`; `too-long` verdict deleted); the
  chip excluded/warn machinery stays as dormant honesty; StudioPage copy
  re-aimed (no fence numbers anywhere). SX-3/SU-2 node-verdict + parity
  pins are RE-AIMED to the new law (parity pin deleted — there is
  nothing left to mirror).
- **D-CF-1-6 — acceptance pins (CPU-only):** a 10 s window creates a
  clip (`create_clip_from_window` + the mirror), a 10 s trim applies
  (`qc_edits.set_manual_cut`), the override chain + rerender consume it
  with zero CutError paths, and `refine_cut` no longer drops short/long
  suggestions. Legacy fence pins re-aimed by name (test_cuts, 
  test_m9b_resolution, test_m9d_qc_actions, test_m9g_mutations,
  test_ui_r2, test_video_editor_v0, sx3/su2 node laws, ux4 fence).
- **D-CF-1-7 — shipped UI gets the CDP check** (standing harness law):
  seeded throwaway server, a sub-30 s clip trims via the real handles,
  and a ~10 s manual drag commits a chip that is NOT excluded and
  creates a clip; 390 px + console clean.

#### CF-1 OUTCOME — SHIPPED 2026-12-18 (session 66)
Branch `clip-flow-cf1-2026-12-18` (spec-first `d1aae6f`, red `911c706`,
code `0dd00cd`, review-nits follow-up). All seven verdicts implemented
as written; the SIXTH site (`lib/manualclip.ts`) folded in per D-CF-1-5.
Acceptance evidence: suite **2739 passed / 1 skipped** + ruff +
ban-guard + tsc + build clean; the 10 s create/trim/rerender chain pinned
CPU-only in `tests/test_clipflow_cf1_2026_12_18.py` (18 pins); 11 legacy
fence pins re-aimed by name across 9 files (SX-3 parity pin retired);
**CDP 15/15** (editor 10 s trim dragged + saved `[52,62]`, studio 10 s
drag → non-excluded chip → clip created, 390 px ×2 + console clean).
Harness discovery for later CF lanes: below-the-fold tracks need
scrollIntoView before trusted CDP drags; synthetic PointerEvents break
`setPointerCapture` — use `Input.dispatchMouseEvent`.

### CF-2 — "Generate transcript" means TRANSCRIPT

F2. Backend: transcript-only run — the run queue/worker gain a
stop-after knob (run stages through `transcribe`+`sentences`, do NOT
run quick_split/candidates/clip_plans); ONE new mirror endpoint (or a
parameter on the existing run mirror — verdict-first call) reusing the
G3 enqueue/dedupe law. Frontend: `transcriptView` fires it; label +
tooltip honest ("runs transcription only — nothing else"); Auto-clip
button keeps the full pipeline. Acceptance: clicking Generate
transcript on a fresh job lands `transcribe`+`sentences` done and
ZERO clips/candidates (CPU test over the queue + a fixture worker);
suite green.

#### CF-2 lane verdicts (spec-first, committed BEFORE code)

- **D-CF-2-1 — the worker knob is `worker.run_job(..., stop_after:
  str | None = None)`.** The run executes the job's mode plan up to and
  INCLUDING the named coarse stage (skipped-if-done or executed — the
  break fires either way) and then ends; later stages NEVER start.
  `stop_after="transcribe"` therefore covers `prep` → `transcribe`
  (fine stages `transcribe`+`sentences`) and never touches
  `analyze`/`quick_split`/`candidates`/`clip_plans`/`layout`/`render`
  in either plan (the knob is mode-agnostic; `transcribe` exists in
  BOTH plans). An unknown stage name raises `ValueError` (naming the
  valid vocabulary) BEFORE the lock is taken — nothing runs, nothing
  is written. The STOP-event / `RunStopped` path is untouched
  (orthogonal). `analyze` deliberately stays OUT of the transcript run:
  the manual-clip path (V0 `create_clip_from_window`) needs ONLY
  `sentences.json` (D-SX3-5 readiness), and a later full run picks
  `analyze` up as its first unfinished stage.
- **D-CF-2-2 — an early stop is a SUCCESSFUL partial run: the job
  returns to `queued`** (the established "pipeline not run yet" state —
  a fresh intake job is `queued`), and `JobReport.state` MIRRORS the
  job row (the report-state == jobs-state invariant holds on every
  path). Rationale: `done` would lie (the pipeline has not run) AND
  would kill the run affordances (`runView(done)` offers NOTHING —
  Auto-clip would vanish); `queued` needs ZERO new state vocabulary
  (no filter/color/migration ripple) and a later full run resumes at
  the first unfinished coarse stage — completed stages skip
  (is_coarse_done). `clip_count` stays the honest zero.
- **D-CF-2-3 — queue plumbing.** `RunQueue.enqueue(job_id, retry=False,
  stop_after=None)` — the knob is validated here (same `ValueError`,
  before ANY queue mutation — a bad knob is a caller error, never a
  ghost entry); the queue tuple carries it; `run_fn` protocol extends
  to `(job_id, retry, stop_after)` and `_loop` ALWAYS calls with three
  args (ONE call shape — no conditional-arity shim); `default_run_fn`
  passes it to `worker.run_job`. The ~8 two-arg test fakes are
  RE-AIMED BY NAME (test_m12_runsvc `_FakeRun.__call__`,
  test_multijob_p5b ×3, test_web_controls ×1, test_dashboard_fixes ×2).
  RunBusy semantics unchanged — a transcript run occupies the queue
  exactly like a full run (honest single-flight; the busy 409 rides the
  existing dispatcher).
- **D-CF-2-4 — mirror verdict (the verdict-first call): a NEW
  endpoint, NOT a knob on `/run`.** `POST /api/ui/jobs/{job_id}/
  transcribe` — the G3 run/rerun mirrors stay knob-free BYTE-IDENTICAL
  (SU-3 D-SU3-3's frozen-`{}`-body law survives), the new mirror posts
  the same `{}` grammar, and the shared halves + message live in
  `web/runs.py` as the ONE copy: `submit_transcribe_run(app, job_id)`
  (SHIPPED NAME: `submit_transcribe(app, job_id)` — mirrors the
  `submit_run` shape; the verdict's `_run` suffix was shorthand) =
  `submit_run(..., retry=False, stop_after="transcribe")` +
  `TRANSCRIBE_QUEUED_MSG` ("Transcription queued — transcript only;
  no candidates, no clips. Auto-clip still runs the full pipeline.").
  Unknown job → 404 / busy → 409 via the EXISTING dispatcher (the
  mirror adds no error handling of its own).
- **D-CF-2-5 — frontend: the transcript button fires the NEW mirror.
  ** New page-owned `transcribeOnly` handler on StudioPage (same toast
  + reload shape as `autoClip`, minus the format-pick step — format is
  a CLIP-generation knob, meaningless for a transcript run); the
  `data-role="transcript-run"` button's `onClick` moves from
  `onAutoClip` to a new `onTranscribe` prop threaded through
  SourceStage. `transcriptView` copy becomes honest:
  "runs transcription only — no candidates, no clips; Auto-clip still
  runs the full pipeline" (retry shape: "re-runs transcription only…").
  The label "Generate transcript" stays (it is NOW true). The SU-1
  pins `test_transcript_button_rides_the_existing_run_handler` /
  `onClick={onAutoClip}` are RE-AIMED — D-SU1-2's "no new endpoint"
  law is SUPERSEDED by D-CF-2-4 (recorded here, the only sanctioned
  deviation). The honest gate note + fallback copy + Create gate
  (D-SX3-5) are untouched.
- **D-CF-2-6 — Auto-clip is UNTOUCHED.** Full pipeline, format-pick
  step, runView derivation, SU-3 pins all byte-identical.
- **D-CF-2-7 — acceptance pins (CPU-only):** `run_job(stop_after=
  "transcribe")` over the FakeStageRunner family: prep+transcribe run,
  analyze/quick_split/candidates/clip_plans/layout/render runners are
  NEVER called, job state `queued`, report state `queued` + clip_count
  0, `transcribe`+`sentences` fine rows done; a FOLLOW-UP full run
  resumes (prep/transcribe skipped, later stages run); unknown
  `stop_after` → ValueError with NOTHING run/written; `RunQueue.
  enqueue(stop_after=...)` reaches `run_fn` (re-aimed fake records it)
  and a bad knob raises before the queue moves; the mirror: 404
  unknown / 409 busy / 200 `{ok,message}` + an enqueued transcript run;
  frontend fences (new endpoint string, honest title copy, SU-1
  re-aims) + dist freshness + real-dist ban-guard.
- **D-CF-2-8 — CDP check on the shipped UI** (standing harness law):
  seeded throwaway server; clicking Generate transcript POSTs
  `/api/ui/jobs/<id>/transcribe` ON THE WIRE (HTTP response stubbed via
  Fetch.fulfill per the SU-1/UX-2 precedent so no pipeline runs on the
  seed) + the honest toast renders; Auto-clip still POSTs `/run` with
  `{}`; 390 px clean; console clean.

#### CF-2 OUTCOME — SHIPPED 2026-12-18 (session 67)
Branch `clip-flow-cf2-2026-12-18` (spec-first `2fbe4af`, red `55bc2d2`,
code `0979a7f`, review-hardening `7d878b2`). All eight verdicts
implemented as written; SU-1 D-SU1-2 SUPERSEDED by D-CF-2-4 exactly as
the verdict prescribed (pin re-aimed by name,
`test_studio_su1_2026_12_16.py`). Acceptance evidence: suite **2757
passed / 1 skipped** + ruff + ban-guard + tsc + build clean; 18 new pins
in `tests/test_clipflow_cf2_2026_12_18.py` (worker knob quick+smart,
queued final state + resume, queue triple + pre-mutation ValueError,
mirror 200/404/409 + knob-free /run fence, mode-plan hardening, frontend
fences, bundle + dist-fresh thin ban-guard call); ~8 two-arg `run_fn`
fakes re-aimed across 5 files. Review: 0 hard / 0 spec / **1 judgement
FIXED IN-LANE** — a `stop_after` valid in the stage vocabulary but ABSENT
from the job's mode plan ("scoring" on a quick job) would have degraded
into a silent FULL run; now `WorkerError` before any state write + pin
(D-CF-2-1 hardening). **CDP 13/13** — deviation from D-CF-2-8's fulfill
stub: the worker/job flocks were HELD by the seed instead, so the click
rode the REAL route → shared half → `TRANSCRIBE_QUEUED_MSG` to the
browser (stronger than a stubbed response); wired POST to
`/api/ui/jobs/<id>/transcribe` captured, no /run|/rerun POST, honest
tooltip on the button, toast carries the ONE copy, 390 px + console
clean. Harness discoveries for later CF lanes: (a) CDP
`Runtime.evaluate` WITHOUT `returnByValue` returns `undefined` for
objects — object probes silently lie; (b) a seeded job with NO
probe.json has `duration_s=0` → the manual toggle (and the transcript
button's home) never renders — seed a minimal probe.json.

### CF-3 — Subject pick on every clip, gated by TRACKING not RENDER

F3/D-CF-0c. The pick gate becomes "clip has tracking artifacts"
(subject tracks OR the tracking stage ran with zero tracks → honest
"no subjects detected" state with the re-run action, never a dead grey
button aimed at "run the pipeline"). Candidates/candidate strip live
AT the subject stage only. The mirror must accept selections for clips
without a rendered preview (the crop math is timeline data, not pixels)
— verify the selection/apply chain end-to-end CPU-first. Acceptance:
selection works on an unrendered clip with tracks; zero-track clip says
so honestly; pins updated.

#### CF-3 lane verdicts (spec-first, committed BEFORE code)

- **D-CF-3-1 — the selection chain is ALREADY tracking-gated; verify,
  don't rebuild.** `qc_edits.set_selection` validates against the
  clip's OWN `layout.json` (candidates + the pure track vocabulary) —
  it NEVER reads render artifacts or the proxy. The UR-4a mirror pins
  already seed layout.json with NO render artifacts anywhere and get
  200 + persisted selection + relayout=false rerender enqueued — i.e.
  the acceptance "selection works on an unrendered clip with tracks"
  is TRUE today at the mirror level. CF-3 adds the explicit, NAMED
  CPU pin recording the law (`selection_never_requires_a_render` —
  unrendered clip + tracks → POST /selection 200, plan.selection
  persisted, rerender task queued) so a future lane cannot silently
  regress it.
- **D-CF-3-2 — the mirror's zero-track refusal splits into TWO honest
  sentences (F3/D-CF-0c).** `layout.json` distinguishes three states
  the envelope already carries faithfully: missing file →
  `candidates: null` + the "no layout artifact — run the layout stage
  first" refusal (already honest); `candidates: null` (detector did
  not run — model absent / pre-UR artifact) → the existing
  model-install message; `candidates: []` (detector RAN, found ZERO
  subjects) → currently the SAME model-install message — a lie. New
  law: `[]` answers "no candidate tracks — the subject detector ran
  for this clip and detected no subjects; re-layout the job to run
  detection again". The UR-4a pin
  `test_missing_candidates_names_the_detector` (seeds `[]`) is
  RE-AIMED by name to the zero-detection sentence + a new sibling pin
  for the `None` (detector-not-run) sentence.
- **D-CF-3-3 — the frontend pick gate = tracking data, never render;
  the dead grey button DIES (the user's reported failure mode).**
  (a) ReframeStage's "pick subject" mode toggle is no longer disabled
  on `!hasCandidates` — it opens the panel for EVERY selected clip
  (busy stays the only transient gate). (b) SubjectPickPanel becomes a
  THREE-STATE honest machine keyed on `region.candidates` (the `?? []`
  conflation dies — null and [] are DIFFERENT truths):
  non-empty → the full picker (byte-behaviour unchanged);
  `[]` → "no subjects detected" state + a RE-RUN action; `null` →
  "subject tracking has not run for this clip" state + the same
  re-run action. New hooks `data-role="subject-pick-empty"` +
  `data-role="subject-rerun"`. (c) The re-run action REUSES the
  existing re-layout mirror through ONE copy: ReframeStage passes its
  existing `relayout()` as a new `onRelayout` prop (payload
  `{relayout: "true"}` — the layout stage re-resolves the subject
  detector from the installed model, so the action genuinely fills
  the candidate set; no new endpoint). The UR-4b pins asserting the
  disabled-with-reason toggle grammar (`"no candidate" in src` ×2)
  are RE-AIMED by name to the new honest-state copy.
- **D-CF-3-4 — the picker's preview gate demotes from dead button to
  honest note.** SubjectPickPanel's "pick subject" open button no
  longer disables on `!hasPreview` (the F3 tooltip "needs the preview
  proxy — run the pipeline first" pointed at the wrong thing — the
  proxy is the INGEST proxy, and selection is timeline data anyway);
  busy/stageBusy stay the only disabled reasons. With no proxy (near-
  impossible once candidates exist — prep writes proxy.mp4 before
  layout) the drag figure is replaced by an honest note ("no source
  proxy on this job — pin subjects from the strip below") and the
  strip-pin flow is unaffected.
- **D-CF-3-5 — candidates stay AT the subject stage only (verified,
  not built).** Census: the subject-candidate strip + boxes live ONLY
  in SubjectPickPanel + the Reframe-stage TrackingBoundary overlay
  (unmounted on stage switch). `CandidatesStage` is the M4 SCORING
  registry — a different concept, untouched. No new candidate surface
  ships; pinned as an observation.
- **D-CF-3-6 — acceptance pins (CPU-only) + CDP (standing harness
  law).** CPU: the D-CF-3-1 unrendered-selection pin, the D-CF-3-2
  two-sentence pair + nothing-written refusals, frontend fences
  (toggle never candidates-disabled; three-state machine; no
  "run the pipeline first" copy in the pick panel; re-run rides the
  existing mirror). CDP on a seeded throwaway server: clip WITH
  candidates → toggle enabled → open → pin from strip → apply →
  `POST /selection` on the wire (worker/job flocks HELD per the CF-2
  precedent so no pipeline runs); clip with `candidates: []` → toggle
  ENABLED (not grey) → honest "no subjects detected" state +
  re-run button → click → `POST /rerender` `{relayout: "true"}` on
  the wire; 390 px + console clean.

#### CF-3 OUTCOME — SHIPPED 2026-12-18 (session 68)
Branch `clip-flow-cf3-2026-12-18` (spec-first `869f8b8`, red `98cacd0`
+ mirror-seed fix `5fa37bf`, code `874f168`, observation pin
`1e6dec5`). All six verdicts implemented as written; the user's
verbatim complaint ("I can't pick the subject on the second clip. It's
greyed out.") is dead at its three root sites: the dead grey
candidates-gate on the mode toggle (`ReframeStage`), the conflated
`null`/`[]` pick-panel states + the lying model-install copy + the
render-pointing "run the pipeline first" tooltip
(`SubjectPickPanel`), and the mirror's lying zero-candidates refusal
(`qc_edits._validate_selection` — `candidates == []` now gets its OWN
honest sentence: the detector RAN and found no subjects; the
model-install sentence stays reserved for `candidates is null`).
Acceptance evidence: suite **2766 passed / 1 skipped** + ruff +
ban-guard + tsc + build clean; 9 pins in
`tests/test_clipflow_cf3_2026_12_18.py` (red-green verified — 4 red
pre-implementation; the m9g mirror seed strips `render*.json`/
`final.mp4`/`thumbnail.jpg` so the "unrendered" precondition is real —
mid-lane fix `5fa37bf`); 3 stale pins re-aimed by name
(`test_subjects_ur4a_2026_12_15.py::test_missing_candidates_names_the_
detector` → the zero-detection sentence; two UR-4b pins →
`subject-pick-empty`/`subject-rerun`/no-pipeline-first-copy + toggle
no longer candidates-gated). Review: 0 hard / 0 spec-omission; the one
gap found (D-CF-3-5's observation pin unshipped) was fixed in-lane
(`1e6dec5` — the subject-candidate vocabulary stays confined to
`SubjectPickPanel.tsx` + `ReframeStage.tsx` + `api.ts`). **CDP 20/20**
— DEVIATION from D-CF-3-6's flock law, recorded as a discovery: the
worker/job flocks were NOT held, because the `/selection` mirror's
service half (`qc_edits.set_selection`) takes `worker.worker_lock` for
its full duration — a held flock 423s the very POST under test (caught
on first run). The rerender tasks the mirrors enqueue then run in the
queue supervisor against the throwaway `/tmp/cf3-cdp` root only —
harmless by construction. Proof: clip WITH candidates → toggle
enabled → open → pin from strip → apply → **wired `POST
/api/ui/clips/<id>/selection`** + badge flips to "1 pinned";
`candidates: []` clip → toggle **NOT greyed** (the complaint) → honest
"no subjects detected — the detector ran" panel → re-run → **wired
`POST /api/ui/clips/<id>/rerender` with `relayout` in the body**;
`candidates: null` clip → distinct "has not run" copy; 390 px zero
overflow; console clean. Harness discoveries (3 new faces): (a)
multi-word `data-role` token lists need `[data-role~=…]` — exact-
attribute selectors silently miss `"subject-pick-panel
subject-pick-empty"`; (b) the re-run button rides the CLIP-level
mirror (`/api/ui/clips/{id}/rerender`, `base` is clip-scoped), not the
job-level one; (c) the CDP check is STATEFUL against a live seed — a
second run against the same root flips "pin" into "unpin" (the saved
selection persists) — reseed fresh per run.

### CF-4 — ONE player reframe flow (the marquee UX lane) — **SHIPPED**
(session 69, 2026-12-18, branch `clip-flow-cf4-2026-12-18`; verdicts
D-CF-4-1…8 below; suite 2777/1; CDP 16/16; ledger line in the loop
plan)

F4/F6/F8/D-CF-0b. Reproduce the F6 dead-drag on a real seeded clip
FIRST (root-cause before redesign). Then: subject pick + manual crop
editing become IN-PLACE editors over the SINGLE workspace player (the
panels lose their own `VideoPreview`; drag/nudge updates the workspace
player live; apply/burn semantics unchanged). No new visual language —
existing glass panels. Acceptance: CDP proof — reframe flow shows
EXACTLY ONE `<video>` in the studio reframe stage, drag moves the
boundary visibly (computed-style proof), subject apply + crop nudge
update the same player; 390 px clean; console clean.

#### CF-4 lane verdicts (spec-first, committed BEFORE code)

- **D-CF-4-1 — F6 REPRODUCED (pre-change, seeded throwaway server,
  `/tmp/cf4-cdp`, clip with a REAL face track + candidates): three
  root causes, all recorded with evidence.**
  (a) the tracking boundary is `pointer-events: none` + `aria-hidden`
  — a DISPLAY-ONLY overlay with zero drag affordance; a trusted CDP
  drag across it leaves its computed geometry byte-identical (the
  "dead drag"); (b) the "little reframe player" (ReframeStage's CSS
  crop-preview figure) is a passive `objectFit: cover` video — a drag
  on it only scrubs native playback (measured 0 → 0.50 s), framing
  never changes; (c) the only genuinely draggable surfaces
  (`manual-crop-window`, `subject-drag`) live inside the two collapsed
  panels, each of which mounts its OWN second/third player — measured
  census: reframe stage default = 3 `<video>` elements (ambient +
  workspace + crop preview); opening the manual-crop editor = 4
  (3 interactive). That census IS the user's "3 players popup when I
  try reframe".
- **D-CF-4-2 — the crop-preview figure DIES (the one-player law).**
  ReframeStage's `VideoPreview videoKey=<job>:crop` figure + the
  "CSS crop approximation" caption are removed: the target ratio is
  still carried by the aspect pills + badge, and the crop itself is
  now VISIBLE on the workspace player (the boundary rides it; the
  manual window rides it in adjust mode). Accepted loss, recorded:
  the cover-crop approximation preview (the committed proof was always
  the explicit tier-2 burn, which stays). `VideoPreview`'s additive
  `objectFit` prop STAYS (S4b pin green; additive API). The S4b
  `test_reframe_stage_honest_copy` approximation clause is RE-AIMED
  (the word dies with the figure; "computed offline" honesty copy
  stays). Scope note: the card's wording says "the panels lose their
  own VideoPreview" — the acceptance "EXACTLY ONE <video>" forces the
  stage figure out too; recorded as the sanctioned scope reading.
- **D-CF-4-3 — the editors ride the workspace player through ONE
  portal host (the TrackingBoundary lift precedent, extended).**
  StudioPage mounts ONE additive host div — `data-role="player-
  editor-host"`, `absolute inset-0 pointer-events-none` — inside the
  workspace `VideoPreview` (a child, never a second player), holds it
  in state via the ref callback, and passes it + `videoDims` down
  through ReframeStage to the panels. Each panel, WHEN OPEN, portals
  its INTERACTIVE overlay into the host: ManualCropPanel → the four
  scrims + the draggable/keyboard window rect; SubjectPickPanel → the
  drag surface + live drag rect. ALL draft/two-phase/apply logic stays
  inside the panels (zero logic lift, zero backend diff, zero new
  endpoints). Opening an editor scrolls the player into view (the
  in-place fix is invisible if the player is off-screen — F8
  discoverability). The host is empty + pointer-events-none when no
  editor is open (zero visual/interaction impact).
- **D-CF-4-4 — candidate boxes are NOT duplicated: the boundary lift
  already carries them (UR-4b verdict 7).** The workspace boundary
  draws the persisted subject boxes in queue colors; the pick panel's
  portaled surface therefore ships ONLY the drag rect + drag surface.
  Draft (unsaved) pin colors live in the strip chips; the PLAYER's box
  colors update on APPLY (envelope reload → new saved queue) — that is
  exactly the acceptance "subject apply updates the same player".
  EDGE FIX (discovered mid-design): the lift today requires
  `tracking_overlay` tracks with boxes; a clip with candidates but NO
  region track would lift nothing and lose the boxes the panel player
  used to show. The lift effect now also lifts a minimal host state
  (the env's empty-track overlay + clip window) when subject boxes
  exist, so the player shows subjects even without a crop track.
- **D-CF-4-5 — video dims come from the workspace player.** The panel
  players' `onLoadedMetadata` dims reporting dies with the players;
  StudioPage reports the workspace player's intrinsic
  `videoWidth/videoHeight` (additive `onLoadedMetadata`) as `videoDims`
  and threads it to the panels (ManualCropPanel's cell math is
  UNCHANGED — `cropCellFractions` over intrinsic dims). Honesty note:
  overlay % geometry assumes the player frame matches the source
  aspect (the S2 workspace player is 16/9 by design; non-16:9 sources
  already distort on it — pre-existing, recorded not fixed here).
- **D-CF-4-6 — the one-video law counts INTERACTIVE players.**
  `StudioAmbient` (D-T3-1) is the sanctioned NON-interactive background
  (aria-hidden, pointer-events-none, `-z-20`, muted); the audit's F4
  table excluded it from its "interactive surfaces" count for the same
  reason. The acceptance counts `<video>` elements OUTSIDE
  `[data-role="studio-ambient"]`: exactly ONE in the reframe flow —
  the workspace player.
- **D-CF-4-7 — the dead drag dies as a CONSEQUENCE, not a new
  mechanism.** The boundary itself stays display-only (it is the
  honest record of the last layout pass — no invented motion). The
  draggability lives on the editor window/rect that rides the SAME
  player: adjust mode open → the crop window (seeded ON the AI
  position under the playhead) drags/arrow-keys live on the workspace
  player; pick mode open → drag draws the rect and snaps. G5/UR-4b
  explicit open/close stays (two-phase honesty unchanged).
- **D-CF-4-8 — acceptance pins (CPU-only) + CDP (standing harness
  law).** CPU (new
  `tests/test_clipflow_cf4_2026_12_18.py`): ReframeStage + both panels
  carry NO `VideoPreview` import/usage; StudioPage mounts the host +
  reports dims; the panels portal (`createPortal`) + take `editorHost`
  /`videoDims`; copy re-aims (no "CSS crop approximation", the drag
  copy points at the player above); dist freshness + the thin real-dist
  ban-guard call; re-aims by name: S4b honest-copy pin, G5
  ReframeStage copy pin. CDP on a FRESH seed per run (CF-3 round-3
  law): exactly ONE non-ambient `<video>` in the reframe flow (the
  census proves the 4→2 collapse); open manual crop → trusted CDP drag
  on the window → its computed left/top CHANGES (the F6 dead drag is
  now alive) + no new `<video>`; pick mode → drag → strip pin flips;
  apply → wired `POST /selection` + the badge flips on the SAME page;
  390 px zero overflow; console clean.

### CF-5 — Page consolidation (detail = management, editing = studio) — **SHIPPED**

F5. Verdict-first split of the job/clip surfaces: `ClipEditorPage`
trim/caption verbs fold into the studio's per-clip context (or are
retired if the studio covers them — verdict must name every surviving
contract: trim handles M15 gesture law, caption overlay laws, approve
verb); `JobDetailPage` sheds editing verbs (re-render/re-layout/
approve/reject already live in studio) and keeps management; dead
routes/redirects honest. Deletions follow the SP-4 strict-redundancy
bar (named covering pins). Acceptance: no route renders two editors
for one clip; CDP walk of the surviving routes; suite green.

#### CF-5 lane verdicts (spec-first, committed BEFORE code, 2026-12-18, session 70)

- **D-CF-5-1 — `ClipEditorPage` RETIRES; `#/clip/<id>` becomes an
  honest redirect shim.** The 2026-12-18 user directive ("simplify,
  delete redundant pages") + audit §2 ("the separate clip editor folds
  into the studio's per-clip context") + surface #4 SUPERSEDE D-UX3-6
  ("KEPT as the deep-linkable full editor") and D-UX4-1's kept-page
  premise. The route is NOT deleted outright: it renders a small shim
  that fetches the EXISTING editor envelope (`/api/ui/clips/{id}/editor`
  — the only source of the clip's `job_id` + rendered verdict), applies
  the FROZEN destination law (`studionav.clipDestination` — rendered →
  `export`, unrendered → `reframe`) and lands on
  `#/job/<jobId>/studio/<dest>/clip/<clipId>`. Unknown clip → the
  honest error notice + projects link (the old editor's error state,
  verbatim treatment). Old deep links therefore stay honest — the shim
  redirects, never falls through to Home. `#/clip/<id>/posting` is a
  DIFFERENT route (the posting sheet) and is untouched; the App keeps
  the R4 ordering law (posting suffix wins over the bare clip route).
- **D-CF-5-2 — the coverage ledger: every editor verb has a named
  studio home (all over EXISTING mirrors — zero new endpoints).**
  - approve / reject → **ExportStage** (covering pins:
    `test_studio_s7_2026_12_12.py`);
  - re-render → **ExportStage** + **CaptionsStage** (s7 + s5b pins);
  - re-layout → **ReframeStage** (s4b/cf3 pins);
  - caption overlay laws (karaoke `\kf` round-trip, `timeOffset`,
    PlayRes scaling) + all 20 knobs + in-player preview + apply&commit
    carry-all → **CaptionsStage** (the s5b core karaoke pin + the
    carry-all-20 pin — the editor's caption UI was a strict SUBSET);
  - burn-preview frame @ playhead (tier-2) → **CaptionsStage** "burn
    proof" + **ReframeStage** "burn proof" (same `/preview` mirror);
  - download → ExportStage + the JobDetail card chip (both stay);
  - clip delete / metadata regen / batch apply / posting sheet →
    MANAGEMENT verbs — they stay on **JobDetailPage** (+ the posting
    route), they were never editor-exclusive.
  - **trim handles (M15 gesture law) → FOLD:** `TrimTrack` is extracted
    VERBATIM from `ClipEditorPage.tsx` into `components/TrimTrack.tsx`
    (same DOM, same `data-role="trim-track"`, same pointer-drag +
    arrow-key nudge law, same window-bounds clamp, start<end, dirty/
    reset, shot markers orientation-only) and mounts in **ReframeStage**
    (the shaping stage; destination law sends unrendered clips there;
    rendered clips reach it via the stage tab). Save rides the EXISTING
    `/trim` mirror; after save the stage refetches its envelope.
    Playhead mapping SIMPLIFIES honestly: the studio player is
    SOURCE-only (D-UX3-5), so the playhead IS source seconds (`vTime`
    from the workspace player) — the old rendered-time remap dies with
    the editor page it depended on.
  - coarse framing knobs (style / font / face threshold / face-follow —
    the job page's StyleForm field set, the `/layout` mirror) → **FOLD:
    a collapsed "framing" disclosure in ReframeStage** riding the
    EXISTING `/layout` mirror, CARRYING the clip's current font + style
    (the merge rule — a partial body clears the caption layer). The
    safe-zone-platform field needs no home here: the SAME caption-layer
    field is already a CaptionsStage Effects knob. Zero backend change —
    the editor envelope already ships `styles` + `fonts` and the clip's
    `layout_overrides`/`caption_overrides`.
- **D-CF-5-3 — `JobDetailPage` sheds editing verbs → management only.
  REMOVED from the clip card: approve / reject / re-render / re-layout
  buttons, the TrimForm + CaptionForm + StyleForm edit disclosure (the
  "edit trim · captions · style" toggle and its stale 15–75 s copy die
  with them — CF-1 already killed that fence server-side), and the
  "player editor" link (its route retired — a link to the shim would
  be a redirect, not a destination). KEPT: artifact media + badges,
  download chip, Post… link, Regen metadata, batch select + batch
  apply, delete (danger, two-step confirm), status/version facts. The
  page stays the management/QC surface — the F2 retirement gate is
  honoured (JobDetailPage + `#/job/<id>` route + the "QC / job detail"
  secondary all stay pinned present).
- **D-CF-5-4 — copy/links honest everywhere (no dead `#/clip/<id>`
  destinations).** ExportStage's "full clip editor" footer link is
  REPLACED by in-studio guidance (trim → reframe stage, captions →
  captions stage); ReframeStage's "coarse framing knobs live in the
  clip editor / open the clip editor" copy is replaced by the in-stage
  framing disclosure. HomePage's recent-clips links keep pointing at
  `#/clip/<id>` ON PURPOSE — the shim is their redirect (the D2 pin
  `"#/clip/" in HomePage` stays green and honest).
- **D-CF-5-5 — deletions under the SP-4 strict-redundancy bar.**
  `ClipEditorPage.tsx` dies with named covering pins: every surviving
  verb above names its covering test; the two FOLDED contracts get NEW
  CF-5 pins first (trim law re-aimed onto `components/TrimTrack.tsx`,
  framing disclosure behaviour pin). Pin re-aims: CF-1's editor clamp
  pin → TrimTrack; UX-4's editor restyle pins die WITH the page (the
  page WAS the feature — the glass vocabulary survives via TrimTrack +
  the stage pins; recorded here as the deletion proof per SP-4);
  S5b's "editor imports the shared carry" pin dies with the page (the
  carry rule itself stays pinned on CaptionsStage); SP-11 census table:
  the `pages/ClipEditorPage.tsx` raw-button row is replaced by
  `components/TrimTrack.tsx` (the trim handles are the same one JSX
  site, M15); T1mirror/UX-2/T2audio/S2/SX-5 source pins naming the
  editor file re-aim to TrimTrack or drop the editor from the scanned
  set with the reason in the pin.
- **D-CF-5-6 — acceptance.** Red-first pins: (1) JobDetailPage source
  carries NO per-clip editing mutation calls (approve/reject/trim/
  caption/layout/rerender) and no `#/clip/` editor link; (2) TrimTrack
  law pins run against the REAL component file (window clamp, start<end,
  keyboard nudge, dirty/reset, `/trim` mirror); (3) ReframeStage mounts
  TrimTrack + the framing disclosure over the existing mirrors;
  (4) the App shim: no `ClipEditorPage` import, `#/clip/<id>` renders
  the redirect shim, posting route precedence intact; (5) dist gates
  (fresh + ban-clean). Then: ban-guard + tsc + build + full suite +
  **CDP walk** of the surviving routes (shim redirect both destination
  branches, JobDetail management-only, reframe trim+framing, export
  copy) on a seeded throwaway server.

#### CF-5 OUTCOME — SHIPPED 2026-12-18 (session 70)

Branch `clip-flow-cf5-2026-12-18` off `8024868` (self-merged under the
standing GO). Spec `a7ed03d` → red pins `9c319f7` → code `741f24f`.
Baseline entry RED (5 stale dist pins ~1 ms) → rebuild-only fix → green.

- **`pages/ClipEditorPage.tsx` DELETED**; `#/clip/<id>` renders
  `components/ClipRedirect.tsx` — the honest shim over the existing
  `/editor` envelope + the frozen `clipDestination` law. Both
  destination branches + the unknown-clip error notice + posting
  precedence proven live (CDP).
- **`components/TrimTrack.tsx`** — M15 law verbatim; mounted in
  ReframeStage over `/trim`; playhead = source seconds. CDP-proved
  wired save (`{start:6.00, end:25.00}`).
- **Framing disclosure** in ReframeStage over `/layout` carrying the
  current font + hidden `safe_zone_platform` (merge law — verified
  against `mutations.apply_layout`'s caption-layer merge); zero new
  endpoints, zero backend diff.
- **JobDetailPage = management only** (editing verbs + the three edit
  forms + the player-editor link die; F2 gate honoured).
- **12 legacy fences re-aimed by name + ux4 editor pins retired with
  the page** (ban-guard survives); SP-11 census row replaced
  (`ClipEditorPage` → `TrimTrack`, JobDetail keep 1→0, ReframeStage
  0→1 = the framing disclosure header).
- Suite **2777/1**, ruff + ban-guard + tsc + build clean; **CDP 16/16**
  (:8991, fresh `/tmp/cf5-cdp` seed, clip01 unrendered + clip04
  rendered). Review 0 hard / 0 spec / 1 cosmetic nit (indent, CF-4
  precedent).
- Harness notes: the clamp law correctly refuses a +1 nudge at the
  window edge (nudge the START handle in CDP); `pkill -f` self-kill
  trap hit a third time — kill by PID.

### CF-6 — Detection reliability (CODE CPU-only; live proof user-supervised) — **SHIPPED**

F7. (a) Layout stage: cuDNN `ONNXRuntimeError` must not kill the job —
verdict-first on the fallback design (CPU-EP retry within the stage,
honest `layout` degradation state in the UI, or fail-loud with the
re-run action surfaced); (b) zero-track openings: surface the
confidence knob/threshold honestly if a verdict sanctions it. Any LIVE
re-run proof (the failed `8ee5` job) is a BLOCKED.md GPU-window item —
the lane ships code + CPU tests and records the proof as owed.

#### CF-6 lane verdicts (spec-first, committed BEFORE code, 2026-12-18, session 71)

- **D-CF-6-1 — GPU detection failure degrades LOUDLY to CPU in jobs; it
  never kills the job** (= D-M6i-1/D-M6i-2 in `docs/spec/m6.md`). New
  `GpuFaceDetectionError(FaceDetectorError)` marks the fallback-eligible
  GPU-path failure class (ORT import / CUDA EP missing / session creation
  / ANY `session.run` failure — the `8ee5` cuDNN class); a missing model
  stays fail-loud (both paths need it). New
  `get_face_detector_resilient(cfg)` (GPU → loud WARNING →
  `Cv2CpuFaceDetector`) is used by the TWO job paths only
  (`worker_stages._layout`, `rerender._run_layout_for_clip`); the CLI
  `scripts/layout_job.py` keeps the fail-loud factory. Mid-run:
  `_process_clip` discards the clip's partial detections and redoes them
  from frame 0 on the CPU detector (seam `_fallback_cpu_detector(cfg)`);
  the job fails only when BOTH paths are dead. Honesty chain: WARNING log
  + artifact `detector` = the detector that ACTUALLY ran + additive
  `gpu_fallback: bool = False` on `ClipLayoutArtifact` (schema_version
  stays 1, additive-default precedent).
- **D-CF-6-2 — the studio says so, honestly (zero new endpoints).** The
  editor envelope + the studio region rows carry the clip's OWN
  `layout.json` truth, additive: `face_track_count` (null = no layout
  artifact — zero-is-valid), `gpu_fallback`, `detector`. ReframeStage
  renders ONE honest note pair when the selected clip's layout exists:
  `face_track_count === 0` → "no face tracking found — the crop stays
  centered" + pointer to the EXISTING coarse-framing threshold knob
  (CF-5 disclosure, which commits `score_threshold` via the `/layout`
  mirror) + the subject-pick alternative; `gpu_fallback` → "tracking was
  computed on CPU — GPU face detection failed on this run". The knob
  SURFACE already ships (CF-5); the lane adds only the honesty notes —
  no new fields on the form, no new mirrors.
- **D-CF-6-3 — the threshold knob must actually reach the detector
  (= D-M6i-3).** Latent bug: `_run_layout_for_clip` built the detector
  from the BASE cfg while `run_layout` got the shadow cfg — the resolved
  `score_threshold` never reached `session.run`/`FaceDetectorYN`, so
  "lower the threshold and re-layout" was a no-op. Fix: build the
  detector from the SAME shadow cfg via the resilient factory. (b)'s
  honesty is worthless without this wiring.
- **D-CF-6-4 — the live proof is OWED, recorded here.** The `8ee5`-class
  re-run (real cuDNN failure → CPU fallback → completed job + honest UI
  note) needs the user's GPU-free window; it stays a BLOCKED.md /
  OPS-RUNBOOK §10 item. This lane ships code + CPU tests only.

#### CF-6 OUTCOME (SHIPPED 2026-12-18, session 71, branch `clip-flow-cf6-2026-12-18`)

All four verdicts shipped exactly as written; D-CF-6-4 remains OWED
(GPU-window item, recorded in `BLOCKED.md` + `docs/OPS-RUNBOOK.md` §10).

- **Commits:** spec-first `fec0d96` (`docs/spec/m6.md` §M6i-1…3 + this
  section) → red pins `6428577` (`tests/test_clipflow_cf6_2026_12_18.py`,
  19 tests) → code `e47868b` (incl. re-aimed `test_m9e_rerender.py` +
  `test_worker_stages.py`).
- **(a) Fallback (D-CF-6-1/2):** `adapters/faces.py` gained
  `GpuFaceDetectionError(FaceDetectorError)` — raised on ORT import
  failure, missing CUDA EP, session construction failure, and ANY
  `session.run` failure (the cuDNN `CUDNN_BACKEND_API_FAILED` class from
  job `8ee5`, message-carrying re-raise); missing model files stay plain
  `FaceDetectorError` (fail-loud, unchanged). New
  `get_face_detector_resilient(cfg)`: GPU first → loud WARNING + CPU
  YuNet on `GpuFaceDetectionError`; wired into the TWO job paths only
  (`worker_stages._layout`, `rerender._run_layout_for_clip`); CLI
  `scripts/layout_job.py` keeps the fail-loud factory. `stages/layout.py`
  additionally guards per-clip: a detector-build failure re-runs that
  clip from frame 0 on the `_fallback_cpu_detector(cfg)` seam; both dead
  → `StageError` naming both.
- **(b) Honesty (D-CF-6-2):** additive `gpu_fallback: bool = False` on
  `ClipLayoutArtifact` (schema_version stays 1); artifact + summary
  record `detector` (identity that actually ran); `web/uimutate.py`
  carries the trio `face_track_count` / `gpu_fallback` / `detector` on
  studio region rows + the editor envelope; `ReframeStage` renders two
  honest notes (`data-role="reframe-zero-track-note"`,
  `reframe-gpu-fallback-note`). Zero new endpoints.
- **(c) Latent bug (D-CF-6-3):** `_run_layout_for_clip` built the
  detector from the BASE cfg while `run_layout` got the shadow cfg — the
  resolved `score_threshold` never reached the detector. Fixed: the
  resilient factory builds from the same shadow cfg.
- **Gates:** suite **2796 passed / 1 skipped**; ruff + ban-guard + tsc +
  build clean. Review 0 hard / 0 spec / 1 documented judgement (trio
  computed at two envelope sites — existing repo precedent). **CDP 7/7**
  (:8993, `/tmp/cf6-cdp`: trio on rows, zero-track note + re-run button,
  GPU-fallback note, healthy clip silent, 390px, console clean).

## Cross-lane laws

- Standing: red-green, pre-landing-review, gates (`pytest -q`, ruff,
  ban-guard, tsc, build), CDP on shipped UI, docs sync + self-merge.
- The Phase SP fences carry: census KEEP table, framer allowlists,
  motion laws (compositor-only, ≤250 ms), GlassButton taxonomy.
- No new dependencies without asking. No sudo/systemd. Prod untouched.
- 3 failed attempts → BLOCKED.md and stop.