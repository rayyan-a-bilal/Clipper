/** SX-3 (sources-vault card §0.3, D-SX3-2/4, 2026-12-16): the manual-clip
 * geometry for the studio source timeline — PURE logic, no framework
 * imports, runnable under `node --experimental-strip-types` (the
 * G5/UX-1/UX-2/UX-3 discipline: the pins run THIS module, not a copy).
 *
 * The gate constants MIRROR `clipper.cuts` (MIN_CLIP_S/MAX_CLIP_S — the
 * D-V0-2 strict 30–180 s law). The server is the sole authority; these
 * only make the UI honest BEFORE a refused submit. A drift between the
 * two fails the suite (parity pin in
 * tests/test_sources_manual_clip_sx3_2026_12_16.py).
 */

/** Mirror of clipper.cuts.MIN_CLIP_S (D-V0-2 strict gate floor). */
export const MIN_CLIP_S = 30;
/** Mirror of clipper.cuts.MAX_CLIP_S (D-V0-2 strict gate ceiling). */
export const MAX_CLIP_S = 180;
/** D-SX3-2: a drag shorter than this is a click — it clears the draft. */
export const MIN_DRAG_S = 0.5;

/** Tolerance so a boundary-exact window (exactly 30/180 s) reads "ok"
 * despite float dust from the timeline geometry. */
const EPS = 1e-6;

/** An ordered clip window, seconds, start <= end. */
export interface ClipWindow {
  start: number;
  end: number;
}

export type WindowVerdict = "ok" | "too-short" | "too-long";

/** Normalise a (possibly unsorted, possibly out-of-bounds) drag into an
 * ordered window clamped to [0, span]. A non-positive span is a
 * degenerate timeline — the honest zero window, never NaN. */
export function clampWindow(start: number, end: number, span: number): ClipWindow {
  if (!(span > 0)) return { start: 0, end: 0 };
  const s = Math.min(Math.max(Math.min(start, end), 0), span);
  const e = Math.min(Math.max(Math.max(start, end), 0), span);
  return { start: s, end: e };
}

/** Timeline percentage -> seconds (span in seconds). */
export function pctToSec(pct: number, span: number): number {
  if (!(span > 0)) return 0;
  return (pct / 100) * span;
}

/** Seconds -> timeline percentage (span in seconds). */
export function secToPct(sec: number, span: number): number {
  if (!(span > 0)) return 0;
  return (sec / span) * 100;
}

/** Arrow-key nudge (D-SX3-2): move one edge by delta seconds. An edge
 * clamps at the timeline bounds AND never passes its partner edge —
 * the window can shrink to a point but never invert. */
export function nudgeEdge(
  win: ClipWindow,
  edge: "start" | "end",
  delta: number,
  span: number,
): ClipWindow {
  if (edge === "start") {
    const s = Math.min(Math.max(win.start + delta, 0), win.end);
    return { start: s, end: win.end };
  }
  const hi = Math.max(span, win.end);
  const e = Math.max(Math.min(win.end + delta, hi), win.start);
  return { start: win.start, end: e };
}

/** The D-SX3-4 honesty verdict: the D-V0-2 strict gate law, evaluated
 * locally so "Create clip" can be disabled with a concrete reason.
 * Boundary-exact windows (30 / 180 s) are ok (the server admits them). */
export function windowVerdict(start: number, end: number): WindowVerdict {
  const dur = end - start;
  if (dur < MIN_CLIP_S - EPS) return "too-short";
  if (dur > MAX_CLIP_S + EPS) return "too-long";
  return "ok";
}