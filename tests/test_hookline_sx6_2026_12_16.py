"""hookline removal SX-6 (2026-12-16) — pins for D-SX6-1…7.

The user killed the hookline overlay feature. These pins freeze the removal
shape: the metadata prompt never emits a hook; the fallback never produces
one; the models default it to None (legacy rows/responses still parse); the
producer copy channel carries zero-is-valid None; and the SCORING hook axis
plus the CaptionsStage burn knob stay untouched (fences).
"""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from clipper.metadata import (
    HOOK_MAX_CHARS,
    HOOK_MAX_WORDS,
    fallback_metadata,
    validate_metadata,
)
from clipper.models import (
    ClipMetadata,
    ClipPlan,
    ClipPlansArtifact,
    MetadataResponse,
)
from clipper.prompts import METADATA_SYSTEM, SCORING_SYSTEM

# ---------------------------------------------------------------------------
# D-SX6-2 — the metadata prompt is hook-free; the scoring prompt is FENCED
# ---------------------------------------------------------------------------

def test_metadata_prompt_has_no_hook_surface():
    assert "hook" not in METADATA_SYSTEM.lower()


def test_metadata_prompt_schema_lists_only_the_four_fields():
    schema_line = next(
        ln
        for ln in METADATA_SYSTEM.splitlines()
        if "cand_id" in ln and "items" in ln
    )
    assert '{ "cand_id", "title", "description", "hashtags" }' in schema_line


def test_scoring_prompt_hook_axis_is_fenced_untouched():
    # D-SX6-6: selection still scores hooks — removing the METADATA field
    # must not touch SCORING_SYSTEM by a single byte.
    assert "hook: 0-2" in SCORING_SYSTEM
    assert '"hook"' in SCORING_SYSTEM  # the scoring output schema keeps it


def test_scoring_hook_weight_is_untouched():
    from clipper import scoring

    assert scoring.W_HOOK == 0.30


# ---------------------------------------------------------------------------
# D-SX6-3 — the fallback never produces a hook; legacy hooks still validate
# ---------------------------------------------------------------------------

def test_fallback_never_produces_a_hook():
    for cand, text, niche in [
        (
            "job1-c1",
            "The coach explains the first three weeks. "
            "It is boring work, but it works.",
            "fitness",
        ),
        ("job1-c2", "", "science"),  # degenerate
        ("job1-c3", "word " * 60, "niche"),  # hostile
    ]:
        item = fallback_metadata(cand, text, niche)
        assert item.hook_overlay is None


def test_fallback_keeps_mq2_title_and_description_quality():
    # The MQ-2 work is orthogonal — the title/description half is untouched.
    item = fallback_metadata(
        "job1-c1",
        "But in GTA 6, doing some of this you get the secret vehicle",
        "gaming highlights",
    )
    assert item.title.startswith("A lot of players") or item.title.startswith(
        "But in GTA 6"
    )
    assert item.description.strip()


def test_validate_accepts_hookless_metadata():
    item = ClipMetadata(
        cand_id="job1-c1",
        title="An honest 60-second lesson",
        description="The coach explains the first three weeks. "
        "It is boring work, but it works.",
        hashtags=["#fitness", "#nutrition", "#coach"],
    )
    assert validate_metadata(
        MetadataResponse(items=[item]), ["job1-c1"]
    ) == [item]


def test_validate_still_enforces_legacy_hooks():
    # Legacy rows CAN carry a hook (D-SX6-1) — the MQ rules keep policing
    # them instead of silently accepting garbage.
    base = {
        "cand_id": "job1-c1",
        "title": "An honest 60-second lesson",
        "description": "The coach explains the first three weeks.",
        "hashtags": ["#fitness", "#nutrition", "#coach"],
    }
    ok = ClipMetadata(**base, hook_overlay="The part nobody tells you")
    assert validate_metadata(MetadataResponse(items=[ok]), ["job1-c1"])

    with pytest.raises(ValueError, match="hook"):
        validate_metadata(
            MetadataResponse(
                items=[
                    ClipMetadata(
                        **base,
                        hook_overlay="word " * (HOOK_MAX_WORDS + 1),
                    )
                ]
            ),
            ["job1-c1"],
        )
    with pytest.raises(ValueError, match="hook"):
        validate_metadata(
            MetadataResponse(
                items=[ClipMetadata(**base, hook_overlay="x" * (HOOK_MAX_CHARS + 1))]
            ),
            ["job1-c1"],
        )
    with pytest.raises(ValueError, match="hook"):
        validate_metadata(
            MetadataResponse(items=[ClipMetadata(**base, hook_overlay="   ")]),
            ["job1-c1"],
        )


# ---------------------------------------------------------------------------
# D-SX6-1 — models: hookless parses, legacy parses, required fields stay
# ---------------------------------------------------------------------------

def test_clip_metadata_parses_hookless_json():
    row = {
        "cand_id": "job1-c1",
        "title": "A title",
        "description": "A description that is long enough.",
        "hashtags": ["#a", "#b", "#c"],
    }
    item = ClipMetadata(**row)
    assert item.hook_overlay is None
    # Round-trip stays hook-free (key present, value null — zero-is-valid).
    assert json.loads(item.model_dump_json())["hook_overlay"] is None


def test_clip_metadata_legacy_hook_still_parses():
    row = {
        "cand_id": "job1-c1",
        "title": "A title",
        "hook_overlay": "Legacy hook",
        "description": "A description that is long enough.",
        "hashtags": ["#a", "#b", "#c"],
    }
    assert ClipMetadata(**row).hook_overlay == "Legacy hook"


def test_metadata_response_still_requires_the_core_fields():
    with pytest.raises(ValidationError):
        MetadataResponse(items=[{"cand_id": "x"}])


def _plan_base(**over):
    base = {
        "clip_id": "job1-clip01",
        "job_id": "job1",
        "start": 0.0,
        "end": 60.0,
        "layout": "center_crop",
        "crop_path": [],
        "weighted_score": 1.0,
        "title": "A title",
        "description": "A description that is long enough.",
        "hashtags": ["#a", "#b", "#c"],
    }
    base.update(over)
    return base


def test_clip_plan_parses_without_hook_overlay():
    plan = ClipPlan.model_validate(_plan_base())
    assert plan.hook_overlay is None


def test_clip_plan_legacy_hook_preserved():
    plan = ClipPlan.model_validate(_plan_base(hook_overlay="Legacy hook"))
    assert plan.hook_overlay == "Legacy hook"


def test_clip_plans_schema_version_unchanged():
    assert ClipPlansArtifact(plans=[]).schema_version == 1


# ---------------------------------------------------------------------------
# D-SX6-5 — the stage producer copies the None through (zero-is-valid)
# ---------------------------------------------------------------------------

def test_build_plans_copies_none_hook_from_fallback():
    from clipper.stages.select import _build_plans

    meta = fallback_metadata(
        "job1-c1",
        "The coach explains the first three weeks. "
        "It is boring work, but it works.",
        "saas",
    )
    ranked = SimpleNamespace(
        cand_id="job1-c1", refined_start=10.0, refined_end=45.0,
        weighted=1.0,
    )
    plans = _build_plans("job1", [ranked], [meta])
    plan = plans[0]
    assert plan.hook_overlay is None


# ---------------------------------------------------------------------------
# D-SX6-4 — the editor envelope stops shipping the field; the SPA type too
# ---------------------------------------------------------------------------

def test_editor_envelope_has_no_hook_overlay(tmp_path, monkeypatch):
    from tests import test_m9g_mutations as m9g

    env = m9g.env.__wrapped__(tmp_path, monkeypatch)
    client = TestClient(env["app"])
    clip = client.get(f"/api/ui/clips/{m9g.C1}/editor").json()["clip"]
    assert "hook_overlay" not in clip


def test_api_ts_type_has_no_hook_overlay():
    api_ts = (
        Path(__file__).resolve().parent.parent
        / "src" / "clipper" / "web" / "ui" / "src" / "lib" / "api.ts"
    )
    assert "hook_overlay" not in api_ts.read_text()


def test_captions_stage_hook_knob_is_fenced_untouched():
    # D-SX6-7: the burn knob is a different feature (M7i-1) — not this lane.
    src = (
        Path(__file__).resolve().parent.parent
        / "src" / "clipper" / "web" / "ui" / "src" / "components"
        / "CaptionsStage.tsx"
    )
    assert "hook_enabled" in src.read_text()
