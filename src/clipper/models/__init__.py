"""
Data models for clipper pipeline.
"""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict

# M9a — M9 QC-dashboard contracts (docs/spec/m9.md m9-1…m9-11). Defined in
# their own module (pure pydantic, no circular imports) and re-exported
# from `clipper.models` alongside everything else.
from .m9_models import CaptionOverrides as CaptionOverrides  # noqa: F401
from .m9_models import FontEntry as FontEntry  # noqa: F401
from .m9_models import FontInventory as FontInventory  # noqa: F401
from .m9_models import JobOverrides as JobOverrides  # noqa: F401
from .m9_models import LayoutOverrides as LayoutOverrides  # noqa: F401
from .m9_models import QcUndoSnapshot as QcUndoSnapshot  # noqa: F401
from .m9_models import RenderHistory as RenderHistory  # noqa: F401
from .m9_models import RenderVersion as RenderVersion  # noqa: F401
from .m9_models import ResolvedCaption as ResolvedCaption  # noqa: F401
from .m9_models import ResolvedLayout as ResolvedLayout  # noqa: F401
from .m9_models import StylePreset as StylePreset  # noqa: F401

# M11 — URL-source contract (docs/spec/m11.md m11-8).
from .m11_models import DownloadedSource as DownloadedSource  # noqa: F401

# UR-1 (subject-track card 2026-12-14) — subject-selection contracts
# (docs/spec/cards/subject-track-2026-12-14.md, D-UR-1/5/6/7 + D-ST-4).
# Own module (m9_models pattern): pure pydantic, no circular imports.
from .subject_models import CandidateTrack as CandidateTrack  # noqa: F401
from .subject_models import DegradedSpan as DegradedSpan  # noqa: F401
from .subject_models import Detection as Detection  # noqa: F401
from .subject_models import SubjectFocus as SubjectFocus  # noqa: F401
from .subject_models import SubjectPrompt as SubjectPrompt  # noqa: F401
from .subject_models import SubjectSelection as SubjectSelection  # noqa: F401
from .subject_models import TargetSegment as TargetSegment  # noqa: F401


# Basic data structures
class Word(BaseModel):
    start: float
    end: float
    text: str
    prob: float

class Sentence(BaseModel):
    start: float
    end: float
    text: str
    word_idx: tuple[int, int]

class Shot(BaseModel):
    start: float
    end: float

class FaceTrack(BaseModel):
    track_id: int
    boxes: list[tuple[float, float, float, float, float]]  # t, x, y, w, h normalized
    persistence: float
    corner_affinity: Literal["tl", "tr", "bl", "br"] | None

class TrackSummary(BaseModel):
    """Summary of face tracks for one clip (M6c tracking pure logic).

    Not a persisted artifact (no `schema_version`); computed in memory
    by `clipper.tracking.summarize` from the per-clip face tracks.
    `dominant_persistence` (M6f) is the dominant track's persistence
    (0.0 for the empty case).
    """
    dominant_track_id: int | None
    persistent_track_ids: list[int]
    facecam_candidate_track_ids: list[int]
    side_by_side_pair: tuple[int, int] | None
    dominant_persistence: float = 0.0

class Layout(StrEnum):
    center_crop = "center_crop"
    face_track = "face_track"
    face_follow = "face_follow"  # M6f — zoom crop that follows a (weaker) face
    split_screen = "split_screen"
    facecam = "facecam"

class FormatPreset(StrEnum):
    """Output format preset (Q4, quickclip card 2026-12-09).

    Additive contract: every pre-Q4 clip/job reads back ``tiktok`` —
    the exact pre-Q4 behaviour (1080x1920, 9:16 crop geometry).
    """

    tiktok = "tiktok"          # 9:16 portrait — 1080x1920 (the default)
    landscape = "landscape"    # 16:9 — 1920x1080
    square = "square"          # 1:1 — 1080x1080
    portrait45 = "portrait45"  # 4:5 portrait — 1080x1350 (S4a, D4 —
    # additive member; the Q4 additive-default pattern holds, everything
    # pre-portrait45 reads back tiktok. D-S4a-1: the allowed-format
    # vocabulary is DERIVED from this enum at every validation site.)

    @property
    def dims(self) -> tuple[int, int]:
        """(width, height) of the mezzanine/final output."""
        return _FORMAT_DIMS[self]

    @property
    def rational(self) -> tuple[int, int]:
        """Exact integer (w, h) aspect cell for crop-window math."""
        return _FORMAT_RATIONAL[self]

    @property
    def aspect(self) -> float:
        """w/h as a float (math helpers that need a ratio)."""
        w, h = self.rational
        return w / h

_FORMAT_DIMS: dict[FormatPreset, tuple[int, int]] = {
    FormatPreset.tiktok: (1080, 1920),
    FormatPreset.landscape: (1920, 1080),
    FormatPreset.square: (1080, 1080),
    FormatPreset.portrait45: (1080, 1350),
}
_FORMAT_RATIONAL: dict[FormatPreset, tuple[int, int]] = {
    FormatPreset.tiktok: (9, 16),
    FormatPreset.landscape: (16, 9),
    FormatPreset.square: (1, 1),
    FormatPreset.portrait45: (4, 5),
}

class CropKey(BaseModel):
    t: float
    x: int
    y: int
    w: int
    h: int


class ManualCropWindow(BaseModel):
    """One human-authored crop window (manual-crop card G1, D-MC-2).

    `extra="forbid"` (M9 pattern). Times are CLIP-RELATIVE seconds;
    the center is in NORMALIZED 0..1 source-relative units (D-MC-1) —
    resolution-independent. Window w/h are NOT stored: they derive from
    the clip's format (the same `_FORMAT_RATIONAL` cell the AI path
    uses). Validation (sorted / disjoint / in-bounds / center range)
    lives in the pure `clipper.manualcrop` module — one copy, concrete
    messages, `ManualCropError`.
    """

    model_config = ConfigDict(extra="forbid")

    start_s: float
    end_s: float
    center_x: float
    center_y: float


class ManualCrop(BaseModel):
    """Human override of the AI crop geometry (manual-crop card G1).

    An ORDERED list of windows (D-MC-2): a window overrides the AI crop
    over its time range; GAPS fall back to the AI path; OVERLAPS are a
    hard commit error, never silently resolved. `windows == []` is
    zero-is-valid — same semantics as the field being absent.
    Additive with default: pre-G1 `clip_plans.json` rows read back
    `ClipPlan.manual_crop is None`; `ClipPlansArtifact.schema_version`
    stays 1 (M9 additive-override precedent).
    """

    model_config = ConfigDict(extra="forbid")

    windows: list[ManualCropWindow]


class ResolvedManualCrop(BaseModel):
    """Result of `overrides.resolve_manual_crop` (G2, manual-crop card
    §G2 lane verdict 1): the CLIP-layer resolution of the crop-geometry
    source, m9-9 pattern.

    `manual=True` ONLY when the clip carries a non-empty window list;
    unset/empty is the SAME semantic state (AI wins, zero-is-valid).
    `sources` follows the m9-9 provenance shape with the TWO layers that
    can actually win — `manual_crop` is a CLIP-only field by contract
    (no config/preset/job layer exists for it). Resolution never
    validates: window validation lives in the pure
    `clipper.manualcrop.validate_manual_crop` (merge/commit time)."""

    manual: bool
    windows: list[ManualCropWindow]
    sources: dict[str, Literal["clip", "ai"]]

# Pipeline artifacts - M1 contracts
class IngestRecord(BaseModel):
    job_id: str
    source_path: str
    content_hash: str
    client: str
    niche: str
    schema_version: int = 1

class ProbeResult(BaseModel):
    duration_s: float
    width: int
    height: int
    fps: float
    vcodec: str
    acodec: str | None
    has_audio: bool
    size_bytes: int
    schema_version: int = 1

class ProxyInfo(BaseModel):
    width: int
    height: int
    fps: float
    path: str
    schema_version: int = 1

class AudioInfo(BaseModel):
    sample_rate: int
    channels: int
    duration_s: float
    path: str
    schema_version: int = 1

# Pipeline stages - M0 contracts
class Candidate(BaseModel):
    cand_id: str
    start: float
    end: float
    sentence_range: tuple[int, int]
    cheap_score: float

class ScoredClip(BaseModel):
    cand_id: str
    hook: int
    payoff: int
    self_contained: int
    emotion: int
    clarity: int
    suggested_in: float
    suggested_out: float
    reject_reason: str | None = None

class ClipPlan(BaseModel):
    clip_id: str
    job_id: str
    start: float
    end: float
    layout: Layout
    crop_path: list[CropKey]
    weighted_score: float
    title: str
    # SX-6 (hookline removal, 2026-12-16, D-SX6-1): the hookline feature is
    # GONE. Additive-removal — the field STAYS optional (None default) so
    # every pre-SX-6 clip_plans.json row still parses; new plans always
    # carry None. ClipPlansArtifact.schema_version stays 1.
    hook_overlay: str | None = None
    description: str
    hashtags: list[str]
    status: Literal[
        "pending_qc", "approved", "rejected", "rendered", "exported"
    ] = "pending_qc"
    # M9 (docs/spec/m9.md m9-1, m9-2, m9-4, m9-8, m9-9) — additive optional
    # fields, defaults preserve current behaviour. NO existing field is
    # renamed or removed; ClipPlansArtifact.schema_version stays 1.
    caption_overrides: CaptionOverrides | None = None
    layout_overrides: LayoutOverrides | None = None
    manual_start: float | None = None
    manual_end: float | None = None
    forced: bool = False
    force_reason: str | None = None
    style_id: str | None = None
    # Q4 (quickclip card 2026-12-09): output format. Additive WITH
    # DEFAULT — pre-Q4 clips read back tiktok (the old behaviour).
    # A format change dirties the LAYOUT render pass (dirty_set).
    format: FormatPreset = FormatPreset.tiktok
    # G1 (manual-crop card 2026-12-13): human-authored crop windows.
    # Additive WITH DEFAULT — unset (None / empty windows) = the AI crop
    # path stands and the render is byte-identical (pinned). Merged per
    # KEY by the pure `clipper.manualcrop.merge_manual_path`; the
    # CLIP-layer resolution + "manual_crop" dirty token are G2.
    manual_crop: ManualCrop | None = None
    # UR-1 (subject-track card 2026-12-14, D-UR-5): the user's subject
    # selection (track-id queue / prompt). Additive WITH DEFAULT — unset
    # (None / empty track_ids and no prompt) = today's automatic
    # behaviour byte-identical (pinned). Consumed by the pure
    # `clipper.subjects.resolve_targets` (wiring lands in a later lane).
    selection: SubjectSelection | None = None

class Job(BaseModel):
    job_id: str
    source_path: str
    client: str
    niche: str
    state: Literal["queued", "running", "awaiting_qc", "done", "failed"]
    stages: dict[str, str]
    # Q3 (quickclip card 2026-12-09): pipeline mode. Additive WITH
    # DEFAULT — every pre-Q3 job/contract consumer reads back "smart",
    # so this is backward compatible by construction.
    mode: Literal["smart", "quick"] = "smart"
    # Caption choice recorded at creation (Q3). True = burn in (the
    # pre-Q3 behaviour); the render stage strips captions when False.
    captions: bool = True
    # Q4 (quickclip card): job-level output-format default. New plans
    # inherit it; the settings tab can change it per job.
    format: FormatPreset = FormatPreset.tiktok


# Re-export artifacts (defined in *_artifacts.py, which import the base
# classes above, so these must stay at the end of the module)
from .analysis_artifacts import EnergyArtifact as EnergyArtifact  # noqa: E402
from .analysis_artifacts import EnergyWindow as EnergyWindow  # noqa: E402
from .analysis_artifacts import ShotsArtifact as ShotsArtifact  # noqa: E402
from .analysis_artifacts import SilenceArtifact as SilenceArtifact  # noqa: E402
from .analysis_artifacts import SilenceRegion as SilenceRegion  # noqa: E402
from .candidate_artifacts import CandidatesArtifact as CandidatesArtifact  # noqa: E402
from .gpu import GpuInfo as GpuInfo  # noqa: E402
from .gpu import GpuProcess as GpuProcess  # noqa: E402
from .gpu import GpuSnapshot as GpuSnapshot  # noqa: E402
from .posting_artifacts import PostingOverrides as PostingOverrides  # noqa: E402

# M10a (docs/spec/m10.md m10-10): posting contracts — `posting_artifacts`
# is standalone (imports nothing from this package), so no circularity;
# kept in the re-export block for pattern parity with the other
# `*_artifacts` modules above.
from .posting_artifacts import PostPayload as PostPayload  # noqa: E402
from .posting_artifacts import PostPlatform as PostPlatform  # noqa: E402
from .posting_artifacts import PostPrivacy as PostPrivacy  # noqa: E402
from .posting_artifacts import PostRecord as PostRecord  # noqa: E402
from .posting_artifacts import PostResult as PostResult  # noqa: E402
from .posting_artifacts import PostState as PostState  # noqa: E402
from .render_artifacts import ClipAudioInfo as ClipAudioInfo  # noqa: E402
from .render_artifacts import MezzanineInfo as MezzanineInfo  # noqa: E402
from .render_artifacts import RenderArtifact as RenderArtifact  # noqa: E402
from .scoring_artifacts import CandidateContext as CandidateContext  # noqa: E402
from .scoring_artifacts import ScoresArtifact as ScoresArtifact  # noqa: E402
from .scoring_artifacts import ScoringBatch as ScoringBatch  # noqa: E402
from .scoring_artifacts import ScoringResponse as ScoringResponse  # noqa: E402
from .selection_artifacts import ClipDecision as ClipDecision  # noqa: E402
from .selection_artifacts import ClipMetadata as ClipMetadata  # noqa: E402
from .selection_artifacts import ClipPlansArtifact as ClipPlansArtifact  # noqa: E402
from .selection_artifacts import MetadataResponse as MetadataResponse  # noqa: E402
from .selection_artifacts import SelectionArtifact as SelectionArtifact  # noqa: E402
from .transcript_artifacts import SentencesArtifact as SentencesArtifact  # noqa: E402
from .transcript_artifacts import WordsArtifact as WordsArtifact  # noqa: E402
from .vision_artifacts import ClipLayoutArtifact as ClipLayoutArtifact  # noqa: E402
from .vision_artifacts import FaceDetection as FaceDetection  # noqa: E402
from .vision_artifacts import RegionTrack as RegionTrack  # noqa: E402
from .vision_artifacts import VisionSegmentInfo as VisionSegmentInfo  # noqa: E402
from .worker_artifacts import JobReport as JobReport  # noqa: E402
from .worker_artifacts import StageReport as StageReport  # noqa: E402

# M9-12 (docs/spec/m9.md): resolve the `RenderVersion.plan_snapshot`
# forward reference once `ClipPlan` exists in THIS module — `m9_models.py`
# is imported above and cannot import `ClipPlan` at runtime (circular),
# so its `TYPE_CHECKING`-only import leaves the annotation deferred until
# this explicit rebuild (keeps `RenderVersion` fully usable for
# validation/dumping; old entries stay valid with the field ABSENT).
# m9-13 (M9g, 2026-12-03): `QcUndoSnapshot.clips` uses the SAME deferred
# resolution — rebuilt here next to `RenderVersion`.
RenderVersion.model_rebuild(_types_namespace={"ClipPlan": ClipPlan})
QcUndoSnapshot.model_rebuild(_types_namespace={"ClipPlan": ClipPlan})
