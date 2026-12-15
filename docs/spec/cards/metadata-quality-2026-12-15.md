# Card: metadata quality (M4/M5c titles + hooks that don't trash the product)

- **Status: PLANNED (session 31, docs-only; lanes MQ-1/MQ-2 queued into
  `docs/spec/loop-plan-2026-12-12.md` Phase MQ).** No lane started.
- Origin: the known gap recorded in AGENTS.override.md ("M4 metadata
  quality") and the session-3g live-posting lesson: **"trash titles are
  real"** — fallback/candidate titles degrade to the transcript's first
  words, and the LLM metadata path has never been quality-assessed.
  m10-13's per-enqueue `--title/--description` override is the manual
  escape hatch; THIS card makes the defaults good so nobody needs it.

## 0. Verified current state (2026-12-15, code-read)

- `src/clipper/metadata.py` (M5c, PURE): `validate_metadata` (field
  limits: title ≤80, hook ≤6 words/≤40 chars, description ≤300, 3–6
  hashtags), `fallback_metadata` (deterministic: FALLBACK_TITLE_WORDS=8
  transcript words etc.), `build_metadata_request` (per-clip transcript
  only — full-video transcript never sent).
- `prompts.py::METADATA_SYSTEM` = the one prompt (single source; limits
  mirrored in metadata.py). Never assessed for output quality.
- `qc_edits.regenerate_metadata` (m9-6): batch=1 LLM regen, degrade-never-
  fail; "Regen metadata" shipped in the SPA (R5).
- `ClipPlan.title/hook_overlay/description/hashtags` flow to posting
  (`posting.py` pick()); quick-clip path and fallback path both can carry
  transcript-fragment titles.
- Known bad-data evidence: session-3g live YouTube titles were transcript
  fragments; no eval, no lint, no human review loop exists for metadata.

## 1. Lanes (one per session; MQ-1 before MQ-2)

- [ ] **MQ-1 — investigation + quality bar (frozen BEFORE any prompt
      change).** Audit: METADATA_SYSTEM prompt text vs fallback shapes vs
      what real jobs actually produced (read `clip_metadata.json`/plan
      titles across existing jobs — CSV in the report). Sample the bads.
      Define the FROZEN eval bar (same discipline as S6a/F9: named gates,
      pass marks, where results get pasted) — candidate shape: title is
      specific to THIS clip (no generic "Amazing Moment"), hook ≤6 words
      reads as a hook not a fragment, hashtags match content, no
      transcript-copy fallbacks in the top-N rendered clips. Deliverable =
      this card §2 filled in + `docs/spec/` report; NO code.
- [ ] **MQ-2 — build (gated on MQ-1 verdict).** Only on a GO: prompt
      improvements and/or fallback upgrades within the FROZEN field
      limits; CPU-only tests with MockLLM/fixtures (testing rules); the
      m10-13 override channel untouched (it stays the manual escape
      hatch); additive/behaviour pins so existing jobs revalidate.
      If MQ-1 says NO-GO: flip this lane "skipped: <reason>" honestly.

## 2. Eval bar (MQ-1 fills this in — placeholder, NOT frozen yet)

 TBD by MQ-1. Do not build against this placeholder.

## 3. Hard rules

- No new dependencies; no live LLM in tests (MockLLM/fixtures only).
- The prompt is the single source — code-side limits stay mirrored
  (`metadata.py` constants ↔ METADATA_SYSTEM); a drift pin must exist
  after MQ-2.
- Field limits themselves are NOT relaxed in MQ-2 without a dated
  decision here (platform conventions may justify it — evidence first).
