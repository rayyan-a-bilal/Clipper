# Studio discovery (ClipAnything) — S6a investigation, eval protocol & contract draft

Status: **INVESTIGATION COMPLETE (2026-12-12, lane S6a / loop B6).**
EVAL + BUILD are gated on a **user-supervised session** (hardware conditions —
see §7). This doc is the handoff for that session: it decides the design,
freezes the contract draft, and defines the GO/NO-GO evaluation bar. NO code
was written this session (the card's rule: build only if the eval passes).

Provenance: card `docs/spec/cards/studio-redesign-2026-12-11.md` lane **S6a**
(decisions D5 gate, §"Lane S6a"); the master brief prohibits a client-side
filter over hardcoded clips — discovery must be a real LLM capability.

---

## 1. The honest gap

The studio's Discover stage must answer prompts like *"Moment most likely to
go viral on social media"* with candidates genuinely ranked **for that prompt**.
Today the pipeline has exactly one LLM judgement of candidate quality: M5
scoring (`SCORING_SYSTEM`, five fixed axes, niche-agnostic). Nothing in the
pipeline is prompt-conditioned.

## 2. Options considered

### Option A — Re-rank the EXISTING candidate set (RECOMMENDED)
Discovery = one prompt-conditioned LLM pass over the M4 candidate corpus
(`candidates.json`, ≤ TOP_K=20 windows, transcript + ±10 s context via the
EXISTING `scoring.build_context`), returning per-candidate **relevance 0–10 +
one-line reason** for the user's prompt, plus an optional suggested window
refinement inside the existing `SUGGEST_SLACK=8 s` rule.

- Cost: 2–4 LLM calls per discovery pass (batch_size=5 over ≤20 candidates —
  the exact M5b `pack_batches` pattern). No new stage inputs.
- Honesty limit (must be stated in S6b UI copy): discovery can only RANK what
  M4 found. A moment the cheap pre-rank never surfaced cannot appear.
- Zero changes to scoring/selection contracts (advisory only).

### Option B — Generate fresh windows (REJECTED for now)
A prompt-guided window-generation pass over the full transcript. Rejected:
(a) transcript-long prompts blow `num_ctx=16384` on long videos (chunking =
a new mini-pipeline); (b) it re-implements M4's windowing with worse signal
(no energy/silence/niche features); (c) latency multiplies (one pass per
transcript chunk). May be revisited as its own card if eval shows the corpus
cap is the binding constraint.

### Option C — Client-side filter over existing clips (FORBIDDEN)
Explicitly prohibited by the master brief (it is not a discovery capability).
Recorded here so the prohibition survives in the spec, not just the card.

## 3. Decisions (D-S6a-1…5, recorded BEFORE any code per spec-before-code)

- **D-S6a-1 — Corpus: re-rank the existing M4 candidate set** (Option A).
  Fresh-window generation (Option B) is out of scope for S6a; honest limit
  recorded above.
- **D-S6a-2 — Advisory stage, degrade-to-absent.** Discovery is an OPTIONAL
  stage (`discovery`) that runs AFTER `candidates` and NEVER alters
  scoring/selection/layout/render. Any LLM failure after retries ⇒ the job
  keeps its normal result and discovery is simply ABSENT (`null` in the
  envelope) — the M5c metadata-fallback philosophy ("a failure must never
  fail the job"), stricter than M5b (no reject semantics: nothing downstream
  consumes discovery). Worker placement: NOT on the STAGE_PLAN required path
  (M8 coarse-skip logic untouched); discovery runs via its own explicit
  trigger (S6b task lane), not automatically inside `clipper run`.
- **D-S6a-3 — One `discovery.json` per job = the LATEST pass.** A discovery
  pass is per (job, prompt). The artifact stores the latest pass and is
  overwritten by a newer one; no prompt history outside the job dir (card
  §12 out-of-scope honored). Schema draft in §4.
- **D-S6a-4 — SPA consumption: additive `discovery` field on the EXISTING
  studio envelope** (`GET /api/ui/jobs/{id}/studio`), `null` = zero-is-valid
  (the S4a/S5b additive-envelope pattern). NO new endpoint family; S6b reads
  it like every other stage section.
- **D-S6a-5 — Eval bar (the GO/NO-GO fence).** Frozen in §6 BEFORE any eval
  run exists, so the bar cannot be moved to fit the result. NO-GO is a
  SUCCESSFUL lane outcome (card lane B6): the verdict is recorded, S6b (B7)
  is skipped, and the studio ships the honest "discovery unavailable" state.

## 4. Contract draft (for the BUILD sub-step; nothing ships without eval GO)

Artifact `discovery.json` in the job dir (`schema_version=1`, canonical
`model_dump_json(indent=2)` + newline, zero-is-valid):

```python
class DiscoveryEntry(BaseModel):          # per candidate
    cand_id: str
    relevance: int                        # 0-10, integers only
    reason: str                           # one line, grounded in the transcript
    suggested_in: float | None = None     # optional refinement, within
    suggested_out: float | None = None    #   start-8 .. end+8 (SUGGEST_SLACK)

class DiscoveryArtifact(BaseModel):       # discovery.json
    schema_version: int = 1
    prompt: str                           # the exact user prompt
    model: str                            # cfg.llm.model at run time
    created_at: str                       # ISO timestamp (audit honesty)
    entries: list[DiscoveryEntry]         # ALL candidates, artifact order
```

- Prompt: NEW `DISCOVERY_SYSTEM` in `src/clipper/prompts.py`
  (`SCORING_SYSTEM` and `METADATA_SYSTEM` untouched — M5 contract frozen).
  JSON-only output, one entry per candidate, same order; relevance rubric
  harsh like scoring's (most candidates 3–6 for any given prompt).
- Reuse: `scoring.build_context` (transcript + ±10 s context),
  `scoring.pack_batches` (≤5/batch, 6000-token budget), the M5b
  retry-then-degrade shape from `stages/score.py::_score_batch`, and
  `MockLLM` for all tests. No new deps; managed Ollama only.
- Mirrors (BUILD sub-step): enqueue rides the durable-task lane (S6b decides
  queue.py vs RunQueue per queue.py's one-supervisor rule); a JSON mirror
  serves the latest pass + errors as `{"error": ...}` (T1b JSON-only rule).

## 5. Latency / cost estimate (ESTIMATE — the eval must MEASURE, not trust)

Per discovery pass on the TED fixture (≤20 candidates → ≤4 batches):

| leg | estimate | basis |
|---|---|---|
| model load (cold) | 30–60 s | gemma4:12b 8.0 GB → P100 |
| per batch | 20–90 s | prompt ~2–4k tok (context ±10 s), completion ≤ `num_predict=2048` (thinking model, `think=false`), P100 decode |
| full pass (warm) | ~1.5–6 min | 2–4 sequential batches; `timeout_s=300` per call |
| cost | $0 | local managed Ollama (D5 budget: advisory pass only) |

Same workload shape as M5 scoring (which already fits the runtime); the eval
records the real numbers.

## 6. EVALUATION protocol (frozen bar — user-supervised session)

> **RUNNER (added 2026-12-14):** the whole protocol below is one command —
> `scripts/discovery_eval.py --job-id <id> --out /tmp/discovery-eval.md`
> (dry-run variant `--dry-run` proves the plumbing on CPU with MockLLM and
> is NOT a verdict; it was proven against job `dc8a9a98…`, 6 candidates /
> 2 batches). The runner executes the 4 frozen prompts, applies the M5b
> retry-then-degrade shape, computes G2/G4/G5 automatically, marks G1 as
> the human eyeball, and prints a report ready to paste into §8. The TED
> fixture job dir no longer exists on disk — use `dc8a9a9884c04480b4ac07d572f621dd`
> or any job with `candidates.json`.

**Conditions (hardware rules):** strata server STOPPED (it holds GPU0 7 GB +
GPU1 15.5 GB + GPU2 6.3 GB and serves the coding agent — an unattended
session must never compete with it), coding agent stopped, GPU1 free
(`MIN_FREE_VRAM_MIB=12000` guard in `llm_runtime` must pass; as of
2026-12-12 NO GPU qualifies: GPU1 free ≈ 0.8 GB, GPU2 free ≈ 10 GB).
`gemma4:12b` is already in the model store — NO download.

**Run:** on a job with a completed `candidates.json` (TED fixture
`7d187d989c2b453f838048b1aa2d1155`, or any ingested job run through M4),
execute 4 DISTINCT prompts through the real managed runtime:

1. "Moment most likely to go viral on social media"
2. "The most surprising fact in this video"
3. "The most useful practical advice"
4. "The funniest moment"

**GO bar (ALL must hold):**
- G1 Plausibility: for each prompt, the top-1 candidate's transcript window
  is plausibly responsive to the prompt (human eyeball, recorded).
- G2 Prompt-sensitivity: the top-1 (or top-3 ordering) DIFFERS across at
  least 3 of the 4 prompts — a constant ranking = the model ignores the
  prompt = NO-GO.
- G3 Grounding: every `reason` references something actually in that
  candidate's transcript (no invented facts — same honesty rule as metadata).
- G4 Schema integrity: ≥90% of batches return schema-valid JSON without
  manual repair (retry-then-degrade already covers stragglers).
- G5 Latency: full pass (warm) ≤ 10 min on the P100; numbers recorded.

**Verdict recording:** paste prompt → ranked table + timings into this file
(§8), flip D-S6a-5 to GO/NO-GO, then BUILD (GO) or record NO-GO + skip S6b
(NO-GO) per the card.

## 7. Why EVAL+BUILD could not run in the loop session (evidence, 2026-12-12)

- `nvidia-smi` at lane time: GPU0 7032/8192 MiB used, GPU1 15597/16384 MiB
  used, GPU2 6355/16384 MiB used — all held by pid 3889028 = the **strata
  server** (`qwen4-35b-a3b-ud-q4_k_xl`, `--serve`), i.e. the process serving
  THIS session's own inference. Loop hard rule: never disturb it.
- Even ignoring that, the runtime's own guard (`MIN_FREE_VRAM_MIB=12000`)
  refuses to spawn on any current GPU (max free ≈ 10 GB on GPU2).
- Standing hardware rule: "The PI/coding agent must be stopped before real
  (non-mock) LLM runs." An unattended loop session cannot stop itself.
⇒ EVAL is a user-supervised-session task; recorded in BLOCKED.md and the
loop plan SKIP section.

## 8. Evaluation results

_(empty — awaiting the supervised session; paste prompt → ranked tables +
timings here, then flip D-S6a-5.)_