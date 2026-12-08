# m14 — state-change motion & feedback pass

Status: **DECIDED 2026-12-09** (user: "we don't have any animations showing
useful state changes … the UI/UX has improved but needs significant
improvements"). Scope chosen by the user's explicit complaint: motion that
*communicates state*, not decoration.

## Problem

The dashboard is silent about change:

- Polled fragments swap `outerHTML` wholesale — a badge flipping
  `queued → running → done` gives the user zero feedback about *what*
  changed or *when*.
- A run finishing while the user looks elsewhere produces no notification
  at all (the `#flash` region only reacts to the user's own actions).
- The pipeline dropdown pops in/out with no transition; on phone it is a
  bottom sheet that appears instantly.
- `pipewrap.js` rewrites its panel's `innerHTML` every 2.5 s even when
  nothing changed — the same click-eating class of bug the signature gate
  fixed for htmx regions (dropdown rows are links; a rebuild straddling a
  tap can swallow it).

## Decisions

1. **Keyed change-flash.** Every meaningful unit inside a signature-gated
   polled fragment carries a stable `data-k` key (job cell, job state
   badge, stepper entry, run-control row). `livepoll.js` diffs old vs new
   fragment in `htmx:beforeSwap` (it already parses both strings for the
   signature gate) and, once the swap proceeds, pulses a 2 px accent ring
   (`.state-flash`, 900 ms ease-out) on **exactly** the elements whose
   visible text changed. Unchanged DOM is never touched — the button-safety
   invariant from the 2026-12-09 click-eating fix is preserved.
   Ring (box-shadow), not background: the animation must not displace an
   element's own surface colour mid-run.
2. **Terminal-transition toasts.** When a polled swap moves a job state
   badge from live (`queued`/`running`) to terminal (`done`/`failed`/
   `awaiting_qc`/…), a toast (`role="status"`, `aria-live="polite"`,
   auto-dismiss 6 s, max 3 stacked, tap-to-dismiss) names the job (first 8
   chars of the id) and the outcome. Coloured by outcome (ok / err /
   accent).
3. **Dropdown motion.** 160 ms open animation: desktop drops down
   (`translateY(-4px) → 0`), phone bottom sheet rises (`translateY(12px)
   → 0`). Close stays instant (native `<details>`; animating close needs
   JS for zero user value).
4. **Dropdown change guard.** `pipewrap.js` rebuilds its panel only when
   the serialized content actually differs from the last render — same
   principle as the htmx signature gate, applied to the hand-rolled poller.
5. **Reduced motion.** The existing global
   `@media (prefers-reduced-motion: reduce)` kill switch (app.css) covers
   every new animation. Toasts must still *appear* under reduced motion —
   they are class toggles, not animation-dependent.
6. **Test seam.** `livepoll.js` exposes `window.__clipperMotion`
   (`diffFragments`, `flashKeys`, `toast`) so the real shipped logic can be
   exercised in a real browser (CDP render→check), not just statically
   pinned.

## Non-goals (rejected)

- Page-transition / view-mode animations (the pre-paint `data-view` switch
  must stay instantaneous — a fade-in would *look* like the flash-of-wrong-
  layout the 2026-12-07 fix removed).
- Skeleton loaders (fragments are small and server responses are ~10 ms).
- Animated counters, confetti, sounds — decoration, not state.
- Animating `<details>` close.

## Addendum — clip-grid freshness (found during m14 verification)

The job-detail page polls ONLY its head fragment (`#rundetail`); the clip
section (`#clips`) renders at page load. A run that selects/renders clips
while you watch leaves the grid stale — and the head poller DISARMS on the
final swap (terminal state), so the new clips never arrive without a manual
reload. Same "updates take a minute" disease as the head, different organ.

Decision: the clip section becomes its OWN signature-gated polled region
(`partials/jobdetail_clips.html`, route `/partials/jobdetail_clips/<job>`)
with the SAME in-flight gate as the head (`queued`/`running` only). The
final poll (state now terminal) renders the final grid and drops its own
poller — the last swap carries the last clips. Each clip card carries
`data-k="clip:<clip_id>"` so the m14 change-flash pulses exactly the cards
that changed (new clip, status flip, version bump).

Mutations inside the grid (approve/reject/rerender/delete/batch checkboxes)
sit in a region that only swaps while the job is in flight — and mutations
answer 409 while the worker lock is held, so a swap can never clobber an
in-progress QC session on an idle job.

## Contract (pinned by tests/test_ui_state_motion.py)

- joblist fragment: `data-k="job:<id>"` per cell, `data-k="state:<id>"`
  on the state badge.
- job-detail head fragment: `data-k="step:<stage>"` per stepper entry,
  `data-k="state:<id>"` on the state badge, `data-k="runctl"` on the
  run/stop control row (both branches share the key).
- `livepoll.js`: beforeSwap diff → queue → afterSwap flash + toasts;
  `__clipperMotion` seam; toast container `#clipper-toasts`.
- `app.css`: `@keyframes stateflash`, `.state-flash`, `#clipper-toasts`,
  `.toast`, `panelin`/`sheetin`, global reduced-motion kill switch.
- `pipewrap.js`: panel rebuild is change-guarded.
## Addendum 2 — intra-stage progress (m14-2)

"Scoring is in-flight" said nothing about whether it was at minute 1 or
minute 19 of a 20-minute stage. Contract:

- A long stage publishes `<job_dir>/progress.json`:
  `{"stage": <coarse name>, "done": int, "total": int, "label": str,
  "updated_at": iso}`. Writers are BEST-EFFORT — progress must never
  fail a stage (atomic tmp+replace, OSError swallowed).
- Hooks (only where a real loop exists): `score` writes per LLM batch,
  `render` writes per clip. `transcribe` is one whisper call — no hook,
  the line simply does not show.
- The head partial renders the line ONLY when the file's `stage` matches
  the coarse stage that actually has an in-flight fine AND the job is
  `running` — a stale file from a previous stage/run can never leak.
  `worker.run_job` deletes the file when a run starts.
- `progress` (minus `updated_at`) is part of `_head_sig`, so progress
  ticks actually trigger the (signature-gated) swap.
- New module `clipper/progress.py` — pure stdlib, never raises on read.
