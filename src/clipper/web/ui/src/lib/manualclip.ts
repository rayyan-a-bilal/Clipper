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

/* SU-2 (studio-followups card §SU-2, D-SU2-1, 2026-12-16): the RANGE
   QUEUE arithmetic — a committed drag becomes a chip; the queue is the
   user's multi-range selection. PURE + immutable: every function takes
   the input queue and returns a NEW array (or the SAME array for a
   no-op). Queue order = creation order. Dedupe is by chip IDENTITY
   (the component owns unique ids), never by range — identical or
   overlapping ranges are legal queue members; the server owns window
   semantics (each chip = one clip through the EXISTING mirror). */

/** A committed manual range in the queue. `id` is the identity key
 * (component-owned, unique per append) — NOT a range key. */
export interface RangeChip {
  id: number;
  start: number;
  end: number;
}

/** Append a window as a chip with the given unique id (creation order
 * = queue order). An id already present makes this a NO-OP returning
 * the SAME array (identity dedupe, D-SU2-1). The input is never
 * mutated. */
export function appendChip(
  queue: RangeChip[],
  win: ClipWindow,
  id: number,
): RangeChip[] {
  if (queue.some((c) => c.id === id)) return queue;
  return [...queue, { id, start: win.start, end: win.end }];
}

/** Remove the chip with the given id; an unknown id is a no-op
 * returning the SAME array. The input is never mutated. */
export function removeChip(queue: RangeChip[], id: number): RangeChip[] {
  if (!queue.some((c) => c.id === id)) return queue;
  return queue.filter((c) => c.id !== id);
}

/** The chip's OWN gate verdict — the ONE windowVerdict vocabulary
 * (D-SU2-1/4: marked, excluded from Create, honestly named). */
export function chipVerdict(chip: RangeChip): WindowVerdict {
  return windowVerdict(chip.start, chip.end);
}

/** The Create set: chips passing the gate, in CREATION order
 * (D-SU2-4/5 — gate-failing chips are excluded, never silently).
 * Always a NEW array (the input is never mutated). */
export function okChips(queue: RangeChip[]): RangeChip[] {
  return queue.filter((c) => chipVerdict(c) === "ok");
}

/** Nudge one edge of the chip with the given id (D-SU2-3 — the arrow
 * handles act on the SELECTED chip). Reuses the ONE nudgeEdge law
 * (bounds clamp; an edge never passes its partner). An unknown id is
 * a no-op returning the SAME array; the input is never mutated. */
export function nudgeChip(
  queue: RangeChip[],
  id: number,
  edge: "start" | "end",
  delta: number,
  span: number,
): RangeChip[] {
  if (!queue.some((c) => c.id === id)) return queue;
  return queue.map((c) =>
    c.id === id
      ? { id: c.id, ...nudgeEdge({ start: c.start, end: c.end }, edge, delta, span) }
      : c,
  );
}
