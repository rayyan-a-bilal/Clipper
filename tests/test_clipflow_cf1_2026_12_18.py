"""CF-1 pins — the clip-duration fence is DEAD (clip-flow card
`docs/spec/cards/clip-flow-simplify-2026-12-18.md` §CF-1, verdicts
D-CF-1-1…7; milestone decision `docs/spec/m5.md` D-M5-CF1-1; audit
`docs/spec/clipflow-audit-2026-12-18.md` F1/D-CF-0a).

The surviving validity law is `start < end` (+ the full-sentence rule in
`refine_cut` for auto cuts). `MIN_CLIP_S`/`MAX_CLIP_S` live on as
quick_split/candidate windowing POLICY only; `LEGACY_MIN_CLIP_S` and the
`legacy_ok` grandfathering die with the fence; the client mirrors
(clip-editor `gate` blob, `lib/manualclip.ts` 30–180 verdict law) are
removed.

Acceptance (D-CF-1-6): a 10 s clip creates / trims / rerenders with ZERO
CutError paths — CPU only (TestClient + fixture adapters, no GPU, no
browser, no network).
"""


import json
import re
import subprocess
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from clipper import cuts, qc_actions
from clipper.adapters import qc as qc_adapters
from clipper.models import Candidate, ScoredClip, Sentence, Word
from tests import test_m9g_mutations as m9g
from tests.test_m9g_mutations import C1, JOB

REPO = Path(__file__).resolve().parent.parent
UI_SRC = REPO / "src" / "clipper" / "web" / "ui" / "src"
MANUALCLIP_TS = UI_SRC / "lib" / "manualclip.ts"
# CF-5 re-aim (D-CF-5-5): the clamp law left the retired editor page
# and lives on in the TrimTrack component it folded into ReframeStage.
EDITOR_TSX = UI_SRC / "components" / "TrimTrack.tsx"
STUDIO_TSX = UI_SRC / "pages" / "StudioPage.tsx"

C3 = f"{JOB}-clip03"  # the slot a new window-clip takes in the m9g tree


@pytest.fixture
def env(tmp_path: Path, monkeypatch):
    return m9g.env.__wrapped__(tmp_path, monkeypatch)


@pytest.fixture
def client(env):
    with TestClient(env["app"]) as c:
        yield c


def _plans(env_env: dict) -> dict:
    art = qc_adapters.read_clip_plans(env_env["data"] / "jobs" / JOB)
    return {p.clip_id: p for p in art.plans}


def _service_conn(env_env: dict):
    return env_env["db"].get_connection()


# ---------------------------------------------------------------------------
# 1. Pure — cuts.refine_cut (D-CF-1-1: only start < end + full sentence)
# ---------------------------------------------------------------------------


def _corpus(n: int = 30):
    """Sentences tile [2i, 2i+2]; words span the sentence exactly, so
    word padding keeps single sentences FULLY contained (the refine law
    requires >= 1 full sentence inside the refined span)."""
    sentences: list[Sentence] = []
    words: list[Word] = []
    for i in range(n):
        s_start = 2.0 * i
        s_end = 2.0 * i + 2.0
        words.append(Word(start=s_start, end=s_end, text=f"w{i}", prob=0.99))
        sentences.append(
            Sentence(
                start=s_start,
                end=s_end,
                text=f"this is sentence number {i}",
                word_idx=(i, i),
            )
        )
    return sentences, words


def _refine(cand: Candidate, score: ScoredClip, corpus=None, duration: float = 60.0):
    sentences, words = corpus if corpus is not None else _corpus()
    return cuts.refine_cut(
        cand, score, sentences, words, [], [], duration,
    )


def _cand(start: float, end: float) -> Candidate:
    return Candidate(
        cand_id="cut-1", start=start, end=end,
        sentence_range=(0, max(1, int(end // 2))), cheap_score=0.5,
    )


def _score(start: float, end: float) -> ScoredClip:
    return ScoredClip(
        cand_id="cut-1", hook=10, payoff=10, self_contained=10,
        emotion=0, clarity=0, suggested_in=start, suggested_out=end,
        reject_reason=None,
    )


def test_refine_cut_accepts_a_short_clip():
    """D-CF-1-1: the old `too short` drop is DEAD — a ~2 s single-
    sentence suggestion is a VALID cut now."""
    start, end = _refine(_cand(5.0, 30.0), _score(12.1, 13.9))
    assert start < end
    assert end - start < cuts.MIN_CLIP_S  # below the POLICY floor — still valid


def test_refine_cut_accepts_a_long_clip():
    """D-CF-1-1: the old `too long` drop is DEAD — a >180 s span is a
    VALID cut (D-CF-0a: clips of ANY length)."""
    corpus = _corpus(120)  # covers to ~240s
    cand = Candidate(
        cand_id="cut-1", start=2.0, end=200.0, sentence_range=(0, 10),
        cheap_score=0.5,
    )
    start, end = _refine(cand, _score(0.3, 250.0), corpus=corpus, duration=250.0)
    assert start < end
    assert end - start > cuts.MAX_CLIP_S  # above the POLICY cap — still valid


def test_refine_cut_still_rejects_inverted_and_sentenceless():
    """The SURVIVING laws: start < end and >= 1 full sentence."""
    with pytest.raises(cuts.CutError, match="inverted"):
        _refine(_cand(10.0, 30.0), _score(20.0, 5.0))
    # suggestion wedged between two sentence ends — no FULL sentence fits
    with pytest.raises(cuts.CutError, match="no full sentence"):
        _refine(_cand(5.0, 30.0), _score(10.1, 10.2))


# ---------------------------------------------------------------------------
# 2. Pure — overrides.effective_cut (D-CF-1-1/-2)
# ---------------------------------------------------------------------------


def _plan(start: float, end: float):
    from clipper.models import ClipPlan, Layout

    return ClipPlan(
        clip_id="cf1-clip01", job_id="cf1", start=start, end=end,
        layout=Layout.center_crop, crop_path=[], weighted_score=0.0,
        title="t", description="", hashtags=[], status="pending_qc",
    )


def test_effective_cut_accepts_any_length():
    from clipper.overrides import effective_cut

    assert effective_cut(_plan(100.0, 110.0)) == (100.0, 110.0)  # 10 s
    assert effective_cut(_plan(0.0, 500.0)) == (0.0, 500.0)  # 500 s
    with pytest.raises(cuts.CutError, match="inverted"):
        effective_cut(_plan(50.0, 40.0))


def test_effective_cut_legacy_ok_parameter_is_gone():
    """D-CF-1-2: the grandfathering dies WITH the fence — no keyword."""
    from clipper.overrides import effective_cut

    with pytest.raises(TypeError):
        effective_cut(_plan(100.0, 110.0), legacy_ok=True)


def test_legacy_constant_is_deleted_and_policy_constants_survive():
    """D-CF-1-2: LEGACY_MIN_CLIP_S is gone; MIN/MAX live on as POLICY
    (quick_split packing + candidate window generation depend on them)."""
    assert not hasattr(cuts, "LEGACY_MIN_CLIP_S")
    assert cuts.MIN_CLIP_S == 30.0
    assert cuts.MAX_CLIP_S == 180.0


def test_quick_split_policy_is_unchanged():
    """D-CF-1-3: the chunking POLICY is byte-identical — quick_split
    still packs toward 30–180 s windows (its output is never REJECTED
    for length, but nothing about the packing changed either)."""
    from clipper.quick_split import quick_split_windows

    class S:
        def __init__(self, start, end):
            self.start, self.end = start, end

    sentences = [S(2.0 * i, 2.0 * i + 1.6) for i in range(60)]  # to 120s
    windows = quick_split_windows(sentences)
    assert windows
    for w in windows:
        assert w.end - w.start <= cuts.MAX_CLIP_S + 1e-9


# ---------------------------------------------------------------------------
# 3. Service + mirrors — the acceptance chain (D-CF-1-6)
# ---------------------------------------------------------------------------


def test_ten_second_window_creates_a_clip(env):  # noqa: ANN001
    """D-CF-1-6: `create_clip_from_window` on a 10 s window — the old
    D-V0-2 strict gate refused it ("too short"); now it creates."""
    conn = _service_conn(env)
    plan = qc_actions.create_clip_from_window(
        JOB, 10.0, 20.0, None, env["cfg"], conn
    )
    assert plan.clip_id == C3
    assert (plan.start, plan.end) == (10.0, 20.0)
    assert plan.force_reason == "manual window pick"


def test_mirror_creates_a_ten_second_clip(env, client):  # noqa: ANN001
    r = client.post(
        f"/api/ui/jobs/{JOB}/clip-from-window",
        json={"start": 10.0, "end": 20.0},
    )
    assert r.status_code == 200, r.text
    assert C3 in _plans(env)
    assert _plans(env)[C3].end - _plans(env)[C3].start == pytest.approx(10.0)


def test_mirror_trim_accepts_a_ten_second_window(env, client):  # noqa: ANN001
    """D-CF-1-6: the trim mirror on a sub-30 s window — the old
    `too short` 422 is DEAD; the manual cut saves."""
    r = client.post(f"/api/ui/clips/{C1}/trim", data={"start": "40", "end": "48"})
    assert r.status_code == 200, r.text
    assert r.json()["ok"] is True
    plan = _plans(env)[C1]
    assert (plan.manual_start, plan.manual_end) == (40.0, 48.0)


def test_clip_editor_envelope_has_no_gate_blob(env, client):  # noqa: ANN001
    """D-CF-1-4: the `gate` {min_s, max_s} fence blob is GONE from the
    clip-editor envelope (additive-removal, SX-6 precedent)."""
    r = client.get(f"/api/ui/clips/{C1}/editor")
    assert r.status_code == 200
    body = r.json()
    assert "gate" not in body
    # the effective-cut channel still works (and is fence-free)
    assert body["clip"]["effective_cut"] is not None


# ---------------------------------------------------------------------------
# 4. Rerender consumes a 10 s clip with zero CutError paths (D-CF-1-6)
# ---------------------------------------------------------------------------


def test_ten_second_clip_rerenders_without_cut_error(tmp_path, monkeypatch):
    """D-CF-1-6: `rerender_clip` on a 10 s plan (manual trim included)
    completes through the fake adapter — the fence never fires."""
    import clipper.rerender as rer
    from clipper.config import Config, PathsConfig
    from clipper.db import Database
    from clipper.models import (
        ClipLayoutArtifact,
        Layout,
        ProbeResult,
        Word,
        WordsArtifact,
    )

    job_id = "job-cf1"
    clip_id = f"{job_id}-clip01"
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    monkeypatch.delenv("CLIPPER_DATA_DIR", raising=False)
    monkeypatch.delenv("CLIPPER_PATHS_DATA_DIR", raising=False)
    cfg = Config(paths=PathsConfig(data_dir=str(data_dir)))
    db = Database(cfg)
    assert db.create_job(job_id, "/tmp/cf1-source.mp4", "client", "science")
    job_dir = cfg.resolved_data_dir / "jobs" / job_id
    clip_dir = job_dir / "clips" / clip_id
    clip_dir.mkdir(parents=True)

    plan_dict = {
        "clip_id": clip_id, "job_id": job_id,
        "start": 100.0, "end": 110.0,  # a 10 s window — below every dead fence
        "manual_start": 101.0, "manual_end": 108.0,  # 7 s manual trim
        "layout": "face_track", "crop_path": [],
        "weighted_score": 8.0, "title": "t", "description": "",
        "hashtags": [], "status": "pending_qc",
    }
    from clipper.models import ClipPlan

    plan = ClipPlan.model_validate(plan_dict)
    conn = db.get_connection()
    conn.execute(
        "INSERT INTO clips (clip_id, job_id, plan_json, status, "
        "created_at, updated_at) VALUES (?, ?, ?, ?, "
        "datetime('now'), datetime('now'))",
        (clip_id, job_id, plan.model_dump_json(), plan.status),
    )
    conn.commit()

    src = tmp_path / "src.mp4"
    src.write_bytes(b"fake-video")
    conn.execute("UPDATE jobs SET source_path=? WHERE job_id=?", (str(src), job_id))
    conn.commit()

    words = [
        Word(start=100.0 + i, end=100.4 + i, text=f"w{i}", prob=0.9)
        for i in range(12)
    ]
    (job_dir / "words.json").write_text(
        WordsArtifact(schema_version=1, words=words).model_dump_json(indent=2)
        + "\n",
        encoding="utf-8",
    )
    (job_dir / "probe.json").write_text(
        ProbeResult(
            duration_s=600.0, width=1920, height=1080, fps=30.0,
            vcodec="h264", acodec="aac", has_audio=True, size_bytes=1,
        ).model_dump_json(indent=2)
        + "\n",
        encoding="utf-8",
    )
    (clip_dir / "layout.json").write_text(
        ClipLayoutArtifact(
            clip_id=clip_id, layout=Layout.face_track,
            source_width=1920, source_height=1080, native_fps=30.0,
            tracks=[], face_track_count=0, detector="", layout_source="auto",
        ).model_dump_json(indent=2)
        + "\n",
        encoding="utf-8",
    )

    class FakeAdapter:
        def __init__(self):
            self.calls: list[tuple] = []

        def _write(self, dst: str, tag: str) -> str:
            path = Path(dst)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(tag.encode())
            return dst

        def render_mezzanine(self, source, plan, layout, dst, cfg, **kw):
            self.calls.append(("mezzanine", plan.start, plan.end))
            return self._write(dst, "MEZZ")

        def extract_audio(self, source, start, end, dst):
            self.calls.append(("audio", start, end))
            return self._write(dst, "AUD")

        def compose_final(self, mezz, audio, ass, dst, cfg):
            from clipper.models import RenderArtifact

            self.calls.append(("compose", ass))
            self._write(dst, "FINAL")
            return RenderArtifact(
                clip_id="placeholder", mezzanine_path=mezz,
                audio_path=audio, captions_path=ass, final_path=dst,
                thumbnail_path=dst + ".thumb", width=1080, height=1920,
                fps=30.0, duration_s=7.0, encoder="h264_nvenc",
                hwaccel="nvdec", render_seconds=1.0,
            )

        def make_thumbnail(self, final, dst):
            self.calls.append(("thumbnail", final))
            return self._write(dst, "THUMB")

    adapter = FakeAdapter()
    monkeypatch.setattr(rer, "get_render_adapter", lambda cfg: adapter)

    result = rer.rerender_clip(clip_id, cfg, conn)  # must NOT raise CutError

    assert adapter.calls  # the render chain actually ran
    audio_calls = [c for c in adapter.calls if c[0] == "audio"]
    assert audio_calls and audio_calls[0][1:] == (101.0, 108.0)
    assert result is not None


# ---------------------------------------------------------------------------
# 5. Frontend — manualclip.ts verdict law over the REAL TS (D-CF-1-5)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
def node_mc():
    """Run the REAL manualclip.ts under node --experimental-strip-types."""
    with tempfile.NamedTemporaryFile(
        "w", suffix=".mts", delete=False, dir=REPO
    ) as f:
        f.write(
            "import { MIN_DRAG_S, clampWindow, windowVerdict, chipVerdict, "
            "okChips, appendChip } from './src/clipper/web/ui/src/lib/manualclip.ts';\n"
            "const w = (s: number, e: number) => ({ id: 1, start: s, end: e });\n"
            "console.log(JSON.stringify({\n"
            "  minDrag: MIN_DRAG_S,\n"
            "  v10: windowVerdict(0, 10),\n"
            "  v60: windowVerdict(0, 60),\n"
            "  v400: windowVerdict(0, 400),\n"
            "  vSub: windowVerdict(0, 0.4),\n"
            "  vEdge: windowVerdict(0, MIN_DRAG_S),\n"
            "  chip10: chipVerdict(w(0, 10)),\n"
            "  chip400: chipVerdict(w(0, 400)),\n"
            "  ok: okChips([w(0, 3), w(0, 10), w(0, 400)]).length,\n"
            "  clamp: clampWindow(30, 60, 0),\n"
            "}));\n"
        )
        path = f.name
    try:
        proc = subprocess.run(
            ["node", "--experimental-strip-types", path],
            capture_output=True, text=True, cwd=REPO, timeout=60,
        )
        assert proc.returncode == 0, proc.stderr
        return json.loads(proc.stdout)
    finally:
        Path(path).unlink(missing_ok=True)


def test_manualclip_fence_is_dead_over_the_real_ts(node_mc):
    """D-CF-1-5: any positive length is 'ok' — only the sub-click drag
    backstop remains; nothing is ever 'too long'."""
    assert node_mc["v10"] == "ok"
    assert node_mc["v60"] == "ok"
    assert node_mc["v400"] == "ok"  # no cap, ever
    assert node_mc["vSub"] == "too-short"  # click-law backstop only
    assert node_mc["vEdge"] == "ok"
    assert node_mc["chip10"] == "ok"
    assert node_mc["chip400"] == "ok"
    assert node_mc["ok"] == 3
    assert node_mc["clamp"] == {"start": 0, "end": 0}


def _strip_comments(src: str) -> str:
    src = re.sub(r"/\*.*?\*/", "", src, flags=re.DOTALL)
    src = re.sub(r"^\s*(//|#).*", "", src, flags=re.MULTILINE)
    return src


def test_manualclip_source_has_no_fence_mirror():
    """D-CF-1-5: the cuts-constant mirror is GONE (there is no fence
    left to mirror — the old parity pin retires with it)."""
    src = _strip_comments(MANUALCLIP_TS.read_text(encoding="utf-8"))
    assert "MIN_CLIP_S" not in src
    assert "MAX_CLIP_S" not in src
    assert "too-long" not in src


def test_editor_page_has_no_gate_fence():
    """D-CF-1-4, CF-5 re-aim (D-CF-5-5): the trim clamp law lives on in
    TrimTrack — it clamps to the WINDOW bounds only; no gate.min_s/
    gate.max_s reads, no fence copy."""
    src = _strip_comments(EDITOR_TSX.read_text(encoding="utf-8"))
    assert "gate.min_s" not in src
    assert "gate.max_s" not in src
    assert re.search(r"must be .*\{fmtTime\(gate", src) is None


def test_studio_copy_carries_no_fence_numbers():
    """D-CF-1-5: the studio manual-clip surface names no 30–180 fence."""
    src = STUDIO_TSX.read_text(encoding="utf-8")  # copy lives in comments/JSX too
    assert "30–180" not in src
    assert "MIN_CLIP_S" not in src
    assert "MAX_CLIP_S" not in src


def test_uimutate_has_no_gate_blob():
    """D-CF-1-4: the envelope builder no longer emits the fence blob
    (the job-stage gate body["gate"] is a different feature and stays)."""
    src = _strip_comments(
        (REPO / "src" / "clipper" / "web" / "uimutate.py").read_text(
            encoding="utf-8"
        )
    )
    assert '"min_s"' not in src
    assert '"max_s"' not in src
    assert "LEGACY_MIN_CLIP_S" not in src


# ---------------------------------------------------------------------------
# 6. Dist freshness + real-dist ban guard (shipped UI law)
# ---------------------------------------------------------------------------


def test_dist_is_not_older_than_src():
    """Shipped-UI law: the built dist is fresh AND passes the ban guard
    (the ONE webdist.py implementation — SP-4 law, thin call)."""
    from tests.webdist import UI_DIST, assert_dist_ban_clean

    assert UI_DIST.is_dir(), "web ui dist missing — run the build"
    dist_mtime = max(p.stat().st_mtime for p in UI_DIST.rglob("*") if p.is_file())
    newest_src = max(p.stat().st_mtime for p in UI_SRC.rglob("*") if p.is_file())
    assert dist_mtime >= newest_src, "dist is stale — rebuild the UI"
    assert_dist_ban_clean()
