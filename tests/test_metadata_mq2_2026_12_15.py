"""MQ-2 (Tier A) — fallback hygiene + contract compliance + no-regression.

Acceptance per `docs/spec/metadata-quality.md` §6 (FROZEN by MQ-1):

- G1 fallback hygiene: 0 lowercase/conjunction title starts when the
  transcript offers an earlier sentence/clause boundary; 0 dangling
  `,`/`-`/`(` endings; 0 hooks cutting a multiword idiom when a clause
  boundary exists (SX-6 RE-AIM: the hook-generation machinery is RETIRED —
  the idiom pin became "the fallback never produces a hook"). Fixture
  corpus = the census's sampled bad patterns.
- G2 contract compliance: `fallback_metadata(...)` output passes
  `validate_metadata` field rules for EVERY fixture transcript (incl.
  3-6 hashtags — closes census discovery D-4).
- G6 no-regression/drift: schema stays 1, pre-MQ legacy rows still parse
  (additive-only rule), quick/force no-LLM contracts unchanged (their
  pins live in test_m9d/test_clip_plans_stage and are implementation-
  driven), m10-13 override channel untouched (its pins untouched).

CPU-only, no LLM, no I/O beyond the pure module.
"""

import pytest

from clipper.metadata import (
    DESCRIPTION_MAX,
    HASHTAG_MAX,
    HASHTAG_MIN,
    TITLE_MAX,
    fallback_metadata,
    validate_metadata,
)
from clipper.models import ClipMetadata, ClipPlansArtifact, MetadataResponse

CAND = "jobx-c0001-0031"

# ---------------------------------------------------------------------------
# Fixture corpus — the census (§2 of the report) sampled-bad PATTERNS.
# (The real windows are unavailable post-hoc, so the fixtures reproduce
# each sampled pattern verbatim where the transcript text is known.)
# ---------------------------------------------------------------------------

# Mid-sentence start; a sentence boundary exists later ("... ass. I made ...").
F_MID_SENTENCE = "is one hot ass. I made over 10 dollars last week doing this"
# Conjunction-initial fragment; a SENTENCE boundary exists whose next word
# is a good start (D-MQ2-2 skips to it; a lowercase "what" after a clause
# comma would NOT qualify — covered by test_conjunction_without_good_start).
F_CONJUNCTION = ("But number 32 matters more than people think. A lot of "
                 "players skip the treasure hunting entirely")
# Dangling trailing comma (the Fantastic Four sample).
F_DANGLING = ("Before we see the Avengers, the Fantastic Four, "
              "they arrive at the bad place")
# Idiom cut: the old hook "hello team the hell are" cut "what the hell";
# a clause boundary exists after "team,".
F_IDIOM = "hello team, what the hell are you wearing right now"
# ASR number artifact (D-2): "1 ,500" must be mitigated, never amplified.
F_ASR = "About 1 ,500 men stayed for the last stand at the fortress gate"
# A clean sentence-start transcript (the good path must stay good).
F_CLEAN = ("Protein first, then sleep, then the rest. "
           "It is not glamorous, it is just the baseline.")
# Hostile: tiny words then one enormous word, no boundaries at all.
F_HOSTILE = "word word word " + "X" * 500
# Degenerate: no transcript text at all.
F_EMPTY = ""

FIXTURES = [
    F_MID_SENTENCE,
    F_CONJUNCTION,
    F_DANGLING,
    F_IDIOM,
    F_ASR,
    F_CLEAN,
    F_HOSTILE,
    F_EMPTY,
]
NICHES = ["", "   ", "science", "TED talks", "gaming highlights", "ai"]


def _meta(transcript: str, niche: str) -> ClipMetadata:
    return fallback_metadata(CAND, transcript, niche)


# ---------------------------------------------------------------------------
# G1 — fallback hygiene (100% on the fixture suite; deterministic code)
# ---------------------------------------------------------------------------


def test_g1_no_lowercase_or_conjunction_start_when_boundary_exists():
    # Mid-sentence start: a sentence boundary exists -> the title must
    # NOT start with "is".
    title = _meta(F_MID_SENTENCE, "science").title
    assert not title.startswith("is ")
    assert title.startswith("I made")
    # Conjunction-initial: a sentence boundary with a good start exists
    # -> must not start "But".
    title = _meta(F_CONJUNCTION, "science").title
    assert not title.startswith("But")
    assert title.startswith("A lot of players")


def test_conjunction_without_good_start_stays_honest():
    # D-MQ2-2: when NO boundary offers a good start (the next word after
    # "team," is lowercase), the fallback keeps word 0 — no fabrication.
    title = _meta("But in GTA 6, doing some of this you get the secret",
                  "gaming highlights").title
    assert title.startswith("But in GTA 6")


def test_g1_no_dangling_punctuation_endings():
    dangling = (",", "-", "(", ";", ":")
    for transcript in FIXTURES:
        for niche in NICHES:
            item = _meta(transcript, niche)
            for field in (item.title,):
                assert field.strip(), f"empty field for {transcript!r}/{niche!r}"
                assert not field.rstrip().endswith(
                    dangling
                ), f"dangling {field!r} for {transcript!r}/{niche!r}"


def test_g1_no_dangling_comma_title():
    # The census sample: 'Before we see the Avengers, the Fantastic Four,'
    title = _meta(F_DANGLING, "science").title
    assert title == "Before we see the Avengers"


def test_g1_hook_machinery_retired_sx6():
    # SX-6 RE-AIM (D-SX6-3, supersedes D-MQ2-4): the hookline feature is
    # gone — the fallback no longer generates ANY hook, so the old
    # idiom-cut hazard ("hello team the hell are") cannot recur.
    assert _meta(F_IDIOM, "science").hook_overlay is None


def test_g1_asr_artifact_mitigated_not_amplified():
    for niche in NICHES:
        item = _meta(F_ASR, niche)
        assert "1,500" in item.title
        assert "1 ,500" not in item.title
        assert "1 ,500" not in item.description


def test_g1_clean_transcript_unchanged_shape():
    # The good path: a capital non-conjunction start keeps word 0.
    item = _meta(F_CLEAN, "fitness")
    assert item.title.startswith("Protein first, then sleep")


# ---------------------------------------------------------------------------
# G2 — contract compliance: fallback output ALWAYS passes validate_metadata
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("transcript", FIXTURES)
@pytest.mark.parametrize("niche", NICHES)
def test_g2_fallback_output_validates(transcript, niche):
    item = _meta(transcript, niche)
    # The REAL enforcement path — not a restatement of the rules.
    assert validate_metadata(MetadataResponse(items=[item]), [CAND]) == [item]
    assert len(item.title) <= TITLE_MAX
    assert item.hook_overlay is None  # SX-6: zero-is-valid, never generated
    assert len(item.description) <= DESCRIPTION_MAX
    assert HASHTAG_MIN <= len(item.hashtags) <= HASHTAG_MAX


def test_g2_hashtag_shape_rules():
    for transcript in FIXTURES:
        for niche in NICHES:
            for tag in _meta(transcript, niche).hashtags:
                assert tag.startswith("#")
                assert len(tag) >= 2
                assert not any(c.isspace() for c in tag)


def test_hashtags_niche_first_then_topic_then_pad():
    item = _meta(F_CLEAN, "science")
    assert item.hashtags[0] == "#science"
    assert HASHTAG_MIN <= len(item.hashtags) <= HASHTAG_MAX
    # Multiword niche splits into tokens.
    tags = _meta(F_CLEAN, "TED talks").hashtags
    assert "#ted" in tags and "#talks" in tags
    # Empty niche on a topic-rich transcript: topics fill the list first
    # (D-MQ2-5 order niche -> topic -> pad), still >= 3.
    empty = _meta(F_CLEAN, "").hashtags
    assert len(empty) >= HASHTAG_MIN
    # Pad pool ONLY when niche+topics run short (no usable words):
    pads = _meta("it is a", "").hashtags
    assert pads == ["#clip", "#viral", "#video"]


# SP-4 triage: test_fallback_deterministic was DELETED from this file as
# redundant — test_metadata.py::test_fallback_deterministic pins the same
# property (fallback_metadata is a pure function: same-input ⇒ same-output +
# same JSON) with the canonical fixtures; a second input here pinned the
# idiom, not the contract. The G-gate pins around it are untouched.


# ---------------------------------------------------------------------------
# G6 — no-regression / additive-only rule
# ---------------------------------------------------------------------------


def test_schema_version_fence_stays_1():
    # MQ-2 changes NO model and NO schema (additive-only rule, D-MQ2-10).
    assert ClipPlansArtifact(plans=[]).schema_version == 1


def test_pre_mq_legacy_rows_still_parse():
    # Shape replicas of census rows (the LIVE-posted Avengers fragment
    # title + a forced-clip fallback row with ONE hashtag). MQ-2 must not
    # make pre-MQ artifacts unreadable: models are untouched, so these
    # parse exactly as before.
    legacy_live = {
        "cand_id": "20617b0e-clip01",
        "title": "from our codex what do you think hmm",
        "hook_overlay": "from our codex what do",
        "description": "from our codex what do you think hmm the credits "
                       "scene after the post credits",
        "hashtags": ["#avengers"],
    }
    legacy_forced = {
        "cand_id": "ee921e39-clip04",
        "title": "But in GTA 6, doing some of this",
        "hook_overlay": "But in GTA 6, doing",
        "description": "But in GTA 6, doing some of this you get the "
                       "secret vehicle",
        "hashtags": ["#gta6"],
    }
    for row in (legacy_live, legacy_forced):
        item = ClipMetadata(**row)
        assert item.title == row["title"]
        assert len(item.hashtags) == 1  # the D-4 violation shape still READS


def test_description_truncation_backs_off_to_word_boundary():
    long_transcript = "alpha beta gamma delta " * 40  # 840 chars, no punctuation
    item = _meta(long_transcript, "science")
    assert len(item.description) <= DESCRIPTION_MAX
    assert not item.description.endswith(" ")
    # Verbatim when it fits (byte-exact legacy pins depend on this).
    short = "alpha beta gamma"
    assert _meta(short, "science").description == short


def test_degenerate_transcript_defaults_are_honest_and_valid():
    # D-MQ2-9: an empty transcript yields deterministic NON-EMPTY fields
    # (the old empty-title shape failed the field rules — G2 is 100%).
    item = _meta(F_EMPTY, "science")
    assert item.title == "science clip"
    assert item.hook_overlay is None  # SX-6: the "Quick clip" hook is gone
    assert item.description.strip()
    assert _meta(F_EMPTY, "").title == "Clip"


def test_hostile_input_stays_within_limits():
    item = _meta(F_HOSTILE, "niche")
    assert len(item.title) <= TITLE_MAX
    assert item.hook_overlay is None  # SX-6: no hook, ever
    assert len(item.description) <= DESCRIPTION_MAX
    assert item.description.startswith("word word word")
