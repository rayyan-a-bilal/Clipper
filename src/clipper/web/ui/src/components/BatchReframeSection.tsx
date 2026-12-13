/** product-refinement F8 — Reframe: batch layout updates (card §F8,
 * D-F8-1…4).
 *
 * Multi-select clips on the studio's reframe stage and apply format /
 * style-preset / layout-knob changes to N clips through the EXISTING
 * per-clip mirrors — `POST /api/ui/clips/{id}/format` (format-only
 * changes) and `POST /api/ui/clips/{id}/layout` (style/layout changes,
 * CARRYING each clip's current font/platform/style so nothing the user
 * did not touch is wiped — the layer-replacement trap, D-F8-2).
 *
 * Two-phase discipline (the BatchApplyPanel precedent, D-F8-3):
 *  1. PHASE 1 "Preview changes" — `computeBatchPlan` is a PURE client
 *     function: zero network, zero writes. It resolves every selected
 *     clip's before/after and lists only changed rows.
 *  2. PHASE 2 "APPLY TO N CLIP(S)" — explicit confirm; a SEQUENTIAL
 *     per-clip loop (every mirror takes the worker lock — parallel
 *     calls would 409 each other). Each clip is its own request with
 *     its own catch: one clip's 404/409/422 never stops the rest and
 *     every result row shows the server's verbatim message (D-F8-4).
 *
 * There is NO batch undo here — these mirrors have none (m9-13's
 * one-step undo belongs to the job-page batch lane); the panel says so
 * and points at re-applying the previous values instead.
 *
 * Keep-current-per-clip default: an untouched knob/style carries that
 * clip's CURRENT value, so a batch never clears what the user did not
 * touch (the job-page BatchApplyPanel keeps the inherit/clear semantics
 * for power users). */
import { Layers } from "lucide-react";
import { useEffect, useState } from "react";

import {
  ApiError,
  getJson,
  postApi,
  postJson,
  type UiStudioRegion,
} from "../lib/api";
import { useNotify } from "../lib/notify";

/** The aspect options — the SAME FormatPreset vocabulary the single-clip
 * selector uses (passed in as a prop; the S4b drift fence owns the list). */
export interface BatchAspect {
  id: string;
  label: string;
}

export interface BatchLayoutLayer {
  score_threshold: number | null;
  face_follow_enabled: boolean | null;
  follow_persistence_min: number | null;
}

export interface BatchPanelState {
  /** "keep" or a FormatPreset id. */
  fmt: string;
  /** "keep" or a style preset id. */
  stylePick: string;
  /** "" = keep each clip's current value; otherwise the new value. */
  knobs: {
    score_threshold: string;
    face_follow_enabled: string;
    follow_persistence_min: string;
  };
}

export interface BatchClipChange {
  field: string;
  before: string;
  after: string;
}

export interface BatchClipPlan {
  clip: UiStudioRegion;
  changes: BatchClipChange[];
  /** The resolved target values for the request (keep-current applied). */
  format: string | null;
  formatChanged: boolean;
  style: string | null;
  layout: BatchLayoutLayer;
  /** style or a knob differs → the request must ride /layout. */
  layoutTouched: boolean;
}

const KEEP = "keep";

function show(v: unknown): string {
  if (v === null || v === undefined) return "(inherit)";
  if (typeof v === "boolean") return v ? "true" : "false";
  return String(v);
}

/** The PURE preview computation (D-F8-3) — no fetch, no POST helper, no
 * await: phase 1 changes nothing anywhere. Only clips with ≥1 resolved
 * change appear in the result. */
export function computeBatchPlan(
  regions: UiStudioRegion[],
  selected: string[],
  panel: BatchPanelState,
  carryOk: boolean,
): BatchClipPlan[] {
  const byId = new Map(regions.map((r) => [r.clip_id, r]));
  const out: BatchClipPlan[] = [];
  for (const id of selected) {
    const region = byId.get(id);
    if (region === undefined) continue;
    const cur = region.layout_overrides ?? {
      score_threshold: null,
      face_follow_enabled: null,
      follow_persistence_min: null,
    };
    const changes: BatchClipChange[] = [];

    const formatChanged = panel.fmt !== KEEP && panel.fmt !== region.format;
    if (formatChanged) {
      changes.push({
        field: "format",
        before: show(region.format),
        after: panel.fmt,
      });
    }

    const style = carryOk
      ? panel.stylePick !== KEEP
        ? panel.stylePick
        : (region.style_id ?? null)
      : null;
    const styleChanged = carryOk && panel.stylePick !== KEEP &&
      panel.stylePick !== (region.style_id ?? null);
    if (styleChanged) {
      changes.push({
        field: "style",
        before: show(region.style_id),
        after: panel.stylePick,
      });
    }

    const num = (raw: string, curVal: number | null): number | null =>
      raw.trim() === "" ? curVal : Number(raw);
    const bool = (raw: string, curVal: boolean | null): boolean | null =>
      raw === "" ? curVal : raw === "true";

    const layout: BatchLayoutLayer = carryOk
      ? {
          score_threshold: num(panel.knobs.score_threshold, cur.score_threshold),
          face_follow_enabled: bool(
            panel.knobs.face_follow_enabled,
            cur.face_follow_enabled,
          ),
          follow_persistence_min: num(
            panel.knobs.follow_persistence_min,
            cur.follow_persistence_min,
          ),
        }
      : {
          score_threshold: cur.score_threshold,
          face_follow_enabled: cur.face_follow_enabled,
          follow_persistence_min: cur.follow_persistence_min,
        };
    if (carryOk) {
      const knobRows: Array<[string, number | boolean | null, number | boolean | null]> = [
        ["score_threshold", cur.score_threshold, layout.score_threshold],
        ["face_follow_enabled", cur.face_follow_enabled, layout.face_follow_enabled],
        ["follow_persistence_min", cur.follow_persistence_min, layout.follow_persistence_min],
      ];
      for (const [field, before, after] of knobRows) {
        if (before !== after) {
          changes.push({ field: `layout.${field}`, before: show(before), after: show(after) });
        }
      }
    }

    const layoutTouched = carryOk && (styleChanged ||
      layout.score_threshold !== cur.score_threshold ||
      layout.face_follow_enabled !== cur.face_follow_enabled ||
      layout.follow_persistence_min !== cur.follow_persistence_min);

    if (changes.length > 0) {
      out.push({
        clip: region,
        changes,
        format: formatChanged ? panel.fmt : (region.format ?? null),
        formatChanged,
        style,
        layout,
        layoutTouched,
      });
    }
  }
  return out;
}

const btnCls =
  "glass-ctl inline-flex items-center gap-1.5 rounded-r1 border border-glass-edge bg-glass-2 glass-surface-strong px-3 py-1.5 text-xs font-medium text-ink disabled:opacity-50";
const selectCls =
  "h-9 min-w-0 max-w-full rounded-r1 border border-line bg-card px-2 text-sm text-ink";
const labelCls =
  "mb-0.5 block text-[0.625rem] font-semibold uppercase tracking-wide text-ink-soft";

export function BatchReframeSection({
  regions,
  aspects,
  onMutated,
}: {
  regions: UiStudioRegion[];
  aspects: BatchAspect[];
  /** StudioPage's envelope refetch — the region badges update after
   * an apply (the ExportStage onMutated precedent). */
  onMutated: () => void;
}) {
  const { toast } = useNotify();
  const [selected, setSelected] = useState<string[]>([]);
  const [panel, setPanel] = useState<BatchPanelState>({
    fmt: KEEP,
    stylePick: KEEP,
    knobs: {
      score_threshold: "",
      face_follow_enabled: "",
      follow_persistence_min: "",
    },
  });
  const [styles, setStyles] = useState<Array<{ id: string; label: string }>>([]);
  const [stylesNote, setStylesNote] = useState<string | null>(null);
  const [plan, setPlan] = useState<BatchClipPlan[] | null>(null);
  const [results, setResults] = useState<
    Array<{ clip_id: string; ok: boolean; message: string }> | null
  >(null);
  const [busy, setBusy] = useState(false);

  /* the style inventory — the EXISTING read-only GET (zero new
     endpoints); a failure degrades to keep-only + an honest note. */
  useEffect(() => {
    let alive = true;
    void (async () => {
      try {
        const r = await getJson<{ styles: Array<{ id: string; label: string }> }>(
          "/api/styles",
        );
        if (alive) setStyles(r.styles);
      } catch (e) {
        if (alive)
          setStylesNote(
            e instanceof ApiError ? e.message : "style inventory unavailable",
          );
      }
    })();
    return () => {
      alive = false;
    };
  }, []);

  /* D-F8-2 degradation: the carry fields are additive — a stale server
     that lacks them gets an honest note, never a silent wipe. Format
     ships since S4a; without it the whole section stands down. */
  const formatOk =
    regions.length > 0 && regions.every((r) => r.format !== undefined);
  const carryOk =
    formatOk &&
    regions.every(
      (r) =>
        r.style_id !== undefined &&
        r.font !== undefined &&
        r.safe_zone_platform !== undefined &&
        r.layout_overrides !== undefined,
    );

  const changedCount = plan === null ? 0 : plan.length;

  function toggle(id: string) {
    setResults(null);
    setSelected((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id],
    );
  }

  function preview() {
    setResults(null);
    setPlan(computeBatchPlan(regions, selected, panel, carryOk));
  }

  /** The phase-2 loop (D-F8-4): sequential, per-clip, honest partial
   * failures — every clip's error is caught into its result row and
   * the loop continues. */
  async function applyAll() {
    if (plan === null) return;
    setBusy(true);
    const rows: Array<{ clip_id: string; ok: boolean; message: string }> = [];
    for (const item of plan) {
      const id = item.clip.clip_id;
      const base = `/api/ui/clips/${encodeURIComponent(id)}`;
      try {
        if (item.layoutTouched) {
          /* the layout mirror REPLACES style + the font/platform
             caption merge + the layout layer — carry everything the
             user did not touch (D-F8-2). */
          const body: Record<string, string> = {
            "style": item.style ?? "",
            "font": item.clip.font ?? "",
            "safe_zone_platform": item.clip.safe_zone_platform ?? "",
          };
          if (item.layout.score_threshold !== null)
            body.score_threshold = String(item.layout.score_threshold);
          if (item.layout.face_follow_enabled !== null)
            body.face_follow_enabled = item.layout.face_follow_enabled
              ? "true"
              : "false";
          if (item.layout.follow_persistence_min !== null)
            body.follow_persistence_min = String(
              item.layout.follow_persistence_min,
            );
          if (item.formatChanged && item.format !== null)
            body.format = item.format;
          const r = await postApi(`${base}/layout`, body);
          rows.push({ clip_id: id, ok: true, message: r.message || "saved" });
        } else {
          /* format-only change — the DEDICATED mirror; the caption
             layer is never touched. */
          const r = await postJson<{ message?: string }>(`${base}/format`, {
            format: item.format,
          });
          rows.push({ clip_id: id, ok: true, message: r.message || "saved" });
        }
      } catch (e) {
        rows.push({
          clip_id: id,
          ok: false,
          message: e instanceof ApiError ? e.message : String(e),
        });
      }
    }
    setResults(rows);
    setBusy(false);
    const failed = rows.filter((r) => !r.ok).length;
    toast(
      failed === 0
        ? `${rows.length} clip${rows.length === 1 ? "" : "s"} updated`
        : `${rows.length - failed} updated · ${failed} failed — see rows`,
      failed === 0 ? "ok" : "err",
    );
    onMutated();
  }

  if (!formatOk) {
    return (
      <section
        data-role="reframe-batch"
        aria-label="batch reframe"
        className="mt-4 rounded-r1 border border-line bg-card p-3 sm:p-4"
      >
        <p className="text-xs text-ink-soft">
          Batch updates need each clip&apos;s current format — this
          server&apos;s studio envelope does not carry it yet.
        </p>
      </section>
    );
  }

  return (
    <section
      data-role="reframe-batch"
      aria-label="batch reframe"
      className="mt-4 min-w-0 rounded-r1 border border-line bg-card p-3 sm:p-4"
    >
      <div className="flex min-w-0 flex-wrap items-center justify-between gap-2">
        <h3 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-ink-soft">
          <Layers size={14} aria-hidden />
          batch updates
          <span className="font-normal normal-case">
            {selected.length === 0
              ? "select clips below"
              : `→ ${selected.length} selected`}
          </span>
        </h3>
        <div className="flex gap-1.5">
          <button
            type="button"
            className={btnCls}
            disabled={busy}
            onClick={() => {
              setResults(null);
              setSelected(regions.map((r) => r.clip_id));
            }}
          >
            select all
          </button>
          <button
            type="button"
            className={btnCls}
            disabled={busy}
            onClick={() => {
              setResults(null);
              setSelected([]);
            }}
          >
            none
          </button>
        </div>
      </div>

      {/* the multi-select list */}
      <div
        data-role="reframe-batch-clips"
        className="mt-3 grid min-w-0 grid-cols-1 gap-1.5 sm:grid-cols-2"
      >
        {regions.map((r) => (
          <label
            key={r.clip_id}
            className="flex min-w-0 cursor-pointer items-center gap-2 rounded-r1 border border-line bg-paper px-2 py-1.5 text-xs"
          >
            <input
              type="checkbox"
              data-role="reframe-batch-clip"
              checked={selected.includes(r.clip_id)}
              onChange={() => toggle(r.clip_id)}
              className="size-3.5 shrink-0"
            />
            <span className="min-w-0 flex-1 truncate" title={r.title ?? r.clip_id}>
              {(r.title ?? r.clip_id) +
                (r.format !== undefined && r.format !== null
                  ? ` · ${r.format}`
                  : "")}
            </span>
            <span className="shrink-0 font-mono text-[0.625rem] text-ink-soft">
              {r.clip_id.slice(-12)}
            </span>
          </label>
        ))}
      </div>

      {/* the panel knobs — format always; style/layout only when the
          carry fields exist (D-F8-2 honest degradation) */}
      <div className="mt-3 grid min-w-0 grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
        <label className="block min-w-0">
          <span className={labelCls}>target format</span>
          <select
            value={panel.fmt}
            disabled={busy}
            onChange={(e) =>
              setPanel((p) => ({ ...p, fmt: e.target.value }))
            }
            className={selectCls}
          >
            <option value={KEEP}>keep current (per clip)</option>
            {aspects.map((a) => (
              <option key={a.id} value={a.id}>
                {a.label} · {a.id}
              </option>
            ))}
          </select>
        </label>
        {carryOk && (
          <>
            <label className="block min-w-0">
              <span className={labelCls}>style preset</span>
              <select
                value={panel.stylePick}
                disabled={busy || stylesNote !== null}
                onChange={(e) =>
                  setPanel((p) => ({ ...p, stylePick: e.target.value }))
                }
                className={selectCls}
              >
                <option value={KEEP}>keep current (per clip)</option>
                {styles.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.label} ({s.id})
                  </option>
                ))}
              </select>
              {stylesNote !== null && (
                <span className="mt-0.5 block text-[0.625rem] text-err">
                  {stylesNote} — style batch unavailable
                </span>
              )}
            </label>
            <label className="block min-w-0">
              <span className={labelCls}>face follow</span>
              <select
                value={panel.knobs.face_follow_enabled}
                disabled={busy}
                onChange={(e) =>
                  setPanel((p) => ({
                    ...p,
                    knobs: { ...p.knobs, face_follow_enabled: e.target.value },
                  }))
                }
                className={selectCls}
              >
                <option value="">keep current (per clip)</option>
                <option value="true">true</option>
                <option value="false">false</option>
              </select>
            </label>
            <label className="block min-w-0">
              <span className={labelCls}>score threshold</span>
              <input
                type="number"
                step="0.05"
                min="0.1"
                max="0.95"
                placeholder="keep current (per clip)"
                value={panel.knobs.score_threshold}
                disabled={busy}
                onChange={(e) =>
                  setPanel((p) => ({
                    ...p,
                    knobs: { ...p.knobs, score_threshold: e.target.value },
                  }))
                }
                className={selectCls}
              />
            </label>
            <label className="block min-w-0">
              <span className={labelCls}>follow persistence (min)</span>
              <input
                type="number"
                step="0.05"
                min="0"
                max="1"
                placeholder="keep current (per clip)"
                value={panel.knobs.follow_persistence_min}
                disabled={busy}
                onChange={(e) =>
                  setPanel((p) => ({
                    ...p,
                    knobs: {
                      ...p.knobs,
                      follow_persistence_min: e.target.value,
                    },
                  }))
                }
                className={selectCls}
              />
            </label>
          </>
        )}
      </div>

      {!carryOk && (
        <p className="mt-2 text-[0.6875rem] text-ink-soft">
          This server&apos;s studio envelope predates the batch carry
          fields — style/layout batching is unavailable; format batching
          still works.
        </p>
      )}

      {/* honest copy (D-F8-4): partial failures, re-render, no undo */}
      <p className="mt-2 text-[0.6875rem] leading-relaxed text-ink-soft">
        Preview resolves the exact change per clip (nothing is written).
        Apply sends one request per clip — a failure on one clip never
        stops the rest, and every result row shows the server&apos;s
        answer. Changes save per clip and apply on the next re-render.
        There is no batch undo here: to revert, re-apply the previous
        values.
      </p>

      <div className="mt-3 flex min-w-0 flex-wrap items-center gap-2">
        <button
          type="button"
          data-role="reframe-batch-preview"
          disabled={busy || selected.length === 0}
          onClick={preview}
          className="inline-flex items-center gap-1.5 rounded-r1 border border-accent/50 bg-accent-deep px-3 py-1.5 text-xs font-semibold text-paper hover:opacity-90 disabled:opacity-50"
        >
          Preview changes
        </button>
        {plan !== null && (
          <button
            type="button"
            data-role="reframe-batch-apply"
            disabled={busy || plan === null || changedCount === 0}
            title={
              changedCount === 0
                ? "no resolved changes for this selection"
                : "one request per clip — explicit confirm"
            }
            onClick={() => void applyAll()}
            className="inline-flex items-center gap-1.5 rounded-r1 border border-warn/50 bg-card px-3 py-1.5 text-xs font-semibold text-ink hover:border-warn disabled:opacity-50"
          >
            APPLY TO {changedCount} CLIP{changedCount === 1 ? "" : "S"} —
            explicit confirm
          </button>
        )}
      </div>

      {/* phase 1 — the resolved preview (zero writes) */}
      {plan !== null && (
        <div data-role="reframe-batch-plan" className="mt-3 flex flex-col gap-2">
          {changedCount === 0 ? (
            <p className="text-xs text-ok">
              No resolved changes for this selection — nothing to apply.
            </p>
          ) : (
            plan.map((item) => (
              <div
                key={item.clip.clip_id}
                className="min-w-0 rounded-r1 border border-line bg-paper p-2"
              >
                <p className="mb-1 font-mono text-[0.6875rem] text-ink-soft">
                  {item.clip.clip_id}
                </p>
                <table className="w-full text-xs">
                  <thead>
                    <tr className="border-b border-line text-left text-[0.625rem] uppercase tracking-wide text-ink-soft">
                      <th className="py-1 pr-2 font-semibold">field</th>
                      <th className="py-1 pr-2 font-semibold">before</th>
                      <th className="py-1 font-semibold">after</th>
                    </tr>
                  </thead>
                  <tbody>
                    {item.changes.map((c) => (
                      <tr
                        key={c.field}
                        className="border-b border-line/60 last:border-0"
                      >
                        <td className="py-1 pr-2 font-mono text-[0.6875rem]">
                          {c.field}
                        </td>
                        <td className="py-1 pr-2 tabular-nums">{c.before}</td>
                        <td className="py-1 tabular-nums">{c.after}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ))
          )}
        </div>
      )}

      {/* phase 2 — per-clip result rows + the honest summary */}
      {results !== null && (
        <div data-role="reframe-batch-results" className="mt-3 flex flex-col gap-1">
          {results.map((row) => (
            <p
              key={row.clip_id}
              className={`min-w-0 truncate font-mono text-[0.6875rem] ${
                row.ok ? "text-ok" : "text-err"
              }`}
              title={row.message}
            >
              {row.ok ? "✓" : "✕"} {row.clip_id} — {row.message}
            </p>
          ))}
          <p data-role="reframe-batch-summary" className="mt-1 text-xs text-ink-soft">
            {results.filter((r) => r.ok).length} updated ·{" "}
            {results.filter((r) => !r.ok).length} failed
          </p>
        </div>
      )}
    </section>
  );
}
