"""G4 pins (manual-crop card `docs/spec/cards/manual-crop-2026-12-13.md`
§G4) — the mirror + service lane.

CPU-only: the m9g fixture tree (same seed as the R2 parity pins), FastAPI
TestClient, no GPU, no ffmpeg, no browser. Covers the G4 lane per the
card §G4 lane verdicts:

  1. set — JSON body persists the window list (clip_plans.json AND the
     clips row), answers the success shape, and enqueues the durable
     rerender task (relayout=False per G2 verdict 2).
  2. validation — overlap / unsorted / out-of-bounds / duration-bound
     violations answer 422 with the ManualCropError text VERBATIM and
     write NOTHING (byte-identical plan).
  3. body shape — non-numeric fields / unknown keys → concrete 422s.
  4. clear — `{"clear": true}` AND `{"windows": []}` both reset to
     `None` (back to AI, the reset path) and enqueue like a set.
  5. replace — a second set REPLACES the window list (never merges).
  6. dedupe honesty — a pre-queued rerender task turns the task clause
     into "already queued" at 200, never a 409 after a saved write.
  7. unknown clip → 404 before any validation.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests import test_m9g_mutations as m9g
from tests.test_m9g_mutations import C1, JOB, _clip_row

REPO = Path(__file__).resolve().parent.parent  # noqa: F841 — repo root anchor

_URL = f"/api/ui/clips/{C1}/manual-crop"


@pytest.fixture
def env(tmp_path: Path, monkeypatch):
    # m9g's env is a plain-return fixture; delegate rather than import
    # (an import would shadow the fixture name in test signatures —
    # the R2 pins' pattern).
    return m9g.env.__wrapped__(tmp_path, monkeypatch)


@pytest.fixture
def client(env):
    with TestClient(env["app"]) as c:
        yield c


def _w(start: float, end: float, cx: float = 0.5, cy: float = 0.5) -> dict:
    return {"start_s": start, "end_s": end, "center_x": cx, "center_y": cy}


def _queued_rerender(env, clip_id: str) -> dict | None:
    for task in env["db"].list_tasks(statuses=("queued", "running")):
        if task["kind"] == "rerender" and task["clip_id"] == clip_id:
            return task
    return None


# ---------------------------------------------------------------------------
# 1. set — persist + success shape + task enqueue
# ---------------------------------------------------------------------------


def test_manual_crop_set_persists_and_enqueues(env, client):  # noqa: ANN001
    r = client.post(_URL, json={"windows": [_w(0.0, 32.0, cx=0.9)]})
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert "1 window" in body["message"]
    assert "re-render queued" in body["message"]
    assert body["redirect"] == f"/clips/{C1}"
    # BOTH stores carry the window list (artifact + clips row twins)
    plan_row = _clip_row(env, C1)["plan"]
    assert plan_row.manual_crop is not None
    assert len(plan_row.manual_crop.windows) == 1
    assert plan_row.manual_crop.windows[0].center_x == 0.9
    plan_art = m9g._plans(env)[C1]
    assert plan_art.manual_crop is not None
    assert plan_art.manual_crop.windows[0].end_s == 32.0
    # the durable rerender task rides the EXISTING Q6 lane
    task = _queued_rerender(env, C1)
    assert task is not None, "manual-crop commit must enqueue a rerender"
    assert task["job_id"] == JOB
    payload = json.loads(task["payload"])
    # G4 verdict 5 / G2 verdict 2: a manual crop NEVER relayouts
    assert payload == {"relayout": False, "cpu_render": False}


# ---------------------------------------------------------------------------
# 2. validation — verbatim 422s, nothing written
# ---------------------------------------------------------------------------


def test_overlap_is_422_verbatim_and_nothing_written(env, client):  # noqa: ANN001
    r = client.post(
        _URL, json={"windows": [_w(0.0, 20.0), _w(10.0, 32.0)]}
    )
    assert r.status_code == 422
    err = r.json()["error"]
    assert "overlap" in err  # ManualCropError text verbatim
    assert "never silently resolved" in err
    # rejected edit leaves both stores byte-identical (verdict 1)
    assert _clip_row(env, C1)["plan"].manual_crop is None
    assert m9g._plans(env)[C1].manual_crop is None
    assert _queued_rerender(env, C1) is None


def test_unsorted_is_422_verbatim(env, client):  # noqa: ANN001
    r = client.post(_URL, json={"windows": [_w(10.0, 20.0), _w(0.0, 5.0)]})
    assert r.status_code == 422
    assert "sorted by start_s" in r.json()["error"]
    assert _clip_row(env, C1)["plan"].manual_crop is None


def test_center_out_of_bounds_is_422_verbatim(env, client):  # noqa: ANN001
    r = client.post(_URL, json={"windows": [_w(0.0, 10.0, cx=1.5)]})
    assert r.status_code == 422
    assert "center_x must be in 0..1" in r.json()["error"]


def test_negative_start_is_422_verbatim(env, client):  # noqa: ANN001
    r = client.post(_URL, json={"windows": [_w(-1.0, 10.0)]})
    assert r.status_code == 422
    assert "start_s must be >= 0" in r.json()["error"]


def test_window_past_clip_duration_is_422_verbatim(env, client):  # noqa: ANN001
    # C1 = 30.0–62.0 → effective-cut duration 32 s (verdict 2 bound)
    r = client.post(_URL, json={"windows": [_w(0.0, 40.0)]})
    assert r.status_code == 422
    err = r.json()["error"]
    assert "exceeds the clip duration" in err
    assert _clip_row(env, C1)["plan"].manual_crop is None


# ---------------------------------------------------------------------------
# 3. body shape — concrete coercion errors (verdict 3)
# ---------------------------------------------------------------------------


def test_non_numeric_field_is_422_concrete(env, client):  # noqa: ANN001
    r = client.post(_URL, json={"windows": [{"start_s": "abc", "end_s": 5.0,
                                             "center_x": 0.5, "center_y": 0.5}]})
    assert r.status_code == 422
    assert "start_s must be a number" in r.json()["error"]
    # a JSON bool is NOT a number either
    r2 = client.post(_URL, json={"windows": [{"start_s": True, "end_s": 5.0,
                                              "center_x": 0.5, "center_y": 0.5}]})
    assert r2.status_code == 422
    assert "start_s must be a number" in r2.json()["error"]


def test_unknown_window_key_is_422_concrete(env, client):  # noqa: ANN001
    r = client.post(
        _URL, json={"windows": [{**_w(0.0, 5.0), "center_z": 0.5}]}
    )
    assert r.status_code == 422
    # extra="forbid" discipline: a typo'd field refuses, never drops
    assert "unexpected field(s)" in r.json()["error"]
    assert "center_z" in r.json()["error"]
    assert _clip_row(env, C1)["plan"].manual_crop is None


def test_windows_must_be_a_list(env, client):  # noqa: ANN001
    r = client.post(_URL, json={"windows": "0-10"})
    assert r.status_code == 422
    assert "`windows` must be a list" in r.json()["error"]


# ---------------------------------------------------------------------------
# 4. clear semantics — verdict 1/3 (None is THE reset representation)
# ---------------------------------------------------------------------------


def test_clear_flag_resets_to_ai(env, client):  # noqa: ANN001
    r = client.post(_URL, json={"windows": [_w(0.0, 32.0)]})
    assert r.status_code == 200
    r2 = client.post(_URL, json={"clear": True})
    assert r2.status_code == 200
    assert "cleared" in r2.json()["message"]
    assert "back to the AI crop" in r2.json()["message"]
    # the set above already queued a task → the honest dedupe clause
    assert "re-render" in r2.json()["message"]
    assert _clip_row(env, C1)["plan"].manual_crop is None
    assert m9g._plans(env)[C1].manual_crop is None
    # clear also enqueues (a manual render leaves the mezzanine stale)
    assert _queued_rerender(env, C1) is not None


def test_empty_windows_list_is_the_same_clear(env, client):  # noqa: ANN001
    client.post(_URL, json={"windows": [_w(0.0, 32.0)]})
    r = client.post(_URL, json={"windows": []})
    assert r.status_code == 200
    assert "cleared" in r.json()["message"]
    assert _clip_row(env, C1)["plan"].manual_crop is None


def test_clear_wins_when_both_sent(env, client):  # noqa: ANN001
    r = client.post(_URL, json={"windows": [_w(0.0, 32.0)], "clear": True})
    assert r.status_code == 200
    assert "cleared" in r.json()["message"]
    assert _clip_row(env, C1)["plan"].manual_crop is None


# ---------------------------------------------------------------------------
# 5. replace — a second set REPLACES, never merges
# ---------------------------------------------------------------------------


def test_second_set_replaces_the_window_list(env, client):  # noqa: ANN001
    client.post(_URL, json={"windows": [_w(0.0, 10.0, cx=0.2)]})
    r = client.post(_URL, json={"windows": [_w(0.0, 32.0, cx=0.8)]})
    assert r.status_code == 200
    plan = _clip_row(env, C1)["plan"]
    assert len(plan.manual_crop.windows) == 1
    assert plan.manual_crop.windows[0].center_x == 0.8


# ---------------------------------------------------------------------------
# 6. dedupe honesty — verdict 6
# ---------------------------------------------------------------------------


def test_already_queued_rerender_is_honest_200_not_409(env, client):  # noqa: ANN001
    pre = client.post(f"/api/ui/clips/{C1}/rerender")
    assert pre.status_code == 200
    r = client.post(_URL, json={"windows": [_w(0.0, 32.0)]})
    # the crop IS saved — a 409 here would misreport the write
    assert r.status_code == 200
    assert "re-render already queued" in r.json()["message"]
    assert _clip_row(env, C1)["plan"].manual_crop is not None


# ---------------------------------------------------------------------------
# 7. unknown clip → 404 before any validation (verdict 4)
# ---------------------------------------------------------------------------


def test_unknown_clip_is_404(env, client):  # noqa: ANN001
    r = client.post("/api/ui/clips/ghost-clip/manual-crop",
                    json={"windows": [{"start_s": 99.0, "end_s": 1.0,
                                       "center_x": 9.0, "center_y": -3.0}]})
    assert r.status_code == 404
    assert r.json()["error"].startswith("unknown")
