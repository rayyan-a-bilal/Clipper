/** studio-redesign S2 — the studio workspace shell (unified IA).
 *
 * ONE project workspace (audit §4) that hosts the experiences as
 * stages: source → discover → candidates → reframe → captions →
 * export. This lane ships the SHELL + the SOURCE stage (full-source
 * player with shot-marker bands + the clip-regions timeline); the
 * other stage panels are honest stubs until their lanes land (S3–S6).
 *
 * Layout law (liquid-glass §3): Level-2 GlassPanel workspace fills the
 * content column; the player is the hero; the stage rail is a Level-3
 * GlassTabs pill strip. The player is mounted at the WORKSPACE level —
 * switching stages never remounts it, so playback state survives
 * (the card's acceptance criterion). Stage state lives in the hash
 * (#/job/<id>/studio/<stage>) — back/forward and deep links work.
 *
 * UX-3 (studio-ux, 2026-12-16, D-UX3-1…7): the CLIP SELECTION is the
 * hash's optional /clip/<clipId> tail (parsed by lib/studionav.ts —
 * the ONE grammar copy) and the workspace grew a compact CLIP RAIL
 * (the user's sidebar suggestion, condensed — D-UX3-4): chip per clip,
 * click = select + seek the source playhead to the clip's start. The
 * workspace player stays SOURCE-ONLY (D-UX3-5 — element seek rides an
 * additive onMediaRef report); the clip-bearing stages seed from the
 * URL and report picker changes back up, so rail + pickers + URL can
 * never disagree. The full editor page is KEPT as an explicit
 * secondary destination (D-UX3-6) — in-studio clip clicks never
 * navigate away. */
import { ArrowLeft, Download, Film, MonitorPlay, SlidersHorizontal, Video, Volume2, VolumeX } from "lucide-react";
import { useRef, useCallback, useEffect, useState } from "react";

import { GlassCard, GlassPanel, GlassTabs, QuietBadge, StateBadge } from "../components/bits";
import { CandidatesStage } from "../components/CandidatesStage";
import { CaptionsStage } from "../components/CaptionsStage";
import { DiscoverStage } from "../components/DiscoverStage";
import { ExportStage } from "../components/ExportStage";
import { ReframeStage } from "../components/ReframeStage";
import { StudioAmbient } from "../components/StudioAmbient";
import { TrackingBoundary, type TrackingHostState } from "../components/TrackingBoundary";
import { VideoPreview } from "../components/VideoPreview";
import {
  ApiError,
  getJson,
  type UiStudioEnvelope,
  type UiStudioRegion,
} from "../lib/api";
import {
  AUDIO_STATE_VIEW,
  type AudioPlaybackState,
} from "../lib/audiostate";
import { studioClipHash } from "../lib/studionav";
import { fmtTime } from "../lib/util";

/** The six studio stages (audit §4 IA). Order = lifecycle order. */
const STAGES: { id: string; label: string }[] = [
  { id: "source", label: "Source" },
  { id: "discover", label: "Discover" },
  { id: "candidates", label: "Candidates" },
  { id: "reframe", label: "Reframe" },
  { id: "captions", label: "Captions" },
  { id: "export", label: "Export" },
];

export function StudioPage({
  jobId,
  stage,
  clipId,
}: {
  jobId: string;
  stage: string;
  /** UX-3 (D-UX3-1): the clip selection from the URL tail — the ONE
   * channel; null/unknown id = no selection (quiet zero-is-valid
   * fallback in the stages, D-UX3-7). */
  clipId?: string | null;
}) {
  const [data, setData] = useState<UiStudioEnvelope | null>(null);
  const [error, setError] = useState<string | null>(null);
  /* playhead on the source timeline (the proxy IS the source window —
     1:1 mapping; also proves playback survives stage switches). */
  const [vTime, setVTime] = useState(0);
  /* S4b: the reframe stage lifts the selected clip's tracking overlay
     so the boundary can ride THIS player (S2 invariant: stage switches
     never remount the player — the boundary is a child, not a second
     <video>). Null = no boundary (zero-is-valid). */
  const [tracking, setTracking] = useState<TrackingHostState | null>(null);
  /* UX-2 (D-UX2-2/3): the companion-audio state reported by the shared
     player — null until the first report; the chip renders the honest
     fallback (track present = ready, absent = video only) meanwhile. */
  const [audioState, setAudioState] = useState<AudioPlaybackState | null>(null);

  const load = useCallback(async () => {
    try {
      const env = await getJson<UiStudioEnvelope>(
        `/api/ui/jobs/${encodeURIComponent(jobId)}/studio`,
      );
      setData(env);
      setError(null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    }
  }, [jobId]);

  useEffect(() => {
    void load();
  }, [load]);

  const jobHref = `#/job/${encodeURIComponent(jobId)}`;
  /* UX-3 (D-UX3-1): the hash is the ONE selection channel — stage
     switches CARRY the clip tail, clip selections CARRY the stage. */
  const setStage = (id: string) => {
    window.location.hash = studioClipHash(jobId, id, clipId ?? null);
  };
  const selectClip = (id: string | null) => {
    window.location.hash = studioClipHash(jobId, stage, id);
  };
  /* UX-3 (D-UX3-5): additive element seek — the workspace player
     stays source-only; "navigate to that point" = playhead to the
     clip's start (best effort before metadata loads; the browser
     applies it on load). */
  const playerRef = useRef<HTMLVideoElement | null>(null);
  const seekTo = (sec: number) => {
    const el = playerRef.current;
    if (el) el.currentTime = sec;
  };
  const selectClipAndSeek = (c: UiStudioRegion) => {
    selectClip(c.clip_id);
    seekTo(c.start);
  };

  if (error) {
    return (
      <div className="rounded border border-err/40 bg-card p-6 text-sm text-err">
        {error}{" "}
        <a href={jobHref} className="underline">
          back to the job
        </a>
      </div>
    );
  }
  if (!data) {
    return (
      <p className="p-6 text-sm text-ink-soft" role="status">
        loading studio…
      </p>
    );
  }

  const job = data.job;
  const span = data.duration_s ?? 0;

  /* UX-2 (D-UX2-3): the honest audio chip — quiet for the healthy
     states, tinted only when something is actually wrong (state =
     text colour, no fills). The R3 editor never renders this. */
  const aState: AudioPlaybackState =
    audioState ?? (data.audio_url ? "on" : "none");
  const aView = AUDIO_STATE_VIEW[aState];
  const aTone =
    aState === "blocked"
      ? "text-warn"
      : aState === "error"
        ? "text-err"
        : "text-ink-soft";
  const aIcon =
    aState === "on" ? (
      <Volume2 size={12} aria-hidden />
    ) : aState === "none" ? (
      <Video size={12} aria-hidden />
    ) : (
      <VolumeX size={12} aria-hidden />
    );

  return (
    <div className="flex min-w-0 flex-col gap-4">
      {/* T3 (D-T3-1): ambient proxy video behind the glass — zero-is-valid
          (no proxy, no layer). Studio-only scope; other pages keep the
          static S1 washes. */}
      {data.has_proxy && data.proxy_url && <StudioAmbient src={data.proxy_url} />}
      <GlassPanel className="min-w-0 p-4 sm:p-6">
        {/* head */}
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          <a
            href={jobHref}
            className="inline-flex items-center gap-1 text-xs font-medium text-ink-soft hover:text-ink"
          >
            <ArrowLeft size={13} aria-hidden /> job
          </a>
          <h1
            className="min-w-0 flex-1 truncate text-xl font-semibold tracking-tight"
            title={job.title}
          >
            {job.title}
          </h1>
          {/* SX-2 (D-SX2-6): projects started from the vault link back to
              the source in the grid — the sanctioned `#/sources?source=`
              deep link (F1 `?filter=` precedent; unknown id → full
              grid). Absent source_id (pre-SX-2 / direct intake) renders
              nothing — zero-is-valid. */}
          {job.source_id && (
            <a
              href={`#/sources?source=${job.source_id}`}
              className="text-xs font-medium text-ink-soft hover:text-accent-deep"
              title="this project was started from a vault source — open it in the sources grid"
              data-role="source-link"
            >
              from source
            </a>
          )}
          <StateBadge state={job.state} />
          {data.duration_s !== null && (
            <QuietBadge
              text={fmtTime(data.duration_s)}
              title="source duration"
            />
          )}
        </div>

        {/* stage rail — level-3 glass pills */}
        <div className="mt-3 min-w-0">
          <GlassTabs
            tabs={STAGES}
            active={stage}
            onSelect={setStage}
            label="studio stages"
          />
        </div>

        {/* the player — workspace-level, mounted once: playback state
            survives every stage switch (card acceptance) */}
        <div className="mt-4 min-w-0 rounded-r1 bg-panel p-2">
          {data.has_proxy && data.proxy_url ? (
            <VideoPreview
              videoKey={jobId}
              src={data.proxy_url}
              audioSrc={data.audio_url ?? undefined}
              aspectRatio="16 / 9"
              rendered
              placeholderLabel=""
              onTimeUpdate={(el) => setVTime(el.currentTime)}
              onAudioState={setAudioState}
              onMediaRef={(el) => {
                playerRef.current = el;
              }}
            >
              {tracking !== null && (
                <TrackingBoundary
                  overlay={tracking.overlay}
                  clipStart={tracking.clipStart}
                  clipEnd={tracking.clipEnd}
                  subjects={tracking.subjects}
                />
              )}
            </VideoPreview>
          ) : (
            <div className="flex aspect-video w-full flex-col items-center justify-center gap-2 rounded-r1 text-center text-sm text-ink-soft">
              <Film size={28} aria-hidden />
              <p>No preview yet — run the pipeline to generate one.</p>
            </div>
          )}
        </div>
        {/* G7 (T1mirror): the D2 source download affordance, ported — the
            D1 ?download=1 route serves a server-derived "…-source" file
            name; never a user-supplied one. UX-2 (D-UX2-3): the honest
            audio-state chip rides this row — real element state only,
            zero-is-valid (no audio.wav = quiet "video only"). */}
        {data.has_proxy && data.proxy_url && (
          <div className="mt-2 flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1">
            <a
              href={`${data.proxy_url}?download=1`}
              download
              title="download the source file"
              className="inline-flex items-center gap-1 text-xs text-ink-soft hover:text-ink"
            >
              download source <Download size={11} aria-hidden />
            </a>
            <span
              data-role="audio-state"
              title={aView.title}
              className={`inline-flex items-center gap-1 whitespace-nowrap text-xs font-medium ${aTone}`}
            >
              {aIcon} {aView.label}
            </span>
          </div>
        )}
        {/* UX-3 (D-UX3-4): the CLIP RAIL — the user's sidebar suggestion,
            condensed. Lives with the player (never unmounts), visible
            from every stage; chip = select + seek the source playhead.
            The rendered dot is the envelope's own verdict — zero-is-
            valid, never re-derived. */}
        {data.clips.length > 0 && (
          <div data-role="clip-rail" className="mt-3 min-w-0">
            <div className="mb-1 text-[0.6875rem] font-semibold uppercase tracking-wide text-ink-soft">
              clips
            </div>
            <div
              role="group"
              aria-label="clip selection"
              className="flex min-w-0 gap-1.5 overflow-x-auto pb-1"
            >
              {data.clips.map((c) => {
                const selected = c.clip_id === clipId;
                return (
                  <button
                    key={c.clip_id}
                    type="button"
                    aria-pressed={selected}
                    title={`${c.title ?? c.clip_id} — ${fmtTime(c.start)}–${fmtTime(c.end)}${c.rendered ? " · rendered" : ""} (select — playhead to the clip start)`}
                    onClick={() => selectClipAndSeek(c)}
                    className={`inline-flex shrink-0 items-center gap-1.5 rounded-r1 border px-2.5 py-1 text-xs font-medium ${
                      selected
                        ? "border-accent-deep bg-accent/15 text-ink"
                        : "border-line bg-paper text-ink-soft hover:text-ink"
                    }`}
                  >
                    <span className="max-w-44 truncate">
                      {c.title ?? c.clip_id}
                    </span>
                    {c.rendered && (
                      <span
                        aria-hidden
                        title="rendered"
                        className="size-1.5 shrink-0 rounded-full bg-accent-deep"
                      />
                    )}
                  </button>
                );
              })}
            </div>
          </div>
        )}
      </GlassPanel>

      {/* stage panel — the only part that swaps between stages */}
      {stage === "source" ? (
        <SourceStage
          data={data}
          span={span}
          vTime={vTime}
          selectedClipId={clipId ?? null}
          onSelectClip={selectClipAndSeek}
        />
      ) : stage === "reframe" ? (
        <ReframeStage
          jobId={jobId}
          regions={data.clips}
          hasProxy={data.has_proxy}
          proxyUrl={data.proxy_url}
          vTime={vTime}
          onTracking={setTracking}
          onMutated={load}
          selectedClipId={clipId ?? null}
          onSelectClip={selectClip}
        />
      ) : stage === "candidates" ? (
        /* F5 (D-F5-1): the registry renders from the studio envelope the
           page ALREADY holds — zero new fetch families; navigation-only
           (D-F5-2), the stage never mutates. UX-3 (D-UX3-3): joined
           rows link IN-STUDIO via the destination law. */
        <CandidatesStage
          jobId={jobId}
          registry={data.registry}
          mode={data.job.mode}
          regions={data.clips}
        />
      ) : stage === "discover" ? (
        /* F6 (D-F6-1…3): the S6a eval verdict is EVAL-PENDING — the
           stage states the honest status (design, frozen eval bar,
           unblock path) instead of shipping fake UI over hypothetical
           discovery data. The built stage ships only on a GO verdict. */
        <DiscoverStage />
      ) : stage === "captions" ? (
        <CaptionsStage
          jobId={jobId}
          regions={data.clips}
          selectedClipId={clipId ?? null}
          onSelectClip={selectClip}
        />
      ) : stage === "export" ? (
        <ExportStage
          regions={data.clips}
          onMutated={load}
          selectedClipId={clipId ?? null}
          onSelectClip={selectClip}
        />
      ) : (
        <StageStub stage={stage} />
      )}
    </div>
  );
}

/* -- source stage -------------------------------------------------------- */

function SourceStage({
  data,
  span,
  vTime,
  selectedClipId,
  onSelectClip,
}: {
  data: UiStudioEnvelope;
  span: number;
  vTime: number;
  /** UX-3 (D-UX3-1): the URL clip selection (null = none). */
  selectedClipId: string | null;
  /** UX-3 (D-UX3-3.2): select + seek — the region click STAYS on the
   * source stage; that IS "that point within the studio" here. */
  onSelectClip: (region: UiStudioRegion) => void;
}) {
  const pct = (sec: number) => (span > 0 ? (sec / span) * 100 : 0);
  return (
    <GlassPanel className="min-w-0 p-4 sm:p-6">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-ink-soft">
          source timeline
        </h2>
        <span className="font-mono text-[0.6875rem] tabular-nums text-ink-soft">
          {fmtTime(vTime)}
          {span > 0 && ` / ${fmtTime(span)}`}
        </span>
      </div>

      {span > 0 ? (
        <div
          className="relative h-12 w-full select-none overflow-hidden rounded-r1 border border-line bg-paper"
          role="img"
          aria-label="source timeline — shot boundaries and clip regions"
        >
          {/* shot boundaries (orientation only) */}
          {data.markers.map((m, i) => (
            <div
              key={i}
              title="detected shot boundary"
              className="absolute inset-y-0 w-px bg-ink-soft/40"
              style={{ left: `${pct(m.start)}%` }}
            />
          ))}
          {/* clip regions — plan windows; UX-3 (D-UX3-3.2): click =
              select + seek (no navigation away from the studio) */}
          {data.clips.map((c) => {
            const selected = c.clip_id === selectedClipId;
            return (
              <button
                key={c.clip_id}
                type="button"
                aria-pressed={selected}
                title={`${c.title ?? c.clip_id} — ${fmtTime(c.start)}–${fmtTime(c.end)} (select — playhead to the clip start)`}
                aria-label={`${c.title ?? c.clip_id}: ${fmtTime(c.start)} to ${fmtTime(c.end)}`}
                onClick={() => onSelectClip(c)}
                className={`absolute inset-y-1 rounded-sm border ${
                  selected
                    ? "border-accent-deep bg-accent/40"
                    : "border-accent-deep/60 bg-accent/15 hover:bg-accent/30"
                }`}
                style={{
                  left: `${pct(c.start)}%`,
                  width: `${Math.max(pct(c.end) - pct(c.start), 0.4)}%`,
                }}
              />
            );
          })}
          {/* playhead (source timeline — the proxy is 1:1) */}
          {vTime > 0 && span > 0 && vTime <= span && (
            <div
              aria-hidden
              className="pointer-events-none absolute inset-y-0 w-0.5 bg-accent-deep"
              style={{ left: `${pct(vTime)}%` }}
            />
          )}
        </div>
      ) : (
        <p className="rounded-r1 border border-line bg-paper p-3 text-xs text-ink-soft">
          No duration known yet — the job has not been probed. The timeline
          appears once the pipeline has measured the source.
        </p>
      )}

      {/* clip regions list */}
      {data.clips.length > 0 ? (
        <ul className="mt-3 flex min-w-0 flex-col gap-1.5">
          {data.clips.map((c) => (
            <RegionRow
              key={c.clip_id}
              region={c}
              selected={c.clip_id === selectedClipId}
              onSelect={() => onSelectClip(c)}
            />
          ))}
        </ul>
      ) : (
        <p className="mt-3 text-xs text-ink-soft">
          No clips yet — the selection stage fills this timeline with clip
          regions once the pipeline runs.
        </p>
      )}
      <p className="mt-3 text-[0.6875rem] text-ink-soft">
        Shot boundaries are detected cuts, shown for orientation. Dragging
        clip windows on the full source arrives with the reframe stage.
      </p>
    </GlassPanel>
  );
}

function RegionRow({
  region,
  selected,
  onSelect,
}: {
  region: UiStudioRegion;
  selected: boolean;
  onSelect: () => void;
}) {
  return (
    <li className="flex min-w-0 flex-wrap items-center gap-2 rounded-r1 border border-line bg-paper px-3 py-2">
      {/* UX-3 (D-UX3-3.2): the row selects + seeks IN PLACE — the
          full editor stays an explicit SECONDARY link (D-UX3-6). */}
      <button
        type="button"
        onClick={onSelect}
        aria-pressed={selected}
        title={
          selected
            ? "selected — playhead at the clip start"
            : "select this clip — playhead to its start"
        }
        className={`inline-flex min-w-0 items-center gap-1.5 text-sm font-medium hover:text-accent-deep ${
          selected ? "text-accent-deep" : "text-ink"
        }`}
      >
        <MonitorPlay size={14} aria-hidden />
        <span className="truncate">{region.title ?? region.clip_id}</span>
      </button>
      <StateBadge state={region.status} />
      {region.rendered && <QuietBadge text="rendered" />}
      <span className="ml-auto font-mono text-[0.6875rem] tabular-nums text-ink-soft">
        {fmtTime(region.start)} – {fmtTime(region.end)}
      </span>
      <a
        href={`#/clip/${encodeURIComponent(region.clip_id)}`}
        title="open the full clip editor"
        aria-label={`open the full clip editor for ${region.title ?? region.clip_id}`}
        className="inline-flex shrink-0 items-center text-ink-soft hover:text-accent-deep"
      >
        <SlidersHorizontal size={13} aria-hidden />
      </a>
    </li>
  );
}

/* -- honest stubs (every stage now has its own lane; the fallback
   below covers any stage that appears before its lane lands) --------- */

const STUBS: Record<string, { title: string; body: string }> = {};

function StageStub({ stage }: { stage: string }) {
  const stub = STUBS[stage] ?? {
    title: stage,
    body: "This stage is not wired up yet.",
  };
  return (
    <GlassCard className="min-w-0 p-4 sm:p-6">
      <h2 className="text-xs font-semibold uppercase tracking-wide text-ink-soft">
        {stub.title}
      </h2>
      <p className="mt-2 max-w-prose text-sm text-ink-soft">{stub.body}</p>
    </GlassCard>
  );
}