# ruff: noqa: F811 — `client`/`env` are pytest FIXTURES imported from the
# M9f web test module (the project's shared fixture tree); ruff's F811
# flags every test function that takes them as a "redefinition", which is
# the standard pytest fixture-import pattern, not a real redefinition.
"""Redesign R1 (docs/spec/cards/redesign-2026-12-09.md) — tab partials +
lazy-segment compute fixes. CPU-only, fixture tree reused from the M9f web
tests.

Covers:
- GET /partials/jobtabs/<job>/<tab> returns 200 for each of the four tabs
  with the pinned content of the SHARED partials (clips / pipeline /
  registry / settings)
- unknown tab → 404; unknown job → 404; POST → 405 (GET-only lane)
- the id-format hardening gate covers the new route family
- B1 regression: the jobs LIST never reads render_history.json (the list
  rail skips history) — pinned by recording every `_read_model` path
- B2 regression: the job page computes `_stage_rows` exactly ONCE (it used
  to run twice per request via `_head_sig`)
- page-unchanged: the extraction of the settings/registry/pipeline blocks
  into shared partials keeps every section rendering on the full job page
  (the pinned strings survive)
"""

import pytest
from test_m9f_web import CLIP01, JOB_A, JOB_B, client, env  # noqa: F401

from clipper.web import routes


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)


# ---------------------------------------------------------------------------
# 1 — the four tab partials serve their shared markup
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "tab,pinned",
    [
        ("clips", CLIP01),
        ("pipeline", "stages done"),
        ("registry", "Candidate registry"),
        ("settings", "Quality-gate thresholds"),
    ],
)
def test_tab_partial_200_with_pinned_content(client, tab, pinned):
    r = client.get(f"/partials/jobtabs/{JOB_A}/{tab}")
    assert r.status_code == 200
    assert pinned in r.text


def test_tab_partials_carry_their_slice_markers(client):
    # clips tab: the grid contract hooks mutations.js/livepoll need
    r = client.get(f"/partials/jobtabs/{JOB_A}/clips")
    assert 'id="clips"' in r.text
    assert "data-sig=" in r.text
    # pipeline tab: the stepper section
    r = client.get(f"/partials/jobtabs/{JOB_A}/pipeline")
    assert 'id="stages"' in r.text
    # settings tab: both override panels — studio overhaul V4 (2026-12-10)
    # moved batch-apply OUT of Settings (it rides beside the clips grid),
    # so Settings is pure per-job config now.
    r = client.get(f"/partials/jobtabs/{JOB_A}/settings")
    assert 'id="batch-fields"' not in r.text
    assert "Transcription knobs" in r.text
    # registry tab: the audit table + force-select form
    r = client.get(f"/partials/jobtabs/{JOB_A}/registry")
    assert "force-select" in r.text


def test_zero_clip_job_clips_tab_renders_empty_state(client):
    # JOB_B has an empty clip_plans artifact — the honest zero state.
    r = client.get(f"/partials/jobtabs/{JOB_B}/clips")
    assert r.status_code == 200
    assert "No clips selected yet" in r.text


# ---------------------------------------------------------------------------
# 2 — route contract: unknown tab/job 404, mutation method 405, gate covers
# ---------------------------------------------------------------------------


def test_unknown_tab_404(client):
    r = client.get(f"/partials/jobtabs/{JOB_A}/nope")
    assert r.status_code == 404


def test_unknown_job_404(client):
    r = client.get("/partials/jobtabs/does-not-exist/clips")
    assert r.status_code == 404


def test_tab_partial_is_get_only(client):
    r = client.post(f"/partials/jobtabs/{JOB_A}/clips")
    assert r.status_code == 405


def test_hardening_gate_covers_jobtabs(client):
    # The id segment must satisfy the H1 character-set contract; a rejected
    # id gets the DB-miss 404 shape PLUS the gate header.
    r = client.get("/partials/jobtabs/bad$id/clips")
    assert r.status_code == 404
    assert r.headers.get("X-Clipper-Gate") == "denied"


# ---------------------------------------------------------------------------
# 3 — B1 regression: the jobs list never reads render history
# ---------------------------------------------------------------------------


def test_jobs_list_skips_render_history_reads(client, monkeypatch):
    read_paths: list[str] = []
    real_read = routes._read_model

    def spy(path, model):
        read_paths.append(path.name)
        return real_read(path, model)

    monkeypatch.setattr(routes, "_read_model", spy)
    r = client.get("/")
    assert r.status_code == 200
    # The list rail needs plans + render.json (rendered flag + thumbs)...
    assert "clip_plans.json" in read_paths
    assert "render.json" in read_paths
    # ...but NEVER the version history (the list shows no version data).
    assert "render_history.json" not in read_paths


# ---------------------------------------------------------------------------
# 4 — B2 regression: stage rows computed once per job-page request
# ---------------------------------------------------------------------------


def test_job_page_computes_stage_rows_once(client, monkeypatch):
    calls = {"n": 0}
    real_rows = routes._stage_rows

    def counting(app, job_id):
        calls["n"] += 1
        return real_rows(app, job_id)

    monkeypatch.setattr(routes, "_stage_rows", counting)
    r = client.get(f"/jobs/{JOB_A}")
    assert r.status_code == 200
    assert calls["n"] == 1


# ---------------------------------------------------------------------------
# 5 — page-unchanged: shared partials keep every section on the full page
# ---------------------------------------------------------------------------


def test_job_page_still_renders_all_sections(client):
    r = client.get(f"/jobs/{JOB_A}")
    assert r.status_code == 200
    # settings blocks (now via partials/jobsettings.html)
    assert "Quality-gate thresholds" in r.text
    assert "Transcription knobs" in r.text
    assert 'id="batch-fields"' in r.text
    # registry block (now via partials/jobregistry.html)
    assert "Candidate registry" in r.text
    # pipeline stepper (now via partials/jobdetail_pipeline.html, included
    # by the polled head region)
    assert 'id="stages"' in r.text
