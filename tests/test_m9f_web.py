"""
M9f — server-hosted READ-ONLY QC dashboard tests (CPU only, docs/spec/m9.md m9-7).

Covers `clipper.web` (app.py + routes.py + templates + static) and the
`clipper web` CLI command, per the M9f card checklist:

- ALL GET pages return 200 against a fixture job (jobs list, job detail
  with stages/report/clip rail/candidate registry, clip detail with video +
  thumbnail + effective cut + override provenance + version history,
  candidates page)
- NO route mutates state — the data dir + DB are byte-identical before and
  after exercising every page
- POST / PUT / DELETE → 405 on every endpoint (no mutation route exists)
- media path traversal is rejected (only the data dir is served); a normal
  file serves 200 and a Range request gets 206 (seek support)
- clip-detail provenance renders for a clip with preset + job + clip
  overrides (winning layer per key, m9-9), and a missing safe-zone platform
  renders a concrete error without a 500
- candidate registry shows gate reasons, suppression, and the forced flag
  (m9-4)
- /api/fonts and /api/styles reflect the FIXTURE asset tree (m9-3 + m9-9)
- a zero-clip job renders cleanly (no 500, honest "no clips")
- `clipper web --host --port` runs uvicorn against the app (127.0.0.1
  default, no auth — tunnel only)

CPU-only: temp data dir, temp DB, fixture assets dir. No GPU, no network
(HTMX is vendored under `src/clipper/web/static/`), no Ollama, no ffmpeg.
"""

import hashlib
import json
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from clipper.config import Config, PathsConfig
from clipper.db import Database
from clipper.models import (
    Candidate,
    CandidatesArtifact,
    CaptionOverrides,
    ClipDecision,
    ClipLayoutArtifact,
    ClipPlan,
    ClipPlansArtifact,
    CropKey,
    JobReport,
    Layout,
    RegionTrack,
    RenderArtifact,
    RenderHistory,
    RenderVersion,
    ScoredClip,
    ScoresArtifact,
    SelectionArtifact,
    StylePreset,
)

JOB_A = "job-m9f-a"
CLIP01 = f"{JOB_A}-clip01"
CLIP02 = f"{JOB_A}-clip02"
JOB_B = "job-m9f-b"

# 16 bytes so Range slicing is easy to assert.
VIDEO_BYTES = b"0123456789ABCDEF"
THUMB_BYTES = b"THUMB-JPG-BYTES"


# ---------------------------------------------------------------------------
# Fixture builders
# ---------------------------------------------------------------------------


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)


def _write(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = payload if isinstance(payload, str) else payload.model_dump_json(indent=2)
    path.write_text(text if text.endswith("\n") else text + "\n", encoding="utf-8")


def _make_assets(assets: Path) -> None:
    """Fixture asset tree (m9-3 fonts, m9-9 styles, m9-11 safe zones)."""
    (assets / "fonts").mkdir(parents=True)
    (assets / "fonts" / "inventory.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "fonts": [
                    {
                        "file": "Montserrat-ExtraBold.ttf",
                        "family": "Montserrat ExtraBold",
                        "stem": "Montserrat-ExtraBold",
                        "fallback_used": False,
                    },
                    {
                        "file": "DejaVu Sans.ttf",
                        "family": "DejaVu Sans",
                        "stem": "DejaVu Sans",
                        "fallback_used": True,
                    },
                ],
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (assets / "styles").mkdir()
    (assets / "styles" / "default.json").write_text(
        StylePreset(
            schema_version=1,
            id="default",
            label="Default style",
            caption=CaptionOverrides(size=80),
            layout=None,
        ).model_dump_json(indent=2)
        + "\n",
        encoding="utf-8",
    )
    (assets / "styles" / "compact.json").write_text(
        StylePreset(
            schema_version=1,
            id="compact",
            label="Compact",
            caption=CaptionOverrides(
                size=64, margin_v=300, burn_in="captions_only"
            ),
            layout=None,
        ).model_dump_json(indent=2)
        + "\n",
        encoding="utf-8",
    )
    (assets / "safe_zones.json").write_text(
        json.dumps(
            {
                "tiktok": {"margin_v": 600, "safe_top": 420, "safe_right": 320},
                "shorts": {"margin_v": 500, "safe_top": 360, "safe_right": 260},
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


@pytest.fixture
def env(tmp_path: Path):
    """data dir + DB + fixture jobs + assets + a secret file OUTSIDE data."""
    data = tmp_path / "data"
    data.mkdir()
    assets = tmp_path / "assets"
    _make_assets(assets)

    # A secret OUTSIDE the data root that the media route must never serve.
    secret = tmp_path / "secret"
    secret.mkdir()
    (secret / "secret.txt").write_text("TOP-SECRET do not serve\n", encoding="utf-8")

    cfg = Config(paths=PathsConfig(data_dir=str(data)))
    db = Database(cfg)
    assert db.create_job(JOB_A, "/tmp/m9f-a.mp4", "client-a", "science")
    assert db.create_job(JOB_B, "/tmp/m9f-b.mp4", "client-b", "science")

    conn = db.get_connection()
    conn.execute("UPDATE jobs SET state = 'awaiting_qc' WHERE job_id = ?", (JOB_A,))
    conn.execute("UPDATE jobs SET state = 'done' WHERE job_id = ?", (JOB_B,))
    # JOB_A: prep + candidates + scoring + selection + clip_plans DONE,
    # layout/render still PENDING (a mid-QC job).
    for name in (
        "ingest", "probe", "proxy", "audio",
        "transcribe", "sentences", "shots", "silence", "energy",
        "candidates", "scoring", "selection", "clip_plans",
    ):
        conn.execute(
            "INSERT INTO stages (job_id, name, state) VALUES (?, ?, 'done')",
            (JOB_A, name),
        )
    for name in ("layout", "render"):
        conn.execute(
            "INSERT INTO stages (job_id, name, state) VALUES (?, ?, 'pending')",
            (JOB_A, name),
        )
    # JOB_B zero-clip: candidates/scoring done, selection done with zero
    # picks, everything else not reached.
    for name in ("candidates", "scoring", "selection", "clip_plans"):
        conn.execute(
            "INSERT INTO stages (job_id, name, state) VALUES (?, ?, 'done')",
            (JOB_B, name),
        )
    conn.commit()
    conn.close()

    job_a = data / "jobs" / JOB_A
    job_b = data / "jobs" / JOB_B

    # -- candidate registry (m9-4 surface) ----------------------------------
    c01 = Candidate(cand_id=f"{JOB_A}-c01", start=10.0, end=40.0,
                    sentence_range=(1, 3), cheap_score=5.0)
    c02 = Candidate(cand_id=f"{JOB_A}-c02", start=100.0, end=130.0,
                    sentence_range=(7, 9), cheap_score=6.0)
    c03 = Candidate(cand_id=f"{JOB_A}-c03", start=12.0, end=38.0,
                    sentence_range=(2, 4), cheap_score=6.5)
    _write(
        job_a / "candidates.json",
        CandidatesArtifact(schema_version=1, candidates=[c01, c02, c03]),
    )
    _write(
        job_a / "scores.json",
        ScoresArtifact(
            schema_version=1,
            model="fixture-llm",
            scores=[
                ScoredClip(cand_id=f"{JOB_A}-c01", hook=4, payoff=4, self_contained=3,
                           emotion=4, clarity=4, suggested_in=32.0, suggested_out=64.0),
                ScoredClip(
                    cand_id=f"{JOB_A}-c02", hook=2, payoff=2,
                    self_contained=2, emotion=3, clarity=3,
                    suggested_in=102.0, suggested_out=128.0,
                ),
                ScoredClip(cand_id=f"{JOB_A}-c03", hook=4, payoff=4, self_contained=3,
                           emotion=4, clarity=4, suggested_in=14.0, suggested_out=36.0),
            ],
        ),
    )
    _write(
        job_a / "selection.json",
        SelectionArtifact(
            schema_version=1,
            decisions=[
                ClipDecision(
                    cand_id=f"{JOB_A}-c01", weighted=0.78, eligible=True,
                    gate_reasons=[], suppressed_by=None, selected=True,
                    cut_reject_reason=None, refined_start=32.0, refined_end=64.0,
                ),
                ClipDecision(cand_id=f"{JOB_A}-c02", weighted=0.31, eligible=False,
                             gate_reasons=["weighted < 0.8 (0.31)"],
                             suppressed_by=None, selected=False,
                             cut_reject_reason=None),
                ClipDecision(cand_id=f"{JOB_A}-c03", weighted=0.80, eligible=True,
                             gate_reasons=[], suppressed_by=f"{JOB_A}-c01",
                             selected=False, cut_reject_reason=None),
            ],
        ),
    )

    # -- clip plans (source of truth) ---------------------------------------
    plan01 = ClipPlan(
        clip_id=CLIP01, job_id=JOB_A,
        start=32.0, end=64.0, layout=Layout.center_crop, crop_path=[],
        weighted_score=0.78,
        title="How a comet forms", hook_overlay="A comet is born",
        description="Narrative clip about comet formation.",
        hashtags=["#science", "#comet"],
        style_id="compact",
        caption_overrides=CaptionOverrides(size=70),
        layout_overrides=None,
        forced=False, force_reason=None,
        status="pending_qc",
    )
    plan02 = ClipPlan(
        clip_id=CLIP02, job_id=JOB_A,
        start=100.0, end=130.0, layout=Layout.center_crop, crop_path=[],
        weighted_score=0.31,
        title="Forced clip for the client", hook_overlay="Client pick",
        description="Forced by the client despite the low score.",
        hashtags=["#science"],
        style_id="compact",
        caption_overrides=CaptionOverrides(size=60,
                                           safe_zone_platform="reels"),
        layout_overrides=None,
        manual_start=50.0, manual_end=82.0,
        forced=True, force_reason="client request (2026-11-28)",
        status="approved",
    )
    _write(
        job_a / "clip_plans.json",
        ClipPlansArtifact(schema_version=1, plans=[plan01, plan02]),
    )

    conn = db.get_connection()
    for clip, status in ((CLIP01, "pending_qc"), (CLIP02, "approved")):
        conn.execute(
            "INSERT INTO clips (clip_id, job_id, status) VALUES (?, ?, ?)",
            (clip, JOB_A, status),
        )
    conn.commit()
    conn.close()

    # -- job-level overrides (m9-9 layer between preset and clip) -----------
    (job_a / "job_overrides.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "style_id": "compact",
                "caption_overrides": {"margin_v": 500},
                "layout_overrides": None,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    # -- M9e artifacts for clip01 (render.json + 2-version history) ---------
    clip01_dir = job_a / "clips" / CLIP01
    clip01_dir.mkdir(parents=True)
    (clip01_dir / "final.mp4").write_bytes(VIDEO_BYTES)
    (clip01_dir / "thumbnail.jpg").write_bytes(THUMB_BYTES)
    thumb = str(clip01_dir / "thumbnail.jpg")
    final = str(clip01_dir / "final.mp4")
    _write(
        clip01_dir / "render.json",
        RenderArtifact(
            schema_version=1,
            clip_id=CLIP01,
            mezzanine_path=str(clip01_dir / "mezzanine.mp4"),
            audio_path=str(clip01_dir / "audio.m4a"),
            captions_path=str(clip01_dir / "captions.ass"),
            final_path=final,
            thumbnail_path=thumb,
            width=1080, height=1080, fps=30.0, duration_s=32.0,
            encoder="libx264", hwaccel="none", render_seconds=12.3,
        ),
    )
    _write(
        clip01_dir / "render_history.json",
        RenderHistory(
            schema_version=1,
            clip_id=CLIP01,
            versions=[
                RenderVersion(
                    n=2, final_path=final, created_at="2026-11-28T17:00:00",
                    dirty=["caption"],
                    resolved_caption=CaptionOverrides(size=70, margin_v=500),
                    render_seconds=9.9,
                    plan_snapshot=plan01,  # m9-12
                ),
                RenderVersion(
                    n=1, final_path=final, created_at="2026-11-28T12:00:00",
                    dirty=[], render_seconds=12.3,
                ),
            ],
        ),
    )
    _write(
        clip01_dir / "layout.json",
        ClipLayoutArtifact(
            schema_version=1,
            clip_id=CLIP01,
            layout=Layout.center_crop,
            source_width=3840, source_height=2160, native_fps=30.0,
            tracks=[
                RegionTrack(
                    role="face",
                    keys=[CropKey(t=0.0, x=100, y=100, w=600, h=600)],
                )
            ],
            face_track_count=1,
            detector="yunet-cpu",
            layout_source="auto",
        ),
    )

    # -- report.json (M8) ----------------------------------------------------
    _write(
        job_a / "report.json",
        JobReport(
            schema_version=1, job_id=JOB_A, state="awaiting_qc", clip_count=2,
            started_at="2026-11-28T11:00:00",
            finished_at="2026-11-28T11:20:00",
            error=None,
        ),
    )

    # -- JOB_B: zero clips, honest pending sections --------------------------
    _write(
        job_b / "candidates.json",
        CandidatesArtifact(schema_version=1, candidates=[
            Candidate(cand_id=f"{JOB_B}-c01", start=5.0, end=25.0,
                      sentence_range=(1, 2), cheap_score=4.0),
        ]),
    )
    _write(
        job_b / "scores.json",
        ScoresArtifact(
            schema_version=1, model="fixture-llm",
            scores=[ScoredClip(cand_id=f"{JOB_B}-c01", hook=2, payoff=2,
                               self_contained=2, emotion=2, clarity=2,
                               suggested_in=8.0, suggested_out=22.0)],
        ),
    )
    _write(
        job_b / "selection.json",
        SelectionArtifact(
            schema_version=1,
            decisions=[ClipDecision(cand_id=f"{JOB_B}-c01", weighted=0.20,
                                    eligible=False,
                                    gate_reasons=["weighted < 0.8 (0.20)"],
                                    suppressed_by=None, selected=False,
                                    cut_reject_reason=None)],
        ),
    )
    _write(job_b / "clip_plans.json", ClipPlansArtifact(schema_version=1, plans=[]))

    app = create_app_for(cfg, assets)
    return {"tmp": tmp_path, "data": data, "assets": assets, "secret": secret,
            "cfg": cfg, "app": app}


def create_app_for(cfg: Config, assets: Path) -> FastAPI:
    from clipper.web import create_app

    return create_app(cfg, assets_dir=assets)


@pytest.fixture
def client(env):
    return TestClient(env["app"])


# ---------------------------------------------------------------------------
# Card item 1 — ALL GET pages return 200 on the fixture
# ---------------------------------------------------------------------------


def test_all_pages_get_200(client):
    pages = [
        "/",
        f"/jobs/{JOB_A}",
        f"/jobs/{JOB_B}",
        f"/clips/{CLIP01}",
        f"/clips/{CLIP02}",
        f"/candidates/{JOB_A}",
        f"/candidates/{JOB_B}",
        "/api/fonts",
        "/api/styles",
        "/static/htmx.min.js",
        "/static/app.css",
    ]
    for page in pages:
        r = client.get(page)
        assert r.status_code == 200, (page, r.text[:500])


def test_unknown_job_and_clip_404(client):
    assert client.get("/jobs/nope-none").status_code == 404
    assert client.get("/clips/clip-never-existed").status_code == 404
    assert client.get(f"/candidates/{JOB_A}-missing").status_code == 404


def test_jobs_page_lists_state_and_clip_counts(client):
    html = client.get("/").text
    assert JOB_A in html and JOB_B in html
    assert "awaiting_qc" in html          # job state badge
    assert "0" in html                     # JOB_B zero-clip count cell
    # Clip DETAIL stays on the job page: the list may not link to clips.
    # (2026-12-08 D3: the thumbnail strip may NAME a clip inside a /media
    # src — a file path, not a navigation surface — so the pin narrows
    # from "id absent" to "no clip-page link".)
    assert f'href="/clips/{CLIP01}"' not in html
    assert 'href="/clips/' not in html


def test_job_page_shows_stages_report_rail_registry(client):
    html = client.get(f"/jobs/{JOB_A}").text
    # coarse + fine-grained stage status (m9-2 / m9-3)
    for coarse in ("prep", "transcribe", "analyze", "candidates",
                   "scoring", "selection", "clip_plans", "layout", "render"):
        assert coarse in html, coarse
    assert "done" in html
    assert "PENDING" in html or "pending" in html  # fine stages pending
    # report summary (M8 report.json, m9-2 "job status")
    assert "awaiting_qc" in html
    # clip rail
    assert CLIP01 in html and CLIP02 in html
    assert "FORCED" in html
    assert "client request (2026-11-28)" in html
    # candidate registry inline (m9-4): weight, scores, gate reasons
    assert "0.78" in html
    assert "weighted &lt; 0.8 (0.31)" in html  # gate reason shown (HTML-escaped)
    assert f"{JOB_A}-c03" in html
    assert "suppressed by" in html


def test_zero_clip_job_renders_cleanly(client):
    r = client.get(f"/jobs/{JOB_B}")
    assert r.status_code == 200
    html = r.text
    assert "No clips selected" in html
    assert "0.20" in html or "weighted < 0.8 (0.20)" in html
    assert CLIP01 not in html
    cand = client.get(f"/candidates/{JOB_B}")
    assert cand.status_code == 200
    assert "gate" in cand.text.lower() or "weighted" in cand.text.lower()
    # zero-clip job still has honest "pending" stage sections (no 500)
    assert "clip_plans" in html


# ---------------------------------------------------------------------------
# Card item 5 — override provenance renders (m9-9)
# ---------------------------------------------------------------------------


def test_clip_detail_provenance_winners(client):
    html = client.get(f"/clips/{CLIP01}").text
    # style preset shown (fixture "compact" style)
    assert "compact" in html
    assert "Compact" in html  # preset label
    # resolved values + winning layer per key
    assert "margin_v" in html and "500" in html      # job layer wins
    assert "layer-job" in html                        # job layer badge
    assert "size" in html and "70" in html            # clip layer wins
    assert "layer-clip" in html
    assert "safe_top" in html and "220" in html      # config layer wins
    assert "layer-config" in html
    assert "Montserrat ExtraBold" in html            # config font
    # effective cut for the healthy clip (quickclip Q1: 32.0-64.0, 30s floor)
    assert "32" in html and "64" in html
    # M9e version history incl. m9-12 plan snapshot marker
    assert "v2" in html and "v1" in html
    assert "caption" in html   # dirty tag on v2
    assert "snapshot ·" in html  # plan_snapshot marker (D2 2026-12-08: the
    # "recorded" ok-badge was filler; the plain hint carries the same fact)
    # layout artifact summary
    assert "yunet-cpu" in html
    assert "1 face track(s)" in html


def test_missing_platform_renders_error_not_500(client):
    # CLIP02 asks for the "reels" safe-zone bundle which is NOT installed
    r = client.get(f"/clips/{CLIP02}")
    assert r.status_code == 200
    html = r.text
    assert "platform preset not installed: reels" in html
    # the raw clip override is still visible (J4 graceful degradation)
    assert "reels" in html
    # forced flag + reason visible (m9-4)
    assert "FORCED" in html
    assert "client request (2026-11-28)" in html
    # effective cut with manual override (50-82; Q1 30s floor)
    assert "50" in html and "82" in html


# ---------------------------------------------------------------------------
# Card items 3/4 — media: 200 + Range, traversal rejected
# ---------------------------------------------------------------------------


def test_media_in_data_dir_serves_200(client):
    r = client.get(f"/media/jobs/{JOB_A}/clips/{CLIP01}/final.mp4")
    assert r.status_code == 200
    assert r.content == VIDEO_BYTES
    assert r.headers["content-type"].startswith("video/mp4")


def test_media_range_seekable(client):
    r = client.get(
        f"/media/jobs/{JOB_A}/clips/{CLIP01}/final.mp4",
        headers={"Range": "bytes=4-9"},
    )
    assert r.status_code == 206
    assert r.content == VIDEO_BYTES[4:10]
    assert "content-range" in {k.lower() for k in r.headers}


def test_media_traversal_rejected(client, env):
    secret_bytes = (env["secret"] / "secret.txt").read_bytes()
    for path in (
        "/media/../secret/secret.txt",
        f"/media/jobs/{JOB_A}/../../../../secret/secret.txt",
        "/media/secret/secret.txt",
        "/media/jobs/%2e%2e/secret/secret.txt",
    ):
        r = client.get(path)
        assert r.status_code == 404, path
        assert r.content != secret_bytes
    # directories inside the data dir are not served either
    assert client.get(f"/media/jobs/{JOB_A}").status_code == 404


def test_safe_join_refuses_escape():
    import tempfile

    from fastapi import HTTPException

    from clipper.web.routes import safe_join

    root = Path(tempfile.mkdtemp())
    with pytest.raises(HTTPException) as excinfo:
        safe_join(root, "../../etc/passwd")
    assert excinfo.value.status_code == 404
    # inside root stays allowed
    ok = safe_join(root, "jobs/x/final.mp4")
    assert ok.is_relative_to(root)


# ---------------------------------------------------------------------------
# Card items 2 + 3 — no route mutates; write methods rejected
# ---------------------------------------------------------------------------


def _tree_hash(root: Path) -> dict[str, str]:
    out = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            out[str(p.relative_to(root))] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def test_no_route_mutates_state(client, env):
    before = _tree_hash(env["data"])
    db_bytes_before = (env["data"] / "clipper.db").read_bytes()

    for page in (
        "/",
        f"/jobs/{JOB_A}",
        f"/jobs/{JOB_B}",
        f"/clips/{CLIP01}",
        f"/clips/{CLIP02}",
        f"/candidates/{JOB_A}",
        f"/candidates/{JOB_B}",
        "/api/fonts",
        "/api/styles",
        f"/media/jobs/{JOB_A}/clips/{CLIP01}/final.mp4",
        "/media/../secret/secret.txt",  # refused: proves boundary, no fs write
    ):
        client.get(page)

    after = _tree_hash(env["data"])
    db_bytes_after = (env["data"] / "clipper.db").read_bytes()
    assert before == after, "dashboard GET must not create/modify/delete files"
    assert db_bytes_before == db_bytes_after, "dashboard GET must not write the DB"


ALL_ENDPOINTS = [
    "/",
    f"/jobs/{JOB_A}",
    f"/clips/{CLIP01}",
    f"/candidates/{JOB_A}",
    "/api/fonts",
    "/api/styles",
    f"/media/jobs/{JOB_A}/clips/{CLIP01}/final.mp4",
    "/static/htmx.min.js",
]


@pytest.mark.parametrize("method", ["post", "put", "delete"])
@pytest.mark.parametrize("path", ALL_ENDPOINTS)
def test_write_methods_are_405(client, method, path):
    if method == "delete":
        r = client.delete(path)
    else:
        r = getattr(client, method)(path, json={"x": 1})
    assert r.status_code == 405, (method, path)


# ---------------------------------------------------------------------------
# Card item 6 — /api/fonts & /api/styles reflect the FIXTURE asset tree
# ---------------------------------------------------------------------------


def test_fonts_api_matches_fixture(client):
    body = client.get("/api/fonts").json()
    families = {f["family"]: f for f in body["fonts"]}
    assert set(families) == {"Montserrat ExtraBold", "DejaVu Sans"}
    assert families["Montserrat ExtraBold"]["fallback_used"] is False
    assert families["DejaVu Sans"]["fallback_used"] is True
    assert families["DejaVu Sans"]["stem"] == "DejaVu Sans"


def test_styles_api_matches_fixture(client):
    body = client.get("/api/styles").json()
    styles = {s["id"]: s for s in body["styles"]}
    assert set(styles) == {"default", "compact"}
    assert styles["compact"]["label"] == "Compact"


def test_clip_detail_uses_fixture_assets_only(client, env):
    # the repo's real assets must NOT leak into the fixture app
    html = client.get(f"/clips/{CLIP01}").text
    assert "assets/styles/reels" not in html  # not a fixture style id


# ---------------------------------------------------------------------------
# Card item — vendored HTMX static asset (m9-7: NOT a pip dependency)
# ---------------------------------------------------------------------------


def test_htmx_is_vendored_static(client):
    r = client.get("/static/htmx.min.js")
    assert r.status_code == 200
    assert "htmx" in r.text
    import importlib.util

    assert importlib.util.find_spec("htmx") is None  # never a pip package


# ---------------------------------------------------------------------------
# clipper web CLI (tunnel-only, 127.0.0.1 default)
# ---------------------------------------------------------------------------


def test_cli_web_serves_app_on_default_interface(tmp_path, monkeypatch):
    import uvicorn
    from typer.testing import CliRunner

    import clipper.cli as cli

    calls: dict = {}

    def fake_run(app, host=None, port=None, log_level=None):
        calls.update(app=app, host=host, port=port, log_level=log_level)

    monkeypatch.setattr(uvicorn, "run", fake_run)
    monkeypatch.chdir(tmp_path)
    # 2026-12-09: repo-root config.yaml fallback (web-ctl) means a tmp CWD
    # no longer implies code defaults — isolate data_dir AND the auth flag
    # so this test can't read (or clobber the pidfile of) the live config.
    monkeypatch.setenv("CLIPPER_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("CLIPPER_WEB_AUTH", "0")
    # hermetic: the port-occupancy check must not see the real machine
    from clipper import webctl

    monkeypatch.setattr(webctl, "port_open", lambda port: False)

    result = CliRunner().invoke(cli.app, ["web"])
    assert result.exit_code == 0, result.output
    assert "tunnel" in result.output.lower()
    assert calls["host"] == "127.0.0.1"
    assert calls["port"] == 8000
    assert isinstance(calls["app"], FastAPI)
    # the CLI-created app is the read-only dashboard
    assert calls["app"].title == "clipper QC dashboard (read-only)"


def test_cli_web_honours_host_and_port(tmp_path, monkeypatch):
    import uvicorn
    from typer.testing import CliRunner

    import clipper.cli as cli

    calls: dict = {}
    monkeypatch.setattr(
        uvicorn, "run",
        lambda app, host=None, port=None, log_level=None: calls.update(
            host=host, port=port, app=app
        ),
    )
    monkeypatch.chdir(tmp_path)
    # same isolation as the test above — never touch the live data_dir
    # (2026-12-09: this clobbered the LIVE /mnt pidfile via the fallback)
    monkeypatch.setenv("CLIPPER_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("CLIPPER_WEB_AUTH", "0")
    from clipper import webctl

    monkeypatch.setattr(webctl, "port_open", lambda port: False)
    result = CliRunner().invoke(
        cli.app, ["web", "--host", "0.0.0.0", "--port", "9123"]
    )
    assert result.exit_code == 0, result.output
    assert calls["host"] == "0.0.0.0"
    assert calls["port"] == 9123
