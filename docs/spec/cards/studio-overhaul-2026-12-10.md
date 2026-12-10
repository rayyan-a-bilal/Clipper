# TASK CARD — Clipper QC Premium SaaS Studio Overhaul (App Shell, Job View, Registry & Inspector)

Date: 2026-12-10. Branch: `ui-redesign-2026-12-10`. Status: **DEPLOYED 2026-12-10** — user visual acceptance passed on the :8123
preview ("this looks better"); branch ff-merged to `main` (`7a7d146..ffe5a9a`,
pushed), `clipper-web.service` restarted, prod :8000 serving the new build
(verified: STUDIO OVERHAUL CSS markers + new login title). Lanes V1–V4 complete,
suite 1567 green, ruff clean.
Origin: user task card issued 2026-12-10 after the U1–U7 finish-lanes were judged
"not enough of a redesign". This card SUPERSEDES the finish-lane scope for the
four surfaces below; the audit (`ui-audit-2026-12-10.md`) remains the record for
everything else.

## Objective
Overhaul the Clipper QC frontend into a cohesive, high-craft dark-mode media studio
(modelled after Linear, Frame.io, Descript). Eliminate raw developer dumps, establish
a persistent sidebar layout, and unify the clip-editing workflow.

## Lanes (one commit each, red-green + ruff + CDP verification per lane)

### V1 — Global app shell & left sidebar (§1) — ✅ `f4ea71a`
- [x] 240px persistent left sidebar (collapsible on smaller viewports) + compact top header.
- [x] Sidebar nav: Jobs (active badge count), Outbox (ready count), Recent Jobs quick-jump
      (clean video titles), bottom-pinned System Status card (Worker / Queue / Exit).
- [x] Surfaces per card: #09090B canvas, #111114 cards/sidebar, #1F1F23 hairlines.
      Inter for UI; JetBrains Mono for tabular numbers/timestamps (loaded, non-blocking).
- Deviations: 64px icon rail ≤1100px and a phone top-strip ≤760px instead of a collapse
  toggle (no-JS resilience); 3 pinned tests updated where the topbar → shell change was
  a legitimate contract change (documented in the commit).

### V2 — Job detail header & collapsible pipeline (§2) — ✅ `834cc30`
- [x] H1 = clean video title from source path; metadata sub-row: short job id + copy,
      YouTube id badge, niche, relative timestamp.
- [x] Delete Job → top-right ⋯ overflow menu; primary Complete QC CTA.
- [x] Pipeline pill: single-line status bar (✓ 9/9 · prep → render), click to expand;
      auto-expanded (server-side `open`) only when a stage failed.

### V3 — Candidate registry table (§3) — ✅ `57e3f17`
- [x] Single-line JetBrains Mono badge `#c0117-0119` (short suffix; full id on hover).
- [x] MM:SS timecodes (22:06 – 22:38 · 32s) instead of raw seconds (raw seconds kept in
      the hover title — operator surface).
- [x] Colour-coded weighted-score pills (emerald ≥ 7.2, amber 5.5–7.1, gray < 5.5);
      crisp suppression tags; filter bar (All / Selected / Near misses > 6.0) —
      JS enhancement, zero-JS default shows all (chips hidden via `html:not(.js)` gate).
- Shared macros live in `partials/_ui.html`: `ts()`, `candbadge()`, `scorepill()` —
  the standalone `/candidates/{job}` page renders the same vocabulary.

### V4 — Style inspector alongside the clips grid (§4) — ✅ `1ee7a28`
- [x] Batch-apply (style + safe-area controls + Preview diff / Apply / Undo) becomes a
      right-hand 340px inspector rail on the CLIPS tab (split view) — adjust while
      seeing the clip previews. Settings tab keeps format/gate/ASR (pure config now).
- [x] Inspector fields grouped into collapsible sections: Preset & Typography,
      Position & Margins, Platform Safe Areas, Camera & follow (mutations.js buildBatch).
- Implementation: `<aside id="batch">` is a page-level sibling of `#tabpanel-clips`
      inside `.clipsplit` — outside every polled partial, so the `#clips` poller can
      never wipe the knob wiring. Hidden on other tabs via the
      `html.js #tabpanel-clips:not(.on) ~ .inspector` CSS gate (jobtabs.js toggles
      `.on`, not `hidden` — probe caught this). R1/U5 pins updated in-commit.

## Verification (card requirement) — ✅ PASSED 2026-12-10
Rendered views inspected across Jobs, Job Detail, Registry, Style Inspector: alignment,
contrast, zero text wrapping in table ids, responsive spacing. (This session cannot view
images — verification is computed-style/ARIA/DOM probes + pixel diffs via CDP.)

Combined probe (`/tmp/uipreview/vfinal.js`, real GTA job, 1512/1280/1100/760):
- horizontal overflow: **none** at any width, all three views;
- registry badges: 20/20 single-line (0 wrapped >30px) at every width;
- `.clipsplit`: 2 columns (grid + 340px rail) ≥1200px, stacks 1-column below;
- contrast (computed): badge 15.6:1, emerald score pill 9.7:1, sub-labels 5.4:1 (AA);
- end-to-end: selection mirror (→ N selected), Phase 1 Preview diff renders, tab
  switching hides/shows the inspector, **zero page errors** at all widths.

## Standing constraints (unchanged)
No new deps; no React/Vue; HTMX/backend contracts frozen; `mutations.js` DOM contract
(`#batch-fields`, knob data-keys) preserved; `data-sig` plain-text poll gates; no-JS
resilience (no `hidden` in markup); R5 motion budget; pinned-string tests updated only
where the contract legitimately changed (documented in the commit).