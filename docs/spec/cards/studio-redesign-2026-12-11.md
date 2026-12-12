# Card — `studio-redesign-2026-12-11` — Liquid Glass studio: ClipAnything · ReframeAnything · ingestion studio · caption studio

Status: **IN PROGRESS — D1–D6 approved (see §0); S0 SHIPPED (merged to `main`); S1 SHIPPED (merged to `main`); S2 SHIPPED + FF-MERGED to `main` 2026-12-11 (`70bf340..a035d19`); S3 SHIPPED + FF-MERGED to `main`; S3U SHIPPED + FF-MERGED to `main` 2026-12-12 (`2120f2d`); S4a SHIPPED 2026-12-12 (session 4g, branch `studio-redesign-s4a`, loop lane B2 — reframe backend: portrait45 preset + tracking_overlay + envelope wiring + portrait center_crop); S4b SHIPPED 2026-12-12 (session 4h, branch `studio-redesign-s4b`, loop lane B3 — reframe stage UI: aspect selector + crop preview + TrackingBoundary + tier-2 burn proof). S5a SHIPPED 2026-12-12 (session 4i, branch `studio-redesign-s5a`, loop lane B4 — caption preset library: 6 original burn-consumed presets + burned assay refs for all 8). S5b SHIPPED 2026-12-12 (session 5b, branch `studio-redesign-s5b`, loop lane B5 — caption studio stage: preset browser + Font/Effects tabs + all-20-knob carry commit + CaptionOverlay clock fix). S6a PARTIAL 2026-12-12 (session 5c, branch `studio-redesign-s6a`, loop lane B6 — INVESTIGATION SHIPPED: `docs/spec/studio-discovery.md` design doc + decisions D-S6a-1…5 + frozen eval bar; EVAL+BUILD hardware-blocked in unattended sessions — user-supervised GPU session required, see §7 of the doc + BLOCKED.md). NEXT: S6a EVAL+BUILD (user-supervised) → S6b after eval verdict. B7/S6b SKIPPED in the loop queue 2026-12-12 (session 5d) per S6a eval-pending status — un-skip only on an eval verdict; see the §S6b skip record (item 14).**
Planning-only session produced this card with `docs/spec/liquid-glass.md`
(design reference) and `docs/spec/studio-audit-2026-12-11.md` (architecture
audit + backend gap analysis). **No application code was modified.** One lane
per session via `/next-lane studio-redesign-2026-12-11` (append the lane id).

Product reference: the four written experiences below are inspired by Apple's
Liquid Glass design language (as inspiration, not replication) and
OpusClip-style product experiences (written description only — no proprietary
assets, names, or style names are copied; see audit §7.6). The written specs
are the source of truth; the existing React SPA (R0–R5 + ui-polish, on `main`)
is the foundation — working components are reskinned/extended, not rebuilt.

## 0. Decisions required from the user BEFORE lane S0 (gates)

**ALL ANSWERED 2026-12-11 (user, in session): "D1 yes allow glass, D2 approve,
D3 implement local file upload as well, D4 - D6 approve."**

- [x] **D1 — Ban amendment: APPROVED.** Allow `backdrop-filter` on glass
      tokens; whitelist ONE muted sheen gradient utility (`.glass-sheen`,
      ≤8% alpha, single direction); shadows stay hairline-only. Amends
      `scripts/check_ui_bans.py` + the `clipper-ui` SKILL design lines
      (recorded in `liquid-glass.md` §6 addendum + the SKILL, same commit).
- [x] **D2 — Card relationship: APPROVED.** This card is the umbrella; the
      queued `video-editor-2026-12-11` V-lanes feed it (V0 = backend
      prerequisite; V1–V4 = absorbed into S2/S4/S5/S7) instead of running as a
      parallel queue.
- [x] **D3 — File upload: APPROVED — implement local file uploads.** This
      card now carries a dedicated backend lane (**S3U**, below: multipart
      route, size/type limits, storage under the sources dir, security
      review) that must land BEFORE S3 wires the upload affordance. Until
      S3U ships, S3's pill stays URL-only (honest labelling) — the S3 spec
      text's "appears ONLY if D3 approved" now reads: appears once S3U has
      shipped.
- [x] **D4 — 4:5 format preset: APPROVED.** Additive `FormatPreset`
      member (e.g. 1080×1350); spec decision entry per S4a.
- [x] **D5 — ClipAnything LLM budget: APPROVED.** Extra managed-Ollama
      discovery pass per job, advisory only (job never fails on it); still
      gated by S6a's investigate→evaluate sub-steps.
- [x] **D6 — Caption preset identity: APPROVED.** 6–8 ORIGINAL presets
      derived from the existing 20-knob space (S5a), zero proprietary names.

### Lane S3U — Intake file upload backend (added 2026-12-11 per D3)

1. **ID:** S3U
2. **Title:** Local file upload: multipart route + limits + storage + security review
3. **Objective:** Accept a local video file at intake, store it under the
   sources root, and hand it to the SAME `run_ingest` path the URL lane uses
   (M11 discipline — the download lane and the upload lane converge at
   `DownloadedSource`).
4. **User experience:** The S3 intake pill gains a file picker / drag-drop;
   a dropped file becomes a queued job exactly like a URL does.
5. **Implementation scope:** multipart POST route (new lane file — `routes.py`
   GETs stay frozen); size cap + extension/ mimetype allowlist (config knobs,
   defaults proposed in-lane); storage under `cfg.sources.dir` with
   server-derived filenames (downloads-card D1 discipline — never a
   user-supplied name); dedupe/lock rules reused from M11 (per-job ingest
   lock); security review recorded (no exec, no path traversal,
   size/type limits, CSRF via the existing middleware); `python-multipart`
   is ALREADY a dep (M9g) — no new dependency.
6. **Acceptance criteria:** suite green (TestClient upload → job queued →
   ingest artifacts, oversized/wrong-type rejected 422 with actionable text);
   ruff clean; S3 can then light the affordance.
7. **Card dependencies:** none hard; S3's upload affordance waits for this.
   Queue position: before S3 (or S3 ships URL-only first and S3U flips the
   affordance — user may re-prioritise).

## 1. Lane map & dependency graph

```
S0 (tokens/primitives/ban-fix) ─→ S1 (shell + layers) ─→ S2 (studio shell IA + source stage)
                                                          │
              ┌───────────────┬───────────────┬───────────┴────────┐
              S3              S4a → S4b       S5a → S5b            S6a → S6b
        (Exp. C intake   (Exp. B backend (Exp. B UI)  (Exp. D presets (Exp. D UI)   (Exp. A backend (Exp. A UI)
         + gallery)       + 4:5 + overlay                                 + discovery)
              │            data; needs V0)
              └───────────────┴───────────────┴───────────┬────────┘
                                                          S7 (consolidation + export/publish flow)
```

Recommended execution order (queue order = this order unless the user
re-prioritises): **S0 → S1 → S2 → S3 → S4a → S4b → S5a → S5b → S6a → S6b → S7.**
**S3U** (upload backend, added by D3) must ship before S3's upload affordance
lights — S3 itself does not block on it (URL-only pill first).
S5a (preset content) may run any time after S0. S6a (investigation) may run in
parallel-by-queue whenever the user wants the risk retired early.

Inherited discipline for EVERY lane (from AGENTS.override.md + skills):
baseline `pytest -q` + `ruff check .` green before code; branch
`studio-redesign-<lane>`; red-green TDD; pre-landing-review on the diff; gates
again; CDP real-browser check for shipped UI; docs sync (AGENTS.md, milestones.md,
this card, override status, both SKILL.md) before the lane ends; merge = user GO.

---

## Lane S0 — Liquid Glass design decisions, token audit, material primitives

1. **ID:** S0
2. **Title:** Glass design system foundation (tokens, primitives, ban amendment)
3. **Objective:** Turn `docs/spec/liquid-glass.md` into shipped, test-pinned
   design primitives so every later lane styles with tokens, never ad-hoc CSS.
4. **User experience:** Invisible on its own — every subsequent page visibly
   gains material depth instead of flat panels.
5. **Visual specification:** Exactly per `liquid-glass.md` §2–§6: new
   `@theme` glass token family (glass-1/glass-2/edge/sheen/ambient, blur
   radii, fluid radius scale incl. pill) defined for BOTH themes; three-level
   surface examples rendered in a dev-only gallery route or a pinned test
   fixture; standard interaction states (hover/focus/active/selected/disabled/
   busy) codified once.
6. **Existing files:** `src/clipper/web/ui/src/index.css` (tokens),
   `src/clipper/web/ui/src/components/bits.tsx` (extend), `src/clipper/web/ui/
   src/components/*.tsx` (button/input class patterns),
   `scripts/check_ui_bans.py`, `tests/test_ui_polish_2026_12_11.py` (patterns).
7. **Implementation scope:** (a) record the D1 decision entry in
   `clipper-ui/SKILL.md` + `liquid-glass.md`; (b) amend `check_ui_bans.py`
   (whitelist the single sheen declaration; keep every other ban) — pinned in
   BOTH directions (a banned gradient still fails; the sheen passes); (c) add
   glass tokens + `GlassPanel`/`GlassCard`/`GlassTabs`/pill-input primitives +
   state classes; (d) dark-mode re-tune of glass alphas.
8. **API/backend dependencies:** none.
9. **Card dependencies:** none (first lane). D1 gate.
10. **Acceptance criteria:** suite green (new pin file), ruff clean,
    `tsc --noEmit` + `npm run build` clean, ban-guard green incl. new
    two-directional pins, dark+light both render primitives correctly,
    reduced-motion collapses the new transitions, 390px no-overflow.
11. **Testing requirements:** `tests/test_studio_s0_*.py` — ban-guard pins
    (sheen allowed / rainbow gradient still banned / non-hairline shadow still
    banned), token presence in built CSS, dist freshness. CDP check: both
    themes, primitive states visible, zero console errors.
12. **Out of scope:** repainting any existing page (S1+); new npm deps
    (none approved); classic `app.css` (untouched).
13. **Risks/unknowns:** backdrop-filter performance over video (measure in
    S2's CDP pass); Tailwind scanner comment-trap applies to token names
    containing banned words (assemble if needed).

---

## Lane S1 — App shell reskin: three-level hierarchy

1. **ID:** S1
2. **Title:** Environment, sidebar, dock — the Liquid Glass shell
3. **Objective:** Apply the level hierarchy to the standing shell (Level 1
   ambient environment, Level 2 content surfaces, Level 3 floating controls)
   without changing any behaviour.
4. **User experience:** Same app, same routes — now it reads as a layered
   creative environment: deep atmospheric background, glass sidebar and dock
   floating above content, pill-shaped toasts.
5. **Visual specification:** Level 1: near-black ambient page + the two muted
   fixed light washes (no animation). Sidebar: glass-1 surface, blur, fine
   edge; collapse rail unchanged behaviour. ActivityDock + Toaster: glass-2
   floating controls (pill/`r2`), ≤150 ms slide (existing budget). Theme
   toggle + root 125% scale preserved. Admin pages (`#/gpu`, `#/users`) may
   stay flat (liquid-glass §3 rule).
6. **Existing files:** `App.tsx`, `components/Sidebar.tsx`, `ActivityDock.tsx`,
   `Toaster.tsx`, `index.html` (pre-paint bootstrap — keep), S0 primitives.
7. **Implementation scope:** token/class reskin only; no logic changes; no new
   routes; mobile (≤1100px rail, 390px) parity.
8. **API/backend dependencies:** none.
9. **Card dependencies:** S0.
10. **Acceptance criteria:** CDP: dark+light shell renders, sidebar collapse
    persists, dock/toast float correctly, zero console errors, 390px
    no-overflow, no horizontal scrollbar; suite + ruff + ban-guard + tsc/build
    green; existing R1 pins still pass.
11. **Testing requirements:** update/add pins where class names are asserted;
    dist freshness; CDP script extended (shell probes both themes).
12. **Out of scope:** page content reskins (S2–S7); new background imagery
    beyond the two token washes; animated backgrounds (banned by motion +
    GPU discipline).
13. **Risks/unknowns:** glass sidebar over long scrolling lists can hurt
    text contrast — verify with busy content, not empty page.

---

## Lane S2 — Studio shell (unified workspace IA) + shared player extraction

1. **ID:** S2
2. **Title:** `#/job/<id>/studio` workspace shell + stage routing + source stage
3. **Objective:** Create ONE project workspace that hosts the four experiences
   as stages (audit §4 IA): source → discover → candidates → reframe →
   captions → export. Absorbs video-editor V1's shell; extracts a shared
   `VideoPreview` player shell from the existing editor.
4. **User experience:** From a job page, "Open studio" opens a large rounded
   glass workspace with a stage rail; the source stage shows the full source
   video (existing proxy via `/media`) with shot-marker bands and a timeline
   strip; stage tabs switch panels without losing playback state.
5. **Visual specification:** Per liquid-glass §3: Level-2 workspace fills the
   viewport width (respecting the 125% root + 390px containment rules);
   player dominant (video is the hero); stage rail = Level-3 floating glass
   pills; each stage panel is a glass workspace with one primary job.
6. **Existing files:** `App.tsx` (route regex — `/posting` precedence lesson),
   `pages/JobDetailPage.tsx` (entry button), `pages/ClipEditorPage.tsx`
   (player/overlay/trim-track patterns to extract, not duplicate),
   `components/CaptionOverlay.tsx`, `/api/ui/jobs/{id}` envelope,
   `shots.json` readers in `routes.py`.
7. **Implementation scope:** new hash route family `#/job/<id>/studio[/<stage>]`
   (extend the id-gate `_GATED_PREFIXES`); `GET /api/ui/jobs/{id}/studio`
   envelope (source media path + shot markers + clip regions summary — reuse
   the SAME routes.py helpers, R2 discipline); SPA `StudioPage` + stage
   panels as stubs for S3–S6 to fill; shared `VideoPreview` extraction with
   the R3 editor refactored onto it (behaviour-identical).
8. **API/backend dependencies:** new JSON GET only (read-only; no new
   mutations). Full-source timeline window→clip actions belong to V0/S4a.
9. **Card dependencies:** S1. D2 (video-editor V1 absorbed). Coordinates with
   video-editor V0 for the source stage's clip-window interactions.
10. **Acceptance criteria:** studio route opens for a real job with proxy +
    shots; stage switching preserves playback; R3 editor still passes its
    pins after the extraction; CDP: route wiring (the tree-shake lesson —
    CDP or nothing), 390px no-overflow, both themes; suite/ruff/ban/tsc green.
11. **Testing requirements:** envelope pin (shape + same-helper provenance),
    route-order pin (studio vs clip routes), dist freshness; CDP probes.
12. **Out of scope:** the stage CONTENTS (S3–S6); retiring `#/clip/<id>`
    (S7); new transcodes (the existing proxy is the source player).
13. **Risks/unknowns:** extracting the player without regressing R3 pins —
    do the extraction FIRST as its own commit inside this lane.

---

## Lane S3 — Experience C: ingestion + clip generation studio

1. **ID:** S3
2. **Title:** Intake pill, generation progress, generated-clip gallery
3. **Objective:** Reshape the existing jobs-list intake + job-detail clip data
   into the OpusClip-style experience on REAL data only.
4. **User experience:** Top of the jobs page: a wide pill intake bar (Plus
   icon, "Drop a video link…" placeholder, primary "Get clips" button,
   secondary "Auto-edit" = existing quick mode). After a run: a glass gallery
   of generated clips — rounded thumbnails of mixed aspect ratios, score
   badge (real `weighted` from the envelope), platform marks limited to
   platforms that actually have adapters (YouTube, TikTok, Instagram, Manual),
   duration chip bottom-right (real media duration).
5. **Visual specification:** Per the master brief §Experience C, minus the
   fabricated parts: score values are the pipeline's real weighted scores
   (never 97/99 decorations); platform icons only for shipped platforms; the
   "upload a file" affordance appears ONLY if D3 approved (else the pill is
   URL-only and honestly labelled).
6. **Existing files:** `pages/JobsPage.tsx`, `pages/NewJobForm.tsx`
   (restyle, keep the `POST /jobs/new` contract), `pages/JobDetailPage.tsx`
   (clip cards → gallery), `lib/api.ts` (`/api/ui/jobs` thumbs + scores),
   `components/ActivityDock.tsx` (generation progress), S0 primitives.
7. **Implementation scope:** intake pill restyle + quick-mode ("Auto-edit")
   wiring to the existing `mode` knob; gallery layout (responsive grid, mixed
   aspect thumbs, score badge, platform marks, duration); progress presentation
   (stage rail + dock already exist — compose, don't reinvent); error states
   (failed stage → honest inline state with RE-RUN).
8. **API/backend dependencies:** NONE new — every field exists in
   `/api/ui/jobs` + `/api/ui/jobs/{id}` (verify duration ships; if not, add it
   to the existing envelope, not a new endpoint). File upload = separate
   future lane gated on D3 (NOT this lane).
9. **Card dependencies:** S1, S2 (gallery can also live on the detail page
   pre-studio).
10. **Acceptance criteria:** enqueue a URL job from the pill end-to-end in CDP
    (queued → dock progress → job appears); gallery renders real thumbs +
    scores + platform marks; failed-run state shows RE-RUN; 390px grid
    collapses; suite/ruff/ban/tsc green.
11. **Testing requirements:** envelope pin if duration added; pins for the
    platform-mark honesty set (no LinkedIn/FB/X tokens in the bundle —
    scanner-trap aware); CDP end-to-end intake probe.
12. **Out of scope:** file upload (D3); new platforms; fake scores; per-clip
    platform targeting (S7/publishing).
13. **Risks/unknowns:** duration field availability in the light payload;
    thumbnail 404 handling already solved (R1 pattern) — reuse it.

---

## Lane S4a — Reframe backend: 4:5 preset, tracking-overlay data, per-clip format

1. **ID:** S4a
2. **Title:** Reframing backend gaps (spec decision + pure serializer + preset)
3. **Objective:** Ship the honest backend for Experience B without new models:
    (a) `FormatPreset.portrait45` (4:5, e.g. 1080×1350) per D4; (b) a PURE
    `layout` → tracking-overlay JSON serializer (clip-relative track keys →
    normalized overlay boxes per timestamp window) + an editor/studio envelope
    field exposing it; (c) wire per-clip format override through the existing
    apply-half discipline (or defer cleanly to V0 if V0 lands first — D2).
4. **User experience:** (invisible lane) the reframe UI can then show any of
   four aspect ratios, draw the real tracking boundary, and commit a
   per-clip format.
5. **Visual specification:** none (backend lane; the overlay contract is
   `{t, x, y, w, h}` normalized like `FaceDetection` — document in
   `docs/spec/contracts.md`).
6. **Existing files:** `src/clipper/models/__init__.py` (`FormatPreset`),
   `src/clipper/models/vision_artifacts.py` (`RegionTrack.keys`),
   `src/clipper/layouts.py` (crop math), `src/clipper/captions.py` (PlayRes
   per format — C1 rule), `assets/safe_zones.json`, `src/clipper/web/uimutate.py`
   /`uispa.py` (envelope), `src/clipper/rerender.py` (dirty-set).
7. **Implementation scope:** spec decision entries FIRST (m-quickclip/
   contracts.md — FormatPreset is a completed-milestone contract); additive
   enum member (pre-Q4 artifacts unchanged — the additive-default pattern);
   pure serializer with fixture pins (zero-track clips → empty overlay,
   zero-is-valid); envelope field; format-override apply-half only if V0
   hasn't shipped it (check before writing).
8. **API/backend dependencies:** none new beyond the envelope field; render
   verification for 4:5 follows the render-assay rule (burn on a testsrc
   frame, not mock assertions).
9. **Card dependencies:** D4 gate; coordinates with video-editor V0 (D2).
10. **Acceptance criteria:** suite green (serializer pins, preset round-trip,
    render assay evidence), ruff clean; 4:5 renders byte-sane on a fixture;
    overlay serializer pinned against a real `layout.json` fixture; contracts.md
    updated.
11. **Testing requirements:** CPU-only; FixtureGpuAdapter for layout paths;
    zero-is-valid pin; additive-contract pin (old artifacts read back
    unchanged).
12. **Out of scope:** manual keyframe steering (not promised anywhere); new
    detectors/models; real-time tracking (offline pipeline — honesty rule).
13. **Risks/unknowns:** 4:5 crop math edge cases vs the existing rational-cell
    helpers (test the pan law paths); safe-zone entry for 4:5 needs a value
    decision (propose: reuse tiktok margins, record it).

### S4a decisions (2026-12-12 — session 4g, loop lane B2, branch `studio-redesign-s4a`)

Recorded BEFORE code (spec-first rule; contract mirror in
`docs/spec/contracts.md` §S4a).

**D-S4a-1 — `FormatPreset.portrait45` = 4:5, 1080×1350 (D4 landed); the
format vocabulary is now derived from the enum.** Additive enum member
(`portrait45 = "portrait45"`, dims `(1080, 1350)`, rational `(4, 5)`);
the Q4 additive-default pattern is untouched — everything pre-portrait45
still reads back `tiktok`. The hardcoded `("tiktok", "landscape",
"square")` tuples at the validation sites (intake `parse_job_knobs` /
`_ingest_body`, the job-format mirror, the layout form's optional field)
are replaced by the enum-derived vocabulary — one source, no drift — and
`ClipLayoutArtifact.format`'s Literal gains `"portrait45"` (additive;
old artifacts validate unchanged). The per-clip apply-half is V0's
(B1, `POST /api/ui/clips/{id}/format` — already shipped; consumed as-is,
per card scope item (c) "defer cleanly to V0").

**D-S4a-2 — the tracking-overlay contract.** Pure serializer
`clipper.overlay.tracking_overlay(artifact)` maps a
`ClipLayoutArtifact`'s region tracks (SOURCE-pixel `CropKey`s, clip-
relative `t`) to the studio overlay shape:
`{"source_width": int, "source_height": int, "tracks": [{"role": str,
"boxes": [{"t", "x", "y", "w", "h"}]}]}` — boxes normalized 0..1 by
the source dims (the `FaceDetection` convention, no `score`), `t`
clip-relative seconds at native-fps key density, rounded to 4 decimals
(payload discipline for long clips; S4b owns display downsampling per
its risk note). Zero tracks / zero keys → empty lists (zero-is-valid);
non-positive source dims → empty overlay (normalization undefined —
honest, never a ZeroDivisionError). This is a TRANSIENT API view (same
status as `captions.ass_to_events` output) — NOT a persisted artifact.
Exposed on `GET /api/ui/clips/{id}/editor` as `tracking_overlay`
(null when layout.json is absent or unusable — zero-is-valid).

**D-S4a-3 — NO safe-zone entry for portrait45 (deviation from the
lane's proposal, recorded with reason).** The lane proposed "reuse
tiktok margins" — but under C1 (2026-12-10) EVERY non-tiktok format
derives its caption geometry from the frame (lower-third margins from
`fmt.dims`); a `portrait45` bundle in `safe_zones.json` would be dead
data that nothing reads. portrait45 captions ride the C1 derived
geometry; the tiktok bundle is untouched.

**D-S4a-4 — `center_crop` on a PORTRAIT preset CROPS; landscape/square
keep Q4 fit+pad byte-identically.** Q4's "no portrait crop — fit the
WHOLE source" rule was written for landscape/square (its own comment
says so); letterboxing a portrait reframe preset defeats the reframe
stage's purpose (S4b shows a "cropped preview"; OpusClip-clone product
shape). So `center_crop` + portrait (rational w < h) renders a static
crop of the clip's EXACT window (first `crop_path` key — the M6e
layout stage guarantees it fits; empty `crop_path` → clean `MediaError`
naming the producer, the `_face_track_first_key` discipline). tiktok
keeps `_CENTER_CROP_VF` byte-identical; landscape/square keep the
fit+pad branch byte-identical; face_track/face_follow already crop via
`crop_path` — untouched.

**Envelope wiring (per video-editor D-V0-3).** Studio-envelope regions
carry `format` (D-V0-3 assigned it here); the editor envelope's clip
dict gains `format` and the envelope gains `tracking_overlay`.

---

## Lane S4b — Experience B: ReframeAnything stage UI

1. **ID:** S4b
2. **Title:** Original↔reframed side-by-side reframe stage
3. **Objective:** The reframe stage inside the studio: two previews, an aspect
   selector, a real tracking overlay, and honest offline-processing copy.
4. **User experience:** Studio stage "Reframe": LEFT = landscape source video
   with a green rectangular boundary following the tracked subject (real
   `layout.json` track data, synced to playback via rAF — same discipline as
   `CaptionOverlay`); CENTER = row of small circular step indicators linking
   the two frames; RIGHT = larger cropped preview at the chosen aspect with
   the ratio label ("9:16", "1:1", "16:9", "4:5"). Selecting a ratio or
   re-running layout updates the previews; manual target adjustment ships as
   the EXISTING layout-override knobs (forced layout / face-follow toggle),
   honestly labelled — not keyframe scrubbing.
5. **Visual specification:** two glass panels in a Level-2 workspace; the
   crop preview shows the CSS crop-frame approximation for INSTANT feedback
   (labelled "preview"), and the committed proof is a real tier-2 burn via the
   existing preview-frame endpoint (explicit button, never per-keystroke —
   standing render-cost rule). Tracking boundary = 2px green rect with
   label, never covering more than the subject box.
6. **Existing files:** S2 studio shell + `VideoPreview`, `CaptionOverlay`
   (rAF-sync pattern to mirror), `TrackingOverlay` primitive (S0 inventory),
   `/api/ui/clips/{id}/editor` envelope (+S4a overlay field), layout mutation
   mirrors (R2), preview-frame mirror (R5).
7. **Implementation scope:** `ReframeStage` panel; overlay component driven by
   the S4a JSON; aspect selector bound to the per-clip format control;
   re-layout action (existing rerender `--relayout` mirror) with Activity
   progress; copy block stating the truth: "tracking is computed offline per
   clip — this preview shows the current crop track".
8. **API/backend dependencies:** S4a (overlay data + 4:5 + per-clip format);
   existing rerender/preview mirrors.
9. **Card dependencies:** S2, S4a.
10. **Acceptance criteria:** CDP: overlay renders on a clip with real tracks
    (seeded fixture), aspect switch swaps crop preview + label instantly,
    preview-frame burn shows the committed crop, re-layout action enqueues via
    the dock, zero console errors, 390px stacking works; suite/ruff/ban/tsc green.
11. **Testing requirements:** pins for the overlay envelope consumption +
    aspect-label mapping; CDP probe on seeded `layout.json`.
12. **Out of scope:** real-time tracking claims; manual keyframe editing
    (stretch, not promised); multi-clip batch crop; subject re-IDENTIFICATION
    (pick-a-different-person UI — the detector owns subject choice today).
13. **Risks/unknowns:** overlay perf on long clips (keys at native fps —
    downsample for display, pin the rule); clipped/interpolated keys outside
    the clip window must clamp.

---

## Lane S5a — Caption preset library (Clipper's own visual identity)

1. **ID:** S5a
2. **Title:** Original caption preset set + burn assays
3. **Objective:** Replace the two-token preset library (default, compact) with
   6–8 ORIGINAL presets derived from the existing 20-knob space — Clipper's
   own identity, zero proprietary names.
4. **User experience:** (content lane) the caption studio then offers a real
   preset browser with visually distinct, named styles.
5. **Visual specification:** per preset: a `StylePreset` JSON (caption +
   layout overrides — the existing contract) + a BURNED reference frame
   (render assay rule: burn the ASS on the standard testsrc frame with real
   ffmpeg+libass, eyeball/measure, commit the reference under
   `assets/styles/refs/` for the UI's miniature previews — or a CSS
   approximation pinned to the assay). Proposed families (names are proposals,
   D6): Bold Karaoke (big caps, word-highlight), Clean Lower (lower-third
   subtitle, C1 geometry), Pod Stack (two-line stable), Hook First (oversized
   opening line), Minimal Mono, Broadcast (bordered box), Sport Pop (accent
   bar), Quiet (small, high-legibility). Each distinct at thumbnail scale.
6. **Existing files:** `assets/styles/{default,compact}.json`,
   `src/clipper/models/m9_models.py` (`StylePreset`),
   `src/clipper/captions.py` (knob→ASS mapping), `scripts/install_fonts.sh`
   (13 families available), `assets/fonts/inventory.json`.
7. **Implementation scope:** JSON presets + inventory loading (existing
   `load_styles` picks them up — verify no code change needed) + assay script
   output + references. No render-pipeline changes.
8. **API/backend dependencies:** none (the `/api/styles`-family envelopes
   already enumerate styles — verify the SPA envelope exposes them; if not,
   add to the existing editor envelope, R3 discipline).
9. **Card dependencies:** S0 (for later UI); D6 gate; can run after S0
   independently of S1–S4.
10. **Acceptance criteria:** every preset loads via the existing loader; each
    has an assay frame committed; suite green; existing default/compact
    behaviour byte-identical (additive only).
11. **Testing requirements:** loader pin (all presets validate against
    `StylePreset`), zero-is-valid on junk files, assay evidence pasted in the
    lane entry.
12. **Out of scope:** new fonts (13 installed is enough), new knobs, preset
    EFFECTS beyond the existing knob space (effects = knob combinations here;
    anything outside the 20 knobs is a pipeline change → separate card).
13. **Risks/unknowns:** visual distinctness at 8pt thumbnail scale — verify
    in the CDP pass of S5b, adjust knobs, not names.

### S5a lane status — **SHIPPED** (session 4i, 2026-12-12, branch `studio-redesign-s5a`, loop lane B4, standing merge GO)

Spec-first decisions recorded BEFORE code (standing rule 4):

- **D-S5a-1 — presets set ONLY burn-consumed knobs (audit finding, this session).
  The M7a burn engine (`captions.words_to_ass`, UNCHANGED) consumes exactly:
  `font`, `size`, `margin_v`, side margins (used when `margin_l == margin_r`;
  else `safe_right`), `max_words`, `max_line_chars`, `max_lines` — plus
  `enabled`/`burn_in` on the RERENDER path (event dropping). The ASS style
  line HARD-CODES the engine constants: bold=1, outline=4, shadow=0, karaoke
  always on, PrimaryColour = sung white `&HFFFFFF&`, SecondaryColour = unsung
  yellow `&H00FFFF&` (`overrides.py` M9b-J3 mirrors these as
  `CFG_BOLD/CFG_OUTLINE/CFG_SHADOW/CFG_KARAOKE`). Therefore `primary`,
  `highlight`, `outline`, `shadow`, `bold`, `karaoke`, `safe_top` RESOLVE
  (4-layer stack + provenance + CSS preview) but do NOT reach the burn. New
  presets therefore set only the consumed identity knobs; the unconsumed ones
  stay UNSET (inherit) and a fence pin keeps future presets from implying an
  effect the burn ignores. Making the engine consume the resolved values is
  a PIPELINE change — out of S5a scope (card §7: "No render-pipeline
  changes") → candidate for its own future card (S5b's Effects-tab honesty
  note depends on it).
- **D-S5a-2 — caption identity ONLY: no `layout` section in new presets.**
  `StylePreset.layout` is optional; applying a caption-identity preset must
  not silently move face-tracking knobs. default/compact keep theirs
  (untouched, byte-identical).
- **D-S5a-3 — proposed-family adaptations (names were proposals; D6).**
  *Broadcast* = wide single-line ticker, NOT a bordered box (border_style is
  engine-fixed; a box is the pipeline change from D-S5a-1). *Minimal Mono*
  dropped — no monospace family among the 13 installed fonts (new fonts are
  out of scope). *Hook First* = knob approximation (oversized single line,
  high placement) — the auto hook overlay is GONE per M7i-1, so it is
  typography, not a title card. *Sport Pop* accent-bar dropped (colors are
  unconsumed per D-S5a-1). FINAL SET (6 — within the D6 6–8 band):
  `boldkar` Bold Karaoke · `cleanlower` Clean Lower · `podstack` Pod Stack ·
  `hookfirst` Hook First · `broadcast` Broadcast · `quiet` Quiet.
- **D-S5a-4 — DISCOVERY: the FIRST-render path ignores the style/override
  stack (pre-existing; recorded, not fixed).** `stages/render.py` burns
  `words_to_ass(words, plan, cfg)` on the RAW cfg — `plan.style_id`,
  `caption_overrides` and `job_overrides` are applied ONLY on the rerender
  path (`rerender._ass_text` shadow-cfg). Mostly benign (styling happens
  after QC → rerender), but a style_id set BEFORE a first render would not
  show in that first render. Fix = pipeline change → own future card; S5a
  must not touch the render pipeline.
- **D-S5a-5 — portrait-first identity (C1 note).** For non-tiktok formats
  the C1 geometry derives size/margins from the frame (only font and partly
  char/word counts survive) — presets assert their identity on 9:16 (the
  product's primary format); on landscape/square the font is the only
  differentiator. No change made; recorded so S5b copy stays honest.
- **Assay design (render assay rule, M7g/M7h pattern):** `scripts/style_assay.py`
  resolves each preset over the real config + real safe-zone bundles
  (`overrides.resolve_caption`), builds the ASS through the SAME shadow-cfg
  mapping as `rerender._ass_text`, burns with real ffmpeg+libass using the
  SAME filter as `compose_final` (`ass=<path>:fontsdir=assets/fonts`) over a
  solid dark-grey 1080×1920 lavfi source with a deterministic synthetic word
  track, and commits one frame per preset under `assets/styles/refs/`
  (plus the `.ass` for provenance) — refs cover ALL library presets
  (default/compact included). CPU-only; no GPU.

**Ship evidence (2026-12-12):** 6 new presets (`boldkar`/`cleanlower`/
`podstack`/`hookfirst`/`broadcast`/`quiet`) load through the EXISTING
`load_styles` with ZERO code change; default/compact byte-identical (frozen
sha256 pins). 22 pins red-first
(`tests/test_studio_s5a_2026_12_12.py`); suite **1861 passed / 1 skipped**,
ruff + ban-guard clean (no frontend change — no tsc/build needed). TWO
existing library-completeness pins RE-AIMED (recorded deviation): the m9a
(`test_shipped_style_presets_are_valid_and_stable`) + m9c
(`test_load_styles_parses_repo_assets_keyed_by_id`) pins asserted the
library equals `{default, compact}` — a two-token-era completeness pin; both
are now SUPERSET floors (their per-preset validation loops still bind every
shipped file).

**Burn assay measurements** (`style_assay.py`, t=0.75 s — inside the first
event so the karaoke cursor shows BOTH engine colors; every ref measured
non-zero sung-white AND unsung-yellow pixels; text band = ink bbox):

| preset | band y | band h | x-span | white/yellow px |
|---|---|---|---|---|
| boldkar | 1420–1471 | 51 | 430–649 | 1.48 |
| broadcast | 1704–1748 | 44 | 351–729 | 0.44 |
| cleanlower | 1650–1740 | 90 | 366–713 | 0.24 |
| compact | 1569–1601 | 32 | 433–645 | 1.48 |
| default | 1399–1444 | 45 | 257–821 | 0.46 |
| hookfirst | 931–1008 | 77 | 370–709 | 7.16 |
| podstack | 1489–1521 | 32 | 476–602 | 7.84 |
| quiet | 1777–1801 | 24 | 402–676 | 0.47 |

Distinctness at a glance: band height 24 px (quiet) → 90 px (cleanlower
two-line stack); hookfirst is the only high-placed band (y≈931–1008) and the
heaviest glyph mass; podstack/boldkar are narrow stacks; broadcast/quiet are
wide low single lines. The card's thumbnail-scale risk item stays with S5b's
CDP pass (knobs, not names).

**S5b handoff facts:** (1) the editor envelope ALREADY ships `styles`
(`{id, label}` list — card item 8 verified, pinned at source level; the live
`GET /api/styles` path is pinned at runtime); (2) miniature previews can use
`assets/styles/refs/<id>.png` or a CSS approximation pinned to the assay;
(3) **Effects-tab honesty (from D-S5a-1):** the color/bold/outline/shadow/
karaoke knobs RESOLVE but do NOT reach the burn (engine-fixed style line) —
S5b's Effects tab must label them as preview-only until the engine-consumption
card lands, or the library fence (D-S5a-1 pin) keeps presets clean; (4)
`margin_v` is capped at 900 and alignment is bottom-center (engine-fixed), so
"high placement" (hookfirst) reaches the upper-middle third — true TOP
placement would be a pipeline change (same future card).

**Discovery D-S5a-4 stays OPEN as a future card:** the first-render path
ignores the style/override stack (only rerender applies it) — recorded above,
not fixed here (card §7 forbids render-pipeline changes in S5a).

---

## Lane S5b — Experience D: caption styling studio stage

1. **ID:** S5b
2. **Title:** Caption studio: preview-left, Presets/Font/Effects panel-right
3. **Objective:** The caption stage in the studio: large video preview with
   live caption overlay on the LEFT; tall glass panel with Presets / Font /
   Effects tabs on the RIGHT; instant in-player preview, explicit commit.
4. **User experience:** Select a preset → captions restyle instantly in the
   player (uncommitted-preview badge, R3 pattern); Font tab lists the 13
   installed families + size/margins; Effects tab exposes the remaining knob
   groups (colors, karaoke, stroke, position); "Apply" commits via the
   caption mirror CARRYING ALL 20 KNOBS (standing rule); "Render" uses the
   existing rerender action. Batch styling stays on the job page (R5 panel).
5. **Visual specification:** preset cards = miniature typography example
   (S5a reference/CSS approximation) + name + clear selected state, scrollable
   column; panel is Level-3 glass, tabs are `GlassTabs`; preview keeps the
   player-dominant hierarchy; honest labels ("preview — not rendered until
   you apply/render").
6. **Existing files:** `pages/ClipEditorPage.tsx` (font picker + overlay
   wiring to lift), `components/CaptionOverlay.tsx`, caption mirror +
   `CaptionOverrides` types in `lib/api.ts`, S5a presets, S2 studio shell.
7. **Implementation scope:** `CaptionsStage` panel; preset browser bound to
   the style inventory; Font/Effects tabs over the existing knob set (grouped,
   prefilled from `caption_overrides` — the merge rule); commit/apply wiring
   reusing the mirror; state = local draft + explicit commit (no autosave).
8. **API/backend dependencies:** S5a; existing caption/style mirrors only.
9. **Card dependencies:** S2, S5a.
10. **Acceptance criteria:** CDP end-to-end on a seeded clip: preset select →
    preview badge → apply → toast → reload keeps state; font change previews
    then commits; effects knobs round-trip; the "partial body wipes the layer"
    trap is pinned (commit carries all knobs); 390px stacking; suite/ruff/ban/
    tsc green.
11. **Testing requirements:** pins for the knob-carry commit (R3 pattern
    extended to the studio route), preset inventory consumption, dist
    freshness; CDP probe.
12. **Out of scope:** caption TRANSITIONS (don't exist — M7 renders hard
    cuts; honesty rule); per-word manual timing edits; new effect types
    beyond the knob space; retiring the R3 editor (S7).
13. **Risks/unknowns:** preset preview fidelity before burn (CSS approximation
    must be labelled honestly); large knob surface in one panel — group,
    don't scroll-spam.

### S5b lane status — SHIPPED 2026-12-12 (session 5b, branch `studio-redesign-s5b`, loop lane B5)

Spec-first decisions recorded BEFORE code (standing rule 4):

- **D-S5b-1 — preview host = the stage-local clip player.** The captions
  stage mounts its OWN `VideoPreview` over the clip's `final.mp4` with the
  `CaptionOverlay` inside it (the ReframeStage precedent — a stage-local
  second player is established); the WORKSPACE player is untouched (S2
  invariant). Unrendered clip → honest placeholder ("captions preview
  after the first render"); the knobs stay editable and committable
  regardless. The card's preview-left / panel-right layout lives INSIDE
  the stage panel (the workspace player stays above, full width).
- **D-S5b-2 — preset knobs ride the EXISTING editor envelope** (additive
  `caption` key per `styles` entry — S5a §8 sanctioned exactly this:
  "add to the existing editor envelope, R3 discipline"). NO new endpoint
  (card §8: existing caption/style mirrors only). Preset selection
  EXPANDS into the clip's caption-knob draft; Apply commits via the
  caption mirror CARRYING ALL 20 KNOBS (card §4 standing rule). This
  lane does NOT touch `style_id` (the style picker stays on the job
  page's batch/layout forms). Preset semantics: the preset's knobs load
  as the draft; keys the preset does not set keep the clip's CURRENT
  values on commit (the carry rule — never wipes knobs the user did not
  ask to change; every shipped preset sets the full identity knobs).
- **D-S5b-3 — Effects-tab honesty (per D-S5a-1).** The knobs that
  RESOLVE but never reach the burn (`primary`, `highlight`, `bold`,
  `outline`, `shadow`, `karaoke`, `safe_top`) are labelled
  "preview-only — does not reach the burn yet" in the Effects tab until
  the engine-consumption card lands (D-S5a-1's future card). Colors are
  edited as hex pickers, converted to the ASS `&HBBGGRR&` form on
  commit (pure helpers, pinned).
  **AMENDED mid-lane (review finding, same session):** the authoritative
  consumed set is the S5a-fenced `BURN_CONSUMED_CAPTION_KEYS` (font,
  size, margin_v, margin_l, margin_r, max_words, max_line_chars,
  max_lines) — so `safe_top` and `safe_zone_platform` are ALSO
  unconsumed and carry preview-only labels. BUT `safe_right` is NOT
  blanket preview-only: the engine consumes it CONDITIONALLY as the
  side-margin fallback when `margin_l != margin_r` (rerender.py M9e-J1
  / captions.py) — the Effects tab gives it its own exact note
  ("burns only as the side-margin fallback when left ≠ right"), pinned.
  The Effects tab therefore groups **margins** (consumed) apart from a
  **safe zone** group (per-knob notes), and the `output` group
  (enabled/burn_in/hook_enabled) stays unlabelled — those gate the
  rerender pipeline (m9-11), they are consumed.
- **D-S5b-4 — preset miniatures are CSS approximations.** The assay refs
  (`assets/styles/refs/<id>.png`) and the font TTFs are NOT served over
  HTTP (`/media` is data-dir-only; `/static` is the package static dir),
  so miniatures render the preset's font family + relative size as CSS
  with system-font fallback (the R3 font-preview precedent) and are
  labelled as approximations; the refs stay the assay provenance S5a
  pinned. The card's thumbnail-scale risk item is judged in this
  lane's CDP pass (knobs, not names).
- **Carry-helper extraction (one copy).** R3's `CAPTION_KEYS` /
  `captionBody` move from `ClipEditorPage.tsx` to `lib/captions.ts`,
  shared by the editor and the studio stage; a pin cross-checks the key
  list against `mutations.py`'s parse sets (drift fence).

**Mid-lane DISCOVERY (found while planning, fixed in this lane):**
`CaptionOverlay`'s rAF clock queries the `<video>` inside its OWN
subtree (`boxRef.current?.querySelector("video")`) — but the video is a
SIBLING inside the `VideoPreview` host box, so the query never resolves
and the overlay clock NEVER ADVANCES (latent R3 bug: events with
start > 0 never appeared; same bug class S4b's CDP caught for
`TrackingBoundary`, which was fixed there via `parentElement` —
`CaptionOverlay` was missed). S5b's in-player preview depends on this
component, so the fix rides this lane: same `parentElement` discipline
as `TrackingBoundary`, source-pinned.

**SHIPPED (session 5b, commits `74eb8a6` spec-first → `2614b82` feat →
`63b6653` + `05e073d` review fixups, off `main` @ `07dfbe5`):**

- **Shipped:** `components/CaptionsStage.tsx` (preview-left stage-local
  `VideoPreview` + `CaptionOverlay` per D-S5b-1; glass panel-right with
  Presets/Font/Effects `GlassTabs`; scrollable preset column with
  CSS-approximation miniatures + selected state per D-S5b-4; Font tab
  over the LIVE font inventory; Effects tab declaratively grouped —
  colors / karaoke & weight / stroke & depth / margins / safe zone /
  text chunking / output; apply → the EXISTING caption mirror carrying
  ALL 20 knobs via the shared `captionBody`; reset-draft; re-render +
  explicit tier-2 burn proof over the existing mirrors; no autosave);
  `lib/captions.ts` (ONE carry copy, drift-fenced); additive
  `styles[].caption` in the editor envelope (`uimutate.py`, exclude_none);
  `api.ts` types; `StudioPage` wiring (captions stub removed);
  `CaptionOverlay` clock fix; dist rebuilt.
- **Review amendment (living-doc):** the authoritative burn-consumed
  set is the S5a-fenced 8-knob `BURN_CONSUMED_CAPTION_KEYS` —
  `safe_top` + `safe_zone_platform` joined the preview-only labels
  (D-S5b-3 AMENDED above); `safe_right` got its own EXACT note — it IS
  consumed, conditionally, as the side-margin fallback when
  `margin_l != margin_r` (rerender.py M9e-J1; pinned); margins grouped
  apart from the safe zone; the `output` group stays unlabelled — those
  gate the rerender pipeline (m9-11), they ARE consumed.
- **Evidence:** 14 pins red-first (`tests/test_studio_s5b_2026_12_12.py`:
  envelope caption field vs the real fixture dumps, clock-fix host pin,
  shared-carry + 20-key drift fence vs `mutations.py`, color-helper BGR
  swap fence, stage contract, all-20 controls, honesty labels, wiring,
  dist freshness, ban-guard on the real dist); baseline 1866/1 green →
  suite **1880 passed / 1 skipped**; ruff + ban-guard + tsc + build
  clean; **CDP 20/20** on a seeded throwaway server (:8497, real ffmpeg
  media, rendered clip01 + unrendered clip02): preset draft → overlay
  badge → apply → server layer verified (`size=99`), hookfirst commit
  (`max_words=2 size=140`), burn-proof frame off the seeded mezzanine,
  re-render task ack, clip02 placeholder + no overlay (zero-is-valid),
  workspace-player node survival across stage switches (S2 invariant),
  390px sw≤cw, console clean. The first CDP run's only failure was a
  seed gap (missing `thumbnail.jpg`), not an app defect.
- **Pre-landing review:** Standards 0 hard / 3 judgements (comment cited
  the wrong decision ID — fixed in `63b6653`; the color swatch renders
  inherit as white — mitigated by the raw-value text input beside it;
  the stage file is ~700 lines — consistent with ReframeStage /
  ClipEditorPage, grouped config mitigates). Spec: §4/§5/§10/§11 all
  met; justified deviation — the Font tab lists the live `env.fonts`
  inventory instead of the card's "13 families" (the count drifted;
  zero hardcoding); no creep (batch styling stayed on the job page, R3
  editor untouched but for the carry extraction, no invented
  transitions).
- **Viewing in prod** needs merge + `clipwebrestart` (user-managed).

### S6a lane status — INVESTIGATION SHIPPED, EVAL+BUILD user-gated (2026-12-12, session 5c, branch `studio-redesign-s6a`, loop lane B6)

- **Shipped:** the INVESTIGATION sub-step, as a design doc:
  **`docs/spec/studio-discovery.md`** — gap statement, options (A re-rank
  the existing M4 candidate corpus = RECOMMENDED; B fresh-window generation
  = rejected w/ reasons; C client-side filter = forbidden by the master
  brief), decisions **D-S6a-1…5** (corpus; advisory degrade-to-absent
  stage; one latest-pass `discovery.json` per job; additive studio-envelope
  `discovery` field, no new endpoint family; frozen eval bar), contract
  draft (`DiscoveryEntry`/`DiscoveryArtifact`, `DISCOVERY_SYSTEM` prompt
  plan reusing `build_context`/`pack_batches`/the M5b retry-degrade shape),
  latency/cost estimate (labelled ESTIMATE — the eval must measure), the
  4-prompt eval protocol with the GO/NO-GO bar (G1–G5), and the hardware
  evidence for why EVAL could not run here.
- **EVAL+BUILD blocked (honest gate, not a failure):** the eval needs real
  gemma4:12b inference; every GPU is held by the strata server (which serves
  the loop session's own inference — loop hard rule: never disturb it) and
  the runtime's own `MIN_FREE_VRAM_MIB=12000` guard fails on all three GPUs
  (GPU1 free ≈ 0.8 GB, GPU2 free ≈ 10 GB at lane time). The card + the
  hardware rules anticipated this ("may need a user-supervised session").
  Recorded in BLOCKED.md with the exact conditions + the pointer to the
  doc's §6 protocol. NO code written (build is gated on eval GO per D-S6a-5).
- **Stale-checkbox repair:** the lane checklist below still showed
  `[ ] S5b` after S5b shipped — flipped with a pointer (living-doc rule).
- **NEXT:** a user-supervised session runs the §6 eval (strata stopped,
  agent stopped, GPU1 free ≥ 12 GB), pastes results into §8 of the doc, and
  flips D-S6a-5; GO → BUILD sub-step (own branch); NO-GO → record verdict,
  S6b skipped, studio ships the honest unavailable state.

---

## Lane S6a — ClipAnything backend: prompt-conditioned discovery (investigate first)

1. **ID:** S6a
2. **Title:** Prompt-conditioned discovery pass (design + evaluation + build)
3. **Objective:** Retire the biggest honest gap: give the pipeline a real
   prompt-conditioned discovery capability, evaluated before it is promised.
   NOT a client-side filter over hardcoded clips (master-brief prohibition).
4. **User experience:** (backend lane) the studio's Discover stage can then
   answer "Moment most likely to go viral on social media" with candidates
   genuinely ranked for THAT prompt.
5. **Visual specification:** none (backend lane). Contract: new
   `discovery.json` artifact (`schema_version=1`, zero-is-valid): prompt +
   per-candidate relevance (0–10) + one-line reason + optional suggested
   window refinement; stored in the job dir; JSON envelope for the SPA.
6. **Existing files:** `src/clipper/prompts.py` (canonical prompt pattern —
   a NEW discovery prompt; `SCORING_SYSTEM` untouched), `adapters/llm.py` +
   `llm_runtime.py` (managed Ollama client), `stages/score.py` (batch pattern
   to mirror), `candidates.py` (candidate windows = the discovery corpus),
   `worker_plan.py` (stage placement decision), `MockLLM` test pattern.
7. **Implementation scope — THREE sub-steps, red-green:** (1) INVESTIGATION:
   design doc entry (`docs/spec/studio-discovery.md` or a section of m5.md as
   a new decision) — propose re-ranking the EXISTING candidate set (cheap,
   fast, honest) vs generating fresh windows; latency/cost estimate on
   gemma4:12b; (2) EVALUATION: scored runs against the TED fixture with 3–5
   distinct prompts via the managed runtime (needs GPU0-free + agent-stopped
   conditions per hardware rules — may need a user-supervised session);
   (3) BUILD: discovery stage + artifact + MockLLM tests + JSON mirror — ONLY
   if (2) passes the bar agreed in (1). Placement: an optional stage that
   runs AFTER candidates and does NOT alter selection/scoring (advisory
   ranking), keeping M5 contracts untouched.
8. **API/backend dependencies:** managed Ollama only (existing client); NO
   new deps; NO changes to scoring/selection contracts.
9. **Card dependencies:** D5 gate; S2 (envelope shape informs the contract);
   hardware conditions for the real-model evaluation (user session).
10. **Acceptance criteria:** design decision recorded; evaluation evidence
    pasted (prompt → ranked candidates, plausible ordering); if built: suite
    green with MockLLM pins, ruff clean, job never fails on discovery
    (advisory — failure degrades to "no discovery", mirrors the metadata
    fallback philosophy); envelope pin.
11. **Testing requirements:** CPU-only (MockLLM); artifact validation pins;
    failure-degradation pin; zero-is-valid.
12. **Out of scope:** multimodal (video-frame) prompting — transcript+
    metadata only; real-time discovery during processing; user prompt
    history/persistence beyond the job dir.
13. **Risks/unknowns:** gemma4:12b prompt-following quality on ranking tasks
    is UNKNOWN (this is why the eval sub-step gates the build); if quality is
    poor → the lane STOPS at the design doc and the studio ships the
    stage with an honest "discovery unavailable for this prompt" state.

---

## Lane S6b — Experience A: ClipAnything workspace UI

1. **ID:** S6b
2. **Title:** Prompt discovery stage: prompt input, chips, filmstrip, preview
3. **Objective:** The Discover stage in the studio, on real discovery data.
4. **User experience:** Left: "Prompt" heading, wide rounded input
   (placeholder example: "Moment most likely to go viral on social media"),
   suggestion chips (editable set: e.g. "Surprise", "Airplane", "Shower" —
   chips are UX sugar over the prompt text, nothing more), a small candidate
   video preview, and a horizontal filmstrip of candidate moments; selecting
   a thumbnail updates the large right-side vertical preview (rounded,
   dominant). "Continue with this candidate" hands off to the reframe/caption
   stages (force-select path = existing make-clip).
5. **Visual specification:** two-area glass workspace per the master brief;
   selected filmstrip item outlined with the accent highlight; previews use
   the existing proxy media with `#currentTime` seeking (segment preview via
   timeupdate clamping — no server-side segment transcodes); scores/reasons
   from the S6a envelope shown honestly; if S6a wasn't built/evaluated, the
   stage renders the honest unavailable state (audit §6 row) — never a fake.
6. **Existing files:** S2 studio shell, `VideoPreview`, filmstrip pattern
   from `ClipThumbs`, S6a envelope, force-select mirror (R2).
7. **Implementation scope:** `DiscoverStage` panel; prompt state + chips;
   discovery trigger button (enqueues the discovery pass as a durable task —
   queue.py discipline, Activity dock progress); filmstrip + preview sync;
   hand-off to make-clip.
8. **API/backend dependencies:** S6a (stage + envelope + task lane); the
   discovery enqueue rides `web/queue.py` (kind-deduped) or RunQueue — decide
   in-lane per queue.py's "one supervisor" rule.
9. **Card dependencies:** S2; S6a (hard — no fake UI without it).
10. **Acceptance criteria:** CDP: type prompt → run → progress in dock →
    filmstrip populates → select updates preview → make-clip creates a clip
    end-to-end; unavailable state renders when discovery is absent/failed;
    390px stacking; suite/ruff/ban/tsc green.
11. **Testing requirements:** envelope consumption pins; task-lane pin
    (dedupe/cancel); CDP probe.
12. **Out of scope:** prompt templates marketplace; multi-prompt comparison;
    frame-level (multimodal) previews; automatic clip creation from the
    prompt (selection stays explicit).
13. **Risks/unknowns:** long discovery latency UX (dock progress + honest
    copy); chip suggestions must not imply content knowledge they lack.
14. **Skip record (2026-12-12, session 5d, loop lane B7, docs-only):** this lane
    was SKIPPED in the loop queue — S6a is EVAL-PENDING (user-supervised GPU
    session required; handoff in BLOCKED.md + `docs/spec/studio-discovery.md`
    §6–§8) and the lane's own dependency #9 is hard ("no fake UI without it").
    Un-skip condition: an S6a eval verdict exists — GO → S6a BUILD lands first,
    then this lane runs as written; NO-GO → the lane is permanently skipped and
    the studio Discover stage keeps the honest unavailable state (audit §6 row).

---

## Lane S7 — Consolidation: export/publish flow + editor retirement

1. **ID:** S7
2. **Title:** Studio export stage + retirement of superseded surfaces
3. **Objective:** Close the unified workflow (master brief Phase 4): final
   preview → export → publish, then retire superseded surfaces AFTER user
   validation (the Jinja-deprecation precedent).
4. **User experience:** Studio "Export" stage: final rendered video front and
   center; download button (existing `?download=1` lane); "Post…" deep-links
   to the existing posting sheet (eligibility, dry-run default, typed LIVE);
   platform list shows ONLY shipped platforms with honest live-proof status.
   After user sign-off: `#/clip/<id>` redirects into the studio (or retires),
   and the Jinja-deprecation lane (already queued) can proceed.
5. **Visual specification:** minimal chrome — the video is the export; Level-3
   floating action bar (Download / Post / Re-render); success states via
   existing toasts.
6. **Existing files:** `ClipPostingPage.tsx`, posting mirrors (R4), export
   paths (`qc_actions` export + downloads card D1), S2–S6 panels, `App.tsx`.
7. **Implementation scope:** `ExportStage` panel; retirement changes gated on
   explicit user validation in this lane's Status section; docs sync.
8. **API/backend dependencies:** none new.
9. **Card dependencies:** S2–S6 (all stages shipped + user validated).
10. **Acceptance criteria:** full workflow demo in CDP (import → discover →
    reframe → captions → export → post-sheet) on a seeded job; retirement
    redirects pinned; suite/ruff/ban/tsc green; docs sync complete.
11. **Testing requirements:** route-redirect pins; CDP full-workflow probe.
12. **Out of scope:** new platforms (LinkedIn/FB/X = future cards); auto-post
    scheduling beyond the existing `scheduled` state; video-editor card's
    stretch items.
13. **Risks/unknowns:** retirement timing is a USER decision — this lane must
    not delete anything without an explicit GO recorded in its Status.

### S7 lane decisions (recorded 2026-12-12, session 5e, loop lane B8 — BEFORE code)

- **D-S7-1 — one envelope, zero new endpoints (the S2/S3 discipline).** The
  export stage needs per-clip render truth the studio envelope does not carry
  yet; the fields are ADDED to the existing region rows (same values
  `_clip_row_json` computes — `video_url`/`thumbnail_url`/`duration_s` from
  the rail's render row, `platforms` = `posts.POST_PLATFORMS`), never a new
  route family. Additive/optional on the TS side so a stale server degrades
  to no chip, never a blank.
- **D-S7-2 — the action bar rides EXISTING mirrors only.** Download = the D1
  `?download=1` route (server-derived filename); Post… = deep-link to the R4
  posting sheet (`#/clip/<id>/posting` — eligibility, dry-run default, typed
  LIVE all stay there, m10-7 untouched); Re-render = the existing `/rerender`
  mirror (Q6 durable task); approve/reject = the existing QC mirrors (the V4
  QC-action absorption — the full R2 edit forms stay on the job page; the
  editor link is labelled, retirement is a later user-GO lane).
- **D-S7-3 — platform live-proof status is static ops truth, pinned.** The
  status of each shipped platform (YouTube = LIVE-PROVEN, two real uploads to
  the SnipSync channel 2026-12-10 per m10/Y2; tiktok/instagram = adapter
  shipped, proof PENDING user credentials; manual = local export) is not
  runtime data — it lives in the component as a keyed map and is fence-pinned
  (only the shipped vocabulary; no future-platform names; tiktok/instagram
  may never claim live). A future lane that wires real proof state back into
  the posting sheet owns flipping these labels.
- **Acceptance amendment (living-doc):** the card's CDP workflow line names
  "import → discover → reframe → …" — the Discover stage is an honest
  unavailable state until the S6a verdict (B7 skip record); the seeded
  workflow demo therefore walks source → reframe → captions → export →
  posting sheet. No scope change; the discover stub stays untouched.

### S7 lane status — SHIPPED 2026-12-12 (session 5e, loop lane B8)

Branch `studio-redesign-s7` off `0ae075c` — baseline green first (1880/1 +
ruff + ban-guard). Spec-first commit `a0c1d8d` (D-S7-1…3 above); feat `7bc9bad`.

**Shipped:**

1. **Additive studio-envelope fields (D-S7-1)** — the region rows of
   `GET /api/ui/jobs/{id}/studio` gain `video_url` / `thumbnail_url` /
   `duration_s` (render.json truth — null until rendered,
   zero-is-valid) / `platforms` (`posts.POST_PLATFORMS` — the ONE shipped
   vocabulary). Same values `_clip_row_json` computes; NO new endpoints.
   TS side: optional fields on `UiStudioRegion` (stale-server degrade).
2. **`ExportStage.tsx`** — clip picker; the rendered clip front and
   center (VideoPreview, format-derived aspect from the shared `ASPECTS`,
   cache-busted after a queued re-render so the player refetches the new
   final); the level-3 action bar rides EXISTING mirrors only (D-S7-2):
   **download** (D1 `?download=1`, rendered-gated), **Post…** (deep-link
   `#/clip/<id>/posting` — the R4 sheet keeps eligibility/dry-run/typed
   LIVE, m10-7 untouched), **re-render** (existing mirror, Q6 task),
   **approve/reject** (existing QC mirrors — the V4 absorption; badge
   flips via an envelope refetch, never a local fiction). Platform list =
   the server vocabulary + honest per-platform live-proof status
   (D-S7-3: yt LIVE-PROVEN; tiktok/ig PENDING user credentials). Honest
   states: no clips, unrendered clip (window-length fallback LABELLED),
   stale server (no S7 fields), editor link labelled "the finish line,
   not the workbench".
3. **StudioPage wiring** — `stage === "export"` → ExportStage; the export
   stub is GONE (discover/candidates stubs survive until their lanes).

**V4 absorption accounting:** subtitles = the S5b caption stage (shipped);
QC actions = approve/reject here (the full R2 edit forms stay on the job
page — retiring them is the user-GO deletion lane); posting sheet = the
deep-link the card's UX section names.

**Evidence:** 9 pins red-first (`tests/test_studio_s7_2026_12_12.py` —
envelope export fields + zero-is-valid + platforms drift fence;
StudioPage wiring incl. stub-removal; ExportStage existing-surfaces +
platform-honesty fences (banned tokens, status-map key-set ⊆
POST_PLATFORMS, yt live-proof vs tiktok/ig-pending); data-role markers;
dist freshness + ban-guard on the real dist). Suite **1889 passed / 1
skipped**, ruff + ban-guard + tsc + build clean. **CDP 23/23** on a
seeded throwaway server (real ffmpeg media + render.json): the amended
workflow walk source → reframe → captions → export → posting sheet; final
video DECODES (real bytes); download anchor; Post… reaches the sheet
(dry-run default visible); approve flips the badge via server refetch;
clip02 zero-is-valid (placeholder + 0:16 window fallback + no download
anchor); workspace player node survives stage switches (S2 invariant);
390px clean; console clean. **Scanner-trap recurrence (6th):** the O1
allowlist pin caught a `final.mp4` literal in a tsx COMMENT — the pins
were green while the bundle pin failed; both comments reworded.

**Pre-landing review: 0 hard / 3 judgements** (accepted + recorded: (a)
the two media-URL f-strings now exist in BOTH `_clip_row_json` and the
studio region block — same rail row, exact-URL tests pin both, single-
sourcing deferred; (b) `onMutated` is optional (StudioPage passes `load`)
— slight speculative generality, documented contract; (c) PLATFORM_STATUS
is static component data, not server-served — D-S7-3 owns it until a
lane wires real proof state).

**Spec: 0 missing / 1 recorded deviation / 0 creep** — the acceptance
line "retirement redirects pinned" is NOT implemented BY DESIGN: the
loop-plan B8 entry + this card's item 13 gate retirement/deletion behind
an explicit user GO ("do NOT delete them in this lane, just wire S7"),
and a redirect IS a retirement act. The retirement lane (user-GO) will
own the `#/clip/<id>` redirect + the editor/form deletions.

**NEXT (user):** `clipwebrestart` to view S7 in prod (everything from
S4a on is still unviewed until then). Phase B of the queue is then
COMPLETE; the loop continues at C1.

---

## 2. Cross-cutting acceptance (every lane)

- `python -m pytest -m "not gpu" -q` + `ruff check .` + `python scripts/check_ui_bans.py`
  + `tsc --noEmit` + `npm run build` green, outputs pasted in the lane entry.
- CDP real-browser check for shipped UI (the standing doctrine).
- Docs sync before the lane ends: AGENTS.md entry, milestones.md pointer, THIS
  card's lane checkbox flipped, AGENTS.override.md status, both SKILL.md.
- No new pip/npm deps without user approval; no sudo/systemd/model downloads.

## 3. Status

- [x] Card + design reference + audit WRITTEN (planning session, 2026-12-11 —
      no code touched)
- [x] D1–D6 user decisions (see §0 — all APPROVED 2026-12-11; D3 adds lane S3U)
- [x] S0 — design foundation (SHIPPED 2026-12-11, branch `studio-redesign-s0`: D1 amendment + `check_ui_bans` sheen whitelist pinned both directions + latent hairline-regex comma bug fixed; glass tokens + `GlassPanel/GlassCard/GlassTabs/PillInput` + `.glass-ctl` states; dark re-tune; `#/studio-preview` gallery; 10 pins in `tests/test_studio_s0_2026_12_11.py`; suite 1902/1, ruff/ban-guard/tsc green, CDP 12/12 both themes, 390px no-overflow after the implicit-grid fix. AMENDED same session (D1 amendment 2, user reference review): concentric radius law (calc(outer−pad), panel publishes the vars) + saturate leg in the glass backdrop + inset-only rim highlights (ban-guard whitelist, α≤0.30) + extension map recorded — drop shadows/SVG refraction explicitly OUT; suite 1904/1, CDP 8/8 radii 24/12/4 computed)
- [x] S1 — shell reskin (SHIPPED 2026-12-11, branch `studio-redesign-s1`, off `main` @ `da0f71f` — S0 already merged by then): three-level hierarchy on the standing shell, class-level only. `--color-env` token (light `#eaeff5` / dark `#05070b`, both scopes pinned) + two fixed blurred solid ambient washes (`filter: blur`, D1-amendment form, no gradient syntax, `-z-10`, static); sidebar = glass-1 + `glass-surface`; ActivityDock/handle/Toaster = glass-2 + `glass-surface-strong`, pill toasts, `rounded-r1` task rows. Behaviour untouched (collapse/theme/poll/routes; behaviour-key pins). 5 pins in `tests/test_studio_s1_2026_12_11.py`; suite 1909/1; ruff/ban-guard/tsc/build green; **CDP 13/13 both themes** (env/wash/sidebar/dock computed, collapse persists across reload at the 80px 125%-scale rail, 390px sw==cw, zero console errors) + busy-content contrast probe 4/4 (dock label 5.91:1 over glass — the card's named risk). Honest gap: toast float class-level only (no CDP toast trigger; R1 behaviour unchanged). FF-MERGED to `main` + pushed post-session, user GO. **S2b amended same session** (`4ed3938`, user phone review): phone stage rail wraps below `sm` (was a 670px-in-228px hidden scroller); dark glass readability lift (wash alphas ↑0.12/0.14, glass-1 `rgb(17 22 33/.80)`, rim 0.26, contrast re-proven 5.34:1); 6 pins `tests/test_studio_s2b_2026_12_11.py`, suite 1925/1, CDP phone probes 7/7. Prod finding: `clipper-web` predated the merge — studio API absent in prod until user restart. **S2c** (`27c2e8e`): html canvas paints `--color-env` (white edge on zoom-out); 40-clip stress @390px clean; suite 1928/1. **S2d**: jobs-list phone fit — contained thumb strip, stacked rows below sm, dvh shell, dock ease-out; suite 1934/1.)
- [x] S2 — studio shell + source stage (SHIPPED 2026-12-11, branch `studio-redesign-s2`, off `main` @ `70bf340` — S1 already merged by then): `GET /api/ui/jobs/{id}/studio` envelope (uimutate.py; read-only, NO new mutation family; job head + stages + proxy_url + duration_s + absolute-second shot markers + clip regions, all via the SAME routes.py helpers — `_job_or_404`/`_decorate_job`/`_stage_rows`/`_clip_rail`; zero-is-valid, missing artifacts → honest nulls); **`VideoPreview` extracted from the R3 editor FIRST as its own commit** (`98d022b`, behaviour-identical, R3 pins re-run green before the studio page — the card's named risk); `StudioPage` = GlassPanel head + six-tab GlassTabs rail (`source|discover|candidates|reframe|captions|export`, unknown → source) + persistent proxy player + source timeline (full-length track, shot-marker bands, region track + list, click = seek/focus player); other stages honest COMING-LATER stubs. Route `#/job/<id>/studio[/<stage>]` wired BEFORE the bare-job branch; `key` = job id ONLY so stage switches never remount the player (playback survives tabs). "Open studio →" entry on the job page (navigation-only addition — the deep link needs a surface; flagged at pre-landing review, justified). 10 pins in `tests/test_studio_s2_2026_12_11.py` (envelope contract, **same-helper source-text provenance pins**, id-gate/auth, route precedence + key-on-job, extraction/no-duplicate-player, dist freshness); suite **1919/1**; ruff/ban-guard/tsc/build green; **CDP 13/13** (entry → workspace → tabs → 3 marker bands + 4 region links → `<video>` node IDENTICAL across stage switches, playhead retained, 390px sw==cw, dark default + env flip, zero unexpected console errors). Pre-landing review: Standards 0 hard / 1 judgement (accepted), Spec 0 missing / 1 flagged addition. Not merged — user merge call.)
- [x] S3 — Experience C: intake + gallery (SHIPPED 2026-12-11, branch `studio-redesign-s3`, off `main` @ `b5a8e4e`, 5 commits `cd69ffe`→`2ca3e29` — FF-MERGED to `main` `42249e7`, user GO): **(1) envelope** — `_clip_row_json` (uimutate.py) now ships `weighted_score` (the plan's real M5 score; quick 0.0 stays honest data), `duration_s` (render.json truth, null until rendered — card §8's "verify duration ships; if not, add to the existing envelope"), and `platforms` (`posts.POST_PLATFORMS`, the ONE shipped-adapter vocabulary — CDP-caught: without the key the marks silently rendered nothing); NO new endpoint. **(2) intake pill** — `NewJobForm.tsx` restyled as the Exp. C bar on the S0 PillInput: Plus icon, "Drop a video link…", **Get clips** (mode=smart) / **Auto-edit** (mode=quick — the existing knob, one tap), "more options" disclosure (niche/captions/format), `POST /jobs/new` contract UNCHANGED; URL-only with the honest label until S3U (D3). **(3) gallery** — `JobDetailPage.tsx` clip cards: responsive grid with EXPLICIT cols (S0 implicit-grid lesson: `grid-cols-1 sm:grid-cols-2 xl:grid-cols-3`), aspect-preserving media (`max-h-80 w-auto`, mixed ratios keep their real shape), quick-gated score badge (one shared `scoreTone()` with the registry pill — pre-landing-review dedupe), duration chip (rendered truth, honest cut-window fallback title), `PlatformMarks` = 4 adapters only (yt/tiktok/ig/manual; no LinkedIn/FB/X tokens — pin scans the bundle, scanner-trap aware). R1 dist-freshness marker followed the replaced form ("Get clips", superseded-note comment). 8 pins in `tests/test_studio_s3_2026_12_11.py`. Evidence: suite **1941 passed / 1 skipped**; ruff + ban-guard + tsc + build clean; **CDP 14/14** on a seeded throwaway server (:8473, ffmpeg-real media, mixed portrait/landscape): pill probes, intake end-to-end (URL submit → dock task → yt-dlp ingest → job row), real scores 8.4/6.1/4.2, duration chips 0:43/0:25/0:30 (rendered vs fallback), natural dims 540×960 + 960×540, 12 marks = 4 adapters × 3 clips, quick-job gating, failed-run RE-RUN + inline error, 390px sw==cw on jobs+job pages, zero unexpected console errors. CDP caught 2 real defects (missing `platforms` key; 390px pill overflow — Chrome's ~42px input floor + 260px of buttons at 125% root scale → field goes full-row below sm, buttons wrap). Pre-landing review: Standards 0 hard / 1 judgement (fixed: threshold dup); Spec 0 missing / 2 flagged (see review; "glass gallery" = established card chrome on the S1/S2 glass shell — user may want a glass pass). Merge is the user's call.)
- [x] S3U — upload intake backend (SHIPPED 2026-12-11, branch `studio-redesign-s3u` —
      FF-MERGED to `main` @ `2120f2d` post-session, user GO;
      commits `00f1e4f` + review fix): `POST /jobs/upload`
      in NEW lane file `web/uploads.py` (routes.py GETs frozen) — extension allowlist +
      size cap (`cfg.sources.upload_max_mb` default 4096, `upload_extensions`
      mp4/mov/mkv/webm/m4v/avi; config.yaml documented), chunked spool to
      SERVER-DERIVED `upload_<uuid4>.<ext>` under `cfg.sources.dir` (D1 discipline),
      durable `upload` task (Q6 — request answers instantly; runner in `queue.py`
      removes the staged file on failed ingest). Both intake lanes converge at
      `sources._ingest_body` → the SAME M1 `run_ingest` (ONE `worker.lock`
      acquisition each — flock is not re-entrant; `download_and_ingest` behaviour
      unchanged, Q3/Q4 knob parsing deduped into ONE `parse_job_knobs`). SECURITY
      REVIEW (item 5): no exec (file is data); no traversal (stored name never
      user-supplied, ext lowercased + allowlisted); cap enforced DURING the copy
      (partial removed on breach); client content-type IGNORED (untrusted — the
      ingest probe is the truth, so the allowlist is extension-only, card's
      "extension/mimetype" read as either/or; a mislabeled file fails as a
      visible task row); CSRF+auth via the existing authsec middleware (covers
      every unsafe method); Starlette temp-spool note: an oversized body hits the
      OS temp dir before refusal (trusted single-operator dashboard — accepted).
      9 pins `tests/test_studio_s3u_2026_12_11.py` (RED-first: config defaults,
      pure validator, success/spool/server-derived-name, oversized 422 actionable +
      nothing left behind, wrong-type 422, missing file 422, end-to-end task →
      queued job + knobs ride the payload, failed-ingest orphan cleanup). Evidence:
      suite **1960 passed / 1 skipped**, ruff + ban-guard clean (backend-only —
      dist untouched); neighbours m11/q3/q4/q6 green (110). Pre-landing review:
      Standards 1 dup (FIXED — `parse_job_knobs`), Spec 0 missing / 2 flagged
      (content-type deliberately ignored; S3 pill affordance is the NEXT step —
      card scopes S3U backend-only). NEXT: light the S3 upload affordance
      (picker/drag-drop → this route + an `/api/ui` JSON error mirror), then S4a.
      **AMENDED 2026-12-12 (user: "plan both together"): the upload affordance lane
      (`s3u-ui`) is CLOSED HERE and absorbed into opus-intake lane O1** — it ships as
      part of the unified OpusClip intake landing (link pill + upload + recipes),
      with its `/api/ui` mirror as opus-intake lane O0 (absorbing T1mirror G2). See
      `opus-intake-2026-12-12.md`.
- [x] S4a — reframe backend (SHIPPED 2026-12-12, session 4g, branch `studio-redesign-s4a`,
      loop lane B2, off `main` @ `0a24f70` — baseline green first, suite 1809/1 +
      ruff clean; STANDING MERGE GO). **Spec-first commit `d8aedf3`** recorded
      D-S4a-1…D-S4a-4 in this card + the contract mirror in
      `docs/spec/contracts.md` §S4a BEFORE any code. **Shipped (`45945a0` RED →
      `7bbf852` GREEN):** (1) `FormatPreset.portrait45` = 4:5, 1080×1350, rational
      (4,5) — additive (D4/Q4 pattern); the allowed-format vocabulary is now
      DERIVED FROM THE ENUM (`_FORMAT_VALUES = tuple(f.value for f in FormatPreset)`
      in `sources.py` + `web/mutations.py`; `qc_edits.set_clip_format` already
      validated via the enum constructor — portrait45 flows through the V0 format
      mirror with ZERO new code, per the lane's "consume B1's apply-half as-is";
      `ClipLayoutArtifact.format` Literal gains `"portrait45"` additively — old
      layout.json files validate unchanged). (2) NEW pure module
      `src/clipper/overlay.py` — `tracking_overlay(artifact)` →
      `{source_width, source_height, tracks:[{role, boxes:[{t,x,y,w,h}]}]}`;
      boxes normalized 0..1 by source dims (FaceDetection convention, no score),
      rounded to 4dp; zero-is-valid (zero tracks → empty list; non-positive dims
      → empty overlay, never ZeroDivisionError); transient API view, NOT a
      persisted artifact. (3) **Envelope wiring:** editor envelope
      (`GET /api/ui/clips/{id}/editor`) gains `tracking_overlay` (null when
      layout.json absent/unusable — zero-is-valid); studio envelope regions gain
      additive `format` (the D-V0-3 assignment — S4b reads it per region); editor
      clip head gains `format`. (4) **Render (D-S4a-4):** `center_crop` on a
      PORTRAIT preset CROPS the clip's exact M6e window (first `crop_path` key);
      empty `crop_path` → clean `MediaError` naming the M6e producer;
      tiktok `_CENTER_CROP_VF` + landscape/square fit+pad byte-identical
      (branch condition is `fmt.rational[0] >= fmt.rational[1]`, tiktok excluded
      by name). **D-S4a-3 deviation honored: NO safe-zone entry for portrait45.**
      Evidence: 18 pins red-first (`tests/test_studio_s4a_2026_12_12.py` — preset
      dims/rational, additive contract, enum-derived vocabulary at BOTH validation
      sites, 4:5 crop math vs the rational-cell helpers + face_track pan law,
      overlay normalization/zero-is-valid/round-trip, editor + studio envelope
      wiring, format mirrors accept/reject, render command geometry); suite
      **1827 passed / 1 skipped**, ruff + ban-guard clean (backend-only — no TS).
      **Render assay (card acceptance):** real ffmpeg `testsrc` 1920×1080 burn via
      `FFmpegRenderAdapter(cpu_render=True)` → mezzanine **1080×1350, 60 frames,
      2.0 s**; `signalstats` YAVG top band 125.5 ≈ whole-frame 123.5 → genuine
      crop, no letterbox bars. Pre-landing review: **0 hard / 3 judgements**
      (all accepted + recorded here: (a) `_FORMAT_VALUES` derived in TWO modules —
      both from the enum, drift impossible, single-sourcing into `models/` deferred;
      (b) the walrus in the editor envelope's return dict is slightly clever —
      single use, kept; (c) `int()`-cast crop keys can be odd mid-crop — absorbed
      by the downstream scale to even 1080×1350, assay-proven). Spec 0 missing /
      0 creep (D-S4a-3 is a RECORDED deviation, not creep). **NEXT: S4b (B3)** —
      the reframe stage UI is the first user-visible S4a surface; prod viewing
      needs merge + `clipwebrestart` (user-managed), nothing new to SEE yet.)
- [x] S4b — Experience B (reframe stage)
  **SHIPPED 2026-12-12 (session 4h, branch `studio-redesign-s4b`, loop lane B3,
  standing merge GO)** — the first user-visible S4a surface. Baseline green first
  (1827/1 + ruff off `3f57cea`). Shipped: (1) **`TrackingBoundary.tsx`** — the
  S4a overlay drawn over the WORKSPACE player (S2 invariant: stage switches
  never remount the player; the boundary is a child of `VideoPreview`, rAF-synced
  to the host clock, CaptionOverlay discipline). Honesty pins: HOLD-STEP (latest
  key at-or-before clock, NO smoothing), display downsampling
  `KEY_STEP_S = 0.05` (first key per bucket wins — the card's §13 risk, pinned
  both ways), clock outside `[clipStart, clipEnd]` → renders nothing
  (zero-is-valid), 2px `border-ok` rect + role label, %-placement from the
  normalized boxes. (2) **`ReframeStage.tsx`** — clip picker; aspect selector
  (`ASPECTS` = EXACTLY the `FormatPreset` enum vocabulary, ratio labels
  9:16/4:5/1:1/16:9, drift-fenced against the enum in the pin file) committing
  via the V0 `POST /clips/{id}/format` JSON mirror (server message = toast,
  CSS preview swaps instantly, `aria-pressed` state); re-layout & re-render via
  the EXISTING `/rerender` form mirror (`relayout=true`, Q6 durable task →
  Activity dock); **explicit tier-2 burn proof** (`POST /clips/{id}/preview`,
  `at` = the playhead — standing render-cost rule: never per-keystroke; burned
  frame labeled "the real render pipeline"); honest copy verbatim ("tracking is
  computed offline per clip"); crop preview labelled a CSS approximation;
  manual framing = the existing clip-editor layout knobs, labelled + linked
  (V2 absorption — no keyframe scrubbing). (3) `VideoPreview` additive
  `objectFit` prop; `api.ts` types (`UiTrackingBox/Track/Overlay` + envelope
  `tracking_overlay` + additive `format`); StudioPage wires the stage (stub
  removed) + lifts the overlay for the boundary. **CDP CAUGHT A REAL BUG**:
  the boundary's clock read the `<video>` INSIDE its own subtree — the video
  is a SIBLING in the host box; fixed (`parentElement` query) — the reason
  CDP-or-nothing exists (5th catch). Evidence: 12 pins red-first
  (`tests/test_studio_s4b_2026_12_12.py` — contract pins incl. the enum
  vocabulary fence both directions + dist-freshness), suite **1839/1**, ruff +
  ban-guard + tsc + build clean; **CDP 18/18** on a seeded throwaway server
  (real ffmpeg media + real `layout.json` track): boundary rides the player,
  MOVES with the clock, hides for a clip without layout (zero-is-valid),
  returns on reselect; burn proof SUCCEEDED on a seeded mezzanine+ass and the
  mirror's honest refusal was PROVEN en route (a 10 s seed window → "too short:
  10.000s < 15.0s" — the legacy floor works); 4:5 commit → `aria-pressed` +
  preview swap + toast; player node survives stage switches; 390px clean;
  console clean. Pre-landing review: **0 hard / 3 judgements** (accepted +
  recorded: (a) the card's LEFT/CENTER/RIGHT layout renders LEFT = the
  persistent workspace player (S2 invariant beats the two-panel sketch — the
  step indicators sit between picker and crop preview); (b) CDP asserts the
  re-layout button's presence but does not CLICK it (a click queues a real
  rerender task on a fake clip — the mirror itself is R-era proven and the
  dock is S1-shipped); (c) `TrackingBoundary` queries the host box via
  `parentElement` — a documented host contract (children of VideoPreview),
  slightly looser than a ref-based API). Spec: 0 missing (S5 stub replaced;
  acceptance criteria met incl. seeded CDP), 0 creep.)
- [x] S5a — caption preset library — SHIPPED 2026-12-12 (session 4i, lane
      B4): 6 original burn-consumed presets + assay refs for all 8; see the
      §S5a lane status block (D-S5a-1…5 + evidence + S5b handoff facts).
- [x] S5b — Experience D (caption studio) — SHIPPED 2026-12-12 (session 5b,
      lane B5); checkbox was stale post-ship, flipped by the S6a session
      (living-doc repair). See the §S5b lane status block.
- [x] S6a — ClipAnything backend — PARTIAL (investigate ✅ → evaluate ⛔ →
      build gated): INVESTIGATION SHIPPED 2026-12-12 (session 5c, lane B6) —
      `docs/spec/studio-discovery.md` (decisions D-S6a-1…5 + contract draft
      + frozen eval bar + hardware evidence). EVAL+BUILD require a
      user-supervised GPU session (strata holds all GPUs; 12 GB VRAM guard
      fails everywhere) — recorded in BLOCKED.md; the lane is NOT NO-GO and
      NOT built — it is eval-pending. See the §S6a lane status block.
- [x] S6b — Experience A (discovery stage) — SKIPPED 2026-12-12 (session 5d,
      loop lane B7): skipped per S6a status — S6a is EVAL-PENDING (investigation
      shipped in B6; eval+build need a user-supervised GPU session — BLOCKED.md +
      `docs/spec/studio-discovery.md` §6–§8), and no fake UI ships over
      hypothetical discovery data. UN-SKIP only on an S6a verdict: GO → the S6a
      BUILD sub-step lands first, then S6b; NO-GO → permanently skipped.
- [x] S7 — consolidation + export/publish — SHIPPED 2026-12-12 (session 5e,
      loop lane B8, branch `studio-redesign-s7`): the EXPORT stage closes the
      unified workflow — see the "S7 lane status — SHIPPED" block under the
      Lane S7 section (with decisions D-S7-1…3). Retirement (editor
      redirect/deletion) remains user-GO gated and is NOT this lane.