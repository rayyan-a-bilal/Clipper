/** Jobs list page (card R1) — the SPA's first real page.
 *
 * D1 (dashboard-evolution, D-D1-1): this page stays at `#/` UNCHANGED
 * until D2 reworks that route into the real Home. The project view layer
 * (grid/list/search/filter/sort) lives at `#/projects` (ProjectsPage);
 * the row/thumbnail/action machinery is now the SHARED module
 * `components/JobRow.tsx` (D-D1-3) — this page keeps only the attention
 * grouping + the intake form.
 *
 *  - attention groups: Needs you (awaiting_qc + failed) · In flight
 *    (queued + running) · Done (collapsible, persisted) · Other — a
 *    state nobody knows can NEVER make a job invisible.
 *  - polls /api/ui/jobs every 2.5 s ONLY while a job is queued/running
 *    (M12-5 cadence discipline — idle pages cost zero requests).
 *  - New-job-from-URL form without a Client field (R-d).
 * Headline carries real counts (D2 discipline): "Jobs — N clips ·
 * M awaiting review". */
import { ChevronRight } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import {
  getJson,
  type JobsEnvelope,
  type UiJob,
  type UiRunQueue,
} from "../lib/api";
import {
  JobRow,
  RunqSummary,
  useJobActions,
} from "../components/JobRow";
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

export function JobsPage() {
  const [jobs, setJobs] = useState<UiJob[] | null>(null);
  /* C1/P5c: the run-queue state (additive `runq` field, D-C1-1) — null on
   * a stale server or an unwired queue; the page degrades to the plain
   * DB-state view, never breaks. */
  const [runq, setRunq] = useState<UiRunQueue | null>(null);
  const [error, setError] = useState<string | null>(null);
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

  /* D-D1-3: the action machinery is the SHARED hook (confirm → mirror →
   * R-a exit animation → dock inbox); this page only owns its list. */
  const { act, busyId, leaving } = useJobActions(
    (job) => setJobs((js) => (js ? js.filter((j) => j.job_id !== job.job_id) : js)),
    () => void load(),
  );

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

      {/* C1/P5c (D-C1-1): quiet-when-idle queue line (M12-5). */}
      <RunqSummary runq={runq} />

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