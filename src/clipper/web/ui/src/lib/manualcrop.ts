/** manual-crop G5 — pure geometry helpers (card
 * manual-crop-2026-12-13.md §G5, verdicts D-G5-2/3).
 *
 * JSX-free ON PURPOSE: these functions are the client half of the
 * server's frozen rules and are tested against the real Python
 * implementations (tests/test_manualcrop_g5_2026_12_13.py runs them
 * through node). Keep them dependency-free.
 */
import type { UiEditorEnvelope } from "./api";

/* -- pure geometry (verdict 3) ---------------------------------------- */

/** The crop cell as FRACTIONS of the source — mirrors
 * `clipper.layouts._track_window` exactly (same fit rule, client
 * side): a source at least as wide as the window aspect keeps full
 * height and derives the width; a narrower source keeps full width.
 * Parity note: the server rounds with banker's rounding
 * (int(round())), this side with half-up (Math.round) — identical
 * except on exact .5 pixels, which no real proxy dims hit. */
export function cropCellFractions(
  sourceW: number,
  sourceH: number,
  aw: number,
  ah: number,
): { w: number; h: number } {
  let w: number;
  let h: number;
  if (sourceW * ah >= sourceH * aw) {
    h = sourceH;
    w = Math.min(Math.round(sourceH * (aw / ah)), sourceW);
  } else {
    w = sourceW;
    h = Math.min(Math.round(sourceW * (ah / aw)), sourceH);
  }
  return { w: w / sourceW, h: h / sourceH };
}

/** Clamp a draft center so the window stays inside the source — the
 * normalized mirror of the merge's origin clamp (origin = c*s − w/2 ≥
 * 0). A degenerate axis (cell ≥ source extent) pins at 0.5. */
export function clampCenter(
  cx: number,
  cy: number,
  w: number,
  h: number,
): { cx: number; cy: number } {
  const clampAxis = (v: number, frac: number) =>
    frac >= 1 ? 0.5 : Math.min(Math.max(v, frac / 2), 1 - frac / 2);
  return { cx: clampAxis(cx, w), cy: clampAxis(cy, h) };
}

/** The clip's effective length (s) — the SAME bound the G4 setter
 * validates against (the effective-cut length, windows clip-relative).
 * Fallback: the plan window (an invalid cut refuses server-side). */
export function clipDuration(env: UiEditorEnvelope): number {
  const cut = env.clip.effective_cut;
  if (cut !== null && cut !== undefined) return cut[1] - cut[0];
  return env.clip.end - env.clip.start;
}

/** Min window time extent (s) — validation only requires start < end;
 * the UI keeps a sane floor so a hairline band stays grabbable. */
export const MIN_SPAN_S = 0.5;

/** Keyboard nudge steps (the trim handles' precedent: arrows fine,
 * shift coarse). Center steps are normalized fractions. */
export const CENTER_STEP = 0.01;
export const CENTER_STEP_FAST = 0.05;
export const TIME_STEP_S = 0.5;
export const TIME_STEP_FAST_S = 5;

/** Parse the "9 / 16"-style ratio off the shared ASPECTS vocabulary —
 * the server's FormatPreset enum stays the single source (D-S4a-1). */
export function ratioParts(ratio: string): [number, number] {
  const [aw, ah] = ratio.split("/").map((s) => Number(s.trim()));
  return [aw, ah];
}

/** JSON honesty rounding: floor at the 4th/2nd decimal so a client
 * value never rounds UP past the server's duration bound. */
export const r4 = (v: number) => Math.floor(v * 10000 + 0.5) / 10000;
export const r2 = (v: number) => Math.floor(v * 100 + 0.5) / 100;