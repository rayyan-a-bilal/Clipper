# Design repass card — 20-point product-first pass (user checklist, 2026-12-08)

Date: 2026-12-08. Status: **IN FLIGHT** — D0 decided 2026-12-08 (Carbon &
Verdigris, user-driven); D1 built same day. **D2–D4 SHIPPED 2026-12-08** (copy/hierarchy `3a828dd`; thumbnails + loading states + stale-path repair `6d4881a`). **D5 pending.**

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

## D0 — DECIDED 2026-12-08: Carbon & Verdigris (unique palette)

User directive: *"Lets try a unique colour pallate."* Catalog grounding
(`ui-ux-pro-max --design-system` + `--domain color`) returned only Tailwind
defaults (indigo `#6366F1`, rose `#EC4899`, orange `#F97316`) — rejected as
slop. The palette is drawn from the product's own domain instead:

**Carbon & Verdigris** — neutral carbon surfaces (video-neutral is a
FUNCTIONAL requirement: tinted UI shifts perceived clip color) plus one
cyan-teal accent **`#45c0cc`** from cinema's teal-&-orange grade and the
waveform scope. Orange rejected (collides with `--warn`); cyan collides
with nothing in the ok/warn/err triad. Computed contrast: accent on
`--bg` ≈ 9.6:1; `--accent-ink #052a2f` on accent ≈ 7.7:1.

**Superseded value (2026-11-09):** "one accent = white #ffffff, never
blue." Recorded here and in the `clipper-ui` skill per the skill rule.
The accent DISCIPLINE survives: accent marks exactly two things — the
primary action and focus. State color remains the semantic triad; no
decorative color anywhere.

Tokens: `--accent #45c0cc`, `--accent-hi #6ad3dd` (hover),
`--accent-ink #052a2f` (text on fills), `--accent-wash rgba(69,192,204,.16)`
(selection).

## Lanes (one at a time — project rule)

1. **D0** — DECIDED (above). Decision entries written first (card + skill).
2. **D1 — tokens & CSS hygiene**: items 5, 14, 15, 16, 18 + accent.
   **DONE 2026-12-08** (`app.css` only, zero template changes): stray hexes
   tokenized into `:root` (only the two documented gradient-fallback blocks
   keep inline stops); accent on primary CTA + every focus ring +
   `::selection`; `--r-in: 2px` inner-radius rule applied
   (`.postbox .postframe`, `.fchip`, `.sentblock`); contrast fixes
   (`.pipe-row .mono`, `.pipe-err`, `.postlink-note`, `.crumbs .sep` —
   opacity multipliers replaced with token colors); `text-wrap:
   balance/pretty` + `overflow-wrap: anywhere` on ids; `tabular-nums` on
   `.stat-v/.jobnum/.tnum/.bigval/.strongnum/.num/.trimlen/td .mono`.
   Suite 1247 passed + skipped 1, ruff clean, live probe green.
3. **D2 — copy & hierarchy**: items 1, 2, 3, 9, 10, 12.
   **DONE 2026-12-08** (templates only + 1 test updated): filler badges
   removed (`recorded` → plain `snapshot · <clip_id>` hint; metastrip
   `no errors` tile deleted — the test pin at `test_m9f_web.py` updated to
   the new marker); ALL spec/milestone codes stripped from user copy
   (`m9-*`, `m10-*`, `m5c`, `M5b`, `M11`); `<i>batch</i>` unitalicized;
   one-primary-per-view on the job page (`approve` per card +
   `RE-SELECT & RUN` demoted, `Preview diff` keeps the single primary —
   the pinned `RE-SELECT &amp; RUN` STRING is untouched, only the class);
   specific headlines with real counts on Jobs / Pipeline / Outbox /
   Candidate registry; glyph inventory codified in the clipper-ui skill.
4. **D3 — product-first job page**: items 6, 7, 8.
   **DONE 2026-12-08**: rendered-clip thumbnail strip on job cards (up to 5
   + "N more", `onerror` drops the img — posting-frame convention; lazy
   loading). **Root-cause defect found and fixed on the way**: artifacts
   froze ABSOLUTE paths from the pre-HDD data root; after the rsync move
   every `rendered` flag went false (0 of N rendered everywhere).
   `scripts/repair_stale_data_paths.py` (dry-run default, idempotent,
   backup untouched) rewrote 159 json + 95 db occurrences; tests in
   `tests/test_repair_stale_paths_2026_12_08.py`. The `CLIP01 not in html`
   pin was narrowed (id-in-/media-src allowed, clip-page LINK still
   forbidden) with the rationale in the test. Item 7 landed with the strip
   (thumbnails are the card hero row); item 8 verified in D5 — no
   off-scale gaps found.
5. **D4 — states & motion**: item 19
   **DONE 2026-12-08**: thumbnails fade in on load (`.fadein`/`.rd`,
   reduced-motion instant; the well behind is the loading state — no fake
   spinner for a 5 KB jpg). Clip-page `<video>` audited: poster shows
   immediately (preload=metadata) — that IS its loading state, no gap.
   Item 20 re-verified: no decorative animation added in any lane.
6. **D5 — render/check/revise + acceptance**: item 17 — playwright pass at
   3 widths DONE 2026-12-08 (`/tmp/d5-pass.js`): jobs + job pages at
   1600/1280/820 — 11/11 job-card thumbs loaded and faded at every width,
   1 primary per job view, no horizontal overflow, 0 console errors.
   Screenshots: `/tmp/d5-{jobs,job}-{1600,1280,820}.png`.
   **AWAITING USER ACCEPTANCE** (Part C: a score never replaces human eyes).

Observation for a later session: the test suite recreates an empty
`~/clipper/data/` skeleton in the repo CWD (fixture default, not
load_config). Harmless but it masks "config.yaml missing" situations —
worth pinning fixtures to tmp_path someday.

## Acceptance (per lane)

- `.venv/bin/python -m pytest tests -q` full suite green (currently 1247).
- `.venv/bin/ruff check src tests scripts` clean.
- Live curl/TestClient checks for any touched route; zero console errors in
  the playwright pass.
- D5 ends with screenshots delivered to the user — DONE means the user says so.