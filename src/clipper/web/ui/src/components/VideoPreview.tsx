/** studio-redesign S2 — the SHARED player shell.
 *
 * One copy of the "video is the hero" pattern, extracted from the R3
 * clip editor (card studio-redesign S2: the studio workspace and the
 * editor must never grow two copies of the player). Behaviour-identical
 * to the R3 player block: aspect-ratio container, a controlled-free
 * `<video>` (controls/playsInline/preload=metadata) when there is
 * media, an honest placeholder otherwise; overlay children (e.g.
 * CaptionOverlay) stack above via absolute positioning. */
import type { ReactNode } from "react";
import { PlaySquare } from "lucide-react";

export function VideoPreview({
  videoKey,
  src,
  poster,
  aspectRatio,
  maxHeight = "62vh",
  rendered,
  placeholderLabel,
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
  children?: ReactNode;
}) {
  return (
    <div
      className="relative mx-auto w-full"
      style={{ aspectRatio, maxHeight }}
    >
      {rendered ? (
        <video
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
          className="absolute inset-0 size-full rounded bg-panel"
        />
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