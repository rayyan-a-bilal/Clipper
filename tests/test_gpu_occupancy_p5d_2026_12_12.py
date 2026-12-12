"""Loop lane C2 — multigpu card P5d: GPU-page pipeline occupancy.

Card: docs/spec/cards/multigpu-2026-12-10.md §P5d + decisions
D-P5d-1…3 (dated 2026-12-12, recorded BEFORE code).

Pins:
  1. ``occupancy.coarse_for_fine`` — the fine→coarse map IS
     ``worker_plan.ALL_STAGE_SPECS`` (one vocabulary, no parallel table).
  2. ``occupancy.stage_attribution`` — derived constants only:
     GPU0_COMPUTE_STAGES → ([0], serialized); scoring →
     (llm.gpu_index,); render → the gpu_indices POOL; everything else
     → ([], CPU — honest empty, never null).
  3. ``GET /api/gpu`` carries the additive ``occupancy`` field
     (D-P5d-1: zero NEW endpoint families) — idle = ``jobs: []``
     (zero-is-valid), never an error.
  4. A LIVE run (job lock actually held) reports stage + gpus +
     matching progress.json (D-P5d-3); a STALE running row (no lock)
     reports ``live: false`` — flock is the truth.
  5. A progress.json whose stage does NOT match the mapped coarse
     stage stays null (the stepper's stale-file rule).
  6. ``gpu0_lock_held`` reflects the real gpu0.lock flock state.
  7. Single-job mode: a held worker.lock with exactly ONE running row
     marks that job live (run_job takes the global lock when
     max_concurrent_jobs == 1).
  8. Frontend: the #/gpu page renders the occupancy panel
     (data-role="occupancy") + per-GPU annotations; dist is fresh.

CPU-only: FixtureGpuAdapter, temp data dirs, flock probes on temp
files — no GPU, no nvidia-smi, no pipeline.
"""

from __future__ import annotations

import fcntl
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from clipper import occupancy, progress, worker
from clipper.adapters.gpu import FixtureGpuAdapter
from clipper.config import Config, PathsConfig
from clipper.db import Database
from clipper.web import create_app
from clipper.web.routes import pretty_title

REPO = Path(__file__).resolve().parent.parent
GPU_PAGE = REPO / "src/clipper/web/ui/src/pages/GpuPage.tsx"
API_TS = REPO / "src/clipper/web/ui/src/lib/api.ts"
DIST_ASSETS = REPO / "src/clipper/web/ui/dist/assets"

JOB = "p5djob000000000001"

GPU_CSV = (
    "0, GPU-aaa, RTX 2080 SUPER, 18, 9, 6904, 8192, 57.55, 250.00, "
    "125.00, 250.00, 44, 34"
)
APPS_CSV = "GPU-aaa, 4242, /usr/bin/strata, 6852"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_WEB_AUTH", raising=False)


def _cfg(tmp_path) -> Config:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    cfg = Config(paths=PathsConfig(data_dir=str(data_dir)))
    cfg.web.auth = False
    return cfg


def _seed_running_job(
    cfg: Config,
    job_id: str = JOB,
    source_path: str = "/sources/My Talk [abc123XYZ].mp4",
    mode: str = "smart",
) -> None:
    db = Database(cfg)
    conn = db.get_connection()
    try:
        db.create_job(job_id, source_path, "client", "niche")
        conn.execute("UPDATE jobs SET mode = ? WHERE job_id = ?", (mode, job_id))
        conn.execute(
            "UPDATE jobs SET state = 'running' WHERE job_id = ?", (job_id,)
        )
        # The render coarse stage owns the fine row `render`; mark it
        # running exactly like worker.run_job does mid-run.
        worker.db.set_stage_state(conn, job_id, "render", "running")
        conn.commit()
    finally:
        conn.close()
    (cfg.resolved_data_dir / "jobs" / job_id).mkdir(parents=True, exist_ok=True)


def _client_with_fixture(cfg: Config) -> TestClient:
    app = create_app(cfg)
    app.state.gpu_adapter = FixtureGpuAdapter(gpu_csv=GPU_CSV, apps_csv=APPS_CSV)
    return TestClient(app)


def _occupancy(client: TestClient) -> dict:
    body = client.get("/api/gpu").json()
    assert body.get("error") is None
    return body["occupancy"]


# ------------------------------------------------------------ pure pins ---


def test_coarse_for_fine_uses_the_stage_plan():
    # ONE vocabulary: worker_plan.ALL_STAGE_SPECS is the source.
    assert occupancy.coarse_for_fine("sentences") == "transcribe"
    assert occupancy.coarse_for_fine("transcribe") == "transcribe"
    assert occupancy.coarse_for_fine("energy") == "analyze"
    assert occupancy.coarse_for_fine("quick_split") == "quick_split"
    assert occupancy.coarse_for_fine("render") == "render"
    assert occupancy.coarse_for_fine("not_a_stage") is None


def test_stage_attribution_single_vocabulary():
    llm_gpu, render_pool = 1, "0,1,2"
    # GPU0 compute stages: GPU0 + serialized (the gpu0.lock pair).
    assert occupancy.stage_attribution(
        "transcribe", llm_gpu_index=llm_gpu, render_gpu_indices=render_pool
    ) == ([0], True)
    assert occupancy.stage_attribution(
        "layout", llm_gpu_index=llm_gpu, render_gpu_indices=render_pool
    ) == ([0], True)
    # Scoring rides the managed runtime GPU.
    assert occupancy.stage_attribution(
        "scoring", llm_gpu_index=llm_gpu, render_gpu_indices=render_pool
    ) == ([1], False)
    # Render carries the WHOLE spread pool (per-clip rotation — never
    # one invented index).
    assert occupancy.stage_attribution(
        "render", llm_gpu_index=llm_gpu, render_gpu_indices=render_pool
    ) == ([0, 1, 2], False)
    # Everything else is CPU work — honest empty, never null.
    for stage in ("prep", "analyze", "candidates", "selection", "clip_plans"):
        assert occupancy.stage_attribution(
            stage, llm_gpu_index=llm_gpu, render_gpu_indices=render_pool
        ) == ([], False)


# ---------------------------------------------------------- envelope pins ---


def test_gpu_envelope_idle_occupancy_is_zero_valid(tmp_path):
    cfg = _cfg(tmp_path)
    occ = _occupancy(_client_with_fixture(cfg))
    # D-P5d-1: the EXACT contract key set + zero-is-valid idle.
    assert set(occ) == {"jobs", "gpu0_lock_held"}
    assert occ == {"jobs": [], "gpu0_lock_held": False}


def test_live_run_reports_stage_gpus_progress_and_title(tmp_path):
    cfg = _cfg(tmp_path)
    client = _client_with_fixture(cfg)  # create_app FIRST — its startup
    # reconcile legitimately fails stranded running rows (D-P5d-3 context)
    _seed_running_job(cfg)
    job_dir = cfg.resolved_data_dir / "jobs" / JOB
    progress.write_progress(job_dir, "render", 2, 5, "clip02")
    with worker.job_lock(cfg, JOB):  # the flock IS the liveness truth
        occ = _occupancy(client)
    (entries,) = occ["jobs"]
    assert entries["job_id"] == JOB
    assert entries["title"] == pretty_title("/sources/My Talk [abc123XYZ].mp4")
    assert entries["title"] == "My Talk"
    assert entries["mode"] == "smart"
    assert entries["stage"] == "render"
    assert entries["gpus"] == [0, 1, 2]  # the render spread pool
    assert entries["serialized"] is False
    assert entries["progress"] == {
        "stage": "render", "done": 2, "total": 5, "label": "clip02",
    }
    assert entries["live"] is True
    assert occ["gpu0_lock_held"] is False


def test_gpu0_compute_stage_attributes_to_gpu0_serialized(tmp_path):
    cfg = _cfg(tmp_path)
    client = _client_with_fixture(cfg)
    _seed_running_job(cfg)
    conn = Database(cfg).get_connection()
    try:
        conn.execute("DELETE FROM stages WHERE job_id = ?", (JOB,))
        worker.db.set_stage_state(conn, JOB, "transcribe", "running")
        conn.commit()
    finally:
        conn.close()
    with worker.job_lock(cfg, JOB):
        (entries,) = _occupancy(client)["jobs"]
    assert entries["stage"] == "transcribe"
    assert entries["gpus"] == [0]
    assert entries["serialized"] is True


def test_stale_running_row_without_lock_is_not_live(tmp_path):
    cfg = _cfg(tmp_path)
    client = _client_with_fixture(cfg)
    _seed_running_job(cfg)
    # No lock held anywhere — the row is stranded, and the panel must
    # say so instead of claiming a run.
    (entries,) = _occupancy(client)["jobs"]
    assert entries["live"] is False


def test_worker_lock_single_mode_marks_the_one_running_job_live(tmp_path):
    cfg = _cfg(tmp_path)
    client = _client_with_fixture(cfg)
    _seed_running_job(cfg)
    # Single-job contract: run_job takes the GLOBAL worker.lock when
    # max_concurrent_jobs == 1 — a held worker.lock + exactly one
    # running row attributes liveness to that row.
    with worker.worker_lock(cfg):
        (entries,) = _occupancy(client)["jobs"]
    assert entries["live"] is True


def test_progress_from_a_different_stage_stays_null(tmp_path):
    cfg = _cfg(tmp_path)
    client = _client_with_fixture(cfg)
    _seed_running_job(cfg)  # coarse `render` is the in-flight stage
    job_dir = cfg.resolved_data_dir / "jobs" / JOB
    # A stale file from an earlier stage must never leak in (the
    # stepper's own matching rule, D-P5d-3).
    progress.write_progress(job_dir, "scoring", 3, 10, "llm batch")
    with worker.job_lock(cfg, JOB):
        (entries,) = _occupancy(client)["jobs"]
    assert entries["progress"] is None


def test_gpu0_lock_held_reflects_the_real_flock(tmp_path):
    cfg = _cfg(tmp_path)
    client = _client_with_fixture(cfg)
    path = worker.gpu0_lock_path(cfg)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = path.open("a+", encoding="utf-8")
    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        assert _occupancy(client)["gpu0_lock_held"] is True
    finally:
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
        handle.close()
    assert _occupancy(client)["gpu0_lock_held"] is False


# ---------------------------------------------------------- frontend pins ---


def test_gpu_page_renders_occupancy_panel():
    src = GPU_PAGE.read_text()
    assert "occupancy" in src, "gpu page must consume the additive field"
    assert 'data-role="occupancy"' in src
    # D-P5d-3: a stale row must be labelled honestly.
    assert "stale" in src.lower()


def test_dist_bundle_is_p5d_fresh():
    js = "".join(p.read_text() for p in DIST_ASSETS.glob("*.js"))
    # data-role attributes survive minification (R1 dist-freshness
    # discipline) — only the P5d build carries them.
    assert 'data-role":"occupancy' in js or 'data-role":"gpu-clipper' in js


def test_api_types_carry_occupancy():
    src = API_TS.read_text()
    assert "UiOccupancy" in src
    assert "occupancy?" in src
