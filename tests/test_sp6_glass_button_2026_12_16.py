"""SP-6 (2026-12-16) — app-wide glass button style: the GlassButton
primitive + the shell/Sources/Projects/Studio migration.

The audit §5 button style system ships as ONE shared component
(``components/GlassButton.tsx``) carrying the §1.1 family taxonomy as
``variant`` (primary/secondary/ghost/danger/icon/chip), the signature
hover nudge on the LABEL (x+2px, compositor-only transform, ≤150 ms),
and state SWAPS (never utility merges — a Tailwind class append can
never win a same-property conflict). Zero behaviour change: every
data-role/onClick/disabled/type contract rides through untouched and
the submit payloads stay byte-identical (D-SP6-6).

Pins: primitive shape + taxonomy, the nudge law over the REAL source,
state-swap law, per-surface migration fences (contracts intact), the
frontend-only fence, dist freshness (the nudge utility must exist in
the built CSS), and the real-dist ban guard.
"""
from __future__ import annotations

from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SRC = REPO / "src" / "clipper" / "web" / "ui" / "src"
DIST_DIR = REPO / "src" / "clipper" / "web" / "ui" / "dist"
PRIM = SRC / "components" / "GlassButton.tsx"


def _read(p: Path) -> str:
    assert p.exists(), f"{p} missing"
    return p.read_text(encoding="utf-8")


def test_primitive_exists_with_the_family_taxonomy() -> None:
    """ONE primitive, the audit §1.1 families as variants (D-SP6-1)."""
    t = _read(PRIM)
    assert "forwardRef" in t  # React 18 — the drawer trigger passes a ref
    for fam in ("primary", "secondary", "ghost", "danger", "icon", "chip"):
        assert f'"{fam}"' in t, f"family {fam} missing from the taxonomy"
    assert "ButtonVariant" in t
    # Rides the codified glass material; group enables the label nudge.
    assert '"glass-ctl group inline-flex' in t
    assert "rounded-pill" in t
    # D-SP6-2: NO framer in the primitive — button micro-interactions
    # stay CSS (audit §3 row 6); no catch-all transitions.
    assert "framer-motion" not in t
    assert "transition-all" not in t


def test_hover_nudge_law() -> None:
    """Audit §5 signature: the LABEL nudges x+2px, compositor-only."""
    t = _read(PRIM)
    assert "group-hover:translate-x-0.5" in t
    assert "transition-transform" in t
    assert "duration-150" in t  # ≤150 ms micro law (D-SP5-3)
    assert "whitespace-nowrap" in t
    # The nudge lives ONLY on the label span (icon-only variants skip it
    # structurally — no label rendered).
    assert t.count("group-hover:translate-x-0.5") == 1


def test_state_swap_not_merge() -> None:
    """D-SP6-3: active state SWAPS the color set inside the primitive."""
    t = _read(PRIM)
    assert "border-accent/60" in t
    assert "bg-accent/10" in t
    assert "text-ink" in t
    assert "active?:" in t  # the boolean is part of the contract


def test_primary_hover_feedback() -> None:
    """F1 hover = bg-accent/10 → accent/20 (color-only, ban-guard clean)."""
    t = _read(PRIM)
    assert "bg-accent/10" in t and "hover:bg-accent/20" in t


def test_primitive_is_frontend_only() -> None:
    """D-SP6-6: no backend surface in the lane — the primitive is a
    pure presentational component."""
    t = _read(PRIM)
    assert "fetch(" not in t
    assert 'from "../lib/api"' not in t


def test_drawer_migrated() -> None:
    """SP-5 surface: the trigger IS a GlassButton; M3 lands — nav items
    AND the theme toggle transition color in 150 ms (D-SP5-5)."""
    t = _read(SRC / "components" / "NavDrawer.tsx")
    assert "GlassButton" in t
    assert 'data-role="nav-trigger"' in t  # SP-5 contract survives
    assert "variant=\"icon\"" in t
    assert "transition-colors duration-150" in t
    # The old bespoke trigger class string retired.
    assert "bg-glass-2 glass-surface-strong transition-colors" not in t


def test_dock_close_migrated() -> None:
    t = _read(SRC / "components" / "ActivityDock.tsx")
    assert "GlassButton" in t
    # The edge tab + the r1 cancel row stay bespoke (D-SP6-8 / D-SP6-4).
    assert '-left-9 top-1/2' in t
    assert 'aria-label="Close activity"' in t


def test_sources_migrated() -> None:
    """SP-4 surface: delete rides F4 danger through the primitive."""
    t = _read(SRC / "pages" / "SourcesPage.tsx")
    assert "GlassButton" in t
    assert 'data-role="source-delete"' in t  # SU-3 contract survives
    assert 'variant="danger"' in t


def test_source_project_actions_migrated() -> None:
    """D-SP6-6: the submit payloads stay byte-identical."""
    t = _read(SRC / "components" / "SourceProjectActions.tsx")
    assert "GlassButton" in t
    assert 'variant="primary"' in t
    assert 'variant="secondary"' in t
    assert "knobsFromRecipe(recipeId, formatPick)" in t  # auto payload
    assert 'void start(sourceId, { mode: "quick" }, "Manual")' in t


def test_import_panel_migrated() -> None:
    t = _read(SRC / "components" / "SourceImportPanel.tsx")
    assert "GlassButton" in t
    assert 'type="submit"' in t  # form contract
    assert "Import" in t


def test_projects_migrated() -> None:
    """Filter chips ride F8 + the active SWAP; card CTAs ride secondary.
    The r1 grid/list icon pair stays bespoke (D-SP6-4)."""
    t = _read(SRC / "pages" / "ProjectsPage.tsx")
    assert "GlassButton" in t
    assert t.count('variant="chip"') == 3  # filters + select + clear
    assert "active={filter === f.key}" in t
    assert 'data-role="new-project-from-source"' in t
    assert 'data-role="select-toggle"' in t
    # the r1 view-toggle pair is untouched (concentric law)
    assert "rounded-r1 border border-glass-edge p-2 text-ink-soft" in t


def test_studio_migrated() -> None:
    """D-SP6-5/D-SP6-7: the pill actions migrate, domain grammar stays;
    every UX-4 data-role contract rides through untouched."""
    t = _read(SRC / "pages" / "StudioPage.tsx")
    assert "GlassButton" in t
    for role in (
        "auto-clip",
        "transcript-run",
        "manual-clip-toggle",
        "manual-create",
        "manual-clear",
        "manual-clear-all",
    ):
        assert f'data-role="{role}"' in t
    assert t.count('variant="primary"') == 2  # transcript-run + create (D-SP6-7 gating)
    assert t.count('variant="ghost"') == 2  # manual-clear/clear-all
    assert 'variant="chip"' in t  # Manual clip toggle
    # The bespoke btnCls grammar retired from the migrated sites.
    assert "const btnCls" not in t


def test_committed_dist_is_fresh_and_carries_the_primitive() -> None:
    """The built CSS must contain the hover-nudge utility — proof the
    shipped bundle was built from sources that use the primitive."""
    assets = sorted(DIST_DIR.glob("assets/*.css"))
    assert assets, "no built CSS in dist — run the vite build"
    css = "\n".join(a.read_text(encoding="utf-8", errors="ignore") for a in assets)
    # the emitted selector escapes the dot (translate-x-0\.5) — match the
    # unescaped prefix only.
    assert "group-hover\\:translate-x-0" in css or "group-hover:translate-x-0" in css


def test_shipped_dist_passes_the_ban_guard() -> None:
    import subprocess
    import sys

    r = subprocess.run(
        [sys.executable, str(REPO / "scripts" / "check_ui_bans.py")],
        capture_output=True,
        text=True,
    )
    assert r.returncode == 0, r.stdout + r.stderr
