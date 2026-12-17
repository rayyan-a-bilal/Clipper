"""O1 — unified intake landing (card opus-intake-2026-12-12 §Lane O1).

The jobs-page landing becomes the OpusClip anatomy: "+ Drop video link"
pill (left) + upload affordance (file picker + drag-drop, S3U UX) +
recipe pill dropdown (right), submitting through the O0 JSON mirrors —
NEVER the classic HTMX intake POSTs. A recipe is a CLIENT-SIDE PRESET
over the EXISTING knob vocabulary (`sources.parse_job_knobs`: client /
niche / mode / captions / format) — no new backend concept, no lying
control:

  * LIVE recipes preset only knobs the server already honors;
  * COMING recipes (AI b-roll, clean up recording) are visible but
    DISABLED with a "soon" badge and carry ZERO knobs (D2 — they cannot
    submit anything);
  * translate + dub are ROADMAP ONLY — the words must not appear in the
    SPA at all until a pipeline lane exists;
  * the upload affordance defers to the SERVER allowlist (config knob
    `sources.upload_extensions`) — the client never mirrors an extension
    list, so the two can never drift.

Pins are source-level for the mapping/honesty rules (the established
pattern) + runtime pins that the recipe knob payloads survive the O0
mirrors, + the committed-bundle freshness/ban-guard discipline.

CPU-only: FixtureDownloader/FixtureMediaAdapter, no network, no ffmpeg.
"""

# ruff: noqa: F811
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

from clipper.config import Config

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

UI_SRC = REPO / "src" / "clipper" / "web" / "ui" / "src"
DIST = REPO / "src" / "clipper" / "web" / "ui" / "dist"
ASSETS = DIST / "assets"

#: The server knob vocabulary — ONE parser (sources.parse_job_knobs).
SERVER_MODES = {"smart", "quick"}
SERVER_FORMATS = {"tiktok", "landscape", "square"}

#: The card's honesty table (§Recipes): recipe id -> the knobs the
#: preset may set, exactly as the server honors them today.
RECIPE_KNOBS = {
    "gaming": {'mode': "smart", "niche": "gaming"},
    "longvideo": {"mode": "smart"},
    "autoedit": {"mode": "quick"},
    "captions": {"captions": "yes"},
    "reframe": {"format": "tiktok"},
}

URL = "https://example.com/watch?v=o1test"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)


@pytest.fixture
def web(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from clipper import adapters
    from clipper.adapters.download import FixtureDownloader
    from clipper.adapters.media import FixtureMediaAdapter
    from clipper.web.app import create_app

    cfg = Config()
    cfg.paths.data_dir = str(tmp_path)
    cfg.sources.dir = str(tmp_path / "sources")
    monkeypatch.setattr(
        "clipper.adapters.download.get_downloader", lambda c: FixtureDownloader()
    )
    monkeypatch.setattr(
        adapters.media, "get_adapter", lambda *a, **kw: FixtureMediaAdapter()
    )
    app = create_app(cfg)
    app.state.task_queue.stop()  # drain deterministically via run_pending
    return {"client": TestClient(app), "app": app, "cfg": cfg}


def _ui_sources() -> list[Path]:
    return sorted(p for p in UI_SRC.rglob("*") if p.suffix in (".ts", ".tsx"))


def _blob() -> str:
    return "\n".join(p.read_text(encoding="utf-8") for p in _ui_sources()).lower()


def _recipes_src() -> str:
    p = UI_SRC / "lib" / "recipes.ts"
    assert p.exists(), "lib/recipes.ts missing — the table must be source-level"
    return p.read_text(encoding="utf-8")


def _recipe_blocks(src: str) -> dict[str, str]:
    """Split recipes.ts into per-recipe blocks keyed by recipe id."""
    blocks: dict[str, str] = {}
    parts = re.split(r'\{\s*id:\s*"', src)
    for part in parts[1:]:
        rid = part.split('"', 1)[0]
        blocks[rid] = part
    return blocks


# ------------------------------------------------------- recipe table pins


def test_recipe_table_covers_the_cards_live_and_coming_recipes():
    """Card §Recipes (user's list): the five LIVE recipes and the two
    COMING ones exist with their user-facing labels; translate + dub are
    ROADMAP ONLY and must not be shown."""
    src = _recipes_src()
    for label in (
        "Clip gaming streams",
        "Clip long video",
        "Auto-edit talking videos",
        "Add captions",
        "Reframe social edits",
        "AI b-roll",
        "Clean up recording",
    ):
        assert label in src, f"recipe label {label!r} missing from the recipe table"


def test_roadmap_recipes_are_not_shown():
    """Card §Recipes: translate + dub are roadmap only ('do not show
    until a pipeline lane exists') — the words must not appear anywhere
    in the SPA source (scanner-trap aware: comments included)."""
    blob = _blob()
    # Tailwind's `translate-x-*` transform utilities are NOT the word —
    # only a bare "translate" (the recipe concept) or "dub" count.
    assert not re.search(r"translate(?!-)", blob), "roadmap word 'translate' leaked"
    assert not re.search(r"\bdub\b", blob), "roadmap word 'dub' leaked"


def test_live_recipes_preset_only_real_server_knobs():
    """A recipe may only set knobs the server ALREADY honors
    (sources.parse_job_knobs): mode smart|quick, format tiktok|
    landscape|square, captions yes|no, niche text. Every LIVE recipe
    presets exactly the card's mapping, and no recipe emits a knob
    value outside the server vocabulary."""
    src = _recipes_src()
    blocks = _recipe_blocks(src)
    for rid, knobs in RECIPE_KNOBS.items():
        assert rid in blocks, f"recipe {rid!r} missing from the recipe table"
        block = blocks[rid]
        for key, value in knobs.items():
            assert re.search(
                rf'{key}:\s*"{re.escape(str(value))}"', block
            ), f"recipe {rid!r} does not preset {key}={value!r}"
    # Vocabulary fence: every mode/format literal in the table is one the
    # server parser accepts (anything else would be silently coerced).
    for mode in set(re.findall(r'mode:\s*"([^"]+)"', src)):
        assert mode in SERVER_MODES, f"recipe knob mode={mode!r} is not a server knob"
    for fmt in set(re.findall(r'format:\s*"([^"]+)"', src)):
        assert fmt in SERVER_FORMATS, f"recipe knob format={fmt!r} is not a server knob"


def test_coming_recipes_carry_no_knobs_and_cannot_submit():
    """D2 (visible-but-disabled honesty): COMING recipes ship ZERO knobs
    (there is nothing to preset — a control that submits would be lying)
    and the dropdown renders them DISABLED with a soon badge."""
    src = _recipes_src()
    blocks = _recipe_blocks(src)
    for rid in ("broll", "cleanup"):
        assert rid in blocks, f"coming recipe {rid!r} missing"
        assert 'status: "coming"' in blocks[rid], f"{rid!r} must be marked coming"
        assert re.search(r"knobs:\s*\{\s*\}", blocks[rid]), (
            f"coming recipe {rid!r} must carry NO knobs"
        )
    form = (UI_SRC / "pages" / "NewJobForm.tsx").read_text(encoding="utf-8")
    assert "disabled" in form, "coming recipe options must render disabled"
    assert "soon" in form.lower(), "coming options need the honest soon badge"


# ---------------------------------------------------------- landing pins


def test_landing_submits_through_the_o0_mirrors_never_classic():
    """O1 rule: the landing posts to the JSON mirrors only — the classic
    HTMX intake POSTs are what T1b deletes; the SPA must not lean on
    them (the literals carry the leading quote so the mirror paths
    cannot satisfy this pin)."""
    form = (UI_SRC / "pages" / "NewJobForm.tsx").read_text(encoding="utf-8")
    assert '"/api/ui/jobs/new"' in form, "URLs must submit via the O0 mirror"
    assert '"/api/ui/jobs/upload"' in form, "uploads must submit via the O0 mirror"
    assert '"/jobs/new"' not in form, "classic POST /jobs/new is forbidden in the SPA"
    assert '"/jobs/upload"' not in form, "classic POST /jobs/upload is banned here"
    # The S3 URL-only honesty label is SUPERSEDED — upload is now wired.
    assert "isn't wired yet" not in form


def test_upload_affordance_defers_to_the_server_allowlist():
    """S3U UX lands here (file picker + drag-drop), but the extension
    allowlist is a SERVER config knob — the client must never mirror an
    extension list (drift = a lying picker). No `accept` attribute on
    the file input, no extension literals anywhere in the SPA."""
    form = (UI_SRC / "pages" / "NewJobForm.tsx").read_text(encoding="utf-8")
    assert 'type="file"' in form, "the file-picker affordance must exist"
    assert "accept=" not in form, (
        "the file input must not filter extensions client-side — "
        "sources.upload_extensions (server) is the single authority"
    )
    blob = _blob()
    for ext in ("mp4", "webm", ".mkv", ".m4v"):
        assert ext not in blob, f"extension literal {ext!r} in the SPA — drift risk"
    # Drag-drop onto the landing is part of the affordance.
    assert "onDrop" in form and "dragover" in form.lower()


def test_intake_keeps_the_s0_primitive_and_the_real_knobs():
    """The S3 pill anatomy survives (D3): PillInput primitive, the
    'more options' disclosure keeps niche/captions/format individually
    reachable, and mode reaches the server through the existing knob."""
    form = (UI_SRC / "pages" / "NewJobForm.tsx").read_text(encoding="utf-8")
    assert "PillInput" in form  # the S0 primitive, not a hand-rolled input
    assert "more options" in form
    assert "niche" in form and "captions" in form and "format" in form
    assert '"quick"' in form and '"smart"' in form


# ------------------------------------------------------ runtime pins (O0)


def _task_rows(app):
    conn = app.state.db.get_connection()
    rows = conn.execute("SELECT * FROM tasks ORDER BY created_at").fetchall()
    conn.close()
    return rows


def test_url_mirror_carries_the_recipe_knob_payload(web):  # noqa: ANN001
    """The gaming recipe's preset (mode=smart + niche=gaming) rides the
    O0 URL mirror into a durable task payload — the server honors the
    recipe with ZERO new backend concepts."""
    tc = web["client"]
    r = tc.post(
        "/api/ui/jobs/new",
        json={
            "url": URL,
            "niche": "gaming",
            "mode": "smart",
            "captions": "yes",
            "format": "tiktok",
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True and body["task"]
    rows = _task_rows(web["app"])
    assert rows[0]["kind"] == "download"
    payload = json.loads(rows[0]["payload"])
    assert payload["niche"] == "gaming"
    assert payload["mode"] == "smart"
    assert payload["format"] == "tiktok"
    assert payload["captions"] is True


def test_upload_mirror_carries_the_knob_fields(web):  # noqa: ANN001
    """Multipart intake carries the same knob vocabulary as form fields
    (uploads.submit_upload filters string fields through
    sources.parse_job_knobs) — the quick recipe survives the upload
    lane too."""
    tc = web["client"]
    r = tc.post(
        "/api/ui/jobs/upload",
        files={"file": ("talk.mp4", b"\x00fake-video", "video/mp4")},
        data={"niche": "", "mode": "quick", "captions": "no", "format": "square"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True and body["task"]
    rows = _task_rows(web["app"])
    assert rows[0]["kind"] == "upload"
    payload = json.loads(rows[0]["payload"])
    assert payload["mode"] == "quick"
    assert payload["format"] == "square"
    assert payload["captions"] is False
    # Server-derived spool name only (D1 discipline — unchanged by O1).
    assert Path(payload["path"]).name.startswith("upload_")


# ------------------------------------------------- committed-bundle pins


def test_committed_bundle_is_o1_fresh():
    """dist-freshness discipline (prod runs no Node): the committed
    bundle must carry the landing's visible vocabulary — including the
    COMING labels, which are deliberately VISIBLE (D2)."""
    js = sorted(ASSETS.glob("index-*.js"))
    assert js, "committed dist missing — run npm run build"
    blob = js[-1].read_text(encoding="utf-8")
    for marker in ("Clip gaming streams", "Clean up recording", "Drop a video link"):
        assert marker in blob, f"dist/ looks stale — {marker!r} not in bundle"


def test_real_dist_still_passes_the_ban_guard():
    """ONE SOURCE since SP-4 triage: tests/webdist.py (was copy-pasted in
    32 lane files, three drifted bodies). The pin stays per-lane; the
    implementation does not."""
    from webdist import assert_dist_ban_clean

    assert_dist_ban_clean()
