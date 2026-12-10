# Card — iPhone-friendly downloads + persistent GPU history (2026-12-10)

Status: **DEPLOYED 2026-12-10** (branch `downloads-gpuhist-2026-12-10`, ff `2ee2f4a..33773f2`, user restart — MainPID 2269014 → 2310657). D1 `2d89da9`, D2 `87b9710`, G1 `f4f692d`, G2 `f917b7d`; suite **1640 passed / 1 deselected**, ruff clean. Live probes vs prod data: real headers `…Impressions...-clip01.mp4` / `…-source.mp4` with Range coexisting; Playwright — after reload **all 13 sparklines draw 4 points on the FIRST poll** (3 accumulated pre-reload: history survived, zero-reset dead), buttons 40px/visible/href-pinned at 1600px and 390px, overlap detector 0 on /gpu.
Origin: user feedback 2026-12-10 (post ui-polish deploy):
1. "we dont have a good way to download the videos on iphone … while ensuring no attack surfaces"
2. "lets be able to download the source as well"
3. "clean buttons"
4. "gpu logging is stuck at 0% for utilization and seems to refresh the entire set of data — keep a ring buffer of the last ~30s; suggest what makes the most sense for consistent logging that doesn't reset on refresh or tab switch"

## Diagnosis (recorded so the next session doesn't re-litigate)

### Downloads
- The serving infrastructure already exists and is hardened: `GET /media/<path>`
  (routes.py) is **auth-gated** (authsec `_EXEMPT_PREFIXES` = login/logout/static only —
  verified), **traversal-proof** (`safe_join`, J1 audit fix), Range-capable.
- A rendered clip IS its `final.mp4` — nothing to download before the render stage
  produces the file (unrendered clips show "Not rendered yet"; that stays true).
- The full source video (`proxy.mp4`, made at ingest for every job) is downloadable
  any time — user explicitly wants this too.

### GPU utilization "stuck at 0%" + chart resets
- The 0% is REAL data, not a parse bug (W2 tests pin the parser against real captured
  CSV; GPU 0 was observed at 18% and 0% on different polls — strata is bursty, holding
  6.9 GiB resident at idle). The *perception* problem is missing history: the ring
  buffer is **client-side** (`gpumon.js`, 40 samples), so every page refresh or tab
  switch empties it and the sparkline restarts from nothing.
- Decision (options weighed 2026-12-10):
  - **A (chosen): server-side ring buffer** in `web/gpu.py`, fed by the existing
    1 s-cached poll path. Zero extra driver calls; history survives refresh/tab
    switch; `/api/gpu` returns history so sparklines render FULL on first paint;
    client becomes stateless (delete the JS ring buffer).
  - B (rejected): background sampler — runs nvidia-smi forever for absent viewers.
  - C (rejected): bigger client buffer — does not fix the refresh reset at all.
- History semantics: per-GPU `deque(maxlen=30)` of compact samples
  `(ts, util, mem_used, power_draw, temp, fan)` keyed by GPU uuid; appended ONLY on
  actual driver reads (i.e. through the 1 s cache). Client polls at 2.5 s → ~30
  samples ≈ 75 s of observed history; chart caption says "last 30 samples".
  Gaps when the page is closed are ACCEPTED (history is "last 30 observed samples",
  not a wall-clock series) — the sparkline draws sample-indexed, as today.

## Lanes (one commit each, RED→GREEN, then live probe before commit)

### D1 ✅ `2d89da9` — `/media` download support (server, no new route)
- `GET /media/<path>?download=1` → same file, plus
  `Content-Disposition: attachment; filename=…`.
- **Filename is SERVER-DERIVED ONLY — no user-supplied name parameter, ever.**
  Derivation: for the known shapes `jobs/<jid>/clips/<cid>/final.mp4` →
  `"<job-title>-<cid-tail>.mp4"` (job title via the existing `_pretty_title` path,
  one indexed lookup, graceful fallback to the basename); for `jobs/<jid>/proxy.mp4`
  → `"<job-title>-source.mp4"`; anything else → sanitized basename.
  Scrub control characters (CRLF injection defense) and cap length; Starlette
  encodes the header value (filename*).
- Everything else about the route is UNTOUCHED: safe_join, is_file, 404s,
  media_type sniffing, Range support, auth gate.
- **No-new-attack-surface checklist (card mandate — all must hold):**
  1. no new route, no new file-access path (same safe_join + is_file)
  2. the only new input is a boolean query param — parsed as truthiness, never
     interpolated into paths, shells, or headers except via Starlette's encoding
  3. filename is server-derived + control-char-scrubbed (CRLF-safe)
  4. auth gate unchanged (`/media` NOT in exempt prefixes — test-pinned)
  5. no param changes caching/Range behavior (video seeking keeps working)
- Tests: header present with/without param; filename derivation for all three
  shapes; control-char scrubbing; traversal 404 unchanged; Range request without
  param unchanged; unauthenticated /media still 303 (auth-on app).

### D2 ✅ `87b9710` — clean download buttons (clip + source)
- **Clip detail** (`clip_detail.html`): "download clip" ghost/secondary button in
  the player area (NOT the primary CTA slot — "Complete QC" keeps one-primary),
  rendered ONLY when `final.mp4` exists (the page already computes `rendered`).
  `href="{{ video_src }}?download=1"` + `download` attribute for desktop browsers.
- **Job detail** (`job_detail.html` head cluster): "source video" ghost button,
  rendered only when `proxy.mp4` exists on disk. Same `?download=1` pattern.
- Button contract: plain anchors (no JS, no htmx — GET navigation), existing
  `.btn`/ghost styles, ≥40px touch targets (iPhone), no new CSS families.
- iPhone behavior pinned by probe: attachment → Files app; desktop `download`
  attr → browser download; `<video>` player unchanged (never sends the param).
- Tests: button presence rules (rendered/unrendered, proxy present/absent),
  href carries `?download=1`, no inline handlers (fence), touch-target sizes.

### G1 ✅ `f4f692d` — server-side GPU history (core web layer)
- `web/gpu.py`: module-level per-uuid `deque(maxlen=30)` appended inside the
  existing `_snapshot_cached` read path (so it appends exactly when the driver
  was actually queried — no duplicate sampling, no background task).
- `/api/gpu` envelope gains `history: {gpu_uuid: [[ts, util, mem, power, temp, fan], …]}`
  (oldest→newest; nulls preserved for `[N/A]` fan). NO model/schema change —
  this is a web-envelope concern, not a contract model (schema_version untouched).
- Bounded memory: 30 samples × 3 GPUs × 6 floats — trivial; no persistence
  (history dies with the process, by design — document in code comment).
- Tests: bounded at 30; append-only on cache-miss reads (1 s cache coalescing);
  per-uuid isolation; null fan preserved; envelope shape; adapter fixture keeps
  tests off nvidia-smi.

### G2 ✅ `f917b7d` — gpumon.js consumes server history (client goes stateless)
- Delete the client ring buffer + `push()`; sparklines draw from the response
  `history` array directly (sample-indexed x-axis, as today).
- First paint shows a full sparkline (no empty-chart phase after refresh);
  refresh/tab-switch no longer resets anything.
- Chart caption: "last 30 samples (~75 s at 2.5 s polls)" in the page sub.
- Keep: 2.5 s poll, visibilitychange pause, cards-built-once, textContent-only
  (S5), htmx.process on the power form, watts input untouched by polls.
- "Stuck at 0%" is real data — no scaling/offset tricks; the history makes
  bursts visible, which is the honest fix.
- Tests: JS pins (no client ring buffer left, history consumed), and the live
  probe is the acceptance: reload the page → sparklines populated on first paint.

## Verification (all lanes, card-mandated)
- `.venv/bin/python -m pytest tests/ -m "not gpu" -q` green; `.venv/bin/ruff check .` clean
- Live probes (throwaway server, prod DATA dir for real files, prod service untouched):
  - curl: `?download=1` header + filename for clip and source shapes; plain GET unchanged
  - Playwright: buttons render per state rules; 390px-wide viewport (iPhone) tap targets;
    **GPU reload-persistence probe** (poll twice, reload, assert sparkline has ≥2 points
    on FIRST paint); zero text-overlap detector re-run on touched pages
- Deploy = user go (merge ff + `--no-verify` push + restart with MainPID check per
  OPS-RUNBOOK §3), then confirm from the prod URL.

## Standing constraints (unchanged)
- No new dependencies; no new routes on /media; NAMES are the API; one-primary-per-region;
  zero inline handlers; textContent-only for driver strings (S5); no prod restart without
  user go; docs sync (AGENTS.md + milestones + card + skills + override) before session end.