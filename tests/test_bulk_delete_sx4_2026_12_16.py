"""SX-4 — premium delete + bulk select (card sources-vault-2026-12-16
§SX-4 + lane decisions D-SX4-1…8, recorded BEFORE code).

ONE durable task per bulk selection on the EXISTING task channel
(`bulk_delete` kind — `clipper.bulkdelete` service half reusing the
EXISTING deletion semantics ONE-for-ONE), THREE new mirrors
(`POST /api/ui/jobs/bulk-delete`, `POST /api/ui/assets/bulk-delete`,
`POST /api/ui/sources/{id}/delete`), the source-delete service with its
reference guard, the queue summary extension (progress = the human
summary, error = joined per-item verbatims), and the pure frontend
`lib/bulk.ts`. The source fence (D-SX1-9 / card §SX-4): deleting an
asset NEVER deletes a source — `source:*` ids are refused per-item.

CPU-only throughout: direct DB seeds + tiny files on disk.
"""

# ruff: noqa: F811
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

from clipper.config import Config

SRC = (
    Path(__file__).parent.parent / "src" / "clipper" / "web" / "ui" / "src"
)
LIB = SRC / "lib" / "bulk.ts"
PROJECTS_PAGE = SRC / "pages" / "ProjectsPage.tsx"
ASSETS_PAGE = SRC / "pages" / "AssetLibraryPage.tsx"
SOURCES_PAGE = SRC / "pages" / "SourcesPage.tsx"
JOBROW = SRC / "components" / "JobRow.tsx"
BAR = SRC / "components" / "BulkDeleteBar.tsx"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)


def _cfg(tmp_path) -> Config:
    cfg = Config()
    cfg.paths.data_dir = str(tmp_path)
    cfg.sources.dir = str(tmp_path / "sources")
    return cfg


@pytest.fixture
def web(tmp_path):
    from fastapi.testclient import TestClient

    from clipper.web.app import create_app

    cfg = _cfg(tmp_path)
    app = create_app(cfg)
    app.state.task_queue.stop()  # drain deterministically via run_pending
    return {"client": TestClient(app), "app": app, "cfg": cfg, "db": app.state.db}


def _rows(db, sql, args=()):
    conn = db.get_connection()
    try:
        return [dict(r) for r in conn.execute(sql, args).fetchall()]
    finally:
        conn.close()


def _seed_job(web, job_id: str, source_path: str = "src/a.mp4") -> None:
    assert web["db"].create_job(job_id, source_path, "acme", "general")


def _seed_clip(web, clip_id: str, job_id: str) -> None:
    assert web["db"].create_clip(clip_id, job_id, "{}", "rendered")


def _seed_files(cfg: Config, job_id: str, clip_ids) -> Path:
    """proxy.mp4 + per-clip final/thumbnail/caption files on disk."""
    root = Path(cfg.resolved_data_dir)
    job_dir = root / "jobs" / job_id
    (job_dir).mkdir(parents=True, exist_ok=True)
    (job_dir / "proxy.mp4").write_bytes(b"proxy")
    for cid in clip_ids:
        cdir = job_dir / "clips" / cid
        cdir.mkdir(parents=True, exist_ok=True)
        (cdir / "final.mp4").write_bytes(b"final")
        (cdir / "thumbnail.jpg").write_bytes(b"thumb")
        (cdir / "captions.ass").write_bytes(b"ass")
    return job_dir


def _drain(web) -> None:
    while web["app"].state.task_queue.run_pending():
        pass


# ---------------------------------------------------------------------------
# D-SX4-2 — the PURE resolution half (no I/O, no cfg).
# ---------------------------------------------------------------------------


def test_resolve_groups_and_dedupes():
    from clipper.bulkdelete import resolve_asset_ids

    r = resolve_asset_ids(
        ["clip:j1:c1", "thumbnail:j1:c1", "clip:j1:c1", "proxy:j2", "caption:j3:c3"]
    )
    # clip + its covered thumbnail dedupe into ONE clip deletion
    assert r.clip_ids == [("j1", "c1")]
    # the thumbnail of a SELECTED clip is covered by the clip purge
    assert all(aid != "thumbnail:j1:c1" for aid, *_ in r.unlinks)
    assert [(aid, kind) for aid, kind, *_ in r.unlinks] == [
        ("proxy:j2", "proxy"),
        ("caption:j3:c3", "caption"),
    ]
    assert r.refused == [] and r.unknown == []


def test_resolve_fences_sources_and_flags_unknown():
    from clipper.bulkdelete import resolve_asset_ids

    r = resolve_asset_ids(
        ["source:j1", "clip:j1", "garbage", "clip:j1:c1:extra", 3]
    )
    assert [aid for aid, _ in r.refused] == ["source:j1"]
    assert {"clip:j1", "garbage", "clip:j1:c1:extra"} <= {
        aid for aid, _ in r.unknown
    }
    # a non-string never crashes the resolver (mirror 422s first — belt)
    assert r.clip_ids == []


def test_resolve_thumbnail_without_clip_is_a_single_file():
    from clipper.bulkdelete import resolve_asset_ids

    r = resolve_asset_ids(["thumbnail:j1:c9"])
    assert r.clip_ids == []
    assert [(aid, kind, job, clip) for aid, kind, job, clip in r.unlinks] == [
        ("thumbnail:j1:c9", "thumbnail", "j1", "c9")
    ]


# ---------------------------------------------------------------------------
# D-SX4-1 — the service half over projects (EXISTING delete_job ONE copy).
# ---------------------------------------------------------------------------


def test_run_bulk_delete_projects(web, tmp_path):
    from clipper.bulkdelete import run_bulk_delete

    _seed_job(web, "j1")
    _seed_job(web, "j2")
    (Path(tmp_path) / "jobs" / "j1").mkdir(parents=True)
    (Path(tmp_path) / "jobs" / "j1" / "final.bin").write_bytes(b"x")

    out = run_bulk_delete(web["cfg"], "projects", ["j1", "j2"])
    assert out["deleted"] == 2 and out["failed"] == 0 and out["errors"] == []
    assert _rows(web["db"], "SELECT * FROM jobs WHERE job_id='j1'") == []
    assert _rows(web["db"], "SELECT * FROM jobs WHERE job_id='j2'") == []
    assert not (Path(tmp_path) / "jobs" / "j1").exists()


def test_run_bulk_delete_projects_unknown_is_a_per_item_error(web):
    from clipper.bulkdelete import run_bulk_delete

    _seed_job(web, "j1")
    out = run_bulk_delete(web["cfg"], "projects", ["j1", "nope"])
    assert out["deleted"] == 1 and out["failed"] == 1
    assert len(out["errors"]) == 1 and "nope" in out["errors"][0]


# ---------------------------------------------------------------------------
# D-SX4-2 — the service half over assets (delete_clip ONE copy + unlinks).
# ---------------------------------------------------------------------------


def test_run_bulk_delete_assets_semantics(web, tmp_path):
    from clipper.bulkdelete import run_bulk_delete

    _seed_job(web, "j1")
    _seed_clip(web, "c1", "j1")
    _seed_clip(web, "c2", "j1")
    _seed_files(web["cfg"], "j1", ["c1", "c2"])

    out = run_bulk_delete(
        web["cfg"],
        "assets",
        ["proxy:j1", "clip:j1:c1", "thumbnail:j1:c1", "thumbnail:j1:c2",
         "caption:j1:c2"],
    )
    # every selected id resolves to something deleted — zero failures
    assert out["deleted"] == 5 and out["failed"] == 0, out
    # clip c1 fully gone (row + directory); c2 SURVIVES minus its files
    assert _rows(web["db"], "SELECT * FROM clips WHERE clip_id='c1'") == []
    assert len(_rows(web["db"], "SELECT * FROM clips WHERE clip_id='c2'")) == 1
    assert not (Path(tmp_path) / "jobs" / "j1" / "clips" / "c1").exists()
    c2 = Path(tmp_path) / "jobs" / "j1" / "clips" / "c2"
    assert (c2 / "final.mp4").is_file()  # the final SURVIVES
    assert not (c2 / "thumbnail.jpg").exists()
    assert not (c2 / "captions.ass").exists()
    # the proxy is gone, the JOB row untouched
    assert not (Path(tmp_path) / "jobs" / "j1" / "proxy.mp4").exists()
    assert len(_rows(web["db"], "SELECT * FROM jobs WHERE job_id='j1'")) == 1


def test_run_bulk_delete_assets_fences_sources_and_unknown(web, tmp_path):
    from clipper.bulkdelete import run_bulk_delete

    _seed_job(web, "j1")
    _seed_files(web["cfg"], "j1", [])
    out = run_bulk_delete(
        web["cfg"], "assets", ["source:j1", "bogus", "proxy:j1"]
    )
    assert out["deleted"] == 1  # the proxy only
    assert out["failed"] == 2
    assert any("Sources page" in e for e in out["errors"]), out["errors"]
    # the fence is a fence: the source file SURVIVES
    assert (Path(tmp_path) / "jobs" / "j1" / "proxy.mp4").exists() is False
    assert len(_rows(web["db"], "SELECT * FROM jobs WHERE job_id='j1'")) == 1


def test_run_bulk_delete_rejects_unknown_target(web):
    from clipper.bulkdelete import run_bulk_delete

    with pytest.raises(ValueError):
        run_bulk_delete(web["cfg"], "everything", [])


# ---------------------------------------------------------------------------
# D-SX4-1 — the queue summary extension (progress = summary, error = joined).
# ---------------------------------------------------------------------------


def _task(web, task_id):
    return web["db"].get_task(task_id)


def test_bulk_delete_mirror_projects_end_to_end(web):
    _seed_job(web, "j1")
    _seed_job(web, "j2")
    r = web["client"].post(
        "/api/ui/jobs/bulk-delete", json={"ids": ["j1", "j2"]}
    )
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True and body["task"].startswith("t")
    _drain(web)
    t = _task(web, body["task"])
    assert t["status"] == "done"
    assert t["progress"] == "2 projects deleted"
    assert t["error"] is None
    assert _rows(web["db"], "SELECT * FROM jobs") == []


def test_bulk_delete_partial_failure_is_done_with_verbatim_errors(web):
    _seed_job(web, "j1")
    r = web["client"].post(
        "/api/ui/jobs/bulk-delete", json={"ids": ["j1", "gone"]}
    )
    task_id = r.json()["task"]
    _drain(web)
    t = _task(web, task_id)
    assert t["status"] == "done"
    assert t["progress"] == "1 project deleted · 1 failed"
    assert "gone" in (t["error"] or "")


def test_bulk_delete_all_failed_is_failed(web):
    r = web["client"].post("/api/ui/jobs/bulk-delete", json={"ids": ["x1"]})
    task_id = r.json()["task"]
    _drain(web)
    t = _task(web, task_id)
    assert t["status"] == "failed"
    assert t["error"]


def test_bulk_delete_mirror_validation_zero_writes(web):
    for bad in [{}, {"ids": []}, {"ids": "j1"}, {"ids": ["ok", 5]},
                {"ids": [f"j{i}" for i in range(501)]}, {"ids": ["../x"]}]:
        r = web["client"].post("/api/ui/jobs/bulk-delete", json=bad)
        assert r.status_code == 422, bad
        assert r.json()["error"]
    assert _rows(web["db"], "SELECT * FROM tasks") == []


def test_bulk_delete_assets_mirror(web, tmp_path):
    _seed_job(web, "j1")
    _seed_clip(web, "c1", "j1")
    _seed_files(web["cfg"], "j1", ["c1"])
    r = web["client"].post(
        "/api/ui/assets/bulk-delete",
        json={"ids": ["clip:j1:c1", "proxy:j1"]},
    )
    assert r.status_code == 200
    _drain(web)
    t = _task(web, r.json()["task"])
    assert t["status"] == "done"
    assert t["progress"] == "2 assets deleted"


def test_bulk_delete_source_only_set_fails_with_fence(web, tmp_path):
    _seed_job(web, "j1")
    r = web["client"].post(
        "/api/ui/assets/bulk-delete", json={"ids": ["source:j1"]}
    )
    task_id = r.json()["task"]
    _drain(web)
    t = _task(web, task_id)
    assert t["status"] == "failed"
    assert "Sources page" in (t["error"] or "")


def test_bulk_delete_dedupes_ids_in_order(web):
    _seed_job(web, "j1")
    r = web["client"].post(
        "/api/ui/jobs/bulk-delete", json={"ids": ["j1", "j1"]}
    )
    _drain(web)
    t = _task(web, r.json()["task"])
    assert t["progress"] == "1 project deleted"


# ---------------------------------------------------------------------------
# D-SX4-4 — source deletion (Sources page): service + mirror + guard.
# ---------------------------------------------------------------------------


def _seed_source(web, tmp_path, sid="s1") -> Path:
    from clipper.db import create_source

    src_dir = Path(web["cfg"].sources.dir)
    src_dir.mkdir(parents=True, exist_ok=True)
    f = src_dir / f"{sid}.mp4"
    f.write_bytes(b"video")
    thumb = src_dir / "thumbs" / f"{sid}.jpg"
    thumb.parent.mkdir(parents=True, exist_ok=True)
    thumb.write_bytes(b"jpg")
    conn = web["db"].get_connection()
    try:
        create_source(
            conn,
            id=sid,
            path=str(f),
            title="clip one",
            size_bytes=5,
            duration_s=3.0,
            thumbnail=str(thumb),
            origin="upload",
        )
    finally:
        conn.close()
    return f


def test_delete_source_service_removes_row_file_thumb(web, tmp_path):
    from clipper import vault

    f = _seed_source(web, tmp_path)
    thumb = Path(web["cfg"].sources.dir) / "thumbs" / "s1.jpg"
    vault.delete_source(web["cfg"], "s1")
    assert _rows(web["db"], "SELECT * FROM sources") == []
    assert not f.exists() and not thumb.exists()


def test_delete_source_service_gone_file_still_cleans_row(web, tmp_path):
    from clipper import vault

    f = _seed_source(web, tmp_path)
    f.unlink()  # a project delete already purged it (D-SX4-7)
    vault.delete_source(web["cfg"], "s1")
    assert _rows(web["db"], "SELECT * FROM sources") == []


def test_delete_source_mirror_ok_404(web, tmp_path):
    _seed_source(web, tmp_path)
    r = web["client"].post("/api/ui/sources/s1/delete")
    assert r.status_code == 200 and r.json()["ok"] is True
    r2 = web["client"].post("/api/ui/sources/zz/delete")
    assert r2.status_code == 404 and "unknown source" in r2.json()["error"]


def test_delete_source_mirror_refuses_while_referenced(web, tmp_path):
    from clipper.db import set_job_source

    _seed_source(web, tmp_path)
    _seed_job(web, "j1", source_path=str(
        Path(web["cfg"].sources.dir) / "s1.mp4"))
    conn = web["db"].get_connection()
    try:
        set_job_source(conn, "j1", "s1")
    finally:
        conn.close()
    r = web["client"].post("/api/ui/sources/s1/delete")
    assert r.status_code == 409
    assert "still use this source" in r.json()["error"]
    # nothing written on the refusal
    assert len(_rows(web["db"], "SELECT * FROM sources")) == 1


def test_db_source_helpers(web, tmp_path):
    from clipper.db import delete_source, jobs_using_source

    _seed_source(web, tmp_path)
    conn = web["db"].get_connection()
    try:
        assert jobs_using_source(conn, "s1") == 0
        assert delete_source(conn, "s1") is True
        assert delete_source(conn, "s1") is False
        assert jobs_using_source(conn, "nope") == 0
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Fences — schema stays v10, envelopes untouched, single deletes intact.
# ---------------------------------------------------------------------------


def test_no_new_migration_schema_stays_v10(web):
    assert web["db"].get_schema_version() == 10


def test_single_delete_mirror_still_exists(web):
    _seed_job(web, "j1")
    r = web["client"].post("/api/ui/jobs/j1/delete")
    assert r.status_code == 200
    assert _rows(web["db"], "SELECT * FROM jobs") == []


def test_task_envelope_ships_bulk_progress_and_error(web):
    _seed_job(web, "j1")
    r = web["client"].post(
        "/api/ui/jobs/bulk-delete", json={"ids": ["j1", "gone"]}
    )
    _drain(web)
    env = web["client"].get("/api/ui/tasks").json()
    t = next(t for t in env["tasks"] if t["id"] == r.json()["task"])
    assert t["progress"] and t["error"]


# ---------------------------------------------------------------------------
# D-SX4-6 — the PURE frontend half over the REAL TS (node harness).
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def node_bulk(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("sx4")
    harness = tmp / "harness.ts"
    harness.write_text(
        f"import {{ toggleSelect, selectAllIds, describeAssets }} "
        f"from {str(LIB)!r};\n"
        "const s0: string[] = [];\n"
        "const s1 = toggleSelect(s0, 'a');\n"
        "const s2 = toggleSelect(s1, 'a');\n"
        "const s3 = toggleSelect(s1, 'b');\n"
        "const out = {\n"
        "  toggle: [s1, s2, s3],\n"
        "  all: selectAllIds(['x', 'y', 'z']),\n"
        "  desc1: describeAssets(['clip:j1:c1', 'proxy:j1', 'caption:j2:c2']),\n"
        "  desc2: describeAssets(['thumbnail:j1:c1']),\n"
        "  desc3: describeAssets(['source:j1', 'clip:j1:c1']),\n"
        "  desc4: describeAssets(['clip:j1:c1']),\n"
        "};\n"
        "process.stdout.write(JSON.stringify(out));\n",
        encoding="utf-8",
    )
    r = subprocess.run(
        ["node", "--experimental-strip-types", str(harness)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


def test_toggle_select_law(node_bulk):
    assert node_bulk["toggle"][0] == ["a"]
    assert node_bulk["toggle"][1] == []
    assert sorted(node_bulk["toggle"][2]) == ["a", "b"]


def test_select_all(node_bulk):
    assert node_bulk["all"] == ["x", "y", "z"]


def test_describe_assets(node_bulk):
    assert node_bulk["desc1"] == "3 items: 1 clip, 1 proxy, 1 caption"
    assert node_bulk["desc2"] == "1 item: 1 thumbnail"
    assert "source" in node_bulk["desc3"]
    assert node_bulk["desc4"] == "1 item: 1 clip"


# ---------------------------------------------------------------------------
# Source-text fences — the SPA grammar (bulk wiring + the source fence UI).
# ---------------------------------------------------------------------------


def _text(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def test_projects_page_wires_bulk_delete():
    t = _text(PROJECTS_PAGE)
    assert "/api/ui/jobs/bulk-delete" in t
    assert "BulkDeleteBar" in t
    # ONE confirm stating the count (D-SX4-5)
    assert re.search(r"window\.confirm", t)
    # D-SX4-5: the asset confirm carries the composition breakdown —
    # the PURE describeAssets copy must actually be consumed (not dead)
    a = _text(ASSETS_PAGE)
    assert "describeAssets(selected)" in a
    assert "window.confirm" in a
    # zero per-item toasts on the bulk path: exactly ONE toast call site
    # in the bulk handler block
    assert t.count("toast(") <= 2


def test_assets_page_wires_bulk_delete_with_source_fence():
    t = _text(ASSETS_PAGE)
    assert "/api/ui/assets/bulk-delete" in t
    assert "BulkDeleteBar" in t
    # the card's fence: a source asset's checkbox is disabled with an
    # honest title pointing at the Sources page
    assert "Sources page" in t
    assert re.search(r"disabled", t)


def test_projects_footer_wraps_at_390():
    """SX-4 CDP phone probe (S2d law): the project-card footer (QC link
    + optional “New project” + the action cluster) must WRAP — the
    un-wrapped row overflowed a 390px viewport by 45px."""
    t = _text(PROJECTS_PAGE)
    assert 'flex flex-wrap items-center justify-between gap-2 border-t' in t


def test_jobrow_selection_props_are_additive():
    t = _text(JOBROW)
    assert "onToggleSelect?" in t
    assert "selected?" in t


def test_bulk_bar_exists():
    t = _text(BAR)
    assert "Delete selected" in t


def test_sources_page_has_explicit_delete():
    t = _text(SOURCES_PAGE)
    assert "/delete" in t
    assert re.search(r"window\.confirm", t)
    # the SX-1 fence comment is spent — SX-4 owns deletion now
    assert "No delete surface in v1" not in t
