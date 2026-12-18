"""video-editor V0 pins (docs/spec/cards/video-editor-2026-12-11.md
§Lanes V0 + §V0 decisions D-V0-1…D-V0-5; loop lane B1).

V0 = the backend core for "create clip from window" + the dedicated
per-clip format mirror:

- SERVICE ``qc_actions.create_clip_from_window`` — the window IS the
  selection (D-V0-1: quickclip semantics, no candidate/scoring); the
  SAME lockstep core force-select uses (clip_plans.json append + clips
  row upsert + deterministic fallback metadata); STRICT 30–180 s gate
  via ``overrides.effective_cut`` (D-V0-2 — a rejected window writes
  NOTHING); ``weighted_score = 0.0`` honest; the plan inherits the
  job's format preset (Q4 rule); provenance rides the EXISTING
  ``forced``/``force_reason`` channel (default "manual window pick").
- MIRRORS (JSON): ``POST /api/ui/jobs/{id}/clip-from-window`` +
  ``POST /api/ui/clips/{id}/format`` (the Q4 ``set_clip_format``
  apply-half, previously only reachable through the layout form).
- ENVELOPE: the clip-rail row carries ``format`` (D-V0-3).

Seeding reuses tests/test_m9g_mutations' fixture tree (same job/clips/
sentences) — the new clip lands as ``jobg-clip03``.

CPU-only: TestClient + sqlite; no pipeline, no GPU, no browser.
"""

# ruff: noqa: F811
from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from clipper import qc_actions
from clipper.adapters import qc as qc_adapters
from clipper.models import ClipPlan
from tests import test_m9g_mutations as m9g
from tests.test_m9g_mutations import C1, C2, JOB

REPO = Path(__file__).resolve().parent.parent

C3 = f"{JOB}-clip03"

# The m9g fixtures, re-hosted under local names (importing them would
# shadow the fixture names in every test signature — ruff F811).
@pytest.fixture
def env(tmp_path: Path, monkeypatch):
    return m9g.env.__wrapped__(tmp_path, monkeypatch)


@pytest.fixture
def client(env):
    with TestClient(env["app"]) as c:
        yield c


def _plans(env_env: dict) -> dict[str, ClipPlan]:
    art = qc_adapters.read_clip_plans(env_env["data"] / "jobs" / JOB)
    return {p.clip_id: p for p in art.plans}


def _clip_row(env_env: dict, clip_id: str) -> ClipPlan | None:
    conn = sqlite3.connect(str(env_env["data"] / "clipper.db"))
    try:
        row = conn.execute(
            "SELECT plan_json FROM clips WHERE clip_id = ?", (clip_id,)
        ).fetchone()
        return ClipPlan.model_validate_json(row[0]) if row else None
    finally:
        conn.close()


def _service_conn(env_env: dict):
    return env_env["db"].get_connection()


# ---------------------------------------------------------------------------
# 1. Service — the happy path (D-V0-1: window IS the selection)
# ---------------------------------------------------------------------------


def test_window_clip_happy_path(env):  # noqa: ANN001
    conn = _service_conn(env)
    plan = qc_actions.create_clip_from_window(
        JOB, 30.0, 62.0, None, env["cfg"], conn
    )
    assert plan.clip_id == C3  # next free slot after clip01/clip02
    # D-V0-1 provenance: the EXISTING forced channel, default reason.
    assert plan.forced is True
    assert plan.force_reason == "manual window pick"
    # Honest score: the window was never scored (quick-mode parity).
    assert plan.weighted_score == 0.0
    # Same draft shape as force-select / the generation stage.
    assert plan.layout.value == "center_crop"
    assert plan.crop_path == []
    assert plan.status == "pending_qc"
    # Deterministic fallback metadata over the WINDOW transcript only.
    assert plan.title.startswith("Here is the hook sentence.")
    # MQ-2 RE-AIM (metadata-quality card §1.1 D-MQ2-5): the fallback now
    # always ships 3-6 deterministic hashtags, niche token first.
    assert plan.hashtags[0] == "#science"  # the seeded job's niche
    assert 3 <= len(plan.hashtags) <= 6
    # Q4 rule: the plan inherits the JOB's format preset.
    assert plan.format.value == "tiktok"
    # Lockstep persistence: artifact + clips row, other clips untouched.
    plans = _plans(env)
    assert set(plans) == {C1, C2, C3}
    assert plans[C3] == plan
    assert _clip_row(env, C3) == plan
    assert _clip_row(env, C1).start == 30.0  # C1/C2 byte-untouched


def test_window_clip_custom_reason(env):  # noqa: ANN001
    conn = _service_conn(env)
    plan = qc_actions.create_clip_from_window(
        JOB, 30.0, 62.0, "picked on the timeline", env["cfg"], conn
    )
    assert plan.force_reason == "picked on the timeline"


def test_window_clip_inherits_job_format(env):  # noqa: ANN001
    conn = _service_conn(env)
    conn.execute("UPDATE jobs SET format = 'square' WHERE job_id = ?", (JOB,))
    conn.commit()
    plan = qc_actions.create_clip_from_window(
        JOB, 30.0, 62.0, None, env["cfg"], conn
    )
    assert plan.format.value == "square"


# ---------------------------------------------------------------------------
# 2. Service — the gate is STRICT (D-V0-2) and a rejection writes NOTHING
# ---------------------------------------------------------------------------


# CF-1 re-aim (D-CF-1-6, 2026-12-18): the fence is DEAD — only the
# inverted + negative-start rejections survive; a 20 s or 200 s window
# CREATES (covered by tests/test_clipflow_cf1_2026_12_18.py).
@pytest.mark.parametrize(
    "start,end,needle",
    [
        (62.0, 30.0, "inverted cut"),
        (-5.0, 40.0, ">= 0"),        # a timeline window never clamps
    ],
)
def test_window_clip_invalid_writes_nothing(env, start, end, needle):  # noqa: ANN001
    conn = _service_conn(env)
    with pytest.raises(qc_actions.QCActionsError) as excinfo:
        qc_actions.create_clip_from_window(
            JOB, start, end, None, env["cfg"], conn
        )
    assert needle in str(excinfo.value)
    # force-select discipline: a rejected cut writes NOTHING.
    assert set(_plans(env)) == {C1, C2}
    assert _clip_row(env, C3) is None


def test_window_clip_unknown_job(env):  # noqa: ANN001
    conn = _service_conn(env)
    with pytest.raises(qc_actions.QCActionsError) as excinfo:
        qc_actions.create_clip_from_window(
            "no-such-job", 30.0, 62.0, None, env["cfg"], conn
        )
    assert str(excinfo.value).startswith("unknown job")


def test_window_clip_missing_sentences(env):  # noqa: ANN001
    # A job with no sentences.json (the metadata input) refuses cleanly —
    # same concrete error family as force-select.
    fresh = env["db"].create_job("jobnosent", "/tmp/x.mp4", "client", "tech")
    assert fresh
    conn = _service_conn(env)
    with pytest.raises(qc_actions.QCActionsError):
        qc_actions.create_clip_from_window(
            "jobnosent", 30.0, 62.0, None, env["cfg"], conn
        )


# ---------------------------------------------------------------------------
# 3. Mirror — POST /api/ui/jobs/{id}/clip-from-window
# ---------------------------------------------------------------------------


def test_mirror_window_clip_happy(env, client):  # noqa: ANN001
    r = client.post(
        f"/api/ui/jobs/{JOB}/clip-from-window",
        json={"start": 30.0, "end": 62.0},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert C3 in body["message"]
    assert body["redirect"] == f"/jobs/{JOB}"
    assert C3 in _plans(env)


def test_mirror_window_clip_reason(env, client):  # noqa: ANN001
    r = client.post(
        f"/api/ui/jobs/{JOB}/clip-from-window",
        json={"start": 30.0, "end": 62.0, "reason": "the good part"},
    )
    assert r.status_code == 200
    assert _plans(env)[C3].force_reason == "the good part"


def test_mirror_window_clip_missing_bounds(env, client):  # noqa: ANN001
    r = client.post(
        f"/api/ui/jobs/{JOB}/clip-from-window", json={"start": 30.0}
    )
    assert r.status_code == 422
    assert "start" in r.json()["error"] and "end" in r.json()["error"]


def test_mirror_window_clip_junk_number(env, client):  # noqa: ANN001
    r = client.post(
        f"/api/ui/jobs/{JOB}/clip-from-window",
        json={"start": "abc", "end": 62.0},
    )
    assert r.status_code == 422
    assert "start must be a number" in r.json()["error"]


def test_mirror_window_clip_short_window_creates_cf1(env, client):  # noqa: ANN001
    # CF-1 re-aim (D-CF-1-6, was test_mirror_window_clip_gate_verbatim):
    # a 20 s window is a VALID clip through the mirror.
    r = client.post(
        f"/api/ui/jobs/{JOB}/clip-from-window",
        json={"start": 30.0, "end": 50.0},
    )
    assert r.status_code == 200, r.text
    assert C3 in _plans(env)
    assert set(_plans(env)) == {C1, C2, C3}


def test_mirror_window_clip_unknown_job_404(env, client):  # noqa: ANN001
    r = client.post(
        "/api/ui/jobs/no-such-job/clip-from-window",
        json={"start": 30.0, "end": 62.0},
    )
    assert r.status_code == 404
    assert r.json()["error"].startswith("unknown job")


# ---------------------------------------------------------------------------
# 4. Mirror — POST /api/ui/clips/{id}/format (D-V0-3: the Q4 apply-half,
#    previously only reachable through the layout form)
# ---------------------------------------------------------------------------


def test_mirror_clip_format_happy(env, client):  # noqa: ANN001
    r = client.post(f"/api/ui/clips/{C1}/format", json={"format": "square"})
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert "square" in body["message"]
    assert body["redirect"] == f"/clips/{C1}"
    # Both persistence surfaces moved together (apply-half discipline).
    assert _plans(env)[C1].format.value == "square"
    assert _clip_row(env, C1).format.value == "square"
    # The other clip is untouched.
    assert _plans(env)[C2].format.value == "tiktok"


def test_mirror_clip_format_unknown_422(env, client):  # noqa: ANN001
    r = client.post(f"/api/ui/clips/{C1}/format", json={"format": "4k"})
    assert r.status_code == 422
    assert "unknown format" in r.json()["error"]


def test_mirror_clip_format_missing_422(env, client):  # noqa: ANN001
    r = client.post(f"/api/ui/clips/{C1}/format", json={})
    assert r.status_code == 422
    assert "format" in r.json()["error"]


def test_mirror_clip_format_unknown_clip_404(env, client):  # noqa: ANN001
    r = client.post(
        "/api/ui/clips/ghost-clip/format", json={"format": "square"}
    )
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# 5. Envelope — the clip-rail row carries the per-clip format (D-V0-3)
# ---------------------------------------------------------------------------


def test_job_envelope_carries_clip_format(env, client):  # noqa: ANN001
    r = client.get(f"/api/ui/jobs/{JOB}")
    assert r.status_code == 200
    clips = {c["clip_id"]: c for c in r.json()["clips"]}
    assert clips[C1]["format"] == "tiktok"
