/** ui-retirement T3 — the ambient video layer behind the studio glass.
 *
 * Decision D-T3-1 (docs/spec/liquid-glass.md, DATED 2026-12-12): the
 * measured perf gate passed the NO-CSS-BLUR recipe — a full-screen CSS
 * blur over the animating video FAILED (14 fps median 66.7 ms @1920×1080
 * software rasterizer) and is fenced out by a test. The video carries no
 * blur of its own; the glass panels' backdrop-filter does the blurring
 * where the video shows through chrome. The proxy is already low-res
 * (M1 proxy), so upscaling to cover is intrinsically soft.
 *
 * Motion policy: plays ONLY while the page is visible AND
 * prefers-reduced-motion is not set; otherwise it rests on its first
 * frame — the honest static-poster mode. Background tabs never keep
 * decoding. Muted always (the workspace player owns the audio track).
 *
 * Same proxy URL as the workspace player — the browser dedupes the
 * media resource, so the ambient layer adds no second download.
 *
 * Layer order: this sits at -z-20, BELOW the S1 env washes (-z-10), so
 * the washes tint it; the dim overlay is ONE solid token-tinted layer
 * (no gradient syntax — the D1 whitelist stays sheen-only).
 */
import { useEffect, useRef, useState } from "react";

export function StudioAmbient({ src }: { src: string }) {
  const videoRef = useRef<HTMLVideoElement>(null);
  const [motionOK, setMotionOK] = useState(
    () => !window.matchMedia("(prefers-reduced-motion: reduce)").matches,
  );

  useEffect(() => {
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const onChange = () => setMotionOK(!mq.matches);
    mq.addEventListener("change", onChange);
    return () => mq.removeEventListener("change", onChange);
  }, []);

  /* play/pause is driven by ONE policy function read from both signals —
     no rAF loop, event-driven only (the VideoPreview audio discipline). */
  useEffect(() => {
    const apply = () => {
      const v = videoRef.current;
      if (!v) return;
      const shouldPlay = motionOK && document.visibilityState === "visible";
      if (shouldPlay) {
        void v.play().catch(() => {});
      } else {
        v.pause();
      }
    };
    apply();
    document.addEventListener("visibilitychange", apply);
    return () => document.removeEventListener("visibilitychange", apply);
  }, [motionOK]);

  return (
    <div
      data-role="studio-ambient"
      aria-hidden
      className="pointer-events-none fixed inset-0 -z-20 overflow-hidden"
    >
      <video
        ref={videoRef}
        src={src}
        muted
        loop
        playsInline
        preload="auto"
        tabIndex={-1}
        className="absolute inset-0 size-full scale-[1.03] object-cover"
      />
      {/* ONE solid dim layer (token-tinted, theme-aware) keeps text on the
          glass panels honest against busy video frames. */}
      <div className="absolute inset-0 bg-env/60" />
    </div>
  );
}
