"""View-mode system tests (2026-12-09, CPU-only, no browser).

The dashboard has a desktop/phone layout switch (user request): the icon in
the topbar toggles <html data-view>, an inline pre-paint script resolves the
mode before first paint, and static/viewmode.js owns the toggle + persistence.
Each test pins one contract so it cannot regress:

1. <html> ships data-view="desktop" as the no-JS default.
2. The pre-paint inline script runs BEFORE the stylesheet link (a script
   after the CSS would flash the wrong layout on phones).
3. The toggle button exists in the topbar with both glyphs and an
   aria-label (screen readers announce "switch layout", not "unnamed button").
4. viewmode.js is wired with defer and contains the localStorage key and
   the effective-mode attribute write.
5. app.css keys phone mode on html[data-view="phone"] — NOT on media
   queries — so a desktop browser can preview the phone layout, and pins
   the touch-target rule (44px job actions) and full-width RUN.
6. The job-list fragment contract is untouched (the queue is still the
   polled region; no hx-push-url crept back in).
"""

from __future__ import annotations

from pathlib import Path

from clipper.config import Config, PathsConfig

WEB = Path(__file__).resolve().parents[1] / "src" / "clipper" / "web"


def _client(tmp_path):
    from fastapi.testclient import TestClient

    from clipper.web import create_app

    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    cfg = Config(paths=PathsConfig(data_dir=str(data_dir)))
    return TestClient(create_app(cfg))


def _mkjob(cfg, job_id: str, state: str = "queued") -> None:
    from clipper.db import Database

    db = Database(cfg)
    assert db.create_job(job_id, "/tmp/never-source.mp4", "client", "saas")
    conn = db.get_connection()
    try:
        conn.execute("UPDATE jobs SET state = ? WHERE job_id = ?", (state, job_id))
        conn.commit()
    finally:
        conn.close()


# --------------------------------------------------------------------------
# 1 + 2: the html attribute and the pre-paint script ordering
# --------------------------------------------------------------------------

def test_html_ships_default_desktop_and_prepaint_script(tmp_path):
    html = _client(tmp_path).get("/").text
    assert 'data-view="desktop"' in html
    assert "clipper.view" in html          # preference key read pre-paint
    # the inline resolver MUST come before the stylesheet, or phones flash
    # the desktop layout on first paint
    assert html.index("clipper.view") < html.index('/static/app.css')


# --------------------------------------------------------------------------
# 3: the toggle button
# --------------------------------------------------------------------------

def test_topbar_toggle_button_with_glyphs_and_label(tmp_path):
    html = _client(tmp_path).get("/").text
    assert 'id="viewtoggle"' in html
    assert 'class="viewtoggle"' in html
    assert 'aria-label="Switch between desktop and phone layout"' in html
    assert "ic-desk" in html and "ic-phone" in html
    # icon buttons must never rely on emoji or an empty label
    assert "<button" in html


# --------------------------------------------------------------------------
# 4: viewmode.js wiring
# --------------------------------------------------------------------------

def test_viewmode_js_is_deferred_and_owns_the_toggle(tmp_path):
    html = _client(tmp_path).get("/").text
    assert '<script src="/static/viewmode.js" defer></script>' in html
    js = (WEB / "static" / "viewmode.js").read_text(encoding="utf-8")
    assert "clipper.view" in js
    assert 'setAttribute("data-view"' in js
    assert "matchMedia" in js              # auto mode follows the viewport
    assert "addEventListener" in js        # the toggle is actually wired


# --------------------------------------------------------------------------
# 5: the CSS contract — data-view keyed, touch targets, full-width RUN
# --------------------------------------------------------------------------

def test_phone_mode_css_is_keyed_on_dataview_not_media(tmp_path):
    css = (WEB / "static" / "app.css").read_text(encoding="utf-8")
    assert 'html[data-view="phone"] .joblist' in css
    assert 'html[data-view="phone"] .jobact button { min-height: 44px;' in css
    assert ':not(.danger) { flex: 1 1 auto; }' in css   # RUN stretches
    assert 'html[data-view="desktop"] .viewtoggle .ic-phone' in css
    assert 'html[data-view="phone"] .viewtoggle .ic-desk' in css


def test_phone_pipeline_panel_is_a_viewport_anchored_bottom_sheet(tmp_path):
    """2026-12-09 user bug: the status panel clipped off-screen LEFT on
    phones (measured left=-183px @360w) because it was position:absolute
    anchored to the pill, which wraps near the left edge on narrow screens.
    Phone mode must anchor it to the VIEWPORT (fixed bottom sheet)."""
    css = (WEB / "static" / "app.css").read_text(encoding="utf-8")
    block = css.split('html[data-view="phone"] .pipe-panel {', 1)[1].split("}", 1)[0]
    assert "position: fixed;" in block
    assert "left: 10px;" in block and "right: 10px;" in block
    assert "bottom: 10px;" in block
    assert "width: auto;" in block   # not the 88vw that overflowed


# --------------------------------------------------------------------------
# 6: the queue fragment contract is untouched
# --------------------------------------------------------------------------

def test_joblist_fragment_still_polls_without_push_url(tmp_path):
    cfg = None
    client = _client(tmp_path)
    from clipper.config import Config as C
    from clipper.config import PathsConfig as P

    data_dir = tmp_path / "data"
    cfg = C(paths=P(data_dir=str(data_dir)))
    _mkjob(cfg, "j-view", state="running")
    html = client.get("/partials/joblist").text
    assert 'id="joblist"' in html
    assert "hx-trigger" in html            # running job → the region polls
    assert "hx-push-url" not in html       # the 2026-12-07 audit fix holds
