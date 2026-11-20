# Technical Debt Review — Domain D: Internationalization, Localization & Message Codes (D-I18N)

**Reviewer:** Subagent D-I18N (Localization and Message Codes Reviewer)  
**Date:** 2026-11-20  
**Target Repository:** ImportFlow ERP (`Sorour_Logistics`)  
**Baseline Reference:** `review_debt/00_baseline.md`  
**Execution Context:** Python 3.12, Flutter 3.44.6 Desktop (Windows), SQLite 3 (`sorour_logistics.db`)  
**Hard Rules Applied:** Read-Only Analysis, Naming Freeze Enforced (`docs/frozen_reference_2_5_1.json`), Precise File/Symbol/Line Evidence.

---

## 1. Executive Summary & Domain Scope

This review evaluates the internationalization (i18n), localization (l10n), and system message catalog architecture of ImportFlow ERP across both the Python FastAPI backend and Flutter Desktop frontend.

The system was audited against eight specific pillars:
1. **Contract Parity:** Synchronization between backend message catalog (`modules/common/system_messages.py`), contract JSON (`docs/system_message_codes.json`), and frontend catalogs (`system_message_catalog_ar.dart` and `en.dart`).
2. **Orphan & Missing Message Codes:** Coded items defined in catalogs but unreferenced in code, or codes emitted by backend without frontend templates.
3. **Hardcoded User-Facing Text in Backend:** API routers and services raising raw English or Arabic strings in `HTTPException(detail=...)` or `ValueError` instead of structured message codes.
4. **Single-Language Storage Compliance:** Audit of `sorour_logistics.db` and data-access layers against the core rule that database rows store canonical English codes, not localized display labels (e.g. `country_id = 64`, never `country = "مصر"`).
5. **Severity Naming Consistency:** Coherence of severity strings across alerts, tickets, smart tasks, validation, and frontend rendering (`INFO`, `WARNING`, `CRITICAL`, `BLOCKING`, `danger`, `high`).
6. **Key Collisions & Shadowing:** Collisions between monolithic localization catalogs and feature-level extensions.
7. **Translation Quality Hotspots:** Untranslated English fallbacks in Arabic files, untranslated enum parameters, and hardcoded UI prompts.
8. **Dual-Field Duplication Patterns:** Analysis of `_ar` and `_en` fields across SQLAlchemy models (nullability, indexing, validation, and length mismatches).

---

## 2. Findings Register (Standard Table)

| ID | Area | Title | Evidence (file:symbol:line) | Type | Severity | Impact | Effort | Risk of fixing | Naming-freeze impact | Suggested fix |
|---|---|---|---|---|---|---|---|---|---|---|
| D-I18N-01 | Monolithic Architecture | Monolithic Tri-File Catalog Bottleneck (>40,270 LOC) | `frontend/lib/core/localization/app_localizations.dart:AppLocalizations:1-11593`, `app_localizations_ar.dart:AppLocalizationsAr:1-14339`, `app_localizations_en.dart:AppLocalizationsEn:1-14339` | Architecture / Maintainability | High | Extreme developer drag; `flutter analyze` takes ~2 minutes per run; merge conflict magnet (85 commits); drives developers to write rogue feature extensions | Large | Medium | None (internal implementation) | Decompose into partitioned domain/feature partial contracts or feature-level mixins while preserving the unified `AppLocalizations` facade for consumer widgets. |
| D-I18N-02 | Key Collision & Shadowing | Feature Extension Member Shadowed by Base Class (`exchangeRateLabel`) | `frontend/lib/features/customs_declaration_46/l10n/valuation_uplift_l10n.dart:ValuationUpliftL10n.exchangeRateLabel:98` collides with `frontend/lib/core/localization/app_localizations.dart:AppLocalizations.exchangeRateLabel:6442` | Bug / Code Quality | High | Dead code: In Dart member resolution, `AppLocalizations.exchangeRateLabel` shadows the extension; screens importing `valuation_uplift_l10n.dart` get generic "Exchange Rate" instead of specialized "Customs FX Rate" ("سعر الصرف الجمركي") | Small | Low | None | Rename extension getter to `valuationCustomsExchangeRateLabel` or integrate specialized term into core catalog. |
| D-I18N-03 | Key Collision & Shadowing | Duplicate Button & Date Getters Shadowed in Container EIR Extension | `frontend/lib/features/demurrage_detention/l10n/container_eir_l10n.dart:ContainerEirLocalizationsExtension.closeBtn:66`, `gateOutDateLabel:50` collides with `frontend/lib/core/localization/app_localizations.dart:4420, 5110` | Bug / Code Quality | Medium | Extension getters are shadowed and dead code; redundant duplicate translations maintained in isolation | Small | Low | None | Remove shadowed getters from `container_eir_l10n.dart` and bind directly to canonical `l10n.closeBtn` and `l10n.gateOutDateLabel`. |
| D-I18N-04 | Key Collision | Ambiguous Extension Collision on `cancelBtn` Between EIR and Air LCL | `frontend/lib/features/demurrage_detention/l10n/container_eir_l10n.dart:ContainerEirLocalizationsExtension.cancelBtn:65` collides with `frontend/lib/features/freight_booking/l10n/air_lcl_l10n.dart:AirLclLocalizationsExtension.cancelBtn:67` | Bug / Maintainability | Medium | If both extensions are in scope of a composite booking/demurrage screen, Dart emits ambiguous extension member compile error; both re-invent base `l10n.cancel` | Small | Low | None | Deprecate `cancelBtn` in both extensions and standardize on base `l10n.cancel` (`app_localizations.dart:63`). |
| D-I18N-05 | Translation Quality | Untranslated English Column Headers in Arabic Localization Catalog | `frontend/lib/core/localization/app_localizations_ar.dart:AppLocalizationsAr:8767-8827` (`dynColEcoBroker`, `dynColEcoShipmentNo`, `dynColScasOrigInvoice`, etc., 22 getters) | Bug / Localization Quality | High | Users in Arabic desktop mode see raw English column titles ("Custom Broker Name", "Original Commercial Invoice", "Insert on Nafeza") in Dynamic Report Builder and exported spreadsheets | Small | Low | None | Replace the 22 English literal strings with proper professional Arabic logistics translations in `app_localizations_ar.dart`. |
| D-I18N-06 | System Messages | Unlocalized Enum Code Leakage (`payment_term`) in System Messages | `frontend/lib/core/localization/system_messages/system_message_renderer.dart:_enumTypes:130-155` omits `'payment_term'` | Bug / User Experience | High | Templates using `{payment_term_enum_payment_term}` (e.g. `NA_PAYMENT_MILESTONE_PENDING`, `PAYMENT_MILESTONE_GATE_HOLD`) render raw unlocalized codes (`ADVANCE_30`, `CAD`, `LC`) in Arabic & English UI | Small | Low | None | Add `'payment_term': DomainEnumType.paymentTerm` to `_enumTypes` in `system_message_renderer.dart:130-155`. |
| D-I18N-07 | Backend Error Leaks | Massive Raw-String `HTTPException` Bypass of Localization (902 Endpoints) | `modules/` and `routers/` (902 occurrences vs 42 structured); `frontend/lib/core/localization/api_error_text.dart:ApiErrorText.of:45-56` | Architecture / I18N | Critical | Backend error messages bypass the `system_messages` catalog entirely; 902 raw error strings leak directly to UI SnackBar/Dialogs; English desktop users see raw Arabic errors, Arabic users see English errors | Large | Medium | None | Create a unified backend exception factory returning `{"code": SYSTEM_MESSAGE_CODE, "params": {...}}` or structured `{code, message, message_en}` for all API error responses. |
| D-I18N-08 | Backend Hardcoding | Hardcoded Arabic Error Strings in Core Entity Validation | `modules/common/validators.py:validate_entity_exists:77, 82` (`detail=f"{label_ar} رقم {entity_id} غير موجود أو غير نشط."`) | Architecture / I18N | High | Core backend validator explicitly formats Arabic text and raises `HTTPException`, forcing Arabic error messages on English clients and preventing client-side localization | Small | Low | None | Return structured error `{"code": "ENTITY_NOT_FOUND", "params": {"entity": entity_name, "id": entity_id}}` or supply bilingual detail. |
| D-I18N-09 | Backend Hardcoding | Hardcoded Arabic Error Strings in Auth & Cargo Clearance Services | `modules/auth/service.py:185, 331, 462, 481, 492`, `modules/customs_clearance/service.py:585, 646, 651, 722, 725`, `modules/cargo_shipping/service.py:145, 308` | Bug / I18N | High | Authentication, customs clearance, and shipping services raise Arabic literal errors (e.g. "المستخدم غير موجود", "رقم التفويض الإلكتروني يجب ألا يكون فارغاً") bypassing localization | Medium | Low | None | Migrate error raises to system message codes (e.g. `AUTH_USER_NOT_FOUND`, `CC_AUTHORIZATION_NO_REQUIRED`). |
| D-I18N-10 | Orphan Catalog Items | 20 Orphan System Message Codes Never Emitted by Backend or Frontend | `modules/common/system_messages.py:CATALOG`, `frontend/lib/core/localization/system_messages/system_message_catalog_ar.dart`, `en.dart` (20 specific codes) | Technical Debt / Dead Code | Low | 20 message codes (~160 LOC across Python, JSON, and Dart catalogs) are maintained and tested for parity but never emitted by any service or UI | Small | Low | Locked code list | Either wire up these codes to their intended services (e.g. `CC_DUTIES_PAID_BANK`, `COO_REQUEST_SENT`) or document them as reserved future codes. |
| D-I18N-11 | Storage Rules | Database Storage of Bilingual Concatenated Strings in Incoterms | `sorour_logistics.db:incoterms.incoterm_name` (11 rows); `modules/incoterms/models.py:Incoterm.incoterm_name:18` | Data Architecture | High | Violates single-language storage rule; stores concatenated bilingual strings like `'تسليم المصنع (Ex Works)'` in DB, forcing UI to parse or display stacked text; lacks separate `name_ar` / `name_en` columns | Medium | Low | Naming freeze: preserve `incoterm_code` | Keep `incoterm_code` as canonical ID; add `name_ar` and `name_en` columns; store canonical English in `incoterm_name` and display via Flutter `l10n`. |
| D-I18N-12 | Storage Rules | Database Storage of Bilingual Concatenated Strings in Trade Agreements | `sorour_logistics.db:preferential_agreements.agreement_name` (4 rows); `modules/customs_tariff/model.py:PreferentialAgreement:140` | Data Architecture | Medium | Stores strings like `'Agadir Agreement (اتفاقية أغادير)'` directly in database rows; hinders English-only or Arabic-only report formatting | Small | Low | None | Migrate database to store canonical English agreement name, and provide localized display label via `l10n` or dual fields `agreement_name_en` / `agreement_name_ar`. |
| D-I18N-13 | Storage Rules | Hardcoded Arabic Category Values in Database Fee Codes | `sorour_logistics.db:fee_codes.collection_group` (4 rows); `modules/customs_tariff/model.py:FeeCode.collection_group:121` | Data Architecture | High | `collection_group` stores literal Arabic text (`'رسوم النافذة الموحدة'`, `'أ.ت.ص'`) with no English code or `_en` column; table also lacks `name_en` | Medium | Low | Naming freeze: preserve `fee_code_id`, `code` | Add `collection_group_code` with canonical English enum (`NAFEZA_UNIFIED`, `GOEIC`) and add `name_en` to `FeeCode` model. |
| D-I18N-14 | Storage Rules | Inverted Canonical Column Naming in Demurrage Terminals Table | `sorour_logistics.db:terminals` (`terminal_name` is Arabic, `terminal_name_en` is English); `modules/demurrage_detention/model.py:Terminal:30-31` | Data Architecture | Medium | Inverts the codebase convention where the unsuffixed base column is canonical English and `_ar` is Arabic; creates confusion in queries and exports | Medium | Medium | Naming freeze: `terminals` table and columns are locked | Keep columns as locked; document in domain rules that `terminal_name` is Arabic and `terminal_name_en` is English for this specific legacy table. |
| D-I18N-15 | Storage Rules / Backend | Ad-Hoc Backend Country Fallback Injecting Literal Arabic Text | `modules/external_service_providers/router.py:export_partners_csv:169, 221` (`p.country or ('مصر' if lang == 'ar' else 'Egypt')`) | Code Quality / Storage Rules | Medium | Backend router bypasses country code lookup and injects hardcoded `'مصر'` string into CSV/Excel export files | Small | Low | None | Use canonical ISO country code `EG` and format via `MasterDataExportImportHelper` with standard country resolver. |
| D-I18N-16 | Dual-Field Discrepancy | MasterItem vs POLineItem Description Field Length Mismatch (500 vs 250) | `modules/master_items/model.py:MasterItem.description_ar:36` (`String(500)`) vs `modules/purchase_orders/model.py:POLineItem.description_ar:106` (`String(250)`) | Data Integrity / Bug | High | Selecting an item from MasterItem catalog with description > 250 chars crashes or truncates when populated into Purchase Order line item; `MasterItem.description_ar` is indexed but `description_en` has no index | Medium | Low | None | Harmonize `POLineItem.description_ar` and `description_en` to `String(500)` via Alembic migration; add database index to `MasterItem.description_en`. |
| D-I18N-17 | Dual-Field Validation | Asymmetrical Mandatory Validation on MasterItem (`description_ar` required) | `modules/master_items/model.py:MasterItem:36-37` (`description_ar` nullable=False, `description_en` nullable=True); `modules/master_items/schemas.py:MasterItemCreate:19-20` | Domain / UX | Medium | International supplier catalogues with English spec sheets cannot be saved without a fabricated Arabic translation; forces users to enter placeholder Arabic text | Small | Low | None | Relax `description_ar` to `nullable=True` at DB level and enforce in Pydantic schema that at least one description (`description_ar` or `description_en`) must be provided. |
| D-I18N-18 | Severity Fragmentation | Fragmented Severity Domains and Case Discrepancies Across Modules | `modules/common/enum_codes.py:ALERT_SEVERITY:295` vs `modules/system_observability/alert_dispatcher.py:486-539` vs `modules/import_documentation/ai_reconciliation_matcher.py:697` vs `frontend/lib/core/theme/app_theme.dart:AppSeverity:675` | Architecture / Consistency | Medium | Inconsistent severity naming: backend uses uppercase (`CRITICAL`, `HIGH`, `WARNING`, `INFO`), some services use lowercase (`critical`, `warning`), others use non-standard (`LOW`, `MEDIUM`, `BLOCKING`, `SUCCESS`), while Flutter theme defines `danger` instead of `error`/`critical` | Medium | Low | None | Define a single canonical severity enum (`INFO`, `WARNING`, `HIGH`, `CRITICAL`) in `enum_codes.py` and provide an explicit mapper to Flutter's `AppSeverity` (`info`, `warning`, `danger`). |
| D-I18N-19 | Enum Parity | Backend Enum `PO_ALLOCATION_STATUS` Completely Missing from Frontend | `modules/common/enum_codes.py:PO_ALLOCATION_STATUS:465` (4 values: `UNALLOCATED`, `PARTIALLY_ALLOCATED`, `FULLY_ALLOCATED`, `OVER_ALLOCATED`) | Parity / UX | Medium | Backend defines PO allocation status enum, but `frontend/lib/core/localization/domain_enum_labels.dart` and `app_localizations_ar/en.dart` have 0 mappings for it; UI cannot localize allocation status badges | Small | Low | None | Add `poAllocationStatus` to `DomainEnumType`, `_domainEnumLabels`, and supplemental labels in `domain_enum_labels.dart`. |
| D-I18N-20 | Hardcoded UI Strings | Hardcoded Arabic Desktop Window Close Confirmation Dialog | `frontend/lib/main.dart:_onWindowClose:287` (`customMessage: 'توجد علامات تبويب بها تعديلات غير محفوظة. هل تريد إغلاق النظام وإهمال التغييرات؟'`) | Bug / Localization Quality | Medium | When closing the desktop app with unsaved tabs in English mode, the prompt is hardcoded in Arabic, violating English UI purity | Small | Low | None | Replace hardcoded string with `context.l10n.unsavedChangesCloseConfirmation` in `main.dart:287`. |
| D-I18N-21 | Hardcoded UI Strings | Hardcoded Arabic Template in Master Data Clipboard/WhatsApp Share | `frontend/lib/core/services/master_data_export_service.dart:MasterDataExportService.generateCompanyShareSummary:510-530, 568` | Bug / Localization Quality | Medium | Sharing company card or supplier profile generates hardcoded Arabic text with `"مصر"` default, even when user is operating in English mode | Small | Low | None | Branch share summary generator on `isArabic` flag using localized labels from `AppLocalizations`. |

---

## 3. Deep-Dive Analysis by Pillar

### 3.1 Backend & Frontend Message Code Parity (D-I18N-06, D-I18N-10)
- **Catalog Consistency:** The system achieves a remarkable baseline: exactly 599 message codes exist in `modules/common/system_messages.py:CATALOG`, `docs/system_message_codes.json`, `system_message_catalog_ar.dart`, and `system_message_catalog_en.dart`.
- **Automated Guard Tests:** Contract integrity is checked by:
  - `tests/unit/test_system_messages_catalog.py` (Python test suite)
  - `frontend/test/system_message_catalog_parity_test.dart` (Flutter test suite)
- **Orphan Codes (D-I18N-10):** 20 codes are defined in all catalogs but never called in any backend service or frontend trigger:
  1. `LC_INITIAL_ACTIVITY`: Initial shipment activity setup.
  2. `LC_FILE_ON_HOLD_WITH_NOTES`: Shipment hold with notes.
  3. `LC_FILE_ON_HOLD_CODED_WITH_NOTES`: Shipment hold coded.
  4. `NA_FILE_CLOSED_EARLY_GENERIC`: File closed early.
  5. `NA_RESUME_OPERATIONS_GENERIC`: Resume operations.
  6. `CC_DUTIES_PAID_BANK`: Customs duties paid at bank.
  7. `CC_RELEASE_ISSUED_TO_DEMURRAGE`: Release permit issued to demurrage.
  8. `EMAIL_TASK_AUTO_GENERATED`: Smart email listener task.
  9. `NOTIF_CUSTOMS_FX_VOLATILITY`: Customs USD exchange rate alert.
  10. `DOC_TOL_CONTAINERS_EXACT`: Exact container count tolerance.
  11. `SETTLEMENT_COST_ALREADY_APPROVED`: Landed cost already approved.
  12. `DOC_DRAFT_ON_BOARD_DATE_MISMATCH`: B/L shipped on-board date mismatch.
  13. `DOC_DRAFT_ON_BOARD_DATE_MISSING`: Shipped on-board date missing.
  14. `DOC_DRAFT_ON_BOARD_DATE_MATCH`: Shipped on-board date match.
  15. `COO_REQUEST_TASK_TITLE`: COO request task title.
  16. `COO_REQUEST_TASK_UNKNOWN_FLAG`: COO requirement unknown flag.
  17. `COO_REQUEST_SENT`: COO request sent.
  18. `COO_REQUEST_AUTO_CLOSED`: COO request auto closed.
  19. `ORIGINALS_ISSUED_FIELD`: Original bills of lading issued field.
  20. `PO_LINE_DESC_AR_OPTIONAL`: Arabic description optional for PO line.
- **Renderer Parameter Gap (D-I18N-06):** In `frontend/lib/core/localization/system_messages/system_message_renderer.dart:130-155`, `_enumTypes` defines 21 mappings from backend parameter suffixes (`*_enum_<type>`) to `DomainEnumType`. The mapping for `'payment_term'` was omitted. As a consequence, messages such as `NA_PAYMENT_MILESTONE_PENDING` render `{payment_term_enum_payment_term}` as raw literal codes (`CAD`, `ADVANCE_PAYMENT`).

### 3.2 Backend Hardcoded User-Facing Text (D-I18N-07, D-I18N-08, D-I18N-09)
- **The 902 Raw Exception Problem:** A comprehensive scan revealed 944 `HTTPException` raises across `modules/` and `routers/`. Only 42 instances pass structured dictionaries matching `ApiErrorText` expectations. 902 instances raise raw strings.
- **Arabic Error Leaks:** 79 `HTTPException` calls raise raw Arabic strings. Examples:
  - `modules/auth/service.py:185`: `raise HTTPException(status_code=404, detail="المستخدم غير موجود.")`
  - `modules/auth/service.py:492`: `raise HTTPException(status_code=400, detail="الدور المحدد غير موجود.")`
  - `modules/cargo_shipping/service.py:145`: `raise HTTPException(status_code=404, detail="ملف الشحنة الاستيرادية المرتكز عليه غير موجود أو محذوف.")`
  - `modules/customs_clearance/service.py:646`: `raise HTTPException(status_code=404, detail="المخلص الجمركي المختار غير مسجل أو غير نشط.")`
  - `modules/customs_clearance/service.py:651`: `raise HTTPException(status_code=400, detail="رقم التفويض الإلكتروني يجب ألا يكون فارغاً.")`
- **Frontend Fallback Vulnerability:** In `frontend/lib/core/localization/api_error_text.dart:45-56`, if `detail` is a raw string rather than a map, it falls back to `ApiError.message(error)`, which displays the raw backend string verbatim. This completely invalidates the English interface for non-Arabic users.
- **Shared Validator Leak (D-I18N-08):** In `modules/common/validators.py:77, 82`, the helper `validate_entity_exists` formats:
  `detail=f"{label_ar} رقم {entity_id} غير موجود أو غير نشط."`
  This helper is used across master data and operational modules, permanently embedding Arabic error strings into API responses.

### 3.3 Single-Language Storage Rules (D-I18N-11, D-I18N-12, D-I18N-13, D-I18N-14, D-I18N-15)
- **Database Status/Enum Compliance:** An exhaustive audit of all 172 tables in `sorour_logistics.db` confirmed that operational statuses, types, and stage codes are strictly stored in English canonical form (0 Arabic occurrences in active status columns).
- **Legacy Table Violations:**
  - `incoterms` table: All 11 records in `incoterm_name` store parenthesized bilingual strings (e.g. `'تسليم المصنع (Ex Works)'`, `'على متن السفينة (Free On Board)'`).
  - `preferential_agreements` table: All records in `agreement_name` store concatenated bilingual strings (e.g. `'Agadir Agreement (اتفاقية أغادير)'`).
  - `fee_codes` table: Column `collection_group` stores literal Arabic strings (`'رسوم النافذة الموحدة'`, `'أ.ت.ص'`) and lacks an English enum or name column.
  - `terminals` table: Reverses canonical naming convention by placing Arabic in `terminal_name` and English in `terminal_name_en`.
- **Ad-Hoc Country Fallback (D-I18N-15):** In `modules/external_service_providers/router.py:169, 221`, the export logic executes:
  `p.country or ('مصر' if lang == 'ar' else 'Egypt')`
  directly violating the domain rule: `country_id = 64, never country = "مصر"`.

### 3.4 Key Collisions & Monolithic Growth (D-I18N-01, D-I18N-02, D-I18N-03, D-I18N-04)
- **The >40,270 Line Bottleneck (D-I18N-01):**
  - `app_localizations_ar.dart`: 14,339 lines (85 commits)
  - `app_localizations_en.dart`: 14,339 lines (85 commits)
  - `app_localizations.dart`: 11,593 lines (79 commits)
  Total volume exceeds 40,270 lines of hand-crafted Dart code containing 9,939 getters and 1,081 parameterized methods.
- **Developer Workaround & Collisions (D-I18N-02, D-I18N-03, D-I18N-04):**
  Because adding keys to the monolithic files slows down static analysis to ~2 minutes, engineers created local extension files:
  - `valuation_uplift_l10n.dart` (29 getters)
  - `container_eir_l10n.dart` (47 getters)
  - `air_lcl_l10n.dart` (46 getters)
  - `po_fulfillment_l10n.dart` (37 getters)
  This resulted in **active member shadowing**:
  - `valuation_uplift_l10n.dart:98`: `exchangeRateLabel` is shadowed by `AppLocalizations:6442`. The extension getter is dead code; the UI always renders the base class string.
  - `container_eir_l10n.dart:66`: `closeBtn` is shadowed by `AppLocalizations:4420`.
  - `container_eir_l10n.dart:50`: `gateOutDateLabel` is shadowed by `AppLocalizations:5110`.
  - `container_eir_l10n.dart:65` and `air_lcl_l10n.dart:67`: Both declare `cancelBtn`, creating ambiguity collisions.

### 3.5 Dual-Field Patterns & Schema Asymmetry (D-I18N-16, D-I18N-17, D-I18N-19)
- **Length Inconsistency (D-I18N-16):**
  - `MasterItem.description_ar`: `String(500)` with database index.
  - `MasterItem.description_en`: `String(500)` without database index.
  - `POLineItem.description_ar`: `String(250)` without database index.
  - `POLineItem.description_en`: `String(250)` without database index.
  If a catalog item with a description between 251 and 500 characters is pulled into a Purchase Order line item, database insertion will fail with a string overflow error.
- **Asymmetrical Mandatory Constraint (D-I18N-17):**
  In `modules/master_items/model.py:36-37`, `description_ar` is `nullable=False`, while `description_en` is `nullable=True`. This prevents direct onboarding of foreign supplier catalogs that only provide English item specifications.
- **Missing Allocation Enum (D-I18N-19):**
  `PO_ALLOCATION_STATUS` is defined in backend `modules/common/enum_codes.py:465` with 4 states (`UNALLOCATED`, `PARTIALLY_ALLOCATED`, `FULLY_ALLOCATED`, `OVER_ALLOCATED`), but has zero representation in Flutter's `domain_enum_labels.dart`.

---

## 4. Financial & Engineering Interest (Weekly Cost)

| Dimension | Estimated Weekly Cost | Root Cause |
|---|---|---|
| **Merge Conflicts & PR Rebasing** | 4.5 engineering hours/week | Simultaneous commits to `app_localizations_ar.dart` and `en.dart` (ranked #4 and #5 most modified files repository-wide) trigger frequent line-based git conflicts. |
| **Analysis & CI Delay** | 3.0 engineering hours/week | Analyzing the 40,270-line localization files adds 2 minutes to every `flutter analyze` invocation and local test run. |
| **Bilingual Leak Triage & Bug Reports** | 2.5 engineering hours/week | QA and users reporting Arabic error popups in English mode or English column headers in Arabic mode caused by the 902 raw `HTTPException` raises and untranslated catalog items. |
| **Shadowed Getter Debugging** | 1.5 engineering hours/week | Developers spending time troubleshooting why their extension overrides (e.g. `exchangeRateLabel`) fail to appear on screen. |
| **Total Estimated Weekly Debt Tax** | **~11.5 engineering hours / week** (~$1,150/week at standard engineering rates). |

---

## 5. Top 5 Items for Localization & Message Codes

1. **D-I18N-07 (Structured Error Standardization):** Migrate the 902 raw `HTTPException` calls to structured system message codes or a standard `{code, message, message_en}` contract so errors can be localized cleanly by `ApiErrorText`.
2. **D-I18N-02, D-I18N-03, D-I18N-04 (Eliminate Extension Collisions & Shadowing):** Remove shadowed getters (`exchangeRateLabel`, `closeBtn`, `gateOutDateLabel`, `cancelBtn`) in feature extensions and bind directly to canonical `AppLocalizations` properties.
3. **D-I18N-05 (Fix Untranslated Dynamic Report Column Headers):** Translate the 22 English headers in `app_localizations_ar.dart:8767-8827` to professional Arabic terms.
4. **D-I18N-06 (Wire Missing `'payment_term'` Enum in SystemMessageRenderer):** Add `'payment_term': DomainEnumType.paymentTerm` to `_enumTypes` in `system_message_renderer.dart:130-155` to eliminate raw code displays in financial milestones.
5. **D-I18N-16 & D-I18N-17 (Harmonize Item Description Lengths & Nullability):** Expand `POLineItem.description_ar` and `description_en` to `String(500)` to match `MasterItem`, add index to `MasterItem.description_en`, and allow English-first item creation.

---

## 6. Items Needing the Owner's Decision

1. **Monolithic Localization Partitioning Strategy (D-I18N-01):**
   - *Option A:* Keep the single monolithic file structure and accept the 2-minute analysis overhead and merge contention.
   - *Option B (Recommended):* Decompose `AppLocalizations` into domain-specific mixins or feature partials (e.g. `MasterDataLocalizations`, `Phase1Localizations`, `Phase2Localizations`, etc.) assembled under the main `AppLocalizations` class, preserving consumer syntax (`context.l10n.someKey`).
2. **Legacy Bilingual Database Migration vs Backward Compatibility (D-I18N-11, D-I18N-12, D-I18N-13):**
   - *Option A:* Keep legacy bilingual strings in `incoterms.incoterm_name` and `preferential_agreements.agreement_name` to prevent breaking existing ad-hoc scripts or reporting queries.
   - *Option B (Recommended):* Migrate database values to clean canonical English names via Alembic migration, and delegate all bilingual rendering to the presentation layer.
3. **MasterItem Description Language Requirements (D-I18N-17):**
   - *Decision:* Should Egyptian customs law strictly mandate an Arabic description at the catalog stage, or should foreign suppliers' items be importable with English description only until customs filing?

---

## 7. Cross-Area Handoffs

| Target Review Domain | Transferred Items & Context |
|---|---|
| **Domain A (Backend Architecture / API):** | 902 raw `HTTPException(detail=...)` instances (D-I18N-07) and hardcoded Arabic validation in `modules/common/validators.py:77` (D-I18N-08) need standard exception handler middleware. |
| **Domain B (Database & Migrations):** | Database schema changes for `POLineItem.description_*` expansion to `String(500)` (D-I18N-16), `MasterItem.description_en` indexing, and migration of legacy bilingual strings in `incoterms` and `fee_codes` (D-I18N-11, D-I18N-13). |
| **Domain C (Frontend Architecture & UI Standards):** | Rogue feature-level extensions (`valuation_uplift_l10n.dart`, `container_eir_l10n.dart`, `air_lcl_l10n.dart`, `po_fulfillment_l10n.dart`) violating standard catalog patterns and shadowing base getters (D-I18N-02, D-I18N-03, D-I18N-04). |
| **Domain E (Testing & CI):** | Ratchet test needed to prevent raw `HTTPException(detail="string")` from being introduced in PRs, and a lint check to prevent extension getters from colliding with `AppLocalizations`. |

---
*Report compiled autonomously by Subagent D-I18N in compliance with AGENTS.md and zero-trust guidelines.*
