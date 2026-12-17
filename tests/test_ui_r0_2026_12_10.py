"""ui-react card R0 pins (docs/spec/cards/ui-react-2026-12-10.md).

CPU-only, TestClient — no browser, no Node, no GPU. Pins:
  1. GET /ui serves the SPA shell (and 503 with a build hint when dist/
     is missing — a missing bundle is a deploy problem, said out loud).
  2. The built bundle is mounted at /ui/assets and reachable.
  3. GET /api/ui/jobs envelope + rows (clip counts via the single pass).
  4. Auth posture: unauthenticated /api/ui/jobs → 401 (AuthMiddleware
     gate is inherited, not reimplemented).
  5. The design-ban guard passes on the committed dist/ (no gradients,
     no drop shadows — card §Hard design bans, mechanically enforced).
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from clipper.config import Config, PathsConfig
from clipper.db import Database
from clipper.web import create_app, uispa

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import check_ui_bans  # noqa: E402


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


def _seed_job(cfg: Config, job_id: str = "a" * 32, clips: int = 2) -> None:
    conn = Database(cfg).get_connection()
    try:
        conn.execute(
            "INSERT INTO jobs (job_id, source_path, client, niche, state, "
            "created_at, updated_at, content_hash, mode, captions, format) "
            "VALUES (?, '/src/video.mp4', NULL, 'tech', 'awaiting_qc', "
            "'2026-12-10T00:00:00', '2026-12-10T00:00:00', 'h', 'quick', 1, 'tiktok')",
            (job_id,),
        )
        for i in range(clips):
            conn.execute(
                "INSERT INTO clips (clip_id, job_id, plan_json, status, "
                "created_at, updated_at) VALUES (?, ?, '{}', 'approved', "
                "'2026-12-10T00:00:00', '2026-12-10T00:00:00')",
                (f"{job_id}-c{i:04d}", job_id),
            )
        conn.commit()
    finally:
        conn.close()


def _client(cfg_or_path, auth: bool = False) -> TestClient:
    cfg = cfg_or_path if isinstance(cfg_or_path, Config) else _cfg(cfg_or_path, auth)
    return TestClient(create_app(cfg))


def test_ui_shell_serves_spa(tmp_path):
    r = _client(tmp_path).get("/ui")
    assert r.status_code == 200
    assert "ClipperQC" in r.text
    # base="/ui/assets/" means the emitted html references the mount.
    assert "/ui/assets/" in r.text


def test_ui_assets_mounted(tmp_path):
    client = _client(tmp_path)
    assets = sorted((REPO / "src/clipper/web/ui/dist/assets").glob("*.js"))
    assert assets, "dist/ bundle missing — run npm run build (card R0)"
    r = client.get(f"/ui/assets/{assets[0].name}")
    assert r.status_code == 200


def test_ui_shell_503_without_dist(tmp_path, monkeypatch):
    monkeypatch.setattr(uispa, "DIST_DIR", tmp_path / "nope")
    r = _client(tmp_path).get("/ui")
    assert r.status_code == 503
    assert "npm run build" in r.json()["error"]


def test_api_ui_jobs_envelope_and_rows(tmp_path):
    cfg = _cfg(tmp_path)
    _seed_job(cfg, clips=2)
    r = _client(tmp_path).get("/api/ui/jobs")
    assert r.status_code == 200
    body = r.json()
    assert body["schema_version"] == 1
    assert len(body["jobs"]) == 1
    job = body["jobs"][0]
    assert job["job_id"] == "a" * 32
    assert job["clip_count"] == 2
    assert job["mode"] == "quick"
    assert job["format"] == "tiktok"
    assert job["state"] == "awaiting_qc"
    # SUPERSEDED (dashboard-evolution D1, D-D1-2, 2026-12-12): the R-d
    # pin asserted the endpoint shipped NO client identity; the D1 lane
    # verification found the projects grid needs it (chips + search) and
    # added it as the ONE sanctioned additive envelope field. The R-d
    # FORM decision (no Client field on intake) is untouched.
    assert "client" in job


def test_api_ui_jobs_unauthenticated_is_401(tmp_path):
    # Auth posture is INHERITED from AuthMiddleware (M13): /api/* without
    # a session gets 401 — the SPA lane adds zero auth code of its own.
    cfg = _cfg(tmp_path, auth=True)
    _seed_job(cfg)
    from clipper import auth as auth_mod

    conn = Database(cfg).get_connection()
    try:
        auth_mod.create_user(conn, "alice", "pw12345678")
        conn.commit()
    finally:
        conn.close()
    r = _client(cfg).get("/api/ui/jobs")
    assert r.status_code == 401


def test_design_ban_guard_clean():
    # Card §Hard design bans: no gradients, no drop shadows — enforced
    # mechanically on the COMMITTED bundle, not by reviewer taste.
    # ONE SOURCE since SP-4 triage: tests/webdist.py.
    from webdist import assert_dist_ban_clean

    assert_dist_ban_clean()


def test_design_ban_guard_catches_violations(tmp_path):
    # The guard must actually FAIL on a violating bundle (a guard that
    # never fires is decoration).
    bad = tmp_path / "dist"
    (bad / "assets").mkdir(parents=True)
    (bad / "assets" / "index.css").write_text(
        ".a{background-image:linear-gradient(90deg,#0ff,#f0f)}\n"
        ".b{box-shadow:0 8px 24px rgba(0,0,0,.5)}\n"
        ".c{box-shadow:none}\n"  # sanctioned no-op
    )
    problems = check_ui_bans.check_dist(bad)
    assert len(problems) == 2
    assert any("gradient" in p for p in problems)
    assert any("box-shadow" in p for p in problems)
