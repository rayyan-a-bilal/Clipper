"""product-refinement F5 pins (card docs/spec/cards/
product-refinement-2026-12-13.md §F5).

Lane F5 = the Candidates stage: the candidate registry INSIDE the studio.

Decisions pinned here (D-F5-1…3, dated in the card BEFORE code):

  D-F5-1  envelope reuse — the studio envelope gains ONE additive
          ``registry`` field built by the EXACT SAME
          ``routes.candidate_registry`` helper the job-detail envelope
          calls (parity pin: identical payloads); the SPA makes NO second
          fetch family (StudioPage keeps its single studio-envelope
          fetch; the stage is a pure display component).
  D-F5-2  navigation-only — the stage source carries NO mutation calls
          (force-select/QC stay on the job page); selected rows deep-link
          to the clip editor only through the refined-cut → region join.
  D-F5-3  honesty — quick-mode gating + the job page's EXACT decision
          vocabulary + zero-is-valid states (helper note verbatim, stale
          server = the caught-up note).

Backend pins run on the m9g fixture env (candidates/scores/selection
already seeded; CAND_SELECTED's refined window equals the C1 plan
window — the D-F5-2 join is demonstrable). Frontend pins are source +
committed-bundle level per the standing pattern; interactive behaviour
is the CDP real-browser check.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from clipper.web.hardening import GATE_HEADER
from tests import test_m9g_mutations as m9g
from tests.test_m9g_mutations import CAND_GATED, CAND_SELECTED, JOB

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

UI_SRC = REPO / "src" / "clipper" / "web" / "ui" / "src"
DIST_DIR = REPO / "src" / "clipper" / "web" / "ui" / "dist"
STUDIO_PAGE = (UI_SRC / "pages" / "StudioPage.tsx").read_text(encoding="utf-8")
CANDIDATES_STAGE = UI_SRC / "components" / "CandidatesStage.tsx"
API_TS = (UI_SRC / "lib" / "api.ts").read_text(encoding="utf-8")
UIMUTATE = (REPO / "src" / "clipper" / "web" / "uimutate.py").read_text(
    encoding="utf-8"
)


@pytest.fixture
def env(tmp_path: Path, monkeypatch):
    return m9g.env.__wrapped__(tmp_path, monkeypatch)


@pytest.fixture
def client(env):
    with TestClient(env["app"]) as c:
        yield c


# ---------------------------------------------------------------------------
# D-F5-1 — envelope reuse (same helper, parity, zero new fetch families)
# ---------------------------------------------------------------------------


def test_studio_envelope_carries_the_registry(client):  # noqa: ANN001
    r = client.get(f"/api/ui/jobs/{JOB}/studio")
    assert r.status_code == 200
    reg = r.json()["registry"]
    assert reg["available"] is True
    assert reg["note"] is None
    rows = {row["cand_id"]: row for row in reg["rows"]}
    assert set(rows) == {CAND_SELECTED, CAND_GATED}
    sel = rows[CAND_SELECTED]
    assert sel["selected"] is True
    assert sel["weighted"] == 0.78
    # the refined cut rides the row — the D-F5-2 deep-link join input
    assert sel["refined"] == [30.0, 62.0]
    gated = rows[CAND_GATED]
    assert gated["selected"] is False
    assert gated["gate_reasons"] == ["weighted < 0.8 (0.31)"]


def test_studio_registry_parity_with_job_detail(client):  # noqa: ANN001
    """One artifact reader: the studio payload is IDENTICAL to the
    job-detail payload (both built by routes.candidate_registry)."""
    detail = client.get(f"/api/ui/jobs/{JOB}").json()
    studio = client.get(f"/api/ui/jobs/{JOB}/studio").json()
    assert studio["registry"] == detail["registry"]


def test_studio_registry_source_is_the_shared_helper():  # noqa: ANN001
    """Provenance (R2 discipline): the studio handler calls
    ``ro.candidate_registry`` — never a second registry reader."""
    assert UIMUTATE.count("ro.candidate_registry(") == 2  # detail + studio


def test_studio_registry_zero_is_valid(client, env):  # noqa: ANN001
    """A bare job (no artifacts) answers honestly: the helper's own
    note, empty rows — never a 500, never a fabricated registry."""
    assert env["db"].create_job("barejob0005", "/tmp/x.mp4", "c", "n")
    r = client.get("/api/ui/jobs/barejob0005/studio")
    assert r.status_code == 200
    reg = r.json()["registry"]
    assert reg["available"] is False
    assert "pending" in reg["note"]
    assert reg["rows"] == []


def test_studio_registry_rides_the_id_gate(client):  # noqa: ANN001
    r = client.get("/api/ui/jobs/-badid/studio")
    assert r.status_code == 404
    assert r.headers.get(GATE_HEADER) == "denied"


# ---------------------------------------------------------------------------
# frontend — stage wiring, navigation-only fence, shared vocabulary
# ---------------------------------------------------------------------------


def test_candidates_stage_replaces_the_stub():
    assert CANDIDATES_STAGE.is_file(), "components/CandidatesStage.tsx must exist"
    assert "CandidatesStage" in STUDIO_PAGE
    # the stub copy is GONE from the SPA source
    assert "live on the job page today" not in STUDIO_PAGE
    # and the stub map no longer carries a candidates entry
    stubs_block = STUDIO_PAGE.split("const STUBS")[1].split("};")[0]
    assert "candidates:" not in stubs_block


def test_candidates_stage_is_navigation_only():
    """D-F5-2: the stage renders and links — it never mutates. QC
    actions (force-select et al) stay on the job page."""
    src = CANDIDATES_STAGE.read_text(encoding="utf-8")
    assert "postApi" not in src
    assert "force-select" not in src
    assert "mutate(" not in src
    # deep-links only — RE-AIMED by UX-3 (D-UX3-3.1): joined rows link
    # IN-STUDIO via the destination law; the editor deep-link is gone
    assert "#/clip/" not in src
    assert "studioClipHash" in src
    assert "clipDestination" in src
    assert "#/job/" in src


def test_candidates_stage_uses_the_shared_score_tone():
    src = CANDIDATES_STAGE.read_text(encoding="utf-8")
    assert "scoreTone" in src
    assert 'from "./bits"' in src
    # the ONE copy rule: no re-inlined thresholds
    assert "7.2" not in src
    assert "5.5" not in src


def test_candidates_stage_decision_vocabulary_parity():
    """D-F5-3: the decision strings are EXACTLY the job page's —
    never re-invented (parity with JobDetailPage's RegistryRow)."""
    src = CANDIDATES_STAGE.read_text(encoding="utf-8")
    job_page = (UI_SRC / "pages" / "JobDetailPage.tsx").read_text(
        encoding="utf-8"
    )
    for token in ("selected", "suppressed by", "gated out",
                  "cut rejected", "not selected"):
        assert token in src, token
        assert token in job_page, f"{token!r} drifted from the job page"


def test_candidates_stage_quick_gate_is_present():
    """D-F5-3: quick jobs carry weighted 0.0 by construction — the
    stage gates the score pill on the job mode (S3/JobRow convention)."""
    src = CANDIDATES_STAGE.read_text(encoding="utf-8")
    assert '"quick"' in src
    assert "no scoring pass" in src


def test_studio_page_keeps_its_single_fetch_family():
    """D-F5-1: the stage renders from data StudioPage ALREADY holds —
    no second fetch to the job-detail envelope anywhere in the page."""
    assert STUDIO_PAGE.count("getJson<") == 1
    assert "/studio`" in STUDIO_PAGE


def test_api_types_are_additive_optional():
    """A stale server degrades honestly: ``registry`` and ``refined``
    are OPTIONAL on the studio types (ExportStage precedent)."""
    studio_iface = API_TS.split("export interface UiStudioEnvelope")[1].split("\n}")[0]
    assert "registry?:" in studio_iface
    row_iface = API_TS.split("export interface UiRegistryRow")[1].split("\n}")[0]
    assert "refined?:" in row_iface


def test_committed_dist_carries_the_f5_hooks():
    bundle = "\n".join(
        p.read_text(encoding="utf-8", errors="ignore")
        for p in DIST_DIR.rglob("*.js")
    )
    assert "candidates-stage" in bundle


def test_real_dist_still_passes_the_ban_guard():
    """ONE SOURCE since SP-4 triage: tests/webdist.py (was copy-pasted in
    32 lane files, three drifted bodies). The pin stays per-lane; the
    implementation does not."""
    from webdist import assert_dist_ban_clean

    assert_dist_ban_clean()
