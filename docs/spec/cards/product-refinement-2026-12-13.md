# Product Refinement card (2026-12-13) — user-review feedback → lanes F1–F9

**Status: IN FLIGHT — F1 + F2 + F3 SHIPPED 2026-12-13 (sessions 14–16,
branches `product-refinement-f1` / `product-refinement-f2` /
`product-refinement-f3`); F4–F9 queued in
`docs/spec/loop-plan-2026-12-12.md` Phase F.**
Source: the user's first hands-on review of the post-loop UI (2026-12-13, prod
still pre-restart — reviewed against a local build). Every claim below was
verified against source on `main` @ `60dcb28` before this card was written.

## 0. Design principles this card binds (user, 2026-12-13, verbatim gist)

1. **Three surfaces, three distinct purposes — one data layer.** Home, My
   Projects, and Asset Library must NOT be three ways of displaying the same
   jobs database. Each owns a distinct job while reusing the underlying
   project/job/clip data:
   - **Home (`#/`)** = the *act-now* surface: intake (recipe pill + upload),
     quick-start recipes, and RECENT activity. It routes attention (counts,
     links) — it does not re-list jobs.
   - **My Projects (`#/projects`)** = the *management* surface: every job,
     states, clients, search/filter/sort, RUN/RE-RUN, delete. The only place
     a job LIST lives.
   - **Asset Library (`#/assets`)** = the *material* surface: reusable raw
     material (sources, proxies, rendered clips, thumbnails, captions) with
     disk-truth honesty. Jobs appear only as context (used-in links).
2. **The studio is the assembly place.** Opening a project opens the studio.
   Stages combine source + discovery + candidates + reframe + captions +
   export into one workspace.
3. **Assets enable reuse.** Common things (caption presets, fonts, layouts,
   sources) are reusable from the studio; the asset index is the inventory.
   (Deeper studio↔asset reuse is roadmap — §5.)
4. **Studio glass paradigm is the bar for EVERY page** (standing directive
   2026-12-12): GlassPanel/GlassCard/GlassTabs + S0 tokens, ban-guard clean,
   dark default. Pre-glass pages (Outbox, Users, GPU) get unified.
5. **Opus Clip is inspiration, never a copy.** ReframeAnything™ is
   proprietary; we build the equivalent CAPABILITIES on our own stack (YuNet
   face tracks, vision/energy adapters, layout engine, format presets) and
   say honestly what is shipped vs researched vs roadmap.

## 1. Verified current state (2026-12-13, `main` @ `60dcb28`)

- **Home "Needs you"** (`HomePage.tsx` §3): the OLD attention group absorbed
  wholesale via the shared JobRow — a second jobs list duplicating Projects'
  attention filter. User: remove; it follows old conventions and is outdated.
- **GPU process names** (`GpuPage.tsx` ~L302–330): rows render pid / user /
  `p.name` / MiB; the driver `name` from nvidia-smi is often a bare
  interpreter ("python3"), and the readable identity (cmdline) is HOVER-ONLY
  (`title=`). Backend already ships `user` + `cmdline` per process
  (`hostmon.py` L100–116, NUL-joined). User: the process name must be VISIBLE.
- **Outbox / Users / GPU pages**: R4-era styling (`bg-card` + `border-line`,
  zero `GlassPanel`/glass usage — grep-verified). Predate the glass
  unification; everything else (Home/Projects/Assets/Studio) is glass.
- **Candidates stage** (`StudioPage.tsx` STUBS): honest stub — "The candidate
  registry and scores live on the job page today" + a link out. The registry
  data ALREADY rides the `/api/ui/jobs/{id}` envelope (`data.registry` with
  `available` + `rows`, consumed by `JobDetailPage.tsx` L398–433) — zero new
  endpoints needed to render it in-studio.
- **Discover stage**: honest stub — "Prompt-driven clip discovery is not
  wired up yet". The design exists (`docs/spec/studio-discovery.md`, S6a
  investigation: decisions D-S6a-1…5, `discovery.json` contract draft,
  `DISCOVERY_SYSTEM`, frozen eval bar G1–G5) but EVAL+BUILD is user-gated
  (strata holds all 3 GPUs; 12 GB VRAM guard) — BLOCKED.md.
- **Project card nav** (`ProjectsPage.tsx` L303–332): primary click →
  `#/job/<id>` (detail/QC page); studio is a separate smaller link (L362).
  User: opening a project should open THE STUDIO automatically.
- **Reframe stage** (S4b shipped): aspect selector + tracking overlay +
  `TrackingBoundary`; commit path exists through the layout mirror
  (`uimutate.py` layout path, `_layout_from_data`). No manual crop
  drag/reposition, no batch layout updates yet.

## 2. Lanes (Phase F — in order; one lane per session)

### F1 — Home de-duplication + purpose pins  [`- [x]`] — SHIPPED 2026-12-13
- REMOVE the "Needs you" section from `HomePage.tsx` (the absorbed old
  attention group). Home keeps: intake panel + recipe quick-starts + recent
  projects/clips (recency IS Home's purpose) + a quiet attention ROUTE
  (e.g. a count chip linking to Projects' attention filter — routing, not a
  list).
- Record + pin the three-purpose contract (§0.1) in the card +
  `.agents/skills/clipper-ui/SKILL.md`; a drift pin asserting Home renders no
  full jobs list (source-level, the established fence pattern).
- Acceptance: suite green, pins red-first, CDP (Home without Needs-you,
  attention chip routes, 390px clean, console clean), docs sync.

**F1 lane outcome (session 14, 2026-12-13, branch `product-refinement-f1`):**
SHIPPED + merged under the standing GO. Shipped:
- `HomePage.tsx`: the Needs-you jobs list REMOVED (section, `JobRow` rows,
  `useJobActions` machinery — Home no longer owns any action surface);
  replaced by the quiet attention ROUTE — a header count chip
  (`data-role="attention-chip"`, honest pluralization, glass token family)
  linking `#/projects?filter=attention`; quiet-when-idle (no chip at zero).
  Recency purpose untouched (recent projects ≤4 + recent clips strip +
  stats unchanged).
- **Sanctioned implementation detail (flagged, card example requires it):**
  the deep link LANDS ON THE FILTERED VIEW — `App.tsx` routes the
  `#/projects?` query form to ProjectsPage; `ProjectsPage` seeds its filter
  from `?filter=<key>` validated against the FILTERS vocabulary (unknown
  key → "all", zero-is-valid — a bad param never hides projects);
  `Sidebar` keeps My Projects active on the query form. Zero new endpoints,
  zero backend changes.
- Contract recorded: §0.1 (this card, pre-existing) + a THREE-PURPOSE
  CONTRACT paragraph in `.agents/skills/clipper-ui/SKILL.md`; D2 pins
  RE-AIMED (shared-module pin now asserts ClipThumbs/RunqSummary; the
  Needs-you absorption noted as superseded), not deleted.
- Fence: `tests/test_refinement_f1_2026_12_13.py` — 7 pins (no job list in
  Home ever; purpose sections survive; chip routes; deep link seeds the
  filter; router+sidebar understand it; contract recorded in card AND skill;
  dist freshness). Red-first confirmed (6 red pre-implementation).
- Evidence: suite **1977 passed / 1 skipped**, ruff + ban-guard + tsc + build
  clean; **CDP 17/17** on a fresh-seeded throwaway server (:8581, `/tmp/f1data`,
  auth off — no Needs-you section/rows/actions · chip count 2 + href ·
  pluralization · chip click → ProjectsPage with Needs-you chip aria-pressed
  + only the 2 attention jobs + sidebar active · bogus key → all 3 ·
  quiet-when-idle after all-states-done · 390px home + deep-linked projects ·
  console clean).
- Review: 0 hard / 1 standards judgement (the `startsWith("#/projects?")`
  idiom lives in both App.tsx and Sidebar.tsx — accepted, hand-rolled-router
  minimalism) + 1 flagged spec addition (the deep-link machinery above).
- Harness notes: NewJobForm carries its own buttons — probe recipe cards by
  `data-role="recipe-card"` + absence of action words, not raw button count;
  this host has no `sqlite3` CLI (use python for seed mutations).
- Prod viewing needs `clipwebrestart` (user-managed) — F1 is invisible in
  prod until then, like everything since session 3r.

### F2 — Projects open the studio directly  [`- [x]`] — SHIPPED 2026-12-13
- Primary project-card click/title → `#/job/<id>/studio` (user directive).
- `JobDetailPage` (QC surface) stays reachable via an explicit secondary
  action on the card ("QC / job detail") — its retirement is a separate
  user-validation lane; do NOT delete it here.
- Re-aim the D1 pins that asserted `#/job/<id>` as the primary target
  (re-aim, never delete); CDP: card click lands on the studio, player node
  persists, QC link still works.

**F2 lane outcome (session 15, 2026-12-13, branch `product-refinement-f2`):**
SHIPPED + merged under the standing GO. Shipped:
- `ProjectCard` (grid): the primary anchors (media thumbs, clip-count tile,
  title) route through ONE named `primary` var → `#/job/<id>/studio`;
  the footer link becomes the EXPLICIT secondary `QC / job detail →`
  (→ `#/job/<id>`). The old separate "open studio →" link is ABSORBED into
  the primary (one destination, one copy) — pinned absent.
- `JobRow` (list view): same behavior — grid and list agree. Sanctioned
  judgement: the lane text says "project-card" but JobRow IS the Projects
  list view (used ONLY by ProjectsPage — Home imports ClipThumbs/
  RunqSummary, not the row), so parity here is the §0.2 principle, not
  scope creep. QC secondary sits OUTSIDE the primary anchor (review
  caught a nested-anchor first draft — invalid DOM, fixed before commit).
- Home `recent-project` cards re-aimed to the studio too — §0.2 binds the
  whole card ("Opening a project opens the studio"), and a recent-project
  card IS opening a project; Home stays routing/recency-only (the F1
  three-purpose contract is untouched — links, never a list).
- Retirement gate HONOURED: `JobDetailPage` + the `#/job/<id>` route are
  untouched and pinned present (`test_job_detail_surface_and_route_untouched`).
- Lane-time verification: NO D1 pin asserted `#/job/<id>` as the primary
  target (the D1 suite passes unchanged — nothing to re-aim; the card's
  re-aim clause was defensive).
- Fence: `tests/test_refinement_f2_2026_12_13.py` — 7 pins (primary vars +
  href counts, QC secondary, no duplicate studio link, JobRow parity, Home
  §0.2 aim, retirement gate, dist freshness). Red-first confirmed (6 red).
- Evidence: suite **1984 passed / 1 skipped**, ruff + ban-guard + tsc +
  build clean; **CDP 13/13** on a fresh-seeded throwaway server (:8591,
  `/tmp/f2data`, auth off — grid primaries → studio · QC secondary on every
  card · no duplicate studio link · Alpha card click lands on the studio
  route with a REAL player node that persists across a stage switch · QC
  link lands on the job-detail page · list-view parity · Home recent
  projects → studio · 390px no overflow · console clean).
- Review: 1 hard (nested `<a>` in JobRow — FIXED in-lane) / 1 judgement
  (the `primary`/`qc` const pair duplicated across the two components —
  trivial, pin-fenced, accepted) + 2 flagged spec additions recorded above
  (JobRow parity, Home §0.2 aim).
- Harness lessons: project cards sort NEWEST-FIRST — target the probe job
  by its title text, not position; `pkill -f` self-match trap recurred
  (the pkill pattern matched the invoking shell's own cmdline — kill by
  PID from `ps`).
- Prod viewing needs `clipwebrestart` (user-managed).

### F3 — Glass unification: Outbox + Users  [`- [x]` SHIPPED 2026-12-13, session 16]
- Restyle `PostsPage` + `UsersPage` onto the S0 primitives (GlassPanel/
  GlassCard/GlassTabs, tokens, concentric radius law) — behaviour IDENTICAL
  (polling cadence, retry/cancel delegates, admin gating, two-step LIVE
  confirm untouched — m10-7).
- Acceptance: ban-guard clean, pins for the glass structure (source-level),
  CDP both themes + 390px, zero behaviour drift (same requests, same states).

**Lane decisions (recorded BEFORE code, session 16, 2026-12-13):**
- **D-F3-1 — surface mapping.** The two big containers per page (the posts
  table, the users table + the add-user section, the admin-denied state) move
  from `rounded border border-line bg-card` to the S0 `GlassCard` primitive
  (glass-1 surface + sheen + concentric radius law).
  `GlassPanel`/`GlassTabs` do NOT apply — these pages have no workspace-level
  panel and no tabs (the card lists the vocabulary, the page picks what fits;
  ProjectsPage/AssetLibraryPage set the precedent of GlassCard-on-page-bg).
  Inline notices (lock-held, error, empty state) keep the small bordered
  treatment (D3 shipped exactly this on a glass page — notices are not
  surfaces).
- **D-F3-2 — button vocabulary = the established glass control string.**
  Both pages adopt the CaptionsStage / ExportStage / ReframeStage `btnCls`
  material + states verbatim: `glass-ctl … rounded-r1 border
  border-glass-edge bg-glass-2 glass-surface-strong …` (row density may stay
  compact) — interaction states live once in index.css `.glass-ctl`, never
  re-invented. (Extracting ONE shared export into bits.tsx would touch three
  other files — recorded as a candidate follow-up, NOT this lane.)
- **D-F3-3 — form controls.** Users add-form text inputs use the S0
  `PillInput` primitive (the intake pill IS the input primitive); the role
  selects (add-form + in-table RoleCell) take the glass-ctl treatment at
  their native density (`rounded-pill` for the form select per the NewJobForm
  precedent; compact `rounded-r1` inside the table row). No new CSS.
- **D-F3-4 — headline parity.** The page `<h1>`s move to the new-page
  convention `text-2xl font-medium tracking-tight` (Home/Projects/Assets/
  JobDetail all carry it since D1); the outbox counts line keeps its
  `data-role="outbox-counts"` and copy untouched. Page roots gain
  `data-role="posts-page"` / `data-role="users-page"` CDP hooks (D3 pattern).
- **D-F3-5 — behaviour-identical fence.** The lane changes ONLY markup:
  every request URL, the 5 s non-terminal poll gate, the `busy` gating, the
  TERMINAL set, the m10-5 retry copy, the admin-denied branch, and the
  two-step LIVE confirm (which lives on ClipPostingPage — NOT restyled here,
  out of F3 scope; recorded so the next session doesn't widen the lane by
  accident) are pinned unchanged by `tests/test_refinement_f3_2026_12_13.py`.
  The O2 pins (counts/external link/one-primary) must pass untouched.

**Lane outcome (2026-12-13, session 16, branch `product-refinement-f3`,
key commits `ec591cb` decisions → `e4c32e2` code):**
- Shipped per D-F3-1…5: both pages' containers on `GlassCard`; buttons on
  the established glass-ctl material (row density kept compact); add-form
  inputs are `PillInput`, role selects glass at native density; h1s on the
  new-page convention; `data-role="posts-page"` / `"users-page"` CDP hooks.
  Notices keep the small bordered treatment (D3 precedent — not surfaces).
- 10 fence pins red-first (`tests/test_refinement_f3_2026_12_13.py`):
  glass surfaces + old-container absence, button vocabulary, PillInput,
  headline convention, behaviour-unchanged fences (endpoints/poll/TERMINAL/
  m10-5/admin branches), ClipPostingPage scope fence, dist freshness,
  ban-guard on the real dist.
- Evidence: suite **1994 passed / 1 skipped**, ruff + ban-guard + tsc +
  build clean; **CDP 21/21** on a fresh-seeded throwaway server (:8613,
  `/tmp/f3data`, auth off — glass surface COMPUTED blur (not just class)
  on both pages · counts 4 posts · 3 pending → 2 after a real cancel
  click (delegate proven, row flips to cancelled) · retry on failed ·
  zero-network note on the dry_run row · published view-post external
  link (https + _blank + noopener) · users: 2 rows, create gated empty,
  add-user end-to-end via PillInput, remove end-to-end · light-theme flip
  keeps the glass material · 390px ×2 no overflow · console clean).
- Review: 0 hard / 2 judgements (the per-file `btnCls` copy — recorded
  follow-up in D-F3-2; `disabled:opacity-50` dropped from btnCls because
  `.glass-ctl:disabled` codifies it once) + 0 spec-missing (the headline
  + data-role additions were recorded pre-code as D-F3-4).
- Prod viewing needs `clipwebrestart` (user-managed).

### F4 — GPU page: glass + VISIBLE process identity  [`- [x]` SHIPPED 2026-12-13, session 17]
- Restyle `GpuPage` onto the glass paradigm (sparkline panels, occupancy
  panel, admin power form — behaviour identical).
- Process rows: derive a human-readable label from `cmdline` — a PURE
  function (e.g. first meaningful argv token: `clipper`, `strata-server`,
  `python3 worker.py` …; honest fallback to the driver `name` when cmdline
  is gone). Render the label INLINE (pid / user / label / MiB); keep the
  full cmdline as tooltip. Pure-function pins: NUL-joined cmdline, empty
  cmdline, dead pid, label truncation.
- Acceptance: suite, CDP (a live process row shows a readable label inline),
  390px, both themes.

**Lane decisions (2026-12-13, session 17 — recorded BEFORE code):**
- **D-F4-1 — glass surfaces + material.** The GpuPage containers (per-GPU
  cards, Host panel, occupancy panel, admin power section) move onto the S0
  `GlassCard`; the driver-error and no-GPU states KEEP the small bordered
  treatment (D3/F3 precedent — notices are not surfaces). Buttons take the
  ONE established glass-ctl material (PostsPage F3 copy, per-file copy —
  shared-export extraction stays the recorded F3 follow-up, not this lane).
  Power form: the GPU select is glass at native density (`rounded-r1`,
  D-F3-3 precedent); the watts input is `PillInput`. No new CSS.
- **D-F4-2 — the label is a PURE BACKEND function, not frontend logic.**
  `hostmon.process_label(cmdline, name, max_len=40)` (pure, I/O-free, in
  the module that already owns the /proc contract): accepts the raw
  NUL-joined /proc cmdline OR the space-joined form `describe_pid` ships;
  picks the FIRST MEANINGFUL token (flags skipped); basename kills long
  path prefixes; an interpreter-like first token (`python`/`python3`/`node`/
  `bash`/`sh`/`zsh`/`uvicorn`/`gunicorn`, or a `.py` path) joins the next
  meaningful token's basename (`python3 worker.py`); empty/None cmdline OR
  an all-flag cmdline falls back to the driver `name` (dead pid = honest
  null enrichment); truncation with `…` at `max_len`. `web/gpu.py
  ._enrich_processes` gains the ADDITIVE `label` field on every process
  row (P5d/O2 additive-envelope precedent — zero new endpoints, zero new
  fetch families; `label` optional in the TS type, `p.label ?? p.name`
  renders for a stale server).
- **D-F4-3 — frontend rendering.** Process rows render
  `p.label ?? p.name` INLINE (pid / user / label / MiB) — the label is
  never hover-only; the full cmdline stays the row tooltip. Page root
  gains `data-role="gpu-page"`, the label span `data-role="gpu-process-label"`
  (CDP hooks, D-F3-4 pattern). The driver `name` remains in the DOM (as the
  fallback) — S5 text-only rendering unchanged (textContent, never argv
  into an attribute other than the existing cmdline `title`).
- **D-F4-4 — behaviour-identical fence.** The restyle moves no logic:
  `/api/gpu` + `/api/ui/me` + `/api/ui/gpu/power` endpoints, the 2.5 s
  poll, the quiet-when-idle occupancy gate (M12-5), the admin gate (server
  re-checks), the sparkline algorithm, and the honest-null rules are pinned
  unchanged by `tests/test_refinement_f4_2026_12_13.py`. Pure-function
  pins per the card: NUL-joined cmdline, empty cmdline, dead pid, label
  truncation (+ flag-skipping, interpreter join, envelope `label` presence).

**Lane outcome (2026-12-13, session 17, branch `product-refinement-f4`,
key commits `de333fb` decisions → `d9b690a` code → `e74a751` + `22f874e`
review fixes):**
- Shipped per D-F4-1…4: `hostmon.process_label` (pure, in the module that
  owns the /proc contract) + the ADDITIVE `label` field on every /api/gpu
  process row (`_enrich_processes`); GpuPage containers on `GlassCard`
  (notices keep the bordered treatment), glass-ctl buttons, glass select +
  `PillInput` on the power form, h1 on the new-page convention,
  `data-role="gpu-page"`/`"gpu-process-label"` CDP hooks; process rows
  render `p.label ?? p.name` INLINE with the full cmdline as tooltip.
- Judgement calls recorded (beyond the card's letter):
  1. **Versioned interpreter names** (`python3.11` — what this venv
     actually runs) count as interpreters via a `python*` prefix test —
     the CDP smoke's own launcher exposed the gap; pin-first fix
     (`e74a751`).
  2. **Phone-fit collapse (CDP-caught):** at 390px the fixed pid/user/MiB
     columns overflowed the GPU card (a real 392/390 scrollWidth on the
     page alone — control probe: Home/Projects/Posts clean). The user
     column yields below `sm` (S2d collapse law); pid / INLINE label / MiB
     stay. Pin `test_process_row_has_a_phone_collapse_rule`.
  3. The no-GPU **empty state** moved onto GlassCard (it reads as a
     surface, not a notice); the driver-error line stays a bordered notice.
  4. The dead-pid fallback renders the driver `name` VERBATIM (e.g.
     `/usr/bin/strata`) — honest as-is, same string the page showed
     pre-F4; no basename pass on the fallback path.
- Evidence: 16 pins red-first (`tests/test_refinement_f4_2026_12_13.py` —
  the pure-function pins are REAL behaviour tests, not source fences).
  Suite **2010 passed / 1 skipped**, ruff + ban-guard + tsc + build clean;
  **CDP 14/14** on a throwaway server (:8627, fresh `/tmp/f4data`, auth
  off, REAL read-only nvidia-smi snapshot — the strata pid gave a REAL
  live process row): COMPUTED blur on the glass surfaces · inline label is
  the cmdline-derived `strata` while the driver name is the long path +
  full cmdline in the tooltip + real user column · host panel real data ·
  occupancy quiet-when-idle · power form (admin, glass material, apply
  disabled empty) · light-theme flip keeps the material · 390px no
  overflow (after the collapse fix) · console clean.
- Review: 0 hard / 4 judgements (above) / 0 spec-missing.
- Prod viewing needs `clipwebrestart` (user-managed).

### F5 — Candidates stage: the registry inside the studio  [`- [x]` SHIPPED 2026-12-13, session 18]
- Render the candidate registry in the studio's Candidates stage from the
  EXISTING envelope field (`registry.available` + `rows` — zero new
  endpoints), glass look (GlassCard rows, shared `scoreTone`, honest
  quick-mode gating).
- Navigation-only like the S2 entry rule: stage displays + deep-links
  (clip editor / job page); QC mutations stay on the job page until its
  retirement lane. Replace the stub; keep zero-is-valid (no registry →
  honest empty state).
- Acceptance: pins (envelope reuse — no new fetch family), CDP (registry
  renders in-studio with scores, stub gone, 390px).

**Decisions (session 18, DATED 2026-12-13 — recorded BEFORE code):**

- **D-F5-1 — envelope reuse, zero new endpoints AND zero new fetch
  families.** The studio envelope (`GET /api/ui/jobs/{id}/studio`) gains
  ONE ADDITIVE `registry` field built by the EXACT SAME
  `routes.candidate_registry(app, job_id)` helper the job-detail
  envelope already calls (R2 same-helper discipline — one artifact
  reader; parity pin asserts the two payloads are identical). StudioPage
  already holds the studio envelope, so the stage renders from data it
  already has — the SPA makes NO second fetch to `/api/ui/jobs/{id}`
  (fence-pinned). TS: `registry?` optional on `UiStudioEnvelope` +
  additive optional `refined?` on `UiRegistryRow` (the helper already
  ships it; the job-detail type just never declared it) — a stale server
  degrades to the honest "server has not caught up" state (ExportStage
  precedent), never blanks.
- **D-F5-2 — navigation-only.** The stage renders and links; it never
  mutates. force-select / QC actions stay on the job page until its
  retirement lane (fence: no `postApi`/mutation calls in the stage
  source). Row deep-links: a SELECTED row whose persisted refined cut
  (`refined_start/end` on the decision, carried verbatim into the ClipPlan
  by the M5c selection stage) matches a studio region window exactly
  (≤0.01 s tolerance) deep-links to the clip editor
  (`#/clip/<clip_id>`) — a true data join, never an inference; a miss
  (trimmed plan, stale server) falls back to the job page. Unselected
  rows link to the job page (the QC/force-select surface).
- **D-F5-3 — honesty.** Quick jobs (`job.mode === "quick"`) write the
  same artifacts but carry weighted 0.0 by construction (no scoring
  pass) — the stage gates the score pill on mode (QuietBadge "quick ·
  no scoring pass" instead, the S3/JobRow convention) and says so. The
  decision vocabulary is EXACTLY the job page's (`selected` /
  `suppressed by <cand>` / `gated out` / `cut rejected` / `not selected`,
  gate reasons as tooltip) — parity-pinned, never re-invented. Zero-is-
  valid everywhere: `available:false` → the helper's own note verbatim;
  zero rows → "no candidates yet"; stale server → the caught-up note.
  Layout law: flex-wrap + `min-w-0` rows (S2d phone-fit; 390px probe).

**Lane outcome (session 18, 2026-12-13, branch `product-refinement-f5` off
`922b39b`) — SHIPPED:**

- Commits: `e482b57` spec-first (D-F5-1…3 above, BEFORE code) →
  `fa551d3` feat (backend + stage + pins + rebuilt dist).
- Backend: the studio envelope ships `"registry":
  ro.candidate_registry(app, job_id)` — the EXACT same helper the
  job-detail envelope calls (parity-pinned in
  `tests/test_refinement_f5_2026_12_13.py`); zero new endpoints, zero new
  fetch families. TS: additive optional `refined?` on `UiRegistryRow`
  (the helper already shipped it; the type never declared it) + optional
  `registry?` on `UiStudioEnvelope`.
- Frontend: `components/CandidatesStage.tsx` — GlassCard rows, shared
  `scoreTone` pill, `decisionOf` = the job page's exact vocabulary
  (parity-pinned source fences), navigation-only fence (no mutation
  calls), refined-cut→region join at ≤0.01 s (a miss or an unselected row
  falls back to the job page), quick-mode gating (QuietBadge + honest
  note, no score pill), zero-is-valid triad (helper note verbatim /
  designed empty state / stale-server caught-up note). `StudioPage` wires
  the stage and the candidates stub is REMOVED (the S7 stub-survival pin
  re-aimed: the stub must stay removed; discover survives until S6b).
- Evidence: 14 red-first pins (12 red pre-implementation); suite
  **2024 passed / 1 skipped**; ruff + ban-guard + tsc + build clean;
  **CDP 16/16 first run** on a throwaway server (:8595, fresh `/tmp/f5cdp`,
  auth off): stage renders (stub gone) with the 3-row registry story ·
  exact decision vocabulary · score pills on the smart job · the SELECTED
  row's refined window (30.0–62.0) joins the rendered plan window →
  `#/clip/F5JOB-A-clip01` and the click LANDS on the editor · unselected
  rows fall back to the job page ×2 · quick job: quiet badges, ZERO score
  pills, honest note · artifact-less job: the helper's pending note, no
  fake rows · 390px no horizontal overflow, rows survive · console clean.
- Review: 0 hard / 2 judgements — (1) `decisionOf` duplicates the job
  page's vocabulary strings rather than importing them (accepted BY
  DESIGN: D-F5-3 says parity-PINNED, not shared-module; collapsing the
  copy would touch JobDetailPage outside this lane); (2) `ScorePill`
  chrome is stage-local (only `scoreTone` is shared, the S3 one-copy
  rule). Flagged addition: `StageStub` lost its now-unused `jobId` prop
  (required once the candidates stub died).
- Harness lessons: (a) the seed's long-lived sqlite connection held the
  WAL write lock across iterations and `Database.create_job` SILENTLY
  swallows the resulting "database is locked" (returns False) — seeds
  must commit per-iteration and assert create_job's return; (b) the
  force-select scanner trap recurred — the word lives in tsx COMMENTS.
- Prod viewing needs `clipwebrestart` (user-managed; still pending since
  before F1).

### F6 — Discover stage: gated wiring (S6a-dependent)  [`- [x]` SHIPPED 2026-12-13, session 19 — PENDING branch + BLOCK recorded]
- HARD GATE: this lane's shape depends on the S6a eval verdict
  (`docs/spec/studio-discovery.md`; eval is USER-SUPERVISED — strata holds
  the GPUs; the loop must NEVER run the inference itself).
- If eval is still PENDING: wire an honest status panel (what discovery is,
  D-S6a-1…5, eval bar G1–G5, current status + how to unblock) and mark the
  lane BLOCKED in the ledger — a recorded block, not a failure.
- If the verdict is GO: build per the discovery contract (`discovery.json` +
  `DISCOVERY_SYSTEM`, Option A = re-rank the existing M4 corpus).
- If NO-GO: permanent honest skip (record the verdict).

#### F6 lane outcome — PENDING branch SHIPPED 2026-12-13 (session 19, lane F6)

**Verdict state at lane time: EVAL-PENDING** (checked `docs/spec/
studio-discovery.md` + `BLOCKED.md`: no verdict recorded anywhere; the eval
remains a user-supervised GPU session — the loop never runs the inference).
Per the card's own PENDING branch this lane ships the **honest status panel**
and records the block in the loop ledger. Decisions, dated BEFORE code:

- **D-F6-1 — the PENDING shape: a status panel, zero backend surface.**
  New `components/DiscoverStage.tsx` replaces the generic Discover stub
  (STUBS entry deleted; the S7 stub-survival pin re-aimed like F5 did for
  candidates). NO backend change, NO envelope field, NO new fetch family —
  the panel is static honest copy + doc pointers. The contract stays frozen
  (D-S6a-4's additive `discovery` field ships with the BUILD sub-step only,
  if the verdict is GO); a pin fences the SPA `api.ts` + backend sources
  against premature `discovery` wiring.
- **D-F6-2 — content contract (pinned copy, nothing invented).** The panel
  states, per the card's PENDING branch: (a) what discovery IS — Option A
  re-ranks the EXISTING M4 candidate corpus for the user's prompt, advisory
  only, degrades-to-absent, and the honest limit (it can only rank what M4
  found); (b) the frozen decisions D-S6a-1…5 in one compact list; (c) the
  frozen eval bar G1–G5 in one compact list; (d) current status
  **EVAL-PENDING** with the concrete reason (strata holds all 3 GPUs; the
  runtime's 12 GB free-VRAM guard fails; eval needs a user-supervised
  session); (e) how to unblock — pointer to `BLOCKED.md` +
  `docs/spec/studio-discovery.md` §6–§8 (protocol + result-paste section).
  NO fake discovery entries, no ranked rows, no prompt input that would
  imply a live pass (the no-fake-UI rule from the B7 skip record binds).
- **D-F6-3 — verdict-reactive by construction.** The panel is ONE static
  copy block (`data-role="discover-stage"` CDP hook); a future GO lane
  replaces the panel with the built stage and a NO-GO verdict re-aims it to
  the permanent "discovery unavailable" state (D-S6a-5's wording). Recorded
  here so neither future verdict needs archaeological work.

Block record (ledger + plan): the S6a EVAL remains PENDING — the F6 lane
outcome is a recorded block, not a failure; the SKIP-section entry for
"S6a EVAL+BUILD" stays exactly as written.

- Evidence: 8 red-first pins (6 red pre-implementation; the 2 green = the
  contract-frozen fences); suite **2032 passed / 1 skipped**; ruff +
  ban-guard + tsc + build clean; **CDP 15/15 first run** on a throwaway
  server (:8641, fresh `/tmp/f6cdp`, auth off): panel renders (stub copy
  gone) · EVAL-PENDING badge · M4/advisory/rank-limit copy · D-S6a-1…5
  named · G1–G5 named · BLOCKED.md + studio-discovery.md pointers ·
  user-supervised reason · zero form furniture · zero fake candidate rows
  · candidates + source stages regress clean · 390px no overflow ·
  console clean.
- Review: 0 hard / 2 judgements — (1) the panel is a static no-props
  component (accepted BY DESIGN: D-F6-3 — verdict-reactive by replacement,
  not by props); (2) the S7 stub-survival pin's STUBS regex was relaxed to
  accept the now-empty table (comment-recorded in that test; the
  must-stay-removed assertions are the load-bearing half).
- Commits: `a80e0de` spec-first (D-F6-1…3, BEFORE code) → `c6b1d74`
  (feat + pins + dist). Merged `--ff-only` + pushed.
- Prod viewing needs `clipwebrestart` (user-managed; still pending since
  before F1).

### F7 — Reframe: manual crop fine-tuning (OpusClip "Crop" parity)  [`skipped 2026-12-13 — see the lane finding below`]
- In the studio Reframe stage: drag + resize the crop rectangle over the
  proxy preview — ON THE FLY via CSS geometry over the EXISTING tracking/crop
  data (no new vision, no new inference; the proxy is already loaded).
- Commit through the EXISTING layout mirror (`uimutate.py` layout path);
  server-side validation/clamping unchanged; crop clamped to source bounds;
  keyboard-accessible handles (a11y bar: every drag action has a key path).
- Acceptance: pure-geometry pins (clamp, round-trip), CDP drag probe
  (pointer events → committed layout → re-render request shape), 390px.

**F7 LANE FINDING (session 20, 2026-12-13, docs-only — SKIPPED, un-attemptable
as written):** the lane's acceptance criterion presupposes a geometry commit
channel that DOES NOT EXIST. Verified against the code, not assumed:

1. **The layout mirror carries NO geometry.** `uimutate.api_layout` →
   `mutations.apply_layout` → `_layout_from_data` parses EXACTLY three knobs
   (`score_threshold`, `face_follow_enabled`, `follow_persistence_min`) into
   `LayoutOverrides`, which is `extra="forbid"` (`models/m9_models.py` L150).
   There is no crop/window/offset field and none can be smuggled through.
2. **"Server-side validation/clamping unchanged" has no referent** — no clamp
   logic exists anywhere on the layout path (the codebase's clamps live in
   `cuts.py` (temporal) and `facedec.py` (detector boxes), never crop geometry).
3. **`layout_source="manual"` means a FORCED LAYOUT CHOICE** (algorithm:
   `stages/layout.py` L381–438, `forced_layout`), NOT manual geometry. The crop
   window itself is computed by the M6e layout stage and consumed by render via
   `layout.json`/`crop_path` — pipeline core.
4. **Persisting a manual crop window is a contract change**: an additive field
   on `LayoutOverrides` (or a new artifact) + a service write path + layout/render
   consumption + defined semantics against `--relayout` (a re-layout pass would
   clobber a manual window — the dirty-set/staleness rules must say what wins).
   Card §3 forbids exactly this without its own card: "stages/adapters/models/
   locks stay frozen — F7/F8 ride existing mirrors only".

**Why not ship the UI half anyway:** a drag/resize rectangle that cannot commit
is a no-op control at render time — the exact dishonest-UX class this project
fences (the trim "does nothing" 422 incident, `trim-visibility` card). Shipping
it would also strand the card's own acceptance ("committed layout → re-render
request shape") untestable.

**RESOLVED 2026-12-13 (session 14): the user chose path (a)** — "I need this
feature since clips have been messed up for face tracking … the reframe
should be an automatic thing and a manual if the user wanted." The own-card
route landed as **`docs/spec/cards/manual-crop-2026-12-13.md`** (Phase G,
lanes G1–G5), which builds the geometry channel F7's UI lane presupposed
(normalized-center windows over the EXISTING `CropKey` channel, additive
M9-pattern field, auto stays default, manual wins where set). F7 here stays
SKIPPED as a product-refinement lane — its build now lives in the manual-crop
card. (b) is NOT taken.

**What the un-skip needed (user decision, one of):**
- **(a) Own card for the manual-crop contract** (the shape it would take, for
  scoping only — NOT approved): additive optional window field(s) with
  defaults preserving today's behaviour byte-identically (the Q4/S4a additive
  precedent); pure clamp-to-source-bounds geometry helper + round-trip pins;
  service write under the existing lock; explicit `--relayout` interaction
  (manual window survives re-layout or is dropped WITH a visible notice —
  decide in the card); render consumption via the existing layout artifact;
  THEN the F7 UI lane becomes buildable exactly as specced here.
- **(b) Drop F7** (the studio keeps the shipped S4b surface: aspect selector +
  offline tracking boundary + re-layout/burn-proof actions).

F8 is UNAFFECTED (it applies presets/format/layout through mirrors that DO
exist — `/format` + the layout knobs; no geometry). NEXT lane after this skip:
**F8 batch layout updates** unless the user re-plans F7 first.

### F8 — Reframe: batch layout updates  [`- [x]` SHIPPED 2026-12-13, session 21]
- Multi-select clips (candidates or reframe stage) → apply a preset/format/
  layout to N clips through the EXISTING per-clip mirror; two-phase preview
  (the BatchApplyPanel precedent: resolved diff → explicit APPLY) with
  per-clip result rows and honest partial failures.
- Acceptance: pins (preview shape, partial-failure honesty), CDP walk,
  two-phase confirm pinned.

**F8 DECISIONS (session 21, 2026-12-13, recorded BEFORE code):**

- **D-F8-1 (placement + vocabulary + no duplication):** the batch lives on
  the studio **ReframeStage** as a multi-select section (checkbox list over
  the envelope's regions + select-all/none). Vocabulary = **output format**
  (the FormatPreset enum via the existing ASPECTS drift-fence) + **style
  preset** (inventory from the EXISTING read-only `GET /api/styles`) + the
  **3 layout knobs** (`score_threshold`, `face_follow_enabled`,
  `follow_persistence_min`). The job page's m9-13 BatchApplyPanel
  (caption/style knobs, SERVER-side two-phase preview, one-step undo) is a
  DIFFERENT surface and is NOT duplicated — F8 rides the per-clip mirrors
  (`POST /api/ui/clips/{id}/format`, `POST /api/ui/clips/{id}/layout`)
  with a client-side two-phase flow, per §3's "ride existing mirrors only".
- **D-F8-2 (the carry — layer-replacement trap):** `apply_layout` REPLACES
  the clip's style and caption-font/platform merge and REPLACES the layout
  layer — a partial `/layout` POST silently wipes font/platform/style
  (pinned as a hazard test). So the batch loop CARRIES each clip's current
  values: the studio region gains FOUR additive fields — `style_id`,
  `font`, `safe_zone_platform`, `layout_overrides` — all read from the
  SAME rail plan (one artifact reader; S7/F5 additive precedent; zero new
  endpoints/queries; OPTIONAL in the TS type). Default semantics = **keep
  current per clip**: an untouched knob/style carries that clip's CURRENT
  value, so a batch NEVER clears what the user did not touch (the job-page
  BatchApplyPanel keeps the inherit/clear semantics for power users).
  Stale server (fields absent) → the batch section degrades to an honest
  note (format-only batch only while `format` is present).
- **D-F8-3 (two-phase, zero-write preview):** phase 1 "Preview changes"
  computes the per-clip resolved diff CLIENT-SIDE (before = the region's
  carry fields, after = panel value or the keep-current default; only
  changed rows; ZERO network, ZERO writes — source-pinned). Phase 2
  "APPLY TO N CLIP(S) — explicit confirm" enables ONLY when a preview
  exists with ≥1 changed clip. Per-clip request shape: format-only change
  → `POST /format`; style/layout change → ONE `POST /layout` carrying the
  carry fields + knobs (+ format when it changed — `apply_layout` step 4
  consumes it). Clips with no change get NO request.
- **D-F8-4 (honest partial failure; no fake undo):** apply is a SEQUENTIAL
  per-clip loop; each clip is its own request with its own try/catch — one
  clip's 404/409/422 never stops the rest; per-clip result rows show the
  server's verbatim message or error; summary line "N updated · M failed".
  The panel states honestly: changes save per clip and apply on the next
  re-render; these mirrors have NO batch undo (m9-13's one-step undo
  belongs to the job-page batch lane) — revert = re-apply the previous
  values. Sequential (not parallel) on purpose: every mirror takes the
  worker lock — parallel calls would 409 each other.

Pins: backend (region carry parity vs the job-detail row, the partial-POST
wipe hazard + the carry-saves-it guard, zero-is-valid) + frontend source
fences (preview is zero-network, apply gated on the preview, the loop
continues past per-clip failures, data-role hooks, additive optional TS
fields, committed-dist hooks, ban-guard). CDP walk: preview → zero writes
on disk → apply → per-clip rows → held worker lock → honest failures.

#### F8 lane outcome — SHIPPED 2026-12-13 (session 21, lane F8, branch `product-refinement-f8`)

Baseline green first (2032/1 + ruff). Spec-first `72a2813` (D-F8-1…4 above,
recorded BEFORE code); code `4e89f1b`:
- **Backend:** the studio envelope's regions gain the four additive carry
  fields (`style_id`/`font`/`safe_zone_platform`/`layout_overrides`) from
  the SAME rail plan — one artifact reader, zero new endpoints/queries;
  all None-safe (a clip with no override layer reads null, zero-is-valid).
- **Frontend:** `components/BatchReframeSection.tsx` — checkbox multi-select
  (+select all/none), the format select over the ReframeStage `ASPECTS`
  prop (same drift-fenced vocabulary, no circular import), the style select
  over the EXISTING `GET /api/styles` (failure → keep-only + honest note),
  the 3 layout knobs. `computeBatchPlan` is a PURE export (zero network).
  `applyAll`: sequential `for` loop, per-clip try/catch, `ok: false` rows
  with the verbatim server message, "N updated · M failed" summary,
  `onMutated` refetch (StudioPage `load`). No `Promise.all` anywhere
  (pinned). Wired into ReframeStage; `onMutated={load}` appears exactly
  twice in StudioPage (ExportStage + ReframeStage, pinned).
- **Evidence:** 16 red-first pins (`tests/test_refinement_f8_2026_12_13.py`;
  12 red pre-implementation — including the partial-POST wipe HAZARD pin on
  the real server and the carry-saves-it guard). Suite **2048/1**, ruff +
  ban-guard + tsc + build clean. **CDP 32/32** (:8597, fresh `/tmp/f8cdp`,
  auth off): vocabulary + select-all; no-change preview note; ZERO-write
  preview (clip_plans.json sha256 pinned unchanged twice); resolved diff
  rows (clip01 score-only — its style was already compact; clip02 style
  none→compact; clip03 0.5→0.7); **HELD worker lock** (sidecar flock) →
  all 3 rows fail with the verbatim 409 "worker lock held" message, zero
  disk writes, loop ran every clip; released → 3 ok + DISK proof (style
  compact + score 0.7 on all 3, **clip01's font PRESERVED** = the carry
  works, clip02 stays null = nothing fabricated, clip03 keep-current knobs
  kept); format-only portrait45 pass rides `/format` with style untouched;
  390px no overflow; console clean (only the intentional probe 409s).
- **Review:** 0 hard / 2 judgements — (1) a non-numeric knob input would
  serialize `NaN` → the server answers a verbatim 422 row (honest by
  construction, not pre-validated client-side); (2) after a successful
  apply the plan rows stay on screen until the next preview (they record
  what ACTUALLY happened; re-clicking APPLY re-sends the same values —
  idempotent).
- **Harness lessons (for future seeds/CDPs):** the mutation mirrors 404
  with "no row in the clips table" unless the seed writes `create_clip`
  DB twins for every plan; a flock-holder sidecar must `mkdir -p run/`
  first — a dead holder silently reads as "lock not enforced" (first CDP
  run proved nothing); the browser console logs intentional non-2xx probe
  responses — filter probe artifacts from the console-clean check.

### F9 — Reframe intelligence: investigation (OpusClip-style auto-reframe)  [`- [x]`]
- INVESTIGATION lane, S6a-shaped: genre/layout detection + panel/region
  segmentation + active-speaker/motion tracking — what can the EXISTING
  stack already deliver (facedec tracks, `vision.py`, energy/audio, layout
  engine, format presets) vs what is genuinely new work?
- Deliverable: dated design doc + frozen eval bar (same discipline as
  `studio-discovery.md`); heavy inference is USER-GATED (strata GPU) — the
  loop records PENDING/PARTIAL/NO-GO honestly; NO-GO is a successful outcome.
- Explicit honesty note in the doc: ReframeAnything is proprietary — we
  build equivalent capabilities on our own stack; no cloning language
  anywhere in code/docs.

**STATUS: INVESTIGATION COMPLETE 2026-12-13 (session 22, branch
`product-refinement-f9`, docs-only).** Deliverable =
**`docs/spec/studio-reframe.md`**: §2 capability map verified against code
(facedec/tracking/layouts/shots/words/sentences/energy/FormatPreset — all
persisted per clip ⇒ a focus pass is computable from existing artifacts,
zero new inference, ZERO GPU); §3 tiered new-work map (Tier 1 pure
correlation: speech-linked crop focus + deterministic genre heuristics +
N-column panel extension; Tier 1b optional LLM genre fallback; Tier 2 heavy
diarization/segmentation = user-gated future option only); decisions
**D-F9-1…5** (tiering; honest naming — "speech-linked crop focus", never
"active speaker detection"; deterministic genre first; advisory/
degrade-to-absent with the layout core FROZEN per §3; eval bar frozen
before any run); frozen contract draft (§6 — additive optional `focus` /
`genre`/`genre_evidence` fields, Q4 additive-default pattern, old artifacts
validate unchanged); frozen eval bar **G1–G5** (§7 — plausibility ≥85 %
focus / ≥70 % genre, no-regression, grounding, schema integrity, cost);
latency estimate labelled as such (§8). **Verdict: INVESTIGATION COMPLETE —
BUILD PENDING, not NO-GO.** Unlike S6a the §7 eval is CPU-only runnable
from existing artifacts (no GPU gate); the two standing gates to a build
are the eval (needs a one-page human labels file) and a BUILD card of its
own (§3 contract rule). No BLOCKED.md entry — nothing here needs sudo,
credentials, downloads, or a prod restart; it needs a user planning
decision. ReframeAnything honesty note carried in the doc header (no
cloning language anywhere). No code; baseline suite **2048/1** + ruff green
pre/post.

## 3. Constraints (bind every F lane)

- No pipeline-core changes without their own card (stages/adapters/models/
  locks stay frozen — F7/F8 ride existing mirrors only).
- No new dependencies, no sudo, no prod restart, no strata disturbance.
- Glass paradigm + ban-guard (comments count) on every touched .tsx.
- Committed `dist/` rebuilt in-lane; CDP browser check before merge
  ("CDP or nothing" — five catches on record).
- One lane per session; standing merge GO; living-doc rule (plan checkbox +
  ledger line + card status in the SAME session).
- Two-step LIVE posting confirm untouched (m10-7); server-side upload
  allowlist remains the single authority.

## 4. Execution order

F1 → F2 → F3 → F4 → F5 → F6 (gated; skip-with-reason allowed) → F7 → F8 →
F9 (investigation; PARTIAL/NO-GO allowed). F6 may run out of order only if
the user has delivered an S6a verdict before then.

## 5. Roadmap records (NO lanes — do not build, do not fake nav)

- **XML export** (Premiere Pro / DaVinci Resolve from layout data) — user
  asked; real work, own card when prioritised.
- **4K output / sub-1080p upsampling** — pipeline change, own card.
- **ReframeAnything™ clone** — proprietary; F9 covers the honest equivalent.
- **Brand Kit** (D4, dashboard-evolution card) — roadmap only.
- **Deep studio↔asset reuse** (pull a source/proxy/preset INTO a studio
  stage beyond caption presets) — the principle is recorded (§0.3); the
  first concrete slice gets its own card after user review of F5/F7.