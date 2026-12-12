"""studio-redesign S4a pins (docs/spec/cards/studio-redesign-2026-12-11.md
§Lane S4a + §S4a decisions D-S4a-1…4; loop lane B2).

S4a = the honest reframe backend:

1. ``FormatPreset.portrait45`` — the D4 4:5 preset (1080x1350, rational
   (4, 5)); ADDITIVE (Q4 default pattern: everything pre-portrait45
   reads back ``tiktok``); the validation vocabulary is enum-derived
   (no hardcoded tuples) at intake + mirrors; ``ClipLayoutArtifact``'s
   format Literal gains "portrait45" additively.
2. ``clipper.overlay.tracking_overlay`` — PURE serializer: a
   ``ClipLayoutArtifact``'s region tracks → normalized overlay boxes
   (D-S4a-2 contract); zero tracks / zero keys / degenerate dims are
   valid, never raises.
3. Envelope wiring — the editor envelope carries ``format`` +
   ``tracking_overlay`` (null when layout.json is absent —
   zero-is-valid); studio-envelope regions carry ``format``
   (video-editor D-V0-3 assigned it here).
4. Per-clip format apply-half — V0's mirror (B1) accepts portrait45
   end-to-end (core validates via the enum).
5. Render geometry (D-S4a-4) — center_crop + portrait preset crops the
   clip's exact M6e window; tiktok/landscape/square branches untouched.

Seeding reuses tests/test_m9g_mutations' fixture tree. CPU-only:
TestClient + sqlite; no pipeline, no GPU, no browser.
"""

# ruff: noqa: F811
from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from clipper.adapters.media import MediaError
from clipper.adapters.render import FFmpegRenderAdapter
from clipper.config import Config
from clipper.layouts import build_tracks
from clipper.models import (
    ClipLayoutArtifact,
    ClipPlan,
    CropKey,
    FaceTrack,
    FormatPreset,
    Layout,
    RegionTrack,
    TrackSummary,
)
from clipper.overlay import tracking_overlay
from clipper.sources import parse_job_knobs
from tests import test_m9g_mutations as m9g
from tests.test_m9g_mutations import C1, JOB

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture
def env(tmp_path: Path, monkeypatch):
    return m9g.env.__wrapped__(tmp_path, monkeypatch)


@pytest.fixture
def client(env):
    with TestClient(env["app"]) as c:
        yield c


def _faceless_summary() -> TrackSummary:
    return TrackSummary(
        dominant_track_id=None, persistent_track_ids=[],
        facecam_candidate_track_ids=[], side_by_side_pair=None,
        dominant_persistence=0.0,
    )


def _dominant_summary() -> TrackSummary:
    return TrackSummary(
        dominant_track_id=1, persistent_track_ids=[1],
        facecam_candidate_track_ids=[], side_by_side_pair=None,
        dominant_persistence=0.8,
    )

# ---------------------------------------------------------------------------
# 1. D-S4a-1 — the preset + additive contract
# ---------------------------------------------------------------------------


def test_preset_portrait45_dims_and_rational():
    fmt = FormatPreset.portrait45
    assert fmt.value == "portrait45"
    assert fmt.dims == (1080, 1350)
    assert fmt.rational == (4, 5)
    assert abs(fmt.aspect - 0.8) < 1e-9
    # the enum-derived vocabulary (D-S4a-1: one source, no drift)
    assert "portrait45" in {f.value for f in FormatPreset}


def test_additive_contract_old_artifacts_unchanged():
    # A pre-S4a layout.json (NO format field) reads back tiktok — the
    # Q4 additive-default pattern holds.
    legacy = {
        "schema_version": 1, "clip_id": "x", "layout": "center_crop",
        "source_width": 1920, "source_height": 1080, "native_fps": 30.0,
        "tracks": [], "face_track_count": 0, "detector": "",
        "layout_source": "auto",
    }
    art = ClipLayoutArtifact.model_validate(legacy)
    assert art.format == "tiktok"
    # ...and a portrait45 artifact validates (the Literal is additive)
    art2 = ClipLayoutArtifact.model_validate({**legacy, "format": "portrait45"})
    assert art2.format == "portrait45"


def test_intake_and_mirrors_accept_portrait45():
    # parse_job_knobs (ONE intake validation copy) keeps portrait45.
    knobs = parse_job_knobs({"format": "portrait45"})
    assert knobs["format"] == "portrait45"
    # ...and an unknown format still falls back to tiktok.
    assert parse_job_knobs({"format": "banana"})["format"] == "tiktok"


# ---------------------------------------------------------------------------
# 2. D-S4a-1 risk — 4:5 crop math vs the rational-cell helpers
# ---------------------------------------------------------------------------


def test_center_crop_45_window_math_landscape_source():
    # 1920x1080 source, exact 4:5 cell: k = min(1920//4, 1080//5) = 216
    # -> an 864x1080 window centered at x=528, y=0.
    tracks = build_tracks(
        Layout.center_crop, _faceless_summary(),
        1920, 1080, 30.0, 1.0, [], [], aspect=(4, 5),
    )
    assert len(tracks) == 1 and tracks[0].role == "main"
    k = tracks[0].keys[0]
    assert (k.w, k.h) == (864, 1080)
    assert (k.x, k.y) == (528, 0)
    assert len(tracks[0].keys) == 31  # round(1.0 * 30) + 1


def test_center_crop_45_window_math_portrait_source():
    # 1080x1920 source: k = min(270, 384) = 270 -> 1080x1350 at y=285.
    tracks = build_tracks(
        Layout.center_crop, _faceless_summary(),
        1080, 1920, 30.0, 1.0, [], [], aspect=(4, 5),
    )
    k = tracks[0].keys[0]
    assert (k.w, k.h) == (1080, 1350)
    assert (k.x, k.y) == (0, 285)


def test_face_track_45_pan_law_stays_inside_source():
    # The card's named risk: the pan-law path on a 4:5 cell over a 16:9
    # source (width-limited window 864x1080, pans on x).
    boxes = [(i / 30.0, 0.2 + 0.01 * i, 0.3, 0.1, 0.2) for i in range(31)]
    track = FaceTrack(track_id=1, boxes=boxes, persistence=0.8,
                      corner_affinity=None)
    summary = _dominant_summary()
    tracks = build_tracks(
        Layout.face_track, summary, 1920, 1080, 30.0, 1.0, [], [track],
        aspect=(4, 5),
    )
    assert len(tracks) == 1
    for k in tracks[0].keys:
        assert (k.w, k.h) == (864, 1080)
        assert 0 <= k.x <= 1920 - 864
        assert k.y == 0


# ---------------------------------------------------------------------------
# 3. D-S4a-2 — the pure overlay serializer
# ---------------------------------------------------------------------------


def _artifact(**over) -> ClipLayoutArtifact:
    base = {
        "schema_version": 1, "clip_id": "cx",
        "layout": Layout.center_crop,
        "source_width": 1920, "source_height": 1080, "native_fps": 30.0,
        "tracks": [
            RegionTrack(role="main", keys=[
                CropKey(t=0.0, x=528, y=0, w=864, h=1080),
                CropKey(t=0.5, x=600, y=0, w=864, h=1080),
            ]),
        ],
        "face_track_count": 0, "detector": "yunet-cpu",
        "layout_source": "auto", "format": "tiktok",
    }
    base.update(over)
    return ClipLayoutArtifact.model_validate(base)


def test_tracking_overlay_normalizes_boxes():
    out = tracking_overlay(_artifact())
    assert out["source_width"] == 1920 and out["source_height"] == 1080
    assert len(out["tracks"]) == 1
    tr = out["tracks"][0]
    assert tr["role"] == "main"
    assert len(tr["boxes"]) == 2
    b0, b1 = tr["boxes"]
    assert b0["t"] == 0.0
    assert b0["x"] == pytest.approx(528 / 1920)
    assert b0["y"] == 0.0
    assert b0["w"] == pytest.approx(864 / 1920)
    assert b0["h"] == pytest.approx(1.0)
    assert b1["t"] == 0.5
    for b in (b0, b1):
        for key in ("x", "y", "w", "h"):
            assert 0.0 <= b[key] <= 1.0
    # JSON-serializable as-is (the envelope embeds it directly)
    json.dumps(out)


def test_tracking_overlay_zero_is_valid():
    # zero tracks -> empty list, never an error
    assert tracking_overlay(_artifact(tracks=[]))["tracks"] == []
    # a track with zero keys -> empty boxes
    out = tracking_overlay(
        _artifact(tracks=[RegionTrack(role="main", keys=[])])
    )
    assert out["tracks"] == [{"role": "main", "boxes": []}]
    # degenerate source dims -> empty overlay with dims echoed (never
    # a ZeroDivisionError)
    out = tracking_overlay(_artifact(source_width=0, source_height=0))
    assert out["tracks"] == []
    assert out["source_width"] == 0


def test_tracking_overlay_from_real_build_tracks():
    # Round trip through the REAL crop math (no hand-made keys): a
    # center_crop 4:5 artifact serializes to boxes that re-expand to the
    # exact source-pixel window.
    tracks = build_tracks(
        Layout.center_crop, _faceless_summary(),
        1920, 1080, 30.0, 2.0, [], [], aspect=(4, 5),
    )
    art = _artifact(tracks=tracks)
    out = tracking_overlay(art)
    b = out["tracks"][0]["boxes"][0]
    assert round(b["x"] * 1920) == 528
    assert round(b["w"] * 1920) == 864
    assert round(b["h"] * 1080) == 1080
    # key density: native fps over 2 s -> 61 keys
    assert len(out["tracks"][0]["boxes"]) == 61


# ---------------------------------------------------------------------------
# 4. Envelope wiring — editor (format + tracking_overlay) + studio (format)
# ---------------------------------------------------------------------------


def _write_layout(env_env: dict, clip_id: str = C1, **over) -> dict:
    art = _artifact(clip_id=clip_id, **over)
    clip_dir = env_env["data"] / "jobs" / JOB / "clips" / clip_id
    clip_dir.mkdir(parents=True, exist_ok=True)
    path = clip_dir / "layout.json"
    path.write_text(art.model_dump_json(indent=2) + "\n", encoding="utf-8")
    return json.loads(path.read_text(encoding="utf-8"))


def test_editor_envelope_carries_format_and_overlay(env):  # noqa: ANN001
    _write_layout(env)
    with TestClient(env["app"]) as c:
        body = c.get(f"/api/ui/clips/{C1}/editor").json()
    assert body["clip"]["format"] == "tiktok"  # the seeded plan's preset
    # the envelope field IS the pure serializer's output over the very
    # artifact on disk (one source of truth)
    assert body["tracking_overlay"] == tracking_overlay(
        ClipLayoutArtifact.model_validate_json(
            (env["data"] / "jobs" / JOB / "clips" / C1 / "layout.json")
            .read_text(encoding="utf-8")
        )
    )
    assert body["tracking_overlay"]["tracks"][0]["role"] == "main"


def test_editor_envelope_overlay_null_without_layout(env):  # noqa: ANN001
    # zero-is-valid: C2 has no layout.json -> honest null, no crash.
    from tests.test_m9g_mutations import C2
    with TestClient(env["app"]) as c:
        body = c.get(f"/api/ui/clips/{C2}/editor").json()
    assert body["tracking_overlay"] is None


def test_studio_regions_carry_format(env):  # noqa: ANN001
    with TestClient(env["app"]) as c:
        body = c.get(f"/api/ui/jobs/{JOB}/studio").json()
    regions = body["clips"]
    assert regions, "seeded clips missing"
    for r in regions:
        assert r["format"] == "tiktok"


# ---------------------------------------------------------------------------
# 5. Per-clip format apply-half (V0's mirror) accepts portrait45
# ---------------------------------------------------------------------------


def test_clip_format_mirror_accepts_portrait45(env):  # noqa: ANN001
    with TestClient(env["app"]) as c:
        resp = c.post(
            f"/api/ui/clips/{C1}/format", json={"format": "portrait45"}
        )
    assert resp.status_code == 200, resp.text
    from clipper.adapters import qc as qc_adapters
    plans = qc_adapters.read_clip_plans(env["data"] / "jobs" / JOB)
    plan = next(p for p in plans.plans if p.clip_id == C1)
    assert plan.format is FormatPreset.portrait45


def test_clip_format_mirror_rejects_unknown_with_full_vocabulary(
    env,  # noqa: ANN001
):
    with TestClient(env["app"]) as c:
        resp = c.post(f"/api/ui/clips/{C1}/format", json={"format": "banana"})
    assert resp.status_code == 422
    assert "portrait45" in resp.json()["error"]


def test_job_format_mirror_accepts_portrait45(env):  # noqa: ANN001
    with TestClient(env["app"]) as c:
        resp = c.post(f"/api/ui/jobs/{JOB}/format",
                      json={"format": "portrait45"})
    assert resp.status_code == 200, resp.text


# ---------------------------------------------------------------------------
# 6. D-S4a-4 — render geometry per format (command-level pins; the real
#    burn assay evidence lives in the card's lane entry)
# ---------------------------------------------------------------------------


def _p45_plan(crop_path: list[CropKey]) -> ClipPlan:
    return ClipPlan(
        clip_id="cx", job_id=JOB, start=0.0, end=32.0,
        layout=Layout.center_crop, crop_path=crop_path, weighted_score=0.0,
        title="t", hook_overlay="", description="d", hashtags=[],
        format=FormatPreset.portrait45,
    )


def test_mezzanine_command_portrait45_center_crop_crops():
    plan = _p45_plan([CropKey(t=0.0, x=528, y=0, w=864, h=1080)])
    cmd = FFmpegRenderAdapter().mezzanine_command(
        "src.mp4", plan, Layout.center_crop, "dst.mp4", Config(),
        30.0, False,
    )
    vf = " ".join(cmd)
    assert "crop=w=864:h=1080:x=528:y=0" in vf
    assert "scale=1080:1350" in vf
    # the tiktok fit+pad / _CENTER_CROP_VF branches are untouched
    assert "force_original_aspect_ratio" not in vf


def test_mezzanine_command_portrait45_empty_crop_path_mediaerror():
    plan = _p45_plan([])
    with pytest.raises(MediaError) as exc:
        FFmpegRenderAdapter().mezzanine_command(
            "src.mp4", plan, Layout.center_crop, "dst.mp4", Config(),
            30.0, False,
        )
    assert "M6e" in str(exc.value)


def test_mezzanine_command_tiktok_center_crop_byte_identical():
    plan = ClipPlan(
        clip_id="cx", job_id=JOB, start=0.0, end=32.0,
        layout=Layout.center_crop, crop_path=[], weighted_score=0.0,
        title="t", hook_overlay="", description="d", hashtags=[],
    )
    cmd = FFmpegRenderAdapter().mezzanine_command(
        "src.mp4", plan, Layout.center_crop, "dst.mp4", Config(),
        30.0, False,
    )
    from clipper.adapters.render import _CENTER_CROP_VF
    assert _CENTER_CROP_VF in " ".join(cmd)
