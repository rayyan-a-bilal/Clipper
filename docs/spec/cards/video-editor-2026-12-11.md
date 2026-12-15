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

- [x] **V0 — backend: per-clip format + window→clip core** (pure core
      first: window validation + plan construction + the format
      override apply-half; JSON mirrors; red-green). — see §V0 decisions
      (D-V0-1…D-V0-5); Q4 already shipped the format apply-half, so V0
      = window→clip core + dedicated format mirror + rail `format` field.
      **STATUS (lane B1, session 4f, 2026-12-12): SHIPPED** —
      `qc_actions.create_clip_from_window` + `mutations.apply_window_clip`
      / `apply_clip_format` + mirrors `POST /api/ui/jobs/{id}/
      clip-from-window` + `POST /api/ui/clips/{id}/format` + additive
      `format` on `_clip_row_json`. 20 pins red-first
      (`tests/test_video_editor_v0_2026_12_12.py`); suite **1809/1**,
      ruff + ban-guard clean (no frontend change → tsc/build untouched).
      **Pre-landing review: 0 hard / 3 flagged judgements:**
      (1) *Duplicated Code (shape)* — new core vs `force_select` share
      an orchestration shape; the helpers (`_next_clip_id`,
      `_upsert_clip_row`, `_clip_window_transcript`) ARE shared and the
      rules differ genuinely (no candidate, format inheritance, strict
      gate, no padding); a common `_create_plan` extraction would
      refactor `force_select`'s heavily-pinned behaviour — recorded,
      extract only when a THIRD creation path shows (codegen rule 8).
      (2) *Defensive `FormatPreset(job.format)` fallback* — a corrupt/
      legacy `jobs.format` degrades to tiktok instead of 500ing (Q4
      core's own defensive default); NaN windows pass the `start < 0`
      check but `effective_cut` refuses them BEFORE any persist —
      verified, nothing writes. (3) *"Pure core first" honoured by
      REUSE, not a new module* — the validation surface IS
      `overrides.effective_cut` (the cuts.py bounds the renderer uses)
      and construction lives in `qc_actions` exactly like `force_select`
      (codegen golden rule 2); a second construction site would be the
      Duplicated-Code smell, not purity. **NEXT (B2 = S4a):** consume
      the two mirrors; per D-V0-3 the studio envelope regions do NOT
      yet carry `format` — B2 adds it if the reframe stage needs it
      (the clip-rail row already does).
- [x] **V1 — the source player page** (`#/job/{id}/studio` or replacing
      `#/clip/{id}` once validated): full-source `<video>` + timeline
      with shot bands, transcript density strip, clip regions with
      drag handles; "create clip here" wired to V0. — **ABSORBED into
      studio-redesign S2 (SHIPPED 2026-12-11, `main`)**: the workspace
      shell + persistent proxy player + source timeline (shot bands +
      clip regions + click-to-seek) shipped there; the transcript
      density strip + DRAG handles + the "create clip here" wiring ride
      S4a/S4b (loop-plan B2/B3) over the V0 core.
- [x] **V2 — crop & format overlay** (absorbed → S4b SHIPPED 2026-12-12; checkbox hygiene 2026-12-15): pick target format → crop-frame
      overlay + safe-area guides on the player; "preview crop" burns
      one tier-2 frame (V0 preview core); per-format boundary presets.
      — ABSORBED into **S4b** (loop-plan B3; V0's format mirror is its
      backend).
- [x] **V3 — tracking visibility** (absorbed → S4a SHIPPED 2026-12-12; checkbox hygiene 2026-12-15): crop-track keyframes rendered on
      the timeline; per-window face-follow toggle; honest copy
      ("tracking = face-follow re-layout", no invented transitions).
      — ABSORBED into **S4a** (loop-plan B2; tracking-overlay data).
- [x] **V4 — consolidation** (absorbed → S7 SHIPPED 2026-12-12; deletion half stays its own user-GO lane; checkbox hygiene 2026-12-15): subtitles + QC actions + posting sheet
      move into the studio page; R3 editor + job-detail edit forms
      retire AFTER user validation (deletion lane, same rule as Jinja).
      — ABSORBED into **S7** (loop-plan B8; deletion stays its own
      user-GO lane). S7 SHIPPED 2026-12-12 (session 5e): the wire-half
      is DONE — subtitles = the S5b caption stage, QC = approve/reject on
      the ExportStage action bar, posting sheet = the Post… deep-link
      (`#/clip/<id>/posting`, m10-7 untouched). The retire-half stays
      open in the user-GO deletion lane (this checkbox stays unchecked
      until both halves close — studio-redesign card §S7 lane status).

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

- ~~R2→R3→R4→R5 merged to `main` + user validation~~ DONE — R2→R5 all
  merged to `main` (2026-12-11); the SPA is the entire UI since
  ui-retirement T1a.
- ~~User decision at V0: bypass candidates/scoring or feed the
  registry?~~ **ANSWERED as D-V0-1 below** (2026-12-12, lane B1 —
  recorded because the loop runs unattended; the user can revisit and
  the registry-feed half is additive if they want it).
- Stretch (NOT promised): manual crop-keyframe editing; multi-clip
  batch crop; transition presets (don't exist in the pipeline).

## V0 decisions (2026-12-12 — session 4f, loop lane B1, branch `video-editor-v0`)

**D-V0-1 — "create clip from window" BYPASSES the registry (quickclip
semantics); provenance rides the existing `forced`/`force_reason`
channel.** The window IS the selection: no `candidates` row, no
scoring, `weighted_score = 0.0` (honest — quick mode carries 0.0 by the
same construction). Rationale: (a) the card's own §2.2 construction
spec says "writes a clip plan (**same lockstep core `force-select`
uses**)" and force-select writes NO candidates row; (b) m9-5 immutable-
artifact discipline — `candidates.json` is never written by the QC
lane; (c) the quick-mode precedent (Q3: "windows ARE the clips");
(d) m10-13 precedent — a live gap rides an EXISTING override channel
before new pure surface is added. The clip IS visible everywhere clips
are listed (clip rail, studio regions, gallery) — only the CANDIDATE
registry (a scored-provenance view) does not show it. If the user later
wants registry provenance for window clips, that is an additive later
lane (synthesize a candidate row), not a V0 blocker.

**D-V0-2 — the window gate is STRICT 30–180 s (no grandfathering).**
Q1's rule: "NEW cuts (force-select, generation) never pass legacy_ok"
— a user-picked window is a NEW cut, and the grandfathering rule keys
off the plan's OWN window (which for a new plan IS the picked window,
so legacy_ok would silently admit 15–30 s windows). Validation runs
through the ONE existing surface: `overrides.effective_cut(plan)` with
`legacy_ok=False` → `CutError` text verbatim ("too short: …" /
"too long: …" / "inverted cut: …"). `start < 0` is refused concretely
(no clamping — force_select clamps only because its PADDING extends
outward; a timeline window has nothing to clamp against). Persist
AFTER validation — a rejected window writes NOTHING (force_select
discipline).

**D-V0-3 — the window clip inherits the JOB's format preset (Q4 rule),
and V0 adds the DEDICATED per-clip format mirror.** Q4 (quickclip,
2026-12-09) already shipped the per-clip `format` field + the apply-
half (`qc_edits.set_clip_format`, dirty-set + render honoring) — the
video-editor card §2.1 gap predates knowing that; V0 therefore does
NOT rebuild it. What V0 adds: (a) `apply_clip_format` +
`POST /api/ui/clips/{id}/format` (JSON) — the Q4 apply-half was only
reachable through the layout form (which merges the whole caption
layer); S4a/S4b (per-clip format UI, D4 4:5) get a clean endpoint;
(b) `format` rides the clip-rail row JSON (`_clip_row_json`) so the
SPA sees each clip's current preset; (c) window clips inherit
`jobs.format` like every generated plan (select-stage Q4 rule).
Studio-envelope regions do NOT carry `format` yet — S4a (B2) owns that
when the reframe stage consumes it (recorded so B2 doesn't assume).

**D-V0-4 — window containment vs source duration is the TIMELINE UI's
job, not the service's.** The service validates the GATE only (the
card §2.2 scope: "validated against the gate"). A window extending
past the source end is contained client-side by the V1/S4b timeline
(the studio envelope already ships `duration_s`); server-side probe
checking is a recorded future option, not built (write-only-what-the-
card-requires). Known limitation until a UI lane builds the picker:
the mirror accepts out-of-source windows and the failure surfaces at
render time.

**D-V0-5 — score-badge honesty follow-up (for S4a/S7, NOT this lane).**
The S3 gallery gates its score badge on the job MODE (quick → no
badge). A window clip on a SMART job carries `weighted_score = 0.0`
and `forced = True` — a 0.0 badge would be honest but noisy. When the
studio surfaces window clips, gate the badge on `forced` too (or on
score > 0); recorded here so the lane that builds it sees the note.