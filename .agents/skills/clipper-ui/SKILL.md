---
name: clipper-ui
description: Use for any work on the clipper QC dashboard / web surface in /home/rbilal/clipper — FastAPI + Jinja2 + HTMX pages, mutation forms, posting controls, previews, styling in src/clipper/web/. Defines the route→service layering, HTMX response contract, lock rules, design tokens, and test patterns.
---

# Clipper UI skill (web surface — M9f/M9g/M10d)

Project rules: load `.agents/skills/clipper-project/SKILL.md` first (paths, venv, acceptance). UI work is CPU-only: FastAPI `TestClient`, fixture asset trees, MockLLM/fake adapters — NO GPU, NO live Ollama, NO browser required.

## Map (all under `/home/rbilal/clipper/src/clipper/web/`)

- `app.py::create_app(cfg, assets_dir=None)` — app factory. Inject `assets_dir` in tests (fixture tree). Per-request DB connections (WAL readers must never block the CLI writer) — do not "fix" this to a shared connection.
- `routes.py` — ALL GET pages (jobs / job detail / clip detail / candidates) + `safe_join` media path guard + Range-capable `/media/{path}` (byte-exact `<video>` seeking). **M9g principle: GET routes are frozen for mutations — add new lane files instead of editing them.**
- `mutations.py` — POST mutation routes (M9g) → service `qc_edits.py` under `worker.worker_lock`.
- `posts.py` — posting lane (M10d), a **sibling to mutations.py**: GET /posts, GET /clips/{id}/posting + HTMX POSTs `post/retry/cancel` — all DELEGATE to `post_worker` (enqueue/process_due/retry_post/cancel_post) under the SEPARATE `data/run/post.lock`. **NEVER `worker.lock` on this lane.** Dry-run is the DEFAULT; LIVE requires typed clip_id; errors redacted by `posts.redact()`.
- `templates/` — Jinja2: `base.html` (topbar, lock chips, `<div id="flash">`, vendored htmx.min.js + mutations.js), `jobs.html`, `job_detail.html`, `clip_detail.html`, `candidates.html`, `posts.html`, `clip_posting.html`, `partials/batch_diff.html`.
- `static/app.css` (tokens below), `static/mutations.js` (editors, shortcuts, tier-1 caption preview), `static/htmx.min.js` (vendored v1.9.12 — NOT a pip dep; don't move it to CDN).
- Services (NOT web, keep them out of `web/`): `qc_edits.py` (set_caption_overrides / set_layout_overrides / set_style / set_manual_cut / regenerate_metadata / batch_preview → batch_apply / undo_qc with one-step `QcUndoSnapshot`), `post_worker.py`, `overrides.py` (pure 4-layer provenance resolver), `rerender.py` (dirty-set matrix + `final.v<N>.mp4` history).

## Non-negotiable layering

```
HTML (jinja + htmx) → route (web/*.py: parse, lock, delegate, map errors) →
service (qc_edits/post_worker: validate BEFORE write, snapshot, persist) →
stage/adapter (NO new ffmpeg/LLM calls added by a UI feature — reuse the existing rerender path)
```

- Routes never parse caption/layout semantics; services never know HTTP.
- Every mutation runs under exactly ONE lock (that lane's lock). Contended → typed error → 409 with holder PID. Never spawn, never self-lock, never block a pipeline stage.
- Validate-before-write (bounds like the hard 15–75s cut, font-in-inventory). Failure = concrete `QCEditsError`-class or `PostWorkerError` message verbatim in the response — no 500s on bad input.
- Batch = two phases: `batch_preview` (zero writes) → `batch_apply` (snapshot FIRST for undo). Keep it that way.

## HTMX response contract (uniform across all lanes)

| Outcome | Response |
|---|---|
| Success | `200` + `HX-Redirect: <path>` (or fragment swap for in-place panels) |
| Validation / not-allowed | `422` + `HX-Retarget: #flash` + message fragment |
| Lock held / conflict | `409` + `HX-Retarget: #flash` + holder identity |
| Target missing | `404` + `HX-Retarget: #flash` |

Failure must leave the page usable: form values preserved, error inline in `#flash`. Never a blank 500 page.

## Design system (existing tokens — extend, don't invent)

Dark, minimal, system font 15px. Tokens in `app.css :root`:
`--bg #0f1115`, `--panel #171a21`, `--line #262b36`, `--text #e8ebf0`, `--dim #98a1b3`, `--accent #6ea8fe`, `--ok #4ade80`, `--warn #fbbf24`, `--err #f87171`.

- Status vocabulary: `.ok` green, `.warn` amber, `.err/.warn` red/amber chips (lock chips use them). Do not add a 4th status color casually.
- One accent color; hierarchy via size/weight/spacing (4/8/12/16/24 scale), not color.
- New controls: labeled (never placeholder-only), ≥40px targets, visible focus ring, tab order follows visual order.
- Danger actions (LIVE post, forced select, batch apply): two-step or typed-confirmation ONLY where genuinely irreversible — otherwise rely on one-step server-side Undo.
- Numerics right-aligned + `tabular-nums`; clip IDs monospace.
- Empty states are designed ("zero clips is a valid success" — a job with 0 clips must render a calm, correct state, not a broken page).

## HTML/JS pitfalls (learned — do not regress)

- Data injected into attributes must be escaped: use Jinja `tojson` (pre-M9g review bug: raw JSON in `data-plan` broke on apostrophes in LLM metadata). Adversarial-content test REQUIRED: text with `'` `"` `</script>` must round-trip.
- Never hand-concat HTML fragments containing `</` characters without care (malformed `</section` bug precedent).
- CSS conversions of ASS colors: ASS is `&HAABBGGRR&` (positional, not literal hex) — a BGR-in-CSS typo shipped once (`assToCss`).
- `python-multipart` is mandatory for Starlette `request.form()` — if it disappears from deps, every POST 500s on first form.
- Media: `FileResponse` gives 206 Range natively; keep `safe_join` rejecting raw + `%2e%2e` traversal. No auth in v1 = access via `ssh -L 8000:127.0.0.1:8000 rbilal@rai-server` only.
- Video is already right (`<video controls preload="metadata" poster=…>`, 206-ranged stream + `<a href=…>stream</a>` fallback) — keep that shape when adding players.

## Browser-hygiene budget (current app has NONE of these — budget before introducing them)

`app.css` currently uses zero z-index/fixed layers/backdrop-filter; keep it that way unless a panel demands it, and if one does:
- One z-index scale in `:root` (e.g. `--z-sticky:10; --z-sheet:20; --z-flash:30`) — never inline `9999` (atelier runtime-ux rule: stacking layers are the #1 overlay bug source).
- No `backdrop-filter: blur()` over the `<video>` element — re-composites every frame; use a translucent solid `--panel` layer instead.
- Interactions in `mutations.js`: no forced-layout reads after style writes inside handlers; add `passive: true` to any scroll/touch listeners (INP budget).
- If the dashboard ever gets a phone viewport: `100dvh` + safe-area insets; tap targets stay ≥ 40px.
- htmx full-page replaces are bfcache-prone for unsent forms: the flash/`#flash` retarget already keeps failures on-page; if a form is left unsent on back/forward navigation, that's a designed state, not a bug — never add `unload` handlers to "fix" perceived reloads (bfcache eviction is the classic self-inflicted regression).

## Testing pattern (CPU-only, the M9f/M9g/M10d way)

- `create_app` with a fixture `assets_dir` tree; FastAPI `TestClient`.
- GET: assert 200 + expected substrings (provenance, stage rows); media 206 with exact byte range; traversal 404.
- POST: happy path 200 + `HX-Redirect`; each error class maps to its status; lock contention → 409 (fake lock), failure keeps `HX-Retarget: #flash`; posting lane: dry-run writes ZERO bytes to any export dir; LIVE needs typed confirm.
- Redactions: assert tokens like `client_secret` values never appear in any error string / log record (caplog).
- Adversarial text round-trip test for any attribute you put JSON in.
- Full-suite + ruff as acceptance (venv, paste output).
