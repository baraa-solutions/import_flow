# Baseline Verification Report — Phase 0

- **Date / Time:** 2026-11-22T01:55:00+02:00
- **Base Branch:** `fix/wave1-followups`
- **Initial Commit:** `47ecd61d5d8c2eebcb150ae8bcbc8b783e641a05`
- **Current HEAD Commit:** `7d2c09d96c894205e469d4ae71631aadcf11ff2a`
- **Active Database:** `F:\Sorour_Logistics\sorour_logistics.db`
- **Active DB SHA-256 (Start):** `4FD54EBDEA30D962F51F1E690BD51D34D4817EC7A55738F087D726EE077682CB`
- **Backup Bundle Path:** `C:\Users\Hp\git_backup_20261122\sorour_logistics_all_branches_20261122.bundle`
- **Backup Stash List:** `C:\Users\Hp\git_backup_20261122\stash_list.txt`
- **Backup Branch:** `backup/pre-release-2026-11-22`

---

## 1. Rescue and Cherry-Pick Summary

1. **Untracked EUR.1 Test Isolation:**
   - Moved `tests/unit/test_eur1_boxes_validation.py` to `feat/eur1-boxes-validation` branch.
   - Commit: `d43ee416` (`test(coo): add EUR.1 boxes validation test suite for future implementation`).
   - Working directory on `fix/wave1-followups` confirmed clean.

2. **Cherry-Pick 1 (reflog `849c4529`):**
   - Resulting commit: `08a5b9883b814cf4bbe9176b4ea91307ed654829`
   - Excluded hunk: `modules/notifications/expiry_checker.py` (reverted to keep Arabic literals until WP-A5 replaces with message code `COO_REQUEST_OVERDUE`).
   - Touched tests run: 53 passed in 70.34s (`test_db_safety_hardening.py`, `test_duplicate_prevention.py`, `test_partial_shipments.py`, `test_phase03a_characterization.py`).

3. **Cherry-Pick 2 (reflog `02887bcf`):**
   - Resulting commit: `7d2c09d96c894205e469d4ae71631aadcf11ff2a`
   - Content: Shared `seed_standard_incoterms` session autouse fixture in `tests/conftest.py`.
   - Touched tests run: 6 passed in 7.86s (`test_smart_document_upload_api.py`).

---

## 2. Guardrails & Baseline Runs

### A. Naming Freeze Guards
- **Backend Naming Freeze Guard:** `python -m pytest tests/unit/test_naming_freeze_guard.py -v`
  - Result: **8 passed in 1.50s** (0 errors)
- **Flutter Naming Freeze Guard:** `flutter test test/naming_freeze_guard_test.dart`
  - Result: **All tests passed! (6 passed)**

### B. Schema Drift & Alembic
- **Schema Drift Check (`scripts/check_schema_drift.py --strict`):**
  - Result: `OK: no drift (7 intentional diffs ignored)` (rev: `31d07e809725 == head=31d07e809725`)
  - Tables: 172
  - Missing/Extra tables, columns, indexes, FKs: 0
  - Ignored items: 7 items (documented in `schema_drift_ignore.txt`)
- **Alembic Heads:**
  - Result: `31d07e809725 (head)` (single head)

### C. Flutter Quality Baseline
- **Flutter Analyze:** `flutter analyze lib/`
  - Result: `No issues found! (ran in 100.5s)`
- **Flutter Tests:** `flutter test`
  - Result: `06:56 +2804 ~95: All tests passed!` (0 failures, 2,804 passed, 95 skipped)

### D. Full Backend Test Suite
- **Command:** `python -m pytest tests/ --junitxml="C:\Users\Hp\AppData\Local\Temp\baseline_backend_results.xml" --tb=short`
- **Total Tests Collected:** 7,488
- **Results:** 7,477 passed, 2 skipped, 119 warnings, 8 failed, 1 error (2538.64s ~ 42m 18s)

#### Detailed List of Failures / Errors:
1. `tests/unit/test_customs_revised_estimate.py::test_api_approved_booking_freight_endpoint` (FAILED)
   - Reason: Missing USD currency seeding in session fixture. Owned by **WP-A1**.
2. `tests/unit/test_daily_observability_report.py::test_daily_report_api_endpoints` (ERROR)
   - Reason: Currency rate lookup failed for USD (`CURRENCY_NOT_FOUND` / 404). Owned by **WP-A1**.
3. `tests/unit/test_no_arabic_in_stored_writes.py::test_stored_arabic_writes_only_go_down` (FAILED)
   - Reason: Arabic literal baseline check in notifications. Owned by **WP-A5**.
4. `tests/unit/test_phase09_characterization.py::test_simulation_golden_with_defaults` (FAILED)
   - Reason: Ocean freight calculation changed from 20000.0 (invented) to 0.0 (un-invented / missing). Owned by **WP-A3**.
5. `tests/unit/test_phase09_characterization.py::test_actual_landed_cost_golden[Value-Based]` (FAILED)
   - Reason: Same WP-1.7 un-invented freight behavior change. Owned by **WP-A3**.
6. `tests/unit/test_phase09_characterization.py::test_actual_landed_cost_golden[Weight-Based]` (FAILED)
   - Reason: Same WP-1.7 un-invented freight behavior change. Owned by **WP-A3**.
7. `tests/unit/test_phase09_characterization.py::test_actual_landed_cost_golden[Equal]` (FAILED)
   - Reason: Same WP-1.7 un-invented freight behavior change. Owned by **WP-A3**.
8. `tests/unit/test_review_wave_codes.py::test_every_coded_message_raised_by_a_module_is_registered` (FAILED)
   - Reason: 10 unregistered message codes raised in codebase. Owned by **WP-A4**.
9. `tests/unit/test_review_wave_codes.py::test_cross_check_templates_match_the_catalog` (FAILED)
   - Reason: `ACID_TAX_ID_MISMATCH` template discrepancy between `cross_checker.py` and `system_messages.py`. Owned by **WP-A4**.
