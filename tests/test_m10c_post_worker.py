"""M10c — posting outbox worker + CLI tests (docs/spec/m10.md m10-11).

CPU-only: fake adapters (zero network), temp DB on tmp_path, frozen
ISO-8601 clock (every `now` is an explicit string; `process_due` never
reads the machine clock itself). Covers the M10c card test list:
- enqueue: ineligible clip -> concrete error, NO row
- enqueue: duplicate (clip_id, platform) -> refused, one row total
- dry-run path issues ZERO live adapter calls and ends in `dry_run`
- a `published` row is never re-processed (and never re-enqueued)
- retryable failure -> attempts + backoff; exhausted -> `failed`
- blocked (401-class) -> `blocked`, `next_attempt_at` stays NULL
- `post.lock` held -> clean refusal; `worker.lock` is NEVER acquired
  (spy); the lock is released on exception
- `post-retry` resets failed/blocked only; `published` -> refused
- `post-cancel` -> `cancelled`; `scheduled` honoured by `next_due`
- CLI paths via CliRunner with a fake adapter
"""

import pytest
from typer.testing import CliRunner

import clipper.worker as worker_mod
from clipper import cli as cli_mod
from clipper import post_worker
from clipper.config import Config, PathsConfig
from clipper.db import Database, get_post, list_posts
from clipper.models import ClipPlan, PostResult

NOW = "2026-12-03T00:00:00"
LATER = "2026-12-03T06:00:00"

JOB_ID = "j1"
CLIP_ID = "j1-clip01"
PLATFORM = "youtube_shorts"


# ---------------------------------------------------------------------------
# fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)


@pytest.fixture
def env(tmp_path):
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    cfg = Config(paths=PathsConfig(data_dir=str(data_dir)))
    Database(cfg)
    conn = Database(cfg).get_connection()
    yield {"cfg": cfg, "data_dir": data_dir, "conn": conn}
    conn.close()


def _seed_clip(
    env,
    clip_id: str = CLIP_ID,
    job_id: str = JOB_ID,
    status: str = "exported",
    job_state: str = "done",
    final: bool = True,
) -> None:
    """One job + one clip row; `final` writes the m10-1 export final."""
    conn = env["conn"]
    ts = NOW
    conn.execute(
        "INSERT OR IGNORE INTO jobs (job_id, source_path, client, niche, "
        "state, created_at, updated_at) VALUES (?,?,?,?,?,?,?)",
        (job_id, "in/src.mp4", "c", "n", job_state, ts, ts),
    )
    plan = ClipPlan(
        clip_id=clip_id,
        job_id=job_id,
        start=0.0,
        end=20.0,
        layout="center_crop",
        crop_path=[],
        weighted_score=8.0,
        title="Title",
        hook_overlay="Hook",
        description="Desc",
        hashtags=["#a"],
        status=status,
    )
    conn.execute(
        "INSERT INTO clips (clip_id, job_id, plan_json, status, "
        "created_at, updated_at) VALUES (?,?,?,?,?,?)",
        (clip_id, job_id, plan.model_dump_json(), status, ts, ts),
    )
    if final:
        final_path = env["data_dir"] / "exports" / job_id / clip_id / "final.mp4"
        final_path.parent.mkdir(parents=True, exist_ok=True)
        final_path.write_bytes(b"mov\0")
    conn.commit()


class FakeAdapter:
    """Records every publish call; `live_calls` counts only dry_run=False
    (those are the ones that would touch the network)."""

    def __init__(
        self,
        result: PostResult | None = None,
        exc: Exception | None = None,
    ) -> None:
        self.result = result or PostResult(
            ok=True, post_url="https://example.com/p1", posted_at=NOW
        )
        self.exc = exc
        self.calls: list[tuple[str, bool]] = []

    def name(self) -> str:
        return "youtube_shorts"

    def publish(self, payload, dry_run: bool) -> PostResult:
        self.calls.append((payload.clip_id, dry_run))
        if self.exc is not None:
            raise self.exc
        return self.result


def _fake_adapters(*adapters: FakeAdapter) -> dict[str, FakeAdapter]:
    return {PLATFORM: adapters[0]} if adapters else {}


# ---------------------------------------------------------------------------
# enqueue — eligibility / idempotency
# ---------------------------------------------------------------------------


def test_enqueue_ineligible_clip_concrete_error_no_row(env):
    _seed_clip(env, status="pending_qc")
    cfg, conn = env["cfg"], env["conn"]
    with pytest.raises(post_worker.PostWorkerError) as excinfo:
        post_worker.enqueue(CLIP_ID, PLATFORM, cfg, conn)
    assert "pending_qc" in str(excinfo.value)
    assert "approved" in str(excinfo.value)  # names the required state
    assert get_post(conn, CLIP_ID, PLATFORM) is None


def test_enqueue_missing_export_final_concrete_error_no_row(env):
    _seed_clip(env, final=False)
    cfg, conn = env["cfg"], env["conn"]
    with pytest.raises(post_worker.PostWorkerError) as excinfo:
        post_worker.enqueue(CLIP_ID, PLATFORM, cfg, conn)
    assert "final.mp4" in str(excinfo.value)
    assert get_post(conn, CLIP_ID, PLATFORM) is None


def test_enqueue_duplicate_refused_single_row(env):
    _seed_clip(env)
    cfg, conn = env["cfg"], env["conn"]
    first = post_worker.enqueue(CLIP_ID, PLATFORM, cfg, conn)
    assert first.state == "pending"
    with pytest.raises(post_worker.PostWorkerError) as excinfo:
        post_worker.enqueue(CLIP_ID, PLATFORM, cfg, conn)
    msg = str(excinfo.value)
    assert "never double-post" in msg
    assert """'pending'""" in msg  # names the existing state + remedy
    rows = list_posts(conn, clip_id=CLIP_ID)
    assert len(rows) == 1
    assert rows[0].id == first.id  # stable identity (clip, platform)


# ---------------------------------------------------------------------------
# process_due — dry-run default / published / retry / blocked
# ---------------------------------------------------------------------------


def test_dry_run_default_zero_live_calls_ends_dry_run(env):
    _seed_clip(env)
    cfg, conn = env["cfg"], env["conn"]
    fake = FakeAdapter()
    post_worker.enqueue(CLIP_ID, PLATFORM, cfg, conn)
    result = post_worker.process_due(cfg, conn, _fake_adapters(fake), NOW)
    assert result is not None and result.ok
    # ZERO network: exactly one call, and it was a dry-run call
    assert fake.calls == [(CLIP_ID, True)]
    record = get_post(conn, CLIP_ID, PLATFORM)
    assert record is not None
    assert record.state == "dry_run"
    assert record.platform_post_id is None


def test_live_success_published_fields(env):
    _seed_clip(env)
    cfg, conn = env["cfg"], env["conn"]
    fake = FakeAdapter()
    post_worker.enqueue(CLIP_ID, PLATFORM, cfg, conn, live=True)
    post_worker.process_due(cfg, conn, _fake_adapters(fake), NOW)
    assert fake.calls == [(CLIP_ID, False)]
    record = get_post(conn, CLIP_ID, PLATFORM)
    assert record is not None
    assert record.state == "published"
    assert record.platform_post_id == "https://example.com/p1"
    assert record.published_at == NOW


def test_published_row_never_reprocessed(env):
    _seed_clip(env)
    cfg, conn = env["cfg"], env["conn"]
    fake = FakeAdapter()
    post_worker.enqueue(CLIP_ID, PLATFORM, cfg, conn, live=True)
    assert post_worker.process_due(cfg, conn, _fake_adapters(fake), NOW) is not None
    assert len(fake.calls) == 1
    # a second run finds nothing due and must not touch the adapter again
    assert post_worker.process_due(cfg, conn, _fake_adapters(fake), LATER) is None
    assert len(fake.calls) == 1


def test_retryable_backoff_then_failed(env):
    _seed_clip(env)
    cfg, conn = env["cfg"], env["conn"]
    assert cfg.posting.max_attempts == 3
    fake = FakeAdapter(
        result=PostResult(ok=False, error="retryable: timeout at upload")
    )
    post_worker.enqueue(CLIP_ID, PLATFORM, cfg, conn)

    # attempt 1 -> pending, attempts=1, backoff 60*2^1=120s
    post_worker.process_due(cfg, conn, _fake_adapters(fake), NOW)
    r = get_post(conn, CLIP_ID, PLATFORM)
    assert r is not None
    assert (r.state, r.attempts) == ("pending", 1)
    assert r.next_attempt_at == "2026-12-03T00:02:00"  # NOW + 120s
    assert "retryable" in (r.last_error or "")

    # not due before the backoff elapses
    assert post_worker.process_due(cfg, conn, _fake_adapters(fake), NOW) is None
    assert len(fake.calls) == 1

    # attempt 2 -> attempts=2, backoff 60*2^2=240s
    t2 = "2026-12-03T00:02:01"
    post_worker.process_due(cfg, conn, _fake_adapters(fake), t2)
    r = get_post(conn, CLIP_ID, PLATFORM)
    assert (r.state, r.attempts) == ("pending", 2)
    assert r.next_attempt_at == "2026-12-03T00:06:01"  # t2 + 240s

    # attempt 3 -> attempts=3 >= max_attempts -> failed, no backoff
    post_worker.process_due(cfg, conn, _fake_adapters(fake), "2026-12-03T00:06:02")
    r = get_post(conn, CLIP_ID, PLATFORM)
    assert (r.state, r.attempts) == ("failed", 3)
    assert r.next_attempt_at is None
    assert len(fake.calls) == 3


def test_blocked_401_stays_blocked_no_reschedule(env):
    _seed_clip(env)
    cfg, conn = env["cfg"], env["conn"]
    fake = FakeAdapter(
        result=PostResult(ok=False, error="blocked: upload HTTP 401 unauthorized")
    )
    post_worker.enqueue(CLIP_ID, PLATFORM, cfg, conn, live=True)
    post_worker.process_due(cfg, conn, _fake_adapters(fake), NOW)
    r = get_post(conn, CLIP_ID, PLATFORM)
    assert r is not None
    assert r.state == "blocked"
    assert r.next_attempt_at is None  # no retry scheduling (m10-7)
    assert "401" in (r.last_error or "")
    # and it stays out of the due queue even far later
    assert post_worker.process_due(cfg, conn, _fake_adapters(fake), LATER) is None


def test_missing_adapter_clean_error(env):
    _seed_clip(env)
    cfg, conn = env["cfg"], env["conn"]
    post_worker.enqueue(CLIP_ID, PLATFORM, cfg, conn)
    with pytest.raises(post_worker.PostWorkerError) as excinfo:
        assert post_worker.process_due(cfg, conn, {}, NOW) is None
    assert "no adapter" in str(excinfo.value)


# ---------------------------------------------------------------------------
# locks — post.lock only, worker.lock NEVER, release on exception
# ---------------------------------------------------------------------------


def test_post_lock_held_clean_refusal(env):
    _seed_clip(env)
    cfg, conn = env["cfg"], env["conn"]
    post_worker.enqueue(CLIP_ID, PLATFORM, cfg, conn)
    with post_worker.post_lock(cfg):
        with pytest.raises(post_worker.PostWorkerError) as excinfo:
            post_worker.process_due(cfg, conn, _fake_adapters(FakeAdapter()), NOW)
    assert "post lock" in str(excinfo.value)


def test_worker_lock_never_acquired_spy(env, monkeypatch):
    _seed_clip(env)
    cfg, conn = env["cfg"], env["conn"]

    def _never() -> object:
        raise AssertionError("M10c posting path must NEVER acquire worker.lock")

    monkeypatch.setattr(worker_mod, "worker_lock", _never)
    post_worker.enqueue(CLIP_ID, PLATFORM, cfg, conn)
    result = post_worker.process_due(cfg, conn, _fake_adapters(FakeAdapter()), NOW)
    assert result is not None and result.ok
    # the worker lock file itself must not even materialise
    assert not (env["data_dir"] / "run" / "worker.lock").exists()


def test_post_lock_released_on_adapter_exception(env):
    _seed_clip(env)
    cfg, conn = env["cfg"], env["conn"]
    # adapter raises raw (unexpected) — the worker must fail closed AND
    # release the lock (a later run must be able to take it)
    exploding = FakeAdapter(exc=RuntimeError("boom"))
    post_worker.enqueue(CLIP_ID, PLATFORM, cfg, conn)
    result = post_worker.process_due(cfg, conn, _fake_adapters(exploding), NOW)
    assert result is not None and not result.ok
    assert "blocked" in (result.error or "")  # fails closed, never re-runs silently
    r = get_post(conn, CLIP_ID, PLATFORM)
    assert r is not None and r.state == "blocked"
    # lock must be free again — reacquisition succeeds (no PostWorkerError)
    with post_worker.post_lock(cfg):
        pass


# ---------------------------------------------------------------------------
# retry / cancel lifecycle
# ---------------------------------------------------------------------------


def test_retry_resets_failed_and_blocked_only(env):
    _seed_clip(env)
    cfg, conn = env["cfg"], env["conn"]
    blocked = FakeAdapter(
        result=PostResult(ok=False, error="blocked: HTTP 401 unauthorized")
    )
    post_worker.enqueue(CLIP_ID, PLATFORM, cfg, conn, live=True)
    post_worker.process_due(cfg, conn, _fake_adapters(blocked), NOW)
    r = get_post(conn, CLIP_ID, PLATFORM)
    assert r is not None and r.state == "blocked"

    retried = post_worker.retry_post(conn, r.id)
    assert (retried.state, retried.attempts) == ("pending", 0)
    assert retried.next_attempt_at is None
    assert retried.last_error is None

    # failed -> pending too
    post_worker.process_due(cfg, conn, _fake_adapters(blocked), LATER)
    failed_id = get_post(conn, CLIP_ID, PLATFORM).id
    retried = post_worker.retry_post(conn, failed_id)
    assert (retried.state, retried.attempts) == ("pending", 0)


def test_retry_published_refused(env):
    _seed_clip(env)
    cfg, conn = env["cfg"], env["conn"]
    post_worker.enqueue(CLIP_ID, PLATFORM, cfg, conn, live=True)
    post_worker.process_due(cfg, conn, _fake_adapters(FakeAdapter()), NOW)
    r = get_post(conn, CLIP_ID, PLATFORM)
    assert r is not None and r.state == "published"
    with pytest.raises(post_worker.PostWorkerError) as excinfo:
        post_worker.retry_post(conn, r.id)
    assert "published" in str(excinfo.value)
    assert "never re-post" in str(excinfo.value)
    # unchanged
    assert get_post(conn, CLIP_ID, PLATFORM).state == "published"


def test_retry_unknown_id_refused(env):
    with pytest.raises(post_worker.PostWorkerError) as excinfo:
        post_worker.retry_post(env["conn"], "nope")
    assert "unknown post id" in str(excinfo.value)


def test_cancel_pending_and_refused_terminals(env):
    _seed_clip(env)
    cfg, conn = env["cfg"], env["conn"]
    post_worker.enqueue(CLIP_ID, PLATFORM, cfg, conn)
    r = get_post(conn, CLIP_ID, PLATFORM)
    assert r is not None and r.state == "pending"
    cancelled = post_worker.cancel_post(conn, r.id)
    assert cancelled.state == "cancelled"

    # a published row is refused (second clip on its own job)
    _seed_clip(env, clip_id="j2-clip01", job_id="j2")
    post_worker.enqueue("j2-clip01", PLATFORM, cfg, conn, live=True)
    post_worker.process_due(cfg, conn, _fake_adapters(FakeAdapter()), NOW)
    pub = get_post(conn, "j2-clip01", PLATFORM)
    with pytest.raises(post_worker.PostWorkerError) as excinfo:
        post_worker.cancel_post(conn, pub.id)
    assert "published" in str(excinfo.value)
    # a cancelled row is refused again (terminal)
    with pytest.raises(post_worker.PostWorkerError):
        post_worker.cancel_post(conn, r.id)


# ---------------------------------------------------------------------------
# scheduled (m10-11 explicit --at) honoured by next_due
# ---------------------------------------------------------------------------


def test_scheduled_not_due_before_at_and_due_after(env):
    _seed_clip(env)
    cfg, conn = env["cfg"], env["conn"]
    at = "2026-12-03T12:00:00"
    record = post_worker.enqueue(CLIP_ID, PLATFORM, cfg, conn, at=at)
    assert record.state == "scheduled"
    assert record.next_attempt_at == at

    fake = FakeAdapter()
    adapters = _fake_adapters(fake)
    # not due before `at`
    assert post_worker.process_due(cfg, conn, adapters, NOW) is None
    assert fake.calls == []
    # due once the clock passes `at`
    past_at = "2026-12-03T18:00:00"
    assert past_at > at
    assert post_worker.process_due(cfg, conn, adapters, past_at) is not None
    assert fake.calls == [(CLIP_ID, True)]
    r = get_post(conn, CLIP_ID, PLATFORM)
    assert r is not None and r.state == "dry_run"


# ---------------------------------------------------------------------------
# CLI (CliRunner + fake adapter)
# ---------------------------------------------------------------------------


@pytest.fixture
def cli_env(env, monkeypatch):
    fake = FakeAdapter()
    monkeypatch.setattr(cli_mod, "get_config", lambda: env["cfg"])

    def _fake_adapter(platform: str, cfg: Config):
        # ONE shared fake for every platform lookup (real adapters differ
        # per platform; the worker only ever calls the row's platform)
        assert platform in cli_mod.POST_PLATFORMS
        return fake

    monkeypatch.setattr(cli_mod, "get_post_adapter", _fake_adapter)
    return {"env": env, "fake": fake}


def test_cli_post_dry_run_default_and_live_warning(cli_env):
    env = cli_env["env"]
    _seed_clip(env)
    CLIP2 = "j2-clip01"
    _seed_clip(env, clip_id=CLIP2, job_id="j2")
    runner = CliRunner()
    result = runner.invoke(cli_mod.app, ["post", CLIP_ID, "--platform", PLATFORM])
    assert result.exit_code == 0
    assert f"queued post {CLIP_ID}:{PLATFORM}" in result.output
    assert "DRY-RUN" in result.output
    # --live must log a LOUD warning naming the clip and platform
    result = runner.invoke(
        cli_mod.app, ["post", CLIP2, "--platform", PLATFORM, "--live"]
    )
    assert result.exit_code == 0
    assert CLIP2 in result.stderr
    assert PLATFORM in result.stderr
    assert "LIVE" in result.stderr


def test_cli_post_unknown_platform_refused(cli_env):
    _seed_clip(cli_env["env"])
    result = CliRunner().invoke(
        cli_mod.app, ["post", CLIP_ID, "--platform", "mastodon"]
    )
    assert result.exit_code != 0
    assert "unknown platform" in result.output
    assert list_posts(cli_env["env"]["conn"], clip_id=CLIP_ID) == []


def test_cli_posts_listing_and_filters(cli_env):
    env = cli_env["env"]
    _seed_clip(env)
    runner = CliRunner()
    assert runner.invoke(cli_mod.app, ["posts"]).output.strip() == "No posts"
    runner.invoke(cli_mod.app, ["post", CLIP_ID])
    listing = runner.invoke(cli_mod.app, ["posts"])
    assert listing.exit_code == 0
    assert f"{CLIP_ID}:{PLATFORM}" in listing.output
    assert "pending" in listing.output
    filtered = runner.invoke(cli_mod.app, ["posts", "--state", "blocked"])
    assert filtered.output.strip() == "No posts (state=blocked)"
    clip_filtered = runner.invoke(cli_mod.app, ["posts", "--clip", "other-clip"])
    assert "No posts" in clip_filtered.output


def test_cli_post_retries_and_cancel_lifecycle(cli_env):
    _seed_clip(cli_env["env"])
    runner = CliRunner()
    assert runner.invoke(cli_mod.app, ["post", CLIP_ID]).exit_code == 0
    post_id = f"{CLIP_ID}:{PLATFORM}"
    retry_published = runner.invoke(cli_mod.app, ["post-retry", "ghost"])
    assert retry_published.exit_code != 0
    assert "unknown post id" in retry_published.output
    cancelled = runner.invoke(cli_mod.app, ["post-cancel", post_id])
    assert cancelled.exit_code == 0
    assert "cancelled" in cancelled.output
    # cancelling again is refused (terminal)
    again = runner.invoke(cli_mod.app, ["post-cancel", post_id])
    assert again.exit_code != 0
    assert "cancelled" in again.output


def test_cli_post_run_processes_due_post_dry_run(cli_env):
    env, fake = cli_env["env"], cli_env["fake"]
    _seed_clip(env)
    runner = CliRunner()
    assert runner.invoke(cli_mod.app, ["post", CLIP_ID]).exit_code == 0
    result = runner.invoke(cli_mod.app, ["post-run"])
    assert result.exit_code == 0
    assert "post ok:" in result.output
    assert fake.calls == [(CLIP_ID, True)]  # dry-run path, zero live calls
    record = get_post(env["conn"], CLIP_ID, PLATFORM)
    assert record is not None and record.state == "dry_run"
    # nothing left due
    again = runner.invoke(cli_mod.app, ["post-run"])
    assert again.exit_code == 0
    assert "No due posts" in again.output


def test_cli_post_run_missing_adapter_fails_cleanly(cli_env, monkeypatch):
    _seed_clip(cli_env["env"])
    # NO adapter registered for the platform at all
    monkeypatch.setattr(cli_mod, "_post_adapters", lambda cfg: {})
    runner = CliRunner()
    result = runner.invoke(
        cli_mod.app, ["post", CLIP_ID, "--platform", "tiktok"]
    )
    assert result.exit_code == 0
    run = runner.invoke(cli_mod.app, ["post-run"])
    assert run.exit_code != 0
    assert "tiktok" in run.output  # clean error names the platform
