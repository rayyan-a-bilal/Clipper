/** Home — the ACT-NOW surface (three-purpose contract, product-refinement
 * F1, card §0.1: Home routes attention, `#/projects` owns every job list,
 * `#/assets` is the material inventory). Built on D2's landing (D-D2-1);
 * F1 removed the absorbed Needs-you jobs list (2026-12-13, user review):
 * a second jobs list duplicated Projects' attention filter and followed
 * old conventions — Home keeps a quiet attention ROUTE instead (a count
 * chip into Projects' attention filter; routing, never a list).
 *
 *  1. Create panel — the EXISTING NewJobForm (prominent), reused as-is;
 *     the quick-start recipe cards below drive it through the
 *     `recipeRequest` channel (D-D2-3), which routes into the form's
 *     single applier. No second intake implementation anywhere.
 *  2. Quick-start recipe cards — read lib/recipes.ts (the one list):
 *     live cards apply their knobs to the Create panel + focus it;
 *     coming ones render DISABLED with a soon badge and zero knobs.
 *  3. Attention ROUTE (F1) — when awaiting_qc/failed jobs exist, a quiet
 *     count chip in the header links to `#/projects?filter=attention`.
 *     Quiet-when-idle (no chip at zero). NO job rows here — the list
 *     lives on Projects (the F1 drift fence pins this).
 *  4. Recent projects — up to 4 newest job cards from the shared
 *     primitives (ClipThumbs/StateBadge/ago), read-only; the action
 *     surface lives at `#/projects` (no duplication).
 *  5. Recent clips — the newest RENDERED clips across jobs over the ONE
 *     additive `recent_clips` field on the existing jobs envelope
 *     (D-D2-2). Score badge gated exactly like the S3 gallery: quick
 *     clips carry 0.0 by construction and never get dressed up.
 *     Unrendered-duration fallback is labeled honestly. Absent field
 *     (stale server) → the section omits itself (zero-is-valid).
 *  6. Workspace stats — computed CLIENT-SIDE from existing envelope
 *     fields (D-D2-5: nothing fabricated); omitted until jobs load.
 *
 * Polling discipline is the old page's: 2.5 s ONLY while a job is
 * queued/running or the run queue is busy (M12-5). */
import { ChevronRight, Download } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  getJson,
  type JobsEnvelope,
  type UiJob,
  type UiRecentClip,
  type UiRunQueue,
} from "../lib/api";
import { ClipThumbs, RunqSummary } from "../components/JobRow";
import { SourceImportPanel } from "../components/SourceImportPanel";
import { QuietBadge, StateBadge, scoreTone } from "../components/bits";
import { RECIPES } from "../lib/recipes";
import { ago, fmtTime, prettyTitle } from "../lib/util";
import { NewJobForm } from "./NewJobForm";

const POLL_MS = 2500;
const RECENT_PROJECTS = 4;

const h2Cls =
  "mb-2 text-[0.6875rem] font-semibold uppercase tracking-wide text-ink-soft";

/** Honest duration chip: rendered media length when render.json speaks,
 * otherwise the cut window — labeled, never passed off as media truth. */
function DurationChip({ clip }: { clip: UiRecentClip }) {
  const rendered = clip.duration_s !== null;
  return (
    <span
      title={
        rendered
          ? "Rendered media length"
          : "Cut window — no rendered media yet"
      }
      className="rounded border border-line px-1.5 py-0.5 text-[0.6875rem] tabular-nums text-ink-soft"
    >
      {fmtTime(rendered ? clip.duration_s : clip.end - clip.start)}
    </span>
  );
}

/** Real smart-score badge — the S3 honesty gate: a quick clip ALWAYS
 * carries 0.0 by construction, so mode gates the badge itself. */
function ScoreChip({ clip }: { clip: UiRecentClip }) {
  if (clip.mode !== "smart" || clip.weighted_score <= 0) return null;
  return (
    <span
      title="Selection score (M5)"
      className={`rounded border px-1.5 py-0.5 text-[0.6875rem] font-semibold tabular-nums ${scoreTone(clip.weighted_score)}`}
    >
      {clip.weighted_score.toFixed(1)}
    </span>
  );
}

function Stat({ n, label }: { n: number; label: string }) {
  return (
    <div className="glass-nested glass-surface flex items-baseline gap-2 rounded-r2 border border-glass-edge bg-glass-1 px-3 py-2">
      <span className="text-xl font-semibold tabular-nums text-ink">{n}</span>
      <span className="text-xs uppercase tracking-wide text-ink-soft">
        {label}
      </span>
    </div>
  );
}

export function HomePage() {
  const [jobs, setJobs] = useState<UiJob[] | null>(null);
  const [recentClips, setRecentClips] = useState<UiRecentClip[] | null>(
    null,
  );
  /* C1/P5c (D-C1-1): additive `runq` on the same envelope — null on a
   * stale server or an unwired queue; the page degrades to the plain
   * DB-state view, never breaks. */
  const [runq, setRunq] = useState<UiRunQueue | null>(null);
  const [error, setError] = useState<string | null>(null);
  /* Home "Download a video" button (user request 2026-12-16): reveals the
   * shared vault panel in download mode; the counter focuses its URL pill. */
  const [downloadOpen, setDownloadOpen] = useState(false);
  const [focusSignal, setFocusSignal] = useState(0);
  /* D-D2-3: recipe-card channel — one nonce per click so the SAME card
   * clicked twice still re-applies in the form. */
  const [recipeRequest, setRecipeRequest] = useState<{
    id: string;
    nonce: number;
  } | null>(null);
  const createRef = useRef<HTMLDivElement>(null);

  const load = useCallback(async () => {
    try {
      const env = await getJson<JobsEnvelope>("/api/ui/jobs");
      setJobs(env.jobs);
      setRecentClips(env.recent_clips ?? null);
      setRunq(env.runq ?? null);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "could not load jobs");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  // Poll ONLY while a run is in flight (M12-5 cadence discipline) —
  // same trigger as the old jobs list: DB state OR the queue's busy
  // window (enqueue → DB-state flip).
  const dbBusy = (jobs ?? []).some(
    (j) => j.state === "queued" || j.state === "running",
  );
  const shouldPoll = dbBusy || (runq?.busy ?? false);
  useEffect(() => {
    if (!shouldPoll) return;
    const t = setInterval(() => void load(), POLL_MS);
    return () => clearInterval(t);
  }, [shouldPoll, load]);

  /* F1: Home has no action machinery — mutation actions live on Projects
   * (the management surface). The attention count only FEEDS the chip. */
  const attention = (jobs ?? []).filter(
    (j) => j.state === "awaiting_qc" || j.state === "failed",
  );
  const recent = (jobs ?? []).slice(0, RECENT_PROJECTS);
  const totalClips = (jobs ?? []).reduce((n, j) => n + j.clip_count, 0);
  const awaiting = (jobs ?? []).filter((j) => j.state === "awaiting_qc").length;

  /** D-D2-3: a card NEVER writes knobs — bump the nonce (the form's
   * applyRecipe is the only applier) and bring the panel to the user. */
  function pickRecipe(id: string) {
    setRecipeRequest((p) => ({ id, nonce: (p?.nonce ?? 0) + 1 }));
    createRef.current?.scrollIntoView({ block: "center" });
    createRef.current
      ?.querySelector<HTMLInputElement>("input[type=url]")
      ?.focus();
  }

  return (
    <div className="flex min-w-0 flex-col gap-5" data-role="home-page">
      <header className="flex items-center justify-between gap-2">
        <h1 className="text-2xl font-medium tracking-tight">Home</h1>
        {/* F1 — the quiet attention ROUTE: a count + a link, never a list
         * (Projects owns job lists). Quiet-when-idle: no chip at zero. */}
        {attention.length > 0 && (
          <a
            href="#/projects?filter=attention"
            data-role="attention-chip"
            title="Open My Projects with the Needs-you filter applied"
            className="glass-nested glass-surface inline-flex items-center gap-1 rounded-r2 border border-glass-edge bg-glass-1 px-2.5 py-1 text-xs font-medium text-ink hover:border-accent-deep/50"
          >
            <span className="tabular-nums">{attention.length}</span>
            project{attention.length === 1 ? "" : "s"} need
            {attention.length === 1 ? "s" : ""} you
            <ChevronRight aria-hidden size={13} />
          </a>
        )}
      </header>

      {/* C1/P5c (D-C1-1): quiet-when-idle queue line (M12-5). */}
      <RunqSummary runq={runq} />

      {error && jobs === null && (
        <div className="rounded border border-err/40 bg-card p-4 text-sm text-err">
          could not load jobs — {error}
        </div>
      )}

      {/* §1 — the create panel leads the page. */}
      <section aria-label="create" ref={createRef}>
        <NewJobForm
          onQueued={() => void load()}
          prominent
          recipeRequest={recipeRequest}
        />
        {/* User request 2026-12-16: the DEDICATED "Download a video"
         * button — the vault download flow (yt-dlp → vault, SX-1) as a
         * first-class labelled affordance. It reveals the ONE shared
         * SourceImportPanel in download mode and focuses the URL pill;
         * the file-upload affordance stays inside the panel. */}
        <div className="mt-3 flex flex-wrap items-center gap-2">
          <button
            type="button"
            data-role="home-download-video"
            onClick={() => {
              setDownloadOpen((v) => !v);
              setFocusSignal((n) => n + 1);
            }}
            aria-expanded={downloadOpen}
            className={`glass-ctl inline-flex h-10 items-center gap-2 rounded-pill border px-4 text-sm font-semibold ${
              downloadOpen
                ? "border-accent/50 bg-accent/10 text-accent-deep"
                : "border-glass-edge bg-accent/10 text-accent-deep"
            }`}
          >
            <Download size={15} aria-hidden />
            Download a video
          </button>
          <span className="text-xs text-ink-soft">
            Paste a link or drop a file — it lands in your vault, ready to
            clip.
          </span>
        </div>
        {downloadOpen && (
          <div className="mt-3">
            <SourceImportPanel primaryAction="download" focusSignal={focusSignal} />
          </div>
        )}
      </section>

      {/* §2 — quick-start recipes over the ONE recipe list. */}
      <section aria-label="quick start">
        <h2 className={h2Cls}>Quick start</h2>
        <ul className="flex gap-2 overflow-x-auto pb-1">
          {RECIPES.filter((r) => r.id !== "custom").map((r) => {
            const live = r.status === "live";
            return (
              <li key={r.id} className="min-w-0 shrink-0">
                <button
                  type="button"
                  disabled={!live}
                  title={
                    live
                      ? `Use ${r.label} — fills the options above`
                      : "Coming soon — nothing to apply yet"
                  }
                  onClick={() => pickRecipe(r.id)}
                  data-role="recipe-card"
                  data-recipe={r.id}
                  className={`glass-ctl flex w-44 flex-col items-start gap-1 rounded-r2 border border-glass-edge bg-glass-1 p-3 text-left ${
                    live
                      ? "cursor-pointer hover:border-accent-deep/50"
                      : "opacity-60"
                  }`}
                >
                  <span className="text-sm font-semibold text-ink">
                    {r.label}
                  </span>
                  <span className="text-xs leading-snug text-ink-soft">
                    {r.hint}
                  </span>
                  {!live && (
                    <QuietBadge text="soon" title="Coming soon" />
                  )}
                </button>
              </li>
            );
          })}
        </ul>
      </section>

      {/* §3 removed by F1 (2026-12-13): the Needs-you job list — the
       * attention count now lives ONLY in the header chip (a route).
       * The F1 drift fence pins the absence of any list here. */}

      {/* §4 — recent projects (read-only; management lives at #/projects). */}
      {jobs !== null && recent.length > 0 && (
        <section aria-label="recent projects">
          <div className="mb-2 flex items-baseline justify-between gap-2">
            <h2 className={`${h2Cls} mb-0`}>Recent projects</h2>
            <a
              href="#/projects"
              className="inline-flex items-center gap-1 text-xs font-medium text-accent-deep hover:underline"
            >
              View all projects
              <ChevronRight aria-hidden size={13} />
            </a>
          </div>
          <ul className="grid grid-cols-1 gap-2 sm:grid-cols-2 xl:grid-cols-4">
            {recent.map((j) => (
              <li key={j.job_id} className="min-w-0">
                <a
                  href={`#/job/${encodeURIComponent(j.job_id)}/studio`}
                  data-role="recent-project"
                  title="open the studio for this project"
                  className="glass-nested glass-surface flex h-full min-w-0 flex-col gap-2 rounded-r2 border border-glass-edge bg-glass-1 p-3 hover:border-accent-deep/50"
                >
                  <ClipThumbs
                    thumbs={j.thumbs ?? []}
                    renderedCount={j.rendered_count ?? 0}
                  />
                  <p
                    className="truncate text-sm font-medium text-ink"
                    title={prettyTitle(j.source_path)}
                  >
                    {prettyTitle(j.source_path) || j.job_id.slice(0, 8)}
                  </p>
                  <div className="mt-auto flex min-w-0 flex-wrap items-center gap-2 text-xs text-ink-soft">
                    <StateBadge state={j.state} />
                    <span className="tabular-nums">
                      {j.clip_count} clip{j.clip_count === 1 ? "" : "s"}
                    </span>
                    <span>{ago(j.created_at)}</span>
                  </div>
                </a>
              </li>
            ))}
          </ul>
        </section>
      )}

      {/* §5 — recent clips across jobs (D-D2-2 field; absent = omit). */}
      {recentClips !== null && recentClips.length > 0 && (
        <section aria-label="recent clips">
          <h2 className={h2Cls}>Recent clips</h2>
          <ul className="flex gap-2 overflow-x-auto pb-1" data-role="recent-clips">
            {recentClips.map((c) => (
              <li key={c.clip_id} className="min-w-0 shrink-0">
                <a
                  href={`#/clip/${encodeURIComponent(c.clip_id)}`}
                  title={`${c.title} — open the clip editor`}
                  className="glass-nested glass-surface flex w-40 flex-col gap-1.5 rounded-r2 border border-glass-edge bg-glass-1 p-2 hover:border-accent-deep/50"
                >
                  <img
                    src={c.thumbnail_url}
                    alt=""
                    loading="lazy"
                    decoding="async"
                    className="h-28 w-full rounded border border-line object-cover"
                  />
                  <p className="truncate text-xs font-medium text-ink">
                    {c.title}
                  </p>
                  <div className="flex items-center gap-1.5">
                    <ScoreChip clip={c} />
                    <DurationChip clip={c} />
                  </div>
                </a>
              </li>
            ))}
          </ul>
        </section>
      )}

      {/* §6 — workspace stats: computed from the fields we already have
       * (D-D2-5). Shown once jobs loaded — honest zeros allowed;
       * omitted on load failure (never fabricated). */}
      {jobs !== null && (
        <section aria-label="workspace">
          <h2 className={h2Cls}>Workspace</h2>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            <Stat n={jobs.length} label="projects" />
            <Stat n={totalClips} label="clips" />
            <Stat n={awaiting} label="awaiting review" />
          </div>
        </section>
      )}

      {/* Honest zero state: nothing to summarize yet — the create panel
       * above IS the call to action. */}
      {jobs !== null && jobs.length === 0 && (
        <p
          className="rounded border border-line bg-card p-4 text-center text-sm text-ink-soft"
          data-role="home-empty"
        >
          No projects yet — drop a link above and the first clips land here.
        </p>
      )}
    </div>
  );
}