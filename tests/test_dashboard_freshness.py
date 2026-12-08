"""Dashboard freshness contract (2026-12-09, user: "updates take a minute").

Root causes pinned here:

1. **Cold-start gap** — the joblist / job-detail-head pollers were rendered
   only ``{% if state == "running" %}``. Right after RUN the job is
   ``queued``, so the page rendered with NO poller; the worker flipped to
   ``running`` moments later and the UI never noticed until a manual reload.
   Contract: a job in ``queued`` OR ``running`` keeps the poller armed.
   Terminal states (done/failed/awaiting_qc/...) never poll — unchanged.

2. **Background-tab freeze** — htmx timers freeze while the tab is hidden
   (phones; Chrome throttles to ~1/min). Contract: a wake-up script
   (``livepoll.js``) re-fires the ``load`` trigger of every live-polling
   element when the tab becomes visible again, and it is wired in
   ``base.html``.

CPU-only: TestClient + temp DB, no GPU, no browser.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from clipper.config import Config, PathsConfig, WebConfig
from clipper.db import Database
from clipper.web import create_app

JOB = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
JOB2 = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
TERMINAL = "cccccccccccccccccccccccccccccccc"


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
        conn.execute(
            "UPDATE jobs SET state = ?, created_at = ? WHERE job_id = ?",
            (state, f"2026-12-09T00:00:0{len(job_id) % 9}", job_id),
        )
        conn.commit()
    finally:
        conn.close()


def _client_for(states: dict[str, str]):
    """Build the app FIRST, then seed states: create_app runs
    reconcile_orphaned_runs, which (correctly) fails stranded 'running'
    rows when no worker holds the lock — seeding before app creation would
    make every 'running' fixture look like a crashed run."""
    tmp = Path(tempfile.mkdtemp())
    data = tmp / "data"
    data.mkdir(parents=True, exist_ok=True)
    cfg = Config(
        paths=PathsConfig(data_dir=str(data)), web=WebConfig(auth=False)
    )
    client = TestClient(create_app(cfg))
    for job_id, state in states.items():
        _mkjob(cfg, job_id, state)
    return client


POLLER = 'hx-trigger="load, every 2500ms"'


# ---------------------------------------------------------------------------
# 1. job-detail head: poll while queued OR running, never when terminal
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("state", ["running", "queued"])
def test_job_detail_polls_while_running_or_queued(tmp_path, state):
    client = _client_for({JOB: state})
    html = client.get(f"/partials/jobdetail/{JOB}").text
    assert POLLER in html, f"state={state}: poller not armed"


@pytest.mark.parametrize("state", ["done", "failed", "awaiting_qc"])
def test_job_detail_does_not_poll_when_terminal(tmp_path, state):
    client = _client_for({JOB: state})
    html = client.get(f"/partials/jobdetail/{JOB}").text
    assert POLLER not in html, f"state={state}: poller armed while terminal"


# ---------------------------------------------------------------------------
# 2. joblist: same contract on the list fragment
# ---------------------------------------------------------------------------

def test_joblist_polls_while_any_job_is_queued(tmp_path):
    client = _client_for({JOB: "queued"})
    html = client.get("/partials/joblist").text
    assert POLLER in html, "queued job present but list does not poll"


def test_joblist_polls_while_any_job_is_running(tmp_path):
    client = _client_for({JOB: "running"})
    html = client.get("/partials/joblist").text
    assert POLLER in html


def test_joblist_is_quiet_when_all_terminal(tmp_path):
    client = _client_for({JOB: "done", JOB2: "awaiting_qc"})
    html = client.get("/partials/joblist").text
    assert POLLER not in html, "polling with nothing in flight"


# ---------------------------------------------------------------------------
# 3. wake-on-visible: livepoll.js exists, is wired, and re-fires pollers
# ---------------------------------------------------------------------------

def test_livepoll_script_exists_and_is_wired():
    base = (
        Path(__file__).resolve().parents[1]
        / "src/clipper/web/templates/base.html"
    ).read_text()
    assert "livepoll.js" in base, "livepoll.js not loaded from base.html"
    js = (
        Path(__file__).resolve().parents[1]
        / "src/clipper/web/static/livepoll.js"
    ).read_text()
    assert "visibilitychange" in js
    # it must re-fire the htmx 'load' trigger on live-polling elements
    assert "hx-trigger" in js and "load" in js


def test_livepoll_is_served():
    tmp = Path(tempfile.mkdtemp())
    (tmp / "data").mkdir()
    cfg = Config(paths=PathsConfig(data_dir=str(tmp / "data")))
    client = TestClient(create_app(cfg))
    r = client.get("/static/livepoll.js")
    assert r.status_code == 200
    assert "javascript" in r.headers["content-type"]


# ---------------------------------------------------------------------------
# 4. clip grid: its OWN signature-gated region (m14 addendum) — the head
#    poller disarms on the terminal swap, so without this the final clips
#    never arrive without a manual reload.
# ---------------------------------------------------------------------------

def _seed_clip(cfg: Config, job_id: str, clip_id: str) -> None:
    """Write a minimal clip_plans.json + clips row (the rail's sources)."""
    from clipper.models import ClipPlan, ClipPlansArtifact, Layout

    job_dir = Path(cfg.paths.data_dir) / "jobs" / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    plan = ClipPlan(
        clip_id=clip_id, job_id=job_id,
        start=10.0, end=40.0, layout=Layout.center_crop, crop_path=[],
        weighted_score=0.8, title="seeded clip", hook_overlay="hook",
        description="d", hashtags=[], style_id="compact",
        caption_overrides=None, layout_overrides=None,
        forced=False, force_reason=None, status="pending_qc",
    )
    artifact = ClipPlansArtifact(schema_version=1, plans=[plan])
    (job_dir / "clip_plans.json").write_text(
        artifact.model_dump_json(indent=2), encoding="utf-8"
    )
    db = Database(cfg)
    conn = db.get_connection()
    try:
        conn.execute(
            "INSERT OR IGNORE INTO clips (clip_id, job_id, status) VALUES (?, ?, ?)",
            (clip_id, job_id, "pending_qc"),
        )
        conn.commit()
    finally:
        conn.close()


CLIP = JOB + "-clip01"


@pytest.mark.parametrize("state", ["running", "queued"])
def test_clip_grid_polls_while_in_flight(state):
    client = _client_for({JOB: state})
    html = client.get(f"/jobs/{JOB}").text
    assert f'hx-get="/partials/jobdetail_clips/{JOB}"' in html, (
        f"state={state}: clip section does not poll"
    )
    assert 'hx-target="#clips"' in html
    partial = client.get(f"/partials/jobdetail_clips/{JOB}").text
    assert 'data-sig="' in partial
    assert POLLER in partial


@pytest.mark.parametrize("state", ["done", "failed", "awaiting_qc"])
def test_clip_grid_is_quiet_when_terminal(state):
    client = _client_for({JOB: state})
    html = client.get(f"/jobs/{JOB}").text
    assert POLLER not in html.split('id="clips"')[1].split("<section")[0], (
        f"state={state}: clip poller armed while terminal"
    )
    # the region still exists (sig-gated swaps still work from other regions)
    assert 'id="clips"' in html


def test_clip_cards_carry_flash_keys(tmp_path):
    tmp = Path(tempfile.mkdtemp())
    data = tmp / "data"
    data.mkdir(parents=True, exist_ok=True)
    cfg = Config(paths=PathsConfig(data_dir=str(data)), web=WebConfig(auth=False))
    client = TestClient(create_app(cfg))
    _mkjob(cfg, JOB, "running")
    _seed_clip(cfg, JOB, CLIP)
    html = client.get(f"/jobs/{JOB}").text
    assert f'data-k="clip:{CLIP}"' in html, "clip card has no change-flash key"
    partial = client.get(f"/partials/jobdetail_clips/{JOB}").text
    assert f'data-k="clip:{CLIP}"' in partial
    assert "seeded clip" in partial
