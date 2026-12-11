"""ui-react card R2 pins (docs/spec/cards/ui-react-2026-12-10.md).

CPU-only, TestClient — no browser, no Node, no GPU. R2 = job detail +
QC + mutations parity. Pins:

  1. GET /api/ui/jobs/{id} — the job-detail envelope the SPA page
     consumes (head + stages + clip rail + registry + gate/styles/fonts).
     Reuses the SAME routes.py helpers as the Jinja page — these tests
     pin the envelope SHAPE, the Jinja suite pins the page.
  2. ?light=1 — the polling twin (head + stages only; no registry/rail
     rebuild on the 2.5 s poll — the B3 discipline carried to JSON).
  3. JSON mutation mirrors under /api/ui/* — same service cores, same
     validation text as the HTMX routes (VERBATIM parity pinned), same
     status codes (404 unknown / 409 lock+dedupe / 422 validation),
     JSON error body {"error": text} instead of a flash fragment.
  4. The legacy HTMX routes keep their fragment contract (regression —
     the new dispatcher must not leak JSON into the Jinja surface).
  5. Auth posture inherited: unauthenticated /api/ui POST → 401.
  6. The COMMITTED dist/ is R2-fresh (a visible R2 string survives
     minification — the card's dist-freshness decision, R1 pattern).

Seeding reuses tests/test_m9g_mutations' fixture tree (same job, clips,
registry, render artifacts, asset tree) so parity is compared against
the SAME data both surfaces serve.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from clipper.config import Config
from clipper.web import create_app
from clipper.worker import worker_lock
from tests import test_m9g_mutations as m9g
from tests.test_m9g_mutations import C1, C2, CAND_GATED, JOB, _clip_row

REPO = Path(__file__).resolve().parent.parent


# The m9g fixtures, re-hosted under local names (importing them would
# shadow the fixture names in every test signature — ruff F811).
@pytest.fixture
def env(tmp_path: Path, monkeypatch):
    # m9g's env is a plain-return fixture; delegate rather than import
    # (an import would shadow the fixture name in test signatures).
    return m9g.env.__wrapped__(tmp_path, monkeypatch)


@pytest.fixture
def client(env):
    # m9g's client is a generator fixture — drive it ourselves instead
    # of importing it (same shadowing reason).
    with TestClient(env["app"]) as c:
        yield c


# ---------------------------------------------------------------------------
# 1/2. GET /api/ui/jobs/{id} — full + light
# ---------------------------------------------------------------------------


def test_job_detail_envelope(env, client):  # noqa: ANN001
    r = client.get(f"/api/ui/jobs/{JOB}")
    assert r.status_code == 200
    body = r.json()
    assert body["schema_version"] == 1
    job = body["job"]
    assert job["job_id"] == JOB
    assert job["state"] == "awaiting_qc"
    assert job["title"]  # decorated (pretty title or id prefix)
    # stages: coarse rows with fine states (same shape as the page)
    assert body["stages"], "stage rows missing"
    names = {s["name"] for s in body["stages"]}
    assert {"prep", "transcribe", "render"} <= names
    # clip rail: both clips, C1 rendered (final.mp4 exists in the seed)
    clips = {c["clip_id"]: c for c in body["clips"]}
    assert set(clips) == {C1, C2}
    assert clips[C1]["status"] == "pending_qc"
    assert clips[C1]["rendered"] is True
    assert clips[C1]["video_url"] == f"/media/jobs/{JOB}/clips/{C1}/final.mp4"
    assert clips[C2]["rendered"] is False
    # current override layers ride along (edit-form prefill parity)
    assert clips[C1]["caption_overrides"]["size"] == 70
    assert clips[C1]["style_id"] == "compact"
    # registry available (candidates+selection on disk in the seed)
    assert body["registry"]["available"] is True
    assert {row["cand_id"] for row in body["registry"]["rows"]} == {
        CAND_GATED,
        f"{JOB}-cand01",
    }
    # gate + picker inventories (settings parity)
    assert "weighted" in body["gate"] and "weights" in body["gate"]
    assert body["asr"]["beam_size"] >= 1
    assert {"id", "label"} <= set(body["styles"][0])
    assert isinstance(body["fonts"], list)
    assert "tiktok" in body["safe_zone_names"]
    assert body["worker_busy"] is False


def test_job_detail_light_is_head_only(env, client):  # noqa: ANN001
    r = client.get(f"/api/ui/jobs/{JOB}?light=1")
    assert r.status_code == 200
    body = r.json()
    assert body["light"] is True
    assert body["job"]["job_id"] == JOB
    assert body["stages"]
    for heavy in ("clips", "registry", "gate", "styles", "fonts"):
        assert heavy not in body, f"light payload must not carry {heavy}"


def test_job_detail_unknown_is_404(env, client):  # noqa: ANN001
    assert client.get("/api/ui/jobs/does-not-exist").status_code == 404


# ---------------------------------------------------------------------------
# 3. JSON mutation mirrors — success + error parity with the HTMX routes
# ---------------------------------------------------------------------------


def _fragment_text(html: str) -> str:
    """The toast text the SPA's postApi extracts from a JSON error body
    must equal what hxflash.js shows for the legacy fragment."""
    import re
    from html import unescape

    m = re.search(r"<p[^>]*>(.*?)</p>", html, re.S)
    return unescape(m.group(1)).strip() if m else ""


def test_approve_json_mirror_round_trip(env, client):  # noqa: ANN001
    r = client.post(f"/api/ui/clips/{C1}/approve")
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["message"] == "approved"
    assert _clip_row(env, C1)["status"] == "approved"
    # reject mirror
    r2 = client.post(f"/api/ui/clips/{C2}/reject")
    assert r2.status_code == 200
    assert _clip_row(env, C2)["status"] == "rejected"


def test_unknown_clip_json_404_text_matches_htmx(env, client):  # noqa: ANN001
    json_r = client.post("/api/ui/clips/ghost-clip/approve")
    htmx_r = client.post("/clips/ghost-clip/approve")
    assert json_r.status_code == htmx_r.status_code == 404
    assert json_r.json()["error"] == _fragment_text(htmx_r.text)
    assert json_r.json()["error"].startswith("unknown")


def test_trim_validation_parity_verbatim(env, client):  # noqa: ANN001
    # missing end — same concrete text on BOTH surfaces
    json_r = client.post(f"/api/ui/clips/{C1}/trim", data={"start": "30"})
    htmx_r = client.post(f"/clips/{C1}/trim", data={"start": "30"})
    assert json_r.status_code == htmx_r.status_code == 422
    assert json_r.json()["error"] == _fragment_text(htmx_r.text)
    # out-of-gate trim — the CutError text surfaces VERBATIM (no clamping)
    json_r = client.post(
        f"/api/ui/clips/{C1}/trim", data={"start": "30", "end": "31"}
    )
    htmx_r = client.post(
        f"/clips/{C1}/trim", data={"start": "30", "end": "31"}
    )
    assert json_r.status_code == htmx_r.status_code == 422
    assert json_r.json()["error"] == _fragment_text(htmx_r.text)


def test_caption_mirror_saves_knob(env, client):  # noqa: ANN001
    r = client.post(
        f"/api/ui/clips/{C1}/caption",
        data={"size": "90", "font": "", "enabled": "true"},
    )
    assert r.status_code == 200
    assert r.json()["ok"] is True
    plan = _clip_row(env, C1)["plan"]
    assert plan.caption_overrides is not None
    assert plan.caption_overrides.size == 90
    assert plan.caption_overrides.enabled is True


def test_layout_mirror_style_and_knobs(env, client):  # noqa: ANN001
    r = client.post(
        f"/api/ui/clips/{C1}/layout",
        data={
            "style": "compact",
            "font": "Montserrat ExtraBold",
            "score_threshold": "0.55",
            "face_follow_enabled": "true",
        },
    )
    assert r.status_code == 200
    plan = _clip_row(env, C1)["plan"]
    assert plan.style_id == "compact"
    assert plan.caption_overrides is not None
    assert plan.caption_overrides.font == "Montserrat ExtraBold"
    assert plan.layout_overrides is not None
    assert plan.layout_overrides.score_threshold == 0.55
    assert plan.layout_overrides.face_follow_enabled is True


def test_rerender_mirror_enqueues_and_dedupes(env, client):  # noqa: ANN001
    db = env["db"]
    r = client.post(f"/api/ui/clips/{C1}/rerender", data={"relayout": "true"})
    assert r.status_code == 200
    assert r.json()["ok"] is True
    assert db.has_queued_task("rerender", clip_id=C1)
    # dedupe: a second enqueue of the same clip is 409 JSON (Q6 contract)
    r2 = client.post(f"/api/ui/clips/{C1}/rerender")
    assert r2.status_code == 409
    assert "already queued" in r2.json()["error"].lower()


def test_delete_clip_json_mirror(env, client):  # noqa: ANN001
    r = client.post(f"/api/ui/clips/{C2}/delete")
    assert r.status_code == 200
    assert r.json()["ok"] is True
    assert r.json()["redirect"] == f"/jobs/{JOB}"
    # The DB row + artifact dir are gone (service contract). The rail row
    # itself persists as status "NEW" — the classic job page renders the
    # SAME thing (its rail reads clip_plans.json, unfiltered); parity by
    # design, not a JSON-lane wart.
    import sqlite3

    conn = sqlite3.connect(str(env["data"] / "clipper.db"))
    try:
        row = conn.execute(
            "SELECT 1 FROM clips WHERE clip_id = ?", (C2,)
        ).fetchone()
    finally:
        conn.close()
    assert row is None
    assert not (env["data"] / "jobs" / JOB / "clips" / C2).exists()
    # The sibling clip is untouched.
    body = client.get(f"/api/ui/jobs/{JOB}").json()
    assert any(c["clip_id"] == C1 for c in body["clips"])


def test_delete_job_json_mirror(env, client):  # noqa: ANN001
    r = client.post(f"/api/ui/jobs/{JOB}/delete")
    assert r.status_code == 200
    assert r.json()["ok"] is True
    assert client.get(f"/api/ui/jobs/{JOB}").status_code == 404


def test_force_select_json_mirror(env, client):  # noqa: ANN001
    r = client.post(
        f"/api/ui/jobs/{JOB}/force-select/{CAND_GATED}",
        data={"reason": "user pick"},
    )
    assert r.status_code == 200
    assert r.json()["ok"] is True
    body = client.get(f"/api/ui/jobs/{JOB}").json()
    forced = [c for c in body["clips"] if c["forced"]]
    assert len(forced) == 1
    assert forced[0]["force_reason"] == "user pick"


def test_worker_lock_conflict_is_409_json(env, client):  # noqa: ANN001
    with worker_lock(env["cfg"]) as _lock:
        r = client.post(f"/api/ui/clips/{C1}/approve")
    assert r.status_code == 409
    assert "error" in r.json()


# ---------------------------------------------------------------------------
# 4. Legacy HTMX routes keep their contract (dispatcher must not leak)
# ---------------------------------------------------------------------------


def test_legacy_htmx_contract_unchanged(env, client):  # noqa: ANN001
    r = client.post(f"/clips/{C1}/approve")
    assert r.status_code == 200
    assert r.headers.get("HX-Redirect") == f"/clips/{C1}"
    bad = client.post(f"/clips/{C1}/trim", data={"start": "x"})
    assert bad.status_code == 422
    assert bad.headers.get("HX-Retarget") == "#flash"
    assert "<p" in bad.text  # fragment, not JSON


# ---------------------------------------------------------------------------
# 5. Auth posture inherited
# ---------------------------------------------------------------------------


def test_api_ui_post_requires_auth(tmp_path, monkeypatch):  # noqa: ANN001
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_WEB_AUTH", raising=False)
    monkeypatch.setenv("CLIPPER_WEB_AUTH", "1")
    cfg = Config()
    cfg.web.auth = True
    with TestClient(create_app(cfg)) as c:
        r = c.post(f"/api/ui/clips/{C1}/approve")
        assert r.status_code == 401


# ---------------------------------------------------------------------------
# 6. dist freshness (R2 string survives minification)
# ---------------------------------------------------------------------------


def test_dist_contains_r2_page():
    dist = REPO / "src" / "clipper" / "web" / "ui" / "dist" / "assets"
    assert dist.is_dir(), "ui bundle not built — npm run build"
    blobs = "".join(p.read_text(encoding="utf-8", errors="ignore")
                    for p in dist.glob("*.js"))
    assert "make clip" in blobs
