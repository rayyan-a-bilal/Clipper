# Card — sources vault + manual studio clipping (2026-12-16)

Status: **COMPLETE** — SX-1…SX-6 ALL SHIPPED 2026-12-16 (sessions
43–50). Ledger lines in `docs/spec/loop-plan-2026-12-12.md`; SX-6 lane
verdicts D-SX6-1…7 in §0.6 below.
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

## 0.1 SX-1 lane decisions (D-SX1-1…9, recorded 2026-12-16 BEFORE code)

- **D-SX1-1 — The vault IS `cfg.sources.dir`** (the sources root; the card's
  own words). No new storage root, no new config knob. Files keep
  server-derived names (`upload_<uuid>.<ext>` / yt-dlp's own template) —
  the D1 name discipline; the `sources.path` column holds the absolute
  path. The `/media` route already serves anything under the data root,
  so vault files + thumbnails need NO new media surface.
- **D-SX1-2 — New task kinds `source_import` / `source_upload`; the JOB
  intake stays EXACTLY as-is in this lane.** The "download auto-queues a
  job" coupling dies for the VAULT path only (a vault import never
  creates a job/run). `/api/ui/jobs/new` + `/api/ui/jobs/upload`
  (NewJobForm) keep behaving identically until SX-2 redefines project
  creation from sources — no silent contract flip.
- **D-SX1-3 — Probe is HARD, thumbnail is BEST-EFFORT.** A file that
  cannot be probed is not a usable source: the import task FAILS with a
  concrete message (upload: the staged file is removed — never a phantom
  vault row). `duration_s` comes from the media adapter probe. The
  thumbnail is one cheap ffmpeg frame (`grab_video_thumbnail`, 480px
  wide, ~1 s in); ANY failure warns and the row ships
  `thumbnail: null` (grid shows a placeholder — zero-is-valid).
  Titles: url origin = downloader's `DownloadedSource.title` (yt-dlp
  metadata) with a URL fallback; upload origin = the user's filename
  HINT as display data only (it never touches the filesystem).
- **D-SX1-4 — Thumbnails live at `<sources_dir>/thumbs/<source_id>.jpg`,**
  served through the EXISTING `/media` route (`/media/sources/thumbs/…`
  in prod). The API derives `thumbnail_url` by relativising against the
  data root; a thumbnail outside the root (exotic config) ships null.
- **D-SX1-5 — Migration v10, additive only:** `sources` table (id, path,
  title, size_bytes, duration_s, thumbnail, origin, imported_at — the
  card's exact column list; no `url` column in v1) + nullable
  `jobs.source_id` (SX-2 consumes it). Migrations v1–v9 never edited.
- **D-SX1-6 — `GET /api/ui/sources` is the ONE new read endpoint** (in
  uispa.py, siblings with assets/tasks): rows carry `exists` (per-row
  stat — the honest missing-file signal the grid shows in amber and
  SX-2's guardrails will enforce) + `thumbnail_url` (nullable) +
  `filename`. Search is CLIENT-side (D-D3-3 precedent). No new params.
- **D-SX1-7 — ONE shared `SourceImportPanel` component** (URL pill +
  file picker + drag-drop, O1 primitives: PillInput / glass-ctl /
  GlassPanel) mounted on BOTH the Sources page and Home. After submit
  it watches its task (O2 watcher discipline, 2.5 s) and refetches the
  grid on `done`; failed/cancelled toasts honestly. Home keeps the
  NewJobForm untouched — the vault panel is additive beside it.
- **D-SX1-8 — Lock discipline:** URL downloads run on the supervisor
  thread under the EXISTING `worker.lock` (queue runner waits, service
  acquires — the M11 lane's own pattern). Upload finalize (probe +
  thumbnail + DB insert) is light: NO worker lock (ingest does not run;
  nothing GPU/footage-heavy). The spool copy code is extracted from
  `uploads.submit_upload` into ONE reusable half — the lanes cannot
  drift (allowlist + size cap + server-derived name + cleanup-on-fail).
- **D-SX1-9 — No dedupe and no delete in v1.** A repeated import
  creates a second vault row (honest; dedupe is roadmap). Source
  DELETION belongs to SX-4's delete machinery — SX-1 ships no delete
  surface at all.

## 0.2 SX-2 lane decisions (D-SX2-1…8, recorded 2026-12-16 BEFORE code)

- **D-SX2-1 — ONE service half: `vault.start_project_from_source(cfg,
  source_id, *, client, niche, mode, captions, format, media=None) ->
  job_id`.** Validation order is honest-and-early: unknown source row →
  typed `SourceValidationError`; row exists but the file is gone →
  typed `SourceValidationError` (never a phantom job). The ingest itself
  REUSES `sources.upload_and_ingest` — the ONE existing
  "file already on disk → worker.lock → `_ingest_body`" half (the
  vault-lane error texts are unreachable because existence is checked
  first with source-specific messages; no second copy of the lock/
  ingest discipline). After the job id lands, ONE new additive db
  helper `set_job_source(job_id, source_id)` writes the v10 link. The
  M1 content-hash dedupe is honoured as-is: starting a project from a
  source whose footage already backs a ready project REUSES that job
  (existing M1 semantics — recorded, not re-litigated) and still
  (re)binds `source_id`.
- **D-SX2-2 — New task kind `source_job`** (naming siblings:
  `source_import`/`source_upload`). Runner `_run_source_job` waits for
  `worker.lock` (Q6 discipline — the service acquires it inside), calls
  the service, then `db.set_task_job(task_id, job_id)` — the O2 handoff
  (the SPA watcher navigates to the studio the moment the job lands,
  same as both intake kinds).
- **D-SX2-3 — Mirror `POST /api/ui/sources/{source_id}/job`** (JSON,
  in `web/vault.py`). Knobs parse through the ONE existing
  `sources.parse_job_knobs` copy (no new knob vocabulary). Submit-time
  honesty: unknown source id → 404 `{"error": …}`; file gone → 422
  (typed `SourceValidationError`, app-wide JSON dispatch). Success =
  `{"ok": true, "task": <id>, "message": …}` (O0 shape).
- **D-SX2-4 — Duplicate-submit honesty via queue dedupe.** A queued
  `source_job` task for the SAME source short-circuits the mirror to
  200 with the EXISTING task id + an "already queued" message (the G4
  pattern — the watcher keeps working on the original task). Implemented
  as ONE new db helper `queued_task_by_payload(kind, key, value)` using
  SQLite `json_extract` (verified available) — no payload LIKE hacks.
  "One job per submit" holds by construction: one submit = one task =
  one `run_ingest` call.
- **D-SX2-5 — Envelope honesty is additive.** `GET /api/ui/jobs` rows
  gain `source_id` (added to the EXISTING single-pass SELECT — zero new
  queries); the studio envelope's `job` already carries `source_id`
  (it is `SELECT *` via `_job_or_404` — pinned, no change). TS `UiJob`
  gains `source_id?: string | null` (optional — stale server degrades
  to no link, never a blank page).
- **D-SX2-6 — Studio head links back to the source** via a sanctioned
  `#/sources?source=<id>` deep link (the F1 `?filter=` precedent):
  App routes the `#/sources?…` query form to SourcesPage; SourcesPage
  seeds a single-source focus from `?source=` — unknown/missing param
  → the full grid (a bad param never hides sources); a "show all"
  control clears the focus.
- **D-SX2-7 — Source-card actions live in ONE component**
  (`SourceProjectActions`): a recipe select over the LIVE entries of
  `lib/recipes.ts` (coming recipes never appear — they carry zero knobs;
  O1 honesty rule) + **Auto-clip** (submits the selected recipe's knobs
  merged over server defaults) + **Make clips by hand** (submits the
  SAME endpoint with `mode=quick` — the manual path never needs the LLM,
  the SX-3 law — and hands off identically). Both watch the task (O2
  discipline, 2.5 s): `job_id` on the row → navigate to
  `#/job/<id>/studio`; failed/cancelled → honest toast. `exists=false`
  DISABLES both actions (the amber badge is already the truth; a submit
  would only fail). The in-stage manual drag controls themselves are
  SX-3 — this lane ships the ENTRY (job + studio handoff); the button
  copy does not claim controls that do not exist yet.
- **D-SX2-8 — Projects rows: "new project from this source" through
  the SAME endpoint.** `UiJob.source_id` present → the list row AND the
  grid card gain one compact trigger that calls the SAME shared hook
  (`useSourceProject` — ONE copy of submit + watcher + navigate, exported
  beside the component) with default knobs (smart/tiktok/captions). The
  recipe choice stays on the source card — the row action is the fast
  path, not a second knob surface. JobRow/ProjectCard stay dumb: they
  receive an optional callback prop (no endpoint knowledge inside).

## 0.3 SX-3 lane decisions (D-SX3-1…6, recorded 2026-12-16 BEFORE code)

- **D-SX3-1 — Manual mode is a TOGGLE on the studio SOURCE stage**, off by
  default; off = the timeline behaves EXACTLY as today (every existing
  S2/UX-3 interaction and pin untouched — fenced). The toggle is a
  glass-ctl button (`aria-pressed`, Scissors icon, "Manual clip") in the
  source-stage header beside the Auto-clip action (D-SX3-6). It is
  disabled with an honest title when the source duration is unknown
  (nothing to drag against — zero-is-valid).
- **D-SX3-2 — The draft range is a pointer drag on the EXISTING source
  timeline track** (manual mode only). Pointer capture on the track;
  pressing an existing clip-region control still selects/seeks (its own
  click contract survives); a second drag REPLACES the draft (card v1:
  each drag = one clip — a range queue is roadmap). A drag shorter than
  `MIN_DRAG_S = 0.5` counts as a click and CLEARS the draft (no
  accidental micro-clips). The draft renders as an accent rect with a
  live readout `start – end (dur)`; both edges are `role="slider"`
  handles (Arrow±/±1 s, clamp to `[0, span]`) so the control is
  keyboard-operable (the ManualCropPanel slider precedent). All geometry
  lives in NEW pure JSX-free `lib/manualclip.ts` (node-runnable, the
  G5/UX-1 pattern): `clampWindow` / `pctToSec` / `secToPct` /
  `nudgeEdge` / `windowVerdict` + the frozen gate constants — pins run
  the REAL TS through node and compare the constants against
  `cuts.MIN_CLIP_S`/`cuts.MAX_CLIP_S` (drift fails the suite).
- **D-SX3-3 — Commit rides the EXISTING V0 mirror ONLY:**
  `POST /api/ui/jobs/{id}/clip-from-window` with `{"start", "end"}`
  (reason omitted → the server's own "manual window pick" default —
  provenance vocabulary is not re-minted). ZERO backend change in this
  lane (pinned by fence: the SPA adds no endpoint literal that does not
  already exist server-side). Success → envelope reload (the new clip
  appears in the rail/regions/list — the normal studio flow) + the
  VERBATIM server message through the toast (UX-1 layer) + the draft
  clears. Failure (422/409) → verbatim toast, the draft SURVIVES (the
  user retries their pick, never re-draws).
- **D-SX3-4 — The 30–180 s gate is surfaced honestly client-side; the
  server stays the sole authority.** Create clip is DISABLED outside
  `MIN_CLIP_S..MAX_CLIP_S` (inclusive) with a concrete note (the trim
  precedent: mirror the floor client-side, never lie); the strict
  D-V0-2 server gate is unchanged and remains the final word (its
  verbatim errors ride the toast path — CDP-probed).
- **D-SX3-5 — Readiness = the TRANSCRIBE stage, not a full run.** The
  V0 core reads `sentences.json` (the window transcript feeds the
  deterministic fallback metadata — MQ-2 shape), so manual mode gates
  on the envelope's `stages` row `transcribe.done`: not done → an
  honest note ("manual clipping needs the transcript — Auto-clip or
  RUN runs the pipeline") + Create disabled; dragging still previews.
  No scoring, no Discover, no LLM anywhere in the manual path (card
  law — the V0 core already guarantees it; this lane adds zero backend
  surface). After SX-6 the metadata channel is hookless automatically
  (fallback is the ONE copy).
- **D-SX3-6 — Auto-clip stays a FIRST-CLASS button in the same stage.**
  The source-stage action row carries Auto-clip with the job-page's own
  state semantics via the EXISTING G3 mirrors: `queued` →
  `POST /api/ui/jobs/{id}/run`; `failed` → `/rerun` (retry semantics);
  `running` → disabled "running…"; `awaiting_qc`/`done` → the button is
  absent (the auto pass already produced clips — zero-is-valid, nothing
  to re-litigate). Double-submit is safe by construction (RunQueue
  raises `RunBusy` → 409 verbatim toast). PLUS: while the job is
  `queued`/`running` the studio page QUIET-POLLS the studio envelope
  (2.5 s, wake-on-visible — dock discipline) so stages/clips appear
  without a manual reload; the poll stops at terminal states
  (quiet-when-idle). This also fixes the SX-2 handoff dead-end
  (a just-ingested QUEUED job now shows live state in the studio).

## 0.4 SX-4 lane decisions (D-SX4-1…8, recorded 2026-12-16 BEFORE code)

- **D-SX4-1 — ONE durable task per bulk selection, on the EXISTING task
  channel.** New task kind `bulk_delete` (runner `_run_bulk_delete` in
  `web/queue.py`, service half in NEW pure-core module
  `clipper/bulkdelete.py`); payload `{"target": "projects"|"assets",
  "ids": [...]}`. The supervisor loops item-by-item reusing the EXISTING
  deletion semantics ONE-for-ONE (projects → `qc_edits.delete_job`;
  assets → `qc_edits.delete_clip` / proxy-file unlink / orphan
  thumbnail-caption unlink — zero second copies). Per-item progress
  `k/N` rides `update_task_progress` (a failing progress write never
  sinks the work — the download-lane precedent); the runner returns
  `{"deleted": n, "failed": m, "errors": [verbatim, …]}` and a SMALL
  `_execute` extension writes the human summary ("7 projects deleted ·
  2 failed") into the task's `progress` and joins per-item errors into
  the task's `error` — the dock row then carries the verbatim detail.
  Status: `done` when ≥1 item deleted (errors ride the `error` field),
  `failed` when nothing could be deleted.
- **D-SX4-2 — Asset-library resolution semantics (the card's fence kept).**
  `clip:*` → the WHOLE clip via `qc_edits.delete_clip` (row + artifact
  dir purge covers its final/thumbnail/captions — selecting a clip and
  its thumbnail together deletes it ONCE, counted per selected asset);
  `thumbnail:*`/`caption:*` of a clip that is NOT otherwise selected →
  that ONE file unlinked (the rest of the clip survives);
  `proxy:*` → `proxy.mp4` unlinked, the `jobs` row untouched (the proxy
  is a derivative; re-run regenerates it); `source:*` → REFUSED
  ("sources are deleted from the Sources page" — D-SX1-9's fence:
  the card §SX-4 law "deleting an asset NEVER deletes the source";
  client disables the checkbox, server refuses as a per-item error line).
  Unknown/malformed ids → verbatim per-item error rows (bulk semantics:
  a bad id never sinks the selection). Single-file unlinks run under
  ONE `worker.lock` acquisition; `delete_clip` keeps self-locking per
  call (flock is not re-entrant — no nesting).
- **D-SX4-3 — THREE new mirrors, ONE parse copy, zero migrations.**
  `POST /api/ui/jobs/bulk-delete` + `POST /api/ui/assets/bulk-delete`
  (NEW lane file `web/bulkdelete.py` — the ONE `{"ids": […]}` body
  parse: non-empty list of strings, dedupe-preserving-order, cap 500 →
  422 zero-write) + `POST /api/ui/sources/{id}/delete` (in `vault.py` —
  its lane). Bulk answers `{"ok": true, "task": <id>}` (O0 grammar);
  the task watcher (existing `/api/ui/tasks`) is the ONLY progress
  channel — no new poll endpoint. No new DB table/column (schema stays
  v10).
- **D-SX4-4 — Source deletion (Sources page) = explicit per-card action
  with a reference guard.** `vault.delete_source(cfg, source_id)`: the
  ONE service half — unknown row → typed not-found (404); ANY job with
  `jobs.source_id = <id>` → typed refusal (409 verbatim: "N project(s)
  still use this source — delete those project(s) first"); otherwise
  unlink the file (missing_ok — a dangling row whose file a project
  delete already purged deletes cleanly) + the thumbnail + the row.
  No task, no worker lock (row + small-file ops; the guard makes it
  safe against the M1 content-hash dedupe). The confirm text names the
  truth: projects already started from the source KEEP their clips.
- **D-SX4-5 — Bulk UX grammar: select mode + ONE confirm + dock + ONE
  summary toast.** Both pages gain a "Select" toggle → checkboxes on
  cards/rows (additive optional props on `JobRow`/`ProjectCard` —
  absent = byte-identical, fence-pinned), a shared `BulkDeleteBar`
  (count · select-all-shown · "Delete selected (N)" danger-ghost ·
  cancel; disabled at zero). Select-all operates on the VISIBLE
  (filtered) set only — honest label. ONE `window.confirm` stating the
  count (+ asset composition breakdown via pure `lib/bulk.ts`);
  submit → task → the page watches THAT task (2.5 s, O2 discipline,
  only while queued/running) → on settle: ONE toast from the task's own
  summary ("7 projects deleted" / "5 deleted · 2 failed"), ONE dock
  inbox note, refetch, selection clears. ZERO per-item toasts (pinned);
  per-item verbatim errors live in the dock row's error text (UX-1
  human-copy discipline — the summaries are already human sentences).
  The existing per-row single delete stays EXACTLY as-is.
- **D-SX4-6 — Pure frontend half `lib/bulk.ts`.** Selection toggles +
  select-all + `describeAssets(ids, byId)` composition breakdown for
  the confirm — pinned over the REAL TS through node (the manualclip
  precedent), not source-text regexes alone.
- **D-SX4-7 — Discovered interaction, RECORDED not changed:**
  `qc_edits.delete_job` purges a source file when `jobs.source_path`
  points under the sources root (existing 2026-12-08 semantics — and a
  vault-started project's `source_path` IS the vault file, M1 does not
  copy). Bulk project delete therefore keeps the EXISTING semantics
  ONE-for-ONE (D-SX4-1), and a vault row whose file a project delete
  purged renders the honest "file missing" badge on the Sources page —
  where D-SX4-4's explicit delete (missing_ok) cleans it up. Changing
  delete_job's purge is out of scope (fenced behavior, its own card).
- **D-SX4-8 — Nothing else moves.** No envelope changes (assets/sources/
  jobs envelopes byte-identical — pinned), no new endpoint families
  beyond the three mirrors, the studio/SX-2/SX-3 surfaces untouched.

## 0.5 SX-5 lane decisions (D-SX5-1…6, recorded 2026-12-16 BEFORE code)

- **D-SX5-1 — ONE component, ONE consumer.** The bar is
  `components/SourceControls.tsx`, mounted by `StudioPage` ONLY (the source
  stage's player). `VideoPreview` gains TWO additive props —
  `nativeControls?: boolean` (default `true` → the `controls` attribute
  stays byte-identical) and `onAudioRef` (companion-audio element report,
  the `onMediaRef`/D-UX3-5 pattern: effect-after-DOM, null on unmount).
  Every other consumer (R3 editor, CaptionsStage, ManualCropPanel,
  SubjectPickPanel, ExportStage, TrackingBoundary, StudioAmbient) passes
  NEITHER → native controls + behaviour byte-identical, fenced by pins.
  The card's "clip/stage players KEEP native controls" clause = D-SX5-1
  by construction (only the source stage opts out).
- **D-SX5-2 — truth-channel law (the card's core clause).** Playback
  (play/pause/scrub) acts on the VIDEO element ONLY; the companion
  `<audio>` follows via the UNTOUCHED D-T2A-1 sync glue (snap on
  play/seeked — the sync law owns the rest, zero new audio-glue code).
  The VOLUME control reads and writes the companion AUDIO element ONLY —
  the proxy carries NO audio track (M1 `-an`), so the video element's
  volume/muted are the greyed-out native-stream icon the card forbids.
  The audio element is reached through the additive `onAudioRef` report,
  never by DOM query.
- **D-SX5-3 — duration truth + zero-is-valid.** The scrub's bound is the
  envelope `duration_s` (probe.json truth) with an element-`durationchange`
  fallback when the envelope is null. Unknown duration → the scrub is
  DISABLED with an honest title (the S2 "unknown length" vocabulary), the
  time readout keeps its placeholder. No fabricated duration, ever.
- **D-SX5-4 — pure arithmetic in `lib/playerctl.ts` (ONE copy).** Seek
  clamp (`clampSeek`: finite, `[0, duration]`; null duration or NaN →
  null = never seek) and the volume vocabulary (`volumeFromEl`: muted≡0
  read; `volumeToEl`: slider-to-0 mutes, dragging back up unmutes) are
  pure, JSX-free, pinned over the REAL TS through node (the manualclip/
  bulk.ts precedent). The component owns DOM listeners/state only.
- **D-SX5-5 — additive UI, ZERO backend change.** The server wire is
  byte-identical (the studio envelope already ships `audio_url`,
  `duration_s`, `has_proxy`); the bar fetches NOTHING (no new fetch
  family). The UX-2 audio-state chip and its `AUDIO_STATE_VIEW` copy stay
  as-is — the bar consumes the same element truths, it does NOT replace
  the chip's honesty layer.
- **D-SX5-6 — glass vocabulary + a11y.** Buttons/ranges use the existing
  `.glass-ctl` state classes + token text colors (no new CSS primitives —
  ban-guard safe); keyboard accessible by construction (native `button` +
  `input[type=range]`; arrow keys scrub/volume natively; `aria-label` on
  every control); 390px: the bar wraps (scrub takes its own row below
  `sm`), no horizontal overflow (S2d law).

## 0.6 SX-6 lane decisions (D-SX6-1…7, recorded 2026-12-16 BEFORE code)

The §SX-6 sketch is the scope; these verdicts freeze the HOW. The MQ
freeze amendment authority = card §0 (user-directed 2026-12-16, recorded
there) — it supersedes the MQ Tier-A freeze for the `hook_overlay` FIELD
only; every other METADATA_SYSTEM field and the whole Tier B G3–G5
discipline stay frozen.

- **D-SX6-1 — additive-removal pattern on BOTH models.** `ClipMetadata.
  hook_overlay` and `ClipPlan.hook_overlay` become OPTIONAL
  (`str | None = None`) — the field STAYS on the models (legacy rows and
  legacy LLM responses keep parsing byte-identically; readers never
  break; `ClipPlansArtifact.schema_version` stays 1, m9/Q4 precedent).
  New metadata (LLM or fallback) simply never populates it → `None`
  (zero-is-valid). No field is renamed or removed; no migration.
- **D-SX6-2 — `prompts.METADATA_SYSTEM`: the field is GONE from the
  prompt.** The `hook_overlay` field bullet, its mention in the output
  schema example, and the "title or hook" hard-rule wording are removed
  (title/description/hashtags wording byte-unchanged). `SCORING_SYSTEM`
  is BYTE-UNTOUCHED (pinned) — the M5 hook SCORING axis stays (card §0:
  it steers selection, never renders).
- **D-SX6-3 — `metadata.py`: generation stops, legacy validation stays
  tolerant.** `_hook_body` + `FALLBACK_HOOK_WORDS` RETIRE; the fallback
  returns metadata with `hook_overlay=None` on every path (normal,
  degenerate, hostile). `validate_metadata` keeps the hook limit checks
  but ONLY for responses that still CARRY a hook (`_check_hook` runs
  when `hook_overlay is not None`) — a legacy/hallucinated hook is still
  held to the 6-word/40-char contract; an absent one is fine.
  `HOOK_MAX_WORDS`/`HOOK_MAX_CHARS` stay as the legacy-enforcement
  constants.
- **D-SX6-4 — the editor envelope STOPS shipping it.** `uimutate.py`
  drops `"hook_overlay"` from the `GET /api/ui/clips/{id}/editor` clip
  payload; the `api.ts` type field is removed (zero frontend consumers —
  source-pinned). No other envelope changes; the studio/jobs wire stays
  byte-identical elsewhere.
- **D-SX6-5 — data channels stay legacy-tolerant (zero-is-valid).** The
  producers (`stages/select.py`, `qc_actions` force/window paths) keep
  copying `meta.hook_overlay` through to the plan (None for new metadata,
  the string for legacy); the m10 export `metadata.json` and the m9-6
  regen keep the key — `null` on hookless plans is honest data, never a
  broken reader. NO writer changes beyond what the model default does.
- **D-SX6-6 — the scoring/selection hook axis is FENCED, not touched.**
  `scoring.py` (`W_HOOK`, `weighted_score`), `selection.py` gates,
  `ScoredClip.hook`, `candidates.hook_score`, the JobSettingsPanel gate
  UI: byte-unchanged, pinned. "Hookline removal" = the METADATA field
  only.
- **D-SX6-7 — out of scope, untouched:** the CaptionsStage `hook_enabled`
  knob + `cfg.clips.hook_overlay_duration` (M7i-1 already retired their
  consumption — this card is the METADATA hookline only); the legacy ASS
  reader stays tolerant (already is); `prompts.SCORING_SYSTEM` (D-SX6-2).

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
**SHIPPED 2026-12-16 (session 48, branch `sources-vault-sx4-2026-12-16`,
commits `1d2cff4` verdicts → `5d4d524` feat → `7d7d025` review/CDP
fixes).** Lane verdicts D-SX4-1…8 in §0.4 (spec-first). Suite **2519/1**,
ruff + ban-guard + tsc + build clean; 32 red-first pins
(`tests/test_bulk_delete_sx4_2026_12_16.py`, node over the REAL TS);
review 0 hard / 1 spec-missing FIXED in-lane (the asset confirm now
consumes `describeAssets` — dead-copy + D-SX4-5 miss); **CDP 26/26 +
390px 3/3** on a seeded throwaway server (:8795) — full evidence in the
loop-plan ledger line. Highlights:
- NEW pure-ish `clipper/bulkdelete.py` (`resolve_asset_ids` PURE +
  `run_bulk_delete`); ONE durable `bulk_delete` task per selection on the
  EXISTING task channel; unlinks share ONE worker lock; `delete_clip`
  self-locks per call (never nested); `source:*` refused per-item
  verbatim; summary → `progress`, verbatims → `error`.
- THREE mirrors, ONE parse copy, zero migrations: `/api/ui/jobs/bulk-delete`,
  `/api/ui/assets/bulk-delete` (NEW `web/bulkdelete.py`) +
  `/api/ui/sources/{id}/delete` (sync light service + 404/409 guard via
  `db.jobs_using_source`).
- SPA: Select mode + shared `BulkDeleteBar` on Projects + Assets
  (additive JobRow props — default render byte-identical); source rows
  fenced out with DISABLED checkboxes pointing at the Sources page;
  explicit per-card `source-delete` on SourcesPage (the v1 "no delete
  surface" note retired); ONE confirm (assets carry the
  `describeAssets` composition breakdown) → 2.5 s watch → ONE summary
  toast + ONE dock note, zero per-item toasts.
- **CDP-caught fix (F4 precedent):** the project-card footer
  (QC link + SX-2 "New project" + action cluster) overflowed 390px by
  45px — PRE-EXISTING SX-2-era code, fixed in-lane with `flex-wrap` +
  pin (S2d law; a lane's own acceptance probe owns what it finds).
- Harness lesson (new face): summary-toast probes need a POSITIVE-count
  regex and task-count assertions need DELTAS — the dock legitimately
  keeps earlier task summaries ("0 assets deleted · 1 failed") on screen.
- ~~Asset Library~~ **done**; ~~My Projects~~ **done**; ~~Delete
  notifications~~ **done**.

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

**SX-6 STATUS: SHIPPED 2026-12-16 (session 50, branch
`sources-vault-sx6-2026-12-16`, spec `12c304c` → pins `a8da726` → feat
`d564966`).** Implemented exactly per §0.6 D-SX6-1…7: both models carry
`hook_overlay: str | None = None` (additive-removal, `schema_version` 1);
`METADATA_SYSTEM` is hook-free (zero "hook" occurrences); fallback never
generates one (`_hook_body`/`FALLBACK_HOOK_WORDS` retired, `HOOK_MAX_*`
survive as legacy enforcement in `validate_metadata`); editor envelope +
`api.ts` drop the field; producers/m10 export/m9-6 regen copy through the
None (zero-is-valid); the M5 hook SCORING axis is fence-pinned untouched
(`W_HOOK`, gates, gate UI). 18 red-first pins
(`tests/test_hookline_sx6_2026_12_16.py`) + 2 legacy files re-aimed;
suite 2552/1, ruff + ban-guard + tsc + build clean (dist byte-identical —
type-only TS removal). Review 0 hard / 0 spec-missing. The MQ freeze
amendment is recorded in `docs/spec/metadata-quality.md` (field-scoped;
D-MQ2-4's hook-cut machinery retired with the field). **PHASE SX COMPLETE —
card DONE.**

## 2. NOT in this card
- Discover/S6a (eval-gated, user-supervised), UR-5 (torch approval), MQ Tier
  B, GPU-window items (OPS-RUNBOOK §10), TikTok/IG credentials.
- Re-labeling/re-eval of UR-6: needs NEW sources first (post-SX), then a
  fresh worksheet — separate session, not loop work.

## 3. Lane outcomes (the loop appends)

### SX-1 — SHIPPED 2026-12-16 (session 43, branch `sources-vault-sx1-2026-12-16`)

Spec-first verdicts **D-SX1-1…9** in §0.1 (commit `e9ddff5`), implementation
`bd4f2e6`. 23 red-first pins (`tests/test_sources_vault_sx1_2026_12_16.py`);
suite **2442/1**; ruff + ban-guard + tsc + build clean; **CDP 15/15** (real
ffmpeg media, real thumbnail, vanished-file honesty row, upload end-to-end
through the task watcher, refused extension refused, Home shares the panel,
390px clean, console clean). Deviations from the §SX-1 sketch, all recorded
as §0.1 verdicts: spool extracted as `uploads.spool_upload` (ONE copy,
D-SX1-8); probe-fail file cleanup lives in `vault._finalize` (the runner
doesn't know the landed path on failure); the Sources grid lives at
`#/sources` with the sidebar item in the Create group between Home and My
Projects. Prod note: migration v10 + the vault surface go live on the
user's next `clipwebrestart`.

**HARNESS LESSON (binding for future sources/paths lanes):** `Config.load_config()`
reads `config.yaml` as INIT KWARGS which override env vars — a throwaway
server started without a CWD-local `config.yaml` inherits the repo's PROD
yaml, and the first two CDP runs landed test files in
`/mnt/rai-storage/clips/sources` (cleaned up + verified the directory is
empty again; the throwaway harness at `/tmp/sx1-cdp/` now ships its own
`config.yaml` pinning `sources.dir`). Any harness that touches sources,
uploads, or storage paths MUST run from a CWD carrying a local `config.yaml`.

Pre-landing review (session 43, fixed point `839215a`): **Standards 0 hard /
2 judgements** (accepted: `import_staged_to_vault` initializes `Database(cfg)`
and `_finalize` initializes it again — a harmless duplicated init side effect
kept so `_finalize` stays independently safe for the URL lane; `assert row is
not None` in `_finalize` follows the established repo precedent in
`post_worker.py`/`layouts.py`). **Spec 0 missing / 0 creep** — every §SX-1
requirement shipped; the two deviations (spool extracted as ONE
`uploads.spool_upload` copy; probe-fail cleanup inside `vault._finalize`)
were recorded as D-SX1-8 verdicts BEFORE code; no dedupe/delete shipped
(D-SX1-9 fence pinned).

### SX-2 — SHIPPED 2026-12-16 (session 44, branch `sources-vault-sx2-2026-12-16`)

Spec-first decisions **D-SX2-1…8** in §0.2 (commit `81f8a1b`), implementation
`b625711` + nit fixes. 23 red-first pins
(`tests/test_sources_project_sx2_2026_12_16.py`); suite **2465/1**; ruff +
ban-guard + tsc + build clean; **CDP 16/16** on a seeded throwaway server
(:8762 — CWD-local config.yaml per the session-43 harness law; real mirror,
real task runner, real M1 ffmpeg ingest, real O2 watcher navigation).

What shipped: `vault.start_project_from_source` (ONE service half — typed
early validation, the existing `upload_and_ingest` lock/ingest copy, M1
dedupe honoured, additive `db.set_job_source` bind) + task kind
`source_job` (runner: worker-lock wait → service → `set_task_job`) + mirror
`POST /api/ui/sources/{id}/job` (ONE `parse_job_knobs` copy; 404 unknown /
422 gone file; duplicate-submit → 200 with the EXISTING queued task via
`db.queued_task_by_payload` — `json_extract` with an identifier allowlist) +
additive `source_id` on `GET /api/ui/jobs` (same SELECT) and the studio head
(`SELECT *` already carried it) + SPA: `SourceProjectActions` (recipe select
over LIVE recipes + **Auto-clip** + **Make clips by hand** = `mode=quick`,
O2 2.5 s watcher → studio, `exists=false` disables), `#/sources?source=<id>`
focus deep link (App/Sidebar route the query form; unknown id → full grid —
F1 precedent), studio head "from source" link, Projects rows/cards
"new project from this source" via the shared `useSourceProject` hook (ONE
copy; JobRow/ProjectCard stay dumb).

**Recorded refinement (D-SX2-7):** §SX-2's "Make clips by hand → opens the
studio in manual mode (SX-3 surface)" shipped as **a quick-mode project
whose studio opens** — the honest v1 (mode=quick IS the existing no-scoring
lane); the drag-range manual clipping mode itself is SX-3's surface and
rides the same quick projects. Review 0 hard / 3 judgements (2 cosmetic
fixed in-lane; accepted: the two trigger buttons repeat per-layout — the
hook is the ONE copy). Harness lessons: seed media NEEDS an audio stream
(real M1 refuses video-only honestly) and hash-only SPA navigation does not
remount (probe with `page.reload()`).

**Prod note:** the vault surface + this lane go live on the user's next
`clipwebrestart` (same as SX-1).

### SX-3 — SHIPPED 2026-12-16 (session 45, branch `sources-vault-sx3-2026-12-16`)

Spec-first decisions **D-SX3-1…6** in §0.3 (commit `4058da4`),
implementation `0f46294` + style `746ade3`. 14 red-first pins
(`tests/test_sources_manual_clip_sx3_2026_12_16.py` — node harness over the
REAL `lib/manualclip.ts` incl. the gate-parity pin against
`clipper.cuts.MIN_CLIP_S`/`MAX_CLIP_S`); suite **2479/1**; ruff + ban-guard +
tsc + build clean; **CDP 17/17** on a seeded throwaway server (:8793 —
CWD-local config.yaml per the session-43 law; drag/commit/nudge through the
REAL V0 mirror `clip-from-window`, clip row + `clip_plans.json` window
36.0–76.0 verified on disk, honest gate refusal at 12 s, 390px clean).

What shipped: pure `lib/manualclip.ts` (clampWindow/pctToSec/nudgeEdge/
windowVerdict; every gate law mirrored by a pin) + StudioPage SOURCE stage:
manual-mode toggle (`aria-pressed`, disabled honestly when the duration is
unknown), pointer-drag draft band with two `role="slider"` arrow-nudge edges
(±1 s, ≥30 s enforced BY CLAMPING per the R3 trim precedent + the server
D-V0-2 gate stays the sole authority), honest live readout `start – end
(dur)` + gate note + transcribe-readiness note (D-SX3-5 — dragging stays
usable, create disabled with the reason), Create → the EXISTING
`POST /api/ui/jobs/{id}/clip-from-window` `{start, end}` — **ZERO backend
change** (fenced by pin); success → envelope reload + clip lands on the
rail; failure → verbatim toast + draft survives. Auto-clip first-class
button on the existing G3 mirrors (`queued`→`/run`, `failed`→`/rerun`,
`running`→disabled) + the quiet 2.5 s wake-on-visible poll — also repairs
the SX-2 handoff dead-end (D-SX3-6).

Review 0 hard / 3 judgements (accepted: the gate-note copy has two shapes
per verdict — deliberate for honesty; the drag draft is component state, one
drag = one clip per D-SX3-2, a range queue is roadmap; the poll is
envelope-wide because it is the established job-page pattern). SX-3 closes
the card's loop lanes except SX-4 (premium delete/bulk), SX-5 (glass control
bar), SX-6 (hookline metadata — still user-supervised at the prompt level).
**Prod note:** manual clipping goes live on the user's next
`clipwebrestart` (same restart as SX-1/SX-2).

### Home URL pill: dedicated DOWNLOAD button — SHIPPED 2026-12-16 (direct
user session, branch `sources-vault-home-download`; first attempt
`ae18e31` REVERTED by `42bf2fe`)

User request (verbatim gist): a specific button **NEXT TO "Get clips"**
that just DOWNLOADS the video. The first attempt put a reveal button in
Home §1 — the user rejected the placement; the reveal button and the
panel `primaryAction`/`focusSignal` props were fully reverted. Final shape:
`NewJobForm`'s submit row gains a **Download** button
(`data-role="new-job-download"`) beside "Get clips" — it posts the SAME
URL-pill state to the EXISTING SX-1 mirror `POST /api/ui/sources/import`
(yt-dlp → vault, no job, no ingest), fires once (pill clears, toast
"Downloading to your vault"), disabled on an empty pill / selected file /
in-flight job. Frontend-only; zero backend change; upload affordance and
Sources page untouched (fence-pinned). 8 red-first pins
(`tests/test_sources_home_download_2026_12_16.py`, incl. a "rejected
placement is GONE" fence); suite green, ruff + ban-guard + tsc + build
clean; **CDP**: beside-Get-clips DOM proof, disabled-when-empty,
endpoint fires, real end-to-end leaves a live `source_import` task on
the server, exactly 2 toasts, no errors. Goes live on the next
`clipwebrestart`.

### SX-5 — SHIPPED 2026-12-16 (session 49, branch `sources-vault-sx5-2026-12-16`)

Spec-first verdicts **D-SX5-1…6** in §0.5 (commit `f278a17`), implementation
`0625209`. The SOURCE-stage player's native controls are REPLACED by
`components/SourceControls.tsx` (play/pause · `m:ss / m:ss` readout · seek
range · mute toggle + volume range; `data-role` hooked, glass-ctl vocab,
keyboard-accessible native controls, 390px wrap) mounted by StudioPage
ONLY. The audio-honesty law the card demanded: playback acts on the VIDEO
element (the untouched D-T2A-1 glue drags the companion `<audio>` —
CDP-proven live), while the VOLUME control reads/writes the companion
AUDIO element exclusively (the proxy has no audio track — the greyed
native-stream icon Chrome shows is never rendered or touched).
`VideoPreview` grew exactly TWO additive props — `nativeControls`
(default true = byte-identical for the R3 editor and every stage player,
pinned ×6 consumers) and `onAudioRef` (element report, the onMediaRef
pattern). Pure arithmetic in `lib/playerctl.ts` (ONE copy, node-pinned);
duration truth zero-is-valid (unknown → disabled scrub, honest title);
ZERO backend change (the bar fetches nothing; UX-2 chip stays). 15
red-first pins (`tests/test_sources_controls_sx5_2026_12_16.py`); suite
**2534/1**; ruff + ban-guard + tsc + build clean; review 0 hard / 0
spec-missing; **CDP 21/21** (:8813, real video-only proxy + sine audio +
probe.json — play → audio follows, scrub 5 s → both elements snapped,
volume 0.3/0 → audio element only + muted vocabulary, 390px clean,
console clean). Harness note: the ambient-video trap INVERTED — the
source player is now the video WITHOUT controls; the probe discriminates
by `!muted` on the proxy src. Prod: goes live on the user's next
`clipwebrestart` (same restart as SX-1/2/3/4).
