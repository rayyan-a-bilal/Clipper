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
    # SUPERSEDED marker (studio-redesign S3, 2026-12-11): the R1
    # "New job from URL" form was REPLACED by the S3 intake pill
    # ("Get clips" / "Auto-edit" — its own pins live in
    # tests/test_studio_s3_2026_12_11.py); the freshness marker follows
    # the surface, same replacement discipline as the m9g contract test.
    for marker in ("Needs you", "In flight", "Get clips"):
        assert marker in blob, f"dist/ looks stale — {marker!r} not found"


# ---------------------------------------------------------------------------
# R1 follow-up (user ask 2026-12-11): rendered-clip thumbnails in the jobs
# list — the old dashboard's thumbnail strip, carried into the SPA envelope.
# Contract: per job, `rendered_count` + up to 5 `thumbs` (rendered clips
# ONLY — render.json present AND its final_path exists — in clip-plan
# order), each {clip_id, url} pointing at the existing /media route.
# ---------------------------------------------------------------------------

JOB_A = "job-r1-thumbs"
JOB_B = "job-r1-none"


def _seed_thumbs_fixture(cfg: Config) -> None:
    """JOB_A: 6 rendered + 1 unrendered clip plan. JOB_B: no plans at all."""
    from clipper.models import ClipPlan, ClipPlansArtifact, Layout, RenderArtifact

    db = Database(cfg)
    assert db.create_job(JOB_A, "/tmp/r1-a.mp4", "client-a", "science")
    assert db.create_job(JOB_B, "/tmp/r1-b.mp4", "client-b", "science")
    conn = db.get_connection()
    conn.execute(
        "UPDATE jobs SET state = 'awaiting_qc' WHERE job_id = ?", (JOB_A,)
    )
    conn.commit()
    conn.close()

    data = Path(cfg.paths.data_dir)
    job_a = data / "jobs" / JOB_A
    job_a.mkdir(parents=True)

    plans = []
    for i in range(1, 8):
        clip_id = f"{JOB_A}-clip{i:02d}"
        plan = ClipPlan(
            clip_id=clip_id, job_id=JOB_A,
            start=float(10 * i), end=float(10 * i + 20),
            layout=Layout.center_crop, crop_path=[],
            weighted_score=0.9, title=f"clip {i}",
            hook_overlay="", description="", hashtags=[],
            style_id="compact", caption_overrides=None,
            layout_overrides=None, forced=False, force_reason=None,
            status="pending_qc",
        )
        plans.append(plan)
        clip_dir = job_a / "clips" / clip_id
        clip_dir.mkdir(parents=True)
        if i <= 6:  # clips 1-6 rendered; clip 7 has no render.json
            final = clip_dir / "final.mp4"
            final.write_bytes(b"VIDEO")
            (clip_dir / "thumbnail.jpg").write_bytes(b"THUMB")
            (clip_dir / "render.json").write_text(
                RenderArtifact(
                    schema_version=1, clip_id=clip_id,
                    mezzanine_path=str(clip_dir / "mezz.mp4"),
                    audio_path=str(clip_dir / "audio.m4a"),
                    captions_path=str(clip_dir / "cap.ass"),
                    final_path=str(final),
                    thumbnail_path=str(clip_dir / "thumbnail.jpg"),
                    width=1080, height=1920, fps=30.0, duration_s=20.0,
                    encoder="h264_nvenc", hwaccel="nvenc",
                    render_seconds=1.0,
                ).model_dump_json(),
                encoding="utf-8",
            )
        conn = Database(cfg).get_connection()
        conn.execute(
            "INSERT INTO clips (clip_id, job_id, status) VALUES (?, ?, ?)",
            (clip_id, JOB_A, "pending_qc"),
        )
        conn.commit()
        conn.close()
    (job_a / "clip_plans.json").write_text(
        ClipPlansArtifact(schema_version=1, plans=plans).model_dump_json(),
        encoding="utf-8",
    )


def test_api_ui_jobs_ships_rendered_thumbs(tmp_path):
    cfg = _cfg(tmp_path)
    client = _client(cfg)
    _seed_thumbs_fixture(cfg)  # seed AFTER client creation (startup reconcile)

    body = client.get("/api/ui/jobs").json()
    jobs = {j["job_id"]: j for j in body["jobs"]}

    a = jobs[JOB_A]
    # rendered clips ONLY, in plan order, capped at 5 (Miller: ≤5 per row).
    assert a["rendered_count"] == 6
    assert len(a["thumbs"]) == 5
    assert [t["clip_id"] for t in a["thumbs"]] == [
        f"{JOB_A}-clip{i:02d}" for i in range(1, 6)
    ]
    assert a["thumbs"][0]["url"] == (
        f"/media/jobs/{JOB_A}/clips/{JOB_A}-clip01/thumbnail.jpg"
    )
    assert set(a["thumbs"][0]) == {"clip_id", "url"}  # nothing extra ships

    # Zero is valid: unrendered plans produce NO thumbs, never a placeholder.
    b = jobs[JOB_B]
    assert b["rendered_count"] == 0
    assert b["thumbs"] == []


def test_thumb_urls_resolve_via_media_route(tmp_path):
    # The URLs the envelope ships must actually serve the bytes (the SPA
    # <img> contract): same data root, Range-capable /media route.
    cfg = _cfg(tmp_path)
    client = _client(cfg)
    _seed_thumbs_fixture(cfg)

    body = client.get("/api/ui/jobs").json()
    job_a = next(j for j in body["jobs"] if j["job_id"] == JOB_A)
    url = job_a["thumbs"][0]["url"]
    r = client.get(url)
    assert r.status_code == 200
    assert r.content == b"THUMB"
