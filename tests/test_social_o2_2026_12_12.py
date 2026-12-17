"""O2 — outbox design pass (card
docs/spec/cards/social-posting-2026-12-10.md, lane O2 / loop lane C4).

Decisions pinned here (D-O2-1…4, recorded in the card BEFORE code):

- **D-O2-2 — title/description override fields**: the enqueue mirrors
  carry optional ``title``/``description`` through the UNCHANGED m10-13
  ``post_worker.enqueue`` → ``PostingOverrides`` channel. Empty or
  whitespace-only ⇒ ``None`` = no override (the resolved M4 metadata
  stands). BOTH the individual (``/post``) and the bulk (``/post-all``)
  enqueue accept them; bulk applies the same overrides to every
  platform it enqueues. No new pure surface.
- **D-O2-3 — outbox density**: ``#/posts`` headline carries real counts
  (``N posts · K pending``, hidden when empty — zero-is-valid);
  published rows link out via ``platform_post_id`` (the adapter's
  ``result.post_url``) ONLY when present and http(s).
- **D-O2-4 — exactly one primary per page**: the posting sheet keeps
  ONE accent-filled primary (the individual dry-run); the bulk
  dry-run demotes to the secondary style. Behavior untouched.

CPU-only throughout (TestClient + FakeAdapter, no network).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from clipper import db
from clipper.config import Config, PathsConfig
from clipper.db import Database
from clipper.models import CaptionOverrides, ClipPlan, StylePreset
from clipper.web import create_app
from clipper.web import posts as posts_lane

try:
    from fastapi.testclient import TestClient
except ImportError:  # pragma: no cover
    TestClient = None

if TestClient is None:  # pragma: no cover
    pytest.skip("fastapi testclient missing", allow_module_level=True)

NOW = "2026-12-12T00:00:00"
JOB = "job-o2"
C_OK = f"{JOB}-clip01"
ALL_PLATFORMS = posts_lane.POST_PLATFORMS
UI_SRC = Path(__file__).resolve().parents[1] / "src" / "clipper" / "web" / "ui" / "src"
PLAN_TITLE = "hello team the hell are you wearing I"  # transcript junk (m10-13)
PLAN_DESC = "more junk"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_WEB_AUTH", raising=False)


class FakeAdapter:
    """Same stand-in as the m10d/O1 suites — records every publish call."""

    def __init__(self):
        self.calls: list[tuple[str, str, bool]] = []

    def name(self) -> str:
        return "fake"

    def publish(self, payload, dry_run):
        self.calls.append((payload.clip_id, payload.platform, dry_run))
        from clipper.models import PostResult

        return PostResult(ok=True, post_url=None, posted_at=NOW)


def _make_assets(assets) -> None:
    p = Path(assets)
    (p / "fonts").mkdir(parents=True)
    (p / "fonts" / "inventory.json").write_text(
        json.dumps({"schema_version": 1, "fonts": []}), encoding="utf-8"
    )
    (p / "styles").mkdir()
    (p / "styles" / "default.json").write_text(
        StylePreset(
            schema_version=1, id="default", label="Default",
            caption=CaptionOverrides(size=80), layout=None,
        ).model_dump_json()
    )
    (p / "safe_zones.json").write_text(json.dumps({}))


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
    client = TestClient(app, base_url="http://test")
    yield {"cfg": cfg, "data": data, "conn": conn, "client": client, "fake": fake}
    conn.close()


def _seed_clip(env, clip_id: str = C_OK, status: str = "approved") -> None:
    conn = env["conn"]
    plan = ClipPlan(
        clip_id=clip_id,
        job_id=JOB,
        start=0.0,
        end=20.0,
        layout="center_crop",
        crop_path=[],
        weighted_score=8.0,
        title=PLAN_TITLE,
        hook_overlay="The hook line",
        description=PLAN_DESC,
        hashtags=["#science"],
        status=status,
        format="tiktok",  # type: ignore[arg-type]
    )
    conn.execute(
        "INSERT INTO clips (clip_id, job_id, plan_json, status, "
        "created_at, updated_at) VALUES (?,?,?,?,?,?)",
        (clip_id, JOB, plan.model_dump_json(), status, NOW, NOW),
    )
    final_path = env["data"] / "exports" / JOB / clip_id / "final.mp4"
    final_path.parent.mkdir(parents=True, exist_ok=True)
    final_path.write_bytes(b"mov\x00BYTES")
    conn.commit()


def _payload(env, clip_id: str, platform: str):
    record = db.get_post(env["conn"], clip_id, platform)
    assert record is not None, f"no post row for ({clip_id}, {platform})"
    return record.payload


# ---------------------------------------------------------------------------
# D-O2-2 — the individual enqueue mirror carries the m10-13 overrides
# ---------------------------------------------------------------------------


def test_post_mirror_carries_title_description_override(env):
    _seed_clip(env)
    r = env["client"].post(
        f"/api/ui/clips/{C_OK}/post",
        data={
            "platform": "youtube_shorts",
            "title": "Avengers: Doomsday — Post-Credits Scene",
            "description": "The full post-credits sequence, in order.",
        },
    )
    assert r.status_code == 200, r.text
    payload = _payload(env, C_OK, "youtube_shorts")
    assert payload.title == "Avengers: Doomsday — Post-Credits Scene"
    assert payload.description == "The full post-credits sequence, in order."
    # untouched fields keep the plan-metadata precedence (m10-1) + the
    # m10-10 hard default — the override touches ONLY its two fields.
    assert payload.hashtags == ["#science"]
    assert payload.privacy == "private"


def test_post_mirror_blank_override_is_noop(env):
    _seed_clip(env)
    r = env["client"].post(
        f"/api/ui/clips/{C_OK}/post",
        data={"platform": "youtube_shorts", "title": "   ", "description": ""},
    )
    assert r.status_code == 200, r.text
    payload = _payload(env, C_OK, "youtube_shorts")
    assert payload.title == PLAN_TITLE  # whitespace-only ⇒ NO override
    assert payload.description == PLAN_DESC


def test_post_mirror_overrides_survive_the_live_gate(env):
    """The overrides ride the SAME request as the two-step LIVE confirm —
    they never weaken it (LIVE without the typed id still fails CLOSED,
    and with it the row carries the overrides)."""
    _seed_clip(env)
    # no confirm ⇒ 422, zero rows (m10-3 untouched by D-O2-2)
    r = env["client"].post(
        f"/api/ui/clips/{C_OK}/post",
        data={"platform": "youtube_shorts", "live": "1", "title": "Real"},
    )
    assert r.status_code == 422
    assert db.get_post(env["conn"], C_OK, "youtube_shorts") is None
    # with the confirm ⇒ the row carries the override
    r2 = env["client"].post(
        f"/api/ui/clips/{C_OK}/post",
        data={
            "platform": "youtube_shorts",
            "live": "1",
            "live_confirm": C_OK,
            "title": "Real Title",
        },
    )
    assert r2.status_code == 200, r2.text
    assert _payload(env, C_OK, "youtube_shorts").title == "Real Title"


# ---------------------------------------------------------------------------
# D-O2-2 — the bulk enqueue mirror carries the SAME overrides everywhere
# ---------------------------------------------------------------------------


def test_post_all_carries_overrides_to_every_platform(env):
    _seed_clip(env)
    r = env["client"].post(
        f"/api/ui/clips/{C_OK}/post-all",
        data={"title": "One title for all", "description": "One description."},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    queued = [x for x in body["results"] if x["status"] == "queued"]
    assert len(queued) == len(ALL_PLATFORMS)
    for platform in ALL_PLATFORMS:
        payload = _payload(env, C_OK, platform)
        assert payload.title == "One title for all", platform
        assert payload.description == "One description.", platform


def test_post_all_without_overrides_keeps_metadata(env):
    _seed_clip(env)
    r = env["client"].post(f"/api/ui/clips/{C_OK}/post-all")
    assert r.status_code == 200, r.text
    for platform in ALL_PLATFORMS:
        assert _payload(env, C_OK, platform).title == PLAN_TITLE, platform


# ---------------------------------------------------------------------------
# D-O2-3 / D-O2-4 — frontend contract pins (source-level, the O1 pattern)
# ---------------------------------------------------------------------------


def _src(name: str) -> str:
    return (UI_SRC / "pages" / name).read_text(encoding="utf-8")


def test_posts_page_headline_counts_and_external_link():
    src = _src("PostsPage.tsx")
    # D-O2-3: the headline carries real counts; hidden when empty
    assert "pending" in src
    assert "posts" in src
    # the count line is gated on a non-empty outbox (zero-is-valid)
    assert "records.length === 0" in src or "records.length > 0" in src
    # D-O2-3: published rows link out via platform_post_id (http(s) only)
    assert "platform_post_id" in src
    assert "ExternalLink" in src
    assert 'rel="noopener noreferrer"' in src


def test_posting_sheet_has_one_primary_and_override_fields():
    src = _src("ClipPostingPage.tsx")
    # D-O2-4: exactly ONE accent-filled primary on the sheet.
    # SP-11 AMENDMENT (D-SP11-1/D-SP11-3): the primary is now the
    # GlassButton variant="primary" — one per sheet, same intent.
    assert src.count('variant="primary"') == 1, (
        "the posting sheet must keep exactly one primary button (D-O2-4)"
    )
    # D-O2-2: the override fields exist and ride BOTH enqueue bodies
    assert 'data-role="override-title"' in src
    assert 'data-role="override-description"' in src
    assert src.count("overrideTitle") >= 2  # individual + bulk bodies
    assert src.count("overrideDesc") >= 2


def test_posting_sheet_placeholders_come_from_the_payload():
    """Empty field = 'use the metadata' — the placeholders show the
    resolved payload values so the choice is visible (D-O2-2)."""
    src = _src("ClipPostingPage.tsx")
    assert "env.payload.title" in src
    assert "env.payload.description" in src
