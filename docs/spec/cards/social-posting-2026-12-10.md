# Card — M10x: social posting orchestrator (TikTok · Instagram Reels · YouTube Shorts)

Asked 2026-12-10: "start setting up an orchestrator that can post to
tiktok, instagram, and youtube shorts at minimum."

**Status: DECISIONS RECORDED (2026-12-10, user) — lanes OPEN, ready for a
fresh session. Build order agreed: Y → T → I → O.**
Branch (when go): `social-posting-<date>` off `main`.
**This card is the full brief — a fresh session should need nothing else.**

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
a multi-platform enqueue shortcut **alongside** per-platform control.
The outbox/worker/CLI are done.

## 1. DECISIONS (user, 2026-12-10 — RESOLVED, do not re-ask)

1. **YouTube**: ✅ user will create the Google Cloud project + OAuth
   client (desktop type, YouTube Data API v3). Lanes Y1/Y2 proceed.
2. **TikTok**: ✅ **production audit** — "we have a good baseline for
   that". Practical sequencing baked into T1: the adapter must work in
   **dev/sandbox mode FIRST** (posts only to accounts linked as app
   testers — i.e. the user's own account — with NO review), and the
   audit submission runs in PARALLEL; production mode is a flag flip +
   re-test after approval, not a rewrite. Which account is the target:
   the user's (confirm at T1 kickoff).
3. **Instagram**: ✅ target account **is** a Business/Creator account.
   Meta developer app acceptable. OPEN sub-decision: the public
   `video_url` strategy — options compared in §2, decision due at I1
   kickoff (recommended: R2).
4. **Orchestrator UX (O lane)**: ✅ BOTH shapes — a bulk "post to all
   eligible platforms" action **and** the existing per-platform
   individual control (per-clip posting page stays exactly as it is;
   bulk is an ADDITIVE shortcut, never a replacement). UNIQUE
   (clip, platform) makes bulk + individual coexistence safe by
   construction (re-clicks are no-ops/refusals).
5. **Outbox design bar (user, verbatim)**: "This outbox data should
   follow all good design conventions" → lane O2: the `/posts` outbox
   surface + the clip posting page get a design pass against the
   `clipper-ui` skill contract (Runway design system: tokens, type
   scale floor 10px, exactly-one-primary per region, meaningful
   data-dense layout, phone-safe ≤ viewport width, plain-text
   `data-sig` poll gates, zero inline handlers). Not a redesign for
   its own sake — audit the existing M10d surfaces against the skill
   and fix what violates it.

## 2. Instagram `video_url` strategies (the I1 blocker — pick at kickoff)

Instagram Content Publishing (Reels) takes a `video_url` that **Meta's
crawlers must fetch from the public internet** — our renders live on a
tailnet-only box. Options:

| option | how | pros | cons |
|---|---|---|---|
| **A. Cloudflare R2** (recommended) | upload `final.mp4` to an R2 bucket, hand Meta a presigned (or public-bucket) URL; presign expires after the post | zero exposure of rai-server; egress-free (R2 free tier 10 GB storage); lifecycle is trivial (delete object after `published`) | new credential + ~1 dep (or raw S3-API via httpx — **zero new deps**, R2 speaks S3 API + SigV4); bucket setup ~15 min |
| **B. Tailscale Funnel** | `tailscale funnel` exposes one HTTPS path on rai-server; a tokenized route serves the mp4 | no cloud account, no dep | public attack surface on the prod box; the serving route must be token-gated (Meta can't auth) + rate-limited + logged; funnel bandwidth/ToS questions; security review owed before ship |
| **C. Any S3-compatible bucket** (AWS/others) | same shape as A | same as A | egress costs; more setup than R2 |

**Recommendation: A (R2 via httpx + SigV4, zero new deps)** — decided
at I1 kickoff by the user; B is the fallback if the user refuses any
cloud account. Either way the upload step lives in the I1 adapter lane
(pre-publish: upload → get URL → publish → schedule cleanup), behind
the same `PostAdapter` protocol, and its failure modes classify into
the existing retryable/blocked vocabulary.

## 3. Platform notes (facts the lanes are built against)

### YouTube Shorts (Y lanes — adapter already live)
- Google Cloud project + **YouTube Data API v3** + OAuth desktop client;
  one-time consent flow mints the refresh token.
- Quota: an upload costs **1600 units**; default 10,000/day ⇒ ~6
  uploads/day without a quota-increase request. The outbox's one-post-
  at-a-time + backoff discipline fits this naturally.
- Format: Shorts wants 9:16 (≤3 min since Oct 2024; our 30–180 s gate
  is fine). **Landscape clips get a UI warning, never a silent post**
  (O lane carries the warning; adapters stay format-agnostic).

### TikTok (T1 — production audit agreed)
- **Content Posting API v2** (file upload → direct post). Dev mode:
  posts only to tester-linked accounts, no review — build + prove
  there first. Production mode needs the **app audit** (business
  verification + review queue) — submit in parallel; flipping is config,
  not code.
- Adapter: client-key/secret + access/refresh token channel (extend
  `credentials.py` additively — same 0600-file discipline), token
  refresh, upload (single or chunked by size), status poll, redacted
  errors. Dry-run parity with the YT adapter is mandatory.

### Instagram (I1 — after §2 decision)
- Meta developer app + IG **Business/Creator** account (✅ confirmed) +
  linked Facebook Page; app review for `instagram_content_publish`
  (self-review is typically quick for own accounts).
- Reels publish = `media_id` flow: create container with `video_url`
  (§2) → poll status → publish. Media constraints: MP4/MOV, H.264 +
  AAC, 9:16 preferred — landscape warning as above.

## 4. Lanes (each its own RED→GREEN commit; order = build order)

- [x] **Y1 — YouTube credential bootstrap: SHIPPED 2026-12-10**
      (`6be084c` + `dfbbacd` + `2570bf1` on `social-posting-2026-12-10`):
      `clipper post-auth youtube` — consent URL (`--print-url` for clean
      copy-paste), paste code OR whole redirect URL (`extract_code`),
      0600 JSON write with refuse-clobber (`--force`). LIVE-RUN LESSONS
      recorded: desktop-type client required (web client →
      redirect_uri_mismatch); `http://localhost` must be registered as
      authorized redirect URI. User credentials landed +
      `load_youtube` verified against
      `/mnt/rai-storage/clips/credentials/youtube.json` (config.yaml
      `posting.credentials_file`). 15 CPU tests,
      `tests/test_m10x_y1_post_auth.py`.
- [ ] **Y2 — live proof: PREPARED, ON HOLD — user directive 2026-12-10
      "don't post anything".** Preflight done: export + dry-run enqueue
      + post-run exercised end-to-end (row cancelled after; outbox
      clean). Found + fixed a REAL bug: the payload `media_path` was the
      stale pre-2026-12-08 relative `data/exports/...` (spec decision
      **m10-12**, `3edadcc`) — every live post would have blocked on
      "media file missing". Candidate clip identified: smallest export
      `3119a203…-clip01` (approved, 6.7s). Remaining when user lifts
      the hold: re-enqueue `--live` (privacy hard-defaults `private`) +
      `post-run` + evidence (platform_post_id, `published` row).
- [ ] **T1 — TikTokAdapter live**: additive credentials channel +
      adapter behind the existing `PostAdapter` protocol; dev/sandbox
      mode proven against the user's account; audit submission tracked
      (user action); production flip = config + re-test. Live proof as
      its own step.
- [ ] **T2 — production audit flip** (after TikTok approves): config
      switch + one live proof post.
- [ ] **I1 — InstagramAdapter live**: ONLY after the §2 public-URL
      decision lands. Upload→URL→container→publish→cleanup inside the
      adapter lane; same protocol/parity/error rules.
- [ ] **O1 — post-to-all + individual control**: "post to all eligible
      platforms" on the clip page (delegation-only route per the M10d
      layering rule; N outbox records; UNIQUE guard makes re-clicks
      safe) + format warnings (landscape clip → Shorts/Reels). The
      per-platform posting page STAYS as-is — individual control is a
      user requirement, bulk is additive.
- [ ] **O2 — outbox design pass**: `/posts` + clip posting page audited
      against the `clipper-ui` skill contract (design system tokens,
      type-scale floor, one-primary-per-region, meaningful dense data,
      phone-safe, poll-gate + no-inline-handler rules); violations
      fixed; pinned by tests per the usual frontend contract map.

Non-goals (standing): no auto-publish without the two-step LIVE confirm
(m10-7 no-silent-success), no auto-scheduler beyond explicit `--at`, no
new pip deps without asking (R2 lane A aims for ZERO — httpx+SigV4), no
sudo/systemd changes, no Funnel exposure without a security note.