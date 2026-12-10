"""Studio overhaul lane V4 — style inspector beside the clips grid.

Card: docs/spec/cards/studio-overhaul-2026-12-10.md §4.

- batch-apply (#batch) rides the CLIPS tab as a page-level sibling of
  #tabpanel-clips inside .clipsplit — never inside a polled partial and
  never behind a tab switch;
- the knobs group into collapsible <details> sections (Preset &
  typography / Position & margins / Platform safe areas / Camera &
  follow) built by mutations.js INSIDE #batch-fields — the form
  serialization + wireKnobs contract is unchanged;
- Settings is pure per-job config: no #batch, no .primary;
- no-JS: the inspector's fold is a native <details open> — knobs still
  need JS (buildBatch), same as before, nothing new regressed.

CPU-only: temp data dir + temp DB.
"""

import pytest
from fastapi.testclient import TestClient

from clipper.config import Config, PathsConfig
from clipper.db import Database
from clipper.web.app import create_app

JOB = "job-v4-a"


@pytest.fixture
def env(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    cfg = Config(paths=PathsConfig(data_dir=str(data)))
    app = create_app(cfg, assets_dir=tmp_path / "no-assets")
    db = Database(cfg)
    assert db.create_job(JOB, "/tmp/v4.mp4", "client", "science")
    return TestClient(app)


def _page(env):
    return env.get(f"/jobs/{JOB}").text


def test_inspector_is_a_sibling_of_the_clips_tabpanel(env):
    html = _page(env)
    assert 'class="clipsplit"' in html
    split = html.split('class="clipsplit"', 1)[1]
    assert 'id="tabpanel-clips"' in split
    assert 'id="batch"' in split
    # the inspector comes AFTER the tabpanel (right-hand rail in source
    # order; the grid is 340px/1fr so it paints on the right)
    assert split.find('id="tabpanel-clips"') < split.find('id="batch"')


def test_batch_contract_survives_the_move(env):
    html = _page(env)
    start = html.find('id="batch"')
    body = html[start : start + 1600]
    for token in (
        'id="batch-fields"',
        'id="batch-form"',
        'id="batch-diff"',
        'id="batch-hint"',
        'id="batch-pending"',
        "Preview diff",
        "undo",
    ):
        assert token in body, token
    if "batch-sel" in html:
        # a job WITH clips carries the full apply contract
        assert 'hx-include=".batch-sel"' in body
    else:
        # zero-clip job (valid state): the act buttons stay disabled
        assert "disabled" in body
    # data attributes buildBatch reads stay on #batch itself
    assert "data-styles=" in body and "data-safe-zones=" in body


def test_batch_is_not_inside_any_polled_partial(env):
    # the #clips poller swaps #clips via outerHTML — if #batch lived in
    # jobdetail_clips.html every poll would wipe the knob wiring.
    partial = env.get(f"/partials/jobdetail_clips/{JOB}").text
    assert 'id="batch"' not in partial
    settings = env.get(f"/partials/jobtabs/{JOB}/settings").text
    assert 'id="batch"' not in settings


def test_inspector_css_gates_and_width():
    css = open("src/clipper/web/static/app.css").read()
    assert "grid-template-columns: minmax(0, 1fr) 340px" in css
    # the active-tab gate rides the .on class jobtabs.js toggles
    assert "html.js #tabpanel-clips:not(.on) ~ .inspector { display: none; }" in css
    # narrow viewports stack the rail under the grid
    assert "@media (max-width: 1200px)" in css


def test_mutations_builds_collapsible_groups():
    js = open("src/clipper/web/static/mutations.js").read()
    for group in ("Preset & typography", "Position & margins",
                  "Platform safe areas", "Camera & follow"):
        assert group in js
    assert 'class="inspgrp"' in js
    # #batch-fields stays the wiring target (contract)
    assert 'querySelector("#batch-fields")' in js


def test_selection_count_mirrors_into_the_inspector(env):
    html = _page(env)
    assert 'id="batch-mcount"' in html
    js = open("src/clipper/web/static/mutations.js").read()
    assert 'getElementById("batch-mcount")' in js
