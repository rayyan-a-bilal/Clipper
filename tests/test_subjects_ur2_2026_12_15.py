"""UR-2 (subject-track card 2026-12-14) — universal detection adapter pins.

RED-FIRST: pure `clipper.yolodetect` (COCO_CLASS_NAMES, decode_yolo,
letterbox geometry, yolo_detections, unify_detections) + NEW
`clipper.adapters.subjects` (SubjectDetectorError, SubjectDetector
protocol, YoloOnnxDetector CPU-default / cuda:0 opt-in,
FixtureSubjectDetector, get_subject_detector) + `SubjectsConfig`
(`subjects:` section) + the install_models.sh YOLO checksum pin.
Card §UR-2 lane verdicts 1–7. CPU-only — no model file, no GPU, no
network: the synthetic-tensor pins exercise the REAL decode path; the
real-model proof was run manually before the checksum pin (card
verdict 1) and is not part of the suite.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from clipper.models import Detection, FaceDetection

REPO = Path(__file__).resolve().parents[1]


def _face(t=0.0, x=0.1, y=0.1, w=0.2, h=0.2, score=0.9) -> FaceDetection:
    return FaceDetection(t=t, x=x, y=y, w=w, h=h, score=score)


def _yolo_obj(label="dog", conf=0.8, box=(0.5, 0.5, 0.1, 0.1), t=0.0) -> Detection:
    return Detection(t=t, box=box, conf=conf, class_label=label, source="yolo")


# ---------------------------------------------------------------------------
# pure yolodetect — synthetic-tensor decode (verdict 1/2)
# ---------------------------------------------------------------------------

NC = 80
ANCHORS = 8400


def _synth_output(hot: dict[int, tuple[float, float, float, float, int, float]]):
    """(1, 84, ANCHORS) with the given anchors lit.

    `hot` maps anchor index -> (cx, cy, w, h, class_idx, score).
    """
    out = np.zeros((1, 4 + NC, ANCHORS), dtype=np.float32)
    for idx, (cx, cy, w, h, cls, score) in hot.items():
        out[0, 0, idx] = cx
        out[0, 1, idx] = cy
        out[0, 2, idx] = w
        out[0, 3, idx] = h
        out[0, 4 + cls, idx] = score
    return out


class TestDecodeYolo:
    def test_known_anchors_decode(self):
        from clipper.yolodetect import decode_yolo

        out = _synth_output({
            10: (320.0, 320.0, 100.0, 200.0, 0, 0.9),   # person, cx/cy box
            20: (100.0, 100.0, 40.0, 40.0, 16, 0.4),   # dog
        })
        rows = decode_yolo(out, score_threshold=0.3)
        assert len(rows) == 2
        # anchor order preserved (10 before 20), xyxy pixels, labels, conf
        assert rows[0][4] == "person"
        assert abs(rows[0][0] - 270.0) < 1e-4  # x1 = cx - w/2
        assert abs(rows[0][1] - 220.0) < 1e-4
        assert abs(rows[0][2] - 370.0) < 1e-4
        assert abs(rows[0][3] - 420.0) < 1e-4
        assert abs(rows[0][5] - 0.9) < 1e-4
        assert rows[1][4] == "dog"

    def test_score_threshold_filters(self):
        from clipper.yolodetect import decode_yolo

        out = _synth_output({5: (320.0, 320.0, 50.0, 50.0, 0, 0.1)})
        assert decode_yolo(out, score_threshold=0.3) == []
        assert len(decode_yolo(out, score_threshold=0.05)) == 1

    def test_transposed_layout_accepted(self):
        from clipper.yolodetect import decode_yolo

        out = _synth_output({7: (100.0, 100.0, 20.0, 20.0, 1, 0.8)})
        rows = decode_yolo(out[0].T, score_threshold=0.3)  # (N, 4+nc)
        assert len(rows) == 1 and rows[0][4] == "bicycle"

    def test_wrong_channel_count_raises(self):
        from clipper.yolodetect import decode_yolo

        bad = np.zeros((1, 10, ANCHORS), dtype=np.float32)
        with pytest.raises(ValueError, match="channel"):
            decode_yolo(bad)

    def test_all_below_threshold_is_empty_success(self):
        from clipper.yolodetect import decode_yolo

        out = _synth_output({3: (10.0, 10.0, 5.0, 5.0, 0, 0.01)})
        assert decode_yolo(out, score_threshold=0.3) == []

    def test_coco_vocabulary_is_80_and_frozen(self):
        from clipper.yolodetect import COCO_CLASS_NAMES

        assert len(COCO_CLASS_NAMES) == 80
        assert COCO_CLASS_NAMES[0] == "person"
        assert COCO_CLASS_NAMES[16] == "dog"


class TestLetterbox:
    def test_params_fit_square_right_bottom_pad(self):
        from clipper.yolodetect import letterbox_params

        scale, pad_x, pad_y = letterbox_params(1920, 1080, 640)
        assert abs(scale - 640.0 / 1920.0) < 1e-9
        assert pad_x == 0.0
        assert abs(pad_y - (640.0 - 1080.0 * scale) / 2.0) < 1e-9

    def test_unletterbox_roundtrip(self):
        from clipper.yolodetect import letterbox_params, unletterbox_box

        scale, pad_x, pad_y = letterbox_params(1920, 1080, 640)
        # box in letterboxed input pixels -> source pixels
        src = unletterbox_box((100.0, 200.0, 300.0, 400.0), scale, pad_x, pad_y)
        assert abs(src[0] - (100.0 - pad_x) / scale) < 1e-6
        assert abs(src[1] - (200.0 - pad_y) / scale) < 1e-6
        assert abs(src[2] - (300.0 - pad_x) / scale) < 1e-6
        assert abs(src[3] - (400.0 - pad_y) / scale) < 1e-6


class TestYoloDetections:
    def test_full_mapping_normalized_source_relative(self):
        from clipper.yolodetect import yolo_detections

        # 1280x720 source -> letterboxed 640x640: scale=0.5, pad_y=140.
        # Hot anchor covering the whole letterbox area center at person 0.9.
        out = _synth_output({1: (320.0, 320.0, 320.0, 360.0, 0, 0.9)})
        dets = yolo_detections(out, 1280, 720, score_threshold=0.3)
        assert len(dets) == 1
        d = dets[0]
        assert isinstance(d, Detection)
        assert d.source == "yolo"
        assert d.class_label == "person"
        assert d.conf == pytest.approx(0.9)
        # unletterboxed source px: x1=(320-160)/0.5=320, y1=(320-180-140)/0.5=0
        # x2=(320+160)/0.5=960, y2=(320+180-140)/0.5=720 -> normalized
        x, y, w, h = d.box
        assert x == pytest.approx(320.0 / 1280.0, abs=1e-6)
        assert y == pytest.approx(0.0, abs=1e-6)
        assert w == pytest.approx((960.0 - 320.0) / 1280.0, abs=1e-6)
        assert h == pytest.approx(1.0, abs=1e-6)

    def test_duplicate_boxes_suppressed_by_nms(self):
        from clipper.yolodetect import yolo_detections

        out = _synth_output({
            1: (320.0, 320.0, 100.0, 100.0, 0, 0.9),
            2: (325.0, 322.0, 100.0, 100.0, 0, 0.8),  # same box, NMS away
        })
        dets = yolo_detections(out, 1280, 720, score_threshold=0.3,
                               iou_threshold=0.5)
        assert len(dets) == 1
        assert dets[0].conf == pytest.approx(0.9)

    def test_empty_frame_is_empty_success(self):
        from clipper.yolodetect import yolo_detections

        out = np.zeros((1, 4 + NC, ANCHORS), dtype=np.float32)
        assert yolo_detections(out, 1280, 720) == []


class TestUnifyDetections:
    def test_face_wins_near_duplicate(self):
        from clipper.yolodetect import unify_detections

        faces = [_face(x=0.5, y=0.5, w=0.1, h=0.1, score=0.7)]
        objs = [_yolo_obj(label="person", conf=0.6, box=(0.51, 0.51, 0.1, 0.1))]
        out = unify_detections(faces, objs)
        assert len(out) == 1
        assert out[0].source == "yunet" and out[0].class_label == "face"
        assert out[0].conf == pytest.approx(0.7)

    def test_low_iou_body_box_and_face_coexist(self):
        from clipper.yolodetect import unify_detections

        faces = [_face(x=0.5, y=0.2, w=0.08, h=0.08)]
        # full-body person box: low IoU with the face box -> kept
        objs = [_yolo_obj(label="person", conf=0.6, box=(0.45, 0.15, 0.2, 0.6))]
        out = unify_detections(faces, objs)
        assert len(out) == 2
        assert {d.source for d in out} == {"yunet", "yolo"}

    def test_non_face_objects_pass_through_without_faces(self):
        from clipper.yolodetect import unify_detections

        objs = [_yolo_obj(label="dog"), _yolo_obj(label="car")]
        out = unify_detections([], objs)
        assert [d.class_label for d in out] == ["dog", "car"]

    def test_faces_then_objects_order(self):
        from clipper.yolodetect import unify_detections

        faces = [_face(x=0.0, y=0.0), _face(x=0.9, y=0.9)]
        objs = [_yolo_obj(label="dog", box=(0.4, 0.4, 0.1, 0.1))]
        out = unify_detections(faces, objs)
        assert len(out) == 3
        assert out[0].source == out[1].source == "yunet"
        assert out[2].source == "yolo"

    def test_zero_is_valid(self):
        from clipper.yolodetect import unify_detections

        assert unify_detections([], []) == []

    def test_detection_fields_from_face(self):
        from clipper.yolodetect import unify_detections

        out = unify_detections([_face(t=2.5, x=0.2, y=0.3, w=0.1, h=0.1,
                                      score=0.55)], [])
        assert len(out) == 1
        d = out[0]
        assert d.t == 2.5 and d.conf == 0.55
        assert d.box == pytest.approx((0.2, 0.3, 0.1, 0.1))


# ---------------------------------------------------------------------------
# config (verdict 6)
# ---------------------------------------------------------------------------

class TestSubjectsConfig:
    def test_defaults(self):
        from clipper.config import SubjectsConfig

        c = SubjectsConfig()
        assert c.model_path == "data/models/yolo11n.onnx"
        assert c.device == "cpu"
        assert c.score_threshold == 0.3
        assert c.iou_threshold == 0.5
        assert c.det_size == 640

    def test_config_has_subjects_section(self):
        from clipper.config import Config

        assert Config().subjects.model_path == "data/models/yolo11n.onnx"

    def test_yaml_has_subjects_block(self):
        text = (REPO / "config.yaml").read_text()
        assert "\nsubjects:" in text
        assert "yolo11n.onnx" in text


# ---------------------------------------------------------------------------
# adapters (verdict 4) — error paths + fixture; no model, no GPU
# ---------------------------------------------------------------------------

class TestYoloAdapterErrors:
    def _cfg(self, **kw):
        from clipper.config import Config

        cfg = Config()
        cfg.subjects.model_path = str(REPO / "data/models/__missing_yolo.onnx")
        for k, v in kw.items():
            setattr(cfg.subjects, k, v)
        return cfg

    def test_missing_model_names_installer(self):
        from clipper.adapters.subjects import (
            SubjectDetectorError,
            YoloOnnxDetector,
        )

        with pytest.raises(SubjectDetectorError, match="install_models.sh"):
            YoloOnnxDetector(self._cfg())

    def test_factory_default_cpu_reaches_detector(self):
        from clipper.adapters.subjects import (
            SubjectDetectorError,
            get_subject_detector,
        )

        with pytest.raises(SubjectDetectorError):
            get_subject_detector(self._cfg())

    def test_bad_device_string_raises(self):
        from clipper.adapters.subjects import (
            SubjectDetectorError,
            parse_subject_device,
        )

        with pytest.raises(SubjectDetectorError):
            parse_subject_device("cuda")  # missing index
        with pytest.raises(SubjectDetectorError):
            parse_subject_device("mps:0")  # not cuda/cpu


class TestFixtureSubjectDetector:
    def test_canned_rows_and_call_recording(self):
        from clipper.adapters.subjects import FixtureSubjectDetector

        rows = [_yolo_obj(label="dog", conf=0.8, box=(0.5, 0.5, 0.1, 0.1), t=0.0)]
        det = FixtureSubjectDetector({0: [d.model_dump() for d in rows]}, fps=30.0)
        out = det.detect(np.zeros((8, 8, 3), dtype=np.uint8), t=0.0)
        assert len(out) == 1 and out[0].class_label == "dog"
        assert det.calls == [(0, 0.0)]
        # returns copies, never the canned object
        out[0].conf = 0.0
        again = det.detect(np.zeros((8, 8, 3), dtype=np.uint8), t=0.0)
        assert again[0].conf == pytest.approx(0.8)

    def test_unconfigured_frame_is_empty_success(self):
        from clipper.adapters.subjects import FixtureSubjectDetector

        det = FixtureSubjectDetector()
        assert det.detect(np.zeros((8, 8, 3), dtype=np.uint8), t=0.0) == []

    def test_name(self):
        from clipper.adapters.subjects import FixtureSubjectDetector

        assert FixtureSubjectDetector().name() == "fixture-subject-detector"


# ---------------------------------------------------------------------------
# installer (verdict 1) — source-text pins (the script is MANUAL, never run
# by tests; the pin proves the URL + checksum verification exist)
# ---------------------------------------------------------------------------

class TestInstallerPin:
    def test_yolo_section_with_checksum(self):
        text = (REPO / "scripts/install_models.sh").read_text()
        assert "yolo11n.onnx" in text
        assert (
            "634279b40c07c6391472c51ad45b81ebc48706a9a1fe72dd3396322acd0c053b"
            in text
        )
        assert "ultralytics/assets/releases/download/v8.4.0/" in text
        # checksum verification is a real function, not a comment
        assert "sha256sum" in text or "shasum" in text
