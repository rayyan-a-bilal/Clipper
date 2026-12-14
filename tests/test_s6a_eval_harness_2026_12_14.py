"""S6a eval-harness pins (docs/spec/studio-discovery.md §4/§6; 2026-12-14).

The harness exists so the user can run the frozen eval in ONE command while
strata is stopped. These pins cover: the additive prompt + models (existing
prompts byte-untouched), the dry-run plumbing end-to-end on a synthetic job,
the JSON record shape, and the honest failure when a job has no candidates.
CPU-only; MockLLM; no GPU, no network.
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from clipper.models.scoring_artifacts import (
    DiscoveryArtifact,
    DiscoveryEntry,
    DiscoveryResponse,
)
from clipper.prompts import DISCOVERY_SYSTEM, METADATA_SYSTEM, SCORING_SYSTEM

REPO = Path(__file__).resolve().parents[1]


def _load_runner():
    spec = importlib.util.spec_from_file_location(
        "discovery_eval", REPO / "scripts" / "discovery_eval.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _seed_job(data_dir: Path, job_id: str = "evaljob01") -> None:
    jd = data_dir / "jobs" / job_id
    jd.mkdir(parents=True)
    (jd / "candidates.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "candidates": [
                    {
                        "cand_id": f"c{i}",
                        "start": float(i * 30),
                        "end": float(i * 30 + 25),
                        "sentence_range": [i * 2, i * 2 + 1],
                        "cheap_score": 0.5,
                    }
                    for i in range(3)
                ],
            }
        )
    )
    (jd / "sentences.json").write_text(
        json.dumps(
            {
                "schema_version": 1,
                "sentences": [
                    {
                        "start": float(i * 10),
                        "end": float(i * 10 + 9),
                        "text": t,
                        "word_idx": [i * 20, i * 20 + 19],
                    }
                    for i, t in enumerate(
                        [
                            "the surprising fact about penguins",
                            "they cannot fly but they dive",
                            "practical advice for filming outdoors",
                            "keep the camera steady",
                            "a funny moment with the penguin",
                            "it waddled straight into the lens",
                        ]
                    )
                ],
            }
        )
    )


# ---------------------------------------------------------------------------
# Additive contracts — existing prompts byte-untouched
# ---------------------------------------------------------------------------


def test_discovery_prompt_added_and_existing_prompts_untouched():
    assert "discovery prompt" in DISCOVERY_SYSTEM.lower()
    assert SCORING_SYSTEM.startswith("You are the clip scorer for Clipper.")
    assert METADATA_SYSTEM.startswith("You are the clip metadata writer")


def test_discovery_models_contract():
    art = DiscoveryArtifact(prompt="p", model="m", created_at="now")
    assert art.schema_version == 1
    assert art.entries == []  # zero-is-valid
    e = DiscoveryEntry(cand_id="c", relevance=7, reason="because penguins dive")
    assert e.suggested_in is None and e.suggested_out is None
    with pytest.raises(ValidationError):
        DiscoveryEntry(cand_id="c", relevance=11, reason="x")  # 0-10 bound
    resp = DiscoveryResponse(entries=[e])
    assert resp.model_dump_json()  # round-trips


# ---------------------------------------------------------------------------
# Dry-run plumbing (synthetic job; MockLLM; CPU)
# ---------------------------------------------------------------------------


def test_dry_run_end_to_end(tmp_path, monkeypatch):
    _seed_job(tmp_path / "data")
    # CLIPPER_DATA_DIR wins over the repo-root config.yaml (precedence rule
    # in Config.load_config); chdir alone is NOT enough — the repo yaml is
    # the fallback.
    monkeypatch.setenv("CLIPPER_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.chdir(tmp_path)
    mod = _load_runner()
    report = mod.run_eval("evaljob01", mod.FROZEN_PROMPTS, dry_run=True)
    for prompt in mod.FROZEN_PROMPTS:
        assert prompt in report
    assert "DRY-RUN" in report
    assert "G2 prompt-sensitivity" in report
    assert "PROPOSED VERDICT" in report
    assert "HUMAN EYEBALL" in report  # G1 is never computed by the machine


def test_json_dir_writes_contract_shaped_records(tmp_path, monkeypatch):
    _seed_job(tmp_path / "data")
    monkeypatch.setenv("CLIPPER_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.chdir(tmp_path)
    mod = _load_runner()
    jdir = tmp_path / "records"
    mod.run_eval("evaljob01", mod.FROZEN_PROMPTS, dry_run=True, json_dir=jdir)
    files = sorted(jdir.glob("discovery-eval-*.json"))
    assert len(files) == len(mod.FROZEN_PROMPTS)
    art = DiscoveryArtifact.model_validate_json(files[0].read_text())
    assert art.schema_version == 1
    assert {e.cand_id for e in art.entries} == {"c0", "c1", "c2"}


def test_runner_refuses_job_without_candidates(tmp_path, monkeypatch):
    (tmp_path / "data" / "jobs" / "emptyjob").mkdir(parents=True)
    monkeypatch.setenv("CLIPPER_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.chdir(tmp_path)
    mod = _load_runner()
    with pytest.raises(SystemExit, match="candidates.json"):
        mod.run_eval("emptyjob", mod.FROZEN_PROMPTS, dry_run=True)
