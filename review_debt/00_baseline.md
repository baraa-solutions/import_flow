# Technical Debt Review — Phase 0: Baseline Facts & Metrics

**Date:** 2026-11-20  
**Target:** ImportFlow ERP (Sorour Logistics)  
**Lead Architect / Orchestrator:** Antigravity (ORCHESTRATOR)  
**Execution Environment:** Windows Desktop, Python 3.12.10, Flutter 3.44.6, Dart 3.12.2, SQLite 3  

---

## 1. Repository Layout & High-Level Inventory

| Dimension | Metric | Detail / Notes |
|---|---|---|
| **Repository Root** | `F:\Sorour_Logistics` | Local repository |
| **Active DB** | `sorour_logistics.db` | Size: 4.22 MB (4,423,680 bytes), 172 tables |
| **Backend Architecture** | FastAPI + SQLAlchemy 2 + Alembic | Python 3.12, SQLite `mode=ro` / strict isolation |
| **Frontend Architecture** | Flutter 3.44.6 Desktop (Windows) | Riverpod 2.6.1, Dio, GoRouter 15.1.2 |
| **Backend Module Count** | 86 modules | Under `modules/` |
| **Frontend Feature Count** | 73 feature folders | Under `frontend/lib/features/` |
| **Total Python App Files** | 1,325 files | 363,636 LOC (excluding `.venv`, `dist`, `build`) |
| **Total Dart Lib Files** | 2,026 files | 522,582 LOC |
| **Total Dart Test Files** | 577 files | 128,318 LOC |
| **Total Codebase Volume** | 3,928+ source files | **1,014,536+ lines of code** |
| **Alembic Head** | `31d07e809725` | **Single head verified** |
| **Migration Count** | 70 migration files | In `alembic/versions/*.py` |
| **Backend Test Count** | 7,337 tests | 415 test files collected via pytest |
| **Frontend Test Count** | 575 test files | In `frontend/test/` |

---

## 2. Baseline Quality Checks & Raw Command Outputs

### 2.1 Database Schema Drift (`scripts/check_schema_drift.py --strict`)
- **Status:** **PASS (0 drift, 7 intentional ignores)**
- **Alembic Version:** DB = `31d07e809725` | Head = `31d07e809725`
- **Tables Evaluated:** 172
- **Drift Breakdown:**
  - Missing tables in DB: 0
  - Extra tables in DB: 0
  - Missing columns in DB: 0
  - Extra columns in DB: 0
  - Nullability mismatches: 0
  - Type affinity mismatches: 0
  - Missing indexes: 0
  - Missing foreign keys: 0
- **7 Ignored Discrepancies (via `scripts/schema_drift_ignore.txt`):**
  1. `nullability:customs_tariffs.requires_decree_43` (legacy import compatibility, defaults to False)
  2. `nullability:customs_tariffs.subject_to_goeic_inspection` (legacy import compatibility, defaults to False)
  3. `missing_index:inspection_requests.ix_inspection_requests_assessment_id` (scheduled consolidation)
  4. `missing_index:inspection_requests.ix_inspection_requests_supplier_id` (scheduled consolidation)
  5. `missing_index:inspection_requests.ix_inspection_requests_po_id` (scheduled consolidation)
  6. `missing_index:inspection_requests.ix_inspection_requests_inspection_body_id` (scheduled consolidation)
  7. `missing_fk:inspection_certificate_review_sessions.inspection_request_id->inspection_requests` (enforced at service layer)

### 2.2 Naming Freeze Guard (`tests/unit/test_naming_freeze_guard.py` & `frontend/test/naming_freeze_guard_test.dart`)
- **Python Guard:** **PASS (8 passed in 1.04s)**
- **Flutter Guard:** **PASS (6 passed in 7.0s)**
- **Canonical Reference:** `docs/frozen_reference_2_5_1.json`, locked to 6 phases, screens 0..87 + approved 88, 89.

### 2.3 PR Gate Guardrails (`scripts/ci/guardrails.py pr-gate`)
- **Status:** **PASS**
- **Boot Check:** `import main` OK
- **Alembic Check:** Single head `31d07e809725` OK
- **Touched Modules Tests:** 99 test files executed, **total=2,629 passed=2,629 failed=0 errors=0 skipped=0**
- **Git Context:** 373 files modified vs `origin/main`

### 2.4 Flutter Analysis (`flutter analyze`)
- **Status:** **29 issues found** (0 compile errors, all warnings/infos in `frontend/test/`):
  - 1 `dead_code` warning in `test/row_actions_bar_test.dart:289:30`
  - 6 `unused_import` warnings in test files
  - 3 `unused_element` / `unused_local_variable` warnings in test files
  - 19 `prefer_const_*` info hints

---

## 3. Git Facts & Repository Hygiene

- **Current Branch:** `main`
- **Branch Divergence:** Ahead of `origin/main` by **45 commits** (unpushed local commits).
- **Untracked Directory:** `dev_data/`
- **Local Long-Lived / Topic Branches:** Over 50 active and historical feature/fix branches present locally, plus 8 subagent branches.
- **CI Workflows:** `.github/workflows/`
  - `build_and_release.yml`
  - `full_tests.yml`
  - `pr_checks.yml`
  - `publish_update.yml`
  - `resign_update_manifest.yml`
- **Dependency Manifests:**
  - `requirements.txt` (Backend: FastAPI, SQLAlchemy, Alembic, Pydantic, RapidOCR, PyMuPDF, etc.)
  - `frontend/pubspec.yaml` (Flutter: Riverpod 2.6.1, Dio 5.4+, GoRouter 15.1.2, intl 0.20.2, etc.)

---

## 4. Codebase Hotspots

### 4.1 Git Churn (Top 15 Most Frequently Modified Files over 90 Days)
| Commits | File Path |
|---|---|
| 96 | `main.py` |
| 93 | `frontend/lib/features/home/home_screen.dart` |
| 87 | `frontend/pubspec.yaml` |
| 87 | `installer/importflow_setup.iss` |
| 85 | `frontend/lib/core/localization/app_localizations_ar.dart` |
| 85 | `frontend/lib/core/localization/app_localizations_en.dart` |
| 83 | `version.json` |
| 81 | `frontend/windows/runner/main.cpp` |
| 79 | `frontend/lib/core/localization/app_localizations.dart` |
| 75 | `frontend/lib/main.dart` |
| 66 | `docs/system_message_codes.json` |
| 64 | `docs/plans/backend-review/TASKS.md` |
| 62 | `modules/common/system_messages.py` |
| 51 | `frontend/lib/core/localization/system_messages/system_message_catalog_en.dart` |
| 50 | `frontend/lib/core/localization/system_messages/system_message_catalog_ar.dart` |

### 4.2 Top 15 Hotspots (Size x Churn = Risk Score)
| Score | Lines | Commits | File Path |
|---|---|---|---|
| 1,218,900 | 14,340 | 85 | `frontend/lib/core/localization/app_localizations_ar.dart` |
| 1,218,900 | 14,340 | 85 | `frontend/lib/core/localization/app_localizations_en.dart` |
| 915,847 | 11,593 | 79 | `frontend/lib/core/localization/app_localizations.dart` |
| 120,156 | 1,938 | 62 | `modules/common/system_messages.py` |
| 101,388 | 1,988 | 51 | `frontend/lib/core/localization/system_messages/system_message_catalog_en.dart` |
| 99,400 | 1,988 | 50 | `frontend/lib/core/localization/system_messages/system_message_catalog_ar.dart` |
| 84,915 | 4,995 | 17 | `frontend/lib/core/services/master_data_export_service.dart` |
| 68,928 | 718 | 96 | `main.py` |
| 57,017 | 2,479 | 23 | `tests/unit/test_financial_settlement.py` |
| 42,944 | 1,952 | 22 | `modules/customs_clearance/service.py` |
| 36,792 | 2,044 | 18 | `modules/smart_document_upload/extractors/purchase_order.py` |
| 30,074 | 1,367 | 22 | `modules/freight_booking/service.py` |
| 28,458 | 306 | 93 | `frontend/lib/features/home/home_screen.dart` |
| 28,125 | 375 | 75 | `frontend/lib/main.dart` |
| 27,195 | 1,295 | 21 | `modules/import_documentation/schemas.py` |

### 4.3 Files Over 800 Lines (Total: 109 Files Across Repo)
**Top 15 Longest Files:**
1. `frontend/lib/core/localization/app_localizations_ar.dart` (14,340 lines)
2. `frontend/lib/core/localization/app_localizations_en.dart` (14,340 lines)
3. `frontend/lib/core/localization/app_localizations.dart` (11,593 lines)
4. `frontend/lib/core/services/master_data_export_service.dart` (4,995 lines)
5. `tests/unit/test_financial_settlement.py` (2,479 lines)
6. `modules/financial_settlement/actual_settlement_service.py` (2,089 lines)
7. `modules/smart_document_upload/extractors/purchase_order.py` (2,044 lines)
8. `frontend/lib/core/localization/system_messages/system_message_catalog_ar.dart` (1,988 lines)
9. `frontend/lib/core/localization/system_messages/system_message_catalog_en.dart` (1,988 lines)
10. `modules/import_files/import_file_lifecycle_service.py` (1,957 lines)
11. `modules/customs_clearance/service.py` (1,952 lines)
12. `scripts/generate_system_atlas_excel.py` (1,939 lines)
13. `modules/common/system_messages.py` (1,938 lines)
14. `modules/file_closure/file_closure_workflow_service.py` (1,930 lines)
15. `frontend/lib/features/import_documentation/models/import_documentation_model.dart` (1,868 lines)

### 4.4 Top Monolithic Python Functions (> 80 Lines: 510 Functions Found)
1. `modules/file_closure/file_closure_workflow_service.py:get_comprehensive_shipment_dossier_service` (1,308 lines, line 475)
2. `scripts/generate_system_atlas_excel.py:build_system_atlas_excel` (883 lines, line 1051)
3. `modules/financial_settlement/actual_settlement_service.py:aggregate_shipment_invoices_service` (781 lines, line 222)
4. `modules/smart_document_upload/cross_checker.py:cross_check_invoice_vs_bl` (658 lines, line 34)
5. `scripts/generate_comprehensive_pdf.py:generate_pdf_dossier` (658 lines, line 56)
6. `modules/cargox/excel_invoice_service.py:generate_standard_invoice_excel_bytes` (625 lines, line 314)
7. `seed.py:seed_data` (605 lines, line 27)
8. `scripts/build_excel_report.py:build_excel_report` (602 lines, line 9)
9. `seed_clearance_expenses.py:seed_clearance_data` (582 lines, line 15)
10. `tests/integration/test_user_checklist_e2e.py:test_complete_user_testing_checklist_flow` (566 lines, line 154)

### 4.5 Deepest Nesting (Nesting Depth >= 6: 72 Functions)
1. **Depth 26:** `modules/lifecycle_board/sync_engine.py:_resolve_stage_details:658`
2. **Depth 20:** `modules/smart_document_upload/extractors/customs_broker_quotation.py:_extract_expenses_catalog:1073`
3. **Depth 17:** `modules/experience_guide/repository.py:find_matching_entries:257`
4. **Depth 14:** `modules/customs_tariff/tariff_search_service.py:bulk_import_tariffs_service:254`
5. **Depth 11:** `modules/import_documentation/certificate_review_service.py:extract_document_service:1263`
6. **Depth 10:** `modules/import_documentation/ai_commercial_doc_parser.py:extract_commercial_invoice_data:78`
7. **Depth 10:** `modules/import_documentation/certificate_review_service.py:compare_coo_service:209`
8. **Depth 9:** `modules/cargox/city_port_resolver.py:resolve_city_code:81`
9. **Depth 9:** `modules/import_documentation/certificate_template_service.py:get_package_type_plural:410`
10. **Depth 9:** `modules/import_documentation/draft_bl_service.py:compare_draft_bl_service:313`
