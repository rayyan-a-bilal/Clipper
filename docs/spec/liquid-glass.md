# Liquid Glass design reference — Clipper studio edition (2026-12-11)

> The visual direction for `docs/spec/cards/studio-redesign-2026-12-11.md`.
> This is a **spec, not yet law**: parts of it contradict the standing
> Runway-inspired rules in `.agents/skills/clipper-ui/SKILL.md` ("zero
> backdrop-filter", "NEVER pills", gradient/shadow bans). Per the
> spec-before-code rule, lane **S0** records the dated decision that
> supersedes those specific rules — and amends `scripts/check_ui_bans.py`
> in the same commit. Everything NOT listed as superseded still binds.
>
> Apple's design language is referenced as *inspiration only*: no Apple
> assets, no proprietary fonts, no literal iOS/macOS components, no
> OpusClip branding or style names.

---

## 1. Product feel (the goal in one paragraph)

Clipper's studio should feel like a premium native creative application: a
deep, atmospheric environment; video as the hero; large translucent glass
workspaces holding content; compact floating glass controls hovering above
the content. Depth comes from **material** (blur + translucency + light),
not from heavy shadows. Restraint is still the brand: the existing teal
accent, the "UI stays invisible, the content is the design" principle, and
the honesty rule (the UI shows pipeline reality) all survive untouched.

## 2. Token audit (what exists today — `src/clipper/web/ui/src/index.css`)

Current `@theme` tokens (mirror of classic `app.css`): `ink #14202A`,
`ink-soft #45535F`, `paper #F7FAFC`, `panel #0B0E14`, `panel-2 #121722`,
`line #DDE5EC`, `accent #22D3C5`, `accent-deep #087F79`, `card #FFFFFF`,
`ok/warn/err` triad; `.dark` scope redefines all (dark = standing default);
`html{font-size:125%}` root scale; focus-ring outline; reduced-motion
kill-switch. **Keep every one of these.** The glass layer ADDS tokens; it
does not repaint the palette. Surfaces stay neutral (tinted UI shifts
perceived clip color — standing rule).

New token family introduced by S0 (names are proposals, all under `@theme`):

| Token (light / dark) | Role |
|---|---|
| `--color-glass-1` / dark: translucent near-black | Level-2 workspace surface |
| `--color-glass-2` | Level-3 floating control surface (slightly brighter) |
| `--color-glass-edge` | fine semi-transparent border (white @ ~10–14% light side) |
| `--color-glass-sheen` | the ONE sanctioned specular gradient (see §6 ban amendment) |
| `--color-ambient-a/b` | Level-1 background atmospheric lights (muted teal/slate washes) |
| `--blur-glass` / `--blur-glass-strong` | backdrop-filter radii (e.g. 18px / 32px) |
| radius scale: `r1 10px / r2 16px / r3 24px / pill 9999px` | fluid rounded shapes (supersedes 4/6/8 in the SPA only) |

Dark mode keeps working the same way: tokens flip under `.dark`; glass
alphas are re-tuned per theme (glass on near-black needs MORE opacity to
read, not less).

## 3. Layer hierarchy (the three levels)

**Level 1 — Application environment.** Near-black page (dark: `#05070b`-class
deep tone derived from `--color-panel`; light: soft cool wash). Atmosphere =
1–2 large, extremely muted radial light washes (ambient-a/b) fixed behind
content — subtle depth, never decoration. No parallax, no animated
backgrounds (motion budget + GPU discipline).

**Level 2 — Main content surfaces.** Large rounded glass workspaces
(`r3`), `glass-1` fill, `backdrop-blur`, `glass-edge` hairline, ONE
hairline-class shadow at most. Video previews live directly in these
surfaces with `rounded` media and black letterbox backgrounds. A workspace
contains at most one primary video + supporting controls.

**Level 3 — Floating controls.** Toolbars, pill inputs, context panels:
`glass-2` fill, stronger blur, `pill` or `r2` radius, small, high-contrast
text, one accent primary per view (standing rule). They sit ABOVE content
(absolute/fixed within the workspace), with a clear hover/focus state and
≤150 ms transitions. Floating panels open/close with opacity+translate
(≤150 ms), never layout-shoving.

**Rules of use (anti-slop):**
- Glass is for CHROME, not content: never behind video pixels, never behind
  dense tables (readability), never stacked more than 2 glass levels deep.
- Every glass surface must pass contrast with its REAL backdrop (blur makes
  this dynamic — test on busy video frames, not just empty page).
- Text on glass: primary `ink`, secondary `ink-soft` — never opacity-diluted
  body text.
- The classic admin surfaces (`#/gpu`, `#/users`, login) may keep flat
  chrome; glass is reserved for the studio/workspace experience.

## 4. Typography

Unchanged family (Inter, weights 400–600, mono for IDs). The glass direction
allows: larger confident studio headings (display scale ~1.75–2rem,
tight tracking), clear 3-step hierarchy per workspace (stage title / label /
body), micro-labels stay uppercase rem-based (root scale 125% rule — never
px text utilities). No new fonts, no webfont downloads (offline-safe rule).

## 5. Motion & interaction standards

- Existing budget BINDS: functional motion ≤150 ms, `prefers-reduced-motion`
  honored (kill-switch already in `index.css`), no `animation-delay`.
- "Spring-like where supported" is interpreted as: CSS transitions with
  gentle easing curves (`cubic-bezier(.2,.8,.2,1)` family) — NOT a physics
  library (no new deps).
- Standard states to build once in S0: hover (edge lightens / blur +2px),
  focus (existing accent ring), active (scale .97 — classic parity),
  selected (accent hairline + subtle inner glow via border, not shadow),
  disabled (opacity, no pointer), busy (existing spinner pattern).
- Press feedback everywhere is a standing standard (button doctrine).

## 6. Ban reconciliation (the S0 spec decision)

Standing bans (mechanical, `scripts/check_ui_bans.py`): no gradients, no
non-hairline shadows, no text-shadow. Proposed amendment, recorded as a
dated decision in `clipper-ui/SKILL.md` + this file before any glass CSS:

1. **KEEP** the shadow ban (hairline whitelist unchanged) — glass depth comes
   from blur + edges, not shadows. This preserves the spirit of the ban.
2. **GRADIENTS:** ban stays, EXCEPT a single whitelisted utility class
   (`glass-sheen`) implementing one muted, low-alpha specular wash
   (≤8% alpha, single direction, never neon, never `bg-gradient-*` rainbow
   utilities). The guard learns to allow exactly that declaration and
   nothing else.
3. **`backdrop-filter`:** explicitly allowed on glass tokens only (the
   classic "zero backdrop-filter" doc line is superseded FOR THE SPA).
   Performance guard: no glass element over an animating video region at
   more than 2 stacked blur layers; verify no jank in the CDP pass.
4. Everything else (reduced motion, tokens, root scale, no hard-coded
   surface colors) unchanged.

### D1 DECISION — RECORDED 2026-12-11 (user, session 3o) — SUPERSEDES the two classic doc lines for the SPA

User answer: "D1 yes allow glass" (D2–D6 answered the same way — see the
card §0). Effective immediately, FOR THE REACT SPA ONLY (the classic
`app.css` document keeps every old rule byte-for-byte):

- **`backdrop-filter` is ALLOWED on glass tokens/components** (the "zero
  backdrop-filter" line in `clipper-ui/SKILL.md` is superseded for `src/clipper/web/ui/`).
  Performance guard stands: ≤2 stacked blur layers over animating video.
- **ONE gradient utility is whitelisted: `.glass-sheen`** — a single muted
  specular wash, ≤8% alpha per stop, single direction, white only. The
  ban-guard (`scripts/check_ui_bans.py`) allows a `linear-gradient(` ONLY
  inside a `.glass-sheen{…}` rule whose every stop is white with alpha
  ≤0.08; any other gradient (including `bg-gradient-*` utilities) still
  FAILS the build. Pinned in both directions by
  `tests/test_studio_s0_2026_12_11.py`.
- **Shadows stay hairline-only** (existing whitelist unchanged); glass depth
  comes from blur + edges, not shadows.
- **Ambient washes (Level 1) are NOT gradients.** The whitelist stays
  sheen-only, so the `--color-ambient-a/b` washes ship as low-alpha solid
  layers blurred by `filter: blur()` (S1) — visually identical radial-ish
  washes, zero gradient syntax.
- **Edge token reading:** `--color-glass-edge` is a theme-aware hairline —
  light theme uses an ink-side alpha (a white edge on a light backdrop is
  invisible; the §7 contrast floor wins), dark theme uses white @ 12–14%
  exactly as the token table proposes.
- Pills (`rounded-pill`) and the fluid radius scale (r1 10 / r2 16 / r3 24)
  are allowed in the SPA studio surfaces; the classic 4/6/8-never-pills rule
  still binds `app.css`.

### D1 AMENDMENT 2 — RECORDED 2026-12-11 (user, session 3o, post-S0 review)

The user reviewed public Liquid Glass/glassmorphism reference material and
confirmed the CONCENTRIC RADIUS law is core to the intended look ("this is
what I meant by glass morphism"). Three additions, same D1 authority; drop
shadows and the SVG refraction filter remain OUT (below):

- **Concentric radius law (the law):** a nested glass surface's radius is
  `calc(outer − padding)` — the panel publishes `--glass-outer-r` +
  `--glass-pad` (token `--pad-nest: 12px`); a nested card computes its own
  radius from the inherited values (`calc(24px − 12px) = 12px`). Inner media
  insets subtract their own inset from the same chain. Fixed radius tokens
  (r1/r2/r3) remain for NON-nested use; nesting always computes.
- **`saturate()` joins `blur()` in the glass backdrop-filter tokens**
  (≈160–180% — colors behind glass stay vibrant, per the reference).
- **Inset-only rim highlights are allowed** (the curved-rim light catch):
  `box-shadow` may be used ONLY as `inset` highlights — zero blur, zero
  spread, offset ≤1px, white, alpha ≤0.30 (token `--color-glass-rim`). The
  ban-guard whitelist gains exactly this form, pinned both directions.
  Offset drop shadows of ANY size still FAIL.
- **NOT adopted (recorded so nobody re-litigates from a snippet):** the
  reference's `0 12px 32px rgba(0,0,0,.25)` drop shadow and `shadow-sm`
  (violates D1 hairline-only), OpusClip brand values (lime `#84FF4E`,
  near-black `#141418`, zinc grays — §7.6 non-replication; our tokens
  govern), radial "glow" backgrounds (the sheen whitelist stays exclusive),
  and the SVG `feDisplacementMap` refraction — the user agreed refraction
  "belongs with a perf proof": Chromium-only (`@supports` fallback aside),
  `feTurbulence`+displacement over animating video vs the ≤2-blur-layer
  guard. It may return as its own lane with a measured perf proof.
- **Extension map (user-supplied reference ideas → existing lanes, no new
  scope):** aspect-toggle pills on candidate cards → S4b; caption-style
  cycling over the preview → S5a/S5b (D6 ORIGINAL preset names only — no
  proprietary names); score-breakdown hover popover → S3 (the data ALREADY
  exists: `ScoredClip.hook/payoff/self_contained/emotion/clarity` +
  `weighted_score`, already served in `routes.py`); publish-to-platform
  pills on the export row → S7 under the shipped-platforms honesty rule
  (YouTube live; TikTok/Instagram render in their proof-pending state).

## 7. Accessibility floor (unchanged + additions)

- Contrast: all text ≥4.5:1 against its WORST-CASE backdrop (measure over
  busy video stills, not flat panels); focus rings never suppressed.
- Glass must not reduce text contrast below the classic surface's ratio.
- Keyboard: every floating control reachable, tab order = visual order;
  filmstrip/aspect selectors are real buttons/inputs with ARIA.
- Reduced motion: blur/opacity transitions collapse instantly (existing
  kill-switch covers it — pin with a test).

## 8. Component inventory (build in S0/S1; reuse everywhere after)

Existing components are kept and reskinned via tokens first; new primitives
only where no existing piece fits:

| Component | Status | Notes |
|---|---|---|
| `GlassPanel` / `GlassCard` | NEW (S0) | level-2 surface, one radius/blur variant each |
| `GlassButton` | EXTEND existing button classes | primary/secondary/danger/ghost variants via tokens |
| `GlassInput` / pill input | EXTEND `NewJobForm` input pattern | pill variant for intake bars |
| `GlassTabs` | NEW (S0) | stage tabs + Exp. D Presets/Font/Effects tabs |
| `VideoPreview` | EXISTING patterns (`ClipEditorPage`, `CaptionOverlay`) | extract shared player shell in S2 — do not rewrite |
| `ClipThumbnail` / `ClipGallery` | EXISTING (`ClipThumbs`, clip cards) | extend with score badge + platform marks (S3) |
| `AspectRatioSelector` | NEW (S4) | 9:16 / 1:1 / 16:9 / 4:5 |
| `CaptionPresetCard` | NEW (S5) | miniature type example + name + selected state |
| `PromptChip` | NEW (S6) | suggestion chips |
| `ProcessingIndicator` | EXISTING (ActivityDock, stage rail, StateBadge pulse) | reuse |
| `TrackingOverlay` | NEW (S4) | SVG box overlay keyed to `layout.json` track keys |

## 9. What must NOT happen

- No copied Apple/OpusClip assets, names, or style names ("Beasty",
  "Youshaei" etc. are OpusClip-proprietary brand names — Clipper presets get
  original names).
- No fake UI for unsupported capabilities (see audit §6: no LinkedIn/FB/X
  badges, no real-time tracking claims, no upload until the backend exists).
- No new npm deps without user approval (same rule as pip).
- No regression of: dark-default, 125% root scale, reduced-motion,
  ban-guard (as amended), CDP browser check, 390px no-overflow.
---

## T3 DECISION D-T3-1 — RECORDED 2026-12-12 (session 4e, lane A5) — video-behind-the-glass

The ui-retirement card's T3 lane ("ambient source/clip video playing
behind the glass panels", user: "opus clip does") carries a HARD perf
gate: measure `backdrop-filter` over live video BEFORE any visual work;
fail → static poster-frame blur fallback (shipped, honestly labeled).

### The measurement (the gate, run first, on the project's standard harness)
Cached chromium headless shell, `--disable-gpu` — SOFTWARE rasterization,
a deliberately CONSERVATIVE proxy for both targets (the 2080S box's real
browser composites on GPU; phone Safari is WebKit-optimized). Real
production proxy video (960×540@15fps), the shipped glass recipe stacked
over it (glass-1 18px+saturate sidebar/panel, glass-2 32px+dock, both S1
washes), rAF frame-interval sampling over 6 s windows + long-animation-
frame observer. Sanity-verified: CPU throttling real (43 ms → 234 ms
busy-loop at 6×), video advancing (`currentTime` 0.2→3.2 over 3 s).

| profile | none | poster | live, no CSS blur | live + full-screen CSS blur(24px) |
|---|---|---|---|---|
| 1280×800 dpr1 | 60 fps | 60 fps | 54.8 fps (p95 33 ms) | 44.5 fps (p95 33 ms) |
| **1920×1080 dpr1** | 60 fps | — | **52.2 fps (p95 33 ms)** | **14 fps (median 66.7 ms) — FAIL** |
| 390×844 dpr2, 4× throttle | 60 fps | 60 fps | 60 fps | 60 fps |
| 390×844 dpr2, 6× throttle | 60 fps | 60 fps | 60 fps | 60 fps |

Zero long-animation-frames >100 ms in every live row.

### The verdict
- **NO-GO: a full-screen CSS `filter: blur()` over the animating video.**
  Collapses at 1080p on the software rasterizer (14 fps). Real-hardware
  GPU behaviour is unverifiable from this host, and the gate is judged on
  MEASURED evidence, not hope — the recipe is fenced out by a test
  (`tests/test_ui_retirement_t3_2026_12_12.py`) so nobody reintroduces it
  from a snippet.
- **GO: the ambient video WITHOUT its own CSS blur.** The M1 proxy is
  already low-res; upscaling to cover + a dim overlay is intrinsically
  soft, and the glass panels' own `backdrop-filter` (the ≤2-stacked-layer
  guard) does the blurring where the video shows through chrome. Passes
  every measured profile; the ≤2-stack guard held (the probe reproduced
  the full shipped chrome stack over the video at 60 fps).
- **The card's fallback semantics survive as the a11y mode:**
  `prefers-reduced-motion: reduce` (or a hidden tab) rests the ambient
  video on its first frame — the static-poster look, by policy, not by
  degradation.

### Shipped form (`StudioAmbient.tsx`, studio-only)
Fixed `inset-0 -z-20` layer — BELOW the S1 env washes (`-z-10`), so the
washes tint it — containing the muted/looped/playsinline proxy video
(`scale-[1.03] object-cover`, `tabIndex=-1`, `pointer-events-none`,
`aria-hidden`) + ONE solid token-tinted dim overlay (`bg-env/60` — theme-
aware via the token, no gradient syntax; the D1 sheen whitelist is
untouched). Same proxy URL as the workspace player — the browser dedupes
the media resource, so no second download. Mounted by `StudioPage` ONLY,
gated on `has_proxy && proxy_url` (zero-is-valid: no proxy → no layer).

### Judgements recorded (pre-landing review, flagged not missing)
1. **Scope = studio workspace only.** The card says "source/clip video";
   liquid-glass §3 reserves glass for the studio/workspace experience, and
   the R3 clip editor retires at S7 — extending the ambient layer there
   would build on a scheduled corpse. Job-detail/other pages keep the
   static washes (pinned studio-only).
2. **One dim veil for both themes** (`bg-env/60`): the mechanism is the
   same token in both scopes (dark = near-black veil, light = light veil);
   the CDP pass verified the dark default — per-theme contrast on busy
   frames is a user-view check item (like everything else unviewed since
   S2).
3. **`preload="auto"` on the ambient video** — it shares the player's
   media resource (same URL), so the "extra" fetch is the one the studio
   page already makes; if that ever shows up as double bandwidth in a
   profile, the fix is `preload="metadata"` + play-on-canplay, not a
   second fetch path.

Real-hardware verification (2080S browser, iPhone Safari) rides the
standing user-managed `clipwebrestart` view — everything since S2 is
unviewed in prod until then; the gate numbers above are the honest
evidence in the meantime.
