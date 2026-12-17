# Design & animation audit — 2026-12-16 (card SP-7, sources-polish)

Brief (user, verbatim): the pasted motion-sidebar example + "Glass
buttons do a redesign with this as the baseline… slide out for both…
only if you click, everything should be 120fps" + verdicts D-SP5-1…4
(framer-motion GO, reading C = one right-hand drawer both breakpoints,
≤250 ms slides, backend unfrozen for dashboard work) + "I don't want to
guide anything… let's see where that takes us." This report is the
complete discovery for the implementation lanes — they need ZERO new
discovery. All paths below are `src/clipper/web/ui/src/` unless noted.

## 1. Interactive-surface census (the button inventory, D-SP6-1)

~130 raw `<button>` across 30 files; `glass-ctl` appears in 22 files.
There is NO shared button primitive today — UX-4 already flagged the
repeated glass-ctl string as "future shared-primitive candidate"; this
audit confirms and names the families.

### 1.1 The eight families (the SP-6 variant taxonomy)

| Family | Today's shape | Instances (representative) | SP-6 variant |
|---|---|---|---|
| F1 accent primary | `glass-ctl … bg-accent/10 … text-accent-deep` | Import, Auto-clip, approve, Create N clip(s), Generate transcript | `primary` — ONE per view |
| F2 glass secondary | `glass-ctl … border-glass-edge … text-ink` | Upload file, Make clips by hand→Manual, New project, RUN/rerun | `secondary` |
| F3 ghost/quiet | `text-ink-soft hover:text-ink`, no border | per-card delete, close ×, theme toggle, section links | `ghost` |
| F4 danger | ghost + `hover:border-err/40 hover:text-err` | delete (source/job/clip), BulkDeleteBar action | `danger` |
| F5 icon-only | size-14/16 lucide, aria-label | dock trigger, X close, collapse, chevron | `icon` (+ aria-label law) |
| F6 tab pill | `GlassTabs` role=tab pills | studio stages, caption studio | `tab` (GlassTabs stays) |
| F7 nav item | `flex items-center gap-3 … bg-accent/10` active | Sidebar nav (→ drawer in SP-5) | `nav` |
| F8 chip | `rounded-pill border px-3 py-1 text-xs` | state filters, recipe/format chips, bulk select-all | `chip` |

### 1.2 Per-file button census (the SP-11 sweep checklist)

`<button>` count per file (30 files): JobDetailPage 15 · StudioPage 12 ·
ClipEditorPage 11 · ProjectsPage 6 · StudioPreviewPage 5 · NewJobForm 5 ·
SubjectPickPanel 5 · ReframeStage 5 · JobSettingsPanel 5 · CaptionsStage
5 · ClipPostingPage 4 · ManualCropPanel 4 · JobRow 4 ·
BatchReframeSection 4 · UsersPage 3 · ExportStage 3 · BulkDeleteBar 3 ·
BatchApplyPanel 3 · ActivityDock 3 · PostsPage 2 · AssetLibraryPage 2 ·
Toaster 2 · SourceProjectActions 2 · SourceImportPanel 2 · SourceControls
2 · Sidebar 2 · SourcesPage 1 · HomePage 1 · GpuPage 1 · bits 1.

Also in scope for the style system: `GlassTabs`/`PillInput` (bits.tsx),
GlassCard consumers' inline controls, BulkDeleteBar, filter chips
(ProjectsPage L318-330 pattern), nav items (F7).

## 2. Motion census — every animation in the app, classified

Law reminder: 120fps = compositor-only properties (`transform`/
`opacity`); layout-property animation (`width`/`left`/`height`/
`transition-all` catching layout props) is BANNED app-wide; ≤250 ms
drawers/panels (D-SP5-3), ≤150 ms micro-interactions; reduced-motion
kill-switch in `index.css` L126-132 stays the floor.

| # | Where | Today | Verdict |
|---|---|---|---|
| M1 | `index.css .glass-ctl` | transition bg/border/backdrop 150 ms + `:active` scale .97 | **KEEP** — the codified standard |
| M2 | `Sidebar.tsx` `<aside>` | `transition-[width] duration-150` (w-16↔w-60) | **RETIRE** — layout thrash, the anti-120fps pattern; SP-5 replaces the rail with a drawer (no width to animate) |
| M3 | `Sidebar.tsx` nav items | hover color swap, NO transition (snaps) | **AMEND** — add the 150 ms color transition via the shared nav style (SP-6) |
| M4 | `ActivityDock.tsx` `<aside>` | `transition-transform duration-150 ease-out` translate-x | **KEEP pattern, AMEND** — already transform-based; SP-5 converts to AnimatePresence mount/unmount ≤250 ms + mutual exclusion (§4) |
| M5 | `StateBadge` running | `animate-pulse` (opacity) | **KEEP** — compositor-safe status affordance (3 sites: bits, JobDetailPage L319, StudioPreviewPage L104) |
| M6 | `JobRow.tsx` L149 `<li>` | `transition-all duration-150` + hand-rolled leaving `translate-y-1 scale-[.99] opacity-0` | **AMEND** — `transition-all` is over-broad (can catch layout props); SP-10 replaces the hand-rolled exit with framer exit + reflow |
| M7 | `ProjectsPage.tsx` L458 card | identical hand-rolled leaving pattern | **AMEND** — same SP-10 conversion |
| M8 | `JobRow.tsx` L341 thumb | `transition-opacity` hover 80% | **KEEP** |
| M9 | `JobDetailPage.tsx` L773 chevron | `transition-transform` rotate-90 | **KEEP** — transform; SP-9 may add stagger to the section list |
| M10 | `GlassTabs` pills | `transition-colors duration-150`; active = static class swap | **AMEND (showcase)** — SP-9: framer `layoutId` sliding active pill (the marquee motion moment) |
| M11 | `Toaster.tsx` | NO enter/exit animation — toasts pop | **AMEND** — SP-9: AnimatePresence slide+fade ≤150 ms per toast, stagger on burst |
| M12 | `BulkDeleteBar.tsx` | danger button `transition-colors`; bar itself pops in | **AMEND** — SP-9: bar slides up (transform) on appear |
| M13 | ambient washes (App.tsx) | static, blurred solids | **KEEP** — GPU discipline (no animated backgrounds), pinned by S1 |
| M14 | `StudioAmbient.tsx` scale-[1.03] | static | **KEEP** |
| M15 | drag handles (StudioPage L879/924, ManualCropPanel, ClipEditorPage L648) | static translate placement | **KEEP** — pointer-event gestures stay (SX-3/SU-2 laws); framer does NOT touch these |
| M16 | `index.css` reduced-motion kill-switch | global 0.01ms collapse | **KEEP + EXTEND — EXTENDED (SP-8, 2026-12-16):** `MotionConfig reducedMotion="user"` now wraps the App root so framer respects the same law |
| M17 | focus-visible accent outline (index.css) | global | **KEEP** — untouched by all lanes |

## 3. Framer-motion opportunity map (GO: D-SP5-1; ~~50 kB gz~~ MEASURED +625 B raw for the SP-8 MotionConfig-only foundation — v15 tree-shakes aggressively; cost scales with consumers, SP-8 amendment 2026-12-16)

Ranked by value; CSS stays the tool where framer adds nothing:

1. **Drawers (HIGH — SP-5):** AnimatePresence enter/exit, x-slide +
   fade ≤250 ms, spring optional, `useReducedMotion` honest. The
   marquee moment matching the pasted example.
2. **List/grid layout motion (HIGH — SP-10):** delete-exit + reflow on
   Projects/JobRow/Sources/Assets grids replaces the two hand-rolled
   leaving class-pairs (M6/M7) — `layout` prop + AnimatePresence; this
   is where framer visibly outperforms CSS (auto-reflow, not just fade).
3. **Toaster (HIGH — SP-9):** enter/exit + burst stagger (M11).
4. **GlassTabs layoutId indicator (MEDIUM showcase — SP-9):** the
   active pill slides between tabs (M10).
5. **Staggered entrances (MEDIUM — SP-9/10):** ActivityDock task rows,
   first-paint grids (sources/projects), dock list.
6. **Button micro-interactions (LOW — stay CSS):** hover nudge +
   active scale are `transform`/color — `.glass-ctl` already owns them
   (M1); framer per-button = bundle cost with zero visual delta.
7. **Selects/dropdowns:** SCRAPPED (SP-2/3, 2026-12-16) — if dropdowns
   ever return, framer is the vehicle; the §0 card census stands.
8. **Gestures/drag:** NOT framer — the manual-clip/trim/crop pointer
   laws (SX-3/SU-2/R3 clamps) are domain logic, pinned; framer's drag
   would fight them.

Reduced motion: `MotionConfig reducedMotion="user"` (SP-8) + the CSS
kill-switch (M16) — both, honestly.

## 4. Shell verdict — D-SHAFT-1 (resolves D-SP5-2's flagged collision)

The problem: reading C puts the NAV drawer on the right edge — exactly
where ActivityDock lives (fixed right, w-80, z-40, edge tab at mid-right).

**Verdict (binding on SP-5):**

- **The persistent left rail is RETIRED.** `Sidebar.tsx`'s `<aside>`
  shell goes; its CONTENT (identity chip + /api/ui/me gating, the three
  sections, theme toggle) moves into the drawer verbatim. The
  collapse/localStorage machinery (`clipper.ui.sidebar` key) is retired
  with it — a fixed-width drawer has nothing to collapse (honest removal;
  pins re-aimed, not deleted).
- **One right-edge trigger cluster, top-right:** a fixed glass icon
  button (PanelRight icon, `data-role="nav-trigger"`) opens the nav
  drawer. Geometry check: the dock tab sits at mid-right
  (`top-1/2 -translate-y-1/2`) — no overlap with a top-right trigger.
- **Mutual exclusion:** opening one drawer closes the other (a single
  right-hand surface at a time — the collision rule). While the dock is
  OPEN, the nav trigger translates left by the dock width (transform-
  only, keeps the affordance reachable); while the nav drawer is open
  the dock stays closed.
- **Nav drawer grammar:** fixed right, `w-72 max-w-[85vw]`, full height,
  `bg-glass-2 glass-surface-strong`, border-l glass edge; scrim
  (click-outside-to-close) at ALL breakpoints; Esc closes; focus moves
  into the drawer on open and returns to the trigger on close; nav-item
  click navigates AND closes; `data-role="sidebar-nav"` +
  `aria-label="primary"` preserved inside the drawer; admin gating +
  theme toggle ride the content unchanged.
- **Both breakpoints identical** (D-SP5-2 reading C) — no separate
  mobile menu; the icon-rail/`md:` dual grammar of the old rail dies.
- **Layout:** content goes full-width under the existing
  `max-w-4xl` centered `<main>` (App.tsx); drawers overlay (no push —
  zero reflow, 120fps law).

## 5. Button style system spec (the SP-6/SP-11 target language)

Derived from the pasted example's baseline, adapted to studio glass (the
example's neutral greys never ship):

- **Lockup:** icon + label, `gap-1.5`, label `whitespace-nowrap`;
  icon-only requires `aria-label` (F5 law).
- **Hover nudge (the example's signature):** the LABEL translates
  x+2px (`group-hover:translate-x-0.5` on a span, 150 ms transform —
  compositor-safe) + color shift to `text-ink`/`accent-deep`; the
  container keeps the `.glass-ctl` material transition (M1).
- **Active:** `.glass-ctl:active` scale .97 (already codified — kept).
- **Press feedback for F1 primary:** accent/10 → accent/20 on hover
  (color-only, no glow — ban-guard).
- **One primary per view** (F1 law, UX-4 precedent).
- **Radii:** pills for actions (existing law), concentric law for
  nested controls — untouched.
- **Primitive:** ONE shared component (`components/GlassButton.tsx` or
  bits extension) carrying the 8-family taxonomy as `variant` +
  `size` — killing the repeated-string drift the census found. Existing
  bespoke call sites migrate mechanically in SP-6 (shell + high-traffic)
  and SP-11 (the remaining 15 files of §1.2).

## 6. Implementation lanes appended to the card (run order)

**SP-7 (this lane, DONE) → SP-1 → SP-8 → SP-5 → SP-6 → SP-9 → SP-10 →
SP-11 → SP-4.** Lane specs live in the card
(`docs/spec/cards/sources-polish-2026-12-16.md` §1); this report is
their discovery. Summary:

- **SP-8 — Motion foundation:** install framer-motion (explicit GO
  D-SP5-1) + `lib/motion.ts` tokens (DUR_SLIDE=0.25, DUR_MICRO=0.15,
  STAGGER=0.03, shared variants) + `MotionConfig reducedMotion="user"`
  at the App root. Pins: dependency present, tokens pure, no component
  consumes framer yet.
- **SP-5 — Shell drawer (D-SHAFT-1):** left rail retired; right nav
  drawer + trigger cluster + mutual exclusion with the dock; Animate-
  Presence slides ≤250 ms; re-aim sidebar pins; CDP at 390 px AND
  desktop (click-only proof: hover must NOT open).
- **SP-6 — GlassButton primitive + primary migration:** the §5 system
  as ONE component; migrate shell/drawer, Sources, Projects, Studio,
  SourcesPage import panel. Submit contracts pinned byte-identical.
- **SP-9 — Motion showcase pass:** M10 layoutId tab indicator, M11
  toaster enter/exit + stagger, M12 bulk bar slide, dock drawer
  AnimatePresence conversion, M9-adjacent list staggers.
- **SP-10 — Grid/list layout motion:** M6/M7 hand-rolled leaving
  classes replaced by framer exit + reflow on Projects/JobRow/Sources
  (+ Assets if the census carries it); `transition-all` amendments.
- **SP-11 — App-wide button sweep:** the remaining §1.2 files migrate
  to the primitive; census checklist ticks per file.
- **SP-4 — Test triage (autonomous, strict-redundancy):** unchanged,
  runs LAST so it trims against the final tree.

## 7. What implementation lanes must NOT re-derive

- The census tables (§1, §2) are complete as of this commit — a lane
  finding a NEW surface/approach adds it to this report in-lane.
- D-SHAFT-1 is binding; relitigating the shell needs a recorded
  amendment, not a fresh discovery.
- The bans still hold: no drop shadows, no neon gradients (ban-guard
  scans built css AND tsx comments), motion laws per §2, reduced-motion
  per M16. framer-motion animates NOTHING on the layout properties.