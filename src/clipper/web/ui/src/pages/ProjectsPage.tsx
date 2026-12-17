/** My Projects page (dashboard-evolution D1, D-D1-1…5, 2026-12-12).
 *
 * A job IS a project (verified 1:1 — zero new tables, zero new endpoint
 * families): the SAME `/api/ui/jobs` envelope the jobs list polls, re-
 * presented as project management — grid (default) / list views with a
 * persisted toggle, client-side search over title/client/niche, the
 * attention groups as filter chips, and sort. All view machinery is
 * client-side (corpus is dozens of jobs; server search = over-
 * engineering, revisit >500 jobs — D-D1-4).
 *
 * Discipline carried from the jobs list:
 *  - the SAME shared row/actions module (D-D1-3 — one behavior copy:
 *    C1/P5c runq derivation, R-a delete animation → dock inbox, mirrors);
 *  - polls every 2.5 s ONLY while a run is in flight (M12-5);
 *  - the queue summary line is quiet-when-idle;
 *  - unknown states stay visible under "All" — no project can vanish.
 * Intake lives at `#/` (Home, D2) — this page is management-only. */
import { AnimatePresence, motion } from "framer-motion";
import { LayoutGrid, List } from "lucide-react";
import { forwardRef, useCallback, useEffect, useMemo, useState } from "react";
import {
  getJson,
  postJson,
  type JobsEnvelope,
  type UiJob,
  type UiRunQueue,
  type UiTask,
} from "../lib/api";
import { ago, prettyTitle } from "../lib/util";
import { gridItemVariants, listVariants } from "../lib/motion";
import { toggleSelect } from "../lib/bulk";
import { useBulkDeleteWatch } from "../lib/bulkwatch";
import { useNotify } from "../lib/notify";
import {
  ClipThumbs,
  JobActions,
  JobRow,
  RunqSummary,
  useJobActions,
} from "../components/JobRow";
import { BulkDeleteBar } from "../components/BulkDeleteBar";
import { GlassButton } from "../components/GlassButton";
import { GlassCard, QuietBadge, StateBadge } from "../components/bits";
import { useSourceProject } from "../components/SourceProjectActions";

const POLL_MS = 2500;
const VIEW_KEY = "clipper.ui.projectsview";

type View = "grid" | "list";
type SortKey = "newest" | "oldest" | "clips";

/* D-D1-4: the jobs-list attention groups BECOME filter chips — same
 * state-set vocabulary as the old jobs-list groupJobs (retired in D2).
 * An unknown state matches
 * only "All" (the Other-group rule: never invisible). */
const FILTERS: { key: string; label: string; states: string[] | null }[] = [
  { key: "all", label: "All", states: null },
  { key: "attention", label: "Needs you", states: ["awaiting_qc", "failed"] },
  { key: "inflight", label: "In flight", states: ["queued", "running"] },
  { key: "done", label: "Done", states: ["done"] },
  { key: "failed", label: "Failed", states: ["failed"] },
];

const SORTS: { key: SortKey; label: string }[] = [
  { key: "newest", label: "Newest" },
  { key: "oldest", label: "Oldest" },
  { key: "clips", label: "Most clips" },
];

export function ProjectsPage() {
  const [jobs, setJobs] = useState<UiJob[] | null>(null);
  const [runq, setRunq] = useState<UiRunQueue | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<View>(() =>
    localStorage.getItem(VIEW_KEY) === "list" ? "list" : "grid",
  );
  const [filter, setFilter] = useState(() => {
    /* F1 (product-refinement): the Home attention chip deep-links here
     * as `#/projects?filter=<key>` — the key must be in the FILTERS
     * vocabulary; anything unknown falls back to "all" (zero-is-valid:
     * a bad param never hides projects). */
    const m = /[?&]filter=([a-z-]+)/.exec(window.location.hash || "");
    const key = m ? m[1] : "all";
    return FILTERS.some((f) => f.key === key) ? key : "all";
  });
  const [sort, setSort] = useState<SortKey>("newest");
  const [q, setQ] = useState("");

  /* SX-4 (D-SX4-5) — bulk select + delete: ONE confirm → ONE task on
   * the existing channel → the watcher fires ONE summary toast (zero
   * per-item toasts; per-item verbatims ride the dock row). */
  const { toast, note } = useNotify();
  const [selectMode, setSelectMode] = useState(false);
  const [selected, setSelected] = useState<string[]>([]);
  const [bulkTask, setBulkTask] = useState<string | null>(null);
  const [bulkBusy, setBulkBusy] = useState(false);

  /* SX-2 (D-SX2-8): "new project from this source" — the ONE shared
   * hook (submit → O2 watcher → studio handoff). The row/card stay
   * dumb; default knobs ({} = the server's honest parse_job_knobs
   * defaults) — the recipe choice lives on the source card. */
  const { start: startSourceProject } = useSourceProject();
  const onFromSource = useCallback(
    (sourceId: string) => {
      void startSourceProject(sourceId, {}, "New project from source");
    },
    [startSourceProject],
  );

  const load = useCallback(async () => {
    try {
      const env = await getJson<JobsEnvelope>("/api/ui/jobs");
      setJobs(env.jobs);
      setRunq(env.runq ?? null);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "could not load projects");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  // Same M12-5 polling discipline as the jobs list (D-C1-3 trigger).
  const dbBusy = (jobs ?? []).some(
    (j) => j.state === "queued" || j.state === "running",
  );
  const shouldPoll = dbBusy || (runq?.busy ?? false);
  useEffect(() => {
    if (!shouldPoll) return;
    const t = setInterval(() => void load(), POLL_MS);
    return () => clearInterval(t);
  }, [shouldPoll, load]);

  const { act, busyId } = useJobActions(
    (job) => setJobs((js) => (js ? js.filter((j) => j.job_id !== job.job_id) : js)),
    () => void load(),
  );

  function toggleView(next: View) {
    setView(next);
    localStorage.setItem(VIEW_KEY, next);
  }

  const visible = useMemo(() => {
    let list = jobs ?? [];
    const f = FILTERS.find((x) => x.key === filter);
    if (f?.states) list = list.filter((j) => f.states!.includes(j.state));
    const needle = q.trim().toLowerCase();
    if (needle) {
      list = list.filter((j) =>
        [prettyTitle(j.source_path) || j.job_id, j.client ?? "", j.niche ?? ""]
          .join(" ")
          .toLowerCase()
          .includes(needle),
      );
    }
    const sorted = [...list];
    if (sort === "newest") {
      sorted.sort((a, b) => b.created_at.localeCompare(a.created_at));
    } else if (sort === "oldest") {
      sorted.sort((a, b) => a.created_at.localeCompare(b.created_at));
    } else {
      sorted.sort(
        (a, b) =>
          b.clip_count - a.clip_count ||
          b.created_at.localeCompare(a.created_at),
      );
    }
    return sorted;
  }, [jobs, filter, q, sort]);

  const total = (jobs ?? []).length;
  const awaiting = (jobs ?? []).filter((j) => j.state === "awaiting_qc").length;

  /* SX-4: the settle handler — the task row IS the summary (progress =
   * the human sentence, error = per-item verbatims the dock shows). */
  const onBulkSettled = useCallback(
    (t: UiTask) => {
      const ok = t.status === "done";
      const text = ok
        ? t.progress || "deletion finished"
        : `could not delete — ${t.error || "see the Activity dock"}`;
      toast(text, ok && !t.error ? "ok" : "err");
      note(text, ok && !t.error ? "ok" : "err");
      setBulkTask(null);
      setBulkBusy(false);
      setSelectMode(false);
      setSelected([]);
      void load();
    },
    [toast, note, load],
  );
  useBulkDeleteWatch(bulkTask, onBulkSettled);

  function exitSelectMode() {
    setSelectMode(false);
    setSelected([]);
  }

  async function deleteSelected() {
    const n = selected.length;
    if (n === 0) return;
    const ok = window.confirm(
      `Delete ${n} project${n === 1 ? "" : "s"} for good? Every clip, `
        + "stage row, export set and downloaded source file for each is "
        + "removed. Unfinished outbox posts must be cancelled first.",
    );
    if (!ok) return;
    setBulkBusy(true);
    try {
      const r = await postJson<{ ok: boolean; task: string }>(
        "/api/ui/jobs/bulk-delete",
        { ids: selected },
      );
      setBulkTask(r.task);
    } catch (e) {
      toast(
        e instanceof Error ? e.message : "could not queue the deletion",
        "err",
      );
      setBulkBusy(false);
    }
  }

  return (
    <div className="flex min-w-0 flex-col gap-4" data-role="projects-page">
      <header className="flex flex-wrap items-baseline justify-between gap-2">
        <h1 className="text-2xl font-medium tracking-tight">Projects</h1>
        {jobs && total > 0 && (
          <p className="text-sm text-ink-soft">
            {total} project{total === 1 ? "" : "s"}
            {awaiting > 0 && <> · {awaiting} awaiting review</>}
          </p>
        )}
      </header>

      <RunqSummary runq={runq} />

      {error && jobs === null && (
        <div className="rounded border border-err/40 bg-card p-4 text-sm text-err">
          could not load projects — {error}
        </div>
      )}

      {jobs !== null && total === 0 && (
        <div className="rounded border border-line bg-card p-6 text-center text-sm text-ink-soft">
          No projects yet — drop a video link or file on the{" "}
          <a href="#/" className="font-medium text-ink hover:text-accent-deep">
            home page
          </a>{" "}
          to start one.
        </div>
      )}

      {jobs !== null && total > 0 && (
        <>
          {/* control bar: search + filters + sort + view toggle (D-D1-4) */}
          <div className="flex flex-col gap-2">
            <div className="flex flex-wrap items-center gap-2">
              <input
                type="search"
                value={q}
                onChange={(e) => setQ(e.target.value)}
                placeholder="Search title, client, niche…"
                aria-label="Search projects"
                className="w-full min-w-0 rounded border border-line bg-paper px-3 py-2 text-sm text-ink placeholder:text-ink-soft/60 sm:w-64"
              />
              <select
                value={sort}
                onChange={(e) => setSort(e.target.value as SortKey)}
                aria-label="Sort projects"
                className="rounded border border-line bg-paper px-2 py-2 text-sm text-ink"
              >
                {SORTS.map((s) => (
                  <option key={s.key} value={s.key}>
                    {s.label}
                  </option>
                ))}
              </select>
              <span
                className="ml-auto flex shrink-0 items-center gap-1"
                role="group"
                aria-label="View mode"
              >
                {/* SP-6 (D-SP6-5): the select toggle + filter chips +
                 * clear ride the F8 chip variant; the active state is
                 * the primitive's SWAP (D-SP6-3). The r1 grid/list
                 * icon pair keeps its concentric r1 (D-SP6-4). */}
                <GlassButton
                  type="button"
                  variant="chip"
                  active={selectMode}
                  aria-pressed={selectMode}
                  title="select projects for bulk delete"
                  onClick={() => (selectMode ? exitSelectMode() : setSelectMode(true))}
                  data-role="select-toggle"
                >
                  {selectMode ? "selecting" : "Select"}
                </GlassButton>
                <button
                  type="button"
                  aria-pressed={view === "grid"}
                  title="Grid view"
                  onClick={() => toggleView("grid")}
                  className="glass-ctl rounded-r1 border border-glass-edge p-2 text-ink-soft"
                >
                  <LayoutGrid size={14} aria-hidden />
                </button>
                <button
                  type="button"
                  aria-pressed={view === "list"}
                  title="List view"
                  onClick={() => toggleView("list")}
                  className="glass-ctl rounded-r1 border border-glass-edge p-2 text-ink-soft"
                >
                  <List size={14} aria-hidden />
                </button>
              </span>
            </div>
            <div className="flex flex-wrap items-center gap-1.5" role="group" aria-label="State filter">
              {FILTERS.map((f) => (
                <GlassButton
                  key={f.key}
                  type="button"
                  variant="chip"
                  active={filter === f.key}
                  aria-pressed={filter === f.key}
                  onClick={() => setFilter(f.key)}
                >
                  {f.label}
                </GlassButton>
              ))}
            </div>
          </div>

          {/* SP-9 (D-SP9-4): AnimatePresence lets the bar slide OUT on
           * cancel/deselect — the delete flow itself is untouched. */}
          <AnimatePresence>
            {selectMode && visible.length > 0 && (
              <BulkDeleteBar
                count={selected.length}
                total={visible.length}
                noun="project"
                busy={bulkBusy}
                onDelete={() => void deleteSelected()}
                onCancel={exitSelectMode}
                onSelectAll={() =>
                  setSelected((s) =>
                    visible.every((j) => s.includes(j.job_id))
                      ? s.filter((id) => !visible.some((j) => j.job_id === id))
                      : [
                          ...new Set([
                            ...s,
                            ...visible.map((j) => j.job_id),
                          ]),
                        ],
                  )
                }
              />
            )}
          </AnimatePresence>

          {visible.length === 0 ? (
            /* honest filter-miss state — never a blank page */
            <div className="flex flex-col items-center gap-2 rounded border border-line bg-card p-6 text-center text-sm text-ink-soft">
              No projects match the current search or filter.
              <GlassButton type="button" variant="chip" onClick={() => {
                setQ("");
                setFilter("all");
              }}>
                clear search &amp; filters
              </GlassButton>
            </div>
          ) : view === "grid" ? (
            /* explicit-col grid (S0 lesson: implicit grids overflow) */
            /* SP-10 (D-SP10-2/4): popLayout — the exiting card leaves the
             * flow at once and the survivors glide into the gap; the
             * container staggers the FIRST paint (listVariants), later
             * mounts (filter changes) fade individually. */
            <motion.ul
              className="relative grid grid-cols-1 gap-3 sm:grid-cols-2"
              variants={listVariants}
              initial="hidden"
              animate="show"
            >
              <AnimatePresence mode="popLayout">
                {visible.map((job) => (
                  <ProjectCard
                    key={job.job_id}
                    job={job}
                    runq={runq}
                    busy={busyId === job.job_id}
                    onAct={(a) => void act(job, a)}
                    onFromSource={onFromSource}
                    selected={selected.includes(job.job_id)}
                    onToggleSelect={
                      selectMode
                        ? (id) => setSelected((s) => toggleSelect(s, id))
                        : undefined
                    }
                  />
                ))}
              </AnimatePresence>
            </motion.ul>
          ) : (
            <motion.ul
              className="relative flex flex-col gap-2"
              variants={listVariants}
              initial="hidden"
              animate="show"
            >
              <AnimatePresence mode="popLayout">
                {visible.map((job) => (
                  <JobRow
                    key={job.job_id}
                    job={job}
                    runq={runq}
                    busy={busyId === job.job_id}
                    onAct={(a) => void act(job, a)}
                    onFromSource={onFromSource}
                    selected={selected.includes(job.job_id)}
                    onToggleSelect={
                      selectMode
                        ? (id) => setSelected((s) => toggleSelect(s, id))
                        : undefined
                    }
                  />
                ))}
              </AnimatePresence>
            </motion.ul>
          )}
        </>
      )}
    </div>
  );
}

/** Grid card (D-D1-5): media leads when it exists (rendered thumbs), the
 * clip-count tile otherwise; badges/chips on real envelope fields only.
 * F2 (card §0.2): the PRIMARY target IS the studio — opening a project
 * opens the assembly place; the QC/job-detail surface stays an explicit
 * secondary action (its retirement is a separate user-gated lane).
 * SP-10 (D-SP10-1/2/7): framer grid item — `layout` + gridItemVariants
 * inside the page's AnimatePresence (popLayout); forwardRef lands on
 * the motion element so popLayout measures the exiting card. */
const ProjectCard = forwardRef<
  HTMLLIElement,
  {
    job: UiJob;
    runq: UiRunQueue | null;
    busy: boolean;
    onAct: (action: "run" | "rerun" | "delete") => void;
    /** SX-2 (D-SX2-8) — the card stays dumb; ProjectsPage owns the
     * shared hook. Trigger renders only when the job has a source link. */
    onFromSource?: (sourceId: string) => void;
    /** SX-4 (D-SX4-5): additive — absent = the byte-identical card. */
    selected?: boolean;
    onToggleSelect?: (jobId: string) => void;
  }
>(function ProjectCard(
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
  const primary = `#/job/${job.job_id}/studio`;
  const qc = `#/job/${job.job_id}`;
  const rendered = job.rendered_count ?? 0;
  return (
    <motion.li
      ref={ref}
      layout
      data-role="grid-item project-card"
      data-selected={onToggleSelect ? (selected ? "true" : "false") : undefined}
      variants={gridItemVariants}
      exit="exit"
      className="min-w-0"
    >
      <GlassCard className="flex h-full min-w-0 flex-col gap-2 p-4">
        {onToggleSelect && (
          <label className="flex items-center gap-2 text-xs text-ink-soft">
            <input
              type="checkbox"
              checked={!!selected}
              onChange={() => onToggleSelect(job.job_id)}
              aria-label={`select project ${title}`}
              data-role="job-select"
              className="h-4 w-4 accent-(--color-accent-deep)"
            />
            {selected ? "selected" : "select"}
          </label>
        )}
        {job.thumbs && job.thumbs.length > 0 ? (
          <a href={primary} title={`open the studio — ${title}`} className="min-w-0">
            <ClipThumbs thumbs={job.thumbs} renderedCount={rendered} />
          </a>
        ) : (
          <a
            href={primary}
            title={`open the studio — ${title}`}
            className="flex w-14 flex-col items-center rounded bg-paper py-1.5"
          >
            <b className="text-lg font-semibold tabular-nums leading-none">
              {job.clip_count}
            </b>
            <span className="text-[0.6875rem] uppercase tracking-wide text-ink-soft">
              clip{job.clip_count === 1 ? "" : "s"}
            </span>
          </a>
        )}
        <a
          href={primary}
          title={title}
          className="truncate text-sm font-medium text-ink hover:text-accent-deep"
        >
          {title}
        </a>
        <span className="flex flex-wrap items-center gap-1.5">
          <StateBadge state={job.state} />
          {job.mode === "quick" && (
            <QuietBadge text="quick" title="Quick mode — split into clips, no scoring pass" />
          )}
          {job.format && job.format !== "tiktok" && (
            <QuietBadge text={job.format} title={`Output format: ${job.format}`} />
          )}
        </span>
        <span className="text-xs text-ink-soft">
          {(job.client || job.niche) && (
            <>
              {[job.client, job.niche || "general"].filter(Boolean).join(" · ")}
              {" · "}
            </>
          )}
          {ago(job.created_at)}
        </span>
        <span className="text-xs tabular-nums text-ink-soft">
          {job.clip_count} clip{job.clip_count === 1 ? "" : "s"}
          {rendered > 0 && <> · {rendered} rendered</>}
        </span>
        {/* SX-4 CDP phone probe: flex-wrap is load-bearing — the QC
            link + optional “New project” (SX-2) + the action cluster
            overflowed 390px together (S2d law). */}
        <span className="mt-1 flex flex-wrap items-center justify-between gap-2 border-t border-line pt-2">
          <a
            href={qc}
            className="text-xs font-medium text-ink-soft hover:text-accent-deep"
            title="open the QC / job detail page (clip registry, stages, QC actions)"
          >
            QC / job detail →
          </a>
          {job.source_id && onFromSource && (
            <GlassButton
              type="button"
              variant="secondary"
              onClick={() => onFromSource(job.source_id as string)}
              title="new project from this source — start another project from the vault source this one came from"
              data-role="new-project-from-source"
            >
              New project
            </GlassButton>
          )}
          <JobActions job={job} runq={runq} busy={busy} onAct={onAct} vertical={false} />
        </span>
      </GlassCard>
    </motion.li>
  );
});