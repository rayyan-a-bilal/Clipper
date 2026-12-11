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

async function guard(r: Response): Promise<string> {
  const text = await r.text();
  if (r.status === 401) {
    window.location.assign("/login");
    throw new ApiError("Session expired — sign in again.", 401);
  }
  if (!r.ok) {
    throw new ApiError(
      fragmentText(text) || `Request failed (HTTP ${r.status}).`,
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

export async function postForm(
  url: string,
  data: Record<string, string> = {},
): Promise<MutationResult> {
  const headers: Record<string, string> = {};
  const csrf = cookie("clipper_csrf");
  if (csrf) headers["X-CSRF-Token"] = csrf;
  const r = await fetch(url, {
    method: "POST",
    body: new URLSearchParams(data),
    headers,
    credentials: "same-origin",
  });
  const text = await guard(r);
  return { redirect: r.headers.get("HX-Redirect"), message: fragmentText(text) };
}