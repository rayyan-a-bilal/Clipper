"""
Subject-detector adapters (subject-track card 2026-12-14, UR-2).

Universal (non-face) detection: YOLO-class ONNX through the
ALREADY-INSTALLED onnxruntime (D-UR-1 — no new Python packages). CPU
inference is the DEFAULT; the GPU0 path (`device: "cuda:<i>"`) follows
the exact `adapters/faces.py` discipline — `cuda_env.apply_cuda_env()`
in-process, FAILS LOUDLY when the CUDA EP is unavailable or not
selected, never silently downgrades or upgrades (card §UR-2 verdict 4).
The P100s never run ORT (proven 2026-12-10) — they are not a target.

`onnxruntime` and `cv2` are imported LAZILY (inside `__init__` /
`detect`), so importing this module stays light and CPU-only. Pure
decode/letterbox/unify lives in `clipper.yolodetect` (no I/O). Tests
use `FixtureSubjectDetector` — no model, no GPU, no network.
"""
from __future__ import annotations

import logging
import os
from typing import Protocol, runtime_checkable

import numpy as np

from .. import cuda_env
from ..config import Config
from ..models import Detection
from ..yolodetect import COCO_CLASS_NAMES, letterbox_params, yolo_detections

logger = logging.getLogger("clipper.subjects")

# Ultralytics letterbox pad value (gray).
_PAD_VALUE = 114


class SubjectDetectorError(RuntimeError):
    """Clean failure for subject-detection setup/detection problems."""


@runtime_checkable
class SubjectDetector(Protocol):
    """Protocol for per-frame universal subject detectors (UR-2)."""

    def detect(self, frame_bgr, t: float) -> list[Detection]:
        """Detect subjects in one BGR frame at time `t` (s).

        Returns `Detection` rows with `box` normalized 0..1 to the
        frame (the D-UR-1 contract); zero detections is a valid
        empty list."""
        ...

    def close(self) -> None:
        """Release any underlying session resources."""

    def name(self) -> str:
        """Detector id ("yolo-onnx-cpu" / "yolo-onnx-cuda" / fixture)."""


def parse_subject_device(vision: str) -> tuple[str, int | None]:
    """`"cpu"` -> ("cpu", None); `"cuda:<i>"` -> ("cuda", i).

    Anything else is a typed failure (card §UR-2 verdict 4 — the ONLY
    targets are the CPU default and the GPU0 opt-in)."""
    s = (vision or "").strip().lower()
    if s == "cpu":
        return ("cpu", None)
    parts = s.split(":")
    if len(parts) == 2 and parts[0] == "cuda":
        try:
            index = int(parts[1])
        except ValueError as e:
            raise SubjectDetectorError(
                f"subjects.device={vision!r}: bad CUDA index"
            ) from e
        if index < 0:
            raise SubjectDetectorError(
                f"subjects.device={vision!r}: negative CUDA index"
            )
        return ("cuda", index)
    raise SubjectDetectorError(
        f"subjects.device={vision!r} is not a supported target — use "
        "'cpu' (default) or 'cuda:<index>' (GPU0 opt-in, "
        "docs/spec/cards/subject-track-2026-12-14.md UR-2)"
    )


def _validate_frame(frame_bgr) -> None:
    if not isinstance(frame_bgr, np.ndarray):
        raise SubjectDetectorError(
            "detect() expects a BGR numpy frame (uint8, HxWx3)"
        )
    if frame_bgr.ndim != 3 or frame_bgr.shape[2] != 3:
        raise SubjectDetectorError(
            f"detect() expects an HxWx3 frame, got shape {frame_bgr.shape}"
        )
    if frame_bgr.dtype != np.uint8:
        raise SubjectDetectorError(
            f"detect() expects a uint8 BGR frame, got dtype {frame_bgr.dtype}"
        )


class YoloOnnxDetector:
    """YOLO ONNX universal detector via onnxruntime — CPU DEFAULT.

    - `onnxruntime`/`cv2` imported LAZILY (module import stays light).
    - `device="cpu"` (default): plain `CPUExecutionProvider` session.
    - `device="cuda:<i>"`: `cuda_env.apply_cuda_env()` first (the M12
      in-process pattern), then `CUDAExecutionProvider` + CPU fallback
      with `device_id=<i>`; FAILS LOUDLY if the CUDA EP is unavailable
      or not actually selected — never silently on CPU (the faces.py
      rule; card §UR-2 verdict 4).
    - Frames are letterboxed to `det_size` (Ultralytics convention,
      centered on gray 114) — the pure geometry lives in
      `clipper.yolodetect`.
    """

    def __init__(self, cfg: Config):
        self._cfg = cfg
        self._det_size = int(cfg.subjects.det_size)
        model_path = cfg.subjects.model_path
        if not os.path.exists(model_path):
            raise SubjectDetectorError(
                f"YOLO model not found at {model_path!r}; download it "
                f"manually with `bash scripts/install_models.sh` "
                f"(checksum pinned; subject-track card D-UR-1)"
            )
        kind, device_id = parse_subject_device(cfg.subjects.device)
        self._kind = kind
        try:
            import onnxruntime as ort
        except ImportError as e:
            raise SubjectDetectorError(
                "onnxruntime is not installed; the sanctioned stack for "
                "UR-2 subject detection is the ALREADY-INSTALLED "
                "onnxruntime (card D-UR-1)"
            ) from e
        self._applied = None
        if kind == "cuda":
            # M12 pattern: make the user-local cuBLAS/cuDNN libs visible
            # to THIS process before the CUDA EP instantiates (glibc
            # ignores LD_LIBRARY_PATH mutated at runtime). Idempotent.
            self._applied = cuda_env.apply_cuda_env()
            available = list(ort.get_available_providers())
            if "CUDAExecutionProvider" not in available:
                raise SubjectDetectorError(
                    "CUDAExecutionProvider is NOT available in "
                    f"onnxruntime (available: {available}); subjects.device"
                    f"={cfg.subjects.device!r} refuses to silently run on "
                    "CPU (card §UR-2 verdict 4). Use device 'cpu' or fix "
                    f"the CUDA runtime libs ({self._applied.describe()})"
                )
            providers = ["CUDAExecutionProvider", "CPUExecutionProvider"]
            provider_options = [{"device_id": device_id}, {}]
        else:
            providers = ["CPUExecutionProvider"]
            provider_options = [{}]
        try:
            session = ort.InferenceSession(
                model_path,
                providers=providers,
                provider_options=provider_options,
            )
        except Exception as e:
            raise SubjectDetectorError(
                f"onnxruntime InferenceSession failed for {model_path!r}: {e}"
            ) from e
        if kind == "cuda" and "CUDAExecutionProvider" not in list(
            session.get_providers()
        ):
            raise SubjectDetectorError(
                "InferenceSession did not use CUDAExecutionProvider "
                f"(session providers: {list(session.get_providers())}); "
                "refusing to run GPU subject detection on CPU "
                f"({self._applied.describe() if self._applied else ''})"
            )
        self._session = session
        self._input_name = session.get_inputs()[0].name

    def name(self) -> str:
        return f"yolo-onnx-{self._kind}"

    def close(self) -> None:
        self._session = None

    def _require_open(self) -> None:
        if self._session is None:
            raise SubjectDetectorError("YoloOnnxDetector is closed")

    def _letterbox_blob(self, frame_bgr) -> np.ndarray:
        """BGR uint8 frame -> letterboxed NCHW float32 RGB 0..1 blob.

        The same scale/pad offsets `letterbox_params` reports (so the
        pure inverse mapping in `yolo_detections` stays exact)."""
        try:
            import cv2
        except ImportError as e:
            raise SubjectDetectorError(
                "opencv-python-headless is unavailable; it is required to "
                "letterbox frames for the YOLO subject detector"
            ) from e
        h, w = frame_bgr.shape[:2]
        scale, pad_x, pad_y = letterbox_params(w, h, self._det_size)
        rw, rh = int(round(w * scale)), int(round(h * scale))
        resized = cv2.resize(frame_bgr, (rw, rh))
        canvas = np.full(
            (self._det_size, self._det_size, 3), _PAD_VALUE, dtype=np.uint8
        )
        top, left = int(round(pad_y)), int(round(pad_x))
        canvas[top : top + rh, left : left + rw] = resized
        rgb = canvas[:, :, ::-1]  # BGR -> RGB (Ultralytics convention)
        return np.ascontiguousarray(
            rgb.transpose(2, 0, 1)[np.newaxis, ...], dtype=np.float32
        ) / 255.0

    def detect(self, frame_bgr, t: float) -> list[Detection]:
        """Detect subjects in one BGR frame; boxes normalized 0..1 to the
        SOURCE frame, score DESC (the `facedec.nms` order)."""
        self._require_open()
        _validate_frame(frame_bgr)
        h, w = frame_bgr.shape[:2]
        blob = self._letterbox_blob(frame_bgr)
        outputs = self._session.run(None, {self._input_name: blob})
        return yolo_detections(
            outputs[0],
            w,
            h,
            t=float(t),
            class_names=COCO_CLASS_NAMES,
            score_threshold=float(self._cfg.subjects.score_threshold),
            iou_threshold=float(self._cfg.subjects.iou_threshold),
            det_size=self._det_size,
        )


class FixtureSubjectDetector:
    """CPU-only fixture: canned `Detection` rows per FRAME INDEX,
    deterministic, records calls. No model, no GPU, no network (the
    `FixtureFaceDetector` shape — UR-2 tests never need a model)."""

    def __init__(
        self,
        detections: dict[int, list] | None = None,
        fps: float = 30.0,
    ):
        self.fps = float(fps)
        self._detections: dict[int, list[Detection]] = {}
        for key, rows in (detections or {}).items():
            self._detections[int(key)] = [
                d if isinstance(d, Detection) else Detection(**d) for d in rows
            ]
        # (frame_index, t) in call order — for test assertions.
        self.calls: list[tuple[int, float]] = []

    def name(self) -> str:
        return "fixture-subject-detector"

    def close(self) -> None:
        return None

    def detect(self, frame_bgr, t: float) -> list[Detection]:
        """Frame index = round(t * fps). Returns a COPY of the canned
        detections for that index (empty list when none are configured —
        zero-is-valid)."""
        index = int(round(float(t) * self.fps))
        self.calls.append((index, float(t)))
        rows = self._detections.get(index, [])
        return [Detection(**d.model_dump()) for d in rows]


def get_subject_detector(cfg: Config) -> SubjectDetector:
    """Factory (UR-2): a fresh `YoloOnnxDetector` per call.

    CPU is the DEFAULT (`cfg.subjects.device == "cpu"`); `"cuda:<i>"`
    is the explicit GPU0 opt-in (card §UR-2 verdict 4). There is no
    silent fallback in either direction."""
    logger.info(
        "subject detector: %s (model %s)",
        cfg.subjects.device,
        cfg.subjects.model_path,
    )
    return YoloOnnxDetector(cfg)
