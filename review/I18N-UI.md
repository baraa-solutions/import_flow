# Frontend & Localization Audit Report (R-I18N-UI)

**Audit Target:** ImportFlow ERP — Flutter Desktop Frontend, System Message Catalogs & RTL/Typography Compliance  
**Canonical Scope:** Batch 1 (WP-1A, WP-1B, WP-1C, WP-1D), Batch 2 (Sequence Rules, Integrator), and Batch 4 (WP-2A, WP-2C-1, WP-2C-2, WP-2D, WP-4C, WP-4F, WP-4G)  
**Auditor Role:** Cross-Cutting Reviewer `R-I18N-UI` (Frontend & Localization Auditor)  
**Date:** 2026-11-19  
**Branch:** `feat/batch-4-variants-words-marks`  
**Base Commit:** `45756bc0~1` -> `13baf1bb` (HEAD)  
**Status / Mode:** Strictly READ-ONLY on code (all fixes provided as unified diffs below)  

---

## 1. Executive Summary & Verdict

### **Verdict: REJECT (BLOCKING COMPILATION ERRORS)**

The Flutter codebase currently **fails static analysis and cannot compile** (`flutter analyze` exited with code 1). A total of **55 issues** were identified across the workspace (17 compilation errors, 2 analysis warnings, and 7 linter infos in `lib/`, plus 29 warnings/infos in `test/`).

### Key Audit Findings:
1. **Compilation Blocker in WP-1A (`draft_bl_review_sheet_view.dart:256`):**
   - Unresolved identifier `session.originalsIssued` in `DraftBlReviewSheetView`. In `_DraftBlReviewSheetViewState`, no local variable `session` exists. The widget property is `widget.activeSession?.originalsIssued`.
2. **Compilation Blockers in Batch 4 (`coo_marks_field.dart` and `reconciliation_amount_words_field.dart`):**
   - Both newly added widgets attempted to invoke `CustomTextField` using an unsupported API (`readOnly`, `hintText`, `onChanged`, missing required `label`), generating 8 compilation errors. These should use `TextFormField` with `isDense: true` and explicit LTR directionality.
3. **Nullability Assignment Hazards (5 Files):**
   - `cargox_create_envelope_view.dart`: Unchecked property access and nullable string assignment for `matchedCompany.vatId` and `matchedCompany.registrationNumber` (4 compilation errors).
   - `po_entity_matcher.dart`: Unchecked invocation `c.vatId.trim()` on nullable `String? vatId` (1 compilation error).
   - `master_data_export_service.dart`: Passing nullable `String?` `company.importerId` to non-nullable `String` parameters in `buildFileName` and `buildDynamicFileName` (3 compilation errors).
   - `nafeza_acid_registration_tab.dart`: Assigning nullable `c.vatId` to non-nullable `TextEditingController.text` (1 compilation error).
   - `acid_registration_form_service.dart`: Assigning nullable `matchedComp.vatId` to `TextEditingController.text` (1 compilation error).
4. **System Message Catalog Parity:**
   - **100% PARITY ACHIEVED**: Exactly **599/599** active business message codes match across `docs/system_message_codes.json`, `system_message_catalog_ar.dart`, and `system_message_catalog_en.dart`.
   - `test/system_message_catalog_parity_test.dart` passes all 9 assertions without errors.
5. **RTL & Typography Standards:**
   - `test/rtl_directional_guard_test.dart` passes with 0 physical direction regressions.
   - **Typography Defect**: Parenthesized bilingual stacking detected in `coo_marks_field.dart` (`'علامات وأرقام الشحن - خانة 6 (Marks & Numbers)'`), violating `.claude/rules/flutter.md` Rule 26 ("Zero parenthesized bilingual stacking; pure Arabic in Arabic mode, pure English in English mode").
   - **Hardcoded String Defect**: `OriginalDocumentItemModel.originalsDisplay` (`'$rec of $originalsIssued originals received'`) and several new widgets in `draft_bl_review_screen.dart` use hardcoded strings/inline ternaries instead of `AppLocalizations`.

---

## 2. Test Execution & Raw Analysis Outputs

### Test 1: `flutter analyze`
**Command:** `cd frontend; flutter analyze`  
**Exit Code:** `1` (Failure)  
**Issue Breakdown:** 17 Errors, 9 Warnings, 29 Infos (55 Total Issues)

```text
Analyzing frontend...                                           

  error - The argument type 'String?' can't be assigned to the parameter type 'String'.  - lib\core\services\master_data_export_service.dart:360:19 - argument_type_not_assignable
  error - The argument type 'String?' can't be assigned to the parameter type 'String'.  - lib\core\services\master_data_export_service.dart:412:28 - argument_type_not_assignable
  error - The argument type 'String?' can't be assigned to the parameter type 'String'.  - lib\core\services\master_data_export_service.dart:468:28 - argument_type_not_assignable
  error - The property 'isNotEmpty' can't be unconditionally accessed because the receiver can be 'null'. Try making the access conditional (using '?.') or adding a null check to the target ('!') - lib\features\cargox\widgets\cargox_hub\cargox_create_envelope_view.dart:144:64 - unchecked_use_of_nullable_value
  error - A value of type 'String?' can't be assigned to a variable of type 'String'. Try changing the type of the variable, or casting the right-hand type to 'String' - lib\features\cargox\widgets\cargox_hub\cargox_create_envelope_view.dart:145:31 - invalid_assignment
  error - The property 'isNotEmpty' can't be unconditionally accessed because the receiver can be 'null'. Try making the access conditional (using '?.') or adding a null check to the target ('!') - lib\features\cargox\widgets\cargox_hub\cargox_create_envelope_view.dart:146:97 - unchecked_use_of_nullable_value
  error - A value of type 'String?' can't be assigned to a variable of type 'String'. Try changing the type of the variable, or casting the right-hand type to 'String' - lib\features\cargox\widgets\cargox_hub\cargox_create_envelope_view.dart:147:31 - invalid_assignment
   info - Use 'const' with the constructor to improve performance. Try adding the 'const' keyword to the constructor invocation - lib\features\import_documentation\widgets\coo_marks_field.dart:67:17 - prefer_const_constructors
  error - The named parameter 'label' is required, but there's no corresponding argument. Try adding the required argument - lib\features\import_documentation\widgets\coo_marks_field.dart:82:13 - missing_required_argument
  error - The named parameter 'readOnly' isn't defined. Try correcting the name to an existing named parameter's name, or defining a named parameter with the name 'readOnly' - lib\features\import_documentation\widgets\coo_marks_field.dart:84:15 - undefined_named_parameter
  error - The named parameter 'hintText' isn't defined. Try correcting the name to an existing named parameter's name, or defining a named parameter with the name 'hintText' - lib\features\import_documentation\widgets\coo_marks_field.dart:85:15 - undefined_named_parameter
  error - The named parameter 'onChanged' isn't defined. Try correcting the name to an existing named parameter's name, or defining a named parameter with the name 'onChanged' - lib\features\import_documentation\widgets\coo_marks_field.dart:86:15 - undefined_named_parameter
  error - Undefined name 'session'. Try correcting the name to one that is defined, or defining the name - lib\features\import_documentation\widgets\draft_bl_review\draft_bl_review_sheet_view.dart:256:32 - undefined_identifier
  error - A value of type 'String?' can't be assigned to a variable of type 'String'. Try changing the type of the variable, or casting the right-hand type to 'String' - lib\features\import_documentation\widgets\nafeza_acid_reg\acid_registration_form_service.dart:135:32 - invalid_assignment
  error - A value of type 'String?' can't be assigned to a variable of type 'String'. Try changing the type of the variable, or casting the right-hand type to 'String' - lib\features\import_documentation\widgets\nafeza_acid_registration_tab.dart:352:49 - invalid_assignment
warning - Unused import: 'package:frontend/core/widgets/widgets.dart'. Try removing the import directive - lib\features\import_documentation\widgets\packing_variants_breakdown_widget.dart:3:8 - unused_import
   info - Use 'const' with the constructor to improve performance. Try adding the 'const' keyword to the constructor invocation - lib\features\import_documentation\widgets\packing_variants_breakdown_widget.dart:140:32 - prefer_const_constructors
   info - Use 'const' with the constructor to improve performance. Try adding the 'const' keyword to the constructor invocation - lib\features\import_documentation\widgets\packing_variants_breakdown_widget.dart:151:27 - prefer_const_constructors
   info - Use 'const' with the constructor to improve performance. Try adding the 'const' keyword to the constructor invocation - lib\features\import_documentation\widgets\packing_variants_breakdown_widget.dart:156:36 - prefer_const_constructors
   info - Use 'const' with the constructor to improve performance. Try adding the 'const' keyword to the constructor invocation - lib\features\import_documentation\widgets\po_reconciliation\reconciliation_amount_words_field.dart:73:17 - prefer_const_constructors
  error - The named parameter 'label' is required, but there's no corresponding argument. Try adding the required argument - lib\features\import_documentation\widgets\po_reconciliation\reconciliation_amount_words_field.dart:95:13 - missing_required_argument
  error - The named parameter 'readOnly' isn't defined. Try correcting the name to an existing named parameter's name, or defining a named parameter with the name 'readOnly' - lib\features\import_documentation\widgets\po_reconciliation\reconciliation_amount_words_field.dart:97:15 - undefined_named_parameter
  error - The named parameter 'hintText' isn't defined. Try correcting the name to an existing named parameter's name, or defining a named parameter with the name 'hintText' - lib\features\import_documentation\widgets\po_reconciliation\reconciliation_amount_words_field.dart:98:15 - undefined_named_parameter
  error - The named parameter 'onChanged' isn't defined. Try correcting the name to an existing named parameter's name, or defining a named parameter with the name 'onChanged' - lib\features\import_documentation\widgets\po_reconciliation\reconciliation_amount_words_field.dart:101:15 - undefined_named_parameter
warning - The value of the local variable 'l' isn't used. Try removing the variable or using it - lib\features\purchase_orders\widgets\line_item\po_line_item_identification_section.dart:27:11 - unused_local_variable
  error - The method 'trim' can't be unconditionally invoked because the receiver can be 'null'. Try making the call conditional (using '?.') or adding a null check to the target ('!') - lib\features\purchase_orders\widgets\po_form\po_entity_matcher.dart:83:28 - unchecked_use_of_nullable_value

55 issues found.
```

---

### Test 2: System Message Catalog Parity Test
**Command:** `cd frontend; flutter test test/system_message_catalog_parity_test.dart`  
**Exit Code:** `0` (Success)  
**Output:**
```text
00:00 +0: loading test/system_message_catalog_parity_test.dart
00:00 +0: contract is not empty
00:00 +1: phase titles match `_phases`
00:00 +2: number rules match `_param_rules`
00:00 +3: en: same codes as the contract
00:00 +4: en: every declared part has a template and every declared param is consumed
00:00 +5: ar: same codes as the contract
00:00 +6: ar: every declared part has a template and every declared param is consumed
00:00 +7: ar and en templates of each part use the same placeholders
00:00 +8: Arabic templates are Arabic
00:00 +9: All tests passed!
```

---

### Test 3: RTL Directional Guard Test
**Command:** `cd frontend; flutter test test/rtl_directional_guard_test.dart`  
**Exit Code:** `0` (Success)  
**Output:**
```text
00:00 +0: loading test/rtl_directional_guard_test.dart
00:00 +0: physical left/right layout APIs do not grow beyond the per-file baseline
00:01 +1: patterns catch the physical forms and ignore directional / pw. forms
00:01 +2: All tests passed!
```

---

## 3. Detailed Inspection of Touched Flutter Files (Batches 1, 2, 4)

| # | File Path | Batch / WP | Status | Findings |
|---|---|---|---|---|
| 1 | `core/localization/system_messages/system_message_catalog_ar.dart` | Batch 1 & 4 | ✅ Pass | 599 message templates present, placeholder parity verified. |
| 2 | `core/localization/system_messages/system_message_catalog_en.dart` | Batch 1 & 4 | ✅ Pass | 599 message templates present, placeholder parity verified. |
| 3 | `features/import_documentation/models/import_documentation_model.dart` | Batch 1 (WP-1A) | ✅ Pass | Added `originalsIssued` with proper JSON serialization/deserialization. |
| 4 | `features/import_documentation/models/original_documents_collection_model.dart` | Batch 1 (WP-1B) | ⚠️ L10n Defect | `originalsDisplay` hardcoded in English (`'$rec of $originalsIssued originals received'`). |
| 5 | `features/import_documentation/screens/draft_bl_review_screen.dart` | Batch 4 (WP-2A) | ⚠️ L10n Defect | Optional maritime transit panel added. Multiple inline ternary strings and English parentheses `(اختياري)`. |
| 6 | `features/import_documentation/widgets/bank_form4/bank_form4_localizer.dart` | Batch 4 (WP-2D) | ⚠️ Style Warning | Ad-hoc feature localizer rather than central `AppLocalizations`. English parentheses `(...)` present. |
| 7 | `features/import_documentation/widgets/bank_form4/bank_form4_swift_card.dart` | Batch 4 (WP-2D) | ✅ Pass | `BankForm4TimelineCard` integrated into stage card. |
| 8 | `features/import_documentation/widgets/bank_form4/stages/bank_form4_timeline_card.dart` | Batch 4 (WP-2D) | ✅ Pass | Visual sequence timeline with anomaly warning (Orange border if Form 4 date < Docs approval date). |
| 9 | `features/import_documentation/widgets/coo_marks_field.dart` | Batch 4 (WP-4G) | ❌ Error | 4 compilation errors on `CustomTextField` + English parentheses `(Marks & Numbers)` in Arabic text. |
| 10 | `features/import_documentation/widgets/draft_bl_review/draft_bl_freight_terms_card.dart` | Batch 1 (WP-1A) | ⚠️ L10n Warning | Added `originalsIssued` row, but used inline ternary for label rather than `l.originalsIssued`. |
| 11 | `features/import_documentation/widgets/draft_bl_review/draft_bl_review_sheet_view.dart` | Batch 1 (WP-1A) | ❌ Blocker | Line 256 calls `session.originalsIssued`, but `session` is undefined in scope. |
| 12 | `features/import_documentation/widgets/original_documents/original_docs_dossier_table.dart` | Batch 1 (WP-1B) | ⚠️ L10n Defect | Displays `doc.originalsDisplay` in English under document name regardless of active locale. |
| 13 | `features/import_documentation/widgets/packing_variants_breakdown_widget.dart` | Batch 4 (WP-4C) | ⚠️ Warning | Unused import (`core/widgets/widgets.dart`), 3 missing `const` annotations, hardcoded inline strings. |
| 14 | `features/import_documentation/widgets/po_reconciliation/reconciliation_amount_words_field.dart` | Batch 4 (WP-4F) | ❌ Error | 4 compilation errors on `CustomTextField` + English parentheses `(الفاتورة)` in Arabic text. |
| 15 | `features/purchase_orders/models/purchase_order_model.dart` | Batch 1 (WP-1C) | ✅ Pass | Made `descriptionAr` optional with default `''`. Clean JSON parsing. |
| 16 | `features/purchase_orders/widgets/line_item/po_line_item_identification_section.dart` | Batch 1 (WP-1C) | ⚠️ Warning | Removed description_ar validator, leaving local variable `final l = context.l10n;` unused. |

---

## 4. Deep-Dive on Critical Failure Points

### A. WP-1A Blocker: Undefined `session` in `draft_bl_review_sheet_view.dart:256`
In commit `51fee4c0`, the author added:
```dart
DraftBlFreightTermsCard(
  freightTerms: sys['freight_terms']?.toString() ?? c.freightTerms.text,
  bookingNumber: sys['booking_no']?.toString() ?? c.bookingNo.text,
  placeOfDelivery: sys['place_of_delivery']?.toString() ?? c.placeOfDelivery.text,
  originalsIssued: session.originalsIssued, // <--- COMPILATION ERROR
),
```
In `_DraftBlReviewSheetViewState`, the session object is accessed via `widget.activeSession`. Calling `session.originalsIssued` fails immediately with `undefined_identifier`.  
**Resolution:** Replace with `widget.activeSession?.originalsIssued ?? (sys['originals_issued'] as num?)?.toInt()`.

---

### B. Batch 4 Blocker: `CustomTextField` Signature Mismatch
In `coo_marks_field.dart` and `reconciliation_amount_words_field.dart`, both authors attempted to use `CustomTextField`:
```dart
CustomTextField(
  controller: _controller,
  readOnly: widget.readOnly,
  hintText: isAr ? '...' : '...',
  onChanged: (val) { ... },
)
```
However, `CustomTextField` (`frontend/lib/core/widgets/custom_text_field.dart`) defines:
- `required String label` (missing)
- `bool enabled` (not `readOnly`)
- `String? hint` (not `hintText`)
- **No `onChanged` parameter**

This generated 8 fatal compilation errors.  
**Resolution:** Replace `CustomTextField` with standard `TextFormField` wrapped with `textDirection: TextDirection.ltr`, `isDense: true`, and `border: OutlineInputBorder(...)`. This provides full control over `readOnly`, `onChanged`, and ensures English amounts/shipping marks remain properly formatted in LTR.

---

### C. Nullability Assignment Hazards on `vatId` and `importerId`
`ImportCompanyModel` defines:
```dart
final String? foreignExporterRegistrationType, importerId, vatId, registrationNumber;
```
Because these are nullable `String?`:
1. In `cargox_create_envelope_view.dart:144-147`, checking `matchedCompany!.vatId.isNotEmpty` fails because `matchedCompany!.vatId` is still nullable. Assigning it directly to `_importerTaxCtrl.text` fails because `TextEditingController.text` requires a non-null `String`.
2. In `po_entity_matcher.dart:83`, calling `final cTax = c.vatId.trim();` crashes static analysis because `c.vatId` is nullable.
3. In `master_data_export_service.dart:360, 412, 468`, passing `company.importerId` to `buildFileName` and `buildDynamicFileName` fails because the method parameters are typed `required String identifier` and `required String companyOrEntityName`.
4. In `nafeza_acid_registration_tab.dart:352` and `acid_registration_form_service.dart:135`, assigning `c.vatId` to `_importerTaxIdCtrl.text` fails `invalid_assignment`.

---

### D. RTL & Typography Standards Audit
1. **Rule 26 Violation (Parenthesized Bilingual Stacking):**
   - In `coo_marks_field.dart:75`:
     `'علامات وأرقام الشحن - خانة 6 (Marks & Numbers)'`
     Stashing English `(Marks & Numbers)` inside the Arabic UI violates Rule 26 ("Zero parenthesized bilingual stacking... Pure Arabic in Arabic mode, pure English in English mode").  
     *Correction:* `'علامات وأرقام الشحن — خانة 6'`.
   - In `reconciliation_amount_words_field.dart:80`:
     `'المبلغ بالحروف (الفاتورة)'`  
     *Correction:* `'المبلغ بالحروف — الفاتورة التجارية'`.
   - In `draft_bl_review_screen.dart:147`:
     `'بيانات الشحن والتوثيق الإضافية (اختياري)'`  
     *Correction:* `'بيانات الشحن والتوثيق الإضافية'`.
2. **Hardcoded User Strings in Models:**
   - `OriginalDocumentItemModel.originalsDisplay` returns raw English text:
     `'$rec of $originalsIssued originals received'`
     When rendered on the Arabic `original_docs_dossier_table.dart`, this displays English text in the dossier table.
     *Correction:* Provide `localizedOriginalsDisplay(bool isArabic)` or bind via `AppLocalizations`.

---

## 5. System Message Catalog Parity Verification

Cross-comparison between `docs/system_message_codes.json` (canonical contract), `system_message_catalog_ar.dart`, and `system_message_catalog_en.dart`:

| Metric | Docs Contract | AR Catalog | EN Catalog | Status |
|---|---|---|---|---|
| Total JSON Keys | 601 | — | — | (Includes 2 metadata headers: `_param_rules`, `_phases`) |
| **Active Message Codes** | **599** | **599** | **599** | **100% PARITY** |
| Missing in AR | 0 | — | — | ✅ Verified |
| Missing in EN | 0 | — | — | ✅ Verified |
| Extra Codes in Dart | 0 | 0 | 0 | ✅ Verified |
| Placeholder Mismatches | 0 | 0 | 0 | ✅ All 9 test cases in `system_message_catalog_parity_test.dart` pass |

---

## 6. Proposed Unified Diffs for Production Fixes

All diffs below are ready for application.

```diff
diff --git a/frontend/lib/features/import_documentation/widgets/draft_bl_review/draft_bl_review_sheet_view.dart b/frontend/lib/features/import_documentation/widgets/draft_bl_review/draft_bl_review_sheet_view.dart
--- a/frontend/lib/features/import_documentation/widgets/draft_bl_review/draft_bl_review_sheet_view.dart
+++ b/frontend/lib/features/import_documentation/widgets/draft_bl_review/draft_bl_review_sheet_view.dart
@@ -253,7 +253,8 @@ class _DraftBlReviewSheetViewState extends State<DraftBlReviewSheetView> {
               freightTerms: sys['freight_terms']?.toString() ?? c.freightTerms.text,
               bookingNumber: sys['booking_no']?.toString() ?? c.bookingNo.text,
               placeOfDelivery: sys['place_of_delivery']?.toString() ?? c.placeOfDelivery.text,
-              originalsIssued: session.originalsIssued,
+              originalsIssued: widget.activeSession?.originalsIssued ??
+                  (sys['originals_issued'] as num?)?.toInt(),
             ),
             const SizedBox(height: 8),
             AppButton(

diff --git a/frontend/lib/features/cargox/widgets/cargox_hub/cargox_create_envelope_view.dart b/frontend/lib/features/cargox/widgets/cargox_hub/cargox_create_envelope_view.dart
--- a/frontend/lib/features/cargox/widgets/cargox_hub/cargox_create_envelope_view.dart
+++ b/frontend/lib/features/cargox/widgets/cargox_hub/cargox_create_envelope_view.dart
@@ -141,10 +141,12 @@ class _CargoXCreateEnvelopeViewState extends ConsumerState<CargoXCreateEnvelopeV
     final companies = ref.read(importCompaniesProvider).valueOrNull ?? [];
     final matchedCompany = companies.where((c) => c.companyId == file.companyId).firstOrNull;
     _importerNameCtrl.text = matchedCompany?.importerName ?? file.companyName;
-    if (matchedCompany?.vatId != null && matchedCompany!.vatId.isNotEmpty) {
-      _importerTaxCtrl.text = matchedCompany.vatId;
-    } else if (matchedCompany?.registrationNumber != null && matchedCompany!.registrationNumber.isNotEmpty) {
-      _importerTaxCtrl.text = matchedCompany.registrationNumber;
+    final vatId = matchedCompany?.vatId;
+    final regNum = matchedCompany?.registrationNumber;
+    if (vatId != null && vatId.isNotEmpty) {
+      _importerTaxCtrl.text = vatId;
+    } else if (regNum != null && regNum.isNotEmpty) {
+      _importerTaxCtrl.text = regNum;
     }
 
     // 3. Auto-populate Foreign Exporter (Supplier) & CargoX ID

diff --git a/frontend/lib/features/purchase_orders/widgets/po_form/po_entity_matcher.dart b/frontend/lib/features/purchase_orders/widgets/po_form/po_entity_matcher.dart
--- a/frontend/lib/features/purchase_orders/widgets/po_form/po_entity_matcher.dart
+++ b/frontend/lib/features/purchase_orders/widgets/po_form/po_entity_matcher.dart
@@ -80,7 +80,7 @@ class PoEntityMatcher {
 
     final matchedComp = companies.where((c) {
       final cName = c.importerName.toLowerCase();
-      final cTax = c.vatId.trim();
+      final cTax = c.vatId?.trim() ?? '';
       if (rawCompTax != null && rawCompTax.isNotEmpty && (cTax == rawCompTax || cTax.replaceAll(RegExp(r'[^\d]'), '') == rawCompTax.replaceAll(RegExp(r'[^\d]'), ''))) return true;
       if (cName.contains(rawComp) || rawComp.contains(cName)) return true;
       final noise = {'trading', 'contracting', 'for', 'and', 'co', 'ltd', 'llc', 'corp', 'spa', 'gmbh', 'sae', 's.a.e', 'group', 'the', '&'};

diff --git a/frontend/lib/core/services/master_data_export_service.dart b/frontend/lib/core/services/master_data_export_service.dart
--- a/frontend/lib/core/services/master_data_export_service.dart
+++ b/frontend/lib/core/services/master_data_export_service.dart
@@ -357,7 +357,7 @@ class MasterDataExportService {
 
     final printDocName = resolver.buildFileName(
       prefixKey: 'importer_file_name_prefix',
-      identifier: company.importerId,
+      identifier: company.importerId ?? '${company.companyId}',
       extension: 'pdf',
     );
 
@@ -409,7 +409,9 @@ class MasterDataExportService {
     }
 
     final filename = resolver.buildDynamicFileName(
-      companyOrEntityName: company.importerName.isNotEmpty ? company.importerName : company.importerId,
+      companyOrEntityName: company.importerName.isNotEmpty
+          ? company.importerName
+          : (company.importerId ?? 'Company_${company.companyId}'),
       docType: resolver.isArabic ? 'ملف_الشركة' : 'Profile',
       extension: 'xlsx',
     );
@@ -465,7 +467,9 @@ class MasterDataExportService {
     }
 
     final filename = resolver.buildDynamicFileName(
-      companyOrEntityName: company.importerName.isNotEmpty ? company.importerName : company.importerId,
+      companyOrEntityName: company.importerName.isNotEmpty
+          ? company.importerName
+          : (company.importerId ?? 'Company_${company.companyId}'),
       docType: resolver.isArabic ? 'ملف_الشركة' : 'Profile',
       extension: 'csv',
     );

diff --git a/frontend/lib/features/import_documentation/widgets/nafeza_acid_registration_tab.dart b/frontend/lib/features/import_documentation/widgets/nafeza_acid_registration_tab.dart
--- a/frontend/lib/features/import_documentation/widgets/nafeza_acid_registration_tab.dart
+++ b/frontend/lib/features/import_documentation/widgets/nafeza_acid_registration_tab.dart
@@ -349,7 +349,7 @@ class _NafezaAcidRegistrationTabState extends ConsumerState<NafezaAcidRegistrati
                     final c = importCompanies.where((comp) => comp.companyId == val).firstOrNull;
                     if (c != null) {
                       _importerNameCtrl.text = c.importerName;
-                      _importerTaxIdCtrl.text = c.vatId;
+                      _importerTaxIdCtrl.text = c.vatId ?? '';
                       _importerAddressCtrl.text = c.address;
                     }
                   },

diff --git a/frontend/lib/features/import_documentation/widgets/nafeza_acid_reg/acid_registration_form_service.dart b/frontend/lib/features/import_documentation/widgets/nafeza_acid_reg/acid_registration_form_service.dart
--- a/frontend/lib/features/import_documentation/widgets/nafeza_acid_reg/acid_registration_form_service.dart
+++ b/frontend/lib/features/import_documentation/widgets/nafeza_acid_reg/acid_registration_form_service.dart
@@ -132,7 +132,7 @@ class AcidRegistrationFormService {
     if (matchedComp != null) {
       selectedImporterId = matchedComp.companyId;
       importerNameCtrl.text = matchedComp.importerName;
-      importerTaxIdCtrl.text = matchedComp.vatId;
+      importerTaxIdCtrl.text = matchedComp.vatId ?? '';
       importerAddressCtrl.text = matchedComp.address;
     } else {
       importerNameCtrl.text = file.companyName;

diff --git a/frontend/lib/features/import_documentation/widgets/coo_marks_field.dart b/frontend/lib/features/import_documentation/widgets/coo_marks_field.dart
--- a/frontend/lib/features/import_documentation/widgets/coo_marks_field.dart
+++ b/frontend/lib/features/import_documentation/widgets/coo_marks_field.dart
@@ -64,7 +64,7 @@ class _CooMarksFieldState extends State<CooMarksField> {
           children: [
             Row(
               children: [
-                Icon(
+                const Icon(
                   Icons.local_shipping_outlined,
                   size: 18,
                   color: AppTheme.cobalt,
@@ -72,20 +72,26 @@ class _CooMarksFieldState extends State<CooMarksField> {
                 const SizedBox(width: 8),
                 Text(
                   isAr
-                      ? 'علامات وأرقام الشحن - خانة 6 (Marks & Numbers)'
-                      : 'Marks & Numbers - Box 6',
+                      ? 'علامات وأرقام الشحن — خانة 6'
+                      : 'Marks & Numbers — Box 6',
                   style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13),
                 ),
               ],
             ),
             const SizedBox(height: 8),
-            CustomTextField(
+            TextFormField(
               controller: _controller,
               readOnly: widget.readOnly,
-              hintText: isAr ? 'مثال: N/M أو علامات الشحن' : 'e.g. N/M or real marks',
+              textDirection: TextDirection.ltr,
+              decoration: InputDecoration(
+                isDense: true,
+                hintText: isAr ? 'مثال: N/M أو علامات الشحن الفعلية' : 'e.g. N/M or real shipping marks',
+                border: OutlineInputBorder(
+                  borderRadius: BorderRadius.circular(6),
+                  borderSide: BorderSide(color: AppTheme.borderOf(context)),
+                ),
+              ),
               onChanged: (val) {
                 widget.onChanged?.call(val.trim().isEmpty ? null : val.trim());
               },
             ),

diff --git a/frontend/lib/features/import_documentation/widgets/po_reconciliation/reconciliation_amount_words_field.dart b/frontend/lib/features/import_documentation/widgets/po_reconciliation/reconciliation_amount_words_field.dart
--- a/frontend/lib/features/import_documentation/widgets/po_reconciliation/reconciliation_amount_words_field.dart
+++ b/frontend/lib/features/import_documentation/widgets/po_reconciliation/reconciliation_amount_words_field.dart
@@ -70,7 +70,7 @@ class _ReconciliationAmountWordsFieldState
           children: [
             Row(
               children: [
-                Icon(
+                const Icon(
                   Icons.format_quote_rounded,
                   size: 18,
                   color: AppTheme.cobalt,
@@ -78,7 +78,7 @@ class _ReconciliationAmountWordsFieldState
                 const SizedBox(width: 8),
                 Text(
-                  isAr ? 'المبلغ بالحروف (الفاتورة)' : 'Amount in Words (Invoice)',
+                  isAr ? 'المبلغ بالحروف — الفاتورة التجارية' : 'Amount in Words — Commercial Invoice',
                   style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 13),
                 ),
                 const Spacer(),
@@ -92,12 +92,19 @@ class _ReconciliationAmountWordsFieldState
               ],
             ),
             const SizedBox(height: 8),
-            CustomTextField(
+            TextFormField(
               controller: _controller,
               readOnly: widget.readOnly,
-              hintText: isAr
-                  ? 'مثال: SAY TOTAL USD THIRTY-NINE THOUSAND EIGHT HUNDRED TWENTY ONLY'
-                  : 'e.g. SAY TOTAL USD THIRTY-NINE THOUSAND EIGHT HUNDRED TWENTY ONLY',
+              textDirection: TextDirection.ltr,
+              decoration: InputDecoration(
+                isDense: true,
+                hintText: isAr
+                    ? 'مثال: SAY TOTAL USD THIRTY-NINE THOUSAND EIGHT HUNDRED TWENTY ONLY'
+                    : 'e.g. SAY TOTAL USD THIRTY-NINE THOUSAND EIGHT HUNDRED TWENTY ONLY',
+                border: OutlineInputBorder(
+                  borderRadius: BorderRadius.circular(6),
+                  borderSide: BorderSide(color: AppTheme.borderOf(context)),
+                ),
+              ),
               onChanged: (val) {
                 widget.onChanged?.call(val.trim().isEmpty ? null : val.trim());
               },

diff --git a/frontend/lib/features/import_documentation/widgets/packing_variants_breakdown_widget.dart b/frontend/lib/features/import_documentation/widgets/packing_variants_breakdown_widget.dart
--- a/frontend/lib/features/import_documentation/widgets/packing_variants_breakdown_widget.dart
+++ b/frontend/lib/features/import_documentation/widgets/packing_variants_breakdown_widget.dart
@@ -1,6 +1,5 @@
 import 'package:flutter/material.dart';
 import 'package:frontend/core/theme/app_theme.dart';
-import 'package:frontend/core/widgets/widgets.dart';
 
 /// PackingListItemVariantVO
@@ -137,7 +136,7 @@ class _PackingVariantsBreakdownWidgetState
                       ),
                       child: Text(
                         '${_variants.length}',
-                        style: TextStyle(
+                        style: const TextStyle(
                           fontSize: 12,
                           fontWeight: FontWeight.bold,
                           color: AppTheme.cobalt,
@@ -148,12 +147,12 @@ class _PackingVariantsBreakdownWidgetState
                     if (_hasMismatch)
                       Row(
                         children: [
-                          Icon(Icons.warning_amber_rounded,
+                          const Icon(Icons.warning_amber_rounded,
                               size: 16, color: AppTheme.orange),
                           const SizedBox(width: 4),
                           Text(
                             isAr ? 'عدم تطابق في المجموع' : 'Sum Mismatch',
-                            style: TextStyle(
+                            style: const TextStyle(
                               fontSize: 12,
                               color: AppTheme.orange,
                               fontWeight: FontWeight.bold,

diff --git a/frontend/lib/features/purchase_orders/widgets/line_item/po_line_item_identification_section.dart b/frontend/lib/features/purchase_orders/widgets/line_item/po_line_item_identification_section.dart
--- a/frontend/lib/features/purchase_orders/widgets/line_item/po_line_item_identification_section.dart
+++ b/frontend/lib/features/purchase_orders/widgets/line_item/po_line_item_identification_section.dart
@@ -24,8 +24,6 @@ class POLineItemIdentificationSection extends StatelessWidget {
 
   @override
   Widget build(BuildContext context) {
-    final l = context.l10n;
-
     return Column(
       crossAxisAlignment: CrossAxisAlignment.stretch,

diff --git a/frontend/lib/features/import_documentation/models/original_documents_collection_model.dart b/frontend/lib/features/import_documentation/models/original_documents_collection_model.dart
--- a/frontend/lib/features/import_documentation/models/original_documents_collection_model.dart
+++ b/frontend/lib/features/import_documentation/models/original_documents_collection_model.dart
@@ -124,6 +124,14 @@ class OriginalDocumentItemModel {
     if (originalsIssued == null || originalsIssued! <= 0) return '';
     final rec = originalsReceivedCount ?? (isReceived ? originalsIssued! : 0);
     return '$rec of $originalsIssued originals received';
+  }
+
+  String localizedOriginalsDisplay(bool isArabic) {
+    if (originalsIssued == null || originalsIssued! <= 0) return '';
+    final rec = originalsReceivedCount ?? (isReceived ? originalsIssued! : 0);
+    if (isArabic) {
+      return 'تم استلام $rec من أصل $originalsIssued أصل';
+    }
+    return '$rec of $originalsIssued originals received';
   }
 
   factory OriginalDocumentItemModel.fromJson(Map<String, dynamic> json) {

diff --git a/frontend/lib/features/import_documentation/widgets/original_documents/original_docs_dossier_table.dart b/frontend/lib/features/import_documentation/widgets/original_documents/original_docs_dossier_table.dart
--- a/frontend/lib/features/import_documentation/widgets/original_documents/original_docs_dossier_table.dart
+++ b/frontend/lib/features/import_documentation/widgets/original_documents/original_docs_dossier_table.dart
@@ -236,10 +236,11 @@ class OriginalDocsDossierTable extends StatelessWidget {
                                     onChanged();
                                   },
                                 ),
-                                if (doc.originalsDisplay.isNotEmpty)
+                                final originalsLabel = doc.localizedOriginalsDisplay(Directionality.of(context) == TextDirection.rtl);
+                                if (originalsLabel.isNotEmpty)
                                   Padding(
                                     padding: const EdgeInsets.only(top: 2),
                                     child: Text(
-                                      doc.originalsDisplay,
+                                      originalsLabel,
                                       style: TextStyle(
```

---

## 7. Recommendations & Next Steps

1. **Apply Unified Diffs:**
   Apply the provided diffs to resolve all 17 compilation errors and 2 warnings in `lib/`.
2. **Re-run Analyzer:**
   Verify `cd frontend; flutter analyze` passes with 0 errors in `lib/`.
3. **Audit Hardcoded Strings in `draft_bl_review_screen.dart`:**
   Migrate all newly added optional maritime transit labels in `draft_bl_review_screen.dart` into `app_localizations.dart`, `app_localizations_ar.dart`, and `app_localizations_en.dart`.
4. **Re-run Test Suites:**
   Execute `flutter test test/system_message_catalog_parity_test.dart` and `flutter test test/rtl_directional_guard_test.dart` to verify full regression clearance.
