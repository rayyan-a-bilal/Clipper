"""S5a caption-preset burn assay (card studio-redesign-2026-12-11.md §S5a).

For every preset in ``assets/styles/``: resolve it over the REAL config +
REAL safe-zone bundles (``overrides.resolve_caption`` — the exact four-layer
path), build the ASS through the EXACT rerender mapping
(``rerender._ass_text`` — shadow cfg over the M7a engine, no duplicated
logic), then BURN it with real ffmpeg+libass using the SAME filter as
``compose_final`` (``ass=<path>:fontsdir=assets/fonts``) over a solid dark
1080x1920 lavfi source with a deterministic synthetic word track.

Outputs per preset (default ``assets/styles/refs/``):
  - ``<id>.ass`` — the exact burned document (provenance)
  - ``<id>.png`` — one frame inside the FIRST caption event, where the
    karaoke cursor shows BOTH engine colors (sung white / unsung yellow)

CPU-only (libass + lavfi color source — no GPU, no NVENC). This is the
render assay rule (M7g/M7h pattern): the mock-subprocess tests assert
command strings, not pixels — the assay looks at pixels.

Usage (from the repo root, venv active):
    python scripts/style_assay.py                 # whole library
    python scripts/style_assay.py --presets quiet boldkar --t 0.75
"""

from __future__ import annotations

import argparse
import subprocess
import types
from pathlib import Path

from clipper.adapters import assets as m9_assets
from clipper.captions import FormatPreset
from clipper.config import Config
from clipper.models import Word
from clipper.overrides import resolve_caption

# Deliberate: the assay reuses the ONE rerender shadow-cfg mapping (the
# private helper) instead of duplicating it — a second copy could drift
# from the path the assay is proving.
from clipper.rerender import _ass_text

REPO_ROOT = Path(__file__).resolve().parents[1]

STYLES_DIR = REPO_ROOT / "assets" / "styles"
FONTS_DIR = REPO_ROOT / "assets" / "fonts"
REFS_DIR = STYLES_DIR / "refs"

# Solid dark slate — video-neutral, both karaoke colors read clearly.
BG = "0x1C2430"
W, H = 1080, 1920

# Deterministic synthetic transcript: 16 short words, 0.5 s each. Short
# words keep every preset's first event multi-word at the sampled time.
WORDS = [
    "this", "is", "the", "moment",
    "everything", "changed", "right", "here",
    "and", "nobody", "saw", "it",
    "coming", "at", "all", "now",
]
WORD_S = 0.5


def _words() -> list[Word]:
    return [
        Word(start=i * WORD_S, end=(i + 1) * WORD_S, text=w, prob=0.99)
        for i, w in enumerate(WORDS)
    ]


def _plan():
    """A tiktok-format stand-in for ClipPlan — words_to_ass reads only
    start/end/format (getattr default tiktok), the assay burns portrait."""
    return types.SimpleNamespace(
        clip_id="assay", start=0.0, end=len(WORDS) * WORD_S,
        format=FormatPreset.tiktok,
    )


def _ass_for(preset, cfg: Config, safe_zones: dict) -> str:
    resolved = resolve_caption(
        cfg.captions, preset, None, None, safe_zones
    )
    return _ass_text(cfg, _plan(), _words(), resolved)


def _burn(ass_path: Path, png_path: Path, t: float) -> None:
    cmd = [
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", f"color=c={BG}:s={W}x{H}:d=4:r=25",
        "-vf", f"ass={ass_path}:fontsdir={FONTS_DIR}",
        "-ss", f"{t}", "-frames:v", "1",
        str(png_path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"ffmpeg burn failed for {ass_path}:\n{proc.stderr[-2000:]}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--presets", nargs="*", default=None,
                    help="preset ids (default: every style in the library)")
    ap.add_argument("--t", type=float, default=0.75,
                    help="sample time (s) inside the first caption event")
    ap.add_argument("--out", default=str(REFS_DIR))
    args = ap.parse_args(argv)

    cfg = Config()
    safe_zones = m9_assets.load_safe_zones(REPO_ROOT / "assets" / "safe_zones.json")
    styles = m9_assets.load_styles(STYLES_DIR)
    ids = args.presets or sorted(styles)
    unknown = [i for i in ids if i not in styles]
    if unknown:
        ap.error(f"unknown preset id(s): {unknown}")

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    for sid in ids:
        ass_text = _ass_for(styles[sid], cfg, safe_zones)
        ass_path = out_dir / f"{sid}.ass"
        png_path = out_dir / f"{sid}.png"
        ass_path.write_text(ass_text, encoding="utf-8")
        _burn(ass_path, png_path, args.t)
        style_line = next(
            ln for ln in ass_text.splitlines() if ln.startswith("Style: Caption,")
        )
        events = sum(ln.startswith("Dialogue:") for ln in ass_text.splitlines())
        print(f"{sid}: {png_path.name} ({png_path.stat().st_size} bytes, "
              f"{events} events) | {style_line.split(',', 4)[1:4]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
