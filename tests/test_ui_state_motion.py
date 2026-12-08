"""State-change motion & feedback contract (m14, 2026-12-09).

The dashboard used to update SILENTLY: polled fragments swapped their
whole DOM with no cue about what changed, and a run finishing while the
user was elsewhere produced no notification at all. Contract pinned here
(see docs/spec/m14-ux-motion.md):

1. Keyed change-flash — meaningful units inside signature-gated polled
   fragments carry ``data-k`` keys; livepoll.js diffs old vs new fragment
   and pulses ``.state-flash`` on exactly the changed units after the
   swap. Unchanged DOM is never touched (button-safety invariant from
   the 2026-12-09 click-eating fix).
2. Terminal-transition toasts — live (queued/running) → terminal state
   flips raise an accessible toast (role=status, aria-live=polite).
3. Dropdown open motion + a change guard on the hand-rolled pipewrap
   poller (rebuild only when content actually differs).
4. Reduced motion — the global kill switch in app.css covers it all.

CPU-only: TestClient + temp DB, no GPU, no browser.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from clipper.config import Config, PathsConfig, WebConfig
from clipper.db import Database
from clipper.web import create_app

STATIC = Path("src/clipper/web/static")
TPL = Path("src/clipper/web/templates")

JOB = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"


def _app(tmp_path: Path) -> TestClient:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    cfg = Config(
        paths=PathsConfig(data_dir=str(data_dir)), web=WebConfig(auth=False)
    )
    return TestClient(create_app(cfg))


def _mkjob(cfg: Config, job_id: str, state: str) -> None:
    db = Database(cfg)
    assert db.create_job(job_id, "/tmp/x.mp4", "c", "n")
    conn = db.get_connection()
    try:
        conn.execute("UPDATE jobs SET state = ? WHERE job_id = ?", (state, job_id))
        conn.commit()
    finally:
        conn.close()


@pytest.fixture()
def client(tmp_path: Path):
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    cfg = Config(
        paths=PathsConfig(data_dir=str(data_dir)), web=WebConfig(auth=False)
    )
    _mkjob(cfg, JOB, "queued")
    with _app(tmp_path) as c:
        yield c, cfg


# ---- 1. keyed change-flash: the fragments carry stable keys -----------


def test_joblist_cells_carry_state_keys(client):
    c, _cfg = client
    html = c.get("/partials/joblist").text
    assert f'data-k="job:{JOB}"' in html
    assert f'data-k="state:{JOB}"' in html


def test_jobdetail_head_carries_keys(client):
    c, _cfg = client
    html = c.get(f"/partials/jobdetail/{JOB}").text
    assert f'data-k="state:{JOB}"' in html
    assert 'data-k="runctl"' in html
    assert 'data-k="step:' in html  # one per pipeline stage


def test_badge_macro_accepts_a_key():
    # the state badge in BOTH polled fragments is rendered through the
    # shared badge() macro — pin that it can carry data-k.
    src = (TPL / "partials/_ui.html").read_text()
    assert "data-k" in src


# ---- 2. livepoll.js: diff → flash → toast -----------------------------


def test_livepoll_diffs_and_flashes_changed_keys():
    js = (STATIC / "livepoll.js").read_text()
    assert "htmx:beforeSwap" in js and "htmx:afterSwap" in js
    assert "diffFragments" in js
    assert "state-flash" in js
    # flash must retrigger even for a repeated change (class remove + reflow)
    assert "offsetWidth" in js


def test_livepoll_toasts_terminal_transitions():
    js = (STATIC / "livepoll.js").read_text()
    assert "clipper-toasts" in js
    assert 'aria-live' in js and "polite" in js
    # live → terminal is the toast trigger; queued/running are the live set
    assert "queued" in js and "running" in js


def test_livepoll_exposes_test_seam():
    js = (STATIC / "livepoll.js").read_text()
    assert "__clipperMotion" in js
    for name in ("diffFragments", "flashKeys", "toast"):
        assert name in js


# ---- 3. pipewrap change guard (click-eating class of bug) -------------


def test_pipewrap_panel_rebuild_is_change_guarded():
    js = (STATIC / "pipewrap.js").read_text()
    # the panel's innerHTML assignment must be gated on a content compare
    assert "lastPanel" in js


# ---- 4. CSS: motion contract + reduced-motion coverage ----------------


def test_css_defines_state_flash_and_toast():
    css = (STATIC / "app.css").read_text()
    assert "@keyframes stateflash" in css
    assert ".state-flash" in css
    assert "#clipper-toasts" in css
    assert ".toast" in css
    assert "@keyframes toastin" in css


def test_css_defines_dropdown_open_motion():
    css = (STATIC / "app.css").read_text()
    assert "@keyframes panelin" in css
    assert "@keyframes sheetin" in css
    assert 'html[data-view="phone"]' in css


def test_reduced_motion_kill_switch_covers_everything():
    css = (STATIC / "app.css").read_text()
    # the global kill switch must neutralise BOTH transitions and
    # animations for every element — the new keyframes rely on it.
    m = re.search(
        r"@media \(prefers-reduced-motion: reduce\)\s*\{\s*\*\s*,\s*\*::before,"
        r"\s*\*::after\s*\{[^}]*transition:\s*none[^}]*animation:\s*none",
        css,
    )
    assert m, "global prefers-reduced-motion kill switch missing"


def test_toast_target_is_reachable_and_styled_not_animation_only():
    css = (STATIC / "app.css").read_text()
    # toasts must be visible without any animation (reduced motion):
    # the toast base style must not start at opacity 0.
    m = re.search(r"\.toast\s*\{([^}]*)\}", css)
    assert m
    assert "opacity: 0" not in m.group(1)


# ---- m14-3: mutation confirmations mirror into toasts -------------------
# Mutations (approve/reject/run/…) answer into #flash at the TOP of the
# page — off-screen on long clip pages and on phone. The toast must
# mirror whatever lands there, tone-matched, without removing #flash
# (it stays the persistent record and still auto-clears after 10 s).

def test_flash_mirrors_into_toasts():
    js = (STATIC / "livepoll.js").read_text()
    assert '#flash' in js, "no #flash mirror in livepoll.js"
    # tone detection uses the server's own classes
    assert "flash-ok" in js and "flash-err" in js
    # it must read the LAST <p> (mutation responses replace innerHTML)
    assert "lastElementChild" in js or "querySelectorAll" in js


# ---- m14-4: thumbnail skeleton while bytes are in flight ---------------


def test_thumb_skeleton_shimmers_while_loading():
    css = (STATIC / "app.css").read_text()
    # the well-coloured .thumb gets a shimmer while its <img> is still
    # fading in (fadein without .rd), and never once .noimg landed
    assert ":has(img.fadein:not(.rd))" in css
    assert "@keyframes thumbshimmer" in css
    m = re.search(r"\.thumb:has\(img\.fadein:not\(\.rd\)\)[^{]*\{", css)
    assert m and ":not(.noimg)" in m.group(0)
