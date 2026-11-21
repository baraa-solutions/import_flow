# Technical Debt Review — Area D: Frontend (Flutter & Dart)

**Date:** 2026-11-20  
**Reviewer:** Subagent D-FRONTEND (Flutter & Dart Codebase Reviewer)  
**Target Codebase:** `frontend/lib/` (522,582 LOC across 2,026 files), `frontend/test/` (128,318 LOC across 577 files)  
**Runtime & Framework:** Flutter 3.44.6 Desktop (Windows), Dart 3.12.2, Riverpod 2.6.1, Dio 5.4+, GoRouter 15.1.2  
**Baseline Reference:** `review_debt/00_baseline.md`  

---

## 1. Executive Summary & Inventory

The frontend of ImportFlow ERP is an extensive enterprise desktop application consisting of **73 feature modules**, **90 canonical screens** (screens 0..87 + 88, 89 protected under the Naming Freeze Guard), and **317 dialog/modal implementations**.

While the application features strong domain coverage and desktop styling, the review identified substantial technical debt across state management, data modeling, network boundaries, and localization:
- **Static Analysis Hygiene:** 29 analyzer issues (1 `dead_code` warning, 6 `unused_import` warnings, 3 `unused_element`/`unused_local_variable` warnings, and 19 `prefer_const_*` hints) currently residing in `frontend/test/`.
- **God Objects & Monolithic Files:** `master_data_export_service.dart` spans **4,994 LOC** handling exports for 20+ entities in one file; `ai_assistant_panel.dart` spans **1,827 LOC**; and localization files span over **44,000 LOC**.
- **Network Leakage in UI:** **100+ direct Dio HTTP calls** (`dio.get`, `dio.post`, `dio.put`, `dio.patch`) occur directly inside UI widgets, dialogs, and screens, bypassing repository and service layers.
- **State Management Debt:** **86 legacy `StateNotifier`** classes versus only 2 modern Riverpod 2.x `Notifier` classes; **304 non-autoDispose providers** acting as permanent singletons in a multi-tab desktop app; **264 imperative `ref.read` calls in `initState`**; and **203 `ref.read` calls inside `build()`** methods.
- **Model Serialization & Null Safety:** **114 handwritten `fromJson`/`toJson` models** (0 Freezed, 0 JsonSerializable); **5,612 force-unwrap `!` operators** and **4,214 fragile `as Type` casts** exposing the app to runtime `TypeError` crashes.
- **Giant UI Functions:** **602 `build()` methods exceed 120 lines**, with peak methods spanning **527 LOC** (`clone_entity_review_dialog.dart`) and **512 LOC** (`consultation_calc_coordinator.dart`), the latter running full customs landed-cost recalculations synchronously on the UI thread during every rebuild.
- **Screen Registry Coupling:** `home_screen_registry.dart` eagerly imports 69 screens and instantiates all 90 screens at launch, causing high git churn (**93 commits on `home_screen.dart`**, risk score 28,458).
- **RTL & Localization Gaps:** **9,665 hardcoded Arabic strings** in UI code outside `AppLocalizations`; **34 hardcoded directional arrow/chevron icons** that point in reverse in Arabic RTL mode; and a secondary ad-hoc translation system (`export_translations.dart`).
- **Test Coverage Gaps:** **6 feature modules have ZERO tests** (`broker_custody`, `logistics_exceptions`, `regulatory_matrix`, `streamlit_board`, `system_observability`, `trade_finance`), and **99 test files contain <= 1 test case**.

---

## 2. Technical Debt Findings Table

| ID | Area | Title | Evidence (file:symbol:line) | Type | Severity | Impact | Effort | Risk of fixing | Naming-freeze impact | Suggested fix |
|---|---|---|---|---|---|---|---|---|---|---|
| **FE-01** | Static Analysis | Dead code and unreferenced elements in test suite | `frontend/test/row_actions_bar_test.dart:main:289:30`<br>`frontend/test/features/external_service_providers/partners_data_table_test.dart:39:19`<br>`frontend/test/features/financial_approval/phase02_session1_features_test.dart:_settle:59:14`<br>`frontend/test/features/inland_transport/inland_status_edit_test.dart:_container:54:19` | Bug / Hygiene | Medium | 29 analyzer issues fail strict CI gates; `const confirmed = false` prevents cancel branch execution in row actions test | XS | Low | None | Remove `const` on test flag in `row_actions_bar_test.dart`; clean unused imports and unreferenced declarations across the 8 test files. |
| **FE-02** | Hotspots & Architecture | Monolithic God Object in `MasterDataExportService` | `frontend/lib/core/services/master_data_export_service.dart:MasterDataExportService:1-4994` | Architecture Leak | High | 4,994 LOC God Object handling Excel, CSV, PDF, and WhatsApp text templates for 20+ entities. High blast radius and merge conflict hotspot (score 84,915). | L | Medium | None (Internal service) | Decompose into entity-specific exporter delegates (`ImporterExportDelegate`, `SupplierExportDelegate`, etc.) behind a unified `MasterDataExportFacade`. |
| **FE-03** | Network & API Layer | Direct Dio HTTP mutations and queries inside UI widgets | `frontend/lib/core/widgets/master_data_toolbar.dart:_handleImportExcel:122`<br>`frontend/lib/features/currencies/screens/currencies_screen.dart:_syncOfficialCustomsExchangeRates:174`<br>`frontend/lib/features/comprehensive_report/widgets/shipment_audit_timeline_dialog.dart:_fetchTimeline:74`<br>`frontend/lib/features/customs_clearance/widgets/release_gate_summary_card.dart:releaseGateAssessmentProvider:18`<br>`frontend/lib/core/widgets/smart_upload_button.dart:_uploadFile:331` | Architecture Leak | High | 100+ direct Dio calls bypass service/repository layer; raw exceptions handled via ad-hoc SnackBars; silent exception swallowing (`catch (_) {} return null;`). | M | Medium | None | Relocate network calls into feature repositories and providers (`CurrencyRepository.syncRates()`, `AuditTimelineRepository`, etc.). |
| **FE-04** | UI Performance | Heavy customs calculation and data aggregation inside `build()` | `frontend/lib/features/customs_consultation/widgets/consultation_calc/consultation_calc_coordinator.dart:build:677-740`<br>`frontend/lib/core/widgets/clone_entity_review_dialog.dart:build:187-713`<br>`frontend/lib/features/shipment_inquiry/widgets/shipment_inquiry_filter_panel.dart:build:72-587` | Performance | High | 512-line `build()` runs `calculateCustomsLines`, regex parsing, list filtering, and multi-fold totals on every UI frame/keystroke, causing frame drops. | M | Medium | None | Extract domain calculation into a memoized Riverpod computed provider (`consultationCalcResultProvider`), keeping `build()` strictly declarative. |
| **FE-05** | State Management | Legacy Riverpod 1.x `StateNotifier` and lack of `autoDispose` in multi-tab desktop app | `frontend/lib/`: 86 `StateNotifier` vs 2 `Notifier` classes; 304 global non-autoDispose providers vs 64 autoDispose | Architecture / Memory | High | Multi-tab desktop application maintains 304 global singletons permanently in memory; state clobbers across concurrent tabs opening the same feature for different files. | L | Medium | None | Migrate feature-level providers to `Notifier` / `AutoDisposeAsyncNotifier` with family keys (`family<AsyncValue<X>, int fileId>`). |
| **FE-06** | State Management | Imperative `ref.read` in `initState` and `build()` method bodies | `frontend/lib/features/air_freight/screens/air_freight_screen.dart:initState:31-32`<br>`frontend/lib/features/auth/screens/users_management_screen.dart:initState:35-39`<br>`frontend/lib/features/audit_logs/screens/audit_logs_screen.dart:build:85`<br>`frontend/lib/core/widgets/ai_assistant_panel.dart:_togglePanel:113` | Anti-Pattern | Medium | 264 instances of `ref.read` in `initState` cause redundant network refetches on re-mount; 203 `ref.read` in `build()` bodies cause stale UI states. | M | Low | None | Replace imperative `ref.read(...).fetchX()` with declarative Riverpod `ref.watch(futureProvider)` or `AsyncNotifier.build()`. |
| **FE-07** | Navigation & Registry | Eager monolithic screen instantiation in `kHomeScreenRegistry` | `frontend/lib/features/home/widgets/home_screen_registry.dart:kHomeScreenRegistry:72-270`<br>`frontend/lib/features/home/home_screen.dart:build:214-223` | Coupling / Performance | High | Single registry file with 69 screen imports forces eager compilation of all 90 screens at boot; `home_screen.dart` is git churn hotspot (93 commits). | M | Medium | **Protected**: Screen names 0..89 and registry signature are frozen | Implement an Indexed Lazy Builder Adapter: keep `kHomeScreenRegistry` list signature intact but wrap elements in lazy builders or deferred loader widgets. |
| **FE-08** | Data Models | 114 handwritten `fromJson` models with 5,600+ force unwraps and 4,200+ fragile type casts | `frontend/lib/features/import_documentation/models/import_documentation_model.dart:1-1867`<br>`frontend/lib/core/models/active_shipment_context.dart:fromJson:83-93`<br>`frontend/lib/core/models/stage_note_model.dart:fromJson:23-28` | Reliability / Type Safety | High | Zero Freezed/JsonSerializable models. 5,612 `!` and 4,214 `as Type` casts trigger unhandled runtime `TypeError` when backend returns null or number. | XL | Medium | None (Internal models) | Standardize models using code-generated `freezed` or `json_serializable` with strict nullability fallbacks (`(json['x'] as num?)?.toInt() ?? 0`). |
| **FE-09** | Data Models | Model schema drift between Dart models and backend Pydantic schemas | `frontend/lib/features/import_documentation/models/import_documentation_model.dart:AcidRegistrationModel:93-154` vs `modules/import_documentation/schemas.py:AcidRegistrationResponse:125-150` | Contract Drift | Medium | Frontend omits `created_by`/`updated_by`, treats dates as unparsed `String?` instead of `DateTime`, and relies on dynamic Map decoding. | M | Low | None | Align Dart model fields with Pydantic response schemas; introduce contract validation tests checking JSON field alignment. |
| **FE-10** | Localization | 9,665 hardcoded Arabic strings in UI and competing export translation system | `frontend/lib/main.dart:287`<br>`frontend/lib/core/export/export_translations.dart:9-31`<br>`frontend/lib/features/comprehensive_report/widgets/shipment_audit_timeline_dialog.dart:106`<br>`frontend/lib/core/localization/app_localizations_ar.dart:1-14339` | Maintainability / i18n | Medium | Strings bypass `AppLocalizations`, breaking English locale toggling; bespoke `export_translations.dart` duplicates strings outside the 44k LOC catalog. | L | Low | None | Migrate hardcoded Arabic strings in UI files to `context.l10n`; consolidate `export_translations.dart` into `AppLocalizations`. |
| **FE-11** | RTL / Directionality | Hardcoded directional icons breaking Arabic RTL layout | `frontend/lib/core/widgets/change_diff_dialog.dart:282`<br>`frontend/lib/features/customs_tariff/widgets/hs_code_detailed_explorer.dart:221`<br>`frontend/lib/features/freight_booking/widgets/freight_booking_registry_row.dart:214`<br>`frontend/lib/features/import_documentation/widgets/central_docs_archive/archive_document_card.dart:239`<br>`frontend/lib/features/simulation/widgets/what_if/what_if_simulation_output_view.dart:147` | UI Bug (RTL) | Medium | 34 bare `Icons.arrow_forward`, `Icons.arrow_back`, and `Icons.arrow_left` icons point in reverse direction when app is in Egyptian Arabic RTL mode. | S | Low | None | Replace bare arrow/chevron icons with `DirectionalIcon` widget (already available in `core/widgets/directional_icon.dart`). |
| **FE-12** | UI Duplication | Redundant entity selectors, shipment pickers, and clone dialogs | `frontend/lib/core/widgets/clone_entity_review_dialog.dart:1` vs `frontend/lib/features/shipment_inquiry/widgets/smart_clone_shipment_dialog.dart:1` vs `frontend/lib/features/customs_consultation/widgets/search_and_clone_consultation_dialog.dart:1`<br>`frontend/lib/core/widgets/import_file_picker_dialog.dart:1` vs `frontend/lib/features/financial_settlement/widgets/registry/settlement_file_picker_dialog.dart:1` | Code Smell / DRY | Medium | 5 separate Clone/Search-and-Clone dialogs (380-714 LOC each) and 4 shipment picker dialogs duplicate search, selection, and preview logic. | M | Low | None | Centralize into generic `EntityCloneDialog<T>` and canonical `ImportFilePickerDialog`, deprecating feature-level clones. |
| **FE-13** | Test Coverage | Critical feature test gaps: 6 modules with ZERO tests, 99 single-test files | Features with 0 tests: `broker_custody`, `logistics_exceptions`, `regulatory_matrix`, `streamlit_board`, `system_observability`, `trade_finance`<br>Single-test files: `frontend/test/close_shipment_test.dart:1`<br>`frontend/test/tab_close_freeze_diagnosis_test.dart:1` | Test Quality | High | Key financial and compliance modules lack automated UI regression testing; regressions in table rendering or mutations go undetected. | L | Low | None | Author baseline smoke and pump tests for the 6 untested features and expand shallow single-test files into scenario tests. |
| **FE-14** | Tooling & Linter | Permissive `analysis_options.yaml` missing production desktop rules | `frontend/analysis_options.yaml:10` | Code Quality | Medium | Analysis options only imports basic `flutter_lints`; lacks `riverpod_lint` to prevent `ref.read` in build, and lacks `use_build_context_synchronously`. | S | Low | None | Add `riverpod_lint` package to `dev_dependencies` and enable `avoid_print`, `use_build_context_synchronously`, and Riverpod best-practice rules. |
| **FE-15** | UI Architecture | Monolithic dialogs exceeding 500+ LOC mixing forms, states, and HTTP | `frontend/lib/core/widgets/clone_entity_review_dialog.dart:1` (714 LOC)<br>`frontend/lib/features/purchase_orders/widgets/po_visual_load_planner_dialog.dart:1` (599 LOC)<br>`frontend/lib/features/demurrage_detention/widgets/empty_container_return_dialog.dart:1` (598 LOC)<br>`frontend/lib/features/cbm_calculator/widgets/saved_cbm_registry/cbm_print_report_dialog.dart:1` (582 LOC)<br>`frontend/lib/features/customs_clearance/widgets/customs_declaration_46_dialog.dart:1` (575 LOC) | Maintainability | Medium | 317 dialog files, with top 15 exceeding 500+ LOC each; dialogs manage full-screen complexity within modal popups with dense `setState` trees. | M | Low | None | Decompose monolithic dialogs into structured sub-widgets (`HeaderSection`, `FormBody`, `ActionsBar`) adhering to `ui-screen-standards`. |

---

## 3. Deep-Dive Analysis by Area

### 3.1 Static Analysis & Linters (FE-01, FE-14)
Running `flutter analyze frontend` reveals **29 issues** (0 errors, 10 warnings, 19 info hints). All 29 issues currently reside in `frontend/test/`:
1. **Dead Code Warning:** `frontend/test/row_actions_bar_test.dart:289:30`
   ```dart
   const confirmed = false;
   if (confirmed) {
     actuallyDeleted = true; // <-- Analyzer flags as dead_code
   }
   ```
   Because `confirmed` is a compile-time constant `false`, the enclosed statement is unreachable.
2. **Unused Imports (6 warnings):**
   - `frontend/test/cbm_calculator_weights_and_simulation_test.dart:3, 10, 13` (3 unused imports)
   - `frontend/test/features/import_documentation/customs_declaration_three_column_imp4_test.dart:2:8`
   - `frontend/test/features/logistics_rules/logistics_rules_test.dart:5:8`
   - `frontend/test/vendor_quality_smart_gate_test.dart:11:8`
3. **Unused Elements / Variables (3 warnings):**
   - `frontend/test/features/external_service_providers/partners_data_table_test.dart:39:19`: `editedPartner`
   - `frontend/test/features/financial_approval/phase02_session1_features_test.dart:59:14`: `_settle`
   - `frontend/test/features/inland_transport/inland_status_edit_test.dart:54:19`: `_container`
4. **Const Violations (18 info hints):**
   - Missing `const` declarations and literals in `logistics_rules_test.dart`, `screens_70_88_89_sidebar_navigation_test.dart`, and `naming_freeze_guard_test.dart:29:7`.

### 3.2 Monolithic Hotspots & Giant Files (FE-02, FE-15)
The frontend contains **56 files exceeding 600 LOC**, including 30 files exceeding 800 LOC:
- **`MasterDataExportService` (4,994 LOC):** In `frontend/lib/core/services/master_data_export_service.dart`, this single service contains 78 methods implementing Excel generation (via `excel` package), PDF layout (via `pdf/widgets.dart`), CSV string formatting, and WhatsApp text templates for 20+ distinct business entities (Importers, Suppliers, Partners, Incoterms, Expenses, Master Items, Container Requirements, etc.). Modifying any export layout touches this massive file.
- **`AiAssistantPanel` (1,827 LOC):** In `frontend/lib/core/widgets/ai_assistant_panel.dart`, the AI overlay widget handles message history, animation controllers, audio recording, context serialization, tool rendering, and markdown parsing in one file.
- **`PagedDataTable` (1,563 LOC) & `EnterpriseDataTable` (932 LOC):** Core table components have ballooned with bespoke sorting, filtering, pagination, selection, and Excel export logic.
- **Monolithic Dialogs (317 Dialogs):** Top dialogs exceed 500-700 lines each, containing embedded multi-step forms and network calls (`clone_entity_review_dialog.dart: 714 lines`, `po_visual_load_planner_dialog.dart: 599 lines`, `empty_container_return_dialog.dart: 598 lines`).

### 3.3 Network Layer & Direct Dio Leakage (FE-03)
Over **100 direct calls to Dio** exist in UI files outside dedicated service/repository layers:
- In `frontend/lib/core/widgets/master_data_toolbar.dart:61, 122`, the toolbar widget executes `dio.get(...)` and `dio.post('/${widget.moduleEndpoint}/import-excel')`, parses multipart files, inspects raw JSON maps, and shows SnackBars directly.
- In `frontend/lib/features/currencies/screens/currencies_screen.dart:174`, the screen directly executes `dio.post('/integrations/nafeza/exchange-rates/sync')`.
- In `frontend/lib/features/comprehensive_report/widgets/shipment_audit_timeline_dialog.dart:74, 101`, the dialog widget executes `dio.get(...)` and `dio.put(...)`, managing manual `_isLoading` state via `setState`.
- In `frontend/lib/features/customs_clearance/widgets/release_gate_summary_card.dart:18`, `releaseGateAssessmentProvider` performs raw HTTP queries inside a widget file and silently swallows errors with `catch (_) {} return null;`.
- In `frontend/lib/core/widgets/smart_upload_button.dart:331, 377`, raw HTTP multipart uploads are executed directly from the button widget.

### 3.4 State Management & Riverpod Patterns (FE-04, FE-05, FE-06)
1. **StateNotifier Obsolescence:** 86 classes extend `StateNotifier` while only 2 classes use Riverpod 2.x `Notifier` / `AsyncNotifier`. Riverpod 2.6.1 officially recommends `Notifier` for synchronous state and `AsyncNotifier` for async state.
2. **Global Singleton Overuse in Multi-Tab Desktop:** 304 providers are configured as global singletons without `.autoDispose`. In a multi-tab desktop application where users open multiple tabs for different shipments or purchase orders, global singletons do not isolate state per tab or release memory upon tab closure.
3. **Imperative Data Fetching in `initState` (264 occurrences):**
   ```dart
   // AirFreightScreen (frontend/lib/features/air_freight/screens/air_freight_screen.dart:31-32)
   if (!ref.read(importFilesProvider).isLoading) {
     ref.read(importFilesProvider.notifier).fetchImportFiles();
   }
   ```
   Screens manually trigger imperative data fetching on mount instead of using declarative `ref.watch(futureProvider)` or `AsyncNotifier`, causing duplicate fetches and race conditions.
4. **`ref.read` in `build()` Methods (203 occurrences):**
   In `frontend/lib/features/audit_logs/screens/audit_logs_screen.dart:85`, `final notifier = ref.read(auditLogsPagedProvider.notifier);` is evaluated directly in the `build()` body. Calling `ref.read` inside `build()` violates Riverpod best practices and can cause missing UI updates.
5. **Heavy Business Logic in `build()`:**
   In `frontend/lib/features/customs_consultation/widgets/consultation_calc/consultation_calc_coordinator.dart:677-740`, the `build()` method watches 5 separate providers, parses text controller inputs, runs the entire customs calculation engine (`calculateCustomsLines`), and computes aggregated totals (`fold`) on the UI thread during every rebuild.

### 3.5 Navigation & HomeScreen Registry Coupling (FE-07)
Under the **Naming Freeze Guard**, screen identifiers (screens 0..87 + 88, 89) and the symbol `kHomeScreenRegistry` are strictly frozen. However:
- `frontend/lib/features/home/widgets/home_screen_registry.dart` imports **69 screen files** and instantiates **90 screen widgets eagerly as constants/constructors** in a single list:
  ```dart
  const List<Widget> kHomeScreenRegistry = [
    OperationalDashboardScreen(),
    ImportFilesScreen(),
    PurchaseOrdersScreen(),
    ...
  ];
  ```
- `HomeScreen` (`frontend/lib/features/home/home_screen.dart:214-223`) renders active workspace tabs using an `IndexedStack` indexing directly into `_screens` (`kHomeScreenRegistry`).
- This eager monolithic registry forces the compiler to link all 90 screens into the initial bundle and causes massive git churn (**93 commits on `home_screen.dart`**, risk score 28,458).
- **Naming-Freeze Compliant Solution:** Introduce an `IndexedScreenFactoryAdapter` that preserves `kHomeScreenRegistry`'s contract but wraps screens in lightweight lazy builders (`WidgetBuilder`) or placeholder shims so screens are only instantiated when their tab index is active.

### 3.6 Data Models & Serialization Fragility (FE-08, FE-09)
1. **Zero Code-Generated Models:** All **114 model files** in `frontend/lib/` rely on manual, handwritten `fromJson` and `toJson` methods (0 Freezed, 0 JsonSerializable).
2. **Fragile Type Casts & Force Unwraps:**
   - **4,214 `as Type` casts** (e.g. `json['field'] as String`, `json['field'] as int`). If the backend returns `null` or a number for a string, Flutter crashes with `TypeError: null is not a subtype of type String in type cast`.
   - **5,612 `!` force unwrap operators** create potential null-pointer crashes across UI and model files.
3. **Schema Drift vs Python Pydantic:**
   In `AcidRegistrationModel` (`frontend/lib/features/import_documentation/models/import_documentation_model.dart:93`), backend audit fields (`created_by`, `updated_by`) from `AcidRegistrationResponse` (`modules/import_documentation/schemas.py:148`) are omitted, and dates are stored as raw `String?` rather than typed `DateTime?`.

### 3.7 Localization & RTL Regressions (FE-10, FE-11)
1. **Hardcoded Strings Outside Localization Catalogs:** Despite `AppLocalizations` spanning **44,000 LOC**, **9,665 hardcoded Arabic text strings** were detected in UI code (e.g. `frontend/lib/main.dart:287`: `customMessage: 'توجد علامات تبويب بها تعديلات غير محفوظة...'`).
2. **Competing Translation Systems:** `frontend/lib/core/export/export_translations.dart` implements an ad-hoc secondary dictionary for export headers instead of using `AppLocalizations`.
3. **RTL Directional Icon Bugs:** **34 hardcoded directional arrow/chevron icons** (`Icons.arrow_forward`, `Icons.arrow_back`, `Icons.arrow_left`) are used without `DirectionalIcon`, causing arrows to point in the wrong direction in Egyptian Arabic RTL mode.

### 3.8 Test Coverage & Quality Gaps (FE-13)
While the frontend contains 577 test files with 2,840 test cases:
1. **6 Features Have ZERO Tests:**
   - `broker_custody` (0 tests)
   - `logistics_exceptions` (0 tests)
   - `regulatory_matrix` (0 tests)
   - `streamlit_board` (0 tests)
   - `system_observability` (0 tests)
   - `trade_finance` (0 tests)
2. **14 Features Have Only 1 Test File:** Including `air_freight`, `container_loader`, `custody_release`, `customs_regimes`, `deposits_recovery`, `formal_letters`, `inspection_requests`, `legal_claims`, and `logistics_rules`.
3. **99 Test Files Contain <= 1 Test Case:** Many test files only verify that a widget instantiates without testing user interaction, state transitions, validation, or error states.

---

## 4. Weekly Interest (Cost of Inaction)

| Cost Category | Estimated Weekly Loss | Root Cause / Impact |
|---|---|---|
| **Merge Conflicts & Churn** | 4-6 developer hours | High churn on `home_screen.dart` (93 commits), `home_screen_registry.dart`, and `master_data_export_service.dart` (4,995 LOC) during multi-agent or multi-developer feature work. |
| **Runtime Crash Triage** | 3-5 developer hours | Hand-crafted models with 4,200+ `as Type` casts and 5,600+ `!` operators trigger unexpected `TypeError` and null crashes when backend payload shapes shift slightly. |
| **Multi-Tab Memory Leaks & Stale State** | 3-4 developer hours | 304 non-autoDispose global providers retain data indefinitely; opening multiple shipment tabs causes state clobbering and requires manual app restarts. |
| **UI Frame Drops & Jank** | 2-3 developer hours | Heavy landed-cost calculations and list folding executing synchronously in `build()` methods freeze the UI thread on data updates. |
| **Total Estimated Weekly Debt Cost** | **12-18 engineering hours / week** | **~0.3 to 0.45 FTE of recurring overhead** |

---

## 5. Top 5 Priority Items for Frontend

1. **FE-01: Resolve 29 `flutter analyze` Issues in Test Files (Effort: XS | Risk: Low)**  
   *Why First:* Immediate prerequisite for zero-warning CI compliance. Fixes the dead code warning in `test/row_actions_bar_test.dart:289:30`, removes 6 unused imports, and resolves 18 const hints.
2. **FE-04: Relocate Heavy Landed-Cost Calculations Out of `build()` (Effort: M | Risk: Medium)**  
   *Why Second:* In `consultation_calc_coordinator.dart:677`, move `calculateCustomsLines` and aggregate folding into a memoized Riverpod provider (`consultationCalcResultProvider`), eliminating synchronous UI frame drops.
3. **FE-03: Eliminate Direct Dio Calls in UI Widgets and Dialogs (Effort: M | Risk: Medium)**  
   *Why Third:* Refactor `master_data_toolbar.dart`, `currencies_screen.dart`, and `shipment_audit_timeline_dialog.dart` to use feature repositories, stopping ad-hoc HTTP mutations and silent error swallowing.
4. **FE-07: Implement Non-Breaking Lazy Screen Loader for `kHomeScreenRegistry` (Effort: M | Risk: Medium)**  
   *Why Fourth:* Decouple the 69 screen imports and eager 90-screen instantiation from `HomeScreen` while strictly respecting the Naming Freeze Guard on `kHomeScreenRegistry` (screens 0..89).
5. **FE-11: Fix 34 RTL Directional Icon Regressions (Effort: S | Risk: Low)**  
   *Why Fifth:* Wrap bare `Icons.arrow_forward`, `Icons.arrow_back`, and `Icons.arrow_left` in `DirectionalIcon` across the 20 affected files, ensuring arrows point correctly in Arabic RTL mode.

---

## 6. Items Needing Owner's Decision

1. **Model Code Generation Adoption (`freezed` vs `json_serializable`):**  
   *Question:* Should the project adopt `freezed` / `json_serializable` with `build_runner` for the 114 model classes, or maintain handwritten models with defensive parsing helpers (`(json['x'] as num?)?.toInt() ?? 0`)?  
   *Recommendation:* Adopt `json_serializable` for DTOs to eliminate 4,200+ fragile `as Type` casts and automate snake_case to camelCase conversion without introducing heavy code-gen build times.
2. **Provider Scoping Policy for Multi-Tab Desktop:**  
   *Question:* Should feature providers remain global singletons, or should the architecture standardize on `.autoDispose` with family keys (`family<AsyncValue<T>, int entityId>`) to isolate state across desktop workspace tabs?  
   *Recommendation:* Enforce `.autoDispose.family` on all shipment/PO/file detail providers to prevent tab state clobbering and eliminate memory accumulation.
3. **Consolidation of Competing Translation Dictionaries:**  
   *Question:* Should `export_translations.dart` and the 9,665 hardcoded Arabic strings be strictly migrated into `AppLocalizations` via an automated extraction script?  
   *Recommendation:* Yes; run an automated AST extraction to migrate UI strings into `app_localizations_ar.arb` / `app_localizations_en.arb` to ensure true bilingual capability.

---

## 7. Cross-Area Handoffs

- **Handoff to Backend / API Team (D-BACKEND):**
  - **Schema Alignment:** Provide OpenAPI / JSON Schema exports from FastAPI Pydantic models to automatically validate Dart models and eliminate schema drift.
  - **Customs Calculation Endpoint:** Ensure the landed-cost calculation engine (`modules/customs_clearance/service.py`) provides an optimized preview endpoint so Flutter widgets don't replicate heavy arithmetic in client-side Dart code.
  - **Consistent Error Responses:** Enforce standard `{ "code": "...", "message_ar": "...", "message_en": "...", "details": [...] }` error structures across all 86 modules so Flutter UI never needs to parse ad-hoc string exceptions.
- **Handoff to Architecture Lead (D-ARCH):**
  - **Naming-Freeze Registry Adapter:** Submit the proposed `IndexedScreenFactoryAdapter` design for approval to ensure zero breakage to `tests/unit/test_naming_freeze_guard.py` and `frontend/test/naming_freeze_guard_test.dart`.
  - **Analyzer Rule Upgrades:** Propose adding `riverpod_lint` and `use_build_context_synchronously` to `frontend/analysis_options.yaml` once the initial 29 analyzer issues are resolved.
