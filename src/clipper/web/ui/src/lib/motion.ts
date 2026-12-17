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

/** Burst stagger (SP-9 M11, D-SP9-3): ids NOT in `seen` are this
 * render's burst — each fresh id takes the next stagger step by
 * ARRIVAL ORDER (the seen ids consume no step, so a burst of one
 * always starts at 0). Pure: inputs never mutated, zero-is-valid on
 * the empty list. Consumed by the Toaster via a seen-ids ref. */
export function burstStagger(
  ids: readonly number[],
  seen: ReadonlySet<number>,
): Record<number, number> {
  const out: Record<number, number> = {};
  let k = 0;
  for (const id of ids) {
    if (!seen.has(id)) out[id] = staggerDelay(k++);
  }
  return out;
}

/* -- shared variants (compositor-only props ONLY) -------------------------- */

/** Right-edge drawer (SP-5 nav drawer, D-SHAFT-1 grammar): x-slide + fade. */
export const drawerVariants = {
  hidden: { opacity: 0, x: "100%" },
  open: { opacity: 1, x: 0, transition: slideTransition },
  closed: { opacity: 0, x: "100%", transition: slideTransition },
};

/** Slide-up bar (SP-9 M12, BulkDeleteBar): y-slide + fade in, and the
 * mirror slide back down on exit (D-SP9-4 — the mount sites wrap the
 * conditional in AnimatePresence so cancel/deselect animates out). */
export const slideUpVariants = {
  hidden: { opacity: 0, y: "100%" },
  show: { opacity: 1, y: 0, transition: slideTransition },
  exit: { opacity: 0, y: "100%", transition: slideTransition },
};

/** Toast enter/exit (SP-9 M11, D-SP9-3): a short y-slide + fade on the
 * micro law. `show` takes the burst-stagger delay (seconds) as its
 * custom value — `burstStagger` feeds it; a solo toast passes 0. */
export const toastVariants = {
  hidden: { opacity: 0, y: 8 },
  show: (delay: number) => ({
    opacity: 1,
    y: 0,
    transition: { ...microTransition, delay },
  }),
  exit: { opacity: 0, y: 8, transition: microTransition },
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

/** Grid/list item WITH an exit state (SP-10 M6/M7 conversion,
 * D-SP10-1): the retired hand-rolled leaving pair — a 4px y-drop,
 * a .99 scale, a fade (the old `translate-y-1 scale-[.99] opacity-0`
 * grammar) — carried VERBATIM into framer form on the micro law.
 * Consumed with `layout` on the item + AnimatePresence `popLayout`
 * around the grid: the exit fires on removal and the surviving items
 * glide into the gap (D-SP10-2). Compositor-only props ONLY. */
export const gridItemVariants = {
  hidden: { opacity: 0, y: 4 },
  show: { opacity: 1, y: 0, transition: microTransition },
  exit: { opacity: 0, y: 4, scale: 0.99, transition: microTransition },
};

/** Sliding tab indicator (SP-9 M10, GlassTabs) — layoutId pairs with it. */
export const tabPillTransition = microTransition;