"""R5 — motion pass (redesign card 2026-12-09, §3.5).

Pins the motion budget: every R5 animation communicates a state change,
runs ≤150 ms, uses no stagger, and dies under prefers-reduced-motion
(the global kill switch must stay). M4 ships as markup keys only — the
existing livepoll change-flash does the animation.
"""

# ruff: noqa: F811
from pathlib import Path

from test_m9f_web import client, env  # noqa: F401

CSS = Path("src/clipper/web/static/app.css").read_text()
R5 = CSS.split("R5 — motion pass", 1)[-1]


def test_r5_budget_every_animation_is_150ms_or_less():
    """The card's hard budget: no R5 animation exceeds 150 ms, no bounce."""
    import re

    durations = re.findall(r"animation:\s*\w+\s+(\d+)ms", R5)
    assert durations, "R5 section must declare animations"
    assert all(int(d) <= 150 for d in durations), durations
    # the split cuts mid-banner-comment: drop everything up to the first */
    rules = re.sub(r"^.*?\*/", "", R5, count=1, flags=re.S)
    rules = re.sub(r"/\*.*?\*/", "", rules, flags=re.S)
    for banned in ("cubic-bezier", "spring", "bounce", "alternate", "infinite"):
        assert banned not in rules.lower(), banned


def test_m1_tab_panel_enter():
    assert ".tabpanel.on { animation: tabenter 120ms ease-out; }" in R5
    assert (
        "@keyframes tabenter { from { opacity: 0; transform: translateY(2px); } }" in R5
    )


def test_m2_stage_pulse_extends_existing_flash():
    """M2 reuses livepoll's .state-flash trigger — no new polling logic."""
    assert ".step.state-flash .stepst { animation: steppulse 150ms ease-out; }" in R5
    assert "@keyframes steppulse { 50% { transform: scale(1.18); } }" in R5


def test_m3_inflight_underline_sweep():
    assert ".step.inflight { position: relative; overflow: hidden; }" in R5
    assert "animation: sweepin 150ms ease-out" in R5
    assert "@keyframes sweepin { from { transform: scaleX(0); } }" in R5


def test_m5_accent_tick_and_open_fade():
    """Tick keeps content pixel-stable: -12px margin vs +10px pad + 2px border."""
    assert (
        ".edsec.edsec-open { border-left: 2px solid var(--accent);"
        " margin-left: -12px; padding-left: 10px; }" in R5
    )
    assert ".edsec.edsec-open > .edbody { animation: edopen 120ms ease-out; }" in R5


def test_reduced_motion_kill_switch_intact():
    """Every new rule must fall under the GLOBAL kill switch (m14)."""
    kill = (
        "*, *::before, *::after"
        " { transition: none !important; animation: none !important; }"
    )
    assert kill in CSS


def test_no_stagger_anywhere():
    """Page-load staggers were rejected (card §2): no animation-delay at all."""
    assert "animation-delay" not in CSS


def test_m4_group_counts_carry_data_k(client, env):  # noqa: F811
    """M4 = keys, not keyframes: livepoll flashes changed data-k nodes."""
    import pathlib

    from clipper.db import Database

    # a queued job so the In flight group also renders
    db = Database(env["cfg"])
    jid = "eeeeeeee00000000000000000000000e"
    db.create_job(jid, "/tmp/e.mp4", "client-x", "science")
    with db.get_connection() as conn:
        conn.execute("UPDATE jobs SET state = 'queued' WHERE job_id = ?", (jid,))
    body = client.get("/partials/joblist").text
    # "other" is a catch-all (only renders for states outside the four);
    # every group that RENDERS carries its count key.
    for group in ("attention", "inflight", "done"):
        assert f'data-k="groupcount:{group}"' in body
    assert 'data-k="groupcount:other"' in (
        pathlib.Path(
            "src/clipper/web/templates/partials/joblist.html"
        ).read_text()
    )


def test_steps_still_keyed_for_m2(client):  # noqa: F811
    body = client.get("/partials/jobdetail/job-m9f-a").text
    assert 'data-k="step:' in body
