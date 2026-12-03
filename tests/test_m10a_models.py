"""M10a — posting contract tests (CPU-only; imports only, no I/O, no net).

Covers docs/spec/m10.md decisions m10-1..m10-7 (unchanged) plus the M10-0
record **m10-10** as implemented in `src/clipper/models/posting_artifacts.py`
(models), `src/clipper/models/m9_models.py` (additive `JobOverrides.posting`),
`src/clipper/config.py` (`posting` section), and `src/clipper/posting.py`
(pure logic).

Binding constraints enforced here (M10-0 audit + resolutions):
- `ClipPlan` is NOT modified — no `"published"` added to `ClipPlan.status`,
  no `posting` field (m10-1/m10-2 invariant).
- `PostState` has NO `"scheduled"` (m10-7 stands); `scheduled_at` /
  `min_spacing_s` do not exist on any M10 model.
- `PostResult` is the m10-3 shape `(ok, posted_at, post_url, error)` —
  its draft `retryable` / `dry_run` extras are NOT on `PostResult` (NN-4);
  they live on `PostRecord`.
- No new pip deps; no network here (m10-3 fixture rule); `posting.py` is
  import-hygienic (pure — no filesystem/network/sqlite imports).
"""

import ast
import json
from pathlib import Path
from typing import get_args

import pytest
from pydantic import ValidationError

from clipper import posting
from clipper.config import Config
from clipper.models import (
    ClipPlan,
    Job,
    JobOverrides,
    Layout,
    PostingOverrides,
    PostPayload,
    PostPrivacy,
    PostRecord,
    PostResult,
    PostState,
)

# Frozen reference clock (ISO-8601 strings — the unit posting.py speaks).
T0 = "2026-12-02T00:00:00"
T_DUE = "2026-12-02T05:00:00"
T_NOW = "2026-12-02T01:00:00"


def _plan(**over) -> ClipPlan:
    base = {
        "clip_id": "abc-123",
        "job_id": "j1",
        "start": 0.0,
        "end": 9.0,
        "layout": Layout.center_crop,
        "crop_path": [],
        "weighted_score": 1.0,
        "title": "T",
        "hook_overlay": "",
        "description": "D",
        "hashtags": ["#a"],
        "status": "exported",
    }
    base.update(over)
    return ClipPlan(**base)


def _job(**over) -> Job:
    base = {
        "job_id": "j1",
        "source_path": "s.mp4",
        "client": "x",
        "niche": "y",
        "state": "done",
        "stages": {},
    }
    base.update(over)
    return Job(**base)


def _record(**over) -> PostRecord:
    base = {
        "id": "P1",
        "clip_id": "abc-123",
        "platform": "youtube_shorts",
        "state": "pending",
        "payload": PostPayload(
            clip_id="abc-123",
            platform="youtube_shorts",
            title="T",
            description="D",
            hashtags=["#a"],
            media_path="data/exports/j1/abc-123/final.mp4",
        ),
        "created_at": T0,
        "updated_at": T0,
    }
    base.update(over)
    return PostRecord(**base)


# ---------------------------------------------------------------------------
# m10-10 contract shape
# ---------------------------------------------------------------------------

def test_literal_sets_match_m10_10():
    assert set(get_args(PostPrivacy)) == {"private", "unlisted", "public"}
    assert set(get_args(PostState)) == {
        "pending",
        "posting",
        "published",
        "failed",
        "blocked",
        "cancelled",
        "dry_run",
        # m10-11 (M10c card, 2026-12-03 — later card supersedes NN-1 for
        # this value): explicit `--at` scheduling.
        "scheduled",
    }
    # NN-1 wording still stands for the FIELD names: no scheduled_at / min_spacing_s


def test_postpayload_shape_and_defaults():
    p = PostPayload(
        clip_id="c", platform="tiktok", title="t", description="d",
        hashtags=["#x"], media_path="m",
    )
    assert p.privacy == "private"  # safety default — never public by accident
    assert p.category_id is None
    # scheduled_at does NOT exist on the contract (stripped, NN-1)
    assert "scheduled_at" not in PostPayload.model_fields
    # round-trip
    assert PostPayload.model_validate_json(p.model_dump_json()) == p


def test_postrecord_shape_defaults_and_roundtrip():
    r = _record()
    assert r.schema_version == 1
    assert r.attempts == 0
    assert r.dry_run is True  # m10-10: default True
    assert r.platform_post_id is None
    assert r.last_error is None
    assert r.next_attempt_at is None
    assert r.published_at is None
    # retry / dry-run bookkeeping live on PostRecord, NOT PostResult (NN-4)
    assert "scheduled_at" not in PostRecord.model_fields
    rt = PostRecord.model_validate_json(r.model_dump_json())
    assert rt == r
    assert rt.schema_version == 1
    assert rt.payload.clip_id == "abc-123"


def test_postresult_is_m10_3_shape():
    # m10-3 authoritative: PostResult(ok, posted_at, post_url, error).
    assert set(PostResult.model_fields) == {
        "schema_version", "ok", "posted_at", "post_url", "error"
    }
    # draft extras are NOT on PostResult — they live on PostRecord.
    assert "retryable" not in PostResult.model_fields
    assert "dry_run" not in PostResult.model_fields
    pr = PostResult(ok=True, posted_at=T0, post_url="https://x/1")
    assert PostResult.model_validate_json(pr.model_dump_json()) == pr
    assert PostResult(ok=False, error="boom").post_url is None


def test_postingoverrides_boundaries():
    assert PostingOverrides(daily_cap=1).daily_cap == 1
    assert PostingOverrides(daily_cap=50).daily_cap == 50
    assert PostingOverrides(daily_cap=25).daily_cap == 25
    for bad in (0, 51, -1, 100):
        with pytest.raises(ValidationError):
            PostingOverrides(daily_cap=bad)
    assert PostingOverrides().daily_cap is None  # absent == unlimited
    with pytest.raises(ValidationError):
        PostingOverrides(privacy="publicx")
    # extra="forbid": stripped fields + typos must fail loudly (m10-10)
    for stripped in ("min_spacing_s", "scheduled_at"):
        with pytest.raises(ValidationError):
            PostingOverrides(**{stripped: 1})


def test_joboverrides_posting_is_additive():
    # old value (posting absent) still parses — backward compatible
    legacy = JobOverrides.model_validate_json(
        json.dumps({"style_id": "preset-a"})
    )
    assert legacy.posting is None
    # new value parses
    new = JobOverrides.model_validate_json(
        json.dumps({"posting": {"daily_cap": 3, "privacy": "unlisted"}})
    )
    assert new.posting.daily_cap == 3
    assert new.posting.privacy == "unlisted"
    # and the field genuinely exists on the model
    assert "posting" in JobOverrides.model_fields


def test_clipplan_is_not_modified():
    # m10-1/m10-2 invariant — no `posting` field on ClipPlan...
    assert "posting" not in ClipPlan.model_fields
    # ...and its status vocabulary is unchanged (no "published" literal)...
    assert set(get_args(ClipPlan.model_fields["status"].annotation)) == {
        "pending_qc", "approved", "rejected", "rendered", "exported",
    }
    # ...so a pre-M10 sample ClipPlan still round-trips byte-for-byte...
    old = _plan(status="approved")
    assert ClipPlan.model_validate_json(old.model_dump_json()) == old


def test_config_posting_section_defaults():
    # m10-4: `posting.adapter` config surface; v1 default is staging-only.
    cfg = Config()
    assert cfg.posting.adapter == "staging"
    assert cfg.posting.outbox_dir == "data/outbox"


# ---------------------------------------------------------------------------
# posting.is_eligible — m10-1 trigger truth table (m10-7 discipline)
# ---------------------------------------------------------------------------

def test_is_eligible_truth_table():
    # PASS
    assert posting.is_eligible(_plan(), _job(), True) == (True, [])
    assert posting.is_eligible(_plan(status="approved"), _job(), True) == (True, [])
    # FAIL: each status other than approved/exported
    for bad in ("pending_qc", "rejected", "rendered"):
        ok, reasons = posting.is_eligible(_plan(status=bad), _job(), True)
        assert ok is False and len(reasons) == 1 and bad in reasons[0]
    # FAIL: export final missing (m10-1)
    ok, reasons = posting.is_eligible(_plan(), _job(), False)
    assert ok is False and len(reasons) == 1
    # FAIL: job failed
    ok, reasons = posting.is_eligible(_plan(), _job(state="failed"), True)
    assert ok is False and len(reasons) == 1 and "job" in reasons[0]
    # multiple failures all reported (clean-error discipline)
    ok, reasons = posting.is_eligible(
        _plan(status="rejected"), _job(state="failed"), False
    )
    assert ok is False and len(reasons) == 3
    # never mutates ClipPlan.status (m10-7: no auto-approve)
    p = _plan(status="pending_qc")
    posting.is_eligible(p, _job(), True)
    assert p.status == "pending_qc"


# ---------------------------------------------------------------------------
# posting.build_payload — precedence + privacy default
# ---------------------------------------------------------------------------

def test_build_payload_precedence_and_defaults():
    # plan default only
    p = posting.build_payload(_plan(), "youtube_shorts", None, None)
    assert p.title == "T" and p.description == "D"
    assert p.hashtags == ["#a"] and p.privacy == "private"
    assert p.category_id is None
    assert p.media_path == "data/exports/j1/abc-123/final.mp4"

    # cfg default beats plan default for its own field, others fall to plan
    p = posting.build_payload(_plan(), "youtube_shorts", None, {"title": "CFG-T"})
    assert p.title == "CFG-T" and p.description == "D"

    # cfg can supply privacy + category_id
    p = posting.build_payload(
        _plan(), "tiktok", None, {"privacy": "public", "category_id": "c1"}
    )
    assert p.privacy == "public" and p.category_id == "c1"

    # job override beats cfg, beats plan
    ov = PostingOverrides(title="OV", privacy="unlisted", daily_cap=2)
    p = posting.build_payload(
        _plan(), "youtube_shorts", ov, {"description": "CFG"}
    )
    assert p.title == "OV" and p.privacy == "unlisted"
    assert p.description == "CFG" and p.hashtags == ["#a"]

    # privacy hard default stays "private" when nothing says otherwise
    for plat in ("youtube_shorts", "manual", "tiktok", "instagram"):
        assert (
            posting.build_payload(_plan(), plat, None, None).privacy == "private"
        )


# ---------------------------------------------------------------------------
# posting.next_due — cap + ordering + due-gate (frozen clock strings)
# ---------------------------------------------------------------------------

def test_next_due_cap_and_none_cases():
    rec = _record()
    assert posting.next_due([rec], T_NOW, None, 0) is rec
    assert posting.next_due([rec], T_NOW, 1, 1) is None  # cap reached
    assert posting.next_due([rec], T_NOW, 1, 0) is rec   # under cap
    assert posting.next_due([], T_NOW, None, 0) is None   # none due
    # not-yet-due record is excluded
    not_due = _record(next_attempt_at=T_DUE)
    assert posting.next_due([not_due], T_NOW, None, 0) is None
    # becomes due once now >= next_attempt_at
    assert posting.next_due([not_due], T_DUE, None, 0) is not_due
    # non-pending records are never due
    assert (
        posting.next_due([_record(state="failed")], T_NOW, None, 0) is None
    )


def test_next_due_ordering():
    rec = _record()
    lo = rec.model_copy(update={"clip_id": "zzz", "attempts": 2})
    hi = rec.model_copy(update={"clip_id": "aaa", "attempts": 5})
    earlier = rec.model_copy(
        update={"clip_id": "qqq", "next_attempt_at": "2026-12-02T00:00:00"}
    )
    later = rec.model_copy(
        update={
            "clip_id": "www",
            "next_attempt_at": "2026-12-02T00:30:00",
            "attempts": 9,
        }
    )
    # both backoff-less: lower attempts first
    assert posting.next_due([hi, lo], T_NOW, None, 0).clip_id == "zzz"
    # with backoff: earliest next_attempt_at first (even if more attempts)
    assert posting.next_due([later, earlier], T_NOW, None, 0).clip_id == "qqq"
    # no-backoff (never tried) is most urgent — ahead of any backoff row
    assert posting.next_due([lo, earlier], T_NOW, None, 0).clip_id == "zzz"


# ---------------------------------------------------------------------------
# posting.backoff_delay — monotonic + capped
# ---------------------------------------------------------------------------

def test_backoff_delay_monotonic_and_capped():
    d = [posting.backoff_delay(i, 60) for i in range(12)]
    assert d == sorted(d)
    assert d[0] == 60 and d[1] == 120
    assert d[-1] == posting.MAX_BACKOFF_S == 86400.0
    assert posting.backoff_delay(-3, 60) == 60   # clamps negative attempts
    assert posting.backoff_delay(5, -1) == 0     # clamps negative base


# ---------------------------------------------------------------------------
# posting.classify_error — retryable vs blocked
# ---------------------------------------------------------------------------

def test_classify_error_status_codes():
    for code in (500, 502, 503, 504, 408, 425, 429):
        assert posting.classify_error(code, "") == "retryable", code
    for code in (401, 403, 400, 404):
        assert posting.classify_error(code, "") == "blocked", code


def test_classify_error_no_status():
    assert posting.classify_error(None, "timeout") == "retryable"
    assert posting.classify_error(None, "Connection") == "retryable"  # case-insens
    assert posting.classify_error(None, "network") == "retryable"
    assert posting.classify_error(None, "format") == "blocked"
    assert posting.classify_error(None, "validation") == "blocked"
    # fail CLOSED: unknown exc kind is never auto-retried
    assert posting.classify_error(None, "TOTALLY_UNKNOWN_KIND") == "blocked"
    assert posting.classify_error(None, "") == "blocked"


# ---------------------------------------------------------------------------
# posting.can_transition — legal / illegal over the m10-10 PostState set
# ---------------------------------------------------------------------------

def test_can_transition_table():
    T = posting.can_transition
    for ok in [
        ("pending", "posting"),
        ("posting", "failed"),
        ("posting", "published"),
        ("posting", "blocked"),
        ("failed", "pending"),
        ("blocked", "pending"),
        ("dry_run", "pending"),
        ("pending", "cancelled"),
    ]:
        assert T(*ok), ok
    for bad in [
        ("pending", "published"),
        ("pending", "failed"),
        # terminal states: no out-edges (published/cancelled)
        ("published", "posting"),
        ("published", "pending"),
        ("published", "published"),
        ("cancelled", "pending"),
        ("cancelled", "posting"),
        # no skipping the attempt / no back-edges through posting
        ("posting", "pending"),
        ("failed", "failed"),
        ("dry_run", "published"),
    ]:
        assert not T(*bad), bad


# ---------------------------------------------------------------------------
# posting.py purity — import hygiene (zero I/O, no network, no sqlite)
# ---------------------------------------------------------------------------

def test_posting_module_is_pure_import_hygiene():
    src = Path(posting.__file__).read_text(encoding="utf-8")
    tree = ast.parse(src)
    top_mods = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                top_mods.add(a.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            if node.level and node.level > 0:
                top_mods.add("__relative__")
            elif node.module:
                top_mods.add(node.module.split(".")[0])
    allowed = {"__future__", "collections", "typing", "clipper", "__relative__"}
    forbidden = {
        "os", "sys", "io", "json", "pathlib", "urllib", "http", "socket",
        "sqlite3", "asyncio", "tempfile", "shutil", "subprocess", "requests",
        "time", "random", "threading", "multiprocessing",
    }
    leaked = top_mods & forbidden
    assert not leaked, f"I/O/network imports leaked: {leaked}"
    assert top_mods <= allowed, f"unexpected imports: {top_mods - allowed}"


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-v"]))
