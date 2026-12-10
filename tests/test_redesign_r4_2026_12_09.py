# ruff: noqa: F811 — `client`/`env` are pytest FIXTURES imported from the
# M9f web test module (the project's shared fixture tree); ruff's F811
# flags every test function that takes them as a "redefinition", which is
# the standard pytest fixture-import pattern, not a real redefinition.
"""Redesign R4 (docs/spec/cards/redesign-2026-12-09.md §3.4) — clip-page
disclosure hierarchy. CPU-only, fixture tree reused.

Covers:
- provenance + versions become collapsed native <details> (audit
  material, one click away) — ids and FULL content fidelity survive
- the #edit DOM contract (data-* attrs + #css-stage + #edit-forms) is
  untouched — the accordion is built INSIDE #edit-forms by mutations.js
- mutations.js accordion pins: exclusive open, Trim default-open,
  aria-expanded, focus-into-section, h3-free sections stay flat
- CSS pins: collapsed bodies hidden, audit summary voice
"""

import pathlib

import pytest
from test_m9f_web import CLIP01, client, env  # noqa: F401

STATIC = pathlib.Path(__file__).parent.parent / "src" / "clipper" / "web" / "static"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)


# ---------------------------------------------------------------------------
# 1 — the clip page: audit sections collapse, editor contract intact
# ---------------------------------------------------------------------------


def test_audit_sections_are_collapsed_details(client):
    html = client.get(f"/clips/{CLIP01}").text
    assert '<details class="auditgroup" id="provenance">' in html
    assert '<details class="auditgroup" id="versions">' in html
    # collapsed by default — no `open` attribute on either
    for anchor in ('id="provenance">', 'id="versions">'):
        head = html.split(anchor)[0][-60:]
        assert "open" not in head, anchor


def test_audit_content_fidelity_survives(client):
    # the m9-9 winner table + version history still render IN the html
    # (collapsed ≠ removed: audit material keeps full fidelity)
    html = client.get(f"/clips/{CLIP01}").text
    assert "layer-job" in html and "layer-clip" in html
    assert "snapshot ·" in html  # plan-snapshot marker (m9-12)
    assert "final.mp4" in html
    # summaries speak the compressed sechead voice
    assert "winning layer per knob" in html
    assert "the latest is always final.mp4" in html


def test_edit_dom_contract_untouched(client):
    html = client.get(f"/clips/{CLIP01}").text
    assert 'id="css-stage"' in html
    assert 'id="edit-forms"' in html
    assert 'data-clip=' in html and 'data-plan=' in html
    # the accordion is NOT in server markup — mutations.js builds it
    assert "edtoggle" not in html.split('id="edit-forms"')[1][:40]


# ---------------------------------------------------------------------------
# 2 — mutations.js accordion contract
# ---------------------------------------------------------------------------


def test_mutations_js_accordion_contract():
    js = (STATIC / "mutations.js").read_text()
    assert "wireAccordion" in js
    assert "edbody" in js and "edtoggle" in js
    assert "aria-expanded" in js
    assert "edsec-open" in js
    # Trim is the primary act form → default-open, pinned by its form hook
    assert '.trim-form' in js.split("function wireAccordion")[1]
    # exclusive open: opening one closes the siblings
    body = (
        js.split("function wireAccordion")[1]
        .split("btn.addEventListener")[1]
        .split("});")[0]
    )
    assert "setOpen(s, false, false)" in body
    # focus moves into the opened section (card §3.4)
    assert "first.focus()" in js


def test_css_hides_collapsed_bodies():
    css = (STATIC / "app.css").read_text()
    assert ".edsec:not(.edsec-open) > .edbody { display: none; }" in css
    assert ".edtoggle" in css
    assert ".auditgroup > summary" in css
    # the dirty dot stays on the h3 (visible while collapsed)
    assert ".edsec.dirty > h3::before" in css
