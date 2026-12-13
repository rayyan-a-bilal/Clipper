/** GPU monitor page (card ui-react-2026-12-10 lane R4, REBUILT by
 * ui-polish card P2 2026-12-11, RESTYLED onto the glass paradigm by
 * product-refinement F4 2026-12-13 — D-F4-1…4) — "all the data, one
 * clean view".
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
import { Activity, Cpu, Zap } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { GlassCard, PillInput } from "../components/bits";
import {
  getJson,
  postApi,
  type UiGpuEnvelope,
  type UiGpuInfo,
  type UiGpuSample,
  type UiHostSample,
  type UiOccupancyJob,
} from "../lib/api";
import { useNotify } from "../lib/notify";

const POLL_MS = 2500; /* classic parity: gpumon.js polls every 2.5 s */

/** sample row layout: [ts, util, mem_used, power_draw, temp, fan] */
const SAMPLE_IDX = { util: 1, mem: 2, power: 3, temp: 4, fan: 5 } as const;

/** host row layout: [ts, cpu_pct, mem_used_mib] */
const HOST_IDX = { cpu: 1, mem: 2 } as const;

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
  "glass-ctl inline-flex items-center gap-1.5 rounded-r1 border border-glass-edge bg-glass-2 glass-surface-strong px-3 py-1.5 text-xs font-semibold text-ink";
/* D-F4-1: the GPU select takes the glass material at its native density
 * (D-F3-3 precedent); the watts input is the S0 PillInput. */
const selectCls =
  "w-full rounded-r1 border border-glass-edge bg-glass-2 glass-surface-strong px-2 py-1.5 text-sm text-ink";

/* P5d (multigpu card lane C2): the attribution copy — derived client-
 * side from the server's `gpus` list so the panel never invents a GPU
 * index the pipeline did not claim. */
function gpuLabel(j: UiOccupancyJob): string {
  if (j.gpus.length === 0) return "CPU";
  if (j.gpus.length === 1) return `GPU #${j.gpus[0]}`;
  return `GPUs ${j.gpus.join(",")} (per clip)`;
}

function OccupancyPanel({ jobs, gpu0 }: { jobs: UiOccupancyJob[]; gpu0: boolean }) {
  return (
    <div data-role="occupancy">
      <GlassCard className="min-w-0 p-3">
      <h2 className="flex flex-wrap items-center gap-2 text-sm font-semibold text-ink">
        Pipeline occupancy
        {gpu0 && (
          <span
            data-role="occupancy-gpu0"
            className="rounded border border-accent/40 px-1.5 py-0.5 text-[0.6875rem] font-semibold text-accent-deep"
            title="a transcribe/layout stage is active — GPU0 compute stages serialize across jobs (gpu0.lock)"
          >
            GPU0 compute active
          </span>
        )}
      </h2>
      <div className="mt-2 flex flex-col gap-1.5">
        {jobs.map((j) => (
          <div
            key={j.job_id}
            className="flex min-w-0 flex-wrap items-center gap-x-2 gap-y-0.5 text-xs"
          >
            <a
              href={`#/job/${j.job_id}`}
              className="min-w-0 max-w-[16rem] truncate font-semibold text-ink hover:text-accent-deep"
              title={j.title || j.job_id}
            >
              {j.title || j.job_id}
            </a>
            <span className="shrink-0 rounded border border-line px-1.5 py-0.5 text-[0.6875rem] text-ink-soft">
              {j.stage ?? "starting"}
              {j.serialized ? " · serialized" : ""}
            </span>
            <span className="shrink-0 text-[0.6875rem] text-ink-soft">
              {gpuLabel(j)}
            </span>
            {j.progress && j.progress.total != null && (
              <span
                data-role="occupancy-progress"
                className="shrink-0 tabular-nums text-[0.6875rem] text-ink-soft"
              >
                {j.progress.done ?? "—"}/{j.progress.total}
                {j.progress.label ? ` · ${j.progress.label}` : ""}
              </span>
            )}
            {!j.live && (
              <span className="shrink-0 rounded border border-err/40 px-1.5 py-0.5 text-[0.6875rem] text-err">
                stale — no run lock held
              </span>
            )}
          </div>
        ))}
      </div>
      <p className="mt-2 text-[0.6875rem] text-ink-soft">
        live runs only — the run locks are the truth; a stranded row after
        a server restart is labelled stale until reconcile clears it.
      </p>
      </GlassCard>
    </div>
  );
}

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
  const host = env?.host;
  const hostHist: UiHostSample[] = env?.host_history ?? [];
  const occ = env?.occupancy ?? null;

  const card = (g: UiGpuInfo) => {
    const hist = history[g.uuid] ?? [];
    /* P5d: the clipper jobs whose claimed GPU pool contains this card's
     * index — the "which job holds which GPU" answer AT the GPU itself. */
    const clipperJobs = (occ?.jobs ?? []).filter(
      (j) => j.live && j.gpus.includes(g.index)
    );
    return (
      <GlassCard key={g.uuid} className="min-w-0 p-3">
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
        {/* the REAL process list (gpu-monitor lane): pid / user / label /
            MiB, full command line on hover. F4 (D-F4-3): the human-
            readable label is INLINE — derived server-side from the
            cmdline (pure hostmon.process_label), honest fallback to the
            driver name when the pid is gone; the full cmdline stays the
            tooltip. Driver strings render as TEXT only (S5 parity). */}
        {g.processes.length > 0 ? (
          <div className="mt-2 flex min-w-0 flex-col gap-0.5">
            <p className="text-[0.6875rem] font-semibold uppercase tracking-wide text-ink-soft">
              processes on GPU #{g.index}
            </p>
            {g.processes.map((p) => (
              <p
                key={p.pid}
                className="flex min-w-0 items-center gap-2 font-mono text-[0.6875rem] text-ink"
                title={p.cmdline ?? undefined}
              >
                <span className="w-16 shrink-0 tabular-nums text-ink-soft">
                  {p.pid}
                </span>
                {/* phone-fit collapse (S2d law): at 390px the fixed pid +
                    user + MiB columns overflow the card — the user column
                    yields below sm; pid / INLINE label / MiB stay. */}
                <span className="hidden w-20 shrink-0 truncate text-ink-soft sm:block">
                  {p.user ?? "—"}
                </span>
                <span
                  data-role="gpu-process-label"
                  className="min-w-0 flex-1 truncate font-semibold"
                >
                  {p.label ?? p.name}
                </span>
                <span className="shrink-0 tabular-nums text-ink-soft">
                  {gib(p.used_mib)}
                </span>
              </p>
            ))}
          </div>
        ) : (
          <p className="mt-2 text-[0.6875rem] text-ink-soft">no processes</p>
        )}
        {clipperJobs.length > 0 && (
          <div
            data-role="gpu-clipper"
            className="mt-2 flex min-w-0 flex-col gap-0.5 border-t border-line pt-1.5"
          >
            <p className="text-[0.6875rem] font-semibold uppercase tracking-wide text-ink-soft">
              clipper pipeline
            </p>
            {clipperJobs.map((j) => (
              <p key={j.job_id} className="min-w-0 truncate text-[0.6875rem] text-ink">
                <a
                  href={`#/job/${j.job_id}`}
                  className="font-semibold text-accent-deep hover:underline"
                  title={j.title || j.job_id}
                >
                  {j.title || j.job_id}
                </a>
                {" · "}
                {j.stage ?? "starting"}
                {j.progress && j.progress.total != null
                  ? ` ${j.progress.done ?? "—"}/${j.progress.total}`
                  : ""}
              </p>
            ))}
          </div>
        )}
      </GlassCard>
    );
  };

  return (
    <div className="flex flex-col gap-4" data-role="gpu-page">
      <div className="flex items-center justify-between gap-2">
        <h1 className="flex items-center gap-2 text-2xl font-medium tracking-tight text-ink">
          <Cpu size={20} aria-hidden className="text-accent-deep" /> GPUs — all
          GPUs, one view
        </h1>
      </div>

      {error && (
        <p className="rounded border border-err/40 bg-card px-3 py-2 text-xs text-err">
          driver: {error}
        </p>
      )}

      {gpus.length === 0 && !error && (
        <GlassCard className="p-6 text-center text-sm text-ink-soft">
          no GPUs reported by the driver.
        </GlassCard>
      )}

      {/* HOST panel (gpu-monitor lane, 2026-12-11 user ask): CPU / RAM /
          load in the same envelope + the same server-side 30-sample
          sparkline discipline. cpu_pct is a DELTA — the first poll after
          a server restart reports "—", never a fake zero. */}
      {host && (
        <GlassCard className="min-w-0 p-3">
          <h2 className="flex items-center gap-1.5 text-sm font-semibold text-ink">
            <Activity size={15} aria-hidden className="text-accent-deep" /> Host
            — CPU / RAM
          </h2>
          <div className="mt-2 flex flex-col gap-1.5">
            <MetricRow
              label="host_cpu"
              value={host.cpu_pct != null ? `${host.cpu_pct}%` : "—"}
              hist={hostHist}
              idx={HOST_IDX.cpu}
              max={100}
            />
            <MetricRow
              label="host_ram"
              value={
                host.mem_used_mib != null
                  ? `${gib(host.mem_used_mib)} / ${gib(host.mem_total_mib)}`
                  : "—"
              }
              hist={hostHist}
              idx={HOST_IDX.mem}
              max={host.mem_total_mib ?? null}
            />
            <div className="flex flex-wrap items-center gap-x-3 gap-y-0.5 text-[0.6875rem] text-ink-soft">
              <span>
                load {host.load_1 ?? "—"} / {host.load_5 ?? "—"} /{" "}
                {host.load_15 ?? "—"}
              </span>
              <span>
                avail {gib(host.mem_available_mib)}
                {host.swap_total_mib != null && host.swap_total_mib > 0
                  ? ` · swap ${gib((host.swap_total_mib ?? 0) - (host.swap_free_mib ?? 0))} / ${gib(host.swap_total_mib)}`
                  : " · no swap"}
              </span>
            </div>
          </div>
        </GlassCard>
      )}

      {/* PIPELINE OCCUPANCY (P5d, multigpu card lane C2): which clipper
          job/stage holds which GPU right now — "all 3 GPUs for the
          service" is VISIBLE, not inferred from the process table.
          Quiet when idle (M12-5 discipline): NOTHING renders until a run
          is in flight. */}
      {occ && occ.jobs.length > 0 && (
        <OccupancyPanel jobs={occ.jobs} gpu0={occ.gpu0_lock_held} />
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
        <GlassCard className="p-4">
          <h2 className="mb-2 flex items-center gap-1.5 text-[0.6875rem] font-semibold uppercase tracking-wide text-ink-soft">
            <Zap size={13} aria-hidden /> power limit (admin)
          </h2>
          <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
            <label className="flex flex-col gap-1 text-xs font-semibold text-ink-soft">
              GPU
              <select
                value={gpuIndex}
                onChange={(e) => setGpuIndex(e.target.value)}
                className={selectCls}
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
              <PillInput
                value={watts}
                onChange={(e) => setWatts(e.target.value)}
                inputMode="numeric"
                placeholder="e.g. 200"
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
        </GlassCard>
      )}
    </div>
  );
}