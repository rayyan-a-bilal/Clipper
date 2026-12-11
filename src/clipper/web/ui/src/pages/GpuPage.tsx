/** GPU monitor page (card ui-react-2026-12-10 lane R4, REBUILT by
 * ui-polish card P2 2026-12-11) — "all the data, one clean view".
 *
 * User directive: NO per-GPU switching, NO per-metric toggle — every GPU's
 * full telemetry (live values + the server-side history sparklines) renders
 * at once, classic /gpu parity. Data contract unchanged: GET /api/gpu,
 * history rows [ts, util, mem_used, power_draw, temp, fan], "last 30
 * observed samples" server-side (survives refresh — G1/G2).
 *
 * Sparklines are hand-rolled SVG polylines (same algorithm as
 * static/gpumon.js: fixed 30-sample x-scale, nulls skip the point instead
 * of plotting a fake zero) — no chart library for micro-charts.
 *
 * Power limit: admin-only mirror (POST /api/ui/gpu/power — the server
 * re-checks the gate; the hidden form is cosmetic). Driver strings render
 * as TEXT only (S5 parity). */
import { Cpu, Zap } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import {
  getJson,
  postApi,
  type UiGpuEnvelope,
  type UiGpuInfo,
  type UiGpuSample,
} from "../lib/api";
import { useNotify } from "../lib/notify";

const POLL_MS = 2500; /* classic parity: gpumon.js polls every 2.5 s */

/** sample row layout: [ts, util, mem_used, power_draw, temp, fan] */
const SAMPLE_IDX = { util: 1, mem: 2, power: 3, temp: 4, fan: 5 } as const;

/** Operator-readable memory: MiB is driver-speak (classic gpumon.js rule). */
function gib(mib: number | null | undefined): string {
  if (mib == null) return "—";
  if (mib >= 1024) return `${(mib / 1024).toFixed(1)} GiB`;
  return `${Math.round(mib)} MiB`;
}

/** Hand-rolled sparkline: fixed 30-sample x-scale (mirrors the server ring,
 * so partial history keeps a stable width), nulls skip the point. */
function Spark({
  hist,
  idx,
  max,
}: {
  hist: UiGpuSample[];
  idx: number;
  max: number | null;
}) {
  /* max null → auto-scale to this strip's own peak (never a fake zero). */
  let peak = 0;
  for (const row of hist) {
    const v = row[idx];
    if (v != null && v > peak) peak = v;
  }
  const scale = max ?? (peak > 0 ? peak : 1);
  const pts: string[] = [];
  hist.forEach((row, i) => {
    const v = row[idx];
    if (v == null) return;
    const x = (i / 29) * 100;
    const clamped = Math.max(0, Math.min(1, v / scale));
    pts.push(`${x.toFixed(1)},${(23 - clamped * 22).toFixed(1)}`);
  });
  return (
    <svg
      viewBox="0 0 100 24"
      preserveAspectRatio="none"
      aria-hidden="true"
      className="h-5 w-full min-w-0"
    >
      {pts.length >= 2 && (
        <polyline
          points={pts.join(" ")}
          fill="none"
          stroke="currentColor"
          strokeWidth={1.5}
          className="text-accent-deep"
        />
      )}
    </svg>
  );
}

function MetricRow({
  label,
  value,
  hist,
  idx,
  max,
}: {
  label: string;
  value: string;
  hist: UiGpuSample[];
  idx: number;
  max: number | null;
}) {
  return (
    <div className="gpu-spark flex items-center gap-2 text-xs">
      <span className="w-16 shrink-0 text-ink-soft">{label}</span>
      <span className="min-w-0 flex-1">
        <Spark hist={hist} idx={idx} max={max} />
      </span>
      <b className="w-24 shrink-0 text-right font-semibold tabular-nums text-ink">
        {value}
      </b>
    </div>
  );
}

const btnCls =
  "inline-flex items-center gap-1.5 rounded border border-line bg-card px-3 py-1.5 text-xs font-semibold text-ink hover:border-accent/40 disabled:opacity-50";
const inputCls =
  "w-full rounded border border-line bg-paper px-2 py-1.5 text-sm text-ink";

export function GpuPage() {
  const { toast } = useNotify();
  const [env, setEnv] = useState<UiGpuEnvelope | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [admin, setAdmin] = useState(false);
  const [gpuIndex, setGpuIndex] = useState("0");
  const [watts, setWatts] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      setEnv(await getJson<UiGpuEnvelope>("/api/gpu"));
      setError(null);
    } catch (e) {
      // the /api/gpu error contract: {"error": driver text} at 503
      setError(e instanceof Error ? e.message : "driver unavailable");
    }
  }, []);

  useEffect(() => {
    void load();
    const t = setInterval(() => void load(), POLL_MS);
    return () => clearInterval(t);
  }, [load]);

  useEffect(() => {
    getJson<{ admin: boolean }>("/api/ui/me")
      .then((me) => setAdmin(me.admin))
      .catch(() => setAdmin(false));
  }, []);

  async function setPower() {
    setBusy(true);
    try {
      const r = await postApi("/api/ui/gpu/power", { gpu_index: gpuIndex, watts });
      toast(r.message || "done", "ok");
      setWatts("");
      await load();
    } catch (e) {
      toast(e instanceof Error ? e.message : "power limit refused", "err");
    } finally {
      setBusy(false);
    }
  }

  const gpus = env?.gpus ?? [];
  const history = env?.history ?? {};

  const card = (g: UiGpuInfo) => {
    const hist = history[g.uuid] ?? [];
    return (
      <div key={g.uuid} className="min-w-0 rounded border border-line bg-card p-3">
        <p className="truncate text-sm font-semibold text-ink" title={g.name}>
          #{g.index} · {g.name}
        </p>
        <div className="mt-2 flex flex-col gap-1.5">
          <MetricRow
            label="util"
            value={g.util_gpu_pct != null ? `${g.util_gpu_pct}%` : "—"}
            hist={hist}
            idx={SAMPLE_IDX.util}
            max={100}
          />
          <MetricRow
            label="memory"
            value={
              g.mem_used_mib != null
                ? `${gib(g.mem_used_mib)} / ${gib(g.mem_total_mib)}`
                : "—"
            }
            hist={hist}
            idx={SAMPLE_IDX.mem}
            max={g.mem_total_mib ?? null}
          />
          <MetricRow
            label="power"
            value={
              g.power_draw_w != null
                ? `${g.power_draw_w} W${g.power_limit_w != null ? ` / ${g.power_limit_w} W` : ""}`
                : "—"
            }
            hist={hist}
            idx={SAMPLE_IDX.power}
            max={g.power_limit_w ?? null}
          />
          <MetricRow
            label="temp"
            value={g.temp_c != null ? `${g.temp_c} °C` : "—"}
            hist={hist}
            idx={SAMPLE_IDX.temp}
            max={100}
          />
          <MetricRow
            label="fan"
            value={g.fan_pct != null ? `${g.fan_pct}%` : "—"}
            hist={hist}
            idx={SAMPLE_IDX.fan}
            max={100}
          />
        </div>
        {g.processes.length > 0 && (
          <p
            className="mt-2 truncate text-[0.6875rem] text-ink-soft"
            title={g.processes.map((p) => `${p.pid} ${p.name}`).join("\n")}
          >
            {g.processes.length} process{g.processes.length === 1 ? "" : "es"}
          </p>
        )}
      </div>
    );
  };

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between gap-2">
        <h1 className="flex items-center gap-2 text-lg font-semibold text-ink">
          <Cpu size={18} aria-hidden className="text-accent-deep" /> GPUs — all
          GPUs, one view
        </h1>
        <a href="/gpu" className="text-xs text-ink-soft underline decoration-line hover:text-ink">
          classic page
        </a>
      </div>

      {error && (
        <p className="rounded border border-err/40 bg-card px-3 py-2 text-xs text-err">
          driver: {error}
        </p>
      )}

      {gpus.length === 0 && !error && (
        <p className="rounded border border-line bg-card p-6 text-center text-sm text-ink-soft">
          no GPUs reported by the driver.
        </p>
      )}

      {/* ALL GPUs in one grid — every card carries its full history strip,
          so the whole machine is readable at a glance (P2 one-view spec). */}
      {gpus.length > 0 && (
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 2xl:grid-cols-3">
          {gpus.map(card)}
        </div>
      )}

      {gpus.length > 0 && (
        <p className="text-xs text-ink-soft">
          sparklines: last 30 observed samples — gaps while nobody polls are
          accepted (the window is server-side, it survives page refreshes).
          fans report — on cards without a tachometer.
        </p>
      )}

      {/* power limit — admin-only mirror; the server re-checks the gate */}
      {admin && gpus.length > 0 && (
        <section className="rounded border border-line bg-card p-4">
          <h2 className="mb-2 flex items-center gap-1.5 text-[0.6875rem] font-semibold uppercase tracking-wide text-ink-soft">
            <Zap size={13} aria-hidden /> power limit (admin)
          </h2>
          <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
            <label className="flex flex-col gap-1 text-xs font-semibold text-ink-soft">
              GPU
              <select
                value={gpuIndex}
                onChange={(e) => setGpuIndex(e.target.value)}
                className={inputCls}
              >
                {gpus.map((g) => (
                  <option key={g.uuid} value={String(g.index)}>
                    #{g.index} · {g.name}
                    {g.power_min_limit_w != null && g.power_max_limit_w != null
                      ? ` (${g.power_min_limit_w}–${g.power_max_limit_w} W)`
                      : ""}
                  </option>
                ))}
              </select>
            </label>
            <label className="flex flex-col gap-1 text-xs font-semibold text-ink-soft">
              watts (whole, inside the driver envelope)
              <input
                value={watts}
                onChange={(e) => setWatts(e.target.value)}
                inputMode="numeric"
                placeholder="e.g. 200"
                className={inputCls}
              />
            </label>
            <button
              type="button"
              disabled={busy || watts.trim() === ""}
              onClick={() => void setPower()}
              className={btnCls}
            >
              apply
            </button>
          </div>
          <p className="mt-2 text-xs text-ink-soft">
            validation runs BEFORE any subprocess; every attempt (ok or
            refused) lands in the audit log with the numbers.
          </p>
        </section>
      )}
    </div>
  );
}