# Card: metadata quality (M4/M5c titles + hooks that don't trash the product)

- **Status: MQ-1 + MQ-2 (Tier A) COMPLETE (2026-12-15, session 36, branch
  `metadata-quality-mq2-2026-12-15`). G1/G2/G6 PASSED + one-shot 33-plan
  census pasted into the report §6. Tier B (G3–G5, live-LLM prompt changes)
  remains user-supervised — `METADATA_SYSTEM` stays frozen until then.**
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
- [x] **MQ-2 — build (gated on MQ-1 verdict — VERDICT: GO, tiered scope
      FROZEN in `docs/spec/metadata-quality.md` §5).** — **SHIPPED 2026-12-15
      (session 36, branch `metadata-quality-mq2-2026-12-15`).** Verdicts
      D-MQ2-1…10 recorded §1.1 spec-first; `fallback_metadata` upgraded
      INTERNALLY (signature frozen — selection degrade / quick-mode /
      `force_select` / m9-6 regen all inherit): good-start title selection
      (lowercase/bare-conjunction skip within a 12-word lookahead, honest
      keep-word-0 when no good boundary exists), early boundary end +
      dangling trim + word-boundary char clamp, first-clause hook (no
      mid-idiom cuts when a boundary exists), 3–6 deterministic hashtags
      (niche → topic freq/first-seen → fixed `#clip`/`#viral`/`#video` pad —
      closes census D-4), description word-boundary back-off, ONE ASR
      "1 ,500"→"1,500" mitigation regex (upstream stays M2), degenerate
      transcripts → deterministic NON-EMPTY defaults. `METADATA_SYSTEM`
      byte-untouched (drift pin green). 63 red-first pins
      `tests/test_metadata_mq2_2026_12_15.py`; 5 legacy pins re-aimed per
      D-MQ2-9 (quick/force/m10-13 contracts unchanged). Suite **2341/1**,
      ruff + ban-guard clean; review 0 hard. **G1 PASS / G2 PASS / G6 PASS**
      — one-shot census over all 33 real plans × 7 jobs pasted into report
      §6 (all reparse; new-fallback re-run over real windows: 0 validate
      failures, 0 dangling). **Tier B remains: G3–G5 need a user-supervised
      live-LLM session before any `METADATA_SYSTEM` text change.**

## 1.1 MQ-2 lane verdicts (spec-first, 2026-12-15, session 36 — recorded
BEFORE any code; the frozen bar in §2/§5/§6 is NOT renegotiated)

- **D-MQ2-1 — signature frozen.** `fallback_metadata(cand_id, transcript,
  niche)` keeps its exact signature; the upgrade is INTERNAL, so all four
  production paths (selection degrade / quick mode / `force_select` /
  m9-6 regen) consume it automatically and their NO-LLM contracts are
  untouched (R1/R2 are contracts per §5 — not changed here).
- **D-MQ2-2 — title START selection.** If the first word is lowercase or a
  bare conjunction from the G1 list (`but/so/and/well/because/also`,
  punctuation-stripped), skip to the FIRST sentence-or-clause boundary
  whose next word is a good start, within a 12-word lookahead
  (`FALLBACK_TITLE_LOOKAHEAD`); otherwise start at word 0. NO case
  rewriting — the fallback stays honest transcript text (capitalization
  was considered and REJECTED: it is not in the frozen bar and would
  rewrite real transcript content).
- **D-MQ2-3 — title BODY.** Up to `FALLBACK_TITLE_WORDS` (8) words from
  the start, ending early at the first sentence/clause boundary that
  falls at-or-after the 3rd word (a 1–2-word title from "Hello," is not
  a title); trailing dangling `,;:—–-()"'` trimmed; char-clamped to
  `TITLE_MAX` backing off to a word boundary; degenerate result →
  deterministic default (D-MQ2-9).
- **D-MQ2-4 — hook = first CLAUSE, not first 5 words** (frozen §5 wording):
  from the same start, the text through the first sentence/clause
  boundary within `FALLBACK_HOOK_WORDS` (5) words; no boundary → 5 words;
  char-clamped to `HOOK_MAX_CHARS` (40) at a word boundary; same dangling
  trim. This is what stops idiom cuts WHEN a clause boundary exists (G1).
- **D-MQ2-5 — hashtags 3–6 deterministic** (closes D-4): niche tokens
  first (alnum parts, ≥2 chars, stopword-filtered — `#ai` survives), then
  transcript topic tags (alnum words ≥4 chars, stopword-filtered, ranked
  by frequency then first appearance — deterministic), then a FIXED pad
  pool `#clip`/`#viral`/`#video` up to `HASHTAG_MIN`, capped at
  `HASHTAG_MAX`. Output ALWAYS satisfies `_check_hashtags`.
- **D-MQ2-6 — description.** First `FALLBACK_DESCRIPTION_CHARS` (200)
  chars as before, BUT when truncated, back off to a word boundary and
  trim dangling tail (never mid-word); verbatim when it fits (existing
  byte-exact pins keep passing).
- **D-MQ2-7 — D-2 mitigation only.** One regex collapses ASR
  digit-space-comma-space-digit ("1 ,500" → "1,500") before any field is
  built. Mitigation, never upstream cleanup (that stays M2).
- **D-MQ2-8 — `METADATA_SYSTEM` text UNCHANGED** (Tier B gate). The
  existing drift pin (`test_prompt_limits_match_module_constants`) stays
  the constants↔prompt fence; the new suite adds the fallback-side
  hashtag-rule pin.
- **D-MQ2-9 — degenerate transcripts produce deterministic NON-EMPTY
  defaults** (title `"Clip"`/`"<niche> clip"`, hook `"Quick clip"`,
  honest description) so G2 is 100% — this SUPERSEDES the old
  empty-string-title behavior (pinned as a change in the re-aimed
  M5C-3 tests).
- **D-MQ2-10 — revalidation = additive-only proof + one-shot census.**
  No model/schema change (`ClipPlansArtifact.schema_version` stays 1,
  pinned); pre-MQ legacy rows (1-hashtag shape) still parse (pinned via
  a shape replica of the census rows); a ONE-SHOT revalidation over all
  7 real jobs' `clip_plans.json` runs at lane time and the G1/G2/G6
  results are pasted into `docs/spec/metadata-quality.md` §6 (the
  frozen paste format — an unpasted gate is UNEVALUATED).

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
