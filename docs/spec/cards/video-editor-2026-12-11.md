# Card — video-editor-style source player (2026-12-11)

> **Status: PLANNED.** User directive (session 3l, verbatim intent):
> "we see the source video in full in this video player, we can choose
> where tracking applies … we get the full source clip into the player,
> we can choose points along the scrubbing part of the video where we
> want clips to be generated from as well and essentially the whole
> control … available to use in a sort of video editor style preview of
> the source clip, subtitles would be adjustable, tiktok boundaries and
> properly cropping it for each format."
>
> This SUPERSEDES the R3 clip editor as the future home of clip work
> (R3 stays until this lane ships — it is the current tool). Blocked on
> the R2→R5 merge + user validation of the React surface (this lane
> builds ON the R-lane SPA, not beside it).

## 1. What already exists (build on this, don't rebuild)

| Need | Existing machinery |
|---|---|
| Full source video in a player | `proxy.mp4` per job, served via `/media/jobs/{jid}/…` (M1) |
| Points along the timeline | `shots.json` markers (M3, R3 already renders bands), transcript word timings (M2), sentence boundaries (`sentences.json`) |
| "Make a clip from a window" | force-select from the registry (M4/Q2) + quick-split greedy packing (quickclip card, pure `quick_split.py`); `qc_actions` writes `clip_plans.json` + `clips` rows in lockstep |
| Where tracking applies | the layout decision emits a KEYFRAMED crop track (`layouts.py`: `_key_times`, static/track windows) — M6a–g, per clip, in `layout.json` |
| Subtitles adjustable | the 20 caption knobs + `CaptionOverlay` (R3) + tier-2 burn preview (R5) |
| Platform boundaries | safe zones per platform (M9 config), `safe_zone_platform` knob, ASS PlayRes per format preset (quickclip Q4) |
| Per-format cropping | crop math exists (`layouts.py` center/face windows, M6 crop path); render honors the clip's format preset |

## 2. What must be BUILT (the honest gaps)

1. **Per-clip format override** — today output format is per-JOB
   (`job.format`). The vision needs per-clip targets (this clip → 9:16
   TikTok, that one → 1:1). Server: a `format` override on the clip
   plan + render honoring it; QC/edit plumbing mirrors the caption
   knob discipline (one shared apply half).
2. **"Create clip from window"** — a first-class action: pick in/out on
   the FULL-source timeline → server validates against the gate
   (30 s floor + grandfathering, `cuts.py`) → writes a clip plan
   (same lockstep core `force-select` uses) → renders via Activity.
   Pure core: `cuts.py`-validated window → `ClipPlan` constructor.
3. **Crop preview** — a cheap burn that shows "this is what the 9:16
   crop of THIS window looks like" (format + crop track applied),
   built on the R5 preview-frame core (same tier-2 discipline: one
   ffmpeg burn per explicit action, never per keystroke).
4. **Track visibility/steering** — render the clip's crop-track
   keyframes ON the timeline (from `layout.json`); "choose where
   tracking applies" ships in two steps: (a) VIEW the track + toggle
   face-follow per window (knob already exists), (b) STRETCH later —
   manual keyframe editing is a stretch lane, not a promise.
5. **The unified page itself** — one player, full source; layers:
   shot bands / transcript density / clip regions (draggable in–out
   handles, multiple) / crop-frame overlay (per selected format, with
   safe-area guides) / caption overlay. The R3 editor's trim track,
   caption overlay and action bar move INTO it.

## 3. Lanes (one per session, `/next-lane video-editor-2026-12-11`)

- [ ] **V0 — backend: per-clip format + window→clip core** (pure core
      first: window validation + plan construction + the format
      override apply-half; JSON mirrors; red-green).
- [ ] **V1 — the source player page** (`#/job/{id}/studio` or replacing
      `#/clip/{id}` once validated): full-source `<video>` + timeline
      with shot bands, transcript density strip, clip regions with
      drag handles; "create clip here" wired to V0.
- [ ] **V2 — crop & format overlay**: pick target format → crop-frame
      overlay + safe-area guides on the player; "preview crop" burns
      one tier-2 frame (V0 preview core); per-format boundary presets.
- [ ] **V3 — tracking visibility**: crop-track keyframes rendered on
      the timeline; per-window face-follow toggle; honest copy
      ("tracking = face-follow re-layout", no invented transitions).
- [ ] **V4 — consolidation**: subtitles + QC actions + posting sheet
      move into the studio page; R3 editor + job-detail edit forms
      retire AFTER user validation (deletion lane, same rule as Jinja).

## 4. Constraints (inherited, non-negotiable)

- Card R bans: no heavy drop shadows, no neon gradients, ≤150 ms
  motion, `prefers-reduced-motion`; ban-guard on built CSS.
- Honesty rule: the player shows pipeline reality — no fake
  transitions, "tracking" = face-follow, preview ≠ committed until
  saved; tier-2 preview labeled as a real burn.
- Every mutation through the existing shared-apply-half discipline
  (one rule half, two transports); gate validation verbatim
  server-side; CPU-only tests (FixtureGpuAdapter).
- Renders are expensive: preview actions are EXPLICIT (button/confirm),
  never per-keystroke; worker queue untouched (one job at a time).
- Perf note: full-source `<video>` = the existing proxy (no new transcodes).

## 5. Dependencies / blockers

- R2→R3→R4→R5 merged to `main` + user validation (this builds on the SPA).
- User decision at V0: does "create clip from window" bypass
  candidates/scoring entirely (quickclip semantics) or feed the
  registry (provenance)? — ask before building.
- Stretch (NOT promised): manual crop-keyframe editing; multi-clip
  batch crop; transition presets (don't exist in the pipeline).