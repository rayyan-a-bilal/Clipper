/** Activity dock (card R1, requirement R-b): a right-edge slide-out tab.
 * Squashed to a tab when closed; slides open ≤150 ms. Shows background
 * tasks (polled from GET /api/ui/tasks on the 2.5 s cadence, same as the
 * Jinja tray) and a persistent notification inbox (deletions/errors —
 * R-b "error/deletion inbox"). Degrades silently on poll failure, like
 * static/pipewrap.js.
 *
 * S1 (studio-redesign): a LEVEL-3 floating control — glass-2 fill, the
 * STRONGER glass backdrop, fine translucent edge. Slide/poll/persistence
 * behaviour is untouched (only material classes changed).
 *
 * SP-5 (D-SHAFT-1): the open state is CONTROLLED by the App shell — the
 * nav drawer and this dock are MUTUALLY EXCLUSIVE (one right-hand
 * surface at a time; opening one closes the other).
 *
 * SP-9 (D-SP9-2, audit M4): the CSS transform slide is REPLACED by the
 * shared motion token — `motion.aside` with an `x` animate bound to
 * `open` through `slideTransition` (≤250 ms, D-SP5-3), compositor-only.
 * The dock stays MOUNTED (the edge tab is the only open affordance and
 * lives inside it; the drawer never unmounts) and every SP-5 contract
 * survives: controlled open state, onToggle/onClose, the edge tab, the
 * close ×, click-only grammar. The task list staggers in when the
 * drawer opens via the shared list tokens — `initial={false}` keeps
 * re-renders (the 2.5 s poll!) from re-staggering. */
import { motion } from "framer-motion";
import { Activity, X } from "lucide-react";
import { useEffect, useState } from "react";
import {
  slideTransition,
  listVariants,
  listItemVariants,
} from "../lib/motion";
import { getJson, postApi, type TasksEnvelope, type UiTask } from "../lib/api";
import { useNotify } from "../lib/notify";
import { StateBadge } from "./bits";
import { GlassButton } from "./GlassButton";

const POLL_MS = 2500;

interface ActivityDockProps {
  open: boolean;
  onToggle: () => void;
  onClose: () => void;
}

export function ActivityDock({ open, onToggle, onClose }: ActivityDockProps) {
  const { notes, unread, markRead } = useNotify();
  const [tasks, setTasks] = useState<UiTask[]>([]);
  const [pollFailed, setPollFailed] = useState(false);

  /* R-b: opening the dock clears the unread badge (was click-inline
   * before SP-5 lifted the state to the shell). */
  useEffect(() => {
    if (open) markRead();
  }, [open, markRead]);

  useEffect(() => {
    let alive = true;
    const poll = async () => {
      // Wake-on-visible discipline (livepoll.js parity): idle tabs don't
      // poll; the next visible tick refreshes.
      if (document.hidden) return;
      try {
        const env = await getJson<TasksEnvelope>("/api/ui/tasks");
        if (alive) {
          setTasks(env.tasks);
          setPollFailed(false);
        }
      } catch {
        if (alive) setPollFailed(true); // silent degradation, keep last data
      }
    };
    void poll();
    const t = setInterval(poll, POLL_MS);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, []);

  const activeCount = tasks.filter(
    (t) => t.status === "queued" || t.status === "running",
  ).length;
  const badge = activeCount + unread;

  async function cancel(task: UiTask) {
    try {
      // G5 (T1mirror): the task-cancel JSON mirror.
      await postApi(`/api/ui/tasks/${task.id}/cancel`);
      setTasks((ts) =>
        ts.map((t) => (t.id === task.id ? { ...t, status: "cancelled" } : t)),
      );
    } catch (e) {
      // 409 (running) / 404 (gone) — the next poll reconciles.
      void e;
    }
  }

  return (
    <motion.aside
      initial={false}
      animate={{ x: open ? "0%" : "100%" }}
      transition={slideTransition}
      className="fixed right-0 top-0 z-40 flex h-full w-80 max-w-[90vw] border-l border-glass-edge bg-glass-2 glass-surface-strong"
      aria-label="activity"
    >
      <button
        type="button"
        onClick={onToggle}
        aria-expanded={open}
        aria-controls="dock-sheet"
        title={open ? "Close activity" : "Activity"}
        className="absolute -left-9 top-1/2 flex h-16 w-9 -translate-y-1/2 flex-col items-center justify-center gap-0.5 rounded-l-r2 border border-r-0 border-glass-edge bg-glass-2 glass-surface-strong text-ink-soft hover:text-ink"
      >
        <Activity size={16} aria-hidden />
        {badge > 0 && (
          <span className="rounded-full bg-accent px-1.5 text-[0.625rem] font-semibold text-panel">
            {badge}
          </span>
        )}
      </button>

      <div
        className="flex min-w-0 flex-1 flex-col overflow-y-auto p-4"
        aria-hidden={!open}
      >
        <div className="mb-3 flex items-center justify-between">
          <h2 className="text-[0.6875rem] font-semibold uppercase tracking-wide text-ink-soft">
            Activity
          </h2>
          {/* SP-6: the close × rides the ghost variant (icon-only, no
           * chrome). The edge tab keeps its bespoke half-pill (edge
           * geometry, D-SP6-8) and the task-cancel row keeps its r1
           * concentric (D-SP6-4). */}
          <GlassButton
            type="button"
            variant="ghost"
            className="size-7"
            onClick={onClose}
            aria-label="Close activity"
            icon={<X size={14} aria-hidden />}
          />
        </div>

        <section aria-label="background tasks">
          {pollFailed && tasks.length === 0 && (
            <p className="text-xs text-ink-soft">activity unavailable</p>
          )}
          {!pollFailed && tasks.length === 0 && (
            <p className="text-xs text-ink-soft">queue idle</p>
          )}
          <motion.ul
            initial={false}
            animate={open ? "show" : "hidden"}
            variants={listVariants}
            className="flex flex-col gap-2"
          >
            {tasks.map((t) => (
              <motion.li
                key={t.id}
                variants={listItemVariants}
                className="rounded-r1 border border-glass-edge p-2 text-xs"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="min-w-0 truncate font-medium text-ink">
                    {t.label || t.kind}
                  </span>
                  <StateBadge state={t.status} />
                </div>
                <div className="mt-1 flex flex-wrap items-center gap-2 text-ink-soft">
                  {t.progress && <span>{t.progress}</span>}
                  {t.job_id && (
                    <a
                      className="underline decoration-line hover:text-ink"
                      href={`#/job/${encodeURIComponent(t.job_id)}`}
                      title="open this job (UI-RETIREMENT T1a: the classic page is gone — this is the SPA job page)"
                    >
                      job ↗
                    </a>
                  )}
                  {t.status === "queued" && (
                    <button
                      type="button"
                      onClick={() => void cancel(t)}
                      className="rounded-r1 border border-glass-edge px-1.5 py-0.5 hover:border-err/40 hover:text-err"
                    >
                      cancel
                    </button>
                  )}
                </div>
                {t.error && (
                  <p className="mt-1 break-words text-err">{t.error}</p>
                )}
              </motion.li>
            ))}
          </motion.ul>
        </section>

        <section className="mt-5" aria-label="notifications">
          <h3 className="mb-2 text-[0.6875rem] font-semibold uppercase tracking-wide text-ink-soft">
            Notifications
          </h3>
          {notes.length === 0 ? (
            <p className="text-xs text-ink-soft">nothing yet</p>
          ) : (
            <ul className="flex flex-col gap-1.5">
              {notes.map((n) => (
                <li key={n.id} className="flex items-start gap-2 text-xs">
                  <span
                    aria-hidden
                    className={`mt-1 inline-block size-[7px] shrink-0 rounded-full ${
                      n.kind === "ok" ? "bg-ok" : "bg-err"
                    }`}
                  />
                  <span className="min-w-0 flex-1 break-words">{n.text}</span>
                  <span className="shrink-0 tabular-nums text-ink-soft">{n.at}</span>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </motion.aside>
  );
}