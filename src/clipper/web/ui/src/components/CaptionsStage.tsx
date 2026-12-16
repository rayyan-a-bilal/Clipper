/** studio-redesign S5b — Experience D: the caption studio stage.
 *
 * The caption stage inside the studio workspace (card S5b): a clip
 * player with the live caption overlay on the LEFT, a tall glass panel
 * with Presets / Font / Effects tabs on the RIGHT. Preset selection
 * (S5a library, knobs riding the editor envelope per D-S5b-2) expands
 * into a local draft; the overlay previews it instantly (uncommitted-
 * preview badge, the R3 pattern); "apply" commits through the EXISTING
 * caption mirror CARRYING ALL 20 KNOBS (standing rule — a partial body
 * would wipe the layer); "re-render" rides the existing rerender
 * mirror; the committed proof is the explicit tier-2 burn.
 *
 * Honesty rules:
 *  - the overlay is a CSS approximation of the burned captions — the
 *    truth is the render ("preview — not rendered until you apply and
 *    re-render");
 *  - D-S5b-3 / D-S5a-1: the color/bold/stroke/karaoke knobs RESOLVE
 *    but do NOT reach the burn yet — the Effects tab labels them
 *    preview-only until the engine-consumption card lands;
 *  - preset miniatures are CSS approximations with system-font
 *    fallback (the font TTFs are not served to the browser);
 *  - the pipeline renders hard cuts — there are no transitions to
 *    pick (standing M7 honesty rule);
 *  - unrendered clip → honest placeholder; the knobs stay editable.
 */
import { Camera, RefreshCw, RotateCcw } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import {
  ApiError,
  getJson,
  postApi,
  postJson,
  type UiEditorEnvelope,
  type UiStudioRegion,
} from "../lib/api";
import { K_OUTLINE, K_SHADOW, captionBody } from "../lib/captions";
import { useNotify } from "../lib/notify";
import { fmtTime } from "../lib/util";
import { CaptionOverlay } from "./CaptionOverlay";
import { VideoPreview } from "./VideoPreview";
import { GlassCard, GlassPanel, GlassTabs } from "./bits";

const btnCls =
  "glass-ctl inline-flex items-center gap-1.5 rounded-r1 border border-glass-edge bg-glass-2 glass-surface-strong px-3 py-1.5 text-xs font-medium text-ink disabled:opacity-50";

const fldCls =
  "w-full min-w-0 rounded-r1 border border-line bg-card px-2 py-1.5 text-xs text-ink";

/* -- knob definitions (the Effects tab is declarative: grouped, not
   scroll-spam — the card's risk rule) ------------------------------- */

type KnobKind = "int" | "bool" | "choice" | "color";

interface KnobDef {
  key: string;
  label: string;
  kind: KnobKind;
  min?: number;
  max?: number;
  options?: string[];
  /** Per-knob honesty note (D-S5a-1 vocabulary) for the knobs that
   * sit inside an otherwise-consumed group. */
  note?: string;
}

interface KnobGroup {
  title: string;
  /** Set for the D-S5a-1 unconsumed set — rendered as the honest
   * "preview-only" note under the group title. */
  previewOnly?: boolean;
  knobs: KnobDef[];
}

const EFFECT_GROUPS: KnobGroup[] = [
  {
    title: "colors",
    previewOnly: true,
    knobs: [
      { key: "primary", label: "sung text", kind: "color" },
      { key: "highlight", label: "unsung text", kind: "color" },
    ],
  },
  {
    title: "karaoke & weight",
    previewOnly: true,
    knobs: [
      { key: "karaoke", label: "karaoke highlight", kind: "bool" },
      { key: "bold", label: "bold", kind: "bool" },
    ],
  },
  {
    title: "stroke & depth",
    previewOnly: true,
    knobs: [
      { key: K_OUTLINE, label: "stroke width", kind: "int", min: 0, max: 8 },
      { key: K_SHADOW, label: "depth", kind: "int", min: 0, max: 8 },
    ],
  },
  {
    title: "margins",
    knobs: [
      { key: "margin_l", label: "margin left", kind: "int", min: 0, max: 400 },
      { key: "margin_r", label: "margin right", kind: "int", min: 0, max: 400 },
    ],
  },
  {
    title: "safe zone",
    knobs: [
      {
        key: "safe_top", label: "safe top", kind: "int", min: 0, max: 600,
        note: "preview-only — does not reach the burn yet",
      },
      {
        key: "safe_right", label: "safe right", kind: "int", min: 0, max: 400,
        note: "burns only as the side-margin fallback when left ≠ right",
      },
      {
        key: "safe_zone_platform", label: "safe-zone platform", kind: "choice",
        options: ["tiktok", "shorts", "reels", "none"],
        note: "preview-only — does not reach the burn yet",
      },
    ],
  },
  {
    title: "text chunking",
    knobs: [
      { key: "max_words", label: "max words / line", kind: "int", min: 1, max: 8 },
      { key: "max_line_chars", label: "max chars / line", kind: "int", min: 8, max: 40 },
      { key: "max_lines", label: "max lines", kind: "int", min: 1, max: 3 },
    ],
  },
  {
    title: "output",
    knobs: [
      { key: "enabled", label: "captions enabled", kind: "bool" },
      {
        key: "burn_in", label: "burn-in mode", kind: "choice",
        options: ["full", "captions_only", "none"],
      },
      { key: "hook_enabled", label: "hook line", kind: "bool" },
    ],
  },
];

/* -- ASS colour helpers (D-S5b-3): the mirror stores &HBBGGRR& (BGR,
   optional leading AA alpha byte); the Effects tab edits a hex swatch
   plus the raw value (empty = inherit). PURE — pinned. -------------- */

export function hexToAss(hex: string): string {
  const m = /^#?([\da-f]{6})$/i.exec(hex.trim());
  if (!m) return "";
  const h = m[1];
  return `&H${h.slice(4, 6)}${h.slice(2, 4)}${h.slice(0, 2)}&`;
}

export function assToHex(value: unknown): string {
  const m = /&H(?:[\da-f]{2})?([\da-f]{6})&?/i.exec(String(value ?? ""));
  if (!m) return "#ffffff";
  const h = m[1]; // BBGGRR
  return `#${h.slice(4, 6)}${h.slice(2, 4)}${h.slice(0, 2)}`;
}

/* -- the stage ------------------------------------------------------ */

export function CaptionsStage({
  jobId,
  regions,
  selectedClipId,
  onSelectClip,
}: {
  jobId: string;
  regions: UiStudioRegion[];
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
  const [tab, setTab] = useState("presets");
  /* the local draft: ONLY the pending edits ("" = inherit). Committed
     values live in the envelope; the effective value = edits ?? caps. */
  const [edits, setEdits] = useState<Record<string, string>>({});
  const [selPreset, setSelPreset] = useState<string | null>(null);
  const [vTime, setVTime] = useState(0);
  /* R5 pattern: cache-buster for the burned tier-2 frame */
  const [previewAt, setPreviewAt] = useState<number | null>(null);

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

  const loadEnv = useCallback(async () => {
    if (base === null) return;
    try {
      const next = await getJson<UiEditorEnvelope>(`${base}/editor`);
      setEnv(next);
      setEnvError(null);
    } catch (e) {
      setEnv(null);
      setEnvError(e instanceof ApiError ? e.message : String(e));
    }
  }, [base]);

  useEffect(() => {
    void loadEnv();
    /* a clip switch starts a clean draft (no autosave — the card) */
    setEdits({});
    setSelPreset(null);
    setPreviewAt(null);
    setVTime(0);
  }, [base, loadEnv]);

  const caps: Record<string, unknown> = env?.clip.caption_overrides ?? {};

  /** The effective draft value for a knob: pending edit first, then
   * the committed layer ("" = inherit / unset everywhere). */
  const val = useCallback(
    (key: string): string => {
      if (key in edits) return edits[key];
      const c = caps[key];
      return c === null || c === undefined ? "" : String(c);
    },
    [edits, caps],
  );

  const setEdit = (key: string, value: string) =>
    setEdits((prev) => ({ ...prev, [key]: value }));

  const dirty = Object.values(edits).some((v) => v !== "");

  /** Preset selection (D-S5b-2): the preset's knobs load as the draft;
   * keys the preset does not set keep the clip's current values on
   * commit (the carry rule — never wipes what the user kept). */
  function applyPreset(id: string, caption: Record<string, unknown> | null) {
    const next: Record<string, string> = {};
    for (const [k, v] of Object.entries(caption ?? {})) {
      next[k] = v === null || v === undefined ? "" : String(v);
    }
    setEdits(next);
    setSelPreset(id);
  }

  function resetDraft() {
    setEdits({});
    setSelPreset(null);
  }

  async function apply() {
    if (base === null || busy !== null) return;
    setBusy("caption");
    try {
      /* the standing rule: the commit CARRIES ALL 20 KNOBS — current
         values for the untouched keys (set_caption_overrides REPLACES
         the layer; a partial body would silently clear the rest). */
      const r = await postApi(
        `${base}/caption`,
        captionBody(caps, edits),
      );
      toast(r.message || "caption knobs saved", "ok");
      setEdits({});
      await loadEnv();
    } catch (e) {
      const text = e instanceof ApiError ? e.message : String(e);
      toast(text, "err");
      note(text, "err");
    } finally {
      setBusy(null);
    }
  }

  async function rerender() {
    if (base === null || busy !== null) return;
    setBusy("rerender");
    try {
      /* the EXISTING rerender mirror (Q6 semantics: a durable task
         rides the Activity dock, never in-request) */
      const r = await postApi(`${base}/rerender`, {
        relayout: "",
      });
      toast(r.message || "re-render queued — watch Activity", "ok");
      setPreviewAt(null);
    } catch (e) {
      const text = e instanceof ApiError ? e.message : String(e);
      toast(text, "err");
      note(text, "err");
    } finally {
      setBusy(null);
    }
  }

  async function burnProof() {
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

  /* overlay preview mapping (the R3 pattern): the edits override the
     committed font/size/margin in the live overlay. */
  const pvFont = val("font") || undefined;
  const pvSize = val("size") === "" ? undefined : Number(val("size"));
  const pvMargin =
    val("margin_v") === "" ? undefined : Number(val("margin_v"));

  const cut =
    env?.clip.effective_cut ??
    (env ? [env.window.start, env.window.end] : null);
  const timeOffset =
    env && cut !== null ? cut[0] - env.window.start : 0;

  return (
    <div data-role="captions-stage" className="min-w-0">
      <GlassPanel className="min-w-0 p-4 sm:p-6">
        <div className="flex min-w-0 flex-wrap items-center justify-between gap-2">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-ink-soft">
            caption studio
          </h2>
          {env !== null && (
            <span className="text-[0.6875rem] text-ink-soft">
              preview — not rendered until you apply &amp; re-render
            </span>
          )}
        </div>

        {regions.length === 0 ? (
          <p className="mt-3 text-sm text-ink-soft">
            No clips yet — the selection stage fills this stage with clip
            regions once the pipeline runs. Caption styling is per clip.
          </p>
        ) : (
          <>
            {/* clip picker (ReframeStage pattern) */}
            <div className="mt-3 flex min-w-0 flex-wrap items-end gap-3">
              <label className="flex min-w-0 flex-col gap-1 text-xs font-medium text-ink-soft">
                clip
                <select
                  value={clipId ?? ""}
                  onChange={(e) => {
                    setClipId(e.target.value);
                    onSelectClip?.(e.target.value);
                  }}
                  aria-label="clip to caption"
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
            </div>

            {envError !== null && (
              <p className="mt-3 rounded-r1 border border-err/40 bg-card p-3 text-xs text-err">
                {envError}
              </p>
            )}

            <div className="mt-4 grid min-w-0 grid-cols-1 gap-4 lg:grid-cols-2">
              {/* LEFT — the clip player with the live caption overlay */}
              <div className="min-w-0">
                {env !== null && (
                  <VideoPreview
                    videoKey={clipId ?? jobId}
                    src={env.video_url}
                    poster={env.thumbnail_url}
                    aspectRatio={
                      env.captions
                        ? `${env.captions.play_res[0]} / ${env.captions.play_res[1]}`
                        : "9 / 16"
                    }
                    rendered={env.clip.rendered}
                    placeholderLabel="not rendered yet — captions preview after the first render"
                    maxHeight="56vh"
                    onTimeUpdate={(el) => setVTime(el.currentTime)}
                  >
                    {env.captions && (
                      <CaptionOverlay
                        captions={env.captions}
                        timeOffset={timeOffset}
                        preview={{
                          font: pvFont,
                          size: pvSize,
                          marginV: pvMargin,
                          previewing: dirty,
                        }}
                      />
                    )}
                  </VideoPreview>
                )}
                <p className="mt-1.5 text-[0.6875rem] text-ink-soft">
                  The overlay is a CSS approximation of the burned
                  captions — the render is the truth. The pipeline
                  renders hard cuts; there are no caption transitions.
                  {env !== null && env.captions === null && (
                    <> No burned captions yet — the overlay appears after
                    the first render; the knobs below stay editable.</>
                  )}
                </p>
                {previewAt !== null && clipId !== null && (
                  <figure className="m-0 mt-2 min-w-0">
                    <img
                      src={`/media/jobs/${encodeURIComponent(jobId)}/clips/${encodeURIComponent(clipId)}/preview.png?t=${previewAt}`}
                      alt="burned preview frame — real ASS"
                      className="w-full max-w-xs rounded-r1 border border-line bg-panel"
                    />
                    <figcaption className="mt-1 text-[0.6875rem] text-ink-soft">
                      burned frame — the real render pipeline, tier 2
                    </figcaption>
                  </figure>
                )}
              </div>

              {/* RIGHT — the tall glass panel: Presets / Font / Effects */}
              <GlassCard className="flex min-w-0 flex-col gap-3 p-3 sm:p-4">
                <GlassTabs
                  tabs={[
                    { id: "presets", label: "Presets" },
                    { id: "font", label: "Font" },
                    { id: "effects", label: "Effects" },
                  ]}
                  active={tab}
                  onSelect={setTab}
                  label="caption styling tabs"
                />

                {tab === "presets" && (
                  <div className="min-w-0">
                    <ul
                      className="flex max-h-72 min-w-0 flex-col gap-1.5 overflow-y-auto pr-1"
                      aria-label="caption presets"
                    >
                      {env?.styles.map((s) => {
                        const cap = (s.caption ?? {}) as Record<
                          string,
                          unknown
                        >;
                        const fam =
                          typeof cap.font === "string" ? cap.font : "";
                        const size =
                          typeof cap.size === "number" ? cap.size : 64;
                        return (
                          <li key={s.id} className="min-w-0">
                            <button
                              type="button"
                              disabled={busy !== null}
                              aria-pressed={selPreset === s.id}
                              title={`load the ${s.id} knobs into the draft — apply to commit`}
                              onClick={() => applyPreset(s.id, s.caption ?? null)}
                              className={`glass-ctl w-full min-w-0 rounded-r1 border px-3 py-2 text-left ${
                                selPreset === s.id
                                  ? "border-accent bg-accent/15"
                                  : "border-glass-edge bg-glass-2"
                              }`}
                            >
                              <span
                                className="block truncate text-ink"
                                style={{
                                  fontFamily: fam
                                    ? `"${fam}", sans-serif`
                                    : undefined,
                                  fontSize: `${Math.min(
                                    1.5,
                                    Math.max(0.75, size / 64),
                                  )}rem`,
                                  fontWeight: 700,
                                }}
                              >
                                The hook line.
                              </span>
                              <span className="mt-0.5 block truncate text-[0.6875rem] text-ink-soft">
                                {s.label}
                                {selPreset === s.id ? " — draft loaded" : ""}
                              </span>
                            </button>
                          </li>
                        );
                      })}
                    </ul>
                    <p className="mt-2 text-[0.6875rem] text-ink-soft">
                      Miniatures are CSS approximations (system-font
                      fallback — the render uses the installed family).
                      Selecting loads the preset&apos;s knobs into the
                      draft; knobs it does not set keep this
                      clip&apos;s current values.
                    </p>
                  </div>
                )}

                {tab === "font" && env !== null && (
                  <div className="grid min-w-0 grid-cols-2 gap-2">
                    <label className="col-span-2">
                      <span className="mb-0.5 block text-[0.6875rem] text-ink-soft">
                        font family
                      </span>
                      <select
                        className={fldCls}
                        value={val("font")}
                        onChange={(e) => setEdit("font", e.target.value)}
                      >
                        <option value="">
                          inherit (
                          {env.captions?.styles?.Caption?.font ?? "default"})
                        </option>
                        {env.fonts.map((f) => (
                          <option key={f.family} value={f.family}>
                            {f.family}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label>
                      <span className="mb-0.5 block text-[0.6875rem] text-ink-soft">
                        size (40–160)
                      </span>
                      <input
                        type="number"
                        min={40}
                        max={160}
                        className={fldCls}
                        value={val("size")}
                        placeholder="inherit"
                        onChange={(e) => setEdit("size", e.target.value)}
                      />
                    </label>
                    <label>
                      <span className="mb-0.5 block text-[0.6875rem] text-ink-soft">
                        margin v (0–900)
                      </span>
                      <input
                        type="number"
                        min={0}
                        max={900}
                        className={fldCls}
                        value={val("margin_v")}
                        placeholder="inherit"
                        onChange={(e) => setEdit("margin_v", e.target.value)}
                      />
                    </label>
                    <p className="col-span-2 text-[0.6875rem] text-ink-soft">
                      Font + size + vertical margin preview instantly in
                      the player; everything else lives in Effects.
                    </p>
                  </div>
                )}

                {tab === "effects" && env !== null && (
                  <div className="flex min-w-0 flex-col gap-3">
                    {EFFECT_GROUPS.map((g) => (
                      <fieldset
                        key={g.title}
                        className="min-w-0 rounded-r1 border border-line p-2"
                      >
                        <legend className="px-1 text-[0.6875rem] font-medium uppercase tracking-wide text-ink-soft">
                          {g.title}
                          {g.previewOnly && (
                            <span className="ml-1 normal-case tracking-normal text-warn">
                              — preview-only, does not reach the burn yet
                            </span>
                          )}
                        </legend>
                        <div className="grid min-w-0 grid-cols-2 gap-2">
                          {g.knobs.map((k) => (
                            <label key={k.key} className="min-w-0">
                              <span className="mb-0.5 block truncate text-[0.6875rem] text-ink-soft">
                                {k.label}
                              </span>
                              {k.note && (
                                <span className="mb-0.5 block text-[0.625rem] text-warn">
                                  {k.note}
                                </span>
                              )}
                              {k.kind === "int" && (
                                <input
                                  type="number"
                                  min={k.min}
                                  max={k.max}
                                  className={fldCls}
                                  value={val(k.key)}
                                  placeholder="inherit"
                                  onChange={(e) =>
                                    setEdit(k.key, e.target.value)
                                  }
                                />
                              )}
                              {k.kind === "bool" && (
                                <select
                                  className={fldCls}
                                  value={val(k.key)}
                                  onChange={(e) =>
                                    setEdit(k.key, e.target.value)
                                  }
                                >
                                  <option value="">inherit</option>
                                  <option value="true">on</option>
                                  <option value="false">off</option>
                                </select>
                              )}
                              {k.kind === "choice" && (
                                <select
                                  className={fldCls}
                                  value={val(k.key)}
                                  onChange={(e) =>
                                    setEdit(k.key, e.target.value)
                                  }
                                >
                                  <option value="">inherit</option>
                                  {(k.options ?? []).map((o) => (
                                    <option key={o} value={o}>
                                      {o}
                                    </option>
                                  ))}
                                </select>
                              )}
                              {k.kind === "color" && (
                                <span className="flex min-w-0 items-center gap-1">
                                  <input
                                    type="color"
                                    aria-label={`${k.label} colour`}
                                    className="h-7 w-9 shrink-0 cursor-pointer rounded border border-line bg-card"
                                    value={assToHex(val(k.key))}
                                    onChange={(e) =>
                                      setEdit(k.key, hexToAss(e.target.value))
                                    }
                                  />
                                  <input
                                    type="text"
                                    className={fldCls}
                                    value={val(k.key)}
                                    placeholder="inherit"
                                    title="ASS colour — &HBBGGRR& form; empty = inherit"
                                    onChange={(e) =>
                                      setEdit(k.key, e.target.value)
                                    }
                                  />
                                </span>
                              )}
                            </label>
                          ))}
                        </div>
                      </fieldset>
                    ))}
                  </div>
                )}

                {/* the action bar — every action rides an EXISTING mirror */}
                <div className="mt-auto flex min-w-0 flex-wrap items-center gap-2 border-t border-line pt-3">
                  <button
                    type="button"
                    disabled={busy !== null || !dirty}
                    title="commit the draft — carries all 20 caption knobs"
                    onClick={() => void apply()}
                    className="glass-ctl inline-flex items-center gap-1.5 rounded-r1 border border-accent/60 bg-accent-deep px-3 py-1.5 text-xs font-semibold text-paper disabled:opacity-50"
                  >
                    apply
                  </button>
                  <button
                    type="button"
                    disabled={busy !== null || !dirty}
                    onClick={resetDraft}
                    className={btnCls}
                  >
                    <RotateCcw size={13} aria-hidden /> reset draft
                  </button>
                  <button
                    type="button"
                    disabled={busy !== null}
                    title="queue a re-render (watch Activity)"
                    onClick={() => void rerender()}
                    className={btnCls}
                  >
                    <RefreshCw size={13} aria-hidden /> re-render
                  </button>
                  <button
                    type="button"
                    disabled={busy !== null}
                    title="burn ONE real frame at the playhead — the committed proof"
                    onClick={() => void burnProof()}
                    className={btnCls}
                  >
                    <Camera size={13} aria-hidden /> burn proof @{" "}
                    {fmtTime(vTime)}
                  </button>
                </div>
                <p className="text-[0.6875rem] text-ink-soft">
                  Apply writes the clip&apos;s caption layer (all 20 knobs
                  — untouched knobs keep their current values); the burn
                  follows the next re-render. No autosave.
                </p>
              </GlassCard>
            </div>
          </>
        )}
      </GlassPanel>
    </div>
  );
}