"""Audit 2026-12-10 lane U5 — settings-tab finish (F7/F8/F14).

- F7: exactly ONE .primary in the Settings tab — Preview diff.
- F8: format/gate/ASR are folded <details> rows with current-value
  summaries; Batch-apply stays visible (never inside a <details>).
- F14: the job-card delete keeps its hx-confirm two-step contract.
"""

import pytest
from fastapi.testclient import TestClient

from clipper.config import Config, PathsConfig
from clipper.db import Database
from clipper.web.app import create_app

JOB = "job-u5-a"


@pytest.fixture
def client(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    cfg = Config(paths=PathsConfig(data_dir=str(data)))
    app = create_app(cfg, assets_dir=tmp_path / "no-assets")
    db = Database(cfg)
    assert db.create_job(JOB, "/tmp/u5.mp4", "client", "science")
    return TestClient(app)


def _settings_html(client):
    return client.get(f"/partials/jobtabs/{JOB}/settings").text


def test_no_primary_left_in_settings_after_v4(client):
    # 2026-12-10 studio overhaul V4: Preview diff MOVED to the clips-tab
    # style inspector — Settings holds only neutral per-job config writes,
    # so it must carry NO .primary at all (the old U5 pin asserted exactly
    # one; the invariant now lives at page level, see test_inspector_v4).
    html = _settings_html(client)
    assert 'class="primary"' not in html


def test_format_gate_asr_fold_with_value_summary(client):
    html = _settings_html(client)
    for sec, title in (("format", "Output format"),
                       ("gate", "Quality-gate thresholds"),
                       ("asr", "Transcription knobs")):
        start = html.find(f'<section id="{sec}">')
        assert start != -1
        body = html[start : start + 1200]
        assert '<details class="auditgroup setfold">' in body
        assert f"<span class=\"agrouptitle\">{title}</span>" in body
        assert "<summary>" in body
    # the current-value summary carries real numbers/labels
    assert "weighted ≥" in html
    assert "beam" in html


def test_batch_moved_to_inspector_in_v4(client):
    # 2026-12-10 studio overhaul V4: batch-apply left the Settings tab for
    # the clips-tab inspector — the Settings tab must not reference it.
    settings = _settings_html(client)
    assert 'id="batch"' not in settings
    assert "Preview diff" not in settings
    page = client.get(f"/jobs/{JOB}").text
    assert 'id="batch"' in page
    assert 'class="clipsplit"' in page


def test_job_card_delete_keeps_confirm_contract(client):
    html = client.get("/partials/joblist").text
    assert f'hx-post="/jobs/{JOB}/delete"' in html
    assert "hx-confirm=" in html.split(f'/jobs/{JOB}/delete"')[1][:400]
