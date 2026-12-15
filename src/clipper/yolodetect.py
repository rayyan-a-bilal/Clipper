"""
YOLO decode + unified subject-detection mapping
(subject-track card 2026-12-14, UR-2).

PURE functions: no I/O, no cv2, no onnxruntime import, no model files.
Unit-testable on CPU with synthetic tensors (the `facedec.py` pattern —
the YuNet-specific module stays untouched).

Model contract (verified against REAL ORT CPU inference BEFORE the
checksum pin, card §UR-2 verdict 1): the official Ultralytics YOLO11
ONNX exports (`ultralytics/assets` release v8.4.0, `yolo11n.onnx`):

- input `images`: NCHW float32 (1, 3, det, det), RGB, 0..1,
  LETTERBOXED — the frame is scaled to fit a square and CENTERED on a
  gray (114) canvas;
- output `output0`: (1, 4 + 80, 8400) — rows 0..3 are the box
  cx, cy, w, h in INPUT-IMAGE pixels; rows 4..83 are the 80 COCO class
  sigmoid scores (already 0..1, no softmax).

Per-anchor decode: conf = max class score, label = argmax class, box
converted cx/cy/w/h -> x1/y1/x2/y2. NMS reuses `facedec.nms` (the
existing deterministic greedy NMS — reuse-before-write, codegen rule 2).
"""
from __future__ import annotations

import numpy as np

from . import facedec
from .models import Detection, FaceDetection

# Frozen COCO-80 vocabulary (Ultralytics YOLO11 default heads), in class
# index order. Card §UR-2 verdict 2.
COCO_CLASS_NAMES: tuple[str, ...] = (
    "person", "bicycle", "car", "motorcycle", "airplane", "bus", "train",
    "truck", "boat", "traffic light", "fire hydrant", "stop sign",
    "parking meter", "bench", "bird", "cat", "dog", "horse", "sheep",
    "cow", "elephant", "bear", "zebra", "giraffe", "backpack", "umbrella",
    "handbag", "tie", "suitcase", "frisbee", "skis", "snowboard",
    "sports ball", "kite", "baseball bat", "baseball glove", "skateboard",
    "surfboard", "tennis racket", "bottle", "wine glass", "cup", "fork",
    "knife", "spoon", "bowl", "banana", "apple", "sandwich", "orange",
    "broccoli", "carrot", "hot dog", "pizza", "donut", "cake", "chair",
    "couch", "potted plant", "bed", "dining table", "toilet", "tv",
    "laptop", "mouse", "remote", "keyboard", "cell phone", "microwave",
    "oven", "toaster", "sink", "refrigerator", "book", "clock", "vase",
    "scissors", "teddy bear", "hair drier", "toothbrush",
)


def _as_anchor_matrix(output, expected_channels: int) -> np.ndarray:
    """Coerce (1, C, N) / (N, C) model output to float32 (N, C) rows.

    Raises ValueError when the channel count does not match
    `expected_channels` (a wrong-model / wrong-head bug — fail loudly).
    """
    if output is None:
        raise ValueError(
            f"decode_yolo: expected (1, {expected_channels}, N) or "
            f"(N, {expected_channels}), got None"
        )
    arr = np.asarray(output)
    shape = tuple(int(s) for s in arr.shape)
    if len(shape) == 3 and shape[0] == 1:
        arr = arr[0]
        shape = shape[1:]
    if len(shape) != 2:
        raise ValueError(
            f"decode_yolo: expected (1, {expected_channels}, N) or "
            f"(N, {expected_channels}), got shape {shape}"
        )
    outer, inner = shape
    if inner == expected_channels:
        return np.ascontiguousarray(arr, dtype=np.float32)
    if outer == expected_channels:
        return np.ascontiguousarray(arr.T, dtype=np.float32)
    raise ValueError(
        f"decode_yolo: expected {expected_channels} channels (4 box + "
        f"class scores), got {shape} — the model output has "
        f"{inner if inner != expected_channels else outer} channels, "
        "which matches neither layout"
    )


def decode_yolo(
    output,
    *,
    class_names: tuple[str, ...] = COCO_CLASS_NAMES,
    score_threshold: float = 0.3,
    input_w: int = 640,
    input_h: int = 640,
) -> list[tuple[float, float, float, float, str, float]]:
    """Decode a YOLO detection head into score-filtered raw detections.

    Args:
        output: (1, 4+C, N) or (N, 4+C) — rows 0..3 = cx, cy, w, h in
            INPUT-IMAGE pixels; the remaining C channels are per-class
            sigmoid scores.
        class_names: label vocabulary (index-aligned with the class
            channels); COCO_CLASS_NAMES by default.
        score_threshold: keep anchors with max class score >= threshold.
        input_w / input_h: the model INPUT size (where the pixels live;
            with letterboxing this is the square det size).

    Returns:
        list of ``(x1, y1, x2, y2, class_label, conf)`` in INPUT-IMAGE
        pixels (clamped to the input extent, degenerate boxes dropped),
        in deterministic anchor order.
    """
    arr = _as_anchor_matrix(output, 4 + len(class_names))
    if len(arr) == 0:
        return []
    class_scores = arr[:, 4:]
    confs = class_scores.max(axis=1)
    labels = class_scores.argmax(axis=1)
    keep = np.nonzero(confs >= float(score_threshold))[0]
    if keep.size == 0:
        return []
    confs, labels = confs[keep], labels[keep]
    cx, cy, w, h = arr[keep, 0], arr[keep, 1], arr[keep, 2], arr[keep, 3]
    x1 = np.clip(cx - w / 2.0, 0.0, float(input_w))
    y1 = np.clip(cy - h / 2.0, 0.0, float(input_h))
    x2 = np.clip(cx + w / 2.0, 0.0, float(input_w))
    y2 = np.clip(cy + h / 2.0, 0.0, float(input_h))
    ok = (x2 > x1) & (y2 > y1)
    keep, x1, y1, x2, y2 = keep[ok], x1[ok], y1[ok], x2[ok], y2[ok]
    confs, labels = confs[ok], labels[ok]
    return [
        (
            float(x1[i]), float(y1[i]), float(x2[i]), float(y2[i]),
            class_names[int(labels[i])], float(confs[i]),
        )
        for i in range(len(keep))
    ]


def letterbox_params(
    src_w: int, src_h: int, det_size: int
) -> tuple[float, float, float]:
    """Scale + CENTER-pad offsets for fitting a frame into a det_size square.

    Returns ``(scale, pad_x, pad_y)`` where the resized frame occupies
    ``(pad_x, pad_y) .. (pad_x + src_w*scale, pad_y + src_h*scale)`` of
    the square canvas (the Ultralytics letterbox convention: the image
    is centered, the pad is gray 114).
    """
    src_w = float(src_w)
    src_h = float(src_h)
    if src_w <= 0.0 or src_h <= 0.0 or det_size <= 0:
        raise ValueError(
            f"letterbox_params: bad geometry src={src_w}x{src_h} "
            f"det_size={det_size}"
        )
    scale = float(det_size) / max(src_w, src_h)
    pad_x = (float(det_size) - src_w * scale) / 2.0
    pad_y = (float(det_size) - src_h * scale) / 2.0
    return scale, pad_x, pad_y


def unletterbox_box(
    box: tuple[float, float, float, float],
    scale: float,
    pad_x: float,
    pad_y: float,
) -> tuple[float, float, float, float]:
    """Map an (x1, y1, x2, y2) box from letterboxed INPUT pixels back to
    SOURCE-frame pixels (exact inverse of the center-pad letterbox)."""
    x1, y1, x2, y2 = (float(v) for v in box[:4])
    return (
        (x1 - pad_x) / scale,
        (y1 - pad_y) / scale,
        (x2 - pad_x) / scale,
        (y2 - pad_y) / scale,
    )


def yolo_detections(
    output,
    frame_w: int,
    frame_h: int,
    *,
    t: float = 0.0,
    class_names: tuple[str, ...] = COCO_CLASS_NAMES,
    score_threshold: float = 0.3,
    iou_threshold: float = 0.5,
    det_size: int = 640,
) -> list[Detection]:
    """Full per-frame mapping: decode -> unletterbox -> NMS -> normalize.

    Boxes come back NORMALIZED 0..1 relative to the SOURCE frame
    (`frame_w` x `frame_h`), score DESC (the `facedec.nms` order),
    `source="yolo"`. Zero detections is a VALID success (`[]`).
    """
    scale, pad_x, pad_y = letterbox_params(frame_w, frame_h, det_size)
    rows = decode_yolo(
        output,
        class_names=class_names,
        score_threshold=score_threshold,
        input_w=det_size,
        input_h=det_size,
    )
    if not rows:
        return []
    src_boxes = [unletterbox_box(r[:4], scale, pad_x, pad_y) for r in rows]
    scores = [r[5] for r in rows]
    kept = facedec.nms(
        [b[:4] for b in src_boxes], scores, nms_threshold=float(iou_threshold)
    )
    detections: list[Detection] = []
    for idx in kept:
        x, y, w, h = facedec.normalize_box(src_boxes[idx], frame_w, frame_h)
        detections.append(
            Detection(
                t=float(t),
                box=(x, y, w, h),
                conf=scores[idx],
                class_label=rows[idx][4],
                source="yolo",
            )
        )
    return detections


def _xywh_to_xyxy(
    box: tuple[float, float, float, float],
) -> tuple[float, float, float, float]:
    x, y, w, h = (float(v) for v in box[:4])
    return (x, y, x + w, y + h)


def _box_iou_xyxy(a: tuple, b: tuple) -> float:
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    iw, ih = max(0.0, ix2 - ix1), max(0.0, iy2 - iy1)
    inter = iw * ih
    if inter <= 0.0:
        return 0.0
    aa = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
    ab = max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
    union = aa + ab - inter
    return inter / union if union > 0.0 else 0.0


def unify_detections(
    faces: list[FaceDetection],
    objects: list[Detection],
    *,
    duplicate_iou: float = 0.3,
) -> list[Detection]:
    """Unified D-UR-1 mapping: YuNet faces ∪ YOLO objects (card §UR-2
    verdict 3 — "face class wins ties").

    A `FaceDetection` maps to `Detection(source="yunet",
    class_label="face", conf=score)`. A YOLO object whose box has IoU
    >= `duplicate_iou` with ANY face box is DROPPED as a near-duplicate
    (a YuNet face box vs a full-body person box have low IoU, so both
    may coexist as distinct candidates). Output order: faces (input
    order) then surviving objects (input order). Empty inputs -> `[]`
    (zero-is-valid).
    """
    unified: list[Detection] = [
        Detection(
            t=float(f.t),
            box=(float(f.x), float(f.y), float(f.w), float(f.h)),
            conf=float(f.score),
            class_label="face",
            source="yunet",
        )
        for f in faces
    ]
    face_boxes = [(f.x, f.y, f.x + f.w, f.y + f.h) for f in faces]
    for obj in objects:
        obj_box = _xywh_to_xyxy(obj.box)
        if any(_box_iou_xyxy(obj_box, fb) >= float(duplicate_iou) for fb in face_boxes):
            continue
        unified.append(obj)
    return unified
