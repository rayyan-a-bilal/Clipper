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
import { ArrowLeft, AudioLines, Clapperboard, Download, Film, MonitorPlay, Scissors, SlidersHorizontal, Video, Volume2, VolumeX } from "lucide-react";
import { useRef, useCallback, useEffect, useState } from "react";

import { GlassCard, GlassPanel, GlassTabs, QuietBadge, StateBadge } from "../components/bits";
import { CandidatesStage } from "../components/CandidatesStage";
import { CaptionsStage } from "../components/CaptionsStage";
import { DiscoverStage } from "../components/DiscoverStage";
import { ExportStage } from "../components/ExportStage";
import { ReframeStage } from "../components/ReframeStage";
import { SourceControls } from "../components/SourceControls";
import { StudioAmbient } from "../components/StudioAmbient";
import { TrackingBoundary, type TrackingHostState } from "../components/TrackingBoundary";
import { GlassButton } from "../components/GlassButton";
import { VideoPreview } from "../components/VideoPreview";
import {
  ApiError,
  getJson,
  postApi,
  postJson,
  type UiStudioEnvelope,
  type UiStudioRegion,
} from "../lib/api";
import {
  AUDIO_STATE_VIEW,
  type AudioPlaybackState,
} from "../lib/audiostate";
import { FORMAT_OPTIONS, formatLabel } from "../lib/formats";
import { useNotify } from "../lib/notify";
import { runView, type ActionButtonView } from "../lib/runview";
import {
  clampWindow,
  MIN_DRAG_S,
  nudgeEdge,
  nudgeChip,
  appendChip,
  removeChip,
  okChips,
  chipVerdict,
  pctToSec,
  windowVerdict,
  type ClipWindow,
  type RangeChip,
} from "../lib/manualclip";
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
  /* SX-5 (D-SX5-1/2): the mounted player ELEMENTS reported by
     VideoPreview — the custom SourceControls bar drives playback on the
     video element and volume on the companion audio element through
     these references (never by DOM query). Null until mount. */
  const [videoEl, setVideoEl] = useState<HTMLVideoElement | null>(null);
  const [audioEl, setAudioEl] = useState<HTMLAudioElement | null>(null);
  /* CF-4 (D-CF-4-3): the ONE editor-overlay host — a child div inside
     the workspace player that the reframe editors (manual crop /
     subject pick) portal their interactive overlay into. Overlays may
     CONTROL the player; they never mount their own (D-CF-0b). Null
     until mount (or when there is no player — no proxy). */
  const [editorHost, setEditorHost] = useState<HTMLDivElement | null>(null);
  /* CF-4 (D-CF-4-5): the workspace player's intrinsic dims — the
     reframe editors' cell math reads THESE (the panel-local players'
     metadata reports died with the players). */
  const [videoDims, setVideoDims] = useState<{ w: number; h: number } | null>(
    null,
  );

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

  /* SX-3 (D-SX3-6): while the job is queued/running the studio QUIET-
     POLLS the envelope (2.5 s, wake-on-visible) so a run started from
     anywhere (job page, auto-clip button) converges HERE — this is also
     the SX-2 "Make clips by hand" handoff landing (the watcher used to
     need a navigation; now the state simply updates). Terminal states
     stop the poll — zero-is-valid, never a forever-timer. */
  const jobState = data?.job.state ?? null;
  useEffect(() => {
    if (jobState !== "queued" && jobState !== "running") return;
    const h = setInterval(() => {
      if (document.hidden) return;
      void load();
    }, 2500);
    return () => clearInterval(h);
  }, [jobState, load]);

  /* SX-3 (D-SX3-6): auto-clip = the EXISTING G3 mirrors (queued ->
     /run, failed -> /rerun). Busy 409s surface verbatim (double-submit
     safety is the server's RunBusy check, not this button).
     SU-3 (D-SU3-3): when the picker holds a format DIFFERENT from the
     job's current one, the EXISTING Q4/V0 job-format mirror runs FIRST
     (fresh plans inherit jobs.format — the Q4 law; the G3 mirrors stay
     knob-free). Pick === current (or the sentinel) SKIPS the write —
     the run is today's byte-identical behaviour. A failed format step
     surfaces verbatim and the run NEVER fires (one try wraps both). */
  const { toast } = useNotify();
  const [starting, setStarting] = useState(false);
  const [formatPick, setFormatPick] = useState("");
  const autoClip = async () => {
    const retry = runView(jobState ?? "").retry;
    setStarting(true);
    try {
      const target =
        formatPick && formatPick !== (data?.job.format ?? "")
          ? formatPick
          : "";
      if (target) {
        await postApi(`/api/ui/jobs/${encodeURIComponent(jobId)}/format`, {
          format: target,
        });
      }
      const res = await postJson<{ ok: boolean; message?: string }>(
        `/api/ui/jobs/${encodeURIComponent(jobId)}/${retry ? "rerun" : "run"}`,
        {},
      );
      toast(res.message ?? (retry ? "re-run queued." : "run queued."), "ok");
      void load();
    } catch (e) {
      toast(e instanceof ApiError ? e.message : String(e), "err");
    } finally {
      setStarting(false);
    }
  };

  /* CF-2 (D-CF-2-5, clip-flow simplify 2026-12-18): "Generate transcript"
     means TRANSCRIPT — the NEW /transcribe mirror runs a stop-after
     transcript-only pipeline (no candidates, no clips; D-CF-2-4). The
     SU-1 D-SU1-2 "no new endpoint" law is SUPERSEDED by the card;
     Auto-clip keeps the full pipeline via the existing G3 mirrors. */
  const transcribeOnly = async () => {
    setStarting(true);
    try {
      const res = await postJson<{ ok: boolean; message?: string }>(
        `/api/ui/jobs/${encodeURIComponent(jobId)}/transcribe`,
        {},
      );
      toast(
        res.message ?? "Transcription queued — transcript only.",
        "ok",
      );
      void load();
    } catch (e) {
      toast(e instanceof ApiError ? e.message : String(e), "err");
    } finally {
      setStarting(false);
    }
  };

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

  /* SX-3 (D-SX3-6) + SU-1 (D-SU1-1): ONE run view (lib/runview.ts)
     feeds BOTH buttons. queued -> run, failed -> rerun (retry
     semantics), running -> a disabled honest label; awaiting_qc/done
     have NO button (the pipeline already ran — re-running is the job
     page's explicit choice). */
  const rv = runView(job.state);
  const autoClipView: ActionButtonView =
    rv.available || rv.running
      ? {
          show: true,
          label: rv.retry
            ? "Auto-clip — retry"
            : rv.running
              ? "Running…"
              : "Auto-clip",
          disabled: starting || rv.running,
          title: rv.retry
            ? "re-run the full pipeline (the EXISTING rerun semantics)"
            : rv.running
              ? "the pipeline is running on this job"
              : "run the full pipeline — AI candidates land in the Clips stages",
        }
      : { show: false, label: "", disabled: true, title: "" };

  /* SU-1 (D-SU1-3, honesty law): the manual-clip gate note becomes an
     ACTION. CF-2 (D-CF-2-5) re-scoped it: the button fires the page-owned
     transcribeOnly → the NEW /transcribe mirror (transcription ONLY —
     the SU-1 tooltip "run the pipeline — the transcript stage runs
     first" lied about scope and is gone). Running shows the same
     honest disabled label; when the job state offers no run affordance
     the button HIDES — SourceStage's fallback copy survives, so the
     note never lies about a fix that isn't available. Create itself
     stays gated on transcribe done (D-SX3-5); convergence rides the
     existing 2.5 s poll (D-SU1-4). */
  const transcriptView: ActionButtonView = {
    show: rv.available || rv.running,
    label: rv.running ? "Running…" : "Generate transcript",
    disabled: starting || rv.running,
    title: rv.retry
      ? "re-runs transcription only — no candidates, no clips (Auto-clip retries the full pipeline)"
      : rv.running
        ? "the pipeline is running on this job — the note clears when the transcript lands"
        : "runs transcription only — no candidates, no clips; Create clip unlocks when the transcript lands (Auto-clip still runs the full pipeline)",
  };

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
            <>
              <VideoPreview
                videoKey={jobId}
                src={data.proxy_url}
                audioSrc={data.audio_url ?? undefined}
                aspectRatio="16 / 9"
                rendered
                placeholderLabel=""
                /* SX-5 (D-SX5-1): the source stage opts OUT of native
                   controls — the custom glass bar below replaces them;
                   every other VideoPreview consumer keeps the default. */
                nativeControls={false}
                onTimeUpdate={(el) => setVTime(el.currentTime)}
                onLoadedMetadata={(el) => {
                  if (el.videoWidth > 0 && el.videoHeight > 0) {
                    setVideoDims({ w: el.videoWidth, h: el.videoHeight });
                  }
                }}
                onAudioState={setAudioState}
                onMediaRef={(el) => {
                  playerRef.current = el;
                  setVideoEl(el);
                }}
                onAudioRef={setAudioEl}
              >
                {tracking !== null && (
                  <TrackingBoundary
                    overlay={tracking.overlay}
                    clipStart={tracking.clipStart}
                    clipEnd={tracking.clipEnd}
                    subjects={tracking.subjects}
                  />
                )}
                {/* CF-4 (D-CF-4-3): the ONE editor-overlay host — empty
                    and pointer-events-none until a reframe editor
                    portals into it (never a second player). */}
                <div
                  ref={setEditorHost}
                  data-role="player-editor-host"
                  className="pointer-events-none absolute inset-0"
                />
              </VideoPreview>
              {/* SX-5 (D-SX5-5): pure UI over element truth — zero
                  backend change; the UX-2 chip row below stays as-is. */}
              <SourceControls
                videoEl={videoEl}
                audioEl={audioEl}
                hasAudio={data.audio_url !== null}
                duration={data.duration_s}
              />
            </>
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
          onAutoClip={() => void autoClip()}
          onTranscribe={() => void transcribeOnly()}
          autoClip={autoClipView}
          transcript={transcriptView}
          formatPick={formatPick}
          onFormatPick={setFormatPick}
          jobFormat={data.job.format ?? null}
          onMutated={load}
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
          editorHost={editorHost}
          videoDims={videoDims}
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
  onAutoClip,
  onTranscribe,
  autoClip,
  transcript,
  formatPick,
  onFormatPick,
  jobFormat,
  onMutated,
}: {
  data: UiStudioEnvelope;
  span: number;
  vTime: number;
  /** UX-3 (D-UX3-1): the URL clip selection (null = none). */
  selectedClipId: string | null;
  /** UX-3 (D-UX3-3.2): select + seek — the region click STAYS on the
   * source stage; that IS "that point within the studio" here. */
  onSelectClip: (region: UiStudioRegion) => void;
  /** SX-3 (D-SX3-6): the auto-clip trigger (run/rerun, page-owned). */
  onAutoClip: () => void;
  /** CF-2 (D-CF-2-5): the transcript-only trigger (the NEW /transcribe
   * mirror, page-owned) — NOT the full pipeline. */
  onTranscribe: () => void;
  /** SX-3 (D-SX3-6): the page-computed button view (state + busy). */
  autoClip: ActionButtonView;
  /** SU-1 (D-SU1-3): the page-computed Generate-transcript view (the
   * same run vocabulary); show=false renders the fallback copy only. */
  transcript: ActionButtonView;
  /** SU-3 (D-SU3-3): the output-format pick for the auto-clip start
   * ("" = leave the job's format alone) + the job's CURRENT format
   * (null = unknown → the honest sentinel copy). */
  formatPick: string;
  onFormatPick: (v: string) => void;
  jobFormat: string | null;
  /** SX-3 (D-SX3-3): envelope reload after a committed manual clip. */
  onMutated: () => void;
}) {
  const pct = (sec: number) => (span > 0 ? (sec / span) * 100 : 0);
  const { toast } = useNotify();

  /* SX-3 (D-SX3-1): manual mode is a TOGGLE, off by default — off =
     today's behaviour exactly. The draft window lives only while the
     toggle is on; turning it off discards the draft (honest zero). */
  const [manual, setManual] = useState(false);
  const [draft, setDraft] = useState<ClipWindow | null>(null);
  /* SU-2 (D-SU2-1/2): the RANGE QUEUE — every committed drag APPENDS a
     chip (the user's ask 4: a new selection never destroys a prior
     one). The queue is the multi-range selection; Create loops it. */
  const [chips, setChips] = useState<RangeChip[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const nextIdRef = useRef(1);
  const [creating, setCreating] = useState(false);
  const trackRef = useRef<HTMLDivElement | null>(null);
  const dragRef = useRef<{ anchor: number } | null>(null);
  /* SU-2 (CDP-caught): the commit reads the draft at pointerup — a
     ref mirror keeps the LATEST window even when events land between
     renders (the state closure can be one frame stale). */
  const draftRef = useRef<ClipWindow | null>(null);
  const commitDraft = (win: ClipWindow | null) => {
    draftRef.current = win;
    setDraft(win);
  };

  /* D-SX3-5 readiness: the V0 core needs sentences.json — the
     transcribe stage done IS the readiness law. Dragging still
     previews without it; only Create gates. */
  const transcribeDone =
    data.stages.find((s) => s.name === "transcribe")?.done ?? false;
  const verdict = draft ? windowVerdict(draft.start, draft.end) : null;
  /* D-SU2-7 (re-aim of D-SX3-5): the Create gate is the OK-SET gate —
     at least one queued chip passes the local verdict AND the
     transcript is done. The server stays the sole authority. */
  const ok = okChips(chips);
  const selectedChip = chips.find((c) => c.id === selectedId) ?? null;
  const canCreate =
    okChips(chips).length > 0 && transcribeDone && !creating;

  const timeAt = (clientX: number) => {
    const el = trackRef.current;
    if (!el || span <= 0) return 0;
    const r = el.getBoundingClientRect();
    return pctToSec(((clientX - r.left) / r.width) * 100, span);
  };

  const onPointerDown = (e: React.PointerEvent) => {
    if (!manual || span <= 0 || e.button !== 0) return;
    /* clip-region chips keep their own click contract (D-SX3-2) —
       a drag that starts ON a chip selects, never drafts. */
    if ((e.target as HTMLElement).closest("button")) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    const t = timeAt(e.clientX);
    dragRef.current = { anchor: t };
    commitDraft({ start: t, end: t });
  };
  const onPointerMove = (e: React.PointerEvent) => {
    if (!dragRef.current) return;
    const t = timeAt(e.clientX);
    commitDraft(clampWindow(dragRef.current.anchor, t, span));
  };
  const onPointerUp = () => {
    dragRef.current = null;
    /* D-SU2-2 (ask 4): a real drag COMMITS the draft into the queue —
       append + select + clear the draft; prior selections survive by
       construction. D-SX3-2 survives: a click / sub-MIN_DRAG_S drag is
       not a range — it only clears the draft (no stuck sliver). */
    const d = draftRef.current;
    if (d !== null && d.end - d.start >= MIN_DRAG_S) {
      const id = nextIdRef.current++;
      setChips((q) => appendChip(q, d, id));
      setSelectedId(id);
    }
    commitDraft(null);
  };
  const nudge = (edge: "start" | "end", delta: number) => {
    const d = draftRef.current;
    if (d !== null) commitDraft(nudgeEdge(d, edge, delta, span));
  };

  /* D-SU2-5: Create loops the OK set through the EXISTING V0 mirror
     SEQUENTIALLY — per-item success removes the chip, failure keeps it
     with a verbatim error toast, then ONE honest summary. The server's
     strict gate is the sole authority; there is no fake per-chip
     rollback control. */
  const createAll = async () => {
    const targets = okChips(chips);
    setCreating(true);
    let created = 0;
    let failed = 0;
    for (const chip of targets) {
      try {
        const res = await postJson<{ ok: boolean; message?: string }>(
          `/api/ui/jobs/${encodeURIComponent(data.job.job_id)}/clip-from-window`,
          { start: chip.start, end: chip.end },
        );
        created += 1;
        toast(res.message ?? "Clip created.", "ok");
        setChips((q) => removeChip(q, chip.id));
        if (selectedId === chip.id) setSelectedId(null);
      } catch (e) {
        failed += 1;
        toast(e instanceof ApiError ? e.message : String(e), "err");
      }
    }
    toast(`${created} created · ${failed} failed`, failed > 0 ? "err" : "ok");
    onMutated();
    setCreating(false);
  };
  const clearAll = () => {
    setChips([]);
    setSelectedId(null);
  };

  return (
    <GlassPanel className="min-w-0 p-4 sm:p-6">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-ink-soft">
          source timeline
        </h2>
        <div className="flex flex-wrap items-center gap-2">
          {autoClip.show && (
            /* SP-6 (D-SP6-5): the pill actions ride the GlassButton
             * primitive; auto-clip keeps its F2 secondary look (the
             * old class string WAS the secondary lockup). */
            <GlassButton
              type="button"
              data-role="auto-clip"
              variant="secondary"
              disabled={autoClip.disabled}
              title={autoClip.title}
              onClick={onAutoClip}
              icon={<Clapperboard size={13} aria-hidden />}
            >
              {autoClip.label}
            </GlassButton>
          )}
          {autoClip.show && (
            /* SU-3 (D-SU3-6): the picker renders ONLY while the run
               affordance exists — a format pick with no run to start
               belongs to the job settings / reframe surfaces. */
            <select
              value={formatPick}
              onChange={(e) => onFormatPick(e.target.value)}
              disabled={autoClip.disabled}
              aria-label="Output format for the auto-clip start"
              data-role="format-pick"
              title={
                jobFormat
                  ? "output format for the clips this run creates — the job's format updates when you start"
                  : "output format for the clips this run creates"
              }
              className="glass-ctl inline-flex items-center rounded-pill border border-glass-edge bg-glass-2 px-2 py-1 text-xs font-medium text-ink disabled:opacity-50"
            >
              <option value="">
                {jobFormat
                  ? `Job format — ${formatLabel(jobFormat)} (current)`
                  : "Job default format"}
              </option>
              {FORMAT_OPTIONS.map((o) => (
                <option key={o.value} value={o.value}>
                  {o.label}
                </option>
              ))}
            </select>
          )}
          {/* SP-6: the manual toggle rides the F8 chip variant — the
           * pressed state is the primitive's SWAP (D-SP6-3), never a
           * class merge. The timeline domain grammar (clip-region
           * buttons, chips, RegionRow) stays bespoke (D-SP6-4). */}
          <GlassButton
            type="button"
            variant="chip"
            active={manual}
            data-role="manual-clip-toggle"
            aria-pressed={manual}
            disabled={span <= 0}
            title={
              span <= 0
                ? "unknown source duration — the timeline needs the probe first"
                : manual
                  ? "turn manual mode off — the draft is discarded"
                  : "manual mode — drag a range on the timeline to make a clip by hand (any length)"
            }
            icon={<Scissors size={13} aria-hidden />}
            onClick={() => {
              setManual((m) => !m);
              /* honest zero (D-SU2-2): off discards draft AND queue. */
              commitDraft(null);
              setChips([]);
              setSelectedId(null);
            }}
          >
            {manual ? "Manual mode on" : "Manual clip"}
          </GlassButton>
          <span className="font-mono text-[0.6875rem] tabular-nums text-ink-soft">
            {fmtTime(vTime)}
            {span > 0 && ` / ${fmtTime(span)}`}
          </span>
        </div>
      </div>

      {span > 0 ? (
        <div
          ref={trackRef}
          data-role={manual ? "manual-track" : undefined}
          className={`relative h-12 w-full select-none overflow-hidden rounded-r1 border border-line bg-paper ${
            manual ? "cursor-crosshair touch-none" : ""
          }`}
          role="img"
          aria-label={
            manual
              ? "source timeline — drag to pick a manual clip range"
              : "source timeline — shot boundaries and clip regions"
          }
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={onPointerUp}
          onPointerCancel={onPointerUp}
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
          {/* SU-2 (D-SU2-2/3): committed ranges — click selects; the
              selected chip carries the nudge handles. Gate-failing
              chips render warn-tinted (D-SU2-4). Buttons keep the
              D-SX3-2 law: a drag starting ON a chip never drafts. */}
          {manual && chips.map((c) => {
            const sel = c.id === selectedId;
            const chipOk = chipVerdict(c) === "ok";
            return (
              <button
                key={c.id}
                type="button"
                data-role="manual-chip"
                data-chip-id={c.id}
                aria-pressed={sel}
                title={`${fmtTime(c.start)}–${fmtTime(c.end)}${chipOk ? "" : " — excluded (outside the gate)"} (select)`}
                onClick={() => setSelectedId(c.id)}
                className={`absolute inset-y-1 rounded-sm border-2 ${
                  chipOk
                    ? sel
                      ? "border-accent bg-accent/40"
                      : "border-accent/60 bg-accent/15 hover:bg-accent/30"
                    : "border-warn bg-warn/15"
                }`}
                style={{
                  left: `${pct(c.start)}%`,
                  width: `${Math.max(pct(c.end) - pct(c.start), 0.4)}%`,
                }}
              />
            );
          })}
          {/* SU-2 (D-SU2-3): nudge handles render for the SELECTED chip
              only — the pure nudgeChip law (ONE nudgeEdge copy). */}
          {manual && selectedChip !== null && (
            (["start", "end"] as const).map((edge) => (
              <div
                key={edge}
                role="slider"
                tabIndex={0}
                aria-label={`selected range ${edge} — arrow keys nudge 1 s`}
                aria-valuemin={0}
                aria-valuemax={span}
                aria-valuenow={selectedChip[edge]}
                aria-valuetext={fmtTime(selectedChip[edge])}
                onPointerDown={(e) => e.stopPropagation()}
                onKeyDown={(e) => {
                  if (e.key !== "ArrowLeft" && e.key !== "ArrowRight") return;
                  e.preventDefault();
                  const d = e.key === "ArrowLeft" ? -1 : 1;
                  setChips((q) =>
                    selectedId !== null
                      ? nudgeChip(q, selectedId, edge, d, span)
                      : q,
                  );
                }}
                className="absolute inset-y-0 w-2 -translate-x-1/2 cursor-ew-resize rounded-sm border border-accent bg-accent-deep/70"
                style={{ left: `${pct(selectedChip[edge])}%` }}
              />
            ))
          )}
          {/* playhead (source timeline — the proxy is 1:1) */}
          {vTime > 0 && span > 0 && vTime <= span && (
            <div
              aria-hidden
              className="pointer-events-none absolute inset-y-0 w-0.5 bg-accent-deep"
              style={{ left: `${pct(vTime)}%` }}
            />
          )}
          {/* SX-3 (D-SX3-2): the manual draft — accent band + two
              keyboard-nudgeable edge handles (role=slider, Arrow ±1 s;
              an edge never passes its partner — pure nudgeEdge law). */}
          {manual && draft !== null && (
            <>
              <div
                aria-hidden
                className="pointer-events-none absolute inset-y-0.5 rounded-sm border-2 border-accent bg-accent/30"
                style={{
                  left: `${pct(draft.start)}%`,
                  width: `${Math.max(pct(draft.end) - pct(draft.start), 0.3)}%`,
                }}
              />
              {(["start", "end"] as const).map((edge) => (
                <div
                  key={edge}
                  role="slider"
                  tabIndex={0}
                  aria-label={`manual clip ${edge} — arrow keys nudge 1 s`}
                  aria-valuemin={0}
                  aria-valuemax={span}
                  aria-valuenow={draft[edge]}
                  aria-valuetext={fmtTime(draft[edge])}
                  onKeyDown={(e) => {
                    if (e.key === "ArrowLeft") {
                      e.preventDefault();
                      nudge(edge, -1);
                    } else if (e.key === "ArrowRight") {
                      e.preventDefault();
                      nudge(edge, 1);
                    }
                  }}
                  className="absolute inset-y-0 w-2 -translate-x-1/2 cursor-ew-resize rounded-sm border border-accent bg-accent-deep/70"
                  style={{ left: `${pct(draft[edge])}%` }}
                />
              ))}
            </>
          )}
        </div>
      ) : (
        <p className="rounded-r1 border border-line bg-paper p-3 text-xs text-ink-soft">
          No duration known yet — the job has not been probed. The timeline
          appears once the pipeline has measured the source.
        </p>
      )}

      {/* D-SU2-3/4/5: the draft readout SURVIVES (live "start – end
          (dur)" + the concrete gate note) and beside it the RANGE QUEUE
          row — chips with per-chip remove, an honest excluded note, and
          "Create N clip(s)" for the OK set through the EXISTING mirror
          (D-SU2-5: the server gate stays the sole authority). */}
      {manual && (
        <div
          data-role="manual-draft"
          className="mt-2 flex min-w-0 flex-wrap items-center gap-2 text-xs"
        >
          {draft !== null && (
            <>
              <span className="font-mono tabular-nums text-ink">
                {fmtTime(draft.start)} – {fmtTime(draft.end)} ({fmtTime(draft.end - draft.start)})
              </span>
              {verdict !== "ok" && (
                <span className="text-warn">
                  {/* CF-1: the fence is dead — the only "failure" left is
                      a sub-click drag (D-SX3-2 / D-CF-1-5). */}
                  drag at least {MIN_DRAG_S} s to make a range
                </span>
              )}
              <GlassButton
                type="button"
                variant="ghost"
                data-role="manual-clear"
                onClick={() => commitDraft(null)}
              >
                clear
              </GlassButton>
            </>
          )}
          {draft === null && chips.length === 0 && (
            <span className="text-ink-soft">
              Drag on the timeline to pick a range (any length — a clip of
              any duration is valid) — every committed drag joins the
              selection; Create loops the whole set. A click just clears.
            </span>
          )}
          {chips.length > 0 && (
            <span
              data-role="manual-queue"
              className="flex min-w-0 flex-wrap items-center gap-1.5"
            >
              <span className="text-ink-soft">Selected ranges:</span>
              {chips.map((c) => (
                <span
                  key={c.id}
                  className={`inline-flex items-center gap-1 rounded-pill border px-2 py-0.5 ${
                    chipVerdict(c) === "ok"
                      ? "border-accent/60 bg-accent/10 text-ink"
                      : "border-warn bg-warn/10 text-warn"
                  }`}
                >
                  <button
                    type="button"
                    title="select this range (arrow handles nudge its edges 1 s)"
                    onClick={() => setSelectedId(c.id)}
                    className="font-mono tabular-nums"
                  >
                    {fmtTime(c.start)} – {fmtTime(c.end)}
                  </button>
                  {chipVerdict(c) !== "ok" && <span>· excluded</span>}
                  <button
                    type="button"
                    data-role="manual-chip-remove"
                    data-chip-id={c.id}
                    aria-label={`remove range ${fmtTime(c.start)}–${fmtTime(c.end)}`}
                    title="remove this range from the selection"
                    onClick={() => {
                      setChips((q) => removeChip(q, c.id));
                      if (selectedId === c.id) setSelectedId(null);
                    }}
                    className="rounded-sm px-0.5 font-semibold hover:text-err"
                  >
                    ×
                  </button>
                </span>
              ))}
            </span>
          )}
          {chips.length > 0 && ok.length < chips.length && (
            <span className="text-warn">
              {chips.length - ok.length} range{chips.length - ok.length === 1 ? "" : "s"} excluded
              — shorter than a click
            </span>
          )}
          {!transcribeDone && (draft !== null || chips.length > 0) && (
            <span className="text-warn inline-flex flex-wrap items-center gap-2">
              needs the transcript first
              {transcript.show ? (
                <GlassButton
                  type="button"
                  variant="primary"
                  data-role="transcript-run"
                  disabled={transcript.disabled}
                  title={transcript.title}
                  onClick={onTranscribe}
                  icon={<AudioLines size={12} aria-hidden />}
                >
                  {transcript.label}
                </GlassButton>
              ) : (
                "— run Auto-clip (or RUN on the job page), then come back"
              )}
            </span>
          )}
          {chips.length > 0 && (
            <>
              <GlassButton
                type="button"
                variant="primary"
                className="font-semibold"
                data-role="manual-create"
                disabled={!canCreate}
                title={
                  !transcribeDone
                    ? "the transcript is not ready yet"
                    : ok.length === 0
                      ? "every selected range is shorter than a click"
                      : `create ${ok.length} clip${ok.length === 1 ? "" : "s"} from the selection — the server re-checks the window`
                }
                onClick={() => void createAll()}
                icon={<Scissors size={12} aria-hidden />}
              >
                {creating
                  ? "Creating…"
                  : `Create ${ok.length} clip${ok.length === 1 ? "" : "s"}`}
              </GlassButton>
              {chips.length > 1 && (
                <GlassButton
                  type="button"
                  variant="ghost"
                  data-role="manual-clear-all"
                  onClick={clearAll}
                >
                  Clear all
                </GlassButton>
              )}
            </>
          )}
        </div>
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
        Shot boundaries are detected cuts, shown for orientation. Manual
        clipping (SX-3) makes one clip straight from a dragged range —
        the automatic pipeline stays one click away with Auto-clip.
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