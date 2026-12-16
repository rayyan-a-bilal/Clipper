---
name: clipper-codegen
description: Use when writing or extending pipeline code in /home/rbilal/clipper — new stage wiring, adapters, services, pure-logic modules, DB helpers, or CLI commands. Defines exactly WHERE code goes, the red-green test discipline, the "write only what the card requires" rules, and the clipper invariants (pure core, schema_version, zero-is-valid, lock discipline).
---

# Clipper codegen skill

Load `.agents/skills/clipper-project/SKILL.md` for paths, venv ritual, milestone state, and DoD. This skill governs HOW code gets written.

## Golden rules (in priority order)

1. **The card is the spec.** Implement exactly the numbered steps in the task card. Not the next milestone. Not "while I'm here" improvements. Not an abstraction for a caller that doesn't exist yet.
2. **Reuse before write.** A coarse stage runner must wrap EXACTLY ONE existing stage function (M8c precedent) — never reimplement M1–M7 logic. If a behavior exists in `qc_edits`/`post_worker`/`stages/*`, delegate.
3. **Pure logic first, I/O behind adapters — no exceptions.** New business logic lives as a pure top-level module (`src/clipper/<name>.py`, no disk/network/GPU imports at module load). New I/O goes in `adapters/` with a CPU-only Fixture/Mock written in the SAME commit.
4. **Contracts live only in `models/`** with `schema_version=1`, re-exported from `clipper.models`. Artifacts written canonical: `model_dump_json(indent=2)` + newline; golden fixtures stay byte-identical.
5. **Zero is valid.** Every path must be tested for the empty case (0 candidates, 0 clips, missing overrides = empty). An empty result is SUCCESS, not an error.
6. **No new dependencies without explicit approval.** The pyproject header comments are law (scenedetect `--no-deps`, headless-only cv2, vendored htmx).
7. **Spec-first for shipped behavior:** constants/contracts of COMPLETE milestones change only via a dated decision entry in `docs/spec/m#.md` (old values recorded) BEFORE the code.
8. **Surgical edits:** changed lines trace to the card only. Match existing style; no drive-by refactors; unrelated dead code/quirks get MENTIONED in the report, never deleted (rule: don't delete user work without asking).
9. **Goal-driven steps:** before coding, write the card's steps as `step → verify: concrete check`; tick each from fresh output. Multi-step changes with weak per-step checks are how "M5b done" hides a broken M5c input.

## Code placement map

| Thing | Goes in |
|---|---|
| Data shapes | `models/` (one file per artifact family, `schema_version=1`) |
| Disk/ffmpeg/network/LLM/face I/O | `adapters/` + `get_*` factory |
| Orchestration of one stage | `stages/<name>.py` (typed in → artifact → typed out) |
| Business rules (selection, cuts, overrides, posting logic, tracking, layouts, captions) | pure top-level modules |
| Concurrency/lock ownership | `worker.py` / `post_worker.py` ONLY — one lane one lock |
| Platform credentials (posting) | 0600 JSON files via `adapters/credentials.py` — `load_youtube` (env triple wins) + `load_tiktok`/`load_instagram`/`load_r2` (`PlatformSecrets`, repr-redacted secrets, M10x 2026-12-10); generic `write_secrets_file` for bootstraps; NEVER env-dump new platform secrets into `/etc/clipper.env` |
| Crypto/signing primitives | pure top-level modules — see `s3sign.py` (SigV4, proven vs the official AWS get-vanilla vector): caller supplies ALL timestamps, tests pin byte-identical output |
| Pure serializers over artifacts (API-view shaping) | pure top-level modules — see `overlay.py` (studio S4a, 2026-12-12): `tracking_overlay(ClipLayoutArtifact)` → normalized 0..1 boxes, zero-is-valid, transient view — NEVER a new persisted artifact |
| Thin CLI + job scripts | `cli.py` / `scripts/*_job.py` |
| Browser surface | `web/` (see `clipper-ui` skill) |

## Red-green discipline (TDD, clipper flavor)

```
RED      add test in the owning tests/test_<module>.py FIRST — one behavior,
         real code path, fixture/mock adapter, CPU-only.
watch it fail correctly (not an import error, not a typo error)
GREEN    minimal code to pass. The smallest function the card names —
         no options objects, no hooks, no generics.
watch it pass + run the FULL suite (pytest -m "not gpu" -q) + ruff BEFORE
         considering anything done. A green file is not a green suite.
```

Test hygiene (landmines already paid for):
- NEVER pop a parent package from `sys.modules` in a test (the M5 `clipper.adapters` incident). Pop/restore leaf modules only; monkeypatch the exact bound module object (e.g. `worker_stages.media_adapters.get_adapter`).
- Mock the factories (`get_llm_client` / `get_adapter` / `get_scene_adapter`); never real Ollama, ffmpeg, or nvidia-smi in tests.
- Render/caption/ASS changes need the render assay: burn a tiny real fixture through ffmpeg+libass and inspect pixels — string-assertion tests cannot see them.
- Full suite should stay ~10–20s wall; minutes means a fixture/DB timeout regression (M0 db-init precedent) — investigate, don't wait.
- Assumption of environment failures: read the ACTUAL exception first (M6d `cv2.Mat` vs ndarray, sqlite busy-timeout swallowed by `except: pass`).

## Standard patterns to copy (read one example before writing)

- **Stage:** `stages/layout.py` (adapters injected, artifact write, `StageError` naming the missing artifact + producer).
- **Adapter with factory + mock:** `adapters/faces.py` / `adapters/llm.py` (fail loudly on wrong backend; lazy heavy imports inside functions — `adapters/scenes.py` pattern keeps package import light).
- **Service under a lock with typed errors + 409/PID:** `qc_edits.py` (`worker_lock`) and `post_worker.py` (`post.lock`).
- **Override a payload field per-post WITHOUT new pure surface (m10-13 precedent):** `post_worker.enqueue(title=, description=)` packs overrides into the existing `PostingOverrides` model and hands it to `posting.build_payload` as the job-override slot — precedence (override > cfg > plan > hard default) is untouched. When a live-run gap needs a per-item correction, look for an EXISTING override channel first; add pure surface only when none fits.
- **Pure resolver with layer precedence:** `overrides.py`.
- **Pure geometry over an existing artifact channel (G1 manual-crop precedent):** `manualcrop.py` — a NEW single-purpose pure module (imports only `clipper.models`) when an existing pure surface would have to grow an unrelated concern; validation lives in ONE place with a typed `…Error(ValueError)` the future mirror coerces to 422; zero-is-valid returns the INPUT object by identity (pinned). G2 extension: the RESOLUTION side (`resolve_manual_crop` + `ResolvedManualCrop`) lives in `overrides.py` (the resolution surface — CLIP-layer precedence + provenance sources), and a new invalidation cause gets its OWN dirty token (`"manual_crop"`, NOT a `"layout"` alias — dirty tokens are per-consequence: this one invalidates the video pass but never relayouts).
- **Dirty-set rerender + versioned outputs:** `rerender.py`.
- **CLI command:** `cli.py` (typer group; flags not positional for services like `web`).
- **DB helper (additive):** `db.py` — migrations are APPEND-only; the version row is written on `init_db`'s own connection (M0 lesson). Current schema **v10** (2026-12-16 SX-1: `sources` table + nullable `jobs.source_id`; module helpers `create_source`/`get_source`/`list_sources`). Additive-migration pins live in `tests/test_db_init.py` (`EXPECT_VERSION`) — a new migration re-aims that constant, never edits v1–v9.
- **Vault import (SX-1 precedent):** `vault.py` — a service that lands a file in `cfg.sources.dir` WITHOUT creating a job (`import_url_to_vault` / `import_staged_to_vault`): probe HARD (unprobeable → typed failure + staged file removed inside `_finalize` — the runner can't know the landed path), thumbnail BEST-EFFORT (`adapters/media.grab_video_thumbnail`, failure → `thumbnail: null`), task kinds `source_import`/`source_upload` in `web/queue.py`. Spooling is ONE copy: `uploads.spool_upload`. Config gotcha (2026-12-16, binding): `Config.load_config()` reads `config.yaml` as INIT KWARGS which BEAT `CLIPPER_*` env vars — throwaway servers touching storage paths must run from a CWD with a local `config.yaml` or they inherit the repo's prod yaml.
- **Config knob:** `config.py` field (`CLIPPER_` env / `.env`) + `config.yaml` entry + (if per-item) an override parameter threaded as a plain function argument (`forced_layout` pattern).

## Error-handling style

- Typed domain error per lane (`StageError`, `WorkerError`, `QCEditsError` family, `PostWorkerError`, `CutError` with reason). The message names the concrete missing piece (artifact, file, lock holder, platform) and what produces it.
- Metadata/LLM failures: retry → deterministic fallback + warning → job continues (a slow dependency never fails the job). Hard I/O failures in required stages: raise typed, clean, no stack-trace 500-equivalents.
- Secrets never in messages/logs; redact at the lane boundary (`posts.redact()` precedent).

## Definition of done (unchanged, non-negotiable)

```bash
cd /home/rbilal/clipper && source .venv/bin/activate
python -m pytest -m "not gpu" -q     # paste: N passed
python -m ruff check .              # paste: All checks passed!
```
Plus: card steps 1:1, spec entry if behavior changed, AGENTS.md + milestones.md status line updated, committed on the card's branch, skill files fixed if any long-lived fact changed. STOP at the milestone boundary.

(S4a fact, 2026-12-12: format vocabulary is ENUM-derived — `tuple(f.value for f in FormatPreset)`; adding a preset = one enum member + `dims`/`rational` map entries + additive `ClipLayoutArtifact.format` Literal, and every validation site picks it up automatically. `FormatPreset` now includes `portrait45` = 4:5, 1080×1350.)
