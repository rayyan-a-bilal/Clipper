/** product-refinement F6 — the Discover stage: honest status panel
 * (card docs/spec/cards/product-refinement-2026-12-13.md §F6,
 * decisions D-F6-1…3; design source docs/spec/studio-discovery.md).
 *
 * PENDING branch: the S6a eval verdict is EVAL-PENDING, so this stage
 * states the truth instead of shipping fake UI over hypothetical data
 * (the B7 no-fake-UI rule binds). What discovery IS, the frozen design
 * decisions, the frozen eval bar, the current status + why, and the
 * exact unblock path. NO backend surface, NO fetch, NO prompt input —
 * the built stage ships only if the verdict is GO (D-F6-1); a NO-GO
 * verdict re-aims this panel to the permanent "discovery unavailable"
 * state (D-S6a-5 wording, D-F6-3).
 */
import { Info } from "lucide-react";

import { GlassCard, GlassPanel, QuietBadge } from "./bits";

/** The frozen design decisions (studio-discovery.md §3) — compact,
 * named, never paraphrased into new semantics. */
const DECISIONS: [string, string][] = [
  ["D-S6a-1", "Discovery re-ranks the EXISTING M4 candidate corpus for your prompt (no fresh-window generation)."],
  ["D-S6a-2", "Advisory stage — it never alters scoring, selection, layout or render; an LLM failure degrades discovery to absent, never fails the job."],
  ["D-S6a-3", "One latest pass per job: the artifact stores the newest prompt's ranking, overwritten by the next pass."],
  ["D-S6a-4", "The built stage will read an additive field on the existing studio envelope — zero new endpoint families."],
  ["D-S6a-5", "A frozen GO/NO-GO eval bar (G1–G5 below) was fixed BEFORE any eval run; NO-GO is a successful, honest outcome."],
];

/** The frozen eval bar (studio-discovery.md §6) — all five must hold. */
const EVAL_GATES: [string, string][] = [
  ["G1", "Plausibility — the top candidate's window is plausibly responsive to the prompt."],
  ["G2", "Prompt-sensitivity — the ranking differs across at least 3 of 4 prompts (a constant ranking is a NO-GO)."],
  ["G3", "Grounding — every reason references something actually in that candidate's transcript."],
  ["G4", "Schema integrity — ≥90% of batches return schema-valid JSON without repair."],
  ["G5", "Latency — a full warm pass on the target GPU in ≤ 10 minutes."],
];

export function DiscoverStage() {
  return (
    <div data-role="discover-stage" className="min-w-0">
      <GlassPanel className="min-w-0 p-4 sm:p-6">
        <div className="flex min-w-0 flex-wrap items-center justify-between gap-2">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-ink-soft">
            discover — status
          </h2>
          <QuietBadge
            text="EVAL-PENDING"
            title="Prompt-conditioned discovery awaits the frozen GO/NO-GO evaluation — a user-supervised GPU session"
          />
        </div>

        <p className="mt-3 max-w-prose text-sm text-ink-soft">
          Prompt-driven clip discovery will let you ask things like{" "}
          <span className="text-ink">“the moment most likely to go viral”</span>{" "}
          and rank this job's candidates against that prompt. It re-ranks the
          existing M4 candidate corpus — it can only rank moments the
          candidates stage already found, never invent new ones. It is
          advisory: it never changes what the pipeline produced.
        </p>

        <div className="mt-4 grid min-w-0 gap-3 lg:grid-cols-2">
          <GlassCard className="min-w-0 p-3">
            <h3 className="text-xs font-semibold text-ink">
              Design (frozen, studio-discovery.md §3)
            </h3>
            <ul className="mt-2 flex min-w-0 flex-col gap-1.5">
              {DECISIONS.map(([id, text]) => (
                <li key={id} className="min-w-0 text-xs text-ink-soft">
                  <span className="font-mono text-[0.6875rem] text-ink">
                    {id}
                  </span>{" "}
                  — {text}
                </li>
              ))}
            </ul>
          </GlassCard>
          <GlassCard className="min-w-0 p-3">
            <h3 className="text-xs font-semibold text-ink">
              Eval bar (frozen before any run — §6)
            </h3>
            <ul className="mt-2 flex min-w-0 flex-col gap-1.5">
              {EVAL_GATES.map(([id, text]) => (
                <li key={id} className="min-w-0 text-xs text-ink-soft">
                  <span className="font-mono text-[0.6875rem] text-ink">
                    {id}
                  </span>{" "}
                  — {text}
                </li>
              ))}
            </ul>
          </GlassCard>
        </div>

        <GlassCard className="mt-3 min-w-0 p-3">
          <h3 className="inline-flex items-center gap-1.5 text-xs font-semibold text-ink">
            <Info size={13} aria-hidden /> Current status — EVAL-PENDING
          </h3>
          <p className="mt-2 max-w-prose text-xs text-ink-soft">
            The evaluation needs real local LLM inference in a
            user-supervised session: the strata server currently holds all
            three GPUs, and the runtime's free-VRAM guard fails on every
            card. An unattended session must never disturb it, so the
            verdict has not been reached — and nothing gets built over
            hypothetical results.
          </p>
          <p className="mt-2 max-w-prose text-xs text-ink-soft">
            How to unblock: see{" "}
            <span className="font-mono text-[0.6875rem] text-ink">
              BLOCKED.md
            </span>{" "}
            and{" "}
            <span className="font-mono text-[0.6875rem] text-ink">
              docs/spec/studio-discovery.md §6–§8
            </span>{" "}
            — the full protocol, hardware conditions, and the results-paste
            section live there. On a GO verdict the built stage replaces
            this panel; on NO-GO this becomes the permanent “discovery
            unavailable” state.
          </p>
        </GlassCard>
      </GlassPanel>
    </div>
  );
}