/** SX-5 (sources-vault card, 2026-12-16): the SOURCE-stage glass control
 * bar (D-SX5-1…6, card §0.5).
 *
 * Mounted by StudioPage ONLY — it replaces the source player's NATIVE
 * controls; every other VideoPreview consumer keeps native controls
 * (D-SX5-1 by construction). Truth-channel law (D-SX5-2): playback acts
 * on the VIDEO element only (the companion <audio> follows through the
 * UNTOUCHED D-T2A-1 sync glue); the VOLUME control reads/writes the
 * companion AUDIO element only — the proxy carries no audio track (M1
 * -an), so the video element's stream icon would be the greyed-out lie
 * the card forbids. Pure arithmetic comes from lib/playerctl.ts
 * (D-SX5-4); duration truth is the envelope value with an element
 * fallback and an honest disabled state (D-SX5-3, zero-is-valid). The
 * bar fetches NOTHING (D-SX5-5 — zero backend change). */
import { useEffect, useState, type ChangeEvent } from "react";
import { Pause, Play, Volume2, VolumeX } from "lucide-react";

import { clampSeek, volumeFromEl, volumeToEl } from "../lib/playerctl";
import { fmtTime } from "../lib/util";

export function SourceControls({
  videoEl,
  audioEl,
  hasAudio,
  duration,
}: {
  /** The mounted <video> element (VideoPreview's onMediaRef report). */
  videoEl: HTMLVideoElement | null;
  /** The companion <audio> element (VideoPreview's onAudioRef report);
   * null when the job has no audio.wav or the player is not mounted. */
  audioEl: HTMLAudioElement | null;
  /** Envelope truth: the job ships an audio_url (zero-is-valid). */
  hasAudio: boolean;
  /** Envelope duration_s (probe.json truth); null → element fallback. */
  duration: number | null;
}) {
  const [playing, setPlaying] = useState(false);
  const [time, setTime] = useState(0);
  const [elDuration, setElDuration] = useState<number | null>(null);
  const [volume, setVolume] = useState(1);

  /* Video element truth: play state + clock (D-SX5-2 — playback acts
     HERE; the audio glue is D-T2A-1's business, untouched). Re-armed on
     element swap; sync() reads the element, never the other way round. */
  useEffect(() => {
    if (!videoEl) return;
    const sync = () => {
      setPlaying(!videoEl.paused && !videoEl.ended);
      setTime(videoEl.currentTime);
    };
    const onMeta = () => {
      setElDuration(
        Number.isFinite(videoEl.duration) ? videoEl.duration : null,
      );
      sync();
    };
    videoEl.addEventListener("play", sync);
    videoEl.addEventListener("pause", sync);
    videoEl.addEventListener("ended", sync);
    videoEl.addEventListener("timeupdate", sync);
    videoEl.addEventListener("loadedmetadata", onMeta);
    videoEl.addEventListener("durationchange", onMeta);
    sync();
    return () => {
      videoEl.removeEventListener("play", sync);
      videoEl.removeEventListener("pause", sync);
      videoEl.removeEventListener("ended", sync);
      videoEl.removeEventListener("timeupdate", sync);
      videoEl.removeEventListener("loadedmetadata", onMeta);
      videoEl.removeEventListener("durationchange", onMeta);
    };
  }, [videoEl]);

  /* Companion-audio truth (D-SX5-2): the slider reflects the AUDIO
     element's own (volume, muted) — the video stream has no track. */
  useEffect(() => {
    if (!audioEl) return;
    const sync = () => setVolume(volumeFromEl(audioEl.volume, audioEl.muted));
    audioEl.addEventListener("volumechange", sync);
    sync();
    return () => audioEl.removeEventListener("volumechange", sync);
  }, [audioEl]);

  /* D-SX5-3: envelope duration first, element fallback, honest null. */
  const dur = duration ?? elDuration;

  const togglePlay = () => {
    if (!videoEl) return;
    if (videoEl.paused) void videoEl.play().catch(() => undefined);
    else videoEl.pause();
  };

  const onScrub = (e: ChangeEvent<HTMLInputElement>) => {
    const next = clampSeek(Number(e.target.value), dur);
    if (next === null || !videoEl) return;
    setTime(next);
    // the D-T2A-1 seeked glue snaps the companion audio — no new code
    videoEl.currentTime = next;
  };

  const onVolume = (e: ChangeEvent<HTMLInputElement>) => {
    if (!audioEl) return;
    const next = volumeToEl(Number(e.target.value));
    setVolume(next.volume);
    audioEl.volume = next.volume;
    audioEl.muted = next.muted;
  };

  const toggleMute = () => {
    if (!audioEl) return;
    audioEl.muted = !audioEl.muted;
  };

  const volumeDisabled = !hasAudio || !audioEl;

  return (
    <div
      data-role="source-controls"
      className="mt-2 flex min-w-0 flex-wrap items-center gap-x-3 gap-y-2"
    >
      <button
        type="button"
        onClick={togglePlay}
        disabled={!videoEl}
        aria-label={playing ? "Pause" : "Play"}
        title={playing ? "Pause" : "Play"}
        className="glass-ctl inline-flex size-7 shrink-0 items-center justify-center rounded-full text-ink"
      >
        {playing ? (
          <Pause size={13} aria-hidden />
        ) : (
          <Play size={13} aria-hidden />
        )}
      </button>
      <span
        data-role="source-time"
        className="shrink-0 text-xs tabular-nums text-ink-soft"
      >
        {fmtTime(time)} / {dur !== null ? fmtTime(dur) : "–:–"}
      </span>
      <input
        data-role="source-scrub"
        type="range"
        aria-label="seek"
        min={0}
        max={dur ?? 0}
        step={0.1}
        value={time}
        disabled={dur === null || !videoEl}
        title={dur === null ? "unknown length" : "seek"}
        onChange={onScrub}
        className="h-1 min-w-0 flex-1 basis-full accent-accent sm:basis-48"
      />
      <span className="flex min-w-0 shrink-0 items-center gap-1.5">
        <button
          type="button"
          onClick={toggleMute}
          disabled={volumeDisabled}
          aria-label={volume === 0 ? "Unmute" : "Mute"}
          title={hasAudio ? "toggle mute" : "no audio track"}
          className="glass-ctl inline-flex size-7 shrink-0 items-center justify-center rounded-full text-ink"
        >
          {volume === 0 ? (
            <VolumeX size={13} aria-hidden />
          ) : (
            <Volume2 size={13} aria-hidden />
          )}
        </button>
        <input
          data-role="source-volume"
          type="range"
          aria-label="volume"
          min={0}
          max={1}
          step={0.05}
          value={volume}
          disabled={volumeDisabled}
          title={hasAudio ? "volume" : "no audio track"}
          onChange={onVolume}
          className="h-1 w-20 accent-accent sm:w-24"
        />
      </span>
    </div>
  );
}
