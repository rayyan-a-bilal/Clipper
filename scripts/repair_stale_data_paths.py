"""One-shot repair: absolute paths frozen inside artifacts before the
2026-12-08 move of the data root to /mnt/rai-storage/clips.

Root cause (found by D3 of the design repass): render.json / render_history
/ stages rows / job reports embed ABSOLUTE paths. rsync moved the files but
nothing rewrote the strings, so every `Path(final_path).is_file()` check
(e.g. the rail's `rendered` flag) went false after the move.

Usage:
    python scripts/repair_stale_data_paths.py            # dry run, prints counts
    python scripts/repair_stale_data_paths.py --apply    # rewrite in place

Idempotent: after --apply a second dry run reports 0. The pre-move backup
(~/clipper/data.pre-hdd-20261208.bak) is NEVER touched — rollback stays intact.
"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from pathlib import Path

OLD = "/home/rbilal/clipper/data/"
NEW = "/mnt/rai-storage/clips/"

# (table, column) pairs that can carry the old prefix — discovered by
# scanning every column of every table for the substring (2026-12-08).
DB_TARGETS = [
    ("jobs", "source_path"),
    ("stages", "artifact_path"),
    ("stages", "error"),
    ("job_reports", "report_json"),
]


def rewrite(text: str) -> tuple[str, int]:
    """Pure core: replace every occurrence of OLD with NEW, report count."""
    return text.replace(OLD, NEW), text.count(OLD)


def repair_json_files(root: Path, apply: bool) -> int:
    total = 0
    for path in sorted(root.glob("jobs/**/*.json")):
        text = path.read_text(encoding="utf-8")
        new_text, count = rewrite(text)
        if count:
            total += count
            print(f"  json  {path.relative_to(root)}: {count}")
            if apply:
                path.write_text(new_text, encoding="utf-8")
    return total


def repair_db(db_path: Path, apply: bool) -> int:
    total = 0
    conn = sqlite3.connect(db_path)
    try:
        for table, column in DB_TARGETS:
            rows = conn.execute(
                f"SELECT rowid FROM {table} WHERE CAST({column} AS TEXT) LIKE ?",
                ("%" + OLD + "%",),
            ).fetchall()
            if rows:
                total += len(rows)
                print(f"  db    {table}.{column}: {len(rows)} rows")
                if apply:
                    conn.execute(
                        f"UPDATE {table} SET {column} ="
                        f" replace(CAST({column} AS TEXT), ?, ?)",
                        (OLD, NEW),
                    )
        if apply:
            conn.commit()
    finally:
        conn.close()
    return total


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default="/mnt/rai-storage/clips", type=Path)
    ap.add_argument("--db", default=None, type=Path,
                    help="clipper.db path (default: <root>/clipper.db)")
    ap.add_argument("--apply", action="store_true", help="write; default is dry run")
    args = ap.parse_args(argv)

    db_path = args.db or args.root / "clipper.db"
    print(f"root={args.root} db={db_path} mode={'APPLY' if args.apply else 'DRY RUN'}")
    n_json = repair_json_files(args.root, args.apply)
    n_db = repair_db(db_path, args.apply)
    print(f"total replacements: {n_json} json + {n_db} db = {n_json + n_db}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
