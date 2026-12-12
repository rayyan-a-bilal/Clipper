"""M10a — PURE posting logic (docs/spec/m10.md: m10-1, m10-5, m10-7,
m10-10). Zero I/O by contract: this module imports ONLY `typing` and the
data contracts in `clipper.models` — no filesystem, no network, no
sqlite, no clock reads (the m10-12 export-root join is pure STRING
math — no `pathlib` import, the hygiene pin stays intact). "The clock"
arrives as the explicit `now` argument everywhere (tests pass a frozen
string).

Scope guard (M10a card): NO adapters, NO credentials, NO network calls,
NO worker, NO CLI, NO web, NO M0–M9 edits.

Recorded-decision constraints bound every function here (M10-0 audit +
resolutions, `docs/spec/m10.md`):
- `is_eligible` follows m10-1 (export is the ONLY trigger) under m10-7's
  "no auto-approval / no silent success" discipline; it NEVER mutates
  `ClipPlan.status`.
- NO `scheduled_at` / `min_spacing_s` field names anywhere (NN-1
  wording stands). **m10-11 (M10c card, 2026-12-03):** the `"scheduled"`
  STATE is in the vocabulary (explicit `--at` due time, `docs/spec/m10.md`
  §m10-11) — `next_due` honours it: a scheduled record is due once
  `next_attempt_at (= at)` has passed, exactly like the explicit-retry
  backoff gate.
- `classify_error` feeds the m10-10 `PostState` set (`retryable` → the
  item may be re-attempted via EXPLICIT `--retry`, m10-5; `blocked` →
  terminal for this item until a human re-queues it).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any, Literal

from clipper.models import (
    ClipPlan,
    Job,
    PostingOverrides,
    PostPayload,
    PostPlatform,
    PostRecord,
    PostState,
)

PostVerdict = Literal["retryable", "blocked"]

# m10-1: posting consumes an approved/exported clip; approve/reject stay
# explicit M9d actions (m10-7) — this is the read-side truth table only.
ELIGIBLE_CLIP_STATUSES = ("approved", "exported")

# m10-4/m10-1: the ONLY media source is the M9d export set
# `data/exports/<job_id>/<clip_id>/final.mp4` (byte-identical, copy-only).
EXPORT_FINAL_PATH_FMT = "data/exports/{job_id}/{clip_id}/final.mp4"

# backoff_delay cap (seconds) — one day; retry stays EXPLICIT (m10-5),
# this only spaces re-attempts, never schedules them.
MAX_BACKOFF_S = 86400.0

# classify_error — status-code classes (platform HTTP is the domain, kept
# here so adapters/CLI need no judgment; m10-3/m10-10 PostState feed).
RETRYABLE_STATUS_HINTS = (408, 425, 429)  # request-timeout / slow / rate-limit

# exc_kind (adapters pass lower-case exception class hints) → verdict.
RETRYABLE_EXC_KINDS = frozenset(
    {"timeout", "timed_out", "connection", "connection_error",
     "network", "dns", "reset", "unreachable", "eof"}
)
BLOCKED_EXC_KINDS = frozenset(
    {"authentication", "authorization", "forbidden", "unauthorized",
     "permission", "invalid", "validation", "format", "unsupported",
     "not_found"}
)

# Explicit state machine (m10-10 PostState + m10-11 scheduled/dry-run
# edges; m10-5 retry semantics: failed items go back to `pending` via
# EXPLICIT retry only; published + cancelled are terminal).
TRANSITIONS: dict[PostState, frozenset[PostState]] = {
    "pending": frozenset({"posting", "dry_run", "cancelled"}),
    "posting": frozenset({"published", "failed", "blocked", "dry_run"}),
    "failed": frozenset({"pending"}),
    "blocked": frozenset({"pending"}),
    "dry_run": frozenset({"pending"}),
    "cancelled": frozenset(),   # terminal — only a HUMAN re-queues it
    "published": frozenset(),   # terminal — never re-posted (m10-5)
    # m10-11 (M10c card): explicit `--at` scheduling — due once
    # `next_attempt_at (= at)` has passed.
    "scheduled": frozenset({"posting", "dry_run", "cancelled"}),
}


#: O1 (D-O1-4, 2026-12-12): the format warning copy — LANDSCAPE ONLY.
#: The Y2 live-proof lesson, in user language: YouTube files a 16:9
#: upload as a REGULAR video even on the shorts platform, and
#: TikTok/Reels are vertical-first. Every other format (and unknown /
#: None — zero-is-valid) warns NOTHING; the warning never BLOCKS a post.
_FORMAT_WARNINGS: dict[str, str] = {
    "landscape": (
        "Landscape (16:9) clip: YouTube will file it as a regular "
        "video instead of a Short, and TikTok/Reels are vertical-first "
        "— expect letterboxing. Re-render in a portrait format in the "
        "studio if that matters."
    ),
}


def format_warning(fmt: Any) -> str | None:
    """O1 (D-O1-4): additive posting warning for one format value.

    PURE + zero-is-valid: ``None`` for every format except
    ``landscape`` (and for unknown/None inputs — a missing format is
    an honest unknown, never a fake warning)."""
    if fmt is None:
        return None
    return _FORMAT_WARNINGS.get(str(fmt))


def is_eligible(
    plan: ClipPlan,
    job: Job,
    final_exists: bool,
    exports_root: object = None,
) -> tuple[bool, list[str]]:
    """Eligibility truth table (m10-1 trigger + m10-7 discipline).

    PASS: clip `status` is `approved` or `exported`, job state is NOT
    `failed`, and the export's `final.mp4` exists. Returns
    `(eligible, concrete_reasons)` — reasons are non-empty IFF not
    eligible, and NAME the failing check (clean-error discipline)."""
    reasons: list[str] = []
    if plan.status not in ELIGIBLE_CLIP_STATUSES:
        reasons.append(
            f"clip '{plan.clip_id}' status is '{plan.status}' — posting "
            f"requires 'approved' or 'exported' (m10-1: export is the "
            f"only trigger; approve/reject stay M9d, m10-7)"
        )
    if job.state == "failed":
        reasons.append(
            f"job '{job.job_id}' state is 'failed' — the pipeline itself "
            f"failed, so its clips are not postable (m10-1)"
        )
    if not final_exists:
        reasons.append(
            f"export final missing — expected "
            f"'{export_final_path(job.job_id, plan.clip_id, exports_root)}' "
            "(m10-1: M10 never re-renders or reads clips/ directly)"
        )
    return (not reasons), reasons


def export_final_path(
    job_id: str, clip_id: str, exports_root: object = None
) -> str:
    """Canonical export final path (m10-1) — pure string construction.

    m10-12: `exports_root` (the config data dir; any path-like —
    stringified, no pathlib import per the purity pin) yields the
    ABSOLUTE `<root>/exports/<job>/<clip>/final.mp4`; None keeps the
    legacy CWD-relative form for contract compatibility."""
    if exports_root is None:
        return EXPORT_FINAL_PATH_FMT.format(job_id=job_id, clip_id=clip_id)
    root = str(exports_root).rstrip("/")
    return f"{root}/exports/{job_id}/{clip_id}/final.mp4"


def build_payload(
    plan: ClipPlan,
    platform: PostPlatform,
    job_ovr: PostingOverrides | None,
    cfg_posting: Mapping[str, Any] | None,
    exports_root: object = None,
) -> PostPayload:
    """Resolve one PostPayload from ClipPlan + override channel + cfg.

    Precedence (highest wins): job override `job_ovr` > `cfg_posting`
    section > ClipPlan metadata (m10-1: the export's metadata is the
    posting metadata) > hard default (`privacy = "private"`, m10-10).
    `media_path` is the m10-1 export final path (pure string, no I/O).
    `category_id` has no v1 source.
    """
    cfg = dict(cfg_posting or {})

    def pick(key: str, default: Any) -> Any:
        override = getattr(job_ovr, key, None) if job_ovr is not None else None
        if override is not None:
            return override
        value = cfg.get(key)
        if value is not None:
            return value
        return default

    privacy = pick("privacy", "private")  # m10-10 hard default — never public
    return PostPayload(
        clip_id=plan.clip_id,
        platform=platform,
        title=pick("title", plan.title),
        description=pick("description", plan.description),
        hashtags=list(pick("hashtags", plan.hashtags)),
        privacy=privacy,
        category_id=pick("category_id", None),  # no v1 source — adapter concern
        media_path=export_final_path(
            plan.job_id, plan.clip_id, exports_root
        ),
    )


def next_due(
    records: Sequence[PostRecord],
    now: str,
    daily_cap: int | None,
    published_today: int,
) -> PostRecord | None:
    """Pick the one record to attempt now (pure scheduling-ADJACENT logic).

    m10-7: this is NOT an autonomous scheduler — no self-generated
    timeline exists. It only orders EXPLICIT work: among `pending`
    records and `scheduled` records (m10-11: the explicit `--at` due
    time) whose due/backoff gate (`next_attempt_at`, m10-5) has
    elapsed, pick the record to attempt. Ordering: a record WITHOUT a
    backoff set (`next_attempt_at` NULL — never attempted) is most
    urgent and comes first; the rest sort by `next_attempt_at`, then
    lower `attempts`, then `clip_id` (deterministic). Returns None when
    (a) the daily safety cap is reached (`daily_cap` given and
    `published_today >= daily_cap`) or (b) no record is due. `now`/
    `next_attempt_at` are ISO-8601 strings (lexicographic order =
    chronological for same-format timestamps).
    """
    if daily_cap is not None and published_today >= daily_cap:
        return None
    due = [
        r
        for r in records
        if r.state in ("pending", "scheduled")  # m10-11: scheduled = explicit `--at`
        and (r.next_attempt_at is None or r.next_attempt_at <= now)
    ]
    if not due:
        return None
    def _key(r: PostRecord) -> tuple[str, int, str]:
        # No backoff set (`next_attempt_at` NULL) = never attempted =
        # most urgent; ties on (attempts, clip_id) for determinism.
        return (r.next_attempt_at or "", max(r.attempts, 0), r.clip_id)

    return min(due, key=_key)


def backoff_delay(attempts: int, base_s: float) -> float:
    """Explicit-retry backoff (m10-5 "retry is EXPLICIT ONLY").

    `base_s * 2**attempts`, capped at `MAX_BACKOFF_S` (1 day).
    Monotonic non-decreasing in `attempts`; negative inputs clamp to
    their zero equivalent (defensive, pure)."""
    a = max(0, attempts)
    b = max(0.0, float(base_s))
    return min(b * (2 ** a), MAX_BACKOFF_S)


def classify_error(status_code: int | None, exc_kind: str) -> PostVerdict:
    """Classify a platform/adapter failure (m10-10 PostState feed).

    `retryable` → the item may be retried (EXPLICIT `--retry`, m10-5;
    backoff via `backoff_delay`). `blocked` → stop this item; a HUMAN
    must re-queue it (m10-7 "no silent success", no auto loops).

    Rules: 5xx and 408/425/429 → retryable; any other status code
    (401/403/400/404/...) → blocked. No status code: known transient
    exc_kinds (timeout/connection/network/...) → retryable; known
    permanent ones (auth/validation/format/...) → blocked; UNKNOWN exc
    kinds fail CLOSED → blocked (never auto-retry the unknown)."""
    if status_code is not None:
        if 500 <= status_code <= 599 or status_code in RETRYABLE_STATUS_HINTS:
            return "retryable"
        return "blocked"
    kind = (exc_kind or "").strip().lower()
    if kind in RETRYABLE_EXC_KINDS:
        return "retryable"
    return "blocked"  # BLOCKED_EXC_KINDS and everything else


def can_transition(from_state: PostState, to_state: PostState) -> bool:
    """Explicit state machine over `PostState` (see TRANSITIONS).

    Terminal: `published` (never re-posted, m10-5), `cancelled`.
    `published → posting` (and every out-edge of terminals) is False;
    self-transitions are False (callers should no-op instead)."""
    return to_state in TRANSITIONS.get(from_state, frozenset())
