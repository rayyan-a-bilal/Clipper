/** Shared state vocabulary — one tone per job/task state, drawn from
 * the app palette tokens (ok/warn/err/accent). State = colour +
 * hairline border, never fills (Runway discipline from app.css).
 *
 * S0 (studio-redesign, D1 2026-12-11): the file also carries the Liquid
 * Glass material primitives (GlassPanel/GlassCard/GlassTabs/PillInput).
 * They style with tokens ONLY — no ad-hoc CSS; interaction states live
 * once in index.css `.glass-ctl`. */
import { motion } from "framer-motion";
import { useId, type InputHTMLAttributes, type ReactNode } from "react";
import { tabPillTransition } from "../lib/motion";

export type Tone = "ok" | "warn" | "err" | "accent" | "dim";

const TONE_TEXT: Record<Tone, string> = {
  ok: "text-ok",
  warn: "text-warn",
  err: "text-err",
  accent: "text-accent-deep",
  dim: "text-ink-soft",
};

const TONE_BORDER: Record<Tone, string> = {
  ok: "border-ok/40",
  warn: "border-warn/40",
  err: "border-err/40",
  accent: "border-accent/40",
  dim: "border-line",
};

export const TONE_DOT: Record<Tone, string> = {
  ok: "bg-ok",
  warn: "bg-warn",
  err: "bg-err",
  accent: "bg-accent",
  dim: "bg-ink-soft/50",
};

/** Job/task state → tone. Unknown states stay visible as `dim` — a
 * state this map doesn't know must never be invisible (jobgroups.js
 * "Other" rule, carried over). */
export function stateTone(state: string): Tone {
  switch (state) {
    case "done":
      return "ok";
    case "failed":
      return "err";
    case "awaiting_qc":
      return "accent";
    case "queued":
    case "running":
      return "warn";
    case "cancelled":
      return "dim";
    default:
      return "dim";
  }
}

/** D-D2-5 (2026-12-12): the ONE score-tone vocabulary, moved here from
 * JobDetailPage so the registry pill and the Home recent-clips strip can
 * never disagree. Honest quick-gate (S3 card §2): a quick clip ALWAYS
 * carries weighted_score 0.0 by construction — callers gate the BADGE on
 * that (never dress up a quick clip), thresholds below are for real smart
 * scores only. ≥7.2 ok · ≥5.5 warn · below = dim. */
export function scoreTone(score: number): string {
  if (score >= 7.2) return "border-ok/40 text-ok";
  if (score >= 5.5) return "border-warn/40 text-warn";
  return "border-line text-ink-soft";
}

export function StateBadge({ state }: { state: string }) {
  const tone = stateTone(state);
  return (
    <span
      className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded border px-1.5 py-0.5 text-[0.6875rem] font-medium uppercase tracking-wide ${TONE_TEXT[tone]} ${TONE_BORDER[tone]}`}
    >
      <span
        aria-hidden
        className={`inline-block size-[7px] rounded-full ${TONE_DOT[tone]} ${
          state === "running" ? "animate-pulse" : ""
        }`}
      />
      {state.replace(/_/g, " ")}
    </span>
  );
}

export function QuietBadge({ text, title }: { text: string; title?: string }) {
  return (
    <span
      title={title}
      className="inline-flex items-center whitespace-nowrap rounded border border-line px-1.5 py-0.5 text-[0.6875rem] font-medium uppercase tracking-wide text-ink-soft"
    >
      {text}
    </span>
  );
}

/* ---- S0: Liquid Glass primitives (liquid-glass.md §8 inventory) -------- */

/** Level-2 workspace surface: fluid r3 radius, glass-1 fill, the codified
 * glass backdrop (blur + saturate), hairline edge, inset rim highlight, and
 * the single sanctioned sheen. Publishes the concentric-law vars
 * (glass-panel in index.css) so nested children compute their radii.
 * Depth = material — D1 keeps offset glows out of the design language. */
export function GlassPanel({
  className = "",
  sheen = true,
  children,
}: {
  className?: string;
  sheen?: boolean;
  children: ReactNode;
}) {
  return (
    <section
      className={`glass-panel glass-surface border border-glass-edge bg-glass-1 ${
        sheen ? "glass-sheen" : ""
      } ${className}`}
    >
      {children}
    </section>
  );
}

/** Level-2 card surface — same material as GlassPanel (one blur variant,
 * §8). The radius obeys the CONCENTRIC law: standalone it falls back to r2;
 * nested inside a GlassPanel it computes calc(outer − pad) from the
 * inherited vars (glass-nested in index.css). */
export function GlassCard({
  className = "",
  sheen = true,
  ariaLabel,
  children,
}: {
  className?: string;
  sheen?: boolean;
  /** UX-4 (D-UX4-2): optional accessible name — glass sections that
   * replace labelled <section> landmarks keep their name. Additive;
   * consumers that pass nothing render byte-identical. */
  ariaLabel?: string;
  children: ReactNode;
}) {
  return (
    <section
      aria-label={ariaLabel}
      className={`glass-nested glass-surface border border-glass-edge bg-glass-1 ${
        sheen ? "glass-sheen" : ""
      } ${className}`}
    >
      {children}
    </section>
  );
}

/** Stage/tab strip (studio stage rail, caption-studio Presets/Font/
 * Effects): a level-3 glass-2 pill container of real buttons; state is
 * ARIA, so keyboard/AT semantics come for free.
 *
 * SP-9 (D-SP9-1, audit M10): the selected tab's fill is a framer
 * ``layoutId`` indicator that SLIDES between tabs on the shared micro
 * token (framer's layout projection is transform-based — the sanctioned
 * marquee moment). The layoutId is unique PER TABLIST INSTANCE
 * (React ``useId``) — two mounted strips sharing one id would jump the
 * pill between them. The button keeps its 150 ms color transition for
 * the text; the label span rides ``relative`` so it paints above the
 * pill. */
export function GlassTabs({
  tabs,
  active,
  onSelect,
  label,
  className = "",
}: {
  tabs: { id: string; label: string }[];
  active: string;
  onSelect: (id: string) => void;
  label: string;
  className?: string;
}) {
  const pillId = useId();
  return (
    <div
      role="tablist"
      aria-label={label}
      className={`glass-ctl inline-flex max-w-full flex-wrap items-center gap-1 rounded-r2 border border-glass-edge bg-glass-2 glass-surface-strong p-1 sm:flex-nowrap sm:overflow-x-auto sm:rounded-pill ${className}`}
    >
      {tabs.map((t) => (
        <button
          key={t.id}
          type="button"
          role="tab"
          aria-selected={t.id === active}
          onClick={() => onSelect(t.id)}
          className={`glass-ctl relative whitespace-nowrap rounded-pill border px-2.5 py-1 text-[0.8125rem] font-medium transition-colors duration-150 sm:px-3 sm:py-1.5 sm:text-sm ${
            t.id === active
              ? "border-transparent text-ink"
              : "border-transparent text-ink-soft hover:text-ink"
          }`}
        >
          {t.id === active && (
            <motion.span
              layoutId={`${pillId}-tab-pill`}
              transition={tabPillTransition}
              aria-hidden
              className="absolute inset-0 rounded-pill bg-card"
            />
          )}
          <span className="relative">{t.label}</span>
        </button>
      ))}
    </div>
  );
}

/** Pill text input for intake bars (Exp. C). Extends the NewJobForm input
 * pattern with the fluid pill radius + glass-2 material; the global
 * focus-visible accent outline applies untouched. `min-w-0` keeps it inside
 * flex/grid tracks (phone-fit law). */
export function PillInput({
  className = "",
  ...rest
}: InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      {...rest}
      className={`glass-ctl h-10 w-full min-w-0 rounded-pill border border-glass-edge bg-glass-2 glass-surface-strong px-4 text-sm text-ink placeholder:text-ink-soft ${className}`}
    />
  );
}