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

## T0 inventory (FILLED 2026-12-12, session 3t — docs-only audit of every classic surface)

Legend: **K** = KEEP (card KEEP list), **D** = DELETE (classic UI, dies in T1a/T1b),
**K↓** = KEEP but slim at T1a, **R** = judgment call at T1a/T1b (orphan after deletion,
not on the card KEEP list).

### A. Templates (`src/clipper/web/templates/`)

| Template | Verdict | Note |
|---|---|---|
| `base.html` | **K↓** | `error.html` extends it → KEEP a minimal shell. Slim at T1a: drop tasktray include, pipewrap, sidebar nav to deleted pages, mutations/jobtabs/jobgroups/viewmode/registry scripts. Keep favicon + `app.css` link + auth.js (401→/login). htmx/hxflash decision per §E. |
| `error.html` | **K** | KEEP list. Depends on `base.html` + `partials/_ui.html::crumbs` — both survive (K↓). |
| `login.html` | **K** | KEEP list. STANDALONE (does not extend base.html); uses `app.css` `.login-*` + favicon → those CSS rules must not be deleted. |
| `jobs.html` | **D** | SPA `#/` (JobsPage). |
| `job_detail.html` | **D** | SPA `#/job/<id>` + studio. |
| `clip_detail.html` | **D** | SPA `#/clip/<id>` editor. |
| `clip_posting.html` | **D** | SPA `#/clip/<id>/posting`. |
| `candidates.html` | **D** | registry lives inside SPA job detail (`data.registry` on `/api/ui/jobs/{id}`; force-select mirrored). No `#/candidates` route — parity is the embedded registry. |
| `posts.html` | **D** | SPA `#/posts`. |
| `gpu.html` | **D** | SPA `#/gpu`. |
| `users.html` | **D** | SPA `#/users` (admin-gated server-side). |
| `partials/_ui.html` | **K↓** | error-contract htmx-flash fragment + `crumbs` macro (login/error path). Slim to those; the classic component macros (posttable, ovrpanel, scorepill…) die with the pages. |
| `partials/batch_diff.html`, `batchinspector.html`, `jobdetail_clips.html`, `jobdetail_head.html`, `jobdetail_pipeline.html`, `joblist.html`, `jobregistry.html`, `jobsettings.html`, `jobtabs_bar.html`, `newjob_mode.html`, `tasktray.html`, `usertable.html` | **D** | classic fragments; SPA polls JSON twins instead. |

### B. Routes (per lane file) — parity verdict

**KEEP (routes.py):** `GET /media/{path:path}` (SPA players + download anchors) ·
`GET /api/fonts`, `GET /api/styles` (card KEEP; note the SPA actually consumes these
inventories via the job/editor ENVELOPES, not direct fetches — harmless dual availability).

**KEEP (authsec.py):** `/login` GET+POST, `/logout`, middleware (card KEEP).

**KEEP (uispa/uimutate):** everything under `/ui`, `/ui/assets`, `/api/ui/*` (the SPA).

**KEEP (gpu.py):** `GET /api/gpu` (SPA `#/gpu` + history envelope).

**KEEP (runs.py):** `POST /api/shutdown` (card KEEP list; NOTE: no SPA caller today —
the SPA has no exit control; kept per card).

**DELETE — classic GET pages/partials (T1a):** `GET /` · `/jobs/{id}` · `/clips/{id}` ·
`/candidates/{job_id}` · `/posts` · `/clips/{id}/posting` · `/gpu` · `/users`
(page routes in routes.py/posts.py/gpu.py/users.py) · `GET /partials/joblist` ·
`/partials/jobdetail/{id}` · `/partials/jobdetail_clips/{id}` (routes.py) ·
`GET /partials/jobtabs/{job_id}/{tab}` (tabs.py — the whole file dies) ·
`GET /partials/tasks` (queue.py — the route; the supervisor THREAD stays, the SPA
needs it, and `/api/ui/tasks` is its JSON twin).

**DELETE — classic POST/HTMX (T1b), service halves STAY:** mutations.py
approve/reject/trim/caption/layout/metadata-regen/rerender/delete-clip/jobs-delete/
preview/format/force-select/batch-apply(+confirm)/undo — every one HAS a JSON mirror
in uimutate.py; the `apply_*` halves are the surviving copy (card KEEP list).
posts.py post/retry/cancel — mirrored (`enqueue_post` shared half stays). runs.py
run/rerun/stop/gate-override/asr-override/reselect — gate/asr/reselect ALREADY
mirrored; **run/rerun/stop are NOT (gap G3/G4)**. sources.py `POST /jobs/new` —
**NOT mirrored (gap G1)**. uploads.py `POST /jobs/upload` — **NOT mirrored (gap G2,
s3u-ui lane owns)**. users.py users/add/role/remove — mirrored. queue.py
`POST /tasks/{id}/cancel` — **NOT mirrored (gap G5)**.

### C. SPA parity verdict — 6 GAPS, each a T1b DELETE-BLOCKER

Route-by-route the SPA covers every classic SURFACE except that the SPA still CALLS
these classic POST routes directly (form-encoded `postForm`, `lib/api.ts` header
comment admits it: "mutations reuse existing routes"). Verified callers:

| # | Classic route | SPA caller | Fix before T1b |
|---|---|---|---|
| G1 | `POST /jobs/new` | `NewJobForm.tsx` (intake pill posts here — S3 explicitly left it "UNCHANGED") | JSON mirror `/api/ui/jobs/new` (form→JSON flatten into `sources` halves; ONE knob parser `parse_job_knobs`) — OR fold into the s3u-ui lane so URL + upload intake mirror together |
| G2 | `POST /jobs/upload` | none yet (affordance not lit) | s3u-ui lane (already planned: pill affordance + `/api/ui` mirror) |
| G3 | `POST /jobs/{id}/run` + `/rerun` | `JobDetailPage.tsx::runJob` | mirror — extract shared halves from `runs.py` exactly like gate/asr/reselect (R4 pattern) |
| G4 | `POST /jobs/{id}/stop` | `JobDetailPage.tsx::runJob` | mirror — thin over `runsvc.request_stop()` |
| G5 | `POST /tasks/{id}/cancel` | `ActivityDock.tsx` | mirror `/api/ui/tasks/{id}/cancel` over the queue service |
| G6 | `POST /jobs/{id}/delete` | `JobsPage.tsx` (classic!) although `/api/ui/jobs/{id}/delete` EXISTS | caller switch only — no new mirror |

Everything else verified at parity: jobs list+thumbs, job detail (head/stages/clips/
registry/gate/ASR/reselect), studio envelope, clip editor (+captions/font inventory),
posting (list/sheet/post/retry/cancel), users admin, GPU monitor (+power via
`/api/ui/gpu/power`), tasks feed, batch-apply/undo, metadata regen, preview frame,
force-select, login/errors (server-rendered by design).

### D. Orphan-after-deletion — R judgments for T1a/T1b (NOT on the card KEEP list)

- `GET /api/status` (runs.py) — consumed ONLY by `pipewrap.js` (classic). DELETE with
  pipewrap in T1a unless a future SPA lane wants it; its pin `test_web_controls_2026.py`
  re-aims accordingly.
- `GET /fonts/{file}` (mutations.py) — classic editor font-preview only; the SPA never
  loads font FILES (overlay renders family names via CSS). R: delete in T1b — but if
  S5 caption presets want true in-player font preview, it comes back as `/api/ui` lane.
- `POST /api/gpu/power` (gpu.py) — orphan after `/gpu` page + classic forms go; the
  mirror `/api/ui/gpu/power` shares `gpu.apply_power_limit` (one security copy — stays).
  Card KEEP says "ALL /api/*"; recommendation: DELETE the classic wrapper in T1b, keep
  the service half + mirror. Flag to user at T1b if they read the KEEP list literally.
- `static/app.css` — KEEP (login page + slimmed base.html depend on it); T1a may slim.

### E. Static assets (`src/clipper/web/static/`)

- **DELETE (T1a):** `mutations.js`, `pipewrap.js`, `gpumon.js`, `jobtabs.js`,
  `jobgroups.js`, `viewmode.js`, `livepoll.js`, `registry.js`, `users.js`.
- **`htmx.min.js` + `hxflash.js` — T1a decision:** the KEPT server-rendered pages
  (login, error) are plain forms/links with zero htmx. If slimmed `base.html` drops the
  htmx `<script>` tag, the vendored asset + hxflash go too; the error contract's htmx
  branch in `app.py::install_error_pages` becomes dead-but-harmless (or gets removed
  with the contract re-pin in T1b). Card already sanctions this ("IF nothing kept
  references it").
- **KEEP:** `auth.js` (401→/login on kept pages), `clipperqc-favicon.svg`,
  `clipperqc-symbol.svg`, `app.css` (K↓), `ui/dist` (the SPA).

### F. Fragment-test classification (tests that pin classic surfaces)

**K — keep untouched (pin kept surfaces / services / SPA):** test_error_pages_2026_12_10,
test_security_hardening (hardening gate + login), test_m13_auth (login/logout; the
`/api/status` + classic-stop pins re-aim per §D), test_gpu_web_w3 + test_gpuhist_g1 +
test_gpu_monitor_2026_12_11 (K for `/api/gpu` pins; the `/gpu` page pins die),
test_downloads_d1_2026_12_10 (`/media` + traversal + download=1 — all KEEP routes),
test_m9_assets/test_m9c_assets (loaders), every test_ui_r*/test_studio_s*/test_ui_polish
(SPA), test_m12_runsvc + test_worker* + all non-web pipeline tests.

**D — die WITH the classic surfaces (classic markup/fragment pins):** test_a11y_u3,
test_button_integrity, test_clip_action_bar_u4, test_exit_u6, test_frontend_audit_2026_12_07,
test_inspector_v4, test_jobhead_v2, test_registry_v3, test_shell_v1, test_stage_progress,
test_type_scale_u7, test_ui_viewmode, test_phone_fit_m1, test_settings_finish_u5,
test_dashboard_freshness, test_asr_note_p4, test_redesign_r1..r5 (classic pins; the
Motion/rule pins that apply SPA-wide were re-pinned in the ui-react lanes),
test_m9f_web, test_m10d_posting_ui (classic posting UI), test_m12_dashboard_run
(partials/polling pins; runsvc lanes stay), test_quickclip_q5, test_ui_polish_2026_12_10
(K for its `/login` pin), test_trim_visibility (classic trim-form pins; the cuts-floor
service behavior stays pinned via the R2/R3 mirror parity pins).

**R — RE-AIM, don't delete (pin SERVICE behavior THROUGH classic routes; the service
half survives, so the assertion must move to the JSON mirror or the service directly):**
test_m9g_mutations (38 route calls — the core: validation-text parity pins),
test_web_controls_2026 (stop honesty, gate-override file write, reselect resets),
test_audit_fixes_2026_12_07 (asr-override, gate flash), test_dashboard_fixes_2026_12_08
(delete-clip 409 rules), test_delete_job_2026_12_08, test_downloads_d2_2026_12_10
(the `/media?download` pins stay; the `.dlbtn` anchor pins die), test_quickclip_q6
(task queue service pins — keep the service assertions, drop `/partials/tasks`),
test_users_w4 (service/security pins vs `/users` page pins), test_m11_sources (web
intake pins — R until G1 lands), test_repair_stale_paths_2026_12_08, test_fixtures +
test_button_integrity's non-markup parts. Exact per-test split is T1a/T1b work — T0
flags the files so nothing is deleted blind.

### G. Queue produced by T0 (ordering for later lanes)

1. **NEW LANE (before T1b, candidate to merge with s3u-ui): `T1mirror`** — JSON mirrors
   G1/G3/G4/G5 + caller switches G6 + SPA intake pill switch; then T1b's deletions are
   pure. Suggested branch `ui-retirement-t1mirror`.
2. T1a can start immediately after this card section (GET pages/partials/static/JS have
   no G-blockers — the SPA never GETs a classic page route except `/ui` itself).
3. §D R-items decided IN T1a/T1b with the user's KEEP list in hand (default: delete the
   orphan wrappers, keep every service half).

## Lanes (one per fresh session, oldest unchecked wins)

- [x] **T0 — inventory (docs-only).** Enumerate every Jinja template, every classic
      page/fragment/POST route (routes.py/mutations.py/posts.py/sources.py/uploads.py/
      runs.py/gpu.py/users.py/tabs.py), and every fragment test that pins them; mark
      each KEEP vs DELETE against the list above; confirm SPA parity per surface
      (it should be 100% since R5 — any gap is a DELETE-BLOCKER and gets mirrored
      first). Output: this card's T0 section filled in + any mirror gaps queued.
- [x] **T1a — delete classic GET pages + partials — SHIPPED 2026-12-12** (branch
      `ui-retirement-t1a`, commits `d088632`→`fbcc876`, stacked on merged T0 @ `e852bee`,
      **FF-MERGED to `main` @ `fbcc876` + pushed 2026-12-12 (user GO)**. **DEPLOYED
      2026-12-12 03:37 UTC** (user ran `clipwebrestart`; agent sudo stays locked — by
      design): MainPID 4151959 → 64275, journal clean, `/static/htmx.min.js` → 404,
      `/static/auth.js` + `app.css` → 200, `/login` 200, `/` + `/ui` → 303 login gate
      (auth ON), `/api/status` → 401 (route gone; auth answers first). What went: classic `register()` body (8 GET pages),
      `tabs.py`, partial GETs in posts/gpu/users/queue/runs (incl. `/api/status` per §D),
      8 pages + 11 partials, htmx.min.js + 10 classic JS files, dead `_clips_sig`.
      Judgment calls: `GET /` survives as a pure 307→`/ui` (front door, not a page);
      shared reader helpers stay in routes.py (one copy — mirrors consume them);
      slim `base.html` + `_ui.html` survive for error.html only; §D orphans `/fonts/{file}`
      + `POST /api/gpu/power` kept for T1b per card. Tests: NEW lane pins file (10),
      26 pure-classic files deleted, 12 files re-aimed at the `/api/ui` twins per §F.
      Evidence: suite **1676 passed / 1 skipped** (−284 = retired classic pins), ruff +
      ban-guard clean, **CDP 18/18** (front-door 307, SPA shell + #/jobs #/gpu #/posts
      render, API twins 200, designed 404 htmx-free, retired routes 404; only console
      errors = the check's own 404 probes). Findings queued for later lanes:
      **(G7 candidate — T1mirror/S-lane): the SPA has NO download anchors at all** —
      the D2 contract (rendered-clip + source `?download=1` buttons) has no SPA
      counterpart; `test_downloads_d2` anchors died with the classic markup and the
      D1 route pins stay green. **(T1b cleanup): hardening `_GATED_PREFIXES` still
      lists dead families** (`/partials/jobdetail*`, `/partials/jobtabs/`,
      `/candidates/`) + their 3 gate-test rows — harmless (dead prefixes) but sweep
      them with the T1b hardening re-pin.
- [x] **T1mirror — JSON mirrors for the classic POSTs the SPA still calls — SHIPPED
      2026-12-12** (branch `ui-retirement-t1mirror`, session 3y; STANDING MERGE GO —
      the session merged its own clean lane). **G1 + G2 had MOVED to opus-intake lane
      O0** (shipped). Shipped here: **G3** `POST /api/ui/jobs/{id}/run` + `/rerun`
      over the new shared half `runs.submit_run(app, job_id, retry=)` (classic
      `_enqueue` is now a thin wrapper); **G4** `POST /api/ui/jobs/{id}/stop` over
      `runs.stop_run` (one copy of the honest idle/busy texts — `STOP_REQUESTED_MSG`
      / `STOP_IDLE_MSG` constants); **G5** `POST /api/ui/tasks/{id}/cancel` over the
      new shared half `queue.cancel_queued(db, task_id) -> (status, message)`
      (200/404/409, `CANCELLED_MSG`); `runsvc.RunUnknownJob`→404 + `RunBusy`→409
      joined the uimutate path-aware dispatcher (JSON under `/api/ui/*`; the classic
      branch emits `mutations._err` — verified byte-identical to `runs._flash`, and
      pinned). **G6** caller switch: JobsPage delete + run/rerun and ActivityDock
      cancel now call ONLY the mirrors; toasts carry the SERVER-owned message (the
      duplicated client copy is gone). `/api/ui/tasks/` joined
      `hardening._GATED_PREFIXES` (id gate). **G7 download anchors PORTED** (the
      T1a addendum, chosen here): rendered-clip anchor on the job-page clip card +
      the clip editor, source anchor on the studio head — all rendered-gated over
      the D1 `?download=1` route (server-derived filenames). Bonus (justified in
      review): 4 dead "classic page" links removed (Posts/Users/Gpu/ClipPosting —
      routes verified gone since T1a; T1a-amend sweep misses). 19 pins
      `tests/test_ui_retirement_t1mirror_2026_12_12.py` (mirror shapes,
      classic-contract fences, shared-half provenance, SPA drift fences). Suite
      **1727 passed / 1 skipped**, ruff + ban-guard + tsc + build clean, **CDP 6/6**
      (throwaway seeded server: anchors on all 3 surfaces; RUN → mirror → real
      RunQueue → honest stage failure E2E; 390px; console clean). **T1b UNBLOCKED.**
- [x] **T1b — delete classic POST/HTMX routes — SHIPPED 2026-12-12** (branch
      `ui-retirement-t1b`, session 4a; STANDING MERGE GO — the session merged its own
      clean lane). What went: the classic `register()` bodies of **mutations.py** (all
      M9g POSTs + `/fonts/{file}` per §D), **posts.py** (post/retry/cancel), **runs.py**
      (run/rerun/stop/gate-override/asr-override/reselect — `/api/shutdown` is the ONLY
      surviving route of the lane, KEEP list), **sources.py** (`POST /jobs/new`),
      **uploads.py** (`POST /jobs/upload` — the S3U blocker was already cleared: O0/O1
      mirrors shipped), **users.py** (add/role/remove; `_guard`/`_conn` survive for the
      mirrors), **queue.py** (`POST /tasks/{id}/cancel`), **gpu.py** (classic
      `POST /api/gpu/power` — §D decision: wrapper deleted, `apply_power_limit` half +
      `/api/ui/gpu/power` mirror kept, exactly the card's recommendation). Templates
      `partials/batch_diff.html` + `partials/usertable.html` deleted. **JSON-only error
      dispatch**: uimutate + uiintake dispatchers lost their classic branch (there is
      exactly one response shape left — `{"error": text}` under any path); app.py's
      `install_error_pages` dropped the HX-Request flash-fragment branch. **Hardening
      re-pin (§D sweep)**: `_GATED_PREFIXES` = the 3 live `/api/ui` families only;
      `id_path_allowed` checks `segs[3:]`. §F surgery: 20 test files re-aimed at the
      `/api/ui` mirrors (NOT deleted — service behavior keeps a pin: the m9g validation
      texts, lock 409s, batch two-phase, undo snapshot all still pinned through the
      JSON surface); the 3 T1mirror classic-flash-parity pins flipped to
      classic-route-is-gone assertions. NEW pins: `tests/test_ui_retirement_t1b_2026_12_12.py`
      (40). §D orphan verdicts recorded: `/fonts/{file}` DELETED (card recommended it;
      the SPA never consumed it — the m9g font test re-aimed to "route gone + no
      traversal"). Evidence: suite **1767 passed / 1 skipped**, ruff + ban-guard + tsc
      clean, **CDP smoke 8/8** (throwaway server: SPA boots against the surgery'd
      server, classic `/jobs/new` + `/clips/{id}/approve` 404 live, mirror JSON 422 +
      server-owned toast render, 390px sw==cw, console clean). Pre-landing review:
      Standards 0 hard / 4 judgement (all documented below); Spec 0 missing / 0 creep.
      **Findings for T2 (living docs)**: (1) `authsec._flash` + its `hx-request` branch
      are htmx-era dead weight — authsec is KEEP-list, untouched here; (2) `static/app.css`
      + `static/auth.js` still carry htmx CSS/listeners (served by the kept login/error
      pages, inert) — sweep candidate; (3) `/api/shutdown` still answers the flash
      fragment + `HX-Retarget` header (KEEP-list route, contract pinned by
      test_web_controls — reshape only if an exit-control lane lands). NOTE: a stale
      O2-session throwaway server was found squatting on :8491 during the CDP smoke
      (killed) — first probe ran against it; rerun clean.
- [ ] **T2 — fix-as-we-go list (user: "we will fix things as we go").** Seed items:
      (a) **source-stage audio — SHIPPED 2026-12-12 (session 4b, loop lane A2,
      branch `ui-retirement-t2audio`, standing merge GO).** Dated spec decision
      **D-T2A-1** in `docs/spec/pipeline.md` (committed BEFORE any code — the
      card demanded it): **player-side synced `<audio>` from `audio.wav`; M1
      UNCHANGED** (`make_proxy` keeps `-an`; no re-ingest). Implementation:
      studio envelope `GET /api/ui/jobs/{id}/studio` gains additive `audio_url`
      (`/media` route, null when absent — zero-is-valid); `VideoPreview`
      gains an OPTIONAL `audioSrc` → hidden companion `<audio data-role="source-audio">`
      glued to the video clock (snap on play/seeked, playbackRate mirrored,
      drift-resnap >0.25 s on `timeupdate` — event-driven, no rAF); R3 editor
      untouched (rendered clips carry burned-in audio). Honest note recorded in
      the spec: `audio.wav` is the 16kHz-mono ANALYSIS extraction — audible
      preview, NOT hi-fi (the source download anchor remains the full-quality
      path; hi-fi in-player would be a NEW spec decision). Rejected alternatives
      (audio-in-proxy = M1 contract change + re-ingest of every job;
      source-stream = lifetime/bandwidth coupling) recorded in D-T2A-1 so they
      are not relitigated without cause. Evidence: 8 pins
      `tests/test_ui_retirement_t2audio_2026_12_12.py` (red-first 5 failed),
      suite **1775/1**, ruff + ban-guard + tsc + build clean, **CDP 12/12** on a
      throwaway server + REAL ingested job (real ffmpeg video+sine audio; audio
      plays/glues to the clock/seek-snaps/pause-propagates/survives stage
      switches; console clean). One cross-lane catch: the O1 allowlist-drift pin
      flagged the literal "mp4" in a NEW VideoPreview comment (scanner-trap
      lesson, 4th recurrence — comments count). Original investigation notes:
      DIAGNOSED 2026-12-12: the studio player is silent BY M1 DESIGN
      (`adapters/media.py make_proxy` uses `-an`; audio lives in the separate
      `audio.wav`). Options to investigate (senior-debugging first):
      player-side synced `<audio>` from audio.wav vs a spec decision to put audio in
      the proxy (M1 is COMPLETE → dated spec entry REQUIRED before any change);
      (a2) **REMOVE THE AUTO-BURNED TITLE OVER HOOK CLIPS — SHIPPED 2026-12-12
      (session 4c, loop lane A3, branch `ui-retirement-t2hook`, standing merge
      GO).** User-confirmed ("that title above the clips … I also want gone …
      handled by the user at studio time"). Dated spec decision **M7i-1** in
      `docs/spec/m7.md` committed FIRST (old Hook style/event values +
      `HOOK_FONT_SIZE` + `hook_overlay_duration` consumption recorded as
      superseded; pipeline.md stage summary struck through). Implementation:
      `captions.words_to_ass` emits NO Hook style line and NO Hook Dialogue
      event for ANY `FormatPreset`; `plan.hook_overlay` STAYS as metadata
      data (contracts/QC/envelope/`api.ts` untouched — S5 is the opt-in);
      `cfg.clips.hook_overlay_duration` KEPT but no longer consumed
      (documented in config.py + config.yaml). NOT a silent config flip.
      **Mid-lane discovery (living docs):** the m9-11 `hook_enabled` /
      `burn_in="captions_only"` hook-drop filter in `rerender._ass_text` is
      now a NO-OP (no hook lines to drop) — kept as defensive code,
      documented in M7i-1 + re-aimed test comments. Pins: 7 new
      `tests/test_ui_retirement_t2hook_2026_12_12.py` (red-first), 5 files
      re-aimed (test_captions, test_caption_landscape_c1 — the FROZEN tiktok
      snapshot loses its 2 hook lines BY DECISION, test_ui_r3 round-trip,
      test_render_stage "Hook text" ABSENT, test_m9e_rerender). **Render
      assay (M7g pattern, CPU ffmpeg+libass):** NEW top band 0 px vs
      hand-crafted legacy control 35,500 px; caption band identical
      (2,030 px both — karaoke intact). Evidence: suite **1781/1**, ruff +
      ban-guard + tsc clean; review 0 hard / 2 judgement (dead m9-11
      filter kept+documented; `_events` test-helper duplication per lane-file
      pattern). Stale on-disk `captions.ass` files keep their hook events
      until the next render/rerender (parser stays legacy-tolerant on
      purpose). Original identification notes kept below:
      Identified: the M5/M7 **hook overlay** —
      `captions.build_ass_document` emits a separate top style + events for the
      first `cfg.clips.hook_overlay_duration` s whenever `plan.hook_overlay` is
      non-empty. Scope: stop AUTO-burning it (the metadata field may stay as data —
      a future studio text/caption lane, S5, is where the user opts IN). Shipped
      behavior → dated spec decision in `docs/spec/m7.md` FIRST (old values
      recorded), then the change + the M7 render assay (burn ASS on a solid frame,
      eyeball: no hook line) + QC-surface pins that reference the hook (grep
      templates/tests before deleting anything). NOT a silent config flip.
      (b) **SSD write discipline — SHIPPED 2026-12-12 (session 4d, loop lane A4,
      branch `ui-retirement-t2ssd`, docs-only, standing merge GO). VERDICT:
      NO ACTION — no real NVMe wear; the TMPDIR-style knob is NOT built** (the
      card's decision rule: route upload spooling to the data root ONLY IF the
      audit shows real NVMe wear). Audit evidence (all probed on the host,
      2026-12-12):
      - **Topology confirmed:** `/` + `/tmp` = `nvme0n1p2` (931.5G NVMe, 22%
        used); data root `/mnt/rai-storage` = `/dev/sda1` (1.8T, ROTA=1 — HDD).
      - **Every clipper production write already lands on the HDD:** SQLite DB +
        WAL (`clipper.db`), job artifacts, sources downloads, `run/web.log`,
        `run/audit.log` (11 KB total), all locks — under
        `/mnt/rai-storage/clips`. The atomic-write helpers
        (`adapters/assets.py::write_job_overrides`, `adapters/qc.py::_write_atomic`)
        both `mkstemp(dir=<job dir>)` — temp files never leave the data root.
        yt-dlp writes straight to `sources.dir` (no temp leg).
      - **The one NVMe leg that EXISTS (mechanism confirmed):** Starlette 1.10
        `MultiPartParser` spools any uploaded file >1 MB via
        `SpooledTemporaryFile(max_size=1MB)` → default tempdir → `/tmp` (NVMe);
        `uploads.submit_upload` then chunk-copies it to the sources root (HDD) —
        a full double write per upload. PROBE-VERIFIED: the rolled spool file
        lands in `/tmp` (`/proc/self/fd` readlink), AND
        `tempfile.tempdir = <dir>` DOES redirect it (verified on this host's
        Python 3.11) — so the future one-line fix, IF ever needed, is proven:
        point `tempfile.tempdir` (or TMPDIR for the service) at a clipper-managed
        dir on the data root at app start.
      - **Why that is NOT real wear:** the upload lane has NEVER been used in
        prod (sources dir contains only yt-dlp downloads — zero `upload_*`
        files; the lane isn't even live until the pending `clipwebrestart`).
        Cap is 4 GB/upload (`sources.upload_max_mb`); even a heavy future habit
        (~20 uploads/week × 4 GB worst case ≈ 4 TB/yr) is ≈0.7% of a typical
        1 TB consumer TLC drive's ~600 TBW rating. URL intake (the actually-used
        path) never touches `/tmp` at all.
      - **journald:** persistent journal lives on NVMe (`/var/log/journal`,
        225 MB TOTAL for ALL services since boot) and `clipper-web.service`
        logs there via systemd. System-wide, root-owned unit config — out of
        lane scope (no sudo), and 225 MB over ~2 months is noise, not wear.
        RECORDED, not acted on.
      - **/tmp contents (2.9G):** all dev/agent artifacts (bench scripts,
        `p3proof` 1.7G, `pytest-of-rbilal` 204M, gstack 147M) — NOT clipper
        runtime writes. Cleanup candidates for the user/agent, but deleting
        them is not this lane's call (never delete user work unasked).
      - **~/.cache** (NVMe home): 1.1G, dominated by the one-time HuggingFace
        model cache — written once, not a hot path.
      - **Conclusion recorded honestly:** clipper's production footprint on the
        NVMe is currently ≈0 (journal log lines only, MBs/month). The card's
        conditional knob stays UNBUILT by design; if upload usage ever makes the
        double-write worth removing, the probe-verified `tempfile.tempdir`
        one-liner above is the lane. (c) whatever the user finds after the
      restart (S3 gallery / GPU monitor / upload backend are all still unviewed in
      prod).
      (d) **T1b carry-over (2026-12-12)**: sweep the htmx-era remnants in
      `static/app.css` (`button.htmx-requesting` etc.) + `static/auth.js` (htmx event
      listeners) + the dead `hx-request` branch / `_flash` fragment builder in
      `authsec.py` (authsec is KEEP-list — needs the user's explicit OK for even a
      dead-branch deletion); optionally reshape `/api/shutdown`'s flash response once
      its contract can change.
- [x] **T3 — video-behind-the-glass effect — SHIPPED 2026-12-12 (session 4e,
      lane A5, branch `ui-retirement-t3`, standing merge GO).** Ambient proxy
      video plays behind the studio glass (`StudioAmbient.tsx`, fixed `-z-20`
      below the S1 washes, muted/looped, `bg-env/60` dim veil, same proxy URL
      as the player — one media resource). **PERF GATE RUN FIRST, as the card
      demands** — decision **D-T3-1** (dated) in `docs/spec/liquid-glass.md`:
      measured on the project's headless-chromium harness (software
      rasterizer = conservative proxy for the 2080S box + phone; real iPhone
      Safari is unverifiable from this host, recorded honestly).
      **NO-GO: full-screen CSS blur over the animating video** (14 fps,
      median 66.7 ms @1920×1080; test-fenced against reintroduction).
      **GO: no-CSS-blur recipe** — worst measured profile 52 fps @1080p,
      60 fps @390px under 6× CPU throttle; the ≤2-stacked-blur guard held
      with the full shipped chrome stack. The card's fallback semantics
      survive as the a11y mode: `prefers-reduced-motion` / hidden tab rests
      the video on its first frame (the static-poster look, by policy).
      Studio-only scope + 3 flagged judgements recorded in D-T3-1.
      Evidence: 8 pins `tests/test_ui_retirement_t3_2026_12_12.py` (red-first),
      suite **1789/1**, ruff + ban-guard + tsc + build clean, **CDP 12/12** on
      a seeded throwaway server with a REAL proxy (plays/muted/z-order/one-
      media-resource/click-through/stage-switch-survival/reduced-motion
      pause+resume/390px/console-clean). Viewing needs `clipwebrestart`
      (user-managed).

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
- [x] T0 inventory (2026-12-12, session 3t — §A–§G filled; 6 SPA→classic POST gaps G1–G6 found; new `T1mirror` lane queued)
- [x] T1a classic GET pages (SHIPPED 2026-12-12 session 3u — status list was stale; the §Lanes row carried it)
- [x] T1mirror JSON mirrors + caller switch + G7 anchors (SHIPPED 2026-12-12 session 3y)
- [x] T1b classic POST routes (SHIPPED 2026-12-12 session 4a — classic mutation surface DELETED; JSON mirrors are the only surface)
- [ ] T2 fix-as-we-go — **item (a) audio SHIPPED 2026-12-12 (session 4b, D-T2A-1)**; **item (a2) hook-overlay removal SHIPPED 2026-12-12 (session 4c, lane A3, M7i-1)**; **item (b) SSD audit SHIPPED 2026-12-12 (session 4d, lane A4 — verdict NO ACTION, knob unbuilt by the card's own rule)**; (c) user findings, (d) htmx remnants remain
- [x] T3 video-behind-glass (SHIPPED 2026-12-12 session 4e, lane A5 — perf gate run first: D-T3-1; blur recipe NO-GO + test-fenced, no-blur recipe GO; reduced-motion = poster mode)