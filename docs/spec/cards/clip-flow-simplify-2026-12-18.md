# Card — clip-flow simplify (CF phase, 2026-12-18)

Status: **IN FLIGHT** — CF-1 SHIPPED (2026-12-18, session 66); CF-2…CF-6
queued in `docs/spec/loop-plan-2026-12-12.md`.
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