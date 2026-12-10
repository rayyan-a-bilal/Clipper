"""Redesign R1 (docs/spec/cards/redesign-2026-12-09.md) — job-page tab
partials.

The lazy-segment pattern (senior-debugging Part B): each GET returns ONE
tab fragment computed from ITS OWN slice of the job context — the page
never re-derives the registry/gate/settings for a clips poll and vice
versa. This is the same shape as the existing `/partials/jobdetail*`
fragment routes; R2 wires the job page's tab bar onto these routes.

GET-only lane file (same precedent as ``runs.py`` / ``posts.py``): the
``routes.py`` GET set stays frozen for mutations — these are read-only
additions. Every fragment renders EXISTING partial markup (the job page
includes the same partials until R2), so a tab swap is byte-compatible
with the full page and no template is duplicated.
"""

from __future__ import annotations

from fastapi import FastAPI, HTTPException, Request
from fastapi.templating import Jinja2Templates

from clipper import progress as progress_mod

from . import routes

#: The only tab names this lane serves (anything else → 404, same shape
#: as a DB miss — never hint at the route family).
TABS = ("clips", "pipeline", "registry", "settings")

_TEMPLATE = {
    "clips": "partials/jobdetail_clips.html",
    "pipeline": "partials/jobdetail_pipeline.html",
    "registry": "partials/jobregistry.html",
    "settings": "partials/jobsettings.html",
}


def register(app: FastAPI) -> None:
    """Wire the read-only job-tab partial routes (GET only)."""
    templates: Jinja2Templates = app.state.templates

    @app.get("/partials/jobtabs/{job_id}/{tab}", include_in_schema=False)
    async def job_tab_partial(request: Request, job_id: str, tab: str):
        if tab not in TABS:
            raise HTTPException(status_code=404, detail=f"unknown tab: {tab}")
        job = routes._job_or_404(app, job_id)
        if tab == "clips":
            rails = routes._clip_rail(app, job)
            ctx = {
                "job": job,
                "clips": rails,
                # Same signature contract as the polled grid (m14) so R2's
                # livepoll gate works unchanged on the tab fragment.
                "clips_sig": routes._clips_sig(rails),
            }
        elif tab == "pipeline":
            ctx = {
                "job": job,
                "stages": routes._stage_rows(app, job_id),
                # The stepper shows intra-stage progress only while that
                # stage is actually in flight (m14-2 guard lives in the
                # partial itself).
                "progress": progress_mod.read_progress(
                    routes._job_dir(app, job_id)
                ),
            }
        elif tab == "registry":
            ctx = {
                "job": job,
                "registry": routes.candidate_registry(app, job_id),
            }
        else:  # settings
            ctx = {
                "job": job,
                "gate": routes._gate_view(app, job_id),
                "asr": routes._asr_view(app, job_id),
                # The batch panel disables itself + counts on `clips`.
                "clips": routes._clip_rail(app, job),
                "styles": [
                    {"id": sid, "label": s.label}
                    for sid, s in app.state.styles.items()
                ],
                "safe_zone_names": sorted(app.state.safe_zones),
            }
        return templates.TemplateResponse(request, _TEMPLATE[tab], ctx)
