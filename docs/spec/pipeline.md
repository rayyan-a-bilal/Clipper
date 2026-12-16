# Clipper Pipeline Specification

## Overview
This document outlines the complete video clipping pipeline for producing high-quality vertical short clips from long input videos.

## Pipeline Stages

1. **ingest**: 
   - Watch folder / CLI / web upload
   - Idempotent file hash
   - Store in data directory

2. **probe/proxy**:
   - ffprobe metadata
   - 960x540@15fps proxy video
   - 16kHz mono WAV audio 

3. **transcribe**:
   - faster-whisper large-v3-turbo on GPU0
   - word_timestamps=True, vad_filter=True, condition_on_previous_text=False

4. **analyze**:
   - PySceneDetect shots
   - ffmpeg silencedetect -35dB/0.5s
   - RMS energy in 0.5s windows 
   - YuNet face detection on CPU at 3fps
   - IoU face tracking

5. **candidates**:
   - 3-8 sentence windows, 15-75s
   - Cheap heuristic score
   - Keep top 20

6. **LLM scoring (M5 — managed runtime, see `spec/llm.md` + `spec/m5.md`)**:
   - M5 manages an ephemeral `ollama serve` on 127.0.0.1:11435 with
     `CUDA_VISIBLE_DEVICES=1` (GPU1, first P100); the user's main Ollama on
     11434 is never touched; the child dies after the stage run
   - Model: gemma4:12b (reused from the existing model store, never re-downloaded)
   - Batch of up to 5 candidates (`scoring_prompt.md` rubric), HTTP via
     httpx, JSON-schema constrained (`format=schema` with `format="json"`
     + pydantic fallback, both recorded in `spec/llm.md`)
   - Retry up to `max_retries` (2); a failed batch REJECTS those candidates
     (never crashes the job)
   - Constants: `spec/m5.md` (single source of truth for M5b/M5c)

7. **selection/quality gate**:
   - Weighted score = 0.30*hook + 0.25*payoff + 0.20*self_contained + 0.15*emotion + 0.10*clarity
   - Gate: weighted >= 7.2, hook >= 6, self_contained >= 7
   - Target 3 clips, max 5
   - Dedupe overlap > 30%
   - Zero clips is a valid successful result

8. **cut refinement**:
   - LLM only proposes in/out 
   - Code computes final cuts from word/sentence boundaries
   - Padding, silence snapping <= 300ms, shot boundary snapping <= 400ms

9. **reframe render**:
   - Python/cv2 frameserver from ORIGINAL video to 1080x1920 mezzanine
   - CRF 14

10. **captions/compose**:
    - ffmpeg ASS captions + loudnorm I=-16:TP=-1.5:LRA=11 + h264_nvenc cq19, with libx264 fallback
    - Words -> ASS, <= 4 words/group, <= 20 chars/line, max 2 lines
    - \kf karaoke highlight yellow -> white, Montserrat ExtraBold
    - Size ~88, MarginV 450, safe zones (right 150px / top 220px)
    - ~~Hook overlay top, first 2.5s only~~ — hook overlay RETIRED by
      M7i-1 (2026-12-12, lane A3): not auto-burned anymore; ~~`hook_overlay`
      stays as metadata data for a future studio (S5) opt-in~~ SX-6
      (2026-12-16, session 50): the hookline FEATURE is gone — the field is
      optional/None on the models (legacy rows parse), never generated or
      shipped; the invisible M5 hook SCORING axis stays (selection-only)

11. **QC review**:
    - FastAPI + Jinja2 + HTMX
    - Preview, approve/reject, layout override, in/out nudge, caption edit, re-render, export

12. **export**:
    - Final vertical clips for social platforms

13. **future posting outbox**:
    - Outbox table + PostAdapter stub only in v1

## Data Flow
Every future stage: typed input -> JSON artifact with schema_version=1 -> typed output.

Stages must be resumable: skip valid completed stages.
## Decisions — studio source-stage audio (DATED 2026-12-12, lane A2 / card ui-retirement T2 item (a))

**Background.** The studio source player is silent BY M1 DESIGN: `adapters/media.py
make_proxy` renders `proxy.mp4` with `-an` (the 15fps proxy is a vision/analysis
artifact consumed by M3/M6), and the source audio lives in the SEPARATE `audio.wav`
artifact (16kHz mono PCM, extracted by the same `run_ingest` pass). User directive
(2026-12-12, session 3s): "There is no audio in the source" + "I want audio
available as well."

**Decision D-T2A-1: player-side synced `<audio>` from `audio.wav` (additive; M1 UNCHANGED).**

- M1 is COMPLETE and its contract stays frozen: `make_proxy` keeps `-an`; ingest
  artifacts (`proxy.mp4`, `audio.wav`, `probe.json`) are unchanged; no re-ingest of
  existing jobs is required.
- Backend: the studio envelope `GET /api/ui/jobs/{id}/studio` gains ONE additive
  field, `audio_url` = `/media/jobs/<id>/audio.wav` when the file exists, else
  `null` (zero-is-valid — the served file rides the existing Range-capable
  `/media` route; no new route).
- Frontend: `VideoPreview` gains an OPTIONAL `audioSrc` prop — a hidden companion
  `<audio data-role="source-audio">` glued to the video clock: exact snap on
  `play`/`seeked`, `playbackRate` mirrored, drift-corrected (resnap) only when
  |Δ| > 0.25 s on `timeupdate` (event-driven; no rAF loop). The R3 clip editor is
  unaffected — `final.mp4` carries burned-in audio natively.
- Honest quality note: `audio.wav` is the 16kHz-mono ANALYSIS extraction — audible
  preview, NOT hi-fi. The existing source download anchor (D1/D2) remains the
  full-quality path. If hi-fi in-player audio is ever wanted, that is a NEW spec
  decision (a dedicated playback audio artifact), not a change to this one.

**Rejected alternatives (recorded so they are not relitigated without cause):**

1. *Audio inside the proxy* — requires an M1 contract change (dated spec entry +
   re-encode/re-ingest of EVERY existing job) and fattens the 15fps vision proxy
   that M3 (silence/energy) and M6 (vision segments) consume. Disproportionate
   for a preview-listen feature.
2. *Stream audio from the original source via `/media`* — original quality, but
   couples playback to the source file's lifetime (downloads/uploads can move or
   be cleaned), pulls a full-size file for an audio track, and the source path is
   not a job artifact (the studio envelope reads job-dir artifacts only).
