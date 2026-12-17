/** SX-4 (card sources-vault-2026-12-16 §SX-4, D-SX4-5) — the ONE
 * bulk-selection bar shared by My Projects + Asset Library: selection
 * count · select-all-shown · the destructive action · cancel. The
 * delete button is danger-ghost grammar (err border on hover, never an
 * accent fill — the studio's accent stays reserved for primaries).
 * Disabled at zero selection; the count in the label IS the confirm
 * count (no separate summary to reconcile).
 *
 * SP-9 (D-SP9-4, audit M12): the bar slides up on appear and back down
 * on exit through the shared `slideUpVariants` (compositor-only
 * transform + fade; the mount sites wrap it in AnimatePresence). Every
 * contract — data-role hooks, confirm, busy gating, select-all —
 * passes through untouched; this is presentation only. */
import { motion } from "framer-motion";
import { slideUpVariants } from "../lib/motion";

export function BulkDeleteBar({
  count,
  total,
  noun,
  busy,
  onDelete,
  onCancel,
  onSelectAll,
}: {
  count: number;
  /** the selectable rows currently shown (select-all operates on the
   * VISIBLE set only — honest label) */
  total: number;
  noun: string;
  busy: boolean;
  onDelete: () => void;
  onCancel: () => void;
  /** absent = no select-all affordance (nothing filterable) */
  onSelectAll?: () => void;
}) {
  return (
    <motion.div
      data-role="bulk-delete-bar"
      variants={slideUpVariants}
      initial="hidden"
      animate="show"
      exit="exit"
      className="flex flex-wrap items-center gap-2 rounded border border-line bg-card px-3 py-2"
    >
      <span className="text-xs font-medium text-ink" aria-live="polite">
        {count} {noun} selected
      </span>
      {onSelectAll && (
        <button
          type="button"
          onClick={onSelectAll}
          className="glass-ctl rounded-pill border border-line px-3 py-1 text-xs font-medium text-ink-soft"
        >
          select all {total} shown
        </button>
      )}
      <button
        type="button"
        disabled={count === 0 || busy}
        onClick={onDelete}
        data-role="bulk-delete-go"
        title={`delete the ${count} selected ${noun} for good`}
        className="rounded border border-transparent px-3 py-1.5 text-xs font-semibold text-err transition-colors hover:border-err/40 hover:bg-err/10 disabled:opacity-40 disabled:hover:border-transparent disabled:hover:bg-transparent"
      >
        Delete selected ({count})
      </button>
      <button
        type="button"
        onClick={onCancel}
        className="ml-auto rounded border border-transparent px-3 py-1.5 text-xs font-medium text-ink-soft hover:text-ink"
      >
        cancel
      </button>
    </motion.div>
  );
}