"""2026-12-08 — the stale-absolute-path repair (D3 root cause).

The data root moved to /mnt/rai-storage/clips, but artifacts froze the OLD
absolute paths; `rendered` went false everywhere. These tests pin the pure
core and an end-to-end dry-run/apply against a tiny fixture tree.
"""

from __future__ import annotations

import importlib.util
import json
import sqlite3
from pathlib import Path

_REPO = Path(__file__).resolve().parents[1]
_SPEC = importlib.util.spec_from_file_location(
    "repair_stale_data_paths", _REPO / "scripts" / "repair_stale_data_paths.py"
)
assert _SPEC and _SPEC.loader
repair = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(repair)

OLD = repair.OLD
NEW = repair.NEW


def test_rewrite_is_pure_and_counts():
    text = f'{{"final_path": "{OLD}jobs/j/clips/c/final.mp4"}}'
    new_text, count = repair.rewrite(text)
    assert count == 1
    assert text.count(OLD) == 1  # input untouched
    assert new_text == f'{{"final_path": "{NEW}jobs/j/clips/c/final.mp4"}}'
    # idempotent
    again, n2 = repair.rewrite(new_text)
    assert again == new_text and n2 == 0


def test_repair_end_to_end_on_fixture(tmp_path):
    # json artifact with two occurrences
    job_dir = tmp_path / "jobs" / "j1" / "clips" / "c1"
    job_dir.mkdir(parents=True)
    (job_dir / "render.json").write_text(
        json.dumps({"final_path": OLD + "jobs/j1/clips/c1/final.mp4",
                    "thumbnail_path": OLD + "jobs/j1/clips/c1/thumbnail.jpg"}),
        encoding="utf-8",
    )
    (job_dir / "untouched.json").write_text('{"ok": true}', encoding="utf-8")
    # db with the same shape as production
    db = tmp_path / "clipper.db"
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE jobs (source_path TEXT)")
    conn.execute("CREATE TABLE stages (artifact_path TEXT, error TEXT)")
    conn.execute("CREATE TABLE job_reports (report_json TEXT)")
    conn.execute("INSERT INTO jobs VALUES (?)", (OLD + "sources/x.mp4",))
    conn.execute("INSERT INTO stages VALUES (?, ?)",
                 (OLD + "jobs/j1/scores.json", "boom at " + OLD + "jobs/j1"))
    conn.execute("INSERT INTO job_reports VALUES (?)",
                 (json.dumps({"error": OLD + "jobs/j1"}),))
    conn.commit()
    conn.close()

    # dry run changes nothing
    assert repair.main(["--root", str(tmp_path), "--db", str(db)]) == 0
    assert OLD in (job_dir / "render.json").read_text()

    # apply rewrites everything, once
    assert repair.main(["--root", str(tmp_path), "--db", str(db), "--apply"]) == 0
    data = json.loads((job_dir / "render.json").read_text())
    assert data["final_path"].startswith(NEW)
    assert data["thumbnail_path"].startswith(NEW)
    assert (job_dir / "untouched.json").read_text() == '{"ok": true}'

    conn = sqlite3.connect(db)
    (src,) = conn.execute("SELECT source_path FROM jobs").fetchone()
    (art, err) = conn.execute(
        "SELECT artifact_path, error FROM stages").fetchone()
    (rep,) = conn.execute("SELECT report_json FROM job_reports").fetchone()
    conn.close()
    assert src == NEW + "sources/x.mp4"
    assert art == NEW + "jobs/j1/scores.json"
    assert err == "boom at " + NEW + "jobs/j1"
    assert json.loads(rep)["error"] == NEW + "jobs/j1"

    # idempotent: a second apply finds nothing
    assert repair.main(["--root", str(tmp_path), "--db", str(db), "--apply"]) == 0
