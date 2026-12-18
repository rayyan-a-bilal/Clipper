/** manual-crop G5 — the studio's human crop-window editor.
 *
 * The ReframeStage section that turns the G1–G4 manual-crop channel
 * into a control (card manual-crop-2026-12-13.md §G5, verdicts
 * D-G5-1…5): an honest AUTO/MANUAL badge, an on-demand editor over the
 * proxy at NATIVE aspect — drag the window (pointer capture) or nudge
 * it with arrow keys, resize its TIME extent on the segment strip
 * (spatial w/h stays format-derived per D-MC-1, verdict 2) — and an
 * explicit APPLY that commits through the G4 mirror (two-phase: drafts
 * are LOCAL until then, never per-drag commits) or RESET TO AI (clear).
 *
 * Honesty rules:
 *  - the window rect is CSS geometry over the already-loaded proxy —
 *    zero inference, zero new endpoints (the editor envelope's additive
 *    `manual_crop` field, D-G5-1);
 *  - the cell size mirrors the server's `layouts._track_window` fit
 *    rule (verdict 3 parity note); the center clamp mirrors the merge's
 *    origin clamp (center ∈ [w/2, 1−w/2], degenerate axis pinned 0.5);
 *  - an envelope with MORE THAN ONE saved window (API-only state) is
 *    BLOCKED with a note — committing one window would silently delete
 *    the others (verdict 4: no silent loss);
 *  - zero-is-valid: no proxy → honest note; stale server (no
 *    `manual_crop` field) → the AUTO state, never a blank.
 *
 * CF-4 (clip-flow simplify, 2026-12-18, D-CF-4-3/5): the ONE-player
 * law — this panel mounts NO player of its own. The window/scrim
 * overlay PORTALS into the workspace player's `player-editor-host`
 * (the shell reports the host element + the player's intrinsic dims);
 * the cell math and the two-phase draft logic are unchanged.
 */
import { Crop, Eraser, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

import type { UiEditorEnvelope } from "../lib/api";
import { ApiError, postJson } from "../lib/api";
import {
  CENTER_STEP,
  CENTER_STEP_FAST,
  MIN_SPAN_S,
  TIME_STEP_FAST_S,
  TIME_STEP_S,
  clampCenter,
  clipDuration,
  cropCellFractions,
  r2,
  r4,
  ratioParts,
} from "../lib/manualcrop";
import { useNotify } from "../lib/notify";
import { fmtTime } from "../lib/util";
import { QuietBadge } from "./bits";
import { GlassButton } from "./GlassButton";

interface Draft {
  cx: number;
  cy: number;
  start: number;
  end: number;
}

export function ManualCropPanel({
  env,
  aspects,
  hasProxy,
  proxyUrl,
  vTime,
  stageBusy,
  editorHost = null,
  videoDims = null,
  onCommitted,
}: {
  /** The selected clip's EDITOR envelope (additive `manual_crop`,
   * D-G5-1 — undefined on a stale server reads as AUTO). */
  env: UiEditorEnvelope;
  /** The shared ASPECTS list (ReframeStage) — ratio vocabulary. */
  aspects: Array<{ id: string; label: string; ratio: string }>;
  hasProxy: boolean;
  proxyUrl: string | null;
  /** Source playhead — seeds the draft from the AI position under it. */
  vTime: number;
  /** A stage action (format/relayout/burn) is in flight. */
  stageBusy: boolean;
  /** CF-4 (D-CF-4-3): the workspace player's editor-overlay host — the
   * window/scrim overlay portals into it. Null = no player mounted;
   * the open editor answers with the honest note. */
  editorHost: HTMLDivElement | null;
  /** CF-4 (D-CF-4-5): the workspace player's intrinsic dims (the
   * shell's metadata report of the ONE player) — the cell math's
   * source. Null until the metadata lands. */
  videoDims: { w: number; h: number } | null;
  /** Parent's envelope reload after a commit (badge flips from the
   * RELOADED state — never from the response text alone). */
  onCommitted: () => void;
}) {
  const { toast, note } = useNotify();
  const clipId = env.clip.clip_id;
  const saved = env.clip.manual_crop ?? null;
  const savedWindows = saved?.windows ?? [];
  const isManual = saved?.manual ?? false;
  /* verdict 4: >1 saved windows (API-only state) — the single-window
     editor would silently delete the rest, so APPLY is blocked. */
  const blocked = savedWindows.length > 1;

  const dur = clipDuration(env);
  const format = env.clip.format ?? aspects[0].id;
  const aspect = aspects.find((a) => a.id === format) ?? aspects[0];
  const [aw, ah] = ratioParts(aspect.ratio);

  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  /* two-phase honesty: a freshly seeded draft is NOT dirty — only a
     real user interaction (drag/nudge/edge move) makes it one, so the
     editor opens with APPLY honestly disabled ("no changes yet"). */
  const [touched, setTouched] = useState(false);
  const [draft, setDraft] = useState<Draft | null>(null);
  const dragRef = useRef<{
    x: number;
    y: number;
    cx: number;
    cy: number;
    rectW: number;
    rectH: number;
  } | null>(null);
  const segDragRef = useRef<"start" | "end" | null>(null);
  const segRef = useRef<HTMLDivElement | null>(null);

  /* Seed the draft (verdict 5): the saved window when manual; else the
     clip's CURRENT AI position — the latest tracking-overlay box at or
     before the stage playhead (hold-step), else dead center. Whole-clip
     time extent by default (verdict 2's v1 scope). */
  useEffect(() => {
    const rel = vTime - env.clip.start;
    let cx = 0.5;
    let cy = 0.5;
    const ov = env.tracking_overlay;
    if (isManual && savedWindows.length === 1) {
      const w = savedWindows[0];
      cx = w.center_x;
      cy = w.center_y;
      setDraft({
        cx,
        cy,
        start: Math.max(0, Math.min(w.start_s, dur)),
        end: Math.max(0, Math.min(w.end_s, dur)),
      });
      return;
    }
    if (ov !== null && ov !== undefined && ov.tracks.length > 0) {
      for (const tr of ov.tracks) {
        let active = null;
        for (const b of tr.boxes) {
          if (b.t > rel) break;
          active = b;
        }
        if (active !== null) {
          cx = active.x + active.w / 2;
          cy = active.y + active.h / 2;
          break;
        }
      }
    }
    setDraft({ cx, cy, start: 0, end: dur });
    setTouched(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [clipId, env, isManual]);

  /* Re-clamp when the cell changes (format pill) or the workspace
     player's real dims arrive — the draft must never hold an
     out-of-bounds center. */
  useEffect(() => {
    setDraft((d) => {
      if (d === null || videoDims === null) return d;
      const cell = cropCellFractions(videoDims.w, videoDims.h, aw, ah);
      const c = clampCenter(d.cx, d.cy, cell.w, cell.h);
      return {
        ...d,
        cx: c.cx,
        cy: c.cy,
        start: Math.min(d.start, Math.max(0, dur - MIN_SPAN_S)),
        end: Math.min(Math.max(d.end, d.start + MIN_SPAN_S), dur),
      };
    });
  }, [aw, ah, videoDims, dur]);

  /* Close + reseed on clip switch (the draft belongs to one clip).
     The dims PERSIST — every clip rides the same source proxy. */
  useEffect(() => {
    setOpen(isManual);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [clipId]);

  const cell =
    videoDims !== null
      ? cropCellFractions(videoDims.w, videoDims.h, aw, ah)
      : null;

  /* dirty vs the SAVED state (AUTO: any INTERACTED draft is a
     change — the seed itself is not). */
  const dirty =
    draft !== null &&
    touched &&
    (!isManual ||
      savedWindows.length !== 1 ||
      r4(draft.cx) !== r4(savedWindows[0].center_x) ||
      r4(draft.cy) !== r4(savedWindows[0].center_y) ||
      r2(draft.start) !== r2(savedWindows[0].start_s) ||
      r2(Math.min(draft.end, dur)) !== r2(savedWindows[0].end_s));

  const disabled = busy || stageBusy || blocked || videoDims === null || !dirty;

  function setCenter(cx: number, cy: number) {
    if (draft === null || cell === null) return;
    const c = clampCenter(cx, cy, cell.w, cell.h);
    setTouched(true);
    setDraft({ ...draft, cx: c.cx, cy: c.cy });
  }

  function setTime(which: "start" | "end", v: number) {
    if (draft === null) return;
    setTouched(true);
    const clamped = Math.min(Math.max(v, 0), dur);
    setDraft((d) => {
      if (d === null) return d;
      if (which === "start") {
        return { ...d, start: Math.min(clamped, d.end - MIN_SPAN_S) };
      }
      return { ...d, end: Math.max(clamped, d.start + MIN_SPAN_S) };
    });
  }

  async function apply() {
    if (draft === null || cell === null || disabled) return;
    setBusy(true);
    try {
      const r = await postJson<{ message: string }>(
        `/api/ui/clips/${encodeURIComponent(clipId)}/manual-crop`,
        {
          windows: [
            {
              start_s: r2(draft.start),
              end_s: r2(Math.min(draft.end, dur)),
              center_x: r4(draft.cx),
              center_y: r4(draft.cy),
            },
          ],
        },
      );
      toast(r.message || "manual crop saved", "ok");
      onCommitted();
    } catch (e) {
      const text = e instanceof ApiError ? e.message : String(e);
      toast(text, "err");
      note(text, "err");
    } finally {
      setBusy(false);
    }
  }

  async function resetToAi() {
    setBusy(true);
    try {
      const r = await postJson<{ message: string }>(
        `/api/ui/clips/${encodeURIComponent(clipId)}/manual-crop`,
        { clear: true },
      );
      toast(r.message || "manual crop cleared — back to the AI crop", "ok");
      onCommitted();
    } catch (e) {
      const text = e instanceof ApiError ? e.message : String(e);
      toast(text, "err");
      note(text, "err");
    } finally {
      setBusy(false);
    }
  }

  /* -- pointer drag (window) ----------------------------------------- */
  function onWindowPointerDown(e: React.PointerEvent<HTMLDivElement>) {
    if (draft === null || cell === null) return;
    const rect = e.currentTarget.parentElement?.getBoundingClientRect();
    if (!rect || rect.width === 0) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    dragRef.current = {
      x: e.clientX,
      y: e.clientY,
      cx: draft.cx,
      cy: draft.cy,
      rectW: rect.width,
      rectH: rect.height,
    };
  }
  function onWindowPointerMove(e: React.PointerEvent<HTMLDivElement>) {
    const d = dragRef.current;
    if (d === null) return;
    setCenter(
      d.cx + (e.clientX - d.x) / d.rectW,
      d.cy + (e.clientY - d.y) / d.rectH,
    );
  }
  function onWindowPointerUp(e: React.PointerEvent<HTMLDivElement>) {
    dragRef.current = null;
    e.currentTarget.releasePointerCapture(e.pointerId);
  }

  function onWindowKeyDown(e: React.KeyboardEvent<HTMLDivElement>) {
    if (draft === null) return;
    const step = e.shiftKey ? CENTER_STEP_FAST : CENTER_STEP;
    let dx = 0;
    let dy = 0;
    if (e.key === "ArrowLeft") dx = -step;
    else if (e.key === "ArrowRight") dx = step;
    else if (e.key === "ArrowUp") dy = -step;
    else if (e.key === "ArrowDown") dy = step;
    else return;
    e.preventDefault();
    setCenter(draft.cx + dx, draft.cy + dy);
  }

  /* -- pointer drag (segment handles) --------------------------------- */
  function segFraction(e: React.PointerEvent): number {
    const rect = segRef.current?.getBoundingClientRect();
    if (!rect || rect.width === 0 || dur <= 0) return 0;
    return Math.min(Math.max((e.clientX - rect.left) / rect.width, 0), 1) * dur;
  }
  function onSegPointerDown(which: "start" | "end") {
    return (e: React.PointerEvent<HTMLDivElement>) => {
      segDragRef.current = which;
      e.currentTarget.setPointerCapture(e.pointerId);
      setTime(which, segFraction(e));
    };
  }
  function onSegPointerMove(e: React.PointerEvent<HTMLDivElement>) {
    if (segDragRef.current === null) return;
    setTime(segDragRef.current, segFraction(e));
  }
  function onSegPointerUp(e: React.PointerEvent<HTMLDivElement>) {
    segDragRef.current = null;
    e.currentTarget.releasePointerCapture(e.pointerId);
  }
  function onSegKeyDown(which: "start" | "end") {
    return (e: React.KeyboardEvent<HTMLDivElement>) => {
      if (draft === null) return;
      const step = e.shiftKey ? TIME_STEP_FAST_S : TIME_STEP_S;
      let dv = 0;
      if (e.key === "ArrowLeft") dv = -step;
      else if (e.key === "ArrowRight") dv = step;
      else return;
      e.preventDefault();
      setTime(which, (which === "start" ? draft.start : draft.end) + dv);
    };
  }

  const endEff = draft !== null ? Math.min(draft.end, dur) : 0;
  const gapNote =
    draft !== null && (draft.start > 0.05 || endEff < dur - 0.05);

  return (
    <section
      data-role="manual-crop-panel"
      aria-label="manual crop"
      className="min-w-0 rounded-r1 border border-line bg-paper p-3"
    >
      <div className="flex min-w-0 flex-wrap items-center justify-between gap-2">
        <p className="text-[0.6875rem] font-semibold uppercase tracking-wide text-ink-soft">
          manual crop
        </p>
        <span data-role="manual-crop-badge">
          <QuietBadge
            text={
              isManual
                ? `manual · ${savedWindows.length} window(s)`
                : "auto — ai crop"
            }
            title={
              isManual
                ? "a human crop window overrides the AI crop where set — the re-render applies it"
                : "the AI face-tracking crop stands — no human window saved"
            }
          />
        </span>
      </div>

      {!open ? (
        <div className="mt-2 flex min-w-0 flex-wrap items-center gap-2">
          <p className="min-w-0 flex-1 text-xs leading-relaxed text-ink-soft">
            Drag a crop window over the source when tracking drifts — the
            window wins where you set it, the AI crop fills the gaps.
          </p>
          <GlassButton
            type="button"
            data-role="manual-crop-open"
            disabled={busy || stageBusy || !hasProxy || proxyUrl === null}
            onClick={() => {
              setOpen(true);
              /* CF-4 (D-CF-4-3): the window rides the workspace player —
                 opening the editor brings the player into view. */
              editorHost?.scrollIntoView({ behavior: "smooth", block: "nearest" });
            }}
            title={
              hasProxy && proxyUrl !== null
                ? "open the manual crop editor — the window rides the workspace player"
                : "the job has no preview proxy — the player cannot mount"
            }
            icon={<Crop size={13} aria-hidden />}
          >
            adjust crop manually
          </GlassButton>
        </div>
      ) : (
        <div className="mt-2 flex min-w-0 flex-col gap-2">
          {blocked ? (
            <p className="rounded-r1 border border-warn/40 bg-card p-2 text-xs text-ink-soft">
              This clip has {savedWindows.length} manual crop windows saved
              (set outside the studio). The v1 editor edits ONE window at a
              time — applying here would replace all of them, so it is
              blocked. Reset to AI clears every window; the per-segment
              editor is a follow-up.
            </p>
          ) : editorHost !== null ? (
            <>
              {/* CF-4 (D-CF-4-3): the window/scrim overlay PORTALS into
                  the workspace player's editor host — the ONE player
                  carries the draft geometry (the panel's video fills the
                  host box, so the content fractions map 1:1). */}
              {videoDims !== null &&
                videoDims.w > 0 &&
                cell !== null &&
                draft !== null &&
                createPortal(
                  <div className="pointer-events-none absolute inset-0">
                    {/* dimmed surroundings — the window is the lit
                        part (four scrims — flat veils, sanctioned
                        vocabulary only) */}
                    <div
                      aria-hidden
                      className="absolute inset-x-0 top-0"
                      style={{
                        height: `${(draft.cy - cell.h / 2) * 100}%`,
                        background: "rgba(9, 9, 11, 0.62)",
                      }}
                    />
                    <div
                      aria-hidden
                      className="absolute inset-x-0 bottom-0"
                      style={{
                        height: `${(1 - draft.cy - cell.h / 2) * 100}%`,
                        background: "rgba(9, 9, 11, 0.62)",
                      }}
                    />
                    <div
                      aria-hidden
                      className="absolute bottom-0 left-0"
                      style={{
                        top: `${(draft.cy - cell.h / 2) * 100}%`,
                        width: `${(draft.cx - cell.w / 2) * 100}%`,
                        height: `${cell.h * 100}%`,
                        background: "rgba(9, 9, 11, 0.62)",
                      }}
                    />
                    <div
                      aria-hidden
                      className="absolute right-0 bottom-0"
                      style={{
                        top: `${(draft.cy - cell.h / 2) * 100}%`,
                        left: `${(draft.cx + cell.w / 2) * 100}%`,
                        height: `${cell.h * 100}%`,
                        background: "rgba(9, 9, 11, 0.62)",
                      }}
                    />
                    {/* the window itself — drag it, or focus + arrows */}
                    <div
                      data-role="manual-crop-window"
                      role="group"
                      tabIndex={0}
                      aria-label={
                        `crop window at ${draft.cx.toFixed(2)}, ` +
                        `${draft.cy.toFixed(2)} — arrow keys move it, ` +
                        `shift for bigger steps`
                      }
                      onPointerDown={onWindowPointerDown}
                      onPointerMove={onWindowPointerMove}
                      onPointerUp={onWindowPointerUp}
                      onPointerCancel={onWindowPointerUp}
                      onKeyDown={onWindowKeyDown}
                      className="pointer-events-auto absolute cursor-grab touch-none rounded-sm border-2 border-accent active:cursor-grabbing"
                      style={{
                        left: `${(draft.cx - cell.w / 2) * 100}%`,
                        top: `${(draft.cy - cell.h / 2) * 100}%`,
                        width: `${cell.w * 100}%`,
                        height: `${cell.h * 100}%`,
                      }}
                    />
                  </div>,
                  editorHost,
                )}
              <p className="text-[0.6875rem] text-ink-soft">
                drag the window on the player above (or focus it and use
                the arrow keys) — CSS geometry only; the committed render
                follows the re-render
              </p>

              {/* the time-extent strip (verdict 2: resize = time extent,
                  the spatial size stays format-derived) */}
              <div>
                <p className="mb-1 text-[0.6875rem] uppercase tracking-wide text-ink-soft">
                  window over the clip — drag the edges
                </p>
                <div
                  ref={segRef}
                  data-role="manual-crop-seg"
                  className="relative h-8 min-w-0 rounded-r1 border border-line bg-card"
                >
                  {draft !== null && dur > 0 && (
                    <>
                      <div
                        aria-hidden
                        className="absolute inset-y-0 rounded-sm border border-accent/60 bg-accent/15"
                        style={{
                          left: `${(draft.start / dur) * 100}%`,
                          width: `${((endEff - draft.start) / dur) * 100}%`,
                        }}
                      />
                      <div
                        data-role="manual-crop-start"
                        role="slider"
                        tabIndex={0}
                        aria-label="window start (seconds)"
                        aria-valuemin={0}
                        aria-valuemax={Math.round(dur * 10) / 10}
                        aria-valuenow={r2(draft.start)}
                        onPointerDown={onSegPointerDown("start")}
                        onPointerMove={onSegPointerMove}
                        onPointerUp={onSegPointerUp}
                        onPointerCancel={onSegPointerUp}
                        onKeyDown={onSegKeyDown("start")}
                        className="absolute inset-y-0 w-3 -translate-x-1/2 cursor-ew-resize touch-none rounded-sm border border-accent bg-accent/40"
                        style={{ left: `${(draft.start / dur) * 100}%` }}
                      />
                      <div
                        data-role="manual-crop-end"
                        role="slider"
                        tabIndex={0}
                        aria-label="window end (seconds)"
                        aria-valuemin={0}
                        aria-valuemax={Math.round(dur * 10) / 10}
                        aria-valuenow={r2(endEff)}
                        onPointerDown={onSegPointerDown("end")}
                        onPointerMove={onSegPointerMove}
                        onPointerUp={onSegPointerUp}
                        onPointerCancel={onSegPointerUp}
                        onKeyDown={onSegKeyDown("end")}
                        className="absolute inset-y-0 w-3 -translate-x-1/2 cursor-ew-resize touch-none rounded-sm border border-accent bg-accent/40"
                        style={{ left: `${(endEff / dur) * 100}%` }}
                      />
                    </>
                  )}
                </div>
                <p className="mt-1 text-[0.6875rem] text-ink-soft">
                  {draft !== null && (
                    <>
                      window {fmtTime(draft.start)}–{fmtTime(endEff)} of{" "}
                      {fmtTime(dur)} · center {draft.cx.toFixed(2)},{" "}
                      {draft.cy.toFixed(2)}
                      {gapNote && " — the AI crop applies outside the window"}
                    </>
                  )}
                </p>
              </div>
            </>
          ) : (
            <p className="text-xs text-ink-soft">
              the workspace player is not mounted — the drag overlay needs
              it (the player mounts with the job&apos;s preview proxy)
            </p>
          )}

          {/* the explicit commit (two-phase: drafts stay local until
              here — the standing render-cost rule) + the reset path */}
          <div className="flex min-w-0 flex-wrap items-center gap-2">
            <GlassButton
              type="button"
              data-role="manual-crop-apply"
              disabled={disabled}
              title={
                blocked
                  ? "blocked — this clip has multiple saved windows"
                  : dirty
                    ? "save the window and queue the re-render"
                    : "no changes yet — drag the window or move the edges first"
              }
              onClick={() => void apply()}
            >
              apply manual crop
            </GlassButton>
            <GlassButton
              type="button"
              data-role="manual-crop-reset"
              disabled={busy || stageBusy || !isManual}
              title="clear the saved window — back to the AI crop (queues the re-render)"
              onClick={() => void resetToAi()}
              icon={<Eraser size={13} aria-hidden />}
            >
              reset to AI
            </GlassButton>
            <GlassButton
              type="button"
              data-role="manual-crop-close"
              disabled={busy}
              onClick={() => {
                setOpen(false);
                setDraft(null);
                setTouched(false);
              }}
              title="close the editor — unsaved draft changes are discarded"
              icon={<X size={13} aria-hidden />}
            >
              close
            </GlassButton>
            {dirty && !busy && (
              <QuietBadge text="unsaved draft" title="drag edits are local until you apply" />
            )}
          </div>
        </div>
      )}
    </section>
  );
}