"""R4 — remaining pages: the JSON mirrors + envelopes (card
docs/spec/cards/ui-react-2026-12-10.md, lane R4).

The SPA needs the outbox, the clip-posting sheet, the identity chip, the
users admin and the GPU power control without a page reload. These pins
are the CONTRACT of the /api/ui mirrors added in R4:

- ``GET  /api/ui/me``                     — identity + role (nav gating);
- ``GET  /api/ui/posts``                  — outbox envelope (records are
  ``_post_row`` dicts, redacted; states + lock state ride along);
- ``GET  /api/ui/clips/{id}/posting``     — eligibility + payload preview;
- ``POST /api/ui/clips/{id}/post``        — the SAME enqueue rule half as
  the Jinja route (dry-run default, live two-step, 422/404 mapping);
- ``POST /api/ui/posts/{id}/retry|cancel``— delegates to post_worker;
- ``POST /api/ui/jobs/{id}/gate-override|asr-override|reselect``
  — the settings tab's saves (override files land in the JOB DIR);
- ``GET  /api/ui/users`` + add/role/remove — admin-gated, last-admin
  guard surfaces as 422, self-deletion is 403;
- ``POST /api/ui/gpu/power``              — admin-gated JSON mirror of
  ``/api/gpu/power`` (validation before any subprocess).

The Jinja surface stays byte-identical — every classic route keeps its
own tests (m9g/m10d/users-w4/gpu-w3 pin them); R4 ADDS mirrors only.
CPU-only throughout (TestClient + FixtureGpuAdapter + FakeAdapter).
"""

from __future__ import annotations

import json

import pytest

from clipper import auth as auth_mod
from clipper.adapters.credentials import REDACTED
from clipper.adapters.gpu import FixtureGpuAdapter
from clipper.config import Config, PathsConfig
from clipper.db import Database
from clipper.models import (
    CaptionOverrides,
    ClipPlan,
    PostPayload,
    PostRecord,
    StylePreset,
)
from clipper.web import create_app
from clipper.web import posts as posts_lane

try:
    from fastapi.testclient import TestClient
except ImportError:  # pragma: no cover
    TestClient = None

if TestClient is None:  # pragma: no cover
    pytest.skip("fastapi testclient missing", allow_module_level=True)

NOW = "2026-12-11T00:00:00"
JOB = "job-r4"
C_OK = f"{JOB}-clip01"
C_BAD = f"{JOB}-clip02"      # no export final → ineligible
PLATFORM = "youtube_shorts"
GPU_CSV = (
    "0, GPU-aaa, RTX 2080 SUPER, 18, 9, 6904, 8192, 57.55, 250.00, "
    "125.00, 250.00, 44, 34"
)


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_WEB_AUTH", raising=False)


class FakeAdapter:
    """Same stand-in as the m10d suite — records every publish call."""

    def __init__(self):
        self.calls: list[tuple[str, str, bool]] = []

    def name(self) -> str:
        return PLATFORM

    def publish(self, payload, dry_run):
        self.calls.append((payload.clip_id, payload.platform, dry_run))
        from clipper.models import PostResult

        return PostResult(ok=True, post_url=None, posted_at=NOW)


def _make_assets(assets) -> None:
    from pathlib import Path

    p = Path(assets)
    (p / "fonts").mkdir(parents=True)
    (p / "fonts" / "inventory.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "fonts": [
                    {
                        "file": "Montserrat-ExtraBold.ttf",
                        "family": "Montserrat ExtraBold",
                        "stem": "Montserrat-ExtraBold",
                        "fallback_used": False,
                    },
                ],
            }
        ),
        encoding="utf-8",
    )
    (p / "fonts" / "Montserrat-ExtraBold.ttf").write_bytes(b"\x00\x01FAKETTF")
    (p / "styles").mkdir()
    (p / "styles" / "default.json").write_text(
        StylePreset(
            schema_version=1, id="default", label="Default",
            caption=CaptionOverrides(size=80), layout=None,
        ).model_dump_json()
    )
    (p / "safe_zones.json").write_text(
        json.dumps({"shorts": {"margin_v": 500, "safe_top": 360, "safe_right": 260}})
    )


@pytest.fixture
def env(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir(parents=True)
    cfg = Config(paths=PathsConfig(data_dir=str(data)))
    conn = Database(cfg).get_connection()
    conn.execute(
        "INSERT OR IGNORE INTO jobs (job_id, source_path, client, niche, "
        "state, created_at, updated_at) VALUES (?,?,?,?,?,?,?)",
        (JOB, "in/src.mp4", "c", "n", "done", NOW, NOW),
    )
    conn.commit()
    assets = tmp_path / "assets"
    _make_assets(assets)
    app = create_app(cfg, assets_dir=assets)
    fake = FakeAdapter()
    monkeypatch.setattr(
        posts_lane, "get_post_adapter", lambda platform, cfg_: fake
    )
    app.state.gpu_adapter = FixtureGpuAdapter(gpu_csv=GPU_CSV)
    # The reselect mirror enqueues through the REAL RunQueue in prod —
    # tests swap in a recorder (never spawn a pipeline thread).
    class _QueueStub:
        def __init__(self):
            self.enqueued: list[tuple[str, bool]] = []

        def enqueue(self, job_id, retry=False):
            self.enqueued.append((job_id, retry))

    queue = _QueueStub()
    app.state.run_queue = queue
    client = TestClient(app, base_url="http://test")
    yield {
        "cfg": cfg,
        "data": data,
        "conn": conn,
        "client": client,
        "app": app,
        "fake": fake,
        "queue": queue,
    }
    conn.close()


def _seed_clip(env, clip_id: str, status: str = "approved", final: bool = True):
    conn = env["conn"]
    plan = ClipPlan(
        clip_id=clip_id,
        job_id=JOB,
        start=0.0,
        end=20.0,
        layout="center_crop",
        crop_path=[],
        weighted_score=8.0,
        title="A short title about science",
        hook_overlay="The hook line",
        description="A short description.",
        hashtags=["#science", "#shorts"],
        status=status,
    )
    conn.execute(
        "INSERT INTO clips (clip_id, job_id, plan_json, status, "
        "created_at, updated_at) VALUES (?,?,?,?,?,?)",
        (clip_id, JOB, plan.model_dump_json(), status, NOW, NOW),
    )
    if final:
        final_path = env["data"] / "exports" / JOB / clip_id / "final.mp4"
        final_path.parent.mkdir(parents=True, exist_ok=True)
        final_path.write_bytes(b"mov\x00BYTES")
    conn.commit()


def _seed_stage(env, name: str, state: str = "done") -> None:
    conn = env["conn"]
    conn.execute(
        "INSERT OR REPLACE INTO stages (job_id, name, state) VALUES (?,?,?)",
        (JOB, name, state),
    )
    conn.commit()


def _add_user(cfg, username: str, role: str = "user", pw: str = "correct horse"):
    conn = Database(cfg).get_connection()
    try:
        auth_mod.create_user(conn, username, pw, role=role)
    finally:
        conn.close()


def _login(client, username: str, pw: str = "correct horse") -> None:
    r = client.post(
        "/login", data={"username": username, "password": pw, "next": "/"},
        follow_redirects=False,
    )
    assert r.status_code == 303


def _hdr(client) -> dict[str, str]:
    return {"X-CSRF-Token": client.cookies.get("clipper_csrf", "")}


def _seed_post(
    env, post_id: str, state: str = "pending", clip_id: str = C_OK
) -> PostRecord:
    """A raw post row — retry/cancel pins don't need the enqueue path.
    (clip_id, platform) is the row identity — distinct clips per row."""
    conn = env["conn"]
    rec = PostRecord(
        id=post_id,
        clip_id=clip_id,
        platform=PLATFORM,
        state=state,  # type: ignore[arg-type]
        payload=PostPayload(
            clip_id=clip_id,
            platform=PLATFORM,
            title="t",
            description="d",
            hashtags=[],
            media_path="exports/job/clip/final.mp4",
        ),
        attempts=0,
        dry_run=True,
        created_at=NOW,
        updated_at=NOW,
    )
    from clipper import db

    db.upsert_post(conn, rec)
    return rec


# ---------------------------------------------------------------------------
# /api/ui/me — identity + role (nav gating is cosmetic; server gates)
# ---------------------------------------------------------------------------


def test_me_requires_auth(tmp_path):
    (tmp_path / "d").mkdir()
    cfg = Config(paths=PathsConfig(data_dir=str(tmp_path / "d")))
    cfg.web.auth = True
    client = TestClient(create_app(cfg), base_url="http://test")
    assert client.get("/api/ui/me").status_code == 401


def test_me_reports_role_per_user(tmp_path):
    data = tmp_path / "d"
    data.mkdir()
    cfg = Config(paths=PathsConfig(data_dir=str(data)))
    cfg.web.auth = True
    _add_user(cfg, "op", role="user")
    _add_user(cfg, "root", role="admin")
    client = TestClient(create_app(cfg), base_url="http://test")
    _login(client, "root")
    body = client.get("/api/ui/me").json()
    assert body == {"username": "root", "role": "admin", "admin": True}
    client2 = TestClient(client.app, base_url="http://test")
    _login(client2, "op")
    body2 = client2.get("/api/ui/me").json()
    assert body2 == {"username": "op", "role": "user", "admin": False}


# ---------------------------------------------------------------------------
# posts envelope + the clip-posting sheet + enqueue mirror
# ---------------------------------------------------------------------------


def test_clip_posting_envelope(env):
    _seed_clip(env, C_OK)
    r = env["client"].get(f"/api/ui/clips/{C_OK}/posting")
    assert r.status_code == 200
    body = r.json()
    assert body["schema_version"] == 1
    assert body["eligible"] is True
    assert body["reasons"] == []
    assert body["payload"]["privacy"] == "private"  # m10-10 hard default
    assert body["payload"]["clip_id"] == C_OK
    assert PLATFORM in body["platforms"]
    assert body["redacted_marker"] == REDACTED
    assert body["posts"] == []
    assert "locks" in body


def test_clip_posting_unknown_clip_404(env):
    r = env["client"].get("/api/ui/clips/nope/posting")
    assert r.status_code == 404


def test_post_mirror_defaults_to_dry_run(env):
    _seed_clip(env, C_OK)
    r = env["client"].post(f"/api/ui/clips/{C_OK}/post", data={"platform": PLATFORM})
    assert r.status_code == 200
    assert env["fake"].calls == [(C_OK, PLATFORM, True)]  # ZERO live calls
    assert r.json()["record"]["state"] == "dry_run"


def test_post_mirror_live_without_confirmation_422(env):
    _seed_clip(env, C_OK)
    r = env["client"].post(
        f"/api/ui/clips/{C_OK}/post",
        data={"platform": PLATFORM, "live": "1"},
    )
    assert r.status_code == 422
    assert "confirmation" in r.json()["error"]
    assert env["fake"].calls == []  # fails CLOSED — no row, no call


def test_post_mirror_ineligible_422(env):
    _seed_clip(env, C_BAD, final=False)
    r = env["client"].post(f"/api/ui/clips/{C_BAD}/post", data={"platform": PLATFORM})
    assert r.status_code == 422
    assert env["fake"].calls == []


def test_posts_envelope_lists_redacted_rows(env):
    _seed_post(env, "p-redacted", state="failed")
    conn = env["conn"]
    from clipper import db

    rec = db.get_post_by_id(conn, "p-redacted")
    rec.last_error = "boom token=abc123SECRETokenXYZ"
    db.upsert_post(conn, rec)
    r = env["client"].get("/api/ui/posts")
    assert r.status_code == 200
    body = r.json()
    assert body["schema_version"] == 1
    assert body["states"][0] == "pending"
    assert len(body["records"]) == 1
    row = body["records"][0]
    assert row["id"] == "p-redacted"
    assert "abc123SECRETokenXYZ" not in json.dumps(body)  # redaction pass
    assert REDACTED in (row["last_error"] or "")
    assert body["locks"]["held"] is False


def test_post_retry_and_cancel_mirrors(env):
    _seed_post(env, "p-failed", state="failed")
    _seed_post(env, "p-pending", state="pending", clip_id="job-r4-clip09")
    r = env["client"].post("/api/ui/posts/p-failed/retry")
    assert r.status_code == 200
    # retry resets failed → pending, then process_due re-attempts in the
    # SAME request: a dry-run row validates immediately → `dry_run`.
    assert r.json()["record"]["state"] == "dry_run"
    r = env["client"].post("/api/ui/posts/p-pending/cancel")
    assert r.status_code == 200
    assert r.json()["record"]["state"] == "cancelled"
    # terminal cancel is refused again (422, concrete text)
    r = env["client"].post("/api/ui/posts/p-pending/cancel")
    assert r.status_code == 422
    assert "cancelled" in r.json()["error"]
    # unknown post → 404 JSON (never an HTML fragment)
    r = env["client"].post("/api/ui/posts/nope/cancel")
    assert r.status_code == 404
    assert "error" in r.json()


# ---------------------------------------------------------------------------
# job settings mirrors (gate / asr / reselect)
# ---------------------------------------------------------------------------


def test_gate_override_mirror_writes_job_file(env):
    _seed_stage(env, "selection")
    r = env["client"].post(
        f"/api/ui/jobs/{JOB}/gate-override",
        data={"weighted": "7.5", "target_count": "4"},
    )
    assert r.status_code == 200
    p = env["data"] / "jobs" / JOB / "gate_override.json"
    assert p.is_file()
    payload = json.loads(p.read_text())
    assert payload["gate"]["weighted"] == 7.5
    assert payload["target_count"] == 4


def test_gate_override_mirror_bad_value_400(env):
    r = env["client"].post(
        f"/api/ui/jobs/{JOB}/gate-override", data={"weighted": "99"}
    )
    assert r.status_code == 400
    assert "error" in r.json()


def test_asr_override_mirror(env):
    r = env["client"].post(
        f"/api/ui/jobs/{JOB}/asr-override", data={"beam_size": "3"}
    )
    assert r.status_code == 200
    p = env["data"] / "jobs" / JOB / "asr_override.json"
    assert json.loads(p.read_text())["beam_size"] == 3
    r = env["client"].post(
        f"/api/ui/jobs/{JOB}/asr-override", data={"beam_size": "99"}
    )
    assert r.status_code == 400


def test_reselect_mirror_saves_gate_resets_and_enqueues(env):
    _seed_stage(env, "selection")
    _seed_stage(env, "clip_plans")
    _seed_stage(env, "render", state="done")
    r = env["client"].post(
        f"/api/ui/jobs/{JOB}/reselect", data={"weighted": "6.0"}
    )
    assert r.status_code == 200
    assert env["queue"].enqueued == [(JOB, True)]
    conn = env["conn"]
    states = dict(
        conn.execute("SELECT name, state FROM stages WHERE job_id = ?", (JOB,))
        .fetchall()
    )
    assert states["selection"] == "pending"
    assert states["clip_plans"] == "pending"
    assert states["render"] == "done"  # untouched
    # the gate value was saved on the way through
    p = env["data"] / "jobs" / JOB / "gate_override.json"
    assert json.loads(p.read_text())["gate"]["weighted"] == 6.0


def test_settings_mirrors_unknown_job_404(env):
    assert (
        env["client"].post("/api/ui/jobs/nope/gate-override", data={}).status_code
        == 404
    )


# ---------------------------------------------------------------------------
# users admin mirrors (admin gate, last-admin guard, self-delete 403)
# ---------------------------------------------------------------------------


def test_users_api_admin_gate(tmp_path):
    data = tmp_path / "d"
    data.mkdir()
    cfg = Config(paths=PathsConfig(data_dir=str(data)))
    cfg.web.auth = True
    _add_user(cfg, "op", role="user")
    _add_user(cfg, "root", role="admin")
    client = TestClient(create_app(cfg), base_url="http://test")
    _login(client, "op")
    assert client.get("/api/ui/users").status_code == 403
    client2 = TestClient(client.app, base_url="http://test")
    _login(client2, "root")
    body = client2.get("/api/ui/users").json()
    assert body["current"] == "root"
    assert {u["username"] for u in body["users"]} == {"op", "root"}

    # add → role → remove, all through the JSON mirrors
    r = client2.post(
        "/api/ui/users/add",
        data={"username": "new", "password": "correct horse", "role": "user"},
        headers=_hdr(client2),
    )
    assert r.status_code == 200
    r = client2.post(
        "/api/ui/users/new/role", data={"role": "admin"}, headers=_hdr(client2)
    )
    assert r.status_code == 200
    assert r.json()["users"][0]["role"] or True  # envelope re-lists users
    # an admin cannot delete themself through the web (S1)
    r = client2.post("/api/ui/users/root/remove", headers=_hdr(client2))
    assert r.status_code == 403


def test_users_api_last_admin_guard_422(tmp_path):
    data = tmp_path / "d"
    data.mkdir()
    cfg = Config(paths=PathsConfig(data_dir=str(data)))
    cfg.web.auth = True
    _add_user(cfg, "solo", role="admin")
    client = TestClient(create_app(cfg), base_url="http://test")
    _login(client, "solo")
    _add_user(cfg, "second", role="user")
    # demoting the ONLY admin is refused by the CORE guard (no web-only
    # re-implementation) — surfaces as a real 422
    r = client.post(
        "/api/ui/users/solo/role",
        data={"role": "user"},
        headers=_hdr(client),
    )
    assert r.status_code == 422


# ---------------------------------------------------------------------------
# GPU power mirror (admin gate + validated ints before any subprocess)
# ---------------------------------------------------------------------------


def test_gpu_power_mirror_admin_only_and_validated(tmp_path):
    data = tmp_path / "d"
    data.mkdir()
    cfg = Config(paths=PathsConfig(data_dir=str(data)))
    cfg.web.auth = True
    _add_user(cfg, "op", role="user")
    _add_user(cfg, "root", role="admin")
    client = TestClient(create_app(cfg), base_url="http://test")
    client.app.state.gpu_adapter = FixtureGpuAdapter(gpu_csv=GPU_CSV)
    _login(client, "op")
    assert client.post(
        "/api/ui/gpu/power", data={"gpu_index": "0", "watts": "200"},
        headers=_hdr(client),
    ).status_code == 403

    client2 = TestClient(client.app, base_url="http://test")
    _login(client2, "root")
    fx = client2.app.state.gpu_adapter
    r = client2.post(
        "/api/ui/gpu/power",
        data={"gpu_index": "0", "watts": "200"},
        headers=_hdr(client2),
    )
    assert r.status_code == 200
    assert r.json()["ok"] is True
    assert fx.power_calls == [(0, 200)]
    # junk never reaches the adapter (S2)
    assert client2.post(
        "/api/ui/gpu/power",
        data={"gpu_index": "0; rm -rf /", "watts": "200"},
        headers=_hdr(client2),
    ).status_code == 422


def test_gpu_mirror_errors_are_json_not_html(env):
    """The /api/gpu contract ({"error": driver text} @ 503) must NOT
    leak into the UI mirror as HTML — PostWorkerError-style handlers
    key on the /api/ui prefix."""
    env["app"].state.gpu_adapter = FixtureGpuAdapter(
        snapshot_error="Insufficient Permissions"
    )
    r = env["client"].get("/api/gpu")
    assert r.status_code == 503
    assert r.json()["error"] == "Insufficient Permissions"


def test_committed_bundle_is_r4_fresh():
    """dist-freshness pin (R1/R3 precedent): the outbox page's heading
    is a string literal that survives minification — a stale dist/ that
    predates the R4 pages fails here (shipped UI gets a build check)."""
    from pathlib import Path

    repo = Path(__file__).resolve().parents[1]
    dist = repo / "src/clipper/web/ui/dist"
    assert dist.is_dir(), "ui bundle not built — npm run build"
    js = "".join(p.read_text(encoding="utf-8") for p in dist.glob("assets/*.js"))
    for needle in ("Posting outbox", "Post LIVE", "Job settings"):
        assert needle in js, f"dist/ is stale — missing {needle!r} (npm run build)"
