/** Motion tokens — SP-8 (card sources-polish-2026-12-16; audit §6, M16
 * extension). The app-wide motion LANGUAGE: durations + shared
 * enter/exit variants consumed by the SP-5 drawer, the SP-9 showcase
 * (tabs/toaster/dock), and the SP-10 grid reflow.
 *
 * Pure module — ZERO imports, zero JSX, zero runtime dependency, so the
 * suite runs the REAL TS through ``node --experimental-strip-types``
 * (the SU-2 harness pattern). The framer-motion package itself is only
 * imported at the App root (MotionConfig) and by the components that
 * SP-9/SP-10 wire up — the fence pin enforces that inventory.
 *
 * Compositor-only law (audit §2, the 120fps bar): variants may ONLY
 * touch transform/opacity-family properties (x/y/scale/rotate/opacity)
 * — NEVER layout properties (width/left/height/top/margins). Duration
 * law: slides ≤250 ms (D-SP5-3), micro-interactions ≤150 ms (standing).
 * Reduced motion is honored app-wide by BOTH ``MotionConfig
 * reducedMotion="user"`` (App root) and the index.css kill-switch (M16). */

/* -- duration law (seconds — framer-motion's unit) ------------------------- */

/** Drawer/panel slides: 250 ms is the ceiling (D-SP5-3). */
export const DUR_SLIDE = 0.25;

/** Micro-interactions: 150 ms is the standing ceiling. */
export const DUR_MICRO = 0.15;

/** Per-item stagger step for lists/bursts (SP-9/SP-10). */
export const STAGGER = 0.03;

/** ONE easing vocabulary — the shipped CSS ease-out family, in bezier form. */
export const EASE_OUT: readonly [number, number, number, number] = [
  0, 0, 0.2, 1,
];

/** The slide transition (≤250 ms, ease-out). */
export const slideTransition = {
  duration: DUR_SLIDE,
  ease: EASE_OUT,
} as const;

/** The micro transition (≤150 ms, ease-out). */
export const microTransition = {
  duration: DUR_MICRO,
  ease: EASE_OUT,
} as const;

/** Per-item delay for manual staggering (index-based). */
export function staggerDelay(index: number): number {
  return index * STAGGER;
}

/* -- shared variants (compositor-only props ONLY) -------------------------- */

/** Right-edge drawer (SP-5 nav drawer, D-SHAFT-1 grammar): x-slide + fade. */
export const drawerVariants = {
  hidden: { opacity: 0, x: "100%" },
  open: { opacity: 1, x: 0, transition: slideTransition },
  closed: { opacity: 0, x: "100%", transition: slideTransition },
};

/** Slide-up bar (SP-9 M12, BulkDeleteBar): y-slide + fade. */
export const slideUpVariants = {
  hidden: { opacity: 0, y: "100%" },
  show: { opacity: 1, y: 0, transition: slideTransition },
};

/** Plain fade (toasts, scrims, overlays — micro law). */
export const fadeIn = { opacity: 1, transition: microTransition };
export const fadeOut = { opacity: 0, transition: microTransition };

/** Staggered list container + item (SP-9 dock rows, SP-10 grids). */
export const listVariants = {
  hidden: {},
  show: { transition: { staggerChildren: STAGGER } },
};
export const listItemVariants = {
  hidden: { opacity: 0, y: 4 },
  show: { opacity: 1, y: 0, transition: microTransition },
};

/** Sliding tab indicator (SP-9 M10, GlassTabs) — layoutId pairs with it. */
export const tabPillTransition = microTransition;