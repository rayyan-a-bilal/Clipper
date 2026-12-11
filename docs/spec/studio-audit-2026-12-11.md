# Studio redesign — repository audit, functionality assessment & backend gap analysis (2026-12-11)

> Companion to `docs/spec/liquid-glass.md` (design reference) and
> `docs/spec/cards/studio-redesign-2026-12-11.md` (the task cards).
> This document is the PHASE-1/4/6 evidence base: what exists, where it
> lives, what is missing, and what must NOT be pretended. Written by a
> planning-only session — no application code was modified.

---

## 1. Repository architecture audit

### 1.1 Layout (generated dirs excluded: `node_modules`, `dist`, `.venv`, caches)

```
/home/rbilal/clipper
├── AGENTS.md                     # authoritative dated history (~300 KB — read sections, never wholesale)
├── AGENTS.override.md            # slim startup window: rules + Current status (loaded every session)
├── README.md / GITHUB_README.md  # product docs (updated by ui-polish lane 2026-12-11)
├── BLOCKED.md                    # open blocked items (bench proofs, TED relayout, M10x live proofs)
├── config.yaml                   # runtime config (loaded from CWD; CLIPPER_ env overrides)
├── docs/
│   ├── OPS-RUNBOOK.md            # systemd clipper-web.service, restart ritual
│   ├── SECURITY-AUDIT-*.md       # threat models + findings
│   ├── AUDIT-2026-12-0{4,7}.md   # dashboard/ops audits
│   └── spec/
│       ├── milestones.md         # milestone index + post-milestone card pointers
│       ├── m2..m14-*.md, pipeline.md, contracts.md, llm.md, scoring_prompt.md, web-daemon.md
│       └── cards/*.md            # THE WORK QUEUE — Status sections of cards are the only queue
├── .agents/skills/               # clipper-project / clipper-ui / clipper-codegen SKILL.md (loaded per task)
├── .pi/prompts/next-lane.md      # session-loop lane starter
├── src/clipper/
│   ├── models/                   # ALL data contracts (pydantic, schema_version=1) — the only home
│   ├── adapters/                 # ALL GPU/ffmpeg/network/model I/O (each has a CPU-only Fixture)
│   ├── stages/                   # ingest, transcribe, analyze, candidates, score, select,
│   │                             #   quick_split, layout, render (9-stage STAGE_PLAN)
│   ├── pure core modules         # candidates, scoring, selection, cuts, captions, layouts,
│   │                             #   tracking, quick_split, overrides, qc_edits, qc_actions,
│   │                             #   rerender, posting, post_worker, metadata, …
│   ├── worker.py / worker_stages.py / runsvc.py / worker_plan.py  # orchestration (flocks, RunQueue)
│   └── web/                      # FastAPI tier
│       ├── app.py routes.py mutations.py posts.py runs.py sources.py
│       ├── queue.py users.py gpu.py authsec.py tabs.py hardening.py
│       ├── uispa.py uimutate.py  # React-SPA JSON lanes (GET envelopes + mutation mirrors)
│       ├── templates/ static/    # legacy Jinja/HTMX surface (fallback until deprecation lane)
│       └── ui/                   # ★ THE REACT APP (foundation for this redesign)
├── tests/                        # ~1892 CPU-only pytest; per-lane pin files; no GPU/network ever
├── scripts/                      # stage runners, installers, check_ui_bans.py (design ban guard)
└── assets/                       # M9c asset tree: fonts/ (13 SIL-OFL TTFs), styles/ (2 presets), safe_zones.json
```

### 1.2 React application (`src/clipper/web/ui/`) — the foundation

- **Stack (user-approved 2026-12-10):** React 18 + TypeScript, Vite 6, Tailwind
  CSS v4 (CSS-first `@theme` tokens), lucide-react. **No react-router** (hand-rolled
  hash router, ~15 lines, `App.tsx::useHashRoute`). Recharts was added in R4 and
  **removed again in ui-polish** (dep dropped, −33 kB). Node exists only on the dev
  box; **`dist/` is committed** — prod runs no Node.
- **Routes (hash):** `#/` jobs list · `#/job/<id>` job detail · `#/clip/<id>` player-first
  clip editor · `#/clip/<id>/posting` posting sheet (must be matched BEFORE the bare
  clip route) · `#/posts` outbox · `#/gpu` GPU monitor · `#/users` admin. Anything
  else → "classic UI" fallback notice.
- **Pages/components:** `JobsPage` (+`NewJobForm`), `JobDetailPage` (1031 lines — head,
  stage rail, clip cards, QC bars, disclosure forms, registry, batch checkboxes),
  `ClipEditorPage` (732 lines — player + trim track + caption overlay + font picker +
  preview-frame burn), `ClipPostingPage`, `PostsPage`, `GpuPage`, `UsersPage`;
  components `Sidebar`, `ActivityDock`, `Toaster`, `BatchApplyPanel`, `JobSettingsPanel`,
  `CaptionOverlay`, `bits.tsx` (StateBadge/QuietBadge tone vocabulary).
- **State/data:** no state library — per-page `useState`/`useEffect` fetch;
  `lib/api.ts` (560 lines: GET envelopes + `postForm`/`postJson` mirrors, CSRF header
  from cookie, error-text extraction, 401→`/login`), `lib/notify.tsx` (toast +
  persistent inbox), `lib/theme.tsx` (dark default, persisted `clipper.theme`).
- **Styling/design tokens:** `src/index.css` — `@theme` tokens (ink/paper/panel/line/
  accent `#22D3C5`/ok/warn/err/card) + `.dark` scope redefining the same tokens
  (whole SPA flips via one class); `html{font-size:125%}` root scale (operator
  directive — never use px text utilities); `prefers-reduced-motion` kill-switch;
  focus-ring accent outline. Scanner pinned (`source(none)` + explicit `@source`).
- **Mechanical design guards:** `scripts/check_ui_bans.py` fails the build on ANY
  `linear/radial/conic-gradient(` and any `box-shadow`/`text-shadow` beyond the single
  whitelisted hairline (`0 1px 2px 0 rgba(…,≤.1)`), checked against the BUILT css.
  Tailwind's scanner reads comments too — risky words must be assembled.
- **Served by:** `web/uispa.py` (`GET /ui` shell, `/ui/assets` mount) +
  `web/uimutate.py` (JSON mutation mirrors). Auth inherited from `AuthMiddleware`
  (never write SPA auth code). JSON lanes: `/api/ui/jobs`, `/jobs/{id}` (+`?light=1`),
  `/clips/{id}/editor`, `/tasks`, `/me`, `/posts`, `/gpu`, `/users` + mutation mirrors
  whose bodies FLATTEN INTO the classic coercion helpers (one copy of every rule).
- **Verification doctrine (hard-won, binding):** shipped UI work gets a **CDP
  real-browser check** (zero-dep headless-chromium driver, cached shell), never
  TestClient alone; per-lane pin test files (`tests/test_ui_r*_*.py`); dist-freshness
  pins; 390px no-overflow probe; zero unexpected console errors.

### 1.3 Backend architecture (relevant surface for the redesign)

- **Pipeline:** 9 coarse stages (`worker_plan.STAGE_PLAN`): prep → transcribe →
  analyze → candidates → scoring → selection → clip_plans → layout → render.
  Artifacts are typed JSON in the job dir; zero-is-valid everywhere; resumable.
- **Orchestration:** `worker.run_job` under per-job flock (+ global `gpu0.lock` for
  transcribe/layout); `runsvc.RunQueue` (dashboard RUN/RE-RUN/STOP); `web/queue.py`
  durable task supervisor (downloads/rerenders, one at a time) surfaced in the SPA
  Activity dock (`/api/ui/tasks`, 2.5 s poll).
- **AI/ML actually in the box (all local, no cloud):** faster-whisper ASR
  (`large-v3-turbo`, GPU auto-ladder); PySceneDetect shots; YuNet face detection
  (onnxruntime, GPU0) + greedy-IoU association + `bridge_tracks`; managed ephemeral
  Ollama (`gemma4:12b`, port 11435, `think=false`) for scoring + metadata; ffmpeg
  NVDEC/NVENC render with karaoke ASS captions + hook overlay; heuristics-only
  candidate generation (hook keywords/density/energy/silence/niche, TOP_K=20, NMS).
- **Scoring contract (M5, immutable without spec decision):** fixed 5 axes
  (hook/payoff/self_contained/emotion/clarity), fixed weights, fixed gate;
  `SCORING_SYSTEM` prompt is canonical in `prompts.py` + mirrored in
  `docs/spec/scoring_prompt.md`. **There is no user-prompt-conditioned scoring or
  discovery anywhere in the pipeline today.**
- **Formats (Q4):** `FormatPreset` = tiktok (1080×1920, 9:16) / landscape
  (1920×1080) / square (1080×1080). **No 4:5.** `ClipPlan.format` + `Job.format`
  exist as additive fields; per-clip format OVERRIDE plumbing is an honest gap
  (see video-editor card §2.1).
- **Captions:** ASS karaoke writer (`captions.py`, format-aware PlayRes after C1),
  20 override knobs, 13 installed fonts (fc-scan inventory), style presets as
  `assets/styles/*.json` — **currently only `default` + `compact`**. Pure
  `captions.ass_to_events` parser feeds the SPA overlay (R3).
- **Tracking data:** per-clip `layout.json` (`ClipLayoutArtifact`) carries
  `tracks: list[RegionTrack]` with `keys` at native fps, clip-relative timestamps,
  source-pixel coordinates — **the data for a tracking overlay already exists**;
  no JSON endpoint exposes it to the SPA yet.
- **Posting:** adapters for `youtube_shorts` (LIVE-proven), `tiktok`, `instagram`
  (R2 via pure SigV4; live proofs pending user accounts), `manual`. **No LinkedIn,
  Facebook, or X adapters exist.** Dry-run default, typed-clip_id LIVE confirm.
- **Ingestion:** URL-only (`yt-dlp`, SSRF-guarded, `POST /jobs/new`). **There is NO
  file-upload endpoint** (explicitly noted "NO upload endpoint" since M9f).
- **Preview:** tier-2 burned preview frame (`POST /api/ui/clips/{id}/preview`,
  explicit action, real ffmpeg burn); tier-1 CSS caption stage in classic UI.
- **Security posture (M13):** accounts + hashed sessions, CSRF double-submit,
  audit log, SSRF guard, id-gated URL families (`_GATED_PREFIXES` — any new
  id-carrying family must extend it).

### 1.4 Test & doc conventions

- Tests: CPU-only pytest (`-m "not gpu"`), per-lane pin files, fixtures for every
  adapter, golden JSON byte-identical, suite count is a status metric (currently
  **1892 passed / 1 skipped**).
- Task cards: `docs/spec/cards/<slug>-<date>.md`; the **Status section is the queue**;
  `/next-lane [slug]` starts one fresh session per lane; branch per card
  (`<milestone>-<slug>`); merges are the user's.
- Docs sync is a standing user directive: every shipping session ends with AGENTS.md
  entry + milestones.md pointer + card flips + skill updates + override status.

---

## 2. Markdown documentation inventory (complete, repo-wide)

Authoritative-for-agent-instructions: `AGENTS.override.md` (loaded window), the three
`.agents/skills/*/SKILL.md`, `AGENTS.md` (history — read by section).

| Path | What it is | Authority for this work |
|---|---|---|
| `AGENTS.md` | dated session history, rules, status | authoritative log; sections only |
| `AGENTS.override.md` | slim rules + Current status | binds this session; "big redesign card incoming" |
| `README.md`, `GITHUB_README.md` | product docs | must be updated when the redesign ships |
| `BLOCKED.md` | open blocked items | unchanged by this work (bench proofs, M10x live proofs) |
| `.agents/skills/clipper-project/SKILL.md` | operating rules, paths, invariants | binds every lane |
| `.agents/skills/clipper-ui/SKILL.md` | design system + web contracts | **the design authority today (Runway-inspired)** — a Liquid Glass direction SUPERSEDES parts of it via spec decision, not silently |
| `.agents/skills/clipper-codegen/SKILL.md` | code placement discipline | binds backend lanes |
| `docs/spec/milestones.md` | index + pointers | add pointer for the new card |
| `docs/spec/m2..m14*.md`, `pipeline.md`, `contracts.md`, `llm.md`, `scoring_prompt.md`, `web-daemon.md` | milestone specs + contracts | contracts.md must mirror any new endpoint/contract |
| `docs/spec/cards/*.md` (18 cards) | the working queue | `ui-react-2026-12-10` (R0–R5 shipped), `ui-polish-2026-12-11` (shipped), `video-editor-2026-12-11` (PLANNED — heavily overlapping, see §5), `perf-2026-12-10` (drafted), others complete |
| `docs/OPS-RUNBOOK.md`, `docs/SECURITY-AUDIT-*.md`, `docs/AUDIT-*.md` | ops/security | deploy + security checklist S1–S7 binds admin surfaces |
| `deploy/README-upnp.md` | UPnP note | irrelevant here |

**Contradiction watch:** (a) `clipper-ui/SKILL.md` design section says
"zero backdrop-filter, NEVER pills, radius 4/6/8" — the Liquid Glass direction
contradicts this deliberately and must be recorded as a dated spec decision before
any glass CSS ships; (b) README says format presets include "shorts" — the enum
has tiktok/landscape/square only; (c) `BLOCKED.md` M10x item is stale (adapters
shipped; live proofs remain).

---

## 3. Existing functionality assessment (what the redesign builds on)

Already working and reusable — do NOT rebuild:

| Capability | Where | Redesign relevance |
|---|---|---|
| Jobs list + attention groups + thumb strip + RUN/RE-RUN/STOP | `JobsPage.tsx`, `/api/ui/jobs` | Exp. C gallery sits on this data |
| Job detail: stage rail, clip cards, QC bars, registry, batch panel | `JobDetailPage.tsx`, `/api/ui/jobs/{id}` | studio stage content |
| Player-first clip editor: karaoke overlay, trim track w/ gate clamp, font picker, preview-frame burn | `ClipEditorPage.tsx`, `CaptionOverlay.tsx`, `/api/ui/clips/{id}/editor` | Exp. D starts here; video-editor V1 supersedes |
| URL intake (mode/captions/format knobs) | `NewJobForm.tsx` → `POST /jobs/new` | Exp. C pill input reuses it |
| Activity dock (tasks poll + inbox), toasts, theme toggle, sidebar | `ActivityDock/Toaster/Sidebar`, `lib/*` | Exp. C generation progress rides this |
| Posting sheets (eligibility, payload preview, typed LIVE) | `ClipPostingPage.tsx`, `/api/ui/posts` | Exp. C platform indicators + S7 publish flow |
| Scores per clip (weighted + axes) in envelopes | `api.ts` types, selection artifacts | score badges are real data |
| Rendered clip thumbnails + final video streaming (`/media`, 206) | routes + `ClipThumbs` pattern | all video previews |
| Quick mode + force-select + gate overrides | pure `quick_split.py`, qc_actions, mirrors | discovery fallback path |
| Batch preview/apply + one-step undo, metadata regen | R5 mirrors | Exp. D multi-clip styling |
| Dark mode default + root 125% scale + ban guard | `index.css`, `check_ui_bans.py` | glass work must keep these green |

---

## 4. Proposed information architecture (Phase 4)

**Do not create four unrelated top-level pages.** The four experiences are stages of
one project lifecycle, and the pipeline is job-shaped. Proposal:

```
#/                      Jobs (Exp. C intake hero lives here — already does)
#/job/<id>              Project home (existing detail page, reskinned)
#/job/<id>/studio   ★  ONE glass workspace, stage-routed internally:
     ├─ source      full-source player (video-editor V1: shot bands,
     │              transcript density, clip windows w/ drag handles)
     ├─ discover    Exp. A ClipAnything (prompt + chips + filmstrip)  [S6]
     ├─ candidates  registry + scoring + make-clip (exists on detail page)
     ├─ reframe     Exp. B side-by-side original↔crop + tracking overlay [S4]
     ├─ captions    Exp. D preset/font/effects panel beside preview      [S5]
     └─ export      final preview → download / post (posting sheet deep-link)
#/clip/<id>             existing player editor — RETIRES after studio consolidation
                          (user validation gate, same rule as Jinja deprecation)
#/posts #/gpu #/users   unchanged (admin surfaces keep classic chrome)
```

Rationale: (1) the studio reuses the R2/R3 JSON envelopes and shared apply-halves —
zero new mutation families except discovery (S6) and window→clip (video-editor V0,
absorbed); (2) it makes the video-editor card's V1–V4 vision the studio shell
instead of a competing page; (3) Exp. A/B/D are honestly *stages* because the
pipeline is offline — the studio is a review-and-direct tool, not a live editor.

Sidebar stays: Jobs · Outbox · (admin: GPUs, Users). The studio is reached FROM a
job, not from global nav.

---

## 5. Relationship to the queued `video-editor-2026-12-11` card

That card (PLANNED, lanes V0–V4) overlaps this redesign heavily:

- V0 (per-clip format + window→clip core) → **prerequisite backend for S4/S6**;
  absorbed as the studio's backend lane (studio cards reference V0, do not re-spec it).
- V1 (source player) → the studio `source` stage.
- V2 (crop & format overlay) → Exp. B reframe stage mechanics.
- V3 (tracking visibility) → Exp. B tracking overlay (same data: `layout.json` keys).
- V4 (consolidation) → S7.

**Recommendation (user decision):** treat `studio-redesign-2026-12-11` as the
umbrella; the video-editor card becomes its backend/sub-lane source rather than a
parallel queue entry. Marked in §7 assumptions — do not silently delete either card.

---

## 6. Backend / model capability audit (Phase 6 classification)

Scale: **1** fully implemented · **2** partial · **3** backend done, frontend missing ·
**4** new backend work · **5** new model work · **6** unknown/investigate.

| Capability | Class | Evidence / note |
|---|---|---|
| URL ingestion (yt-dlp, SSRF guard) | **1** | M11 + `POST /jobs/new` + SPA form |
| **File upload ingestion** | **4** | No upload endpoint exists ("NO upload endpoint" since M9f). Needs: multipart route, size limits, storage under `sources.dir`, job creation, security review (id-gating, CSRF already generic). Exp. C's "upload a file" is backend work, not UI. |
| Transcription (+ASR knobs) | **1** | M2/M3d |
| Candidate generation (heuristic) | **1** | pure `candidates.py` |
| AI scoring (fixed axes/gate) | **1** | M5; prompt is canonical, NOT user-conditioned |
| **Prompt-conditioned clip discovery (Exp. A)** | **5+4** | Nothing prompt-conditioned exists. Realistic local design: new *discovery pass* that re-ranks/annotates the existing candidate set (or fresh windows) with the user prompt injected into a NEW system prompt via the same managed-Ollama client; new artifact contract (`discovery.json`, schema_version=1) + stage + JSON envelope; zero-is-valid; MockLLM tests. Must NOT filter hardcoded clips client-side. Model quality on gemma4:12b is unknown → investigation lane first (S6a) with a scored eval on the TED fixture. |
| Face detection + tracking | **1** | M6 incl. bridging |
| Reframe/crop pipeline (3 formats) | **1** | M6/M7 + Q4 presets |
| **4:5 aspect ratio** | **4** (small) | New `FormatPreset` member + dims/rational + caption PlayRes rule + safe-zone entry + render verification. Contract change → spec decision first (contracts.md). |
| Per-clip format override | **2** | `ClipPlan.format` field exists; override UI + dirty-set plumbing = video-editor V0 work |
| **Tracking overlay data to frontend** | **3** | `layout.json` keys exist per clip (native fps, source px); no JSON endpoint; S4 adds a pure serializer + envelope field (mirror the R3 editor-envelope pattern) |
| **Manual tracking target adjustment** | **2→4** | `forced_layout`/manual layout_source exists (M6e); keyframe-level steering does NOT — video-editor card already classes stretch as "not a promise". Ship window-level face-follow toggle only. |
| Caption rendering (karaoke, 20 knobs, 13 fonts) | **1** | M7 + trimfix fonts |
| **Caption preset library** | **4** (content, not model) | Only `default`+`compact` presets exist. Building Clipper-identity presets = new `assets/styles/*.json` entries (pure data; each is caption+layout overrides) + a preview-render assay per preset. No proprietary names/styles copied. |
| Live caption preview in player | **1** | R3 `CaptionOverlay` (never parse ASS client-side) |
| **Live crop/format preview in player** | **2** | CSS crop overlay on the player is feasible (cheap, honest as "preview"); committed proof = tier-2 burn (exists). Video-editor V2 owns the burn wiring. |
| Clip windows from full-source timeline | **4** | video-editor V0 pure core (window→validated ClipPlan via cuts.py) |
| Quick mode ("auto-edit") | **1** | pure `quick_split.py` + job mode knob — Exp. C's "Auto-edit" secondary action maps to this honestly |
| Export (download, versions) | **1** | M9d export + `?download=1` |
| Publishing: YouTube | **1** | live-proven (Y2) |
| Publishing: TikTok / Instagram | **3** | adapters shipped; live proofs pending user accounts — UI must not imply verified |
| **Publishing: LinkedIn / Facebook / X** | **4/5** | No adapters, no credentials channels, no app registrations. Out of scope for this card; platform badge set must be honest (only shipped platforms get icons). |
| Background jobs + progress | **1** | RunQueue + tasks queue + dock |
| Scores in UI data | **1** | weighted + axes in envelopes (registry score pills exist) |

---

## 7. Assumptions & unresolved questions (need user answers before/during lanes)

1. **Ban-guard amendment (GATE).** Liquid Glass needs `backdrop-filter` and subtle
   specular sheen; the standing bans forbid ALL gradients and non-hairline shadows,
   and the classic design doc says "zero backdrop-filter". Per the spec-before-code
   rule this needs a dated decision + `check_ui_bans.py` amendment (proposal: keep
   the gradient ban EXCEPT a whitelisted single-purpose sheen token; allow
   `backdrop-filter`; keep shadows hairline-only). **User approval required.**
2. **Card relationship:** umbrella-over-video-editor-card vs parallel queues (§5).
3. **ClipAnything model budget:** prompt-conditioned discovery adds an LLM pass per
   job (managed Ollama, gemma4:12b). Acceptable latency? Discovery re-runs on prompt
   edit (cost) or cached per job+prompt?
4. **Upload ingestion:** accept local file uploads at all (disk + security review),
   or keep URL-only and label the pill input honestly?
5. **4:5 preset:** confirm adding `FormatPreset` member (contract change).
6. **Caption preset identity:** who names/designs Clipper's own preset set? Proposal:
   6–8 presets derived from the existing knob space (e.g. Bold Karaoke, Clean Lower,
   Pod, Hook-first…), each pinned by a burn assay — no OpusClip style names.
7. **Exp. B honesty:** tracking is offline (per-clip layout stage), not real-time.
   The reframe stage shows *computed* results + explicit re-layout actions. Confirm
   copy is acceptable (it is, per the standing honesty rule).
8. **R3 editor retirement:** studio consolidates; does `#/clip/<id>` retire in S7 or
   stay as a per-clip shortcut? (Precedent: Jinja stays until user validation.)

---

## 8. Execution-order recommendation (summary — full graph in the card)

S0 (design decisions + tokens) → S1 (shell/layers) → S2 (studio shell IA) →
then in parallel-by-queue order: S3 (Exp. C) → S4b (Exp. B UI, after S4a backend) →
S5b (Exp. D UI, after S5a presets) → S6b (Exp. A UI, after S6a discovery backend) →
S7 (consolidation). One lane per session (`/next-lane studio-redesign-2026-12-11`),
baseline gate before each, docs sync after each.