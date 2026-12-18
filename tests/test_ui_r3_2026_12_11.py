"""ui-react card R3 pins (docs/spec/cards/ui-react-2026-12-10.md).

CPU-only, TestClient — no browser, no Node, no GPU. R3 = the player-first
clip editor. The SERVER half of this lane:

  1. ``captions.ass_to_events`` — PURE parser: the clip's ALREADY-RENDERED
     ``captions.ass`` → JSON-serializable overlay structure (styles +
     events + karaoke word timings reconstructed from the ``\\kf`` tags).
     The SPA renders THIS — no client-side ASS parsing, no duplicated
     caption-grouping logic; what the overlay shows is what the render
     burned in (zero-is-valid: empty/malformed input → empty events).
  2. ``GET /api/ui/clips/{id}/editor`` — the editor envelope: clip head +
     effective cut + gate bounds (mirroring the cuts.py floor rule), the
     parsed captions (null when captions.ass is absent), shot markers
     clipped to the clip's window (clip-relative seconds), the picker
     inventories (fonts/styles). Reuses the same artifact readers as the
     Jinja clip page — one source of truth.
  3. Auth posture inherited: unauthenticated editor GET → 401.

The frontend half (overlay/karaoke/trim track/markers) is browser-verified
per the standing CDP rule — TestClient pins the CONTRACT only.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from clipper.captions import ass_to_events, words_to_ass
from clipper.config import Config
from clipper.models import ClipPlan, Layout, ShotsArtifact, Word
from clipper.web import create_app
from tests import test_m9g_mutations as m9g
from tests.test_m9g_mutations import C1, C2, JOB

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture
def env(tmp_path: Path, monkeypatch):
    return m9g.env.__wrapped__(tmp_path, monkeypatch)


@pytest.fixture
def client(env):
    with TestClient(env["app"]) as c:
        yield c


# ---------------------------------------------------------------------------
# 1. ass_to_events — the pure parser
# ---------------------------------------------------------------------------

# ONE contiguous phrase (no silence gap): the generator merges groups
# across gaps into one Dialogue event whose \kf cursor then advances
# sequentially (a libass-accurate quirk) — contiguous words keep every
# event clean so the reconstruction pins exact source-relative timing.
_WORDS = [
    Word(start=30.5, end=31.0, text="Here", prob=0.99),
    Word(start=31.0, end=31.4, text="is", prob=0.98),
    Word(start=31.4, end=31.7, text="the", prob=0.97),
    Word(start=31.7, end=32.2, text="hook", prob=0.99),
    Word(start=32.2, end=32.5, text="sentence.", prob=0.96),
    Word(start=32.5, end=33.1, text="Payoff", prob=0.95),
    Word(start=33.1, end=33.6, text="lands", prob=0.94),
    Word(start=33.6, end=34.1, text="here.", prob=0.97),
]


def _plan() -> ClipPlan:
    return ClipPlan(
        clip_id="cx", job_id=JOB, start=30.0, end=62.0,
        layout=Layout.center_crop, crop_path=[], weighted_score=0.7,
        title="t", hook_overlay="Big hook!", description="d",
        hashtags=[],
    )


def _ass() -> str:
    return words_to_ass(_WORDS, _plan(), Config())


def test_ass_to_events_round_trip_karaoke():
    cfg = Config()
    parsed = ass_to_events(_ass())
    # play resolution rides along (the SPA scales font px from it)
    assert parsed["play_res"] == [
        cfg.render.output_width, cfg.render.output_height,
    ]
    # styles: M7i-1 (2026-12-12) removed the Hook style — Caption only
    assert set(parsed["styles"]) >= {"Caption"}
    assert "Hook" not in parsed["styles"]
    cap = parsed["styles"]["Caption"]
    assert cap["font"] == cfg.captions.font
    assert cap["alignment"] == 2  # bottom-center
    # ASS is BGR-ordered: sung white &HFFFFFF& → #FFFFFF; the unsung
    # HIGHLIGHT token &H00FFFF& is B=00,G=FF,R=FF → yellow #FFFF00
    # (matching captions.py's own "yellow" comment)
    assert cap["primary"] == "#FFFFFF"
    assert cap["secondary"] == "#FFFF00"
    # events: caption groups in word order — M7i-1 removed the hook event
    # (plan.hook_overlay is no longer auto-burned)
    assert all(e["style"] == "Caption" for e in parsed["events"])
    assert "Big hook!" not in _ass()
    captions = [e for e in parsed["events"] if e["style"] == "Caption"]
    assert captions, "caption events missing"
    all_words = [w for e in captions for line in e["lines"] for w in line]
    assert len(all_words) == len(_WORDS)
    # karaoke timings reconstructed from \kf: clip-RELATIVE seconds
    # (ASS events are plan-relative), within a centisecond rounding
    for w, src in zip(all_words, _WORDS, strict=False):
        assert abs(w["start"] - (src.start - 30.0)) <= 0.02
        assert w["text"] == src.text
    # karaoke words carry per-word end times (sung highlight advance)
    assert all(w["end"] > w["start"] for w in all_words)


def test_ass_to_events_zero_is_valid():
    for junk in ("", "fake ass\n", "[Script Info]\nScriptType: v4.00+\n"):
        parsed = ass_to_events(junk)
        assert parsed["events"] == []
        assert parsed["styles"] == {}


# ---------------------------------------------------------------------------
# 2. GET /api/ui/clips/{id}/editor — the editor envelope
# ---------------------------------------------------------------------------


def test_editor_envelope_rendered_clip(env, client):  # noqa: ANN001
    r = client.get(f"/api/ui/clips/{C1}/editor")
    assert r.status_code == 200
    body = r.json()
    assert body["schema_version"] == 1
    clip = body["clip"]
    assert clip["clip_id"] == C1
    assert clip["job_id"] == JOB
    assert clip["status"] == "pending_qc"
    assert clip["rendered"] is True
    # effective cut = plan window (no manual trim in the seed)
    assert body["window"] == {"start": 30.0, "end": 62.0}
    assert clip["effective_cut"] == [30.0, 62.0]
    # CF-1 re-aim (D-CF-1-4): the `gate` {min_s, max_s} fence blob is
    # GONE — a clip may be ANY length; the client clamps to window bounds.
    assert "gate" not in body
    # captions: the seed's captions.ass is junk → parses to ZERO events
    # (never an error — zero-is-valid), not null (the file EXISTS)
    assert body["captions"] is not None
    assert body["captions"]["events"] == []
    # markers: no shots.json in the seed → empty list, never a 500
    assert body["markers"] == []
    # picker inventories ride along (font picker is in-player)
    assert body["fonts"] and {"family", "file"} <= set(body["fonts"][0])
    assert {"id", "label"} <= set(body["styles"][0])
    assert body["video_url"] == f"/media/jobs/{JOB}/clips/{C1}/final.mp4"
    # override layers for form prefill (R2 parity carried)
    assert clip["caption_overrides"]["size"] == 70
    assert clip["style_id"] == "compact"


def test_editor_envelope_unrendered_clip(env, client):  # noqa: ANN001
    r = client.get(f"/api/ui/clips/{C2}/editor")
    assert r.status_code == 200
    body = r.json()
    assert body["clip"]["rendered"] is False
    # C2 has no clip directory at all → captions null (no file to parse)
    assert body["captions"] is None


def test_editor_captions_and_markers_from_real_artifacts(env, client):  # noqa: ANN001
    # overwrite the seed's junk captions.ass with a REAL rendered ASS and
    # add a shots.json — the endpoint must ship parsed events + markers
    # clipped to the clip's window (clip-relative seconds).
    job_dir = env["data"] / "jobs" / JOB
    (job_dir / "clips" / C1 / "captions.ass").write_text(_ass(), encoding="utf-8")
    (job_dir / "shots.json").write_text(
        ShotsArtifact(
            schema_version=1,
            shots=[
                {"start": 20.0, "end": 40.0},   # starts before the window
                {"start": 55.0, "end": 70.0},   # ends after the window
                {"start": 100.0, "end": 110.0},  # outside entirely
            ],
        ).model_dump_json(),
        encoding="utf-8",
    )
    body = client.get(f"/api/ui/clips/{C1}/editor").json()
    captions = body["captions"]
    assert captions["events"], "real ASS must parse into events"
    karaoke = [
        w for e in captions["events"] if e["style"] == "Caption"
        for line in e["lines"] for w in line
    ]
    assert len(karaoke) == len(_WORDS)
    # markers: window-clipped ([30, 62]), clip-relative, outside shot gone
    assert body["markers"] == [
        {"start": 0.0, "end": 10.0},   # 20-40 clipped to 30-40
        {"start": 25.0, "end": 32.0},  # 55-70 clipped to 55-62
    ]
    # shots count for the whole job rides along (zero-is-valid contract)
    assert body["shots_total"] == 3


def test_dist_contains_r3_editor():
    """The committed bundle must carry the R3 editor surface
    (dist-freshness discipline: prod runs no Node — a stale dist ships
    no editor). CF-5 re-aim (D-CF-5-5): the standalone editor page
    retired into the studio stages; the trim law now ships inside
    TrimTrack (mounted by ReframeStage) — 'save trim' is its marker."""
    assets = list(
        (REPO / "src" / "clipper" / "web" / "ui" / "dist" / "assets").glob("*.js")
    )
    assert assets, "dist/ missing — run npm run build in src/clipper/web/ui"
    blob = "\n".join(
        p.read_text(encoding="utf-8", errors="replace") for p in assets
    )
    assert "save trim" in blob, "R3 trim surface missing from dist — rebuild"


def test_editor_unknown_clip_404(env, client):  # noqa: ANN001
    assert client.get("/api/ui/clips/does-not-exist/editor").status_code == 404


def test_editor_requires_auth(tmp_path, monkeypatch):  # noqa: ANN001
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_WEB_AUTH", raising=False)
    monkeypatch.setenv("CLIPPER_WEB_AUTH", "1")
    cfg = Config()
    cfg.web.auth = True
    with TestClient(create_app(cfg)) as c:
        r = c.get(f"/api/ui/clips/{C1}/editor")
        assert r.status_code == 401


def test_editor_accepts_a_10s_window_without_fence(env, client):  # noqa: ANN001
    # CF-1 re-aim (D-CF-1-4, was test_editor_gate_floor_grandfathers_
    # legacy_windows): a 10 s window is a first-class clip — the envelope
    # carries NO fence hint of any kind.
    import json
    import sqlite3

    job_dir = env["data"] / "jobs" / JOB
    plans_path = job_dir / "clip_plans.json"
    art = json.loads(plans_path.read_text(encoding="utf-8"))
    for plan in art["plans"]:
        if plan["clip_id"] == C2:
            plan["start"], plan["end"] = 100.0, 110.0  # 10 s window
    plans_path.write_text(json.dumps(art), encoding="utf-8")
    conn = sqlite3.connect(str(env["data"] / "clipper.db"))
    try:
        row = conn.execute(
            "SELECT plan_json FROM clips WHERE clip_id = ?", (C2,)
        ).fetchone()
        plan = json.loads(row[0])
        plan["start"], plan["end"] = 100.0, 110.0
        conn.execute(
            "UPDATE clips SET plan_json = ? WHERE clip_id = ?",
            (json.dumps(plan), C2),
        )
        conn.commit()
    finally:
        conn.close()
    body = client.get(f"/api/ui/clips/{C2}/editor").json()
    assert "gate" not in body
    assert body["window"] == {"start": 100.0, "end": 110.0}
    assert body["clip"]["effective_cut"] == [100.0, 110.0]
