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


def test_exactly_one_primary_in_settings(client):
    html = _settings_html(client)
    assert html.count('class="primary"') == 1
    assert "Preview diff" in html.split('class="primary"', 1)[1][:200]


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


def test_batch_section_stays_visible(client):
    html = _settings_html(client)
    start = html.find('<section id="batch"')
    assert start != -1
    body = html[start : start + 1500]
    assert "<details" not in body.split('<section id="gate"')[0]
    assert "Preview diff" in body


def test_job_card_delete_keeps_confirm_contract(client):
    html = client.get("/partials/joblist").text
    assert f'hx-post="/jobs/{JOB}/delete"' in html
    assert "hx-confirm=" in html.split(f'/jobs/{JOB}/delete"')[1][:400]
