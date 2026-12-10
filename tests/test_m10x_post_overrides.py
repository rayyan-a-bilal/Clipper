"""M10x — per-post title/description overrides at enqueue (2026-12-10).

Live-proof gap: M4 candidate metadata can carry transcript-junk
titles; the first live YouTube post shipped with one. The fix is
per-enqueue overrides through the EXISTING pure precedence channel
(`PostingOverrides` > cfg > ClipPlan — m10-10), wired into
`post_worker.enqueue` + `clipper post --title/--description`.

CPU-only, zero network: temp DB via the m10c fixture pattern.
"""

import pytest
from typer.testing import CliRunner

from clipper import post_worker
from clipper.config import Config, PathsConfig
from clipper.db import Database, get_post
from clipper.models import ClipPlan

NOW = "2026-12-10T00:00:00"
JOB_ID = "j1"
CLIP_ID = "j1-clip01"
PLATFORM = "youtube_shorts"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)


@pytest.fixture
def env(tmp_path):
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    cfg = Config(paths=PathsConfig(data_dir=str(data_dir)))
    conn = Database(cfg).get_connection()
    conn.execute(
        "INSERT OR IGNORE INTO jobs (job_id, source_path, client, niche, "
        "state, created_at, updated_at) VALUES (?,?,?,?,?,?,?)",
        (JOB_ID, "in/src.mp4", "c", "n", "done", NOW, NOW),
    )
    plan = ClipPlan(
        clip_id=CLIP_ID,
        job_id=JOB_ID,
        start=0.0,
        end=20.0,
        layout="center_crop",
        crop_path=[],
        weighted_score=8.0,
        title="hello team the hell are you wearing I",  # transcript junk
        hook_overlay="Hook",
        description="more junk",
        hashtags=["#a"],
        status="exported",
    )
    conn.execute(
        "INSERT INTO clips (clip_id, job_id, plan_json, status, "
        "created_at, updated_at) VALUES (?,?,?,?,?,?)",
        (CLIP_ID, JOB_ID, plan.model_dump_json(), "exported", NOW, NOW),
    )
    final = data_dir / "exports" / JOB_ID / CLIP_ID / "final.mp4"
    final.parent.mkdir(parents=True, exist_ok=True)
    final.write_bytes(b"mov\0")
    conn.commit()
    yield {"cfg": cfg, "conn": conn}
    conn.close()


def test_enqueue_title_description_override_replaces_plan_metadata(env):
    record = post_worker.enqueue(
        CLIP_ID, PLATFORM, env["cfg"], env["conn"],
        title="Avengers: Doomsday — Post-Credits Scene",
        description="The full post-credits sequence, in order.",
    )
    assert record.payload.title == "Avengers: Doomsday — Post-Credits Scene"
    assert record.payload.description == (
        "The full post-credits sequence, in order."
    )
    # untouched fields keep the plan-metadata precedence (m10-1)
    assert record.payload.hashtags == ["#a"]
    assert record.payload.privacy == "private"  # m10-10 hard default


def test_enqueue_without_overrides_keeps_plan_metadata(env):
    record = post_worker.enqueue(CLIP_ID, PLATFORM, env["cfg"], env["conn"])
    assert record.payload.title == "hello team the hell are you wearing I"
    assert record.payload.description == "more junk"


def test_cli_post_passes_title_and_description(env):
    runner = CliRunner()
    # point the CLI at the temp config the same way other CLI tests do
    import clipper.cli as cli

    cfg = env["cfg"]

    def _fake_get_config():
        return cfg

    orig = cli.get_config
    cli.get_config = _fake_get_config
    try:
        result = runner.invoke(
            cli.app,
            [
                "post", CLIP_ID,
                "--platform", PLATFORM,
                "--title", "Real Title",
                "--description", "Real description",
            ],
        )
    finally:
        cli.get_config = orig
    assert result.exit_code == 0, result.output
    stored = get_post(env["conn"], CLIP_ID, PLATFORM)
    assert stored is not None
    assert stored.payload.title == "Real Title"
    assert stored.payload.description == "Real description"

