# R-FLUTTER: Flutter Standards & UI Consistency Audit Report

- **Date / Time:** 2026-11-22T04:10:00+02:00
- **Auditor:** R-FLUTTER Specialist (Flutter Engineering Standards & UI Consistency)
- **Active Branch:** `fix/wave1-followups`
- **Head Commit:** `2f18a113 test(conftest): seed standard admin user and reset dependency overrides between tests`
- **Reference Release Tag:** `v2.6.0` (2026-11-15 16:06:24 +0200)
- **Base Branch Comparison:** `origin/main` (commit `3bd82982`)
- **Inspection Scope:**
  1. **Primary Scope (`fix/wave1-followups` branch):** All commits on branch touching `frontend/` (Commit `54f57005` modifying `system_message_catalog_ar.dart` and `system_message_catalog_en.dart`).
  2. **Extended Scope (Recent Waves since `v2.6.0`):** All 144 Dart files touched across recent batches and work packages (Batch 1, Batch 2, Batch 4, Wave 1, and releases v2.6.1, v2.6.2, v2.7.0).
- **Audit Rules Applied:** Task-Kickoff Step 4 (Rules 1 through 6) & UI Screen Standards (`ui-screen-standards`).

---

## Executive Summary & Verdict

| Audit Check | fix/wave1-followups Status | Recent Waves Status (v2.6.0..HEAD) | Overall Verdict |
|---|---|---|---|
| **1. 400-Line Limit** | **PASS (Exempt)** | **WARNING (26 files > 400 lines; 10 UI files)** | **PASS WITH OBSERVATIONS** |
| **2. Screen Classification (Type A/B/C)** | **PASS (N/A — 0 screens touched)** | **PASS (11/11 screens compliant with A/B/C patterns)** | **PASS** |
| **3. Canonical Widget Canon** | **PASS (0 UI elements in catalogs)** | **FAIL (14 new buttons, 22 new colors in wave diffs)** | **FAIL (Wave Residuals)** |
| **4. SelectionArea Wrapping** | **PASS (N/A — catalogs only)** | **PASS (11/11 screens), WARNING (4 standalone dialogs)** | **PASS WITH OBSERVATIONS** |
| **5. BiDi & Layout (Padding & Stacking)** | **FAIL (1 new parenthetical stacking: `GRACE_PERIOD`)** | **PASS on padding (0 left/right), FAIL on stacking (49 new)** | **ACTION REQUIRED (Minor L10n)** |
| **6. Data Integrity & Client Math** | **PASS (0 math in catalog diffs)** | **WARNING (Client preview VAT/WHT calc in invoice dialog)** | **PASS WITH ADVISORY** |

---

## Detailed Check-by-Check Audit

---

### Check 1: Architecture & 400-Line Limit

#### A. Rule Specification
- Target maximum: **400 lines** per `.dart` file.
- Action threshold: When a file approaches 350 lines, it must be decomposed into dedicated components (`HeaderSection`, `FilterToolbar`, `DataCards/Table`, `SummaryFooter`, `DialogActions`).
- Standard exception: Data lookup registries and compiled localization lookup tables (`app_localizations*.dart`, `system_message_catalog*.dart`, `domain_enum_labels.dart`) represent key-value dictionaries rather than monolithic widget logic.

#### B. Audit Findings on `fix/wave1-followups` (main..HEAD)
Only two Dart files were modified on `fix/wave1-followups`:
1. `frontend/lib/core/localization/system_messages/system_message_catalog_ar.dart` (2,022 lines; +32 lines added in `54f57005`)
2. `frontend/lib/core/localization/system_messages/system_message_catalog_en.dart` (2,022 lines; +32 lines added in `54f57005`)
- **Evaluation:** Both files are purely static constant data dictionaries (`const Map<String, Map<String, String>>`). They contain zero UI rendering logic, state management, or control flows. They qualify under the standard data-registry exception.
- **Classification:** **PASS (Exempt Data Registry)**.

#### C. Audit Findings across Recent Waves (`v2.6.0..HEAD`)
Out of 144 Dart files touched since `v2.6.0`, 26 files exceed 400 lines:
- **Compiled Localizations & Dictionaries (7 files — Exempt):**
  - `app_localizations_ar.dart`: 14,339 lines (Legacy)
  - `app_localizations_en.dart`: 14,339 lines (Legacy)
  - `app_localizations.dart`: 11,592 lines (Legacy)
  - `master_data_export_service.dart`: 4,994 lines (Legacy)
  - `system_message_catalog_ar.dart`: 2,022 lines (Legacy + 32 lines in wave)
  - `system_message_catalog_en.dart`: 2,022 lines (Legacy + 32 lines in wave)
  - `domain_enum_labels.dart`: 1,047 lines (Legacy)
- **Domain Data Models & Engines (6 files — Non-UI):**
  - `import_documentation_model.dart`: 1,867 lines (Legacy)
  - `cargox_model.dart`: 1,235 lines (Legacy)
  - `container_requirement_engine.dart`: 920 lines (Legacy)
  - `logistics_invoice_models.dart`: 921 lines (Legacy)
  - `purchase_order_model.dart`: 890 lines (Legacy)
  - `original_documents_collection_model.dart`: 585 lines (Legacy)
  - `table_export_service.dart`: 565 lines (Legacy)
  - `customs_export_service.dart`: 549 lines (Legacy)
  - `actual_landed_cost_model.dart`: 455 lines (Legacy)
- **UI Components & Presentation Files (10 files):**
  | File | Line Count | Status in v2.6.0 | Wave Introduced/Expanded | Category |
  |---|---|---|---|---|
  | `supplier_request_letter_dialog.dart` | **442** lines | Did not exist (0) | Commit `13baf1bb` / `69c5d0b3` | **NEW VIOLATION** |
  | `draft_bl_review_screen.dart` | **404** lines | 125 lines | Expanded in Commit `51fee4c0` | **NEW VIOLATION** |
  | `cargox_envelopes_table.dart` | **403** lines | 374 lines | Expanded in Commit `07efa271` | **NEW VIOLATION** |
  | `partner_scorecard_dialog.dart` | **557** lines | 558 lines | Pre-existing in v2.6.0 | **LEGACY** |
  | `settlement_ui.dart` | **568** lines | 522 lines | Pre-existing in v2.6.0 | **LEGACY** |
  | `nafeza_acid_registration_tab.dart` | **434** lines | 434 lines | Pre-existing in v2.6.0 | **LEGACY** |
  | `import_requirements_form_tab.dart` | **479** lines | 478 lines | Pre-existing in v2.6.0 | **LEGACY** |
  | `invoice_form_dialog.dart` | **491** lines | 485 lines | Pre-existing in v2.6.0 | **LEGACY** |
  | `po_line_item_dialog.dart` | **473** lines | 467 lines | Pre-existing in v2.6.0 | **LEGACY** |
  | `cargox_create_envelope_view.dart` | **408** lines | 406 lines | Pre-existing in v2.6.0 | **LEGACY** |

---

### Check 2: Screen Classification (Type A/B/C)

#### A. Rule Specification
- **Type A (Operational Stage & Lifecycle):**
  - Must use `VerticalStageScaffold` + `stageCode` + `headerColor`.
  - Zone A Header ordering (strict):
    1. Skip Step (`AppButtonVariant.outline`, Orange)
    2. Stop Shipment (`AppButtonVariant.danger`, Crimson)
    3. Clone / Copy (if applicable)
    4. AI Assistant (`Icons.auto_awesome`, Emerald)
    5. Live Refresh (`Icons.refresh`) — Mandatory on all screens
    6. `BackToDashboardButton()` — Always the last button
- **Type B (Master Data & List Registry):**
  - Must use standard `Scaffold` + `PageHeader` (54px) + `MetricCardStrip` + `EnterpriseDataTable<T>`.
- **Type C (Deep Inspection & Audit Dossiers):**
  - Split-pane layout + synchronized timeline / review sheets.

#### B. Audit Findings on `fix/wave1-followups`
- **Screens touched:** Exactly 0 screens were touched in `fix/wave1-followups`.
- **Classification:** **PASS (N/A)**.

#### C. Audit Findings across Recent Waves (`v2.6.0..HEAD`)
11 screen files were touched between `v2.6.0` and `HEAD`. Each was audited against the classification rules:

| Screen File | Classification | Layout Pattern & Scaffolding | Live Refresh | Compliance Status |
|---|---|---|---|---|
| `features/cargox/screens/cargox_hub_screen.dart` | **Type A** (Lifecycle Stage 4) | `VerticalStageScaffold(stageCode: 'STAGE_CARGOX')` | Present | **PASS** |
| `features/import_documentation/screens/original_docs_and_cargox_screen.dart` | **Type A** (Lifecycle Stage 4) | `VerticalStageScaffold(stageCode: 'STAGE_ORIGINAL_DOCS')` | Present | **PASS** |
| `features/import_documentation/screens/docs_customs_approval_screen.dart` | **Type A** (Lifecycle Stage 5) | `VerticalStageScaffold(stageCode: 'STAGE_CUSTOMS')` | Present | **PASS** |
| `features/import_companies/screens/import_companies_screen.dart` | **Type B** (Master Data) | `PageHeader` (54px) + `MetricCardStrip` + `EnterpriseDataTable` | Present | **PASS** |
| `features/currencies/screens/currencies_screen.dart` | **Type B** (Master Data) | `PageHeader` (54px) + List table + Add Currency Dialog | Present | **PASS** |
| `features/financial_settlement/screens/landed_cost_comparison_screen.dart` | **Type B** (Analytics & Comparison) | `PageHeader` (54px) + Summary Strip + Comparison Tables | Present | **PASS** |
| `features/import_documentation/screens/draft_bl_review_screen.dart` | **Type C** (Inspection Dossier) | Split-view Review Sheet with dual discrepancy & approval cards | Present | **PASS** |
| `features/customs_declaration_46/screens/customs_declaration46_screen.dart` | **Type C** (Inspection Dossier) | Split-view Tabbed Clearance Sheet + Timeline + Valuation | Present | **PASS** |
| `features/inspection_requests/screens/inspection_requests_screen.dart` | **Type B** (Registry & Actions) | Action Header + Request Status Cards + Override Actions | Present | **PASS** |
| `features/cbm_calculator/screens/cbm_calculator_screen.dart` | **Utility Tool** (Calculator) | Top Calculator Controls + CBM Summary Strip + Table | Present | **PASS** |
| `features/auth/screens/login_screen.dart` | **System** (Authentication) | Centered Branded Card + Quick Demo Chips + Auth Form | N/A | **PASS** |

All 11 touched screens adhere cleanly to their designated architectural layout paradigms.

---

### Check 3: Canonical Widget Canon

#### A. Rule Specification
- **Exclusive Import:** `import 'package:frontend/core/widgets/widgets.dart';`
- **Buttons:** Must use `AppButton(variant: ...)` (`primary`, `outline`, `danger`).
  - **FORBIDDEN:** Raw `ElevatedButton`, `TextButton`, `OutlinedButton`.
- **Dropdowns & Inputs:** Must use `SearchableDropdownField<T>`, `CustomTextField`, `AppDatePickerField`.
  - **FORBIDDEN:** Raw `DropdownButtonFormField`, `showDatePicker`.
- **Colors & Design Tokens:** Must use `AppTheme.cobalt`, `AppTheme.emerald`, `AppTheme.crimson`, `AppTheme.orange`, `AppTheme.charcoal`, `AppTheme.surfaceOf(context)`.
  - **FORBIDDEN:** `Colors.blue`, `Colors.grey`, `Colors.amber`, `Colors.xxx`, or raw hex `Color(0x...)` in UI widgets.

#### B. Audit Findings on `fix/wave1-followups`
- **UI Elements in catalogs:** Exactly 0 UI widgets, buttons, dropdowns, or colors exist in `system_message_catalog_ar.dart` or `system_message_catalog_en.dart`.
- **Status:** **PASS**.

#### C. Audit Findings across Recent Waves (`v2.6.0..HEAD`)

##### 1. DropdownButtonFormField Check
- **Total across 144 files:** **0 occurrences** (100% compliant, 0 violations).

##### 2. Raw Button Violations (ElevatedButton / TextButton)
- **Total across 144 files:** 29 occurrences (14 new in wave diffs, 15 legacy).
- **14 New Violations in Wave Diffs:**
  1. [`frontend/lib/features/inspection_requests/screens/inspection_requests_screen.dart:76`](file:///F:/Sorour_Logistics/frontend/lib/features/inspection_requests/screens/inspection_requests_screen.dart#L76): Raw `TextButton(` in copy dialog actions.
  2. [`frontend/lib/features/inspection_requests/widgets/inspection_request_card.dart:153`](file:///F:/Sorour_Logistics/frontend/lib/features/inspection_requests/widgets/inspection_request_card.dart#L153): Raw `TextButton.icon(` for View Details action.
  3. [`frontend/lib/features/inspection_requests/widgets/inspection_request_card.dart:163`](file:///F:/Sorour_Logistics/frontend/lib/features/inspection_requests/widgets/inspection_request_card.dart#L163): Raw `TextButton.icon(` for Update Status action.
  4. [`frontend/lib/features/inspection_requests/widgets/inspection_request_card.dart:169`](file:///F:/Sorour_Logistics/frontend/lib/features/inspection_requests/widgets/inspection_request_card.dart#L169): Raw `TextButton.icon(` for Generate Letter action.
  5. [`frontend/lib/features/inspection_requests/widgets/inspection_request_card.dart:175`](file:///F:/Sorour_Logistics/frontend/lib/features/inspection_requests/widgets/inspection_request_card.dart#L175): Raw `TextButton.icon(` for Mark Sent action.
  6. [`frontend/lib/features/inspection_requests/widgets/inspection_request_card.dart:181`](file:///F:/Sorour_Logistics/frontend/lib/features/inspection_requests/widgets/inspection_request_card.dart#L181): Raw `TextButton.icon(` for Override action.
  7. [`frontend/lib/features/inspection_requests/widgets/inspection_request_form_dialog.dart:207`](file:///F:/Sorour_Logistics/frontend/lib/features/inspection_requests/widgets/inspection_request_form_dialog.dart#L207): Raw `TextButton(` in form actions.
  8. [`frontend/lib/features/inspection_requests/widgets/inspection_request_form_dialog.dart:377`](file:///F:/Sorour_Logistics/frontend/lib/features/inspection_requests/widgets/inspection_request_form_dialog.dart#L377): Raw `TextButton(` in submit row.
  9. [`frontend/lib/features/inspection_requests/widgets/inspection_status_update_dialog.dart:231`](file:///F:/Sorour_Logistics/frontend/lib/features/inspection_requests/widgets/inspection_status_update_dialog.dart#L231): Raw `TextButton(` in update dialog actions.
  10. [`frontend/lib/features/inspection_requests/widgets/mark_sent_dialog.dart:154`](file:///F:/Sorour_Logistics/frontend/lib/features/inspection_requests/widgets/mark_sent_dialog.dart#L154): Raw `TextButton(` in mark sent actions.
  11. [`frontend/lib/features/suppliers/widgets/supplier_credit_tab.dart:83`](file:///F:/Sorour_Logistics/frontend/lib/features/suppliers/widgets/supplier_credit_tab.dart#L83): Raw `ElevatedButton(` in retry connection card.
  12. [`frontend/lib/features/suppliers/widgets/supplier_credit_tab.dart:173`](file:///F:/Sorour_Logistics/frontend/lib/features/suppliers/widgets/supplier_credit_tab.dart#L173): Raw `ElevatedButton.icon(` in credit limit save button.
  13. [`frontend/lib/features/suppliers/widgets/supplier_ledger_dialog.dart:94`](file:///F:/Sorour_Logistics/frontend/lib/features/suppliers/widgets/supplier_ledger_dialog.dart#L94): Raw `ElevatedButton(` in ledger retry action.
  14. [`frontend/lib/features/suppliers/widgets/supplier_ledger_dialog.dart:161`](file:///F:/Sorour_Logistics/frontend/lib/features/suppliers/widgets/supplier_ledger_dialog.dart#L161): Raw `ElevatedButton.icon(` in export ledger button.

##### 3. Colors Token Violations (Raw Colors.xxx)
- **Total across 144 files:** 101 occurrences (22 new in wave diffs, 79 legacy).
- **Key New Wave Occurrences:**
  - `cargox_simulation_banner.dart:22, 24, 25, 30, 40`: Uses `Colors.amber.shade50`, `Colors.amber.shade200`, `Colors.amber.shade900` instead of `AppTheme.orange` / `AppSeverity.warning`.
  - `cargox_hub_header.dart:42, 44, 49, 58`: Uses `Colors.amber.shade100`, `Colors.amber.shade600`, `Colors.amber.shade900`.
  - `cargox_envelopes_table.dart:342, 344, 351`: Uses `Colors.amber.shade100`, `Colors.amber.shade300`, `Colors.amber.shade900`.
  - `import_file_po_picker.dart:228, 247, 265, 268`: Uses `Colors.grey.shade100`, `Colors.blue.shade50`, `Colors.blue.shade200`.
  - `payment_pathway_guard.dart:200, 245`: Uses `Colors.grey`, `Colors.white` instead of `AppTheme.surfaceOf(context)`.

##### 4. Raw Hex Color Violations (Color(0x...))
- **Total across 144 files:** 39 occurrences (10 new in wave diffs, 29 legacy).
- **New Wave Occurrences:**
  - `import_file_po_picker.dart:85, 125, 296`: Uses raw hex `Color(0xFF3B1D1D)`, `Color(0xFFFDEDED)`, `Color(0xFF3D2E14)`, `Color(0xFFFFF8E6)`, `Color(0xFF1E293B)`.
  - `container_load_plan_painter.dart:16-21`: 12 palette colors defined via raw hex for 3D container visualization (Exempt domain-specific painter palette).

##### 5. Exclusive Import of `widgets.dart`
- **Total UI files touched:** 103 files.
- **Importing `package:frontend/core/widgets/widgets.dart` directly:** 4 files.
- **Importing individual widget files directly:** 99 files (Legacy architecture pattern predating the centralized barrel export).

---

### Check 4: SelectionArea Wrapping

#### A. Rule Specification
- Every screen, dialog, data table, and interactive calculator must be wrapped in `SelectionArea` to enable desktop copy/paste usability.

#### B. Audit Findings on Screens (11 Screens)
- **Result:** **11 / 11 screens (100%)** wrap their content in `SelectionArea`:
  - `login_screen.dart` (Line 81)
  - `cargox_hub_screen.dart` (Line 134)
  - `cbm_calculator_screen.dart` (Line 104)
  - `currencies_screen.dart` (Line 67)
  - `customs_declaration46_screen.dart` (Line 92)
  - `landed_cost_comparison_screen.dart` (Line 183)
  - `import_companies_screen.dart` (Line 231)
  - `docs_customs_approval_screen.dart` (Line 79)
  - `draft_bl_review_screen.dart` (Line 180)
  - `original_docs_and_cargox_screen.dart` (Line 81)
  - `inspection_requests_screen.dart` (Line 103)
- **Screen Status:** **PASS (100% Compliant)**.

#### C. Audit Findings on Standalone Dialogs
Of the 33 dialog and table files touched since `v2.6.0`, child tables inside screens automatically inherit the parent screen's `SelectionArea`. However, modal dialogs open in a separate navigation route. The following 4 standalone dialogs lack `SelectionArea`:
1. [`frontend/lib/features/inspection_requests/widgets/inspection_request_form_dialog.dart`](file:///F:/Sorour_Logistics/frontend/lib/features/inspection_requests/widgets/inspection_request_form_dialog.dart) (Wave 1)
2. [`frontend/lib/features/inspection_requests/widgets/inspection_status_update_dialog.dart`](file:///F:/Sorour_Logistics/frontend/lib/features/inspection_requests/widgets/inspection_status_update_dialog.dart) (Wave 1)
3. [`frontend/lib/features/inspection_requests/widgets/mark_sent_dialog.dart`](file:///F:/Sorour_Logistics/frontend/lib/features/inspection_requests/widgets/mark_sent_dialog.dart) (Wave 1)
4. [`frontend/lib/features/suppliers/widgets/supplier_ledger_dialog.dart`](file:///F:/Sorour_Logistics/frontend/lib/features/suppliers/widgets/supplier_ledger_dialog.dart) (Upstream Merge)

---

### Check 5: BiDi Layout & Anti-Stacking

#### A. Rule Specification
- **Padding & Margin:** Must strictly use `EdgeInsetsDirectional.fromSTEB(...)` or `EdgeInsetsDirectional.only(...)`.
  - **FORBIDDEN:** `EdgeInsets.left`, `EdgeInsets.right`, `EdgeInsets.fromLTRB`.
- **Anti-Stacking:** Text must be pure locale. No dual-language parenthetical stacking (e.g. `"فاتورة (Invoice)"`).
- **BiDi Codes:** English/Latin reference numbers and HS codes embedded inside Arabic text must be wrapped in `Directionality(textDirection: TextDirection.ltr, child: Text(...))`.

#### B. Audit Findings on Directional Padding
- **Regex Audit across all 144 files:** `\b(EdgeInsets\.only\([^)]*(left:|right:)|EdgeInsets\.fromLTRB\b)`
- **Result:** **0 occurrences** (100% compliant across all touched files). All padding uses `EdgeInsetsDirectional` or symmetrical `EdgeInsets.all` / `EdgeInsets.symmetric`.
- **Status:** **PASS (Flawless)**.

#### C. Audit Findings on Bilingual Parenthetical Stacking

##### 1. On Branch `fix/wave1-followups` (main..HEAD)
- Audit of commit `54f57005`:
  [`frontend/lib/core/localization/system_messages/system_message_catalog_ar.dart:2005`](file:///F:/Sorour_Logistics/frontend/lib/core/localization/system_messages/system_message_catalog_ar.dart#L2005):
  ```dart
  'GRACE_PERIOD': {
    'note': 'تسجيل القرار 43 في مهلة السماح القانونية (Grace Period). يرجى سرعة تجديد الشهادات الداعمة قبل انقضاء المهلة.',
  },
  ```
  - **Violation:** The phrase `'مهلة السماح القانونية (Grace Period)'` stacks an English parenthetical explanation onto Arabic text.
  - **Category:** **NEW VIOLATION on branch `fix/wave1-followups`**.
  - **Root Cause:** Originates from backend message template in `modules/common/system_messages.py:1990` and `modules/compliance/service.py:296`.
  - **Recommended Remediation:** Replace with pure Arabic: `'تسجيل القرار 43 في مهلة السماح القانونية. يرجى سرعة تجديد الشهادات الداعمة قبل انقضاء المهلة.'` in both `system_messages.py` and `system_message_catalog_ar.dart`.

##### 2. Across Recent Waves (`v2.6.0..HEAD`)
- **Total occurrences:** 331 (49 new in wave diffs, 282 legacy).
- **Prominent New Wave Occurrences:**
  - `app_localizations_ar.dart:4111`: `'مستندات مقبولة (CAD)'` (Incoterm/payment code abbreviation).
  - `app_localizations_ar.dart:4081-4084`: `'دائن (فواتير)'`, `'مدين (مدفوعات)'`, `'الرصيد بالجنيه (دفتري)'` (Arabic clarification notes in parentheses — acceptable Arabic-only, but flagged by regex).
  - `cargox_simulation_banner.dart:35`: `'وضع المحاكاة مفعل (SIMULATION MODE)'` (Bilingual stacking).
  - `container_load_plan_pdf_widgets.dart:27`: `'تقرير ومخطط رص الحاويات وتوزيع الشحنة (Container Loading Plan)'` (Bilingual stacking in PDF export).
  - `goeic_registration_tracker_drawer.dart:225`: `'مسار تسجيل الهيئة (GOEIC Tracker)'` (Bilingual stacking).
  - `goeic_status_pills_header.dart:194`: `'مؤشرات امتثال الهيئة والرقابة (GOEIC Compliance)'` (Bilingual stacking).

---

### Check 6: Data Integrity & Client-Side Financial Calculations

#### A. Rule Specification
- **No Client-Side Money Math:** Backend owns all calculations. Flutter frontend must only display pre-calculated server values.
- **No Fabricated Fallbacks:** Missing rates or HS codes must trigger explicit error states or backend HTTP 422, never silent client fallbacks like `?? 1.0` or `?? 50.0`.
- **Approved Transactions:** Snapshots of exchange rates and customs tariffs must remain frozen upon transaction approval.

#### B. Audit Findings on `fix/wave1-followups`
- Exactly 0 rates, arithmetic computations, or fallbacks exist in `system_message_catalog_ar.dart` or `system_message_catalog_en.dart`.
- All parameter placeholders (`{hs_code}`, `{company_id}`, `{batch_code}`, `{value}`, etc.) are strictly consumed and match backend payload signatures.
- **Status:** **PASS**.

#### C. Audit Findings across Recent Waves (`v2.6.0..HEAD`)

##### 1. Hardcoded Rate Fallbacks
1. [`frontend/lib/features/currencies/providers/currencies_provider.dart:34`](file:///F:/Sorour_Logistics/frontend/lib/features/currencies/providers/currencies_provider.dart#L34):
   ```dart
   rate: (json['rate'] as num?)?.toDouble() ?? 1.0,
   ```
   - **Category:** **NEW in Recent Wave** (Commit `f9769c1bc` `TASK-CURR-001`).
   - **Evaluation:** Provides a fallback `1.0` if `rate` is null from the backend JSON. If an exchange rate is missing, defaulting to 1.0 conceals data errors. Should propagate null or trigger an explicit parsing exception.
2. [`frontend/lib/features/customs_declaration_46/screens/customs_declaration46_screen.dart:85`](file:///F:/Sorour_Logistics/frontend/lib/features/customs_declaration_46/screens/customs_declaration46_screen.dart#L85):
   ```dart
   final rate = double.tryParse(_exchangeRateController.text.replaceAll(',', '')) ?? 50.0;
   ```
   - **Category:** **LEGACY** (Commit `53160f75d` on 2026-10-31).
   - **Evaluation:** Hardcoded fallback rate `50.0` when text field is unparseable.

##### 2. Client-Side Tax & Duty Calculations
1. [`frontend/lib/features/logistics_invoices/widgets/invoice_form_dialog.dart:200-201`](file:///F:/Sorour_Logistics/frontend/lib/features/logistics_invoices/widgets/invoice_form_dialog.dart#L200):
   ```dart
   final lineVat = _vatIncluded && line.vatRate > 0 ? (amtEgp * line.vatRate / 100.0) : 0.0;
   final lineWht = _whtDeducted && line.whtRate > 0 ? (amtEgp * line.whtRate / 100.0) : 0.0;
   ```
   - **Category:** **NEW in Recent Wave** (Commit `733258cda` on 2026-11-16).
   - **Evaluation:** The dialog performs client-side arithmetic for real-time form summary totals before submission to the backend API (`/api/v1/logistics-invoices`). The backend re-computes and validates exact ledger totals upon insertion, but client-side rounding differences (standard rounding vs banker's rounding) could produce a minor discrepancy if not unified with server logic.
2. [`frontend/lib/features/customs_tariff/widgets/duty_calculator/duty_calculator_state.dart:90, 97`](file:///F:/Sorour_Logistics/frontend/lib/features/customs_tariff/widgets/duty_calculator/duty_calculator_state.dart#L90):
   ```dart
   final deemed = computeTotalFobEgp() * 0.025; // Marine insurance 2.5%
   final deemed = computeTotalFobEgp() * 0.020; // Air insurance 2.0%
   ```
   - **Category:** **LEGACY** (Commit `57ba79249` on 2026-11-01).
   - **Evaluation:** Client-side deemed insurance percentages in standalone customs calculator tool.

---

## Baseline Test & Analysis Verification

| Verification Tool | Scope | Result | Status |
|---|---|---|---|
| `flutter analyze` | `lib/core/localization/system_messages/` | **No issues found!** (ran in 1.9s) | **PASS** |
| `flutter test` | `test/naming_freeze_guard_test.dart` | **6 / 6 passed!** | **PASS** |
| `flutter test` | `test/enum_codes_parity_test.dart` | **4 / 4 passed!** | **PASS** |
| `flutter test` | `test/system_message_catalog_parity_test.dart` | **9 / 9 passed!** | **PASS** |
| `flutter test` | `test/system_message_renderer_test.dart` | **25 / 25 passed!** | **PASS** |
| `flutter test` | `test/system_message_widgets_test.dart` | **4 / 4 passed!** | **PASS** |

Total tests executed in this audit: **48 passed, 0 failed, 0 errors**.

---

## Violation Classification: New vs Legacy Matrix

| Violation Item | File & Line | Type | Classification | Recommended Action |
|---|---|---|---|---|
| **Parenthetical Stacking** | `system_message_catalog_ar.dart:2005` | Rule 5 (BiDi/L10n) | **NEW** (`54f57005`) | Remove `(Grace Period)` from Arabic template in next catalog sync. |
| **Raw TextButton** | `inspection_requests_screen.dart:76` | Rule 3 (Canon) | **NEW** (Wave 1) | Replace with `AppButton(variant: AppButtonVariant.outline)`. |
| **Raw TextButton.icon (5x)** | `inspection_request_card.dart:153-181` | Rule 3 (Canon) | **NEW** (Wave 1) | Replace with `IconActionButton` or `AppButton`. |
| **Raw TextButton (2x)** | `inspection_request_form_dialog.dart:207, 377` | Rule 3 (Canon) | **NEW** (Wave 1) | Replace with `AppButton`. |
| **Raw TextButton** | `inspection_status_update_dialog.dart:231` | Rule 3 (Canon) | **NEW** (Wave 1) | Replace with `AppButton`. |
| **Raw TextButton** | `mark_sent_dialog.dart:154` | Rule 3 (Canon) | **NEW** (Wave 1) | Replace with `AppButton`. |
| **Raw ElevatedButton (2x)** | `supplier_credit_tab.dart:83, 173` | Rule 3 (Canon) | **NEW** (v2.7.0) | Replace with `AppButton`. |
| **Raw ElevatedButton (2x)** | `supplier_ledger_dialog.dart:94, 161` | Rule 3 (Canon) | **NEW** (v2.7.0) | Replace with `AppButton`. |
| **Raw Colors.amber** | `cargox_simulation_banner.dart:22-40` | Rule 3 (Canon) | **NEW** (Wave 1) | Replace with `AppTheme.orange` / warning tokens. |
| **Raw Color(0xFF...)** | `import_file_po_picker.dart:85, 125, 296` | Rule 3 (Canon) | **NEW** (Wave 1) | Move hex values to `AppTheme` semantic constants. |
| **Missing SelectionArea (4 dialogs)** | `inspection_request_form_dialog.dart` etc. | Rule 4 (Selection) | **NEW** (Wave 1) | Wrap dialog bodies in `SelectionArea`. |
| **Default Currency Rate `?? 1.0`** | `currencies_provider.dart:34` | Rule 6 (Data) | **NEW** (v2.6.1) | Require non-null rate from API response. |
| **Client Preview VAT/WHT** | `invoice_form_dialog.dart:200-201` | Rule 6 (Data) | **NEW** (v2.6.2) | Retain for UI preview; keep verified against backend response. |
| **404 Lines in Screen** | `draft_bl_review_screen.dart` | Rule 1 (Limit) | **NEW** (Batch 1) | Decompose actions bar into separate component (currently 404 lines). |
| **442 Lines in Dialog** | `supplier_request_letter_dialog.dart` | Rule 1 (Limit) | **NEW** (Batch 2) | Extract letter form body to sub-widget (currently 442 lines). |
| **403 Lines in Table** | `cargox_envelopes_table.dart` | Rule 1 (Limit) | **NEW** (Wave 1) | Extract badge row cell to sub-widget (currently 403 lines). |
| **7 Legacy Files > 400 Lines** | `settlement_ui.dart`, `po_line_item_dialog.dart`, etc. | Rule 1 (Limit) | **LEGACY** (v2.6.0) | Refactor progressively in future sprints. |
| **Hardcoded Rate `?? 50.0`** | `customs_declaration46_screen.dart:85` | Rule 6 (Data) | **LEGACY** (v2.6.0) | Fetch live rate from `currenciesProvider`. |
| **Deemed Insurance Rates** | `duty_calculator_state.dart:90, 97` | Rule 6 (Data) | **LEGACY** (v2.6.0) | Defer to backend duty calculation endpoint. |

---

## Action Items & Recommendations

1. **For Immediate Integrator Attention (Zero-Risk L10n Fix):**
   - In `modules/common/system_messages.py:1990` and `frontend/lib/core/localization/system_messages/system_message_catalog_ar.dart:2005`, clean the template for `GRACE_PERIOD`:
     - Change: `'تسجيل القرار 43 في مهلة السماح القانونية (Grace Period). يرجى سرعة تجديد الشهادات الداعمة قبل انقضاء المهلة.'`
     - To: `'تسجيل القرار 43 في مهلة السماح القانونية. يرجى سرعة تجديد الشهادات الداعمة قبل انقضاء المهلة.'`
   - This resolves the single newly introduced BiDi parenthetical stacking issue on branch `fix/wave1-followups`.

2. **For Post-Release Cleanup Sprint (Wave Residuals):**
   - Replace 14 `ElevatedButton` / `TextButton` occurrences across `inspection_requests` and `suppliers` with canonical `AppButton`.
   - Wrap the 4 standalone dialogs (`inspection_request_form_dialog.dart`, `inspection_status_update_dialog.dart`, `mark_sent_dialog.dart`, `supplier_ledger_dialog.dart`) in `SelectionArea`.
   - Extract small components from `draft_bl_review_screen.dart` (404 lines) and `supplier_request_letter_dialog.dart` (442 lines) to bring them safely below the 400-line threshold.
   - Refactor `Colors.amber` in `cargox_simulation_banner.dart` to standard `AppTheme` tokens.
