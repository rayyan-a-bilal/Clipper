"""Studio overhaul lane V1 — app shell & left sidebar (2026-12-10).

Card: docs/spec/cards/studio-overhaul-2026-12-10.md §1.

The shell replaces the top-only navbar: persistent 240px left sidebar
(brand / labelled primary nav with badge counts / recent-jobs quick-jump /
bottom-pinned system-status card) + a compact breadcrumb top header.

CPU-only: temp data dir + temp DB, no GPU / network / model access.
"""


import pytest
from fastapi.testclient import TestClient

from clipper.config import Config, PathsConfig
from clipper.db import Database
from clipper.web.app import create_app

J1 = "job-v1-aaa"
J2 = "job-v1-bbb"


@pytest.fixture()
def env(tmp_path):
    cfg = Config(paths=PathsConfig(data_dir=str(tmp_path)))
    db = Database(cfg)
    db.init_db()
    conn = db.get_connection()
    conn.execute(
        "INSERT INTO jobs (job_id, state, source_path, client, niche, created_at)"
        " VALUES (?,?,?,?,'', '2026-12-10T08:00:00')",
        (J1, "awaiting_qc", "/data/sources/GTA 6： 20 MISTAKES [1yBSK22csvI].mp4", ""),
    )
    conn.execute(
        "INSERT INTO jobs (job_id, state, source_path, client, niche, created_at)"
        " VALUES (?,?,?,?,'', '2026-12-09T08:00:00')",
        (J2, "done", "/data/sources/Another Talk [Wd-vKw3XYP0].mp4", ""),
    )
    conn.commit()
    conn.close()
    app = create_app(cfg)
    yield {"cfg": cfg, "db": db, "client": TestClient(app)}


def test_shell_renders_sidebar_with_labelled_nav(env):
    html = env["client"].get("/").text
    assert '<div class="shell">' in html
    assert '<aside class="sidebar">' in html
    assert 'class="navgroup sbnav" aria-label="primary"' in html
    # primary links survive the move (jobs lives at "/", outbox at /posts)
    assert 'href="/"' in html and 'href="/posts"' in html
    # compact breadcrumb header exists
    assert '<header class="tophead">' in html
    # the old top-only navbar is gone
    assert '<header class="topbar">' not in html


def test_badge_counts_track_attention_and_ready_posts(env):
    conn = env["db"].get_connection()
    conn.execute(
        "INSERT INTO posts (id, clip_id, platform, state, dry_run, attempts,"
        " created_at, updated_at) VALUES ('p1',?,'manual','pending',1,0,?,?)",
        (f"{J1}-clip01", "2026-12-10T08:00:00", "2026-12-10T08:00:00"),
    )
    conn.commit()
    conn.close()
    html = env["client"].get("/").text
    # one job needs attention (awaiting_qc) → jobs badge = 1
    assert 'title="1 jobs need attention"' in html
    # one ready post (pending) → outbox badge = 1
    assert 'title="1 posts ready to publish"' in html


def test_recent_jobs_show_clean_titles_not_paths(env):
    html = env["client"].get("/").text
    # scope to the sidebar quick-jump list — the job LIST cells still show
    # the raw source path on purpose (operator surface).
    rec = html.split('class="sbrec"', 1)[1].split("</aside>", 1)[0]
    assert "GTA 6： 20 MISTAKES" in rec
    assert "[1yBSK22csvI]" not in rec
    assert ".mp4" not in rec
    assert "/data/sources" not in rec
    # quick-jump links to the job pages
    assert f'href="/jobs/{J1}"' in html


def test_system_status_card_reports_worker_queue_and_exit(env):
    html = env["client"].get("/").text
    assert 'class="sbstatus"' in html
    assert "worker" in html and ">free<" in html
    assert "queue" in html and ">idle<" in html
    # exit moved into the status card but keeps its U6 htmx contract
    assert 'id="quitbtn"' in html
    assert 'hx-post="/api/shutdown"' in html
    assert "hx-confirm=" in html


def test_worker_held_flips_the_status_card(env):
    from clipper import worker

    with worker.worker_lock(env["cfg"]):
        html = env["client"].get("/").text
    assert '>held</b>' in html


def test_crumbs_live_in_the_header_not_the_content(env):
    # seed a clip_plans-less job is fine — job page needs no artifacts to render head
    html = env["client"].get(f"/jobs/{J1}").text
    head = html.split("<main", 1)[0]
    assert 'class="crumbs"' in head          # breadcrumb in the top header
    body = html.split("<main", 1)[1]
    assert 'class="crumbs"' not in body      # …and NOT duplicated in content


def test_shell_queries_survive_pre_outbox_db(tmp_path):
    # a DB without the posts table must still render (badge hides)
    cfg = Config(paths=PathsConfig(data_dir=str(tmp_path)))
    db = Database(cfg)
    db.init_db()
    conn = db.get_connection()
    conn.execute("DROP TABLE posts")
    conn.commit()
    conn.close()
    app = create_app(cfg)
    html = TestClient(app).get("/").text
    assert 'class="sidebar"' in html


def test_no_inline_event_handlers_in_shell(env):
    # Same fence semantics as the U6 app-wide test: banned pattern is
    # ` onclick=`-style (whitespace + full attribute name). The font-link
    # ` onload="this.media='all'"` non-blocking pattern is NOT matched by
    # it ("on" sits between the space and "load") and stays allowed.
    import re

    events = "click|load|error|mouseover|mouseout|submit|change|keyup|keydown"
    inline = re.compile(rf"\s(?:{events})=")
    for path in ("/", f"/jobs/{J1}"):
        assert not inline.search(env["client"].get(path).text), path
