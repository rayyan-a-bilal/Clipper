"""D2 — clean download buttons (docs/spec/cards/downloads-gpuhist-2026-12-10.md).

- Clip page: "download" anchor in the .clipacts bar, ONLY when the clip is
  rendered (final.mp4 on disk) — href carries ?download=1, desktop `download`
  attr, never .primary (one-primary-per-region: approve keeps that slot).
- Job head: "source video" anchor in .jobhead-acts, ONLY when proxy.mp4
  exists on disk — same pattern. Both contexts (_head_context polled AND
  _job_detail_context) must carry has_proxy or the button flickers on poll.
- Plain anchors: no JS, no htmx, no inline handlers (global fence).
"""

import pytest
from fastapi.testclient import TestClient

from clipper.config import Config, PathsConfig
from clipper.db import Database
from clipper.models import ClipPlan, ClipPlansArtifact, Layout
from clipper.web.app import create_app

JOB = "dl2-job"
CLIP_R = f"{JOB}-clip01"   # rendered (final.mp4 on disk)
CLIP_U = f"{JOB}-clip02"   # NOT rendered


def _write(path, payload):
    path.write_text(payload.model_dump_json(indent=2) + "\n")


def _plan(clip_id, status):
    return ClipPlan(
        clip_id=clip_id, job_id=JOB,
        start=10.0, end=50.0, layout=Layout.center_crop, crop_path=[],
        weighted_score=0.5, status=status,
        title=f"D2 {clip_id}", hook_overlay="hook",
        description="fixture", hashtags=["#d2"],
    )


@pytest.fixture
def client(tmp_path):
    data = tmp_path / "data"
    job_dir = data / "jobs" / JOB
    (job_dir / "clips" / CLIP_R).mkdir(parents=True)
    (job_dir / "clips" / CLIP_U).mkdir(parents=True)
    (job_dir / "clips" / CLIP_R / "final.mp4").write_bytes(b"\x00r")
    cfg = Config(paths=PathsConfig(data_dir=str(data)))
    app = create_app(cfg, assets_dir=tmp_path / "no-assets")
    db = Database(cfg)
    db.create_job(JOB, "/in/source video.mp4", "client", "science")
    _write(job_dir / "clip_plans.json",
           ClipPlansArtifact(schema_version=1, plans=[_plan(CLIP_R, "pending_qc"),
                                                      _plan(CLIP_U, "pending_qc")]))
    conn = db.get_connection()
    for clip_id in (CLIP_R, CLIP_U):
        conn.execute(
            "INSERT INTO clips (clip_id, job_id, status) VALUES (?, ?, ?)",
            (clip_id, JOB, "pending_qc"),
        )
    conn.commit()
    conn.close()
    return TestClient(app)


# -- clip bar ------------------------------------------------------------------


def test_rendered_clip_gets_download_in_action_bar(client):
    html = client.get(f"/clips/{CLIP_R}").text
    start = html.find('class="clipacts"')
    assert start != -1
    bar = html[start:start + 2500]
    assert f"/media/jobs/{JOB}/clips/{CLIP_R}/final.mp4?download=1" in bar
    assert " download" in bar  # the desktop download attribute
    assert "dlbtn" in bar
    # never steals the primary slot — approve keeps it
    dl = bar.find("dlbtn")
    assert 'class="primary"' not in bar[dl:dl + 300]


def test_unrendered_clip_has_no_download_button(client):
    html = client.get(f"/clips/{CLIP_U}").text
    start = html.find('class="clipacts"')
    bar = html[start:start + 2500] if start != -1 else ""
    assert "dlbtn" not in bar
    assert "final.mp4?download=1" not in html


# -- job head: source video ----------------------------------------------------


def test_source_button_hidden_without_proxy(client):
    html = client.get(f"/jobs/{JOB}").text
    assert "proxy.mp4?download=1" not in html


def test_source_button_present_with_proxy(tmp_path, client):
    # add proxy.mp4 to the fixture job and re-render
    proxy = tmp_path / "data" / "jobs" / JOB / "proxy.mp4"
    proxy.write_bytes(b"\x00p")
    html = client.get(f"/jobs/{JOB}").text
    assert f"/media/jobs/{JOB}/proxy.mp4?download=1" in html
    assert "dlbtn" in html


def test_source_button_survives_polled_head_context(client, tmp_path):
    # the head partial is re-rendered while a run is in flight — has_proxy
    # must be in BOTH contexts or the button flickers away mid-run.
    (tmp_path / "data" / "jobs" / JOB / "proxy.mp4").write_bytes(b"\x00p")
    frag = client.get(f"/partials/jobdetail/{JOB}").text
    assert f"/media/jobs/{JOB}/proxy.mp4?download=1" in frag


# -- no-JS / no-inline contract -------------------------------------------------


def test_download_buttons_are_plain_anchors(client):
    html = client.get(f"/clips/{CLIP_R}").text
    i = html.find("dlbtn")
    seg = html[max(0, i - 200):i + 300]
    assert "<a " in seg
    for sink in ("hx-post", "hx-get", "onclick"):
        assert sink not in seg
