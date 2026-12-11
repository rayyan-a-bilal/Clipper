"""ui-react card R1 pins (docs/spec/cards/ui-react-2026-12-10.md).

CPU-only, TestClient — no browser, no Node, no GPU. Pins:
  1. GET /api/ui/tasks — the JSON twin of GET /partials/tasks the SPA
     Activity dock polls (card R1: "task status via ... a JSON twin;
     2.5 s cadence"). Same ordering discipline as the tray (active first,
     recent last) and the same fields the tray renders — MINUS `payload`
     (internal plumbing; the tray never shows it either).
  2. Zero is valid: an idle queue answers 200 + empty list, not an error.
  3. Auth posture inherited: unauthenticated /api/ui/tasks → 401.
  4. The COMMITTED dist/ bundle is R1-fresh (contains the jobs-page copy)
     — the card's "pin dist freshness" decision, done the cheap way:
     visible strings survive minification.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from clipper.config import Config, PathsConfig
from clipper.db import Database
from clipper.web import create_app

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_WEB_AUTH", raising=False)


def _cfg(tmp_path, auth: bool = False) -> Config:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    cfg = Config(paths=PathsConfig(data_dir=str(data_dir)))
    cfg.web.auth = auth
    return cfg


def _client(cfg: Config) -> TestClient:
    return TestClient(create_app(cfg))


def test_api_ui_tasks_envelope_and_rows(tmp_path):
    cfg = _cfg(tmp_path)
    client = _client(cfg)
    # Seed AFTER create_app: startup reconciles stranded 'running' tasks
    # to failed ("server restarted mid-task") — by design, Q6 durability.
    db = Database(cfg)
    # Build the failed row FIRST (claim_next_task takes the oldest queued):
    # rerender → running → failed, then leave `active` queued with progress.
    done = db.create_task(
        "rerender", {"relayout": False}, label="re-render clip01",
        clip_id="c1",
    )
    db.claim_next_task()
    db.finish_task(done, status="failed", error="ffmpeg exploded")
    active = db.create_task(
        "download", {"url": "https://example/x"}, label="fetch video",
        job_id="j1" * 16,
    )
    db.update_task_progress(active, "42%")

    r = client.get("/api/ui/tasks")
    assert r.status_code == 200
    body = r.json()
    assert body["schema_version"] == 1
    assert body["has_active"] is True
    rows = body["tasks"]
    # Tray ordering discipline: active tasks first, recent history last.
    assert rows[0]["id"] == active
    assert rows[0]["status"] == "queued"
    assert rows[0]["progress"] == "42%"
    assert rows[0]["label"] == "fetch video"
    assert rows[0]["job_id"] == "j1" * 16
    assert rows[-1]["id"] == done
    assert rows[-1]["status"] == "failed"
    assert rows[-1]["error"] == "ffmpeg exploded"
    # `payload` is internal plumbing — never shipped to the SPA.
    assert "payload" not in rows[0]
    for key in ("id", "kind", "status", "label", "job_id", "clip_id",
                "error", "progress", "created_at"):
        assert key in rows[0]


def test_api_ui_tasks_idle_is_valid_zero(tmp_path):
    # Zero is valid: an empty tasks table is a 200 with an empty list.
    cfg = _cfg(tmp_path)
    r = _client(cfg).get("/api/ui/tasks")
    assert r.status_code == 200
    assert r.json() == {"schema_version": 1, "tasks": [], "has_active": False}


def test_api_ui_tasks_unauthenticated_is_401(tmp_path):
    # Auth is INHERITED from AuthMiddleware — the SPA lane adds no auth.
    cfg = _cfg(tmp_path, auth=True)
    from clipper import auth as auth_mod

    conn = Database(cfg).get_connection()
    try:
        auth_mod.create_user(conn, "alice", "pw12345678")
        conn.commit()
    finally:
        conn.close()
    r = _client(cfg).get("/api/ui/tasks")
    assert r.status_code == 401


def test_committed_bundle_is_r1_fresh():
    # Card R0 deferred the dist-freshness decision ("entry hash OR dist
    # presence"); R1 pins it the cheap way — the jobs-page group copy is
    # a string literal and survives minification. A stale dist/ fails.
    assets = sorted(
        (REPO / "src/clipper/web/ui/dist/assets").glob("*.js")
    )
    assert assets, "dist/ bundle missing — run npm run build (card R0/R1)"
    blob = "".join(p.read_text() for p in assets)
    for marker in ("Needs you", "In flight", "New job from URL"):
        assert marker in blob, f"dist/ looks stale — {marker!r} not found"
