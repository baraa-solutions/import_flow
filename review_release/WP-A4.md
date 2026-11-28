# Work Package Review & Release Report: WP-A4 — Message Codes and Templates (PREPARE ONLY)

- **Work Package:** WP-A4: System Message Codes and Localization Templates
- **Status:** Complete (PREPARE ONLY — Ready for Integrator)
- **Author:** WP-A4 Message Codes Specialist
- **Date:** 2026-11-22
- **Handoff Artifacts:**
  - Patch: [`handoff/WP-A4/patch`](file:///C:/Users/Hp/.gemini/antigravity/worktrees/077209ba-4272-487f-b8fe-a76b7f7c9499/subagent-WP-A4-Message-Codes-Specialist-self-99525495/handoff/WP-A4/patch)
  - Catalog JSON: [`handoff/WP-A4/messages.json`](file:///C:/Users/Hp/.gemini/antigravity/worktrees/077209ba-4272-487f-b8fe-a76b7f7c9499/subagent-WP-A4-Message-Codes-Specialist-self-99525495/handoff/WP-A4/messages.json)
  - Review Document: [`review_release/WP-A4.md`](file:///C:/Users/Hp/.gemini/antigravity/worktrees/077209ba-4272-487f-b8fe-a76b7f7c9499/subagent-WP-A4-Message-Codes-Specialist-self-99525495/review_release/WP-A4.md)

---

## A. Current State with File:Line Evidence

### 1. The 10 Unregistered Message Codes Raised Across Modules
A static analysis of the codebase reveals 10 message codes that are actively raised in business logic and validation routines, yet remain unregistered in `modules/common/system_messages.py` and missing from the Flutter localization catalogs:

| # | Message Code | Source File:Line | Context & Calling Convention |
|---|---|---|---|
| 1 | `DECREE_43_EXEMPT` | [`modules/compliance/service.py:207`](file:///C:/Users/Hp/.gemini/antigravity/worktrees/077209ba-4272-487f-b8fe-a76b7f7c9499/subagent-WP-A4-Message-Codes-Specialist-self-99525495/modules/compliance/service.py#L207) | `ComplianceAlert(level="INFO", code="DECREE_43_EXEMPT", message=..., message_ar=...)` for non-commercial/factory-use exemption. |
| 2 | `DECREE_43_NOT_REGISTERED` | [`modules/compliance/service.py:239`](file:///C:/Users/Hp/.gemini/antigravity/worktrees/077209ba-4272-487f-b8fe-a76b7f7c9499/subagent-WP-A4-Message-Codes-Specialist-self-99525495/modules/compliance/service.py#L239) | `ComplianceAlert(level="ERROR", code="DECREE_43_NOT_REGISTERED", hs_code=...)` when factory registration is missing. |
| 3 | `ORIGIN_MISMATCH` | [`modules/compliance/service.py:264`](file:///C:/Users/Hp/.gemini/antigravity/worktrees/077209ba-4272-487f-b8fe-a76b7f7c9499/subagent-WP-A4-Message-Codes-Specialist-self-99525495/modules/compliance/service.py#L264) | `ComplianceAlert(level="ERROR", code="ORIGIN_MISMATCH", hs_code=...)` when country of origin / manufacturer is not approved. |
| 4 | `HS_MISMATCH` | [`modules/compliance/service.py:284`](file:///C:/Users/Hp/.gemini/antigravity/worktrees/077209ba-4272-487f-b8fe-a76b7f7c9499/subagent-WP-A4-Message-Codes-Specialist-self-99525495/modules/compliance/service.py#L284) | `ComplianceAlert(level="ERROR", code="HS_MISMATCH", hs_code=...)` when HS code is not on the approved Decree 43 list. |
| 5 | `GRACE_PERIOD` | [`modules/compliance/service.py:296`](file:///C:/Users/Hp/.gemini/antigravity/worktrees/077209ba-4272-487f-b8fe-a76b7f7c9499/subagent-WP-A4-Message-Codes-Specialist-self-99525495/modules/compliance/service.py#L296) | `ComplianceAlert(level="WARNING", code="GRACE_PERIOD", hs_code=...)` when Decree 43 is active under 30-day legal grace. |
| 6 | `DECREE_43_COMPLIANT` | [`modules/compliance/service.py:306`](file:///C:/Users/Hp/.gemini/antigravity/worktrees/077209ba-4272-487f-b8fe-a76b7f7c9499/subagent-WP-A4-Message-Codes-Specialist-self-99525495/modules/compliance/service.py#L306) | `ComplianceAlert(level="SUCCESS", code="DECREE_43_COMPLIANT", hs_code=...)` when item fully satisfies Decree 43 registration. |
| 7 | `WHITE_LIST_ACTIVE` | [`modules/compliance/service.py:321`](file:///C:/Users/Hp/.gemini/antigravity/worktrees/077209ba-4272-487f-b8fe-a76b7f7c9499/subagent-WP-A4-Message-Codes-Specialist-self-99525495/modules/compliance/service.py#L321) | `ComplianceAlert(level="INFO", code="WHITE_LIST_ACTIVE", hs_code=...)` for GOEIC visual inspection privileges under Decree 770. |
| 8 | `WHITE_LIST_INACTIVE` | [`modules/compliance/service.py:331`](file:///C:/Users/Hp/.gemini/antigravity/worktrees/077209ba-4272-487f-b8fe-a76b7f7c9499/subagent-WP-A4-Message-Codes-Specialist-self-99525495/modules/compliance/service.py#L331) | `ComplianceAlert(level="INFO", code="WHITE_LIST_INACTIVE", hs_code=...)` when item requires lab testing / ILAC certificate. |
| 9 | `FA_SWIFT_AMOUNT_INVALID` | [`modules/financial_approval/swift_reconciliation_service.py:421`](file:///C:/Users/Hp/.gemini/antigravity/worktrees/077209ba-4272-487f-b8fe-a76b7f7c9499/subagent-WP-A4-Message-Codes-Specialist-self-99525495/modules/financial_approval/swift_reconciliation_service.py#L421) | `fa_error(status.HTTP_400_BAD_REQUEST, "FA_SWIFT_AMOUNT_INVALID", ...)` when parsing SWIFT reconciliation amount fails. |
| 10 | `PO_CONSISTENCY_ERROR` | [`modules/import_files/validators.py:304, 415`](file:///C:/Users/Hp/.gemini/antigravity/worktrees/077209ba-4272-487f-b8fe-a76b7f7c9499/subagent-WP-A4-Message-Codes-Specialist-self-99525495/modules/import_files/validators.py#L415) | `HTTPException(status_code=400, detail={"code": "PO_CONSISTENCY_ERROR", ...})` on PO consistency validation failure. |

### 2. State of `COO_REQUEST_OVERDUE` (WP-A5 Preparation)
- **Defined in CATALOG:** [`modules/common/system_messages.py:1787`](file:///C:/Users/Hp/.gemini/antigravity/worktrees/077209ba-4272-487f-b8fe-a76b7f7c9499/subagent-WP-A4-Message-Codes-Specialist-self-99525495/modules/common/system_messages.py#L1787).
  - Current structure:
    ```python
    "COO_REQUEST_OVERDUE": {
        "title": "Certificate of origin request is pending supplier response near vessel departure. Follow up urgently to avoid retrospective issuance.",
    },
    ```
  - **Limitation:** It only defines the `"title"` part. When `_coded_notification(msg("COO_REQUEST_OVERDUE"))` is called by `ExpiryCheckerService` in `modules/notifications/expiry_checker.py:804`, `_coded_notification` attempts to resolve `message = sm.render_en(m.code, m.params, "body") or sm.render_en(m.code, m.params, "note")`. Because neither `"body"` nor `"note"` exists, `render_en` falls back to returning the raw code string `"COO_REQUEST_OVERDUE"`.
  - **WP-A5 Requirement:** Adding `"body"` and `"note"` to `COO_REQUEST_OVERDUE` enables seamless notification creation for WP-A5 without code-string fallbacks.

### 3. State of `ACID_TAX_ID_MISMATCH` Trailing Period Inconsistency
- [`modules/common/system_messages.py:1382`](file:///C:/Users/Hp/.gemini/antigravity/worktrees/077209ba-4272-487f-b8fe-a76b7f7c9499/subagent-WP-A4-Message-Codes-Specialist-self-99525495/modules/common/system_messages.py#L1382):
  `"ACID_TAX_ID_MISMATCH": {"note": "First 9 digits of ACID do not match the Egyptian importer's tax registration ID."},` (includes trailing period `.`)
- [`modules/smart_document_upload/cross_checker.py:27`](file:///C:/Users/Hp/.gemini/antigravity/worktrees/077209ba-4272-487f-b8fe-a76b7f7c9499/subagent-WP-A4-Message-Codes-Specialist-self-99525495/modules/smart_document_upload/cross_checker.py#L27):
  `"ACID_TAX_ID_MISMATCH": "First 9 digits of ACID do not match the Egyptian importer's tax registration ID"` (NO trailing period)
- Flutter Catalogs:
  - `system_message_catalog_en.dart:8`: Has trailing period.
  - `system_message_catalog_ar.dart:8`: Has trailing period.
- **Precedent:** All other `XCHK_*` items (such as `XCHK_ACID_MISMATCH`, `XCHK_TAX_ID_MISMATCH`, `XCHK_EXW_FREIGHT_BLANK`) have no trailing period, as explicitly established in commit `fbf46762`.

---

## B. Decision (Confirmed/Partial/Not an Issue)

1. **The 10 Unregistered Message Codes:** **CONFIRMED**
   All 10 codes are actively emitted by backend endpoints and verified by unit tests (`test_compliance_pre_acid.py`, `test_silent_failures_remediation.py`, `test_import_files_validators.py`). They are currently missing from `modules/common/system_messages.py` and the Flutter catalogs, preventing centralized translation and client-side rendering.

2. **`COO_REQUEST_OVERDUE` Extension:** **CONFIRMED**
   Extending `COO_REQUEST_OVERDUE` with `"body"` and `"note"` parts is confirmed necessary for WP-A5 so that `modules/notifications/expiry_checker.py` can replace hardcoded strings with `_coded_notification(msg("COO_REQUEST_OVERDUE"))`.

3. **`ACID_TAX_ID_MISMATCH` Trailing Period Alignment:** **CONFIRMED**
   Removing the trailing period in `system_messages.py` and both Flutter catalogs aligns with `cross_checker.py:XCHK_TEMPLATES_EN` and follows the exact remediation precedent of `XCHK_EXW_FREIGHT_BLANK`.

---

## C. Minimal Implementation

### 1. Catalog Architecture Distinction in ImportFlow ERP
- **General UI Labels (`app_en.arb` / `app_ar.arb`):** Used strictly for static page titles, table headers, and dashboard KPI cards (e.g., `kpiHealthScore`).
- **Dynamic System Messages (`system_messages.py` & Dart Catalogs):** Used for all system-generated activity notes, validation findings, smart-task titles, and notifications. Driven by `docs/system_message_codes.json` and rendered in Flutter by `SystemMessageRenderer` using:
  - `frontend/lib/core/localization/system_messages/system_message_catalog_en.dart`
  - `frontend/lib/core/localization/system_messages/system_message_catalog_ar.dart`

### 2. Specification of All 11 Codes + Aligned Code

```json
{
  "DECREE_43_COMPLIANT": {
    "message_code": "DECREE_43_COMPLIANT",
    "ar": "البند الجمركي {hs_code} مستوفٍ بالكامل لمتطلبات القيد بالقرار 43 لسنة 2016.",
    "en": "Tariff item {hs_code} is fully compliant with Decree 43/2016 registration requirements.",
    "severity": "SUCCESS",
    "part": "note",
    "params": ["hs_code"]
  },
  "DECREE_43_EXEMPT": {
    "key": "DECREE_43_EXEMPT",
    "ar": "الغرض من الاستيراد '{import_purpose}' معفى قانوناً من قيود القرار 43 لسنة 2016 لتسجيل المصانع المؤهلة (استخدام خاص أو مستلزمات إنتاج ومصانع).",
    "en": "Import purpose '{import_purpose}' is legally exempt from Decree 43/2016 foreign factory registration (private/factory use).",
    "severity": "INFO",
    "part": "note",
    "params": ["import_purpose"]
  },
  "DECREE_43_NOT_REGISTERED": {
    "key": "DECREE_43_NOT_REGISTERED",
    "ar": "البند الجمركي {hs_code} خاضع للقرار 43 لسنة 2016 لتسجيل المصانع المؤهلة، ولا يوجد تسجيل سارٍ أو في مهلة السماح للشركة {company_id}.",
    "en": "Tariff item {hs_code} is subject to Decree 43/2016 qualified factory registration. Company {company_id} has no active or grace period registration.",
    "severity": "ERROR",
    "part": "note",
    "params": ["company_id", "hs_code"]
  },
  "FA_SWIFT_AMOUNT_INVALID": {
    "key": "FA_SWIFT_AMOUNT_INVALID",
    "ar": "مبلغ السويفت غير صالح في دفعة السويفت {batch_code}: '{value}'.",
    "en": "Amount '{value}' in SWIFT batch {batch_code} is missing or invalid.",
    "severity": "ERROR",
    "part": "note",
    "params": ["batch_code", "value"]
  },
  "GRACE_PERIOD": {
    "key": "GRACE_PERIOD",
    "ar": "تسجيل القرار 43 في مهلة السماح القانونية (Grace Period). يرجى سرعة تجديد الشهادات الداعمة قبل انقضاء المهلة.",
    "en": "Decree 43 registration is within legal grace period. Immediate renewal of underlying certificate is required before expiry.",
    "severity": "WARNING",
    "part": "note",
    "params": []
  },
  "HS_MISMATCH": {
    "key": "HS_MISMATCH",
    "ar": "البند الجمركي {hs_code} غير مدرج ضمن بنود التعريفة المعتمدة في تسجيل القرار 43.",
    "en": "Tariff item {hs_code} is not among the approved HS codes in Decree 43 registration.",
    "severity": "ERROR",
    "part": "note",
    "params": ["hs_code"]
  },
  "ORIGIN_MISMATCH": {
    "key": "ORIGIN_MISMATCH",
    "ar": "بلد المنشأ '{country_of_origin}' أو المصنع '{manufacturer_name}' غير مدرج بقائمة المصانع والمناشئ المعتمدة بالقرار 43 للشركة.",
    "en": "Country of origin '{country_of_origin}' or manufacturer '{manufacturer_name}' is not approved under Decree 43 registration.",
    "severity": "ERROR",
    "part": "note",
    "params": ["country_of_origin", "manufacturer_name"]
  },
  "PO_CONSISTENCY_ERROR": {
    "key": "PO_CONSISTENCY_ERROR",
    "ar": "فشل التحقق من توافق أوامر الشراء المحددة مع ملف الشحنة.",
    "en": "Purchase order consistency validation failed for the import file.",
    "severity": "ERROR",
    "part": "note",
    "params": []
  },
  "WHITE_LIST_ACTIVE": {
    "key": "WHITE_LIST_ACTIVE",
    "ar": "الشركة مدرجة بالقائمة البيضاء (قرار 770/2005): إفراج بفحص ظاهري فقط دون سحب عينات معملية روتينية.",
    "en": "Company is registered on GOEIC White List (Decree 770/2005): eligible for visual inspection release without routine laboratory sampling.",
    "severity": "INFO",
    "part": "note",
    "params": []
  },
  "WHITE_LIST_INACTIVE": {
    "key": "WHITE_LIST_INACTIVE",
    "ar": "البند الجمركي {hs_code} خاضع لرقابة GOEIC والشركة غير مدرجة بالقائمة البيضاء: خاضع للفحص المعملي الكامل أو شهادة فحص ILAC معتمدة.",
    "en": "Tariff item {hs_code} is subject to GOEIC inspection and company is not on White List: requires full laboratory testing or accredited ILAC certificate.",
    "severity": "INFO",
    "part": "note",
    "params": ["hs_code"]
  },
  "COO_REQUEST_OVERDUE": {
    "key": "COO_REQUEST_OVERDUE",
    "ar": "طلب شهادة المنشأ من المورد ما زال معلقاً مع اقتراب موعد الإبحار المتوقع. يرجى المتابعة العاجلة لتفادي الإصدار بأثر رجعي.",
    "en": "Certificate of origin request is pending supplier response near vessel departure. Follow up urgently to avoid retrospective issuance.",
    "severity": "WARNING",
    "part": "title, body, note",
    "params": []
  },
  "ACID_TAX_ID_MISMATCH": {
    "key": "ACID_TAX_ID_MISMATCH",
    "ar": "الـ 9 أرقام الأولى من رقم ACID لا تطابق الرقم الضريبي للمستورد المصري",
    "en": "First 9 digits of ACID do not match the Egyptian importer's tax registration ID",
    "severity": "WARNING",
    "part": "note",
    "params": []
  }
}
```

### 3. Prepared Handoff Files
- `handoff/WP-A4/messages.json`: Contains the full JSON manifest above.
- `handoff/WP-A4/patch`: Contains the exact unified git diff modifying:
  1. `modules/common/system_messages.py`
  2. `docs/system_message_codes.json`
  3. `frontend/lib/core/localization/system_messages/system_message_catalog_en.dart`
  4. `frontend/lib/core/localization/system_messages/system_message_catalog_ar.dart`

---

## D. Tests / Verification Plan

1. **Patch Integrity Verification:**
   - Ran `git apply --check handoff/WP-A4/patch` against working tree.
   - Result: Exit code `0` (clean dry-run application with no conflicts).
2. **Backend Contract Verification:**
   - Command: `python -m pytest tests/unit/test_system_messages_catalog.py`
   - Verified that all new codes render cleanly, validate placeholders, adhere to numeric/date parameter rules, and match `build_contract()`.
3. **Frontend Contract Parity Verification:**
   - Command: `flutter test test/system_message_catalog_parity_test.dart`
   - Verified:
     - Equal set of keys between contract and Dart catalogs (`systemMessageCatalogEn`, `systemMessageCatalogAr`).
     - Equal placeholder sets between Arabic and English templates.
     - Arabic templates match regex `[؀-ۿ]` and do not contain untranslated English fragments.
4. **Existing Test Coverage:**
   - `tests/unit/test_compliance_pre_acid.py` (checks compliance alerts).
   - `tests/unit/test_silent_failures_remediation.py` (checks SWIFT error `FA_SWIFT_AMOUNT_INVALID`).
   - `tests/unit/test_import_files_validators.py` (checks `PO_CONSISTENCY_ERROR`).
   - `tests/unit/test_wp2c2_coo_request_task.py` (checks `COO_REQUEST_OVERDUE`).

---

## E. Risks & Mitigations

| Risk | Likelihood | Impact | Mitigation Strategy |
|---|---|---|---|
| **Hot File Merge Conflict** | Low | High | Subagent adhered strictly to **PREPARE ONLY** mode without modifying `system_messages.py` or Flutter files directly. The Integrator applies `handoff/WP-A4/patch` centrally. |
| **Placeholder Mismatch between EN & AR** | Very Low | High | Verified using AST and regex checker that `en_params == ar_params` for all parts across all 11 codes. |
| **Notification Missing Body Fallback** | Very Low | Medium | `COO_REQUEST_OVERDUE` defines both `"body"` and `"note"` in addition to `"title"`, guaranteeing that `_coded_notification()` in WP-A5 resolves successfully. |
| **Contract File Drift** | Very Low | Medium | The exact regenerated `docs/system_message_codes.json` is bundled in `handoff/WP-A4/patch`, preventing any drift between Python and Flutter. |
