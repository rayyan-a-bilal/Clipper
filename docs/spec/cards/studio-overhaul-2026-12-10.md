# TASK CARD — Clipper QC Premium SaaS Studio Overhaul (App Shell, Job View, Registry & Inspector)

Date: 2026-12-10. Branch: `ui-redesign-2026-12-10`. Status: **IN PROGRESS** (lanes V1–V4 below).
Origin: user task card issued 2026-12-10 after the U1–U7 finish-lanes were judged
"not enough of a redesign". This card SUPERSEDES the finish-lane scope for the
four surfaces below; the audit (`ui-audit-2026-12-10.md`) remains the record for
everything else.

## Objective
Overhaul the Clipper QC frontend into a cohesive, high-craft dark-mode media studio
(modelled after Linear, Frame.io, Descript). Eliminate raw developer dumps, establish
a persistent sidebar layout, and unify the clip-editing workflow.

## Lanes (one commit each, red-green + ruff + CDP verification per lane)

### V1 — Global app shell & left sidebar (§1)
- [ ] 240px persistent left sidebar (collapsible on smaller viewports) + compact top header.
- [ ] Sidebar nav: Jobs (active badge count), Outbox (ready count), Recent Jobs quick-jump
      (clean video titles), bottom-pinned System Status card (Worker / Queue / Exit).
- [ ] Surfaces per card: #09090B canvas, #111114 cards/sidebar, #1F1F23 hairlines.
      Inter for UI; JetBrains Mono for tabular numbers/timestamps (loaded, non-blocking).

### V2 — Job detail header & collapsible pipeline (§2)
- [ ] H1 = clean video title from source path; metadata sub-row: short job id + copy,
      YouTube id badge, niche, relative timestamp.
- [ ] Delete Job → top-right ⋯ overflow menu; primary Complete QC CTA.
- [ ] Pipeline pill: single-line status bar (✓ 9/9 · prep → render), click to expand;
      auto-expanded (server-side `open`) only when a stage failed.

### V3 — Candidate registry table (§3)
- [ ] Single-line JetBrains Mono badge `#c0117-0119` (short suffix; full id on hover).
- [ ] MM:SS timecodes (22:06 – 22:38 · 32s) instead of raw seconds.
- [ ] Colour-coded weighted-score pills (emerald ≥ 7.2, amber 5.5–7.1, gray < 5.5);
      crisp suppression tags; filter bar (All / Selected / Near misses > 6.0) —
      JS enhancement, zero-JS default shows all.

### V4 — Style inspector alongside the clips grid (§4)
- [ ] Batch-apply (style + safe-area controls + Preview diff / Apply / Undo) becomes a
      right-hand 320px inspector rail on the CLIPS tab (split view) — adjust while
      seeing the clip previews. Settings tab keeps format/gate/ASR.
- [ ] Inspector fields grouped into collapsible sections: Preset & Typography,
      Position & Margins, Platform Safe Areas, Camera & follow (mutations.js buildBatch).

## Verification (card requirement)
Rendered views inspected across Jobs, Job Detail, Registry, Style Inspector: alignment,
contrast, zero text wrapping in table ids, responsive spacing. (This session cannot view
images — verification is computed-style/ARIA/DOM probes + pixel diffs via CDP.)

## Standing constraints (unchanged)
No new deps; no React/Vue; HTMX/backend contracts frozen; `mutations.js` DOM contract
(`#batch-fields`, knob data-keys) preserved; `data-sig` plain-text poll gates; no-JS
resilience (no `hidden` in markup); R5 motion budget; pinned-string tests updated only
where the contract legitimately changed (documented in the commit).