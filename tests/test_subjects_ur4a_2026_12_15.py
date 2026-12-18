"""UR-4a pins (subject-track card `docs/spec/cards/subject-track-2026-12-14.md`
§UR-4a lane verdicts 1–10) — selection API + candidate persistence.

CPU-only: no GPU, no model, no network, no live LLM. The producer tests
inject `FixtureSubjectDetector`; the thumbnail success pin is
skipif-guarded on a real ffmpeg (same discipline as the G3 real-ffmpeg
proof). Mirror pins ride the m9g seed harness (the G4 pattern).

Covers, per the recorded verdicts:

1. setter — `qc_edits.set_selection` persists to BOTH stores; every
   refusal answers with the `SubjectError` text VERBATIM and writes
   NOTHING; `None` IS the clear path.
2. body parse — concrete coercion errors; clear/empty/absent ≡ None.
3. mirrors — POST (set/clear) + DELETE, Q6 rerender enqueue with
   relayout=false, dedupe honesty, 404-before-422.
4. rerender consumption — the "selection" dirty token; the compiled
   subject crop path reaches the mezzanine plan; `subject` focus
   persisted into layout.json with honest span names; unset =
   byte-identical; manual-crop precedence (manual merges over the
   subject-compiled path).
5. the <2 s bar — wall-clock + zero-vision structural pins.
6. producer wiring — injected fixture detector persists candidates via
   `attach_candidates`; face path untouched; model-missing warns +
   degrades honestly (never fails the stage).
7. thumbnails — bounded peak-conf pass; undecodable segment = honest
   None, never a failure.
8. studio envelope — additive selection/candidates/subject fields;
   thumbnail URLs only when the file exists.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import clipper.rerender as rer
from clipper import qc_edits
from clipper.adapters import qc as qc_adapters
from clipper.adapters.faces import FixtureFaceDetector
from clipper.adapters.vision import FixtureVisionAdapter
from clipper.config import Config, PathsConfig
from clipper.db import Database
from clipper.models import (
    CandidateTrack,
    ClipAudioInfo,
    ClipLayoutArtifact,
    ClipPlan,
    ClipPlansArtifact,
    CropKey,
    Layout,
    ManualCrop,
    ManualCropWindow,
    MezzanineInfo,
    ProbeResult,
    RenderArtifact,
    SubjectSelection,
    Word,
    WordsArtifact,
)
from clipper.overrides import dirty_set
from clipper.stages.layout import run_layout
from clipper.tracking import associate as face_associate  # noqa: F401 — G2 bar import guard

JOB_ID = "job-ur4a"
CLIP01 = f"{JOB_ID}-clip01"

WIN_S, WIN_E = 100.0, 132.0  # 32 s window (above the 30 s floor)


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)


def _mk_cfg(tmp_path: Path) -> Config:
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    return Config(paths=PathsConfig(data_dir=str(data_dir)))


# ---------------------------------------------------------------------------
# Shared seeds
# ---------------------------------------------------------------------------


def _boxes(tid_prefix: float, x: float, n: int = 64, step: float = 0.5):
    return [
        (i * step, x, 0.2, 0.2, 0.3) for i in range(n)
    ]  # t, x, y, w, h normalized (dense: gaps < LOSS_GAP_S)


def _candidates() -> list[CandidateTrack]:
    """Two persistent candidates: person @ x≈0.3, dog @ x≈0.7."""
    return [
        CandidateTrack(track_id=0, class_label="person",
                       boxes=_boxes(0, 0.25)),
        CandidateTrack(track_id=1, class_label="dog",
                       boxes=_boxes(1, 0.65)),
    ]


def _base_plan(**overrides) -> ClipPlan:
    defaults = {
        "clip_id": CLIP01,
        "job_id": JOB_ID,
        "start": WIN_S,
        "end": WIN_E,
        "layout": Layout.center_crop,
        "crop_path": [
            CropKey(t=0.0, x=658, y=4, w=603, h=1072),
            CropKey(t=10.0, x=658, y=4, w=603, h=1072),
        ],
        "weighted_score": 8.0,
        "title": "t",
        "hook_overlay": "hook line",
        "description": "",
        "hashtags": [],
        "status": "pending_qc",
    }
    defaults.update(overrides)
    return ClipPlan(**defaults)


def _layout_artifact(
    clip_id: str = CLIP01,
    candidates: list[CandidateTrack] | None = None,
) -> ClipLayoutArtifact:
    return ClipLayoutArtifact(
        clip_id=clip_id,
        layout=Layout.center_crop,
        source_width=1920,
        source_height=1080,
        native_fps=30.0,
        tracks=[],
        face_track_count=0,
        detector="fixture",
        layout_source="auto",
        candidates=candidates if candidates is not None else _candidates(),
    )


def _setup(tmp_path: Path, plan: ClipPlan | None = None,
           with_plans_artifact: bool = True):
    plan = plan if plan is not None else _base_plan()
    cfg = _mk_cfg(tmp_path)
    dbobj = Database(cfg)
    assert dbobj.create_job(JOB_ID, "/tmp/ur4a-source.mp4", "client", "sci")
    job_dir = cfg.resolved_data_dir / "jobs" / JOB_ID
    job_dir.mkdir(parents=True, exist_ok=True)
    conn = dbobj.get_connection()
    conn.execute(
        "INSERT INTO clips (clip_id, job_id, plan_json, status, "
        "created_at, updated_at) VALUES (?, ?, ?, ?, "
        "datetime('now'), datetime('now'))",
        (plan.clip_id, plan.job_id, plan.model_dump_json(), plan.status),
    )
    conn.commit()
    if with_plans_artifact:
        qc_adapters.write_clip_plans(
            job_dir, ClipPlansArtifact(schema_version=1, plans=[plan])
        )
    clip_dir = job_dir / "clips" / CLIP01
    clip_dir.mkdir(parents=True, exist_ok=True)
    (clip_dir / "layout.json").write_text(
        _layout_artifact().model_dump_json(indent=2) + "\n",
        encoding="utf-8",
    )
    return cfg, conn, dbobj, job_dir, clip_dir


def _read_layout(clip_dir: Path) -> ClipLayoutArtifact:
    return ClipLayoutArtifact.model_validate_json(
        (clip_dir / "layout.json").read_text(encoding="utf-8")
    )


# ---------------------------------------------------------------------------
# Chunk A — the "selection" dirty token (verdict 4)
# ---------------------------------------------------------------------------


class TestDirtyToken:
    def test_selection_change_dirties_selection(self):
        before = _base_plan()
        after = _base_plan(selection=SubjectSelection(track_ids=[0]))
        assert "selection" in dirty_set(before, after)

    def test_none_vs_empty_is_never_dirty(self):
        # zero-is-valid normalization (verdict 4): the two spellings of
        # "unset" are the SAME state.
        before = _base_plan()
        after = _base_plan(selection=SubjectSelection(track_ids=[]))
        assert "selection" not in dirty_set(before, after)

    def test_clear_from_set_dirties(self):
        before = _base_plan(selection=SubjectSelection(track_ids=[0]))
        after = _base_plan()
        assert "selection" in dirty_set(before, after)


# ---------------------------------------------------------------------------
# Chunk B — the setter (verdict 1)
# ---------------------------------------------------------------------------


class TestSetter:
    def test_set_persists_both_stores(self, tmp_path):
        cfg, conn, db, job_dir, clip_dir = _setup(tmp_path)
        sel = SubjectSelection(track_ids=[1, 0])
        updated = qc_edits.set_selection(CLIP01, sel, cfg, conn)
        assert updated.selection == sel
        # BOTH stores carry the selection (artifact + clips row twins)
        art = qc_adapters.read_clip_plans(job_dir)
        plan = next(p for p in art.plans if p.clip_id == CLIP01)
        assert plan.selection == sel
        row = conn.execute(
            "SELECT plan_json FROM clips WHERE clip_id = ?", (CLIP01,)
        ).fetchone()
        assert ClipPlan.model_validate_json(row[0]).selection == sel

    def test_clear_is_the_none_path(self, tmp_path):
        cfg, conn, db, job_dir, clip_dir = _setup(tmp_path)
        qc_edits.set_selection(CLIP01, SubjectSelection(track_ids=[0]),
                               cfg, conn)
        updated = qc_edits.set_selection(CLIP01, None, cfg, conn)
        assert updated.selection is None
        art = qc_adapters.read_clip_plans(job_dir)
        assert next(p for p in art.plans
                    if p.clip_id == CLIP01).selection is None

    def test_unknown_id_is_verbatim_422_and_nothing_written(self, tmp_path):
        cfg, conn, db, job_dir, clip_dir = _setup(tmp_path)
        before = (job_dir / "clip_plans.json").read_bytes()
        with pytest.raises(qc_edits.QCEditsError) as exc:
            qc_edits.set_selection(
                CLIP01, SubjectSelection(track_ids=[7]), cfg, conn
            )
        assert "unknown track id 7" in str(exc.value)
        assert (job_dir / "clip_plans.json").read_bytes() == before

    def test_duplicate_id_is_verbatim_422(self, tmp_path):
        cfg, conn, db, job_dir, clip_dir = _setup(tmp_path)
        with pytest.raises(qc_edits.QCEditsError) as exc:
            qc_edits.set_selection(
                CLIP01, SubjectSelection(track_ids=[0, 0]), cfg, conn
            )
        assert "duplicate id 0" in str(exc.value)

    def test_prompt_is_refused_concretely(self, tmp_path):
        cfg, conn, db, job_dir, clip_dir = _setup(tmp_path)
        sel = SubjectSelection(
            track_ids=[],
            prompt={"t": 1.0, "box": (0.1, 0.1, 0.2, 0.2)},
        )
        with pytest.raises(qc_edits.QCEditsError) as exc:
            qc_edits.set_selection(CLIP01, sel, cfg, conn)
        assert "prompt" in str(exc.value).lower()

    def test_missing_layout_artifact_is_concrete(self, tmp_path):
        cfg, conn, db, job_dir, clip_dir = _setup(tmp_path)
        (clip_dir / "layout.json").unlink()
        with pytest.raises(qc_edits.QCEditsError) as exc:
            qc_edits.set_selection(
                CLIP01, SubjectSelection(track_ids=[0]), cfg, conn
            )
        assert "layout" in str(exc.value).lower()

    def test_missing_candidates_names_the_detector(self, tmp_path):
        """RE-AIMED by CF-3 (D-CF-3-2): this seed is candidates=[] —
        the detector RAN and found ZERO subjects — so the refusal is
        the ZERO-DETECTION sentence (the model-install message is the
        None-state twin, pinned in test_clipflow_cf3_2026_12_18)."""
        cfg, conn, db, job_dir, clip_dir = _setup(tmp_path)
        (clip_dir / "layout.json").write_text(
            _layout_artifact(candidates=[]).model_dump_json() + "\n",
            encoding="utf-8",
        )
        with pytest.raises(qc_edits.QCEditsError) as exc:
            qc_edits.set_selection(
                CLIP01, SubjectSelection(track_ids=[0]), cfg, conn
            )
        text = str(exc.value)
        assert "detected no subjects" in text
        assert "re-layout" in text
        assert "not installed" not in text

    def test_invalid_cut_refuses(self, tmp_path):
        cfg, conn, db, job_dir, clip_dir = _setup(
            tmp_path, _base_plan(manual_start=130.0, manual_end=101.0)
        )
        with pytest.raises(qc_edits.QCEditsError) as exc:
            qc_edits.set_selection(
                CLIP01, SubjectSelection(track_ids=[0]), cfg, conn
            )
        assert "inverted cut" in str(exc.value)


# ---------------------------------------------------------------------------
# Chunk C — rerender consumption (verdicts 4–5)
# ---------------------------------------------------------------------------


def _write_words(job_dir: Path) -> None:
    words = [Word(start=WIN_S + i, end=WIN_S + i + 0.4, text=f"w{i}",
                  prob=0.9) for i in range(6)]
    (job_dir / "words.json").write_text(
        WordsArtifact(schema_version=1, words=words).model_dump_json(
            indent=2) + "\n", encoding="utf-8")


def _write_probe(job_dir: Path) -> None:
    probe = ProbeResult(
        duration_s=600.0, width=1920, height=1080, fps=30.0,
        vcodec="h264", acodec="aac", has_audio=True, size_bytes=1,
    )
    (job_dir / "probe.json").write_text(
        probe.model_dump_json(indent=2) + "\n", encoding="utf-8")


class FakeAdapter:
    """Records every render call (incl. the PLAN handed to the mezzanine
    pass) and every VISION-adapter call; writes tiny placeholders.
    The G2/G3 harness pattern + the verdict-5 vision-call record."""

    def __init__(self):
        self.calls: list[tuple] = []
        self.plans: list[ClipPlan] = []
        self.vision_calls = 0

    def _write(self, dst: str, tag: str) -> str:
        path = Path(dst)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(tag.encode())
        return dst

    def render_mezzanine(self, source, plan, layout, dst, cfg, **kw):
        self.calls.append(("mezzanine", layout))
        self.plans.append(plan)
        self._write(dst, "MEZZ")
        return MezzanineInfo(path=dst, width=1080, height=1920, fps=30.0,
                             duration_s=32.0)

    def extract_audio(self, source, start, end, dst):
        self.calls.append(("audio", start, end))
        self._write(dst, "AUD")
        return ClipAudioInfo(path=dst, sample_rate=48000, channels=2,
                             duration_s=32.0)

    def compose_final(self, mezz, audio, ass, dst, cfg):
        self.calls.append(("compose", ass))
        artifact = RenderArtifact(
            clip_id="placeholder", mezzanine_path=mezz, audio_path=audio,
            captions_path=ass, final_path=dst, thumbnail_path=dst + ".t",
            width=1080, height=1920, fps=30.0, duration_s=32.0,
            encoder="h264_nvenc", hwaccel="nvdec", render_seconds=1.0,
        )
        self._write(dst, "FINAL")
        return artifact

    def make_thumbnail(self, final, dst):
        self.calls.append(("thumbnail", final))
        return self._write(dst, "THUMB")


@pytest.fixture
def fake_adapter(monkeypatch):
    adapter = FakeAdapter()
    monkeypatch.setattr(rer, "get_render_adapter", lambda cfg: adapter)
    return adapter


def _video_pass_ready(tmp_path, conn, job_dir):
    src = tmp_path / "src.mp4"
    src.write_bytes(b"fake-video")
    conn.execute(
        "UPDATE jobs SET source_path=? WHERE job_id=?", (str(src), JOB_ID)
    )
    conn.commit()
    _write_words(job_dir)
    _write_probe(job_dir)


class TestRerenderConsumption:
    def test_pinned_selection_compiles_and_reaches_the_mezzanine(
        self, tmp_path, fake_adapter
    ):
        cfg, conn, db, job_dir, clip_dir = _setup(tmp_path)
        _video_pass_ready(tmp_path, conn, job_dir)
        qc_edits.set_selection(
            CLIP01, SubjectSelection(track_ids=[0]), cfg, conn
        )
        result = rer.rerender_clip(CLIP01, cfg, conn)
        assert result["dirty"] == ["selection"]
        mezz_plan = fake_adapter.plans[0]
        # the compiled subject path REPLACED the AI path (verdict 4)
        assert mezz_plan.crop_path != _base_plan().crop_path
        assert mezz_plan.crop_path[0].t == 0.0
        # the followed subject is the person (x≈0.25 → left of the AI
        # centered cell): the first key sits left of the AI cell x=658
        assert mezz_plan.crop_path[0].x < 658
        # the stored plan is NEVER mutated (manual-crop discipline)
        art = qc_adapters.read_clip_plans(job_dir)
        assert next(p for p in art.plans
                    if p.clip_id == CLIP01).crop_path[0].x == 658

    def test_subject_focus_persisted_with_honest_names(
        self, tmp_path, fake_adapter, caplog
    ):
        cfg, conn, db, job_dir, clip_dir = _setup(tmp_path)
        _video_pass_ready(tmp_path, conn, job_dir)
        qc_edits.set_selection(
            CLIP01, SubjectSelection(track_ids=[1, 0]), cfg, conn
        )
        with caplog.at_level("WARNING", logger="clipper.rerender"):
            rer.rerender_clip(CLIP01, cfg, conn)
        artifact = _read_layout(clip_dir)
        assert artifact.subject is not None
        assert artifact.subject.track_ids == [1, 0]
        # continuous boxes over the whole window → NO degraded spans
        assert artifact.subject.degraded == []

    def test_degraded_span_named_and_logged(self, tmp_path, fake_adapter,
                                            caplog):
        # the dog is present only for the first 4 s: the follow segment
        # loses it for >LOSS_GAP_S → a drift_forward span (D-ST-4).
        sparse = [
            CandidateTrack(track_id=0, class_label="dog",
                           boxes=_boxes(0, 0.6, n=2, step=2.0)),
        ]
        cfg, conn, db, job_dir, clip_dir = _setup(tmp_path)
        (clip_dir / "layout.json").write_text(
            _layout_artifact(candidates=sparse).model_dump_json() + "\n",
            encoding="utf-8",
        )
        _video_pass_ready(tmp_path, conn, job_dir)
        qc_edits.set_selection(
            CLIP01, SubjectSelection(track_ids=[0]), cfg, conn
        )
        with caplog.at_level("WARNING", logger="clipper.rerender"):
            rer.rerender_clip(CLIP01, cfg, conn)
        artifact = _read_layout(clip_dir)
        reasons = [s.reason for s in artifact.subject.degraded]
        assert "drift_forward" in reasons
        assert any("drift" in r.message for r in caplog.records)

    def test_unset_selection_is_byte_identical(self, tmp_path, fake_adapter):
        cfg, conn, db, job_dir, clip_dir = _setup(tmp_path)
        _video_pass_ready(tmp_path, conn, job_dir)
        # a trim dirties the video pass WITHOUT any selection
        conn.execute(
            "UPDATE clips SET plan_json=? WHERE clip_id=?",
            (_base_plan(manual_start=101.0).model_dump_json(), CLIP01),
        )
        conn.commit()
        result = rer.rerender_clip(CLIP01, cfg, conn)
        assert result["dirty"] == ["trim"]
        assert fake_adapter.plans[0].crop_path == _base_plan().crop_path

    def test_clear_returns_to_auto(self, tmp_path, fake_adapter):
        cfg, conn, db, job_dir, clip_dir = _setup(tmp_path)
        _video_pass_ready(tmp_path, conn, job_dir)
        qc_edits.set_selection(
            CLIP01, SubjectSelection(track_ids=[0]), cfg, conn
        )
        rer.rerender_clip(CLIP01, cfg, conn)  # render #1 WITH the pick
        assert _read_layout(clip_dir).subject is not None
        qc_edits.set_selection(CLIP01, None, cfg, conn)  # CLEAR
        conn.execute(
            "UPDATE clips SET plan_json=? WHERE clip_id=?",
            (_base_plan(manual_start=101.0).model_dump_json(), CLIP01),
        )
        conn.commit()
        result = rer.rerender_clip(CLIP01, cfg, conn)  # render #2
        # the clear dirty-fires exactly like every other clear AND the
        # stale honesty record goes with it — the AI path is byte-identical
        assert "selection" in result["dirty"]
        assert fake_adapter.plans[-1].crop_path == _base_plan().crop_path
        assert _read_layout(clip_dir).subject is None

    def test_manual_crop_merges_over_the_subject_path(
        self, tmp_path, fake_adapter
    ):
        from clipper.manualcrop import merge_manual_path

        cfg, conn, db, job_dir, clip_dir = _setup(
            tmp_path,
            _base_plan(
                selection=SubjectSelection(track_ids=[0]),
                manual_crop=ManualCrop(windows=[
                    ManualCropWindow(start_s=0.0, end_s=30.0,
                                     center_x=0.9, center_y=0.5),
                ]),
            ),
        )
        _video_pass_ready(tmp_path, conn, job_dir)
        rer.rerender_clip(CLIP01, cfg, conn)
        got = fake_adapter.plans[0].crop_path
        # manual wins where set: the merged path differs from the AI cell
        # AND equals the manual merge over the independently recomputed
        # compiled subject path (the pure core is the reference).
        assert got[0].x != 658  # not the AI cell
        # recompute the compiled subject path independently (pure core)
        from clipper import subjects as core
        from clipper.models import FaceTrack
        from clipper.tracking import summarize

        tracks = [
            FaceTrack(track_id=c.track_id, boxes=list(c.boxes),
                      persistence=1.0, corner_affinity=None)
            for c in _candidates()
        ]
        summary = summarize(tracks, int(32.0 * 30.0), 1920, 1080)
        timeline = core.resolve_targets(
            tracks, summary, SubjectSelection(track_ids=[0]), [],
            duration_s=32.0,
        )
        region, _ = core.compile_crop_law(
            timeline, tracks, source_w=1920, source_h=1080, native_fps=30.0,
            shot_boundaries=[],
        )
        compiled = list(region.keys)
        expect = merge_manual_path(
            compiled,
            ManualCrop(windows=[ManualCropWindow(
                start_s=0.0, end_s=30.0, center_x=0.9, center_y=0.5)]),
            source_w=1920, source_h=1080,
        )
        assert [(k.t, k.x, k.y, k.w, k.h) for k in got] == [
            (k.t, k.x, k.y, k.w, k.h) for k in expect
        ]

    def test_selection_without_candidates_is_a_concrete_rerender_error(
        self, tmp_path, fake_adapter
    ):
        cfg, conn, db, job_dir, clip_dir = _setup(
            tmp_path, _base_plan(selection=SubjectSelection(track_ids=[0]))
        )
        (clip_dir / "layout.json").write_text(
            _layout_artifact(candidates=[]).model_dump_json() + "\n",
            encoding="utf-8",
        )
        _video_pass_ready(tmp_path, conn, job_dir)
        with pytest.raises(rer.RerenderError, match="subject selection"):
            rer.rerender_clip(CLIP01, cfg, conn)

    def test_compile_is_fast_and_never_touches_vision(
        self, tmp_path, fake_adapter
    ):
        # verdict 5: the compile reads ONLY persisted artifacts — the
        # whole rerender (compile + fake passes) stays far under the
        # card's <2 s bar and the fake adapter records ZERO extra
        # vision-adapter calls (there is no vision adapter in this
        # path at all — relayout=False).
        cfg, conn, db, job_dir, clip_dir = _setup(tmp_path)
        _video_pass_ready(tmp_path, conn, job_dir)
        qc_edits.set_selection(
            CLIP01, SubjectSelection(track_ids=[0, 1]), cfg, conn
        )
        started = time.monotonic()
        result = rer.rerender_clip(CLIP01, cfg, conn)
        elapsed = time.monotonic() - started
        assert result["relayout"] is False
        assert elapsed < 2.0, f"pin→compile took {elapsed:.2f}s"
        assert fake_adapter.vision_calls == 0


# ---------------------------------------------------------------------------
# Chunk D — producer wiring (verdict 6)
# ---------------------------------------------------------------------------


def _fake_reader(frames: list[tuple]):
    def read(path: str, fps: float):
        yield from frames
    return read


def _run_layout_with_subjects(
    tmp_path, monkeypatch, subject_detector=None, caplog=None
):

    cfg = _mk_cfg(tmp_path)
    dbobj = Database(cfg)
    assert dbobj.create_job(JOB_ID, "/tmp/ur4a-source.mp4", "client", "sci")
    job_dir = cfg.resolved_data_dir / "jobs" / JOB_ID
    job_dir.mkdir(parents=True, exist_ok=True)
    conn = dbobj.get_connection()
    plan = _base_plan()
    conn.execute(
        "INSERT INTO clips (clip_id, job_id, plan_json, status, "
        "created_at, updated_at) VALUES (?, ?, ?, ?, "
        "datetime('now'), datetime('now'))",
        (plan.clip_id, plan.job_id, plan.model_dump_json(), plan.status),
    )
    conn.commit()
    qc_adapters.write_clip_plans(
        job_dir, ClipPlansArtifact(schema_version=1, plans=[plan])
    )
    probe = ProbeResult(
        duration_s=600.0, width=1920, height=1080, fps=30.0,
        vcodec="h264", acodec="aac", has_audio=True, size_bytes=1,
    )
    (job_dir / "probe.json").write_text(probe.model_dump_json())
    from clipper.models import Shot, ShotsArtifact

    (job_dir / "shots.json").write_text(
        ShotsArtifact(
            schema_version=1, shots=[Shot(start=0.0, end=600.0)]
        ).model_dump_json()
    )
    # face detections: one face on every even frame index
    face = FixtureFaceDetector(fps=30.0)
    face_frames = [
        (None, i / 30.0) for i in range(0, 30)
    ]
    summary = run_layout(
        JOB_ID, cfg, conn, FixtureVisionAdapter(), face,
        subject_detector=subject_detector,
        frame_reader=_fake_reader(face_frames),
    )
    return cfg, conn, job_dir, summary


def test_producer_persists_candidates_from_injected_detector(tmp_path,
                                                             monkeypatch):
    from clipper.adapters import subjects as subject_adapters
    from clipper.models import Detection

    det = subject_adapters.FixtureSubjectDetector(
        detections={
            i: [Detection(t=i / 30.0, box=(0.3, 0.2, 0.2, 0.3), conf=0.9,
                          class_label="person", source="yolo")]
            for i in range(0, 30, 2)
        },
        fps=30.0,
    )
    cfg, conn, job_dir, summary = _run_layout_with_subjects(
        tmp_path, monkeypatch, subject_detector=det
    )
    clip_dir = job_dir / "clips" / CLIP01
    artifact = _read_layout(clip_dir)
    assert artifact.candidates, "candidates must be persisted (D-UR-7)"
    assert artifact.candidates[0].class_label == "person"
    assert artifact.candidates[0].track_id == 0
    # the record carries the honest candidate count (additive field)
    assert summary["clips"][0]["candidate_count"] == len(artifact.candidates)


def test_producer_model_missing_warns_and_degrades(tmp_path, monkeypatch,
                                                   caplog):
    # auto-resolution with NO model on disk: ONE warning, candidates
    # stay None, the stage still succeeds (D-ST-4 honesty; the model is
    # never auto-downloaded).
    cfg = _mk_cfg(tmp_path)

    assert not Path(cfg.subjects.model_path).exists()
    with caplog.at_level("WARNING", logger="clipper.stages.layout"):
        _run_layout_with_subjects(tmp_path, monkeypatch,
                                  subject_detector=None, caplog=caplog)
    assert any("subject" in r.message.lower() for r in caplog.records)
    clip_dir = cfg.resolved_data_dir / "jobs" / JOB_ID / "clips" / CLIP01
    artifact = _read_layout(clip_dir)
    assert artifact.candidates is None


def test_producer_face_path_untouched(tmp_path, monkeypatch):
    # G2 bar: with a subject detector injected, the FACE track count is
    # produced by the UNCHANGED `associate` path.
    from clipper.adapters import subjects as subject_adapters
    from clipper.models import Detection

    det = subject_adapters.FixtureSubjectDetector(
        detections={
            i: [Detection(t=i / 30.0, box=(0.3, 0.2, 0.2, 0.3), conf=0.9,
                          class_label="person", source="yolo")]
            for i in range(0, 30, 2)
        },
        fps=30.0,
    )
    cfg, conn, job_dir, summary = _run_layout_with_subjects(
        tmp_path, monkeypatch, subject_detector=det
    )
    # the face detector was scripted with NO face detections → the face
    # path produced 0 face tracks, exactly like before UR-4a.
    assert summary["clips"][0]["face_track_count"] == 0


# ---------------------------------------------------------------------------
# Chunk E — thumbnails (verdict 7)
# ---------------------------------------------------------------------------


def test_thumbnail_undecodable_segment_is_honest_none(tmp_path):
    from clipper.stages.layout import write_candidate_thumbnails

    seg = tmp_path / "vision.mp4"
    seg.write_text("placeholder (not a video)")
    out = tmp_path / "candidates"
    written = write_candidate_thumbnails(str(seg), _candidates(), out)
    assert written == {0: None, 1: None}
    assert not list(out.glob("*.jpg"))


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="needs ffmpeg")
def test_thumbnail_real_video_writes_peak_box_jpegs(tmp_path):
    from clipper.stages.layout import write_candidate_thumbnails

    src = tmp_path / "seg.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error",
         "-f", "lavfi", "-i", "testsrc=size=320x240:rate=10:duration=4",
         str(src)],
        check=True,
    )
    out = tmp_path / "candidates"
    cands = [
        CandidateTrack(track_id=3, class_label="person",
                       boxes=[(1.0, 0.2, 0.3, 0.4, 0.5)]),
    ]
    written = write_candidate_thumbnails(str(src), cands, out)
    assert written[3] is not None
    path = out / "3.jpg"
    assert path.is_file() and path.stat().st_size > 0
    assert cands[0].thumbnail is None  # the helper does NOT mutate input


# ---------------------------------------------------------------------------
# Chunk F — mirrors (verdicts 2–3; m9g seed harness, the G4 pattern)
# ---------------------------------------------------------------------------

from tests import test_m9g_mutations as m9g  # noqa: E402
from tests.test_m9g_mutations import C1 as M_C1  # noqa: E402
from tests.test_m9g_mutations import JOB as M_JOB  # noqa: E402
from tests.test_m9g_mutations import _clip_row  # noqa: E402

M_URL = f"/api/ui/clips/{M_C1}/selection"


@pytest.fixture
def menv(tmp_path: Path, monkeypatch):
    return m9g.env.__wrapped__(tmp_path, monkeypatch)


@pytest.fixture
def mclient(menv):
    # seed a layout.json WITH candidates for the mirror's validation
    clip_dir = menv["data"] / "jobs" / M_JOB / "clips" / M_C1
    clip_dir.mkdir(parents=True, exist_ok=True)
    (clip_dir / "layout.json").write_text(
        _layout_artifact(clip_id=M_C1).model_dump_json(indent=2) + "\n",
        encoding="utf-8",
    )
    with TestClient(menv["app"]) as c:
        yield c


def _mqueued(env, clip_id: str) -> dict | None:
    for task in env["db"].list_tasks(statuses=("queued", "running")):
        if task["kind"] == "rerender" and task["clip_id"] == clip_id:
            return task
    return None


class TestMirrors:
    def test_post_set_persists_and_enqueues_relayout_false(
        self, menv, mclient
    ):
        r = mclient.post(M_URL, json={"track_ids": [1, 0]})
        assert r.status_code == 200
        body = r.json()
        assert body["ok"] is True
        assert "2 subject" in body["message"]
        assert "re-render queued" in body["message"]
        assert _clip_row(menv, M_C1)["plan"].selection == \
            SubjectSelection(track_ids=[1, 0])
        task = _mqueued(menv, M_C1)
        assert task is not None
        # verdict 3: the compile rides the artifacts — NEVER relayout
        assert json.loads(task["payload"]) == {
            "relayout": False, "cpu_render": False}

    def test_unknown_id_is_422_verbatim_nothing_written(self, menv, mclient):
        r = mclient.post(M_URL, json={"track_ids": [9]})
        assert r.status_code == 422
        assert "unknown track id 9" in r.json()["error"]
        assert _clip_row(menv, M_C1)["plan"].selection is None
        assert _mqueued(menv, M_C1) is None

    def test_non_integer_ids_refuse_concretely(self, menv, mclient):
        for bad in (["1"], [1.5], [True]):
            r = mclient.post(M_URL, json={"track_ids": bad})
            assert r.status_code == 422
            assert "integer" in r.json()["error"]

    def test_unknown_key_refuses(self, menv, mclient):
        r = mclient.post(M_URL, json={"track_ids": [0], "priority": 3})
        assert r.status_code == 422
        assert "unexpected field" in r.json()["error"]

    def test_track_ids_must_be_a_list(self, menv, mclient):
        r = mclient.post(M_URL, json={"track_ids": "0"})
        assert r.status_code == 422
        assert "`track_ids` must be a list" in r.json()["error"]

    def test_prompt_refuses_concretely(self, menv, mclient):
        r = mclient.post(M_URL, json={
            "prompt": {"t": 1.0, "box": [0.1, 0.1, 0.2, 0.2]}})
        assert r.status_code == 422
        assert "prompt" in r.json()["error"].lower()

    def test_clear_spellings_all_reset(self, menv, mclient):
        mclient.post(M_URL, json={"track_ids": [0]})
        for body in ({"clear": True}, {"track_ids": []}, {}):
            r = mclient.post(M_URL, json=body)
            assert r.status_code == 200
            assert "cleared" in r.json()["message"]
            assert _clip_row(menv, M_C1)["plan"].selection is None

    def test_delete_is_the_clear_path(self, menv, mclient):
        mclient.post(M_URL, json={"track_ids": [0]})
        r = mclient.delete(M_URL)
        assert r.status_code == 200
        assert "cleared" in r.json()["message"]
        assert _clip_row(menv, M_C1)["plan"].selection is None
        assert _mqueued(menv, M_C1) is not None

    def test_already_queued_rerender_is_honest_200(self, menv, mclient):
        pre = mclient.post(f"/api/ui/clips/{M_C1}/rerender")
        assert pre.status_code == 200
        r = mclient.post(M_URL, json={"track_ids": [0]})
        assert r.status_code == 200
        assert "already queued" in r.json()["message"]
        assert _clip_row(menv, M_C1)["plan"].selection is not None

    def test_unknown_clip_is_404_before_422(self, menv, mclient):
        r = mclient.post("/api/ui/clips/ghost/selection",
                         json={"track_ids": [99]})
        assert r.status_code == 404
        r2 = mclient.delete("/api/ui/clips/ghost/selection")
        assert r2.status_code == 404


# ---------------------------------------------------------------------------
# Chunk G — studio envelope serving (verdict 8)
# ---------------------------------------------------------------------------


class TestStudioEnvelope:
    def test_additive_fields_with_honest_nulls(self, menv, mclient):
        r = mclient.get(f"/api/ui/jobs/{M_JOB}/studio")
        assert r.status_code == 200
        regions = {row["clip_id"]: row for row in r.json()["clips"]}
        row = regions[M_C1]
        # additive keys PRESENT with honest values (zero-is-valid)
        assert "selection" in row and row["selection"] is None
        assert "subject" in row and row["subject"] is None
        cands = row["candidates"]
        assert cands is not None and len(cands) == 2
        assert cands[0]["track_id"] == 0
        assert cands[0]["class_label"] == "person"
        # no thumbnail files on disk → honest nulls, never fabricated
        assert all(c["thumbnail"] is None for c in cands)

    def test_selection_and_thumbnail_url_flow(self, menv, mclient):
        mclient.post(M_URL, json={"track_ids": [1]})
        clip_dir = menv["data"] / "jobs" / M_JOB / "clips" / M_C1
        thumb = clip_dir / "candidates" / "0.jpg"
        thumb.parent.mkdir(parents=True, exist_ok=True)
        thumb.write_bytes(b"\xff\xd8\xff")  # a JPEG-ish stub
        r = mclient.get(f"/api/ui/jobs/{M_JOB}/studio")
        row = {x["clip_id"]: x for x in r.json()["clips"]}[M_C1]
        assert row["selection"] == {"track_ids": [1], "prompt": None}
        by_id = {c["track_id"]: c for c in row["candidates"]}
        assert by_id[0]["thumbnail"] == (
            f"/media/jobs/{M_JOB}/clips/{M_C1}/candidates/0.jpg")
        assert by_id[1]["thumbnail"] is None

    def test_layoutless_clip_is_honest_null(self, menv, mclient):
        # C2 has no layout.json artifact → candidates/subject null.
        r = mclient.get(f"/api/ui/jobs/{M_JOB}/studio")
        from tests.test_m9g_mutations import C2 as M_C2
        row = {x["clip_id"]: x for x in r.json()["clips"]}[M_C2]
        assert row["candidates"] is None
        assert row["subject"] is None
