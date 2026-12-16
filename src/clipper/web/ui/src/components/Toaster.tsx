/** Toast stack (bottom-right) — the hxflash parity surface for R1.
 * S1 (studio-redesign): pill-shaped LEVEL-3 floating glass-2 controls
 * (liquid-glass.md §3), same dismiss/poll behaviour as before.
 * UX-1 (studio-ux, 2026-12-16): human copy layer (D-UX1-1…3) — every
 * toast renders through `lib/humancopy.ts` (the ONE mapping): known
 * error classes become human sentences, raw engineer strings (paths /
 * errnos) never show in the title, and a "details" disclosure keeps
 * the verbatim server string reachable whenever the two differ.
 * Polish: icon per kind, two-line clamp (no layout jump); the shell,
 * dismiss button, and 10 s auto-clear are unchanged. */
import { useState } from "react";
import { Check, TriangleAlert, X } from "lucide-react";
import { humanize } from "../lib/humancopy";
import { useNotify, type Toast } from "../lib/notify";

function ToastItem({ t, dismiss }: { t: Toast; dismiss: (id: number) => void }) {
  const [open, setOpen] = useState(false);
  const copy = humanize(t.text);
  return (
    <div
      className={`flex items-start gap-2 rounded-pill border border-glass-edge bg-glass-2 glass-surface-strong px-4 py-2 text-sm ${
        t.kind === "ok" ? "border-l-2 border-l-ok" : "border-l-2 border-l-err"
      }`}
    >
      <span
        className={`mt-0.5 shrink-0 ${t.kind === "ok" ? "text-ok" : "text-err"}`}
        aria-hidden
      >
        {t.kind === "ok" ? <Check size={14} /> : <TriangleAlert size={14} />}
      </span>
      <span className="min-w-0 flex-1">
        <span className="line-clamp-2 break-words">{copy.title}</span>
        {copy.detail !== null && (
          <>
            <button
              type="button"
              onClick={() => setOpen((v) => !v)}
              aria-expanded={open}
              className="mt-0.5 block text-xs text-ink-soft underline decoration-dotted underline-offset-2 hover:text-ink"
            >
              {open ? "hide details" : "details"}
            </button>
            {open && (
              <span
                data-role="toast-detail"
                className="mt-1 block max-h-24 overflow-y-auto break-words font-mono text-xs text-ink-soft"
              >
                {copy.detail}
              </span>
            )}
          </>
        )}
      </span>
      <button
        type="button"
        onClick={() => dismiss(t.id)}
        aria-label="Dismiss"
        className="text-ink-soft hover:text-ink"
      >
        <X size={14} aria-hidden />
      </button>
    </div>
  );
}

export function Toaster() {
  const { toasts, dismiss } = useNotify();
  if (toasts.length === 0) return null;
  return (
    <div
      className="fixed bottom-4 right-4 z-50 flex w-80 max-w-[calc(100vw-2rem)] flex-col gap-2"
      role="status"
      aria-live="polite"
      data-role="toaster"
    >
      {toasts.map((t) => (
        <ToastItem key={t.id} t={t} dismiss={dismiss} />
      ))}
    </div>
  );
}