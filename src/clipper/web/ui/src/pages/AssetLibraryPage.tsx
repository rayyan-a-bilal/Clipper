/** Asset Library page (dashboard-evolution D3, D-D3-1…4, 2026-12-12).
 *
 * The honest index of what is actually on disk: source videos, proxies,
 * rendered clips, thumbnails, caption files — over the ONE new read-only
 * endpoint `GET /api/ui/assets` (db readers + stat, no writes). The page
 * fetches the index ONCE and filters client-side (the D-D1-4 precedent —
 * the corpus is dozens of assets; the server-side type/q/sort params are
 * the API contract, pinned backend-side).
 *
 * Honesty rules carried from the card:
 *  - a listed file that vanished renders the "missing" badge, never a
 *    broken player (exists=false from the server);
 *  - exports are NOT cards of their own — the clip card carries an
 *    "exported" mark (Deliverable 4.2: duplicates live under the clip);
 *  - captions are listed, never previewed — a download row only;
 *  - download anchors reuse the G7 `?download=1` pattern (server-derived
 *    filenames); "used in" links go back to the job / clip editor.
 * Video previews are lazy (`preload="none"`) — the grid never fetches
 * media until asked. */
import { AnimatePresence } from "framer-motion";
import { ArrowRight, Download, FileText, Film } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  getJson,
  postJson,
  type AssetsEnvelope,
  type UiAsset,
  type UiTask,
} from "../lib/api";
import { ago } from "../lib/util";
import { describeAssets, toggleSelect } from "../lib/bulk";
import { useBulkDeleteWatch } from "../lib/bulkwatch";
import { useNotify } from "../lib/notify";
import { GlassCard, QuietBadge } from "../components/bits";
import { BulkDeleteBar } from "../components/BulkDeleteBar";

type TypeKey = "all" | UiAsset["type"];
type SortKey = "recent" | "oldest" | "largest";

const TYPE_CHIPS: { key: TypeKey; label: string }[] = [
  { key: "all", label: "All" },
  { key: "source", label: "Sources" },
  { key: "proxy", label: "Proxies" },
  { key: "clip", label: "Clips" },
  { key: "thumbnail", label: "Thumbnails" },
  { key: "caption", label: "Captions" },
];

const SORTS: { key: SortKey; label: string }[] = [
  { key: "recent", label: "Newest" },
  { key: "oldest", label: "Oldest" },
  { key: "largest", label: "Largest" },
];

function fmtBytes(n: number | null): string {
  if (n === null) return "—";
  if (n >= 1024 * 1024) return `${(n / (1024 * 1024)).toFixed(1)} MB`;
  if (n >= 1024) return `${Math.round(n / 1024)} KB`;
  return `${n} B`;
}

/* Same client-side semantics as the server's _sort_assets: missing rows
 * always last, then the chosen key, id tiebreak (deterministic). */
function sortAssets(list: UiAsset[], sort: SortKey): UiAsset[] {
  const ordered = [...list].sort((a, b) => a.id.localeCompare(b.id));
  if (sort === "largest") {
    ordered.sort((a, b) => (b.size_bytes ?? 0) - (a.size_bytes ?? 0));
  } else {
    ordered.sort((a, b) =>
      sort === "recent"
        ? (b.mtime ?? "").localeCompare(a.mtime ?? "")
        : (a.mtime ?? "\uffff").localeCompare(b.mtime ?? "\uffff"),
    );
  }
  ordered.sort((a, b) => Number(b.exists) - Number(a.exists));
  return ordered;
}

export function AssetLibraryPage() {
  const [assets, setAssets] = useState<UiAsset[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [type, setType] = useState<TypeKey>("all");
  const [sort, setSort] = useState<SortKey>("recent");
  const [q, setQ] = useState("");
  /* SX-4 (D-SX4-5): same grammar as My Projects; source rows are
   * visibly OUT of the selection (the Sources page owns deleting a
   * source — per-card, with the projects guard). */
  const { toast, note } = useNotify();
  const [selectMode, setSelectMode] = useState(false);
  const [selected, setSelected] = useState<string[]>([]);
  const [bulkTask, setBulkTask] = useState<string | null>(null);
  const [bulkBusy, setBulkBusy] = useState(false);

  const load = useCallback(() => {
    getJson<AssetsEnvelope>("/api/ui/assets")
      .then((env) => setAssets(env.assets))
      .catch((e: unknown) => {
        setError(e instanceof Error ? e.message : "could not load assets");
      });
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  /* clip_id -> thumbnail url, for clip-card posters + thumbnail cards
     that link into the editor. Real data only; absent = no poster. */
  const thumbByClip = useMemo(() => {
    const m = new Map<string, string>();
    for (const a of assets ?? []) {
      if (a.type === "thumbnail" && a.clip_id && a.url) {
        m.set(a.clip_id, a.url);
      }
    }
    return m;
  }, [assets]);

  const counts = useMemo(() => {
    const c: Record<string, number> = { all: (assets ?? []).length };
    for (const a of assets ?? []) c[a.type] = (c[a.type] ?? 0) + 1;
    return c;
  }, [assets]);

  const visible = useMemo(() => {
    let list = assets ?? [];
    if (type !== "all") list = list.filter((a) => a.type === type);
    const needle = q.trim().toLowerCase();
    if (needle) {
      list = list.filter((a) =>
        [a.title, a.client, a.clip_id ?? "", a.job_id]
          .join(" ")
          .toLowerCase()
          .includes(needle),
      );
    }
    return sortAssets(list, sort);
  }, [assets, type, q, sort]);

  /* sources are FENCED out of bulk selection (D-SX4-4): deleting a
   * source is the Sources page's explicit per-card action. */
  const selectable = visible.filter((a) => a.type !== "source");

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
      load();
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
    // D-SX4-5: the confirm states the count AND the composition
    // breakdown ("7 items: 4 clips, 2 proxies, 1 caption").
    const ok = window.confirm(
      `Delete ${describeAssets(selected)} for good? Deleting `
        + "a whole clip removes its clips, captions and renders; removing "
        + "a proxy leaves the project itself untouched.",
    );
    if (!ok) return;
    setBulkBusy(true);
    try {
      const r = await postJson<{ ok: boolean; task: string }>(
        "/api/ui/assets/bulk-delete",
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
    <div className="flex min-w-0 flex-col gap-4" data-role="assets-page">
      <header className="flex flex-wrap items-baseline justify-between gap-2">
        <h1 className="text-2xl font-medium tracking-tight">Asset Library</h1>
        {assets && assets.length > 0 && (
          <p className="text-sm text-ink-soft">
            {assets.length} asset{assets.length === 1 ? "" : "s"} on disk
          </p>
        )}
      </header>

      {error && assets === null && (
        <div className="rounded border border-err/40 bg-card p-4 text-sm text-err">
          could not load the asset index — {error}
        </div>
      )}

      {assets !== null && assets.length === 0 && (
        <div className="rounded border border-line bg-card p-6 text-center text-sm text-ink-soft">
          No assets indexed yet — run a job and its sources, proxies and
          rendered clips show up here automatically.
        </div>
      )}

      {assets !== null && assets.length > 0 && (
        <>
          {/* control bar: type chips (with counts) + search + sort */}
          <div className="flex flex-col gap-2" data-role="asset-filters">
            <div className="flex flex-wrap items-center gap-1.5">
              {TYPE_CHIPS.map((c) => (
                <button
                  key={c.key}
                  type="button"
                  aria-pressed={type === c.key}
                  onClick={() => setType(c.key)}
                  className={`glass-ctl rounded-full px-3 py-1.5 text-xs font-medium ${
                    type === c.key ? "text-accent-deep" : "text-ink-soft"
                  }`}
                >
                  {c.label}
                  <span className="ml-1 tabular-nums opacity-70">
                    {counts[c.key] ?? 0}
                  </span>
                </button>
              ))}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <input
                type="search"
                value={q}
                onChange={(e) => setQ(e.target.value)}
                placeholder="Search title, client, clip…"
                aria-label="Search assets"
                className="w-full min-w-0 rounded border border-line bg-paper px-3 py-2 text-sm text-ink placeholder:text-ink-soft/60 sm:w-64"
              />
              <select
                value={sort}
                onChange={(e) => setSort(e.target.value as SortKey)}
                aria-label="Sort assets"
                className="rounded border border-line bg-paper px-2 py-2 text-sm text-ink"
              >
                {SORTS.map((s) => (
                  <option key={s.key} value={s.key}>
                    {s.label}
                  </option>
                ))}
              </select>
              <button
                type="button"
                aria-pressed={selectMode}
                title="select assets for bulk delete"
                onClick={() => (selectMode ? exitSelectMode() : setSelectMode(true))}
                className={`glass-ctl rounded-full border px-3 py-2 text-xs font-medium ${
                  selectMode
                    ? "border-accent/40 text-accent-deep"
                    : "border-line text-ink-soft"
                }`}
                data-role="select-toggle"
              >
                {selectMode ? "selecting" : "Select"}
              </button>
            </div>
          </div>

          {/* SP-9 (D-SP9-4): AnimatePresence lets the bar slide OUT on
           * cancel/deselect — the delete flow itself is untouched. */}
          <AnimatePresence>
            {selectMode && (
              <BulkDeleteBar
                count={selected.length}
                total={selectable.length}
                noun="asset"
                busy={bulkBusy}
                onDelete={() => void deleteSelected()}
                onCancel={exitSelectMode}
                onSelectAll={() =>
                  setSelected((s) =>
                    selectable.every((a) => s.includes(a.id))
                      ? s.filter((id) => !selectable.some((a) => a.id === id))
                      : [
                          ...new Set([
                            ...s,
                            ...selectable.map((a) => a.id),
                          ]),
                        ],
                  )
                }
              />
            )}
          </AnimatePresence>

          {visible.length === 0 ? (
            <div className="rounded border border-line bg-card p-6 text-center text-sm text-ink-soft">
              Nothing matches — clear the search or pick another type.
            </div>
          ) : (
            /* EXPLICIT grid columns (S0 lesson: implicit grids overflow
               at 390px) — one card per asset, media-first. */
            <div
              className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3"
              data-role="asset-grid"
            >
              {visible.map((a) => (
                <AssetCard
                  key={a.id}
                  asset={a}
                  posterUrl={a.clip_id ? thumbByClip.get(a.clip_id) : undefined}
                  selectMode={selectMode}
                  selected={selected.includes(a.id)}
                  onToggleSelect={
                    selectMode
                      ? (id) => setSelected((s) => toggleSelect(s, id))
                      : undefined
                  }
                />
              ))}
            </div>
          )}
        </>
      )}
    </div>
  );
}

function AssetCard({
  asset: a,
  posterUrl,
  selectMode,
  selected,
  onToggleSelect,
}: {
  asset: UiAsset;
  posterUrl?: string;
  /** SX-4 (D-SX4-5): additive — absent select props = the identical
   * card. Source rows show a DISABLED checkbox: deleting a source is
   * the Sources page's per-card action (projects guard). */
  selectMode?: boolean;
  selected?: boolean;
  onToggleSelect?: (id: string) => void;
}) {
  const mediaUrl = a.url ? encodeURI(a.url) : null;
  const isVideo =
    a.exists &&
    mediaUrl !== null &&
    (a.type === "source" || a.type === "proxy" || a.type === "clip");
  const srcFence = a.type === "source";
  return (
    <div className="min-w-0" data-role="asset-card">
      <GlassCard className="flex h-full min-w-0 flex-col p-3">
      {selectMode && (
        <label
          className={`mb-2 flex items-center gap-2 text-xs ${
            srcFence ? "cursor-not-allowed text-ink-soft/60" : "text-ink-soft"
          }`}
          title={
            srcFence
              ? "sources are managed on the Sources page (per-card delete, projects guard)"
              : undefined
          }
        >
          <input
            type="checkbox"
            disabled={srcFence}
            checked={!!selected}
            onChange={() => onToggleSelect?.(a.id)}
            aria-label={`select ${a.title}`}
            data-role="asset-select"
            className="h-4 w-4 accent-(--color-accent-deep)"
          />
          {srcFence ? "on the Sources page" : selected ? "selected" : "select"}
        </label>
      )}
      {isVideo && (
        <video
          src={mediaUrl as string}
          poster={posterUrl ? encodeURI(posterUrl) : undefined}
          controls
          playsInline
          preload="none"
          aria-label={`${a.type} preview: ${a.title}`}
          className="h-36 w-full rounded-xs border border-line bg-paper object-contain"
        />
      )}
      {a.type === "thumbnail" && (
        <img
          src={mediaUrl ?? undefined}
          alt=""
          loading="lazy"
          decoding="async"
          onError={(e) => {
            e.currentTarget.style.display = "none";
          }}
          className="h-36 w-full rounded-xs border border-line bg-paper object-cover"
        />
      )}
      {a.type === "caption" && (
        <div className="flex h-36 w-full flex-col items-center justify-center gap-1 rounded-xs border border-line bg-paper text-ink-soft">
          <FileText size={22} aria-hidden />
          <span className="text-xs">captions.ass</span>
        </div>
      )}
      {!a.exists && (
        <div className="flex h-36 w-full items-center justify-center rounded-xs border border-err/40 bg-paper text-ink-soft">
          <QuietBadge text="missing" title="the file is no longer on disk" />
        </div>
      )}

      <div className="mt-2 min-w-0">
        <p className="truncate text-sm font-medium text-ink" title={a.title}>
          {a.title}
        </p>
        <p className="mt-0.5 truncate text-xs text-ink-soft">
          {[a.client, fmtBytes(a.size_bytes), a.mtime ? ago(a.mtime) : null]
            .filter(Boolean)
            .join(" · ") || "—"}
        </p>
      </div>

      <div className="mt-2 flex flex-wrap items-center gap-2 text-xs">
        {a.exported && <QuietBadge text="exported" title="a posting export of this clip exists" />}
        {a.url && a.exists && (
          <a
            href={`${encodeURI(a.url)}?download=1`}
            download
            title="download (server-derived filename)"
            className="inline-flex items-center gap-1 font-medium text-ink hover:text-accent-deep"
          >
            <Download size={12} aria-hidden /> download
          </a>
        )}
        <a
          href={`#/job/${encodeURIComponent(a.job_id)}`}
          className="inline-flex items-center gap-1 text-ink-soft hover:text-accent-deep"
        >
          project <ArrowRight size={11} aria-hidden />
        </a>
        {a.clip_id && (
          <a
            href={`#/clip/${encodeURIComponent(a.clip_id)}`}
            className="inline-flex items-center gap-1 text-ink-soft hover:text-accent-deep"
          >
            editor <ArrowRight size={11} aria-hidden />
          </a>
        )}
        {(a.type === "source" || a.type === "proxy") && !a.exists && (
          <span className="inline-flex items-center gap-1 text-ink-soft">
            <Film size={12} aria-hidden /> {a.type}
          </span>
        )}
      </div>
      </GlassCard>
    </div>
  );
}