/** SX-4 (D-SX4-5) — the bulk-delete task watcher (ONE copy, consumed by
 * ProjectsPage + AssetLibraryPage). Polls the EXISTING `/api/ui/tasks`
 * envelope every 2.5 s ONLY while the task is queued/running (O2
 * discipline — the dock watches the same channel); on settle it fires
 * `onSettled` EXACTLY ONCE with the task row (its `progress` is the
 * human summary the page toasts; its `error` carries the joined
 * per-item verbatims the dock already shows). Poll failure is quiet —
 * the next tick retries (the dock's degrade-silently precedent). */
import { useEffect } from "react";
import { getJson, type TasksEnvelope, type UiTask } from "./api";

export function useBulkDeleteWatch(
  taskId: string | null,
  onSettled: (task: UiTask) => void,
): void {
  useEffect(() => {
    if (!taskId) return;
    let alive = true;
    let settled = false;
    const poll = async () => {
      try {
        const env = await getJson<TasksEnvelope>("/api/ui/tasks");
        const t = env.tasks.find((x) => x.id === taskId);
        if (!t || settled) return;
        if (t.status === "queued" || t.status === "running") return;
        settled = true;
        if (alive) onSettled(t);
      } catch {
        /* quiet — next tick retries */
      }
    };
    void poll();
    const h = window.setInterval(() => void poll(), 2500);
    return () => {
      alive = false;
      window.clearInterval(h);
    };
  }, [taskId, onSettled]);
}