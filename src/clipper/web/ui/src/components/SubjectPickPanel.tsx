/** UR-4b — the studio's subject-pick editor (card
 * subject-track-2026-12-14.md §UR-4b verdicts 2–6).
 *
 * The ReframeStage's second mode: pick WHICH persisted subject tracks
 * the crop follows — zero new inference, zero new endpoints. The
 * candidate strip browses the persisted `CandidateTrack` rows (the
 * server rewrote existing thumbnails to /media URLs only when the
 * JPEG exists); a drag on the native-aspect proxy SNAPS to the
 * nearest candidate's box at the playhead (hold-step sampling —
 * verdict 3); the queue is a LOCAL draft until the explicit APPLY
 * commits through the UR-4a selection mirror (two-phase, verdict 6).
 *
 * Honesty rules:
 *  - the strip + bands read ONLY SAVED state (`subject_segments` +
 *    `subject` — the RELOADED envelope, never the toast); the timeline
 *    appears after a selection is SAVED (null segments = honest note);
 *  - degraded spans render AMBER with their reason (verdict 4/5 —
 *    amber is reserved for degradation, D-ST-4);
 *  - saved ids that match NO persisted candidate BLOCK apply with a
 *    concrete note (verdict 6 — no silent loss);
 *  - no candidates → CF-3 (D-CF-3-3): a THREE-STATE honest machine
 *    keyed on `region.candidates` — `[]` (detector ran, zero subjects)
 *    and `null` (detector has not run) each answer with their OWN
 *    sentence + the re-run action (the parent's ONE relayout mirror
 *    copy); the render-pointing "run the pipeline" dead ends are dead.
 *
 * CF-4 (clip-flow simplify, 2026-12-18, D-CF-4-3): the ONE-player law
 * — this panel mounts NO player of its own. The candidate boxes, the
 * live drag rect, and the drag surface PORTAL into the workspace
 * player's `player-editor-host`; the snap math is unchanged.
 */
import { Eraser, RefreshCw, Users, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";

import type { UiStudioRegion } from "../lib/api";
import { ApiError, postJson } from "../lib/api";
import {
  DEGRADED_COLOR,
  activeBoxes,
  nearestPick,
  queueColor,
  togglePin,
} from "../lib/subjectpick";
import { useNotify } from "../lib/notify";
import { fmtTime } from "../lib/util";
import { QuietBadge } from "./bits";
import { GlassButton } from "./GlassButton";

export function SubjectPickPanel({
  region,
  hasProxy,
  proxyUrl,
  vTime,
  stageBusy,
  editorHost = null,
  onRelayout,
  onCommitted,
}: {
  /** The studio region row — carries the additive subject fields
   * (selection / candidates / subject / subject_segments). */
  region: UiStudioRegion;
  hasProxy: boolean;
  proxyUrl: string | null;
  /** Source playhead (absolute seconds) — the snap samples the
   * candidates' boxes under it (hold-step). */
  vTime: number;
  /** A stage action is in flight. */
  stageBusy: boolean;
  /** CF-4 (D-CF-4-3): the workspace player's editor-overlay host —
   * the drag surface portals into it. Null = no player mounted; the
   * strip-pin flow answers with the honest note. */
  editorHost: HTMLDivElement | null;
  /** CF-3 (D-CF-3-3): the parent's EXISTING re-layout action — the
   * empty states' re-run button rides it (ONE copy of the mirror). */
  onRelayout: () => void;
  /** Parent's envelope reload after a commit (the badge/timeline flip
   * from the RELOADED state — never from the response text alone). */
  onCommitted: () => void;
}) {
  const { toast, note } = useNotify();
  const clipId = region.clip_id;
  const candidates = region.candidates ?? [];
  const saved = region.selection?.track_ids ?? [];
  const segments = region.subject_segments ?? null;
  const degraded = region.subject?.degraded ?? [];

  const [open, setOpen] = useState(saved.length > 0);
  const [busy, setBusy] = useState(false);
  /* two-phase honesty (verdict 6): the queue is a LOCAL draft seeded
     from the SAVED selection; only APPLY writes. */
  const [queue, setQueue] = useState<number[]>(saved);
  const [drag, setDrag] = useState<{
    x0: number;
    y0: number;
    x1: number;
    y1: number;
  } | null>(null);
  const [missNote, setMissNote] = useState<string | null>(null);
  const boxRef = useRef<HTMLDivElement | null>(null);

  const hasPreview = hasProxy && proxyUrl !== null;

  /* reseed the draft when the clip changes or the SAVED state reloads
     (verdict 6: the RELOADED envelope is the truth). Keyed on the id
     LIST — a poll refetch with an unchanged selection must NOT wipe an
     unsaved draft. */
  const savedKey = saved.join(",");
  useEffect(() => {
    setQueue(saved);
    setOpen(saved.length > 0);
    setMissNote(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [clipId, savedKey]);

  const dirty =
    queue.length !== saved.length || queue.some((id, i) => saved[i] !== id);

  /* verdict 6: a saved id that matches NO persisted candidate (API-only
     state) would be silently deleted by an apply — BLOCK with a note. */
  const orphans = saved.filter(
    (id) => !candidates.some((c) => c.track_id === id),
  );
  const blocked = orphans.length > 0;

  /* time axes (verdict 1/3): candidate boxes are WINDOW-relative
     (0 = plan start); the segments live on the EFFECTIVE axis
     (0 = effective-cut start). */
  const rel = vTime - region.start;
  const cutStart = region.effective_cut?.[0] ?? region.start;
  const dur = region.end - region.start;
  const active =
    candidates.length > 0 ? activeBoxes(candidates, rel) : [];

  function queueIndexOf(trackId: number): number {
    const base = region.selection?.track_ids ?? [];
    const at = base.indexOf(trackId);
    if (at >= 0) return at;
    const inQueue = queue.indexOf(trackId);
    if (inQueue >= 0) return inQueue;
    return candidates.findIndex((c) => c.track_id === trackId);
  }

  function pin(id: number) {
    setQueue((q) => togglePin(q, id));
    setMissNote(null);
  }

  /* CF-4 (D-CF-4-3): opening the picker brings the workspace player
     into view — the drag surface lives there now, not in a panel-local
     player. */
  function openEditor() {
    setOpen(true);
    editorHost?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  /* -- drag-pick (verdict 3): free rect on the proxy; on release SNAP
     to the nearest candidate's active box at the playhead. ---------- */
  function fracFromEvent(e: React.PointerEvent): { x: number; y: number } {
    const rect = boxRef.current?.getBoundingClientRect();
    if (!rect || rect.width === 0 || rect.height === 0) {
      return { x: 0, y: 0 };
    }
    return {
      x: Math.min(Math.max((e.clientX - rect.left) / rect.width, 0), 1),
      y: Math.min(Math.max((e.clientY - rect.top) / rect.height, 0), 1),
    };
  }
  function onPointerDown(e: React.PointerEvent<HTMLDivElement>) {
    if (candidates.length === 0) return;
    const p = fracFromEvent(e);
    e.currentTarget.setPointerCapture(e.pointerId);
    setDrag({ x0: p.x, y0: p.y, x1: p.x, y1: p.y });
  }
  function onPointerMove(e: React.PointerEvent<HTMLDivElement>) {
    if (drag === null) return;
    const p = fracFromEvent(e);
    setDrag({ ...drag, x1: p.x, y1: p.y });
  }
  function onPointerUp(e: React.PointerEvent<HTMLDivElement>) {
    e.currentTarget.releasePointerCapture(e.pointerId);
    if (drag === null) return;
    const cx = (drag.x0 + drag.x1) / 2;
    const cy = (drag.y0 + drag.y1) / 2;
    setDrag(null);
    const pick = nearestPick(active, cx, cy);
    if (pick === null) {
      setMissNote(
        "no candidate subject is on screen at the playhead — move the " +
          "playhead inside a candidate's window, or pick from the strip",
      );
      return;
    }
    setMissNote(null);
    setQueue((q) => (q.includes(pick) ? q : [...q, pick]));
  }

  async function apply() {
    if (busy || stageBusy || blocked || !dirty) return;
    setBusy(true);
    try {
      const r = await postJson<{ message: string }>(
        `/api/ui/clips/${encodeURIComponent(clipId)}/selection`,
        { track_ids: queue },
      );
      toast(r.message || "subject selection saved", "ok");
      onCommitted();
    } catch (e) {
      const text = e instanceof ApiError ? e.message : String(e);
      toast(text, "err");
      note(text, "err");
    } finally {
      setBusy(false);
    }
  }

  async function resetToAuto() {
    if (busy || stageBusy) return;
    setBusy(true);
    try {
      const r = await postJson<{ message: string }>(
        `/api/ui/clips/${encodeURIComponent(clipId)}/selection`,
        { clear: true },
      );
      toast(r.message || "selection cleared — back to the AI crop", "ok");
      onCommitted();
    } catch (e) {
      const text = e instanceof ApiError ? e.message : String(e);
      toast(text, "err");
      note(text, "err");
    } finally {
      setBusy(false);
    }
  }

  /* CF-3 (D-CF-3-3): null/undefined and [] are DIFFERENT truths —
     the detector not having run vs having run and finding nothing.
     Each state is honest and carries the re-run action. */
  if (candidates.length === 0) {
    const zeroDetected =
      region.candidates !== null && region.candidates !== undefined;
    return (
      <section
        data-role="subject-pick-panel subject-pick-empty"
        aria-label="pick subject"
        className="min-w-0 rounded-r1 border border-line bg-paper p-3"
      >
        <p className="text-[0.6875rem] font-semibold uppercase tracking-wide text-ink-soft">
          pick subject
        </p>
        <p className="mt-2 text-xs leading-relaxed text-ink-soft">
          {zeroDetected
            ? "no subjects detected for this clip — the subject " +
              "detector ran and found no subjects. Re-run detection " +
              "to try again; candidates appear here to pick from."
            : "subject tracking has not run for this clip yet — " +
              "re-layout runs the subject detector and candidates " +
              "appear here to pick from."}
        </p>
        <div className="mt-2">
          <GlassButton
            type="button"
            data-role="subject-rerun"
            disabled={busy || stageBusy}
            title="queue a re-layout — the subject detector runs again for this clip"
            onClick={onRelayout}
            icon={<RefreshCw size={13} aria-hidden />}
          >
            re-run detection
          </GlassButton>
        </div>
      </section>
    );
  }

  return (
    <section
      data-role="subject-pick-panel"
      aria-label="pick subject"
      className="min-w-0 rounded-r1 border border-line bg-paper p-3"
    >
      <div className="flex min-w-0 flex-wrap items-center justify-between gap-2">
        <p className="text-[0.6875rem] font-semibold uppercase tracking-wide text-ink-soft">
          pick subject
        </p>
        <span data-role="subject-badge">
          <QuietBadge
            text={
              saved.length > 0
                ? `subject · ${saved.length} pinned`
                : "auto — ai crop"
            }
            title={
              saved.length > 0
                ? "the crop follows the pinned subject queue — re-render applies it"
                : "no saved selection — the automatic crop stands"
            }
          />
        </span>
      </div>

      {!open ? (
        <div className="mt-2 flex min-w-0 flex-wrap items-center gap-2">
          <p className="min-w-0 flex-1 text-xs leading-relaxed text-ink-soft">
            Pick which subjects the crop follows — drag on the preview to
            snap to a subject, or pin from the candidate strip.
          </p>
          {/* CF-3 (D-CF-3-4): busy is the ONLY disabled reason — the
              selection is timeline data; the proxy only feeds the
              drag preview. */}
          <GlassButton
            type="button"
            data-role="subject-open"
            disabled={busy || stageBusy}
            onClick={openEditor}
            title="open the subject picker — drag-snap on the workspace player or pin from the strip"
            icon={<Users size={13} aria-hidden />}
          >
            pick subject
          </GlassButton>
        </div>
      ) : (
        <div className="mt-2 flex min-w-0 flex-col gap-2">
          {blocked && (
            <p className="rounded-r1 border border-warn/40 bg-card p-2 text-xs text-ink-soft">
              The saved selection references track id(s){" "}
              {orphans.join(", ")} that no longer exist in this clip&apos;s
              candidates (re-laid out since). Applying here would drop
              them — re-pin the subjects you want first.
            </p>
          )}

          {/* CF-4 (D-CF-4-3): the drag surface PORTALS into the
              workspace player's editor host — drag draws a free rect;
              the release SNAPS to the nearest candidate box (verdict
              3). The panel mounts no player of its own. */}
          {hasPreview && editorHost !== null ? (
            createPortal(
              <div ref={boxRef} className="pointer-events-none absolute inset-0">
                {/* every candidate's CURRENT box at the playhead —
                    hold-step sampling, queue colors (verdict 4) */}
                {active.map((a) => (
                  <div
                    key={a.track_id}
                    className="absolute rounded-sm border"
                    style={{
                      left: `${a.box.x * 100}%`,
                      top: `${a.box.y * 100}%`,
                      width: `${a.box.w * 100}%`,
                      height: `${a.box.h * 100}%`,
                      borderColor: queueColor(
                        queueIndexOf(a.track_id),
                      ),
                    }}
                  >
                    <span
                      className="absolute -top-4 left-0 rounded-sm px-1 font-mono text-[0.625rem] font-medium text-paper"
                      style={{
                        background: queueColor(queueIndexOf(a.track_id)),
                      }}
                    >
                      {a.class_label} · #{a.track_id}
                    </span>
                  </div>
                ))}
                {/* the live drag rect */}
                {drag !== null && (
                  <div
                    aria-hidden
                    className="absolute border-2 border-dashed border-ink-soft"
                    style={{
                      left: `${Math.min(drag.x0, drag.x1) * 100}%`,
                      top: `${Math.min(drag.y0, drag.y1) * 100}%`,
                      width: `${Math.abs(drag.x1 - drag.x0) * 100}%`,
                      height: `${Math.abs(drag.y1 - drag.y0) * 100}%`,
                    }}
                  />
                )}
                {/* the drag surface (above the boxes, below nothing
                    interactive — the strip/chips own their own hit
                    areas outside this frame) */}
                <div
                  data-role="subject-drag"
                  role="application"
                  aria-label="drag over the workspace player to pick a subject — the pick snaps to the nearest candidate at the playhead"
                  onPointerDown={onPointerDown}
                  onPointerMove={onPointerMove}
                  onPointerUp={onPointerUp}
                  onPointerCancel={() => setDrag(null)}
                  className="pointer-events-auto absolute inset-0 cursor-crosshair touch-none"
                />
              </div>,
              editorHost,
            )
          ) : (
            /* CF-3 (D-CF-3-4): honest note, not a dead end — the
               strip-pin flow below is unaffected. */
            <p className="text-xs text-ink-soft">
              {hasProxy && proxyUrl !== null
                ? "the workspace player is not mounted — pin subjects from the strip below; the drag surface appears once the player mounts"
                : "no source proxy on this job — pin subjects from the strip below; the drag surface appears once a proxy exists"}
            </p>
          )}

          {hasPreview && editorHost !== null && (
            <p className="text-[0.6875rem] text-ink-soft">
              drag over the workspace player — the release snaps to the
              nearest subject under the playhead ({fmtTime(rel)} into the
              clip)
            </p>
          )}

          {missNote !== null && (
            <p className="rounded-r1 border border-warn/40 bg-card p-2 text-xs text-ink-soft">
              {missNote}
            </p>
          )}

          {/* the candidate strip — the persisted set, thumbnails only
              when the server found the JPEG on disk */}
          <div>
            <p className="mb-1 text-[0.6875rem] uppercase tracking-wide text-ink-soft">
              candidates — click to pin/unpin (pin order = priority)
            </p>
            <div
              data-role="subject-queue"
              className="flex min-w-0 flex-wrap gap-2"
            >
              {candidates.map((c) => {
                const at = queue.indexOf(c.track_id);
                const pinned = at >= 0;
                return (
                  <button
                    key={c.track_id}
                    type="button"
                    data-role="subject-candidate"
                    aria-pressed={pinned}
                    title={
                      pinned
                        ? `unpin ${c.class_label} #${c.track_id} (priority ${at + 1})`
                        : `pin ${c.class_label} #${c.track_id} (priority ${queue.length + 1})`
                    }
                    onClick={() => pin(c.track_id)}
                    className="glass-ctl flex min-w-0 max-w-40 items-center gap-2 rounded-r1 border p-1.5 text-left text-xs"
                    style={{
                      borderColor: pinned
                        ? queueColor(at)
                        : undefined,
                    }}
                  >
                    {c.thumbnail !== null && (
                      <img
                        data-role="subject-thumb"
                        src={c.thumbnail}
                        alt={`${c.class_label} candidate #${c.track_id}`}
                        loading="lazy"
                        /* honest absence: a dead URL hides itself,
                           never shows a broken image */
                        onError={(e) => {
                          e.currentTarget.style.display = "none";
                        }}
                        className="h-10 w-16 shrink-0 rounded-sm border border-line bg-panel object-cover"
                      />
                    )}
                    <span className="min-w-0">
                      <span className="block truncate font-medium text-ink">
                        {c.class_label}
                      </span>
                      <span
                        data-role="subject-chip"
                        className="block font-mono text-[0.625rem]"
                        style={{
                          color: pinned
                            ? queueColor(at)
                            : undefined,
                        }}
                      >
                        {pinned ? `pinned · #${at + 1}` : `#${c.track_id}`}
                      </span>
                    </span>
                  </button>
                );
              })}
            </div>
          </div>

          {/* the subject timeline (verdict 5) — bands read ONLY the
              SAVED state: null segments = the honest "not saved yet"
              note; degraded spans overlay in AMBER with their reason. */}
          <div>
            <p className="mb-1 text-[0.6875rem] uppercase tracking-wide text-ink-soft">
              subject timeline (saved state)
            </p>
            <div
              data-role="subject-strip"
              className="relative h-8 min-w-0 rounded-r1 border border-line bg-card"
            >
              {segments === null ? (
                <span className="absolute inset-0 flex items-center px-2 text-[0.6875rem] text-ink-soft">
                  {saved.length > 0
                    ? "timeline computes after the next reload"
                    : "no saved selection — apply a pin to see the timeline"}
                </span>
              ) : (
                segments.map((s, i) => {
                  const first = s.target_track_ids[0];
                  const color =
                    first !== undefined
                      ? queueColor(queueIndexOf(first))
                      : DEGRADED_COLOR;
                  return (
                    <div
                      key={`${s.start_s}:${i}`}
                      data-role="subject-seg"
                      title={
                        s.mode === "cut"
                          ? "cut at a shot boundary — the crop switches to the next subject in the queue here"
                          : s.mode === "follow"
                            ? "one subject followed for the whole clip"
                            : "automatic segment (dominant subject)"
                      }
                      className="absolute inset-y-0 rounded-sm border-r border-panel"
                      style={{
                        left: `${(s.start_s / dur) * 100}%`,
                        width: `${((s.end_s - s.start_s) / dur) * 100}%`,
                        background: `${color}2e`,
                        borderColor: color,
                      }}
                    >
                      <span className="absolute bottom-0 left-1 font-mono text-[0.5625rem] text-ink-soft">
                        {s.target_track_ids.length > 0
                          ? s.target_track_ids.map((id) => `#${id}`).join(" ")
                          : "—"}
                      </span>
                    </div>
                  );
                })
              )}
              {/* the amber degraded spans (D-ST-4) — the loss evidence
                  overlaying the bands, reason in the title */}
              {degraded.map((d, i) => (
                <div
                  key={`${d.start_s}:${i}`}
                  data-role="subject-degraded"
                  title={`degraded — ${d.reason.replace(/_/g, " ")}`}
                  aria-hidden
                  className="absolute inset-y-0 opacity-70"
                  style={{
                    left: `${(d.start_s / dur) * 100}%`,
                    width: `${((d.end_s - d.start_s) / dur) * 100}%`,
                    background: `${DEGRADED_COLOR}55`,
                    borderLeft: `2px solid ${DEGRADED_COLOR}`,
                  }}
                />
              ))}
              {/* the playhead marker (effective axis) */}
              <div
                aria-hidden
                className="absolute inset-y-0 w-px bg-ink"
                style={{
                  left: `${(Math.min(Math.max(vTime - cutStart, 0), dur) / dur) * 100}%`,
                }}
              />
            </div>
            {segments !== null && degraded.length > 0 && (
              <p className="mt-1 text-[0.6875rem] text-ink-soft">
                amber span = the crop degraded there ({degraded.length}{" "}
                span{degraded.length === 1 ? "" : "s"}) — hover for the
                reason
              </p>
            )}
          </div>

          {/* the explicit commit (two-phase — verdict 6) + reset */}
          <div className="flex min-w-0 flex-wrap items-center gap-2">
            <GlassButton
              type="button"
              data-role="subject-apply"
              disabled={busy || stageBusy || blocked || !dirty}
              title={
                blocked
                  ? "blocked — the saved selection has orphaned track ids"
                  : dirty
                    ? "save the queue and queue the re-render"
                    : "no changes yet — pin a subject first"
              }
              onClick={() => void apply()}
            >
              apply selection
            </GlassButton>
            <GlassButton
              type="button"
              data-role="subject-reset"
              disabled={busy || stageBusy || saved.length === 0}
              title="clear the saved selection — back to the automatic crop (queues the re-render)"
              onClick={() => void resetToAuto()}
              icon={<Eraser size={13} aria-hidden />}
            >
              reset to auto
            </GlassButton>
            <GlassButton
              type="button"
              data-role="subject-close"
              disabled={busy}
              onClick={() => {
                setOpen(false);
                setQueue(saved);
                setDrag(null);
                setMissNote(null);
              }}
              title="close the picker — unsaved queue changes are discarded"
              icon={<X size={13} aria-hidden />}
            >
              close
            </GlassButton>
            {dirty && !busy && (
              <QuietBadge
                text="unsaved draft"
                title="pins are local until you apply"
              />
            )}
          </div>
        </div>
      )}
    </section>
  );
}