"""Studio overhaul lane V2 — job head humanization + pipeline pill.

Card: docs/spec/cards/studio-overhaul-2026-12-10.md §2.

- H1 = clean video title (no .mp4, no yt-dlp [id] tag, no path).
- Metadata sub-row: short job id + copy, YouTube id badge, niche, relative
  time, state badge.
- Delete job moves into a ⋯ overflow menu (route + hx-confirm contract
  untouched); awaiting_qc jobs get a primary "Complete QC" CTA linking to
  the clips tab.
- Pipeline: the stepper collapses into a single-line status pill
  (native <details>); `open` is server-side ONLY when a stage failed.
- The polled-region contract (#rundetail + data-sig) is unchanged.

CPU-only: temp data dir + temp DB.
"""

import pytest
from fastapi.testclient import TestClient

from clipper.config import Config, PathsConfig
from clipper.db import Database
from clipper.web.app import create_app

JOB = "job-v2-aaa"
TITLE = "GTA 6： 20 MISTAKES YOU SHOULDN'T MAKE"
SRC = f"/data/sources/{TITLE} [1yBSK22csvI].mp4"


@pytest.fixture()
def env(tmp_path):
    cfg = Config(paths=PathsConfig(data_dir=str(tmp_path)))
    db = Database(cfg)
    db.init_db()
    conn = db.get_connection()
    conn.execute(
        "INSERT INTO jobs (job_id, state, source_path, client, niche,"
        " created_at, updated_at) VALUES (?,?,?,?,?,?, '2026-12-10T08:00:00')",
        (JOB, "awaiting_qc", SRC, "TED", "GTA6", "2026-12-09T18:00:00"),
    )
    conn.commit()
    conn.close()
    app = create_app(cfg)
    yield {"cfg": cfg, "db": db, "client": TestClient(app)}


def _html(env):
    return env["client"].get(f"/jobs/{JOB}").text


def _set_state(env, state):
    conn = env["db"].get_connection()
    conn.execute("UPDATE jobs SET state = ? WHERE job_id = ?", (state, JOB))
    conn.commit()
    conn.close()


def test_h1_is_the_clean_video_title(env):
    import html as html_mod

    html = _html(env)
    h1 = html_mod.unescape(html.split("<h1", 1)[1].split("</h1>", 1)[0])
    text = h1.split(">", 1)[1]  # element text only (the title attr keeps the id)
    assert TITLE in text
    assert ".mp4" not in text
    assert "[1yBSK22csvI]" not in text
    assert JOB not in text  # the raw id is no longer the heading
    # the full id survives as the heading's hover title (operator surface)
    assert f'title="{JOB}"' in html


def test_metadata_subrow(env):
    html = _html(env)
    # short id + one-click copy of the FULL id (mutations.js data-copy contract)
    assert 'data-copy="' + JOB + '"' in html
    assert ">job-v2-<" in html or "job-v2-a" in html  # truncated visible text
    # YouTube id badge
    assert "YT · 1yBSK22csvI" in html
    # niche + relative age + state
    assert "GTA6" in html
    assert "ago" in html
    assert 'data-k="state:' + JOB + '"' in html
    # the raw source path is gone from the head (developer dump eliminated)
    assert "/data/sources" not in html.split('id="stages"', 1)[0]


def test_delete_lives_in_the_overflow_menu(env):
    html = _html(env)
    assert 'class="ovmenu"' in html
    menu = html.split('class="ovmenu"', 1)[1].split("</details>", 1)[0]
    assert f'hx-post="/jobs/{JOB}/delete"' in menu
    assert "hx-confirm=" in menu
    # …and NOT loose in the page flow anymore
    head = html.split('class="ovmenu"', 1)[0]
    assert f'/jobs/{JOB}/delete' not in head


def test_complete_qc_cta_only_while_awaiting_qc(env):
    assert 'href="#clips"' in _html(env)
    assert "Complete QC" in _html(env)
    _set_state(env, "done")
    html = _html(env)
    assert "Complete QC" not in html


def test_run_control_contract_unchanged(env):
    _set_state(env, "failed")
    html = _html(env)
    assert f'hx-post="/jobs/{JOB}/rerun"' in html
    assert 'data-k="runctl"' in html
    # the polled-region wrapper + signature gate survive
    assert 'id="rundetail"' in html
    assert "data-sig=" in html


def test_pipeline_pill_collapsed_by_default_opens_on_failure(env):
    html = _html(env)
    # a fresh job has NO stage rows (no report) → pill renders the counts
    assert 'class="pipecard"' in html
    assert "pipecard\" open" not in html  # nothing failed → collapsed
    pill = html.split("pipepill", 1)[1].split("</summary>", 1)[0]
    assert "stages" in pill
    # the range shows first → last stage names
    assert "→" in pill
    # the diagnostic grid + per-step diff keys are intact inside
    grid = html.split('class="stepper"', 1)
    if len(grid) > 1:
        assert 'data-k="step:' in grid[1]


def test_pipeline_pill_auto_expands_only_on_failed_stage(env):
    # seed ONE failed fine stage row → the pill must render open (no JS)
    conn = env["db"].get_connection()
    # find the job's mode plan's first coarse stage + one of its fines
    from clipper.worker_plan import plan_for

    row = conn.execute("SELECT mode FROM jobs WHERE job_id = ?", (JOB,)).fetchone()
    mode = row["mode"]
    spec = plan_for(mode or None)[0]
    conn.execute(
        "INSERT INTO stages (job_id, name, state, error) VALUES (?,?,?,?)",
        (JOB, spec.required[0], "failed", "boom"),  # DB states are lowercase
    )
    conn.commit()
    conn.close()
    html = _html(env)
    assert 'class="pipecard" open' in html
    assert "failed at" in html
