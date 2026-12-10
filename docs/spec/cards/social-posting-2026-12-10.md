# Card — M10x: social posting orchestrator (TikTok · Instagram Reels · YouTube Shorts)

Asked 2026-12-10: "start setting up an orchestrator that can post to
tiktok, instagram, and youtube shorts at minimum."

**Status: PLANNED — lanes OPEN. Blocked on user decisions (§Decisions).**
Branch (when go): `social-posting-<date>` off `main`.

## 0. What ALREADY exists (do not rebuild)

The orchestrator core shipped with M10a–d and is complete:

- **Pure posting logic** (`posting.py`): eligibility (export is the only
  trigger), `next_due`, backoff, error classification (retryable vs
  blocked) — zero I/O.
- **Outbox worker** (`post_worker.py`): `enqueue` (UNIQUE
  (clip, platform) — never double-posted), `process_due` (one post in
  flight, `post.lock` only, NEVER `worker.lock`), retry/cancel —
  explicit-only lifecycle, dry-run default.
- **Dashboard** (M10d): `GET /posts` outbox table + per-clip posting page
  (eligibility reasons, payload preview, two-step LIVE confirm).
- **CLI**: `clipper post` / `clipper outbox` / retry / cancel.
- **Adapters** (`adapters/post.py`): `YouTubeShortsAdapter` = **LIVE and
  carded** (OAuth refresh-token exchange + one multipart upload,
  redacted errors); `ManualPackageAdapter` live; `TikTokAdapter` +
  `InstagramAdapter` = `NotImplementedError` stubs (this card).
- **Credentials surface** (`adapters/credentials.py`): env triple FIRST
  (`CLIPPER_YT_CLIENT_ID/SECRET/REFRESH_TOKEN`) else a **0600 JSON file**
  (`cfg.posting.credentials_file`, default `data/credentials/youtube.json`).
  The 0600-file channel satisfies the NO-ENV-EXPOSURE directive — nothing
  root-owned, nothing in `/etc/clipper.env`.

So "the orchestrator" = the two live adapters + credential bootstrap +
a multi-platform enqueue shortcut. The outbox/worker/web/CLI are done.

## 1. Platform reality (why this is a decisions card, not just code)

### YouTube Shorts — smallest lift, ship first
- Adapter exists. Needed: a Google Cloud project with **YouTube Data API
  v3** enabled, an **OAuth client (desktop)**, and a ONE-TIME consent
  flow to mint the refresh token.
- Quota: an upload costs **1600 units**; default 10,000/day ⇒ ~6 uploads
  per day without a quota increase request.
- Format note: clips render tiktok/landscape/square — Shorts wants 9:16
  (≤3 min since Oct 2024; our 30–180 s gate is fine). Landscape clips
  should get a UI warning, not a silent post.

### TikTok — medium lift, approval-gated
- **Content Posting API v2** (direct post / upload-to-open). Two modes:
  - **Sanbox mode**: works with NO app review, but can only post to the
    account(s) added as sandbox testers — fine for a personal channel.
  - **Production mode**: requires TikTok **app audit** (business
    verification, review queue) before any account can be served.
- Adapter work: token refresh + initialize/chunked-or-single upload +
  status polling. Needs a client-key/secret/refresh-token credentials
  channel (extend `credentials.py` additively).

### Instagram Reels — biggest lift, one hard infra constraint
- **Instagram Content Publishing API** (Graph): requires a **Meta
  developer app**, an Instagram **Business or Creator** account, linked
  to a **Facebook Page**, and app review for
  `instagram_content_publish` (self-review is usually quick for own
  accounts, but it IS a review).
- **Hard constraint**: Reels publish takes a `video_url` that **Meta's
  crawlers must fetch from the public internet**. Our renders live on a
  tailnet-only box. Options (user decision): Tailscale **Funnel** on
  rai-server (public HTTPS to a specific path, tokenized), or a bucket
  (S3/R2 — new dependency + credentials), or skip IG until an option is
  chosen. This is the deciding factor for the IG lane, not the code.

## 2. Lanes (each its own RED→GREEN commit; order = build order)

- [ ] **Y1 — YouTube credential bootstrap**: `clipper post-auth youtube`
      (or documented manual flow): prints the consent URL, takes the
      pasted code, writes the 0600 JSON; never logs secrets. httpx only,
      no new deps. CPU tests with a fake token endpoint.
- [ ] **Y2 — live proof**: ONE real upload from a throwaway clip after
      user restart + credentials in place (evidence: `platform_post_id`,
      outbox row `published`, the video on the channel).
- [ ] **T1 — TikTokAdapter live** (sandbox mode first): additive
      credentials channel + adapter behind the existing `PostAdapter`
      protocol; dry-run parity with the YT adapter; live proof lane
      separate.
- [ ] **I1 — InstagramAdapter live**: ONLY after §1-IG decisions land
      (account type + public-URL strategy). Same protocol/parity rules.
- [ ] **O1 — multi-platform enqueue**: "post to all eligible platforms"
      on the clip page — one click enqueues N outbox records (existing
      UNIQUE guard makes re-clicks safe). Delegation-only route per the
      M10d layering rule. Format warnings (landscape clip → Shorts/Reels).

Non-goals (standing): no auto-publish without the two-step LIVE confirm
(m10-7 no-silent-success), no `scheduled_at`-style auto-scheduler beyond
the existing explicit `--at`, no new pip deps without asking, no sudo.

## 3. DECISIONS NEEDED FROM THE USER (blocking)

1. **YouTube**: willing to create a Google Cloud project + OAuth client
   (~10 min, free)? Then Y1/Y2 proceed immediately.
2. **TikTok**: sandbox-only (own account, no review — works today) or
   pursue production audit? Which account is the target?
3. **Instagram**: is the target account a Business/Creator account? Is a
   Meta developer app acceptable? And which public-URL strategy for the
   `video_url` (Tailscale Funnel vs bucket)? — IG is the lane that may
   legitimately not ship this month.
4. Confirm build order **Y → T → (I when unblocked) → O1**.