---
name: clipper-ui
description: Use for any work on the clipper QC dashboard / web surface in /home/rbilal/clipper — the React SPA (`/ui`, `web/ui/`) is the entire UI since UI-retirement T1a (2026-12-12); only login + error pages remain server-rendered (FastAPI + Jinja2). Defines the route→service layering, lock rules, the design system (canonical source in /home/rbilal/skills/awesome-design-md, installed as the `awesome-design` PI skill), the SPA/JSON-mirror contract map, and test patterns. Backed by the installed `ui-ux-pro-max` search skill for UX/stack guidance.
---

# Clipper UI skill (web surface — M9f/M9g/M10d + M9h redesign)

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

## Map (all under `/home/rbilal/clipper/src/clipper/web/`)

- `app.py::create_app(cfg, assets_dir=None)` — factory. Inject `assets_dir` in tests. **Per-request DB connections — deliberate (WAL readers never block the CLI writer); do not "fix" to shared.**
- `routes.py` — ALL M9 GET pages. GET routes are FROZEN for mutations (add lane files). Exposes to templates: `locks`, page contexts below.
- `mutations.py` — M9g POST lane → `qc_edits.py` under `worker.lock`.
- `posts.py` — M10d posting lane (SIBLING to mutations) → `post_worker` under `data/run/post.lock` — **NEVER `worker.lock`**. Dry-run default; LIVE = typed clip_id; `posts.redact()` on all errors. **M10x (2026-12-10): `UNIMPLEMENTED_NOW = ()` — tiktok/instagram now have LIVE adapters; the template's "(v1: not implemented — fails closed)" option suffix is a dead-code hook. Missing credentials surface as `blocked: credentials: ...` from the adapter. Y2 went LIVE 2026-12-10 (two real private uploads on the SnipSync channel). **O2 BACKLOG CLOSED 2026-12-12 (session 8, loop lane C4): the posting sheet carries optional title/description override fields (`data-role="override-title"/"override-description"`; placeholders = the resolved payload truth) that ride the m10-13 channel through BOTH enqueue mirrors (`enqueue_post`/`enqueue_all_post` parse once, strip, empty = no override); `#/posts` gained the headline count line (`data-role="outbox-counts"`, hidden when empty) + published-row external links via `platform_post_id` (http(s) only); the sheet keeps exactly ONE primary (bulk dry-run demoted). D-O2-1…4 in the card; pins `tests/test_social_o2_2026_12_12.py`.**
- Services (NOT web — keep out of `web/`): `qc_edits.py`, `post_worker.py`, `posting.py`, `overrides.py`, `rerender.py`.
- Context map (Jinja vars):
  - `/` jobs: `jobs` (job_id, state, source_path, client, niche, created_at, clip_count, rail[rail rows have `rendered`]), `locks`
  - `/jobs/{id}`: `job`, `report`, `stages` (name/done/fines[name,state]), `clips` (rows: `plan`, `status`, `render`, `rendered`, `latest_version`, `version_count`, `effective_cut(_error)`, `forced(+reason)`), `registry`(available/note/rows), `gate`, `styles[{id,label}]`, `fonts[]`, `safe_zone_names[]`, `locks`, `relative(λ)`
  - `/clips/{id}`: `clip`, `job_id`, `plan`, `render`, `rendered`, `layout`, `history`, `provenance`, `effective_cut(_error)`, `video_src`, `thumbnail_src`, `app_config_summary`, `clip_order[]`, `styles`, `fonts`, `safe_zone_names`, `sentences`, `preview_reason`, `locks`, `relative(λ)`
  - `/candidates/{job_id}`: `job`, `registry`
  - `/posts`: `records`, `states[8]`, `redacted_marker`, `postlocks`
  - `/clips/{id}/posting`: `clip_id, job_id, plan, job_state, eligible, reasons[], posts[], payload, payload_media_path, platforms[], unimplemented_now[], redacted_marker, postlocks`
  - **Media convention (fixed, templates may build URLs directly)**: `/media/jobs/{job_id}/clips/{clip_id}/{final.mp4|thumbnail.jpg}` — `safe_join` rejects traversal; `FileResponse` → 206 Range. Thumbnails may 404 → templates use `onerror` to drop the `<img>` (keep a designed fallback).
- Static: `static/htmx.min.js` (vendored v1.9.12 — NOT a pip dep, never CDN), `static/mutations.js`, `static/app.css` (design system above), `static/pipewrap.js` (2026-12-07: nav pipeline-activity widget — polls `GET /api/status` 2.5 s open/hover-gated, silent degradation; loaded in `base.html`).
- **New lanes (2026-12-08/09, Quiet Dashboard redesign):** `web/tabs.py` (job-page tab panels, `partials/jobtabs/{job_id}/{tab}`), `web/queue.py` (durable task supervisor + Activity tray routes `GET /partials/tasks`, `POST /tasks/{id}/cancel`), `static/jobtabs.js`, `static/jobgroups.js` (attention grouping), `static/viewmode.js` (desktop/phone toggle), `static/livepoll.js` (sig-gated polling + wake-on-visible). The tray partial `partials/tasktray.html` (`#tasktray`) renders on EVERY page (in `base.html` after `#flash`) and self-polls every 2.5 s.

**2026-12-07 component-layer redesign (BINDS every template we touch):** templates carry **ZERO inline `style="` attributes** (was 118). Reusable Jinja macros live in `templates/partials/_ui.html`: `crumbs(items)`, `badge(text, cls, title)`, `kv(label, value, title)`, `sechead(kicker, title, aside)`, `metastrip([(label, value, dd_class)])`, `stat(value, label, tone)`, `ovrpanel(action, current, note, fields, hint, after)` (the ONE per-job override panel — gate/ASR/future knobs are field specs, not copy-paste), `posttable(records, ids)` (shared outbox table for /posts + clip posting). Conventions: markup-bearing params are passed as CAPTURED blocks (`{% set x %}…{% endset %}` — Jinja marks those Markup, no `|safe` on data ever); plain-text params stay escaped. Structural one-offs get a class in the `COMPONENT LAYER` section of `app.css` (utility scale lives there: `.num .nowrap .small .wide .stack .subnote .bigval .strongnum .col-narrow .col-wide` — those are the ONLY permitted magic values). Layout rules added: jobs page is content-first (stats strip → job list → collapsed new-job `<details>`; the create-form only leads in the zero state), job/clip heads use `.pagetitle` (id + badges) + `.metastrip` definition tiles instead of prose "·" lines, postframe shows the REAL export thumbnail (gradient is the `.noimg` onerror fallback). Radius scale is strictly 4/6/8 (`--r/--r2/--r3`) — 9/10/12px ad-hoc radii were removed. `#flash` width now matches `main` (1440/40). New templates/pages MUST import from `_ui.html` rather than hand-rolling headers/badges/tables.

**2026-12-07 dashboard controls (added this session — user audit):** `POST /jobs/{id}/stop` (STOP RUN — stage-boundary halt; honest NO-OP flash when idle; job ends `failed` "stopped by user…", RE-RUN resumes), `POST /api/shutdown` (nav "exit ↗" + `clipper web --stop --port N`; SIGINT via `threading.Timer(0.4)` after response flush), `GET /api/status` (busy + jobs + states + failures), `POST /jobs/{id}/gate-override` (writes **`gate_override.json` in the JOB DIR** — job-scoped, never global config; empty form → 400) + `POST /jobs/{id}/reselect` (resets exactly `selection`+`clip_plans` to pending — layout/render stay cached per-clip — + enqueues **retry=True** (RE-RUN semantics: failed rows reset too) → 200+`HX-Redirect`). Gate panel = editable inputs (weighted/hook/self_contained/target_count) + read-only scoring weights, fed by `routes._gate_view()` (defaults + `gate_override.json` merge). `stages/select.py::_apply_gate_override()` honors it at run start (validated `model_copy`, summary records the applied gate). `jobdetail_head.html` GAINS the STOP button (shown on `running`). Press feedback is a STANDARD: `button:active` scale + `button.htmx-requesting` spinner (HTMX sets the marker itself) — every action button MUST show sending-state + result lands in `#flash`/`#batch-diff` which auto-`scrollIntoView` (`htmx:afterSwap` hook in `mutations.js`). `prefers-reduced-motion` honored. See clipper-project skill 2026-12-07 entry for tests (`tests/test_web_controls_2026.py`).

**2026-12-07 late-evening audit additions:** `POST /jobs/{id}/asr-override` (M3d — writes `asr_override.json` in the JOB DIR; empty→400; beam 1–10; transcribe stage honors it on the next run) + TRANSCRIBE panel on `job_detail.html` (fed by `routes._asr_view()` — same shape as `_gate_view`: defaults + override merge + `overridden`/`summary`). Pipewrap rows are now `<a class="pipe-row" href="/jobs/{id}">` deep links (hover `#14151a`, focus-visible ring). Success flashes use `_flash_ok()` (green `.flash-ok`, same `#flash` retarget contract) — NEW mutations should use it, not `_flash(msg, 200)`.

## Non-negotiable layering

```
HTML (jinja + htmx) → route (parse, lock, delegate, map errors) →
service (validate BEFORE write, snapshot, persist) →
stage/adapter (NO new ffmpeg/LLM by a UI feature — reuse the rerender path)
```
- Routes never parse caption/layout semantics; services never know HTTP.
- Every mutation under exactly ONE lane lock; contended → 409 w/ holder PID. Never spawn/self-lock.
- Batch = `batch_preview` (zero writes) → `batch_apply` (snapshot FIRST). Keep that way.

## HTMX response contract (uniform)

| Outcome | Response |
|---|---|
| Success | `200` + `HX-Redirect: <path>` (or fragment swap) |
| Validation | `422` + `HX-Retarget: #flash` + message |
| Lock/conflict | `409` + `HX-Retarget: #flash` + holder identity |
| Missing | `404` + `HX-Retarget: #flash` |

Failure fragments are `<p class="flash-err">…</p>` rendered into `<div id="flash">` (the page stays; never a 500; form values preserved). Success flashes use the SAME slot with `class="flash-ok"` (green edges via `#flash .flash-ok`; the error-box selector is `#flash > p`, so `.flash-ok` inside `<p>` inherits the box but overrides the color).

**Confirm/poll rules (2026-12-07 frontend audit — browser-verified, pinned by `tests/test_frontend_audit_2026_12_07.py`):**
- **Destructive confirms go through htmx-native `hx-confirm`** — NEVER an inline `onclick="return false"` hack: htmx ignores `defaultPrevented` on clicks (playwright + vendored htmx 1.9.12 proved a cancelled `confirm()` still fired the POST).
- **Never put `hx-push-url` on a polled fragment** (e.g. `#rundetail`/`#joblist` 2.5 s polls) — htmx pushes every poll response onto history; BACK then lands on a raw fragment.
- The `#rundetail` self-poll swap must preserve focus: `mutations.js` records the active element id on `htmx:beforeSwap` and restores it on `htmx:afterSwap` — keep the `id`s stable.

## JS DOM contract — `mutations.js` (plain JS, no deps; it BUILDS the edit UI)

Templates MUST keep providing: `#flash`; `#clips[data-clip-order]` with first-descendant `[data-clip]` (j/k nav); `#edit` section carrying `data-clip/job/clip-order/plan/resolved/styles/fonts/safe-zones/sentences/preview-reason/thumbnail`; **`#edit-forms` and `#css-stage > #css-preview` INSIDE `#edit`** (JS injects the Status/trim/caption/style/render/preview forms into `#edit-forms`); `#batch[data-styles][data-safe-zones]` with `#batch-fields`, `#batch-diff`, `#batch-hint`, `#batch-pending`, `#batch-form`, `.batch-sel` checkboxes (`hx-include=".batch-sel"`).
Class hooks its markup relies on: `.editor`, `.caption-form`, `.layout-form`, `.sents li[data-start][data-end]` + `[data-bind]`, `[data-reset-caption]`, `.hint`, `.row`, `.batch-fields`. Restyle via CSS only — do not edit its structure without re-running its test surface. Keyboard: j/k navigate `data-clip-order`, a/x/r = approve/reject/rerender (inert inside form fields AND while a POST is in flight — `postBusy` guard; the inert-tag exclusion is INPUT/TEXTAREA/SELECT/ISINDEX/contentEditable, **not BUTTON** — a click on any button used to kill the shortcuts for the rest of the session). Key matching is case-insensitive (`e.key.toLowerCase()`).

**2026-12-07 QoL pass (mutations.js):** keyboard a/x/r failures render the server fragment into `#flash` (NEVER `alert(rawHtml)` — 409/422 bodies are fragments) and `#flash` auto-clears after 10 s (one shared timer, `window.__clipFlashTimer`). On the JOB page (`#clips`, no `#edit`) j/k moves the `data-current` rail selection + scrolls the card into view (styled via `.clipcard[data-current]`); on the CLIP page j/k keeps next/prev navigation. QoL hooks templates must keep: `[data-copy]` copy-id buttons (job/clip heads — `.copybtn`) and `<b id="batch-count">` in the clips sechead aside (live `.batch-sel:checked` counter fed by a delegated change listener).
Data attributes with JSON use Jinja `tojson` + single-quote attributes (escapes `'` `"` `<` `>` — adversarial round-trip test required for any NEW JSON attribute).

**2026-12-07 editor redesign ("spec-sheet" controls):** the knob wall is now typed controls built by `mutations.js` — `.knob` rows (head: label · resolved hint · per-knob `×` reset) committing through a **hidden input that keeps the ORIGINAL field name** (`""` = inherit; the form payload and server contract are byte-identical). Numeric knobs = slider + number readout + `.ghost` marker at the resolved (inherited) value (set by `setGhost()` from `data-resolved`); bools/burn_in = `.seg` segmented buttons (`aria-pressed`, `data-v`); colors = native swatch ↔ ASS `&HBBGGRR&` (UPPERCASE on write) via `assToHex`/`hexToAss`; font/style/platform = styled selects. Every control dispatches `input` on its form so the tier-1 preview + dirty tracking react unchanged. **Trim is a timeline**: `.trimtrack` (sentence `.sentblock`s over a padded window, out-of-window ones get `.out`), `.trimwin` + draggable `.trimh-s/.trimh-e` handles (pointer capture + arrow keys ±0.5 s / shift ±5 s, `role="slider"`), live `.trim-s/.trim-e/.trim-len` readouts, `.trimwarn` at the 15–75 s gate, and a `.scrubrow` scrubber over the current render labelled in source time. Sections are `.edsec`; `.edsec.dirty` (added on any `input`, cleared by `htmx:afterRequest` success) dots the heading and promotes its submit button. Contract additions: `.trim-form`, `.knobgrid`, `[data-key]` on `.knob`; `knob._commit(val)` is the programmatic setter used by reset-all. Verified with playwright-core + cached headless chromium (`~/.cache/ms-playwright/chromium_headless_shell-*`, `npm i playwright-core` in /tmp) — 25 interaction assertions + layout audit; keep that harness pattern for any future editor change.

## 2026-12-09 Quiet Dashboard redesign (R1–R5 — binds all future UI work)
Card: `docs/spec/cards/redesign-2026-12-09.md` (R1–R5 built; R5 awaiting user acceptance). IA + motion, zero new deps:
- **Job page is TABBED** (`web/tabs.py`, `static/jobtabs.js`): content split into tab panels served from `partials/jobtabs/{job_id}/{tab}` — scrollHeight 8409→2059 px (−76%). Panels are toggled, never removed; GET routes in `routes.py` stay frozen (new lane file only).
- **Jobs list groups by attention** (`static/jobgroups.js`): needs-attention (awaiting_qc/failed/running/queued) on top; single-pass `_jobs_rows` server-side.
- **Clip page is an accordion** (in `mutations.js`): 5707→2789 px (−51%).
- **Activity tray** (`#tasktray`): every page carries it; per-status dot, progress text, job/clip links, cancel button on `queued` rows only. CSS: `#tasktray` matches `main` width (max-width 1440px, padding 0 40px; `0 14px` @≤560px) — it sits OUTSIDE `<main>` so it needs the same box or buttons overflow.
- **Motion discipline (R5):** functional animations ONLY, ≤150 ms, `prefers-reduced-motion` → instant; NO `animation-delay` in `app.css` (test-pinned); no decorative stagger. Every animation must answer "what changed and is it alive?" (tab enter 120 ms opacity+translateY, stage ✓ 150 ms pulse, accordion 120 ms opacity, sig-gated change-flash).
- **livepoll `data-sig` PLAIN-TEXT rule:** sig values in polled partials must be plain text (`{id}:{status}:{progress};…`, or sha1 hex) — Jinja HTML-escapes JSON quotes to `&#34;` and livepoll compares raw response text, so JSON silently breaks the swap gate (real shipped bug, caught by CDP browser check). Progress belongs in the sig; an idle poll must cause zero DOM churn.
- **No-JS resilience:** JS-only visibility rules scope under `html.js`; never `hidden` in markup. Q3/Q4-style form controls stay plain radios/forms with zero JS.

## 2026-12-10 UI audit U1–U7 (branch `ui-redesign-2026-12-10` — binds all future UI work)
Audit + implementation log: `docs/spec/cards/ui-audit-2026-12-10.md` §12. Long-lived facts:
- **Error contract (`web/app.py::install_error_pages`, after `hardening.install`):** one handler, three clients — HTML navigation → `error.html` (extends base.html; real status code, never a fake 200); htmx request → `partials/_ui.html::flash` fragment + `HX-Retarget: #flash`; everything else → JSON `{"detail": …}`. Unhandled → generic designed 500 (no raw exception text). Gate rejections still short-circuit BEFORE this handler (`X-Clipper-Gate` contract, test-pinned in `test_hardening_2026_12_07.py`). `_clip_detail` with missing `clip_plans.json` → designed 404 naming the artifact (old AttributeError-500 wart CLOSED).
- **`.clipacts` persistent action bar** (`partials/jobdetail_clips.html`, under the clip video): approve/reject/re-render/posting post the SAME routes as the `#edit` forms with `hx-swap="none"`; approve is `button.primary` only while `pending_qc`. Never duplicate form control NAMES into it carelessly (name==API) — it deliberately carries no inputs except `reprocess`'s checkbox-less POST.
- **Landmarks/a11y:** `<a class="skip">` → `<nav class="navgroup" aria-label="primary">` (the old `nav#tabs` id is for the JOB TABSTRIP — primary nav is `navgroup`); `<main id="main">`; page titles are `<h1 class="pagetitle">` (global `h1` CSS neutralized to inherit `--body`/16px/400 — do NOT reintroduce `color: var(--text)` on h1, it breaks every page head); job tabpanels are `role="tabpanel"` + `id="tabpanel-*"` matching `aria-controls` (R2 pin test now asserts the attribute contract, not exact tags).
- **Exit button:** `#quitbtn` is an htmx `<button class="navlink navexit">` (`hx-post /api/shutdown`, `hx-confirm`, `hx-target #flash`) — **the app has ZERO inline event handlers; a test fence enforces it app-wide (`tests/test_exit_u6_2026_12_10.py`). Keep it that way.**
- **Type scale:** no half-pixel font sizes (test fence `tests/test_type_scale_u7_2026_12_10.py`); integer scale {10–18, 20, 24, 30, 40} + display clamps; `.mono`'s `0.9em` relative sizing is intentional.
- **Settings folds:** format/gate/ASR live in `<details class="auditgroup setfold">` with one-line value summaries; Settings is pure per-job config (batch-apply moved to the clips-tab inspector — see below); Settings itself carries NO `.primary` (neutral writes). Job-card delete is ghost-until-hover (CSS-only; `hx-confirm` untouched).
- **Copy rule:** user-facing copy is human language — spec codes (M9e/Q4/m3d/`cfg.asr`/`pipeline.stages.*`) and internal jargon ("gate 1/2", "batch diff") never appear as visible text. New UI copy: say what happens, not what the spec calls it.

## 2026-12-10 Studio overhaul V1–V4 (branch `ui-redesign-2026-12-10` — binds all future UI work)
Card: `docs/spec/cards/studio-overhaul-2026-12-10.md`. Long-lived facts:
- **App shell:** `.shell` grid = 240px `<aside class="sidebar">` (brand / `navgroup sbnav` Jobs+Outbox with badge counts / `.sbrec` recent jobs / `.sbstatus` worker+queue+`#quitbtn`) + compact `<header class="tophead">` with `{% block crumbbar %}`. 64px icon rail ≤1100px, phone top-strip ≤760px — CSS-only, no-JS resilient. Sidebar context = lazy Jinja global `shell()` in routes.py (`_shell_context`). Tokens: `--bg #09090b`, `--panel #111114`, `--line #1f1f23`; `--mono` = JetBrains Mono first (Inter/JBM via non-blocking font load).
- **Job head:** H1 = `pretty_title(source_path)` clean video title; `.jobmeta` sub-row (short-id copy `data-copy`, `YT · <id>`, niche, `_ago()` relative time); Delete lives in a `.ovmenu` `<details>`; `Complete QC` is `a.primary.qccta`. `_decorate_job()` adds `title`/`yt_id`/`ago` to the job dict.
- **Pipeline pill:** `.pipecard` `<details>` — one-line status summary, server-side `open` ONLY when a fine stage failed; stepper `data-k="step:*"` contract unchanged.
- **Registry vocabulary (`partials/_ui.html` macros — reuse, don't re-render raw values):** `ts(sec)` MM:SS timecodes, `candbadge(job_id, cand_id)` → `#c0117-0119` (full id in hover `title`), `scorepill(weighted)` (≥7.2 emerald / ≥5.5 amber / gray). Filter chips = `static/registry.js` enhancement (`.reg-hide` rows; chips hidden via `html:not(.js)` gate).
- **Style inspector (V4):** `<aside id="batch" class="inspector">` in `partials/batchinspector.html` is a PAGE-LEVEL sibling of `#tabpanel-clips` inside `.clipsplit` (340px sticky rail, stacks ≤1200px) — **never put it inside a polled partial** (the `#clips` outerHTML swap would wipe knob wiring). `buildBatch` groups knobs into `<details class="inspgrp">` inside `#batch-fields` (serialization + `hx-include=".batch-sel"` + wireKnobs untouched). Tab-hide gate: `html.js #tabpanel-clips:not(.on) ~ .inspector` — **jobtabs.js toggles the `.on` class, NOT the `hidden` attribute** (live probe caught this; don't write `[hidden]` gates for job tabs). Selection mirror: `updateBatchCount()` also fills `#batch-mcount`.
- **Test fences added:** `test_shell_v1`, `test_jobhead_v2`, `test_registry_v3`, `test_inspector_v4` (all `*_2026_12_10.py`).

## 2026-12-10 GPU monitor + roles W1–W4 (branch `gpu-roles-2026-12-10` — binds all future UI work)
Card: `docs/spec/cards/gpu-roles-2026-12-10.md` (§Security S1–S7 binds every lane). Long-lived facts:
- **htmx is 1.9.12 — TWO traps every dynamic-UI lane must know:** (1) it has NO DOM auto-observer (2.0 feature) — forms/buttons built by JS need `htmx.process(el)` or they're dead; (2) it NEVER swaps non-2xx bodies — the app-wide `static/hxflash.js` re-surfaces the server-escaped flash fragment's TEXT via textContent on `htmx:responseError` (loaded in base.html; auth.js keeps the 401→/login handler).
- **Admin gate:** `authsec.is_admin(app, request)` — auth OFF → True (loopback dev parity, S6); auth ON → fresh DB role read per request (never cached, S1). Jinja global `is_admin(request)` (registered in app.py) drives the sidebar GPU/Users links — cosmetic only; routes gate server-side (403 via the U1 error contract).
- **Identity chip:** `.sbuser`/`.sbuname`/`.sburule` in base.html sidebar, rendered per request from `request.state.clipper_user` (set by the authsec middleware) + `is_admin(request)`.
- **GPU surface:** `templates/gpu.html` shell + `static/gpumon.js` — cards built ONCE (never rebuilt per poll — would clobber the watts input), numbers/sparklines updated via textContent/replaceChildren; hand-rolled SVG polyline sparklines (no chart lib — no-new-deps); driver strings ONLY via textContent (S5 test-pinned: no `.innerHTML`/`insertAdjacentHTML`/`outerHTML` sinks). `/api/gpu` JSON error contract = `{"error": driver text}` at 503. **Stateless charts (downloads-gpuhist G1/G2, 2026-12-10):** history is SERVER-side — per-uuid `deque(maxlen=30)` in `web/gpu.py` appended only inside the 1s-cache-miss path; the envelope carries `history: {uuid: [[ts,util,mem,power,temp,fan],…]}`; gpumon.js swaps it in before render (full chart on first paint after refresh/tab-switch); null points SKIP (never fake-zero).
- **Downloads (D1/D2, 2026-12-10):** `.dlbtn` ghost anchor = 40px touch target; clip bar anchor is rendered-only and never the `.primary` slot; href = `{{ video_src }}?download=1` + `download` attr. Server: `/media?download=1` sends attachment with a SERVER-DERIVED filename only (`<pretty-title>-clipNN.mp4` / `<title>-source.mp4` / sanitized basename) — never a user-supplied name param. Poll-proof flags (like `has_proxy`) must be added to BOTH `_head_context` and `_job_detail_context`.
- **Phone-fit law (phone-fit card, 2026-12-10):** grid/flex items default to `min-width: auto` — content min-content (e.g. a video's intrinsic size) widens the track and the shell; iOS Safari then zooms the WHOLE session out and keeps the zoom across navigation. Every new grid layout needs `minmax(0,…)` tracks or `min-width: 0` items. Also: the global `button { white-space: nowrap }` is INHERITED by child spans/text nodes (`.edtoggle` needed `white-space: normal`); `<video>` needs `playsinline webkit-playsinline` or iPhone forces fullscreen; phone mode gives video natural height (`max-height: none`). Diagnostic: `document.documentElement.scrollWidth` is the blowout meter; per-element rects miss text-node overflow (sweep `scrollWidth > clientWidth` with `overflowX: visible` ancestors instead). Test pin: `tests/test_phone_fit_m1_2026_12_10.py`.
- **Role buttons:** live outside any `<form>`, so the role rides declarative `hx-vals='{"role": …}'` (JSON, not JS). Mutations re-render `#userstable` via `hx-target="#userstable" hx-swap="outerHTML"`.
- **Test fences added:** `test_gpu_core_w2`, `test_gpu_web_w3`, `test_users_w4` (all `*_2026_12_10.py`).

## Test-pinned strings — break these and the suite fails (current names; keep when restructuring)

- **Redesign/M14 pins (2026-12-09):** `tests/test_redesign_r1..r5_2026_12_09.py` + `tests/test_ui_state_motion.py` + `tests/test_frontend_audit_2026_12_07.py` — includes **NO `animation-delay` anywhere in `app.css`** (R5 rule), tray sig plain text (`'"' not in sig`), Q3/Q4 form controls plain radios/forms (zero JS), scope rules under `html.js` (never `hidden` in markup).

- base/topbar: `href="/posts"` nav link, `post:` label, `<b …>free</b>` / held text (exact `>free<`)
- jobs: `No jobs yet`, job ids, `awaiting_qc`
- job detail: coarse stage names, `done`, `PENDING|pending` (fine states verbatim), `FORCED`, force reasons verbatim, weighted numbers, gate reasons verbatim (`weighted &lt; 0.7 (0.31)`-style HTML-escaped), `suppressed by`, `No clips selected`, `data-styles=` + preset id, `id="batch-fields"`, `id="batch-diff"`, `Preview diff`, `hx-post="/jobs/<id>/undo"`, `Undo last batch-apply (one step)`, `force-select/<cand>`, `name="reason"`
- clip detail: `id="edit"`, `data-plan=`, `data-sentences=`, `data-clip-order=`, `id="css-stage"`, `id="edit-forms"`, `j/k`, knob names+values verbatim (`margin_v`, `safe_top`), `layer-job/layer-clip/layer-config`, font family name, `yunet-cpu`, **`N face track(s)`** (keep the literal `(s)`), `v1/v2`, `recorded`, `data-reset-caption`
- posts: `No posts yet`, `youtube_shorts`, `state-dry_run`, `DRY-RUN`, `>private<` (element text), `Post — DRY-RUN`, `Post LIVE`, `name="live_confirm"`, **`<fieldset class="postbox" disabled`** (exact, when ineligible), service texts verbatim (`LIVE published to …`, `DRY-RUN validated`, `already published`, `never re-posted`, `Nothing else to cancel`, `blocked:`, `post lock held`, `holder pid`, `redacted`, secrets NEVER in HTML)
- flash/service: `eligible`/`not eligible`, `status is &#39;pending_qc&#39;`, `export final missing`, `two-step confirmation`, `unknown platform`, `APPLY TO 1 CLIP(S)`, `name="_confirm"`, `caption.size`, `size`, `font`, `No resolved-value changes`, `final.mp4`, `htmx` (script tag), `compact`/`Compact` (preset)
- API GETs `/api/fonts`, `/api/styles` assert JSON body keys — don't rename.

## Button/robustness doctrine (user directive 2026-12-06 — BINDS every control we add)

We are in a debug/iterate stage: the user describes intended dashboard behavior directly (no task cards). Every button/control/interface added MUST be:
1. **Launch-environment independent** — a control must work no matter how `clipper web` was started (plain shell, nohup, tmux, no env). It may never depend on shell state (sourced scripts, exported vars, CWD); environment-shaped dependencies get resolved IN-PROCESS (pattern: `clipper.cuda_env` — pure resolver + idempotent applier + `.describe()` diagnostics in errors). Precedent bug (2026-12-06): RE-RUN failed at `layout` because the in-process web server never had the user-local cuBLAS/cuDNN dirs — fixed by `clipper.cuda_env.apply_cuda_env()` in `YuNetOnnxDetector`, not by telling the user to source a shell script.
2. **Built on project logic** — routes delegate to the same service path as the CLI (`runsvc`/`worker.run_job`, `post_worker`, `qc_edits`, `rerender`) under the right lock (`worker.lock` pipeline gate never shared with posting; `post.lock` for outbox); never re-implement pipeline logic inside a route; keep zero-is-valid (a 0-clip job legitimately ends `done`).
3. **UI/UX sound (senior judgment)** — actionable error text that says what to FIX (embedded diagnostics, e.g. `applied user-local libs: dirs=2 preloaded=33 skipped=0` or `NONE found → CUDA_LIB_BASE …`), never raw stack traces in `#flash`; uniform HTMX contract (200 + `HX-Redirect` success; 422/404 + `HX-Retarget: #flash`; 409 lock with holder PID); honest states (queued/running/awaiting_qc/done/failed rendered distinctly; one primary action per view; danger = two-step/typed-confirm); predictable post-action destinations; Runway tokens only (no ad-hoc colors/sizes).

## Design repass checklist (2026-12-08 — user directive; BINDS every future UI pass)

The user's standing 20-point repass list now lives in `senior-ui-ux` **Part G**
(mandatory audit gate — verdict per item before reporting UI done). Its
evidence-based audit of THIS dashboard, lane split (D0–D5), and acceptance
commands: **`docs/spec/cards/design-repass-2026-12-08.md`** (status PROPOSED —
not built). Key facts from that audit so future sessions don't re-derive them:

- **D0 DECIDED 2026-12-08:** "Carbon & Verdigris" — `--accent #45c0cc`,
  primary-CTA fill + all focus rings + selection only; old "accent = white"
  value recorded in the token map above. Catalog (`ui-ux-pro-max`) returned
  only Tailwind defaults; palette was drawn from the film domain instead.
- **D1 DONE 2026-12-08:** all stray hexes tokenized into `:root`
  (`--line-3`, `--btn`, `--btn-hover`, `--row-hover`, `--surface-drop`,
  `--surface-sink`, `--fill-mid`, `--fill-deep`, `--text-on-deep`,
  `--ink-on-bright`, `--input-line`, `--placeholder`); inner-radius token
  `--r-in: 2px` (inner = max(2px, outer − padding)) applied to
  postbox→postframe, `.fchip`, `.sentblock`; opacity-multiplied text →
  token colors (AA); `text-wrap: balance/pretty` + `overflow-wrap:anywhere`
  on ids; `tabular-nums` on numeric readouts. Only the two documented
  gradient-fallback blocks keep inline hex stops (artwork, not vocabulary).
- **D2 DONE 2026-12-08:** filler badges gone (`recorded` ok-badge →
  plain `snapshot · <clip_id>` hint; metastrip `report: no errors` tile
  deleted — nothing to report renders no tile); ALL spec/milestone codes
  stripped from user-facing copy (`m9-*`, `m10-*`, `m5c`, `M5b/M11` — they
  live in the card/docs, not the UI); `<i>batch</i>` unitalicized; ONE
  primary per view on the job page (per-clip `approve` + `RE-SELECT & RUN`
  demoted; `Preview diff` keeps the single primary); headlines now carry
  real counts (`Jobs — N clips · M awaiting review`, `Pipeline — D/T
  stages done`, `Outbox — N posts · K pending`, `Candidate registry — N ·
  M selected`).
- **Glyph inventory (item 12, codified 2026-12-08)** — the ONLY glyphs the
  UI may use, each with one meaning: `·` separator (kickers, metastrip, vocab
  lists) · `→` forward action / navigation (`RUN pipeline →`, `full page →`,
  `RUN →`) · `✕` destructive (`delete job ✕`, failed stage) · `✓` done stage
  · `◌` pending stage / in-flight dot · `↗` external link ONLY. No emoji,
  no new arrows, no `»`/`›`/`•` anywhere.
- D3/D4 DONE 2026-12-08 (thumbnails from rail data + loading states + stale-path repair, commit `6d4881a`). **D5 pending.**
- Already COMPLIANT (do not "fix"): mono discipline (ids/paths only), zero
  decorative shadows/gradients (the one shadow = pipe-panel dropdown; the
  gradients are designed fallbacks), dotpulse honors reduced-motion, button
  spinners standard (`button.htmx-requesting`).
- Known ACT items with evidence: ~12 hardcoded hexes outside `:root`
  (`#4d525c`×5 et al.); `.pipe-row .mono { opacity:.75 }` ≈4.0:1 (AA fail);
  zero `text-wrap` rules; `.stat-v`/`.jobnum` NOT tabular (computed probe);
  job cards have no thumbnails (rail data already in context; `/media` thumbs
  exist); ≥3 `.primary` on job detail (one-primary rule broken); spec-code
  noise in headings (`m9-g ·`, `m5c ·` …); one `<i>batch</i>`; filler badges
  (`recorded`, metastrip `no errors`).
- Headline rewrites (D2) must not break the **test-pinned strings** list below.
- Render-loop harness precedent: `/tmp/shot.js` (playwright-core + cached
  headless shell `~/.cache/ms-playwright/chromium_headless_shell-*`).

## Design/UX rules for this app (senior)

- Content first: every page leads with the ARTIFACT (job list → clips; clip → video; posting → payload frame), not with forms. Forms are the second column.
- One primary action per view; danger actions (LIVE post, cancel, batch APPLY) use `.danger` + two-step/typed-confirm only where irreversible (one-step server Undo covers the rest).
- Hierarchy via size/weight/spacing (4/8/12/16/24/40px scale), NOT color.
- ≥40px targets, visible focus, labels never placeholder-only, tab order = visual order.
- Numerics right-aligned + `tabular-nums`; clip/cand/job IDs monospace.
- Browser-hygiene budget: zero z-index scales/backdrop-filters; no forced-layout after style writes in handlers; `passive: true` scroll/touch listeners; if phone viewport ever: `100dvh` + safe-area, targets stay ≥40px; htmx full-page replaces keep unsent forms as a designed state (never add `unload` handlers).

## Testing pattern (CPU-only)

- `create_app` + fixture `assets_dir`; FastAPI `TestClient`.
- GET: 200 + pinned substrings above; media 206 byte-exact; traversal 404; zero-state pages render (empty jobs, empty outbox, zero-clip job, unrendered clip).
- POST: happy → 200 `HX-Redirect`; each error class → its status + `HX-Retarget: #flash` + verbatim message; lock contention → 409 + holder PID (fake lock).
- Posting: dry-run writes ZERO bytes to export dirs; LIVE needs typed confirm; redactions — `secret`/`Bearer x`/`client_secret` values never appear in any HTML/caplog.
- Adversarial: LLM metadata with `'"` + `</script>` round-trips through every JSON data-attribute.
- Acceptance: `pytest -m "not gpu"` full suite + `ruff check .` (venv, paste output).

## 2026-12-10 React redesign (card `docs/spec/cards/ui-react-2026-12-10.md` — user directive, binds ALL future UI work)
- **The dashboard is being rebuilt in React 18 + TypeScript + Vite + Tailwind v4 + lucide-react** (+ Recharts when charts land). Do NOT add new Jinja/HTMX pages except bug fixes to the legacy UI until R4 parity.
- Package: `src/clipper/web/ui/` — **build on the dev box** (`npm run build` = tsc + vite), **commit `dist/`** (root .gitignore has a scoped exception; prod runs no Node). **Vite `base` must be `"/ui/"`** — `/ui/assets/` + default assetsDir double-prefixes to `/ui/assets/assets/…` → blank page that TestClient CANNOT see. Root-gitignore trap: global `lib/`/`bin/` rules silently excluded `src/lib/` — keep the scoped `!` exceptions.
- FastAPI lane: `web/uispa.py` (`register(app)` pattern) — `GET /ui` shell, `/ui/assets` mount, JSON endpoints under `/api/ui/*` (`/api/ui/jobs` R0 — ships `rendered_count` + ≤5 `thumbs` per job; **C1/P5c 2026-12-12 — additive `runq` `{slots, running, pending, busy}` = `RunQueue.snapshot()` (`null` when `app.state.run_queue` unwired); JobsPage renders the queue line only while busy (quiet-when-idle) and derives per-row running/waiting from `runq` membership — RUN hidden while enqueued**; **D2 2026-12-12 — additive `recent_clips` (newest RENDERED clips across jobs, `RECENT_CLIPS_CAP = 8`, job-recency order, accumulated inside the per-job `_clip_rail` read the thumbs already do — zero extra artifact I/O; optional in the TS type)**) (rendered verdict reuses `routes._clip_rail`; jobs-list thumbnail strip); `/api/ui/tasks` R1 = JSON twin of `GET /partials/tasks`, no payload). **Auth is inherited** from AuthMiddleware (`/api/*` → 401 unauth; Origin+CSRF free on unsafe methods) — never write SPA auth code.
- **THREE-PURPOSE CONTRACT (product-refinement F1, 2026-12-13, user review — binds every dashboard lane):** three surfaces, three distinct purposes, ONE data layer (`/api/ui/jobs`): **Home (`#/`) = the act-now surface** — intake (recipe pill + upload) + quick-start recipes + recent projects/clips + a quiet attention ROUTE (count chip → `#/projects?filter=attention`); it NEVER renders a jobs list. **My Projects (`#/projects`) = the management surface** — the ONLY place a job LIST lives (grid/list, search, state filter chips, sort, RUN/RE-RUN, delete; supports the `?filter=<key>` deep link, unknown keys → "all"). **Asset Library (`#/assets`) = the material surface** — reusable raw material (sources/proxies/clips/thumbnails/captions) with disk-truth honesty; jobs appear only as used-in context. Fence: `tests/test_refinement_f1_2026_12_13.py` (source-level: no JobRow/useJobActions/list in HomePage).
- **PROJECT-NAV CONTRACT (product-refinement F2, 2026-12-13 — binds every lane that renders a project link):** **opening a project opens THE STUDIO** (card §0.2 — the studio is the assembly place). `ProjectCard` (grid) and `JobRow` (list) PRIMARY click/title → `#/job/<id>/studio` through ONE named `primary` var each (grid/list parity — JobRow is the Projects list surface; Home imports ClipThumbs/RunqSummary, NOT the row); the QC/job-detail surface stays reachable ONLY via the explicit "QC / job detail" secondary (its retirement is a separate user-validation lane — do NOT delete `JobDetailPage` or the `#/job/<id>` route in a nav lane). Home `recent-project` cards follow the same rule. The QC secondary anchor must sit OUTSIDE the primary `<a>` (no nested interactive elements — invalid DOM; React won't parser-correct it and CDP won't catch it). Fence: `tests/test_refinement_f2_2026_12_13.py`.
- **R1 SHIPPED 2026-12-11** (shell + jobs list): hash router hand-rolled (react-router NOT an approved dep); `src/lib/api.ts` fetch bridge mirrors `assets/js/{api,mutations}.js` (form-encoded bodies, `X-CSRF-Token` ← `clipper_csrf` cookie, flash-fragment TEXT on non-2xx → toast = hxflash parity, 401 → /login); `src/lib/notify.tsx` toast + persistent deletion/error inbox; components Sidebar (persisted collapse), ActivityDock (2.5s poll while open+visible, silent degradation, inbox), Toaster, bits (StatusBadge/AttentionGroups — unknown states fall into "Other"). Mutations reuse existing routes until R2 adds JSON mirrors. **D2 2026-12-12: the R1 jobs list page is RETIRED — `#/` renders `pages/HomePage.tsx` (create panel = the existing NewJobForm reused · recipe quick-start cards over `lib/recipes.ts` via the nonce `recipeRequest` prop → the form's single applier · Needs-you via `components/JobRow.tsx` · recent projects ≤4 · recent clips strip · client-side stats); `/api/ui/jobs` gained the ONE additive `recent_clips` field (cap 8, rendered-only, rides the existing `_clip_rail` read); `scoreTone` lives in `components/bits.tsx` (one copy). **PARTLY SUPERSEDED by F1 (2026-12-13): the Needs-you list was REMOVED from Home (Projects owns job lists) — see the three-purpose contract above.**
- **R2 SHIPPED 2026-12-11** (job detail + mutation parity, branch `ui-react-r2-2026-12-11`): new lane `src/clipper/web/uimutate.py` (register AFTER `uispa`+`mutations`) — `GET /api/ui/jobs/{id}` (full envelope from the SAME `routes.py` helpers as the Jinja page; `?light=1` = head+stages-only polling twin) + JSON mutation mirrors under `/api/ui/clips/{id}/*` and `/api/ui/jobs/{id}/*` (approve/reject/trim/caption/layout/rerender/delete-clip, delete-job/format/force-select). **The caption/layout/job-format/force-select route bodies are shared `apply_*` halves in `mutations.py`** — never duplicate validation; extract a service half and wrap it from both surfaces. Error dispatcher (uimutate) answers `{"error": text}` under `/api/ui/*`, delegates to `mutations._err` elsewhere; success = `{"ok":true,"message","redirect"}`; same status codes (404/409/422). Hardening id-gate prefixes extended to the new families — extend `_GATED_PREFIXES` for any new id-carrying family. SPA: `#/job/<id>` (`pages/JobDetailPage.tsx`); `lib/api.ts` adds `postApi` (JSON mirrors) + `errorText` (JSON `error`/`detail`, else fragment text); in-flight poll = `?light=1` merging the last full payload's heavy sections (keep the merged object full-shaped — `light:false` — or the rail flashes empty). Edit forms MUST prefill from `caption_overrides`/`layout_overrides` — the layout route MERGES font/platform onto the caption layer, a form not carrying the current font silently clears it. NOT mirrored (R3/R4 owns): metadata regen, preview, batch-apply/undo, gate/ASR overrides. Pins: `tests/test_ui_r2_2026_12_11.py` (verbatim validation-text parity vs HTMX routes is the core pin).
- **R3 SHIPPED 2026-12-11** (player-first clip editor, branch `ui-react-r3-2026-12-11`, STACKED on the unmerged R2 branch): **never parse ASS client-side** — `captions.ass_to_events` (pure, `src/clipper/captions.py`) turns the clip's already-rendered `captions.ass` into the JSON overlay structure (styles + events + karaoke `\kf` word timings; the libass-accurate cursor ACCUMULATES across `\N`; zero-is-valid); `GET /api/ui/clips/{id}/editor` ships clip head + effective cut + gate bounds (cuts.py floor + legacy grandfathering — mirror it or the client hint lies) + parsed captions (null when the file is absent) + clip-relative shot markers. SPA `#/clip/<id>` (`pages/ClipEditorPage.tsx` + `components/CaptionOverlay.tsx`): overlay rAF-synced to `currentTime` (karaoke secondary→primary, PlayRes-scaled, alignment 2/8); trim track enforces the gate BY CLAMPING (invalid states unreachable, not just rejected) + the mirror re-validates verbatim; **any caption-mirror commit must CARRY all 20 knobs** — `set_caption_overrides` REPLACES the layer, a partial body silently wipes it. Pins: `tests/test_ui_r3_2026_12_11.py` (karaoke round-trip vs `words_to_ass` is the core pin). Two new standing rules: **Tailwind's scanner reads plain strings AND comments as class candidates** (a `"shadow"` object key emitted a banned `.shadow` utility — assemble risky words, keep them out of comments too); **an edit batch with one non-matching oldText silently drops the other edits** — tsc/build stay green when a route is un-wired (the page tree-shakes away); CDP or nothing for routing.
- **R4 SHIPPED 2026-12-11** (remaining pages, branch `ui-react-r4-2026-12-11`, STACKED on R3; Jinja deletion is a LATER lane pending user validation): JSON mirrors for outbox (`/api/ui/posts`, clip posting sheet, post/retry/cancel — the enqueue rule half extracted to `posts.enqueue_post`, one copy for Jinja + mirror; `POST_STATES` single vocabulary), job gate/ASR/re-select (shared `runs` halves; the mirror ENFORCES the min/max the classic HTML form only declared), users admin + gpu power (`gpu.apply_power_limit` — extract the shared half BEFORE the mirror exists; never two copies of a security path; admin re-checked server-side on every surface, S1; credentials never rendered). SPA: `#/posts` (poll only while non-terminal rows exist), `#/clip/{id}/posting` (LIVE two-step — button disabled until exact clip id typed; server still fails closed), `#/gpu` (Recharts 3.11 over the SERVER-side G1 history window — no client ring buffer), `#/users`, JobSettingsPanel, `/api/ui/me`-gated nav. Route ordering: `#/clip/{id}/posting` MUST be checked before the bare `#/clip/{id}` editor route. Pins: `tests/test_ui_r4_2026_12_11.py`.
- **Ban-guard permanently fixed in R4 — retire the concatenation tricks:** tailwind v4 auto-detection scans the COMMITTED `dist/` too, and the minifier folds assembled strings back into literals — the next build re-extracts them (feedback loop). `index.css` now pins the scanner: `@import "tailwindcss" source(none);` + explicit `@source "../src";` / `@source "../index.html";` — paths resolve RELATIVE TO THE STYLESHEET (`./src` silently yields a near-empty 4 kB css). The guard still checks the built css; hand-written css bans still apply.
- **R5 SHIPPED 2026-12-11 — the port is functionally COMPLETE** (branch `ui-react-r5-2026-12-11`, STACKED on R4): metadata regen + burned preview frame + batch-apply (two-phase m9-13: diff preview is NOT an apply; confirm writes the undo snapshot FIRST) + one-step undo, all mirrored. **The R5 rule for JSON-body mirrors: flatten the JSON INTO the classic form-coercion helpers** (`mutations._caption_from_data`/`_layout_from_data` take a plain dict — stringify bools to "true"/"false"), never write a second knob parser. `postJson` client gotcha: the response body is one-shot — `guard()` consumes it, reuse its return (CDP caught the double-read; the build could not). Pre-existing core rule to respect in ANY batch UI: `_batch_updates` ALWAYS applies style_id — style "inherit" CLEARS the clip's preset (the diff shows it before confirm). Pins: `tests/test_ui_r5_2026_12_11.py`.
- **Shipped UI work gets a real-browser check, never TestClient alone:** zero-dep CDP driver (`/tmp/cdp_check.mjs` pattern: http + ws, Target/CDP domains, `fetch` keepalive beacon) against the cached headless chromium shell (`~/.cache/ms-playwright/chromium_headless_shell-*/`) on a throwaway `CLIPPER_DATA_DIR` + `CLIPPER_WEB_AUTH=0` server; assert zero console errors, no horizontal overflow, and the interaction flows.
- **HARD design bans (standing, mechanical):** no heavy drop shadows, no neon gradients — `scripts/check_ui_bans.py` fails the build on `gradient(`/non-whitelisted shadows in the BUILT css. Also: motion ≤150ms + reduced-motion (baked in `index.css`), tokens in `src/index.css` `@theme` mirror app.css palette (accent `#22D3C5`, ink `#14202A`, paper `#F7FAFC`, panel `#0B0E14`).
- Session loop: one lane per fresh session via `/next-lane ui-react-2026-12-10`; card Status checkboxes are the queue.
- **R2→R5 FF-MERGED to `main` 2026-12-11** (`6bb25d9..c86f14e`, user GO, `--no-verify`): the full React port is on main; viewing `/ui` needs the usual `clipper-web` restart. Jinja deletion deferred to a post-validation lane (user directive).
- **ui-polish SHIPPED 2026-12-11** (branch `ui-polish-2026-12-11`, card `docs/spec/cards/ui-polish-2026-12-11.md`): **dark mode is the standing default** — the theme is ONE class on `<html>`: `.dark` in `index.css` redefines the `--color-*` tokens (unlayered CSS beats Tailwind's layered `@theme` output, so every utility flips with zero `dark:` variants). Rules that hold: **never hard-code surface colors** — `--color-card` is the panel token (light `#ffffff`, dark `#121722`); `accent-deep` LIGHTENS in dark because it doubles as text color, and primary buttons pair it with `text-paper` (not `text-white`) so contrast holds in both themes. Toggle = sidebar button + `localStorage["clipper.theme"]` + the pre-paint bootstrap script in `index.html` (default dark; without the script there's a white flash TestClient can never see). **GPU page spec (user directive): ALL GPUs in ONE view** — classic-parity cards with hand-rolled SVG sparklines (30-sample scale mirroring the server ring, nulls skip) over `GET /api/gpu` `history`; no per-GPU or per-metric switching; recharts dep REMOVED. Pins: `tests/test_ui_polish_2026_12_11.py`.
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
- **Studio-redesign S1 SHIPPED (2026-12-11, branch `studio-redesign-s1`; S0
  merged to `main` first):** the three-level hierarchy is now on the standing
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
- **Studio-redesign S3 SHIPPED (2026-12-11, branch `studio-redesign-s3`; S2
  merged to `main` first; S3 itself NOT merged yet):** Experience C. Long-lived
  facts: (1) the clip-row envelope (`_clip_row_json`, uimutate.py) ships
  `weighted_score` + `duration_s` + `platforms` — the gallery reads THESE, never
  fabricates: score badges are **quick-gated** (quick jobs carry 0.0 by
  construction), duration chips fall back to the cut window with an honest
  title, and platform marks render only `posts.POST_PLATFORMS` (yt/tiktok/ig/
  manual — never LinkedIn/FB/X tokens anywhere in SPA source; the bundle pin
  scans for "linkedin"/"twitter" only because React's production banner
  legally contains "Facebook"). (2) Score tone lives in ONE `scoreTone()`
  (JobDetailPage.tsx) — registry pill + gallery badge; never re-inline the
  7.2/5.5 thresholds. (3) The intake pill (`NewJobForm.tsx`) posts to the
  UNCHANGED `POST /jobs/new`; it was URL-only until **opus-intake O1
  (2026-12-12) superseded it** — see the O0+O1 section at the bottom of this
  skill. (4) Phone
  lesson (CDP): Chrome keeps a ~42px floor on an `input`, so a pill row with
  two buttons needs `flex-wrap` + `basis-full` field below `sm` at the 125%
  root scale. (5) Gallery grid uses EXPLICIT cols (`grid-cols-1 sm:grid-cols-2
  xl:grid-cols-3`) — the S0 implicit-grid overflow trap applies to every grid.
  Suite 1941/1; CDP 14/14. Pins: `tests/test_studio_s3_2026_12_11.py`.
- **GPU monitor lane SHIPPED (2026-12-11 session 3r, branch `gpu-monitor-2026-12-11`,
  NOT merged yet):** `#/gpu` is now a one-stop monitor — Host CPU/RAM/load/swap panel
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
- **S3U backend landed (2026-12-12 session 3s, branch `studio-redesign-s3u`):
  `POST /jobs/upload` (`web/uploads.py`). SUPERSEDED for the SPA by opus-intake
  O0/O1:** the SPA posts multipart to the JSON mirror `/api/ui/jobs/upload`
  (classic flash fragments are invisible to fetch()) — see the O0+O1 section at
  the bottom of this skill. Reuse `sources.parse_job_knobs()` for any intake form.

## UI-retirement T0 inventory (2026-12-12, session 3t — binds T1a/T1b deletions)
Card `docs/spec/cards/ui-retirement-2026-12-12.md` §T0 is the authoritative KEEP/DELETE
map. Facts every future web lane needs: (1) **the SPA is NOT fully mirror-parity — it still
CALLS 5 classic POST routes** (`/jobs/new`, `/jobs/upload`, `/jobs/{id}/run|rerun`,
`/jobs/{id}/stop`, `/tasks/{id}/cancel`; `/jobs/{id}/delete` mirror exists but the caller
was never switched) — `T1mirror` lane mirrors them before T1b deletes the classic routes.
(2) Templates that SURVIVE the sweep: `base.html` (slimmed — error.html extends it),
`error.html`, `login.html` (standalone, rides `app.css` `.login-*`), `partials/_ui.html`
(slimmed — the error-contract htmx-flash fragment + `crumbs`). Everything else in
templates/ + static/{mutations,pipewrap,gpumon,jobtabs,jobgroups,viewmode,livepoll,
registry,users}.js is DELETE in T1a. (3) `/api/status` + `/fonts/{file}` are classic-only
orphans after the sweep; classic `/api/gpu/power` wrapper loses its only caller (mirror
`/api/ui/gpu/power` shares `gpu.apply_power_limit` — one security copy, never two).
(4) Test files fall in three buckets: keep (auth/media/api/SPA), die with the classic
markup, or **RE-AIM** (pin SERVICE behavior through classic routes — `apply_*`/queue/
post_worker halves survive; assertions move to the JSON mirrors). §F lists them.

## UI-retirement T1a SHIPPED (2026-12-12, session 3u — the classic UI is GONE)
Branch `ui-retirement-t1a` (NOT merged at ship time). **Every section of this skill
above that describes the Jinja/HTMX runtime (Map page routes, HTMX response contract,
`mutations.js` DOM contract, classic template/test pins) is now HISTORY** — those files
and routes no longer exist. What binds future lanes:
- **Surviving server-rendered surface (the ONLY Jinja left):** `/` (pure 307 → `/ui`),
  `/login` + logout, designed error pages (slim `base.html` + `_ui.html` crumbs macro
  exist ONLY for `error.html`), `/media/{path}`, `/api/fonts`, `/api/styles`. The React
  SPA (`/ui`, `web/ui/`, dist committed) is the entire UI.
- **Classic POST lanes still exist until T1mirror/T1b** (mutations/users/posts/
  queue-cancel/gpu-power + `/fonts/{file}`) — gaps G3 (`run`/`rerun`), G4
  (`stop`), G5 (`tasks/{id}/cancel`), G6 (jobs-delete caller switch) + G7 remain;
  **G1/G2 (`/jobs/new`, `/jobs/upload`) SHIPPED as opus-intake O0/O1** — the SPA
  no longer calls the classic intake POSTs (pinned forbidden). `T1mirror` owns
  G3–G7; T1b is BLOCKED on it. Their `apply_*`/service halves are the ONE copy the
  `/api/ui` mirrors use — never fork a second parser.
- **Shared reader helpers live in `routes.py`** (`_job_or_404`, `_decorate_job`,
  `_stage_rows`, `candidate_registry`, `_clip_rail`, `_gate_view`, `_asr_view`,
  `safe_join`, …) — uimutate.py/uimutate lanes consume them; provenance pins enforce it.
- **Dead-target guard is permanent:** `tests/test_button_integrity.py` (surviving
  templates + `auth.js` must hit real routes) + the hardening id-gate
  (`tests/test_security_hardening.py`). Known stale: `_GATED_PREFIXES` still lists
  dead families (`/partials/*`, `/candidates/`) — sweep in T1b.
- **~~OPEN GAP (G7 candidate)~~ CLOSED by T1mirror (session 3y):** download anchors
  now live on the job-page clip card + clip editor + studio source head — see the
  T1mirror section below.
- Test pattern unchanged (CPU-only TestClient); NEW lane pins:
  `tests/test_ui_retirement_t1a_2026_12_12.py` (classic GETs 404, front-door 307,
  kept surface answers, error page htmx-free, dead files gone from disk).

## Opus-intake COMPLETE: O0 + O1 + O2 SHIPPED (2026-12-12, sessions 3v/3w/3x — the intake landing + studio handoff)
Card `docs/spec/cards/opus-intake-2026-12-12.md` — **CARD COMPLETE, nothing open.**
Long-lived facts for every future web lane:
- **Intake submits go through the O0 JSON mirrors ONLY:** `POST /api/ui/jobs/new`
  (JSON) + `POST /api/ui/jobs/upload` (multipart, `postMultipart` in api.ts —
  FormData + CSRF header echo + shared `guard`). Backend: `web/uiintake.py` over
  shared halves `sources.submit_url_job` / `uploads.submit_upload`; classic
  `POST /jobs/new|upload` are thin wrappers (one copy of every rule). Success
  shape `{ok, task, message, redirect}` — the **task id is the O2 studio-watcher's
  anchor**; errors are `{error: text}` (422) via a path-aware dispatcher.
- **The upload allowlist is SERVER-ONLY.** `sources.upload_extensions` +
  `upload_max_mb` are the single authority; the SPA must NEVER grow a client-side
  `accept` filter or extension list (drift fence pinned in
  `tests/test_opus_intake_o1_2026_12_12.py` — it scans every SPA source). Server
  422 text is the user feedback. The same law binds the vault panel
  (`components/SourceImportPanel.tsx`, SX-1 2026-12-16 — no `accept`, no
  extension literals).
- **Sources vault surface (SX-1, 2026-12-16):** `#/sources` (`pages/SourcesPage.tsx`,
  `data-role="sources-page"`, explicit-column grid per S0, client-side search,
  honest "file missing" badge from the per-row `exists` stat) fed by the ONE new
  read endpoint `GET /api/ui/sources`; imports submit through
  `POST /api/ui/sources/import|upload` (task kinds `source_import`/`source_upload`,
  NO job is created until SX-2);
  the ONE shared `SourceImportPanel` (PillInput +
  drag-drop + O2 task watcher ~2.5 s) is mounted on BOTH `#/sources` and Home
  (`HomePage.tsx`) — never fork it. Sidebar: Import item in the Create group
  between Home and My Projects. Thumbnails serve via the EXISTING `/media`
  (`thumbnail_url` null = no thumb, render the quiet fallback). Harness law:
  throwaway servers touching storage paths need a CWD-local `config.yaml`
  (yaml init-kwargs beat env vars — prod yaml leaked into two CDP runs in
  session 43); 390px overflow checks must wait for the ActivityDock drawer
  transform to settle.
- **Start-projects-from-sources (SX-2, 2026-12-16):** source cards and
  Projects rows/cards start jobs through ONE endpoint
  `POST /api/ui/sources/{id}/job` (404 unknown / 422 gone file; knobs via
  the ONE `parse_job_knobs`) and ONE SPA hook
  `useSourceProject` (`components/SourceProjectActions.tsx` — the ONLY copy
  of submit + O2 2.5 s task watcher + studio navigation; JobRow/ProjectCard
  receive only a dumb `onFromSource` callback). Actions: recipe select over
  LIVE recipes only + **Auto-clip** + **Make clips by hand** (submits
  `mode=quick`; SX-3 owns in-stage manual controls); `exists=false` disables
  both with an honest note. Deep link `#/sources?source=<id>` focuses one
  card (unknown id → FULL grid — F1/F5 precedent); App + Sidebar route the
  query form; studio head links back via `data-role="source-link"`.
  Duplicate submits return 200 with the EXISTING task id (one task per
  submit). Harness lessons: throwaway seed media needs an audio stream
  (real M1 refuses video-only) and hash-only SPA navigation does not remount
  the page (probe query-only changes with `page.reload()`).
- **Studio manual clipping (SX-3, 2026-12-16):** the SOURCE stage's manual
  mode is a TOGGLE (default OFF; `data-role="manual-clip-toggle"`,
  `aria-pressed`) — OFF = today's behaviour exactly. Pointer-drag draft on
  the existing source timeline (`data-role="manual-track"`); BOTH edges are
  `role="slider"` with Arrow ±1 s; all geometry lives in pure
  `lib/manualclip.ts` (node-runnable; `MIN_CLIP_S`/`MAX_CLIP_S` mirror
  `clipper.cuts` — the gate-parity pin fails if the Python constants move).
  ≥30 s is enforced BY CLAMPING (R3 trim precedent); the server D-V0-2 gate
  stays the sole authority. Create rides the EXISTING V0 mirror
  `POST /api/ui/jobs/{id}/clip-from-window` with `{start, end}` — ZERO
  backend change (fenced). Create is gated on the `transcribe` stage done
  (honest note; dragging still previews). Auto-clip stays first-class on the
  G3 `/run|/rerun` mirrors + a quiet 2.5 s wake-on-visible studio poll
  (poll while any stage is `queued`/`running` — also the SX-2 handoff path).
  Client law: use `postJson` for JSON mirrors (CSRF header + `{ok,message}`
  envelope); pin conditional JSX attrs by their bare value string, not
  attribute-scoped regexes.
- **Studio multi-range manual selection (SU-2, 2026-12-16):** the manual
  drag APPENDS to a range queue — every committed drag becomes a chip
  (`data-role="manual-chip"` + `data-chip-id`; the draft IS the pending
  chip: pointerup past `MIN_DRAG_S` commits + auto-selects + clears,
  ask 4 fixed by construction; toggle-off discards draft AND queue).
  Queue surface is PURE in `lib/manualclip.ts` (`appendChip` identity
  dedupe — identical/overlapping ranges LEGAL; `removeChip` / `okChips`
  / `chipVerdict` / `nudgeChip`); selected chip carries the role=slider
  nudge handles; `data-role="manual-queue"` row = pills + per-chip
  remove (`manual-chip-remove`) + Clear all (`manual-clear-all`);
  gate-failing chips are warn-tinted + "excluded" + out of the Create
  set; **"Create N clip(s)" loops the EXISTING clip-from-window mirror
  SEQUENTIALLY** (per-item verbatims; success removes the chip, failure
  KEEPS it; ONE "N created · M failed" summary; no fake per-chip
  rollback UI — the server is the sole authority). Harness lesson (new
  face): synthetic same-task pointer drags never re-render between
  events — commit logic must read a REF mirror (`draftRef`), never the
  state closure (CDP caught it, 8/20 → 20/20).
- **Layout picker on auto-clip start (SU-3, 2026-12-16 — PHASE SU
  COMPLETE):** the ONE format vocabulary is PURE `lib/formats.ts`
  (`FORMAT_OPTIONS` over the `FormatPreset` enum + honest `formatLabel`;
  Python fence pins set-equality with `sources._FORMAT_VALUES` BOTH
  directions — never hand-write format `<option>` literals). BOTH
  auto-clip surfaces carry a `data-role="format-pick"` select: Sources
  (`SourceProjectActions`) rides the EXISTING SX-2 knobs body — sentinel
  `""` = "Recipe default" OMITS the knob (byte-identical submit), an
  explicit pick overrides a recipe's format knob; Studio rides the
  EXISTING Q4/V0 `POST /api/ui/jobs/{id}/format` mirror (form body via
  `postApi`, no restamp) BEFORE the G3 `/run|/rerun` — pick === current
  skips the write, a failed format step never fires the run (one try);
  the studio picker renders ONLY while `autoClip.show`. `NewJobForm`'s
  Format select renders from the shared list (the `portrait45` drift is
  fixed by construction).
- **Bulk delete + select (SX-4, 2026-12-16):** Projects + Asset Library
  carry a Select mode (toggle → checkboxes; `data-role="select-toggle"`,
  `job-select`/`asset-select`) + the shared `components/BulkDeleteBar.tsx`
  (count · select-all-SHOWN · danger-ghost "Delete selected (N)" · cancel;
  disabled at zero). ONE `window.confirm` — the ASSET confirm carries the
  `lib/bulk.ts` `describeAssets` composition breakdown — then ONE durable
  `bulk_delete` task via `POST /api/ui/jobs/bulk-delete` /
  `/api/ui/assets/bulk-delete` (`{"ids": [...]}`, ≤500, O0 `{ok,task}`);
  `lib/bulkwatch.ts` is the ONE watcher copy (2.5 s on `/api/ui/tasks`,
  fires once, quiet on failure); the task row's `progress` IS the summary
  toast text, `error` the per-item verbatims. Source rows are fenced out
  (DISABLED checkbox → "Sources page" pointer); source deletion is the
  Sources page's explicit per-card `data-role="source-delete"`
  (`POST /api/ui/sources/{id}/delete`, sync — 404/409 verbatim; referenced
  source → "delete those project(s) first"). JobRow selection props are
  ADDITIVE (absent = byte-identical row). Semantics law: deleting an asset
  NEVER deletes a source; proxy removal leaves the job row; whole-clip
  deletes go through `qc_edits.delete_clip` (outbox guard included).
  Harness law (new face): toast probes need a POSITIVE-count regex and
  task-count assertions need DELTAS — the dock keeps earlier summaries.
- **Source player custom control bar (SX-5, 2026-12-16):** the SOURCE-stage
  player has NO native controls — `components/SourceControls.tsx` mounted
  by StudioPage ONLY (`data-role="source-controls"`: play/pause · time ·
  `source-scrub` · mute + `source-volume`; glass-ctl vocab; labelled native
  range inputs = the a11y story). `VideoPreview` law: `nativeControls`
  defaults TRUE — only the source stage opts out (`nativeControls={false}`);
  every other player (R3 editor, stage players) keeps native controls.
  TRUTH-CHANNEL law: playback acts on the VIDEO element (D-T2A-1 glue owns
  the audio follow-through — never add new audio-glue code); the VOLUME
  control reads/writes the companion `<audio>` element ONLY (reached via
  the additive `onAudioRef` element report — never DOM query, never
  `videoEl.volume/muted`: the proxy has no audio track). Pure arithmetic
  lives in `lib/playerctl.ts` (clampSeek + volume vocabulary — node-pinned).
  CDP probe law (trap inverted): the source player is now the proxy-src
  video WITHOUT `controls` — discriminate it from the muted+looped T3
  ambient with `!muted`.
- **Hookline removal (SX-6, 2026-12-16):** `hook_overlay` is GONE from the
  UI channel — the editor envelope (`GET /api/ui/clips/{id}/editor`) no
  longer ships it and the `api.ts` type field is removed (zero consumers;
  type-only change, dist byte-identical). Backend models keep the field
  OPTIONAL (`str | None = None`) so legacy `clip_plans.json` rows parse;
  new metadata is always hookless. The hook GATE UI in `JobSettingsPanel`
  (selection scoring) and the CaptionsStage `hook_enabled` burn knob are
  DIFFERENT features — both fenced untouched.
- **Generate transcript in place (SU-1, 2026-12-16):** the studio
  manual-clip gate note is now an ACTION. `lib/runview.ts` (JSX-free
  pure) is the ONE job-state→run-view vocabulary (`runView(state) ->
  {available, retry, running}`); `StudioPage` derives BOTH the SX-3
  auto-clip button view and the `data-role="transcript-run"` "Generate
  transcript" button from the ONE call — the button fires the page-owned
  `onAutoClip` → the EXISTING G3 `/run|/rerun` mirrors (zero backend
  change, pinned). Honesty law: the note text is kept; running →
  disabled "Running…"; no run affordance → the button hides and the
  fallback copy survives; Create stays gated on `transcribe` done
  (D-SX3-5). SourceStage carries an additive `transcript` prop typed
  `ActionButtonView` (exported from `runview.ts`, shared with the
  autoClip prop).
- **Recipes are client-side presets over the existing knob vocabulary —
  pure `web/ui/src/lib/recipes.ts`.** 5 LIVE (gaming/longvideo/autoedit/captions/
  reframe), 2 COMING (broll/cleanup) rendered disabled with "— soon" and ZERO
  knobs, translate+dub ROADMAP — those words are pinned ABSENT from SPA source.
  Any new recipe must set only knobs `sources.parse_job_knobs` honors (mode
  smart|quick, captions yes|no, format tiktok|landscape|square, niche, client);
  a fence test fails on any other literal.
- **Intake anatomy (NewJobForm.tsx):** "+" picker + drag-drop on the panel
  (child-transition-safe dragleave; chip w/ name+size+✕; URL field disables
  while a file is selected) → link pill → recipe dropdown → submit; mode
  segmented control inside the "more options" disclosure. Studio glass paradigm
  (S0 primitives), ban-guard clean on the committed dist (prod runs no Node —
  rebuild dist in-lane).
- **Scanner trap recurred (comments count):** a recipes.ts comment containing a
  roadmap word failed the honesty pin — keep banned vocabulary out of .ts/.tsx
  comments, same as the Tailwind-utility lessons above.
- **O2 studio handoff (D1=A):** `NewJobForm` keeps the mirror's task id, shows a
  processing state ("In progress…" + `role="status"`), polls `GET /api/ui/tasks`
  every 2.5 s for THAT task id, and on `job_id != null` navigates to
  `#/job/<id>/studio` (both intake lanes — kind-agnostic). Backend side: intake
  tasks historically had `job_id=None` and `queue.finish_task` DISCARDS the runner's
  return value — `Database.set_task_job(task_id, job_id)` is now called by BOTH
  runners after `run_ingest`; **any future runner that creates a job must surface its
  id the same way or the watcher never fires.** Honest resets on failed/cancelled and
  when the task leaves the dock window still `done` without an id (stale-server
  guard); the watcher dies on unmount; all intake controls disabled while watching.
- Pins: `tests/test_opus_intake_o0_2026_12_12.py` (9) +
  `tests/test_opus_intake_o1_2026_12_12.py` (11) +
  `tests/test_opus_intake_o2_2026_12_12.py` (10). Suite 1708/1 at O2.

## UI-retirement T1mirror SHIPPED (2026-12-12, session 3y — G1–G7 ALL CLOSED)
Branch `ui-retirement-t1mirror` (commit `0663127`, merged under the STANDING MERGE
GO). **The SPA no longer calls ANY classic POST route** — T1b (delete the classic
POST/HTMX routes) is UNBLOCKED. Long-lived facts:
- **Shared halves (R4 pattern — one copy of the logic AND the texts):**
  `runs.submit_run(app, job_id, retry=)` / `runs.stop_run(app, job_id)` + constants
  `RUN_QUEUED_MSG`/`RERUN_QUEUED_MSG`/`STOP_REQUESTED_MSG`/`STOP_IDLE_MSG`;
  `queue.cancel_queued(db, task_id) -> (status, message)` + `CANCELLED_MSG`
  (200/404/409). Classic routes are thin wrappers; byte-identical HTMX contracts
  pinned. Mirrors: `POST /api/ui/jobs/{id}/run|rerun|stop` +
  `POST /api/ui/tasks/{id}/cancel`; `runsvc.RunUnknownJob`→404 / `RunBusy`→409 in
  the uimutate path-aware dispatcher (`mutations._err` ≡ `runs._flash` — verified
  identical); `/api/ui/tasks/` is id-gated in `hardening._GATED_PREFIXES`.
- **Server-owned toast copy:** the SPA renders `r.message` from the mirror — never
  re-declare user-facing strings in TSX (the duplicated copies are gone; pinned).
- **G7 download anchors (the D2 port):** job-page clip card + clip editor
  (rendered-gated via `clip.rendered`) + studio source head (gated on
  `has_proxy && proxy_url`) — all `href={url}?download=1` + `download` attr over
  the D1 route (server-derived filenames). D2's placement rules still bind: ghost
  chip, never the primary slot, ≥ touch target on phones.
- 4 dead "classic page" links swept (Posts/Users/Gpu/ClipPosting — routes died in
  T1a). Lesson (third recurrence): the Tailwind scanner AND source-level pins read
  COMMENTS — "mp4" in a new code comment tripped the O1 allowlist-drift pin.
- Pins: `tests/test_ui_retirement_t1mirror_2026_12_12.py` (19 — mirror shapes,
  classic-contract fences, shared-half provenance, SPA drift fences). Suite
  1727/1 at T1mirror.

## UI-retirement T1b SHIPPED (2026-12-12, session 4a — the classic mutation surface is GONE)
Branch `ui-retirement-t1b` (off `main` @ `d23b048`; merged by the session under the
STANDING MERGE GO). **Every section of this skill above that describes a classic
POST route, the HTMX response contract, flash fragments, or `hx-*` attributes is
now HISTORY.** What binds future web lanes:
- **The `/api/ui/*` JSON mirrors are the ONLY mutation/intake surface in the app.**
  `register()` bodies deleted in web/{mutations,posts,sources,uploads,users,queue}.py;
  runs.py keeps ONLY `POST /api/shutdown` (+ shared halves); gpu.py keeps
  `GET /api/gpu` only. `/fonts/{file}` + classic `POST /api/gpu/power` deleted
  (card §D). Partials `batch_diff.html` + `usertable.html` deleted.
- **JSON-only error dispatch** — uimutate + uiintake dispatchers and
  `install_error_pages` lost their classic branch (no HX-Request path exists).
  One error shape: `{"error": text}` at the mapped status; success
  `{"ok": true, "message", "redirect"}` (+`"task"` on intake). Statuses unchanged:
  404 unknown / 409 lock+dedupe+busy / 422 validation verbatim / 400 gate-form /
  403 admin.
- **Shared halves are still the ONE copy** (card KEEP list) and now have exactly
  ONE caller family (the mirrors): `apply_*` + coercion helpers (mutations.py),
  `enqueue_post`/`post_error_status`/`redact` (posts.py), `submit_run`/`stop_run`
  + `*_MSG`/`_parse_and_save_gate`/`_asr`/`_reset_stages` (runs.py),
  `submit_url_job` (sources.py), `submit_upload` (uploads.py), `_guard`/`_conn`
  (users.py), `cancel_queued`/`CANCELLED_MSG` (queue.py), `apply_power_limit`
  (gpu.py — audit path string stays `/api/gpu/power`, one vocabulary).
- **Body-shape gotcha for new mirrors/pins:** R2-era mirrors read FORM bodies
  (`await request.form()`), R5 batch/preview mirrors read JSON bodies
  (`_json_body` → `_flat_form` into the classic string vocabulary). Match the
  route you're testing/pinning.
- **Hardening:** `_GATED_PREFIXES` = `/api/ui/jobs/`, `/api/ui/clips/`,
  `/api/ui/tasks/` ONLY; `id_path_allowed` validates `segs[3:]`. Any new
  id-carrying `/api/ui` family extends the tuple + gets a gate pin.
- **htmx-era remnants queued as card T2 item (d):** `authsec._flash` + its
  `hx-request` branch, `static/app.css` htmx rules, `static/auth.js` htmx
  listeners, `/api/shutdown`'s flash response (pinned contract). authsec is
  KEEP-list — user OK required. Login/error pages stay server-rendered.
- Evidence: 40 pins `tests/test_ui_retirement_t1b_2026_12_12.py`; 20 test files
  re-aimed at the mirrors (service behavior keeps a pin); suite **1767/1**,
  ruff + ban-guard + tsc clean; CDP smoke 8/8. Prod viewing needs
  `clipwebrestart` (user-managed).

## UI-retirement T2 item (a) SHIPPED (2026-12-12, session 4b — source-stage audio, lane A2)
Branch `ui-retirement-t2audio` (standing merge GO). Long-lived facts:
- **D-T2A-1 (`docs/spec/pipeline.md`, DATED):** the studio source player's audio
  comes from a player-side synced hidden `<audio>` fed by the M1 `audio.wav`
  artifact — **M1 is UNCHANGED** (`make_proxy` keeps `-an`; no re-ingest). Do not
  "fix" the silent proxy by touching M1: the rejected alternatives (audio-in-proxy,
  source-stream) are recorded in D-T2A-1 with reasons. `audio.wav` is 16kHz-mono
  analysis-grade — honest preview quality; hi-fi in-player would be a NEW spec
  decision.
- **Envelope:** `GET /api/ui/jobs/{id}/studio` (uimutate.py) carries `audio_url`
  (`/media/jobs/<id>/audio.wav` or `null` — zero-is-valid). Additive-field pattern:
  existence-check the file in the job dir, never a DB/stage flag.
- **`VideoPreview` audioSrc contract:** OPTIONAL prop; when set renders a hidden
  `<audio data-role="source-audio">` synced to the video clock (exact snap on
  play/seeked, `playbackRate` mirrored, drift-resnap only >`AUDIO_DRIFT_SNAP_S`
  =0.25 s on `timeupdate` — event-driven, NO rAF loop). The R3 clip editor must
  NEVER pass `audioSrc` (rendered clips carry burned-in audio — pinned).
- **`data-role="source-audio"` is load-bearing:** CDP hook + dist-freshness pin
  marker (`tests/test_ui_retirement_t2audio_2026_12_12.py`, 8 pins).
- Scanner-trap lesson 4th recurrence: the O1 allowlist-drift pin scans ALL SPA
  sources (comments included) for extension literals — a comment containing
  "final.mp4" failed the suite. Keep extension literals OUT of tsx comments.
- Evidence: suite **1775/1**, ruff + ban-guard + tsc + build clean; CDP 12/12 on
  a throwaway server + REAL ingested job (play/seek/pause/stage-switch sync).

## UI-retirement T3 SHIPPED (2026-12-12, session 4e — video-behind-the-glass, lane A5)
Branch `ui-retirement-t3` (standing merge GO). Long-lived facts:
- **Decision D-T3-1 (`docs/spec/liquid-glass.md`, DATED):** the measured perf
  gate NO-GO'd a full-screen CSS `filter: blur()` over the animating video
  (14 fps median 66.7 ms @1920×1080 software rasterizer) — **test-fenced**
  (`tests/test_ui_retirement_t3_2026_12_12.py` fails on a `blur-` utility in
  `StudioAmbient.tsx`). The GO recipe: ambient video with NO blur of its own
  (low-res M1 proxy upscaled = intrinsically soft) + the glass panels' own
  `backdrop-filter` doing the blurring (≤2-stack guard held at 60 fps with
  the full chrome stack, 390px under 6× CPU throttle). Never "improve" the
  ambient by adding a CSS blur — the numbers are in D-T3-1.
- **`components/StudioAmbient.tsx` contract:** fixed `inset-0 -z-20` (BELOW
  the S1 `-z-10` washes, so washes tint it) + `pointer-events-none` +
  `aria-hidden` + `data-role="studio-ambient"`; video `muted loop
  playsInline`, `scale-[1.03] object-cover`, `tabIndex=-1`; ONE solid dim
  veil `bg-env/60` (theme-aware token, no gradient syntax). Motion policy:
  plays ONLY while `visibilityState === "visible"` AND NOT
  `prefers-reduced-motion` — event-driven, no rAF loop; reduced/hidden rests
  on the first frame (the honest poster mode = the card's fallback
  semantics). Mounted by `StudioPage` ONLY, gated `has_proxy && proxy_url`
  (zero-is-valid). Studio-only is PINNED (other pages + App shell must not
  import it).
- **Same proxy URL as the workspace player on purpose** — the browser dedupes
  the media resource (one download). If double bandwidth ever shows up in a
  profile: `preload="metadata"` + play-on-canplay, NOT a second fetch path.
- Perf-harness pattern for future glass-over-media work: `/tmp/t3perf`
  (probe page + zero-dep CDP rAF sampler + `long-animation-frame` observer,
  sanity-checked throttling) — reuse before debating frame cost.
- Evidence: 8 pins, suite **1789/1**, ruff + ban-guard + tsc + build clean,
  CDP 12/12 on a seeded throwaway server with a real proxy.

## Video-editor V0 SHIPPED (2026-12-12, session 4f — window→clip core + format mirror, lane B1)
Branch `video-editor-v0` (standing merge GO). Backend-only (no SPA change);
long-lived facts for B2/S4a:
- **Decisions D-V0-1…D-V0-5 (card `docs/spec/cards/video-editor-2026-12-11.md`,
  DATED):** window→clip BYPASSES the candidate registry (quickclip semantics —
  `weighted_score = 0.0` honest; provenance rides the EXISTING
  `forced`/`force_reason` channel, default reason `"manual window pick"`);
  gate is STRICT 30–180 s (`overrides.effective_cut`, `legacy_ok=False`) and a
  rejected window writes NOTHING; window clips inherit `jobs.format` (Q4 rule).
- **New core:** `qc_actions.create_clip_from_window(job_id, start, end, reason,
  cfg, conn)` — same lockstep as `force_select` (one worker lock,
  `clip_plans.json` append + `clips` upsert, `fallback_metadata` over the
  WINDOW transcript, immutable artifacts never written). Apply-halves:
  `mutations.apply_window_clip` / `apply_clip_format`.
- **New JSON mirrors:** `POST /api/ui/jobs/{id}/clip-from-window` (`start`,
  `end`, optional `reason`) + `POST /api/ui/clips/{id}/format` (`format`) —
  the Q4 apply-half (`qc_edits.set_clip_format`) was previously reachable ONLY
  through the layout form. Both flatten JSON bodies through the R5 coercion
  helpers; standard `{"ok","message","redirect"}` / `{"error"}` shapes.
- **`_clip_row_json` now ships `format`** (additive) — the SPA's reframe stage
  and clip cards can show each clip's current preset.
- **B2/S4a gotcha (D-V0-3):** the studio envelope's `regions` do NOT yet carry
  `format` — add it there if the reframe stage needs it; the clip-rail row
  already does. Score-badge honesty: window clips carry 0.0 + `forced` — a
  badge must not imply a real M5 score (D-V0-5).
- Evidence: 20 pins red-first (`tests/test_video_editor_v0_2026_12_12.py`),
  suite **1809/1**, ruff + ban-guard clean.

## Studio S4b SHIPPED (2026-12-12, session 4h — reframe stage UI, lane B3)
**S4b SHIPPED** (session 4h, branch `studio-redesign-s4b` off `main` @ `3f57cea`,
merged under the STANDING MERGE GO). Long-lived facts for future sessions:
- **`components/TrackingBoundary.tsx`** — draws the S4a `tracking_overlay` over
  ANY host `VideoPreview` (children mount inside the player frame; S2 invariant:
  the boundary must ride the WORKSPACE player, never a second `<video>`).
  Honesty pins future lanes must not break: HOLD-STEP (latest key at-or-before
  the rAF clock — `sampleBoxes()` is PURE + exported), display downsampling
  `KEY_STEP_S = 0.05` (first key per bucket wins), clock outside
  `[clipStart, clipEnd]` → renders NOTHING (zero-is-valid), 2px `border-ok`
  rect + role label, %-placement from the normalized 0..1 boxes.
  **CDP-caught bug to never regress:** the clock queries the `<video>` from
  `boxRef.parentElement` — the video is a SIBLING, not a descendant of the
  overlay container (pins + tsc were green while the boundary never drew).
- **`components/ReframeStage.tsx`** — the studio "reframe" stage: `ASPECTS`
  is EXACTLY the `FormatPreset` enum vocabulary (drift-fenced BOTH directions
  against `FormatPreset` in `tests/test_studio_s4b_2026_12_12.py` — add a
  preset → add the pill); format commits ride the V0 `POST /clips/{id}/format`
  JSON mirror (server message = toast); re-layout rides the EXISTING
  `/rerender` FORM mirror (`relayout=true`, Q6 durable task → Activity dock);
  the tier-2 burn proof is an EXPLICIT button on `POST /clips/{id}/preview`
  (`at` = playhead seconds — standing render-cost rule: never per-keystroke).
  Honest copy: "computed offline", CSS crop preview labelled as approximation;
  manual framing = the existing clip-editor layout knobs (V2 absorption — no
  keyframe scrubbing). NO safe-area guides (D-S4a-3 deviation carries).
- `VideoPreview` has an additive optional `objectFit` prop (R3/studio default
  unchanged); `lib/api.ts` ships `UiTrackingBox/Track/Overlay` + editor
  `tracking_overlay` + additive `format` on `UiStudioRegion`.
- CDP seed lesson (this lane): the mirror's honest refusals are TEST ASSETS —
  a 10 s seeded clip window proved the legacy 15 s floor live ("too short:
  10.000s < 15.0s"), and a seeded mezzanine+ass proved a SUCCESSFUL burn.
  Reuse `/tmp/s4b_seed.py`-style seeds (real ffmpeg media + real layout.json
  track) for any future overlay/reframe CDP work.
- Evidence: 12 pins red-first (`tests/test_studio_s4b_2026_12_12.py`), suite
  **1839/1**, ruff + ban-guard + tsc + build clean, **CDP 18/18**.

## Studio S5a SHIPPED (2026-12-12, session 4i — caption preset library, lane B4)
Branch `studio-redesign-s5a` (standing merge GO). DATA-ONLY lane (no SPA
change) — but it binds every future caption-UI lane. Long-lived facts:
- **The burn-consumed knob space is SMALLER than the 20-knob model
  (audit D-S5a-1, card §S5a).** `captions.words_to_ass` (M7a engine)
  consumes ONLY `font`, `size`, `margin_v`, side margins (`margin_l ==
  margin_r`, else `safe_right`), `max_words`, `max_line_chars`,
  `max_lines` (+`enabled`/`burn_in` on the RERENDER path). The ASS style
  line HARD-CODES bold=1, outline=4, shadow=0, karaoke-on, PrimaryColour =
  white, SecondaryColour = yellow. So `primary`/`highlight`/`outline`/
  `shadow`/`bold`/`karaoke`/`safe_top` RESOLVE (4-layer stack + CSS preview)
  but NEVER reach the burn. **Any preset/Effects UI must label those knobs
  preview-only or fence them out** (fence pin lives in
  `tests/test_studio_s5a_2026_12_12.py`). Making the engine consume them =
  pipeline change → own future card.
- **D-S5a-4 (discovery, OPEN):** `stages/render.py` burns the RAW cfg —
  `plan.style_id`/`caption_overrides`/`job_overrides` apply ONLY via
  `rerender._ass_text`. A style set before a FIRST render does not show
  until rerender. Recorded, not fixed (do not "fix" inside a UI lane).
- **The library is now 8 presets** (`default`, `compact` + `boldkar`,
  `cleanlower`, `podstack`, `hookfirst`, `broadcast`, `quiet`); new presets
  set ONLY consumed identity knobs and carry NO `layout` section (D-S5a-2).
  `load_styles` picks up `assets/styles/*.json` with zero code change;
  default/compact are frozen (sha256 pins) — changing them is a dated spec
  decision. `assets/styles/refs/<id>.png` (+`.ass` provenance) = the burned
  assay reference for every preset — S5b miniatures use these or a CSS
  approximation pinned to them; regenerate with
  `python scripts/style_assay.py` (CPU ffmpeg+libass, never in tests).
- **Envelope exposure (card item 8, verified+pinned):** the R3 editor
  envelope already ships `styles` (`{id, label}`); `GET /api/styles` lists
  the library at runtime. S5b needs NO new endpoint.
- `margin_v` ≤ 900 + engine-fixed bottom-center alignment → "high
  placement" tops out at the upper-middle third; true top placement is a
  pipeline change (same future card as the D-S5a-1 knob consumption).
- Evidence: 22 pins (`tests/test_studio_s5a_2026_12_12.py`), suite
  **1861/1**, ruff + ban-guard clean; 2 m9 completeness pins re-aimed
  equality→superset when the library grew (pattern to reuse).

## Studio S5b SHIPPED (2026-12-12, session 5b — caption studio stage, lane B5)
Branch `studio-redesign-s5b` (standing merge GO). Long-lived facts for
every future caption/stage lane:
- **`components/CaptionsStage.tsx`** — the studio "captions" stage:
  preview-left = a STAGE-LOCAL `VideoPreview` over the clip's
  `final.mp4` with `CaptionOverlay` inside (D-S5b-1 — the workspace
  player above is a SEPARATE node and must survive stage switches;
  pinned + CDP-proven); glass panel-right = Presets/Font/Effects
  `GlassTabs`; `data-role="captions-stage"` CDP hook. Preset drafts
  expand from the editor envelope's additive `styles[].caption`
  (D-S5b-2 — no new endpoints); apply = the EXISTING caption mirror via
  `captionBody`; re-render + explicit tier-2 burn proof over the
  existing mirrors; no autosave. Unrendered clip → placeholder, knobs
  stay editable (zero-is-valid).
- **`lib/captions.ts`** — the ONE caption-knob carry (`CAPTION_KEYS`,
  `captionBody`, `K_OUTLINE`/`K_SHADOW` assembled consts). BOTH the R3
  editor and the studio stage import it; a pin drift-fences the key
  list against `mutations.py`'s `_CAPTION_*` parse sets. NEVER write a
  partial commit body — `set_caption_overrides` REPLACES the layer.
- **`CaptionOverlay` clock discipline:** the overlay's rAF clock must
  query the video via `boxRef.current?.parentElement` — the `<video>`
  is a SIBLING inside the `VideoPreview` host box. An own-subtree
  query silently never advances the clock (latent R3 bug, fixed in
  S5b; same class as the S4b TrackingBoundary catch). Reuse this
  pattern for any new overlay over a player.
- **Effects-tab honesty vocabulary (D-S5b-3):** unconsumed knobs carry
  "preview-only — does not reach the burn yet" (primary/highlight/bold/
  outline/shadow/karaoke/safe_top/safe_zone_platform, per D-S5a-1);
  `safe_right` carries its exact conditional note (consumed ONLY as
  the side-margin fallback when margin_l != margin_r — rerender.py
  M9e-J1); enabled/burn_in/hook_enabled are consumed by the rerender
  pipeline. Colors edit as hex and convert to ASS `&HBBGGRR&`
  (`hexToAss`/`assToHex`, BGR order — source-fenced).
- Scanner-trap reminder (recurring): keep the bare words
  `shadow`/`outline`/`gradient` out of tsx sources AND comments —
  ride `K_OUTLINE`/`K_SHADOW`; the ban-guard reads comments too.
- Evidence: 14 pins (`tests/test_studio_s5b_2026_12_12.py`), suite
  **1880/1**, ruff+ban-guard+tsc+build clean, CDP 20/20 seeded.

## 2026-12-12 S6a investigation (docs-only, lane B6 — facts S6b will need)
- **Discovery contract is DESIGNED but NOT built** — `docs/spec/studio-discovery.md`
  is the canonical draft: `discovery.json` artifact (latest pass per job) +
  ADDITIVE `discovery` field on the EXISTING studio envelope
  (`GET /api/ui/jobs/{id}/studio`), `null` = zero-is-valid. **Zero new
  endpoint families** (D-S6a-4) — S6b reads it like every other stage section.
- S6b (Discover stage) is HARD-BLOCKED until the eval verdict exists (no fake
  UI); the eval is a user-supervised GPU session (BLOCKED.md + doc §6–§8).
  If the verdict is NO-GO, S6b ships only the honest "discovery unavailable"
  state.

## Studio S7 SHIPPED (2026-12-12, session 5e — export/publish stage, lane B8)
Branch `studio-redesign-s7` (standing merge GO). Long-lived facts for any
future export/publish UI work:
- **The export stage's data ships on the studio envelope (D-S7-1).** The
  region rows of `GET /api/ui/jobs/{id}/studio` carry `video_url`,
  `thumbnail_url`, `duration_s` (render.json truth — null until rendered,
  zero-is-valid) and `platforms` (`posts.POST_PLATFORMS`, the ONE shipped
  vocabulary). Optional fields in `UiStudioRegion` — a stale server degrades
  to the honest "server has not caught up" state. NO new endpoints.
- **`ExportStage.tsx` action bar = existing mirrors ONLY (D-S7-2):**
  download = D1 `/media?...?download=1` (rendered-gated); Post… =
  `#/clip/<id>/posting` deep-link (the R4 sheet keeps eligibility/dry-run/
  typed-LIVE — m10-7 two-step untouched); re-render + QC approve/reject =
  the existing rerender/QC mirrors (`postApi`; envelope refetch via
  `onMutated` never fakes a badge). Re-render cache-busts the preview
  (`?v=queuedAt`) so the player refetches the new final.
- **Platform live-proof status is STATIC pinned ops truth (D-S7-3):**
  `PLATFORM_STATUS` in ExportStage.tsx — `youtube_shorts` LIVE-PROVEN
  (m10/Y2, two real uploads 2026-12-10); `tiktok`/`instagram` PENDING user
  credentials; `manual` = local export. Fence: the status-map key-set ⊆
  `POST_PLATFORMS` and the status strings are pinned — wiring real proof
  state from the server is a future lane.
- **Scanner-trap 6th recurrence:** the O1 upload-allowlist pin
  (`tests/test_opus_intake_o1_2026_12_12.py`) scans SPA sources for
  extension literals (`mp4`/`webm`/`mkv`/`m4v`) — even in tsx COMMENTS.
  Prose in `web/ui/src` must never contain those tokens.
- Evidence: 9 pins (`tests/test_studio_s7_2026_12_12.py`), suite **1889/1**,
  ruff + ban-guard + tsc + build clean, **CDP 23/23** (workflow walk source →
  reframe → captions → export → posting sheet per the card's recorded
  amendment; real video decode; approve badge flip via server refetch;
  390px; console clean).

## Dashboard-evolution D0 SHIPPED (2026-12-12, session 9 — sidebar IA / nav refresh, loop lane D0)
Branch `dashboard-evolution-d0` (standing merge GO). Card
`docs/spec/dashboard-evolution-2026-12-12.md` (NOTE: at `docs/spec/`, NOT
`docs/spec/cards/`). Long-lived facts for every future dashboard lane:
- **The sidebar nav grammar is now sectioned (D-D0-1…3):** Create (Home `#/` ·
  My Projects `#/projects` · Asset Library `#/assets`) · Post (Outbox `#/posts`)
  · System admin-only (GPUs `#/gpu` · Users `#/users`). Section headings
  (`Create`/`Post`/`System`) are EXPANDED-STATE-ONLY (`!collapsed` +
  `hidden md:block`) — the collapsed/icon rail is unchanged. CDP hook:
  `data-role="sidebar-nav"` on the `<nav>`.
- **Interim route mapping (D-D0-1 — UPDATED by D1):** `#/` stays valid
  redirect-free and still renders JobsPage (D2 reworks it into the real Home);
  `#/projects` NOW renders the dedicated ProjectsPage (D1 replaced the alias —
  see the D1 section below); `#/assets` renders
  `AssetLibraryStub` in App.tsx (D3 replaces the stub with the real library —
  keep the route).
- **Identity chip (D-D0-2):** brand row = logo + "ClipperQC" + username/role
  from the EXISTING `/api/ui/me` fetch (uimutate.py; `username`/`role`/`admin`).
  Empty username or fetch failure → brand only (honest). No fabricated team/
  plan data — fenced by `tests/test_dashboard_d0_2026_12_12.py`.
- **Fake-Opus-items fence (card §4E):** no Calendar/Analytics/Social-accounts/
  API-access nav entries — a source-level pin fails on those tokens in
  `Sidebar.tsx`. Keep it that way until backends exist.
- **Back-links:** the jobs-list back destination is `#/projects`
  (JobDetailPage BackLink + ClipEditorPage error link re-aimed in D0) — new
  deep pages link back there, not to `#/`.
- Evidence: 9 pins `tests/test_dashboard_d0_2026_12_12.py` (grammar, routes,
  fences, dist freshness), suite **1935/1**, ruff+ban-guard+tsc+build clean,
  **CDP 20/20** (throwaway :8547, auth off — `me` empty username + admin true
  exercises the brand-only chip path live).

## Dashboard-evolution D3 SHIPPED (2026-12-12, session 12 — Asset Library, loop lane D3)
Branch `dashboard-evolution-d3` (standing merge GO). Long-lived facts:
- **`GET /api/ui/assets` (uispa.py) is the Asset Library's ONE endpoint** —
  read-only, disk-truth: the jobs+clips tables + per-job `clip_plans.json`
  titles are the census; `stat` votes on existence. Row ids
  `source:<jid>` / `proxy:<jid>` / `<type>:<jid>:<cid>`; db-claims-rendered
  (`rendered`/`approved`) + file-gone → `exists:false` (the missing badge —
  never a silent vanish, never a broken player); never-rendered clips emit
  NO row; **exports are never separate assets** — additive `exported` bool
  on clip rows; source `url` only when the resolved path is under the data
  root (else `null` — traversal-pinned; `/media` stays root-only). Params:
  `type` ∈ all/source/proxy/clip/thumbnail/caption, `q` (title/client/
  clip_id/job_id), `sort` ∈ recent/oldest/largest — unknown vocabulary = 422
  `{"error": …}`. Server sorts: three STABLE passes, missing rows always
  last, id-asc tie-break.
- **`#/assets` renders `pages/AssetLibraryPage.tsx`** (the D0 stub is DELETED).
  ONE fetch of the whole index; chips-WITH-COUNTS/search/sort are
  CLIENT-SIDE (D-D1-4 precedent — the server params stay the pinned API
  contract). Explicit-column grid (S0 lesson): `grid-cols-1 sm:grid-cols-2
  lg:grid-cols-3`. Video previews are lazy (`preload="none"`, clip thumbnail
  as poster); thumbnails lazy `<img>` with onError-hide; captions are
  download-only file rows (listed, never previewed); downloads use the G7
  `?download=1` anchors. CDP hooks: `data-role="assets-page"` /
  `"asset-filters"` / `"asset-card"`.
- **Client sort must mirror the server's missing-rows-last rule** — the
  inverted comparator (`Number(a.exists) - Number(b.exists)`) was a real
  CDP-caught bug (`59cfb85`). If you touch `sortAssets`, re-run the sort
  probe.
- **Throwaway smoke servers need `CLIPPER_WEB_AUTH=0`** — the repo
  `config.yaml` sets `web.auth: true` and the env override beats the yaml;
  a bare launch auth-locks the whole CDP run. Also: seeds must be realistic
  (unrendered clips carry NO thumbnail/caption artifacts — disk truth
  indexes whatever the seed writes), and `pkill -f` patterns must not match
  the launcher's own command line.
- Evidence: 12 pins `tests/test_dashboard_d3_2026_12_12.py` (disk-vs-API
  parity, missing flip, traversal, 422 ×2, empty, exported, page/route/types,
  dist freshness), suite **1970/1**, ruff+ban-guard+tsc+build clean,
  **CDP 18/18** (throwaway :8571, `/tmp/d3data`, auth off).

## Dashboard-evolution D1 SHIPPED (2026-12-12, session 10 — My Projects page, loop lane D1)
Branch `dashboard-evolution-d1` (standing merge GO). Long-lived facts for
future dashboard lanes:
- **`#/projects` renders `pages/ProjectsPage.tsx`** (the D0 jobs-list alias is
  gone on the projects side). `#/` STILL renders JobsPage unchanged until D2 —
  D2 reworks `#/` into the real Home and absorbs/retires JobsPage's sections
  (D-D1-1's promised absorption point). Grid is the DEFAULT view; the
  grid/list toggle persists in `localStorage["clipper.ui.projectsview"]`
  (the sidebar/theme persistence pattern). CDP hooks:
  `data-role="projects-page"` + `data-role="project-card"` (grid cards).
- **ONE shared row module — `components/JobRow.tsx`:** JobRow + ClipThumbs +
  JobActions + `useJobActions`/`runActionState` (RUN/RE-RUN/delete: mirror
  calls, R-a delete animation → dock inbox) + RunqSummary all live there;
  JobsPage and ProjectsPage BOTH consume it. NEVER fork a second copy of row
  behavior — extend the module (the P5c/S2d pins now point at this file).
- **`GET /api/ui/jobs` ships `client`** (D-D1-2 — the one sanctioned additive
  field; joined the SAME single-pass SELECT in uispa.py, optional `client?` on
  `UiJob`). The R0 envelope pin asserts it ships. No per-status clip-count map
  exists — counts are `clip_count` + `rendered_count`.
- **Jobs-list thumbs come from `clip_plans.json`, NOT DB rows** —
  `_clip_rail` reads the artifact; a seed that only inserts `clips` rows gets
  `rendered_count: 0` + empty `thumbs` (CDP-seed lesson, recorded in the card).
- **Search/filter/sort are CLIENT-SIDE** (D-D1-4 — revisit server-side only
  >500 jobs): search = case-insensitive substring over prettyTitle-title /
  client / niche; filter chips all/needs-you/in-flight/done/failed with
  unknown states visible under "all" only; sorts newest/oldest/most-clips.
  Polling discipline unchanged: 2.5 s ONLY while `dbBusy || runq.busy`.
- Evidence: 12 pins `tests/test_dashboard_d1_2026_12_12.py`, suite **1947/1**,
  ruff+ban-guard+tsc+build clean, **CDP 24/24** (seeded throwaway :8561, auth
  off). Harness lessons: CDP runs need a FRESH seed + FRESH browser profile
  (localStorage prefs + deleted rows survive re-seeds otherwise); probe the
  component's REAL DOM contract, not assumed markup.

## Addendum (2026-12-13 session 13 — surface-purpose contract + Phase F)

- **Surface purposes are now a pinned contract** (card
  `docs/spec/cards/product-refinement-2026-12-13.md` §0.1, enforced from
  lane F1): **Home** = act-now (intake + recipes + RECENT activity + attention
  ROUTING — never a jobs list); **Projects** = the only jobs-list surface
  (states/clients/search/filter/sort/RUN); **Assets** = reusable material
  index (disk-truth rows; jobs only as used-in context). Studio = the
  assembly place (project cards open it directly from F2). Glass paradigm extended to
  Outbox/Users in F3 (2026-12-13: GlassCard containers + glass-ctl buttons + PillInput,
  behaviour-identical — pins in `tests/test_refinement_f3_2026_12_13.py`);
  GPU landed in F4 (2026-12-13): GlassCard containers + glass-ctl buttons +
  PillInput/glass power form, and VISIBLE process identity — the label is a
  PURE BACKEND function `hostmon.process_label` surfaced as the ADDITIVE
  `label` field on every `GET /api/gpu` process row (zero new endpoints),
  rendered INLINE (`p.label ?? p.name`, full cmdline as tooltip).
  Pins: `tests/test_refinement_f4_2026_12_13.py`. The studio Candidates
  stage landed in F5 (2026-12-13): the ADDITIVE `registry` field on the
  studio envelope via the SAME `routes.candidate_registry` helper as the
  job-detail envelope (parity-pinned; zero new endpoints/fetch families);
  `CandidatesStage.tsx` is NAVIGATION-ONLY (selected rows deep-link to
  the clip editor through an exact refined-cut→region join ≤0.01 s, miss
  → job page; QC mutations stay on the job page until its retirement
  lane); quick-mode gates the score pill (QuietBadge); the decision
  vocabulary is a parity-pinned copy of the job page's. Pins:
  `tests/test_refinement_f5_2026_12_13.py`.
- **Phone-fit law applies to data tables too** (F4 CDP lesson): fixed
  columns (pid/user/MiB) escaped the GPU card at 390px — non-identity
  columns collapse below `sm` (`hidden sm:block` + `truncate`), identity
  columns stay. Probe EVERY route for `scrollWidth > clientWidth` — a
  control run (other routes clean) is how the offender was isolated.

## Product-refinement F6 SHIPPED (2026-12-13, session 19 — Discover stage honest status panel, loop lane F6)
Branch `product-refinement-f6` (standing merge GO). Long-lived facts for
the Discover stage:
- **The Discover stage is now `components/DiscoverStage.tsx` — a STATIC
  honest status panel, not a stub** (the S7 stub-survival pin re-aimed:
  `discover:` must stay out of STUBS; STUBS is now EMPTY `{}` — the
  StageStub fallback still covers unknown stages). The S6a eval verdict is
  EVAL-PENDING; the panel states what discovery is (Option A re-ranks the
  EXISTING M4 corpus, advisory, rank-limit), the frozen decisions
  D-S6a-1…5, the frozen eval bar G1–G5, the EVAL-PENDING status + reason,
  and the unblock path (BLOCKED.md + `docs/spec/studio-discovery.md`
  §6–§8).
- **CONTRACT FROZEN (D-F6-1):** NO `discovery` field on the studio
  envelope, no artifact reader, no fetch — pins in
  `tests/test_refinement_f6_2026_12_13.py` fence `api.ts` +
  `uimutate.py`/`routes.py` against premature wiring. The BUILD sub-step
  (additive `discovery` envelope field per D-S6a-4) ships ONLY on a GO
  verdict; a NO-GO verdict re-aims the panel to the permanent
  "discovery unavailable" state (D-S6a-5 wording, D-F6-3).
- CDP hook: `data-role="discover-stage"`. Evidence: 8 pins red-first,
  suite **2032/1**, CDP 15/15 first run; review 0 hard / 2 judgements.
- **F7 SKIP fact (product-refinement, 2026-12-13, session 20 — binds any
  future manual-crop work):** the studio Reframe stage has NO manual crop
  drag/commit surface, BY DESIGN of the skip: the layout mirror
  (`uimutate.api_layout` → `mutations.apply_layout` → `_layout_from_data`)
  carries ONLY `score_threshold`/`face_follow_enabled`/`follow_persistence_min`
  (`LayoutOverrides`, `extra="forbid"` — no geometry, nothing smugglable);
  `layout_source="manual"` means a forced layout CHOICE, not a manual crop
  window; crop geometry is owned by the M6e layout stage + render
  (`layout.json`/`crop_path`). Any manual-crop feature needs an own card
  (additive contract field + clamp helper + `--relayout` semantics + render
  consumption) BEFORE UI — scoping sketch in card §F7. Do NOT ship a drag
  editor without its commit channel (no-op control = the trim-incident class).
  F8 (batch layout) is unaffected — it rides `/format` + the layout knobs.
  **UPDATE 2026-12-13 (session 27): the channel now EXISTS — G1–G4 shipped
  `POST /api/ui/clips/{id}/manual-crop` (see the G4 section below); G5 is
  the UI lane that consumes it.**

## Product-refinement F8 SHIPPED (2026-12-13, session 21 — Reframe batch layout updates, loop lane F8)
- **`components/BatchReframeSection.tsx`** — studio ReframeStage multi-select
  applying format/style-preset/layout-knobs to N clips through the EXISTING
  per-clip mirrors ONLY (`POST /api/ui/clips/{id}/format` for format-only
  changes; ONE `POST /api/ui/clips/{id}/layout` for style/layout, which also
  consumes `format`). The job-page m9-13 BatchApplyPanel is a DIFFERENT
  surface (server-side two-phase + one-step undo) and is NOT duplicated.
- **THE CARRY (D-F8-2, binds any future /layout caller):** `apply_layout`
  REPLACES the style + MERGES font/platform onto the caption layer + REPLACES
  the layout layer — a partial POST wipes what it does not carry. The studio
  envelope's regions therefore ship FOUR additive carry fields
  (`style_id`/`font`/`safe_zone_platform`/`layout_overrides`, same rail plan,
  zero new endpoints; optional in TS — a stale server degrades to an honest
  note, format-only batch). Batch default = keep-current-PER-CLIP (an
  untouched knob carries that clip's current value; never clears).
- **Two-phase (D-F8-3/4):** `computeBatchPlan` is a PURE export (zero
  network/writes — source-pinned); APPLY is gated on the preview + ≥1
  changed clip; `applyAll` is a SEQUENTIAL per-clip loop (the worker lock
  forbids parallel — `Promise.all` is fence-forbidden), own try/catch,
  verbatim server rows, "N updated · M failed" summary, NO fake undo.
- **`onMutated={load}` appears exactly twice in StudioPage** (ExportStage +
  ReframeStage — pinned; a third mutating stage follows the same pattern).
- **Seed/CDP lessons (recurrence-proof):** the mutation mirrors 404 with
  "no row in the clips table" unless the seed writes `db.create_clip` twins
  for every plan; a flock-holding sidecar must `mkdir -p <data>/run/` FIRST
  (a dead holder silently reads as "lock not enforced"); the browser console
  logs intentional non-2xx probe responses — filter probe artifacts from
  console-clean checks.
- Evidence: 16 pins red-first (`tests/test_refinement_f8_2026_12_13.py`),
  suite **2048/1**, CDP **32/32** (held worker lock → 3 verbatim 409 rows +
  zero disk writes; carry preserved; format-only pass; 390px).

## Product-refinement F9 INVESTIGATION COMPLETE (2026-12-13, session 22 — Reframe intelligence map, loop lane F9, docs-only)
- **`docs/spec/studio-reframe.md` is the design record for any future
  reframe-intelligence UI work.** Binding facts for the UI side:
  - The honest feature name is **"speech-linked crop focus"** — NEVER
    "active speaker detection" (D-F9-2: we correlate transcript speech
    timing × face-track presence; there is no per-speaker voice
    attribution). Any future UI copy must carry this limit.
  - Contract draft (§6): additive optional `focus` spans +
    `genre`/`genre_evidence` on the layout artifact — the SAME
    additive-default/stale-server-degrades pattern as the F5 registry and
    F8 carry fields. Zero new endpoint families expected.
  - Everything is ADVISORY (D-F9-4): no build may alter `decide_layout` or
    render output without the user's explicit opt-in via the existing
    `layout_source="manual"` channel; a BUILD card of its own is required
    (card §3). Eval bar G1–G5 is FROZEN (§7) — no UI ships over
    hypothetical focus/genre data before a GO verdict (the S6b no-fake-UI
    rule).
  - Tier 1 needs ZERO GPU (pure correlation over persisted artifacts) —
    the eval is CPU-only runnable, unlike S6a.
- **PHASE F COMPLETE — the ordered loop queue is EMPTY; the next
  `/next-lane` run prints LOOP-DONE.**

## Manual-crop G4 SHIPPED (2026-12-13, session 27 — mirror + service, loop lane G4)
Branch `manual-crop-g4` off `da093d3` (standing merge GO). Backend-only —
NO SPA change (G5 owns the studio UI). Long-lived facts for G5 + future
crop work:
- **`POST /api/ui/clips/{id}/manual-crop`** (uimutate.py, after
  `api_rerender`) — set/replace windows or clear (clear = back to AI, the
  reset path). Body = STRUCTURED JSON `{"windows": [{"start_s":…, "end_s":…,
  "center_x":…, "center_y":…}], "clear": <bool?>}` — NOT the `_flat_form`
  scalar vocabulary (windows are a nested list); G5's fetch must send this
  shape. `clear: true` ≡ empty/absent windows → `None`; clear wins if both.
  Success `{"ok","message","redirect"}` (message ends "· re-render queued"
  or the honest "· re-render already queued"); failures `{"error"}` at
  422 (verbatim `ManualCropError` text: overlap/sorted/bounds/duration +
  concrete body-coercion errors) / 404 (unknown clip — checked BEFORE 422).
- **One copy of everything:** `qc_edits.set_manual_crop` (worker lock,
  validate-before-write — a 422 leaves `clip_plans.json` + the `clips` row
  byte-identical; duration bound = the clip's EFFECTIVE-CUT length) +
  `mutations.apply_manual_crop`/`_manual_crop_from_body` (the body-parse
  copy; `_MC_WINDOW_FIELDS` derived from `ManualCropWindow.model_fields` —
  a contract change surfaces there automatically).
- **The commit always enqueues the EXISTING Q6 rerender task**
  (`{"relayout": false, "cpu_render": false}` — a manual crop NEVER
  relayouts, G2 verdict 2); dedupe honesty: a pre-queued task → 200 "already
  queued", never 409 after a saved write.
- **F7-skip fact update:** the F7 lane's blocker ("no commit channel") is
  RESOLVED by G1–G4 (card `docs/spec/cards/manual-crop-2026-12-13.md`);
  G5 is the UI lane that consumes this mirror. G5 owns any additive
  envelope reads it needs (e.g. current `manual_crop` for the AUTO/MANUAL
  badge — rail-plan discipline, same as F8's carry fields).
- Evidence: 15 red-first pins (`tests/test_manualcrop_g4_2026_12_13.py`),
  suite **2130/1**, ruff + ban-guard clean; spec-first verdicts `eb953eb`,
  feat `0603efb`; review 0 hard / 3 judgements.

## Manual-crop G5 SHIPPED (2026-12-13, session 28 — studio ReframeStage manual controls, loop lane G5; PHASE G COMPLETE)
- **Envelope:** ADDITIVE `manual_crop` on the CLIP EDITOR envelope
  (`uimutate.py` `_clip_editor` — `resolve_manual_crop(plan)`, always present;
  `manual:false` IS the AUTO state; the STUDIO region is fenced untouched by
  a pin). TS: optional `manual_crop?` on the editor clip type → stale server
  degrades to honest AUTO. Settles the G4 verdict-7 deferred decision.
- **`components/ManualCropPanel.tsx`** (studio Reframe stage, renders when
  the envelope is in): AUTO/MANUAL QuietBadge (reads the RELOADED envelope,
  never the toast) → on-demand opener → own native-aspect VideoPreview over
  the FULL proxy (the panel's player is the drag surface; stage player keeps
  the format frame) + normalized window rect (four dimmed scrims + hairline
  rim) + pointer-capture drag (`setPointerCapture`) + arrow-key nudge +
  TIME-EXTENT segment strip (two `role="slider"` edge handles — "resize" =
  duration per D-G5-2; spatial w/h stays format-derived per D-MC-1) +
  TWO-PHASE LOCAL draft → explicit APPLY (a fresh seed is NOT dirty —
  `touched` flag; CDP-caught) + RESET TO AI = POST `{clear:true}` on the
  SAME G4 mirror (no second endpoint) + >1 SAVED window BLOCKS the editor
  with an honest note (no silent loss, D-G5-4) + re-render queued message
  (`onCommitted` clears previewAt + reloads the envelope).
- **`lib/manualcrop.ts`** (JSX-free pure helpers, node-testable):
  `cropCellFractions` — MIRRORED FROM `layouts._track_window` (w = source_w
  − 2·max(x,0), h likewise; degenerate axis = full extent); `clampCenter` —
  MIRRORED FROM the merge origin clamp (center ∈ [w/2, 1−w/2], degenerate
  axis pinned 0.5); `clipDuration` (mirrors `overrides.effective_cut`);
  `ratioParts` (FormatPreset w/h split for the strip); r2/r4 FLOOR rounding
  (never UP past the server's duration bound); STEP_PX=1, EDGE_STEP_S=1,
  NUDGE=0.001 (Shift ×10). THE NODE HARNESS IS THE FENCE:
  `tests/test_manualcrop_g5_2026_12_13.py` runs the REAL TS through
  `node --experimental-strip-types` against the ACTUAL Python `_track_window`
  + `resolve_manual_crop` + `effective_cut` — client/server drift fails the
  suite (node-missing → skipif, not a silent pass).
- **CDP 22/22 lessons (all three cost time this lane):** (1) CDP
  `Input.dispatchMouseEvent` coords are VIEWPORT coords — a below-the-fold
  panel drags into the void; scroll it into view first (or a tall viewport).
  (2) Orphan chrome from a crashed smoke run keeps polling the STOPPED
  server; its `ERR_CONNECTION_REFUSED` console noise lands in the NEXT
  run's buffer — check for orphans before blaming the app. (3) Re-seed
  between runs (a crashed run can leave 2 windows on disk → the panel
  correctly opens BLOCKED); bracket pkill patterns (`chrome-headless-shel[l]`)
  or pkill matches your own shell.
- Evidence: 15 red-first pins, suite **2145/1**, ruff + ban-guard + tsc +
  build clean; verdicts `3dded75` → feat `3609db2` + `f3cf4f2`; review
  0 hard / 3 judgements (card §G5 lane outcome). **PHASE G COMPLETE — the
  ordered loop queue is EMPTY (LOOP-DONE).** Viewing needs `clipwebrestart`
  (user-managed).

## Subject-track UR-4a SHIPPED (2026-12-15, session 33 — selection API + candidate persistence, loop lane UR-4a)
- **Facts UR-4b (studio subject-pick UI) builds on — all live on `main`:**
  - **Mirrors:** `POST /api/ui/clips/{id}/selection` body
    `{"track_ids": [<int>, ...], "prompt"?: null}` (set/replace;
    `{"track_ids": []}` or `{"clear": true}` = CLEAR) and `DELETE
    /api/ui/clips/{id}/selection` (≡ clear). JSON ints ONLY (bools/floats/
    strings/unknown keys → concrete 422 `{"error": text}`); 404 before 422.
    A saved write enqueues the Q6 rerender task (`relayout=false`) — a
    pre-queued task reads as 200 "already queued", never 409.
  - **Studio envelope (`GET /api/ui/jobs/{id}/studio`) region rows gained
    3 ADDITIVE fields:** `selection` (`{track_ids, prompt}` or null),
    `candidates` (`CandidateTrack` JSON rows or null — `thumbnail` is a
    `/media/...` URL ONLY when the JPEG exists, else null), `subject`
    (`{track_ids, degraded[]}` or null — `degraded[]` rows are UR-4b's
    amber-span source; honest D-ST-4 names `drift_forward`/`no_detections`).
    Optional in TS; stale server omits them → degrade honestly (the S3/F5
    additive precedent).
  - **The <2 s promise is structural:** selection writes change nothing
    visual until the queued rerender runs; the compile reads persisted
    artifacts only. No new endpoint, no polling contract.
  - **Honesty bar for the UI:** candidates are null until a layout run
    happened WITH the YOLO model present (`cfg.subjects.model_path` on
    disk — prod has NO model today, so the strip must render an honest
    "run layout with the subject detector installed" state, never an
    empty fake). Thumbnails use the MIDDLE box of each track (persisted
    rows carry no per-box confidences — card verdict-7 amendment).
- Evidence: 10 spec-first verdicts `81d3c78` → feat `8f7b62a`; 37 pins
  `tests/test_subjects_ur4a_2026_12_15.py`; suite **2258/1**, ruff +
  ban-guard clean; review 0 hard / 3 judgements. NO UI shipped in this
  lane — UR-4b owns ReframeStage mode toggle + candidate strip + pinned
  chips + overlay.

## Subject-track UR-4b SHIPPED (2026-12-15, session 34 — studio subject-pick UI, loop lane UR-4b)
- **What shipped (all on `main`):**
  - **ReframeStage mode toggle** = MOUNT EXCLUSION (verdict 2): two glass
    buttons `data-role="reframe-mode-adjust"` / `"reframe-mode-pick"`
    (default adjust); `ManualCropPanel` vs `SubjectPickPanel` — exactly
    ONE ever mounted. Pick is DISABLED with a concrete title when the
    selected clip has no candidates (prod today — inert by construction).
    Mode resets to adjust on clip change.
  - **NEW `components/SubjectPickPanel.tsx`**: candidate strip
    (`data-role="subject-candidate"` rows — thumbnail-if-exists + class
    label + `#id`, aria-pressed pin state), queue chips
    (`subject-chip`, pin order = priority), drag-pick over the
    native-aspect proxy (`subject-drag`; release SNAPS to the nearest
    persisted box at the playhead via pure `nearestPick`, honest miss
    note), subject timeline strip (`subject-seg` bands + `subject-degraded`
    amber spans, SAVED state only), two-phase APPLY (`subject-apply` →
    `POST .../selection {track_ids}`) / RESET (`subject-reset` →
    `{clear: true}`), orphan-saved-id BLOCK note, collapsed opener
    (`subject-open`) until opened.
  - **ONE additive studio-region field `subject_segments`** (resolved
    `TargetSegment` dumps, effective axis 0 = `cut_start`) via NEW
    `rerender.resolve_subject_timeline` — the compile path and the
    envelope share ONE build; computed only when selection SET +
    candidates exist; ANY failure → null (never fails the page). Region
    `subject` stays null until a re-layout/rerender compiles it —
    honest, don't "fix" it client-side.
  - **Pure `lib/subjectpick.ts`**: `QUEUE_PALETTE` (ONE palette),
    `DEGRADED_COLOR` amber (RESERVED for degraded spans, D-ST-4),
    `queueColor`/`activeBoxes`/`nearestPick`/`followedAt`/`togglePin`.
    JSX-free — pins run it through node.
  - **`TrackingBoundary` additive `subjects?`** (`TrackingHostState`):
    queue-colored labeled boxes (`data-role="tracking-subject"`), SAME
    hold-step + `KEY_STEP_S` downsampling discipline; unset/stale
    server → no boxes. StudioPage passes `subjects={tracking.subjects}`
    (ReframeStage lifts them with the overlay).
  - **Draft honesty (review fix `2bf460d`):** the panel's local queue
    draft is reseeded keyed on the SAVED id list (`savedKey`) — a poll
    refetch with unchanged selection must NOT wipe an unsaved draft.
- Evidence: 8 spec-first verdicts `83a8de4` → pins `51adbc1` → feat
  `8c19e59` + review fixes `2bf460d`; 20 pins
  `tests/test_subjects_ur4b_2026_12_15.py`; suite **2278/1**, ruff +
  ban-guard + tsc + build clean; review 0 hard / 2 judgements;
  **CDP 19/19** on a seeded throwaway server.
- **CDP harness lessons (binding for future web lanes):**
  - An ORPHANED chrome from a crashed CDP run squatting a FIXED
    `--remote-debugging-port` silently serves the NEXT run a STALE page
    (symptom: server says X, page renders not-X). Randomize the port +
    `pkill -f "chrome-headless-shel[l]"` (bracket so the pattern can't
    match the invoking shell) between runs.
  - Throwaway server: `CLIPPER_DATA_DIR=<tmp>` + a CWD `config.yaml`
    with `web: auth: false` (repo-root config.yaml has `auth: true`;
    the CWD file wins when present).
  - The pick editor honestly requires a real `proxy.mp4` in the job dir
    (seed one with ffmpeg lavfi testsrc2) — `has_proxy` false disables
    the picker opener by design.

## Subject-track UR-6a SHIPPED (2026-12-15, session 37 — eval harness, loop lane UR-6a)
- **NO UI change this lane** — `scripts/ur6_eval.py` (CPU eval runner) +
  20 pins; suite **2361/1**. Recorded here for one reason only: a
  **CORRECTION to a stale fact above (UR-4b block)** — the line
  "selected clip has no candidates (prod today — inert by construction)"
  is NO LONGER true: **the YOLO model IS installed**
  (`/mnt/rai-storage/clips/models/yolo11n.onnx`, sha256 exactly the
  `install_models.sh` pin; `config.yaml` `subjects.model_path` already
  points at it — verified by `scripts/ur6_eval.py` G6 hash check).
  Consequences: new layout runs auto-construct the subject detector
  (UR-4a producer, model-presence gated) ⇒ future clips CAN carry
  candidates and the pick UI is LIVE in prod; already-rendered clips
  keep `candidates: null` until a re-layout. Prod viewing still needs
  `clipwebrestart` for everything since session 3r.

## Studio-UX UX-1 SHIPPED (2026-12-16, session 39 — toast human-copy layer, loop lane UX-1)

Card `docs/spec/cards/studio-ux-2026-12-16.md` §UX-1 + verdicts D-UX1-1…4.
Facts future sessions need:

- **`src/clipper/web/ui/src/lib/humancopy.ts` is the ONE toast human-copy
  mapping** (pure, JSX-free, node-runnable). Every toast in the app renders
  through it INSIDE `Toaster.tsx` — the display chokepoint. ZERO call sites
  pass through it explicitly; NEVER map/copy toast text at a call site.
- Frozen ordered rules: worker-lock → "Another render or job step is running
  — try again in a moment."; post-lock → "A post is being processed right
  now…"; TaskAlreadyQueued verbatim; network (`Failed to fetch`/`Load
  failed`/`NetworkError…`) → connection copy; unknown ENGINEER strings (≥3
  path segments / `[Errno N]` / traceback / long hex) → FIXED human title +
  raw in `detail`; everything else verbatim (long → truncate + detail).
  `detail !== null` ⟺ the "details" disclosure shows (title≠raw).
- **SERVER WIRE STAYS ENGINEERING-STRINGS** (no backend change in this
  lane; a pin fences `worker.py`'s wire text). The ActivityDock inbox keeps
  the raw string — it is the durable detail surface.
- Toaster contract: icon per kind (`TriangleAlert` err / `Check` ok),
  `line-clamp-2` title, `data-role="toaster"` on the stack,
  `data-role="toast-detail"` on the disclosure; shell/dismiss/10 s
  auto-clear/`role="status"` unchanged (R1 hxflash-parity law intact).
- Test pattern: `tests/test_studio_ux1_2026_12_16.py` runs the REAL TS via
  `node --experimental-strip-types` over FROZEN PRODUCTION strings
  (pinned from `worker.py`/`post_worker.py`/`queue.py`) — extend the case
  list there when the mapping table changes, not just the TS.
- CDP harness lesson (new face): `pkill -f <pattern>` can match the
  invoking wrapper shell's OWN command line → SIGTERM self-kill (exit
  143) mid-script. Kill by PID, or use a pattern that cannot match the
  wrapper (bracket trick).

## Studio-UX UX-2 SHIPPED (2026-12-16, session 40 — source-stage audio visible state + gesture recovery, loop lane UX-2)

Card `docs/spec/cards/studio-ux-2026-12-16.md` §UX-2 + verdicts D-UX2-1…5
(+ the D-UX2-5 acceptance amendment). Facts future sessions need:

- **`src/clipper/web/ui/src/lib/audiostate.ts` is the ONE audio-state
  model** (pure, JSX-free, node-runnable): `deriveAudioState({hasTrack,
  audioErrored, videoPlaying, audioBlocked}) -> "none"|"on"|"blocked"|
  "error"` + the frozen honest-copy table `AUDIO_STATE_VIEW` (label +
  tooltip per state). **Honesty law: "blocked" manifests ONLY while the
  video is actually playing** — a paused blocked track is "on" (ready),
  never a stuck scary badge. Derivation order: no-track dominates →
  error → blocked-while-playing → on.
- **`VideoPreview` owns the element truth** and reports the DERIVED state
  through the ADDITIVE optional `onAudioState` callback (fires on every
  change + once on mount). It classifies the companion `play()`
  rejection: `NotAllowedError` → blocked (arms the gesture-recovery
  effect: document-capture `pointerdown`/`keydown` re-snap + retry,
  removed on success/unmount); any other rejection or the element
  `error` → honest error. The D-T2A-1 sync law (snap on play/seeked,
  `playbackRate` mirror, 0.25 s drift-resnap) is UNTOUCHED. Consumers
  that pass no callback (R3 editor, stage-local players) see zero change.
- **SERVER WIRE BYTE-IDENTICAL** — no backend change in this lane; the
  studio envelope keeps the exact additive `audio_url` contract from
  T2-audio (a pin fences `uimutate.py`'s `audio_url` count == 1). M1
  stays frozen (proxy `make_proxy` keeps `-an`; pinned).
- `StudioPage` renders the chip beside the "download source" anchor
  (`data-role="audio-state"`): lucide-only icons (`Volume2` on /
  `VolumeX` blocked+error / `Video` none), tone = TEXT COLOUR only
  (`text-ink-soft` healthy / `text-warn` blocked / `text-err` error —
  no fills). The R3 clip editor NEVER shows the chip (final.mp4 carries
  burned-in audio natively).
- Test pattern: `tests/test_studio_ux2_2026_12_16.py` runs the REAL TS
  via `node --experimental-strip-types` over the frozen truth table
  (incl. the blocked-while-paused law + a copy-jargon fence) — extend
  the case list there when the model changes.
- CDP harness lesson (new face): the NATURAL blocked path is
  BROWSER-dependent. This host's headless Chrome refuses a DIRECT
  no-gesture companion `play()` (deterministic `NotAllowedError`) but
  PERMITS the gesture-CHAINED call the app makes (video play event →
  `audio.play()`). To prove the recovery path, stub ONLY the browser
  policy decision (first companion `play()` rejects with a real
  `NotAllowedError` DOMException — Safari semantics) and keep every line
  of app code real. Also: a server pid file may record the wrapper
  shell's pid — kill the throwaway server by its OWN pid from
  `ss -ltnp`.

## Studio-UX UX-4 SHIPPED (2026-12-16, session 42 — clip editor glass restyle, loop lane UX-4 — LAST Phase UX lane)

Card `docs/spec/cards/studio-ux-2026-12-16.md` §UX-4 + verdicts D-UX4-1…7. The KEPT `#/clip/<id>` page (`ClipEditorPage.tsx`) restyled on S0 primitives — a PAGE restyle, not a studio fold-in (UX-3 left it standing as the explicit secondary; fold-in = future roadmap decision). Facts a future session needs:
- Surfaces = `GlassCard` (player, caption controls, trim). `GlassCard` in `bits.tsx` now takes an ADDITIVE optional `ariaLabel` (renders `aria-label` on its `<section>`) so glass sections that replaced labelled `<section>` landmarks keep their accessible names; consumers passing nothing render byte-identical.
- `btnCls` in ClipEditorPage is the EXACT CaptionsStage glass-ctl string — parity is PINNED against `CaptionsStage.tsx` source; change one, the pin fails both (intended: ONE button material).
- Approve = the ONE accent-filled button (`border-accent/60 bg-accent-deep … text-paper`), still gated on `clip.status === "pending_qc"`. Pin counts accent buttons per `<button` chunk (multi-line JSX — plain `<button[^>]*` regexes fail).
- Delete stays ghost-until-hover (`border-transparent hover:border-err/40 hover:text-err`); error state keeps the bordered `border-err/40 bg-card` notice (D-F3-1 — error panels are NOT glass).
- Form controls (font select + size/margin numbers) = glass at NATIVE density (D-F3-3 UsersPage pattern — no PillInput wrapper).
- Conventions: page root `data-role="clip-editor-page"`, headline `text-2xl font-medium tracking-tight`, trim track `data-role="trim-track"`.
- Behaviour fence (D-UX4-6, pinned): same mirrors/busy-gating/`window.confirm`/two-phase trim clamp/`captionBody(caps` carry/VideoPreview props (no `audioSrc`/`onAudioState`)/`?download=1` anchor/copy. CLASS-ONLY diff.
- CDP probe note: trim handles carry their live value in `aria-label` (`trim start (0:04) — arrow keys nudge`) — no slider role; probe the label.
- Suite 2419/1 at ship; pins `tests/test_studio_ux4_2026_12_16.py`.

**PHASE UX COMPLETE — the ordered loop queue is EMPTY; next `/next-lane` prints LOOP-DONE.** Viewing UX-1…UX-4 in prod needs `clipwebrestart` (user-managed).

## Studio-UX UX-3 SHIPPED (2026-12-16, session 41 — in-studio clip navigation, loop lane UX-3)

Card `docs/spec/cards/studio-ux-2026-12-16.md` §UX-3 + verdicts D-UX3-1…8.
Facts future sessions need:

- **The URL is the ONE clip-selection channel** (D-UX3-1):
  `#/job/<id>/studio[/<stage>][/clip/<clipId>]`. The grammar + builders
  live in ONE pure module `src/clipper/web/ui/src/lib/studionav.ts`
  (`parseStudioRoute` percent-DECODES; `studioClipHash` percent-ENCODES;
  `clipDestination`). `clip/` in the STAGE slot is RESERVED (regex
  lookahead) — `…/studio/clip/<id>` parses as default stage + clip.
  Never hand-roll a second studio-route regex; App.tsx consumes the
  grammar.
- **Destination law** (D-UX3-2): rendered → `export` (review),
  unrendered → `reframe` (shape) — `clipDestination(region)` is the ONE
  copy; the flag is the studio envelope's own `rendered` verdict, never
  re-derived client-side.
- **CandidatesStage joined rows link IN-STUDIO** through the law
  (D-UX3-3); the F5 `#/clip/<id>` deep-link is retired (its pin was
  re-aimed, not deleted). Join-miss (trimmed plan / stale server) and
  unselected rows keep the job-page "manage in QC" fallback.
- **Workspace clip rail** (D-UX3-4): chip strip in the player's
  GlassPanel, `data-role="clip-rail"`, visible from every stage, never
  unmounts; chip click = select (URL tail) + seek playhead to the clip
  start. Rendered dot = envelope verdict.
- **The workspace player stays SOURCE-ONLY** (D-UX3-5): seeking rides an
  additive optional `onMediaRef` element report on `VideoPreview`
  (same additive pattern as `onAudioState`; consumers passing nothing =
  zero change). D-T2A-1 sync law untouched.
- **`#/clip/<id>` full editor is KEPT** as an explicit secondary link
  from source region rows (D-UX3-6; retirement gate honoured).
- **Stage seeding** (D-UX3-7): reframe/captions/export take optional
  `selectedClipId`/`onSelectClip` — the URL clip seeds/adopts when it is
  a valid region (invalid/null = quiet fallback to the previous pattern),
  and picker changes ride UP so StudioPage writes the URL.
- **Zero backend change** (D-UX3-8) — pinned; the studio envelope
  already shipped the data (per-clip `rendered`, plan windows, registry).
- CDP harness lesson (6th recurrence of the ambient-video trap):
  `document.querySelector("video")` grabs the T3 StudioAmbient video —
  always probe the workspace player as `video[controls]` (the ambient
  has no controls). Also: a stale throwaway server from a PRIOR session
  may squat a port — verify with `ss -ltnp` and take a fresh port rather
  than killing a server you didn't start.
