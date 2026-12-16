/** UX-3 (studio-ux card, 2026-12-16) — the studio navigation grammar.
 *
 * ONE pure copy of the studio route shape + the clip-destination law
 * (verdicts D-UX3-1/2), node-runnable like the other lib modules — the
 * pin suite runs THIS file through node, so drift fails the suite.
 *
 * Route grammar (D-UX3-1): ``#/job/<id>/studio[/<stage>][/clip/<clipId>]``
 * — the clip segment is the ONE selection channel: it survives refresh,
 * deep links and back/forward, and every in-app selection writes it.
 * The stage slot keeps the historical ``[a-z]+`` shape (unknown stage
 * words are StudioPage's fallback-stub concern, not a parse failure).
 */

/** A parsed studio route (all ids percent-DECODED). */
export interface StudioRoute {
  jobId: string;
  stage: string;
  clipId: string | null;
}

const STUDIO_RE =
  /^#\/job\/([^/]+)\/studio(?:\/(?!clip\/)([a-z]+))?(?:\/clip\/([^/]+))?$/;
/* NOTE: "clip/" in the stage slot is RESERVED (the lookahead) —
 * `#/job/<id>/studio/clip/<clipId>` parses as the DEFAULT stage plus a
 * clip selection (a stage-less deep link); a bare `/studio/clip` with no
 * tail stays a (stubbed) stage word. */

/** Parse a hash into a studio route; null for anything else. */
export function parseStudioRoute(hash: string): StudioRoute | null {
  const m = STUDIO_RE.exec(hash);
  if (!m) return null;
  return {
    jobId: decodeURIComponent(m[1]),
    stage: m[2] ?? "source",
    clipId: m[3] !== undefined ? decodeURIComponent(m[3]) : null,
  };
}

/** Build the studio hash for a job/stage/optional clip (percent-ENCODED
 * ids). The ONE writer of the selection channel. */
export function studioClipHash(
  jobId: string,
  stage: string,
  clipId?: string | null,
): string {
  const base = `#/job/${encodeURIComponent(jobId)}/studio/${stage}`;
  return clipId ? `${base}/clip/${encodeURIComponent(clipId)}` : base;
}

/** The destination law (D-UX3-2), frozen: a rendered clip reviews at
 * EXPORT (its own final media + download/posting); an unrendered clip
 * shapes at REFRAME. Zero-is-valid: the flag is the envelope's own
 * rendered verdict — never re-derived here. */
export function clipDestination(region: { rendered: boolean }): string {
  return region.rendered ? "export" : "reframe";
}