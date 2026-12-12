"""Studio-redesign S5a (loop lane B4, 2026-12-12) — caption preset library.

Pins for the S5a content lane (card studio-redesign-2026-12-11.md §S5a,
decisions D-S5a-1..5 recorded in the card BEFORE code):

- every shipped preset in ``assets/styles/`` validates via the EXISTING
  loader (``adapters.assets.load_styles``) — no code change needed;
- the new presets set ONLY the knobs the M7a burn engine consumes
  (D-S5a-1 fence — no preset may imply an effect the burn ignores);
- every preset font is one of the 13 installed families (drift fence);
- default/compact stay byte-identical (additive-only acceptance);
- a burned reference frame (``assets/styles/refs/<id>.png``, 1080x1920)
  is committed for EVERY library preset + the .ass provenance file;
- the refs/ subdirectory never leaks into the loader (non-recursive glob);
- zero-is-valid: a junk styles dir degrades to {} through the app's
  best-effort loader (never a 500);
- the SPA-facing envelopes expose the style inventory (card item 8 —
  ``GET /api/styles`` + the editor envelope source carries ``styles``).

CPU-only: no ffmpeg, no GPU, no network. The assay script that PRODUCED
the committed refs is scripts/style_assay.py (run manually, evidence in
the card lane entry).
"""

from __future__ import annotations

import hashlib
import struct
from pathlib import Path

import pytest

from clipper.adapters import assets as assets_mod

REPO_ROOT = Path(__file__).resolve().parents[1]
STYLES_DIR = REPO_ROOT / "assets" / "styles"
REFS_DIR = STYLES_DIR / "refs"
FONTS_INVENTORY = REPO_ROOT / "assets" / "fonts" / "inventory.json"

#: The S5a additions (D-S5a-3 final set).
NEW_PRESET_IDS = {
    "boldkar",
    "cleanlower",
    "podstack",
    "hookfirst",
    "broadcast",
    "quiet",
}

#: D-S5a-1: the ONLY caption knobs the M7a burn engine (words_to_ass +
#: the rerender shadow-cfg mapping) actually consumes. A preset setting
#: anything else resolves fine but BURNS NOTHING — the fence keeps the
#: library honest until the engine-consumption pipeline card lands.
BURN_CONSUMED_CAPTION_KEYS = {
    "font",
    "size",
    "margin_v",
    "margin_l",
    "margin_r",
    "max_words",
    "max_line_chars",
    "max_lines",
}

#: Additive-only acceptance: default/compact must not change in this lane.
#: sha256 of the committed bytes (regenerating these on purpose is a
#: deliberate, dated spec decision — never a silent drift).
FROZEN_PRESET_SHA256 = {
    "default.json": (
        "e01741bf909073f355140d4a6af7db513f628ca3c6f7ebec72ffad09b463d47f"
    ),
    "compact.json": (
        "b406e24128500cfcf3d13cbb2f50a47adb9f734e4bca332f44564415a272383d"
    ),
}


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _png_size(path: Path) -> tuple[int, int]:
    """(width, height) from the PNG IHDR — zero-dependency header parse."""
    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", f"{path} is not a PNG"
    width, height = struct.unpack(">II", data[16:24])
    return width, height


# ---------------------------------------------------------------------------
# Loader + inventory (card acceptance: "every preset loads via the existing
# loader"; zero code change — load_styles picks the new files up as-is)
# ---------------------------------------------------------------------------


def test_all_shipped_presets_load_and_validate():
    styles = assets_mod.load_styles(STYLES_DIR)
    assert set(styles) >= {"default", "compact"} | NEW_PRESET_IDS
    # Loader contract: unique ids, schema_version 1, every preset a
    # validated StylePreset (load_styles raises otherwise).
    assert len(styles) == len({s.id for s in styles.values()})
    for sid, preset in styles.items():
        assert preset.id == sid
        assert preset.schema_version == 1
        assert preset.label.strip(), f"{sid}: empty label"


def test_refs_subdirectory_does_not_leak_into_the_loader():
    # refs/ holds .png + .ass files — load_styles globs *.json NON-
    # recursively, so the refs must never appear as style ids.
    assert REFS_DIR.is_dir() and any(REFS_DIR.glob("*.png"))
    styles = assets_mod.load_styles(STYLES_DIR)
    assert set(styles) == {p.stem for p in STYLES_DIR.glob("*.json")}


@pytest.mark.parametrize("sid", sorted(NEW_PRESET_IDS | {"default", "compact"}))
def test_every_preset_has_a_committed_assay_reference(sid: str):
    png = REFS_DIR / f"{sid}.png"
    ass = REFS_DIR / f"{sid}.ass"
    assert png.is_file(), f"missing burned reference frame refs/{sid}.png"
    assert ass.is_file(), f"missing assay provenance refs/{sid}.ass"
    assert png.stat().st_size > 5_000, f"refs/{sid}.png looks empty"
    # The render assay rule burns on the standard 1080x1920 frame.
    assert _png_size(png) == (1080, 1920), f"refs/{sid}.png is not 1080x1920"
    # Provenance: the committed .ass must be a real libass document.
    text = ass.read_text(encoding="utf-8")
    assert "[V4+ Styles]" in text and "Style: Caption," in text


def test_default_and_compact_are_byte_identical():
    # Additive-only acceptance (card S5a §10). These hashes were taken
    # from the pre-S5a committed tree; ANY change here is a deliberate,
    # dated spec decision — update with a recorded reason, never drift.
    assert _sha256(STYLES_DIR / "default.json") == FROZEN_PRESET_SHA256["default.json"]
    assert _sha256(STYLES_DIR / "compact.json") == FROZEN_PRESET_SHA256["compact.json"]


# ---------------------------------------------------------------------------
# D-S5a-1 / D-S5a-3 fences — honest presets
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("sid", sorted(NEW_PRESET_IDS))
def test_new_presets_set_only_burn_consumed_knobs(sid: str):
    preset = assets_mod.load_styles(STYLES_DIR)[sid]
    assert preset.caption is not None, f"{sid}: preset must carry caption identity"
    set_keys = set(preset.caption.model_dump(exclude_none=True))
    extra = set_keys - BURN_CONSUMED_CAPTION_KEYS
    assert not extra, (
        f"{sid}: caption knobs {sorted(extra)} resolve but do NOT reach the "
        "burn (D-S5a-1) — a preset must not imply an effect the engine "
        "ignores"
    )
    # D-S5a-2: caption identity only — no layout section.
    assert preset.layout is None, f"{sid}: new presets must not carry layout"


def test_new_preset_fonts_are_installed():
    import json

    inventory = json.loads(FONTS_INVENTORY.read_text(encoding="utf-8"))
    families = {f["family"] for f in inventory["fonts"]}
    styles = assets_mod.load_styles(STYLES_DIR)
    for sid in NEW_PRESET_IDS:
        font = styles[sid].caption.font
        assert font in families, f"{sid}: font {font!r} is not installed"


def test_new_presets_are_visually_distinct_on_the_identity_knobs():
    # The card's risk item: distinctness at thumbnail scale. The cheapest
    # honest fence — no two new presets may share the FULL identity tuple.
    styles = assets_mod.load_styles(STYLES_DIR)
    tuples = set()
    for sid in NEW_PRESET_IDS:
        c = styles[sid].caption
        tuples.add(
            (c.font, c.size, c.margin_v, c.margin_l, c.max_words,
             c.max_line_chars, c.max_lines)
        )
    assert len(tuples) == len(NEW_PRESET_IDS)


# ---------------------------------------------------------------------------
# Envelope exposure (card item 8) + zero-is-valid on junk
# ---------------------------------------------------------------------------


def test_editor_envelope_source_exposes_style_inventory():
    # Card item 8: the SPA editor envelope must enumerate styles (verified
    # by reading the lane source — the runtime envelope needs a seeded job;
    # the /api/styles runtime pin below covers the live path).
    src = (REPO_ROOT / "src" / "clipper" / "web" / "uimutate.py").read_text(
        encoding="utf-8"
    )
    assert '"styles": [' in src


def test_styles_api_lists_the_new_library(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from clipper.config import Config, PathsConfig
    from clipper.web.app import create_app

    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)
    data = tmp_path / "data"
    data.mkdir()
    cfg = Config(paths=PathsConfig(data_dir=str(data)))
    app = create_app(cfg, assets_dir=REPO_ROOT / "assets")
    client = TestClient(app)
    resp = client.get("/api/styles")
    assert resp.status_code == 200
    ids = {row["id"] for row in resp.json()["styles"]}
    assert ids >= {"default", "compact"} | NEW_PRESET_IDS


def test_junk_styles_dir_degrades_to_empty_never_a_500(tmp_path, monkeypatch):
    # Zero-is-valid on junk files (card S5a §11): the app's best-effort
    # loader turns a corrupted styles tree into {} — the dashboard keeps
    # serving pipeline state.
    junk = tmp_path / "assets" / "styles"
    junk.mkdir(parents=True)
    (junk / "broken.json").write_text("{not json", encoding="utf-8")
    from clipper.config import Config, PathsConfig
    from clipper.web.app import create_app

    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)
    data = tmp_path / "data"
    data.mkdir()
    cfg = Config(paths=PathsConfig(data_dir=str(data)))
    app = create_app(cfg, assets_dir=tmp_path / "assets")
    assert app.state.styles == {}
