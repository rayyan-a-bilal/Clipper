# Card: metadata quality (M4/M5c titles + hooks that don't trash the product)

- **Status: MQ-1 COMPLETE (2026-12-15, session 35, branch
  `metadata-quality-mq1-2026-12-15`, docs-only) — verdict GO (tiered).
  MQ-2 (Tier A) is the next lane; Tier B prompt changes are evidence-gated.**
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

- [x] **MQ-1 — investigation + quality bar (frozen BEFORE any prompt
      change).** — **SHIPPED 2026-12-15 (session 35, branch
      `metadata-quality-mq1-2026-12-15`, docs-only).** Deliverable =
      **`docs/spec/metadata-quality.md`**: full census of ALL 33 real plans
      across 7 jobs (**30/33 = 91% carry fallback-shape transcript-fragment
      metadata**; only 3 LLM-written, 2 of them non-forced selection output —
      proof the prompt itself works), the FOUR metadata production paths
      audited (selection all-or-nothing / quick-mode never-LLM by Q3
      contract / `force_select` always-fallback / m9-6 manual regen),
      sampled bads verbatim (incl. the two LIVE-posted Avengers fragment
      titles), 4 discoveries recorded (duplicate forced window, ASR number
      artifacts, fallback 1-hashtag contract violation, test float warning),
      and the **FROZEN eval bar G1–G6 tiered** (Tier A deterministic
      CPU-only = loop-workable; Tier B grounding/specificity/sensitivity =
      needs a live gemma4:12b session, strata conditions as S6a). **Verdict:
      GO, tiered — MQ-2 ships Tier A (fallback upgrade + drift/revalidation
      pins); `METADATA_SYSTEM` text changes are blocked until G3–G5 results
      are pasted into the report §6.** Card §2 filled.
- [ ] **MQ-2 — build (gated on MQ-1 verdict — VERDICT: GO, tiered scope
      FROZEN in `docs/spec/metadata-quality.md` §5).** **Tier A ONLY**:
      fallback upgrade within the frozen field limits (sentence/clause-aware
      title + hook cuts, 3–6 deterministic hashtags, output must pass
      `validate_metadata` field rules) + drift pin + revalidation pins for
      all 7 real jobs; quick-mode/force-select no-LLM CONTRACTS unchanged;
      m10-13 override channel untouched. CPU-only tests with
      MockLLM/fixtures; additive/behaviour pins. **`METADATA_SYSTEM` text
      changes are OUT of MQ-2** — they need G3–G5 results pasted into the
      report §6 first (user-supervised live-LLM session). If Tier A turns
      out unbuildable within the frozen limits: flip "skipped: <reason>"
      honestly.

## 2. Eval bar (FROZEN by MQ-1, 2026-12-15)

Frozen in **`docs/spec/metadata-quality.md` §6** (the report is the single
source; summary here): **Tier A (deterministic, CPU-only, loop-runnable):**
G1 fallback hygiene (0 mid-sentence/conjunction starts, 0 dangling
punctuation, 0 idiom-cut hooks on the fixture suite — 100%), G2 fallback
contract compliance (`fallback_metadata` output passes the field rules incl.
3–6 hashtags — 100%), G6 no-regression/drift (suite green + constants↔prompt
drift pin + all 7 real jobs' plans revalidate + quick/force contracts
unchanged — binary). **Tier B (live LLM, user-supervised — strata conditions
as S6a):** G3 grounding ≥90%, G4 specificity ≥90% + 0 generic templates,
G5 prompt sensitivity across ≥2 variants. Results are pasted into the
report §6 table; an unpasted gate is UNEVALUATED, never assumed-pass.
**MQ-2 scope = Tier A only; any `METADATA_SYSTEM` text change waits for G3–G5.**

## 3. Hard rules

- No new dependencies; no live LLM in tests (MockLLM/fixtures only).
- The prompt is the single source — code-side limits stay mirrored
  (`metadata.py` constants ↔ METADATA_SYSTEM); a drift pin must exist
  after MQ-2.
- Field limits themselves are NOT relaxed in MQ-2 without a dated
  decision here (platform conventions may justify it — evidence first).
