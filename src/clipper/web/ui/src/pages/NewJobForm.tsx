/** Unified intake landing (opus-intake card, lane O1 — the OpusClip
 * anatomy): "+ Drop video link" pill on the LEFT with the file-picker
 * affordance (+ button, drag-drop onto the panel), the recipe pill
 * dropdown to its RIGHT, submit at the far end — on the S0 glass
 * primitives (GlassPanel + PillInput), dark default, ban-guard clean.
 *
 * Contract discipline (card §O0/§O1):
 *  - submits go through the O0 JSON MIRRORS only —
 *    ``POST /api/ui/jobs/new`` (JSON) / ``POST /api/ui/jobs/upload``
 *    (multipart) — never the classic HTMX intake POSTs;
 *  - a RECIPE (lib/recipes.ts) is a client-side preset over the knobs
 *    the server already honors (``sources.parse_job_knobs``); the
 *    preset lands in the visible knob state below and stays editable —
 *    the "more options" disclosure keeps niche/captions/format/mode
 *    individually reachable (D3);
 *  - COMING recipes render DISABLED with a soon badge and carry zero
 *    knobs (D2 — honest, nothing to submit);
 *  - the file picker does NOT filter extensions client-side: the
 *    server allowlist (``sources.upload_extensions``) is the single
 *    authority — a client mirror would drift into a lying picker. The
 *    server's 422 text is the feedback.
 *
 * Honesty states: busy reads "Uploading…" for a file and "Queueing…"
 * for a link. O2 (D1=A) — direct-to-studio handoff: the mirror answers
 * with the durable TASK id; the pill then shows a processing state and
 * watches GET /api/ui/tasks for THAT task, navigating to
 * #/job/<id>/studio the moment the job lands (both intake lanes). A
 * failed/cancelled intake resets the pill honestly — the Activity dock
 * carries the error, a toast names it. */
import { Plus, X } from "lucide-react";
import { useEffect, useRef, useState, type DragEvent, type FormEvent } from "react";
import {
  getJson,
  postJson,
  postMultipart,
  type TasksEnvelope,
  type UiIntakeResult,
} from "../lib/api";
import { useNotify } from "../lib/notify";
import { FORMAT_OPTIONS } from "../lib/formats";
import { RECIPES, recipeById } from "../lib/recipes";
import { GlassPanel, PillInput } from "../components/bits";

/** Watcher cadence — the Activity dock's 2.5 s discipline (R1/R-b). */
const WATCH_POLL_MS = 2500;

const inputCls =
  "w-full rounded border border-line bg-paper px-3 py-2 text-sm text-ink placeholder:text-ink-soft/60";
const labelCls =
  "mb-1 block text-[0.6875rem] font-semibold uppercase tracking-wide text-ink-soft";

function fmtSize(bytes: number): string {
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  if (bytes >= 1024) return `${Math.round(bytes / 1024)} kB`;
  return `${bytes} B`;
}

export function NewJobForm({
  onQueued,
  prominent,
  recipeRequest,
}: {
  onQueued: () => void;
  /** Zero-state layout: the options disclosure starts open so the
   * first job can be configured without a hunt (Jinja jobs-page
   * discipline — the create-form leads in the zero state). */
  prominent: boolean;
  /** D-D2-3 (dashboard-evolution): the Home quick-start recipe cards
   * re-trigger the recipe pill through this channel — each click bumps
   * the nonce and the form routes it through ``applyRecipe`` (the ONLY
   * applier; a card never writes knobs itself). Optional: absent = the
   * form owns its own recipe pill, untouched (every existing caller). */
  recipeRequest?: { id: string; nonce: number } | null;
}) {
  const { toast, note } = useNotify();
  const [open, setOpen] = useState(prominent);
  const [busy, setBusy] = useState(false);
  const [url, setUrl] = useState("");
  const [niche, setNiche] = useState("");
  const [mode, setMode] = useState<"smart" | "quick">("smart");
  const [captions, setCaptions] = useState("yes");
  const [format, setFormat] = useState("tiktok");
  const [recipeId, setRecipeId] = useState("custom");
  const [file, setFile] = useState<File | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  /* D-D2-3: nonce bookkeeping so the SAME recipe clicked twice still
   * re-applies (React skips identical state; the nonce never repeats). */
  const lastRequest = useRef(0);
  /* O2 (D1=A): the submitted task we are handing off to the studio.
   * While set, the pill is in its processing state and the watcher
   * polls /api/ui/tasks for this exact task id. */
  const [watch, setWatch] = useState<{
    taskId: string;
    label: string;
  } | null>(null);
  const [watchProgress, setWatchProgress] = useState<string | null>(null);
  const disabled = busy || watch !== null;

  const activeRecipe = recipeById(recipeId);

  /** A recipe is a PRESET: it writes its knobs into the visible state;
   * everything else stays as the user left it (D3). */
  function applyRecipe(id: string) {
    setRecipeId(id);
    const r = recipeById(id);
    if (!r || r.status !== "live") return;
    if (r.knobs.mode) setMode(r.knobs.mode);
    if (r.knobs.niche !== undefined) setNiche(r.knobs.niche);
    if (r.knobs.captions) setCaptions(r.knobs.captions);
    if (r.knobs.format) setFormat(r.knobs.format);
  }

  /* D-D2-3: the recipe-card channel rides the SAME applier — one copy
   * of preset semantics, the cards carry zero knob logic. */
  useEffect(() => {
    if (!recipeRequest || recipeRequest.nonce === lastRequest.current) return;
    lastRequest.current = recipeRequest.nonce;
    applyRecipe(recipeRequest.id);
    // Keyed on the request object ONLY: the applier is stable and
    // re-running it on unrelated re-renders would fight user edits.
  }, [recipeRequest]);

  function pickFile(f: File | null | undefined) {
    if (!f) return;
    setFile(f);
    setUrl(""); // one source at a time — the chip shows what will submit
  }

  /** User request 2026-12-16: the DOWNLOAD button beside "Get clips" —
   * yt-dlp the pill's URL into the vault and NOTHING else (no job, no
   * ingest). Same URL state, the SX-1 vault mirror, honest fire-and-
   * watch toast (the Activity dock tracks the task). */
  const [downloading, setDownloading] = useState(false);
  async function downloadOnly() {
    const link = url.trim();
    if (!link || disabled || downloading) return;
    setDownloading(true);
    try {
      await postJson<UiIntakeResult>("/api/ui/sources/import", { url: link });
      toast("Downloading to your vault — watch the Activity tray.", "ok");
      note(`Download queued: ${link}`, "ok");
      setUrl("");
    } catch (err) {
      toast(
        err instanceof Error ? err.message : "Could not start the download.",
        "err",
      );
    } finally {
      setDownloading(false);
    }
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (disabled) return;
    setBusy(true);
    const knobs = { niche, mode, captions, format };
    const label = file
      ? `Upload + ingest — ${file.name}`
      : mode === "quick"
        ? "Auto-edit — download + ingest"
        : "Download + ingest";
    try {
      let res: UiIntakeResult;
      if (file) {
        const fd = new FormData();
        fd.append("file", file);
        for (const [k, v] of Object.entries(knobs)) fd.append(k, v);
        res = await postMultipart("/api/ui/jobs/upload", fd);
        setFile(null);
      } else {
        res = await postJson<UiIntakeResult>("/api/ui/jobs/new", {
          url,
          ...knobs,
        });
        setUrl("");
      }
      toast(
        `Queued — the studio opens when the job lands. ${label}.`,
        "ok",
      );
      note(`Queued: ${label}`, "ok");
      /* O2: the task id rides the mirror response — start the handoff
       * watcher (no job_id yet; the job is created by ingest). */
      if (res.task) setWatch({ taskId: res.task, label });
      onQueued();
    } catch (err) {
      toast(
        err instanceof Error
          ? err.message
          : file
            ? "Could not queue the upload."
            : "Could not queue the download.",
        "err",
      );
    } finally {
      setBusy(false);
    }
  }

  /* O2 watcher (D1=A): poll the tasks envelope for OUR task. The job
   * lands when the row carries job_id (the runner surfaces it) → hash-
   * navigate to the studio. failed/cancelled → reset the pill honestly
   * (the dock carries the error; the toast names it). done WITHOUT a
   * job id (stale server) resets too — never spin on a broken contract.
   * Task not visible yet (window/scroll) → keep watching; poll failure
   * degrades silently like the dock (next tick retries). */
  useEffect(() => {
    if (!watch) return;
    let alive = true;
    const poll = async () => {
      if (document.hidden) return; // wake-on-visible (dock discipline)
      try {
        const env = await getJson<TasksEnvelope>("/api/ui/tasks");
        if (!alive) return;
        const t = env.tasks.find((x) => x.id === watch.taskId);
        if (!t) return;
        if (t.job_id) {
          window.location.hash = `#/job/${encodeURIComponent(t.job_id)}/studio`;
          return;
        }
        if (t.status === "failed" || t.status === "cancelled") {
          setWatch(null);
          setWatchProgress(null);
          toast(
            t.status === "cancelled"
              ? "Intake cancelled — nothing was queued."
              : `Intake failed — ${t.error ?? "see Activity for the reason"}.`,
            "err",
          );
          return;
        }
        if (t.status === "done") {
          setWatch(null);
          setWatchProgress(null);
          toast("Job finished without surfacing an id — check Jobs.", "err");
          return;
        }
        setWatchProgress(t.progress);
      } catch {
        /* silent degradation — dock parity */
      }
    };
    void poll();
    const h = setInterval(poll, WATCH_POLL_MS);
    return () => {
      alive = false;
      clearInterval(h);
    };
  }, [watch]);

  function onDragOver(e: DragEvent) {
    e.preventDefault();
    if (!dragOver) setDragOver(true);
  }

  function onDragLeave(e: DragEvent) {
    // Only leave when the pointer truly exits the panel (child
    // transitions fire dragleave too — flicker otherwise).
    e.preventDefault();
    if (e.currentTarget.contains(e.relatedTarget as Node | null)) return;
    setDragOver(false);
  }

  function onDrop(e: DragEvent) {
    e.preventDefault();
    setDragOver(false);
    pickFile(e.dataTransfer.files?.[0]);
  }

  return (
    <div
      onDragOver={onDragOver}
      onDragLeave={onDragLeave}
      onDrop={onDrop}
      className={`min-w-0 rounded-r3 transition-colors duration-150 ${
        dragOver ? "outline outline-2 outline-accent-deep/70" : ""
      }`}
    >
      <GlassPanel className="flex min-w-0 flex-col gap-2 p-3 sm:p-4">
        <form
          onSubmit={(e) => void submit(e)}
          className="flex min-w-0 flex-col gap-2"
          aria-label="new job"
        >
          {/* flex-wrap + basis-full below sm (S3 CDP, 390px): Chrome
           * keeps a ~42px floor on inputs, so the field owns its row on
           * phones and the controls stack below it. */}
          <div className="flex min-w-0 flex-wrap items-center gap-2">
            <button
              type="button"
              disabled={disabled}
              title="Upload a video file — or drag one onto this panel"
              aria-label="Upload a video file"
              onClick={() => fileInput.current?.click()}
              className="glass-ctl flex size-10 shrink-0 items-center justify-center rounded-pill border border-glass-edge bg-glass-2 text-accent-deep disabled:opacity-50"
            >
              <Plus size={18} aria-hidden />
            </button>
            {/* Hidden picker: NO client-side extension filter — the
             * server allowlist is the single authority (drift = lying
             * picker). Clearing value re-fires change for the same file. */}
            <input
              ref={fileInput}
              type="file"
              className="hidden"
              tabIndex={-1}
              aria-hidden
              onChange={(e) => {
                pickFile(e.target.files?.[0]);
                e.target.value = "";
              }}
            />
            <PillInput
              aria-label="video URL"
              type="url"
              required={file === null}
              disabled={file !== null || disabled}
              placeholder={
                file ? "File selected — remove it to paste a link" : "Drop a video link…"
              }
              title={
                file !== null
                  ? "A file is selected — clear it (✕) to paste a link instead"
                  : "Paste a video link, or drop a file anywhere on this panel"
              }
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              className="min-w-0 flex-1 basis-full sm:basis-auto"
            />
            <select
              aria-label="recipe"
              title="Recipe — a preset over the options below"
              value={recipeId}
              disabled={disabled}
              onChange={(e) => applyRecipe(e.target.value)}
              className="glass-ctl h-10 w-auto min-w-0 shrink rounded-pill border border-glass-edge bg-glass-2 glass-surface-strong px-3 text-sm text-ink disabled:opacity-50"
            >
              {RECIPES.map((r) => (
                <option key={r.id} value={r.id} disabled={r.status === "coming"}>
                  {r.status === "coming" ? `${r.label} — soon` : r.label}
                </option>
              ))}
            </select>
            <button
              type="submit"
              disabled={disabled}
              title={
                mode === "quick"
                  ? "Auto-edit — split into clips fast, no scoring pass"
                  : "Get clips — download + full scoring pass"
              }
              className="shrink-0 rounded-pill bg-accent-deep px-4 py-2 text-sm font-semibold text-paper hover:opacity-90 disabled:opacity-50"
            >
              {watch
                ? "In progress…"
                : busy
                  ? file
                    ? "Uploading…"
                    : "Queueing…"
                  : mode === "quick"
                    ? "Auto-edit"
                    : "Get clips"}
            </button>
            {/* User request 2026-12-16: JUST download the video — the
             * pill's URL goes straight to the vault (yt-dlp, SX-1
             * mirror); no job is created. Disabled without a URL. */}
            <button
              type="button"
              data-role="new-job-download"
              disabled={disabled || downloading || file !== null || !url.trim()}
              title={
                file !== null
                  ? "Remove the file to download a link instead"
                  : "Download — save this video to your vault (no clips, no job)"
              }
              aria-label="Download the video to the vault"
              onClick={() => void downloadOnly()}
              className="glass-ctl shrink-0 rounded-pill border border-glass-edge bg-glass-2 px-4 py-2 text-sm font-semibold text-accent-deep disabled:opacity-50"
            >
              {downloading ? "Starting…" : "Download"}
            </button>
          </div>

          {file && (
            <div className="flex min-w-0 items-center gap-2 text-sm text-ink">
              <span className="truncate" title={file.name}>
                {file.name}
              </span>
              <span className="shrink-0 text-xs tabular-nums text-ink-soft">
                {fmtSize(file.size)}
              </span>
              <button
                type="button"
                aria-label="Remove the selected file"
                title="Remove the selected file"
                onClick={() => setFile(null)}
                className="glass-ctl ml-auto flex size-6 shrink-0 items-center justify-center rounded-pill border border-glass-edge text-ink-soft hover:text-ink"
              >
                <X size={13} aria-hidden />
              </button>
            </div>
          )}

          {watch ? (
            /* O2 processing state (D1=A): honest pill while the task
             * runs — the studio opens when the job lands. Static text
             * only (motion discipline); ◌ is the sanctioned pending
             * glyph; progress rides the task row's own progress text. */
            <p className="text-xs text-ink-soft" role="status">
              ◌ {watch.label} in progress{watchProgress ? ` · ${watchProgress}` : ""} —
              watch Activity. The studio opens when the job lands.
            </p>
          ) : (
            <p className="text-[0.6875rem] text-ink-soft">
              {activeRecipe && activeRecipe.status === "live" && recipeId !== "custom"
                ? `${activeRecipe.label} — ${activeRecipe.hint}`
                : "Paste a link, or drop a video file on this panel. File types and size limits are enforced server-side."}
            </p>
          )}

          <details
            open={open}
            onToggle={(e) => setOpen((e.target as HTMLDetailsElement).open)}
            className="min-w-0"
          >
            <summary className="w-fit cursor-pointer text-xs font-medium text-ink-soft hover:text-ink">
              more options
            </summary>
            <div className="mt-2 grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label className={labelCls} htmlFor="nj-niche">
                  Niche
                </label>
                <input
                  id="nj-niche"
                  className={inputCls}
                  placeholder="general"
                  value={niche}
                  onChange={(e) => setNiche(e.target.value)}
                />
              </div>
              <div>
                <label className={labelCls} htmlFor="nj-format">
                  Format
                </label>
                <select
                  id="nj-format"
                  className={inputCls}
                  value={format}
                  onChange={(e) => setFormat(e.target.value)}
                >
                  {/* SU-3 (D-SU3-4, drift fix): rendered from the ONE
                   * shared list — the missing portrait45 appears and a
                   * future FormatPreset member can never drift here. */}
                  {FORMAT_OPTIONS.map((o) => (
                    <option key={o.value} value={o.value}>
                      {o.label}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <span className={labelCls}>Mode</span>
                <div className="flex gap-1" role="group" aria-label="mode">
                  {(["smart", "quick"] as const).map((m) => (
                    <button
                      key={m}
                      type="button"
                      aria-pressed={mode === m}
                      title={
                        m === "quick"
                          ? "Auto-edit — split into clips fast, no scoring pass"
                          : "Smart — full scoring pass (recommended)"
                      }
                      onClick={() => setMode(m)}
                      className={`glass-ctl rounded-pill border px-3 py-1.5 text-xs font-semibold ${
                        mode === m
                          ? "border-transparent bg-card text-ink"
                          : "border-glass-edge bg-glass-2 text-ink-soft hover:text-ink"
                      }`}
                    >
                      {m === "quick" ? "Auto-edit" : "Smart scoring"}
                    </button>
                  ))}
                </div>
              </div>
              <label className="flex items-center gap-2 text-sm text-ink-soft sm:col-span-2">
                <input
                  type="checkbox"
                  checked={captions === "yes"}
                  onChange={(e) => setCaptions(e.target.checked ? "yes" : "no")}
                  className="size-4 accent-[var(--color-accent-deep)]"
                />
                captions
              </label>
            </div>
          </details>
        </form>
      </GlassPanel>
    </div>
  );
}