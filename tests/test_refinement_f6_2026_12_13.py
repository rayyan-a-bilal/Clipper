"""product-refinement F6 pins (card docs/spec/cards/
product-refinement-2026-12-13.md §F6, decisions D-F6-1…3).

Lane F6 = the Discover stage: gated wiring. The S6a eval verdict at
lane time is EVAL-PENDING, so per the card's PENDING branch this lane
ships the HONEST STATUS PANEL (what discovery is, D-S6a-1…5, eval bar
G1–G5, current status + how to unblock) and records the block in the
loop ledger. The BUILD sub-step stays user-gated.

  D-F6-1  the PENDING shape: a status panel, ZERO backend surface —
          no envelope field, no new fetch family, no contract shipping
          early (the additive ``discovery`` field belongs to the BUILD
          sub-step, if the verdict is GO). Contract-frozen pins below.
  D-F6-2  content contract: the pinned honest copy (Option A re-ranks
          the EXISTING M4 corpus, advisory/degrades-to-absent, the
          honest limit, D-S6a-1…5, G1–G5, EVAL-PENDING + reason,
          BLOCKED.md + studio-discovery.md §6–§8 pointers). No fake
          discovery entries, no prompt input implying a live pass.
  D-F6-3  verdict-reactive by construction: ONE static copy block with
          the ``discover-stage`` CDP hook; a GO/NO-GO verdict re-aims
          it in its own lane.

Frontend pins are source + committed-bundle level per the standing
pattern; interactive behaviour is the CDP real-browser check.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

UI_SRC = REPO / "src" / "clipper" / "web" / "ui" / "src"
DIST_DIR = REPO / "src" / "clipper" / "web" / "ui" / "dist"
STUDIO_PAGE = (UI_SRC / "pages" / "StudioPage.tsx").read_text(encoding="utf-8")
DISCOVER_STAGE = UI_SRC / "components" / "DiscoverStage.tsx"
API_TS = (UI_SRC / "lib" / "api.ts").read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# D-F6-1 — the stage replaces the stub; the contract stays frozen
# ---------------------------------------------------------------------------


def test_discover_stage_replaces_the_stub():
    assert DISCOVER_STAGE.is_file(), "components/DiscoverStage.tsx must exist"
    assert "DiscoverStage" in STUDIO_PAGE
    assert re.search(r'stage === "discover"', STUDIO_PAGE), (
        "the discover stage must be wired into the stage panel switch"
    )
    stubs_block = STUDIO_PAGE.split("const STUBS")[1].split("};")[0]
    assert "discover:" not in stubs_block, (
        "the discover stub must be REMOVED (F6's honest panel replaced it)"
    )
    # the S7 stub-survival pin in test_studio_s7 lives in that file; the
    # STUBS table itself must still exist for any future stub (structure).
    assert "const STUBS" in STUDIO_PAGE


def test_contract_frozen_no_premature_discovery_wiring():
    """D-F6-1: NOTHING ships early — no ``discovery`` envelope field,
    no artifact reader, no fetch. The BUILD sub-step (GO verdict only)
    owns all of that; a leaked wire here would fake the contract."""
    assert "discovery" not in API_TS, (
        "the studio envelope types must NOT carry a discovery field yet"
    )
    for rel in ("uimutate.py", "routes.py"):
        src = (REPO / "src" / "clipper" / "web" / rel).read_text(
            encoding="utf-8"
        )
        assert "discovery" not in src.lower(), (
            f"{rel} must not read or ship discovery data before the eval GO"
        )


# ---------------------------------------------------------------------------
# D-F6-2 — the honest content contract (pinned copy)
# ---------------------------------------------------------------------------


def test_discover_stage_states_the_pending_status():
    src = DISCOVER_STAGE.read_text(encoding="utf-8")
    # the status word itself + the concrete reason + the unblock path
    assert "EVAL-PENDING" in src
    assert "user-supervised" in src
    assert "BLOCKED.md" in src
    assert "studio-discovery.md" in src


def test_discover_stage_summarizes_the_design_and_eval_bar():
    src = DISCOVER_STAGE.read_text(encoding="utf-8")
    # what discovery IS: Option A re-ranks the EXISTING M4 corpus,
    # advisory, with the honest limit stated (no invented capabilities).
    assert "M4" in src
    assert "advisory" in src
    assert "rank" in src
    # the frozen decisions + the frozen eval bar, compactly named.
    for token in ("D-S6a-1", "D-S6a-5"):
        assert token in src, token
    for gate in ("G1", "G2", "G3", "G4", "G5"):
        assert gate in src, gate


def test_discover_stage_has_no_fake_data_surface():
    """D-F6-2: no fake UI over hypothetical data — the panel is static
    copy. No fetches, no mutations, no prompt input that would imply a
    live discovery pass, no ranked-row vocabulary."""
    src = DISCOVER_STAGE.read_text(encoding="utf-8")
    assert "getJson" not in src
    assert "postApi" not in src
    assert "<input" not in src
    assert "<textarea" not in src
    assert "<form" not in src
    # no per-candidate row furniture (the built stage's job, GO-only)
    assert "relevance" not in src
    assert "suggested_in" not in src


def test_discover_stage_carries_the_cdp_hook():
    src = DISCOVER_STAGE.read_text(encoding="utf-8")
    assert 'data-role="discover-stage"' in src


# ---------------------------------------------------------------------------
# committed bundle
# ---------------------------------------------------------------------------


def test_committed_dist_carries_the_f6_hook():
    bundle = "\n".join(
        p.read_text(encoding="utf-8", errors="ignore")
        for p in DIST_DIR.rglob("*.js")
    )
    assert "discover-stage" in bundle


def test_real_dist_still_passes_the_ban_guard():
    """ONE SOURCE since SP-4 triage: tests/webdist.py (was copy-pasted in
    32 lane files, three drifted bodies). The pin stays per-lane; the
    implementation does not."""
    from webdist import assert_dist_ban_clean

    assert_dist_ban_clean()
