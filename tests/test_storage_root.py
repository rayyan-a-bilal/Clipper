"""Storage-root health gate (2026-12-08 — HDD storage migration).

The clipper data root moved to the rai-storage HDD (`/mnt/rai-storage/...`).
The failure mode this gate exists for: the HDD is unmounted while
`/mnt/rai-storage` still exists as an empty directory on the root SSD —
writes then silently fill the SSD instead of failing. `Config.load_config`
must answer a typed `StorageError` naming the problem, never a silent
swallow.

Pure core: `storage_root_problem(root, mount_lines)` is I/O-free and takes
the mount table as text (tests inject a fake `/proc/mounts`).
"""

import os

import pytest

from clipper.config import StorageError, Config, storage_root_problem

MOUNTS = [
    "/dev/sda1 /mnt/rai-storage ext4 rw,relatime 0 0\n",
    "/dev/nvme0n1p2 / ext4 rw,relatime 0 0\n",
]


def test_mounted_storage_root_is_ok():
    """The HDD-mounted root passes the gate."""
    assert storage_root_problem("/mnt/rai-storage/clips", MOUNTS) is None


def test_unmounted_mnt_root_fails_with_concrete_message():
    """Unmounted HDD → typed problem naming the missing mountpoint."""
    problem = storage_root_problem("/mnt/rai-storage/clips", MOUNTS[1:])
    assert problem is not None
    assert "/mnt/rai-storage" in problem
    assert "mount" in problem.lower()


def test_non_mnt_root_is_never_gated():
    """Local roots (./data, /tmp, home) keep the old behaviour — no gate."""
    assert storage_root_problem("/home/rbilal/clipper/data", MOUNTS) is None
    assert storage_root_problem("./data", MOUNTS) is None


def test_load_config_raises_on_unmounted_storage_root(monkeypatch, tmp_path):
    """load_config answers StorageError, not a silent swallow (no real
    mount needed — /mnt/clipper-test-unmounted is not in the real mount
    table, exactly the unmounted-HDD condition)."""
    monkeypatch.setenv("CLIPPER_DATA_DIR", "/mnt/clipper-test-unmounted")
    with pytest.raises(StorageError, match="mount"):
        Config.load_config()


def test_load_config_raises_on_unwritable_storage_root(monkeypatch, tmp_path):
    """A root that cannot be created answers StorageError naming the path
    (replaces the old `except Exception: pass` swallow)."""
    blocked = tmp_path / "blocked"
    blocked.mkdir()
    blocked.chmod(0o555)
    monkeypatch.setenv("CLIPPER_DATA_DIR", str(blocked / "nope"))
    try:
        with pytest.raises(StorageError, match=str(blocked)):
            Config.load_config()
    finally:
        blocked.chmod(0o755)


def test_load_config_still_creates_layout_for_normal_root(monkeypatch, tmp_path):
    """Regression: the normal (non-/mnt) root keeps creating the layout."""
    monkeypatch.setenv("CLIPPER_DATA_DIR", str(tmp_path / "data"))
    cfg = Config.load_config()
    for sub in ("jobs", "clips", "stages", "run", "logs"):
        assert (cfg.resolved_data_dir / sub).is_dir()