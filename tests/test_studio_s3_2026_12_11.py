"""studio-redesign card S3 pins (docs/spec/cards/studio-redesign-2026-12-11.md).

Lane S3 = Experience C: intake pill + generated-clip gallery on REAL
data only. The SERVER half of this lane is two additive fields on the
EXISTING job-detail envelope (card §8: "if not [shipped], add it to the
existing envelope, not a new endpoint"):

  1. ``weighted_score`` — the ClipPlan's real M5 weighted score. Quick
     mode carries 0.0 (no scoring pass — stages/quick_split.py decides
     ``weighted=0.0`` for every window), so the field is honest DATA and
     the FRONTEND must not dress a quick clip up with a fake score.
  2. ``duration_s`` — the REAL rendered media duration (render.json's
     ``duration_s``), null until the clip is rendered (zero-is-valid;
     the gallery then falls back to the cut-window length client-side).

The frontend half (intake pill, gallery grid, score/duration overlays,
platform-mark honesty set) is pinned at the source + committed-bundle
level in the established pattern; the interactive behaviour is the
standing CDP real-browser check.

PLATFORM-MARK HONESTY (card §11): platform marks are limited to the
platforms that actually have adapters —
``web/posts.py::POST_PLATFORMS`` = youtube_shorts / manual / tiktok /
instagram. No other platform name may appear anywhere in the SPA source.
(Dist-bundle scan caveat: React's production banner legally contains
one of the banned words as a copyright holder — the bundle pin therefore
covers the OTHER two words, and the source scan covers all three.)
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests import test_m9g_mutations as m9g
from tests.test_m9g_mutations import C1, C2, JOB

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

UI_SRC = REPO / "src" / "clipper" / "web" / "ui" / "src"
DIST = REPO / "src" / "clipper" / "web" / "ui" / "dist"
ASSETS = DIST / "assets"

# The shipped-adapter set (web/posts.py::POST_PLATFORMS) — the ONLY
# platform vocabulary the gallery's marks may use (card §4).
SHIPPED_PLATFORM_IDS = ("youtube_shorts", "manual", "tiktok", "instagram")

BANNED_PLATFORM_WORDS = ("linkedin", "facebook", "twitter")


@pytest.fixture
def env(tmp_path: Path, monkeypatch):
    return m9g.env.__wrapped__(tmp_path, monkeypatch)


@pytest.fixture
def client(env):  # noqa: ANN001
    with TestClient(env["app"]) as c:
        yield c


def _ui_sources() -> list[Path]:
    return sorted(p for p in UI_SRC.rglob("*") if p.suffix in (".ts", ".tsx"))


# ---------------------------------------------------------- server pins


def test_clip_row_ships_weighted_score_and_rendered_duration(env, client):  # noqa: ANN001
    """Envelope pin (card §8/§11): every clip row carries the plan's
    REAL weighted score, and ``duration_s`` is render.json's real media
    duration for rendered clips — null (not zero, not fabricated) for
    clips that were never rendered."""
    r = client.get(f"/api/ui/jobs/{JOB}")
    assert r.status_code == 200
    clips = {c["clip_id"]: c for c in r.json()["clips"]}
    # C1: rendered — render.json says duration_s=32.0; plan says 0.78.
    assert clips[C1]["weighted_score"] == pytest.approx(0.78)
    assert clips[C1]["duration_s"] == pytest.approx(32.0)
    # C2: never rendered — honest null, real plan score.
    assert clips[C2]["weighted_score"] == pytest.approx(0.31)
    assert clips[C2]["duration_s"] is None
    # S3 CDP finding: the gallery's platform marks read the ONE shipped
    # adapter vocabulary from the envelope (posts.POST_PLATFORMS) — the
    # key must exist or the marks silently render nothing.
    from clipper.web import posts as posts_lane

    assert clips[C1]["platforms"] == list(posts_lane.POST_PLATFORMS)


# ------------------------------------------------- frontend source pins


def test_intake_pill_keeps_the_s3_anatomy_after_o1():
    """Card §5 + D3 anatomy SURVIVES the opus-intake O1 rewrite (the
    2026-12-12 amendment folded the S3U affordance into O1): "Get
    clips"/"Auto-edit" (the quick knob), the S0 PillInput primitive, and
    mode reaching the server through the existing knob. The OLD
    url-only contract ("/jobs/new" classic + no file input anywhere) is
    SUPERSEDED — O1 submits through the /api/ui mirrors WITH a file
    affordance; the O1 pins (tests/test_opus_intake_o1_2026_12_12.py)
    own that contract now."""
    form = (UI_SRC / "pages" / "NewJobForm.tsx").read_text(encoding="utf-8")
    assert "Get clips" in form
    assert "Auto-edit" in form
    assert "PillInput" in form  # the S0 primitive, not a hand-rolled input
    # mode reaches the server through the existing knob (card §7).
    assert '"quick"' in form and '"smart"' in form


def test_gallery_score_and_duration_overlays_are_quick_gated():
    """Card §5: score values are the pipeline's real weighted scores —
    quick-mode clips carry weighted 0.0 by construction (no scoring
    pass), so the badge must be gated on the job's mode, never shown
    as a decoration. The duration chip falls back to the cut window
    when the real media duration is absent (null)."""
    page = (UI_SRC / "pages" / "JobDetailPage.tsx").read_text(encoding="utf-8")
    assert "!quick &&" in page  # the score overlay is quick-gated
    assert "duration_s" in page  # the real render duration is consumed
    assert "PlatformMarks" in page


def test_platform_marks_are_limited_to_shipped_adapters():
    """Card §4/§11 honesty set: the marks vocabulary is EXACTLY the
    four adapter-shipped platforms; no other platform name exists in
    any SPA source file (scanner-trap aware — the words must not even
    appear in comments)."""
    blob = "\n".join(p.read_text(encoding="utf-8") for p in _ui_sources()).lower()
    for word in BANNED_PLATFORM_WORDS:
        assert word not in blob, f"banned platform word {word!r} in the SPA source"
    for pid in SHIPPED_PLATFORM_IDS:
        assert pid in blob, f"shipped platform {pid!r} missing from the marks set"


# ------------------------------------------------- committed-bundle pins


def test_committed_bundle_is_s3_fresh():
    """dist-freshness discipline (prod runs no Node): the committed
    bundle must carry the lane's visible vocabulary."""
    js = sorted(ASSETS.glob("index-*.js"))
    assert js, "committed dist missing — run npm run build"
    blob = js[-1].read_text(encoding="utf-8")
    for marker in ("Get clips", "Auto-edit"):
        assert marker in blob, f"dist/ looks stale — {marker!r} not in bundle"


def test_bundle_carries_no_unshipped_platform_names():
    """Dist-bundle honesty scan — caveat documented in the module
    docstring: React's production banner legally contains one of the
    three words as a copyright holder, so the bundle pin covers the
    other two (the source pin above covers all three)."""
    js = sorted(ASSETS.glob("index-*.js"))
    assert js, "committed dist missing — run npm run build"
    blob = js[-1].read_text(encoding="utf-8").lower()
    for word in ("linkedin", "twitter"):
        assert word not in blob


def test_real_dist_still_passes_the_ban_guard():
    """ONE SOURCE since SP-4 triage: tests/webdist.py (was copy-pasted in
    32 lane files, three drifted bodies). The pin stays per-lane; the
    implementation does not."""
    from webdist import assert_dist_ban_clean

    assert_dist_ban_clean()
