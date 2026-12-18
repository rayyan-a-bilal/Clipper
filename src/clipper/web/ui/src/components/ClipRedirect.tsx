/** CF-5 (clip-flow simplify, 2026-12-18, D-CF-5-1): the honest redirect
 * shim for the retired ``#/clip/<id>`` editor route.
 *
 * The editor page died in the page-consolidation lane — its verbs live
 * in the studio now. Old deep links (bookmarks, the Home recent-clips
 * strip) must not fall through to Home: the shim resolves the clip's
 * job through the EXISTING editor envelope (the only source of the
 * clip's ``job_id``) and lands on the studio through the FROZEN
 * destination law (D-UX3-2 — ``studionav.clipDestination``: rendered →
 * export, unrendered → reframe) and the ONE hash builder.
 *
 * Unknown clip → the honest error notice + projects link (the retired
 * editor's error-state treatment, verbatim). The posting sheet route
 * ``#/clip/<id>/posting`` is a DIFFERENT surface and never reaches here.
 */
import { useEffect, useState } from "react";

import { ApiError, getJson } from "../lib/api";
import { clipDestination, studioClipHash } from "../lib/studionav";

export function ClipRedirect({ clipId }: { clipId: string }) {
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    void (async () => {
      try {
        const env = await getJson<{
          clip: { job_id: string; rendered: boolean };
        }>(`/api/ui/clips/${encodeURIComponent(clipId)}/editor`);
        if (!alive) return;
        const dest = clipDestination({ rendered: env.clip.rendered });
        window.location.hash = studioClipHash(env.clip.job_id, dest, clipId);
      } catch (e) {
        if (!alive) return;
        setError(e instanceof ApiError ? e.message : String(e));
      }
    })();
    return () => {
      alive = false;
    };
  }, [clipId]);

  if (error !== null) {
    return (
      <div className="rounded border border-err/40 bg-card p-6 text-sm text-err">
        {error}{" "}
        <a href="#/projects" className="underline">
          back to projects
        </a>
      </div>
    );
  }

  return (
    <p className="p-6 text-sm text-ink-soft" role="status">
      opening clip…
    </p>
  );
}