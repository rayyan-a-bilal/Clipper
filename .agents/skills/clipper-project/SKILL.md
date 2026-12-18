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

## Status
Current snapshot lives in **"## Status — current"** at the bottom of this file (edit-in-place —
never append session blocks here). Milestone detail: `docs/spec/milestones.md` + `docs/spec/m*.md`;
full session history: `AGENTS.md` (dated entries — the canonical log).
## Layouts and tracking (M6f/M6g — do not regress)
- Layout precedence: `facecam > split_screen > face_track (≥0.6 persistence) > face_follow > center_crop` (`layouts.decide_layout`).
- `face_follow` (M6f): the face-stabilized zoom — same dynamic sendcmd+`crop` mezzanine path as `face_track` (`DYNAMIC_CROP_LAYOUTS` shares both), milder pan law `FOLLOW_EMA_TAU_S=0.5` / `FOLLOW_DEAD_ZONE=0.10` / `FOLLOW_MAX_PAN_FRAC_PER_S=0.40` (face_track keeps M6d: 0.8/0.20/0.30). Faceless `face_follow` → STATIC centered window, never raises. Knobs: `faces.face_follow_enabled` (default true), `faces.follow_persistence_min` (default 0.3) — both config + per-run, dashboard-ready.
- **Detection bar is global 0.6; per-run override is `scripts/layout_job.py --score-threshold`** (applied to `cfg.faces` before `get_face_detector`). The TED review footage needs `--score-threshold 0.5` (YuNet best score/frame ~0.50 there).
- **CF-6 (2026-12-18) — GPU detection failure degrades LOUDLY to CPU in jobs; it never kills the job** (`docs/spec/m6.md` §M6i). New `GpuFaceDetectionError(FaceDetectorError)` in `adapters/faces.py` = the fallback-eligible class (ORT import / CUDA EP missing / session construction / ANY `session.run` failure incl. cuDNN `CUDNN_BACKEND_API_FAILED`); missing model files stay plain `FaceDetectorError` = fail-loud. `get_face_detector_resilient(cfg)` (GPU → loud WARNING → CPU YuNet) is wired into the TWO job paths only (`worker_stages._layout`, `rerender._run_layout_for_clip` — the latter builds from the SHADOW cfg so the resolved threshold reaches the detector); CLI `scripts/layout_job.py` keeps the fail-loud factory. `stages/layout.py` also guards per-clip (`_fallback_cpu_detector` seam; both dead → `StageError` naming both) and records `detector` + additive `gpu_fallback` on `ClipLayoutArtifact` (schema_version stays 1). Studio rows + editor envelope carry the honesty trio `face_track_count` / `gpu_fallback` / `detector`; ReframeStage renders the zero-track / CPU-fallback notes. Live proof (re-run of the `8ee5` cuDNN death) is OWED — BLOCKED.md GPU-window item (D-CF-6-4).
- Tracking flow: `associate(greedy-IoU, max_gap_frames=3)` → **`bridge_tracks` (M6g: merges segments with gap ≤ 1.0s and centroid dist ≤ 0.30 — spotty-but-real detections become one track, so `face_track` ≥ 0.6 fires where only `face_follow` did)** → `summarize` (fills `dominant_persistence`) → `build_tracks`.
- Diagnosing a bad crop/track: first read the per-clip `layout.json` (`layout`, `layout_source`, `face_track_count`, tracks), then probe raw detector scores on the actual `vision.mp4` frames, before touching any threshold.

## Pending manual GPU verifications (user-supervised only)
All GPU proofs need a GPU-free window with strata STOPPED (strata serves the agent — the agent
cannot stop it). Commands + conditions: `docs/OPS-RUNBOOK.md` §10 + `BLOCKED.md`.
**NOTE:** old job IDs in those docs (TED `dc8a9a98…`, `7d187d98…`, …) predate the data-root
reset and are DEAD — run benches/evals against a fresh job (see Status — current).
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
- **Ban-guard pin law (SP-4, 2026-12-17):** a lane that ships UI adds its real-dist ban-guard pin as a THIN call to `tests/webdist.py::assert_dist_ban_clean()` — NEVER copy-paste the `check_dist(...) == []` body (34 drifted copies were merged into this one source in SP-4; census `docs/spec/test-triage-2026-12-16.md`).
- SQLite WAL, stdlib sqlite3, no ORM. One job at a time in v1.
- `Zero clips/candidates is a valid success` at every stage.
- No new dependencies without explicit approval. No sudo, no systemd changes, no model downloads in tests.
- Do not delete user work or revert commits without asking.

## M5 rules (do not drift)
- LLM proposes, code decides. Axes 0–10: hook, payoff, self_contained, emotion, clarity.
- `weighted = 0.30*hook + 0.25*payoff + 0.20*self_contained + 0.15*emotion + 0.10*clarity` (single source: `scoring.weighted_score`)
- Gate (from `cfg.clips.gate.*`): weighted ≥ 7.2, hook ≥ 6, self_contained ≥ 7.
- Target 3, max 5 (`cfg.clips.target_count`/`max_count`). Dedupe temporal IoU > 0.30; backfill from next eligible.
- Cut order (module constants in `cuts.py`): clamp suggested ±8s (`SUGGEST_SLACK`) → sentence snap (1.0) → word padding (−0.120/+0.250) → silence snap (≤0.300) → shot snap (≤0.400) → validate LAST (CF-1 2026-12-18: `start < end` + full-sentence only — the 15–75 s fence is DEAD, `MIN/MAX_CLIP_S` are GENERATION POLICY for quick_split/candidates only; `CutError` carries a specific reason).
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
## Anti-bloat rule (user directive 2026-12-16 — BINDS every session's docs sync)
- `AGENTS.md` + `docs/spec/cards/*.md` GROW (append-only history). Everything else is
  **EDIT-IN-PLACE state**: `AGENTS.override.md` §Current status, this file's §Status — current,
  `clipper-ui/SKILL.md`. NEVER append dated session blocks to the override or the skills —
  that is how they reached 130–320 KB and the docs refactor of 2026-12-16.
- Per-session detail goes in EXACTLY one place: the AGENTS.md dated entry. The override carries
  ≤15 lines of current state; a skill line changes when a durable fact changes.

## Status — current (EDIT IN PLACE — snapshot, not a log; last updated 2026-12-18, session 71)
- **Loop state:** PHASE CF COMPLETE — clip-flow card COMPLETE (CF-1 fence removal, CF-2
  transcript-only run, CF-3 tracking-gated subject pick, CF-4 ONE-player reframe, CF-5 page
  consolidation — ClipEditorPage deleted behind the `ClipRedirect` shim, CF-6 detection
  reliability all shipped 2026-12-18, sessions 66–71). **Autonomous lane queue is EMPTY** —
  next work is a user decision (new card wave or the BLOCKED queue).
- **Suite baseline:** 2796 passed / 1 skipped; ruff clean. `main` ==
  `origin/main`.
- **Prod:** systemd `clipper-web.service` on 127.0.0.1:8000, auth ON (loopback curl → 303 is
  expected). Everything shipped since ~session 3u (incl. all of CF) is invisible until the user
  runs `clipwebrestart`.
- **DATA ROOT RESET (discovered 2026-12-16):** `/mnt/rai-storage/clips` was wiped/rebuilt — every
  job ID in older docs is dead. Bench/eval/manual-crop proofs need a fresh run first.
- **User-supervised pending:** `clipwebrestart` · CF-6 live proof (re-run of job `8ee5…` —
  D-CF-6-4, GPU window) · M6/M7 bench + manual-crop NVENC + S6a eval
  (GPU-free window; S6a also needs ≥12 GB free VRAM — currently nowhere near) · UR-6 worksheet ·
  MQ Tier B prompt eval · TikTok dev app + Instagram R2/Meta credentials · UR-5 needs user OK for
  `pip install torch`.

## Verification harness law (recurred many times — do not re-derive)
- **Shipped UI gets a real-browser (CDP) check** on a throwaway server + fresh seed + `/tmp`
  data copy — TestClient alone has missed shipped bugs repeatedly. Headless shell:
  `~/.cache/ms-playwright/chromium_headless_shell-*/chrome-headless-shell-linux64/…` + node CDP
  (zero new deps). Randomize the CDP port; orphaned chrome pollutes the next run.
- CDP drag law (CF-1 2026-12-18): scroll target into view BEFORE trusted `Input.dispatchMouseEvent`
  drags (below-the-fold tracks swallow un-scrolled rect coords); NEVER use synthetic `PointerEvent`
  dispatch for element pointer handlers — the app's `setPointerCapture` throws NotFoundError and
  kills the React handler. Belt-and-braces (CF-2): set a TALL viewport
  (`Emulation.setDeviceMetricsOverride`) before dragging.
- CDP probe laws, round 2 (CF-2 2026-12-18): `Runtime.evaluate` WITHOUT `returnByValue: true`
  returns `undefined` for OBJECTS — object probes silently lie (primitives are fine); a seeded
  job with NO `probe.json` has `duration_s=0` → the studio manual toggle (and the transcript-run
  button's home) never renders — seed a minimal probe.json. To prove a click's WIRED POST without
  running the pipeline, HOLD the worker+job flocks from the seed (the real worker then fails at
  the lock) — the request still rides the real route and the real message copy.
- Throwaway servers MUST run from a CWD with a local `config.yaml` — yaml init-kwargs BEAT env
  vars (prod storage paths leak otherwise). Kill by the server's OWN pid from `ss -ltnp`;
  `pkill -f` self-matches the wrapper shell.
- Seed laws: DB clips-row twins before mutation mirrors; commit per iteration (WAL lock +
  `create_job` silently returns False); seed AFTER `create_app` (startup reconcile); a `running`
  seed needs a HELD per-job flock `<data>/run/jobs/<id>.lock` (mkdir `run/` first) or startup
  `reconcile_orphaned_runs` flips it to `failed`; task-count asserts use DELTAS; toast probes use
  POSITIVE-count regexes (the dock keeps old toasts).
- Probe laws: innerText reflects CSS uppercase (probe lowercase); `querySelector("video")` grabs
  the T3 ambient (probe `video[controls]`); trim handles carry value in `aria-label`; multi-line
  JSX defeats `<button[^>]*` regex pins (scan per-button chunks).
- No `sqlite3` CLI on this box — query via `.venv/bin/python -c "import sqlite3…"`.
- Python is `.venv/bin/python` (no bare `python` on PATH). Ban-guard: keep spec jargon ("mp4",
  "shadow", …) OUT of tsx comments — the scanner reads comments.
- CDP probe laws, round 3 (CF-3 2026-12-18): multi-word `data-role` token lists
  (`"subject-pick-panel subject-pick-empty"`) need `[data-role~=…]` — exact-attribute
  selectors silently miss them; a CDP check that MUTATES is stateful against its seed (a
  second run's "pin" click flips to "unpin" on the persisted selection) — reseed fresh per
  run. Flock-law correction: the CF-2 "hold the flocks" trick applies to run-spawning
  mirrors ONLY — the `/selection` mirror's service half (`qc_edits.set_selection`) takes
  `worker.worker_lock` for its full duration, so a held flock 423s the very POST under
  test; run WITHOUT flocks and let enqueued rerender tasks fail/quarantine in the throwaway
  `/tmp` root. `pgrep -f`/`pkill -f` self-match the wrapper shell — use a bracketed pattern
  (`898[1]`) or the server's own pid.
- CF-4 law (2026-12-18): the reframe flow is ONE-PLAYER — StudioPage's workspace `VideoPreview`
  is the only interactive `<video>`; the stage/panel players + the CSS crop-preview figure are
  DEAD; editors portal into `div[data-role="player-editor-host"]` (detail: clipper-ui SKILL
  §Studio stages). Census law: count INTERACTIVE videos (exclude `[data-role="studio-ambient"]`).
- CF-5 law (2026-12-18): there is ONE editor per clip and it lives in the studio —
  `pages/ClipEditorPage.tsx` is DELETED; `#/clip/<id>` is an honest redirect shim
  (`components/ClipRedirect.tsx`: `/editor` envelope → frozen `studionav.clipDestination`
  law → `#/job/<id>/studio/<dest>/clip/<id>`; unknown clip → error notice + `#/projects`;
  `/posting` suffix never reaches it). Trim = `components/TrimTrack.tsx` (M15 law) in
  ReframeStage over `/trim`; coarse framing knobs = a collapsed disclosure in ReframeStage
  over `/layout` CARRYING current font + hidden `safe_zone_platform` (merge law). JobDetail
  is MANAGEMENT ONLY. New dead links must never point at `#/clip/<id>` except the shim's
  own consumers (HomePage strip) — SP-11 census + CF-5 pins fence it.
  Baseline note: a fresh checkout can ship dist ~1 ms "stale" (mtime artifact) — the fix is a
  rebuild only, never a pin edit.
