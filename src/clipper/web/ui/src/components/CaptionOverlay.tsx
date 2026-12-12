/** R3: the burned-caption overlay — renders the PARSED captions.ass (the
 * exact document the render burned in) live-synced to the video's
 * currentTime. No client-side ASS parsing, no duplicated grouping logic:
 * the server's `ass_to_events` output is the whole contract.
 *
 * Karaoke semantics (libass `\kf`): a word renders in the style's
 * SECONDARY colour until its highlight arrives, PRIMARY from then on.
 * The overlay is purely a preview aid — the truth is the burned render. */
import { useEffect, useRef, useState } from "react";

import type { UiEditorCaptions } from "../lib/api";

export interface CaptionPreview {
  /** In-player font-picker overrides (instant, not yet committed). */
  font?: string;
  size?: number;
  marginV?: number;
  /** true = the picker edits are preview-only; false = committed state. */
  previewing?: boolean;
}

interface Props {
  captions: UiEditorCaptions;
  /** Rendered-clip time → plan-relative seconds offset (eff_cut start
   * minus window start; 0 for the no-trim case). */
  timeOffset?: number;
  preview?: CaptionPreview;
  className?: string;
}

interface ActiveWord {
  text: string;
  sung: boolean;
}

export function CaptionOverlay({
  captions,
  timeOffset = 0,
  preview,
  className,
}: Props) {
  const boxRef = useRef<HTMLDivElement | null>(null);
  const [t, setT] = useState(0);
  const [boxH, setBoxH] = useState(0);

  /* rAF sync while the box is mounted — cheap (one state write/frame,
     only while playing: bail when currentTime hasn't moved). The
     <video> is a SIBLING inside the VideoPreview host box (overlay
     children mount after it) — query from the host, not from this
     container (the S5b clock-fix discovery; the TrackingBoundary
     discipline — an own-subtree query never resolves and the clock
     never moves). */
  useEffect(() => {
    let raf = 0;
    let last = -1;
    const tick = () => {
      const el = boxRef.current?.parentElement?.querySelector("video");
      if (el && el.currentTime !== last) {
        last = el.currentTime;
        setT(el.currentTime + timeOffset);
      }
      raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [timeOffset]);

  /* measure for PlayRes → px scaling */
  useEffect(() => {
    const el = boxRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => setBoxH(el.clientHeight));
    ro.observe(el);
    setBoxH(el.clientHeight);
    return () => ro.disconnect();
  }, []);

  const [, ph] = captions.play_res[0] && captions.play_res[1]
    ? captions.play_res
    : [1080, 1920];
  const scale = boxH > 0 ? boxH / ph : 0;

  const styleName = (e: { style: string }) => e.style;
  const active = captions.events.filter((e) => t >= e.start && t < e.end);

  return (
    <div
      ref={boxRef}
      className={`pointer-events-none absolute inset-0 overflow-hidden ${className ?? ""}`}
      aria-hidden
    >
      {active.map((ev, i) => {
        const st = captions.styles[styleName(ev)] ?? {
          font: "sans-serif",
          size: 64,
          alignment: 2,
          margin_v: 100,
          primary: "#FFFFFF",
          secondary: "#FFFF00",
        };
        const font = preview?.font || st.font;
        const sizePx = (preview?.size ?? st.size) * scale;
        const marginPx = (preview?.marginV ?? st.margin_v) * scale;
        const top = st.alignment === 8; // 8 = top-center, 2 = bottom-center
        const lines: ActiveWord[][] = ev.lines.map((line) =>
          line.map((w) => ({ text: w.text, sung: t >= w.start })),
        );
        return (
          <div
            key={`${ev.style}:${ev.start}:${i}`}
            className="absolute inset-x-0 flex flex-col items-center"
            style={{
              [top ? "top" : "bottom"]: marginPx,
              fontSize: sizePx,
              lineHeight: 1.15,
              fontFamily: `"${font}", sans-serif`,
              fontWeight: 800,
            }}
          >
            {lines.map((line, li) => (
              <span
                key={li}
                className="whitespace-nowrap text-center"
                style={{
                  color: st.primary,
                  WebkitTextStroke: `${Math.max(1, sizePx * 0.045)}px #000`,
                  paintOrder: "stroke fill",
                }}
              >
                {line.map((w, wi) => (
                  <span
                    key={wi}
                    style={{ color: w.sung ? st.primary : st.secondary }}
                  >
                    {w.text}
                    {wi < line.length - 1 ? " " : ""}
                  </span>
                ))}
              </span>
            ))}
          </div>
        );
      })}
      {preview?.previewing && (
        <div className="absolute right-1 top-1 rounded bg-black/60 px-1.5 py-0.5 text-[0.625rem] font-medium text-white">
          preview — not committed
        </div>
      )}
    </div>
  );
}