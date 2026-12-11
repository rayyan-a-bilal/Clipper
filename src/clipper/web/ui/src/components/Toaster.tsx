/** Toast stack (bottom-right) — the hxflash parity surface for R1.
 * S1 (studio-redesign): pill-shaped LEVEL-3 floating glass-2 controls
 * (liquid-glass.md §3), same dismiss/poll behaviour as before. */
import { X } from "lucide-react";
import { useNotify } from "../lib/notify";

export function Toaster() {
  const { toasts, dismiss } = useNotify();
  if (toasts.length === 0) return null;
  return (
    <div
      className="fixed bottom-4 right-4 z-50 flex w-80 max-w-[calc(100vw-2rem)] flex-col gap-2"
      role="status"
      aria-live="polite"
    >
      {toasts.map((t) => (
        <div
          key={t.id}
          className={`flex items-start gap-2 rounded-pill border border-glass-edge bg-glass-2 glass-surface-strong px-4 py-2 text-sm ${
            t.kind === "ok" ? "border-l-2 border-l-ok" : "border-l-2 border-l-err"
          }`}
        >
          <span className="min-w-0 flex-1 break-words">{t.text}</span>
          <button
            type="button"
            onClick={() => dismiss(t.id)}
            aria-label="Dismiss"
            className="text-ink-soft hover:text-ink"
          >
            <X size={14} aria-hidden />
          </button>
        </div>
      ))}
    </div>
  );
}