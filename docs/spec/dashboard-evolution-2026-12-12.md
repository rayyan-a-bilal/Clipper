# ClipperQC — Dashboard Evolution & Product Architecture Plan (2026-12-12)

**Status: APPROVED 2026-12-12 (user: "continue with the plan for the other
lanes"); D5 + D0 + D1 SHIPPED 2026-12-12 (branches `dashboard-evolution-d5`,
`dashboard-evolution-d0`, `dashboard-evolution-d1` — lane statuses below).
D2–D3 queued as Phase D in `docs/spec/loop-plan-2026-12-12.md`; D4 remains
roadmap-only.**
Discovery + planning per the task card. Every finding below was verified
against source code on `main` @ `1fd1f59` (post overnight-lane-loop, which
shipped A1–B4: T1b, T2-audio, T2-hook, T2-ssd, T3, V0, S4a, S4b, S5a).
Uncertainties are flagged explicitly. Reference product: Opus Clip
(descriptions from the task card — no image interpretation used).

---

## Deliverable 1 — Codebase discovery report

### 1.1 Verified directory structure (top level, product code only)

```
src/clipper/
  cli.py worker.py db.py config.py sources.py posting.py post_worker.py
  facedec.py captions.py cuts.py layout.py faces.py vision.py ...
  adapters/          # ALL gpu/ffmpeg/network/model I/O (Fixture per adapter)
  models/            # ALL data contracts (pydantic v2) — job/clip/candidate/
                     #   posts/artifacts/gpu/users... (NO ORM; raw sqlite3)
  stages/            # pipeline stages (ingest→transcribe→...→render)
  web/
    app.py           # create_app — FastAPI factory, auth middleware wiring
    routes.py        # surviving server-rendered surface + /api/ui/jobs +
                     #   /api/ui/tasks + shared readers (_decorate_job etc.)
    uimutate.py      # /api/ui/jobs/{id}, /studio, /clips/{id}/editor +
                     #   ALL clip/job mutation mirrors (apply_* halves)
    uiintake.py      # POST /api/ui/jobs/new + /upload (O0 mirrors)
    uploads.py sources.py runs.py mutations.py queue.py posts.py gpu.py
    users.py authsec.py hardening.py uispas.py
    static/ templates/   # login + error pages ONLY (classic UI deleted T1a;
                         #   classic POST routes deleted T1b, session 4a)
    ui/              # React SPA source + committed dist/ (prod runs no Node)
      src/App.tsx components/ pages/ lib/ index.css
docs/spec/           # milestones + m*.md specs + cards/*.md + loop-plan
.agents/skills/      # clipper-project / clipper-ui / clipper-codegen
.pi/prompts/next-lane.md   # the session-loop ritual template
```

Data root (verified on disk): `/mnt/rai-storage/clips/` — `clipper.db`
(sqlite, WAL, schema v9: jobs/stages/clips/candidates/posts/tasks/users/
sessions/job_reports), `sources/` (original uploads/downloads), `jobs/<id>/`
(per-job artifacts: probe.json, proxy.mp4, audio.wav, words/sentences/shots/
silence/energy/candidates/selection/clip_plans/report.json, `clips/<clip>/`
with final.mp4, thumbnail.jpg, captions.ass, layout.json, render.json,
render_history.json, mezzanine/vision/audio), `exports/<jid>/<cid>/final.mp4`
(byte-identical posting copies, `posting.EXPORT_FINAL_PATH_FMT`), `credentials/`,
`llm/`, `logs/`, `models/`, `run/` (locks). `clips/` at data-root top level
exists but is EMPTY (legacy).

### 1.2 Frontend architecture (verified)

- **Stack:** React 18 + TypeScript + Vite 7 + Tailwind v4 (`@tailwindcss/vite`)
  + lucide-react. NO router library — hand-rolled hash router in `App.tsx`
  (~40 lines, regex-matched, studio route matched before bare-job on purpose).
- **Design system:** "Apple Liquid Glass" tokens in `index.css` (glass-1/2/3
  surfaces, env washes, ink/ink-soft/paper/accent scale, dark default + light
  flip via `.dark` scope; 125% root scale). Primitives in `components/bits.tsx`
  (GlassPanel, GlassCard, GlassTabs, PillInput). Ban-guard
  (`scripts/check_ui_bans.py`) mechanically forbids gradients/drop-shadows/
  text-shadow on the built CSS. Concentric radius law, one whitelisted sheen.
- **Pages (routes, all verified in App.tsx):**
  `#/` JobsPage (intake + attention groups + all jobs) · `#/job/<id>`
  JobDetailPage (head, stage rail, clip cards, QC actions, disclosure forms,
  registry) · `#/job/<id>/studio/<stage>` StudioPage (6-stage workspace:
  source/discover/candidates/reframe/captions/export — persistent proxy player,
  timeline w/ shot markers + clip regions; ReframeStage + TrackingBoundary live
  as of B2/B3; other stages honest stubs) · `#/clip/<id>` ClipEditorPage (R3:
  karaoke overlay, trim track, 20-knob style commit) · `#/clip/<id>/posting`
  ClipPostingPage (two-step LIVE) · `#/posts` PostsPage · `#/gpu` GpuPage
  (admin) · `#/users` UsersPage (admin) · `#/studio-preview` (dev gallery).
- **Components:** Sidebar (COLLAPSIBLE glass rail: 64px icon rail / 240px
  labeled at ≥md, persisted `clipper.ui.sidebar`, theme toggle, admin-gated
  items — 4 nav items today: Jobs, Outbox, GPUs, Users), ActivityDock (2.5 s
  tasks poll, error/deletion inbox), Toaster, VideoPreview, CaptionOverlay,
  ReframeStage, TrackingBoundary, StudioAmbient (T3 video-behind-glass, shipped
  in the overnight loop), BatchApplyPanel, JobSettingsPanel.
- **Lib:** `api.ts` (getJson/postJson/postMultipart + guard + CSRF),
  `recipes.ts` (intake recipe presets — pure), `theme.tsx`, `notify.tsx`,
  `util.ts`.
- **Responsive:** explicit-col grids, `min-w-0` containment, dvh shell, 390px
  no-overflow is a pinned acceptance rule; phone stage rail wraps below sm.

### 1.3 Backend architecture (verified)

- FastAPI factory (`web/app.py`); auth middleware (sessions + CSRF + throttle +
  audit); hardening id-gate on URLs; `/media/{path}` with `safe_join` +
  server-derived `?download=1` filenames (G7 anchors ported in the loop).
- **The SPA is the entire UI** (classic Jinja/HTMX deleted T1a; classic POST
  routes deleted T1b by the overnight loop — session 4a). All product surface
  is JSON under `/api/ui/*` (full inventory grepped: jobs list/detail/studio/
  editor envelope, intake new/upload, run/rerun/stop, task cancel, clip
  approve/reject/trim/caption/layout/format/rerender/delete, job delete/
  format/gate/asr/reselect, batch-apply + confirm + undo, metadata regen,
  preview, posts list/post/retry/cancel, posting sheet, me, users CRUD,
  gpu/power, fonts, styles, gpu, tasks).
- **Queue/locks (unchanged by any UI work):** durable sqlite task queue,
  `worker.lock` / per-job `run/jobs/<id>.lock` / blocking `gpu0.lock`,
  `post.lock`; RunQueue multi-worker; one-lane-at-a-time discipline.
- **Pipeline:** ingest → transcribe → shots/silence/energy → candidates →
  LLM scoring (ephemeral Ollama) → selection → cuts → faces/layout → render
  (NVDEC/NVENC + karaoke ASS). Quick mode skips LLM (sentence-boundary split).

### 1.4 Data relationships (verified against db.py + models/)

- `jobs` (job_id PK, source_path, client, niche, state, created_at, updated_at)
  — the Job model adds stages/mode/captions/format. **A job IS a project:**
  one source video → one job row → N clips. There is NO project abstraction
  and none is needed (see Deliverable 4).
- `clips` (clip_id PK, job_id FK-by-convention, plan_json, status) — plan_json
  carries title/score/duration/format overrides; render truth lives in
  `jobs/<id>/clips/<cid>/render.json` (duration_s) — the gallery already reads
  it (`_clip_row_json` ships weighted_score/duration_s/platforms).
- `candidates` (cand_id, job_id, candidate_json, score_json), `posts`
  (id, clip_id, platform, state, payload_json), `tasks` (durable queue,
  `job_id` rides for completed/ingested tasks — O2 watcher uses it).
- Titles: no title column anywhere — `routes.pretty_title(source_path)` derives
  a clean title at read time (yt-dlp `[id]` tag → badge). Verified.

### 1.5 The "loop coding" feature — FINDING: it does not exist in the product

Grepped every product source for "loop": the only hits are asyncio event-loop
calls, a CSS comment, and `<video loop>` on the ambient backdrop. **ClipperQC
has no user-facing "loop coding" feature.** The only "loop coding workflow"
that exists is the **agent session-loop infrastructure** (built 2026-12-10/12,
documented in AGENTS.md §Session loop + `.pi/prompts/next-lane.md` +
`docs/spec/loop-plan-2026-12-12.md` + the out-of-repo driver
`~/lane-loop/run-loop.sh`):

- **Initiation:** human types `/next-lane [card-slug]` in a fresh pi session
  (or the driver launches headless `pi -p` sessions automatically).
- **Configuration:** the template carries the ritual (context load → baseline
  gate → one lane → review → docs sync → standing merge GO); the driver pins
  model (`strata/qwen4-35b-a3b-ud-q4_k_xl:high`), per-session timeout (3 h),
  max sessions (20), deadline, dirty-tree guard, skip policy.
- **Monitoring:** `~/lane-loop/STATUS.md` (one line per session), per-session
  transcripts in `logs/session-N.log`, the loop-plan **ledger** (in-repo, the
  durable record), ActivityDock for product tasks (unrelated).
- **Output association:** every lane = one card lane checkbox + one AGENTS.md
  dated entry + one ledger line + one merged branch. Cards ARE the output index.
- **Error handling:** red baseline = stop; mid-lane failure = branch left
  unmerged + ledger line; BLOCKED/user-decision lanes are skipped with a
  recorded reason; LOOP-DONE stops the driver.
- **Known defects found today:** (1) the driver's LOOP-DONE detection was a
  substring grep — a session summary containing "Not printing LOOP-DONE"
  false-positived and killed the run after B4 (FIXED 2026-12-12: exact-line
  match `grep -qx`). (2) The driver + template live partly OUTSIDE the repo
  (`~/lane-loop/`) — unversioned, undiscoverable from a fresh clone.

### 1.6 Markdown documentation discovered (60 files)

Inventory verified (`find`): AGENTS.md (~230 KB authoritative history),
AGENTS.override.md (loaded window), 3 project SKILL.mds, BLOCKED.md,
docs/spec/{milestones,contracts,pipeline,liquid-glass,llm,m2–m14,loop-plan,
studio-audit,web-daemon,scoring_prompt}.md, 20 task cards in docs/spec/cards/,
3 security audits + 2 AUDIT docs + OPS-RUNBOOK, GITHUB_README.md, README.md.
**README-vs-reality drift found (do NOT trust it blindly):** README still says
"legacy Jinja2/HTMX surface remains as a fallback" (FALSE — deleted T1a/T1b),
status table dated 2026-12-11 (video-editor "planned" — V0 shipped + V1
absorbed into S2; suite count stale). A README-accuracy lane is proposed (D5).

---

## Deliverable 2 — Current vs proposed product structure

Current nav (Sidebar.tsx, verified): **Jobs (#/)** · Outbox (#/posts) ·
GPUs (admin) · Users (admin) + theme/collapse controls. The Jobs page is
everything: intake, Needs-you, in-flight, done, all jobs.

Proposed (Opus-inspired organization, ClipperQC identity retained):

| Proposed nav        | Route          | Today's functionality that lands here                                             | New work |
|---------------------|----------------|-----------------------------------------------------------------------------------|----------|
| **Home**            | `#/`           | Prominent intake (NewJobForm — already recipe-aware), Needs-you attention groups   | Recipe quick-start cards row; recent-projects strip; recent-clips strip; workspace stats |
| **My Projects**     | `#/projects`   | The full jobs list (all four attention groups + ClipThumbs) moves here            | Grid/list toggle, search, state filter, sort — over EXISTING job data |
| **Asset Library**   | `#/assets`     | Nothing today (media only reachable via job pages + /media links)                 | New read-only index endpoint + grid page (sources, proxies, rendered clips, thumbnails) |
| Outbox              | `#/posts`      | unchanged                                                                           | — |
| GPUs / Users (admin)| unchanged      | unchanged                                                                           | — |
| **Brand Kit**       | — (roadmap)    | Nothing; existing reusable surfaces documented in Deliverable 4.4                  | NOT built this iteration |
| Studio / editors    | deep links     | `#/job/<id>/studio`, `#/job/<id>`, `#/clip/<id>` — reached from Projects/Home      | — |

**Deliberately NOT added** (no backend exists — per card §4E): Calendar,
Analytics (the GPU page is infra monitoring, not content analytics), Social
accounts (platform adapters exist server-side but there are no connected-
account records to manage), API Access (the `/api/ui/*` surface is
session-authed internal, not a product API), global Settings (only per-job
JobSettingsPanel + admin Users page exist). A "Loops" nav item is also NOT
proposed — the session loop is a dev-process tool, not a product feature
(see Deliverable 5 for its roadmap).

---

## Deliverable 3 — Homepage (Home) redesign plan

Section-by-section, top to bottom (all on S0 glass primitives, dark default,
390px-pinned):

1. **Create panel (top, prominent).** The EXISTING `NewJobForm` (already the
   full Opus anatomy: "+" picker + drag-drop, link pill, recipe dropdown,
   submit via the O0 mirrors). No second implementation — reuse as-is with the
   `prominent` variant. Backend: NONE (endpoints exist).
2. **Quick-start recipe cards.** Horizontal row of GlassCards, one per LIVE
   recipe in `lib/recipes.ts` (gaming / long video / auto-edit / captions /
   reframe) + honest disabled "soon" cards for the two COMING ones. Click =
   apply that recipe's knobs to the Create panel above (the preset mechanism
   already exists in NewJobForm) + focus it. Pure frontend; source of truth
   stays `recipes.ts` (no duplicated recipe lists).
3. **Needs you.** The EXISTING attention grouping (awaiting_qc + failed) from
   JobsPage — moved wholesale, same component logic, same RUN/RE-RUN actions.
4. **Recent projects.** 3–4 most-recent job cards (title, thumb strip via
   existing `ClipThumbs`, state badge, relative time) + "View all projects →"
   to `#/projects`. Data: existing `/api/ui/jobs` envelope (already ships
   thumbs + rendered_count); client-side sort by created.
5. **Recent clips.** Horizontal strip of the newest rendered clips across jobs
   (thumb + title + duration + score badge where honest) → click opens the
   clip editor. Data gap: `/api/ui/jobs` thumbs are per-job (≤5 rendered);
   a cross-job recent-clips list needs either a small envelope addition or a
   tiny read-only endpoint (see D2 lane — flagged as the only backend touch
   on Home; justification: no existing endpoint answers "newest rendered
   clips across jobs").
6. **Workspace stats (optional, last).** Jobs/clips/awaiting-review counts —
   computable client-side from `/api/ui/jobs` if the envelope carries the
   fields; otherwise omitted rather than faked (zero-is-valid rule).

Responsive: single explicit-col grid; create panel full-width; card rows
horizontal-scroll on phone (the S2d containment lesson). Empty states: honest
("No projects yet — drop a link above"), never fabricated. Loading/error:
existing dock + toast patterns.

---

## Deliverable 4 — My Projects & Asset Library plans

### 4.1 My Projects (`#/projects`)

- **Project = job. Verified 1:1.** No new table, no migration, no duplicate
  records — the jobs list IS the project list; this lane is an IA move +
  view-layer upgrade.
- Views: grid (default; project cards = title, source thumb or first clip
  thumb, clip counts by status, state badge, created date, client/niche chips)
  and list (today's rows). Toggle persisted in localStorage (same pattern as
  sidebar/theme).
- Search: client-side over title/client/niche (corpus is tiny — dozens of
  jobs; server search would be over-engineering; revisit at >500 jobs).
- Filter: state chips (all / needs you / in flight / done / failed) — the
  existing attention groups become filters. Sort: newest / oldest / most
  clips.
- Card actions preserved: open detail, open studio, RUN/RE-RUN, delete
  (animated → dock inbox, R-a pattern). "Reopen a previous project" = the
  existing job-detail/studio deep links.
- Backend: only if the jobs envelope lacks a field the cards need (verify in
  lane; `created_at`, `client`, `niche`, `rendered_count`, `thumbs`, state are
  believed present — `_decorate_job` + the R1 envelope; flagged as a lane-time
  verification, not an assumption).

### 4.2 Asset Library (`#/assets`)

- **Storage reality (verified):** everything persists under the data root —
  sources (`sources/*.mp4` originals), proxies (`jobs/<id>/proxy.mp4`),
  rendered clips (`jobs/<id>/clips/<cid>/final.mp4` + `thumbnail.jpg` +
  `captions.ass`), posting exports (`exports/<jid>/<cid>/final.mp4`). Deletion
  only via explicit delete-job/delete-clip (which removes artifacts + outbox
  guards). So an asset index is REAL, not speculative.
- **Asset types (honest list):** source videos · proxies · rendered clips ·
  clip thumbnails · caption files (listed, not previewed). Exports are
  duplicates of finals — listed under the clip, not as separate assets
  (avoids double-counting).
- **Backend (the one genuinely new endpoint):** read-only
  `GET /api/ui/assets?type=&q=&sort=` built from the EXISTING db readers
  (jobs + clips tables) + filesystem stat for existence/thumbnail — no new
  tables, no scanning of arbitrary paths (path discipline stays inside the
  existing `safe_join`/`_media` helpers). 422/empty = honest empty state.
- **Frontend:** GlassCard grid, type filter chips + search (title/client/
  clip title), previews via existing `<video>`/thumb patterns + `VideoPreview`
  for click-through, download anchors reuse the G7 `?download=1` pattern,
  "used in" link back to job/clip. Reuse in new jobs: NOT proposed (re-submit
  = re-ingest; a "use this source again" action would need a backend concept —
  flagged as a future decision, not built).
- **Risk:** index endpoint must degrade honestly when artifacts are missing
  (db row but file gone → "missing" badge, never a broken player).

### 4.3 Brand Kit — future only (no lane)

Existing reusable surfaces (verified): `StylePreset` (m9_models) + the style
preset file layer (assets/styles, 8 presets after S5a with assay refs),
`/api/fonts` inventory (13 SIL-OFL), the 20-knob caption/layout override
stack, FormatPreset identities (tiktok/square/landscape/4:5), job-level
gate/ASR overrides. A real Brand Kit (brand colors, logo assets, reusable
subtitle presets bound to a brand) would need: a new model + migration,
brand-scoped preset resolution in the render stack, and UI — that is a
milestone-scale card of its own, gated on user GO. Recorded here so the
decision is deliberate, not accidental.

### 4.4 Utilities parity check (card §4E)

Verified absent: calendar, content analytics, social-account records, public
API, global settings page. No nav items added for any of them (card rule).

---

## Deliverable 5 — Loop-coding roadmap

**Finding first (card §5 rule — do not assume by name):** there is NO
loop-coding feature in ClipperQC. The workflow that exists is the **agent
session loop** (ritual template + driver + plan ledger + cards). Roadmap for
making IT more cohesive, in the three tiers the card asks for:

### Tier 1 — improvements on existing infrastructure (no backend changes)
1. **DONE today:** driver LOOP-DONE false-positive fix (exact-line grep).
2. **Version the loop tooling into the repo** (lane D5): move the driver +
   prompt template under `scripts/loop/` (or `docs/spec/loop/`) so a fresh
   clone can run the loop; document in OPS-RUNBOOK; the out-of-repo copy
   becomes a thin launcher. Removes the "undiscoverable infra" defect.
3. **Loop hygiene pins:** a tiny test that the loop-plan ledger format and
   the plan-file checkbox grammar stay parseable (guards the living-doc rule
   mechanically).

### Tier 2 — improvements requiring backend changes (justified, minimal)
4. **Recent-clips-across-jobs envelope field** (Home §3.5) — the only
   backend touch the dashboard plan needs; small, read-only, same helpers.
5. **Assets index endpoint** (Deliverable 4.2) — read-only, db-backed.
   (Both are product-backend, not loop-backend — listed here because the
   card asked for tiered honesty about what needs backend work.)

### Tier 3 — larger architectural opportunities (NOT proposed for now)
6. A dashboard surface for the loop itself (session log viewer, ledger page)
   — REJECTED for now: it would put dev-process tooling in a product UI for a
   single-operator box; the STATUS.md + ledger + AGENTS.md trail is enough.
7. Parallel lanes / multi-repo loops — REJECTED: repo-level git conflicts
   make parallel sessions unsafe without worktrees; one-lane-at-a-time is a
   feature, not a bug.
8. Cost/budget tracking per lane — deferred; strata is local (cost 0), and
   the ledger already records outcomes.

**Most valuable next iteration of the loop workflow (answer to card Q6):**
Tier-1 item 2 — vendoring the loop into the repo + the hygiene pins — because
it is the difference between "a script in someone's home directory" and "a
documented, versioned, reviewable part of the project", and it directly
serves the user's stated process (plan cards → loop executes → user verifies).

---

## Deliverable 6 — Implementation roadmap (lanes, for `/next-lane`)

Ordering rationale: finish the ALREADY-APPROVED studio queue first (B5–B8,
C1–C4 — they are merged-adjacent, dependency-ordered, and B8/S7 consolidation
touches the same pages the dashboard lanes would), THEN the dashboard phases
(D-lanes) which are independent of the pipeline. If the user prefers dashboard
first, D0–D3 can run before B5 — they touch disjoint files (only StudioPage
is shared, and D-lanes don't modify it). Each lane: one session, red-green,
review, docs sync, standing merge GO.

### Phase B/C — finish the approved queue (unchanged from loop-plan)
- **B5 S5b** caption studio UI → **B6 S6a** ClipAnything eval (NO-GO valid) →
  **B7 S6b** discovery (only if B6 builds) → **B8 S7** consolidation +
  export/publish (wires only; R3-editor retirement stays behind user GO) →
  **C1 P5c** multi-job dashboard rows → **C2 P5d** GPU occupancy →
  **C3 social O1** post-to-all → **C4 social O2** outbox design pass.

### Phase D — dashboard evolution (NEW, pending plan approval)
- **D0 — Sidebar IA + navigation refresh.** Objective: grouped, labeled
  sidebar per Reference C. Behavior: section headings (Create: Home/Projects/
  Assets · Post: Outbox · System(admin): GPUs/Users), workspace header chip
  (logo + "ClipperQC" + signed-in user/role from `/api/ui/me` — nothing
  fabricated: no team count, no plan tier), existing collapse/theme controls
  kept, glass paradigm untouched. FE only (`Sidebar.tsx`, `App.tsx` routes).
  Risks: nav rename breaks deep links — keep `#/` working as Home and
  redirect-free (hash router has no redirects; old `#/` jobs content moves to
  `#/projects`, links re-aimed in-lane). Acceptance: CDP nav probes, 390px
  rail unchanged, ban-guard, pins for nav grammar.
- **D1 — My Projects page.** Objective: dedicated project management over
  EXISTING job data (grid/list, search, state filter, sort; card actions
  preserved). FE: new `ProjectsPage.tsx` reusing the JobsPage card/thumb
  components (extract shared `JobCard` if clean); JobsPage's list sections
  move here. BE: none expected (envelope field verification in-lane).
  Acceptance: every current jobs-list capability still reachable; CDP; pins.
- **D2 — Home page.** Objective: the Opus-shaped landing (Deliverable 3
  sections 1–6). FE: new `HomePage.tsx` composing NewJobForm (prominent) +
  recipe quick-start cards (from `recipes.ts`) + Needs-you + recent projects
  + recent clips + stats. BE: ONLY IF verified missing — the recent-clips
  envelope/endpoint (Tier-2 item 4); justification recorded in-lane.
  Acceptance: intake end-to-end through the O0 mirrors (CDP), recipe cards
  drive the Create panel, honest empty states.
- **D3 — Asset Library.** Objective: `#/assets` per Deliverable 4.2.
  BE: read-only `/api/ui/assets` (db readers + stat, safe paths, honest
  missing-file badges). FE: grid + filters + previews + G7 download anchors.
  Acceptance: every asset type listed matches disk truth (CDP + a disk-vs-API
  parity pin), 390px, ban-guard.
- **D5 — Loop tooling vendoring + README accuracy.** Objective: Tier-1 items
  2–3 + fix the README's false "Jinja fallback remains" claim + refresh the
  status table. FE: none. BE: none. Files: `scripts/loop/`, OPS-RUNBOOK,
  README, one hygiene test. Acceptance: fresh-clone dry run of the launcher
  documented; README claims re-verified against code.
- **D4 — Brand Kit: NO LANE** (roadmap record only, Deliverable 4.3).

### Dependencies / risks summary
- D0 before D1/D2 (nav grammar first). D1 before D2 (Home's "recent projects"
  reuses the Projects card components). D3 independent. D5 independent.
- Biggest risk across Phase D: **nav churn breaking deep links** — mitigated
  by keeping `#/` valid and re-aiming every internal link in-lane (button-
  integrity discipline).
- Everything stays behind the existing auth/CSRF/hardening stack; no new
  processing logic anywhere (card §7 constraints honored — the only backend
  additions are two read-only endpoints, both justified above).

---

## Deliverable 7 — Final recommendations (explicit answers)

1. **Next iteration of ClipperQC:** the same React/glass SPA reorganized from
   "a jobs list" into a workspace — Home (create + attention + recent), My
   Projects (the job list as project management), Asset Library (a real index
   of persisted media) — with the studio (already shipped through S5a) as the
   deep destination. No new design system; no pipeline changes.
2. **Homepage:** Create panel (existing recipe-aware intake) → quick-start
   recipe cards → Needs-you → recent projects → recent clips → optional
   stats. Nothing fabricated; every section backed by an existing or
   one-justified-addition endpoint.
3. **Sidebar:** keep the collapsible glass rail; add section headings +
   workspace identity chip; nav = Home / Projects / Assets / Outbox (+ admin
   GPUs/Users). No fake Opus items (no team count, plan tier, calendar,
   analytics, API access).
4. **My Projects:** the jobs list, re-presented (grid/list, search, filters,
   sort) over the existing job model — a job IS a project; zero new tables.
5. **Asset Library:** an honest index of what is actually on disk (sources,
   proxies, rendered clips, thumbnails, caption files) via one read-only
   endpoint; exports listed under clips, not duplicated.
6. **Highest-value loop-coding improvement:** vendor the loop tooling into
   the repo + ledger-format hygiene pins (Tier-1). There is no product loop
   feature; the session loop IS the workflow, and making it versioned and
   documented is the upgrade.
7. **Implement first:** D0 (sidebar/nav) — smallest, unblocks D1/D2, zero
   backend. But per the ordering above, the approved B5–B8/C queue can run
   first if preferred; both orders are safe (disjoint files).
8. **Must not be disturbed:** the pipeline + adapters + locks/queue (M1–M12),
   the O0/O1/O2 intake contracts, the mutation mirrors + apply_* halves,
   authsec/CSRF/hardening, the studio player discipline (key=job-only, proxy
   via /media), the ban-guard + glass token system, the one-lane-at-a-time
   loop discipline, and the two-step LIVE posting confirm.

---

## D0 lane status (2026-12-12, loop session 9, branch `dashboard-evolution-d0`)

### Decisions recorded BEFORE code (dated 2026-12-12)

- **D-D0-1 — full nav grammar now, interim route mapping honest.** The complete
  section grammar ships in this lane (Create: Home / My Projects / Asset Library
  · Post: Outbox · System (admin): GPUs / Users), but every nav item must point
  at a route with REAL content at lane time. Mapping: `#/` keeps rendering the
  existing jobs page UNCHANGED, redirect-free (deep links stay valid; D2 reworks
  this route into the real Home); NEW `#/projects` renders the SAME jobs-list
  page (the card's "jobs content moves to #/projects" is satisfied at route
  level; D1 upgrades this route to the project view layer); NEW `#/assets`
  renders an honest under-construction state (D3 builds the real index — the
  studio "honest COMING-LATER stub" precedent, S2). The temporary Home/Projects
  content duplication is ACCEPTED and disappears when D1/D2 land.
- **D-D0-2 — workspace identity chip on real data only.** The brand row gains
  the signed-in username + role from the EXISTING `/api/ui/me` fetch the sidebar
  already makes for admin gating (uimutate.py ships `username`/`role`/`admin`).
  Nothing fabricated: no team count, no plan tier, no fake avatar. Fetch failure
  → brand-only chip (honest, never a placeholder name). Collapsed rail → icon
  only (unchanged `w-16`).
- **D-D0-3 — section headings are expanded-state-only.** Headings (Create / Post /
  System) use the established micro-label vocabulary (uppercase, `0.6875rem`,
  `tracking-wide`, `text-ink-soft`) and hide in the collapsed/icon-rail state
  exactly like nav labels — the 390px + collapsed rail is unchanged (acceptance
  rule). The System section renders ONLY for admins (same cosmetic gating as the
  GPU/User items; server re-checks unchanged).
- **D-D0-4 — back-link re-aim in-lane.** JobDetailPage's back link and
  ClipEditorPage's error-state "back to jobs" now point at `#/projects` labeled
  "projects" (the jobs list lives under My Projects from this lane on).
  `#/` stays valid for old bookmarks — no redirect machinery exists in the hash
  router and none is added.
- **Fence:** NO fake Opus nav items — no Calendar / Analytics / Social-accounts /
  API-access / global-Settings entries anywhere in the sidebar (card §4E rule);
  a source-level pin fails the suite on any of those tokens in `Sidebar.tsx`.

### Lane outcome — SHIPPED 2026-12-12 (session 9, branch `dashboard-evolution-d0`)

Commits: `0f3cb44` spec-first (D-D0-1…4 above) → `4dbe4d3` feat (Sidebar.tsx
section grammar + identity chip + `data-role="sidebar-nav"`; App.tsx routes
`#/projects` + `#/assets` + `AssetLibraryStub`; back-link re-aims in
JobDetailPage/ClipEditorPage; rebuilt dist). 9 red-first pins
`tests/test_dashboard_d0_2026_12_12.py` (grammar + hrefs + labels, route
presence, fake-items fence, identity-chip-on-real-data + fabrication fence,
back-link re-aims, committed-dist freshness). Suite **1935 passed / 1 skipped**,
ruff + ban-guard + tsc + build clean. **CDP 20/20** on a throwaway server
(:8547, auth off — `me` = empty username + admin true): six nav items with the
D0 hrefs/labels, headings Create/Post/System visible expanded, brand rendered
(chip honest brand-only on empty username), `#/projects` renders the jobs page
with `aria-current`, `#/` still valid, `#/assets` stub copy + link, collapse
→ 80px rail + zero visible headings + persisted, 390px no overflow on four
routes, console clean. Review: **0 hard / 3 judgements** — (1) the temporary
Home/Projects content duplication is accepted per D-D0-1 (ends when D1/D2
land); (2) the `#/assets` under-construction stub ships ahead of D3 per the S2
StageStub precedent; (3) back-link re-aim covered the only two `href="#/"`
links in the SPA (JobsPage itself + the dock intentionally untouched). Prod
viewing needs `clipwebrestart` (user-managed).

---

## D1 lane (2026-12-12, loop session 10, branch `dashboard-evolution-d1`)

### Decisions recorded BEFORE code (dated 2026-12-12)

- **D-D1-1 — route split: `#/projects` upgrades to ProjectsPage; `#/` stays
  JobsPage until D2.** The D0 temporary duplication (both routes rendering the
  same jobs list) ends HERE on the projects side: `#/projects` now renders the
  new project view layer; `#/` keeps the existing JobsPage (intake + attention
  groups) UNCHANGED so deep links and old bookmarks stay valid (D-D0-4
  discipline — the hash router has no redirects and none is added). D2 reworks
  `#/` into the real Home (Deliverable 3), at which point the duplication is
  fully gone and JobsPage's sections are absorbed/retired in that lane.
- **D-D1-2 — one sanctioned additive envelope field: `client`.** Lane-time
  envelope verification (card §4.1 made this explicit, not an assumption):
  `GET /api/ui/jobs` ships `job_id/source_path/niche/state/mode/format/
  created_at/updated_at/clip_count/rendered_count/thumbs/runq` — **`client` is
  MISSING** while the jobs table HAS the column. The card's grid needs client
  chips + search over title/client/niche, so `client` joins the SAME single-pass
  SELECT (zero new queries, zero new endpoints, S7/C1/C2 additive-field
  precedent; optional in the TS type so a stale server degrades to no-chip).
  **NO per-status clip-count map:** the envelope's `clip_count` +
  `rendered_count` are the status-adjacent counts it already ships; the card
  renders "N clips · M rendered". A per-status breakdown would be a second
  additive field — not built unless the user asks.
- **D-D1-3 — ONE behavior copy: JobRow/ClipThumbs/job-actions extracted from
  JobsPage into a shared module** (`components/JobRow.tsx`): the row, the
  thumbnail strip, and the RUN/RE-RUN/delete action logic (C1/P5c runq
  derivation, R-a delete animation → dock inbox, mirror endpoints) move
  wholesale; JobsPage and ProjectsPage both consume them. The list view =
  today's rows (JobRow); the grid view = a new ProjectCard (thumb strip when
  present, clip-count tile otherwise). Grid is the DEFAULT; the toggle
  persists in localStorage (`clipper.ui.projectsview` — the sidebar/theme
  pattern). Polling discipline unchanged: 2.5 s ONLY while `dbBusy ||
  runq.busy`; the runq summary line stays quiet-when-idle (M12-5).
- **D-D1-4 — search/filter/sort are CLIENT-SIDE only** (corpus is dozens of
  jobs; server search = over-engineering, revisit >500 jobs). Search =
  case-insensitive substring over title (prettyTitle-derived, same derivation
  as the rows) / client / niche. Filter chips: **all / needs you /
  in flight / done / failed** — "needs you" = the groupJobs attention set
  (`awaiting_qc` + `failed`); an UNKNOWN state stays visible under "all" and
  only (the Other-group rule: no state can make a project invisible). Sort:
  newest / oldest / most clips (clip_count desc, tie newest). Composes with
  the server order. Empty states honest: zero projects → "no projects yet" +
  link to the `#/` intake; filter misses → "no projects match" + clear
  affordance. NO NewJobForm on Projects — intake is Home's job (D2); the form
  lives at `#/` until then.
- **D-D1-5 — card actions are parity + the one named addition.** Grid cards
  carry exactly the row actions: open detail (title/thumb link), RUN (queued,
  not already enqueued), RE-RUN (failed), delete (confirm → R-a animation →
  dock inbox), plus **open studio** (the card §4.1 names it as a preserved
  card action; the jobs LIST never had it — it lived on job detail — so the
  grid card gets a small secondary studio link; `#/job/<id>` stays the primary
  destination). No other new affordances (no fabricated buttons).

### Lane outcome — SHIPPED 2026-12-12 (session 10, branch `dashboard-evolution-d1`)

Commits: `b89a7f0` spec-first (D-D1-1…5 above) → `6fce70a` feat (`client`
joins the single-pass SELECT in uispa + optional `client?` on `UiJob`; NEW
`components/JobRow.tsx` = JobRow + ClipThumbs + JobActions +
`useJobActions`/`runActionState` + RunqSummary extracted wholesale from
JobsPage; NEW `pages/ProjectsPage.tsx` grid/list + search/filter/sort +
honest empty/miss states; JobsPage rewritten to consume the shared module;
App.tsx routes `#/projects` → ProjectsPage; rebuilt dist) → `c20938a` test
re-aims (R0 envelope pin flips to `assert "client" in job` — supersedes the
R-d-era "no client identity" assertion per D-D1-2; the R-d FORM decision is
untouched; P5c run-state pin + two S2d source pins follow the extraction to
`components/JobRow.tsx` — re-aimed, not deleted) → `af5bdda` follow-up
(`data-role="project-card"` fence on grid cards + rebuilt dist). 12 red-first
pins `tests/test_dashboard_d1_2026_12_12.py`. Suite **1947 passed / 1
skipped**, ruff + ban-guard + tsc + build clean. **CDP 24/24** on a seeded
throwaway server (:8561, auth off — six projects across states/clients with
real ffmpeg media): `client` on the envelope, grid default + 6 cards, sidebar
`aria-current`, real thumb imgs + "2 rendered / 3 clips" truth, studio link,
RUN/RE-RUN per state, filter chips (needs-you → A+C · failed → C · all → 6
incl. the unknown-state project — never invisible), search over client AND
niche, honest miss state + clear, sorts (most clips / oldest), list view +
localStorage persistence across reload, delete → animation → mirror → toast,
`#/` still the unchanged JobsPage, 390px grid + list no overflow, console
clean. Review: **0 hard / 2 judgements** — (1) the grid `data-role` fence
landed as a post-feature follow-up commit (CDP convention, no behavior
change); (2) CDP seed had to write `clip_plans.json` because `_clip_rail`'s
thumb truth is the artifact, not DB rows — pre-existing behavior, seed-side
lesson only. Harness lessons (7th/8th recurrence territory): CDP probes must
run on FRESH seed + FRESH browser profile (localStorage view prefs and
deleted rows survive re-seeds otherwise); probe text against the component's
REAL contract (`a.truncate` title anchor, rendered-count copy) not assumed
markup. Prod viewing needs `clipwebrestart` (user-managed).

**NEXT lane: D2 — Home page** (recipe quick-start cards over the O0/O1 intake
mirrors + recent projects/clips; `#/` reworked from JobsPage into the real
Home — D-D1-1's promised absorption point).

---

## D2 lane (2026-12-12, loop session 11, branch `dashboard-evolution-d2`)

### Decisions recorded BEFORE code (dated 2026-12-12)

- **D-D2-1 — `#/` is reworked into the real Home; JobsPage is RETIRED.**
  D-D1-1's promised absorption point: the new `pages/HomePage.tsx` absorbs
  the TWO JobsPage sections that belong on a landing (Deliverable 3 §1/§3):
  the Create panel (the EXISTING `NewJobForm` reused as-is — no second
  intake implementation) and the Needs-you attention grouping (via the
  SHARED `components/JobRow.tsx` module — one behavior copy). The remaining
  JobsPage groups (In flight / Done / Other) are NOT duplicated on Home —
  they live behind the `#/projects` filter chips (D1), which is where
  project management belongs. `pages/JobsPage.tsx` is DELETED; the pins
  that read it (D0 root-route, D1 shared-module, P5c run-state, T3
  ambient-scope) are RE-AIMED at HomePage — re-aimed, not deleted
  (behavior keeps a pin). Unknown hash routes fall through to Home.
- **D-D2-2 — recent clips = the ONE sanctioned additive envelope field
  `recent_clips` on the EXISTING `GET /api/ui/jobs`.** Lane-time
  verification: NO existing endpoint answers "newest rendered clips across
  jobs" (the jobs envelope's thumbs are per-job, ≤5) — the card flagged
  this as the only backend touch on Home, and the envelope-addition form
  wins over a new endpoint by the S7/C1/C2/D-D1-2 precedent (zero new
  endpoint families). Computed INSIDE the existing single pass — the
  per-job `_clip_rail` is ALREADY read there for the thumb strips, so the
  accumulation costs zero extra artifact I/O. Cap 8; order = job recency
  (`created_at DESC`, the SELECT's order) then plan order within a job.
  Entry fields are REAL data only: `clip_id`, `job_id`, `title`
  (plan.title), `weighted_score` (the real M5 score), `mode` (job mode —
  the client gates the score badge EXACTLY like the S3 gallery: quick
  clips carry 0.0 by construction, never dressed up), `duration_s`
  (render.json truth — null until rendered; the client falls back to the
  cut window with honest labeling, the S3 precedent), `start`/`end`
  (the window for that fallback), `thumbnail_url`. Stale server → field
  absent → the section omits itself (zero-is-valid; optional in the TS
  type). Rendered clips ONLY (`render.json` + final file exist — the
  same `_clip_rail` rendered verdict as every other surface).
- **D-D2-3 — quick-start recipe cards read `lib/recipes.ts` (no
  duplicated recipe list — the O1 source-of-truth rule).** One card per
  LIVE non-custom recipe (the five: gaming / long video / auto-edit /
  captions / reframe) + the two COMING ones as honest DISABLED cards with
  a soon badge and zero knobs (the D2 honesty rule carried from O1).
  "Custom knobs" is the neutral default, NOT a card. Click = apply that
  recipe's knobs to the Create panel via a new `recipeRequest` prop on
  `NewJobForm` (a nonce re-trigger — the existing `applyRecipe` preset
  mechanism is the ONLY applier; the card never writes knobs itself) +
  scroll/focus the Create panel. Card row = horizontal-scroll strip with
  S2d containment on phones.
- **D-D2-4 — Needs-you moves wholesale; recent projects are compact
  read-only cards.** The attention group (awaiting_qc + failed) renders
  through the SHARED `JobRow` + `useJobActions` (RUN/RE-RUN/delete —
  never a second copy of action behavior); the section OMITS itself when
  nothing needs attention (quiet-when-idle, M12-5 discipline — the page
  is not empty because the Create panel leads). Recent projects = up to
  4 newest job cards built from the SHARED primitives (`ClipThumbs`,
  `StateBadge`, `ago`) — title/thumb/state/relative time + clip counts,
  linking to the job detail and `#/projects` ("View all projects →");
  NO action duplication (the action surface lives on `#/projects` and in
  the Needs-you rows). Recent clips = horizontal strip over
  `recent_clips` (D-D2-2): thumb + title + duration chip + honest score
  badge, click opens the R3 clip editor (`#/clip/<id>`).
- **D-D2-5 — workspace stats are computed CLIENT-SIDE from existing
  envelope fields** (Deliverable 3 §6: projects count, total clips, 
  awaiting-review count — all derivable from `jobs[]`; nothing fabricated,
  no second additive field). Rendered only once jobs loaded (honest
  zeros allowed — zero-is-valid); omitted on load failure. Score-tone
  vocabulary stays ONE copy: `scoreTone` MOVES from JobDetailPage.tsx to
  `components/bits.tsx` (the shared state-vocabulary module) so the Home
  strip and the registry pill/gallery badge can never disagree.

### Lane outcome — SHIPPED 2026-12-12 (session 11, branch `dashboard-evolution-d2`)

All five decisions shipped as recorded. `pages/HomePage.tsx` (360 lines,
`data-role="home-page"`): Create panel (NewJobForm `prominent` reused) ·
Quick start (7 cards over the ONE recipe list, 2 disabled soon; click →
nonce `recipeRequest` → the form's single applier + scroll/focus) ·
Needs-you (shared JobRow, quiet-when-idle) · Recent projects (≤4 newest,
shared primitives, read-only, View-all) · Recent clips (strip over
`recent_clips`; ScoreChip gated `mode==="smart" && score>0`; DurationChip
labeled; opens `#/clip/<id>`) · Workspace stats (client-side, shown once
loaded). `scoreTone` moved to `components/bits.tsx` (JobDetailPage
imports it — thresholds one copy). `pages/JobsPage.tsx` DELETED; App
fallback → HomePage; D0/D1/P5c/T3/S2d pins re-aimed. Backend:
`RECENT_CLIPS_CAP = 8` + accumulation inside the existing single pass
(uispa.py).

**Evidence**: 11 red-first pins (`tests/test_dashboard_d2_2026_12_12.py`),
suite **1958 passed / 1 skipped**, ruff + ban-guard + tsc + build clean,
**CDP 15/15** on a fresh-seeded throwaway server (:8563, /tmp/d2data,
5 jobs / 7 rendered clips / quick+smart mix — envelope order+mode · home
boots · create pill leads · 7 cards/2 disabled · gaming → select+niche+
focus · autoedit → quick aria-pressed · needs-you pair w/ re-run · cap-4
newest (Echo in, Alpha out) · 7-clip strip / exactly 4 smart badges ·
editor links + honest duration chip · stats 5/9/1 · O0 mirror
`{ok,task}` from the browser + task visible · 390px no overflow · console
clean). Review: **0 hard**; standards judgements — (1) dead
eslint-disable comment (no eslint in repo) FIXED `c75252c`; (2)
DurationChip's unrendered fallback unreachable against today's backend
(rendered-only entries) — kept per D-D2-2's explicit honest-fallback
requirement + stale-data defense; (3) ScoreChip gate shape differs from
ScorePill's (server `mode` vs the registry's quick bool) while the TONE
vocabulary is shared — accepted (data shapes differ; thresholds one copy).
Spec: 0 missing; 1 flagged addition — RunqSummary carried to Home (not in
Deliverable 3's list; inherited from the page it replaces — C1/P5c
discipline, removing it would have been a silent regression).
Harness lessons (3 new): placeholder text is NOT innerText (probe the
attribute); the seed needs DB `clips` rows or clip counts read 0 (the
plans artifact alone feeds the rail, not the count); recency = newest
FIRST so the cap drops the OLDEST job (probe direction).

**Prod viewing needs `clipwebrestart` (user-managed)** — nothing of D2 is
visible until then. NEXT lane: D3 Asset Library.

---

## Uncertainties / verification notes (honest list)

- Screenshot layouts were taken from the card's text descriptions only (no
  image interpretation available/used).
- `/api/ui/jobs` envelope field completeness (created_at/client/niche per row)
  — **VERIFIED at D1 lane time**: created_at/niche shipped; **`client` was
  MISSING** (jobs table has the column) → added per D-D1-2 (the one sanctioned
  additive field).
- The task card's "loop coding feature" was interpreted as the agent session
  loop (the only loop that exists); if the user meant something else, this
  section needs a rewrite — flagged, not assumed.
- No production restart has happened since before the overnight loop — prod
  is still pre-O1; every Phase D acceptance needs `clipwebrestart` (user).

---

## D3 lane (2026-12-12, loop session 12, branch `dashboard-evolution-d3`)

### Decisions recorded BEFORE code (dated 2026-12-12)

- **D-D3-1 — the ONE new endpoint: read-only `GET /api/ui/assets`** in
  `uispa.py` (the read-only SPA index family next to `/api/ui/jobs` +
  `/api/ui/tasks` — no new module, no mutation family). Query contract per
  Deliverable 4.2: `type` ∈ {all, source, proxy, clip, thumbnail, caption}
  (default all), `q` (case-insensitive substring over title/client/clip_id/
  job_id), `sort` ∈ {recent, oldest, largest} (default recent). Unknown
  `type`/`sort` → **422 `{"error": …}`** (the JSON-only posture of the
  `/api/ui` family — returned directly from the route, no dispatcher
  needed for a GET). Empty index → `{"schema_version": 1, "assets": []}`
  (honest empty; the chip counts are computed client-side from the list —
  nothing fabricated server-side beyond the rows). No new tables, no
  writes, no scanning of arbitrary paths: the index is built ONLY from the
  `jobs` + `clips` DB tables (one pass) + per-job `clip_plans.json` title
  reads + `stat` on paths those rows record.
- **D-D3-2 — asset rows and DISK TRUTH (the card's honest list, exactly):**
  - `source` — one per job row. `exists` = `isfile(source_path)`; `url`
    is computed ONLY when the recorded path resolves UNDER the data root
    (relativized → `/media/<rel>`, served by the EXISTING safe_join route).
    A source recorded outside the root (e.g. a test path) → `url: null`
    (path discipline: `/media` never serves outside the root; the row is
    still listed honestly with its absolute path in `title`/`path`).
  - `proxy` — per job, ONLY when `jobs/<jid>/proxy.mp4` exists (disk
    truth; a job without a proxy on disk lists no proxy row).
  - `clip` — per clip row when `final.mp4` EXISTS, or when the clips-table
    status is rendered/approved but the file is GONE (`exists: false` →
    the card's "missing" badge — db row but file gone must degrade
    honestly, never a broken player). Clips that were never rendered
    (no file + pending_qc) emit NO clip row — the library indexes what
    exists, not intentions.
  - `thumbnail` / `caption` — only when `thumbnail.jpg` / `captions.ass`
    exist on disk. Captions are LISTED, NOT PREVIEWED (a `url` is shipped
    for the download anchor only; the FE renders a file row, never a
    player).
  - **Exports are NOT separate assets** (Deliverable 4.2): clip rows carry
    an additive `exported` bool (`exports/<jid>/<cid>/final.mp4` stat) —
    the duplicate is listed UNDER the clip, never double-counted.
  - Row shape: `{id, type, job_id, clip_id|null, title, client, url|null,
    exists, size_bytes|null, mtime|null, exported(clip rows only)}` —
    `mtime` ISO (stat), `size_bytes` (stat); missing rows carry nulls
    (zero-is-valid). `id` = `"<type>:<job_id>[:<clip_id>]"` (stable).
- **D-D3-3 — FE: `AssetLibraryPage` replaces the D0 stub at `#/assets`.**
  ONE fetch of the index; type filter chips WITH CLIENT-SIDE COUNTS +
  client-side search + sort (the D-D1-4 precedent — corpus is dozens of
  assets; the server-side `type`/`q`/`sort` params exist per Deliverable
  4.2's contract and are pinned, but the page filters the one fetch it
  already has). GlassCard grid with EXPLICIT column counts (S0 lesson);
  video assets preview via `<video preload="none">` (lazy, poster = the
  clip thumbnail where one exists), thumbnails via `<img loading="lazy">`
  (the ClipThumbs onError-hide pattern), captions as file rows.
  Missing → QuietBadge "missing". Download anchors reuse the G7
  `?download=1` pattern (server-derived filenames). "Used in" links:
  `#/job/<id>` for sources/proxies, `#/clip/<id>` for clip assets.
  `#/assets` stub (D-D0-1) is DELETED with this lane — the stub pin in
  the D0 test file is RE-AIMED at the real page (behavior keeps a pin).
  Re-use-in-new-jobs is NOT built (Deliverable 4.2: needs a backend
  concept — future decision, recorded there already).
- **D-D3-4 — acceptance (the card's list, made concrete):** a
  DISK-VS-API PARITY PIN (seed artifacts on disk → every existing
  artifact appears in the index with the right type/exists; a deleted
  file flips its row to `exists: false`, never disappears silently when
  the db row claims rendered); the outside-root source pin (`url: null`);
  the 422 pins (unknown type/sort); the empty-index pin; the exported
  flag pin; auth gate inherited (AuthMiddleware pins cover `/api/*`);
  dist-freshness pin; ban-guard on the built CSS; 390px no-overflow (CDP).

### Lane outcome — SHIPPED 2026-12-12 (session 12, branch `dashboard-evolution-d3`)

Off `main` @ `f3144ec`. Commits: `7a87cf4` spec-first (D-D3-1…4 recorded
BEFORE code) → `832defa` backend (`GET /api/ui/assets` in uispa.py:
`ASSET_TYPES`/`ASSET_SORTS` vocabulary + 422 on unknown values, disk-truth
collection over the jobs+clips tables + per-job plan titles + `stat`,
missing-file degradation for db-claimed renders, source `url` only under the
data root, exports as an additive `exported` flag, three stable sorts with
missing rows always last) → `c132bf0` frontend (`AssetLibraryPage` replaces
the D0 stub — chips-with-counts + search + sort client-side over ONE fetch
per D-D3-3, explicit-column GlassCard grid, lazy `preload="none"` video with
thumbnail poster, captions listed-never-previewed, G7 `?download=1`
anchors, missing → QuietBadge, used-in links; stub DELETED; `UiAsset`/
`AssetsEnvelope` in api.ts; rebuilt dist) → `59cfb85` **CDP-caught fix**:
the client `sortAssets` comparator was inverted — missing rows sorted FIRST
while the server puts them last (the two sorts must agree; FE now matches).

12 red-first pins `tests/test_dashboard_d3_2026_12_12.py` (disk-vs-API
parity · missing-file flip · outside-root source → `url: null` · missing
source row · type/q/sort filters · 422 pins · empty index · proxy-only-
when-exists · page source pins · route/stub-gone · api.ts types · dist
freshness). Suite **1970 passed / 1 skipped**, ruff + ban-guard + tsc +
build clean, **CDP 18/18** on a fresh-seeded throwaway server (:8571,
`/tmp/d3data`, 2 jobs / 3 rendered clips + 1 unrendered + 1 db-claimed
render with `final.mp4` deleted, auth off): envelope 12 assets + unrendered
byproducts absent + missing row · chips counts · grid · clip filter (2 video
+ 1 missing) · caption filter (3 file rows, zero players) · missing badge ·
exported mark once · download anchors · used-in links · search · sort
reorder · `preload=none` · 390px no-overflow · console clean.

Review: **0 hard / 3 judgements** — (a) `_clip_asset_row`'s 8-param list
(Data Clump) accepted: module-level extraction is what keeps ruff B023
green in the collect loop; (b) dual sort implementation (server params =
pinned API contract, page re-sorts client-side over one fetch) sanctioned
by D-D3-3 — drift risk noted, both now provably agree (CDP sort probe);
(c) `mtime` ISO strings carry server-local time without offset — fine for
display + single-host sort, revisit if assets ever sync across hosts.

Harness lessons: (1) the throwaway smoke server needed `CLIPPER_WEB_AUTH=0`
— the repo `config.yaml` sets `auth: true` and the env override beats the
yaml (M13 precedence), so a bare launch 401/redirects the whole CDP run;
(2) seed realism: unrendered clips must NOT carry thumbnail/caption
artifacts — the disk-truth contract correctly indexed the invented files
and broke the expected counts; (3) `pkill -f` patterns must not match the
launcher's own command line (it SIGTERMs the invoking shell — use the
`85[7]1` bracket trick or a separate call).

Ops note: a stale throwaway `clipper web` from a PRIOR session is still
running on :8493 — left untouched, flagged for cleanup (recurrence of the
session 4a/4b note). Prod viewing needs `clipwebrestart` (user-managed).