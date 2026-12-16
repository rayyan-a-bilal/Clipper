/** studio-redesign S2 — the SHARED player shell.
 *
 * One copy of the "video is the hero" pattern, extracted from the R3
 * clip editor (card studio-redesign S2: the studio workspace and the
 * editor must never grow two copies of the player). Behaviour-identical
 * to the R3 player block: aspect-ratio container, a controlled-free
 * `<video>` (controls/playsInline/preload=metadata) when there is
 * media, an honest placeholder otherwise; overlay children (e.g.
 * CaptionOverlay) stack above via absolute positioning.
 *
 * UX-2 (studio-ux, 2026-12-16): the companion-audio path grew an
 * ADDITIVE honest-state report (D-UX2-2/4) — the element truth
 * (playing / refused / failed) is derived through the pure
 * `lib/audiostate.ts` model and surfaced via the optional
 * `onAudioState` callback; a NotAllowedError refusal arms a retry on
 * the NEXT user gesture (the real-world silent case). The sync law
 * D-T2A-1 (docs/spec/pipeline.md) is untouched; consumers that pass
 * no callback (R3 editor, stage-local players) see zero change.
 *
 * UX-3 (studio-ux, 2026-12-16): ADDITIVE `onMediaRef` report
 * (D-UX3-5) — the caller receives the <video> ELEMENT (and null on
 * unmount/remount) and may seek it (the studio's clip rail / source
 * regions navigate the playhead); the component owns no seek policy
 * of its own, so consumers that pass nothing are untouched. *
 *
 * SX-5 (sources-vault, 2026-12-16): TWO more additive props
 * (D-SX5-1) — `nativeControls` (default true: every existing render
 * keeps the `controls` attribute byte-identically; ONLY the studio's
 * source stage opts out and mounts SourceControls) and `onAudioRef`
 * (the companion-audio ELEMENT report, the onMediaRef pattern — the
 * custom bar drives volume through this reference, never by DOM
 * query, D-SX5-2). Consumers that pass nothing are untouched. */
import { useEffect, useRef, useState, type CSSProperties, type ReactNode } from "react";
import { PlaySquare } from "lucide-react";

import { deriveAudioState, type AudioPlaybackState } from "../lib/audiostate";

/** Companion-audio drift tolerance (s): below this the audio keeps its
 * own clock; above it we resnap (D-T2A-1, docs/spec/pipeline.md). */
const AUDIO_DRIFT_SNAP_S = 0.25;

/** The element truth behind the derived audio state (D-UX2-2). */
interface AudioTruth {
  videoPlaying: boolean;
  audioBlocked: boolean;
  audioErrored: boolean;
}

const FRESH_TRUTH: AudioTruth = {
  videoPlaying: false,
  audioBlocked: false,
  audioErrored: false,
};

export function VideoPreview({
  videoKey,
  src,
  poster,
  aspectRatio,
  maxHeight = "62vh",
  rendered,
  placeholderLabel,
  audioSrc,
  objectFit,
  nativeControls = true,
  onTimeUpdate,
  onLoadedMetadata,
  onAudioState,
  onMediaRef,
  onAudioRef,
  children,
}: {
  /** Re-mounts the <video> when the underlying media changes (R3 key). */
  videoKey: string;
  src: string;
  poster?: string;
  /** CSS aspect-ratio value, e.g. "16 / 9". */
  aspectRatio: string;
  maxHeight?: string;
  rendered: boolean;
  placeholderLabel: string;
  onTimeUpdate?: (el: HTMLVideoElement) => void;
  onLoadedMetadata?: (el: HTMLVideoElement) => void;
  /** Optional companion audio track (studio source stage: the proxy is
   * video-only BY M1 DESIGN — audio.wav rides alongside). When set, a
   * hidden <audio> is glued to the video clock; the R3 editor never
   * passes it (the rendered clip carries burned-in audio natively). */
  audioSrc?: string;
  /** Additive (studio-redesign S4b): CSS object-fit for the <video> —
   * the reframe stage's crop preview uses "cover" inside an
   * aspect-ratio box (the CSS crop approximation). Undefined keeps the
   * default for every existing consumer. */
  objectFit?: CSSProperties["objectFit"];
  /** Additive (UX-2, D-UX2-2): reports the DERIVED companion-audio
   * state on every change (and once on mount) — the caller renders the
   * honest indicator. Consumers that pass nothing are untouched. */
  onAudioState?: (state: AudioPlaybackState) => void;
  /** Additive (UX-3, D-UX3-5): reports the <video> ELEMENT on mount and
   * null on unmount/remount (never rendered -> null). The caller may
   * SEEK (studio clip rail / source regions); this component owns no
   * seek policy. Consumers that pass nothing are untouched. */
  onMediaRef?: (el: HTMLVideoElement | null) => void;
  /** Additive (SX-5, D-SX5-1): whether the <video> keeps its NATIVE
   * control bar. Default true — every existing consumer renders
   * byte-identically; ONLY the studio source stage passes false and
   * mounts components/SourceControls in its place. */
  nativeControls?: boolean;
  /** Additive (SX-5, D-SX5-2): reports the companion <audio> ELEMENT
   * (and null on unmount) through the same pattern as onMediaRef —
   * the custom control bar's volume reads/writes THIS element (the
   * proxy has no audio track; the video stream's icon would be a lie).
   * Consumers that pass nothing are untouched. */
  onAudioRef?: (el: HTMLAudioElement | null) => void;
  children?: ReactNode;
}) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [truth, setTruth] = useState<AudioTruth>(FRESH_TRUTH);
  const onAudioStateRef = useRef(onAudioState);
  onAudioStateRef.current = onAudioState;
  const onMediaRefRef = useRef(onMediaRef);
  onMediaRefRef.current = onMediaRef;
  const onAudioRefRef = useRef(onAudioRef);
  onAudioRefRef.current = onAudioRef;

  /* UX-3 (D-UX3-5): element-identity report only — the effect runs
     AFTER the DOM commit, so videoRef.current is the mounted element
     (null when the honest placeholder stands in). */
  useEffect(() => {
    onMediaRefRef.current?.(videoRef.current);
    return () => onMediaRefRef.current?.(null);
  }, [videoKey, src, rendered]);

  /* SX-5 (D-SX5-2): the SAME element-report pattern for the companion
     <audio> — effect-after-DOM-commit (audioRef.current is the mounted
     element; null when there is no audioSrc or the placeholder stands
     in). The custom bar owns volume policy; this reports identity. */
  useEffect(() => {
    onAudioRefRef.current?.(audioRef.current);
    return () => onAudioRefRef.current?.(null);
  }, [audioSrc, videoKey]);

  /* UX-2 (D-UX2-2): report the derived state whenever the element
     truth changes (and once on mount). */
  const audioState = deriveAudioState({
    hasTrack: !!audioSrc,
    audioErrored: truth.audioErrored,
    videoPlaying: truth.videoPlaying,
    audioBlocked: truth.audioBlocked,
  });
  useEffect(() => {
    onAudioStateRef.current?.(audioState);
  }, [audioState]);

  /* D-T2A-1: keep the companion <audio> synced to the video clock —
     exact snap on play/seeked, playbackRate mirrored, drift-corrected
     only past the threshold on timeupdate (event-driven, no rAF loop).
     UX-2 (D-UX2-4): a play() refusal is classified — NotAllowedError
     arms the blocked state (the gesture-recovery effect below retries
     on the next user gesture); anything else is an honest error. */
  useEffect(() => {
    const video = videoRef.current;
    const audio = audioRef.current;
    setTruth(FRESH_TRUTH);
    if (!video || !audio || !audioSrc) return;
    const snap = () => {
      audio.currentTime = video.currentTime;
    };
    const onPlay = () => {
      snap();
      setTruth((t) => ({ ...t, videoPlaying: true }));
      void audio.play().catch((err: unknown) => {
        const name = (err as DOMException | undefined)?.name;
        if (name === "NotAllowedError") {
          setTruth((t) => (t.audioBlocked ? t : { ...t, audioBlocked: true }));
        } else {
          setTruth((t) => (t.audioErrored ? t : { ...t, audioErrored: true }));
        }
      });
    };
    const onPause = () => {
      audio.pause();
      setTruth((t) => ({ ...t, videoPlaying: false }));
    };
    const onEnded = () => {
      setTruth((t) => ({ ...t, videoPlaying: false }));
    };
    const onAudioError = () => {
      setTruth((t) => (t.audioErrored ? t : { ...t, audioErrored: true }));
    };
    const onTimeUpdate = () => {
      audio.playbackRate = video.playbackRate;
      if (Math.abs(audio.currentTime - video.currentTime) > AUDIO_DRIFT_SNAP_S) {
        snap();
      }
    };
    video.addEventListener("play", onPlay);
    video.addEventListener("pause", onPause);
    video.addEventListener("ended", onEnded);
    video.addEventListener("seeked", snap);
    video.addEventListener("timeupdate", onTimeUpdate);
    audio.addEventListener("error", onAudioError);
    return () => {
      video.removeEventListener("play", onPlay);
      video.removeEventListener("pause", onPause);
      video.removeEventListener("ended", onEnded);
      video.removeEventListener("seeked", snap);
      video.removeEventListener("timeupdate", onTimeUpdate);
      audio.removeEventListener("error", onAudioError);
      audio.pause();
    };
  }, [audioSrc, videoKey]);

  /* UX-2 (D-UX2-4) gesture recovery: while the browser is actively
     refusing the audio (video playing + NotAllowedError), any user
     gesture re-snaps and retries — success clears the blocked state
     (and this effect's cleanup drops the listeners); a further
     refusal keeps them armed for the next gesture. */
  useEffect(() => {
    if (!truth.audioBlocked || !truth.videoPlaying) return;
    const retry = () => {
      const video = videoRef.current;
      const audio = audioRef.current;
      if (!video || !audio) return;
      audio.currentTime = video.currentTime;
      void audio.play().then(
        () => setTruth((t) => ({ ...t, audioBlocked: false })),
        () => undefined,
      );
    };
    document.addEventListener("pointerdown", retry, true);
    document.addEventListener("keydown", retry, true);
    return () => {
      document.removeEventListener("pointerdown", retry, true);
      document.removeEventListener("keydown", retry, true);
    };
  }, [truth.audioBlocked, truth.videoPlaying]);

  return (
    <div
      className="relative mx-auto w-full"
      style={{ aspectRatio, maxHeight }}
    >
      {rendered ? (
        <>
          <video
            ref={videoRef}
            key={videoKey}
            src={src}
            poster={poster}
            controls={nativeControls}
            playsInline
            preload="metadata"
            onTimeUpdate={(e) => onTimeUpdate?.(e.target as HTMLVideoElement)}
            onLoadedMetadata={(e) =>
              onLoadedMetadata?.(e.target as HTMLVideoElement)
            }
            style={objectFit ? { objectFit } : undefined}
            className="absolute inset-0 size-full rounded bg-panel"
          />
          {audioSrc && (
            <audio
              ref={audioRef}
              key={`${videoKey}:audio`}
              src={audioSrc}
              preload="auto"
              data-role="source-audio"
              className="hidden"
              aria-hidden
            />
          )}
        </>
      ) : (
        <div className="absolute inset-0 flex items-center justify-center rounded text-xs text-white/70">
          <span className="flex flex-col items-center gap-2">
            <PlaySquare size={28} aria-hidden />
            {placeholderLabel}
          </span>
        </div>
      )}
      {children}
    </div>
  );
}