/** studio-redesign S7 — the export stage (card §Lane S7; V4 absorbed).
 *
 * The final step of the unified workflow: final rendered video front
 * and center → download / post / re-render, all through EXISTING
 * surfaces (D-S7-2 — no new endpoint families):
 *
 *  - download: the D1 `?download=1` route (server-derived filename);
 *  - Post…: a deep-link to the R4 posting sheet (eligibility,
 *    dry-run default and the typed LIVE confirm all live THERE —
 *    m10-7 is untouched);
 *  - re-render: the existing rerender mirror (Q6 durable task →
 *    Activity dock);
 *  - approve / reject: the existing QC mirrors (the V4 QC-action
 *    absorption — the full edit forms stay on the job page; the deep
 *    trim lives in the clip editor until the retirement lane).
 *
 * Platform honesty (D-S7-3): the list comes from the server's shipped
 * vocabulary (`platforms` on the region row) with a per-platform
 * live-proof status — static ops truth, fence-pinned. youtube_shorts
 * is the only platform with a LIVE proof on record; tiktok/instagram
 * say PENDING honestly. No future-platform names may appear here.
 *
 * Zero-is-valid: no clips → honest empty state; unrendered clip →
 * placeholder (the window-length fallback is LABELLED, never passed
 * off as render truth); a stale server without the S7 fields → the
 * stage says so instead of rendering blanks.
 */
import { Check, Download, ExternalLink, RefreshCw, Send, X } from "lucide-react";
import { useEffect, useState } from "react";

import {
  ApiError,
  postApi,
  type UiStudioRegion,
} from "../lib/api";
import { useNotify } from "../lib/notify";
import { fmtTime } from "../lib/util";
import { ASPECTS } from "./ReframeStage";
import { VideoPreview } from "./VideoPreview";
import { GlassPanel, QuietBadge, StateBadge } from "./bits";
import { GlassButton } from "./GlassButton";

// SP-11 D-SP11-1 — the anchor actions keep raw markup (GlassButton only
// renders real buttons); this is its exact class string so the bar
// reads as one set.
const anchorCls =
  "glass-ctl inline-flex items-center gap-1.5 rounded-r1 border border-glass-edge bg-glass-2 glass-surface-strong px-3 py-1.5 text-xs font-medium text-ink";

/** D-S7-3: per-platform live-proof status — static ops truth, keyed
 * by the server's shipped vocabulary. The youtube_shorts claim is
 * real (m10 Y2: two uploads to the SnipSync channel, 2026-12-10,
 * read-back-verified private); the others stay PENDING until the
 * user-side proofs land. Unknown ids degrade to "adapter shipped". */
const PLATFORM_STATUS: Record<string, { label: string; note: string }> = {
  youtube_shorts: {
    label: "YouTube Shorts",
    note: "live-proof — two real uploads proven 2026-12-10 (private read-back)",
  },
  tiktok: {
    label: "TikTok",
    note: "adapter shipped — live-proof pending (needs the TikTok developer app)",
  },
  instagram: {
    label: "Instagram Reels",
    note: "adapter shipped — live-proof pending (needs the R2 bucket + Meta app)",
  },
  manual: {
    label: "Manual export",
    note: "the local file — always available",
  },
};

export function ExportStage({
  regions,
  onMutated,
  selectedClipId,
  onSelectClip,
}: {
  regions: UiStudioRegion[];
  /** Re-fetch the studio envelope after a QC mutation (the region
   * badges are the server's truth — never a local fiction). */
  onMutated?: () => void;
  /** UX-3 (D-UX3-7): the URL clip selection — seeds/adopts when it is
   * a valid region (null/unknown = quiet fallback, zero-is-valid). */
  selectedClipId?: string | null;
  /** UX-3 (D-UX3-7): picker changes ride UP — StudioPage writes the
   * URL (the ONE selection channel, D-UX3-1). */
  onSelectClip?: (id: string) => void;
}) {
  const { toast, note } = useNotify();
  const [clipId, setClipId] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  /* cache-buster: a queued re-render replaces the rendered file on
     completion — bump the key so the player refetches instead of
     showing the old cut (the URL itself comes from the server). */
  const [nonce, setNonce] = useState(0);

  /* keep a valid selection as regions change; UX-3 (D-UX3-7): the URL
     clip seeds/adopts first (invalid id falls through quietly). */
  useEffect(() => {
    if (regions.length === 0) {
      setClipId(null);
      return;
    }
    setClipId((prev) => {
      if (
        selectedClipId != null &&
        regions.some((r) => r.clip_id === selectedClipId)
      ) {
        return selectedClipId;
      }
      return prev !== null && regions.some((r) => r.clip_id === prev)
        ? prev
        : regions[0].clip_id;
    });
  }, [regions, selectedClipId]);

  const region =
    regions.find((r) => r.clip_id === clipId) ?? regions[0] ?? null;
  const base =
    region !== null ? `/api/ui/clips/${encodeURIComponent(region.clip_id)}` : null;

  async function mutate(path: string, okFallback: string) {
    if (base === null || busy !== null) return;
    setBusy(path);
    try {
      const r = await postApi(`${base}${path}`);
      toast(r.message || okFallback, "ok");
      if (path === "/rerender") setNonce(Date.now());
      onMutated?.();
    } catch (e) {
      const text = e instanceof ApiError ? e.message : String(e);
      toast(text, "err");
      note(text, "err");
    } finally {
      setBusy(null);
    }
  }

  return (
    <div data-role="export-stage" className="min-w-0">
      <GlassPanel className="min-w-0 p-4 sm:p-6">
        <div className="flex min-w-0 flex-wrap items-center justify-between gap-2">
          <h2 className="text-xs font-semibold uppercase tracking-wide text-ink-soft">
            export
          </h2>
          {region !== null && region.rendered && (
            <span className="text-[0.6875rem] text-ink-soft">
              the rendered file IS the export — download it or post it
            </span>
          )}
        </div>

        {regions.length === 0 ? (
          <p className="mt-3 text-sm text-ink-soft">
            No clips yet — the selection stage fills this stage once the
            pipeline runs. Export is per clip: pick a rendered clip,
            download it, or open its posting sheet.
          </p>
        ) : region === null || region.video_url === undefined ? (
          <p className="mt-3 rounded-r1 border border-line bg-paper p-3 text-xs text-ink-soft">
            This server does not expose the export fields yet — restart
            the web service to load the current build.
          </p>
        ) : (
          <>
            {/* clip picker (ReframeStage/CaptionsStage pattern) */}
            <div className="mt-3 flex min-w-0 flex-wrap items-end gap-3">
              <label className="flex min-w-0 flex-col gap-1 text-xs font-medium text-ink-soft">
                clip
                <select
                  value={region.clip_id}
                  onChange={(e) => {
                    setClipId(e.target.value);
                    onSelectClip?.(e.target.value);
                  }}
                  aria-label="clip to export"
                  className="h-9 min-w-0 max-w-full rounded-r1 border border-line bg-card px-2 text-sm text-ink"
                >
                  {regions.map((r) => (
                    <option key={r.clip_id} value={r.clip_id}>
                      {(r.title ?? r.clip_id) +
                        ` · ${fmtTime(r.start)}–${fmtTime(r.end)}`}
                    </option>
                  ))}
                </select>
              </label>
              <div className="flex min-w-0 flex-wrap items-center gap-1.5 pb-0.5">
                <StateBadge state={region.status} />
                {region.rendered && <QuietBadge text="rendered" />}
                {region.format && (
                  <QuietBadge text={region.format} title="output format" />
                )}
                <QuietBadge
                  text={fmtTime(region.duration_s ?? region.end - region.start)}
                  title={
                    region.duration_s !== null && region.duration_s !== undefined
                      ? "rendered duration (render.json truth)"
                      : "cut-window length — not rendered yet"
                  }
                />
              </div>
            </div>

            {/* the video IS the export */}
            <div data-role="export-video" className="mt-4 min-w-0">
              <VideoPreview
                videoKey={`${region.clip_id}:${nonce}`}
                src={
                  nonce > 0
                    ? `${region.video_url}?t=${nonce}`
                    : region.video_url
                }
                poster={region.thumbnail_url}
                aspectRatio={
                  ASPECTS.find((a) => a.id === region.format)?.ratio ??
                  "9 / 16"
                }
                rendered={region.rendered}
                placeholderLabel="not rendered yet — queue a re-render below, then come back"
                maxHeight="62vh"
              />
            </div>

            {/* the level-3 action bar — every action rides an existing mirror */}
            <div className="mt-3 flex min-w-0 flex-wrap items-center gap-2">
              {region.rendered && (
                <a
                  data-role="export-download"
                  href={`${region.video_url}?download=1`}
                  download
                  title="download the rendered file (server-derived filename)"
                  className="glass-ctl inline-flex items-center gap-1.5 rounded-r1 border border-accent/50 bg-accent/10 px-3 py-1.5 text-xs font-semibold text-accent-deep hover:bg-accent/20"
                >
                  <Download size={13} aria-hidden /> download
                </a>
              )}
              <a
                data-role="export-post"
                href={`#/clip/${encodeURIComponent(region.clip_id)}/posting`}
                title="open the posting sheet — eligibility, dry-run default, typed LIVE confirm"
                className={anchorCls}
              >
                <Send size={13} aria-hidden /> Post…
              </a>
              <GlassButton
                type="button"
                disabled={busy !== null}
                title="queue a re-render of this clip (watch Activity)"
                onClick={() => void mutate("/rerender", "re-render queued")}
                icon={<RefreshCw size={13} aria-hidden />}
              >
                re-render
              </GlassButton>
              <span className="mx-1 h-5 w-px bg-line" aria-hidden />
              {region.status !== "approved" && (
                <GlassButton
                  type="button"
                  disabled={busy !== null}
                  onClick={() => void mutate("/approve", "clip approved")}
                  icon={<Check size={13} aria-hidden />}
                >
                  approve
                </GlassButton>
              )}
              {region.status !== "rejected" && (
                <GlassButton
                  type="button"
                  disabled={busy !== null}
                  onClick={() => void mutate("/reject", "clip rejected")}
                  icon={<X size={13} aria-hidden />}
                >
                  reject
                </GlassButton>
              )}
            </div>

            {/* platforms — the shipped vocabulary + honest proof status */}
            {(region.platforms ?? []).length > 0 && (
              <div className="mt-4 min-w-0 border-t border-line pt-3">
                <h3 className="text-[0.6875rem] font-semibold uppercase tracking-wide text-ink-soft">
                  platforms
                </h3>
                <ul className="mt-2 grid min-w-0 grid-cols-1 gap-1.5 sm:grid-cols-2">
                  {(region.platforms ?? []).map((p) => {
                    const meta = PLATFORM_STATUS[p] ?? {
                      label: p,
                      note: "adapter shipped",
                    };
                    return (
                      <li
                        key={p}
                        className="flex min-w-0 flex-col gap-0.5 rounded-r1 border border-line bg-paper px-3 py-2"
                      >
                        <span className="text-xs font-medium text-ink">
                          {meta.label}
                        </span>
                        <span className="text-[0.6875rem] text-ink-soft">
                          {meta.note}
                        </span>
                      </li>
                    );
                  })}
                </ul>
                <p className="mt-2 text-[0.6875rem] text-ink-soft">
                  Posting runs from each clip&apos;s posting sheet — dry-run
                  is the default and LIVE needs the clip id typed (the
                  server fails closed without it).
                </p>
              </div>
            )}

            <p className="mt-3 text-[0.6875rem] text-ink-soft">
              Fine trims, caption styling and layout live in the{" "}
              <a
                href={`#/clip/${encodeURIComponent(region.clip_id)}`}
                className="inline-flex items-center gap-0.5 text-ink underline decoration-line hover:text-accent-deep"
              >
                full clip editor <ExternalLink size={10} aria-hidden />
              </a>{" "}
              — this stage is the finish line, not the workbench.
            </p>
          </>
        )}
      </GlassPanel>
    </div>
  );
}