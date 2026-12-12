# Card: OpusClip-style intake + recipes (PLANNED 2026-12-12 session 3u; O0 SHIPPED session 3v, O1 SHIPPED session 3w)

> USER DIRECTIVES (verbatim gist, 2026-12-12):
> "The opusClip starts with the link with a + | Drop video link. On the right of that
> button we have a recipe pill box with a drop down to select different recipes, one of
> them is Clip gaming streams, clip long video, Auto-edit talking videos, add captions,
> Reframe Social Edits, AI b roll, clean up recording and maybe translate and dub in
> the future. This should directly link to the studio, I am trying to make an opusCLIP
> clone." · "The design paradigm you follow for the studio is exactly the quality I want
> applied to the jobs and basically each thing we are adding to clipping service." ·
> "Make sure it fits in our current path right now."
> (Sidebar "Classic UI" button removal: SHIPPED as the T1a amendment, branch
> `ui-retirement-t1a-amend` — dead escape hatches swept, not part of this card.)

## Standing design directive (BINDS every lane here + all future web work)
The **studio glass paradigm is the quality bar** for the jobs page and everything
added to the service: S0 glass tokens/primitives, D1 rules (backdrop-filter on glass
tokens only, one `.glass-sheen` gradient, hairline shadows), ban-guard clean, dark
default. "Everything follows the studio layout" (ui-retirement card) now extends to
the intake landing.

## The current path (ground truth — the card must not invent around it)
1. `POST /jobs/new` (classic, Q6): validates the URL, enqueues a durable `download`
   task, answers INSTANTLY — **the job row does not exist yet** (job is created by
   ingest when the file lands). Same convergence for uploads (`POST /jobs/upload`,
   S3U) at `sources._ingest_body` → `run_ingest`.
2. `GET /api/ui/tasks` ALREADY carries `job_id` on tasks whose job exists (the
   ActivityDock renders a job link from it) — the SPA can correlate task → job with
   NO backend change (verify in-lane; if a download task never gets `job_id` before
   completion, O2 owns the minimal surfacing fix).
3. Knobs the backend honors TODAY (`sources.parse_job_knobs`, ONE parser for both
   intake lanes): `client`, `niche`, `mode` (smart|quick), `captions` (yes/no),
   `format` (tiktok 9:16 | landscape | square). Nothing else exists.
4. Studio lives at `#/job/<id>/studio` (S2); reframe/captions/discover stages are
   honest COMING-LATER stubs (S4b/S5b/S6b).

## Recipes → what they can ACTUALLY do today (honesty table)
| Recipe (user list)         | Maps to today                                | Verdict |
|----------------------------|----------------------------------------------|---------|
| Clip gaming streams        | mode=smart + niche="gaming"                  | LIVE |
| Clip long video            | mode=smart (long-source input)               | LIVE |
| Auto-edit talking videos   | mode=quick (literally the shipped Auto-edit) | LIVE |
| Add captions               | captions=yes preset (karaoke ASS ships M7)   | LIVE (as preset; the knob stays separately reachable) |
| Reframe social edits       | format preset (tiktok/square/landscape)      | PARTIAL — smart reframe = S4b stage; recipe presets output format only, honest label |
| AI b-roll                  | NOT IN PIPELINE                              | COMING — visible, disabled, "soon" badge (no lying control) |
| Clean up recording         | NOT IN PIPELINE (no filler/dead-air removal) | COMING — same treatment |
| Translate + dub (future)   | NOT IN PIPELINE                              | ROADMAP ONLY — user said "maybe in the future"; do not show until a pipeline lane exists |

A recipe is a **client-side preset over the existing knob vocabulary** — it rides the
SAME `POST /jobs/new` contract (or the T1mirror G1 JSON mirror once it lands). No new
backend concept, no lying: a recipe may only set knobs the server already honors.

## Decisions to confirm with the user (defaults recommended)
- **D1 — "directly link to the studio" mechanics.** RECOMMENDED **A**: submit → the
  pill shows an honest processing state ("downloading + ingest in progress — watch
  Activity") → the intake watches `/api/ui/tasks` for the new `job_id` and **navigates
  to `#/job/<id>/studio` the moment the job lands** (OpusClip's processing→editor feel
  on the current path). Alternative **B** (create the job row AT submit for an instant
  deep link) changes Q6/M11 semantics — job exists before its source file; needs a
  dated spec decision; NOT recommended now.
- **D2 — COMING recipes visible?** RECOMMENDED: visible-but-disabled with a "soon"
  badge (OpusClip shows the full menu; the badge keeps it honest). Alternative: hide.
- **D3 — recipe vs individual knobs.** RECOMMENDED: recipe = preset; the "more options"
  disclosure keeps niche/captions/format individually reachable (today's S3 pill
  anatomy survives; the recipe sits BETWEEN the link field and the submit button, per
  the user's layout: `+ | Drop video link` LEFT, recipe pill RIGHT).

## Lanes (one per fresh session)

**2026-12-12 amendment (user: "plan both of those together"):** the S3U upload
affordance (`s3u-ui`, studio-redesign card) is FOLDED INTO this card — the intake
landing ships link pill + upload + recipes as ONE component, and the two intake
JSON mirrors (ui-retirement T1mirror gaps **G1** `/jobs/new` + **G2** `/jobs/upload`)
move HERE as lane O0 so the new landing never lands on classic POST calls that a
later lane must migrate. T1mirror keeps G3/G4/G5 (+G6 caller switch) + G7.

- [x] **O0 — intake JSON mirrors (backend, absorbs T1mirror G1+G2)** — SHIPPED 2026-12-12,
      branch `opus-intake-o0` (`f5e4a52`+`eb75f97`+`44e56cc`+review fix), STANDING MERGE GO:
      shared halves `sources.submit_url_job` / `uploads.submit_upload` (classic routes are now
      thin wrappers); new lane `web/uiintake.py` = `POST /api/ui/jobs/new` +
      `POST /api/ui/jobs/upload` (multipart passthrough) + path-aware SourceError/StageError
      dispatch (JSON under `/api/ui/*`, classic flash fragment byte-identical elsewhere;
      WorkerError/TaskAlreadyQueued 409s already dispatched by uimutate). 9 pins
      `tests/test_opus_intake_o0_2026_12_12.py` (mirror shape + task id, 422-text equivalence,
      allowlist/size-cap refusals with nothing left behind, HONEST no-dedupe pin — intake kinds
      are not in `_DEDUPED_PER_CLIP`, classic included; shared-half source pins; classic
      regression fence). Suite **1687/1**, ruff clean; review: Standards 2 judgement (fixed),
      Spec 0 missing. **O1 may now submit through the mirrors.** New
      `/api/ui/jobs/new` + `/api/ui/jobs/upload` (multipart passthrough — FastAPI
      serves multipart on the JSON lane fine): ONE copy of every rule — classic
      `POST /jobs/new` / `POST /jobs/upload` become thin wrappers over the shared
      handler (the mutations.py `apply_*` pattern), `parse_job_knobs` stays the single
      knob vocabulary, CSRF + the `/api/ui/*` hardening gate already cover the new
      paths, errors answer `{"error": text}` under `/api/ui/*`. Pins: contract
      equivalence (mirror vs classic: same task id shape, same knob coercion,
      same 4xx bodies), upload allowlist/size cap unchanged, authz unchanged.
- [x] **O1 — unified intake landing (UI)** — SHIPPED 2026-12-12, branch
      `opus-intake-o1` (commit `4aa2885`), STANDING MERGE GO: landing restructured to the
      OpusClip anatomy on S0 primitives — "+" picker button + "Drop a video link" pill
      (left) → recipe pill dropdown (right, per D3) → submit. New pure
      `web/ui/src/lib/recipes.ts`: 5 LIVE presets over `parse_job_knobs` knobs only;
      AI b-roll + clean-up visible-disabled "— soon" with ZERO knobs (D2); translate+dub
      roadmap — words pinned ABSENT from the SPA. Recipe selection presets the visible
      knob state; everything stays individually editable (D3); mode segmented control
      added in the disclosure (flagged: keeps smart/quick reachable after the Auto-edit
      button became a recipe). Upload: NO client `accept` filter — server
      `sources.upload_extensions` is the single authority (drift fence pins it out of
      every source); drag-drop on the panel (accent outline, child-transition-safe
      dragleave); chip + size + ✕ clear; URL field disables while a file is selected;
      honest "Uploading…"/"Queueing…" busy states. Submits ONLY via the O0 mirrors —
      `postMultipart` added to api.ts; classic intake POST literals pinned forbidden in
      the SPA. 11 pins `tests/test_opus_intake_o1_2026_12_12.py` (knob-vocabulary
      fences incl. the `translate-x-*` false-positive exclusion, coming-recipes-cannot-
      submit, runtime payload pins through both mirrors, dist freshness, ban-guard on
      the real dist); the superseded S3 URL-only pin re-aimed. Suite **1698/1**, ruff +
      ban-guard + tsc clean; **CDP 12/12** (anatomy, disabled coming options, gaming→
      niche preset, drag→chip, real upload submit → mirror 200 `{ok,task}` — the probe's
      fake mp4 then failed ingest honestly with staged-file cleanup; 390px clean; zero
      console errors). Review: Standards 0 hard / 2 judgement (accepted); Spec 0 missing
      / 1 flagged addition (the mode control, justified above).
- [ ] **O2 — direct-to-studio handoff (D1=A).** Processing state on the pill; task
      watcher navigates to the studio when the job lands (works for BOTH intake lanes
      — download tasks and upload tasks); failed-ingest resets the pill honestly
      (dock carries the error). Verify `job_id` surfacing on download tasks first
      (may be zero backend change; may be a minimal envelope fix).
- Roadmap (NOT lanes — need pipeline spec decisions + user GO): AI b-roll, clean-up-
  recording, translate/dub. Each is its own milestone-scale card when the user picks.

## Acceptance
Suite + ruff + ban-guard + tsc + build green; CDP on a throwaway server (recipe
dropdown opens/selects, presets land in the knob state, COMING recipes refuse,
upload picker + drag-drop reachable at 390px, zero console errors); O0 pins prove
mirror/classic contract equivalence; docs sync per the standing rule.

## Branch/merge order (recorded 2026-12-12)
`ui-retirement-t1a-amend` (0b20164, UNMERGED — user's call) → merge first; O0/O1/O2
stack on it in order. `s3u-ui` lane of studio-redesign is CLOSED by O1 (its backend
already shipped; the affordance lands here).

## Status (2026-12-12 session 3w)
**O0 SHIPPED** (merged `main` @ `fad1ce4`) + **O1 SHIPPED** (branch `opus-intake-o1`,
commit `4aa2885`, standing merge GO). The intake landing is LIVE: "+" picker +
drag-drop (no client allowlist — server `upload_extensions` is the single authority),
recipe pill (5 LIVE presets over the existing knob vocabulary; AI b-roll/clean-up
disabled "soon" with zero knobs; roadmap words absent), mode control preserved in the
disclosure, submitting only through the O0 mirrors (classic intake POSTs pinned
forbidden in the SPA). Suite 1698/1, ruff + ban-guard + tsc clean, CDP 12/12.
**REMAINING: O2** — direct-to-studio handoff (D1=A: processing state on the pill +
task watcher navigates to `#/job/<id>/studio` when the job lands; both intake lanes;
verify `job_id` surfacing on download tasks first).
Viewing O1 needs merge + `clipwebrestart` (user-managed).