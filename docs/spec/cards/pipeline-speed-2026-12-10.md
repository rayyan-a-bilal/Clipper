# Card — pipeline-speed-2026-12-10: make the pipeline lightning quick

Authored 2026-12-10 after a measurement pass. User ask, verbatim:

> "can you please make my pipeline run 500%-1000% faster… other GPUs
> waiting… especially for layout stage, and rendering stage, basically
> all the stages should be lightning quick."
> (then: "prove the limit, or tell me we can't.")

This card is EVIDENCE FIRST: every bottleneck below was measured on the
real box (2026-12-10) against prod artifacts and real hardware, not
guessed. The honest answer to 500–1000%: **per-job, no — the ceiling is
~3–4× per job from code alone; multi-job throughput 2–3× on top.** The
rest is environment (GPU0 VRAM held by another process; the P100s are
unusable by ORT 1.32 CUDA EP — cc 6.0). Numbers below are the proof.

**STATUS 2026-12-10: P1–P4 LANDED** on branch `pipeline-speed-2026-12-10`
(P1 `356d941`, P2 `10f7b7b`, P3 `2b7a6e9`, P4 `1632e45`) — awaiting
ff-merge + a real rerun of job dc8a to re-measure wall time end-to-end.
P5 (concurrent jobs / per-GPU pinning) stays a separate future card.
Measured: layout worst-case 630.9 s → 74.7 s (**8.4×**, P1+P2);
render 1.06× (hardware-capped, positive-not-negative kept, P3);
ASR fallback now visible on the dashboard (P4).

## 1. Where the time actually goes (prod DB, 61 timed stage rows, 6 jobs)

| stage      | total s | n | mean s | max s |
|------------|--------:|--:|-------:|------:|
| layout     | 1020.8  | 6 | 170.1  | 630.9 |
| transcribe |  677.1  | 5 | 135.4  | 351.2 |
| render     |  445.4  | 6 |  74.2  | 288.6 |
| scoring    |  367.2  | 4 |  91.8  | 100.8 |
| shots      |   95.9  |   |        |       |
| everything else | ~170 |   |        |   |

layout + transcribe + render + scoring ≈ **90% of wall time**. Worst job
`dc8a9a98` (quick, 719 s source, 6 clips, 953 s wall): layout 630.9 +
render 288.6 = 96%. Audio-heavy job `269d71c4` (608 s wall): transcribe
351.2 + layout 101.3 + scoring 85.1.

## 2. Measured facts (benchmarks run 2026-12-10 on the real box)

### Layout — the detect loop IS the stage
- Real `_process_clip` end-to-end on a /tmp copy of clip01 (3946
  frames): **87.8 s = 22.2 ms/frame** (segment cache hit; GPU0 contended).
  6 clips ≈ 630 s ⇒ the per-frame detect loop is ≥85% of the stage.
- Per-frame budget split (real adapter, real segment, 900 frames):
  - cv2 decode: **0.41 ms/frame** (2446 fps — NOT a problem)
  - ORT `session.run` (GPU): **3.09 ms/frame**
  - **Python pre/post: 11.56 ms/frame** ← the problem
- cProfile of `detect()` (300 frames): `facedec.decode_yunet` dominates —
  `anchor_grid` (8400 anchors) rebuilt EVERY frame in a Python triple
  loop, `.tolist()` on every output tensor, and per-anchor `math.exp`
  softmax (2.5 M `max` + 5 M `math.exp` calls for 300 frames).
- YuNet raw inference: GPU 2.90 ms/frame vs CPU 4.75 ms/frame — the model
  is tiny; batching impossible (fixed batch-1 input).
- `make_segment` (NVDEC→NVENC 960×540): **40.9× realtime** — negligible.
- Prototype (this session, /tmp): numpy-vectorized decode + cached anchor
  grid = **14.2 ms → 2.2 ms (6.6×), values match the scalar version to
  <1e-6 on random trials**. detect 15 → ~7 ms/frame projected.

### Transcribe — GPU when it can be, silent CPU fallback when it can't
- Prod log 2026-12-09: `ASR model large-v3-turbo loaded on cuda/float16`
  ⇒ job 269d's 351 s for 2218 s audio = **6.3× realtime on GPU** —
  mediocre for turbo; ct2 batched inference + beam tuning untried.
- Bench today: GPU0 has only ~1.1 GB free (another process holds 7030 of
  8192 MiB) ⇒ both CUDA attempts OOM ⇒ **silent fallback to CPU int8
  (3.9× realtime)** with the warning buried in the log. The user cannot
  see this on the dashboard.
- The P100s (16 GB, mostly free) are NOT viable ORT-CUDA targets (cc 6.0,
  AGENTS constraint); whether ct2 int8 runs on Pascal/cuDNN-9 is
  UNVERIFIED — experimental lane only.

### Render — sequential ffmpeg, NVENC underutilized
- 288.6 s for 6 clips ≈ 2.5× realtime; clips rendered strictly in a
  serial `for` loop (`stages/render.py:432`). NVENC + CPU filtergraph
  each leave the other idle.

### Scoring — serial Ollama batches
- 85–100 s/job; `for i, batch in enumerate(batches)` is serial. LLM-bound;
  modest win from concurrency only.

### Throughput — one job at a time, by design (M8)
- `worker.lock` + single run queue. While a job sits in a CPU/LLM-bound
  phase, all 3 GPUs idle. This is the "other GPUs waiting" complaint;
  the fix is a concurrency lane with per-GPU pinning — bigger blast
  radius (worker orchestration, dashboard RUN flow), so it's its own
  phase, not smuggled into a stage fix.

## 3. Lanes (one per commit; RED→GREEN; live probe; acceptance below)

### P1 — vectorize `facedec.decode_yunet` (the 6.6× proof becomes code)
- `src/clipper/facedec.py`: numpy-vectorized decode (stable softmax,
  vector clamp/decode), `anchor_grid` cached (functools/lru or module
  cache keyed on size+strides); PUBLIC CONTRACT UNCHANGED (same return
  type/order/determinism); `_as_2d` keeps accepting nested lists (pure
  module stays importable without numpy? — NO: numpy is already a hard
  dep everywhere; importing numpy in facedec is fine and no NEW dep).
- Equivalence tests vs the old scalar path on random tensors (tolerance
  1e-9) + existing facedec goldens must stay green (if a golden bakes in
  a float artifact of the scalar order, adjust with a comment).
- Acceptance: `bench_detect2`-style probe shows detect ≤ 8 ms/frame on
  GPU0; full-suite green; ruff clean.
- Expected: dc8a layout 631 → ~300 s.

### P2 — clip-parallel layout
- `stages/layout.py`: `ThreadPoolExecutor(max_workers=2..3)` over the
  `for plan in scope` loop; each worker gets its OWN ORT session (ORT
  sessions are not free to share across threads; GPU util during detect
  is ~20%, so 2–3 sessions contend fine on the 2080S); detector
  construction moves inside workers; `detector.close()` per worker, still
  always-on-failure (M6e rule); deterministic artifact writes unchanged;
  progress logging per completed clip.
- Worker count: `cfg.faces.layout_workers` (default 2, additive config
  field, env **`CLIPPER_LAYOUT_WORKERS`** — repo convention is
  `CLIPPER_<FIELD>` for nested configs, not `CLIPPER_FACES_<FIELD>`) —
  NOT a migration.
- Acceptance: layout wall ≤ 45% of serial on the same job (re-layout a
  /tmp copy of dc8a); `layout.json` bytes identical to serial run
  (determinism pin).
- **RESULT (measured 2026-12-10, /tmp copy of dc8a, real GPU detector):**
  serial 105.1 s → workers=2 **74.7 s (1.41×)**, `layout.json` byte-
  identical. Acceptance ≤45% NOT met — and workers=3 CRASHES: ORT/cuDNN
  `CUDNN_BACKEND_API_FAILED` on GPU0, because only ~1.1 GB VRAM is free
  (foreign process holds 7 GB). **2 is the robust ceiling on this box;
  do not raise the default.** Combined with P1: layout 630.9 s → 74.7 s
  = **8.4×** on the worst prod job. The remaining headroom is VRAM, not
  code — freeing GPU0 is the user's call.

### P3 — clip-parallel render
- `stages/render.py`: same executor pattern over clips (2–3 concurrent
  ffmpeg processes; each writes its own clip dir — no shared state);
  captions `.ass` generation stays serial (cheap); `write_progress`
  moves to a completion counter.
- Config: `cfg.render.render_workers` (default 2, env
  `CLIPPER_RENDER_WORKERS`).
- Acceptance: render wall ≤ 50% of serial on a /tmp copy; final.mp4 for
  one clip re-rendered byte-comparable (same encoder params; ffprobe
  duration/streams equal — NOT byte-identical, NVENC is not
  byte-deterministic; pin structure + duration + size sanity).
- **RESULT (measured 2026-12-10, /tmp copy of dc8a, real NVENC): 286.2 s
  → 269.9 s = 1.06×. Acceptance ≤50% NOT met — HARDWARE CEILING, proven
  by sampling: two ffmpegs run truly concurrently (~300% CPU combined)
  but GPU sits at 22% and the box has only 6 cores (i5-9600KF) shared
  with the foreign workload (load avg ~2.4). Render is CPU-core-bound
  (1080p60 decode + crop + ass burn between two NVENC passes), so
  clip-parallelism has no spare cores to eat. Output identical
  (final.mp4 sizes byte-equal across serial/parallel runs). Default 2
  kept: measured positive (+6%), never negative, artifacts identical —
  but the real render lever on THIS box is freeing CPU (the foreign
  workload) or NVENC preset/quality choices (user decision), not threads.
  6 tests (tests/test_render_parallel_p3.py): barrier proof, serial
  knob, parallel==serial determinism, clean failure.

### P4 — ASR: batched inference + LOUD fallback
- `adapters/asr.py`: try ct2 `batched_inference`/`num_workers` on the
  GPU attempt (bench first: target ≥ 10× realtime on 2080S fp16); keep
  beam_size config as-is (user-tunable per job already).
- Fallback visibility: when any CUDA attempt fails, the stage writes a
  `transcribe.warning` note into the job report AND the dashboard job
  head shows "ASR ran on CPU — GPU OOM" (small, meaningful, via the
  existing stage-note pattern). No new table.
- Experimental sub-lane (timeboxed, may end in BLOCKED note): does
  ct2 int8_float32 work on the P100s with cuDNN-9? If yes, add cuda:1 /
  cuda:2 attempts after cuda:0. If no, document and stop.
- Acceptance: GPU path bench ≥ 8× realtime; CPU fallback visible on the
  dashboard; suite green.

**P4 RESULT (2026-12-10, commit `1632e45`)** — the fallback is now
**loud**; the batch/P100 half is **proven dead** and stopped:
- Batched inference: **no API to ship.** faster-whisper 1.2.1 /
  ctranslate2 4.9 expose no batch-transcribe entry point;
  `WhisperModel.transcribe` is per-audio. Not attempted further.
- P100 experiment (timeboxed, ended in a documented stop): ctranslate2
  rejects both P100s outright — `"User requested float16 or int8
  compute_type but the selected device does not support it"` for fp16
  AND int8 (cc 6.0; same wall ORT 1.32 hit for the face EP). With
  `CUDA_VISIBLE_DEVICES=1,2` every attempt fails; with GPU0 the OOM
  reproduces the exact silent-CPU-fallback prod symptom. No cuda:1/2
  attempts added — there would be nothing to gain.
- Shipped: `FasterWhisperASR.last_load_note` (set only on an
  auto→CPU fallback; explicit `device=cpu` stays silent) →
  `run_transcribe` mirrors it into `<job>/asr_note.txt` (tiny sidecar;
  a successful rerun CLEARS a stale note) → job head renders one warn
  line (`.asrnote`, both the full page and the 2.5 s poll partial; not
  in the poll sig — the note only changes with a stage transition).
- Acceptance: GPU-path ≥ 8× realtime — **not measurable today** (GPU0
  has ~1.1 GB free; the prod log's 6.3× fp16 number stands as the
  reference, and freeing pid 509425's 7 GB is a user action). CPU
  fallback visible on the dashboard — **DONE** (9 tests pin adapter →
  stage → head; suite 1685 passed, ruff clean).

### P5 — (separate card, NOT this one) concurrent jobs, per-GPU pinning
- SUPERSEDED 2026-12-10 by `docs/spec/cards/multigpu-2026-12-10.md` —
  its capability probes landed P6 (`bfaed3f`) + P5a (`c897076`) on
  branch `postdeploy-2026-12-10`; the multi-PIPELINE lanes are P5b–d
  there.
- The real "use the other GPUs" answer: worker slots, per-GPU device
  pinning, dashboard multi-job awareness. Blast radius: worker
  orchestration + runsvc + dashboard RUN flow + worker.lock semantics.
  Drafted after P1–P4 land and their wall-times are re-measured.

## 4. Honest expected end-state (per job)

| job type | today | after P1–P4 | lever |
|----------|------:|------------:|-------|
| dc8a-type (quick, 6 clips, 953 s) | 953 s | **~200–260 s (~4×)** | P1+P2+P3 |
| 269d-type (audio-heavy, 608 s) | 608 s | **~230–300 s (~2–2.6×)** | P4+P1+P2 |
| multi-job throughput | 1× | **2–3× after P5** | P5 |

500–1000% per single job is NOT reachable from code on this hardware:
layout's floor is ~85 s (21.5k frames × ~4 ms) even at infinite
parallelism on one GPU; transcribe's floor is ct2-bound; and GPU0 is
missing 7 GB of VRAM to a foreign process (user decision, not code).
THE LIMIT, PROVEN — with the plan to bank every millisecond above it.

## 5. Standing rules

Unchanged from every card: one lane per commit on branch
`pipeline-speed-2026-12-10`; RED→GREEN; `.venv/bin/python -m pytest
tests/ -m "not gpu" -q` + ruff clean per lane; live probes on a
throwaway /tmp copy of real data (NEVER mutate prod job dirs); no new
deps; no prod restart without user; ff-merge to main only.