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

## 2. Instagram `video_url` strategies (the I1 blocker — **RESOLVED: A**,
adopted 2026-12-10 when the user said "continue with T1 and I1" after
the recommendation; R2 bucket creation is the remaining user action)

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
- [x] **Y2 — live proof: LIVE 2026-12-10 (hold lifted by user).** Two
      REAL uploads to the dedicated **SnipSync** channel
      (`@snipsync-v8x`, account clipperqc@gmail.com), both verified
      **private** via `videos.list` (m10-10 hard default held):
      - `20617b0e…-clip01` → `published`, platform_post_id
        `https://www.youtube.com/shorts/sV-3LFXfXKk` (194 MB)
      - `20617b0e…-clip02` → `published`, platform_post_id
        `https://www.youtube.com/shorts/hsTI6ItL9U0` (101 MB, real title
        via the new per-post override — see below)
      LIVE-RUN LESSONS (all now encoded):
      1. **Upload timeout**: `posting.timeout_s` 30→**600** in
         config.yaml — 100–200 MB multipart PUTs starved the 30 s
         default (`WriteTimeout`, retryable, auto-backoff recovered).
      2. **`401 youtubeSignupRequired`**: the signing-in Google account
         must have a YouTube CHANNEL before any API upload; no API to
         create one — 1-minute browser step at youtube.com. Channel now
         exists (SnipSync).
      3. **Trash titles are REAL**: M4 candidate metadata copies the
         first transcript line ASR-junk-and-all (clip01 shipped titled
         "from our codex what do you think hmm" — rename in Studio or
         re-post). Fix shipped same session: `clipper post --title/
         --description` per-enqueue overrides riding the existing pure
         `PostingOverrides` precedence channel (m10-13,
         `post_worker.enqueue(title=, description=)`; 3 tests
         `tests/test_m10x_post_overrides.py`; suite 1816 passed).
         Backlog: title/description fields on the dashboard post form
         (O2 surface), and an M4 metadata-quality card.
      Preflight history: export + dry-run enqueue exercised end-to-end;
      found + fixed the stale relative `media_path` (**m10-12**,
      `3edadcc`).
- [x] **T1 — TikTokAdapter live: CODE SHIPPED 2026-12-10** — LIVE PROOF
      PENDING the user's TikTok developer app. Commits `c74d1a2`
      (additive credentials channel: `PlatformSecrets` +
      `load_tiktok/load_instagram/load_r2` + generic `write_secrets_file`,
      config keys `posting.{tiktok,instagram,r2}_credentials_file`,
      config.yaml absolute storage-root paths) + `7b835f2` (adapter:
      token refresh at v2/oauth/token with **rotated-refresh persistence**
      back to the 0600 file — TikTok rotates ~daily; FILE_UPLOAD init,
      privacy map private/unlisted→`SELF_ONLY`, public→
      `PUBLIC_TO_EVERYONE`; single-chunk cap 64 MB — chunked protocol is
      its own future lane; Content-Range PUT; status poll
      PUBLISH_COMPLETE/FAILED/exhaustion→retryable; best-effort
      creator_info for the canonical post URL) + `3c0b74d` (`clipper
      post-auth tiktok`: authorize URL → paste code/redirect-URL →
      exchange → 0600 `tiktok.json`, refuse-clobber BEFORE network).
      54 new CPU tests (MockTransport; suite 1813 passed). Dry-run
      validated against the REAL DB (enqueue → post-run → `dry_run`
      state → cancelled to free the slot). LIVE-PROOF STEPS when the
      user has the app: TikTok developer portal app (dev mode) →
      `post-auth tiktok` → enqueue `--live` (SELF_ONLY) → `post-run` →
      evidence. API shapes (v2 init/status/creator_info, token rotation)
      built from the official docs; the live run is the first real
      contact — expect one correction cycle.
- [ ] **T2 — production audit flip** (after TikTok approves): config
      switch + one live proof post.
- [x] **I1 — InstagramAdapter live: CODE SHIPPED 2026-12-10** — LIVE
      PROOF BLOCKED on user infra (§2 **option A adopted**: R2 via
      httpx+SigV4, zero new deps — card recommendation, user said
      "continue with T1 and I1"). Commits `ec77b3e` (pure SigV4 signer
      `src/clipper/s3sign.py` — **proven against the official AWS
      get-vanilla test vector**, published signature reproduced exactly;
      `authorization_header` + `presigned_url`) + `7b835f2` (adapter:
      signed PUT of final.mp4 to R2 → presigned GET `video_url` (1 h)
      → REELS container → status poll FINISHED/ERROR/exhaustion→
      retryable → media_publish → permalink → **best-effort R2 DELETE**
      cleanup, never fatal) + `3c0b74d` (`clipper post-auth instagram`:
      long-lived Graph token + IG user id → 0600 file, zero network).
      31 new CPU tests. LIVE-PROOF BLOCKERS (user actions): (1) R2
      bucket + API token (Object Read & Write) → `r2.json` (keys
      account_id/access_key_id/secret_access_key/bucket); (2) Meta
      developer app + long-lived token + linked FB Page →
      `instagram.json` via post-auth instagram; (3) app review for
      instagram_content_publish (self-review, own accounts). Recommend
      a bucket lifecycle rule (expire objects after 1 d) so a failed
      cleanup can't leak the URL forever.
- [x] **O1 — post-to-all + individual control** — **SHIPPED 2026-12-12
      (session 7, loop lane C3, branch `social-o1-post-to-all`, commits
      `c86ae12` spec-first → `c51ebad` feat; standing merge GO)**: see the
      §O1 lane status block below (D-O1-1…4; `posts.enqueue_all_post` +
      `/post-all` mirror + bulk section & landscape warning on the posting
      sheet; suite 1918/1; CDP 13/13; individual controls untouched).

### O1 lane decisions (D-O1-1…4, dated 2026-12-12, loop lane C3 — recorded BEFORE code)

Context: the "clip page" is now the React posting sheet
(`#/clip/<id>/posting`, R4) — the classic surface was deleted in
T1a/T1b, so O1 lands as JSON mirror + SPA, not a Jinja change.

- **D-O1-1 — bulk = ONE delegation-only shared half**
  `posts.enqueue_all_post(app, clip_id, data)`, called by the new
  `POST /api/ui/clips/{id}/post-all` JSON mirror (form-encoded body,
  same CSRF/error-dispatch contract as `/post`). Per platform it
  delegates to the UNCHANGED `post_worker.enqueue` +
  `process_due` (the exact `enqueue_post` pattern, one copy of every
  rule — no re-implementation). Eligibility is CLIP-level, so it is
  checked ONCE up front via the pure `posting.is_eligible` (same call
  the sheet envelope makes): ineligible ⇒ the WHOLE call fails
  (422, reasons verbatim, ZERO rows) instead of N identical errors.
  Response = per-platform results
  `{platform, status: queued|skipped|error, message, record}` +
  `summary` + `format_warning`.
- **D-O1-2 — UNIQUE guard ⇒ re-clicks are SKIPS, not failures**
  (user decision §1.4: "re-clicks are no-ops/refusals"). Before
  calling enqueue, the bulk half reads `db.get_post`: existing
  `published`/`dry_run` ⇒ that platform reports `skipped` with the
  never-re-posted reason; any other live state ⇒ `skipped` naming the
  remedy (retry/cancel); `cancelled` or no row ⇒ enqueue normally
  (cancelled = a human freed the slot, same as the single route).
  The pre-read shapes the RESPONSE only — ENFORCEMENT stays inside
  `post_worker.enqueue` (a lost race is caught and reported verbatim
  as `error`, never silently queued twice).
- **D-O1-3 — bulk LIVE = the SAME two-step, fails CLOSED**
  (m10-3/m10-7 untouched): `live` truthy requires
  `live_confirm == clip_id` or the whole call refuses BEFORE any row
  is written (422); default action is DRY-RUN for every platform.
  A per-platform process_due lock contention does NOT roll back
  already-committed rows (`db.upsert_post` commits per write) — the
  platform reports `queued` with an honest "processing deferred —
  post lock held" note; the next due sweep / post-run drains it.
- **D-O1-4 — format warning is ADDITIVE, never blocking**
  (the Y2 lesson, encoded): pure `posting.format_warning(fmt)`
  returns copy ONLY for `landscape` (YouTube files a 16:9 upload as a
  REGULAR video even on the shorts platform — the exact bug that made
  the first two Y2 uploads non-Shorts; TikTok/Reels are vertical-first
  and letterbox). Every other format (tiktok/square/portrait45) and
  unknown/None ⇒ `None` (zero-is-valid — no warning is honest). The
  posting envelope gains additive `format` + `format_warning`; the SPA
  shows a warning banner on the sheet (single AND bulk paths) and
  echoes it in the bulk response. The warning NEVER blocks a post —
  the user may knowingly want a landscape post.

#### O1 lane status (SHIPPED 2026-12-12, session 7, loop lane C3, branch `social-o1-post-to-all`)

Commits: `c86ae12` spec-first (D-O1-1…4 above, recorded BEFORE code) →
`c51ebad` feat. Shipped:
- **Backend** — `posting.format_warning` (pure, landscape-only, `None`
  otherwise); `posts.enqueue_all_post(app, clip_id, data)` — the ONE
  delegation-only shared half: LIVE-without-confirm fails CLOSED before
  any row; unknown clip → 404; eligibility checked ONCE up front via the
  pure `posting.is_eligible` (same path convention as `enqueue`, one
  honest 422); per platform the UNCHANGED `post_worker.enqueue` +
  `process_due`; UNIQUE-guard rows (`published`/`dry_run`) and live
  non-cancelled slots reported `skipped` naming the remedy; lost race /
  per-platform refusal → `error` verbatim (redacted); post-lock
  contention → honest `queued; processing deferred`. Response:
  `{live, format_warning, results, summary}`. Mirror
  `POST /api/ui/clips/{clip_id}/post-all` (form body like every
  /api/ui mutation; 404/422/409 via the existing JSON dispatcher).
  Envelope gains additive `format` + `format_warning`.
- **Frontend** — `BulkPostSection` on `ClipPostingPage`
  (`data-role="post-all"` + `post-all-results`): dry-run default button,
  LIVE two-step (clip id typed), per-platform queued/skipped/error list;
  landscape `TriangleAlert` warning banner (`data-role="format-warning"`).
  The individual per-platform controls are UNTOUCHED (user requirement).
- **Evidence** — 11 red-first pins `tests/test_social_o1_2026_12_12.py`;
  suite **1918 passed / 1 skipped** (baseline 1907 + 11); ruff +
  ban-guard + tsc + build clean; **CDP 13/13** on a seeded throwaway
  server (real ffmpeg export, dry-run adapters = zero network): sheet
  boots + warning banner → bulk dry-run 4 queued → 4 dry-run rows →
  re-click 4 skipped "never re-posted" → LIVE disabled until typed →
  enables → ineligible clip honest reasons + all buttons disabled →
  390px no overflow → console clean.
- **Review** — 0 hard / 2 judgements: (1) the up-front eligibility check
  duplicates `post_worker.enqueue`'s internal check BY DESIGN (D-O1-1's
  one-422-zero-rows contract; the duplicate is fail-closed);
  (2) the final.mp4 path convention is copied verbatim from `enqueue`
  rather than refactored into a helper (same line in two places —
  acceptable duplication, noted).
- **Harness lessons (recorded, not product defects)**: CDP `innerText`
  reflects CSS `uppercase` — probes must lowercase; smoke runs need
  FRESH seed data — post rows survive a re-seed and the UNIQUE guard
  then correctly skips, which reads as a false "queued" failure.
- [x] **O2 — outbox design pass** — **SHIPPED 2026-12-12 (session 8, lane
      C4, branch `social-o2-outbox-design`, standing merge GO)**: see the
      O2 lane status block below. `/posts` + clip posting page audited
      against the `clipper-ui` skill contract (design system tokens,
      type-scale floor, one-primary-per-region, meaningful dense data,
      phone-safe, poll-gate + no-inline-handler rules); violations
      fixed; pinned by tests per the usual frontend contract map.

### O2 lane decisions (D-O2-1…4, dated 2026-12-12, loop lane C4 — recorded BEFORE code)

- **D-O2-1 — audit surface + scope discipline.** T1a deleted the classic
  M10d Jinja outbox; the LIVE surfaces are the SPA `#/posts`
  (`PostsPage.tsx`) and `#/clip/{id}/posting` (`ClipPostingPage.tsx`).
  The card's O2 rule binds: "not a redesign for its own sake — audit
  the existing surfaces against the `clipper-ui` skill contract and fix
  what violates it." These pages sit beside `JobsPage`/`JobDetailPage`
  in the flat `bg-card` panel vocabulary (the glass paradigm governs the
  STUDIO workspace surfaces per the S-lanes; the jobs list itself is not
  glass), so O2 fixes contract violations WITHIN the established
  vocabulary — a wholesale glass conversion is NOT this lane.

  **Audit findings — COMPLIANT (recorded, deliberately unchanged):**
  - Poll gate: `PostsPage` polls 5 s ONLY while a non-terminal row
    exists; `ClipPostingPage` is load-once (no polled partial ⇒ the
    plain-text `data-sig` rule has nothing to bind).
  - Zero inline handlers (React props only — the classic-app rule is
    moot here; the app-wide fence still passes).
  - Phone-safe: the outbox table is wrapped in `overflow-x-auto`
    (the `.tablewrap` pattern — phone-fit containment law); re-verified
    at 390px via CDP in this lane.
  - Empty states are designed on both surfaces (calm panels, never
    blank areas); zero-is-valid throughout.
  - Redaction: `last_error` is redacted SERVER-side (`posts.redact`,
    `_post_row`); the SPA renders text only, never markup.
  - The LIVE two-step fails CLOSED on both surfaces (mirror + shared
    halves; typed clip id; 422 no row).
  - Tokens: dark-theme inputs use the token set (`--color-paper`
    flips to the `#0b0e14` well under `.dark`); micro labels
    `text-[0.625rem]` = exactly the 10px type-scale floor.
  - Button targets: with the P4 root scale (`html{font-size:125%}`)
    the `text-xs` + `py-1.5` action buttons are ≈40 px on screen —
    the ≥40px doctrine is satisfied AT THE OPERATOR'S ACTUAL SCALE
    (arithmetic recorded; sizes deliberately unchanged — retuning
    them here would desync the pages from JobsPage/JobDetailPage).

- **D-O2-2 — title/description override fields (the explicit O2
  backlog).** The `clipper-ui` skill's `posts.py` BACKLOG + this
  card's dashboard-gap note: the dashboard form must mirror m10-13
  (`clipper post --title/--description`) so a user never ships M4
  transcript-junk metadata from the UI. Implementation = ZERO new pure
  surface: the shared halves (`posts.enqueue_post` /
  `posts.enqueue_all_post`) parse `title`/`description` from the mirror
  body (strip; empty/whitespace-only ⇒ `None` = no override) and pass
  them through the UNCHANGED `post_worker.enqueue(title=,
  description=)` → `PostingOverrides` precedence channel. BOTH the
  individual and the bulk enqueue accept them (one shared form section;
  bulk applies the same overrides to every platform it enqueues —
  parsed once). The payload preview stays the resolved M4 truth; the
  fields default to EMPTY with the current payload values as
  placeholders (an empty field = "use the metadata", never a silent
  blank title).

- **D-O2-3 — outbox density (D2 rule: headlines carry real counts).**
  `#/posts` gains a count line under the headline —
  `N posts · K pending` (pending = non-terminal, i.e. not
  published/cancelled; HIDDEN when the outbox is empty —
  zero-is-valid). Published rows link out: `platform_post_id` is the
  adapter's `result.post_url` (`post_worker.py` — live success path),
  so it renders as an external-link anchor (ExternalLink icon, new
  tab, `rel="noopener noreferrer"`) ONLY when present and http(s);
  the "done"/"closed" state text is unchanged. No other column
  changes — attempts/next-attempt/redacted-error were already the
  meaningful dense data.

- **D-O2-4 — exactly one primary per page.** The posting sheet shipped
  with TWO accent-filled buttons (bulk dry-run + individual dry-run).
  The strict one-primary-per-region reading wins: the individual
  "Post (dry-run)" keeps the primary slot (the canonical action); the
  bulk "Post to all (dry-run)" demotes to the secondary style. No
  behavior change — O1's "individual controls untouched" was a
  BEHAVIOR requirement; styling is exactly what this lane audits.

#### O2 lane status (SHIPPED 2026-12-12, session 8, loop lane C4, branch `social-o2-outbox-design`)

- **Scope** — D-O2-1…4 recorded in this card BEFORE code (commit
  `3fa3191`). Audit surface = the SPA `#/posts` + `#/clip/{id}/posting`
  (the classic M10d Jinja pages died in T1a); fixes stay INSIDE the
  established `bg-card` vocabulary (glass is the studio-workspace
  paradigm; the jobs list itself is not glass — "not a redesign for its
  own sake" binds).
- **Shipped**: (1) **D-O2-2** — title/description override fields on
  the posting sheet (placeholders = the resolved payload truth;
  empty = "use the metadata") riding the UNCHANGED m10-13
  `PostingOverrides` channel through BOTH enqueue mirrors —
  `posts.enqueue_post`/`posts.enqueue_all_post` parse once, strip,
  empty/whitespace ⇒ `None` (zero new pure surface; bulk applies the
  same overrides to every platform it enqueues). (2) **D-O2-3** —
  `#/posts` headline count line `N posts · K pending` (hidden when
  empty) + published rows link out via `platform_post_id` (http(s)
  only, `ExternalLink`, `noopener noreferrer`). (3) **D-O2-4** —
  exactly one primary on the sheet (bulk dry-run demoted to secondary;
  behavior untouched).
- **Evidence** — 8 red-first pins `tests/test_social_o2_2026_12_12.py`;
  suite **1926 passed / 1 skipped** (baseline 1918 + 8); ruff +
  ban-guard + tsc + build clean; **CDP 11/11** on a seeded throwaway
  server (fresh seed per the O1 lesson) + a post-run DB verification:
  bulk dry-run with a typed override → youtube/tiktok skipped (guard)
  + instagram/manual queued CARRYING the override (DB-read); seed rows
  untouched; one-primary computed-class probe; 390px no overflow on
  both pages; console clean. The one initial probe failure was the
  known CSS-`uppercase` innerText harness trap (5th recurrence) —
  probe lowercase.
- **Review** — 0 hard / 2 judgements: (1) the `strip→None` override
  parse lives in both shared halves (same line twice — O1 precedent,
  acceptable duplication); (2) the outbox count line is computed
  client-side from the EXISTING envelope (zero new fields — the
  envelope contract is unchanged; the count is presentation truth).
- **The skill's `posts.py` BACKLOG (O2) is now CLOSED** — the
  dashboard form mirrors `clipper post --title/--description`.

Non-goals (standing): no auto-publish without the two-step LIVE confirm
(m10-7 no-silent-success), no auto-scheduler beyond explicit `--at`, no
new pip deps without asking (R2 lane A aims for ZERO — httpx+SigV4), no
sudo/systemd changes, no Funnel exposure without a security note.
### Y2 addendum (session 3g, later): LANDSCAPE → REAL SHORTS

User: "I want shorts posted" — the first two uploads were **1920×1080
landscape** (job created `format: landscape`), so YouTube filed them as
regular videos despite the `youtube_shorts` platform. Fix lane, all
existing machinery: (1) `qc_edits.set_clip_format → tiktok` (9:16
1080×1920) both clips; (2) `rerender --relayout` — NOTE: plain
`rerender` was a NO-OP because these clips predate render-history
snapshots (no m9-12 `before` to diff; `--relayout` is the documented
force path for pre-history clips); (3) `clipper export` re-run; (4) the
two `published` rows manually flipped to `cancelled` in the DB (m10-5
makes `published` terminal BY DESIGN — manual cleanup is the only path
for a correction re-post; flagged for a future "corrective re-post"
decision); (5) re-enqueue `--live` + `post-run` → REAL Shorts
(`shorts/VhVuxN4bNkQ` Scene 1, `shorts/jCjBHRvrbIc` Scene 2, both
read-back `private`; the `/shorts/` URL slug = YouTube's own
classification). Old landscape test videos `sV-3LFXfXKk` +
`hsTI6ItL9U0` — user to delete in Studio.

**Dashboard gap found by the user (→ new card, NOT this one):**
"Complete QC →" is an ANCHOR (`href="#clips"`, jobdetail_head.html),
per-clip approve works, but **export is CLI-only** — there is no
dashboard path from "all clips approved" to posting. Card candidate:
real "Complete QC" action (all reviewed → export → redirect to posting)
+ title/description fields on the posting form (O2).
