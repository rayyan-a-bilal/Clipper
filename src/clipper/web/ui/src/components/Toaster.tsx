/** Toast stack (bottom-right) — the hxflash parity surface for R1.
 * S1 (studio-redesign): pill-shaped LEVEL-3 floating glass-2 controls
 * (liquid-glass.md §3), same dismiss/poll behaviour as before.
 * UX-1 (studio-ux, 2026-12-16): human copy layer (D-UX1-1…3) — every
 * toast renders through `lib/humancopy.ts` (the ONE mapping): known
 * error classes become human sentences, raw engineer strings (paths /
 * errnos) never show in the title, and a "details" disclosure keeps
 * the verbatim server string reachable whenever the two differ.
 * Polish: icon per kind, two-line clamp (no layout jump); the shell,
 * dismiss button, and 10 s auto-clear are unchanged.
 *
 * SP-9 (D-SP9-3, audit M11): enter/exit under AnimatePresence with the
 * shared `toastVariants` (short y-slide + fade, micro law) and a BURST
 * STAGGER — toasts that arrived since the last render stagger in by
 * arrival order through the ONE pure `burstStagger` helper. The
 * container renders ALWAYS now (an early `return null` would kill exit
 * animations, and a persistent `role="status"` live region is the
 * a11y-correct shape); it is `pointer-events-none` with
 * `pointer-events-auto` toasts so the always-mounted fixed box never
 * eats clicks. */
import { AnimatePresence, motion } from "framer-motion";
import { Check, TriangleAlert, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { burstStagger, toastVariants } from "../lib/motion";
import { humanize } from "../lib/humancopy";
import { useNotify, type Toast } from "../lib/notify";
import { GlassButton } from "./GlassButton";

function ToastItem({
  t,
  dismiss,
  delay,
}: {
  t: Toast;
  dismiss: (id: number) => void;
  /** burst-stagger delay (seconds) — 0 for a solo toast */
  delay: number;
}) {
  const [open, setOpen] = useState(false);
  const copy = humanize(t.text);
  return (
    <motion.div
      variants={toastVariants}
      initial="hidden"
      animate="show"
      exit="exit"
      custom={delay}
      className={`pointer-events-auto flex items-start gap-2 rounded-pill border border-glass-edge bg-glass-2 glass-surface-strong px-4 py-2 text-sm ${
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
      <GlassButton
        type="button"
        variant="ghost"
        className="size-7"
        onClick={() => dismiss(t.id)}
        aria-label="Dismiss"
        icon={<X size={14} aria-hidden />}
      />
    </motion.div>
  );
}

export function Toaster() {
  const { toasts, dismiss } = useNotify();
  /* Burst bookkeeping (D-SP9-3): ids seen as of the previous render —
   * anything absent from it is part of the CURRENT burst and takes the
   * next stagger step by arrival order. The ref updates after every
   * render, so it always tracks the latest visible set (bounded). */
  const seenRef = useRef<Set<number>>(new Set());
  const delays = burstStagger(
    toasts.map((t) => t.id),
    seenRef.current,
  );
  useEffect(() => {
    seenRef.current = new Set(toasts.map((t) => t.id));
  });
  return (
    <div
      className="pointer-events-none fixed bottom-4 right-4 z-50 flex w-80 max-w-[calc(100vw-2rem)] flex-col gap-2"
      role="status"
      aria-live="polite"
      data-role="toaster"
    >
      <AnimatePresence>
        {toasts.map((t) => (
          <ToastItem
            key={t.id}
            t={t}
            dismiss={dismiss}
            delay={delays[t.id] ?? 0}
          />
        ))}
      </AnimatePresence>
    </div>
  );
}