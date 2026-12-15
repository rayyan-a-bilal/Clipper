/** studio-redesign S4b — the tracking-boundary overlay.
 *
 * Draws the CURRENT crop window — the S4a `tracking_overlay` JSON
 * (boxes normalized 0..1 by the source dims, `t` clip-relative
 * seconds) — over whatever VideoPreview hosts it, synced to the host
 * video's clock via rAF (the CaptionOverlay discipline: the overlay
 * queries the <video> inside its own box, so it rides the workspace
 * player with zero new player plumbing).
 *
 * Honesty rules (card S4b):
 *  - The boundary IS the subject box — a 2px rect exactly on the crop
 *    window, never covering more than it.
 *  - HOLD-STEP display: the active box is the LATEST key at or before
 *    the clock. No smoothing between keys — the overlay shows what
 *    the layout pass computed, nothing smoother.
 *  - Display downsampling (the card's risk note): keys arrive at
 *    native fps; for display we keep at most one key per KEY_STEP_S
 *    bucket (first wins) — a 60 s clip drops ~1800 keys/track to 1200.
 *  - Keys outside the clip window are clamped away: outside
 *    [clipStart, clipEnd] on the source clock there is NO boundary.
 *  - Zero-is-valid: no tracks/boxes → renders nothing (the stage hides
 *    the boundary honestly instead of drawing a fake one).
 */
import { useEffect, useMemo, useRef, useState } from "react";

import type { UiTrackingBox, UiTrackingOverlay } from "../lib/api";

/** Display downsampling step (s): one key per 0.05 s bucket, first
 * wins. Pinned rule — the server ships native-fps density (payload
 * discipline is the server's; display density is OURS). */
const KEY_STEP_S = 0.05;

/** One persisted subject track to overlay (UR-4b verdict 7 — additive
 * on the host state): queue-painted boxes labeled `class · #id`,
 * sampled with the SAME hold-step + window-clamp + downsampling
 * discipline as the crop boundary. Unset/stale server → no boxes. */
export interface SubjectOverlayTrack {
  track_id: number;
  class_label: string;
  /** Queue palette color (lib/subjectpick.queueColor — ONE palette). */
  color: string;
  boxes: UiTrackingBox[];
}

/** What ReframeStage lifts to the studio shell so the boundary can
 * ride the workspace-level player (S2 invariant: stage switches never
 * remount the player). */
export interface TrackingHostState {
  overlay: UiTrackingOverlay;
  /** The clip's plan window in SOURCE seconds (the host video plays
   * the full source; box `t` is clip-relative). */
  clipStart: number;
  clipEnd: number;
  /** UR-4b (additive, optional): the persisted subject candidates to
   * overlay — undefined on a stale server or a face-only clip. */
  subjects?: SubjectOverlayTrack[];
}

interface ActiveBox {
  role: string;
  x: number;
  y: number;
  w: number;
  h: number;
}

/** Thin a track's keys to one per KEY_STEP_S bucket (first wins).
 * Assumes t-sorted input (the serializer emits key order). */
function thinBoxes(boxes: UiTrackingBox[]): UiTrackingBox[] {
  const out: UiTrackingBox[] = [];
  let lastBucket = Number.NEGATIVE_INFINITY;
  for (const b of boxes) {
    const bucket = Math.floor(b.t / KEY_STEP_S);
    if (bucket !== lastBucket) {
      out.push(b);
      lastBucket = bucket;
    }
  }
  return out;
}

/** PURE sampler: clip-relative time → the active box per track.
 * `t === null` (clock outside the clip window) → no boxes. */
export function sampleBoxes(
  tracks: Array<{ role: string; boxes: UiTrackingBox[] }>,
  t: number | null,
): ActiveBox[] {
  if (t === null) return [];
  const out: ActiveBox[] = [];
  for (const tr of tracks) {
    let active: UiTrackingBox | null = null;
    for (const b of tr.boxes) {
      if (b.t > t) break;
      active = b;
    }
    if (active !== null) {
      out.push({ role: tr.role, x: active.x, y: active.y, w: active.w, h: active.h });
    }
  }
  return out;
}

export function TrackingBoundary({
  overlay,
  clipStart,
  clipEnd,
  subjects,
}: {
  overlay: UiTrackingOverlay;
  clipStart: number;
  clipEnd: number;
  /** UR-4b verdict 7 (optional): subject candidate boxes — hold-step
   * sampled exactly like the crop boundary, painted in queue colors. */
  subjects?: SubjectOverlayTrack[];
}) {
  const boxRef = useRef<HTMLDivElement | null>(null);
  /* clip-relative clock; null = outside the clip window (honest rest) */
  const [t, setT] = useState<number | null>(null);

  const tracks = useMemo(
    () =>
      overlay.tracks.map((tr) => ({ role: tr.role, boxes: thinBoxes(tr.boxes) })),
    [overlay],
  );

  /* UR-4b: the subject tracks thinned with the SAME display rule. */
  const subjectTracks = useMemo(
    () => (subjects ?? []).map((s) => ({ track: s, boxes: thinBoxes(s.boxes) })),
    [subjects],
  );

  /* rAF sync while mounted — cheap: one state write per CHANGED clock
     sample, and only while the video's currentTime moves (the
     CaptionOverlay discipline; no rAF work when paused). The video is
     a SIBLING inside the host box (VideoPreview children mount in the
     player frame) — query from the host, not from this container. */
  useEffect(() => {
    let raf = 0;
    let last: number | null | undefined;
    const dur = clipEnd - clipStart;
    const tick = () => {
      const el = boxRef.current?.parentElement?.querySelector("video");
      if (el) {
        const rel = el.currentTime - clipStart;
        const val = rel < 0 || rel > dur ? null : rel;
        if (val !== last) {
          last = val;
          setT(val);
        }
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [clipStart, clipEnd]);

  const boxes = sampleBoxes(tracks, t);

  /* UR-4b hold-step sampler for the subject boxes (same discipline:
     latest key at or before the clock; outside the window → none). */
  const subjectBoxes =
    t === null
      ? []
      : subjectTracks.flatMap(({ track, boxes: bs }) => {
          let hit: UiTrackingBox | null = null;
          for (const b of bs) {
            if (b.t > t) break;
            hit = b;
          }
          return hit === null ? [] : [{ track, box: hit }];
        });

  return (
    <div
      ref={boxRef}
      data-role="tracking-boundary"
      className="pointer-events-none absolute inset-0 overflow-hidden"
      aria-hidden
    >
      {boxes.map((b, i) => {
        /* normalized 0..1 → percentage placement on the frame */
        const nearTop = b.y < 0.09;
        return (
          <div
            key={`${b.role}:${i}`}
            className="absolute border-2 border-ok"
            style={{
              left: `${b.x * 100}%`,
              top: `${b.y * 100}%`,
              width: `${b.w * 100}%`,
              height: `${b.h * 100}%`,
            }}
          >
            <span
              className={`absolute left-0 rounded-sm bg-ok px-1 font-mono text-[0.625rem] font-medium text-paper ${
                nearTop ? "top-0" : "-top-4"
              }`}
            >
              {b.role}
            </span>
          </div>
        );
      })}
      {/* UR-4b verdict 7 — the candidate subject boxes, queue colors,
          labeled `class · #id`; zero-is-valid (unset → nothing) */}
      {subjectBoxes.map(({ track, box }) => {
        const nearTop = box.y < 0.09;
        return (
          <div
            key={`subject:${track.track_id}`}
            data-role="tracking-subject"
            className="absolute border"
            style={{
              left: `${box.x * 100}%`,
              top: `${box.y * 100}%`,
              width: `${box.w * 100}%`,
              height: `${box.h * 100}%`,
              borderColor: track.color,
            }}
          >
            <span
              className={`absolute left-0 rounded-sm px-1 font-mono text-[0.625rem] font-medium text-paper ${
                nearTop ? "top-0" : "-top-4"
              }`}
              style={{ background: track.color }}
            >
              {track.class_label} · #{track.track_id}
            </span>
          </div>
        );
      })}
    </div>
  );
}