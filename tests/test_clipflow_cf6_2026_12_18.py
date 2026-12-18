"""CF-6 (clip-flow simplify, 2026-12-18) — detection reliability.
Binding discovery: docs/spec/clipflow-audit-2026-12-18.md F7 (job 8ee5…
died at the layout stage on CUDNN_BACKEND_API_FAILED — one bad cuDNN
call killed the WHOLE job); lane verdicts D-CF-6-1…4 in
docs/spec/cards/clip-flow-simplify-2026-12-18.md; milestone decisions
M6i-1…3 in docs/spec/m6.md.

The laws pinned here:
- D-CF-6-1: a GPU-path detection failure (``GpuFaceDetectionError``)
  degrades LOUDLY to CPU inside jobs — the resilient factory for the two
  job paths, and the per-clip mid-run fallback in the layout stage; a
  missing model never falls back (both paths need the model).
- D-CF-6-1 (honesty): ``ClipLayoutArtifact.gpu_fallback`` (additive,
  default False) + the ``detector`` field records the detector that
  ACTUALLY ran.
- D-CF-6-2: the studio envelopes carry the clip's own layout truth
  (``face_track_count`` / ``gpu_fallback`` / ``detector`` — additive,
  zero-is-valid nulls) and ReframeStage renders the honest notes.
- D-CF-6-3: the relayout detector is built from the RESOLVED (shadow)
  config — the committed ``score_threshold`` reaches the detector.

CPU-only: fake detectors, fakes for onnxruntime, no GPU, no model, no
network, no LLM.
"""

from __future__ import annotations

import json
import logging
import sys
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from clipper.adapters import faces as faces_mod
from clipper.adapters.faces import (
    Cv2CpuFaceDetector,
    FaceDetectorError,
    FixtureFaceDetector,
    GpuFaceDetectionError,
    YuNetOnnxDetector,
    get_face_detector_resilient,
)
from clipper.config import Config, PathsConfig
from clipper.db import Database
from clipper.models import ClipLayoutArtifact, ResolvedLayout
from clipper.stages import StageError
from clipper.stages.layout import run_layout
from clipper.worker_stages import _layout as worker_layout
from tests import test_m9g_mutations as m9g
from tests.test_layout_stage import (  # noqa: F401 — shared harness
    END,
    JOB_ID,
    N_FRAMES,
    START,
    _FACE,
    _RecordingVision,
    _clip_row,
    _detections_all_frames,
    _frame_reader,
    _run,
    _setup,
)

REPO = Path(__file__).resolve().parent.parent
UI_SRC = REPO / "src" / "clipper" / "web" / "ui" / "src"
REFRAME = UI_SRC / "components" / "ReframeStage.tsx"
API_TS = UI_SRC / "lib" / "api.ts"


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)


# ---------------------------------------------------------------------------
# D-CF-6-1 — the failure-class + the resilient factory
# ---------------------------------------------------------------------------


class _FakeORTSession:
    """InferenceSession double whose .run() dies like the 8ee5 cuDNN call."""

    def __init__(self, *args, **kwargs):
        self.run_calls = 0

    def get_providers(self):
        return ["CUDAExecutionProvider", "CPUExecutionProvider"]

    def get_inputs(self):
        return [type("I", (), {"name": "images"})()]

    def get_outputs(self):
        return [type("O", (), {"name": "loc"})(), type("O", (), {"name": "conf"})()]

    def run(self, *args, **kwargs):
        self.run_calls += 1
        raise RuntimeError(
            "RPC: Error at kernel /opt/cudnn/...: CUDNN_BACKEND_API_FAILED"
        )


class _FakeORTModule:
    def get_available_providers(self):
        return ["CUDAExecutionProvider", "CPUExecutionProvider"]

    InferenceSession = _FakeORTSession


def _gpu_cfg(tmp_path: Path) -> Config:
    cfg = Config(paths=PathsConfig(data_dir=str(tmp_path / "data")))
    model = tmp_path / "yunet.onnx"
    model.write_bytes(b"fake-model")
    cfg.faces.model_path = str(model)
    return cfg


class TestGpuFailureClass:
    def test_error_class_hierarchy(self):
        assert issubclass(GpuFaceDetectionError, FaceDetectorError)

    def test_missing_model_is_never_a_gpu_failure(self, tmp_path):
        """A missing model fails BOTH paths — falling back would only
        relocate the error, so it stays a plain (fail-loud) error."""
        cfg = _gpu_cfg(tmp_path)
        cfg.faces.model_path = str(tmp_path / "nope.onnx")
        with pytest.raises(FaceDetectorError) as exc_info:
            YuNetOnnxDetector(cfg)
        assert not isinstance(exc_info.value, GpuFaceDetectionError)

    def test_cudnn_run_failure_raises_gpu_error(self, tmp_path, monkeypatch):
        """THE 8ee5 law at the adapter: a cuDNN-class failure inside
        ``session.run`` surfaces as ``GpuFaceDetectionError`` (the
        fallback-eligible class), carrying the original message."""
        monkeypatch.setitem(sys.modules, "onnxruntime", _FakeORTModule())
        detector = YuNetOnnxDetector(_gpu_cfg(tmp_path))
        frame = np.zeros((64, 64, 3), dtype=np.uint8)
        with pytest.raises(GpuFaceDetectionError) as exc_info:
            detector.detect(frame, 0.0)
        assert "CUDNN_BACKEND_API_FAILED" in str(exc_info.value)


class TestResilientFactory:
    def test_gpu_construction_failure_falls_back_to_cpu(
        self, tmp_path, monkeypatch, caplog
    ):
        cfg = _gpu_cfg(tmp_path)

        def _boom(_cfg):
            raise GpuFaceDetectionError("CUDNN_BACKEND_API_FAILED")

        monkeypatch.setattr(faces_mod, "YuNetOnnxDetector", _boom)
        sentinel = object()
        monkeypatch.setattr(
            faces_mod, "Cv2CpuFaceDetector", lambda _cfg: sentinel
        )
        with caplog.at_level(logging.WARNING, logger="clipper.faces"):
            detector = get_face_detector_resilient(cfg)
        assert detector is sentinel
        # LOUD: the original error is in the warning (never silent).
        assert any(
            "CUDNN_BACKEND_API_FAILED" in r.getMessage()
            for r in caplog.records
            if r.levelno >= logging.WARNING
        )

    def test_plain_failure_propagates_without_fallback(
        self, tmp_path, monkeypatch
    ):
        cfg = _gpu_cfg(tmp_path)

        def _boom(_cfg):
            raise FaceDetectorError("model missing")

        monkeypatch.setattr(faces_mod, "YuNetOnnxDetector", _boom)
        monkeypatch.setattr(
            faces_mod,
            "Cv2CpuFaceDetector",
            lambda _cfg: pytest.fail("must NOT fall back on a plain error"),
        )
        with pytest.raises(FaceDetectorError):
            get_face_detector_resilient(cfg)

    def test_healthy_gpu_detector_is_returned_as_is(
        self, tmp_path, monkeypatch
    ):
        cfg = _gpu_cfg(tmp_path)
        sentinel = object()
        monkeypatch.setattr(
            faces_mod, "YuNetOnnxDetector", lambda _cfg: sentinel
        )
        assert get_face_detector_resilient(cfg) is sentinel


# ---------------------------------------------------------------------------
# D-CF-6-1 — the stage's per-clip mid-run fallback
# ---------------------------------------------------------------------------


class _DyingGpuDetector:
    """A GPU detector whose ``detect`` dies cuDNN-style after the first
    call (the 8ee5 shape: mid-loop runtime failure)."""

    def __init__(self) -> None:
        self.detect_calls = 0
        self.closed = 0

    def detect(self, frame, t):
        self.detect_calls += 1
        if self.detect_calls >= 1:
            raise GpuFaceDetectionError(
                "RPC: CUDNN_BACKEND_API_FAILED (kernel cuDNN)"
            )
        return []

    def name(self) -> str:
        return "yunet-onnx-cuda"

    def close(self) -> None:
        self.closed += 1


class TestStageMidRunFallback:
    def test_gpu_death_falls_back_to_cpu_and_job_survives(
        self, tmp_path, monkeypatch
    ):
        """THE CF-6 acceptance law, named: a mid-run cuDNN death does NOT
        kill the job — the clip's detection is redone on the CPU detector
        and the artifact/record say so honestly."""
        cfg = _setup(tmp_path)
        dying = _DyingGpuDetector()
        fallback = FixtureFaceDetector(
            detections=_detections_all_frames(_FACE)
        )
        monkeypatch.setattr(
            "clipper.stages.layout._fallback_cpu_detector",
            lambda _cfg: fallback,
        )
        summary = _run(
            cfg,
            vision=_RecordingVision(),
            detector=dying,
            frame_reader=_frame_reader(),
        )
        assert dying.closed == 1  # close discipline holds on fallback
        artifact = ClipLayoutArtifact.model_validate_json(
            (
                cfg.resolved_data_dir
                / "jobs"
                / JOB_ID
                / "clips"
                / f"{JOB_ID}-clip01"
                / "layout.json"
            ).read_text(encoding="utf-8")
        )
        # honesty chain: the detector that ACTUALLY ran + the flag
        assert artifact.gpu_fallback is True
        assert artifact.detector == "fixture-face-detector"
        assert summary["clips"][0]["gpu_fallback"] is True
        assert summary["clips"][0]["detector"] == "fixture-face-detector"
        # the fallback redid the clip FROM FRAME 0 (full frame loop)
        assert len(fallback.calls) == N_FRAMES
        # the stage SUCCEEDED — the job never saw a failure
        conn = Database(cfg).get_connection()
        try:
            row = conn.execute(
                "SELECT state FROM stages WHERE job_id = ? AND name = 'layout'",
                (JOB_ID,),
            ).fetchone()
            job = conn.execute(
                "SELECT state FROM jobs WHERE job_id = ?", (JOB_ID,)
            ).fetchone()
        finally:
            conn.close()
        assert row[0] == "done"
        assert job[0] != "failed"

    def test_non_gpu_error_still_fails_the_stage(
        self, tmp_path, monkeypatch
    ):
        """Scope fence: ONLY the GPU failure class falls back — a regular
        bug in detection keeps the old fail-loud behavior (no retry)."""
        cfg = _setup(tmp_path)

        class _Buggy:
            def detect(self, frame, t):
                raise ValueError("pure bug, not a GPU failure")

            def name(self):
                return "buggy"

            def close(self):
                return None

        called = []
        monkeypatch.setattr(
            "clipper.stages.layout._fallback_cpu_detector",
            lambda _cfg: called.append(1) or FixtureFaceDetector(),
        )
        with pytest.raises(StageError):
            _run(
                cfg,
                vision=_RecordingVision(),
                detector=_Buggy(),
                frame_reader=_frame_reader(),
            )
        assert called == []  # no CPU retry for non-GPU errors

    def test_both_paths_dead_fails_loud_naming_both(
        self, tmp_path, monkeypatch
    ):
        cfg = _setup(tmp_path)

        class _AlsoDying:
            def detect(self, frame, t):
                raise GpuFaceDetectionError("cv2 path also dead")

            def name(self):
                return "yunet-cpu-dead"

            def close(self):
                return None

        monkeypatch.setattr(
            "clipper.stages.layout._fallback_cpu_detector",
            lambda _cfg: _AlsoDying(),
        )
        with pytest.raises(StageError) as exc_info:
            _run(
                cfg,
                vision=_RecordingVision(),
                detector=_DyingGpuDetector(),
                frame_reader=_frame_reader(),
            )
        msg = str(exc_info.value)
        # the failure names BOTH paths (never a mystery death)
        assert "CUDNN_BACKEND_API_FAILED" in msg
        assert "cv2 path also dead" in msg

    def test_gpu_flag_defaults_false_and_old_artifacts_validate(self):
        """D-CF-6-1 additive law: pre-M6i artifacts (no gpu_fallback key)
        validate unchanged; the flag defaults False; schema_version stays 1."""
        from tests.test_layout_stage import _clip_record  # noqa: F401

        artifact = ClipLayoutArtifact(
            schema_version=1,
            clip_id="x-clip01",
            layout="center_crop",
            source_width=1920,
            source_height=1080,
            native_fps=30.0,
            tracks=[],
            face_track_count=0,
            detector="yunet-onnx-cuda",
            layout_source="auto",
        )
        dumped = json.loads(artifact.model_dump_json())
        assert dumped["gpu_fallback"] is False
        # a payload WITHOUT the key (pre-M6i on disk) still validates
        del dumped["gpu_fallback"]
        again = ClipLayoutArtifact.model_validate(dumped)
        assert again.gpu_fallback is False
        assert again.schema_version == 1


# ---------------------------------------------------------------------------
# D-CF-6-1 — the two job paths use the resilient factory
# ---------------------------------------------------------------------------


class TestJobPathsUseResilientFactory:
    def test_worker_layout_calls_the_resilient_factory(
        self, tmp_path, monkeypatch
    ):
        from clipper.adapters import faces as face_adapters

        cfg = Config(paths=PathsConfig(data_dir=str(tmp_path / "data")))
        db = Database(cfg)
        assert db.create_job(JOB_ID, "/tmp/x.mp4", "client", "saas")
        conn = db.get_connection()
        seen = {}

        def _resilient(_cfg):
            seen["called"] = True
            return FixtureFaceDetector()

        monkeypatch.setattr(
            face_adapters, "get_face_detector_resilient", _resilient
        )
        monkeypatch.setattr(
            "clipper.worker_stages.vision_adapters.get_vision_adapter",
            lambda _cfg: object(),
        )
        # run_layout will fail on missing artifacts — the PIN is only that
        # the worker built the detector through the resilient factory.
        with pytest.raises(Exception):
            worker_layout(JOB_ID, cfg, conn)
        assert seen.get("called") is True

    def test_rerender_builds_detector_from_the_resolved_shadow_cfg(
        self, tmp_path, monkeypatch
    ):
        """D-CF-6-3: the committed score_threshold REACHES the detector —
        the detector is constructed from the SAME shadow cfg run_layout
        gets, via the resilient factory."""
        from clipper import rerender as rer

        cfg = Config(paths=PathsConfig(data_dir=str(tmp_path / "data")))
        db = Database(cfg)
        assert db.create_job(JOB_ID, "/tmp/x.mp4", "client", "saas")
        conn = db.get_connection()
        captured = {}

        lov = ResolvedLayout(
            score_threshold=0.42,
            face_follow_enabled=True,
            follow_persistence_min=0.3,
            sources={"score_threshold": "clip"},
        )
        monkeypatch.setattr(
            rer,
            "get_face_detector_resilient",
            lambda cfg2: captured.setdefault("detector_cfg", cfg2)
            or "fake-detector",
        )
        monkeypatch.setattr(
            rer, "get_vision_adapter", lambda _cfg: "fake-vision"
        )

        def _fake_run_layout(job_id, cfg2, conn2, vision, detector, clip_id=None):
            captured["run_cfg"] = cfg2
            captured["detector"] = detector

        monkeypatch.setattr(rer, "run_layout", _fake_run_layout)
        rer._run_layout_for_clip(JOB_ID, cfg, conn, f"{JOB_ID}-clip01", lov)
        detector_cfg = captured["detector_cfg"]
        # THE law: resolved threshold on BOTH the detector and the stage
        assert detector_cfg.faces.score_threshold == 0.42
        assert captured["run_cfg"].faces.score_threshold == 0.42
        assert captured["detector"] == "fake-detector"
        # the base cfg is untouched (shadow discipline)
        assert cfg.faces.score_threshold != 0.42


# ---------------------------------------------------------------------------
# D-CF-6-2 — the studio envelopes carry the honesty fields
# ---------------------------------------------------------------------------


class TestEnvelopeHonesty:
    @pytest.fixture
    def menv(self, tmp_path: Path, monkeypatch):
        return m9g.env.__wrapped__(tmp_path, monkeypatch)

    def _write_layout(self, menv, *, face_track_count, gpu_fallback):
        from tests.test_subjects_ur4a_2026_12_15 import _layout_artifact

        clip_dir = (
            menv["data"] / "jobs" / m9g.JOB / "clips" / m9g.C1
        )
        clip_dir.mkdir(parents=True, exist_ok=True)
        artifact = _layout_artifact(clip_id=m9g.C1)
        payload = json.loads(artifact.model_dump_json())
        payload["face_track_count"] = face_track_count
        payload["gpu_fallback"] = gpu_fallback
        payload["detector"] = "yunet-cpu"
        (clip_dir / "layout.json").write_text(
            json.dumps(payload) + "\n", encoding="utf-8"
        )

    def test_studio_regions_carry_face_track_truth(self, menv):
        self._write_layout(menv, face_track_count=0, gpu_fallback=True)
        with TestClient(menv["app"]) as client:
            r = client.get(f"/api/ui/jobs/{m9g.JOB}/studio")
        assert r.status_code == 200
        region = next(
            c for c in r.json()["clips"] if c["clip_id"] == m9g.C1
        )
        assert region["face_track_count"] == 0
        assert region["gpu_fallback"] is True
        assert region["detector"] == "yunet-cpu"

    def test_studio_regions_zero_is_valid_without_layout(self, menv):
        with TestClient(menv["app"]) as client:
            r = client.get(f"/api/ui/jobs/{m9g.JOB}/studio")
        assert r.status_code == 200
        region = next(
            c for c in r.json()["clips"] if c["clip_id"] == m9g.C1
        )
        # no layout.json → honest nulls (never a fabricated zero)
        assert region["face_track_count"] is None
        assert region["gpu_fallback"] is False
        assert region["detector"] is None

    def test_editor_envelope_carries_face_track_truth(self, menv):
        self._write_layout(menv, face_track_count=3, gpu_fallback=False)
        with TestClient(menv["app"]) as client:
            r = client.get(f"/api/ui/clips/{m9g.C1}/editor")
        assert r.status_code == 200
        body = r.json()
        assert body["face_track_count"] == 3
        assert body["gpu_fallback"] is False
        assert body["detector"] == "yunet-cpu"

    def test_editor_envelope_zero_is_valid_without_layout(self, menv):
        with TestClient(menv["app"]) as client:
            r = client.get(f"/api/ui/clips/{m9g.C1}/editor")
        assert r.status_code == 200
        body = r.json()
        assert body["face_track_count"] is None
        assert body["gpu_fallback"] is False
        assert body["detector"] is None


# ---------------------------------------------------------------------------
# D-CF-6-2 — the ReframeStage honesty notes + additive client types
# ---------------------------------------------------------------------------


class TestUiNotes:
    def test_reframe_stage_reads_the_honesty_fields(self):
        src = REFRAME.read_text(encoding="utf-8")
        assert "face_track_count" in src
        assert "gpu_fallback" in src

    def test_reframe_stage_zero_track_note_is_honest(self):
        """The zero-track note names the centered-crop degrade AND points
        at the EXISTING threshold knob + subject-pick alternative."""
        src = REFRAME.read_text(encoding="utf-8")
        assert "centered" in src.lower()
        assert "threshold" in src.lower()

    def test_api_types_carry_the_additive_fields(self):
        src = API_TS.read_text(encoding="utf-8")
        assert "face_track_count" in src
        assert "gpu_fallback" in src