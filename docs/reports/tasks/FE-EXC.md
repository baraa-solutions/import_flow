# تقرير مهمة `FE-EXC` — ربط حوارات الاستثناء الإداري ومراجعة دور `OPERATIONS_MANAGER` في الواجهة

- **Task ID:** `FE-EXC`
- **الفرع:** `fix/fe-exc`
- **الـ Worktree:** [`F:\wt\fe-exc`](file:///F:/wt/fe-exc)
- **SHA الأساس (`main`):** `2f1d1ef2d00eed5612aa3f7aa93602abb82120b3` (`2f1d1ef2`)
- **تصريح GO المستخدم:** `كتالوج الرسائل (إضافة أكواد فقط)` (إضافة 23 مفتاحاً جديداً فقط في `AppLocalizations` دون حذف أو تعديل أي مفتاح قائم؛ 0 تعديلات في ملفات Backend)

---

## 1. جرد مسارات الاستثناء (`W2.3-b`) ومقارنتها بواجهة Flutter

| المسند / المسار | Backend Endpoint (`W2.3-b`) | الحالة قبل `FE-EXC` | الحالة بعد `FE-EXC` |
|---|---|---|---|
| **CargoX (`StandardInvoice`)** | `POST /api/v1/cargox/standard-invoice/session/{session_id}/material-exception` | مربوط مسبقاً (`InvoiceHubGovernanceTab`) | أُبقي كما هو (`w23_doc_comparison_ui_test` سليم) |
| **COO & EUR.1** | `POST /api/v1/import-documentation/coo/{review_id}/material-exception` | غير مربوط بالواجهة (يوجد حفظ/مقارنة فقط، ولا تتبع لـ `review_id`) | أُضيف `COONotifier.approveCooMaterialException` + `CooReviewWorkflowService.approveMaterialException` (يحفظ مسودة أولاً إذا لم يوجد `review_id`) + `MaterialExceptionBanner` داخل `CooReviewVerificationCard` |
| **الفحص (`ILAC / COC`)** | `POST /api/v1/import-documentation/inspection/{review_id}/material-exception` | غير مربوط بالواجهة (لا يوجد مسار استثناء، ولا تتبع لـ `review_id`) | أُضيف `InspectionNotifier.approveInspectionMaterialException` + `InspectionReviewWorkflowService.approveMaterialException` (يحفظ مراجعة غير معتمدة `Correction Requested` إذا لم يوجد `review_id`) + `MaterialExceptionBanner` داخل `InspectionReviewFindingsTable` |
| **الفاتورة / البوليصة (`Invoice-BL`)** | `POST /api/v1/import-documentation/invoice-bl/sessions/{session_id}/material-exception` | غير مربوط بالواجهة (و`_activeSessionId` لم يكن يُحدَّث بعد الحفظ المباشر) | أُضيف `InvoiceBLMatchSessionsNotifier.approveMaterialException` + `_approveMaterialException` في `InvoiceBLMatcherTab` (يحفظ جلسة مسودة أولاً عند غياب `_activeSessionId`) + `MaterialExceptionBanner` داخل `InvoiceBlMatcherDiscrepancyBanner` |

---

## 2. المكون المشترك وحوكمة الظهور من بيانات السيرفر

- **المكون المشترك الواحد:** [`frontend/lib/features/import_documentation/widgets/material_exception_dialog.dart`](file:///F:/wt/fe-exc/frontend/lib/features/import_documentation/widgets/material_exception_dialog.dart)
  - **`MaterialExceptionDialog`:** حوار موحد مغلف بـ `SelectionArea` يتحقق من إلزامية السبب وألا يقل عن 5 أحرف (`materialExceptionReasonRequired` / `materialExceptionReasonMinLength`), يعرض حالة التحميل ويمنع الإرسال المكرر، ويعرض أخطاء الخادم المترجمة (بما فيها `403` عبر `ApiErrorText.of`) داخل شريط الخطأ `materialExceptionErrorBanner` دون إغلاق الحوار.
  - **`MaterialExceptionBanner`:** يعرض بطاقة الاعتماد الأخضر بعد موافقة الاستثناء (`isExceptionApproved`), أو بطاقة الحظر الحمراء مع زر `openMaterialExceptionDialogBtn` فقط عند تحقق الصلاحية.
- **مصدر الصلاحية من السيرفر (بدون أي تخمين محلي):**
  - نقطة `GET /api/v1/auth/me/permissions` تعيد فعلياً من الخادم كلاً من `role_code` و`role` و`effective_permissions` (شاملةً `import_documentation.approve` و`smart_checklists.override` و`*`).
  - تم حفظ `roleCode` في [`PermissionSet`](file:///F:/wt/fe-exc/frontend/lib/features/auth/providers/current_permissions_provider.dart) وإضافة [`PermissionSet.canApproveMaterialException`](file:///F:/wt/fe-exc/frontend/lib/features/auth/providers/current_permissions_provider.dart) المطابق لقواعد Backend (`validate_manager_override_authority` + `can_approve`): يظهر الزر فقط لـ `ADMIN` (أو `*`) أو أحد الأدوار `{ADMIN, MANAGER, GENERAL_MANAGER, OPERATIONS_MANAGER}` الحامل لكلٍّ من `smart_checklists.override` و`import_documentation.approve` معاً (وFail-Closed أثناء التحميل أو الخطأ أو لـ `CUSTOMS_OFFICER` / `LOGISTICS_OPERATOR` / `CUSTOMS_BROKER`).

---

## 3. مراجعة `OPERATIONS_MANAGER` وفق حصر `W2.9-OVR` (دون توسيع صلاحيات)

1. [`user_model.dart`](file:///F:/wt/fe-exc/frontend/lib/features/auth/models/user_model.dart): أُضيف getter `isOperationsManager` فقط؛ ولم يُضَف إلى `isManager` أو `canViewAllRecords` أو `canManageStepConfig` أو `canManageUsers`.
2. [`user_form_dialog.dart`](file:///F:/wt/fe-exc/frontend/lib/features/auth/widgets/users_management/user_form_dialog.dart): أُضيف خيار `OPERATIONS_MANAGER` + تحميل أدوار `rbacProvider` النشطة ليظهر ويمكن إسناده عند الإنشاء والتعديل.
3. [`role_description_card.dart`](file:///F:/wt/fe-exc/frontend/lib/features/auth/widgets/users_management/role_description_card.dart): أُضيفت بطاقة وصف `OPERATIONS_MANAGER` توضح اقتصار صلاحياته الإضافية على اعتماد الاستثناءات الإدارية، مع إصلاح overflow في صف العنوان باستخدام `Expanded`.
4. [`users_management_table.dart`](file:///F:/wt/fe-exc/frontend/lib/features/auth/widgets/users_management/users_management_table.dart)، [`users_management_filter_bar.dart`](file:///F:/wt/fe-exc/frontend/lib/features/auth/widgets/users_management/users_management_filter_bar.dart)، [`users_management_screen.dart`](file:///F:/wt/fe-exc/frontend/lib/features/auth/screens/users_management_screen.dart)، [`users_management_export_service.dart`](file:///F:/wt/fe-exc/frontend/lib/features/auth/services/users_management_export_service.dart): شارة/أيقونة/لون/تصفية/إحصاء/تصدير `OPERATIONS_MANAGER` (مع دعم `GENERAL_MANAGER` و`LOGISTICS_OPERATOR`).
5. [`home_collapsed_rail.dart`](file:///F:/wt/fe-exc/frontend/lib/features/home/widgets/home_collapsed_rail.dart): إضافة لون `AppTheme.orange` لـ `OPERATIONS_MANAGER` و`AppTheme.cobalt` لـ `GENERAL_MANAGER` و`AppTheme.emerald` لـ `LOGISTICS_OPERATOR` داخل `getRoleColor`.

---

## 4. نتائج التحليل والاختبارات وحارس Ratchet

نُفِّذت جميع الفحوصات في `F:\wt\fe-exc\frontend` عبر `run_safe.ps1 -Session A -Heavy` مع `DATABASE_PATH` مؤقت:
1. `flutter analyze --no-pub`: **`No issues found! (ran in 31.6s)`** (`exit code 0`).
2. `flutter test --no-pub -j 2 --timeout 120s` على 12 ملف اختبار (متضمنةً [`test/visual_tokens_ratchet_guard_test.dart`](file:///F:/wt/fe-exc/frontend/test/visual_tokens_ratchet_guard_test.dart) و[`test/fe_exc_material_exception_test.dart`](file:///F:/wt/fe-exc/frontend/test/fe_exc_material_exception_test.dart) واختبارات `current_permissions` و`w23_doc_comparison_ui` و`users_management` و`l10n` و`w28_sidebar_rbac_filtering` و`screen_permission_contract`):
   - **النتيجة:** **`+66: All tests passed!`** (`exit code 0`).
   - التحقق المغطى في [`fe_exc_material_exception_test.dart`](file:///F:/wt/fe-exc/frontend/test/fe_exc_material_exception_test.dart):
     - ظهور الزر لـ `OPERATIONS_MANAGER` / `GENERAL_MANAGER` / `ADMIN` وإخفاؤه لـ `CUSTOMS_OFFICER` و`LOGISTICS_OPERATOR` وحالات loading/error.
     - رفض السبب الفارغ والأقل من 5 أحرف دون استدعاء الشبكة.
     - نجاح اعتماد الاستثناء على مسارات `COO` و`Inspection` و`Invoice-BL` باللغتين العربية (RTL) والإنجليزية (LTR).
     - معالجة `HTTP 403` داخل الحوار وعرض رسالة المنع المترجمة بدون إغلاق أو اعتماد.
     - إسناد دور `OPERATIONS_MANAGER` من `UserFormDialog` وظهوره في `UsersManagementScreen` وتأكيد عدم توسيع `isManager` / `canManageStepConfig` / `canManageUsers`.
   - **حارس ratchet (`visual_tokens_ratchet_guard_test.dart`):** **PASS** (صفر `Color(0x...)` أو `Colors.*` أو إيموجي جديد).
