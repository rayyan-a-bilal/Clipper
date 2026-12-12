"""O1 — post-to-all + individual control (card
docs/spec/cards/social-posting-2026-12-10.md, lane O1 / loop lane C3).

Decisions pinned here (D-O1-1…4, recorded in the card BEFORE code):

- ``POST /api/ui/clips/{id}/post-all`` — ONE delegation-only bulk
  shared half (``posts.enqueue_all_post``): per platform it delegates
  to the UNCHANGED ``post_worker.enqueue`` + ``process_due``;
  eligibility is checked ONCE up front (clip-level ⇒ one 422, zero
  rows — never N identical errors); response = per-platform
  ``{platform, status: queued|skipped|error, message, record}``.
- UNIQUE guard ⇒ re-clicks are SKIPS, not failures: existing
  ``published``/``dry_run`` rows report ``skipped``; other live states
  report ``skipped`` naming the remedy; ``cancelled``/absent ⇒ enqueue.
- Bulk LIVE = the SAME two-step, fails CLOSED before any row.
- Additive ``format`` + ``format_warning`` on the posting envelope —
  pure ``posting.format_warning`` warns for ``landscape`` ONLY (the
  Y2 lesson: YouTube files a 16:9 upload as a regular video even on
  the shorts platform); every other format is ``None`` (zero-is-valid).

CPU-only throughout (TestClient + FakeAdapter, no network).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from clipper import db, posting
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
JOB = "job-o1"
C_OK = f"{JOB}-clip01"
C_BAD = f"{JOB}-clip02"      # no export final → ineligible
ALL_PLATFORMS = posts_lane.POST_PLATFORMS
UI_SRC = Path(__file__).resolve().parents[1] / "src" / "clipper" / "web" / "ui" / "src"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_WEB_AUTH", raising=False)


class FakeAdapter:
    """Same stand-in as the m10d/R4 suites — records every publish call."""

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


def _seed_clip(env, clip_id: str, status: str = "approved", final: bool = True,
               fmt: str = "tiktok"):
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
        hashtags=["#science"],
        status=status,
        format=fmt,  # type: ignore[arg-type]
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


def _post_rows(env, clip_id: str = C_OK) -> list[dict]:
    rows = env["conn"].execute(
        "SELECT platform, state, dry_run FROM posts WHERE clip_id = ? "
        "ORDER BY platform",
        (clip_id,),
    ).fetchall()
    return [dict(r) for r in rows]


# ---------------------------------------------------------------------------
# D-O1-4 — the pure format warning (landscape ONLY, zero-is-valid)
# ---------------------------------------------------------------------------


def test_format_warning_landscape_only():
    warn = posting.format_warning("landscape")
    assert warn is not None
    assert "regular video" in warn  # the Y2 lesson, in user language
    for fmt in ("tiktok", "square", "portrait45", None, "", "bogus"):
        assert posting.format_warning(fmt) is None


def test_posting_envelope_carries_format_and_warning(env):
    _seed_clip(env, C_OK, fmt="tiktok")
    body = env["client"].get(f"/api/ui/clips/{C_OK}/posting").json()
    assert body["format"] == "tiktok"
    assert body["format_warning"] is None  # zero-is-valid: no fake warning

    _seed_clip(env, f"{JOB}-clip09", fmt="landscape")
    body2 = env["client"].get(f"/api/ui/clips/{JOB}-clip09/posting").json()
    assert body2["format"] == "landscape"
    assert body2["format_warning"] is not None


# ---------------------------------------------------------------------------
# D-O1-1 — bulk dry-run: N outbox records, every platform, ZERO live calls
# ---------------------------------------------------------------------------


def test_post_all_dry_run_enqueues_every_platform(env):
    _seed_clip(env, C_OK)
    r = env["client"].post(f"/api/ui/clips/{C_OK}/post-all")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["live"] is False
    assert [item["platform"] for item in body["results"]] == list(ALL_PLATFORMS)
    assert all(item["status"] == "queued" for item in body["results"])
    assert all(item["record"] is not None for item in body["results"])
    # N outbox records — one per platform, all DRY-RUN (m10-3 default)
    rows = _post_rows(env)
    assert {row["platform"] for row in rows} == set(ALL_PLATFORMS)
    assert all(row["state"] == "dry_run" and row["dry_run"] == 1 for row in rows)
    # ZERO live calls — every adapter saw dry_run=True
    assert len(env["fake"].calls) == len(ALL_PLATFORMS)
    assert all(dry is True for (_, _, dry) in env["fake"].calls)
    assert "queued" in body["summary"]


# ---------------------------------------------------------------------------
# D-O1-2 — UNIQUE guard: re-clicks are skips, not failures
# ---------------------------------------------------------------------------


def test_post_all_reclick_skips_everything(env):
    _seed_clip(env, C_OK)
    first = env["client"].post(f"/api/ui/clips/{C_OK}/post-all")
    assert first.status_code == 200
    assert all(i["status"] == "queued" for i in first.json()["results"])
    second = env["client"].post(f"/api/ui/clips/{C_OK}/post-all")
    assert second.status_code == 200  # re-click is a SAFE no-op, not an error
    body = second.json()
    assert all(i["status"] == "skipped" for i in body["results"])
    assert all("never re-posted" in i["message"] for i in body["results"])
    # no new rows, no new adapter calls
    assert len(_post_rows(env)) == len(ALL_PLATFORMS)
    assert len(env["fake"].calls) == len(ALL_PLATFORMS)


def test_post_all_mixed_existing_row_skips_only_that_platform(env):
    _seed_clip(env, C_OK)
    # A published row on ONE platform (the posts table is the authority).
    env["client"].post(
        f"/api/ui/clips/{C_OK}/post", data={"platform": "youtube_shorts", "live": ""},
    )
    conn = env["conn"]
    rec = db.get_post(conn, C_OK, "youtube_shorts")
    rec.state = "published"
    db.upsert_post(conn, rec)
    calls_before = len(env["fake"].calls)

    r = env["client"].post(f"/api/ui/clips/{C_OK}/post-all")
    assert r.status_code == 200
    body = r.json()
    by_platform = {i["platform"]: i for i in body["results"]}
    assert by_platform["youtube_shorts"]["status"] == "skipped"
    assert "published" in by_platform["youtube_shorts"]["message"]
    for p in ALL_PLATFORMS:
        if p != "youtube_shorts":
            assert by_platform[p]["status"] == "queued", p
    # the published platform was never re-processed
    assert len(env["fake"].calls) == calls_before + len(ALL_PLATFORMS) - 1


def test_post_all_live_state_skips_with_remedy(env):
    _seed_clip(env, C_OK)
    env["client"].post(
        f"/api/ui/clips/{C_OK}/post", data={"platform": "tiktok", "live": ""},
    )
    conn = env["conn"]
    rec = db.get_post(conn, C_OK, "tiktok")
    rec.state = "failed"
    db.upsert_post(conn, rec)
    r = env["client"].post(f"/api/ui/clips/{C_OK}/post-all")
    body = r.json()
    by_platform = {i["platform"]: i for i in body["results"]}
    assert by_platform["tiktok"]["status"] == "skipped"
    # the remedy is NAMED — retry for failed, cancel to free the slot
    assert "post-retry" in by_platform["tiktok"]["message"] or \
        "retry" in by_platform["tiktok"]["message"]


# ---------------------------------------------------------------------------
# D-O1-3 — bulk LIVE = the SAME two-step, fails CLOSED; confirmed = live rows
# ---------------------------------------------------------------------------


def test_post_all_live_without_confirmation_422_zero_rows(env):
    _seed_clip(env, C_OK)
    r = env["client"].post(
        f"/api/ui/clips/{C_OK}/post-all", data={"live": "1"},
    )
    assert r.status_code == 422
    assert "confirmation" in r.json()["error"]
    assert _post_rows(env) == []  # fails CLOSED — nothing written anywhere
    assert env["fake"].calls == []


def test_post_all_live_with_confirmation_publishes_dry_false(env):
    _seed_clip(env, C_OK)
    r = env["client"].post(
        f"/api/ui/clips/{C_OK}/post-all",
        data={"live": "1", "live_confirm": C_OK},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["live"] is True
    assert all(i["status"] == "queued" for i in body["results"])
    rows = _post_rows(env)
    assert len(rows) == len(ALL_PLATFORMS)
    assert all(row["dry_run"] == 0 for row in rows)
    # every adapter call was LIVE (the FakeAdapter closes them instantly)
    assert len(env["fake"].calls) == len(ALL_PLATFORMS)
    assert all(dry is False for (_, _, dry) in env["fake"].calls)


# ---------------------------------------------------------------------------
# whole-call failures: ineligible (ONE 422, zero rows) + unknown clip (404)
# ---------------------------------------------------------------------------


def test_post_all_ineligible_422_zero_rows(env):
    _seed_clip(env, C_BAD, final=False)
    r = env["client"].post(f"/api/ui/clips/{C_BAD}/post-all")
    assert r.status_code == 422
    assert "not eligible" in r.json()["error"]
    assert _post_rows(env, C_BAD) == []
    assert env["fake"].calls == []


def test_post_all_unknown_clip_404(env):
    r = env["client"].post(f"/api/ui/clips/{JOB}-nope/post-all")
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# frontend contract pins (the SPA carries the bulk action additively —
# the individual per-platform controls stay untouched)
# ---------------------------------------------------------------------------


def test_posting_sheet_carries_bulk_action_and_warning():
    src = (UI_SRC / "pages" / "ClipPostingPage.tsx").read_text(encoding="utf-8")
    assert "/post-all" in src                      # the bulk mirror
    assert "format_warning" in src                 # the warning renders
    # every /clips/ literal must sit under the JSON mirror prefix — a
    # bare classic-route literal is forbidden (scanner-trap discipline)
    assert "/clips/" not in src.replace("/api/ui/clips/", "")
    api = (UI_SRC / "lib" / "api.ts").read_text(encoding="utf-8")
    assert "UiPostAllResult" in api
    assert "format_warning" in api
