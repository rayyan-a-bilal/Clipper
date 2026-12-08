"""Intra-stage progress contract (m14-2, docs/spec/m14-ux-motion.md).

"Scoring is in-flight" used to say nothing about minute 1 vs minute 19
of a long stage. Contract:

- ``clipper.progress`` is the publication channel (progress.json in the
  job dir): writers never raise, readers never raise.
- The polled head fragment renders the line ONLY when the file's stage
  matches the coarse stage with an in-flight fine AND the job is
  ``running``; ``progress`` (minus updated_at) is part of the head
  signature so progress ticks trigger the swap.
- ``worker.run_job`` clears a stale file when a run starts.

CPU-only: TestClient + temp DB, no GPU, no LLM.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient

from clipper import progress
from clipper.config import Config, PathsConfig, WebConfig
from clipper.db import Database, set_stage_state
from clipper.web import create_app

JOB = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
JOB_DIR_NAME = "jobs"


# ---- the module itself --------------------------------------------------


def test_roundtrip():
    d = Path(tempfile.mkdtemp())
    assert progress.read_progress(d) is None
    progress.write_progress(d, "scoring", 3, 12, "llm batch")
    p = progress.read_progress(d)
    assert p and (p["stage"], p["done"], p["total"], p["label"]) == (
        "scoring",
        3,
        12,
        "llm batch",
    )
    progress.clear_progress(d)
    assert progress.read_progress(d) is None


def test_reader_never_raises(tmp_path):
    d = tmp_path / "jd"
    d.mkdir()
    (d / "progress.json").write_text("{not json", encoding="utf-8")
    assert progress.read_progress(d) is None
    (d / "progress.json").write_text("[1,2]", encoding="utf-8")
    assert progress.read_progress(d) is None
    # writer into a nonexistent dir must not raise (best-effort)
    progress.write_progress(tmp_path / "nope", "render", 1, 2, "clip01")


# ---- the dashboard surface ----------------------------------------------


def _seeded(state: str, fine_state: str | None, prog: dict | None):
    """App FIRST, then seed (create_app reconciles stranded running rows)."""
    tmp = Path(tempfile.mkdtemp())
    data = tmp / "data"
    data.mkdir(parents=True, exist_ok=True)
    cfg = Config(paths=PathsConfig(data_dir=str(data)), web=WebConfig(auth=False))
    client = TestClient(create_app(cfg))
    db = Database(cfg)
    assert db.create_job(JOB, "/tmp/x.mp4", "c", "n")
    conn = db.get_connection()
    try:
        conn.execute("UPDATE jobs SET state = ? WHERE job_id = ?", (state, JOB))
        if fine_state:
            set_stage_state(conn, JOB, "scoring", fine_state)
        conn.commit()
    finally:
        conn.close()
    job_dir = data / JOB_DIR_NAME / JOB
    job_dir.mkdir(parents=True, exist_ok=True)
    if prog is not None:
        (job_dir / "progress.json").write_text(
            json.dumps(prog), encoding="utf-8"
        )
    return client


def test_head_renders_progress_while_the_stage_is_in_flight():
    client = _seeded(
        "running",
        "running",
        {"stage": "scoring", "done": 3, "total": 12, "label": "llm batch"},
    )
    html = client.get(f"/partials/jobdetail/{JOB}").text
    assert 'id="stage-progress"' in html
    assert "llm batch 3/12" in html


def test_progress_hidden_on_stage_mismatch():
    # scoring is in flight but the file is from `render` — must NOT show
    client = _seeded(
        "running",
        "running",
        {"stage": "render", "done": 2, "total": 5, "label": "clip02"},
    )
    html = client.get(f"/partials/jobdetail/{JOB}").text
    assert "stage-progress" not in html


def test_progress_hidden_when_job_not_running():
    client = _seeded(
        "awaiting_qc",
        "done",
        {"stage": "scoring", "done": 12, "total": 12, "label": "llm batch"},
    )
    html = client.get(f"/partials/jobdetail/{JOB}").text
    assert "stage-progress" not in html


def test_progress_ticks_change_the_head_signature():
    client = _seeded(
        "running",
        "running",
        {"stage": "scoring", "done": 3, "total": 12, "label": "llm batch"},
    )
    import re

    sig1 = client.get(f"/partials/jobdetail/{JOB}").text
    s1 = re.search(r'data-sig="([^"]+)"', sig1).group(1)
    # write a newer tick through the REAL writer
    root = client.app.state.root
    progress.write_progress(
        root / "jobs" / JOB, "scoring", 4, 12, "llm batch"
    )
    sig2 = re.search(
        r'data-sig="([^"]+)"', client.get(f"/partials/jobdetail/{JOB}").text
    ).group(1)
    assert s1 != sig2, "progress tick did not change the head signature"


def _sig(client) -> str:
    import re

    html = client.get(f"/partials/jobdetail/{JOB}").text
    return re.search(r'data-sig="([^"]+)"', html).group(1)


def test_updated_at_alone_does_not_change_the_signature():
    # updated_at is EXCLUDED — a rewritten timestamp with identical
    # counts must not defeat the swap-cancel gate.
    client = _seeded(
        "running",
        "running",
        {"stage": "scoring", "done": 3, "total": 12, "label": "llm batch"},
    )
    s1 = _sig(client)
    root = client.app.state.root
    p = progress.read_progress(root / "jobs" / JOB)
    p["updated_at"] = "2030-01-01T00:00:00"
    (root / "jobs" / JOB / "progress.json").write_text(json.dumps(p), encoding="utf-8")
    assert s1 == _sig(client)


def test_worker_clears_stale_progress_on_run_start(monkeypatch):
    # pin the cleanup call in worker.run_job without booting a run
    src = (
        Path(__file__).resolve().parents[1] / "src/clipper/worker.py"
    ).read_text()
    assert "progress.clear_progress" in src
