"""Audit 2026-12-10 lane U4 — persistent clip action bar (F2).

The clip page's primary actions must be visible without opening the
(JS-built, default-closed) Status accordion: a server-rendered .clipacts
bar under the video carries approve/reject/re-render/posting, posting to
the SAME mutation routes with hx-swap=none. One primary per view: approve
carries .primary only while status=pending_qc.

Additive contract: the #edit DOM contract and the Status section ids in
mutations.js stay untouched — pinned here so a future refactor cannot
"consolidate" the bar back into the accordion.
"""

import pytest
from fastapi.testclient import TestClient

from clipper.config import Config, PathsConfig
from clipper.db import Database
from clipper.models import ClipPlan, ClipPlansArtifact, Layout
from clipper.web.app import create_app

JOB = "job-u4-a"
CLIP_P = f"{JOB}-clip01"   # pending_qc
CLIP_A = f"{JOB}-clip02"   # approved


def _write(path, payload):
    path.write_text(payload.model_dump_json(indent=2) + "\n")


@pytest.fixture
def client(tmp_path):
    data = tmp_path / "data"
    job_dir = data / "jobs" / JOB
    job_dir.mkdir(parents=True)
    cfg = Config(paths=PathsConfig(data_dir=str(data)))
    app = create_app(cfg, assets_dir=tmp_path / "no-assets")
    db = Database(cfg)
    assert db.create_job(JOB, "/tmp/u4.mp4", "client", "science")
    plans = []
    for clip_id, status in ((CLIP_P, "pending_qc"), (CLIP_A, "approved")):
        plans.append(ClipPlan(
            clip_id=clip_id, job_id=JOB,
            start=10.0, end=50.0, layout=Layout.center_crop, crop_path=[],
            weighted_score=0.5, status=status,
            title=f"U4 clip {status}", hook_overlay="hook",
            description="fixture", hashtags=["#u4"],
        ))
    _write(job_dir / "clip_plans.json",
           ClipPlansArtifact(schema_version=1, plans=plans))
    conn = db.get_connection()
    for clip_id, status in ((CLIP_P, "pending_qc"), (CLIP_A, "approved")):
        conn.execute(
            "INSERT INTO clips (clip_id, job_id, status) VALUES (?, ?, ?)",
            (clip_id, JOB, status),
        )
    conn.commit()
    conn.close()
    return TestClient(app)


def _bar(html):
    start = html.find('class="clipacts"')
    assert start != -1, "clip action bar missing"
    return html[start : start + 2000]


def test_action_bar_present_under_video_with_all_four_actions(client):
    html = client.get(f"/clips/{CLIP_P}").text
    bar = _bar(html)
    for route in ("approve", "reject", "rerender"):
        assert f'hx-post="/clips/{CLIP_P}/{route}"' in bar
        assert "hx-swap=\"none\"" in bar
    assert f'href="/clips/{CLIP_P}/posting"' in bar
    # the bar sits inside the editor's side column, under the video
    assert html.find('class="clipacts"') < html.find('id="plan"')


def test_approve_is_primary_only_while_pending_qc(client):
    pending = _bar(client.get(f"/clips/{CLIP_P}").text)
    approved = _bar(client.get(f"/clips/{CLIP_A}").text)
    assert 'class="primary"' in pending.split("approve</button>")[0]
    assert "class=\"primary\"" not in approved


def test_status_section_and_edit_contract_untouched(client):
    # mutations.js still owns the Status section ids and the #edit data-*
    # contract (the bar is ADDITIVE, never a replacement).
    html = client.get(f"/clips/{CLIP_P}").text
    assert 'id="edit"' in html and 'data-clip=' in html
    assert 'id="edit-forms"' in html
    assert "/approve" in open(
        "src/clipper/web/static/mutations.js"
    ).read(), "Status-section approve button must remain"
