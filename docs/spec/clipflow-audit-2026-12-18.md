# Clip-flow audit — bugs, sprawl, and the simplification plan (2026-12-18)

**Trigger (user, live testing on downloaded videos, 2026-12-18):**
> "We should be able to create clips of any length, remove the 30 second
> limit. Also when I clicked generate transcript, it selected quick and
> auto generated candidates, it shouldn't do that… I can't pick the
> subject on the second clip. It's greyed out… why are we not doing this
> all in studio… there's like 3 players that popup when I try reframe…
> audit, create docs and execute on simplifying the use case. Delete
> useless pages that repeat data or are redundant."

Evidence base: the live prod DB (`/mnt/rai-storage/clips/clipper.db`),
the shipped UI source at `57f7db8`, and the user's session. This audit
is discovery — the lanes in
`docs/spec/cards/clip-flow-simplify-2026-12-18.md` are the execution;
verdicts get committed spec-first per lane (the Phase SP discipline).

---

## 0. Live evidence (prod DB, read-only)

- **Job `bab05cf0…` ("find your voice", Nimi)** — full quick pipeline
  DONE incl. layout; 10 clip plans. **clip01 = 22.5 s** — BELOW the
  30 s floor. Every duration-gated action on it (trim, reframe-adjacent
  mirrors, override cuts) is rejected "too short". This is the user's
  "I can't even do the reframe on the first clip".
- **Job `8ee5bdc7…` ("Well They Know Each Other")** — quick pipeline
  FAILED at `layout`: `[ONNXRuntimeError] … CUDNN_BACKEND_API_FAILED`
  on `Conv_55` (GPU cuDNN path). Face/tracking never ran → no subject
  candidates on any clip of this job. Same stage PASSED on `bab05` —
  the failure is intermittent (VRAM/cuDNN territory, the known
  ORT-1.32-cu13 constraint).
- Three more jobs sit `queued` (Cheetah, "I'm really sorry", Buy Cars)
  — the queue is backed up behind the failures.

## 1. Findings

### F1 — The 30–180 s duration fence (the "30 second rule")

Origin: quickclip card 2026-12-09 ("clips are 30s–180s", user
directive). It is now SUPERSEDED by the 2026-12-18 directive ("clips
of ANY length"). The fence is enforced in FIVE places:

1. `src/clipper/cuts.py` — `MIN_CLIP_S = 30.0` / `MAX_CLIP_S = 180.0`
   + `LEGACY_MIN_CLIP_S = 15.0` grandfathering; step 6 of the M5c
   validation raises `CutError("too short"/"too long")`.
2. `src/clipper/overrides.py` — `effective_cut` re-validates against
   the same bounds on every manual/reframe edit.
3. `src/clipper/web/uimutate.py` — the trim/override mirrors
   re-validate (floor selection at L550, gate blob `min_s`/`max_s` at
   L622).
4. `src/clipper/quick_split.py` — chunks tails under `MIN_CLIP_S` into
   the previous chunk and never past `MAX_CLIP_S` (SPLITTING policy —
   arguably still wanted; it's about how quick jobs chunk, not what is
   VALID).
5. `src/clipper/web/ui/src/pages/ClipEditorPage.tsx` — the trim handles
   enforce the same gate CLIENT-side ("enforced client-side AND
   server-side … the mirror re-validates verbatim").

### F2 — "Generate transcript" runs the WHOLE pipeline

`StudioPage.tsx` L256–273 (SU-1, verdict D-SU1-3): the transcript note
was turned into an action that "fires the page-owned `autoClip` → the
EXISTING G3 mirrors". So clicking **Generate transcript** POSTs the
full-pipeline run mirror; in quick mode that runs
`quick_split → clip_plans` and auto-generates candidates + up to 10
clip plans. The tooltip ("the transcript stage runs first") is honest
about ORDER but not about SCOPE — the run does not stop after
transcription. There is NO transcript-only path anywhere: the run
queue (`web/queue.py` TaskQueue → `runsvc`) and worker execute the
job's full stage plan with no stop-after knob.

### F3 — Subject pick is greyed out by the wrong gate

`SubjectPickPanel.tsx` L88: `hasPreview = hasProxy && proxyUrl !==
null` — the picker requires a RENDERED preview proxy; the disabled
tooltip says "needs the preview proxy — run the pipeline first". On a
job whose layout/tracking already ran, subject selection should be
possible from the TRACKING data alone; on a failed-layout job there is
nothing to pick (F7), which the UI must say honestly instead of
pointing at "run the pipeline". User directive: **subjects pickable on
EVERY clip, candidates shown at that stage only.**

### F4 — Player sprawl (the "3 players" complaint)

Six interactive `<video>` surfaces ship today, three of them at once
in the reframe flow:

| # | Surface | Where | Role |
|---|---------|-------|------|
| 1 | Workspace player | `ReframeStage` (VideoPreview) | the MAIN studio player — tracking boundary rides it |
| 2 | Subject picker overlay | `SubjectPickPanel` (own VideoPreview) | pops over #1 with a SECOND player |
| 3 | Manual crop overlay | `ManualCropPanel` (own VideoPreview + timeline) | pops over #1 with a THIRD player |
| 4 | Clip editor | `ClipEditorPage` `#/clip/<id>` (dominant `<video>` + trim + captions) | a full separate page for one clip |
| 5 | Job detail inline video | `JobDetailPage` L624 | preview-ish duplicate |
| 6 | Source stage player | `SourceControls` | source-video transport |

(Plus `StudioAmbient` — non-interactive background, fine.) The user
hit #1 + #2 + #3 simultaneously while reframing, and #4 exists for
trim/captions — the same clip is editable in two places with two
different grammars.

### F5 — Page sprawl / repeated data

Job-related data is spread over **JobDetailPage** (envelope, video,
RUN/RE-RUN/STOP, 15+ actions, settings folds), **StudioPage** (six
stage tabs over the same job), and **ClipEditorPage** (per-clip trim /
captions / approve / re-render). Approve/reject/re-render/re-layout
exist on BOTH JobDetailPage and ClipEditorPage (SP-11 migrated two
copies of the same verbs). AssetLibrary/Posts/Gpu/Users are separate
but justified surfaces; the redundancy is job/clip editing.

### F6 — Reframe drag does nothing (user report — needs repro)

"Dragging and dropping the selection for reframe doesn't change
anything in the UI. The little reframe player on the left." The
workspace player's tracking boundary is supposed to be draggable
(`TrackingBoundary` rides the S2 workspace player invariant). Either
the drag updates state the visible player never re-reads, or the drag
surface the user grabbed belongs to an overlay whose changes only land
after APPLY. Lane CF-4 must reproduce on a real clip, fix, and pin.

### F7 — Detection reliability

- `8ee5` layout died on the cuDNN path (`CUDNN_BACKEND_API_FAILED`) —
  intermittent GPU failure, no CPU-EP fallback in the layout stage, so
  the whole job dies instead of degrading.
- "It didn't detect the first person in the clip" (on `bab05`, where
  layout PASSED) = zero/short face tracks on the opening — detection
  quality/threshold territory (YuNet conf 0.5 default).
- GPU-window constraint applies to any live proof (BLOCKED.md); the
  lanes may fix CODE + unit tests CPU-only, live re-runs need the
  user's GPU-free window.

### F8 — Reframe discoverability

"Reframing" exists as three entry points with three names: the studio
**Reframe** stage (format pills + mode toggles), **ManualCropPanel**
(drag/nudge crop windows), and **ClipEditorPage** trim handles +
"tracking" honesty labels. No single mental model: "pick a subject →
the crop follows → burn when happy" is nowhere stated. CF-4/CF-5 owe
the user ONE flow.

## 2. The simplification target (one paragraph)

One job page (studio) where the pipeline is a conveyor: **Source →
Transcript → Discover → Reframe (one player, in-place subject/crop
editing, live drag) → Captions → Export**, per-clip at every step;
job DETAIL becomes management (status, actions, settings) not editing;
the separate clip editor folds into the studio's per-clip context;
clips have NO duration fence; "Generate transcript" means
TRANSCRIPT.

## 3. Verdicts (binding for the lanes; refine spec-first per lane)

- **D-CF-0a** — The 2026-12-09 quickclip 30–180 s directive is
  SUPERSEDED by the 2026-12-18 user directive: clips of ANY length are
  valid. Validity keeps `start < end` + the full-sentence rule for AUTO
  cuts; duration bounds die as VALIDATION. `quick_split` keeps a
  chunking POLICY target (config knobs) but its output is never
  rejected for length.
- **D-CF-0b** — One interactive player per job view (the workspace
  player). Overlays may control it; they never mount their own.
- **D-CF-0c** — Per-clip subject selection is available whenever
  TRACKING data exists for the clip (not when a render exists);
  "no subjects detected" is an honest state with a re-run action, not
  a grey button pointing elsewhere.
- **D-CF-0d** — Every lane: standing design laws carry (glass tokens,
  ban-guard, compositor-only motion, one primary per view); backend
  unfrozen for dashboard support (D-SP5-4) — CF-1/CF-2/CF-3 touch
  pipeline-adjacent code and MUST stay verdict-first + test-first.

## 4. NOT in this audit

- New AI features (better speakers, smarter crops) — reliability and
  flow first.
- Posting/outbox/users/gpu surfaces — justified, untouched.
- The M5c snap chain itself (sentence/silence/shot snapping) — only
  the duration VALIDATION step changes.