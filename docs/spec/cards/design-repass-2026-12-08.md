# Design repass card — 20-point product-first pass (user checklist, 2026-12-08)

Date: 2026-12-08. Status: **PROPOSED — not decided, not built** (M13 precedent:
do not implement until the user flips decisions, esp. D0).

User directive (verbatim intent): *"Delete filler badges, drop redundant labels,
unitalicize random words, mono only where needed, use a design system, show the
actual product, enlarge the main feature, group with spacing, make headlines
specific, emphasize the CTA, add an accent color, keep icons consistent, remove
embellishments, inner radius = outer − padding, improve text contrast, wrap
headlines properly, align by eye not pixels, use tabular nums, add loading
states, animate useful feedback."*

Method per `senior-ui-ux` skill: static audit of `app.css` + all templates,
computed-style probes on the LIVE dashboard (headless chromium, 0 console
errors), catalog grounding via `ui-ux-pro-max`. Baseline screenshots:
`/tmp/shot-jobs.png`, `/tmp/shot-job.png`, `/tmp/shot-clip.png` (1600×1000).

## Audit verdicts (evidence-based, this session)

| # | Item | Verdict | Evidence → action |
|---|------|---------|-------------------|
| 1 | Delete filler badges | **ACT** | `recorded` badge in Versions table (duplicates the plan_snapshot row under it); metastrip `report: no errors` ok-badge (duplicates the errlist rendered right below). Keep the job-card state badge — it is the card's ONLY state signal. |
| 2 | Drop redundant labels | **ACT** | Milestone/spec codes in user-facing copy: `m9-g ·`, `m5c · adjustable per job (2026-12-07) · defaults: cfg.clips.gate`, `coarse (m9-2) + fine grain (m9-3)`, `m10-1 ·`, `m9-9 ·`, `m9-5 ·`, `m9-4`, `m9-13`. These are internal traceability, not user copy — move to `title=` tooltips or drop. |
| 3 | Unitalicize random words | **ACT (1 word)** | Exactly one `<i>batch</i>` in `job_detail.html:88`. Everything else already clean. |
| 4 | Mono only where needed | **COMPLIANT** | `.mono` usage is IDs/paths/timestamps/versions only — the skill rule. No change. |
| 5 | Use a design system | **ACT** | System exists (Runway tokens) but ~12 hardcoded hexes drifted outside `:root`: `#4d525c`×5, `#8f96a1`×2, `#363a42`×2, `#191a20`×2, `#141519`×2, `#101114`×2, `#0b0c0e`×2, `#e9eaee`, `#4c525e`, `#2f2f33`; one 3px radius (app.css:619); 11.5/12.5px sizes. Tokenize all (extend `:root`, don't invent new scales). |
| 6 | Show the actual product | **ACT (biggest win)** | Job cards are pure text — computed probe: `jobCardHasThumb: false`. The rail data (`job.rail`, rendered flags) is ALREADY in the template context; thumbnails exist at `/media/jobs/<id>/clips/<cid>/thumbnail.jpg` (onerror→designed empty well pattern already established). |
| 7 | Enlarge the main feature | **ACT (small)** | Clip page video is already hero (68vh). Job page: with #6 landed, thumbnails become the card hero row; no separate change. |
| 8 | Group with spacing | **VERIFY** | Sections use `sechead`; audit gaps against the 4/8px scale during the render loop (item 17) — fix only off-scale values found. |
| 9 | Make headlines specific | **ACT** | `Jobs` → `Jobs — <n> clips · <m> awaiting review`; `Pipeline` → `Pipeline — <done>/<total> stages`; `Outbox` → `<n> posts · <k> pending`; `Candidate registry` → `<n> candidates · <s> selected`. Counts come from contexts that already exist. |
| 10 | Emphasize the CTA | **ACT** | Job detail currently has ≥3 `.primary` (approve on EVERY clip card + `Preview diff` + `RE-SELECT & RUN`) — violates one-primary-per-view. Demote per-card `approve` to normal button; keep the view's single primary. Jobs page per-job `RUN →` stays compact (list-level), zero-state `Download & create job` stays the page primary. |
| 11 | Add an accent color | **DECIDE (D0)** | Conflicts with the ADOPTED Runway map ("one accent = white, no blue"). Catalog grounding (`ui-ux-pro-max --domain color`, video-editor palettes): rose `#EC4899`-family is the video-tool convention but sits close to `--err #e17b70` (semantic collision risk). Options below. |
| 12 | Keep icons consistent | **ACT (codify)** | Glyph inventory is already small: `·` sep (52), `→` action (33), `✕` destructive (4), `✓`/`◌` stage states, `↗` exit only. Codify the inventory in the clipper-ui skill; no glyph changes needed. |
| 13 | Remove embellishments | **COMPLIANT** | Zero decorative shadows (the ONE box-shadow = pipe-panel dropdown, functional); gradients only as designed fallbacks (`.noimg`, `#css-stage:empty`); `dotpulse` = live indicator, `prefers-reduced-motion` honored. No change. |
| 14 | Inner radius = outer − padding | **ACT** | No such rule today. `.postbox` (r3=8, pad 18–20) contains `.postframe` (r3=8) — inner should be smaller. Define the rule: `inner = max(2px, outer − padding)` expressed via existing scale; audit nested pairs (postbox→postframe, card→wells ✓ mostly 4-in-8, tablewrap-in-card). |
| 15 | Improve text contrast | **ACT** | `.pipe-row .mono { opacity: .75 }` multiply-dims `--dim` text to ≈4.0:1 at 11.5px (under AA 4.5:1 — the exact bug class fixed for `--faint` on 2026-12-07). Remove the opacity; use `--faint` directly. Audit `.hint`/`.subnote` the same way during D1. |
| 16 | Wrap headlines properly | **ACT** | Zero `text-wrap` rules in app.css. Add `text-wrap: balance` to `h1`/`.pagetitle`/`.hdid` row, `text-wrap: pretty` to body copy; `overflow-wrap: anywhere` for job/clip ids in narrow cards (the 32-hex id is the long-word hazard). |
| 17 | Align by eye, not pixels | **RENDER LOOP** | Not statically decidable. Acceptance = playwright screenshot pass at 1600/1280/820px on `/`, job, clip, posts pages + USER acceptance on the rendered pages (senior-ui-ux Part C: a score never replaces human acceptance). |
| 18 | Use tabular nums | **ACT** | Computed probe: `.stat-v` and `.jobnum b` are `font-variant-numeric: normal`. Only ONE tabular-nums rule exists (trim readouts, app.css:1175). Apply to `.stat-v`, `.bigval`, `.strongnum`, `.num`, numeric table cells, timestamps. |
| 19 | Add loading states | **ACT (partial gap)** | Button spinners are standard (`button.htmx-requesting`). Gaps: `<video>` has no buffering/loaded state (poster just appears); thumbnails pop in with no fade. Add: video `loadeddata` → fade-in + spinner-well behind; `img.thumb` opacity 0→1 on load (reduced-motion: instant). |
| 20 | Animate useful feedback | **COMPLIANT (+verify)** | flashin, spinner, active-scale, dotpulse — all functional, all reduced-motion honored. Verify none were added decoratively during D1–D4; no new animations without a named user-feedback purpose. |

## D0 — DECISION REQUIRED: accent color (item 11)

The adopted brand (Runway map, clipper-ui skill) says **accent = white, no blue**.
The user now asks for an accent color — that OVERRIDES the brand line, and per
the spec-before-code rule needs a dated decision entry in the clipper-ui skill
recording the old value ("one accent = white") BEFORE any CSS changes.

- **A. Keep white-only** — brand-faithful; item 11 dropped.
- **B. Cool blue, recommended** — e.g. `--accent: #5b8cff` (tune to pass 3:1 on
  `--bg` for UI-component contrast). Used ONLY for: primary-CTA fill, link
  hover underline, focus ring. Zero collision with the semantic ok/warn/err
  triad. Supersedes the Runway "no blue" line (dated entry).
- **C. Rose/pink** — `#EC4899`-family per the video-editor catalog convention;
  visually distinctive but sits near `--err #e17b70` — error-state confusion
  risk on a dashboard whose whole job is state vocabulary. NOT recommended.

Whichever wins: ONE accent token, grayscale everywhere else (senior-ui-ux
Part A), and the token map in the clipper-ui skill updated in the same commit.

## Lanes (one at a time — project rule)

1. **D0** — user picks accent (or A). Decision entry written first.
2. **D1 — tokens & CSS hygiene**: items 5, 14, 15, 16, 18 (app.css only, zero
   template changes → zero test-pinned-string risk).
3. **D2 — copy & hierarchy**: items 1, 2, 3, 9, 10, 12. CHECK the
   test-pinned-strings list (clipper-ui skill) before rewording any heading —
   `No jobs yet`, stage names, `>free<` etc. are pinned; new specific headlines
   must keep pinned substrings intact.
4. **D3 — product-first job page**: items 6, 7, 8 (templates + CSS; thumbnails
   via the existing `/media` route, onerror fallback pattern).
5. **D4 — states & motion**: items 19, 20.
6. **D5 — render/check/revise + acceptance**: item 17 — playwright pass at
   3 widths, before/after screenshots, user eyeballs the result. Harness
   pattern: `/tmp/shot.js` (playwright-core + cached headless shell).

## Acceptance (per lane)

- `.venv/bin/python -m pytest tests -q` full suite green (currently 1247).
- `.venv/bin/ruff check src tests scripts` clean.
- Live curl/TestClient checks for any touched route; zero console errors in
  the playwright pass.
- D5 ends with screenshots delivered to the user — DONE means the user says so.