/** SX-5 (sources-vault card, 2026-12-16): pure player arithmetic — ONE copy
 * (D-SX5-4). The SourceControls component owns DOM listeners/state only;
 * every number law lives here and is pinned over the REAL TS through node.
 *
 * - clampSeek: a seek target is a FINITE number clamped to [0, duration];
 *   unknown (null) or non-finite duration → null = NEVER seek (D-SX5-3's
 *   zero-is-valid law — the UI disables instead of inventing a bound).
 * - volumeFromEl: the honest READ view of the companion audio element —
 *   muted reads as 0, out-of-range clamps, NaN reads as 0.
 * - volumeToEl: the WRITE vocabulary — slider-to-0 mutes, dragging back
 *   up unmutes (D-SX5-4's single vocabulary). NaN lands at 0/muted. */

/** Clamp a seek target into [0, duration]; null = never seek. */
export function clampSeek(
  sec: number,
  duration: number | null,
): number | null {
  if (duration === null || !Number.isFinite(duration)) return null;
  if (!Number.isFinite(sec)) return null;
  return Math.min(Math.max(0, sec), duration);
}

/** The honest slider value for an element's (volume, muted) pair. */
export function volumeFromEl(volume: number, muted: boolean): number {
  if (muted) return 0;
  if (!Number.isFinite(volume)) return 0;
  return Math.min(Math.max(0, volume), 1);
}

/** The element write for a slider value: 0 mutes, anything else unmutes. */
export function volumeToEl(next: number): { volume: number; muted: boolean } {
  if (!Number.isFinite(next)) return { volume: 0, muted: true };
  const v = Math.min(Math.max(0, next), 1);
  return { volume: v, muted: v === 0 };
}
