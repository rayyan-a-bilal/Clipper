# Card: UI retirement — old design OUT, studio layout for everything (PLANNED 2026-12-12)

> USER DIRECTIVES (session 3s follow-up, verbatim gist):
> "We need to continue in this direction [the studio], this is how it should look in
> general." · "I think we should probably go ahead and delete the old UI since I don't
> want to be going in that direction whatsoever with all the manual effort." ·
> "Next we need to get rid of the old design and follow that layout that you did with
> the studio with kind of everything." · "One really cool effect would be having the
> video play in the background so the glassmorphism looks even cooler like opus clip
> does." · "We should probably be ensuring SSD doesn't have high writes." ·
> "There is no audio in the source" + "I want audio available as well"
> (fix-as-we-go list). · "In our layouts we have been putting this title above the
> clips that I also want gone. That should be handled by the user at studio time if
> they want." (→ the hook overlay, T2 item a2).

## Context

The React SPA (`src/clipper/web/ui/`, `/ui`) has covered EVERY functional surface
since R5 (2026-12-11), and S2/S3 made the studio the design centre. The Jinja/HTMX
classic UI is now pure maintenance debt ("all the manual effort"). R4/R5 deferred the
sweep until user validation — this card IS that sweep, now user-ordered.

## KEEP list (do not delete — by design)

- Login page + error pages (server-rendered; the SPA never owned them).
- `web/authsec.py` middleware (auth, sessions, CSRF, audit) + users admin — the SPA
  rides it; `/api/ui/*` JSON errors depend on it.
- `/media/{path}` Range-capable file route (the SPA `<video>` players use it).
- ALL `/api/*` JSON lanes (tasks, gpu, fonts/styles, ui*, shutdown) — SPA-only surface.
- `static/` assets the kept routes serve (SPA dist under `web/ui/dist`).
- The `apply_*` service halves in `mutations.py`/`qc_edits.py`/`posts.py` — the JSON
  mirrors are the ONLY copy after the sweep; the ROUTES go, the services stay.

## Lanes (one per fresh session, oldest unchecked wins)

- [ ] **T0 — inventory (docs-only).** Enumerate every Jinja template, every classic
      page/fragment/POST route (routes.py/mutations.py/posts.py/sources.py/uploads.py/
      runs.py/gpu.py/users.py/tabs.py), and every fragment test that pins them; mark
      each KEEP vs DELETE against the list above; confirm SPA parity per surface
      (it should be 100% since R5 — any gap is a DELETE-BLOCKER and gets mirrored
      first). Output: this card's T0 section filled in + any mirror gaps queued.
- [ ] **T1a — delete classic GET pages + partials.** Templates, page routes,
      partials, livepoll JS (pipewrap/gpumon/flash), htmx vendored asset IF nothing
      kept references it; their fragment tests die WITH them. Suite + CDP on the SPA
      (every route still 200/renders; login + errors still server-rendered).
- [ ] **T1b — delete classic POST/HTMX routes.** mutations/posts/runs/sources/
      uploads classic contracts (the S3U `POST /jobs/upload` classic form is one of
      these — its SPA JSON mirror + pill affordance ship in the SAME session or this
      lane is BLOCKED on `s3u-ui`); exception-handler rewiring (JSON-only errors);
      hardening-gate re-pin.
- [ ] **T2 — fix-as-we-go list (user: "we will fix things as we go").** Seed items:
      (a) **source-stage audio — USER-CONFIRMED WANTED ("I want audio available as
      well")**. DIAGNOSED 2026-12-12: the studio player is silent BY M1 DESIGN
      (`adapters/media.py make_proxy` uses `-an`; audio lives in the separate
      `audio.wav`). Options to investigate (senior-debugging first):
      player-side synced `<audio>` from audio.wav vs a spec decision to put audio in
      the proxy (M1 is COMPLETE → dated spec entry REQUIRED before any change);
      (a2) **REMOVE THE AUTO-BURNED TITLE OVER HOOK CLIPS (user, same turn: "this
      title above the clips … I also want gone. That should be handled by the user
      at studio time if they want").** Identified: the M5/M7 **hook overlay** —
      `captions.build_ass_document` emits a separate top style + events for the
      first `cfg.clips.hook_overlay_duration` s whenever `plan.hook_overlay` is
      non-empty. Scope: stop AUTO-burning it (the metadata field may stay as data —
      a future studio text/caption lane, S5, is where the user opts IN). Shipped
      behavior → dated spec decision in `docs/spec/m7.md` FIRST (old values
      recorded), then the change + the M7 render assay (burn ASS on a solid frame,
      eyeball: no hook line) + QC-surface pins that reference the hook (grep
      templates/tests before deleting anything). NOT a silent config flip.
      (b) **SSD write discipline** — data root `/mnt/rai-storage` is `/dev/sda1`
      (good); `/` + `/tmp` are NVMe: audit write hot paths that land on NVMe
      (upload spool uses Python tempfile → `/tmp`; journal; web.log is already on
      rai-storage). Candidate: route upload spooling to the data root (TMPDIR-style
      knob) if the audit shows real NVMe wear; (c) whatever the user finds after the
      restart (S3 gallery / GPU monitor / upload backend are all still unviewed in
      prod).
- [ ] **T3 — video-behind-the-glass effect (user: "opus clip does").** Ambient
      source/clip video playing behind the glass panels. HARD perf gate BEFORE any
      visual work: `backdrop-filter` over live video on the phone (390px Safari) +
      the 2080S box; if the computed-frame cost fails, fall back to a static
      poster-frame blur. Design-reference note in `docs/spec/liquid-glass.md`.

## Dependencies / queue position

- This card SUPERSEDES the studio-redesign card's remaining lanes for ORDERING only
  (user directive): T0→T1 first. `s3u-ui` (pill affordance + `/api/ui` upload mirror)
  must land BEFORE or WITH T1b (the classic upload route is a DELETE candidate).
  S4a–S7 of `studio-redesign-2026-12-11` continue to feed this direction afterwards.

## Cross-cutting acceptance (every lane)

Same as studio-redesign §2: suite + ruff + ban-guard + tsc + build + CDP for shipped
UI; docs sync (this card, AGENTS.md, override, milestones, skills); branch per lane
`ui-retirement-<slug>`; merges are the user's call.

## Status

- [x] Card WRITTEN (2026-12-12, session 3s follow-up — planning-only, no code)
- [ ] T0 inventory
- [ ] T1a classic GET pages
- [ ] T1b classic POST routes
- [ ] T2 fix-as-we-go (audio / SSD audit / user findings)
- [ ] T3 video-behind-glass (perf-gated)