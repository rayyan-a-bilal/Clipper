/** SX-2 (card sources-vault-2026-12-16, D-SX2-7/8) — start a PROJECT
 * from a vault source: the ONE shared component + ONE shared hook, so
 * the Sources card and the Projects row cannot drift.
 *
 * Submit goes ONLY through the SX-2 mirror
 * (`POST /api/ui/sources/{id}/job`, knobs via the server's ONE
 * `parse_job_knobs` copy). The recipe select reads `lib/recipes.ts`
 * (ONE list) and offers LIVE recipes only — a coming recipe with real
 * knobs would be a lying control (O1 honesty law). "Manual"
 * submits `mode=quick` (SX-3 owns the in-stage manual controls).
 *
 * After submit the hook watches `/api/ui/tasks` (O2 watcher discipline,
 * 2.5 s) and navigates to the project's studio the moment `job_id`
 * lands on the task row — failed/cancelled toasts honestly (the dock
 * carries the error). `exists=false` disables everything: a vault row
 * whose file is gone can never start a project. */
import { Clapperboard, Scissors } from "lucide-react";
import { useCallback, useEffect, useState, type ReactNode } from "react";
import {
  getJson,
  postJson,
  type TasksEnvelope,
  type UiIntakeResult,
} from "../lib/api";
import { useNotify } from "../lib/notify";
import { FORMAT_OPTIONS } from "../lib/formats";
import { RECIPES, recipeById } from "../lib/recipes";

const WATCH_POLL_MS = 2500;

/** Knobs body for the mirror — a recipe may only preset REAL knobs
 * (recipes.ts RecipeKnobs is already that subset; the server validates).
 * SU-3 (D-SU3-2): an explicit format pick OVERRIDES the recipe's format
 * knob (recipes stay presets; the picker is the per-start override);
 * the sentinel "" = "recipe default" → the body OMITS format and the
 * submit is today's byte-identical behaviour. */
function knobsFromRecipe(
  recipeId: string,
  formatPick: string,
): Record<string, string> {
  const body: Record<string, string> = {};
  const k = recipeById(recipeId)?.knobs ?? {};
  if (k.mode) body.mode = k.mode;
  if (k.niche) body.niche = k.niche;
  if (k.captions) body.captions = k.captions;
  if (k.format) body.format = k.format;
  if (formatPick) body.format = formatPick;
  return body;
}

/** The ONE submit + O2-watcher + navigate copy (D-SX2-8). JobRow and
 * ProjectCard stay dumb — they receive a `start` callback, never a
 * second endpoint copy. */
export function useSourceProject() {
  const { toast } = useNotify();
  const [watch, setWatch] = useState<{ taskId: string; label: string } | null>(
    null,
  );

  const start = useCallback(
    async (
      sourceId: string,
      knobs: Record<string, string>,
      label: string,
    ): Promise<boolean> => {
      try {
        const res = await postJson<UiIntakeResult>(
          `/api/ui/sources/${sourceId}/job`,
          knobs,
        );
        toast(`Queued — ${label}.`, "ok");
        if (res.task) setWatch({ taskId: res.task, label });
        return true;
      } catch (err) {
        toast(
          err instanceof Error
            ? err.message
            : "Could not queue the project start.",
          "err",
        );
        return false;
      }
    },
    [toast],
  );

  /* O2 watcher: navigate to the studio when the task surfaces job_id
   * (set_task_job — same handoff the intake form uses). */
  useEffect(() => {
    if (!watch) return;
    let alive = true;
    const poll = async () => {
      if (document.hidden) return; // wake-on-visible (dock discipline)
      try {
        const env = await getJson<TasksEnvelope>("/api/ui/tasks");
        if (!alive) return;
        const t = env.tasks.find((x) => x.id === watch.taskId);
        if (!t) return;
        if (t.job_id) {
          setWatch(null);
          window.location.hash = `#/job/${t.job_id}/studio`;
          return;
        }
        if (t.status === "failed" || t.status === "cancelled") {
          setWatch(null);
          toast(
            t.status === "cancelled"
              ? "Project start cancelled — nothing was queued."
              : `Project start failed — ${t.error ?? "see Activity for the reason"}.`,
            "err",
          );
          return;
        }
      } catch {
        /* silent degradation — dock parity */
      }
    };
    void poll();
    const h = setInterval(poll, WATCH_POLL_MS);
    return () => {
      alive = false;
      clearInterval(h);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [watch]);

  return { start, watching: watch !== null };
}

const LIVE_RECIPES = RECIPES.filter((r) => r.status === "live");

/** The source-card action row: recipe select + the two honest buttons.
 * `exists=false` (file gone) disables both — the vault row is the
 * index, the file is the truth. SP-1 (card sources-polish-2026-12-16):
 * `footerExtra` lets the owning page fold its secondary action (the
 * vault delete) INTO this border-t footer row instead of floating a
 * second block under it — the ProjectCard footer discipline. */
export function SourceProjectActions({
  sourceId,
  exists,
  footerExtra,
}: {
  sourceId: string;
  exists: boolean;
  /** SP-1: rendered right-aligned inside the footer row (additive —
   * absent renders the byte-identical action block). */
  footerExtra?: ReactNode;
}) {
  const { start, watching } = useSourceProject();
  const [recipeId, setRecipeId] = useState("custom");
  /* SU-3 (D-SU3-2): "" = recipe default — the submit omits `format`
   * exactly like today; an explicit pick rides the SAME knobs body. */
  const [formatPick, setFormatPick] = useState("");
  const disabled = !exists || watching;
  return (
    <div
      className="mt-1 flex flex-col gap-2 border-t border-line pt-2"
      data-role="source-project-actions"
    >
      <select
        value={recipeId}
        onChange={(e) => setRecipeId(e.target.value)}
        disabled={disabled}
        aria-label="Recipe for the new project"
        className="glass-ctl h-8 min-w-0 rounded-pill border border-glass-edge bg-transparent px-2 text-xs text-ink disabled:opacity-50"
      >
        {LIVE_RECIPES.map((r) => (
          <option key={r.id} value={r.id}>
            {r.label}
          </option>
        ))}
      </select>
      <select
        value={formatPick}
        onChange={(e) => setFormatPick(e.target.value)}
        disabled={disabled}
        aria-label="Output format for the new project"
        data-role="format-pick"
        className="glass-ctl h-8 min-w-0 rounded-pill border border-glass-edge bg-transparent px-2 text-xs text-ink disabled:opacity-50"
      >
        <option value="">Recipe default format</option>
        {FORMAT_OPTIONS.map((o) => (
          <option key={o.value} value={o.value}>
            {o.label}
          </option>
        ))}
      </select>
      <div className="flex items-center gap-2">
        <button
          type="button"
          disabled={disabled}
          title="Auto-clip — start the project with the selected recipe"
          onClick={() =>
            void start(
              sourceId,
              knobsFromRecipe(recipeId, formatPick),
              "Auto-clip",
            )
          }
          className="glass-ctl inline-flex h-8 flex-1 items-center justify-center gap-1.5 rounded-pill border border-glass-edge bg-accent/10 px-3 text-xs font-semibold text-accent-deep disabled:opacity-50"
        >
          <Clapperboard size={13} aria-hidden />
          {watching ? "Starting…" : "Auto-clip"}
        </button>
        <button
          type="button"
          disabled={disabled}
          title="Manual — quick mode, manual clipping in the studio"
          onClick={() => void start(sourceId, { mode: "quick" }, "Manual")}
          className="glass-ctl inline-flex h-8 flex-1 items-center justify-center gap-1.5 rounded-pill border border-glass-edge px-3 text-xs font-medium text-ink disabled:opacity-50"
        >
          <Scissors size={13} aria-hidden />
          Manual
        </button>
      </div>
      {footerExtra && (
        /* SP-1: the delete action joins the footer row (right-aligned,
           separated from the start-project primaries). */
        <div className="flex flex-wrap items-center justify-end gap-2">{footerExtra}</div>
      )}
      {!exists && (
        <p className="text-[0.6875rem] text-err">
          The file for this source is missing — re-import to make a
          project.
        </p>
      )}
    </div>
  );
}