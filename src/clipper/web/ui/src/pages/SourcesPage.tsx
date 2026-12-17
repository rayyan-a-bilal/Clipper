/** Sources page (card sources-vault-2026-12-16 §SX-1) — the VAULT:
 * every imported source video, importable without creating a job.
 *
 * Reads the ONE new endpoint `GET /api/ui/sources` (D-SX1-6); the
 * import affordance is the shared SourceImportPanel (D-SX1-7 — the same
 * component Home mounts). Search is CLIENT-side (D-D3-3 precedent);
 * `exists=false` renders the honest amber missing badge (the file is
 * the truth, the row is the index). Zero-is-valid everywhere: an empty
 * vault shows the quiet "Import your first video" state; a failed fetch
 * says so — nothing is fabricated.
 *
 * SX-4 (D-SX4-4): each card now carries ONE explicit delete —
 * `POST /api/ui/sources/{id}/delete` after a window.confirm; a source
 * still referenced by a project is refused verbatim (409) and the
 * refusal toast is the truth. Bulk asset grids NEVER select sources.
 * SX-2 (D-SX2-6/7): each card carries the shared SourceProjectActions
 * (Auto-clip / Manual over the ONE mirror), and the studio
 * head's "start from source" deep link `#/sources?source=<id>` seeds a
 * focus filter (F1 `?filter=` precedent — unknown id → full grid).
 * Grid discipline: explicit columns (S0 lesson — implicit grids
 * overflow on phones). */
import { AnimatePresence, motion } from "framer-motion";
import { Film, FolderInput, Link2, Trash2, Upload } from "lucide-react";
import { forwardRef, useCallback, useEffect, useMemo, useState } from "react";
import {
  getJson,
  postJson,
  type SourcesEnvelope,
  type UiSourceRow,
} from "../lib/api";
import { ago, fmtTime } from "../lib/util";
import { gridItemVariants, listVariants } from "../lib/motion";
import { useNotify } from "../lib/notify";
import { GlassButton } from "../components/GlassButton";
import { GlassCard, PillInput, QuietBadge } from "../components/bits";
import { SourceImportPanel } from "../components/SourceImportPanel";
import { SourceProjectActions } from "../components/SourceProjectActions";

function fmtBytes(n: number): string {
  if (n >= 1024 * 1024) return `${(n / (1024 * 1024)).toFixed(1)} MB`;
  if (n >= 1024) return `${Math.round(n / 1024)} KB`;
  return `${n} B`;
}

function OriginMark({ row }: { row: UiSourceRow }) {
  return row.origin === "upload" ? (
    <span
      title="Uploaded file"
      className="inline-flex items-center gap-1 text-[0.6875rem] text-ink-soft"
    >
      <Upload size={12} aria-hidden /> upload
    </span>
  ) : (
    <span
      title="Downloaded from a link"
      className="inline-flex items-center gap-1 text-[0.6875rem] text-ink-soft"
    >
      <Link2 size={12} aria-hidden /> link
    </span>
  );
}

/** SP-10 (D-SP10-2/6/7): the card IS a framer grid item — `layout` +
 * gridItemVariants inside the page's AnimatePresence (popLayout); the
 * delete needs NO new state: the refetch removes the row and presence
 * plays the exit. forwardRef lands on the motion element so popLayout
 * measures the exiting card. */
const SourceCard = forwardRef<
  HTMLDivElement,
  {
    row: UiSourceRow;
    /** SX-4 (D-SX4-4): explicit per-card delete; the page owns the
     * confirm + the verbatim server refusal. */
    onDelete: (row: UiSourceRow) => void;
    busy: boolean;
  }
>(function SourceCard({ row, onDelete, busy }, ref) {
  return (
    <motion.div
      ref={ref}
      layout
      data-role="grid-item"
      variants={gridItemVariants}
      exit="exit"
      className="min-w-0"
    >
    {/* SP-1 (card sources-polish-2026-12-16): ProjectCard parity —
       GlassCard ships NO padding, so the card owns it: p-4 surface +
       the gap-2 column rhythm + h-full equal-height grid cards (the
       2026-12-16 user report was content bleeding to the edge). */}
    <GlassCard className="h-full min-w-0 p-4">
      <div className="flex min-w-0 flex-col gap-2" data-role="source-card">
        {row.thumbnail_url && row.exists ? (
          <img
            src={row.thumbnail_url}
            alt=""
            loading="lazy"
            decoding="async"
            className="aspect-video w-full rounded-lg object-cover"
          />
        ) : (
          <div className="flex aspect-video w-full items-center justify-center rounded-lg border border-line bg-glass-2">
            <Film size={22} aria-hidden className="text-ink-soft" />
          </div>
        )}
        <p className="truncate text-sm font-medium text-ink" title={row.title}>
          {row.title}
        </p>
        <p className="truncate text-xs text-ink-soft" title={row.filename}>
          {row.filename}
        </p>
        <div className="flex flex-wrap items-center gap-1.5 text-xs text-ink-soft">
          <OriginMark row={row} />
          {row.duration_s !== null && (
            <span className="tabular-nums">{fmtTime(row.duration_s)}</span>
          )}
          <span className="tabular-nums">{fmtBytes(row.size_bytes)}</span>
          <span>{ago(row.imported_at)}</span>
          {!row.exists && <QuietBadge text="file missing" />}
        </div>
        <SourceProjectActions
          sourceId={row.id}
          exists={row.exists}
          /* SP-1: delete folds INTO the actions' border-t footer row
             (SX-4 keeps the confirm + verbatim server refusal). */
          footerExtra={
            /* SP-6: F4 danger rides the primitive (audit §5); the
             * confirm + verbatim server refusal (SX-4) are untouched. */
            <GlassButton
              type="button"
              disabled={busy}
              onClick={() => onDelete(row)}
              title={
                row.exists
                  ? "delete this source and its file for good"
                  : "remove this vault row (the file is already gone)"
              }
              data-role="source-delete"
              variant="danger"
              icon={<Trash2 size={12} aria-hidden />}
            >
              delete
            </GlassButton>
          }
        />
      </div>
    </GlassCard>
    </motion.div>
  );
});

/** D-SX2-6: seed a focus id from `#/sources?source=<id>` (the F1
 * `?filter=` precedent — validate, unknown/bad param → full grid).
 * Identifier-shaped tokens only; anything else reads as "no focus". */
function focusSourceFromHash(): string | null {
  const m = /[?&]source=([a-z0-9]{1,32})/.exec(window.location.hash || "");
  return m ? m[1] : null;
}

export function SourcesPage() {
  const [env, setEnv] = useState<SourcesEnvelope | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [focus] = useState(focusSourceFromHash);
  const { toast } = useNotify();
  const [deletingId, setDeletingId] = useState<string | null>(null);

  const refetch = useCallback(() => {
    getJson<SourcesEnvelope>("/api/ui/sources")
      .then((e) => {
        setEnv(e);
        setError(null);
      })
      .catch((err: unknown) =>
        setError(
          err instanceof Error ? err.message : "Could not load the vault.",
        ),
      );
  }, []);
  useEffect(refetch, [refetch]);

  /* SX-4 (D-SX4-4): ONE confirm → the EXPLICIT per-card mirror → the
   * server verdict is the toast (409 refusal verbatim; success = one
   * quiet sentence). No task, no dock — a vault row is small. */
  async function deleteSource(row: UiSourceRow) {
    const ok = window.confirm(
      `Delete “${row.title}” for good? The source file and its vault row `
        + "are removed; projects already made from this source keep their "
        + "clips (but must be deleted first while they exist).",
    );
    if (!ok) return;
    setDeletingId(row.id);
    try {
      const r = await postJson<{ ok: boolean; message?: string }>(
        `/api/ui/sources/${encodeURIComponent(row.id)}/delete`,
        {},
      );
      toast(r.message || "source deleted", "ok");
      refetch();
    } catch (e) {
      toast(
        e instanceof Error ? e.message : "could not delete the source",
        "err",
      );
    } finally {
      setDeletingId(null);
    }
  }

  const rows = env?.sources ?? [];
  const focusHits = useMemo(
    () => (focus ? rows.filter((r) => r.id === focus) : null),
    [rows, focus],
  );
  // D-SX2-6 (F1 `?filter=` precedent): an unknown id never hides the
  // vault — the focus degrades to the FULL grid.
  const focused =
    focusHits && focusHits.length > 0 ? focusHits : rows;
  const filtered = useMemo(() => {
    const needle = q.trim().toLowerCase();
    if (!needle) return focused;
    return focused.filter((r) =>
      `${r.title} ${r.filename}`.toLowerCase().includes(needle),
    );
  }, [focused, q]);

  return (
    <div className="flex min-w-0 flex-col gap-4" data-role="sources-page">
      <div className="flex flex-col gap-1">
        <h1 className="text-2xl font-medium tracking-tight text-ink">
          Sources
        </h1>
        <p className="text-sm text-ink-soft">
          Import videos into the vault — no job is created until you make
          one from a source.
        </p>
        {focus && focusHits !== null && focusHits.length > 0 && (
          /* only a real hit narrows the grid — an unknown id already
             degraded to the full grid (no focus note to offer) */
          <p className="text-xs text-ink-soft" data-role="sources-focus">
            Focused on one source —{" "}
            <a href="#/sources" className="text-accent-deep hover:underline">
              show the whole vault
            </a>
            .
          </p>
        )}
      </div>

      <SourceImportPanel onImported={refetch} />

      {error && (
        <p className="text-sm text-err" role="alert">
          {error}
        </p>
      )}

      {rows.length > 0 && (
        <div className="max-w-md">
          <PillInput
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search sources…"
            aria-label="Search sources"
          />
        </div>
      )}

      {rows.length === 0 && !error ? (
        <GlassCard>
          <div
            className="flex flex-col items-center gap-2 px-6 py-10 text-center"
            data-role="sources-empty"
          >
            <FolderInput
              size={26}
              aria-hidden
              className="text-ink-soft"
            />
            <p className="text-sm font-medium text-ink">
              Import your first video
            </p>
            <p className="max-w-sm text-xs text-ink-soft">
              Paste a link or upload a file above — it lands here, and you
              decide when it becomes a project.
            </p>
          </div>
        </GlassCard>
      ) : (
        filtered.length > 0 && (
          /* SP-10 (D-SP10-2/6): popLayout — a deleted card exits while
           * the survivors glide into the gap; the container staggers the
           * first paint (listVariants). `relative` keeps a popped item
           * inside the grid while it fades. */
          <motion.div
            className="relative grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3"
            data-role="sources-grid"
            variants={listVariants}
            initial="hidden"
            animate="show"
          >
            <AnimatePresence mode="popLayout">
              {filtered.map((row) => (
                <SourceCard
                  key={row.id}
                  row={row}
                  onDelete={(r) => void deleteSource(r)}
                  busy={deletingId === row.id}
                />
              ))}
            </AnimatePresence>
          </motion.div>
        )
      )}

      {rows.length > 0 && filtered.length === 0 && (
        <p className="text-sm text-ink-soft">No sources match “{q}”.</p>
      )}
    </div>
  );
}