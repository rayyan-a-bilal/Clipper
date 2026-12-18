"""studio-redesign card S2 pins (docs/spec/cards/studio-redesign-2026-12-11.md).

Lane S2 = studio shell (unified workspace IA) + shared player extraction.
The SERVER half of this lane:

  1. ``GET /api/ui/jobs/{id}/studio`` — the workspace envelope: job head +
     pipeline stages + the SOURCE-stage data (proxy media path, source
     duration from probe.json, shot markers on the SOURCE timeline in
     absolute seconds, clip-regions summary). Built from the SAME
     routes.py helpers as the job-detail envelope (R2 discipline — the
     studio must not grow a second artifact reader); zero-is-valid
     throughout (no proxy/shots/probe/plans → honest nulls/empties).
  2. The id-gate covers the new family: ``/api/ui/jobs/`` already gates
     every id segment after the family word — the studio suffix rides the
     SAME prefix (a denied path gets the gate's 404, never a 500).
  3. Auth posture inherited: unauthenticated studio GET → 401.

The frontend half (route wiring, stage rail, VideoPreview extraction) is
pinned at the source + committed-bundle level in the established dist-
freshness pattern; the interactive behaviour is the standing CDP
real-browser check (route wiring — the tree-shake lesson — plus playback
survival across stage switches).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from clipper.config import Config
from clipper.models import Shot, ShotsArtifact
from clipper.web import create_app
from clipper.web.hardening import GATE_HEADER
from tests import test_m9g_mutations as m9g
from tests.test_m9g_mutations import C1, C2, JOB, _clip_row

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

UI_SRC = REPO / "src" / "clipper" / "web" / "ui" / "src"
DIST = REPO / "src" / "clipper" / "web" / "ui" / "dist"
ASSETS = DIST / "assets"

# Source-timeline shots seeded into the job dir (absolute seconds).
_SHOTS = ShotsArtifact(
    schema_version=1,
    shots=[Shot(start=0.0, end=12.5), Shot(start=12.5, end=48.0),
           Shot(start=48.0, end=132.0)],
)


@pytest.fixture
def env(tmp_path: Path, monkeypatch):
    out = m9g.env.__wrapped__(tmp_path, monkeypatch)
    # S2 source-stage artifacts: proxy + probe + shots on the SAME job.
    job_dir = out["data"] / "jobs" / JOB
    (job_dir / "proxy.mp4").write_bytes(b"\x00\x00\x00\x18ftypmp42fake")
    (job_dir / "probe.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "duration_s": 132.0,
                "width": 1920,
                "height": 1080,
                "fps": 30.0,
                "vcodec": "h264",
                "acodec": "aac",
                "has_audio": True,
                "size_bytes": 123,
            }
        ),
        encoding="utf-8",
    )
    (job_dir / "shots.json").write_text(
        _SHOTS.model_dump_json(indent=2) + "\n", encoding="utf-8"
    )
    return out


@pytest.fixture
def client(env):
    with TestClient(env["app"]) as c:
        yield c


# ---------------------------------------------------------------------------
# 1. the studio envelope
# ---------------------------------------------------------------------------


def test_studio_envelope_source_stage(env, client):  # noqa: ANN001
    r = client.get(f"/api/ui/jobs/{JOB}/studio")
    assert r.status_code == 200
    body = r.json()
    assert body["schema_version"] == 1
    # job head — decorated exactly like the job-detail envelope
    assert body["job"]["job_id"] == JOB
    assert body["job"]["state"] == "awaiting_qc"
    assert body["job"]["title"]
    # source stage: proxy + duration + shot markers (absolute seconds)
    assert body["has_proxy"] is True
    assert body["proxy_url"] == f"/media/jobs/{JOB}/proxy.mp4"
    assert body["duration_s"] == 132.0
    assert body["markers"] == [
        {"start": 0.0, "end": 12.5},
        {"start": 12.5, "end": 48.0},
        {"start": 48.0, "end": 132.0},
    ]
    # clip-regions summary — one row per draft plan, plan windows +
    # effective cuts + rendered verdicts (same rail source as the page)
    regions = {c["clip_id"]: c for c in body["clips"]}
    assert set(regions) == {C1, C2}
    assert regions[C1]["start"] == 30.0 and regions[C1]["end"] == 62.0
    assert regions[C1]["effective_cut"] is not None
    assert regions[C1]["rendered"] is True
    assert regions[C1]["status"] == _clip_row(env, C1)["status"]
    assert regions[C2]["rendered"] is False


def test_studio_envelope_same_helpers_as_job_detail(env, client):  # noqa: ANN001
    """Same-helper provenance: the studio envelope's job head and stage
    rows must be IDENTICAL to the job-detail envelope's (both come from
    the same routes.py helpers — one source of truth, no drift)."""
    detail = client.get(f"/api/ui/jobs/{JOB}").json()
    studio = client.get(f"/api/ui/jobs/{JOB}/studio").json()
    assert studio["job"] == detail["job"]
    assert studio["stages"] == detail["stages"]


def test_studio_envelope_zero_is_valid(env, client):  # noqa: ANN001
    """A job with no proxy/probe/shots/plans still answers honestly —
    nulls and empties, never a 500 (zero-is-valid at every stage)."""
    # a second, bare job (no artifacts seeded)
    assert env["db"].create_job("barejob0001", "/tmp/x.mp4", "c", "n")
    r = client.get("/api/ui/jobs/barejob0001/studio")
    assert r.status_code == 200
    body = r.json()
    assert body["has_proxy"] is False
    assert body["proxy_url"] is None
    assert body["duration_s"] is None
    assert body["markers"] == []
    assert body["clips"] == []
    assert body["stages"], "stage rows still answer for a bare job"


def test_studio_envelope_unknown_job_404(env, client):  # noqa: ANN001
    # Same contract as the job-detail 404 (R2): routes._job_or_404's
    # HTTPException — the studio must not grow a second error shape.
    r = client.get("/api/ui/jobs/does-not-exist/studio")
    assert r.status_code == 404
    assert "unknown job" in r.json()["detail"]


# ---------------------------------------------------------------------------
# 2/3. hardening + auth
# ---------------------------------------------------------------------------


def test_studio_family_rides_the_id_gate(env, client):  # noqa: ANN001
    """The id-gate covers the studio family through the existing
    ``/api/ui/jobs/`` prefix — every id segment after the family word is
    validated; a bad segment gets the gate's 404 (never a 500, never a
    route-family hint)."""
    # a leading '-' fails ID_SEGMENT_RE (first char must be alnum)
    r = client.get("/api/ui/jobs/-badid/studio")
    assert r.status_code == 404
    assert r.headers.get(GATE_HEADER) == "denied"


def test_studio_requires_auth(tmp_path, monkeypatch):  # noqa: ANN001
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_WEB_AUTH", raising=False)
    monkeypatch.setenv("CLIPPER_WEB_AUTH", "1")
    cfg = Config()
    cfg.web.auth = True
    with TestClient(create_app(cfg)) as c:
        assert c.get(f"/api/ui/jobs/{JOB}/studio").status_code == 401


# ---------------------------------------------------------------------------
# 4. frontend: route wiring + player extraction + dist freshness
# ---------------------------------------------------------------------------


def test_app_wires_studio_route_and_stage_suffix():
    """Route wiring pin (the R3 tree-shake lesson): the studio route
    family must be matched in App.tsx — including the optional stage
    suffix — and checked BEFORE the bare job route consumes the path.
    (The bare-job regex is anchored `$`, but the pin makes the precedence
    explicit so a future edit cannot reorder it into a shadow.)"""
    app = (UI_SRC / "App.tsx").read_text(encoding="utf-8")
    assert "StudioPage" in app, "StudioPage not wired into App.tsx"
    assert "/studio" in app, "studio route family missing from App.tsx"
    # the studio branch must be resolved BEFORE the bare job branch in
    # the render condition chain (explicit precedence, R4 posting lesson)
    assert app.index("studioJobId ?") < app.index("jobId ?"), (
        "the studio route must be resolved before the bare job route"
    )
    # stage-suffix + clip-tail grammar present — RE-AIMED by UX-3
    # (D-UX3-1): the ONE copy of the route grammar lives in
    # lib/studionav.ts (node-behaviour-tested there); App consumes it.
    nav = (UI_SRC / "lib" / "studionav.ts").read_text(encoding="utf-8")
    assert "\\/studio" in nav and "([a-z]+)" in nav, (
        "studio route must accept the optional /<stage> suffix"
    )
    assert "/clip/" in nav, "studio route must accept the UX-3 clip tail"
    assert "parseStudioRoute" in app


def test_video_preview_extracted_not_duplicated():
    """S2 extraction law: the player shell lives in ONE component
    (components/VideoPreview.tsx) and the R3 editor consumes it — the
    studio and the editor must never grow two copies of the player."""
    vp = UI_SRC / "components" / "VideoPreview.tsx"
    assert vp.is_file(), "shared VideoPreview component missing"
    # CF-5 re-aim (D-CF-5-5): the R3 editor page retired; the rendered
    # clip's player home is now the export stage — it consumes the SAME
    # shared component (no second copy of the player).
    editor = (UI_SRC / "components" / "ExportStage.tsx").read_text(
        encoding="utf-8"
    )
    assert "VideoPreview" in editor, "export stage does not use the shared player"
    studio = (UI_SRC / "pages" / "StudioPage.tsx").read_text(encoding="utf-8")
    assert "VideoPreview" in studio, "studio does not use the shared player"
    # the six studio stages (audit §4 IA) exist exactly once, as vocabulary
    for stage in ("source", "discover", "candidates", "reframe", "captions", "export"):
        assert f'"{stage}"' in studio, f"stage {stage!r} missing from the rail"


def test_committed_bundle_is_s2_fresh():
    """dist-freshness discipline (prod runs no Node): the committed
    bundle must carry the studio shell (entry button + stage rail), or a
    deploy ships without it."""
    js = sorted(ASSETS.glob("index-*.js"))
    assert js, "committed dist missing — run npm run build"
    blob = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in js)
    for marker in ("Open studio", "studio"):
        assert marker in blob, f"dist/ looks stale — {marker!r} not in bundle"


def test_real_dist_still_passes_the_ban_guard():
    """ONE SOURCE since SP-4 triage: tests/webdist.py (was copy-pasted in
    32 lane files, three drifted bodies). The pin stays per-lane; the
    implementation does not."""
    from webdist import assert_dist_ban_clean

    assert_dist_ban_clean()
