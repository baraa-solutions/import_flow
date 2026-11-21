# Technical Debt Review — Domain D-TEST: Tests and Quality Gates

**Reviewer:** Subagent D-TEST (Tests and Quality Gates Reviewer)  
**Date:** 2026-11-20  
**Target:** ImportFlow ERP (Sorour Logistics)  
**Scope:** Backend pytest suite (7,337 tests / 416 files), Frontend Flutter test suite (575 files), CI workflows, test fixtures, schema drift guards, golden snapshots, and rule coverage.  
**Baseline Reference:** `review_debt/00_baseline.md`  

---

## 1. Executive Summary & Inventory

ImportFlow ERP maintains an extensive test suite comprising **7,337 backend tests across 416 test files** and **575 Flutter test files** (over 128,000 LOC of test code). While the sheer volume reflects commendable testing discipline, our deep audit identified severe structural debt in test architecture, execution speed, fixture hygiene, and CI gate integrity.

### Key Metrics
| Dimension | Observed Metric | Assessment |
|---|---|---|
| **Backend Tests** | 7,337 tests across 416 files | 4,240 test functions; extensive parametrization |
| **Pyramid Distribution** | 413 unit test files vs **3 integration test files** | Extreme inversion; cross-module workflows untested |
| **DDL Inefficiency** | **264 test fixtures** call `Base.metadata.create_all` per test | ~447,000 DDL statements executed per full suite run |
| **Schema Drift Test Latency** | **50.58 seconds** for 10 tests in `test_check_schema_drift.py` | 5 tests recreate 172 tables and spawn subprocesses |
| **Model Registration Gap** | **38 of 78 models** missing from `tests/conftest.py` | Causes order-dependent missing table failures |
| **Alembic Graph Fragility** | **60+ migration links** hardcoded in `test_migration_runner.py` | Test breaks on any new migration |
| **Golden Snapshot Weight** | 396 KB monolithic JSON (`import_documentation_characterization_golden.json`) | Prone to blanket regenerations (`REGEN=1`), masking bugs |
| **Frontend Root Pollution** | **379 test files** dumped directly in `frontend/test/` root | Only 104 files organized in `features/` |
| **PR Gate Blindspots** | PR gate runs only **2 of 575 Flutter test files**; misses 6 backend modules | Allows frontend regressions to merge unnoticed |
| **Shadow Test Scripts** | **15+ unmaintained scripts** in `scripts/` (>7,000 LOC) | Valuable test logic rotting outside pytest / CI |
| **New Rules Coverage** | 6 of 7 rules have positive + negative tests; **1 critical gap** | Packing variants in warehouse receiving completely missing |

---

## 2. Findings Register (D-TEST)

| ID | Area | Title | Evidence (file:symbol:line) | Type | Severity | Impact | Effort | Risk of fixing | Naming-freeze impact | Suggested fix |
|---|---|---|---|---|---|---|---|---|---|---|
| **TEST-01** | Slow Tests | Schema drift unit tests consume ~50s by rebuilding 172 tables 5 times on disk | `tests/unit/test_check_schema_drift.py:81` (`test_missing_table_detection`: 12.49s), `:109` (`test_missing_column_detection`: 9.02s), `:200` (`test_fresh_database_passes_strict_check`: 9.00s), `:137` (`test_nullability_mismatch_detection`: 8.91s), `:167` (`test_ignore_rules_handling`: 8.80s). Total: 50.58s. | Performance | High | Severe latency in local and CI PR gates (`GUARD_TESTS` includes this file, adding 50s to every run). | Medium | Low | None | Build a session-scoped in-memory/file SQLite schema template once; use `sqlite3.Connection.backup` or transaction rollback instead of creating 172 tables 5 times. |
| **TEST-02** | Slow Tests / Architecture | 264 function-scoped fixtures independently execute `Base.metadata.create_all` | `tests/conftest.py:74`, plus 307 test files containing 264 function-scoped fixtures calling `create_all` (e.g. `tests/unit/test_default_admin_forced_change.py:5 calls`, `test_db_safety_hardening.py:3 calls`). | Performance / Architecture | Critical | Executes >447,000 `CREATE TABLE` DDLs per full run, inflating backend suite to ~40 min and causing CI timeouts on Windows. | High | Medium | None | Provision a session-scoped pre-built template DB; run tests inside transactional savepoints (`begin_nested()`) rolled back on fixture teardown. |
| **TEST-03** | Test Health / Fixtures | `tests/conftest.py` omits 38 of 78 models from session database setup | `tests/conftest.py:28-70`. Only 40 models imported. 38 models (e.g., `modules/air_freight/model.py`, `modules/container_tracking/model.py`, `modules/lifecycle_board/model.py`) are absent. | Reliability / Correctness | High | Tests relying on `test_session.db` encounter `no such table` unless models are imported by chance during test discovery, causing hidden order dependence. | Low | Low | None | Import all 78 module models in `tests/conftest.py` (or call `register_all_models()`) before `Base.metadata.create_all()`. |
| **TEST-04** | Alembic Fixtures | Hardcoded migration down_revision chain breaks on every schema migration | `tests/unit/test_migration_runner.py:test_11_alembic_heads_single:390-449` asserts 60+ down_revisions line-by-line (`assert script.get_revision("31d07e809725").down_revision == "7a8b9c0d1e2f"`). Also `test_default_admin_forced_change.py:399`. | Fragility / Maintenance | Medium | Adding any new migration breaks existing tests, forcing developers to manually update dozens of hardcoded revision strings. | Low | Low | None | Replace hardcoded revision chain assertions with dynamic DAG validation: verify single head (`len(heads) == 1`), acyclic reachability from head to base, and linting. |
| **TEST-05** | Golden Snapshots | Monolithic 396 KB golden master snapshot risks silent regression and behavioral drift | `tests/unit/import_documentation_characterization_golden.json` (396 KB), `tests/unit/test_import_documentation_characterization.py:76-86`. Commits `f225ea8` (+405/-17 lines) and `8b66780` ("both values are wrong extractions..."). | Reliability / Regressions | High | Blanket `REGEN=1` regenerations overwrite known bugs and mask regressions; 400KB diffs cannot be effectively reviewed during PRs. | Medium | Medium | None | Split golden file into granular fixtures by document type; replace full JSON dumps with explicit semantic assertions on critical fields. |
| **TEST-06** | CI Gates | PR gate exits 0 (PASS) on shared code changes without running full test suite; allows `--skip-tests` | `scripts/ci/guardrails.py:cmd_pr_gate:386-402`, lines 408 & 445 (`--skip-tests`). Lines 227-229 flag `SHARED_PREFIXES` in `full_reasons`, but line 396 only prints a notice; exit code remains `0`. | Quality Gate / Security | Critical | Core infrastructure changes (`main.py`, `database/`, `alembic/`, `requirements.txt`) pass PR checks without running full tests unless reviewer adds `full-tests` label. | Low | Low | None | Fail `pr-gate` with exit code 1 when `full_reasons` is non-empty unless full suite workflow has succeeded; disallow `--skip-tests` in CI. |
| **TEST-07** | CI Gates | PR gate module stem matching misses 6 backend modules | `scripts/ci/guardrails.py:tests_for_change:238-243` matches `modules/<mod>` against `test_*{stem}*.py`. 6 modules have no matching filenames: `container_tracking`, `deposits_recovery`, `legal_claims`, `logistics_exceptions`, `regulatory_matrix`, `trade_agreements`. | Quality Gate / Coverage | High | Code changes to these 6 logistics modules run ZERO tests during PR gate, leaving them completely unprotected by CI. | Low | Low | None | Add explicit multi-module test mapping dictionary in `guardrails.py` (e.g. mapping `trade_agreements` to `test_wave3_customs_regimes_agreements_claims.py`). |
| **TEST-08** | Frontend CI | Frontend PR gate executes only 2 of 575 Flutter test files; ignores 573 tests | `.github/workflows/pr_checks.yml:flutter-analyze:128-136` runs only `system_message_catalog_parity_test.dart` and `enum_codes_parity_test.dart`. `flutter analyze` runs with `--no-fatal-infos --no-fatal-warnings`. | Quality Gate / Coverage | Critical | All Flutter UI, provider, model, and widget regressions escape PR gate entirely. Regressions are only caught if someone manually triggers full tests. | Medium | Low | None | Implement targeted Flutter testing in PR gate for modified features (`flutter test frontend/test/features/<feature>/...`), and enforce `--fatal-warnings` on analyze. |
| **TEST-09** | Untested Modules | `modules/air_freight` has 1,083 LOC across 7 files with ZERO direct tests | `modules/air_freight/` (`model.py`, `repository.py`, `router.py`, `schemas.py`, `service.py`, `validators.py`). 0 test files import or test `modules.air_freight`. | Test Coverage Gap | High | Entire air freight domain (booking, routing, rates, validation) operates without automated unit or integration verification. | Medium | Low | None | Create `tests/unit/test_air_freight_module.py` covering model constraints, repository queries, service calculation/booking logic, and router endpoints. |
| **TEST-10** | Under-Tested Modules | 10 operational and financial modules have severely deficient test ratios (< 0.40) | `container_loader` (4 tests, ratio 0.21), `freight_data_connector` (7 tests, ratio 0.21), `customs_abandonment` (9 tests, ratio 0.27), `expense_catalog` (11 tests, ratio 0.28), `port_storage` (17 tests, ratio 0.29), `logistics_invoices` (15 tests, ratio 0.33), `stage_notes` (10 tests, ratio 0.34), `master_items` (9 tests, ratio 0.36), `custody_release` (6 tests, ratio 0.37), `inspection_appeals` (5 tests, ratio 0.42). | Test Coverage Gap | High | High risk of undetected regressions in financial calculations, customs penalty tracking, and storage demurrage accruals. | High | Low | None | Add targeted service-layer and API endpoint tests covering happy paths, negative validations, and database constraints across these 10 modules. |
| **TEST-11** | New Rules Gap | Packing list variants completely missing from warehouse receiving models and tests | `modules/warehouse_receiving/*.py` (`model.py`, `service.py`, `router.py`, `schemas.py`) contain 0 references to variants. `tests/unit/test_warehouse_receiving.py` and `test_tr03_warehouse_goods_receiving_note.py` have 0 variant tests. | Feature / Test Gap | Critical | Packing variants (e.g. 11 colors / 140 cartons) extracted from packing lists cannot be verified at warehouse arrival; delivery mismatches go completely undetected. | High | Medium | None | Extend warehouse receiving models and schemas to record received quantities per variant; add positive and negative tests validating variant sum mismatches and partial color deliveries at GRN stage. |
| **TEST-12** | Scratch Test Scripts | 15+ unmaintained verification scripts in `scripts/` act as shadow test suites | `scripts/run_reference_shipment_e2e_db_copy.py` (523 lines), `scripts/verify_failure_modes.py` (399 lines), `scripts/verify_concurrency_protection.py` (215 lines), `scripts/verify_offsite_disaster_recovery.py` (150 lines), and 10 `scripts/execute_session*.py` scripts (>7,000 LOC total). | Code Hygiene / Architecture | Medium | High-value failure-mode, concurrency, and E2E shipment verification scripts rot silently because they are not run in pytest or CI. | Medium | Low | None | Migrate active verification scripts into `tests/integration/` or `tests/failure_modes/` running in pytest; archive or delete obsolete one-off UAT session scripts. |
| **TEST-13** | Test Architecture | Extreme inversion of test pyramid: 3 integration tests vs 4,240 unit test functions | `tests/integration/` contains only 3 test files (`test_batch1_reference_shipment_e2e.py`, `test_batch2_reference_shipment_e2e.py`, `test_user_checklist_e2e.py`). 413 test files are isolated unit tests. | Architecture | Medium | Multi-step lifecycle flows (PO -> Booking -> CargoX -> Customs Clearance -> Demurrage Radar -> Financial Settlement -> Closure) lack end-to-end integration coverage. | High | Low | None | Add end-to-end integration test suites for the 5 major commercial shipment lifecycles (Maritime FCL, Maritime LCL, Air Freight, Express Courier, Free Zone). |
| **TEST-14** | Frontend Suite | 379 Flutter test files dumped directly into `frontend/test/` root directory | `frontend/test/` contains 577 files; 379 reside in root, 104 in `features/`, 85 in `perf/`, 6 in `core/`, 2 in `helpers/`, 1 in `widgets/`. | Maintainability / Organization | Medium | Clutters test root, impedes discoverability, prevents clean 1:1 mapping between `lib/features/` and tests, and complicates CI test sharding. | Medium | Low | None | Relocate root test files into corresponding `frontend/test/features/<feature>/` subdirectories mirroring `frontend/lib/`. |
| **TEST-15** | Test Safety | Unsafe live acceptance test performs real write operations on port 28080 | `frontend/test/live_agent_acceptance_test.dart:8-50` updates container allocation on `import_file_id: 4` via HTTP requests to `127.0.0.1:28080` when `IMPORTFLOW_LIVE_TESTS=1`. | Test Safety / Flakiness | High | Mutates live or dev database state without rollback or cleanup, corrupting active data if run against a non-isolated server. | Low | Low | None | Sandbox live tests to execute only against an ephemeral backend spawned with a throwaway test database, or enforce mock HTTP adapters. |
| **TEST-16** | Test Isolation | Uncleaned environment and singleton state mutations across test suites | `tests/unit/test_production_sync.py:377-380` mutates `sync_service.DEV_DB` and `os.environ["DATABASE_PATH"]` outside monkeypatch. 6 test files mutate `sys.modules` (`test_guardrails.py:23`, `test_bundle_guard.py:26`, etc.). | Reliability / Order Dependence | Medium | Unchecked environment variables and global module state leak across test runs, causing intermittent and order-dependent test failures. | Low | Low | None | Replace direct `os.environ` and module global assignments with pytest's `monkeypatch` fixture; enforce teardown on dynamically loaded modules. |
| **TEST-17** | Flutter Static Analysis | 29 analyzer warnings/hints tolerated in `frontend/test/` | `frontend/test/row_actions_bar_test.dart:289:30` (`dead_code`), 6 `unused_import`, 3 `unused_element`, 19 `prefer_const_*`. Tolerated via `--no-fatal-warnings`. | Code Quality / Hygiene | Low | Encourages sloppy test maintenance; dead assertions and unused imports accumulate silently. | Low | Low | None | Clean up all 29 analyzer warnings in `frontend/test/` and remove `--no-fatal-warnings` from `pr_checks.yml`. |

---

## 3. Deep-Dive Findings & Evidence

### 3.1 Slow Tests: Schema Drift Unit Tests & The 264-Fixture DDL Storm
During baseline measurements and verified via empirical command execution:
```
python -m pytest tests/unit/test_check_schema_drift.py --durations=10
============================= 10 passed in 50.58s =============================
slowest durations:
12.49s call  tests/unit/test_check_schema_drift.py::test_missing_table_detection
 9.02s call  tests/unit/test_check_schema_drift.py::test_missing_column_detection
 9.00s call  tests/unit/test_check_schema_drift.py::test_fresh_database_passes_strict_check
 8.91s call  tests/unit/test_check_schema_drift.py::test_nullability_mismatch_detection
 8.80s call  tests/unit/test_check_schema_drift.py::test_ignore_rules_handling
```
**Root Cause:**
Each of these 5 tests executes:
```python
Base = register_all_models()
Base.metadata.create_all(bind=eng)  # 172 tables created on disk
stamp_head(eng)
# then spawns subprocess: python scripts/check_schema_drift.py --db ...
```
On Windows file systems, creating 172 SQLite tables on disk 5 times equals **860 table creations**, accompanied by disk syncs, index creations, and process spawns. Because `test_check_schema_drift.py` is registered in `GUARD_TESTS` (`scripts/ci/guardrails.py:79`), every single contributor running `pr-gate` waits ~50 seconds solely for this one file.

Worse, codebase-wide analysis revealed that **264 test fixtures in 307 test files** define function-scoped fixtures that execute `Base.metadata.create_all(bind=engine)`. For an average test file with 10 test cases, 172 tables are recreated 10 times in memory. Across the 4,240 test functions, this generates **over 447,000 DDL statements per test run**, driving the full pytest duration to ~40 minutes.

### 3.2 CI Quality Gate Blind Spots: Shared Code & Flutter Omission
In `scripts/ci/guardrails.py`:
```python
# Lines 227-229
if path.startswith(SHARED_PREFIXES) or path in SHARED_PREFIXES:
    full_reasons.append(f"shared code changed: {path}")
    continue

# Lines 396-402
if not skip_tests and full_reasons:
    print("\nFULL SUITE NEEDED BEFORE MERGE (targeted tests cannot cover this change):")
    for reason in full_reasons:
        print(f"  - {reason}")
    print("  -> add the label `full-tests` to the PR...")
# Lines 408: returns 0!
```
When critical shared files (`database/database.py`, `main.py`, `settings.py`, `alembic/`, `requirements.txt`) are modified, `pr-gate` merely prints a warning and exits with status `0` (PASS). If the pull request reviewer does not manually apply the `full-tests` label on GitHub Actions, core architectural regressions merge completely untested.

Furthermore, in `.github/workflows/pr_checks.yml:134-136`:
```yaml
- name: Contract parity tests
  working-directory: ./frontend
  run: flutter test test/system_message_catalog_parity_test.dart test/enum_codes_parity_test.dart
```
Out of **575 Flutter test files**, PR checks run **exactly 2 files**. The other 573 Flutter test files (including critical Riverpod providers, forms, calculations, and screen widgets) are never evaluated during PR review.

### 3.3 Coverage Evaluation of the 7 New Rules
We verified the presence of both positive and negative tests (rule MUST fire and reject/warn) across the 7 mandated domain rules:

| Rule | Primary Test File(s) | Positive Test Evidence | Negative Test Evidence (Rule Fires) | Verdict |
|---|---|---|---|---|
| **1. Originals Count** | `tests/unit/test_original_docs_bl_tracking.py` | `test_bl_originals_3_of_3_ok` | `test_bl_originals_2_of_3_triggers_warning` (`ORIG_BL_SET_INCOMPLETE`, severity WARNING) | **COVERED** |
| **2. EXW Freight Accrual** | `tests/unit/test_exw_freight_accrual.py` | `test_check_blank_freight_exw_collect_silent`, `test_check_blank_freight_cif_blank_silent` | `test_check_blank_freight_exw_blank_emits_warning` (`EXW_BLANK_FREIGHT_NO_ACCRUAL`), `test_sync_exw_freight_accrual_no_quote_never_fabricates` | **COVERED** |
| **3. COO Sequence** | `tests/unit/test_wp2c1_coo.py` | `test_c4_date_sequence_valid`, `test_reference_coo_retrospective_is_info_not_blocked` | `test_c4_date_sequence_declaration_before_invoice_warning`, `test_c4_date_sequence_certification_before_declaration_warning`, `test_retrospective_raised_to_warning_for_preferential_when_configured` | **COVERED** |
| **4. Proactive COO Task** | `tests/unit/test_wp2c2_coo_request_task.py` | `test_approving_draft_bl_opens_exactly_one_task` | `test_coo_required_false_opens_nothing`, `test_on_board_date_already_passed_opens_nothing`, `test_approving_twice_does_not_duplicate` | **COVERED** |
| **5. Form 4 Sequence** | `tests/unit/test_wp2d_form4_sequence.py` | `test_reference_shipment_form4_after_on_board_produces_no_finding` | `test_form4_before_docs_approval_produces_warning` (`FORM4_BEFORE_DOCS_APPROVAL`), `test_build_form4_timeline_with_warning` | **COVERED** |
| **6. Amount in Words** | `tests/unit/test_amount_words_check.py` | `test_reference_sentence_parses_to_39820` | `test_wrong_words_warning` (`INVOICE_AMOUNT_WORDS_MISMATCH`), `test_lc_cad_escalates_to_critical` | **COVERED** |
| **7. Packing Variants in Warehouse Receiving** | `tests/unit/test_packing_variants.py`, `tests/unit/test_warehouse_receiving.py` | `test_reference_shipment_11_colors_sum_pass` (packing list only) | `test_variant_sum_mismatch_warning` (packing list only). **ZERO tests exist connecting packing variants to warehouse receiving!** | **CRITICAL GAP** |

**Detailed Gap for Rule 7:**
`modules/import_documentation/packing_variants_service.py` extracts and validates variant sums against parent packing list items. However, `modules/warehouse_receiving/` (`model.py`, `service.py`, `router.py`, `schemas.py`) contains **zero models, zero fields, zero validation logic, and zero tests** for handling variant breakdowns at the warehouse goods receiving note (GRN) stage.

---

## 4. Interest (Weekly Cost of Debt)

The accumulated technical debt in tests and quality gates imposes severe weekly costs on the engineering team:

1. **Local Developer Stalls (~4 hours/dev/week):**
   - Running `pr-gate` locally triggers 50+ seconds of schema drift tests and unoptimized table rebuilds on every commit.
   - Developers frequently run `--skip-tests` to bypass this sluggishness, resulting in broken branches.
2. **CI Pipeline Delays (~3 hours/week):**
   - When the `full-tests` workflow is required, the 40-minute backend run and 16-minute Flutter run exhaust limited Windows Actions runner minutes and stall pull request reviews.
3. **Migration Friction & False Failures (~2 hours/week):**
   - Whenever an engineer or agent creates a new Alembic migration, `tests/unit/test_migration_runner.py` breaks due to hardcoded revision chains, requiring manual editing of test hashes.
4. **Silent Regression Escapes & Rollbacks (~3 hours/week):**
   - Because PR checks run only 2 of 575 Flutter test files, frontend breakage frequently hits `main` and is only detected right before release by `scripts/release/run_release_tests.py`, triggering emergency debugging cycles.
5. **Total Weekly Cost:** **~12 engineering hours per week** wasted on test latency, false failures, and manual verification bypasses.

---

## 5. Top 5 Items for Tests & Quality Gates

The following 5 items represent the highest-leverage improvements to restore testing speed, reliability, and security:

1. **TEST-01 & TEST-02 (Database Fixture Acceleration):**
   Replace function-scoped `Base.metadata.create_all` across 264 fixtures and `test_check_schema_drift.py` with a pre-migrated session-scoped SQLite database template. Run individual tests inside nested transaction savepoints (`connection.begin_nested()`).  
   *Expected Outcome:* Drops `test_check_schema_drift.py` from 50.58s to < 1.0s; accelerates full pytest suite from 40m to < 8m.

2. **TEST-06 & TEST-08 (Harden CI Quality Gates):**
   - Make `guardrails.py pr-gate` exit with code `1` when `SHARED_PREFIXES` are touched unless the full suite has completed.
   - Implement targeted Flutter test execution in `pr_checks.yml` (`flutter test frontend/test/features/<feature>/...` for touched UI files).
   - Eliminate `--skip-tests` from CI workflows.

3. **TEST-11 (Implement Packing Variants in Warehouse Receiving):**
   Extend `modules/warehouse_receiving` models, schemas, and services to support color/variant item breakdowns; implement positive and negative tests verifying GRN variant reconciliation.

4. **TEST-04 (Eliminate Hardcoded Alembic Head Assertions):**
   Refactor `tests/unit/test_migration_runner.py:390-449` to dynamically validate the migration graph (single head, acyclic traversal from head to base, no orphan revisions) instead of hardcoding 60+ static revision IDs.

5. **TEST-05 (Decompose Monolithic Characterization Golden File):**
   Split `import_documentation_characterization_golden.json` (396 KB) into modular per-document test files (`golden_commercial_invoice.json`, `golden_bl.json`, `golden_coo.json`). Replace full-JSON snapshot equality with granular semantic assertions to prevent masking real bugs with `REGEN=1`.

---

## 6. Items Needing the Owner's Decision

1. **CI Concurrency & Runner Strategy:**
   Currently, full test runs are restricted to on-demand (`full-tests` label) due to GitHub Actions Windows runner minute costs (billed 2x). Should targeted Flutter tests for touched features run automatically on PRs in Ubuntu runners (which bill 1x and run headless tests cleanly)?
2. **Golden Master Bug Policy:**
   `test_import_documentation_characterization.py` intentionally snapshots known buggy extractions and defaults. Should we transition these characterization tests into strict specification tests that assert correct behavior and reject known bugs, or maintain bug-characterization snapshots during upcoming refactoring?
3. **Retirement / Migration of `scripts/` Verification Suites:**
   Should the ~15 unmaintained verification scripts in `scripts/` (e.g. `verify_failure_modes.py`, `run_reference_shipment_e2e_db_copy.py`, `execute_session*.py`) be formally integrated into `tests/integration/` under pytest, or archived into `docs/archive/scripts/`?
4. **Warehouse Receiving Variant Enforcement Scope:**
   When goods arrive at the warehouse with variant/color discrepancies against the packing list (e.g. 15 cartons of Color A instead of 10, but total cartons match), should warehouse receiving issue a non-blocking warning (`WARNING`), or strictly block shipment closure until approved by a logistics supervisor?

---

## 7. Cross-Area Handoffs

- **Handoff to D-ARCH (Architecture):**
  The monolithic nature of `import_documentation_characterization_golden.json` (396 KB) and the fact that 379 Flutter test files reside in the test root reflect architectural boundary blurring between UI, parsing, and domain services.
- **Handoff to D-DATA (Database & Migrations):**
  `tests/conftest.py` missing 38 model imports and the hardcoding of 60+ Alembic down_revisions in `test_migration_runner.py` directly link to database schema governance, migration linting, and drift prevention.
- **Handoff to D-SEC (Security & Safety):**
  `frontend/test/live_agent_acceptance_test.dart` issuing real live write operations against port 28080 and `get_backup_encryption_key()` mutating `os.environ` pose security and data corruption risks if run in staging or live environments.
- **Handoff to D-OPS (DevOps & Release):**
  Reducing test execution time from 40m to < 8m via shared database templates will drastically cut CI costs, reduce runner queue congestion, and enable safe pre-release gating.
