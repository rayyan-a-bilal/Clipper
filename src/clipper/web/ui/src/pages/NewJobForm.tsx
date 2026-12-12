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
 * for a link; success toasts say the job appears once it lands (the
 * task-watcher handoff to the studio is lane O2). */
import { Plus, X } from "lucide-react";
import { useRef, useState, type DragEvent, type FormEvent } from "react";
import { postJson, postMultipart } from "../lib/api";
import { useNotify } from "../lib/notify";
import { RECIPES, recipeById } from "../lib/recipes";
import { GlassPanel, PillInput } from "../components/bits";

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
}: {
  onQueued: () => void;
  /** Zero-state layout: the options disclosure starts open so the
   * first job can be configured without a hunt (Jinja jobs-page
   * discipline — the create-form leads in the zero state). */
  prominent: boolean;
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

  function pickFile(f: File | null | undefined) {
    if (!f) return;
    setFile(f);
    setUrl(""); // one source at a time — the chip shows what will submit
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    const knobs = { niche, mode, captions, format };
    try {
      if (file) {
        const fd = new FormData();
        fd.append("file", file);
        for (const [k, v] of Object.entries(knobs)) fd.append(k, v);
        await postMultipart("/api/ui/jobs/upload", fd);
        toast(
          `Upload queued — ${file.name} (${fmtSize(file.size)}). ` +
            "The job appears once the video lands. Watch Activity.",
          "ok",
        );
        note(`Upload queued: ${file.name}`, "ok");
        setFile(null);
      } else {
        await postJson("/api/ui/jobs/new", { url, ...knobs });
        toast(
          mode === "quick"
            ? "Auto-edit queued — the job appears once the video lands. Watch Activity."
            : "Download queued — the job appears once the video lands. Watch Activity.",
          "ok",
        );
        note(`${mode === "quick" ? "Auto-edit" : "Get clips"} queued: ${url}`, "ok");
        setUrl("");
      }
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
              disabled={busy}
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
              disabled={file !== null}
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
              disabled={busy}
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
              disabled={busy}
              title={
                mode === "quick"
                  ? "Auto-edit — split into clips fast, no scoring pass"
                  : "Get clips — download + full scoring pass"
              }
              className="shrink-0 rounded-pill bg-accent-deep px-4 py-2 text-sm font-semibold text-paper hover:opacity-90 disabled:opacity-50"
            >
              {busy
                ? file
                  ? "Uploading…"
                  : "Queueing…"
                : mode === "quick"
                  ? "Auto-edit"
                  : "Get clips"}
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

          <p className="text-[0.6875rem] text-ink-soft">
            {activeRecipe && activeRecipe.status === "live" && recipeId !== "custom"
              ? `${activeRecipe.label} — ${activeRecipe.hint}`
              : "Paste a link, or drop a video file on this panel. File types and size limits are enforced server-side."}
          </p>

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
                  <option value="tiktok">vertical 9:16</option>
                  <option value="landscape">landscape</option>
                  <option value="square">square</option>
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