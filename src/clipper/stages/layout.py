"""
M6e layout stage (docs/spec/m6.md) — per-clip layout + crop path.

``layout`` stage (per-clip face pipeline; ALL I/O via adapters ONLY):

- required per-job artifacts (every input is ``schema_version == 1``; a
  clean ``StageError`` names the missing artifact AND the milestone/script
  that produces it):
    * ``clip_plans.json`` — M5C-5 ``clip_plans`` stage (``scripts/select_job.py``)
    * ``probe.json``      — M1 ingest stage       (``python -m clipper ingest``)
    * ``shots.json``      — M3b analysis stage    (``scripts/analyze_job.py``)
- for each DRAFT ClipPlan (or only ``clip_id`` when given) under
  ``data/jobs/<job_id>/clips/<clip_id>/``:
    1. ``vision.make_segment(...)`` → ``vision.mp4`` (960x540, no pad,
       fps = ``select_vision_fps(native_fps, cfg.faces.vision_fps_cap)``).
    2. decode EVERY frame (``frame_reader`` or the default lazy-cv2 reader)
       and run ``detector.detect(frame, t)`` per frame (``t`` =
       clip-relative seconds, ``t = frame_index / fps``).
    3. ``tracking.associate`` → ``bridge_tracks`` (M6g) → ``FaceTrack``
       list; ``tracking.summarize`` → ``TrackSummary`` (all pure, M6c/M6g).
    4. ``forced_layout`` (``layout_source="manual"``) or
       ``layouts.decide_layout(summary, w, h)`` (``layout_source="auto"``).
    5. ``layouts.build_tracks(..., tracks)`` — the M6d 8-arg form
       (``tracks`` REQUIRED as last parameter per the M6d judgment note).
    6. write ``layout.json`` (``ClipLayoutArtifact``, canonical
       ``model_dump_json(indent=2)`` + newline); update the ClipPlan's
       ``layout`` + ``crop_path`` (``main`` track keys — the ``top`` track
       for ``split_screen``) leaving ALL other fields intact.
- rewrites ``clip_plans.json`` (in full, in order) and upserts the updated
  ``clips`` rows.
- skip rule: DB stage state == ``done`` AND ALL scoped per-clip
  ``layout.json`` files exist and validate (``ClipLayoutArtifact``,
  ``schema_version == 1``).
- job goes ``queued -> running -> queued`` on success; on failure the stage
  + job are marked ``failed`` and a clean ``StageError`` is raised.
- ``detector.close()`` is ALWAYS called in ``finally`` (success AND failure).
- ZERO plans is a VALID success — no vision/detector work at all (the
  detector is never invoked, only closed).
"""

import json
import logging
import time
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from ..adapters.faces import GpuFaceDetectionError
from ..adapters.vision import select_vision_fps
from ..config import Config
from ..layouts import build_tracks, decide_layout
from ..models import (
    ClipLayoutArtifact,
    ClipPlan,
    ClipPlansArtifact,
    FaceDetection,
    FormatPreset,
    Layout,
    ProbeResult,
    ShotsArtifact,
    VisionSegmentInfo,
)
from ..overrides import resolve_manual_crop
from ..subjects import attach_candidates
from ..tracking import associate, associate_subjects, bridge_tracks, summarize
from ..yolodetect import unify_detections
from . import StageError
from .analyze import (
    _finish_stage,
    _now,
    _set_job_state,
    _start_stage,
)

logger = logging.getLogger("clipper.stages.layout")

_SCHEMA_VERSION = 1
_STAGE_NAME = "layout"
_SEGMENT_NAME = "vision.mp4"
_MANIFEST_NAME = "vision.manifest.json"  # M6h freshness cache (docs/spec/m6.md)
_LAYOUT_FILE = "layout.json"


def _source_stat(path: str) -> dict | None:
    """(size_bytes, mtime_ns) of the source video — the cache's freshness
    probe. Stat-based by decision (M6h-1): content-hashing a video per clip
    would cost more than the re-cut it saves."""
    try:
        st = Path(path).stat()
    except OSError:
        return None
    return {"path": str(path), "size_bytes": st.st_size, "mtime_ns": st.st_mtime_ns}


def _cached_segment(
    clip_dir: Path,
    source_path: str,
    start: float,
    end: float,
    fps: float,
    width: int,
    height: int,
    clip_id: str,
) -> VisionSegmentInfo | None:
    """M6h (docs/spec/m6.md): return the cached ``VisionSegmentInfo`` when
    ``vision.mp4`` + a matching ``vision.manifest.json`` exist, else None
    (caller re-cuts). ANY mismatch — params, source stat, missing/corrupt
    manifest, missing file — is a cache MISS: invalidation is deliberately
    conservative; a wrong hit would detect faces on the wrong frames."""
    segment_path = clip_dir / _SEGMENT_NAME
    manifest_path = clip_dir / _MANIFEST_NAME
    if not segment_path.is_file() or not manifest_path.is_file():
        return None
    try:
        m = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    want = {
        "schema_version": _SCHEMA_VERSION,
        "clip_id": clip_id,
        "source": _source_stat(source_path),
        "start": start,
        "end": end,
        "fps": fps,
        "width": width,
        "height": height,
    }
    for k, v in want.items():
        if m.get(k) != v:
            return None
    try:
        return VisionSegmentInfo(
            clip_id=clip_id,
            path=str(segment_path),
            width=int(m["width"]),
            height=int(m["height"]),
            fps=float(m["fps"]),
            frame_count=int(m["frame_count"]),
            source_start=float(m["start"]),
            source_end=float(m["end"]),
        )
    except (KeyError, TypeError, ValueError):
        return None


def _write_manifest(
    clip_dir: Path, segment: VisionSegmentInfo, source_path: str
) -> None:
    """Persist the freshness manifest after a successful re-cut (best effort:
    a cache-write failure must never fail the stage — the next run just
    re-cuts)."""
    payload = {
        "schema_version": _SCHEMA_VERSION,
        "clip_id": segment.clip_id,
        "source": _source_stat(source_path),
        "start": segment.source_start,
        "end": segment.source_end,
        "fps": segment.fps,
        "width": segment.width,
        "height": segment.height,
        "frame_count": segment.frame_count,
    }
    try:
        (clip_dir / _MANIFEST_NAME).write_text(
            json.dumps(payload, indent=2) + "\n", encoding="utf-8"
        )
    except OSError as e:  # pragma: no cover — defensive
        logger.warning(
            "vision manifest write failed (%s) — cache disabled for this clip", e
        )

# A frame reader yields ``(frame_bgr, t)`` for EVERY frame of the segment
# (``t`` = clip-relative seconds). The default implementation decodes with a
# LAZILY imported cv2 ``VideoCapture``; tests inject a fake reader instead
# (CPU-only, zero GPU/ffmpeg — M6e judgment note in docs/spec/m6.md).
FrameReader = Callable[[str, float], Iterator[tuple[object, float]]]

_REQUIRED_INPUTS = (
    (
        "clip_plans.json",
        ClipPlansArtifact,
        "produced by the M5C-5 clip_plans stage (scripts/select_job.py)",
    ),
    (
        "probe.json",
        ProbeResult,
        "produced by the M1 ingest stage (python -m clipper ingest)",
    ),
    (
        "shots.json",
        ShotsArtifact,
        "produced by the M3b analysis stage (scripts/analyze_job.py)",
    ),
)


def default_frame_reader(path: str, fps: float) -> Iterator[tuple[object, float]]:
    """Decode EVERY frame of the vision segment (lazy cv2 import).

    Yields ``(frame_bgr, t)`` with ``t`` = frame index / ``fps``
    (clip-relative seconds). Tests never call this.
    """
    import cv2  # lazy import — keeps the module import light + tests CPU-only

    capture = cv2.VideoCapture(path)
    if not capture.isOpened():
        capture.release()
        raise StageError(f"Cannot open vision segment for decode: {path}")
    if fps <= 0.0:
        fps = 30.0  # defensive; make_segment always reports a positive fps
    try:
        index = 0
        while True:
            ok, frame = capture.read()
            if not ok or frame is None:
                break
            yield frame, index / fps
            index += 1
    finally:
        capture.release()


def _load_inputs(
    job_dir: Path,
) -> tuple[ClipPlansArtifact, ProbeResult, ShotsArtifact]:
    """Load + schema-validate the ``layout`` inputs (clean ``StageError``
    naming the missing/offending artifact AND its producer milestone)."""
    payload: dict[str, object] = {}
    for name, model, hint in _REQUIRED_INPUTS:
        path = job_dir / name
        if not path.exists():
            raise StageError(
                f"Missing required input {path} — {hint}; run that stage first"
            )
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            raise StageError(f"Failed to read {name}: {e}") from e

        version = data.get("schema_version") if isinstance(data, dict) else None
        if version != _SCHEMA_VERSION:
            raise StageError(
                f"{name} has schema_version={version!r} "
                f"(expected {_SCHEMA_VERSION}) — {hint}"
            )
        try:
            payload[name] = model.model_validate(data)
        except Exception as e:
            raise StageError(f"{name} is not a valid artifact: {e}") from e
    return (  # type: ignore[return-value]
        payload["clip_plans.json"],
        payload["probe.json"],
        payload["shots.json"],
    )


def _write_artifact(path: Path, artifact) -> None:
    """Canonical artifact form: ``model_dump_json(indent=2)`` + newline."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(artifact.model_dump_json(indent=2) + "\n")
    except OSError as e:
        raise StageError(f"Failed to write artifact {path}: {e}") from e


def _clip_record(job_dir: Path, clip_id: str) -> dict:
    """Per-clip summary record read back from a VALID ``layout.json``."""
    path = job_dir / "clips" / clip_id / _LAYOUT_FILE
    artifact = ClipLayoutArtifact.model_validate_json(
        path.read_text(encoding="utf-8")
    )
    role = _crop_role(artifact.layout)
    crop = next((rt for rt in artifact.tracks if rt.role == role), None)
    return {
        "clip_id": clip_id,
        "layout": artifact.layout.value,
        "face_track_count": artifact.face_track_count,
        "detector": artifact.detector,
        "keyframe_count": len(crop.keys) if crop else 0,
        "layout_source": artifact.layout_source,
        "elapsed_seconds": None,
    }


def _stage_state(conn, job_id: str) -> str | None:
    row = conn.execute(
        "SELECT state FROM stages WHERE job_id = ? AND name = ?",
        (job_id, _STAGE_NAME),
    ).fetchone()
    return row[0] if row else None


def _all_layouts_valid(
    job_dir: Path, scoped: list[tuple[str, str]]
) -> bool:
    """M6e skip rule: EVERY scoped clip has a valid ``layout.json``
    built for the clip's CURRENT format (Q4: a stale tiktok artifact
    for a landscape plan counts as invalid — the crop geometry would be
    wrong).``scoped`` is a list of (clip_id, format) pairs."""
    for clip_id, fmt in scoped:
        path = job_dir / "clips" / clip_id / _LAYOUT_FILE
        if not path.is_file():
            return False
        try:
            artifact = ClipLayoutArtifact.model_validate_json(
                path.read_text(encoding="utf-8")
            )
        except Exception:
            return False
        if artifact.schema_version != _SCHEMA_VERSION:
            return False
        if artifact.clip_id != clip_id:
            return False
        if artifact.format != fmt:
            return False
    return True


def _crop_role(layout: Layout) -> str:
    """The track whose keys become ``ClipPlan.crop_path`` (M6e card):
    ``main`` for every layout EXCEPT split_screen (there ``top``)."""
    return "top" if layout is Layout.split_screen else "main"


def _shot_boundaries_in_window(
    shots: list, start: float, end: float,
) -> list[float]:
    """Shot boundaries clipped to the clip window, CLIP-RELATIVE
    (``build_tracks`` expects boundaries in ``(0, duration_s)``)."""
    return sorted(
        {round(s.start - start, 6) for s in shots if start < s.start < end}
    )


def _fallback_cpu_detector(cfg: Config):
    """CF-6 / M6i-2 (docs/spec/m6.md): the CPU fallback detector used when
    the GPU path dies mid-run (the ``8ee5`` cuDNN class). A module-level
    seam so tests inject a fake — the factory contract itself is the
    sanctioned explicit CPU path (``get_face_detector(cfg, cpu=True)``,
    decision 9 as amended by M6i-1: LOUD job-path fallback only)."""
    from ..adapters.faces import get_face_detector

    return get_face_detector(cfg, cpu=True)


def _process_clip(
    plan: ClipPlan,
    job_dir: Path,
    cfg: Config,
    probe: ProbeResult,
    shots: list,
    source_path: str,
    vision,
    detector,
    forced_layout: Layout | None,
    frame_reader: FrameReader | None,
    subject_detector=None,
) -> tuple[ClipPlan, dict]:
    """One clip: segment → detect every frame → tracks → layout → artifact."""
    started = time.monotonic()
    clip_dir = job_dir / "clips" / plan.clip_id
    clip_dir.mkdir(parents=True, exist_ok=True)

    fps = select_vision_fps(probe.fps, cfg.faces.vision_fps_cap)
    # M6h freshness cache: skip the NVDEC/NVENC re-cut when the existing
    # vision.mp4 was produced from the SAME source+window+params (knob-only
    # re-layouts no longer pay the segment pass; docs/spec/m6.md M6h-1).
    segment = _cached_segment(
        clip_dir, source_path, plan.start, plan.end, fps,
        int(cfg.faces.vision_width), int(cfg.faces.vision_height),
        plan.clip_id,
    )
    if segment is None:
        segment = vision.make_segment(
            source_path,
            str(clip_dir / _SEGMENT_NAME),
            plan.start,
            plan.end,
            fps,
            int(cfg.faces.vision_width),
            int(cfg.faces.vision_height),
            clip_id=plan.clip_id,
        )
        _write_manifest(clip_dir, segment, source_path)

    reader = frame_reader if frame_reader is not None else default_frame_reader
    # UR-4a verdict 6: the SUBJECT detector is an ADDITIVE per-frame pass
    # — the FACE path below stays byte-unchanged (the G2 regression bar).

    def _detect_all(det):
        """ONE full decode+detect pass over the segment (the mid-run
        fallback redoes the WHOLE clip from frame 0 — CF-6/M6i-2)."""
        rows: list[list[FaceDetection]] = []
        unified: list | None = (
            [] if subject_detector is not None else None
        )
        for frame, t in reader(segment.path, segment.fps):
            face_dets = list(det.detect(frame, t))
            rows.append(face_dets)
            if subject_detector is not None:
                object_dets = list(subject_detector.detect(frame, t))
                unified.append(unify_detections(face_dets, object_dets))
        return rows, unified

    gpu_fallback = False
    try:
        detections_by_frame, unified_by_frame = _detect_all(detector)
        detector_name = detector.name()
    except GpuFaceDetectionError as gpu_err:
        # CF-6 / M6i-2: the 8ee5 shape — a cuDNN-class death inside the
        # GPU session. ONE loud WARNING, then the clip's detection is
        # redone FROM FRAME 0 on the CPU fallback detector.
        logger.warning(
            "%s: GPU face detection FAILED mid-run (%s) — redoing this "
            "clip's detection on the CPU fallback (loud, honest: "
            "layout.json records gpu_fallback=true).",
            plan.clip_id, gpu_err,
        )
        fallback = _fallback_cpu_detector(cfg)
        try:
            detector_name = fallback.name()
            (
                detections_by_frame,
                unified_by_frame,
            ) = _detect_all(fallback)
        except Exception as cpu_err:
            # BOTH paths dead — fail loud naming both (never a mystery).
            raise StageError(
                f"{plan.clip_id}: face detection failed on BOTH paths — "
                f"GPU: {gpu_err}; CPU fallback: {cpu_err}"
            ) from cpu_err
        finally:
            try:
                fallback.close()
            except Exception:  # noqa: BLE001 — close is best-effort
                pass
        gpu_fallback = True

    tracks = bridge_tracks(associate(detections_by_frame))  # M6g
    summary = summarize(
        tracks, len(detections_by_frame), segment.width, segment.height
    )
    if forced_layout is not None:
        layout = forced_layout
    else:
        layout = decide_layout(
            summary,
            probe.width,
            probe.height,
            face_follow_enabled=bool(cfg.faces.face_follow_enabled),
            follow_persistence_min=float(cfg.faces.follow_persistence_min),
        )

    # Q4 (quickclip card): format-aware crop geometry. The multi-region
    # band layouts (split_screen / facecam) are designed for 9:16 — for
    # any other format they degrade to the best single-window layout
    # (the render adapter would otherwise have no role tracks to stack).
    fmt = getattr(plan, "format", None) or FormatPreset.tiktok
    if fmt != FormatPreset.tiktok and layout in (
        Layout.split_screen, Layout.facecam,
    ):
        layout = (
            Layout.face_track
            if summary.dominant_track_id is not None
            else Layout.center_crop
        )

    region_tracks = build_tracks(
        layout,
        summary,
        probe.width,
        probe.height,
        probe.fps,
        plan.end - plan.start,
        _shot_boundaries_in_window(shots, plan.start, plan.end),
        tracks,
        aspect=fmt.rational,
    )
    role = _crop_role(layout)
    crop = next((rt for rt in region_tracks if rt.role == role), None)
    if crop is None:
        raise StageError(
            f"{plan.clip_id}: layout {layout.value!r} produced no "
            f"'{role}' track for crop_path"
        )
    updated_plan = plan.model_copy(
        update={"layout": layout, "crop_path": list(crop.keys)}
    )

    artifact = ClipLayoutArtifact(
        schema_version=_SCHEMA_VERSION,
        clip_id=plan.clip_id,
        layout=layout,
        source_width=probe.width,
        source_height=probe.height,
        native_fps=probe.fps,
        tracks=list(region_tracks),
        face_track_count=len(tracks),
        # CF-6 / M6i-1 honesty: the detector that ACTUALLY produced the
        # tracks (the CPU fallback name when the GPU path died).
        detector=detector_name,
        gpu_fallback=gpu_fallback,
        layout_source="manual" if forced_layout is not None else "auto",
        # Q4: record the format the geometry was built for (skip rule).
        format=fmt.value,
        # G3 (manual-crop card D-MC-5): honesty flag — the clip carried
        # manual_crop windows at layout time (the crop geometry may come
        # from a manual window downstream at render/rerender).
        manual_crop=resolve_manual_crop(plan).manual,
    )

    # UR-4a verdict 6/7: the SUBJECT candidate pass (additive — a None
    # detector leaves `candidates` None, the honest pre-UR-4a shape).
    # Detections unify with the face path (face wins ties), associate via
    # the UR-3 two-stage matcher, then a BOUNDED thumbnail pass writes
    # one JPEG per candidate (any failure → warn, thumbnail stays None;
    # thumbnails NEVER fail the stage).
    candidates: list | None = None
    if subject_detector is not None:
        candidates = associate_subjects(
            unified_by_frame,
            iou_threshold=float(cfg.subjects.iou_threshold),
        )
        if candidates:
            written = write_candidate_thumbnails(
                str(segment.path), candidates, clip_dir / "candidates"
            )
            if any(path is not None for path in written.values()):
                candidates = [
                    c.model_copy(
                        update={"thumbnail": f"candidates/{c.track_id}.jpg"}
                    )
                    if written.get(c.track_id) is not None
                    else c
                    for c in candidates
                ]
        artifact = attach_candidates(artifact, candidates)
    _write_artifact(clip_dir / _LAYOUT_FILE, artifact)

    record = {
        "clip_id": plan.clip_id,
        "layout": layout.value,
        "face_track_count": len(tracks),
        "detector": detector_name,
        "keyframe_count": len(crop.keys),
        "layout_source": artifact.layout_source,
        "elapsed_seconds": round(time.monotonic() - started, 3),
        # CF-6 / M6i-1: the honest degradation flag (False = the GPU
        # detector produced these tracks).
        "gpu_fallback": gpu_fallback,
        # UR-4a verdict 6: the honest candidate count (None = the
        # subject detector did not run for this clip).
        "candidate_count": (
            len(candidates) if candidates is not None else None
        ),
    }
    return updated_plan, record


def _upsert_clips(conn, job_id: str, plans: list[ClipPlan]) -> None:
    """Upsert one ``clips`` row per UPDATED plan (clip_id is the PK)."""
    now = _now()
    for p in plans:
        conn.execute(
            """
            INSERT INTO clips
                (clip_id, job_id, plan_json, status, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT(clip_id) DO UPDATE SET
                plan_json = excluded.plan_json,
                status = excluded.status,
                updated_at = excluded.updated_at
            """,
            (p.clip_id, job_id, p.model_dump_json(), p.status, now, now),
        )
    conn.commit()


def _resolve_subject_detector(cfg: Config, injected):
    """UR-4a verdict 6: the subject-detector resolution rule —

    - an INJECTED detector (tests, explicit callers) is used as-is;
    - ``None`` + the model file EXISTS → the real ``YoloOnnxDetector``
      (CPU default; ``cuda:<i>`` is the explicit opt-in);
    - ``None`` + NO model → ONE warning, ``None`` (candidates stay
      ``None`` — the D-ST-4 honest degrade; the model is NEVER
      auto-downloaded, `scripts/install_models.sh` owns the install).

    A construction failure (missing ORT etc.) degrades the same way —
    the subject pass is additive; it never fails the layout stage."""
    if injected is not None:
        return injected
    model_path = Path(cfg.subjects.model_path)
    if not model_path.is_file():
        logger.warning(
            "layout: subject detection SKIPPED — no model at %r "
            "(install it with `bash scripts/install_models.sh`); "
            "candidate tracks stay absent", cfg.subjects.model_path,
        )
        return None
    try:
        from ..adapters.subjects import get_subject_detector

        return get_subject_detector(cfg)
    except Exception as exc:  # noqa: BLE001 — degrade, never fail
        logger.warning(
            "layout: subject detector construction failed (%s) — "
            "candidate tracks stay absent", exc,
        )
        return None


def write_candidate_thumbnails(
    segment_path: str,
    candidates: list,
    out_dir: Path,
) -> dict:
    """UR-4a verdict 7: the BOUNDED thumbnail pass — ONE
    ``cv2.VideoCapture`` for ALL candidates, ONE seek + crop + JPEG
    write per track at a REPRESENTATIVE time of the track (the middle
    box — the persisted rows carry no per-box confidence, so the
    middle box is the honest representative; the card's "peak-conf"
    wording is amended in the loop plan).

    Returns ``{track_id: written_path_or_None}``. ANY failure (opening
    the segment, a failed seek/read, an unwritable output) is a warn +
    ``None`` for that track — thumbnails NEVER fail the stage, and the
    input candidates are NEVER mutated (the caller re-labels its own
    copy)."""
    written: dict = {c.track_id: None for c in candidates}
    if not candidates:
        return written
    cap = None
    try:
        import cv2

        cap = cv2.VideoCapture(str(segment_path))
        if not cap.isOpened():
            logger.warning(
                "candidate thumbnails skipped — cannot open %s", segment_path
            )
            return written
        for cand in candidates:
            try:
                if not cand.boxes:
                    continue
                # Representative time: the MIDDLE box of the track.
                box = cand.boxes[len(cand.boxes) // 2]
                t = float(box[0])
                if cap.get(cv2.CAP_PROP_FPS) or 0:
                    cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000.0)
                ok, frame = cap.read()
                if not ok or frame is None:
                    logger.warning(
                        "candidate thumbnail %s: frame at t=%.2fs unreadable",
                        cand.track_id, t,
                    )
                    continue
                fh, fw = frame.shape[:2]
                nx, ny, nw, nh = (float(v) for v in box[1:])
                pad_x, pad_y = nw * fw * 0.15, nh * fh * 0.15
                x0 = max(0, int(nx * fw - pad_x))
                y0 = max(0, int(ny * fh - pad_y))
                x1 = min(fw, int((nx + nw) * fw + pad_x))
                y1 = min(fh, int((ny + nh) * fh + pad_y))
                crop = frame[y0:y1, x0:x1]
                if crop.size == 0:
                    logger.warning(
                        "candidate thumbnail %s: empty crop",
                        cand.track_id,
                    )
                    continue
                out_dir.mkdir(parents=True, exist_ok=True)
                dst = out_dir / f"{cand.track_id}.jpg"
                if cv2.imwrite(str(dst), crop):
                    written[cand.track_id] = str(dst)
                else:
                    logger.warning(
                        "candidate thumbnail %s: cv2.imwrite failed (%s)",
                        cand.track_id, dst,
                    )
            except Exception as exc:  # noqa: BLE001 — never fails the stage
                logger.warning(
                    "candidate thumbnail %s failed: %s", cand.track_id, exc
                )
    except Exception as exc:  # noqa: BLE001 — cv2 missing etc.
        logger.warning("candidate thumbnails skipped: %s", exc)
    finally:
        if cap is not None:
            try:
                cap.release()
            except Exception:  # noqa: BLE001
                pass
    return written


def run_layout(
    job_id: str,
    cfg: Config,
    conn,
    vision,
    detector,
    clip_id: str | None = None,
    forced_layout: Layout | None = None,
    frame_reader: FrameReader | None = None,
    subject_detector=None,
) -> dict:
    """Run the ``layout`` stage for a job (M6e).

    Args:
        job_id: The job ID (must exist in the DB, with a ``clip_plans.json``
            from the M5C-5 stage).
        cfg: Configuration object (data_dir, faces.*).
        conn: sqlite3 connection over the clipper database.
        vision: A ``VisionAdapter`` (``FFmpegVisionAdapter`` in production,
            ``FixtureVisionAdapter`` in tests).
        detector: A ``FaceDetector`` (``YuNetOnnxDetector`` /
            ``Cv2CpuFaceDetector`` in production, ``FixtureFaceDetector`` in
            tests). ALWAYS closed in ``finally``.
        clip_id: Restrict the run to ONE clip (``None`` = all plans).
        forced_layout: Force a layout for all scoped clips
            (``layout_source="manual"``); ``None`` = auto decision.
        frame_reader: ``Callable[(path, fps) -> iterator[(frame, t)]``;
            ``None`` = default lazy-cv2 ``default_frame_reader``. Tests
            inject a fake reader (CPU-only; M6e judgment note).

    Returns:
        Summary dict: job_id, skipped, clips (per-clip records: clip_id,
        layout, face_track_count, detector, keyframe_count, layout_source,
        elapsed_seconds).

    Raises:
        StageError: Clean error on any failure (missing job/inputs, schema
            mismatch, decode/detection failure, write failure). The stage
            and job are marked failed; the detector is still closed.
    """
    row = conn.execute(
        "SELECT source_path FROM jobs WHERE job_id = ?", (job_id,)
    ).fetchone()
    if row is None:
        raise StageError(f"Job {job_id} not found in database")
    source_path = str(row[0] or "")

    job_dir = cfg.resolved_data_dir / "jobs" / job_id
    summary: dict = {"job_id": job_id, "skipped": False, "clips": []}
    try:
        plans_artifact, probe, shots = _load_inputs(job_dir)
        plans = plans_artifact.plans
        if clip_id is not None:
            scope = [p for p in plans if p.clip_id == clip_id]
            if not scope:
                raise StageError(
                    f"Clip {clip_id} not found in clip_plans.json "
                    f"for job {job_id}"
                )
        else:
            scope = list(plans)

        if (
            _stage_state(conn, job_id) == "done"
            and _all_layouts_valid(
                job_dir,
                [(p.clip_id, getattr(p, "format", "tiktok") or "tiktok")
                 for p in scope],
            )
        ):
            summary["skipped"] = True
            summary["clips"] = [
                _clip_record(job_dir, p.clip_id) for p in scope
            ]
            return summary

        if scope:
            # Job-state transitions are the WORKER's to own (pipeline runs
            # only). A per-clip invocation (`clip_id`, e.g. rerender
            # --relayout from the dashboard) must NOT flip the job's state
            # (awaiting_qc/queued/…) — the user's completed task must not
            # look "reset" by a clip-level action.
            if clip_id is None:
                _set_job_state(conn, job_id, "running")
            _start_stage(conn, job_id, _STAGE_NAME)
        else:
            # ZERO clips: VALID success with no detector work at all —
            # still mark the stage done so re-runs skip.
            _start_stage(conn, job_id, _STAGE_NAME)

        updates: dict[str, ClipPlan] = {}
        records: list[dict] = []
        # UR-4a verdict 6: resolve the SUBJECT detector once for the run
        # (injected / auto-from-cfg / honest-skip; see
        # `_resolve_subject_detector`).
        subject_detector = _resolve_subject_detector(cfg, subject_detector)
        # P2 (pipeline-speed-2026-12-10): clips are INDEPENDENT (each
        # writes its own clip dir), so run them concurrently when more
        # than one worker is configured. The detector (one ORT session)
        # is shared: onnxruntime documents InferenceSession.run as
        # thread-safe, and the decode/numpy work releases the GIL.
        # Records stay in SCOPE order (submitted in order, collected in
        # order) — artifact/DB semantics are unchanged.
        workers = max(1, int(getattr(cfg.faces, "layout_workers", 1)))
        if workers == 1 or len(scope) <= 1:
            for plan in scope:
                updated_plan, record = _process_clip(
                    plan, job_dir, cfg, probe, shots.shots,
                    source_path, vision, detector, forced_layout, frame_reader,
                    subject_detector,
                )
                updates[plan.clip_id] = updated_plan
                records.append(record)
        else:
            with ThreadPoolExecutor(
                max_workers=min(workers, len(scope))
            ) as pool:
                futures = [
                    (plan, pool.submit(
                        _process_clip,
                        plan, job_dir, cfg, probe, shots.shots,
                        source_path, vision, detector, forced_layout,
                        frame_reader, subject_detector,
                    ))
                    for plan in scope
                ]
                # Collect in submission order: the FIRST failure (in scope
                # order) propagates; `with` still joins the rest, and the
                # M6e detector.close() rule lives in this function's
                # finally block either way.
                for plan, fut in futures:
                    updated_plan, record = fut.result()
                    updates[plan.clip_id] = updated_plan
                    records.append(record)
        logger.info(
            "layout: %d clip(s) processed: %s",
            len(records),
            ", ".join(f"{r['clip_id']}={r['layout']}" for r in records),
        )

        if scope:
            new_plans = [updates.get(p.clip_id, p) for p in plans]
            _write_artifact(
                job_dir / "clip_plans.json",
                ClipPlansArtifact(
                    schema_version=_SCHEMA_VERSION, plans=new_plans
                ),
            )
            _upsert_clips(conn, job_id, list(updates.values()))

        _finish_stage(conn, job_id, _STAGE_NAME, str(job_dir / "clips"))
        if clip_id is None:  # per-clip runs never touch job state (see above)
            _set_job_state(conn, job_id, "queued")
        summary["clips"] = records
        return summary

    except Exception as e:
        clean = e if isinstance(e, StageError) else StageError(
            f"layout stage failed: {e}"
        )
        try:
            # Guarantee a stage row exists so the failure is recordable
            # (the error may have happened before _start_stage ran).
            _start_stage(conn, job_id, _STAGE_NAME)
        except Exception:
            pass
        try:
            _finish_stage(conn, job_id, _STAGE_NAME, error=str(clean))
        except Exception:
            pass
        if clip_id is None:
            # Per-clip failure must not drag the JOB to `failed` either —
            # the clip row/stage row carry it; the job keeps its state.
            try:
                _set_job_state(conn, job_id, "failed")
            except Exception:
                pass
        if clean is e:
            raise
        raise clean from e
    finally:
        # M6e card: detector.close() ALWAYS, on success AND on failure.
        try:
            detector.close()
        except Exception as close_error:
            logger.warning(
                "layout: detector.close() raised (ignored): %s", close_error
            )
        # UR-4a verdict 6: the same close discipline for the SUBJECT
        # detector (fixture detectors' close() is a no-op).
        if subject_detector is not None:
            try:
                subject_detector.close()
            except Exception as close_error:
                logger.warning(
                    "layout: subject_detector.close() raised (ignored): %s",
                    close_error,
                )


__all__ = [
    "FrameReader",
    "default_frame_reader",
    "run_layout",
    "write_candidate_thumbnails",
]
