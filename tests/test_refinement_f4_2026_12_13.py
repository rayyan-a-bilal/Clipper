"""Product-refinement F4 (2026-12-13) — GPU page: glass + VISIBLE process
identity.

Card: docs/spec/cards/product-refinement-2026-12-13.md §F4 + lane decisions
D-F4-1…4 (recorded before code). Two halves:

1. The process identity label is a PURE BACKEND function
   (``hostmon.process_label``) surfaced as an ADDITIVE ``label`` field on
   the /api/gpu process rows — the card's demanded pins (NUL-joined
   cmdline, empty cmdline, dead pid, truncation) are real behaviour tests
   here, not source fences.
2. GpuPage moves onto the S0 glass primitives (D-F4-1) while rendering the
   label INLINE (D-F4-3) — behaviour-identical fence per D-F4-4 (source
   pins, the established F-lane pattern) + dist freshness + ban guard.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from clipper import hostmon
from clipper.adapters.gpu import FixtureGpuAdapter
from clipper.config import Config, PathsConfig
from clipper.web import create_app

UI_SRC = Path(__file__).parent.parent / "src" / "clipper" / "web" / "ui" / "src"
DIST_DIR = Path(__file__).parent.parent / "src" / "clipper" / "web" / "ui" / "dist"
GPU_PAGE = (UI_SRC / "pages" / "GpuPage.tsx").read_text(encoding="utf-8")

GPU_CSV = (
    "0, GPU-aaa, RTX 2080 SUPER, 18, 9, 6904, 8192, 57.55, 250.00, "
    "125.00, 250.00, 44, 34"
)
APPS_CSV = "GPU-aaa, 4242, /usr/bin/strata, 6852"


# ---------------------------------------------------------------------------
# D-F4-2 — the pure label function (the card's named pins).
# ---------------------------------------------------------------------------

def test_label_from_nul_joined_cmdline():
    """/proc's raw NUL-separated contract → first meaningful token."""
    assert hostmon.process_label("/usr/bin/strata\x00--serve\x00", "strata") == "strata"


def test_label_from_space_joined_cmdline():
    """describe_pid ships the space-joined form — same label."""
    assert hostmon.process_label("/usr/bin/strata --serve", "strata") == "strata"


def test_label_skips_flags_takes_first_meaningful_token():
    label = hostmon.process_label("clipper --port 8000 run --next", "clipper")
    assert label == "clipper"


def test_label_interpreter_joins_the_script():
    """`python3 worker.py`-style rows name BOTH tokens (the card's example)."""
    joined = hostmon.process_label("python3 worker.py --clip c1", "python3")
    assert joined == "python3 worker.py"
    assert (
        hostmon.process_label("/usr/bin/python3 /opt/app/render_job.py", "python3")
        == "python3 render_job.py"
    )
    # versioned interpreter names (python3.11 — what this venv runs) count
    assert (
        hostmon.process_label("/usr/bin/python3.11 /srv/x/worker.py", "python3.11")
        == "python3.11 worker.py"
    )


def test_label_empty_cmdline_falls_back_to_driver_name():
    assert hostmon.process_label("", "ffmpeg") == "ffmpeg"


def test_label_dead_pid_falls_back_to_driver_name():
    """A vanished pid enriches as None (describe_pid contract) — the label
    is the driver name, never an empty string and never a crash."""
    assert hostmon.process_label(None, "nvidia-cuda-ms") == "nvidia-cuda-ms"
    # all-flag cmdline carries no identity either — same honest fallback
    assert hostmon.process_label("--serve --verbose", "strata") == "strata"


def test_label_truncates_long_labels():
    long_path = (
        "/usr/bin/python3 /opt/very/deep/site-packages/"
        "some_tool_with_a_terrible_name.py --x"
    )
    label = hostmon.process_label(long_path, "python3")
    assert label.startswith("python3 ")
    assert len(label) <= 40
    assert label.endswith("…")
    assert hostmon.process_label("x" * 100, "nvidia") == "x" * 39 + "…"
    assert len(hostmon.process_label("a" * 50, "n", max_len=10)) <= 10


# ---------------------------------------------------------------------------
# D-F4-2 — the additive `label` field on the /api/gpu process rows.
# ---------------------------------------------------------------------------

@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_WEB_AUTH", raising=False)
    data = tmp_path / "data"
    data.mkdir()
    cfg = Config(paths=PathsConfig(data_dir=str(data)))
    app = create_app(cfg)
    app.state.gpu_adapter = FixtureGpuAdapter(gpu_csv=GPU_CSV, apps_csv=APPS_CSV)
    with TestClient(app) as c:
        yield c


def test_process_rows_carry_the_label_field(client):
    """Additive envelope field: every process row gains `label` (a stale
    server without it renders `p.name` client-side — the TS type keeps it
    optional; here the field must always be present)."""
    r = client.get("/api/gpu")
    procs = r.json()["gpus"][0]["processes"]
    assert procs and "label" in procs[0]


def test_label_derives_from_cmdline_and_falls_back_on_dead_pid(client, monkeypatch):
    calls = {"n": 0}

    def fake_describe(pid: int, proc_root: str = "/proc"):
        calls["n"] += 1
        if pid == 4242:
            return {
                "user": "rbilal",
                "cmdline": (
                    "/opt/venv/bin/python3 "
                    "/srv/clipper/scripts/render_job.py --clip c1"
                ),
            }
        return None  # dead pid → honest null enrichment

    monkeypatch.setattr(hostmon, "describe_pid", fake_describe)
    r = client.get("/api/gpu")
    r.raise_for_status()
    procs = r.json()["gpus"][0]["processes"]
    assert any(p["pid"] == 4242 for p in procs)
    live = next(p for p in procs if p["pid"] == 4242)
    assert live["label"] == "python3 render_job.py"


# ---------------------------------------------------------------------------
# D-F4-1 / D-F4-3 — frontend source fences (the established F-lane pattern).
# ---------------------------------------------------------------------------

def test_gpu_page_surfaces_are_glass():
    assert "GlassCard" in GPU_PAGE, "GPU cards/panels must use GlassCard (D-F4-1)"
    for old_container in (
        "rounded border border-line bg-card p-3",
        "rounded border border-line bg-card p-4",
        "rounded border border-line bg-card p-6",
    ):
        assert old_container not in GPU_PAGE, (
            f"pre-glass container {old_container!r} — D-F4-1 replaces it"
        )
    assert 'data-role="gpu-page"' in GPU_PAGE


def test_gpu_page_buttons_and_form_are_glass_material():
    # SP-11 AMENDMENT (D-SP11-1): the BUTTON side of D-F4-1 now rides the
    # GlassButton primitive (it owns .glass-ctl); the page keeps the glass
    # material on its form controls.
    assert "GlassButton" in GPU_PAGE, "buttons ride GlassButton (D-F4-1/D-SP11-1)"
    assert "bg-glass-2" in GPU_PAGE and "glass-surface-strong" in GPU_PAGE
    assert "border-glass-edge" in GPU_PAGE
    assert "PillInput" in GPU_PAGE, "the watts input is PillInput (D-F4-1)"
    # the raw pre-glass input pattern is gone
    assert "bg-paper px-2 py-1.5" not in GPU_PAGE
    assert "text-2xl font-medium tracking-tight" in GPU_PAGE, (
        "h1 follows the new-page convention (D-F3-4 carried)"
    )


def test_process_label_rendered_inline_not_hover_only():
    """D-F4-3: the label is INLINE (pid/user/label/MiB); the full cmdline
    stays the tooltip; the CDP hook exists."""
    assert "p.label ?? p.name" in GPU_PAGE, "inline label with name fallback (D-F4-3)"
    assert 'data-role="gpu-process-label"' in GPU_PAGE
    assert "title={p.cmdline" in GPU_PAGE, "full cmdline remains the tooltip"


def test_process_row_has_a_phone_collapse_rule():
    """CDP caught the 390px overflow: pid + user + MiB fixed columns
    exceed the card at phone width — the user column yields below sm
    (the S2d collapse law); pid / label / MiB stay inline."""
    assert 'hidden w-20 shrink-0 truncate text-ink-soft sm:block' in GPU_PAGE


# ---------------------------------------------------------------------------
# D-F4-4 — behaviour-identical fence (the restyle moves no logic).
# ---------------------------------------------------------------------------

def test_gpu_page_behaviour_untouched():
    for frag in (
        "const POLL_MS = 2500",  # classic parity poll
        '"/api/gpu"',
        '"/api/ui/me"',
        '"/api/ui/gpu/power"',
        "occ.jobs.length > 0",  # quiet-when-idle gate (M12-5)
        "admin && gpus.length > 0",  # admin power gate (server re-checks)
        'data-role="occupancy"',
        'data-role="occupancy-gpu0"',
    ):
        assert frag in GPU_PAGE, f"behaviour fence: {frag}"


# ---------------------------------------------------------------------------
# dist freshness + ban guard (established pattern; prod runs no Node).
# ---------------------------------------------------------------------------

def test_committed_dist_carries_the_f4_hooks():
    blobs = [
        p.read_text(encoding="utf-8", errors="ignore") for p in DIST_DIR.rglob("*.js")
    ]
    joined = "\n".join(blobs)
    assert "gpu-page" in joined, "dist is stale — rebuild (F4 hook)"
    assert "gpu-process-label" in joined, "dist is stale — rebuild (F4 hook)"


def test_real_dist_still_passes_the_ban_guard():
    """ONE SOURCE since SP-4 triage: tests/webdist.py (was copy-pasted in
    32 lane files, three drifted bodies). The pin stays per-lane; the
    implementation does not."""
    from webdist import assert_dist_ban_clean

    assert_dist_ban_clean()
