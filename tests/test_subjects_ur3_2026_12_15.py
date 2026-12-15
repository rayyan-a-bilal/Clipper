"""UR-3 (subject-track card 2026-12-14) — association upgrade pins.

Lane verdicts (recorded BEFORE code, card §UR-3 lane verdicts):
  1. NEW pure `tracking.associate_subjects` consumes UR-1 `Detection`
     rows; the face path `associate` stays byte-unchanged.
  2. Two-stage matching: high-conf first; low-conf ONLY recovers
     unmatched tracks (never creates one).
  3. Constant-velocity prediction (EMA) against the shifted last box,
     shift capped at the M6g `BRIDGE_MAX_CENTROID_DIST` bar.
  4. Class coherence: matches require equal `class_label`.
  5. `max_gap_frames` default 5 (vs the face path's 3).
  6. Return shape = `CandidateTrack` rows, thumbnail=None.
  7. Writer = pure `subjects.attach_candidates` (new artifact, input
     never mutated, candidates sorted by track_id).
  8. Fast-motion synthetic suite: crossing subjects, fast translation,
     brief occlusion, leave-and-return.

CPU-only, synthetic — no detector, no model, no GPU (lane rule).
"""
from __future__ import annotations

import pytest

from clipper.models import (
    CandidateTrack,
    ClipLayoutArtifact,
    Detection,
    FaceDetection,
    Layout,
)
from clipper.subjects import attach_candidates
from clipper.tracking import associate, associate_subjects

# --- helpers ---------------------------------------------------------------


def det(
    frame: int,
    cx: float,
    cy: float = 0.5,
    w: float = 0.1,
    h: float = 0.1,
    conf: float = 0.9,
    label: str = "person",
    t: float | None = None,
) -> Detection:
    return Detection(
        t=frame * 0.1 if t is None else t,
        box=(cx - w / 2.0, cy - h / 2.0, w, h),
        conf=conf,
        class_label=label,
        source="yolo",
    )


def face(frame: int, cx: float, w: float = 0.1, h: float = 0.1) -> FaceDetection:
    return FaceDetection(
        t=frame * 0.1, x=cx - w / 2.0, y=0.5 - h / 2.0, w=w, h=h, score=0.9
    )


def minimal_artifact() -> ClipLayoutArtifact:
    return ClipLayoutArtifact(
        schema_version=1,
        clip_id="clip01",
        layout=Layout.center_crop,
        source_width=1920,
        source_height=1080,
        native_fps=30.0,
        tracks=[],
        face_track_count=0,
        detector="yunet-cpu",
        layout_source="auto",
    )


# --- 1/6: shape + zero-is-valid --------------------------------------------


def test_empty_input_returns_empty() -> None:
    assert associate_subjects([]) == []
    assert associate_subjects([[], []]) == []


def test_static_single_subject_shape() -> None:
    frames = [[det(f, 0.5)] for f in range(5)]
    tracks = associate_subjects(frames)
    assert len(tracks) == 1
    tr = tracks[0]
    assert isinstance(tr, CandidateTrack)
    assert tr.track_id == 0
    assert tr.class_label == "person"
    assert len(tr.boxes) == 5
    assert tr.thumbnail is None  # honest: thumbnail files are UR-4a's lane
    # (t, x, y, w, h) shape, normalized
    for t, x, _y, w, _h in tr.boxes:
        assert 0.0 <= x <= 1.0 and 0.0 <= w <= 1.0
        assert isinstance(t, float)


def test_two_subjects_ids_in_first_appearance_order() -> None:
    frames: list[list[Detection]] = []
    for f in range(8):
        row = [det(f, 0.25)]
        if f >= 2:
            row.append(det(f, 0.75))
        frames.append(row)
    tracks = associate_subjects(frames)
    assert [tr.track_id for tr in tracks] == [0, 1]
    left, right = tracks
    assert all(b[1] + b[3] / 2.0 < 0.5 for b in left.boxes)
    assert all(b[1] + b[3] / 2.0 > 0.5 for b in right.boxes)
    assert len(left.boxes) == 8 and len(right.boxes) == 6


# --- 3/8: fast motion -------------------------------------------------------


def test_fast_translation_stays_one_track() -> None:
    # Motion (0.12/frame) EXCEEDS the box width (0.1): IoU-only matching
    # has zero overlap between consecutive frames and would split. The
    # velocity prediction (verdict 3) is what keeps this one track.
    frames = [[det(f, 0.1 + 0.12 * f)] for f in range(15)]
    tracks = associate_subjects(frames)
    assert len(tracks) == 1
    assert len(tracks[0].boxes) == 15
    cxs = [b[1] + b[3] / 2.0 for b in tracks[0].boxes]
    assert all(b > a for a, b in zip(cxs, cxs[1:], strict=False))


def test_fast_translation_face_path_splits_differential() -> None:
    # Differential pin: the FROZEN face path on the same synthetic motion
    # splits (proving the upgrade is real, not a rename).
    frames = [[face(f, 0.1 + 0.12 * f)] for f in range(15)]
    face_tracks = associate(frames)
    assert len(face_tracks) > 1


def test_crossing_subjects_ids_preserved() -> None:
    # Crossing trap: at the crossing frames, last-box greedy IoU matches
    # the WRONG track (the other subject's last box has higher IoU than
    # one's own shifted box) and swaps ids. Verdict 3's prediction must
    # keep each id on its own trajectory.
    frames: list[list[Detection]] = []
    for f in range(12):
        frames.append(
            [det(f, 0.15 + 0.06 * f, w=0.15), det(f, 0.85 - 0.06 * f, w=0.15)]
        )
    tracks = associate_subjects(frames)
    assert len(tracks) == 2
    left_going_right, right_going_left = tracks
    assert left_going_right.track_id == 0
    assert len(left_going_right.boxes) == 12
    assert len(right_going_left.boxes) == 12
    cxs_r = [b[1] + b[3] / 2.0 for b in left_going_right.boxes]
    cxs_l = [b[1] + b[3] / 2.0 for b in right_going_left.boxes]
    # strictly increasing / strictly decreasing
    assert all(b > a for a, b in zip(cxs_r, cxs_r[1:], strict=False))
    assert all(b < a for a, b in zip(cxs_l, cxs_l[1:], strict=False))


# --- 5/8: gap tolerance -----------------------------------------------------


def test_brief_occlusion_same_id() -> None:
    frames: list[list[Detection]] = []
    for f in range(10):
        frames.append([] if f in (5, 6) else [det(f, 0.5)])
    tracks = associate_subjects(frames)
    assert len(tracks) == 1
    assert len(tracks[0].boxes) == 8


def test_leave_and_return_beyond_gap_is_new_track() -> None:
    frames: list[list[Detection]] = []
    for f in range(15):
        frames.append([] if 5 <= f <= 11 else [det(f, 0.5)])  # 7-frame absence
    tracks = associate_subjects(frames)
    assert len(tracks) == 2  # honest split — bridge_tracks rejoins >1 s later
    assert [tr.track_id for tr in tracks] == [0, 1]
    assert len(tracks[0].boxes) == 5 and len(tracks[1].boxes) == 3


def test_longer_gap_than_face_path_differential() -> None:
    # 4 unmatched frames: beyond the face path's max_gap_frames=3 (splits)
    # but within the subject default 5 (verdict 5 — one track).
    frames: list[list[Detection]] = []
    for f in range(9):
        frames.append([] if 4 <= f <= 7 else [det(f, 0.5)])
    tracks = associate_subjects(frames)
    assert len(tracks) == 1
    face_frames = [[face(f, 0.5)] if not (4 <= f <= 7) else [] for f in range(9)]
    assert len(associate(face_frames)) == 2


# --- 4: class coherence -----------------------------------------------------


def test_class_coherence_no_cross_class_absorption() -> None:
    frames: list[list[Detection]] = []
    for f in range(10):
        row = [det(f, 0.5, label="person")]
        if f >= 5:
            row.append(det(f, 0.52, label="dog"))  # overlapping the person box
        frames.append(row)
    tracks = associate_subjects(frames)
    assert len(tracks) == 2
    by_label = {tr.class_label: tr for tr in tracks}
    assert set(by_label) == {"person", "dog"}
    assert len(by_label["person"].boxes) == 10
    assert len(by_label["dog"].boxes) == 5
    assert by_label["dog"].track_id == 1  # first appearance order


# --- 2: two-stage matching --------------------------------------------------


def test_low_conf_recovers_unmatched_track() -> None:
    frames: list[list[Detection]] = []
    for f in range(5):
        frames.append([det(f, 0.3)])
    # Stage A: the far high-conf det has no track (creates one); the track
    # at 0.3 is recovered by stage B's low-conf det (verdict 2).
    frames.append([det(5, 0.9, conf=0.9), det(5, 0.3, conf=0.35)])
    tracks = associate_subjects(frames)
    assert len(tracks) == 2
    by_id = {tr.track_id: tr for tr in tracks}
    assert len(by_id[0].boxes) == 6  # recovered — low-conf box appended
    assert len(by_id[1].boxes) == 1  # the new far high-conf track


def test_low_conf_never_creates_track() -> None:
    frames: list[list[Detection]] = []
    for f in range(4):
        frames.append([det(f, 0.3)])
    frames.append([det(4, 0.9, conf=0.2)])  # low conf, far from the track
    frames.append([det(5, 0.3)])  # the subject returns
    tracks = associate_subjects(frames)
    assert len(tracks) == 1  # the 0.2 detection created NOTHING
    assert len(tracks[0].boxes) == 5


def test_low_conf_only_frames_produce_no_tracks() -> None:
    frames = [[det(0, 0.5, conf=0.2)], [det(1, 0.5, conf=0.25)]]
    assert associate_subjects(frames) == []


# --- determinism ------------------------------------------------------------


def test_deterministic_output() -> None:
    frames: list[list[Detection]] = []
    for f in range(10):
        frames.append([det(f, 0.2 + 0.03 * f), det(f, 0.8 - 0.02 * f, label="dog")])
    first = associate_subjects(frames)
    second = associate_subjects(frames)
    assert first == second


# --- 7: the D-UR-7 writer ---------------------------------------------------


def test_attach_candidates_new_artifact_input_unmutated() -> None:
    artifact = minimal_artifact()
    c2 = CandidateTrack(
        track_id=2, class_label="dog", boxes=[(0.0, 0.1, 0.1, 0.2, 0.2)]
    )
    c1 = CandidateTrack(
        track_id=1, class_label="person", boxes=[(0.0, 0.5, 0.2, 0.3, 0.3)]
    )
    result = attach_candidates(artifact, [c2, c1])
    assert result is not artifact
    assert artifact.candidates is None  # input NEVER mutated
    assert result.candidates is not None
    assert [c.track_id for c in result.candidates] == [1, 2]  # sorted by track_id


def test_attach_candidates_round_trip_revalidates() -> None:
    frames = [[det(f, 0.4, label="person"), det(f, 0.7, label="dog")] for f in range(6)]
    candidates = associate_subjects(frames)
    artifact = attach_candidates(minimal_artifact(), candidates)
    reloaded = ClipLayoutArtifact.model_validate_json(artifact.model_dump_json())
    assert reloaded.candidates == candidates
    assert reloaded.schema_version == 1


def test_pipeline_end_to_end_pure() -> None:
    # detections -> association -> writer -> artifact revalidation, in ONE
    # pure pass (the producer wiring that calls this lives in UR-4a).
    frames: list[list[Detection]] = []
    for f in range(12):
        frames.append(
            [det(f, 0.15 + 0.06 * f, w=0.15), det(f, 0.85 - 0.06 * f, w=0.15)]
        )
    candidates = associate_subjects(frames)
    artifact = attach_candidates(minimal_artifact(), candidates)
    reloaded = ClipLayoutArtifact.model_validate_json(artifact.model_dump_json())
    assert len(reloaded.candidates or []) == 2
    assert all(len(c.boxes) == 12 for c in reloaded.candidates or [])
    assert all(c.thumbnail is None for c in reloaded.candidates or [])


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
