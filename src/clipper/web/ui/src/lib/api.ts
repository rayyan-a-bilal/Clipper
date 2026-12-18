/** FastAPI bridge for the SPA (card ui-react-2026-12-10, lane R1).
 *
 * Contract discipline (mirrors the Jinja lane, zero new server surface):
 *  - reads:  GET /api/ui/jobs · GET /api/ui/tasks (JSON envelopes)
 *  - writes: the EXISTING mutation routes are the contract source
 *    (POST /jobs/{id}/run|rerun|delete, POST /jobs/new,
 *    POST /tasks/{id}/cancel) — form-encoded, same as the old forms.
 *  - CSRF: double-submit like static/auth.js — echo the `clipper_csrf`
 *    cookie in the X-CSRF-Token header on every unsafe method.
 *  - errors: the server answers non-2xx with an escaped flash fragment;
 *    we re-surface its TEXT as a toast — exact parity with the
 *    app-wide static/hxflash.js behaviour.
 *  - 401: session gone → /login (parity with static/auth.js).
 */

/** One rendered-clip thumbnail (R1 follow-up: the old dashboard's strip).
 * `url` points at the existing Range-capable /media route. */
export interface UiThumb {
  clip_id: string;
  url: string;
}

export interface UiJob {
  job_id: string;
  source_path: string;
  /** D-D1-2 (dashboard evolution, 2026-12-12): the ONE sanctioned additive
   * envelope field — the jobs table always had the column; the projects
   * grid chips + search need it. Optional so a stale server degrades to
   * no-chip, never a blank page. */
  client?: string | null;
  niche: string | null;
  state: string;
  mode: string;
  format: string | null;
  created_at: string;
  updated_at: string;
  clip_count: number;
  /** Rendered-clip count + up to 5 thumbs (rendered only, plan order).
   * Optional so a stale server envelope degrades to no-strip, never a
   * blank page. */
  rendered_count?: number;
  thumbs?: UiThumb[];
  /** SX-2 (D-SX2-5): the vault source this project was started from
   * (migration v10 link) — null for every pre-SX-2 / direct-intake job.
   * Optional so a stale server degrades to no link, never a blank page. */
  source_id?: string | null;
}

/** C1/P5c (multigpu card D-C1-1, 2026-12-12): the run-queue state that
 * rides the jobs envelope — the DB job state cannot express "enqueued but
 * not yet started"; the in-process RunQueue is the truth. Additive +
 * optional: a stale server degrades to no queue line, never a blank page. */
export interface UiRunQueue {
  slots: number;
  running: string[];
  pending: string[];
  busy: boolean;
}

/** Dashboard-evolution D2 (D-D2-2, 2026-12-12): one recent RENDERED clip,
 * across jobs, on the EXISTING jobs envelope. Real data only — the plan
 * title, the real M5 weighted_score (quick jobs carry 0.0 by construction;
 * the mode rides so a consumer can gate the badge exactly like the S3
 * gallery), render.json duration_s (null until rendered — the cut window
 * below is the honest fallback), and the cut window. */
export interface UiRecentClip {
  clip_id: string;
  job_id: string;
  title: string;
  weighted_score: number;
  mode: string;
  duration_s: number | null;
  start: number;
  end: number;
  thumbnail_url: string;
}

export interface JobsEnvelope {
  schema_version: number;
  jobs: UiJob[];
  runq?: UiRunQueue | null;
  /** D-D2-2: absent on stale servers → the recent-clips strip omits
   * itself (zero-is-valid). */
  recent_clips?: UiRecentClip[] | null;
}

export interface UiTask {
  id: string;
  kind: string;
  status: string;
  label: string | null;
  job_id: string | null;
  clip_id: string | null;
  error: string | null;
  progress: string | null;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
}

export interface TasksEnvelope {
  schema_version: number;
  tasks: UiTask[];
  has_active: boolean;
}

/* -- D3 (dashboard-evolution, D-D3-1/2): the Asset Library index ---- */

export interface UiAsset {
  id: string;
  type: "source" | "proxy" | "clip" | "thumbnail" | "caption";
  job_id: string;
  clip_id: string | null;
  title: string;
  client: string;
  /** null = not served (e.g. a source path recorded outside the data
   * root — /media stays root-only) or no URL. */
  url: string | null;
  /** false = the db row claims it but the file is gone — the honest
   * "missing" badge; never a broken player. */
  exists: boolean;
  size_bytes: number | null;
  mtime: string | null;
  /** clip rows only: a posting export of this clip exists (exports are
   * never separate assets — Deliverable 4.2). */
  exported?: boolean;
}

export interface AssetsEnvelope {
  schema_version: number;
  assets: UiAsset[];
}

/* -- R2: job-detail envelope (GET /api/ui/jobs/{id}) --------------- */

export interface UiCaptionOverrides {
  size?: number | null;
  margin_v?: number | null;
  font?: string | null;
  enabled?: boolean | null;
  max_lines?: number | null;
  safe_zone_platform?: string | null;
  [key: string]: unknown;
}

export interface UiClipCard {
  clip_id: string;
  title: string | null;
  status: string;
  rendered: boolean;
  forced: boolean;
  force_reason: string | null;
  start: number;
  end: number;
  /** The plan's REAL M5 weighted score (S3). Quick-mode clips carry 0.0
   * by construction (no scoring pass) — the gallery gates its score
   * badge on the job's mode, never shows this as a quick decoration. */
  weighted_score: number;
  /** REAL rendered media duration (render.json) — null until rendered;
   * the gallery then falls back to the cut-window length (honest, not
   * fabricated). */
  duration_s: number | null;
  effective_cut: [number, number] | null;
  effective_error: string | null;
  latest_version: number | null;
  version_count: number;
  style_id: string | null;
  caption_overrides: UiCaptionOverrides | null;
  layout_overrides: Record<string, unknown> | null;
  video_url: string;
  thumbnail_url: string;
}

export interface UiStageRow {
  name: string;
  done: boolean;
  fines: Array<{ name: string; state: string }>;
  artifacts: string[];
}

export interface UiRegistryRow {
  cand_id: string;
  start: number;
  end: number;
  duration: number;
  weighted: number | null;
  eligible: boolean | null;
  selected: boolean;
  gate_reasons: string[];
  suppressed_by: string | null;
  cut_reject_reason: string | null;
  /** The refined cut for SELECTED candidates (selection.json — the M5c
   * stage carries it verbatim into the ClipPlan window). Additive
   * OPTIONAL (F5 D-F5-1): the studio's selected-row deep-link join
   * reads it; a stale server degrades to the job-page fallback link. */
  refined?: [number, number] | null;
}

export interface UiGateView {
  weighted: number;
  hook: number;
  self_contained: number;
  target_count: number;
  weights: Record<string, number>;
  overridden: boolean;
  summary: string;
}

export interface UiAsrView {
  beam_size: number;
  vad_filter: boolean;
  overridden: boolean;
  summary: string;
}

export interface UiJobDetail {
  schema_version: number;
  light: boolean;
  job: UiJob & { title: string; yt_id: string | null; ago: string };
  stages: UiStageRow[];
  progress: Record<string, unknown> | null;
  has_proxy: boolean;
  asr_note: string | null;
  /* full payload only: */
  report?: { state?: string; error?: string | null } | null;
  clips?: UiClipCard[];
  registry?: { available: boolean; note: string | null; rows: UiRegistryRow[] };
  gate?: UiGateView;
  asr?: UiAsrView;
  styles?: Array<{ id: string; label: string }>;
  fonts?: Array<{ family: string; file: string }>;
  safe_zone_names?: string[];
  worker_busy?: boolean;
}

/* -- studio-redesign S2: studio workspace envelope
   (GET /api/ui/jobs/{id}/studio) ------------------------------- */

/** One clip region on the source timeline (summary row — full
 * window→clip interactions belong to the video-editor V0/S4a lane). */
export interface UiStudioRegion {
  clip_id: string;
  title: string | null;
  status: string;
  rendered: boolean;
  start: number;
  end: number;
  effective_cut: [number, number] | null;
  /* -- UR-4a/UR-4b (subject-track card, additive): the SUBJECT fields.
     Optional so a stale server degrades to "no subject UI" (and prod
     today is inert by construction — no detector model installed).
     Zero-is-valid nulls throughout. --------------------------------- */
  /** The clip's saved subject selection (null/undefined = unset — the
   * AUTO crop stands; the pick panel's empty-queue state). */
  selection?: UiSubjectSelection | null;
  /** The persisted candidate subject tracks (null = none — the subject
   * detector has not run for this clip). */
  candidates?: UiCandidateRow[] | null;
  /** The compiled SubjectFocus — `degraded` is the amber-span source
   * (D-ST-4: honest loss evidence, never hidden). */
  subject?: UiSubjectFocus | null;
  /** The resolved subject timeline (TargetSegment dumps) on the
   * EFFECTIVE axis (0 = effective-cut start) — computed server-side
   * only when a selection is SET and candidates exist. */
  subject_segments?: UiSubjectSegment[] | null;
  /** The clip's CURRENT output-format preset (S4a D-V0-3 — additive;
   * optional so a stale server degrades to no chip, never a blank). */
  format?: string | null;
  /* -- CF-6 (D-CF-6-2, additive): the clip's detection truth (same
   * trio as the editor envelope) — null face_track_count = no layout
   * artifact yet (zero-is-valid). */
  face_track_count?: number | null;
  gpu_fallback?: boolean;
  detector?: string | null;
  /* -- S7 (D-S7-1, additive): the export stage's fields — same values
     as the job-detail clip row; optional so a stale server degrades to
     the window-length fallback, never a blank. ------------------------ */
  /** The rendered clip file over /media (the D1 `?download=1` route
   * serves the server-derived filename). Shipped regardless of
   * `rendered` — the flag gates the UI. */
  video_url?: string;
  thumbnail_url?: string;
  /** render.json truth — null until the clip is rendered
   * (zero-is-valid; the export stage falls back to the window length). */
  duration_s?: number | null;
  /** The shipped platform vocabulary (posts.POST_PLATFORMS). */
  platforms?: string[];
  /* -- F8 (product-refinement D-F8-2, additive): the CARRY fields the
     studio's batch reframe section needs — the layout mirror REPLACES
     style + the font/platform caption merge + the layout layer, so a
     batch request carries each clip's current values. Optional so a
     stale server degrades to an honest "batch unavailable" note,
     never a silent wipe. --------------------------------------------- */
  /** The clip's current style preset id (null = none). */
  style_id?: string | null;
  /** The clip's current caption font (null = inherit). */
  font?: string | null;
  /** The clip's current safe-zone platform (null = inherit). */
  safe_zone_platform?: string | null;
  /** The clip's current layout-override layer (null = none). */
  layout_overrides?: {
    score_threshold: number | null;
    face_follow_enabled: boolean | null;
    follow_persistence_min: number | null;
  } | null;
}

export interface UiStudioEnvelope {
  schema_version: number;
  job: UiJob & { title: string; yt_id: string | null; ago: string };
  stages: UiStageRow[];
  has_proxy: boolean;
  /** null when the job has no preview proxy yet (honest state). */
  proxy_url: string | null;
  /** Source audio (audio.wav over /media) — null when absent (D-T2A-1).
   * The proxy is video-only BY M1 DESIGN; this is the companion track. */
  audio_url: string | null;
  /** Source duration from probe.json — null until the job is probed. */
  duration_s: number | null;
  /** Shot boundaries on the SOURCE timeline, absolute seconds. */
  markers: Array<{ start: number; end: number }>;
  clips: UiStudioRegion[];
  /** The candidate registry (F5 D-F5-1 — additive): the SAME
   * candidate_registry payload the job-detail envelope ships, so the
   * Candidates stage renders from data the page ALREADY holds (no
   * second fetch family). OPTIONAL — a stale server degrades to the
   * honest "server has not caught up" state, never blanks. */
  registry?: { available: boolean; note: string | null; rows: UiRegistryRow[] };
}

/* -- studio-redesign S4a: the tracking overlay (D-S4a-2) ------------- */

/** One normalized crop-window key: `t` clip-relative seconds, x/y/w/h
 * normalized 0..1 by the SOURCE dims (the FaceDetection convention). */
export interface UiTrackingBox {
  t: number;
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface UiTrackingTrack {
  role: string;
  boxes: UiTrackingBox[];
}

/** The editor envelope's `tracking_overlay` (null when layout.json is
 * absent/unusable — zero-is-valid). A TRANSIENT API view, not a
 * persisted artifact. */
export interface UiTrackingOverlay {
  source_width: number;
  source_height: number;
  tracks: UiTrackingTrack[];
}

/* -- UR-4a/UR-4b: subject-track types (additive — all optional on the
   studio region; a stale server simply omits them) ------------------- */

/** One persisted candidate subject track (CandidateTrack dump). Box
 * tuples are [t, x, y, w, h] — `t` window-relative (0 = plan start),
 * the rest normalized 0..1 against the source dims. `thumbnail` is a
 * /media URL the server rewrote ONLY when the JPEG exists on disk
 * (null = honest absence, never a dead anchor). */
export interface UiCandidateRow {
  track_id: number;
  class_label: string;
  boxes: Array<[number, number, number, number, number]>;
  thumbnail: string | null;
}

/** One resolved timeline segment (TargetSegment dump) — `mode`:
 * "auto" | "follow" | "cut"; times on the EFFECTIVE axis. */
export interface UiSubjectSegment {
  start_s: number;
  end_s: number;
  target_track_ids: number[];
  mode: string;
}

/** Honest loss evidence (DegradedSpan dump) — rendered AMBER only
 * (verdict 4: amber is reserved for degradation, D-ST-4). */
export interface UiSubjectDegraded {
  start_s: number;
  end_s: number;
  reason: string;
}

/** The compiled SubjectFocus — the priority queue + degraded spans. */
export interface UiSubjectFocus {
  track_ids: number[];
  degraded?: UiSubjectDegraded[];
}

/** The saved subject selection (SubjectSelection dump). */
export interface UiSubjectSelection {
  track_ids: number[];
  prompt?: string | null;
}

/* -- R3: clip-editor envelope (GET /api/ui/clips/{id}/editor) ------- */

export interface UiEditorStyle {
  font: string;
  size: number;
  alignment: number;
  margin_v: number;
  primary: string;
  secondary: string;
}

export interface UiEditorWord {
  text: string;
  start: number;
  end: number;
}

export interface UiEditorEvent {
  style: string;
  start: number;
  end: number;
  lines: UiEditorWord[][];
}

export interface UiEditorCaptions {
  play_res: [number, number];
  styles: Record<string, UiEditorStyle>;
  events: UiEditorEvent[];
}

/* -- manual-crop G5 (card manual-crop-2026-12-13.md, D-G5-1) -------- */

/** One human crop window (mirrors the server's ManualCropWindow):
 * clip-relative seconds + the NORMALIZED 0..1 source center
 * (D-MC-1 — w/h derive from the clip's format, never stored). */
export interface UiManualCropWindow {
  start_s: number;
  end_s: number;
  center_x: number;
  center_y: number;
}

/** The resolved crop-geometry state (mirrors ResolvedManualCrop):
 * manual=false IS the AUTO state; sources = {"crop_path": "clip"|"ai"}. */
export interface UiManualCrop {
  manual: boolean;
  windows: UiManualCropWindow[];
  sources?: Record<string, string>;
}

export interface UiEditorEnvelope {
  schema_version: number;
  clip: {
    clip_id: string;
    job_id: string;
    status: string;
    rendered: boolean;
    start: number;
    end: number;
    manual_start: number | null;
    manual_end: number | null;
    effective_cut: [number, number] | null;
    effective_error: string | null;
    style_id: string | null;
    title: string | null;
    caption_overrides: Record<string, unknown> | null;
    layout_overrides: Record<string, unknown> | null;
    /** The clip's CURRENT output-format preset (S4a — additive;
     * optional so a stale server degrades gracefully). */
    format?: string | null;
    /* -- G5 (manual-crop card, D-G5-1, additive): the RESOLVED
     * crop-geometry state — the m9-9 shape the server's
     * resolve_manual_crop returns ({manual, windows, sources}).
     * OPTIONAL: a stale server degrades to the AUTO state (manual
     * false), never a blank. ------------------------------- */
    manual_crop?: UiManualCrop | null;
  };
  window: { start: number; end: number };
  /* CF-1 (D-CF-1-4, 2026-12-18): the `gate` {min_s, max_s} fence blob is
   * DEAD — a clip may be ANY length; trims clamp to the window bounds. */
  /** null when captions.ass is absent (nothing was burned in). */
  captions: UiEditorCaptions | null;
  /** S4a (D-S4a-2): the tracking overlay — null when layout.json is
   * absent/unusable (zero-is-valid; the reframe stage hides the
   * boundary honestly). */
  tracking_overlay?: UiTrackingOverlay | null;
  /* -- CF-6 (D-CF-6-2, additive): the clip's OWN detection truth —
   * the reframe stage renders the honest zero-track / CPU-fallback
   * notes from these. OPTIONAL: a stale server degrades to no notes,
   * never a blank. face_track_count null = no layout artifact yet
   * (zero-is-valid — never a fabricated zero); gpu_fallback = the
   * tracking ran on the CPU fallback after a GPU detection failure;
   * detector = the detector that ACTUALLY produced the tracks. */
  face_track_count?: number | null;
  gpu_fallback?: boolean;
  detector?: string | null;
  markers: Array<{ start: number; end: number }>;
  shots_total: number;
  video_url: string;
  thumbnail_url: string;
  fonts: Array<{ family: string; file: string }>;
  /** S5b (D-S5b-2, additive): `caption` = the preset's caption knobs
   * (exclude_none — only what the preset SETS; null when the preset
   * ships none). The studio preset browser expands a selection into
   * the clip's caption draft from this and commits via the caption
   * mirror carrying all 20 knobs. */
  styles: Array<{ id: string; label: string; caption?: Record<string, unknown> | null }>;
}

/* -- R4: the remaining pages (identity, outbox, posting, users, gpu) -- */

export interface UiMe {
  username: string;
  role: string;
  admin: boolean;
}

export interface UiPostRow {
  id: string;
  clip_id: string;
  platform: string;
  state: string;
  dry_run: boolean;
  attempts: number;
  next_attempt_at: string | null;
  last_error: string | null;
  platform_post_id: string | null;
  published_at: string | null;
  created_at: string;
}

export interface UiPostLocks {
  held: boolean;
  pid: number | null;
  path: string;
}

export interface UiPostsEnvelope {
  schema_version: number;
  states: string[];
  redacted_marker: string;
  locks: UiPostLocks;
  records: UiPostRow[];
}

export interface UiClipPosting {
  schema_version: number;
  clip_id: string;
  job_id: string;
  job_state: string;
  eligible: boolean;
  reasons: string[];
  posts: UiPostRow[];
  payload: {
    clip_id: string;
    platform: string;
    title: string;
    description: string;
    hashtags: string[];
    privacy: string;
    media_path: string;
  };
  payload_media_path: string;
  platforms: string[];
  unimplemented_now: string[];
  redacted_marker: string;
  locks: UiPostLocks;
  /** Clip output format (FormatPreset value — additive, O1/D-O1-4). */
  format: string;
  /** Landscape-only warning copy (the Y2 lesson) — null for every
   * other format; zero-is-valid, never blocks a post. */
  format_warning: string | null;
}

/* -- O1: post-to-all bulk mirror (D-O1-1…3) ---------------------------- */

/** One per-platform outcome of the bulk action. `skipped` = the UNIQUE
 * guard held (already posted / live slot in use) — a re-click is a
 * SAFE no-op, never an error. */
export interface UiPostAllItem {
  platform: string;
  status: "queued" | "skipped" | "error";
  message: string;
  record: UiPostRow | null;
}

export interface UiPostAllResult {
  ok: boolean;
  live: boolean;
  /** Echoed so the result view can repeat the warning honestly. */
  format_warning: string | null;
  results: UiPostAllItem[];
  summary: string;
}

/** O1: the bulk post mirror — form-encoded body like every /api/ui
 * mutation, but the FULL JSON body (per-platform results) is the
 * payload. Whole-call failures (404/422/409) surface as ApiError via
 * guard() — the caller toasts them like any other mirror. */
export async function postAll(
  url: string,
  data: Record<string, string> = {},
): Promise<UiPostAllResult> {
  const r = await postRaw(url, data);
  const text = await guard(r);
  return JSON.parse(text) as UiPostAllResult;
}

export interface UiUserRow {
  username: string;
  role: string;
  created_at: string;
}

export interface UiUsersEnvelope {
  schema_version?: number;
  users: UiUserRow[];
  current?: string;
}

export interface UiGpuInfo {
  index: number;
  uuid: string;
  name: string;
  util_gpu_pct: number | null;
  util_mem_pct: number | null;
  mem_used_mib: number | null;
  mem_total_mib: number | null;
  power_draw_w: number | null;
  power_limit_w: number | null;
  power_min_limit_w: number | null;
  power_max_limit_w: number | null;
  temp_c: number | null;
  fan_pct: number | null;
  /** user/cmdline: /proc enrichment added by the web layer (gpu-monitor
   * lane, 2026-12-11) — honest nulls when the pid is gone or unreadable.
   * label: the additive F4 (D-F4-2) human-readable identity derived
   * server-side from the cmdline; optional so a stale server still
   * renders (the client falls back to the driver name). */
  processes: Array<{
    pid: number;
    name: string;
    used_mib: number | null;
    user?: string | null;
    cmdline?: string | null;
    label?: string | null;
  }>;
}

/** One observed sample (G1 history): [ts, util, mem, power, temp, fan]. */
export type UiGpuSample = Array<number | null>;

/** Host CPU/RAM/load (gpu-monitor lane): every field an honest null when
 * the kernel didn't report it — cpu_pct is null on the first poll (no
 * delta yet), never a fake zero. */
export interface UiHostStats {
  cpu_pct: number | null;
  load_1: number | null;
  load_5: number | null;
  load_15: number | null;
  mem_total_mib: number | null;
  mem_available_mib: number | null;
  mem_used_mib: number | null;
  swap_total_mib: number | null;
  swap_free_mib: number | null;
}

/** Host history row: [ts, cpu_pct, mem_used_mib] — same 30-observed-
 * samples semantics as the GPU strips. */
export type UiHostSample = Array<number | null>;

/** m14-2 progress snapshot for one in-flight stage (P5d occupancy). */
export interface UiOccupancyProgress {
  stage: string;
  done: number | null;
  total: number | null;
  label: string;
}

/** One running clipper job (P5d, multigpu card D-P5d-1): the coarse
 * stage in flight, the GPU indices it pins (empty = CPU work — honest
 * empty), and the flock-verified liveness (a stranded DB row reports
 * `live: false`, never a fake run). */
export interface UiOccupancyJob {
  job_id: string;
  title: string;
  mode: string;
  stage: string | null;
  gpus: number[];
  serialized: boolean;
  progress: UiOccupancyProgress | null;
  live: boolean;
}

/** Additive `occupancy` field on GET /api/gpu (P5d): jobs in flight +
 * whether a GPU0-compute stage (transcribe/layout) is active. `null`
 * only when collection failed; `jobs: []` = idle (zero-is-valid). */
export interface UiOccupancy {
  jobs: UiOccupancyJob[];
  gpu0_lock_held: boolean;
}

export interface UiGpuEnvelope {
  schema_version?: number;
  taken_at?: string;
  gpus: UiGpuInfo[];
  error?: string | null;
  /** Per-uuid window of the last 30 OBSERVED samples (server-side). */
  history?: Record<string, UiGpuSample[]>;
  host?: UiHostStats;
  host_history?: UiHostSample[];
  occupancy?: UiOccupancy | null;
}

export class ApiError extends Error {
  status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

function cookie(name: string): string | null {
  for (const part of document.cookie.split(";")) {
    const idx = part.indexOf("=");
    if (idx < 0) continue;
    if (part.slice(0, idx).trim() === name) {
      return decodeURIComponent(part.slice(idx + 1));
    }
  }
  return null;
}

/** hxflash parity: non-2xx bodies are escaped flash fragments — the
 * toast shows their TEXT, never raw markup (same discipline as
 * static/hxflash.js on the Jinja surface). */
function fragmentText(html: string): string {
  if (!html) return "";
  const doc = new DOMParser().parseFromString(html, "text/html");
  return (doc.body?.textContent ?? "").trim();
}

/** Error-body text: the /api/ui JSON lanes answer {"error": text}
 * (the legacy routes answer a flash fragment; the app's generic JSON
 * errors use {"detail": text}). Try JSON first, fall back to the
 * fragment text — the toast always shows human text, never markup. */
function errorText(text: string): string {
  try {
    const body = JSON.parse(text) as { error?: unknown; detail?: unknown };
    if (typeof body.error === "string" && body.error) return body.error;
    if (typeof body.detail === "string" && body.detail) return body.detail;
  } catch {
    /* not JSON — legacy fragment path below */
  }
  return fragmentText(text);
}

async function guard(r: Response): Promise<string> {
  const text = await r.text();
  if (r.status === 401) {
    window.location.assign("/login");
    throw new ApiError("Session expired — sign in again.", 401);
  }
  if (!r.ok) {
    throw new ApiError(
      errorText(text) || `Request failed (HTTP ${r.status}).`,
      r.status,
    );
  }
  return text;
}

export async function getJson<T>(url: string): Promise<T> {
  const r = await fetch(url, { headers: { Accept: "application/json" } });
  const text = await guard(r);
  return JSON.parse(text) as T;
}

export interface MutationResult {
  /** The route's HX-Redirect target (we navigate inside the SPA or
   * ignore it — R1 has no job-detail page yet; R2 will). */
  redirect: string | null;
  message: string;
}

async function postRaw(
  url: string,
  data: Record<string, string>,
): Promise<Response> {
  const headers: Record<string, string> = {};
  const csrf = cookie("clipper_csrf");
  if (csrf) headers["X-CSRF-Token"] = csrf;
  return fetch(url, {
    method: "POST",
    body: new URLSearchParams(data),
    headers,
    credentials: "same-origin",
  });
}

export async function postForm(
  url: string,
  data: Record<string, string> = {},
): Promise<MutationResult> {
  const r = await postRaw(url, data);
  const text = await guard(r);
  return { redirect: r.headers.get("HX-Redirect"), message: fragmentText(text) };
}

/** R2: the JSON mutation mirrors under /api/ui/* — same form-encoded
 * bodies and validation as the HTMX routes, JSON in/out:
 * success {"ok": true, "message", "redirect"}; failure {"error": text}
 * at the same status codes (404/409/422). */
export interface UiMutationResult {
  message: string;
  redirect: string | null;
}

export async function postApi(
  url: string,
  data: Record<string, string> = {},
): Promise<UiMutationResult> {
  const r = await postRaw(url, data);
  const text = await guard(r);
  let message = "";
  let redirect: string | null = null;
  try {
    const body = JSON.parse(text) as { message?: string; redirect?: string };
    message = body.message ?? "";
    redirect = body.redirect ?? null;
  } catch {
    message = fragmentText(text);
  }
  return { message, redirect };
}

/* ------------------------------- O1: intake mirrors (opus-intake) ------------------------------- */

/** O0 mirror success shape: {ok, task, message, redirect}. */
export interface UiIntakeResult {
  ok: boolean;
  task: string;
  message: string;
  redirect: string | null;
}

/** O1: multipart POST for the upload mirror (`/api/ui/jobs/upload`).
 * The browser sets the multipart boundary — never set Content-Type by
 * hand. CSRF echoes the cookie like every other unsafe method; errors
 * are {"error": text} via the shared guard (same toast discipline). */
export async function postMultipart(
  url: string,
  form: FormData,
): Promise<UiIntakeResult> {
  const headers: Record<string, string> = {};
  const csrf = cookie("clipper_csrf");
  if (csrf) headers["X-CSRF-Token"] = csrf;
  const r = await fetch(url, {
    method: "POST",
    body: form,
    headers,
    credentials: "same-origin",
  });
  // guard() CONSUMES the body (text() is one-shot) — parse its return.
  const text = await guard(r);
  const body = JSON.parse(text) as Partial<UiIntakeResult>;
  return {
    ok: body.ok === true,
    task: body.task ?? "",
    message: body.message ?? "",
    redirect: body.redirect ?? null,
  };
}

/* ------------------------------- SX-1: the sources vault ------------------------------- */

/** SX-1 (card sources-vault-2026-12-16): one row of the VAULT index
 * (`GET /api/ui/sources` — the ONE new read endpoint, D-SX1-6). Every
 * field is OPTIONAL-tolerant by discipline: `duration_s` /
 * `thumbnail_url` are honest nulls (zero-is-valid), and a stale server
 * without the endpoint degrades the page (the fetch fails, the page
 * says so — nothing is fabricated). `exists` is the per-row stat: the
 * file vanished → amber, never a broken preview. */
export interface UiSourceRow {
  id: string;
  title: string;
  origin: string;
  size_bytes: number;
  duration_s: number | null;
  filename: string;
  exists: boolean;
  thumbnail_url: string | null;
  imported_at: string;
}

export interface SourcesEnvelope {
  schema_version: number;
  sources: UiSourceRow[];
}

/* ------------------------------- R5: JSON-body mirrors ------------------------------- */

/** R5: the batch mirrors take a JSON body (nested knob groups) — the
 * server flattens it INTO the classic form coercion, one copy of every
 * validation. Success bodies carry {ok, message, redirect} (+ lane-
 * specific keys); failures are {"error": text} via the R2 dispatcher. */
export async function postJson<T extends object>(
  url: string,
  body: Record<string, unknown>,
): Promise<T> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  const csrf = cookie("clipper_csrf");
  if (csrf) headers["X-CSRF-Token"] = csrf;
  const r = await fetch(url, {
    method: "POST",
    body: JSON.stringify(body),
    headers,
    credentials: "same-origin",
  });
  // guard() CONSUMES the body (text() is one-shot) — use what it returns.
  const text = await guard(r);
  return JSON.parse(text) as T;
}

/** One resolved key of the batch diff (m9-9 provenance: value + the
 * layer that WINS it, for both states). */
export interface UiBatchKeyDiff {
  before: unknown;
  after: unknown;
  before_source: string | null;
  after_source: string | null;
  changed: boolean;
}

export interface UiBatchClipDiff {
  clip_id: string;
  style: { changed: boolean; before: string | null; after: string | null };
  caption: Record<string, UiBatchKeyDiff>;
  layout: Record<string, UiBatchKeyDiff>;
}

export interface UiBatchDiff {
  job_id: string;
  clips: UiBatchClipDiff[];
}

export interface UiBatchDiffResult {
  ok: boolean;
  diff: UiBatchDiff;
}

export interface UiBatchResult {
  ok: boolean;
  message: string;
  redirect: string | null;
}

/** The batch knob vocabulary — the SAME groups the classic style
 * inspector builds (mutations.js buildBatch): empty = inherit. `layout`
 * groups post into the JSON body's `layout` object, the rest into
 * `caption` (plus `style` for the preset key). */
export type BatchKnob =
  | { key: string; label: string; kind: "num"; min: number; max: number; step?: number }
  | { key: string; label: string; kind: "bool" }
  | { key: string; label: string; kind: "text" }
  | { key: string; label: string; kind: "choice"; options: string[] };

export interface BatchGroup {
  title: string;
  /** knobs in this group belong to the layout object, not caption */
  layout?: boolean;
  knobs: BatchKnob[];
}

export const BATCH_GROUPS: BatchGroup[] = [
  {
    title: "Preset & typography",
    knobs: [
      { key: "style", label: "style preset", kind: "choice", options: [] },
      { key: "font", label: "font", kind: "choice", options: [] },
      { key: "size", label: "size", kind: "num", min: 40, max: 160, step: 1 },
      { key: "max_words", label: "max words", kind: "num", min: 1, max: 8, step: 1 },
      { key: "max_line_chars", label: "max line chars", kind: "num", min: 8, max: 40, step: 1 },
      { key: "max_lines", label: "max lines", kind: "num", min: 1, max: 3, step: 1 },
      { key: "outline", label: "outline", kind: "num", min: 0, max: 8, step: 1 },
      { key: "bold", label: "bold", kind: "bool" },
      { key: "karaoke", label: "karaoke", kind: "bool" },
      { key: "primary", label: "text colour", kind: "text" },
      { key: "highlight", label: "highlight colour", kind: "text" },
    ],
  },
  {
    title: "Position & margins",
    knobs: [
      { key: "margin_v", label: "margin bottom", kind: "num", min: 0, max: 900, step: 1 },
      { key: "margin_l", label: "margin left", kind: "num", min: 0, max: 400, step: 1 },
      { key: "margin_r", label: "margin right", kind: "num", min: 0, max: 400, step: 1 },
      { key: "safe_top", label: "safe top", kind: "num", min: 0, max: 600, step: 1 },
      { key: "safe_right", label: "safe right", kind: "num", min: 0, max: 400, step: 1 },
    ],
  },
  {
    title: "Platform safe areas",
    knobs: [
      {
        key: "safe_zone_platform",
        label: "platform",
        kind: "choice",
        options: ["tiktok", "shorts", "reels", "none"],
      },
    ],
  },
  {
    title: "Camera & follow",
    layout: true,
    knobs: [
      { key: "score_threshold", label: "score threshold", kind: "num", min: 0.1, max: 0.95, step: 0.05 },
      { key: "face_follow_enabled", label: "face follow", kind: "bool" },
      { key: "follow_persistence_min", label: "follow persistence", kind: "num", min: 0, max: 1, step: 0.05 },
    ],
  },
];