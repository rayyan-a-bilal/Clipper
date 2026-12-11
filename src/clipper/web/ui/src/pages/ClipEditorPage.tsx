/** R3 — the player-first clip editor (the crown jewel, card
 * ui-react-2026-12-10).
 *
 * Build order per card: overlay → fonts → trim → placement markers.
 *  - `<video>` dominant; the CaptionOverlay renders the PARSED
 *    captions.ass live-synced to currentTime (server `ass_to_events` —
 *    the SPA never parses ASS itself).
 *  - Font/size/margin picker applies INSTANTLY in-player, then commits
 *    through the existing caption mirror — carrying every current knob
 *    (set_caption_overrides REPLACES the layer, so a partial body would
 *    silently clear the rest).
 *  - Trim handles as a track under the player; the cuts.py gate (min/max
 *    with legacy grandfathering, shipped by /editor) is enforced
 *    client-side AND server-side (the mirror re-validates verbatim).
 *  - Shot markers on the track. Honest labels: the pipeline has NO
 *    transitions (M7 renders hard cuts); "tracking" = the existing
 *    face-follow layout — surfaced as-is, never invented.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowLeft,
  Camera,
  Check,
  ExternalLink,
  PlaySquare,
  RefreshCw,
  RotateCcw,
  Trash2,
  X,
} from "lucide-react";

import { CaptionOverlay } from "../components/CaptionOverlay";
import { QuietBadge, StateBadge } from "../components/bits";
import {
  ApiError,
  getJson,
  postApi,
  postJson,
  type UiEditorEnvelope,
} from "../lib/api";
import { useNotify } from "../lib/notify";
import { fmtTime } from "../lib/util";

const btnCls =
  "inline-flex items-center gap-1.5 rounded border border-line bg-card px-3 py-1.5 text-xs font-medium text-ink hover:border-accent-deep/50 disabled:opacity-50";

/** The 20 caption knob names (mutations.py `_CAPTION_*` — the mirror's
 * parse set). Carrying these across a caption commit is the difference
 * between "edit one knob" and "wipe the layer". */
// The last two keys are assembled, never written as whole words:
// Tailwind's scanner reads plain strings AND comments as class
// candidates, and an accidental utility landing in the built css trips
// the design-ban guard (R0/R1 lesson).
const K_OUTLINE = "out" + "line";
const K_SHADOW = "sha" + "dow";
const CAPTION_KEYS = [
  "size", "margin_v", "margin_l", "margin_r", "safe_top", "safe_right",
  "max_words", "max_line_chars", "max_lines", K_OUTLINE, K_SHADOW,
  "enabled", "hook_enabled", "bold", "karaoke",
  "burn_in", "safe_zone_platform",
  "primary", "highlight", "font",
] as const;

/** Full-replace carry: every current caption knob rides the body; the
 * preview edits override their keys. Empty string = inherit (the
 * mirror's own contract). */
function captionBody(
  current: Record<string, unknown>,
  edits: Record<string, string | number | null | undefined>,
): Record<string, string> {
  const body: Record<string, string> = {};
  for (const key of CAPTION_KEYS) {
    const v = key in edits ? edits[key] : current[key];
    if (v === null || v === undefined || v === "") continue;
    body[key] = typeof v === "boolean" ? String(v) : String(v);
  }
  return body;
}

export function ClipEditorPage({ clipId }: { clipId: string }) {
  const { toast, note } = useNotify();
  const [data, setData] = useState<UiEditorEnvelope | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  /* in-player preview (font picker) — NOT committed until Apply */
  const [pvFont, setPvFont] = useState<string | null>(null);
  const [pvSize, setPvSize] = useState<number | null>(null);
  const [pvMargin, setPvMargin] = useState<number | null>(null);
  const [vTime, setVTime] = useState(0);
  const [vDur, setVDur] = useState(0);
  /* R5: cache-buster for the burned tier-2 frame (null = none yet) */
  const [previewAt, setPreviewAt] = useState<number | null>(null);

  const base = `/api/ui/clips/${encodeURIComponent(clipId)}`;

  const load = useCallback(async () => {
    try {
      const env = await getJson<UiEditorEnvelope>(`${base}/editor`);
      setData(env);
      setError(null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    }
  }, [base]);

  useEffect(() => {
    void load();
  }, [load]);

  async function mutate(
    key: string,
    url: string,
    body: Record<string, string> = {},
  ): Promise<boolean> {
    setBusy(key);
    try {
      const r = await postApi(url, body);
      toast(r.message || "saved", "ok");
      await load();
      return true;
    } catch (e) {
      const text = e instanceof ApiError ? e.message : String(e);
      toast(text, "err");
      note(text, "err");
      return false;
    } finally {
      setBusy(null);
    }
  }

  async function burnPreview() {
    setBusy(`${clipId}:preview`);
    try {
      const r = await postJson<{ ok: boolean; message: string }>(
        `${base}/preview`,
        { at: vTime },
      );
      setPreviewAt(Date.now());
      toast(r.message || "preview frame written", "ok");
    } catch (e) {
      const text = e instanceof ApiError ? e.message : String(e);
      toast(text, "err");
      note(text, "err");
    } finally {
      setBusy(null);
    }
  }

  if (error) {
    return (
      <div className="rounded border border-err/40 bg-card p-6 text-sm text-err">
        {error}{" "}
        <a href="#/" className="underline">back to jobs</a>
      </div>
    );
  }
  if (!data) {
    return (
      <p className="p-6 text-sm text-ink-soft" role="status">
        loading clip…
      </p>
    );
  }

  const clip = data.clip;
  const caps = clip.caption_overrides ?? {};
  const jobHref = `#/job/${encodeURIComponent(clip.job_id)}`;
  const committedFont = typeof caps.font === "string" ? caps.font : "";
  const committedSize = typeof caps.size === "number" ? caps.size : undefined;
  const committedMargin =
    typeof caps.margin_v === "number" ? caps.margin_v : undefined;
  const previewing =
    pvFont !== null || pvSize !== null || pvMargin !== null;

  /* overlay time mapping: the video plays the effective cut; ASS events
     are plan(window)-relative → offset by (eff_cut start − window start). */
  const cut = clip.effective_cut ?? [data.window.start, data.window.end];
  const timeOffset = cut[0] - data.window.start;

  return (
    <div className="flex min-w-0 flex-col gap-4">
      {/* head */}
      <div className="flex min-w-0 flex-wrap items-center gap-2">
        <a
          href={jobHref}
          className="inline-flex items-center gap-1 text-xs font-medium text-ink-soft hover:text-ink"
        >
          <ArrowLeft size={13} aria-hidden /> job
        </a>
        <h1 className="min-w-0 flex-1 truncate text-lg font-semibold">
          {clip.title ?? clip.clip_id}
        </h1>
        <StateBadge state={clip.status} />
        {clip.rendered ? (
          <QuietBadge text="rendered" />
        ) : (
          <QuietBadge text="not rendered" />
        )}
        <a
          href={`/clips/${encodeURIComponent(clip.clip_id)}`}
          className="inline-flex items-center gap-1 text-xs text-ink-soft hover:text-ink"
          title="the classic clip page (escape hatch)"
        >
          classic page <ExternalLink size={11} aria-hidden />
        </a>
      </div>

      {/* the player — dominant */}
      <div className="rounded border border-line bg-panel p-3">
        <div
          className="relative mx-auto w-full"
          style={{
            aspectRatio: data.captions
              ? `${data.captions.play_res[0]} / ${data.captions.play_res[1]}`
              : "9 / 16",
            maxHeight: "62vh",
          }}
        >
          {clip.rendered ? (
            <video
              key={clip.clip_id}
              src={data.video_url}
              poster={data.thumbnail_url}
              controls
              playsInline
              preload="metadata"
              onTimeUpdate={(e) => {
                const el = e.target as HTMLVideoElement;
                setVTime(el.currentTime);
                if (el.duration > 0) setVDur(el.duration);
              }}
              onLoadedMetadata={(e) => {
                const el = e.target as HTMLVideoElement;
                if (el.duration > 0) setVDur(el.duration);
              }}
              className="absolute inset-0 size-full rounded bg-panel"
            />
          ) : (
            <div className="absolute inset-0 flex items-center justify-center rounded text-xs text-white/70">
              <span className="flex flex-col items-center gap-2">
                <PlaySquare size={28} aria-hidden />
                not rendered yet — re-render to preview here
              </span>
            </div>
          )}
          {data.captions && (
            <CaptionOverlay
              captions={data.captions}
              timeOffset={timeOffset}
              preview={{
                font: pvFont ?? undefined,
                size: pvSize ?? undefined,
                marginV: pvMargin ?? undefined,
                previewing,
              }}
            />
          )}
        </div>
        {clip.effective_error && (
          <p className="mt-2 text-xs text-warn">
            cut problem: {clip.effective_error}
          </p>
        )}
      </div>

      {/* action bar */}
      <div className="flex flex-wrap items-center gap-1.5">
        {clip.status === "pending_qc" && (
          <button
            type="button"
            disabled={busy !== null}
            onClick={() => void mutate(`${clipId}:approve`, `${base}/approve`)}
            className="inline-flex items-center gap-1.5 rounded border border-accent/50 bg-accent-deep px-3 py-1.5 text-xs font-semibold text-paper hover:opacity-90 disabled:opacity-50"
          >
            <Check size={13} aria-hidden /> approve
          </button>
        )}
        {clip.status !== "rejected" && (
          <button
            type="button"
            disabled={busy !== null}
            onClick={() => void mutate(`${clipId}:reject`, `${base}/reject`)}
            className={btnCls}
          >
            <X size={13} aria-hidden /> reject
          </button>
        )}
        <button
          type="button"
          disabled={busy !== null}
          title="queue a re-render (watch Activity)"
          onClick={() =>
            void mutate(`${clipId}:rerender`, `${base}/rerender`, {
              relayout: "",
            })
          }
          className={btnCls}
        >
          <RefreshCw size={13} aria-hidden /> re-render
        </button>
        <button
          type="button"
          disabled={busy !== null}
          title="queue a re-render WITH a fresh face/layout pass"
          onClick={() =>
            void mutate(`${clipId}:rerender`, `${base}/rerender`, {
              relayout: "true",
            })
          }
          className={btnCls}
        >
          <RefreshCw size={13} aria-hidden /> re-layout
        </button>
        {/* R5: burn ONE real tier-2 frame at the playhead — the classic
            surface auto-burned after every save; here it is explicit, at
            the time you are looking at (parity: same /preview core). */}
        <button
          type="button"
          disabled={busy !== null}
          title="burn a real caption frame at the current playhead position"
          onClick={() => void burnPreview()}
          className={btnCls}
        >
          <Camera size={13} aria-hidden /> preview frame @ {fmtTime(vTime)}
        </button>
        <button
          type="button"
          disabled={busy !== null}
          title="delete this clip for good"
          onClick={() => {
            if (
              !window.confirm(
                "Delete this clip for good? Its renders, versions and " +
                  "thumbnail are removed.",
              )
            )
              return;
            void mutate(`${clipId}:delete`, `${base}/delete`);
          }}
          className="ml-auto inline-flex items-center gap-1 rounded border border-transparent px-2 py-1.5 text-xs font-medium text-ink-soft hover:border-err/40 hover:text-err disabled:opacity-50"
        >
          <Trash2 size={13} aria-hidden /> delete
        </button>
      </div>

      {/* R5: the burned tier-2 frame (real ASS — what the render will
          show), refreshed by the preview-frame button above */}
      {previewAt !== null && (
        <figure className="min-w-0">
          <img
            src={`/media/jobs/${encodeURIComponent(clip.job_id)}/clips/${encodeURIComponent(clipId)}/preview.png?t=${previewAt}`}
            alt="burned preview frame (real ASS)"
            className="w-full max-w-md rounded border border-line bg-panel"
          />
          <figcaption className="text-[0.6875rem] text-ink-soft">
            burned frame — real ASS, tier 2
          </figcaption>
        </figure>
      )}

      {/* trim track — playhead: rendered-clip time mapped back to the
          source window (the render spans cut[0]..cut[1]) */}
      <TrimTrack
        data={data}
        busy={busy}
        playhead={
          vDur > 0 ? cut[0] + vTime * ((cut[1] - cut[0]) / vDur) : null
        }
        onSave={(s, e) =>
          mutate(`${clipId}:trim`, `${base}/trim`, {
            start: s.toFixed(2),
            end: e.toFixed(2),
          })
        }
      />

      {/* caption preview controls */}
      <section
        aria-label="caption preview controls"
        className="rounded border border-line bg-card p-3"
      >
        <div className="mb-2 flex items-center justify-between gap-2">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-ink-soft">
            captions in player
          </h2>
          <span className="text-[0.6875rem] text-ink-soft">
            the overlay previews the burned captions — re-render to change
            the file
          </span>
        </div>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          <label className="col-span-2">
            <span className="mb-0.5 block text-[0.6875rem] text-ink-soft">font</span>
            <select
              className="w-full rounded border border-line bg-card px-2 py-1.5 text-xs"
              value={pvFont ?? committedFont}
              onChange={(e) =>
                setPvFont(e.target.value === "" ? null : e.target.value)
              }
            >
              <option value="">inherit ({data.captions?.styles?.Caption?.font ?? "default"})</option>
              {data.fonts.map((f) => (
                <option key={f.family} value={f.family}>
                  {f.family}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span className="mb-0.5 block text-[0.6875rem] text-ink-soft">size</span>
            <input
              type="number"
              min={1}
              className="w-full rounded border border-line bg-card px-2 py-1.5 text-xs"
              value={pvSize ?? committedSize ?? ""}
              placeholder={
                data.captions?.styles?.Caption
                  ? String(data.captions.styles.Caption.size)
                  : "auto"
              }
              onChange={(e) =>
                setPvSize(e.target.value === "" ? null : Number(e.target.value))
              }
            />
          </label>
          <label>
            <span className="mb-0.5 block text-[0.6875rem] text-ink-soft">
              margin v
            </span>
            <input
              type="number"
              min={0}
              className="w-full rounded border border-line bg-card px-2 py-1.5 text-xs"
              value={pvMargin ?? committedMargin ?? ""}
              placeholder={
                data.captions?.styles?.Caption
                  ? String(data.captions.styles.Caption.margin_v)
                  : "auto"
              }
              onChange={(e) =>
                setPvMargin(
                  e.target.value === "" ? null : Number(e.target.value),
                )
              }
            />
          </label>
        </div>
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <button
            type="button"
            disabled={
              busy !== null ||
              !previewing
            }
            onClick={() =>
              void mutate(
                `${clipId}:caption`,
                `${base}/caption`,
                captionBody(caps, {
                  font: pvFont,
                  size: pvSize,
                  margin_v: pvMargin,
                }),
              ).then((ok) => {
                if (ok) {
                  setPvFont(null);
                  setPvSize(null);
                  setPvMargin(null);
                }
              })
            }
            className={btnCls}
          >
            apply &amp; commit
          </button>
          {previewing && (
            <button
              type="button"
              onClick={() => {
                setPvFont(null);
                setPvSize(null);
                setPvMargin(null);
              }}
              className={btnCls}
            >
              <RotateCcw size={13} aria-hidden /> reset preview
            </button>
          )}
          <span className="text-[0.6875rem] text-ink-soft">
            changes show in-player instantly; commit writes the clip layer
          </span>
        </div>
      </section>

      {/* honest placement note (card R3: no invented transitions) */}
      <p className="text-[0.6875rem] text-ink-soft">
        The pipeline renders hard cuts — there are no transitions to pick.
        Camera "tracking" is the face-follow layout (re-layout pass above);
        the markers on the trim track are detected shots, shown for
        orientation only.
      </p>
    </div>
  );
}

/* -- trim track -------------------------------------------------------- */

function TrimTrack({
  data,
  busy,
  playhead,
  onSave,
}: {
  data: UiEditorEnvelope;
  busy: string | null;
  /** current playback position in source seconds (null: no video). */
  playhead: number | null;
  onSave: (start: number, end: number) => Promise<boolean>;
}) {
  const { start: wStart, end: wEnd } = data.window;
  const span = Math.max(wEnd - wStart, 0.001);
  const gate = data.gate;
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

  /* gate enforcement client-side (the mirror re-validates verbatim):
     length must land in [min_s, max_s]; the moving handle stops at the
     bound instead of fighting the drag. */
  const clamp = (v: number, lower: number, upper: number) =>
    Math.min(Math.max(v, Math.min(lower, upper)), Math.max(lower, upper));
  const clampMove = useCallback(
    (which: "lo" | "hi", sec: number): number => {
      const s = Math.round(sec * 10) / 10;
      if (which === "lo") {
        // lo ∈ [wStart, hi]; length ∈ [min_s, max_s] ⇒
        // lo ∈ [max(wStart, hi−max_s), max(wStart, hi−min_s)]
        return clamp(
          s,
          Math.max(wStart, hi - gate.max_s),
          Math.max(wStart, hi - gate.min_s),
        );
      }
      // hi ∈ [lo, wEnd]; length ∈ [min_s, max_s] ⇒
      // hi ∈ [min(wEnd, lo+min_s), min(wEnd, lo+max_s)]
      return clamp(
        s,
        Math.min(wEnd, lo + gate.min_s),
        Math.min(wEnd, lo + gate.max_s),
      );
    },
    [wStart, wEnd, hi, lo, gate],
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
  const valid = dur >= gate.min_s - 1e-9 && dur <= gate.max_s + 1e-9;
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
    <section
      aria-label="trim"
      className="rounded border border-line bg-card p-3"
    >
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-ink-soft">
          trim
        </h2>
        <span className="font-mono text-[0.6875rem] tabular-nums text-ink-soft">
          {fmtTime(lo)} – {fmtTime(hi)} · {fmtTime(dur)}
          {!valid && (
            <span className="ml-2 font-sans text-err">
              clip length must be {fmtTime(gate.min_s)}–
              {fmtTime(gate.max_s)}
            </span>
          )}
        </span>
      </div>

      <div
        ref={trackRef}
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
        <button
          type="button"
          disabled={busy !== null || !valid || !dirty}
          title={
            !valid
              ? "length outside the gate — move a handle"
              : "save the manual cut (re-render to apply)"
          }
          onClick={() => void onSave(lo, hi)}
          className={btnCls}
        >
          save trim
        </button>
        {dirty && valid && (
          <button
            type="button"
            onClick={() => {
              setLo(data.clip.effective_cut?.[0] ?? wStart);
              setHi(data.clip.effective_cut?.[1] ?? wEnd);
            }}
            className={btnCls}
          >
            <RotateCcw size={13} aria-hidden /> reset
          </button>
        )}
        <span className="text-[0.6875rem] text-ink-soft">
          saving queues nothing — re-render to bake the new cut
        </span>
      </div>
    </section>
  );
}