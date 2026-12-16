# Card — sources vault + manual studio clipping (2026-12-16)

Status: **PLANNED → QUEUED** — Phase SX in `docs/spec/loop-plan-2026-12-12.md`.
Origin: user product review 2026-12-16 (post-UX-pass). User direction, verbatim
gist: "I download a video and it lands in a place where we can see all the
source clips … once we have our sources in one cohesive place, we can start
making clips from that source … an extension of the studio … from that
original source we should be able to make clips by hand, but the autoclipping
is still a good feature." Design bar: the STANDING DESIGN DIRECTIVE (studio
glass paradigm, S0 primitives, ban-guard clean, dark default, CDP
acceptance). Every lane: red-first pins, spec-first verdicts where a decision
is needed, web gates (ruff/ban-guard/tsc/build), CDP, pre-landing-review,
self-merge under the standing GO.

## 0. User decisions locked in (2026-12-16)

- **Clean slate**: the user deleted ALL projects/jobs/sources (verified: DB
  0/0/0, jobs dir + sources dir empty). NO backfill lane — the vault starts
  empty. (Side effect recorded: UR-6 worksheet, S6a eval, bench proofs and
  MQ census targeted the deleted jobs — those evals re-run on fresh sources
  after the rebuild.)
- **Import depth = file + probe only** ("We can keep probe only so heavy
  lifting is only when a project starts"). No proxy/audio/energy at import;
  one cheap ffmpeg thumbnail frame at import is allowed (it is the grid's
  face; best-effort, warn-and-skip).
- **Hookline (`hook_overlay`) removal is IN** (SX-6): generation stops; the
  invisible M5 **hook scoring axis STAYS** (it steers selection, never
  renders) — user was shown this distinction and did not object.
- **The greyed-out volume icon** on the source player = Chrome greys native
  volume when the video element has no audio stream (proxy is video-only by
  M1 design; companion `<audio>` rides separately) — likely root of the
  "no audio" report. SX-5 replaces native controls, does not touch M1.
- **Discover stage is NOT in scope and NOT a dependency**: manual clipping
  bypasses it entirely; S6a stays eval-gated as-is.

## 1. Lanes (order = dependency order)

### SX-1 — The sources vault (backend + Sources page)
- NEW `sources` DB table (migration v10): id, path (under the sources root),
  title, size_bytes, duration_s (probe), thumbnail (best-effort), origin
  (`upload` | `url`), imported_at. Jobs gain a nullable `source_id` link.
- Import paths land files in the VAULT (sources root), not per-job:
  - URL: existing yt-dlp path (M11) refactored to "download → vault → done"
    (NO auto job/run — today's `download` auto-queues a job; that coupling
    dies here per user direction).
  - File: existing S3U upload staging refactored to "stage → vault → done".
- M1 ingest is UNCHANGED as a stage: it starts running when a PROJECT starts
  (SX-2), reading from the vault file.
- NEW **Sources** sidebar nav item (Create group, above My Projects) →
  `#/sources`: S0 glass grid of source cards (thumbnail, title, duration,
  size, origin chip, date), search, per-card actions live in SX-2. Quiet
  empty state ("Import your first video") + an Import affordance (URL pill +
  file drop, reusing the O1 intake primitives) ON this page and on Home.
- Additive mirrors only where the SPA needs them (JSON, `{"error"}`
  discipline); classic POST wrappers deleted-or-thin per the retirement
  precedent. Deletion of a source = SX-4's delete machinery.

### SX-2 — Start projects from sources
- Source card actions: **Auto-clip** (recipe pills via the existing
  `parse_job_knobs` — ONE copy) → creates a job bound to the source →
  normal M1→M12 pipeline → lands in My Projects/studio. **Make clips by
  hand** → opens the studio in manual mode (SX-3 surface) for that source's
  job.
- My Projects rows gain "new project from this source" (same endpoint).
- Guardrails: source must exist on disk (missing → honest 404 row, never a
  phantom), one job per submit, worker/task locks per the existing intake
  discipline, duplicate-submit honesty (TaskAlreadyQueued → 200).
- Envelope/DB honesty: job rows surface their `source_id`; the studio head
  links back to the source card.

### SX-3 — Studio manual clipping
- Studio SOURCE stage gains a **manual mode** toggle: drag a range on the
  source timeline (reuse shot-marker/region track primitives) → "Create
  clip" → the EXISTING V0 core `qc_actions.create_clip_from_window`
  (window IS the selection, forced provenance, 30–180 s gate, lockstep
  writes — ALL unchanged) → the new clip appears in the studio flow
  (candidates/registry rail) and proceeds through reframe/captions/export
  like any clip.
- **Auto-clip stays a first-class button** in the same stage (user: "the
  autoclipping is still a good feature").
- Multi-range: each drag = one clip (v1); a "queue" of ranges before commit
  is roadmap, NOT this lane.
- Manual mode never requires a run: no scoring, no Discover, no LLM — pure
  hands-on clipping. Metadata for manual clips = the existing fallback
  channel (post-SX-6, hookless).

### SX-4 — Premium delete + bulk select
- **Asset Library**: row checkboxes + select-all + "Delete selected"
  (removes the DERIVATIVE files — clip finals/thumbs/captions/proxies —
  with a confirm dialog stating counts). Semantics: deleting an asset NEVER
  deletes the source (that's a separate explicit action on the Sources page).
- **My Projects**: multi-select + select-all + delete (existing delete-job
  machinery, batched).
- **Delete notifications (the user screenshot complaint)**: ONE confirm
  dialog → progress in the Activity dock (existing task channel) → ONE
  summary toast ("7 projects deleted" / "12 assets deleted"), zero per-item
  toasts, zero raw strings (UX-1 human-copy layer applies).

### SX-5 — Source player: custom glass control bar (audio honesty)
- Replace the SOURCE-stage player's NATIVE controls with a minimal custom
  control bar (play/pause, scrub, time, volume) built on S0 glass
  vocabulary, AWARE of the companion `<audio>` (UX-2 state law: the volume
  control reflects the companion track, never the greyed-out video-stream
  icon). The clip/stage players that carry native audio KEEP native
  controls (no regression surface).
- UX-2's audio-state chip and D-T2A-1 sync law stay; the bar consumes the
  same truth. M1 stays `-an`. Keyboard accessible; 390px clean.

### SX-6 — Hookline removal (metadata)
- `prompts.py` METADATA schema: `hook_overlay` field REMOVED (prompt text +
  JSON schema + examples). NOTE: this touches the prompt the MQ card froze —
  recorded here as a USER-DIRECTED amendment (2026-12-16) superseding the
  freeze for THIS field only; Tier B G3–G5 eval discipline otherwise intact.
- `metadata.py` fallback: stops generating hooks (`_hook_body` path retires;
  `hook_overlay` stops being populated). Models keep the field OPTIONAL /
  legacy-tolerant (old plans parse; readers never break) — additive-removal
  pattern, schema_version rules per the M9/Q4 precedent.
- UI envelope (`uimutate.py`): `hook_overlay` stops shipping. Captions
  legacy ASS reader stays tolerant (already is, M7i-1).

## 2. NOT in this card
- Discover/S6a (eval-gated, user-supervised), UR-5 (torch approval), MQ Tier
  B, GPU-window items (OPS-RUNBOOK §10), TikTok/IG credentials.
- Re-labeling/re-eval of UR-6: needs NEW sources first (post-SX), then a
  fresh worksheet — separate session, not loop work.

## 3. Lane outcomes (the loop appends)
_(pending)_
