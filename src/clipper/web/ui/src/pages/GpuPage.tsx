/** GPU monitor page (card ui-react-2026-12-10, lane R4) — the classic
 * /gpu page rebuilt on the JSON contract: GET /api/gpu (any signed-in
 * user; server-side <1 s cache + server-side G1 history window).
 *
 * Charts: Recharts (the card's approved dep) over the SAME history the
 * classic sparklines read — "last 30 OBSERVED samples", gaps accepted.
 * Power limit: admin-only mirror (POST /api/ui/gpu/power — the server
 * re-checks the gate; the hidden form is cosmetic). Driver strings are
 * rendered as TEXT only (S5 parity — React escaping is the textContent
 * rule). */
import { Cpu, Zap } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { getJson, postApi, type UiGpuEnvelope } from "../lib/api";
import { useNotify } from "../lib/notify";

const POLL_MS = 5000;

/** Metric selector → sample column + axis label (history rows are
 * [ts, util, mem_used, power_draw, temp, fan]). */
const METRICS = [
  { key: "util", idx: 1, label: "GPU util (%)", max: 100 },
  { key: "mem", idx: 2, label: "mem used (MiB)", max: undefined },
  { key: "power", idx: 3, label: "power draw (W)", max: undefined },
  { key: "temp", idx: 4, label: "temp (°C)", max: undefined },
  { key: "fan", idx: 5, label: "fan (%)", max: 100 },
] as const;

/** One stroke color per GPU index (stable across polls). */
const STROKES = ["#087f79", "#22d3c5", "#a3762a", "#c05a4e", "#45535f", "#14202a"];

const btnCls =
  "inline-flex items-center gap-1.5 rounded border border-line bg-white px-3 py-1.5 text-xs font-semibold text-ink hover:border-accent/40 disabled:opacity-50";
const inputCls =
  "w-full rounded border border-line bg-paper px-2 py-1.5 text-sm text-ink";

export function GpuPage() {
  const { toast } = useNotify();
  const [env, setEnv] = useState<UiGpuEnvelope | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [metric, setMetric] = useState<(typeof METRICS)[number]>(METRICS[0]);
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
  /* Recharts wants rows, not columns: [{t, g0, g1, ...}] from the window. */
  const rows = (() => {
    if (gpus.length === 0) return [];
    const longest = Math.max(
      0,
      ...gpus.map((g) => (history[g.uuid] ?? []).length),
    );
    const out: Array<Record<string, number | string | null>> = [];
    for (let i = 0; i < longest; i += 1) {
      const row: Record<string, number | string | null> = { t: i };
      gpus.forEach((g, gi) => {
        const h = history[g.uuid] ?? [];
        const sample = h[h.length - longest + i];
        row[`g${gi}`] = sample ? (sample[metric.idx] as number | null) : null;
      });
      out.push(row);
    }
    return out;
  })();

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between gap-2">
        <h1 className="flex items-center gap-2 text-lg font-semibold text-ink">
          <Cpu size={18} aria-hidden className="text-accent-deep" /> GPUs
        </h1>
        <a href="/gpu" className="text-xs text-ink-soft underline decoration-line hover:text-ink">
          classic page
        </a>
      </div>

      {error && (
        <p className="rounded border border-err/40 bg-white px-3 py-2 text-xs text-err">
          driver: {error}
        </p>
      )}

      {gpus.length === 0 && !error && (
        <p className="rounded border border-line bg-white p-6 text-center text-sm text-ink-soft">
          no GPUs reported by the driver.
        </p>
      )}

      {/* per-GPU stat cards */}
      <div className="grid grid-cols-1 gap-3 lg:grid-cols-2 xl:grid-cols-3">
        {gpus.map((g) => (
          <div key={g.uuid} className="min-w-0 rounded border border-line bg-white p-3">
            <p className="truncate text-sm font-semibold text-ink" title={g.name}>
              #{g.index} · {g.name}
            </p>
            <dl className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1 text-xs">
              <dt className="text-ink-soft">util</dt>
              <dd className="tabular-nums">{g.util_gpu_pct ?? "—"}%</dd>
              <dt className="text-ink-soft">mem</dt>
              <dd className="tabular-nums">
                {g.mem_used_mib ?? "—"}/{g.mem_total_mib ?? "—"} MiB
              </dd>
              <dt className="text-ink-soft">power</dt>
              <dd className="tabular-nums">
                {g.power_draw_w ?? "—"} W
                {g.power_limit_w != null ? ` / ${g.power_limit_w} W` : ""}
              </dd>
              <dt className="text-ink-soft">temp</dt>
              <dd className="tabular-nums">{g.temp_c ?? "—"} °C</dd>
              <dt className="text-ink-soft">fan</dt>
              <dd className="tabular-nums">{g.fan_pct ?? "—"}%</dd>
            </dl>
            {g.processes.length > 0 && (
              <p className="mt-2 truncate text-[11px] text-ink-soft" title={g.processes.map((p) => `${p.pid} ${p.name}`).join("\n")}>
                {g.processes.length} process{g.processes.length === 1 ? "" : "es"}
              </p>
            )}
          </div>
        ))}
      </div>

      {/* history chart — Recharts over the server-side history window */}
      {gpus.length > 0 && (
        <section className="rounded border border-line bg-white p-4">
          <div className="mb-3 flex flex-wrap items-center gap-2">
            <h2 className="text-[11px] font-semibold uppercase tracking-wide text-ink-soft">
              Last observed samples
            </h2>
            <div className="ml-auto flex flex-wrap gap-1">
              {METRICS.map((m) => (
                <button
                  key={m.key}
                  type="button"
                  onClick={() => setMetric(m)}
                  aria-pressed={metric.key === m.key}
                  className={
                    metric.key === m.key
                      ? "rounded border border-accent/50 bg-accent-deep/10 px-2 py-1 text-[11px] font-semibold text-accent-deep"
                      : "rounded border border-line px-2 py-1 text-[11px] font-medium text-ink-soft hover:text-ink"
                  }
                >
                  {m.label}
                </button>
              ))}
            </div>
          </div>
          <div className="h-56 w-full min-w-0">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={rows} margin={{ top: 4, right: 8, bottom: 0, left: -16 }}>
                <CartesianGrid stroke="#dde5ec" strokeDasharray="2 4" />
                <XAxis
                  dataKey="t"
                  tick={false}
                  axisLine={{ stroke: "#dde5ec" }}
                  tickLine={false}
                />
                <YAxis
                  domain={metric.max != null ? [0, metric.max] : ["auto", "auto"]}
                  tick={{ fontSize: 10, fill: "#45535f" }}
                  axisLine={{ stroke: "#dde5ec" }}
                  tickLine={false}
                  width={52}
                />
                <Tooltip
                  isAnimationActive={false}
                  labelFormatter={(t) => `sample ${String(t)}`}
                />
                <Legend
                  wrapperStyle={{ fontSize: 11 }}
                  formatter={(id) => gpus[Number(String(id).slice(1))]?.name ?? String(id)}
                />
                {gpus.map((g, gi) => (
                  <Line
                    key={g.uuid}
                    type="monotone"
                    dataKey={`g${gi}`}
                    stroke={STROKES[gi % STROKES.length]}
                    strokeWidth={1.5}
                    dot={false}
                    isAnimationActive={false}
                    connectNulls
                  />
                ))}
              </LineChart>
            </ResponsiveContainer>
          </div>
          <p className="mt-2 text-xs text-ink-soft">
            “last 30 observed samples” — gaps while nobody polls are accepted
            (the window is server-side, it survives page refreshes).
          </p>
        </section>
      )}

      {/* power limit — admin-only mirror; the server re-checks the gate */}
      {admin && gpus.length > 0 && (
        <section className="rounded border border-line bg-white p-4">
          <h2 className="mb-2 flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wide text-ink-soft">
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