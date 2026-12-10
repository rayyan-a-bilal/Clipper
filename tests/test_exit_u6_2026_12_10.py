"""Audit 2026-12-10 lane U6 — exit button de-inline-JS (F6, CSP progress).

The nav "exit" control was the app's last inline event handler
(`onclick="confirm…fetch…window.close()"` — banned pattern + dead-end
feedback). It is now a plain htmx button hitting the SAME route with the
SAME flash contract. These tests pin:
- zero inline event handlers on rendered pages (regression fence for CSP);
- the exit button's htmx wiring (route + #flash target + hx-confirm);
- the /api/shutdown flash contract stays (pinned in test_web_controls).
"""

import re

import pytest
from fastapi.testclient import TestClient

from clipper.config import Config, PathsConfig
from clipper.web.app import create_app

_EVENTS = "click|load|error|mouseover|mouseout|submit|change|keyup|keydown"
INLINE_HANDLER = re.compile(rf"\s(?:{_EVENTS})=")


@pytest.fixture
def client(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    cfg = Config(paths=PathsConfig(data_dir=str(data)))
    return TestClient(create_app(cfg, assets_dir=tmp_path / "no-assets"))


@pytest.mark.parametrize("path", ["/", "/login"])
def test_no_inline_event_handlers(client, path):
    # login.html renders without auth too (it is a standalone document)
    r = client.get(path, follow_redirects=True)
    assert not INLINE_HANDLER.search(r.text), "inline event handler leaked into markup"


def test_exit_button_is_htmx_wired(client):
    html = client.get("/").text
    assert 'hx-post="/api/shutdown"' in html
    assert 'hx-target="#flash"' in html
    assert "hx-confirm=" in html
    assert 'id="quitbtn"' in html
