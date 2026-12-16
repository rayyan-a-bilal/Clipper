/** UX-1 (studio-ux card, 2026-12-16): the ONE human-copy mapping.
 *
 * Pure display helper — the SERVER contract stays byte-identical; the
 * wire keeps engineering strings and this module turns them into human
 * sentences at the Toaster render point (D-UX1-1/2, frozen table).
 *
 * Rules (ordered):
 *   1. worker lock   -> "Another render or job step is running …"
 *   2. post lock     -> "A post is being processed right now …"
 *   3. TaskAlreadyQueued -> verbatim (already honest copy)
 *   4. network failure   -> "Can't reach the server …"
 *   5. unknown ENGINEER string (paths / errno / traceback / long hex)
 *      -> FIXED human title (mid-lane amendment, card §UX-1) + raw kept
 *      in `detail` (never in the title)
 *   6. everything else -> verbatim title (422/404 copy is human)
 *
 * `detail` is non-null only when the visible title differs from the raw
 * string — the Toaster shows its "details" disclosure exactly then.
 */
export interface HumanCopy {
  title: string;
  detail: string | null;
}

/** Titles never exceed this many characters before the ellipsis. */
const TITLE_MAX = 140;

const WORKER_LOCK_TITLE =
  "Another render or job step is running — try again in a moment.";
const POST_LOCK_TITLE = "A post is being processed right now — try again shortly.";
const NETWORK_TITLE =
  "Can't reach the server — check your connection and try again.";
const ENGINEER_TITLE =
  "Unexpected server error — open details for the technical message.";

/** Strings that read as engineer output: filesystem paths, errno
 * jargon, tracebacks, long hex dumps. Used ONLY on the unknown-error
 * path — a mapped class wins regardless. */
const ENGINEER_MARKERS: RegExp[] = [
  /(\S*\/){3,}\S/, // a run of ≥3 path segments
  /\[Errno\s*\d+\]/,
  /Traceback \(most recent call last\)/,
  /\b0x[0-9a-f]{8,}\b/i,
];

const NETWORK_RE =
  /^(Failed to fetch|Load failed|NetworkError.*)$/i;

function truncate(s: string): string {
  return s.length <= TITLE_MAX ? s : `${s.slice(0, TITLE_MAX - 1)}…`;
}

function looksEngineer(raw: string): boolean {
  return ENGINEER_MARKERS.some((re) => re.test(raw));
}

export function humanize(raw: string): HumanCopy {
  const text = raw ?? "";
  if (text === "") return { title: "", detail: null };
  // 1. worker lock — the complaint that started this lane.
  if (/worker lock held by another worker/.test(text)) {
    return { title: WORKER_LOCK_TITLE, detail: text };
  }
  // 2. post lock.
  if (/post lock held by/.test(text)) {
    return { title: POST_LOCK_TITLE, detail: text };
  }
  // 3. TaskAlreadyQueued — already honest, keep verbatim.
  if (/task for clip .* is already queued/.test(text)) {
    return { title: text, detail: null };
  }
  // 4. network failure (fetch rejects with these).
  if (NETWORK_RE.test(text)) {
    return { title: NETWORK_TITLE, detail: null };
  }
  // 5. unknown engineer string — raw paths/errnos NEVER in the title
  // (a truncation would still show a leading path, so the title is
  // fixed human copy and the raw string lives in the disclosure).
  if (looksEngineer(text)) {
    return { title: ENGINEER_TITLE, detail: text };
  }
  // 6. everything else (already-human validation copy) — verbatim;
  // an absurdly long one still truncates but keeps the raw reachable.
  if (text.length > TITLE_MAX) {
    return { title: truncate(text), detail: text };
  }
  return { title: text, detail: null };
}