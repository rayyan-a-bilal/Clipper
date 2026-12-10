# ruff: noqa: F811 — `client`/`env` are pytest FIXTURES imported from the
# M9f web test module (the project's shared fixture tree); ruff's F811
# flags every test function that takes them as a "redefinition", which is
# the standard pytest fixture-import pattern, not a real redefinition.
"""Redesign R2 (docs/spec/cards/redesign-2026-12-09.md) — job-page tabs.

Covers:
- the job page carries the ARIA tab bar + three panel wrappers, and ALL
  three sections stay server-rendered in the DOM (panels are toggled
  client-side only — every polled region and mutations.js hook keeps
  living in the DOM whether visible or not)
- no-JS resilience: no `hidden` attribute on any panel wrapper (the
  hide rule is scoped to html.js in app.css)
- the head poll route serves the LIGHT context: it must NOT rebuild the
  candidate registry / clip rail / gate / ASR views it never renders
  (the B3 defect was hiding in the 2.5 s poll path) — while the full
  page still computes the registry exactly once
- jobtabs.js pins: hash deep links, roving tabindex, no-op guard,
  test seam; base.html wires the script + the pre-paint `js` class
- the pipeline stepper stays inside the POLLED head fragment (the
  m14 key pins in test_ui_state_motion depend on it — R2 must not move
  the live strip behind a tab)
"""

import pathlib

import pytest
from test_m9f_web import JOB_A, client, env  # noqa: F401

from clipper.web import routes

TPLDIR = pathlib.Path(routes.__file__).parent / "templates"
STATIC = pathlib.Path(routes.__file__).parent / "static"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)


# ---------------------------------------------------------------------------
# 1 — the job page: tab bar + panels, all content server-rendered
# ---------------------------------------------------------------------------


def test_job_page_carries_the_tab_bar(client):
    c = client
    html = c.get(f"/jobs/{JOB_A}").text
    assert 'id="jobtabs"' in html
    assert 'role="tablist"' in html
    for tab in ("clips", "registry", "settings"):
        assert f'data-tab="{tab}"' in html, tab
        assert f'aria-controls="tabpanel-{tab}"' in html, tab
        assert f'data-tabpanel="{tab}"' in html, tab
    # the clips tab is the ARIA-selected default in markup
    assert 'id="jobtab-clips" data-tab="clips"' in html
    assert 'aria-selected="true"' in html


def test_job_page_stays_fully_server_rendered(client):
    # every panel's content is in the INITIAL html — polling swaps and
    # mutations.js hooks (#batch, #batch-fields, .batch-sel, #clips) find
    # their nodes on load regardless of which panel is visible
    c = client
    html = c.get(f"/jobs/{JOB_A}").text
    assert 'id="clips"' in html
    assert 'id="candidates"' in html  # registry
    assert 'id="batch"' in html and "batch-fields" in html  # settings
    assert "Quality-gate thresholds" in html
    assert "Candidate registry" in html


def test_no_hidden_attribute_on_panels_nojs_resilient(client):
    # a no-JS browser must still see every section: the hide rule is
    # `html.js .tabpanel { display:none }` + .on — never a markup `hidden`
    # (2026-12-10 U3: pin updated from the exact-tag literal to the
    # attribute CONTRACT — the audit's F4 fix added id/role/aria-*/tabindex
    # to these panels; `hidden` must stay absent and the ARIA wiring valid.)
    c = client
    html = c.get(f"/jobs/{JOB_A}").text
    for tab in ("clips", "registry", "settings"):
        assert f'data-tabpanel="{tab}"' in html
        assert "hidden" not in html.split(f'data-tabpanel="{tab}"')[0][-80:]
        # F4 (audit 2026-12-10): the tablist's aria-controls now resolves.
        assert f'id="tabpanel-{tab}"' in html
        assert f'aria-labelledby="jobtab-{tab}"' in html


def test_pipeline_stepper_stays_in_the_polled_head(client):
    # R2 deviation (documented in the card): the live pipeline strip is
    # NOT a tab — it lives in the polled head fragment (m14 step keys)
    # and stays visible while a run is in flight.
    c = client
    html = c.get(f"/partials/jobdetail/{JOB_A}").text
    assert 'id="stages"' in html
    assert 'data-k="step:' in html


# ---------------------------------------------------------------------------
# 2 — the head poll route serves the LIGHT context (B3-in-poll-path fix)
# ---------------------------------------------------------------------------


def test_head_poll_never_builds_the_registry(client, monkeypatch):
    c = client
    calls = []
    real = routes.candidate_registry

    def spy(app, job_id):
        calls.append(job_id)
        return real(app, job_id)

    monkeypatch.setattr(routes, "candidate_registry", spy)
    r = c.get(f"/partials/jobdetail/{JOB_A}")
    assert r.status_code == 200
    assert 'id="rundetail"' in r.text  # the head itself is intact
    assert calls == [], "the 2.5 s head poll must not rebuild the registry"


def test_head_poll_still_signs_and_gates(client):
    c = client
    html = c.get(f"/partials/jobdetail/{JOB_A}").text
    assert "data-sig=" in html  # the signature gate survives the slim ctx


def test_full_page_computes_the_registry_exactly_once(client, monkeypatch):
    c = client
    calls = []
    real = routes.candidate_registry

    def spy(app, job_id):
        calls.append(job_id)
        return real(app, job_id)

    monkeypatch.setattr(routes, "candidate_registry", spy)
    r = c.get(f"/jobs/{JOB_A}")
    assert r.status_code == 200
    assert calls == [JOB_A]


# ---------------------------------------------------------------------------
# 3 — jobtabs.js + base.html wiring pins
# ---------------------------------------------------------------------------


def test_jobtabs_js_contract():
    js = (STATIC / "jobtabs.js").read_text()
    assert 'getElementById("jobtabs")' in js  # no-op guard off the job page
    assert "hashchange" in js  # deep links + back/forward
    assert "aria-selected" in js
    assert "tabIndex" in js  # roving tabindex (ARIA tabs)
    assert "ArrowLeft" in js and "Home" in js and "End" in js
    assert "__clipperTabs" in js  # headless-browser test seam
    # panels are toggled by CLASS only — never removed/reordered, so
    # polled regions inside them survive
    assert "classList.toggle" in js
    assert "removeChild" not in js and "innerHTML" not in js


def test_base_wires_jobtabs_and_the_painting_js_class():
    base = (TPLDIR / "base.html").read_text()
    assert "/static/jobtabs.js" in base
    assert 'classList.add("js")' in base  # pre-paint, inside the head script


def test_css_scopes_the_panel_hiding_to_js():
    css = (STATIC / "app.css").read_text()
    assert "html.js .tabpanel { display: none; }" in css
    assert "html.js .tabpanel.on { display: block; }" in css
    assert ".jobtabs" in css
    # no-JS must never hide content: a bare `.tabpanel { display:none }`
    # rule would brick the page without JS
    assert "\n.tabpanel {" not in css
