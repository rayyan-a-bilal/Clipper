"""UI-polish lane (docs/spec/cards/ui-polish-2026-12-11.md) — pins.

Frontend-only lane, so the pins are dist-freshness pins (same pattern as
the R4/R5 lanes): the BUILT bundle must carry the theme machinery and the
one-view GPU strip. TestClient + a green build cannot see routing or
client bugs, but it CAN see that the committed dist matches the source
tree (the repo ships dist/ and prod runs no Node).
"""

from __future__ import annotations

from pathlib import Path

DIST = Path(__file__).resolve().parents[1] / "src" / "clipper" / "web" / "ui" / "dist"
ASSETS = DIST / "assets"


def _bundle_text() -> str:
    js = sorted(ASSETS.glob("index-*.js"))
    css = sorted(ASSETS.glob("index-*.css"))
    assert js and css, "committed dist missing — run the build (npm run build)"
    return (js[-1].read_text(encoding="utf-8") + css[-1].read_text(encoding="utf-8"))


def test_dark_theme_tokens_and_toggle_shipped() -> None:
    """P1: the built bundle carries the .dark token scope, the card token,
    the persisted theme key, and the pre-paint bootstrap script."""
    text = _bundle_text()
    assert ".dark{" in text or ".dark {" in text, "no .dark scope in built css"
    assert "--color-card" in text, "card token missing"
    assert "clipper.theme" in text, "theme persistence key missing"
    index_html = (DIST / "index.html").read_text(encoding="utf-8")
    assert "clipper.theme" in index_html, "no pre-paint theme bootstrap in index.html"


def test_gpu_page_is_one_view_no_metric_toggle() -> None:
    """P2: the GPU page ships the sparkline strip + the one-view copy, and
    the per-metric toggle chart is GONE."""
    text = _bundle_text()
    assert "GPUs, one view" in text, "one-view GPU heading missing"
    assert "GPU util (%)" not in text, "old per-metric toggle labels still shipped"
    assert "gpu-spark" in text, "sparkline class missing"


def test_root_font_scale_shipped() -> None:
    """P4: the operator's 125% zoom preference is the DEFAULT — the built css
    pins the SPA root font-size (rem scale follows; px micro-labels were
    converted to rem in the same lane)."""
    text = _bundle_text()
    assert "font-size:125%" in text.replace(" ", ""), "root font-size 125% missing"


def test_readme_documents_dark_mode_and_react_ui() -> None:
    """P3: the README names the React dashboard and dark mode."""
    readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(
        encoding="utf-8"
    )
    low = readme.lower()
    assert "dark mode" in low, "README does not mention dark mode"
    assert "/ui" in readme, "README does not point at the React dashboard route"

