# Metadata quality — MQ-1 investigation report (2026-12-15)

Card: `docs/spec/cards/metadata-quality-2026-12-15.md` (lanes MQ-1/MQ-2).
Lane: MQ-1 — investigation + FROZEN quality bar. Docs-only, CPU-only, no code.
Discipline follows S6a (`studio-discovery.md`) and F9 (`studio-reframe.md`):
audit against real data, freeze the eval bar BEFORE any prompt/fallback change,
paste eval results into §6 when they exist.

## 1. Audit surface (code-read, 2026-12-15)

- **The one prompt**: `prompts.py::METADATA_SYSTEM` — honest short-form
  metadata grounded ONLY in the clip transcript; limits: title ≤80 chars,
  hook ≤6 words/≤40 chars, description ≤300 chars, 3–6 hashtags. Never
  quality-assessed before this lane.
- **Enforcement**: `metadata.py::validate_metadata` mirrors those limits
  exactly (single source pair; constants ↔ prompt).
- **The fallback**: `metadata.py::fallback_metadata` — title = first 8 words
  of the transcript, hook = first 5 words, description = first 200 chars,
  hashtags = `["#<niche>"]` (ONE tag) or `["#clip"]`.
- **The FOUR metadata production paths** (verified in code):
  1. **Selection stage** (`stages/select.py::_metadata_for_selected`) — ONE
     LLM call for ALL selected clips; on any failure after retries the ENTIRE
     job's metadata degrades to fallback (all-or-nothing).
  2. **Quick mode** (`worker_stages.py` Q3) — NEVER spins up the LLM for
     metadata; deterministic fallback is the quick-mode CONTRACT.
  3. **`qc_actions.force_select`** (m9-4/Q2) — ALWAYS `fallback_metadata`,
     regardless of job mode or LLM availability.
  4. **`qc_edits.regenerate_metadata`** (m9-6) — per-clip manual regen
     ("Regen metadata" in the SPA); LLM with per-clip fallback.
- **Consumption**: `posting.py pick()` copies title/description/hashtags from
  the plan into every platform post; m10-13 `--title/--description` overrides
  are the manual escape hatch (untouched by this card).

## 2. Evidence census — every real plan on this host (33 plans, 7 jobs)

Classification: FALLBACK-shape = title is a prefix of the description AND a
single hashtag (mechanical test; matches the fallback code shape exactly).

| job | mode | plans | FALLBACK | LLM | notes |
|---|---|---|---|---|---|
| `20617b0e` (Avengers post-credits) | quick | 2 | 2 | 0 | **the two LIVE YouTube uploads (session 3g/Y2)** — titles were transcript fragments |
| `304254a6` (Multiverse) | quick | 6 | 6 | 0 | all dangling-fragment titles |
| `3119a203` (Overgeared) | quick | 3 | 3 | 0 | "is one hot ass. I made over 10" — starts mid-sentence |
| `33a01746` (GTA6) | smart | 4 | 3 | 1 | selection-time metadata call DEGRADED (clip01/02 non-forced fragments); clip03 = forced + later manual regen (the only good forced-clip title); clip04 forced → fallback |
| `58607ba1` (Animated history) | quick | 7 | 7 | 0 | narration-style transcript, decent sentences but still raw prefixes |
| `dc8a9a98` (HistoryLies/TED) | quick | 6 | 6 | 0 | ASR artifacts in titles ("1 ,500 men") |
| `ee921e39` (GTA6 secrets) | smart | 5 | 3 | 2 | **selection-time LLM SUCCEEDED** → clip01/02 are the proof the prompt works ("How to Find a Powerful Weapon at Badger R&D Tower", 4 hashtags); clip03/04/05 forced → fallback |

**Totals: 30/33 plans (91%) carry fallback-shape transcript-fragment
metadata; only 3 are LLM-written, and 2 of those 3 are non-forced selection
output.** The "trash titles" complaint is not a prompt problem first — it is
a *path-coverage* problem (paths 2 and 3 never call the LLM) plus a
*hygiene* problem (path 1's degrade shape and the fallback shape are raw
transcript prefixes).

### Sampled bads (verbatim from `clip_plans.json`)

- `'from our codex what do you think hmm'` — LIVE-posted to YouTube (job
  `20617b0e`, session 3g). Hook: `'from our codex what do'`.
- `'hello team the hell are you wearing I'` — hook `'hello team the hell
  are'` cuts the idiom "what the hell" in half; reads as nonsense.
- `'Before we see the Avengers, the Fantastic Four,'` — dangling trailing
  comma; not a title.
- `'is one hot ass. I made over 10'` / `'you good sir for deciding to wait. I'`
  / `"at number seven don't skip the treasure hunting"` — start mid-sentence,
  lowercase continuation.
- `'But number 32, what a lot of people'` / `'But in GTA 6, doing some of
  this'` — conjunction-initial fragments.
- `'About 1 ,500 men stayed for the last'` — ASR tokenization artifact
  ("1 ,500") inside the title; same class as "10 ,000", "3 ,500", "SPY -3",
  "X -Men" polluting descriptions (see §4 discovery D-2).

### Good example (the prompt's demonstrated ceiling)

- `'How to Find a Powerful Weapon at Badger R&D Tower'` + hook
  `'Find a powerful weapon for free'` + description "Discover how to find a
  powerful weapon near the start of the game…" + 4 hashtags (job `ee921e39`,
  selection-time LLM path). The METADATA_SYSTEM prompt is NOT the primary
  defect — when it runs, it delivers.

## 3. Root causes (ranked by volume)

- **R1 — Quick mode never generates metadata** (Q3 contract). 24/33 clips.
  The quick path has no LLM call for metadata BY DESIGN ("deterministic
  fallback metadata is the quick-mode contract", `worker_stages.py` comment).
  This is the single biggest source of published fragment titles — including
  the two LIVE uploads.
- **R2 — `force_select` always falls back** (m9-4). 4/5 forced clips are
  fragments even in smart jobs where the LLM is available. The registry
  "make-clip" button is a metadata dead-end.
- **R3 — Selection metadata is all-or-nothing.** When the one call degrades,
  every clip in the job gets fragments (job `33a01746`: 7.4-scored clip with
  title "This was one of my favorite ones, but"). No per-clip retry, no
  salvage; only the manual per-clip Regen exists after the fact.
- **R4 — The fallback shape itself is unfit.** Raw transcript prefix: no
  sentence-boundary search, no dangling-punctuation trim, no
  lowercase/conjunction-initial guard, no idiom-aware hook cut, and ONE
  hashtag where the contract (and every platform) expects 3–6. The fallback
  output does not satisfy the codebase's own `_check_hashtags` rule — it
  simply never passes through it.

## 4. Discoveries recorded (living-doc; NOT this lane's work)

- **D-1 — duplicate forced window**: job `ee921e39` clip04/clip05 are the
  SAME window (1436.73–1490.25) force-selected twice (reasons "Score" and
  "Length"). `force_select` has no duplicate-window guard. Out of MQ scope —
  candidate for the M9/qc_actions backlog; user decision owed (dedupe rule).
- **D-2 — ASR number/spacing artifacts** ("1 ,500", "SPY -3", "X -Men") flow
  from `words.json` into titles/descriptions. Upstream fix belongs to M2
  post-processing, not metadata; MQ-2 may only mitigate (never amplify).
- **D-3 — test-fixture-only warning**: `tests/test_web_controls_2026.py`
  passes `hook=5.0` (float) to an int field → pydantic serializer warning in
  every suite run. Cosmetic; hygiene fix whenever that file is next touched.
- **D-4 — the fallback hashtag gap is a live contract violation**: any
  consumer that assumes the documented 3–6 hashtag range (posting adapters,
  future platform lint) will see 1-tag metadata from 91% of the corpus.

## 5. MQ-2 scope verdict: **GO, tiered** (frozen here, before any change)

The evidence says: fix the PATHS and the FALLBACK first (deterministic,
CPU-only, loop-workable); treat PROMPT changes as evidence-gated (they need
a live LLM to evaluate, and the prompt already demonstrates its ceiling).

- **Tier A — loop-workable now (MQ-2)**:
  - Fallback upgrade within the frozen field limits: sentence/clause-aware
    title cut (no mid-sentence starts, no dangling punctuation, no
    conjunction-initial fragments where a better boundary exists), hook =
    first clause not first 5 words, hashtags = 3–6 deterministic
    niche/topic-derived tags. `fallback_metadata` output MUST then pass
    `validate_metadata`'s field rules (closes D-4).
  - `force_select` + quick-mode paths keep their no-LLM contracts (R1/R2 are
    CONTRACTS, not bugs — changing them is a product decision; see §7), but
    they consume the UPGRADED fallback, which is where the volume lives.
  - Drift pin: `metadata.py` constants ↔ `METADATA_SYSTEM` limits (card §3).
  - Revalidation pins: every existing `clip_plans.json` on this host still
    validates after the change (additive-only rule).
- **Tier B — evidence-gated (NOT in MQ-2 without §6 results)**: any change
  to `METADATA_SYSTEM` text. The two live LLM titles show the prompt works;
  "improving" it without an eval risks regression on the only path that
  already delivers. G3–G5 below are the bar; they need a live `gemma4:12b`
  session.

## 6. FROZEN eval bar (MQ-2 acceptance — do not renegotiate mid-lane)

Where results get pasted: the table at the bottom of this section, with the
command that produced them and the date. A gate with no pasted result is
UNEVALUATED, never assumed-pass.

**Tier A gates (deterministic, CPU-only, loop-runnable):**

- **G1 — Fallback hygiene.** Over the fixture corpus (the 33 real plan
  transcripts' source windows are unavailable post-hoc, so: fixture
  transcripts covering the sampled bad patterns — mid-sentence starts,
  conjunction starts, dangling commas, idiom cuts, ASR artifacts):
  0 titles start lowercase or with a bare conjunction ("but/so/and/well/
  because/also") when the transcript offers an earlier sentence/clause
  boundary; 0 titles/hooks end on dangling `,`/`-`/`(`; 0 hooks cut inside a
  fixed multiword idiom when a clause boundary exists. Pass mark: 100% on
  the fixture suite (deterministic code ⇒ no tolerance).
- **G2 — Fallback contract compliance.** `fallback_metadata(...)` output
  passes `validate_metadata` field rules for every fixture transcript
  (incl. 3–6 hashtags, hook ≤6 words/≤40 chars). Pass mark: 100%.
- **G6 — No-regression / drift.** Full suite green; drift pin present
  (constants ↔ prompt); all 7 real jobs' `clip_plans.json` revalidate;
  quick-mode + force-select contracts unchanged (their no-LLM behavior
  pinned); m10-13 override channel untouched. Pass mark: binary.

**Tier B gates (need a live LLM — user-supervised session, same strata
conditions as S6a: `gemma4:12b` ~12 GB free VRAM; GPU2 currently ~10 GB
free with strata resident — the loop CANNOT run these):**

- **G3 — Grounding.** ≥90% of title/hook/description fields judged grounded
  in the clip's own transcript (no invented facts/numbers/names/promises) on
  human review of a 4-clip × 2-job sample drawn from the real corpus.
- **G4 — Specificity.** ≥90% of titles specific to THIS clip (contain a
  content noun from the transcript); 0 generic-template titles ("Amazing
  Moment", "This is wild", "You won't believe…"). Human review, same sample.
- **G5 — Prompt sensitivity.** ≥2 distinct METADATA_SYSTEM variants produce
  measurably different metadata on the same clips (no degenerate identical
  output ⇒ the prompt is actually steering).

Results table (paste format):

| gate | date | command / protocol | result | verdict |
|---|---|---|---|---|
| G1 | 2026-12-15 | `python -m pytest tests/test_metadata_mq2_2026_12_15.py -q` (fixture suite = the sampled bad patterns; deterministic) | fixture suite 63/63 PASS: 0 lowercase/conjunction starts when a good boundary exists (incl. the honest no-good-boundary keep-word-0 case), 0 dangling title/hook endings, 0 idiom cuts (hook stops at the clause boundary), ASR artifact mitigated | **PASS (100%)** |
| G2 | 2026-12-15 | same suite — every fixture × 6 niches through the REAL `validate_metadata` | 48/48 parametrized validates PASS (incl. 3–6 hashtags on every output — D-4 closed) | **PASS (100%)** |
| G3 | — | — | UNEVALUATED (needs live LLM — Tier B, user-supervised) | — |
| G4 | — | — | UNEVALUATED (needs live LLM — Tier B, user-supervised) | — |
| G5 | — | — | UNEVALUATED (needs live LLM — Tier B, user-supervised) | — |
| G6 | 2026-12-15 | full `python -m pytest -q` + drift pin + ONE-SHOT census revalidation over all 7 real jobs (D-MQ2-10) | suite **2341 passed / 1 skipped**, ruff + ban-guard clean; constants↔prompt drift pin untouched (D-MQ2-8); all **33/33** pre-MQ plans across 7 jobs reparse under the current models (additive-only, schema_version 1); fallback re-run over each plan's real window transcript (niche from ingest.json): **0 validate failures, 0 dangling endings**; quick-mode/force-select/m10-13 pins green (5 legacy pins re-aimed per D-MQ2-9, contracts unchanged) | **PASS (binary)** |

Census revalidation detail (2026-12-15, one-shot): jobs `20617b0e`(2) ·
`304254a6`(6) · `3119a203`(3) · `33a01746`(4) · `58607ba1`(7) ·
`dc8a9a98`(6) · `ee921e39`(5) = 33 plans, all reparsed OK, new-fallback
re-run over the real sentences-window transcripts: G2-real 0 failures,
G1-real 0 dangling endings. Tier B (G3–G5) remains user-supervised per §5.

## 7. Explicitly OUT of MQ scope (recorded, not decided here)

- Changing the quick-mode "no LLM metadata" contract (R1) — product decision
  (cost/latency); the Tier A fallback upgrade is the in-scope mitigation.
- Adding an LLM call to `force_select` (R2) — same class; note the <2 s
  subject-pick bar precedent does NOT apply (selection-stage calls are
  minutes-scale), so this is feasible if the user wants it.
- ASR artifact cleanup upstream (D-2) — M2 territory.
- Duplicate force-select guard (D-1) — qc_actions/M9 backlog, user decision.
- m10-13 override channel — stays the manual escape hatch (card §MQ-2).

**MQ-1 verdict: GO (tiered scope as frozen in §5).** MQ-2 may start on
Tier A immediately; Tier B prompt changes require pasted G3–G5 results.

**AMENDMENT (2026-12-16, USER-DIRECTED, sources-vault card SX-6 / §0.6
D-SX6-1…7):** the `hook_overlay` FIELD is removed from `METADATA_SYSTEM`
(field bullet, output-schema example, hard-rule wording) and from
metadata GENERATION (fallback stops populating it; both models keep the
field optional/legacy-tolerant; the editor envelope stops shipping it).
This is a user-directed amendment superseding the freeze FOR THIS FIELD
ONLY — every other METADATA_SYSTEM field, the M5 hook SCORING axis (all
byte-unchanged), and the Tier B G3–G5 eval discipline stay frozen.
D-MQ2-4 (first-clause hook) is retired WITH the field.