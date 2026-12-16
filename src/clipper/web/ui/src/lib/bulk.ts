/** SX-4 (card sources-vault-2026-12-16, D-SX4-6) — the PURE half of
 * bulk select/delete: selection toggles + the confirm-dialog
 * composition breakdown. No React, no fetch — pinned over the REAL TS
 * through node (the manualclip precedent).
 *
 * The set lives as a plain string array (the corpora are dozens of
 * ids): immutable helpers, first-appearance order preserved. */

/** Toggle one id in/out of the selection (immutable). */
export function toggleSelect(ids: string[], id: string): string[] {
  return ids.includes(id) ? ids.filter((x) => x !== id) : [...ids, id];
}

/** Select a whole list (the "select all N shown" action). */
export function selectAllIds(ids: string[]): string[] {
  return [...ids];
}

const NOUNS: Record<string, string> = {
  clip: "clip",
  proxy: "proxy",
  thumbnail: "thumbnail",
  caption: "caption",
  source: "source",
};

/** The confirm-dialog breakdown: "7 items: 4 clips, 2 proxies, 1
 * caption". Unknown grammar prefixes read as "asset" — the count is
 * always the SELECTED count (zero-is-valid: describeAssets([]) =
 * "0 items"). */
export function describeAssets(ids: string[]): string {
  const counts = new Map<string, number>();
  for (const id of ids) {
    const kind = NOUNS[id.split(":", 1)[0] ?? ""] ?? "asset";
    counts.set(kind, (counts.get(kind) ?? 0) + 1);
  }
  const parts = [...counts.entries()].map(
    ([kind, n]) => `${n} ${kind}${n === 1 ? "" : "s"}`,
  );
  const head = `${ids.length} ${ids.length === 1 ? "item" : "items"}`;
  return parts.length > 0 ? `${head}: ${parts.join(", ")}` : head;
}