---
name: clipper-project
description: Project knowledge and operating rules for the clipper clipping pipeline at /home/rbilal/clipper. Use for any clipper task, milestone M0-M14 or later task cards, spec/docs work, stage scripts, dashboard ops, or debugging this project.
---

# Clipper project skill

## Standing rule (user directive 2026-12-12) — the session merges its own clean lane
The loop runs itself: one lane per fresh session (`/next-lane [card-slug]`; template
`.pi/prompts/next-lane.md` picks the NEXT lane named in `AGENTS.override.md`
§Current status, else the oldest unchecked card lane). **STANDING MERGE GO (user,
2026-12-12: "keep going and merging in main after each branch is clean"):** when a
lane is DONE — full suite + ruff (+ ban-guard/tsc/build for web) green, pre-landing-review
clean, docs sync committed — the session merges it itself: `git rebase main` if diverged
→ `git merge --ff-only <branch>` → `git push --no-verify origin main` (pre-push hook
blocks code pushes to main; the standing GO is the bypass authorization) + push the
branch too. Do NOT merge when: red tree, unfixed review findings, BLOCKED, or the user
withheld merge for that lane.

## Standing rule (user directive 2026-12-10) — docs sync every session
Every session that ships anything MUST end with: AGENTS.md progress entry + `docs/spec/milestones.md` pointer line + task-card lane statuses flipped + THIS skill and `clipper-ui` SKILL.md updated (status, new modules, long-lived facts) + committed. The mental model = these skills + AGENTS.md + card statuses; if they drift from repo reality, fresh sessions get sent the wrong way.

## When to use
Any task involving:
- the clipper repo (`/home/rbilal/clipper`)
- milestones M0–M14 or their sub-stages (e.g. M5a/M5b/M5C-0…M5C-2), or any card in `docs/spec/cards/` (quickclip, redesign, design-repass, perf — cards are the current working unit, not milestones)
- docs/spec files, contracts, prompts
- transcription, analysis, candidates, LLM scoring, selection, cuts, metadata/ClipPlans, face/layout, render, QC, posting
- debugging tests or `scripts/*_job.py` stage runners

## Project paths — do not invent paths
The project root is **`/home/rbilal/clipper`**. (It is NOT `/home/clipper` — that path does not exist.)

- Project root: `/home/rbilal/clipper`
- Docs root: `/home/rbilal/clipper/docs`
- Milestone/spec docs: `/home/rbilal/clipper/docs/spec/*.md` (milestones.md, m2.md, m3.md, m4.md, m5.md, m5c_status.md, m6.md, m7.md, m8.md, llm.md, contracts.md, scoring_prompt.md, pipeline.md)
- Source: `/home/rbilal/clipper/src/clipper` (contracts in `models/`, I/O in `adapters/`, stages in `stages/`). Web (M9f+M9g): `src/clipper/web/` — FastAPI app factory (`app.py::create_app(cfg, assets_dir=None)`), GET routes (`routes.py`) + POST mutation routes (`mutations.py` under `worker_lock`), Jinja2 templates (`templates/`), vendored static assets (`static/htmx.min.js` v1.9.12 + `app.css` + `mutations.js`) — served only via `clipper web [--host H] [--port P]` (flags, NOT positional; default `127.0.0.1:8000`, tunnel access, no auth) — mutation service layer in `src/clipper/qc_edits.py` (batch preview/apply + m9-13 one-step undo `QcUndoSnapshot`). Posting web (M10d): `src/clipper/web/posts.py` (sibling lane to `mutations.py`) — `GET /posts` (outbox table) + `GET /clips/{id}/posting` (eligibility/payload preview/dry-run default + typed-clip_id LIVE confirm) + HTMX POSTs `POST /clips/{id}/post`, `POST /posts/{id}/retry`, `POST /posts/{id}/cancel` — all DELEGATE to `post_worker` (`enqueue`/`process_due`/`retry_post`/`cancel_post` on `data/run/post.lock`, NEVER `worker.lock`); dry-run is the DEFAULT; errors redacted via `posts.redact()` + M10b adapter layer; `PostWorkerError` → 409 (lock held, holder PID best-effort) / 404 / 422 via registered exception handler; success = `200 + HX-Redirect: /posts`, failure = `4xx + HX-Retarget: #flash`
- Stage runners: `/home/rbilal/clipper/scripts/`: `ingest_job.py`, `transcribe_job.py`, `analyze_job.py`, `candidates_job.py`, `score_job.py [--mock]`, `select_job.py [--no-llm|--mock]`, `layout_job.py [--clip --layout --score-threshold --cpu-faces]`, `render_job.py [--clip --cpu-render]`; MANUAL (GPU0 free + PI stopped): `bench_m6.py`, `bench_m7.py`, `faces_preflight.py`, `render_preflight.py`, `llm_preflight.py`; installers (manual, never in tests): `install_models.sh`, `install_fonts.sh`; eval runners (CPU, user-run): `discovery_eval.py`, `ur6_eval.py` (UR-6a — subject-track eval bar; `--dry-run`/`--pins`/`--clip`/`--stride` knobs). `scripts/cuda_env.sh` MAY still be sourced before `layout_job.py` (still works) — but it is NO LONGER REQUIRED: the GPU face detector applies the same env IN-PROCESS via `src/clipper/cuda_env.py` (2026-12-06 dashboard fix; see Environment gotchas).
- Tests: `/home/rbilal/clipper/tests`
- Storage root (2026-12-08 → rai-storage HDD): `/mnt/rai-storage/clips` — DB at `/mnt/rai-storage/clips/clipper.db` (SQLite WAL); job artifacts under `/mnt/rai-storage/clips/jobs/<job_id>/`; downloads under `/mnt/rai-storage/clips/sources/`
- Venv: `/home/rbilal/clipper/.venv`
- Rules + progress (authoritative for "what is done now"): `/home/rbilal/clipper/AGENTS.md`

`config.py` uses a `CLIPPER_` env prefix, reads `.env`, and (since 2026-12-08) **actually loads `config.yaml` from the CWD** (precedence: defaults < yaml < `CLIPPER_DATA_DIR` env). `paths.data_dir` is now `/mnt/rai-storage/clips` (the 2TB rai-storage HDD; pre-migration it was CWD-relative `./data`). `Config.load_config` health-gates the root: unmounted `/mnt/*` or unwritable → typed `StorageError`. Always `cd /home/rbilal/clipper` before running anything. Never use `~/clipper` (wrong).

## Startup ritual — every task
1. `cd /home/rbilal/clipper`
2. Read `AGENTS.md` — rules + current progress (authoritative for what is done now)
3. Read `docs/spec/milestones.md` for history; read the spec for the milestone in the task card (e.g. `docs/spec/m5.md`, `docs/spec/llm.md`)
4. Read only the files listed in the task card. Do not load the whole repo into context.
5. Activate the venv and verify:
   ```bash
   source .venv/bin/activate
   which python
   python -c "import sys; print(sys.executable); assert sys.prefix != sys.base_prefix"
   ```
6. `git status --short`
7. Create the branch named in the task card (convention: `<milestone>-<slug>`, e.g. `m5c2-selection-stage-tests`)
8. If venv activation fails: write `BLOCKED.md` and stop. Never use system python.

## Milestone map
- M0–M4: scaffold/ingest/transcribe/analyze/candidates
- M5: LLM scoring — M5a runtime/client/contracts, M5b scoring stage, M5c selection+cuts+metadata
- M6: GPU face analysis, tracking, layout decision, crop path (fills `layout`/`crop_path` in draft ClipPlans). COMPLETE incl. M6f (`face_follow`) + M6g (`bridge_tracks`).
- M7: GPU render (NVDEC/NVENC), captions, hook overlay. COMPLETE (M7a–M7f) + M7g/M7h caption fixes + **M7i-1 (2026-12-12): hook overlay REMOVED from `words_to_ass` (no Hook style/event for any format; `hook_overlay` stays as metadata data; `cfg.clips.hook_overlay_duration` retired-from-consumption — `docs/spec/m7.md` M7i-1)**. Residual: pasted bench_proof from `bench_m7.py`.
- M8: worker orchestration, one job at a time. **M8a DONE** (spec `docs/spec/m8.md`: 9 coarse stages in `worker_plan.STAGE_PLAN` — prep→transcribe→analyze→candidates→scoring→selection→clip_plans→layout→render; coarse skip only when all required fine stages are done + artifacts exist + `schema_version==1`; job states `queued→running→awaiting_qc` (≥1 clip) / `done` (zero clips, valid) / `failed`; retry ONLY via explicit `--retry` = `db.reset_failed_stages`; per-job `report.json` = `JobReport` schema_version=1 + `job_reports` table (migration v3); contracts in `models/worker_artifacts.py`; pure `worker_plan.py`; additive `db.py` helpers; M8 never touches Ollama 11434, LLM stages reuse `managed_ollama`). **M8b DONE** (`worker.py`: `StageRunner`/`FakeStageRunner`, `worker_lock` on `data/run/worker.lock`, `run_job` (skip/done/failed + `report.json` file + clean `WorkerError`), `run_next` once/loop; CLI `run JOB_ID [--retry]` / `run --next [--loop] [--poll S]` / `status JOB_ID` / `ls [--state]` / `report JOB_ID`; tests inject fakes into the `clipper.cli._stage_runners` hook). **M8c DONE** (`worker_stages.py`: one `CoarseRunner` per coarse stage wrapping EXACTLY ONE existing M1–M7 stage function with its adapters — no reimplementation; `STAGE_RUNNERS` keyed by the exact `STAGE_PLAN` names; `clipper.cli._stage_runners` now returns the REAL map; LLM routing per spec: `scoring` always under ONE `managed_ollama` (torn down on success AND failure), `clip_plans` only when ≥1 selected (zero selected → `client=None` + runtime never entered; managed `LLMError` → warn + `client=None`, job never fails), `selection`/`layout`/`render` NEVER enter it; `manage_runtime=false` untouched — main Ollama 11434 never modified; runners never self-lock/spawn/subprocess — the M8b loop is the only gate). **M8 COMPLETE (M8a+M8b+M8c) — `clipper run JOB_ID` drives the real M1–M7 pipeline.** No watch folder, no systemd until the card says so.
- M9: QC **dashboard** hosted on the Linux server (FastAPI/Jinja2/HTMX per config/docs) — the user operates the pipeline from a browser: toggles for face tracking, captions on/off, placement/margins, thresholds, explicit layout choice.
- M10: posting outbox — DESIGN DECISIONS RECORDED 2026-12-03 in `docs/spec/m10.md` (m10-1…m9 + m10-10 + m10-11). **SHIPPED M10a (contracts + posts migration v4 + pure `posting.py`), M10b (`adapters/post.py` YouTube/Manual/TikTok/Instagram + `adapters/credentials.py`), M10c (`post_worker.py` enqueue/process_due/run_loop/retry/cancel on `data/run/post.lock` — NEVER `worker.lock`; CLI `post`/`posts`/`post-retry`/`post-cancel`/`post-run`; m10-11 `scheduled` state + `--at`), M10d (posting web surface `src/clipper/web/posts.py`: `GET /posts` outbox table + `GET /clips/{id}/posting` eligibility/payload-preview/dry-run-default + typed-clip_id LIVE confirm + HTMX POSTs post/retry/cancel delegating to `post_worker`; 409-with-holder-PID on `post.lock` contention; redacted errors; suite 1121 passed, ruff clean, committed 2026-12-03 on `m10d-posting-ui`).** M10 core lane (m10-1…m10-11) COMPLETE through M10d. **M10x (card `docs/spec/cards/social-posting-2026-12-10.md`): Y1 `post-auth youtube` LIVE-run proven + m10-12 export-path fix (`3edadcc`) + T1/I1 CODE SHIPPED 2026-12-10 (branch `social-posting-2026-12-10`) — live `TikTokAdapter` + `InstagramAdapter` (R2 via `s3sign.py` pure SigV4, proven vs the official AWS get-vanilla vector), additive platform secrets (`load_tiktok/load_instagram/load_r2` + `posting.{tiktok,instagram,r2}_credentials_file` 0600 files), `post-auth tiktok`/`post-auth instagram` bootstraps, `UNIMPLEMENTED_NOW` emptied — all 4 platforms have live adapters. **Y2 LIVE 2026-12-10 (session 3g — user lifted the hold for YouTube):** two real uploads to the dedicated **SnipSync** channel (`@snipsync-v8x`, clipperqc account), both read-back-verified `private`: `shorts/sV-3LFXfXKk` + `shorts/hsTI6ItL9U0`. Live lessons: `posting.timeout_s` 30→600 in config.yaml (100–200 MB uploads); **`401 youtubeSignupRequired` = account needs a browser-created YouTube channel before any API upload**; **m10-13** `clipper post --title/--description` per-enqueue overrides (M4 metadata can be transcript junk; overrides ride the existing pure `PostingOverrides` channel — no new pure surface). REMAIN: T1/I1 live proofs (user: TikTok dev app; R2 bucket + Meta app), T2 audit flip, O1 post-to-all, O2 outbox design pass (+ dashboard post-form title fields), M4 metadata-quality card. Suite 1816.**

## Project direction & design paradigms (added 2026-11-25 — bind all future decisions to these)

The user reviewed real clips (job `7d187d98…`, TED-stage footage `test_media/ted/ted_x.mp4`) and set the direction:

1. **General content, not just one source.** Clips come from TED talks, shows/episodes, any horizontal-to-vertical reframing content. Face tracking must behave on low-confidence small faces too (e.g. YuNet top prob ~0.5 on stage footage never clears the old 0.6 bar).
2. **Face-stabilized zoom.** Even "zoom" (center_crop) clips should subtly follow the face so the person stays in frame; tracking is a continuous refinement, not either/or (full face_track vs static center_crop).
3. **Dashboard-first design.** M9 is a server-hosted dashboard controlling these knobs. Therefore EVERY user-facing behavior knob must be:
   - a **config default** (`cfg.`, read through `config.py`), and
   - overridable **per job / per clip** (precedent: `forced_layout` / `layout_source="manual"` in the M6e layout stage), and
   - plumbable as a pure function argument so the UI/stage API can pass overrides without new code paths.
   Do NOT hardcode behavior constants into stages/adapters. Tests stay CPU-only via fixtures.
4. **Spec-before-code.** Behavior/constant changes to completed milestones (M6d pan law, M7a caption format, thresholds) require a dated decision entry in the relevant `docs/spec/m#.md` (new decision number, old values recorded) BEFORE the code change; mirror contract changes in `docs/spec/contracts.md`; update `AGENTS.md` + `milestones.md`.
5. **Diagnosis evidence.** When a stage "fell back" or "found 0 faces", check the artifact metadata first (`layout.json`: `layout`, `face_track_count`, `layout_source`, `dominant_persistence`), then probe the raw detector scores on the actual frames (CPU ORT or `Cv2CpuFaceDetector` debug path) before touching thresholds. Note: `cv2.FaceDetectorYN` returns a `cv2.Mat`, NOT a `numpy.ndarray` — `isinstance(r, np.ndarray)` is the wrong emptiness check (returned -1 int = no faces).
6. **Karaoke (M7h lesson):** ASS format tags do NOT consume text — never duplicate the word around `\kf` (doubled subtitles, e.g. `Oh,Oh, there'sthere's`). `\c` color overrides do NOT recolor `\kf` karaoke parts (unsung falls back to the style SecondaryColour — that's why the old inline-`\c` form rendered RED, not yellow). Correct form: emit each word ONCE as `{\kf<cs>}<word>`; karaoke colors live in the Caption STYLE: `PrimaryColour=&HFFFFFF&` (sung white), `SecondaryColour=&H00FFFF&` (unsung yellow).
7. **Render assay rule (M7g/M7h pattern):** before/after ANY caption or ASS change, burn the ASS onto a solid `testsrc`/grey 1080x1920 frame with the real ffmpeg+libass and measure/eyeball (the mock-subprocess tests assert command strings, not pixels — both M7g and M7h bugs were invisible to them).
8. **Known-good facts (2026-11-25):** YuNet model `data/models/yunet.onnx` is byte-identical to official OpenCV Zoo (md5 `4ae92eeb150c82ce15ac80738b3b8167`). ffmpeg here is 4.4.2: `scale_cuda` has NO `format` AVOption — do not add `:format=nv12` back. ASS events MUST start with uppercase `Dialogue:` (libass silently drops `dialogue:` lines — this was the M7 caption bug).

## Session pattern for behavior changes (use for any new knob/fix)
1. Startup ritual (below) → `git status` → named branch.
2. If touching a completed milestone's contract/constants: spec decision entry FIRST, record old values (M6f/M6g/M7h all followed this).
3. Pure-logic changes (`layouts.py`, `captions.py`, `tracking.py`) stay I/O-free and fixture-tested; caption/ASS changes additionally get the render assay above.
4. New user-facing knobs: `config.py` default + `config.yaml` entry + (when per-clip relevant) the override parameter threaded through the stage's public function (existing pattern: `forced_layout`, `frame_reader`, `clip_id`).
5. Acceptance commands pass (venv, paste outputs), ruff clean, AGENTS.md + milestones.md updated, committed on the branch. STOP at the milestone boundary.

**Stale-map warning:** the old "Future Milestones" block in `AGENTS.md` (M6=quality gate, M7=cut refinement, M8=reframe, M9=captions, M10=QC+outbox) is a SUPERSEDED plan — selection/cut refinement was absorbed into M5c, and M9 is a DASHBOARD (see direction rules above), not "QC+outbox". `docs/spec/milestones.md` mixes old and new entries; trust the milestone specs + the task card over any conflicting list. `config.yaml` has `faces:`, `captions:`, `render:` blocks (1080x1920, crf 14, `h264_nvenc`).

**Status at 2026-11-25 (historical, superseded by the Status section below):** M0–M5c, M6 (a–e), M7a–M7f DONE (first real GPU render + bench proof exist). Open work agreed with the user: (a) caption `Dialogue:` case fix [M7 bug fix — DONE, M7g], (b) face-stabilized center crop (follow mode — DONE, M6f), (c) dashboard/config surface groundwork [now covered by M8a/M8b + M9].

## Status (updated after M7 + M7h/M6g + M8a + M8b + M8c + M9a–M9f)
- **STUDIO-FOLLOWUPS SU-3 SHIPPED — PHASE SU COMPLETE — 2026-12-16 (session 53, branch `studio-followups-su3-2026-12-16`, loop lane SU-3, standing merge GO):** layout picker on every auto-clip start (ask 2). FRONTEND-ONLY, ZERO backend change (pinned). ONE shared PURE vocabulary: NEW `web/ui/src/lib/formats.ts` (`FORMAT_OPTIONS` + honest `formatLabel`), drift-fenced in Python BOTH directions vs `sources._FORMAT_VALUES`. `SourceProjectActions`: pick rides the EXISTING SX-2 knobs body (sentinel "Recipe default" omits the knob = byte-identical; explicit pick overrides a recipe knob). Studio: `format-pick` select beside the auto-clip button (only while the run affordance exists) → EXISTING Q4/V0 job-format mirror BEFORE the EXISTING G3 `/run|/rerun` (pick === current skips the write; failed format step never fires the run; G3 body stays `{}`). DRIFT FIX: `NewJobForm`'s Format select renders from the shared list — the missing `portrait45` appears by construction. Spec-first D-SU3-1…6 `ca2d870` → feat `8f4295f`; 14 red-first pins (`tests/test_studio_su3_2026_12_16.py`); suite **2598/1**; ruff+ban-guard+tsc+build clean; review 0 hard / 0 spec-missing. **The studio-followups card is DONE; next session picks the first unchecked lane in the loop plan (Phase SU exhausted).** Prod: goes live on `clipwebrestart`. Card `docs/spec/cards/studio-followups-2026-12-16.md` §3.
- **STUDIO-FOLLOWUPS SU-2 SHIPPED 2026-12-16 (session 52, branch `studio-followups-su2-2026-12-16`, loop lane SU-2, standing merge GO):** multi-range manual selection — the manual-clip drag APPENDS to a range queue (asks 3+4). FRONTEND-ONLY, ZERO backend change (pinned). PURE queue surface in the EXISTING `lib/manualclip.ts` (`RangeChip` + `appendChip` — identity dedupe, identical/overlapping ranges legal — / `removeChip` / `okChips` / `chipVerdict` / `nudgeChip`; node over REAL TS). The draft IS the pending chip: pointerup past `MIN_DRAG_S` commits + auto-selects + clears (ask 4 fixed by construction); short click clears the draft only; toggle-off discards draft+queue. Selected chip carries role=slider ±1 s handles; `manual-queue` row = pills + per-chip remove + Clear all + "N range(s) excluded" note; gate-failing chips warn-tinted and out of the Create set; **"Create N clip(s)" loops the EXISTING `clip-from-window` mirror SEQUENTIALLY** (per-item verbatims, success removes the chip / failure keeps it, ONE "N created · M failed" summary). Spec-first D-SU2-1…7 `d33535e` → feat `6053974` + CDP-caught ref-mirror fix `10029d5`; 18 red-first pins (`tests/test_studio_su2_2026_12_16.py`) + SU-1 Create-gate pin re-aimed (D-SU2-7); suite **2584/1**; ruff+ban-guard+tsc+build clean; **CDP 20/20** (:8843 — real mirror commits; nudged window 5.0–46.0 + 10.0–50.0 on disk + 2 clips rows). Harness lesson (new face): **synthetic same-task pointer drags never re-render between events — commit logic must read a REF mirror, never the state closure** (first CDP run 8/20). **NEXT lane: SU-3 — layout picker on auto-clip start (last Phase SU lane).** Prod: goes live on `clipwebrestart`. Card `docs/spec/cards/studio-followups-2026-12-16.md` §3.
- **STUDIO-FOLLOWUPS SU-1 SHIPPED 2026-12-16 (session 51, branch `studio-followups-su1-2026-12-16`, loop lane SU-1, standing merge GO):** generate transcript in place — the manual-clip gate note ("needs the transcript first") becomes an ACTION. FRONTEND-ONLY, ZERO backend change (pinned). NEW pure `web/ui/src/lib/runview.ts` (`runView(state) -> {available, retry, running}` = the ONE state→view vocabulary; SX-3's inline auto-clip ternary extracted; BOTH the auto-clip and new transcript buttons derive from the ONE `runView(job.state)` call; unknown/terminal → no affordance) + `data-role="transcript-run"` "Generate transcript" button beside the KEPT honest note, firing the page-owned `onAutoClip` → the EXISTING G3 `/run|/rerun` mirrors. Honesty law: running → disabled "Running…"; no affordance → button hides + fallback copy survives verbatim; Create stays gated on `transcribe` done (D-SX3-5). Spec-first D-SU1-1…4 `b10491f` → feat `9200f8e` + `3df8122`; 14 red-first pins (`tests/test_studio_su1_2026_12_16.py`); suite **2566/1**; ruff+ban-guard+tsc+build clean; **CDP 16/16** (:8831 — POST /run on the wire, only the HTTP response stubbed via Fetch.fulfill; running-job legs need a HELD per-job flock or startup reconcile flips the seed to failed). **NEXT lane: SU-2 multi-range manual selection.** Prod: goes live on `clipwebrestart`. Card `docs/spec/cards/studio-followups-2026-12-16.md` §3.
- **SOURCES-VAULT SX-6 SHIPPED — PHASE SX COMPLETE — 2026-12-16 (session 50, branch `sources-vault-sx6-2026-12-16`, loop lane SX-6, standing merge GO):** hookline removal — the user-directed `hook_overlay` kill. Spec-first D-SX6-1…7 (card §0.6) `12c304c` + FIELD-SCOPED MQ-freeze amendment in `docs/spec/metadata-quality.md` → feat `d564966`. ADDITIVE-REMOVAL on BOTH models: `ClipMetadata.hook_overlay` + `ClipPlan.hook_overlay` → `str | None = None` (legacy rows/responses parse; `schema_version` stays 1; no migration); `METADATA_SYSTEM` hook-FREE (SCORING_SYSTEM byte-fenced); fallback never generates one (`_hook_body`/`FALLBACK_HOOK_WORDS` retired; `HOOK_MAX_*` = legacy enforcement — a PRESENT hook still validates); editor envelope + `api.ts` drop the field (type-only, dist byte-identical); producers/m10/m9-6 copy the None through; **the M5 hook SCORING axis STAYS** (steers selection, never renders — fence-pinned); CaptionsStage `hook_enabled` burn knob OUT of scope (M7i-1). 18 red-first pins (`tests/test_hookline_sx6_2026_12_16.py`) + 2 legacy files re-aimed; suite **2552/1**; ruff+ban-guard+tsc+build clean; review 0 hard / 0 spec-missing. **THE ORDERED LOOP QUEUE IS EMPTY — next `/next-lane` prints LOOP-DONE.** Prod: hookless metadata goes live on `clipwebrestart`. Card `docs/spec/cards/sources-vault-2026-12-16.md` §0.6.
- **SOURCES-VAULT SX-5 SHIPPED 2026-12-16 (session 49, branch `sources-vault-sx5-2026-12-16`, loop lane SX-5, standing merge GO):** source player custom glass control bar — the SOURCE-stage player's NATIVE controls REPLACED by `components/SourceControls.tsx` (play/pause · time · scrub · mute+volume; glass-ctl vocab; keyboard-accessible; 390px wrap), mounted by StudioPage ONLY via TWO additive `VideoPreview` props: `nativeControls` (default true = byte-identical for R3 editor + all stage players, pinned ×6) + `onAudioRef` (companion-audio element report). Truth-channel law: playback = video element (D-T2A-1 glue untouched); volume = companion AUDIO element only (greyed native-stream icon never — the "no audio" report's likely root). Pure `lib/playerctl.ts` (clampSeek + volume vocabulary, node over REAL TS); duration truth zero-is-valid (unknown → disabled scrub + honest title); ZERO backend change (bar fetches nothing); UX-2 chip stays; M1 stays `-an`. Spec-first D-SX5-1…6 (card §0.5) `f278a17` → feat `0625209`; 15 red-first pins (`tests/test_sources_controls_sx5_2026_12_16.py`); suite **2534/1**; **CDP 21/21** (:8813, real video-only proxy + sine audio — play → audio follows, scrub 5 s snaps both, volume writes audio-only). Harness note (trap INVERTED): the source player is the video WITHOUT `controls` — CDP probes it as the proxy-src video with `!muted` (T3 ambient is muted+looped). **NEXT lane: SX-6 hookline removal (last card lane).** Prod: goes live on `clipwebrestart`. Card `docs/spec/cards/sources-vault-2026-12-16.md` §0.5.
- **SOURCES-VAULT SX-4 SHIPPED 2026-12-16 (session 48, branch `sources-vault-sx4-2026-12-16`, loop lane SX-4, standing merge GO):** premium delete + bulk select. NEW `clipper/bulkdelete.py` — `resolve_asset_ids` PURE (the asset-id grammar ONE-for-ONE) + `run_bulk_delete` (project deletes → `delete_job`; asset deletes → single-file unlinks under ONE worker lock + whole-clip via self-locking `delete_clip`; `source:*` refused per-item) → ONE durable `bulk_delete` task per selection (summary → `progress`, verbatims → `error`, `done` iff ≥1). Mirrors `POST /api/ui/jobs/bulk-delete` + `/api/ui/assets/bulk-delete` (ONE `parse_bulk_ids` copy, ≤500 ids, 422 zero-write) + explicit `POST /api/ui/sources/{id}/delete` (sync; NEW `db.jobs_using_source`/`delete_source`; 404/409 reference guard verbatim). SPA: Select mode on Projects + Asset Library, shared `BulkDeleteBar`, pure `lib/bulk.ts`, ONE watcher `lib/bulkwatch.ts`, source rows fenced out, SourcesPage explicit per-card delete (v1 note retired). Spec-first D-SX4-1…8 `1d2cff4` → feat `5d4d524` + fixes `7d7d025`; 32 red-first pins (`tests/test_bulk_delete_sx4_2026_12_16.py`); suite **2519/1**; **CDP 26/26 + 390px 3/3**. CDP caught a pre-existing project-card 390px overflow (SX-2-era footer, fixed in-lane `flex-wrap` + pin). **NEXT lane: SX-5 source player glass control bar.** Prod: goes live on `clipwebrestart`. Card `docs/spec/cards/sources-vault-2026-12-16.md` §0.4.
- **SOURCES-VAULT SX-3 SHIPPED 2026-12-16 (session 45, branch `sources-vault-sx3-2026-12-16`, loop lane SX-3, standing merge GO):** studio manual clipping — the SOURCE stage's manual mode, **ZERO backend change** (fenced by pin). NEW pure `src/clipper/web/ui/src/lib/manualclip.ts` (clampWindow/pctToSec/secToPct/nudgeEdge/windowVerdict; `MIN_CLIP_S`/`MAX_CLIP_S` are MIRRORS of `clipper.cuts` — the gate-parity pin fails if the Python constants move; node `--experimental-strip-types` over the REAL TS). `StudioPage.tsx`: manual-mode toggle (`data-role="manual-clip-toggle"`, `aria-pressed`, disabled honestly when `duration_s` unknown); pointer-drag draft band + two `role="slider"` arrow-nudge edges (±1 s, `data-role="manual-draft"` readout `start – end (dur)`); ≥30 s enforced BY CLAMPING (R3 trim precedent — the server D-V0-2 gate stays the sole authority); Create → EXISTING `POST /api/ui/jobs/{id}/clip-from-window` `{start, end}` (success → reload + verbatim toast + draft clears; failure → verbatim toast + draft survives); create gated on `transcribe` stage done (V0 needs `sentences.json`) with an honest note. Auto-clip first-class button on the G3 `/run|/rerun` mirrors + quiet 2.5 s wake-on-visible studio poll (repairs the SX-2 handoff dead-end). Spec-first D-SX3-1…6 `4058da4` → feat `0f46294` + style `746ade3`; 14 red-first pins (`tests/test_sources_manual_clip_sx3_2026_12_16.py`); suite **2479/1**; **CDP 17/17** (real V0 commit landed `clip_plans.json` window 36.0–76.0 + `clips` row; 12 s drag refused; nudge 0:04→0:06). Gotchas: `postJson` is the client for JSON mirrors (CSRF + `_ok` envelope); conditional JSX attrs defeat attribute-scoped regex pins (pin the bare value string); the F8 `onMutated={load}` count pin is 3 now. **NEXT lane: SX-4 premium delete + bulk select.** Prod: manual clipping goes live on `clipwebrestart`. Card `docs/spec/cards/sources-vault-2026-12-16.md` §0.3.
- **SOURCES-VAULT SX-2 SHIPPED 2026-12-16 (session 44, branch `sources-vault-sx2-2026-12-16`, loop lane SX-2, standing merge GO):** start projects from sources. ONE service half `vault.start_project_from_source(cfg, source_id, *, client/niche/mode/captions/format, media=None)` — typed EARLY validation (unknown row / gone file → `SourceValidationError`, zero rows), the EXISTING `sources.upload_and_ingest` lock/ingest copy (M1 content-hash dedupe honoured — same source twice reuses the job), additive `db.set_job_source(conn, job_id, source_id)` binds the v10 `jobs.source_id`. NEW task kind `source_job` + queue runner `_run_source_job` (worker-lock wait → service → `db.set_task_job` for the O2 handoff). Mirror `POST /api/ui/sources/{id}/job` (`web/vault.start_source_project`) — knobs via the ONE `parse_job_knobs`; 404 unknown / 422 gone file / 200 `{ok,task,message}`; duplicate-submit honesty via NEW `db.queued_task_by_payload(kind, key, value)` (SQLite `json_extract`; key is identifier-allowlisted — `ValueError` otherwise) → queued duplicate = 200 with the EXISTING task id. Additive `source_id` on `GET /api/ui/jobs` rows (SAME SELECT). SPA: NEW `components/SourceProjectActions.tsx` (`SourceProjectActions` + shared hook `useSourceProject` — ONE copy of submit/O2-watcher/navigate; LIVE recipes only; **Auto-clip** + **Make clips by hand** = `mode=quick`, SX-3 owns in-stage manual controls; `exists=false` disables), `#/sources?source=<id>` focus deep link (unknown id → FULL grid; App/Sidebar route the query form), studio head "from source" link, Projects rows/cards triggers via the shared hook. Spec-first D-SX2-1…8 `81f8a1b` → feat `b625711`; 23 red-first pins (`tests/test_sources_project_sx2_2026_12_16.py`); suite **2465/1**; **CDP 16/16**. Harness lessons: throwaway seed media NEEDS an audio stream (real M1 refuses video-only); hash-only SPA navigation does NOT remount — probe query-only changes with `page.reload()`. **NEXT lane: SX-3 Studio manual clipping.** Prod pre-restart: the vault + SX-2 surface go live on `clipwebrestart`. Card `docs/spec/cards/sources-vault-2026-12-16.md` §3.
- **SOURCES-VAULT SX-1 SHIPPED 2026-12-16 (session 43, branch `sources-vault-sx1-2026-12-16`, loop lane SX-1, standing merge GO):** the sources vault — import sources WITHOUT jobs. Migration **v10** (`sources` table + nullable `jobs.source_id`; `db.create_source/get_source/list_sources`) + NEW `clipper/vault.py` (`import_url_to_vault`/`import_staged_to_vault` — probe HARD / thumbnail best-effort, probe-fail cleanup in `_finalize`) + NEW `web/vault.py` mirrors `POST /api/ui/sources/import|upload` (task kinds `source_import`/`source_upload`; NO auto-job coupling until SX-2) + queue runners + `GET /api/ui/sources` (per-row `exists`/`filename`/`thumbnail_url` via existing `/media`) + `uploads.spool_upload` extraction (ONE spool copy) + `adapters/media.grab_video_thumbnail` + SPA: shared `SourceImportPanel` (Sources + Home; O1 allowlist law held — no client extension list) + `#/sources` glass grid + sidebar Import item. Spec-first D-SX1-1…9 `e9ddff5` → feat `bd4f2e6`; 23 red-first pins; suite **2442/1**; **CDP 15/15**. **BINDING HARNESS LAW: `Config.load_config()` yaml init-kwargs BEAT env vars — throwaway servers touching storage paths MUST run from a CWD with a local `config.yaml`** (prod yaml leaked into two CDP runs; test files briefly landed in `/mnt/rai-storage/clips/sources` — cleaned + verified empty). 390px overflow checks must let the ActivityDock drawer transform settle. **NEXT lane: SX-2 start projects from sources.** Prod pre-restart: v10 + the vault surface go live on `clipwebrestart`. Card `docs/spec/cards/sources-vault-2026-12-16.md` §3.
- **STUDIO-UX UX-4 SHIPPED 2026-12-16 (session 42, branch `studio-ux-ux4-2026-12-16`, loop lane UX-4 — LAST Phase UX lane, standing merge GO):** clip editor glass restyle — UX-3 KEPT `#/clip/<id>` as the explicit secondary, so the lane = the PAGE restyle of `ClipEditorPage.tsx` on S0 primitives (fold-in stays a roadmap decision, D-UX3-6). Player/trim/caption → `GlassCard` via NEW additive optional `ariaLabel` prop (keeps the section landmarks; existing consumers byte-identical); `btnCls` = the EXACT CaptionsStage glass-ctl string (byte-parity pinned); approve = the CaptionsStage accent-deep primary (still `pending_qc`-conditional, the ONLY accent-filled button); delete ghost-until-hover; error notice keeps `border-err/40` (D-F3-1); glass form controls at native density; headline + `data-role="clip-editor-page"`/`trim-track` conventions. HARD LAW held: CLASS-ONLY diff — mirrors/busy-gating/confirm/two-phase trim clamp/caption carry/VideoPreview props/`?download=1`/copy fenced by pins. Spec-first D-UX4-1…7 `1d1c416` → feat `58defc3`; 13 red-first pins; suite **2419/1**; review 0 hard; **CDP 12/12** seeded throwaway. Harness notes: trim handles carry their value in `aria-label` (no slider role); multi-line JSX defeats `<button[^>]*` regex pins — scan per-button chunks. **PHASE UX COMPLETE — the ordered loop queue is EMPTY; the next `/next-lane` run prints LOOP-DONE.** Prod pre-restart until `clipwebrestart` (UX-1+UX-2+UX-3+UX-4 unviewed). Card `docs/spec/cards/studio-ux-2026-12-16.md` (COMPLETE).
- **STUDIO-UX UX-3 SHIPPED 2026-12-16 (session 41, branch `studio-ux-ux3-2026-12-16`, loop lane UX-3, standing merge GO):** in-studio clip navigation — URL clip tail `#/job/<id>/studio[/<stage>][/clip/<clipId>]` = the ONE selection channel; grammar in NEW pure `src/clipper/web/ui/src/lib/studionav.ts` (reserved-slot defense; percent-decode/encode); destination law rendered→export / unrendered→reframe (ONE `clipDestination` copy, envelope verdict never re-derived); CandidatesStage joined rows link IN-STUDIO (F5 `#/clip/` deep-link retired — pin re-aimed; join-miss/unselected → job-page fallback); workspace CLIP RAIL chip strip (`data-role="clip-rail"`, user's sidebar suggestion condensed; click = select + seek); player stays SOURCE-ONLY via additive `onMediaRef` element report (D-T2A-1 untouched); `#/clip/<id>` kept as explicit secondary; reframe/captions/export seed+report the URL clip; **ZERO backend change** (pinned). Spec-first D-UX3-1…8 `3b4c13b` → feat `899489a`; 14 red-first pins + 2 legacy re-aims; suite **2406/1**; review 0 hard; **CDP 18/18** seeded throwaway. Harness lesson 6th recurrence: `querySelector("video")` grabs the T3 ambient — probe `video[controls]`. **NEXT lane: UX-4 clip editor glass restyle — the LAST Phase UX lane** (card `docs/spec/cards/studio-ux-2026-12-16.md`). Prod pre-restart until `clipwebrestart` (UX-1+UX-2+UX-3 unviewed).
- **STUDIO-UX UX-2 SHIPPED 2026-12-16 (session 40, branch `studio-ux-ux2-2026-12-16`, loop lane UX-2, standing merge GO):** source-stage audio visible state + gesture recovery — NEW pure `src/clipper/web/ui/src/lib/audiostate.ts` (`deriveAudioState` → `none|on|blocked|error` + frozen honest copy; **honesty law: "blocked" only while the video actually plays** — a paused blocked track reads "on"/ready). `VideoPreview` additive `onAudioState` report channel over internal element truth (D-T2A-1 sync law untouched; `NotAllowedError` → blocked + document-capture gesture recovery re-snap+retry; other failures → honest error); `StudioPage` chip beside the download anchor (`data-role="audio-state"`, lucide-only icons, tone = text colour). SERVER WIRE BYTE-IDENTICAL (pinned), M1 `-an` frozen, R3 editor untouched. 17 red-first pins (node over the REAL TS). Suite **2392/1**; review 0 hard. **CDP 9/9** under the DEFAULT autoplay policy — mid-lane acceptance amendment (D-UX2-5): the natural blocked path is browser-dependent (this headless Chrome permits the gesture-chained companion play the app makes), so the CDP stubs ONLY the browser policy decision (real `NotAllowedError`, Safari semantics); all app code real. Harness lessons: kill the throwaway server by its OWN pid from `ss -ltnp`; `pkill -f` self-matched the wrapper again (SIGTERM 143, 2nd recurrence). **NEXT lane: UX-3 in-studio clip navigation — SPEC-FIRST, the big one** (clip clicks stay inside the studio; clip-selection channel + sidebar design frozen as D-UX3-1…n BEFORE code; card `docs/spec/cards/studio-ux-2026-12-16.md`; then UX-4 editor glass). Prod pre-restart until `clipwebrestart` (UX-1 + UX-2 unviewed).
- **STUDIO-UX UX-1 SHIPPED 2026-12-16 (session 39, branch `studio-ux-ux1-2026-12-16`, loop lane UX-1, standing merge GO):** toast human-copy layer — NEW pure `src/clipper/web/ui/src/lib/humancopy.ts` consumed at the **Toaster render chokepoint** (every toast passes through it: zero call-site changes; ActivityDock inbox keeps raw strings; **SERVER WIRE BYTE-IDENTICAL** — no backend change, pinned). Frozen ordered mapping (D-UX1-1…4 + mid-lane amendment): worker-lock → "Another render or job step is running — try again in a moment."; post-lock → "A post is being processed right now…"; TaskAlreadyQueued verbatim; network (`Failed to fetch`/`Load failed`/`NetworkError…`) → connection copy; **unknown ENGINEER strings** (≥3 path segments / `[Errno N]` / traceback / long hex) → FIXED title "Unexpected server error — open details for the technical message." + raw in a details disclosure (amendment: truncation still showed a leading path); everything else verbatim. Toaster polish: lucide icon per kind, `line-clamp-2`, disclosure only when title≠raw (`data-role="toaster"`/`toast-detail` hooks, capped mono scroll region); shell/dismiss/10 s/`role="status"` untouched. 14 red-first pins (node `--experimental-strip-types` over the REAL TS × frozen PRODUCTION strings). Suite **2375/1**; review 0 hard. **CDP 8/8 + success leg** with a HELD worker flock. Harness lesson: `pkill -f` matched the invoking wrapper shell's own command line (SIGTERM self-kill) — kill by PID. Prod pre-restart until `clipwebrestart`.
- **SUBJECT-TRACK UR-6a SHIPPED 2026-12-15 (session 37, branch `subject-track-ur6a-2026-12-15`, loop lane UR-6a, standing merge GO):** eval RUNNER `scripts/ur6_eval.py` — worksheet parse (`docs/spec/ur6-labels.md`) → derived pin over labeled PRESENT coverage → the REAL `rerender._compile_subject_path`/`resolve_subject_timeline` → G1/G3/G4/G5 metrics + §8-ready markdown report; read-only over artifacts (only `--out` written; selection via `ClipPlan.model_copy`; source fence pins no `write_text_file`); candidate hierarchy persisted layout.json → in-process YuNet(CPU)+YOLO pass → honest cannot-compute (never downloads); `--dry-run` stamped plumbing proof; `--pins` runs the UR test subset for G2/G6; G6 = live model sha256 vs the install_models.sh pin; NO-GO-safe: unfilled worksheet → verdict **PENDING** with an explicit "NOT a NO-GO" line. Verdicts D-UR6A-1…9 `1b7d870` → feat `1f52676`; 20 red-first pins `tests/test_ur6_eval_harness_2026_12_15.py`; suite **2361/1**, ruff clean; review 0 hard / 3 judgements. **MID-LANE DISCOVERY (corrects a STALE fact everywhere): the YOLO model IS installed — `/mnt/rai-storage/clips/models/yolo11n.onnx`, sha256 exactly the `install_models.sh` pin, `config.yaml` `subjects.model_path` already points at it.** Consequences: the subject-pick UI is NO LONGER inert in prod for new work (UR-4a producer auto-constructs the detector from model presence); already-rendered clips keep `candidates: null` until a re-layout. **UR-6 stays user-gated on the FILLED worksheet**: fill `docs/spec/ur6-labels.md` → `python scripts/ur6_eval.py --labels docs/spec/ur6-labels.md --out /tmp/ur6-eval.md` → paste into `studio-subject-track.md` §8. **NEXT: LOOP-DONE — the ordered queue is EMPTY.**
- **METADATA-QUALITY MQ-2 (TIER A) SHIPPED 2026-12-15 (session 36, branch `metadata-quality-mq2-2026-12-15`, standing merge GO):** `fallback_metadata` (`src/clipper/metadata.py`) upgraded INTERNALLY — **signature frozen, so all four production paths inherit** (selection degrade / quick-mode / `force_select` / m9-6 regen); `METADATA_SYSTEM` byte-untouched (Tier B gate), no model/schema change. New shape: good-start title selection (lowercase/conjunction skip within `FALLBACK_TITLE_LOOKAHEAD`=12, honest keep-word-0 when no good boundary) + early boundary end at/after word 3 + dangling `,;:—–-()"'` trim + word-boundary char clamp; hook = FIRST CLAUSE within 5 words (no mid-idiom cuts); hashtags deterministic 3–6 = niche tokens → topic tags (freq/first-seen, stopword-filtered) → pad `#clip`/`#viral`/`#video` (**closes census D-4**); description word-boundary back-off (verbatim when it fits); ASR "1 ,500"→"1,500" mitigation regex; degenerate transcripts → non-empty defaults ("Clip"/"<niche> clip" + "Quick clip" — supersedes the old empty-title shape). 63 red-first pins `tests/test_metadata_mq2_2026_12_15.py` + 5 legacy re-aims (quick/force/m10-13 contracts unchanged). Suite **2341/1**, ruff+ban-guard clean. **FROZEN bar: G1 PASS / G2 PASS / G6 PASS** + one-shot census over all 33 real plans × 7 jobs pasted into `docs/spec/metadata-quality.md` §6. **NEXT: LOOP-DONE — the ordered loop queue is EMPTY; the next `/next-lane` run prints LOOP-DONE.** Tier B (G3–G5 live-LLM) remains user-supervised; `METADATA_SYSTEM` text frozen until pasted.
- **METADATA-QUALITY MQ-1 INVESTIGATION COMPLETE 2026-12-15 (session 35, branch `metadata-quality-mq1-2026-12-15`, docs-only):** deliverable **`docs/spec/metadata-quality.md`** — census of ALL 33 real plans across 7 jobs: **30/33 (91%) fallback-shape transcript fragments** (incl. the two LIVE-posted Avengers titles); only 3 LLM-written ⇒ **METADATA_SYSTEM prompt is proven good when it runs; defect = PATH COVERAGE + FALLBACK HYGIENE**. Four metadata paths: selection all-or-nothing degrade / quick-mode never-LLM (Q3 contract) / `force_select` always-fallback (m9-4) / m9-6 manual regen. 4 discoveries recorded (D-1 duplicate forced window — user decision; D-2 ASR number artifacts — M2; D-3 test float warning; D-4 fallback 1-hashtag violates the 3–6 contract). **FROZEN tiered eval bar G1–G6** (Tier A deterministic CPU-only; Tier B live-LLM user-supervised, strata conditions as S6a). **VERDICT GO (tiered): MQ-2 = Tier A only** (fallback upgrade + drift/revalidation pins; quick/force contracts unchanged; prompt text changes blocked until G3–G5 pasted into report §6). Key facts for MQ-2: `metadata.py` `fallback_metadata` (FALLBACK_TITLE_WORDS=8 / HOOK=5 / DESC=200 / 1 hashtag) is the shape to upgrade; `_check_hashtags` is the compliance target; existing plans across 7 jobs must revalidate. NEXT lane: MQ-2 (Tier A).
- **LOOP LANE G5 — MANUAL CROP STUDIO UI SHIPPED 2026-12-13 (session 28, branch `manual-crop-g5`): PHASE G COMPLETE — THE ORDERED LOOP QUEUE IS EMPTY.** All 5 spec-first verdicts (`3dded75` verdicts → `3609db2` feat + `f3cf4f2` fix, ff-merged under the standing GO). ADDITIVE **`manual_crop` on the CLIP EDITOR envelope** (`resolve_manual_crop(plan)` — always present, resolution never fails; `manual:false` IS the AUTO state; the STUDIO region is fenced untouched by a pin; settles G4 verdict 7's deferred decision; TS field optional → stale server degrades honestly). NEW **`components/ManualCropPanel.tsx`** in the studio Reframe stage: AUTO/MANUAL QuietBadge (reads the RELOADED envelope, never the toast) → on-demand opener → own native-aspect VideoPreview over the full proxy + normalized window rect (four dimmed scrims, hairline rim) + pointer-capture drag (setPointerCapture) + arrow-key nudge + a TIME-EXTENT segment strip (two role="slider" edge handles — D-G5-2: "resize" = duration; spatial w/h stays format-derived per D-MC-1) + TWO-PHASE LOCAL draft → explicit APPLY (reset-to-draft; APPLY = POST the G4 mirror `{clear:true}` for RESET TO AI; >1 SAVED window BLOCKS the editor with an honest note, D-G5-4) + re-render queue message + envelope reload. NEW pure **`lib/manualcrop.ts`** (JSX-free): `cropCellFractions` (MIRRORED FROM `layouts._track_window`), `clampCenter` (MIRRORED FROM the merge origin clamp), `clipDuration` (mirrors `effective_cut`), `ratioParts`, r2/r4 FLOOR rounding (a client value never rounds UP past the server's duration bound), step constants (STEP_PX=1, EDGE_STEP_S=1, NUDGE=0.001; Shift ×10). **The node harness is a REAL behaviour test**: `tests/test_manualcrop_g5_2026_12_13.py` runs the actual TS through `node --experimental-strip-types` against the ACTUAL Python `_track_window` (8 cases ≤0.0001) + real `resolve_manual_crop` windows (clamped centers land exactly on server output) + `effective_cut` parity — drift fails the suite. 15 pins incl. a11y key-path (Enter+Space open / Escape close / focus-restore / aria-pressed) + mirror-reuse + two-phase + blocked-note + dist-hook/ban-guard. Suite **2145/1**, ruff+ban-guard+tsc+build clean; **CDP 22/22** on a seeded throwaway server (AUTO→draft seeded OFF-CENTER from the AI track→real pointer drag Δ=120px zero disk writes→APPLY→MANUAL badge + disk window + queued task→ArrowRight nudge→segment drag 0:05→RESET→AUTO + disk cleared; >1-window API state BLOCKED; 390px; console clean). Review 0 hard / 3 judgements (card §G5 outcome). CDP harness lessons: viewport coords for Input.dispatchMouseEvent (scroll panel into view / tall viewport); orphan chrome from a crashed smoke pollutes the next run's console buffer; bracket pkill patterns; re-seed between runs. **NEXT: LOOP-DONE — user planning pass owed (GPU NVENC proof of manual geometry, multi-window/per-segment editor, F9 build, F7 roadmap verdict, `clipwebrestart`).** Prod pre-restart until user runs `clipwebrestart`.
- **LOOP LANE G4 — MANUAL CROP MIRROR + SERVICE SHIPPED 2026-12-13 (session 27, branch `manual-crop-g4`):** all 7 spec-first verdicts (`eb953eb` verdicts → `0603efb` feat, ff-merged under the standing GO) — the manual-crop COMMIT CHANNEL is live. NEW **`qc_edits.set_manual_crop(clip_id, manual, cfg, conn)`** beside `set_manual_cut` (trim-lane setter discipline: `worker.worker_lock`, 404 on unknown job, validate BEFORE any write — rejected edit leaves `clip_plans.json` + `clips` row byte-identical; duration bound = the clip's EFFECTIVE-CUT length via `overrides.effective_cut(legacy_ok=True)` per G1 verdict 4; `ManualCropError` → `QCEditsError(str(exc))` VERBATIM via the existing 422 dispatcher — no new exception type; `manual=None` IS the clear path). **`mutations.apply_manual_crop` = the ONE body-parse copy** — structured JSON `{"windows": [{start_s,end_s,center_x,center_y}], "clear": bool}` NOT `_flat_form`; `_MC_WINDOW_FIELDS` derived from `ManualCropWindow.model_fields`; JSON-number honesty (bools/strings/missing → concrete `window {i}: {field} must be a number`); unknown window keys refused concretely (parser-level `extra="forbid"` discipline — extras never reach the model); `clear: true` ≡ empty/absent windows → `None`, clear wins; 404 before 422. Mirror **`POST /api/ui/clips/{id}/manual-crop`** (uimutate.py, after `api_rerender`) → apply-half → enqueues the EXISTING Q6 rerender task `{"relayout": false, "cpu_render": false}` (G2 verdict 2 — manual never relayouts); dedupe honesty: `TaskAlreadyQueued` → 200 "· re-render already queued", never 409 after a saved write; clear also enqueues (stale-mezzanine honesty left to the task's dirty-set). 15 red-first pins `tests/test_manualcrop_g4_2026_12_13.py` (task-payload proof from the row, verbatim 422s + nothing-written to either store, clear ×3, replace-never-merge, unknown clip 404). Suite **2130/1**, ruff+ban-guard clean; review 0 hard / 3 judgements. NO UI in this lane — G5 owns the studio-side reads (additive-envelope-field decision at G5 lane time). **NEXT lane: G5 — studio ReframeStage manual controls** (last G lane: AUTO/MANUAL state, drag+resize over the proxy, keyboard-accessible, reset-to-AI, CDP drag probe end-to-end through this mirror). Prod pre-restart until user runs `clipwebrestart`.
- **LOOP LANE G3 — MANUAL CROP RENDER CONSUMPTION SHIPPED 2026-12-13 (session 26, branch `manual-crop-g3`):** all 7 spec-first verdicts (`c226755` verdicts → `6506c0a` feat, ff-merged under the standing GO). `adapters/render.py` tiktok center_crop STATIC branch consumes the EFFECTIVE path's t=0 key (`crop=w:…:h:…:x:…:y:…`, w/h = the M6e cell) when `resolve_manual_crop(plan).manual` — manual + empty `crop_path` = clean `MediaError` naming the M6e producer; manual UNSET = `_CENTER_CROP_VF` BYTE-IDENTICAL (pinned); portrait45 (S4a) + landscape fit_pad branches flow unchanged (both pinned; fit_pad = manual no-op by design). NEW pure **`manualcrop.clamp_notes(manual, crop_path, *, source_w, source_h)`** — mirrors `merge_manual_path`'s `_even_axis` arithmetic exactly; one note per window per axis (clamp + degenerate "pinned to 0"); unset/empty/clean → `[]`; `rerender_clip` logs one warning per note before merging (D-MC-5). ADDITIVE **`manual_crop: bool = False`** on `RenderArtifact` + `ClipLayoutArtifact` (schema_version stays 1; pre-G3 artifacts validate at the default — pinned); writers record `resolve_manual_crop(plan).manual` on render.json (`stages/render.py`, `rerender.py`) + layout.json (`stages/layout.py`). **Worker first-render does NOT merge** (verdict 3 — manual is a QC-stage fix; raw AI path reaches the adapter, the flag is still honest; takes effect on the rerender lane). face_track/face_follow: ZERO adapter changes (boundary pins — G2 already lands the effective path). `FixtureRenderAdapter` unchanged. 23 red-first pins `tests/test_manualcrop_g3_2026_12_13.py` incl. the **real-ffmpeg CPU proof** (skipif-guarded, no GPU/CUDA): red|green split 1920×1080 — cx=0.9 manual window provably MOVED the crop (avg-output-color probe) vs mixed unset control + face_track sendcmd consumption of a merged path. Suite **2115/1**, ruff+ban-guard clean; review 0 hard / 2 judgements. **HANDOFF: GPU NVENC proof of manual geometry = user-supervised** (`source scripts/cuda_env.sh` + render a manual-windowed clip; recorded-not-blocking). **NEXT lane: G4 mirror + service** (`POST /api/ui/clips/{id}/manual-crop` set/replace/clear; `ManualCropError` → verbatim 422; clear = back to AI; durable rerender task). Prod pre-restart until user runs `clipwebrestart`.
- **LOOP LANE G2 — MANUAL CROP RESOLUTION + DIRTY-SET + RERENDER WIRING SHIPPED 2026-12-13 (session 25, branch `manual-crop-g2`):** `overrides.resolve_manual_crop(plan) -> ResolvedManualCrop` (NEW model beside `ManualCrop` in `models/__init__.py`, m9-9 shape: `manual` / merged `windows` / `sources: {"crop_path": "clip"|"ai"}` — **resolution NEVER rejects**; validation stays in `manualcrop.validate_manual_crop`, G4 owns the verbatim-422 coercion). `"manual_crop"` = its OWN dirty token (NOT a `"layout"` alias — invalidates the video pass, never relayouts). `rerender_clip` merges the EFFECTIVE path via `merge_manual_path` with source dims from the clip's OWN `layout.json` (`source_width`/`source_height`), lands the merge on the `render_plan` copy (input plan never mutated), coerces `ManualCropError` → concrete `RerenderError`. `None` ≡ `ManualCrop(windows=[])` — ONE normalized compare; `"manual_crop"` added to `_FIRST_RENDER_CLEARED_FIELDS` + preview staleness. 18 red-first pins incl. end-to-end through the REAL `FixtureRenderAdapter`: `crop.cmd` differs in-window, **BYTE-IDENTICAL when unset**, no-op path never reaches the adapter. Suite **2092/1**, ruff+ban-guard clean; commits `17b6dac` (verdicts) → `482cddc` (feat); review 0 hard / 2 judgements / 1 flagged (center_crop + manual = geometry no-op until G3 — card lane order). **NEXT lane: G3 render consumption** (center_crop explicit-window static variant + D-MC-5 render.json/layout.json honesty flags; CPU-fixture proof, GPU proof recorded-not-blocking). Prod pre-restart until user runs `clipwebrestart`.
- **LOOP LANE G1 — MANUAL CROP CONTRACT + PURE CORE SHIPPED 2026-12-13 (session 24, branch `manual-crop-g1`):** `ManualCrop`/`ManualCropWindow` (`extra="forbid"`, windows list per D-MC-2) beside `CropKey` in `models/__init__.py` + ADDITIVE `ClipPlan.manual_crop: ManualCrop | None = None` (M9 pattern, `ClipPlansArtifact.schema_version` stays 1, pre-G1 rows read back None — pinned). NEW pure `src/clipper/manualcrop.py` (render_paths/layouts discipline): `ManualCropError(ValueError)` (G4's 422-coercion type) + `validate_manual_crop` (sorted / disjoint — overlap = HARD error / `start>=0`,`start<end` / finite centers 0..1 / optional `duration_s` bound) + `merge_manual_path(crop_path, manual, *, source_w, source_h)` — per-KEY D-MC-3: inside-window keys take clamped EVEN-int x/y (t/w/h kept = format-derived), gaps + out-of-window keys byte-identical, degenerate axis → 0, input never mutated; **zero-is-valid = None/empty windows → the INPUT LIST RETURNED BY IDENTITY**. Lane verdicts recorded in the card §G1 BEFORE code — key fact: **the AI grid rounds x/y to ARBITRARY ints (`layouts.py int(round(...))`), NOT even** — D-MC-3's even rounding is applied to the MANUAL path only (4:2:0-chroma-safe); the AI path is untouched. 26 red-first pins; two m9 additive-field fences re-aimed (Q4 pattern). Suite **2074/1**, ruff+ban-guard clean. **NEXT lane: G2** — CLIP-layer resolution in `overrides.py` + `"manual_crop"` dirty token + effective path through the rerender lane. Prod pre-restart until user runs `clipwebrestart`.
- **LOOP LANE F9 — REFRAME INTELLIGENCE INVESTIGATION COMPLETE 2026-12-13 (session 22, branch `product-refinement-f9`, docs-only):** deliverable = **`docs/spec/studio-reframe.md`** (S6a-shaped) — code-verified capability map (facedec/tracking/layouts/shots/words/energy all persisted per clip ⇒ zero-new-inference, zero-GPU focus pass) + tiered new-work map (Tier 1 pure correlation: speech-linked crop focus + deterministic genre heuristics + N-column panels; Tier 1b LLM fallback; Tier 2 heavy inference user-gated) + D-F9-1…5 + frozen contract draft (additive `focus`/`genre` fields) + frozen eval bar G1–G5 + ReframeAnything honesty note. Verdict INVESTIGATION COMPLETE — BUILD PENDING (eval CPU-only; own BUILD card is the other gate). Suite 2048/1 pre/post. **PHASE F COMPLETE — ORDERED LOOP QUEUE EMPTY; next `/next-lane` prints LOOP-DONE; user planning pass owed (F9 build, F7 un-skip, `clipwebrestart`).**
- **LOOP LANE F8 — REFRAME BATCH LAYOUT UPDATES SHIPPED 2026-12-13 (session 21, branch `product-refinement-f8`):** studio ReframeStage multi-select applying format/style-preset/layout-knobs to N clips through the EXISTING per-clip mirrors (job-page BatchApplyPanel NOT duplicated). Studio envelope regions gain 4 additive carry fields (`style_id`/`font`/`safe_zone_platform`/`layout_overrides`, same rail plan, zero new endpoints; stale server → honest degradation) — the batch CARRIES each clip's current layer because `apply_layout` REPLACES it (hazard-pinned); default keep-current-per-clip. `BatchReframeSection.tsx`: pure zero-write preview → explicit "APPLY TO N CLIP(S)" → sequential per-clip loop, own try/catch, verbatim rows, "N updated · M failed", NO fake undo. 16 red-first pins; suite **2048/1**, CDP 32/32 (held worker lock → 3 verbatim 409 rows + zero writes; carry preserved; format-only pass); review 0 hard / 2 judgements. Key commits `72a2813` → `4e89f1b`, merged + pushed. Harness lessons: mutation mirrors 404 without `clips` DB row twins in seeds; flock-holder sidecars must mkdir `run/` first. **NEXT lane: F9 Reframe intelligence investigation (S6a-shaped; PARTIAL/NO-GO are successful outcomes).** Prod pre-restart until user runs `clipwebrestart`.
- **LOOP LANE F7 — REFRAME MANUAL CROP SKIPPED 2026-12-13 (session 20, branch `loop-f7-skip`, docs-only):** the manual-crop commit channel the lane's acceptance presupposes DOES NOT EXIST — `LayoutOverrides` = 3 knobs `extra="forbid"` (no geometry); no clamp logic on the layout path; `layout_source="manual"` = forced layout CHOICE, not manual geometry; crop windows live in the frozen M6e/render core (card §3 forbids contract changes without their own card). Drag UI without a commit channel = no-op UX — not attempted. Card §F7 carries evidence + the user-owed un-skip decision (own contract card vs drop). **F8 UNAFFECTED** (rides existing `/format` + layout-knob mirrors). Suite 2032/1 pre/post (no code). Ops: github.com unreachable all session — F6 + session-20 pushes PENDING. **NEXT lane: F8 batch layout updates.**
- **LOOP LANE F6 — DISCOVER STAGE (PENDING BRANCH) SHIPPED 2026-12-13 (session 19, branch `product-refinement-f6`):** the S6a eval verdict is EVAL-PENDING (user-supervised GPU session; loop never runs the inference), so per card §F6 the studio Discover stage ships the HONEST STATUS PANEL (`DiscoverStage.tsx`: what discovery is — Option A re-ranks the EXISTING M4 corpus, advisory + rank-limit; D-S6a-1…5; eval bar G1–G5; EVAL-PENDING + reason; BLOCKED.md + `studio-discovery.md` §6–§8 unblock pointers) with ZERO backend surface (D-F6-1…3 spec-first; contract-frozen pins fence `api.ts`/`uimutate.py`/`routes.py` against premature `discovery` wiring — the BUILD sub-step ships only on GO); discover stub REMOVED (S7 pin re-aimed; STUBS now empty). 8 red-first pins; suite **2032/1**, CDP 15/15 first run; review 0 hard / 2 judgements. Key commits `a80e0de` → `c6b1d74`, merged + pushed. **BLOCK RECORDED: S6a EVAL+BUILD skip entry stands.** **NEXT lane: F7 Reframe manual crop fine-tuning.** Prod pre-restart until user runs `clipwebrestart`.
- **LOOP LANE F5 — CANDIDATES STAGE: THE REGISTRY INSIDE THE STUDIO SHIPPED 2026-12-13 (session 18, branch `product-refinement-f5`):** the studio envelope (`GET /api/ui/jobs/{id}/studio`) gains ONE ADDITIVE `registry` field built by the EXACT SAME `routes.candidate_registry(app, job_id)` helper the job-detail envelope calls (D-F5-1 — one artifact reader, parity pin, zero new endpoints AND zero new fetch families; additive optional `registry?` on `UiStudioEnvelope` + `refined?` on `UiRegistryRow`, stale server degrades honestly). `components/CandidatesStage.tsx` (D-F5-2/3): GlassCard rows, shared `scoreTone`, the job page's EXACT decision vocabulary (parity-pinned copy — `selected`/`suppressed by`/`gated out`/`cut rejected`/`not selected`), NAVIGATION-ONLY (no mutation calls; selected rows deep-link to `#/clip/<id>` through an exact refined-cut→region join ≤0.01 s — a miss or unselected row falls back to the job page), quick-mode score-pill gate (QuietBadge + honest note), zero-is-valid triad (helper note verbatim / designed empty state / caught-up note). Candidates stub REMOVED from StudioPage (the S7 stub-survival pin re-aimed — discover survives until S6b). 14 red-first pins `tests/test_refinement_f5_2026_12_13.py`. Suite **2024/1**, ruff+ban-guard+tsc+build clean, **CDP 16/16 FIRST RUN** on a seeded throwaway server (join click lands on the editor; quick = zero pills; note states honest; 390px clean). Review 0 hard / 2 judgements. Key commits `e482b57` → `fa551d3`, merged `--ff-only` + pushed. Harness lessons: a seed script's long-lived sqlite conn held the WAL write lock across loop iterations while `Database.create_job` SILENTLY swallows "database is locked" (returns False) — seeds must commit per-iteration and assert create_job's return; the force-select word in a tsx COMMENT re-tripped the scanner fence (recurrence). **NEXT lane: F6 Discover — HARD GATE on the S6a eval verdict (user-supervised GPU session; SKIP-record candidate until then).** Prod pre-restart until user runs `clipwebrestart`.
- **LOOP LANE F4 — GPU PAGE: GLASS + VISIBLE PROCESS IDENTITY SHIPPED 2026-12-13 (session 17, branch `product-refinement-f4`):** the identity is a PURE BACKEND function `hostmon.process_label(cmdline, name, max_len=40)` (D-F4-2 — the module that owns the /proc contract gains the pure half; NUL- or space-joined cmdline, first meaningful token, interpreter+script join, dead-pid/empty → driver name verbatim, `…` truncation) surfaced as the ADDITIVE `label` field on every `GET /api/gpu` process row via `_enrich_processes` (zero new endpoints, cached payload never mutated in place, TS type gains optional `label`). GpuPage restyled per D-F4-1: GPU cards / host / occupancy / admin power form → `GlassCard` (notices keep the bordered treatment; the no-GPU empty state moved too — it reads as a surface), per-file `btnCls` glass-ctl buttons, glass select + `PillInput` watts input, h1 convention + `data-role="gpu-page"`/`"gpu-process-label"`. Rendering is INLINE `p.label ?? p.name` (D-F4-3) with the full cmdline as tooltip; behaviour-identical fence (D-F4-4) incl. occupancy semantics. 16 pins red-first `tests/test_refinement_f4_2026_12_13.py` — the pure-function pins are REAL behaviour tests. Suite **2010/1**, ruff+ban-guard+tsc clean, **CDP 14/14** on a throwaway server with REAL `nvidia-smi` (the strata pid gave a REAL live row: inline label `strata`, driver name = long path, cmdline in tooltip). Harness lessons: versioned interpreter names (`python3.11`) exposed the interpreter gap in the CDP launcher itself (pin-first fix `python*` prefix); CDP caught a REAL 390px overflow — fixed pid/user/MiB columns escaped the card, user column collapses below `sm` (S2d law), control probe isolated the route. Key commits `de333fb` → `22f874e`, merged `--ff-only` + pushed. **NEXT lane: F5 Candidates stage: registry inside the studio.** Prod pre-restart until user runs `clipwebrestart`.
- **LOOP LANE F3 — GLASS UNIFICATION: OUTBOX + USERS SHIPPED 2026-12-13 (session 16, branch `product-refinement-f3`):** the R4-era `PostsPage` + `UsersPage` containers → S0 `GlassCard` (D-F3-1 — notices keep the small bordered treatment, D3 precedent; GlassPanel/GlassTabs N/A — no tabs/panel on these pages); buttons → the ONE established glass-ctl material (`glass-ctl … rounded-r1 border-glass-edge bg-glass-2 glass-surface-strong`, CaptionsStage/ExportStage precedent — per-file copy, shared-export extraction is a recorded follow-up); add-form text inputs → `PillInput`, role selects glass at native density (D-F3-3); h1s → the new-page convention `text-2xl font-medium tracking-tight` + `data-role="posts-page"`/`"users-page"` CDP hooks (D-F3-4). Behaviour IDENTICAL (D-F3-5, pinned): endpoints, 5 s non-terminal poll gate, busy gating, TERMINAL set, m10-5 retry surface, admin-denied branch, ClipPostingPage two-step LIVE confirm (NOT restyled — scope-fenced by a pin). 10 fence pins red-first (`tests/test_refinement_f3_2026_12_13.py`). Suite **1994/1**, ruff+ban-guard+tsc clean, CDP 21/21 seeded (computed blur, cancel/add/remove end-to-end, both themes, 390px); review 0 hard / 2 judgements. Key commits `ec591cb` → `e4c32e2`, merged `--ff-only` + pushed. Its NEXT pointer is superseded — F4 shipped (see above). Prod pre-restart until user runs `clipwebrestart`.
- **LOOP LANE F2 — PROJECTS OPEN THE STUDIO SHIPPED 2026-12-13 (session 15, branch `product-refinement-f2`):** ProjectCard (grid) + JobRow (list) PRIMARY click/title → `#/job/<id>/studio` through ONE named `primary` var (grid/list parity); QC/job-detail stays an explicit "QC / job detail" secondary — retirement gate honoured + pinned (JobDetailPage + `#/job/<id>` route untouched; its retirement is a separate user-validation lane); the old "open studio →" link ABSORBED into the primary (pinned absent); Home recent-project cards re-aimed per card §0.2 (Home stays routing/recency-only). No D1 pin needed re-aiming (verified — defensive clause). 7 fence pins red-first (`tests/test_refinement_f2_2026_12_13.py`). Suite **1984/1**, ruff+ban-guard+tsc clean, CDP 13/13 seeded; review 1 hard (nested `<a>` first draft — fixed in-lane) / 1 judgement + 2 flagged additions. Key commit `30413c0`, merged `--ff-only` + pushed. Harness lessons: project cards sort NEWEST-FIRST (probe by title text); `pkill -f` self-match trap recurred (kill by PID). **NEXT lane: F3 Glass unification: Outbox + Users.** Prod pre-restart until user runs `clipwebrestart`.
- **LOOP LANE F1 — HOME DE-DUPLICATION SHIPPED 2026-12-13 (session 14, branch `product-refinement-f1`):** the D2-absorbed Needs-you jobs list REMOVED from `HomePage.tsx` (Projects owns job lists; Home = act-now/recency surface) — the attention signal survives as a quiet header count chip ROUTING to `#/projects?filter=attention`, landing on the PRE-FILTERED view via the sanctioned `?filter=` deep-link (`App.tsx` routes the query form; `ProjectsPage` seeds + validates it against the FILTERS vocabulary, unknown key → all; `Sidebar` stays active); three-purpose contract RECORDED (product-refinement card §0.1 + `clipper-ui/SKILL.md`) + 7 fence pins red-first (`tests/test_refinement_f1_2026_12_13.py`; D2 pins re-aimed, not deleted). Suite **1977/1**, ruff+ban-guard+tsc clean, CDP 17/17 seeded; review 0 hard / 1 judgement + 1 flagged addition. Key commit `13fa695`, merged `--ff-only` + pushed. Harness lessons: probe recipe cards by `data-role="recipe-card"` + absence of action words (NewJobForm carries its own buttons); no `sqlite3` CLI on this box (seed via python). **NEXT lane: F2 Projects → studio direct open.** Prod pre-restart until user runs `clipwebrestart`.
- **LOOP LANE D3 — ASSET LIBRARY SHIPPED 2026-12-12 (session 12, branch `dashboard-evolution-d3`):** D-D3-1…4 spec-first in `docs/spec/dashboard-evolution-2026-12-12.md` — the ONE new read-only `GET /api/ui/assets` (uispa.py; `type` ∈ all/source/proxy/clip/thumbnail/caption + `q` + `sort` ∈ recent/oldest/largest; 422 on unknown vocabulary) over DISK-TRUTH rows (db/artifacts = census, `stat` = existence vote; db-claims-rendered + file-gone → `exists:false`; never-rendered clips emit NO row; exports = additive `exported` flag on clip rows, never separate assets; source `url` only under the data root) + `AssetLibraryPage` replaces the D0 stub (ONE fetch, client-side chips-with-counts/search/sort per D-D1-4; explicit-column grid; lazy `preload=none` previews w/ thumbnail poster; captions listed-never-previewed; G7 download anchors; missing → QuietBadge). 12 pins, suite **1970/1**, CDP 18/18 — CDP caught + fixed an inverted client sort comparator (`59cfb85`). Harness lessons: smoke servers need `CLIPPER_WEB_AUTH=0` (repo config.yaml is auth:true); unrendered-clip seeds must not carry thumbnail/caption artifacts; `pkill -f` must not match the launcher's own cmdline. **PHASE D OF THE LOOP QUEUE COMPLETE — all lanes checked; NEXT: await user direction / new card.**
- **LOOP LANE D2 — HOME PAGE SHIPPED 2026-12-12 (session 11, branch `dashboard-evolution-d2`):** D-D2-1…5 spec-first in `docs/spec/dashboard-evolution-2026-12-12.md` — `#/` reworked into the REAL Home and `pages/JobsPage.tsx` DELETED (D-D1-1's absorption point): Create panel = the EXISTING NewJobForm reused + Needs-you via the SHARED JobRow module (quiet-when-idle); quick-start recipe cards read `lib/recipes.ts` (ONE list) and drive the panel via a nonce `recipeRequest` prop into the form's single `applyRecipe`; recent clips = THE ONE additive `recent_clips` field on the existing `GET /api/ui/jobs` (cap 8, rendered-only, accumulated inside the per-job `_clip_rail` read — zero new endpoints/extra I/O; quick keeps mode so the client never dresses the 0.0); recent projects ≤4 read-only; stats client-side; `scoreTone` moved to `components/bits.tsx` (one copy). 11 pins, suite **1958/1**, CDP 15/15; review 0 hard. Harness lessons: placeholder ≠ innerText; seeds need DB clips rows for counts; recency = newest first (cap drops oldest). **NEXT lane: D3 Asset Library.**
- **LOOP LANE D1 — MY PROJECTS PAGE SHIPPED 2026-12-12 (session 10, branch `dashboard-evolution-d1`):** D-D1-1…5 spec-first in `docs/spec/dashboard-evolution-2026-12-12.md` — `#/projects` upgrades from the D0 jobs-list alias to a dedicated ProjectsPage (grid default/list, persisted toggle `clipper.ui.projectsview`; client-side search title/client/niche; filter chips all/needs-you/in-flight/done/failed — unknown states never invisible; sorts newest/oldest/most-clips) while `#/` stays the UNCHANGED JobsPage until D2; LANE-TIME VERIFICATION found `client` MISSING from `GET /api/ui/jobs` (jobs table has the column) → ONE sanctioned additive field on the existing single-pass SELECT, NO per-status clip-count map; JobRow/ClipThumbs/job-actions/runq-summary extracted wholesale into `components/JobRow.tsx` (ONE behavior copy; P5c/S2d pins re-aimed there). 12 pins, suite **1947/1**, CDP 24/24; review 0 hard / 2 judgements (card §D1 lane outcome). Harness lessons: CDP needs FRESH seed + FRESH browser profile; probe the real DOM contract. **NEXT lane: D2 Home page.**
- **LOOP LANE D0 — DASHBOARD SIDEBAR IA / NAV REFRESH SHIPPED 2026-12-12 (session 9, branch `dashboard-evolution-d0`):** D-D0-1…4 spec-first in `docs/spec/dashboard-evolution-2026-12-12.md` (card lives at `docs/spec/`, NOT `cards/`) — full nav grammar (Create: Home/My Projects/Asset Library · Post: Outbox · System admin: GPUs/Users) with honest interim routes (`#/projects` = jobs-list alias until D1; `#/assets` = under-construction stub until D3; `#/` redirect-free = D2's future Home) + identity chip on the EXISTING `/api/ui/me` fetch (nothing fabricated) + section headings expanded-only + back-links re-aimed + fake-Opus-items fence. 9 pins, suite **1935/1**, CDP 20/20; review 0 hard / 3 judgements (card §D0 lane outcome). **NEXT lane: D1 My Projects page.**
- **LOOP LANE C4 — SOCIAL O2 OUTBOX DESIGN PASS SHIPPED 2026-12-12 (session 8, branch `social-o2-outbox-design`):** D-O2-1…4 spec-first in the social-posting card — audit surface = SPA `#/posts` + `#/clip/{id}/posting` within the established bg-card vocabulary (glass = studio paradigm; compliance findings recorded as unchanged: poll gate, no inline handlers, tablewrap, server-side redaction, 10px floor, ≥40px at the P4 125% scale). Shipped: title/description override fields on the posting sheet through the UNCHANGED m10-13 `PostingOverrides` channel on BOTH enqueue mirrors (empty = no override; bulk applies them everywhere — the skill's O2 BACKLOG closed); outbox headline counts `N posts · K pending` (`data-role="outbox-counts"`, hidden when empty) + published-row external links via `platform_post_id` (http(s) only, noopener); exactly one primary per page (bulk dry-run demoted, behavior untouched). 8 pins, suite **1926/1**, CDP 11/11 + post-run DB proof (overrides carried through the bulk enqueues); review 0 hard / 2 judgements (card §O2 status). Harness lesson 5th recurrence: CDP innerText reflects CSS uppercase — lowercase probes. **PHASE C COMPLETE — NEXT lane: D0 sidebar IA / nav refresh (dashboard-evolution card).**
- **LOOP LANE C3 — SOCIAL O1 POST-TO-ALL SHIPPED 2026-12-12 (session 7, branch `social-o1-post-to-all`):** spec-first D-O1-1…4 in the social-posting card §O1 BEFORE code — ONE delegation-only shared half `posts.enqueue_all_post` (clip eligibility checked ONCE via pure `posting.is_eligible` = one 422 zero rows, then the UNCHANGED `post_worker.enqueue`+`process_due` per platform; UNIQUE guard ⇒ re-clicks are `skipped` never failures — pre-read shapes the response only; bulk LIVE = the same two-step `live_confirm == clip_id` failing CLOSED before any row; post-lock contention = honest "queued, processing deferred") + mirror `POST /api/ui/clips/{id}/post-all` (delegates; existing JSON dispatcher) + additive `format`/`format_warning` on the posting envelope (pure `posting.format_warning` — LANDSCAPE-ONLY per the Y2 lesson, `None` otherwise, never blocking) + `BulkPostSection` & landscape warning banner on `ClipPostingPage` — individual per-platform controls UNTOUCHED (user requirement). 11 pins, suite **1918/1**, CDP 13/13; review 0 hard / 2 judgements (card §O1 status block). Harness lessons: CDP `innerText` reflects CSS `uppercase` — lowercase probes; smoke seeds must be FRESH (post rows survive a re-seed → UNIQUE-guard skips read as false failures). NEXT lane: **C4 social O2 outbox design pass**.
- **LOOP LANE C2 — P5d GPU-PAGE OCCUPANCY SHIPPED 2026-12-12 (session 6, branch `multigpu-p5d-2026-12-12`):** new `src/clipper/occupancy.py` — pure `coarse_for_fine`/`stage_attribution`/`parse_gpu_indices` + I/O `collect_occupancy` (attribution from ONE vocabulary: `worker.GPU0_COMPUTE_STAGES` → GPU0+serialized, `cfg.llm.gpu_index` → scoring, `cfg.render.gpu_indices` → the WHOLE per-clip pool, everything else CPU = honest empty; fine→coarse via `worker_plan.ALL_STAGE_SPECS`); `worker.gpu0_lock_held` non-blocking probe (locks stay in the lock lane); additive `occupancy` `{jobs, gpu0_lock_held}` on the EXISTING `GET /api/gpu` envelope (D-P5d-1…3, zero new endpoints, per-request OUTSIDE the 1 s driver cache, `null` only on collection failure); `#/gpu` occupancy panel (`data-role="occupancy"`, quiet-when-idle, gpu0 compute-active badge, stranded rows labelled "stale — no run lock held" — flock-is-truth liveness) + per-GPU-card clipper annotations. 12 pins, suite **1907/1**, CDP 13/13 on a seeded 3-GPU fixture server with held flock handles; review 0 hard / 3 judgements (card §P5d lane status). Lesson recorded (harness-side): seeding DB rows BEFORE `create_app` trips the startup `reconcile_orphaned_runs` — seed AFTER app creation in smoke scripts. NEXT lane: **C3 social O1 post-to-all**.
- **LOOP LANE C1 — P5c MULTI-JOB DASHBOARD AWARENESS SHIPPED 2026-12-12 (session 5f, branch `multigpu-p5c-2026-12-12`):** `RunQueue.snapshot()` (`{slots, running, pending, busy}` under the state lock; `_running` narrows the enqueued set to worker-pulled jobs) + additive `runq` on the EXISTING `GET /api/ui/jobs` envelope (D-C1-1…3 recorded in the multigpu card BEFORE code; `null` when unwired, zero new endpoints). JobsPage: queue summary line (`data-role="runq-summary"`, NOTHING when idle per M12-5), per-row derived state — "starting" / "waiting for a slot" badges, RUN hidden while enqueued (honest RunBusy-409 avoidance), "pipeline running" tooltip naming the slots; stale "one job at a time" copy corrected (P5b made `max_concurrent_jobs` the truth); poll trigger `dbBusy || runq.busy`. QC-mutation-lock overlap RECORDED-not-fixed (lock-model change = its own lane, card §5 residual). 6 red-first pins, suite **1895/1**, ruff+ban-guard+tsc+build clean, **CDP 19/19** (real RunQueue + fake gated run_fn: RUN A/B → slots filled → RUN C waiting → drain hand-off → line gone → RE-RUN → 390px → console clean; one mid-session console failure = orphaned chrome from a crashed harness run, not the product). NEXT lane: **C2 P5d GPU-page occupancy**.
- **LOOP LANE B8 — STUDIO S7 SHIPPED 2026-12-12 (session 5e, branch `studio-redesign-s7`):** the EXPORT stage closes the unified studio workflow — `ExportStage.tsx` (rendered-clip hero, format-derived aspect via the shared `ASPECTS`, level-3 action bar over EXISTING mirrors only: download `?download=1` / Post… deep-link to the R4 posting sheet / re-render / QC approve-reject; honest platform status — yt LIVE-PROVEN, tiktok/ig PENDING user credentials; zero-is-valid states) + additive studio-envelope export fields `video_url`/`thumbnail_url`/`duration_s`/`platforms` (D-S7-1…3 in the card, zero new endpoints). V4 absorbed; **retirement (editor redirect/deletion) is user-GO gated and NOT done**. 9 pins, suite **1889/1**, ruff+ban-guard+tsc+build clean, CDP 23/23 (workflow walk around the skipped Discover stage). **PHASE B of the loop queue is COMPLETE — NEXT lane: C1 P5c.**
- **LOOP LANE B7 SKIP 2026-12-12 (session 5d, branch `loop-b7-skip`, docs-only):** S6b (Experience A discovery stage) checked off in the loop queue as "skipped per S6a status — EVAL-PENDING" (un-skip condition: GO → S6a BUILD first then S6b; NO-GO → permanently skipped; record in the studio card §S6b item 14 + BLOCKED.md). No code. Suite 1880/1 unchanged. NEXT loop lane: **C1 P5c multi-job dashboard awareness**.
- **STUDIO-REDESIGN S6a PARTIAL 2026-12-12 (session 5c, branch `studio-redesign-s6a`, loop lane B6, docs-only):** ClipAnything discovery INVESTIGATION shipped as **`docs/spec/studio-discovery.md`** — re-rank the EXISTING M4 candidate corpus (decisions D-S6a-1…5: advisory degrade-to-absent stage; one latest-pass `discovery.json` per job; additive studio-envelope `discovery` field, zero new endpoint families; eval bar G1–G5 FROZEN before any run) + contract draft (`DiscoveryEntry`/`DiscoveryArtifact`, new `DISCOVERY_SYSTEM` prompt plan) + latency estimate + the 4-prompt eval protocol. **EVAL+BUILD are user-supervised-session work** (strata holds all 3 GPUs + the runtime's `MIN_FREE_VRAM_MIB=12000` guard fails everywhere; handoff in BLOCKED.md + doc §6–§8; `gemma4:12b` already in the model store). NO code written; S6b hard-blocked on the eval verdict.
- **VIDEO-EDITOR V0 SHIPPED 2026-12-12 (session 4f, branch `video-editor-v0`, loop lane B1 — PHASE B started):** window→clip backend core + dedicated per-clip format mirror. Decisions **D-V0-1…D-V0-5** dated in `docs/spec/cards/video-editor-2026-12-11.md` BEFORE code: registry bypass (quickclip semantics, `weighted_score = 0.0`, provenance via the EXISTING `forced`/`force_reason` channel); STRICT 30–180 s gate via `overrides.effective_cut(legacy_ok=False)` (rejected window writes NOTHING); Q4 already shipped the format apply-half — V0 added `POST /api/ui/clips/{id}/format` + additive `format` on the clip-rail row, NOT a rebuild. New: `qc_actions.create_clip_from_window` (force-select lockstep core) + `mutations.apply_window_clip`/`apply_clip_format` + mirror `POST /api/ui/jobs/{id}/clip-from-window`. 20 pins, suite 1809/1, ruff+ban-guard clean; review 0 hard / 3 judgements (card). Card lanes: V1 absorbed-into-S2 (SHIPPED), V2/V3/V4 → S4b/S4a/S7. **NEXT: loop lane B2 = S4a reframe backend** (per D-V0-3 studio regions don't carry `format` yet).
- **UI-RETIREMENT T3 SHIPPED 2026-12-12 (session 4e, branch `ui-retirement-t3`, loop lane A5 — PHASE A of the loop queue COMPLETE):** video-behind-the-glass. HARD perf gate run FIRST → decision **D-T3-1** (dated, `docs/spec/liquid-glass.md`): full-screen CSS blur over the animating video = NO-GO (14 fps @1080p software rasterizer, test-fenced); no-blur recipe = GO (≥52 fps every profile). `StudioAmbient.tsx`: fixed `-z-20` ambient proxy layer below the S1 washes (muted/looped, same URL as the player = one deduped media resource, `bg-env/60` veil); reduced-motion/hidden-tab = poster-frame rest; studio-only; backend untouched. 8 pins, suite 1789/1, CDP 12/12. Card items left are user-dependent: T2 (c) user findings, T2 (d) htmx remnants (user OK).
- **UI-RETIREMENT T2 item (b) SHIPPED 2026-12-12 (session 4d, branch `ui-retirement-t2ssd`, loop lane A4, docs-only):** NVMe write-discipline audit — verdict **NO ACTION** (knob unbuilt per the card's own rule). Probed facts: NVMe `/`+`/tmp` vs HDD sda1 data root confirmed; every clipper production write already on the HDD (atomic-write helpers use `dir=<job dir>`; DB/artifacts/sources/web.log/audit.log all under `/mnt/rai-storage/clips`); the ONE NVMe leg — Starlette 1.10 multipart spool → `/tmp` for uploads >1 MB — never exercised in prod (zero uploads; 4 GB cap), and the future one-liner fix (`tempfile.tempdir` redirect, probe-verified on this host's Python 3.11) is recorded in the card. journald 225 MB system-wide = noise (root-owned). /tmp 2.9G = dev artifacts (user cleanup candidates). Suite 1781/1 unchanged (no code). Card T2 items (c) user findings / (d) htmx remnants + T3 remain.
- **UI-RETIREMENT T2 item (a2) SHIPPED 2026-12-12 (session 4c, branch `ui-retirement-t2hook`, loop lane A3):** the auto-burned hook overlay is GONE — dated decision **M7i-1** in `docs/spec/m7.md` (committed BEFORE code); `captions.words_to_ass` emits no Hook style/Dialogue event for ANY `FormatPreset`; `plan.hook_overlay` stays as metadata DATA (studio S5 opt-in); `cfg.clips.hook_overlay_duration` kept but no longer consumed; `ass_to_events` stays legacy-tolerant (old `captions.ass` files with hook events still parse/render-as-burned). m9-11 `hook_enabled`/`burn_in` hook-drop in `rerender._ass_text` is a documented no-op now. 7 pins + 5 files re-aimed (C1 frozen snapshot updated BY DECISION); render assay: top band 0 px vs 35,500 px legacy control. Suite 1781/1. Card T2 items (b) SSD (now shipped, NO ACTION) / (c) user findings / (d) htmx remnants — (b) done in lane A4.
- **UI-RETIREMENT T2 item (a) SHIPPED 2026-12-12 (session 4b, branch `ui-retirement-t2audio`, loop lane A2):** source-stage audio in the studio player — dated spec decision **D-T2A-1** in `docs/spec/pipeline.md` (player-side synced `<audio>` from `audio.wav`; **M1 UNCHANGED**, `make_proxy` keeps `-an`); studio envelope `GET /api/ui/jobs/{id}/studio` gains additive `audio_url` (null = zero-is-valid, served over the existing `/media` route); `VideoPreview` gains an OPTIONAL `audioSrc` companion `<audio data-role="source-audio">` (snap on play/seeked, playbackRate mirrored, drift-resnap >0.25 s — event-driven); R3 editor untouched. 8 pins, suite 1775/1, CDP 12/12 on a REAL ingested throwaway job. Card T2 items (a2)/(b)/(c)/(d) remain.
- **UI-RETIREMENT T1a SHIPPED 2026-12-12** (session 3u, branch `ui-retirement-t1a`, not merged at ship): the classic Jinja/HTMX GET UI is DELETED — the React SPA at `/ui` is the entire UI; only `/`→307→`/ui`, login, error pages, `/media`, `/api/fonts|styles` remain server-rendered. Classic POST lanes survive until the `T1mirror`/`T1b` lanes (SPA still calls `/jobs/new`, `run|rerun`, `stop`, `tasks/{id}/cancel`, `/jobs/upload` — gaps G1–G6, plus new finding G7: no SPA download anchors). Suite 1676/1 (−284 retired classic pins), CDP 18/18. Card: `docs/spec/cards/ui-retirement-2026-12-12.md`; facts in `clipper-ui` SKILL.md §T1a. **(UPDATE session 3y: G1–G7 ALL CLOSED by T1mirror — see the 3y addendum below; classic POST routes await T1b.)**
- **M0–M8 COMPLETE** (M7 incl. M6f `face_follow`, M6g track bridging, M7g `Dialogue:` case fix, M7h karaoke double-copy fix; M8a contracts/plan/DB helpers; M8b worker loop + CLI; M8c real M1–M7 stage wiring via `worker_stages.py`) — **977 CPU tests green, `pytest -m "not gpu"` → 977 passed + 1 GPU oracle deselected (suite wall ~15s on this host), ruff clean**. Full history: `AGENTS.md` tail.
- **M9 DESIGN DECISIONS RECORDED 2026-12-01** (authoritative: `docs/spec/m9.md` `## Decisions` — m9-1 … m9-11; contract mirror in `docs/spec/contracts.md`) — typed per-clip `caption_overrides`/`layout_overrides`, manual trims (hard 15–75s), fc-scan font family inventory, force-select without LLM, rerender dirty-set + `final.v<N>.mp4` history (retain 3), metadata regen via M5c path, stack **FastAPI+Jinja2+HTMX in `src/clipper/web/` (new deps approved: fastapi/uvicorn/jinja2 — INSTALLED in `.venv` + `pyproject.toml` since M9f; HTMX is a VENDORED static asset `static/htmx.min.js`, not a pip package)**, 4-layer provenance resolver, two-tier preview, platform safe zones + burn-in modes. **SHIPPED COMPLETE through M9g (2026-12-03 — detail in AGENTS.md/specs):** M9a contracts/assets, M9b pure resolvers (`src/clipper/overrides.py`), M9c asset I/O + `job_overrides` persistence + `build_font_inventory` + installer wiring, M9d QC actions (`src/clipper/qc_actions.py` + `src/clipper/adapters/qc.py`; CLI `approve`/`reject`/`export JOB`/`force-select CAND [--reason]`, NO LLM/render, immutable artifacts, one worker lock per mutation), **M9e rerender + preview (`src/clipper/rerender.py`: `rerender_clip` dirty-set matrix (caption-only reuses mezzanine/audio; trim re-renders media; `--relayout` re-runs `run_layout(clip_id=...)`) + `final.v<N>.mp4` history (retain 3) + `final.mp4` copy + `plan_snapshot` before-state (m9-12) + `preview_frame` (m9-10 Tier 2 via additive `RenderAdapter.preview`); CLI `clipper rerender CLIP [--relayout] [--cpu-render]` / `clipper preview CLIP --at T`; m9-12 additive `RenderVersion.plan_snapshot: ClipPlan|None` (models + `model_rebuild` in `clipper.models`)), **M9f web stack READ-ONLY (m9-7) — `src/clipper/web/`: `create_app` FastAPI factory + GET-only pages (jobs / job detail / clip detail / candidate registry) + read-only `/api/fonts`, `/api/styles` + Range-capable `/media/{path}` under the data dir (`safe_join` rejects raw + `%2e%2e` traversal; Starlette `FileResponse` → 206 for `<video>` seek) + `clipper web [--host] [--port]` CLI (default `127.0.0.1:8000`; NO auth in v1 — ssh-tunnel-only: `ssh -L 8000:127.0.0.1:8000 rbilal@rai-server` → `http://localhost:8000`; NO upload endpoint); assets via the M9c loaders with an injectable `assets_dir` (tests use a fixture tree); per-request DB connections so WAL readers never block the CLI writer; 977 passed (not gpu), ruff clean; M9f-POSTCHECK 2026-11-28: live boot on real job `7d187d98…` (2 clips) verified — all GET pages 200 with real clip/candidate/provenance data, media 206 + byte-exact seek, traversal 404, zero-state preserved (977 passed, ruff clean)** + **M9g MUTATION PASS (m9-7 deferred half; m9-6 metadata regen shipped in M9g as well) — `src/clipper/qc_edits.py` service (set_caption_overrides / set_layout_overrides / set_style / set_manual_cut (validate-before-write, 15–75s `effective_cut` bounds), regenerate_metadata (m9-6 batch=1, deterministic fallback, job never fails), batch_preview (phase 1, zero writes) / batch_apply (phase 2, m9-13 snapshot FIRST) / undo_qc (one-step `QcUndoSnapshot`); every mutation under the EXISTING `worker.worker_lock` (contended → `WorkerError` → route 409); `src/clipper/web/mutations.py` POST routes + error→HTTP (WorkerError→409, not-found→404, conflict→409, validation/rerender→422 verbatim; 200+`HX-Redirect` on success, 4xx+`HX-Retarget: #flash` on failure; M9f GET routes UNTOUCHED) + `static/mutations.js` (20 caption knobs + 3 layout knobs + style/font/platform pickers, empty=inherit; batch panel; Tier-1 CSS caption preview; sentence click-select; keyboard shortcuts) + additive model `QcUndoSnapshot` + dep `python-multipart` (Starlette form parsing). 25 new tests; SUITE 1002→1003 passed (not gpu, post-review), ruff clean at tip (see AGENTS.md 2026-12-03 review entry: fixed unescaped-JSON `data-plan`/`data-resolved` attribute that would break on apostrophes in LLM metadata, malformed `</section`, BGR-in-CSS typo in `assToCss`, ruff I001 at tip, Pydantic 2.11 deprecation). M8c is committed on branch `m8c-real-wiring` (parents: M8b `757e3b6` + decisions doc `a8ea706`). Branch precedent: work commits land on long-lived feature tips then surface in `main` — when a card says "branch from main", branch from the actual latest tip and flag it. **M10 (SHIPPED M10a+M10b+M10c+M10d — see the M10 status line above): `docs/spec/m10.md` m10-1…m9 + m10-10 + m10-11 — M10a contracts/posts-table/pure-logic, M10b adapters+credentials, M10c worker+CLI, M10d posting web surface (`src/clipper/web/posts.py`); M10x (platform adapters) REMAINS — own cards.**
- KNOWN pre-existing quirk (M0 code) — **FIXED 2026-11-27** (card `docs/spec/cards/m0-db-init-timeout.md`): fresh `Database(cfg)` init cost ~10s/build on this host (`init_db` held the WAL lock while `set_schema_version` committed from a second connection; both version writes hit the 5s sqlite busy timeout, swallowed by `except: pass`; version row never recorded). Migrations are now recorded on `init_db`'s own connection — fresh init ≈0.02s, version 3 recorded first pass. The `test_faces.py` `sys.modules` landmine (M5 test) was **FIXED the same day** (card `docs/spec/cards/m5-faces-import-hygiene-test.md` — see Environment gotchas).

- **M11 COMPLETE (2026-12-07, branch `m11-url-sources`, spec `docs/spec/m11.md` m11-1…m11-10)** — URL→file→job lane. Dep **`yt-dlp`** (m11-1 USER-APPROVED) lazy-imported by `src/clipper/adapters/download.py` (`YtDlpDownloader` — single video only, ≤ `sources.max_height` (default 1080), merge→mp4, playlists refused; `FixtureDownloader` for tests; typed `SourceError`/`SourceDownloadError`). Service `src/clipper/sources.py`: `validate_source_url` (`SourceValidationError`, http(s)-only) → under `worker.worker_lock` (contended → `WorkerError`) → download to `cfg.sources.dir` (`SourcesConfig`: dir + max_height; default `data/sources/`) → **reuse `stages.ingest.run_ingest` unchanged** (`DownloadedSource` contract, `models/m11_models.py`). Web `src/clipper/web/sources.py`: `POST /jobs/new` (url/client/niche) same HTMX contract as M9g/M10d (200+`HX-Retarget`-free `HX-Redirect: /jobs/<id>` on success; SourceError/StageError→422; WorkerError→409 — redacted flash) + jobs-page panel (Runway-classes-only, URL field full-width). CLI `clipper download --url --client --niche`. 16 new CPU-only tests (`tests/test_m11_sources.py` — all via `FixtureDownloader`/`FixtureMediaAdapter`, zero real network); suite **1137 passed** (not-gpu subset of the 1138; the one failure is the PRE-EXISTING `test_faces.py` GPU-oracle env issue — onnxruntime-gpu on this GPU-less host, faces untouched by M11), ruff clean. Live-verified 2026-12-07: real `clipper download` of a 19-second YouTube video → 465 KB mp4 in `data/sources/`, job `queued` with all 4 ingest sub-stages `completed`, dashboard panel + job card rendered, 422 flash redacted. Execution stays CLI (`clipper run <job>` — m11-7). **SUPERSEDED by M12** — the dashboard CAN now run the pipeline too (user chose this; `clipper run` remains the CLI entry and both share the same `worker.run_job` path).  **JS-runtime fix (2026-12-07, branch `m11-ytdlp-js-runtime`, spec m11-11 — SUPERSEDES the old "install deno" note):** yt-dlp's YouTube extractor needs a JS runtime and defaults to deno-only; this host has node v22, no deno. `SourcesConfig.js_runtimes` (default `["node"]`) + `SourcesConfig.remote_components` (default `["ejs:github"]` challenge solver) are threaded into the `YoutubeDL` opts by `YtDlpDownloader`; empty lists omit the param (yt-dlp defaults). Config defaults in `config.py` are authoritative — `Config` never reads `config.yaml`. 11 tests in `tests/test_m11_js_runtimes.py`; live-verified (no warning, 97 formats on a recent video).

## Layouts and tracking (M6f/M6g — do not regress)
- Layout precedence: `facecam > split_screen > face_track (≥0.6 persistence) > face_follow > center_crop` (`layouts.decide_layout`).
- `face_follow` (M6f): the face-stabilized zoom — same dynamic sendcmd+`crop` mezzanine path as `face_track` (`DYNAMIC_CROP_LAYOUTS` shares both), milder pan law `FOLLOW_EMA_TAU_S=0.5` / `FOLLOW_DEAD_ZONE=0.10` / `FOLLOW_MAX_PAN_FRAC_PER_S=0.40` (face_track keeps M6d: 0.8/0.20/0.30). Faceless `face_follow` → STATIC centered window, never raises. Knobs: `faces.face_follow_enabled` (default true), `faces.follow_persistence_min` (default 0.3) — both config + per-run, dashboard-ready.
- **Detection bar is global 0.6; per-run override is `scripts/layout_job.py --score-threshold`** (applied to `cfg.faces` before `get_face_detector`). The TED review footage needs `--score-threshold 0.5` (YuNet best score/frame ~0.50 there).
- Tracking flow: `associate(greedy-IoU, max_gap_frames=3)` → **`bridge_tracks` (M6g: merges segments with gap ≤ 1.0s and centroid dist ≤ 0.30 — spotty-but-real detections become one track, so `face_track` ≥ 0.6 fires where only `face_follow` did)** → `summarize` (fills `dominant_persistence`) → `build_tracks`.
- Diagnosing a bad crop/track: first read the per-clip `layout.json` (`layout`, `layout_source`, `face_track_count`, tracks), then probe raw detector scores on the actual `vision.mp4` frames, before touching any threshold.

## Pending manual GPU verifications (user or supervised session: GPU0 free + PI agent stopped)
1. `cd /home/rbilal/clipper && source .venv/bin/activate && source scripts/cuda_env.sh && python scripts/layout_job.py 7d187d989c2b453f838048b1aa2d1155 --score-threshold 0.5` → expect `layout: face_track` (bridged persistence ≥ 0.6) or `face_follow`, `face_track_count ≥ 1`
2. `python scripts/render_job.py 7d187d989c2b453f838048b1aa2d1155` → regenerates captions (old `data/jobs/…/clips/…/captions.ass` still render doubled/stale until re-rendered)
3. Bench proofs still owed: `python scripts/bench_m6.py <job_id>` (paste into AGENTS.md M6e entry) and `python scripts/bench_m7.py <job_id>` (paste into M7f entry — expected: `peak_gpu0_util > 0`, `nvenc_session_seen: true`, `encoder=h264_nvenc`)
- The user's review job is `7d187d989c2b453f838048b1aa2d1155` (TED-stage, `test_media/ted/ted_x.mp4`) — low-confidence faces (~0.5) are normal there.

## Hardware
- GPU0: RTX 2080 Super — media only (Whisper ASR, NVDEC/NVENC, M6/M7 video work)
- GPU1: Tesla P100-16GB — M5 runtime LLM (`gemma4:12b`)
- GPU2: Tesla P100-16GB — idle; may be used by the coding agent
- CPU: i5-9600KF 6c/6t, 32GB RAM
- P100s have no NVENC/NVDEC. Never assign video encode/decode to them.
- GPUs are often occupied by the user's Ollama (Qwen 3.8:27B). **The PI/coding agent must be stopped before real (non-mock) LLM or GPU-ASR runs** — it competes for VRAM. All in-skill work must be mock/CPU.

## Ollama topology — do not modify the user's service
- Coding agent LLM: Qwen 3.8:27B on the user's existing Ollama `127.0.0.1:11434`, multi-GPU. NEVER change that service, its env, or systemd config (`deploy/*.service` files are reference only — no systemd changes).
- M5 runtime: clipper spawns its own **ephemeral** `ollama serve` on `127.0.0.1:11435` with `CUDA_VISIBLE_DEVICES=1`, reusing the existing model store; `managed_ollama(cfg)` always tears it down (process group, SIGTERM→SIGKILL→port release) on success AND failure. Never restart per clip; `num_ctx` is per request.
- M5 model/options: `gemma4:12b`, `num_ctx=16384`, `num_batch=256`, `temperature=0.1`, `num_predict=2048` (M5a fix: was 1024 — gemma4:12b is a thinking model; client also sends `think=false`, else hidden reasoning eats the whole budget and content comes back empty), `timeout_s=300`, `batch_size=5`, `max_batch_tokens=6000`, context ±10s.
- Tests use MockLLM / monkeypatched factories (`get_llm_client`, `get_adapter`, `get_scene_adapter`) — no network, no GPU, no nvidia-smi.

## Environment gotchas (learned the hard way — do not regress)
- ASR currently defaults to `device="cpu"`, `compute_type="int8"` (faster-whisper/ctranslate2 4.9; `cpu_threads` must be passed, `device_index` must be a real int on CPU). GPU0 cuda:0/float16 only when GPU0 is free.
- scenedetect must be installed `pip install scenedetect --no-deps`; cv2 comes from `opencv-python-headless`. **`opencv-python` (non-headless) is FORBIDDEN** (libGL.so.1 failure). `pip check` false-positive for this pair is expected.
- `adapters/scenes.py` does lazy `scenedetect`/`cv2` imports inside `detect_shots()` so imports stay light.
- `data.json`/artifacts are written in canonical form `model_dump_json(indent=2)` + newline; golden fixtures (`tests/fixtures/m4/candidates.json`) must stay byte-identical.
- **`scripts/cuda_env.sh` is a SUPERSEDED shell ritual (2026-12-06)** — sourcing it still works for manual CLI runs, but is NO LONGER required: `YuNetOnnxDetector.__init__` calls **`clipper.cuda_env.apply_cuda_env()`** (before the lazy `import onnxruntime`), which (a) idempotently prepends the user-local cuBLAS 13 + cuDNN 9 dirs (`$CUDA_LIB_BASE` or the comfy-cli site-packages default → `cu13/lib` + `cudnn/lib`) to `LD_LIBRARY_PATH` and (b) **`RTLD_GLOBAL`-preloads every shared object via `ctypes.CDLL` — the step that actually works on glibc (ld.so parses `LD_LIBRARY_PATH` only at process start; a runtime `os.environ` change is IGNORED by later `dlopen`s — verified on this host)**. Result: the M12 dashboard (`clipper web` → `runsvc` → `worker.run_job`, in-process, zero shell state) runs GPU face detection; fail-loud errors now embed `AppliedEnv.describe()` (dirs/libs preloaded or NONE + fix). Tests: `tests/test_cuda_env.py` + `test_faces.py` wiring test; suite 1166 passed (not gpu), ruff clean. Branch `debug-m12-cuda-env-dashboard`. (Background: GPU0 2080 Super cc 7.5 is the only GPU onnxruntime 1.32's CUDA EP supports; P100s cc 6.0 unsupported.)

- Full suite is ~10s wall on this host since the 2026-11-27 M0 db-init fix (646 tests; before the fix it was ~26 min because every fresh `Database` init paid two 5s sqlite busy timeouts). If a run suddenly takes minutes, something re-introduced slow fixture I/O.
- **NEVER pop a parent package from `sys.modules` in tests** (2026-11-27 rule): the old `test_faces.py` hygiene test popped `clipper.adapters` and re-imported it mid-suite; the fresh package object lost its `.media`/`.llm`/… attribute bindings, so every later string-targeted `monkeypatch.setattr("clipper.adapters.<sub>.<attr>", …)` failed (16 failures on the first M8c full run). Rule: tests may pop/restore only the LEAF modules they assert on; prefer patching the exact module objects a module bound at import (e.g. `worker_stages.media_adapters.get_adapter`). Full details: `docs/spec/cards/m5-faces-import-hygiene-test.md`.

## Acceptance commands — always in venv
```bash
cd /home/rbilal/clipper
source .venv/bin/activate
which python
python -c "import sys; print(sys.executable); assert sys.prefix != sys.base_prefix"
python -m pytest -m "not gpu" -v
python -m ruff check .
```
Paste the outputs as proof. Do not claim done without them.

## Architecture invariants — non-negotiable
- All data contracts live ONLY in `src/clipper/models/`, all with `schema_version=1`; re-exported from `clipper.models`.
- Every stage: typed input → JSON artifact in `data/jobs/<job_id>/` → typed output. Skip only if DB stage `done` AND artifact exists AND `schema_version == 1`. Job goes `queued→running→queued` on success; failure marks stage+job `failed` and raises clean `StageError` (naming the missing artifact AND the milestone/script that produces it).
- All GPU/ffmpeg/network/model I/O goes through `adapters/`. Pure logic in top-level modules (`candidates.py`, `scoring.py`, `selection.py`, `cuts.py`, `sentences.py`, `audio_analysis.py`) — no I/O, unit-testable without GPU/LLM.
- Every adapter has a CPU-only Fixture/Mock. Tests never require GPU, CUDA, live Ollama, model downloads, or root.
- SQLite WAL, stdlib sqlite3, no ORM. One job at a time in v1.
- `Zero clips/candidates is a valid success` at every stage.
- No new dependencies without explicit approval. No sudo, no systemd changes, no model downloads in tests.
- Do not delete user work or revert commits without asking.

## M5 rules (do not drift)
- LLM proposes, code decides. Axes 0–10: hook, payoff, self_contained, emotion, clarity.
- `weighted = 0.30*hook + 0.25*payoff + 0.20*self_contained + 0.15*emotion + 0.10*clarity` (single source: `scoring.weighted_score`)
- Gate (from `cfg.clips.gate.*`): weighted ≥ 7.2, hook ≥ 6, self_contained ≥ 7.
- Target 3, max 5 (`cfg.clips.target_count`/`max_count`). Dedupe temporal IoU > 0.30; backfill from next eligible.
- Cut order (module constants in `cuts.py`): clamp suggested ±8s (`SUGGEST_SLACK`) → sentence snap (1.0) → word padding (−0.120/+0.250) → silence snap (≤0.300) → shot snap (≤0.400) → validate 15–75s LAST; `CutError` carries a specific reason.
- Selection and cuts are pure Python and NEVER call the LLM.
- Metadata is one optional LLM call per batch of selected clips (selected-clip transcripts only, never the full video). Retry then deterministic fallback + warning — metadata failure must NEVER fail the job.
- Batch failure after `cfg.llm.max_retries` rejects those candidates (`reject_reason`), job continues.
- M5 writes DRAFT ClipPlans: `layout=center_crop`, `crop_path=[]`, `status=pending_qc`; `clip_id = f"{job_id}-clip{n:02d}"`. M6 fills layout/crop_path.
- Scoring prompt is `prompts.py::SCORING_SYSTEM` (canonical) mirrored verbatim in `docs/spec/scoring_prompt.md` — change both together only per spec decision.
- `scripts/score_job.py --mock` / `select_job.py --mock` are deterministic wiring tests only — never a real judgement.

## M6/M7 rules (complete — changes need spec decisions; see Session pattern above)
- **`scripts/layout_job.py` no longer requires `source scripts/cuda_env.sh` first** (2026-12-06 — `clipper.cuda_env` is applied in-process by the detector; see Environment gotchas). Real (non-mock) inference still requires GPU0 to be free enough (VRAM guard) and, per standing rules, non-mock GPU/LLM runs need the user's other GPU work stopped.
- Production path uses GPU0 (2080 Super) for all video decode/encode; NVDEC decode, NVENC encode (mezzanine + final), GPU crop/scale/composite where supported. No libx264 production path; CPU fallback only behind an explicit debug flag.
- Face detection via onnxruntime-gpu (YuNet/SCRFD-class) at 30fps minimum (native if lower). 3fps crop paths are forbidden. Use a 30fps vision proxy or source, not the M1 15fps proxy. `crop_path` at native video fps.
- Must include benchmark proof: decode fps, inference fps, render fps, GPU utilization, NVENC session in nvidia-smi, render time per clip.

## No-drift rules
- Follow the task card exactly; do not implement the next milestone; do not change constants, contracts, prompts, or config defaults of complete milestones.
- If a spec is ambiguous: choose the simplest boring option, document it in the milestone spec, note it in the report/AGENTS.md. (Examples of open judgment notes live in `docs/spec/m5c_status.md` — do not "fix" them without a spec decision.)
- If blocked after 3 attempts: write `BLOCKED.md` (what you tried, evidence) and stop.
- If a harness/PI generation timeout threatens: split the task into smaller chunks (the M5c pattern: audit → selection pure → cuts pure → metadata → stages → tests) instead of retrying one giant prompt.

## Task card template (expect incoming tasks in this shape)
```
Task: <milestone> — <scope>.
Continue "clipper". <previous milestone> is complete.
Read first: AGENTS.md, docs/spec/<relevant>.md, <listed files>.
Create branch <branch>.
Do NOT implement <next milestone>.
VENV — MANDATORY:
  source .venv/bin/activate
  which python
  python -c "import sys; print(sys.executable); assert sys.prefix != sys.base_prefix"
Dependencies: <allowed / none>.
BUILD: <numbered steps>.
TESTS: <CPU-only list>.
ACCEPTANCE:
  source .venv/bin/activate
  python -m pytest -m "not gpu" -v
  python -m ruff check .
Update AGENTS.md progress. Paste outputs. STOP after <milestone>.
```

## Definition of done
- Acceptance commands pass in the venv (test count + ruff pasted as proof)
- New/changed constants recorded in the milestone spec; contracts mirrored in `docs/spec/contracts.md` where applicable
- `AGENTS.md` progress updated + `docs/spec/milestones.md` status line updated
- **This skill (`SKILL.md`) updated if anything long-lived changed** (status, scripts, layouts, known-good facts) — and note: if `AGENTS.md`'s tail is dated later than this skill, `AGENTS.md` + the specs win over this skill; fix this skill during the session
- Scope respected (no next-milestone work); work committed on the task's branch
- Zero GPU/network requirements in any new test
- **M12 COMPLETE (2026-12-07, branch `m12-dashboard-run`, spec `docs/spec/m12.md` m12-1…m12-8)** — run the pipeline FROM the dashboard (supersedes m11-7). `src/clipper/runsvc.py`: `RunQueue(cfg, run_fn=None)` = ONE consumer daemon thread over a bounded FIFO — `enqueue(job_id, retry)` rejects `RunUnknownJob` (before the queue) and `RunBusy` (in-flight or pending — one job at a time, m12-2); injectable `run_fn` (tests), default `default_run_fn` wraps **`worker.run_job` + `worker_stages.STAGE_RUNNERS`** (EXACTLY the CLI executor, m12-1) on its own per-run sqlite connection (m12-3). Web `src/clipper/web/runs.py` (new lane, `register(app)` BEFORE the parameterized GET routes): `POST /jobs/{id}/run` + `POST /jobs/{id}/rerun` (retry=True — `--retry` semantics) → 200 + `HX-Redirect: /jobs/{id}`; unknown → 404 flash; busy → 409 flash (m12-4). `routes.py` GAIN two READ routes: `GET /partials/joblist` + `GET /partials/jobdetail/{id}` — polling returns PARTIALS (never full pages into regions); the list/head markup lives ONCE in `templates/partials/joblist.html` + `partials/jobdetail_head.html`, `{% include %}`d by the full pages and served by the partial routes (zero markup drift). `web/app.py`: `app.state.run_queue = runsvc.RunQueue(cfg)` + lane registration; the daemon dies with `clipper web` (m12-7 — job left running/failed, rerun works). UI: RUN on `queued`, RE-RUN on `failed`, pulse + "refreshing itself" on `running`; jobs list + job-detail head auto-poll every 2.5 s ONLY while any job is running (m12-5); existing `badge`/`pulse` tokens only, NO new visual language. 14 new CPU-only tests (`tests/test_m12_runsvc.py` 6 — real threads/fake runner; `tests/test_m12_dashboard_run.py` 8 — routes/contract/partial/no-shadowing); suite **1151 passed** (the one failure stays the PRE-EXISTING `test_faces.py` GPU-oracle env issue), ruff clean. LIVE-verified: `POST /jobs/<id>/run` on the 19 s smoke job → real off-thread pipeline run → clean VRAM-guard failure at `scoring` (GPU busy with other work; NOT an M12 defect) → RE-RUN control rendered for exactly that state; unknown id → 404. Invariants: zero new deps, CLI unchanged, M1–M10 code unchanged (M12 only SCHEDULES), `worker.lock` still the single gate for BOTH entry points, zero-is-valid everywhere (a run of ANY source = real work — no `run_id=0` sentinels).

- **2026-12-07 SESSION (branch `perf-ui-ux-2026-12-07`, tip `8f06eb3`) — PERFORMANCE (Phase 1, commit `face162`) + DASHBOARD CONTROLS (Phase 2)** — user audit of the live dashboard produced four explicit asks; ALL DONE + tested (suite: 1178 total; canonical `pytest -m "not gpu"` → **1177 passed, 1 deselected** = fully GREEN — the `test_faces` GPU oracle is marker-deselected; without the marker it's the one env-dependent failure on this host) + live-verified on the restarted `clipper web`:

  **Phase 1 — speed/correctness (`config.py`, `adapters/asr.py`, `stages/analyze.py`, `stages/layout.py`, `stages/render.py`):**
  1. **ASR default = GPU (M3 spec honored)** — `ASRConfig.device` default was `"cpu"` (contradicting m3-5 "default device = gpu"); now **`"auto"`**: `FasterWhisperASR._device_attempts()` tries CUDA float16 → CUDA int8 → CPU int8 (float16-first for accuracy — M6 finding) and LOUDLY warns + names the exact failing backend + error on any CPU fallback. Explicit `"cpu"` / `"cuda:0"` pinning still honored. GPU state on this host: only the 2080 Super (cc 7.5) is usable by ctranslate2 (P100s cc 6.0 unsupported); Ollama can hold 6.7/10.9/12.5 GB across GPUs — free VRAM is a runtime resource, the ladder handles it. Model id in code is `large-v3-turbo` (built-in name; the `Systran/...` HF ref 404s — kept as-is; `--model` escape hatch).
  2. **Parallel analyze** — `stages/analyze.py` now runs shots / silence / energy in a `ThreadPoolExecutor` (I/O+GIL-releasing ffmpeg/numpy work; ~3x on the 15 min video). Design discipline: **all sqlite stays on the calling thread** (the connection is never touched from workers — the M1 WAL invariant), per-stage isolation (one adapter failure still fails the job with the same `StageError` string shape; siblings finish their bookkeeping), summary keys unchanged (test contract).
  3. **Per-clip state preservation** — `layout`/`render` with `clip_id` set no longer flip the whole JOB's state (previously a per-clip relayout/render after `done` reset the job row to `pending`; the job-report card would show stale). Job rows now only move on whole-job runs; regression tests in `test_layout_stage.py` / `test_render_stage.py`.
  4. **Clip preview "not rendered" after a successful run** — `routes.py` clip-detail `rendered` flag now primary-checks `final.mp4`/`final.v*.mp4` **files on disk** (M9e rerender can legitimately have no `render_history` row after a plain pipeline run); render_history/render.json remain auxiliary.

  **Phase 2 — dashboard controls (user asks, all shipped):**
  1. **STOP RUN button** (shows on `running` job head) — `POST /jobs/{id}/stop` → `RunQueue.request_stop()` (honest `False` when nothing in flight) → `worker.run_job` now takes a `stop_event` and raises **`worker.RunStopped` (a `WorkerError`)** at the next **stage boundary** (never mid-ffmpeg — in-flight stages finish first) → job ends `failed` with reason `stopped by user (STOP button) before stage '…'` and RE-RUN resumes from the last completed stage (M12 retry semantics). `runsvc` owns one `threading.Event` reset at every enqueue. Halting before the first stage (or between lock and stage) ALSO marks the job failed + report (previously the job would strand in `running` — real gap found by the new test).
  2. **Quit the server** — UI: `exit ↗` nav link (confirm → `POST /api/shutdown`); CLI: **`clipper web --stop [--port N]`** (hits the same endpoint; useful without a browser). Endpoint: `threading.Timer(0.4, SIGINT)` AFTER the response flushes → uvicorn exits cleanly; in-flight pipeline run dies with the process (documented in the confirm text).
  3. **Pipeline activity dropdown** (nav `<details id="pipewrap">`) — `GET /api/status` (run-queue busy + every job: id/state/updated + failed reason); `static/pipewrap.js` polls every 2.5 s (only while the widget is open/hovered or the tab is visible), status icons ongoing(pulse)/pending/failed/passed, stop-requested flag; degrades silently. Nav dot: green idle / amber ongoing (pulse) / red last-failed.
  4. **Adjustable quality gate (supersedes the read-only M5c panel)** — `job_detail.html` gate section is now EDITABLE (weighted / hook / self_contained / target_count inputs + `SAVE OVERRIDE` + `RE-SELECT & RUN`) with the scoring weights displayed (read-only — changing weights is a scoring-contract change, deliberately NOT exposed). `POST …/gate-override` writes **`gate_override.json` into the job dir** (job-scoped, visible on the page, never touches global config); `POST …/reselect` resets exactly `selection`/`clip_plans` (`pending`, clears error — layout/render stay cached per-clip) + enqueues **retry=True** (RE-RUN semantics: failed rows reset too, so a gate-fix works straight after a failed run). `stages/select.py` honors the override at run start via `_apply_gate_override()` (pydantic `model_copy(update={…})` with bounds validation, summary records `GATE (OVERRIDDEN, this job): …` + returns it in the summary). Empty SAVE → 400 (honest — empty fields would silently clear the override). Old read-only contract test in `test_m9g_mutations.py` UPDATED to the new contract (superseded by user request).
  5. **Press feedback everywhere** (senior-UX: a dead button feels broken) — `button:active { scale(.97) }` + **`button.htmx-requesting` spinner** (HTMX sets the marker itself — every action button shows state while its lane works) + `#flash` slide-in + `.flash-ok` green + `PREVIEW DIFF` result/diff panel auto-`scrollIntoView` (`htmx:afterSwap` hook in `mutations.js`) — the "nothing happens when I press PREVIEW DIFF" complaint is fixed by visible sending-state + scroll-to-result. `prefers-reduced-motion` honored for all new animation.
  6. **Routes helper** `routes._gate_view()` (defaults + `gate_override.json` merge + weights) feeds the panel; job-detail head partial GAINS the STOP button.
  7. **Tests** — `tests/test_web_controls_2026.py` (8): `/api/status` shape+states; stop idle-NO-OP honesty + 404 + `request_stop()` busy/idle; `run_job(stop_event=...)` preset → WorkerError + `ran == []` + job failed + "stopped by user" in `job_reports`; gate-override SAVE → file contents, empty → 400, RE-SELECT resets both stages to `pending`; **`test_selection_stage_honours_loose_gate_override`** — the WHOLE POINT: same borderline artifact rejected by the default gate, accepted with a loose job override (fixtures mirror `test_selection_stage.py`); `/api/shutdown` contract (200 + flash + exactly one SIGINT scheduled, `threading.Timer` monkey-faked). Phase-1 tests: analyze-parallel contract, per-clip state (layout+render, incl. error path), ASR auto-ladder attempts (fake `WhisperModel`).
  8. **Live-verified** (server restarted clean): `/api/status` 200 with real job states; job page 200 containing gate form + RE-SELECT + exit link; nav contains pipewrap + exit; `/static/pipewrap.js` + updated `app.css` served; clip detail page renders (no 500 on the new `rendered` logic).
  9. **Invariants held:** zero new deps; HTMX flash contract uniform (200+`HX-Retarget: #flash` for stop/shutdown/gate-override; 200+`HX-Redirect` for reselect); worker.lock still the single gate; sqlite one-thread discipline; `test_worker`/`test_m12_*` untouched pass (stop feature is additive `stop_event=None`).
10. **Same-day follow-up: full error + speed audit** (read-only sweep, disk-verified, no code change needed — details in AGENTS.md 2026-12-07 entry): render is NOT the bottleneck (final compose 3–7 s/clip on the 2080 Super); `FFmpegMediaAdapter` base timeout-60 is dead (every real call overrides); `cpu_threads=0` is the faster-whisper/ctranslate2 documented default (=4 threads) — not a bug; actual cost centers = CPU ASR while Ollama holds VRAM (free the 2080 Super to get float16) + layout's per-clip vision-segment re-cut (caching opportunity behind a freshness manifest); open quality/speed knobs left for a user decision: `beam_size` (hardcoded 5; greedy `1` ≈ 1.5–2× faster on turbo) and `cfg.asr.vad_filter` (exists in config, adapter hardcodes `True` — config currently inert). Web-lane note: `web/runs.py` was refactored onto the `clipper.db.Database` helper + `app.state.run_queue` + registered `RunUnknownJob`/`RunBusy` exception handlers (404/409) — mocks in tests target that surface.

- **Dashboard audit session (2026-12-07 evening, branch `fix-dashboard-audit-2026-12-07`) — full report `docs/AUDIT-2026-12-07.md`.** Two presentation fixes: (1) the pipeline activity dropdown (`<details id="pipewrap">`) moved from the LEFT nav cluster to the RIGHT cluster (between `.lockzone` and `exit ↗`) in `web/templates/base.html` — its `.pipe-panel` is anchored `right:0` at ~560px, so from the left cluster it opened off-screen; **do not move it back left without re-anchoring the panel**. (2) Nav "jobs" link fixed to `href="/"` — the jobs list is `/`, `/jobs/{id}` is detail-only (a bare `/jobs` 404s by design). Suite 1188 passed / 1 deselected, ruff clean. BLOCKED.md items unchanged; GPU0 held by the strata server until the user stops it.

- **Audit-backlog implementation (2026-12-07 late evening, same branch `fix-dashboard-audit-2026-12-07`):** M3d ASR knobs (`cfg.asr.beam_size` new + `vad_filter` wired; per-call kwargs on `ASRAdapter.transcribe`; per-job `asr_override.json` honored by `stages/transcribe._load_asr_override`, sanitized 1–10/bool; `POST /jobs/{id}/asr-override` + job-page TRANSCRIBE panel), M6h vision-segment freshness cache (`vision.manifest.json` beside `vision.mp4` — knob-only re-layouts skip the re-cut; conservative stat+param invalidation), ingest fan-out fixed (only the failing sub-stage marked), pipewrap rows deep-link to `/jobs/{id}`, green success flashes (`_flash_ok`). Spec decisions m3.md M3d-1…3 + m6.md M6h-1 recorded first. Suite 1204 passed / 1 deselected, ruff clean; tests in `tests/test_audit_fixes_2026_12_07.py`. Full report: `docs/AUDIT-2026-12-07.md` §7.

- **Frontend audit pass 2 (2026-12-07 night, same branch `fix-dashboard-audit-2026-12-07`, commit `1bb1771`)** — senior-ui-ux sweep over templates/statics; suite **1212 passed / 1 deselected (gpu)**, ruff clean; regressions pinned in `tests/test_frontend_audit_2026_12_07.py` (8). Long-lived facts for future frontend work:
  1. **htmx 1.9.12 ignores `defaultPrevented` on clicks** (browser-proven with the /tmp playwright harness) — destructive confirms MUST use native `hx-confirm`, NEVER an inline `onclick="return false"` hack. STOP RUN now uses `hx-confirm` in `partials/jobdetail_head.html`.
  2. **Never `hx-push-url` on a polled fragment** (`#joblist`/`#rundetail` 2.5 s polls) — history pollution; removed.
  3. `mutations.js` contract additions: `esc()` escapes quotes; `#clip-font-face` `<style>` UPDATES on font change; trim fields `type="number"` + blur clamp; `postBusy` in-flight keyboard guard; BUTTON not in the inert-tag regex; keys case-insensitive; focus preserved across the `#rundetail` swap (`htmx:beforeSwap/afterSwap` id record+restore).
  4. `pipewrap.js` polls while the tab is visible (no `[open]/:hover` gate) + honest "api unavailable" label.
  5. CSS facts: `.flash-ok` keeps the `#flash > p` box but overrides to green edges; `--faint` is `#7f8694` (AA on `--panel` — do not regress below ~4.5:1); range thumbs 16px/26px hit-area; dead CSS removed (dup `.badge.state-DONE`, `.s-ok/.s-warn`, `.secafter`).
  6. `base.html` Google Fonts link MUST stay non-render-blocking (`media="print"` + `onload` + `<noscript>`) — SSH-tunnel deploys must never wait on fonts.googleapis.com.

- **Dashboard exposure spec — M13 DRAFT (2026-12-07 night, commit `6f3a3f7`, `docs/spec/m13.md`)** — written in response to "what about security if we make it a website". **DRAFT — NOT DECIDED, NOT BUILT; do not implement from it while the header says DRAFT.** Threat model T1–T6 (anonymous mutations, shutdown/rerun DoS, confidential client content, CSRF, no TLS/headers, in-process blast radius web==pipeline-host); exposure levels m13-A: **A = SSH tunnel (RECOMMENDED default — zero code, SSH is the auth/TLS/CSRF boundary)**, B = private mesh (Tailscale-class, app unchanged), C = public via reverse proxy (C-lane m13-1…m13-9: proxy-only termination, cloudflared over privileged ports — no sudo on this host, pre-shared-header auth middleware, double-submit CSRF via one htmx hook, JSONL audit log + shutdown rate limit, CSP accounting for the font `onload`, worker isolation); lanes M13a–M13d, one card each; M13d (runs out of the web process) also fixes the M12 "restart kills in-flight runs" wart. Hard invariant if ever built: loopback behavior byte-identical when `CLIPPER_PROXY_SECRET` is unset (test-pinned). Ops facts re-confirmed for the user: run = `.venv/bin/clipper web` (env-independent since M12); restart = `clipper web --stop` then start (safe only while nothing is `running` — runs are in-process); no server was running at spec time.

- **STATUS 2026-12-10 session 3e (read this first — AGENTS.md tail is the authoritative log):** branch `trim-visibility-2026-12-10` (stacked on `multigpu-p5b-2026-12-10`): trim "does nothing" root-caused from audit.log — every trim POST was a 422 (30–180 s gate) with an INVISIBLE error (off-screen #flash; htmx never swaps non-2xx so no toast) and the re-renders were correct no-ops → `bb3780b`: hxflash.js mirrors errors into toasts + scrolls #flash into view, mutations.js DISABLES the save-trim button outside the gate (legacy 15 s floor mirrored: `gateMin = (plan.end - plan.start) < 30 ? 15 : 30`), queue.py records no-op rerenders as tray progress "no changes — nothing to re-render" (tasktray shows progress on any status). 12 new SIL-OFL STATIC caption fonts installed via `scripts/install_fonts.sh` (13 total — variable [wght] fonts are EXCLUDED, libass renders default weight; inventory rebuilt via fc-scan) `817bbc9`. **M10x social-posting card WRITTEN (PLANNED, lanes OPEN)** `docs/spec/cards/social-posting-2026-12-10.md`: outbox core + YouTubeShortsAdapter already LIVE; remaining Y1/Y2 (YT credential bootstrap + proof), T1 (TikTok sandbox-first), I1 (Instagram — needs Business account + Meta app review + PUBLIC video_url strategy), O1 (multi-platform enqueue); blocked on 4 user decisions (card §3). Suite **1732 passed / 1 deselected**, ruff clean. Card `docs/spec/cards/trimfix-fonts-2026-12-10.md`.
- **STATUS 2026-12-10 (earlier today):** M0–M14 complete; **pipeline-speed card P1–P4 LANDED 2026-12-10 on branch `pipeline-speed-2026-12-10` (not yet merged)** — P1 vectorized `facedec.decode_yunet` (detect 15→4 ms/frame; numpy allowed in facedec, cv2/onnxruntime still banned; M6b purity pin amended); P2 clip-parallel layout `cfg.faces.layout_workers=2` (`CLIPPER_LAYOUT_WORKERS`; **workers=3 OOMs on GPU0 — never raise above 2**), worst layout 631→75 s = 8.4×, layout.json byte-identical; P3 clip-parallel render `cfg.render.render_workers=2` (1.06× only — hardware-capped, kept); P4 loud ASR CPU fallback (`adapters/asr.py last_load_note` → `stages/transcribe.py` writes `<job>/asr_note.txt`, rerun clears it → job-head `.asrnote` warn line in both head contexts, not in the poll sig; faster-whisper has NO batch API and P100s are rejected by ct2 — P5 concurrent-jobs card is the future work). Suite **1685 passed / 1 deselected**. Perf evidence + honest ceiling (~4×/job) in `docs/spec/cards/pipeline-speed-2026-12-10.md`; **post-deploy branch `postdeploy-2026-12-10` (P1–P4 already merged+DEPLOYED, MainPID 2500744)**: C1 `28a7d0a` landscape/square captions = lower-third subtitle geometry derived from the frame (tiktok output byte-identical, frozen snapshot); P6 `bfaed3f` `render_workers=0` = AUTO (min(GPU0 VRAM/450MiB, cores/2, 4), unknown→2); P5a `c897076` `render.gpu_indices` spreads render across GPUs (thread-local subprocess pin, protocol unchanged) — **capability matrix PROVEN: NVENC/NVDEC work on all 3 GPUs incl. P100s; ORT/ct2 reject cc 6.0 (layout/ASR GPU0-only); Ollama defaults GPU1**. **postdeploy branch MERGED to main (`6530ac6`)**; **P5b SHIPPED 2026-12-10 on branch `multigpu-p5b-2026-12-10`** (awaiting merge/restart): `cfg.worker.max_concurrent_jobs=2` (new WorkerConfig) → `worker.run_job` takes a **per-job flock** `run/jobs/<id>.lock` (>1) or the old global `worker.lock` (==1, M8b contract); a **BLOCKING `run/gpu0.lock`** serializes transcribe+layout across concurrent jobs in BOTH modes; `RunQueue(max_concurrent=N)` = N daemon workers (default 1 = M12 contract; `web/app.py` wires 2); `reconcile_orphaned_runs` respects per-job locks (`worker.job_lock_held`). **USER DIRECTIVE — NO ENV EXPOSURE**: P6/P5a defaults baked into code (`render.render_workers=0` AUTO, `render.gpu_indices="0,1,2"`) — `/etc/clipper.env` needs nothing; env vars are optional overrides only. Remaining: P5c queue UI/state rows, P5d `/gpu` occupancy (`docs/spec/cards/multigpu-2026-12-10.md`). Tests `tests/test_multijob_p5b.py` (10). **HOTFIX (same branch)**: `stages/ingest.py` — the M11 download lane creates the job row before proxy/audio extraction finishes; a RUN inside that window used to early-return "done" with no artifacts (transcribe: "Audio file not found"). The early return now verifies 4 completed rows AND the artifact files, and a per-job `ingest.lock` flock makes a concurrent second ingest refuse cleanly without touching the holder's rows. Suite **1725 passed / 1 deselected**; Quickclip card Q1–Q6 complete 2026-12-09; Redesign card R1–R5 built (R5 awaiting user visual acceptance); perf card `docs/spec/cards/perf-2026-12-10.md` drafted, NOT started (L1 long-segment quick mode + P1–P5); **UI audit card `docs/spec/cards/ui-audit-2026-12-10.md` U1–U7 IMPLEMENTED 2026-12-10 on branch `ui-redesign-2026-12-10` (not yet merged to main — deploy = merge + `sudo -S systemctl restart clipper-web.service`, user decision)**: designed error pages, clip-detail 404 (old "known wart" closed), copy pass, a11y finish, persistent clip action bar, settings folds, htmx exit, type-scale fence. Suite **1567 passed / 1 skipped** (not-gpu), ruff clean. **Studio overhaul card `docs/spec/cards/studio-overhaul-2026-12-10.md` V1–V4 also IMPLEMENTED 2026-12-10** on the same branch (app-shell sidebar, job-head title + pipeline pill, registry badges/timecodes/score-pills/filters, style-inspector rail beside the clips grid) — **USER ACCEPTED + DEPLOYED 2026-12-10** — ff-merged to `main`, pushed, `clipper-web.service` restarted; prod serves U1–U7 + V1–V4. DB schema **v9** on branch `gpu-roles-2026-12-10` (`EXPECT_VERSION = 9`; v9 = additive `users.role` column — prod still v8 until this branch deploys). **GPU-roles card `docs/spec/cards/gpu-roles-2026-12-10.md` W1–W4 MERGED (ff `e293b6a..deda94c`) + DEPLOYED 2026-12-10** — prod MainPID 2238773, journal clean, **prod schema v9 live, `rbilal` promoted to admin**: nvidia-smi GPU monitor (`models/gpu.py`, pure `gpumon.py` parser, `adapters/gpu.py` NvidiaSmi/Fixture, `/gpu` + `/api/gpu` + admin-only `/api/gpu/power` in `web/gpu.py`, `static/gpumon.js` hand-rolled SVG sparklines) + admin/user roles (migration v9, core last-admin guard, `web/users.py` admin CRUD, per-request shell identity chip, `static/hxflash.js` app-wide htmx error-flash re-surface) under §Security checklist S1–S7 (card is the authority). Suite **1612 passed / 1 deselected**, ruff clean. **ui-polish `59fc8e8` DEPLOYED 2026-12-10** (sidebar-chip monogram collapse in rail/phone, GPU cards human-scale, process-path clamp, users `· you`). **downloads-gpuhist card D1/D2/G1/G2 DEPLOYED 2026-12-10** (ff `2ee2f4a..33773f2`, MainPID → 2310657): `/media?download=1` server-derived filenames + `.dlbtn` anchors + server-side GPU history (`deque(maxlen=30)` in `web/gpu.py`, rides the `/api/gpu` envelope) + stateless `gpumon.js`. **phone-fit card M1/M2 DEPLOYED 2026-12-10** (`b19a6bb`, MainPID 2310657 → **2339160**): killed the iOS zoom-out (clip page 726px / job detail 438px at 390px viewport → `min-width: 0` containment + `minmax(0,…)` tracks + `.edtoggle` nowrap fixes) + clip preview phone quality (`playsinline`, natural height). All pages 390px, suite **1648 passed / 1 deselected**. Open: zohair tailnet join (offline) + first audit-log login; sudoers rule for `-pl` = user decision; perf card not started; GPU reseat (user); phone re-check on real iPhone (user). **Production is systemd `clipper-web.service`** (`/etc/clipper.env`, `CLIPPER_WEB_AUTH=1`, `ExecStart=.venv/bin/python -m clipper web --host 127.0.0.1 --port 8000`, `Restart=always`) behind tailscale serve → `https://rai-server.tailf641b5.ts.net` — the old "no systemd / tunnel-only / no auth" notes above are SUPERSEDED for prod. Restart: `echo '<pw>' | sudo -S systemctl restart clipper-web.service` (sudo is password-gated; ask the user). Prod web has auth ON → `curl 127.0.0.1:8000` returns 303; verify in-process with `cfg.web.auth = False` + `starlette.testclient.TestClient(create_app(cfg))` instead.
- **Durable task queue (Q6, 2026-12-09) — `src/clipper/web/queue.py`:** heavy background ops (downloads, rerenders) go into the sqlite `tasks` table (migration v8) and a single supervisor thread `clipper-tasks` runs ONE at a time — GPU safety by construction. Tasks WAIT for `worker.lock` inside the task instead of 409-ing; dedupe per kind (`TaskAlreadyQueued` → 409); queued-only cancel (`POST /tasks/{id}/cancel`); startup `reconcile_orphaned_tasks` fails stranded `running` rows. Activity tray `partials/tasktray.html` renders on every page (`#tasktray`, self-polls `GET /partials/tasks` every 2.5 s). Pipeline RUN/RERUN/STOP stay on the M12 `RunQueue` — do not merge the two lanes.
- **Q6 hard-won facts (pinned by `tests/test_quickclip_q6_2026_12_09.py`):** polled-fragment `data-sig` attributes MUST be PLAIN TEXT (e.g. `"{id}:{status}:{progress};…"`) — `json.dumps` through Jinja becomes `&#34;` and livepoll's raw-text comparison silently swaps every poll (real bug, caught in CDP verification). Progress belongs in the signature. Tests must `app.state.task_queue.stop()` in fixtures and drain with `run_pending()` (no sleeping races).
- **Quick mode (Q3) — pure `src/clipper/quick_split.py`:** NO I/O, NO adapters; sentence-boundary packing (close at first boundary ≥120 s, 180 s safety net via `cuts.MAX_CLIP_S`); every segment becomes a clip; no LLM. Long-video 5–10 min segments are the perf card's L1 lane — NOT built; `cuts.MAX_CLIP_S=180.0` blocks them by design until then.
- **Redesign tab system (R2/R3, 2026-12-09) — `src/clipper/web/tabs.py` + `static/jobtabs.js`:** job page tabs served from `partials/jobtabs/{job_id}/{tab}`; accordion lives in `mutations.js`; panels are toggled, never removed; GET routes in `routes.py` stay FROZEN (lane files only). Motion budget (R5): functional only, ≤150 ms, `prefers-reduced-motion` instant, **NO `animation-delay` in `app.css`** (pinned by `tests/test_redesign_r5_2026_12_09.py`).
- **Browser verification pattern (no new deps):** pre-cached `~/.cache/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell` + Node 22 built-in `WebSocket`/`fetch` = zero-dep CDP driver (spawn `--headless --disable-gpu --no-sandbox --remote-debugging-port=NNNN --remote-allow-origins=*`, `GET /json/list`, Runtime/Page/Log.enable). This caught a real shipped bug (the `data-sig` escaping one) that TestClient never could — verify shipped UI work against a real browser on a throwaway port + `/tmp` data copy, never just fixtures.
- **Shell gotchas burned into muscle memory:** `pkill -f <pattern>` kills the calling bash tool call (exit 143) — use `kill $(pgrep -f "name" | head -1)` from a SEPARATE call. `sqlite3` CLI is NOT installed — query via `.venv/bin/python -c "import sqlite3…"`. No `load_config` in `clipper.config` — use `from clipper.cli import get_config`. Web DB connections are per-request READ-ONLY (`ro._conn`, never commit) — direct SQL in routes must `conn.commit()` explicitly. Jobs list is served at `/`, NOT `/jobs` (`/jobs` 404s).
- **Dashboard defect fixes (2026-12-08)** — four user-reported defects fixed, suite **1233 passed / 1 deselected**, ruff clean, tests in `tests/test_dashboard_fixes_2026_12_08.py`; full entry in AGENTS.md 2026-12-08. Long-lived facts: (1) `RunQueue` owns ONE persistent stop `threading.Event` (lazy per-signal creation was the STOP no-op bug — never regress to per-click events); (2) `runsvc.reconcile_orphaned_runs(cfg)` runs at `create_app` startup and marks stranded `running` jobs/stages `failed` when `worker.worker_lock_held(cfg)` is False — m12-7's "restart kills in-flight runs" wart now leaves an honest `failed` row instead of a lying `running` one; (3) `worker.worker_lock_held()` is the only honest lock check (`lock_path` file is always 0 bytes — size checks are a lie); (4) NEW mutation `POST /clips/{clip_id}/delete` → `qc_edits.delete_clip` (row + clip dir, 409 if outbox posts pending/scheduled/posting, `hx-confirm` in UI, files unrecoverable by design); (5) CSS: `<details>` in the nav inherits the generic `details` card/summary rules (padding+border+uppercase+"+" marker) — `#pipewrap` must keep its ID-specificity resets or the sticky topbar inflates 56→100px and squishes the page head.

## Status addendum (2026-12-11 session 3l)
**React R4 SHIPPED — the last page lane** (`9d51ea4`+`67128e8`+`65d6a3c`, branch
`ui-react-r4-2026-12-11`, **STACKED on the unmerged R3 branch** — merge R2→R3→R4 in order):
JSON mirrors for everything R1–R3 left — `/api/ui/me`; outbox (`/api/ui/posts`, clip posting
sheet, post/retry/cancel via `posts.enqueue_post` shared half, `POST_STATES` vocabulary);
job gate/ASR/re-select via shared `runs` halves (mirror ENFORCES the min/max the classic form
only declared); users admin + `/api/ui/gpu/power` (`gpu.apply_power_limit` — one copy of the
security path; admin re-checked server-side everywhere). SPA: `#/posts`,
`#/clip/{id}/posting` (LIVE two-step), `#/gpu` (**Recharts 3.11** over the server-side G1
window), `#/users`, JobSettingsPanel on the job page, `/me`-gated nav. **Ban-guard permanently
fixed**: tailwind `source(none)` + explicit `@source` — v4 was re-scanning committed `dist/`
and re-extracting minifier-folded strings. Suite **1874 passed / 1 skipped**; ruff + ban-guard
clean; CDP browser check (25 probes). **Jinja templates + fragment tests NOT deleted — user
validates the SPA first; the deprecation sweep is its own lane.** Next: user validation →
merge lanes → Jinja-deprecation lane.

## Status addendum (2026-12-11 session 3l cont.)
**React R5 SHIPPED — FULL PORT COMPLETE** (`62c2450`+`cd1a3e9`, branch
`ui-react-r5-2026-12-11`, STACKED on R4 — merge R2→R3→R4→R5): the last three mutation families
mirrored (metadata regen, burned preview frame, batch-apply two-phase + one-step undo) +
BatchApplyPanel/batch checkboxes/Regen metadata/preview-frame UI. JSON bodies FLATTEN INTO the
classic coercion helpers — one copy of every knob validation. 14 pins; suite **1888 passed /
1 skipped**; CDP browser-verified end-to-end (caught a postJson double-read the build couldn't).
**The SPA now covers every functional surface** (login stays classic by design). Next: user
validation → merge → Jinja-deprecation lane.

## Status addendum (2026-12-11 session 3k)
**React R3 SHIPPED — the crown jewel** (`60cb7b8`+`ed46056`+`c0b8390`+`54e073a`, branch
`ui-react-r3-2026-12-11`, **STACKED on the unmerged R2 branch** off `c1fc5e2`): pure
`captions.ass_to_events` parser (rendered `captions.ass` → JSON overlay structure; karaoke `\kf`
timings; libass-accurate cursor ACCUMULATES across `\N`; zero-is-valid) +
`GET /api/ui/clips/{id}/editor` envelope (effective cut + gate bounds w/ legacy grandfathering,
parsed captions — null when absent — clip-relative shot markers, font/style inventories) +
SPA `#/clip/<id>` player-first editor (`ClipEditorPage.tsx` + `CaptionOverlay.tsx`: rAF-synced
karaoke overlay, trim track w/ gate enforced by clamping client-side + verbatim server-side,
shot markers, playhead, font picker that previews in-player then commits via the caption mirror
CARRYING all 20 knobs — the layer REPLACES). Honest copy: no transitions exist; tracking =
face-follow. Suite **1854 passed / 1 skipped** (9 pins), ruff + ban-guard + tsc clean, CDP
browser check passed. LESSONS: (1) Tailwind's scanner reads plain strings AND comments — a
`"shadow"` object key emitted a banned `.shadow` utility (ban-guard FAIL) — assemble risky
words; (2) an `edit` batch with one non-matching oldText SILENTLY drops the other edits —
tsc/build stayed green (un-imported page tree-shook away), only the browser check caught the
unwired route: **CDP or nothing for routing**. Next lane: R4 (remaining pages + Jinja
deprecation).

## Status addendum (2026-12-11 session 3j)
**React R2 SHIPPED** (`504879b`+`db35832`+`00f9246`, branch `ui-react-r2-2026-12-11` off
`main` @ `6bb25d9`, unmerged): JSON parity lane `src/clipper/web/uimutate.py` —
`GET /api/ui/jobs/{id}` (full envelope from the SAME routes.py helpers as the Jinja page;
`?light=1` = head+stages-only polling twin) + mutation mirrors (approve/reject/trim/caption/
layout/rerender/delete-clip, delete-job/format/force-select) whose caption/layout/job-format/
force-select bodies are SHARED `apply_*` service halves extracted into `mutations.py` (HTMX routes
are thin wrappers — the surfaces cannot drift; Jinja contract byte-identical). Error dispatcher:
`{"error": text}` under `/api/ui/*`, HTMX fragment elsewhere; same 404/409/422 codes. SPA
`#/job/<id>` page (head + stage rail + clip cards w/ QC action bar + trim/caption/style prefill
forms + registry make-clip); light-poll merges heavy sections, full refetch on terminal flip.
NOT mirrored (R3/R4 owns): metadata regen, preview, batch/undo, gate/ASR overrides. Suite
**1846 passed / 1 skipped** (16 pins incl. verbatim validation-text parity), ruff + ban-guard +
tsc clean, CDP browser check passed (approve→JSON mirror→toast end-to-end, no overflow at
390px). Next lane: R3 (player-first clip editor — the crown jewel).

## Status addendum (2026-12-11 session 3i)
**React R1 SHIPPED** (`6e80ce8`+`ea882c1`+`3dc74e9`+`ae00fe4`, branch `ui-react-2026-12-10` off
`main` @ `4b5b7ad`, unmerged): SPA app shell (collapsible persisted sidebar R-c, hand-rolled hash
router, Activity dock R-b with 2.5s `/api/ui/tasks` poll + deletion/error inbox, toast stack) +
jobs list page (attention groups, RUN/RE-RUN, R-a animated delete → dock, R-d new-job form without
Client). Server added `GET /api/ui/tasks`. Suite **1828 passed / 1 skipped**. Two lessons encoded in
`clipper-ui/SKILL.md`: vite `base` must be `"/ui/"` (double-prefix = blank page invisible to
TestClient) and root-gitignore `lib/` excluded shipped source; **shipped UI gets a CDP
real-browser check, never TestClient alone**. Next lane: R2 (job detail + QC/mutation JSON parity).

## Status addendum (2026-12-10 session 3h)
**Session loop is live**: one fresh pi session per task lane — start with `/next-lane [card-slug]`
(template `.pi/prompts/next-lane.md`; invariant five in AGENTS.override.md §Session loop). Card
Status sections are the queue; baseline pytest+ruff gate before code; docs sync IS the handoff.
**Dashboard redesign → React**: card `docs/spec/cards/ui-react-2026-12-10.md`, **R0 SHIPPED**
(`2b0559b`+`d76e6f6`, branch `ui-react-2026-12-10` unmerged): `src/clipper/web/ui/` (Vite+React
+TS+Tailwind v4+lucide, dist/ committed), `web/uispa.py` (`/ui`, `/api/ui/jobs`), design bans via
`scripts/check_ui_bans.py`. Suite 1824 passed / 1 skipped. Next lane: R1 (app shell + jobs list).

**2026-12-11 (session 3m):** R2→R5 FF-MERGED to `main` (`c86f14e`) — full React port live-pending-
restart at `/ui` (dark mode default). New shipped card: `docs/spec/cards/ui-polish-2026-12-11.md`
(branch `ui-polish-2026-12-11`): dark mode via `.dark` token scope + persisted toggle, GPU page
rebuilt as ALL-GPUs-one-view sparkline cards (user clarification — no per-GPU switching), README
refreshed. Suite **1891 passed / 1 skipped**, CDP 16/16. Queue after user GO: Jinja-deprecation
lane, then video-editor V0 (`docs/spec/cards/video-editor-2026-12-11.md`).

## Status addendum (2026-12-11 session 3n)
**Studio-redesign plan WRITTEN (docs-only, no code):** card
`docs/spec/cards/studio-redesign-2026-12-11.md` — Liquid Glass + OpusClip-inspired
studio (lanes S0–S7: design tokens/primitives → shell reskin → `#/job/<id>/studio`
IA → ingestion gallery → reframe backend/UI → caption presets/studio → ClipAnything
discovery backend/UI → consolidation), companion docs `docs/spec/liquid-glass.md`
(design reference + ban-reconciliation proposal) and
`docs/spec/studio-audit-2026-12-11.md` (architecture audit + backend gap classes).
**Gated on user decisions D1–D6 (card §0); no lane may start before they are
answered.**

## Status addendum (2026-12-11 session 3o)
**Studio-redesign UNBLOCKED + lane S0 SHIPPED** (branch `studio-redesign-s0`,
NOT merged): user answered D1–D6 — D1 glass allowed (sheen whitelist + hairline
shadows), D2 studio-redesign umbrella (video-editor V-lanes feed it), D3 **local
file upload IN SCOPE** (new lane S3U: multipart ingest backend — no upload
endpoint exists today), D4 4:5 FormatPreset, D5 ClipAnything extra discovery
pass (S6a eval gates), D6 6–8 original caption presets. Decisions recorded in
card §0. **S0 (design foundation) done:** ban-guard amendment + glass tokens +
`GlassPanel/GlassCard/GlassTabs/PillInput` primitives + `.glass-ctl` state
classes + dark re-tune + `#/studio-preview` dev gallery; suite **1902/1**,
ruff/ban-guard/tsc green, CDP 12/12. NEXT lane: **S1** (app shell reskin).

## Status addendum (2026-12-11 session 3p)
**Studio-redesign lane S1 SHIPPED** (branch `studio-redesign-s1`, off `main` @
`da0f71f` — **S0 was FF-merged to `main`** by then, NOT merged itself yet):
three-level Liquid Glass hierarchy on the standing SPA shell, class-level only
(zero behaviour change): `--color-env` token (light `#eaeff5` / dark `#05070b`,
both scopes pinned) as the page backdrop + two fixed blurred solid ambient
washes (D1-amendment form, no gradient syntax); sidebar = glass-1; dock/handle/
toasts = glass-2 + pill toasts. Suite **1909/1**, ruff/ban-guard/tsc/build
green, CDP **13/13** both themes + busy-content dock contrast **5.91:1** (the
card's named risk). Pins `tests/test_studio_s1_2026_12_11.py`. Viewing needs
merge + `clipper-web` restart (user-managed). NEXT lane: **S2** (studio shell
IA + source stage) via `/next-lane studio-redesign-2026-12-11 s2`.

## Status addendum (2026-12-11 session 3q)
**Studio-redesign lane S2 SHIPPED** (branch `studio-redesign-s2`, off `main` @
`70bf340` — **S1 was FF-merged to `main`** by then, NOT merged itself yet):
the studio workspace IA is live at `#/job/<id>/studio[/<stage>]` —
`GET /api/ui/jobs/{id}/studio` (read-only uimutate envelope, same routes.py
helpers, source-text provenance pins), shared `VideoPreview` extracted from the
R3 editor FIRST (behaviour-identical), `StudioPage` = head + six-stage rail +
persistent proxy player (node survives stage switches; `key` = job id only) +
source timeline (shot-marker bands, clip regions, click-to-seek), honest stubs
for S3+ stages, "Open studio" entry on the job page. Suite **1919/1**, ruff/
ban-guard/tsc/build green, CDP **13/13**. Pins
`tests/test_studio_s2_2026_12_11.py`. Viewing needs merge + `clipper-web`
restart (user-managed). NEXT lane: **S3** (Experience C: ingestion + clip
generation studio; S3U upload backend rides with it) via
`/next-lane studio-redesign-2026-12-11 s3`.

Long-lived facts the plan relies on: no upload endpoint (URL-only
intake); no prompt-conditioned discovery (Exp. A = real new stage, investigate →
evaluate → build); ~~FormatPreset = tiktok/landscape/square only~~ (S4a 2026-12-12:
**tiktok/landscape/square/portrait45** — the vocabulary is enum-derived, never hardcode);
~~tracking-overlay data ... with no JSON endpoint~~ (S4a: editor envelope ships
`tracking_overlay` via pure `clipper.overlay`); style presets = default+compact only;
posting platforms = youtube_shorts (live)/tiktok/instagram (proofs pending)/manual —
no LinkedIn/FB/X.

## Status addendum (2026-12-11 session 3r)
**Studio-redesign lane S3 SHIPPED** (branch `studio-redesign-s3`, off `main` @
`b5a8e4e`, 5 commits, **NOT merged — user merge call**): Experience C on REAL
data only. (1) Envelope (`_clip_row_json`, uimutate.py) now ships
`weighted_score` (real M5 score; quick 0.0 = honest data, UI gates the badge on
job mode), `duration_s` (render.json truth, null until rendered) and `platforms`
(`posts.POST_PLATFORMS`) — NO new endpoint (card §8's extend-the-envelope rule).
(2) **Intake pill**: NewJobForm restyled on the S0 PillInput — "Drop a video
link…", Get clips (smart) / Auto-edit (quick), options disclosure,
`POST /jobs/new` unchanged; **URL-only until lane S3U** (D3) with an honest
label. (3) **Gallery** on the job page: explicit-col responsive grid (S0
implicit-grid lesson), aspect-preserving media, quick-gated score badge (shared
`scoreTone()` — one copy of the 7.2/5.5 thresholds), duration chip (rendered
truth / honest cut-window fallback), platform marks = yt/tiktok/ig/manual only.
Suite **1941/1**; ruff/ban-guard/tsc/build clean; **CDP 14/14** (intake
end-to-end incl. dock + real yt-dlp ingest, real scores/durations/aspect dims,
quick gating, failed-run RE-RUN, 390px, console clean). CDP caught 2 real
defects: missing `platforms` key; 390px pill overflow (Chrome input floor +
125%-scale buttons → field full-row below `sm`). 8 pins
`tests/test_studio_s3_2026_12_11.py`. **NEXT lane: S3U** (upload backend per D3
— must land before S3's upload affordance lights), then S4a. Viewing needs
merge + `clipper-web` restart (user-managed).
- **S3U upload intake backend SHIPPED (2026-12-12 session 3s, branch
  `studio-redesign-s3u`, NOT merged):** local file upload at intake —
  `POST /jobs/upload` (`web/uploads.py`, new lane file). Long-lived facts:
  (1) knobs `sources.upload_max_mb` (4096) + `sources.upload_extensions`
  (mp4/mov/mkv/webm/m4v/avi) in config.py + config.yaml; the CLIENT
  content-type is deliberately IGNORED (untrusted — the ingest probe is
  the truth). (2) Stored names are ALWAYS server-derived
  `upload_<uuid4>.<ext>` (D1 discipline — user filenames never touch disk).
  (3) The route ENQUEUES a durable `upload` task (Q6 — never heavy work in
  the request); `_run_upload` in `web/queue.py` removes the staged file on
  failed ingest. (4) Both intake lanes converge at `sources._ingest_body`
  (caller HOLDS worker.lock — flock is not re-entrant, never nest) and form
  knobs parse through ONE `sources.parse_job_knobs()`. (5) NEXT step: the
  S3 pill upload affordance + an `/api/ui` JSON mirror — the classic route
  alone serves HTMX only.

## Status addendum (2026-12-12 session 3t)
**ui-retirement lane T0 SHIPPED (docs-only, branch `ui-retirement-t0`, NOT merged):** full
classic-surface inventory in card `docs/spec/cards/ui-retirement-2026-12-12.md` §T0 (A–G).
Long-lived facts: (1) SPA parity has **6 gaps (G1–G6)** — the SPA still calls classic POST
routes `/jobs/new`, `/jobs/upload`, `/jobs/{id}/run|rerun`, `/jobs/{id}/stop`,
`/tasks/{id}/cancel` directly, and `/jobs/{id}/delete` even though its mirror exists (caller
switch only). New lane **`T1mirror`** (JSON mirrors for G1/G3/G4/G5) must land before/with
T1b; T1a (classic GET pages/partials/static JS) is unblocked. (2) KEEP-verified surfaces:
`/media`, `/api/fonts|styles|gpu`, `/login|/logout` (login.html is STANDALONE — uses app.css
`.login-*`; error.html extends base.html + `_ui.html::crumbs`, so those two templates are
KEEP-slimmed, not deleted), all `/api/ui/*`, authsec. (3) Orphan judgments at T1a/T1b (§D):
`/api/status` (pipewrap-only), `/fonts/{file}` (classic editor only — SPA never loads font
files), classic `/api/gpu/power` wrapper (the `/api/ui` mirror owns `gpu.apply_power_limit`).
Baseline 1960/1 + ruff clean on `main` @ `2120f2d`. NEXT: `/next-lane
ui-retirement-2026-12-12 t1a`.

## Status addendum (2026-12-12 session 3x — opus-intake O2 SHIPPED; CARD COMPLETE)
**O2 SHIPPED** (session 3x, branch `opus-intake-o2`, commit `8374c1f`, merged by
the session under the STANDING MERGE GO): direct-to-studio handoff (D1=A). In-lane
verification: `/api/ui/tasks` already carried `job_id` in `_TASK_FIELDS` but intake
tasks were never given one (created `job_id=None`; `queue.finish_task` discards the
runner's return value) → minimal fix `Database.set_task_job` + both runners
(`_run_download`/`_run_upload`) surfacing the job id after `run_ingest`. SPA:
`NewJobForm` polls `GET /api/ui/tasks` for its own task id and navigates to
`#/job/<id>/studio` the moment the job lands (both intake lanes); failed/cancelled
+ stale-server paths reset the pill honestly (dock carries the error). 10 pins;
suite **1708/1**, ruff + ban-guard + tsc clean; **CDP 8/8** (real upload →
processing → studio mount; real failed ingest → honest reset; 390px clean).
The opus-intake card is COMPLETE — no lanes open.

(prior addendum, sessions 3v/3w: O0 mirrors @ `fad1ce4` + O1 unified landing @
`4aa2885` — see clipper-ui "Opus-intake" section for the long-lived contract facts.)
**NEXT lane: T1mirror** (G3 run/rerun + G4 stop + G5 cancel JSON mirrors + G6
caller switch + G7 SPA download anchors; T1b cleanup after) — `/next-lane
ui-retirement-2026-12-12 t1mirror`. Viewing O1/O2 in prod needs merge +
`clipwebrestart` (user-managed).

## Status addendum (2026-12-12 session 3y — ui-retirement T1mirror SHIPPED; G1–G7 ALL CLOSED)
**T1mirror SHIPPED** (session 3y, branch `ui-retirement-t1mirror`, commit `0663127`,
merged by the session under the STANDING MERGE GO): the last SPA→classic-POST gaps
are closed. Shared halves (R4 pattern — one copy of the logic + texts):
`runs.submit_run(app, job_id, retry=)` / `runs.stop_run(app, job_id)` (+ message
constants `RUN_QUEUED_MSG`/`RERUN_QUEUED_MSG`/`STOP_REQUESTED_MSG`/`STOP_IDLE_MSG`)
and `queue.cancel_queued(db, task_id) -> (status, message)` (+ `CANCELLED_MSG`);
the classic routes are thin wrappers with byte-identical HTMX contracts (pinned).
Mirrors: `POST /api/ui/jobs/{id}/run|rerun|stop` + `POST /api/ui/tasks/{id}/cancel`
(`runsvc.RunUnknownJob`→404, `RunBusy`→409 in the path-aware dispatcher;
`/api/ui/tasks/` id-gated in hardening). G6: JobsPage delete+run and ActivityDock
cancel call ONLY mirrors; toasts render the SERVER-owned message. G7: download
anchors ported (job-page clip card + clip editor + studio source; rendered-gated;
D1 `?download=1` route) + 4 dead "classic page" links swept. 19 pins;
suite **1727/1**, ruff + ban-guard + tsc clean; **CDP 6/6** (anchors ×3 surfaces;
RUN → mirror → real RunQueue → honest stage failure E2E; 390px; console clean).
**T1b (delete classic POST/HTMX routes) is UNBLOCKED.**

(prior addendum, session 3x: opus-intake O2 @ `8374c1f` — card COMPLETE.)
**NEXT lane: `/next-lane ui-retirement-2026-12-12 t1b`** OR studio-redesign
**S4a** (`/next-lane studio-redesign-2026-12-11 s4a`). Viewing T1mirror in prod
needs merge + `clipwebrestart` (user-managed).

## Status addendum (2026-12-12 session 4a — ui-retirement T1b SHIPPED; classic mutation surface DELETED)
**T1b SHIPPED** (session 4a, branch `ui-retirement-t1b` off `main` @ `d23b048`,
merged by the session under the STANDING MERGE GO; lane = loop-plan A1). The
classic POST/HTMX mutation routes are **DELETED** — the React SPA's `/api/ui/*`
JSON mirrors are the ONLY mutation/intake surface in the whole web app.
Long-lived facts for future sessions:
- `register()` bodies are GONE in `web/mutations.py`, `posts.py`, `sources.py`,
  `uploads.py`, `users.py`, `queue.py`; `runs.py` keeps only `POST /api/shutdown`
  (KEEP list) + the shared halves; `gpu.py` keeps `GET /api/gpu` only.
  `/fonts/{file}` + classic `POST /api/gpu/power` deleted per card §D verdicts
  (`gpu.apply_power_limit` half + `/api/ui/gpu/power` mirror survive).
- The lane files survive as SHARED-HALF modules: `apply_*` + coercion helpers
  (mutations), `enqueue_post`/`post_error_status`/`redact` (posts),
  `submit_run`/`stop_run` + `*_MSG` + `_parse_and_save_gate/_asr`/`_reset_stages`
  (runs), `submit_url_job` (sources), `submit_upload` (uploads),
  `_guard`/`_conn` (users), `cancel_queued`/`CANCELLED_MSG` (queue). NEVER
  re-implement their logic in a route — the mirrors are the only callers.
- Error dispatch is **JSON-ONLY** everywhere: uimutate + uiintake dispatchers
  and `install_error_pages` (no HX-Request branch; htmx is dead). One response
  shape: `{"error": text}`. Success: `{"ok", "message", "redirect"}` (+`task`).
- `hardening._GATED_PREFIXES` = `/api/ui/jobs/`, `/api/ui/clips/`,
  `/api/ui/tasks/` ONLY; `id_path_allowed` validates `segs[3:]`. New
  id-carrying `/api/ui` families must extend the tuple.
- Test gotcha: R2-era mirrors read **FORM** bodies (`await request.form()`),
  R5 batch/preview mirrors read **JSON** bodies — match the route when
  writing pins.
- Evidence: 40 pins `tests/test_ui_retirement_t1b_2026_12_12.py` + 20 test
  files re-aimed (service behavior keeps a pin); suite **1767/1**, ruff +
  ban-guard + tsc clean; CDP smoke 8/8. Review: 0 hard / 4 documented
  judgements — htmx remnants in `authsec.py`/`static/app.css`/`static/auth.js`
  + `/api/shutdown`'s pinned flash response are queued as card **T2 item (d)**
  (authsec is KEEP-list — user OK required even for dead-branch deletion).
- Ops: a stale throwaway CDP server from an earlier session was found on :8491
  during the smoke (killed) — ALWAYS verify the port serves YOUR code before
  trusting a probe. Prod viewing of T1b needs `clipwebrestart` (user-managed).

**NEXT lane: loop A2 = card T2 item (a) `t2-audio`** (source-stage audio in the
studio player — senior-debugging first; M1 is COMPLETE so a dated spec entry is
required before any change) — `/next-lane` (queue authority:
`docs/spec/loop-plan-2026-12-12.md`).

(prior addendum, session 3y: T1mirror @ `0663127` — G1–G7 all closed.)

## Status addendum (2026-12-12 session 4g — studio-redesign S4a SHIPPED; reframe backend)
**S4a SHIPPED** (session 4g, branch `studio-redesign-s4a` off `main` @ `0a24f70`,
merged under the STANDING MERGE GO; lane = loop-plan B2). Long-lived facts for
future sessions:
- `FormatPreset` = **tiktok / landscape / square / portrait45** (4:5, 1080×1350,
  rational (4,5) — additive member; `dims`/`rational` properties). The allowed-format
  vocabulary is **enum-derived** (`_FORMAT_VALUES = tuple(f.value for f in
  FormatPreset)` in `sources.py` + `web/mutations.py`; `qc_edits.set_clip_format`
  validates via the enum constructor) — NEVER hardcode a format tuple again.
  `ClipLayoutArtifact.format` Literal gained `"portrait45"` additively.
- NEW pure module **`src/clipper/overlay.py`** — `tracking_overlay(artifact)` maps a
  `ClipLayoutArtifact` to `{source_width, source_height, tracks:[{role, boxes:
  [{t,x,y,w,h}]}]}`: boxes normalized 0..1 by source dims, 4dp, zero-is-valid.
  Contract mirror in `docs/spec/contracts.md` §S4a. Transient API view — NOT a
  persisted artifact.
- Envelopes: `GET /api/ui/clips/{id}/editor` ships `tracking_overlay` (null when
  layout.json absent/unusable) + `clip.format`; `GET /api/ui/jobs/{id}/studio`
  regions ship additive `format` (the D-V0-3 assignment for S4b).
- Render: `center_crop` on a PORTRAIT preset **CROPS** the clip's exact M6e window
  (first `crop_path` key; empty → clean `MediaError` naming the M6e producer);
  tiktok `_CENTER_CROP_VF` + landscape/square fit+pad unchanged. NO safe-zone entry
  for portrait45 (D-S4a-3 — C1 frame-derived geometry).
- Evidence: 18 pins `tests/test_studio_s4a_2026_12_12.py`; suite **1827/1**, ruff +
  ban-guard clean (backend-only); render assay: real ffmpeg burn → 1080×1350, no
  letterbox. Review 0 hard / 3 judgements (studio-redesign card S4a block).

**NEXT lane: loop B3 = S4b reframe stage UI** (aspect selector bound to the V0 format
mirror; crop overlay + safe-area guides + preview-crop; tracking visibility off
`tracking_overlay`) — `/next-lane` (queue authority: `docs/spec/loop-plan-2026-12-12.md`).

## Status addendum (2026-12-12 session 4h — studio-redesign S4b SHIPPED; reframe stage UI)
**S4b SHIPPED** (session 4h, branch `studio-redesign-s4b` off `main` @ `3f57cea`,
merged under the STANDING MERGE GO; lane = loop-plan B3). Long-lived facts:
- The studio "reframe" stage is LIVE (`ReframeStage` + `TrackingBoundary` in
  `web/ui/src/components/`): aspect selector = the FormatPreset enum
  vocabulary (drift-fenced pin), commits via the V0 `/format` mirror;
  re-layout via the existing `/rerender` relayout mirror; explicit tier-2
  burn proof via `/preview`. Boundary = the S4a overlay drawn over the
  WORKSPACE player (rAF, hold-step, 0.05 s downsampling, zero-is-valid).
  Facts + the CDP-caught sibling-video bug live in the clipper-ui skill's
  S4b addendum.
- Suite **1839 passed / 1 skipped**; CDP 18/18 on a seeded throwaway server;
  review 0 hard / 3 judgements (studio-redesign card §S4b status block).
- Prod viewing of S4a+S4b still needs `clipwebrestart` (user-managed).
- **NEXT: loop lane B4 = S5a caption preset library** (6–8 ORIGINAL presets
  over the 20-knob space, D6; assay frames under `assets/styles/refs/`; NO
  render-pipeline changes; `load_styles` may pick presets up with zero code
  change — verify first).

- **STUDIO-REDESIGN S5a SHIPPED 2026-12-12 (session 4i, branch `studio-redesign-s5a`, loop lane B4 — PHASE B continues):** caption preset library — 6 original presets (`boldkar`/`cleanlower`/`podstack`/`hookfirst`/`broadcast`/`quiet`) over the BURN-CONSUMED knob space only + burned assay refs for all 8 (`assets/styles/refs/`, `scripts/style_assay.py`). Key audit **D-S5a-1**: the M7a burn engine consumes only font/size/margins/max_words/max_chars/max_lines — color/bold/outline/shadow/karaoke/safe_top resolve but never burn (fence-pinned). **D-S5a-4 discovery (OPEN, future pipeline card):** first-render path ignores the style/override stack; only rerender applies it. Zero code change for the loader; default/compact frozen byte-identical. 22 pins, suite **1861/1**, ruff+ban-guard clean. Card `docs/spec/cards/studio-redesign-2026-12-11.md` §S5a = the S5b handoff. **NEXT: loop lane B5 = S5b caption studio UI.**

## Status addendum (2026-12-12 session 5a — dashboard-evolution plan APPROVED; D5 SHIPPED: loop tooling VENDORED)

- **DASHBOARD-EVOLUTION PLAN APPROVED (user, 2026-12-12):** the discovery/plan doc
  `docs/spec/dashboard-evolution-2026-12-12.md` (Home / My Projects / Asset Library
  IA on the existing glass SPA; job==project 1:1, zero new tables; "loop coding"
  finding = the agent session loop, no such product feature) is APPROVED. Phase D
  queued in `docs/spec/loop-plan-2026-12-12.md`: **D0** sidebar IA/nav refresh →
  **D1** My Projects (`#/projects`) → **D2** Home (recipe quick-start over the O0/O1
  mirrors + recent projects/clips; ≤1 tiny read-only backend addition) → **D3** Asset
  Library (`#/assets`, read-only `GET /api/ui/assets` over on-disk artifacts) →
  **D4 Brand Kit = roadmap record only, NO lane, no fake nav item.** B5–B8/C1–C4 run
  BEFORE Phase D.
- **LOOP TOOLING VENDORED (D5, this session):** the unattended driver now lives in
  the repo at **`scripts/loop/run-loop.sh`** (was an unversioned `~/lane-loop/`
  file). Runtime state stays OUTSIDE the repo (`~/lane-loop/` = logs + STATUS.md;
  override `LOOP_STATE_DIR`). Start/watch/stop + guards + env overrides:
  `docs/OPS-RUNBOOK.md` §9. Pins: `tests/test_loop_tooling.py` (5) — driver
  vendored+executable, guards intact (exact-line `grep -qx "LOOP-DONE"`; dirty-tree
  refusal; no sudo in command position), loop-plan checkbox/ledger grammar
  machine-checked, README false-claim sweep, runbook pointer. README's stale
  "Jinja fallback remains" claim is GONE; status table rebuilt (suite 1866).
- **NEXT: loop lane B5 = S5b caption studio UI.** Prod is still pre-O1 — every
  Phase A–D lane is invisible until the user runs `clipwebrestart`.

## Status addendum (2026-12-12 session 5b — studio-redesign S5b SHIPPED: caption studio stage, lane B5)

- **S5b SHIPPED + merged (branch `studio-redesign-s5b` off `07dfbe5`, commits
  `74eb8a6` spec-first → `2614b82` feat → fixup):** the studio's captions
  stage is LIVE — `CaptionsStage.tsx`: preview-left (stage-local
  `VideoPreview` + `CaptionOverlay` over the clip's `final.mp4`, D-S5b-1;
  unrendered clip = honest placeholder, knobs stay editable) + glass
  panel-right Presets/Font/Effects `GlassTabs`. Preset drafts expand from
  the editor envelope's ADDITIVE `styles[].caption` field (D-S5b-2 —
  zero new endpoints); apply commits via the EXISTING caption mirror
  CARRYING ALL 20 KNOBS through the new shared `lib/captions.ts` (the R3
  carry helper extracted — ONE copy, drift-fenced vs `mutations.py`'s
  parse sets); re-render + explicit tier-2 burn proof ride the existing
  mirrors; no autosave.
- **CaptionOverlay clock fix (mid-lane discovery, latent R3 bug):** the
  rAF clock queried the `<video>` inside the overlay's OWN subtree, but
  the video is a SIBLING in `VideoPreview` — the clock never advanced.
  Fixed via the `parentElement` discipline (same class as S4b's
  TrackingBoundary catch). If a future overlay misbehaves, check its
  clock's video query FIRST.
- **Effects honesty (D-S5b-3, amended):** preview-only labels on
  primary/highlight/bold/outline/shadow/karaoke/safe_top/
  safe_zone_platform (per D-S5a-1); `safe_right` is NOT blanket
  preview-only — it IS consumed, conditionally, as the side-margin
  fallback when margin_l != margin_r (rerender.py M9e-J1); enabled/
  burn_in/hook_enabled are consumed by the rerender pipeline (m9-11).
- Evidence: 14 pins red-first (`tests/test_studio_s5b_2026_12_12.py`),
  baseline 1866/1 → suite **1880 passed / 1 skipped**, ruff + ban-guard +
  tsc + build clean, **CDP 20/20** on a seeded throwaway server. Review
  0 hard / 3 judgements / 1 justified deviation (Font tab = live
  inventory, not the card's stale "13 families").
- **NEXT: loop lane B6 = S6a ClipAnything backend** (investigate →
  evaluate → build; honest NO-GO gate). Prod viewing of S5b (and
  everything since O1) still needs `clipwebrestart` (user-managed).

## Status addendum (2026-12-13 session 13 — USER REVIEW; product-refinement card PLANNED, Phase F queued)

- The overnight loop FINISHED (13 sessions, 19:14→00:01 UTC): Phases A–D all
  done, `main` @ `60dcb28`, suite **1970/1**, integration review clean
  (pipeline core untouched, auth/path/traversal/LIVE-confirm verified, dist
  fresh). Prod is STILL pre-restart — `clipwebrestart` is user-owed and
  gates visibility of everything.
- The user's first hands-on review produced **Phase F** (card
  `docs/spec/cards/product-refinement-2026-12-13.md`): F1 Home de-dup
  (remove the absorbed "Needs you" jobs list; Home/Projects/Assets get
  pinned DISTINCT purposes over one data layer) → F2 project cards open the
  STUDIO directly → F3 glass-unify Outbox+Users → F4 GPU glass + VISIBLE
  process identity (pure cmdline→label, inline not hover-only) → F5
  candidates registry inside the studio (existing envelope `registry` field,
  zero new endpoints) → F6 discover stage GATED on the S6a eval verdict
  (user-supervised; the loop never runs the inference) → F7 manual crop
  fine-tuning (CSS geometry over existing tracking data; commit via the
  existing layout mirror) → F8 batch layout updates (two-phase) → F9
  reframe-intelligence investigation (S6a-shaped; ReframeAnything is
  proprietary — equivalent capabilities on our own stack, no cloning
  language). Roadmap records (no lanes): XML export, 4K/upsampling, Brand
  Kit, deep studio↔asset reuse.
- **NEXT: loop relaunch from F1.** Grammar pins (`tests/test_loop_tooling.py`)
  re-run green after the Phase F queue edits.

## Status addendum (2026-12-13 session 23 — manual-crop card PLANNED, Phase G queued)

- Phase F SHIPPED via the loop (F1–F6, F8, F9; F7 skipped honestly — the
  layout mirror has no geometry channel, `LayoutOverrides` = 3 knobs
  `extra="forbid"`). `main` @ `461e7a2`, suite **2048/1**.
- **USER DECISION: manual crop IN.** Card `docs/spec/cards/manual-crop-
  2026-12-13.md`, **Phase G lanes G1–G5**. Design insight: the crop geometry
  channel mostly EXISTS — `ClipPlan.crop_path: list[CropKey(t,x,y,w,h)]`,
  M6-generated from face tracks, consumed generically by render (face_track =
  sendcmd `crop.cmd`). Manual crop = additive M9-pattern `manual_crop`
  override (normalized-center windows, format-derived w/h, overlap = hard
  422, gaps fall back to AI) merged per-KEY into the existing path at
  resolution — face_track render needs ZERO filter changes; center_crop gains
  an explicit-window static variant. AUTO stays default (unset →
  byte-identical, pinned); manual wins where set; F9 improves the fallback.
  Lanes: G1 pure core → G2 resolution/dirty/rerender → G3 render
  consumption (CPU-fixture proof) → G4 mirror (`POST
  /api/ui/clips/{id}/manual-crop`, clear = back to AI) → G5 studio ReframeStage
  drag UI (CSS geometry over the proxy, zero inference, keyboard-accessible).
- **NEXT: loop relaunch from G1.** Prod still pre-restart (`clipwebrestart`
  user-owed).

---
name: clipper-project
description: Project knowledge and operating rules for the clipper clipping pipeline at /home/rbilal/clipper. Use for any clipper task, milestone M0-M14 or later task cards, spec/docs work, stage scripts, dashboard ops, or debugging this project.
---

# Clipper project skill

## Standing rule (user directive 2026-12-12) — the session merges its own clean lane
The loop runs itself: one lane per fresh session (`/next-lane [card-slug]`; template
`.pi/prompts/next-lane.md` picks the NEXT lane named in `AGENTS.override.md`
§Current status, else the oldest unchecked card lane). **STANDING MERGE GO (user,
2026-12-12: "keep going and merging in main after each branch is clean"):** when a
lane is DONE — full suite + ruff (+ ban-guard/tsc/build for web) green, pre-landing-review
clean, docs sync committed — the session merges it itself: `git rebase main` if diverged
→ `git merge --ff-only <branch>` → `git push --no-verify origin main` (pre-push hook
blocks code pushes to main; the standing GO is the bypass authorization) + push the
branch too. Do NOT merge when: red tree, unfixed review findings, BLOCKED, or the user
withheld merge for that lane.

## Standing rule (user directive 2026-12-10) — docs sync every session
Every session that ships anything MUST end with: AGENTS.md progress entry + `docs/spec/milestones.md` pointer line + task-card lane statuses flipped + THIS skill and `clipper-ui` SKILL.md updated (status, new modules, long-lived facts) + committed. The mental model = these skills + AGENTS.md + card statuses; if they drift from repo reality, fresh sessions get sent the wrong way.

## When to use
Any task involving:
- the clipper repo (`/home/rbilal/clipper`)
- milestones M0–M14 or their sub-stages (e.g. M5a/M5b/M5C-0…M5C-2), or any card in `docs/spec/cards/` (quickclip, redesign, design-repass, perf — cards are the current working unit, not milestones)
- docs/spec files, contracts, prompts
- transcription, analysis, candidates, LLM scoring, selection, cuts, metadata/ClipPlans, face/layout, render, QC, posting
- debugging tests or `scripts/*_job.py` stage runners

## Project paths — do not invent paths
The project root is **`/home/rbilal/clipper`**. (It is NOT `/home/clipper` — that path does not exist.)

- Project root: `/home/rbilal/clipper`
- Docs root: `/home/rbilal/clipper/docs`
- Milestone/spec docs: `/home/rbilal/clipper/docs/spec/*.md` (milestones.md, m2.md, m3.md, m4.md, m5.md, m5c_status.md, m6.md, m7.md, m8.md, llm.md, contracts.md, scoring_prompt.md, pipeline.md)
- Source: `/home/rbilal/clipper/src/clipper` (contracts in `models/`, I/O in `adapters/`, stages in `stages/`). Web (M9f+M9g): `src/clipper/web/` — FastAPI app factory (`app.py::create_app(cfg, assets_dir=None)`), GET routes (`routes.py`) + POST mutation routes (`mutations.py` under `worker_lock`), Jinja2 templates (`templates/`), vendored static assets (`static/htmx.min.js` v1.9.12 + `app.css` + `mutations.js`) — served only via `clipper web [--host H] [--port P]` (flags, NOT positional; default `127.0.0.1:8000`, tunnel access, no auth) — mutation service layer in `src/clipper/qc_edits.py` (batch preview/apply + m9-13 one-step undo `QcUndoSnapshot`). Posting web (M10d): `src/clipper/web/posts.py` (sibling lane to `mutations.py`) — `GET /posts` (outbox table) + `GET /clips/{id}/posting` (eligibility/payload preview/dry-run default + typed-clip_id LIVE confirm) + HTMX POSTs `POST /clips/{id}/post`, `POST /posts/{id}/retry`, `POST /posts/{id}/cancel` — all DELEGATE to `post_worker` (`enqueue`/`process_due`/`retry_post`/`cancel_post` on `data/run/post.lock`, NEVER `worker.lock`); dry-run is the DEFAULT; errors redacted via `posts.redact()` + M10b adapter layer; `PostWorkerError` → 409 (lock held, holder PID best-effort) / 404 / 422 via registered exception handler; success = `200 + HX-Redirect: /posts`, failure = `4xx + HX-Retarget: #flash`
- Stage runners: `/home/rbilal/clipper/scripts/`: `ingest_job.py`, `transcribe_job.py`, `analyze_job.py`, `candidates_job.py`, `score_job.py [--mock]`, `select_job.py [--no-llm|--mock]`, `layout_job.py [--clip --layout --score-threshold --cpu-faces]`, `render_job.py [--clip --cpu-render]`; MANUAL (GPU0 free + PI stopped): `bench_m6.py`, `bench_m7.py`, `faces_preflight.py`, `render_preflight.py`, `llm_preflight.py`; installers (manual, never in tests): `install_models.sh`, `install_fonts.sh`; eval runners (CPU, user-run): `discovery_eval.py`, `ur6_eval.py` (UR-6a — subject-track eval bar; `--dry-run`/`--pins`/`--clip`/`--stride` knobs). `scripts/cuda_env.sh` MAY still be sourced before `layout_job.py` (still works) — but it is NO LONGER REQUIRED: the GPU face detector applies the same env IN-PROCESS via `src/clipper/cuda_env.py` (2026-12-06 dashboard fix; see Environment gotchas).
- Tests: `/home/rbilal/clipper/tests`
- Storage root (2026-12-08 → rai-storage HDD): `/mnt/rai-storage/clips` — DB at `/mnt/rai-storage/clips/clipper.db` (SQLite WAL); job artifacts under `/mnt/rai-storage/clips/jobs/<job_id>/`; downloads under `/mnt/rai-storage/clips/sources/`
- Venv: `/home/rbilal/clipper/.venv`
- Rules + progress (authoritative for "what is done now"): `/home/rbilal/clipper/AGENTS.md`

`config.py` uses a `CLIPPER_` env prefix, reads `.env`, and (since 2026-12-08) **actually loads `config.yaml` from the CWD** (precedence: defaults < yaml < `CLIPPER_DATA_DIR` env). `paths.data_dir` is now `/mnt/rai-storage/clips` (the 2TB rai-storage HDD; pre-migration it was CWD-relative `./data`). `Config.load_config` health-gates the root: unmounted `/mnt/*` or unwritable → typed `StorageError`. Always `cd /home/rbilal/clipper` before running anything. Never use `~/clipper` (wrong).

## Startup ritual — every task
1. `cd /home/rbilal/clipper`
2. Read `AGENTS.md` — rules + current progress (authoritative for what is done now)
3. Read `docs/spec/milestones.md` for history; read the spec for the milestone in the task card (e.g. `docs/spec/m5.md`, `docs/spec/llm.md`)
4. Read only the files listed in the task card. Do not load the whole repo into context.
5. Activate the venv and verify:
   ```bash
   source .venv/bin/activate
   which python
   python -c "import sys; print(sys.executable); assert sys.prefix != sys.base_prefix"
   ```
6. `git status --short`
7. Create the branch named in the task card (convention: `<milestone>-<slug>`, e.g. `m5c2-selection-stage-tests`)
8. If venv activation fails: write `BLOCKED.md` and stop. Never use system python.

## Milestone map
- M0–M4: scaffold/ingest/transcribe/analyze/candidates
- M5: LLM scoring — M5a runtime/client/contracts, M5b scoring stage, M5c selection+cuts+metadata
- M6: GPU face analysis, tracking, layout decision, crop path (fills `layout`/`crop_path` in draft ClipPlans). COMPLETE incl. M6f (`face_follow`) + M6g (`bridge_tracks`).
- M7: GPU render (NVDEC/NVENC), captions, hook overlay. COMPLETE (M7a–M7f) + M7g/M7h caption fixes + **M7i-1 (2026-12-12): hook overlay REMOVED from `words_to_ass` (no Hook style/event for any format; `hook_overlay` stays as metadata data; `cfg.clips.hook_overlay_duration` retired-from-consumption — `docs/spec/m7.md` M7i-1)**. Residual: pasted bench_proof from `bench_m7.py`.
- M8: worker orchestration, one job at a time. **M8a DONE** (spec `docs/spec/m8.md`: 9 coarse stages in `worker_plan.STAGE_PLAN` — prep→transcribe→analyze→candidates→scoring→selection→clip_plans→layout→render; coarse skip only when all required fine stages are done + artifacts exist + `schema_version==1`; job states `queued→running→awaiting_qc` (≥1 clip) / `done` (zero clips, valid) / `failed`; retry ONLY via explicit `--retry` = `db.reset_failed_stages`; per-job `report.json` = `JobReport` schema_version=1 + `job_reports` table (migration v3); contracts in `models/worker_artifacts.py`; pure `worker_plan.py`; additive `db.py` helpers; M8 never touches Ollama 11434, LLM stages reuse `managed_ollama`). **M8b DONE** (`worker.py`: `StageRunner`/`FakeStageRunner`, `worker_lock` on `data/run/worker.lock`, `run_job` (skip/done/failed + `report.json` file + clean `WorkerError`), `run_next` once/loop; CLI `run JOB_ID [--retry]` / `run --next [--loop] [--poll S]` / `status JOB_ID` / `ls [--state]` / `report JOB_ID`; tests inject fakes into the `clipper.cli._stage_runners` hook). **M8c DONE** (`worker_stages.py`: one `CoarseRunner` per coarse stage wrapping EXACTLY ONE existing M1–M7 stage function with its adapters — no reimplementation; `STAGE_RUNNERS` keyed by the exact `STAGE_PLAN` names; `clipper.cli._stage_runners` now returns the REAL map; LLM routing per spec: `scoring` always under ONE `managed_ollama` (torn down on success AND failure), `clip_plans` only when ≥1 selected (zero selected → `client=None` + runtime never entered; managed `LLMError` → warn + `client=None`, job never fails), `selection`/`layout`/`render` NEVER enter it; `manage_runtime=false` untouched — main Ollama 11434 never modified; runners never self-lock/spawn/subprocess — the M8b loop is the only gate). **M8 COMPLETE (M8a+M8b+M8c) — `clipper run JOB_ID` drives the real M1–M7 pipeline.** No watch folder, no systemd until the card says so.
- M9: QC **dashboard** hosted on the Linux server (FastAPI/Jinja2/HTMX per config/docs) — the user operates the pipeline from a browser: toggles for face tracking, captions on/off, placement/margins, thresholds, explicit layout choice.
- M10: posting outbox — DESIGN DECISIONS RECORDED 2026-12-03 in `docs/spec/m10.md` (m10-1…m9 + m10-10 + m10-11). **SHIPPED M10a (contracts + posts migration v4 + pure `posting.py`), M10b (`adapters/post.py` YouTube/Manual/TikTok/Instagram + `adapters/credentials.py`), M10c (`post_worker.py` enqueue/process_due/run_loop/retry/cancel on `data/run/post.lock` — NEVER `worker.lock`; CLI `post`/`posts`/`post-retry`/`post-cancel`/`post-run`; m10-11 `scheduled` state + `--at`), M10d (posting web surface `src/clipper/web/posts.py`: `GET /posts` outbox table + `GET /clips/{id}/posting` eligibility/payload-preview/dry-run-default + typed-clip_id LIVE confirm + HTMX POSTs post/retry/cancel delegating to `post_worker`; 409-with-holder-PID on `post.lock` contention; redacted errors; suite 1121 passed, ruff clean, committed 2026-12-03 on `m10d-posting-ui`).** M10 core lane (m10-1…m10-11) COMPLETE through M10d. **M10x (card `docs/spec/cards/social-posting-2026-12-10.md`): Y1 `post-auth youtube` LIVE-run proven + m10-12 export-path fix (`3edadcc`) + T1/I1 CODE SHIPPED 2026-12-10 (branch `social-posting-2026-12-10`) — live `TikTokAdapter` + `InstagramAdapter` (R2 via `s3sign.py` pure SigV4, proven vs the official AWS get-vanilla vector), additive platform secrets (`load_tiktok/load_instagram/load_r2` + `posting.{tiktok,instagram,r2}_credentials_file` 0600 files), `post-auth tiktok`/`post-auth instagram` bootstraps, `UNIMPLEMENTED_NOW` emptied — all 4 platforms have live adapters. **Y2 LIVE 2026-12-10 (session 3g — user lifted the hold for YouTube):** two real uploads to the dedicated **SnipSync** channel (`@snipsync-v8x`, clipperqc account), both read-back-verified `private`: `shorts/sV-3LFXfXKk` + `shorts/hsTI6ItL9U0`. Live lessons: `posting.timeout_s` 30→600 in config.yaml (100–200 MB uploads); **`401 youtubeSignupRequired` = account needs a browser-created YouTube channel before any API upload**; **m10-13** `clipper post --title/--description` per-enqueue overrides (M4 metadata can be transcript junk; overrides ride the existing pure `PostingOverrides` channel — no new pure surface). REMAIN: T1/I1 live proofs (user: TikTok dev app; R2 bucket + Meta app), T2 audit flip, O1 post-to-all, O2 outbox design pass (+ dashboard post-form title fields), M4 metadata-quality card. Suite 1816.**

## Project direction & design paradigms (added 2026-11-25 — bind all future decisions to these)

The user reviewed real clips (job `7d187d98…`, TED-stage footage `test_media/ted/ted_x.mp4`) and set the direction:

1. **General content, not just one source.** Clips come from TED talks, shows/episodes, any horizontal-to-vertical reframing content. Face tracking must behave on low-confidence small faces too (e.g. YuNet top prob ~0.5 on stage footage never clears the old 0.6 bar).
2. **Face-stabilized zoom.** Even "zoom" (center_crop) clips should subtly follow the face so the person stays in frame; tracking is a continuous refinement, not either/or (full face_track vs static center_crop).
3. **Dashboard-first design.** M9 is a server-hosted dashboard controlling these knobs. Therefore EVERY user-facing behavior knob must be:
   - a **config default** (`cfg.`, read through `config.py`), and
   - overridable **per job / per clip** (precedent: `forced_layout` / `layout_source="manual"` in the M6e layout stage), and
   - plumbable as a pure function argument so the UI/stage API can pass overrides without new code paths.
   Do NOT hardcode behavior constants into stages/adapters. Tests stay CPU-only via fixtures.
4. **Spec-before-code.** Behavior/constant changes to completed milestones (M6d pan law, M7a caption format, thresholds) require a dated decision entry in the relevant `docs/spec/m#.md` (new decision number, old values recorded) BEFORE the code change; mirror contract changes in `docs/spec/contracts.md`; update `AGENTS.md` + `milestones.md`.
5. **Diagnosis evidence.** When a stage "fell back" or "found 0 faces", check the artifact metadata first (`layout.json`: `layout`, `face_track_count`, `layout_source`, `dominant_persistence`), then probe the raw detector scores on the actual frames (CPU ORT or `Cv2CpuFaceDetector` debug path) before touching thresholds. Note: `cv2.FaceDetectorYN` returns a `cv2.Mat`, NOT a `numpy.ndarray` — `isinstance(r, np.ndarray)` is the wrong emptiness check (returned -1 int = no faces).
6. **Karaoke (M7h lesson):** ASS format tags do NOT consume text — never duplicate the word around `\kf` (doubled subtitles, e.g. `Oh,Oh, there'sthere's`). `\c` color overrides do NOT recolor `\kf` karaoke parts (unsung falls back to the style SecondaryColour — that's why the old inline-`\c` form rendered RED, not yellow). Correct form: emit each word ONCE as `{\kf<cs>}<word>`; karaoke colors live in the Caption STYLE: `PrimaryColour=&HFFFFFF&` (sung white), `SecondaryColour=&H00FFFF&` (unsung yellow).
7. **Render assay rule (M7g/M7h pattern):** before/after ANY caption or ASS change, burn the ASS onto a solid `testsrc`/grey 1080x1920 frame with the real ffmpeg+libass and measure/eyeball (the mock-subprocess tests assert command strings, not pixels — both M7g and M7h bugs were invisible to them).
8. **Known-good facts (2026-11-25):** YuNet model `data/models/yunet.onnx` is byte-identical to official OpenCV Zoo (md5 `4ae92eeb150c82ce15ac80738b3b8167`). ffmpeg here is 4.4.2: `scale_cuda` has NO `format` AVOption — do not add `:format=nv12` back. ASS events MUST start with uppercase `Dialogue:` (libass silently drops `dialogue:` lines — this was the M7 caption bug).

## Session pattern for behavior changes (use for any new knob/fix)
1. Startup ritual (below) → `git status` → named branch.
2. If touching a completed milestone's contract/constants: spec decision entry FIRST, record old values (M6f/M6g/M7h all followed this).
3. Pure-logic changes (`layouts.py`, `captions.py`, `tracking.py`) stay I/O-free and fixture-tested; caption/ASS changes additionally get the render assay above.
4. New user-facing knobs: `config.py` default + `config.yaml` entry + (when per-clip relevant) the override parameter threaded through the stage's public function (existing pattern: `forced_layout`, `frame_reader`, `clip_id`).
5. Acceptance commands pass (venv, paste outputs), ruff clean, AGENTS.md + milestones.md updated, committed on the branch. STOP at the milestone boundary.

**Stale-map warning:** the old "Future Milestones" block in `AGENTS.md` (M6=quality gate, M7=cut refinement, M8=reframe, M9=captions, M10=QC+outbox) is a SUPERSEDED plan — selection/cut refinement was absorbed into M5c, and M9 is a DASHBOARD (see direction rules above), not "QC+outbox". `docs/spec/milestones.md` mixes old and new entries; trust the milestone specs + the task card over any conflicting list. `config.yaml` has `faces:`, `captions:`, `render:` blocks (1080x1920, crf 14, `h264_nvenc`).

**Status at 2026-11-25 (historical, superseded by the Status section below):** M0–M5c, M6 (a–e), M7a–M7f DONE (first real GPU render + bench proof exist). Open work agreed with the user: (a) caption `Dialogue:` case fix [M7 bug fix — DONE, M7g], (b) face-stabilized center crop (follow mode — DONE, M6f), (c) dashboard/config surface groundwork [now covered by M8a/M8b + M9].

## Status (updated after M7 + M7h/M6g + M8a + M8b + M8c + M9a–M9f)
- **LOOP LANE G5 — MANUAL CROP STUDIO UI SHIPPED 2026-12-13 (session 28, branch `manual-crop-g5`): PHASE G COMPLETE — THE ORDERED LOOP QUEUE IS EMPTY.** All 5 spec-first verdicts (`3dded75` verdicts → `3609db2` feat + `f3cf4f2` fix, ff-merged under the standing GO). ADDITIVE **`manual_crop` on the CLIP EDITOR envelope** (`resolve_manual_crop(plan)` — always present, resolution never fails; `manual:false` IS the AUTO state; the STUDIO region is fenced untouched by a pin; settles G4 verdict 7's deferred decision; TS field optional → stale server degrades honestly). NEW **`components/ManualCropPanel.tsx`** in the studio Reframe stage: AUTO/MANUAL QuietBadge (reads the RELOADED envelope, never the toast) → on-demand opener → own native-aspect VideoPreview over the full proxy + normalized window rect (four dimmed scrims, hairline rim) + pointer-capture drag (setPointerCapture) + arrow-key nudge + a TIME-EXTENT segment strip (two role="slider" edge handles — D-G5-2: "resize" = duration; spatial w/h stays format-derived per D-MC-1) + TWO-PHASE LOCAL draft → explicit APPLY (reset-to-draft; APPLY = POST the G4 mirror `{clear:true}` for RESET TO AI; >1 SAVED window BLOCKS the editor with an honest note, D-G5-4) + re-render queue message + envelope reload. NEW pure **`lib/manualcrop.ts`** (JSX-free): `cropCellFractions` (MIRRORED FROM `layouts._track_window`), `clampCenter` (MIRRORED FROM the merge origin clamp), `clipDuration` (mirrors `effective_cut`), `ratioParts`, r2/r4 FLOOR rounding (a client value never rounds UP past the server's duration bound), step constants (STEP_PX=1, EDGE_STEP_S=1, NUDGE=0.001; Shift ×10). **The node harness is a REAL behaviour test**: `tests/test_manualcrop_g5_2026_12_13.py` runs the actual TS through `node --experimental-strip-types` against the ACTUAL Python `_track_window` (8 cases ≤0.0001) + real `resolve_manual_crop` windows (clamped centers land exactly on server output) + `effective_cut` parity — drift fails the suite. 15 pins incl. a11y key-path (Enter+Space open / Escape close / focus-restore / aria-pressed) + mirror-reuse + two-phase + blocked-note + dist-hook/ban-guard. Suite **2145/1**, ruff+ban-guard+tsc+build clean; **CDP 22/22** on a seeded throwaway server (AUTO→draft seeded OFF-CENTER from the AI track→real pointer drag Δ=120px zero disk writes→APPLY→MANUAL badge + disk window + queued task→ArrowRight nudge→segment drag 0:05→RESET→AUTO + disk cleared; >1-window API state BLOCKED; 390px; console clean). Review 0 hard / 3 judgements (card §G5 outcome). CDP harness lessons: viewport coords for Input.dispatchMouseEvent (scroll panel into view / tall viewport); orphan chrome from a crashed smoke pollutes the next run's console buffer; bracket pkill patterns; re-seed between runs. **NEXT: LOOP-DONE — user planning pass owed (GPU NVENC proof of manual geometry, multi-window/per-segment editor, F9 build, F7 roadmap verdict, `clipwebrestart`).** Prod pre-restart until user runs `clipwebrestart`.
- **LOOP LANE G4 — MANUAL CROP MIRROR + SERVICE SHIPPED 2026-12-13 (session 27, branch `manual-crop-g4`):** all 7 spec-first verdicts (`eb953eb` verdicts → `0603efb` feat, ff-merged under the standing GO) — the manual-crop COMMIT CHANNEL is live. NEW **`qc_edits.set_manual_crop(clip_id, manual, cfg, conn)`** beside `set_manual_cut` (trim-lane setter discipline: `worker.worker_lock`, 404 on unknown job, validate BEFORE any write — rejected edit leaves `clip_plans.json` + `clips` row byte-identical; duration bound = the clip's EFFECTIVE-CUT length via `overrides.effective_cut(legacy_ok=True)` per G1 verdict 4; `ManualCropError` → `QCEditsError(str(exc))` VERBATIM via the existing 422 dispatcher — no new exception type; `manual=None` IS the clear path). **`mutations.apply_manual_crop` = the ONE body-parse copy** — structured JSON `{"windows": [{start_s,end_s,center_x,center_y}], "clear": bool}` NOT `_flat_form`; `_MC_WINDOW_FIELDS` derived from `ManualCropWindow.model_fields`; JSON-number honesty (bools/strings/missing → concrete `window {i}: {field} must be a number`); unknown window keys refused concretely (parser-level `extra="forbid"` discipline — extras never reach the model); `clear: true` ≡ empty/absent windows → `None`, clear wins; 404 before 422. Mirror **`POST /api/ui/clips/{id}/manual-crop`** (uimutate.py, after `api_rerender`) → apply-half → enqueues the EXISTING Q6 rerender task `{"relayout": false, "cpu_render": false}` (G2 verdict 2 — manual never relayouts); dedupe honesty: `TaskAlreadyQueued` → 200 "· re-render already queued", never 409 after a saved write; clear also enqueues (stale-mezzanine honesty left to the task's dirty-set). 15 red-first pins `tests/test_manualcrop_g4_2026_12_13.py` (task-payload proof from the row, verbatim 422s + nothing-written to either store, clear ×3, replace-never-merge, unknown clip 404). Suite **2130/1**, ruff+ban-guard clean; review 0 hard / 3 judgements. NO UI in this lane — G5 owns the studio-side reads (additive-envelope-field decision at G5 lane time). **NEXT lane: G5 — studio ReframeStage manual controls** (last G lane: AUTO/MANUAL state, drag+resize over the proxy, keyboard-accessible, reset-to-AI, CDP drag probe end-to-end through this mirror). Prod pre-restart until user runs `clipwebrestart`.
- **LOOP LANE G3 — MANUAL CROP RENDER CONSUMPTION SHIPPED 2026-12-13 (session 26, branch `manual-crop-g3`):** all 7 spec-first verdicts (`c226755` verdicts → `6506c0a` feat, ff-merged under the standing GO). `adapters/render.py` tiktok center_crop STATIC branch consumes the EFFECTIVE path's t=0 key (`crop=w:…:h:…:x:…:y:…`, w/h = the M6e cell) when `resolve_manual_crop(plan).manual` — manual + empty `crop_path` = clean `MediaError` naming the M6e producer; manual UNSET = `_CENTER_CROP_VF` BYTE-IDENTICAL (pinned); portrait45 (S4a) + landscape fit_pad branches flow unchanged (both pinned; fit_pad = manual no-op by design). NEW pure **`manualcrop.clamp_notes(manual, crop_path, *, source_w, source_h)`** — mirrors `merge_manual_path`'s `_even_axis` arithmetic exactly; one note per window per axis (clamp + degenerate "pinned to 0"); unset/empty/clean → `[]`; `rerender_clip` logs one warning per note before merging (D-MC-5). ADDITIVE **`manual_crop: bool = False`** on `RenderArtifact` + `ClipLayoutArtifact` (schema_version stays 1; pre-G3 artifacts validate at the default — pinned); writers record `resolve_manual_crop(plan).manual` on render.json (`stages/render.py`, `rerender.py`) + layout.json (`stages/layout.py`). **Worker first-render does NOT merge** (verdict 3 — manual is a QC-stage fix; raw AI path reaches the adapter, the flag is still honest; takes effect on the rerender lane). face_track/face_follow: ZERO adapter changes (boundary pins — G2 already lands the effective path). `FixtureRenderAdapter` unchanged. 23 red-first pins `tests/test_manualcrop_g3_2026_12_13.py` incl. the **real-ffmpeg CPU proof** (skipif-guarded, no GPU/CUDA): red|green split 1920×1080 — cx=0.9 manual window provably MOVED the crop (avg-output-color probe) vs mixed unset control + face_track sendcmd consumption of a merged path. Suite **2115/1**, ruff+ban-guard clean; review 0 hard / 2 judgements. **HANDOFF: GPU NVENC proof of manual geometry = user-supervised** (`source scripts/cuda_env.sh` + render a manual-windowed clip; recorded-not-blocking). **NEXT lane: G4 mirror + service** (`POST /api/ui/clips/{id}/manual-crop` set/replace/clear; `ManualCropError` → verbatim 422; clear = back to AI; durable rerender task). Prod pre-restart until user runs `clipwebrestart`.
- **LOOP LANE G2 — MANUAL CROP RESOLUTION + DIRTY-SET + RERENDER WIRING SHIPPED 2026-12-13 (session 25, branch `manual-crop-g2`):** `overrides.resolve_manual_crop(plan) -> ResolvedManualCrop` (NEW model beside `ManualCrop` in `models/__init__.py`, m9-9 shape: `manual` / merged `windows` / `sources: {"crop_path": "clip"|"ai"}` — **resolution NEVER rejects**; validation stays in `manualcrop.validate_manual_crop`, G4 owns the verbatim-422 coercion). `"manual_crop"` = its OWN dirty token (NOT a `"layout"` alias — invalidates the video pass, never relayouts). `rerender_clip` merges the EFFECTIVE path via `merge_manual_path` with source dims from the clip's OWN `layout.json` (`source_width`/`source_height`), lands the merge on the `render_plan` copy (input plan never mutated), coerces `ManualCropError` → concrete `RerenderError`. `None` ≡ `ManualCrop(windows=[])` — ONE normalized compare; `"manual_crop"` added to `_FIRST_RENDER_CLEARED_FIELDS` + preview staleness. 18 red-first pins incl. end-to-end through the REAL `FixtureRenderAdapter`: `crop.cmd` differs in-window, **BYTE-IDENTICAL when unset**, no-op path never reaches the adapter. Suite **2092/1**, ruff+ban-guard clean; commits `17b6dac` (verdicts) → `482cddc` (feat); review 0 hard / 2 judgements / 1 flagged (center_crop + manual = geometry no-op until G3 — card lane order). **NEXT lane: G3 render consumption** (center_crop explicit-window static variant + D-MC-5 render.json/layout.json honesty flags; CPU-fixture proof, GPU proof recorded-not-blocking). Prod pre-restart until user runs `clipwebrestart`.
- **LOOP LANE G1 — MANUAL CROP CONTRACT + PURE CORE SHIPPED 2026-12-13 (session 24, branch `manual-crop-g1`):** `ManualCrop`/`ManualCropWindow` (`extra="forbid"`, windows list per D-MC-2) beside `CropKey` in `models/__init__.py` + ADDITIVE `ClipPlan.manual_crop: ManualCrop | None = None` (M9 pattern, `ClipPlansArtifact.schema_version` stays 1, pre-G1 rows read back None — pinned). NEW pure `src/clipper/manualcrop.py` (render_paths/layouts discipline): `ManualCropError(ValueError)` (G4's 422-coercion type) + `validate_manual_crop` (sorted / disjoint — overlap = HARD error / `start>=0`,`start<end` / finite centers 0..1 / optional `duration_s` bound) + `merge_manual_path(crop_path, manual, *, source_w, source_h)` — per-KEY D-MC-3: inside-window keys take clamped EVEN-int x/y (t/w/h kept = format-derived), gaps + out-of-window keys byte-identical, degenerate axis → 0, input never mutated; **zero-is-valid = None/empty windows → the INPUT LIST RETURNED BY IDENTITY**. Lane verdicts recorded in the card §G1 BEFORE code — key fact: **the AI grid rounds x/y to ARBITRARY ints (`layouts.py int(round(...))`), NOT even** — D-MC-3's even rounding is applied to the MANUAL path only (4:2:0-chroma-safe); the AI path is untouched. 26 red-first pins; two m9 additive-field fences re-aimed (Q4 pattern). Suite **2074/1**, ruff+ban-guard clean. **NEXT lane: G2** — CLIP-layer resolution in `overrides.py` + `"manual_crop"` dirty token + effective path through the rerender lane. Prod pre-restart until user runs `clipwebrestart`.
- **LOOP LANE F9 — REFRAME INTELLIGENCE INVESTIGATION COMPLETE 2026-12-13 (session 22, branch `product-refinement-f9`, docs-only):** deliverable = **`docs/spec/studio-reframe.md`** (S6a-shaped) — code-verified capability map (facedec/tracking/layouts/shots/words/energy all persisted per clip ⇒ zero-new-inference, zero-GPU focus pass) + tiered new-work map (Tier 1 pure correlation: speech-linked crop focus + deterministic genre heuristics + N-column panels; Tier 1b LLM fallback; Tier 2 heavy inference user-gated) + D-F9-1…5 + frozen contract draft (additive `focus`/`genre` fields) + frozen eval bar G1–G5 + ReframeAnything honesty note. Verdict INVESTIGATION COMPLETE — BUILD PENDING (eval CPU-only; own BUILD card is the other gate). Suite 2048/1 pre/post. **PHASE F COMPLETE — ORDERED LOOP QUEUE EMPTY; next `/next-lane` prints LOOP-DONE; user planning pass owed (F9 build, F7 un-skip, `clipwebrestart`).**
- **LOOP LANE F8 — REFRAME BATCH LAYOUT UPDATES SHIPPED 2026-12-13 (session 21, branch `product-refinement-f8`):** studio ReframeStage multi-select applying format/style-preset/layout-knobs to N clips through the EXISTING per-clip mirrors (job-page BatchApplyPanel NOT duplicated). Studio envelope regions gain 4 additive carry fields (`style_id`/`font`/`safe_zone_platform`/`layout_overrides`, same rail plan, zero new endpoints; stale server → honest degradation) — the batch CARRIES each clip's current layer because `apply_layout` REPLACES it (hazard-pinned); default keep-current-per-clip. `BatchReframeSection.tsx`: pure zero-write preview → explicit "APPLY TO N CLIP(S)" → sequential per-clip loop, own try/catch, verbatim rows, "N updated · M failed", NO fake undo. 16 red-first pins; suite **2048/1**, CDP 32/32 (held worker lock → 3 verbatim 409 rows + zero writes; carry preserved; format-only pass); review 0 hard / 2 judgements. Key commits `72a2813` → `4e89f1b`, merged + pushed. Harness lessons: mutation mirrors 404 without `clips` DB row twins in seeds; flock-holder sidecars must mkdir `run/` first. **NEXT lane: F9 Reframe intelligence investigation (S6a-shaped; PARTIAL/NO-GO are successful outcomes).** Prod pre-restart until user runs `clipwebrestart`.
- **LOOP LANE F7 — REFRAME MANUAL CROP SKIPPED 2026-12-13 (session 20, branch `loop-f7-skip`, docs-only):** the manual-crop commit channel the lane's acceptance presupposes DOES NOT EXIST — `LayoutOverrides` = 3 knobs `extra="forbid"` (no geometry); no clamp logic on the layout path; `layout_source="manual"` = forced layout CHOICE, not manual geometry; crop windows live in the frozen M6e/render core (card §3 forbids contract changes without their own card). Drag UI without a commit channel = no-op UX — not attempted. Card §F7 carries evidence + the user-owed un-skip decision (own contract card vs drop). **F8 UNAFFECTED** (rides existing `/format` + layout-knob mirrors). Suite 2032/1 pre/post (no code). Ops: github.com unreachable all session — F6 + session-20 pushes PENDING. **NEXT lane: F8 batch layout updates.**
- **LOOP LANE F6 — DISCOVER STAGE (PENDING BRANCH) SHIPPED 2026-12-13 (session 19, branch `product-refinement-f6`):** the S6a eval verdict is EVAL-PENDING (user-supervised GPU session; loop never runs the inference), so per card §F6 the studio Discover stage ships the HONEST STATUS PANEL (`DiscoverStage.tsx`: what discovery is — Option A re-ranks the EXISTING M4 corpus, advisory + rank-limit; D-S6a-1…5; eval bar G1–G5; EVAL-PENDING + reason; BLOCKED.md + `studio-discovery.md` §6–§8 unblock pointers) with ZERO backend surface (D-F6-1…3 spec-first; contract-frozen pins fence `api.ts`/`uimutate.py`/`routes.py` against premature `discovery` wiring — the BUILD sub-step ships only on GO); discover stub REMOVED (S7 pin re-aimed; STUBS now empty). 8 red-first pins; suite **2032/1**, CDP 15/15 first run; review 0 hard / 2 judgements. Key commits `a80e0de` → `c6b1d74`, merged + pushed. **BLOCK RECORDED: S6a EVAL+BUILD skip entry stands.** **NEXT lane: F7 Reframe manual crop fine-tuning.** Prod pre-restart until user runs `clipwebrestart`.
- **LOOP LANE F5 — CANDIDATES STAGE: THE REGISTRY INSIDE THE STUDIO SHIPPED 2026-12-13 (session 18, branch `product-refinement-f5`):** the studio envelope (`GET /api/ui/jobs/{id}/studio`) gains ONE ADDITIVE `registry` field built by the EXACT SAME `routes.candidate_registry(app, job_id)` helper the job-detail envelope calls (D-F5-1 — one artifact reader, parity pin, zero new endpoints AND zero new fetch families; additive optional `registry?` on `UiStudioEnvelope` + `refined?` on `UiRegistryRow`, stale server degrades honestly). `components/CandidatesStage.tsx` (D-F5-2/3): GlassCard rows, shared `scoreTone`, the job page's EXACT decision vocabulary (parity-pinned copy — `selected`/`suppressed by`/`gated out`/`cut rejected`/`not selected`), NAVIGATION-ONLY (no mutation calls; selected rows deep-link to `#/clip/<id>` through an exact refined-cut→region join ≤0.01 s — a miss or unselected row falls back to the job page), quick-mode score-pill gate (QuietBadge + honest note), zero-is-valid triad (helper note verbatim / designed empty state / caught-up note). Candidates stub REMOVED from StudioPage (the S7 stub-survival pin re-aimed — discover survives until S6b). 14 red-first pins `tests/test_refinement_f5_2026_12_13.py`. Suite **2024/1**, ruff+ban-guard+tsc+build clean, **CDP 16/16 FIRST RUN** on a seeded throwaway server (join click lands on the editor; quick = zero pills; note states honest; 390px clean). Review 0 hard / 2 judgements. Key commits `e482b57` → `fa551d3`, merged `--ff-only` + pushed. Harness lessons: a seed script's long-lived sqlite conn held the WAL write lock across loop iterations while `Database.create_job` SILENTLY swallows "database is locked" (returns False) — seeds must commit per-iteration and assert create_job's return; the force-select word in a tsx COMMENT re-tripped the scanner fence (recurrence). **NEXT lane: F6 Discover — HARD GATE on the S6a eval verdict (user-supervised GPU session; SKIP-record candidate until then).** Prod pre-restart until user runs `clipwebrestart`.
- **LOOP LANE F4 — GPU PAGE: GLASS + VISIBLE PROCESS IDENTITY SHIPPED 2026-12-13 (session 17, branch `product-refinement-f4`):** the identity is a PURE BACKEND function `hostmon.process_label(cmdline, name, max_len=40)` (D-F4-2 — the module that owns the /proc contract gains the pure half; NUL- or space-joined cmdline, first meaningful token, interpreter+script join, dead-pid/empty → driver name verbatim, `…` truncation) surfaced as the ADDITIVE `label` field on every `GET /api/gpu` process row via `_enrich_processes` (zero new endpoints, cached payload never mutated in place, TS type gains optional `label`). GpuPage restyled per D-F4-1: GPU cards / host / occupancy / admin power form → `GlassCard` (notices keep the bordered treatment; the no-GPU empty state moved too — it reads as a surface), per-file `btnCls` glass-ctl buttons, glass select + `PillInput` watts input, h1 convention + `data-role="gpu-page"`/`"gpu-process-label"`. Rendering is INLINE `p.label ?? p.name` (D-F4-3) with the full cmdline as tooltip; behaviour-identical fence (D-F4-4) incl. occupancy semantics. 16 pins red-first `tests/test_refinement_f4_2026_12_13.py` — the pure-function pins are REAL behaviour tests. Suite **2010/1**, ruff+ban-guard+tsc clean, **CDP 14/14** on a throwaway server with REAL `nvidia-smi` (the strata pid gave a REAL live row: inline label `strata`, driver name = long path, cmdline in tooltip). Harness lessons: versioned interpreter names (`python3.11`) exposed the interpreter gap in the CDP launcher itself (pin-first fix `python*` prefix); CDP caught a REAL 390px overflow — fixed pid/user/MiB columns escaped the card, user column collapses below `sm` (S2d law), control probe isolated the route. Key commits `de333fb` → `22f874e`, merged `--ff-only` + pushed. **NEXT lane: F5 Candidates stage: registry inside the studio.** Prod pre-restart until user runs `clipwebrestart`.
- **LOOP LANE F3 — GLASS UNIFICATION: OUTBOX + USERS SHIPPED 2026-12-13 (session 16, branch `product-refinement-f3`):** the R4-era `PostsPage` + `UsersPage` containers → S0 `GlassCard` (D-F3-1 — notices keep the small bordered treatment, D3 precedent; GlassPanel/GlassTabs N/A — no tabs/panel on these pages); buttons → the ONE established glass-ctl material (`glass-ctl … rounded-r1 border-glass-edge bg-glass-2 glass-surface-strong`, CaptionsStage/ExportStage precedent — per-file copy, shared-export extraction is a recorded follow-up); add-form text inputs → `PillInput`, role selects glass at native density (D-F3-3); h1s → the new-page convention `text-2xl font-medium tracking-tight` + `data-role="posts-page"`/`"users-page"` CDP hooks (D-F3-4). Behaviour IDENTICAL (D-F3-5, pinned): endpoints, 5 s non-terminal poll gate, busy gating, TERMINAL set, m10-5 retry surface, admin-denied branch, ClipPostingPage two-step LIVE confirm (NOT restyled — scope-fenced by a pin). 10 fence pins red-first (`tests/test_refinement_f3_2026_12_13.py`). Suite **1994/1**, ruff+ban-guard+tsc clean, CDP 21/21 seeded (computed blur, cancel/add/remove end-to-end, both themes, 390px); review 0 hard / 2 judgements. Key commits `ec591cb` → `e4c32e2`, merged `--ff-only` + pushed. Its NEXT pointer is superseded — F4 shipped (see above). Prod pre-restart until user runs `clipwebrestart`.
- **LOOP LANE F2 — PROJECTS OPEN THE STUDIO SHIPPED 2026-12-13 (session 15, branch `product-refinement-f2`):** ProjectCard (grid) + JobRow (list) PRIMARY click/title → `#/job/<id>/studio` through ONE named `primary` var (grid/list parity); QC/job-detail stays an explicit "QC / job detail" secondary — retirement gate honoured + pinned (JobDetailPage + `#/job/<id>` route untouched; its retirement is a separate user-validation lane); the old "open studio →" link ABSORBED into the primary (pinned absent); Home recent-project cards re-aimed per card §0.2 (Home stays routing/recency-only). No D1 pin needed re-aiming (verified — defensive clause). 7 fence pins red-first (`tests/test_refinement_f2_2026_12_13.py`). Suite **1984/1**, ruff+ban-guard+tsc clean, CDP 13/13 seeded; review 1 hard (nested `<a>` first draft — fixed in-lane) / 1 judgement + 2 flagged additions. Key commit `30413c0`, merged `--ff-only` + pushed. Harness lessons: project cards sort NEWEST-FIRST (probe by title text); `pkill -f` self-match trap recurred (kill by PID). **NEXT lane: F3 Glass unification: Outbox + Users.** Prod pre-restart until user runs `clipwebrestart`.
- **LOOP LANE F1 — HOME DE-DUPLICATION SHIPPED 2026-12-13 (session 14, branch `product-refinement-f1`):** the D2-absorbed Needs-you jobs list REMOVED from `HomePage.tsx` (Projects owns job lists; Home = act-now/recency surface) — the attention signal survives as a quiet header count chip ROUTING to `#/projects?filter=attention`, landing on the PRE-FILTERED view via the sanctioned `?filter=` deep-link (`App.tsx` routes the query form; `ProjectsPage` seeds + validates it against the FILTERS vocabulary, unknown key → all; `Sidebar` stays active); three-purpose contract RECORDED (product-refinement card §0.1 + `clipper-ui/SKILL.md`) + 7 fence pins red-first (`tests/test_refinement_f1_2026_12_13.py`; D2 pins re-aimed, not deleted). Suite **1977/1**, ruff+ban-guard+tsc clean, CDP 17/17 seeded; review 0 hard / 1 judgement + 1 flagged addition. Key commit `13fa695`, merged `--ff-only` + pushed. Harness lessons: probe recipe cards by `data-role="recipe-card"` + absence of action words (NewJobForm carries its own buttons); no `sqlite3` CLI on this box (seed via python). **NEXT lane: F2 Projects → studio direct open.** Prod pre-restart until user runs `clipwebrestart`.
- **LOOP LANE D3 — ASSET LIBRARY SHIPPED 2026-12-12 (session 12, branch `dashboard-evolution-d3`):** D-D3-1…4 spec-first in `docs/spec/dashboard-evolution-2026-12-12.md` — the ONE new read-only `GET /api/ui/assets` (uispa.py; `type` ∈ all/source/proxy/clip/thumbnail/caption + `q` + `sort` ∈ recent/oldest/largest; 422 on unknown vocabulary) over DISK-TRUTH rows (db/artifacts = census, `stat` = existence vote; db-claims-rendered + file-gone → `exists:false`; never-rendered clips emit NO row; exports = additive `exported` flag on clip rows, never separate assets; source `url` only under the data root) + `AssetLibraryPage` replaces the D0 stub (ONE fetch, client-side chips-with-counts/search/sort per D-D1-4; explicit-column grid; lazy `preload=none` previews w/ thumbnail poster; captions listed-never-previewed; G7 download anchors; missing → QuietBadge). 12 pins, suite **1970/1**, CDP 18/18 — CDP caught + fixed an inverted client sort comparator (`59cfb85`). Harness lessons: smoke servers need `CLIPPER_WEB_AUTH=0` (repo config.yaml is auth:true); unrendered-clip seeds must not carry thumbnail/caption artifacts; `pkill -f` must not match the launcher's own cmdline. **PHASE D OF THE LOOP QUEUE COMPLETE — all lanes checked; NEXT: await user direction / new card.**
- **LOOP LANE D2 — HOME PAGE SHIPPED 2026-12-12 (session 11, branch `dashboard-evolution-d2`):** D-D2-1…5 spec-first in `docs/spec/dashboard-evolution-2026-12-12.md` — `#/` reworked into the REAL Home and `pages/JobsPage.tsx` DELETED (D-D1-1's absorption point): Create panel = the EXISTING NewJobForm reused + Needs-you via the SHARED JobRow module (quiet-when-idle); quick-start recipe cards read `lib/recipes.ts` (ONE list) and drive the panel via a nonce `recipeRequest` prop into the form's single `applyRecipe`; recent clips = THE ONE additive `recent_clips` field on the existing `GET /api/ui/jobs` (cap 8, rendered-only, accumulated inside the per-job `_clip_rail` read — zero new endpoints/extra I/O; quick keeps mode so the client never dresses the 0.0); recent projects ≤4 read-only; stats client-side; `scoreTone` moved to `components/bits.tsx` (one copy). 11 pins, suite **1958/1**, CDP 15/15; review 0 hard. Harness lessons: placeholder ≠ innerText; seeds need DB clips rows for counts; recency = newest first (cap drops oldest). **NEXT lane: D3 Asset Library.**
- **LOOP LANE D1 — MY PROJECTS PAGE SHIPPED 2026-12-12 (session 10, branch `dashboard-evolution-d1`):** D-D1-1…5 spec-first in `docs/spec/dashboard-evolution-2026-12-12.md` — `#/projects` upgrades from the D0 jobs-list alias to a dedicated ProjectsPage (grid default/list, persisted toggle `clipper.ui.projectsview`; client-side search title/client/niche; filter chips all/needs-you/in-flight/done/failed — unknown states never invisible; sorts newest/oldest/most-clips) while `#/` stays the UNCHANGED JobsPage until D2; LANE-TIME VERIFICATION found `client` MISSING from `GET /api/ui/jobs` (jobs table has the column) → ONE sanctioned additive field on the existing single-pass SELECT, NO per-status clip-count map; JobRow/ClipThumbs/job-actions/runq-summary extracted wholesale into `components/JobRow.tsx` (ONE behavior copy; P5c/S2d pins re-aimed there). 12 pins, suite **1947/1**, CDP 24/24; review 0 hard / 2 judgements (card §D1 lane outcome). Harness lessons: CDP needs FRESH seed + FRESH browser profile; probe the real DOM contract. **NEXT lane: D2 Home page.**
- **LOOP LANE D0 — DASHBOARD SIDEBAR IA / NAV REFRESH SHIPPED 2026-12-12 (session 9, branch `dashboard-evolution-d0`):** D-D0-1…4 spec-first in `docs/spec/dashboard-evolution-2026-12-12.md` (card lives at `docs/spec/`, NOT `cards/`) — full nav grammar (Create: Home/My Projects/Asset Library · Post: Outbox · System admin: GPUs/Users) with honest interim routes (`#/projects` = jobs-list alias until D1; `#/assets` = under-construction stub until D3; `#/` redirect-free = D2's future Home) + identity chip on the EXISTING `/api/ui/me` fetch (nothing fabricated) + section headings expanded-only + back-links re-aimed + fake-Opus-items fence. 9 pins, suite **1935/1**, CDP 20/20; review 0 hard / 3 judgements (card §D0 lane outcome). **NEXT lane: D1 My Projects page.**
- **LOOP LANE C4 — SOCIAL O2 OUTBOX DESIGN PASS SHIPPED 2026-12-12 (session 8, branch `social-o2-outbox-design`):** D-O2-1…4 spec-first in the social-posting card — audit surface = SPA `#/posts` + `#/clip/{id}/posting` within the established bg-card vocabulary (glass = studio paradigm; compliance findings recorded as unchanged: poll gate, no inline handlers, tablewrap, server-side redaction, 10px floor, ≥40px at the P4 125% scale). Shipped: title/description override fields on the posting sheet through the UNCHANGED m10-13 `PostingOverrides` channel on BOTH enqueue mirrors (empty = no override; bulk applies them everywhere — the skill's O2 BACKLOG closed); outbox headline counts `N posts · K pending` (`data-role="outbox-counts"`, hidden when empty) + published-row external links via `platform_post_id` (http(s) only, noopener); exactly one primary per page (bulk dry-run demoted, behavior untouched). 8 pins, suite **1926/1**, CDP 11/11 + post-run DB proof (overrides carried through the bulk enqueues); review 0 hard / 2 judgements (card §O2 status). Harness lesson 5th recurrence: CDP innerText reflects CSS uppercase — lowercase probes. **PHASE C COMPLETE — NEXT lane: D0 sidebar IA / nav refresh (dashboard-evolution card).**
- **LOOP LANE C3 — SOCIAL O1 POST-TO-ALL SHIPPED 2026-12-12 (session 7, branch `social-o1-post-to-all`):** spec-first D-O1-1…4 in the social-posting card §O1 BEFORE code — ONE delegation-only shared half `posts.enqueue_all_post` (clip eligibility checked ONCE via pure `posting.is_eligible` = one 422 zero rows, then the UNCHANGED `post_worker.enqueue`+`process_due` per platform; UNIQUE guard ⇒ re-clicks are `skipped` never failures — pre-read shapes the response only; bulk LIVE = the same two-step `live_confirm == clip_id` failing CLOSED before any row; post-lock contention = honest "queued, processing deferred") + mirror `POST /api/ui/clips/{id}/post-all` (delegates; existing JSON dispatcher) + additive `format`/`format_warning` on the posting envelope (pure `posting.format_warning` — LANDSCAPE-ONLY per the Y2 lesson, `None` otherwise, never blocking) + `BulkPostSection` & landscape warning banner on `ClipPostingPage` — individual per-platform controls UNTOUCHED (user requirement). 11 pins, suite **1918/1**, CDP 13/13; review 0 hard / 2 judgements (card §O1 status block). Harness lessons: CDP `innerText` reflects CSS `uppercase` — lowercase probes; smoke seeds must be FRESH (post rows survive a re-seed → UNIQUE-guard skips read as false failures). NEXT lane: **C4 social O2 outbox design pass**.
- **LOOP LANE C2 — P5d GPU-PAGE OCCUPANCY SHIPPED 2026-12-12 (session 6, branch `multigpu-p5d-2026-12-12`):** new `src/clipper/occupancy.py` — pure `coarse_for_fine`/`stage_attribution`/`parse_gpu_indices` + I/O `collect_occupancy` (attribution from ONE vocabulary: `worker.GPU0_COMPUTE_STAGES` → GPU0+serialized, `cfg.llm.gpu_index` → scoring, `cfg.render.gpu_indices` → the WHOLE per-clip pool, everything else CPU = honest empty; fine→coarse via `worker_plan.ALL_STAGE_SPECS`); `worker.gpu0_lock_held` non-blocking probe (locks stay in the lock lane); additive `occupancy` `{jobs, gpu0_lock_held}` on the EXISTING `GET /api/gpu` envelope (D-P5d-1…3, zero new endpoints, per-request OUTSIDE the 1 s driver cache, `null` only on collection failure); `#/gpu` occupancy panel (`data-role="occupancy"`, quiet-when-idle, gpu0 compute-active badge, stranded rows labelled "stale — no run lock held" — flock-is-truth liveness) + per-GPU-card clipper annotations. 12 pins, suite **1907/1**, CDP 13/13 on a seeded 3-GPU fixture server with held flock handles; review 0 hard / 3 judgements (card §P5d lane status). Lesson recorded (harness-side): seeding DB rows BEFORE `create_app` trips the startup `reconcile_orphaned_runs` — seed AFTER app creation in smoke scripts. NEXT lane: **C3 social O1 post-to-all**.
- **LOOP LANE C1 — P5c MULTI-JOB DASHBOARD AWARENESS SHIPPED 2026-12-12 (session 5f, branch `multigpu-p5c-2026-12-12`):** `RunQueue.snapshot()` (`{slots, running, pending, busy}` under the state lock; `_running` narrows the enqueued set to worker-pulled jobs) + additive `runq` on the EXISTING `GET /api/ui/jobs` envelope (D-C1-1…3 recorded in the multigpu card BEFORE code; `null` when unwired, zero new endpoints). JobsPage: queue summary line (`data-role="runq-summary"`, NOTHING when idle per M12-5), per-row derived state — "starting" / "waiting for a slot" badges, RUN hidden while enqueued (honest RunBusy-409 avoidance), "pipeline running" tooltip naming the slots; stale "one job at a time" copy corrected (P5b made `max_concurrent_jobs` the truth); poll trigger `dbBusy || runq.busy`. QC-mutation-lock overlap RECORDED-not-fixed (lock-model change = its own lane, card §5 residual). 6 red-first pins, suite **1895/1**, ruff+ban-guard+tsc+build clean, **CDP 19/19** (real RunQueue + fake gated run_fn: RUN A/B → slots filled → RUN C waiting → drain hand-off → line gone → RE-RUN → 390px → console clean; one mid-session console failure = orphaned chrome from a crashed harness run, not the product). NEXT lane: **C2 P5d GPU-page occupancy**.
- **LOOP LANE B8 — STUDIO S7 SHIPPED 2026-12-12 (session 5e, branch `studio-redesign-s7`):** the EXPORT stage closes the unified studio workflow — `ExportStage.tsx` (rendered-clip hero, format-derived aspect via the shared `ASPECTS`, level-3 action bar over EXISTING mirrors only: download `?download=1` / Post… deep-link to the R4 posting sheet / re-render / QC approve-reject; honest platform status — yt LIVE-PROVEN, tiktok/ig PENDING user credentials; zero-is-valid states) + additive studio-envelope export fields `video_url`/`thumbnail_url`/`duration_s`/`platforms` (D-S7-1…3 in the card, zero new endpoints). V4 absorbed; **retirement (editor redirect/deletion) is user-GO gated and NOT done**. 9 pins, suite **1889/1**, ruff+ban-guard+tsc+build clean, CDP 23/23 (workflow walk around the skipped Discover stage). **PHASE B of the loop queue is COMPLETE — NEXT lane: C1 P5c.**
- **LOOP LANE B7 SKIP 2026-12-12 (session 5d, branch `loop-b7-skip`, docs-only):** S6b (Experience A discovery stage) checked off in the loop queue as "skipped per S6a status — EVAL-PENDING" (un-skip condition: GO → S6a BUILD first then S6b; NO-GO → permanently skipped; record in the studio card §S6b item 14 + BLOCKED.md). No code. Suite 1880/1 unchanged. NEXT loop lane: **C1 P5c multi-job dashboard awareness**.
- **STUDIO-REDESIGN S6a PARTIAL 2026-12-12 (session 5c, branch `studio-redesign-s6a`, loop lane B6, docs-only):** ClipAnything discovery INVESTIGATION shipped as **`docs/spec/studio-discovery.md`** — re-rank the EXISTING M4 candidate corpus (decisions D-S6a-1…5: advisory degrade-to-absent stage; one latest-pass `discovery.json` per job; additive studio-envelope `discovery` field, zero new endpoint families; eval bar G1–G5 FROZEN before any run) + contract draft (`DiscoveryEntry`/`DiscoveryArtifact`, new `DISCOVERY_SYSTEM` prompt plan) + latency estimate + the 4-prompt eval protocol. **EVAL+BUILD are user-supervised-session work** (strata holds all 3 GPUs + the runtime's `MIN_FREE_VRAM_MIB=12000` guard fails everywhere; handoff in BLOCKED.md + doc §6–§8; `gemma4:12b` already in the model store). NO code written; S6b hard-blocked on the eval verdict.
- **VIDEO-EDITOR V0 SHIPPED 2026-12-12 (session 4f, branch `video-editor-v0`, loop lane B1 — PHASE B started):** window→clip backend core + dedicated per-clip format mirror. Decisions **D-V0-1…D-V0-5** dated in `docs/spec/cards/video-editor-2026-12-11.md` BEFORE code: registry bypass (quickclip semantics, `weighted_score = 0.0`, provenance via the EXISTING `forced`/`force_reason` channel); STRICT 30–180 s gate via `overrides.effective_cut(legacy_ok=False)` (rejected window writes NOTHING); Q4 already shipped the format apply-half — V0 added `POST /api/ui/clips/{id}/format` + additive `format` on the clip-rail row, NOT a rebuild. New: `qc_actions.create_clip_from_window` (force-select lockstep core) + `mutations.apply_window_clip`/`apply_clip_format` + mirror `POST /api/ui/jobs/{id}/clip-from-window`. 20 pins, suite 1809/1, ruff+ban-guard clean; review 0 hard / 3 judgements (card). Card lanes: V1 absorbed-into-S2 (SHIPPED), V2/V3/V4 → S4b/S4a/S7. **NEXT: loop lane B2 = S4a reframe backend** (per D-V0-3 studio regions don't carry `format` yet).
- **UI-RETIREMENT T3 SHIPPED 2026-12-12 (session 4e, branch `ui-retirement-t3`, loop lane A5 — PHASE A of the loop queue COMPLETE):** video-behind-the-glass. HARD perf gate run FIRST → decision **D-T3-1** (dated, `docs/spec/liquid-glass.md`): full-screen CSS blur over the animating video = NO-GO (14 fps @1080p software rasterizer, test-fenced); no-blur recipe = GO (≥52 fps every profile). `StudioAmbient.tsx`: fixed `-z-20` ambient proxy layer below the S1 washes (muted/looped, same URL as the player = one deduped media resource, `bg-env/60` veil); reduced-motion/hidden-tab = poster-frame rest; studio-only; backend untouched. 8 pins, suite 1789/1, CDP 12/12. Card items left are user-dependent: T2 (c) user findings, T2 (d) htmx remnants (user OK).
- **UI-RETIREMENT T2 item (b) SHIPPED 2026-12-12 (session 4d, branch `ui-retirement-t2ssd`, loop lane A4, docs-only):** NVMe write-discipline audit — verdict **NO ACTION** (knob unbuilt per the card's own rule). Probed facts: NVMe `/`+`/tmp` vs HDD sda1 data root confirmed; every clipper production write already on the HDD (atomic-write helpers use `dir=<job dir>`; DB/artifacts/sources/web.log/audit.log all under `/mnt/rai-storage/clips`); the ONE NVMe leg — Starlette 1.10 multipart spool → `/tmp` for uploads >1 MB — never exercised in prod (zero uploads; 4 GB cap), and the future one-liner fix (`tempfile.tempdir` redirect, probe-verified on this host's Python 3.11) is recorded in the card. journald 225 MB system-wide = noise (root-owned). /tmp 2.9G = dev artifacts (user cleanup candidates). Suite 1781/1 unchanged (no code). Card T2 items (c) user findings / (d) htmx remnants + T3 remain.
- **UI-RETIREMENT T2 item (a2) SHIPPED 2026-12-12 (session 4c, branch `ui-retirement-t2hook`, loop lane A3):** the auto-burned hook overlay is GONE — dated decision **M7i-1** in `docs/spec/m7.md` (committed BEFORE code); `captions.words_to_ass` emits no Hook style/Dialogue event for ANY `FormatPreset`; `plan.hook_overlay` stays as metadata DATA (studio S5 opt-in); `cfg.clips.hook_overlay_duration` kept but no longer consumed; `ass_to_events` stays legacy-tolerant (old `captions.ass` files with hook events still parse/render-as-burned). m9-11 `hook_enabled`/`burn_in` hook-drop in `rerender._ass_text` is a documented no-op now. 7 pins + 5 files re-aimed (C1 frozen snapshot updated BY DECISION); render assay: top band 0 px vs 35,500 px legacy control. Suite 1781/1. Card T2 items (b) SSD (now shipped, NO ACTION) / (c) user findings / (d) htmx remnants — (b) done in lane A4.
- **UI-RETIREMENT T2 item (a) SHIPPED 2026-12-12 (session 4b, branch `ui-retirement-t2audio`, loop lane A2):** source-stage audio in the studio player — dated spec decision **D-T2A-1** in `docs/spec/pipeline.md` (player-side synced `<audio>` from `audio.wav`; **M1 UNCHANGED**, `make_proxy` keeps `-an`); studio envelope `GET /api/ui/jobs/{id}/studio` gains additive `audio_url` (null = zero-is-valid, served over the existing `/media` route); `VideoPreview` gains an OPTIONAL `audioSrc` companion `<audio data-role="source-audio">` (snap on play/seeked, playbackRate mirrored, drift-resnap >0.25 s — event-driven); R3 editor untouched. 8 pins, suite 1775/1, CDP 12/12 on a REAL ingested throwaway job. Card T2 items (a2)/(b)/(c)/(d) remain.
- **UI-RETIREMENT T1a SHIPPED 2026-12-12** (session 3u, branch `ui-retirement-t1a`, not merged at ship): the classic Jinja/HTMX GET UI is DELETED — the React SPA at `/ui` is the entire UI; only `/`→307→`/ui`, login, error pages, `/media`, `/api/fonts|styles` remain server-rendered. Classic POST lanes survive until the `T1mirror`/`T1b` lanes (SPA still calls `/jobs/new`, `run|rerun`, `stop`, `tasks/{id}/cancel`, `/jobs/upload` — gaps G1–G6, plus new finding G7: no SPA download anchors). Suite 1676/1 (−284 retired classic pins), CDP 18/18. Card: `docs/spec/cards/ui-retirement-2026-12-12.md`; facts in `clipper-ui` SKILL.md §T1a. **(UPDATE session 3y: G1–G7 ALL CLOSED by T1mirror — see the 3y addendum below; classic POST routes await T1b.)**
- **M0–M8 COMPLETE** (M7 incl. M6f `face_follow`, M6g track bridging, M7g `Dialogue:` case fix, M7h karaoke double-copy fix; M8a contracts/plan/DB helpers; M8b worker loop + CLI; M8c real M1–M7 stage wiring via `worker_stages.py`) — **977 CPU tests green, `pytest -m "not gpu"` → 977 passed + 1 GPU oracle deselected (suite wall ~15s on this host), ruff clean**. Full history: `AGENTS.md` tail.
- **M9 DESIGN DECISIONS RECORDED 2026-12-01** (authoritative: `docs/spec/m9.md` `## Decisions` — m9-1 … m9-11; contract mirror in `docs/spec/contracts.md`) — typed per-clip `caption_overrides`/`layout_overrides`, manual trims (hard 15–75s), fc-scan font family inventory, force-select without LLM, rerender dirty-set + `final.v<N>.mp4` history (retain 3), metadata regen via M5c path, stack **FastAPI+Jinja2+HTMX in `src/clipper/web/` (new deps approved: fastapi/uvicorn/jinja2 — INSTALLED in `.venv` + `pyproject.toml` since M9f; HTMX is a VENDORED static asset `static/htmx.min.js`, not a pip package)**, 4-layer provenance resolver, two-tier preview, platform safe zones + burn-in modes. **SHIPPED COMPLETE through M9g (2026-12-03 — detail in AGENTS.md/specs):** M9a contracts/assets, M9b pure resolvers (`src/clipper/overrides.py`), M9c asset I/O + `job_overrides` persistence + `build_font_inventory` + installer wiring, M9d QC actions (`src/clipper/qc_actions.py` + `src/clipper/adapters/qc.py`; CLI `approve`/`reject`/`export JOB`/`force-select CAND [--reason]`, NO LLM/render, immutable artifacts, one worker lock per mutation), **M9e rerender + preview (`src/clipper/rerender.py`: `rerender_clip` dirty-set matrix (caption-only reuses mezzanine/audio; trim re-renders media; `--relayout` re-runs `run_layout(clip_id=...)`) + `final.v<N>.mp4` history (retain 3) + `final.mp4` copy + `plan_snapshot` before-state (m9-12) + `preview_frame` (m9-10 Tier 2 via additive `RenderAdapter.preview`); CLI `clipper rerender CLIP [--relayout] [--cpu-render]` / `clipper preview CLIP --at T`; m9-12 additive `RenderVersion.plan_snapshot: ClipPlan|None` (models + `model_rebuild` in `clipper.models`)), **M9f web stack READ-ONLY (m9-7) — `src/clipper/web/`: `create_app` FastAPI factory + GET-only pages (jobs / job detail / clip detail / candidate registry) + read-only `/api/fonts`, `/api/styles` + Range-capable `/media/{path}` under the data dir (`safe_join` rejects raw + `%2e%2e` traversal; Starlette `FileResponse` → 206 for `<video>` seek) + `clipper web [--host] [--port]` CLI (default `127.0.0.1:8000`; NO auth in v1 — ssh-tunnel-only: `ssh -L 8000:127.0.0.1:8000 rbilal@rai-server` → `http://localhost:8000`; NO upload endpoint); assets via the M9c loaders with an injectable `assets_dir` (tests use a fixture tree); per-request DB connections so WAL readers never block the CLI writer; 977 passed (not gpu), ruff clean; M9f-POSTCHECK 2026-11-28: live boot on real job `7d187d98…` (2 clips) verified — all GET pages 200 with real clip/candidate/provenance data, media 206 + byte-exact seek, traversal 404, zero-state preserved (977 passed, ruff clean)** + **M9g MUTATION PASS (m9-7 deferred half; m9-6 metadata regen shipped in M9g as well) — `src/clipper/qc_edits.py` service (set_caption_overrides / set_layout_overrides / set_style / set_manual_cut (validate-before-write, 15–75s `effective_cut` bounds), regenerate_metadata (m9-6 batch=1, deterministic fallback, job never fails), batch_preview (phase 1, zero writes) / batch_apply (phase 2, m9-13 snapshot FIRST) / undo_qc (one-step `QcUndoSnapshot`); every mutation under the EXISTING `worker.worker_lock` (contended → `WorkerError` → route 409); `src/clipper/web/mutations.py` POST routes + error→HTTP (WorkerError→409, not-found→404, conflict→409, validation/rerender→422 verbatim; 200+`HX-Redirect` on success, 4xx+`HX-Retarget: #flash` on failure; M9f GET routes UNTOUCHED) + `static/mutations.js` (20 caption knobs + 3 layout knobs + style/font/platform pickers, empty=inherit; batch panel; Tier-1 CSS caption preview; sentence click-select; keyboard shortcuts) + additive model `QcUndoSnapshot` + dep `python-multipart` (Starlette form parsing). 25 new tests; SUITE 1002→1003 passed (not gpu, post-review), ruff clean at tip (see AGENTS.md 2026-12-03 review entry: fixed unescaped-JSON `data-plan`/`data-resolved` attribute that would break on apostrophes in LLM metadata, malformed `</section`, BGR-in-CSS typo in `assToCss`, ruff I001 at tip, Pydantic 2.11 deprecation). M8c is committed on branch `m8c-real-wiring` (parents: M8b `757e3b6` + decisions doc `a8ea706`). Branch precedent: work commits land on long-lived feature tips then surface in `main` — when a card says "branch from main", branch from the actual latest tip and flag it. **M10 (SHIPPED M10a+M10b+M10c+M10d — see the M10 status line above): `docs/spec/m10.md` m10-1…m9 + m10-10 + m10-11 — M10a contracts/posts-table/pure-logic, M10b adapters+credentials, M10c worker+CLI, M10d posting web surface (`src/clipper/web/posts.py`); M10x (platform adapters) REMAINS — own cards.**
- KNOWN pre-existing quirk (M0 code) — **FIXED 2026-11-27** (card `docs/spec/cards/m0-db-init-timeout.md`): fresh `Database(cfg)` init cost ~10s/build on this host (`init_db` held the WAL lock while `set_schema_version` committed from a second connection; both version writes hit the 5s sqlite busy timeout, swallowed by `except: pass`; version row never recorded). Migrations are now recorded on `init_db`'s own connection — fresh init ≈0.02s, version 3 recorded first pass. The `test_faces.py` `sys.modules` landmine (M5 test) was **FIXED the same day** (card `docs/spec/cards/m5-faces-import-hygiene-test.md` — see Environment gotchas).

- **M11 COMPLETE (2026-12-07, branch `m11-url-sources`, spec `docs/spec/m11.md` m11-1…m11-10)** — URL→file→job lane. Dep **`yt-dlp`** (m11-1 USER-APPROVED) lazy-imported by `src/clipper/adapters/download.py` (`YtDlpDownloader` — single video only, ≤ `sources.max_height` (default 1080), merge→mp4, playlists refused; `FixtureDownloader` for tests; typed `SourceError`/`SourceDownloadError`). Service `src/clipper/sources.py`: `validate_source_url` (`SourceValidationError`, http(s)-only) → under `worker.worker_lock` (contended → `WorkerError`) → download to `cfg.sources.dir` (`SourcesConfig`: dir + max_height; default `data/sources/`) → **reuse `stages.ingest.run_ingest` unchanged** (`DownloadedSource` contract, `models/m11_models.py`). Web `src/clipper/web/sources.py`: `POST /jobs/new` (url/client/niche) same HTMX contract as M9g/M10d (200+`HX-Retarget`-free `HX-Redirect: /jobs/<id>` on success; SourceError/StageError→422; WorkerError→409 — redacted flash) + jobs-page panel (Runway-classes-only, URL field full-width). CLI `clipper download --url --client --niche`. 16 new CPU-only tests (`tests/test_m11_sources.py` — all via `FixtureDownloader`/`FixtureMediaAdapter`, zero real network); suite **1137 passed** (not-gpu subset of the 1138; the one failure is the PRE-EXISTING `test_faces.py` GPU-oracle env issue — onnxruntime-gpu on this GPU-less host, faces untouched by M11), ruff clean. Live-verified 2026-12-07: real `clipper download` of a 19-second YouTube video → 465 KB mp4 in `data/sources/`, job `queued` with all 4 ingest sub-stages `completed`, dashboard panel + job card rendered, 422 flash redacted. Execution stays CLI (`clipper run <job>` — m11-7). **SUPERSEDED by M12** — the dashboard CAN now run the pipeline too (user chose this; `clipper run` remains the CLI entry and both share the same `worker.run_job` path).  **JS-runtime fix (2026-12-07, branch `m11-ytdlp-js-runtime`, spec m11-11 — SUPERSEDES the old "install deno" note):** yt-dlp's YouTube extractor needs a JS runtime and defaults to deno-only; this host has node v22, no deno. `SourcesConfig.js_runtimes` (default `["node"]`) + `SourcesConfig.remote_components` (default `["ejs:github"]` challenge solver) are threaded into the `YoutubeDL` opts by `YtDlpDownloader`; empty lists omit the param (yt-dlp defaults). Config defaults in `config.py` are authoritative — `Config` never reads `config.yaml`. 11 tests in `tests/test_m11_js_runtimes.py`; live-verified (no warning, 97 formats on a recent video).

## Layouts and tracking (M6f/M6g — do not regress)
- Layout precedence: `facecam > split_screen > face_track (≥0.6 persistence) > face_follow > center_crop` (`layouts.decide_layout`).
- `face_follow` (M6f): the face-stabilized zoom — same dynamic sendcmd+`crop` mezzanine path as `face_track` (`DYNAMIC_CROP_LAYOUTS` shares both), milder pan law `FOLLOW_EMA_TAU_S=0.5` / `FOLLOW_DEAD_ZONE=0.10` / `FOLLOW_MAX_PAN_FRAC_PER_S=0.40` (face_track keeps M6d: 0.8/0.20/0.30). Faceless `face_follow` → STATIC centered window, never raises. Knobs: `faces.face_follow_enabled` (default true), `faces.follow_persistence_min` (default 0.3) — both config + per-run, dashboard-ready.
- **Detection bar is global 0.6; per-run override is `scripts/layout_job.py --score-threshold`** (applied to `cfg.faces` before `get_face_detector`). The TED review footage needs `--score-threshold 0.5` (YuNet best score/frame ~0.50 there).
- Tracking flow: `associate(greedy-IoU, max_gap_frames=3)` → **`bridge_tracks` (M6g: merges segments with gap ≤ 1.0s and centroid dist ≤ 0.30 — spotty-but-real detections become one track, so `face_track` ≥ 0.6 fires where only `face_follow` did)** → `summarize` (fills `dominant_persistence`) → `build_tracks`.
- Diagnosing a bad crop/track: first read the per-clip `layout.json` (`layout`, `layout_source`, `face_track_count`, tracks), then probe raw detector scores on the actual `vision.mp4` frames, before touching any threshold.

## Pending manual GPU verifications (user or supervised session: GPU0 free + PI agent stopped)
1. `cd /home/rbilal/clipper && source .venv/bin/activate && source scripts/cuda_env.sh && python scripts/layout_job.py 7d187d989c2b453f838048b1aa2d1155 --score-threshold 0.5` → expect `layout: face_track` (bridged persistence ≥ 0.6) or `face_follow`, `face_track_count ≥ 1`
2. `python scripts/render_job.py 7d187d989c2b453f838048b1aa2d1155` → regenerates captions (old `data/jobs/…/clips/…/captions.ass` still render doubled/stale until re-rendered)
3. Bench proofs still owed: `python scripts/bench_m6.py <job_id>` (paste into AGENTS.md M6e entry) and `python scripts/bench_m7.py <job_id>` (paste into M7f entry — expected: `peak_gpu0_util > 0`, `nvenc_session_seen: true`, `encoder=h264_nvenc`)
- The user's review job is `7d187d989c2b453f838048b1aa2d1155` (TED-stage, `test_media/ted/ted_x.mp4`) — low-confidence faces (~0.5) are normal there.

## Hardware
- GPU0: RTX 2080 Super — media only (Whisper ASR, NVDEC/NVENC, M6/M7 video work)
- GPU1: Tesla P100-16GB — M5 runtime LLM (`gemma4:12b`)
- GPU2: Tesla P100-16GB — idle; may be used by the coding agent
- CPU: i5-9600KF 6c/6t, 32GB RAM
- P100s have no NVENC/NVDEC. Never assign video encode/decode to them.
- GPUs are often occupied by the user's Ollama (Qwen 3.8:27B). **The PI/coding agent must be stopped before real (non-mock) LLM or GPU-ASR runs** — it competes for VRAM. All in-skill work must be mock/CPU.

## Ollama topology — do not modify the user's service
- Coding agent LLM: Qwen 3.8:27B on the user's existing Ollama `127.0.0.1:11434`, multi-GPU. NEVER change that service, its env, or systemd config (`deploy/*.service` files are reference only — no systemd changes).
- M5 runtime: clipper spawns its own **ephemeral** `ollama serve` on `127.0.0.1:11435` with `CUDA_VISIBLE_DEVICES=1`, reusing the existing model store; `managed_ollama(cfg)` always tears it down (process group, SIGTERM→SIGKILL→port release) on success AND failure. Never restart per clip; `num_ctx` is per request.
- M5 model/options: `gemma4:12b`, `num_ctx=16384`, `num_batch=256`, `temperature=0.1`, `num_predict=2048` (M5a fix: was 1024 — gemma4:12b is a thinking model; client also sends `think=false`, else hidden reasoning eats the whole budget and content comes back empty), `timeout_s=300`, `batch_size=5`, `max_batch_tokens=6000`, context ±10s.
- Tests use MockLLM / monkeypatched factories (`get_llm_client`, `get_adapter`, `get_scene_adapter`) — no network, no GPU, no nvidia-smi.

## Environment gotchas (learned the hard way — do not regress)
- ASR currently defaults to `device="cpu"`, `compute_type="int8"` (faster-whisper/ctranslate2 4.9; `cpu_threads` must be passed, `device_index` must be a real int on CPU). GPU0 cuda:0/float16 only when GPU0 is free.
- scenedetect must be installed `pip install scenedetect --no-deps`; cv2 comes from `opencv-python-headless`. **`opencv-python` (non-headless) is FORBIDDEN** (libGL.so.1 failure). `pip check` false-positive for this pair is expected.
- `adapters/scenes.py` does lazy `scenedetect`/`cv2` imports inside `detect_shots()` so imports stay light.
- `data.json`/artifacts are written in canonical form `model_dump_json(indent=2)` + newline; golden fixtures (`tests/fixtures/m4/candidates.json`) must stay byte-identical.
- **`scripts/cuda_env.sh` is a SUPERSEDED shell ritual (2026-12-06)** — sourcing it still works for manual CLI runs, but is NO LONGER required: `YuNetOnnxDetector.__init__` calls **`clipper.cuda_env.apply_cuda_env()`** (before the lazy `import onnxruntime`), which (a) idempotently prepends the user-local cuBLAS 13 + cuDNN 9 dirs (`$CUDA_LIB_BASE` or the comfy-cli site-packages default → `cu13/lib` + `cudnn/lib`) to `LD_LIBRARY_PATH` and (b) **`RTLD_GLOBAL`-preloads every shared object via `ctypes.CDLL` — the step that actually works on glibc (ld.so parses `LD_LIBRARY_PATH` only at process start; a runtime `os.environ` change is IGNORED by later `dlopen`s — verified on this host)**. Result: the M12 dashboard (`clipper web` → `runsvc` → `worker.run_job`, in-process, zero shell state) runs GPU face detection; fail-loud errors now embed `AppliedEnv.describe()` (dirs/libs preloaded or NONE + fix). Tests: `tests/test_cuda_env.py` + `test_faces.py` wiring test; suite 1166 passed (not gpu), ruff clean. Branch `debug-m12-cuda-env-dashboard`. (Background: GPU0 2080 Super cc 7.5 is the only GPU onnxruntime 1.32's CUDA EP supports; P100s cc 6.0 unsupported.)

- Full suite is ~10s wall on this host since the 2026-11-27 M0 db-init fix (646 tests; before the fix it was ~26 min because every fresh `Database` init paid two 5s sqlite busy timeouts). If a run suddenly takes minutes, something re-introduced slow fixture I/O.
- **NEVER pop a parent package from `sys.modules` in tests** (2026-11-27 rule): the old `test_faces.py` hygiene test popped `clipper.adapters` and re-imported it mid-suite; the fresh package object lost its `.media`/`.llm`/… attribute bindings, so every later string-targeted `monkeypatch.setattr("clipper.adapters.<sub>.<attr>", …)` failed (16 failures on the first M8c full run). Rule: tests may pop/restore only the LEAF modules they assert on; prefer patching the exact module objects a module bound at import (e.g. `worker_stages.media_adapters.get_adapter`). Full details: `docs/spec/cards/m5-faces-import-hygiene-test.md`.

## Acceptance commands — always in venv
```bash
cd /home/rbilal/clipper
source .venv/bin/activate
which python
python -c "import sys; print(sys.executable); assert sys.prefix != sys.base_prefix"
python -m pytest -m "not gpu" -v
python -m ruff check .
```
Paste the outputs as proof. Do not claim done without them.

## Architecture invariants — non-negotiable
- All data contracts live ONLY in `src/clipper/models/`, all with `schema_version=1`; re-exported from `clipper.models`.
- Every stage: typed input → JSON artifact in `data/jobs/<job_id>/` → typed output. Skip only if DB stage `done` AND artifact exists AND `schema_version == 1`. Job goes `queued→running→queued` on success; failure marks stage+job `failed` and raises clean `StageError` (naming the missing artifact AND the milestone/script that produces it).
- All GPU/ffmpeg/network/model I/O goes through `adapters/`. Pure logic in top-level modules (`candidates.py`, `scoring.py`, `selection.py`, `cuts.py`, `sentences.py`, `audio_analysis.py`) — no I/O, unit-testable without GPU/LLM.
- Every adapter has a CPU-only Fixture/Mock. Tests never require GPU, CUDA, live Ollama, model downloads, or root.
- SQLite WAL, stdlib sqlite3, no ORM. One job at a time in v1.
- `Zero clips/candidates is a valid success` at every stage.
- No new dependencies without explicit approval. No sudo, no systemd changes, no model downloads in tests.
- Do not delete user work or revert commits without asking.

## M5 rules (do not drift)
- LLM proposes, code decides. Axes 0–10: hook, payoff, self_contained, emotion, clarity.
- `weighted = 0.30*hook + 0.25*payoff + 0.20*self_contained + 0.15*emotion + 0.10*clarity` (single source: `scoring.weighted_score`)
- Gate (from `cfg.clips.gate.*`): weighted ≥ 7.2, hook ≥ 6, self_contained ≥ 7.
- Target 3, max 5 (`cfg.clips.target_count`/`max_count`). Dedupe temporal IoU > 0.30; backfill from next eligible.
- Cut order (module constants in `cuts.py`): clamp suggested ±8s (`SUGGEST_SLACK`) → sentence snap (1.0) → word padding (−0.120/+0.250) → silence snap (≤0.300) → shot snap (≤0.400) → validate 15–75s LAST; `CutError` carries a specific reason.
- Selection and cuts are pure Python and NEVER call the LLM.
- Metadata is one optional LLM call per batch of selected clips (selected-clip transcripts only, never the full video). Retry then deterministic fallback + warning — metadata failure must NEVER fail the job.
- Batch failure after `cfg.llm.max_retries` rejects those candidates (`reject_reason`), job continues.
- M5 writes DRAFT ClipPlans: `layout=center_crop`, `crop_path=[]`, `status=pending_qc`; `clip_id = f"{job_id}-clip{n:02d}"`. M6 fills layout/crop_path.
- Scoring prompt is `prompts.py::SCORING_SYSTEM` (canonical) mirrored verbatim in `docs/spec/scoring_prompt.md` — change both together only per spec decision.
- `scripts/score_job.py --mock` / `select_job.py --mock` are deterministic wiring tests only — never a real judgement.

## M6/M7 rules (complete — changes need spec decisions; see Session pattern above)
- **`scripts/layout_job.py` no longer requires `source scripts/cuda_env.sh` first** (2026-12-06 — `clipper.cuda_env` is applied in-process by the detector; see Environment gotchas). Real (non-mock) inference still requires GPU0 to be free enough (VRAM guard) and, per standing rules, non-mock GPU/LLM runs need the user's other GPU work stopped.
- Production path uses GPU0 (2080 Super) for all video decode/encode; NVDEC decode, NVENC encode (mezzanine + final), GPU crop/scale/composite where supported. No libx264 production path; CPU fallback only behind an explicit debug flag.
- Face detection via onnxruntime-gpu (YuNet/SCRFD-class) at 30fps minimum (native if lower). 3fps crop paths are forbidden. Use a 30fps vision proxy or source, not the M1 15fps proxy. `crop_path` at native video fps.
- Must include benchmark proof: decode fps, inference fps, render fps, GPU utilization, NVENC session in nvidia-smi, render time per clip.

## No-drift rules
- Follow the task card exactly; do not implement the next milestone; do not change constants, contracts, prompts, or config defaults of complete milestones.
- If a spec is ambiguous: choose the simplest boring option, document it in the milestone spec, note it in the report/AGENTS.md. (Examples of open judgment notes live in `docs/spec/m5c_status.md` — do not "fix" them without a spec decision.)
- If blocked after 3 attempts: write `BLOCKED.md` (what you tried, evidence) and stop.
- If a harness/PI generation timeout threatens: split the task into smaller chunks (the M5c pattern: audit → selection pure → cuts pure → metadata → stages → tests) instead of retrying one giant prompt.

## Task card template (expect incoming tasks in this shape)
```
Task: <milestone> — <scope>.
Continue "clipper". <previous milestone> is complete.
Read first: AGENTS.md, docs/spec/<relevant>.md, <listed files>.
Create branch <branch>.
Do NOT implement <next milestone>.
VENV — MANDATORY:
  source .venv/bin/activate
  which python
  python -c "import sys; print(sys.executable); assert sys.prefix != sys.base_prefix"
Dependencies: <allowed / none>.
BUILD: <numbered steps>.
TESTS: <CPU-only list>.
ACCEPTANCE:
  source .venv/bin/activate
  python -m pytest -m "not gpu" -v
  python -m ruff check .
Update AGENTS.md progress. Paste outputs. STOP after <milestone>.
```

## Definition of done
- Acceptance commands pass in the venv (test count + ruff pasted as proof)
- New/changed constants recorded in the milestone spec; contracts mirrored in `docs/spec/contracts.md` where applicable
- `AGENTS.md` progress updated + `docs/spec/milestones.md` status line updated
- **This skill (`SKILL.md`) updated if anything long-lived changed** (status, scripts, layouts, known-good facts) — and note: if `AGENTS.md`'s tail is dated later than this skill, `AGENTS.md` + the specs win over this skill; fix this skill during the session
- Scope respected (no next-milestone work); work committed on the task's branch
- Zero GPU/network requirements in any new test
- **M12 COMPLETE (2026-12-07, branch `m12-dashboard-run`, spec `docs/spec/m12.md` m12-1…m12-8)** — run the pipeline FROM the dashboard (supersedes m11-7). `src/clipper/runsvc.py`: `RunQueue(cfg, run_fn=None)` = ONE consumer daemon thread over a bounded FIFO — `enqueue(job_id, retry)` rejects `RunUnknownJob` (before the queue) and `RunBusy` (in-flight or pending — one job at a time, m12-2); injectable `run_fn` (tests), default `default_run_fn` wraps **`worker.run_job` + `worker_stages.STAGE_RUNNERS`** (EXACTLY the CLI executor, m12-1) on its own per-run sqlite connection (m12-3). Web `src/clipper/web/runs.py` (new lane, `register(app)` BEFORE the parameterized GET routes): `POST /jobs/{id}/run` + `POST /jobs/{id}/rerun` (retry=True — `--retry` semantics) → 200 + `HX-Redirect: /jobs/{id}`; unknown → 404 flash; busy → 409 flash (m12-4). `routes.py` GAIN two READ routes: `GET /partials/joblist` + `GET /partials/jobdetail/{id}` — polling returns PARTIALS (never full pages into regions); the list/head markup lives ONCE in `templates/partials/joblist.html` + `partials/jobdetail_head.html`, `{% include %}`d by the full pages and served by the partial routes (zero markup drift). `web/app.py`: `app.state.run_queue = runsvc.RunQueue(cfg)` + lane registration; the daemon dies with `clipper web` (m12-7 — job left running/failed, rerun works). UI: RUN on `queued`, RE-RUN on `failed`, pulse + "refreshing itself" on `running`; jobs list + job-detail head auto-poll every 2.5 s ONLY while any job is running (m12-5); existing `badge`/`pulse` tokens only, NO new visual language. 14 new CPU-only tests (`tests/test_m12_runsvc.py` 6 — real threads/fake runner; `tests/test_m12_dashboard_run.py` 8 — routes/contract/partial/no-shadowing); suite **1151 passed** (the one failure stays the PRE-EXISTING `test_faces.py` GPU-oracle env issue), ruff clean. LIVE-verified: `POST /jobs/<id>/run` on the 19 s smoke job → real off-thread pipeline run → clean VRAM-guard failure at `scoring` (GPU busy with other work; NOT an M12 defect) → RE-RUN control rendered for exactly that state; unknown id → 404. Invariants: zero new deps, CLI unchanged, M1–M10 code unchanged (M12 only SCHEDULES), `worker.lock` still the single gate for BOTH entry points, zero-is-valid everywhere (a run of ANY source = real work — no `run_id=0` sentinels).

- **2026-12-07 SESSION (branch `perf-ui-ux-2026-12-07`, tip `8f06eb3`) — PERFORMANCE (Phase 1, commit `face162`) + DASHBOARD CONTROLS (Phase 2)** — user audit of the live dashboard produced four explicit asks; ALL DONE + tested (suite: 1178 total; canonical `pytest -m "not gpu"` → **1177 passed, 1 deselected** = fully GREEN — the `test_faces` GPU oracle is marker-deselected; without the marker it's the one env-dependent failure on this host) + live-verified on the restarted `clipper web`:

  **Phase 1 — speed/correctness (`config.py`, `adapters/asr.py`, `stages/analyze.py`, `stages/layout.py`, `stages/render.py`):**
  1. **ASR default = GPU (M3 spec honored)** — `ASRConfig.device` default was `"cpu"` (contradicting m3-5 "default device = gpu"); now **`"auto"`**: `FasterWhisperASR._device_attempts()` tries CUDA float16 → CUDA int8 → CPU int8 (float16-first for accuracy — M6 finding) and LOUDLY warns + names the exact failing backend + error on any CPU fallback. Explicit `"cpu"` / `"cuda:0"` pinning still honored. GPU state on this host: only the 2080 Super (cc 7.5) is usable by ctranslate2 (P100s cc 6.0 unsupported); Ollama can hold 6.7/10.9/12.5 GB across GPUs — free VRAM is a runtime resource, the ladder handles it. Model id in code is `large-v3-turbo` (built-in name; the `Systran/...` HF ref 404s — kept as-is; `--model` escape hatch).
  2. **Parallel analyze** — `stages/analyze.py` now runs shots / silence / energy in a `ThreadPoolExecutor` (I/O+GIL-releasing ffmpeg/numpy work; ~3x on the 15 min video). Design discipline: **all sqlite stays on the calling thread** (the connection is never touched from workers — the M1 WAL invariant), per-stage isolation (one adapter failure still fails the job with the same `StageError` string shape; siblings finish their bookkeeping), summary keys unchanged (test contract).
  3. **Per-clip state preservation** — `layout`/`render` with `clip_id` set no longer flip the whole JOB's state (previously a per-clip relayout/render after `done` reset the job row to `pending`; the job-report card would show stale). Job rows now only move on whole-job runs; regression tests in `test_layout_stage.py` / `test_render_stage.py`.
  4. **Clip preview "not rendered" after a successful run** — `routes.py` clip-detail `rendered` flag now primary-checks `final.mp4`/`final.v*.mp4` **files on disk** (M9e rerender can legitimately have no `render_history` row after a plain pipeline run); render_history/render.json remain auxiliary.

  **Phase 2 — dashboard controls (user asks, all shipped):**
  1. **STOP RUN button** (shows on `running` job head) — `POST /jobs/{id}/stop` → `RunQueue.request_stop()` (honest `False` when nothing in flight) → `worker.run_job` now takes a `stop_event` and raises **`worker.RunStopped` (a `WorkerError`)** at the next **stage boundary** (never mid-ffmpeg — in-flight stages finish first) → job ends `failed` with reason `stopped by user (STOP button) before stage '…'` and RE-RUN resumes from the last completed stage (M12 retry semantics). `runsvc` owns one `threading.Event` reset at every enqueue. Halting before the first stage (or between lock and stage) ALSO marks the job failed + report (previously the job would strand in `running` — real gap found by the new test).
  2. **Quit the server** — UI: `exit ↗` nav link (confirm → `POST /api/shutdown`); CLI: **`clipper web --stop [--port N]`** (hits the same endpoint; useful without a browser). Endpoint: `threading.Timer(0.4, SIGINT)` AFTER the response flushes → uvicorn exits cleanly; in-flight pipeline run dies with the process (documented in the confirm text).
  3. **Pipeline activity dropdown** (nav `<details id="pipewrap">`) — `GET /api/status` (run-queue busy + every job: id/state/updated + failed reason); `static/pipewrap.js` polls every 2.5 s (only while the widget is open/hovered or the tab is visible), status icons ongoing(pulse)/pending/failed/passed, stop-requested flag; degrades silently. Nav dot: green idle / amber ongoing (pulse) / red last-failed.
  4. **Adjustable quality gate (supersedes the read-only M5c panel)** — `job_detail.html` gate section is now EDITABLE (weighted / hook / self_contained / target_count inputs + `SAVE OVERRIDE` + `RE-SELECT & RUN`) with the scoring weights displayed (read-only — changing weights is a scoring-contract change, deliberately NOT exposed). `POST …/gate-override` writes **`gate_override.json` into the job dir** (job-scoped, visible on the page, never touches global config); `POST …/reselect` resets exactly `selection`/`clip_plans` (`pending`, clears error — layout/render stay cached per-clip) + enqueues **retry=True** (RE-RUN semantics: failed rows reset too, so a gate-fix works straight after a failed run). `stages/select.py` honors the override at run start via `_apply_gate_override()` (pydantic `model_copy(update={…})` with bounds validation, summary records `GATE (OVERRIDDEN, this job): …` + returns it in the summary). Empty SAVE → 400 (honest — empty fields would silently clear the override). Old read-only contract test in `test_m9g_mutations.py` UPDATED to the new contract (superseded by user request).
  5. **Press feedback everywhere** (senior-UX: a dead button feels broken) — `button:active { scale(.97) }` + **`button.htmx-requesting` spinner** (HTMX sets the marker itself — every action button shows state while its lane works) + `#flash` slide-in + `.flash-ok` green + `PREVIEW DIFF` result/diff panel auto-`scrollIntoView` (`htmx:afterSwap` hook in `mutations.js`) — the "nothing happens when I press PREVIEW DIFF" complaint is fixed by visible sending-state + scroll-to-result. `prefers-reduced-motion` honored for all new animation.
  6. **Routes helper** `routes._gate_view()` (defaults + `gate_override.json` merge + weights) feeds the panel; job-detail head partial GAINS the STOP button.
  7. **Tests** — `tests/test_web_controls_2026.py` (8): `/api/status` shape+states; stop idle-NO-OP honesty + 404 + `request_stop()` busy/idle; `run_job(stop_event=...)` preset → WorkerError + `ran == []` + job failed + "stopped by user" in `job_reports`; gate-override SAVE → file contents, empty → 400, RE-SELECT resets both stages to `pending`; **`test_selection_stage_honours_loose_gate_override`** — the WHOLE POINT: same borderline artifact rejected by the default gate, accepted with a loose job override (fixtures mirror `test_selection_stage.py`); `/api/shutdown` contract (200 + flash + exactly one SIGINT scheduled, `threading.Timer` monkey-faked). Phase-1 tests: analyze-parallel contract, per-clip state (layout+render, incl. error path), ASR auto-ladder attempts (fake `WhisperModel`).
  8. **Live-verified** (server restarted clean): `/api/status` 200 with real job states; job page 200 containing gate form + RE-SELECT + exit link; nav contains pipewrap + exit; `/static/pipewrap.js` + updated `app.css` served; clip detail page renders (no 500 on the new `rendered` logic).
  9. **Invariants held:** zero new deps; HTMX flash contract uniform (200+`HX-Retarget: #flash` for stop/shutdown/gate-override; 200+`HX-Redirect` for reselect); worker.lock still the single gate; sqlite one-thread discipline; `test_worker`/`test_m12_*` untouched pass (stop feature is additive `stop_event=None`).
10. **Same-day follow-up: full error + speed audit** (read-only sweep, disk-verified, no code change needed — details in AGENTS.md 2026-12-07 entry): render is NOT the bottleneck (final compose 3–7 s/clip on the 2080 Super); `FFmpegMediaAdapter` base timeout-60 is dead (every real call overrides); `cpu_threads=0` is the faster-whisper/ctranslate2 documented default (=4 threads) — not a bug; actual cost centers = CPU ASR while Ollama holds VRAM (free the 2080 Super to get float16) + layout's per-clip vision-segment re-cut (caching opportunity behind a freshness manifest); open quality/speed knobs left for a user decision: `beam_size` (hardcoded 5; greedy `1` ≈ 1.5–2× faster on turbo) and `cfg.asr.vad_filter` (exists in config, adapter hardcodes `True` — config currently inert). Web-lane note: `web/runs.py` was refactored onto the `clipper.db.Database` helper + `app.state.run_queue` + registered `RunUnknownJob`/`RunBusy` exception handlers (404/409) — mocks in tests target that surface.

- **Dashboard audit session (2026-12-07 evening, branch `fix-dashboard-audit-2026-12-07`) — full report `docs/AUDIT-2026-12-07.md`.** Two presentation fixes: (1) the pipeline activity dropdown (`<details id="pipewrap">`) moved from the LEFT nav cluster to the RIGHT cluster (between `.lockzone` and `exit ↗`) in `web/templates/base.html` — its `.pipe-panel` is anchored `right:0` at ~560px, so from the left cluster it opened off-screen; **do not move it back left without re-anchoring the panel**. (2) Nav "jobs" link fixed to `href="/"` — the jobs list is `/`, `/jobs/{id}` is detail-only (a bare `/jobs` 404s by design). Suite 1188 passed / 1 deselected, ruff clean. BLOCKED.md items unchanged; GPU0 held by the strata server until the user stops it.

- **Audit-backlog implementation (2026-12-07 late evening, same branch `fix-dashboard-audit-2026-12-07`):** M3d ASR knobs (`cfg.asr.beam_size` new + `vad_filter` wired; per-call kwargs on `ASRAdapter.transcribe`; per-job `asr_override.json` honored by `stages/transcribe._load_asr_override`, sanitized 1–10/bool; `POST /jobs/{id}/asr-override` + job-page TRANSCRIBE panel), M6h vision-segment freshness cache (`vision.manifest.json` beside `vision.mp4` — knob-only re-layouts skip the re-cut; conservative stat+param invalidation), ingest fan-out fixed (only the failing sub-stage marked), pipewrap rows deep-link to `/jobs/{id}`, green success flashes (`_flash_ok`). Spec decisions m3.md M3d-1…3 + m6.md M6h-1 recorded first. Suite 1204 passed / 1 deselected, ruff clean; tests in `tests/test_audit_fixes_2026_12_07.py`. Full report: `docs/AUDIT-2026-12-07.md` §7.

- **Frontend audit pass 2 (2026-12-07 night, same branch `fix-dashboard-audit-2026-12-07`, commit `1bb1771`)** — senior-ui-ux sweep over templates/statics; suite **1212 passed / 1 deselected (gpu)**, ruff clean; regressions pinned in `tests/test_frontend_audit_2026_12_07.py` (8). Long-lived facts for future frontend work:
  1. **htmx 1.9.12 ignores `defaultPrevented` on clicks** (browser-proven with the /tmp playwright harness) — destructive confirms MUST use native `hx-confirm`, NEVER an inline `onclick="return false"` hack. STOP RUN now uses `hx-confirm` in `partials/jobdetail_head.html`.
  2. **Never `hx-push-url` on a polled fragment** (`#joblist`/`#rundetail` 2.5 s polls) — history pollution; removed.
  3. `mutations.js` contract additions: `esc()` escapes quotes; `#clip-font-face` `<style>` UPDATES on font change; trim fields `type="number"` + blur clamp; `postBusy` in-flight keyboard guard; BUTTON not in the inert-tag regex; keys case-insensitive; focus preserved across the `#rundetail` swap (`htmx:beforeSwap/afterSwap` id record+restore).
  4. `pipewrap.js` polls while the tab is visible (no `[open]/:hover` gate) + honest "api unavailable" label.
  5. CSS facts: `.flash-ok` keeps the `#flash > p` box but overrides to green edges; `--faint` is `#7f8694` (AA on `--panel` — do not regress below ~4.5:1); range thumbs 16px/26px hit-area; dead CSS removed (dup `.badge.state-DONE`, `.s-ok/.s-warn`, `.secafter`).
  6. `base.html` Google Fonts link MUST stay non-render-blocking (`media="print"` + `onload` + `<noscript>`) — SSH-tunnel deploys must never wait on fonts.googleapis.com.

- **Dashboard exposure spec — M13 DRAFT (2026-12-07 night, commit `6f3a3f7`, `docs/spec/m13.md`)** — written in response to "what about security if we make it a website". **DRAFT — NOT DECIDED, NOT BUILT; do not implement from it while the header says DRAFT.** Threat model T1–T6 (anonymous mutations, shutdown/rerun DoS, confidential client content, CSRF, no TLS/headers, in-process blast radius web==pipeline-host); exposure levels m13-A: **A = SSH tunnel (RECOMMENDED default — zero code, SSH is the auth/TLS/CSRF boundary)**, B = private mesh (Tailscale-class, app unchanged), C = public via reverse proxy (C-lane m13-1…m13-9: proxy-only termination, cloudflared over privileged ports — no sudo on this host, pre-shared-header auth middleware, double-submit CSRF via one htmx hook, JSONL audit log + shutdown rate limit, CSP accounting for the font `onload`, worker isolation); lanes M13a–M13d, one card each; M13d (runs out of the web process) also fixes the M12 "restart kills in-flight runs" wart. Hard invariant if ever built: loopback behavior byte-identical when `CLIPPER_PROXY_SECRET` is unset (test-pinned). Ops facts re-confirmed for the user: run = `.venv/bin/clipper web` (env-independent since M12); restart = `clipper web --stop` then start (safe only while nothing is `running` — runs are in-process); no server was running at spec time.

- **STATUS 2026-12-10 session 3e (read this first — AGENTS.md tail is the authoritative log):** branch `trim-visibility-2026-12-10` (stacked on `multigpu-p5b-2026-12-10`): trim "does nothing" root-caused from audit.log — every trim POST was a 422 (30–180 s gate) with an INVISIBLE error (off-screen #flash; htmx never swaps non-2xx so no toast) and the re-renders were correct no-ops → `bb3780b`: hxflash.js mirrors errors into toasts + scrolls #flash into view, mutations.js DISABLES the save-trim button outside the gate (legacy 15 s floor mirrored: `gateMin = (plan.end - plan.start) < 30 ? 15 : 30`), queue.py records no-op rerenders as tray progress "no changes — nothing to re-render" (tasktray shows progress on any status). 12 new SIL-OFL STATIC caption fonts installed via `scripts/install_fonts.sh` (13 total — variable [wght] fonts are EXCLUDED, libass renders default weight; inventory rebuilt via fc-scan) `817bbc9`. **M10x social-posting card WRITTEN (PLANNED, lanes OPEN)** `docs/spec/cards/social-posting-2026-12-10.md`: outbox core + YouTubeShortsAdapter already LIVE; remaining Y1/Y2 (YT credential bootstrap + proof), T1 (TikTok sandbox-first), I1 (Instagram — needs Business account + Meta app review + PUBLIC video_url strategy), O1 (multi-platform enqueue); blocked on 4 user decisions (card §3). Suite **1732 passed / 1 deselected**, ruff clean. Card `docs/spec/cards/trimfix-fonts-2026-12-10.md`.
- **STATUS 2026-12-10 (earlier today):** M0–M14 complete; **pipeline-speed card P1–P4 LANDED 2026-12-10 on branch `pipeline-speed-2026-12-10` (not yet merged)** — P1 vectorized `facedec.decode_yunet` (detect 15→4 ms/frame; numpy allowed in facedec, cv2/onnxruntime still banned; M6b purity pin amended); P2 clip-parallel layout `cfg.faces.layout_workers=2` (`CLIPPER_LAYOUT_WORKERS`; **workers=3 OOMs on GPU0 — never raise above 2**), worst layout 631→75 s = 8.4×, layout.json byte-identical; P3 clip-parallel render `cfg.render.render_workers=2` (1.06× only — hardware-capped, kept); P4 loud ASR CPU fallback (`adapters/asr.py last_load_note` → `stages/transcribe.py` writes `<job>/asr_note.txt`, rerun clears it → job-head `.asrnote` warn line in both head contexts, not in the poll sig; faster-whisper has NO batch API and P100s are rejected by ct2 — P5 concurrent-jobs card is the future work). Suite **1685 passed / 1 deselected**. Perf evidence + honest ceiling (~4×/job) in `docs/spec/cards/pipeline-speed-2026-12-10.md`; **post-deploy branch `postdeploy-2026-12-10` (P1–P4 already merged+DEPLOYED, MainPID 2500744)**: C1 `28a7d0a` landscape/square captions = lower-third subtitle geometry derived from the frame (tiktok output byte-identical, frozen snapshot); P6 `bfaed3f` `render_workers=0` = AUTO (min(GPU0 VRAM/450MiB, cores/2, 4), unknown→2); P5a `c897076` `render.gpu_indices` spreads render across GPUs (thread-local subprocess pin, protocol unchanged) — **capability matrix PROVEN: NVENC/NVDEC work on all 3 GPUs incl. P100s; ORT/ct2 reject cc 6.0 (layout/ASR GPU0-only); Ollama defaults GPU1**. **postdeploy branch MERGED to main (`6530ac6`)**; **P5b SHIPPED 2026-12-10 on branch `multigpu-p5b-2026-12-10`** (awaiting merge/restart): `cfg.worker.max_concurrent_jobs=2` (new WorkerConfig) → `worker.run_job` takes a **per-job flock** `run/jobs/<id>.lock` (>1) or the old global `worker.lock` (==1, M8b contract); a **BLOCKING `run/gpu0.lock`** serializes transcribe+layout across concurrent jobs in BOTH modes; `RunQueue(max_concurrent=N)` = N daemon workers (default 1 = M12 contract; `web/app.py` wires 2); `reconcile_orphaned_runs` respects per-job locks (`worker.job_lock_held`). **USER DIRECTIVE — NO ENV EXPOSURE**: P6/P5a defaults baked into code (`render.render_workers=0` AUTO, `render.gpu_indices="0,1,2"`) — `/etc/clipper.env` needs nothing; env vars are optional overrides only. Remaining: P5c queue UI/state rows, P5d `/gpu` occupancy (`docs/spec/cards/multigpu-2026-12-10.md`). Tests `tests/test_multijob_p5b.py` (10). **HOTFIX (same branch)**: `stages/ingest.py` — the M11 download lane creates the job row before proxy/audio extraction finishes; a RUN inside that window used to early-return "done" with no artifacts (transcribe: "Audio file not found"). The early return now verifies 4 completed rows AND the artifact files, and a per-job `ingest.lock` flock makes a concurrent second ingest refuse cleanly without touching the holder's rows. Suite **1725 passed / 1 deselected**; Quickclip card Q1–Q6 complete 2026-12-09; Redesign card R1–R5 built (R5 awaiting user visual acceptance); perf card `docs/spec/cards/perf-2026-12-10.md` drafted, NOT started (L1 long-segment quick mode + P1–P5); **UI audit card `docs/spec/cards/ui-audit-2026-12-10.md` U1–U7 IMPLEMENTED 2026-12-10 on branch `ui-redesign-2026-12-10` (not yet merged to main — deploy = merge + `sudo -S systemctl restart clipper-web.service`, user decision)**: designed error pages, clip-detail 404 (old "known wart" closed), copy pass, a11y finish, persistent clip action bar, settings folds, htmx exit, type-scale fence. Suite **1567 passed / 1 skipped** (not-gpu), ruff clean. **Studio overhaul card `docs/spec/cards/studio-overhaul-2026-12-10.md` V1–V4 also IMPLEMENTED 2026-12-10** on the same branch (app-shell sidebar, job-head title + pipeline pill, registry badges/timecodes/score-pills/filters, style-inspector rail beside the clips grid) — **USER ACCEPTED + DEPLOYED 2026-12-10** — ff-merged to `main`, pushed, `clipper-web.service` restarted; prod serves U1–U7 + V1–V4. DB schema **v9** on branch `gpu-roles-2026-12-10` (`EXPECT_VERSION = 9`; v9 = additive `users.role` column — prod still v8 until this branch deploys). **GPU-roles card `docs/spec/cards/gpu-roles-2026-12-10.md` W1–W4 MERGED (ff `e293b6a..deda94c`) + DEPLOYED 2026-12-10** — prod MainPID 2238773, journal clean, **prod schema v9 live, `rbilal` promoted to admin**: nvidia-smi GPU monitor (`models/gpu.py`, pure `gpumon.py` parser, `adapters/gpu.py` NvidiaSmi/Fixture, `/gpu` + `/api/gpu` + admin-only `/api/gpu/power` in `web/gpu.py`, `static/gpumon.js` hand-rolled SVG sparklines) + admin/user roles (migration v9, core last-admin guard, `web/users.py` admin CRUD, per-request shell identity chip, `static/hxflash.js` app-wide htmx error-flash re-surface) under §Security checklist S1–S7 (card is the authority). Suite **1612 passed / 1 deselected**, ruff clean. **ui-polish `59fc8e8` DEPLOYED 2026-12-10** (sidebar-chip monogram collapse in rail/phone, GPU cards human-scale, process-path clamp, users `· you`). **downloads-gpuhist card D1/D2/G1/G2 DEPLOYED 2026-12-10** (ff `2ee2f4a..33773f2`, MainPID → 2310657): `/media?download=1` server-derived filenames + `.dlbtn` anchors + server-side GPU history (`deque(maxlen=30)` in `web/gpu.py`, rides the `/api/gpu` envelope) + stateless `gpumon.js`. **phone-fit card M1/M2 DEPLOYED 2026-12-10** (`b19a6bb`, MainPID 2310657 → **2339160**): killed the iOS zoom-out (clip page 726px / job detail 438px at 390px viewport → `min-width: 0` containment + `minmax(0,…)` tracks + `.edtoggle` nowrap fixes) + clip preview phone quality (`playsinline`, natural height). All pages 390px, suite **1648 passed / 1 deselected**. Open: zohair tailnet join (offline) + first audit-log login; sudoers rule for `-pl` = user decision; perf card not started; GPU reseat (user); phone re-check on real iPhone (user). **Production is systemd `clipper-web.service`** (`/etc/clipper.env`, `CLIPPER_WEB_AUTH=1`, `ExecStart=.venv/bin/python -m clipper web --host 127.0.0.1 --port 8000`, `Restart=always`) behind tailscale serve → `https://rai-server.tailf641b5.ts.net` — the old "no systemd / tunnel-only / no auth" notes above are SUPERSEDED for prod. Restart: `echo '<pw>' | sudo -S systemctl restart clipper-web.service` (sudo is password-gated; ask the user). Prod web has auth ON → `curl 127.0.0.1:8000` returns 303; verify in-process with `cfg.web.auth = False` + `starlette.testclient.TestClient(create_app(cfg))` instead.
- **Durable task queue (Q6, 2026-12-09) — `src/clipper/web/queue.py`:** heavy background ops (downloads, rerenders) go into the sqlite `tasks` table (migration v8) and a single supervisor thread `clipper-tasks` runs ONE at a time — GPU safety by construction. Tasks WAIT for `worker.lock` inside the task instead of 409-ing; dedupe per kind (`TaskAlreadyQueued` → 409); queued-only cancel (`POST /tasks/{id}/cancel`); startup `reconcile_orphaned_tasks` fails stranded `running` rows. Activity tray `partials/tasktray.html` renders on every page (`#tasktray`, self-polls `GET /partials/tasks` every 2.5 s). Pipeline RUN/RERUN/STOP stay on the M12 `RunQueue` — do not merge the two lanes.
- **Q6 hard-won facts (pinned by `tests/test_quickclip_q6_2026_12_09.py`):** polled-fragment `data-sig` attributes MUST be PLAIN TEXT (e.g. `"{id}:{status}:{progress};…"`) — `json.dumps` through Jinja becomes `&#34;` and livepoll's raw-text comparison silently swaps every poll (real bug, caught in CDP verification). Progress belongs in the signature. Tests must `app.state.task_queue.stop()` in fixtures and drain with `run_pending()` (no sleeping races).
- **Quick mode (Q3) — pure `src/clipper/quick_split.py`:** NO I/O, NO adapters; sentence-boundary packing (close at first boundary ≥120 s, 180 s safety net via `cuts.MAX_CLIP_S`); every segment becomes a clip; no LLM. Long-video 5–10 min segments are the perf card's L1 lane — NOT built; `cuts.MAX_CLIP_S=180.0` blocks them by design until then.
- **Redesign tab system (R2/R3, 2026-12-09) — `src/clipper/web/tabs.py` + `static/jobtabs.js`:** job page tabs served from `partials/jobtabs/{job_id}/{tab}`; accordion lives in `mutations.js`; panels are toggled, never removed; GET routes in `routes.py` stay FROZEN (lane files only). Motion budget (R5): functional only, ≤150 ms, `prefers-reduced-motion` instant, **NO `animation-delay` in `app.css`** (pinned by `tests/test_redesign_r5_2026_12_09.py`).
- **Browser verification pattern (no new deps):** pre-cached `~/.cache/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell` + Node 22 built-in `WebSocket`/`fetch` = zero-dep CDP driver (spawn `--headless --disable-gpu --no-sandbox --remote-debugging-port=NNNN --remote-allow-origins=*`, `GET /json/list`, Runtime/Page/Log.enable). This caught a real shipped bug (the `data-sig` escaping one) that TestClient never could — verify shipped UI work against a real browser on a throwaway port + `/tmp` data copy, never just fixtures.
- **Shell gotchas burned into muscle memory:** `pkill -f <pattern>` kills the calling bash tool call (exit 143) — use `kill $(pgrep -f "name" | head -1)` from a SEPARATE call. `sqlite3` CLI is NOT installed — query via `.venv/bin/python -c "import sqlite3…"`. No `load_config` in `clipper.config` — use `from clipper.cli import get_config`. Web DB connections are per-request READ-ONLY (`ro._conn`, never commit) — direct SQL in routes must `conn.commit()` explicitly. Jobs list is served at `/`, NOT `/jobs` (`/jobs` 404s).
- **Dashboard defect fixes (2026-12-08)** — four user-reported defects fixed, suite **1233 passed / 1 deselected**, ruff clean, tests in `tests/test_dashboard_fixes_2026_12_08.py`; full entry in AGENTS.md 2026-12-08. Long-lived facts: (1) `RunQueue` owns ONE persistent stop `threading.Event` (lazy per-signal creation was the STOP no-op bug — never regress to per-click events); (2) `runsvc.reconcile_orphaned_runs(cfg)` runs at `create_app` startup and marks stranded `running` jobs/stages `failed` when `worker.worker_lock_held(cfg)` is False — m12-7's "restart kills in-flight runs" wart now leaves an honest `failed` row instead of a lying `running` one; (3) `worker.worker_lock_held()` is the only honest lock check (`lock_path` file is always 0 bytes — size checks are a lie); (4) NEW mutation `POST /clips/{clip_id}/delete` → `qc_edits.delete_clip` (row + clip dir, 409 if outbox posts pending/scheduled/posting, `hx-confirm` in UI, files unrecoverable by design); (5) CSS: `<details>` in the nav inherits the generic `details` card/summary rules (padding+border+uppercase+"+" marker) — `#pipewrap` must keep its ID-specificity resets or the sticky topbar inflates 56→100px and squishes the page head.

## Status addendum (2026-12-11 session 3l)
**React R4 SHIPPED — the last page lane** (`9d51ea4`+`67128e8`+`65d6a3c`, branch
`ui-react-r4-2026-12-11`, **STACKED on the unmerged R3 branch** — merge R2→R3→R4 in order):
JSON mirrors for everything R1–R3 left — `/api/ui/me`; outbox (`/api/ui/posts`, clip posting
sheet, post/retry/cancel via `posts.enqueue_post` shared half, `POST_STATES` vocabulary);
job gate/ASR/re-select via shared `runs` halves (mirror ENFORCES the min/max the classic form
only declared); users admin + `/api/ui/gpu/power` (`gpu.apply_power_limit` — one copy of the
security path; admin re-checked server-side everywhere). SPA: `#/posts`,
`#/clip/{id}/posting` (LIVE two-step), `#/gpu` (**Recharts 3.11** over the server-side G1
window), `#/users`, JobSettingsPanel on the job page, `/me`-gated nav. **Ban-guard permanently
fixed**: tailwind `source(none)` + explicit `@source` — v4 was re-scanning committed `dist/`
and re-extracting minifier-folded strings. Suite **1874 passed / 1 skipped**; ruff + ban-guard
clean; CDP browser check (25 probes). **Jinja templates + fragment tests NOT deleted — user
validates the SPA first; the deprecation sweep is its own lane.** Next: user validation →
merge lanes → Jinja-deprecation lane.

## Status addendum (2026-12-11 session 3l cont.)
**React R5 SHIPPED — FULL PORT COMPLETE** (`62c2450`+`cd1a3e9`, branch
`ui-react-r5-2026-12-11`, STACKED on R4 — merge R2→R3→R4→R5): the last three mutation families
mirrored (metadata regen, burned preview frame, batch-apply two-phase + one-step undo) +
BatchApplyPanel/batch checkboxes/Regen metadata/preview-frame UI. JSON bodies FLATTEN INTO the
classic coercion helpers — one copy of every knob validation. 14 pins; suite **1888 passed /
1 skipped**; CDP browser-verified end-to-end (caught a postJson double-read the build couldn't).
**The SPA now covers every functional surface** (login stays classic by design). Next: user
validation → merge → Jinja-deprecation lane.

## Status addendum (2026-12-11 session 3k)
**React R3 SHIPPED — the crown jewel** (`60cb7b8`+`ed46056`+`c0b8390`+`54e073a`, branch
`ui-react-r3-2026-12-11`, **STACKED on the unmerged R2 branch** off `c1fc5e2`): pure
`captions.ass_to_events` parser (rendered `captions.ass` → JSON overlay structure; karaoke `\kf`
timings; libass-accurate cursor ACCUMULATES across `\N`; zero-is-valid) +
`GET /api/ui/clips/{id}/editor` envelope (effective cut + gate bounds w/ legacy grandfathering,
parsed captions — null when absent — clip-relative shot markers, font/style inventories) +
SPA `#/clip/<id>` player-first editor (`ClipEditorPage.tsx` + `CaptionOverlay.tsx`: rAF-synced
karaoke overlay, trim track w/ gate enforced by clamping client-side + verbatim server-side,
shot markers, playhead, font picker that previews in-player then commits via the caption mirror
CARRYING all 20 knobs — the layer REPLACES). Honest copy: no transitions exist; tracking =
face-follow. Suite **1854 passed / 1 skipped** (9 pins), ruff + ban-guard + tsc clean, CDP
browser check passed. LESSONS: (1) Tailwind's scanner reads plain strings AND comments — a
`"shadow"` object key emitted a banned `.shadow` utility (ban-guard FAIL) — assemble risky
words; (2) an `edit` batch with one non-matching oldText SILENTLY drops the other edits —
tsc/build stayed green (un-imported page tree-shook away), only the browser check caught the
unwired route: **CDP or nothing for routing**. Next lane: R4 (remaining pages + Jinja
deprecation).

## Status addendum (2026-12-11 session 3j)
**React R2 SHIPPED** (`504879b`+`db35832`+`00f9246`, branch `ui-react-r2-2026-12-11` off
`main` @ `6bb25d9`, unmerged): JSON parity lane `src/clipper/web/uimutate.py` —
`GET /api/ui/jobs/{id}` (full envelope from the SAME routes.py helpers as the Jinja page;
`?light=1` = head+stages-only polling twin) + mutation mirrors (approve/reject/trim/caption/
layout/rerender/delete-clip, delete-job/format/force-select) whose caption/layout/job-format/
force-select bodies are SHARED `apply_*` service halves extracted into `mutations.py` (HTMX routes
are thin wrappers — the surfaces cannot drift; Jinja contract byte-identical). Error dispatcher:
`{"error": text}` under `/api/ui/*`, HTMX fragment elsewhere; same 404/409/422 codes. SPA
`#/job/<id>` page (head + stage rail + clip cards w/ QC action bar + trim/caption/style prefill
forms + registry make-clip); light-poll merges heavy sections, full refetch on terminal flip.
NOT mirrored (R3/R4 owns): metadata regen, preview, batch/undo, gate/ASR overrides. Suite
**1846 passed / 1 skipped** (16 pins incl. verbatim validation-text parity), ruff + ban-guard +
tsc clean, CDP browser check passed (approve→JSON mirror→toast end-to-end, no overflow at
390px). Next lane: R3 (player-first clip editor — the crown jewel).

## Status addendum (2026-12-11 session 3i)
**React R1 SHIPPED** (`6e80ce8`+`ea882c1`+`3dc74e9`+`ae00fe4`, branch `ui-react-2026-12-10` off
`main` @ `4b5b7ad`, unmerged): SPA app shell (collapsible persisted sidebar R-c, hand-rolled hash
router, Activity dock R-b with 2.5s `/api/ui/tasks` poll + deletion/error inbox, toast stack) +
jobs list page (attention groups, RUN/RE-RUN, R-a animated delete → dock, R-d new-job form without
Client). Server added `GET /api/ui/tasks`. Suite **1828 passed / 1 skipped**. Two lessons encoded in
`clipper-ui/SKILL.md`: vite `base` must be `"/ui/"` (double-prefix = blank page invisible to
TestClient) and root-gitignore `lib/` excluded shipped source; **shipped UI gets a CDP
real-browser check, never TestClient alone**. Next lane: R2 (job detail + QC/mutation JSON parity).

## Status addendum (2026-12-10 session 3h)
**Session loop is live**: one fresh pi session per task lane — start with `/next-lane [card-slug]`
(template `.pi/prompts/next-lane.md`; invariant five in AGENTS.override.md §Session loop). Card
Status sections are the queue; baseline pytest+ruff gate before code; docs sync IS the handoff.
**Dashboard redesign → React**: card `docs/spec/cards/ui-react-2026-12-10.md`, **R0 SHIPPED**
(`2b0559b`+`d76e6f6`, branch `ui-react-2026-12-10` unmerged): `src/clipper/web/ui/` (Vite+React
+TS+Tailwind v4+lucide, dist/ committed), `web/uispa.py` (`/ui`, `/api/ui/jobs`), design bans via
`scripts/check_ui_bans.py`. Suite 1824 passed / 1 skipped. Next lane: R1 (app shell + jobs list).

**2026-12-11 (session 3m):** R2→R5 FF-MERGED to `main` (`c86f14e`) — full React port live-pending-
restart at `/ui` (dark mode default). New shipped card: `docs/spec/cards/ui-polish-2026-12-11.md`
(branch `ui-polish-2026-12-11`): dark mode via `.dark` token scope + persisted toggle, GPU page
rebuilt as ALL-GPUs-one-view sparkline cards (user clarification — no per-GPU switching), README
refreshed. Suite **1891 passed / 1 skipped**, CDP 16/16. Queue after user GO: Jinja-deprecation
lane, then video-editor V0 (`docs/spec/cards/video-editor-2026-12-11.md`).

## Status addendum (2026-12-11 session 3n)
**Studio-redesign plan WRITTEN (docs-only, no code):** card
`docs/spec/cards/studio-redesign-2026-12-11.md` — Liquid Glass + OpusClip-inspired
studio (lanes S0–S7: design tokens/primitives → shell reskin → `#/job/<id>/studio`
IA → ingestion gallery → reframe backend/UI → caption presets/studio → ClipAnything
discovery backend/UI → consolidation), companion docs `docs/spec/liquid-glass.md`
(design reference + ban-reconciliation proposal) and
`docs/spec/studio-audit-2026-12-11.md` (architecture audit + backend gap classes).
**Gated on user decisions D1–D6 (card §0); no lane may start before they are
answered.**

## Status addendum (2026-12-11 session 3o)
**Studio-redesign UNBLOCKED + lane S0 SHIPPED** (branch `studio-redesign-s0`,
NOT merged): user answered D1–D6 — D1 glass allowed (sheen whitelist + hairline
shadows), D2 studio-redesign umbrella (video-editor V-lanes feed it), D3 **local
file upload IN SCOPE** (new lane S3U: multipart ingest backend — no upload
endpoint exists today), D4 4:5 FormatPreset, D5 ClipAnything extra discovery
pass (S6a eval gates), D6 6–8 original caption presets. Decisions recorded in
card §0. **S0 (design foundation) done:** ban-guard amendment + glass tokens +
`GlassPanel/GlassCard/GlassTabs/PillInput` primitives + `.glass-ctl` state
classes + dark re-tune + `#/studio-preview` dev gallery; suite **1902/1**,
ruff/ban-guard/tsc green, CDP 12/12. NEXT lane: **S1** (app shell reskin).

## Status addendum (2026-12-11 session 3p)
**Studio-redesign lane S1 SHIPPED** (branch `studio-redesign-s1`, off `main` @
`da0f71f` — **S0 was FF-merged to `main`** by then, NOT merged itself yet):
three-level Liquid Glass hierarchy on the standing SPA shell, class-level only
(zero behaviour change): `--color-env` token (light `#eaeff5` / dark `#05070b`,
both scopes pinned) as the page backdrop + two fixed blurred solid ambient
washes (D1-amendment form, no gradient syntax); sidebar = glass-1; dock/handle/
toasts = glass-2 + pill toasts. Suite **1909/1**, ruff/ban-guard/tsc/build
green, CDP **13/13** both themes + busy-content dock contrast **5.91:1** (the
card's named risk). Pins `tests/test_studio_s1_2026_12_11.py`. Viewing needs
merge + `clipper-web` restart (user-managed). NEXT lane: **S2** (studio shell
IA + source stage) via `/next-lane studio-redesign-2026-12-11 s2`.

## Status addendum (2026-12-11 session 3q)
**Studio-redesign lane S2 SHIPPED** (branch `studio-redesign-s2`, off `main` @
`70bf340` — **S1 was FF-merged to `main`** by then, NOT merged itself yet):
the studio workspace IA is live at `#/job/<id>/studio[/<stage>]` —
`GET /api/ui/jobs/{id}/studio` (read-only uimutate envelope, same routes.py
helpers, source-text provenance pins), shared `VideoPreview` extracted from the
R3 editor FIRST (behaviour-identical), `StudioPage` = head + six-stage rail +
persistent proxy player (node survives stage switches; `key` = job id only) +
source timeline (shot-marker bands, clip regions, click-to-seek), honest stubs
for S3+ stages, "Open studio" entry on the job page. Suite **1919/1**, ruff/
ban-guard/tsc/build green, CDP **13/13**. Pins
`tests/test_studio_s2_2026_12_11.py`. Viewing needs merge + `clipper-web`
restart (user-managed). NEXT lane: **S3** (Experience C: ingestion + clip
generation studio; S3U upload backend rides with it) via
`/next-lane studio-redesign-2026-12-11 s3`.

Long-lived facts the plan relies on: no upload endpoint (URL-only
intake); no prompt-conditioned discovery (Exp. A = real new stage, investigate →
evaluate → build); ~~FormatPreset = tiktok/landscape/square only~~ (S4a 2026-12-12:
**tiktok/landscape/square/portrait45** — the vocabulary is enum-derived, never hardcode);
~~tracking-overlay data ... with no JSON endpoint~~ (S4a: editor envelope ships
`tracking_overlay` via pure `clipper.overlay`); style presets = default+compact only;
posting platforms = youtube_shorts (live)/tiktok/instagram (proofs pending)/manual —
no LinkedIn/FB/X.

## Status addendum (2026-12-11 session 3r)
**Studio-redesign lane S3 SHIPPED** (branch `studio-redesign-s3`, off `main` @
`b5a8e4e`, 5 commits, **NOT merged — user merge call**): Experience C on REAL
data only. (1) Envelope (`_clip_row_json`, uimutate.py) now ships
`weighted_score` (real M5 score; quick 0.0 = honest data, UI gates the badge on
job mode), `duration_s` (render.json truth, null until rendered) and `platforms`
(`posts.POST_PLATFORMS`) — NO new endpoint (card §8's extend-the-envelope rule).
(2) **Intake pill**: NewJobForm restyled on the S0 PillInput — "Drop a video
link…", Get clips (smart) / Auto-edit (quick), options disclosure,
`POST /jobs/new` unchanged; **URL-only until lane S3U** (D3) with an honest
label. (3) **Gallery** on the job page: explicit-col responsive grid (S0
implicit-grid lesson), aspect-preserving media, quick-gated score badge (shared
`scoreTone()` — one copy of the 7.2/5.5 thresholds), duration chip (rendered
truth / honest cut-window fallback), platform marks = yt/tiktok/ig/manual only.
Suite **1941/1**; ruff/ban-guard/tsc/build clean; **CDP 14/14** (intake
end-to-end incl. dock + real yt-dlp ingest, real scores/durations/aspect dims,
quick gating, failed-run RE-RUN, 390px, console clean). CDP caught 2 real
defects: missing `platforms` key; 390px pill overflow (Chrome input floor +
125%-scale buttons → field full-row below `sm`). 8 pins
`tests/test_studio_s3_2026_12_11.py`. **NEXT lane: S3U** (upload backend per D3
— must land before S3's upload affordance lights), then S4a. Viewing needs
merge + `clipper-web` restart (user-managed).
- **S3U upload intake backend SHIPPED (2026-12-12 session 3s, branch
  `studio-redesign-s3u`, NOT merged):** local file upload at intake —
  `POST /jobs/upload` (`web/uploads.py`, new lane file). Long-lived facts:
  (1) knobs `sources.upload_max_mb` (4096) + `sources.upload_extensions`
  (mp4/mov/mkv/webm/m4v/avi) in config.py + config.yaml; the CLIENT
  content-type is deliberately IGNORED (untrusted — the ingest probe is
  the truth). (2) Stored names are ALWAYS server-derived
  `upload_<uuid4>.<ext>` (D1 discipline — user filenames never touch disk).
  (3) The route ENQUEUES a durable `upload` task (Q6 — never heavy work in
  the request); `_run_upload` in `web/queue.py` removes the staged file on
  failed ingest. (4) Both intake lanes converge at `sources._ingest_body`
  (caller HOLDS worker.lock — flock is not re-entrant, never nest) and form
  knobs parse through ONE `sources.parse_job_knobs()`. (5) NEXT step: the
  S3 pill upload affordance + an `/api/ui` JSON mirror — the classic route
  alone serves HTMX only.

## Status addendum (2026-12-12 session 3t)
**ui-retirement lane T0 SHIPPED (docs-only, branch `ui-retirement-t0`, NOT merged):** full
classic-surface inventory in card `docs/spec/cards/ui-retirement-2026-12-12.md` §T0 (A–G).
Long-lived facts: (1) SPA parity has **6 gaps (G1–G6)** — the SPA still calls classic POST
routes `/jobs/new`, `/jobs/upload`, `/jobs/{id}/run|rerun`, `/jobs/{id}/stop`,
`/tasks/{id}/cancel` directly, and `/jobs/{id}/delete` even though its mirror exists (caller
switch only). New lane **`T1mirror`** (JSON mirrors for G1/G3/G4/G5) must land before/with
T1b; T1a (classic GET pages/partials/static JS) is unblocked. (2) KEEP-verified surfaces:
`/media`, `/api/fonts|styles|gpu`, `/login|/logout` (login.html is STANDALONE — uses app.css
`.login-*`; error.html extends base.html + `_ui.html::crumbs`, so those two templates are
KEEP-slimmed, not deleted), all `/api/ui/*`, authsec. (3) Orphan judgments at T1a/T1b (§D):
`/api/status` (pipewrap-only), `/fonts/{file}` (classic editor only — SPA never loads font
files), classic `/api/gpu/power` wrapper (the `/api/ui` mirror owns `gpu.apply_power_limit`).
Baseline 1960/1 + ruff clean on `main` @ `2120f2d`. NEXT: `/next-lane
ui-retirement-2026-12-12 t1a`.

## Status addendum (2026-12-12 session 3x — opus-intake O2 SHIPPED; CARD COMPLETE)
**O2 SHIPPED** (session 3x, branch `opus-intake-o2`, commit `8374c1f`, merged by
the session under the STANDING MERGE GO): direct-to-studio handoff (D1=A). In-lane
verification: `/api/ui/tasks` already carried `job_id` in `_TASK_FIELDS` but intake
tasks were never given one (created `job_id=None`; `queue.finish_task` discards the
runner's return value) → minimal fix `Database.set_task_job` + both runners
(`_run_download`/`_run_upload`) surfacing the job id after `run_ingest`. SPA:
`NewJobForm` polls `GET /api/ui/tasks` for its own task id and navigates to
`#/job/<id>/studio` the moment the job lands (both intake lanes); failed/cancelled
+ stale-server paths reset the pill honestly (dock carries the error). 10 pins;
suite **1708/1**, ruff + ban-guard + tsc clean; **CDP 8/8** (real upload →
processing → studio mount; real failed ingest → honest reset; 390px clean).
The opus-intake card is COMPLETE — no lanes open.

(prior addendum, sessions 3v/3w: O0 mirrors @ `fad1ce4` + O1 unified landing @
`4aa2885` — see clipper-ui "Opus-intake" section for the long-lived contract facts.)
**NEXT lane: T1mirror** (G3 run/rerun + G4 stop + G5 cancel JSON mirrors + G6
caller switch + G7 SPA download anchors; T1b cleanup after) — `/next-lane
ui-retirement-2026-12-12 t1mirror`. Viewing O1/O2 in prod needs merge +
`clipwebrestart` (user-managed).

## Status addendum (2026-12-12 session 3y — ui-retirement T1mirror SHIPPED; G1–G7 ALL CLOSED)
**T1mirror SHIPPED** (session 3y, branch `ui-retirement-t1mirror`, commit `0663127`,
merged by the session under the STANDING MERGE GO): the last SPA→classic-POST gaps
are closed. Shared halves (R4 pattern — one copy of the logic + texts):
`runs.submit_run(app, job_id, retry=)` / `runs.stop_run(app, job_id)` (+ message
constants `RUN_QUEUED_MSG`/`RERUN_QUEUED_MSG`/`STOP_REQUESTED_MSG`/`STOP_IDLE_MSG`)
and `queue.cancel_queued(db, task_id) -> (status, message)` (+ `CANCELLED_MSG`);
the classic routes are thin wrappers with byte-identical HTMX contracts (pinned).
Mirrors: `POST /api/ui/jobs/{id}/run|rerun|stop` + `POST /api/ui/tasks/{id}/cancel`
(`runsvc.RunUnknownJob`→404, `RunBusy`→409 in the path-aware dispatcher;
`/api/ui/tasks/` id-gated in hardening). G6: JobsPage delete+run and ActivityDock
cancel call ONLY mirrors; toasts render the SERVER-owned message. G7: download
anchors ported (job-page clip card + clip editor + studio source; rendered-gated;
D1 `?download=1` route) + 4 dead "classic page" links swept. 19 pins;
suite **1727/1**, ruff + ban-guard + tsc clean; **CDP 6/6** (anchors ×3 surfaces;
RUN → mirror → real RunQueue → honest stage failure E2E; 390px; console clean).
**T1b (delete classic POST/HTMX routes) is UNBLOCKED.**

(prior addendum, session 3x: opus-intake O2 @ `8374c1f` — card COMPLETE.)
**NEXT lane: `/next-lane ui-retirement-2026-12-12 t1b`** OR studio-redesign
**S4a** (`/next-lane studio-redesign-2026-12-11 s4a`). Viewing T1mirror in prod
needs merge + `clipwebrestart` (user-managed).

## Status addendum (2026-12-12 session 4a — ui-retirement T1b SHIPPED; classic mutation surface DELETED)
**T1b SHIPPED** (session 4a, branch `ui-retirement-t1b` off `main` @ `d23b048`,
merged by the session under the STANDING MERGE GO; lane = loop-plan A1). The
classic POST/HTMX mutation routes are **DELETED** — the React SPA's `/api/ui/*`
JSON mirrors are the ONLY mutation/intake surface in the whole web app.
Long-lived facts for future sessions:
- `register()` bodies are GONE in `web/mutations.py`, `posts.py`, `sources.py`,
  `uploads.py`, `users.py`, `queue.py`; `runs.py` keeps only `POST /api/shutdown`
  (KEEP list) + the shared halves; `gpu.py` keeps `GET /api/gpu` only.
  `/fonts/{file}` + classic `POST /api/gpu/power` deleted per card §D verdicts
  (`gpu.apply_power_limit` half + `/api/ui/gpu/power` mirror survive).
- The lane files survive as SHARED-HALF modules: `apply_*` + coercion helpers
  (mutations), `enqueue_post`/`post_error_status`/`redact` (posts),
  `submit_run`/`stop_run` + `*_MSG` + `_parse_and_save_gate/_asr`/`_reset_stages`
  (runs), `submit_url_job` (sources), `submit_upload` (uploads),
  `_guard`/`_conn` (users), `cancel_queued`/`CANCELLED_MSG` (queue). NEVER
  re-implement their logic in a route — the mirrors are the only callers.
- Error dispatch is **JSON-ONLY** everywhere: uimutate + uiintake dispatchers
  and `install_error_pages` (no HX-Request branch; htmx is dead). One response
  shape: `{"error": text}`. Success: `{"ok", "message", "redirect"}` (+`task`).
- `hardening._GATED_PREFIXES` = `/api/ui/jobs/`, `/api/ui/clips/`,
  `/api/ui/tasks/` ONLY; `id_path_allowed` validates `segs[3:]`. New
  id-carrying `/api/ui` families must extend the tuple.
- Test gotcha: R2-era mirrors read **FORM** bodies (`await request.form()`),
  R5 batch/preview mirrors read **JSON** bodies — match the route when
  writing pins.
- Evidence: 40 pins `tests/test_ui_retirement_t1b_2026_12_12.py` + 20 test
  files re-aimed (service behavior keeps a pin); suite **1767/1**, ruff +
  ban-guard + tsc clean; CDP smoke 8/8. Review: 0 hard / 4 documented
  judgements — htmx remnants in `authsec.py`/`static/app.css`/`static/auth.js`
  + `/api/shutdown`'s pinned flash response are queued as card **T2 item (d)**
  (authsec is KEEP-list — user OK required even for dead-branch deletion).
- Ops: a stale throwaway CDP server from an earlier session was found on :8491
  during the smoke (killed) — ALWAYS verify the port serves YOUR code before
  trusting a probe. Prod viewing of T1b needs `clipwebrestart` (user-managed).

**NEXT lane: loop A2 = card T2 item (a) `t2-audio`** (source-stage audio in the
studio player — senior-debugging first; M1 is COMPLETE so a dated spec entry is
required before any change) — `/next-lane` (queue authority:
`docs/spec/loop-plan-2026-12-12.md`).

(prior addendum, session 3y: T1mirror @ `0663127` — G1–G7 all closed.)

## Status addendum (2026-12-12 session 4g — studio-redesign S4a SHIPPED; reframe backend)
**S4a SHIPPED** (session 4g, branch `studio-redesign-s4a` off `main` @ `0a24f70`,
merged under the STANDING MERGE GO; lane = loop-plan B2). Long-lived facts for
future sessions:
- `FormatPreset` = **tiktok / landscape / square / portrait45** (4:5, 1080×1350,
  rational (4,5) — additive member; `dims`/`rational` properties). The allowed-format
  vocabulary is **enum-derived** (`_FORMAT_VALUES = tuple(f.value for f in
  FormatPreset)` in `sources.py` + `web/mutations.py`; `qc_edits.set_clip_format`
  validates via the enum constructor) — NEVER hardcode a format tuple again.
  `ClipLayoutArtifact.format` Literal gained `"portrait45"` additively.
- NEW pure module **`src/clipper/overlay.py`** — `tracking_overlay(artifact)` maps a
  `ClipLayoutArtifact` to `{source_width, source_height, tracks:[{role, boxes:
  [{t,x,y,w,h}]}]}`: boxes normalized 0..1 by source dims, 4dp, zero-is-valid.
  Contract mirror in `docs/spec/contracts.md` §S4a. Transient API view — NOT a
  persisted artifact.
- Envelopes: `GET /api/ui/clips/{id}/editor` ships `tracking_overlay` (null when
  layout.json absent/unusable) + `clip.format`; `GET /api/ui/jobs/{id}/studio`
  regions ship additive `format` (the D-V0-3 assignment for S4b).
- Render: `center_crop` on a PORTRAIT preset **CROPS** the clip's exact M6e window
  (first `crop_path` key; empty → clean `MediaError` naming the M6e producer);
  tiktok `_CENTER_CROP_VF` + landscape/square fit+pad unchanged. NO safe-zone entry
  for portrait45 (D-S4a-3 — C1 frame-derived geometry).
- Evidence: 18 pins `tests/test_studio_s4a_2026_12_12.py`; suite **1827/1**, ruff +
  ban-guard clean (backend-only); render assay: real ffmpeg burn → 1080×1350, no
  letterbox. Review 0 hard / 3 judgements (studio-redesign card S4a block).

**NEXT lane: loop B3 = S4b reframe stage UI** (aspect selector bound to the V0 format
mirror; crop overlay + safe-area guides + preview-crop; tracking visibility off
`tracking_overlay`) — `/next-lane` (queue authority: `docs/spec/loop-plan-2026-12-12.md`).

## Status addendum (2026-12-12 session 4h — studio-redesign S4b SHIPPED; reframe stage UI)
**S4b SHIPPED** (session 4h, branch `studio-redesign-s4b` off `main` @ `3f57cea`,
merged under the STANDING MERGE GO; lane = loop-plan B3). Long-lived facts:
- The studio "reframe" stage is LIVE (`ReframeStage` + `TrackingBoundary` in
  `web/ui/src/components/`): aspect selector = the FormatPreset enum
  vocabulary (drift-fenced pin), commits via the V0 `/format` mirror;
  re-layout via the existing `/rerender` relayout mirror; explicit tier-2
  burn proof via `/preview`. Boundary = the S4a overlay drawn over the
  WORKSPACE player (rAF, hold-step, 0.05 s downsampling, zero-is-valid).
  Facts + the CDP-caught sibling-video bug live in the clipper-ui skill's
  S4b addendum.
- Suite **1839 passed / 1 skipped**; CDP 18/18 on a seeded throwaway server;
  review 0 hard / 3 judgements (studio-redesign card §S4b status block).
- Prod viewing of S4a+S4b still needs `clipwebrestart` (user-managed).
- **NEXT: loop lane B4 = S5a caption preset library** (6–8 ORIGINAL presets
  over the 20-knob space, D6; assay frames under `assets/styles/refs/`; NO
  render-pipeline changes; `load_styles` may pick presets up with zero code
  change — verify first).

- **STUDIO-REDESIGN S5a SHIPPED 2026-12-12 (session 4i, branch `studio-redesign-s5a`, loop lane B4 — PHASE B continues):** caption preset library — 6 original presets (`boldkar`/`cleanlower`/`podstack`/`hookfirst`/`broadcast`/`quiet`) over the BURN-CONSUMED knob space only + burned assay refs for all 8 (`assets/styles/refs/`, `scripts/style_assay.py`). Key audit **D-S5a-1**: the M7a burn engine consumes only font/size/margins/max_words/max_chars/max_lines — color/bold/outline/shadow/karaoke/safe_top resolve but never burn (fence-pinned). **D-S5a-4 discovery (OPEN, future pipeline card):** first-render path ignores the style/override stack; only rerender applies it. Zero code change for the loader; default/compact frozen byte-identical. 22 pins, suite **1861/1**, ruff+ban-guard clean. Card `docs/spec/cards/studio-redesign-2026-12-11.md` §S5a = the S5b handoff. **NEXT: loop lane B5 = S5b caption studio UI.**

## Status addendum (2026-12-12 session 5a — dashboard-evolution plan APPROVED; D5 SHIPPED: loop tooling VENDORED)

- **DASHBOARD-EVOLUTION PLAN APPROVED (user, 2026-12-12):** the discovery/plan doc
  `docs/spec/dashboard-evolution-2026-12-12.md` (Home / My Projects / Asset Library
  IA on the existing glass SPA; job==project 1:1, zero new tables; "loop coding"
  finding = the agent session loop, no such product feature) is APPROVED. Phase D
  queued in `docs/spec/loop-plan-2026-12-12.md`: **D0** sidebar IA/nav refresh →
  **D1** My Projects (`#/projects`) → **D2** Home (recipe quick-start over the O0/O1
  mirrors + recent projects/clips; ≤1 tiny read-only backend addition) → **D3** Asset
  Library (`#/assets`, read-only `GET /api/ui/assets` over on-disk artifacts) →
  **D4 Brand Kit = roadmap record only, NO lane, no fake nav item.** B5–B8/C1–C4 run
  BEFORE Phase D.
- **LOOP TOOLING VENDORED (D5, this session):** the unattended driver now lives in
  the repo at **`scripts/loop/run-loop.sh`** (was an unversioned `~/lane-loop/`
  file). Runtime state stays OUTSIDE the repo (`~/lane-loop/` = logs + STATUS.md;
  override `LOOP_STATE_DIR`). Start/watch/stop + guards + env overrides:
  `docs/OPS-RUNBOOK.md` §9. Pins: `tests/test_loop_tooling.py` (5) — driver
  vendored+executable, guards intact (exact-line `grep -qx "LOOP-DONE"`; dirty-tree
  refusal; no sudo in command position), loop-plan checkbox/ledger grammar
  machine-checked, README false-claim sweep, runbook pointer. README's stale
  "Jinja fallback remains" claim is GONE; status table rebuilt (suite 1866).
- **NEXT: loop lane B5 = S5b caption studio UI.** Prod is still pre-O1 — every
  Phase A–D lane is invisible until the user runs `clipwebrestart`.

## Status addendum (2026-12-12 session 5b — studio-redesign S5b SHIPPED: caption studio stage, lane B5)

- **S5b SHIPPED + merged (branch `studio-redesign-s5b` off `07dfbe5`, commits
  `74eb8a6` spec-first → `2614b82` feat → fixup):** the studio's captions
  stage is LIVE — `CaptionsStage.tsx`: preview-left (stage-local
  `VideoPreview` + `CaptionOverlay` over the clip's `final.mp4`, D-S5b-1;
  unrendered clip = honest placeholder, knobs stay editable) + glass
  panel-right Presets/Font/Effects `GlassTabs`. Preset drafts expand from
  the editor envelope's ADDITIVE `styles[].caption` field (D-S5b-2 —
  zero new endpoints); apply commits via the EXISTING caption mirror
  CARRYING ALL 20 KNOBS through the new shared `lib/captions.ts` (the R3
  carry helper extracted — ONE copy, drift-fenced vs `mutations.py`'s
  parse sets); re-render + explicit tier-2 burn proof ride the existing
  mirrors; no autosave.
- **CaptionOverlay clock fix (mid-lane discovery, latent R3 bug):** the
  rAF clock queried the `<video>` inside the overlay's OWN subtree, but
  the video is a SIBLING in `VideoPreview` — the clock never advanced.
  Fixed via the `parentElement` discipline (same class as S4b's
  TrackingBoundary catch). If a future overlay misbehaves, check its
  clock's video query FIRST.
- **Effects honesty (D-S5b-3, amended):** preview-only labels on
  primary/highlight/bold/outline/shadow/karaoke/safe_top/
  safe_zone_platform (per D-S5a-1); `safe_right` is NOT blanket
  preview-only — it IS consumed, conditionally, as the side-margin
  fallback when margin_l != margin_r (rerender.py M9e-J1); enabled/
  burn_in/hook_enabled are consumed by the rerender pipeline (m9-11).
- Evidence: 14 pins red-first (`tests/test_studio_s5b_2026_12_12.py`),
  baseline 1866/1 → suite **1880 passed / 1 skipped**, ruff + ban-guard +
  tsc + build clean, **CDP 20/20** on a seeded throwaway server. Review
  0 hard / 3 judgements / 1 justified deviation (Font tab = live
  inventory, not the card's stale "13 families").
- **NEXT: loop lane B6 = S6a ClipAnything backend** (investigate →
  evaluate → build; honest NO-GO gate). Prod viewing of S5b (and
  everything since O1) still needs `clipwebrestart` (user-managed).

## Status addendum (2026-12-13 session 13 — USER REVIEW; product-refinement card PLANNED, Phase F queued)

- The overnight loop FINISHED (13 sessions, 19:14→00:01 UTC): Phases A–D all
  done, `main` @ `60dcb28`, suite **1970/1**, integration review clean
  (pipeline core untouched, auth/path/traversal/LIVE-confirm verified, dist
  fresh). Prod is STILL pre-restart — `clipwebrestart` is user-owed and
  gates visibility of everything.
- The user's first hands-on review produced **Phase F** (card
  `docs/spec/cards/product-refinement-2026-12-13.md`): F1 Home de-dup
  (remove the absorbed "Needs you" jobs list; Home/Projects/Assets get
  pinned DISTINCT purposes over one data layer) → F2 project cards open the
  STUDIO directly → F3 glass-unify Outbox+Users → F4 GPU glass + VISIBLE
  process identity (pure cmdline→label, inline not hover-only) → F5
  candidates registry inside the studio (existing envelope `registry` field,
  zero new endpoints) → F6 discover stage GATED on the S6a eval verdict
  (user-supervised; the loop never runs the inference) → F7 manual crop
  fine-tuning (CSS geometry over existing tracking data; commit via the
  existing layout mirror) → F8 batch layout updates (two-phase) → F9
  reframe-intelligence investigation (S6a-shaped; ReframeAnything is
  proprietary — equivalent capabilities on our own stack, no cloning
  language). Roadmap records (no lanes): XML export, 4K/upsampling, Brand
  Kit, deep studio↔asset reuse.
- **NEXT: loop relaunch from F1.** Grammar pins (`tests/test_loop_tooling.py`)
  re-run green after the Phase F queue edits.

## Status addendum (2026-12-13 session 23 — manual-crop card PLANNED, Phase G queued)

- Phase F SHIPPED via the loop (F1–F6, F8, F9; F7 skipped honestly — the
  layout mirror has no geometry channel, `LayoutOverrides` = 3 knobs
  `extra="forbid"`). `main` @ `461e7a2`, suite **2048/1**.
- **USER DECISION: manual crop IN.** Card `docs/spec/cards/manual-crop-
  2026-12-13.md`, **Phase G lanes G1–G5**. Design insight: the crop geometry
  channel mostly EXISTS — `ClipPlan.crop_path: list[CropKey(t,x,y,w,h)]`,
  M6-generated from face tracks, consumed generically by render (face_track =
  sendcmd `crop.cmd`). Manual crop = additive M9-pattern `manual_crop`
  override (normalized-center windows, format-derived w/h, overlap = hard
  422, gaps fall back to AI) merged per-KEY into the existing path at
  resolution — face_track render needs ZERO filter changes; center_crop gains
  an explicit-window static variant. AUTO stays default (unset →
  byte-identical, pinned); manual wins where set; F9 improves the fallback.
  Lanes: G1 pure core → G2 resolution/dirty/rerender → G3 render
  consumption (CPU-fixture proof) → G4 mirror (`POST
  /api/ui/clips/{id}/manual-crop`, clear = back to AI) → G5 studio ReframeStage
  drag UI (CSS geometry over the proxy, zero inference, keyboard-accessible).
- **NEXT: loop relaunch from G1.** Prod still pre-restart (`clipwebrestart`
  user-owed).

## Status addendum (2026-12-15 session 34 — subject-track UR-4b SHIPPED: studio subject-pick UI)
- **subject-track UR-4b SHIPPED + MERGED** (session 34, branch
  `subject-track-ur4b-2026-12-15`, loop lane UR-4b, standing merge GO):
  ReframeStage mode toggle = MOUNT EXCLUSION (adjust-crop `ManualCropPanel`
  vs pick-subject `SubjectPickPanel`, exactly one mounted, default adjust;
  pick disabled with the install pointer when the clip has no candidates —
  prod inert by construction). NEW `SubjectPickPanel.tsx` (candidate strip
  + queue-palette chips + drag-snap pick over the native-aspect proxy +
  subject timeline strip w/ amber degraded spans + two-phase APPLY/RESET
  through the UR-4a selection mirrors + orphan-BLOCK note). ONE additive
  studio-region field `subject_segments` via NEW
  `rerender.resolve_subject_timeline` (compile + envelope share ONE build;
  effective axis; any failure → null). Additive `TrackingBoundary
  subjects?` overlay; pure `lib/subjectpick.ts` (ONE palette, amber
  reserved for degraded). 8 spec-first verdicts `83a8de4` → pins `51adbc1`
  → feat `8c19e59` + review fixes `2bf460d`; 20 pins; suite **2278/1**,
  ruff+ban-guard+tsc+build clean; review 0 hard / 2 judgements; **CDP
  19/19** on a seeded throwaway server (m9g tree + person/dog candidates +
  real proxy.mp4). Harness lesson (binding, in clipper-ui SKILL too):
  an ORPHANED chrome squatting a FIXED `--remote-debugging-port` serves
  the next CDP run a STALE page — randomize the port + kill
  `chrome-headless-shell` orphans between runs; `pkill -f` patterns must
  not match the invoking shell's own command line.
- **NEXT: UR-5 (ASD) + UR-6 (eval) are USER-GATED SKIPs — the
  subject-track loop queue is EXHAUSTED; the next `/next-lane` run prints
  LOOP-DONE.** Still user-supervised: `scripts/install_models.sh` (YOLO
  model — until then the pick UI is inert in prod), S6a eval, GPU NVENC
  proof of manual crop, `clipwebrestart`.

## Prior addendum (2026-12-15 session 33 — subject-track UR-4a SHIPPED: selection API + candidate persistence + producer wiring)
- **subject-track UR-4a SHIPPED + MERGED** (session 33, branch
  `subject-track-ur4a-2026-12-15`, loop lane UR-4a, standing merge GO):
  NEW `qc_edits.set_selection` (worker-lock validate-before-write;
  missing artifact / empty candidates / unknown id / prompt / bad cut =
  concrete verbatim 422s, nothing written; `selection=None` = clear;
  duration bound = effective-cut length) + `mutations.apply_selection`
  (ONE body-parse copy, `_SELECTION_FIELDS` derived from the model,
  int-strict `track_ids`, 404-before-422) + mirrors `POST`/`DELETE
  /api/ui/clips/{id}/selection` (Q6 rerender task `{"relayout": false,
  "cpu_render": false}`; `TaskAlreadyQueued` → 200 "already queued").
  NEW `"selection"` own dirty token (overrides.py; first-render clear;
  preview staleness). `rerender._compile_subject_path` compiles the crop
  path from the clip's OWN artifacts ONLY (candidates →
  `subjects.candidate_face_tracks` → `summarize` → `resolve_targets` →
  `compile_crop_law`; TIME shift by `cut_start − plan.start`; manual
  crop merges OVER; `SubjectFocus` persisted into layout.json `subject`
  + degraded-span warnings; unset = byte-identical; `SubjectError` →
  concrete `RerenderError`). Producer wiring: `run_layout(subject_detector=None)`
  auto-constructs from `cfg.subjects.model_path` FILE PRESENCE (warn-and-skip,
  model NEVER auto-downloaded — prod has no model ⇒ prod layout runs stay
  byte-identical), per-frame `unify_detections` → `associate_subjects` →
  `attach_candidates` + `write_candidate_thumbnails` (ONE cv2.VideoCapture
  for all candidates, MIDDLE-box representative frame, best-effort).
  Studio envelope: additive per-region `selection`/`candidates`/`subject`
  + thumbnail URLs only when the JPEG exists (zero new endpoints). 10
  spec-first verdicts `81d3c78` → feat `8f7b62a`; 37 red-first pins
  `tests/test_subjects_ur4a_2026_12_15.py` incl. <2 s (0.41 s) +
  zero-vision structural pins; suite **2258/1**, ruff+ban-guard clean;
  review 0 hard / 3 judgements. **AMENDMENT (card verdict 7):**
  "peak-conf" thumbnails → MIDDLE box (persisted CandidateTrack rows
  carry no per-box confidences). NO UI (UR-4b); prod inert until the
  user installs the YOLO model.
- **NEXT: UR-4b** (studio subject-pick UI — ReframeStage mode toggle +
  candidate strip + pinned chips + colored overlay + amber degraded
  spans; Web gates ban-guard/tsc/build + CDP; load clipper-ui SKILL).
  UR-5 (ASD) stays gated; prod still needs nothing restarted.

## Prior addendum (2026-12-15 session 32 — subject-track UR-3 SHIPPED: pure subject association + candidate writer)
- **subject-track UR-3 SHIPPED + MERGED** (session 32, branch
  `subject-track-ur3-2026-12-15`, loop lane UR-3, standing merge GO):
  NEW pure `tracking.associate_subjects(detections_by_frame, *,
  high_conf=0.5, iou_threshold=0.3, max_gap_frames=5) ->
  list[CandidateTrack]` — ByteTrack's IDEA in pure Python (D-UR-2):
  two-stage high/low-conf matching (low-conf NEVER creates a track),
  EMA constant-velocity prediction (`VEL_EMA_ALPHA=0.5`, shift capped at
  `PREDICT_MAX_SHIFT = BRIDGE_MAX_CENTROID_DIST`), class coherence
  (equal `class_label` required), 5-frame gap vs the face path's 3.
  The face `associate` stays BYTE-UNCHANGED (G2 regression bar).
  **Mid-lane amendment (card verdict 3):** acceptance gate =
  `IoU >= threshold` OR predicted-centroid distance `<= 0.30` — new
  tracks start vel=0 so IoU-only can never link their first motion
  frame; ranking `(-iou, dist, tid, det_idx)`. NEW
  `subjects.attach_candidates(artifact, candidates)` — pure writer,
  `model_copy`, input NEVER mutated, candidates sorted by track_id,
  `thumbnail=None` (honest; files/serving are UR-4a). NO producer
  wiring (UR-4a owns it) — prod unaffected. 17 red-first pins incl.
  crossing-ids trap, fast-motion, occlusion, leave-return, face-path
  differential (4-frame gap keeps subject track, splits face path),
  determinism, writer non-mutation + dump/validate round-trip.
  Suite **2221/1**, ruff+ban-guard clean; verdicts `a1cec40` → feat
  `6ed22ad`; review 0 hard / 2 judgements.
- ~~NEXT: UR-4a~~ SHIPPED session 33 (see addendum above).

## Prior addendum (2026-12-15 session 31 — subject-track UR-2 SHIPPED: universal YOLO ONNX detector adapter)
- **subject-track UR-2 SHIPPED + MERGED** (session 31, branch
  `subject-track-ur2-2026-12-14`, loop lane UR-2, standing merge GO):
  NEW pure `src/clipper/yolodetect.py` — official ultralytics
  `yolo11n.onnx` (sha256-pinned per D-UR-1; 10,930,182 bytes, `634279b4…`),
  numpy+only decode of the 1×84×8400 output, 640 centered letterbox +
  unmap, per-frame zero-is-valid, `unify_detections` face-wins-ties at
  IoU 0.3 (reuses `facedec.nms`). NEW `src/clipper/adapters/subjects.py`
  — `SubjectDetector` protocol, `YoloOnnxDetector` CPU-first default /
  `cuda:<i>` opt-in failing LOUD with the cuDNN/cuBLAS cause, lazy cached
  ORT session, per-detection frames INHERITED (never sought),
  `FixtureSubjectDetector` scripted per-frame for tests,
  `get_subject_detector(cfg, device=None, frames=…)` factory. `SubjectsConfig`
  (`subjects:` config block); `install_models.sh` YOLO section (checksum
  verified fresh AND already-present; YuNet untouched; no new Python
  packages). 27 red-first pins; real-model CPU smoke skipif-gated;
  suite 2204/1, ruff+ban-guard clean; manual smoke: real adapter
  `person` @ 0.891 on a TED frame. Verdicts `978eccb` → feat `14f468a`;
  review 0 hard. NO consumer wiring (UR-4a owns it) — prod unaffected.
- **NEXT: UR-3** (association upgrade: two-stage high/low-conf matching +
  gap tolerance in `tracking.py`, pure Python; fast-motion synthetic
  tests; persist-all-candidates writer per D-UR-7). UR-5 (ASD) stays
  gated; prod still needs nothing restarted.

## Prior addendum (2026-12-14 session 30 — subject-track UR-1 SHIPPED: contracts + pure core)
- **subject-track UR-1 SHIPPED + MERGED** (session 30, branch
  `subject-track-ur1-2026-12-14`, loop lane UR-1, standing merge GO):
  contract + pure core for the universal subject-reframe card
  (`docs/spec/cards/subject-track-2026-12-14.md`). NEW
  `src/clipper/models/subject_models.py` (Detection, DegradedSpan,
  SubjectFocus, SubjectPrompt, SubjectSelection, CandidateTrack,
  TargetSegment — all `extra="forbid"`, schema_version stays 1),
  re-exported from `clipper.models`; additive `ClipPlan.selection` +
  `ClipLayoutArtifact.subject`/`.candidates` (defaults None; pre-UR
  payloads pinned revalidating). NEW PURE `src/clipper/subjects.py`:
  `resolve_targets` (unset → AUTO; 1 id → follow; N ids → cut at
  clip-relative shot boundaries, queue-order present ids; unknown/
  duplicate id or any prompt → `SubjectError(ValueError)` — prompt
  message names UR-3, never silent) + `compile_crop_law` (REUSES
  `build_tracks(Layout.face_track)` per segment — byte-identity to the
  existing face_track build pinned key-for-key; hard-cut segment
  semantics; `LOSS_GAP_S = tracking.BRIDGE_MAX_GAP_S` → `drift_forward`
  spans; absent target → `no_detections` + M6f-J1 static centered
  window; auto degradation silent). `decide_layout` untouched. NO
  consumer yet — `ClipPlan.selection` is inert until UR-4a wiring, so
  every shipped behaviour is byte-identical by construction. 27
  red-first pins `tests/test_subjects_ur1_2026_12_14.py`; m9 ClipPlan
  field-set fence re-aimed; suite 2177/1, ruff+ban-guard clean.
- **NEXT: UR-2** (YOLO ONNX detector adapter — model install script +
  checksum pin per D-UR-1; download APPROVED; CPU-first, Fixture
  detectors in tests, GPU0 via `cuda_env.py` discipline; no new Python
  packages — ORT/opencv already installed). Prod unaffected (nothing
  to `clipwebrestart` for); S6a eval + GPU NVENC proof remain
  user-supervised.
: selection API + candidate persistence + producer wiring)
- **subject-track UR-4a SHIPPED + MERGED** (session 33, branch
  `subject-track-ur4a-2026-12-15`, loop lane UR-4a, standing merge GO):
  NEW `qc_edits.set_selection` (worker-lock validate-before-write;
  missing artifact / empty candidates / unknown id / prompt / bad cut =
  concrete verbatim 422s, nothing written; `selection=None` = clear;
  duration bound = effective-cut length) + `mutations.apply_selection`
  (ONE body-parse copy, `_SELECTION_FIELDS` derived from the model,
  int-strict `track_ids`, 404-before-422) + mirrors `POST`/`DELETE
  /api/ui/clips/{id}/selection` (Q6 rerender task `{"relayout": false,
  "cpu_render": false}`; `TaskAlreadyQueued` → 200 "already queued").
  NEW `"selection"` own dirty token (overrides.py; first-render clear;
  preview staleness). `rerender._compile_subject_path` compiles the crop
  path from the clip's OWN artifacts ONLY (candidates →
  `subjects.candidate_face_tracks` → `summarize` → `resolve_targets` →
  `compile_crop_law`; TIME shift by `cut_start − plan.start`; manual
  crop merges OVER; `SubjectFocus` persisted into layout.json `subject`
  + degraded-span warnings; unset = byte-identical; `SubjectError` →
  concrete `RerenderError`). Producer wiring: `run_layout(subject_detector=None)`
  auto-constructs from `cfg.subjects.model_path` FILE PRESENCE (warn-and-skip,
  model NEVER auto-downloaded — prod has no model ⇒ prod layout runs stay
  byte-identical), per-frame `unify_detections` → `associate_subjects` →
  `attach_candidates` + `write_candidate_thumbnails` (ONE cv2.VideoCapture
  for all candidates, MIDDLE-box representative frame, best-effort).
  Studio envelope: additive per-region `selection`/`candidates`/`subject`
  + thumbnail URLs only when the JPEG exists (zero new endpoints). 10
  spec-first verdicts `81d3c78` → feat `8f7b62a`; 37 red-first pins
  `tests/test_subjects_ur4a_2026_12_15.py` incl. <2 s (0.41 s) +
  zero-vision structural pins; suite **2258/1**, ruff+ban-guard clean;
  review 0 hard / 3 judgements. **AMENDMENT (card verdict 7):**
  "peak-conf" thumbnails → MIDDLE box (persisted CandidateTrack rows
  carry no per-box confidences). NO UI (UR-4b); prod inert until the
  user installs the YOLO model.
- **NEXT: UR-4b** (studio subject-pick UI — ReframeStage mode toggle +
  candidate strip + pinned chips + colored overlay + amber degraded
  spans; Web gates ban-guard/tsc/build + CDP; load clipper-ui SKILL).
  UR-5 (ASD) stays gated; prod still needs nothing restarted.

## Prior addendum (2026-12-15 session 32 — subject-track UR-3 SHIPPED: pure subject association + candidate writer)
- **subject-track UR-3 SHIPPED + MERGED** (session 32, branch
  `subject-track-ur3-2026-12-15`, loop lane UR-3, standing merge GO):
  NEW pure `tracking.associate_subjects(detections_by_frame, *,
  high_conf=0.5, iou_threshold=0.3, max_gap_frames=5) ->
  list[CandidateTrack]` — ByteTrack's IDEA in pure Python (D-UR-2):
  two-stage high/low-conf matching (low-conf NEVER creates a track),
  EMA constant-velocity prediction (`VEL_EMA_ALPHA=0.5`, shift capped at
  `PREDICT_MAX_SHIFT = BRIDGE_MAX_CENTROID_DIST`), class coherence
  (equal `class_label` required), 5-frame gap vs the face path's 3.
  The face `associate` stays BYTE-UNCHANGED (G2 regression bar).
  **Mid-lane amendment (card verdict 3):** acceptance gate =
  `IoU >= threshold` OR predicted-centroid distance `<= 0.30` — new
  tracks start vel=0 so IoU-only can never link their first motion
  frame; ranking `(-iou, dist, tid, det_idx)`. NEW
  `subjects.attach_candidates(artifact, candidates)` — pure writer,
  `model_copy`, input NEVER mutated, candidates sorted by track_id,
  `thumbnail=None` (honest; files/serving are UR-4a). NO producer
  wiring (UR-4a owns it) — prod unaffected. 17 red-first pins incl.
  crossing-ids trap, fast-motion, occlusion, leave-return, face-path
  differential (4-frame gap keeps subject track, splits face path),
  determinism, writer non-mutation + dump/validate round-trip.
  Suite **2221/1**, ruff+ban-guard clean; verdicts `a1cec40` → feat
  `6ed22ad`; review 0 hard / 2 judgements.
- ~~NEXT: UR-4a~~ SHIPPED session 33 (see addendum above).

## Prior addendum (2026-12-15 session 31 — subject-track UR-2 SHIPPED: universal YOLO ONNX detector adapter)
- **subject-track UR-2 SHIPPED + MERGED** (session 31, branch
  `subject-track-ur2-2026-12-14`, loop lane UR-2, standing merge GO):
  NEW pure `src/clipper/yolodetect.py` — official ultralytics
  `yolo11n.onnx` (sha256-pinned per D-UR-1; 10,930,182 bytes, `634279b4…`),
  numpy+only decode of the 1×84×8400 output, 640 centered letterbox +
  unmap, per-frame zero-is-valid, `unify_detections` face-wins-ties at
  IoU 0.3 (reuses `facedec.nms`). NEW `src/clipper/adapters/subjects.py`
  — `SubjectDetector` protocol, `YoloOnnxDetector` CPU-first default /
  `cuda:<i>` opt-in failing LOUD with the cuDNN/cuBLAS cause, lazy cached
  ORT session, per-detection frames INHERITED (never sought),
  `FixtureSubjectDetector` scripted per-frame for tests,
  `get_subject_detector(cfg, device=None, frames=…)` factory. `SubjectsConfig`
  (`subjects:` config block); `install_models.sh` YOLO section (checksum
  verified fresh AND already-present; YuNet untouched; no new Python
  packages). 27 red-first pins; real-model CPU smoke skipif-gated;
  suite 2204/1, ruff+ban-guard clean; manual smoke: real adapter
  `person` @ 0.891 on a TED frame. Verdicts `978eccb` → feat `14f468a`;
  review 0 hard. NO consumer wiring (UR-4a owns it) — prod unaffected.
- **NEXT: UR-3** (association upgrade: two-stage high/low-conf matching +
  gap tolerance in `tracking.py`, pure Python; fast-motion synthetic
  tests; persist-all-candidates writer per D-UR-7). UR-5 (ASD) stays
  gated; prod still needs nothing restarted.

## Prior addendum (2026-12-14 session 30 — subject-track UR-1 SHIPPED: contracts + pure core)
- **subject-track UR-1 SHIPPED + MERGED** (session 30, branch
  `subject-track-ur1-2026-12-14`, loop lane UR-1, standing merge GO):
  contract + pure core for the universal subject-reframe card
  (`docs/spec/cards/subject-track-2026-12-14.md`). NEW
  `src/clipper/models/subject_models.py` (Detection, DegradedSpan,
  SubjectFocus, SubjectPrompt, SubjectSelection, CandidateTrack,
  TargetSegment — all `extra="forbid"`, schema_version stays 1),
  re-exported from `clipper.models`; additive `ClipPlan.selection` +
  `ClipLayoutArtifact.subject`/`.candidates` (defaults None; pre-UR
  payloads pinned revalidating). NEW PURE `src/clipper/subjects.py`:
  `resolve_targets` (unset → AUTO; 1 id → follow; N ids → cut at
  clip-relative shot boundaries, queue-order present ids; unknown/
  duplicate id or any prompt → `SubjectError(ValueError)` — prompt
  message names UR-3, never silent) + `compile_crop_law` (REUSES
  `build_tracks(Layout.face_track)` per segment — byte-identity to the
  existing face_track build pinned key-for-key; hard-cut segment
  semantics; `LOSS_GAP_S = tracking.BRIDGE_MAX_GAP_S` → `drift_forward`
  spans; absent target → `no_detections` + M6f-J1 static centered
  window; auto degradation silent). `decide_layout` untouched. NO
  consumer yet — `ClipPlan.selection` is inert until UR-4a wiring, so
  every shipped behaviour is byte-identical by construction. 27
  red-first pins `tests/test_subjects_ur1_2026_12_14.py`; m9 ClipPlan
  field-set fence re-aimed; suite 2177/1, ruff+ban-guard clean.
- **NEXT: UR-2** (YOLO ONNX detector adapter — model install script +
  checksum pin per D-UR-1; download APPROVED; CPU-first, Fixture
  detectors in tests, GPU0 via `cuda_env.py` discipline; no new Python
  packages — ORT/opencv already installed). Prod unaffected (nothing
  to `clipwebrestart` for); S6a eval + GPU NVENC proof remain
  user-supervised.
