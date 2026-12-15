"""Subject-track contracts (subject-track card 2026-12-14, UR-1).

D-UR-1 (unified Detection), D-UR-5 (selection channel), D-UR-6
(timeline), D-UR-7 (persisted candidates), D-ST-4 (honest degradation).
Pure pydantic — no I/O, no imports from the rest of the package (the
m9_models pattern: own module, re-exported from `clipper.models`).

Additive contract discipline: `ClipPlan.selection`,
`ClipLayoutArtifact.subject` and `ClipLayoutArtifact.candidates` all
default to None — pre-UR artifacts revalidate unchanged and
`schema_version` stays 1 everywhere.
"""
from typing import Literal

from pydantic import BaseModel, ConfigDict


class Detection(BaseModel):
    """One unified per-frame detection (D-UR-1 — contract-only in UR-1;
    the UR-2 detector adapters produce it).

    `box` is (x, y, w, h) NORMALIZED 0..1 source-relative (the
    `FaceDetection` convention); `t` is clip-relative seconds.
    `class_label` is the detector's vocabulary ("face", "dog", …);
    `source` names the producing detector ("yunet", "yolo", "csrt", …).
    Validation lives with the producer (manualcrop discipline) — no
    extra validators here.
    """

    model_config = ConfigDict(extra="forbid")

    t: float
    box: tuple[float, float, float, float]  # x, y, w, h normalized 0..1
    conf: float
    class_label: str
    source: str


class DegradedSpan(BaseModel):
    """One honest loss-evidence span (D-ST-4 — never silent).

    `reason` vocabulary (UR-1): "drift_forward" (the target had a
    coverage gap longer than the M6g loss bar and the crop extrapolated)
    / "no_detections" (no target present in the segment at all).
    """

    model_config = ConfigDict(extra="forbid")

    start_s: float
    end_s: float
    reason: str


class SubjectFocus(BaseModel):
    """What the subject lane followed for one clip (persisted on
    `ClipLayoutArtifact.subject`).

    `track_ids` is the followed/pinned queue (order = priority);
    `degraded` records every honest loss event (default [] — a clean
    run has none).
    """

    model_config = ConfigDict(extra="forbid")

    track_ids: list[int] = []
    degraded: list[DegradedSpan] = []


class SubjectPrompt(BaseModel):
    """A user click/rect pick at time `t` (D-UR-3 prompt mode).

    `box` is the clicked rect, normalized 0..1. UR-1 does NOT consume
    prompts (`resolve_targets` raises concretely, naming UR-3); UR-3
    replaces that with the propagation pass.
    """

    model_config = ConfigDict(extra="forbid")

    t: float
    box: tuple[float, float, float, float]  # x, y, w, h normalized 0..1


class SubjectSelection(BaseModel):
    """Per-clip user subject selection (D-UR-5 — additive on ClipPlan).

    `track_ids` is ORDERED — the list order IS the cut queue (priority).
    UNSET semantics (pinned): the field absent (None) or empty
    `track_ids` with no prompt ⇒ today's automatic behaviour
    byte-identical (the manualcrop "automatic default" pattern).
    """

    model_config = ConfigDict(extra="forbid")

    track_ids: list[int] = []
    prompt: SubjectPrompt | None = None


class CandidateTrack(BaseModel):
    """One persisted candidate subject track (D-UR-7 — the selection UI
    pins ids from this persisted set; no re-inference to browse).

    `boxes` is the `FaceTrack` shape (t, x, y, w, h normalized);
    `thumbnail` is a ref to the peak-confidence thumbnail (served by
    UR-4a; the writer ships in UR-3).
    """

    model_config = ConfigDict(extra="forbid")

    track_id: int
    class_label: str
    boxes: list[tuple[float, float, float, float, float]]  # t, x, y, w, h
    thumbnail: str | None = None


class TargetSegment(BaseModel):
    """One resolved timeline segment (pure in-memory — NOT a persisted
    artifact, no `schema_version`; the `TrackSummary` status).

    `target_track_ids` holds the queue-order ids PRESENT in the segment
    (the timeline is self-describing — "why did it cut there" is
    answerable from it); `[]` means the segment degrades at compile
    time. `mode`: "auto" (no selection — today's behaviour), "follow"
    (one pinned subject), "cut" (multi-subject queue).
    """

    model_config = ConfigDict(extra="forbid")

    start_s: float
    end_s: float
    target_track_ids: list[int] = []
    mode: Literal["auto", "follow", "cut"]
