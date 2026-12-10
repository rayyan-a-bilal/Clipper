"""Trim-visibility lane — 2026-12-10 user report:

"I did a trim and saved it, and then the re-render doesn't seem to do
anything."

ROOT CAUSE (evidence: run/audit.log + the tasks table, 2026-12-10):
every ``POST /clips/<id>/trim`` was a **422** (the 30–180 s cut gate
refused it — "too long"/"too short"), but the error fragment was
effectively INVISIBLE: it landed in ``#flash`` at the TOP of a long clip
page (off-screen), htmx never swaps non-2xx bodies so the toast mirror
in livepoll.js (``htmx:afterSwap``) never fired for errors, and the
flash auto-clears after 10 s. The operator believed the trim saved; the
follow-up re-renders were then correct NO-OPs (nothing had changed) and
the Activity tray showed a bare "done" — "re-render does nothing".

FIXES pinned here:
1. ``hxflash.js`` re-surfaces 4xx/5xx bodies beyond ``#flash``: mirrors
   them into the visible toast stack and scrolls the flash into view;
2. ``mutations.js`` gates the trim submit button: while the cut length
   is outside the gate (with the LEGACY 15 s floor mirrored from
   ``cuts.effective_cut``) the button is disabled and the inline warn
   shows — refusals happen BEFORE the request, not after;
3. ``queue._execute`` records a NO-OP rerender result as tray progress
   ("no changes — nothing to re-render") and the tray shows progress on
   ANY status, not only 'running' — a no-op is never a silent "done".

CPU-only: no browser, no ffmpeg — static-file pins + the fake-runner
supervisor pattern from test_quickclip_q6.
"""

# ruff: noqa: F811
from __future__ import annotations

from pathlib import Path

from clipper.config import Config
from clipper.db import Database
from clipper.web import queue as q

_WEB = Path(__file__).resolve().parents[1] / "src" / "clipper" / "web"
STATIC = _WEB / "static"
TEMPLATES = _WEB / "templates"


def _cfg(tmp_path: Path) -> Config:
    cfg = Config()
    cfg.paths.data_dir = str(tmp_path)
    cfg.sources.dir = str(tmp_path / "sources")
    return cfg


# ---------------------------------------------------------------------------
# 1. hxflash.js — errors beyond the off-screen #flash
# ---------------------------------------------------------------------------


def test_hxflash_mirrors_errors_to_toast():
    js = (STATIC / "hxflash.js").read_text()
    # the livepoll toast seam (window.__clipperMotion.toast) must be used,
    # so a 422/409/500 lands in the always-visible toast stack too.
    assert "__clipperMotion" in js
    assert "toast" in js
    # ...and the flash itself must be scrolled into view (it lives at the
    # TOP of the page — off-screen on long clip pages).
    assert "scrollIntoView" in js


# ---------------------------------------------------------------------------
# 2. mutations.js — the trim gate refuses BEFORE the request
# ---------------------------------------------------------------------------


def test_trim_save_button_gated_on_cut_length():
    js = (STATIC / "mutations.js").read_text()
    # the save-trim submit button is disabled while the length is outside
    # the gate (and on NaN) — the server 422 becomes unreachable from UI.
    assert "saveBtn.disabled = outside" in js
    assert "saveBtn.disabled = true" in js  # NaN branch


def test_trim_gate_mirrors_legacy_floor():
    js = (STATIC / "mutations.js").read_text()
    # cuts.effective_cut grandfathers original windows < 30 s down to a
    # 15 s floor — the client gate MUST mirror it or legacy clips get a
    # save button that is refused by the server anyway.
    assert "gateMin" in js
    assert "(plan.end - plan.start) < 30 ? 15 : 30" in js


# ---------------------------------------------------------------------------
# 3. queue — a no-op rerender is never a silent "done"
# ---------------------------------------------------------------------------


def test_noop_rerender_records_tray_progress(tmp_path):
    cfg = _cfg(tmp_path)
    db = Database(cfg)

    def runner(task, cfg_, conn):  # the m9-5 no-op summary shape
        return {"no_op": True, "dirty": [], "version": None}

    tq = q.TaskQueue(cfg, db=db, runners={"rerender": runner}, autostart=False)
    tid = tq.submit("rerender", {}, clip_id="clip-x")
    assert tq.run_pending() is True
    row = next(t for t in db.list_tasks() if t["id"] == tid)
    assert row["status"] == "done"
    assert "no changes" in (row["progress"] or "")


def test_real_render_task_progress_untouched(tmp_path):
    cfg = _cfg(tmp_path)
    db = Database(cfg)

    def runner(task, cfg_, conn):  # a real render summary
        return {"no_op": False, "dirty": ["trim"], "version": 2}

    tq = q.TaskQueue(cfg, db=db, runners={"rerender": runner}, autostart=False)
    tid = tq.submit("rerender", {}, clip_id="clip-x")
    assert tq.run_pending() is True
    row = next(t for t in db.list_tasks() if t["id"] == tid)
    assert row["status"] == "done"
    assert not row["progress"]


def test_non_dict_runner_result_never_breaks_finish(tmp_path):
    cfg = _cfg(tmp_path)
    db = Database(cfg)

    def runner(task, cfg_, conn):  # the download runner's shape (no dict)
        return None

    tq = q.TaskQueue(cfg, db=db, runners={"download": runner}, autostart=False)
    tid = tq.submit("download", {}, label="dl")
    assert tq.run_pending() is True
    row = next(t for t in db.list_tasks() if t["id"] == tid)
    assert row["status"] == "done"


# ---------------------------------------------------------------------------
# 4. the tray partial — progress shows on ANY status
# ---------------------------------------------------------------------------


def test_tray_template_shows_progress_on_done():
    tpl = (TEMPLATES / "partials" / "tasktray.html").read_text()
    # the old gate hid progress unless status == "running" — a completed
    # no-op note was invisible.
    assert 't.status == "running"' not in tpl
    assert "{% if t.progress %}" in tpl
