"""Button integrity + swap-storm fixes (2026-12-09, user: "pipeline
stalled… recheck all the buttons").

Two contracts pinned here:

1. **Signature-gated polling swaps.** The 2.5 s pollers swap their region's
   outerHTML unconditionally — which DESTROYS AND RECREATES every button
   inside (RUN included) every 2.5 s. A click whose mousedown/mouseup
   straddles a swap is silently lost (audit log showed zero /run requests
   while the user was clicking RUN on a queued job). Fix: every polled
   fragment carries ``data-sig`` (a content signature); the
   ``htmx:beforeSwap`` handler in livepoll.js CANCELS the swap when the
   incoming signature equals the current one — the DOM (and its buttons)
   are only touched when something actually changed.

2. **No dead buttons.** Every hx-post/hx-get target in templates and
   static JS must resolve to a registered app route (or a static/media
   path). This test is the permanent guard against buttons that point at
   routes that were renamed/removed.
"""

from __future__ import annotations

import re
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from clipper.config import Config, PathsConfig, WebConfig
from clipper.db import Database
from clipper.web import create_app

SRC = Path(__file__).resolve().parents[1] / "src/clipper/web"
JOB = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"


def _client():
    tmp = Path(tempfile.mkdtemp())
    (tmp / "data").mkdir(parents=True, exist_ok=True)
    cfg = Config(
        paths=PathsConfig(data_dir=str(tmp / "data")), web=WebConfig(auth=False)
    )
    client = TestClient(create_app(cfg))
    return cfg, client


def _mkjob(cfg, job_id: str = JOB, state: str = "queued") -> None:
    db = Database(cfg)
    assert db.create_job(job_id, "/tmp/x.mp4", "c", "n")
    conn = db.get_connection()
    try:
        conn.execute(
            "UPDATE jobs SET state = ? WHERE job_id = ?", (state, job_id)
        )
        conn.commit()
    finally:
        conn.close()


def _sig(html: str) -> str:
    m = re.search(r'data-sig="([^"]*)"', html)
    assert m, "fragment carries no data-sig"
    return m.group(1)


# ---------------------------------------------------------------------------
# 1. content signatures on the polled fragments
# ---------------------------------------------------------------------------

def test_joblist_fragment_has_stable_signature(tmp_path):
    cfg, client = _client()
    _mkjob(cfg)
    a = _sig(client.get("/partials/joblist").text)
    b = _sig(client.get("/partials/joblist").text)
    assert a == b, "signature changed with no data change — swaps would storm"


def test_joblist_signature_changes_with_state(tmp_path):
    cfg, client = _client()
    _mkjob(cfg, state="queued")
    a = _sig(client.get("/partials/joblist").text)
    _mkjob(cfg, job_id="bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", state="done")
    b = _sig(client.get("/partials/joblist").text)
    assert a != b, "signature did not react to a state change"


def test_jobdetail_fragment_has_signature_and_reacts_to_stages(tmp_path):
    cfg, client = _client()
    _mkjob(cfg)
    html1 = client.get(f"/partials/jobdetail/{JOB}").text
    assert 'data-sig="' in html1
    sig1 = _sig(html1)
    # a stage transition MUST change the signature (progress is visible)
    conn = Database(cfg).get_connection()
    try:
        conn.execute(
            "INSERT INTO stages (job_id, name, state) VALUES (?, ?, ?)",
            (JOB, "transcribe", "running"),
        )
        conn.commit()
    finally:
        conn.close()
    sig2 = _sig(client.get(f"/partials/jobdetail/{JOB}").text)
    assert sig1 != sig2


def test_beforeswap_handler_cancels_identical_swaps():
    """The JS half of the contract: identical signature → cancel swap."""
    js = (SRC / "static/livepoll.js").read_text()
    assert "htmx:beforeSwap" in js
    assert "data-sig" in js
    assert "preventDefault" in js


# ---------------------------------------------------------------------------
# 2. button audit — every hx-post/hx-get/fetch target hits a real route
# ---------------------------------------------------------------------------

def _route_patterns(client: TestClient) -> list[str]:
    app = client.app
    return [r.path for r in app.routes if hasattr(r, "path")]


def _normalize(url: str) -> str:
    """Template/JS interpolation → a single '*' segment token."""
    url = url.split("?")[0].split("#")[0]
    url = re.sub(r"\{\{.*?\}\}", "*", url, flags=re.S)
    url = re.sub(r"\$\{[^}]*\}", "*", url)
    url = re.sub(r"<%.*?%>", "*", url, flags=re.S)
    return url


def _matches(patterns: list[str], url: str) -> bool:
    segs = [s for s in url.split("/") if s]
    for p in patterns:
        psegs = [s for s in p.split("/") if s]
        if len(segs) != len(psegs):
            continue
        if all(
            a == b or a == "*" or b.startswith("{")
            for a, b in zip(segs, psegs, strict=True)
        ):
            return True
    return False


@pytest.mark.parametrize("filename", ["mutations.js", "pipewrap.js", "livepoll.js"])
def test_js_urls_hit_real_routes(filename):
    _, client = _client()
    routes = _route_patterns(client)
    js = (SRC / "static" / filename).read_text()
    urls = set(re.findall(r'hx-(?:post|get)="([^"$]+)"', js))
    urls |= set(re.findall(r'fetch\("([^"]+)"', js))
    for url in urls:
        if not url.startswith("/"):
            continue
        assert _matches(routes, _normalize(url)), f"{filename}: {url} is a dead target"


def test_template_urls_hit_real_routes():
    _, client = _client()
    routes = _route_patterns(client)
    tpl_dir = SRC / "templates"
    dead: list[str] = []
    for tpl in tpl_dir.rglob("*.html"):
        # collapse Jinja expressions FIRST — they may contain quotes
        # (e.g. {{ "rerun" if x else "run" }}) which would break a
        # quote-delimited extraction.
        text = re.sub(r"\{\{.*?\}\}", "*", tpl.read_text(), flags=re.S)
        for attr in ("hx-post", "hx-get"):
            for url in re.findall(attr + r'="([^"]+)"', text):
                if not url.startswith("/"):
                    continue
                norm = _normalize(url)
                if not _matches(routes, norm):
                    dead.append(f"{tpl.name}: {attr}={url}")
    assert not dead, "dead button targets:\n" + "\n".join(dead)
