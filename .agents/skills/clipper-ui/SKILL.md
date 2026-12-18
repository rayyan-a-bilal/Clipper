---
name: clipper-ui
description: Use for any work on the clipper QC dashboard / web surface in /home/rbilal/clipper — the React SPA (`/ui`, `web/ui/`) is the entire UI since UI-retirement T1a (2026-12-12); only login + error pages remain server-rendered (FastAPI + Jinja2). Defines the route→service layering, lock rules, the design system (canonical source in /home/rbilal/skills/awesome-design-md, installed as the `awesome-design` PI skill), the SPA/JSON-mirror contract map, and test patterns. Backed by the installed `ui-ux-pro-max` search skill for UX/stack guidance.
---

# Clipper UI skill (web surface — React SPA era, post UI-retirement)

Project rules: load `.agents/skills/clipper-project/SKILL.md` first (paths, venv, acceptance). UI work is CPU-only: FastAPI `TestClient`, fixture asset trees, MockLLM/fake adapters — NO GPU, NO live Ollama, no browser required.

## Backed skills (updated 2026-12-06 — consult before inventing)
- **Brand look — source of truth:** `awesome-design` PI skill → `/home/rbilal/skills/awesome-design-md/design-md/runwayml/DESIGN.md` (Runway is ADOPTED for this app). Read it before any visual judgment call; the token map below is that file already mapped onto `app.css`.
- **Interaction/accessibility/stack guidance:** `ui-ux-pro-max` PI skill — `python ~/.agents/skills/ui-ux-pro-max/scripts/search.py "<one intent, 2–5 terms>" --domain ux|...|--stack html-jinja` (detect the real stack: FastAPI + Jinja2 + HTMX + plain JS). Also its siblings: `ui-styling`, `design-system`, `design`.
- **Precedence:** this skill's adopted Runway map > Runway DESIGN.md (brand file) > ui-ux-pro-max catalog > generic defaults. Brand wins on LOOK; pro-max wins on INTERACTION/ACCESSIBILITY. `senior-ui-ux` (Part 0) routes to these the same way.

## Design system — Runway-inspired (adopted 2026-12-05, source: `/home/rbilal/skills/awesome-design-md/design-md/runwayml/DESIGN.md` — moved from the old `/home/rbilal/awesome-design-md` path 2026-12-06; installed as the `awesome-design` skill)
Film-production-grade dark interface: **the UI stays invisible, the content (clips) is the design.**

### Tokens (`app.css :root` — extend, don't invent)
- `--bg #000000` page (Runway Black) · `--panel #1a1a1a` card (Dark Surface) · `--panel-2 #232323` nested · `--well #0b0b0b` input/pit wells (2026-12-07 audit: doc re-synced to the shipped `app.css :root` — these drifted)
- `--line #27272a` single border color (Runway "Border Dark") · `--line-2 #3a3a3e` hover/emphasis border
- `--text #ffffff` · `--body #e2e4e8` (cool near-white reading text) · `--dim #a7a7a7` (Muted Gray) · `--faint #7f8694` (Cool Slate — must stay ≥4.5:1 on `--panel`; `#767d88` measured 4.2:1 and was nudged 2026-12-07)
- `--ok / --warn / --err` — muted state greens/ambers/reds; keep the same 3 roles. State = **text color + 40%-alpha border**, never fills.
- **Accent = verdigris cyan `--accent #45c0cc`** (decided 2026-12-08,
  "Carbon & Verdigris", card `design-repass-2026-12-08`). **Superseded
  value (2026-11-09):** "one accent = white, no blue" — recorded here per
  the decision-entry rule. The accent marks exactly two things: the primary
  action fill and focus rings (+ `::selection` wash). Family: `--accent`
  / `--accent-hi #6ad3dd` (hover) / `--accent-ink #052a2f` (text on fills)
  / `--accent-wash`. Orange rejected (collides with `--warn`); cyan collides
  with nothing in the ok/warn/err triad. Rose `#EC4899` (generic video-tool
  convention) stays rejected — too close to `--err #e17b70`. Surfaces stay
  neutral carbon (video-neutral: tinted UI shifts perceived clip color).
  No decorative gradients.
- `--font: "Inter", system-ui, …` (abcNormal substitute). Google Fonts `<link>` in base.html MUST stay **non-render-blocking** (`media="print"` + `onload` swap + `<noscript>` fallback) — this deploys over SSH tunnels where fonts.googleapis.com can be unreachable and must never delay first paint. · `--mono: ui-monospace, …` for IDs/paths/numbers.

### Type
- Display/h1: 28–32px, weight 450–500, line-height 1.0–1.05, letter-spacing −0.5px — film-title density.
- **Section labels (h2): 11px uppercase, +0.35px tracking, weight 500–600, `--faint`** — uppercase-as-structure is the main navigational device.
- Body 15px/1.45, letter-spacing −0.01em. Micro labels 11px uppercase +0.35px.
- Weights 400–600 only — **never 700+**. clip IDs, candidate IDs, job IDs, timestamps/paths = monospace.

### Geometry & depth
- Radius scale 4/6/8px — **NEVER pills** (that was the old design; badges are 4px now).
  **AMENDED for the React SPA only (D1, 2026-12-11, `liquid-glass.md` §6 addendum):**
  the studio surfaces use the fluid scale `rounded-r1/r2/r3` (10/16/24px) +
  `rounded-pill`; this 4/6/8-never-pills rule still binds the classic `app.css`
  document byte-for-byte.
- **Zero decorative box-shadow, zero z-index layers, zero backdrop-filter.** Depth = surface step (`--well < --panel < --bg-inverted`) + hairline borders. `:focus-visible` outline is the single allowed shadow-like effect (a11y).
  **AMENDED for the React SPA only (D1, 2026-12-11):** `backdrop-filter` is allowed on
  glass tokens/components (≤2 stacked blur layers over animating video — CDP-verified);
  ONE gradient utility is whitelisted — `.glass-sheen` (white, ≤8% alpha per stop, single
  direction; `check_ui_bans.py` allows a gradient ONLY inside that rule); shadows stay
  hairline-only. This rule still binds the classic `app.css` document unchanged.
- Status dots: 7px circles (`.dot.ok/.warn/.err`) for lock chips and stage states.

### Components
- **Buttons**: 13px/600, ≥40px tall (34–36px allowed for compact in-card actions), 4px radius, hairline border, `#141519` bg; `.primary` = solid near-white/near-black text (at most ONE primary per view); `.danger` = warn-colored text + 45%-alpha border. Hover = border lightens, never color floods.
- **Badges**: 11px uppercase +0.35px, 24px tall, 4px radius, hairline. **Layer badges are encoded by FILL, not hue**: `layer-clip` brightest (near-white fill) → `layer-job` mid-gray fill → `layer-preset` dim fill → `layer-config` outline-only. (closer to the clip = brighter — run the eye from right to left)
- **Tables**: 11px uppercase dim headers, hairline rows, 12px cell padding, row hover `#14151a`, wrap in `.tablewrap` (overflow-x) for wide tables.
- **Forms**: wells `--well` bg, hairline border, 4px radius, ≥40px target, 13px text, dim labels (≥11px, never placeholder-only), focus = white border + outline.
- **Empty states are designed**: zero-clip jobs, empty outbox, unrendered clip all render calm panels, not blank areas.
- **Video is the hero**: portrait 9:16 players get `width:100%; max-height:~68vh; background:#000; border-radius:8px`; thumbnails `.thumb` = 16:9 cover crop; the tier-1 caption stage keeps the same contract (#css-stage over poster/thumbnail).

## Current surface map (post UI-retirement, 2026-12-16 — the classic Jinja/HTMX UI is DELETED)

Server-rendered remainder (everything else is the SPA): `/login`, designed error pages,
`/media` (Range/206; `?download=1` = server-derived filenames only), `/api/fonts`,
`/api/styles`, `/ui` static bundle.

**SPA** = React 18 + TS + Vite + Tailwind v4 + lucide at `src/clipper/web/ui/` — **`dist/` is
COMMITTED (prod runs no Node)**. Hash routes: `#/` Home · `#/projects` · `#/assets` ·
`#/sources` (vault) · `#/posts` Outbox · `#/clip/<id>/posting` · `#/users` + `#/gpu` (admin) ·
`#/job/<id>` job detail/QC · `#/job/<id>/studio[/<stage>][/clip/<clipId>]` the studio workspace
(stages `source|discover|candidates|reframe|captions|export`; the URL clip tail is the ONE
selection channel) · `#/clip/<id>` editor (explicit secondary).

**JSON mirror families under `/api/ui/*`** are the ONLY mutation surface (classic POSTs deleted in
T1b): jobs list/detail/light, studio envelope, tasks, intake (`jobs/new|upload`), vault
(`sources/import|upload`, `sources/{id}/job|delete`), clip mutations (approve/reject/trim/
caption/layout/format/rerender/selection/manual-crop/metadata/post/post-all), bulk-delete
(jobs/assets/sources), posts, users, gpu/power, me. Mirrors are THIN over shared `apply_*` /
service halves — ONE copy of every rule; additive envelope fields degrade honestly on stale
servers (zero new endpoints as the default move).

**Design law:** the studio glass paradigm is the quality bar for EVERYTHING (S0 tokens:
GlassPanel/GlassCard/GlassTabs/PillInput + `.glass-ctl`; concentric radius law; dark default;
`scripts/check_ui_bans.py` is the mechanical fence). Pure JSX-free `lib/*.ts` vocabulary modules
(formats, manualclip, runview, humancopy, audiostate, playerctl, studionav, subjectpick,
manualcrop, captions, recipes, motion) — where one encodes a gate, pytest runs the REAL TS through node.

Per-lane history + verdicts: `docs/spec/cards/*.md`; session log: `AGENTS.md`.

## Non-negotiable layering

```
mirror/route (parse, lock, delegate, map errors) →
service (validate BEFORE write, snapshot, persist) →
stage/adapter (NO new ffmpeg/LLM by a UI feature — reuse the rerender path)
```
- Routes never parse domain semantics; services never know HTTP.
- Every mutation under exactly ONE lane lock; contended → 409 w/ holder identity. Never spawn/self-lock.
- Batch = preview (zero writes) → apply (snapshot FIRST). Keep that way.
- Durable heavy ops ride the sqlite `tasks` table + one supervisor thread (GPU safety by
  construction); pipeline RUN/STOP stay on `RunQueue` — never merge the two lanes.
## Button/robustness doctrine (user directive 2026-12-06 — BINDS every control we add)

We are in a debug/iterate stage: the user describes intended dashboard behavior directly (no task cards). Every button/control/interface added MUST be:
1. **Launch-environment independent** — a control must work no matter how `clipper web` was started (plain shell, nohup, tmux, no env). It may never depend on shell state (sourced scripts, exported vars, CWD); environment-shaped dependencies get resolved IN-PROCESS (pattern: `clipper.cuda_env` — pure resolver + idempotent applier + `.describe()` diagnostics in errors). Precedent bug (2026-12-06): RE-RUN failed at `layout` because the in-process web server never had the user-local cuBLAS/cuDNN dirs — fixed by `clipper.cuda_env.apply_cuda_env()` in `YuNetOnnxDetector`, not by telling the user to source a shell script.
2. **Built on project logic** — routes delegate to the same service path as the CLI (`runsvc`/`worker.run_job`, `post_worker`, `qc_edits`, `rerender`) under the right lock (`worker.lock` pipeline gate never shared with posting; `post.lock` for outbox); never re-implement pipeline logic inside a route; keep zero-is-valid (a 0-clip job legitimately ends `done`).
3. **UI/UX sound (senior judgment)** — actionable error text that says what to FIX (embedded diagnostics, e.g. `applied user-local libs: dirs=2 preloaded=33 skipped=0` or `NONE found → CUDA_LIB_BASE …`), never raw stack traces in `#flash`; uniform HTMX contract (200 + `HX-Redirect` success; 422/404 + `HX-Retarget: #flash`; 409 lock with holder PID); honest states (queued/running/awaiting_qc/done/failed rendered distinctly; one primary action per view; danger = two-step/typed-confirm); predictable post-action destinations; Runway tokens only (no ad-hoc colors/sizes).

## Design repass + glyph law (user directives — BIND)
The mandatory audit gate is `senior-ui-ux` **Part G** (20-point repass — verdict per item before
reporting any UI pass done). Glyph inventory (codified 2026-12-08, still binds): `·` separator ·
`→` forward action · `✕` destructive · `✓` done · `◌` pending/in-flight · `↗` external ONLY.
No emoji, no new arrows; icons = lucide only. User-facing copy is human language — spec codes
(`M9e`/`Q4`/`cfg.*`/stage internals) never appear as visible text; say what happens, not what
the spec calls it. Phone law: every grid/flex track `minmax(0,…)` or `min-width:0` (iOS zoom-out
trap); `document.documentElement.scrollWidth` is the 390px blowout meter.
## Design/UX rules for this app (senior)

- Content first: every page leads with the ARTIFACT (job list → clips; clip → video; posting → payload frame), not with forms. Forms are the second column.
- One primary action per view; danger actions (LIVE post, cancel, batch APPLY) use `.danger` + two-step/typed-confirm only where irreversible (one-step server Undo covers the rest).
- Hierarchy via size/weight/spacing (4/8/12/16/24/40px scale), NOT color.
- ≥40px targets, visible focus, labels never placeholder-only, tab order = visual order.
- Numerics right-aligned + `tabular-nums`; clip/cand/job IDs monospace.
- Browser-hygiene budget: zero z-index scales/backdrop-filters; no forced-layout after style writes in handlers; `passive: true` scroll/touch listeners; if phone viewport ever: `100dvh` + safe-area, targets stay ≥40px; htmx full-page replaces keep unsent forms as a designed state (never add `unload` handlers).

## Testing pattern (CPU-only)
- Backend: `create_app` + fixture `assets_dir`; FastAPI `TestClient`; auth OFF via
  `cfg.web.auth = False`. Mirrors: happy → 200 shape; each error class → status + verbatim
  `{"error": …}`; lock contention → 409. Red-first: pins land RED before the feat commit.
- Frontend: pure `lib/*.ts` run through node in pytest (real-behavior pins against the REAL
  Python counterpart where a gate is mirrored); source-text fence pins for contracts (vocabulary
  parity BOTH directions where drift is possible).
- Ship gates: full `pytest -m "not gpu"` + `ruff check .` + `python scripts/check_ui_bans.py` +
  `npx tsc --noEmit` + vite build — paste output. Shipped UI additionally gets the CDP
  real-browser check (clipper-project skill §Verification harness law).
- Posting: dry-run writes ZERO bytes; LIVE needs typed clip-id confirm; secrets never in any
  response/HTML.
## 2026-12-10 React redesign (card `docs/spec/cards/ui-react-2026-12-10.md` — user directive, binds ALL future UI work)
- **The dashboard IS React 18 + TypeScript + Vite + Tailwind v4 + lucide-react** — the classic Jinja/HTMX UI is DELETED (ui-retirement T1a/T1b); no new server-rendered pages except login/error pages.
- Package: `src/clipper/web/ui/` — **build on the dev box** (`npm run build` = tsc + vite), **commit `dist/`** (root .gitignore has a scoped exception; prod runs no Node). **Vite `base` must be `"/ui/"`** — `/ui/assets/` + default assetsDir double-prefixes to `/ui/assets/assets/…` → blank page that TestClient CANNOT see. Root-gitignore trap: global `lib/`/`bin/` rules silently excluded `src/lib/` — keep the scoped `!` exceptions.
- FastAPI lane: `web/uispa.py` (`register(app)` pattern) — `GET /ui` shell, `/ui/assets` mount, JSON endpoints under `/api/ui/*` (`/api/ui/jobs` R0 — ships `rendered_count` + ≤5 `thumbs` per job; **C1/P5c 2026-12-12 — additive `runq` `{slots, running, pending, busy}` = `RunQueue.snapshot()` (`null` when `app.state.run_queue` unwired); JobsPage renders the queue line only while busy (quiet-when-idle) and derives per-row running/waiting from `runq` membership — RUN hidden while enqueued**; **D2 2026-12-12 — additive `recent_clips` (newest RENDERED clips across jobs, `RECENT_CLIPS_CAP = 8`, job-recency order, accumulated inside the per-job `_clip_rail` read the thumbs already do — zero extra artifact I/O; optional in the TS type)**) (rendered verdict reuses `routes._clip_rail`; jobs-list thumbnail strip); `/api/ui/tasks` R1 = JSON twin of `GET /partials/tasks`, no payload). **Auth is inherited** from AuthMiddleware (`/api/*` → 401 unauth; Origin+CSRF free on unsafe methods) — never write SPA auth code.
- **THREE-PURPOSE CONTRACT (product-refinement F1, 2026-12-13, user review — binds every dashboard lane):** three surfaces, three distinct purposes, ONE data layer (`/api/ui/jobs`): **Home (`#/`) = the act-now surface** — intake (recipe pill + upload) + quick-start recipes + recent projects/clips + a quiet attention ROUTE (count chip → `#/projects?filter=attention`); it NEVER renders a jobs list. **My Projects (`#/projects`) = the management surface** — the ONLY place a job LIST lives (grid/list, search, state filter chips, sort, RUN/RE-RUN, delete; supports the `?filter=<key>` deep link, unknown keys → "all"). **Asset Library (`#/assets`) = the material surface** — reusable raw material (sources/proxies/clips/thumbnails/captions) with disk-truth honesty; jobs appear only as used-in context. Fence: `tests/test_refinement_f1_2026_12_13.py` (source-level: no JobRow/useJobActions/list in HomePage).
- **PROJECT-NAV CONTRACT (product-refinement F2, 2026-12-13 — binds every lane that renders a project link):** **opening a project opens THE STUDIO** (card §0.2 — the studio is the assembly place). `ProjectCard` (grid) and `JobRow` (list) PRIMARY click/title → `#/job/<id>/studio` through ONE named `primary` var each (grid/list parity — JobRow is the Projects list surface; Home imports ClipThumbs/RunqSummary, NOT the row); the QC/job-detail surface stays reachable ONLY via the explicit "QC / job detail" secondary (its retirement is a separate user-validation lane — do NOT delete `JobDetailPage` or the `#/job/<id>` route in a nav lane). Home `recent-project` cards follow the same rule. The QC secondary anchor must sit OUTSIDE the primary `<a>` (no nested interactive elements — invalid DOM; React won't parser-correct it and CDP won't catch it). Fence: `tests/test_refinement_f2_2026_12_13.py`.
- **R1 SHIPPED 2026-12-11** (shell + jobs list): hash router hand-rolled (react-router NOT an approved dep); `src/lib/api.ts` fetch bridge mirrors `assets/js/{api,mutations}.js` (form-encoded bodies, `X-CSRF-Token` ← `clipper_csrf` cookie, flash-fragment TEXT on non-2xx → toast = hxflash parity, 401 → /login); `src/lib/notify.tsx` toast + persistent deletion/error inbox; components Sidebar (persisted collapse), ActivityDock (2.5s poll while open+visible, silent degradation, inbox), Toaster, bits (StatusBadge/AttentionGroups — unknown states fall into "Other"). Mutations reuse existing routes until R2 adds JSON mirrors. **D2 2026-12-12: the R1 jobs list page is RETIRED — `#/` renders `pages/HomePage.tsx` (create panel = the existing NewJobForm reused · recipe quick-start cards over `lib/recipes.ts` via the nonce `recipeRequest` prop → the form's single applier · Needs-you via `components/JobRow.tsx` · recent projects ≤4 · recent clips strip · client-side stats); `/api/ui/jobs` gained the ONE additive `recent_clips` field (cap 8, rendered-only, rides the existing `_clip_rail` read); `scoreTone` lives in `components/bits.tsx` (one copy). **PARTLY SUPERSEDED by F1 (2026-12-13): the Needs-you list was REMOVED from Home (Projects owns job lists) — see the three-purpose contract above.**
- **R2 SHIPPED 2026-12-11** (job detail + mutation parity, branch `ui-react-r2-2026-12-11`): new lane `src/clipper/web/uimutate.py` (register AFTER `uispa`+`mutations`) — `GET /api/ui/jobs/{id}` (full envelope from the SAME `routes.py` helpers as the Jinja page; `?light=1` = head+stages-only polling twin) + JSON mutation mirrors under `/api/ui/clips/{id}/*` and `/api/ui/jobs/{id}/*` (approve/reject/trim/caption/layout/rerender/delete-clip, delete-job/format/force-select). **The caption/layout/job-format/force-select route bodies are shared `apply_*` halves in `mutations.py`** — never duplicate validation; extract a service half and wrap it from both surfaces. Error dispatcher (uimutate) answers `{"error": text}` under `/api/ui/*`, delegates to `mutations._err` elsewhere; success = `{"ok":true,"message","redirect"}`; same status codes (404/409/422). Hardening id-gate prefixes extended to the new families — extend `_GATED_PREFIXES` for any new id-carrying family. SPA: `#/job/<id>` (`pages/JobDetailPage.tsx`); `lib/api.ts` adds `postApi` (JSON mirrors) + `errorText` (JSON `error`/`detail`, else fragment text); in-flight poll = `?light=1` merging the last full payload's heavy sections (keep the merged object full-shaped — `light:false` — or the rail flashes empty). Edit forms MUST prefill from `caption_overrides`/`layout_overrides` — the layout route MERGES font/platform onto the caption layer, a form not carrying the current font silently clears it. NOT mirrored (R3/R4 owns): metadata regen, preview, batch-apply/undo, gate/ASR overrides. Pins: `tests/test_ui_r2_2026_12_11.py` (verbatim validation-text parity vs HTMX routes is the core pin).
- **R3 SHIPPED 2026-12-11** (player-first clip editor, branch `ui-react-r3-2026-12-11`, STACKED on the unmerged R2 branch): **never parse ASS client-side** — `captions.ass_to_events` (pure, `src/clipper/captions.py`) turns the clip's already-rendered `captions.ass` into the JSON overlay structure (styles + events + karaoke `\kf` word timings; the libass-accurate cursor ACCUMULATES across `\N`; zero-is-valid); `GET /api/ui/clips/{id}/editor` ships clip head + effective cut + parsed captions (null when the file is absent) + clip-relative shot markers (CF-1 2026-12-18: the `gate` bounds blob DIED with the fence — the client clamps trims to WINDOW bounds only). SPA `#/clip/<id>` (`pages/ClipEditorPage.tsx` + `components/CaptionOverlay.tsx`): overlay rAF-synced to `currentTime` (karaoke secondary→primary, PlayRes-scaled, alignment 2/8); trim track clamps to the clip's own window bounds (invalid states unreachable, not just rejected; CF-1: the duration fence is dead) + the mirror re-validates verbatim; **any caption-mirror commit must CARRY all 20 knobs** — `set_caption_overrides` REPLACES the layer, a partial body silently wipes it. Pins: `tests/test_ui_r3_2026_12_11.py` (karaoke round-trip vs `words_to_ass` is the core pin). Two new standing rules: **Tailwind's scanner reads plain strings AND comments as class candidates** (a `"shadow"` object key emitted a banned `.shadow` utility — assemble risky words, keep them out of comments too); **an edit batch with one non-matching oldText silently drops the other edits** — tsc/build stay green when a route is un-wired (the page tree-shakes away); CDP or nothing for routing.
- **R4 SHIPPED 2026-12-11** (remaining pages, branch `ui-react-r4-2026-12-11`, STACKED on R3; Jinja deletion is a LATER lane pending user validation): JSON mirrors for outbox (`/api/ui/posts`, clip posting sheet, post/retry/cancel — the enqueue rule half extracted to `posts.enqueue_post`, one copy for Jinja + mirror; `POST_STATES` single vocabulary), job gate/ASR/re-select (shared `runs` halves; the mirror ENFORCES the min/max the classic HTML form only declared), users admin + gpu power (`gpu.apply_power_limit` — extract the shared half BEFORE the mirror exists; never two copies of a security path; admin re-checked server-side on every surface, S1; credentials never rendered). SPA: `#/posts` (poll only while non-terminal rows exist), `#/clip/{id}/posting` (LIVE two-step — button disabled until exact clip id typed; server still fails closed), `#/gpu` (Recharts 3.11 over the SERVER-side G1 history window — no client ring buffer), `#/users`, JobSettingsPanel, `/api/ui/me`-gated nav. Route ordering: `#/clip/{id}/posting` MUST be checked before the bare `#/clip/{id}` editor route. Pins: `tests/test_ui_r4_2026_12_11.py`.
- **Ban-guard permanently fixed in R4 — retire the concatenation tricks:** tailwind v4 auto-detection scans the COMMITTED `dist/` too, and the minifier folds assembled strings back into literals — the next build re-extracts them (feedback loop). `index.css` now pins the scanner: `@import "tailwindcss" source(none);` + explicit `@source "../src";` / `@source "../index.html";` — paths resolve RELATIVE TO THE STYLESHEET (`./src` silently yields a near-empty 4 kB css). The guard still checks the built css; hand-written css bans still apply.
- **R5 SHIPPED 2026-12-11 — the port is functionally COMPLETE** (branch `ui-react-r5-2026-12-11`, STACKED on R4): metadata regen + burned preview frame + batch-apply (two-phase m9-13: diff preview is NOT an apply; confirm writes the undo snapshot FIRST) + one-step undo, all mirrored. **The R5 rule for JSON-body mirrors: flatten the JSON INTO the classic form-coercion helpers** (`mutations._caption_from_data`/`_layout_from_data` take a plain dict — stringify bools to "true"/"false"), never write a second knob parser. `postJson` client gotcha: the response body is one-shot — `guard()` consumes it, reuse its return (CDP caught the double-read; the build could not). Pre-existing core rule to respect in ANY batch UI: `_batch_updates` ALWAYS applies style_id — style "inherit" CLEARS the clip's preset (the diff shows it before confirm). Pins: `tests/test_ui_r5_2026_12_11.py`.
- **Shipped UI work gets a real-browser check, never TestClient alone:** zero-dep CDP driver (`/tmp/cdp_check.mjs` pattern: http + ws, Target/CDP domains, `fetch` keepalive beacon) against the cached headless chromium shell (`~/.cache/ms-playwright/chromium_headless_shell-*/`) on a throwaway `CLIPPER_DATA_DIR` + `CLIPPER_WEB_AUTH=0` server; assert zero console errors, no horizontal overflow, and the interaction flows.
- **HARD design bans (standing, mechanical):** no heavy drop shadows, no neon gradients — `scripts/check_ui_bans.py` fails the build on `gradient(`/non-whitelisted shadows in the BUILT css. Also: motion ≤150ms + reduced-motion (baked in `index.css`), tokens in `src/index.css` `@theme` mirror app.css palette (accent `#22D3C5`, ink `#14202A`, paper `#F7FAFC`, panel `#0B0E14`).
- Session loop: one lane per fresh session via `/next-lane`; card Status checkboxes are the queue.
- **Dark mode is the standing default (ui-polish, card `docs/spec/cards/ui-polish-2026-12-11.md`): **dark mode is the standing default** — the theme is ONE class on `<html>`: `.dark` in `index.css` redefines the `--color-*` tokens (unlayered CSS beats Tailwind's layered `@theme` output, so every utility flips with zero `dark:` variants). Rules that hold: **never hard-code surface colors** — `--color-card` is the panel token; `accent-deep` LIGHTENS in dark because it doubles as text color, and primary buttons pair it with `text-paper` (not `text-white`) so contrast holds in both themes. Toggle = sidebar button + `localStorage["clipper.theme"]` + the pre-paint bootstrap script in `index.html` (default dark; without the script there's a white flash TestClient can never see). **GPU page spec (user directive): ALL GPUs in ONE view** — hand-rolled SVG sparklines (30-sample scale mirroring the server ring, nulls skip) over `GET /api/gpu` `history`; no per-GPU or per-metric switching; recharts dep REMOVED. Pins: `tests/test_ui_polish_2026_12_11.py`.
- **P4 root scale (standing):** the SPA pins `html { font-size: 125% }` (operator directive — 100% browser zoom must look like 125% zoom). Consequence: **never use px text utilities** (`text-[11px]` stays small while everything else grows) — rem everywhere; the classic app.css document is NOT affected.
- **Studio-redesign S0 SHIPPED (2026-12-11, branch `studio-redesign-s0`,
  card `docs/spec/cards/studio-redesign-2026-12-11.md`):** user answered D1–D6
  (D3 = uploads IN SCOPE as lane S3U; D2 = this card umbrellas video-editor;
  D4/D5/D6 approved as recommended). **The D1 ban amendment is LAW:** glass
  tokens may carry `backdrop-filter`; the ONE sanctioned gradient is the
  `.glass-sheen` utility (white stops ≤8% alpha); shadows stay hairline-only.
  New primitives in `src/components/bits.tsx`: `GlassPanel` (r2, glass-1),
  `GlassCard` (r1, glass-2), `GlassTabs` (ARIA tablist), `PillInput`; state
  classes `.glass-ctl` (hover/active/selected/disabled) + `.glass-sheen`
  (pointer-events-none specular layer) in `index.css`. **D1 amendment 2 (same
  session, user reference review):** the CONCENTRIC radius law is embedded —
  `.glass-panel` publishes `--glass-outer-r`/`--glass-pad` (`--pad-nest: 12px`),
  `.glass-nested` computes `calc(outer − pad)`; nested media subtract their own
  inset. Backdrop codified as `.glass-surface(-strong)` = blur+saturate with
  `-webkit-` prefix (never a bare backdrop-blur utility). Rim highlight law:
  `box-shadow` allowed ONLY as inset white α≤0.30, zero blur, |offset|≤1px
  (guard whitelist pinned both directions); drop shadows still never. NOT
  adopted from the reference: OpusClip brand colors, drop shadows, radial
  glows, SVG refraction (perf-proof lane if ever). Extension map: aspect
  pills→S4b, caption cycling→S5a/b, score-breakdown tooltip→S3 (real
  sub-scores in `ScoredClip`), publish pills→S7. Token family
  `--color-glass-{1,2}`, `--color-glass-edge{-hi}`, `--blur-glass{-strong}`
  (18/32px), `--radius-r{1,2,3}`/`pill`, `--color-ambient-{a,b}`; dark scope
  re-tunes glass UP in opacity and flips edges to the WHITE side. Dev gallery:
  `#/studio-preview` (`StudioPreviewPage.tsx`). Bans guard amended with the
  sheen whitelist — **scanner traps bite TWICE now: comments mentioning
  "shadow"/"ring" emit banned utilities in tsx files** (build failed on the
  word "ring" once; CSS comments are safe). **Grid lesson:** an implicit CSS
  grid track sizes to its widest min-content child (a `whitespace-nowrap`
  tab strip blew the viewport to 421px at 390px) — always spell out
  `grid-cols-1 sm:grid-cols-2`. Pins: `tests/test_studio_s0_2026_12_11.py`;
  CDP 12/12 both themes. Audit/gap evidence: `docs/spec/studio-audit-2026-12-11.md`.
- **Studio-redesign S1 SHIPPED (2026-12-11, branch `studio-redesign-s1`):** the three-level hierarchy is now on the standing
  shell, **class-level only — zero behaviour change**. Long-lived facts: the
  page backdrop is `--color-env` (light `#eaeff5` / `.dark` `#05070b` —
  NEVER revert the shell root to `bg-paper`); the Level-1 washes are
  FIXED aria-hidden solid layers (`bg-ambient-a/b` + `filter: blur(90/110px)`
  utilities, `-z-10`, static — the D1-amendment form, gradient syntax stays
  banned); sidebar = `bg-glass-1 glass-surface border-glass-edge`; dock +
  handle + toasts = `bg-glass-2 glass-surface-strong border-glass-edge` with
  PILL toasts. Two probe lessons: (1) at the 125% root scale Tailwind width
  utilities mean 20px/rem — `w-80`=400px, `w-16`=80px (CDP assertions must
  use the scaled values); (2) `clipper web` REFUSES a held port and exits —
  a probe can silently run against an older server on that port; seed your
  own instance on a free port. Pins: `tests/test_studio_s1_2026_12_11.py`;
  CDP 13/13 + busy-content dock contrast 5.91:1 (the card's glass-over-busy-
  content risk, measured over a seeded job list).
- **Studio-redesign S2 SHIPPED (2026-12-11, branch `studio-redesign-s2`; S1
  merged to `main` first):** the studio workspace IA is live at
  `#/job/<id>/studio[/<stage>]` (entry: "Open studio →" on the job page).
  Long-lived facts: (1) the envelope `GET /api/ui/jobs/{id}/studio` lives in
  **uimutate.py** and is READ-ONLY — a studio lane that needs a mutation must
  add a mirror + gate entry, never mutate inside the GET; same-helper pins in
  `tests/test_studio_s2_2026_12_11.py` enforce that it keeps calling
  `ro._clip_rail`/`_stage_rows`/`_decorate_job` (R2 drift guard). (2) The
  shared player shell is **`components/VideoPreview.tsx`** — the clip editor
  has NO `<video>` of its own anymore; new stage panels consume VideoPreview,
  never re-open a `<video>` (dist pin enforces). (2b) **S2b phone+glass facts:**
  `GlassTabs` WRAPS below `sm` (`flex-wrap` + `sm:flex-nowrap`) — never put a
  many-chip strip back into a bare `overflow-x-auto` pill on phones (the S2
  defect: 670px in a 228px window); dark-theme glass has ALPHA FLOORS pinned
  in `tests/test_studio_s2b_2026_12_11.py` (ambient-a ≥0.08, ambient-b ≥0.10,
  glass-1 max-channel ≥15, rim ≤0.30) — dark glass reads as glass only when
  the washes give `backdrop-filter` something to blur; do not "calm" those
  alphas back down. Suite 1925/1; CDP phone probes 7/7. (2c) **The `html` element paints
  `var(--color-env)`** (S2c pin) — never remove it: zoomed-out/overscroll
  margins render the browser canvas, and a transparent canvas is WHITE beside
  the dark theme. Suite 1928/1. (2d) **Phone jobs-list facts:** thumb
  strips are `min-w-0 overflow-x-auto` (never an uncontained flex strip —
  landscape thumbs escape the card), job rows STACK below `sm`, and the
  shell/sidebar use **`dvh` not `vh`** (iOS dynamic-toolbar trap). Suite 1934/1. (3) `StudioPage`'s route
  `key` = JOB ID ONLY — stage switches must never remount the page or the
  player unmounts (playback dies; CDP-probed). (4) Stage ids are the card's
  six: `source|discover|candidates|reframe|captions|export`; unknown stage →
  source. (5) The workspace player plays the PROXY via the `/media` route —
  never the data API. Suite 1919/1; CDP 13/13.
- **Studio-redesign S3 SHIPPED (2026-12-11, branch `studio-redesign-s3`):** Experience C. Long-lived
  facts: (1) the clip-row envelope (`_clip_row_json`, uimutate.py) ships
  `weighted_score` + `duration_s` + `platforms` — the gallery reads THESE, never
  fabricates: score badges are **quick-gated** (quick jobs carry 0.0 by
  construction), duration chips fall back to the cut window with an honest
  title, and platform marks render only `posts.POST_PLATFORMS` (yt/tiktok/ig/
  manual — never LinkedIn/FB/X tokens anywhere in SPA source; the bundle pin
  scans for "linkedin"/"twitter" only because React's production banner
  legally contains "Facebook"). (2) Score tone lives in ONE `scoreTone()`
  (JobDetailPage.tsx) — registry pill + gallery badge; never re-inline the
  7.2/5.5 thresholds. (3) The intake pill (`NewJobForm.tsx`) submits through the O0 JSON mirrors (`/api/ui/jobs/new|upload` — classic flash fragments are invisible to fetch()); recipe knobs ride the ONE `sources.parse_job_knobs()`. Detail: the opus-intake card. (4) Phone
  lesson (CDP): Chrome keeps a ~42px floor on an `input`, so a pill row with
  two buttons needs `flex-wrap` + `basis-full` field below `sm` at the 125%
  root scale. (5) Gallery grid uses EXPLICIT cols (`grid-cols-1 sm:grid-cols-2
  xl:grid-cols-3`) — the S0 implicit-grid overflow trap applies to every grid.
  Suite 1941/1; CDP 14/14. Pins: `tests/test_studio_s3_2026_12_11.py`.
- **GPU monitor lane SHIPPED (2026-12-11 session 3r, branch `gpu-monitor-2026-12-11`):** `#/gpu` is now a one-stop monitor — Host CPU/RAM/load/swap panel
  + real per-GPU process tables. Long-lived facts: (1) host telemetry lives in pure
  **`src/clipper/hostmon.py`** (/proc parsers, injectable `proc_root`, NO psutil / no new
  deps — never add one for this); cpu_pct is a DELTA between cache-miss samples (first
  poll = honest null). (2) `/api/gpu` envelope: `host`, `host_history`
  ([ts, cpu_pct, mem_used_mib] ×30) and per-process `user`/`cmdline` are WEB-LAYER keys —
  the models (`GpuSnapshot`) stay untouched; enrich by COPY, never mutate the cached
  payload. (3) Dead/unreadable pids render honest nulls ("—"), never blanks or zeros.
  (4) glass-2 (level-3: dock/toasts/tabs/pills) alphas eased to 0.76 light / 0.82 dark
  per user ask — the S2b alpha floors pin glass-1/washes/rim, NOT glass-2. Pins:
  `tests/test_gpu_monitor_2026_12_11.py`.
- **P5d GPU-page occupancy SHIPPED (2026-12-12 session 6, branch `multigpu-p5d-2026-12-12`):**
  long-lived facts: (1) attribution lives in pure **`src/clipper/occupancy.py`** — never
  re-implement the stage→GPU map in a route/component; the ONLY vocabulary is
  `worker.GPU0_COMPUTE_STAGES` + `cfg.llm.gpu_index` + `cfg.render.gpu_indices` (the whole
  per-clip spread pool — never one invented index; render workers are NOT per-GPU threads),
  fine→coarse via `worker_plan.ALL_STAGE_SPECS`. (2) `/api/gpu` gained an additive
  `occupancy` `{jobs, gpu0_lock_held}` field — computed PER REQUEST, never cached with the
  1 s driver snapshot; `null` only on collection failure, idle = `jobs: []` (quiet panel).
  (3) Liveness = flock-is-truth (`job_lock_held`, single-mode `worker_lock_held` + exactly
  one running row); stranded rows render "stale — no run lock held"; m14-2 `progress.json`
  rides ONLY on a stage match. Pins: `tests/test_gpu_occupancy_p5d_2026_12_12.py`.
  (4) Smoke-seed lesson: seed DB rows AFTER `create_app` — seeding before trips the startup
  `reconcile_orphaned_runs` (correct behavior, wrong order in the harness).
- **Social O1 post-to-all SHIPPED (2026-12-12 session 7, branch `social-o1-post-to-all`):**
  long-lived facts: (1) bulk posting = ONE delegation-only shared half
  **`posts.enqueue_all_post`** — never re-implement enqueue rules in a route;
  clip-level eligibility is checked ONCE up front (one 422, zero rows) via the
  pure `posting.is_eligible`, then the UNCHANGED `post_worker.enqueue` +
  `process_due` per platform. (2) The UNIQUE (clip, platform) guard makes
  re-clicks SAFE no-ops reported `skipped` (pre-read shapes the response only;
  enforcement stays inside `enqueue`; lost race → `error` verbatim). (3)
  `posting.format_warning` is pure + LANDSCAPE-ONLY (Y2 lesson: YouTube files
  16:9 as a regular video) — `None` for every other format (zero-is-valid),
  rendered as a `TriangleAlert` banner, NEVER blocking. (4) Mirror
  `POST /api/ui/clips/{id}/post-all` (form body like every /api/ui mutation);
  bulk LIVE reuses the m10-3 two-step (`live_confirm == clip_id`), fails
  CLOSED; post-lock contention = honest "queued, processing deferred".
  Individual per-platform controls are user-required — bulk is strictly
  additive. Pins: `tests/test_social_o1_2026_12_12.py`.
- **S3U upload backend:** `POST /jobs/upload` (`web/uploads.py`); the SPA posts multipart to the JSON mirror `/api/ui/jobs/upload` (O0). Reuse `sources.parse_job_knobs()` for any intake form.

## Anti-bloat rule (user directive 2026-12-16)
This file is EDIT-IN-PLACE state — never append dated "SHIPPED" lane blocks (that is how it
reached 140 KB). Lane detail lives in its card (`docs/spec/cards/*.md`); session detail in
`AGENTS.md`. Change a line here only when a DURABLE fact changes.

## Durable lane facts (compact map — the cards carry the full stories)
- **Phase SP design overhaul (card `docs/spec/cards/sources-polish-2026-12-16.md`, audit
  `docs/spec/design-audit-2026-12-16.md`):** framer-motion ^15 INSTALLED (SP-8) — motion tokens
  live in pure `lib/motion.ts` (DUR_SLIDE 0.25 / DUR_MICRO 0.15 / STAGGER 0.03 + shared
  compositor-only variants, zero imports) and `MotionConfig reducedMotion="user"` wraps the App
  root; the framer import sites are `App.tsx` + `components/NavDrawer.tsx` (fence-pinned —
  consumers extend the allowlist in-lane); the shell verdict
  D-SHAFT-1 SHIPPED in SP-5 — left rail RETIRED (`Sidebar.tsx` deleted; collapse key +
  `transition-[width]` dead), `NavDrawer.tsx` = the ONE right-edge click drawer (w-72
  max-w-[85vw], both breakpoints, scrim/Esc/focus-trap) + top-right `nav-trigger` + mutual
  exclusion with the now-CONTROLLED ActivityDock (Shell owns both states); 120fps law =
  compositor-only props app-wide; button work SHIPPED in SP-6 — ONE shared
  `components/GlassButton.tsx` primitive (audit §1.1 taxonomy as `variant`, label
  hover-nudge via `group-hover:translate-x-0.5`, `active` = in-primitive state SWAP,
  NO framer). SP-11 SHIPPED 2026-12-17: the REST of the census migrated — 82 sites → the
  primitive across 21 files; accent-FILL is DEAD (survivors ride `variant="primary"`);
  per-file `btnCls`/`btnPrimary` constants retired; `tests/test_sp11_button_sweep_2026_12_17.py`
  fences a 28-file per-file raw-`<button>` KEEP table — a NEW raw `<button>` in a census file
  FAILS the pin: new action buttons ride GlassButton (or extend the table with a card verdict);
  documented keeps = domain grammar (Studio rail, SourceControls transport, GlassTabs, nav
  grammar, warn-bordered write ×2, ExportStage `anchorCls` anchors, etc.). Motion showcases
  SHIPPED SP-9/SP-10: grid/list items are
  FRAMER items — `gridItemVariants` in `lib/motion.ts` (the retired hand-rolled leaving pair
  verbatim) + `layout` + `forwardRef` onto the motion element + `AnimatePresence
  mode="popLayout"` over `relative` containers (JobRow/ProjectCard/SourceCard carry
  `data-role="grid-item"` — ProjectCard's role is a token list, probe `[data-role~=...]`);
  hand-rolled `leaving` pairs + `transition-all` are DEAD — new lists with exits use this
  vocabulary, never a timer. CDP: a one-shot `Page.javascriptDialogOpening` listener HANGS
  the second confirm — auto-accept permanently. Census tables in the audit are
  the discovery — implementation lanes add to them in-lane, never re-derive. CDP note: full
  chromium won't boot on this box — playwright `chrome-headless-shell` + `--no-sandbox`; the
  O1 roadmap-word scan is comment-inclusive (dodge "translate" in UI comments).
- **Studio stages:** source (glass control bar SX-5; audio = companion `<audio>` glued to the
  video clock, UX-2/T2A-1 — M1 proxy stays `-an`; T3 ambient video-behind-glass, NO-blur recipe
  only, perf-fenced) · discover (honest EVAL-PENDING panel — S6a eval is user-gated GPU work) ·
  candidates (registry inside the studio, navigation-only) · reframe (format mirror + batch
  apply + manual crop G1–G5 + subject pick UR-4a/b; YOLO model IS installed at
  `<data>/models/yolo11n.onnx` — layout auto-constructs the detector from file presence).
  **CF-3: the pick-subject mode toggle is NEVER candidates-gated** (`disabled={busy !== null}`);
  `SubjectPickPanel` is a THREE-STATE honest machine keyed on `region.candidates` — non-empty =
  the picker, `[]` = "detector ran, found nothing", `null` = "has not run"; both empty states
  carry `data-role="subject-pick-empty"` + a re-run button riding the EXISTING clip-level
  relayout mirror (`POST /api/ui/clips/{id}/rerender` `{relayout:"true"}` — no new endpoint);
  the open button's old `hasPreview` gate + "run the pipeline first" tooltip are DEAD
  (selection is timeline data, not pixels) ·
  **CF-4 (2026-12-18): the ONE-PLAYER law binds the reframe flow** — StudioPage mounts the
  ONLY interactive `<video>` and an additive child host `div[data-role="player-editor-host"]`
  (`pointer-events-none absolute inset-0`, ref-callback state `editorHost`) + intrinsic dims
  via `onLoadedMetadata` (`videoDims`); ReframeStage/ManualCropPanel/SubjectPickPanel mount NO
  `VideoPreview` — the stage's CSS crop-approximation figure is DEAD, and the editors
  `createPortal` their interactive overlays (crop window/scrims, candidate boxes, drag
  surface) into the host, threaded `editorHost`/`videoDims` through ReframeStage. Overlays may
  CONTROL the workspace player, never mount their own (audit D-CF-0b). Overlay %-geometry maps
  1:1 because the workspace video fills its 16:9 box (the TrackingBoundary discipline).
  Boundary lift falls back to `env.tracking_overlay` when candidates exist WITHOUT a region
  track (D-CF-4-4) — subject boxes ride the player on those clips too ·
  **CF-5 (2026-12-18): ONE editor per clip, and it lives in the studio** —
  `pages/ClipEditorPage.tsx` is DELETED; the bare `#/clip/<id>` route renders
  `components/ClipRedirect.tsx`, an honest shim over the existing `/editor` envelope + the
  FROZEN `studionav.clipDestination` law (rendered → export, unrendered → reframe); unknown
  clip → the old editor's error treatment + `#/projects`; `#/clip/<id>/posting` never reaches
  it (R4 precedence). ReframeStage owns the trim fold (`components/TrimTrack.tsx` — M15 law,
  over `/trim`, playhead = SOURCE seconds) + a collapsed "coarse framing" disclosure over
  `/layout` that CARRIES the clip's current font + hidden `safe_zone_platform` (the merge
  law — a partial body would clear the caption layer). JobDetailPage is MANAGEMENT ONLY;
  links to `#/clip/<id>` are dead-except-the-shim (only HomePage's recent-clips strip and
  the shim itself may emit them). ·
  **CF-6 (2026-12-18): detection honesty trio + honest reframe notes** — the studio
  envelope's region rows and the editor envelope carry three ADDITIVE optional fields:
  `face_track_count` / `gpu_fallback` / `detector` (from `ClipLayoutArtifact` + the
  layout artifact; legacy rows parse as None/False and stay honest — no migration).
  `ReframeStage` renders two conditional notes off them: `data-role="reframe-zero-track-note"`
  (detector ran and found no subject — rides the CF-3 three-state machine, re-run button
  via the EXISTING clip-level relayout mirror) and `reframe-gpu-fallback-note` (layout ran
  on CPU after a GPU failure). Healthy clips render NO notes (silence stays silent). Zero
  new endpoints; the threshold knob ships in the CF-5 framing disclosure.
  captions (S5a/b; the burn engine consumes ONLY font/size/margins/max_words/max_chars/max_lines)
  · export (S7 — download/post/re-render/QC over existing mirrors).
- **Manual clipping:** multi-range chip queue (SU-2 — commit logic reads a REF mirror, never the
  state closure); ANY length is valid (CF-1 killed the 30–180 s fence — the only backstop is the
  sub-click drag law); window→clip via the V0 `clip-from-window` mirror; "Generate transcript"
  action (SU-1 button, `lib/runview.ts` is the ONE state→view vocabulary) fires the CF-2
  transcript-only mirror `POST /api/ui/jobs/{id}/transcribe` (`stop_after="transcribe"` — the job
  returns to `queued`; NOT the /run|/rerun mirrors, which stay knob-free); layout picker on
  auto-clip (SU-3 — `lib/formats.ts` drift-fenced vs `sources._FORMAT_VALUES` BOTH directions).
- **Sources vault (SX-1…4 + session-47):** `sources` table (migration v10) + `jobs.source_id`;
  URL import/upload → durable tasks → M1 ingest (content-hash dedupe); source cards start jobs
  (Auto-clip / Manual — SP-1 renamed the hand button from "Make clips
  by hand"; `mode:quick` payload unchanged); premium bulk delete w/ reference guards; Home Download button
  posts to the import mirror (no job).
- **Copy/toasts:** `lib/humancopy.ts` at the Toaster chokepoint (human sentences; raw engine
  strings in a details disclosure); ActivityDock keeps raw. Server wire stays byte-identical.
- **Hook overlay: REMOVED end-to-end** (M7i-1 + SX-6) — `hook_overlay` is `str | None` metadata
  that never renders; the invisible M5 hook SCORING axis stays (steers selection only).
- **Posting:** YouTube LIVE-proven (SnipSync channel; m10-10 private-by-default;
  `posting.timeout_s: 600`); tiktok/instagram adapters exist but LIVE proofs need user
  credentials; post-to-all + per-platform controls; outbox overrides ride `PostingOverrides`.
- **GPU page:** all-GPUs one view, server-side 30-sample history, host stats, occupancy panel,
  visible process labels (`label` on every process row).
