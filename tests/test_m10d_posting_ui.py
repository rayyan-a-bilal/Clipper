"""M10d — posting dashboard tests (CPU-only).

The card's test list (docs/spec/m10.md M10d):
  * GET ``/posts`` 200 (outbox table) and empty render
  * GET ``/clips/{id}/posting`` 200 (eligibility + payload preview)
  * POST dry-run default (enqueue + now process) → zero LIVE adapter calls
  * ineligible → 422 + concrete reasons, NO post row, zero adapter calls
  * LIVE without the two-step confirmation → 422, no row, zero calls
  * LIVE confirmed → exactly one live call → ``published``
  * retry / cancel delegate to ``post_worker`` (state transitions + messages)
  * post.lock held → 409 with the holder (pid), no partial state
  * no credential values in the rendered HTML (redaction)
  * unknown clip / post ids → 404 fragments

Routes under test (``clipper/web/posts.py``) DELEGATE to
``clipper.post_worker`` (M10c) — here we assert the HTTP surface (status
codes, HX-* headers, rendered HTML); the M10c suite owns the state-machine
semantics.  Zero network; ``FakeAdapter`` stands in for the YouTube adapter
(the v1 implemented platform).
"""

import json
import os
import threading

import pytest

from clipper import post_worker
from clipper.config import Config, PathsConfig
from clipper.db import Database, get_post, upsert_post
from clipper.models import CaptionOverrides, ClipPlan, PostResult, StylePreset
from clipper.web import create_app
from clipper.web import posts as posts_mod

try:
    from fastapi.testclient import TestClient
except ImportError:  # pragma: no cover
    TestClient = None

if TestClient is None:
    pytest.skip("fastapi testclient missing", allow_module_level=True)

NOW = "2026-12-03T00:00:00"
JOB = "job-post"
C_OK = f"{JOB}-clip01"      # will be seeded eligible
C_BAD = f"{JOB}-clip02"     # will be seeded ineligible
PLATFORM = "youtube_shorts"

SECRET_A = "abc123SECRETokenXYZ"
SECRET_B = "rt-refresh-9876543210"
SECRET_C = "eyJhbGciOiJSUzI1NiJ9.payload123"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)


def _make_assets(assets: object) -> None:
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


class FakeAdapter:
    """Records every publish call; `calls` entries are
    (clip_id, platform, dry_run) — dry_run=False means a live call."""

    def __init__(self, result=None, exc=None):
        self.result = result or PostResult(
            ok=True, post_url="https://fake.example/p1", posted_at=NOW
        )
        self.exc = exc
        self.calls: list[tuple[str, str, bool]] = []

    def name(self) -> str:
        return "youtube_shorts"

    def publish(self, payload, dry_run):
        self.calls.append((payload.clip_id, payload.platform, dry_run))
        if self.exc is not None:
            raise self.exc
        return self.result


@pytest.fixture
def env(tmp_path, monkeypatch):
    data = tmp_path / "data"
    data.mkdir(parents=True, exist_ok=True)
    cfg = Config(paths=PathsConfig(data_dir=str(data)))
    db = Database(cfg)
    conn = db.get_connection()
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
        posts_mod, "get_post_adapter", lambda platform, cfg_: fake
    )
    client = TestClient(app, base_url="http://test")
    yield {"cfg": cfg, "data": data, "conn": conn, "client": client, "fake": fake}
    conn.close()


def _seed_clip(
    env,
    clip_id: str,
    status: str = "approved",
    final: bool = True,
) -> None:
    """One clip row under the env's `done` job; `final` writes the m10-1
    export final. (The job row is created by the `env` fixture.)"""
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


def _post(env, clip_id: str = C_OK, **form):
    data = {"platform": PLATFORM}
    data.update(form)
    return env["client"].post(f"/clips/{clip_id}/post", data=data)


def _with_lock_held(cfg, action):
    """Run `action()` (a request callable) while THIS process holds the
    posting lock in a worker thread — deterministic holder (no races)."""
    entered = threading.Event()
    release = threading.Event()

    def hold():
        with post_worker.post_lock(cfg):
            entered.set()
            assert release.wait(timeout=15), "test hang: release was never set"

    t = threading.Thread(target=hold, daemon=True)
    t.start()
    assert entered.wait(timeout=5), "test hang: holder never acquired"
    try:
        return action()
    finally:
        release.set()
        t.join(timeout=5)


# ---------------------------------------------------------------------------
# GET pages
# ---------------------------------------------------------------------------


def test_get_posts_empty_render(env):
    r = env["client"].get("/posts")
    assert r.status_code == 200
    assert "No posts yet" in r.text
    assert 'href="/posts"' in r.text  # topbar nav
    # the post lock is reported read-only (and free right now)
    # Studio V1: the lock report lives in the sidebar status card —
    # pin the row contract (title + free state), not the old "post:" text.
    assert "post.lock" in r.text
    assert ">free<" in r.text


def test_get_posts_outbox_table(env):
    _seed_clip(env, C_OK)
    r = _post(env)
    assert r.status_code == 200
    r = env["client"].get("/posts")
    assert r.status_code == 200
    assert C_OK in r.text
    assert "youtube_shorts" in r.text
    assert "state-dry_run" in r.text          # state badge
    assert "DRY-RUN" in r.text                # mode badge (default dry-run)
    assert "No posts yet" not in r.text


def test_get_clip_posting_eligible_preview(env):
    _seed_clip(env, C_OK)
    r = env["client"].get(f"/clips/{C_OK}/posting")
    assert r.status_code == 200
    # eligibility
    assert "eligible" in r.text
    assert "not eligible" not in r.text
    # payload preview values
    assert "A short title about science" in r.text
    assert "The hook line" in r.text
    assert "#science" in r.text
    assert "final.mp4" in r.text
    # hard-default private
    assert ">private<" in r.text
    # the two-step form
    assert "Post — DRY-RUN" in r.text
    assert "Post LIVE" in r.text
    assert 'name="live_confirm"' in r.text
    assert '<fieldset class="postbox" disabled' not in r.text
    # nav + read-only post lock report (free)
    assert "post.lock" in r.text


def test_get_clip_posting_ineligible_reasons(env):
    _seed_clip(env, C_BAD, status="pending_qc", final=False)
    r = env["client"].get(f"/clips/{C_BAD}/posting")
    assert r.status_code == 200
    assert "not eligible" in r.text
    assert "status is &#39;pending_qc&#39;" in r.text  # names the failing check
    assert "posting requires" in r.text
    assert "export final missing" in r.text
    # the form is hard-disabled (belt to the worker's 422 suspenders)
    assert '<fieldset class="postbox" disabled' in r.text


def test_get_unknown_clip_posting_404(env):
    r = env["client"].get("/clips/no-such-clip/posting")
    assert r.status_code == 404
    assert "no row in the clips table" in r.text


def test_zero_jobs_render(env):
    # delete the seeded job → zero clips everywhere
    env["conn"].execute("DELETE FROM jobs WHERE job_id = ?", (JOB,))
    env["conn"].commit()
    r = env["client"].get("/")          # the jobs page
    assert r.status_code == 200
    assert "No jobs yet" in r.text
    r = env["client"].get(f"/clips/{C_OK}/posting")
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# POST /clips/{id}/post  — dry-run default / ineligible / LIVE two-step
# ---------------------------------------------------------------------------


def test_dry_run_default_zero_live_calls(env):
    _seed_clip(env, C_OK)
    r = _post(env)
    assert r.status_code == 200
    assert r.headers.get("HX-Redirect") == "/posts"   # card: redirect to /posts
    body = r.text
    assert "DRY-RUN" in body
    assert "zero network" in body
    rec = get_post(env["conn"], C_OK, PLATFORM)
    assert rec.state == "dry_run"          # NOT "published"
    assert rec.dry_run is True
    assert rec.attempts == 1
    # dry-run never records a platform post id / published time
    assert rec.platform_post_id is None
    assert rec.published_at is None
    # the adapter was called EXACTLY once, and it was a dry-run call
    assert env["fake"].calls == [(C_OK, PLATFORM, True)]


def test_dry_run_badge_not_published(env):
    _seed_clip(env, C_OK)
    _post(env)
    r = env["client"].get(f"/clips/{C_OK}/posting")
    # explicit: the existing-post row shows the dry_run state, never published
    assert "state-dry_run" in r.text
    assert "state-published" not in r.text
    assert "DRY-RUN" in r.text


def test_ineligible_post_422_no_row(env):
    _seed_clip(env, C_BAD, status="pending_qc", final=False)
    r = _post(env, clip_id=C_BAD)
    assert r.status_code == 422
    assert r.headers.get("HX-Retarget") == "#flash"
    assert "status is 'pending_qc'" in r.text
    assert "export final missing" in r.text
    assert get_post(env["conn"], C_BAD, PLATFORM) is None
    assert env["fake"].calls == []


def test_job_failed_ineligible(env):
    _seed_clip(env, C_OK)
    env["conn"].execute(
        "UPDATE jobs SET state = 'failed' WHERE job_id = ?", (JOB,)
    )
    env["conn"].commit()
    r = _post(env)
    assert r.status_code == 422
    assert "state is 'failed'" in r.text
    assert "pipeline itself failed" in r.text
    assert get_post(env["conn"], C_OK, PLATFORM) is None


def test_live_unconfirmed_refused(env):
    _seed_clip(env, C_OK)
    r = _post(env, live="1")
    assert r.status_code == 422
    assert "two-step confirmation" in r.text
    assert get_post(env["conn"], C_OK, PLATFORM) is None
    assert env["fake"].calls == []
    # wrong clip id in the confirmation = still refused (for C_BAD)
    _seed_clip(env, C_BAD)
    r = _post(env, clip_id=C_BAD, live="1", live_confirm=C_OK)
    assert r.status_code == 422
    assert get_post(env["conn"], C_BAD, PLATFORM) is None
    assert env["fake"].calls == []


def test_no_platform_refused(env):
    _seed_clip(env, C_OK)
    r = env["client"].post(
        f"/clips/{C_OK}/post",
        data={"platform": "facebook", "live": "1", "live_confirm": C_OK},
    )
    assert r.status_code == 422
    assert "unknown platform" in r.text
    assert "facebook" in r.text
    assert get_post(env["conn"], C_OK, PLATFORM) is None
    assert env["fake"].calls == []


def test_live_confirmed_exactly_one_live_call(env):
    _seed_clip(env, C_OK)
    r = _post(env, live="1", live_confirm=C_OK)
    assert r.status_code == 200
    assert "LIVE published to youtube_shorts" in r.text
    assert "https://fake.example/p1" in r.text
    rec = get_post(env["conn"], C_OK, PLATFORM)
    assert rec.state == "published"
    assert rec.dry_run is False
    assert rec.platform_post_id == "https://fake.example/p1"
    assert rec.last_error is None
    # EXACTLY one live adapter call, nothing else
    assert env["fake"].calls == [(C_OK, PLATFORM, False)]


def test_manual_platform_package(env):
    _seed_clip(env, C_OK)
    r = _post(env, platform="manual")
    assert r.status_code == 200
    rec = get_post(env["conn"], C_OK, "manual")
    assert rec.state == "dry_run"
    assert env["fake"].calls == [(C_OK, "manual", True)]


def test_unknown_clip_post_404(env):
    r = env["client"].post("/clips/no-such-clip/post", data={"platform": PLATFORM})
    assert r.status_code == 404
    assert "no row in the clips table" in r.text
    assert env["fake"].calls == []


# ---------------------------------------------------------------------------
# POST /posts/{id}/retry  and  /posts/{id}/cancel
# ---------------------------------------------------------------------------


def test_retry_delegates_and_recovers(env):
    _seed_clip(env, C_OK)
    env["fake"].exc = Exception("blocked: credentials: missing (v1 surface has none)")
    r = _post(env)
    assert r.status_code == 200
    assert "blocked:" in r.text
    rec = get_post(env["conn"], C_OK, PLATFORM)
    assert rec.state == "blocked"
    assert env["fake"].calls == [(C_OK, PLATFORM, True)]
    # the attempt is now retryable: fix the adapter and retry
    env["fake"].exc = None
    r = env["client"].post(f"/posts/{rec.id}/retry")
    assert r.status_code == 200
    assert "DRY-RUN validated" in r.text          # outcome message (reloaded in /posts)
    rec = get_post(env["conn"], C_OK, PLATFORM)
    assert rec.state == "dry_run"
    assert rec.attempts == 1          # reset on retry, then re-incremented
    assert rec.last_error is None
    assert len(env["fake"].calls) == 2


def test_retry_published_refused(env):
    _seed_clip(env, C_OK)
    _post(env, live="1", live_confirm=C_OK)
    rec = get_post(env["conn"], C_OK, PLATFORM)
    r = env["client"].post(f"/posts/{rec.id}/retry")
    assert r.status_code == 422
    assert "already published" in r.text
    assert "never re-posted" in r.text
    assert len(env["fake"].calls) == 1   # no new adapter call


def test_retry_unknown_post_404(env):
    r = env["client"].post("/posts/no-such-post/retry")
    assert r.status_code == 404
    assert "no row in the posts table" in r.text


def test_cancel_pending_then_replace(env):
    _seed_clip(env, C_OK)
    # enqueue WITHOUT processing (service call — row stays `pending`)
    with post_worker.post_lock(env["cfg"]):
        post_worker.enqueue(C_OK, PLATFORM, env["cfg"], env["conn"])
    rec = get_post(env["conn"], C_OK, PLATFORM)
    assert rec.state == "pending"
    # cancel a not-yet-published post → terminal
    r = env["client"].post(f"/posts/{rec.id}/cancel")
    assert r.status_code == 200
    assert "cancelled (terminal" in r.text
    rec = get_post(env["conn"], C_OK, PLATFORM)
    assert rec.state == "cancelled"
    # cancelled frees the slot for a fresh enqueue (UI dry-run)
    r = _post(env)
    assert r.status_code == 200
    rec = get_post(env["conn"], C_OK, PLATFORM)
    assert rec.state == "dry_run"


def test_cancel_published_refused(env):
    _seed_clip(env, C_OK)
    _post(env, live="1", live_confirm=C_OK)
    rec = get_post(env["conn"], C_OK, PLATFORM)
    r = env["client"].post(f"/posts/{rec.id}/cancel")
    assert r.status_code == 422
    assert "never re-postable" in r.text
    assert "Nothing else to cancel" in r.text
    assert len(env["fake"].calls) == 1


def test_cancel_unknown_post_404(env):
    r = env["client"].post("/posts/no-such-post/cancel")
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# post.lock held → 409 with the holder (no hang, no partial state)
# ---------------------------------------------------------------------------


def test_lock_held_409_holder_on_post(env):
    _seed_clip(env, C_OK)
    r = _with_lock_held(
        env["cfg"], lambda: _post(env)
    )
    assert r.status_code == 409
    assert "post lock held" in r.text
    assert "holder pid" in r.text
    assert str(os.getpid()) in r.text          # the holder is our worker thread
    # no partial state: the row (enqueued before the lock) is untouched
    rec = get_post(env["conn"], C_OK, PLATFORM)
    assert rec.state == "pending"
    assert rec.attempts == 0
    assert env["fake"].calls == []


def test_lock_held_409_holder_on_retry(env):
    _seed_clip(env, C_OK)
    env["fake"].exc = Exception("blocked: simulated")
    _post(env)
    rec = get_post(env["conn"], C_OK, PLATFORM)
    assert rec.state == "blocked"
    r = _with_lock_held(
        env["cfg"], lambda: env["client"].post(f"/posts/{rec.id}/retry")
    )
    assert r.status_code == 409
    assert "holder pid" in r.text
    # the retry STEP ran (state pending — the documented pre-lock half of
    # M10c's retry+post-run pair); the LOCKED half (the attempt) was refused:
    # no adapter call, nothing posted, row left retryable.
    rec = get_post(env["conn"], C_OK, PLATFORM)
    assert rec.state == "pending"
    assert rec.attempts == 0
    assert env["fake"].calls == [(C_OK, PLATFORM, True)]


def test_lock_held_reported_on_pages(env):
    _seed_clip(env, C_OK)
    posts_html = _with_lock_held(env["cfg"], lambda: env["client"].get("/posts").text)
    assert "post.lock" in posts_html
    assert "held" in posts_html
    assert str(os.getpid()) in posts_html


# ---------------------------------------------------------------------------
# no credential values in the rendered HTML
# ---------------------------------------------------------------------------


def test_no_credentials_in_templates(env):
    _seed_clip(env, C_OK)
    _post(env)
    rec = get_post(env["conn"], C_OK, PLATFORM)
    rec.state = "blocked"
    rec.last_error = (
        f"blocked: credentials: client_secret={SECRET_A} "
        f"refresh_token={SECRET_B} Bearer {SECRET_C}"
    )
    upsert_post(env["conn"], rec)
    for page in ("/posts", f"/clips/{C_OK}/posting"):
        body = env["client"].get(page).text
        for secret in (SECRET_A, SECRET_B, SECRET_C):
            assert secret not in body, f"secret {secret!r} leaked into {page}"
        assert "redacted" in body


def test_redact_helper_unit():
    out = posts_mod.redact(
        f"client_secret={SECRET_A} refresh_token={SECRET_B} Bearer {SECRET_C} "
        f"access_token=tok-123"
    )
    for secret in (SECRET_A, SECRET_B, SECRET_C, "tok-123"):
        assert secret not in out
    assert "client_secret=<redacted>" in out
    assert "Bearer <redacted>" in out
    # idempotent — redacting twice does not compound
    assert posts_mod.redact(out) == out
    # redaction must never raise, even on odd input
    assert posts_mod.redact("") == ""
    assert posts_mod.redact(None) is None


def test_lock_state_helper_reports_free(env):
    state = posts_mod.post_lock_state(env["cfg"])
    assert state["held"] is False
    assert state["pid"] is None


def test_lock_state_helper_reports_holder(env):
    state = _with_lock_held(env["cfg"], lambda: posts_mod.post_lock_state(env["cfg"]))
    assert state["held"] is True
    assert state["pid"] == os.getpid()
