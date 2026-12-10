"""M10x — export-final path data-root bug fix (docs/spec/m10.md m10-12).

Found in the Y2 live-proof preflight (2026-12-10; NO live post made —
user directive): `EXPORT_FINAL_PATH_FMT` was the stale relative
`data/exports/...` from before the 2026-12-08 storage migration, so
eligibility (absolute `cfg.resolved_data_dir`) passed while the payload
pointed at a nonexistent path → every live post blocked on
"media file missing".

Pinned here:
- `build_payload(..., exports_root=...)` → ABSOLUTE media_path; the
  legacy relative form survives when root is None (contract preserved)
- `post_worker.enqueue` stores the ABSOLUTE path in the PostRecord
  payload (the end-to-end regression: eligibility and payload now agree)
- `is_eligible`'s missing-final reason names the REAL expected path
"""

from __future__ import annotations

import pytest

from clipper import post_worker, posting
from clipper.config import Config, PathsConfig
from clipper.db import Database
from clipper.models import ClipPlan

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
    Database(cfg)
    conn = Database(cfg).get_connection()
    yield {"cfg": cfg, "data_dir": data_dir, "conn": conn}
    conn.close()


def _plan() -> ClipPlan:
    return ClipPlan(
        clip_id=CLIP_ID,
        job_id=JOB_ID,
        start=0.0,
        end=20.0,
        layout="center_crop",
        crop_path=[],
        weighted_score=8.0,
        title="T",
        hook_overlay="Hook",
        description="D",
        hashtags=["#a"],
        status="exported",
    )


def _seed_clip(env) -> None:
    conn = env["conn"]
    ts = "2026-12-10T00:00:00"
    conn.execute(
        "INSERT OR IGNORE INTO jobs (job_id, source_path, client, niche, "
        "state, created_at, updated_at) VALUES (?,?,?,?,?,?,?)",
        (JOB_ID, "in/src.mp4", "c", "n", "done", ts, ts),
    )
    conn.execute(
        "INSERT OR IGNORE INTO clips (clip_id, job_id, plan_json, status, "
        "created_at, updated_at) VALUES (?,?,?,?,?,?)",
        (CLIP_ID, JOB_ID, _plan().model_dump_json(), "exported", ts, ts),
    )
    final = (
        env["data_dir"] / "exports" / JOB_ID / CLIP_ID / "final.mp4"
    )
    final.parent.mkdir(parents=True, exist_ok=True)
    final.write_bytes(b"x")
    conn.commit()


# ---------------------------------------------------------------------------
# pure layer
# ---------------------------------------------------------------------------


def test_build_payload_absolute_with_exports_root(tmp_path):
    p = posting.build_payload(
        _plan(), "youtube_shorts", None, None, exports_root=tmp_path
    )
    assert p.media_path == str(
        tmp_path / "exports" / JOB_ID / CLIP_ID / "final.mp4"
    )


def test_build_payload_legacy_relative_without_root():
    # exports_root=None keeps the pre-m10-12 contract byte-identical.
    p = posting.build_payload(_plan(), "youtube_shorts", None, None)
    assert p.media_path == "data/exports/j1/j1-clip01/final.mp4"


def test_is_eligible_reason_names_the_real_path(tmp_path):
    from clipper.models import Job

    job = Job(
        job_id=JOB_ID,
        source_path="s",
        client="c",
        niche="n",
        state="done",
        stages={},
    )
    eligible, reasons = posting.is_eligible(
        _plan(), job, False, exports_root=tmp_path
    )
    assert not eligible
    assert any(
        str(tmp_path / "exports" / JOB_ID / CLIP_ID / "final.mp4") in r
        for r in reasons
    ), reasons


# ---------------------------------------------------------------------------
# end-to-end regression: enqueue stores the ABSOLUTE payload path
# ---------------------------------------------------------------------------


def test_enqueue_payload_media_path_is_absolute(env):
    _seed_clip(env)
    record = post_worker.enqueue(
        CLIP_ID, PLATFORM, env["cfg"], env["conn"], live=False
    )
    expected = str(env["data_dir"] / "exports" / JOB_ID / CLIP_ID / "final.mp4")
    assert record.payload.media_path == expected
    assert record.payload.media_path.startswith(str(env["data_dir"]))
