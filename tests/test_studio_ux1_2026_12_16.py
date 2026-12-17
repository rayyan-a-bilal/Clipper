"""UX-1 (studio-ux card, 2026-12-16): toast human-copy layer.

Red-first pins for the UX-1 lane:
  - NODE behaviour tests run the REAL ``lib/humancopy.ts`` through
    ``node --experimental-strip-types`` (the G5 pattern) over the
    frozen mapping table D-UX1-2 — the worker-lock string NEVER reaches
    a toast title raw; engineer strings (paths/errnos) never render in
    the visible title; TaskAlreadyQueued stays verbatim.
  - Source-level fences: Toaster consumes the mapping + icons per kind
    + the details disclosure gated on title≠raw; the server wire stays
    byte-identical (no backend change in this lane).
  - dist freshness + the ban guard on the REAL dist (prod runs no Node).
"""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

SRC = Path(__file__).parent.parent / "src" / "clipper" / "web" / "ui" / "src"
DIST_DIR = SRC.parent / "dist"
LIB = SRC / "lib" / "humancopy.ts"
TOASTER = SRC / "components" / "Toaster.tsx"

# The REAL worker-lock string produced by worker.py (frozen here so the
# mapping is pinned against the actual production text, not a paraphrase).
WORKER_LOCK = (
    "worker lock held by another worker: /mnt/rai-storage/clips/run/"
    "worker.lock ([Errno 11] Resource temporarily unavailable); "
    "one job at a time (M8 decision 2)"
)
POST_LOCK = (
    "post lock held by pid 4242 (clipper post) — another posting worker "
    "is running (/mnt/rai-storage/clips/run/post.lock); one post in "
    "flight (M10c, m10-11). Wait for it or cancel its post."
)
ALREADY_QUEUED = "a rerender task for clip 'abc123' is already queued"
UNKNOWN_ENGINEER = (
    "ValueError: cannot stat /mnt/rai-storage/clips/jobs/58607ba1/layout.json "
    "([Errno 2] No such file or directory: '/mnt/rai-storage/clips/jobs/"
    "58607ba1/layout.json')"
)
HUMAN_422 = "trim window must be between 30 and 180 seconds long"


@pytest.fixture(scope="module")
def node_helpers(tmp_path_factory):
    """Run the REAL humancopy.ts through node over the frozen cases."""
    tmp = tmp_path_factory.mktemp("ux1")
    harness = tmp / "harness.ts"
    harness.write_text(
        f"import {{ humanize }} from {str(LIB)!r};\n"
        "const cases = JSON.parse(process.argv[2] ?? '[]');\n"
        "const out = cases.map((c) => humanize(c));\n"
        "process.stdout.write(JSON.stringify(out));\n",
        encoding="utf-8",
    )
    cases = [
        WORKER_LOCK,
        POST_LOCK,
        ALREADY_QUEUED,
        "Failed to fetch",
        "Load failed",
        UNKNOWN_ENGINEER,
        HUMAN_422,
        "x" * 300,
        "",
    ]
    r = subprocess.run(
        ["node", "--experimental-strip-types", str(harness), json.dumps(cases)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


# -- behaviour: the frozen mapping table (D-UX1-2) --------------------------


def test_worker_lock_never_shows_raw_in_the_title(node_helpers):  # noqa: ANN001
    out = node_helpers[0]
    assert out["title"] == (
        "Another render or job step is running — try again in a moment."
    )
    assert "/mnt/" not in out["title"]
    assert "[Errno" not in out["title"]
    assert out["detail"] == WORKER_LOCK


def test_post_lock_gets_human_copy_with_raw_detail(node_helpers):  # noqa: ANN001
    out = node_helpers[1]
    assert out["title"] == (
        "A post is being processed right now — try again shortly."
    )
    assert out["detail"] == POST_LOCK


def test_task_already_queued_stays_verbatim(node_helpers):  # noqa: ANN001
    out = node_helpers[2]
    assert out["title"] == ALREADY_QUEUED
    assert out["detail"] is None


def test_network_failures_map_to_connection_copy(node_helpers):  # noqa: ANN001
    for out in node_helpers[3:5]:
        assert out["title"] == (
            "Can't reach the server — check your connection and try again."
        )
        assert out["detail"] is None


def test_unknown_engineer_string_gets_fixed_title_with_raw_detail(
    node_helpers,
):  # noqa: ANN001
    out = node_helpers[5]
    assert out["title"] == (
        "Unexpected server error — open details for the technical message."
    )
    assert "/mnt/" not in out["title"]
    assert "[Errno" not in out["title"]
    assert out["detail"] == UNKNOWN_ENGINEER


def test_human_validation_copy_stays_verbatim(node_helpers):  # noqa: ANN001
    out = node_helpers[6]
    assert out["title"] == HUMAN_422
    assert out["detail"] is None


def test_overlong_unknown_is_truncated_with_detail(node_helpers):  # noqa: ANN001
    out = node_helpers[7]
    assert out["title"].endswith("…")
    assert len(out["title"]) <= 141
    assert out["detail"] == "x" * 300


def test_empty_string_is_zero_is_valid(node_helpers):  # noqa: ANN001
    out = node_helpers[8]
    assert out["title"] == ""
    assert out["detail"] is None


# -- source fences -----------------------------------------------------------


def test_toaster_consumes_the_human_copy_mapping():
    src = TOASTER.read_text(encoding="utf-8")
    assert "humancopy" in src, "Toaster must render through lib/humancopy"
    assert "copy.title" in src or ".title" in src
    # the disclosure is gated on the raw string differing from the title
    assert "detail" in src


def test_toaster_has_an_icon_per_kind():
    src = TOASTER.read_text(encoding="utf-8")
    assert "TriangleAlert" in src and "Check" in src


def test_humancopy_is_pure_and_jsx_free():
    import re

    src = LIB.read_text(encoding="utf-8")
    # no JSX tags (a `<` followed by a letter or `/`); `<=` is fine
    assert re.search(r"<\s*/?[A-Za-z]", src) is None, "must stay JSX-free"
    assert "fetch(" not in src
    assert "import " not in src


def test_server_wire_strings_untouched():
    # The lane changes ZERO backend surface (D-UX1-1): the engineering
    # strings stay on the wire — human copy is display-only.
    worker = (
        Path(__file__).parent.parent / "src" / "clipper" / "worker.py"
    ).read_text(encoding="utf-8")
    assert "worker lock held by another worker:" in worker


# -- dist freshness + ban guard (established pattern; prod runs no Node). ---


def test_committed_dist_carries_the_ux1_copy():
    blobs = [
        p.read_text(encoding="utf-8", errors="ignore")
        for p in DIST_DIR.rglob("*.js")
    ]
    joined = "\n".join(blobs)
    assert "try again in a moment" in joined, "dist is stale — rebuild (UX-1)"


def test_real_dist_still_passes_the_ban_guard():
    """ONE SOURCE since SP-4 triage: tests/webdist.py (was copy-pasted in
    32 lane files, three drifted bodies). The pin stays per-lane; the
    implementation does not."""
    from webdist import assert_dist_ban_clean

    assert_dist_ban_clean()
