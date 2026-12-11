/** R5 — the batch editor (card ui-react-2026-12-10): the SPA twin of the
 * classic style inspector's batch workflow (mutations.js buildBatch +
 * partials/batchinspector.html + batch_diff.html).
 *
 * Two-phase discipline (m9-13, byte-for-byte the classic contract):
 *  1. PHASE 1 "preview diff" — ZERO state change: the server resolves
 *     every knob's before/after + winning layer per clip and we render
 *     the diff table. The preview is NOT an apply.
 *  2. PHASE 2 "APPLY TO N CLIP(S)" — explicit confirm; the server
 *     writes the one-step undo snapshot FIRST, then the plans.
 * The undo button restores the exact before-state (one step only).
 *
 * Empty knobs are INHERIT (omitted from the JSON body entirely) — the
 * server's `caption`/`layout` objects only carry what was touched. */
import { Layers, Undo2 } from "lucide-react";
import { useMemo, useState } from "react";
import {
  BATCH_GROUPS,
  postJson,
  type BatchKnob,
  type UiBatchClipDiff,
  type UiBatchDiffResult,
  type UiBatchKeyDiff,
  type UiBatchResult,
} from "../lib/api";
import { useNotify } from "../lib/notify";

const inputCls =
  "w-full rounded border border-line bg-paper px-2 py-1 text-sm text-ink placeholder:text-ink-soft/60";
const labelCls =
  "mb-0.5 block text-[0.625rem] font-semibold uppercase tracking-wide text-ink-soft";

type KnobValue = string; // every control is a string; "" = inherit

export function BatchApplyPanel({
  jobId,
  clipIds,
  styles,
  fonts,
  onDone,
}: {
  jobId: string;
  clipIds: string[];
  styles: Array<{ id: string; label: string }>;
  fonts: Array<{ family: string; file: string }>;
  onDone: () => void;
}) {
  const { toast } = useNotify();
  const [values, setValues] = useState<Record<string, KnobValue>>({});
  const [diff, setDiff] = useState<UiBatchClipDiff[] | null>(null);
  const [busy, setBusy] = useState<"diff" | "apply" | "undo" | null>(null);

  const optionsFor = useMemo(() => {
    const map: Record<string, string[]> = {};
    for (const g of BATCH_GROUPS)
      for (const k of g.knobs) {
        if (k.kind !== "choice") continue;
        if (k.key === "style") map[k.key] = styles.map((s) => s.id);
        else if (k.key === "font") map[k.key] = fonts.map((f) => f.family);
        else if (k.key === "safe_zone_platform") map[k.key] = k.options;
      }
    return map;
  }, [styles, fonts]);

  /** Build the JSON body: only non-empty knobs, split caption vs layout
   * (the server flattens INTO the classic coercion — one validation). */
  function buildBody(confirm: boolean): Record<string, unknown> {
    const caption: Record<string, string> = {};
    const layout: Record<string, string> = {};
    let style: string | null = null;
    for (const g of BATCH_GROUPS)
      for (const k of g.knobs) {
        const v = (values[k.key] ?? "").trim();
        if (v === "") continue;
        if (k.key === "style") {
          style = v;
          continue;
        }
        (g.layout ? layout : caption)[k.key] = v;
      }
    const body: Record<string, unknown> = { clip_ids: clipIds, caption };
    if (style !== null) body.style = style;
    if (Object.keys(layout).length > 0) body.layout = layout;
    if (confirm) body.confirm = true;
    return body;
  }

  const changedAny =
    diff !== null &&
    diff.some(
      (c) =>
        c.style.changed ||
        Object.values(c.caption).some((d) => d.changed) ||
        Object.values(c.layout).some((d) => d.changed),
    );

  async function act(kind: "diff" | "apply" | "undo") {
    setBusy(kind);
    try {
      if (kind === "diff") {
        const r = await postJson<UiBatchDiffResult>(
          `/api/ui/jobs/${encodeURIComponent(jobId)}/batch-apply`,
          buildBody(false),
        );
        setDiff(r.diff.clips);
      } else if (kind === "apply") {
        const r = await postJson<UiBatchResult>(
          `/api/ui/jobs/${encodeURIComponent(jobId)}/batch-apply/confirm`,
          buildBody(true),
        );
        toast(r.message || "batch applied", "ok");
        setDiff(null);
        setValues({});
        onDone();
      } else {
        const r = await postJson<UiBatchResult>(
          `/api/ui/jobs/${encodeURIComponent(jobId)}/undo`,
          {},
        );
        toast(r.message || "undone", "ok");
        setDiff(null);
        onDone();
      }
    } catch (e) {
      toast(e instanceof Error ? e.message : "batch action failed", "err");
    } finally {
      setBusy(null);
    }
  }

  const n = clipIds.length;

  return (
    <section aria-label="batch apply" className="rounded border border-line bg-card p-4">
      <h2 className="mb-1 flex items-center gap-2 text-sm font-semibold text-ink">
        <Layers size={15} aria-hidden className="text-accent-deep" />
        Batch apply
        <span className="text-xs font-normal text-ink-soft">
          {n === 0
            ? "select clips on the cards above"
            : `→ ${n} clip${n === 1 ? "" : "s"} selected`}
        </span>
      </h2>
      <p className="mb-3 text-xs text-ink-soft">
        Phase 1 previews the exact per-clip diff (zero state change); apply
        writes the one-step undo snapshot first, then the plans. Empty knobs
        inherit the layer below.
      </p>

      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
        {BATCH_GROUPS.map((g) => (
          <details
            key={g.title}
            open={g.title === "Preset & typography"}
            className="rounded border border-line bg-paper p-2"
          >
            <summary className="cursor-pointer text-[0.6875rem] font-semibold uppercase tracking-wide text-ink-soft">
              {g.title}
            </summary>
            <div className="mt-2 grid grid-cols-2 gap-2">
              {g.knobs.map((k) => (
                <KnobControl
                  key={k.key}
                  knob={k}
                  options={optionsFor[k.key] ?? (k.kind === "choice" ? k.options : [])}
                  value={values[k.key] ?? ""}
                  onChange={(v) => setValues((prev) => ({ ...prev, [k.key]: v }))}
                />
              ))}
            </div>
          </details>
        ))}
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <button
          type="button"
          disabled={n === 0 || busy !== null}
          onClick={() => void act("diff")}
          className="inline-flex items-center gap-1.5 rounded border border-accent/50 bg-accent-deep px-3 py-1.5 text-xs font-semibold text-paper hover:opacity-90 disabled:opacity-50"
        >
          Preview diff
        </button>
        {diff !== null && (
          <button
            type="button"
            disabled={!changedAny || busy !== null}
            title={
              changedAny
                ? "writes the undo snapshot first, then the plans"
                : "no resolved-value changes for this selection"
            }
            onClick={() => void act("apply")}
            className="inline-flex items-center gap-1.5 rounded border border-warn/50 bg-card px-3 py-1.5 text-xs font-semibold text-ink hover:border-warn disabled:opacity-50"
          >
            APPLY TO {diff.length} CLIP{diff.length === 1 ? "" : "S"} — explicit confirm
          </button>
        )}
        <button
          type="button"
          disabled={busy !== null}
          title="restore the exact before-state of the last batch apply (one step)"
          onClick={() => void act("undo")}
          className="ml-auto inline-flex items-center gap-1.5 rounded border border-line bg-card px-3 py-1.5 text-xs font-semibold text-ink-soft hover:border-accent/40 disabled:opacity-50"
        >
          <Undo2 size={13} aria-hidden /> Undo last batch (one step)
        </button>
      </div>

      {diff !== null && (
        <div className="mt-3 flex flex-col gap-3">
          {changedAny ? (
            diff
              .filter(
                (c) =>
                  c.style.changed ||
                  Object.values(c.caption).some((d) => d.changed) ||
                  Object.values(c.layout).some((d) => d.changed),
              )
              .map((c) => <DiffCard key={c.clip_id} clip={c} />)
          ) : (
            <p className="text-xs text-ok">
              No resolved-value changes for this selection — nothing to apply.
            </p>
          )}
        </div>
      )}
    </section>
  );
}

function KnobControl({
  knob,
  options,
  value,
  onChange,
}: {
  knob: BatchKnob;
  options: string[];
  value: string;
  onChange: (v: string) => void;
}) {
  const placeholder = knob.kind === "bool" ? "" : "inherit";
  return (
    <label className="block min-w-0">
      <span className={labelCls}>{knob.label}</span>
      {knob.kind === "bool" ? (
        <select
          value={value}
          onChange={(e) => onChange(e.target.value)}
          className={inputCls}
        >
          <option value="">inherit</option>
          <option value="true">true</option>
          <option value="false">false</option>
        </select>
      ) : knob.kind === "choice" ? (
        <select
          value={value}
          onChange={(e) => onChange(e.target.value)}
          className={inputCls}
        >
          <option value="">{placeholder}</option>
          {options.map((o) => (
            <option key={o} value={o}>
              {o}
            </option>
          ))}
        </select>
      ) : (
        <input
          type={knob.kind === "num" ? "number" : "text"}
          min={knob.kind === "num" ? knob.min : undefined}
          max={knob.kind === "num" ? knob.max : undefined}
          step={knob.kind === "num" ? (knob.step ?? 1) : undefined}
          placeholder={placeholder}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          className={inputCls}
        />
      )}
    </label>
  );
}

function show(v: unknown): string {
  if (v === null || v === undefined) return "(inherit)";
  if (typeof v === "boolean") return v ? "true" : "false";
  return String(v);
}

function DiffCard({ clip }: { clip: UiBatchClipDiff }) {
  const rows: Array<[string, UiBatchKeyDiff]> = [
    ...Object.entries(clip.caption).map(([k, d]) => [`caption.${k}`, d] as [string, UiBatchKeyDiff]),
    ...Object.entries(clip.layout).map(([k, d]) => [`layout.${k}`, d] as [string, UiBatchKeyDiff]),
  ];
  return (
    <div className="min-w-0 rounded border border-line bg-paper p-2">
      <p className="mb-1 font-mono text-[0.6875rem] text-ink-soft">{clip.clip_id}</p>
      {clip.style.changed && (
        <p className="mb-1 text-xs text-ink">
          style: <b>{show(clip.style.before)}</b> → <b>{show(clip.style.after)}</b>
        </p>
      )}
      {rows.length === 0 && !clip.style.changed ? (
        <p className="text-xs text-ink-soft">no changes</p>
      ) : (
        <table className="w-full text-xs">
          <thead>
            <tr className="border-b border-line text-left text-[0.625rem] uppercase tracking-wide text-ink-soft">
              <th className="py-1 pr-2 font-semibold">knob</th>
              <th className="py-1 pr-2 font-semibold">before</th>
              <th className="py-1 pr-2 font-semibold">after</th>
              <th className="py-1 font-semibold">winning layer</th>
            </tr>
          </thead>
          <tbody>
            {rows
              .filter(([, d]) => d.changed)
              .map(([name, d]) => (
                <tr key={name} className="border-b border-line/60 last:border-0">
                  <td className="py-1 pr-2 font-mono text-[0.6875rem]">{name}</td>
                  <td className="py-1 pr-2 tabular-nums">{show(d.before)}</td>
                  <td className="py-1 pr-2 tabular-nums">{show(d.after)}</td>
                  <td className="py-1 text-[0.6875rem] text-ink-soft">
                    {d.after_source ?? "config"}
                  </td>
                </tr>
              ))}
          </tbody>
        </table>
      )}
    </div>
  );
}