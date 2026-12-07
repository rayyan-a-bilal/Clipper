---
name: clipper-project
description: Project knowledge and operating rules for the clipper clipping pipeline at /home/rbilal/clipper. Use for any clipper task, milestone M0-M10, spec/docs work, stage scripts, or debugging this project.
---

# Clipper project skill

## When to use
Any task involving:
- the clipper repo (`/home/rbilal/clipper`)
- milestones M0–M10 or their sub-stages (e.g. M5a/M5b/M5C-0…M5C-2)
- docs/spec files, contracts, prompts
- transcription, analysis, candidates, LLM scoring, selection, cuts, metadata/ClipPlans, face/layout, render, QC, posting
- debugging tests or `scripts/*_job.py` stage runners

## Project paths — do not invent paths
The project root is **`/home/rbilal/clipper`**. (It is NOT `/home/clipper` — that path does not exist.)

- Project root: `/home/rbilal/clipper`
- Docs root: `/home/rbilal/clipper/docs`
- Milestone/spec docs: `/home/rbilal/clipper/docs/spec/*.md` (milestones.md, m2.md, m3.md, m4.md, m5.md, m5c_status.md, m6.md, m7.md, m8.md, llm.md, contracts.md, scoring_prompt.md, pipeline.md)
- Source: `/home/rbilal/clipper/src/clipper` (contracts in `models/`, I/O in `adapters/`, stages in `stages/`). Web (M9f+M9g): `src/clipper/web/` — FastAPI app factory (`app.py::create_app(cfg, assets_dir=None)`), GET routes (`routes.py`) + POST mutation routes (`mutations.py` under `worker_lock`), Jinja2 templates (`templates/`), vendored static assets (`static/htmx.min.js` v1.9.12 + `app.css` + `mutations.js`) — served only via `clipper web [--host H] [--port P]` (flags, NOT positional; default `127.0.0.1:8000`, tunnel access, no auth) — mutation service layer in `src/clipper/qc_edits.py` (batch preview/apply + m9-13 one-step undo `QcUndoSnapshot`). Posting web (M10d): `src/clipper/web/posts.py` (sibling lane to `mutations.py`) — `GET /posts` (outbox table) + `GET /clips/{id}/posting` (eligibility/payload preview/dry-run default + typed-clip_id LIVE confirm) + HTMX POSTs `POST /clips/{id}/post`, `POST /posts/{id}/retry`, `POST /posts/{id}/cancel` — all DELEGATE to `post_worker` (`enqueue`/`process_due`/`retry_post`/`cancel_post` on `data/run/post.lock`, NEVER `worker.lock`); dry-run is the DEFAULT; errors redacted via `posts.redact()` + M10b adapter layer; `PostWorkerError` → 409 (lock held, holder PID best-effort) / 404 / 422 via registered exception handler; success = `200 + HX-Redirect: /posts`, failure = `4xx + HX-Retarget: #flash`
- Stage runners: `/home/rbilal/clipper/scripts/`: `ingest_job.py`, `transcribe_job.py`, `analyze_job.py`, `candidates_job.py`, `score_job.py [--mock]`, `select_job.py [--no-llm|--mock]`, `layout_job.py [--clip --layout --score-threshold --cpu-faces]`, `render_job.py [--clip --cpu-render]`; MANUAL (GPU0 free + PI stopped): `bench_m6.py`, `bench_m7.py`, `faces_preflight.py`, `render_preflight.py`, `llm_preflight.py`; installers (manual, never in tests): `install_models.sh`, `install_fonts.sh`. `scripts/cuda_env.sh` MAY still be sourced before `layout_job.py` (still works) — but it is NO LONGER REQUIRED: the GPU face detector applies the same env IN-PROCESS via `src/clipper/cuda_env.py` (2026-12-06 dashboard fix; see Environment gotchas).
- Tests: `/home/rbilal/clipper/tests`
- DB: `data/clipper.db` (SQLite WAL); job artifacts under `data/jobs/<job_id>/`
- Venv: `/home/rbilal/clipper/.venv`
- Rules + progress (authoritative for "what is done now"): `/home/rbilal/clipper/AGENTS.md`

`config.py` uses a `CLIPPER_` env prefix and reads `.env`; `paths.data_dir` is a **CWD-relative** `./data`. Always `cd /home/rbilal/clipper` before running anything. Never use `~/clipper` (wrong).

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
- M7: GPU render (NVDEC/NVENC), captions, hook overlay. COMPLETE (M7a–M7f) + M7g/M7h caption fixes. Residual: pasted bench_proof from `bench_m7.py`.
- M8: worker orchestration, one job at a time. **M8a DONE** (spec `docs/spec/m8.md`: 9 coarse stages in `worker_plan.STAGE_PLAN` — prep→transcribe→analyze→candidates→scoring→selection→clip_plans→layout→render; coarse skip only when all required fine stages are done + artifacts exist + `schema_version==1`; job states `queued→running→awaiting_qc` (≥1 clip) / `done` (zero clips, valid) / `failed`; retry ONLY via explicit `--retry` = `db.reset_failed_stages`; per-job `report.json` = `JobReport` schema_version=1 + `job_reports` table (migration v3); contracts in `models/worker_artifacts.py`; pure `worker_plan.py`; additive `db.py` helpers; M8 never touches Ollama 11434, LLM stages reuse `managed_ollama`). **M8b DONE** (`worker.py`: `StageRunner`/`FakeStageRunner`, `worker_lock` on `data/run/worker.lock`, `run_job` (skip/done/failed + `report.json` file + clean `WorkerError`), `run_next` once/loop; CLI `run JOB_ID [--retry]` / `run --next [--loop] [--poll S]` / `status JOB_ID` / `ls [--state]` / `report JOB_ID`; tests inject fakes into the `clipper.cli._stage_runners` hook). **M8c DONE** (`worker_stages.py`: one `CoarseRunner` per coarse stage wrapping EXACTLY ONE existing M1–M7 stage function with its adapters — no reimplementation; `STAGE_RUNNERS` keyed by the exact `STAGE_PLAN` names; `clipper.cli._stage_runners` now returns the REAL map; LLM routing per spec: `scoring` always under ONE `managed_ollama` (torn down on success AND failure), `clip_plans` only when ≥1 selected (zero selected → `client=None` + runtime never entered; managed `LLMError` → warn + `client=None`, job never fails), `selection`/`layout`/`render` NEVER enter it; `manage_runtime=false` untouched — main Ollama 11434 never modified; runners never self-lock/spawn/subprocess — the M8b loop is the only gate). **M8 COMPLETE (M8a+M8b+M8c) — `clipper run JOB_ID` drives the real M1–M7 pipeline.** No watch folder, no systemd until the card says so.
- M9: QC **dashboard** hosted on the Linux server (FastAPI/Jinja2/HTMX per config/docs) — the user operates the pipeline from a browser: toggles for face tracking, captions on/off, placement/margins, thresholds, explicit layout choice.
- M10: posting outbox — DESIGN DECISIONS RECORDED 2026-12-03 in `docs/spec/m10.md` (m10-1…m9 + m10-10 + m10-11). **SHIPPED M10a (contracts + posts migration v4 + pure `posting.py`), M10b (`adapters/post.py` YouTube/Manual/TikTok/Instagram + `adapters/credentials.py`), M10c (`post_worker.py` enqueue/process_due/run_loop/retry/cancel on `data/run/post.lock` — NEVER `worker.lock`; CLI `post`/`posts`/`post-retry`/`post-cancel`/`post-run`; m10-11 `scheduled` state + `--at`), M10d (posting web surface `src/clipper/web/posts.py`: `GET /posts` outbox table + `GET /clips/{id}/posting` eligibility/payload-preview/dry-run-default + typed-clip_id LIVE confirm + HTMX POSTs post/retry/cancel delegating to `post_worker`; 409-with-holder-PID on `post.lock` contention; redacted errors; suite 1121 passed, ruff clean, committed 2026-12-03 on `m10d-posting-ui`).** M10 core lane (m10-1…m10-11) COMPLETE through M10d. REMAINING: M10x (platform-specific adapters — own cards).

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
- **M0–M8 COMPLETE** (M7 incl. M6f `face_follow`, M6g track bridging, M7g `Dialogue:` case fix, M7h karaoke double-copy fix; M8a contracts/plan/DB helpers; M8b worker loop + CLI; M8c real M1–M7 stage wiring via `worker_stages.py`) — **977 CPU tests green, `pytest -m "not gpu"` → 977 passed + 1 GPU oracle deselected (suite wall ~15s on this host), ruff clean**. Full history: `AGENTS.md` tail.
- **M9 DESIGN DECISIONS RECORDED 2026-12-01** (authoritative: `docs/spec/m9.md` `## Decisions` — m9-1 … m9-11; contract mirror in `docs/spec/contracts.md`) — typed per-clip `caption_overrides`/`layout_overrides`, manual trims (hard 15–75s), fc-scan font family inventory, force-select without LLM, rerender dirty-set + `final.v<N>.mp4` history (retain 3), metadata regen via M5c path, stack **FastAPI+Jinja2+HTMX in `src/clipper/web/` (new deps approved: fastapi/uvicorn/jinja2 — INSTALLED in `.venv` + `pyproject.toml` since M9f; HTMX is a VENDORED static asset `static/htmx.min.js`, not a pip package)**, 4-layer provenance resolver, two-tier preview, platform safe zones + burn-in modes. **SHIPPED COMPLETE through M9g (2026-12-03 — detail in AGENTS.md/specs):** M9a contracts/assets, M9b pure resolvers (`src/clipper/overrides.py`), M9c asset I/O + `job_overrides` persistence + `build_font_inventory` + installer wiring, M9d QC actions (`src/clipper/qc_actions.py` + `src/clipper/adapters/qc.py`; CLI `approve`/`reject`/`export JOB`/`force-select CAND [--reason]`, NO LLM/render, immutable artifacts, one worker lock per mutation), **M9e rerender + preview (`src/clipper/rerender.py`: `rerender_clip` dirty-set matrix (caption-only reuses mezzanine/audio; trim re-renders media; `--relayout` re-runs `run_layout(clip_id=...)`) + `final.v<N>.mp4` history (retain 3) + `final.mp4` copy + `plan_snapshot` before-state (m9-12) + `preview_frame` (m9-10 Tier 2 via additive `RenderAdapter.preview`); CLI `clipper rerender CLIP [--relayout] [--cpu-render]` / `clipper preview CLIP --at T`; m9-12 additive `RenderVersion.plan_snapshot: ClipPlan|None` (models + `model_rebuild` in `clipper.models`)), **M9f web stack READ-ONLY (m9-7) — `src/clipper/web/`: `create_app` FastAPI factory + GET-only pages (jobs / job detail / clip detail / candidate registry) + read-only `/api/fonts`, `/api/styles` + Range-capable `/media/{path}` under the data dir (`safe_join` rejects raw + `%2e%2e` traversal; Starlette `FileResponse` → 206 for `<video>` seek) + `clipper web [--host] [--port]` CLI (default `127.0.0.1:8000`; NO auth in v1 — ssh-tunnel-only: `ssh -L 8000:127.0.0.1:8000 rbilal@rai-server` → `http://localhost:8000`; NO upload endpoint); assets via the M9c loaders with an injectable `assets_dir` (tests use a fixture tree); per-request DB connections so WAL readers never block the CLI writer; 977 passed (not gpu), ruff clean; M9f-POSTCHECK 2026-11-28: live boot on real job `7d187d98…` (2 clips) verified — all GET pages 200 with real clip/candidate/provenance data, media 206 + byte-exact seek, traversal 404, zero-state preserved (977 passed, ruff clean)** + **M9g MUTATION PASS (m9-7 deferred half; m9-6 metadata regen shipped in M9g as well) — `src/clipper/qc_edits.py` service (set_caption_overrides / set_layout_overrides / set_style / set_manual_cut (validate-before-write, 15–75s `effective_cut` bounds), regenerate_metadata (m9-6 batch=1, deterministic fallback, job never fails), batch_preview (phase 1, zero writes) / batch_apply (phase 2, m9-13 snapshot FIRST) / undo_qc (one-step `QcUndoSnapshot`); every mutation under the EXISTING `worker.worker_lock` (contended → `WorkerError` → route 409); `src/clipper/web/mutations.py` POST routes + error→HTTP (WorkerError→409, not-found→404, conflict→409, validation/rerender→422 verbatim; 200+`HX-Redirect` on success, 4xx+`HX-Retarget: #flash` on failure; M9f GET routes UNTOUCHED) + `static/mutations.js` (20 caption knobs + 3 layout knobs + style/font/platform pickers, empty=inherit; batch panel; Tier-1 CSS caption preview; sentence click-select; keyboard shortcuts) + additive model `QcUndoSnapshot` + dep `python-multipart` (Starlette form parsing). 25 new tests; SUITE 1002→1003 passed (not gpu, post-review), ruff clean at tip (see AGENTS.md 2026-12-03 review entry: fixed unescaped-JSON `data-plan`/`data-resolved` attribute that would break on apostrophes in LLM metadata, malformed `</section`, BGR-in-CSS typo in `assToCss`, ruff I001 at tip, Pydantic 2.11 deprecation). M8c is committed on branch `m8c-real-wiring` (parents: M8b `757e3b6` + decisions doc `a8ea706`). Branch precedent: work commits land on long-lived feature tips then surface in `main` — when a card says "branch from main", branch from the actual latest tip and flag it. **M10 (SHIPPED M10a+M10b+M10c+M10d — see the M10 status line above): `docs/spec/m10.md` m10-1…m9 + m10-10 + m10-11 — M10a contracts/posts-table/pure-logic, M10b adapters+credentials, M10c worker+CLI, M10d posting web surface (`src/clipper/web/posts.py`); M10x (platform adapters) REMAINS — own cards.**
- KNOWN pre-existing quirk (M0 code) — **FIXED 2026-11-27** (card `docs/spec/cards/m0-db-init-timeout.md`): fresh `Database(cfg)` init cost ~10s/build on this host (`init_db` held the WAL lock while `set_schema_version` committed from a second connection; both version writes hit the 5s sqlite busy timeout, swallowed by `except: pass`; version row never recorded). Migrations are now recorded on `init_db`'s own connection — fresh init ≈0.02s, version 3 recorded first pass. The `test_faces.py` `sys.modules` landmine (M5 test) was **FIXED the same day** (card `docs/spec/cards/m5-faces-import-hygiene-test.md` — see Environment gotchas).

- **M11 COMPLETE (2026-12-07, branch `m11-url-sources`, spec `docs/spec/m11.md` m11-1…m11-10)** — URL→file→job lane. Dep **`yt-dlp`** (m11-1 USER-APPROVED) lazy-imported by `src/clipper/adapters/download.py` (`YtDlpDownloader` — single video only, ≤ `sources.max_height` (default 1080), merge→mp4, playlists refused; `FixtureDownloader` for tests; typed `SourceError`/`SourceDownloadError`). Service `src/clipper/sources.py`: `validate_source_url` (`SourceValidationError`, http(s)-only) → under `worker.worker_lock` (contended → `WorkerError`) → download to `cfg.sources.dir` (`SourcesConfig`: dir + max_height; default `data/sources/`) → **reuse `stages.ingest.run_ingest` unchanged** (`DownloadedSource` contract, `models/m11_models.py`). Web `src/clipper/web/sources.py`: `POST /jobs/new` (url/client/niche) same HTMX contract as M9g/M10d (200+`HX-Retarget`-free `HX-Redirect: /jobs/<id>` on success; SourceError/StageError→422; WorkerError→409 — redacted flash) + jobs-page panel (Runway-classes-only, URL field full-width). CLI `clipper download --url --client --niche`. 16 new CPU-only tests (`tests/test_m11_sources.py` — all via `FixtureDownloader`/`FixtureMediaAdapter`, zero real network); suite **1137 passed** (not-gpu subset of the 1138; the one failure is the PRE-EXISTING `test_faces.py` GPU-oracle env issue — onnxruntime-gpu on this GPU-less host, faces untouched by M11), ruff clean. Live-verified 2026-12-07: real `clipper download` of a 19-second YouTube video → 465 KB mp4 in `data/sources/`, job `queued` with all 4 ingest sub-stages `completed`, dashboard panel + job card rendered, 422 flash redacted. Execution stays CLI (`clipper run <job>` — m11-7). **SUPERSEDED by M12** — the dashboard CAN now run the pipeline too (user chose this; `clipper run` remains the CLI entry and both share the same `worker.run_job` path).  NOTE: yt-dlp warns without a JS runtime (deno) — formats may be incomplete on some sites; install `deno` if a download fails extraction.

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
