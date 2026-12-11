/** Clip posting sheet (card ui-react-2026-12-10, lane R4) — the classic
 * /clips/{id}/posting page: eligibility reasons (concrete), the payload
 * preview (payload only — no credentials, m10-10), existing rows, and
 * the enqueue controls.
 *
 * The LIVE two-step is NOT negotiable here either (m10-3): DRY-RUN is
 * the default button; LIVE requires the clip id typed into the confirm
 * field, and the server fails CLOSED without it (422, no row). */
import { Send, ShieldCheck } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import {
  getJson,
  postApi,
  type UiClipPosting,
} from "../lib/api";
import { StateBadge } from "../components/bits";
import { useNotify } from "../lib/notify";

const btnPrimary =
  "inline-flex items-center gap-1.5 rounded border border-accent/50 bg-accent-deep px-3 py-1.5 text-xs font-semibold text-paper hover:opacity-90 disabled:opacity-50";
const btnCls =
  "inline-flex items-center gap-1.5 rounded border border-line bg-card px-3 py-1.5 text-xs font-semibold text-ink hover:border-accent/40 disabled:opacity-50";
const inputCls =
  "w-full rounded border border-line bg-paper px-2 py-1.5 text-sm text-ink placeholder:text-ink-soft/60";

export function ClipPostingPage({ clipId }: { clipId: string }) {
  const { toast } = useNotify();
  const [env, setEnv] = useState<UiClipPosting | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [platform, setPlatform] = useState("youtube_shorts");
  const [confirm, setConfirm] = useState("");
  const [busy, setBusy] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setEnv(
        await getJson<UiClipPosting>(
          `/api/ui/clips/${encodeURIComponent(clipId)}/posting`,
        ),
      );
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "could not load the posting sheet");
    }
  }, [clipId]);

  useEffect(() => {
    void load();
  }, [load]);

  async function enqueue(live: boolean) {
    setBusy(live ? "live" : "dry");
    try {
      const r = await postApi(`/api/ui/clips/${encodeURIComponent(clipId)}/post`, {
        platform,
        ...(live ? { live: "1", live_confirm: clipId } : {}),
      });
      toast(r.message || "queued", "ok");
      await load();
    } catch (e) {
      toast(e instanceof Error ? e.message : "enqueue failed", "err");
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between gap-2">
        <h1 className="text-lg font-semibold text-ink">Post clip</h1>
        <a
          href={`/clips/${encodeURIComponent(clipId)}/posting`}
          className="text-xs text-ink-soft underline decoration-line hover:text-ink"
        >
          classic page
        </a>
      </div>

      {error && (
        <p className="rounded border border-err/40 bg-card px-3 py-2 text-xs text-err">{error}</p>
      )}

      {env && (
        <>
          {/* eligibility — concrete reasons, never a vague "no" */}
          <section className="rounded border border-line bg-card p-4">
            <h2 className="mb-2 text-[0.6875rem] font-semibold uppercase tracking-wide text-ink-soft">
              Eligibility
            </h2>
            {env.eligible ? (
              <p className="flex items-center gap-1.5 text-sm text-ok">
                <ShieldCheck size={15} aria-hidden /> eligible — the export final
                exists and the clip is approved.
              </p>
            ) : (
              <ul className="list-disc space-y-1 pl-5 text-sm text-err">
                {env.reasons.map((reason) => (
                  <li key={reason}>{reason}</li>
                ))}
              </ul>
            )}
            <p className="mt-2 text-xs text-ink-soft">
              clip <span className="font-mono">{env.clip_id}</span> · job{" "}
              <a
                href={`#/job/${encodeURIComponent(env.job_id)}`}
                className="font-mono text-accent-deep underline decoration-line hover:opacity-80"
              >
                {env.job_id}
              </a>{" "}
              ({env.job_state})
            </p>
          </section>

          {/* payload preview — payload only, no credentials ever */}
          <section className="rounded border border-line bg-card p-4">
            <h2 className="mb-2 text-[0.6875rem] font-semibold uppercase tracking-wide text-ink-soft">
              Payload preview
            </h2>
            <dl className="grid grid-cols-1 gap-2 text-sm sm:grid-cols-[110px_1fr]">
              <dt className="text-xs font-semibold text-ink-soft">title</dt>
              <dd className="min-w-0 break-words">{env.payload.title}</dd>
              <dt className="text-xs font-semibold text-ink-soft">description</dt>
              <dd className="min-w-0 break-words whitespace-pre-wrap text-ink-soft">
                {env.payload.description}
              </dd>
              <dt className="text-xs font-semibold text-ink-soft">hashtags</dt>
              <dd className="min-w-0 break-words text-ink-soft">
                {env.payload.hashtags.join(" ") || "—"}
              </dd>
              <dt className="text-xs font-semibold text-ink-soft">privacy</dt>
              <dd>
                <span className="rounded border border-line bg-paper px-1.5 py-0.5 font-mono text-xs">
                  {env.payload.privacy}
                </span>{" "}
                <span className="text-xs text-ink-soft">
                  hard default — a mis-configured call can never publish publicly
                </span>
              </dd>
              <dt className="text-xs font-semibold text-ink-soft">media</dt>
              <dd className="min-w-0 break-all font-mono text-xs text-ink-soft">
                {env.payload.media_path}
              </dd>
            </dl>
          </section>

          {/* existing rows for this clip */}
          {env.posts.length > 0 && (
            <section className="rounded border border-line bg-card p-4">
              <h2 className="mb-2 text-[0.6875rem] font-semibold uppercase tracking-wide text-ink-soft">
                Existing posts
              </h2>
              <ul className="space-y-1.5">
                {env.posts.map((p) => (
                  <li key={p.id} className="flex flex-wrap items-center gap-2 text-xs">
                    <StateBadge state={p.state} />
                    <span>{p.platform}</span>
                    {p.dry_run && <span className="text-ink-soft">dry-run</span>}
                    {p.platform_post_id && (
                      <span className="font-mono text-ink-soft">{p.platform_post_id}</span>
                    )}
                    {p.last_error && <span className="text-err">{p.last_error}</span>}
                  </li>
                ))}
              </ul>
            </section>
          )}

          {/* enqueue controls */}
          <section className="rounded border border-line bg-card p-4">
            <h2 className="mb-2 text-[0.6875rem] font-semibold uppercase tracking-wide text-ink-soft">
              Enqueue
            </h2>
            <div className="flex flex-col gap-3">
              <label className="flex flex-col gap-1 text-xs font-semibold text-ink-soft">
                platform
                <select
                  value={platform}
                  onChange={(e) => setPlatform(e.target.value)}
                  className={inputCls}
                >
                  {env.platforms.map((p) => (
                    <option key={p} value={p}>
                      {p}
                      {env.unimplemented_now.includes(p) ? " (stub)" : ""}
                    </option>
                  ))}
                </select>
              </label>
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  disabled={busy !== null || !env.eligible || env.locks.held}
                  onClick={() => void enqueue(false)}
                  className={btnPrimary}
                  title="validate end-to-end with zero network calls (the default)"
                >
                  <Send size={13} aria-hidden /> Post (dry-run)
                </button>
                <span className="text-xs text-ink-soft">
                  validates eligibility + payload with ZERO network calls.
                </span>
              </div>
              <div className="rounded border border-line bg-paper p-3">
                <p className="mb-2 text-xs font-semibold text-ink">
                  LIVE posting — two-step confirmation (m10-3)
                </p>
                <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
                  <label className="flex min-w-0 flex-1 flex-col gap-1 text-xs font-semibold text-ink-soft">
                    type the clip id to confirm
                    <input
                      value={confirm}
                      onChange={(e) => setConfirm(e.target.value)}
                      placeholder={clipId}
                      className={inputCls}
                      autoComplete="off"
                    />
                  </label>
                  <button
                    type="button"
                    disabled={
                      busy !== null || !env.eligible || confirm.trim() !== clipId
                    }
                    onClick={() => void enqueue(true)}
                    className={btnCls}
                    title="publishes for real — requires the exact clip id above"
                  >
                    Post LIVE
                  </button>
                </div>
                <p className="mt-2 text-xs text-ink-soft">
                  Without the confirmation the server fails CLOSED (422, no
                  row) — a live request is never silently downgraded.
                </p>
              </div>
            </div>
          </section>
        </>
      )}
    </div>
  );
}