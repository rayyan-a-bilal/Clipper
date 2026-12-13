/** Posting outbox page (card ui-react-2026-12-10, lane R4) — the
 * classic /posts table as a JSON mirror (GET /api/ui/posts):
 * state, platform, attempts, next_attempt_at, last_error (REDACTED
 * server-side — the SPA renders text only, never markup), dry-run
 * badge, plus retry/cancel through the same post_worker delegates.
 *
 * Cadence: 5 s poll ONLY while a non-terminal row exists (the worker
 * flips rows under us — same discipline as the Activity dock). */
import { ExternalLink, RotateCcw, Send, XCircle } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { getJson, postApi, type UiPostsEnvelope } from "../lib/api";
import { GlassCard, StateBadge } from "../components/bits";
import { useNotify } from "../lib/notify";
import { ago } from "../lib/util";

const POLL_MS = 5000;
const TERMINAL = new Set(["published", "cancelled"]);

const btnCls =
  "glass-ctl inline-flex items-center gap-1 rounded-r1 border border-glass-edge bg-glass-2 glass-surface-strong px-2 py-1 text-[0.6875rem] font-semibold text-ink";

export function PostsPage() {
  const { toast } = useNotify();
  const [env, setEnv] = useState<UiPostsEnvelope | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setEnv(await getJson<UiPostsEnvelope>("/api/ui/posts"));
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "could not load the outbox");
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const records = env?.records ?? [];
  // D-O2-3: the headline carries real counts (D2 rule) — pending =
  // non-terminal (not published/cancelled); hidden when empty.
  const pending = records.filter((r) => !TERMINAL.has(r.state)).length;
  const active = records.some((r) => !TERMINAL.has(r.state));
  useEffect(() => {
    if (!active) return;
    const t = setInterval(() => void load(), POLL_MS);
    return () => clearInterval(t);
  }, [active, load]);

  async function act(key: string, url: string) {
    setBusy(key);
    try {
      const r = await postApi(url);
      toast(r.message || "done", "ok");
      await load();
    } catch (e) {
      toast(e instanceof Error ? e.message : "action failed", "err");
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="flex min-w-0 flex-col gap-4" data-role="posts-page">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h1 className="text-2xl font-medium tracking-tight">Posting outbox</h1>
        {records.length > 0 && (
          <p className="text-xs tabular-nums text-ink-soft" data-role="outbox-counts">
            {records.length} {records.length === 1 ? "post" : "posts"} · {pending}{" "}
            pending
          </p>
        )}
      </div>

      {env?.locks.held && (
        <p className="rounded border border-warn/40 bg-card px-3 py-2 text-xs text-warn">
          post.lock is held (pid {env.locks.pid ?? "?"}) — a post worker is
          running; retry/cancel queue behind it, never hang.
        </p>
      )}

      {error && (
        <p className="rounded border border-err/40 bg-card px-3 py-2 text-xs text-err">{error}</p>
      )}

      {env && records.length === 0 && (
        <p className="rounded border border-line bg-card p-6 text-center text-sm text-ink-soft">
          Nothing in the outbox yet — enqueue a post from a clip’s posting
          sheet. DRY-RUN is the default; LIVE needs the two-step confirmation.
        </p>
      )}

      {records.length > 0 && (
        <GlassCard className="min-w-0 overflow-x-auto">
          <table className="w-full min-w-[640px] text-sm">
            <thead>
              <tr className="border-b border-line text-left text-[0.6875rem] uppercase tracking-wide text-ink-soft">
                <th className="px-3 py-2 font-semibold">Clip</th>
                <th className="px-3 py-2 font-semibold">Platform</th>
                <th className="px-3 py-2 font-semibold">State</th>
                <th className="px-3 py-2 font-semibold">Attempts</th>
                <th className="px-3 py-2 font-semibold">Last error</th>
                <th className="px-3 py-2 font-semibold">Actions</th>
              </tr>
            </thead>
            <tbody>
              {records.map((r) => (
                <tr key={r.id} className="border-b border-line/60 last:border-0">
                  <td className="px-3 py-2">
                    <a
                      href={`#/clip/${encodeURIComponent(r.clip_id)}/posting`}
                      className="font-mono text-xs text-accent-deep underline decoration-line hover:opacity-80"
                    >
                      {r.clip_id}
                    </a>
                    <div className="text-[0.6875rem] text-ink-soft">{ago(r.created_at)}</div>
                  </td>
                  <td className="px-3 py-2 text-xs">{r.platform}</td>
                  <td className="px-3 py-2">
                    <StateBadge state={r.state} />
                    {r.dry_run && r.state === "dry_run" && (
                      <span className="ml-1 text-[0.625rem] text-ink-soft">zero network</span>
                    )}
                  </td>
                  <td className="px-3 py-2 text-xs tabular-nums text-ink-soft">
                    {r.attempts}
                    {r.next_attempt_at && (
                      <div className="text-[0.625rem]">next: {ago(r.next_attempt_at)}</div>
                    )}
                  </td>
                  <td
                    className="max-w-[220px] truncate px-3 py-2 text-xs text-err"
                    title={r.last_error ?? undefined}
                  >
                    {r.last_error ?? "—"}
                  </td>
                  <td className="px-3 py-2">
                    <div className="flex gap-1">
                      {(r.state === "failed" || r.state === "blocked") && (
                        <button
                          type="button"
                          disabled={busy !== null}
                          onClick={() => void act(`${r.id}:retry`, `/api/ui/posts/${encodeURIComponent(r.id)}/retry`)}
                          className={btnCls}
                          title="explicit retry (m10-5 — the only retry surface)"
                        >
                          <RotateCcw size={11} aria-hidden /> retry
                        </button>
                      )}
                      {!TERMINAL.has(r.state) && (
                        <button
                          type="button"
                          disabled={busy !== null}
                          onClick={() => void act(`${r.id}:cancel`, `/api/ui/posts/${encodeURIComponent(r.id)}/cancel`)}
                          className={btnCls}
                          title="cancel — terminal; re-enqueue to post again"
                        >
                          <XCircle size={11} aria-hidden /> cancel
                        </button>
                      )}
                      {TERMINAL.has(r.state) && (
                        <span className="inline-flex items-center gap-1 text-[0.6875rem] text-ink-soft">
                          <Send size={11} aria-hidden />
                          {r.state === "published" ? "done" : "closed"}
                        </span>
                      )}
                      {/* D-O2-3: published rows link out — platform_post_id
                          is the adapter's post_url; http(s) only, and
                          absent is a valid state (never a dead link). */}
                      {r.state === "published" &&
                        /^https?:\/\//i.test(r.platform_post_id ?? "") && (
                          <a
                            href={r.platform_post_id!}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="inline-flex items-center gap-1 text-[0.6875rem] text-accent-deep hover:opacity-80"
                          >
                            <ExternalLink size={11} aria-hidden /> view post
                          </a>
                        )}
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </GlassCard>
      )}
    </div>
  );
}