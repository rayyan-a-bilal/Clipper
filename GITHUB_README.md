# Clipper — Local, Headless Video Clipping Pipeline + QC Dashboard

Clipper turns long-form video into short vertical clips. It runs a fully local, headless pipeline — ingest → transcription → scene analysis → candidate generation → LLM scoring → selection → GPU reframe/caption render — and ships a server-hosted **QC dashboard** (FastAPI + Jinja2 + HTMX) where clips are reviewed, edited, re-rendered, and queued for posting. No cloud services: ASR (faster-whisper), face tracking (YuNet/ONNX), rendering (ffmpeg NVDEC/NVENC), and the LLM (managed ephemeral Ollama) all run on the local GPUs.

## 📍 Current Status (2026-12-10)

| Area | State |
|---|---|
| M0–M4 — scaffold, ingest, transcription, scene analysis, candidates | ✅ complete |
| M5 — LLM scoring, selection, cut refinement, draft ClipPlans | ✅ complete |
| M6 — GPU face detection, tracking, layout decision, crop path | ✅ complete (incl. `face_follow` + track bridging) |
| M7 — GPU render (NVDEC/NVENC), karaoke captions, hook overlay | ✅ complete |
| M8 — worker orchestration (`clipper run`, one job at a time, resumable stages) | ✅ complete |
| M9 — QC dashboard: read + mutate (overrides, trims, rerender, batch, undo) | ✅ complete |
| M10 — posting outbox (YouTube/Manual adapters, dry-run default, worker + web) | ✅ complete (M10x platform adapters pending) |
| M11 — URL sources (yt-dlp download → ingest → job) | ✅ complete |
| M12 — run the pipeline from the dashboard (RUN/RE-RUN/STOP) | ✅ complete |
| M13 — public exposure: accounts + sessions, CSRF, audit log, SSRF guard | ✅ complete |
| M14 — state-change motion & feedback | ✅ complete |
| Quickclip card (Q1–Q6) — quick mode, format presets, **durable background task queue + Activity tray** | ✅ complete (2026-12-09) |
| Quiet Dashboard redesign (R1–R5) — tabbed job page, attention grouping, accordion, motion pass | ✅ built (R5 awaiting acceptance) |
| Perf card (L1 long-segment mode, query/index/caching/lazy-image/optimistic-UI lanes) | 📝 drafted, not started |

Suite: **1516 CPU-only tests green** · ruff clean · DB schema v8 · production runs as a systemd service behind a tailnet with auth on. Full history: `AGENTS.md` (authoritative log) and `docs/spec/milestones.md`.

## 🚀 Features

- **Full local pipeline** — faster-whisper ASR (GPU auto-ladder), scenedetect, YuNet face detection + tracking on GPU, heuristic candidates, LLM scoring via an ephemeral managed Ollama, deterministic selection + cut refinement (pure Python, no LLM at cut time).
- **GPU reframing** — 1080×1920 output via NVDEC/NVENC: face-follow zoom, full face_track, split-screen, facecam layouts; karaoke ASS captions + hook overlay burned in.
- **Format presets** — tiktok / shorts / square / landscape identities applied consistently through layout, captions, and safe zones.
- **Quick mode** — skip the LLM entirely: the whole video is split at sentence boundaries into ~2-minute segments, each becoming a clip (no scoring, no selection).
- **QC dashboard** — jobs list with attention grouping, tabbed job detail, clip accordion, 20+ caption/layout knobs with tier-1 CSS preview, trims, force-select, gate overrides, one-step undo, batch preview/apply, delete with outbox guards.
- **Durable background tasks** — downloads and re-renders enqueue into a sqlite task queue and run one-at-a-time under a worker lock (GPU safety by construction); the Activity tray on every page shows live progress, and queued tasks are cancellable.
- **Posting outbox** — eligibility checks, payload preview, dry-run by default, typed-confirm LIVE, retry/cancel, separate `post.lock` lane.
- **Security-hardened web surface** — scrypt accounts, hashed session tokens, CSRF double-submit, SSRF guard on downloads, URL id gating, CSP, login throttle, JSONL audit log.
- **Pure-core / I/O-edge discipline** — all contracts in `models/`, all GPU/ffmpeg/network I/O behind `adapters/` with CPU-only fixtures; every test is CPU-only (no GPU, no network, no model downloads).

## 🛠️ Requirements

- Python 3.11+ · FFmpeg (with NVDEC/NVENC for the GPU path)
- NVIDIA GPU for production speeds (RTX 20-series+ for the ONNX CUDA EP; CPU fallback paths exist for ASR/detection)
- Optional: Ollama model store for the LLM scoring stage

## 📦 Installation

```bash
git clone https://github.com/rayyan-a-bilal/Clipper.git
cd Clipper
python3.11 -m venv .venv && source .venv/bin/activate
pip install -e .
# manual assets (never done by tests):
bash scripts/install_models.sh   # YuNet face model
bash scripts/install_fonts.sh    # Montserrat caption font
```

Note: `scenedetect` must be installed with `--no-deps` and `cv2` from `opencv-python-headless` (the GUI OpenCV build fails on headless servers).

## 💻 Usage

### QC dashboard
```bash
clipper web --host 127.0.0.1 --port 8000   # production: systemd clipper-web.service
```
Auth is off by default (loopback/tunnel deployment); enable with `web.auth: true` or `CLIPPER_WEB_AUTH=1`, then manage accounts with `clipper user add|list|remove|revoke-sessions`.

### Pipeline
```bash
clipper ingest --source-path <video> --client <name> --niche <niche>
clipper download --url <https-video-url> --client <name>   # yt-dlp → ingest
clipper run <job-id> [--retry]          # full pipeline, resumable stages
clipper run --next [--loop]             # worker loop
```

### Clip-level operations
```bash
clipper rerender <clip-id> [--relayout] [--cpu-render]
clipper preview <clip-id> --at <seconds>
clipper approve|reject <clip-id> · clipper force-select <candidate> --reason "..."
clipper export <job-id>
clipper post <clip-id> --platform youtube_shorts   # dry-run by default
```

## 🧪 Testing

```bash
python -m pytest -m "not gpu"   # 1516 CPU-only tests
python -m ruff check .
```
Tests never require GPU, CUDA, a live LLM, model downloads, or root — every adapter has a CPU-only fixture.

## 📁 Project Structure

```
Clipper/
├── src/clipper/
│   ├── cli.py               # typer CLI (ingest/download/run/web/user/post/...)
│   ├── config.py            # pydantic-settings config (CLIPPER_ env + config.yaml)
│   ├── db.py                # sqlite WAL, additive migrations v1–v8 (jobs/clips/tasks/posts/...)
│   ├── models/              # all data contracts (schema_version=1)
│   ├── adapters/            # ALL external I/O: media/ASR/vision/faces/LLM/download/render/post
│   ├── stages/              # pipeline stages (ingest → render + quick_split)
│   ├── quick_split.py       # pure sentence-boundary segment packing (quick mode)
│   ├── layouts.py, tracking.py, cuts.py, captions.py  # pure logic, no I/O
│   ├── worker.py, runsvc.py, post_worker.py           # execution lanes + locks
│   ├── rerender.py, qc_edits.py, overrides.py         # QC service layer
│   └── web/                 # FastAPI + Jinja2 + HTMX dashboard
│       ├── routes.py, mutations.py, posts.py, runs.py, sources.py
│       ├── queue.py         # durable task queue supervisor + Activity tray
│       ├── auth.py / authsec.py  # accounts, sessions, CSRF, audit
│       └── templates/, static/
├── tests/                   # 1516 CPU-only tests
├── scripts/                 # per-stage runners, benches, installers, preflights
├── deploy/                  # Caddyfile, clipper-web.service (reference + installed)
├── docs/
│   ├── spec/                # milestone specs (m2–m14), contracts, cards/ (task cards)
│   ├── OPS-RUNBOOK.md       # production ops: systemd, auth, tailscale, monitoring
│   └── SECURITY-AUDIT-*.md
├── .agents/skills/          # project skills: clipper-project, clipper-ui, clipper-codegen
└── AGENTS.md                # authoritative progress log + operating rules
```

## 📚 Documentation

- `AGENTS.md` — authoritative progress log + operating rules (read first)
- `docs/spec/milestones.md` — milestone history; `docs/spec/m13.md`, `m14-ux-motion.md` — latest specs
- `docs/spec/cards/` — task cards (quickclip ✅, redesign ✅, perf 📝 drafted)
- `docs/spec/contracts.md` — data contract definitions; `docs/spec/scoring_prompt.md` — LLM prompt (canonical, mirrored in code)
- `docs/OPS-RUNBOOK.md` — deployment/ops runbook; `docs/SECURITY-AUDIT-2026-12-08.md` / `-09.md` — security posture
- `.agents/skills/` — the mental models for AI-assisted development on this repo (kept in sync every session by standing rule)

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/<slug>`)
3. Commit your changes (`git commit -m 'message'`)
4. Push to the branch and open a Pull Request

Project conventions live in `.agents/skills/clipper-project/SKILL.md` (paths, venv ritual, architecture invariants, definition of done).

## 📄 License

MIT License
