"""product-refinement F8 pins (card docs/spec/cards/
product-refinement-2026-12-13.md §F8).

Lane F8 = Reframe: batch layout updates — multi-select clips on the
studio's ReframeStage and apply format/style/layout-knob changes to N
clips through the EXISTING per-clip mirrors, two-phase (zero-write
client preview → explicit APPLY) with per-clip result rows and honest
partial failures.

Decisions pinned here (D-F8-1…4, dated in the card BEFORE code):

  D-F8-1  placement + vocabulary + no duplication — the batch rides the
          per-clip mirrors (``/format`` + ``/layout``); the job page's
          m9-13 BatchApplyPanel (server two-phase + undo) is NOT
          duplicated.
  D-F8-2  the carry — ``apply_layout`` REPLACES style + the font/platform
          caption merge + the layout layer, so a partial POST wipes what
          it does not carry (hazard pin below). The studio region gains
          FOUR additive carry fields (``style_id``, ``font``,
          ``safe_zone_platform``, ``layout_overrides``) from the SAME
          rail plan (parity pin vs the job-detail row); optional in the
          TS type (stale server degrades honestly).
  D-F8-3  two-phase — the preview computation is a PURE client function
          (zero network, zero writes — source-pinned); APPLY is gated on
          a preview with ≥1 changed clip.
  D-F8-4  honest partial failure — the apply loop is per-clip with its
          own catch (one failure never stops the rest — source-pinned);
          no fake undo is offered.

Backend pins run on the m9g fixture env (JOB=jobg, C1/C2 plans with
style ``compact`` + caption size 70). Frontend pins are source +
committed-bundle level per the standing pattern; interactive behaviour
(the walk) is the CDP real-browser check.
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
DIST_DIR = REPO / "src" / "clipper" / "web" / "ui" / "dist"
REFRAME = UI_SRC / "components" / "ReframeStage.tsx"
BATCH = UI_SRC / "components" / "BatchReframeSection.tsx"
STUDIO_PAGE = (UI_SRC / "pages" / "StudioPage.tsx").read_text(encoding="utf-8")
API_TS = (UI_SRC / "lib" / "api.ts").read_text(encoding="utf-8")


@pytest.fixture
def env(tmp_path: Path, monkeypatch):
    return m9g.env.__wrapped__(tmp_path, monkeypatch)


@pytest.fixture
def client(env):
    with TestClient(env["app"]) as c:
        yield c


def _regions(client) -> dict:
    r = client.get(f"/api/ui/jobs/{JOB}/studio")
    assert r.status_code == 200
    return {row["clip_id"]: row for row in r.json()["clips"]}


# ---------------------------------------------------------------------------
# D-F8-2 — the additive carry fields on the studio region
# ---------------------------------------------------------------------------


def test_studio_regions_carry_the_batch_context(client):  # noqa: ANN001
    """The region ships the four carry fields the batch loop needs —
    zero-is-valid: the seeded plans carry style ``compact`` + caption
    size 70 and NO layout overrides (nulls, never fabricated values)."""
    regions = _regions(client)
    c1 = regions[C1]
    assert c1["style_id"] == "compact"
    assert c1["font"] is None
    assert c1["safe_zone_platform"] is None
    assert c1["layout_overrides"] is None
    # format has shipped since S4a — the batch's primary vocabulary
    assert c1["format"] == "tiktok"


def test_studio_carry_round_trips_real_writes(client):  # noqa: ANN001
    """After real mirror writes, the region's carry fields track the
    plan: a caption font + layout knobs set through the EXISTING
    mirrors show up on the studio region unchanged."""
    base = f"/api/ui/clips/{C1}"
    r = client.post(
        f"{base}/caption",
        data={"font": "Montserrat ExtraBold", "size": "70"},
    )
    assert r.status_code == 200, r.text
    r = client.post(
        f"{base}/layout",
        data={
            "style": "compact",
            "font": "Montserrat ExtraBold",
            "score_threshold": "0.9",
            "face_follow_enabled": "true",
        },
    )
    assert r.status_code == 200, r.text
    c1 = _regions(client)[C1]
    assert c1["font"] == "Montserrat ExtraBold"
    assert c1["layout_overrides"] == {
        "score_threshold": 0.9,
        "face_follow_enabled": True,
        "follow_persistence_min": None,
    }


def test_studio_carry_parity_with_job_detail_row(client):  # noqa: ANN001
    """One artifact reader: the region's carry fields are IDENTICAL to
    the job-detail clip row's (both read the same rail plan)."""
    client.post(
        f"/api/ui/clips/{C1}/layout",
        data={"style": "default", "face_follow_enabled": "false"},
    )
    detail = {
        row["clip_id"]: row
        for row in client.get(f"/api/ui/jobs/{JOB}").json()["clips"]
    }
    studio = _regions(client)
    for clip_id in (C1, C2):
        s, d = studio[clip_id], detail[clip_id]
        assert s["style_id"] == d["style_id"], clip_id
        assert s["font"] == (
            d["caption_overrides"] or {}
        ).get("font"), clip_id
        assert s["safe_zone_platform"] == (
            d["caption_overrides"] or {}
        ).get("safe_zone_platform"), clip_id
        assert s["layout_overrides"] == d["layout_overrides"], clip_id


def test_studio_carry_rides_the_id_gate(client):  # noqa: ANN001
    r = client.get("/api/ui/jobs/-badid/studio")
    assert r.status_code == 404


# ---------------------------------------------------------------------------
# D-F8-2 — the carry trap: WHY the loop must carry (hazard + guard pins)
# ---------------------------------------------------------------------------


def test_partial_layout_post_wipes_font_the_hazard_is_real(client):  # noqa: ANN001
    """The layer-replacement trap, pinned: ``apply_layout`` merges
    font/platform onto the clip's caption layer and a POST that does NOT
    carry them sets them to None — this is exactly why the F8 batch loop
    carries every clip's current font/platform/style (D-F8-2)."""
    base = f"/api/ui/clips/{C1}"
    assert client.post(
        f"{base}/caption", data={"font": "Montserrat ExtraBold", "size": "70"}
    ).status_code == 200
    # a PARTIAL layout POST: only the knob, no font/style carry
    r = client.post(f"{base}/layout", data={"score_threshold": "0.5"})
    assert r.status_code == 200, r.text
    row = {
        row["clip_id"]: row
        for row in client.get(f"/api/ui/jobs/{JOB}").json()["clips"]
    }[C1]
    assert (row["caption_overrides"] or {}).get("font") is None
    assert row["style_id"] is None  # style cleared too — honest trap


def test_carrying_everything_preserves_it_the_batch_shape(client):  # noqa: ANN001
    """The batch loop's EXACT request shape: carry style + font +
    platform + knobs → everything the user did not touch survives."""
    base = f"/api/ui/clips/{C2}"
    assert client.post(
        f"{base}/caption",
        data={
            "font": "Montserrat ExtraBold",
            "safe_zone_platform": "tiktok",
            "size": "70",
        },
    ).status_code == 200
    r = client.post(
        f"{base}/layout",
        data={
            "style": "compact",
            "font": "Montserrat ExtraBold",
            "safe_zone_platform": "tiktok",
            "face_follow_enabled": "true",
        },
    )
    assert r.status_code == 200, r.text
    row = {
        row["clip_id"]: row
        for row in client.get(f"/api/ui/jobs/{JOB}").json()["clips"]
    }[C2]
    caps = row["caption_overrides"] or {}
    assert row["style_id"] == "compact"
    assert caps.get("font") == "Montserrat ExtraBold"
    assert caps.get("safe_zone_platform") == "tiktok"
    assert caps.get("size") == 70
    assert row["layout_overrides"]["face_follow_enabled"] is True


# ---------------------------------------------------------------------------
# D-F8-3 / D-F8-1 — the frontend fences (source level, standing pattern)
# ---------------------------------------------------------------------------


def test_batch_section_exists_with_its_hooks():
    assert BATCH.is_file(), "components/BatchReframeSection.tsx must exist"
    src = BATCH.read_text(encoding="utf-8")
    for role in (
        "reframe-batch",
        "reframe-batch-clips",
        "reframe-batch-preview",
        "reframe-batch-plan",
        "reframe-batch-apply",
        "reframe-batch-results",
        "reframe-batch-summary",
    ):
        assert f'"{role}"' in src or f"'{role}'" in src, role
    stage = REFRAME.read_text(encoding="utf-8")
    assert "BatchReframeSection" in stage


def test_preview_computation_is_pure_zero_network():
    """D-F8-3: the preview is a PURE client function — no fetch, no
    POST helper, no await anywhere in its body (zero writes by
    construction; the CDP walk proves it against the disk)."""
    src = BATCH.read_text(encoding="utf-8")
    body = src.split("export function computeBatchPlan")[1].split("\n}")[0]
    for banned in ("fetch", "postApi", "postJson", "await", "XMLHttpRequest"):
        assert banned not in body, banned


def test_apply_is_gated_on_the_preview_two_phase():
    """D-F8-3: the APPLY button exists only behind the explicit
    confirm and stays disabled until a preview with changes exists."""
    src = BATCH.read_text(encoding="utf-8")
    assert "APPLY TO" in src  # the explicit-confirm label (BatchApplyPanel precedent)
    # the apply button's disabled gate names the preview state + the
    # changed-clip count (two-phase, not one-click)
    assert "plan === null" in src
    assert "changedCount === 0" in src


def test_apply_loop_is_per_clip_and_continues_past_failures():
    """D-F8-4: sequential per-clip requests; every clip's error is
    caught into a result row and the loop CONTINUES (honest partial
    failure — one 404/409/422 never stops the rest)."""
    src = BATCH.read_text(encoding="utf-8")
    body = src.split("async function applyAll")[1].split("\n  }")[0]
    assert "for (" in body  # sequential loop, not Promise.all (worker lock)
    assert "catch" in body
    assert "ok: false" in body  # a failure row, verbatim server text
    # no parallel fan-out against the single worker lock
    assert "Promise.all" not in src


def test_batch_requests_carry_the_current_layer():
    """D-F8-2: the layout request carries font + safe_zone_platform +
    style (the layer-replacement trap) and resolves untouched knobs to
    each clip's CURRENT value (keep-current-per-clip default)."""
    src = BATCH.read_text(encoding="utf-8")
    assert '"font"' in src
    assert '"safe_zone_platform"' in src
    assert '"style"' in src
    # format-only changes ride the DEDICATED mirror (no caption touch)
    assert "/format" in src
    # style/layout changes ride the ONE layout mirror
    assert "/layout" in src


def test_no_fake_undo_is_offered():
    """D-F8-4: the per-clip mirrors have no batch undo — the panel must
    not offer one (m9-13's undo belongs to the job-page batch lane)."""
    src = BATCH.read_text(encoding="utf-8")
    # no undo WIRO (the honest revert copy is present instead)
    assert "/undo" not in src
    assert "re-apply" in src or "previous values" in src


def test_studio_page_wires_the_refetch():
    """After a batch apply the page refetches the studio envelope (the
    ExportStage onMutated precedent) — the region formats update."""
    # export + reframe + source (SX-3 manual clip)
    assert STUDIO_PAGE.count("onMutated={load}") == 3
    stage = REFRAME.read_text(encoding="utf-8")
    assert "onMutated" in stage


def test_api_types_are_additive_optional():
    """A stale server degrades honestly: the four carry fields are
    OPTIONAL on UiStudioRegion (S7/F5 additive precedent)."""
    region = API_TS.split("export interface UiStudioRegion")[1].split("\n}")[0]
    for field in ("style_id?:", "font?:", "safe_zone_platform?:", "layout_overrides?:"):
        assert field in region, field


def test_committed_dist_carries_the_f8_hooks():
    bundle = "\n".join(
        p.read_text(encoding="utf-8", errors="ignore")
        for p in DIST_DIR.rglob("*.js")
    )
    assert "reframe-batch" in bundle


def test_real_dist_still_passes_the_ban_guard():
    """ONE SOURCE since SP-4 triage: tests/webdist.py (was copy-pasted in
    32 lane files, three drifted bodies). The pin stays per-lane; the
    implementation does not."""
    from webdist import assert_dist_ban_clean

    assert_dist_ban_clean()
