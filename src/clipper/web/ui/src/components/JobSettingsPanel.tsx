/** Job settings panel (card ui-react-2026-12-10, lane R4) — the classic
 * Settings tab's three folds as ONE panel: quality gate, transcription
 * knobs, output format.
 *
 * Contract discipline:
 *  - saves go through the /api/ui mirrors that call the SAME shared
 *    parse/persist halves as the classic routes (gate_override.json /
 *    asr_override.json land in the JOB DIR, never the global config);
 *  - RE-SELECT & RUN keeps the classic semantics: save the gate values,
 *    reset selection + clip_plans, enqueue a run (layout/render stay
 *    cached per clip);
 *  - the mirror enforces the SAME bounds the inputs declare (the classic
 *    server trusted the form's min/max attributes; the hints must not
 *    lie on either surface). */
import { RefreshCw, Save, SlidersHorizontal } from "lucide-react";
import { useEffect, useState } from "react";
import { postApi, type UiGateView, type UiAsrView } from "../lib/api";
import { useNotify } from "../lib/notify";

const inputCls =
  "w-full rounded border border-line bg-paper px-2 py-1.5 text-sm text-ink";
const labelCls =
  "mb-1 block text-[0.6875rem] font-semibold uppercase tracking-wide text-ink-soft";
const btnCls =
  "inline-flex items-center gap-1.5 rounded border border-line bg-card px-3 py-1.5 text-xs font-semibold text-ink hover:border-accent/40 disabled:opacity-50";
const btnPrimary =
  "inline-flex items-center gap-1.5 rounded border border-accent/50 bg-accent-deep px-3 py-1.5 text-xs font-semibold text-paper hover:opacity-90 disabled:opacity-50";

const FORMATS: Array<{ id: string; label: string }> = [
  { id: "tiktok", label: "TikTok / Shorts — 9:16 portrait" },
  { id: "landscape", label: "Landscape — 16:9" },
  { id: "square", label: "Square — 1:1" },
];

export function JobSettingsPanel({
  jobId,
  gate,
  asr,
  format,
  onSaved,
}: {
  jobId: string;
  gate: UiGateView;
  asr: UiAsrView;
  format: string | null;
  onSaved: () => void;
}) {
  const { toast } = useNotify();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [g, setG] = useState({
    weighted: String(gate.weighted),
    hook: String(gate.hook),
    self_contained: String(gate.self_contained),
    target_count: String(gate.target_count),
  });
  const [beam, setBeam] = useState(String(asr.beam_size));
  const [vad, setVad] = useState(asr.vad_filter ? "on" : "off");
  const [fmt, setFmt] = useState(format ?? "tiktok");
  const [restamp, setRestamp] = useState(false);

  // Keep the inputs honest when the envelope refetches (a run may have
  // changed the effective views under an open panel).
  useEffect(() => {
    setG({
      weighted: String(gate.weighted),
      hook: String(gate.hook),
      self_contained: String(gate.self_contained),
      target_count: String(gate.target_count),
    });
    setBeam(String(asr.beam_size));
    setVad(asr.vad_filter ? "on" : "off");
  }, [gate, asr]);

  async function post(key: string, url: string, data: Record<string, string>) {
    setBusy(key);
    try {
      const r = await postApi(url, data);
      toast(r.message || "saved", "ok");
      onSaved();
    } catch (e) {
      toast(e instanceof Error ? e.message : "save failed", "err");
    } finally {
      setBusy(null);
    }
  }

  const base = `/api/ui/jobs/${encodeURIComponent(jobId)}`;

  return (
    <section aria-label="job settings" className="rounded border border-line bg-card">
      <button
        type="button"
        aria-expanded={open}
        onClick={() => setOpen((o) => !o)}
        className="flex w-full items-center gap-2 px-4 py-3 text-left"
      >
        <SlidersHorizontal size={14} aria-hidden className="text-accent-deep" />
        <span className="text-sm font-semibold text-ink">Job settings</span>
        <span className="ml-2 hidden truncate text-xs tabular-nums text-ink-soft sm:inline">
          weighted ≥ {gate.weighted} · hook ≥ {gate.hook} · beam {asr.beam_size} ·{" "}
          {fmt}
        </span>
        {gate.overridden && (
          <span
            className="rounded border border-warn/40 px-1.5 py-0.5 text-[0.625rem] font-semibold text-warn"
            title={gate.summary}
          >
            override active
          </span>
        )}
        <span className="ml-auto text-xs text-ink-soft">{open ? "hide" : "adjust"}</span>
      </button>

      {open && (
        <div className="grid grid-cols-1 gap-4 border-t border-line p-4 lg:grid-cols-3">
          {/* ---------------------------------------------------- gate */}
          <div className="min-w-0">
            <h3 className={labelCls}>Quality gate</h3>
            <p className="mb-2 text-xs text-ink-soft">
              per job — SAVE writes this job’s <code>gate_override.json</code>,
              never the global config.
            </p>
            <div className="grid grid-cols-2 gap-2">
              {(
                [
                  ["weighted", "weighted ≥"],
                  ["hook", "hook ≥"],
                  ["self_contained", "self-contained ≥"],
                  ["target_count", "target clips"],
                ] as const
              ).map(([key, label]) => (
                <label key={key} className="min-w-0 text-xs font-semibold text-ink-soft">
                  {label}
                  <input
                    type="number"
                    step={key === "target_count" ? "1" : "0.1"}
                    min={0}
                    max={key === "target_count" ? 20 : 10}
                    value={g[key]}
                    onChange={(e) => setG((prev) => ({ ...prev, [key]: e.target.value }))}
                    className={`mt-1 ${inputCls}`}
                  />
                </label>
              ))}
            </div>
            <p className="mt-2 text-[0.6875rem] text-ink-soft">
              scoring weights (fixed by code): hook {gate.weights.hook} · payoff{" "}
              {gate.weights.payoff} · self-contained {gate.weights.self_contained} ·
              emotion {gate.weights.emotion} · clarity {gate.weights.clarity}.
            </p>
            <div className="mt-2 flex flex-wrap gap-1.5">
              <button
                type="button"
                disabled={busy !== null}
                onClick={() => void post("gate", `${base}/gate-override`, { ...g })}
                className={btnCls}
              >
                <Save size={12} aria-hidden /> save gate
              </button>
              <button
                type="button"
                disabled={busy !== null}
                title="saves the values, then re-runs selection + clip_plans"
                onClick={() => void post("reselect", `${base}/reselect`, { ...g })}
                className={btnPrimary}
              >
                <RefreshCw size={12} aria-hidden /> re-select &amp; run
              </button>
            </div>
          </div>

          {/* ----------------------------------------------------- asr */}
          <div className="min-w-0">
            <h3 className={labelCls}>Transcription knobs</h3>
            <p className="mb-2 text-xs text-ink-soft">
              applies to the NEXT transcription run — an already-transcribed
              job keeps its words until transcribe re-runs.
            </p>
            <div className="grid grid-cols-2 gap-2">
              <label className="min-w-0 text-xs font-semibold text-ink-soft">
                beam size (1–10)
                <input
                  type="number"
                  step={1}
                  min={1}
                  max={10}
                  value={beam}
                  onChange={(e) => setBeam(e.target.value)}
                  className={`mt-1 ${inputCls}`}
                />
              </label>
              <label className="min-w-0 text-xs font-semibold text-ink-soft">
                vad filter
                <select
                  value={vad}
                  onChange={(e) => setVad(e.target.value)}
                  className={`mt-1 ${inputCls}`}
                >
                  <option value="on">on</option>
                  <option value="off">off</option>
                </select>
              </label>
            </div>
            <p className="mt-2 text-[0.6875rem] text-ink-soft">
              beam 1 (greedy) transcribes ≈1.5–2× faster on large-v3-turbo; 5
              is the historical default. VAD skips silence-only stretches.
            </p>
            <button
              type="button"
              disabled={busy !== null}
              onClick={() =>
                void post("asr", `${base}/asr-override`, {
                  beam_size: beam,
                  vad_filter: vad,
                })
              }
              className={`mt-2 ${btnCls}`}
            >
              <Save size={12} aria-hidden /> save asr knobs
            </button>
          </div>

          {/* -------------------------------------------------- format */}
          <div className="min-w-0">
            <h3 className={labelCls}>Output format</h3>
            <p className="mb-2 text-xs text-ink-soft">
              new clips inherit the job preset; existing clips need a
              restamp + re-render.
            </p>
            <label className="block text-xs font-semibold text-ink-soft">
              preset
              <select
                value={fmt}
                onChange={(e) => setFmt(e.target.value)}
                className={`mt-1 ${inputCls}`}
              >
                {FORMATS.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.label}
                  </option>
                ))}
              </select>
            </label>
            <label className="mt-2 flex items-center gap-2 text-xs font-medium text-ink-soft">
              <input
                type="checkbox"
                checked={restamp}
                onChange={(e) => setRestamp(e.target.checked)}
              />
              restamp existing clips
            </label>
            <button
              type="button"
              disabled={busy !== null}
              onClick={() =>
                void post("format", `${base}/format`, {
                  format: fmt,
                  restamp: restamp ? "1" : "0",
                })
              }
              className={`mt-2 ${btnCls}`}
            >
              <Save size={12} aria-hidden /> save format
            </button>
          </div>
        </div>
      )}
    </section>
  );
}