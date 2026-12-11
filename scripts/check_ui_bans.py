#!/usr/bin/env python3
"""Design-ban guard for the React UI bundle (ui-react card, 2026-12-10;
AMENDED 2026-12-11 by studio-redesign card lane S0, decision D1).

The card carries HARD design bans: no heavy drop shadows, no neon
gradients, motion <= 150ms. Enforced here MECHANICALLY against the built
CSS in ``src/clipper/web/ui/dist/assets/*.css`` — the point is that a
future session cannot ship a banned utility by accident; the check fails.

Bans (as amended by D1, recorded in ``docs/spec/liquid-glass.md`` §6
addendum + ``clipper-ui/SKILL.md``):
  1. Any ``gradient(`` (linear/radial/conic) — EXCEPT the ONE sanctioned
     specular sheen: a ``linear-gradient`` inside a ``.glass-sheen{…}``
     rule whose every color stop is WHITE with alpha <= 0.08 (the D1
     amendment; "whitelist ONE muted sheen gradient utility and nothing
     else"). Pinned in BOTH directions by
     ``tests/test_studio_s0_2026_12_11.py``.
  2. Any ``box-shadow:`` / ``--tw-shadow:`` declaration whose value is not
     the trivial "no shadow" form. The only sanctioned shadows are a subtle
     hairline separation AND — since D1 amendment 2 (2026-12-11) — inset-only
     rim highlights (zero blur, zero spread, offset <=1px, white, alpha
     <=0.30; the curved-glass light catch). Offset drop shadows of ANY size
     still FAIL. (S0 also fixed a latent bug: the hairline pattern had two
     comma separators for rgba()'s three, so it never matched a real
     4-component rgba value.)
  3. ``text-shadow:`` anything.

Exit 0 = clean, 1 = banned pattern found (printed with file:line context).
Pure stdlib, CPU-only, no browser — runs anywhere the suite runs.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

DIST = Path(__file__).resolve().parent.parent / "src/clipper/web/ui/dist"

#: The single sanctioned shadow (subtle hairline, <= 2px blur, <= 0 spread,
#: low alpha). Accepts rgba() with comma OR slash syntax. Everything else
#: is a banned drop shadow.
HAIRLINE = re.compile(
    r"^(?:inset\s+)?0\s+1px\s+2px\s+0\s+rgba?\(\s*\d+[\s,]+\d+[\s,]+\d+"
    r"\s*(?:,\s*|/)\s*(?:1(?:\.0+)?|0?\.\d{1,2})\s*\)$"
)

#: D1 amendment 2 — the inset rim highlight whitelist. Accepted forms:
#: the token reference ``inset 0 1px 0 var(--color-glass-rim)`` (the shipped
#: form), or a literal inset with zero blur/spread, |y| <= 1px, white RGB,
#: alpha <= 0.30. Everything else with `inset` (glows, blur, dark rims) is
#: still a banned drop shadow.
# (the optional zero spread may or may not survive the minifier)
RIM = re.compile(
    r"^inset\s+0\s+[+-]?1px\s+0\s+(?:0\s+)?var\(--color-glass-rim\)$"
)
RIM_ALPHA_MAX = 0.30

RULE = re.compile(
    r"(box-shadow|--tw-shadow|text-shadow)\s*:\s*([^;}]+)"
)

GRADIENT = re.compile(r"(?:linear|radial|conic)-gradient\(")

#: D1 amendment constants — the whitelist is the RULE (class), not "low
#: alpha anywhere": a gradient passes ONLY inside a ``.glass-sheen`` block
#: AND only as linear white stops at <= 8% alpha.
SHEEN_CLASS = ".glass-sheen"
SHEEN_ALPHA_MAX = 0.08

_SHEEN_STOP = re.compile(r"\b(rgba?|hsla?)\(([^)]*)\)")
_HEX = re.compile(r"^#([0-9a-fA-F]{3}|[0-9a-fA-F]{4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")


def _paren_span(text: str, open_idx: int) -> int:
    """Index just past the ')' matching the first '(' at/after open_idx."""
    i = text.index("(", open_idx)
    depth = 0
    while i < len(text):
        c = text[i]
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return len(text)


def _in_sheen_rule(text: str, pos: int) -> bool:
    """True when ``pos`` sits inside a ``.glass-sheen{…}`` declaration
    block (brace-matched from the nearest preceding occurrence)."""
    idx = text.rfind(SHEEN_CLASS + "{", 0, pos)
    if idx == -1:
        return False
    depth = 0
    i = idx + len(SHEEN_CLASS)
    while i < pos:
        c = text[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return False  # the rule closed before pos
        i += 1
    return depth > 0


def _stop_is_sheen_white(body: str) -> bool:
    """One gradient color stop: white, with alpha <= SHEEN_ALPHA_MAX.
    Accepts rgb()/rgba() (comma or slash) and 3/4/6/8-digit hex — i.e.
    both the hand-written form and whatever the CSS minifier folds it
    to. hsl() is refused outright (hue = neon vector)."""
    body = body.strip()
    m = _HEX.match(body)
    if m:
        h = m.group(1)
        if len(h) in (3, 4):
            h = "".join(c * 2 for c in h)
        if len(h) not in (6, 8):
            return False
        r, g, b = (int(h[i : i + 2], 16) for i in (0, 2, 4))
        if (r, g, b) != (255, 255, 255):
            return False
        if len(h) == 6:
            return False  # opaque white is not a muted sheen
        return int(h[6:8], 16) / 255.0 <= SHEEN_ALPHA_MAX
    b = body.replace("/", ",")
    parts = [p for p in re.split(r"[,\s]+", b) if p]
    if len(parts) not in (3, 4):
        return False
    try:
        rgb = [float(p.rstrip("%")) for p in parts[:3]]
        alpha = 1.0 if len(parts) == 3 else float(parts[3].rstrip("%"))
    except ValueError:
        return False  # also refuses hsl() (its components fail the white test)
    if len(parts) == 4 and parts[3].endswith("%"):
        alpha /= 100.0
    return tuple(rgb) == (255.0, 255.0, 255.0) and 0.0 <= alpha <= SHEEN_ALPHA_MAX


def _gradient_is_sheen(text: str, start: int) -> bool:
    """The full gradient() substring passes the D1 sheen test."""
    frag = text[start : _paren_span(text, start)]
    if not frag.startswith("linear-gradient("):
        return False  # radial/conic are never sanctioned ("single direction")
    stops = _SHEEN_STOP.findall(frag) + re.findall(r"#[0-9a-fA-F]{3,8}\b", frag)
    if not stops:
        return False
    for stop in stops:
        body = stop if isinstance(stop, str) and stop.startswith("#") else stop[1]
        if not _stop_is_sheen_white(body):
            return False
    return True


def _rim_is_sanctioned(value: str) -> bool:
    """D1 amendment 2: the inset rim highlight passes only as the exact
    token reference or a literal white inset with zero blur/spread,
    |offset| <= 1px, and alpha <= RIM_ALPHA_MAX (the regex admits the shape;
    this re-checks the literal alpha so 0.65-style rims fail)."""
    v = value.strip()
    if RIM.match(v):
        return True
    m = re.match(
        r"^inset\s+0\s+([+-]?\d+(?:\.\d+)?)px\s+0\s+(?:0\s+)?rgba?\("
        r"\s*(\d+)[\s,]+(\d+)[\s,]+(\d+)[\s,]*(?:,|/)\s*([\d.]+)\s*\)$",
        v,
    )
    if not m:
        return False
    if abs(float(m.group(1))) > 1:
        return False
    if (m.group(2), m.group(3), m.group(4)) != ("255", "255", "255"):
        return False
    try:
        alpha = float(m.group(5))
    except ValueError:
        return False
    return 0.0 <= alpha <= RIM_ALPHA_MAX


def check_dist(dist: Path) -> list[str]:
    problems: list[str] = []
    css_files = sorted(dist.glob("assets/*.css"))
    if not css_files:
        return [f"{dist}: no built CSS found (run npm run build first)"]
    for css in css_files:
        text = css.read_text()

        def where(pos: int, _css=css, _text=text) -> str:
            return f"{_css.name}:{_text.count(chr(10), 0, pos) + 1}"

        for m in GRADIENT.finditer(text):
            if _in_sheen_rule(text, m.start()) and _gradient_is_sheen(text, m.start()):
                continue
            snippet = text[max(0, m.start() - 40) : m.end() + 40].strip()
            problems.append(f"{where(m.start())}: banned gradient — …{snippet}…")
        for m in RULE.finditer(text):
            prop, value = m.group(1), m.group(2).strip()
            if prop == "--tw-shadow":
                if value in ("initial", "none", "0 0 #0000"):
                    continue
            if value in ("none", "initial", "unset", "inherit"):
                continue
            if prop != "text-shadow" and HAIRLINE.match(value):
                continue
            if prop == "box-shadow" and _rim_is_sanctioned(value):
                continue
            problems.append(f"{where(m.start())}: banned {prop}: {value[:80]}")
    return problems


def main() -> int:
    problems = check_dist(DIST)
    if problems:
        print("design-ban guard: FAIL", file=sys.stderr)
        for p in problems:
            print(f"  {p}", file=sys.stderr)
        return 1
    print("design-ban guard: clean (no gradients except the D1 sheen, no drop shadows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
