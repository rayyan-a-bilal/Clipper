"""M5c — clip metadata: pure validation, deterministic fallback, request builder.

M5C-3 scope (PURE — no I/O, no LLM, no stage/script wiring):

- `validate_metadata(response, selected_cand_ids)` — enforce the metadata
  contract exactly: one `ClipMetadata` per selected `cand_id`, no extras or
  duplicates, all field limits (title / description / hashtags) bounded;
  a PRESENT legacy `hook_overlay` (SX-6 kept it optional on the model)
  stays policed by the MQ word/char rules. Structural violations raise
  `ValueError` (the future `clip_plans` stage uses this to trigger LLM retry).
- `fallback_metadata(cand_id, transcript, niche)` — deterministic, within-limits
  fallback used after retries are exhausted. Metadata failure must NEVER
  fail the job (docs/spec/m5.md, M5 rules). MQ-2 Tier A (card
  `docs/spec/cards/metadata-quality-2026-12-15.md` §1.1, decisions
  D-MQ2-1…10): sentence/clause-aware title cuts, 3–6 deterministic
  hashtags — the output ALWAYS passes `validate_metadata`'s field rules
  (closes census discovery D-4). SX-6 (hookline removal, 2026-12-16,
  D-SX6-3): the fallback no longer GENERATES a hook — `hook_overlay` is
  always None (the D-MQ2-4 hook-cut machinery is retired).
- `build_metadata_request(selected)` — compact JSON request payload
  containing ONLY `cand_id`, `transcript`, `niche`, `duration_s` per clip.
  The full-video transcript must never appear here: the metadata call sees
  only the selected clips' final transcripts.

Field limits mirror `prompts.py::METADATA_SYSTEM` (single source of the
prompt; these constants are the single source of code-side enforcement).
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping

from .models import ClipMetadata, MetadataResponse

# --- Field limits (must match prompts.METADATA_SYSTEM) ---------------------
TITLE_MAX = 80
# SX-6: HOOK_MAX_* stay as LEGACY enforcement — rows that still carry a
# hook_overlay are held to the old MQ limits; new rows never do.
HOOK_MAX_WORDS = 6
HOOK_MAX_CHARS = 40
DESCRIPTION_MAX = 300
HASHTAG_MIN = 3
HASHTAG_MAX = 6

# --- Fallback shapes (deterministic, within limits) ------------------------
FALLBACK_TITLE_WORDS = 8
# SX-6 (D-SX6-3): FALLBACK_HOOK_WORDS retired with _hook_body — the
# fallback no longer generates a hookline.
FALLBACK_DESCRIPTION_CHARS = 200
# MQ-2 (D-MQ2-2): how far to scan for a better title-start boundary when
# the window opens mid-sentence (lowercase / bare-conjunction first word).
FALLBACK_TITLE_LOOKAHEAD = 12
# MQ-2 (D-MQ2-5): topic tags need >= this many chars; the deterministic
# pad pool tops the list up to HASHTAG_MIN when niche/topics run short.
FALLBACK_TOPIC_TAG_MIN_LEN = 4
FALLBACK_HASHTAG_PAD = ("clip", "viral", "video")

# MQ-2 (D-MQ2-2): the G1 frozen conjunction list (report §6) — a title
# must not open on these when the transcript offers a better boundary.
_CONJUNCTIONS = frozenset({"but", "so", "and", "well", "because", "also"})
# Sentence vs clause terminators; the dangling-tail set is what G1 bans at
# the END of a title/hook (plus the quote/paren tails that expose it).
_SENTENCE_END = (".", "!", "?", "…")
_CLAUSE_END = (",", ";", ":", "—", "–", "-", ")")
_BOUNDARY_END = _SENTENCE_END + _CLAUSE_END
_DANGLING_TAIL = ",;:—–-()\"'"

# MQ-2 (D-MQ2-5): topic-tag stopword filter — function words make junk
# tags; content words (nouns/verbs/adjectives) make honest ones.
_TAG_STOPWORDS = frozenset({
    "about", "actually", "all", "also", "anything", "are", "around", "ask",
    "back", "because", "been", "before", "being", "below", "between", "but",
    "came", "can", "cannot", "could", "did", "do", "does", "doing", "done",
    "down", "during", "even", "ever", "every", "everything", "find", "for",
    "from", "get", "gets", "getting", "give", "given", "go", "goes", "going",
    "gonna", "got", "great", "guys", "had", "has", "have", "having", "her",
    "here", "him", "his", "how", "into", "its", "just", "know", "like",
    "made", "make", "makes", "many", "may", "maybe", "mean", "means", "might",
    "more", "most", "much", "must", "never", "new", "now", "okay", "old",
    "once", "one", "our", "out", "please", "really", "said", "says", "see",
    "she", "should", "so", "some", "something", "still", "take", "tell",
    "than", "that", "the", "their", "them", "then", "there", "these",
    "they", "thing", "things", "think", "this", "those", "through", "want",
    "was", "way", "ways", "well", "were", "what", "when", "where", "which",
    "will", "with", "won", "would", "yeah", "yes", "yet", "you", "your",
})

# D-MQ2-7: the ASR digit-spacing artifact ("1 ,500") — MITIGATED here
# (never upstream; that stays M2 per census discovery D-2).
_ASR_NUMBER_COMMA = re.compile(r"(?<=\d)\s*,\s*(?=\d)")

# Whitelist of per-clip fields allowed in the metadata request payload.
REQUEST_CLIP_KEYS = ("cand_id", "duration_s", "niche", "transcript")


def _check_text(cand_id: str, name: str, value: str, maximum: int) -> None:
    """Non-empty, within `maximum` chars — ValueError otherwise."""
    if not value.strip():
        raise ValueError(f"{cand_id}: {name} is empty")
    if len(value) > maximum:
        raise ValueError(
            f"{cand_id}: {name} is {len(value)} chars (max {maximum})"
        )


def _check_hook(cand_id: str, value: str) -> None:
    if (
        not value.strip()
        or len(value.split()) > HOOK_MAX_WORDS
        or len(value) > HOOK_MAX_CHARS
    ):
        raise ValueError(
            f"{cand_id}: hook_overlay must be 1-{HOOK_MAX_WORDS} words "
            f"and <= {HOOK_MAX_CHARS} chars"
        )


def _check_hashtags(cand_id: str, hashtags: list[str]) -> None:
    if not HASHTAG_MIN <= len(hashtags) <= HASHTAG_MAX:
        raise ValueError(
            f"{cand_id}: {len(hashtags)} hashtags "
            f"({HASHTAG_MIN}-{HASHTAG_MAX} required)"
        )
    for tag in hashtags:
        if len(tag) < 2 or not tag.startswith("#") or any(c.isspace() for c in tag):
            raise ValueError(
                f"{cand_id}: invalid hashtag {tag!r} "
                "(must start with '#' and contain no spaces)"
            )


def validate_metadata(
    response: MetadataResponse, selected_cand_ids: list[str]
) -> list[ClipMetadata]:
    """Validate a metadata response against the selected clips.

    Requires EXACTLY one item per selected `cand_id` (no extras, no
    duplicates, no omissions) and enforces every field limit.
    Returns the items as a list; raises `ValueError` on any violation.
    """
    items = response.items
    if len(items) != len(selected_cand_ids):
        raise ValueError(
            f"metadata returned {len(items)} item(s), "
            f"expected {len(selected_cand_ids)}"
        )

    by_id: dict[str, ClipMetadata] = {}
    for item in items:
        if item.cand_id in by_id:
            raise ValueError(f"duplicate metadata for cand_id {item.cand_id!r}")
        by_id[item.cand_id] = item

    expected = set(selected_cand_ids)
    missing = sorted(expected - set(by_id))
    extra = sorted(set(by_id) - expected)
    if missing or extra:
        raise ValueError(
            f"metadata clip mismatch: missing={missing}, extra={extra}"
        )

    for item in items:
        _check_text(item.cand_id, "title", item.title, TITLE_MAX)
        # SX-6 (D-SX6-3): legacy tolerance — hook_overlay is optional now;
        # when a row DOES carry one (pre-SX-6 artifacts), the MQ rules
        # still police it instead of silently accepting garbage.
        if item.hook_overlay is not None:
            _check_hook(item.cand_id, item.hook_overlay)
        _check_text(item.cand_id, "description", item.description, DESCRIPTION_MAX)
        _check_hashtags(item.cand_id, item.hashtags)
    return items


def _mitigate_asr_spacing(text: str) -> str:
    """D-MQ2-7: '1 ,500' -> '1,500' (mitigation only, never amplification)."""
    return _ASR_NUMBER_COMMA.sub(",", text)


def _sanitize_tag(word: str) -> str | None:
    """A hashtag-safe token or None: pure alnum, >= 2 chars, not a stopword.

    Words with internal punctuation ("don't", "R&D") are REFUSED — a tag
    like #dont is worse than no tag (the pad pool covers the count).
    """
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9]*", word):
        return None
    tag = word.lower()
    if len(tag) < 2 or len(tag) > 24 or tag in _TAG_STOPWORDS:
        return None
    return tag


def _is_bad_start(word: str) -> bool:
    """D-MQ2-2: lowercase-first or a bare conjunction from the G1 list."""
    return word[0].islower() or word.lower().strip(".,;:!?…\"'(") in _CONJUNCTIONS


def _title_start(words: list[str]) -> int:
    """First word index for the title.

    Word 0 unless it opens lowercase / on a bare conjunction AND the
    transcript offers a sentence/clause boundary within the lookahead
    whose next word is a good start (G1: 0 bad starts WHEN a boundary
    exists; no boundary -> word 0 stays, honestly).
    """
    if not words or not _is_bad_start(words[0]):
        return 0
    limit = min(len(words), 1 + FALLBACK_TITLE_LOOKAHEAD)
    for i in range(1, limit):
        prev = words[i - 1]
        if prev.endswith(_BOUNDARY_END) and not _is_bad_start(words[i]):
            return i
    return 0


def _trim_dangling(text: str) -> str:
    """G1: no title/hook may end on a dangling , ; : dash ( or quote."""
    return text.rstrip().rstrip(_DANGLING_TAIL).rstrip()


def _char_clamp(text: str, maximum: int) -> str:
    """Clip to `maximum` chars, backing off to a word boundary when possible."""
    if len(text) <= maximum:
        return text
    cut = text[:maximum]
    space = cut.rfind(" ")
    if space > 0:
        cut = cut[:space]
    return _trim_dangling(cut)


def _title_body(words: list[str], start: int) -> str:
    """Up to FALLBACK_TITLE_WORDS words, ending early at the first boundary
    at-or-after the 3rd word (a 1-2-word title from 'Hello,' is not a title)."""
    end = min(len(words), start + FALLBACK_TITLE_WORDS)
    for j in range(start + 2, end):
        if words[j].endswith(_BOUNDARY_END):
            end = j + 1
            break
    return " ".join(words[start:end])


def _description_body(transcript: str) -> str:
    """D-MQ2-6: first FALLBACK_DESCRIPTION_CHARS chars — verbatim when it
    fits; when truncated, back off to a word boundary + trim the tail."""
    text = transcript[:FALLBACK_DESCRIPTION_CHARS]
    if len(transcript) > FALLBACK_DESCRIPTION_CHARS:
        space = text.rfind(" ")
        if space > 0:
            text = text[:space]
        text = _trim_dangling(text)
    return text.strip()


def _fallback_hashtags(niche: str, words: list[str]) -> list[str]:
    """D-MQ2-5: 3-6 deterministic tags — niche tokens first, then topic
    tags (frequency rank, first-appearance tiebreak), then the fixed pad
    pool. ALWAYS satisfies _check_hashtags (closes census D-4)."""
    tags: list[str] = []

    def _add(tag: str | None) -> None:
        if tag and len(tags) < HASHTAG_MAX and f"#{tag}" not in tags:
            tags.append(f"#{tag}")

    for part in re.split(r"[^0-9A-Za-z]+", niche):
        if len(part) >= 2 and part.lower() not in _TAG_STOPWORDS:
            _add(part.lower())

    counts: dict[str, int] = {}
    first_seen: dict[str, int] = {}
    for idx, word in enumerate(words):
        tag = _sanitize_tag(word)
        if tag is None:
            continue
        counts[tag] = counts.get(tag, 0) + 1
        first_seen.setdefault(tag, idx)
    for tag in sorted(counts, key=lambda t: (-counts[t], first_seen[t])):
        if len(tags) >= HASHTAG_MAX:
            break
        if len(tag) >= FALLBACK_TOPIC_TAG_MIN_LEN:
            _add(tag)

    for pad in FALLBACK_HASHTAG_PAD:
        if len(tags) >= HASHTAG_MIN:
            break
        _add(pad)
    return tags


def fallback_metadata(cand_id: str, transcript: str, niche: str) -> ClipMetadata:
    """Deterministic within-limits metadata fallback (no LLM). MQ-2 Tier A.

    - title: sentence/clause-aware cut from the first GOOD start (no
      mid-sentence / bare-conjunction opens when a better boundary
      exists), up to FALLBACK_TITLE_WORDS words, early boundary end,
      dangling tail trimmed, word-boundary char clamp (D-MQ2-2/3)
    - hook_overlay: ALWAYS None (SX-6, D-SX6-3 — the hookline feature is
      gone; D-MQ2-4's hook-cut machinery is retired with it)
    - description: first FALLBACK_DESCRIPTION_CHARS chars, word-boundary
      backed-off when truncated (D-MQ2-6)
    - hashtags: 3-6 deterministic niche/topic/pad tags (D-MQ2-5)
    - degenerate transcript (no words): deterministic non-empty defaults
      (D-MQ2-9) — the output ALWAYS passes validate_metadata's field rules
    """
    transcript = _mitigate_asr_spacing(transcript or "")
    niche = (niche or "").strip()
    words = transcript.split()
    hashtags = _fallback_hashtags(niche, words)

    if not words:
        return ClipMetadata(
            cand_id=cand_id,
            title=f"{niche} clip" if niche else "Clip",
            description="Auto-generated clip metadata — no transcript text.",
            hashtags=hashtags,
        )

    start = _title_start(words)
    title = _char_clamp(_trim_dangling(_title_body(words, start)), TITLE_MAX)
    description = _description_body(transcript)

    # D-MQ2-9 degenerate guards: extraction can only come back empty on
    # punctuation-only text — fall to the honest deterministic defaults.
    if not title.strip():
        title = f"{niche} clip" if niche else "Clip"
    if not description.strip():
        description = "Auto-generated clip metadata — no transcript text."

    return ClipMetadata(
        cand_id=cand_id,
        title=title,
        description=description,
        hashtags=hashtags,
    )


def build_metadata_request(selected: list[Mapping]) -> str:
    """Compact JSON request payload for the metadata call.

    `selected` is a list of per-clip mappings; ONLY the whitelisted keys
    (`cand_id`, `transcript`, `niche`, `duration_s`) are carried through —
    anything else (e.g. the full video transcript) is dropped. Input order
    is preserved; the output is a single compact JSON string.
    """
    clips = [
        {key: clip[key] for key in REQUEST_CLIP_KEYS if key in clip}
        for clip in selected
    ]
    return json.dumps({"clips": clips}, separators=(",", ":"))
