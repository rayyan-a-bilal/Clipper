/** Jobs list page (card R1) — the SPA's first real page.
 *
 * Mirrors the Jinja jobs page semantics one-for-one:
 *  - attention groups: Needs you (awaiting_qc + failed) · In flight
 *    (queued + running) · Done (collapsible, persisted) · Other — a
 *    state nobody knows can NEVER make a job invisible.
 *  - row actions: RUN (queued) · RE-RUN (failed) · delete (confirm,
 *    R-a: row animates out ≤150 ms + lands in the Activity dock inbox).
 *  - polls /api/ui/jobs every 2.5 s ONLY while a job is queued/running
 *    (M12-5 cadence discipline — idle pages cost zero requests).
 *  - New-job-from-URL form without a Client field (R-d).
 * Headline carries real counts (D2 discipline): "Jobs — N clips ·
 * M awaiting review". */
import { ChevronRight } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import {
  getJson,
  postApi,
  type JobsEnvelope,
  type UiJob,
  type UiRunQueue,
} from "../lib/api";
import { useNotify } from "../lib/notify";
import { ago, prettyTitle } from "../lib/util";
import { QuietBadge, StateBadge } from "../components/bits";
import { NewJobForm } from "./NewJobForm";

const POLL_MS = 2500;
const DONE_KEY = "clipper.ui.donegroup";

interface Group {
  key: string;
  title: string;
  jobs: UiJob[];
}

function groupJobs(jobs: UiJob[]): Group[] {
  const pick = (states: string[]) => jobs.filter((j) => states.includes(j.state));
  const attention = pick(["awaiting_qc", "failed"]);
  const inflight = pick(["queued", "running"]);
  const done = pick(["done"]);
  const rest = jobs.filter(
    (j) =>
      !["awaiting_qc", "failed", "queued", "running", "done"].includes(j.state),
  );
  return [
    { key: "attention", title: "Needs you", jobs: attention },
    { key: "inflight", title: "In flight", jobs: inflight },
    { key: "done", title: "Done", jobs: done },
    { key: "other", title: "Other", jobs: rest },
  ].filter((g) => g.jobs.length > 0);
}

type Action = "run" | "rerun" | "delete";

export function JobsPage() {
  const { toast, note } = useNotify();
  const [jobs, setJobs] = useState<UiJob[] | null>(null);
  /* C1/P5c: the run-queue state (additive `runq` field, D-C1-1) — null on
   * a stale server or an unwired queue; the page degrades to the plain
   * DB-state view, never breaks. */
  const [runq, setRunq] = useState<UiRunQueue | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [leaving, setLeaving] = useState<ReadonlySet<string>>(new Set());
  const [busyId, setBusyId] = useState<string | null>(null);
  const [doneOpen, setDoneOpen] = useState(
    () => localStorage.getItem(DONE_KEY) !== "closed",
  );

  const load = useCallback(async () => {
    try {
      const env = await getJson<JobsEnvelope>("/api/ui/jobs");
      setJobs(env.jobs);
      setRunq(env.runq ?? null);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "could not load jobs");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  // Poll ONLY while a run is in flight (M12-5: the list refreshes itself
  // while the pipeline works; idle pages stay quiet). C1/P5c (D-C1-3):
  // the trigger also keys on `runq.busy` — it covers the enqueue →
  // DB-state-flip window of a multi-slot queue.
  const dbBusy = (jobs ?? []).some(
    (j) => j.state === "queued" || j.state === "running",
  );
  const shouldPoll = dbBusy || (runq?.busy ?? false);
  useEffect(() => {
    if (!shouldPoll) return;
    const t = setInterval(() => void load(), POLL_MS);
    return () => clearInterval(t);
  }, [shouldPoll, load]);

  async function act(job: UiJob, action: Action) {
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
        // G6 (T1mirror): the jobs-delete MIRROR — the classic POST route
        // is a T1b deletion candidate; the SPA must not call it.
        await postApi(`/api/ui/jobs/${job.job_id}/delete`);
        // R-a: the row animates out (≤150 ms, reduced-motion safe via
        // the global CSS rule) then lands in the dock's inbox.
        setLeaving((s) => new Set(s).add(job.job_id));
        window.setTimeout(() => {
          setJobs((js) => (js ? js.filter((j) => j.job_id !== job.job_id) : js));
          setLeaving((s) => {
            const next = new Set(s);
            next.delete(job.job_id);
            return next;
          });
        }, 160);
        note(`Job deleted — ${prettyTitle(job.source_path) || job.job_id.slice(0, 8)}`, "ok");
        toast("Job deleted (files removed).", "ok");
      } else {
        // G3 (T1mirror): the run/rerun JSON mirror — the server owns the
        // message copy (runs.RUN_QUEUED_MSG / RERUN_QUEUED_MSG).
        const r = await postApi(`/api/ui/jobs/${job.job_id}/${action}`);
        toast(r.message || "done", "ok");
        void load();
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

  const totalClips = (jobs ?? []).reduce((n, j) => n + j.clip_count, 0);
  const awaiting = (jobs ?? []).filter((j) => j.state === "awaiting_qc").length;

  return (
    <div className="flex min-w-0 flex-col gap-4">
      <header className="flex flex-wrap items-baseline justify-between gap-2">
        <h1 className="text-2xl font-medium tracking-tight">Jobs</h1>
        {jobs && jobs.length > 0 && (
          <p className="text-sm text-ink-soft">
            {totalClips} clip{totalClips === 1 ? "" : "s"}
            {awaiting > 0 && <> · {awaiting} awaiting review</>}
          </p>
        )}
      </header>

      {/* C1/P5c (D-C1-1/D-C1-2): the live queue line — N running · M
       * waiting over the configured slots. Zero-is-valid: an idle queue
       * renders NOTHING (M12-5 quiet-when-idle discipline). */}
      {runq && (runq.running.length > 0 || runq.pending.length > 0) && (
        <p
          data-role="runq-summary"
          className="rounded border border-line bg-card px-3 py-2 text-xs text-ink-soft"
        >
          {runq.running.length} running
          {runq.pending.length > 0 && <> · {runq.pending.length} waiting</>}{" "}
          — {runq.slots} concurrent slot{runq.slots === 1 ? "" : "s"}
        </p>
      )}

      {error && jobs === null && (
        <div className="rounded border border-err/40 bg-card p-4 text-sm text-err">
          could not load jobs — {error}
        </div>
      )}

      {jobs !== null && jobs.length === 0 && (
        <div className="flex flex-col gap-4">
          <p className="rounded border border-line bg-card p-6 text-center text-sm text-ink-soft">
            No jobs yet — queue the first one from a link or a video file.
          </p>
          <NewJobForm prominent onQueued={() => void load()} />
        </div>
      )}

      {jobs !== null && jobs.length > 0 && (
        <>
          <div>
            <NewJobForm onQueued={() => void load()} prominent={false} />
          </div>
          {groupJobs(jobs).map((g) => (
            <section key={g.key} aria-label={g.title}>
              {g.key === "done" ? (
                <button
                  type="button"
                  aria-expanded={doneOpen}
                  onClick={() => {
                    setDoneOpen((o) => {
                      localStorage.setItem(DONE_KEY, o ? "open" : "closed");
                      return !o;
                    });
                  }}
                  className="mb-2 flex items-center gap-2 text-[0.6875rem] font-semibold uppercase tracking-wide text-ink-soft hover:text-ink"
                >
                  <ChevronRight
                    aria-hidden
                    size={13}
                    className={`shrink-0 transition-transform duration-150 ${doneOpen ? "rotate-90" : ""}`}
                  />
                  {g.title} — {g.jobs.length}
                </button>
              ) : (
                <h2 className="mb-2 text-[0.6875rem] font-semibold uppercase tracking-wide text-ink-soft">
                  {g.title} — {g.jobs.length}
                </h2>
              )}
              {(g.key !== "done" || doneOpen) && (
                <ul className="flex flex-col gap-2">
                  {g.jobs.map((job) => (
                    <JobRow
                      key={job.job_id}
                      job={job}
                      runq={runq}
                      leaving={leaving.has(job.job_id)}
                      busy={busyId === job.job_id}
                      onAct={(a) => void act(job, a)}
                    />
                  ))}
                </ul>
              )}
            </section>
          ))}
        </>
      )}
    </div>
  );
}

function JobRow({
  job,
  runq,
  leaving,
  busy,
  onAct,
}: {
  job: UiJob;
  runq: UiRunQueue | null;
  leaving: boolean;
  busy: boolean;
  onAct: (action: Action) => void;
}) {
  const title = prettyTitle(job.source_path) || job.job_id;
  // C1/P5c (D-C1-2): per-job run state DERIVED from the queue snapshot —
  // "queued" alone cannot tell a running job from one waiting for a slot
  // or one never enqueued.
  const inFlight = (runq?.running ?? []).includes(job.job_id);
  const waiting = (runq?.pending ?? []).includes(job.job_id);
  return (
    <li
      className={`transform-gpu rounded border border-line bg-card transition-all duration-150 ${
        leaving ? "translate-y-1 scale-[.99] opacity-0" : ""
      }`}
    >
      {/* S2d (user phone review): on phones the row STACKS — the action
       * column used to eat ~112px beside the content anchor, crushing the
       * title/thumb column to ~59px. Desktop (sm+) keeps the one-line row. */}
      <div className="flex min-w-0 flex-col gap-2 p-3 sm:flex-row sm:items-start sm:gap-3">
        <a
          href={`#/job/${job.job_id}`}
          title="open the job in the React UI"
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
        <span className="flex shrink-0 flex-row items-center justify-end gap-1.5 sm:flex-col sm:items-end">
          {job.state === "queued" && !inFlight && !waiting && (
            <button
              type="button"
              disabled={busy}
              onClick={() => onAct("run")}
              className="rounded border border-line bg-card px-3 py-1.5 text-xs font-semibold hover:border-accent/40 disabled:opacity-50"
            >
              RUN →
            </button>
          )}
          {/* C1/P5c (D-C1-2): already enqueued and waiting for a free
           * slot — RUN is disabled because a re-enqueue is a guaranteed
           * 409; the badge is the honest state, not new semantics. */}
          {(waiting || (job.state === "queued" && inFlight)) && (
            <QuietBadge
              text={inFlight ? "starting" : "waiting for a slot"}
              title={
                inFlight
                  ? "the run queue picked this job up — the pipeline starts at the next moment"
                  : "queued behind a busy slot — it starts when one frees up"
              }
            />
          )}
          {job.state === "failed" && (
            <button
              type="button"
              disabled={busy}
              onClick={() => onAct("rerun")}
              className="rounded border border-line bg-card px-3 py-1.5 text-xs font-semibold hover:border-accent/40 disabled:opacity-50"
            >
              RE-RUN →
            </button>
          )}
          {job.state === "running" && (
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
      </div>
    </li>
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
function ClipThumbs({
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