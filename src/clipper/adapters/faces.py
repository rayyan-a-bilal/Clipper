"""
Face-detector adapters (M6b — docs/spec/m6.md).

GPU0 (RTX 2080 Super, `cuda:0`) is the ONLY production face-detection
path: YuNet ONNX via `onnxruntime` `CUDAExecutionProvider`. If the CUDA
EP is not actually available the detector FAILS LOUDLY — it never
silently runs on CPU (docs/spec/m6.md, hardware rules in the project
skill; the P100s never do video).

CPU face detection (`cv2.FaceDetectorYN`) exists ONLY as an explicit
debug path behind `get_face_detector(cfg, cpu=True)` (docs/spec/m6.md
decision 9 — logged loudly).

`onnxruntime` and `cv2` are imported LAZILY (inside `__init__`), so
importing this module stays light and CPU-only. Pure decode/NMS lives in
`clipper.facedec` (no I/O).
"""

import logging
import os
from typing import Protocol, runtime_checkable

import numpy as np

from .. import cuda_env, facedec
from ..config import Config
from ..models import FaceDetection

logger = logging.getLogger("clipper.faces")


class FaceDetectorError(RuntimeError):
    """Clean failure for face-detection setup/detection problems."""


class GpuFaceDetectionError(FaceDetectorError):
    """CF-6 / M6i-1 (docs/spec/m6.md): the FALLBACK-ELIGIBLE GPU-path
    failure class — onnxruntime import failure, CUDA EP unavailable,
    ``InferenceSession`` construction failure, or ANY ``session.run``
    failure (the cuDNN class, e.g. ``CUDNN_BACKEND_API_FAILED`` — the
    ``8ee5`` job killer).

    A MISSING MODEL stays a plain ``FaceDetectorError``: the CPU path
    needs the same model file, so falling back would only relocate the
    error."""


@runtime_checkable
class FaceDetector(Protocol):
    """Protocol for per-frame face detectors (M6b)."""

    def detect(self, frame_bgr, t: float) -> list[FaceDetection]:
        """Detect faces in one BGR frame at segment-local time `t` (s).

        Returns `FaceDetection` rows with x/y/w/h normalized 0..1 to the
        frame (M6a contract)."""
        ...

    def close(self) -> None:
        """Release any underlying session/session resources."""

    def name(self) -> str:
        """Detector id recorded in `ClipLayoutArtifact.detector`."""


def parse_cuda_device_id(vision: str) -> int:
    """`"cuda:0"` -> 0. Anything else is a M6 rule violation (GPU0 only)."""
    parts = (vision or "").strip().lower().split(":")
    if len(parts) != 2 or parts[0] != "cuda":
        raise FaceDetectorError(
            f"M6 face detection must run on GPU0 (docs/spec/m6.md): "
            f"devices.vision={vision!r} is not 'cuda:<index>'"
        )
    try:
        index = int(parts[1])
    except ValueError as e:
        raise FaceDetectorError(
            f"devices.vision={vision!r}: bad CUDA index"
        ) from e
    if index < 0:
        raise FaceDetectorError(f"devices.vision={vision!r}: negative CUDA index")
    return index


def _validate_frame(frame_bgr) -> None:
    if not isinstance(frame_bgr, np.ndarray):
        raise FaceDetectorError(
            "detect() expects a BGR numpy frame (uint8, HxWx3)"
        )
    if frame_bgr.ndim != 3 or frame_bgr.shape[2] != 3:
        raise FaceDetectorError(
            f"detect() expects an HxWx3 frame, got shape {frame_bgr.shape}"
        )
    if frame_bgr.dtype != np.uint8:
        raise FaceDetectorError(
            f"detect() expects a uint8 BGR frame, got dtype {frame_bgr.dtype}"
        )


def _sigmoid(x) -> np.ndarray:
    """Stable sigmoid (input clipped so float32 exp cannot overflow)."""
    x = np.clip(np.asarray(x, dtype=np.float32), -50.0, 50.0)
    return 1.0 / (1.0 + np.exp(-x))


class YuNetOnnxDetector:
    """YuNet ONNX face detector on GPU0 via onnxruntime CUDA EP.

    - `onnxruntime` is imported LAZILY in `__init__` (module import stays
      CPU-only and dependency-free).
    - `InferenceSession` is built with
      `providers=["CUDAExecutionProvider", "CPUExecutionProvider"]` and
      `provider_options=[{"device_id": <index from cfg.devices.vision>}, {}]`;
      the CUDA index comes from `cfg.devices.vision` (default `cuda:0`).
    - FAILS LOUDLY (`FaceDetectorError`) if `CUDAExecutionProvider` is not
      available in onnxruntime or not actually selected by the session —
      never silently on CPU.
    """

    def __init__(self, cfg: Config):
        self._cfg = cfg
        self._det_size = int(cfg.faces.det_size)
        model_path = cfg.faces.model_path
        if not os.path.exists(model_path):
            raise FaceDetectorError(
                f"YuNet model not found at {model_path!r}; download it "
                f"manually with `bash scripts/install_models.sh`"
            )
        self._device_id = parse_cuda_device_id(cfg.devices.vision)
        # M12 debug fix (2026-12-06): make the user-local cuBLAS 13 / cuDNN 9
        # libs available to THIS process before onnxruntime instantiates its
        # CUDA EP — glibc ignores LD_LIBRARY_PATH mutated at runtime, so
        # `clipper.cuda_env` RTLD_GLOBAL-preloads the libs; the dashboard's
        # in-process pipeline then behaves exactly like a shell that sourced
        # `scripts/cuda_env.sh`. Idempotent.
        self._applied = cuda_env.apply_cuda_env()
        try:
            import onnxruntime as ort
        except ImportError as e:
            # M6i-1: GPU-path failure class — jobs fall back to the CPU
            # detector LOUDLY (`get_face_detector_resilient`); the CLI
            # factory still fails loud.
            raise GpuFaceDetectionError(
                "onnxruntime is not installed; install `onnxruntime-gpu` "
                "to enable M6 GPU face detection"
            ) from e

        available = list(ort.get_available_providers())
        if "CUDAExecutionProvider" not in available:
            raise GpuFaceDetectionError(
                "CUDAExecutionProvider is NOT available in onnxruntime "
                f"(available: {available}). M6 face detection must run on "
                "GPU0 — it will NEVER SILENTLY fall back to CPU "
                "(docs/spec/m6.md M6i-1 sanctions only the LOUD job-path "
                "fallback). Check the onnxruntime-gpu install and "
                "the CUDA runtime libraries (user-local CUDA libs: "
                f"{self._applied.describe()})"
            )
        try:
            session = ort.InferenceSession(
                model_path,
                providers=["CUDAExecutionProvider", "CPUExecutionProvider"],
                provider_options=[{"device_id": self._device_id}, {}],
            )
        except Exception as e:
            raise GpuFaceDetectionError(
                f"onnxruntime InferenceSession failed for {model_path!r}: {e}"
            ) from e
        if "CUDAExecutionProvider" not in list(session.get_providers()):
            raise GpuFaceDetectionError(
                "InferenceSession did not use CUDAExecutionProvider "
                f"(session providers: {list(session.get_providers())}); "
                "refusing to run face detection on CPU (user-local CUDA "
                f"libs: {self._applied.describe()})"
            )
        self._session = session
        self._input_name = session.get_inputs()[0].name
        self._output_names = [o.name.lower() for o in session.get_outputs()]

    def name(self) -> str:
        return "yunet-onnx-cuda"

    def close(self) -> None:
        self._session = None
        self._input_name = None

    def _require_open(self) -> None:
        if self._session is None:
            raise FaceDetectorError("YuNetOnnxDetector is closed")

    def _prepare_heads(self, outputs: list):
        """Map raw YuNet outputs to `facedec` inputs: (loc (N,4), conf (N,2)).

        Handles both published YuNet layouts (anchor order (level, row, col):
        scales 8/16/32, i.e. 6400 + 1600 + 400 at 640x640):

        1. Per-scale heads `cls_s`/`obj_s`/`bbox_s` (and `kps_s`) with
           s in {8, 16, 32} — the actual OpenCV Zoo
           `face_detection_yunet_2023mar.onnx` file.
        2. Pre-merged `loc`/`conf` (and optional `iou`) — the layout shown
           in the OpenCV `FaceDetectorYN` docs / used by unit-test mocks.

        YuNet score convention: per-anchor `p = sigmoid(cls) * sigmoid(obj)`.
        `facedec` computes `p = softmax([bg, fg])[fg]` — with `bg = 0` that
        is exactly `sigmoid(fg)` — so `conf = [0, logit(p)]` reproduces the
        model score bit-for-bit without touching the pure decoder.
        """
        idx: dict[str, int] = {}
        for i, nm in enumerate(self._output_names):
            idx.setdefault(nm, i)
        scales = ("8", "16", "32")
        if all(
            f"{head}_{s}" in idx
            for head in ("cls", "obj", "bbox")
            for s in scales
        ):
            def _col(head: str) -> np.ndarray:
                parts = []
                for s in scales:
                    arr = np.asarray(outputs[idx[f"{head}_{s}"]], dtype=np.float32)
                    parts.append(np.reshape(arr, (-1, arr.shape[-1])))
                return np.concatenate(parts)

            loc = _col("bbox")
            cls = _col("cls").reshape(-1)
            obj = _col("obj").reshape(-1)
            p = _sigmoid(cls) * _sigmoid(obj)
            p = np.clip(p, 1e-7, 1.0 - 1e-7)
            conf = np.stack((np.zeros_like(p), np.log(p / (1.0 - p))), axis=1)
            return loc, conf
        if "loc" in idx and "conf" in idx:
            return outputs[idx["loc"]], outputs[idx["conf"]]
        if len(outputs) >= 2:
            return outputs[0], outputs[1]
        raise FaceDetectorError(
            f"YuNet model returned unrecognized outputs {self._output_names}; "
            "expected per-scale cls_/obj_/bbox_ heads or loc/conf"
        )

    def detect(self, frame_bgr, t: float) -> list[FaceDetection]:
        """Detect faces in one BGR frame; boxes normalized 0..1, `t`/score
        attached. Deterministic (score DESC, then x, y)."""
        self._require_open()
        _validate_frame(frame_bgr)
        cfg = self._cfg
        # NCHW blob of the whole frame resized to the model input size.
        frame = np.ascontiguousarray(frame_bgr)
        resized = np.ascontiguousarray(
            np.asarray(_resize_to_size(frame, self._det_size))
        )
        blob = resized.transpose(2, 0, 1)[np.newaxis, ...].astype(np.float32)
        try:
            outputs = self._session.run(None, {self._input_name: blob})
        except Exception as e:
            # M6i-1: the 8ee5 shape — a cuDNN-class runtime death inside
            # session.run is the fallback-eligible GPU failure class.
            raise GpuFaceDetectionError(
                f"GPU face detection failed mid-run ({e}) — job paths "
                "degrade to the CPU detector LOUDLY (docs/spec/m6.md "
                "M6i-1)"
            ) from e
        loc, conf = self._prepare_heads(outputs)
        raw = facedec.decode_yunet(
            loc,
            conf,
            None,  # iou head unused (soft-NMS hint); layout handled above
            input_w=self._det_size,
            input_h=self._det_size,
            score_threshold=float(cfg.faces.score_threshold),
        )
        boxes = [r[:4] for r in raw]
        scores = [r[4] for r in raw]
        kept = facedec.nms(
            boxes,
            scores,
            nms_threshold=float(cfg.faces.nms_threshold),
            top_k=int(cfg.faces.top_k),
        )
        detections: list[FaceDetection] = []
        for idx in kept:
            x, y, w, h = facedec.normalize_box(
                raw[idx], self._det_size, self._det_size
            )
            detections.append(
                FaceDetection(
                    t=float(t), x=x, y=y, w=w, h=h, score=float(scores[idx])
                )
            )
        detections.sort(key=lambda d: (-d.score, d.x, d.y, d.t))
        return detections


def _resize_to_size(frame: np.ndarray, det_size: int) -> np.ndarray:
    """Resize an HxWx3 BGR frame to det_size x det_size via cv2 (lazy)."""
    try:
        import cv2
    except ImportError as e:
        raise FaceDetectorError(
            "opencv-python-headless is unavailable; it is required to "
            "resize frames for YuNet"
        ) from e
    return cv2.resize(frame, (int(det_size), int(det_size)))


class Cv2CpuFaceDetector:
    """`cv2.FaceDetectorYN` CPU detector — EXPLICIT debug path ONLY
    (docs/spec/m6.md decision 9). Never returned by the factory unless
    `cpu=True`."""

    def __init__(self, cfg: Config):
        self._cfg = cfg
        self._det_size = int(cfg.faces.det_size)
        model_path = cfg.faces.model_path
        if not os.path.exists(model_path):
            raise FaceDetectorError(
                f"YuNet model not found at {model_path!r}; download it "
                f"manually with `bash scripts/install_models.sh`"
            )
        try:
            import cv2
        except ImportError as e:
            raise FaceDetectorError(
                "opencv-python-headless is unavailable; it is required for "
                "the CPU (cv2.FaceDetectorYN) face-detection debug path"
            ) from e
        try:
            self._detector = cv2.FaceDetectorYN_create(
                model_path,
                "",
                (self._det_size, self._det_size),
                float(cfg.faces.score_threshold),
                float(cfg.faces.nms_threshold),
                int(cfg.faces.top_k),
            )
        except Exception as e:
            raise FaceDetectorError(
                f"cv2.FaceDetectorYN_create failed for {model_path!r}: {e}"
            ) from e

    def name(self) -> str:
        return "yunet-cpu"

    def close(self) -> None:
        self._detector = None

    def detect(self, frame_bgr, t: float) -> list[FaceDetection]:
        if self._detector is None:
            raise FaceDetectorError("Cv2CpuFaceDetector is closed")
        _validate_frame(frame_bgr)
        rectangles, scores = self._detector.detect(frame_bgr)
        det_size = self._det_size
        detections = [
            FaceDetection(
                t=float(t),
                x=float(rect[0]) / det_size,
                y=float(rect[1]) / det_size,
                w=float(rect[2]) / det_size,
                h=float(rect[3]) / det_size,
                score=float(scores[i]),
            )
            for i, rect in enumerate(rectangles)
        ]
        detections.sort(key=lambda d: (-d.score, d.x, d.y, d.t))
        return detections


class FixtureFaceDetector:
    """CPU-only fixture: canned detections per FRAME INDEX, deterministic,
    records calls. No model, no GPU, no network."""

    def __init__(
        self,
        detections: dict[int, list] | None = None,
        fps: float = 30.0,
    ):
        self.fps = float(fps)
        self._detections: dict[int, list[FaceDetection]] = {}
        for key, rows in (detections or {}).items():
            self._detections[int(key)] = [
                d if isinstance(d, FaceDetection) else FaceDetection(**d)
                for d in rows
            ]
        # (frame_index, t) in call order — for test assertions.
        self.calls: list[tuple[int, float]] = []

    def name(self) -> str:
        return "fixture-face-detector"

    def close(self) -> None:
        return None

    def detect(self, frame_bgr, t: float) -> list[FaceDetection]:
        """Frame index = round(t * fps). Returns a COPY of the canned
        detections for that index (empty list when none are configured)."""
        index = int(round(float(t) * self.fps))
        self.calls.append((index, float(t)))
        rows = self._detections.get(index, [])
        return [FaceDetection(**d.model_dump()) for d in rows]


def get_face_detector(cfg: Config, cpu: bool = False) -> FaceDetector:
    """Factory (M6b):

    - default (`cpu=False`): `YuNetOnnxDetector` — GPU0 onnxruntime CUDA
      EP. Raises `FaceDetectorError` loudly if the GPU path is unavailable.
    - `cpu=True`: `Cv2CpuFaceDetector` — the EXPLICIT debug path only,
      logged loudly (docs/spec/m6.md decision 9).

    A fresh detector is returned per call (cheap to construct; the GPU
    session is the only expensive part and it is deterministic).
    """
    if cpu:
        logger.warning(
            "CPU face detection (cv2.FaceDetectorYN) ENABLED — explicit "
            "debug path only (docs/spec/m6.md decision 9); production "
            "must use GPU0 / yunet-onnx-cuda"
        )
        return Cv2CpuFaceDetector(cfg)
    return YuNetOnnxDetector(cfg)


def get_face_detector_resilient(cfg: Config) -> FaceDetector:
    """CF-6 / M6i-1 (docs/spec/m6.md): the JOB-path factory — try the GPU
    detector; a fallback-eligible GPU failure (``GpuFaceDetectionError``:
    ORT/CUDA-EP/session/cuDNN-run class) degrades LOUDLY to the CPU
    detector with ONE big WARNING (the original error verbatim). A plain
    ``FaceDetectorError`` (missing model etc.) still fails loud — the CPU
    path would only relocate it.

    Used by the two job paths ONLY (``worker_stages._layout`` and
    ``rerender._run_layout_for_clip``); the CLI keeps the fail-loud
    ``get_face_detector`` (docs/spec/m6.md decision 9 as amended).
    Honesty chain: the WARNING + ``ClipLayoutArtifact.detector`` +
    ``gpu_fallback`` flag + the studio UI note."""
    try:
        return YuNetOnnxDetector(cfg)
    except GpuFaceDetectionError as e:
        logger.warning(
            "GPU face detector FAILED (%s) — degrading to CPU face "
            "detection (cv2.FaceDetectorYN) for this run. The job will "
            "COMPLETE but tracking is CPU-slow and layout.json records "
            "gpu_fallback=true. Fix the GPU path (onnxruntime-gpu + "
            "user-local CUDA libs) before the next run.",
            e,
        )
        return Cv2CpuFaceDetector(cfg)
