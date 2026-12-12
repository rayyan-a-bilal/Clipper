"""UI-retirement T1b (card docs/spec/cards/ui-retirement-2026-12-12.md,
lane T1b) — the classic POST/HTMX contracts are DELETED; the /api/ui JSON
mirrors are the ONLY mutation surface.

Pins (red-first — written before the deletion):
1. every classic mutation POST answers the ROUTER's JSON 404
   (``{"detail": "Not Found"}``, no flash fragment, no HX-Retarget) —
   a fragment/422/409 here means a classic route survived;
2. ``GET /fonts/{file}`` (T0 §D orphan) is gone;
3. the intake JSON mirrors still answer through their shared halves
   (the classic wrappers die, the services stay);
4. the error dispatcher is JSON-ONLY — an exception raised under ANY
   path answers ``{"error": …}``, never a flash fragment;
5. ``install_error_pages`` no longer special-cases HX-Request (htmx is
   retired; browsers keep the designed page, API clients keep JSON);
6. the hardening id-gate prefixes are swept to the live /api/ui
   families (T0 §D dead-prefix cleanup);
7. the shared service halves + message constants SURVIVE (one copy —
   the mirrors consume them);
8. the classic-only templates (batch_diff, usertable) are gone from
   disk — their JSON twins are the only surface.
"""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from clipper.config import Config, PathsConfig
from clipper.web import hardening
from clipper.web.app import create_app
from clipper.worker import WorkerError

JOB = "job-t1b-pin"
CLIP = f"{JOB}-clip01"

#: Every classic mutation route T1b deletes (T0 §B) + the /fonts orphan
#: (§D). Each must answer the router's plain JSON 404 afterwards —
#: BEFORE the deletion these answer fragments/422/409 (the pin is red).
CLASSIC_POST_ROUTES = [
    # mutations.py (M9g) — clip lane
    f"/clips/{CLIP}/approve",
    f"/clips/{CLIP}/reject",
    f"/clips/{CLIP}/trim",
    f"/clips/{CLIP}/caption",
    f"/clips/{CLIP}/layout",
    f"/clips/{CLIP}/metadata/regen",
    f"/clips/{CLIP}/rerender",
    f"/clips/{CLIP}/delete",
    f"/clips/{CLIP}/preview",
    # posts.py (M10d)
    f"/clips/{CLIP}/post",
    f"/posts/post-x/retry",
    f"/posts/post-x/cancel",
    # mutations.py — job lane
    f"/jobs/{JOB}/delete",
    f"/jobs/{JOB}/format",
    f"/jobs/{JOB}/force-select/cand-x",
    f"/jobs/{JOB}/batch-apply",
    f"/jobs/{JOB}/batch-apply/confirm",
    f"/jobs/{JOB}/undo",
    # runs.py (M12 + controls)
    f"/jobs/{JOB}/run",
    f"/jobs/{JOB}/rerun",
    f"/jobs/{JOB}/stop",
    f"/jobs/{JOB}/gate-override",
    f"/jobs/{JOB}/asr-override",
    f"/jobs/{JOB}/reselect",
    # intake (M11 + S3U)
    "/jobs/new",
    "/jobs/upload",
    # users admin (W4)
    "/users/add",
    "/users/someone/role",
    "/users/someone/remove",
    # queue (Q6)
    "/tasks/task-x/cancel",
    # gpu (W3 classic wrapper — the /api/ui mirror stays)
    "/api/gpu/power",
]


@pytest.fixture
def app(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    cfg = Config(paths=PathsConfig(data_dir=str(data)))
    return create_app(cfg, assets_dir=tmp_path / "no-assets")


@pytest.fixture
def client(app):
    return TestClient(app)


# ------------------------------------------------------------ 1. routes gone


@pytest.mark.parametrize("path", CLASSIC_POST_ROUTES)
def test_classic_post_route_is_deleted(client, path):
    r = client.post(path, data={})
    assert r.status_code == 404, f"{path} still answers {r.status_code}"
    # The ROUTER's miss — not a service error, not a flash fragment.
    assert r.headers.get("content-type", "").startswith("application/json")
    assert r.json() == {"detail": "Not Found"}
    assert r.headers.get("HX-Retarget") is None


def test_classic_font_route_is_deleted(client):
    r = client.get("/fonts/somefont.ttf")
    assert r.status_code == 404
    assert r.json() == {"detail": "Not Found"}


# ------------------------------------------------------- 2. mirrors survive


def test_intake_mirrors_still_answer_json(client):
    # Bad URL → the mirror's 422 with the shared-half's verbatim text.
    r = client.post("/api/ui/jobs/new", json={"url": ""})
    assert r.status_code == 422
    assert "error" in r.json()
    # Upload mirror without a file → 422 JSON (validation text from the
    # shared submit_upload half).
    r = client.post("/api/ui/jobs/upload", data={})
    assert r.status_code == 422
    assert "error" in r.json()


def test_run_stop_cancel_mirrors_still_answer(client):
    # Unknown job → the mirror's 404 JSON (shared submit_run half).
    r = client.post(f"/api/ui/jobs/{JOB}/run", json={})
    assert r.status_code == 404
    assert "error" in r.json()
    # Unknown task → the mirror's 404 JSON (shared cancel_queued half).
    r = client.post("/api/ui/tasks/nope/cancel", json={})
    assert r.status_code == 404
    assert "error" in r.json()


# ------------------------------------------- 3. dispatcher is JSON-only


def test_error_dispatcher_answers_json_under_any_path(app):
    """T1b rewires the mutation exception handlers to JSON-ONLY: the
    classic flash-fragment branch is gone, so the SAME exception raised
    under a non-/api path also answers {"error": …}."""

    @app.post("/probe-t1b/raise", include_in_schema=False)
    async def _raise():  # pragma: no cover - exercised via the handler
        raise WorkerError("probe lock held")

    client = TestClient(app, raise_server_exceptions=False)
    r = client.post("/probe-t1b/raise")
    assert r.status_code == 409
    assert r.headers.get("content-type", "").startswith("application/json")
    assert r.json() == {"error": "probe lock held"}
    assert r.headers.get("HX-Retarget") is None


# ------------------------------------------- 4. htmx error branch removed


def test_hx_request_no_longer_gets_a_flash_fragment(app):
    """install_error_pages drops the HX-Request special case (htmx is
    retired with the classic UI): an HTML-accepting client keeps the
    designed page; no HX-Retarget anywhere."""
    client = TestClient(app)
    r = client.get(
        "/definitely-not-a-route",
        headers={"HX-Request": "true", "Accept": "text/html"},
    )
    assert r.status_code == 404
    assert r.headers.get("HX-Retarget") is None
    assert "<h1>404</h1>" in r.text


# --------------------------------------------- 5. hardening gate swept


def test_gated_prefixes_swept_to_api_ui_families():
    assert set(hardening._GATED_PREFIXES) == {
        "/api/ui/jobs/",
        "/api/ui/clips/",
        "/api/ui/tasks/",
    }


def test_api_ui_id_gate_still_denies_oversize_ids(client):
    r = client.get(f"/api/ui/jobs/{'z' * 49}")
    assert r.status_code == 404
    assert r.headers.get("X-Clipper-Gate") == "denied"


# ------------------------------------------- 6. shared halves survive


def test_shared_service_halves_survive():
    from clipper.web import gpu as gpu_lane
    from clipper.web import mutations, posts, queue, runs, sources, uploads, users

    # mutations.py keeps the apply_* halves + coercion helpers.
    for name in (
        "apply_caption",
        "apply_layout",
        "apply_job_format",
        "apply_force_select",
        "_caption_from_data",
        "_layout_from_data",
        "_current_clip_layer",
        "_picker_state",
    ):
        assert hasattr(mutations, name), f"mutations.{name} died"
    assert not hasattr(mutations, "register"), "mutations must not wire routes"

    assert hasattr(posts, "enqueue_post")
    assert hasattr(posts, "post_error_status")
    assert not hasattr(posts, "register")

    # runs.py keeps the T1mirror shared halves + texts + /api/shutdown.
    assert hasattr(runs, "submit_run")
    assert hasattr(runs, "stop_run")
    assert hasattr(runs, "RUN_QUEUED_MSG")
    assert hasattr(runs, "RERUN_QUEUED_MSG")
    assert hasattr(runs, "STOP_REQUESTED_MSG")
    assert hasattr(runs, "STOP_IDLE_MSG")
    assert hasattr(runs, "register")  # /api/shutdown only

    assert hasattr(queue, "cancel_queued")
    assert not hasattr(queue, "register")

    assert hasattr(sources, "submit_url_job")
    assert not hasattr(sources, "register")
    assert hasattr(uploads, "submit_upload")
    assert not hasattr(uploads, "register")

    assert hasattr(users, "_guard")
    assert not hasattr(users, "register")

    assert hasattr(gpu_lane, "apply_power_limit")


# ------------------------------------------- 7. classic templates gone


def test_classic_only_templates_are_gone():
    from pathlib import Path

    from clipper.web.app import PACKAGE_DIR

    for rel in ("partials/batch_diff.html", "partials/usertable.html"):
        assert not (PACKAGE_DIR / "templates" / rel).exists(), rel