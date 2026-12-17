/** Shared job-row surface (dashboard-evolution D1, D-D1-3, 2026-12-12).
 *
 * ONE copy of the jobs-list behavior, consumed by ProjectsPage
 * (`#/projects` — the management surface; since product-refinement F1,
 * 2026-12-13, Home no longer renders job rows or action machinery — it
 * only shares ClipThumbs + RunqSummary): the row, the rendered-clip
 * thumbnail strip, the RUN/RE-RUN/delete action hook (C1/P5c runq
 * derivation, R-a delete animation → dock inbox, the T1mirror JSON
 * endpoints), the pure RUN-gating derivation, and the quiet-when-idle
 * queue summary line (M12-5). Extracted wholesale from JobsPage — no
 * second copy of any of it. */
import { forwardRef, useState } from "react";
import { motion } from "framer-motion";
import { postApi, type UiJob, type UiRunQueue } from "../lib/api";
import { gridItemVariants } from "../lib/motion";
import { useNotify } from "../lib/notify";
import { ago, prettyTitle } from "../lib/util";
import { QuietBadge, StateBadge } from "./bits";

export type JobAction = "run" | "rerun" | "delete";

/** RUN/RE-RUN/badge gating derived from the job state + the queue
 * snapshot (C1/P5c D-C1-2): "queued" alone cannot tell a running job from
 * one waiting for a slot or one never enqueued. ONE pure helper both the
 * list row and the grid card consume. */
export function runActionState(job: UiJob, runq: UiRunQueue | null) {
  const inFlight = (runq?.running ?? []).includes(job.job_id);
  const waiting = (runq?.pending ?? []).includes(job.job_id);
  return {
    inFlight,
    waiting,
    showRun: job.state === "queued" && !inFlight && !waiting,
    /* already enqueued and waiting for a free slot — RUN would be a
     * guaranteed 409; the badge is the honest state, not new semantics */
    showQueueBadge: waiting || (job.state === "queued" && inFlight),
    showRerun: job.state === "failed",
    showRunning: job.state === "running",
  };
}

/** The action machinery (confirm → mirror → dock inbox).
 * `onDeleted` lets the owning page drop the row from ITS list — SP-10
 * (D-SP10-3): presence drives the exit now, so the drop is IMMEDIATE
 * and AnimatePresence plays the framer exit; `onRan` is the post-run
 * reload. */
export function useJobActions(onDeleted: (job: UiJob) => void, onRan: () => void) {
  const { toast, note } = useNotify();
  const [busyId, setBusyId] = useState<string | null>(null);

  async function act(job: UiJob, action: JobAction) {
    if (action === "delete") {
      const ok = window.confirm(
        "Delete this job for good? Every clip, stage row, the export set " +
          "and the downloaded source file are removed. Unfinished outbox " +
          "posts must be cancelled first.",
      );
      if (!ok) return;
    }
    setBusyId(job.job_id);
    try {
      if (action === "delete") {
        // G6 (T1mirror): the jobs-delete MIRROR — the SPA must not call
        // a classic route.
        await postApi(`/api/ui/jobs/${job.job_id}/delete`);
        // SP-10 (D-SP10-3): presence drives the exit — the job leaves
        // the list the MOMENT the mirror returns; AnimatePresence plays
        // the gridItemVariants exit while the surviving cards glide into
        // the gap. The old 160 ms hand-rolled timer is retired.
        onDeleted(job);
        note(
          `Job deleted — ${prettyTitle(job.source_path) || job.job_id.slice(0, 8)}`,
          "ok",
        );
        toast("Job deleted (files removed).", "ok");
      } else {
        // G3 (T1mirror): the run/rerun JSON mirror — the server owns the
        // message copy (runs.RUN_QUEUED_MSG / RERUN_QUEUED_MSG).
        const r = await postApi(`/api/ui/jobs/${job.job_id}/${action}`);
        toast(r.message || "done", "ok");
        onRan();
      }
    } catch (e) {
      toast(
        e instanceof Error ? e.message : `Could not ${action} the job.`,
        "err",
      );
    } finally {
      setBusyId(null);
    }
  }

  return { act, busyId };
}

/** The live queue line (C1/P5c D-C1-1): N running · M waiting over the
 * configured slots. Zero-is-valid: an idle queue renders NOTHING
 * (M12-5 quiet-when-idle discipline). */
export function RunqSummary({ runq }: { runq: UiRunQueue | null }) {
  if (!runq || (runq.running.length === 0 && runq.pending.length === 0)) {
    return null;
  }
  return (
    <p
      data-role="runq-summary"
      className="rounded border border-line bg-card px-3 py-2 text-xs text-ink-soft"
    >
      {runq.running.length} running
      {runq.pending.length > 0 && <> · {runq.pending.length} waiting</>} —{" "}
      {runq.slots} concurrent slot{runq.slots === 1 ? "" : "s"}
    </p>
  );
}

/** SP-10 (D-SP10-1/2/7): the row IS a framer grid item — `layout` +
 * gridItemVariants (the retired hand-rolled pair carried verbatim) inside
 * the page's AnimatePresence; the forwardRef lands on the motion element
 * so popLayout can measure the exiting card. */
export const JobRow = forwardRef<
  HTMLLIElement,
  {
    job: UiJob;
    runq: UiRunQueue | null;
    busy: boolean;
    onAct: (action: JobAction) => void;
  /** SX-2 (D-SX2-8): the row stays dumb — the caller (ProjectsPage)
   * owns the shared useSourceProject hook; the row only renders the
   * trigger when the job actually carries a source link. */
  onFromSource?: (sourceId: string) => void;
  /** SX-4 (D-SX4-5): bulk-select is ADDITIVE — both props absent
   * renders the byte-identical row (the jobs list never selects). */
    selected?: boolean;
    onToggleSelect?: (jobId: string) => void;
  }
>(function JobRow(
  {
    job,
    runq,
    busy,
    onAct,
    onFromSource,
    selected,
    onToggleSelect,
  },
  ref,
) {
  const title = prettyTitle(job.source_path) || job.job_id;
  // F2 (card §0.2): the row's primary target IS the studio — grid and
  // list agree (JobRow is the Projects list view); the QC/job-detail
  // surface stays an explicit secondary action (retirement is user-gated).
  const primary = `#/job/${job.job_id}/studio`;
  const qc = `#/job/${job.job_id}`;
  return (
    <motion.li
      ref={ref}
      layout
      data-role="grid-item"
      variants={gridItemVariants}
      exit="exit"
      className="rounded border border-line bg-card"
    >
      {/* S2d (user phone review): on phones the row STACKS — the action
       * column used to eat ~112px beside the content anchor, crushing the
       * title/thumb column to ~59px. Desktop (sm+) keeps the one-line row. */}
      <div className="flex min-w-0 flex-col gap-2 p-3 sm:flex-row sm:items-start sm:gap-3">
        {onToggleSelect && (
          <label className="flex shrink-0 items-center self-start py-1.5">
            <input
              type="checkbox"
              checked={!!selected}
              onChange={() => onToggleSelect(job.job_id)}
              aria-label={`select project ${title}`}
              data-role="job-select"
              className="h-4 w-4 accent-(--color-accent-deep)"
            />
          </label>
        )}
        <a
          href={primary}
          title="open the studio for this project"
          className="flex min-w-0 flex-1 items-start gap-3"
        >
          <span className="flex w-14 shrink-0 flex-col items-center rounded bg-paper py-1.5">
            <b className="text-lg font-semibold tabular-nums leading-none">
              {job.clip_count}
            </b>
            <span className="text-[0.6875rem] uppercase tracking-wide text-ink-soft">
              clip{job.clip_count === 1 ? "" : "s"}
            </span>
          </span>
          <span className="flex min-w-0 flex-1 flex-col gap-1">
            <span className="truncate text-sm font-medium text-ink" title={title}>
              {title}
            </span>
            {job.thumbs && job.thumbs.length > 0 && (
              <ClipThumbs thumbs={job.thumbs} renderedCount={job.rendered_count ?? 0} />
            )}
            <span className="flex flex-wrap items-center gap-1.5">
              <StateBadge state={job.state} />
              {job.mode === "quick" && (
                <QuietBadge text="quick" title="Quick mode — split into clips, no scoring pass" />
              )}
              {job.format && job.format !== "tiktok" && (
                <QuietBadge text={job.format} title={`Output format: ${job.format}`} />
              )}
              <span className="text-xs text-ink-soft">
                {job.niche || "general"} · {ago(job.created_at)}
              </span>
            </span>
            <span className="truncate font-mono text-[0.6875rem] text-ink-soft" title={job.source_path}>
              {job.job_id}
            </span>
          </span>
        </a>
        {job.source_id && onFromSource && (
          <button
            type="button"
            onClick={() => onFromSource(job.source_id as string)}
            className="glass-ctl self-start rounded-pill border border-glass-edge px-2.5 py-1 text-xs font-medium text-ink"
            title="start another project from the vault source this one came from"
            data-role="new-project-from-source"
          >
            New project from source
          </button>
        )}
        <a
          href={qc}
          className="self-start text-xs font-medium text-ink-soft hover:text-accent-deep"
          title="open the QC / job detail page (clip registry, stages, QC actions)"
        >
          QC / job detail
        </a>
        <JobActions
          job={job}
          runq={runq}
          busy={busy}
          onAct={onAct}
        />
      </div>
    </motion.li>
  );
});

/** The action column shared by the row and the grid card — same gating,
 * same mirrors, same copy. `vertical` = the list-row layout (column on
 * sm+); the grid card footer passes false for a wrapping row. */
export function JobActions({
  job,
  runq,
  busy,
  onAct,
  vertical = true,
}: {
  job: UiJob;
  runq: UiRunQueue | null;
  busy: boolean;
  onAct: (action: JobAction) => void;
  vertical?: boolean;
}) {
  const gating = runActionState(job, runq);
  return (
    <span
      className={`flex shrink-0 items-center justify-end gap-1.5 ${
        vertical ? "flex-row sm:flex-col sm:items-end" : "flex-row flex-wrap"
      }`}
    >
      {gating.showRun && (
        <button
          type="button"
          disabled={busy}
          onClick={() => onAct("run")}
          className="rounded border border-line bg-card px-3 py-1.5 text-xs font-semibold hover:border-accent/40 disabled:opacity-50"
        >
          RUN →
        </button>
      )}
      {gating.showQueueBadge && (
        <QuietBadge
          text={gating.inFlight ? "starting" : "waiting for a slot"}
          title={
            gating.inFlight
              ? "the run queue picked this job up — the pipeline starts at the next moment"
              : "queued behind a busy slot — it starts when one frees up"
          }
        />
      )}
      {gating.showRerun && (
        <button
          type="button"
          disabled={busy}
          onClick={() => onAct("rerun")}
          className="rounded border border-line bg-card px-3 py-1.5 text-xs font-semibold hover:border-accent/40 disabled:opacity-50"
        >
          RE-RUN →
        </button>
      )}
      {gating.showRunning && (
        <span
          className="text-xs text-ink-soft"
          title={
            runq
              ? `the pipeline runs server-side — ${runq.slots} concurrent job${runq.slots === 1 ? "" : "s"} at a time`
              : "the pipeline runs server-side"
          }
        >
          pipeline running
        </span>
      )}
      <button
        type="button"
        disabled={busy}
        onClick={() => onAct("delete")}
        title="delete this job for good — clips, stage rows, exports and the downloaded source are removed"
        className="rounded border border-transparent px-3 py-1.5 text-xs font-medium text-ink-soft hover:border-err/40 hover:text-err disabled:opacity-50"
      >
        delete
      </button>
    </span>
  );
}

/** Rendered-clip thumbnail strip (old-dashboard parity, user ask
 * 2026-12-11): up to 5 thumbs + "+N more". Craft notes:
 *  - the artifact leads the card (design-repass rule 6) — real pixels,
 *    never an icon placeholder;
 *  - lazy + async-decode, paper placeholder behind (loading state);
 *  - a 404 thumbnail hides itself — a broken-image icon is never shown;
 *  - 48px height (8pt scale), 2px radius (inner < outer per the nested-
 *    radius rule), motion-free: the strip is evidence, not a toy. */
export function ClipThumbs({
  thumbs,
  renderedCount,
}: {
  thumbs: NonNullable<UiJob["thumbs"]>;
  renderedCount: number;
}) {
  const extra = renderedCount - thumbs.length;
  return (
    <span className="flex min-w-0 max-w-full items-center gap-1.5 overflow-x-auto">
      {thumbs.map((t) => (
        <img
          key={t.clip_id}
          src={t.url}
          alt=""
          loading="lazy"
          decoding="async"
          onError={(e) => {
            e.currentTarget.style.display = "none";
          }}
          className="h-12 w-auto shrink-0 rounded-xs border border-line bg-paper transition-opacity duration-150 hover:opacity-80"
        />
      ))}
      {extra > 0 && (
        <span className="text-[0.6875rem] tabular-nums text-ink-soft">
          +{extra} more
        </span>
      )}
    </span>
  );
}