# SP-4 — Test-suite triage census (2026-12-16 spec / executed 2026-12-17)

> Owning card: `docs/spec/cards/sources-polish-2026-12-16.md` §SP-4.
> Authority for what SP-4 is: the card + loop-plan line 541. This document is the
> DELIVERABLE (per-file census) and the LEDGER of the executed MERGE/DELETE actions.
> Baseline at triage time: **2727 passed + 1 skipped = 2728 collected**, ruff clean,
> 173 files under `tests/`. Surviving suite after execution: **2724 collected**
> (−4 tests, all proven redundant below; every deleted test's file survives).

## The bar (card SP-4, user-amended 2026-12-16 — no approval gate)

- A test is deletable ONLY if **provably redundant**: the behavior is already covered
  by a *named surviving test*, OR it pins a feature that no longer exists (removing
  commit named). Coverage count is not the criterion — coverage LOSS is.
- **Never deletable:** behavior/contract pins, migration pins, **dist-freshness +
  ban-guard pins**, drift fences, zero-is-valid/honesty laws, loop-tooling pins.
- MERGE (consolidate overlapping pins) preferred over delete.

## Actions executed on `sources-polish-sp4-2026-12-17`

### MERGE A — ban-guard pins: 34 copy-pasted bodies → one shared helper (33 files + 1 new)

`test_real_dist_still_passes_the_ban_guard` existed **32×** (plus two differently-named
equivalents: `test_ban_guard_still_clean` in `test_ui_retirement_t1mirror_2026_12_12.py`,
`test_design_ban_guard_clean` in `test_ui_r0_2026_12_10.py`) in **≥3 drifted bodies**
(local-vs-module `check_ui_bans` import, `DIST` vs `DIST_DIR`, a `-> None` signature) —
the drift itself is the argument for the merge. Ban-guard pins are NEVER-DELETABLE, so
this is a **merge, not a deletion**: every lane keeps its OWN named test node (collection
count unchanged for these), and all bodies now call one implementation:

- **New `tests/webdist.py`** (not collected — no `test_` prefix): `assert_dist_ban_clean()`
  wraps `check_ui_bans.check_dist(DIST) == []`. Single source for the app-wide pin.
- 34 call sites rewritten; now-unused `import check_ui_bans` lines removed by ruff --fix.
- Deliberately NOT merged: `test_shipped_dist_passes_the_ban_guard`
  (`test_sp6_glass_button_2026_12_16.py`) and `test_design_ban_guard_catches_violations`
  (`test_ui_r0_2026_12_10.py`) — different mechanisms (end-to-end script exit code /
  guard-must-fire-on-bad-input), not duplicates of the clean-dist assertion.

Files merged (all keep their named pin): manualcrop_g5, opus_intake_o1, opus_intake_o2,
refinement_f3, refinement_f4, refinement_f5, refinement_f6, refinement_f8,
sources_controls_sx5, sources_manual_clip_sx3, sources_project_sx2, sources_vault_sx1,
sp10_grid_motion, sp8_motion_foundation, sp9_motion_showcase, studio_s1, studio_s2,
studio_s2b, studio_s2c, studio_s2d, studio_s3, studio_s4b, studio_s5b, studio_s7,
studio_su2, studio_su3, studio_ux1, studio_ux2, studio_ux3, studio_ux4,
ui_retirement_t2audio, ui_retirement_t3, ui_retirement_t1mirror (named variant),
ui_r0 (named variant).

### MERGE B — `test_temporal_iou_values` duplication (2 files → 1 canonical pin)

Same pure function pinned in `test_candidates.py` (3 assertions) and `test_selection.py`
(5 assertions). `test_selection.py::test_temporal_iou_reexport_is_m4_helper` proves
`selection.temporal_iou IS candidates.temporal_iou` (identity), so selection's value pin
was redundant-by-identity. **Executed:** the 2 extra selection cases (containment,
sliver-overlap) were folded into `test_candidates.py::test_temporal_iou_values`
(canonical home, full case list, zero coverage loss) and
`test_selection.py::test_temporal_iou_values` was DELETED (−1 test). The identity pin
survives — the selection re-export contract is still pinned by name.

### DELETE C — `test_metadata_mq2_2026_12_15.py::test_fallback_deterministic` (−1 test)

Redundant with **`tests/test_metadata.py::test_fallback_deterministic`** (named surviving
test). Both assert the same property of the same pure function
(`fallback_metadata`: same input ⇒ equal output + equal JSON); the MQ-2 copy pinned a
*different fixture input* to the same idiom, which adds no contract for a pure function.
The MQ-2 file's actual mission pins (G-gate re-targets, schema fence) are untouched.

### DELETE D — two dead-classic-UI CSS tombstones in `test_ui_polish_2026_12_10.py` (−2 tests)

Pins a feature that no longer exists — removing commit **`d088632`** ("ui-retirement
T1a: delete classic GET pages, partials + classic statics"):

- `test_identity_chip_monogram_hidden_on_desktop_shown_in_rail` — pinned `.sbmono`/
  `.sburule` rules in `app.css` for the classic sidebar. The sidebar died in `d088632`;
  `app.css` now serves only login/error pages; the file's own T1a comment already said
  "the sidebar identity chip died with the classic shell". Live identity chrome is
  pinned by `test_dashboard_d0_2026_12_12.py::test_identity_chip_reads_the_existing_me_endpoint`
  + R4 `/api/ui/me` envelope tests (named surviving tests).
- `test_gpu_procs_table_uses_fixed_layout` — pinned the classic GPU process table CSS
  rendered by retired `gpumon.js` (dead in `d088632`); the live SPA `#/gpu` surface is
  pinned by `test_gpu_monitor_2026_12_11.py` + W3 + F4 tests (named surviving tests).

Left in place as tombstone comments naming the covering tests + removing commit.
**Discovery recorded (future-lane candidate, NOT this lane):** `app.css` carries
~2.6k lines, mostly dead classic-UI CSS post-T1a — a cleanup card would retire both the
dead CSS and its leftover tombstones.

### Verified NOT redundant (kept — the census checked these explicitly)

- `test_missing_job_fails_cleanly` ×5, `test_second_run_skips_completed_stage` ×4,
  `test_schema_version_mismatch_fails_cleanly` ×3, `test_api_types_are_additive_optional`
  ×3, `test_reexports_from_clipper_models` ×2, `test_one_worker_stays_serial`,
  `test_per_clip_run_preserves_job_state`, `test_parallel_output_identical_to_serial`,
  `test_clip_filter_limits_work`, `test_no_roadmap_or_ban_words_in_new_sources`,
  `test_constants_match_spec` — same NAME, different subjects/layers (stage vs contract
  vs service). Name collision ≠ redundancy.
- `test_delete_clip_removes_row_and_files` vs `test_delete_job_removes_rows_and_files` —
  different subjects.
- `test_shutdown_endpoint_contract` (`test_web_controls_2026.py`) vs `test_web_ctl.py` —
  different surfaces (HTTP endpoint vs CLI driver).
- `test_committed_dist_carries_*` dist-freshness pins — per-lane unique content checks,
  never-delete class.
- `test_audit_fixes_2026_12_07.py` — T1a/T1b-RE-AIMED pins (classic routes → `/api/ui`
  JSON mirrors): live contract pins, not orphans.

## Per-file census (173 files, alphabetical within family)

Class legend: **K** = KEEP · **K+M** = KEEP with an SP-4 merge inside · **K−** = KEEP
file with SP-4 deletions inside (file + remaining tests survive). Every row: what the
file pins. Era is the owning milestone/lane.

### Core pipeline contracts & stages (M-era)

| File | Tests | Class | Pins |
|---|---|---|---|
| test_analysis.py | 21 | K | analysis pure logic + contracts |
| test_analysis_stage.py | 10 | K | analysis stage orchestration, skip-if-done |
| test_asr.py | 6 | K | ASR adapter + fixture |
| test_candidates.py | 41 | K+M | candidate generation, IoU/NMS (canonical temporal_iou home since SP-4), cand_id laws |
| test_candidates_stage.py | 12 | K | candidates stage wiring |
| test_captions.py | 15 | K | caption rendering contracts |
| test_caption_landscape_c1.py | 7 | K | C1 landscape caption lane pins |
| test_clip_plans_stage.py | 13 | K | clip-plans stage wiring |
| test_config.py | 9 | K | config loading/defaults |
| test_cuts.py | 16 | K | cut computation contracts |
| test_db_helpers.py | 11 | K | DB helper contracts |
| test_db_init.py | 3 | K | DB init/migration pin |
| test_devices.py | 3 | K | device manager + nvidia-smi fallback |
| test_ingest.py | 3 | K | ingest contracts |
| test_ingest_race_2026_12_10.py | 4 | K | ingest race/lock drift fence |
| test_layouts.py | 33 | K | layout pure logic |
| test_layout_stage.py | 11 | K | layout stage wiring |
| test_layout_parallel_p2.py | 6 | K | P2 parallel layout pins |
| test_llm_client.py | 11 | K | LLM client contracts (fixture-only) |
| test_llm_config.py | 4 | K | LLM config pins |
| test_llm_runtime.py | 19 | K | LLM runtime orchestration |
| test_metadata.py | 25 | K | metadata/fallback contracts — canonical `test_fallback_deterministic` home (covers DELETE C) |
| test_scoring.py | 23 | K | scoring pure logic |
| test_scoring_contracts.py | 6 | K | scoring model round-trips |
| test_scoring_stage.py | 17 | K | scoring stage wiring |
| test_selection.py | 18 | K− | selection gates/suppression; SP-4 removed redundant temporal_iou value pin (identity pin survives; see MERGE B) |
| test_selection_stage.py | 8 | K | selection stage wiring |
| test_sentences.py | 6 | K | sentence segmentation pins |
| test_tracking.py | 48 | K | tracking pure logic (largest single-domain file) |
| test_vision.py | 31 | K | vision adapter contracts |
| test_render_adapter.py | 60 | K | render adapter — biggest contract file |
| test_render_contracts.py | 6 | K | render model round-trips |
| test_render_job.py | 3 | K | render job entry |
| test_render_paths.py | 9 | K | ffmpeg filter-script generation |
| test_render_stage.py | 17 | K | render stage wiring |
| test_render_parallel_p3.py | 6 | K | P3 parallel render pins |
| test_render_auto_p6.py | 11 | K | P6 auto-render pins |
| test_render_gpus_p5a.py | 8 | K | P5a GPU render pins |
| test_worker.py | 9 | K | worker loop |
| test_worker_contracts.py | 9 | K | stage/job report contracts incl. zero-is-valid |
| test_worker_plan.py | 20 | K | worker planning |
| test_worker_stages.py | 23 | K | per-stage worker behavior |
| test_worker_plan/… (select_job_script.py) | 5 | K | select-job script pins |
| test_multijob_p5b.py | 10 | K | P5b multi-job pins |
| test_multijob_p5c_2026_12_12.py | 6 | K | P5c multi-job pins |
| test_gpu_core_w2_2026_12_10.py | 10 | K | W2 GPU core pins |
| test_gpu_occupancy_p5d_2026_12_12.py | 12 | K | P5d GPU occupancy pins |
| test_cuda_env.py | 24 | K | cuda_env.sh contract pins |
| test_s6a_eval_harness_2026_12_14.py | 5 | K | S6a eval harness pins (loop-tooling adjacent — never-delete) |
| test_ur6_eval_harness_2026_12_15.py | 20 | K | UR-6 worksheet/eval harness pins |
| test_m9_assets.py / test_m9b_resolution.py / test_m9c_assets.py / test_m9d_qc_actions.py / test_m9e_rerender.py / test_m9g_mutations.py / test_m9_models.py | 10/40/22/41/31/21/22 | K | M9 asset/resolution/QC/rerender/mutation/model contract families |
| test_m10a_db.py / test_m10a_models.py | 7/17 | K | M10a outbox DB + models |
| test_m10b_credentials.py / test_m10b_post_adapters.py | 11/26 | K | M10b credential store + posting adapters |
| test_m10c_post_worker.py | 23 | K | M10c posting worker |
| test_m10x_export_path.py / _platform_secrets.py / _post_overrides.py / _s3sign.py / _t1_i1_adapters.py / _t1_t2_bootstrap.py / _y1_post_auth.py | 4/10/3/9/31/12/15 | K | M10x posting follow-on lanes |
| test_m11_js_runtimes.py / test_m11_sources.py | 11/16 | K | M11 JS runtimes + URL sources |
| test_m12_runsvc.py | 6 | K | M12 run-service pins |
| test_m13_auth.py | 30 | K | M13 auth contracts |

### Ops / tooling / security (never-delete classes)

| File | Tests | Class | Pins |
|---|---|---|---|
| test_loop_tooling.py | 5 | K | **loop-tooling pins — never-delete**: vendored driver + safety guards, loop-plan grammar, README/runbook honesty |
| test_fixtures.py | 2 | K | words.json fixture existence + make_fixtures script symbols (weak but cheap; deletion would need a covering-pin argument the fixture law doesn't need — kept per "coverage count is not the criterion") |
| test_doctor.py | 2 | K | doctor command runs |
| test_storage_root.py | 6 | K | storage-root gating (mount checks, honest failure messages) |
| test_security_hardening.py | 14 | K | security hardening contracts |
| test_repair_stale_paths_2026_12_08.py | 2 | K | stale-path repair (pure rewrite + e2e) |
| test_delete_job_2026_12_08.py | 5 | K | delete-job rows+files (different subject from clip delete) |
| test_button_integrity.py | 2 | K | JS/template URL→route drift fence |
| test_web_ctl.py | 17 | K | web control CLI driver |
| test_web_controls_2026.py | 8 | K | web control endpoints incl. shutdown contract |
| test_audit_fixes_2026_12_07.py | 16 | K | audit fixes; T1a/T1b-re-aimed `/api/ui` mirror pins — live contracts |
| test_dashboard_fixes_2026_12_08.py | 11 | K | dashboard fixes incl. clip delete (not job delete) |

### UI eras: R-lanes, dashboard D, polish, retirement T (classic-shell era + SPA)

| File | Tests | Class | Pins |
|---|---|---|---|
| test_ui_r0_2026_12_10.py | 7 | K+M | design ban guard CANONICAL file (clean pin merged to helper; catches-violations kept — different mechanism) |
| test_ui_r1_2026_12_10.py | 6 | K | R1 layout shell pins |
| test_ui_r2_2026_12_11.py | 16 | K | R2 pins |
| test_ui_r3_2026_12_11.py | 9 | K | R3 pins |
| test_ui_r4_2026_12_11.py | 19 | K | R4 JSON mirror + /api/ui/me envelope (covers DELETE D identity chrome) |
| test_ui_r5_2026_12_11.py | 14 | K | R5 pins |
| test_ui_polish_2026_12_10.py | 1 | K− | users-envelope self-mark; SP-4 removed 2 dead-classic-CSS tombstones (DELETE D; d088632) |
| test_ui_polish_2026_12_11.py | 4 | K | **dist-freshness pins — never-delete** |
| test_dashboard_d0/d1/d2/d3_2026_12_12.py | 8/12/11/12 | K | dashboard-evolution lanes; d0 identity chip = covering pin for DELETE D |
| test_gpu_monitor_2026_12_11.py | 10 | K | GPU page envelope (covering pin for DELETE D GPU table) |
| test_gpuhist_g1_2026_12_10.py | 5 | K | G1 GPU history pins |
| test_gpu_web_w3_2026_12_10.py | 7 | K | W3 GPU web pins |
| test_downloads_d1_2026_12_10.py | 9 | K | D1 downloads pins |
| test_error_pages_2026_12_10.py | 6 | K | server-rendered error pages (still live) |
| test_roles_w1_2026_12_10.py | 13 | K | W1 roles pins |
| test_users_w4_2026_12_10.py | 9 | K | W4 users pins |
| test_access-era: test_m13_auth (above) | — | — | auth covered in M-family |
| test_ui_retirement_t1a_2026_12_12.py | 12 | K | T1a: classic routes dead (drift fence for the deletion itself) |
| test_ui_retirement_t1b_2026_12_12.py | 10 | K | T1b: classic POST routes dead |
| test_ui_retirement_t1mirror_2026_12_12.py | 19 | K+M | T1mirror JSON mirrors; ban-guard named-variant merged to helper |
| test_ui_retirement_t2audio_2026_12_12.py | 8 | K | T2 source-audio pins |
| test_ui_retirement_t2hook_2026_12_12.py | 7 | K | T2 hook-overlay REMOVAL fence (pins absence — never-delete class) |
| test_ui_retirement_t3_2026_12_12.py | 8 | K | T3 video-behind-glass pins |
| test_video_editor_v0_2026_12_12.py | 17 | K | V0 editor pins |

### Studio S-era (glass paradigm) + follow-ups

| File | Tests | Class | Pins |
|---|---|---|---|
| test_studio_s0_2026_12_11.py | 12 | K | S0 glass tokens/primitives |
| test_studio_s1_2026_12_11.py | 5 | K+M | S1 reskin washes (S1 rationale comment preserved in merged pin) |
| test_studio_s2/s2b/s2c/s2d_2026_12_11.py | 10/6/3/6 | K+M | S2 lane pins |
| test_studio_s3_2026_12_11.py | 7 | K+M | S3 pins |
| test_studio_s3u_2026_12_11.py | 9 | K | S3u pins |
| test_studio_s4a_2026_12_12.py | 18 | K | S4a pins |
| test_studio_s4b_2026_12_12.py | 11 | K+M | S4b pins (hand-patched body — pattern skipped it) |
| test_studio_s5a_2026_12_12.py | 10 | K | S5a pins |
| test_studio_s5b_2026_12_12.py | 13 | K+M | S5b pins (hand-patched body) |
| test_studio_s7_2026_12_12.py | 9 | K+M | S7 pins |
| test_studio_su1_2026_12_16.py | 14 | K | SU-1 pins |
| test_studio_su2_2026_12_16.py | 18 | K+M | SU-2 pins |
| test_studio_su3_2026_12_16.py | 10 | K+M | SU-3 pins |
| test_studio_ux1..ux4_2026_12_16.py | 14/17/14/13 | K+M | UX-1..4 pins |
| test_opus_intake_o0/o1/o2_2026_12_12.py | 9/11/10 | K(+M o1,o2) | Opus intake lanes; honesty fences |
| test_social_o1_2026_12_12.py | 11 | K | social O1 pins |
| test_social_o2_2026_12_12.py | 8 | K | social O2 pins |
| test_refinement_f1..f8_2026_12_13.py | 7/7/10/16/14/8/16 | K(+M f3,f4,f5,f6,f8) | refinement lanes; dist-freshness pins per lane (never-delete) |
| test_sp5_nav_drawer_2026_12_16.py | 15 | K | SP-5 drawer pins + dist-freshness |
| test_sp6_glass_button_2026_12_16.py | 14 | K | SP-6 GlassButton pins; subprocess ban-guard kept (different mechanism) |
| test_sp8_motion_foundation_2026_12_16.py | 10 | K+M | SP-8 pins |
| test_sp9_motion_showcase_2026_12_16.py | 14 | K+M | SP-9 pins |
| test_sp10_grid_motion_2026_12_16.py | 11 | K+M | SP-10 pins |
| test_sp11_button_sweep_2026_12_17.py | 7 | K | SP-11 sweep census fence + **dist-freshness (never-delete)** |

### Manual-crop G, quickclip Q, subjects UR, metadata MQ, sources SX, bulk

| File | Tests | Class | Pins |
|---|---|---|---|
| test_manualcrop_g1..g5_2026_12_13.py | 26/18/23/15/15 | K(+M g5) | manual-crop lanes |
| test_quickclip_q3/q4/q6_2026_12_09.py | 21/36/21 | K | quickclip lanes |
| test_subjects_ur1..ur4b_2026_12_14/15.py | 27/27/17/37/20 | K | subject-track lanes UR-1..UR-4b |
| test_metadata_mq2_2026_12_15.py | 15 | K− | MQ-2 G-gates; SP-4 removed redundant determinism copy (DELETE C) |
| test_facedec_fast_p1.py | 12 | K | P1 facedec pins |
| test_faces.py | 36 | K | faces contracts |
| test_bench_m7.py | 5 | K | M7 bench harness pins |
| test_sources_vault_sx1 / _project_sx2 / _manual_clip_sx3 / _controls_sx5 | 23/23/14/15 | K+M | sources-vault lanes |
| test_sources_home_download_2026_12_16.py | 8 | K | home download pins |
| test_bulk_delete_sx4_2026_12_16.py | 32 | K | SX-4 bulk delete pins |
| test_hookline_sx6_2026_12_16.py | 18 | K | SX-6 hookline zero-is-valid pins |

## Ledger deltas

| Action | Files | Tests Δ |
|---|---|---|
| MERGE A (ban-guard → `tests/webdist.py`) | 33 modified + 1 new helper | 0 (34 pins survive by name) |
| MERGE B (temporal_iou) | 2 | −1 |
| DELETE C (mq2 determinism copy) | 1 | −1 |
| DELETE D (classic-CSS tombstones) | 1 | −2 |
| **Total** | **37 modified, 1 added** | **2728 → 2724 collected** |

Suite after execution: `pytest -q` full run + `ruff check .` recorded in the loop-plan
ledger line for session 64. No dist/UI sources touched → no build/tsc/ban-guard gate
beyond the suite itself (the ban-guard pins in the suite ARE that gate).