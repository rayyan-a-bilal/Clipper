"""
Tests for configuration module.
"""

import os
import tempfile

from clipper.config import Config


def test_config_load():
    """Test that config loads without error."""
    config = Config.load_config()
    assert config is not None
    assert hasattr(config, 'paths')
    assert hasattr(config, 'data_dir')


def test_config_with_temp_data_dir():
    """Test config with temporary data directory."""
    with tempfile.TemporaryDirectory() as temp_dir:
        os.environ['CLIPPER_DATA_DIR'] = temp_dir
        config = Config.load_config()

        # Check that the override worked
        assert str(config.resolved_data_dir) == temp_dir

        # Clean up
        del os.environ['CLIPPER_DATA_DIR']


def test_database_migration():
    """Test database initialization."""
    from clipper.db import Database

    with tempfile.TemporaryDirectory() as temp_dir:
        os.environ['CLIPPER_DATA_DIR'] = temp_dir
        config = Config.load_config()

        # Create database instance
        db = Database(config)

        # Check schema version
        version = db.get_schema_version()
        assert isinstance(version, int)

        # Clean up
        del os.environ['CLIPPER_DATA_DIR']


def test_contract_roundtrip():
    """Test that data contracts can be serialized and deserialized."""
    from clipper.models import Sentence, Shot, Word

    # Test Word contract
    word = Word(
        start=1.0,
        end=2.5,
        text="Hello world",
        prob=0.95
    )

    # Test serialization
    word_json = word.model_dump()
    assert isinstance(word_json, dict)

    # Test deserialization
    restored_word = Word(**word_json)
    assert restored_word.start == 1.0
    assert restored_word.text == "Hello world"

    # Test Sentence contract
    sentence = Sentence(
        start=1.0,
        end=4.5,
        text="Hello world this is a test",
        word_idx=(0, 3)
    )

    sent_json = sentence.model_dump()
    restored_sentence = Sentence(**sent_json)
    assert restored_sentence.text == "Hello world this is a test"

    # Test Shot contract
    shot = Shot(
        start=1.0,
        end=10.5
    )

    shot_json = shot.model_dump()
    restored_shot = Shot(**shot_json)
    assert restored_shot.start == 1.0


# ---------------------------------------------------------------------------
# 2026-12-08 — config.yaml is now actually READ by Config.load_config
# (it was decorative before: no code loaded it, so YAML edits silently
# changed nothing). Precedence: defaults < config.yaml (CWD) < the
# CLIPPER_DATA_DIR env override (pre-existing property behavior).
# ---------------------------------------------------------------------------


def test_load_config_reads_yaml_from_cwd(tmp_path, monkeypatch):
    """A config.yaml in the CWD is honored by load_config."""
    (tmp_path / "config.yaml").write_text(
        "paths:\n"
        f"  data_dir: {tmp_path}/from-yaml\n"
        "sources:\n"
        f"  dir: {tmp_path}/from-yaml/sources\n"
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    config = Config.load_config()
    assert str(config.resolved_data_dir) == str(tmp_path / "from-yaml")
    assert (tmp_path / "from-yaml" / "jobs").is_dir()


def test_env_override_beats_yaml(tmp_path, monkeypatch):
    """CLIPPER_DATA_DIR (the long-standing override) still wins over yaml."""
    (tmp_path / "config.yaml").write_text(
        f"paths:\n  data_dir: {tmp_path}/from-yaml\n"
    )
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("CLIPPER_DATA_DIR", str(tmp_path / "from-env"))
    try:
        config = Config.load_config()
        assert str(config.resolved_data_dir) == str(tmp_path / "from-env")
    finally:
        del os.environ["CLIPPER_DATA_DIR"]


def test_no_yaml_keeps_defaults(tmp_path, monkeypatch):
    """No config.yaml in CWD → pure defaults, no crash."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    config = Config.load_config()
    assert config.resolved_data_dir == (tmp_path / "data").resolve()
