/** Intake pill (card studio-redesign S3, Experience C) — the wide
 * "drop a video link" bar at the top of the jobs page, on the S0 glass
 * primitives (PillInput). Restyle of the R1 NewJobForm: the
 * ``POST /jobs/new`` contract is UNCHANGED (url / niche / mode /
 * captions / format — the server stays the authority).
 *
 * Honesty rules (card §5 + decision D3):
 *  - "Get clips" submits mode=smart (the existing scoring path);
 *    "Auto-edit" submits mode=quick — the SAME knob the classic form's
 *    mode select always carried, now one tap instead of a dropdown.
 *  - URL-ONLY until lane S3U ships the upload backend: there is no
 *    file affordance, and the label says so (a file picker now would
 *    be a lying control).
 *  - niche / captions / format live in a "more options" disclosure —
 *    real knobs stay reachable, the pill stays a pill. */
import { Plus } from "lucide-react";
import { useState, type FormEvent } from "react";
import { postForm } from "../lib/api";
import { useNotify } from "../lib/notify";
import { PillInput } from "../components/bits";

const inputCls =
  "w-full rounded border border-line bg-paper px-3 py-2 text-sm text-ink placeholder:text-ink-soft/60";
const labelCls =
  "mb-1 block text-[0.6875rem] font-semibold uppercase tracking-wide text-ink-soft";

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
  const [captions, setCaptions] = useState("yes");
  const [format, setFormat] = useState("tiktok");

  async function submit(e: FormEvent, mode: "smart" | "quick") {
    e.preventDefault();
    if (busy) return;
    setBusy(true);
    try {
      await postForm("/jobs/new", { url, niche, mode, captions, format });
      toast(
        mode === "quick"
          ? "Auto-edit queued — the job appears once the video lands. Watch Activity."
          : "Download queued — the job appears once the video lands. Watch Activity.",
        "ok",
      );
      note(
        `${mode === "quick" ? "Auto-edit" : "Get clips"} queued: ${url}`,
        "ok",
      );
      setUrl("");
      onQueued();
    } catch (err) {
      toast(err instanceof Error ? err.message : "Could not queue the download.", "err");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form
      onSubmit={(e) => void submit(e, "smart")}
      className="flex min-w-0 flex-col gap-2"
      aria-label="new job from URL"
    >
      {/* flex-wrap + basis-full below sm (S3 CDP, 390px): Chrome keeps a
       * ~42px floor on the URL field, and the two action buttons are
       * 260px together at the 125% root scale — one line overflowed the
       * viewport. Phone: field on its own row, buttons below. */}
      <div className="flex min-w-0 flex-wrap items-center gap-2">
        <span
          aria-hidden
          className="hidden shrink-0 text-accent-deep sm:block"
          title="paste a video link"
        >
          <Plus size={18} />
        </span>
        <PillInput
          aria-label="video URL"
          type="url"
          required
          placeholder="Drop a video link…"
          value={url}
          onChange={(e) => setUrl(e.target.value)}
          className="min-w-0 flex-1 basis-full sm:basis-auto"
        />
        <button
          type="submit"
          disabled={busy}
          className="shrink-0 rounded-pill bg-accent-deep px-4 py-2 text-sm font-semibold text-paper hover:opacity-90 disabled:opacity-50"
        >
          {busy ? "Queueing…" : "Get clips"}
        </button>
        <button
          type="button"
          disabled={busy}
          title="Auto-edit — split into clips fast, no scoring pass"
          onClick={(e) => void submit(e, "quick")}
          className="glass-ctl shrink-0 rounded-pill border border-glass-edge bg-glass-2 px-4 py-2 text-sm font-semibold text-ink hover:text-ink disabled:opacity-50"
        >
          Auto-edit
        </button>
      </div>
      <p className="text-[0.6875rem] text-ink-soft">
        Link intake — local file upload isn't wired yet.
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
  );
}