"""CF-2 (clip-flow simplify, 2026-12-18) — "Generate transcript" means
TRANSCRIPT. Binding discovery: docs/spec/clipflow-audit-2026-12-18.md F2;
lane verdicts D-CF-2-1…8 in docs/spec/cards/clip-flow-simplify-2026-12-18.md.

The user's live complaint: clicking **Generate transcript** ran the WHOLE
pipeline (quick mode auto-generated candidates + up to 10 clip plans). The
fix: a `stop_after` knob on the worker + the run queue, ONE new mirror
`POST /api/ui/jobs/{id}/transcribe`, and the studio button fires ONLY
transcription — Auto-clip keeps the full pipeline.

CPU-only: FakeStageRunner family, a fake RunQueue recorder, TestClient.
No GPU, no pipeline, no LLM.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path

import pytest

from clipper import db as db_helpers
from clipper import runsvc, worker
from clipper.config import Config, PathsConfig
from clipper.db import Database
from clipper.worker_plan import (
    ALL_STAGE_SPECS,
    QUICK_STAGE_PLAN,
    STAGE_PLAN,
)

REPO = Path(__file__).resolve().parent.parent
UI_SRC = REPO / "src" / "clipper" / "web" / "ui" / "src"

JOB = "job-cf2"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)


def _cfg(tmp_path: Path) -> Config:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    return Config(paths=PathsConfig(data_dir=str(data_dir)))


def _mk_job(cfg: Config, job_id: str = JOB, mode: str = "quick") -> None:
    dbobj = Database(cfg)
    assert dbobj.create_job(
        job_id, "/tmp/cf2-source.mp4", "client", "niche", mode=mode
    )


def _state(conn: sqlite3.Connection, job_id: str) -> str | None:
    row = db_helpers.get_job(conn, job_id)
    return None if row is None else row["state"]


def _fine_states(conn: sqlite3.Connection, job_id: str) -> dict[str, str]:
    cur = conn.cursor()
    cur.execute("SELECT name, state FROM stages WHERE job_id = ?", (job_id,))
    return {r[0]: r[1] for r in cur.fetchall()}


class RecordingRunner:
    """A stage runner that records coarse-stage calls AND does the fine
    bookkeeping a real stage would: writes each artifact of the coarse
    spec (valid schema_version=1 JSON / fake bytes) and marks the fine
    rows done — so the coarse skip law (is_coarse_done) sees the truth
    on a follow-up run."""

    def __init__(self, cfg: Config, spec) -> None:
        self.cfg = cfg
        self.spec = spec
        self.calls: list[str] = []

    def run(self, job_id: str, cfg: Config, conn: sqlite3.Connection) -> None:
        self.calls.append(self.spec.name)
        job_dir = cfg.resolved_data_dir / "jobs" / job_id
        job_dir.mkdir(parents=True, exist_ok=True)
        artifacts = list(self.spec.artifacts)
        for i, fine in enumerate(self.spec.required):
            artifact_name = artifacts[i] if i < len(artifacts) else artifacts[0]
            path = job_dir / artifact_name
            path.parent.mkdir(parents=True, exist_ok=True)
            if path.suffix == ".json":
                path.write_text(
                    json.dumps({"schema_version": 1, artifact_name: {}})
                )
            elif not path.exists():
                path.write_bytes(b"\x00fake")
            db_helpers.set_stage_state(
                conn, job_id, fine, "done", artifact_path=str(path)
            )
        conn.commit()


def _runners(cfg: Config, mode: str) -> dict:
    """Mode plan wins for shared stages; fill the rest of the runner
    vocabulary so `_runners_for` validation passes (a stop_after run
    still registers the whole dict — production STAGE_RUNNERS does)."""
    plan = QUICK_STAGE_PLAN if mode == "quick" else STAGE_PLAN
    specs = {spec.name: spec for spec in plan}
    for spec in ALL_STAGE_SPECS:
        specs.setdefault(spec.name, spec)
    return {name: RecordingRunner(cfg, spec) for name, spec in specs.items()}


# ------------------------------------------------------- D-CF-2-1 worker knob


def test_run_job_stop_after_transcribe_runs_only_prep_and_transcribe(
    tmp_path,
):
    """D-CF-2-1: the run executes the mode plan up to and INCLUDING
    `transcribe` — analyze/quick_split/candidates/clip_plans/layout/render
    NEVER start. Quick mode is the user's complaint scenario."""
    cfg = _cfg(tmp_path)
    _mk_job(cfg, mode="quick")
    dbobj = Database(cfg)
    conn = dbobj.get_connection()
    runners = _runners(cfg, "quick")
    worker.run_job(JOB, cfg, conn, runners, stop_after="transcribe")
    called = [r.calls[0] for r in runners.values() if r.calls]
    assert called == ["prep", "transcribe"]
    fine = _fine_states(conn, JOB)
    assert fine["transcribe"] == "done"
    assert fine["sentences"] == "done"
    for untouched in ("shots", "quick_split", "clip_plans", "layout", "render"):
        assert untouched not in fine or fine[untouched] != "done"


def test_run_job_stop_after_works_on_the_smart_plan_too(tmp_path):
    """The knob is mode-agnostic: smart mode stops after prep+transcribe
    too (candidates/scoring/selection/clip_plans never run)."""
    cfg = _cfg(tmp_path)
    _mk_job(cfg, mode="smart")
    dbobj = Database(cfg)
    conn = dbobj.get_connection()
    runners = _runners(cfg, "smart")
    worker.run_job(JOB, cfg, conn, runners, stop_after="transcribe")
    called = [r.calls[0] for r in runners.values() if r.calls]
    assert called == ["prep", "transcribe"]
    assert "candidates" not in [r.calls[0] for r in runners.values() if r.calls]


def test_run_job_stop_after_unknown_stage_raises_before_anything_runs(
    tmp_path,
):
    """D-CF-2-1: an unknown stage name is a caller error — ValueError
    naming the vocabulary, BEFORE the lock: no runner runs, the job row
    is untouched."""
    cfg = _cfg(tmp_path)
    _mk_job(cfg)
    dbobj = Database(cfg)
    conn = dbobj.get_connection()
    runners = _runners(cfg, "quick")
    with pytest.raises(ValueError, match="stop_after"):
        worker.run_job(JOB, cfg, conn, runners, stop_after="transcripts")
    assert all(not r.calls for r in runners.values())
    assert _state(conn, JOB) == "queued"


def test_stop_after_outside_the_mode_plan_fails_loudly(tmp_path):
    """Review hardening (pre-landing): a knob valid in the stage
    VOCABULARY but absent from the job's MODE plan ("scoring" on a quick
    job) must NEVER degrade into a silent full run — WorkerError before
    any state write, no runner runs, the job row stays `queued`."""
    cfg = _cfg(tmp_path)
    _mk_job(cfg, mode="quick")
    dbobj = Database(cfg)
    conn = dbobj.get_connection()
    runners = _runners(cfg, "quick")
    with pytest.raises(worker.WorkerError, match="mode plan"):
        worker.run_job(JOB, cfg, conn, runners, stop_after="scoring")
    assert all(not r.calls for r in runners.values())
    assert _state(conn, JOB) == "queued"


# ------------------------------------------------------ D-CF-2-2 final state


def test_stop_after_run_ends_in_queued_state_with_honest_report(tmp_path):
    """D-CF-2-2: an early stop is a SUCCESSFUL partial run — the job
    returns to `queued` (the established pipeline-not-run state) and
    report.json MIRRORS the job row with an honest zero clip count."""
    cfg = _cfg(tmp_path)
    _mk_job(cfg, mode="quick")
    dbobj = Database(cfg)
    conn = dbobj.get_connection()
    runners = _runners(cfg, "quick")
    worker.run_job(JOB, cfg, conn, runners, stop_after="transcribe")
    assert _state(conn, JOB) == "queued"
    report = json.loads(
        (cfg.resolved_data_dir / "jobs" / JOB / "report.json").read_text()
    )
    assert report["state"] == "queued"
    assert report["clip_count"] == 0
    # the run itself is recorded honestly: prep+transcribe done, the rest
    # simply absent (never started — not "failed", not "skipped").
    ran = [s["name"] for s in report["stages"] if s["state"] == "done"]
    assert ran == ["prep", "transcribe"]


def test_full_run_after_transcript_only_resumes_at_analyze(tmp_path):
    """D-CF-2-2: the queued state keeps the run affordance honest — a
    later FULL run skips the completed prep+transcribe and runs the
    rest; the job then ends done (zero clips is valid)."""
    cfg = _cfg(tmp_path)
    _mk_job(cfg, mode="quick")
    dbobj = Database(cfg)
    conn = dbobj.get_connection()
    first = _runners(cfg, "quick")
    worker.run_job(JOB, cfg, conn, first, stop_after="transcribe")
    second = _runners(cfg, "quick")
    worker.run_job(JOB, cfg, conn, second)
    called = [r.calls[0] for r in second.values() if r.calls]
    assert "prep" not in called and "transcribe" not in called
    assert called == [
        "analyze",
        "quick_split",
        "clip_plans",
        "layout",
        "render",
    ]
    assert _state(conn, JOB) == "done"


# --------------------------------------------------------- D-CF-2-3 queue


def test_runqueue_passes_stop_after_to_run_fn(tmp_path):
    """D-CF-2-3: enqueue(stop_after=...) reaches run_fn as the THIRD
    argument (the ONE call shape — no conditional arity)."""
    cfg = _cfg(tmp_path)
    _mk_job(cfg)
    done = threading.Event()
    seen: list[tuple] = []

    def run_fn(job_id: str, retry: bool, stop_after=None) -> None:
        seen.append((job_id, retry, stop_after))
        done.set()

    q = runsvc.RunQueue(cfg, run_fn=run_fn)
    try:
        q.enqueue(JOB, stop_after="transcribe")
        assert done.wait(10.0)
        assert q.wait_done(timeout=10.0)
        assert seen == [(JOB, False, "transcribe")]
    finally:
        q.stop()


def test_runqueue_default_enqueue_still_passes_none(tmp_path):
    """Backward compatibility: a plain enqueue delivers stop_after=None
    (the full-pipeline contract is unchanged)."""
    cfg = _cfg(tmp_path)
    _mk_job(cfg)
    done = threading.Event()
    seen: list[tuple] = []

    def run_fn(job_id: str, retry: bool, stop_after=None) -> None:
        seen.append((job_id, retry, stop_after))
        done.set()

    q = runsvc.RunQueue(cfg, run_fn=run_fn)
    try:
        q.enqueue(JOB)
        assert done.wait(10.0)
        assert q.wait_done(timeout=10.0)
        assert seen == [(JOB, False, None)]
    finally:
        q.stop()


def test_runqueue_rejects_unknown_stop_after_before_the_queue_moves(
    tmp_path,
):
    """D-CF-2-3: a bad knob is a caller error raised BEFORE any queue
    mutation — no ghost entry, queue stays idle."""
    cfg = _cfg(tmp_path)
    _mk_job(cfg)
    calls: list[str] = []
    q = runsvc.RunQueue(
        cfg, run_fn=lambda job_id, retry, stop_after=None: calls.append(job_id)
    )
    try:
        with pytest.raises(ValueError, match="stop_after"):
            q.enqueue(JOB, stop_after="nope")
        assert q.wait_done(timeout=2.0)
        assert calls == []
    finally:
        q.stop()


# --------------------------------------------------------- D-CF-2-4 mirror


class FakeRunQueue:
    """Records enqueue (now a TRIPLE) — the real RunQueue would start the
    actual pipeline, which no test here may do (T1mirror precedent)."""

    def __init__(self) -> None:
        self.enqueued: list[tuple[str, bool, str | None]] = []
        self.busy = False

    def enqueue(self, job_id: str, retry: bool = False, stop_after=None) -> None:
        from clipper.runsvc import RunBusy

        if self.busy:
            raise RunBusy("a pipeline run is already in progress")
        self.enqueued.append((job_id, retry, stop_after))


@pytest.fixture
def web(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from clipper.web.app import create_app

    cfg = Config()
    cfg.paths.data_dir = str(tmp_path)
    cfg.sources.dir = str(tmp_path / "sources")
    app = create_app(cfg)
    app.state.task_queue.stop()
    fake = FakeRunQueue()
    app.state.run_queue.stop()
    app.state.run_queue = fake  # type: ignore[assignment]
    db = Database(cfg)
    assert db.create_job(JOB, "/tmp/cf2-source.mp4", "client", "saas")
    return {
        "client": TestClient(app),
        "app": app,
        "cfg": cfg,
        "queue": fake,
        "db": db,
    }


TRANSCRIBE_MSG = (
    "Transcription queued — transcript only; no candidates, no clips. "
    "Auto-clip still runs the full pipeline."
)


def test_transcribe_mirror_enqueues_stop_after_run(web):
    """D-CF-2-4: the new mirror enqueues retry=False +
    stop_after="transcribe" through the SHARED half and returns the ONE
    message copy."""
    r = web["client"].post(f"/api/ui/jobs/{JOB}/transcribe")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["message"] == TRANSCRIBE_MSG
    assert web["queue"].enqueued == [(JOB, False, "transcribe")]


def test_transcribe_mirror_unknown_job_404(web):
    r = web["client"].post("/api/ui/jobs/no-such-job/transcribe")
    assert r.status_code == 404
    assert web["queue"].enqueued == []


def test_transcribe_mirror_busy_409(web):
    web["queue"].busy = True
    r = web["client"].post(f"/api/ui/jobs/{JOB}/transcribe")
    assert r.status_code == 409
    assert web["queue"].enqueued == []


def test_run_mirror_stays_knob_free(web):
    """SU-3 D-SU3-3 law survives CF-2: the G3 /run mirror is unchanged —
    plain enqueue, no stop_after, SAME message text."""
    r = web["client"].post(f"/api/ui/jobs/{JOB}/run")
    assert r.status_code == 200
    assert web["queue"].enqueued == [(JOB, False, None)]
    assert (
        web["queue"].enqueued[0][2] is None
    ), "the /run mirror must NEVER carry a stop_after"


# --------------------------------------------------------- D-CF-2-5 frontend


def _page() -> str:
    return (UI_SRC / "pages" / "StudioPage.tsx").read_text(encoding="utf-8")


def test_transcript_button_fires_the_transcribe_mirror():
    """D-CF-2-5: the page-owned transcribeOnly handler POSTs the NEW
    mirror; the transcript-run button fires IT (not onAutoClip)."""
    src = _page()
    assert "/transcribe`" in src or "/transcribe\"" in src
    assert "transcribeOnly" in src
    import re

    m = re.search(r"transcript-run[\s\S]{0,600}?</(GlassButton|button)>", src)
    assert m, "the transcript button must render"
    assert "onClick={onTranscribe}" in m.group(0)
    assert "onAutoClip" not in m.group(0)


def test_transcript_tooltip_is_honest_about_scope():
    """D-CF-2-5: the tooltip says TRANSCRIPT ONLY — the SU-1 tooltip
    ("run the pipeline — the transcript stage runs first") lied about
    scope and is gone."""
    src = _page()
    assert "runs transcription only" in src
    assert "run the pipeline — the transcript stage runs first" not in src


def test_auto_clip_still_fires_the_full_pipeline():
    """D-CF-2-6: Auto-clip is untouched — the /run|/rerun mirrors stay."""
    src = _page()
    assert '"rerun" : "run"' in src


def test_dist_fresh_and_ban_clean():
    """Shipped-UI law: the built dist is fresh AND passes the ban guard
    (the ONE webdist.py implementation — SP-4 law, thin call)."""
    from tests.webdist import UI_DIST, assert_dist_ban_clean

    assert UI_DIST.is_dir(), "web ui dist missing — run the build"
    dist_mtime = max(p.stat().st_mtime for p in UI_DIST.rglob("*") if p.is_file())
    newest_src = max(p.stat().st_mtime for p in UI_SRC.rglob("*") if p.is_file())
    assert dist_mtime >= newest_src, "dist is stale — rebuild the UI"
    assert_dist_ban_clean()


def test_bundle_carries_the_transcribe_endpoint():
    bundle_dir = REPO / "src" / "clipper" / "web" / "ui" / "dist" / "assets"
    texts = [
        p.read_text(encoding="utf-8", errors="replace")
        for p in bundle_dir.glob("*.js")
    ]
    assert any("/transcribe" in t for t in texts), (
        "the built bundle must carry the new transcript mirror call"
    )
