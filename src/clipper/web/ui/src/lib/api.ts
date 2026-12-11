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
}

export interface JobsEnvelope {
  schema_version: number;
  jobs: UiJob[];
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
  gate?: Record<string, unknown>;
  asr?: Record<string, unknown>;
  styles?: Array<{ id: string; label: string }>;
  fonts?: Array<{ family: string; file: string }>;
  safe_zone_names?: string[];
  worker_busy?: boolean;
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
    hook_overlay: string | null;
    caption_overrides: Record<string, unknown> | null;
    layout_overrides: Record<string, unknown> | null;
  };
  window: { start: number; end: number };
  gate: { min_s: number; max_s: number };
  /** null when captions.ass is absent (nothing was burned in). */
  captions: UiEditorCaptions | null;
  markers: Array<{ start: number; end: number }>;
  shots_total: number;
  video_url: string;
  thumbnail_url: string;
  fonts: Array<{ family: string; file: string }>;
  styles: Array<{ id: string; label: string }>;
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