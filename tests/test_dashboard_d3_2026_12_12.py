"""Dashboard-evolution D3 (2026-12-12) — Asset Library lane pins.

`#/assets` becomes the real index (D-D3-1…4): read-only
`GET /api/ui/assets` (the one new endpoint — db readers + stat, safe
paths, honest missing-file badges) + `AssetLibraryPage` replacing the D0
stub. The card's acceptance asks for a DISK-VS-API PARITY PIN: every
artifact that exists on disk is listed, every listed file exists on disk
(or carries exists=false only under the card's degradation rule — db row
claims rendered but the file is gone).

Backend contract pins first, then source pins, then the dist-freshness
pin (the built bundle must actually contain the new page).
"""

from __future__ import annotations

from pathlib import Path

from clipper.config import Config, PathsConfig
from clipper.db import Database
from clipper.models import ClipPlan, ClipPlansArtifact, Layout

UI_SRC = Path(__file__).parent.parent / "src" / "clipper" / "web" / "ui" / "src"
DIST = UI_SRC.parent / "dist"
APP_TSX = (UI_SRC / "App.tsx").read_text(encoding="utf-8")
API_TS = (UI_SRC / "lib" / "api.ts").read_text(encoding="utf-8")
ASSETS_PAGE = UI_SRC / "pages" / "AssetLibraryPage.tsx"


# ---------------------------------------------------------------------------
# Seeding helpers — disk truth first, db rows second (the order the
# product's own writers use).
# ---------------------------------------------------------------------------

def _app(tmp_path):
    from fastapi.testclient import TestClient

    from clipper.web import create_app

    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    cfg = Config(paths=PathsConfig(data_dir=str(data_dir)))
    return cfg, TestClient(create_app(cfg))


def _mkjob(cfg, job_id, *, source_exists=True, source_outside=False,
           client="acme", proxy=True, created_source="my video.mp4"):
    """Create a job row + its on-disk artifacts. Returns (job_dir,
    source_path-as-recorded)."""
    db = Database(cfg)
    root = cfg.resolved_data_dir
    if source_outside:
        src = tmp_outside(cfg, created_source)
    else:
        src_dir = root / "sources"
        src_dir.mkdir(parents=True, exist_ok=True)
        src = src_dir / created_source
        if source_exists:
            src.write_bytes(b"\x00source")
    assert db.create_job(job_id, str(src), client, "gaming")
    job_dir = root / "jobs" / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    if proxy:
        (job_dir / "proxy.mp4").write_bytes(b"\x00proxy")
    return job_dir, str(src)


def tmp_outside(cfg, name):
    """A file the jobs table could record that lives OUTSIDE the data
    root — the /media route must never serve it (path discipline pin)."""
    p = cfg.resolved_data_dir.parent / f"outside-{name}".replace(" ", "_")
    p.write_bytes(b"\x00x")
    return p


def _write_plans(job_dir, job_id, clip_id, title):
    plan = ClipPlan(
        clip_id=clip_id, job_id=job_id, start=10.0, end=52.5,
        layout=Layout.center_crop, crop_path=[], weighted_score=8.0,
        title=title, hook_overlay="", description="", hashtags=[],
        status="pending_qc",
    )
    path = job_dir / "clip_plans.json"
    plans = []
    if path.is_file():
        import json

        plans = [
            ClipPlan.model_validate(p)
            for p in json.loads(path.read_text(encoding="utf-8"))["plans"]
        ]
    plans.append(plan)
    path.write_text(
        ClipPlansArtifact(plans=plans).model_dump_json(indent=2) + "\n",
        encoding="utf-8",
    )


def _mkclip(cfg, job_dir, job_id, clip_id, *, title=None, status="rendered",
            final=True, thumb=True, captions=True, export=False):
    """Clip row + its on-disk artifacts (each file independently
    deletable to exercise the missing-file rule)."""
    db = Database(cfg)
    assert db.create_clip(clip_id, job_id, "{}", status=status)
    _write_plans(job_dir, job_id, clip_id, title or f"{clip_id} title")
    clip_dir = job_dir / "clips" / clip_id
    clip_dir.mkdir(parents=True, exist_ok=True)
    if final:
        (clip_dir / "final.mp4").write_bytes(b"\x00" * 64)
    if thumb:
        (clip_dir / "thumbnail.jpg").write_bytes(b"\x00thumb")
    if captions:
        (clip_dir / "captions.ass").write_text("[Events]\n", encoding="utf-8")
    if export:
        exp = (cfg.resolved_data_dir / "exports" / job_id / clip_id)
        exp.mkdir(parents=True, exist_ok=True)
        (exp / "final.mp4").write_bytes(b"\x00export")


def _by_id(body):
    return {a["id"]: a for a in body["assets"]}


# ---------------------------------------------------------------------------
# D-D3-2 — the index IS the disk truth
# ---------------------------------------------------------------------------

def test_api_ui_assets_lists_disk_truth(tmp_path):
    cfg, client = _app(tmp_path)
    root = cfg.resolved_data_dir
    job_dir, src = _mkjob(cfg, "j-alpha")
    _mkclip(cfg, job_dir, "j-alpha", "j-alpha-clip01", export=True)

    body = client.get("/api/ui/assets").json()
    assert body["schema_version"] == 1
    rows = _by_id(body)

    # -- source: listed, exists, url ONLY because it is under the root ----
    s = rows["source:j-alpha"]
    assert s["type"] == "source"
    assert s["exists"] is True
    assert s["url"] == "/media/sources/my video.mp4"
    assert s["title"] == "my video"          # pretty_title: extension off
    assert s["client"] == "acme"
    assert s["size_bytes"] == (root / "sources" / "my video.mp4").stat().st_size

    # -- proxy: listed because the file exists -----------------------------
    p = rows["proxy:j-alpha"]
    assert p["exists"] is True
    assert p["url"].endswith("/jobs/j-alpha/proxy.mp4")

    # -- clip: the rendered final, with the export FLAG (never a separate
    #    asset — Deliverable 4.2: exports are duplicates) ------------------
    c = rows["clip:j-alpha:j-alpha-clip01"]
    assert c["exists"] is True
    assert c["exported"] is True             # exports/<jid>/<cid>/final.mp4
    assert c["url"].endswith("/jobs/j-alpha/clips/j-alpha-clip01/final.mp4")
    assert c["title"] == "j-alpha-clip01 title"   # real plan title
    assert not any(a["type"] == "export" for a in body["assets"])

    # -- thumbnail + caption: listed while the files exist ------------------
    assert rows["thumbnail:j-alpha:j-alpha-clip01"]["exists"] is True
    cap = rows["caption:j-alpha:j-alpha-clip01"]
    assert cap["url"].endswith("/captions.ass")

    # -- DISK-VS-API PARITY (the card's acceptance): every listed file that
    #    claims exists=true really is on disk under the data root. ---------
    for a in body["assets"]:
        if a["exists"]:
            assert a["url"] is not None
            assert (root / a["url"].removeprefix("/media/")).is_file()
    listed_urls = {a["url"] for a in body["assets"]}
    assert len(listed_urls) == len(body["assets"])  # no duplicate assets
    expected = {
        "source:j-alpha", "proxy:j-alpha",
        "clip:j-alpha:j-alpha-clip01",
        "thumbnail:j-alpha:j-alpha-clip01",
        "caption:j-alpha:j-alpha-clip01",
    }
    assert expected <= set(rows)


def test_missing_file_degrades_honestly(tmp_path):
    """db row claims rendered but the file is gone → exists=false badge
    row (never a silent vanish, never a broken player); a never-rendered
    clip emits NO clip row at all."""
    cfg, client = _app(tmp_path)
    job_dir, _ = _mkjob(cfg, "j-miss")
    _mkclip(cfg, job_dir, "j-miss", "j-miss-clip01", status="rendered")
    _mkclip(cfg, job_dir, "j-miss", "j-miss-clip02", status="pending_qc",
            final=False, thumb=False, captions=False)
    # The render finished once (db says rendered), then the file went away.
    (job_dir / "clips" / "j-miss-clip01" / "final.mp4").unlink()

    rows = _by_id(client.get("/api/ui/assets").json())
    c1 = rows["clip:j-miss:j-miss-clip01"]
    assert c1["exists"] is False
    assert c1["size_bytes"] is None and c1["mtime"] is None
    # its thumbnail/caption still exist on disk and stay listed
    assert rows["thumbnail:j-miss:j-miss-clip01"]["exists"] is True
    # never-rendered clip: not an asset
    assert "clip:j-miss:j-miss-clip02" not in rows
    assert "thumbnail:j-miss:j-miss-clip02" not in rows


def test_source_outside_root_gets_null_url(tmp_path):
    """Path discipline: a recorded source path outside the data root is
    listed honestly but NEVER served (url null — /media stays root-only)."""
    cfg, client = _app(tmp_path)
    _mkjob(cfg, "j-ext", source_outside=True)
    rows = _by_id(client.get("/api/ui/assets").json())
    s = rows["source:j-ext"]
    assert s["exists"] is True
    assert s["url"] is None


def test_missing_source_file_listed_as_missing(tmp_path):
    cfg, client = _app(tmp_path)
    _mkjob(cfg, "j-gone", source_exists=False)
    s = _by_id(client.get("/api/ui/assets").json())["source:j-gone"]
    assert s["exists"] is False
    assert s["size_bytes"] is None


# ---------------------------------------------------------------------------
# D-D3-1 — the query contract
# ---------------------------------------------------------------------------

def test_type_filter_and_q_and_sort(tmp_path):
    cfg, client = _app(tmp_path)
    ja, _ = _mkjob(cfg, "j-a", client="acme")
    jb, _ = _mkjob(cfg, "j-b", client="brickhouse", created_source="other.mp4")
    _mkclip(cfg, ja, "j-a", "j-a-clip01")
    _mkclip(cfg, jb, "j-b", "j-b-clip01", title="Branded Outro")

    # type filter
    clips = client.get("/api/ui/assets", params={"type": "clip"}).json()["assets"]
    assert {a["id"] for a in clips} == {
        "clip:j-a:j-a-clip01", "clip:j-b:j-b-clip01"}
    sources = client.get("/api/ui/assets", params={"type": "source"}).json()["assets"]
    assert {a["job_id"] for a in sources} == {"j-a", "j-b"}

    # q — case-insensitive over title/client/clip_id/job_id (a title hit
    # matches EVERY asset of that clip — thumbs/captions share the title)
    q = client.get("/api/ui/assets", params={"q": "BRANDED"}).json()["assets"]
    assert q and all(a["clip_id"] == "j-b-clip01" for a in q)
    assert "clip:j-b:j-b-clip01" in {a["id"] for a in q}
    q = client.get("/api/ui/assets", params={"q": "brickhouse"}).json()["assets"]
    assert {a["job_id"] for a in q} == {"j-b"}
    assert client.get("/api/ui/assets", params={"q": "zzz"}).json()["assets"] == []

    # sort=largest — size desc (clip final is 64 bytes, source 6-7 bytes)
    big = client.get("/api/ui/assets", params={"sort": "largest"}).json()["assets"]
    sizes = [a["size_bytes"] for a in big if a["size_bytes"] is not None]
    assert sizes == sorted(sizes, reverse=True)
    assert big[0]["id"] == "clip:j-a:j-a-clip01"

    # sort=recent / oldest — mtime direction (nulls last in both)
    recent = client.get("/api/ui/assets", params={"sort": "recent"}).json()["assets"]
    oldest = client.get("/api/ui/assets", params={"sort": "oldest"}).json()["assets"]
    mt = [a["mtime"] for a in recent if a["mtime"] is not None]
    assert mt == sorted(mt, reverse=True)
    assert [a["mtime"] for a in oldest if a["mtime"] is not None] == sorted(mt)
    # nulls (the missing rows) never lead
    assert recent[0]["exists"] is True


def test_unknown_type_or_sort_is_422(tmp_path):
    cfg, client = _app(tmp_path)
    r = client.get("/api/ui/assets", params={"type": "export"})
    assert r.status_code == 422 and "error" in r.json()
    r = client.get("/api/ui/assets", params={"sort": "random"})
    assert r.status_code == 422 and "error" in r.json()


def test_empty_index_is_honest_empty(tmp_path):
    cfg, client = _app(tmp_path)
    body = client.get("/api/ui/assets").json()
    assert body == {"schema_version": 1, "assets": []}


def test_proxy_without_file_lists_nothing(tmp_path):
    cfg, client = _app(tmp_path)
    _mkjob(cfg, "j-nop", proxy=False)
    rows = _by_id(client.get("/api/ui/assets").json())
    assert "proxy:j-nop" not in rows
    assert "source:j-nop" in rows


# ---------------------------------------------------------------------------
# D-D3-3 — the page replaces the stub (source pins)
# ---------------------------------------------------------------------------

def test_asset_library_page_source_pins():
    assert ASSETS_PAGE.is_file(), "pages/AssetLibraryPage.tsx must exist"
    src = ASSETS_PAGE.read_text(encoding="utf-8")
    assert '"/api/ui/assets"' in src
    assert "?download=1" in src or "download=1" in src, "G7 download anchors"
    assert 'preload="none"' in src, "video previews stay lazy"
    assert 'data-role="asset-card"' in src
    # explicit grid columns (S0 lesson: implicit grids overflow at 390px)
    assert "grid-cols-1" in src
    # the missing badge is the card's degradation rule, visible
    assert "missing" in src.lower()


def test_app_routes_assets_to_real_page_and_stub_is_gone():
    assert "AssetLibraryPage" in APP_TSX
    assert "AssetLibraryStub" not in APP_TSX, "the D0 stub must be deleted"
    assert '"#/assets"' in APP_TSX


def test_api_ts_types():
    assert "UiAsset" in API_TS
    assert "AssetsEnvelope" in API_TS


def test_dist_is_fresh():
    """The committed bundle must actually contain the new page (the
    D0/D1/D2 lesson: TestClient alone never catches unwired UI)."""
    joined = "\n".join(
        p.read_text(encoding="utf-8", errors="ignore")
        for p in sorted(DIST.rglob("*.js"))
    )
    assert "#/assets" in joined
    assert "asset-card" in joined, "dist is stale — run npm run build"
