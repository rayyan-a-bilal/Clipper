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
 * No delete surface in v1 (D-SX1-9 — deletion belongs to SX-4); no
 * job creation from here (D-SX1-2 — SX-2 redefines projects from
 * sources). Grid discipline: explicit columns (S0 lesson — implicit
 * grids overflow on phones). */
import { Film, FolderInput, Link2, Upload } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  getJson,
  type SourcesEnvelope,
  type UiSourceRow,
} from "../lib/api";
import { ago, fmtTime } from "../lib/util";
import { GlassCard, PillInput, QuietBadge } from "../components/bits";
import { SourceImportPanel } from "../components/SourceImportPanel";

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

function SourceCard({ row }: { row: UiSourceRow }) {
  return (
    <GlassCard>
      <div className="min-w-0" data-role="source-card">
        {row.thumbnail_url && row.exists ? (
          <img
            src={row.thumbnail_url}
            alt=""
            loading="lazy"
            decoding="async"
            className="mb-2 aspect-video w-full rounded-lg object-cover"
          />
        ) : (
          <div className="mb-2 flex aspect-video w-full items-center justify-center rounded-lg border border-line bg-glass-2">
            <Film size={22} aria-hidden className="text-ink-soft" />
          </div>
        )}
        <p className="truncate text-sm font-medium text-ink" title={row.title}>
          {row.title}
        </p>
        <p className="truncate text-xs text-ink-soft" title={row.filename}>
          {row.filename}
        </p>
        <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-ink-soft">
          <OriginMark row={row} />
          {row.duration_s !== null && (
            <span className="tabular-nums">{fmtTime(row.duration_s)}</span>
          )}
          <span className="tabular-nums">{fmtBytes(row.size_bytes)}</span>
          <span>{ago(row.imported_at)}</span>
          {!row.exists && <QuietBadge text="file missing" />}
        </div>
      </div>
    </GlassCard>
  );
}

export function SourcesPage() {
  const [env, setEnv] = useState<SourcesEnvelope | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [q, setQ] = useState("");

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

  const rows = env?.sources ?? [];
  const filtered = useMemo(() => {
    const needle = q.trim().toLowerCase();
    if (!needle) return rows;
    return rows.filter((r) =>
      `${r.title} ${r.filename}`.toLowerCase().includes(needle),
    );
  }, [rows, q]);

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
            className="flex flex-col items-center gap-2 py-10 text-center"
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
          <div
            className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3"
            data-role="sources-grid"
          >
            {filtered.map((row) => (
              <SourceCard key={row.id} row={row} />
            ))}
          </div>
        )
      )}

      {rows.length > 0 && filtered.length === 0 && (
        <p className="text-sm text-ink-soft">No sources match “{q}”.</p>
      )}
    </div>
  );
}