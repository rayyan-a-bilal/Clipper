# Clipper — open items (rewritten 2026-12-04; the M2-era content below is history, kept for reference)

## Currently open (as of 2026-12-07 — unchanged since 2026-12-04; see `docs/AUDIT-2026-12-07.md`)

Three items only. None blocks `clipper run` (M8 complete) or the dashboard (M9a-g complete) or the posting lane (M10a-d complete).

**GPU0 note (2026-12-07):** the 2080 Super is currently held by the strata local-model server (Qwen4-35B @ 256K, launched 17:04). Items 1–2 below need GPU0 free + agent stopped — wait for strata to be stopped.

**S6a eval (added 2026-12-12, lane B6 / session 5c):** the ClipAnything discovery EVAL+BUILD sub-steps need a **user-supervised session** — real gemma4:12b inference with strata stopped (strata currently holds GPU0 7 GB + GPU1 15.5 GB + GPU2 6.3 GB and serves the coding agent; the managed-runtime `MIN_FREE_VRAM_MIB=12000` guard fails on every GPU as of 2026-12-12). `gemma4:12b` is already in the model store (no download). The full protocol (conditions, 4 prompts, GO/NO-GO bar G1–G5, where to paste results) is frozen in **`docs/spec/studio-discovery.md` §6–§8**; the investigation/contract half of S6a is DONE — the eval session only evaluates and (if GO) builds. **EVAL RUNNER EXISTS (2026-12-14):** `scripts/discovery_eval.py` executes the whole frozen protocol (4 prompts, retry-then-degrade, G2/G4/G5 computed, G1 human-eyeball, §8-ready report); dry-run proven against job `dc8a9a9884c04480b4ac07d572f621dd`; real-run command + conditions in `docs/spec/studio-discovery.md` §6. **B7/S6b skip recorded 2026-12-12 (session 5d):** the loop checked the S6b lane as "skipped per S6a status (eval-pending)" — no fake UI over hypothetical discovery data; un-skip when this eval block resolves (GO → S6a BUILD first, then S6b; NO-GO → permanently skipped). **F6 PENDING branch SHIPPED 2026-12-13 (session 19, loop lane F6):** while the verdict stays PENDING, the studio Discover stage now shows the honest status panel (`DiscoverStage.tsx` — design, frozen eval bar, EVAL-PENDING status + this block's unblock path); the eval itself is STILL pending — this entry is unchanged until a user-supervised session records a verdict in `studio-discovery.md` §8.

> **2026-12-15 (session 31): ALL GPU-window items are consolidated into ONE
> manual checklist — `docs/OPS-RUNBOOK.md` §10** (strata serves the coding
> agent, so the loop can never free the GPUs; user runs §10 top-to-bottom in
> one window). Entries below stay as the detail records.

**CF-6 detection-reliability live proof (added 2026-12-18, session 71, lane CF-6 — D-CF-6-4):** CF-6 shipped CPU code + CPU tests only (GPU detection failure now degrades LOUDLY to a CPU YuNet re-run in job paths — `GpuFaceDetectionError` / `get_face_detector_resilient`, `docs/spec/m6.md` §M6i). The LIVE proof (worker-path layout on a real job; a cuDNN failure must complete the job with the honest studio note, never kill it) needs a GPU window → **`docs/OPS-RUNBOOK.md` §10 item 5**. Record the outcome in the CF-6 OUTCOME section of `docs/spec/cards/clip-flow-simplify-2026-12-18.md`.

### 1. GPU benchmark proofs owed (supervised session: GPU0 free + coding agent STOPPED)
```
cd /home/rbilal/clipper && source .venv/bin/activate && source scripts/cuda_env.sh
python scripts/bench_m6.py 7d187d989c2b453f838048b1aa2d1155   # paste output into AGENTS.md M6e entry
python scripts/bench_m7.py 7d187d989c2b453f838048b1aa2d1155   # paste output into M7f entry
```
Expected in both: `peak_gpu0_util > 0`, `nvenc_session_seen: true`, `encoder=h264_nvenc`.

### 2. Stale artifacts on the review job (TED-stage, low-confidence faces ~0.5 are NORMAL there)
The on-disk `layout.json`/`captions.ass` for job `7d187d989c2b453f838048b1aa2d1155` predate the M6g bridge_tracks + M7g/M7h fixes. Re-run (same GPU0-free conditions):
```
source scripts/cuda_env.sh
python scripts/layout_job.py 7d187d989c2b453f838048b1aa2d1155 --score-threshold 0.5
# expect layout: face_track (bridged persistence >= 0.6) or face_follow, face_track_count >= 1
python scripts/render_job.py 7d187d989c2b453f838048b1aa2d1155
```

### 3. M10x — platform adapters (externally blocked, own cards)
`TikTokAdapter` / `InstagramAdapter` in `src/clipper/adapters/post.py` are deliberate `NotImplementedError` (app-review/credentials first). YouTube + Manual are live.

---

## HISTORY (superseded — do not treat as current)

~~`# Clipper - BLOCKED Items`~~ (2026-11-18/19 content below). The two original items: real transcription (RESOLVED 2026-11-18 — faster-whisper `large-v3-turbo` transcribed job `72e7bb26e760466ea2ca31cc0d1ac021` on CPU int8) and the `clipper run` stub (RESOLVED by M8a/M8b/M8c — `worker.py` + `worker_stages.py` drive the real M1-M7 pipeline). M0-M4 completion notes from 2026-11-19 are preserved in `AGENTS.md` progress history.
