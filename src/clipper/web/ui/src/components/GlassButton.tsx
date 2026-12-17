/**
 * SP-6 (2026-12-16) — the ONE glass action button, carrying the design
 * audit §1.1 family taxonomy as `variant` (D-SP6-1):
 *
 *   F1 primary    — accent-tinted; ONE actionable primary per view,
 *                   disabled-gating keeps it honest (D-SP6-7)
 *   F2 secondary  — glass panel; gains the accent SWAP when `active`
 *   F3 ghost      — quiet, no chrome; text shifts glass-edge-soft → ink
 *   F4 danger     — destructive delete/abandon
 *   F5 icon       — icon-only; aria-label REQUIRED (audit law)
 *   F8 chip       — small filter chips; `active` swaps to the accent
 *                   selection highlight (never a Tailwind class merge —
 *                   D-SP6-3: state swaps inside the primitive)
 *
 * F6 (tabs) stays `GlassTabs`; F7 (nav rows) stays the drawer's link
 * grammar with the M3 150 ms color transition.
 *
 * The audit §5 signature: the LABEL nudges x+2px on hover — a
 * compositor-only transform inside a `group` button, ≤150 ms, and the
 * M16 reduced-motion kill-switch collapses it app-wide. Icon-only
 * variants render no label and skip the nudge structurally.
 *
 * NO framer here (audit §3 row 6: button micro-interactions stay CSS).
 * Zero behaviour surface: every handler/aria/disabled/type contract
 * rides through to the native <button> untouched (D-SP6-6).
 */
import { forwardRef } from "react";
import type { ButtonHTMLAttributes, ReactNode } from "react";

export type ButtonVariant =
  | "primary"
  | "secondary"
  | "ghost"
  | "danger"
  | "icon"
  | "chip";

export type ButtonSize = "sm" | "md" | "icon";

export interface GlassButtonProps
  extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  /** sm = action density (default) · md = form CTA · icon = shell pill */
  size?: ButtonSize;
  /** lucide node; sm renders 13, md 16, icon variant 18. */
  icon?: ReactNode;
  /**
   * Selection/pressed highlight — SWAPS the color set inside the
   * primitive (secondary and chip variants). The primitive chooses one
   * complete class string; callers never merge state classes onto it.
   */
  active?: boolean;
  /** Merged onto the label span (truncate cases: upload file names). */
  labelClassName?: string;
}

/** F1–F5 + F8 geometry+color, non-active. `className` stays a
 *  geometry-only escape hatch (h-8 / flex-1 / shrink-0 / px overrides). */
const VARIANT_BASE: Record<ButtonVariant, string> = {
  /* accent-deep doubles as the TEXT accent in both themes (index.css
   * dark note) — light-mode contrast stays above the floor. */
  primary: "bg-accent/10 border-accent/50 text-accent-deep hover:bg-accent/20",
  secondary: "bg-glass-2 glass-surface-strong border-glass-edge text-ink-soft",
  ghost: "border-transparent text-ink-soft",
  danger: "bg-err/10 border-err/50 text-err hover:bg-err/20",
  icon: "bg-glass-2 glass-surface-strong border-glass-edge text-ink-soft hover:text-ink",
  chip: "bg-glass-2/60 border-line text-ink-soft",
};

/** Active-state SWAPS (D-SP6-3): complete strings, never appends. */
const ACTIVE_SWAP: Partial<Record<ButtonVariant, string>> = {
  secondary: "border-accent/60 bg-accent/10 text-ink",
  chip: "border-accent/60 bg-accent/10 text-ink",
};

const SIZE_BASE: Record<ButtonSize, string> = {
  sm: "gap-1.5 px-3 py-1 text-xs font-medium",
  md: "h-10 gap-2 px-4 text-sm font-medium",
  icon: "size-10",
};

/** Audit §5 icon sizes as descendant utilities (lucide svg nodes). */
const ICON_CLASS: Record<ButtonSize, string> = {
  sm: "[&>svg]:size-[13px]",
  md: "[&>svg]:size-4",
  icon: "[&>svg]:size-[18px]",
};

export const GlassButton = forwardRef<HTMLButtonElement, GlassButtonProps>(
  function GlassButton(
    {
      variant = "secondary",
      size = "sm",
      icon,
      active = false,
      labelClassName,
      className,
      children,
      ...rest
    },
    ref,
  ) {
    const isIcon = variant === "icon";
    const cls = [
      "glass-ctl group inline-flex items-center justify-center rounded-pill border",
      VARIANT_BASE[variant],
      active ? (ACTIVE_SWAP[variant] ?? "") : "",
      isIcon ? SIZE_BASE.icon : SIZE_BASE[size],
      variant === "ghost" ? "hover:text-ink" : "",
      className ?? "",
    ]
      .join(" ")
      .replace(/\s+/g, " ")
      .trim();
    return (
      <button ref={ref} className={cls} {...rest}>
        {icon ? (
          <span
            className={`inline-flex shrink-0 items-center ${ICON_CLASS[size]}`}
          >
            {icon}
          </span>
        ) : null}
        {isIcon ? null : (
          <span
            className={
              "whitespace-nowrap transition-transform duration-150 group-hover:translate-x-0.5" +
              (labelClassName ? ` ${labelClassName}` : "")
            }
          >
            {children}
          </span>
        )}
      </button>
    );
  },
);
