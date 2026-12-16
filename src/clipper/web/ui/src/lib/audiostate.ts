/** UX-2 (studio-ux card, 2026-12-16): the ONE honest audio-state model.
 *
 * Pure helper for the studio source player's audio indicator
 * (D-UX2-1, frozen): the SERVER contract stays byte-identical; this
 * module derives the visible state from REAL element truth (does the
 * companion track exist, did it fail to load, is the video playing,
 * did the browser refuse the audio) — nothing is fabricated.
 *
 * Honesty law: "blocked" manifests ONLY while the video is actually
 * playing — a paused blocked track is simply "on" (ready), never a
 * stuck scary badge; the recovery runs on the next play attempt.
 */

export type AudioPlaybackState = "none" | "on" | "blocked" | "error";

/** The element-truth inputs (all booleans — the caller owns the DOM). */
export interface AudioStateInputs {
  /** A companion audio track exists (the envelope shipped audio_url). */
  hasTrack: boolean;
  /** The companion element fired `error` / play() failed for a real
   *  reason (the track failed to load or play — not a refusal). */
  audioErrored: boolean;
  /** The video is actually playing right now. */
  videoPlaying: boolean;
  /** The browser refused the companion audio (NotAllowedError). */
  audioBlocked: boolean;
}

/** Frozen honest copy per state (D-UX2-1): a quiet label + the
 *  tooltip title that carries the detail. No spec codes, no element
 *  jargon — human language only. */
export const AUDIO_STATE_VIEW: Record<
  AudioPlaybackState,
  { label: string; title: string }
> = {
  none: {
    label: "video only",
    title: "No audio track for this source.",
  },
  on: {
    label: "audio on",
    title: "Companion audio (preview quality) plays along with the video.",
  },
  blocked: {
    label: "audio blocked — click to resume",
    title: "The browser blocked the audio — any click or key press resumes it.",
  },
  error: {
    label: "audio unavailable",
    title: "The audio track failed to load.",
  },
};

/** Derive the visible state. Order: no track dominates (an errored /
 *  blocked flag without a track is meaningless); a load failure is an
 *  honest error, never "blocked"; blocked only while the video plays. */
export function deriveAudioState(inputs: AudioStateInputs): AudioPlaybackState {
  if (!inputs.hasTrack) return "none";
  if (inputs.audioErrored) return "error";
  if (inputs.audioBlocked && inputs.videoPlaying) return "blocked";
  return "on";
}