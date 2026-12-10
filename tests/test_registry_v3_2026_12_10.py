"""Studio overhaul lane V3 — candidate registry table.

Card: docs/spec/cards/studio-overhaul-2026-12-10.md §3.

- candidate ids render as single-line `#c0117-0119` mono badges (full id
  on hover) — never the wrapped full hash;
- windows are MM:SS timecodes with the duration;
- weighted scores are colour-coded pills (emerald ≥ 7.2, amber 5.5–7.1,
  gray < 5.5);
- a filter bar (All / Selected / Near misses > 6.0) tops the table —
  JS enhancement; markup stays complete without JS.

CPU-only: temp data dir + temp DB + fixture artifacts.
"""


import pytest
from fastapi.testclient import TestClient

from clipper.config import Config, PathsConfig
from clipper.db import Database
from clipper.models import (
    Candidate,
    CandidatesArtifact,
    ClipDecision,
    ScoredClip,
    ScoresArtifact,
    SelectionArtifact,
)
from clipper.web.app import create_app

JOB = "job-v3-aaa"


def _cand(n, start, end):
    return Candidate(
        cand_id=f"{JOB}-c{n:05d}-{int(end):04d}",
        start=start, end=end, sentence_range=(1, 2), cheap_score=0.7,
    )


def _score(cand_id, hook=5):
    return ScoredClip(
        cand_id=cand_id, hook=hook, payoff=5, self_contained=5,
        emotion=5, clarity=5, suggested_in=0, suggested_out=0,
    )


def _decide(cand_id, weighted, selected=False, eligible=True, reasons=None):
    return ClipDecision(
        cand_id=cand_id, weighted=weighted, eligible=eligible,
        gate_reasons=reasons or [], suppressed_by=None, selected=selected,
        cut_reject_reason=None,
    )


@pytest.fixture()
def env(tmp_path):
    cfg = Config(paths=PathsConfig(data_dir=str(tmp_path)))
    db = Database(cfg)
    db.init_db()
    conn = db.get_connection()
    conn.execute(
        "INSERT INTO jobs (job_id, state, source_path,"
        " client, niche, created_at, updated_at)"
        " VALUES (?,?,?,?,?,?, '2026-12-10T08:00:00')",
        (JOB, "awaiting_qc", "/data/sources/Talk [abcdefghijk].mp4", "", "x",
         "2026-12-10T08:00:00"),
    )
    conn.commit()
    conn.close()
    jdir = tmp_path / "jobs" / JOB
    jdir.mkdir(parents=True)
    hi = _cand(117, 1326.0, 1358.0)          # weighted 8.1 → selected
    mid = _cand(244, 600.0, 640.0)           # weighted 6.4 → near miss
    lo = _cand(9, 100.0, 128.0)              # weighted 4.2 → suppressed
    (jdir / "candidates.json").write_text(
        CandidatesArtifact(schema_version=1, candidates=[hi, mid, lo]).model_dump_json()
    )
    (jdir / "scores.json").write_text(
        ScoresArtifact(
            schema_version=1,
            model="fixture",
            scores=[_score(c.cand_id) for c in (hi, mid, lo)],
        ).model_dump_json()
    )
    (jdir / "selection.json").write_text(
        SelectionArtifact(schema_version=1, decisions=[
            _decide(hi.cand_id, 8.1, selected=True),
            _decide(mid.cand_id, 6.4),
            _decide(lo.cand_id, 4.2, eligible=False, reasons=["HOOK 5 < 6"]),
        ]).model_dump_json()
    )
    app = create_app(cfg)
    yield {"cfg": cfg, "client": TestClient(app)}


def _registry_html(env):
    return env["client"].get(f"/jobs/{JOB}").text.split('id="candidates"', 1)[1]


def test_candidate_ids_are_short_single_line_badges(env):
    html = _registry_html(env)
    assert 'class="candbadge mono"' in html
    # short suffix shown, FULL id only in the hover title
    assert f'#c00117-{1358:04d}' in html or "#c00117-1358" in html
    assert f'title="{JOB}-c00117-1358"' in html
    # the raw full ids never render as cell text
    body = html.split("</table>", 1)[0]
    assert ">" + JOB not in body.replace('title="' + JOB, "")


def test_timecodes_are_mmss_with_duration(env):
    html = _registry_html(env)
    # 1326.0s → 22:06, 1358.0s → 22:38, 32s duration
    assert "22:06 – 22:38" in html
    assert "32.0s" in html  # duration (round() keeps the .0 — fine)
    # raw seconds survive only in the hover title (operator surface)
    near_ts = html.split("22:06", 1)[1][:400]
    assert "1326" in html.split("22:06", 1)[0] + near_ts


def test_score_pills_follow_the_thresholds(env):
    html = _registry_html(env)
    assert 'class="score score-hi tnum"' in html      # 8.1 ≥ 7.2
    assert 'class="score score-mid tnum"' in html     # 6.4 in 5.5–7.1
    assert 'class="score score-lo tnum"' in html      # 4.2 < 5.5
    # suppression tags stay crisp
    assert "HOOK 5 &lt; 6" in html or "HOOK 5 < 6" in html


def test_filter_bar_renders_with_counts(env):
    html = _registry_html(env)
    assert 'class="regfilter"' in html
    assert 'data-f="all"' in html and 'data-f="selected"' in html
    assert 'data-f="near"' in html
    # All count = 3, Selected count = 1
    all_chip = html.split('data-f="all"', 1)[1].split("</button>", 1)[0]
    sel_chip = html.split('data-f="selected"', 1)[1].split("</button>", 1)[0]
    assert ">3<" in all_chip
    assert ">1<" in sel_chip


def test_rows_carry_filter_data_attributes(env):
    html = _registry_html(env)
    assert 'data-selected="1"' in html      # the selected row
    assert 'data-score="8.1"' in html
    assert 'data-score="6.4"' in html
    assert 'data-score="4.2"' in html


def test_force_select_contract_unchanged(env):
    html = _registry_html(env)
    assert f'hx-post="/jobs/{JOB}/force-select/{JOB}-c00117-1358"' in html
    assert 'name="reason"' in html


def test_no_js_shows_every_row():
    # the no-JS guarantee is structural: rows are never `hidden`/display-
    # none in markup — filtering lives in registry.js via .reg-hide
    src = open("src/clipper/web/static/registry.js").read()
    assert "reg-hide" in src
    css = open("src/clipper/web/static/app.css").read()
    assert "html:not(.js) .regfilter { display: none; }" in css
