"""M7a — pure caption ASS builder (see `docs/spec/m7.md`, M7a decisions).

PURE module: imports only `clipper.config` + `clipper.models`. No I/O, no
ffmpeg, no numpy, no network. Deterministic — same inputs always produce
byte-identical ASS output.

Public API:
    words_to_ass(words, plan, cfg) -> str   (build direction)
    ass_to_events(text) -> dict             (parse direction, R3)
"""

import re

from .models import FormatPreset

MIN_DISPLAY_S = 0.6
HIGHLIGHT_COLOR = "&H00FFFF&"  # yellow (ASS BGR hex) — unsung karaoke
SUNG_COLOR = "&HFFFFFF&"  # white — sung karaoke
HOOK_FONT_SIZE = 72  # separate top style (judgment note, docs/spec/m7.md)

_SCRIPT_INFO = (
    "[Script Info]\n"
    "ScriptType: v4.00+\n"
    "PlayResX: {px}\n"
    "PlayResY: {py}\n"
    "WrapStyle: 0\n"
)
_V4_STYLES_FORMAT = (
    "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
    "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, "
    "ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, "
    "MarginL, MarginR, MarginV, Encoding"
)
_EVENTS_FORMAT = (
    "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, "
    "Effect, Text"
)


def _fmt_time(seconds: float) -> str:
    """ASS timestamp `H:MM:SS.cc` (centiseconds) from non-negative seconds."""
    cs = int(round(max(0.0, seconds) * 100.0))
    h = cs // 360000
    m = (cs % 360000) // 6000
    s = (cs % 6000) // 100
    c = cs % 100
    return f"{h}:{m:02d}:{s:02d}.{c:02d}"


def _parse_time(ts: str) -> float:
    """Inverse of `_fmt_time` (used by tests)."""
    h, rest = ts.split(":", 1)
    m, rest = rest.split(":", 1)
    s, c = rest.split(".")
    return (int(h) * 3600 + int(m) * 60 + int(s) + int(c) / 100.0)


def _select_words(
    words: list, plan
) -> list[tuple[float, float, str]]:
    """Clip-relative (start, end) intervals for words overlapping the plan.

    A word overlapping `[plan.start, plan.end]` is kept; relative times are
    `max(0.0, w.* - plan.start)` (a word reaching in from before the cut is
    clamped to t >= 0 — judgment note; never a negative ASS timestamp).
    """
    out: list[tuple[float, float, str]] = []
    for w in words:
        if w.end > plan.start and w.start < plan.end:
            rs = max(0.0, w.start - plan.start)
            re_ = max(rs, w.end - plan.start)
            out.append((rs, re_, w.text))
    return out


def _group_words(
    words: list[tuple[float, float, str]], max_words: int, max_chars: int,
    max_lines: int
) -> list[list[list[tuple[float, float, str]]]]:
    """Greedy deterministic grouping. Returns a list of groups; each group is
    a list of LINES (each a list of words). Invariants: <= max_words words per
    group, <= max_chars chars per line, <= max_lines lines per group — so NO
    word is ever dropped. A word longer than one line takes a line to itself
    (words are the unit; never split)."""
    groups: list[list[list[tuple[float, float, str]]]] = []
    lines: list[list[tuple[float, float, str]]] = []
    line: list[tuple[float, float, str]] = []
    line_chars = 0
    group_count = 0

    def flush() -> None:
        nonlocal lines, line, line_chars, group_count
        if any(lines):
            groups.append([ln for ln in lines if ln])
        lines, line, line_chars, group_count = [], [], 0, 0

    for item in words:
        n = len(item[2])
        # 1. join the current line (fits char-wise, group not full)
        if (
            line
            and group_count < max_words
            and line_chars + 1 + n <= max_chars
        ):
            line.append(item)
            line_chars += 1 + n
            group_count += 1
            continue
        # 2. open a NEW LINE within the current group (slot left + line cap)
        if lines and len(lines) < max_lines and group_count < max_words:
            lines.append([item])
            line = lines[-1]
            line_chars = n
            group_count += 1
            continue
        # 3. flush the group; this word starts a new group / first line
        flush()
        lines = [[item]]
        line = lines[0]
        line_chars = n
        group_count = 1
    flush()
    return groups


def _word_karaoke(rs: float, re_: float, text: str) -> str:
    """One `\\kf`-karaoke word, emitted EXACTLY ONCE (M7h).

    Karaoke colors come from the Caption STYLE (PrimaryColour = sung,
    SecondaryColour = unsung highlight); the per-word inline `\\c` overrides
    of M7a were wrong because ASS format tags don't consume text — the
    double copy rendered as literal doubled words (`Oh,Oh,`).
    """
    cs = max(1, int(round((re_ - rs) * 100.0)))
    return rf"{{\kf{cs}}}{text}"



def _group_text(lines: list[list[tuple[float, float, str]]]) -> str:
    """Render one group (pre-packed lines) as karaoke ASS text."""
    return "\\N".join(
        " ".join(_word_karaoke(rs, re_, text) for rs, re_, text in line)
        for line in lines
    )


def _style_line(
    name: str, font: str, size: int, alignment: int, margin_l: int,
    margin_r: int, margin_v: int, primary: str = SUNG_COLOR,
    secondary: str = SUNG_COLOR
) -> str:
    return (
        f"Style: {name},{font},{size},"
        f"{primary},{secondary},&H80000000&,&H00000000&,"
        f"1,0,0,0,100,100,0,0,1,4,0,{alignment},{margin_l},{margin_r},"
        f"{margin_v},1"
    )


def words_to_ass(words: list, plan, cfg) -> str:
    """Build the deterministic ASS (caption + hook overlay) document for one
    clip from its transcript words, draft ClipPlan and config.

    - words overlapping `[plan.start, plan.end]` only, clip-relative times
    - <= `cfg.captions.max_words_per_group` per group,
      <= `cfg.captions.max_chars_per_line` per line, <= `max_lines` lines
    - min display `MIN_DISPLAY_S` (0.6s) per caption event
    - per-word `\\kf` karaoke, each word ONCE (M7h); colors from the
      Caption style: unsung yellow `&H00FFFF&` (SecondaryColour) -> sung
      white `&HFFFFFF&` (PrimaryColour)
    - hook overlay: separate top style, first
      `min(cfg.clips.hook_overlay_duration, clip duration)` seconds, only
      when `plan.hook_overlay` is non-empty
    - empty `words` -> valid ASS with ZERO caption events
    """
    cap = cfg.captions
    # Q4 (quickclip card): PlayRes follows the clip's FORMAT preset.
    # C1 (post-deploy 2026-12-10): Q4's uniform-scale for non-tiktok
    # presets kept the TIKTOK look — 20-char lines and captions floating
    # ~23% up the frame read as a karaoke stack on 16:9. Non-tiktok now
    # gets PROPER lower-third subtitle geometry derived from the frame;
    # tiktok keeps the configured values exactly (byte-identical ASS —
    # pinned by tests/test_caption_landscape_c1.py).
    fmt = getattr(plan, "format", None) or FormatPreset.tiktok
    px, py = cfg.render.output_width, cfg.render.output_height
    if fmt == FormatPreset.tiktok:
        _s = min(px / 1080.0, py / 1920.0)

        def _sc(v: float) -> int:
            return int(round(v * _s))

        cap_font = _sc(cap.font_size)
        cap_margin_v = _sc(cap.margin_v)
        cap_margin_lr = _sc(cap.safe_zone_right)
        cap_chars = cap.max_chars_per_line
        cap_words = cap.max_words_per_group
        hook_font = _sc(HOOK_FONT_SIZE)
        hook_margin_v = _sc(cap.safe_zone_top)
    else:
        px, py = fmt.dims
        # Lower-third subtitle geometry (C1): subtitle-scale type in a
        # bottom band, line width from the REAL margins.
        cap_font = max(24, round(py * 0.046))     # ~50px @ 1080p
        cap_margin_v = max(16, round(py * 0.05))  # bottom band ~54px
        cap_margin_lr = max(24, round(px * 0.06))
        cap_chars = min(42, max(20, int(
            (px - 2 * cap_margin_lr) / (0.6 * cap_font)
        )))
        cap_words = max(cap.max_words_per_group, cap_chars // 6)
        hook_font = max(32, round(py * 0.075))    # hook stays punchy
        hook_margin_v = cap_margin_v

    selected = _select_words(words, plan)

    groups = _group_words(
        selected, cap_words, cap_chars, cap.max_lines
    )

    events: list[str] = []
    duration = plan.end - plan.start
    hook_text = " ".join((plan.hook_overlay or "").split())
    if hook_text:
        hook_end = min(cfg.clips.hook_overlay_duration, max(0.0, duration))
        if hook_end > 0.0:
            events.append(
                f"Dialogue: 0,{_fmt_time(0.0)},{_fmt_time(hook_end)},"
                f"Hook,,0,0,0,,{hook_text}"
            )

    for i, group in enumerate(groups):
        start = group[0][0][0]
        if i + 1 < len(groups):
            end = groups[i + 1][0][0][0]
        else:
            end = group[-1][-1][1]
        end = max(end, start + MIN_DISPLAY_S)
        text = _group_text(group)
        events.append(
            f"Dialogue: 0,{_fmt_time(start)},{_fmt_time(end)},"
            f"Caption,,0,0,0,,{text}"
        )

    caption_style = _style_line(
        "Caption", cap.font, cap_font, alignment=2,
        margin_l=cap_margin_lr, margin_r=cap_margin_lr,
        margin_v=cap_margin_v,
        primary=SUNG_COLOR,          # sung (M7h: karaoke colors are STYLE colors)
        secondary=HIGHLIGHT_COLOR    # unsung yellow highlight
    )
    hook_style = _style_line(
        "Hook", cap.font, hook_font, alignment=8,
        margin_l=cap_margin_lr, margin_r=cap_margin_lr,
        margin_v=hook_margin_v
    )

    parts = [
        _SCRIPT_INFO.format(px=px, py=py),
        "\n",
        "[V4+ Styles]\n",
        _V4_STYLES_FORMAT + "\n",
        caption_style + "\n",
        hook_style + "\n",
        "\n",
        "[Events]\n",
        _EVENTS_FORMAT + "\n",
    ]
    for ev in events:
        parts.append(ev + "\n")
    return "".join(parts)


# ---------------------------------------------------------------------------
# R3 (card ui-react-2026-12-10) — the REVERSE direction: parse a rendered
# captions.ass back into a JSON-serializable overlay structure for the
# player-first clip editor. Still PURE (str in → dict out, no I/O) and
# still M7a's house: the SPA renders EXACTLY what the render stage burned
# in — no client-side ASS parsing, no duplicated grouping logic.
#
# Karaoke words are reconstructed from the per-word `\kf<cs>` tags: the
# ASS engine advances word starts sequentially from the event start, so
# word i begins where word i-1 ended (± centisecond rounding, ≤0.01 s —
# pinned by tests/test_ui_r3_2026_12_11.py against words_to_ass itself).
# Zero-is-valid: empty or malformed input → empty events, never an error.
# ---------------------------------------------------------------------------

_RE_STYLE = re.compile(r"^Style:\s*(.*)$")
_RE_DIALOGUE = re.compile(r"^Dialogue:\s*(.*)$")
_RE_TIME = re.compile(r"(\d+):(\d+):(\d+(?:\.\d+)?)")
_RE_KF = re.compile(r"\\kf(\d+)")
_RE_COLOR = re.compile(r"&H([0-9A-Fa-f]{6}|[0-9A-Fa-f]{8})&")

#: Style-line field order (mirrors _V4_STYLES_FORMAT).
_STYLE_FIELDS = (
    "name", "font", "size", "primary", "secondary", "outline_colour",
    "back_colour", "bold", "italic", "underline", "strikeout", "scale_x",
    "scale_y", "spacing", "angle", "border_style", "outline", "shadow",
    "alignment", "margin_l", "margin_r", "margin_v", "encoding",
)


def _parse_ass_time(ts: str) -> float | None:
    m = _RE_TIME.search(ts.strip())
    if m is None:
        return None
    return (
        int(m.group(1)) * 3600
        + int(m.group(2)) * 60
        + float(m.group(3))
    )


def _ass_color_to_css(raw: str) -> str | None:
    """ASS `&H[AABB]GGRR&` (BGR, alpha optional) → CSS `#RRGGBB`.
    Unparseable → None (the SPA falls back to its own default)."""
    m = _RE_COLOR.match(raw.strip())
    if m is None:
        return None
    digits = m.group(1)
    if len(digits) == 8:
        digits = digits[2:]  # drop the alpha pair
    bb, gg, rr = (int(digits[i : i + 2], 16) for i in (0, 2, 4))
    return f"#{rr:02X}{gg:02X}{bb:02X}"


def _parse_event_text(
    text: str, start: float, end: float
) -> list[list[dict]]:
    r"""One Dialogue text → [[word, …], …] lines with karaoke timings.

    Model (libass semantics for what `words_to_ass` emits): `\N` splits
    hard lines; `{\kf<cs>}` tags the NEXT word's duration and the engine
    advances word starts sequentially from the event start (the advance
    continues across `\N` within the event). A line with NO karaoke tags
    (the Hook style) is ONE entry spanning the whole event."""
    lines: list[list[tuple[str, int | None]]] = []
    current: list[tuple[str, int | None]] = []
    pending_cs: int | None = None
    plain = ""  # accumulate contiguous plain runs (tags split them)

    def emit_plain() -> None:
        nonlocal plain, pending_cs
        if plain:
            current.append((plain, pending_cs))
            plain = ""
            pending_cs = None

    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "{":
            close = text.find("}", i)
            if close == -1:
                plain += text[i:]
                i = n
                continue
            emit_plain()
            tag = text[i + 1 : close]
            m = _RE_KF.fullmatch(tag)
            if m is not None:
                pending_cs = int(m.group(1))
            elif tag.strip().upper() == "N":
                lines.append(current)
                current = []
            # any other inline tag ({\an8}, {\pos(…)}, …) carries no text
            i = close + 1
            continue
        if ch == "\\" and i + 1 < n and text[i + 1] in "NnhH":
            # braceless ASS escapes: \N hard break, \n soft break,
            # \h no-break space (the generator emits \N between lines)
            emit_plain()
            letter = text[i + 1]
            if letter in "Nn":
                lines.append(current)
                current = []
            else:  # \h / \H renders as a space
                plain += " "
            i += 2
            continue
        plain += ch
        i += 1
    emit_plain()
    lines.append(current)

    out: list[list[dict]] = []
    # The \kf cursor ACCUMULATES across the whole event (libass semantics:
    # `\N` is a visual line break, it does NOT reset the karaoke timer).
    cursor = start
    for toks in lines:
        # words = plain runs split on whitespace; a run carrying a pending
        # \kf contributes one word (the generator emits one tagged run
        # per word, trailing space included).
        words: list[tuple[str, int | None]] = []
        run = ""
        run_cs: int | None = None
        for chunk, cs in toks:
            if cs is not None and run_cs is None:
                run_cs = cs
            for piece in chunk.split(" "):
                if piece == "":
                    if run or run_cs is not None:
                        words.append((run, run_cs))
                        run, run_cs = "", None
                else:
                    run = (run + " " + piece).strip() if run else piece
        if run or run_cs is not None:
            words.append((run, run_cs))
        if not words:
            continue
        if any(cs is not None for _w, cs in words):
            line: list[dict] = []
            for w_text, cs in words:
                if not w_text:
                    continue
                w_end = cursor + cs / 100.0 if cs is not None else end
                line.append(
                    {
                        "text": w_text,
                        "start": round(cursor, 3),
                        "end": round(max(w_end, cursor), 3),
                    }
                )
                if cs is not None:
                    cursor = w_end
            if line:
                out.append(line)
        else:
            joined = " ".join(w for w, _cs in words if w)
            if joined:
                out.append(
                    [
                        {
                            "text": joined,
                            "start": round(start, 3),
                            "end": round(end, 3),
                        }
                    ]
                )
    return out


def ass_to_events(text: str) -> dict:
    """Parse an ASS document into the R3 editor overlay structure:

        {"play_res": [px, py],
         "styles": {name: {font, size, alignment, margin_v,
                           primary, secondary}},
         "events": [{"style", "start", "end",
                     "lines": [[{text, start, end}, …], …]}, …]}

    Pure + deterministic; unknown sections/fields are ignored (zero-is-
    valid). `words_to_ass` output is the canonical input, but any M7-
    produced document parses the same way.
    """
    play_res: list[int] = [0, 0]
    xs = re.findall(r"PlayResX:\s*(\d+)", text or "")
    ys = re.findall(r"PlayResY:\s*(\d+)", text or "")
    if xs and ys:
        play_res = [int(xs[0]), int(ys[0])]
    styles: dict[str, dict] = {}
    events: list[dict] = []
    section = ""
    for raw_line in (text or "").splitlines():
        line = raw_line.strip()
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].lower()
            continue
        if section == "v4+ styles":
            sm = _RE_STYLE.match(line)
            if sm is None:
                continue
            fields = [f.strip() for f in sm.group(1).split(",")]
            if len(fields) < len(_STYLE_FIELDS):
                continue
            row = dict(zip(_STYLE_FIELDS, fields, strict=False))
            try:
                styles[row["name"]] = {
                    "font": row["font"],
                    "size": int(row["size"]),
                    "alignment": int(row["alignment"]),
                    "margin_v": int(row["margin_v"]),
                    "primary": _ass_color_to_css(row["primary"]),
                    "secondary": _ass_color_to_css(row["secondary"]),
                }
            except ValueError:
                continue
        elif section == "events":
            dm = _RE_DIALOGUE.match(line)
            if dm is None:
                continue
            fields = dm.group(1).split(",", 9)
            if len(fields) < 10:
                continue
            start = _parse_ass_time(fields[1])
            end = _parse_ass_time(fields[2])
            if start is None or end is None:
                continue
            lines = _parse_event_text(fields[9], start, end)
            events.append(
                {
                    "style": fields[3].strip(),
                    "start": round(start, 3),
                    "end": round(end, 3),
                    "lines": lines,
                }
            )
    return {"play_res": play_res, "styles": styles, "events": events}
