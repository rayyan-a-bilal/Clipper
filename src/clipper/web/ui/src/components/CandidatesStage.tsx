/** product-refinement F5 — the candidates stage: the candidate registry
 * INSIDE the studio (card docs/spec/cards/product-refinement-2026-12-13.md
 * §F5, decisions D-F5-1…3).
 *
 * NAVIGATION-ONLY (D-F5-2): the stage renders and links — it never
 * mutates. Selection and the QC action surface stay on the job page
 * until its retirement lane. Row deep-links — UX-3 (D-UX3-3.1) moved
 * them IN-STUDIO: a SELECTED candidate whose persisted refined cut
 * matches a studio region window exactly joins to that clip's studio
 * destination via the frozen law (rendered -> export review,
 * unrendered -> reframe; D-UX3-2) and NEVER leaves the studio; a miss
 * (trimmed plan, stale server) or an unselected row falls back to the
 * job page (the QC surface — rows without a clip have nothing to
 * select).
 *
 * HONESTY (D-F5-3): the decision vocabulary is EXACTLY the job page's
 * (selected / suppressed by / gated out / cut rejected / not selected —
 * parity-pinned). Quick jobs carry weighted 0.0 by construction (no
 * scoring pass) — the score pill is gated on the job mode, the S3
 * convention. Zero-is-valid everywhere: pending artifacts render the
 * helper's own note; zero rows is a designed empty state; a stale
 * server without the registry field says so (ExportStage precedent).
 */
import { ExternalLink, MonitorPlay } from "lucide-react";

import type { UiRegistryRow, UiStudioRegion } from "../lib/api";
import { clipDestination, studioClipHash } from "../lib/studionav";
import { fmtTime } from "../lib/util";
import { GlassCard, GlassPanel, QuietBadge, scoreTone } from "./bits";

/** The refined-cut → region join tolerance (seconds). The selection
 * stage persists the refined cut and the plan window carries it
 * verbatim, so exact matches dominate; the epsilon only absorbs float
 * serialization. Never wider — a sloppy join would deep-link to the
 * WRONG clip, which honesty forbids. */
const JOIN_EPS_S = 0.01;

/** The job page's decision vocabulary, EXACTLY (JobDetailPage
 * RegistryRow) — parity-pinned in the F5 test file, never re-invented. */
function decisionOf(row: UiRegistryRow): string {
  if (row.selected) return "selected";
  if (row.suppressed_by) return `suppressed by ${row.suppressed_by}`;
  if (row.eligible === false) return "gated out";
  if (row.cut_reject_reason) return "cut rejected";
  return "not selected";
}

function ScorePill({ weighted }: { weighted: number | null }) {
  if (weighted === null) {
    return <span className="font-mono text-xs text-ink-soft">—</span>;
  }
  return (
    <span
      className={`inline-block rounded border px-1.5 py-0.5 font-mono text-xs tabular-nums ${scoreTone(weighted)}`}
      title="weighted score (M5 selection pass)"
    >
      {weighted.toFixed(1)}
    </span>
  );
}

export function CandidatesStage({
  jobId,
  registry,
  mode,
  regions,
}: {
  jobId: string;
  /** The studio envelope's additive registry field (D-F5-1) — undefined
   * on a stale server (the honest caught-up state, never blanks). */
  registry?: { available: boolean; note: string | null; rows: UiRegistryRow[] };
  /** The job's pipeline mode — quick jobs get NO score pill (the
   * weighted value is 0.0 by construction; D-F5-3). */
  mode: string;
  /** The studio envelope's clip regions — the deep-link join target
   * for selected rows (D-F5-2). */
  regions: UiStudioRegion[];
}) {
  const jobHref = `#/job/${encodeURIComponent(jobId)}`;

  /** Selected + exact refined-cut match → the clip's IN-STUDIO
   * destination (D-UX3-2 law — rendered reviews at export, unrendered
   * shapes at reframe); otherwise the job page (the QC surface).
   * Links, never actions. */
  const hrefFor = (row: UiRegistryRow): { href: string; label: string; title: string } => {
    if (row.selected && row.refined) {
      const hit = regions.find(
        (r) =>
          Math.abs(r.start - row.refined![0]) <= JOIN_EPS_S &&
          Math.abs(r.end - row.refined![1]) <= JOIN_EPS_S,
      );
      if (hit) {
        const dest = clipDestination(hit);
        return {
          href: studioClipHash(jobId, dest, hit.clip_id),
          label: "open in studio",
          title:
            dest === "export"
              ? "open in the studio — rendered review at export"
              : "open in the studio — reframe this clip",
        };
      }
    }
    return {
      href: jobHref,
      label: "manage in QC",
      title: "open the job page — QC and selection actions live there",
    };
  };

  const rows = registry?.available ? registry.rows : [];
  const quick = mode === "quick";

  return (
    <div data-role="candidates-stage" className="min-w-0">
      <GlassPanel className="min-w-0 p-4 sm:p-6">
        <div className="flex min-w-0 flex-wrap items-center justify-between gap-2">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-ink-soft">
            {registry?.available ? `candidates — ${rows.length}` : "candidates"}
          </h2>
          {registry?.available && rows.length > 0 && !quick && (
            <span className="text-[0.6875rem] text-ink-soft">
              scores and gate decisions from the selection pass — selection
              actions live on the job page
            </span>
          )}
        </div>

        {registry === undefined ? (
          <p className="mt-3 rounded-r1 border border-line bg-paper p-3 text-xs text-ink-soft">
            This server does not expose the candidate registry yet — restart
            the web service to load the current build.
          </p>
        ) : !registry.available ? (
          <p className="mt-3 text-sm text-ink-soft">
            candidate registry: {registry.note}
          </p>
        ) : rows.length === 0 ? (
          <p className="mt-3 text-sm text-ink-soft">
            No candidates yet — the candidates stage fills this registry once
            the pipeline runs.
          </p>
        ) : (
          <>
            {quick && (
              <p className="mt-2 text-xs text-ink-soft">
                Quick mode — clips were split without a scoring pass, so there
                are no weighted scores to show.
              </p>
            )}
            <ul className="mt-3 flex min-w-0 flex-col gap-1.5">
              {rows.map((row) => {
                const link = hrefFor(row);
                return (
                  <li key={row.cand_id} data-role="candidate-row" className="min-w-0">
                    <GlassCard className="flex min-w-0 flex-wrap items-center gap-2 px-3 py-2">
                      <span
                        className="font-mono text-xs tabular-nums text-ink"
                        title={`candidate ${row.cand_id}`}
                      >
                        {fmtTime(row.start)}–{fmtTime(row.end)}
                        <span className="text-ink-soft">
                          {" "}
                          · {fmtTime(row.duration)}
                        </span>
                      </span>
                      {quick ? (
                        <QuietBadge
                          text="quick"
                          title="Quick mode — split into clips, no scoring pass"
                        />
                      ) : (
                        <ScorePill weighted={row.weighted} />
                      )}
                      <span
                        className="min-w-0 truncate text-xs text-ink-soft"
                        title={
                          row.gate_reasons.join("; ") ||
                          row.cut_reject_reason ||
                          undefined
                        }
                      >
                        {decisionOf(row)}
                      </span>
                      <a
                        href={link.href}
                        title={link.title}
                        className="ml-auto inline-flex min-w-0 shrink-0 items-center gap-1 text-xs font-medium text-ink hover:text-accent-deep"
                      >
                        {link.label === "open in studio" ? (
                          <MonitorPlay size={13} aria-hidden />
                        ) : (
                          <ExternalLink size={11} aria-hidden />
                        )}
                        {link.label} →
                      </a>
                    </GlassCard>
                  </li>
                );
              })}
            </ul>
          </>
        )}
      </GlassPanel>
    </div>
  );
}
