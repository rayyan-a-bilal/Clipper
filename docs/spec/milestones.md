# Milestone Specifications

## M0 - Scaffold & CLI (Complete)
- Project scaffolding with all directory structure
- Basic config system using pydantic-settings
- SQLite DB with basic migrations
- Core data models (contracts)
- CLI with doctor command only
- Device detection and locking
- Testing framework setup

## M1 - Input processing pipeline (Complete)
- File watching/processing
- Proxy video generation
- Audio extraction 
- Metadata extraction
- Job state management

M1 re-verification (2026-11-18, first real-video run):
The 4 latent bugs below all surfaced only when running a real video (test_media/source.mp4) and are now fixed:
- `FFmpegMediaAdapter.probe()` never passed `-i <path>` to ffprobe, so the probe stage always crashed; fixed
- `FFmpegMediaAdapter.make_proxy()` passed `scale=...` filters as top-level CLI options; now a proper `-vf "scale=960:540:force_original_aspect_ratio=decrease,scale=trunc(iw/2)*2:trunc(ih/2)*2"` chain
- `cli.py ingest` caught its own `typer.Exit(0)` with `except Exception` (printed `Error: 0`, exited 1); added `except typer.Exit: raise`
- Failed jobs could never be retried: the failed branch never reset stages, and the `INSERT OR IGNORE` / `rowcount == 0` early-return bailed before any stage ran. Now a `failed` job reuses its job_id, clears its stages, resets state to `queued`, re-runs (CLI prints "Retrying failed job")
- Verified end-to-end on a real 80.8s 1280x720 AV1/opus video: ingest/probe/proxy/audio stages all `completed`

## M2a - Transcript Foundations (Complete)
- CPU-only transcript contracts (WordsArtifact, SentencesArtifact)
- Deterministic sentence building logic with punctuation/gap/sentence duration rules
- Fixture ASR adapter for testing without GPU or model downloads
- Stage names: transcribe and sentences

## M2b - Real ASR Adapter and Transcription Stages (Complete)
- FasterWhisperASR adapter with lazy loading from config  
- get_adapter() factory function
- Stage implementation: transcribe and sentences
- Manual transcription script (scripts/transcribe_job.py)
- Stage skips completed work based on DB state

M2 progress notes:
- Sentence builder (`src/clipper/sentences.py`) fixed: gap splits (>0.6s) now close the sentence before the word after the gap; punctuation and gap checks are independent; word_idx tracking corrected
- tests/test_sentences.py: 6/6 passing, CPU-only

M2 verification on real audio (2026-11-18) — COMPLETE:
- Fixed `stages/transcribe.py` (nonexistent `DB` import, `DB(conn)`, CWD-based paths, wrong stage failure marking) and `scripts/transcribe_job.py` (same API bugs + wrong db path)
- Added `device` / `compute_type` to `ASRConfig`; `clipper.models` now re-exports `WordsArtifact` / `SentencesArtifact`
- GPU0–2 all occupied by an Ollama LLM (user instruction: do not test on GPUs) → defaults set to `device="cpu"`, `compute_type="int8"` (recover `cuda:0` / `float16` via config/env when GPU0 frees up)
- ctranslate2 4.9 / faster-whisper 1.2.1 fixes in `FasterWhisperASR`: pass `cpu_threads` (intra_threads=0 rejected) and an int `device_index` (None rejected on CPU)
- `large-v3-turbo` downloaded to HF cache (user-approved)
- Transcribed job `72e7bb26e760466ea2ca31cc0d1ac021` (test_media/source.mp4, 80.8s): 152 words / 22 sentences, ~1 min CPU runtime
- Artifact validation passed: schema v1 exact field sets, monotonic positive-duration words, all inter-word gaps >0.6s correspond to splits, all sentences ≤12.0s, contiguous word_idx tiling of [0, 151], sentence boundaries match word start/end
- Re-run is idempotent (skips completed transcribe stage, 0.2s), all 6 stages `completed`, job `queued`

## Current Status (2026-11-18)
- M0, M1: complete and verified end-to-end on real media
- M2: complete and verified — first real faster-whisper transcription done and validated (26 CPU tests green, touched files ruff-clean)
- M3a: complete — analysis foundations (contracts, pure logic, fixture adapters; 47 CPU tests green, ruff clean) per `docs/spec/m3.md`

Next: M3b (PySceneDetect, opencv-python-headless only) per your instructions.
Known minor gaps: `clipper run` CLI command is still a stub (use `python scripts/transcribe_job.py <job-id>`)

## M3b - Shot/Silence/Energy Analysis Stage (Complete)
- `PySceneDetectAdapter` (`adapters/scenes.py`): lazy `scenedetect`/`cv2` imports, `detect()` + `ContentDetector(threshold=27.0)`, contiguous clamped shots over `[0, duration]`, `SceneError`, `get_scene_adapter()` factory (monkeypatchable)
- `stages/analyze.py`: `run_analysis(job_id, cfg, conn, media, scenes)` — shots → silence → energy; skip only when stage state=`done` + artifact exists + `schema_version==1`; job `queued→running→queued`, failure marks stage `failed` + job `failed` and raises clean `StageError`; energy reads WAV via stdlib `wave` (validates 16kHz mono pcm_s16le) + `rms_windows`
- `scripts/analyze_job.py`: mirror of `transcribe_job.py`; prints job/shots/silence/energy counts + artifact paths; exit 0/1
- 11 new tests (`tests/test_analysis_stage.py`) incl. guarded real integration test; `tests/fixtures/sample.mp4` regenerated (6s two-segment tone fixture, prior file was corrupt)
- Dependencies: `scenedetect` + `opencv-python-headless` (install scenedetect with `--no-deps`; opencv-python NEVER; `pip check` false-positive expected)
- Acceptance: 58 CPU tests green (`pytest -m "not gpu"`), `ruff check .` clean
- Verified on real media (job `72e7bb...`): 12 shots / 22 silence regions / 162 energy windows, re-run idempotent
- Scope: no faces/layouts/candidates/worker/web (M4/M6), M4 not started

## Current Status (updated for M3b)
- M0, M1, M2: complete and verified end-to-end on real media
- M3a: complete — analysis foundations (contracts, pure logic, fixture adapters)
- M3b: complete — real detectors wired, analysis stage + script, verified on fixture and real video; **M3 done**
- M4a: complete — candidate-generation foundations (see below)

Next: M4b (candidates pipeline stage + run script) per instructions; M5 (LLM scoring) after that.

(Prior note about pre-existing E501s in db.py / sentences.py / tests/test_doctor.py: cleared as part of M3a — `ruff check .` is now fully clean.)

## M4a - Candidate Generation Foundations (Complete)
- Fixed decisions recorded in `docs/spec/m4.md`: `cheap_score` is a PRE-RANK (not a quality verdict); inputs M2 sentences.json + M3 energy.json/silence.json; stage name `candidates`, artifact `candidates.json` (schema_version=1)
- Module-level constants in `src/clipper/candidates.py`: MIN_CLIP_S=15.0, MAX_CLIP_S=75.0, MIN_SENTENCES=3, MAX_SENTENCES=8, STRIDE=1, TOP_K=20, NMS_IOU=0.5, W_HOOK=0.35/W_DENSITY=0.20/W_ENERGY=0.20/W_SILENCE=0.10/W_NICHE=0.15
- Window rule: for each start idx i (stride 1) and length L in 3..8, end_idx=i+L-1; keep only if 15.0<=duration<=75.0; `sentence_range` INCLUSIVE `(start_idx,end_idx)`
- `cand_id = f"{job_id}-c{start_idx:04d}-{end_idx:04d}"` — globally unique (job_id prefix + unique index pair) since `candidates.cand_id` is a PRIMARY KEY
- Features (clamped [0,1]): hook (first sentence, +0.25 each of 6 classes, word-boundary keyword matching, cap 1.0), density (speech/duration), energy (population std of rms_db over windows whose MIDPOINT is in-window, /12, 0.0 if <2 windows), silence (1 - min(fraction/0.25,1)), niche (fraction of configured keywords present, neutral 0.5 when none)
- cheap_score = clamp(weighted sum, 0,1), rounded to 6 decimals; ordering cheap_score DESC then start ASC then end ASC; greedy NMS keep if temporal IoU < 0.5, stop at TOP_K; byte-identical determinism
- Contract (additive): `CandidatesArtifact{schema_version=1, candidates: list[Candidate]}` in `models/candidate_artifacts.py`, re-exported; existing contracts untouched
- Config (backward compatible): `ClipsConfig.niche_keywords: dict[str, list[str]] = {}` + `clips.niche_keywords: {}` in config.yaml (commented example); existing configs load unchanged
- `src/clipper/candidates.py`: pure `generate_candidates(...)` + helpers `hook_score/density_score/energy_score/silence_score/niche_score/cheap_score/temporal_iou/_nms/_build_windows` (no I/O)
- Fixtures `tests/fixtures/m4/`: sentences.json (30/~271s), energy.json (542 x 0.5s), silence.json (3 regions), golden candidates.json (20 candidates, committed, byte-identical on regen)
- Tests `tests/test_candidates.py`: 41 CPU-only tests (round-trip, window invariants, no-candidates short/long, each feature, cheap_score bounds/rounding, deterministic ordering + tie-break, NMS IoU/TOP_K, cand_id format/uniqueness, golden byte-identical, seeded property test)
- Acceptance: `pytest -m "not gpu"` 99 passed; `ruff check .` clean
- M4a scope respected: NO candidates stage/script yet, NO LLM scoring/selection/cut-snapping (M5), M6/M7 untouched

## Current Status (updated for M4a)
- M0, M1, M2, M3a, M3b, M4a complete
- M3 fully done; M4 foundations done (contracts + config + pure logic + fixtures + tests)
- Next: M4b (candidates pipeline stage + run script, job states, wiring to config `clips.niche_keywords`), then M5

(Prior note about pre-existing E501s in db.py / sentences.py / tests/test_doctor.py: cleared as part of M3a — `ruff check .` is now fully clean.)

## M4b - Candidates Stage Wiring (Complete)
- `stages/candidates.py`: `run_candidates(job_id, cfg, conn)` — single `candidates` stage wiring the M4a pure `generate_candidates`; requires `sentences.json` (M2b, `scripts/transcribe_job.py`) and `energy.json`/`silence.json` (M3b, `scripts/analyze_job.py`); missing input fails with a clean `StageError` naming the artifact AND the milestone stage/script that produces it; each input validated for `schema_version == 1` (clean failure on mismatch) and as its typed model; niche keywords resolved from `cfg.clips.niche_keywords[job.niche]` (neutral 0.5 when unset)
- Writes `candidates.json` as `CandidatesArtifact` (`model_dump_json(indent=2)` + newline — the same canonical form as the M4a golden fixture; byte-identical across runs; deterministic ordering from M4a)
- Upsert into the EXISTING `candidates` table (no migration): `cand_id, job_id, candidate_json = Candidate.model_dump_json()`, `score_json = NULL` (M5 fills this); the job's rows are replaced on each real (non-skipped) run so retries are exact
- Skip only when DB stage state=`done` AND artifact exists AND `schema_version == 1`; on success mark stage `done` (started/finished timestamps + artifact_path), job `queued→running→queued`; on failure mark stage `failed` + error text, job `failed`, raise clean `StageError`; retry after failure works
- Zero candidates is a VALID success (empty artifact, no `candidates` rows, stage done)
- `scripts/candidates_job.py` (mirrors `analyze_job.py`): argparse JOB_ID; prints job id, candidate count and the top 5 as `[start-end] duration score first-words-preview` + artifact path; exit 0 success (incl. zero candidates), exit 1 clean error
- `stages/__init__.py` re-exports `run_candidates`
- Tests `tests/test_candidates_stage.py` (14 new, CPU-only, temp DB, M4a fixtures): artifact+stage row+candidate rows (`score_json NULL`, `cand_id` job prefix, one row per candidate); second run skips (no rewrite, stage row unchanged); byte-identical `candidates.json` across two fresh runs; missing sentences/energy/silence each fail with the correct milestone hint; `schema_version` mismatch fails cleanly; missing job fails cleanly; zero-candidate input succeeds (empty artifact, zero rows); failure→retry succeeds; `clips.niche_keywords[job.niche]` changes the pre-rank vs neutral; script success/missing-job/failure exit codes
- Acceptance: `pytest -m "not gpu"` 113 passed (99 prior + 14 new); `ruff check .` clean
- M4b scope respected: NO LLM scoring / selection / cut snapping (M5); M4a constants/formulas untouched

## Current Status (updated for M4b)
- M0, M1, M2, M3a, M3b, M4a, M4b complete
- M3 fully done; M4 pipeline stage done — `candidates.json` + `candidates` table rows are produced and skip-deterministic; `score_json` awaits M5
- Next: M5 (LLM scoring into `score_json`, selection) — STOP after M4b per instructions

## M2 - Transcription
- ASR integration (faster-whisper)
- Word timestamps
- VAD filtering
- Audio quality checks

## M3a - Analysis Foundations (Complete)
- Fixed decisions in `docs/spec/m3.md`: CPU-only analysis; inputs proxy.mp4 + audio.wav from M1; independent of M2 transcript artifacts; stage names shots/silence/energy; artifacts shots.json / silence.json / energy.json (schema_version=1); job states queued -> running -> queued on success, failed on error
- Module-level constants (no config changes): SHOT_THRESHOLD=27.0 (ContentDetector, M3b), SILENCE_NOISE_DB=-35.0, SILENCE_MIN_DUR=0.5, ENERGY_WINDOW_S=0.5
- Contracts (new file `models/analysis_artifacts.py`, existing contracts untouched): `SilenceRegion{start,end}`, `EnergyWindow{start,end,rms_db}`, `ShotsArtifact{schema_version,shots}`, `SilenceArtifact{schema_version,noise_db=-35.0,min_dur=0.5,regions}`, `EnergyArtifact{schema_version,window_s=0.5,windows}`; re-exported from `clipper.models`
- Pure logic `audio_analysis.py` (no I/O, no ffmpeg, numpy only): `parse_silence_log` (pairs silence_start/end, trailing unpaired start closes at duration, clamps to [0,duration], ignores malformed lines) and `rms_windows` (non-overlapping 0.5s tiling, partial final window only if >=0.1s, rms_db=20*log10(max(rms,1e-6)) -> -120.0 dB floor)
- `MediaAdapter.detect_silence()` abstract method + `FFmpegMediaAdapter.detect_silence` (ffmpeg -hide_banner -nostats -af silencedetect, 600s timeout, MediaError on failure) + `FixtureMediaAdapter.detect_silence` (canned, default one region)
- New `adapters/scenes.py`: `SceneAdapter.detect_shots(video_path, duration_s) -> list[Shot]` + `FixtureSceneAdapter` (default single shot spanning full duration)
- Scope discipline: NO PySceneDetect/opencv/scenedetect yet (M3b — and it MUST use opencv-python-headless, never opencv-python); NO analysis stage/script; NO faces/layouts/candidates (M4/M6)
- Dependency: numpy added only
- Tests: 21 new CPU-only tests in tests/test_analysis.py (contracts round-trip, parse_silence_log, rms_windows, fixtures); 47 total green
- Ruff: fixed 16 pre-existing E501s (db.py, sentences.py, tests/test_doctor.py); `ruff check .` clean

## M3 - Scene analysis  (M3b/M3c pending — awaiting instructions)
- [x] M3a: contracts, pure logic, fixture adapters
- [ ] M3b: PySceneDetect shot detection (opencv-python-headless only)
- [ ] M3c: analysis stage (shots/silence/energy) + run script, job states
- RMS energy analysis (logic done in M3a; stage pending)
- Face detection on CPU (deferred to M4/M6)
- Face tracking across frames (deferred to M4/M6)

## M4 - Clip candidates generation
- [x] M4a: candidate-generation foundations (contract, config, pure logic, fixtures, tests)
- [x] M4b: candidates pipeline stage + run script (wires config `clips.niche_keywords`)
- Candidate window generation (M4a logic done)
- Heuristic scoring (M4a done)
- Candidate stage storage and retrieval (M4b done — `candidates.json` + `candidates` table, `score_json` NULL for M5)
- Window filtering (M4a logic done)

## M5 - LLM scoring
- LLM integration + managed Ollama runtime (M5a done)
- Batch processing (M5b done)
- Retry logic (M5b done)
- Scoring result storage (M5b done)
- Selection / cut refinement (M5c — not implemented yet)

## M6 - Quality gate & selection
- Weighted scoring system
- Quality thresholds
- Duplicate detection
- Final clip selection

## M7 - Cut refinement
- In/out timing optimization
- Word boundary snapping
- Silence and shot boundary snapping
- Cut validation 

## M8 - Reframe rendering 
- Original video frame server
- Frame resolution conversion
- CRF 14 encoding

## M9 - Caption generation/composition
- ASS subtitle generation  
- Karaoke effects
- Font handling
- Caption positioning
- Loudnorm audio processing

## M10 - QC workflow + Outbox
- Web UI with FastAPI/Jinja2/HTMX
- Preview functionality
- Approval/rejection workflow
- Layout override capability
- Export system 
- Future posting adapter
## M5a - Managed Ollama Runtime, LLM Client, Contracts, Prompts (Complete)
- Cleanup first: `scripts/ollama_gpu1.sh` / `deploy/clipper-ollama-gpu1.service` were NOT present (nothing to delete); no docs mentioning "pipeline mode" / "coding mode" / systemd overrides existed; scope left untouched otherwise
- `docs/spec/llm.md` — fixed M5 runtime design: the user's existing Ollama on `127.0.0.1:11434` is **NEVER** modified; M5 manages an ephemeral `ollama serve` on `127.0.0.1:11435` with `CUDA_VISIBLE_DEVICES=1` because Ollama pins GPUs at process start (not per request), guaranteeing GPU1 (first P100); child reuses the existing model store (gemma4:12b, no re-download); child lives only during the M5 stage run and is always terminated (SIGTERM group -> SIGKILL after 5s -> wait for port release); GPU0 = media-only, GPU2 idle; PI agent stopped during real M5 runs; `num_ctx` is PER REQUEST (never restart per clip); MockLLM is a test double, not a model; client fallback modes recorded (strict `format=<schema>` default, `format="json"` + pydantic fallback when the server rejects the schema format)
- `docs/spec/m5.md` — ALL M5 constants fixed so M5b/M5c cannot drift: axes hook/payoff/self_contained/emotion/clarity (ints 0-10); `weighted = 0.30*hook + 0.25*payoff + 0.20*self_contained + 0.15*emotion + 0.10*clarity`; gate `weighted >= 7.2 AND hook >= 6 AND self_contained >= 7`; selection target 3 / max 5 (`cfg.clips.target_count`/`max_count`), dedupe temporal IoU > 0.30, backfill from next eligible; cut constants module-level in `src/clipper/cuts.py` (M5c): `SUGGEST_SLACK=8.0, SENTENCE_SNAP=1.0, PAD_START=0.120, PAD_END=0.250, SILENCE_SNAP=0.300, SHOT_SNAP=0.400`; cut order clamp -> sentence snap -> word padding -> silence snap -> shot snap -> validate 15..75s; batch failure after retries REJECTS those candidates (never crashes); zero selected clips is a VALID success; M5 writes DRAFT ClipPlans (`layout=center_crop`, `crop_path=[]`, `status=pending_qc`; M6 replaces layout/crop_path); `clip_id = f"{job_id}-clip{n:02d}"` (globally unique, `clips.clip_id` is PK)
- Config (`config.yaml` + `clipper.config.LLMConfig`, backward compatible): full `llm:` block per spec (provider/manage_runtime/base_url/runtime_port=11435/gpu_index=1/model=gemma4:12b/models_dir=null/num_ctx=16384/num_batch=256/temperature=0.1/num_predict=1024/timeout_s=300/startup_timeout_s=60/max_retries=2/batch_size=5/max_batch_tokens=6000/context_before_s=10.0/context_after_s=10.0); legacy `endpoint/api_key/timeout` still load (old endpoint mirrored into `base_url`); legacy configs load unchanged
- `src/clipper/llm_runtime.py`: `managed_ollama(cfg)` context manager -> base_url. Bypass when `manage_runtime=false` (yields `cfg.llm.base_url` unchanged). Fails cleanly when the port is occupied (never kills unknown processes), when it would be asked to manage 11434, when GPU1 free VRAM < 12000 MiB (`MIN_FREE_VRAM_MIB`, via nvidia-smi), when nvidia-smi is missing, when the model is absent from `/api/tags`, or when no `ollama`/`ollama_llama_server` compute process is on GPU1's index/UUID. Spawns `["ollama","serve"]` with `start_new_session=True`, env exactly `CUDA_VISIBLE_DEVICES=1`, `OLLAMA_HOST=127.0.0.1:11435`, `OLLAMA_NUM_PARALLEL=1`, `OLLAMA_MAX_LOADED_MODELS=1`, `OLLAMA_KEEP_ALIVE=5m`, `OLLAMA_MODELS=<cfg.llm.models_dir -> $OLLAMA_MODELS -> ~/.ollama/models>`; stdout/stderr -> `data/llm/m5-ollama.log`; polls `GET /api/tags` until `startup_timeout_s`; validates the model; warm-up `POST /api/chat` (`"Reply with exactly: OK"`, `stream=false`, `options={num_ctx:16384,num_batch:256,num_predict:8}`, `keep_alive="5m"`); verifies the compute app via `nvidia-smi --query-compute-apps`. ANY failure -> `LLMError` with reason + log path; exit ALWAYS tears the process group down (SIGTERM -> SIGKILL after 5s -> wait for port release), never orphans `ollama_llama_server`, never touches 11434
- `src/clipper/adapters/llm.py`: `LLMError`; `LLMClient` protocol `generate_json(system, user, schema) -> BaseModel`; `OllamaLLMClient(base_url, cfg)` — POST `{base_url}/api/chat` with `model`, `messages=[system,user]`, `stream=false`, `format=schema.model_json_schema()` (options `{temperature,num_ctx,num_batch,num_predict}`); documented fallback to `format="json"` + `schema.model_validate` when the server rejects the schema format (`last_mode` records which); retries up to `max_retries` on HTTP error/timeout/invalid JSON/validation error -> `LLMError`; NO silent fallback to another model/endpoint; `get_llm_client(cfg, base_url)` factory (tests monkeypatch); `MockLLM` queue of canned responses (valid/invalid JSON, invalid schema, exceptions) that records calls with zero network I/O
- New contracts (additive, existing untouched, schema_version=1) in `src/clipper/models/scoring_artifacts.py`: `CandidateContext{cand_id,start,end,transcript,context_before="",context_after=""}`, `ScoringBatch{schema_version=1, candidates: list[CandidateContext]}` (up to 5 — the REQUEST), `ScoringResponse{scores: list[ScoredClip]}` (what the model returns), `ScoresArtifact{schema_version=1, model, scores: list[ScoredClip]}`; re-exported from `clipper.models`; mirrored in `docs/spec/contracts.md`
- `src/clipper/prompts.py`: `SCORING_SYSTEM` single source of truth (harsh 0-10 rubric, "7+ means you'd bet money on it", ±8s sentence-boundary suggested in/out, reject mid-thought starts / pre-payoff ends, JSON-only ScoringResponse, one good + one bad few-shot example); mirrored VERBATIM into `docs/spec/scoring_prompt.md` (that file previously held a different draft rubric — the prompt constant is now canonical)
- `scripts/llm_preflight.py`: `with managed_ollama(cfg):` tiny `generate_json` sanity check; prints model/base_url/gpu_index/GPU UUID/free VRAM/compute apps; exit 0/1; child cleaned up on success AND failure
- Dependency: `httpx` only (0.28.1); NO `ollama` python package; NO real Ollama/GPU/nvidia-smi in tests (httpx, subprocess and nvidia-smi mocked; teardown exercised against a real `sleep` child in its own session)
- Tests (32 new, all CPU-only): `tests/test_llm_config.py` (defaults + legacy configs), `tests/test_scoring_contracts.py` (round-trips + existing `Candidate` untouched), `tests/test_llm_client.py` (request body correctness, valid response validates, invalid JSON / invalid schema / HTTP 500 / timeout each retry 3x -> `LLMError`, retry-then-success, schema-rejected -> `format="json"` fallback recorded, MockLLM queue/exceptions/empty/records), `tests/test_llm_runtime.py` (spawn cmd/env/port/session + log path, process group killed on normal exit AND on exception, clean failures: port occupied / model missing / wrong GPU / insufficient VRAM / nvidia-smi missing / refuses 11434, `manage_runtime=false` bypass, preflight success+failure exit codes)
- Acceptance: `.venv/bin/python -c "import sys; print(sys.executable); assert sys.prefix != sys.base_prefix"` OK; `.venv/bin/python -m pytest -m "not gpu" -v` -> 145 passed (113 prior + 32 new); `.venv/bin/python -m ruff check .` -> All checks passed
- M5a scope respected: NO scoring stage, NO selection, NO cut snapping (M5b/M5c), NO `clips` writes, M6/M7 GPU spec untouched
## M5b — Scoring Stage (Complete)
- `src/clipper/scoring.py` (PURE, no I/O) — fixed M5b rules from `docs/spec/m5.md`:
  - `build_context(candidate, sentences, cfg) -> CandidateContext`: transcript = sentences[sentence_range] (INCLUSIVE) joined by single spaces; `context_before` = sentences overlapping `[start - cfg.llm.context_before_s, start)`; `context_after` = sentences overlapping `(end, end + cfg.llm.context_after_s]`
  - `estimate_tokens(text) = max(1, len(text)//4)`
  - `pack_batches(contexts, batch_size, max_batch_tokens) -> list[ScoringBatch]`: greedy, order-preserving; 1500-token prompt-overhead reserve (`PROMPT_OVERHEAD_TOKENS`); per-candidate cost = est(transcript)+est(before)+est(after)+60 (`PER_CANDIDATE_OVERHEAD_TOKENS`); new batch at `batch_size` (5) OR when adding would exceed budget; >=1 candidate per batch; an oversized single candidate truncates context_before/context_after FIRST (before first, then after) — NEVER the transcript
  - `validate_scores(response, batch) -> list[ScoredClip]`: exactly one score per cand_id (missing/extra/duplicate => `ValueError` => batch retry); axes must be `int` in 0..10 (violation => `ValueError`); `suggested_in/out` outside `[cand.start-8, cand.end+8]` (`SUGGEST_SLACK=8.0`) => scores KEPT, `reject_reason="suggestion_out_of_bounds"`; returns clips in batch candidate order
  - `weighted_score(clip)`: 0.30*hook + 0.25*payoff + 0.20*self_contained + 0.15*emotion + 0.10*clarity (selection itself is M5c)
- `src/clipper/stages/score.py`: `run_scoring(job_id, cfg, conn, client: LLMClient)`:
  - requires `candidates.json` (M4b, `scripts/candidates_job.py`) + `sentences.json` (M2b, `scripts/transcribe_job.py`) + `probe.json` (M1 ingest) — clean `StageError` naming the missing artifact AND its producing milestone/script; `schema_version == 1` validated on all inputs
  - stage name `scoring`; skip only when DB state=done AND `scores.json` exists AND schema valid
  - job `queued -> running -> queued` on success; stage + job `failed` + clean `StageError` on error
  - builds contexts for ALL candidates in artifact order; `client.generate_json(SCORING_SYSTEM, batch_json, ScoringResponse)` per batch with `validate_scores`; retries up to `cfg.llm.max_retries` on `LLMError`/semantic `ValueError` (incl. schema-validation failure); after retries: batch's candidates are REJECTED (all axes 0, `reject_reason="llm_batch_failed: <msg>"`) — the job NEVER fails for a batch
  - writes `scores.json` as `ScoresArtifact(model=cfg.llm.model, scores=<ALL candidates in original order>)`; updates `candidates.score_json` per `cand_id` (M4b rows); zero candidates is a valid success (zero LLM calls)
  - re-exports: `stages/__init__` now exposes `run_scoring`
- `scripts/score_job.py <JOB_ID> [--mock]`: default = ONE managed ephemeral Ollama (`managed_ollama(cfg)`, docs/spec/llm.md) serving every batch then killed (success AND failure), `get_llm_client(cfg, base_url)` inside; `--mock` = `_MockScorer` deterministic wiring-test ONLY (position j in batch -> `10 - (2j)%11` on all axes, `suggested_in=cand.start`, `suggested_out=cand.end`; never a real judgement); prints job/model/batches/scored/rejected/top-5-by-weighted/artifact; exit 0 on success (incl. all-rejected), exit 1 clean error
- Tests (47 new, all CPU-only — MockLLM + temp DB + synthetic artifacts, NO Ollama/GPU/nvidia-smi): `tests/test_scoring.py` (25: build_context transcript slice + before/after windows + video start/end edges + cfg window sizes; estimate_tokens; pack_batches budget/size/order/oversized-truncates-context/not-transcript/whole-budget-exceeded; validate_scores missing/extra/duplicate/axis-range/bool/float-axes/OOB-keeps-scores/edge-in-bounds/model-reject-preserved) and `tests/test_scoring_stage.py` (22: artifact + stage row + `candidates.score_json` updates; skip on second run; OOB policy in stage; zero-candidate success (no LLM calls); batch failure rejects only that batch (job succeeds, score_json reflects it); retry-then-success; all batches fail -> artifact written, job queued, zero usable scores; semantic-validation failures are retryable; missing candidates/sentences/probe fail with the right milestone hint; schema_version mismatch; missing job; retry-after-failure; byte-identical `scores.json` across two fresh runs with the same mock; script success/missing-job/failure exit codes + mock position-derivation)
- Acceptance: `source .venv/bin/activate` -> venv python verified; `python -m pytest -m "not gpu" -v` -> 192 passed (145 prior + 47 new); `python -m ruff check .` -> All checks passed; `python scripts/score_job.py 72e7bb26e760466ea2ca31cc0d1ac021 --mock` -> exit 0 (1 batch, 4 scored, 0 rejected; re-run skips the completed stage)
- M5b scope respected: NO selection/cut refinement/metadata (M5c), M5a runtime/client/contracts/constants/prompts/config defaults untouched, no new dependencies

## M5C-1 — Selection pure logic + contracts (Complete)
- Branch `m5c1-selection-pure`; selection pure logic + contracts ONLY (no cuts, no metadata, no stage changes)
- Contracts `src/clipper/models/selection_artifacts.py` (schema_version=1): `ClipDecision`, `SelectionArtifact`
- `src/clipper/selection.py` (PURE): `weighted_score` (delegates to `scoring.weighted_score`), `passes_gate` from `cfg.clips.gate.*` (7.2/6/7), `temporal_iou` re-export, `select_clips` (eligible -> rank weighted/cheap/start -> IoU > 0.30 suppress -> target 3 / max 5 -> decision record for EVERY candidate)
- `config.py`: `ClipGateConfig` + `ClipsConfig.gate` (backward compatible)
- Tests: `tests/test_selection.py` (20 passed); suite 225 passed; ruff clean

## M5C-2 — Cut refinement pure logic (Complete)
- Branch `m5c2-cuts-pure`; scope: `src/clipper/cuts.py` PURE logic only — NO stage, NO metadata, NO LLM, NO file I/O
- Implementation verified against `docs/spec/m5.md` (already present from M5c WIP, committed on main as `be5205d`; no logic changes needed):
  - constants verbatim: `SUGGEST_SLACK=8.0`, `SENTENCE_SNAP=1.0`, `PAD_START=0.120`, `PAD_END=0.250`, `SILENCE_SNAP=0.300`, `SHOT_SNAP=0.400`
  - `refine_cut(candidate, score, sentences, words, silence_regions, shots, duration_s) -> (start, end)` in the STRICT spec order: clamp to `[cand.start-8, cand.end+8] ∩ [0,duration]` -> sentence snap (nearest within 1.0s; documented fallback for beyond-1.0s per `docs/spec/m5c_status.md` judgment note) -> word padding (`first word .start - 0.120` / `last word .end + 0.250`) -> clamp `[0,duration]` -> silence snap (<= 0.300) -> shot snap (<= 0.400) -> validate `start < end`, `15.0 <= dur <= 75.0`, >= 1 full sentence; `CutError` carries a specific reason
- Tests `tests/test_cuts.py` (16 CPU-only golden cases): constants mirror; sentence snap + exact word padding; silence snap within 0.300; shot snap within 0.400 + beyond-tolerance ignored; clamping to candidate ±8 and video bounds ([0, duration]); mid-gap suggestion; too-short/too-long/inverted/no-sentence rejections with specific reasons; no silence/shots still works (new); determinism (new)
- Acceptance: venv verified; `python -m pytest -m "not gpu" -k "cuts" -v` -> 16 passed; `python -m pytest -m "not gpu" -v` -> 227 passed; `python -m ruff check .` -> All checks passed
- M5C-2 scope respected: NO selection stage, NO clip_plans stage, NO metadata, NO script; no new dependencies; M6 not started

## M5C-3 — Metadata contracts, prompt, validation, fallback (Complete)
- Branch `m5c3-metadata-pure` (based on `m5c2-cuts-pure`, which contains main + M5C-1/2 docs/tests); scope: metadata contracts + prompt + PURE helpers ONLY — NO selection stage, NO clip_plans stage, NO script
- Contracts already existed from the M5c WIP (on main as `be5205d`) and were verified, not re-invented: `ClipMetadata{cand_id, title, hook_overlay, description, hashtags}`, `MetadataResponse{items: list[ClipMetadata]}` in `src/clipper/models/selection_artifacts.py`, registered + re-exported from `clipper.models`. Judgment note (recorded per project rule): the `schema_version=1` project rule applies to STORED artifacts (`SelectionArtifact`, `ClipPlansArtifact` both carry it); LLM-facing *response* contracts intentionally carry NO `schema_version`, matching the established `ScoringResponse` pattern (adding one would force the LLM to emit the field)
- `prompts.py::METADATA_SYSTEM` already present (audited M5C-0): title ≤80; hook ≤6 words AND ≤40 chars; description ≤300; 3-6 hashtags each `'#'`-prefixed, no spaces; JSON only, `{"items":[...]}` matching `MetadataResponse`; no clickbait lies; input contains ONLY the selected clips' final transcript — never the full video transcript
- NEW `src/clipper/metadata.py` (PURE, no I/O, no LLM): constants `TITLE_MAX=80`, `HOOK_MAX_WORDS=6`, `HOOK_MAX_CHARS=40`, `DESCRIPTION_MAX=300`, `HASHTAG_MIN=3`, `HASHTAG_MAX=6`, `FALLBACK_TITLE_WORDS=8`, `FALLBACK_HOOK_WORDS=5`, `FALLBACK_DESCRIPTION_CHARS=200`, `REQUEST_CLIP_KEYS=(cand_id, duration_s, niche, transcript)`. `validate_metadata(response, selected_cand_ids) -> list[ClipMetadata]` (exactly one item per selected cand_id, no extras/dupes/omissions; all field limits enforced; `ValueError` names the cand_id). `fallback_metadata(cand_id, transcript, niche) -> ClipMetadata` (deterministic: title = first 8 words, hook = first 5 words, description = first 200 chars, hashtags = `['#<niche>']` or `['#clip']` when niche is empty/blank; char-clipped to the limits as a safety net so ANY transcript stays within bounds). `build_metadata_request(selected) -> str` (compact JSON `{"clips":[...]}`; whitelists exactly the 4 per-clip keys — extras like a full-video transcript are dropped; input order preserved)
- Tests `tests/test_metadata.py` (35 new, CPU-only, no LLM): contract round-trips + required-field / field-type failures; validation (missing/extra/wrong/duplicate cand_id, count mismatch, empty title/hook/description, over-length title & hook [7 words / 41 chars] & description, boundary accepts [80/40/300 chars, 3 and 6 hashtags], bad hashtags [no `#`, inner space, bare `#`, <3, >6], cand_id named in errors); fallback (exact values, `#clip` default for empty/blank niche, determinism, within limits for normal AND hostile inputs incl. 500-char word and empty transcript); request (whitelisted keys only — full-video-transcript marker NOT carried, unknown keys dropped; order preserved; compact output; zero-clip `{"clips":[]}`); prompt (limits mirror the module constants verbatim; `no clickbait lies`; `Return JSON ONLY`; `"items"` schema; one item per clip same order; selected-clips-only input)
- Acceptance: venv verified; `python -m pytest -m "not gpu" -k "metadata" -v` -> 35 passed; `python -m pytest -m "not gpu" -v` -> 262 passed; `python -m ruff check .` -> All checks passed
- M5C-3 scope respected: NO stage work, NO script, no changes to existing contracts / prompt / constants; no new dependencies; M6 not started

## M5C-4 — Selection Stage (Complete)
- Branch `m5c4-selection-stage`; scope: the `selection` stage ONLY — NO metadata, NO clip_plans, NO script; NO LLM anywhere (no Ollama import, no client parameter on `run_selection_stage`)
- `src/clipper/stages/select.py`: `run_selection_stage(job_id, cfg, conn)` — single `selection` stage; requires `candidates.json` (M4b), `scores.json` (M5b), `sentences.json` + `words.json` (M2b), `silence.json` + `shots.json` (M3b), `probe.json` (M1) — clean `StageError` naming the missing artifact AND producing milestone/script; `schema_version == 1` validated on every input; skip only when DB stage=done AND valid `selection.json` exists; job `queued->running->queued`, failure marks stage+job `failed`
- Rank/gate/dedupe via pure `select_clips`; refine in RANK order via `refine_cut`; on `CutError` record `cut_reject_reason` and BACKFILL from the next eligible, non-overlapping (IoU > 0.30) candidate until `min(target_count, max_count)` reached or the eligible list exhausted
- `ClipDecision` extended with `refined_start`/`refined_end` (default `None`): the refined cut persisted on SELECTED decisions so M5C-5 (`clip_plans`) can reuse the exact cut; `stages/__init__` re-exports `run_selection_stage` (keeps the `run_selection` alias; client parameter ignored / never called)
- Writes `selection.json` (`SelectionArtifact`, schema_version=1) with a decision for EVERY candidate (artifact order); zero selected is a VALID success
- Tests `tests/test_selection_stage.py` (14 new, CPU-only, temp DB, synthetic artifacts): artifact + stage row + job state; one decision per candidate with `refined_start`/`refined_end` matching `refine_cut` exactly; backfill after `CutError` reaches target (3 selected, 1 cut-rejected with specific reason); zero-selected valid success (stage done, job queued); skip on second run (byte-identical artifact); per-file missing-input failures (all 7 inputs) with correct milestone hints, stage+job marked failed; `schema_version` mismatch fails cleanly; missing job (no stage row created); LLM-free assertion (`OllamaLLMClient`/`managed_ollama` monkeypatched to RAISE, no `client` in the call signature, no LLM surface in the module)
- Acceptance: venv verified; `python -m pytest -m "not gpu" -k "selection_stage or select_stage" -v` -> 14 passed; `python -m pytest -m "not gpu" -v` -> 276 passed; `python -m ruff check .` -> All checks passed
- M5C-4 scope respected: NO clip_plans stage, NO metadata call, NO script; no changes to M5a/b/c pure logic, constants or contracts (only additive `ClipDecision` fields); no new dependencies; M6 not started

## M5C-5 — Clip Plans Stage (Complete)
- Branch `m5c5-clip-plans-stage`; scope: the `clip_plans` stage + `scripts/select_job.py` ONLY; NO M6 work (DRAFT plans stay `layout=center_crop` / `crop_path=[]` / `status=pending_qc`); the metadata failure NEVER fails the job (always fallback metadata)
- `src/clipper/stages/select.py`: `run_clip_plans_stage(job_id, cfg, conn, client)` — single `clip_plans` stage; requires DONE `selection` stage + valid `selection.json` (and `candidates.json`/`sentences.json`) — clean `StageError` otherwise; skip only when DB stage=done AND valid `clip_plans.json` exists (byte-identical on re-run); ZERO selected → `clip_plans.json = {schema_version:1, plans:[]}`, NO LLM call, job `queued`
- One metadata call (`generate_json`, `METADATA_SYSTEM` + `build_metadata_request(selected)`; request contains ONLY the selected clips' final transcripts — never the full video) → 1 DRAFT `ClipPlan` per selected clip, `clip_id = f"{job_id}-clip{n:02d}"` (rank order, unique, format-verified); retries (`cfg.llm.max_retries`) then deterministic `fallback_metadata` on `LLMError`/invalid-schema — job STILL succeeds; every plan upserted into `clips` (`plan_json`, `status='pending_qc'`); `client.num_predict` capped at `METADATA_NUM_PREDICT_CAP = 512` for the call (config untouched)
- `scripts/select_job.py` rewritten per card: `python scripts/select_job.py <DB_JOB_ID> [--no-llm|--mock]` — `--no-llm` (fallback, managed Ollama never started) / `--mock` (canned `MetadataResponse`, wiring test only) / default (`get_llm_client(cfg, managed_ollama(cfg))` inside the managed context, child killed on success AND failure); selection (M5C-4) first (skipped when done); prints selected clips (clip_id/start-end/duration/weighted/title) + gate-failure reasons from `selection.json` + source note; exit 0 on success (valid with zero clips), exit 1 clean error; `managed_ollama` failure → warning + fallback, still exit 0
- Tests: `tests/test_clip_plans_stage.py` (14 new) + `tests/test_select_job_script.py` (5 new) — 19 total, all CPU-only (MockLLM / fake httpx transport + temp DB + synthetic artifacts; spawn attempts provably prevented via a raising monkeypatch of `managed_ollama`): zero-selected empty artifact + zero LLM calls; valid metadata → artifact + `clips` rows; `LLMError`/timeout + invalid-schema retry-exhaustion → exact `fallback_metadata`, job `queued`; `client=None` path; draft-shape + `clip_id` format/uniqueness + verbatim cut reuse; second run skipped (byte-identical); missing `selection.json` / `schema_version` mismatch / missing job fail cleanly with hint; request-scoped transcripts (out-of-window sentences absent); `OllamaLLMClient` httpx timeout = `cfg.llm.timeout_s` on every request; `num_predict` capped at 512 in the wire body; script: `--no-llm` no-spawn exit 0, zero-selected exit 0 + breakdown + no spawn, default path managed-Ollama-failure → 1 spawn attempt + fallback + exit 0, `--mock` canned no spawn, missing job exit 1
- `tests/test_selection_stage.py::test_stage_never_touches_llm_or_ollama` re-scoped to `run_selection_stage` (the module now legitimately hosts the M5C-5 `clip_plans` LLM path; the selection stage itself stays LLM-free)
- Acceptance: venv verified; `python -m pytest -m "not gpu" -k "clip_plans or select_job" -v` -> 19 passed; `python -m pytest -m "not gpu" -v` -> **295 passed**; `python -m ruff check .` -> All checks passed; `python scripts/select_job.py 72e7bb26e760466ea2ca31cc0d1ac021 --no-llm` -> exit 0 (2 clips: clip01 14.04–41.21 w=10.0; clip02 36.00–52.10 w=8.0; 2 gate failures printed; `clip_plans.json` + 2 `clips` rows; job `queued`); user's Ollama on 11434 untouched, ephemeral port 11435 verified free (no residual child)
- M5C-5 scope respected: NO M6 (faces/layout/crop_path) — DRAFT plans only; NO M7; no changes to M5a/b/c pure logic, constants or contracts (additive stage + script wiring only); no new dependencies; **M5c complete**

## M6a — Per-Clip Vision Segments & Contracts (Complete)
- Branch `m6a-vision-segments`; scope: decisions + config + contracts + vision-segment adapter + CPU-only tests ONLY — NO face detection / tracking / layout / crop-path math / stage / script (M6b+), M7 untouched, DRAFT ClipPlans unchanged (`layout=center_crop`, `crop_path=[]`, `status=pending_qc`)
- `docs/spec/m6.md` fixed M6 decisions: GPU0 (2080 Super, `cuda:0`) only — P100s never do video; analyze ONLY selected clip ranges; 960x540 fit, aspect preserved, NO padding, even dims, `fps=min(native,30.0)` (native 0/unknown → 30.0); NVDEC (`-hwaccel cuda`) + NVENC (`h264_nvenc -preset p4 -cq 23`); detect EVERY frame (no sparse sampling — the pipeline.md 3fps YuNet line is superseded for M6); crop tracks at NATIVE fps via linear interpolation, `t` CLIP-RELATIVE (t=0 at clip start), coords in SOURCE pixels; no face → static `center_crop` (tracking never forced); roles `main|top|bottom|face`; CPU faces only behind explicit `--cpu-faces`, logged loudly (M6b); per-clip artifacts in `data/jobs/<job_id>/clips/<clip_id>/`. Card's `docs/spec/gpu.md` does not exist — rules sourced from the project skill + `docs/spec/pipeline.md` (noted in spec)
- Config (backward compatible): `devices.vision="cuda:0"`; `faces.vision_fps_cap=30.0`, `faces.vision_width=960`, `faces.vision_height=540`; existing configs load unchanged
- Contracts `src/clipper/models/vision_artifacts.py` (re-exported from `clipper.models`, mirrored in `docs/spec/contracts.md`): `VisionSegmentInfo` (not a persisted artifact — mirrors ProxyInfo/AudioInfo), `FaceDetection` (x/y/w/h normalized 0..1 to the vision frame), `RegionTrack {role, keys: list[CropKey]}`, `ClipLayoutArtifact` (schema_version=1; M6b writes it)
- `src/clipper/adapters/vision.py`: `VisionAdapter` protocol; `FFmpegVisionAdapter` (exact spec command — input-seek `-ss/-to`, fit-then-even `-vf` scale chain, result probed for width/height/fps/`nb_frames` with `round((end-start)*fps)` fallback; NVDEC/NVENC failure/timeout → `MediaError` with stderr tail, NO silent CPU/libx264 fallback); `FixtureVisionAdapter` (placeholder + canned info); `get_vision_adapter(cfg)` factory (singleton like `get_adapter`; `fixture`/`cpu`/`mock` → fixture). Judgment notes in m6.md: optional `clip_id="unknown"` kwarg on top of the card's 7 positional params; internal 30.0 fps clamp in `make_segment`
- Tests `tests/test_vision.py` (31 new, CPU-only, subprocess mocked): contract round-trips + role/layout_source restrictions; fps 60→30 / 24→24 / 0→30 (+cap override); command asserts (hwaccel cuda, h264_nvenc, p4/cq23, no pad filter, no libx264, seek order); fixture validity; failure → `MediaError` + stderr tail, exactly one ffmpeg call (no fallback/retry); factory + caching; protocol conformance; config defaults
- Acceptance: venv verified; `python -m pytest -m "not gpu" -v` → **334 passed** (303 pre-M6a + 31 new; ~7 min wall — slow tests, no failures); `python -m ruff check .` → All checks passed
- M6a scope respected: NO face detection / tracking / layout / crop path / stage / script; NO M7; no changes to M0–M5 logic, constants, contracts or defaults (additive config keys + new modules only); no new dependencies (ffmpeg via subprocess, reuses `FFmpegMediaAdapter` probe)

## M6b — YuNet ONNX Face Detector on GPU0 (Complete)
- Branch `m6b-gpu-face-detector`; scope: face DETECTOR ONLY — decode/NMS helpers + `FaceDetector` protocol/impls + factory + model install script + GPU preflight + CPU-only tests. **NO tracking, NO layout decision, NO crop path, NO stage, NO stage script** (later M6); M7 untouched; DRAFT ClipPlans unchanged
- `docs/spec/m6.md` M6b section: GPU path = YuNet ONNX via onnxruntime `CUDAExecutionProvider` on GPU0 (fails LOUDLY via `FaceDetectorError` when the CUDA EP is unavailable/unused — never silent CPU); CPU path = `cv2.FaceDetectorYN` explicit debug only behind `get_face_detector(cfg, cpu=True)` (decision 9, logged loudly); lazy `onnxruntime` import + dependency-free pure `clipper.facedec`; YuNet anchor constants module-level (`YUNET_STRIDES=(8,16,32)`, `YUNET_MIN_SIZES=(16,32,64)`, aspect 1.0, variance 1.0, fg index -1, model `iou` output unused — hard greedy NMS); deterministic decode (anchor order) + NMS (score DESC, ties index ASC, suppress IoU >= `nms_threshold`, `top_k` cap); model file never downloaded in tests
- Config (backward compatible): `faces.model_path="data/models/yunet.onnx"`, `faces.score_threshold=0.6`, `faces.nms_threshold=0.3`, `faces.top_k=5000`, `faces.det_size=640`
- Dependency added: `onnxruntime-gpu` ONLY (torch/ultralytics/insightface NOT; `opencv-python-headless` retained, `opencv-python` forbidden)
- `src/clipper/facedec.py` (PURE, no I/O, no numpy import): `anchor_grid`, `decode_yunet` (stable 2-class softmax score filter + box decode/clamp), `nms`, `normalize_box`, `_iou` — all deterministic, unit-testable with synthetic tensors
- `src/clipper/adapters/faces.py`: `FaceDetector` protocol (`detect(frame_bgr, t) -> list[FaceDetection]` normalized 0..1 / `close()` / `name()`); `YuNetOnnxDetector` (lazy `onnxruntime`; session `providers=["CUDAExecutionProvider","CPUExecutionProvider"]` + `provider_options=[{"device_id": <index from cfg.devices.vision>}, {}]`; loud `FaceDetectorError` if the CUDA EP is missing/unselected; resize to `det_size`, decode + NMS, normalized boxes; `name()="yunet-onnx-cuda"`); `Cv2CpuFaceDetector` (`name()="yunet-cpu"`, debug only); `FixtureFaceDetector` (canned detections per frame index, records calls); `get_face_detector(cfg, cpu=False)` factory; `parse_cuda_device_id` (GPU0-only rule)
- `scripts/install_models.sh` (manual ONLY, never in tests): OpenCV Zoo `face_detection_yunet_2023mar.onnx` → `data/models/yunet.onnx`, skip-if-present, prints target path
- `scripts/faces_preflight.py`: prints onnxruntime version + `get_available_providers()`, asserts CUDA EP, loads the model, runs one dummy 640x640 frame, prints detection count + device actually used; exit 0/1 (manual run — GPU0 must be free)
- Tests `tests/test_faces.py` (35, CPU-only — mocked onnxruntime/cv2, no model file, no GPU): `decode_yunet` synthetic tensors (zero-delta exact anchor box, score filtering, threshold-empty, box sanity + deterministic order, clamps, off-canvas drop, mismatched shapes, channel-first shapes); `nms` (suppression, disjoint kept, borderline IoU, strong overlap, `top_k`, determinism + tie-break, empty); `normalize_box` (known box, unit-square clamp, degenerate reject); `FixtureFaceDetector` (canned + copies + call recording); `YuNetOnnxDetector` loud failures (CUDA EP unavailable / onnxruntime missing / session loses CUDA, all via mock `onnxruntime`); CUDA `device_id` wiring + provider_options; missing model; `parse_cuda_device_id` GPU0-only; factory default-vs-cpu routing + cpu-without-model failure; config M6b defaults + M6a defaults intact; module import never pulls onnxruntime; `facedec.py` source dependency-free; PLUS optional oracle `test_gpu_oracle_yunet_onnx_matches_cv2` marked `@pytest.mark.gpu` (skipif model/CUDA missing; IoU >= 0.9 against `cv2.FaceDetectorYN`; EXCLUDED from `-m "not gpu"`)
- Acceptance: venv verified (`/home/rbilal/clipper/.venv/bin/python`); `python -m pytest -m "not gpu" -q` → **368 passed, 1 deselected** (the GPU oracle; ~7 min wall); `python -m ruff check .` → All checks passed
- Scope respected: NO tracking / layout / crop-path / stage / stage script; NO M7; no changes to M0–M6a logic, constants, contracts or defaults (additive config keys + new modules only); no model downloads or GPU in any CPU test

## M6c — Face Tracking and Track Statistics (Complete)
- Branch `m6c-tracking`; scope: PURE tracking + track statistics ONLY — **NO layout decision, NO crop path, NO stage, NO stage script** (later M6); M7 untouched; DRAFT ClipPlans unchanged; no new dependencies
- `docs/spec/m6.md` M6c section (decisions + constants + test list) and `docs/spec/contracts.md` `TrackSummary` mirror (in-memory contract, NOT a persisted artifact — no `schema_version`, mirroring `VisionSegmentInfo`/`ProxyInfo`)
- `src/clipper/tracking.py` (PURE — imports only `clipper.models`; no I/O, no detector imports, no numpy, no GPU): `associate(detections_by_frame, iou_threshold=0.3, max_gap_frames=3) -> list[FaceTrack]` (greedy IoU frame-to-frame vs each track's latest box; greedy by IoU DESC, ties track_id ASC / detection-index ASC; track IDs `0,1,2,…` in FIRST-APPEARANCE order; boxes `(t,x,y,w,h)` M6a-normalized; a track survives ≤ `max_gap_frames` consecutive misses, then is finalized — re-appearance starts a NEW track; empty frames count as gaps for all active tracks); `track_stats(track, frame_count, frame_w, frame_h) -> dict` (`persistence = frames_present/frame_count`, `mean_area = mean(w*h)`, `corner_affinity` = quadrant in which the box CENTROID spends ≥ 0.8 of the track's frames AND `mean_area < 0.04`, else `None`; also `mean_cx`; `frame_w`/`frame_h` API-symmetry only — boxes normalized); `summarize(tracks, frame_count, frame_w, frame_h) -> TrackSummary` (dominant = highest persistence, tie-break LARGER mean_area, then smallest tid; persistent = persistence ≥ 0.6; facecam candidate = corner_affinity set AND persistence ≥ 0.8 AND mean_area < 0.04; side_by_side_pair = two persistent tracks on opposite sides of cx=0.5 with mean_area within 2x — best pair by combined persistence, ties smaller tid-sum, else None; zero tracks → empty summary, no crash)
- `tracking.py` constants: `CORNER_AFFINITY_MIN_FRACTION=0.8`, `CORNER_AFFINITY_MAX_AREA=0.04`, `PERSISTENT_THRESHOLD=0.6`, `FACECAM_PERSISTENCE=0.8`, `FACECAM_MAX_AREA=0.04`, `SIDE_BY_SIDE_MAX_RATIO=2.0`
- Contract: new `TrackSummary` in `clipper.models` (`dominant_track_id: int|None`, `persistent_track_ids: list[int]`, `facecam_candidate_track_ids: list[int]`, `side_by_side_pair: tuple[int,int]|None` — JSON round-trip tested). Judgment note (no-drift rule): `associate` returns `FaceTrack` with `persistence=0.0` / `corner_affinity=None` (consumers fill them via `track_stats`) — matches the card's `track_stats -> dict` API
- Tests `tests/test_tracking.py` (34, CPU-only, synthetic `FaceDetection`s — no GPU/I/O/detector/model files): single face smooth → one track, persistence 1.0; two faces side by side → two tracks + side_by_side detected; small corner face → correct quadrant (tl/tr/bl/br) + facecam candidate; large centered face → `corner_affinity=None`, not facecam; short occlusion ≤ gap → same track; long gap → new track; empty input / all-empty frames → empty summary no crash; determinism + stable first-appearance track_id ordering; 80% quadrant boundary (≥ vs <); high/low IoU threshold effects; dominant-track selection; `TrackSummary` model round-trip
- Acceptance: venv verified (`/home/rbilal/clipper/.venv/bin/python`); `python -m pytest -m "not gpu" -k "tracking" -v` → 34 passed; `python -m pytest -m "not gpu" -v` → **402 passed, 1 deselected** (the M6b GPU oracle; ~7 min wall); `python -m ruff check .` → All checks passed (8 style fixes in `tracking.py`/`test_tracking.py`) — NOTE: the earlier PI run left ruff dirty + docs un-updated + work uncommitted; all fixed and committed here
- Scope respected: NO layout decision / crop path / stage / stage script; NO M7; no changes to M0–M6b logic, constants, contracts or defaults (additive `TrackSummary` model + new pure module only); no new dependencies; no GPU/model in any CPU test

## M6d — Layout Decision and Crop Track Generation (Complete)
- Branch `m6d-layouts-croppath`; scope: PURE layout decision + crop-track math ONLY — **NO stage, NO stage script, NO wiring, NO render** (later M6/M7); M7 untouched; DRAFT ClipPlans unchanged (`layout=center_crop`, `crop_path=[]`, `status=pending_qc`); no new dependencies
- `docs/spec/m6.md` M6d section (decisions + judgment notes + test list)
- `src/clipper/layouts.py` (PURE — imports only `math` + `clipper.models`; no I/O / GPU / numpy / adapters): `decide_layout(summary, source_w, source_h) -> Layout` (precedence facecam > split_screen > face_track > center_crop; **no face is a NORMAL state → center_crop**; decision is geometry-free per the judgment note); `build_tracks(layout, summary, source_w, source_h, native_fps, duration_s, shot_boundaries, tracks) -> list[RegionTrack]` (card signature + REQUIRED final `tracks: list[FaceTrack]` param — judgment note: `TrackSummary` carries only ids, so the M6c `associate` output is needed for the EMA/centering math). Every track emits exactly `round(duration_s * native_fps) + 1` CLIP-RELATIVE keys at `0.0, 1/fps, 2/fps, …`; coordinates are SOURCE pixels, integers, inside the source; `w`/`h` constant per track. center_crop = one STATIC `main`, largest EXACT 9:16 integer window (`k = min(source_w // 9, source_h // 16)`, `w=9k, h=16k`); face_track = full-height window `w = int(round(h * 9/16))` (clamped `<= source_w` — pathological portrait case), x follows the dominant centroid target clamped to `[0, source_w - w]` with EMA `alpha = 1 - exp(-dt / EMA_TAU_S)`, central 20% dead zone, velocity clamp `|dx| <= 0.30 * w * dt`, HARD RESET at shot boundaries (event at the boundary time, no cross-cut ramp); split_screen = STATIC `top`/`bottom` on pair members' mean centroids; facecam = STATIC exact-9:16 `main` + STATIC `face` square (`round(max(mean face w,h) * 4.0)`) on the first (smallest-id) candidate's centroid. Validation: non-positive dims/fps and negative duration → `ValueError`; missing track for a required layout → `ValueError` naming layout + track id
- `layouts.py` constants: `EMA_TAU_S = 0.8`, `DEAD_ZONE = 0.20`, `MAX_PAN_FRAC_PER_S = 0.30`, `ASPECT = 9/16` (exact in binary FP), `FACECAM_ENLARGE = 4.0` (new — judgment note)
- Tests `tests/test_layouts.py` (23, CPU-only, synthetic `FaceTrack`/`TrackSummary` — matching the spec's test list): no faces → center_crop static exact-9:16; single still face → static face_track; moving face → in-bounds motion; EMA smoothing; dead-zone jitter ⇒ zero motion; velocity clamp; shot-boundary hard reset; split_screen top/bottom; facecam main+face; key count `round(duration*fps)+1` and `t[0] == 0.0` in ALL layouts (incl. 24fps/1.7s); int coords in bounds; decide_layout precedence; ValueError guards; determinism (byte-identical `model_dump_json`)
- Acceptance: venv verified (`/home/rbilal/clipper/.venv/bin/python`); `python -m pytest tests/test_layouts.py -v` → **23 passed** (full suite deferred per operator — last full green run: 402 passed + 1 GPU oracle deselected at M6c; M6d adds 23 tests, no other files touched); `python -m ruff check .` → All checks passed
- Scope respected: NO stage / stage script / detector→tracks→layout wiring / M7; no changes to M0–M6c logic, constants, contracts or defaults (new pure module + tests + spec section + progress notes only); no new dependencies; no GPU/model in any CPU test

## M6e — Layout Stage, Script, Benchmark (Complete — **M6 COMPLETE**)

- `docs/spec/m6.md` M6e section (decisions + judgment notes + test list)
- `src/clipper/stages/layout.py` — stage `layout`, `run_layout(job_id, cfg, conn, vision, detector, clip_id=None, forced_layout=None, frame_reader=None)`: requires `clip_plans.json` + `probe.json` + `shots.json` (each `schema_version == 1`, clean `StageError` names the missing artifact AND its producer milestone); source path from the `jobs` row. Per clip under `data/jobs/<job_id>/clips/<clip_id>/`: `vision.make_segment(...)` (960x540, `select_vision_fps(native_fps, cfg.faces.vision_fps_cap)`) → decode EVERY frame → `detector.detect(frame, t)` per frame (`t = index/fps`, clip-relative) → `associate` → `summarize` → `forced_layout` or `decide_layout` → `build_tracks(layout, summary, w, h, native_fps, duration, shot_bounds, tracks)` → `layout.json` (`ClipLayoutArtifact`, canonical `model_dump_json(indent=2)` + newline, `layout_source` auto/manual, `detector.name()`); ClipPlan updated with `layout` + `crop_path` ONLY (`main` track keys — `top` for split_screen; all other fields intact); `clip_plans.json` rewritten in full (in order) + `clips` rows upserted. Skip rule: DB `done` AND ALL scoped per-clip `layout.json` valid (`schema_version == 1`, matching `clip_id`). `queued → running → queued` on success; failure marks stage + job `failed` + clean `StageError` (stage row guaranteed on the error path). `detector.close()` ALWAYS — `finally`, success AND failure. Zero plans = valid success, detector NEVER invoked
- `scripts/layout_job.py`: `JOB_ID [--clip CLIP_ID] [--layout center_crop|face_track|split_screen|facecam] [--cpu-faces]`. Default = YuNet ONNX on GPU0 per `cfg.devices.vision` (loud failure, NO silent CPU fallback); `--cpu-faces` = cv2 CPU detector + LOUD printed warning; `--layout` forces layout (`layout_source="manual"`); prints per clip: clip_id, layout, face_track_count, detector, keyframe count, layout_source, elapsed seconds; exit 0 success / 1 clean error
- `scripts/bench_m6.py JOB_ID`: MANUAL GPU0 benchmark (GPU0 free, PI agent stopped). Timing wrappers (vision `make_segment` / frame decode / per-frame `detect`) + `nvidia-smi` GPU0 `utilization.gpu` + `utilization.encoder` sampled every 0.5s. Writes per-clip `bench.json`: `vision_segment_seconds, decode_fps, inference_fps, frames_processed, layout_seconds, total_seconds, detector, device, peak_gpu0_utilization, nvenc_session_seen, nvidia_smi_samples`. `nvenc_session_seen` = peak `utilization.encoder > 0` (nvidia-smi's NVENC-activity signal; direct session listing is not exposed). Attribution is POSITIONAL (stage processes clips in plan order: 1 vision call + 1 decode pass + N detect calls per clip). Summary table printed; exit 0/1; skipped/empty stage → exit 1 "nothing measured"
- Judgment notes (per no-drift rule, in `docs/spec/m6.md` M6e): `run_layout` gains ONE keyword-only optional `frame_reader` parameter (default = lazy cv2 `VideoCapture` over the segment; `FixtureVisionAdapter`'s stub is not cv2-decodable and tests must use ZERO GPU/ffmpeg — same pattern as the M6d `tracks` note; NOT written to any artifact); `build_tracks` called with its ACTUAL 8-arg signature (M6d-required trailing `tracks` — the M6e card's 7-arg example was stale); `stages.artifact_path` stores the clips DIRECTORY (informational; the M6e skip rule validates every scoped per-clip `layout.json`); `VisionAdapter`/`FaceDetector` injected (protocol-typed), never constructed inside the stage (M5 pattern); `stages.layout` imports NO cv2/onnxruntime/numpy at import time (lazy rule)
- `tests/test_layout_stage.py` (10, CPU-only: `FixtureVisionAdapter` + `FixtureFaceDetector` + injected fake frame reader + temp DB — NO GPU/ffmpeg/model/downloads, matching the card's list): per-clip `layout.json` + `clip_plans.json` rewrite + `clips` row upsert (auto `face_track`, `main` track, 121 keys @ `t[0]=0.0`, `detector` + `layout_source=auto` intact; other plan fields unchanged `pending_qc`; stage `done`, job `queued`, detector closed exactly once); no faces → static `center_crop` (identical geometry on all keys, exact 9:16 centered); forced layout → `layout_source="manual"`; `--clip` limits work to ONE clip (1 vision call; unknown clip → `StageError`); second run SKIPS (no re-render); `detector.close()` on success AND on a forced-layout build failure (stage + job `failed`); missing `clip_plans.json` / `probe.json` → `StageError` naming artifact + producer, job/stage `failed`; zero clips → valid success, detector NEVER invoked; `crop_path` `t` starts at `0.0`, clip-relative `[0, duration]`, int coords in source bounds, last key `t == duration`; determinism — byte-identical `layout.json` AND `clip_plans.json` across two independent runs
- Manual GPU runs still PENDING (not part of acceptance, per SKILL.md hardware rules): M6b verification (`bash scripts/install_models.sh` + `python scripts/faces_preflight.py`) and M6e benchmark (`python scripts/bench_m6.py <job_id>`) — both need GPU0 free + PI agent stopped (docs/spec/llm.md; docs/spec/m6.md decision 1)
- Scope respected: NO M7 (render / captions / final NVENC output); no changes to M0–M6d logic, constants, contracts or defaults (new stage module + 2 scripts + tests + spec section + progress notes only); no new dependencies; no GPU/model in any CPU test

## M7a — Caption Engine + Render Contracts (COMPLETE)
Branch `m7a-captions-contracts`. Scope: M7 decisions + config + contracts + PURE caption engine + manual font installer + CPU-only tests ONLY — **NO render adapters / stage / script** (M7b+). DRAFT ClipPlans untouched (`status=pending_qc`) —

- `docs/spec/m7.md` — fixed M7 decisions (GPU0-only NVDEC decode + NVENC encode; **no libx264 production path** — CPU render only behind explicit `cfg.render.cpu_render`/`--cpu-render`; GPU crop/scale/composite, libass burn + loudnorm are CPU; per-clip outputs `mezzanine.mp4/audio.m4a/captions.ass/final.mp4/thumbnail.jpg/render.json` under `data/jobs/<job_id>/clips/<clip_id>/`; final 1080x1920 native fps H.264 NVENC + AAC; `loudnorm I=-16:TP=-1.5:LRA=11`; clip-relative ASS captions; `center_crop` must render with `faces==0`). Judgment notes recorded (pre-cut clamp to t=0; long word takes a line to itself, never split; hook overlay separate style event, 2.5s, capped at clip duration, absent when empty; group-end = next group's first word start; `MezzanineInfo`/`ClipAudioInfo` carry `schema_version=1`)
- Config (backward compatible): `RenderConfig` + `mezz_cq=16`, `final_cq=19`, `nvenc_preset="p5"`, `hwaccel="cuda"`, `cpu_render=false` (`config.py` defaults + `config.yaml`); existing render keys untouched
- Contracts `src/clipper/models/render_artifacts.py` (re-exported from `clipper.models`; schema_version=1): `MezzanineInfo{path,width,height,fps,duration_s}`, `ClipAudioInfo{path,sample_rate,channels,duration_s}`, `RenderArtifact{clip_id, mezzanine_path, audio_path, captions_path, final_path, thumbnail_path, width, height, fps, duration_s, encoder, hwaccel, render_seconds}`
- `src/clipper/captions.py` (PURE: only `clipper.config` + `clipper.models`; deterministic): `words_to_ass(words, plan, cfg) -> str` — overlap select over `[plan.start, plan.end]` + clip-relative times (clamped ≥0); greedy LINE-AWARE grouping (<= `max_words_per_group` 4 words/group, <= `max_chars_per_line` 20 chars/line, <= `max_lines` 2 lines/group — provably no word dropped; long word takes a line to itself); min display `MIN_DISPLAY_S=0.6`; per-word `\kf` karaoke unsung yellow `&H00FFFF&` → sung white `&HFFFFFF&`; Caption style (font `cfg.captions.font`, size 88, Bold 1, Outline 4, Shadow 0, Alignment 2, margins 150/150, MarginV 450) + Hook top style (`HOOK_FONT_SIZE=72`, Alignment 8, MarginV `safe_zone_top` 220); hook event first `min(cfg.clips.hook_overlay_duration, duration)` s, only when non-empty; `PlayRes` from `cfg.render`; empty words → valid ASS, zero caption events
- Bugs found+fixed this pass (previously half-finished WIP): (1) old `_group_words` tracked a single never-wrapping line → groups carried more words than `max_lines×max_chars` could hold and `_pack_lines[:max_lines]` SILENTLY DROPPED words — rewritten as line-accurate grouping (groups = list of lines, no truncation); (2) group first/last-word index math for min-display end times; (3) 2 ruff errors in the WIP tests (E501, B017→`ValidationError`)
- `scripts/install_fonts.sh` (manual ONLY, never in tests): Montserrat-ExtraBold.ttf → `assets/fonts/`, skip-if-present, prints target path (mirrors `install_models.sh`)
- Tests (16 new, CPU-only, no GPU/ffmpeg/network/downloads): `tests/test_render_contracts.py` (6: round-trips, required-field `ValidationError`, re-exports, RenderConfig M7a defaults + pre-M7a keys intact) + `tests/test_captions.py` (14: header/styles/safe zones, clip-relative times incl. pre-cut clamped word, outside-range exclusion, grouping caps, line-fill + NO-DROP (all 6 long words present, 1/line), karaoke order+&H00FFFF&/&HFFFFFF&/&kftags, min display 0.6s, hook 2.5s/capped/absent-when-empty, empty-words event-free, byte-identical determinism, cfg-driven styling)
- Acceptance: venv verified (`/home/rbilal/clipper/.venv/bin/python`); `python -m pytest -m "not gpu" -v` → **456 passed, 1 deselected** (M6b GPU oracle); `python -m ruff check .` → All checks passed
- Scope respected: NO render adapters/stage/script, no ffmpeg; M0–M6 logic/constants/contracts/defaults untouched (additive config + new modules only); no new dependencies

## Current Status (updated for M7a)
M0, M1, M2, M3a, M3b, M4a, M4b, M5a, M5b, M5C-0 (audit), M5C-1 (selection pure), M5C-2 (cuts pure), M5C-3 (metadata pure), M5C-4 (selection stage), M5C-5 (clip_plans stage), M6a (vision segments + contracts), M6b (YuNet ONNX detector on GPU0), M6c (face tracking + track stats pure), M6d (layout decision + crop-track math pure), M6e (layout stage + `layout_job.py` + `bench_m6.py`), **M7a (caption engine + render contracts, pure)** complete. **M6 is COMPLETE**; **M7a is COMPLETE** — `docs/spec/m7.md` fixed M7 decisions (NVDEC/NVENC GPU0, no libx264 production, per-clip outputs, loudnorm, clip-relative ASS captions); additive config (`render.mezz_cq/final_cq/nvenc_preset/hwaccel/cpu_render`); contracts `MezzanineInfo`/`ClipAudioInfo`/`RenderArtifact` (schema_version=1); PURE `captions.words_to_ass` (clip-relative times, ≤4 words/≤20 chars/≤2 lines, min 0.6s display, `\kf` karaoke yellow→white, hook overlay 2.5s top style safe zones 150/220, deterministic, no word-dropping); `scripts/install_fonts.sh` (manual Montserrat-ExtraBold installer). 16 new CPU tests green, `pytest -m "not gpu"` = 456 passed (1 GPU oracle deselected), ruff clean. Next: **M7b+** (GPU render stage: mezzanine/audio/final NVENC, thumbnail, `render.json`). Pending manual GPU work (GPU0 free + PI agent stopped): M6b verification + M6e benchmark.

<!-- Previous status (M6c) is preserved above as per-milestone entries; this section is the single latest state. -->

## M7b — NVDEC/NVENC Mezzanine Render + Audio Extraction (COMPLETE)
Branch `m7b-gpu-mezzanine` (based on the M7a tip — M7a was complete on `m7a-captions-contracts`, NOT yet merged into `main`: main ended at the M6 closeout; branch = main + one commit, per "M7a complete"). Scope: `adapters/render.py` (protocol + FFmpeg/NVDEC-NVENC + Fixture + factory) + `scripts/render_preflight.py` + CPU-only tests — **NO compose (captions/final NVENC), NO thumbnail, NO render stage, NO stage script** (later M7). DRAFT ClipPlans untouched.

- `docs/spec/m7.md` M7b section (decisions + judgment notes + test list): `center_crop` STATIC path only in M7b (any other `Layout` → clean `MediaError`); exact 9:16 crop vf; GPU scale (`hwupload_cuda,scale_cuda=W:H:format=nv12`) preferred, CPU-scale fallback (`scale=W:H:flags=lanczos`, NO `-hwaccel`, **NVENC kept**, LOUD warning) ONLY when `scale_cuda` is absent; `cpu_render=True` = EXPLICIT debug only (no `-hwaccel`, CPU scale, `libx264 -crf cfg.render.crf` — the single sanctioned libx264 use, never implicit, double-loud); audio extraction verbatim (`-ss/-to/-i -vn -ac 2 -ar 48000 -c:a aac -b:a 192k`); outputs probed into M7a's `MezzanineInfo`/`ClipAudioInfo`; `scripts/render_preflight.py` (required: cuda hwaccel / h264_nvenc / ass filter — exit 1 on fail; `scale_cuda` = WARN-only)
- Judgment notes (in m7.md): `render_mezzanine` gains one keyword-only optional `native_fps` (default: probe SOURCE; `<=0` FAILS LOUDLY — no 30.0 guess); loudnorm is intentionally NOT in M7b extraction (belongs to later-M7 final compose, decision 6); mezzanine duration = ffprobe FORMAT duration; `scale_cuda` absence on this host's ffmpeg (observed: `scale_cuda`/`hwupload_cuda`/`ass` all present → preflight PASS)
- `tests/test_render_adapter.py` (22, CPU-only, `subprocess.run` mocked): GPU command (`-hwaccel cuda` + `h264_nvenc` + `scale_cuda=1080:1920:format=nv12`, `p5`/`vbr`/`cq 16`/`-r 30`/`-an`, input-seek order, NO libx264); non-center_crop + unknown layouts rejected; non-positive native fps rejected; audio command exact; scale_cuda preferred probed-contract test; CPU-scale fallback + NVENC + LOUD warning; native-fps source probe (`-r 29.97`) + unknown-fps clean fail; audio probed contract + duration fallback; ffmpeg rc!=0 / missing / timeout → clean `MediaError` (stderr tail); missing source; `cpu_render=True` loud+explicit factory + debug command shape; factory default/fixture/cfg-cpu/caching/singleton; fixture adapter valid contracts + placeholders + layout guard; protocol conformance
- Acceptance: venv verified (`/home/rbilal/clipper/.venv/bin/python`); `python -m pytest -m "not gpu" -v` → see AGENTS.md M7b progress; `python -m ruff check .` → All checks passed; `python scripts/render_preflight.py` → all required PASS (cuda, h264_nvenc, ass) + `scale_cuda` present → exit 0
- Scope respected: NO compose/thumbnail/stage/script; M0–M7a logic/constants/contracts/defaults untouched (additive adapter module + factory re-exports + script + tests + spec section only); no new dependencies; no GPU in any CPU test

## M7c — ASS Compose, loudnorm, NVENC Final + Thumbnail (COMPLETE)
Branch `m7c-compose-final` (from the M7b tip). Scope: M7c adapter methods (`compose_final`, `make_thumbnail`) + CPU-only tests ONLY — **NO render stage, NO stage script** (later M7). DRAFT ClipPlans untouched.
- `src/clipper/adapters/render.py` M7c (WIP recovered and completed this pass): `RenderAdapter` protocol gains `compose_final(mezzanine, audio, ass_path, dst, cfg) -> RenderArtifact` (PARTIAL: `clip_id`/`thumbnail_path` filled by the later-M7 stage) + `make_thumbnail(final, dst) -> str`; `FFmpegRenderAdapter` — `ass_filter_available()` (cached `ffmpeg -filters` probe, `ass` REQUIRED), `_require_caption_font()` (clean `MediaError` naming `assets/fonts/Montserrat-ExtraBold.ttf` + `bash scripts/install_fonts.sh`), `compose_command` (verbatim card command: `-i {mezz} -i {audio} -vf ass={ass}:fontsdir={assets/fonts} -af loudnorm=I=-16:TP=-1.5:LRA=11 -c:v h264_nvenc -preset {nvenc_preset} -rc vbr -cq {final_cq} -c:a aac -b:a 160k -movflags +faststart -shortest`), `compose_final` (input-exists + ass-filter + font checks BEFORE encode — no partial output; result probed for width/height/fps/duration; `encoder="h264_nvenc"`, `hwaccel=cfg.render.hwaccel`), `thumbnail_command` (verbatim: `ffmpeg -ss 1.0 -i {final} -vframes 1 {dst}`) + `make_thumbnail`; `FixtureRenderAdapter` M7c placeholders (valid PARTIAL artifact, no ffmpeg/GPU/font)
- Module constants (recorded in m7.md): `LOUDNORM_AAF = "loudnorm=I=-16:TP=-1.5:LRA=11"`, `CAPTION_FONT_NAME = "Montserrat-ExtraBold.ttf"`, `FONT_INSTALL_SCRIPT = "bash scripts/install_fonts.sh"`, `THUMBNAIL_SS = "1.0"`
- Tests: `tests/test_render_adapter.py` M7c additions (11, CPU-only, `subprocess.run` mocked, font path monkeypatched — no real font required): compose command carries `ass=…fontsdir=` + loudnorm + `h264_nvenc` with NO libx264, exact `aac 160k`/`+faststart`/`-shortest`, cfg-driven `final_cq`/`nvenc_preset`; `compose_final` valid PARTIAL `RenderArtifact` (probed 1080x1920@30/15.02s, `clip_id`/`thumbnail_path` empty, `render_seconds >= 0`); missing font → clean error naming the font + `install_fonts.sh`; missing `ass` filter → clean error, encode never attempted; each missing input (mezzanine/audio/captions) fails cleanly naming it; thumbnail command exact + single invocation + return path; missing final fails cleanly; fixture compose/thumbnail placeholders + contracts
- Acceptance: venv verified (`/home/rbilal/clipper/.venv/bin/python`); `python -m pytest tests/test_render_adapter.py -v` → 33 passed (22 M7b + 11 M7c); `python -m ruff check .` → All checks passed; full suite per AGENTS.md M7c progress
- Scope respected: NO render stage / stage script; M0–M7b logic/constants/contracts/defaults untouched (additive adapter methods + protocol surface + tests + spec sections); no new dependencies; no GPU/network/font downloads in any CPU test

## M7d — Render Stage + Script (center_crop, end to end) (COMPLETE)
Branch `m7d-render-stage` (from the M7c tip — M7a–M7c are on `m7c-compose-final`, NOT yet merged into `main`: main ended at the M6 closeout; branch = main + M7a + M7b + M7c, per "M7a–M7c complete"). Scope: render STAGE + STAGE SCRIPT + CPU-only tests. `face_track`/multi-region rendering NOT started.

- `src/clipper/stages/render.py`: `run_render(job_id, cfg, conn, render: RenderAdapter, clip_id=None, cpu_render=False)` — stage `render`; adapter INJECTED (never constructed; M6e pattern); requires `clip_plans.json` + `words.json` + `probe.json` (all schema_version=1, clean `StageError` names artifact + producer) + per-clip `clips/<cid>/layout.json` (M6e, `clip_id` match validated); per clip: `render_mezzanine(..., native_fps=probe.fps)` → `mezzanine.mp4`, `extract_audio` → `audio.m4a`, PURE `captions.words_to_ass` → `captions.ass`, `compose_final` → `final.mp4`, `make_thumbnail` → `thumbnail.jpg`, PARTIAL `RenderArtifact` + `clip_id`/`thumbnail_path` filled → `render.json` (canonical); `ClipPlan.status="rendered"`, `clip_plans.json` rewritten in full (order intact), `clips` rows upserted; skip = DB `done` AND scoped `final.mp4` + valid `render.json` (summary read back from `render.json`); job queued→running→queued / failed+clean `StageError` (non-StageError wrapped, retry re-runs); zero plans = VALID success (adapter NEVER invoked, re-run skips); `cpu_render=True` → LOUD `CPU_RENDER_WARNING` at stage entry (decision 2); `center_crop` static path with `faces==0` works (decision 8)
- `scripts/render_job.py JOB_ID [--clip CLIP_ID] [--cpu-render]`: default GPU path (`get_render_adapter(cfg)`); `--cpu-render` prints LOUD warning + forwards explicit flag; per-clip print (clip_id, final path, duration, WxH @ fps, encoder, render_seconds); zero clips = VALID; skip note; exit 0/1
- `stages/__init__.py` re-exports `run_render`; judgment notes + test list recorded in `docs/spec/m7.md` M7d
- Tests: `tests/test_render_stage.py` (12, CPU-only, `FixtureRenderAdapter` + temp DB — no GPU/ffmpeg/fonts) + `tests/test_render_job.py` (3, factory patched)
- Scope respected: NO dynamic face_track / multi-region layout rendering (later M7); M0–M7c logic/constants/contracts/defaults untouched (new stage module + script + re-export + tests + spec section only); no new dependencies; no GPU in any CPU test
- **Remaining M7 (STOPPED here per card):** dynamic layout rendering (`face_track`/`split_screen`/`facecam` tracking + multi-region composite)

## M7e — Dynamic face_track Crop via sendcmd (COMPLETE)
Branch `m7e-dynamic-facetrack` (from the M7d tip — M7a–M7d are on `m7d-render-stage`, NOT yet merged into `main`: main ends at the M6 closeout; branch = main + M7a…M7d, per "M7d complete"). Scope: PURE sendcmd crop-path generator + `face_track` mezzanine path in the render adapter + CPU-only tests. NO split_screen / NO facecam rendering (later M7).
- `src/clipper/render_paths.py` (PURE, `clipper.models` only): `crop_cmd_from_path(crop_path, fps) -> str` — one `{t} crop x {x}, crop y {y};` line per key in order (dense keys allowed, clip-relative `t`), t=0 initial command required as first line; `ValueError` on `fps<=0` / empty path / first key `t!=0`; `CROP_CMD_FILENAME="crop.cmd"`
- `adapters/render.py`: `mezzanine_command` face_track branch — vf `sendcmd=f={crop.cmd},crop=w={w}:h={h}:x={x0}:y={y0}` (+ GPU `hwupload_cuda,scale_cuda=1080:1920:format=nv12` preferred; CPU-scale fallback keeps NVENC + LOUD warning; `split_screen`/`facecam` still clean-error as unimplemented); `render_mezzanine` verifies `sendcmd`+`crop` filters via cached `ffmpeg -filters` (clean `MediaError` naming the missing filter, NO encode) and writes `crop.cmd` BESIDE the mezzanine before running; empty/bad `plan.crop_path` → clean `MediaError`; fixture adapter accepts `face_track` (placeholder `crop.cmd` + mezzanine, validates path, still rejects split/facecam)
- Stage (`stages/render.py`) and `render_job.py` UNCHANGED — the injected adapter now renders `face_track` plans (M6e `crop_path` main-track keys) with the existing M7d flow unchanged
- Tests: `tests/test_render_paths.py` (9, pure) + `tests/test_render_adapter.py` (9 new face_track, existing center_crop tests untouched) + `tests/test_render_stage.py` (`test_non_center_crop_layout_fails_cleanly` → split_screen; new `test_face_track_layout_renders_cleanly`)
- Judgment notes (per no-drift rule, in `docs/spec/m7.md` M7e): crop.cmd name fixed (`crop.cmd` beside the mezzanine, `CROP_CMD_FILENAME`); `w/h/x0/y0` = first (t=0) key; `sendcmd` filter availability is REQUIRED for face_track (loud failure mirrors the M7c `ass` rule, decision 2); sendcmd timestamp lines use `%g` key timestamps (clip-relative, verbatim from the M6d grid)
- Acceptance: venv verified (`/home/rbilal/clipper/.venv/bin/python`); full `python -m pytest -m "not gpu" -v` → 524 passed, 1 deselected (GPU); `python -m ruff check .` → All checks passed
- Scope respected: NO split_screen / facecam rendering; M0–M7d logic/constants/contracts/defaults untouched; no new dependencies; no GPU in any CPU test

## M7f — Multi-Region Render Paths (split_screen / facecam) + Bench Proof (COMPLETE)
Branch `m7f-multiregion-bench` (from the M7e tip `2d0cacb` — M7a–M7e are on `m7e-dynamic-facetrack`, NOT yet merged into `main`: branch = main + M7a…M7e + M7f). Scope: `split_screen` + `facecam` mezzanine render paths in the render adapter + `scripts/bench_m7.py` (bench proof: timing + nvidia-smi GPU0 sampling) + this spec section + CPU-only mock-subprocess tests. **M7 is COMPLETE after M7f** (M8 = QC UI + posting).
- `src/clipper/adapters/render.py` M7f: `split_screen` = M6d/M6e `top`/`bottom` region tracks (static t=0 keys) cropped → each scaled **1080x960** → `vstack=inputs=2` → 1080x1920; `facecam` = `main` track → **1080x608** TOP band + `face` track aspect-fit (even dims) into the **1080x1312** bottom band with BLURRED FILL (`force_original_aspect_ratio=increase` + `crop=1080:1312` + `boxblur=8:1.5` + `overlay=(W-w)/2:(H-h)/2`) when the aspect differs → `vstack` → 1080x1920 (608+1312=1920); filter_complex graphs (`split_screen_graph`/`facecam_graph`), per-band `hwupload_cuda,scale_cuda` preferred — CPU-scale fallback RETAINS `h264_nvenc`, drops `-hwaccel`, LOUD warning (M7b decision 2); composite is CPU (no GPU filter_complex composite); no tracks / missing role / empty track → clean `MediaError` naming role + M6e producer; `RenderAdapter.render_mezzanine` gains optional `tracks: list[RegionTrack] | None`
- Stage (`stages/render.py`): passes `layout_art.tracks` (M6e `layout.json`) into `render_mezzanine`; `render_job.py` unchanged; center_crop/face_track/`sendcmd` flows untouched
- `scripts/bench_m7.py JOB_ID`: M7d stage run with a per-call timing wrapper (`render_mezzanine` + `compose_final` seconds, one per clip, in plan order) + 0.5s `nvidia-smi` GPU0 poller (`utilization.gpu`, `utilization.encoder`=NVENC); per-clip `bench.json` EXACTLY `clip_id`, `mezzanine_seconds`, `compose_seconds`, `total_seconds`, `decode_fps`, `encode_fps`, `output_fps`, `frames_processed` (final.mp4 `nb_read_frames`, duration×rate fallback), `peak_gpu0_util`, `nvenc_session_seen`, `encoder`, `hwaccel` + summary table; exit 0/1; MANUAL (GPU0 free + PI agent stopped; P100s never involved)
- Tests: `tests/test_render_adapter.py` (split/facecam command shapes — two crops + vstack; main + face + blurred fill; **no libx264 in any production command**; GPU `scale_cuda` bands; CPU-fallback keeps NVENC + LOUD warning; missing-tracks/role clean `MediaError`; fixture split/facecam placeholder + BYTE-identical repeat determinism; old "unimplemented layout" test re-pointed at unknown layouts), `tests/test_bench_m7.py` (5: bench.json field set/types/values + determinism + multi-clip positional slicing + clean `main()` exits), `tests/test_render_stage.py` (layout.json split/facecam WITH tracks renders end-to-end via fixture adapter; WITHOUT tracks still fails cleanly)
- Judgment notes (in `docs/spec/m7.md` M7f): `-hwaccel` (NVDEC) present only on GPU scale path — CPU-scale fallback drops both scale_cuda and `-hwaccel` per fixed M7b decisions; region geometry constants `SPLIT_REGION_HEIGHT=960`, `FACECAM_MAIN_HEIGHT=608`, `FACECAM_BLUR`; face band fit keeps region aspect (no distortion) — `min(1080/w, 1312/h)` scaling + even dims; blurred fill only when face-region aspect ≠ band aspect
- Acceptance: venv verified (`/home/rbilal/clipper/.venv/bin/python`); `python -m pytest -m "not gpu" -v` → 541 passed, 1 deselected; `python -m ruff check .` → All checks passed; `scripts/bench_m7.py --help` exits cleanly; bench proof = MANUAL (GPU0 free + PI agent stopped)
- Scope respected: NO QC UI/posting (M8); no new dependencies; M0–M7e logic/constants/contracts/defaults untouched (additive M7f branches + protocol kwarg + stage wiring + script + tests + spec sections only); no GPU in any CPU test

**Current status: M0–M7 COMPLETE (M7a+M7b+M7c+M7d+M7e+M7f) — 541 CPU tests green (`pytest -m "not gpu"`), ruff clean; M7b+M7f fixed decisions honored (NVDEC/NVENC GPU0, no libx264 in any production command, per-clip outputs, loudnorm, clip-relative ASS, split/facecam composites). Pending MANUAL GPU work (GPU0 free + PI agent stopped): M6b verification (`bash scripts/install_models.sh` + `python scripts/faces_preflight.py`), M6e benchmark (`python scripts/bench_m6.py <job_id>`), M7f benchmark proof (`python scripts/bench_m7.py <job_id>` — the required M7f bench table). STOP after M7f — next milestone M8 (QC UI + posting).**

## M7g — Caption `Dialogue:` Event-Tag Case Fix (COMPLETE)
Branch `m7g-captions-dialogue-case` (from the M7f tip `faf3c91`). Real-render regression found by the user on job `7d187d98…aa2d1155`: **no subtitles in any `final.mp4`** despite fully populated `captions.ass`. Root cause: `words_to_ass` emitted event lines as `dialogue:` (lowercase) — libass (ffmpeg 4.4.2) silently drops any event line not spelled exactly `Dialogue:` (empirically proven: same file grey 11 kB PNG vs `sed`-fixed 73 kB PNG with visible text; only the tag case differed). Fix: two event literals in `src/clipper/captions.py` → `Dialogue:`; `tests/test_captions.py` helper → `"Dialogue:"`; NEW regression test `test_event_lines_use_spec_conformant_dialogue_tag` (presence of `Dialogue:` lines + absence of lowercase `dialogue`). No other caption format change. Stale job `captions.ass` artifacts regenerate on re-render. Acceptance: 542 passed, 1 deselected (`pytest -m "not gpu" -q`); ruff clean. Detail: `docs/spec/m7.md` M7g.

## M6f — Face-Stabilized Center Crop (`face_follow`) (COMPLETE)
Branch `m6f-face-follow` (from the M7g tip `ca02781`), user request 2026-11-25. Job `7d187d98…aa2d1155` (TED video) clips all fell to `center_crop`: YuNet best score/frame ~0.51 < detector bar 0.6 ⇒ zero detections ⇒ no tracks. M6f adds layout value `face_follow` (the M7e dynamic `sendcmd`+`crop` path, M6d full-height window) selected when a dominant face exists BELOW the `face_track` 0.6 persistence bar: new bar `faces.follow_persistence_min` default 0.3, enable `faces.face_follow_enabled` default true. Precedence: facecam > split > face_track(≥0.6) > **face_follow** > center_crop. More responsive "subtle" pan law: `FOLLOW_EMA_TAU_S 0.5` / `FOLLOW_DEAD_ZONE 0.10` / `FOLLOW_MAX_PAN_FRAC_PER_S 0.40` (old recorded: face_track 0.8/0.20/0.30 — table in m6.md M6f). Faceless `face_follow` (forced) → static centered full-height window, never raises (M6f-J1). `face_track` behavior unchanged (refactor to shared `_build_face_track` helper with law parameters; pinned regression test). Detection bar stays 0.6 global default (conservative, general content); `scripts/layout_job.py --score-threshold` per-run override (M6f-3; the TED video needs 0.5 to see the face at all). Spec: m6.md M6f (M6f-1..3, M6f-J1) + contracts.md (Layout + TrackSummary.dominant_persistence). Acceptance: **560 passed, 1 deselected** (`pytest -m "not gpu" -q`); ruff clean. Real run (GPU0 free + PI agent stopped): `python scripts/layout_job.py 7d187d989c2b453f838048b1aa2d1155 --score-threshold 0.5` → expect `layout: face_follow`.

## M7h — Caption karaoke word-duplication fix (COMPLETE — 2026-11-25)
Branch `m7-caption-fix-tracking-debug` (from the M6f tip `a31f516`). Real-render regression (user, job `7d187d98…aa2d1155`): every caption word doubled with NO space (`Oh,Oh, there'sthere's`). Root cause: the M7a karaoke format emitted each word twice per event — ASS format tags do not consume text, so both copies render (empirically proven: minimal ASS pair on solid background — plain `Hello` 283px wide, old doubled format 581px, fixed format 283px; the old style's secondary was red, so un-highlighted copies rendered red). Fix: each word once as `{\kf<cs>}<word>`; karaoke colors on the Caption style — primary white (sung), secondary yellow (unsung). Spec: `docs/spec/m7.md` M7h-1 (old values recorded). Tests: 3 doubled-format assertions corrected + NEW `test_karaoke_word_emitted_once_m7h`. Acceptance: **571 passed, 1 deselected**; ruff clean. Stale per-clip `captions.ass` regenerate on re-render.

## M6g — Track bridging (COMPLETE — 2026-11-25)
Branch `m7-caption-fix-tracking-debug`. "Lose tracking mid-clip" after shot/zoom changes: with detections spotty (TED stage: best face score ~0.50, 0–5 boxes/frame @0.5; 0 @0.6), `associate(max_gap_frames=3)` finalizes a track after 100ms dropout; following only the dominant track froze the crop mid-clip. Fix: pure `tracking.bridge_tracks` (gap ≤ 1.0s, centroid ≤ 0.30, no overlap; nearest-then-tid; earliest id kept) wired between `associate` and `summarize`/`build_tracks` in `stages/layout.py`; constants `BRIDGE_MAX_GAP_S=1.0`, `BRIDGE_MAX_CENTROID_DIST=0.30`. A split speaker (2×0.4) now counts as one 0.8-persistent track → `face_track` where only `center_crop`/`face_follow` did. Spec: `docs/spec/m6.md` M6g-1. Tests: 11 new in `tests/test_tracking.py` (incl. associate→bridge→summarize integration). Acceptance: **571 passed, 1 deselected**; ruff clean.

## M8a — Worker Stage Plan + Report Contracts (COMPLETE)
Branch `m8a-stage-plan` (created from the current tip `c689ab7` on `m7-caption-fix-tracking-debug`, which carries M7 complete — `main` ends at the M6 closeout, same "branch from main" precedent as M7b–M7g; flagged in the task report). Scope: M8 spec + plan contracts + DB helpers ONLY — **NO worker loop, NO CLI run/status, NO watch folder, NO systemd, NO M9 UI, NO M10 posting**.
- `docs/spec/m8.md` — M8 decisions: orchestrates EXISTING M1–M7 stages (no reimplementation); one job at a time, no concurrency; the 9 coarse stages (prep: ingest/probe/proxy/audio; transcribe: transcribe/sentences; analyze: shots/silence/energy; candidates; scoring; selection; clip_plans; layout; render); coarse skip only when all required fine-grained stages done + artifacts exist + schema_valid; job states queued→running→awaiting_qc (≥1 clip) / done (zero clips) / failed; failure marks current fine stage + job failed and STOPS; retry only explicit `--retry` (reset failed→pending); per-job `report.json` (timings/artifacts/clip count/errors); user's main Ollama (11434) never modified; LLM stages use the existing ephemeral `managed_ollama` runtime; GPU stages on GPU0 (SKILL.md)
- Contracts (`src/clipper/models/worker_artifacts.py`, re-exported from `clipper.models`, mirrored in `docs/spec/contracts.md`): `StageReport{name, required, state, started_at, finished_at, artifact_paths, error}` (embedded — no own schema_version, M8a-J4) + `JobReport{schema_version=1, job_id, state, clip_count, stages, started_at, finished_at, error}`
- `src/clipper/worker_plan.py` (PURE — plan data + sqlite/JSON reads only): `StageSpec{name, required: tuple, artifacts: tuple}`, `STAGE_PLAN` (exact order), `required_artifacts(stage_name)` (ValueError on unknown/fine-grained names), `is_coarse_done(conn, job_id, spec)`, `next_coarse_stage(conn, job_id)`, `failed_fine_stages(conn, job_id)` (pipeline order), `DONE_STATES={"done","completed"}` (M8a-J1: M1/M2 write `completed`, M3+ `done` — both accepted instead of touching completed milestones); trust the DB row's recorded `artifact_path` (M8a-J2; JSON artifacts must parse with `schema_version==1`); layout/render coarse artifact = the `clips/` directory (M8a-J3)
- `src/clipper/db.py` additive module-level helpers (take an open connection; `Database` class + v2 migration untouched; **migration v3**: new `job_reports(job_id PK, report_json, updated_at)` table): `get_job`, `list_jobs(state=None)`, `next_queued_job` (oldest queued — one job at a time), `set_job_state`, `set_stage_state` (upsert; running keeps `started_at`; done/completed/failed stamp `finished_at`; pending cleanly resets; idempotent), `reset_failed_stages` (failed→pending only, job-scoped, returns count), `write_job_report` (canonical `model_dump_json(indent=2)` upsert; the per-job `report.json` FILE belongs to the later worker step — M8a-J5)
- Tests (40 new, CPU-only, temp DB — no GPU/network/LLM): `tests/test_worker_plan.py` (plan order exact, required stage/artifact maps, required_artifacts ValueError, coarse done with done/`completed`/missing stage row/missing artifact/schema_version=2/non-JSON artifacts, next_coarse_stage skips completed + None when all done + re-check when artifact vanished, failed_fine_stages failed-only + pipeline order + job-scoped) + `tests/test_worker_contracts.py` (StageReport/JobReport round-trip, defaults, required-field failures, schema_version=1, zero-clip success shape, re-exports) + `tests/test_db_helpers.py` (get_job/list_jobs/next_queued_job, set_job_state idempotent, set_stage_state lifecycle + pending reset, reset_failed_stages failed-only-not-done + job-scoped + idempotent, write_job_report round-trip + upsert-one-row)
- Acceptance: venv verified (`/home/rbilal/clipper/.venv/bin/python`); `python -m pytest -m "not gpu"` → see AGENTS.md M8a entry; `python -m ruff check .` → All checks passed
- Scope respected: NO worker loop, NO CLI run/status, NO watch folder, NO systemd, NO M9/M10; M0–M7 logic/constants/contracts/config defaults untouched (additive contracts + pure plan module + DB helpers + tests + docs only); no new dependencies

**Current status: M0–M7 COMPLETE + M8a (worker stage plan + report contracts + DB helpers) complete — M8a delivered the spec, StageReport/JobReport contracts, the pure STAGE_PLAN, and the idempotent job/stage DB helpers; the worker loop is the next M8 step. See AGENTS.md M8a entry for acceptance counts.**

## M8b — Worker Loop + CLI (COMPLETE)
Branch `m8b-worker-loop` (from `main` tip `9d20df9`, carrying M8a). Scope: worker loop over the M8a `STAGE_PLAN` + CLI `run`/`status`/`ls`/`report` + per-job `report.json` file. Per card: NO real M1–M7 stage wiring yet (M8c), NO watch folder, NO systemd, NO M9/M10; `ingest` stays functional; `approve`/`reject`/`rerender`/`export` remain M9 stubs.
- `src/clipper/worker.py` (rewritten from the M0 stub): `StageRunner` protocol (`run(job_id, cfg, conn) -> None`) + `FakeStageRunner` (tests only); `WorkerError`; `worker_lock` — non-blocking `flock` on `data/run/worker.lock` (contended lock → `WorkerError`; "one job at a time" holds across processes); `run_job(job_id, cfg, conn, runners, retry=False)` — clean error on unknown job / missing runner; `retry=True` = `db.reset_failed_stages` ONLY (failed fine stages → `pending`, done stages/artifacts untouched); job → `running`; coarse stage skipped only when `worker_plan.is_coarse_done`, else its runner runs; failure marks the in-flight coarse `StageReport` + first non-done fine stage `failed` (never overwriting a runner's own marking), job `failed`, `report.json` + `job_reports` written, clean `WorkerError` raised, later stages never start; success: `clip_count` from `clips` → job `awaiting_qc` (≥1 clip) / `done` (zero clips, valid); `report.json` file + `db.write_job_report` (M8a-J5); lock always released
- `run_next(cfg, conn, runners, loop=False, poll_s=2.0)` — oldest `queued` job once (None when empty); loop mode polls every `poll_s` until stopped, each job through the lock (never two concurrently)
- `src/clipper/cli.py`: `run JOB_ID [--retry]` / `run --next [--loop] [--poll S]` (mutually exclusive; runner hook `_stage_runners(cfg)` raises a clean M8c-pending `WorkerError` — per card "run uses FakeStageRunner only in tests; real wiring comes M8c"); `status JOB_ID` (job state + 9 coarse stages with fine `name=state` bits); `ls [--state STATE]`; `report JOB_ID` (report.json path + summary, DB `job_reports` fallback)
- Tests (9 new, CPU-only, fakes + temp DB): exact plan order via a shared call recorder; completed coarse stages skipped + reported `skipped`; failure → job/stage `failed` + report.json error + `WorkerError` + later runners untouched; retry re-runs ONLY the failed stage (done stage runner untouched); zero clips → `done` vs clips row → `awaiting_qc`; lock held → `WorkerError`, job not started, lock reusable; `run_next` oldest-first then `None`; CLI `run`/`status`/`ls`/`ls --state`/`report`/`run --next` (incl. "No queued jobs", failing runner exit 1 + job failed, JOB_ID+`--next` exit 1) via `typer.testing.CliRunner` with fakes injected into `clipper.cli._stage_runners`
- Acceptance: **620 passed, 1 deselected (M6b GPU oracle), `pytest -m "not gpu"`, 1539.98s wall**; `ruff check .` → All checks passed. See AGENTS.md M8b entry.

**Current status: M0–M7 COMPLETE + M8a + M8b complete — worker loop + CLI run/status/ls/report shipping with injected runners; M8c (real M1–M7 stage wiring) is next. See AGENTS.md M8b entry for acceptance counts. OPEN M9 design decisions recorded pre-spec in `docs/spec/m9.md` (per-clip caption override channel, manual cut trims, font inventory, selection-control surface, rerender-vs-retry boundary, metadata regen, stack/deps) — PENDING USER DECISION; none may be implemented before a numbered m9-xN spec decision records the choice.**

## M8c — Real M1–M7 Stage Wiring (COMPLETE)
Branch `m8c-real-wiring` (from the M8b tip `a8ea706`, carrying M7+M8a+M8b). Scope per card: wire the REAL M1–M7 stage functions into the M8b worker loop via the `_stage_runners` hook. Per card: NO watch folder/systemd, NO M9/M10, NO new dependencies, CPU-only tests, NO M0–M7 logic/constant/contract/config changes, no `docs/spec/gpu.md`; grounding rule — repo evidence beat the card where they conflicted (M8c-J1).
- `src/clipper/worker_stages.py` (NEW): `CoarseRunner` (M8b `StageRunner` protocol: `run(job_id, cfg, conn) -> None`) + one thin wrapper per coarse stage calling EXACTLY ONE existing stage function (no reimplementation): `prep` → `ingest.run_ingest(source, client, niche, cfg, conn, media)`; `transcribe` → `transcribe.run_transcribe(job_id, cfg, asr)` (**no `conn` — M8c-J1**); `analyze` → `analyze.run_analysis(job_id, cfg, conn, media, scenes)`; `candidates` → `candidates.run_candidates(job_id, cfg, conn)`; `scoring` → `score.run_scoring(job_id, cfg, conn, client)` under ONE `managed_ollama` (torn down on success AND failure; client from the yielded base_url — `scripts/score_job.py` shape); `selection` → `select.run_selection_stage(job_id, cfg, conn)` (NEVER enters the managed runtime — M5 rule); `clip_plans` → `select.run_clip_plans_stage(job_id, cfg, conn, client)`; `layout` → `layout.run_layout(job_id, cfg, conn, vision, detector)`; `render` → `render.run_render(job_id, cfg, conn, render)
- `STAGE_RUNNERS` keyed by the EXACT `STAGE_PLAN` names/order; `cli._stage_runners` returns it (M8b "M8c-pending" error gone); fake-injection seam unchanged. LLM routing per m8.md/M8 decision 9: scoring always under ONE managed runtime; clip_plans only when ≥1 selected (count from `selection.json` decisions — M8c-J3), zero selected → `client=None` + runtime never entered; managed `LLMError` → warn + re-run `client=None`, job never fails (M5C-5 rule); selection/layout/render never enter it; `manage_runtime=false` untouched (main Ollama 11434 never modified). Runners never self-lock / spawn / subprocess / env-mutate — the M8b loop is the only gate; `prep` refuses a different returned job id (clean error, job failed)
- Tests (23 new, CPU-only, factories + managed_ollama + stage functions all monkeypatched): runner-map identity/protocol; per-runner exact call signatures; prep job-id discipline; scoring managed-runtime enter/exit exactly once (incl. on stage failure); selection/layout/render never enter; clip_plans zero-selected/selected/managed-fallback branches; runner hygiene (no `fcntl`/`worker_lock`/`subprocess`/`multiprocessing`/`run_job(` in source; patched `worker_lock` to raise + real runner call works); M8b loop E2E with the REAL map — failure → `WorkerError` + job `failed` + coarse/fine `failed` rows + `report.json` + later stages untouched; zero-clip E2E → job `done`, all 9 exactly once, runtime entered exactly once (scoring), `clip_plans` `client=None`; retry resets ONLY the failed fine stage, `done` stages skipped; CLI `run` default real map (exit 0, `state: done`) + fake seam intact
- Judgment notes recorded in `docs/spec/m8.md`: **M8c-J1** card proposed `run_transcribe(job_id, cfg, conn, asr=...)` — repo signature has NO `conn`, wiring follows the repo; **M8c-J2** the interrupted WIP defined plain-function runners while the M8b loop calls `runner.run(...)` — wrapped in `CoarseRunner` objects (the WIP would have crashed); **M8c-J3** selected-count from `selection.json` (no new DB column)
- Acceptance: **643 passed, 1 deselected (M6b GPU oracle), `pytest -m "not gpu"`, ~26 min wall**; `ruff check .` → All checks passed. CLI smoke (temp dir): `ls` exit 0; `run --next` no queued jobs → clean "No queued jobs". See AGENTS.md M8c entry.
- OPEN ISSUE (pre-existing, M0 code — NOT changed by M8c) — **FIXED 2026-11-27 on `fix-m0-db-init-m5-faces-import-test`**: fresh `Database(cfg)` init cost ~10s on this host (`init_db` held the WAL write lock while `set_schema_version` committed from a second connection; both version writes hit the 5s busy timeout, swallowed by `except: pass`; version row never recorded → retried every init). Fixed by recording migrations on `init_db`'s own connection; fresh init now ≈0.02s and records version 3. Card: `docs/spec/cards/m0-db-init-timeout.md`.
- TEST-ISOLATION QUIRK (pre-existing, M5 test — NOT changed by M8c) — **FIXED 2026-11-27 on `fix-m0-db-init-m5-faces-import-test`**: `tests/test_faces.py` used to pop `sys.modules["clipper.adapters"]` (the PARENT package) and re-import mid-suite, so a string-targeted `monkeypatch.setattr("clipper.adapters.media.get_adapter", ...)` broke for every later test file (bit the first M8c full-suite run: 16 failures, zero in isolation). The test now pops/restores only the leaf modules and never the parent. M8c tests already patch the exact module objects `clipper.worker_stages` bound at import — immune; M9 tests should do the same. Card: `docs/spec/cards/m5-faces-import-hygiene-test.md`.

**Current status: M0–M8 COMPLETE (M8a + M8b + M8c) — `clipper run JOB_ID` now drives the real M1–M7 pipeline through the M8b worker loop (one job at a time; managed ephemeral Ollama only for scoring + selected clip_plans; GPU0 adapters unchanged). 643 passed, 1 deselected (M6b GPU oracle) CPU tests green (`pytest -m "not gpu"`), ruff clean. The two pre-existing issues recorded here (M0 db-init timeout, M5 faces import-hygiene test) were FIXED 2026-11-27 — `docs/spec/cards/m0-db-init-timeout.md` + `docs/spec/cards/m5-faces-import-hygiene-test.md`. NEXT: **M9 design decisions RECORDED 2026-12-01** (`docs/spec/m9.md` `## Decisions`, authoritative — m9-1 … m9-11; contract mirror in `docs/spec/contracts.md`; new deps fastapi/uvicorn/jinja2 + vendored HTMX approved, not yet installed). NOT BUILT — the M9 task card is next and must follow those numbered decisions. Watch folder/systemd remain explicitly deferred.**

## M9a — M9 Contracts + Data Assets (COMPLETE — 2026-12-02)
Branch `m9a-contracts-assets` (from `main` `74dcaa9`, carrying M0–M8 + the authoritative M9 decisions m9-1 … m9-11 in `docs/spec/m9.md` + the M9 contract mirror in `docs/spec/contracts.md`). Scope per card: pydantic models + JSON assets, CPU-only tests; **NO resolution logic, NO I/O, NO web, NO new dependencies, STOP after M9a**.
- `src/clipper/models/m9_models.py` (NEW): `CaptionOverrides` (20 optional knobs, `extra="forbid"`, bounds: size 40–160, margin_v 0–900, margin_l/r 0–400, safe_top 0–600, safe_right 0–400, max_words 1–8, max_line_chars 8–40, max_lines 1–3, outline/shadow 0–8, `burn_in` `full|captions_only|none`, `safe_zone_platform` `tiktok|shorts|reels|none`, ASS-colour regex on `primary`/`highlight`), `LayoutOverrides` (`extra="forbid"`; score_threshold 0.1–0.95, face_follow_enabled, follow_persistence_min 0.0–1.0), `ResolvedCaption`/`ResolvedLayout` (concrete values + `sources` field→`config|preset|job|clip` — the m9-9 "values + per-key source layer"), `StylePreset`, `JobOverrides`, `FontEntry`/`FontInventory`, `RenderVersion` (version `n` starts at 1, NOT an epoch timestamp; dirty set; resolved snapshot typed per the card's literal wording)/`RenderHistory`
- `src/clipper/models/__init__.py`: `ClipPlan` + 7 additive optional fields (`caption_overrides=None`, `layout_overrides=None`, `manual_start=None`, `manual_end=None`, `forced=False`, `force_reason=None`, `style_id=None`) — **no existing field renamed/removed**; old ClipPlan JSON still parses (test-pinned); `ClipPlansArtifact.schema_version` default stays 1; all 10 models re-exported from `clipper.models`
- `assets/safe_zones.json`: `tiktok` = {margin_v 450, safe_top 220, safe_right 150} — **verified against `CaptionsConfig` defaults + `captions.py` (margin_l = margin_r = safe_zone_right = 150, M7a)**, `none` = zeros; `shorts`/`reels` stay undigitised (rejected by the later resolver with "platform preset not installed", m9-11)
- `assets/styles/default.json` — **provably a no-op**: every caption/layout field asserted equal to the current `CaptionsConfig`/`FacesConfig`/`captions.py` constants (`&HFFFFFF&` sung / `&H00FFFF&` unsung, Bold 1 / Outline 4 / Shadow 0, size 88, 450/150/220, 4 words, 20 chars, 2 lines; faces 0.6 / True / 0.3) in `tests/test_m9_assets.py`; `assets/styles/compact.json` — the one extra preset (card allows 1–3): smaller/tighter captions + score_threshold 0.5
- Tests (97 new, CPU-only): `tests/test_m9_models.py` (87 — round-trips, unknown-key rejection, out-of-range AND boundary acceptance for EVERY bounded field, ASS-colour regex (6-digit repo values AND 8-digit form accepted — `AA/BB/GG/RR` in m9-1 is positional notation, `&HAABBGGRR&` is not valid hex, M9a-J2; `yellow`/`#FFFFFF`/odd-width rejected), Literals, all-None defaults, ClipPlan compat + field set + schema_version) + `tests/test_m9_assets.py` (10 — safe zones vs runtime config incl. literal 450/220/150, `none` zeros, key set, default-preset no-op pin, preset stability, `compact` differs)
- Judgment notes recorded in `docs/spec/m9.md` `## M9a judgment notes` (M9a-J1 … M9a-J4); `docs/spec/contracts.md` M9 section marked M9a-shipped; AGENTS.md entry
- Acceptance (venv verified: `.venv/bin/python`, `sys.prefix != sys.base_prefix`): **743 passed, 1 deselected (M6b GPU oracle), `pytest -m "not gpu"`, ~9.5s** (baseline 643 → +97); **`ruff check .` → All checks passed**
- Scope respected: NO `resolve_caption`/`resolve_layout`/`effective_cut`/`dirty_set` (M9b/M9c), NO asset loaders/generation/CLI/rerender/web/M10, NO new pip deps, NO systemd/sudo/Ollama, M0–M7 logic + contracts + config defaults untouched; `docs/spec/gpu.md` not created/referenced

**Current status: M0–M8 COMPLETE + M9 DECISIONS (m9-1…m9-11) + M9a (contracts + assets) SHIPPED — 743 passed, 1 deselected, ruff clean. STOPPED after M9a per card. NEXT: see M9b entry below — SHIPPED. After that: M9c (web server) + M9b-adjacent (asset loaders, job_overrides persistence) per m9-7/m9-9.**

## M9b — Pure Override Resolution: `resolve_caption` / `resolve_layout` / `effective_cut` / `dirty_set` (COMPLETE)
Branch `m9b-resolution`. Card STOP gate fired on first pass (`main` had not yet merged M9a `5077196` — user fast-forwarded `main`; re-run passed the gate from `main`). Scope per card: the four PURE functions (zero I/O, take already-parsed objects, no asset loaders/loaders-of-assets, no job_overrides persistence, no CLI, no web, no new deps) + CPU-only tests.
- `src/clipper/overrides.py` (NEW, pure — imports only stdlib-typed `typing`, `clipper.config`, `clipper.cuts` (CutError + MIN/MAX constants, J1), `clipper.captions` (SUNG/HIGHLIGHT colour, J3), `clipper.models`):
  - `resolve_caption(cfg_captions, preset, job, clip, safe_zones) -> ResolvedCaption` — m9-9 four layers config→preset→job→clip; every `None` field inherits (never "set to null"); returns CONCRETE values + `sources` (field → `config|preset|job|clip`) for ALL 20 caption keys; m9-11 expansion: a `safe_zone_platform` set at a layer expands its `{margin_v, safe_top, safe_right}` bundle FIRST in that layer, then that layer's explicit pixel keys override (tested); missing bundle → `ValueError("platform preset not installed: <name>")` (tested at all three override layers); config layer's provenance label is `tiktok` (bundle == cfg defaults, M9a-J1 — M9b-J2)
  - `resolve_layout(cfg_faces, preset, job, clip) -> ResolvedLayout` — same precedence/provenance over `score_threshold` / `face_follow_enabled` / `follow_persistence_min`; layout SELECTION explicitly out of scope (m9-8)
  - `effective_cut(plan) -> (start, end)` — m9-2: `manual_start`/`manual_end` when set (each independently) else `start`/`end`; validated on the existing cuts surface (M9b-J1): `start < end` + `MIN_CLIP_S <= dur <= MAX_CLIP_S` → `CutError` with the ACTUAL duration and violated bound ("too short: 10.000s < 15.0s", "too long: 83.000s > 75.0s"); NO clamping; 20→30 rejected, 5→88 rejected, 12→40 OK; 20→50 (widen past original end) OK
  - `dirty_set(before, after) -> set[str]` — m9-5: `"caption"` ⇐ `caption_overrides` OR `style_id` changed; `"trim"` ⇐ `manual_start`/`manual_end` changed; `"layout"` ⇐ `layout_overrides` OR `layout` changed; `forced`/`force_reason` alone → EMPTY set; unchanged → EMPTY set (full truth-table tested)
- `tests/test_m9b_resolution.py` (94 new, CPU-only, inline fixtures — no files/GPU/network; test-only `shorts` bundle added to the `safe_zones` dict argument): config baseline values + all-`config` sources + sources cover every key; per-field matrix (19 caption fields × preset/job/clip layers) for both caption and layout knobs; None-inheritance at the clip layer; same-layer platform+explicit-pixel ordering; clip-platform beating preset pixels; job-platform beating preset; `none` zero-bundle + explicit override; unknown-platform concrete error at 3 layers; full 20-key provenance sweep; effective-cut 8 cases (exact message strings incl. actual duration + bound, inverted guard, widen-beyond-end); dirty-set truth table (8 cases); module hygiene (AST: no os/sys/pathlib/io/fcntl/subprocess/socket/http*/sqlite3/wave/threading/multiprocessing/asyncio imports, no `open(`)
- Judgment notes recorded in `docs/spec/m9.md` `## M9b judgment notes` (M9b-J1 validation surface / M9b-J2 config+platform rule / M9b-J3 unset knob defaults — all current behaviour, single-sourced from `captions.py` colours)
- Acceptance (venv verified: `source .venv/bin/activate` → `/home/rbilal/clipper/.venv/bin/python`, `sys.prefix != sys.base_prefix`): **`python -m pytest -m "not gpu" -v` → 837 passed, 1 deselected (M6b GPU oracle), ~9.5s** (baseline 743 → +94); **`python -m ruff check .` → All checks passed**
- Scope respected: NO asset loaders (resolver takes the parsed `safe_zones` dict as a pure argument), NO job_overrides persistence, NO CLI actions, NO rerender, NO preview/dashboard, NO M10, NO new dependencies (pydantic already in venv), NO Ollama/systemd/sudo/GPU tests, NO M0–M7 edits; added files = 1 new module + 1 new test file + docs only

**Current status: M0–M8 COMPLETE + M9 DECISIONS (m9-1…m9-11) + M9a (contracts + assets) + M9b (pure resolvers `resolve_caption`/`resolve_layout`/`effective_cut`/`dirty_set` in `src/clipper/overrides.py`, tests in `tests/test_m9b_resolution.py`) SHIPPED — 837 passed, 1 deselected (M6b GPU oracle), ruff clean. M9b STOPPED here per card. NEXT (own task card required): M9b-adjacent — asset loaders (`assets/safe_zones.json`, `assets/styles/*.json`) + `job_overrides` persistence per m9-7/m9-9, or M9c (FastAPI/Jinja2/HTMX server; deps fastapi/uvicorn/jinja2 + vendored HTMX approved, not yet installed).**

## M9c — asset loaders, job-override persistence I/O, font family inventory (COMPLETE — 2026-12-02)
Branch `m9c-assets-io` (from `main` tip `c229d48`, carrying M9b). Card scope: the I/O module + the m9-3-authorized `scripts/install_fonts.sh` inventory builder + CPU-only tests + judgment notes in `docs/spec/m9.md`; NO CLI, NO web, NO M9e, NO M10, NO M0–M8 stage edits, NO new pip dependencies
- `src/clipper/adapters/assets.py` (NEW — I/O only; imports `typing`, `json`, `os`, `tempfile`, `pathlib`, `subprocess`, `clipper.models`; does NOT import `clipper.overrides` (resolution stays M9b) and NO M0–M8 module):
  - `load_safe_zones(path) -> dict[str, dict[str, int]]` — schema_version 1 + int bundles per platform; shipped `assets/safe_zones.json` parses and matches the M9a constants (tiktok 450/220/150, reelpost 120/100/25, shorts 140/120/125 — test-pinned)
  - `load_styles(styles_dir) -> dict[str, StylePreset]` — `*.json` keyed by `StylePreset.id` (duplicate ids / out-of-range values rejected); shipped bundles `default` + `compact` (64px, no hook — test-pinned)
  - `load_font_inventory(path) -> FontInventory` — schema_version 1 + per-entry validation
  - `read_job_overrides(path) -> JobOverrides` — missing file = valid EMPTY `JobOverrides()` (m9-5/7: override channel, NEVER a stage artifact); corrupt/invalid → ValueError
  - `write_job_overrides(path, overrides) -> Path` — ATOMIC (`tempfile.mkstemp` + `os.replace`, same directory; parent dirs created); JSON round-trips incl. nested caption/layout overrides
  - `validate_font(family, inventory) -> FontInventory` — unknown family → ValueError listing the available families
  - `build_font_inventory(fonts_dir, fc_scan_bin="fc-scan") -> FontInventory` (m9-3) — one `FontEntry` per `.ttf/.otf/.ttc` (skips `inventory.json` and non-font files): family via `fc-scan --format '%{family}\n'`, multi-name pick rule M9c-J1 (most specific = longest, last on ties → the libass full-name form); fc-scan MISSING/EMPTY → filename-stem fallback flagged `fallback_used=True`; idempotent
- `scripts/install_fonts.sh` — Montserrat install path UNCHANGED (idempotent skip; no auto-download beyond it); every run now rebuilds `assets/fonts/inventory.json`: single source of truth `clipper.adapters.assets.build_font_inventory` (venv-capable python), with an inline bash fallback carrying the SAME rules (fc-scan → stem fallback, LOUD warnings, `fallback_used=true`, same M9c-J1 pick); the inventory step never fails the install (M9c-J2); manual-run-only discipline preserved
- `assets/fonts/inventory.json` (NEW, committed with the font) — built with real fc-scan: `Montserrat ExtraBold`, `fallback_used=false`; the m9-3 picker default stays valid against it
- `tests/fixtures/m9c/inventory.json` + `tests/test_m9c_assets.py` (22 tests, CPU-only — fc-scan paths via monkeypatched `subprocess`; no binary, no download, no GPU, no network; meta-test AST-verified that NO test drives `install_fonts.sh` through a shell mechanism)
- Judgment notes recorded in `docs/spec/m9.md` `## M9c judgment notes` — **M9c-J1** (fc-scan multi-family pick: fc-scan returns `Montserrat,Montserrat ExtraBold` for the repo font; keep the full-name form so the picker default stays valid; the alias remains libass-resolvable but is not the listed family) / **M9c-J2** (single inventory builder + bash safety net — CPU-testable, identical rules, never fails the install) / **M9c-J3** (no new pip dependency — fc-scan comes from fontconfig, already present for libass, NO `fonttools`; `assets.py` imports `clipper.models` for the types it returns, NOT `clipper.overrides` and NO M0–M8 modules; `job_overrides.json` = missing→empty, atomic write, override channel only)
- Acceptance (venv verified): `python -m pytest -m "not gpu" -v` → **859 passed, 1 deselected (M6b GPU oracle)**, ~10.4s (M9b baseline 837 → +22 new); `python -m ruff check .` → All checks passed
- Scope respected: NO CLI, NO web/dashboard, NO M9e, NO M10, NO M0–M8 stage/logic edits, NO new pip dependencies (only fontconfig's existing `fc-scan`), CPU-only tests (never executes `install_fonts.sh`), no auto-download of fonts beyond the existing Montserrat path

**Current status: M0–M8 COMPLETE + M9 DECISIONS (m9-1…m9-11) + M9a (contracts + assets) + M9b (pure resolvers) + M9c (asset I/O `clipper/adapters/assets.py` + `job_overrides` persistence + `build_font_inventory` + installer wiring) SHIPPED — 859 passed, 1 deselected (M6b GPU oracle), ruff clean. M9c STOPPED here per card. NEXT (needs its own task card): the M9 web stack (FastAPI/Jinja2/HTMX in `src/clipper/web/` per m9-7, with fastapi/uvicorn/jinja2 + vendored HTMX approved in `docs/spec/m9.md`, not yet installed) — per the M9e card it MUST be a new commit after M7d, and M9 never modifies `stages/05`.**

## M9d — QC selection actions + export (COMPLETE — 2026-12-02)
Branch: `m9d-qc-actions` (from `main` tip `8ed8d9d`, which carries M9c). Scope per card: the m9-4/m9-5 approved-halves service layer + I/O adapter + CLI commands + CPU-only tests; NO rerender (m9-5 rest is M9e), NO web, NO M10, no new dependencies
- `src/clipper/qc_actions.py` (NEW — service layer; one `worker.worker_lock` per mutation, never a second lock, never `worker.run_job`; NO LLM anywhere (force-select metadata = `metadata.fallback_metadata`); NO render (export copies existing outputs); `selection.json`/`scores.json`/`candidates.json`/`words.json` NEVER written):
  - `force_select(cand_id, reason, cfg, conn)` — m9-4: job_id from the `candidates` table (never string-parsed); cut = candidate bounds + existing `cuts.PAD_START`/`PAD_END` (outward, start clamped at 0), validated via `overrides.effective_cut` (start < end; 15.0–75.0s real `CutError`, no clamping); deterministic `fallback_metadata` on the CLIP-WINDOW transcript only; plan `forced=True`, `force_reason`, `status=pending_qc`, `layout=center_crop`, `crop_path=[]`; `clip_id` = next free `f"{job_id}-clipNN"` (lowest free slot); append to `clip_plans.json` + upsert `clips` row; persist-AFTER-validation (rejected cut writes nothing)
  - `approve`/`reject(clip_id, cfg, conn)` — m9-5: `ClipPlan.status` + `clips.status` only (→ `approved`/`rejected`), on BOTH the artifact and the row; sibling clips untouched
  - `export_job(job_id, cfg, conn)` — m9-5: approved clips only (zero approved → `[]`, valid), copy `final.mp4` + `thumbnail.jpg` + fresh `metadata.json` into `data/exports/<job_id>/<clip_id>/`; missing output = concrete error naming the clip (never re-renders); sources byte-identical after copy
  - errors: `QCActionsError` (unknown candidate/clip/job, invalid cut, missing render output) + `WorkerError` on lock contention
- `src/clipper/adapters/qc.py` (NEW — I/O only): `read_clip_plans` (missing = valid empty artifact; canonical read) / `write_clip_plans` (atomic temp+`os.replace`, `model_dump_json(indent=2)` + newline, the ONLY artifact QC writes) / `read_sentences` (missing → names M2b + `transcribe_job.py`) / `has_file` / `copy_file` / `write_text_file`; no LLM/render/ffmpeg/GPU
- `src/clipper/cli.py` — `approve CLIP` / `reject CLIP` (argument), `export JOB` (argument), `force-select CAND [--reason]` (argument) wired to `qc_actions` (clean exit codes, concrete error lines); previously "Not implemented until M10" stubs
- `tests/test_m9d_qc_actions.py` (41 new, CPU-only): adapter surface (canonical form, missing/invalid → concrete producers, copy/text I/O); force-select happy (plan shape, padded cut 99.88/130.25, fallback metadata fields, lowest-free clip slot continuation `clip02` then `clip04`, start clamp at 0, window-only transcript), too-short/too-long `CutError` strings + zero writes, unknown candidate/job, missing sentences → M2b pointer, immutable-artifact byte pins + candidates-table untouched, lock contention → `WorkerError` refusal + zero writes + lock reusable; approve/reject plan+row status, unknown clip names the clips table, row-without-artifact → "not in clip_plans.json", lock contention; export happy (3 files/clip, byte-identical, metadata.json fields), read-only job-dir tree check, zero approved, missing final/thumbnail naming the clip, approved-only, clip_id ordering, unknown job; CLI happy/error paths for all four commands; AST import hygiene (no llm_runtime/adapters.llm/requests/httpx/urllib/subprocess/socket in the QC layer)
- Acceptance (venv verified: `.venv/bin/python`, `sys.prefix != sys.base_prefix`): **`python -m pytest -m "not gpu" -q` → 900 passed, 1 deselected (M6b GPU oracle), ~11.6s** (M9c baseline 859 → +41 new); **`python -m ruff check .` → All checks passed**
- Scope respected: NO rerender/dirty-set/version-history (m9-5 rest → M9e), NO metadata-regen endpoint (m9-6 → M9e), NO web dashboard (m9-7), NO M10, NO new pip dependencies, CPU-only tests, no Ollama/systemd/sudo, M0–M8 stage logic unchanged

**Current status: M0–M8 COMPLETE + M9 DECISIONS (m9-1…m9-11) + M9a (contracts + assets) + M9b (pure resolvers) + M9c (asset I/O + `job_overrides` persistence + `build_font_inventory` + installer wiring) + M9d (QC actions `clipper.qc_actions` + I/O adapter `clipper.adapters.qc` + CLI `approve`/`reject`/`export JOB`/`force-select`) SHIPPED — 900 passed, 1 deselected (M6b GPU oracle), ruff clean. STOPPED after M9d per card. NEXT (needs its own task card): M9e — rerender with dirty-set invalidation + `final.v<N>.mp4` history (remaining m9-5), metadata regen (m9-6), then the M9 web stack (FastAPI/Jinja2/HTMX in `src/clipper/web/` per m9-7; deps approved in `docs/spec/m9.md`, not yet installed).**

## M9e — single-clip rerender + authoritative preview (COMPLETE — 2026-12-02)
Branch: `m9e-rerender` (from the M9d tip). Scope: the m9-5 remainder (dirty-set invalidation + `final.v<N>.mp4` version history, retain the last 3) **plus** m9-10 Tier-2 preview and the m9-12 `plan_snapshot` additive contract. NO m9-6 metadata regen, NO web, NO M10, no new dependencies
- `src/clipper/rerender.py` (NEW — service layer): `rerender_clip(clip_id, cfg, conn, relayout, cpu_render)` under the EXISTING `worker.worker_lock` (contention → clean `WorkerError`); `before` = latest `render_history.json` version's `plan_snapshot` (m9-12) else the "first render" fallback (M9 knobs cleared, M9e-J2); `dirty = dirty_set(before, current)`; union pass matrix [layout] → [mezzanine→audio] → ASS (always rebuilt from the current resolved stack) → compose `final.v<N>.mp4` → thumbnail → `render.json` (stable `final.mp4`) → copy → `render_history.json` (latest-first, retain 3, prune older version files); caption/layout resolution values reach UNCHANGED M7a `words_to_ass` / M6 `run_layout` via shadow `cfg` copies (M9e-J1/J3); m9-11 `burn_in`/`enabled`/`hook_enabled` by dropping `Dialogue:` style lines; NO-OP (dirty empty + `final.mp4` present) vs concrete error (no final); only THIS clip's `layout.json` rewritable; `preview_frame(clip_id, at_s, cfg, conn)` (m9-10 Tier 2, M9e-J5): real ASS → ONE mezzanine frame via additive `RenderAdapter.preview` → `clips/<clip_id>/preview.png` (never versioned); T clamped into the effective cut; stale/missing → concrete refusal; lock held only for the burn
- `src/clipper/adapters/render.py`: additive `RenderAdapter.preview` (+ `preview_command` — the canonical `ffmpeg -ss T -i mezzanine.mp4 -vf ass=captions.ass:fontsdir=assets/fonts -frames:v 1 preview.png`; fixture placeholder; missing inputs → `MediaError`); no existing method changed
- `src/clipper/cli.py`: `clipper rerender CLIP [--relayout] [--cpu-render]` + `clipper preview CLIP --at T` (arguments); clean exit codes, concrete error lines
- **m9-12** (`models/m9_models.py` + `models/__init__.py`): additive `RenderVersion.plan_snapshot: ClipPlan | None = None` (default ABSENT — old history entries valid; `ClipPlan` unchanged, `schema_version` 1); circular-safe rebuild in `clipper.models`; mirrored in `docs/spec/contracts.md`
- `tests/test_m9e_rerender.py` (31 new, CPU-only; FakeAdapter; no GPU/ffmpeg/Ollama/network) + `tests/test_render_adapter.py` (+4: preview command byte-exact, run, missing-input errors, fixture) — also CAUGHT + FIXED two implementation bugs: `_REPO_ROOT` off-by-one (`src/` instead of repo root → asset loaders 404) and the caption-only file check using the short label instead of the real filename
- Docs: `docs/spec/m9.md` m9-12 entry + `## M9e judgment notes` (M9e-J1…J5) + status line; `docs/spec/contracts.md` M9e note; `AGENTS.md` M9e entry
- Acceptance (venv verified): **`python -m pytest -m "not gpu" -q` → 935 passed, 1 deselected (M6b GPU oracle), ~11.5s** (M9d baseline 900 → +35 new); **`python -m ruff check .` → All checks passed**
- Scope respected: NO m9-6, NO web (m9-7), NO M10, NO new pip deps, M0–M8 stage/contract/config logic untouched (only additive adapter method + additive model field)

**Current status: M0–M8 COMPLETE + M9 DECISIONS (m9-1…m9-12) + M9a (contracts + assets) + M9b (pure resolvers) + M9c (asset I/O) + M9d (QC actions + export) + M9e (rerender + preview + m9-12 `plan_snapshot`) SHIPPED — 935 passed, 1 deselected (M6b GPU oracle), ruff clean. REMAINING in M9: m9-6 per-clip metadata regen (existing managed_ollama path, mocks in tests) + web stack (m9-7; fastapi/uvicorn/jinja2 + vendored HTMX approved in `docs/spec/m9.md`, not yet installed). Then M10 (posting).**

## M9f — server-hosted READ-ONLY QC dashboard (COMPLETE — 2026-11-28)
Branch: `m9f-dashboard-readonly` (from the M9e tip, now on `main`). Scope per card: the m9-7 web stack (FastAPI + Jinja2 + HTMX in `src/clipper/web/`) **READ-ONLY in v1** — read-only GET pages, read-only JSON APIs, Range-capable media mount, `clipper web` CLI. **NO mutation endpoints** (mutations stay CLI), **NO upload**, **NO m9-6**, **NO M10**. Deps (m9-7 APPROVED, now installed in `.venv`): `fastapi 0.165.0`, `uvicorn 0.55.0`, `jinja2 3.1.6`; **HTMX vendored** at `src/clipper/web/static/htmx.min.js` (v1.9.12, 48 KB, sha256 `449317ad…a2a452`) — NOT a pip dep (test-asserted absent)
- `src/clipper/web/` (NEW package; replaces the empty M0 placeholder `__init__.py`):
  - **`app.py`** — `create_app(cfg, assets_dir=None) -> FastAPI`: app state (cfg / data root / assets tree: safe_zones + styles + font inventory loaded best-effort at startup); `Jinja2Templates`; `StaticFiles` mount at `/static`. Repo-root = `parents[3]` (M9e `_REPO_ROOT` pattern). `assets_dir` injectable → tests use a fixture tree
  - **`routes.py`** — GET-only (POST/PUT/DELETE → 405, asserted): `/` (job list, state + clip counts); `/jobs/{id}` (coarse `worker_plan.STAGE_PLAN` + fine `stages` status, `report.json`, clip rail, inline candidate registry); `/clips/{id}` (Range `<video>` + poster, effective cut with concrete `CutError`, m9-9 provenance = resolved values + **winning layer per key**, M6e layout summary, M9e version history incl. m9-12 `plan_snapshot`, forced+reason); `/candidates/{job_id}` (m9-4 registry: cheap/weighted/5-axis/suggested/gate reasons/suppression/cut/selection); `/api/fonts` (m9-3), `/api/styles`; `/media/{path}` — `safe_join` enforces data-dir boundary (raw + `%2e%2e` `..` refuse → 404), Starlette `FileResponse` Range (206) for `<video>` seek. Worker lock READ-REPORTED only ("held" → CLI would refuse)
  - **Templates** (Jinja2, extend `base.html`): `jobs`, `job_detail`, `clip_detail`, `candidates` — no JS required; graceful "pending" sections when artifacts absent. **Per-request DB connection** (opened + closed per request; WAL readers never block the CLI writer)
- `src/clipper/cli.py`: **`clipper web [--host 127.0.0.1] [--port 8000]`** — lazy `uvicorn`, prints the access model (no auth v1; tunnel `ssh -L 8000:127.0.0.1:8000 rbilal@rai-server` → `http://localhost:8000`)
- `tests/test_m9f_web.py` (42 new, CPU-only; temp data dir + temp DB + fixture `assets/` + `secret/` OUTSIDE data root): ALL GET pages 200 (mid-QC job w/ healthy + forced-bad-platform clips; zero-clip job honest "no clips"); 404 unknown job/clip; **no route mutates state** (data dir + DB byte-identical across all GETs); **POST/PUT/DELETE → 405** everywhere; media 200 + **Range 206** exact slice; **traversal rejected** (5 forms incl. `%2e%2e`) + `safe_join` unit; provenance winners (job/clip/config badges + resolved values + m9-12 "recorded"); missing platform → concrete error not 500; `/api/fonts`+`/api/styles` match the FIXTURE tree; HTMX vendored (+ pip-absent assert); `clipper web` defaults 127.0.0.1:8000 (uvicorn spied) + honours `--host/--port`
- Acceptance (venv verified: `sys.prefix != sys.base_prefix`): **`python -m pytest -m "not gpu" -q` → 977 passed, 1 deselected (M6b GPU oracle), ~15s** (M9e baseline 935 → +42 new); **`python -m ruff check .` → All checks passed**
- Scope respected: READ-ONLY — zero POST/PUT/DELETE routes, zero upload endpoints, no mutation UI (force-select/trims/knobs/batch/undo all CLI), NO m9-6, NO M10, no Ollama/systemd/sudo; M0–M9e behaviour unchanged (only the `web/` package + the `clipper web` command are new)

**Current status: M0–M8 COMPLETE + M9 DECISIONS (m9-1…m9-12) + M9a + M9b + M9c + M9d + M9e + M9f (web stack READ-ONLY: `src/clipper/web/` FastAPI/Jinja2 pages + fonts/styles APIs + Range media + `clipper web`) SHIPPED — 977 passed, 1 deselected (M6b GPU oracle), ruff clean. REMAINING in M9: m9-6 per-clip metadata regen (batch=1, existing managed_ollama path, mocks in tests) + the web mutation pass (approve/reject/trim/knob edits/rerender/preview endpoints on top of the existing CLI services — NOT built in M9f per card). Then M10 (posting).**

## M9g — dashboard mutations (interactive dashboard) (2026-12-03)
Branch: `main` tip (committed as `c3b86c1`), carries M9a–M9f. Scope: the m9-7 mutation pass the M9f card deferred — approve/reject/trim/caption/layout/style/metadata-regen/rerender/preview POST routes + batch-apply (phase-1 diff → phase-2 confirm) + m9-13 one-step undo + force-select from the job page + read-only quality gate + Tier-1 CSS caption preview + sentence click-select + keyboard nav. Detail + judgment notes **M9g-J1…J4** in `docs/spec/m9.md` §M9g. New: `src/clipper/qc_edits.py` (service layer), `src/clipper/web/mutations.py` (routes + error→HTTP mapping 404/409/422 + HX-Redirect/HX-Retarget), `static/mutations.js`, `partials/batch_diff.html`, `QcUndoSnapshot` model (additive), `python-multipart` dep (Starlette form parsing). 25 new CPU-only tests (`tests/test_m9g_mutations.py`).

**Current status: M0–M8 COMPLETE + M9 DECISIONS (m9-1…m9-13) + M9a–M9g ALL SHIPPED — 1002 passed, 1 deselected (M6b GPU oracle), ruff clean (post-review; see the 2026-12-03 review entry in AGENTS.md). NEXT: M10 (posting) — DESIGN DECISIONS RECORDED 2026-12-03 in `docs/spec/m10.md` (m10-1…m9; v1 = local staging adapter, platform adapters are separate cards). NOT BUILT — needs a task card.**

## M10-0 — COMPLETE (2026-12-02, branch `m10-0-decisions`, docs-only)

Decision set for M10 extended to **m10-1 … m10-10** (m10-1…m10-9 of the
2026-12-03 record UNCHANGED; the supplied draft block was audited against
the canonical file — contradictions recorded as NN-1…NN-6 in
`docs/spec/m10.md` and resolved by user rulings before insertion).
**m10-10** records the additive persistence & override contract layer:
`PostPlatform`/`PostPrivacy`/`PostState` literals, `PostPayload`,
`PostRecord` (schema_version=1), `PostingOverrides` (`extra="forbid"`),
additive `JobOverrides.posting`, the **`posts` migration-v4 additive
column set + unique `idx_posts_clip_platform`**, persistence mapping,
and explicit invariants: **`ClipPlan`/`ClipPlan.status` NOT extended**
(publishing authoritative only in the `posts` table), m10-2/m10-3 contract
names authoritative (`PostResult` NOT redefined), staging-only v1 (m10-4),
no scheduling (m10-7), no credential surface in v1. `contracts.md` mirror
added (see "M10-0" section). **NOT BUILT** — next build card: M10a
(contracts + migration v4 + pure eligibility/scheduling per the card).
Suite at close: 1003 passed, 1 deselected (not gpu); ruff clean.
## M10a — COMPLETE (2026-12-02, branch `m10a-posting-contracts`)

Implements the M10-0 record **m10-10** + m10-1…m10-7 (all UNCHANGED; the
NN-1…NN-6 conflict notes were resolved by user rulings before M10-0
closed, so M10a builds to the canonical stripped record — NO drift).
Staging-only (m10-4), CPU-only, NO new pip deps, additive M0–M9
untouched, NO platform adapter / CLI / worker / dashboard (those are
M10b/M10c — STOP after M10a per acceptance).

- `src/clipper/models/posting_artifacts.py` (NEW): `PostPlatform`
  (youtube_shorts/tiktok/instagram/manual — manual-only for now),
  `PostPrivacy` (private default / unlisted / public), `PostState`
  (pending/posting/published/failed/blocked/cancelled/dry_run — NO
  `"scheduled"`, m10-7), `PostPayload`, `PostRecord` (schema_version=1;
  dry_run=True default; attempts / last_error / published_at /
  next_attempt_at = explicit-retry bookkeeping; NO credentials field),
  `PostResult` (m10-3 authoritative shape: ok / posted_at / post_url /
  error — NOT redefined), `PostingOverrides` (`extra="forbid"`,
  daily_cap 1..50); re-exported from `clipper.models`
- Additive: `JobOverrides.posting: PostingOverrides | None = None`
  (m10-6; old jobs parse unchanged); **`ClipPlan` / `ClipPlan.status`
  NOT modified** (test-asserted invariance — no `"published"` literal,
  no `posting` field); `config.py` + `config.yaml`: additive `posting`
  section (`adapter="staging"`, `outbox_dir="data/outbox"`; m10-4
  surface — adapter is a config value, no credential keys)
- `src/clipper/posting.py` (NEW; PURE — zero I/O by contract,
  import-hygiene test-asserted): `is_eligible` (m10-1 trigger: clip
  approved/exported + export final present + job not failed; clean
  exhaustive failure reasons; NO auto-approve — m10-7), `build_payload`
  (precedence job-override > config > plan-defaults > hard-defaults;
  privacy `private` unless specified), `next_due` (daily cap + explicit
  `next_attempt_at` gate + ordering earliest-due > lower attempts >
  clip_id at a frozen ISO-8601 clock), `backoff_delay`
  (base·2^attempts, monotonic, capped 86400 s), `classify_error`
  (retryable: 5xx/408/425/429/timeout-like exc kinds; blocked:
  4xx/format/validation/unknown — fail CLOSED), `can_transition`
  (state machine over exactly the m10-10 PostState set;
  `published`/`cancelled` terminal; no scheduled/queued path)
- `src/clipper/db.py`: **migration v4** (additive — 6 new columns
  `platform_post_id` / `attempts` / `last_error` / `published_at` /
  `dry_run` / `next_attempt_at` + `UNIQUE idx_posts_clip_platform`;
  M0 baseline columns + migrations v1–v3 never edited; NO `scheduled_at`
  column) + additive helpers `upsert_post` (idempotent; conflict on
  (clip_id, platform) keeps the stable `id`), `get_post`, `list_posts`,
  `set_post_state`, `due_posts`, `count_published_since` (daily-cap
  safety feed); `_post_to_record` best-effort-falls-back on legacy
  NULL payloads
- Tests (26 new, all CPU-only): `tests/test_m10a_models.py` (contract
  shapes + `extra="forbid"` boundaries, `PostResult` shape, Config
  posting defaults, eligibility truth table, payload precedence + privacy
  default, `next_due` cap/gate/ordering, `backoff_delay` monotonic cap,
  `classify_error` fail-closed, legal/illegal `can_transition`,
  `ClipPlan` invariance, `JobOverrides.posting` additive, `posting.py`
  import-hygiene/purity) + `tests/test_m10a_db.py` (fresh init → v4
  column set + index + no scheduled_at + idempotent re-init, simulated
  legacy v1/v2/v3 DBs migrate to v4 with old rows intact defaulting
  0/1/NULL, upsert idempotency + conflict-stable identity, `due_posts`
  backoff gate, `count_published_since` window + platform scope);
  `tests/test_db_init.py` `EXPECT_VERSION` 3→4 (M10a)
- ACCEPTANCE (venv): `python -m pytest -m "not gpu" -q` → **1029 passed,
  1 deselected (M6b GPU oracle), ~17 s** (baseline 1003 at M10-0; +26);
  `python -m ruff check .` → All checks passed
- Scope respected as recorded: staging-only (NO platform-adapter code,
  NO network, NO credentials, NO Ollama/systemd/sudo), NO
  adapter/CLI/worker/dashboard, NO new pip deps, NO M0–M9 logic edits
  (additive only; 2 NEW files + additive fields/migration/config key +
  1 test constant). **STOP after M10a** — next card M10b (staging
  adapter + CLI + idempotency + lock + `--dry-run`) is a separate task.

## M10b — COMPLETE (2026-12-03, branch `m10b-post-adapters`)

Implements the m10-4 **carded live-adapter surface** (m10-3's I/O
boundary): the platform `PostAdapter` protocol + `YouTubeShortsAdapter`
(dry-run zero-network / live OAuth + one multipart upload) +
`ManualPackageAdapter` (local export-package copy) + tiktok/instagram
`NotImplementedError` surfaces + `get_post_adapter` factory + the
m10-4 credential channel (env-triple-first, 0600-JSON-file fallback).
m10-1…m10-10 UNCHANGED; **`PostResult` shape NOT extended** (test-
asserted — the dry-run marker stays on `PostRecord.dry_run` per NN-4);
NO worker/CLI/scheduling (that carding remains separate — m10-5/m10-7);
NO new pip deps (httpx already in-tree from M5a, card-authorized);
CPU-only tests via `httpx.MockTransport`.

- `src/clipper/adapters/credentials.py` (NEW): `Credentials`
  (dataclass; `__repr__`/`__str__` NEVER expose secret values —
  test-asserted; identity field `client_id` visible), `CredentialError`
  (concrete — names the exact env vars / file keys), `load_youtube`
  (precedence: complete env triple `CLIPPER_YT_CLIENT_ID` /
  `CLIPPER_YT_CLIENT_SECRET` / `CLIPPER_YT_REFRESH_TOKEN` FIRST, else
  `cfg.posting.credentials_file`; a partial env triple is a
  misconfiguration → the file channel decides; a file with mode other
  than 0600 is REFUSED; invalid JSON / missing keys → concrete errors;
  never returns a partial credential set)
- `src/clipper/adapters/post.py` (NEW): `PostAdapter` protocol
  (`publish(payload, dry_run) -> PostResult`, `name()`);
  `YouTubeShortsAdapter` (dry_run = ZERO network — the client is not
  even constructed; live = refresh-token exchange
  (`client_id`/`client_secret`/`refresh_token`/`grant_type=refresh_token`)
  then ONE `multipart/related` POST to
  `…/upload/youtube/v3/videos?uploadType=multipart&part=snippet,status`
  with `snippet(title, description, categoryId?)` +
  `status(privacyStatus)` + EXACT media bytes; errors map through
  `clipper.posting.classify_error` — the `retryable:`/`blocked:`
  verdict prefix rides in `PostResult.error`; HTTP and transport
  failures NEVER raise out of `publish()`; client_secret /
  refresh_token / access_token redacted from every error string AND
  log record — caplog-tested; `httpx.Client(timeout=cfg.posting.
  timeout_s)`); `ManualPackageAdapter` (copies `final.mp4` + optional
  `thumbnail.jpg`/`metadata.json` byte-identical to
  `data/exports/<job>/manual/<clip_id>/`; dry_run writes nothing;
  missing `final.mp4` → `blocked:` per m10-1); `TikTokAdapter` /
  `InstagramAdapter` (raise `NotImplementedError` — carded, app-review
  first); `get_post_adapter` factory (concrete `ValueError` on unknown
  platform)
- `src/clipper/adapters/__init__.py`: re-exports of the new names
  (llm/media/render pattern)
- `config.py`: `PostingConfig` additive `timeout_s: float = 30.0` +
  `credentials_file: str | None = "data/credentials/youtube.json"`
  (card defaults) + docstring updated for M10b; `config.yaml`:
  documented
- Tests (41 new, all CPU-only): `tests/test_m10b_credentials.py` (env
  beats file, file channel, partial-env → file fallback, concrete
  errors for missing / missing-key / invalid-JSON / mode-0644,
  repr/str redaction, attribute readability for the adapter) +
  `tests/test_m10b_post_adapters.py` (protocol + factory + concrete
  unknown-platform error; **`PostResult` model_fields exactly
  {schema_version, ok, posted_at, post_url, error}** — NN-4; adapter
  module import-hygiene: no db/artifacts/jobs coupling; YouTube dry-run
  zero-network (even credential-less), live FULL WIRE CONTRACT (form
  fields, Bearer auth, exact multipart metadata + media bytes,
  categoryId omitted when empty), 4xx → `blocked:` / 5xx +
  transport-timeouts → `retryable:`, no-raise on HTTP/transport/
  unexpected errors, full redaction across error strings + caplog,
  missing media/title block before any client, credential-less live →
  concrete `blocked: credentials:` naming the env triple; manual
  byte-identical package + no-write dry-run + missing-final block;
  tiktok/instagram `NotImplementedError`)
- ACCEPTANCE (venv): `python -m pytest -m "not gpu" -q` → **1070
  passed, 1 deselected (M6b GPU oracle), ~18 s** (baseline 1029 at
  M10a; +41); `python -m ruff check .` → All checks passed
- Scope respected as carded: NO worker/CLI/dashboard/scheduling, NO new
  pip deps, NO M0–M9 logic edits (adapter layer + additive config
  keys only), NO Ollama/systemd/sudo, zero live network (MockTransport
  only). **STOP after M10b** — remaining M10 build order: the
  `clipper post` / `clipper outbox` CLI + idempotency/lock/`--dry-run`
  card, then M10c (dashboard read-only outbox view), then M10x
  (platform-specific adapters).

---

## M10c — COMPLETE (2026-12-03, branch `m10c-post-worker`)
Branch from `main` tip `97fb166` (carries M10b). Card implements
m10-3/m10-4/m10-7/m10-8 against shipped m10-1…m10-10; the card's own
deltas are recorded as **m10-11** in `docs/spec/m10.md` (later-card
supersedes) + mirrored in `docs/spec/contracts.md`. NO web surface —
the `posts` table is the status surface; `run`/`status`/`ls`/`report`/
`rerender`/`web` untouched.
- `src/clipper/post_worker.py` (NEW): `enqueue` (eligibility via the
  M10a PURE `posting.is_eligible` — ineligible → concrete error, NO
  row; `UNIQUE(clip_id, platform)` — existing `published`/`dry_run`
  REFUSED, never double-post (m10-5); `dry_run = not live` (dry-run is
  the DEFAULT); `state = "scheduled"` iff `--at` (validated ISO-8601,
  = the `next_attempt_at` due gate) else `"pending"`) · `process_due`
  (acquires `data/run/post.lock` ONLY — exclusive non-blocking
  `flock`, contention = clean refusal; **NEVER `worker.worker_lock`**
  — the posting path does not even import `clipper.worker`; one post
  in flight via pure `posting.next_due`; state → `posting` → adapter
  `publish(payload, dry_run)`: dry-run → `dry_run` (ZERO network),
  ok → `published` + `platform_post_id` + `published_at`, `retryable:`
  → `attempts+1` + `next_attempt_at = now + backoff_delay`,
  `attempts >= max_attempts` → `failed`, `blocked:` (e.g. 401) →
  `blocked` with `next_attempt_at` NULL (no retry scheduling, m10-7);
  unexpected adapter exceptions FAIL CLOSED to `blocked`; lock
  released on success AND every exception) · `run_loop` (`once` or
  poll loop, clean `KeyboardInterrupt` exit) · `retry_post`
  (`failed`/`blocked` → `pending`, `attempts=0`; `published` refused —
  never re-posted) · `cancel_post` (→ `cancelled`, terminal). The
  clock is an argument everywhere (frozen ISO-8601 in tests).
- `src/clipper/cli.py` (additive only; other commands untouched):
  `clipper post CLIP_ID [--platform youtube_shorts] [--at ISO8601]
  [--live]` (dry-run default; `--live` logs a LOUD warning naming the
  clip and platform — m10-7 no-silent-success) · `clipper posts
  [--state S] [--clip C]` · `clipper post-retry POST_ID` ·
  `clipper post-cancel POST_ID` · `clipper post-run [--loop]
  [--poll SECONDS]` (real M10b adapters via the
  `clipper.cli.get_post_adapter` test hook)
- Additive logic/DB/config: `posting.py` — `PostState` + `TRANSITIONS`
  gain `"scheduled"` (m10-11; `pending`/`posting` also gain
  `→ dry_run`), `next_due` honours `scheduled` (due once `at`
  passes); `scheduled_at`/`min_spacing_s` field names still absent
  (NN-1 stands). `db.py` + `get_post_by_id`, `due_posts` includes
  `scheduled`. `config.py` `PostingConfig` + `max_attempts: int = 3`
  + `retry_base_s: float = 60.0` (feed `posting.backoff_delay`).
  `models/posting_artifacts.py` `PostState` literal + `"scheduled"`.
- Tests (23 new, CPU-only: fake adapters, tmp DB, frozen clock):
  `tests/test_m10c_post_worker.py` — ineligible/duplicate enqueue
  refusals (no row / single row); dry-run ZERO live calls → `dry_run`;
  live → `published` fields; `published` never re-processed;
  retryable → attempts + 120s/240s backoff → exhausted `failed`;
  blocked 401 → no reschedule; missing adapter clean error; `post.lock`
  held → clean refusal; **`worker.lock` never acquired (spy + no lock
  file)**; lock released on adapter exception; retry
  failed/blocked-only (published/unknown refused); cancel lifecycle;
  `scheduled` honoured by `next_due`; CLI (CliRunner): post default
  dry-run + `--live` loud stderr, unknown platform, posts listing +
  filters, retry/cancel refusals, post-run dry-run end-to-end,
  post-run missing-adapter clean failure.
- ACCEPTANCE (venv): `python -m pytest -m "not gpu" -q` → **1093
  passed, 1 deselected (M6b GPU oracle)** (baseline 1070 at M10b;
  +23); `python -m ruff check .` → All checks passed
- Scope respected as carded: NO web routes/dashboard posting UI, NO
  TikTok/Meta live implementations, NO resumable upload / in-app OAuth
  / new deps / systemd / sudo / Ollama changes, NO M0–M9 edits, NO
  `worker.lock` acquisition, `docs/spec/gpu.md` untouched.
  **STOP after M10c** — remaining build order: M10x
  (platform-specific adapters, each its own card); the dashboard
  read-only outbox view (m10-8) stays a later card.

## M10d — COMPLETE (2026-12-03, branch `m10d-posting-ui`)
Branch from `main` tip `4bba3e4` (carries M10a+M10b+M10c ✓). Card scope: the **M10d posting web surface** — `GET /posts` (outbox table) + `GET /clips/{clip_id}/posting` (eligibility, concrete reasons, payload preview, dry-run default, two-step LIVE confirm requiring the typed clip_id) + `POST /clips/{clip_id}/post` + `POST /posts/{post_id}/retry` + `POST /posts/{post_id}/cancel` (HTMX mutation pass, M9g pattern) + the m10-5 409-with-holder-PID lock-contention rule. Routes are DELEGATION-ONLY — all semantics from `post_worker` + `posting` (M10a/M10c); `clipper post*` CLI untouched; NO M10x platform adapters.

- `src/clipper/web/posts.py` (NEW; the posting web lane, registered after `mutations.py` in `app.py::create_app`):
  - `POST_PLATFORMS = ("youtube_shorts", "manual", "tiktok", "instagram")` — tiktok/instagram surface on the page but fail closed to `blocked` (their adapters raise `NotImplementedError`)
  - `redact(s)` — second redaction layer over the M10b adapter layer: `Bearer *** `key=value` secrets + bare tokens ≥ 12 chars → `<redacted>`; idempotent, None-safe, never raises
  - `post_lock_state(cfg)` — NON-BLOCKING `flock(LOCK_EX|LOCK_NB)` probe of `data/run/post.lock` (acquire+release → free; refused → held) + holder PID from the lock file (flock stays authoritative)
  - `GET /posts` — outbox table (state badge, DRY-RUN badge, attempts, `last_error` REDACTED, timestamps) + state filter + DRY-RUN-DEFAULT / post-lock header badges
  - `GET /clips/{clip_id}/posting` — eligibility via PURE `posting.is_eligible` (concrete reasons when ineligible — m10-3), existing `posts` rows (m10-5: existing `published`/`dry_run` refuse re-posting — page and API), `build_payload` preview (payload only — never credential material), post form: platform select, DRY-RUN button (DEFAULT), LIVE button (requires `live_confirm == clip_id` — 422 otherwise)
  - `POST /clips/{clip_id}/post` — `post_worker.enqueue(..., live=...)` → `post_worker.process_due(...)`; success → `200 + HX-Redirect: /posts`; failure → `4xx + HX-Retarget: #flash` + redacted reason
  - `POST /posts/{id}/retry` — `retry_post` (pre-lock) + `process_due` (under lock) · `POST /posts/{id}/cancel` — `cancel_post` alone
  - error→HTTP: `PostWorkerError` → 409 "lock held by another posting worker (holder PID <pid>)" when the lock is held (m10-5; PID best-effort — `flock` is the authority); unknown clip/post → 404; ineligible / already-posted / live-unconfirmed → 422 — via `app.add_exception_handler`
- `src/clipper/web/app.py`: registers `posts.register(app)` after `mutations.register(app)` (clip-specific paths resolve before parameterized siblings — Starlette first-match); mutation-policy docstring extended
- Templates: `posts.html` (outbox table + badges + retry/cancel HTMX buttons + state filter), `clip_posting.html` (eligibility / existing posts / payload preview / post form, DRY-RUN default + two-step LIVE), `base.html` (+ "Outbox" nav link + per-page post-lock chip), `clip_detail.html` (small "Posting →" link) · `static/app.css` M10d styles appended (no prior style touched)
- Tests (28 new, CPU-only — TestClient + fake adapters + tmp DB, NO real network, NO real adapters): `tests/test_m10d_posting_ui.py` — GET /posts (badges for all 8 states, state filter, empty outbox, `last_error` redacted — no `fake_client_secret`/`Bearer abc.def` in HTML); GET /clips/{id}/posting (ineligible: pending-clip AND missing-final.mp4 concrete reasons + no form; eligible: payload preview + form + DRY-RUN default + LIVE confirm field; existing published/dry_run → already-posted section + no form; existing failed → form still present; unknown clip 404); POST dry-run success (`dry_run=True` recorded, `state=dry_run`, `HX-Redirect: /posts`); POST live success (`dry_run=False`, `published`, `platform_post_id`); live unconfirmed → 422 typed-clip_id (wrong clip 422 too); retry failed→published (re-call + redirect) / published-refused 404 / unknown 404; cancel pending→cancelled / published-refused 404 / unknown 404; **`post.lock` held → POST 409 (holder PID in message when present)**; `redact()` unit matrix (Bearer / access_token= / client_secret= / refresh_token= / bare ≥ 12 chars → `<redacted>`; short untouched; idempotent; None-safe); `post_lock_state()` free/held/absent; route-registration sanity (no shadowing of M9f/M9g routes, including `POST /clips/{id}/post` vs force-select/rerender); m10-2 invariant (`ClipPlan.status` set UNCHANGED after M10d); clip-detail "Posting →" link
- ACCEPTANCE (venv): `python -m pytest -m "not gpu" -q` → **1121 passed, 1 deselected (M6b GPU oracle), ~19 s** (baseline 1093 at M10c; +28); `python -m ruff check .` → All checks passed
- Scope respected as carded: NO live TikTok/Instagram (their `NotImplementedError` path is the test), NO new pip deps, NO `worker.lock` acquisition (`post.lock` only, via `post_worker`), NO M0–M9 logic edits (additive `web/posts.py` + templates + CSS only), NO OAuth/systemd/sudo, zero network in dry-run. **M10 core lane (m10-1…m10-11) COMPLETE through M10d; M10x (platform-specific adapters — each own card) REMAINS.**

## M11 — URL sources: YouTube → local file → queued job (COMPLETE — 2026-12-07, branch `m11-url-sources`)
- Spec: `docs/spec/m11.md` (m11-1…m11-10). One lane: pasted video URL downloaded by `yt-dlp` into `data/sources/`, ingested with `stages.ingest.run_ingest` UNCHANGED (M1 idempotency, dedupe, stage rows reused — no reimplementation), and lands as a `queued` job. **Execution stays CLI (`clipper run <job>`); the dashboard NEVER runs the pipeline** (m11-7).
- Dep: **`yt-dlp`** (m11-1 USER-APPROVED; `pyproject.toml` + `.venv`) — lazy-imported inside `YtDlpDownloader.download`, NOT at module import.
- Code (additive only):
  - Contract: `src/clipper/models/m11_models.py` (`DownloadedSource`, `schema_version`=1: url/site/title/path/size_bytes) + re-export in `models/__init__.py`; M11 never mutates M1 rows or M8c contracts (m11-8).
  - Config: `SourcesConfig` (`dir` = `data/sources`, `max_height` = 1080) + `Config.sources` with a safe default; existing env keys untouched.
  - Adapter: `src/clipper/adapters/download.py` — `SourceError` / `SourceDownloadError` (typed; HTTP-style messages redacted to the user, full `str(exc)` in logs), `Downloader` ABC (`@abstractmethod download`), `YtDlpDownloader` (single video, `noplaylist`; `bv*[height<=N]+ba/b[height<=N]/b`; `merge_output_format="mp4"`; injectable `YoutubeDL` class; missing-file/post-error → `SourceDownloadError`), `FixtureDownloader` (call log + `raise_error`, zero network), `get_downloader(cfg)`.
  - Service: `src/clipper/sources.py` — `SourceValidationError` + `validate_source_url` (http/https only, concrete message), `sources_dir(cfg)`, and `download_and_ingest(cfg, url, client, niche, downloader=None, media=None)`: validate → `worker.worker_lock(cfg)` (contended → `WorkerError`, same M9g lane) → download → `run_ingest` (`DownloadedSource` as source) → `job_id` (already `queued` with M1 stage rows).
  - Web (M9f lane split — `routes.py` unchanged): `src/clipper/web/sources.py` (`register(app)` before the parameterized GET routes): `POST /jobs/new` (url/client/niche) → 200 + `HX-Redirect: /jobs/<id>` on success; `SourceError`/`StageError` → 422 + redacted `HX-Retarget: #flash`; `WorkerError` → 409 (holder named). Registered in `web/app.py` (M11 lane BEFORE `mutations`/`posts` — Starlette first-match; clip-specific `/clips/…/post` unaffected, no route shadowing — m11-8).
  - Templates + CSS: `jobs.html` "New job from URL" panel (`.card.newjob` — klabel "yt-dlp download → ingest → queued · M11", one `.primary` action, 42px inputs, `#flash` target; Runway classes only, NO new visual language, NO shadow/gradient) + 4 scoped CSS rules (panel padding, full-width URL field, row spacing; existing tokens untouched); zero-state hint corrected (was: "run clipper run to create one" — wrong; now: paste a link or ingest locally).
  - CLI: `clipper download --url U --client C --niche N` → prints job id + "start it: clipper run <id>" (`clipper/cli.py`; same service as the dashboard).
  - Test: `tests/test_m11_sources.py` (16, CPU-only — `FixtureDownloader` + `FixtureMediaAdapter` + tmp dirs, zero real network): URL validation (good / space-trimmed / bad → no download); adapter (download + record, `max_height` clamp, `noplaylist`, playlist refusal, error propagation, missing-file → `SourceDownloadError`, `get_downloader` factory); service (success → `queued` job + client/niche + `ingest` stage row; bad URL before download; download failure → no job row; **worker-lock held → `WorkerError`, zero rows, zero downloads**); web (`/jobs/new`: panel on jobs page, success → 200 + `HX-Redirect`, missing URL → 422 flash + `HX-Retarget` + no download, download failure → 422 + no job, **lock held → 409 + holder text + no job**).
- ACCEPTANCE (venv): `python -m pytest tests/test_m11_sources.py -q` → 16/16; full `python -m pytest tests/ -q` → **1137 passed** (+16 over the 1121 M10d baseline; the single failure is the PRE-EXISTING `test_faces.py::test_gpu_oracle_yunet_onnx_matches_cv2` env issue — onnxruntime-gpu on this GPU-less host; faces untouched by M11); `ruff check src/ tests/` → clean.
- LIVE VERIFICATION 2026-12-07 (user-approved): `clipper download --url <19s YouTube video> --client SmokeTest --niche urls` → 465 KB mp4 at `data/sources/Me at the zoo [jNQXAC9IVRw].mp4`, job `2088071c…` in state `queued`, all 4 ingest sub-stages (`audio`/`ingest`/`probe`/`proxy`) `completed`, content-hash set; restarted dashboard shows the new panel + the queued `SmokeTest` card; live `POST /jobs/new` without url → 422 + `HX-Retarget: #flash` + redacted text. NOTE: yt-dlp warns without a JS runtime (deno) — install `deno` if a specific site fails extraction.
- Scope respected: single-video downloads only (playlists refused), NO pipeline run from the dashboard (m11-7), M1 ingest + M9g/M10d code UNCHANGED (delegated), `post.lock` untouched (`worker.lock` only), no new deps except approved `yt-dlp`, redacted error surfaces only (secrets never in user-facing text).

## M12 — Run the pipeline from the dashboard (COMPLETE — 2026-12-07, branch `m12-dashboard-run`)
- Spec: `docs/spec/m12.md` (m12-1…m12-8). **Supersedes m11-7** ("run stays CLI") — the user chose a dashboard entry. Single lane: `queued` jobs get a **RUN** button (job card + job-detail head), `failed` jobs get **RE-RUN** (= `clipper run --retry` semantics); the run executes OFF the web stack via `worker.run_job` — the SAME `worker.run_job` + `worker_stages.STAGE_RUNNERS` executor as the CLI (one runner, one `worker.lock` gate); one job at a time (at most one in flight + zero pending — anything further is a clean "already running"); auto-refresh every 2.5 s while a job is `running` (jobs list + job-detail head + pipeline progress); zero new deps, zero CLI changes, CLI `clipper run` unchanged as the parallel entry.
- Code (additive only):
  - Service: `src/clipper/runsvc.py` — `RunBusy` / `RunUnknownJob` (typed), `RunQueue(cfg, run_fn=None)`: ONE consumer daemon thread over a bounded FIFO; `enqueue(job_id, retry)` — `RunUnknownJob` BEFORE the queue (no ghost entries), `RunBusy` while in flight or pending (`m12-2`); `run_fn` injectable (CPU-only tests), default `default_run_fn(cfg)` wraps `worker.run_job` + the production `worker_stages` runner map and opens its OWN sqlite connection per run (`m12-3`, never a request's connection); `wait_done` / `stop` for tests and clean shutdown.
  - Web (M9f lane split — `routes.py` unchanged): `src/clipper/web/runs.py` (`register(app)` BEFORE the parameterized GET routes): `POST /jobs/{job_id}/run` and `POST /jobs/{job_id}/rerun` (retry=True) → enqueue → **200 + `HX-Redirect: /jobs/{job_id}`** (job page shows `running` and auto-refreshes); `RunUnknownJob` → **404** + redacted `HX-Retarget: #flash`; `RunBusy` → **409** (one job at a time). `routes.py` GAIN only two read routes: `GET /partials/joblist` and `GET /partials/jobdetail/{job_id}` (the auto-refresh fragments — polling returns PARTIALS, never a full page; `templates/partials/joblist.html` + `partials/jobdetail_head.html` are the ONLY places the card/action and head/stage markup live, shared by the full page `{% include %}` and the partial routes — zero markup drift).
  - `web/app.py`: `app.state.run_queue = runsvc.RunQueue(cfg)` + `runs_lane.register(app)` (the daemon is per-app; `clipper web` restarts kill in-flight runs — `m12-7`, job left `running`/`failed`, rerun from either entry point; no orphan-process design).
  - Templates: `jobs.html` renders the shared list partial (RUN/RE-RUN per state — `queued`→`/run`, `failed`→`/rerun`, `running`→pulse + "refreshing itself"); `job_detail.html` head restructured to the same partial (RUN button under the page head) — `.runrow` / `.runlive` / `.pulse` styles in `app.css` (existing `pulse` token; `prefers-reduced-motion` honored via the existing media rule).
  - Test: `tests/test_m12_runsvc.py` (6) + `tests/test_m12_dashboard_run.py` (8), CPU-only: runsvc (fake `run_fn`, real threads — off-thread execution, `RunBusy` while in flight, unknown job rejected BEFORE the queue, retry flag passthrough, `default_run_fn` source binds `worker.run_job` + `worker_stages`, rejected reruns never queued); web (both routes: 200 + `HX-Redirect`, `RunUnknownJob` → 404 + `HX-Retarget` + not enqueued, `RunBusy` → 409 + flash, rerun → `retry=True`, list buttons only for `queued`/`failed`, zero buttons while `running`/`awaiting_qc`, partial routes exist and carry `hx-trigger="every 2500ms"` while running, NO route shadowing of M11 `/jobs/new` / M10b `/clips/{clip_id}/post`).
- ACCEPTANCE (venv): `python -m pytest tests/test_m12_runsvc.py tests/test_m12_dashboard_run.py -q` → 14/14; full `python -m pytest tests/ -q` → **1151 passed** (+14 over the 1137 M11 baseline; the single failure remains the PRE-EXISTING `test_faces.py::test_gpu_oracle_yunet_onnx_matches_cv2` env issue — untouched); `ruff check src/ tests/` → clean.
- LIVE VERIFICATION 2026-12-07 (user-initiated, 19 s smoke job `2088071c…`): `POST /jobs/<id>/run` → 200 + `HX-Redirect`; the pipeline REALLY ran off-thread (visible `running` → finished `failed` at the `scoring` stage with the correct VRAM guard: "GPU1 free VRAM 5404 MiB < required 12000 MiB" — GPU busy with other work, expected, NOT an M12 defect); job page then shows the **RE-RUN** button for that exact state; unknown id → 404; list + detail partial routes serve the shared fragments (single markup source).
- Scope respected: NO new GPU paths, NO new deps, `worker.run_job`/`worker_stages`/M1–M10 code UNCHANGED (delegated — M12 only SCHEDULES), `worker.lock` still the single run gate (dashboard + CLI share it), `post.lock` untouched, CLI `run --next/--loop` unchanged, partial-only rendering (no full-page polling, no markup duplication), existing `pulse`/`badge`/Runway tokens only (no new visual language), redacted error surfaces only.

## M13 — exposure beyond the SSH tunnel (SPEC DRAFT 2026-12-07 night; NOT DECIDED, NOT BUILT)
- Spec: `docs/spec/m13.md` — DRAFT, decisions m13-A + C-lane m13-1…m13-9 PENDING user picks. Answers "what would it take to make the dashboard a website": threat model T1–T6, three exposure levels (A tunnel-quo RECOMMENDED / B private mesh e.g. Tailscale / C public via reverse proxy), and 4 task lanes (M13a proxy+auth middleware, M13b CSRF, M13c audit+rate-limit, M13d worker isolation — the last also fixes the M12 "restart kills in-flight runs" wart). Loopback behavior must stay byte-identical when the proxy secret is unset (pinned by test). No code written from a DRAFT spec (repo rule).

## M13a/b/c — public-exposure security: accounts + CSRF + audit + SSRF guard (COMPLETE — 2026-12-08, branch `m13-auth`)
- Spec: `docs/spec/m13.md` **DECIDED 2026-12-08** (m13-A = C public domain; m13-3 AMENDED to real accounts — user wants to grant access to others; flat operator role; m13-6 worker isolation DEFERRED to its own card). Audit: `docs/SECURITY-AUDIT-2026-12-08.md` (route inventory + F1–F13 findings, all dispositioned).
- Code (additive only, ZERO new pip deps):
  - `src/clipper/auth.py` — scrypt password hashing (stdlib `hashlib.scrypt`, self-describing `scrypt$n$r$p$salt$hash`, constant-time verify, corrupt rows fail closed), users/sessions CRUD, session tokens `secrets.token_urlsafe(32)` stored **HASHED** (SHA-256, m13-8), fixed TTL (`cfg.web.session_ttl_days`, default 14), timing-safe unknown-user path.
  - `src/clipper/db.py` — migration **v5** (additive): `users` + `sessions` tables + `idx_sessions_username`.
  - `src/clipper/config.py` — `WebConfig` (`auth=false` default, `session_ttl_days`, `allowed_hosts`); `load_config` applies `CLIPPER_WEB_AUTH` as an env override ABOVE config.yaml (live-verify caught the yaml silencing the env knob).
  - `src/clipper/web/authsec.py` — ONE `AuthMiddleware` (installed by `create_app` ONLY when `web.auth`): session gate (HTML → 303 `/login?next=`, htmx//api → 401), Origin check on unsafe methods, CSRF double-submit (`X-CSRF-Token` header == `clipper_csrf` cookie; mismatch → 422 + `HX-Retarget: #flash`), JSONL audit log `<data>/run/audit.log` (ts/user/method/path/status — NEVER bodies), `/api/shutdown` rate limit 1/min (429), minimal security headers (nosniff/frame-deny/referrer-policy). Routes: `GET/POST /login` (open-redirect-safe `next`, login CSRF Origin-check, HttpOnly session + JS-readable CSRF cookies), `GET /logout` (session delete + cookie clear).
  - `src/clipper/web/templates/login.html` + `static/auth.js` (htmx `configRequest` CSRF header, raw-`fetch` wrapper for the exit button, 401 → `/login` redirect) + `base.html` (auth.js + "sign out" link, ONLY when `web_auth`) + login CSS.
  - `src/clipper/cli.py` — `clipper user add|list|remove|revoke-sessions` (CLI-ONLY account management; no signup route, ever).
  - `src/clipper/sources.py` — **m13-10 SSRF guard**: `assert_public_target(url, resolver=None)` resolves the host and refuses loopback/private/link-local/reserved targets BEFORE yt-dlp runs (wired into `download_and_ingest` before the worker lock); fail-open on DNS failure (tests stay network-independent; resolver injectable).
  - `deploy/` — `Caddyfile` (TLS + m13-7 security headers incl. CSP; app stays loopback), `clipper-web.service` (systemd, `CLIPPER_WEB_AUTH=1` via `/etc/clipper.env`), **F7 fix**: `clipper-llm.service` rebound `0.0.0.0` → `127.0.0.1`.
  - `config.yaml` — `web:` section documented (auth false default). Storage root chmod 775 → **770** (audit F8).
- Tests: `tests/test_m13_auth.py` (36, CPU-only, no network — SSRF resolver injected): hashing roundtrip/salts/corrupt-fail-closed; user+session lifecycle (hash-not-token storage, expiry, revocation); **knob-off contract** (no middleware, no /login route, byte-identical); gate (303/401/200, cookie flags, open-redirect refused, logout kills session); CSRF (missing → 422, header → pass, mismatch → 422, cross-Origin → 403); audit (POST lines, no bodies, anon attribution); shutdown 429; headers; SSRF (public passes, 7 private/metadata targets refused, DNS fail-open, download-lane wiring). Legacy DB tests updated for additive v5 (`>= 4` + version-stability).
- ACCEPTANCE (venv, this session): `pytest tests/test_m13_auth.py -q` → 36 passed; full `pytest -m "not gpu" -q` → **1285 passed, 1 deselected** (~30s); `ruff check .` → clean.
- LIVE VERIFICATION (this session, temp data dir + `CLIPPER_WEB_AUTH=1`, port 8901): anonymous `/` → 303 `/login?next=/`; anonymous `/api/status` → 401; wrong password → 401; correct login → 303 + `clipper_session`/`clipper_csrf` cookies; authed `/` → 200; POST stop w/o CSRF → 422, w/ CSRF → routed (404 unknown job), cross-Origin → 403; audit.log shows all three POSTs attributed to `testop`; `POST /jobs/new` with `http://127.0.0.1:8000/admin` and `http://169.254.169.254/...` → 422 flash "non-public address (m13-10 SSRF guard)"; security headers present.
- Residual accepted risks (recorded in spec + audit): m13-6 deferred (authenticated operator can still kill in-flight runs; audit log attributes it); m13-11 `ejs:github` remote component kept (supply-chain risk documented); SSRF guard fails open on DNS failure.

## M14 — state-change motion & feedback (COMPLETE — 2026-12-08/09)
- Spec: `docs/spec/m14-ux-motion.md` (DECIDED 2026-12-09). Keyed change-flash on polled swaps, terminal toasts, dropdown motion, intra-stage progress, mutation toasts, thumbnail shimmer; clip grid as its own sig-gated polled region; poll-while-queued + wake-on-tab-return.

## Post-milestone task cards (the current working unit — 2026-12-08 → 2026-12-10)
- `docs/spec/cards/design-repass-2026-12-08.md` — D0–D4 SHIPPED (Carbon & Verdigris accent, token sweep, copy/hierarchy, thumbnails + loading states); D5 pending.
- `docs/spec/cards/quickclip-2026-12-09.md` — Q1–Q6 **COMPLETE 2026-12-09**: duration bounds 30–180 s, friction-free force-select, Quick mode (pure `quick_split.py`, migration v6), format presets (v7), knob feedback, durable task queue (migration v8, `web/queue.py` supervisor + Activity tray, background downloads/rerenders).
- `docs/spec/cards/redesign-2026-12-09.md` — R1–R5 built ("Quiet Dashboard": tabbed job page via `web/tabs.py`, attention-grouped jobs list, clip accordion, single-pass row builders, motion M1–M6). R5 awaiting user visual acceptance.
- `docs/spec/cards/perf-2026-12-10.md` — **DRAFTED, NOT STARTED**: L1 long-segment (5–10 min) quick mode + P1 N+1 audit, P2 indexes, P3 HTTP caching, P4 lazy images, P5 optimistic UI.
- `docs/spec/cards/ui-audit-2026-12-10.md` — **U1–U7 SHIPPED 2026-12-10** (branch `ui-redesign-2026-12-10`): premium frontend audit (Phase One, browser-verified) + implementation — designed error pages + clip-detail 404 (F1/F10), copy pass (F5/F9), a11y finish h1/ARIA-tabs/landmarks/favicon (F3/F4/F12/F13), persistent clip action bar (F2), settings folds + one-primary + quiet delete (F7/F8/F14), exit-button htmx (F6), type-scale snap (F11). P3 F16–F18 optional remain. Suite 1539/1.
- `docs/spec/cards/studio-overhaul-2026-12-10.md` — **V1–V4 USER-ACCEPTED + DEPLOYED 2026-12-10** (branch `ui-redesign-2026-12-10`): premium SaaS studio overhaul on top of U1–U7 — persistent left sidebar app shell, job-head title + pipeline pill, registry badges/timecodes/score-pills/filters, style-inspector rail beside the clips grid. Suite 1567/1.
- `docs/spec/cards/gpu-roles-2026-12-10.md` — **W1–W4 MERGED + DEPLOYED 2026-12-10** (branch `gpu-roles-2026-12-10`, ff `e293b6a..deda94c`, prod schema v9, rbilal promoted admin): nvidia-smi GPU monitor (hand-rolled SVG sparklines, process table, admin-only power limit) + admin/user roles (migration v9, core last-admin guard, users admin UI, per-request shell identity) under a §Security checklist S1–S7. Suite 1612/1.
- ui-polish (no card — user-feedback fix) `59fc8e8` **DEPLOYED 2026-12-10**: sidebar-chip rail-overflow fix (monogram collapse ≤1100px/phone), GPU cards human-scale (GiB, fan row, envelope hint), process-path clamp, users `· you`. Suite 1618/1.
- `docs/spec/cards/downloads-gpuhist-2026-12-10.md` — **D1/D2/G1/G2 COMPLETE + DEPLOYED 2026-12-10** (branch `downloads-gpuhist-2026-12-10`, ff `2ee2f4a..33773f2`): iPhone-friendly downloads via `?download=1` on the existing hardened `/media` route (server-derived filenames — `<title>-clipNN.mp4` / `<title>-source.mp4`; no new route/param, auth/safe_join/Range pinned) + clean `.dlbtn` anchors (clip bar + job-head source video, poll-proof `has_proxy`) + server-side GPU history (per-uuid `deque(maxlen=30)` appended only on real driver reads, rides the `/api/gpu` envelope) + stateless `gpumon.js` (sparklines survive refresh/tab-switch — full chart on first paint). Suite 1640/1.
- `docs/spec/cards/phone-fit-2026-12-10.md` — **M1/M2 COMPLETE + DEPLOYED 2026-12-10** (branch `phone-fit-2026-12-10`, `b19a6bb`): killed the iOS zoom-out (clip page laid out 726px, job detail 438px at a 390px viewport → Safari zooms the whole session out) via `min-width: 0` containment (`.shellcol`, `.clip-layout` `minmax(0,…)` tracks) + nowrap-leak fixes (`.edtoggle`/`.scrubrow` wrap; global button nowrap inheritance beaten) + clip-preview phone quality (`playsinline`, natural height on phone). All pages 390px, desktop unchanged. Suite 1648/1.
- `docs/spec/cards/pipeline-speed-2026-12-10.md` — **P1–P4 LANDED 2026-12-10** (P1 `356d941` vectorized `decode_yunet`: detect 15.0→4.0 ms/frame, full-clip 87.8→19.7 s; P2 `10f7b7b` clip-parallel layout `cfg.faces.layout_workers=2`: worst job 630.9→74.7 s = 8.4×, byte-identical layout.json, workers=3 OOMs on the VRAM-starved GPU0; P3 `2b7a6e9` clip-parallel render: 1.06× only — 6-core box + shared GPU NVENC is the proven cap, kept default 2; P4 `1632e45` loud ASR CPU fallback: `last_load_note`→`asr_note.txt`→job-head warn line, batch/P100 proven dead [no ct2 batch API; P100 cc6.0 rejected]; suite 1685 green). P5 (concurrent jobs, per-GPU pinning) = separate future card. Branch `pipeline-speed-2026-12-10` awaiting ff-merge + rerun re-measure.
- `docs/spec/cards/multigpu-2026-12-10.md` — **P6/P5a/P5b LANDED 2026-12-10** (branches `postdeploy-2026-12-10` [C1 caption fix `28a7d0a` included] + `multigpu-p5b-2026-12-10`). Capability matrix PROVEN: NVENC+NVDEC work on ALL 3 GPUs incl. the P100s; ORT/ct2 reject the P100s (layout/ASR stay GPU0); Ollama defaults to GPU1. P6 = `render_workers=0` AUTO; P5a = `render.gpu_indices` GPU spread; **P5b = multi-job orchestration**: `worker.max_concurrent_jobs=2` → per-job flock + BLOCKING `gpu0.lock` serializing transcribe/layout across jobs; `RunQueue(max_concurrent=N)` multi-worker; **defaults baked in (render AUTO + all 3 GPUs) — no env management needed** (user directive). Remaining: P5c queue UI/state rows, P5d `/gpu` occupancy. Suite 1721 green.
- `docs/spec/cards/trimfix-fonts-2026-12-10.md` — **BOTH LANES SHIPPED 2026-12-10** (branch `trim-visibility-2026-12-10`): trim "does nothing" root-caused from audit.log (every trim POST was a 422 with an invisible error; re-renders were correct no-ops) → `bb3780b` (hxflash toast+scroll, gate-disabled save button with legacy floor mirrored, no-op tray note); 12 new SIL-OFL static caption fonts via install_fonts.sh (13 total, fc-scan inventory, picker verified) → `817bbc9`. Suite 1732/1.
- `docs/spec/cards/social-posting-2026-12-10.md` — **Y1 + T1 + I1 CODE SHIPPED 2026-12-10** (branch `social-posting-2026-12-10`): Y1 `clipper post-auth youtube` LIVE-run proven (user credentials at `/mnt/rai-storage/clips/credentials/youtube.json`); m10-12 fix (`3edadcc`) repaired the stale relative export path that would have blocked every live post; T1 `TikTokAdapter` + `post-auth tiktok` (token refresh w/ rotated-token persistence, FILE_UPLOAD, status poll); I1 `InstagramAdapter` + `post-auth instagram` + pure SigV4 signer (`s3sign.py`, proven vs the official AWS get-vanilla vector) on Cloudflare R2 (§2 option A adopted, zero new deps). `UNIMPLEMENTED_NOW` gate emptied — all four platforms now have live adapters. Suite 1813/1.
- **Y2 LIVE 2026-12-10 (session 3g)** — hold lifted by user; two REAL uploads to the dedicated **SnipSync** channel (`@snipsync-v8x`), both read-back-verified `private`: `shorts/sV-3LFXfXKk` (194 MB) + `shorts/hsTI6ItL9U0` (101 MB). Live lessons encoded: `posting.timeout_s` 30→600 (config.yaml), `401 youtubeSignupRequired` = account needs a browser-created channel first, and **m10-13** `clipper post --title/--description` per-post overrides (M4 metadata can be transcript junk; overrides ride the existing pure `PostingOverrides` channel). Suite 1816/1. REMAIN: T1/I1 live proofs (user actions: TikTok developer app; R2 bucket + Meta app), T2 audit flip, O1, O2 (dashboard post-form title fields), M4 metadata-quality card.
- Full session detail: AGENTS.md tail (2026-12-08/09/10 entries) + `docs/OPS-RUNBOOK.md` (systemd, AER, web-ctl).
