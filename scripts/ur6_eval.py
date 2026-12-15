"""ur6_eval.py — UR-6 subject-track EVAL harness (CPU-only).

Lane: subject-track card `docs/spec/cards/subject-track-2026-12-14.md`
§UR-6a (verdicts D-UR6A-1…9, spec-first). This script is the HARNESS —
it does not decide the verdict by itself: UR-6 stays user-gated on the
FROZEN held-out labels (`docs/spec/ur6-labels.md`, human-filled).

What it does (card §4 FROZEN bar, G-criteria UNTOUCHED here):
  - parses the labeling worksheet (clip -> CATEGORY / PRESENT / LOST /
    SPEAKER ranges);
  - for each FILLED clip: sources candidate subject tracks (persisted
    layout.json candidates, else an in-process YuNet+YOLO detection pass
    mirroring the producer loop — D-UR6A-3), DERIVES the pin from the
    labels (D-UR6A-4), and compiles the crop path through the REAL
    production path `rerender._compile_subject_path` (D-UR6A-2);
  - computes G1 (lock-on vs PRESENT), G3 (honest loss vs LOST), G4
    (switch alignment), G5 (pin -> crop_path latency); reports G2/G6
    from the existing suite pins (`--pins` upgrades them);
  - writes a §8-ready markdown report (paste into
    `docs/spec/studio-subject-track.md` §8).

READ-ONLY over the data root (D-UR6A-1): detections, candidates and
the pinned selection live in memory only (`ClipPlan.model_copy`); the
only file written is `--out`.

Real run (needs the FILLED worksheet; CPU-only, no GPU, no strata stop):
  source .venv/bin/activate
  python scripts/ur6_eval.py --labels docs/spec/ur6-labels.md \
      --out /tmp/ur6-eval.md [--pins] [--clip <clip_id>]... [--stride N]

Dry-run (synthetic in-memory scenario — plumbing proof, NOT a verdict):
  python scripts/ur6_eval.py --dry-run --out /tmp/ur6-dry.md
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from clipper.models import (
    CandidateTrack,
    ClipLayoutArtifact,
    ClipPlan,
    CropKey,
    DegradedSpan,
    SubjectSelection,
    TargetSegment,
)

# install_models.sh-pinned YOLO sha256 (G6 honesty row verifies it).
YOLO_SHA256 = "634279b40c07c6391472c51ad45b81ebc48706a9a1fe72dd3396322acd0c053b"

# G-bar constants (FROZEN card §4 — do not tune here).
G1_BAR = 0.90
G4_BAR = 0.80
G5_BAR_S = 2.0
SAMPLE_STEP_S = 0.5
DETECT_TOL_S = 0.5
SWITCH_TOL_S = 0.5

_UR_PIN_FILES = [
    "tests/test_subjects_ur1_2026_12_14.py",
    "tests/test_subjects_ur2_2026_12_15.py",
    "tests/test_subjects_ur3_2026_12_15.py",
    "tests/test_subjects_ur4a_2026_12_15.py",
    "tests/test_subjects_ur4b_2026_12_15.py",
]

Range = tuple[float, float]
_BLANK = re.compile(r"^[_\s]*$")
_RANGE_RE = re.compile(
    r"^(-?\d+(?:\.\d+)?)\s*[-\u2013]\s*(-?\d+(?:\.\d+)?)$"
)
_CLIP_LINE = re.compile(r"^- \[( |x)\]\s*(\u2605\s*)?clip `([^`]+)`")
_JOB_LINE = re.compile(r"^##\s+Job\s+(\S+)")
_FIELD_LINE = re.compile(r"^\s+-\s+(CATEGORY|PRESENT|LOST|SPEAKER[^:]*):\s*(.*)$")


# ---------------------------------------------------------------------------
# worksheet parsing (pure)
# ---------------------------------------------------------------------------

def parse_ranges(text: str) -> tuple[list[Range], list[str]]:
    """`"0-12, 20-31"` -> ([(0,12),(20,31)], []); `"none"`/blank -> ([], []).

    Unparseable fragments are collected as honest problems, never
    silently dropped (D-ST-4 lineage).
    """
    s = (text or "").strip()
    if not s or _BLANK.match(s) or s.lower() == "none":
        return [], []
    ranges: list[Range] = []
    problems: list[str] = []
    for frag in s.split(","):
        frag = frag.strip()
        if not frag:
            continue
        m = _RANGE_RE.match(frag)
        if m:
            a, b = float(m.group(1)), float(m.group(2))
            if a < b:
                ranges.append((a, b))
                continue
            problems.append(f"range '{frag}' is empty or inverted")
        else:
            problems.append(f"range fragment '{frag}' not parseable (want a-b seconds)")
    return ranges, problems


def parse_speaker(text: str) -> tuple[list[Range], bool]:
    """Rough SPEAKER field -> (ranges, parseable).

    Parseable form: every comma-fragment contains an `a-b` range
    (e.g. "A: 0-20, B: 20-40"). Free-form text -> ([], False): G4 then
    measures shot-boundary alignment ONLY, with an honest note
    (D-UR6A-7).
    """
    s = (text or "").strip()
    if not s or _BLANK.match(s):
        return [], False
    ranges: list[Range] = []
    for frag in s.split(","):
        found = False
        for tok in re.findall(
            r"-?\d+(?:\.\d+)?\s*[-\u2013]\s*-?\d+(?:\.\d+)?", frag
        ):
            m = _RANGE_RE.match(tok.strip())
            if m:
                ranges.append((float(m.group(1)), float(m.group(2))))
                found = True
        if not found:
            return [], False
    return ranges, True


@dataclass
class ClipLabel:
    clip_id: str
    job_hint: str | None
    category: str
    present: list[Range] = field(default_factory=list)
    lost: list[Range] = field(default_factory=list)
    speaker_raw: str = ""
    speaker_ranges: list[Range] = field(default_factory=list)
    speaker_parseable: bool = False
    filled: bool = False
    problems: list[str] = field(default_factory=list)


def parse_worksheet(text: str) -> list[ClipLabel]:
    """Parse the UR-6 worksheet into one ClipLabel per clip line.

    A label is `filled` when CATEGORY is set AND PRESENT parsed to at
    least one range (a pin needs both). Fully-blank clips are simply
    unfilled (no complaint); PARTIAL fills (e.g. CATEGORY without
    PRESENT) record a concrete problem (D-UR6A-8 honesty).
    """
    labels: list[ClipLabel] = []
    job_hint: str | None = None
    cur: ClipLabel | None = None
    for line in text.splitlines():
        jm = _JOB_LINE.match(line)
        if jm:
            job_hint = jm.group(1)
            cur = None
            continue
        cm = _CLIP_LINE.match(line)
        if cm:
            cur = ClipLabel(
                clip_id=cm.group(3), job_hint=job_hint, category=""
            )
            labels.append(cur)
            continue
        if cur is None:
            continue
        fm = _FIELD_LINE.match(line)
        if not fm:
            continue
        name, value = fm.group(1), fm.group(2).strip()
        blank = bool(_BLANK.match(value))
        if name == "CATEGORY":
            cur.category = "" if blank else value
        elif name == "PRESENT":
            cur.present, probs = parse_ranges(value)
            cur.problems.extend(probs)
        elif name == "LOST":
            cur.lost, probs = parse_ranges(value)
            cur.problems.extend(probs)
        elif name.startswith("SPEAKER"):
            cur.speaker_raw = "" if blank else value
            cur.speaker_ranges, cur.speaker_parseable = parse_speaker(
                cur.speaker_raw
            )
    for lab in labels:
        cat_blank = not lab.category
        pres_blank = not lab.present
        if not cat_blank and not pres_blank:
            lab.filled = True
        elif cat_blank and not pres_blank:
            pass  # fully unfilled — the normal pre-label state
        else:
            lab.filled = False
            if cat_blank and not pres_blank:
                lab.problems.append("PRESENT blank — cannot pin")
            elif not cat_blank and pres_blank:
                lab.problems.append("CATEGORY set but PRESENT blank — cannot pin")
    return labels


# ---------------------------------------------------------------------------
# sampling / pin derivation (pure — D-UR6A-4/5)
# ---------------------------------------------------------------------------

def sample_times(ranges: list[Range], step: float = SAMPLE_STEP_S) -> list[float]:
    out: list[float] = []
    for a, b in ranges:
        t = a
        while t < b - 1e-9:
            out.append(round(t, 6))
            t += step
    return out


def nearest_box(
    boxes: list[tuple], t: float, tol: float = DETECT_TOL_S
) -> tuple | None:
    """The track box nearest to `t` within `tol`, else None."""
    best = None
    best_dt = None
    for b in boxes:
        dt = abs(b[0] - t)
        if best_dt is None or dt < best_dt:
            best, best_dt = b, dt
    if best is not None and best_dt <= tol + 1e-9:
        return best
    return None


def pick_pin(
    candidates: list[CandidateTrack],
    present_ranges: list[Range],
    *,
    two_person: bool = False,
    step: float = SAMPLE_STEP_S,
) -> dict:
    """Derive the pin from the labels (D-UR6A-4 — honest, never fake).

    Coverage = fraction of sampled PRESENT times where the track has a
    detection within `step`. Top-N by coverage (ties: track_id order);
    `two_person` pins the top TWO (queue order = priority, D-UR-6).
    """
    if not candidates:
        return {
            "ids": [],
            "coverage": {},
            "problems": ["no candidate tracks — cannot pin a subject"],
        }
    samples = sample_times(present_ranges, step)
    coverage: dict[int, float] = {}
    for cand in candidates:
        if not samples:
            coverage[cand.track_id] = 0.0
            continue
        hit = sum(
            1 for s in samples if nearest_box(cand.boxes, s, step) is not None
        )
        coverage[cand.track_id] = hit / len(samples)
    ordered = sorted(
        candidates, key=lambda c: (-coverage[c.track_id], c.track_id)
    )
    want = 2 if two_person else 1
    ids = [c.track_id for c in ordered if coverage[c.track_id] > 0][:want]
    problems: list[str] = []
    if not ids:
        problems.append(
            "no candidate track overlaps the labeled PRESENT ranges"
        )
    elif len(ids) < want:
        problems.append(
            f"two-person label but only {len(ids)} overlapping candidate(s)"
        )
    return {
        "ids": ids,
        "coverage": {c.track_id: coverage[c.track_id] for c in ordered},
        "problems": problems,
    }


# ---------------------------------------------------------------------------
# gate metrics (pure — D-UR6A-5/6/7)
# ---------------------------------------------------------------------------

def crop_window_at(
    keys: list[CropKey], t: float
) -> tuple[int, int, int, int] | None:
    """Hold-step crop window (x, y, w, h px) at time `t` (the render
    adapter's semantics). Before the first key: the first key (the pan
    law holds backward). No keys: None (honest)."""
    if not keys:
        return None
    win = keys[0]
    for k in keys:
        if k.t <= t + 1e-9:
            win = k
        else:
            break
    return (win.x, win.y, win.w, win.h)


def lockon_metrics(
    keys: list[CropKey],
    tracks_by_id: dict[int, CandidateTrack],
    pinned_ids: list[int],
    present_ranges: list[Range],
    *,
    source_w: int,
    source_h: int,
    step: float = SAMPLE_STEP_S,
    tol: float = DETECT_TOL_S,
) -> dict:
    """G1 lock-on (D-UR6A-5): the pinned subject's box center inside the
    compiled crop at sampled PRESENT times. A sample with NO detection
    within `tol` is a MISS counted against the clip — detection failure
    is an eval failure, never an exemption."""
    samples = sample_times(present_ranges, step)
    locked = misses = unlocked = 0
    for s in samples:
        box = None
        for tid in pinned_ids:
            track = tracks_by_id.get(tid)
            if track is None:
                continue
            box = nearest_box(track.boxes, s, tol)
            if box is not None:
                break
        win = crop_window_at(keys, s) if box is not None else None
        if box is None or win is None:
            misses += 1
            continue
        _, bx, by, bw, bh = box
        cx = (bx + bw / 2.0) * source_w
        cy = (by + bh / 2.0) * source_h
        x, y, w, h = win
        if x <= cx <= x + w and y <= cy <= y + h:
            locked += 1
        else:
            unlocked += 1
    n = len(samples)
    return {
        "samples": n,
        "locked": locked,
        "unlocked": unlocked,
        "misses": misses,
        "fraction": (locked / n) if n else None,
    }


def loss_metrics(
    spans: list[DegradedSpan],
    lost_ranges: list[Range],
    keys: list[CropKey],
    *,
    source_w: int,
    source_h: int,
    loss_gap_s: float,
) -> dict:
    """G3 honest loss (D-UR6A-6): every LOST range LONGER than the
    M6g loss bar must overlap a compiled DegradedSpan; shorter gaps are
    association jitter (exempt). Silent garbage = non-finite or
    out-of-bounds compiled keys — a hard failure."""
    exempt = [(a, b) for a, b in lost_ranges if b - a <= loss_gap_s]
    checked = [(a, b) for a, b in lost_ranges if b - a > loss_gap_s]
    uncovered: list[Range] = []
    for a, b in checked:
        if not any(s.start_s < b - 1e-9 and s.end_s > a + 1e-9 for s in spans):
            uncovered.append((a, b))
    garbage: list[str] = []
    for k in keys:
        bad = any(
            v != v or v in (float("inf"), float("-inf"))  # NaN/inf
            for v in (k.t, float(k.x), float(k.y), float(k.w), float(k.h))
        )
        oob = k.x < 0 or k.y < 0 or k.x + k.w > source_w or k.y + k.h > source_h
        if bad or oob:
            garbage.append(f"key t={k.t}: x={k.x} y={k.y} w={k.w} h={k.h}")
    return {
        "exempt": len(exempt),
        "checked": len(checked),
        "covered": len(checked) - len(uncovered),
        "uncovered": uncovered,
        "garbage": garbage,
        # `passed` = the LOST-coverage half ONLY; `garbage` is reported
        # separately and callers count it as a hard failure (D-UR6A-6).
        "passed": not uncovered,
    }


def switch_alignment(
    segments: list[TargetSegment],
    shot_bounds: list[float],
    speaker_ranges: list[Range],
    speaker_parseable: bool,
    *,
    tol: float = SWITCH_TOL_S,
) -> dict:
    """G4 multi-subject (D-UR6A-7): interior cut-switch points must land
    within `tol` of a shot boundary OR inside a parseable SPEAKER range.
    No interior switches (single follow/auto) -> fraction None (N/A)."""
    switches = [s.end_s for s in segments[:-1]]
    if not switches:
        return {
            "switches": 0,
            "aligned": 0,
            "fraction": None,
            "note": "no interior switches (single-subject timeline)",
        }
    aligned = 0
    for sw in switches:
        on_shot = any(abs(sw - b) <= tol + 1e-9 for b in shot_bounds)
        on_speaker = speaker_parseable and any(
            a - 1e-9 <= sw <= b + 1e-9 for a, b in speaker_ranges
        )
        if on_shot or on_speaker:
            aligned += 1
    note = ""
    if not (speaker_ranges and speaker_parseable):
        note = (
            "SPEAKER labels unavailable/unparseable — alignment measured "
            "against shot boundaries only"
        )
    return {
        "switches": len(switches),
        "aligned": aligned,
        "fraction": aligned / len(switches),
        "note": note,
    }


# ---------------------------------------------------------------------------
# real clip evaluation (read-only over artifacts — D-UR6A-1/2/3)
# ---------------------------------------------------------------------------

_REPO_ROOT = Path(__file__).resolve().parents[1]


def _shift(ranges: list[Range], delta: float) -> list[Range]:
    return [(a + delta, b + delta) for a, b in ranges]


def resolve_job_dir(cfg, label: ClipLabel, clip_id: str) -> Path | None:
    """Find the clip's job dir under the data root (never writes)."""
    jobs_root = Path(cfg.sources.dir) / "jobs"
    if not jobs_root.is_dir():
        return None
    dirs = [
        d for d in sorted(jobs_root.iterdir())
        if d.is_dir() and (d / "clips" / clip_id).is_dir()
    ]
    if label.job_hint:
        narrowed = [d for d in dirs if d.name.startswith(label.job_hint)]
        dirs = narrowed or dirs
    return dirs[0] if dirs else None


def load_plan(job_dir: Path, clip_id: str) -> ClipPlan | None:
    path = job_dir / "clip_plans.json"
    if not path.is_file():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    for row in data.get("plans", []):
        if row.get("clip_id") == clip_id:
            return ClipPlan.model_validate(row)
    return None


def load_layout(job_dir: Path, clip_id: str) -> ClipLayoutArtifact | None:
    path = job_dir / "clips" / clip_id / "layout.json"
    if not path.is_file():
        return None
    return ClipLayoutArtifact.model_validate_json(
        path.read_text(encoding="utf-8")
    )


def detect_candidate_tracks(cfg, vision_path: Path, fps: float, stride: int):
    """D-UR6A-3(b): in-process YuNet(CPU cv2)+YOLO pass mirroring the
    producer loop (unify -> associate). Memory only; NEVER downloads a
    model — an absent model is an honest, named problem."""
    from clipper.adapters.faces import get_face_detector
    from clipper.stages.layout import default_frame_reader
    from clipper.tracking import (
        SUBJECT_HIGH_CONF,
        SUBJECT_MAX_GAP_FRAMES,
        associate_subjects,
    )
    from clipper.yolodetect import unify_detections

    problems: list[str] = []
    yolo = None
    model_path = Path(cfg.subjects.model_path)
    if model_path.is_file():
        try:
            from clipper.adapters.subjects import get_subject_detector

            yolo = get_subject_detector(cfg)
        except Exception as exc:  # noqa: BLE001 — honest degrade
            problems.append(f"YOLO detector unavailable: {exc}")
    else:
        problems.append(
            f"no YOLO model at {cfg.subjects.model_path!r} — install it "
            "with `bash scripts/install_models.sh` (never auto-downloaded)"
        )
    face = get_face_detector(cfg, cpu=True)  # eval is CPU-only by contract
    per_frame = []
    for i, (frame, t) in enumerate(default_frame_reader(str(vision_path), fps)):
        if stride > 1 and i % stride != 0:
            continue
        faces = face.detect(frame, t)
        objs = yolo.detect(frame) if yolo is not None else []
        per_frame.append(unify_detections(faces, objs))
    tracks = associate_subjects(
        per_frame, high_conf=SUBJECT_HIGH_CONF,
        max_gap_frames=SUBJECT_MAX_GAP_FRAMES,
    )
    return tracks, problems


def _vision_fps(clip_dir: Path) -> float | None:
    manifest = clip_dir / "vision.manifest.json"
    if manifest.is_file():
        try:
            fps = json.loads(manifest.read_text(encoding="utf-8")).get("fps")
            if fps:
                return float(fps)
        except Exception:  # noqa: BLE001
            pass
    return None


def evaluate_label(label: ClipLabel, cfg, *, stride: int = 1) -> dict:
    """Full metric computation for one FILLED worksheet clip. Read-only."""
    from clipper import overrides
    from clipper import rerender as rerender_mod
    from clipper import subjects as subject_core

    result: dict = {
        "clip_id": label.clip_id,
        "job_hint": label.job_hint,
        "category": label.category,
        "status": "ok",
        "problems": list(label.problems),
        "candidate_source": None,
        "pin_ids": [],
        "coverage": {},
        "g1": None, "g3": None, "g4": None, "g5_s": None,
        "verdict": None,
    }
    if not label.filled:
        result["status"] = "unlabeled"
        return result
    job_dir = resolve_job_dir(cfg, label, label.clip_id)
    if job_dir is None:
        result["status"] = "artifact-missing"
        result["problems"].append(
            f"no job dir containing clip {label.clip_id!r} under "
            f"{cfg.sources.dir!r}"
        )
        return result
    plan = load_plan(job_dir, label.clip_id)
    layout = load_layout(job_dir, label.clip_id)
    if plan is None or layout is None:
        result["status"] = "artifact-missing"
        result["problems"].append(
            "clip_plans.json/layout.json missing or the clip is absent "
            "from them"
        )
        return result

    # Candidate sourcing hierarchy (D-UR6A-3): persisted -> detection ->
    # honest cannot-compute.
    candidates = layout.candidates or []
    if candidates:
        result["candidate_source"] = "persisted layout.json candidates"
    else:
        clip_dir = job_dir / "clips" / label.clip_id
        vision = clip_dir / "vision.mp4"
        fps = _vision_fps(clip_dir)
        if vision.is_file() and fps:
            try:
                candidates, det_problems = detect_candidate_tracks(
                    cfg, vision, fps, stride
                )
                result["candidate_source"] = "in-process detection pass"
                result["problems"].extend(det_problems)
            except Exception as exc:  # noqa: BLE001 — honest per-clip
                result["problems"].append(f"detection pass failed: {exc}")
                candidates = []
        else:
            result["problems"].append(
                "no vision.mp4/manifest for an in-process detection pass — "
                "re-layout the job first"
            )
    if not candidates:
        result["status"] = "no-candidates"
        return result

    two_person = "two" in label.category.lower()
    pin = pick_pin(candidates, label.present, two_person=two_person)
    result["pin_ids"] = pin["ids"]
    result["coverage"] = pin["coverage"]
    if not pin["ids"]:
        result["status"] = "cannot-pin"
        result["problems"].extend(pin["problems"])
        return result

    # Read-only discipline (D-UR6A-1): selection rides an in-memory COPY.
    plan_pinned = plan.model_copy(
        update={"selection": SubjectSelection(track_ids=list(pin["ids"]))}
    )
    try:
        cut_start, cut_end = overrides.effective_cut(plan)
    except Exception as exc:  # noqa: BLE001
        cut_start, cut_end = plan.start, plan.end
        result["problems"].append(f"effective_cut refused ({exc}); using plan window")
    delta = cut_start - plan.start
    try:
        t0 = time.perf_counter()
        keys, spans, _focus = rerender_mod._compile_subject_path(
            plan_pinned, layout, job_dir, cut_start, cut_end
        )
        segments = rerender_mod.resolve_subject_timeline(
            plan_pinned, layout, job_dir, cut_start, cut_end
        )
        result["g5_s"] = time.perf_counter() - t0
    except Exception as exc:  # noqa: BLE001 — a clip that cannot compile
        result["status"] = "compile-failed"
        result["problems"].append(f"subject compile failed: {exc}")
        return result

    bounds = rerender_mod._subject_shot_bounds(job_dir, plan_pinned, delta)
    tracks_by_id = {c.track_id: c for c in candidates}
    shifted = {
        tid: CandidateTrack(
            track_id=c.track_id, class_label=c.class_label,
            boxes=[(b[0] + delta, *b[1:]) for b in c.boxes],
        )
        for tid, c in tracks_by_id.items()
    }
    result["g1"] = lockon_metrics(
        keys, shifted, list(pin["ids"]), _shift(label.present, delta),
        source_w=layout.source_width, source_h=layout.source_height,
        step=SAMPLE_STEP_S, tol=DETECT_TOL_S,
    )
    result["g3"] = loss_metrics(
        spans, _shift(label.lost, delta), keys,
        source_w=layout.source_width, source_h=layout.source_height,
        loss_gap_s=subject_core.LOSS_GAP_S,
    )
    if result["g3"]["garbage"]:
        result["problems"].extend(
            f"silent garbage in compiled keys: {g}" for g in result["g3"]["garbage"]
        )
    result["g4"] = switch_alignment(
        segments, bounds, _shift(label.speaker_ranges, delta),
        label.speaker_parseable,
    )

    # Per-clip verdict from the FROZEN §4 bars (honest N/A where a gate
    # cannot be computed — never a silent pass).
    gates: dict[str, object] = {}
    g1f = result["g1"]["fraction"]
    gates["G1"] = (
        "n/a" if g1f is None else ("pass" if g1f >= G1_BAR else "fail")
    )
    gates["G3"] = (
        "pass" if result["g3"]["passed"] and not result["g3"]["garbage"]
        else "fail"
    )
    g4f = result["g4"]["fraction"]
    gates["G4"] = (
        "n/a" if g4f is None else ("pass" if g4f >= G4_BAR else "fail")
    )
    g5 = result["g5_s"]
    gates["G5"] = "pass" if (g5 is not None and g5 < G5_BAR_S) else "fail"
    result["gates"] = gates
    result["verdict"] = (
        "FAIL" if "fail" in gates.values() else "PASS"
    )
    return result


# ---------------------------------------------------------------------------
# dry-run (D-UR6A-9 — plumbing proof, NOT a verdict)
# ---------------------------------------------------------------------------

def run_dry_result() -> dict:
    """Synthetic in-memory scenario through the REAL compile machinery.

    Two pinned subjects (track 1 present 0–5 s, track 0 5–10 s) with a
    shot boundary at 4.0/8.0 in a THROWAWAY temp shots.json; runs
    pick_pin -> resolve_targets -> _compile_subject_path -> G1/G3/G4/G5.
    Nothing in the data root is read or written."""
    import tempfile

    from clipper import rerender as rerender_mod

    with tempfile.TemporaryDirectory(prefix="ur6-dry-") as tmp:
        job_dir = Path(tmp) / "job"
        job_dir.mkdir(parents=True)
        (job_dir / "shots.json").write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "shots": [
                        {"start": 0.0, "end": 4.0},
                        {"start": 4.0, "end": 8.0},
                        {"start": 8.0, "end": 10.0},
                    ],
                }
            ),
            encoding="utf-8",
        )
        base_plan = ClipPlan(
            clip_id="dry-clip01", job_id="dry-job", start=0.0, end=10.0,
            layout="face_track", crop_path=[], weighted_score=0.0,
            title="dry-run synthetic clip", hook_overlay="",
            description="", hashtags=[],
        )
        assert base_plan.selection is None  # read-only fence input
        candidates = [
            CandidateTrack(
                track_id=1, class_label="person",
                boxes=[(float(i), 0.45, 0.2, 0.12, 0.4) for i in range(0, 5)],
            ),
            CandidateTrack(
                track_id=0, class_label="person",
                boxes=[(float(i), 0.55, 0.2, 0.12, 0.4) for i in range(5, 10)],
            ),
        ]
        layout = ClipLayoutArtifact(
            clip_id="dry-clip01", layout="face_track", source_width=1920,
            source_height=1080, native_fps=10.0, tracks=[],
            face_track_count=0, detector="ur6-dry", layout_source="auto",
            candidates=candidates,
        )
        label = ClipLabel(
            clip_id="dry-clip01", job_hint=None, category="two-person",
            present=[(0.0, 8.0)], lost=[],
            speaker_raw="A: 0-4.5, B: 4.5-8", speaker_ranges=[(4.0, 8.0)],
            speaker_parseable=True, filled=True,
        )
        pin = pick_pin(candidates, label.present, two_person=True)
        plan_pinned = base_plan.model_copy(
            update={"selection": SubjectSelection(track_ids=list(pin["ids"]))}
        )
        t0 = time.perf_counter()
        keys, spans, _focus = rerender_mod._compile_subject_path(
            plan_pinned, layout, job_dir, 0.0, 10.0
        )
        segments = rerender_mod.resolve_subject_timeline(
            plan_pinned, layout, job_dir, 0.0, 10.0
        )
        latency = time.perf_counter() - t0
        bounds = rerender_mod._subject_shot_bounds(job_dir, plan_pinned, 0.0)
        g1 = lockon_metrics(
            keys, {c.track_id: c for c in candidates}, pin["ids"],
            label.present, source_w=1920, source_h=1080,
        )
        g3 = loss_metrics(
            spans, label.lost, keys, source_w=1920, source_h=1080,
            loss_gap_s=1.0,
        )
        g4 = switch_alignment(segments, bounds, label.speaker_ranges, True)
        result = {
            "clip_id": label.clip_id,
            "job_hint": None,
            "category": label.category,
            "status": "ok",
            "problems": [],
            "candidate_source": "synthetic (dry-run)",
            "pin_ids": pin["ids"],
            "coverage": pin["coverage"],
            "g1": g1, "g3": g3, "g4": g4, "g5_s": latency,
            "gates": {},
            "verdict": None,
        }
        untouched = base_plan.selection is None
    return {
        "dry_run": True,
        "clips": [result],
        "plan_selection_untouched": untouched,
    }


def run_dry() -> str:
    result = run_dry_result()
    return build_report([], result["clips"], dry_run=True)


# ---------------------------------------------------------------------------
# report (D-UR6A-8 — NO-GO-safe; §8-ready)
# ---------------------------------------------------------------------------

def _fmt_pct(fraction: float | None) -> str:
    return "n/a" if fraction is None else f"{fraction * 100:.0f}%"


def _result_row(r: dict) -> str:
    g1 = r.get("g1") or {}
    g3 = r.get("g3") or {}
    g4 = r.get("g4") or {}
    pins = ", ".join(str(i) for i in r.get("pin_ids") or []) or "—"
    g3_cell = (
        "—"
        if not g3
        else (
            "pass"
            if g3.get("passed") and not g3.get("garbage")
            else "FAIL"
        )
    )
    g5 = r.get("g5_s")
    g5_cell = "—" if g5 is None else f"{g5:.2f}s"
    return (
        f"| `{r['clip_id']}` | {r.get('category') or '—'} | "
        f"{r.get('status')} | {pins} | "
        f"{_fmt_pct(g1.get('fraction'))} | {g3_cell} | "
        f"{_fmt_pct(g4.get('fraction'))} | {g5_cell} | "
        f"{r.get('verdict') or '—'} |"
    )


def build_report(
    labels: list[ClipLabel], results: list[dict], *, dry_run: bool = False
) -> str:
    """Markdown report. UNFILLED worksheet => verdict PENDING and an
    explicit "this is NOT a NO-GO" (D-UR6A-8) — a missing label can
    never masquerade as a failed criterion."""
    now = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    lines: list[str] = []
    if dry_run:
        lines.append("# UR-6 subject-track eval — DRY-RUN report\n")
        lines.append(
            "> **DRY-RUN — plumbing proof, NOT a verdict.** Synthetic "
            "in-memory scenario through the real compile machinery; no "
            "real clip was evaluated.\n"
        )
    else:
        lines.append("# UR-6 subject-track eval report\n")
        lines.append(f"generated {now} by `scripts/ur6_eval.py`\n")

    filled = [lab for lab in labels if lab.filled]
    all_filled = bool(labels) and len(filled) == len(labels)
    evaluated = [r for r in results if r.get("status") == "ok"]
    failures = [r for r in evaluated if r.get("verdict") == "FAIL"]

    if dry_run:
        verdict = "DRY-RUN — plumbing proof, NOT a verdict"
    elif not labels:
        verdict = (
            "VERDICT: PENDING — the worksheet has no clip rows at all. "
            "This is NOT a NO-GO; it is an unanswered question."
        )
    elif not all_filled:
        verdict = (
            f"VERDICT: PENDING — {len(labels) - len(filled)}/{len(labels)} "
            "worksheet clips are not fully labeled (CATEGORY + PRESENT "
            "required). This is NOT a NO-GO — an unfilled label can never "
            "masquerade as a failed criterion."
        )
    elif not evaluated:
        verdict = (
            "VERDICT: PENDING — labels exist but no clip could be "
            "evaluated (see per-clip rows for the concrete blocker). "
            "This is NOT a NO-GO."
        )
    elif failures:
        verdict = (
            f"VERDICT: NO-GO CANDIDATE — {len(failures)} evaluated clip(s) "
            "failed a FROZEN §4 bar; user reviews the rows below before "
            "recording the verdict."
        )
    else:
        verdict = (
            "VERDICT: GO CANDIDATE — all evaluated clips passed every "
            "computable FROZEN §4 bar; user review + §8 paste finalize it."
        )
    lines.append(f"**{verdict}**\n")

    lines.append("## Frozen §4 bar reference (G-criteria untouched)\n")
    lines.append(
        f"- **G1 lock-on** ≥ {G1_BAR:.0%} of sampled PRESENT times\n"
        f"- **G3 honest loss** every LOST range > LOSS_GAP_S covered by a "
        "named DegradedSpan; silent garbage = fail\n"
        f"- **G4 multi-subject** ≥ {G4_BAR:.0%} interior switches at shot "
        "boundaries or labeled SPEAKER ranges\n"
        f"- **G5 latency** pin → crop_path < {G5_BAR_S:g} s\n"
        "- **G2/G6** face-path byte-identity + model integrity — reported "
        "from the suite pins / model hash (below)\n"
    )

    lines.append("## Per-clip results\n")
    if results:
        lines.append(
            "| clip | category | status | pin | G1 | G3 | G4 | G5 | verdict |"
        )
        lines.append("|---|---|---|---|---|---|---|---|---|")
        for r in results:
            lines.append(_result_row(r))
        lines.append("")
        for r in results:
            if r.get("problems"):
                lines.append(f"- `{r['clip_id']}`: " + "; ".join(r["problems"]))
        lines.append("")
    else:
        lines.append("(nothing evaluated yet)\n")

    # Worksheet readiness — EVERY clip_id from the worksheet appears.
    if labels:
        lines.append("## Worksheet readiness\n")
        for lab in labels:
            state = "FILLED" if lab.filled else "blank"
            extra = f" ({'; '.join(lab.problems)})" if lab.problems else ""
            lines.append(
                f"- `{lab.clip_id}` — {state}"
                f"{'' if lab.job_hint is None else ' · job ' + lab.job_hint}"
                f"{extra}"
            )
        lines.append("")

    if dry_run:
        lines.append(
            "\n---\n*End of dry-run proof — rerun without `--dry-run` "
            "against the filled worksheet for the real verdict.*\n"
        )
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# G2/G6 auxiliary checks + CLI
# ---------------------------------------------------------------------------

def _run_pins() -> dict:
    """--pins: upgrade G2/G6 from 'reported' to 'run now' by executing
    the UR test subset (CPU-only)."""
    files = [str(_REPO_ROOT / f) for f in _UR_PIN_FILES]
    existing = [f for f in files if Path(f).is_file()]
    if not existing:
        return {"ok": False, "summary": "UR pin files not found"}
    proc = subprocess.run(  # noqa: S603 — fixed argv, repo venv python
        [sys.executable, "-m", "pytest", "-q", *existing],
        capture_output=True, text=True, cwd=str(_REPO_ROOT),
    )
    tail = ""
    for line in reversed(proc.stdout.strip().splitlines()):
        if line.strip():
            tail = line.strip()
            break
    return {"ok": proc.returncode == 0, "summary": tail or "no pytest output"}


def _model_hash_line(cfg) -> str:
    path = Path(cfg.subjects.model_path)
    if not path.is_file():
        return (
            f"G6: YOLO model ABSENT at {cfg.subjects.model_path!r} — "
            "`bash scripts/install_models.sh` (never auto-downloaded)"
        )
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    state = "MATCHES" if digest == YOLO_SHA256 else (
        f"MISMATCH (install_models.sh pin is {YOLO_SHA256[:16]}…)"
    )
    return f"G6: model sha256 {digest[:16]}… {state}"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--labels", default="docs/spec/ur6-labels.md",
        help="filled labeling worksheet (default: the repo copy)",
    )
    parser.add_argument("--out", default=None, help="write the report here")
    parser.add_argument(
        "--dry-run", action="store_true",
        help="synthetic plumbing proof — NOT a verdict (D-UR6A-9)",
    )
    parser.add_argument(
        "--pins", action="store_true",
        help="run the UR test subset now for the G2/G6 rows",
    )
    parser.add_argument(
        "--clip", action="append", default=[],
        help="restrict to this clip_id (repeatable)",
    )
    parser.add_argument(
        "--stride", type=int, default=1,
        help="detection-pass frame stride (1 = every frame)",
    )
    args = parser.parse_args(argv)

    if args.dry_run:
        report = run_dry()
        if args.out:
            Path(args.out).write_text(report, encoding="utf-8")
            print(f"wrote {args.out}")
        print(report.splitlines()[0])
        return 0

    from clipper.config import Config

    cfg = Config.load_config()
    worksheet = _REPO_ROOT / args.labels
    if not worksheet.is_file():
        print(f"worksheet not found: {worksheet}", file=sys.stderr)
        return 2
    labels = parse_worksheet(worksheet.read_text(encoding="utf-8"))
    if args.clip:
        wanted = set(args.clip)
        labels = [lab for lab in labels if lab.clip_id in wanted]

    results: list[dict] = []
    for lab in labels:
        if not lab.filled and not lab.problems:
            continue  # fully blank rows ride as readiness only
        print(f"evaluating {lab.clip_id} ({lab.category or 'blank'})…")
        results.append(evaluate_label(lab, cfg, stride=max(1, args.stride)))

    report = build_report(labels, results)
    if args.pins:
        pin_status = _run_pins()
        report = report.replace(
            "## Frozen §4 bar reference",
            f"_pins: {pin_status['summary']}_",
            1,
        )
    report += "\n" + _model_hash_line(cfg) + "\n"
    if args.out:
        Path(args.out).write_text(report, encoding="utf-8")
        print(f"wrote {args.out}")
    else:
        print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
