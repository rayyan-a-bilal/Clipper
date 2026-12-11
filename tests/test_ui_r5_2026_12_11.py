"""ui-react card R5 pins (docs/spec/cards/ui-react-2026-12-10.md).

CPU-only, TestClient. R5 = the LAST parity lane: the three mutation
families R2/R3/R4 deliberately deferred — metadata regen, preview frame,
batch apply (two-phase) + one-step undo — now mirrored under /api/ui/*
so the SPA fully covers the classic surface.

Discipline (same as R2): the mirrors call the SAME cores
(``qc_edits.regenerate_metadata`` / ``rerender.preview_frame`` /
``qc_edits.batch_preview`` / ``batch_apply`` / ``undo_qc``) and reuse the
SAME form-value coercion helpers (``mutations._caption_from_data`` /
``_layout_from_data``) — the JSON body is flattened to the classic form
dict first, so validation text is byte-identical. Error JSON comes from
the R2 dispatcher (404/409/422).

Seeding reuses tests/test_m9g_mutations' fixture tree (same job, clips,
registry, render artifacts) — parity compares the SAME data.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from clipper.config import Config
from clipper.web import create_app
from tests import test_m9g_mutations as m9g
from tests.test_m9g_mutations import C1, C2, JOB, _plans, _undo_snapshot_path

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture
def env(tmp_path: Path, monkeypatch):
    # m9g's env is a plain-return fixture; delegate rather than import
    # (an import would shadow the fixture name in test signatures).
    return m9g.env.__wrapped__(tmp_path, monkeypatch)


@pytest.fixture
def client(env):
    with TestClient(env["app"]) as c:
        yield c


# ---------------------------------------------------------------------------
# 1. metadata regen mirror
# ---------------------------------------------------------------------------


def test_metadata_regen_mirror(env, client):  # noqa: ANN001
    r = client.post(f"/api/ui/clips/{C1}/metadata/regen", json={})
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert "metadata" in body["message"].lower()
    # fallback wording (m9-6) rides in the message when the LLM failed
    assert "fallback" in body["message"].lower() or "regenerated" in body["message"]


def test_metadata_regen_unknown_clip_404(env, client):  # noqa: ANN001
    r = client.post(f"/api/ui/clips/{JOB}-nope/metadata/regen", json={})
    assert r.status_code == 404
    assert "error" in r.json()


# ---------------------------------------------------------------------------
# 2. preview frame mirror
# ---------------------------------------------------------------------------


def test_preview_mirror_verbatim_core_error(env, client):  # noqa: ANN001
    # The m9g seed's mezzanine stub is not a burnable mp4 — the mirror must
    # surface the CORE's failure text VERBATIM (the classic route does the
    # same; the burn path itself is pinned by the m9e/m7 suites, never by
    # the web suite — CPU-only). Success-path parity = same function call.
    r = client.post(f"/api/ui/clips/{C1}/preview", json={"at": 5})
    assert r.status_code == 422
    assert "preview frame burn" in r.json()["error"]


def test_preview_mirror_requires_at(env, client):  # noqa: ANN001
    r = client.post(f"/api/ui/clips/{C1}/preview", json={})
    assert r.status_code == 422
    assert "preview needs `at`" in r.json()["error"]


def test_preview_mirror_unknown_clip_404_before_422(env, client):  # noqa: ANN001
    # 404 wins even when the body is invalid — the classic order
    r = client.post(f"/api/ui/clips/{JOB}-nope/preview", json={})
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# 3. batch apply — PHASE 1 diff (zero state change)
# ---------------------------------------------------------------------------


def test_batch_diff_mirror_zero_state_change(env, client):  # noqa: ANN001
    before = _plans(env)
    r = client.post(
        f"/api/ui/jobs/{JOB}/batch-apply",
        json={"clip_ids": [C1], "caption": {"size": 80}},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    diff = body["diff"]
    assert diff["job_id"] == JOB
    assert len(diff["clips"]) == 1
    cap = diff["clips"][0]["caption"]["size"]
    assert cap["changed"] is True
    assert cap["before"] == 70
    assert cap["after"] == 80
    # zero state change: plans byte-identical, no snapshot (m9-13)
    assert _plans(env) == before
    assert not _undo_snapshot_path(env).exists()


def test_batch_diff_rejects_invalid_knob_verbatim(env, client):  # noqa: ANN001
    r = client.post(
        f"/api/ui/jobs/{JOB}/batch-apply",
        json={"clip_ids": [C1], "caption": {"size": 10}},
    )
    assert r.status_code == 422
    assert "caption knob rejected" in r.json()["error"]


def test_batch_diff_requires_selection(env, client):  # noqa: ANN001
    r = client.post(f"/api/ui/jobs/{JOB}/batch-apply", json={"clip_ids": []})
    assert r.status_code == 422
    assert "no clips selected" in r.json()["error"]


def test_batch_diff_unknown_job_404(env, client):  # noqa: ANN001
    r = client.post(
        f"/api/ui/jobs/{JOB}-nope/batch-apply",
        json={"clip_ids": [C1], "caption": {"size": 80}},
    )
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# 4. batch apply — PHASE 2 confirm + one-step undo
# ---------------------------------------------------------------------------


def test_batch_confirm_requires_explicit(env, client):  # noqa: ANN001
    r = client.post(
        f"/api/ui/jobs/{JOB}/batch-apply/confirm",
        json={"clip_ids": [C1], "caption": {"size": 96}},
    )
    assert r.status_code == 422
    assert "explicit confirm" in r.json()["error"]
    assert _plans(env)[C1].caption_overrides.size == 70
    assert not _undo_snapshot_path(env).exists()


def test_batch_apply_then_undo_round_trip(env, client):  # noqa: ANN001
    before = _plans(env)
    r = client.post(
        f"/api/ui/jobs/{JOB}/batch-apply/confirm",
        json={"clip_ids": [C1, C2], "caption": {"size": 96}, "confirm": True},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert "2 clip(s)" in body["message"]
    assert body["redirect"] == f"/jobs/{JOB}"
    after = _plans(env)
    assert after[C1].caption_overrides.size == 96
    assert after[C2].caption_overrides.size == 96
    assert _undo_snapshot_path(env).exists()

    # ONE-STEP undo restores the exact before-state, then conflicts (409)
    u = client.post(f"/api/ui/jobs/{JOB}/undo", json={})
    assert u.status_code == 200
    assert "undone" in u.json()["message"].lower()
    assert _plans(env) == before
    assert not _undo_snapshot_path(env).exists()
    again = client.post(f"/api/ui/jobs/{JOB}/undo", json={})
    assert again.status_code == 409
    assert "no pending QC edit" in again.json()["error"]


def test_batch_invalid_after_writes_nothing(env, client):  # noqa: ANN001
    before = _plans(env)
    r = client.post(
        f"/api/ui/jobs/{JOB}/batch-apply/confirm",
        json={"clip_ids": [C1], "caption": {"size": 10}, "confirm": True},
    )
    assert r.status_code == 422
    assert _plans(env) == before
    assert not _undo_snapshot_path(env).exists()


# ---------------------------------------------------------------------------
# 5. auth posture inherited
# ---------------------------------------------------------------------------


def test_r5_mirrors_require_auth(tmp_path, monkeypatch):  # noqa: ANN001
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_WEB_AUTH", raising=False)
    monkeypatch.setenv("CLIPPER_WEB_AUTH", "1")
    cfg = Config()
    cfg.web.auth = True
    with TestClient(create_app(cfg)) as c:
        for path in (
            f"/api/ui/clips/{C1}/metadata/regen",
            f"/api/ui/clips/{C1}/preview",
            f"/api/ui/jobs/{JOB}/batch-apply",
            f"/api/ui/jobs/{JOB}/batch-apply/confirm",
            f"/api/ui/jobs/{JOB}/undo",
        ):
            assert c.post(path, json={}).status_code == 401, path


# ---------------------------------------------------------------------------
# 6. dist freshness (an R5 string survives minification)
# ---------------------------------------------------------------------------


def test_committed_bundle_is_r5_fresh():
    assets = list((REPO / "src/clipper/web/ui/dist/assets").glob("*.js"))
    assert assets, "committed dist bundle missing"
    blob = "".join(p.read_text(errors="ignore") for p in assets)
    for needle in ("Batch apply", "undo snapshot", "Regen metadata"):
        assert needle in blob, f"dist is stale — missing {needle!r}"
