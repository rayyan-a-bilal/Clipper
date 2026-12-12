/** studio-redesign S2 — the SHARED player shell.
 *
 * One copy of the "video is the hero" pattern, extracted from the R3
 * clip editor (card studio-redesign S2: the studio workspace and the
 * editor must never grow two copies of the player). Behaviour-identical
 * to the R3 player block: aspect-ratio container, a controlled-free
 * `<video>` (controls/playsInline/preload=metadata) when there is
 * media, an honest placeholder otherwise; overlay children (e.g.
 * CaptionOverlay) stack above via absolute positioning. */
import { useEffect, useRef, type CSSProperties, type ReactNode } from "react";
import { PlaySquare } from "lucide-react";

/** Companion-audio drift tolerance (s): below this the audio keeps its
 * own clock; above it we resnap (D-T2A-1, docs/spec/pipeline.md). */
const AUDIO_DRIFT_SNAP_S = 0.25;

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
  onTimeUpdate,
  onLoadedMetadata,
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
  children?: ReactNode;
}) {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const audioRef = useRef<HTMLAudioElement | null>(null);

  /* D-T2A-1: keep the companion <audio> synced to the video clock —
     exact snap on play/seeked, playbackRate mirrored, drift-corrected
     only past the threshold on timeupdate (event-driven, no rAF loop). */
  useEffect(() => {
    const video = videoRef.current;
    const audio = audioRef.current;
    if (!video || !audio || !audioSrc) return;
    const snap = () => {
      audio.currentTime = video.currentTime;
    };
    const onPlay = () => {
      snap();
      void audio.play().catch(() => undefined);
    };
    const onPause = () => audio.pause();
    const onTimeUpdate = () => {
      audio.playbackRate = video.playbackRate;
      if (Math.abs(audio.currentTime - video.currentTime) > AUDIO_DRIFT_SNAP_S) {
        snap();
      }
    };
    video.addEventListener("play", onPlay);
    video.addEventListener("pause", onPause);
    video.addEventListener("seeked", snap);
    video.addEventListener("timeupdate", onTimeUpdate);
    return () => {
      video.removeEventListener("play", onPlay);
      video.removeEventListener("pause", onPause);
      video.removeEventListener("seeked", snap);
      video.removeEventListener("timeupdate", onTimeUpdate);
      audio.pause();
    };
  }, [audioSrc, videoKey]);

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
            controls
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