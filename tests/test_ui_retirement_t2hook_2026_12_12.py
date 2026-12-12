"""Lane A3 (card ui-retirement-2026-12-12, T2 item (a2)) — M7i-1:
the auto-burned hook overlay is GONE from `words_to_ass`.

User directive 2026-12-12: "that title above the clips … I also want gone.
That should be handled by the user at studio time if they want." The
`hook_overlay` metadata field stays as DATA (M5c/M9/QC surfaces untouched);
the future studio S5 text lane is the opt-in. Spec: docs/spec/m7.md M7i-1.

CPU-only; no ffmpeg/GPU/network (the render assay is a MANUAL M7g-pattern
check recorded in the card, not a test).
"""

import pytest

from clipper.captions import ass_to_events, words_to_ass
from clipper.config import Config
from clipper.models import ClipPlan, FormatPreset, Layout, Word

JOB = "t2hook"


def _words():
    return [
        Word(start=10.5, end=11.0, text="hello", prob=0.99),
        Word(start=11.2, end=11.8, text="wide", prob=0.99),
        Word(start=12.0, end=12.5, text="world", prob=0.99),
    ]


def _plan(fmt=FormatPreset.tiktok, hook="THIS CHANGES EVERYTHING"):
    return ClipPlan(
        clip_id=f"{JOB}-clip01", job_id=JOB, start=10.0, end=40.0,
        layout=Layout.center_crop, crop_path=[], weighted_score=8.0,
        title="t", hook_overlay=hook, description="", hashtags=[],
        status="pending_qc",
        format=fmt,
    )


def _events(ass_text):
    out = []
    for line in ass_text.splitlines():
        if not line.startswith("Dialogue:"):
            continue
        parts = line[len("Dialogue:"):].strip().split(",", 9)
        out.append({"style": parts[3], "text": parts[9]})
    return out


# ------------------------------------------------------------------ removal --


def test_no_hook_event_even_with_nonempty_overlay_tiktok():
    ass = words_to_ass(_words(), _plan(), Config())
    assert not [e for e in _events(ass) if e["style"] == "Hook"]
    assert "Hook,," not in ass
    assert "THIS CHANGES EVERYTHING" not in ass


def test_no_hook_style_line_any_format():
    for fmt in (FormatPreset.tiktok, FormatPreset.landscape,
                FormatPreset.square):
        ass = words_to_ass(_words(), _plan(fmt=fmt), Config())
        assert not [ln for ln in ass.splitlines()
                    if ln.startswith("Style: Hook,")], fmt
        assert not [e for e in _events(ass) if e["style"] == "Hook"], fmt


def test_caption_events_unaffected_by_hook_removal():
    """The karaoke signature survives: same words, same \\kf tags."""
    ass = words_to_ass(_words(), _plan(hook="a hook"), Config())
    caps = [e for e in _events(ass) if e["style"] == "Caption"]
    joined = " ".join(e["text"] for e in caps)
    for w in ("hello", "wide", "world"):
        assert joined.count(w) == 1  # M7h: exactly once per word
    assert r"\kf" in joined
    assert "&H00FFFF&" in ass and "&HFFFFFF&" in ass  # style colors


def test_hook_overlay_field_stays_as_data():
    """M7i-1 keeps the METADATA field: ClipPlan still round-trips it."""
    plan = _plan(hook="kept as data")
    rebuilt = ClipPlan.model_validate(plan.model_dump())
    assert rebuilt.hook_overlay == "kept as data"
    # the generator simply ignores it
    ass = words_to_ass(_words(), rebuilt, Config())
    assert "kept as data" not in ass


def test_empty_hook_also_no_hook_surface():
    ass = words_to_ass(_words(), _plan(hook=""), Config())
    assert "Style: Hook," not in ass
    assert not [e for e in _events(ass) if e["style"] == "Hook"]


def test_determinism_byte_identical_after_removal():
    words, plan = _words(), _plan()
    a = words_to_ass(words, plan, Config())
    b = words_to_ass(list(words), plan, Config())
    assert a == b


# ------------------------------------------------- legacy docs stay parseable --


def test_legacy_ass_with_hook_events_still_parses():
    """ass_to_events is generic (zero-is-valid): a captions.ass rendered
    BEFORE M7i-1 still contains a Hook event + style; the R3 editor must
    keep showing exactly what was burned in."""
    legacy_hook_style = (
        "Style: Hook,Montserrat ExtraBold,72,&HFFFFFF&,&HFFFFFF&,"
        "&H80000000&,&H00000000&,1,0,0,0,100,100,0,0,1,4,0,8,150,150,"
        "220,1\n"
    )
    ass = words_to_ass(_words(), _plan(), Config())
    legacy = ass.replace("[Events]", legacy_hook_style + "\n[Events]", 1)
    legacy += "Dialogue: 0,0:00:00.00,0:00:02.50,Hook,,0,0,0,,BIG LEGACY HOOK\n"
    parsed = ass_to_events(legacy)
    styles = [e["style"] for e in parsed["events"]]
    assert "Hook" in styles  # the legacy event still parses
    hook = next(e for e in parsed["events"] if e["style"] == "Hook")
    assert hook["lines"][0][0]["text"] == "BIG LEGACY HOOK"


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(pytest.main([__file__, "-v"]))
