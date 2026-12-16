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
import { Camera, RefreshCw, Crop, Users } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";

import { GlassPanel, QuietBadge } from "./bits";
import { BatchReframeSection } from "./BatchReframeSection";
import { ManualCropPanel } from "./ManualCropPanel";
import { SubjectPickPanel } from "./SubjectPickPanel";
import type {
  SubjectOverlayTrack,
  TrackingHostState,
} from "./TrackingBoundary";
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
import { queueColor } from "../lib/subjectpick";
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
  selectedClipId,
  onSelectClip,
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
  /** UX-3 (D-UX3-7): the URL clip selection — seeds/adopts when it is
   * a valid region (null/unknown = quiet fallback, zero-is-valid). */
  selectedClipId?: string | null;
  /** UX-3 (D-UX3-7): picker changes ride UP — StudioPage writes the
   * URL (the ONE selection channel, D-UX3-1). */
  onSelectClip?: (id: string) => void;
}) {
  const { toast, note } = useNotify();
  const [clipId, setClipId] = useState<string | null>(null);
  const [env, setEnv] = useState<UiEditorEnvelope | null>(null);
  const [envError, setEnvError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  /* UR-4b verdict 2 — MOUNT EXCLUSION (not visibility): exactly ONE of
     ManualCropPanel / SubjectPickPanel is mounted; the default is the
     crop editor. */
  const [mode, setMode] = useState<"adjust" | "pick">("adjust");
  /* R5 pattern: cache-buster for the burned tier-2 frame */
  const [previewAt, setPreviewAt] = useState<number | null>(null);
  /* the lifted boundary host state (UR-4b: subject boxes ride along) */
  const [hostState, setHostState] = useState<TrackingHostState | null>(null);

  /* keep a valid selection as regions change; UX-3 (D-UX3-7): the URL
     clip seeds/adopts first (invalid id falls through quietly). */
  useEffect(() => {
    if (regions.length === 0) {
      setClipId(null);
      return;
    }
    setClipId((prev) => {
      if (
        selectedClipId != null &&
        regions.some((r) => r.clip_id === selectedClipId)
      ) {
        return selectedClipId;
      }
      return prev !== null && regions.some((r) => r.clip_id === prev)
        ? prev
        : regions[0].clip_id;
    });
  }, [regions, selectedClipId]);

  const base =
    clipId !== null ? `/api/ui/clips/${encodeURIComponent(clipId)}` : null;

  /* the selected clip's studio region row (additive subject fields) */
  const region = useMemo(
    () => regions.find((r) => r.clip_id === clipId) ?? null,
    [regions, clipId],
  );
  const hasCandidates = (region?.candidates?.length ?? 0) > 0;

  /* UR-4b verdict 7 — the persisted candidates as overlay tracks: ONE
     palette (queue index = saved-selection order, else candidate
     order), boxes converted from the [t,x,y,w,h] tuples. */
  const subjectTracks = useMemo<SubjectOverlayTrack[]>(() => {
    if (region === null) return [];
    const cands = region.candidates ?? [];
    if (cands.length === 0) return [];
    const order = region.selection?.track_ids ?? [];
    return cands.map((c, i) => ({
      track_id: c.track_id,
      class_label: c.class_label,
      color: queueColor(
        order.includes(c.track_id) ? order.indexOf(c.track_id) : i,
      ),
      boxes: c.boxes.map(([t, x, y, w, h]) => ({ t, x, y, w, h })),
    }));
  }, [region]);

  /* lift the merged host state (boundary + subject boxes) */
  useEffect(() => {
    if (hostState === null) {
      onTracking(null);
      return;
    }
    onTracking(
      subjectTracks.length > 0
        ? { ...hostState, subjects: subjectTracks }
        : hostState,
    );
    /* unmount/re-run parity with the S4b lift: the boundary rests the
       moment this stage stops owning it (stage switch = unmount). */
    return () => onTracking(null);
  }, [hostState, subjectTracks, onTracking]);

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
      setHostState(null);
      return;
    }
    let alive = true;
    void (async () => {
      const next = await loadEnv();
      if (!alive) return;
      if (next === null || next === undefined) {
        setHostState(null);
        return;
      }
      const ov = next.tracking_overlay;
      if (ov !== null && ov !== undefined && ov.tracks.some((tr) => tr.boxes.length > 0)) {
        setHostState({
          overlay: ov,
          clipStart: next.clip.start,
          clipEnd: next.clip.end,
        });
      } else {
        /* zero-is-valid: no layout yet → no boundary, honestly */
        setHostState(null);
      }
    })();
    return () => {
      alive = false;
      setHostState(null);
    };
  }, [base, loadEnv]);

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
                  onSelectClip?.(e.target.value);
                  setPreviewAt(null);
                  setMode("adjust");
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

              {/* UR-4b verdict 2 — the mode toggle: MOUNT EXCLUSION,
                  exactly one editor mounted. The pick mode is disabled
                  with a concrete reason when the clip has NO persisted
                  candidates (prod today: no detector model ⇒ inert). */}
              <div
                role="group"
                aria-label="reframe mode"
                className="flex flex-wrap gap-1.5"
              >
                <button
                  type="button"
                  data-role="reframe-mode-adjust"
                  disabled={busy !== null}
                  aria-pressed={mode === "adjust"}
                  title="drag/nudge the crop window over the proxy (G5)"
                  onClick={() => setMode("adjust")}
                  className={`glass-ctl inline-flex items-center gap-1.5 rounded-pill border px-3 py-1.5 text-sm font-medium ${
                    mode === "adjust"
                      ? "border-accent bg-accent/15 text-ink"
                      : "border-glass-edge bg-glass-2 text-ink-soft"
                  }`}
                >
                  <Crop size={13} aria-hidden /> adjust crop
                </button>
                <button
                  type="button"
                  data-role="reframe-mode-pick"
                  disabled={busy !== null || !hasCandidates}
                  aria-pressed={mode === "pick"}
                  title={
                    hasCandidates
                      ? "pick which persisted subjects the crop follows (UR-4b)"
                      : "no candidate tracks persisted — the subject detector has not run for this clip"
                  }
                  onClick={() => setMode("pick")}
                  className={`glass-ctl inline-flex items-center gap-1.5 rounded-pill border px-3 py-1.5 text-sm font-medium ${
                    mode === "pick"
                      ? "border-accent bg-accent/15 text-ink"
                      : "border-glass-edge bg-glass-2 text-ink-soft"
                  }`}
                >
                  <Users size={13} aria-hidden /> pick subject
                </button>
              </div>

              {/* MOUNT EXCLUSION (verdict 2): adjust → the G5 manual
                  crop editor; pick → the UR-4b subject picker. Exactly
                  one is ever mounted. */}
              {mode === "adjust" ? (
                env !== null && (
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
                )
              ) : (
                region !== null && (
                  <SubjectPickPanel
                    jobId={jobId}
                    region={region}
                    hasProxy={hasProxy}
                    proxyUrl={proxyUrl}
                    vTime={vTime}
                    stageBusy={busy !== null}
                    onCommitted={() => {
                      setPreviewAt(null);
                      void loadEnv();
                      onMutated();
                    }}
                  />
                )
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