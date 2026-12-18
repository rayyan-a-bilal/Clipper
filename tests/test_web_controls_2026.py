"""2026-12-07 dashboard-controls tests (CPU-only, temp DB, no network).

Covers the web surfaces added on 2026-12-07 (user audit of the live
dashboard):

* ``GET  /api/status``               — pipeline activity (nav dropdown)
* ``POST /jobs/{id}/stop``           — STOP RUN (stage-boundary halt)
* ``POST /api/shutdown``             — graceful server quit (button + CLI)
* ``POST /jobs/{id}/gate-override``  — M5c adjustable quality gate
* ``POST /jobs/{id}/reselect``       — apply gate + re-run selection
* ``worker.run_job(stop_event=...)`` — RunStopped at a stage boundary
* ``RunQueue.request_stop()``        — busy → True / idle → False

Selection fixtures mirror tests/test_selection_stage.py (same artifacts).
"""

from __future__ import annotations

import json
import threading

import pytest

from clipper import worker
from clipper.config import Config, PathsConfig
from clipper.db import Database


def _app(tmp_path):
    from fastapi.testclient import TestClient

    from clipper.web import create_app

    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    cfg = Config(paths=PathsConfig(data_dir=str(data_dir)))
    return cfg, TestClient(create_app(cfg))


def _mkjob(cfg, job_id: str) -> None:
    db = Database(cfg)
    assert db.create_job(job_id, "/tmp/never-source.mp4", "client", "saas")
    (cfg.resolved_data_dir / "jobs" / job_id).mkdir(parents=True, exist_ok=True)


# --------------------------------------------------------------------------
# /api/status
# --------------------------------------------------------------------------

def test_api_status_shape_and_states(tmp_path):
    cfg, client = _app(tmp_path)
    _mkjob(cfg, "j-pass")
    _mkjob(cfg, "j-fail")
    conn = Database(cfg).get_connection()
    try:
        conn.execute("UPDATE jobs SET state = 'awaiting_qc' WHERE job_id = 'j-pass'")
        conn.execute("UPDATE jobs SET state = 'failed' WHERE job_id = 'j-fail'")
        conn.commit()
    finally:
        conn.close()

    # T1a re-aim: /api/status died with the classic pipewrap — the job
    # states ride the SPA jobs envelope now (same DB rows, honest states).
    r = client.get("/api/ui/jobs")
    assert r.status_code == 200
    body = r.json()
    states = {j["job_id"]: j["state"] for j in body["jobs"]}
    assert states["j-pass"] == "awaiting_qc"
    assert states["j-fail"] == "failed"


# --------------------------------------------------------------------------
# STOP RUN
# --------------------------------------------------------------------------

def test_stop_idle_is_honest_noop(tmp_path):
    # T1b re-aim: the /api/ui stop mirror carries the shared-half text.
    cfg, client = _app(tmp_path)
    _mkjob(cfg, "j-stop")
    r = client.post("/api/ui/jobs/j-stop/stop")
    assert r.status_code == 200
    assert "in flight" in r.json()["message"]


def test_stop_unknown_job(tmp_path):
    _, client = _app(tmp_path)
    assert client.post("/api/ui/jobs/nope/stop").status_code == 404


def test_request_stop_busy_vs_idle(tmp_path):
    from clipper.runsvc import RunQueue

    started = threading.Event()
    release = threading.Event()

    def run_fn(job_id, retry, stop_after=None):
        started.set()
        release.wait(timeout=5)

    cfg, _ = _app(tmp_path)
    _mkjob(cfg, "j-busy")
    q = RunQueue(cfg, run_fn=run_fn)
    try:
        q.enqueue("j-busy")
        started.wait(timeout=5)
        assert q.request_stop() is True    # busy → stop signalled
    finally:
        release.set()
        q.wait_done(timeout=10)
        q.stop()
    assert q.request_stop() is False       # idle → honest no-op


def test_run_job_stop_event_halts_before_first_stage(tmp_path):
    """Preset stop event → RunStopped raised, no stage runs, job failed
    with the 'stopped by user' reason (the dashboard contract)."""
    cfg, _ = _app(tmp_path)
    _mkjob(cfg, "j-runstop")

    ran = []

    class _Rec:
        def run(self, job_id, cfg_, conn):
            ran.append(job_id)

    from clipper import worker_plan

    runners = {spec.name: _Rec() for spec in worker_plan.STAGE_PLAN}
    ev = threading.Event()
    ev.set()
    conn = Database(cfg).get_connection()
    try:
        # RunStopped is a WorkerError; run_job may wrap it ("halted before
        # any stage") — either way it is a WorkerError, never a silent no-op
        with pytest.raises(worker.WorkerError):
            worker.run_job(
                "j-runstop", cfg, conn, runners,
                stop_event=ev,
            )
    finally:
        conn.close()

    assert ran == []  # nothing executed after a requested stop
    conn = Database(cfg).get_connection()
    try:
        state = conn.execute(
            "SELECT state FROM jobs WHERE job_id = 'j-runstop'"
        ).fetchone()[0]
        rep = conn.execute(
            "SELECT report_json FROM job_reports WHERE job_id = 'j-runstop'"
        ).fetchone()
    finally:
        conn.close()
    assert state == "failed"
    assert rep is not None and "stopped by user" in (rep[0] or "")


# --------------------------------------------------------------------------
# M5c gate override (web + selection-stage honouring it)
# --------------------------------------------------------------------------

def test_gate_override_save_and_reselect_resets_stages(tmp_path):
    cfg, client = _app(tmp_path)
    _mkjob(cfg, "j-gate")
    conn = Database(cfg).get_connection()
    try:
        for name in ("selection", "clip_plans"):
            conn.execute(
                "INSERT INTO stages (job_id, name, state) VALUES (?, ?, 'done')",
                ("j-gate", name),
            )
        conn.commit()
    finally:
        conn.close()

    # T1b re-aim: the /api/ui gate/reselect mirrors (same shared halves).
    r = client.post(
        "/api/ui/jobs/j-gate/gate-override",
        data={"weighted": "5.5", "hook": "4", "self_contained": "5",
              "target_count": "2"},
    )
    assert r.status_code == 200
    gate_file = cfg.resolved_data_dir / "jobs/j-gate/gate_override.json"
    payload = json.loads(gate_file.read_text(encoding="utf-8"))
    assert payload["gate"]["weighted"] == 5.5
    assert payload["target_count"] == 2

    assert client.post("/api/ui/jobs/j-gate/gate-override", data={}).status_code == 400

    r = client.post("/api/ui/jobs/j-gate/reselect")
    assert r.status_code == 200
    conn = Database(cfg).get_connection()
    try:
        for name in ("selection", "clip_plans"):
            st = conn.execute(
                "SELECT state FROM stages WHERE job_id = 'j-gate' AND name = ?",
                (name,),
            ).fetchone()[0]
            assert st == "pending"
    finally:
        conn.close()


def test_selection_stage_honours_loose_gate_override(tmp_path, monkeypatch):
    """The WHOLE POINT of the panel: a loose job-level gate lets through
    a borderline clip the default gate rejects — and the summary records
    which gate actually applied."""
    import tests.test_selection_stage as tsel

    JOB_ID = "j-sel"
    cfg, _ = _app(tmp_path)
    data_dir = cfg.resolved_data_dir / "jobs" / JOB_ID

    candidates = tsel._candidates(1)

    def _borderline_score(cand):
        base = tsel._good_score(cand)
        # borderline: hook just under the default hook gate (6)
        return base.model_copy(update={"hook": 5, "payoff": 5,
                                       "self_contained": 5})

    from clipper.models import (
        CandidatesArtifact,
        ProbeResult,
        ScoresArtifact,
        SentencesArtifact,
        ShotsArtifact,
        SilenceArtifact,
        WordsArtifact,
    )

    duration = candidates[-1].end + 10.0
    probe = ProbeResult(
        duration_s=duration, width=1920, height=1080, fps=30.0,
        vcodec="h264", acodec="aac", has_audio=True, size_bytes=1000,
        schema_version=1,
    )
    artifacts = {
        "probe.json": probe,
        "sentences.json": SentencesArtifact(sentences=tsel._SENTENCES),
        "words.json": WordsArtifact(words=tsel._WORDS),
        "silence.json": SilenceArtifact(regions=[]),
        "shots.json": ShotsArtifact(shots=[]),
        "candidates.json": CandidatesArtifact(candidates=candidates),
    }
    data_dir.mkdir(parents=True, exist_ok=True)

    def _write_scores(hook: float) -> None:
        score = _borderline_score(candidates[0]).model_copy(update={"hook": hook})
        a = ScoresArtifact(model="testmodel", scores=[score])
        (data_dir / "scores.json").write_text(
            a.model_dump_json(indent=2) + "\n", encoding="utf-8"
        )

    for name, artifact in artifacts.items():
        (data_dir / name).write_text(
            (artifact.model_dump_json(indent=2) if name != "probe.json"
             else ProbeResult(**probe.model_dump()).model_dump_json(indent=2))
            + "\n",
            encoding="utf-8",
        )

    db = Database(cfg)
    assert db.create_job(JOB_ID, "/tmp/never-source.mp4", "client", "saas")

    from clipper.stages import select as sel

    def _run():
        conn = Database(cfg).get_connection()
        try:
            return sel.run_selection_stage(JOB_ID, cfg, conn)
        finally:
            conn.close()

    _write_scores(5.0)
    s1 = _run()
    assert s1["selected"] == 0          # default gate (hook>=6) rejects it

    # Loosen the gate per-job → same artifact now passes.
    (data_dir / "gate_override.json").write_text(
        json.dumps({
            "schema_version": 1,
            "gate": {"weighted": 2.0, "hook": 4.0, "self_contained": 4.0},
            "target_count": 1,
        }, indent=2) + "\n",
        encoding="utf-8",
    )
    conn = Database(cfg).get_connection()
    try:
        conn.execute(
            "UPDATE stages SET state = 'pending', error = NULL WHERE "
            "job_id = ? AND name = 'selection'", (JOB_ID,),
        )
        conn.commit()
    finally:
        conn.close()

    s2 = _run()
    assert s2["selected"] == 1
    assert "gate_override" in s2 and "hook=4.0" in s2["gate_override"]


# --------------------------------------------------------------------------
# graceful shutdown endpoint (does NOT actually kill the test process —
# the timer fires after the response; TestClient process is ours, so we
# assert the CONTRACT: 200 + flash fragment. The real SIGINT path is
# exercised manually against the live server.)
# --------------------------------------------------------------------------

def test_shutdown_endpoint_contract(monkeypatch):
    """/api/shutdown must respond 200 + flash before firing SIGINT; and
    firing the signal must never raise inside the handler."""

    _, client = _app(tmp_path := __import__("pathlib").Path("/tmp/shutdn-test"))

    sent = []

    def _fake_timer(interval: float, fn=None):
        sent.append(fn)
        return _NullTimer()

    class _NullTimer:
        def start(self):
            pass

    import threading as _t
    monkeypatch.setattr(_t, "Timer", _fake_timer)
    r = client.post("/api/shutdown")
    assert r.status_code == 200
    assert "shutting down" in r.text.lower()
    assert len(sent) == 1   # exactly one SIGINT scheduled
