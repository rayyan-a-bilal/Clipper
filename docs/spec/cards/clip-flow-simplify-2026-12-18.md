# Card — clip-flow simplify (CF phase, 2026-12-18)

Status: **IN FLIGHT** — CF-1 + CF-2 + CF-3 SHIPPED (2026-12-18, sessions
66–68); CF-4…CF-6 queued in `docs/spec/loop-plan-2026-12-12.md`.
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

### CF-4 — ONE player reframe flow (the marquee UX lane)

F4/F6/F8/D-CF-0b. Reproduce the F6 dead-drag on a real seeded clip
FIRST (root-cause before redesign). Then: subject pick + manual crop
editing become IN-PLACE editors over the SINGLE workspace player (the
panels lose their own `VideoPreview`; drag/nudge updates the workspace
player live; apply/burn semantics unchanged). No new visual language —
existing glass panels. Acceptance: CDP proof — reframe flow shows
EXACTLY ONE `<video>` in the studio reframe stage, drag moves the
boundary visibly (computed-style proof), subject apply + crop nudge
update the same player; 390 px clean; console clean.

### CF-5 — Page consolidation (detail = management, editing = studio)

F5. Verdict-first split of the job/clip surfaces: `ClipEditorPage`
trim/caption verbs fold into the studio's per-clip context (or are
retired if the studio covers them — verdict must name every surviving
contract: trim handles M15 gesture law, caption overlay laws, approve
verb); `JobDetailPage` sheds editing verbs (re-render/re-layout/
approve/reject already live in studio) and keeps management; dead
routes/redirects honest. Deletions follow the SP-4 strict-redundancy
bar (named covering pins). Acceptance: no route renders two editors
for one clip; CDP walk of the surviving routes; suite green.

### CF-6 — Detection reliability (CODE CPU-only; live proof user-supervised)

F7. (a) Layout stage: cuDNN `ONNXRuntimeError` must not kill the job —
verdict-first on the fallback design (CPU-EP retry within the stage,
honest `layout` degradation state in the UI, or fail-loud with the
re-run action surfaced); (b) zero-track openings: surface the
confidence knob/threshold honestly if a verdict sanctions it. Any LIVE
re-run proof (the failed `8ee5` job) is a BLOCKED.md GPU-window item —
the lane ships code + CPU tests and records the proof as owed.

## Cross-lane laws

- Standing: red-green, pre-landing-review, gates (`pytest -q`, ruff,
  ban-guard, tsc, build), CDP on shipped UI, docs sync + self-merge.
- The Phase SP fences carry: census KEEP table, framer allowlists,
  motion laws (compositor-only, ≤250 ms), GlassButton taxonomy.
- No new dependencies without asking. No sudo/systemd. Prod untouched.
- 3 failed attempts → BLOCKED.md and stop.