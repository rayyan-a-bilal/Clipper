/** CF-5 (clip-flow simplify, 2026-12-18, D-CF-5-2): the trim track
 * FOLDED into the studio — extracted VERBATIM from the retired
 * ``ClipEditorPage`` (lane R3, restyled in UX-4 D-UX4-3) so the M15
 * gesture law survives the page's death:
 *
 *  - pointer-drag handles + arrow-key nudge (shift = 5 s);
 *  - the moving handle clamps to the WINDOW bounds and never crosses
 *    its partner (CF-1 D-CF-1-4: the duration fence is DEAD — a trim
 *    may be ANY length; the surviving validity law is start < end);
 *  - shot markers are ORIENTATION ONLY (the pipeline renders hard
 *    cuts — there are no transitions to pick);
 *  - saving queues nothing — the re-render bakes the new cut.
 *
 * The host (ReframeStage) supplies the playhead: the studio player is
 * SOURCE-only (D-UX3-5), so the playhead IS source seconds — the old
 * editor's rendered-time remap died with the page it depended on.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { RotateCcw } from "lucide-react";

import type { UiEditorEnvelope } from "../lib/api";
import { fmtTime } from "../lib/util";
import { GlassCard } from "./bits";
import { GlassButton } from "./GlassButton";

export function TrimTrack({
  data,
  busy,
  playhead,
  onSave,
}: {
  data: UiEditorEnvelope;
  busy: string | null;
  /** current playback position in SOURCE seconds (null: no video). */
  playhead: number | null;
  onSave: (start: number, end: number) => Promise<boolean>;
}) {
  const { start: wStart, end: wEnd } = data.window;
  const span = Math.max(wEnd - wStart, 0.001);
  const [lo, setLo] = useState(data.clip.effective_cut?.[0] ?? wStart);
  const [hi, setHi] = useState(data.clip.effective_cut?.[1] ?? wEnd);
  const trackRef = useRef<HTMLDivElement | null>(null);
  const dragging = useRef<"lo" | "hi" | null>(null);

  const pct = useCallback(
    (sec: number) => ((sec - wStart) / span) * 100,
    [wStart, span],
  );
  const secAt = useCallback(
    (clientX: number) => {
      const rect = trackRef.current?.getBoundingClientRect();
      if (!rect || rect.width === 0) return wStart;
      const f = (clientX - rect.left) / rect.width;
      return wStart + Math.min(1, Math.max(0, f)) * span;
    },
    [wStart, span],
  );

  /* CF-1 (D-CF-1-4, 2026-12-18): the duration fence is DEAD — a trim may
     be ANY length. The moving handle stops at the WINDOW bounds and
     never crosses its partner instead of fighting the drag. */
  const clamp = (v: number, lower: number, upper: number) =>
    Math.min(Math.max(v, Math.min(lower, upper)), Math.max(lower, upper));
  const clampMove = useCallback(
    (which: "lo" | "hi", sec: number): number => {
      const s = Math.round(sec * 10) / 10;
      if (which === "lo") return clamp(s, wStart, hi);
      return clamp(s, lo, wEnd);
    },
    [wStart, wEnd, hi, lo],
  );

  useEffect(() => {
    function move(e: PointerEvent) {
      if (!dragging.current) return;
      const s = secAt(e.clientX);
      if (dragging.current === "lo") setLo(clampMove("lo", s));
      else setHi(clampMove("hi", s));
    }
    function up() {
      dragging.current = null;
    }
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
    return () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
    };
  }, [secAt, clampMove]);

  const dur = hi - lo;
  const valid = dur > 1e-9; // the surviving law: start < end, any length
  const dirty =
    Math.abs(lo - (data.clip.effective_cut?.[0] ?? wStart)) > 0.05 ||
    Math.abs(hi - (data.clip.effective_cut?.[1] ?? wEnd)) > 0.05;

  function nudge(which: "lo" | "hi", delta: number) {
    if (which === "lo") setLo(clampMove("lo", lo + delta));
    else setHi(clampMove("hi", hi + delta));
  }

  const markerBands = useMemo(
    () =>
      data.markers.map((m, i) => ({
        key: i,
        left: pct(Math.max(m.start, wStart)),
        width:
          pct(Math.min(m.end, wEnd)) - pct(Math.max(m.start, wStart)),
      })),
    [data.markers, pct, wStart, wEnd],
  );

  return (
    <GlassCard aria-label="trim" className="min-w-0 p-3">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-ink-soft">
          trim
        </h2>
        <span className="font-mono text-[0.6875rem] tabular-nums text-ink-soft">
          {fmtTime(lo)} – {fmtTime(hi)} · {fmtTime(dur)}
          {!valid && (
            <span className="ml-2 font-sans text-err">
              the handles overlap — move one apart
            </span>
          )}
        </span>
      </div>

      <div
        ref={trackRef}
        data-role="trim-track"
        className="relative h-12 w-full touch-none select-none rounded border border-line bg-paper"
        role="group"
        aria-label="trim track — drag the handles"
      >
        {/* selected region */}
        <div
          className="absolute inset-y-0 rounded-sm border-x-2 border-accent-deep/60 bg-accent/10"
          style={{
            left: `${pct(lo)}%`,
            width: `${Math.max(pct(hi) - pct(lo), 0)}%`,
          }}
        />
        {/* playhead */}
        {playhead !== null &&
          playhead >= wStart &&
          playhead <= wEnd && (
            <div
              aria-hidden
              className="pointer-events-none absolute inset-y-0 w-0.5 bg-accent-deep"
              style={{ left: `${pct(playhead)}%` }}
            />
          )}
        {/* shot markers (orientation only) */}
        {markerBands.map((m) => (
          <div
            key={m.key}
            title="detected shot boundary"
            className="absolute inset-y-0 w-px bg-ink-soft/40"
            style={{ left: `${m.left}%`, width: `${Math.max(m.width, 0.15)}%` }}
          />
        ))}
        {/* handles */}
        {(["lo", "hi"] as const).map((which) => {
          const v = which === "lo" ? lo : hi;
          return (
            <button
              key={which}
              type="button"
              aria-label={
                which === "lo"
                  ? `trim start (${fmtTime(v)}) — arrow keys nudge`
                  : `trim end (${fmtTime(v)}) — arrow keys nudge`
              }
              onPointerDown={(e) => {
                e.preventDefault();
                dragging.current = which;
              }}
              onKeyDown={(e) => {
                const step = e.shiftKey ? 5 : 1;
                if (e.key === "ArrowLeft") {
                  e.preventDefault();
                  nudge(which, -step);
                } else if (e.key === "ArrowRight") {
                  e.preventDefault();
                  nudge(which, step);
                }
              }}
              className="absolute top-1/2 h-9 w-3.5 -translate-x-1/2 -translate-y-1/2 cursor-ew-resize rounded-sm border border-accent-deep bg-card focus-visible:outline focus-visible:outline-2 focus-visible:outline-accent-deep"
              style={{ left: `${pct(v)}%` }}
            />
          );
        })}
      </div>

      <div className="mt-1 flex justify-between font-mono text-[0.625rem] tabular-nums text-ink-soft">
        <span>{fmtTime(wStart)}</span>
        <span>{fmtTime(wEnd)}</span>
      </div>

      <div className="mt-2 flex flex-wrap items-center gap-2">
        <GlassButton
          type="button"
          disabled={busy !== null || !valid || !dirty}
          title={
            !valid
              ? "the trim has no length — move a handle apart"
              : "save the manual cut (re-render to apply)"
          }
          onClick={() => void onSave(lo, hi)}
        >
          save trim
        </GlassButton>
        {dirty && valid && (
          <GlassButton
            type="button"
            onClick={() => {
              setLo(data.clip.effective_cut?.[0] ?? wStart);
              setHi(data.clip.effective_cut?.[1] ?? wEnd);
            }}
            icon={<RotateCcw size={13} aria-hidden />}
          >
            reset
          </GlassButton>
        )}
        <span className="text-[0.6875rem] text-ink-soft">
          saving queues nothing — re-render to bake the new cut
        </span>
      </div>
    </GlassCard>
  );
}