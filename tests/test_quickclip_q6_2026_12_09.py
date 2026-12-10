"""Q6 — durable background-task queue (docs/spec/cards/quickclip-
2026-12-09.md).

USER ASK: "i wanted the dashboard to be robust if we are trying to do
multiple things as once such as delete a clip or render something or
start downloading a yt video and rerendering something else, everything
should be able to run either need a queue system or something else."

Pinned here:
1. migration v8 — the `tasks` table (+ the progress column);
2. the DB helpers — create / atomic claim / finish / cancel / dedupe /
   list / progress / startup reconcile;
3. the supervisor — fake-runner execution, failure capture, one-at-a-
   time, dedupe, unknown-kind;
4. the download runner's live progress — yt-dlp hook → whole percents →
   the tasks row → the polled tray signature;
5. the route rewires — POST /jobs/new and POST /clips/{id}/rerender
   ENQUEUE (never run in-request), the cancel route's contract, the
   Activity tray partial, and the hardening gate over /tasks/ ids.

CPU-only: no network, no ffmpeg — the runners under test here are
injected fakes or the M11 fixture adapters.
"""

# ruff: noqa: F811
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

import pytest
from test_m9f_web import CLIP01, JOB_A, client, env  # noqa: F401

from clipper.adapters import download as dl
from clipper.config import Config
from clipper.db import Database
from clipper.web import queue as q
from clipper.worker import worker_lock


def _cfg(tmp_path: Path) -> Config:
    cfg = Config()
    cfg.paths.data_dir = str(tmp_path)
    cfg.sources.dir = str(tmp_path / "sources")
    return cfg


# ---------------------------------------------------------------------------
# 1. migration v8 — the tasks table
# ---------------------------------------------------------------------------


def test_migration_v8_creates_tasks_table(tmp_path):
    cfg = _cfg(tmp_path)
    db = Database(cfg)
    assert db.get_schema_version() >= 8  # head moves with migrations; v8 is the floor
    conn = db.get_connection()
    cols = {
        r["name"] for r in conn.execute("PRAGMA table_info(tasks)").fetchall()
    }
    conn.close()
    assert {
        "id", "kind", "status", "payload", "label", "job_id", "clip_id",
        "error", "progress", "created_at", "started_at", "finished_at",
    } <= cols


# ---------------------------------------------------------------------------
# 2. DB helpers
# ---------------------------------------------------------------------------


def test_create_claim_finish_roundtrip(tmp_path):
    db = Database(_cfg(tmp_path))
    tid = db.create_task("rerender", {"relayout": True}, label="x", clip_id="c1")
    assert tid.startswith("t") and len(tid) == 17
    task = db.claim_next_task()
    assert task is not None and task["id"] == tid
    assert task["status"] == "running" and task["started_at"]
    assert db.claim_next_task() is None  # nothing else queued
    db.finish_task(tid, "done")
    row = db.get_task(tid)
    assert row["status"] == "done" and row["finished_at"] and row["error"] is None


def test_claim_is_fifo_and_finish_records_error(tmp_path):
    db = Database(_cfg(tmp_path))
    a = db.create_task("download", {"url": "u1"})
    time.sleep(0.01)
    b = db.create_task("download", {"url": "u2"})
    assert db.claim_next_task()["id"] == a
    db.finish_task(a, "failed", error="HTTP 403")
    assert db.claim_next_task()["id"] == b
    db.finish_task(b, "failed", error="boom")
    assert db.claim_next_task() is None


def test_cancel_only_while_queued(tmp_path):
    db = Database(_cfg(tmp_path))
    tid = db.create_task("download", {"url": "u"})
    assert db.cancel_task(tid) is True
    assert db.get_task(tid)["status"] == "cancelled"
    assert db.cancel_task(tid) is False  # already finished — no re-cancel
    other = db.create_task("download", {"url": "u2"})
    db.claim_next_task()
    assert db.cancel_task(other) is False  # RUNNING is never cancelled
    assert db.get_task(other)["status"] == "running"
    assert db.cancel_task("tnosuchtask") is False


def test_dedupe_per_clip(tmp_path):
    db = Database(_cfg(tmp_path))
    assert db.has_queued_task("rerender", clip_id="c1") is False
    db.create_task("rerender", {}, clip_id="c1")
    assert db.has_queued_task("rerender", clip_id="c1") is True
    assert db.has_queued_task("rerender", clip_id="c2") is False
    # a RUNNING task no longer blocks a new enqueue
    db2 = Database(_cfg(tmp_path))
    db2.claim_next_task()
    assert db2.has_queued_task("rerender", clip_id="c1") is False


def test_update_task_progress_and_list(tmp_path):
    db = Database(_cfg(tmp_path))
    tid = db.create_task("download", {"url": "u"}, label="dl")
    db.update_task_progress(tid, "42%")
    assert db.get_task(tid)["progress"] == "42%"
    active = db.list_tasks(statuses=("queued", "running"))
    assert [t["id"] for t in active] == [tid]
    db.finish_task(tid, "done")
    assert db.list_tasks(statuses=("queued", "running")) == []
    recent = db.list_tasks(statuses=("done",), limit=5)
    assert [t["id"] for t in recent] == [tid]


def test_reconcile_marks_running_failed_keeps_queued(tmp_path):
    db = Database(_cfg(tmp_path))
    running = db.create_task("rerender", {}, clip_id="c1")
    queued = db.create_task("download", {"url": "u"})
    db.claim_next_task()  # running
    assert db.reconcile_orphaned_tasks() == 1
    assert db.get_task(running)["status"] == "failed"
    assert "restarted" in db.get_task(running)["error"]
    assert db.get_task(queued)["status"] == "queued"  # survives restart


# ---------------------------------------------------------------------------
# 3. the supervisor
# ---------------------------------------------------------------------------


def test_queue_runs_injected_runner_and_records_done(tmp_path):
    cfg = _cfg(tmp_path)
    seen = []

    def runner(task, cfg_, conn):
        seen.append(json.loads(task["payload"]))

    tq = q.TaskQueue(cfg, runners={"download": runner})
    try:
        tq.submit("download", {"url": "https://x/v"}, label="dl")
        # poll the TASK STATUS, not the runner call — finish_task lands
        # just after the runner returns (that gap made this test flaky).
        deadline = time.time() + 5
        tasks = []
        while time.time() < deadline:
            tasks = Database(cfg).list_tasks()
            if tasks and tasks[0]["status"] in ("done", "failed"):
                break
            time.sleep(0.05)
        assert seen == [{"url": "https://x/v"}]
        assert tasks[0]["status"] == "done"
    finally:
        tq.stop()


def test_queue_runner_failure_is_recorded_not_raised(tmp_path):
    cfg = _cfg(tmp_path)

    def runner(task, cfg_, conn):
        raise RuntimeError("HTTP 403")

    tq = q.TaskQueue(cfg, runners={"download": runner}, autostart=False)
    try:
        tq.submit("download", {"url": "u"})
        assert tq.run_pending() is True
        task = Database(cfg).list_tasks()[0]
        assert task["status"] == "failed"
        assert "HTTP 403" in task["error"]
    finally:
        tq.stop()


def test_queue_unknown_kind_fails_with_concrete_error(tmp_path):
    cfg = _cfg(tmp_path)
    tq = q.TaskQueue(cfg, runners={}, autostart=False)
    try:
        tq.submit("teleport", {})
        tq.run_pending()
        task = Database(cfg).list_tasks()[0]
        assert task["status"] == "failed"
        assert "unknown task kind" in task["error"]
    finally:
        tq.stop()


def test_queue_dedupe_raises_task_already_queued(tmp_path):
    cfg = _cfg(tmp_path)
    tq = q.TaskQueue(cfg, runners={"rerender": lambda *a: None})
    try:
        tq.submit("rerender", {}, clip_id="c1")
        with pytest.raises(q.TaskAlreadyQueued):
            tq.submit("rerender", {}, clip_id="c1")
        # a DIFFERENT clip is fine — the queue serializes them
        tq.submit("rerender", {}, clip_id="c2")
        assert len(Database(cfg).list_tasks()) == 2
    finally:
        tq.stop()


def test_queue_is_one_at_a_time(tmp_path):
    """GPU-safety invariant: the supervisor never runs two tasks at once."""
    cfg = _cfg(tmp_path)
    lock = threading.Lock()
    state = {"active": 0, "max": 0}

    def runner(task, cfg_, conn):
        with lock:
            state["active"] += 1
            state["max"] = max(state["max"], state["active"])
        time.sleep(0.05)
        with lock:
            state["active"] -= 1

    tq = q.TaskQueue(cfg, runners={"download": runner})
    try:
        for i in range(4):
            tq.submit("download", {"url": f"u{i}"})
        deadline = time.time() + 10
        while time.time() < deadline:
            if not any(
                t["status"] in ("queued", "running")
                for t in Database(cfg).list_tasks()
            ):
                break
            time.sleep(0.05)
        tasks = Database(cfg).list_tasks()
        assert len(tasks) == 4
        assert all(t["status"] == "done" for t in tasks)
        assert state["max"] == 1
    finally:
        tq.stop()


# ---------------------------------------------------------------------------
# 4. download runner progress (yt-dlp hook → tasks row → tray)
# ---------------------------------------------------------------------------


def test_yt_dlp_progress_hook_reports_whole_percents(tmp_path):
    seen = []

    class _FakeYDL:
        last_opts: dict = {}

        def __init__(self, opts):
            _FakeYDL.last_opts = opts

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def extract_info(self, url, download=True):
            hooks = _FakeYDL.last_opts.get("progress_hooks", [])
            for got, total in ((250, 1000), (250, 1000), (500, 1000),
                               (999, 1000), (1000, 1000)):
                for hook in hooks:
                    hook({"status": "downloading", "downloaded_bytes": got,
                          "total_bytes": total})
            out = Path(self.prepare_filename({"title": "T", "id": "i"}))
            out.write_bytes(b"x")
            return {"title": "T", "id": "i"}

        def prepare_filename(self, info):
            tmpl = _FakeYDL.last_opts["outtmpl"]["default"]
            return tmpl % {"title": "T", "id": "i", "ext": "mp4", **info}

    d = dl.YtDlpDownloader(youtube_dl_cls=_FakeYDL)
    d.download("https://x/v", tmp_path, progress=seen.append)
    # whole percents only, no repeats: 25 (999/1000 floors), 50, 99, 100
    assert seen == [25, 50, 99, 100]


def test_yt_dlp_progress_callback_error_never_sinks_download(tmp_path):
    class _FakeYDL:
        last_opts: dict = {}

        def __init__(self, opts):
            _FakeYDL.last_opts = opts

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def extract_info(self, url, download=True):
            for hook in _FakeYDL.last_opts.get("progress_hooks", []):
                hook({"status": "downloading", "downloaded_bytes": 1,
                      "total_bytes": 2})
            out = Path(self.prepare_filename({}))
            out.write_bytes(b"x")
            return {"title": "T", "id": "i"}

        def prepare_filename(self, info):
            tmpl = _FakeYDL.last_opts["outtmpl"]["default"]
            return tmpl % {"title": "T", "id": "i", "ext": "mp4", **info}

    def boom(pct):
        raise RuntimeError("tray is down")

    d = dl.YtDlpDownloader(youtube_dl_cls=_FakeYDL)
    res = d.download("https://x/v", tmp_path, progress=boom)
    assert res.path.endswith(".mp4")  # the download survived the bad callback


def test_download_runner_writes_progress_to_task_row(tmp_path, monkeypatch):
    """The REAL queue runner + the M11 fixture downloader: the progress
    callback lands in tasks.progress and the task completes."""
    from clipper import adapters
    from clipper.adapters.media import FixtureMediaAdapter

    cfg = _cfg(tmp_path)
    monkeypatch.setattr(dl, "get_downloader", lambda c: dl.FixtureDownloader())
    monkeypatch.setattr(
        adapters.media, "get_adapter", lambda *a, **kw: FixtureMediaAdapter()
    )
    db = Database(cfg)
    tq = q.TaskQueue(cfg, db=db, autostart=False)  # real download path
    try:
        tq.submit("download", {"url": "https://x/v"})
        assert tq.run_pending() is True
        task = db.list_tasks()[0]
        assert task["status"] == "done"
        # FixtureDownloader reports 50 then 100 — the row keeps the last.
        assert task["progress"] == "100%"
    finally:
        tq.stop()


# ---------------------------------------------------------------------------
# 5. route rewires + tray + hardening
# ---------------------------------------------------------------------------


def test_rerender_route_enqueues_and_dedupes(client, env):  # noqa: F811
    app = env["app"]
    app.state.task_queue.stop()  # deterministic: no supervisor race
    r = client.post(f"/clips/{CLIP01}/rerender", data={"relayout": "true"})
    assert r.status_code == 200
    assert r.headers["HX-Redirect"] == f"/clips/{CLIP01}"
    assert "queued" in r.text
    db = Database(env["cfg"])
    tasks = db.list_tasks()
    assert len(tasks) == 1
    t = tasks[0]
    assert t["kind"] == "rerender" and t["status"] == "queued"
    assert t["clip_id"] == CLIP01 and t["job_id"] == JOB_A
    assert json.loads(t["payload"]) == {"relayout": True, "cpu_render": False}
    # dedupe: a second enqueue of the SAME clip is a 409 …
    r2 = client.post(f"/clips/{CLIP01}/rerender", data={})
    assert r2.status_code == 409
    assert r2.headers.get("HX-Retarget") == "#flash"
    assert "already queued" in r2.text
    # … a different clip queues fine
    from test_m9f_web import CLIP02

    r3 = client.post(f"/clips/{CLIP02}/rerender", data={})
    assert r3.status_code == 200
    assert len(Database(env["cfg"]).list_tasks()) == 2


def test_rerender_route_unknown_clip_is_404(client):  # noqa: F811
    r = client.post("/clips/nope-999/rerender", data={})
    assert r.status_code == 404


def test_cancel_route_contract(client, env):  # noqa: F811
    app = env["app"]
    app.state.task_queue.stop()
    db = Database(env["cfg"])
    tid = db.create_task("download", {"url": "https://x/v"})
    r = client.post(f"/tasks/{tid}/cancel")
    assert r.status_code == 200
    assert r.headers.get("HX-Retarget") == "#flash"
    assert "flash-ok" in r.text and "cancelled" in r.text
    assert db.get_task(tid)["status"] == "cancelled"
    # a RUNNING task answers 409 — never kill mid-flight by click
    running = db.create_task("download", {"url": "u2"})
    db.claim_next_task()
    r2 = client.post(f"/tasks/{running}/cancel")
    assert r2.status_code == 409
    assert "running" in r2.text
    # unknown id → 404
    assert client.post("/tasks/tnosuch/cancel").status_code == 404


def test_tasks_partial_renders_tray_with_sig(client, env):  # noqa: F811
    env["app"].state.task_queue.stop()  # keep the row queued for the assert
    db = Database(env["cfg"])
    tid = db.create_task("download", {"url": "u"}, label="download talk")
    db.update_task_progress(tid, "42%")
    r = client.get("/partials/tasks")
    assert r.status_code == 200
    assert 'id="tasktray"' in r.text
    assert "download talk" in r.text
    assert "queued" in r.text
    assert "42%" in r.text  # progress rides the status
    import html as html_mod

    sig_raw = r.text.split('data-sig="', 1)[1].split('"', 1)[0]
    sig = html_mod.unescape(sig_raw)
    # plain text (no JSON quotes): Jinja escaping would break livepoll's
    # raw-text regex gate — pinned by the Q6 CDP check.
    assert '"' not in sig and "&#" not in sig_raw.replace("&#39;", "")
    assert f"{tid}:queued:42%" in sig


def test_every_page_carries_the_tray(client):  # noqa: F811
    for path in ("/", f"/jobs/{JOB_A}", f"/clips/{CLIP01}"):  # noqa: F821
        r = client.get(path)
        assert r.status_code == 200
        assert 'id="tasktray"' in r.text
        assert 'hx-get="/partials/tasks"' in r.text


def test_idle_queue_tray_is_empty_but_still_polls(client):  # noqa: F811
    r = client.get("/partials/tasks")
    assert r.status_code == 200
    assert 'id="tasktray"' in r.text
    assert "Activity" not in r.text  # empty queue renders no card …
    assert "hx-trigger" in r.text  # … but keeps polling for the first task


def test_jobs_new_still_validates_before_enqueue(client, env):  # noqa: F811
    app = env["app"]
    app.state.task_queue.stop()
    r = client.post("/jobs/new", data={"client": "X"})
    assert r.status_code == 422
    assert Database(env["cfg"]).list_tasks() == []


def test_hardening_gates_task_ids():
    from clipper.web.hardening import id_path_allowed

    assert id_path_allowed("/tasks/tabc123def456789/cancel") is True
    assert id_path_allowed("/tasks/../etc/cancel") is False
    assert id_path_allowed("/tasks/t bad/cancel") is False


def test_runner_waits_for_worker_lock_instead_of_failing(tmp_path, monkeypatch):
    """The Q6 promise: a held worker.lock no longer 409s a rerender —
    the task WAITS. Proven with a lock released from another thread."""
    from clipper import rerender as rerender_mod

    cfg = _cfg(tmp_path)
    calls = []

    def fake_rerender(clip_id, cfg_, conn, relayout=False, cpu_render=False):
        calls.append(clip_id)
        return {"ok": True}

    monkeypatch.setattr(rerender_mod, "rerender_clip", fake_rerender)
    # keep the lock-wait brisk for the test (production: 5 s)
    monkeypatch.setattr(q, "LOCK_WAIT_SECONDS", 0.05)
    db = Database(cfg)
    tq = q.TaskQueue(cfg, db=db, runners={"rerender": q.default_runners()["rerender"]})
    try:
        tq.submit("rerender", {}, clip_id="c1")
        with worker_lock(cfg):
            # the supervisor is inside _wait_for_worker; give it a moment
            time.sleep(0.3)
            assert db.list_tasks()[0]["status"] != "failed"
            assert calls == []
        # lock released → the waiter proceeds
        deadline = time.time() + 10
        while time.time() < deadline and not calls:
            time.sleep(0.1)
        assert calls == ["c1"]
    finally:
        tq.stop()
