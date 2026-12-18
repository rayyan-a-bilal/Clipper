/** Job detail page (card ui-react-2026-12-10, lane R2) — head + pipeline
 * + clip cards with QC mutations + candidate registry.
 *
 * Parity rules (the card: "reuse the pure qc_actions / qc_edits core;
 * routes stay thin"):
 *  - every write goes through the /api/ui/* JSON mirrors — the SAME
 *    validation text and status codes as the classic surface;
 *  - reads come from GET /api/ui/jobs/{id} (?light=1 while a run is in
 *    flight — the 2.5 s poll never drags the registry with it);
 *  - the classic UI stays the fallback until R4 (row links in the jobs
 *    list already pointed there; the head keeps a "classic" escape).
 * CF-5 (clip-flow simplify, 2026-12-18, D-CF-5-3): this page is
 * MANAGEMENT ONLY — the per-clip editing verbs (approve/reject/
 * re-render/re-layout) and the trim/captions/style edit forms died in
 * the page-consolidation lane; editing lives in the studio and the
 * retired #/clip/<id> editor redirects there. */
import {
  ChevronLeft,
  MonitorPlay,
  Send,
  Sparkles,
  Square,
  Trash2,
} from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import {
  getJson,
  postApi,
  type UiClipCard,
  type UiJobDetail,
} from "../lib/api";
import { useNotify } from "../lib/notify";
import { ago, fmtTime, prettyTitle } from "../lib/util";
import { QuietBadge, StateBadge, TONE_DOT, scoreTone } from "../components/bits";
import { GlassButton } from "../components/GlassButton";
import { JobSettingsPanel } from "../components/JobSettingsPanel";
import { BatchApplyPanel } from "../components/BatchApplyPanel";

const POLL_MS = 2500;
const IN_FLIGHT = new Set(["queued", "running"]);

/* SP-11 (D-SP11-1): every pill action below rides the GlassButton
 * primitive; the per-file btnCls constant retired with its last site. */
const sectionCls =
  "mb-2 text-[0.6875rem] font-semibold uppercase tracking-wide text-ink-soft";

export function JobDetailPage({ jobId }: { jobId: string }) {
  const { toast, note } = useNotify();
  const [data, setData] = useState<UiJobDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  /* R5: the batch selection (checkboxes on the clip cards feed the
     BatchApplyPanel below the grid — the classic workflow's shape). */
  const [batchSel, setBatchSel] = useState<Set<string>>(new Set());
  /* the last in-flight state we polled under — when it flips to a
     terminal state we refetch the FULL envelope once (the light poll
     never carried clips/registry). */
  const wasInFlight = useRef(false);

  const load = useCallback(
    async (light = false) => {
      try {
        const env = await getJson<UiJobDetail>(
          `/api/ui/jobs/${encodeURIComponent(jobId)}${light ? "?light=1" : ""}`,
        );
        // Light polls REPLACE the head/stages but KEEP the last full
        // payload's heavy sections (the merged object stays "full-shaped"
        // by dropping env.light — otherwise poll 3 would see a light
        // prev and flash the clip rail empty until the terminal refetch).
        setData((prev) =>
          light && prev
            ? { ...env, light: false, clips: prev.clips, registry: prev.registry,
                report: prev.report, gate: prev.gate, asr: prev.asr,
                styles: prev.styles, fonts: prev.fonts,
                safe_zone_names: prev.safe_zone_names }
            : env,
        );
        setError(null);
        const inflight = IN_FLIGHT.has(env.job.state);
        if (wasInFlight.current && !inflight) void load(false);
        wasInFlight.current = inflight;
      } catch (e) {
        setError(e instanceof Error ? e.message : "could not load the job");
      }
    },
    [jobId],
  );

  useEffect(() => {
    wasInFlight.current = false;
    void load(false);
  }, [load]);

  // Poll ONLY while a run is in flight (M12-5 cadence discipline).
  const inflight = data !== null && IN_FLIGHT.has(data.job.state);
  useEffect(() => {
    if (!inflight) return;
    const t = setInterval(() => void load(true), POLL_MS);
    return () => clearInterval(t);
  }, [inflight, load]);

  /** Run one JSON-mirror mutation: toast the server's message, refetch. */
  async function mutate(
    key: string,
    url: string,
    body: Record<string, string> = {},
    okMessage?: string,
  ): Promise<boolean> {
    setBusy(key);
    try {
      const r = await postApi(url, body);
      toast(okMessage ?? r.message ?? "done", "ok");
      await load(false);
      return true;
    } catch (e) {
      toast(e instanceof Error ? e.message : "action failed", "err");
      return false;
    } finally {
      setBusy(null);
    }
  }

  async function runJob(action: "run" | "rerun" | "stop") {
    setBusy(action);
    try {
      // T1mirror (G3/G4): the JSON mirrors — the server owns the message
      // copy (runs.py constants; an idle stop is an honest no-op text).
      const r = await postApi(
        `/api/ui/jobs/${encodeURIComponent(jobId)}/${action}`,
      );
      toast(r.message || "done", "ok");
      await load(false);
    } catch (e) {
      toast(e instanceof Error ? e.message : `Could not ${action}.`, "err");
    } finally {
      setBusy(null);
    }
  }

  async function deleteJob() {
    const title = data ? data.job.title || data.job.job_id.slice(0, 8) : jobId;
    if (
      !window.confirm(
        "Delete this job for good? Every clip, stage row, the export set " +
          "and the downloaded source file are removed. Unfinished outbox " +
          "posts must be cancelled first.",
      )
    )
      return;
    setBusy("delete-job");
    try {
      await postApi(`/api/ui/jobs/${encodeURIComponent(jobId)}/delete`);
      note(`Job deleted — ${title}`, "ok");
      toast("Job deleted (files removed).", "ok");
      window.location.hash = "#/";
    } catch (e) {
      toast(e instanceof Error ? e.message : "Could not delete the job.", "err");
      setBusy(null);
    }
  }

  if (error && data === null) {
    return (
      <div className="flex min-w-0 flex-col gap-4">
        <BackLink />
        <div className="rounded border border-err/40 bg-card p-4 text-sm text-err">
          could not load the job — {error}
        </div>
      </div>
    );
  }
  if (data === null) {
    return (
      <div className="flex min-w-0 flex-col gap-4">
        <BackLink />
        <p className="rounded border border-line bg-card p-6 text-center text-sm text-ink-soft">
          loading…
        </p>
      </div>
    );
  }

  const { job } = data;
  const title = prettyTitle(job.source_path) || job.title;
  const clips = data.clips ?? [];
  const failedStage = data.stages.find((s) =>
    s.fines.some((f) => f.state === "FAILED"),
  );

  return (
    <div className="flex min-w-0 flex-col gap-5">
      <BackLink />

      {/* ------------------------------------------------------------ head */}
      <header className="flex min-w-0 flex-col gap-2">
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          <h1 className="min-w-0 truncate text-2xl font-medium tracking-tight" title={title}>
            {title}
          </h1>
          <StateBadge state={job.state} />
          {job.mode === "quick" && (
            <QuietBadge text="quick" title="Quick mode — split into clips, no scoring pass" />
          )}
          {job.format && job.format !== "tiktok" && (
            <QuietBadge text={job.format} title={`Output format: ${job.format}`} />
          )}
        </div>
        <p className="flex min-w-0 flex-wrap items-center gap-1.5 text-xs text-ink-soft">
          <span>{job.niche || "general"}</span>
          <span aria-hidden>·</span>
          <span>{ago(job.created_at)}</span>
          {job.yt_id && (
            <>
              <span aria-hidden>·</span>
              <span className="font-mono">yt {job.yt_id}</span>
            </>
          )}
          <span aria-hidden>·</span>
          <span className="break-all font-mono" title={job.source_path}>
            {job.job_id.slice(0, 8)}
          </span>
        </p>
        <div className="flex flex-wrap items-center gap-2">
          {job.state === "queued" && (
            <GlassButton type="button" disabled={busy !== null} onClick={() => void runJob("run")}>
              RUN →
            </GlassButton>
          )}
          {job.state === "failed" && (
            <GlassButton type="button" disabled={busy !== null} onClick={() => void runJob("rerun")}>
              RE-RUN →
            </GlassButton>
          )}
          {job.state === "running" && (
            <GlassButton type="button" disabled={busy !== null} onClick={() => void runJob("stop")} icon={<Square size={13} aria-hidden />}>
              STOP
            </GlassButton>
          )}
          <a
            href={`#/job/${encodeURIComponent(jobId)}/studio`}
            className="inline-flex items-center gap-1.5 rounded border border-accent/40 bg-card px-3 py-1.5 text-xs font-semibold text-ink hover:border-accent/70"
            title="open the studio workspace (source, clips and the coming stages)"
          >
            <MonitorPlay size={13} aria-hidden /> Open studio →
          </a>
          <GlassButton
            type="button"
            variant="danger"
            disabled={busy !== null}
            onClick={() => void deleteJob()}
            title="delete this job for good"
            icon={<Trash2 size={13} aria-hidden />}
          >
            delete job
          </GlassButton>
        </div>
      </header>

      {data.asr_note && (
        <p className="rounded border border-warn/40 bg-card p-3 text-xs text-warn">
          transcription note: {data.asr_note}
        </p>
      )}
      {data.report?.error && (
        <p className="rounded border border-err/40 bg-card p-3 text-xs text-err">
          last run failed — {data.report.error}
        </p>
      )}

      {/* -------------------------------------------------------- pipeline */}
      <section aria-label="pipeline">
        <h2 className={sectionCls}>Pipeline</h2>
        <ol className="flex min-w-0 flex-wrap gap-1.5">
          {data.stages.map((s) => {
            const failed = s.fines.find((f) => f.state === "FAILED");
            return (
              <li
                key={s.name}
                title={
                  failed
                    ? `${failed.name}: ${failed.state}`
                    : s.done
                      ? "done"
                      : "pending"
                }
                className={`inline-flex items-center gap-1.5 rounded border px-2 py-1 text-[0.6875rem] font-medium uppercase tracking-wide ${
                  failed
                    ? "border-err/40 text-err"
                    : s.done
                      ? "border-ok/40 text-ok"
                      : "border-line text-ink-soft"
                }`}
              >
                <span
                  aria-hidden
                  className={`inline-block size-[7px] rounded-full ${
                    failed
                      ? "bg-err"
                      : s.done
                        ? "bg-ok"
                        : TONE_DOT.dim
                  }`}
                />
                {s.name}
              </li>
            );
          })}
        </ol>
        {data.progress && inflight && (
          <p className="mt-2 text-xs text-ink-soft">
            <span className="font-mono">{String(data.progress.stage ?? "")}</span>
            {typeof data.progress.detail === "string" && (
              <span> · {data.progress.detail}</span>
            )}
            {job.state === "running" && <span className="animate-pulse"> — running</span>}
          </p>
        )}
        {job.state === "failed" && failedStage && (
          <p className="mt-2 text-xs text-err">
            failed in “{failedStage.name}” — fix and re-run, or adjust the
            settings below.
          </p>
        )}
      </section>

      {/* ------------------------------------------------------------ clips */}
      <section aria-label="clips">
        <h2 className={sectionCls}>
          Clips — {clips.length}
          {clips.filter((c) => c.status === "pending_qc").length > 0 && (
            <>
              {" · "}
              {clips.filter((c) => c.status === "pending_qc").length} awaiting review
            </>
          )}
        </h2>
        {clips.length === 0 ? (
          <p className="rounded border border-line bg-card p-6 text-center text-sm text-ink-soft">
            {IN_FLIGHT.has(job.state)
              ? "The pipeline is working — clips appear here when selection finishes."
              : failedStage
                ? "No clips — the run failed before selection. Re-run after fixing the failing stage."
                : "No clips selected for this job."}
          </p>
        ) : (
          <ul className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
            {clips.map((clip) => (
              <ClipCard
                key={clip.clip_id}
                clip={clip}
                quick={job.mode === "quick"}
                busy={busy}
                batchSelected={batchSel.has(clip.clip_id)}
                onToggleBatch={(id) =>
                  setBatchSel((prev) => {
                    const next = new Set(prev);
                    if (next.has(id)) next.delete(id);
                    else next.add(id);
                    return next;
                  })
                }
                onMutate={mutate}
              />
            ))}
          </ul>
        )}
        {clips.length > 0 && (
          <div className="mt-3">
            <BatchApplyPanel
              jobId={jobId}
              clipIds={[...batchSel].filter((id) => clips.some((c) => c.clip_id === id))}
              styles={data.styles ?? []}
              fonts={data.fonts ?? []}
              onDone={() => void load(false)}
            />
          </div>
        )}
      </section>

      {/* ------------------------------------------------------- settings */}
      {data.gate && data.asr && (
        <JobSettingsPanel
          jobId={jobId}
          gate={data.gate}
          asr={data.asr}
          format={data.job.format}
          onSaved={() => void load(false)}
        />
      )}

      {/* -------------------------------------------------------- registry */}
      {data.registry?.available && data.registry.rows.length > 0 && (
        <section aria-label="candidate registry">
          <h2 className={sectionCls}>Candidates — {data.registry.rows.length}</h2>
          <div className="overflow-x-auto rounded border border-line bg-card">
            <table className="w-full min-w-[560px] text-sm">
              <thead>
                <tr className="border-b border-line text-left text-[0.6875rem] uppercase tracking-wide text-ink-soft">
                  <th className="px-3 py-2 font-semibold">window</th>
                  <th className="px-3 py-2 font-semibold">score</th>
                  <th className="px-3 py-2 font-semibold">decision</th>
                  <th className="px-3 py-2" />
                </tr>
              </thead>
              <tbody>
                {data.registry.rows.map((row) => (
                  <RegistryRow
                    key={row.cand_id}
                    row={row}
                    busy={busy}
                    onMakeClip={(candId) =>
                      void mutate(
                        `force:${candId}`,
                        `/api/ui/jobs/${encodeURIComponent(jobId)}/force-select/${encodeURIComponent(candId)}`,
                        {},
                        "clip queued — re-render it when ready",
                      )
                    }
                  />
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
      {data.registry && !data.registry.available && (
        <p className="text-xs text-ink-soft">
          candidate registry: {data.registry.note}
        </p>
      )}
    </div>
  );
}

function BackLink() {
  return (
    <a
      href="#/projects"
      className="inline-flex w-fit items-center gap-1 text-xs font-medium text-ink-soft hover:text-ink"
    >
      <ChevronLeft size={13} aria-hidden /> projects
    </a>
  );
}

/** Score pill — same thresholds as the classic registry vocabulary
 * (≥7.2 emerald / ≥5.5 amber / neutral). The tone vocabulary lives in ONE
 * shared scoreTone() (components/bits, D-D2-5) so the Home strip and the
 * registry can never disagree — never re-inlined here. */
function ScorePill({ weighted }: { weighted: number | null }) {
  if (weighted === null) {
    return <span className="font-mono text-xs text-ink-soft">—</span>;
  }
  return (
    <span className={`inline-block rounded border px-1.5 py-0.5 font-mono text-xs tabular-nums ${scoreTone(weighted)}`}>
      {weighted.toFixed(1)}
    </span>
  );
}

function RegistryRow({
  row,
  busy,
  onMakeClip,
}: {
  row: NonNullable<NonNullable<UiJobDetail["registry"]>["rows"]>[number];
  busy: string | null;
  onMakeClip: (candId: string) => void;
}) {
  const decision = row.selected
    ? "selected"
    : row.suppressed_by
      ? `suppressed by ${row.suppressed_by}`
      : row.eligible === false
        ? "gated out"
        : row.cut_reject_reason
          ? "cut rejected"
          : "not selected";
  return (
    <tr className="border-b border-line last:border-0">
      <td className="px-3 py-2 font-mono text-xs tabular-nums">
        {fmtTime(row.start)}–{fmtTime(row.end)}
        <span className="text-ink-soft"> · {fmtTime(row.duration)}</span>
      </td>
      <td className="px-3 py-2">
        <ScorePill weighted={row.weighted} />
      </td>
      <td className="px-3 py-2 text-xs text-ink-soft" title={row.gate_reasons.join("; ") || undefined}>
        {decision}
      </td>
      <td className="px-3 py-2 text-right">
        {!row.selected && (
          <GlassButton
            type="button"
            disabled={busy !== null}
            onClick={() => onMakeClip(row.cand_id)}
            title="force this candidate into a clip (no scoring pass)"
          >
            make clip
          </GlassButton>
        )}
      </td>
    </tr>
  );
}

/* --------------------------------------------------------------------------
 * Clip card: the artifact leads (video when rendered, thumbnail
 * otherwise), QC actions in a persistent bar, and the R2-parity edit
 * forms (trim / captions / style) in a disclosure. R3 replaces these
 * forms with the player-first editor.
 * ------------------------------------------------------------------------ */

function ClipCard({
  clip,
  quick,
  busy,
  batchSelected,
  onToggleBatch,
  onMutate,
}: {
  clip: UiClipCard;
  /** Quick-mode jobs carry NO real scores (weighted 0.0 by
   * construction) — the gallery must not dress them up. */
  quick: boolean;
  busy: string | null;
  batchSelected: boolean;
  onToggleBatch: (clipId: string) => void;
  onMutate: (
    key: string,
    url: string,
    body?: Record<string, string>,
    okMessage?: string,
  ) => Promise<boolean>;
}) {
  const base = `/api/ui/clips/${encodeURIComponent(clip.clip_id)}`;

  async function deleteClip() {
    if (
      !window.confirm(
        "Delete this clip for good? Its renders, versions and thumbnail " +
          "are removed. Unfinished outbox posts must be cancelled first.",
      )
    )
      return;
    await onMutate(
      `${clip.clip_id}:delete`,
      `${base}/delete`,
      {},
      "clip deleted (files removed)",
    );
  }

  const cut = clip.effective_cut ?? [clip.start, clip.end];
  return (
    <li className="flex min-w-0 flex-col gap-2 rounded border border-line bg-card p-3">
      <div className="flex min-w-0 items-start justify-between gap-2">
        <div className="flex min-w-0 flex-col gap-1">
          <span className="flex min-w-0 items-center gap-2">
            <StateBadge state={clip.status} />
            {clip.forced && (
              <QuietBadge
                text="forced"
                title={clip.force_reason ? `reason: ${clip.force_reason}` : "forced pick"}
              />
            )}
            {clip.version_count > 0 && (
              <span className="text-[0.6875rem] tabular-nums text-ink-soft">
                v{clip.latest_version} · {clip.version_count} render
                {clip.version_count === 1 ? "" : "s"}
              </span>
            )}
          </span>
          <span className="font-mono text-[0.6875rem] text-ink-soft">
            {fmtTime(cut[0])}–{fmtTime(cut[1])} · {fmtTime(cut[1] - cut[0])}
          </span>
        </div>
      </div>

      {/* the artifact leads — S3 gallery frame: aspect-preserving
       * media (mixed formats keep their real shape), with the REAL
       * score + REAL duration as overlays. Score is quick-gated:
       * quick-mode plans carry weighted 0.0 (no scoring pass), so a
       * badge there would be a lie. Duration falls back to the cut
       * window when nothing was rendered yet (honest, never zero). */}
      <div className="relative min-w-0">
        {clip.rendered ? (
          <video
            src={clip.video_url}
            poster={clip.thumbnail_url}
            controls
            playsInline
            preload="metadata"
            className="mx-auto block max-h-80 w-auto max-w-full rounded-r1 bg-panel"
          />
        ) : (
          <ClipPlaceholder clip={clip} />
        )}
        {!quick && (
          <span
            title={`weighted score ${clip.weighted_score.toFixed(2)} / 10`}
            className={`absolute left-2 top-2 rounded-pill border bg-card/85 px-2 py-0.5 font-mono text-xs font-semibold tabular-nums ${scoreTone(clip.weighted_score)}`}
          >
            {clip.weighted_score.toFixed(1)}
          </span>
        )}
        <span
          className="pointer-events-none absolute bottom-2 right-2 rounded-pill border border-line bg-card/85 px-2 py-0.5 text-[0.6875rem] tabular-nums text-ink"
          title={
            clip.duration_s !== null
              ? "rendered clip duration"
              : "cut-window length — the clip has no render yet"
          }
        >
          {fmtTime(clip.duration_s ?? cut[1] - cut[0])}
        </span>
        {/* G7 (T1mirror): the D2 download affordance, ported — rendered
            clips only, over the D1 ?download=1 route (the filename is
            SERVER-derived; never a user-supplied name). Ghost chip, never
            the primary slot. */}
        {clip.rendered && (
          <a
            href={`${clip.video_url}?download=1`}
            download
            title="download this clip"
            className="absolute bottom-2 left-2 rounded-pill border border-line bg-card/85 px-2 py-0.5 text-[0.6875rem] text-ink hover:border-accent/50 hover:text-ink"
          >
            download
          </a>
        )}
      </div>
      <PlatformMarks />
      {clip.effective_error && (
        <p className="text-xs text-warn" title="the trim needs repair before re-render">
          cut problem: {clip.effective_error}
        </p>
      )}

      {/* management action bar — CF-5 (D-CF-5-3): the EDITING verbs
          (approve/reject/re-render/re-layout) and the player-editor link
          live in the studio now; this bar carries management only. */}
      <div className="flex flex-wrap items-center gap-1.5">
        <a
          href={`#/clip/${encodeURIComponent(clip.clip_id)}/posting`}
          title="open the posting sheet (eligibility + payload preview)"
          className="inline-flex items-center gap-1.5 whitespace-nowrap rounded border border-glass-edge bg-glass-2 glass-surface-strong px-3 py-1.5 text-xs font-medium text-ink hover:border-accent/40"
        >
          <Send size={13} aria-hidden /> post
        </a>
        <GlassButton
          type="button"
          disabled={busy !== null}
          onClick={() =>
            void onMutate(
              `${clip.clip_id}:meta`,
              `${base}/metadata/regen`,
              {},
            )
          }
          title="regenerate the title/description (LLM with deterministic fallback — m9-6)"
          icon={<Sparkles size={13} aria-hidden />}
        >
          Regen metadata
        </GlassButton>
        <label className="inline-flex cursor-pointer select-none items-center gap-1.5 text-xs font-medium text-ink-soft" title="select for batch apply">
          <input
            type="checkbox"
            checked={batchSelected}
            onChange={() => onToggleBatch(clip.clip_id)}
            aria-label={`select ${clip.clip_id} for batch apply`}
          />
          batch
        </label>
        <GlassButton
          type="button"
          variant="danger"
          disabled={busy !== null}
          onClick={() => void deleteClip()}
          title="delete this clip for good"
          className="ml-auto"
          icon={<Trash2 size={13} aria-hidden />}
        >
          delete
        </GlassButton>
      </div>

    </li>
  );
}
function ClipPlaceholder({ clip }: { clip: UiClipCard }) {
  const [broken, setBroken] = useState(false);
  if (!broken) {
    return (
      <img
        src={clip.thumbnail_url}
        alt=""
        loading="lazy"
        decoding="async"
        onError={() => setBroken(true)}
        className="mx-auto block max-h-80 w-auto max-w-full rounded-r1 border border-line bg-paper"
      />
    );
  }
  return (
    <p className="rounded-r1 border border-line bg-paper p-6 text-center text-xs text-ink-soft">
      not rendered yet
    </p>
  );
}

/** Posting marks (S3, card §4 honesty rule): ONLY platforms that
 * actually have adapters (web/posts.py::POST_PLATFORMS — the same set
 * the posting sheet offers). These say "shippable here", nothing more:
 * per-clip platform targeting is a later lane, and no other platform
 * name may ever appear in this file (the honesty pin scans for it). */
const SHIPPED_MARKS = [
  { id: "youtube_shorts", label: "yt" },
  { id: "tiktok", label: "tiktok" },
  { id: "instagram", label: "ig" },
  { id: "manual", label: "manual" },
] as const;

function PlatformMarks() {
  return (
    <span
      className="flex flex-wrap items-center gap-1"
      title="postable platforms — adapters shipped; per-clip targeting comes later"
    >
      {SHIPPED_MARKS.map((m) => (
        <span
          key={m.id}
          className="rounded border border-line px-1.5 py-0.5 text-[0.625rem] font-medium uppercase tracking-wide text-ink-soft"
        >
          {m.label}
        </span>
      ))}
    </span>
  );
}
