/** UR-4b — the subject-pick PURE helpers (no JSX, no fetch).
 *
 * The client mirror of the subject-timeline discipline (card
 * subject-track-2026-12-14.md §UR-4b verdicts):
 *
 *  - verdict 4 — ONE palette: a fixed queue palette cycled by queue
 *    index; chip borders, strip bands, pins and overlay boxes all read
 *    the SAME `queueColor(index)`. AMBER IS RESERVED for degraded
 *    spans (D-ST-4) — never a queue color.
 *  - verdict 3 — hold-step sampling (the TrackingBoundary discipline):
 *    the active box is the LATEST key at or before the clock; before a
 *    candidate's first box it is honestly absent (null), never
 *    fabricated.
 *  - the segment membership is HALF-OPEN [start_s, end_s) — the same
 *    semantics the server's compile uses (parity-pinned through node
 *    against the real `rerender.resolve_subject_timeline` output).
 */
import type { UiCandidateRow, UiSubjectSegment } from "./api";

/** The fixed queue palette (cyan / violet / blue / fuchsia / soft
 * rose) — cycled by queue index. Amber is NOT here (reserved). */
export const QUEUE_PALETTE = [
  "#22d3ee",
  "#a78bfa",
  "#60a5fa",
  "#e879f9",
  "#fb7185",
] as const;

/** The ONE degraded color — amber, reserved for loss spans (D-ST-4). */
export const DEGRADED_COLOR = "#f59e0b";

/** Queue index → palette color (cycles; negative-safe). */
export function queueColor(index: number): string {
  const n = QUEUE_PALETTE.length;
  return QUEUE_PALETTE[((index % n) + n) % n];
}

/** A box position, normalized 0..1 (no time — already sampled). */
export interface SubjectBoxView {
  x: number;
  y: number;
  w: number;
  h: number;
}

/** One candidate with its box ACTIVE at the query time. */
export interface ActiveSubject {
  track_id: number;
  class_label: string;
  box: SubjectBoxView;
}

/** Hold-step sampler: per candidate, the LATEST box with t <= query
 * time (t-sorted input, the server's convention). A candidate whose
 * first box is after the query is honestly ABSENT from the result. */
export function activeBoxes(
  candidates: UiCandidateRow[],
  t: number,
): ActiveSubject[] {
  const out: ActiveSubject[] = [];
  for (const c of candidates) {
    let active: [number, number, number, number, number] | null = null;
    for (const b of c.boxes) {
      if (b[0] > t) break;
      active = b;
    }
    if (active !== null) {
      out.push({
        track_id: c.track_id,
        class_label: c.class_label,
        box: { x: active[1], y: active[2], w: active[3], h: active[4] },
      });
    }
  }
  return out;
}

/** Snap a drag-release point (normalized center) to the NEAREST active
 * box center — the pick's verdict-3 semantics. Empty active list →
 * null (the honest "no candidate at the playhead" note, never a
 * fabricated pick). */
export function nearestPick(
  active: ActiveSubject[],
  cx: number,
  cy: number,
): number | null {
  let best: number | null = null;
  let bestD = Number.POSITIVE_INFINITY;
  for (const a of active) {
    const bx = a.box.x + a.box.w / 2;
    const by = a.box.y + a.box.h / 2;
    const d = (bx - cx) ** 2 + (by - cy) ** 2;
    if (d < bestD) {
      bestD = d;
      best = a.track_id;
    }
  }
  return best;
}

/** Half-open membership: the queue-order target ids present in the
 * segment covering time `t` (deduped, first-seen order). No segment →
 * []. Matches the server's resolve_targets membership exactly. */
export function followedAt(
  segments: UiSubjectSegment[] | null | undefined,
  t: number,
): number[] {
  if (!segments) return [];
  const seen: number[] = [];
  for (const s of segments) {
    if (s.start_s <= t && t < s.end_s) {
      for (const id of s.target_track_ids) {
        if (!seen.includes(id)) seen.push(id);
      }
    }
  }
  return seen;
}

/** Queue discipline: pin appends, re-pin removes (order = pin order —
 * the priority queue the server persists verbatim). */
export function togglePin(queue: number[], id: number): number[] {
  return queue.includes(id)
    ? queue.filter((i) => i !== id)
    : [...queue, id];
}