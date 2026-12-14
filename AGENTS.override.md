# Clipper — Slim Startup Override (AGENTS.override.md)

> Pi-only optimization (2026-12-10, approved by user): this file REPLACES `AGENTS.md` at Pi
> startup in this directory. `AGENTS.md` is untouched on disk and remains the full git-tracked
> history. Rules below are a verbatim copy of AGENTS.md's current-rules sections — do not let
> them drift (see standing rule at the bottom).

## Where everything lives (read on demand — never wholesale)
- **Full project history + dated session log**: `AGENTS.md` (~230 KB — read specific sections only, e.g. `grep -n "^## " AGENTS.md` then read that line range)
- **Milestone history/index**: `docs/spec/milestones.md`; per-milestone specs: `docs/spec/m*.md`
- **Task cards (the working unit)**: `docs/spec/cards/*.md`
- **Security/ops audits & runbook**: `docs/SECURITY-AUDIT-*.md`, `docs/OPS-RUNBOOK.md`
- **Operating rules, paths, venv ritual, acceptance commands**: `.agents/skills/clipper-project/SKILL.md` (load for ANY clipper task)
- **Web/dashboard work**: `.agents/skills/clipper-ui/SKILL.md`
- **Pipeline code work**: `.agents/skills/clipper-codegen/SKILL.md`
- **Global engineering skills** (`~/.agents/skills/`): `senior-debugging` (debugging/architecture), `pre-landing-review` (two-axis diff review before merge — Standards + Spec), `blast-radius` (prove a change is safe by running code), plus UI/UX: `senior-ui-ux`, `ui-ux-pro-max`, `awesome-design`

## Session loop (2026-12-10, user-directed) — one fresh session per task
The project runs as a LOOP: each task is one fresh pi session started with
`/next-lane` (template: `.pi/prompts/next-lane.md`; optional arg = card
slug). The template carries the full ritual; the invariant five:
1. **Card = queue.** The only thing that says "what's next" is the Status
   section of `docs/spec/cards/*.md` (oldest unchecked lane, no BLOCKED).
2. **Baseline gate.** `python -m pytest -q` + `ruff check .` green BEFORE
   writing code; red tree = stop and report, never build on red.
3. **One lane per session.** Red-green TDD, then pre-landing-review on the
   diff, then gates again. No opportunistic work.
4. **Docs sync is the handoff.** Card status flip + AGENTS.md entry +
   override Current status + SKILL.md facts — the next session reads those,
   not chat history. A session that ships without them BREAKS the loop.
5. **Branch per card; the session merges its own clean lane** (AMENDED
   2026-12-12, user standing GO: "keep going and merging in main after
   each branch is clean"). Code work happens on `<milestone>-<slug>`
   branches (pre-push hook still blocks accidental main pushes); when a
   lane is green + pre-landing-review clean + docs synced, the session
   itself merges: `git rebase main` if diverged → `git merge --ff-only
   <branch>` → `git push --no-verify origin main` (the standing GO is the
   bypass authorization) + push the branch. NO merge when red / unfixed
   review findings / BLOCKED / user withheld for that lane.

## Development Environment
- Python 3.11
- pydantic v2
- typer
- ruff
- pytest

## Architecture
- All data contracts live ONLY in `src/clipper/models/`
- All GPU/ffmpeg/network/model access must go through `adapters/`
- Every adapter must have a CPU-only Fixture/Mock for tests
- Pure logic must be separated from I/O
- Tests must never require GPU, CUDA, live LLM, model downloads, or root

## Constraints
- No new dependencies without asking first
- No sudo/systemd/model downloads
- `onnxruntime-gpu` 1.32 needs cuBLAS-13 + cuDNN-9, which are NOT installed system-wide (no sudo). They exist as user-local pip packages in the comfy-cli venv — `scripts/cuda_env.sh` sources `LD_LIBRARY_PATH` (`nvidia/cu13/lib` + `nvidia/cudnn/lib`) and pins `CUDA_VISIBLE_DEVICES=0` (2080S, cc 7.5; P100s cc 6.0 unsupported by ORT 1.32 CUDA EP). Run GPU jobs as: `source scripts/cuda_env.sh && python scripts/<job>.py ...`
- One milestone at a time only
- **Branch segregation is ENFORCED locally** (2026-12-10, user-approved): `.git/hooks/pre-push` blocks pushes of non-docs paths to `main`. Whitelist: `AGENTS.md`, `AGENTS.override.md`, `docs/**`. Code work goes on a branch (`<milestone>-<slug>`), pushed as a branch. Deliberate bypass: `git push --no-verify`. The hook is local (not git-tracked) — re-create it if `.git` is ever rebuilt.
- Blocked after 3 attempts -> write BLOCKED.md and ask
- **STANDING DESIGN DIRECTIVE (user, 2026-12-12): the studio glass paradigm is the quality bar for the jobs page and EVERYTHING added to the service from now on** (S0 glass tokens/primitives, D1 rules, ban-guard clean, dark default). Target product shape: **OpusClip clone** — card `docs/spec/cards/opus-intake-2026-12-12.md`.
- Definition of done: acceptance commands pass, ruff clean, tests green

## Milestones (current — the block above this line was the SUPERSEDED pre-M5 plan; replaced 2026-12-04)
M0 - Scaffold / CLI / DB (COMPLETE, incl. init-timeout fix)
M1 - Ingest: probe, proxy, audio (COMPLETE)
M2 - Transcription (COMPLETE)
M3 - Scene/shot analysis (COMPLETE)
M4 - Clip candidates generation (COMPLETE)
M5 - LLM scoring + selection + cuts + draft ClipPlans (COMPLETE, M5a/b/c)
M6 - GPU face analysis, tracking, layout decision, crop path (COMPLETE, M6a-g incl. face_follow + bridge_tracks)
M7 - GPU render NVDEC/NVENC + captions + hook (COMPLETE, M7a-h incl. Dialogue: case + karaoke fixes; bench proof pending)
M8 - Worker orchestration, one job at a time (COMPLETE, M8a/b/c — `clipper run` drives the real pipeline)
M9 - QC dashboard (server-hosted FastAPI/Jinja2/HTMX) (COMPLETE, M9a-g)
M10 - Posting outbox (COMPLETE M10a-d; M10x platform adapters REMAIN — own cards)
M11 - URL sources: YouTube → local file → queued job (COMPLETE 2026-12-07 — `yt-dlp` approved dep, `clipper download` + dashboard “New job from URL”)
M12 - Run pipeline from dashboard (COMPLETE 2026-12-07 — RUN/RE-RUN buttons (queued/failed) → off-thread `runsvc.RunQueue` → `worker.run_job` + prod runners (same as CLI); one job at a time; 2.5 s auto-refresh while running; CLI `clipper run` unchanged)

Open (2026-12-04): see BLOCKED.md — bench_m6/m7 proofs, TED-job relayout+rerender, M10x.
Opus-intake card COMPLETE (2026-12-12): O0 mirrors + O1 unified landing + O2 studio handoff all on `main`. T1mirror G3–G7 SHIPPED 2026-12-12 (session 3y). Known gaps live elsewhere — T1b classic-POST deletion (ui-retirement card, unblocked), studio S4a+ (studio-redesign card), M4 metadata quality.

## Testing Rules
- All tests must run in CPU-only environment
- No GPU/CUDA dependencies
- No live LLM calls
- No model downloads
- No root privileges required


- **AMENDED 2026-12-10**: the "no sudo/systemd" line above predates 2026-12-08 ops changes — the dashboard now legitimately runs as systemd `clipper-web.service` (sudo restart: `echo '<pw>' | sudo -S systemctl restart clipper-web.service`; see `docs/OPS-RUNBOOK.md`). Still no *new* sudo/systemd units or model downloads without asking.

## Current status (2026-12-14 session 28b — **S6a EVAL RUNNER SHIPPED + MERGED `main` @ `c53e2a4`** (branch `s6a-eval-harness`): `scripts/discovery_eval.py` runs the whole frozen discovery protocol in ONE command (4 frozen prompts, M5b retry-then-degrade, G2/G4/G5 computed + G1 human-eyeball marker, §8-ready markdown report, `--dry-run` CPU/MockLLM plumbing proof, `--json-dir` contract records); additive `DiscoveryEntry/Response/Artifact` models + `DISCOVERY_SYSTEM` prompt (existing prompts byte-untouched, pinned); dry-run proven against the real dc8a job (TED fixture dir is GONE from disk — use `dc8a9a9884c04480b4ac07d572f621dd`). 5 pins, suite **2150/1**, ruff+ban-guard clean. User-supervised runs remain: **S6a eval** (strata STOPPED + ≥12 GB-free GPU — conditions in `docs/spec/studio-discovery.md` §6, runner pointer recorded there + BLOCKED.md) and the **GPU NVENC proof of manual crop** (`clipper rerender <clip_id>` after setting a window in the studio ReframeStage; check `render.json` `manual_crop: true` + eyeball the crop).

(prior, 2026-12-13 session 28 — **manual-crop G5 SHIPPED + MERGED (loop lane G5, branch `manual-crop-g5` — LAST G LANE): the studio ReframeStage manual-crop UI is live. Spec-first 5 lane verdicts (`3dded75`) → feat `3609db2` + CDP-caught fix `f3cf4f2`. Editor envelope gains ADDITIVE `manual_crop` = `resolve_manual_crop(plan)` (always present, schema_version 1; optional TS field → stale server = honest AUTO; studio region fenced untouched). NEW `ManualCropPanel.tsx` (AUTO/MANUAL badge, on-demand opener, native-aspect proxy + normalized window rect over dimmed scrims, pointer drag + arrow keys, TIME-extent segment strip w/ slider handles — spatial w/h stays format-derived per D-MC-1, two-phase LOCAL draft → explicit APPLY, RESET TO AI, >1-window BLOCK note) + JSX-free pure `lib/manualcrop.ts` (cell mirrors `layouts._track_window`, clamp mirrors the merge origin clamp — pins run the REAL TS through node vs actual Python). CDP fix: fresh seed is NOT dirty (`touched`) — APPLY disabled until real interaction. 15 red-first pins; suite 2145/1, ruff+ban-guard+tsc+build clean; review 0 hard / 3 judgements; **CDP 22/22** (real drag Δ=120px zero writes → APPLY → disk+task+badge-from-reload → nudge/segment/reset/block/390px/console clean). **PHASE G COMPLETE — THE ORDERED LOOP QUEUE IS EMPTY; the next `/next-lane` run prints LOOP-DONE.** User planning pass owed: `clipwebrestart` (everything since session 3r invisible in prod), GPU NVENC proof of manual geometry (user-supervised), F9 build decision, multi-window/per-segment editor + F7 verdict as roadmap. **NEXT: LOOP-DONE — no unchecked lane remains**)

(prior, session 27 — **manual-crop G4 SHIPPED + MERGED (loop lane G4, branch `manual-crop-g4`): the manual-crop COMMIT CHANNEL is live. Spec-first 7 lane verdicts (`eb953eb`) → feat `0603efb`. NEW `qc_edits.set_manual_crop` beside `set_manual_cut` (trim-lane setter discipline — worker lock, validate-before-write, `manual=None` IS the clear path, duration bound = the clip's effective-cut length per G1 verdict 4; `ManualCropError` → `QCEditsError` VERBATIM, no new exception type). `mutations.apply_manual_crop` = the ONE body-parse copy — structured JSON `{"windows": [...], "clear": bool}` NOT `_flat_form`; `_MC_WINDOW_FIELDS` derived from the model; JSON-number honesty + explicit unknown-key refusal (extras never reach the model); clear≡empty≡absent → None, clear wins; 404 before 422. Mirror `POST /api/ui/clips/{id}/manual-crop` enqueues the EXISTING Q6 rerender task (`relayout=false` per G2 verdict 2) + dedupe honesty (`TaskAlreadyQueued` → 200 "already queued", never 409 after a saved write). 15 red-first pins incl. verbatim 422s + nothing-written + task-payload proof from the row. Suite 2130/1, ruff+ban-guard clean; review 0 hard / 3 judgements. No UI in this lane. **NEXT lane: G5 — studio ReframeStage manual controls** (last G lane: AUTO/MANUAL state, drag+resize over the proxy, keyboard-accessible, reset-to-AI; CDP drag probe end-to-end through this mirror). Prod STILL pre-restart until user runs `clipwebrestart`**)

(prior, session 26 — **manual-crop G3 SHIPPED + MERGED (loop lane G3, branch `manual-crop-g3`): render consumption — all 7 spec-first verdicts (`c226755` verdicts → `6506c0a` feat). `adapters/render.py` tiktok center_crop STATIC branch consumes the EFFECTIVE path's t=0 key (w/h = the M6e cell) when `resolve_manual_crop(plan).manual`; manual UNSET = `_CENTER_CROP_VF` BYTE-IDENTICAL (pinned); portrait45 + landscape fit_pad unchanged. NEW pure `manualcrop.clamp_notes` wired into `rerender_clip` as logged warnings (D-MC-5). ADDITIVE `manual_crop: bool = False` on `RenderArtifact` + `ClipLayoutArtifact` (schema_version stays 1); writers record the flag on render.json/layout.json. Worker first-render does NOT merge (verdict 3); face_track/face_follow ZERO adapter changes. 23 red-first pins incl. REAL-ffmpeg CPU proof (red|green split, cx=0.9 window provably MOVED the crop). Suite 2115/1; review 0 hard / 2 judgements / 1 flagged. HANDOFF: GPU NVENC proof = user-supervised, recorded-not-blocking. NEXT was: G4 mirror + service — SHIPPED session 27, see above. Prod STILL pre-restart until user runs `clipwebrestart`**)

(prior, session 25 — **manual-crop G2 SHIPPED (loop lane G2, branch `manual-crop-g2`): resolution + dirty-set + rerender wiring. `overrides.resolve_manual_crop(plan) -> ResolvedManualCrop` (NEW model beside `ManualCrop`, m9-9 shape `manual`/merged `windows`/`sources {"crop_path": clip|ai}`; resolution NEVER rejects — validation stays in `manualcrop.validate_manual_crop`, G4 owns the 422 coercion) + `"manual_crop"` OWN dirty token (verdict 2: video pass but NO relayout — not a layout alias) + `rerender_clip` merges the EFFECTIVE path via `merge_manual_path` with source dims from the clip's own `layout.json` (lands on the `render_plan` copy — input plan never mutated; `ManualCropError` → concrete `RerenderError`) + `"manual_crop"` in `_FIRST_RENDER_CLEARED_FIELDS` + preview staleness; `None` ≡ empty-windows normalized. 18 red-first pins incl. end-to-end through the REAL `FixtureRenderAdapter` (crop.cmd differs in-window; BYTE-IDENTICAL when unset). Suite 2092/1, ruff+ban-guard clean; review 0 hard / 2 judgements / 1 flagged (center_crop + manual = geometry no-op until G3 — card lane order). Commits `17b6dac` (verdicts) → `482cddc` (feat). **NEXT lane: G3 — render consumption** (center_crop explicit-window static variant + D-MC-5 render.json/layout.json honesty flags — G2 verdict 7 deferred them there; CPU-fixture proof, GPU proof recorded-not-blocking). Prod STILL pre-restart until user runs `clipwebrestart`**)

(prior, session 24 — **manual-crop G1 SHIPPED + MERGED (loop lane G1, branch `manual-crop-g1`): contract + pure core. `ManualCrop`/`ManualCropWindow` additive `ClipPlan.manual_crop` (M9 pattern, schema_version stays 1, pre-G1 rows → None pinned) + NEW pure `src/clipper/manualcrop.py` (`ManualCropError(ValueError)`, `validate_manual_crop` sorted/disjoint/bounds/finite-centers/optional duration, `merge_manual_path` per-KEY D-MC-3: even-int clamp + gap fallback + first-match adjacency + keep-input w/h + input-never-mutated; unset/empty → input list IDENTITY = byte-identical render). Lane verdicts recorded spec-first (`a44ea47`) incl. the even-rounding amendment note: D-MC-3's "even ints like the AI grid" vs the VERIFIED arbitrary-int AI convention — manual applies D-MC-3 even (4:2:0-safe), AI path untouched. 26 red-first pins; two m9 additive-field fences re-aimed (Q4 pattern); suite 2074/1, ruff+ban-guard clean; review 0 hard / 2 judgements / 1 flagged (keep-input w/h = verdict 5). Commits `a44ea47` → `1423bba`, merged `--ff-only` + pushed. **NEXT lane: G2 — resolution + dirty-set + rerender wiring** (`overrides.py` CLIP-layer precedence + `"manual_crop"` dirty token + effective path through the rerender lane). Prod STILL pre-restart until user runs `clipwebrestart`**)

(prior, session 23 — **USER DECISION: manual crop IN ("I need this feature" — face tracking drifts on zoomed-out scene switches); card `docs/spec/cards/manual-crop-2026-12-13.md` PLANNED, Phase G lanes G1-G5 queued (G1 contract/pure core → G2 resolution+dirty+rerender → G3 render consumption → G4 mirror/service → G5 studio ReframeStage drag UI; AUTO stays default, manual wins where set; additive M9-pattern `manual_crop` field merged into the EXISTING CropKey channel at resolution — face_track render needs zero filter changes); un-skips product-refinement F7 via path (a); F9 stays the auto-side companion; docs-only session, prod STILL pre-restart until user runs `clipwebrestart`**)

(prior, session 22 — demoted (2026-12-13 session 22 — **product-refinement F9 INVESTIGATION COMPLETE + MERGED (loop lane F9, branch `product-refinement-f9`, docs-only): Reframe intelligence map. Deliverable = `docs/spec/studio-reframe.md` (S6a-shaped): §2 capability map VERIFIED AGAINST CODE (facedec/tracking/layouts/shots/words+sentences/energy/FormatPreset — all persisted per clip ⇒ a reframe-intelligence pass needs ZERO new inference and ZERO GPU); §3 tiered new-work map (Tier 1 pure correlation: speech-linked crop focus + deterministic genre heuristics + N-column panel extension; Tier 1b optional LLM genre fallback on eval evidence only; Tier 2 diarization/segmentation = user-gated future option ONLY); decisions D-F9-1…5 (tiering; honest naming — "speech-linked crop focus", never "active speaker detection"; deterministic genre first; advisory/degrade-to-absent with layout core FROZEN per card §3; eval bar frozen before any run); frozen contract draft (additive `focus`/`genre`/`genre_evidence` fields, Q4 additive-default pattern) + frozen eval bar G1–G5 + ReframeAnything honesty note (proprietary — equivalent capabilities on our stack, no cloning language). Verdict: INVESTIGATION COMPLETE — BUILD PENDING, not NO-GO; unlike S6a the eval is CPU-only runnable from existing artifacts (needs a one-page human labels file) and a BUILD card of its own is the other gate. No BLOCKED.md entry. Suite 2048/1 + ruff green pre/post; loop grammar pins 5/5. **PHASE F COMPLETE — THE ORDERED LOOP QUEUE IS EMPTY; the next `/next-lane` run prints LOOP-DONE. User planning pass owed: F9 build decision, F7 un-skip decision, `clipwebrestart` (everything since session 3r invisible in prod).**)

(prior, session 21 — **product-refinement F8 SHIPPED + MERGED (loop lane F8, branch `product-refinement-f8`): Reframe batch layout updates. Studio ReframeStage multi-select applying format/style-preset/layout-knobs to N clips through the EXISTING per-clip mirrors (job-page BatchApplyPanel NOT duplicated). Studio envelope regions gain 4 additive carry fields (`style_id`/`font`/`safe_zone_platform`/`layout_overrides`, same rail plan, zero new endpoints; stale server → honest degradation) — the batch CARRIES each clip's current layer because `apply_layout` REPLACES it (hazard-pinned); default keep-current-per-clip. `BatchReframeSection.tsx`: pure zero-write preview → explicit "APPLY TO N CLIP(S)" → sequential per-clip loop, own try/catch, verbatim rows, "N updated · M failed", NO fake undo. 16 red-first pins; suite 2048/1, ruff+ban-guard+tsc+build clean, CDP 32/32 (held worker lock → 3 verbatim 409 rows + zero disk writes; carry preserved clip01's font; format-only portrait45 pass; 390px; console clean); review 0 hard / 2 judgements. Key commits `72a2813` (decisions) → `4e89f1b` (feat). Harness lessons: mutation mirrors 404 without `clips` DB row twins in the seed; flock-holder sidecar must mkdir `run/` first; console logs intentional probe 409s. NEXT lane was: F9 Reframe intelligence: investigation — SHIPPED session 22, see above. Prod STILL pre-restart until user runs `clipwebrestart`**)

(prior, session 20 — **product-refinement F7 SKIPPED (loop lane F7, branch `loop-f7-skip`, docs-only): the manual-crop commit channel the lane's acceptance presupposes DOES NOT EXIST — verified in code: `LayoutOverrides` = 3 knobs `extra="forbid"` (no geometry field, nothing smugglable); NO clamp logic on the layout path; `layout_source="manual"` = forced layout CHOICE (algorithm), not manual geometry; crop windows live in the frozen M6e/render core, so persisting one is a contract change card §3 forbids without its own card. Drag UI without a commit channel = no-op control at render time (trim-incident dishonest-UX class) — NOT attempted. Card §F7 carries the 4-point evidence + the UN-SKIP decision the USER owes: (a) own manual-crop contract card first (scoping sketch in the card) then the UI lane becomes buildable as specced, or (b) drop F7. **F8 verified UNAFFECTED** (batch layout rides existing `/format` + layout-knob mirrors). Suite 2032/1 green pre/post (no code). **PUSHES ALL LANDED at session close (network returned): `main` `1b84596..b35ac03` (clears the session-19 pending F6 push) + branches `product-refinement-f6` + `loop-f7-skip`. Nothing pending.** **NEXT lane: F8 Reframe: batch layout updates.** Prod STILL pre-restart (pre-F1 + everything since session 3r) until user runs `clipwebrestart`**)

(prior, session 19 — **product-refinement F6 SHIPPED + MERGED (loop lane F6, branch `product-refinement-f6`): Discover stage — gated wiring, PENDING branch. S6a eval verdict is EVAL-PENDING (user-supervised GPU session; loop never runs the inference), so per card §F6 the studio Discover stage now ships the HONEST STATUS PANEL (`DiscoverStage.tsx`: what discovery is — Option A re-ranks the EXISTING M4 corpus, advisory + rank-limit; frozen decisions D-S6a-1…5; frozen eval bar G1–G5; EVAL-PENDING status + reason; BLOCKED.md + `studio-discovery.md` §6–§8 unblock pointers) with ZERO backend surface (D-F6-1…3 spec-first; contract-frozen pins fence `api.ts`/`uimutate.py`/`routes.py` against premature `discovery` wiring); generic discover stub REMOVED (S7 stub-survival pin re-aimed — STUBS now empty, regex relaxed for the empty table). 8 red-first pins; suite 2032/1, ruff+ban-guard+tsc+build clean, CDP 15/15 FIRST RUN on a seeded throwaway server; review 0 hard / 2 judgements. Key commits `a80e0de` (decisions) → `c6b1d74` (feat). **BLOCK RECORDED: the S6a EVAL+BUILD skip entry stands unchanged.** ~~NEXT lane: F7 Reframe: manual crop fine-tuning~~ (session 20: F7 SKIPPED — see above). Prod STILL pre-restart (pre-F1 + everything since session 3r) until user runs `clipwebrestart`**)

(prior, session 18 — **product-refinement F5 SHIPPED + MERGED (loop lane F5, branch `product-refinement-f5`): Candidates stage — the registry INSIDE the studio. Additive `registry` field on the studio envelope via the SAME `routes.candidate_registry` helper as the job-detail envelope (parity-pinned; zero new endpoints, zero new fetch families; additive optional `registry?`/`refined?` TS types, stale-server degrades honestly); `CandidatesStage.tsx` — GlassCard rows, shared `scoreTone`, the job page's EXACT decision vocabulary (parity-pinned), NAVIGATION-ONLY (refined-cut→region deep-link join ≤0.01 s → clip editor; miss/unselected → job page), quick-mode score-pill gate (QuietBadge), zero-is-valid triad; candidates stub REMOVED (S7 stub-survival pin re-aimed). 14 red-first pins (`tests/test_refinement_f5_2026_12_13.py`); suite 2024/1, ruff+ban-guard+tsc+build clean, CDP 16/16 FIRST RUN on a seeded throwaway server (the selected row's 30.0–62.0 refined window joins the rendered plan window and the click LANDS on the editor; quick job zero pills; artifact-less job shows the helper's pending note); review 0 hard / 2 judgements. Key commits `e482b57` (decisions) → `fa551d3` (feat). Harness lessons: seed conn held the WAL write lock while `Database.create_job` SILENTLY swallows "database is locked" (returns False) — commit per-iteration + assert; force-select word in a tsx COMMENT re-tripped the scanner fence. **NEXT lane: F6 Discover — HARD GATE on the S6a eval verdict (user-supervised GPU session; SKIP-record candidate until then).** Prod STILL pre-restart (pre-F1 + everything since session 3r) until user runs `clipwebrestart`**)

(prior, session 17 — **product-refinement F4 SHIPPED + MERGED: GPU page glass + VISIBLE process identity. Pure backend `hostmon.process_label` (NUL/space-joined cmdline → first meaningful token, interpreter+script join, dead-pid/empty → driver name, `…` truncation) surfaced as the ADDITIVE `label` field on every `GET /api/gpu` process row (zero new endpoints, D-F4-2); GpuPage containers → S0 GlassCard + glass-ctl buttons + PillInput/glass power form (D-F4-1); label rendered INLINE `p.label ?? p.name` with the full cmdline as tooltip (D-F4-3); behaviour-identical fence (D-F4-4). 16 pins red-first (`tests/test_refinement_f4_2026_12_13.py` — pure-function pins are REAL behaviour tests); suite 2010/1, ruff+ban-guard+tsc+build clean, CDP 14/14 on a throwaway server with REAL nvidia-smi (the strata pid proved live cmdline→label inline); CDP caught + fixed a REAL 390px overflow (user-column phone collapse, S2d law); review 0 hard / 4 judgements. Key commits `de333fb` (decisions) → `22f874e` (fixes). **NEXT lane: F5 Candidates stage: the registry inside the studio.** Prod STILL pre-restart (pre-F1 + everything since session 3r) until user runs `clipwebrestart`**)

(prior, session 16 — **product-refinement F3 SHIPPED + MERGED: glass unification — Outbox + Users. GlassCard containers + glass-ctl buttons + PillInput/glass selects + headline/data-role conventions; behaviour IDENTICAL (endpoints/poll gate/TERMINAL/m10-5 retry/admin gating/LIVE confirm pinned). 10 fence pins; suite 1994/1, CDP 21/21; review 0 hard / 2 judgements. Key commits `ec591cb` → `e4c32e2`**)

(prior, session 15 — **product-refinement F2 SHIPPED + MERGED (loop lane F2, branch `product-refinement-f2`): Projects open the studio directly — ProjectCard (grid) + JobRow (list) PRIMARY click/title → `#/job/<id>/studio` through ONE named `primary` var; QC/job-detail stays an explicit "QC / job detail" secondary (retirement gate honoured + pinned: JobDetailPage + `#/job/<id>` route untouched); the old "open studio →" link ABSORBED into the primary; Home recent-project cards re-aimed per §0.2 (Home stays routing/recency-only); no D1 pin needed re-aiming (verified); 7 fence pins red-first (`tests/test_refinement_f2_2026_12_13.py`); suite 1984/1, ruff+ban-guard+tsc+build clean, CDP 13/13 on a seeded throwaway server (studio player node persists across stage switches); review 1 hard (nested `<a>` first draft — fixed in-lane) / 1 judgement + 2 flagged additions. Key commit `30413c0`. **NEXT lane: F3 Glass unification: Outbox + Users.** Prod STILL pre-restart (pre-F1 + everything since session 3r) until user runs `clipwebrestart`**)

(prior, session 14 — **product-refinement F1 SHIPPED + MERGED (loop lane F1, branch `product-refinement-f1`): Home Needs-you jobs list REMOVED — Projects owns job lists — replaced by a quiet attention count chip ROUTING to `#/projects?filter=attention`, landing on the pre-filtered view via a sanctioned `?filter=` deep-link (App routes the query form; ProjectsPage seeds + validates it, unknown key → all; sidebar stays active); three-purpose contract RECORDED (card §0.1 + clipper-ui SKILL.md) + 7 fence pins red-first (`tests/test_refinement_f1_2026_12_13.py`), D2 pins re-aimed not deleted. Suite 1977/1, ruff+ban-guard+tsc+build clean, CDP 17/17 on a seeded throwaway server; review 0 hard / 1 judgement + 1 flagged addition. Key commit `13fa695`. **NEXT lane: F2 Projects → studio direct open.** Prod STILL pre-restart (pre-F1 + everything since session 3r) until user runs `clipwebrestart`**)

(prior, session 13 — **USER REVIEW → product-refinement card PLANNED: card `docs/spec/cards/product-refinement-2026-12-13.md`, Phase F lanes F1–F9 queued in the loop plan; NEXT: loop relaunch from F1 (Home de-dup) — docs-only session, prod STILL pre-restart until user runs `clipwebrestart`**)
(prior, session 12 — dashboard D3 SHIPPED + MERGED; PHASE D COMPLETE; loop QUEUE EXHAUSTED after 13 sessions, main @ 60dcb28, suite 1970/1)


(prior, session 11 — **dashboard D2 SHIPPED + MERGED (loop lane D2, branch `dashboard-evolution-d2`): Home page — spec-first D-D2-1…5 in the dashboard-evolution card BEFORE code: `#/` reworked into the REAL Home and `pages/JobsPage.tsx` DELETED (D-D1-1's promised absorption point) — Create panel = the EXISTING NewJobForm reused prominent + Needs-you via the SHARED JobRow module (quiet-when-idle); quick-start recipe cards read `lib/recipes.ts` (the ONE list — 5 live + 2 disabled soon) and drive the panel through a nonce `recipeRequest` prop into the form's single `applyRecipe` (a card never writes knobs); recent clips = THE ONE sanctioned additive `recent_clips` field on the EXISTING `GET /api/ui/jobs` (cap 8, job-recency order, rendered-only, accumulated inside the per-job `_clip_rail` read the thumbs already do — zero new endpoints, zero extra artifact I/O; real data only; stale server → section omits); recent projects = ≤4 newest job cards (shared primitives, read-only, View-all →); stats computed client-side (nothing fabricated); `scoreTone` moved to bits.tsx — ONE copy; D0/D1/P5c/T3/S2d pins re-aimed. 11 red-first pins, suite 1958/1, ruff+ban-guard+tsc+build clean, CDP 15/15 on a fresh-seeded server (quick clips never get a score badge; cap drops the OLDEST job; O0-mirror intake `{ok,task}` from the browser); review 0 hard / 3 judgements + 1 flagged addition (card §D2 lane outcome). Harness lessons: placeholder ≠ innerText; seeds need DB clips rows for counts; recency = newest first. Prod STILL pre-D2 docs until user runs `clipwebrestart`. **NEXT lane: D3 Asset Library (read-only `GET /api/ui/assets` over on-disk artifacts; replaces the D0 stub)**)

(prior, session 10 — **dashboard D1 SHIPPED + MERGED (loop lane D1, branch `dashboard-evolution-d1`): My Projects page — spec-first D-D1-1…5 in the dashboard-evolution card BEFORE code: `#/projects` upgrades from the D0 jobs-list alias to a dedicated ProjectsPage while `#/` stays the UNCHANGED JobsPage until D2 (D-D0-1's interim duplication ends on the projects side, redirect-free) + LANE-TIME ENVELOPE VERIFICATION FOUND `client` MISSING from `GET /api/ui/jobs` (jobs table has the column) → ONE sanctioned additive field on the existing single-pass SELECT (zero new queries/endpoints; optional in the TS type), NO per-status clip-count map + ONE behavior copy — JobRow/ClipThumbs/job-actions-hook/runq-summary extracted wholesale from JobsPage into `components/JobRow.tsx` + grid (default)/list views with persisted toggle `clipper.ui.projectsview` + client-side search (title/client/niche) + filter chips all/needs-you/in-flight/done/failed (unknown states never invisible) + sorts newest/oldest/most-clips + honest empty/miss states; card actions = parity + the named open-studio link. 12 red-first pins, suite 1947/1, ruff+ban-guard+tsc+build clean, CDP 24/24 on a seeded throwaway server; review 0 hard / 2 judgements (card §D1 lane outcome). Harness lesson: CDP needs FRESH seed + FRESH browser profile; probe the component's real contract, not assumed markup. Prod STILL pre-D1 docs until user runs `clipwebrestart`. **NEXT lane: D2 Home page (recipe quick-start cards over the O0/O1 mirrors + recent projects/clips; `#/` reworked from JobsPage — D-D1-1's promised absorption point)**)

(prior, session 9 — **dashboard D0 SHIPPED + MERGED (loop lane D0, branch `dashboard-evolution-d0`): sidebar IA / nav refresh — spec-first D-D0-1…4 in the dashboard-evolution card BEFORE code: FULL nav grammar on the glass rail (Create: Home / My Projects / Asset Library · Post: Outbox · System (admin): GPUs/Users) with honest interim route mapping (`#/` unchanged redirect-free = D2's future Home; NEW `#/projects` = the same jobs list until D1; NEW `#/assets` = under-construction stub per the S2 StageStub precedent until D3) + workspace identity chip on the EXISTING `/api/ui/me` fetch (username + role from real data; empty/failure = brand-only, nothing fabricated) + section headings expanded-state-only (collapsed/icon rail unchanged) + back-links re-aimed (JobDetailPage + ClipEditorPage → `#/projects`) + fake-Opus-items fence (no Calendar/Analytics/Social/API-access tokens in Sidebar source). 9 red-first pins, suite 1935/1, ruff+ban-guard+tsc+build clean, CDP 20/20 (six items w/ D0 hrefs+labels, headings, chip honesty on empty username, aria-current, stub, collapse 80px+persisted, 390px ×4 routes, console clean); review 0 hard / 3 judgements (card §D0 lane outcome). Prod STILL pre-D0 docs until user runs `clipwebrestart`. **NEXT lane: D1 My Projects page (grid/list/search/filter/sort over the existing jobs data — the `#/projects` route now exists as the landing spot)** — SHIPPED session 10, see above)

(prior, session 8 — **social O2 SHIPPED + MERGED (loop lane C4, branch `social-o2-outbox-design`): outbox design pass — spec-first D-O2-1…4 in the social-posting card BEFORE code: audit surface = SPA `#/posts` + `#/clip/{id}/posting` WITHIN the established bg-card vocabulary (glass = studio paradigm, "not a redesign for its own sake" binds; compliance findings recorded as unchanged) + THE EXPLICIT O2 BACKLOG CLOSED: title/description override fields on the posting sheet (placeholders = resolved payload truth; empty = no override) riding the UNCHANGED m10-13 `PostingOverrides` channel through BOTH enqueue mirrors (parse once, zero new pure surface; bulk applies them everywhere) + outbox headline counts `N posts · K pending` (hidden when empty) + published rows link out via `platform_post_id` (http(s) only, noopener) + exactly one primary per page (bulk dry-run demotes, behavior untouched). 8 pins, suite 1926/1, CDP 11/11 on a FRESH-seeded server + post-run DB proof (overrides carried through the bulk enqueues); review 0 hard / 2 judgements. Harness lesson 5th recurrence: CDP innerText reflects CSS uppercase — lowercase probes. Prod STILL pre-O1/O2 docs until user runs `clipwebrestart`. **PHASE C COMPLETE — NEXT lane: D0 sidebar IA / nav refresh (dashboard-evolution card)** — SHIPPED session 9, see above)

(prior, session 7 — **social O1 SHIPPED + MERGED (loop lane C3, branch `social-o1-post-to-all`): post-to-all + individual control — spec-first D-O1-1…4 in the social-posting card BEFORE code: ONE delegation-only shared half `posts.enqueue_all_post` (clip eligibility checked ONCE = one 422 zero rows, then the UNCHANGED `post_worker.enqueue`+`process_due` per platform; UNIQUE guard ⇒ re-clicks are `skipped` never failures; bulk LIVE = same two-step `live_confirm == clip_id` fails CLOSED before any row; post-lock contention = honest "queued, processing deferred") + mirror `POST /api/ui/clips/{id}/post-all` + additive `format`/`format_warning` on the posting envelope (pure landscape-only warning — the Y2 lesson: YouTube files 16:9 as a regular video; zero-is-valid, never blocking) + `BulkPostSection` & landscape `TriangleAlert` banner on `ClipPostingPage` — individual per-platform controls UNTOUCHED (user requirement). 11 pins, suite 1918/1, CDP 13/13 on a seeded throwaway server; review 0 hard / 2 judgements. Harness lessons: CDP innerText reflects CSS uppercase (lowercase probes); smoke seeds must be FRESH (post rows survive a re-seed → UNIQUE-guard skips read as false failures)** — prod STILL pre-S4a/S5b/S7/P5c/P5d/O1 docs until user runs `clipwebrestart`. **NEXT lane: C4 social O2 outbox design pass**)

(prior, session 6 — **multigpu P5d SHIPPED + MERGED (loop lane C2, branch `multigpu-p5d-2026-12-12`): GPU-page pipeline occupancy — new `src/clipper/occupancy.py` (pure attribution from ONE vocabulary: `worker.GPU0_COMPUTE_STAGES`/`cfg.llm.gpu_index`/`cfg.render.gpu_indices` whole per-clip pool; fine→coarse via `worker_plan.ALL_STAGE_SPECS`) + `worker.gpu0_lock_held` probe + additive `occupancy` field on the EXISTING `GET /api/gpu` envelope (D-P5d-1…3 spec-first, zero new endpoints, per-request outside the driver cache, null only on collection failure) + `#/gpu` occupancy panel (quiet-when-idle, gpu0 compute-active badge, stranded rows labelled "stale — no run lock held") + per-GPU-card clipper annotations. 12 pins, suite 1907/1, CDP 13/13 on a seeded 3-GPU fixture server with held flock handles; review 0 hard / 3 judgements** — prod STILL pre-S4a/S5b/S7/P5c/P5d docs until user runs `clipwebrestart`. **NEXT lane: C3 social O1 post-to-all**)

(prior, session 5f — **multigpu P5c SHIPPED + MERGED (loop lane C1, branch `multigpu-p5c-2026-12-12`): multi-job dashboard awareness — `RunQueue.snapshot()` (`{slots, running, pending, busy}` under the state lock) + additive `runq` on the EXISTING `GET /api/ui/jobs` envelope (D-C1-1…3 spec-first, zero new endpoints, null when unwired, quiet-when-idle) + JobsPage queue summary line and per-row running/waiting states (RUN hidden while enqueued = honest 409-avoidance; stale "one job at a time" copy corrected — P5b made `max_concurrent_jobs` the truth) + poll trigger `dbBusy || runq.busy`. QC-mutation-lock overlap RECORDED-not-fixed (lock-model change = its own lane). 6 pins, suite 1895/1, CDP 19/19 on a real RunQueue with gated fake runs; review 0 hard / 0 spec-missing** — prod STILL pre-S4a/S5b/S7/P5c docs until user runs `clipwebrestart`. **NEXT lane: C2 P5d GPU-page occupancy**)

(prior, session 5e — **studio-redesign S7 SHIPPED + MERGED (loop lane B8, branch `studio-redesign-s7`): the EXPORT stage closes the unified studio workflow — `ExportStage.tsx` (rendered clip hero, format-derived aspect, level-3 action bar over EXISTING mirrors only: download `?download=1` / Post… deep-link to the R4 posting sheet / re-render / QC approve-reject; honest platform list — yt LIVE-PROVEN, tiktok/ig PENDING user credentials; zero-is-valid states) + additive studio-envelope export fields `video_url`/`thumbnail_url`/`duration_s`/`platforms` (D-S7-1…3, zero new endpoints); V4 absorbed; retirement user-GO gated, NOT done. 9 pins, suite 1889/1, CDP 23/23 (workflow walk around the skipped Discover stage); review 0 hard / 3 judgements + 1 recorded deviation** — **PHASE B OF THE LOOP QUEUE IS COMPLETE**; prod STILL pre-S4a/S5b docs until user runs `clipwebrestart`. **NEXT lane: C1 P5c multi-job dashboard awareness**)

(prior, session 5d — **loop lane B7 SKIP recorded (docs-only, branch `loop-b7-skip`): S6b (Experience A discovery stage) checked off "skipped per S6a status — EVAL-PENDING"** — S6a is eval-pending (B6 shipped the investigation; eval+build need a user-supervised GPU session — strata holds all 3 GPUs + the 12 GB VRAM guard fails everywhere; BLOCKED.md + `docs/spec/studio-discovery.md` §6–§8), and no fake UI ships over hypothetical discovery data. Un-skip only on an S6a verdict: GO → S6a BUILD first then S6b; NO-GO → permanently skipped. Card §S6b item 14 = the skip record; loop-plan ledger line appended; suite 1880/1 green pre/post (no code). **NEXT lane: C1 P5c multi-job dashboard awareness**; prod STILL pre-S5b/S6a docs until user runs `clipwebrestart`**)

(prior, session 5c — **studio-redesign S6a PARTIAL: ClipAnything INVESTIGATION SHIPPED (lane B6, docs-only, branch `studio-redesign-s6a`) — design doc `docs/spec/studio-discovery.md`: Option A re-rank-the-existing-corpus chosen (D-S6a-1…5 incl. the FROZEN eval bar G1–G5 + contract draft `discovery.json`/`DISCOVERY_SYSTEM` + additive studio-envelope field); EVAL+BUILD user-gated — strata holds all 3 GPUs (serves the loop's own inference) + the runtime 12 GB free-VRAM guard fails everywhere; handoff in BLOCKED.md + doc §6–§8, `gemma4:12b` already in the store; NOT a NO-GO — eval PENDING; stale S5b card checkbox repaired. Suite 1880/1 green pre/post (no code); B7 annotated skip-while-pending; NEXT lane: B7 skip → C1 P5c; prod STILL pre-S5b/S6a docs until user runs `clipwebrestart`**)

(prior, session 5b — **studio-redesign S5b SHIPPED + MERGED (lane B5 — caption studio: `CaptionsStage.tsx` preview-left player + overlay, glass panel-right Presets/Font/Effects tabs, preset drafts from the envelope's additive `styles[].caption` (zero new endpoints), apply via the caption mirror CARRYING ALL 20 KNOBS through the new shared `lib/captions.ts` (R3 carry extracted, drift-fenced), re-render + tier-2 burn proof, preview-only honesty labels incl. the safe-zone AMENDMENT; **CaptionOverlay clock fix** — latent R3 bug: rAF queried its own subtree, video is a sibling; 14 pins, suite 1880/1, CDP 20/20); Phase D (D0–D3) still queued after B6–B8/C1–C4; prod STILL pre-S5b until user runs `clipwebrestart` — NEXT lane: B6 S6a ClipAnything backend**)

(prior, session 5a — **dashboard-evolution plan APPROVED; D5 SHIPPED: loop driver VENDORED into the repo (`scripts/loop/run-loop.sh`, state in `~/lane-loop/`, 5 pins `tests/test_loop_tooling.py`, runbook §9, README false-claim sweep); Phase D (D0 sidebar IA → D1 My Projects → D2 Home → D3 Asset Library; D4 roadmap-only) queued in the loop plan**)

**Loop mechanics (user directive):** `/next-lane` self-merges clean lanes; lane from the ORDERED QUEUE `docs/spec/loop-plan-2026-12-12.md` (B6). **S5b SHIPPED (session 5b, branch `studio-redesign-s5b` off `07dfbe5`, commits `74eb8a6` spec-first → `2614b82` feat → `63b6653` fixup):** baseline green first (1866/1 + ruff). Spec-first recorded **D-S5b-1…4** in the card BEFORE code + the mid-lane **DISCOVERY**: `CaptionOverlay`'s rAF clock queried the video inside its OWN subtree (video is a SIBLING in VideoPreview) — clock never advanced (latent R3 bug, same class as S4b's TrackingBoundary catch); fixed via `parentElement`. Shipped: `CaptionsStage.tsx` (stage-local player + overlay preview per D-S5b-1; Presets/Font/Effects GlassTabs; CSS-approximation miniatures per D-S5b-4; Effects declaratively grouped with preview-only labels per D-S5a-1 — AMENDED mid-lane: safe_top/safe_zone_platform join the preview-only set (authoritative preset fence = the S5a 8-knob `BURN_CONSUMED_CAPTION_KEYS`) while safe_right keeps its exact conditional note (side-margin fallback when margin_l != margin_r, M9e-J1 — pinned); output knobs stay unlabelled — consumed by the rerender pipeline); `lib/captions.ts` ONE carry copy (drift-fenced vs `mutations.py`); additive `styles[].caption` envelope field; StudioPage wiring (stub gone); dist rebuilt. 14 pins red-first, suite **1880/1**, ruff+ban-guard+tsc+build clean, **CDP 20/20** seeded (preset→badge→apply→server layer; hookfirst commit; burn frame; unrendered placeholder; player-node survival; 390px; console clean). Review 0 hard / 3 judgements / 1 justified spec deviation (Font tab = live inventory). **Viewing needs `clipwebrestart` (user-managed).**

**Loop mechanics (user directive):** `/next-lane` self-merges clean lanes; lane from the ORDERED QUEUE `docs/spec/loop-plan-2026-12-12.md` (B5). **S5a SHIPPED (session 4i, branch `studio-redesign-s5a` off `8f7ccce`):** baseline green first (1839/1 + ruff + ban-guard). Spec-first commit recorded **D-S5a-1…5** in the card BEFORE code (burn-consumed-knob audit + fence; caption-identity-only presets; family adaptations — Minimal Mono dropped (no mono font), Sport Pop accent dropped (colors unconsumed), Broadcast = ticker not box, Hook First = knob approximation post-M7i-1; assay design). 6 presets load via the EXISTING loader with ZERO code change; default/compact byte-identical (frozen sha256). `scripts/style_assay.py` burn assay → `refs/<id>.png+.ass` for all 8 (measured: bands 24→90px, hookfirst high y≈931, both karaoke colors in every ref). 22 pins red-first, suite **1861/1**, ruff+ban-guard clean; 2 m9 completeness pins re-aimed equality→superset (recorded). Review: 1 hard (sys.path — fixed) / 2 judgements. S5b handoff facts in the card §S5a block (editor envelope already ships `styles`; Effects-tab honesty per D-S5a-1; margin_v≤900 caps high placement).

(prior, session 4i — demoted header, full block in AGENTS.md session 4i) (2026-12-12 session 4i — **studio-redesign S5a SHIPPED + MERGED `main` (lane B4 — caption preset library: 6 original burn-consumed presets (`boldkar`/`cleanlower`/`podstack`/`hookfirst`/`broadcast`/`quiet`) + burned assay refs for ALL 8 presets (`assets/styles/refs/`, `scripts/style_assay.py` reusing the real resolve+ASS+burn path); KEY AUDIT D-S5a-1: the M7a burn engine consumes ONLY font/size/margins/max_words/max_chars/max_lines — color/bold/outline/shadow/karaoke/safe_top RESOLVE but never reach the burn (engine-fixed style line) → presets fence-pinned to consumed knobs; D-S5a-4 DISCOVERY (recorded, NOT fixed — pipeline card): the FIRST-render path ignores the style/override stack, only rerender applies it; 22 pins, suite 1861/1, review 1 hard fixed + 2 judgements)**; PHASE B continues; NEXT: loop lane B5 = studio S5b caption studio UI — see the full S5a block below)
(prior, session 4h — **studio-redesign S4b SHIPPED + MERGED `main` (lane B3 — reframe stage UI: `ReframeStage.tsx` (clip picker + aspect selector on the V0 `/format` mirror + CSS crop preview labelled as approximation + explicit tier-2 burn proof + honest "computed offline" copy; `ASPECTS` = EXACTLY the `FormatPreset` enum vocabulary, drift-fenced) + `TrackingBoundary.tsx` (S4a overlay over the WORKSPACE player — rAF clock sync, HOLD-STEP no-smoothing, `KEY_STEP_S=0.05` display downsampling, zero-is-valid outside the clip window) + additive `objectFit` on VideoPreview; NO safe-area guides per D-S4a-3; **CDP 18/18 CAUGHT A REAL BUG** — boundary clock read its own subtree instead of the sibling video; seed assay also PROVED the mirror's honest 15 s-floor refusal en route)**; PHASE B continues; NEXT: loop lane B4 = studio S5a caption preset library**)
**Loop mechanics (user directive):** `/next-lane` self-merges clean lanes; lane from the ORDERED QUEUE `docs/spec/loop-plan-2026-12-12.md` (B4). **S4b SHIPPED (session 4h, branch `studio-redesign-s4b` off `3f57cea`):** baseline green first (1827/1 + ruff). 12 pins red-first (`tests/test_studio_s4b_2026_12_12.py`), suite **1839/1**, ruff+ban-guard+tsc+build clean. CDP 18/18 on a seeded throwaway server (real ffmpeg media + real layout.json track): boundary rides the player + moves with the clock + hides for a layout-less clip; 4:5 commit end-to-end (aria-pressed + preview swap + toast); burn proof SUCCEEDED (mezzanine+ass seeded); player node survives stage switches; 390px + console clean. Review 0 hard / 3 judgements (card S4b status block). Prod viewing of S4a+S4b needs `clipwebrestart` (user-managed).

(prior, session 4g — **studio-redesign S4a SHIPPED + MERGED `main` (lane B2 — reframe backend: `FormatPreset.portrait45` 4:5/1080×1350 additive + enum-DERIVED format vocabulary; new pure `clipper.overlay.tracking_overlay` (normalized 0..1 boxes, zero-is-valid, transient API view); editor envelope `tracking_overlay` + `clip.format`; studio regions carry `format` (D-V0-3); portrait `center_crop` CROPS the M6e window; V0's format mirror consumed AS-IS); decisions D-S4a-1…4 dated in the card + contracts.md BEFORE code; render assay 1080×1350 genuine crop, no letterbox; PHASE B continues; NEXT was B3 = S4b) — SHIPPED session 4h, see above

(prior, session 4f — **video-editor V0 SHIPPED + MERGED `main` (lane B1 — window→clip core `qc_actions.create_clip_from_window` + dedicated per-clip format mirror + rail `format` field; decisions D-V0-1…D-V0-5 dated in the card BEFORE code; Q4 already had the apply-half — V0 did NOT rebuild it); PHASE B started; NEXT: loop lane B2 = studio S4a reframe backend) — SHIPPED session 4g, see above
**Loop mechanics (user directive):** `/next-lane` self-merges clean lanes; lane from the ORDERED QUEUE `docs/spec/loop-plan-2026-12-12.md` (B2). **V0 SHIPPED (session 4f, branch `video-editor-v0` off `b1a01ea`):** baseline green first (1789/1 + ruff). Spec-first commit recorded **D-V0-1…D-V0-5** in `docs/spec/cards/video-editor-2026-12-11.md` BEFORE code: (1) "create clip from window" BYPASSES the registry (quickclip semantics — window IS the selection, `weighted_score = 0.0` honest, provenance via the EXISTING `forced`/`force_reason` channel, default reason `"manual window pick"`); (2) STRICT 30–180 s gate via `overrides.effective_cut(legacy_ok=False)` — a rejected window writes NOTHING, `start < 0` refused concretely, persist AFTER validation; (3) window clip inherits `jobs.format` (Q4 rule) + V0 adds `POST /api/ui/clips/{id}/format` (the Q4 apply-half was only reachable through the layout form) + additive `format` on `_clip_row_json`; (4) source-duration containment = timeline UI's job (S4b); (5) score-badge honesty note for S4a/S7. Shipped: `qc_actions.create_clip_from_window` (same lockstep core as force_select — worker lock, `clip_plans.json` append + `clips` upsert, `fallback_metadata` over the WINDOW transcript, immutable artifacts untouched) + `apply_window_clip`/`apply_clip_format` + mirror `POST /api/ui/jobs/{id}/clip-from-window`. 20 pins red-first, suite **1809/1**, ruff+ban-guard clean (no frontend change); review 0 hard / 3 judgements (card V0 status block). Card lanes synced: V1 absorbed-into-S2 (SHIPPED), V2/V3/V4 → S4b/S4a/S7. Backend-only — no new UI surface; nothing to view in prod yet.
**NEXT lane: `/next-lane` → queue B2 `S4a`** (studio reframe backend: 4:5 FormatPreset per D4 incl. member sizes, tracking-overlay data, per-clip format; consumes B1's mirrors; per D-V0-3 the studio envelope regions do NOT yet carry `format` — B2 adds it if the reframe stage needs it).

(prior, session 4e — **ui-retirement T3 video-behind-the-glass SHIPPED + MERGED `main` (lane A5); PHASE A queue COMPLETE**)
**Loop mechanics (user directive):** `/next-lane` self-merges clean lanes; lane from the ORDERED QUEUE `docs/spec/loop-plan-2026-12-12.md` (B1). **T3 SHIPPED (session 4e, branch `ui-retirement-t3` off `d6516e0`):** the OpusClip-style ambient ask — `components/StudioAmbient.tsx`: fixed `-z-20` layer BELOW the S1 washes with the muted/looped proxy video (SAME URL as the workspace player → one deduped media resource) + one solid `bg-env/60` theme-aware dim veil; `StudioPage`-only, gated on `has_proxy && proxy_url` (zero-is-valid); backend untouched. **The card's HARD perf gate ran BEFORE visual work — decision D-T3-1 (dated) in `docs/spec/liquid-glass.md`:** measured on the headless-chromium harness (software rasterizer = conservative proxy; real iPhone Safari unverifiable from this host, recorded honestly): full-screen CSS blur over the animating video = **NO-GO** (14 fps median 66.7 ms @1920×1080 — test-fenced); no-blur recipe = **GO** (worst 52 fps @1080p, 60 fps @390px under 6× throttle; ≤2-blur-stack guard held). The card's fallback semantics survive as the a11y mode: reduced-motion / hidden tab rests the video on its first frame (poster look by policy). 8 pins red-first, suite **1789/1**, ruff+ban-guard+tsc+build clean, **CDP 12/12** on a seeded throwaway server with a real proxy; review 0 hard / 3 flagged judgements (D-T3-1). **PHASE A (ui-retirement) COMPLETE** — remaining card items are user-dependent: T2 (c) user findings, T2 (d) htmx remnants (user OK). Everything on this card is unviewed in prod — needs `clipwebrestart` (user-managed).
**NEXT lane: `/next-lane` → queue B1 `V0`** (video-editor card: per-clip format + window→clip pure core — window validation + plan construction + format-override apply-half + JSON mirrors; pure core first per clipper-codegen; S4a consumes it).

(prior, session 4d — **ui-retirement T2 item (b) NVMe write-discipline audit SHIPPED + MERGED `main` (lane A4, docs-only — verdict NO ACTION, knob unbuilt by the card's own rule)**)
**Loop mechanics (user directive):** `/next-lane` self-merges clean lanes; lane from the ORDERED QUEUE `docs/spec/loop-plan-2026-12-12.md` (A4). **T2-ssd SHIPPED (session 4d, branch `ui-retirement-t2ssd` off `458de58`, docs-only — NO code):** the audit's verdict is **NO ACTION** — topology probed (NVMe `/`+`/tmp` vs HDD sda1 data root confirmed); **every clipper production write already lands on the HDD** (DB/artifacts/sources/web.log/audit.log/locks; atomic-write helpers use `dir=<job dir>`); the ONE NVMe leg — Starlette multipart spool → `/tmp` for uploads >1 MB, then copy to the sources root — is real but **never exercised in prod** (zero uploads so far; 4 GB cap ⇒ ≤~0.7% TBW at absurd worst-case volume) and the future fix path is **probe-verified + recorded in the card** (`tempfile.tempdir` redirect works on this host's Python 3.11); journald = 225 MB system-wide since boot (root-owned, noise); /tmp 2.9G = dev/agent artifacts only. Per the card's decision rule the TMPDIR-style knob is NOT built. **User-flagged (not done, not this lane's call):** /tmp cleanup candidates (`p3proof` 1.7G, `pytest-of-rbilal` 204M, `gstack` 147M) + a stale throwaway `clipper web` on :8493 from a prior session.
**NEXT lane (superseded by 4e):** ~~queue A5 `t3`~~ SHIPPED this session.

(prior, session 4c — **ui-retirement T2 item (a2) hook-overlay removal SHIPPED + MERGED `main` (lane A3, M7i-1); NEXT was loop lane A4 = T2-ssd**)
**Loop mechanics (user directive):** `/next-lane` self-merges clean lanes; lane from the ORDERED QUEUE `docs/spec/loop-plan-2026-12-12.md` (A3). **T2-hook SHIPPED (session 4c, branch `ui-retirement-t2hook` off `e0e18a7`):** the auto-burned title over clips is GONE per the user directive ("handled by the user at studio time if they want"). Spec decision **M7i-1** in `docs/spec/m7.md` committed FIRST (old Hook style/event values + `HOOK_FONT_SIZE` + knob consumption recorded as superseded; pipeline.md struck through). `captions.words_to_ass` emits NO Hook style/Dialogue event for ANY format; **`plan.hook_overlay` STAYS as metadata data** (contracts/QC/envelope/api.ts untouched — studio S5 is the opt-in); **`cfg.clips.hook_overlay_duration` KEPT but no longer consumed** (config comments; not a silent config flip). 7 new pins (red-first) + 5 files re-aimed — incl. the C1 FROZEN tiktok snapshot losing its 2 hook lines BY DECISION and `ass_to_events` staying legacy-tolerant (already-rendered clips keep showing what was burned). **Mid-lane discovery recorded:** m9-11 `hook_enabled`/`burn_in` hook-drop filter in `rerender._ass_text` is now a no-op (kept+documented). Suite **1781/1**, ruff + ban-guard + tsc clean; **render assay** (CPU ffmpeg+libass): top band 0 px NEW vs 35,500 px hand-crafted legacy control, caption band identical. Review: 0 hard / 2 judgements (documented in card). **NEXT lane: `/next-lane` → queue A4 `t2-ssd`** (NVMe write-discipline audit: upload spool tempfile on `/tmp`, journal — route to data root via TMPDIR-style knob ONLY if the audit shows real wear; else record "no action" honestly). Everything on this card remains unviewed in prod — needs `clipwebrestart` (user-managed).

(prior, session 4b — **ui-retirement T2 item (a) source-stage audio SHIPPED + MERGED `main` (lane A2, D-T2A-1)**)
**Loop mechanics (user directive):** `/next-lane` self-merges clean lanes; lane from the ORDERED QUEUE `docs/spec/loop-plan-2026-12-12.md` (A2). **T2-audio SHIPPED (session 4b, branch `ui-retirement-t2audio` off `13107c4`):** the studio source player now HAS AUDIO — spec decision **D-T2A-1** dated in `docs/spec/pipeline.md` FIRST (player-side synced `<audio>` from `audio.wav`; **M1 UNCHANGED** — `make_proxy` keeps `-an`, no re-ingest; rejected alternatives recorded): studio envelope gains additive `audio_url` (null = zero-is-valid); `VideoPreview` gains optional `audioSrc` → hidden `<audio data-role="source-audio">` glued to the video clock (snap on play/seeked, playbackRate mirrored, drift-resnap >0.25 s — event-driven); R3 editor untouched. 8 pins (red-first), suite **1775/1**, ruff + ban-guard + tsc + build clean, **CDP 12/12** on a REAL ingested throwaway job (plays/glues/seek-snaps/pause-propagates/stage-switch-survival; console clean). Review: 0 hard / 2 documented judgements (audio.play() rejection swallowed — video keeps playing silently if a browser blocks it; 16kHz-mono quality honest-noted in D-T2A-1, hi-fi = future spec decision). Scanner-trap lesson 4th recurrence: O1's allowlist pin caught "mp4" in a new tsx COMMENT. **NEXT lane: `/next-lane` → queue A3 `t2-hook`** (remove auto-burned hook title — dated m7.md spec entry FIRST). Viewing needs `clipwebrestart` (user-managed; T1b + this + everything above still unviewed). Ops note: a stale throwaway `clipper web` from a PRIOR session was found on :8493 (started 13:15 UTC, not this session's — left running, flagged for cleanup; my own smoke env on :8531/:9333 was cleaned).

(prior, session 4a — **ui-retirement T1b SHIPPED + MERGED `main`; classic POST/HTMX mutation surface DELETED**)
**Loop mechanics (user directive):** `/next-lane` in a fresh session self-merges clean lanes (green + review + docs sync → rebase → `--ff-only` → `git push --no-verify origin main`); template + override invariant 5 + project SKILL.md carry it; pre-push whitelist includes `.agents/**`. Lane came from the ORDERED QUEUE `docs/spec/loop-plan-2026-12-12.md` (A1). **T1b SHIPPED (session 4a, branch `ui-retirement-t1b` off `d23b048`):** the classic POST/HTMX mutation routes are DELETED across 8 lane files (mutations/posts/runs/sources/uploads/users/queue/gpu `register()` bodies gone; `/api/shutdown` is runs.py's only surviving route per the KEEP list; `/fonts/{file}` + classic `POST /api/gpu/power` deleted per card §D verdicts — service half + mirror kept for power); JSON-ONLY error dispatch (uimutate + uiintake + `install_error_pages` dropped the HX-Request branch — one response shape left: `{"error": text}`); hardening `_GATED_PREFIXES` swept to the 3 live `/api/ui` families (`segs[3:]`); 2 partials deleted; 40 new pins + 20 test files RE-AIMED at the mirrors (service behavior keeps a pin; gotcha: R2-era mirrors read FORM bodies, R5 batch/preview read JSON). Suite **1767/1**, ruff + ban-guard + tsc clean, CDP smoke 8/8 (SPA boots against the surgery'd server; classic POSTs 404 live; mirror JSON 422 + server-owned toast; 390px; console clean). Review: 0 hard / 4 documented judgements (htmx remnants in authsec/app.css/auth.js + `/api/shutdown` flash response queued as card **T2 item (d)** — authsec is KEEP-list, needs user OK). **NEXT lane: `/next-lane` → queue A2 `t2-audio`** (source-stage audio in the studio player — senior-debugging first + dated spec entry before any M1 change). Viewing T1b in prod needs `clipwebrestart` (user-managed; T1mirror/O1/O2 also still unviewed). Ops note: a stale O2-session throwaway server was squatting on :8491 during the smoke — killed; verify the port is yours before probing.

(prior, session 3y — **ui-retirement T1mirror SHIPPED + MERGED `main`; G1–G7 ALL CLOSED; T1b was NEXT**)

(prior, session 3x — **opus-intake card COMPLETE (O0+O1+O2); O2 SHIPPED + MERGED `main`; T1mirror was NEXT**)

(prior, session 3w — **STANDING MERGE GO live (loop self-drives); opus-intake O0 + O1 SHIPPED + MERGED `main`; NEXT: O2 direct-to-studio handoff**)
**Loop mechanics (user directive):** `/next-lane` in a fresh session self-merges clean lanes (green + review + docs sync → rebase → `--ff-only` → `git push --no-verify origin main`); template + override invariant 5 + project SKILL.md carry it; pre-push whitelist includes `.agents/**`. **O1 SHIPPED (session 3w):** the unified intake landing on the S0 primitives — "+" picker + drag-drop upload (NO client allowlist; server `sources.upload_extensions` is the single authority), recipe pill via pure `web/ui/src/lib/recipes.ts` (5 LIVE presets over `parse_job_knobs`; AI b-roll/clean-up disabled "soon" with zero knobs; translate+dub roadmap words pinned ABSENT), mode control kept in the disclosure; submits ONLY via the O0 mirrors (`postMultipart` added; classic intake POST literals pinned forbidden in the SPA). 11 pins, suite **1698/1**, ruff + ban-guard + tsc clean, CDP 12/12 (real upload through the mirror → `{ok,task}`; fake mp4 then failed ingest honestly, staged file cleaned; 390px clean). The superseded S3 URL-only pin re-aimed. Session 3v's missed SKILL.md sync repaired in-session. **NEXT lane: `/next-lane opus-intake-2026-12-12 o2`** (direct-to-studio handoff, D1=A: processing state on the pill + `/api/ui/tasks` watcher navigates to `#/job/<id>/studio` when the job lands — BOTH intake lanes; verify `job_id` surfacing on download tasks first). User still owes: `clipwebrestart` to see O1 (+ the T1a amend). After O2: T1mirror G3–G7 (`/next-lane ui-retirement-2026-12-12 t1mirror`).

(prior, session 3v — **STANDING MERGE GO wired into the loop; opus-intake O0 SHIPPED + MERGED `main` @ `fad1ce4`**)
**Loop mechanics (user directive):** `/next-lane` in a fresh session now self-merges clean lanes (green + review + docs sync → rebase → `--ff-only` → `git push --no-verify origin main`); template + override invariant 5 + project SKILL.md carry it; pre-push whitelist includes `.agents/**`. **O0 SHIPPED:** shared halves `sources.submit_url_job`/`uploads.submit_upload` (classic POSTs = thin wrappers) + `web/uiintake.py` mirrors `POST /api/ui/jobs/new|upload` (multipart passthrough; `{"ok","task",...}` + `{"error"}` equivalence; task id rides for O2). 9 pins, suite **1687/1**. **NEXT lane: `/next-lane opus-intake-2026-12-12 o1`** (unified landing: link pill + upload picker/drag-drop + recipe rail via the O0 mirrors; studio glass paradigm; CDP acceptance). User still owes: `clipwebrestart` to see the T1a amend (Classic-UI-button removal).
**T1a amendment MERGED to `main`** (rebased `0b20164` → **`f62d24a`**, FF + pushed — user GO; **viewing needs `clipwebrestart`**, user-managed): all dead classic-UI escape hatches swept (user: "Remove Classic UI button on bottom left" — sidebar button REMOVED, job-detail classic link REMOVED, dock job-link re-aimed at `#/job/<id>`, App.tsx fallback notice collapsed). Suite 1678/1; bundle verified free of "Classic UI". **Card PLANNED: `docs/spec/cards/opus-intake-2026-12-12.md`** — OpusClip-style intake ("+ Drop video link" pill + recipe dropdown: 5 LIVE presets over `parse_job_knobs`, AI b-roll/clean-up = honest "soon", translate+dub = roadmap) + direct-to-studio handoff via the task watcher (D1 default A; `job_id` already rides `/api/ui/tasks`). **NEXT: `/next-lane opus-intake-2026-12-12 o0`** (start with O0 mirrors, then O1 landing — see amendment below). Queue note: T1mirror (ui-retirement card) shrank to G3/G4/G5 + G6 + G7 after the amendment.

- **AMENDMENT (user: "We need to plan both of those together"): O1 + s3u-ui + T1mirror-G1/G2 planned as ONE intake.** New lane **O0** (opus-intake card): `/api/ui/jobs/new` + `/api/ui/jobs/upload` JSON mirrors — classic POSTs become thin wrappers over shared handlers (mutations.py `apply_*` pattern), contract-equivalence pins. **O1 is now the unified landing**: link pill + upload affordance (picker/drag-drop) + recipe rail, submitting through the O0 mirrors. T1mirror G1/G2 MOVED here; studio-redesign `s3u-ui` lane CLOSED (absorbed into O1). Branch order: merge `ui-retirement-t1a-amend` first → O0 → O1 → O2.

(prior, session 3u — **ui-retirement T1a SHIPPED + FF-MERGED to `main` @ `fbcc876` + DEPLOYED 03:37 UTC**)
**T1a DONE** — the classic Jinja/HTMX GET UI is DELETED: 8 pages + 11 partials + 10 classic JS files + htmx gone; `tabs.py` gone; `/api/status` gone (§D). Surviving server-rendered surface: `/` (307→`/ui`), `/login`, designed error pages, `/media`, `/api/fonts|styles`, `/ui` + `/api/ui/*`. Classic POST lanes + `/fonts/{file}` + `/api/gpu/power` untouched (T1mirror/T1b own them). Test surgery per §F: 10 new lane pins (red-first), 26 files deleted, 12 files re-aimed at JSON twins. Evidence: suite **1676/1** (−284 retired pins), ruff + ban-guard clean, **CDP 18/18**; review fixes in `9c557d9` (dead `_clips_sig`, stale docs). T0 was FF-merged to `main` @ `e852bee` first; **T1a FF-merged to `main` @ `fbcc876` + pushed post-ship (user GO) and DEPLOYED 03:37 UTC** (user ran `cliprestart` alias themselves — agent sudo is password-blocked BY DESIGN, do not ask for it): MainPID 64275, journal clean, htmx.min.js 404 / auth.js+app.css 200 / login 200, `/`+`/ui` 303 auth gate. **Classic UI is now OFF in prod.** **New findings queued:** **G7** — SPA has NO download anchors (D2 never ported; T1mirror or clip-card lane); hardening `_GATED_PREFIXES` dead families → T1b sweep. **NEXT lane: `/next-lane ui-retirement-2026-12-12 t1mirror`** (G1/G3/G4/G5 mirrors + G6 caller switch; candidate to share a session with s3u-ui). Viewing needs merge + `clipper-web` restart (user-managed).

(prior, session 3t — **ui-retirement T0 inventory SHIPPED (docs-only)**)
**T0 DONE** — card `docs/spec/cards/ui-retirement-2026-12-12.md` §T0 (A–G): every template/route/test enumerated with KEEP/DELETE/RE-AIM verdicts. **KEY FINDING: SPA parity has 6 gaps — the SPA still CALLS classic POST routes** (G1 `/jobs/new`, G2 `/jobs/upload`, G3 `run`/`rerun`, G4 `stop`, G5 `tasks/{id}/cancel`; G6 jobs-delete mirror exists, caller switch only). **New lane `T1mirror` queued before T1b** (JSON mirrors + caller switches; candidate to share a session with s3u-ui). Orphan judgments (§D): `/api/status` (pipewrap-only) — deleted in T1a; `/fonts/{file}` + classic `/api/gpu/power` — deferred to T1b.

(prior, session 3s follow-up — **NEW DIRECTION: UI-retirement card PLANNED**
**USER DIRECTIVE (post-S3U, verbatim gist):** the studio "is exactly what I was
talking about… this is how it should look in general"; **delete the old UI** ("I don't
want to be going in that direction whatsoever"); everything follows the studio layout;
cool follow-up = video playing behind the glass (OpusClip-style); also: source player
has NO AUDIO + watch SSD writes. → New card **`docs/spec/cards/ui-retirement-2026-12-12.md`
(PLANNED)**: T0 inventory → T1a/T1b delete classic pages/routes (+ their fragment
tests; KEEP login/error pages, authsec, /media, ALL /api/*, the apply_* service halves)
→ T2 fix-as-we-go (audio + SSD audit + user findings) → T3 video-behind-glass (perf-
gated). **NEXT lane: `/next-lane ui-retirement-2026-12-12 t0`.** `s3u-ui` must land
before/with T1b. DIAGNOSED (not yet fixed): studio silence = M1 design (`make_proxy`
uses `-an`, audio is the separate `audio.wav`) — fix needs investigation, possibly a
spec decision. SSD: data root is sda1 (fine); `/`+`/tmp` are NVMe — upload spool +
journal land there (audit item in T2). Restart help: runbook §2 — `cliprestart` or
`clipper web --restart --daemon` or the sudo systemd form; "clipper-web restart" is
not a command.)

(prior, session 3s — S3U upload backend SHIPPED + FF-MERGED to `main` @ `2120f2d`)
**Baseline repair first:** the GPU-monitor lane's 10 test pins had been left UNCOMMITTED
(working-tree only) and its merge note stranded on a local branch — fixed on `main`
(`75d3864`, pushed). Lesson recorded in AGENTS.md: `git show --stat` after every feat commit.
**S3U SHIPPED + FF-MERGED post-session (user GO)** (branch `studio-redesign-s3u`, `00f1e4f` + review fix): `POST /jobs/upload`
(new lane file `web/uploads.py`; routes.py GETs frozen) — extension allowlist + size cap
(`sources.upload_max_mb`/`upload_extensions` knobs), server-derived `upload_<uuid4>.<ext>`
staged names (D1), durable `upload` task (Q6) converging with the URL lane at the shared
`sources._ingest_body` → same M1 `run_ingest`, ONE worker.lock each; failed ingest removes
the staged file; ONE `parse_job_knobs()` for both intake routes; security review in the
route docstring + card. 9 pins, suite **1960/1**, ruff + ban-guard clean. **NEXT: light the
S3 upload affordance** (pill picker/drag-drop + `/api/ui` JSON mirror), then S4a —
`/next-lane studio-redesign-2026-12-11 s3u-ui`. Prod restart still pending from session 3r
(S3 + GPU monitor are on `main` but `clipper-web` predates them — user-managed).

(prior, session 3r — S3 + GPU monitor BOTH MERGED to `main` @ `9f46736` (user GO ×2))
**studio-redesign S3 + glass transparency MERGED + pushed** (`b5a8e4e..42249e7`, FF — user GO;
viewing needs `clipper-web` restart, user-managed). **GPU monitor SHIPPED same session** (user
ask: "actual processes on the GPU + CPU/RAM stats, strata-monitor type"; branch
`gpu-monitor-2026-12-11`, commit `78aca20`, **FF-MERGED to `main` post-session (user GO
"follow procedure merge then I'll view")**):
new pure `src/clipper/hostmon.py` (/proc parsers + pid enrichment, injectable proc_root, NO
new deps); `/api/gpu` gains `host` (cpu_pct delta / load / mem / swap — honest nulls) +
`host_history` + per-process `user`/`cmdline`; `#/gpu` gains a Host CPU/RAM sparkline panel
+ real per-GPU process tables. 10 pins, CDP 8/8 (live-pid enrichment via the server's own
pid), suite **1951/1**. **User also asked about deleting the old (Jinja) UI → YES — it's the
planned retirement/S7 lane, queued NEXT after S3U/S4a; login + error pages stay
server-rendered.** After this: S3U (upload backend, D3) → S4a, OR the UI-retirement lane if
the user prioritises it — `/next-lane studio-redesign-2026-12-11 s3u`.

(prior, session 3r — **studio-redesign lane S3 SHIPPED, branch `studio-redesign-s3`, NOT merged (user merge call)**)
**S3 (Experience C: intake pill + generated-clip gallery) SHIPPED** (5 commits `cd69ffe` → `2ca3e29`,
off `main` @ `b5a8e4e`): (1) **envelope, no new endpoint** (card §8) — `_clip_row_json`
ships `weighted_score` (real M5 score; quick 0.0 stays honest data), `duration_s`
(render.json truth, null until rendered) and `platforms` (`posts.POST_PLATFORMS` — CDP-caught:
the key was missing, marks rendered nothing). (2) **Intake pill** — NewJobForm restyled on the
S0 PillInput: "Drop a video link…", **Get clips** (smart) / **Auto-edit** (quick), options
disclosure, `POST /jobs/new` UNCHANGED; URL-only honest label until **S3U** (D3). (3)
**Gallery** — explicit-col grid (S0 lesson), aspect-preserving media, quick-gated score badge
(one shared `scoreTone()`), duration chip (rendered truth / honest fallback), platform marks =
yt/tiktok/ig/manual only. 8 pins `tests/test_studio_s3_2026_12_11.py`; suite **1941/1**, ruff +
ban-guard + tsc + build clean; **CDP 14/14** (intake end-to-end incl. dock + yt-dlp ingest,
real scores/durations/aspect dims, quick gating, failed-run RE-RUN, 390px sw==cw, console
clean). CDP caught 2 real defects (missing platforms key; 390px pill overflow → field
full-row below sm). Pre-landing review: Standards 0 hard / 1 judgement (fixed), Spec 0 missing
/ 2 flagged (glass-gallery = established chrome on the glass shell; platforms key §8-sanctioned).
**NEXT lane: S3U** (upload backend per D3 — must ship before S3's upload affordance lights)
then S4a — start with `/next-lane studio-redesign-2026-12-11 s3u`. Merge is the user's call;
viewing needs merge + `clipper-web` restart (user-managed).

(prior, session 3q — **studio-redesign lane S2 SHIPPED + FF-MERGED to `main`** @ `a035d19`)
**S1 was FF-merged to `main`** (main @ `70bf340` when this session branched). **S2 (studio
shell IA + source stage) SHIPPED** (3 commits `ba0b725` → `98d022b` → `43b4e50`):
the four experiences are now STAGES of one `#/job/<id>/studio` workspace (audit §4
IA). (1) **Backend** `GET /api/ui/jobs/{id}/studio` — read-only, in uimutate.py,
NO new mutation family; job head + stages + `proxy_url` + `duration_s` + shot
`markers` (absolute seconds) + clip `regions`, ALL via the same routes.py
helpers (`_job_or_404`/`_decorate_job`/`_stage_rows`/`_clip_rail` — source-text
pins enforce the provenance); zero-is-valid (missing probe/shots → honest
nulls, frontend says "unknown length", never a fake timeline). (2)
**`VideoPreview.tsx` extracted from the R3 editor FIRST as its own commit**
(the card's named risk) — behaviour-identical, R3 pins green before the
studio page. (3) **`StudioPage.tsx`**: GlassPanel head + six-tab GlassTabs
rail (`source|discover|candidates|reframe|captions|export`, unknown → source)
+ persistent proxy player + source timeline (full-length track, shot-marker
bands, clip-region track + list, click = seek); other stages are honest
COMING-LATER stubs. Route wired BEFORE the bare-job branch; `key` = job id
ONLY — stage switches never remount the player (CDP: `<video>` node identical
across switches, playhead retained). "Open studio →" entry on the job page
(navigation-only; the deep link needs a surface). Evidence: suite **1919
passed / 1 skipped**, ruff + ban-guard + tsc + build clean, **CDP 13/13**
(seeded throwaway server on :8471 — entry → workspace → tabs → 3 marker bands
+ 4 region links → node-identity + playhead probes → 390px sw==cw, dark
default + env flip, zero unexpected console errors). 10 pins in
`tests/test_studio_s2_2026_12_11.py`. Pre-landing review: Standards 0 hard /
1 judgement (accepted), Spec 0 missing / 1 flagged addition (the entry
button). FF-merged to `main` + pushed post-session (user GO; `--no-verify` per the standing merge pattern).
**S2b AMENDED same session (user phone review — `4ed3938`, branch `studio-redesign-s2b`, FF-merged):** the phone stage rail WRAPS below `sm` (was: 670px of tabs hidden in a 228px scroller) + dark glass READS as glass (ambient wash alphas 0.05/0.06→0.12/0.14, glass-1 lifted to `rgb(17 22 33/.80)` Δ=18 vs env, rim 0.26; ink-soft contrast re-proven 5.34:1). 6 pins, suite **1925/1**, CDP phone probes 7/7. **PROD FINDING: `clipper-web` was still running pre-S2 code (MainPID from 13:41 UTC) — the studio API did not exist in prod until the user restarts; NOTHING of S2/S2b is visible without `clipper-web` restart (user-managed).**
**S2c AMENDED (zoom-out white edge — `27c2e8e`, FF-merged):** `html` canvas now paints `--color-env` (was: default WHITE canvas beside the dark theme on zoom-out/overscroll); 40-clip + 9-job stress @390px clean (zero overflow, zero card escapes); suite 1928/1, pins `tests/test_studio_s2c_2026_12_11.py`. Prod restarted 23:06 UTC (S2/S2b live) — **S2c needs one more `clipwebrestart` (user).**
**S2d AMENDED (jobs-list phone fit — `3c02606`, FF-merged):** thumb strip contained+scrollable (landscape thumbs escaped the card up to 155px — repro: card scrollWidth 525 @390), job rows stack below `sm` (actions crushed the content column 59→153px), sidebar/shell on `dvh` (iOS 100vh trap), dock ease-out slide (150ms cap is hard); suite 1934/1, pins `tests/test_studio_s2d_2026_12_11.py`, CDP 4/4. Needs one more `clipwebrestart` (user).
**NEXT lane: S3** (Experience C: ingestion + clip generation studio; S3U
upload backend ships with/before it) — start with
`/next-lane studio-redesign-2026-12-11 s3`. Merge is the user's call.

(prior, session 3o — studio-redesign lanes S0 + S0-amendment SHIPPED; S0 now
on `main`)
User answered D1–D6 (recorded in card §0): D1 glass ALLOWED (backdrop-filter on
glass tokens; ONE whitelisted `.glass-sheen` gradient, white ≤8% alpha; shadows
hairline-only); D2 studio-redesign is the UMBRELLA (video-editor V-lanes feed it);
**D3 local file upload IS IN SCOPE** (new backend lane S3U — multipart ingest,
`cfg.sources.dir`, M11 lock reuse; must ship before S3's upload affordance);
D4 4:5 FormatPreset, D5 ClipAnything extra discovery pass (S6a eval gates it),
D6 6–8 original caption presets — all approved as recommended.
**S0 (design foundation) SHIPPED** (`981797e`+`b100abf`+`6a401c0` on
`studio-redesign-s0`): ban-guard amended + sheen whitelist pinned both directions
(+ latent hairline-regex comma bug fixed); glass token family + `GlassPanel/
GlassCard/GlassTabs/PillInput` + `.glass-ctl` state classes + dark re-tune;
`#/studio-preview` dev gallery. Evidence: suite **1902 passed / 1 skipped**, ruff
+ ban-guard + tsc + build clean, **CDP 12/12** both themes, 390px exact (implicit-
grid overflow fixed with explicit `grid-cols-1 sm:grid-cols-2`). Scanner trap
recurrence: "shadow"/"ring" words in tsx COMMENTS emit banned utilities — keep
prose out of tsx comments. **S0 AMENDED same session (D1 amendment 2, user
reference review):** concentric radius law embedded (panel publishes
`--glass-outer-r`/`--glass-pad`; nested computes calc(outer−pad) = 12px;
CDP-computed 24/12/4), `saturate()` leg in `.glass-surface`, inset-only rim
highlights whitelisted in the ban-guard (α≤0.30). Drop shadows + SVG
refraction stay OUT (refraction may return as its own lane with a perf
proof); extension map recorded: aspect pills→S4b, caption cycling→S5a/b
(original names), score-breakdown tooltip→S3 (real sub-scores already in
`ScoredClip`+routes), publish pills→S7 (shipped-platforms honesty).
**NEXT lane: S1** (shell reskin) — start with
`/next-lane studio-redesign-2026-12-11 s1`. Merge is the user's call.

(prior, session 3n — studio-redesign card PLANNED, docs-only)
The big-redesign card landed as a plan (session 3n, docs-only): card
`docs/spec/cards/studio-redesign-2026-12-11.md` (lanes S0–S7, full 13-field
anatomy, dependency graph, execution order) + design reference
`docs/spec/liquid-glass.md` + audit/gap-analysis
`docs/spec/studio-audit-2026-12-11.md`. Viewing

(prior, session 3m — ui-polish SHIPPED + FF-MERGED to `main` @ `dec5f77`)
`ui-polish-2026-12-11` FF-merged to `main` and pushed (user GO). Viewing
`/ui` needs the usual `clipper-web` restart (user-managed). Lane contents (user-directed):
(1) **DARK MODE, DEFAULT** — `.dark` scope redefines the Tailwind v4 `--color-*` tokens
(whole SPA flips at once; accent-deep lightens because it doubles as text color);
new `--color-card` token replaced all 56 `bg-white`; buttons `text-paper`; sidebar
Sun/Moon toggle persisted `clipper.theme`; pre-paint bootstrap in index.html (no flash).
(2) **GPU page = ALL GPUs, one view** (user clarification killed per-GPU switching):
classic-parity cards with hand-rolled sparkline strips (util/mem/power/temp/fan over the
server-side 30-sample window) + live values; the Recharts toggle chart AND the dep are
GONE (−33 kB). (3) **README updated** (React `/ui`, dark mode, tests, schema v9).
(4) **Root scale 125%** (`html{font-size:125%}` SPA-only; px micro-labels → rem —
reproduces the operator's 125%-zoom preference at 100% browser zoom).
Suite **1892/1**, ruff + ban-guard clean, CDP 16/16 + scale checks. Viewing needs merge + `clipper-web`
restart (user-managed). Card: `docs/spec/cards/ui-polish-2026-12-11.md`.

(prior, session 3l cont. — React R5: FULL PORT COMPLETE, **R2→R5 FF-MERGED to `main` @ `c86f14e`**, user GO)
All four lanes (`ui-react-r2/r3/r4/r5-2026-12-11`) are ON `main` (FF `6bb25d9..c86f14e`, pushed
with `--no-verify` per user GO). Viewing `/ui` needs the usual `clipper-web` restart (user-managed).
New card queued: `docs/spec/cards/video-editor-2026-12-11.md` (PLANNED — the source-player
vision, lanes V0–V4). R5 closed the last functional delta — the SPA now covers **every** surface. **Backend
`62c2450`**: metadata regen + burned preview frame + batch-apply (two-phase, m9-13) + one-step
undo JSON mirrors — the JSON body FLATTENS INTO the classic coercion helpers (one copy of every
knob validation; `confirm: true` = classic `_confirm=1`; core errors verbatim). **Frontend
`cd1a3e9`**: `BatchApplyPanel` (classic knob groups, Preview diff → resolved before/after +
winning-layer table, explicit APPLY TO N CLIP(S), one-step undo) + batch checkboxes + "Regen
metadata" on clip cards + "preview frame @ t" on the editor. CDP caught a real bug (postJson
double-read — fixed) and confirmed the pre-existing core rule that style "inherit" CLEARS the
preset (shown in the diff before confirm — honest, both surfaces identical). Evidence: 14 pins,
suite **1888 passed / 1 skipped**, ruff + ban-guard clean, **CDP browser check** end-to-end
(diff → confirm → undo toasts). Login stays classic by design; error pages server-rendered.
Card lane flipped. **NEXT: user validation → merge lanes → Jinja-deprecation lane.** Viewing
needs the usual `clipper-web` restart (user-managed).

(prior, session 3l — React R4: remaining pages SHIPPED)
**Branch `ui-react-r4-2026-12-11`, STACKED on R3** (merge R2 → R3 → R4 in order — NOT merged;
user validates the SPA first): R4 = the last page lane of the redesign. **Backend `9d51ea4`** —
JSON mirrors for everything R1–R3 left: `/api/ui/me`; outbox lane (`/api/ui/posts`,
`/api/ui/clips/{id}/posting`, post/retry/cancel — enqueue rule half extracted to
`posts.enqueue_post`, one copy for Jinja + mirror; `POST_STATES` single vocabulary; retry
reports `dry_run` honestly); job settings mirrors (gate/ASR/re-select via the shared `runs`
halves — mirror ENFORCES the min/max the classic form only declared); users admin +
`/api/ui/gpu/power` (admin re-checked server-side everywhere — S1; self-delete 403; creds
never rendered); `PostWorkerError` → JSON only under `/api/ui/*`. **Frontend `67128e8`** —
`#/posts` (5 s poll only while non-terminal rows exist), `#/clip/{id}/posting` (eligibility,
payload preview, LIVE disabled until the exact clip id is typed), `#/gpu` (**Recharts 3.11**
over the server-side G1 window + admin power form), `#/users`, JobSettingsPanel on the job
page, `/me`-gated sidebar nav. **`65d6a3c`** review fix: `gpu.apply_power_limit` — one copy
of the security path. **Ban-guard permanently fixed:** tailwind v4 was re-scanning committed
`dist/` (`"sha"+"dow"` re-extracted after minifier folding) — `index.css` now pins the
scanner (`source(none)` + `@source "../src"`, paths RELATIVE TO THE STYLESHEET). Evidence:
suite **1874 passed / 1 skipped**, ruff + ban-guard clean, tsc + build clean, **CDP
browser check** (25 probes: cancel end-to-end, LIVE gate, recharts + metric switch, power
form, users table, editor route intact, 390px no-overflow, one benign 404). **Jinja
templates + fragment tests NOT deleted — user validates first; deprecation sweep is its own
lane.** Card lane flipped. **NEXT: user validation → Jinja-deprecation lane.** Viewing needs
the usual `clipper-web` restart (user-managed).

(prior, session 3k — React R3: player-first clip editor SHIPPED)
**Branch `ui-react-r3-2026-12-11`, STACKED on the R2 branch** (off `c1fc5e2`; merge R2 first or
merge this with it — NOT merged): R3 = the crown jewel. **Backend `60cb7b8`** — pure
`captions.ass_to_events` parser (the clip's already-rendered `captions.ass` → JSON overlay
structure with karaoke `\kf` timings; libass-accurate cursor ACCUMULATES across `\N`; zero-is-valid)
+ `GET /api/ui/clips/{id}/editor` envelope (clip head + effective cut + gate bounds with legacy
grandfathering, parsed captions — null when the file is absent — shot markers clipped clip-relative,
font/style inventories; same artifact readers as the Jinja clip page). **Frontend `ed46056` +
route fix `c0b8390`** — `#/clip/<id>` (`ClipEditorPage.tsx` + `CaptionOverlay.tsx`): player
dominant, overlay rAF-synced to `currentTime` (karaoke highlight, PlayRes-scaled, alignment 2/8,
preview badge); trim TRACK (drag + keyboard handles; 30 s gate enforced client-side BY CLAMPING
+ verbatim by the mirror; shot-marker bands; playhead); font/size/margin picker applies instantly
in-player then commits via the caption mirror **carrying all 20 knobs** (the layer REPLACES —
partial bodies wipe it); honest copy (no transitions; tracking = face-follow). Job cards get the
“player editor” button; R2 disclosure forms stay until user validation (R4 sweep owns removal).
**Lessons:** Tailwind's scanner reads plain strings AND comments (a `"shadow"` key emitted a
banned utility — ban-guard caught it); an `edit` batch with one bad oldText SILENTLY drops the
other edits (unwired route; only the CDP check caught it — CDP or nothing). Auth-401 pin `54e073a`.
Evidence: suite **1854 passed / 1 skipped**, ruff + ban-guard clean, tsc + build clean, **CDP
browser check** (entry link→editor, karaoke overlay, font preview→commit toast, gate clamp at
floor, save-trim toast, 390px no-overflow, zero unexpected console errors). Card lane flipped.
**NEXT: R4** (remaining pages + Jinja deprecation) — start with `/next-lane ui-react-2026-12-10`.
Viewing needs the usual `clipper-web` restart (user-managed).

(prior, session 3j — React R2: job detail + mutation parity SHIPPED)
**Branch `ui-react-r2-2026-12-11`** (off `main` @ `6bb25d9`, NOT merged): R2 = JSON parity lane +
job-detail page. **Backend `504879b`** — new `src/clipper/web/uimutate.py`: `GET /api/ui/jobs/{id}`
(full envelope from the SAME routes.py helpers as Jinja; `?light=1` polling twin) + mutation mirrors
(approve/reject/trim/caption/layout/rerender/delete-clip, delete-job/format/force-select) sharing
extracted `apply_*` service halves in `mutations.py` (HTMX routes are now thin wrappers — surfaces
cannot drift; Jinja contract byte-identical); error dispatcher answers `{"error": text}` under
`/api/ui/*`, fragment elsewhere; hardening id-gate extended. **Frontend `db35832`** — `#/job/<id>`:
head (badges, RUN/RE-RUN/STOP, classic escape, delete job), stage rail, clip cards (video/thumb lead,
QC action bar, disclosure trim/caption/style forms prefilled from override layers — font-merge rule
carried), registry table with make-clip; light-poll merges heavy sections + full refetch on terminal
flip; jobs-list rows link to the SPA. **Pre-landing fix `00f9246`**: poll-merge kept `light: true` →
clip rail flashed empty on poll 3. NOT mirrored (R3/R4 owns): metadata regen, preview, batch/undo,
gate/ASR overrides. Evidence: suite **1846 passed / 1 skipped**, ruff + ban-guard clean, tsc clean,
**CDP browser check** (approve→JSON mirror→toast end-to-end, prefill 30–62/70, no overflow at 390px,
zero unexpected console errors). Card lane flipped.

(prior, session 3i — React R1: app shell + jobs list SHIPPED)
**USER DECISION: dashboard redesign in React** — card `docs/spec/cards/ui-react-2026-12-10.md`
(supersedes studio-flow; its F1–F5 asks survive as requirements R-a…R-e; Rust backend considered
+ REJECTED; HARD design bans: no heavy drop shadows, no neon gradients — enforced mechanically by
`scripts/check_ui_bans.py` on the built CSS). Stack: React 18 + TS + Vite + Tailwind v4 +
lucide-react; package `src/clipper/web/ui/`, **dist/ committed** (prod runs no Node). **Session
loop live**: `/next-lane [card-slug]` = one lane per fresh session (protocol: §Session loop
above). **R1 SHIPPED 2026-12-11** (`6e80ce8` `GET /api/ui/tasks` + 4 pins; `ea882c1` SPA shell:
collapsible persisted sidebar R-c + hash router + Activity dock R-b (2.5 s tasks poll, error/
deletion inbox) + toast parity + jobs page: attention groups, RUN/RE-RUN, **R-a animated
delete → dock inbox**, **R-d new-job form without Client**; `3dc74e9` gitignore `src/lib/`
un-exclude; `ae00fe4` pre-landing fixes; branch `ui-react-2026-12-10` — **FF-MERGED to `main` + pushed 2026-12-11 (user GO, `--no-verify` bypass)**. Viewing requires the usual `clipper-web` restart (user-managed).
Evidence: suite **1830 passed / 1 skipped**, ruff + ban-guard clean, tsc clean, **CDP real-browser
check** (zero console errors; R-a delete end-to-end; no-overflow; sidebar persist). **R1 follow-up
SHIPPED + MERGED** (`b172010`+`76536fa`, user GO): rendered-clip thumbnail strip on the jobs list
(`rendered_count` + ≤5 `thumbs` in `/api/ui/jobs`, reusing `_clip_rail`'s rendered verdict; SPA
`ClipThumbs`: lazy decode, 404 hides itself, 8pt sizing, zero-is-valid). Lessons:
vite `base` double-prefix blank page (invisible to TestClient) + root-gitignore `lib/` exclusion —
**shipped UI gets a browser check, never TestClient alone**. **NEXT: R2** (job detail + QC/
mutation JSON parity) — start with `/next-lane ui-react-2026-12-10`. Jinja UI untouched until
R4 parity; `/ui` still additive (restart user-managed).

(prior, session 3g — M10x Y2 LIVE)
**Branch `social-posting-2026-12-10` (merged to main):** **Y2 LIVE 2026-12-10** — user lifted the "don't post anything" hold for YouTube; **two real uploads** to the dedicated **SnipSync** channel (`@snipsync-v8x`, clipperqc@gmail.com), both read-back-verified `private` (m10-10 hard default held): `shorts/sV-3LFXfXKk` (194 MB) + `shorts/hsTI6ItL9U0` (101 MB, job `20617b0e…` Avengers post-credits). **Live lessons encoded**: `posting.timeout_s` 30→**600** in config.yaml (100–200 MB PUTs starved 30 s — WriteTimeout); **`401 youtubeSignupRequired`** = the signing-in account needs a browser-created YouTube channel before ANY API upload (no creation API); **trash titles are real** (M4 copies the first transcript line) → **m10-13** `clipper post --title/--description` per-enqueue overrides riding the existing pure `PostingOverrides` channel (`post_worker.enqueue(title=, description=)`; no `--privacy` flag by design; 3 tests). QC-button question answered: "Complete QC" only approves — posting is a separate explicit act (m10-7). Suite **1816 passed / 1 skipped**, ruff clean. Remaining: T1/I1 LIVE proofs (user: TikTok developer app; R2 bucket + Meta app + FB Page), T2 audit flip, O1 post-to-all, O2 outbox design pass (+ dashboard post-form title fields), M4 metadata-quality card. Card Y2 flipped LIVE with evidence; spec decision in `docs/spec/m10.md` §m10-13.

(prior, session 3f)
**Branch `social-posting-2026-12-10`** (off `main` @ `2db2abf`): **M10x lanes Y1 + T1 + I1 CODE SHIPPED** — (1) Y1 `clipper post-auth youtube` LIVE-run proven (user Google OAuth done; creds 0600 at `/mnt/rai-storage/clips/credentials/youtube.json`); **m10-12** `3edadcc` fixed the stale relative export path (every live post would have blocked). (2) **T1**: additive platform secrets channel (`PlatformSecrets` + `load_tiktok/load_instagram/load_r2` + `write_secrets_file`; config keys `posting.{tiktok,instagram,r2}_credentials_file`) + live `TikTokAdapter` (rotated-refresh persistence, FILE_UPLOAD ≤64 MB, status poll) + `post-auth tiktok` bootstrap. (3) **I1** (§2 option A adopted — R2, zero deps): pure SigV4 signer `s3sign.py` **proven vs the official AWS get-vanilla vector**; live `InstagramAdapter` (signed R2 PUT → presigned video_url → REELS container → publish → permalink → best-effort DELETE) + `post-auth instagram`. (4) `UNIMPLEMENTED_NOW` emptied — all 4 platforms have live adapters. Real-DB dry-run validated for tiktok+instagram rows (then cancelled to free slots). Suite **1813 passed / 1 deselected**, ruff clean, 9 commits. **User directive standing: "don't post anything" — Y2 live proof ON HOLD.** Remaining: Y2 (hold), T1/I1 LIVE proofs (user: TikTok developer app; R2 bucket + Meta app + FB Page), T2 audit flip, O1 post-to-all, O2 outbox design pass. Card: `docs/spec/cards/social-posting-2026-12-10.md`.

(prior, session 3e)
**Branch `trim-visibility-2026-12-10`** (stacked on `multigpu-p5b-2026-12-10`): (1) **trim "does nothing" DIAGNOSED + FIXED `bb3780b`** — audit.log proved every trim POST was a 422 (30–180 s gate) with an INVISIBLE error (off-screen #flash, no toast on non-2xx); now: hxflash mirrors errors to toasts + scrolls into view, the save-trim button is DISABLED outside the gate (legacy 15 s floor mirrored from cuts.py), and a no-op re-render shows "no changes — nothing to re-render" in the Activity tray. (2) **12 new caption fonts `817bbc9`** — install_fonts.sh grown to 13 SIL-OFL static TTFs (Anton, Bebas Neue, Archivo Black, Montserrat Black/Bold/SemiBold, Bangers, …), inventory rebuilt via fc-scan, picker verified. (3) **M10x social-posting card WRITTEN (PLANNED)** `docs/spec/cards/social-posting-2026-12-10.md` — orchestrator core already shipped (M10a–d) + YouTubeShortsAdapter already LIVE; lanes Y1/Y2 (YT credential bootstrap + proof), T1 (TikTok sandbox-first), I1 (Instagram — blocked on Business account + Meta review + public video_url strategy), O1 (multi-platform enqueue). **Blocked on 4 user decisions (card §3).** Suite **1732 passed / 1 deselected**, ruff clean. Card: `docs/spec/cards/trimfix-fonts-2026-12-10.md`.

(prior, session 3c/3d)
**postdeploy branch MERGED to main** (`69753ce..6530ac6`, pushed; C1 landscape captions + P6 auto render workers + P5a multi-GPU render spread — NVENC/NVDEC proven on all 3 GPUs incl. P100s). **New branch `multigpu-p5b-2026-12-10`** (P5b SHIPPED, awaiting merge/restart): `cfg.worker.max_concurrent_jobs=2` default → `worker.run_job` uses a **per-job flock** (`run/jobs/<id>.lock`) instead of the global lock; a **BLOCKING `run/gpu0.lock`** serializes transcribe+layout across concurrent jobs; `RunQueue(max_concurrent=N)` multi-worker (default 1 = M12 contract, dashboard wires 2); reconcile respects per-job locks. **USER DIRECTIVE — no env exposure**: P6/P5a defaults BAKED IN (`render_workers=0` AUTO, `gpu_indices="0,1,2"`) — `/etc/clipper.env` (root-owned) needs NOTHING; env knobs remain optional overrides. Multiple videos at once = enqueue 2 jobs, both run; realistic cap ~1.5–2× (6 shared cores). Remaining: P5c queue UI/state rows, P5d `/gpu` occupancy. **HOTFIX on the same branch (session 3d)**: yt-download jobs could race the M11 ingest window — `run_ingest`'s early return now VERIFIES artifacts (4 rows + files) and a per-job `ingest.lock` flock makes a second ingest refuse cleanly; P5b had removed the accidental global-lock exclusion that used to hide this. Suite **1725 passed / 1 deselected**, ruff clean. Prod restart still user-managed (`clipwebrestart`) — **a restart is needed to load the hotfix**.

(pipeline-speed card P1–P4 detail below, now merged+deployed) P1 `356d941` vectorized `facedec.decode_yunet` (detect 15.0→4.0 ms/frame, full clip 87.8→19.7 s; scalar-reference equivalence pinned); P2 `10f7b7b` clip-parallel layout (`cfg.faces.layout_workers=2`, env `CLIPPER_LAYOUT_WORKERS` — **3 workers CRASHES on the VRAM-starved GPU0; 2 is the ceiling**), worst-job layout 630.9→74.7 s = **8.4×** with P1, layout.json byte-identical; P3 `2b7a6e9` clip-parallel render (`cfg.render.render_workers=2`) = only **1.06×** (proven 6-core + shared-NVENC cap; kept positive default); P4 `1632e45` loud ASR CPU fallback (`last_load_note` → `<job>/asr_note.txt` → job-head `.asrnote` warn line; batch API doesn't exist; P100 cc6.0 rejected by ct2 — documented stop). Suite **1685 passed / 1 deselected**, ruff clean. **Awaiting: ff-merge + user restart + real dc8a rerun to re-measure.** User-action wins outside code: free pid 509425's ~7 GB on GPU0 (≈2× ASR instantly); sudoers for `-pl`; GPU reseat; zohair tailnet join.

Prod = `main` @ **b19a6bb**, MainPID **2348274** (restarted 14:12:42 UTC — M3 jobhead hotfix `4538f49`), schema v9, users: `rbilal` (admin), `zohair` (user, offline). Session 2 shipped + deployed two cards: **downloads-gpuhist** (D1 `/media?download=1` server-derived filenames, D2 `.dlbtn` clean anchors clip+source, G1 server-side GPU history `deque(maxlen=30)` in `web/gpu.py`, G2 stateless `gpumon.js` — sparklines survive refresh) and **phone-fit** (M1 `min-width:0`/`minmax(0,…)` containment killed the iOS zoom-out — clip page was 726px/job detail 438px at a 390px viewport; M2 `playsinline` + natural-height video on phone). Suite **1648 passed / 1 deselected**, ruff clean. **User directive standing: all front-end data must be meaningful + deliberately laid out**; phone pages must never exceed the viewport width (Safari zooms the session out); narrow-screen grids need collapse rules (M3: `.jobhead` H1 was crushed 16px×912px by its 322px action cluster). Friend-test: Option A tailnet, invite sent, **zohair offline for a bit** — check `tailscale status` + audit log when he's back. Open: sudoers for `nvidia-smi -pl` (user decision), perf card not started, GPU reseat (user), phone re-check on the real iPhone (user).
**NEWEST: gpu-roles card MERGED (ff `e293b6a..deda94c`) + DEPLOYED 2026-12-10** — prod MainPID 2238773 (RUNBOOK §3 PID check passed), journal clean, schema **v9 live**, `/gpu` + `/api/gpu` (3 GPUs) + `/users` render-verified, **`rbilal` promoted to admin**. Open: zohair tailnet join + feedback (→ cards); sudoers rule for `nvidia-smi -pl` undecided (power control returns the driver's verbatim refusal until then); perf card `docs/spec/cards/perf-2026-12-10.md` not started; GPU reseat (user). nvidia-smi monitor (`/gpu`, `/api/gpu` 1s-cached JSON, admin-only power limit with envelope validation + S4 audit), roles (migration v9 `users.role`, core last-admin guard, `web/users.py` admin CRUD, per-request sidebar identity chip), app-wide `hxflash.js` htmx error-flash re-surface (htmx 1.9.12 never swaps non-2xx). Security checklist S1–S7 in the card binds all lanes. Suite **1612 passed / 1 deselected**, ruff clean, live probes passed. Post-deploy: `clipper user role rbilal admin` + restart per OPS-RUNBOOK §3 + sudoers decision for `-pl`.
Suite **1539 passed / 1 skipped** (not-gpu), ruff clean; prod DB schema **v8**; dashboard = systemd `clipper-web.service` on `127.0.0.1:8000` behind tailscale serve, auth ON; data root `/mnt/rai-storage/clips`. **UI audit + redesign U1–U7 shipped on branch `ui-redesign-2026-12-10` (8 commits, NOT yet merged to main):** designed error pages + clip-detail 404 (the old `_clip_detail` wart — CLOSED), copy pass, a11y finish (h1/ARIA tabs/landmarks/favicon), persistent clip action bar, settings folds, htmx exit button (zero inline handlers — test-fenced), integer type scale. Deploy = merge to main + `sudo -S systemctl restart clipper-web.service` (user decision). **Studio overhaul V1–V4 (`docs/spec/cards/studio-overhaul-2026-12-10.md`) also shipped on the same branch** — sidebar app shell, job-head title + pipeline pill, registry badges/MM:SS/score-pills/filters, style-inspector rail beside the clips grid; suite **1567 passed / 1 deselected**; **USER ACCEPTED + DEPLOYED 2026-12-10: branch ff-merged to `main` (pushed), `clipper-web.service` restarted — prod :8000 now serves the new build** (U1–U7 + V1–V4 all live). Open: gpu-roles merge/deploy (user go), perf card (not started), GPU reseat (user), alert channel choice (ntfy vs ALERT_CMD). P3 UI findings F16–F18 remain optional backlog.

## STANDING RULE (user directive 2026-12-10) — docs/skills sync is part of every session
The "mental model" for this project = `.agents/skills/clipper-project/SKILL.md` + `.agents/skills/clipper-ui/SKILL.md` + this file + `docs/spec/cards/*.md` statuses. **Every session that ships anything MUST end with: AGENTS.md progress entry, milestones.md pointer line, card lane statuses flipped, and the two skills' status/facts updated — then commit.** Skills are what a fresh agent session loads; if the repo state and the skills disagree, the skills send the next session down the wrong path.


**Addendum (2026-12-10):** with the slim override in effect, "current status" also lives in
`AGENTS.override.md` §Current status — sessions that ship anything must update THIS file's
status section and `clipper-project/SKILL.md` status, and append the dated progress entry to
`AGENTS.md` as before (it is the history; the override is the loaded window onto it).
