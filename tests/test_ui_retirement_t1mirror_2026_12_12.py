"""T1mirror — JSON mirrors for the classic POSTs the SPA still called
(card ui-retirement-2026-12-12 §Lanes T1mirror; T0 §C gaps G3/G4/G5 +
G6 caller switch + G7 download anchors).

G1/G2 (intake) already shipped as opus-intake O0. This lane mirrors:

- G3  ``POST /api/ui/jobs/{id}/run`` + ``/rerun`` — shared half
      ``runs.submit_run`` (the classic route is now a thin wrapper);
- G4  ``POST /api/ui/jobs/{id}/stop`` — shared half ``runs.stop_run``
      (ONE copy of the honest busy/idle message texts);
- G5  ``POST /api/ui/tasks/{id}/cancel`` — shared half
      ``queue.cancel_queued`` (same (status, message) pair both surfaces
      map);
- G6  the jobs-list DELETE caller switches to the EXISTING
      ``/api/ui/jobs/{id}/delete`` mirror;
- G7  download anchors in the SPA (rendered clips + source) over the
      already-shipped D1 ``/media/...?download=1`` route.

Contract discipline: same status codes, SAME message texts as the classic
flash routes (parity pins below), JSON ``{"error": text}`` on failure via
the path-aware dispatcher (RunUnknownJob/RunBusy join it).

CPU-only: TestClient + a fake RunQueue recorder; no pipeline, no GPU.
"""

# ruff: noqa: F811
from __future__ import annotations

from pathlib import Path

import pytest

from clipper.config import Config
from clipper.db import Database

REPO = Path(__file__).resolve().parent.parent
import sys  # noqa: E402

sys.path.insert(0, str(REPO / "scripts"))
import check_ui_bans  # noqa: E402

UI_SRC = REPO / "src" / "clipper" / "web" / "ui" / "src"

# The ONE message copies (runs.py / queue.py constants) — pinned here so a
# reword on one surface alone fails.
RUN_MSG = "Run queued — the pipeline starts when the worker is free."
RERUN_MSG = "Re-run queued — it resumes from the last completed stage."
STOP_BUSY_MSG = (
    "Stop requested — the current stage is finishing, then the "
    "pipeline stops. RE-RUN resumes where it left off."
)
STOP_IDLE_MSG = (
    "No pipeline run is in flight — nothing to stop. (A CLI "
    "`clipper run` is stopped with Ctrl-C in its own terminal.)"
)
CANCELLED_MSG = "task cancelled"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)


class FakeRunQueue:
    """Records enqueue/request_stop — the real RunQueue would start the
    actual pipeline (default_run_fn), which no test here may do."""

    def __init__(self):
        self.enqueued: list[tuple[str, bool]] = []
        self.stop_calls = 0
        self.stopped = False
        self.busy = False

    def enqueue(self, job_id: str, retry: bool = False) -> None:
        from clipper.runsvc import RunBusy

        if self.busy:
            raise RunBusy(
                "a pipeline run is already in progress — one job "
                "at a time"
            )
        self.enqueued.append((job_id, retry))

    def request_stop(self) -> bool:
        self.stop_calls += 1
        return self.stopped


@pytest.fixture
def web(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from clipper.web.app import create_app

    cfg = Config()
    cfg.paths.data_dir = str(tmp_path)
    cfg.sources.dir = str(tmp_path / "sources")
    app = create_app(cfg)
    app.state.task_queue.stop()  # drain deterministically via run_pending
    fake = FakeRunQueue()
    app.state.run_queue.stop()
    app.state.run_queue = fake  # type: ignore[assignment]
    db = Database(cfg)
    assert db.create_job("j-run", "/tmp/never-source.mp4", "client", "saas")
    return {
        "client": TestClient(app),
        "app": app,
        "cfg": cfg,
        "queue": fake,
        "db": db,
    }


# ------------------------------------------------- G3: run / rerun mirrors


def test_run_mirror_enqueues(web):
    r = web["client"].post("/api/ui/jobs/j-run/run")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["message"] == RUN_MSG
    assert body["redirect"] == "/jobs/j-run"
    assert web["queue"].enqueued == [("j-run", False)]


def test_rerun_mirror_uses_retry_semantics(web):
    r = web["client"].post("/api/ui/jobs/j-run/rerun")
    assert r.status_code == 200
    assert r.json()["message"] == RERUN_MSG
    assert web["queue"].enqueued == [("j-run", True)]


def test_run_mirror_unknown_job_is_404_json(web):
    r = web["client"].post("/api/ui/jobs/nope-999/run")
    assert r.status_code == 404
    assert r.json() == {"error": "unknown job 'nope-999'"}


def test_run_mirror_busy_is_409_json(web):
    web["queue"].busy = True
    r = web["client"].post("/api/ui/jobs/j-run/run")
    assert r.status_code == 409
    assert r.json() == {
        "error": (
            "a pipeline run is already in progress — one job "
            "at a time"
        )
    }


def test_run_mirror_classic_flash_contract_unchanged(web):
    """The classic route keeps its M12 contract through the shared half
    (200 + HX-Redirect; 404/409 flash fragments)."""
    r = web["client"].post("/jobs/j-run/run")
    assert r.status_code == 200
    assert r.headers["HX-Redirect"] == "/jobs/j-run"
    r2 = web["client"].post("/jobs/nope-999/run")
    assert r2.status_code == 404
    assert r2.headers.get("HX-Retarget") == "#flash"
    assert "unknown job" in r2.text


# ------------------------------------------------- G4: stop mirror


def test_stop_mirror_idle_is_honest_and_matches_classic(web):
    r = web["client"].post("/api/ui/jobs/j-run/stop")
    assert r.status_code == 200
    assert r.json()["message"] == STOP_IDLE_MSG
    assert web["queue"].stop_calls == 1
    # the classic flash carries the SAME sentence (one copy — the constant)
    r2 = web["client"].post("/jobs/j-run/stop")
    assert r2.status_code == 200
    assert "flash-err" in r2.text and "nothing to stop" in r2.text


def test_stop_mirror_busy_message(web):
    web["queue"].stopped = True
    r = web["client"].post("/api/ui/jobs/j-run/stop")
    assert r.status_code == 200
    assert r.json()["message"] == STOP_BUSY_MSG


def test_stop_mirror_unknown_job_404(web):
    r = web["client"].post("/api/ui/jobs/nope-999/stop")
    assert r.status_code == 404
    assert r.json() == {"error": "unknown job 'nope-999'"}


# ------------------------------------------------- G5: task cancel mirror


def test_cancel_mirror_queued_200(web):
    tid = web["db"].create_task("download", {"url": "https://x/v"})
    r = web["client"].post(f"/api/ui/tasks/{tid}/cancel")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["message"] == CANCELLED_MSG
    assert web["db"].get_task(tid)["status"] == "cancelled"


def test_cancel_mirror_running_is_409_with_classic_text(web):
    tid = web["db"].create_task("download", {"url": "https://x/v"})
    web["db"].claim_next_task()  # -> running; never cancelled by click
    r = web["client"].post(f"/api/ui/tasks/{tid}/cancel")
    assert r.status_code == 409
    assert r.json() == {
        "error": "task is running — only queued tasks can be cancelled"
    }


def test_cancel_mirror_unknown_is_404(web):
    r = web["client"].post("/api/ui/tasks/tnosuch/cancel")
    assert r.status_code == 404
    assert r.json() == {"error": "unknown task 'tnosuch'"}


def test_cancel_mirror_classic_contract_unchanged(web):
    """The classic cancel route keeps its Q6 contract through the shared
    half (200 + flash-ok; 409 running; 404 unknown)."""
    tid = web["db"].create_task("download", {"url": "https://x/v"})
    r = web["client"].post(f"/tasks/{tid}/cancel")
    assert r.status_code == 200
    assert r.headers.get("HX-Retarget") == "#flash"
    assert "flash-ok" in r.text and "cancelled" in r.text
    assert web["client"].post("/tasks/tnosuch/cancel").status_code == 404


def test_task_cancel_mirror_is_id_gated(web):
    """The hardening id-gate covers the new family (bad id → 404 denied,
    never a route probe)."""
    r = web["client"].post("/api/ui/tasks/bad!id/cancel")
    assert r.status_code == 404
    assert r.headers.get("X-Clipper-Gate") == "denied"


# ------------------------------------------------- G6/G3-G5: SPA caller switch


def _spa_sources() -> dict[str, str]:
    out: dict[str, str] = {}
    for sub in ("pages", "components"):
        for p in sorted((UI_SRC / sub).glob("*.tsx")):
            out[p.name] = p.read_text(encoding="utf-8")
    return out


def test_spa_no_classic_post_callers_remain():
    """Drift fence (the O1 pattern): after T1mirror the SPA must not call
    ANY classic POST route — every mutation goes through /api/ui mirrors."""
    offenders = [
        name
        for name, src in _spa_sources().items()
        if "postForm(" in src
    ]
    assert offenders == [], f"SPA still calls classic POSTs: {offenders}"


def test_spa_classic_literals_gone():
    """No fetch target may START with a classic route (the /api/ui
    mirrors contain the same tails — anchor on the string START)."""
    import re

    srcs = "\n".join(_spa_sources().values())
    for pattern in (
        r"[`\"]/tasks/",  # classic cancel
        r"[`\"]/jobs/\$\{[^}]*\}/(run|rerun|stop|delete)",  # classic run lanes
    ):
        assert not re.search(pattern, srcs), f"classic literal still present: {pattern}"


def test_spa_download_anchors_shipped():
    """G7: the D2 download affordances exist in the SPA again — rendered
    clips (gallery + editor) and the source (studio), always over the
    D1 ?download=1 route with the download attribute (server-derived
    filename; the D1 route pins live in test_downloads_d1)."""
    pages = _spa_sources()
    for name in ("JobDetailPage.tsx", "ClipEditorPage.tsx", "StudioPage.tsx"):
        assert "download=1" in pages[name], f"{name} lost its download anchor"
        assert "download" in pages[name]


def test_spa_classic_escape_hatch_links_gone():
    """T1a remnants: page-level 'classic page' anchors point at routes
    T1a DELETED — the sweep that removed the job-detail one must cover
    these too (dead targets in a shipped SPA are broken UI). Pinned by
    the anchor shape, not prose (historical notes may mention the words)."""
    import re

    for name, src in _spa_sources().items():
        assert not re.search(r"classic page\s*</a>", src), (
            f"{name} still renders a dead 'classic page' anchor"
        )
        assert not re.search(
            r"href=\{?[\"`]/(posts|gpu|users|clips|jobs)/", src
        ), f"{name} still hrefs a classic GET route"


# ------------------------------------------------- shared-half provenance


def test_shared_halves_are_one_copy():
    """The classic routes delegate to the shared halves (no forked logic):
    runs.submit_run / runs.stop_run / queue.cancel_queued exist and the
    classic route bodies are thin."""
    from clipper.web import queue as queue_lane
    from clipper.web import runs as runs_lane

    assert callable(runs_lane.submit_run)
    assert callable(runs_lane.stop_run)
    assert callable(queue_lane.cancel_queued)
    assert runs_lane.RUN_QUEUED_MSG == RUN_MSG
    assert runs_lane.RERUN_QUEUED_MSG == RERUN_MSG
    assert runs_lane.STOP_REQUESTED_MSG == STOP_BUSY_MSG
    assert runs_lane.STOP_IDLE_MSG == STOP_IDLE_MSG
    assert queue_lane.CANCELLED_MSG == CANCELLED_MSG


def test_ban_guard_still_clean():
    """The lane touches the SPA — the built CSS must stay ban-clean."""
    dist = REPO / "src" / "clipper" / "web" / "ui" / "dist"
    assert check_ui_bans.check_dist(dist) == []
