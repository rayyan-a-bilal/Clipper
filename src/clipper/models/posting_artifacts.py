"""M10a — M10 posting contracts (docs/spec/m10.md decisions m10-2, m10-3,
m10-10; contract mirror: `docs/spec/contracts.md` §"M10-0").

Data contracts ONLY — no adapters, no I/O, no CLI (those are later cards:
M10b+). Built strictly against the BOUNDING record (the M10-0 audit +
resolutions, `docs/spec/m10.md` §M10-0 audit notes, 2026-12-02):

- `ClipPlan` is NOT modified — no `"published"` in `ClipPlan.status`
  (m10-1/m10-2: publishing state is authoritative only in the `posts`
  table).
- `PostState` has NO `"scheduled"` (m10-7 stands: no scheduled/queued
  posting in v1 — NN-1 resolution); `scheduled_at` / `min_spacing_s`
  likewise do not exist anywhere in this module.
- `attempts` / `next_attempt_at` are EXPLICIT-RETRY bookkeeping (m10-5),
  never a scheduler input.
- `PostResult` is the m10-3 shape (`ok, posted_at, post_url, error`) —
  m10-10 explicitly does NOT redefine it (NN-4); the draft's retry /
  dry-run extras live on `PostRecord`.
- `PostPlatform` values are payload target NAMES only; the v1 adapter
  path is staging-only (m10-4, NN-3).
- No credential fields anywhere (NN-5: no credential surface in v1).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# m10-10: payload target names (NOT an adapter registry — v1 runs the
# staging adapter per m10-4; each platform is its own later card).
PostPlatform = Literal["youtube_shorts", "manual", "tiktok", "instagram"]

PostPrivacy = Literal["private", "unlisted", "public"]

# m10-10/NN-1: originally NO "scheduled". **m10-11 (M10c card,
# 2026-12-03 — later card supersedes, docs/spec/m10.md §m10-11):**
# `"scheduled"` ADDED — the explicit `--at` due time set at enqueue;
# `scheduled_at` / `min_spacing_s` field names still do not exist.
PostState = Literal[
    "pending", "posting", "published", "failed",
    "blocked", "cancelled", "dry_run", "scheduled",
]


class PostPayload(BaseModel):
    """Immutable posting payload for one (clip, platform) post.

    m10-10: platform-specific length/character limits are validated in the
    posting helpers/adapters, NOT as contract bounds. `privacy` defaults
    to `"private"` so a mis-configured invocation can never publish
    publicly. NO `scheduled_at` (stripped per the NN-1 resolution)."""

    clip_id: str
    platform: PostPlatform
    title: str
    description: str
    hashtags: list[str]
    privacy: PostPrivacy = "private"
    category_id: str | None = None
    media_path: str


class PostRecord(BaseModel):
    """One row of the `posts` table (m10-10 persistence contract).

    `PostRecord` is the ONLY model in this entry with `schema_version`;
    `PostPayload` / `PostingOverrides` are nested value objects without
    one. `attempts` / `next_attempt_at` are explicit-retry bookkeeping
    (m10-5); `platform_post_id` carries the platform id/URL that
    m10-2/m10-3 call `post_url`. NO `scheduled_at` (NN-1)."""

    schema_version: int = 1
    id: str
    clip_id: str
    platform: PostPlatform
    state: PostState
    payload: PostPayload
    platform_post_id: str | None = None
    attempts: int = 0
    last_error: str | None = None
    next_attempt_at: str | None = None
    published_at: str | None = None
    dry_run: bool = True
    created_at: str
    updated_at: str


class PostResult(BaseModel):
    """Adapter-level post result — the m10-3 contract, kept VERBATIM.

    m10-10 (NN-4 resolution): NOT redefined here; retry bookkeeping
    lives on `PostRecord` (`attempts` / `last_error` /
    `next_attempt_at`), dry-run state on `PostRecord.dry_run` + the m10-6
    artifact marker. `post_url` ≙ `PostRecord.platform_post_id`."""

    schema_version: int = 1
    ok: bool
    posted_at: str | None = None
    post_url: str | None = None
    error: str | None = None


class PostingOverrides(BaseModel):
    """Job-level posting override channel (m10-10; m9-9 pattern —
    override channel, NOT a stage artifact).

    `daily_cap` is a per-invocation safety cap (1..50), NOT a schedule.
    NO `min_spacing_s` / `scheduled_at` (stripped per NN-1; m10-7).
    `extra="forbid"` so typos in `job_overrides.json` fail loudly."""

    model_config = ConfigDict(extra="forbid")

    daily_cap: int | None = Field(default=None, ge=1, le=50)
    privacy: PostPrivacy | None = None
    title: str | None = None
    description: str | None = None
    hashtags: list[str] | None = None
