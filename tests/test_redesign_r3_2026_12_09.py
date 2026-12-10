# ruff: noqa: F811 — `client`/`env` are pytest FIXTURES imported from the
# M9f web test module (the project's shared fixture tree); ruff's F811
# flags every test function that takes them as a "redefinition", which is
# the standard pytest fixture-import pattern, not a real redefinition.
"""Redesign R3 (docs/spec/cards/redesign-2026-12-09.md) — jobs-list
attention grouping + Done collapse. CPU-only, fixture tree reused.

Covers:
- grouping: Needs you (awaiting_qc + failed) → In flight (queued +
  running) → Done (collapsed <details>) → Other catch-all; every job
  in the DB appears EXACTLY ONCE regardless of state
- the m14 data-k cell/state keys, the data-sig poll gate and the
  no-push-url audit pin all survive inside the grouped markup
- jobgroups.js pins: localStorage persistence, toggle capture, swap
  re-arm, no-op guard; base.html wires it
- CSS: the done group keeps the grid rhythm; group heads exist
"""

import pathlib

import pytest
from test_m9f_web import client, env  # noqa: F401

STATIC = pathlib.Path(__file__).parent.parent / "src" / "clipper" / "web" / "static"
TPLDIR = pathlib.Path(__file__).parent.parent / "src" / "clipper" / "web" / "templates"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)


def _mkjob(cfg, job_id: str, state: str) -> dict:
    from clipper.db import Database

    db = Database(cfg)
    db.create_job(job_id, f"/tmp/{job_id}.mp4", "client-x", "science")
    with db.get_connection() as conn:
        conn.execute(
            "UPDATE jobs SET state = ? WHERE job_id = ?", (state, job_id)
        )
    return {"job_id": job_id, "state": state}


def test_groups_render_in_attention_order(client, env):
    c = client
    _mkjob(env["cfg"], "aaaaaaaa00000000000000000000000aa", "awaiting_qc")
    _mkjob(env["cfg"], "bbbbbbbb00000000000000000000000b", "failed")
    _mkjob(env["cfg"], "cccccccc00000000000000000000000c", "queued")
    _mkjob(env["cfg"], "dddddddd00000000000000000000000d", "done")
    html = c.get("/partials/joblist").text

    i_need = html.index("Needs you")
    i_flight = html.index("In flight")
    i_done = html.index("Done")
    assert i_need < i_flight < i_done
    # the done group is a collapsed <details> (no `open` in markup —
    # jobgroups.js opens it only if the user chose open last time)
    assert '<details class="donegroup" id="donegroup">' in html
    assert "open>" not in html.split('id="donegroup"')[1][:20]


def test_every_job_appears_exactly_once(client, env):
    c = client
    for i, state in enumerate(
        ["awaiting_qc", "failed", "queued", "running", "done"]
    ):
        _mkjob(env["cfg"], f"{i:032x}", state)
    html = c.get("/partials/joblist").text
    for i in range(5):
        jid = f"{i:032x}"
        assert html.count(f'href="/jobs/{jid}"') == 1, jid
        assert f'data-k="job:{jid}"' in html


def test_unknown_state_never_hides_a_job(client, env):
    c = client
    _mkjob(env["cfg"], "ffffffff0000000000000000000000ff", "weird_state")
    html = c.get("/partials/joblist").text
    assert "Other" in html
    assert 'data-k="job:ffffffff0000000000000000000000ff"' in html


def test_poll_gate_and_keys_survive_grouping(client, env):
    c = client
    _mkjob(env["cfg"], "eeeeeeee00000000000000000000000e", "running")
    html = c.get("/partials/joblist").text
    assert 'id="joblist"' in html
    assert "data-sig=" in html
    assert 'hx-trigger="load, every 2500ms"' in html  # running → poll armed
    assert "hx-push-url" not in html  # 2026-12-07 audit pin
    assert 'data-k="state:eeeeeeee00000000000000000000000e"' in html


def test_quiet_when_all_terminal(client, env):
    c = client
    _mkjob(env["cfg"], "99999999000000000000000000009999", "done")
    html = c.get("/partials/joblist").text
    assert "hx-get" not in html.split('id="joblist"')[1].split(">")[0]


def test_jobgroups_js_contract():
    js = (STATIC / "jobgroups.js").read_text()
    assert 'getElementById("donegroup")' in js  # no-op guard
    assert "clipper.done" in js  # the persistence key
    assert ", true)" in js  # toggle does not bubble — capture phase
    assert "htmx:afterSwap" in js  # re-arm after poll swaps
    assert "joblist" in js


def test_base_wires_jobgroups():
    base = (TPLDIR / "base.html").read_text()
    assert "/static/jobgroups.js" in base


def test_css_keeps_the_grid_rhythm():
    css = (STATIC / "app.css").read_text()
    assert ".grouphead" in css
    assert "details.donegroup {" in css
    assert "display: grid" in css.split("details.donegroup {")[1].split("}")[0]
