/** New-job-from-URL form (card R1, requirement R-d: NO Client field —
 * the user has no clients; the form simply doesn't ask). Posts to the
 * EXISTING route (POST /jobs/new) — Q6 contract: the URL is validated
 * server-side, a `download` task is enqueued, and the job appears in the
 * list once the download lands (watch the Activity dock). */
import { Plus } from "lucide-react";
import { useState, type FormEvent } from "react";
import { postForm } from "../lib/api";
import { useNotify } from "../lib/notify";

const inputCls =
  "w-full rounded border border-line bg-paper px-3 py-2 text-sm text-ink placeholder:text-ink-soft/60";
const labelCls =
  "mb-1 block text-[0.6875rem] font-semibold uppercase tracking-wide text-ink-soft";

export function NewJobForm({
  onQueued,
  prominent,
}: {
  onQueued: () => void;
  /** Zero-state layout: the form leads the page instead of hiding
   * behind a disclosure (Jinja jobs-page discipline). */
  prominent: boolean;
}) {
  const { toast, note } = useNotify();
  const [open, setOpen] = useState(prominent);
  const [busy, setBusy] = useState(false);
  const [url, setUrl] = useState("");
  const [niche, setNiche] = useState("");
  const [mode, setMode] = useState("smart");
  const [captions, setCaptions] = useState("yes");
  const [format, setFormat] = useState("tiktok");

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    try {
      await postForm("/jobs/new", { url, niche, mode, captions, format });
      toast(
        "Download queued — the job appears once the video lands. Watch Activity.",
        "ok",
      );
      note(`Download queued: ${url}`, "ok");
      setUrl("");
      setOpen(false);
      onQueued();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not queue the download.", "err");
    } finally {
      setBusy(false);
    }
  }

  if (!open) {
    return (
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="flex items-center gap-2 rounded border border-line bg-card px-3 py-2 text-sm font-medium text-ink hover:border-accent/40"
      >
        <Plus size={15} aria-hidden className="text-accent-deep" />
        New job from URL
      </button>
    );
  }

  return (
    <form
      onSubmit={(e) => void submit(e)}
      className="rounded border border-line bg-card p-4"
      aria-label="new job from URL"
    >
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-[0.6875rem] font-semibold uppercase tracking-wide text-ink-soft">
          New job from URL
        </h2>
        {!prominent && (
          <button
            type="button"
            onClick={() => setOpen(false)}
            className="text-xs text-ink-soft hover:text-ink"
          >
            hide
          </button>
        )}
      </div>
      <div className="flex flex-col gap-3">
        <div>
          <label className={labelCls} htmlFor="nj-url">
            Video URL
          </label>
          <input
            id="nj-url"
            className={inputCls}
            type="url"
            required
            placeholder="https://…"
            value={url}
            onChange={(e) => setUrl(e.target.value)}
          />
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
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
            <label className={labelCls} htmlFor="nj-mode">
              Mode
            </label>
            <select
              id="nj-mode"
              className={inputCls}
              value={mode}
              onChange={(e) => setMode(e.target.value)}
            >
              <option value="smart">smart — score + select</option>
              <option value="quick">quick — split only</option>
            </select>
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
        </div>
        <div className="flex items-center justify-between gap-3">
          <label className="flex items-center gap-2 text-sm text-ink-soft">
            <input
              type="checkbox"
              checked={captions === "yes"}
              onChange={(e) => setCaptions(e.target.checked ? "yes" : "no")}
              className="size-4 accent-[var(--color-accent-deep)]"
            />
            captions
          </label>
          <button
            type="submit"
            disabled={busy}
            className="rounded bg-accent-deep px-4 py-2 text-sm font-semibold text-paper disabled:opacity-50"
          >
            {busy ? "Queueing…" : "Queue download"}
          </button>
        </div>
      </div>
    </form>
  );
}