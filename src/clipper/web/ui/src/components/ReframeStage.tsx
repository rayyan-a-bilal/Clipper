/** studio-redesign S4b — Experience B: the reframe stage.
 *
 * The reframe panel inside the studio workspace (card S4b): a clip
 * picker, the aspect selector bound to the V0 per-clip format mirror,
 * the CSS crop preview at the chosen ratio, the tracking-boundary
 * handoff (the boundary rides the WORKSPACE player — S2 invariant:
 * stage switches never remount the player), the explicit tier-2 burn
 * proof, and the re-layout action riding the existing rerender mirror.
 *
 * CF-4 (clip-flow simplify, 2026-12-18, D-CF-4-2/3): ONE PLAYER — the
 * stage mounts NO player of its own. The workspace player (the studio
 * shell's, boundary and all) is the single surface; the manual-crop
 * and subject-pick editors portal their interactive overlay into the
 * shell's `player-editor-host` (passed down as `editorHost`). The old
 * CSS crop-approximation figure died with the one-player law — the
 * target ratio rides the aspect pills + badge, and the crop itself is
 * visible on the player (the boundary + the manual window).
 *
 * Honesty rules (card §User experience + the video-editor card):
 *  - tracking is computed OFFLINE per clip — the boundary shows the
 *    current crop track from the last layout pass; no live-tracking
 *    claim, no invented motion;
 *  - the committed proof is the real tier-2 burn (EXPLICIT button, the
 *    standing render-cost rule: never per-keystroke);
 *  - manual crop (G5, card manual-crop-2026-12-13.md): the
 *    ManualCropPanel rides this stage's control column — drag/nudge a
 *    window over the workspace player, resize its TIME extent, commit
 *    through the G4 mirror (two-phase). The layout-override knobs stay
 *    as the coarse manual-framing path in the clip editor.
 */
import { Camera, RefreshCw, ChevronRight, Crop, Users } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";

import { GlassPanel, QuietBadge } from "./bits";
import { GlassButton } from "./GlassButton";
import { BatchReframeSection } from "./BatchReframeSection";
import { ManualCropPanel } from "./ManualCropPanel";
import { SubjectPickPanel } from "./SubjectPickPanel";
import { TrimTrack } from "./TrimTrack";
import type {
  SubjectOverlayTrack,
  TrackingHostState,
} from "./TrackingBoundary";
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
  editorHost = null,
  videoDims = null,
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
  /** CF-4 (D-CF-4-3): the shell's ONE editor-overlay host (inside the
   * workspace player) — the editors portal into it; null = no player
   * (no proxy) and the panels keep their honest notes. */
  editorHost?: HTMLDivElement | null;
  /** CF-4 (D-CF-4-5): the workspace player's intrinsic dims — the
   * manual-crop cell math reads these (panel players died). */
  videoDims?: { w: number; h: number } | null;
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
  /* CF-5 (D-CF-5-2): the framing disclosure — the retired clip editor's
     coarse-knob set (the job page's StyleForm field set), collapsed by
     default. Draft state, prefilled per clip from the envelope. */
  const [framingOpen, setFramingOpen] = useState(false);
  const [framing, setFraming] = useState<Record<string, string>>({});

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

  /* lift the merged host state (boundary + subject boxes). CF-4
     (D-CF-4-4) EDGE FIX: candidates WITHOUT a region track (the
     detector found subjects but no crop track) still lift — the env's
     empty-track overlay + the clip window — so the workspace player
     shows the subject boxes the old panel player used to show. */
  useEffect(() => {
    const hasSubjects = subjectTracks.length > 0;
    const lifted =
      hostState ??
      (hasSubjects &&
      env !== null &&
      env.tracking_overlay !== null &&
      env.tracking_overlay !== undefined
        ? {
            overlay: env.tracking_overlay,
            clipStart: env.clip.start,
            clipEnd: env.clip.end,
          }
        : null);
    if (lifted === null) {
      onTracking(null);
      return;
    }
    onTracking(hasSubjects ? { ...lifted, subjects: subjectTracks } : lifted);
    /* unmount/re-run parity with the S4b lift: the boundary rests the
       moment this stage stops owning it (stage switch = unmount). */
    return () => onTracking(null);
  }, [hostState, subjectTracks, onTracking, env]);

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

  /* CF-5 (D-CF-5-2): the trim fold — the EXISTING /trim mirror; the
     saved cut lands on the next re-render (the track says so). */
  async function saveTrim(start: number, end: number) {
    if (base === null || busy !== null) return false;
    setBusy("trim");
    try {
      const r = await postJson<{ message: string }>(`${base}/trim`, {
        start: start.toFixed(2),
        end: end.toFixed(2),
      });
      toast(r.message || "trimmed — re-render to apply", "ok");
      await loadEnv();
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

  /* CF-5 (D-CF-5-2): the framing knobs fold — the EXISTING /layout
     mirror. CARRY rule (the merge law): the route merges font +
     safe-zone platform onto the clip's caption layer, so the body
     carries the clip's CURRENT font and platform even though the
     disclosure only edits font visibly (the platform field is covered
     by the caption studio's Effects knob — same caption-layer field). */
  async function saveFraming() {
    if (base === null || env === null || busy !== null) return;
    setBusy("framing");
    const caps = (env.clip.caption_overrides ?? {}) as Record<
      string,
      unknown
    >;
    try {
      const r = await postJson<{ message: string }>(`${base}/layout`, {
        style: framing.style ?? "",
        font: framing.font ?? "",
        safe_zone_platform:
          typeof caps.safe_zone_platform === "string"
            ? caps.safe_zone_platform
            : "",
        score_threshold: framing.score_threshold ?? "",
        face_follow_enabled: framing.face_follow_enabled ?? "",
      });
      toast(r.message || "style / layout saved — re-render to apply", "ok");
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

  /* CF-5 (D-CF-5-2): the framing draft seeds from the clip's committed
     layers on every envelope load (a clip switch = a clean draft; the
     post-save reload re-seeds from server truth). */
  useEffect(() => {
    if (env === null) return;
    const caps = (env.clip.caption_overrides ?? {}) as Record<
      string,
      unknown
    >;
    const layout = (env.clip.layout_overrides ?? {}) as Record<
      string,
      unknown
    >;
    setFraming({
      style: env.clip.style_id ?? "",
      font: typeof caps.font === "string" ? caps.font : "",
      score_threshold:
        typeof layout.score_threshold === "number"
          ? String(layout.score_threshold)
          : "",
      face_follow_enabled:
        layout.face_follow_enabled === undefined ||
        layout.face_follow_enabled === null
          ? ""
          : layout.face_follow_enabled
            ? "true"
            : "false",
    });
  }, [env]);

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

          {/* CF-4 (D-CF-4-2): the crop-preview figure DIED with the
              one-player law — the workspace player above IS the preview
              surface (boundary + editor overlay ride it). */}
          <div className="mt-4 flex min-w-0 flex-col gap-3">
              {/* CF-5 (D-CF-5-2): the trim fold — WHICH part of the
                  source becomes the clip (temporal shaping) comes
                  before the crop shaping. The M15 gesture law rides
                  verbatim; the playhead is the SOURCE playhead (the
                  studio player is source-only, D-UX3-5). */}
              {env !== null && clipId !== null && (
                <TrimTrack
                  key={clipId}
                  data={env}
                  busy={busy}
                  playhead={vTime}
                  onSave={(s, e) => saveTrim(s, e)}
                />
              )}

              {/* the aspect selector — commits via the V0 per-clip
                  format mirror (server message is the toast; the format
                  badge swaps instantly with the selection) */}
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
                    <GlassButton
                      key={a.id}
                      type="button"
                      variant="chip"
                      active={current === a.id}
                      aria-pressed={current === a.id}
                      disabled={busy !== null}
                      title={`save ${a.label} for this clip — re-render to apply`}
                      onClick={() => void commitFormat(a.id)}
                    >
                      {a.label}
                    </GlassButton>
                  ))}
                </div>
              </div>

              {/* UR-4b verdict 2 — the mode toggle: MOUNT EXCLUSION,
                  exactly one editor mounted. CF-3 (D-CF-3-3): the pick
                  mode is NEVER candidates-gated — a clip without a
                  candidate set opens the picker's honest state (with
                  its re-run action), never a dead grey button. */}
              <div
                role="group"
                aria-label="reframe mode"
                className="flex flex-wrap gap-1.5"
              >
                <GlassButton
                  type="button"
                  variant="chip"
                  active={mode === "adjust"}
                  data-role="reframe-mode-adjust"
                  aria-pressed={mode === "adjust"}
                  disabled={busy !== null}
                  title="drag/nudge the crop window on the workspace player (G5)"
                  onClick={() => setMode("adjust")}
                  icon={<Crop size={13} aria-hidden />}
                >
                  adjust crop
                </GlassButton>
                <GlassButton
                  type="button"
                  variant="chip"
                  active={mode === "pick"}
                  data-role="reframe-mode-pick"
                  aria-pressed={mode === "pick"}
                  disabled={busy !== null}
                  title={
                    hasCandidates
                      ? "pick which persisted subjects the crop follows (UR-4b)"
                      : "no subject candidates yet — the picker shows the honest state with a re-run action"
                  }
                  onClick={() => setMode("pick")}
                  icon={<Users size={13} aria-hidden />}
                >
                  pick subject
                </GlassButton>
              </div>

              {/* MOUNT EXCLUSION (verdict 2): adjust → the G5 manual
                  crop editor; pick → the UR-4b subject picker. Exactly
                  one is ever mounted. */}
              {mode === "adjust" ? (
                env !== null && (
                  <ManualCropPanel
                    env={env}
                    aspects={ASPECTS}
                    hasProxy={hasProxy}
                    proxyUrl={proxyUrl}
                    vTime={vTime}
                    stageBusy={busy !== null}
                    editorHost={editorHost}
                    videoDims={videoDims}
                    onCommitted={() => {
                      setPreviewAt(null);
                      void loadEnv();
                    }}
                  />
                )
              ) : (
                region !== null && (
                  <SubjectPickPanel
                    region={region}
                    hasProxy={hasProxy}
                    proxyUrl={proxyUrl}
                    vTime={vTime}
                    stageBusy={busy !== null}
                    editorHost={editorHost}
                    onRelayout={() => void relayout()}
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
                <GlassButton
                  type="button"
                  disabled={busy !== null}
                  title="queue a re-render WITH a fresh face/layout pass — watch Activity"
                  onClick={() => void relayout()}
                  icon={<RefreshCw size={13} aria-hidden />}
                >
                  re-layout &amp; re-render
                </GlassButton>
                <GlassButton
                  type="button"
                  disabled={busy !== null}
                  title="burn ONE real frame at the playhead — the committed proof (needs a non-stale render)"
                  onClick={() => void burnPreview()}
                  icon={<Camera size={13} aria-hidden />}
                >
                  burn proof @ {fmtTime(vTime)}
                </GlassButton>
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

              {/* CF-6 (D-CF-6-2): the honest detection state — the
                  clip's OWN layout truth (face_track_count /
                  gpu_fallback on the envelope). Zero-is-valid: a null
                  count (no layout artifact yet) renders NO note. */}
              {env !== null &&
                env.face_track_count !== null &&
                env.face_track_count !== undefined &&
                env.face_track_count === 0 && (
                  <p
                    data-role="reframe-zero-track-note"
                    className="m-0 min-w-0 rounded-r1 border border-line bg-paper px-3 py-2 text-xs leading-relaxed text-ink-soft"
                  >
                    No face tracking found for this clip — the crop
                    stays centered. If a face is in the footage, lower
                    the face threshold in the coarse framing below and
                    re-layout, or pick the subject manually.
                  </p>
                )}
              {env !== null && env.gpu_fallback === true && (
                <p
                  data-role="reframe-gpu-fallback-note"
                  className="m-0 min-w-0 rounded-r1 border border-line bg-paper px-3 py-2 text-xs leading-relaxed text-ink-soft"
                >
                  Tracking for this clip was computed on CPU — GPU face
                  detection failed on that run. Re-layout when the GPU
                  path is healthy for faster, GPU-accurate tracking.
                </p>
              )}

              {/* CF-5 (D-CF-5-2): the framing disclosure — the retired
                  clip editor's coarse knob set, collapsed by default
                  (the stage stays about the player; the knobs ride the
                  existing /layout mirror). */}
              <div className="min-w-0 rounded-r1 border border-line bg-paper">
                <button
                  type="button"
                  aria-expanded={framingOpen}
                  onClick={() => setFramingOpen((o) => !o)}
                  className="flex w-full items-center gap-1.5 px-3 py-2 text-xs font-medium text-ink-soft hover:text-ink"
                >
                  <ChevronRight
                    aria-hidden
                    size={13}
                    className={`transition-transform duration-150 ${framingOpen ? "rotate-90" : ""}`}
                  />
                  coarse framing (style · font · face knobs)
                </button>
                {framingOpen && env !== null && (
                  <div className="grid grid-cols-1 gap-2 border-t border-line p-3 sm:grid-cols-2">
                    <label className="min-w-0">
                      <span className="mb-0.5 block text-[0.6875rem] text-ink-soft">
                        caption style
                      </span>
                      <select
                        className="w-full min-w-0 rounded-r1 border border-line bg-card px-2 py-1.5 text-xs text-ink"
                        value={framing.style ?? ""}
                        onChange={(e) =>
                          setFraming((f) => ({ ...f, style: e.target.value }))
                        }
                      >
                        <option value="">none</option>
                        {env.styles.map((s) => (
                          <option key={s.id} value={s.id}>
                            {s.label}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label className="min-w-0">
                      <span className="mb-0.5 block text-[0.6875rem] text-ink-soft">
                        font
                      </span>
                      <select
                        className="w-full min-w-0 rounded-r1 border border-line bg-card px-2 py-1.5 text-xs text-ink"
                        value={framing.font ?? ""}
                        onChange={(e) =>
                          setFraming((f) => ({ ...f, font: e.target.value }))
                        }
                      >
                        <option value="">inherit</option>
                        {env.fonts.map((f) => (
                          <option key={f.family} value={f.family}>
                            {f.family}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label className="min-w-0">
                      <span className="mb-0.5 block text-[0.6875rem] text-ink-soft">
                        face threshold
                      </span>
                      <input
                        type="number"
                        step="0.05"
                        min="0"
                        max="1"
                        className="w-full min-w-0 rounded-r1 border border-line bg-card px-2 py-1.5 text-xs text-ink"
                        value={framing.score_threshold ?? ""}
                        placeholder="inherit"
                        onChange={(e) =>
                          setFraming((f) => ({
                            ...f,
                            score_threshold: e.target.value,
                          }))
                        }
                      />
                    </label>
                    <label className="min-w-0">
                      <span className="mb-0.5 block text-[0.6875rem] text-ink-soft">
                        face follow
                      </span>
                      <select
                        className="w-full min-w-0 rounded-r1 border border-line bg-card px-2 py-1.5 text-xs text-ink"
                        value={framing.face_follow_enabled ?? ""}
                        onChange={(e) =>
                          setFraming((f) => ({
                            ...f,
                            face_follow_enabled: e.target.value,
                          }))
                        }
                      >
                        <option value="">inherit</option>
                        <option value="true">on</option>
                        <option value="false">off</option>
                      </select>
                    </label>
                    <div className="col-span-full flex flex-wrap items-center gap-2">
                      <GlassButton
                        type="button"
                        disabled={busy !== null}
                        title="save the framing knobs — re-render to apply"
                        onClick={() => void saveFraming()}
                      >
                        save framing
                      </GlassButton>
                      <span className="text-[0.6875rem] text-ink-soft">
                        saves immediately, applies on the next re-render —
                        the safe-zone platform knob lives in the caption
                        studio
                      </span>
                    </div>
                  </div>
                )}
              </div>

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
                  re-render; the burned frame is the committed proof.
                </p>
                <p className="mt-1.5">
                  Manual crop (the drag window on the player) overrides the
                  AI crop where you set it; the coarse knobs (style, font,
                  face-follow, threshold) live in the framing disclosure
                  above.
                </p>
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