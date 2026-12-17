"""Shared web-dist guard helpers — SP-4 test triage (2026-12-17).

NOT a test module: pytest never collects it (no ``test_`` prefix), and the
ban-guard/dist pins themselves still live in their lane files — each lane
keeps its OWN named pin (the test node survives per file), but the BODY is
ONE source here instead of the 32 copy-pasted variants (three drifted
bodies: local-vs-module ``check_ui_bans`` import, ``DIST`` vs ``DIST_DIR``,
a ``-> None`` signature) SP-4 merged away.

The lane pins are NEVER-deletable coverage (app-wide ban guard + shipped-
dist freshness); this helper is the single implementation they call through
to. If the guard's contract changes, it changes HERE, once.
"""

from __future__ import annotations

from pathlib import Path

from scripts import check_ui_bans

REPO_ROOT = Path(__file__).resolve().parent.parent
UI_DIST = REPO_ROOT / "src" / "clipper" / "web" / "ui" / "dist"


def assert_dist_ban_clean(dist: Path | None = None) -> None:
    """The shipped SPA dist passes check_ui_bans with zero violations."""
    target = UI_DIST if dist is None else dist
    assert check_ui_bans.check_dist(target) == [], (
        f"ban-guard violations in shipped dist: {check_ui_bans.check_dist(target)}"
    )
