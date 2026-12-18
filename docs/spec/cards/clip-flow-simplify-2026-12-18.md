# Card — clip-flow simplify (CF phase, 2026-12-18)

Status: **QUEUED** — phase CF in `docs/spec/loop-plan-2026-12-12.md`.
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