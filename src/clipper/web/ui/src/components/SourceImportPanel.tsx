/** SX-1 (card sources-vault-2026-12-16, D-SX1-7) — the ONE shared
 * source-import panel, mounted on BOTH the Sources page and Home.
 *
 * URL pill + file picker + drag-drop over the O1 primitives (PillInput /
 * glass-ctl) submitting ONLY through the SX-1 mirrors
 * (`/api/ui/sources/import` JSON, `/api/ui/sources/upload` multipart) —
 * a vault import NEVER creates a job (D-SX1-2; the job-intake NewJobForm
 * stays untouched beside it). After submit the panel watches its task
 * on `/api/ui/tasks` (O2 watcher discipline, 2.5 s) and calls
 * `onImported` when the task goes done — the Sources grid refetches;
 * failed/cancelled toasts honestly (the dock carries the error).
 *
 * Zero-is-valid: no file chosen + empty pill = nothing submits; the
 * server re-validates everything (the client check is UX, not trust). */
import { Upload } from "lucide-react";
import { useEffect, useRef, useState, type DragEvent, type FormEvent } from "react";
import {
  getJson,
  postJson,
  postMultipart,
  type TasksEnvelope,
  type UiIntakeResult,
} from "../lib/api";
import { useNotify } from "../lib/notify";
import { PillInput } from "./bits";

const WATCH_POLL_MS = 2500;

export function SourceImportPanel({
  onImported,
  primaryAction = "import",
  focusSignal = 0,
}: {
  /** Called when the watched task reaches `done` — the Sources page
   * refetches the grid. Optional (Home has no grid; the toast is the
   * whole feedback there). */
  onImported?: () => void;
  /** "download" = the Home affordance (user request 2026-12-16): the
   * submit reads "Download" and the toasts say "Downloaded". Default
   * "import" keeps the Sources page copy untouched (one panel copy). */
  primaryAction?: "import" | "download";
  /** Increment to focus the URL pill (Home's button reveals + focuses). */
  focusSignal?: number;
}) {
  const { toast, note } = useNotify();
  const [busy, setBusy] = useState(false);
  const [url, setUrl] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [dragOver, setDragOver] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const [watch, setWatch] = useState<{ taskId: string; label: string } | null>(
    null,
  );
  const disabled = busy || watch !== null;
  const isDl = primaryAction === "download";
  const rowRef = useRef<HTMLDivElement>(null);

  /* Home's "Download a video" button reveals this panel and focuses the
   * URL pill (focusSignal is a counter — each increment focuses once). */
  useEffect(() => {
    if (focusSignal > 0) {
      rowRef.current?.querySelector("input")?.focus();
    }
  }, [focusSignal]);

  function pickFile(f: File | null | undefined) {
    if (!f) return;
    setFile(f);
    setUrl(""); // one source at a time — the chip shows what will import
  }

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (disabled) return;
    if (!file && !url.trim()) return; // nothing to import — silent no-op
    setBusy(true);
    const verb = isDl ? "Download" : "Import";
    const label = file ? `${verb} — ${file.name}` : `${verb} — link`;
    try {
      let res: UiIntakeResult;
      if (file) {
        const fd = new FormData();
        fd.append("file", file);
        res = await postMultipart("/api/ui/sources/upload", fd);
        setFile(null);
      } else {
        res = await postJson<UiIntakeResult>("/api/ui/sources/import", {
          url: url.trim(),
        });
        setUrl("");
      }
      toast(`Queued — ${label}.`, "ok");
      note(`Queued: ${label}`, "ok");
      if (res.task) setWatch({ taskId: res.task, label });
    } catch (err) {
      toast(
        err instanceof Error
          ? err.message
          : `Could not queue the ${primaryAction}.`,
        "err",
      );
    } finally {
      setBusy(false);
    }
  }

  /* O2 watcher: poll the tasks envelope for OUR task (same discipline
   * as the NewJobForm handoff — no job navigation here, the vault has
   * no destination page yet; SX-2 owns what "open" means). */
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
        if (t.status === "failed" || t.status === "cancelled") {
          setWatch(null);
          toast(
            t.status === "cancelled"
              ? "Import cancelled — nothing was queued."
              : `Import failed — ${t.error ?? "see Activity for the reason"}.`,
            "err",
          );
          return;
        }
        if (t.status === "done") {
          setWatch(null);
          toast(
            isDl
              ? "Video downloaded into the vault."
              : "Source imported into the vault.",
            "ok",
          );
          onImported?.();
          return;
        }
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
    // onImported is intentionally NOT a dep — a new closure per render
    // would restart the poll and miss ticks (same as the O2 watcher).
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [watch]);

  function onDragOver(e: DragEvent) {
    e.preventDefault();
    if (!dragOver) setDragOver(true);
  }
  function onDragLeave() {
    setDragOver(false);
  }
  function onDrop(e: DragEvent) {
    e.preventDefault();
    setDragOver(false);
    pickFile(e.dataTransfer.files?.[0]);
  }

  return (
    <form onSubmit={submit} onDragOver={onDragOver} onDragLeave={onDragLeave} onDrop={onDrop} data-role="source-import-panel">
      <div className="flex flex-col gap-2 sm:flex-row" ref={rowRef}>
        <div className="min-w-0 flex-1">
          <PillInput
            value={url}
            onChange={(e) => {
              setUrl(e.target.value);
              if (e.target.value) setFile(null);
            }}
            placeholder="Paste a video link…"
            aria-label="Video link to import"
            disabled={disabled}
          />
        </div>
        <button
          type="button"
          onClick={() => fileInput.current?.click()}
          disabled={disabled}
          className={`glass-ctl inline-flex h-10 shrink-0 items-center gap-2 rounded-pill border px-4 text-sm font-medium ${
            dragOver
              ? "border-accent/50 text-accent-deep"
              : "border-glass-edge text-ink"
          } disabled:opacity-60`}
        >
          <Upload size={15} aria-hidden />
          {file ? file.name : "Upload file"}
        </button>
        <button
          type="submit"
          disabled={disabled || (!file && !url.trim())}
          className="glass-ctl inline-flex h-10 shrink-0 items-center rounded-pill border border-glass-edge bg-accent/10 px-4 text-sm font-semibold text-accent-deep disabled:opacity-50"
        >
          {watch
            ? isDl
              ? "Downloading…"
              : "Importing…"
            : busy
              ? "Queueing…"
              : isDl
                ? "Download"
                : "Import"}
        </button>
      </div>
      <input
        ref={fileInput}
        type="file"
        /* NO accept list — the server allowlist
         * (sources.upload_extensions) is the single authority (O1 pin:
         * a client-mirrored extension list is a lying picker). The
         * server's 422 toast is the honest refusal. */
        className="hidden"
        aria-hidden
        tabIndex={-1}
        onChange={(e) => pickFile(e.target.files?.[0])}
      />
      {dragOver && !file && (
        <p className="text-xs text-ink-soft">Drop a video file to import it.</p>
      )}
      {isDl && !file && !url.trim() && (
        <p className="text-xs text-ink-soft">
          Paste a link (YouTube, and other yt-dlp-supported sites) — the video
          lands in your vault, ready to clip.
        </p>
      )}
    </form>
  );
}