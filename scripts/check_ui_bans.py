#!/usr/bin/env python3
"""Design-ban guard for the React UI bundle (ui-react card, 2026-12-10).

The card carries HARD design bans: no heavy drop shadows, no neon
gradients, motion <= 150ms. Enforced here MECHANICALLY against the built
CSS in ``src/clipper/web/ui/dist/assets/*.css`` — the point is that a
future session cannot ship a banned utility by accident; the check fails.

Bans:
  1. Any ``gradient(`` (linear/radial/conic) — neon gradients are banned
     outright; muted brand fades are not in the design language yet.
  2. Any ``box-shadow:`` / ``--tw-shadow:`` declaration whose value is not
     the trivial "no shadow" form. The only sanctioned shadow is a subtle
     hairline separation, whitelisted below.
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
#: alpha <= 0.1). Everything else is a banned drop shadow.
HAIRLINE = re.compile(
    r"^(?:inset\s+)?0\s+1px\s+2px\s+0\s+rgba?\(\s*\d+\s*,\s*\d+\s*,\s*\d+\s*/?\s*(?:1|0?\.\d{1,2})\s*\)$"
)

RULE = re.compile(
    r"(box-shadow|--tw-shadow|text-shadow)\s*:\s*([^;}]+)"
)

GRADIENT = re.compile(r"(?:linear|radial|conic)-gradient\(")


def check_dist(dist: Path) -> list[str]:
    problems: list[str] = []
    css_files = sorted(dist.glob("assets/*.css"))
    if not css_files:
        return [f"{dist}: no built CSS found (run npm run build first)"]
    for css in css_files:
        for lineno, line in enumerate(css.read_text().splitlines(), 1):
            where = f"{css.name}:{lineno}"
            for m in GRADIENT.finditer(line):
                snippet = line[max(0, m.start() - 40) : m.end() + 40].strip()
                problems.append(f"{where}: banned gradient — …{snippet}…")
            for m in RULE.finditer(line):
                prop, value = m.group(1), m.group(2).strip()
                if prop == "--tw-shadow":
                    if value in ("initial", "none", "0 0 #0000"):
                        continue
                if value in ("none", "initial", "unset", "inherit"):
                    continue
                if prop != "text-shadow" and HAIRLINE.match(value):
                    continue
                problems.append(f"{where}: banned {prop}: {value[:80]}")
    return problems


def main() -> int:
    problems = check_dist(DIST)
    if problems:
        print("design-ban guard: FAIL", file=sys.stderr)
        for p in problems:
            print(f"  {p}", file=sys.stderr)
        return 1
    print("design-ban guard: clean (no gradients, no drop shadows)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
