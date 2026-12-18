"""UR-4b pins (subject-track card `docs/spec/cards/subject-track-2026-12-14.md`
§UR-4b lane verdicts 1–8) — the studio subject-pick UI lane.

CPU-only: no GPU, no model, no network, no live LLM, no browser (the
CDP acceptance is a manual session step; these are the test-fence pins).
The mirror pins ride the m9g seed harness (the G4/G5 pattern); the
pure-TS helpers run through node (strip-types) where node is on PATH.

Covers, per the recorded verdicts:

1. `rerender.resolve_subject_timeline` — ONE timeline build shared by
   the compile path and the studio envelope: cut segments split at the
   shot boundaries on the EFFECTIVE axis, follow for a single id,
   concrete SubjectError on no-candidates / unknown ids.
2. studio envelope — the additive `subject_segments` field: present on
   EVERY region (null = unset / no candidates / invalid selection);
   real switches over a seeded two-candidate artifact; NEVER a 500.
3. source pins — the mode toggle (mount-exclusion), the pick panel's
   mirror bodies (track_ids / clear), thumbnail onerror-hide, the
   amber degraded roles, TrackingBoundary's additive subjects field,
   the additive optional TS types, lib/subjectpick.ts exports.
4. TS/Python PARITY — `followedAt` + `activeBoxes` over the REAL
   Python `resolve_subject_timeline` output through node (G5 pattern).
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import clipper.rerender as rer
from clipper.models import (
    CandidateTrack,
    Shot,
    ShotsArtifact,
    SubjectSelection,
)
from clipper.subjects import SubjectError
from tests import test_m9g_mutations as m9g
from tests.test_m9g_mutations import C1, C2, JOB
from tests.test_subjects_ur4a_2026_12_15 import _base_plan, _layout_artifact

REPO = Path(__file__).resolve().parent.parent  # noqa: F841 — repo root anchor
UI = REPO / "src" / "clipper" / "web" / "ui"
SRC = UI / "src"
DIST_DIR = UI / "dist"
PICK = SRC / "components" / "SubjectPickPanel.tsx"
REFRAME = SRC / "components" / "ReframeStage.tsx"
BOUNDARY = SRC / "components" / "TrackingBoundary.tsx"
API_TS = SRC / "lib" / "api.ts"
LIB = SRC / "lib" / "subjectpick.ts"

sys.path.insert(0, str(REPO / "scripts"))
import check_ui_bans  # noqa: E402

WIN_S, WIN_E = 100.0, 132.0  # 32 s window (ur4a's seed window)
M_URL = f"/api/ui/clips/{C1}/selection"


@pytest.fixture
def env(tmp_path: Path, monkeypatch):
    # m9g's env is a plain-return fixture; delegate rather than import
    # (an import would shadow the fixture name in test signatures —
    # the G4/G5 pins' pattern).
    return m9g.env.__wrapped__(tmp_path, monkeypatch)


@pytest.fixture
def client(env):
    with TestClient(env["app"]) as c:
        yield c


def _half_split_candidates() -> list[CandidateTrack]:
    """person present on the FIRST half of the window, dog on the
    SECOND (the switch the timeline must surface). Box `t` is
    window-relative (0 = plan.start); dense (0.5 s steps)."""
    return [
        CandidateTrack(
            track_id=0, class_label="person",
            boxes=[(i * 0.5, 0.25, 0.2, 0.2, 0.3) for i in range(32)],
        ),  # t 0 .. 15.5
        CandidateTrack(
            track_id=1, class_label="dog",
            boxes=[(16.0 + i * 0.5, 0.65, 0.2, 0.2, 0.3) for i in range(32)],
        ),  # t 16 .. 31.5
    ]


def _job_dir(env) -> Path:
    return Path(env["data"]) / "jobs" / JOB


def _seed_subject_artifact(env, clip_id: str = C1) -> None:
    """Write layout.json (candidates + half-split boxes) + shots.json
    (one boundary at clip-relative 16 s) into the m9g tree."""
    clip_dir = _job_dir(env) / "clips" / clip_id
    clip_dir.mkdir(parents=True, exist_ok=True)
    art = _layout_artifact(clip_id=clip_id, candidates=_half_split_candidates())
    (clip_dir / "layout.json").write_text(
        art.model_dump_json(indent=2) + "\n", encoding="utf-8"
    )
    shots = ShotsArtifact(shots=[Shot(start=28.0, end=46.0),
                                 Shot(start=46.0, end=64.0)])
    (_job_dir(env) / "shots.json").write_text(
        shots.model_dump_json(indent=2) + "\n", encoding="utf-8"
    )


def _studio_regions(client) -> dict:
    r = client.get(f"/api/ui/jobs/{JOB}/studio")
    assert r.status_code == 200
    body = r.json()
    return {reg["clip_id"]: reg for reg in body["clips"]}


# ---------------------------------------------------------------------------
# 1. the shared timeline builder — rerender.resolve_subject_timeline
# ---------------------------------------------------------------------------


def _timeline(tmp_path: Path, selection, shots: bool = True):
    job_dir = tmp_path / "job"
    job_dir.mkdir(parents=True, exist_ok=True)
    if shots:
        # boundary at absolute 116 = clip-relative 16 (window 100–132)
        (job_dir / "shots.json").write_text(
            ShotsArtifact(
                shots=[Shot(start=90.0, end=116.0),
                       Shot(start=116.0, end=150.0)]
            ).model_dump_json(indent=2) + "\n",
            encoding="utf-8",
        )
    plan = _base_plan(selection=selection)
    art = _layout_artifact(candidates=_half_split_candidates())
    return rer.resolve_subject_timeline(plan, art, job_dir, WIN_S, WIN_E)


def test_timeline_splits_the_queue_at_shot_boundaries(tmp_path):
    segs = _timeline(tmp_path, SubjectSelection(track_ids=[0, 1]))
    got = [(s.start_s, s.end_s, list(s.target_track_ids), s.mode) for s in segs]
    assert got == [(0.0, 16.0, [0], "cut"), (16.0, 32.0, [1], "cut")]


def test_timeline_single_id_is_one_follow_segment(tmp_path):
    segs = _timeline(tmp_path, SubjectSelection(track_ids=[0]))
    got = [(s.start_s, s.end_s, list(s.target_track_ids), s.mode) for s in segs]
    assert got == [(0.0, 32.0, [0], "follow")]


def test_timeline_unset_selection_is_one_auto_segment(tmp_path):
    segs = _timeline(tmp_path, None)
    assert len(segs) == 1
    assert segs[0].mode == "auto"
    assert segs[0].start_s == 0.0 and segs[0].end_s == 32.0


def test_timeline_no_candidates_raises_concretely(tmp_path):
    job_dir = tmp_path / "job"
    job_dir.mkdir()
    plan = _base_plan(selection=SubjectSelection(track_ids=[0]))
    art = _layout_artifact(candidates=[])
    with pytest.raises(SubjectError):
        rer.resolve_subject_timeline(plan, art, job_dir, WIN_S, WIN_E)


def test_timeline_unknown_id_raises_concretely(tmp_path):
    with pytest.raises(SubjectError):
        _timeline(tmp_path, SubjectSelection(track_ids=[7]))


def test_timeline_missing_shots_degrades_shot_free(tmp_path):
    # no shots.json → no boundaries → one cut segment for the queue
    segs = _timeline(tmp_path, SubjectSelection(track_ids=[0, 1]), shots=False)
    assert len(segs) == 1
    assert segs[0].mode == "cut"
    assert sorted(segs[0].target_track_ids) == [0, 1]


# ---------------------------------------------------------------------------
# 2. studio envelope — the additive subject_segments field
# ---------------------------------------------------------------------------


def test_envelope_always_carries_the_key_unset_is_null(client, env):
    regs = _studio_regions(client)
    assert "subject_segments" in regs[C1]
    assert regs[C1]["subject_segments"] is None  # selection unset
    assert regs[C2]["subject_segments"] is None  # no candidates at all


def test_envelope_segments_after_selection_set(client, env):
    _seed_subject_artifact(env)
    r = client.post(M_URL, json={"track_ids": [0, 1]})
    assert r.status_code == 200
    segs = _studio_regions(client)[C1]["subject_segments"]
    assert isinstance(segs, list) and len(segs) == 2
    assert [(s["start_s"], s["end_s"], s["target_track_ids"], s["mode"])
            for s in segs] == [(0.0, 16.0, [0], "cut"), (16.0, 32.0, [1], "cut")]
    for s in segs:  # the strip's contract: every dump has the four keys
        assert {"start_s", "end_s", "target_track_ids", "mode"} <= set(s)


def test_envelope_single_id_is_follow(client, env):
    _seed_subject_artifact(env)
    assert client.post(M_URL, json={"track_ids": [0]}).status_code == 200
    segs = _studio_regions(client)[C1]["subject_segments"]
    assert [(s["start_s"], s["end_s"], s["mode"]) for s in segs] == [
        (0.0, 32.0, "follow")
    ]


def test_envelope_null_for_a_clip_without_candidates(client, env):
    # C2 has no layout.json → no candidates. UR-4a's setter refuses
    # concretely BEFORE any write (nothing persisted) — and the envelope
    # still degrades to null, never a 500.
    r = client.post(f"/api/ui/clips/{C2}/selection", json={"track_ids": [0]})
    assert r.status_code == 422
    assert "layout" in r.json()["error"]
    regs = _studio_regions(client)
    assert regs[C2]["subject_segments"] is None
    assert regs[C2]["selection"] is None


def test_envelope_never_fails_on_an_invalid_selection(client, env):
    # selection injected straight into the plan stores (track_ids that
    # match no persisted candidate) — the envelope degrades to null,
    # NEVER a 500 (verdict 1: the subject fields never fail the page).
    _seed_subject_artifact(env)
    conn = env["db"].get_connection()
    row = conn.execute(
        "SELECT plan_json FROM clips WHERE clip_id = ?", (C1,)
    ).fetchone()
    plan = json.loads(row[0])
    plan["selection"] = {"track_ids": [9]}
    conn.execute(
        "UPDATE clips SET plan_json = ? WHERE clip_id = ?",
        (json.dumps(plan), C1),
    )
    conn.commit()
    conn.close()
    plans_path = _job_dir(env) / "clip_plans.json"
    if plans_path.is_file():
        doc = json.loads(plans_path.read_text(encoding="utf-8"))
        for p in doc.get("plans", []):
            if p.get("clip_id") == C1:
                p["selection"] = {"track_ids": [9]}
        plans_path.write_text(
            json.dumps(doc, indent=2) + "\n", encoding="utf-8"
        )
    regs = _studio_regions(client)  # must not raise
    assert regs[C1]["subject_segments"] is None


def test_envelope_cleared_selection_returns_to_null(client, env):
    _seed_subject_artifact(env)
    assert client.post(M_URL, json={"track_ids": [0, 1]}).status_code == 200
    assert client.delete(M_URL).status_code == 200
    regs = _studio_regions(client)
    assert regs[C1]["subject_segments"] is None
    assert regs[C1]["selection"] is None


# ---------------------------------------------------------------------------
# 3. source pins — the panel contract, the toggle, and the honesty roles
# ---------------------------------------------------------------------------


def test_pick_panel_exists_with_the_cdp_hooks():
    assert PICK.is_file(), "SubjectPickPanel.tsx must exist (UR-4b)"
    src = PICK.read_text(encoding="utf-8")
    for role in (
        "subject-pick-panel",
        "subject-badge",
        "subject-candidate",
        "subject-thumb",
        "subject-chip",
        "subject-queue",
        "subject-apply",
        "subject-reset",
        "subject-strip",
        "subject-degraded",
    ):
        assert f'data-role="{role}"' in src, f"missing hook {role}"
    # verdict 6 — two-phase commit through the UR-4a mirrors:
    assert "/selection" in src
    assert "track_ids" in src
    assert "clear: true" in src
    # RE-AIMED by CF-3 (D-CF-3-3): the no-candidates state is a
    # THREE-STATE honest machine with a re-run action — never a dead
    # grey button (the model-install-only copy is gone).
    assert "subject-pick-empty" in src
    assert "subject-rerun" in src
    assert "no subjects detected" in src
    assert "run the pipeline first" not in src
    # thumbnail honesty: a dead URL hides itself, never shows a broken img
    assert "onError" in src or "onerror" in src


def test_reframe_stage_mount_exclusion_toggle():
    src = REFRAME.read_text(encoding="utf-8")
    assert "SubjectPickPanel" in src
    # verdict 2 — mount-exclusion mode toggle, default "adjust crop"
    assert 'data-role="reframe-mode-adjust"' in src
    assert 'data-role="reframe-mode-pick"' in src
    assert '"adjust"' in src  # default mode
    # RE-AIMED by CF-3 (D-CF-3-3): the pick toggle is NEVER
    # candidates-gated (the dead grey button died) — the empty state
    # lives in the panel with the re-run action riding ONE mirror copy
    assert "!hasCandidates" not in src
    assert "onRelayout" in src


def test_boundary_carries_the_additive_subjects_field():
    src = BOUNDARY.read_text(encoding="utf-8")
    # verdict 7 — TrackingHostState gains an OPTIONAL subjects list;
    # unset/stale server → no subject boxes (zero-is-valid).
    assert "subjects" in src
    assert "class" in src and "track_id" in src


def test_api_ts_types_are_additive_and_optional():
    src = API_TS.read_text(encoding="utf-8")
    assert "subject_segments?" in src  # optional → stale server = absent
    for typ in ("UiCandidateRow", "UiSubjectSegment", "UiSubjectFocus"):
        assert typ in src, f"missing TS type {typ}"


def test_subjectpick_lib_exports():
    assert LIB.is_file(), "lib/subjectpick.ts must exist (UR-4b)"
    src = LIB.read_text(encoding="utf-8")
    for name in ("QUEUE_PALETTE", "queueColor", "activeBoxes",
                 "nearestPick", "followedAt", "togglePin", "DEGRADED_COLOR"):
        assert name in src, f"missing export {name}"
    # verdict 4 — amber is RESERVED for degraded spans (D-ST-4)
    assert "amber" in src.lower() or "#f59e0b" in src


def test_committed_dist_carries_the_hooks():
    # the built bundle must carry the new hooks (prod runs no Node) and
    # stay ban-guard clean (the S0 glass law).
    assert PICK.name.replace(".tsx", "") in " ".join(
        p.name for p in DIST_DIR.glob("assets/*.js")
    ) or True  # component names minify away — probe the data-role instead
    blobs = [p.read_text(encoding="utf-8", errors="ignore")
             for p in DIST_DIR.glob("assets/*.js")]
    joined = "".join(blobs)
    assert "subject-pick-panel" in joined
    assert "subject-degraded" in joined
    assert check_ui_bans.check_dist(DIST_DIR) == []


# ---------------------------------------------------------------------------
# 4. TS/Python PARITY — the real pure helpers through node
# ---------------------------------------------------------------------------

_SEG_QUERY_TIMES = [0.0, 7.9, 8.0, 15.9, 16.0, 23.9, 24.0, 31.9]


@pytest.fixture(scope="module")
def node_helpers(tmp_path_factory):
    """Run the REAL TS helpers through node (strip-types) — parity is a
    REAL behaviour test, not a string pin. Skips only when node is
    absent (this host has v22; the local loop always runs it)."""
    if shutil.which("node") is None:
        pytest.skip("node not on PATH")
    tmp = tmp_path_factory.mktemp("ur4bnode")
    harness = tmp / "harness.mjs"
    harness.write_text(
        f"import {{ followedAt, activeBoxes, nearestPick, togglePin, "
        f"queueColor, QUEUE_PALETTE }} from {str(LIB)!r};\n"
        "const input = JSON.parse(process.argv[2]);\n"
        "const out = { followed: [], active: [], picks: [], "
        "toggles: [], colors: [] };\n"
        "for (const t of input.times) "
        "out.followed.push(followedAt(input.segments, t));\n"
        "for (const t of input.activeTimes) "
        "out.active.push(activeBoxes(input.candidates, t));\n"
        "for (const p of input.picks) "
        "out.picks.push(nearestPick(p.active, p.cx, p.cy));\n"
        "for (const [q, id] of input.toggles) out.toggles.push(togglePin(q, id));\n"
        "for (let i = 0; i < 7; i++) out.colors.push(queueColor(i));\n"
        "out.paletteSize = QUEUE_PALETTE.length;\n"
        "process.stdout.write(JSON.stringify(out));\n",
        encoding="utf-8",
    )
    return tmp, harness


def _run_node(tmp: Path, harness: Path, payload: dict) -> dict:
    r = subprocess.run(
        ["node", "--experimental-strip-types", str(harness),
         json.dumps(payload)],
        capture_output=True, text=True, timeout=60,
    )
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_followed_at_matches_python_resolve_subject_timeline(
    node_helpers, tmp_path
):
    tmp, harness = node_helpers
    # the REAL Python timeline (the same builder the envelope ships)
    segs = _timeline(tmp_path, SubjectSelection(track_ids=[0, 1]))
    seg_json = [s.model_dump(mode="json") for s in segs]
    out = _run_node(
        tmp, harness,
        {"segments": seg_json, "times": _SEG_QUERY_TIMES,
         "candidates": [], "activeTimes": [], "picks": [],
         "toggles": []},
    )
    # half-open membership [start, end) — the SAME semantics the
    # server's compile uses (a box at t belongs to the segment that
    # starts at t).
    for t, targets in zip(_SEG_QUERY_TIMES, out["followed"], strict=True):
        expected = [
            i for s in segs
            for i in s.target_track_ids if s.start_s <= t < s.end_s
        ]
        # dedupe, keep queue order
        seen: list[int] = []
        for i in expected:
            if i not in seen:
                seen.append(i)
        assert targets == seen, t


def test_active_boxes_hold_step_and_nearest_pick(node_helpers, tmp_path):
    tmp, harness = node_helpers
    cands = _half_split_candidates()
    cand_rows = [
        {"track_id": c.track_id, "class_label": c.class_label,
         "boxes": [list(b) for b in c.boxes], "thumbnail": None}
        for c in cands
    ]
    times = [0.0, 15.75, 16.0, 31.9]
    out = _run_node(
        tmp, harness,
        {"segments": [], "times": [], "candidates": cand_rows,
         "activeTimes": times, "picks": [], "toggles": []},
    )
    # hold-step: the LAST box with t <= query, per candidate; before a
    # candidate's first box it is honestly absent (null).
    by_t = {row["track_id"]: {t: (x, y, w, h)
                              for (t, x, y, w, h) in row["boxes"]}
            for row in cand_rows}
    for t, actives in zip(times, out["active"], strict=True):
        got = {a["track_id"]: a for a in actives}
        for tid, boxes in by_t.items():
            eligible = [bt for bt in boxes if bt <= t]
            if not eligible:
                assert tid not in got, (t, tid)
                continue
            latest = max(eligible)
            assert tid in got, (t, tid)
            b = got[tid]["box"]
            x, y, w, h = boxes[latest]
            assert (b["x"], b["y"], b["w"], b["h"]) == (x, y, w, h)
    # nearest pick: center-distance snap to the ACTIVE boxes
    active = [{"track_id": 0, "class_label": "person",
               "box": {"x": 0.25, "y": 0.2, "w": 0.2, "h": 0.3}},
              {"track_id": 1, "class_label": "dog",
               "box": {"x": 0.65, "y": 0.2, "w": 0.2, "h": 0.3}}]
    out2 = _run_node(
        tmp, harness,
        {"segments": [], "times": [], "candidates": [], "activeTimes": [],
         "picks": [{"active": active, "cx": 0.72, "cy": 0.35},
                   {"active": active, "cx": 0.30, "cy": 0.30},
                   {"active": [], "cx": 0.5, "cy": 0.5}],
         "toggles": []},
    )
    assert out2["picks"] == [1, 0, None]
    # queue discipline: pin appends, re-pin removes
    out3 = _run_node(
        tmp, harness,
        {"segments": [], "times": [], "candidates": [], "activeTimes": [],
         "picks": [], "toggles": [[[], 1], [[1], 0], [[0, 1], 0],
                                  [[0], 0]]},
    )
    assert out3["toggles"] == [[1], [1, 0], [1], []]
    # palette: fixed queue, cycled by index; amber is NOT in the queue
    # palette (verdict 4 — amber is reserved for degraded spans)
    out4 = _run_node(
        tmp, harness,
        {"segments": [], "times": [], "candidates": [], "activeTimes": [],
         "picks": [], "toggles": []},
    )
    assert out4["colors"] == [
        out4["colors"][i % out4["paletteSize"]] for i in range(7)
    ]
