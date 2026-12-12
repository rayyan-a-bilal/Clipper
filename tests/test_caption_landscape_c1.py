"""Post-deploy lane C1 (2026-12-10) — landscape/square captions stop
looking like a TikTok karaoke stack.

User report after the P1–P4 deploy: "when we choose landscape mode ... the
video still puts subtitles in kind of a tiktok layout, I don't want that,
landscape mode should put the subtitles properly."

Root cause: Q4 scaled the TIKTOK geometry (font 88, margin_v 450 — captions
floating ~23% up the frame — 20-char lines, 4-word groups) by a single
uniform factor for every non-tiktok preset. On 1920x1080 that produced
short stubby karaoke lines hovering mid-frame: the short-form look, just
smaller.

This lane gives non-tiktok presets PROPER lower-third subtitle geometry
derived from the frame itself:
  - font  ≈ 4.6% of frame height   (50px @ 1080p — subtitle scale)
  - MarginV ≈ 5% of height         (54px — a bottom band, not mid-frame)
  - MarginL/R ≈ 6% of width        (115px @ 1920)
  - line width from the REAL margins (~42 chars @ 1920, capped 42; ~31 @ 1080²)
  - ~~hook stays a top overlay, scaled to the frame~~ — hook overlay REMOVED
    for every format by M7i-1 (2026-12-12, docs/spec/m7.md)

TIKTOK output must stay BYTE-IDENTICAL (frozen snapshot below).
Karaoke (\\kf, yellow→white) is untouched — M7h signature.
"""

from clipper import captions
from clipper.config import Config
from clipper.models import ClipPlan, Layout, Word

# Frozen tiktok snapshot — captured from the PRE-C1 code with the exact
# inputs below (2026-12-10); UPDATED 2026-12-12 by M7i-1 (docs/spec/m7.md,
# lane A3): the Hook style line + Hook Dialogue line were REMOVED BY
# DECISION (the auto-burned hook overlay is gone; `hook_overlay` stays as
# metadata data). If this test fails for any OTHER reason, tiktok output
# changed and every rendered short in the archive is now different. Q4
# byte-pinned it; C1 must not.
_TIKTOK_SNAPSHOT = (
    "[Script Info]\n"
    "ScriptType: v4.00+\n"
    "PlayResX: 1080\n"
    "PlayResY: 1920\n"
    "WrapStyle: 0\n"
    "\n"
    "[V4+ Styles]\n"
    "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
    "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, "
    "ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
    "MarginL, MarginR, MarginV, Encoding\n"
    "Style: Caption,Montserrat ExtraBold,88,&HFFFFFF&,&H00FFFF&,&H80000000&,"
    "&H00000000&,1,0,0,0,100,100,0,0,1,4,0,2,150,150,450,1\n"
    "\n"
    "[Events]\n"
    "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, "
    "Effect, Text\n"
    "Dialogue: 0,0:00:00.50,0:00:03.50,Caption,,0,0,0,,"
    "{\\kf50}hello {\\kf60}wide {\\kf50}world {\\kf40}and\n"
    "Dialogue: 0,0:00:03.50,0:00:04.10,Caption,,0,0,0,,{\\kf50}again\n"
)


def _plan(**over) -> ClipPlan:
    base = {
        "clip_id": "jc1-clip01",
        "job_id": "jc1",
        "start": 10.0,
        "end": 40.0,
        "layout": Layout.center_crop,
        "crop_path": [],
        "weighted_score": 8.0,
        "title": "t",
        "hook_overlay": "THIS CHANGES EVERYTHING",
        "description": "",
        "hashtags": [],
        "status": "pending_qc",
    }
    base.update(over)
    return ClipPlan(**base)


def _words():
    return [
        Word(start=10.5, end=11.0, text="hello", prob=0.99),
        Word(start=11.2, end=11.8, text="wide", prob=0.99),
        Word(start=12.0, end=12.5, text="world", prob=0.99),
        Word(start=13.0, end=13.4, text="and", prob=0.99),
        Word(start=13.5, end=14.0, text="again", prob=0.99),
    ]


def _style(ass: str, name: str) -> dict:
    """One V4+ style line as {field: value} (ASS field order)."""
    for line in ass.splitlines():
        if line.startswith(f"Style: {name},"):
            vals = line.split(",", 1)[1].split(",")
            keys = [
                "font", "size", "primary", "secondary", "outline_colour",
                "back_colour", "bold", "italic", "underline", "strikeout",
                "scale_x", "scale_y", "spacing", "angle", "border",
                "outline", "shadow", "alignment", "margin_l", "margin_r",
                "margin_v", "encoding",
            ]
            return dict(zip(keys, vals, strict=False))
    raise AssertionError(f"no Style: {name} line")


def _captions(ass: str) -> list[str]:
    return [ln for ln in ass.splitlines() if ",Caption,," in ln]


# ------------------------------------------------------------- tiktok: no-op --


def test_tiktok_output_is_byte_identical():
    ass = captions.words_to_ass(_words(), _plan(), Config())
    assert ass == _TIKTOK_SNAPSHOT


# --------------------------------------------------------- landscape geometry --


def test_landscape_playres():
    ass = captions.words_to_ass(_words(), _plan(format="landscape"), Config())
    assert "PlayResX: 1920" in ass
    assert "PlayResY: 1080" in ass


def test_landscape_captions_are_lower_third():
    """The C1 fix proper: subtitle scale, bottom band, real-width lines."""
    st = _style(captions.words_to_ass(_words(), _plan(format="landscape"),
                                      Config()), "Caption")
    # ~4.6% of 1080 — readable, not karaoke-huge
    assert st["size"] == "50"
    # bottom BAND (~5% of height) — the old code floated them at 253px
    assert st["margin_v"] == "54"
    assert int(st["margin_v"]) < 80
    # side margins ~6% of width
    assert st["margin_l"] == "115"
    assert st["margin_r"] == "115"
    # alignment stays bottom-center
    assert st["alignment"] == "2"


def test_landscape_lines_use_the_real_width():
    """A 38-char sentence must stay on ONE line at 1920px (the 20-char
    tiktok wrap broke it into stubby stacks)."""
    words = []
    t = 10.0
    for text in ["the", "quick", "brown", "fox", "jumps", "over", "the",
                 "lazy", "dog", "today"]:
        words.append(Word(start=t, end=t + 0.4, text=text, prob=0.9))
        t += 0.6
    caps = _captions(captions.words_to_ass(words, _plan(format="landscape"),
                                           Config()))
    joined = " ".join(caps)
    assert "\\N" not in joined  # no forced wraps — the line fits
    # and karaoke is intact (M7h signature, not a tiktok-only feature)
    assert "\\kf" in joined


def test_landscape_hook_not_emitted_m7i():
    # M7i-1 (was test_landscape_hook_stays_top): the hook overlay is gone
    # for EVERY format — landscape included.
    ass = captions.words_to_ass(_words(), _plan(format="landscape"),
                                Config())
    assert not [ln for ln in ass.splitlines()
                if ln.startswith("Style: Hook,")]
    assert "THIS CHANGES EVERYTHING" not in ass


# -------------------------------------------------------------- square sanity --


def test_square_gets_subtitle_geometry_too():
    st = _style(captions.words_to_ass(_words(), _plan(format="square"),
                                      Config()), "Caption")
    assert st["size"] == "50"      # same 1080-tall frame → same scale
    assert st["margin_v"] == "54"
    assert st["margin_l"] == "65"  # 6% of 1080 width


def test_square_line_width_derives_from_margins():
    """1080px wide → ~31 chars fit; the 20-char tiktok cap is gone."""
    words = [Word(start=10.0 + i * 0.5, end=10.4 + i * 0.5,
                  text="word" + str(i), prob=0.9) for i in range(6)]
    caps = _captions(captions.words_to_ass(words, _plan(format="square"),
                                           Config()))
    # 6 words × ~6 chars = ~35 chars: at 31/line this wraps at most once,
    # never the 4-stubby-lines stack the tiktok cap produced.
    total_lines = sum(c.split(",,")[-1].count("\\N") + 1 for c in caps)
    assert total_lines <= 3
