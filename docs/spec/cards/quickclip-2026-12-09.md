# Quick-clip card — 2026-12-09: duration bounds, friction-free selection, quick mode, format presets, knob feedback

Date: 2026-12-09. Status: **APPROVED — user gave all three decisions** (verbatim):
*"yes sentence boundary is fine but min 30s roughly, quick mode captions should be
selectable yes or no, square sure we can add but changing these things should be
quick and painless"*

Origin: user feedback on the redesign — *"registry editor i still have to give a
reason and thats enforced to force select a clip, and i also want a mode that would
just split up a youtube video itself into clips and render just those … we might
want to clip just the entire landscape video itself or have it in a tiktok clip
form … there needs to be some sort of customizability with the layouts we can give
it which will automatically configure those things … i dont want 15 second clips
they should be 30 seconds and above min, increase the max length to 3 mins … when
it comes to adjusting the knobs and everything is not intuitive at all to what is
changing that need a serious redesign as well."*

## 1. Evidence map (where each constraint lives today)

| Concern | Code | Today |
|---|---|---|
| Duration bounds | `cuts.py` `MIN_CLIP_S=15.0` / `MAX_CLIP_S=75.0` | Hard constants; enforced in `refine_cut`, `overrides.effective_cut` (force-select/trim/rerender validation). `config.py` `ClipsConfig.min_duration/max_duration` exist but are **not wired** to cuts. |
| Candidate windows | `candidates.py::_build_windows` | Keeps only `15.0 <= dur <= 75.0` windows. |
| Force-select friction | `mutations.py` POST `/jobs/{job}/force-select/{cand}` + `partials/jobregistry.html` | Empty reason → 422; template `required`; inline text input per row. |
| Pipeline shape | `worker_plan.py::STAGE_PLAN` | prep → transcribe → analyze → candidates → scoring → selection → clip_plans → layout → render. No bypass. |
| Output format | `layouts.py::ASPECT=9/16`, `adapters/render.py` (1080×1920 hardwired, `_CENTER_CROP_VF` 9:16) | Portrait only; no landscape/square path. |
| Knob feedback | `mutations.js` knobs + ghost marker; `rerender.preview_frame` | No live visual feedback; user must rerender to see effect. |

## 2. Lanes (one at a time; each lane's DoD = suite + ruff + browser pass where UI)

### Q1 — Duration bounds 30s min / 180s max
- `cuts.py`: `MIN_CLIP_S = 30.0`, `MAX_CLIP_S = 180.0`.
- `candidates.py::_build_windows`: window bounds follow the constants (not literals).
- `config.py`: `min_duration=30.0`, `max_duration=180.0` (keep as documented mirror; note in docstring that cuts.py owns enforcement).
- Existing clips (15–75s) stay valid — validation fires only on NEW cuts; old clips remain editable/re-renderable. **No migration.**
- Update the ~24 test files that pin 15/75 — this is a deliberate contract change (user directive), so tests follow the product, with a card-reference comment in each touched test's docstring.
- Verify: full suite + ruff + real-data smoke (job page loads, existing clip detail 200).

**✅ DONE 2026-12-09** — 1418 passed, 1 deselected; ruff clean; prod restarted (active); real-data smoke: `/`, job page, clip page, `/partials/joblist` all 200 against the live prod DB.
- `cuts.py` owns the bounds (`MIN_CLIP_S=30.0`, `MAX_CLIP_S=180.0`); `candidates.py` imports them; `config.py` mirrors with a docstring note.
- **Grandfathering (added during verification — real prod break found):** `effective_cut(plan, *, legacy_ok=False)`; a plan whose ORIGINAL window was already <30s keeps the old `LEGACY_MIN_CLIP_S=15.0` floor for display/edit/rerender. Read routes (`routes.py` ×2), `rerender.py` ×2 and `qc_edits.py` ×6 pass `legacy_ok=True`; force-select/new cuts stay strict. 4 new tests in `test_m9b_resolution.py`.
- **Latent bug fixed:** `routes.py` caught `ValueError` around `effective_cut`, but `CutError` is a plain `Exception` — invalid cuts would 500 the page instead of showing `effective_error`. Now caught properly.
- Test-fixture rescale (synthetic corpora widened so windows clear the 30s floor): `test_cuts`, `test_candidates` (+ regenerated `fixtures/m4/candidates.json` golden), `test_m9b/d/e/f/g`, `test_selection_stage` & `test_clip_plans_stage` (7-sentence/34s windows, 40-sentence corpora), `test_select_job_script`, `test_redesign_r1`.

### Q2 — Force-select without the ritual
- Registry row: plain **"make clip"** button, one click → clip created.
- Reason becomes OPTIONAL server-side (default `"manual pick"`); audit column keeps whatever was typed. 422 on empty reason REMOVED (test updated).
- Template: inline form collapses to a button (+ optional details/textarea for a reason if the user wants one).
- DOM contract: mutations.js untouched (form posts via HTMX, `hx-swap="none"` + redirect pattern kept).
- Verify: suite + ruff + CDP click-through on a real job's registry tab.

**✅ DONE 2026-12-09** — 1418 passed, 1 deselected; ruff clean; prod restarted (active).
- `mutations.py`: empty reason no longer 422s — defaults to `"manual pick"`.
- `jobregistry.html`: one-click **make clip** button; optional reason behind a `<details class="forcesel-why">` toggle (no `required`, no JS needed).
- `qc_actions.force_select` now validates with `legacy_ok=True`: a forced clip inherits the candidate window, so pre-Q1 jobs (15–30s candidates) can still be force-selected — found via the CDP pass (real prod job 269d… returned "too short: 18.140s < 30.0s"). Tests re-pinned to the 15s legacy floor.
- `app.css`: `.forcesel-why` styles (summary cursor, open layout).
- CDP click-through (`/tmp/q2_check.js`, smoke server :8015 on a /tmp DB copy, CDP :9340): **14/14 PASS** — button label/visibility, reason collapsed by default (`checkVisibility`), one-click POST 200 + `HX-Redirect`, registry re-render, toggle opens, 0 JS exceptions. Torn down after.

### Q3 — Quick mode ("just split it")
- Job-level option at creation: **mode = smart | quick** (default smart; existing jobs unchanged → models contract addition with default, backward compatible).
- Quick pipeline: prep → transcribe → analyze → **quick_split** (NEW stage: sentence-boundary chunks, each ≥30s target / ≤180s hard, sentences never split) → clip_plans (deterministic, no LLM) → layout → render. Skips candidates/scoring/selection entirely.
- `quick_split` rules: greedy pack consecutive sentences until ≥30s (or end of speech run); if a run exceeds 180s, cut at the sentence boundary nearest 120–180s; sub-30s tail merges with previous chunk unless it would exceed 180s.
- Captions: **selectable yes/no at creation** (user decision) — stored on the job; render stage honors it in quick mode.
- Worker plan: mode-aware `STAGE_PLAN` (worker_plan.py stays PURE; plan function takes mode).
- New-job form: mode radio + caption toggle; jobs list shows a quick/smart badge.
- Verify: suite + ruff + real-data smoke; synthetic end-to-end quick job in a /tmp data dir (no GPU spend beyond one short source if available; else stage-level unit tests).

**✅ DONE 2026-12-09 (Q3)**
- **Pure core** `src/clipper/quick_split.py`: greedy sentence packing — close at the first boundary ≥120 s (never past the 180 s cap), long silences (>3 s) end a run, sub-30 s tails merge into the previous chunk when the merged span ≤180 s else drop; un-splittable over-cap sentences never emit.
- **New stage** `src/clipper/stages/quick_split.py`: reads `sentences.json`, writes `candidates.json` + `selection.json` (all windows `selected`, refined cut = packed boundaries) + upserts `candidates` rows — the UNCHANGED `clip_plans` stage consumes them (`_load_plans_inputs` accepts directly). Zero windows = valid success.
- **Mode-aware plan**: `worker_plan.QUICK_STAGE_PLAN` (prep→transcribe→analyze→**quick_split**→clip_plans→layout→render) + `plan_for(mode)` + `ALL_STAGE_SPECS`; `worker.run_job` picks the plan from `jobs.mode`; `_runners_for` validates per plan. Smart jobs byte-identical behaviour.
- **DB migration v6** (additive): `jobs.mode TEXT DEFAULT 'smart'`, `jobs.captions INTEGER DEFAULT 1` — every pre-Q3 job reads back smart/captions-on. `create_job`/`run_ingest`/`download_and_ingest` gained defaulted `mode`/`captions` kwargs; re-submitting known content updates mode/captions.
- **Captions off honored at render**: `stages/render.py` reads `jobs.captions`; when 0 the ASS is header-only (same drop mechanism as `burn_in=none`). Missing column/row ⇒ captions on (backward compatible).
- **clip_plans runner**: quick jobs run with `client=None` — managed Ollama is never entered.
- **UI**: new-job form gains Mode (Smart/Quick radio) + Captions (burn in/none) via `partials/newjob_mode.html` (both form copies, zero JS); jobs list shows a `quick` badge (`.badge.mode-quick`, accent); job-page stepper + `clipper status` are mode-aware (`_stage_rows`/`plan_for`).
- **Model contract**: `Job.mode: Literal["smart","quick"] = "smart"`, `Job.captions: bool = True` (additive defaults).
- **Fixed while building**: worker run-close bug (closed runs used to SKIP remaining sentences), tail-merge tested wrong span, `EXPECT_VERSION` pin bumped to 6, runner-map tests re-pinned to the union of both plans.
- **Verified**: `pytest tests -q -m "not gpu"` → **1440 passed** (22 new in `tests/test_quickclip_q3_2026_12_09.py`); `ruff check src tests scripts` clean; prod restarted + real-data smoke (migration v6 applied to the live DB, jobs list + job page 200).

### Q4 — Format presets (tiktok / landscape / square)
- New model contract: `FormatPreset(StrEnum)`: `tiktok` (9:16, 1080×1920), `landscape` (16:9, 1920×1080), `square` (1:1, 1080×1080).
- Preset auto-configures: output dims, crop/aspect math (layouts.py aspect becomes per-preset, not a module constant), caption band placement (bottom band tiktok; lower-third landscape; center-safe square).
- **User decision honored — "changing these things should be quick and painless"**: preset is changeable per JOB (settings tab dropdown) AND per CLIP (editor, Style & layout section) — change → existing rerender path handles the rest; no new mutation family, reuses `/clips/{id}/rerender` dirty-set machinery.
- Render adapter: second geometry path (source-fit scale, no portrait crop) for landscape/square; face-crop layouts keep working inside the new aspect.
- Verify: suite + ruff + CDP render of one clip per preset at 3 widths + real ffmpeg smoke render of a short clip in landscape (GPU lane, gated).

**✅ DONE 2026-12-09 (Q4)** — 1478 passed, 1 deselected; ruff clean; prod restarted (active), live DB at schema v7; CDP **27/27 PASS** at 1600/1280/820 + 0 JS errors; real-data e2e render verified.
- **Contract** `FormatPreset(StrEnum)` in `models/__init__.py`: `dims` (1080×1920 / 1920×1080 / 1080×1080), `rational`, `aspect`; additive `ClipPlan.format` + `Job.format`, both default `tiktok` → every pre-Q4 artifact reads back tiktok and renders byte-identical.
- **Geometry** `layouts.py`: `_center_window`/`_track_window`/`_build_face_track` generalized to `(aw, ah)`; pan axis follows the constrained axis (full-height window pans x — tiktok unchanged; full-width window pans y with the same EMA/dead-zone/velocity law); `build_tracks(aspect=…)`; golden tiktok values pinned by tests.
- **Render** `adapters/render.py`: non-tiktok overrides dims; center_crop becomes **fit+pad** (`scale=W:H:force_original_aspect_ratio=decrease,pad=…:color=black`) — landscape shows the whole source, no portrait crop; a forced band layout (split_screen/facecam) degrades to center_crop with a loud warning (safety net); tiktok command byte-identical.
- **Captions** `captions.py`: PlayRes = preset dims; type/margins scale by `s = min(px/1080, py/1920)` so text never swallows a 16:9 or 1:1 frame; tiktok keeps s = 1 (byte-identical ASS).
- **Layout stage**: passes `fmt.rational`; artifact records `format`; **`_all_layouts_valid` treats a format-mismatched artifact as STALE** → rerender after a format change actually rebuilds geometry (found on real data: first attempt no-oped and kept tiktok keys).
- **DB migration v7** (additive): `jobs.format TEXT DEFAULT 'tiktok'` + `update_job_format`; pre-v7 DBs handled defensively everywhere (`SELECT niche, format` try/except, `.get("format") or "tiktok"`).
- **Per-clip + per-job change, quick and painless**: `/clips/{id}/layout` gained an optional `fmt` step; new `POST /jobs/{job_id}/format` with optional **restamp** checkbox (restamps every clip of the job); format rides the EXISTING `"layout"` dirty token (`overrides.dirty_set`) → reuses the whole rerender machinery, zero new mutation families; editor gains a format `knobSelect`; settings tab gains a Format section; joblist shows a badge for non-tiktok jobs.
- **Real-data e2e** (5.2 GB /tmp copy of prod, torn down): `set_clip_format(…landscape)` → `rerender --relayout` → layout.json `format: landscape`, first key `x:0 y:0 w:1920 h:1080` (full frame), `final.mp4` **1920×1080**, `captions.ass` PlayRes 1920×1080, 30 Dialogue lines intact, old render preserved as `final.v1.mp4`. Untouched tiktok clip re-rendered byte-identical shape (1080×1920, PlayRes 1080×1920, same keys).
- **Tests**: 39 new in `tests/test_quickclip_q4_2026_12_09.py` (dims/goldens/pan-axis/fit+pad/captions/migration v7/stale-format rebuild/dirty_set/web surfaces).

### Q5 — Knob feedback (the "serious redesign" of the editor)
- Every knob shows its effect BEFORE commit: preview thumbnail strip that re-renders on change-debounce (builds on `rerender.preview_frame`), caption knobs get a live text mock, layout knobs get a mini aspect diagram.
- Plain-what-changes hint per knob (one line, user voice, not jargon).
- Grouping: "Look" (captions/fonts/colors) vs "Motion" (layout/follow) vs "Cut" (trim) — accordion sections already exist (R4); re-label + regroup.
- Verify: suite + ruff + CDP: knob change → preview request fired, mock updates, 0 console errors.

**✅ DONE 2026-12-09 (Q5)** — 1491 passed, 1 deselected; ruff clean; prod restarted (active); CDP **22/22 + 5/5** (real save → real ffmpeg burn) on a throwaway /tmp copy, torn down.
- **Plain-language knobs**: `KNOB_WHAT` map (25 keys) + human labels (`margin_v` → "bottom margin", `score_threshold` → "face confidence"…); every knob renders a one-line `.knob-what` under its head (clip editor AND batch panel). The KEY stays the API — labels/what are display-only.
- **Grouping by intent**: Trim → **Cut** ("drag the handles"), Caption knobs → **Look — captions, font, colours**, Style & layout → **Motion & shape — output format, camera follow**. Forms/payloads untouched (server contract intact).
- **STALE-GATE FIX (real bug)**: the trim warning still enforced the pre-Q1 **15–75 s** gate (`len < 15 || len > 75`) — now 30/180, matching `cuts.py`.
- **Tier-1 stage IS the live mock**: every caption knob changes the sample in place (size, margins, safe areas, max_words rebuilds the sample, max_line_chars/max_lines wrap/height, outline → text-stroke, shadow blur, colours, bold/karaoke weight, karaoke lights a word in the highlight colour); `enabled=false` / `burn_in=none` show explicit off states; **the format knob reshapes the stage** (fmt-tiktok/landscape/square → 9:16, 16:9, 1:1 — the mini aspect diagram); inherit (×reset) falls back to the RESOLVED value (old code kept the last override's style).
- **Auto tier-2 burn (one per SAVE, never per keystroke)**: a successful caption/layout save queues a one-shot `sessionStorage` flag; the save's HX-Redirect refreshes the page and the fresh page burns one real frame and injects a cache-busted `.tier2fig` — gated on preview availability, failure never blocks the save.
- **TWO REAL BUGS found by the e2e and fixed**:
  1. **htmx 1.9.12 never sets `detail.successful` on `htmx:afterRequest`** — the dirty-dot-clear listener (2026-12-07) was dead code since it shipped. Success now read from `xhr.status`.
  2. **`preview_command` had no `-y`** — ffmpeg stopped at the interactive "Overwrite? [y/N]" prompt, so EVERY tier-2 burn after the first failed. Added `-y -hide_banner -loglevel error` (matches every other command in the adapter); golden test updated with the reason.
- **Tests**: 14 new in `tests/test_quickclip_q5_2026_12_09.py` (what-line coverage of every knob key, grouping, 30–180 gate, live-mock wiring, redirect-survival flag, contract intact).

### Q6 — Concurrency: a real task queue ✅ BUILT 2026-12-09 (user: *"robust if we are trying to do multiple things at once such as delete a clip or render something or start downloading a yt video and rerendering something else, everything should be able to run either need a queue system or something else"*)

**Shipped**: db migration v8 (`tasks` table + `progress` column, helpers
create/claim/finish/cancel/dedupe/list/reconcile); `web/queue.py`
`TaskQueue` — ONE supervisor thread (GPU safety by construction),
durable in sqlite (queued tasks survive a web restart; tasks stranded
`running` reconcile to `failed` at startup); `POST /jobs/new` and
`POST /clips/{id}/rerender` now VALIDATE → ENQUEUE → instant redirect
(the old shape blocked the event loop for the whole download/rerender
and 409'd on any lock contention — tasks now WAIT for worker.lock);
rerender dedupes per clip (409); yt-dlp progress hook → whole percents →
`tasks.progress` → tray shows "running · 42%"; Activity tray
(`GET /partials/tasks`, polled from base.html on every page, plain-text
`data-sig` so livepoll's gate cancels idle swaps — the JSON sig variant
was broken by Jinja `&#34;` escaping, found by the CDP check); cancel
route (queued only — never kill mid-ffmpeg by click); `/tasks/` added to
the hardening id gate. Pipeline runs keep the M12 RunQueue (STOP
semantics intact). Suite **1516 passed** (24 new Q6 tests, m11/q3/q4
route tests rewired to the enqueued contract, m12 freshness test scoped
to the joblist element); ruff clean; **CDP 14/14**; prod restarted on
schema v8, live pages 200 + tray present, enqueue/cancel round-trip
verified, no residue.

**Evidence — today's model (all verified in code):**
1. `POST /jobs/new` runs `download_and_ingest` (yt-dlp, minutes) INSIDE the async request handler (`web/sources.py:61`) — blocks the event loop; the whole dashboard freezes during a download.
2. `runsvc.RunQueue` — max 1 in-flight + 1 pending (`_queue.Queue(maxsize=1)`); everything else → `RunBusy` 409.
3. Rerender runs in-request under `worker.lock` (minutes of ffmpeg) — contends with pipeline runs; request hangs.
4. Fast QC writes (approve/reject/delete/trim/force-select) serialize under `worker.lock` too.

**Design (persistent task queue, no new dependencies):**
- New DB table `tasks(task_id, kind, payload_json, state, error, created_at, updated_at)` — kinds: `download`, `run`, `rerender`, `post` (posts keep their existing outbox lane; migration only lists them).
- `web/queue.py` lane file: `TaskQueue` — supervisor thread in the web process drains a FIFO; `download` tasks run CONCURRENTLY with GPU tasks (network-bound vs GPU-bound); `run`/`rerender` serialize under the existing `worker.lock` (GPU is the scarcest resource — one at a time is correct, but they QUEUE instead of 409).
- Routes become enqueue-and-redirect: `POST /jobs/new` → task + job row in `downloading` state (new Job state or task-linked); rerender route → `rerender` task; job run → replaces `RunQueue` (queue depth N, no more RunBusy 409 — the button just adds to the queue).
- Persistence: tasks survive `clipper web` restarts (DB-backed); a `downloading`/`running` task whose process died is reconciled at startup (same pattern as `reconcile_orphaned_runs`).
- UI: "Activity" tray on every page (existing `#flash`/toast region promoted): queued/running/failed tasks with kind + target + cancel where safe; polled with the existing livepoll `data-sig` pattern. Job list shows queue position for queued jobs.
- Delete/approve/reject stay synchronous (fast DB writes, no ffmpeg) — but move OFF `worker.lock` where they don't need it (evidence: they don't touch media).
- GPU-safety invariant: never two ffmpeg GPU encodes at once; never a render while its own job's pipeline runs (same-clip guard).
- Verify: suite + ruff + CDP (start download + rerender + run concurrently on /tmp data, watch Activity tray, restart web mid-task, confirm reconcile) + real-data smoke.

Sizing: ~400-500 lines. Biggest lane on the card; schedule after Q2/Q3 unless user reprioritizes.

## 3. Rules (standing, from project + redesign card)
- Contracts only in `src/clipper/models/`; I/O through `adapters/`; NO new dependencies.
- Frozen GET routes untouched; additions via lane files / new POSTs only.
- mutations.js DOM contract (`#edit`, `#clips`, `#edit-forms`, `#css-stage`, `#batch*`) moves intact.
- Runway tokens only; motion ≤150ms; reduced-motion respected.
- Production service + prod DB untouched by verification; /tmp data dirs for E2E.
- BLOCKED.md after 3 failed attempts on any lane.

## 4. Order & status
| Lane | Status |
|---|---|
| Q1 duration bounds | ✅ DONE 2026-12-09 |
| Q2 friction-free select | ✅ DONE 2026-12-09 |
| Q3 quick mode | ✅ DONE 2026-12-09 |
| Q4 format presets | ✅ DONE 2026-12-09 |
| Q5 knob feedback | ✅ DONE 2026-12-09 |
| Q6 task queue / concurrency | ✅ DONE 2026-12-09 |
## 5. SUPERSEDED (2026-12-18)

Q1's duration VALIDATION fence (30–180 s, `MIN_CLIP_S`/`MAX_CLIP_S` +
`LEGACY_MIN_CLIP_S` grandfathering) is DEAD per the 2026-12-18 user
directive ("clips of ANY length") — `docs/spec/clipflow-audit-2026-12-18.md`
D-CF-0a, executed by lane CF-1 (card
`clip-flow-simplify-2026-12-18.md`, decisions D-CF-1-1…7; milestone
decision `docs/spec/m5.md` D-M5-CF1-1). The constants survive as
quick_split/candidate windowing POLICY only (Q3 chunking behaviour
byte-identical); the client gate mirrors (clip-editor `gate` blob,
`lib/manualclip.ts` 30–180 verdict law) are removed with the fence.
