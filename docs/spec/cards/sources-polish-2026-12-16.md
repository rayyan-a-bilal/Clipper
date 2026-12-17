# Card — sources polish + design follow-ups + test triage (2026-12-16)

Status: **COMPLETE** — all lanes shipped 2026-12-16→17 (SP-7 ✅ SP-1 ✅
SP-8 ✅ SP-5 ✅ SP-6 ✅ SP-9 ✅ SP-10 ✅ SP-11 ✅ SP-4 ✅; SP-2/SP-3
scrapped by the user). Final lane OUTCOME at §SP-4; per-lane OUTCOMEs
throughout.
**AUTONOMOUS DESIGN QUEUE (user amendment 2026-12-16: "I don't want to
guide anything — I've given you examples of motion and animation and
metal buttons, let's see where that takes us")** — the pasted
motion-sidebar example, the glass-button direction, and the §0.5
verdicts ARE the complete design brief. Lanes run back-to-back WITHOUT
per-lane user sign-off; the audit (SP-7) appends its implementation
lanes (SP-8+) and the loop simply works them in order. Standing laws
unchanged: red-green gates, ban-guard, CDP on shipped UI, self-merge
under the standing GO.
Origin: the user's post-SU review (verbatim gist, 2026-12-16):

1. "Look at how the my project card is laid out so nicely, the sources
   just looks like shit" — the Sources cards must match the ProjectCard
   layout discipline (padding, rhythm, typography, footer rule).
2. "instead of 'Make clips by hand' it should be 'Manual' so it doesn't
   look off" — the long button label breaks the card's visual rhythm.
3. ~~staggered dropdowns~~ — **SCRAPPED by the user 2026-12-16**
   ("scrap the drop down for now"): SP-2/SP-3 never worked; the idea may
   return as a future lane, nothing is deleted from the suite over it.
4. "I also want to do a refactor of our tests, and remove all the tests
   that we don't absolutely need" — scoped as SP-4 triage WITH a
   hard approval gate (see §1 SP-4 constraints; the loop's safety net is
   the suite — deletions ship only against a user-approved list).
5. **The pasted example (arrived 2026-12-16, second message):** the
   motion-sidebar pattern (rail that expands with labels + click drawer).
   User direction: "Glass buttons do a redesign with this as the baseline
   around where our buttons are and with the slide out for both the right
   hand but only if you click, everything should be 120fps."
   → SP-5 (slide-out redesign, CLICK-only, no hover-expand) + SP-6
   (glass button redesign).
6. **User answers + re-scope (2026-12-16, third message — binds every
   lane below):**
   - **Q1 = C** — the slide-out is ONE right-hand drawer serving BOTH
     the desktop and mobile breakpoints, click-to-open (never hover).
   - **Q2 = explicit GO for framer-motion** — the dependency is
     authorized (project law satisfied; recorded as D-SP5-1). BUT it is
     NOT limited to the pasted example: "framer motion… shouldn't only
     apply to these specific examples" — it is the app-wide motion
     language; the audit (SP-7) inventories where it applies.
   - **Q3 = ≤250 ms for drawer/panel slides only** — micro-interactions
     stay ≤150 ms; reduced-motion collapse unchanged.
   - **Backend is un-frozen for this phase:** "you can touch the backend
     if you want… meant for more improvements to our clipper dashboard" —
     the zero-backend fences relax to zero-backend-WHEN-POSSIBLE for
     SP-5/SP-6 (still no schema/pipeline changes without a lane verdict).
   - **Docs re-ordered audit-first:** "redo the docs with audit first
     then what I've asked" → NEW lane SP-7 (design & animation audit,
     docs-only) RUNS FIRST; the SP-5/SP-6 implementation lanes consume
     its inventory. Button styling is APP-WIDE ("implemented a style
     throughout"), not just the named surfaces.
   - **AMENDMENT (third message, later that day): NO user guidance.**
     "I don't want to guide anything… let's see where that takes us" —
     the audit appends SP-8+ and the loop runs them; SP-4's deletion
     gate converts from user-approval to STRICT-REDUNDANCY (below).
     If a future design judgement is genuinely irreversibly ambiguous,
     the lane records the decision + rationale in the card and PROCEEDS
     (BLOCKED.md only for hard blockers: missing credentials, GPU,
     sudo, destructive/irreversible actions).

Merge policy: the standing GO applies (override invariant 5) — each lane
session merges its own `<milestone>-sp<N>` branch `--ff-only` into main +
pushes, once green + review-clean + docs-synced.

## 0. Ground truth (verified in code before planning, 2026-12-16)

- **The padding bug (SP-1 seed, ALREADY IN THE WORKING TREE, uncommitted
  on main):** `GlassCard` (`web/ui/src/components/bits.tsx`) ships NO
  default padding — every other consumer passes `p-3`/`p-4` — but
  `SourceCard` in `SourcesPage.tsx` rendered a bare `<GlassCard>`, so
  thumbnail/title/metadata/actions bled to the card edge (the user's
  screenshot). The planning session already applied the MINIMAL fix
  (`p-3` on the card + `px-6` on the empty state) and rebuilt `dist/`;
  the tree is DIRTY with exactly: `SourcesPage.tsx` (M), `dist/index.html`
  (M), old dist assets (D), two new dist assets (untracked). **The SP-1
  session must open with `git checkout -b sources-polish-sp1-2026-12-16`
  (the dirty tree rides onto the branch), finish the FULL parity below,
  and commit code + fresh dist together.** Gates already run on the seed
  fix: build/ban-guard/sx2+sx4 tests green — re-run everything anyway
  (baseline gate law).
- **ProjectCard is the reference layout** (`ProjectsPage.tsx` `ProjectCard`,
  the discipline SP-1 ports onto `SourceCard`):
  - surface: `GlassCard className="flex h-full min-w-0 flex-col gap-2 p-4"`
    (the gap-2 rhythm IS the card's spacing system);
  - thumbnail is a LINK to the primary destination, `min-w-0`, rounded;
  - title: `truncate text-sm font-medium text-ink hover:text-accent-deep`;
  - badge row: `flex flex-wrap items-center gap-1.5` of `StateBadge`/
    `QuietBadge` (the sources card's origin/missing marks belong here);
  - meta lines: `text-xs text-ink-soft`, duration/size with `tabular-nums`;
  - footer: `mt-1 flex flex-wrap items-center justify-between gap-2
    border-t border-line pt-2` — the hairline rule above the actions
    (SourceProjectActions already carries `border-t border-line pt-2`;
    the delete button joins the footer row instead of floating);
  - grid: both pages use explicit-column grids (`grid-cols-1 sm:2 lg:3`
    sources / `sm:2` projects) — the sources grid may go `sm:grid-cols-2
    lg:grid-cols-3` → keep, but cards become `h-full` for equal heights.
- **"Make clips by hand" occurrences (SP-1 rename targets):**
  `SourceProjectActions.tsx` — button label (L208), `title` tooltip
  (L201), toast/label string `"Make clips by hand"` passed to `start`
  (L203) → becomes `"Manual"` (tooltip keeps the fuller explanation:
  "Manual — quick mode, manual clipping in the studio"). Pins to RE-AIM
  (not delete): `tests/test_sources_project_sx2_2026_12_16.py` L348 +
  L396 assert the exact string; `test_studio_su3_2026_12_16.py` L144 is a
  comment (doc-only touch). Historical ledger/plan text keeps the old
  name (history is not renamed). The SUBMIT payload `{mode:"quick"}` is
  byte-frozen — this is a label change only.
- **Dropdowns today (SP-2/SP-3):** 31 NATIVE `<select>` elements across
  16 files (SourceProjectActions ×2, StudioPage, NewJobForm,
  JobSettingsPanel, CaptionsStage, ReframeStage, ExportStage,
  BatchApplyPanel, BatchReframeSection, AssetLibraryPage, UsersPage,
  ClipEditorPage, ProjectsPage, GpuPage, JobDetailPage,
  ClipPostingPage). Native selects CANNOT be animated (OS-painted popup)
  — the staggered animation requires a CUSTOM listbox component
  (`GlassSelect`) built on the existing vocabulary: glass-2 level-3
  surface, `glass-ctl` trigger, tokens only, motion ≤150 ms +
  `prefers-reduced-motion` (baked in index.css), ban-guard clean.
  Accessibility law: full listbox pattern (button `aria-haspopup="listbox"`,
  `role="listbox"`/`option`, ArrowUp/Down + Home/End + Enter/Esc,
  typeahead optional, focus returns to trigger, click-outside closes).
  Form law: the component reports value changes through the SAME
  `value`/`onChange` surface as `<select>` so call sites and the SU-3
  sentinel/override laws survive untouched (fences must stay green).
- **Test suite census (SP-4):** 167 test files, 2599 collected tests
  (2598 passed / 1 skipped as of SU-3). The suite is the loop's safety
  net and runs in minutes — the motivation is MAINTENANCE noise
  (167 files, many era-overlapping pins), not runtime.
- Zero backend change is the target for SP-1…SP-3 (frontend-only lanes);
  SP-4 touches only `tests/`.

## 0.2 SP-2/SP-3 — SCRAPPED (2026-12-16, user: "scrap the drop down for now")

The staggered GlassSelect primitive + rollout were cancelled before any
code shipped. Kept here so the census (31 native selects) and the
accessibility/form laws below stay on record if dropdowns return. The
existing native selects are untouched.

## 0.5 SP-5/SP-6 ground truth + the ANSWERED verdicts (D-SP5-1…4, user 2026-12-16)

Ground truth (verified in code, 2026-12-16):

- `package.json` has NO framer-motion (react + lucide only) — the user
  has now given the EXPLICIT dependency GO (law satisfied).
- 120fps law stands regardless of library: framer-motion may only drive
  compositor-friendly properties (`transform`/`opacity`; layout
  animations like `width`/`left`/`height` are banned in OUR app even
  though the library can do them). The CURRENT sidebar animates
  `transition-[width]` — layout thrash by definition; SP-5 retires it.
- Current surfaces: LEFT nav `Sidebar.tsx` (sticky rail, `collapsed`
  state, `duration-150` width transition) + RIGHT `ActivityDock.tsx`
  (fixed right-edge drawer, click-opened tab, `translate-x` 150ms).
- Standing motion law (index.css): ≤150 ms + `prefers-reduced-motion`
  collapse (baked).

VERDICTS (user answers 2026-12-16 — binding):

- **D-SP5-1 — framer-motion IS a dependency** (explicit user GO,
  2026-12-16; installs at the SP-7 follow-up lane that first needs it).
  App-wide motion language, not example-only. Bundle note for the audit:
  framer-motion adds ~50 kB gz — the audit weighs per-use value.
- **D-SP5-2 — ONE right-hand drawer, both breakpoints, click-only.**
  The nav becomes a right-edge click-open slide-out (reading C); the
  sticky LEFT rail's fate (retire vs icon-rail fallback) is an audit
  decision (SP-7) recorded before SP-5 code. KNOWN CONFLICT the audit
  MUST resolve: the ActivityDock is ALSO a right-edge drawer — two
  right drawers need a stacking/hand-off decision (merged shell, offset
  lanes, or dock-yields-to-drawer rules).
- **D-SP5-3 — ≤250 ms for drawer/panel slides only;** micro-interactions
  stay ≤150 ms; reduced-motion collapse + ban-guard unchanged.
- **D-SP5-4 — backend unfrozen for Phase SP** (user: "you can touch the
  backend if you want"): dashboard-supporting backend changes are
  permitted when a lane genuinely needs them; schema migrations and
  pipeline/stage code remain out of scope without their own verdict.
- **D-SP6-1 — the button style is APP-WIDE** ("implemented a style
  throughout"), inventoried by the SP-7 audit, implemented in
  audit-derived lanes — SP-6 is no longer scoped to three surfaces.

## 1. Lanes (RUN ORDER per the SP-7 audit: SP-7 ✅ → SP-1 ✅ → SP-8 ✅ →
SP-5 ✅ → SP-6 ✅ → SP-9 ✅ → SP-10 ✅ → SP-11 ✅ → SP-4; SP-2/SP-3 scrapped)

### SP-7 — Design & animation audit (docs-only) — **DONE 2026-12-16**

Deliverable `docs/spec/design-audit-2026-12-16.md` SHIPPED: the 8-family
button taxonomy + per-file census (30 files), the 17-row motion census
(keep/amend/retire — M2 sidebar `width` thrash RETIRED), the ranked
framer opportunity map, the binding shell verdict **D-SHAFT-1** (left
rail retired; top-right trigger cluster; nav drawer w-72 right-edge,
mutual exclusion with ActivityDock; both breakpoints), and the button
style-system spec. Implementation lanes SP-8/9/10/11 appended below
from its findings.

The user-directed foundation lane ("redo the docs with audit first").
Deliverable `docs/spec/design-audit-2026-12-16.md` + new implementation
lanes appended to THIS card (SP-8+) — no code, no dependency install.

Audit inventory (every dashboard surface, file-level):

1. **Interactive-surface census:** every button family (glass-ctl
   variants, accent primaries, ghost/danger, icon buttons), links, tabs,
   toggles, selects, drawers (ActivityDock), modals/confirms, toasts,
   stage panels, cards — WHERE each lives today (the app-wide button
   census D-SP6-1 needs).
2. **Motion census:** every existing animation/transition in the app
   (index.css keyframes + Tailwind duration/transition classes +
   component-level), classified: keep / amend (duration law) / retire
   (layout-property animation like the sidebar `width`).
3. **Framer-motion opportunity map:** per surface family, which
   patterns earn the dependency (drawer enter/exit via AnimatePresence,
   layout transitions, stagger, gestures, spring micro-physics) vs which
   stay CSS (micro-interactions) — with the 120fps law (compositor-only
   properties) and the ~50 kB bundle cost weighed per use (D-SP5-1).
4. **Shell decision (D-SP5-2 conflict):** the nav-drawer vs ActivityDock
   right-edge collision resolution + the left rail's fate, as a recorded
   verdict with the mobile (≤sm) and desktop (≥md) grammar sketched.
5. **Implementation lanes** appended to this card: SP-8+
   (dependency install + motion tokens, shell drawer, app-wide button
   style, per-surface passes) — each with acceptance + gates, ordered;
   the loop runs them back-to-back autonomously (user amendment
   2026-12-16 — no per-lane steering).

Acceptance: report committed; every existing animation classified; the
button + drawer censuses complete enough that SP-5/SP-6 and successors
need ZERO new discovery; loop-tooling pins green with the appended lanes.

### SP-1 — Source-card parity with ProjectCard + "Manual" rename — **DONE 2026-12-16**

**SHIPPED** (session 56, branch `sources-polish-sp1-2026-12-16`, commit
`a763723`, merged under the standing GO — see the loop-plan ledger line for
the full record). Seed `p-3` finished into FULL parity: `p-4` surface +
`gap-2` column rhythm (parity string split GlassCard/inner-div so
`data-role="source-card"` survives — GlassCard takes no arbitrary props),
badge row `gap-1.5`, delete folded INTO the actions' border-t footer row
via a new additive `footerExtra?: ReactNode` prop (absent = byte-identical
render; ariaLabel precedent), `h-full` equal-height cards (CDP
572/572/572). "Make clips by hand" → "Manual" (label + tooltip + toast;
the SX-3 spec code left the tooltip per the no-spec-codes law); sx2 pins +
su3 comment re-aimed; `mode:"quick"` byte-frozen (CDP-recorded
`{"mode":"quick"}`); Auto-clip submit unchanged (CDP-recorded `{}`).
Zero backend diff. Suite 2598/1 + ruff + ban-guard + tsc + build green;
dist fresh + committed; **CDP 15/15** (incl. 390px ×2 + console clean).

Port the ProjectCard layout discipline onto `SourceCard` (padding seed
fix already in tree — finish it): `p-4` surface (upgrade the `p-3` seed),
`flex h-full min-w-0 flex-col gap-2` rhythm, badge row for origin/
duration/size/age/missing marks, meta typography parity, delete button
folded into a `border-t border-line pt-2` footer row with the actions,
equal-height cards in the grid. Rename the hand button to "Manual"
(label + tooltip + toast label) and RE-AIM the two sx2 pins + the su3
comment. `mode:"quick"` payload frozen; zero backend diff.

Acceptance: full pytest + ruff + ban-guard + tsc + build green; sx2/sx4/
su3 pins re-aimed and green; dist fresh (rebuilt, committed); CDP on a
seeded throwaway server — sources cards carry p-4 padding (probe a
computed-style or bounding-box check), equal heights, footer rule,
"Manual" label on the card, Auto-clip submit unchanged; 390 px zero
overflow; console clean. Docs sync + self-merge (standing GO).

### ~~SP-2 — GlassSelect staggered dropdown~~ — SCRAPPED (2026-12-16)

Cancelled by the user before code; see §0.2. Do not work.

### ~~SP-3 — GlassSelect rollout~~ — SCRAPPED (2026-12-16)

Cancelled with SP-2; see §0.2. Do not work.

### SP-5 — Slide-out redesign: ONE right-hand click drawer, both breakpoints — **DONE 2026-12-16**

**SHIPPED** (session 58, branch `sources-polish-sp5-2026-12-16` off
`855d18a`, merged under the standing GO — see the loop-plan ledger line).
`Sidebar.tsx` DELETED; content carried verbatim into NEW
`components/NavDrawer.tsx` (D-SHAFT-1 grammar: `fixed right-0 top-0
z-50 w-72 max-w-[85vw] h-full`, LEVEL-3 glass dock parity, click-only
both breakpoints, scrim/Esc/Tab-trap/focus-return, nav-click-navigates-
and-closes); top-right `data-role="nav-trigger"` (glass-ctl, shifts
-320px transform-only while the dock is open); ActivityDock CONTROLLED
(`open`/`onToggle`/`onClose`; markRead rides an open-effect; the 150 ms
transform slide untouched) with the mutual exclusion in Shell (opening
either surface closes the other); motion = SP-8 tokens (`drawerVariants`
+ `microTransition`, AnimatePresence, compositor-only ≤250 ms). Collapse
machinery (`clipper.ui.sidebar` key, `transition-[width]`) died with the
rail. ZERO backend diff (D-SP5-4 permission unused). 15 red-first pins
`tests/test_sp5_nav_drawer_2026_12_16.py` + SEVEN stale pin files
re-aimed off `Sidebar.tsx` (s1 collapse-key pin flipped to honest-
removal; s2d dvh marker → shell-root `min-height:100dvh`). **SP-8
allowlist extended IN-LANE** (`components/NavDrawer.tsx` added to the
framer import fence — the SP-8 section's own sanction). Suite **2623/1**,
ruff + ban-guard + tsc + build clean; review 0 hard / 0 spec-missing;
**CDP 17/17** (hover-does-NOT-open, mid-slide transform-only proof,
mutual exclusion, 390px flush-right + zero overflow, console clean).
Harness faces: full chromium won't boot on this box → playwright
`chrome-headless-shell` + `--no-sandbox`; flush-right asserts key on
`clientWidth` (fixed positioning excludes the 15px scrollbar); the O1
roadmap-word scan is COMMENT-INCLUSIVE — UI source comments must dodge
the word "translate". Acceptance below kept verbatim as the record:

Scoped by D-SP5-1…4 + the SP-7 audit's shell verdict. Rebuild the
slide-out grammar on the pasted example's BASELINE, adapted to the
studio glass paradigm (the example's neutral greys never ship as-is):

- ONE right-edge nav drawer, click-open/click-close, BOTH breakpoints
  (D-SP5-2 reading C); NO hover-expand anywhere. The SP-7 audit decides
  the left rail's fate + the ActivityDock collision resolution BEFORE
  code (its verdict is binding here).
- Motion via framer-motion (installed in the SP-7 successor lane) BUT
  compositor-only: `transform`/`opacity`, ≤250 ms slides (D-SP5-3),
  `AnimatePresence` enter/exit, reduced-motion collapse via the existing
  index.css law (framer's `useReducedMotion` where it matters).
- All existing `data-role` hooks (`sidebar-nav`, dock hooks) and the R4
  admin-gating survive; keyboard access (Esc closes, focus trap while
  open, focus returns to the trigger) is part of the acceptance.
- Backend: permitted-if-needed (D-SP5-4), not expected.

Acceptance: gates green; CDP — click toggles the drawer at BOTH
390 px and desktop widths, computed styles prove transform/opacity-only
animation (no `width`/`left` transition), hover does NOT open anything,
Esc closes, focus returns, drawer + dock never overlap illegally, 390 px
clean, console clean; pins re-aimed for any changed structure. Docs sync
+ self-merge.

### SP-6 — App-wide glass button style (audit-inventoried) — **DONE 2026-12-16**

**SHIPPED** (session 59, branch `sources-polish-sp6-2026-12-16` off
`bc89190`, merged under the standing GO — see the loop-plan ledger
line). NEW `components/GlassButton.tsx` (the D-SP6-1…8 verdicts below,
implemented as written); migration per D-SP6-5 incl. the M3 150 ms
nav/theme color transitions; suite 2637/1 + ruff + ban-guard + tsc +
build clean; review 3 findings all fixed in-lane; CDP 15/15 (nudge
computed 2.5px, M3 0.15s, chip swap, Esc/focus-return, zero console
errors). Harness faces learned: Tailwind v4 emits the nudge as the CSS
`translate` PROPERTY (computed-transform probes lie) and headless
chrome needs `--blink-settings=primaryHoverType=2,availableHoverTypes=2`
for `@media(hover:hover)` to match.

**SP-6 lane verdicts (spec-first, D-SP6-1…8, recorded BEFORE code —
session 59):**

- **D-SP6-1 — the primitive.** NEW `components/GlassButton.tsx`
  (standalone file; `bits.tsx` keeps the S0 material primitives).
  `GlassButton` = `forwardRef` button (React 18) carrying the audit §1.1
  taxonomy as `variant`: **primary · secondary · ghost · danger · icon ·
  chip** (F1–F5 + F8). F6 tabs STAY `GlassTabs` (its own component;
  M10 layoutId indicator is SP-9). F7 nav rows stay the drawer's `<a>`
  grammar — the M3 amendment (150 ms color transition on nav items +
  theme toggle) lands in-lane as a class-level diff. Inline text links
  keep the ghost-LINK grammar (color shift, no nudge) — the primitive
  targets pill actions.
- **D-SP6-2 — lockup + hover nudge.** `icon` prop (lucide; size 13 sm /
  16 md / 18 icon-variant) + the label in a span carrying
  `whitespace-nowrap transition-transform duration-150
  group-hover:translate-x-0.5` — the audit §5 signature: the LABEL nudges
  x+2px on hover, compositor-only transform, ≤150 ms micro law;
  reduced-motion collapses via the M16 kill-switch. `labelClassName`
  escape hatch merges onto the label span (truncate cases, e.g. the
  upload file name). `variant="icon"` is icon-only: no nudge, the
  aria-label law unchanged. NO framer in the primitive (audit §3 row 6:
  button micro-interactions stay CSS — framer per-button = bundle cost
  with zero visual delta).
- **D-SP6-3 — states without utility conflicts.** `active?: boolean`
  SWAPS the whole highlighted color set inside the primitive (a Tailwind
  class append can never win a same-property conflict — order in the
  generated stylesheet decides, so state must be chosen, not merged):
  chip `border-line text-ink-soft` ⇄ active `border-accent/60
  bg-accent/10 text-ink`; secondary gains the same active highlight
  (the import panel's drag-over highlight and the studio Manual toggle
  ride it). Primary hover feedback = `bg-accent/10 → accent/20`
  (color-only, ban-guard clean). Disabled rides the codified
  `.glass-ctl:disabled` (the repeated inline `disabled:opacity-50`
  strings retire — identical 0.5). `className` is a GEOMETRY-only
  escape hatch (h-8/flex-1/shrink-0/px overrides); color/state belongs
  to the variant system.
- **D-SP6-4 — sizes.** `sm` = `gap-1.5 px-3 py-1 text-xs` + icon 13
  (the app's action density, default) · `md` = `h-10 px-4 text-sm gap-2`
  + icon 16 (form CTAs) · `icon` = `size-10` glass pill + icon 18
  (shell triggers). Concentric law (§5, "untouched"): NESTED controls
  keep their own radii and are NOT migrated — the Projects toolbar
  trio (r1), dock task-cancel (r1), clip-rail chips + timeline region/
  chip bands (r1/sm, selection grammar), chip-strip micro buttons, and
  the RegionRow select (truncate/min-w-0 requirement). These are
  domain/selection grammar, not the pill-action families.
- **D-SP6-5 — migration scope this lane** (audit §6 SP-6 list):
  NavDrawer trigger + M3 nav/theme color transitions; ActivityDock
  close ×; SourcesPage delete; SourceProjectActions Auto-clip/Manual;
  SourceImportPanel Upload/Import; ProjectsPage filter chips + select
  toggle + clear filters + New project; StudioPage auto-clip /
  manual-clip-toggle /
  manual-clear / transcript-run / manual-create / manual-clear-all.
  SP-11 keeps the REST of census §1.2 (JobDetail, ClipEditor,
  StudioPreviewPage, NewJobForm, all stages + panels, JobRow,
  Users/Gpu/Posts/Assets/Home, BulkDeleteBar, Toaster, SourceControls,
  bits). LIVING-DOC AMENDMENT: the plan/card SP-11 text "Studio 12"
  is amended — StudioPage's pill ACTIONS migrate here; the 6 kept
  Studio sites are the D-SP6-4 domain grammar, permanently SP-11's or
  nobody's.
- **D-SP6-6 — behaviour fence.** ZERO backend diff (frontend-only
  lane; the D-SP5-4 permission goes unused). Every `data-role`,
  `onClick`, `disabled`, `title`, `aria-*`, and `type` contract passes
  through the primitive untouched; submit contracts byte-identical
  (Auto-clip `{}`, Manual `{mode:"quick"}`, Import, Create-N loop) —
  the existing sx/su/sp pin families + a CDP fetch recorder prove it.
- **D-SP6-7 — one-primary law, honestly.** F1 primary = the accent/10
  ACTION accent (not accent-FILL; no accent-filled button is
  introduced). Where two primaries can share a view, disabled-gating
  keeps exactly ONE actionable: transcript-run renders only while the
  transcript gate holds Create disabled; manual-create is disabled
  without a transcript. The accent-FILL one-per-view law (UX-4)
  stands unchanged.
- **D-SP6-8 — ActivityDock edge tab stays bespoke.** The edge-attached
  half-pill tab + unread badge is not a pill action (concentric/edge
  geometry); SP-9 owns the dock's motion pass. Its close × migrates
  (ghost); the task-cancel row button keeps r1 concentric (D-SP6-4).

Scoped by D-SP6-1: the button/link family gets ONE style language
throughout the app, derived from the SP-7 census (every family listed
there migrates in SP-6 or an explicitly appended successor lane). The
baseline: icon + label lockup, hover = `translate-x` nudge + colour
shift ≤150 ms (micro-interaction law), consistent radii per the
concentric law, focus-visible rings kept; framer-motion only where the
audit's map says it earns it. Zero behaviour change — class-level +
minimal-markup diff (the UX-4 law); every submit/click contract
pinned-untouched. Ban-guard clean (no shadows/gradients creep).

Acceptance: gates green; the audit's census checklist ticks every
migrated family (fence pins where existing btnCls-parity pins exist);
CDP — hover nudge visible, click contracts unchanged (Auto-clip submit
byte-identical), 390 px clean, console clean. Docs sync + self-merge.

### SP-8 — Motion foundation (framer-motion install + tokens) — **DONE 2026-12-16**

**SHIPPED** (session 57, branch `sources-polish-sp8-2026-12-16`, commit
`633774e`, merged under the standing GO — see the loop-plan ledger line).
`framer-motion ^15.0.3` installed (D-SP5-1 GO on record) + NEW pure
`src/lib/motion.ts` — ZERO imports/JSX (node `--experimental-strip-types`
runnable): `DUR_SLIDE = 0.25` / `DUR_MICRO = 0.15` / `STAGGER = 0.03`,
one easing vocabulary (`EASE_OUT` bezier), `slideTransition` /
`microTransition` / `staggerDelay`, and the shared compositor-only
variants mapped to the audit §6 consumers — `drawerVariants` (SP-5
right-edge drawer), `slideUpVariants` (SP-9 M12 bar), `fadeIn`/`fadeOut`
(toasts/scrims), `listVariants`/`listItemVariants` (SP-9/SP-10 staggers),
`tabPillTransition` (SP-9 M10 indicator). `MotionConfig
reducedMotion="user"` wraps `<Shell />` at the App root (M16 extension).
NO component consumes framer — enforced by an import-inventory fence pin
(allowlist = `App.tsx`; SP-5/SP-9/SP-10 extend it IN-LANE). 10 pins
`tests/test_sp8_motion_foundation_2026_12_16.py` (red-first verified:
3 failed + 4 errors pre-implementation — dependency/token/App-root/dist
pins); suite 2608/1, ruff + ban-guard + tsc + build clean; CDP SMOKE
10/10 (app boots under the provider, all routes render, 390px clean,
console clean — no visual acceptance required: zero visual change by
design). Review 0 hard / 0 spec-missing.

**Living-doc amendments recorded in-lane:**
1. **Bundle-cost correction (audit §3 note):** framer-motion v15's
   `MotionConfig` measured **+625 B raw** in the built bundle — far under
   the audit's ~50 kB gz estimate (v15 tree-shakes aggressively; the cost
   scales with actual CONSUMERS, which land in SP-5/9/10). The audit's
   "weigh per-use value" math improves, not worsens.
2. **Type-compatibility verified:** every exported variant/transition is
   assignable to framer's `Variants` type (tsc scratch check, exit 0) —
   SP-9/SP-10 hit ZERO type friction consuming these tokens.
3. `lib/motion.ts` is TREE-SHAKEN out of the current dist BY DESIGN
   (zero consumers) — the dist-freshness pin keys on the `reducedMotion`
   marker only; token literals enter the bundle with SP-5.

Audit §6. `npm i framer-motion` (explicit GO D-SP5-1 — the dependency
law is satisfied on record) + NEW `lib/motion.ts` (pure tokens:
`DUR_SLIDE = 0.25`, `DUR_MICRO = 0.15`, `STAGGER = 0.03`, shared
enter/exit variants — no JSX) + `MotionConfig reducedMotion="user"`
at the App root (M16 extension). NO component consumes framer yet.
Acceptance: gates + ban-guard + tsc + build; pins: dependency in
package.json, tokens pure/node-runnable, zero framer imports outside
App.tsx/lib; dist freshness. Docs sync + self-merge.

### SP-9 — Motion showcase pass

Audit §6: M10 GlassTabs `layoutId` sliding active pill; M11 Toaster
AnimatePresence enter/exit + burst stagger; M12 BulkDeleteBar slide-up
(transform); M4 ActivityDock drawer → AnimatePresence mount/unmount
≤250 ms (D-SP5-3); M9-adjacent list staggers (dock task rows). All
compositor-only; reduced-motion honest. Acceptance: gates; CDP — tab
indicator slides, toast enters/exits, dock opens/closes ≤250 ms, 390 px
clean, console clean. Docs sync + self-merge.

**SP-9 lane verdicts (spec-first, D-SP9-1…5, recorded BEFORE code —
session 60):**

- **D-SP9-1 — M10 GlassTabs sliding pill.** The active tab's `bg-card`
  class swap becomes a framer `layoutId` indicator: the ACTIVE button
  renders `motion.span.absolute.inset-0.rounded-pill.bg-card` with
  `layoutId` unique PER TABLIST INSTANCE (React `useId` — two mounted
  tablists must never share an id or the pill jumps between them)
  + `tabPillTransition` (the SP-8 micro token). The button keeps its
  150 ms `transition-colors` text swap and loses `bg-card` (the
  indicator carries the fill); the label gets a `relative` span so it
  paints above the pill. framer layout animations run through its
  transform projection (the compositor-friendly mechanism — this is
  the audit §3 row-4 sanctioned marquee moment; the SP-8 variant
  walk bans layout PROPS in variants, not framer's own projection).
  Every GlassTabs consumer (studio stages, caption studio, dev
  gallery) upgrades by construction — ZERO call-site change; the s2b
  wrap grammar (`flex-wrap` / `sm:flex-nowrap`) is untouched.
- **D-SP9-2 — M4 ActivityDock: framer slide, NOT unmount (recorded
  deviation).** The audit's "AnimatePresence mount/unmount" wording is
  amended: the edge tab lives INSIDE the `<aside>` and is the ONLY
  affordance to open the dock — unmounting when closed deletes the
  trigger itself. The honest conversion: `<aside>` becomes
  `motion.aside` whose `x` is driven by `open` through the shared
  `slideTransition` token (DUR_SLIDE 0.25 — the D-SP5-3 ceiling;
  the old 150 ms CSS transition retires), compositor-only transform;
  the task list `<ul>`/`<li>` carry `listVariants`/`listItemVariants`
  keyed to `open` (rows stagger in on EVERY open). Polling, the
  edge tab, markRead, and the mutual-exclusion contract all ride
  unchanged. SP-5's "dock keeps its CSS slide" pin is RE-AIMED to the
  framer slide (the transform-only law it protected is unchanged).
- **D-SP9-3 — M11 Toaster: AnimatePresence + burst stagger.** The
  container renders ALWAYS (the `return null` early-exit dies — exit
  animations need a surviving AnimatePresence, and a persistent
  `role="status"` aria-live region is the a11y-correct shape); the
  container gains `pointer-events-none` + each toast
  `pointer-events-auto` (an always-mounted fixed w-80 box must never
  eat clicks). Per toast: y-8 slide + fade ≤150 ms (`microTransition`,
  the motion.ts `toastVariants`). BURST STAGGER = NEW pure
  `burstStagger(ids, seen)` in motion.ts: toasts not in the seen-set
  get `staggerDelay(k)` by arrival order (a burst of N lands staggered;
  a single toast has delay 0); Toaster tracks the seen-ids in a ref.
  Node-pinned over the REAL TS. UX-1 contracts (humancopy, icons,
  details disclosure, dismiss, 10 s auto-clear, `data-role` hooks)
  pass through byte-identical.
- **D-SP9-4 — M12 BulkDeleteBar slide-up + slide-out.** The bar's root
  becomes `motion.div` with the SP-8 `slideUpVariants` (y-slide +
  fade, `slideTransition`) AND an exit variant (slides back down);
  BOTH mount sites (ProjectsPage, AssetLibraryPage) wrap the
  conditional in `AnimatePresence` so cancel/deselect slides OUT too.
  Behaviour fence: every prop/`data-role`/confirm/`busy` contract
  passes through untouched — presentation only.
- **D-SP9-5 — scope fences.** (1) M9 JobDetailPage chevron stagger is
  the audit's "may" — NOT this lane (the card's stagger site is the
  dock rows; first-paint grid staggers belong to SP-10). (2) The SP-8
  framer-import allowlist extends IN-LANE (its own sanctioned
  mechanism) to: `bits.tsx`, `Toaster.tsx`, `BulkDeleteBar.tsx`,
  `ActivityDock.tsx`, `ProjectsPage.tsx`, `AssetLibraryPage.tsx`.
  (3) ZERO backend diff — frontend-only lane (the D-SP5-4 permission
  goes unused). (4) framer touches NOTHING on layout props: the only
  layout-class motion is framer's own `layoutId` projection (D-SP9-1),
  sanctioned by audit §3 row 4.

Acceptance (unchanged): gates; CDP — tab indicator slides, toast
enters/exits, dock opens/closes ≤250 ms, 390 px clean, console clean.
Docs sync + self-merge.

**SP-9 OUTCOME (SHIPPED — session 60, branch
`sources-polish-sp9-2026-12-16`, standing merge GO):** all five
verdicts landed as specified. D-SP9-1 `layoutId` pill live (useId
per tablist — CDP-proven exactly-one-pill-per-tablist before AND
after a slide); D-SP9-2 dock is `motion.aside` on `slideTransition`
(stays mounted, off-screen when closed, mid-slide samples differ with
width constant — compositor-only law proven in a real browser);
D-SP9-3 Toaster always-mounted + `burstStagger` node-pinned over the
REAL TS (laws: fresh ids stagger by arrival order, seen ids consume
no step, zero-is-valid, inputs never mutated); D-SP9-4 bar slides
in/out via AnimatePresence at BOTH mount sites; D-SP9-5 fences hold
(allowlist extended in-lane, JobDetailPage framer-free, zero backend).
16 red-first pins `tests/test_sp9_motion_showcase_2026_12_16.py`.
Stale pins re-aimed IN-LANE (both were SP-5/SP-9-sanctioned consumers
of the CSS-slide pin): `test_sp5::test_dock_slide_stays_transform_based`
+ `test_studio_s2d::test_dock_slide_keeps_the_150ms_cap` → the token
slide (the s2d cap note: the class it replaces was 150 ms; the token
ceiling is D-SP5-3's 250 ms). Suite **2652 passed / 1 skipped**, ruff
+ ban-guard + tsc + build clean. Review: ONE hard finding caught and
fixed in-lane before merge — the dock list container animated to
`"open"/"closed"` while `listVariants` keys are `hidden`/`show`
(silently dead stagger; CDP couldn't see it because the seeded dock
was empty) — fixed + a fence now pins the animate-state names. CDP
**24/24** on a throwaway server (:8731/8732, fresh `/tmp/sp9-cdp`,
CWD-local config.yaml, auth off, seeded job; re-run after the fix).
Harness notes (2 new faces): (a) a fixed right-edge element's flush
assert must key on `document.documentElement.clientWidth` — the
classic 15px scrollbar makes `innerWidth` over-count (SP-5 lesson,
second occurrence, now burned into the probe); (b) measuring a
MOUNTED-but-slid-off drawer's `getBoundingClientRect` includes its
edge tab (which pokes out by design) — probe the CONTENT child, not
the shell. NEXT: **SP-10 — grid/list layout motion**.

### SP-10 — Grid/list layout motion (exit + reflow) — **DONE 2026-12-17**

Audit §6: M6/M7 hand-rolled `leaving` class-pairs (JobRow/ProjectCard)
replaced by framer exit + auto-reflow (`layout` + AnimatePresence) on
Projects/JobRow/Sources grids; `transition-all` amendments (M6). Submit
deletes stay the SAME mirrors; the exit animation is presentation only
(delete flow pins untouched). Acceptance: gates; CDP — delete a card →
exits + siblings reflow smoothly, 390 px clean. Docs sync + self-merge.

**SP-10 lane verdicts (spec-first, session 61, committed BEFORE code):**

- **D-SP10-1 — the exit vocabulary is ONE pure addition**: NEW
  `gridItemVariants` in `lib/motion.ts` carrying the retired hand-rolled
  leaving pair VERBATIM into framer form (4px y-drop, `scale 0.99`,
  fade — all compositor-only, micro law ≤150 ms). The module stays pure
  (zero imports); `listVariants` (container stagger) is REUSED as-is.
- **D-SP10-2 — reflow mechanism**: `AnimatePresence mode="popLayout"`
  around each grid's item list + `layout` on EVERY item (Projects grid,
  Projects list, Sources grid). popLayout pops the exiting item out of
  flow immediately so siblings GLIDE into the gap during the fade (the
  audit's "auto-reflow, not just fade" moment); framer projection is
  transform-only, so the 120fps compositor law holds. The grid
  containers gain `relative` so a popped item positions against its own
  grid, not an ancestor.
- **D-SP10-3 — the hook timer retires**: `useJobActions`' 160 ms
  `setTimeout` + `leaving` set were hand-coded framer's job. On mirror
  success `onDeleted` now fires IMMEDIATELY; AnimatePresence drives the
  exit, then unmounts. `leaving` disappears from the hook return, the
  JobRow prop, and the ProjectCard prop (ProjectsPage is the only
  consumer — verified). CONFIRM text, mirrors, toasts, dock note copy:
  untouched (presentation-only diff).
- **D-SP10-4 — first-paint stagger (audit §3 row 5, SP-9 deferred the
  grids here)**: the container pattern ActivityDock already ships —
  `motion.ul/div` with `listVariants` (`staggerChildren`) + items
  inheriting the variant labels. Later mounts (filter/search changes)
  fade in individually without stagger; CDP verifies both legs and any
  glitch is recorded, not guessed.
- **D-SP10-5 — Assets grid is OUT of scope**: the census (§1/§2) carries
  no hand-rolled leaving pair there (deletes are bulk-only through the
  task watcher + reload); per audit §7 the census IS the discovery, so
  the §3 row-2 "+ Assets" clause is satisfied by NOT carrying it.
- **D-SP10-6 — Sources needs ZERO new state**: the delete flow already
  refetches; the row's key disappears and presence animates the exit +
  reflow. No hook, no leaving set, no timer.
- **D-SP10-7 — `forwardRef` on the three item components** (JobRow,
  ProjectCard, SourceCard) onto their motion element: popLayout measures
  the exiting child through its ref; the public props are otherwise
  unchanged (additive-ref pattern).
- **D-SP10-8 — M6's `transition-all` dies WITH the pair**: the class is
  removed, not replaced — framer owns enter/exit, CSS keeps hover-only
  transitions (M8 thumb law untouched). No other surface changes.

Reduced motion rides the standing pair (App-root `MotionConfig
reducedMotion="user"` + the index.css kill-switch) — unchanged.
Acceptance per the lane text above; pins: node laws over the REAL
motion.ts (compositor-only walk incl. the exit variant), source fences
on the three surfaces + the retired-timer law, the SP-8 framer-import
allowlist extended IN-LANE (JobRow.tsx, SourcesPage.tsx — ProjectsPage
already listed), delete-mirror survival fences, dist freshness on the
`popLayout` marker + real-dist ban guard.

**SP-10 OUTCOME (SHIPPED — session 61, branch
`sources-polish-sp10-2026-12-16`, spec-first `0f7f206` + code
`cecda7d`):** ALL EIGHT verdicts landed as written. NEW `gridItemVariants`
(the retired pair verbatim: y 4 / scale 0.99 / fade, micro law,
compositor-only); JobRow/ProjectCard/SourceCard are framer grid items
(`forwardRef` onto the motion element, `layout`, `exit="exit"`,
`data-role="grid-item"` — ProjectCard's role is the token list
`grid-item project-card`, probes use `[data-role~=...]`); the Projects
grid + list and the Sources grid run `AnimatePresence
mode="popLayout"` over `relative` containers with `listVariants`
first-paint stagger; the `useJobActions` 160 ms timer + `leaving` set
are RETIRED (`onDeleted` fires the moment the mirror returns); Sources
delete gained zero state; `transition-all` removed from both M6/M7
surfaces. D1 drift fence re-aimed for the forwardRef form
(`export const JobRow = forwardRef…` — the one-shared-copy law intact);
SP-8 AND SP-9 allowlists both extended in-lane. 11 pins
`tests/test_sp10_grid_motion_2026_12_16.py` — red-first verified (9
failed + 1 error pre-implementation); dist-freshness marker is
`grid-item` (the verdict text's `popLayout` marker is NOT dist-unique —
framer ships the string in the bundle regardless). Suite **2663/1**,
ruff + ban-guard + tsc + build clean. **CDP 12/12** (:24319, fresh
`/tmp/sp10-cdp`, 4 jobs + 3 sources seeded): first paint settles opacity
1 ×4; grid delete → mid-exit opacity **0.41** (the framer exit is REAL,
not a class swap), 3 cards no ghost, survivors reflow `[209,209,520]`
(true grid rows); list view 3 LIs, delete → 2 no ghost; sources delete
→ 2 no ghost; 390 px zero overflow; console clean. Harness faces (3 new):
a ONE-SHOT dialog listener hangs the second confirm (make it permanent),
`grep|kill -9` whose pattern text appears elsewhere in the same shell
command kills the shell itself (137), and reflow-top probes must sleep
past the 150 ms survivor glide or mid-animation transforms fake bad row
grouping.

### SP-11 — App-wide button sweep (census checklist)

(LIVING-DOC AMENDMENT, SP-6 session 59: "Studio 12" is DONE —
StudioPage's pill actions migrated to the GlassButton primitive in
SP-6; its remaining sites are D-SP6-4 domain grammar, not census
families. ProjectsPage/SourcesPage/SourceProjectActions/
SourceImportPanel/NavDrawer/ActivityDock likewise migrated in SP-6.)

Audit §5/§1.2: migrate the REMAINING census files (JobDetailPage 15,
ClipEditorPage 11, StudioPage 12, stages, Users/Gpu/Posts/AssetLibrary/
Home/NewJobForm…) to the SP-6 GlassButton primitive; the audit's
per-file checklist ticks per file in the commit. Class-level +
minimal-markup diff only; every submit/click contract pinned-untouched.
Acceptance: gates + census-complete fence; CDP sweep of 3 surfaces;
390 px clean. Docs sync + self-merge.

**LANE VERDICTS (session 62, spec-first, BEFORE code):**

- **D-SP11-1 — migrate set (pill-action families F1/F2/F4/F5 → the
  primitive).** Every raw `<button>` pill action in the remaining
  census files migrates: JobDetailPage (RUN/RE-RUN/STOP/make clip/
  approve/reject/re-render/re-layout/Regen metadata/delete ×2/form
  saves), ClipEditorPage (approve/reject/re-render/re-layout/preview
  frame/delete/apply & commit/reset preview/save trim/reset),
  StudioPreviewPage (all 5 demo buttons — the showcase page demos the
  PRIMITIVE now), NewJobForm (upload +/submit/Download/mode pills),
  SubjectPickPanel (open/apply/reset/close), ReframeStage (format
  pills + mode toggles → `chip` + `active`, the SP-6 Manual-toggle
  precedent; re-layout/burn), JobSettingsPanel (save gate/re-select &
  run/asr save/format save), CaptionsStage (apply/reset/re-render/
  burn), ClipPostingPage (4 enqueue buttons), ManualCropPanel (4),
  JobRow (from-source/RUN/RE-RUN/delete), BatchReframeSection
  (select all/none/Preview changes), UsersPage (remove/create/save),
  ExportStage (re-render/approve/reject), BulkDeleteBar (select all →
  `chip` — F8 names it; Delete selected → `danger`; cancel → `ghost`),
  BatchApplyPanel (Preview diff/Undo), PostsPage (retry/cancel),
  AssetLibraryPage (type chips + select-mode → `chip` + `active`),
  Toaster (dismiss × → the ActivityDock close-× precedent: `ghost`
  + `size-7`), GpuPage (apply).
- **D-SP11-2 — documented keeps (domain grammar, stay raw).** The
  census-complete fence allow-lists exactly: StudioPage 6 sites +
  ProjectsPage toolbar pair (D-SP6-4), ActivityDock edge tab +
  task-cancel (D-SP6-8/D-SP6-4), SourceControls transport pair
  (SX-5 player grammar), bits GlassTabs (F6), NavDrawer theme toggle
  (F7 nav-row grammar), HomePage recipe CARDS (card grammar, not
  pills), JobDetail chevron + JobSettings disclosure header (quiet
  disclosure grammar), CaptionsStage preset ROWS (list-selection
  grammar), SubjectPickPanel candidate chips (palette-coloured
  selection grammar), ClipEditor trim handles (M15 gesture law),
  Toaster details link (ghost-LINK grammar), NewJobForm file-remove
  micro × (chip-strip micro), and the TWO warn-bordered write buttons
  (BatchReframeSection apply + BatchApplyPanel apply) — the warn tint
  is deliberate "this WRITES" semantics and the six-variant taxonomy
  is frozen (D-SP6-1); adding a warn variant is a future decision, not
  a silent class merge.
- **D-SP11-3 — accent-FILL retires into `primary`.** The surviving
  accent-filled buttons (JobDetail/ClipEditor approve, CaptionsStage
  apply, JobSettings re-select & run, ClipPosting Post dry-run,
  BatchReframe/BatchApply previews, NewJobForm submit, StudioPreview
  "Get clips") become `variant="primary"` — D-SP6-7 ("no accent-filled
  button is introduced") applied as REMOVAL: after the sweep the only
  primary language in the app is the accent/10 tint.
- **D-SP11-4 — primitive icon-size repair.** The primitive documented
  `icon` variant = size-10 glass pill but its size branch skipped
  `SIZE_BASE` for icon variants (the NavDrawer trigger has been
  rendering at ~icon width since SP-6). Fixed in-lane
  (`isIcon ? SIZE_BASE.icon : …`) + source pin — the sweep reuses the
  icon variant (NewJobForm upload +) so the contract must hold.
- **D-SP11-5 — census fence + retired-constant sweep.** New pin file
  fences the per-file raw-`<button>` counts against the keep table,
  the primitive import in every migrated file, retirement of the
  per-file `btnCls`/`btnPrimary` constants whose last raw site is
  gone, survival of every `data-role`/endpoint/click contract
  (spot pins), and dist freshness. Zero backend diff (D-SP6-6 law
  carries).

**SP-11 OUTCOME (SHIPPED — session 62 impl + session 63 recovery-ship,
branch `sources-polish-sp11-2026-12-17`, spec-first `1fb0c27`):** all
FIVE verdicts landed as written. **RECOVERY NOTE:** session 62 died
mid-implementation (model glitch: "No models match pattern
ollama/qwen4-35b-a3b-128k") after the spec-first commit + full
implementation, leaving a dirty tree; the driver's dirty-tree guard
halted the loop correctly; session 63 verified the orphaned WIP green
and shipped it — no work was redone. Code: **82 button sites migrated
to the SP-6 primitive** (17 → 99 GlassButton sites in src) across 21
UI files — JobDetailPage, ClipEditorPage, StudioPreviewPage (the
showcase now demos the PRIMITIVE), NewJobForm, SubjectPickPanel,
ReframeStage (format pills + mode toggles → chip `active`),
JobSettingsPanel, CaptionsStage, ClipPostingPage, ManualCropPanel,
JobRow, BatchReframeSection, UsersPage, ExportStage, BulkDeleteBar,
PostsPage, AssetLibraryPage (type chips + select toggle → chip),
Toaster (dismiss × → ghost `size-7`, the ActivityDock close-×
precedent), GpuPage. The accent-FILL language is RETIRED app-wide
(D-SP11-3) — survivors ride `variant="primary"`. **D-SP11-4 primitive
repair:** the icon variant's skipped size branch fixed
(`isIcon ? SIZE_BASE.icon : …`) + source pin — the NavDrawer trigger's
~icon-width bug dies with it. 13 per-file `btnCls`/`btnPrimary`
constants RETIRED with their last raw site; both retired class strings
gone from src AND dist. **ONE keep beyond D-SP11-2, documented:**
ExportStage's anchor actions (GlassButton renders real `<button>`
only) keep raw markup carrying the primitive's exact class string via
a local `anchorCls` so the bar reads as one set — anchors are not
census buttons; the keep table counts `<button` sites and is
unaffected. Fence `tests/test_sp11_button_sweep_2026_12_17.py`: the
28-file per-file raw-`<button>` KEEP table (a NEW raw button outside
the table fails the pin — census stays complete as the app grows),
full-migration import fences ×11, retired-constant + retired-string
fences (src + built dist), the icon-size repair pin, 10-surface
data-role/endpoint/click survival spot pins, dist freshness, real-dist
ban guard. 5 stale pin files re-aimed (UX-4/F3-2026-12-13/F4/O-2/SP-9
pins that pinned the retired per-file class strings — verdicts cited
inline). Suite **2727 passed / 1 skipped**, ruff + ban-guard + tsc +
build clean, dist fresh + committed (build reproduces byte-identical
hashes). Review (two-axis, recovery session): 0 hard / 0 spec-missing.
**CDP 12/12** on a throwaway server (:34811, fresh `/tmp/sp11-cdp`,
CWD-local config.yaml, auth off, ZERO seeding): three census surfaces
`#/` (16 primitive buttons incl. the size-10 icon upload at 50px over
a 20px root — the D-SP11-4 repair measured live), `#/gpu` (3 primitive,
0 raw), `#/studio-preview` (15 primitive, 0 raw — the showcase demos
the primitive); 390 px zero overflow on all three; console clean.
Harness note (1 new face): the per-surface raw-button census must
EXCLUDE the shell — the NavDrawer theme toggle (F7 keep) renders on
every page and reads as a stray raw button otherwise. NEXT: **SP-4 —
test-suite triage** (last lane). Prod: SP-11 goes live on the user's
next `clipwebrestart`.

### SP-4 — Test-suite triage + strict-redundancy deletion (AUTONOMOUS)

Amended 2026-12-16 (user: "I don't want to guide anything") — the
user-approval gate is REPLACED by a strict-redundancy bar the lane must
prove per deletion. **Constraints (hard):** (1) a test is deletable
ONLY if it is PROVABLY redundant: its behavior is already covered by a
named surviving test, OR it pins a feature that no longer exists (name
the commit that removed it); (2) never deletable: behavior/contract
pins, migration pins, dist-freshness + ban-guard pins, drift fences,
zero-is-valid/honesty laws, loop-tooling pins — coverage count is NOT
the criterion, COVERAGE LOSS is; (3) MERGE (consolidating overlapping
pins) preferred over delete; (4) deletions ride the SAME green-gates +
merge path as any lane; (5) the ledger line reports the exact delta and
the surviving-suite count.

Deliverable: `docs/spec/test-triage-2026-12-16.md` — per-file census
(167 files): what it pins, era, classification KEEP / MERGE / DELETE
with the one-line redundancy proof; then the SAME lane executes the
MERGE/DELETE commits + re-aims + gates (report and execution may be one
commit series on the lane branch).

Acceptance: report committed; every DELETE row names the covering pin
or the removing commit; full suite + ruff green post-deletion; suite
delta recorded in the ledger.

#### SP-4 OUTCOME — SHIPPED 2026-12-17 (session 64)

Baseline was RED at entry (SP-11's dist-freshness pin — stale bundle by
3 ms from session 63's rebuild); fixed with a rebuild only (no tracked-
file change), then 2727/1 + ruff green before touching anything. Census
of ALL 173 files (the plan said 167 — the tree grew; the census names
all) shipped as `docs/spec/test-triage-2026-12-16.md` with the
never-delete class map and the verified-NOT-redundant list (same-name
different-subject clusters kept — name collision ≠ redundancy). Executed
on `sources-polish-sp4-2026-12-17` (37 files modified, 1 added):
**MERGE A** — the ban-guard pin existed 34× in ≥3 drifted bodies; it is
never-deletable, so MERGE: new uncollected `tests/webdist.py::
assert_dist_ban_clean`, 34 pins call through (every node survives by
name, Δ0); sp6's subprocess form + r0's catches-violations deliberately
kept (different mechanisms). **MERGE B** — selection's temporal_iou
value pin deleted (−1) after folding its 2 extra cases into the
canonical candidates pin; the re-export IDENTITY pin survives (covered
by named pin). **DELETE C** — MQ-2's `test_fallback_deterministic` (−1),
covered by `test_metadata.py::test_fallback_deterministic`. **DELETE D**
— 2 dead-classic-CSS tombstones in `test_ui_polish_2026_12_10.py` (−2),
feature removed by `d088632` (T1a), covering pins named (d0 identity
chip; gpu-monitor/W3/F4). Suite **2723 passed / 1 skipped** = 2728 −
the 4 proven; ruff clean; tests-only diff so no tsc/build/CDP (the
suite's ban-guard + freshness pins are the UI gate). Discovery for a
future card: `app.css` ≈2.6k lines mostly dead classic-UI CSS post-T1a
(cleanup candidate; out of SP-4 scope). **PHASE SP COMPLETE.**

## 2. NOT in this card

- Dropdown animation of ANY kind (scrapped 2026-12-16 — may return as a
  new lane; the §0 census + laws stay on record).
- Schema migrations / pipeline-stage changes (D-SP5-4 unfroze the BACKEND
  for dashboard support only; M-stage code still needs its own verdict).
- Renaming historical ledger/plan text (history keeps its words).
- The `mode:"quick"` submit vocabulary (frozen; only the LABEL changes).
- Pipeline/stage feature work beyond dashboard support (D-SP5-4) — this
  phase is design + the recorded lanes; genuinely NEW design ideas the
  audit surfaces become appended lanes, worked autonomously, but brand-
  new FEATURE scope is a future card.