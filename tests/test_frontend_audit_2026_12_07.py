"""2026-12-07 frontend-audit regression tests (CPU-only, temp DB, no network).

Second same-day frontend audit (senior-ui-ux pass over templates/statics).
Each test pins a FIXED defect so it cannot regress:

1. STOP RUN confirmation is htmx's NATIVE ``hx-confirm`` — the old inline
   ``onclick="return false"`` did NOT suppress the HTMX POST (browser-
   verified with playwright + the vendored htmx 1.9.12: cancelling the
   confirm dialog still fired ``POST /jobs/{id}/stop``).
2. The polled job-list fragment carries NO ``hx-push-url`` — htmx pushes
   the request path on every 2.5 s poll, filling browser history with
   ``/partials/joblist`` entries (back button landed on the raw fragment).
3. Gate-override success flash double-escaped ``&amp;`` (rendered
   literally as "&amp;" to the user).
4. ``mutations.js`` ``esc()`` escapes quotes (ASR sentence text with "
   broke out of double-quoted attributes).
5. ``pipewrap.js`` polls while the tab is visible (the old [open]/:hover
   gate froze the always-visible nav label) and degrades honestly to
   "api unavailable".
6. ``.flash-ok`` keeps the flash box but gets OK-green edges (the base
   ``#flash p`` error styling no longer swallows success flashes);
   ``--faint`` meets AA on --panel.
7. Google Fonts link is non-render-blocking (offline/tunnel deploys must
   never wait on fonts.googleapis.com).
"""

from __future__ import annotations

from pathlib import Path

from clipper.config import Config, PathsConfig
from clipper.db import Database

WEB = Path(__file__).resolve().parents[1] / "src" / "clipper" / "web"


def _app(tmp_path):
    from fastapi.testclient import TestClient

    from clipper.web import create_app

    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    cfg = Config(paths=PathsConfig(data_dir=str(data_dir)))
    return cfg, TestClient(create_app(cfg))


def _mkjob(cfg, job_id: str, state: str = "queued") -> None:
    db = Database(cfg)
    assert db.create_job(job_id, "/tmp/never-source.mp4", "client", "saas")
    (cfg.resolved_data_dir / "jobs" / job_id).mkdir(parents=True, exist_ok=True)
    conn = db.get_connection()
    try:
        conn.execute("UPDATE jobs SET state = ? WHERE job_id = ?", (state, job_id))
        conn.commit()
    finally:
        conn.close()


# --------------------------------------------------------------------------
# 1. STOP RUN — hx-confirm, never inline onclick + htmx
# --------------------------------------------------------------------------

def test_stop_run_uses_native_hx_confirm(tmp_path):
    cfg, client = _app(tmp_path)
    _mkjob(cfg, "j-run", state="running")
    html = client.get("/jobs/j-run").text
    assert "hx-confirm=" in html
    # the browser-verified-broken pattern must never come back
    assert "armed" not in html
    assert "onclick=" not in html.split('id="stoprun"')[1].split(">")[0]


def test_polled_joblist_has_no_push_url(tmp_path):
    cfg, client = _app(tmp_path)
    _mkjob(cfg, "j-run", state="running")
    html = client.get("/partials/joblist").text
    assert "hx-get" in html  # polling markup present
    assert "hx-push-url" not in html


# --------------------------------------------------------------------------
# 3. gate-override success flash — single escape
# --------------------------------------------------------------------------

def test_gate_override_flash_not_double_escaped(tmp_path):
    cfg, client = _app(tmp_path)
    _mkjob(cfg, "j-gate")
    r = client.post("/jobs/j-gate/gate-override", data={"weighted": "3.0"})
    assert r.status_code == 200
    assert "RE-SELECT &amp; RUN" in r.text  # exactly one escape in the HTML
    assert "&amp;amp;" not in r.text


# --------------------------------------------------------------------------
# 4–7. static assets (string-pinned, same style as the rest of the suite)
# --------------------------------------------------------------------------

def test_mutations_esc_escapes_quotes():
    js = (WEB / "static" / "mutations.js").read_text(encoding="utf-8")
    assert '&quot;' in js and "&#39;" in js
    # the tier-1 font-face style must be UPDATED on font change, not
    # created-once (the old guard froze the preview on the first font)
    assert "st.textContent =" in js


def test_pipewrap_polls_when_visible_and_degrades_honestly():
    js = (WEB / "static" / "pipewrap.js").read_text(encoding="utf-8")
    assert "[open], :hover" not in js  # stale-label gate removed
    assert "api unavailable" in js     # honest degradation, label included


def test_flash_ok_is_not_an_error_box():
    css = (WEB / "static" / "app.css").read_text(encoding="utf-8")
    assert "#flash .flash-err, #flash p {" not in css  # blanket error styling
    assert "#flash .flash-err, #flash > p {" in css
    assert "border-left-color: var(--ok)" in css       # success edges are green
    assert "--faint: #767d88" not in css               # AA-nudged --faint


def test_google_fonts_is_non_blocking():
    html = (WEB / "templates" / "base.html").read_text(encoding="utf-8")
    assert "fonts.googleapis.com/css2" in html
    # the live link must be the print-swap pattern (multi-line safe)
    assert "media=\"print\"" in html and "onload=" in html
    assert "<noscript>" in html  # no-JS fallback kept


def test_dead_css_removed():
    css = (WEB / "static" / "app.css").read_text(encoding="utf-8")
    assert ".badge.state-DONE, .badge.state-DONE" not in css
    assert ".s-ok" not in css and ".s-warn" not in css
    assert ".secafter" not in css
    assert 'class="btn"' not in (WEB / "templates" / "partials" / "_ui.html").read_text(
        encoding="utf-8")
