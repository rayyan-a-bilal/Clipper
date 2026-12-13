/** studio-redesign S4b — Experience B: the reframe stage.
 *
 * The reframe panel inside the studio workspace (card S4b): a clip
 * picker, the aspect selector bound to the V0 per-clip format mirror,
 * the CSS crop preview at the chosen ratio, the tracking-boundary
 * handoff (the boundary rides the WORKSPACE player — S2 invariant:
 * stage switches never remount the player), the explicit tier-2 burn
 * proof, and the re-layout action riding the existing rerender mirror.
 *
 * Honesty rules (card §User experience + the video-editor card):
 *  - tracking is computed OFFLINE per clip — this stage shows the
 *    current crop track from the last layout pass; no live-tracking
 *    claim, no invented motion;
 *  - the crop preview is a CSS approximation labelled as such — the
 *    committed proof is the real tier-2 burn (EXPLICIT button, the
 *    standing render-cost rule: never per-keystroke);
 *  - manual crop (G5, card manual-crop-2026-12-13.md): the
 *    ManualCropPanel rides this stage's control column — drag/nudge a
 *    window over a native-aspect proxy, resize its TIME extent, commit
 *    through the G4 mirror (two-phase). The layout-override knobs stay
 *    as the coarse manual-framing path in the clip editor.
 */
import { Camera, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { GlassPanel, QuietBadge } from "./bits";
import { BatchReframeSection } from "./BatchReframeSection";
import { ManualCropPanel } from "./ManualCropPanel";
import type { TrackingHostState } from "./TrackingBoundary";
import { VideoPreview } from "./VideoPreview";
import {
  ApiError,
  getJson,
  postApi,
  postJson,
  type UiEditorEnvelope,
  type UiStudioRegion,
} from "../lib/api";
import { useNotify } from "../lib/notify";
import { fmtTime } from "../lib/util";

/** The aspect selector — ids are EXACTLY the server's FormatPreset
 * vocabulary (D-S4a-1: the enum is the single source; the
 * drift-fence pin in tests/test_studio_s4b_2026_12_12.py fails if this
 * list drifts in either direction). Labels = the card's ratio chips;
 * ratio = the CSS aspect-ratio of the crop preview box. */
export const ASPECTS = [
  { id: "tiktok", label: "9:16", ratio: "9 / 16" },
  { id: "portrait45", label: "4:5", ratio: "4 / 5" },
  { id: "square", label: "1:1", ratio: "1 / 1" },
  { id: "landscape", label: "16:9", ratio: "16 / 9" },
];

const btnCls =
  "glass-ctl inline-flex items-center gap-1.5 rounded-r1 border border-glass-edge bg-glass-2 glass-surface-strong px-3 py-1.5 text-xs font-medium text-ink disabled:opacity-50";

export function ReframeStage({
  jobId,
  regions,
  hasProxy,
  proxyUrl,
  vTime,
  onTracking,
  onMutated,
}: {
  jobId: string;
  regions: UiStudioRegion[];
  hasProxy: boolean;
  proxyUrl: string | null;
  /** Source playhead on the workspace player — the burn-proof time. */
  vTime: number;
  /** Lift the selected clip's overlay so the shell can mount the
   * boundary on the workspace player (null = hide it). */
  onTracking: (state: TrackingHostState | null) => void;
  /** StudioPage's envelope refetch after a batch apply (F8). */
  onMutated: () => void;
}) {
  const { toast, note } = useNotify();
  const [clipId, setClipId] = useState<string | null>(null);
  const [env, setEnv] = useState<UiEditorEnvelope | null>(null);
  const [envError, setEnvError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  /* R5 pattern: cache-buster for the burned tier-2 frame */
  const [previewAt, setPreviewAt] = useState<number | null>(null);

  /* keep a valid selection as regions change (zero-is-valid: none) */
  useEffect(() => {
    if (regions.length === 0) {
      setClipId(null);
      return;
    }
    setClipId((prev) =>
      prev !== null && regions.some((r) => r.clip_id === prev)
        ? prev
        : regions[0].clip_id,
    );
  }, [regions]);

  const base =
    clipId !== null ? `/api/ui/clips/${encodeURIComponent(clipId)}` : null;

  const loadEnv = useCallback(async () => {
    if (base === null) return;
    try {
      const next = await getJson<UiEditorEnvelope>(`${base}/editor`);
      setEnv(next);
      setEnvError(null);
      return next;
    } catch (e) {
      setEnv(null);
      setEnvError(e instanceof ApiError ? e.message : String(e));
      return null;
    }
  }, [base]);

  /* load the selected clip's envelope + hand the overlay up; the
     cleanup clears the boundary on clip switch AND stage unmount. */
  useEffect(() => {
    if (base === null) {
      onTracking(null);
      return;
    }
    let alive = true;
    void (async () => {
      const next = await loadEnv();
      if (!alive) return;
      if (next === null || next === undefined) {
        onTracking(null);
        return;
      }
      const ov = next.tracking_overlay;
      if (ov !== null && ov !== undefined && ov.tracks.some((tr) => tr.boxes.length > 0)) {
        onTracking({
          overlay: ov,
          clipStart: next.clip.start,
          clipEnd: next.clip.end,
        });
      } else {
        /* zero-is-valid: no layout yet → no boundary, honestly */
        onTracking(null);
      }
    })();
    return () => {
      alive = false;
      onTracking(null);
    };
  }, [base, loadEnv, onTracking]);

  async function commitFormat(id: string) {
    if (base === null || busy !== null) return;
    setBusy(`format:${id}`);
    try {
      const r = await postJson<{ message: string }>(`${base}/format`, {
        format: id,
      });
      toast(r.message || "format saved", "ok");
      await loadEnv();
    } catch (e) {
      const text = e instanceof ApiError ? e.message : String(e);
      toast(text, "err");
      note(text, "err");
    } finally {
      setBusy(null);
    }
  }

  async function relayout() {
    if (base === null || busy !== null) return;
    setBusy("relayout");
    try {
      /* the EXISTING rerender mirror (form body — Q6 semantics: a
         durable task rides the Activity dock, never in-request) */
      const r = await postApi(`${base}/rerender`, { relayout: "true" });
      toast(r.message || "re-render queued — watch Activity", "ok");
      setPreviewAt(null);
      await loadEnv();
    } catch (e) {
      const text = e instanceof ApiError ? e.message : String(e);
      toast(text, "err");
      note(text, "err");
    } finally {
      setBusy(null);
    }
  }

  async function burnPreview() {
    if (base === null || busy !== null) return;
    setBusy("preview");
    try {
      const r = await postJson<{ message: string }>(`${base}/preview`, {
        at: vTime,
      });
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

  const current = env?.clip.format ?? null;
  const aspect = ASPECTS.find((a) => a.id === current) ?? null;
  const previewAspect = aspect ?? ASPECTS[0];

  return (
    <GlassPanel className="min-w-0 p-4 sm:p-6">
      <div className="flex min-w-0 flex-wrap items-center justify-between gap-2">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-ink-soft">
          reframe
        </h2>
        {current !== null && (
          <QuietBadge
            text={aspect !== null ? `${aspect.label} · ${current}` : current}
            title="the clip's current output format — re-render to apply"
          />
        )}
      </div>

      {regions.length === 0 ? (
        <p className="mt-3 text-sm text-ink-soft">
          No clips yet — the selection stage fills this stage with clip
          regions once the pipeline runs. Framing controls appear per clip.
        </p>
      ) : (
        <>
          {/* clip picker + the source → crop step indicators (the
              card's connector row; the source frame IS the workspace
              player above, boundary and all) */}
          <div className="mt-3 flex min-w-0 flex-wrap items-end gap-3">
            <label className="flex min-w-0 flex-col gap-1 text-xs font-medium text-ink-soft">
              clip
              <select
                value={clipId ?? ""}
                onChange={(e) => {
                  setClipId(e.target.value);
                  setPreviewAt(null);
                }}
                aria-label="clip to reframe"
                className="h-9 min-w-0 max-w-full rounded-r1 border border-line bg-card px-2 text-sm text-ink"
              >
                {regions.map((r) => (
                  <option key={r.clip_id} value={r.clip_id}>
                    {(r.title ?? r.clip_id) +
                      ` · ${fmtTime(r.start)}–${fmtTime(r.end)}`}
                  </option>
                ))}
              </select>
            </label>
            <div
              aria-hidden
              className="flex min-w-0 flex-1 basis-40 items-center gap-2 pb-2 text-[0.6875rem] uppercase tracking-wide text-ink-soft"
            >
              <span className="size-2 shrink-0 rounded-full bg-accent" />
              source
              <span className="h-px min-w-4 flex-1 bg-line" />
              <span className="size-2 shrink-0 rounded-full bg-ok" />
              crop
            </div>
          </div>

          {envError !== null && (
            <p className="mt-3 rounded-r1 border border-err/40 bg-card p-3 text-xs text-err">
              {envError}
            </p>
          )}

          <div className="mt-4 grid min-w-0 grid-cols-1 gap-4 lg:grid-cols-2">
            {/* RIGHT (per the card's side-by-side; the LEFT frame is the
                persistent workspace player — the boundary rides it) */}
            <figure className="m-0 min-w-0">
              {hasProxy && proxyUrl !== null ? (
                <VideoPreview
                  videoKey={`${jobId}:crop`}
                  src={proxyUrl}
                  aspectRatio={previewAspect.ratio}
                  objectFit="cover"
                  rendered
                  maxHeight="42vh"
                  placeholderLabel="no preview"
                />
              ) : (
                <div
                  className="mx-auto flex w-full flex-col items-center justify-center gap-2 rounded-r1 bg-panel text-center text-xs text-ink-soft"
                  style={{ aspectRatio: previewAspect.ratio, maxHeight: "42vh" }}
                >
                  no preview proxy yet — run the pipeline first
                </div>
              )}
              <figcaption className="mt-1.5 text-[0.6875rem] text-ink-soft">
                preview — CSS crop approximation at {previewAspect.label}; the
                committed render follows the next re-render
              </figcaption>
            </figure>

            <div className="flex min-w-0 flex-col gap-3">
              {/* the aspect selector — commits via the V0 per-clip
                  format mirror (server message is the toast; the CSS
                  preview above swaps instantly with the selection) */}
              <div>
                <p className="mb-1.5 text-[0.6875rem] uppercase tracking-wide text-ink-soft">
                  target aspect
                </p>
                <div
                  role="group"
                  aria-label="target aspect"
                  className="flex flex-wrap gap-1.5"
                >
                  {ASPECTS.map((a) => (
                    <button
                      key={a.id}
                      type="button"
                      disabled={busy !== null}
                      aria-pressed={current === a.id}
                      title={`save ${a.label} for this clip — re-render to apply`}
                      onClick={() => void commitFormat(a.id)}
                      className={`glass-ctl rounded-pill border px-3 py-1.5 text-sm font-medium ${
                        current === a.id
                          ? "border-accent bg-accent/15 text-ink"
                          : "border-glass-edge bg-glass-2 text-ink-soft"
                      }`}
                    >
                      {a.label}
                    </button>
                  ))}
                </div>
              </div>

              {/* G5 — the manual crop editor (badge + on-demand drag
                  window + time-extent strip + explicit APPLY/RESET).
                  onCommitted re-reads THIS stage's envelope (the
                  additive `manual_crop` field flips the badge from the
                  reloaded state — D-G5-1/4) and clears the burned
                  frame (a saved window makes the old proof stale). */}
              {env !== null && (
                <ManualCropPanel
                  jobId={jobId}
                  env={env}
                  aspects={ASPECTS}
                  hasProxy={hasProxy}
                  proxyUrl={proxyUrl}
                  vTime={vTime}
                  stageBusy={busy !== null}
                  onCommitted={() => {
                    setPreviewAt(null);
                    void loadEnv();
                  }}
                />
              )}

              {/* the actions — both ride EXISTING mirrors */}
              <div className="flex min-w-0 flex-wrap gap-2">
                <button
                  type="button"
                  disabled={busy !== null}
                  title="queue a re-render WITH a fresh face/layout pass — watch Activity"
                  onClick={() => void relayout()}
                  className={btnCls}
                >
                  <RefreshCw size={13} aria-hidden /> re-layout &amp; re-render
                </button>
                <button
                  type="button"
                  disabled={busy !== null}
                  title="burn ONE real frame at the playhead — the committed proof (needs a non-stale render)"
                  onClick={() => void burnPreview()}
                  className={btnCls}
                >
                  <Camera size={13} aria-hidden /> burn proof @{" "}
                  {fmtTime(vTime)}
                </button>
              </div>

              {/* the burned tier-2 frame — the committed proof */}
              {previewAt !== null && clipId !== null && (
                <figure className="m-0 min-w-0">
                  <img
                    src={`/media/jobs/${encodeURIComponent(jobId)}/clips/${encodeURIComponent(clipId)}/preview.png?t=${previewAt}`}
                    alt="burned preview frame — the committed crop"
                    className="w-full max-w-sm rounded-r1 border border-line bg-panel"
                  />
                  <figcaption className="mt-1 text-[0.6875rem] text-ink-soft">
                    burned frame — the real render pipeline, tier 2
                  </figcaption>
                </figure>
              )}

              {/* the card's honest copy */}
              <div className="rounded-r1 border border-line bg-paper p-3 text-xs leading-relaxed text-ink-soft">
                <p>
                  Tracking is computed offline per clip — this preview shows
                  the current crop track from the last layout pass. The green
                  boundary rides the player above, while the playhead is
                  inside the selected clip&apos;s window.
                </p>
                <p className="mt-1.5">
                  Format changes save immediately but apply on the next
                  re-render; the burned frame above is the committed proof.
                </p>
                <p className="mt-1.5">
                  Manual crop (the drag window above) overrides the AI crop
                  where you set it; coarse framing knobs (forced layout,
                  face-follow) live in the clip editor —{" "}
                  <a
                    href={`#/clip/${encodeURIComponent(clipId ?? "")}`}
                    className="font-medium text-ink underline hover:text-accent-deep"
                  >
                    open the clip editor
                  </a>
                  .
                </p>
              </div>
            </div>
          </div>
        </>
      )}

      {/* F8 — batch layout updates across the clips (two-phase over the
          EXISTING per-clip mirrors; the section stands down with an
          honest note on a stale envelope) */}
      {regions.length > 0 && (
        <BatchReframeSection
          regions={regions}
          aspects={ASPECTS}
          onMutated={onMutated}
        />
      )}
    </GlassPanel>
  );
}