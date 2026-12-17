# Clipper — Slim Startup Override (AGENTS.override.md)

> Pi-only optimization: this file REPLACES `AGENTS.md` at Pi startup in this directory.
> `AGENTS.md` is untouched on disk and remains the full git-tracked history.
>
> **SIZE LAW (user directive 2026-12-16):** this file is EDIT-IN-PLACE state — §Current status
> stays ≤15 lines and the rules below are only edited when a rule changes. NEVER append session
> blocks here (that is how it reached 133 KB). Session detail goes in the `AGENTS.md` dated
> entry and nowhere else at startup-load time.

## Where everything lives (read on demand — never wholesale)
- **Full project history + dated session log**: `AGENTS.md` (~530 KB — `grep -n "^## " AGENTS.md`,
  then read only that line range)
- **Milestone history/index**: `docs/spec/milestones.md`; per-milestone specs: `docs/spec/m*.md`
- **Task cards (the working unit — lane verdicts + outcomes live HERE)**: `docs/spec/cards/*.md`
- **Operating rules, paths, venv ritual, acceptance commands, harness law**:
  `.agents/skills/clipper-project/SKILL.md` (load for ANY clipper task)
- **Web/dashboard work**: `.agents/skills/clipper-ui/SKILL.md`
- **Pipeline code work**: `.agents/skills/clipper-codegen/SKILL.md`
- **Security/ops audits & runbook**: `docs/SECURITY-AUDIT-*.md`, `docs/OPS-RUNBOOK.md`
- **Blockers + user-supervised queue**: `BLOCKED.md`
- **Global engineering skills** (`~/.agents/skills/`): `senior-debugging`, `pre-landing-review`
  (two-axis diff review before merge), `blast-radius`, plus UI/UX: `senior-ui-ux`,
  `ui-ux-pro-max`, `awesome-design`

## Session loop (2026-12-10, user-directed) — one fresh session per task
The project runs as a LOOP: each task is one fresh pi session started with
`/next-lane` (template: `.pi/prompts/next-lane.md`; optional arg = card slug). The invariants:
1. **Card = queue.** The only thing that says "what's next" is the Status section of
   `docs/spec/cards/*.md` (oldest unchecked lane, no BLOCKED).
2. **Baseline gate.** `python -m pytest -q` + `ruff check .` green BEFORE writing code; red tree
   = stop and report, never build on red.
3. **One lane per session.** Red-green TDD, then pre-landing-review on the diff, then gates
   again. No opportunistic work.
4. **Docs sync is the handoff.** Card status flip + AGENTS.md dated entry + override §Current
   status (EDIT IN PLACE — see SIZE LAW) + SKILL.md facts. A session that ships without them
   BREAKS the loop.
5. **Branch per card; the session merges its own clean lane** (AMENDED 2026-12-12, user standing
   GO: "keep going and merging in main after each branch is clean"). Code work happens on
   `<milestone>-<slug>` branches; when a lane is green + pre-landing-review clean + docs synced,
   the session itself merges: `git rebase main` if diverged → `git merge --ff-only <branch>` →
   `git push --no-verify origin main` (the standing GO is the bypass authorization) + push the
   branch. NO merge when red / unfixed review findings / BLOCKED / user withheld for that lane.

## Development Environment
- Python 3.11 (`.venv/bin/python` — no bare `python` on PATH)
- pydantic v2 · typer · ruff · pytest

## Architecture
- All data contracts live ONLY in `src/clipper/models/`
- All GPU/ffmpeg/network/model access must go through `adapters/`
- Every adapter must have a CPU-only Fixture/Mock for tests
- Pure logic must be separated from I/O
- Tests must never require GPU, CUDA, live LLM, model downloads, or root

## Constraints
- No new dependencies without asking first
- No sudo/systemd/model downloads (AMENDED 2026-12-10: the dashboard legitimately runs as
  systemd `clipper-web.service` — restart via user-run `clipwebrestart` / runbook §2; still no
  NEW sudo/systemd units or model downloads without asking)
- `onnxruntime-gpu` 1.32 needs cuBLAS-13 + cuDNN-9 (not system-wide, no sudo) — they exist as
  user-local pip packages; GPU jobs run as: `source scripts/cuda_env.sh && python scripts/<job>.py …`
  (2080S cc 7.5 only; P100s cc 6.0 unsupported by ORT 1.32 CUDA EP)
- One milestone at a time only
- **Branch segregation ENFORCED locally**: `.git/hooks/pre-push` blocks pushes of non-docs paths
  to `main` (whitelist: `AGENTS.md`, `AGENTS.override.md`, `docs/**`, `.agents/**`). Deliberate
  bypass: `git push --no-verify` (authorized by invariant 5's standing GO). Hook is local —
  re-create if `.git` is rebuilt.
- Blocked after 3 attempts → write BLOCKED.md and ask
- **STANDING DESIGN DIRECTIVE (user, 2026-12-12): the studio glass paradigm is the quality bar
  for the jobs page and EVERYTHING added to the service** (S0 glass tokens/primitives, D1 rules,
  ban-guard clean, dark default). Product shape target: OpusClip clone
  (`docs/spec/cards/opus-intake-2026-12-12.md` — COMPLETE).
- Definition of done: acceptance commands pass, ruff clean, tests green

## Milestones
M0–M12 COMPLETE (scaffold → ingest → transcription → scenes → candidates → LLM scoring →
face/layout/crop → GPU render+captions → worker orchestration → QC dashboard → posting outbox →
URL sources → dashboard-run). Since then: card-based lanes — studio-redesign S0–S7, ui-retirement
T0–T3, video-editor V0, dashboard-evolution D0–D5, social O0–O2, product-refinement F1–F9,
manual-crop G1–G5, subject-track UR-1…UR-6a, metadata-quality MQ-1/2, studio-ux UX-1…4,
sources-vault SX-1…6, studio-followups SU-1…3. Detail: `docs/spec/milestones.md` + cards.

## Testing Rules
- All tests CPU-only; no GPU/CUDA, no live LLM, no model downloads, no root
- Frontend ship gates add: ban-guard + tsc + build; shipped UI gets a CDP real-browser check
  (clipper-project SKILL §Verification harness law)

## Current status (EDIT IN PLACE — last updated 2026-12-16, Phase SP queued)
- **Loop: Phase SP QUEUED** (card `docs/spec/cards/sources-polish-2026-12-16.md`, ROLLING
  design card). **SP-7 audit SHIPPED** → `docs/spec/design-audit-2026-12-16.md` (button
  taxonomy + 30-file census, 17-row motion census, framer map, shell verdict D-SHAFT-1: left
  rail retired → top-right trigger + w-72 right nav drawer, dock mutual exclusion). RUN ORDER:
  SP-1 card parity + "Manual" (seed p-3 fix UNCOMMITTED on main — SP-1 branches carrying it)
  → SP-8 framer-motion + tokens → SP-5 shell drawer → SP-6 GlassButton → SP-9 motion
  showcase → SP-10 grid reflow → SP-11 button sweep → SP-4 test triage. framer-motion GO
  (D-SP5-1), compositor-only 120fps, slides ≤250 ms (D-SP5-3), backend unfrozen (D-SP5-4).
  SP-2/3 SCRAPPED. Verdicts: card §0.5; audit = binding discovery.
- **Repo:** `main` == `origin/main` + DIRTY tree (SP-1 seed: SourcesPage p-3 +
  rebuilt dist); suite **2598/1**, ruff+ban-guard+tsc+build clean.
- **DATA ROOT RESET (2026-12-16):** `/mnt/rai-storage/clips` wiped/rebuilt — all old job IDs in
  docs are dead. Live: 1 queued job `172fc2dea407422698cbb27174dbe97a`, 1 vault source.
- **Prod:** systemd `clipper-web.service`, auth ON; everything since ~session 3u needs the user's
  next `clipwebrestart` to go live.
- **User-supervised pending:** `clipwebrestart` · fresh dashboard job → M6/M7 bench proofs +
  manual-crop NVENC proof + S6a eval (GPU-free window, strata stopped; S6a needs ≥12 GB free
  VRAM) · UR-6 worksheet · MQ Tier B · TikTok/IG credentials · UR-5 (needs torch-install OK).
  Full list: `BLOCKED.md` + `docs/OPS-RUNBOOK.md` §10.
