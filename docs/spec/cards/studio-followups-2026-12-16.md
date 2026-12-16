# Card — studio follow-ups from user review (2026-12-16)

Status: **COMPLETE** — SU-1 (session 51), SU-2 (session 52) + SU-3
(session 53) all SHIPPED + merged 2026-12-16; lanes queued/recorded in
`docs/spec/loop-plan-2026-12-12.md` Phase SU. Origin:
the user's post-SX review (verbatim gist):

1. "on a freshly downloaded source, it says I need to run transcript first —
   we should be able to generate the transcript for a video from this"
2. "auto-clip option here doesn't allow me to select different layouts we
   had set up"
3. "I want to be able to select multiple candidates manually — right now I
   can only select one clip"
4. "dragging on the timeline resets my previous selection"

## 0. Ground truth (verified in code before planning)

- The transcript gate is the SX-3 honest note in `StudioPage.tsx`
  ("needs the transcript first — run Auto-clip (or RUN on the job page)")
  with Create disabled until the `transcribe` stage is done (D-SX3-5:
  V0 `clip-from-window` needs `sentences.json`).
- Manual draft is ONE component-state range (D-SX3-2: "one drag = one
  clip, a range queue is roadmap") — a new pointerdown replaces the draft,
  which the user experienced as "resets my previous selection" (ask 4 =
  the roadmap item, now user-demanded; ask 3 = the same lane).
- Auto-clip launch surfaces carry NO layout picker:
  `SourceProjectActions` (recipe-only knobs) and the studio auto-clip
  (D-SX3-6, G3 mirrors, default knobs). The `format` KNOB already exists
  end-to-end: `sources.parse_job_knobs` validates against the FormatPreset
  vocabulary (ONE copy; `_FORMAT_VALUES`) and every intake mirror accepts
  it. **DRIFT FOUND:** `NewJobForm`'s Format select lists only
  tiktok/landscape/square — `portrait45` (S4a, 4:5) is missing from the
  only layout picker that exists today.
- The G3 run mirrors (`queued`→`/run`, `failed`→`/rerun`) + the O2/SX-3
  2.5 s watcher already exist — transcript generation is a RUN, not new
  backend. **Zero backend change is the target for all three lanes.**

## 1. Lanes (dependency order; SU-2 before SU-1 is NOT required)

### SU-1 — Generate transcript in place (ask 1)

**SU-1 lane verdicts (session 51, spec-first, recorded BEFORE code):**

- **D-SU1-1 — ONE vocabulary copy, extracted.** SX-3's inline `autoClipView`
  state→view ternary in `StudioPage.tsx` becomes a pure function
  `runView(state) -> {available, retry, running}` in NEW
  `src/clipper/web/ui/src/lib/runview.ts` (pure, node-runnable — the
  G5/UX discipline). `available` = queued|failed (a run POST is offered),
  `retry` = failed (rerun semantics), `running` = the pipeline is up.
  The auto-clip button AND the new Generate-transcript button BOTH derive
  from this ONE call; unknown/terminal states → all-false (zero-is-valid,
  no affordance). Behaviour is byte-identical for the auto-clip button
  (the states are disjoint, so `disabled: starting || rv.running` ≡
  today's `starting` / hard-true).
- **D-SU1-2 — the button fires the EXISTING run mirror via the EXISTING
  handler.** The transcript button calls the page-owned `autoClip`
  (already threaded to `SourceStage` as `onAutoClip`) — queued →
  `POST /run`, failed → `/rerun`. ZERO new endpoints, ZERO backend change
  (the SX-3 endpoint-support pin re-validates after the rebuild).
- **D-SU1-3 — honesty law.** The note text ("needs the transcript first")
  is KEPT; beside it the button renders ONLY when the run view offers an
  affordance (available) or a run is in flight (running → disabled, label
  "Running…" — the same honest label the auto-clip button uses). When the
  job state offers no run (awaiting_qc/done/unknown with `!transcribeDone`
  — an edge state), the button hides and today's fallback copy
  ("run Auto-clip (or RUN on the job page), then come back") survives —
  the note never lies about a fix that isn't available. Create stays
  gated on `transcribe` done (D-SX3-5 unchanged); in-flight submit
  disables the button (the server's RunBusy check stays the real gate).
- **D-SU1-4 — convergence rides the EXISTING SX-3 2.5 s wake-on-visible
  poll.** After the run fires, queued → running keeps the poll alive; when
  `transcribe` lands, the envelope reload clears the note with no new
  polling machinery.

The manual-clip gate note becomes an ACTION: a **"Generate transcript"**
button beside the honest note that fires the EXISTING run mirror for the
job (`queued`→`POST /run`, `failed`→`/rerun`) and rides the studio's
existing wake-on-visible poll / O2-style watch; the Create button stays
gated until `transcribe` is done (honesty unchanged — the note now names
the fix instead of sending the user elsewhere). If a run is already
in flight, the button is disabled with the honest running state (the
SX-3 `autoClipView` vocabulary is the ONE copy to reuse — extract, don't
duplicate). Zero backend change. Red-first pins: note→button swap,
disabled-while-running, reuse-fence for the auto-clip view copy.

### SU-2 — Multi-range manual selection (asks 3 + 4; amends D-SX3-2)

**SU-2 lane verdicts (session 52, spec-first, recorded BEFORE code):**

- **D-SU2-1 — the range queue lives in `lib/manualclip.ts` (ONE copy).**
  SU-2 ADDS pure queue arithmetic to the EXISTING module: `RangeChip
  {id, start, end}` + `appendChip(queue, win, id)` / `removeChip(queue,
  id)` / `okChips(queue)` / `chipVerdict(chip)` / `nudgeChip(queue, id,
  edge, delta, span)`. Queue order = creation order. **Dedupe is by
  IDENTITY, not by range** — an id already in the queue makes the append
  a no-op (the component owns unique ids); identical/OVERLAPPING ranges
  are LEGAL queue members (the server owns window semantics; each chip
  = one clip). `chipVerdict` reuses `windowVerdict`; `nudgeChip` reuses
  `nudgeEdge` — the gate + nudge laws stay ONE vocabulary. Inputs are
  never mutated. Node-pinned over the REAL TS.
- **D-SU2-2 — the draft IS the pending chip; the queue persists
  (amends D-SX3-2; fixes ask 4 by construction).** A pointer drag ≥
  `MIN_DRAG_S` COMMITS a chip on pointerup (auto-selected) and clears
  the draft; a short click clears the draft and NEVER touches the
  queue. A new drag writes only to the draft — prior selections
  survive by construction. Toggling manual mode OFF still discards
  BOTH draft and queue (the SX-3 honest-zero law survives — ask 4 is
  about DRAGS, not about leaving the mode).
- **D-SU2-3 — selected chip; nudge + remove act on it.** The
  last-committed chip is selected; clicking a chip band (timeline)
  or its row selects it. The edge handles (`role="slider"`, Arrow ±1 s)
  render for the SELECTED chip only and nudge via `nudgeChip` (the
  partner-edge law is the same `nudgeEdge`). Per-chip remove
  (`data-role="manual-chip-remove"` + `data-chip-id`) and "Clear all"
  (`data-role="manual-clear-all"`); the pending draft keeps its own
  readout (`data-role="manual-draft"` survives) and clear.
- **D-SU2-4 — gate-failing chips are marked, excluded, honestly
  named.** A chip outside 30–180 s renders warn-tinted with a concrete
  reason ("too short/too long — excluded") and is EXCLUDED from the
  Create set (`okChips`); the server gate stays the sole authority
  (the pre-check is honest, never authoritative). Overlap/identical
  ranges are allowed (D-SU2-1) — no client-side dedupe of ranges.
- **D-SU2-5 — "Create N clip(s)" loops the EXISTING mirror
  SEQUENTIALLY.** `data-role="manual-create"` survives; label counts
  the ok set ("Create 2 clips"); disabled at zero ok chips, while
  `!transcribeDone` (D-SX3-5 unchanged), or while creating. The loop
  POSTs `{start, end}` to the EXISTING `/api/ui/jobs/{id}/
  clip-from-window` per ok chip IN ORDER; per item: success → that
  chip LEAVES the queue; failure → that chip SURVIVES with a verbatim
  error toast. Summary: all-ok → one toast ("N clips created." for
  N>1, the server message verbatim for N=1); mixed → one honest
  "N created · M failed" summary + each failure verbatim. No fake
  per-chip undo. `onMutated()` runs once after the loop (new clips
  land in the timeline either way).
- **D-SU2-6 — ZERO backend change (pinned).** Only the EXISTING
  mirrors; every `postJson` literal stays inside the SX-3
  endpoint-support law; no `.py` under `src/clipper` touched except
  tests (source fences).
- **D-SU2-7 — re-aim, don't delete.** SU-1's exact-string Create-gate
  pin (`draft !== null && …`) is RE-AIMED at the new ok-set gate
  (`okChips(chips).length > 0 && transcribeDone && !creating`) —
  D-SX3-5's law (Create gated on transcribe done) is unchanged and
  still pinned; the SX-3 `manual-draft`/`manual-track`/`manual-create`
  roles survive.

The drag APPENDS to a **range queue** instead of replacing a single
draft:

- pointer drag commits a range chip (`0:36 – 1:16 · 0:40`) to a queue
  row; per-chip gate verdict reuses `lib/manualclip.ts` (ONE vocabulary);
- overlapping/identical ranges are allowed (the server owns semantics) —
  but a chip that fails the 30–180 s gate is marked and excluded from
  Create, honestly named;
- per-chip remove (×) + "clear all"; arrow-key edge nudge acts on the
  SELECTED chip (the last-dragged one);
- **"Create N clip(s)"** loops the EXISTING `clip-from-window` mirror
  SEQUENTIALLY (one clip per window — same lockstep core, server gate
  stays the sole authority): per-item verbatim results, partial failure
  honest ("2 created · 1 failed" + the failed chip SURVIVES the queue,
  the created chips leave it), zero per-chip fake undo;
- a NEW drag no longer destroys prior selections (ask 4 is fixed by
  construction — the draft is the pending chip, the queue persists);
- pure queue arithmetic (append/dedupe-by-identity/remove/create-order/
  verdict-exclusion) in `lib/manualclip.ts` (the ONE copy), node-pinned
  over the REAL TS;
- CDP: two drags → two chips → Create 2 → both clips land (DB truth),
  remove/clear, a too-short chip blocks only itself, 390px.

### SU-3 — Layout picker on every auto-clip start (ask 2)

- ONE shared picker component (or a tiny shared options list — the lane's
  spec-first call) over the **FormatPreset vocabulary**, drift-fenced
  against `sources._FORMAT_VALUES` (the ONE validation copy):
  tiktok 9:16 / portrait45 4:5 / landscape 16:9 / square 1:1 (+ any
  future member automatically via the fence, not by hand);
- mounted on BOTH auto-clip start surfaces: `SourceProjectActions`
  (rides the `format` knob through the EXISTING `parse_job_knobs` mirror
  body) and the studio auto-clip start (D-SX3-6 — the G3 mirrors don't
  take knobs today; if the run mirrors have no format channel, the
  picker sets the JOB's format through the existing format mirror
  (`POST /api/ui/jobs/{id}/format`, Q4/V0) BEFORE the run — the lane's
  spec-first verdict picks ONE and fences the other out);
- **DRIFT FIX (in this lane):** `NewJobForm`'s Format select gains the
  missing `portrait45` option (fence: select options ⊇
  `_FORMAT_VALUES`);
- default stays current behaviour (recipe/job default) — a user who never
  touches the picker gets today's exact run (byte-identical zero-diff).

## 2. NOT in this card

- Style-preset picking at auto-clip time (aspect FORMAT is the ask; style
  presets stay per-clip in the studio — revisit only if the user asks).
- Backend changes of any kind (all three lanes are frontend + existing
  mirrors; a lane that finds itself needing a backend change STOPs and
  records the discovery instead).
- Transcript-free manual clipping (the V0 mirror genuinely needs
  `sentences.json`; SU-1 generates it in place, it does not remove the
  dependency).

## 3. Lane outcomes (appended by the session that ships each lane)

### SU-1 — SHIPPED 2026-12-16 (session 51, branch `studio-followups-su1-2026-12-16`)

Frontend-only, ZERO backend change (the lane diff touches no `.py` under
`src/clipper` except tests — pinned). Spec-first `b10491f` recorded the
D-SU1-1…4 verdicts BEFORE code; feat `9200f8e` + type-consistency
`3df8122` (autoClip prop adopts the shared `ActionButtonView` type —
dist byte-identical). What shipped:

- NEW pure `src/clipper/web/ui/src/lib/runview.ts` — `runView(state) ->
  {available, retry, running}` is the ONE state→view vocabulary (D-SU1-1);
  `StudioPage` derives BOTH the SX-3 auto-clip button view and the new
  transcript button view from the ONE `runView(job.state)` call (the old
  inline ternary is gone; the auto-clip behaviour is byte-identical — the
  states are disjoint).
- The manual-clip gate note KEEPS its honest text; beside it a
  `data-role="transcript-run"` "Generate transcript" button (AudioLines
  icon, glass-ctl) fires the page-owned `onAutoClip` → the EXISTING G3
  mirrors (queued→`/run`, failed→`/rerun`) (D-SU1-2). Running → disabled
  "Running…" (same honest label as auto-clip); no run affordance (the
  edge states) → the button HIDES and the fallback copy survives verbatim
  (D-SU1-3). Create stays gated on `transcribe` done (D-SX3-5 fenced).
  Convergence rides the existing 2.5 s wake-on-visible poll (D-SU1-4 — no
  new polling machinery).
- 14 red-first pins `tests/test_studio_su1_2026_12_16.py` (node
  `--experimental-strip-types` over the REAL TS × the whole state
  vocabulary incl. zero-is-valid; source fences: ONE-derivation law,
  `onClick={onAutoClip}`, fallback-copy survival, Create gate unchanged,
  no-new-endpoint-family scan; dist freshness + real-dist ban-guard).
- Suite **2566 passed / 1 skipped**, ruff + ban-guard + tsc + build clean.
  Review 0 hard / 0 spec-missing.
- **CDP 16/16** on a seeded throwaway server (:8831, fresh `/tmp/su1-cdp`,
  CWD-local config.yaml per the session-43 law, auth off, real 60 s ffmpeg
  proxies): auto-clip regression (enabled "Auto-clip" on queued) → manual
  toggle → drag 10→50 s → note kept + button present/enabled + Create
  disabled → click → **POST `/run` observed on the wire** (the ONLY stubbed
  decision is the HTTP RESPONSE via Fetch.fulfill so the real pipeline
  never runs on the seed — UX-2 precedent) → "run queued." toast → draft
  survives → 390px zero overflow → second job forced `running` →
  transcript + auto-clip BOTH disabled "Running…" → console clean.
- **HARNESS LESSON (new face):** `runsvc.reconcile_orphaned_runs` at server
  startup flips any `running` job whose PER-JOB flock is FREE to `failed`
  (the P5b law) — a CDP seed wanting a `running` job MUST hold
  `<data>/run/jobs/<id>.lock` (flock sidecar) BEFORE the server starts,
  or the honest reconcile eats the seed. Also: the pid-file trap recurred
  (wrapper shell pid) and `pkill -f <pattern>` self-matched the invoking
  shell again (SIGTERM 143) — kill by the port's PID from `ss -ltnp`.

### SU-2 — SHIPPED 2026-12-16 (session 52, branch `studio-followups-su2-2026-12-16`)

Frontend-only, ZERO backend change (D-SU2-6 — the lane diff touches no
`.py` under `src/clipper` except tests; pinned). Spec-first `d33535e`
recorded the D-SU2-1…7 verdicts BEFORE code; feat `6053974` + CDP-caught
fix `10029d5` + review newline fix. What shipped:

- `lib/manualclip.ts` gains the PURE queue surface (D-SU2-1, ONE copy):
  `RangeChip{id, start, end}`, `appendChip` (identity dedupe — identical
  and overlapping ranges are legal; input never mutated), `removeChip`,
  `okChips` (creation order), `chipVerdict` (reuses `windowVerdict`),
  `nudgeChip` (reuses `nudgeEdge`). Node-pinned over the REAL TS
  (18 red-first pins, `tests/test_studio_su2_2026_12_16.py`).
- `SourceStage`: every committed drag APPENDS a chip (D-SU2-2 — ask 4
  fixed by construction); the draft is the pending chip (pointerup past
  `MIN_DRAG_S` commits + auto-selects; short click clears the draft
  only; toggle-off discards draft AND queue). Selected chip carries the
  `role="slider"` ±1 s handles (D-SU2-3); `manual-queue` row with
  per-chip remove (`manual-chip-remove` + `data-chip-id`) + Clear all;
  gate-failing chips are warn-tinted, marked "excluded", counted out of
  the Create set (D-SU2-4); "Create N clip(s)" loops the EXISTING
  `clip-from-window` mirror SEQUENTIALLY with per-item verbatims + ONE
  "N created · M failed" summary (D-SU2-5); the `manual-draft` readout
  + SU-1's transcript-gate note survive (the note now fires for chips
  too — D-SU2-7 re-aim of the SU-1 Create-gate pin; D-SX3-5 law held).
- CDP lesson (new face): synthetic same-task pointer drags never
  re-render between events — the commit MUST read a ref mirror
  (`draftRef`/`commitDraft`), never the state closure (first run 8/20;
  re-run 20/20 with real disk proof: nudged window 5.0–46.0 + 10.0–50.0
  landed in `clip_plans.json` + 2 `clips` rows). Suite **2584/1**;
  ruff + ban-guard + tsc + build clean; review 1 hard (trailing
  newline — fixed) / 0 spec-missing. NEXT: SU-3 — layout picker on
  auto-clip start (last Phase SU lane).

### SU-3 — lane verdicts (spec-first, recorded BEFORE code — session 53)

- **D-SU3-1 — ONE shared PURE options list, not a shared component.**
  NEW `web/ui/src/lib/formats.ts`: `FORMAT_OPTIONS: {value,label}[]`
  (the ONE picker vocabulary copy — card order tiktok 9:16 /
  portrait45 4:5 / landscape 16:9 / square 1:1) + `formatLabel`
  (unknown value → the value itself, honest). Each surface renders its
  OWN local select (the sentinel semantics differ per surface) but ALL
  options come from the ONE list. **Drift fence (Python test):**
  `set(FORMAT_OPTIONS values) ⊇ sources._FORMAT_VALUES` (the enum-derived
  validation copy) — a future `FormatPreset` member makes the fence RED
  until the list grows; members are never added by hand per surface.
- **D-SU3-2 — SourceProjectActions channel: the `format` knob through
  the EXISTING mirror body.** The picker rides the SX-2 mirror's
  `parse_job_knobs` body (the ONE server validation copy — no new
  channel). Default = sentinel "Recipe default" (`""` → the body OMITS
  `format` → today's byte-identical submit); an explicit pick OVERRIDES
  a recipe's format knob (recipes stay presets; the picker is the
  explicit per-start override). "Make clips by hand" stays
  `{mode:"quick"}` verbatim — its format rides the job default (SX-3
  owns in-stage controls; the card mounts the picker on AUTO-CLIP
  surfaces only).
- **D-SU3-3 — Studio channel: the Q4/V0 JOB-FORMAT mirror BEFORE the
  run; the G3 mirrors get NO knobs.** The run mirrors take no body
  today and the card forbids backend change (D-SU3-5), so the picker
  sets the job's format through the EXISTING
  `POST /api/ui/jobs/{id}/format` (form body via `postApi`, no restamp —
  fresh plans inherit `jobs.format` at creation, the Q4 law) and THEN
  fires the EXISTING `/run|/rerun` — ONE order, fenced by pins. The
  picker's default = the job's CURRENT format from the envelope
  (`job.format`; null → an honest "Job default" sentinel that never
  posts). Pick === current → the mirror call is SKIPPED (zero-write
  byte-identical run). Format-step failure → verbatim toast, the run
  NEVER fires. Restamp is deliberately not offered (this is a start
  surface; re-stamping existing clips is JobSettingsPanel's explicit
  job). The SU-1 transcript button shares the autoClip flow — same
  honest behavior.
- **D-SU3-4 — DRIFT FIX: `NewJobForm`'s Format select renders from the
  shared list** (the missing `portrait45` appears; the fence "select
  options ⊇ `_FORMAT_VALUES`" passes by construction — one copy).
  No surface hand-writes format option literals (source fence).
- **D-SU3-5 — ZERO backend diff** (SU-1/SU-2 law): the lane diff
  touches no `.py` under `src/clipper` except tests; every client call
  literal stays in the known endpoint families (endpoint-family scan
  pin).
- **D-SU3-6 — picker placement honesty (studio):** the picker renders
  beside the auto-clip button in the source-timeline head and ONLY
  while the run affordance exists (`autoClipView.show`) — a format pick
  with no run to start is JobSettingsPanel/ReframeStage territory, not
  this surface.
