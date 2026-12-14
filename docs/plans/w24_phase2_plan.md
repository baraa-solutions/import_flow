# خطة تنفيذ `W2.4` — المرحلة 2 (التعريب وكتالوج الرسائل + واجهة Flutter)

- **Task-ID:** `W2.4-PHASE2-PLAN`
- **الفرع المرجعي للخطة:** `docs/w24-p2-plan` (الأساس: `b8d8b8ee` — `main` بعد دمج Batch 1 `W2.9-OVR` + `PKG-FIX` + `VERIFY-TOOLS` وBatch 2 `FE-EXC`)
- **فرع المرحلة 1 المرجعي (قراءة فقط):** `fix/w2-4-insurance-bank-package` (الرأس: `759a7d18`، يسبقه `a0fb1958` و`a54e3c23` من الأساس `d78aa095`)
- **تقرير المراجعة المرجعي:** `docs/reports/reviews/W2.4-review.md` (بالإضافة إلى `docs/reports/tasks/W2.4.md` في `F:\wt\w2-4` و`docs/reports/tasks/FE-EXC.md`)
- **حالة هذه الوثيقة:** خطة تنفيذية قراءة فقط — لا تُنفَّذ قبل دمج `W2.4` المرحلة 1 أو توحيدها مع `main` وإضافة سطر `GO` صريح من المالك في `F:/sorour_program/COORD/DECISIONS.md`.

---

## 1. رسائل وأكواد الأخطاء الجديدة في المرحلة 1 (`409` / `403` / `400`) + تنبيه الوصول (`msg_code`)

> **ملاحظة التوافق مع واجهة Flutter (`ApiErrorText.of`):**
> يقرأ [`frontend/lib/core/localization/api_error_text.dart`](../../frontend/lib/core/localization/api_error_text.dart) الحقل `detail['code']` (وليس `detail['error_code']`) ويبحث عنه في `SystemMessageRenderer` (`system_message_catalog_{ar,en}.dart` المطابق لـ `docs/system_message_codes.json` المولَّد من `modules/common/system_messages.py`).
> بينما يقرأ `ErrorFormatter.parse` في `frontend/lib/core/widgets/error_details_dialog.dart` الحقل `detail` عندما يكون `String` أو `List` فقط (ويسقط إلى رسالة عامة عندما يكون `detail` من نوع `Map`).

### 1.1 جدول الأخطاء الجديدة والمستدعاة من المرحلة 1 (`400` / `403` / `409`)

| # | HTTP | الموضع في `fix/w2-4-insurance-bank-package` | النص الحالي في الباك إند | الفجوة الحالية | `msg_code` المقترح والبارامترات | الترجمة الإنجليزية (`system_messages.py` / `catalog_en`) | الترجمة العربية (`catalog_ar`) |
|---:|:---:|:---|:---|:---|:---|:---|:---|
| 1 | **`400`** | `modules/bank_form4/bank_package_service.py` (`enforce_bank_package_for_form4_advance`) | `detail={"error_code": "BANK_PACKAGE_INCOMPLETE", "message": "Cannot advance Form 4 on an incomplete bank package without a manager exception in AuditLog.", "import_file_id": ..., "missing_items": ..., "failed_items": ..., "blocking_reasons": ..., "package_fingerprint": ...}` | يستخدم `"error_code"` بدون `"code"`؛ وغير مسجّل في `system_messages.py` ولا `system_message_codes.json` ولا كتالوجات Dart ولا `ApiErrorCode` *(ملاحظة: يجب الإبقاء على `"error_code"` بجانب `"code"` حتى لا تنكسر اختبارات المرحلة 1)* | `BANK_PACKAGE_INCOMPLETE` *(البارامترات النصية اختيارية أو `import_file_id` رقمياً مع عرض `missing_items` / `failed_items` / `blocking_reasons` من `detail` في الواجهة)* | `"Cannot advance Form 4 because the bank package is incomplete. Complete all required documents or record a manager exception."` | `"لا يمكن تقديم نموذج 4 لأن حزمة مستندات البنك غير مكتملة. استكمل المستندات المطلوبة أو اعتمد استثناءً إدارياً."` |
| 2 | **`409`** | `modules/cargo_insurance/service.py` (`activate_deferred_certificate`) | `detail=f"لا يمكن تفعيل الوثيقة {cert.certificate_code} لأن حالتها الحالية ({cert.status}) ليست DEFERRED."` | نص عربي خام بدون `CodedHTTPException` / `code` | `CI_NOT_DEFERRED` (`certificate_code`, `status`) | `"Cannot activate insurance certificate {certificate_code}: current status is {status}, expected DEFERRED."` | `"لا يمكن تفعيل وثيقة التأمين {certificate_code} لأن حالتها الحالية ({status}) ليست مؤجلة (DEFERRED)."` |
| 3 | **`409`** | `modules/cargo_insurance/validators.py` (`validate_certificate_transition`) | `detail=f"انتقال حالة التأمين غير مسموح به ({cur} -> {tgt}) للوثيقة {certificate_code or 'N/A'}."` | نص عربي خام بدون `CodedHTTPException` / `code` | `CI_TRANSITION_NOT_ALLOWED` (`certificate_code`, `current_status`, `target_status`) | `"Insurance certificate {certificate_code} cannot transition from {current_status} to {target_status}."` | `"انتقال حالة وثيقة التأمين {certificate_code} من {current_status} إلى {target_status} غير مسموح به."` |
| 4 | **`400`** | `modules/cargo_insurance/service.py` (`defer_certificate`) | `detail="وثيقة التأمين المحددة لا تتبع ملف الشحنة المطلوب."` | نص عربي خام بدون `CodedHTTPException` / `code` | `CI_FILE_MISMATCH` (`certificate_id`, `import_file_id`) | `"Insurance certificate {certificate_id} does not belong to import file {import_file_id}."` | `"وثيقة التأمين رقم {certificate_id} لا تتبع ملف الشحنة رقم {import_file_id}."` |
| 5 | **`403`** | `modules/import_documentation/material_exception_authority.py:70-76, 87-93` *(يُستدعى من `record_bank_package_override` و`enforce_bank_package_for_form4_advance`)* | `"غير مصرح باعتماد استثناء الفروق الجوهرية: يتطلب دوراً إدارياً (ADMIN / MANAGER / GENERAL_MANAGER / OPERATIONS_MANAGER) مع صلاحية التجاوز (smart_checklists.override)."` | نص عربي خام مشترك مع `W2.3-b` و`FE-EXC`. في Flutter يعترض `ApiErrorText.of` حالة `403` ويرجع `l10n.apiNoPermission`؛ أمّا على مستوى API فيمكن تركه لتوافق `FE-EXC` أو ترميزه بقرار المالك | `MATERIAL_EXCEPTION_FORBIDDEN` *(اختياري — يتطلب إذن تعديل `material_exception_authority.py`)* | `"Not authorized to approve a material exception: requires a manager override role with 'smart_checklists.override' permission."` | `"غير مصرح باعتماد الاستثناء الإداري: يتطلب دوراً إدارياً مخولاً مع صلاحية التجاوز (smart_checklists.override)."` |
| 6 | **`400`** | `modules/import_documentation/material_exception_authority.py:97-100` *(يُستدعى من `record_bank_package_override` و`enforce_bank_package_for_form4_advance`)* | `"يجب إدخال مبرر واضح للاستثناء الإداري (5 أحرف على الأقل)."` | نص عربي خام مشترك مع `W2.3-b` و`FE-EXC` | `MATERIAL_EXCEPTION_REASON_TOO_SHORT` *(اختياري — يتطلب إذن تعديل `material_exception_authority.py`)* | `"A clear justification of at least 5 characters is required for a manager exception."` | `"يجب إدخال مبرر واضح للاستثناء الإداري (5 أحرف على الأقل)."` |
| 7 | **`409`** | `modules/cargo_insurance/service.py:75-78` (`resolve_insurance_fx_rate` — *موجود مسبقاً وتستدعيه المرحلة 1 في `compute_shipment_cif` و`defer_certificate` و`activate_deferred_certificate`*) | `detail=f"لا يوجد سعر صرف مسجل للعملة {code} بتاريخ {target_date}. سجّل سعر الصرف في شاشة العملات."` | نص عربي خام؛ بينما يوجد في الكتالوج كود قائم `CURRENCY_RATE_MISSING` (لـ `currency`, `rate_type`, `as_of_date`) أو يمكن إضافة كود خاص للتأمين | إعادة استخدام `CURRENCY_RATE_MISSING` (`currency=code`, `rate_type="commercial"`, `as_of_date=str(target_date)`) أو إضافة `CI_FX_RATE_MISSING` (`currency`, `on_date`) | لـ `CI_FX_RATE_MISSING`: `"No commercial exchange rate registered for {currency} on {on_date}. Add it on the Currencies screen."` | لـ `CI_FX_RATE_MISSING`: `"لا يوجد سعر صرف تجاري مسجل للعملة {currency} بتاريخ {on_date}. سجّل سعر الصرف في شاشة العملات."` |

> **ملاحظات تدقيقية إضافية حول المرحلة 1 (ليست أخطاء `409/403/400` لكنها مؤثرة مباشرة على المرحلة 2):**
> 1. **تنبيه الوصول للتأمين المؤجل (`SystemNotification` بـ `msg_code=None`):** في `modules/cargo_insurance/service.py` (`notify_deferred_insurance_on_arrival`) يُنشَأ إشعار بنص إنجليزي ثابت (`title="Deferred Insurance Due on Arrival: {file_code}"` و`message="Shipment {file_code} arrived on {arr_str}..."`) مع `msg_code=None`. وبما أن `NotificationModel.localizedTitle` و`localizedMessage` يعتمدان على `msg_code` لعرض الترجمة العربية، يلزم إضافة كود **`NOTIF_DEFERRED_INSURANCE_ARRIVAL`** في الكتالوجين:
>    - `title` (EN): `"Deferred insurance due on arrival: {import_file_code}"` | (AR): `"تأمين مؤجل مستحق عند الوصول: {import_file_code}"`
>    - `body` (EN): `"Shipment {import_file_code} arrived on {arrival_date}. Deferred insurance {certificate_code} (Insurer: {insurer_name}, Expected issuance: {expected_issuance_date}, CIF rate: {cif_premium_rate_pct}%) requires activation."`
>    - `body` (AR): `"وصلت الشحنة {import_file_code} بتاريخ {arrival_date}. وثيقة التأمين المؤجل {certificate_code} (الشركة: {insurer_name}، تاريخ الإصدار المتوقع: {expected_issuance_date}، نسبة القسط على CIF: {cif_premium_rate_pct}%) تتطلب التفعيل."`
>    - *(توافق قواعد `system_messages.py`: `arrival_date` و`expected_issuance_date` بصيغة ISO `*_date`، و`cif_premium_rate_pct` بصيغة `*_pct` مقربة رقمياً، و`insurer_name` نص خام بدون نصوص مترجمة؛ وإذا لم يوجد مبلغ/تاريخ يُمرّر `"N/A"` أو رمز بديل حسب الكتالوج).*
> 2. **أخطاء `422` الجديدة في المرحلة 1:** توجد 4 رسائل `422 Unprocessable Content` عربية خام في `modules/cargo_insurance/validators.py` (`validate_deferred_insurer_present`, `validate_deferred_premium_present`) و`modules/cargo_insurance/service.py` (`compute_shipment_cif` عند `inv_egp <= 0`، و`_resolve_premium_and_cif_pct` عند `cif_egp <= 0`). وهي خارج نطاق `409/403/400` لكن يُنصح بترميزها كذلك (`CI_DEFERRED_INSURER_REQUIRED`, `CI_DEFERRED_PREMIUM_REQUIRED`, `CI_CIF_INVOICE_VALUE_REQUIRED`, `CI_CIF_ZERO`) إذا أُتيح في سطر `GO` حتى لا تظهر بالعربية في الواجهة الإنجليزية.
> 3. **حالة `409` في `modules/bank_form4/service.py` (`form4_number` مكرر):** موجود مسبقاً قبل المرحلة 1 بنص عربي خام؛ لم يُعدل في المرحلة 1 عدا تقديم فحصه قبل الاستثناء (R7).
> 4. **حارس الصلاحيات على المسارات الجديدة:** المسارات السبعة الجديدة (`cargo-insurance/shipment-cif`, `defer`, `certificates/{id}/defer`, `certificates/{id}/activate`, و`bank-form4/bank-package/{id}`, `bank-package/{id}/override`, `{id}/advance`) محمية بـ `require_permission` / `can_view` / `can_manage` التي ترجع `403` القياسية من `modules/auth/permissions.py` وتترجمها الواجهة تلقائياً عبر `ApiErrorText.of` (`l10n.apiNoPermission`).

---

## 2. شاشات ومكونات الواجهة المطلوبة والملفات المتوقع لمسها

> **ضوابط التنفيذ الإلزامية في Flutter (حسب `CHARTER.md` §15 و`ui-screen-standards`):**
> - الاستيراد من `package:frontend/core/widgets/widgets.dart`.
> - ممنوع `Colors.*` و`Color(0x...)` والإيموجي الجديدة (`visual_tokens_ratchet_guard_test.dart` يفرض `0/0/0` على أي ملف جديد).
> - ممنوع `ElevatedButton` و`TextButton` و`DropdownButtonFormField` و`showDatePicker` الخام و`Clipboard.setData`.
> - تغليف كل شاشة وديالوج وجدول بـ `SelectionArea`؛ استخدام `EdgeInsetsDirectional` و`AlignmentDirectional`؛ كل النصوص عبر `context.l10n` (بلا تكديس عربي+إنجليزي).
> - لا حسابات مالية في Flutter إطلاقاً (الحسابات من السيرفر عبر `/cargo-insurance/shipment-cif/{import_file_id}` و`/defer` و`/activate`).
> - الحد الأقصى لأي ملف Dart ≤ 400 سطر (التفكيك عند 350). وبما أن `cargo_insurance_model.dart` (370 سطراً)، `cargo_insurance_screen.dart` (386 سطراً)، `insurance_certificates_table.dart` (388 سطراً)، `bank_form4_details_card.dart` (353 سطراً)، و`import_documentation_provider.dart` (1,326 سطراً) قريبة من أو تتجاوز الحد، تُفصَل المكونات والحوارات والموديلات والمزود الجديد في ملفات مستقلة صغيرة (≤ 350 سطراً).
> - كل حوار يستخدم ارتفاعاً متجاوباً من `MediaQuery.sizeOf` + `SingleChildScrollView` قابل للوصول لآخر عنصر على `800×600` و`1024×600`، وبعد كل تعديل بيانات يُنفذ `ref.invalidate(...)`.

### 2.1 التأمين المؤجل لما بعد الوصول (`CargoInsuranceScreen` — الفهرس `65`)
- **السلوك المطلوب:**
  1. دعم الحالة `DEFERRED` في بطاقات المقاييس (`CargoInsuranceMetricsStrip`)، وشريط الفلترة (`CargoInsuranceFilterBar`)، وشارات الجدول (`InsuranceCertificatesTable`)، وتفاصيل الشهادة (`CargoInsuranceDetailsDialog`: عرض `expectedIssuanceDate`, `deferralReason`, `cifPremiumRatePct`, `arrivalAlertSentAt`, `activatedAt`).
  2. **حوار التأجيل (`DeferInsuranceDialog`):** يُفتح من شريط الأدوات أو صف شهادة `DRAFT` (بصلاحية `cargo_insurance.manage` فقط). عند اختيار ملف الاستيراد يستدعي `GET /api/v1/cargo-insurance/shipment-cif/{import_file_id}` لعرض ملخص CIF متعدد العملات القادم من الباك إند (`invoiceValueFc`/`invoiceCurrency`, `freightCostFc`/`freightCurrency`, `cifValueEgp`, `cifValueTarget`)، ثم إدخال شركة التأمين، التاريخ المتوقع للإصدار (`AppDatePickerField`)، القسط والعملة (أو بالـ EGP)، وسبب التأجيل، وإرسال `POST /api/v1/cargo-insurance/defer` أو `POST /api/v1/cargo-insurance/certificates/{id}/defer`.
  3. **حوار التفعيل (`ActivateDeferredInsuranceDialog`):** يظهر إجراء "تفعيل الوثيقة" على صفوف `DEFERRED` (لـ `cargo_insurance.manage` فقط)، ويعرض القيم المخزنة ونسبة `cif_premium_rate_pct` المحسوبة، ويسمح بتعديل رقم البوليصة/شركة التأمين/القسط/العملة/تاريخ الإصدار (`AppDatePickerField`) وإرسال `POST /api/v1/cargo-insurance/certificates/{id}/activate` مع معالجة أخطاء `409`/`422`/`403` عبر `ApiErrorText.of(l10n, e)`.
- **الملفات المتوقع لمسها:**
  - `frontend/lib/features/cargo_insurance/models/cargo_insurance_model.dart` (توسيع بحقول التأجيل التسعة + `invoiceCurrency`، أو نقل `ShipmentCifSummary` لملف جديد إن اقترب من 400 سطر)
  - `frontend/lib/features/cargo_insurance/models/shipment_cif_summary_model.dart` *(جديد — لتجنب تجاوز 400 سطر في `cargo_insurance_model.dart`)*
  - `frontend/lib/features/cargo_insurance/providers/cargo_insurance_provider.dart` (إضافة `fetchShipmentCif`, `deferCertificate`, `activateDeferredCertificate` مع `ref.invalidate` / تحديث القائمة)
  - `frontend/lib/features/cargo_insurance/screens/cargo_insurance_screen.dart` (ربط فتح حواري التأجيل والتفعيل وتحديث البيانات)
  - `frontend/lib/features/cargo_insurance/widgets/cargo_insurance_filter_bar.dart` (إضافة شريحة فلتر `DEFERRED`)
  - `frontend/lib/features/cargo_insurance/widgets/cargo_insurance_metrics_strip.dart` (إبراز عدد المؤجل إن لزم بدون تجاوز ميزانية العرض)
  - `frontend/lib/features/cargo_insurance/widgets/cargo_insurance_toolbar.dart` (زر تأجيل تأمين شحنة محكوم بصلاحية `cargo_insurance.manage`)
  - `frontend/lib/features/cargo_insurance/widgets/insurance_certificates_table.dart` (شارة `DEFERRED` + أيقونة/زر تفعيل الوثيقة المؤجلة؛ أو استخراج دوال الحالة إلى ملف مساعد إذا تجاوز 390 سطراً)
  - `frontend/lib/features/cargo_insurance/widgets/insurance_details_dialog.dart` (عرض بيانات التأجيل والتفعيل ونسبة `cif_premium_rate_pct`)
  - `frontend/lib/features/cargo_insurance/widgets/defer_insurance_dialog.dart` *(جديد ≤ 350 سطراً)*
  - `frontend/lib/features/cargo_insurance/widgets/activate_deferred_insurance_dialog.dart` *(جديد ≤ 350 سطراً)*

### 2.2 تنبيه الوصول للتأمين المؤجل (`Notifications` & `VesselTracking`)
- **السلوك المطلوب:**
  1. عرض تنبيه الوصول مترجماً بالعربية والإنجليزية تلقائياً عبر `NotificationModel.localizedTitle(l10n)` و`localizedMessage(l10n)` باستخدام `msg_code = "NOTIF_DEFERRED_INSURANCE_ARRIVAL"`.
  2. عند النقر على تنبيه `category == 'INSURANCE'` أو `entityType == 'CargoInsuranceCertificate'` في `NotificationBellWidget`، التوجيه إلى **`CargoInsuranceScreen` (الفهرس `65` في `home_screen_registry.dart`)** بدلاً من السقوط الافتراضي إلى `SmartTasksScreen` (`40`)، مع عرض اسم الشاشة المترجم وأيقونة التأمين.
  3. في `VesselTrackingRadarScreen._handleConfirmArrival` (أو `VesselTrackingNotifier.confirmArrival`): استدعاء `ref.invalidate(notificationsProvider)` (و`cargoInsuranceProvider` إن كان محملاً) بعد تأكيد الرسو بنجاح ليظهر تنبيه التأمين المؤجل فوراً في جرس الإشعارات.
- **الملفات المتوقع لمسها:**
  - `modules/cargo_insurance/service.py` (تعيين `msg_code="NOTIF_DEFERRED_INSURANCE_ARRIVAL"` و`msg_params` في `notify_deferred_insurance_on_arrival`)
  - `frontend/lib/features/notifications/widgets/notification_bell_widget.dart` (دعم `INSURANCE` / `CargoInsuranceCertificate` في `_getTargetScreenIndex` -> `65`، و`_getTargetScreenName`، و`_getTargetScreenIcon`، و`_getCategoryIcon`)
  - `frontend/lib/features/vessel_tracking/screens/vessel_tracking_radar_screen.dart` *(أو `vessel_tracking_provider.dart`)* لتحديث/إبطال `notificationsProvider` بعد `confirmArrival`
  - *(ملاحظة التزام: أي مخالفات ألوان/إيموجي/نصوص قديمة داخل `notification_bell_widget.dart` أو `vessel_tracking_radar_screen.dart` تُسجل في التقرير ولا تُصلح في `W2.4` — حكر لموجة F).*

### 2.3 Checklist حزمة البنك وبوابة تقدم Form 4 (`BankForm4Screen` — الفهارس `16..17`)
- **السلوك المطلوب:**
  1. **Checklist حي من السيرفر:** بمجرد اختيار ملف الاستيراد (`_form4ImportFileId`) في `BankForm4RequestTab` (وفي نافذة الاستلام/التقديم بـ `BankForm4RegistryTab` أو `ReceiveBankDocDialog`)، جلب `GET /api/v1/bank-form4/bank-package/{import_file_id}` وعرض حالة الحزمة (`COMPLETE` / `INCOMPLETE` / `OVERRIDDEN`) والبنود الأربعة (`COMMERCIAL_INVOICE`, `BILL_OF_LADING`, `CERTIFICATE_OF_ORIGIN`, `PACKING_LIST`) + مطابقة السويفت `W1.1`، ورقم الإصدار الحالي لكل مستند (`current_version_number`) و`blocking_reason` عند الفشل/النقص.
  2. **التكامل مع التقديم والاستلام:** عند الضغط على حفظ/تحديث/استلام `Form 4` (`createBankingDocument`, `updateBankingDocument`, `receiveBankingDocument`) أو المسار المخصص `POST /api/v1/bank-form4/{form4_id}/advance`:
     - عند رفض السيرفر بـ `400 BANK_PACKAGE_INCOMPLETE`، عرض رسالة مترجمة عبر `ApiErrorText.of(l10n, error)` مع تفاصيل `missing_items` و`failed_items` و`blocking_reasons` (بدلاً من `showErrorDetailsDialog` الحالي الذي لا يعرض `detail` عندما يكون `Map`!).
     - بعد أي تعديل أو استثناء، إبطال مزود الحزمة (`ref.invalidate(bankPackageChecklistProvider(importFileId))`) و`bankingDocumentsProvider`.
- **الملفات المتوقع لمسها:**
  - `frontend/lib/features/import_documentation/models/bank_package_checklist_model.dart` *(جديد ≤ 200 سطر — يعكس `BankPackageChecklistResponse` و`BankPackageChecklistItem`)*
  - `frontend/lib/features/import_documentation/providers/bank_package_provider.dart` *(جديد ≤ 250 سطر — منفصل عن `import_documentation_provider.dart` البالغ 1,326 سطراً — يستدعي `GET /bank-form4/bank-package/{id}` و`POST /bank-form4/bank-package/{id}/override` و`POST /bank-form4/{id}/advance`)*
  - `frontend/lib/features/import_documentation/widgets/bank_form4/bank_package_checklist_card.dart` *(جديد ≤ 350 سطراً — يعرض البنود الأربعة، W1.1، زر تحديث، ومكون `MaterialExceptionBanner`)*
  - `frontend/lib/features/import_documentation/widgets/bank_form4_request_tab.dart` (تضمين `BankPackageChecklistCard` عند اختيار ملف استيراد، وتحسين عرض خطأ `BANK_PACKAGE_INCOMPLETE` عبر `ApiErrorText.of`)
  - `frontend/lib/features/import_documentation/widgets/receive_bank_doc_dialog.dart` (عرض ملخص حالة الحزمة/تحذير أو ربط معالجة `400 BANK_PACKAGE_INCOMPLETE` بوضوح بالعربي والإنجليزي)
  - `frontend/lib/core/constants/api_constants.dart` *(اختياري — إن تفضل إضافة `static String get bankForm4 => '$baseUrl/bank-form4';` بدل كتابة `${ApiConstants.baseUrl}/bank-form4` في المزود)*

### 2.4 حوار الاستثناء الإداري لحزمة البنك (إعادة استخدام مكوّن `FE-EXC`)
- **المكون المعاد استخدامه:** [`MaterialExceptionDialog` و`MaterialExceptionBanner`](../../frontend/lib/features/import_documentation/widgets/material_exception_dialog.dart) المدمجان في `main` (`a71abd57`).
- **آلية الربط الدقيقة (بدون تكرار كود حوار جديد):**
  1. تستدعي `BankPackageChecklistCard` المكون `MaterialExceptionBanner` (بحيث يمرّر `hasDiscrepancies: !checklist.isComplete && checklist.overrideInfo == null`، و`isExceptionApproved: checklist.overrideInfo != null`، و`approvedBy`/`approvedReason` من `checklist.overrideInfo`، و`includeNotes: true` لأن `BankPackageOverrideRequest` يدعم `reason` + `notes`، و`onApproveException` التي تستدعي `POST /api/v1/bank-form4/bank-package/{import_file_id}/override` ثم تحدّث المزود).
  2. **فجوة صلاحية يجب ضبطها بدقة بين `FE-EXC` والباك إند:**
     - في `FE-EXC` (`current_permissions_provider.dart:52-61`) تشترط `PermissionSet.canApproveMaterialException` كلا الصلاحيتين `smart_checklists.override` و`import_documentation.approve` مع دور في `{'ADMIN', 'MANAGER', 'GENERAL_MANAGER', 'OPERATIONS_MANAGER'}`.
     - أما الباك إند في `POST /api/v1/bank-form4/bank-package/{import_file_id}/override` (`modules/bank_form4/router.py:97` + `bank_package_service.py`) فيشترط `bank_form4.manage` + `smart_checklists.override` + `MANAGER_OVERRIDE_ROLE_CODES` (ولا يشترط `import_documentation.approve`).
     - **الحل المقترح:** إضافة دالة `canApproveBankPackageException({String? fallbackRole})` إلى `PermissionSet` في `current_permissions_provider.dart` تفحص `bank_form4.manage` + `smart_checklists.override` + `materialExceptionRoleCodes` (أو `ADMIN`/`*`)، وإضافة بارامتر اختياري `bool? isAuthorizedOverride` في `MaterialExceptionBanner` (افتراضياً `null` فيستمر باستخدام `isMaterialExceptionAuthorized(ref)` لشاشات `FE-EXC` القائمة دون أي تغيير لسلوكها).
- **الملفات المتوقع لمسها:**
  - `frontend/lib/features/import_documentation/widgets/material_exception_dialog.dart` (إضافة بارامتر اختياري `bool? isAuthorizedOverride` في `MaterialExceptionBanner` فقط، مع إبقاء `MaterialExceptionDialog` كما هو)
  - `frontend/lib/features/auth/providers/current_permissions_provider.dart` (إضافة `canApproveBankPackageException` في `PermissionSet`)
  - `frontend/lib/features/import_documentation/widgets/bank_form4/bank_package_checklist_card.dart` (تمرير `MaterialExceptionBanner` مع `isAuthorizedOverride` و`includeNotes: true`)

---

## 3. تعارض الملفات المشتركة (`app_localizations` وكتالوج الرسائل) مع RBAC وF1 وF3 والترتيب المقترح

### 3.1 مصفوفة تعارض الملفات المشتركة

| الملف / المجلد المشترك | احتياج `W2.4 المرحلة 2` | تعارضه مع `RBAC-176` | تعارضه مع `F1` (`F1-T61`) | تعارضه مع `F3` (`F3-PREP` + `F3-*`) | حالة القفل / الملاحظات الحالية |
|---|---|---|---|---|---|
| `modules/common/system_messages.py`<br>`docs/system_message_codes.json`<br>`frontend/lib/core/localization/system_messages/system_message_catalog_{ar,en}.dart` | **يُضاف إليها** أكواد `W2.4` الجديدة (`BANK_PACKAGE_INCOMPLETE`, `CI_*`, `NOTIF_DEFERRED_INSURANCE_ARRIVAL`) | **لا تعارض** في خطة `rbac_176_final_plan.md` | **لا تعارض** (`F1` يركز على `app_theme` و`core/widgets` و`app_localizations`) | **تعارض محتمل مع `F3-PREP` / `F3`** إذا نُفذت إزالة الإيموجي من الكتالوج بالتوازي (`docs/plans/f0_inventory.md:240`) | **محجوزة حالياً في `F:\sorour_program\COORD\CLAIMS\C.txt`** لمهمة الجلسة `C` الجارية! يُمنع لمسها قبل انتهاء `C` وصدور إذن `GO`. |
| `frontend/lib/core/localization/app_localizations.dart`<br>`app_localizations_ar.dart`<br>`app_localizations_en.dart` | **يُضاف إليها** مفاتيح واجهة التأمين المؤجل وChecklist حزمة البنك وتنبيه الوصول | **لا تعديل مطلوب** في `rbac_176_final_plan.md` | **تعارض مباشر** (مسموح في `GO الموجة F` لـ `F1` *بعد* دمج `FE-EXC` و`W2.4`) | **تعارض حتمي مباشر** مع `F3-PREP` (`P14`: استبدال/إضافة مفاتيح الترجمة دفعة واحدة) | قاعدة `wave_f_execution_prompts_2026_12_14.md`: *"app_localizations وapp_theme وcore/widgets: جلسة واحدة فقط تعدّلها"* + نص `DECISIONS.md`: `GO الموجة F ... بعد دمج FE-EXC وW2.4`. |
| `frontend/lib/core/localization/api_error_text.dart` | **يُضاف إليه** ثوابت `ApiErrorCode` الخاصة بـ `W2.4` | **تستخدمه فقط** (`ApiErrorText.of`) دون تعديله وفق `rbac_176_final_plan.md` | **غير مستهدف في `F1`** | **مقفل للمنسق** في `F3` (`core/localization/**`) | محجوز حالياً ضمن `CLAIMS/B.txt` (جلسة `B`). |
| `frontend/lib/features/notifications/widgets/notification_bell_widget.dart` | **توجيه** `category="INSURANCE"` إلى الشاشة `65` | **تعارض مباشر مع الدفعة 1 من `RBAC-176`** (تعدّل `notification_bell_widget.dart` و`notifications_provider.dart`) | **تعارض إذا مسّ `core/widgets` بالتزامن** (لا يمس `notification_bell_widget.dart` مباشرة) | **تعارض مباشر مع `F3-B4`** (تملك مجلد `notifications/`) | يجب ألا تُنفّذ `W2.4 م2` و`RBAC الدفعة 1` و`F3-B4` على التوازي. |
| `frontend/lib/features/import_documentation/**` | `bank_form4/` + `bank_package_provider.dart` + `receive_bank_doc_dialog.dart` + تعديل طفيف في `material_exception_dialog.dart` | **تقاطع مجلد في الدفعة 3 من `RBAC-176`** (`formal_letter_generator_dialog.dart` و`supplier_request_letter_dialog.dart` داخل `import_documentation/widgets/`) | **لا تعارض مباشر** مع `F1` | **تعارض مباشر مع `F3-B3`** (تملك مجلد `import_documentation/`) | أكدت `rbac_176_final_plan.md` (§الدفعة 3 & §5): تنفيذ `RBAC-176` بعد دمج `W2.4 م2`. |
| `frontend/lib/features/cargo_insurance/**`<br>`frontend/lib/features/vessel_tracking/**` | شاشات التأمين المؤجل + تحديث الإشعارات بعد الرسو | **لا تعارض** (تمس `cargo_insurance`/`vessel_tracking` غير المدرجة في دفعات `RBAC-176`) | **لا تعارض مباشر** مع `F1` | **تعارض مباشر مع `F3-C1`** (`cargo_insurance/`) و**`F3-C2`** (`vessel_tracking/`) | محجوزة حالياً في `CLAIMS/B.txt` ضمن مهام الجلسة `B`؛ وتُدمج قبل انطلاق `F3-C1`/`F3-C2`. |
| `frontend/lib/core/widgets/**` و`app_theme.dart` | **لا تُلمس في `W2.4 م2`** (استخدام مكونات `widgets.dart` كما هي؛ وعدم تعديل `error_details_dialog.dart`) | الدفعتان 2 و5 تلمسان `master_data_action_helper`, `entity_extractor`, `smart_upload_button` (مشتركة مع `F1`) | **ملكية حصرية لـ `F1-T61`** | **محظورة على منفذي `F3`** | عدم لمس `core/widgets/**` في `W2.4 م2` يمنع أي تعارض مع `F1`. |

### 3.2 الترتيب التنفيذي المقترح لتفادي كل التعارضات

1. **الخطوة 1 — إنهاء حجز الجلسة `C` ودمج/توحيد `W2.4 المرحلة 1`:**
   - انتظار تحرير `heavy.lock` وملفات الكتالوج (`system_messages.py`, `system_message_codes.json`, `system_message_catalog_{ar,en}.dart`) من `CLAIMS/C.txt`.
   - دمج `main` الحالي (`b8d8b8ee` وما بعده مما يضم `FE-EXC` و`W2.9-OVR`) داخل فرع `fix/w2-4-insurance-bank-package` (أو دمج المرحلة 1 أولاً بعد موافقة المالك ثم فتح فرع المرحلة 2 فوق `main`).
2. **الخطوة 2 — تنفيذ ودمج `W2.4 المرحلة 2` (مع جلسة واحدة تملك الكتالوج و`app_localizations`):**
   - تعديل `system_messages.py` + توليد `docs/system_message_codes.json` + تحديث `system_message_catalog_{ar,en}.dart` + تحديث `app_localizations*.dart` + واجهة `cargo_insurance` و`bank_form4` و`notification_bell_widget.dart`.
   - دمج `W2.4` كاملة في `main` عبر `P10`. *(يحقق شرط `DECISIONS.md` و`wave_f_execution_prompts_2026_12_14.md` القائل: `F1` بعد دمج `FE-EXC` و`W2.4`).*
3. **الخطوة 3 — `F1` (`F1-T61`) ثم `RBAC-176` (الدفعات 1..5) ثم `F2` (`F2-T62`):**
   - **أولاً `F1-T61`:** تحديث `app_theme.dart` و`core/widgets/**` (تشمل أيضاً أي ملفات مشتركة تحتاجها `RBAC-176` مثل `smart_upload_button` و`entity_extractor` و`home_sidebar_nav_list` أو تنسيقها مع المنسق).
   - **ثانياً `RBAC-176` (الدفعات 1..5):** تُنفَّذ وتُدمج بعد `W2.4 م2` و`F1` حتى لا تتصادم مع `notification_bell_widget.dart` ولا `import_documentation/`، وتُضبط صلاحيات الـ 176 مساراً وأزرارها قبل بدء `F3`. *(ملاحظة: يمكن بالتبادل تنفيذ `F2-T62` قبل `RBAC` لأن `F2` تقتصر على شاشتين تجريبيتين `ImportFilesScreen` و`NafezaAcidScreen` خارج مجلدات `RBAC-176` عدا استيرادات `core/`؛ لكن إنهاء `RBAC-176` قبل `F3-PREP`/`F3` ضروري لئلا تعدل `F3` كل الشاشات ثم تعيد `RBAC` تعديل أزرارها).*
4. **الخطوة 4 — `F3-PREP` (`P14`) ثم دفعات `F3` (`P15`) ثم `FINAL-VERIFY` (`P16`):**
   - `F3-PREP` يضيف مفاتيح `terms_en.csv` لـ `app_localizations` دفعة واحدة (وتكون مفاتيح `W2.4` مدمجة بالفعل ولا تتعارض).
   - دفعات `F3-B3` (`import_documentation`) و`F3-B4` (`notifications`) و`F3-C1` (`cargo_insurance`) و`F3-C2` (`vessel_tracking`) تُحوِّل شاشات `W2.4` إلى تصميم v2 وإنجليزية كاملة بعد أن تكون وظائفها وربطها واختباراتها قد استقرت في `main`.

---

## 4. قائمة اختبارات مقترحة (Backend + Frontend)

### 4.1 اختبارات الباك إند (`tests/unit/` — تُنفذ عبر `run_safe.ps1` على `DATABASE_PATH` مؤقت فقط)
1. **`tests/unit/test_w24_insurance_and_bank_package.py` (توسيع على ملف المرحلة 1):**
   - التحقق من أن رفض تقدم Form 4 (`400`) يرجع `detail["code"] == "BANK_PACKAGE_INCOMPLETE"` (مع بقاء `detail["error_code"] == "BANK_PACKAGE_INCOMPLETE"` وقوائم `missing_items`, `failed_items`, `blocking_reasons`, `package_fingerprint`).
   - التحقق من أن `activate_deferred_certificate` على شهادة ليست `DEFERRED` يرجع `409` مع `detail["code"] == "CI_NOT_DEFERRED"`.
   - التحقق من أن الانتقال الممنوع في `validate_certificate_transition` يرجع `409` مع `detail["code"] == "CI_TRANSITION_NOT_ALLOWED"`.
   - التحقق من أن `defer_certificate` بشهادة تتبع ملفاً آخر يرجع `400` مع `detail["code"] == "CI_FILE_MISMATCH"`.
   - التحقق من أن غياب سعر الصرف في `compute_shipment_cif` / `defer_certificate` / `activate_deferred_certificate` يرجع `409` مع `detail["code"]` المعتمد (`CURRENCY_RATE_MISSING` أو `CI_FX_RATE_MISSING`).
   - التحقق من أن `notify_deferred_insurance_on_arrival` يسجل `SystemNotification.msg_code == "NOTIF_DEFERRED_INSURANCE_ARRIVAL"` مع `msg_params` غير فارغة ومطابقة لقالب الكتالوج، وعدم إرسال تنبيه مكرر عند تأكيد وصول ثانٍ.
2. **اختبارات الحراس والـ RBAC القائمة الواجب إعادة تشغيلها بعد تعديل الكتالوج:**
   - `tests/unit/test_system_messages_catalog.py` (تطابق `docs/system_message_codes.json` + خلو القوالب الإنجليزية من العربية + فحص قواعد `NUMBER_PARAM_SUFFIXES` و`*_date`).
   - `tests/unit/test_no_arabic_in_stored_writes.py` (التأكد من أن إشعار الوصول المخزّن في `SystemNotification` و`AuditLog` يكتب بالإنجليزية فقط).
   - `tests/unit/test_w15_rbac_gaps.py` و`tests/unit/test_route_auth_coverage.py` و`tests/unit/test_migration_linter.py` (ضمان بقاء تغطية الـ 44 مساراً في Form 4 والهجرة الوحيدة الخطية).

### 4.2 اختبارات الواجهة (`frontend/test/` — تُنفذ عبر `run_safe.ps1 -Heavy` بعد تحرير `heavy.lock`)
1. **اختبارات الحراس والتعريب الثابتة (إلزامية عند كل تعديل كتالوج أو واجهة):**
   - `frontend/test/system_message_catalog_parity_test.dart`: تطابق كل أكواد `W2.4` الجديدة وأجزائها وبارامتراتها بين `docs/system_message_codes.json` و`system_message_catalog_{ar,en}.dart` + كون القوالب العربية عربية فعلاً.
   - `frontend/test/visual_tokens_ratchet_guard_test.dart`: صفر `Color(0x...)` أو `Colors.*` أو إيموجي جديدة في أي ملف مضاف أو معدّل في `W2.4`.
   - `frontend/test/core/strict_ui_standards_compliance_test.dart` و`frontend/test/rtl_directional_guard_test.dart`: عدم استخدام `DropdownButtonFormField` أو `Clipboard.setData` أو تكديس اللغات، واستخدام `EdgeInsetsDirectional` / `AlignmentDirectional`.
2. **اختبار ميزة التأمين المؤجل (`frontend/test/features/cargo_insurance/deferred_insurance_ui_test.dart` — جديد):**
   - تصفية جدول التأمين حسب الحالة `DEFERRED` وعرض الشارة والتفاصيل في `CargoInsuranceDetailsDialog` (`expectedIssuanceDate`, `deferralReason`, `cifPremiumRatePct`).
   - فتح `DeferInsuranceDialog`: استدعاء `GET /cargo-insurance/shipment-cif/{id}` وعرض قيم CIF متعددة العملات المرجعة من السيرفر (بدون حساب محلي)، التحقق من عدم إرسال الطلب عند غياب الشركة أو القسط، وإرسال `POST /cargo-insurance/defer` بنجاح بالعربية (RTL) والإنجليزية (LTR).
   - فتح `ActivateDeferredInsuranceDialog`: عرض `cif_premium_rate_pct`، إرسال `POST /cargo-insurance/certificates/{id}/activate`، وعرض خطأ `409` (`CI_NOT_DEFERRED` / `CURRENCY_RATE_MISSING`) و`403` مترجماً عبر `ApiErrorText.of` دون إغلاق الحوار.
   - اختبار التمرير والوصول لآخر زر في الحوارين على `800×600` و`1024×600` ودقة `1366×768` دون Overflow.
   - إخفاء أزرار التأجيل والتفعيل للمستخدم الذي يفتقر إلى `cargo_insurance.manage` (مثل `GENERAL_MANAGER` أو `CUSTOMS_OFFICER`).
3. **اختبار تنبيه الوصول (`frontend/test/notification_bell_widget_test.dart` — توسيع أو ملف ملحق):**
   - عرض إشعار `msg_code = "NOTIF_DEFERRED_INSURANCE_ARRIVAL"` مترجماً بالعربية والإنجليزية عبر `NotificationModel.localizedTitle` و`localizedMessage`.
   - الضغط على التنبيه يستدعي التنقل إلى الفهرس **`65`** (`CargoInsuranceScreen`) بدلاً من `40`.
4. **اختبار Checklist حزمة البنك وحوار الاستثناء (`frontend/test/features/import_documentation/w24_bank_package_ui_test.dart` — جديد، على نمط `fe_exc_material_exception_test.dart`):**
   - عرض البنود الأربعة (`COMMERCIAL_INVOICE`, `BILL_OF_LADING`, `CERTIFICATE_OF_ORIGIN`, `PACKING_LIST`) ونتيجة `W1.1` السويفت، ورقم الإصدار الحالي لكل مستند، وقائمة `blockingReasons`.
   - التحقق من بوابة الظهور: زر فتح `MaterialExceptionDialog` يظهر لـ `ADMIN` و`GENERAL_MANAGER` و`OPERATIONS_MANAGER` (مع `bank_form4.manage` + `smart_checklists.override`) ويختفي تماماً (مع عرض `materialExceptionNoAuthorityHint`) لـ `LOGISTICS_OPERATOR` و`CUSTOMS_OFFICER` وحالات loading/error.
   - التحقق من نموذج الاستثناء: رفض السبب الفارغ أو `< 5` أحرف محلياً؛ إرسال سبب `>= 5` أحرف وملاحظات اختيارية يرسل `POST /bank-form4/bank-package/{id}/override` ويُظهر الشريط الأخضر `materialExceptionApprovedBanner`؛ واستجابة `403` تبقى داخل `materialExceptionErrorBanner` دون إغلاق الحوار.
   - محاولة حفظ/استلام/تقديم `Form 4` عند رد السيرفر `400 BANK_PACKAGE_INCOMPLETE` تعرض النص المترجم عبر `ApiErrorText.of` بالعربية والإنجليزية مع البنود الناقصة/الفاشلة.
5. **تشغيل اختبارات التأمين وForm 4 القائمة للتحقق من عدم الكسر:**
   - `frontend/test/cargo_insurance_test.dart`, `frontend/test/cargo_insurance_localization_test.dart`, `frontend/test/features/cargo_insurance/*`, `frontend/test/bank_form4_localization_test.dart`, `frontend/test/dc03_bank_form4_lc_link_test.dart`, `frontend/test/fe_exc_material_exception_test.dart`.

---

## 5. الملفات المطلوب إضافتها لسطر `GO` (قبل بدء تنفيذ المرحلة 2)

> **الوضع الحالي في `F:\sorour_program\COORD\DECISIONS.md`:**
> سطر `GO W2.4` الحالي يصرّح فقط بـ: **`migration واحد وmodules/cargo_insurance/model.py`**.
> أما ملفات كتالوج الرسائل (`system_messages.py`, `system_message_codes.json`, `system_message_catalog_{ar,en}.dart`) فهي مصرحة حالياً تحت `GO FE-EXC` (وليس `GO W2.4`)، و`app_localizations` مصرحة تحت `GO الموجة F` فقط، كما أن قواعد `CHARTER.md` §6 تمنع لمس أي ملف مشترك أو خارج `CLAIMS` دون تصريح مكتوب في `DECISIONS.md`.

### 5.1 ملفات مؤكدة يجب إضافتها صراحةً إلى `GO W2.4` (المرحلة 2)
1. **كتالوج الرسائل وعقد الأخطاء (مشترك):**
   - `modules/common/system_messages.py` *(إضافة أكواد أخطاء/تنبيهات W2.4 فقط)*
   - `docs/system_message_codes.json` *(إعادة توليد عبر `python -m modules.common.system_messages`)*
   - `frontend/lib/core/localization/system_messages/system_message_catalog_ar.dart` *(إضافة فقط)*
   - `frontend/lib/core/localization/system_messages/system_message_catalog_en.dart` *(إضافة فقط)*
   - `frontend/lib/core/localization/api_error_text.dart` *(إضافة ثوابت `ApiErrorCode` لـ W2.4 فقط)*
2. **ملفات الباك إند الخاصة بـ W2.4 لتمرير `msg_code` / `CodedHTTPException`:**
   - `modules/bank_form4/bank_package_service.py` *(إضافة `"code": "BANK_PACKAGE_INCOMPLETE"` مع الإبقاء على `"error_code"`)*
   - `modules/cargo_insurance/service.py` *(استخدام `CodedHTTPException` في `defer_certificate`, `activate_deferred_certificate`, `resolve_insurance_fx_rate` وتعيين `msg_code="NOTIF_DEFERRED_INSURANCE_ARRIVAL"` في `notify_deferred_insurance_on_arrival`)*
   - `modules/cargo_insurance/validators.py` *(استخدام `CodedHTTPException` في `validate_certificate_transition` و422s المؤجلة إن أُدرجت)*
3. **ملفات التعريب في Flutter (مشتركة مع F1/F3):**
   - `frontend/lib/core/localization/app_localizations.dart` *(إضافة مفاتيح W2.4 فقط)*
   - `frontend/lib/core/localization/app_localizations_ar.dart` *(إضافة فقط)*
   - `frontend/lib/core/localization/app_localizations_en.dart` *(إضافة فقط)*
4. **ملفات واجهة مشتركة / خارج مجلدي `cargo_insurance` و`import_documentation`:**
   - `frontend/lib/features/notifications/widgets/notification_bell_widget.dart` *(توجيه `INSURANCE` إلى الشاشة `65`)*
   - `frontend/lib/features/vessel_tracking/screens/vessel_tracking_radar_screen.dart` *(أو `frontend/lib/features/vessel_tracking/providers/vessel_tracking_provider.dart` لإبطال `notificationsProvider` بعد `confirmArrival`)*
   - `frontend/lib/features/auth/providers/current_permissions_provider.dart` *(إضافة `canApproveBankPackageException`)*

### 5.2 ملفات غير مؤكدة الحاجة وتحتاج قرار المالك عند إصدار سطر `GO`
- `modules/import_documentation/material_exception_authority.py`: **غير مؤكد** — مشترك مع `W2.3-b` و`W2.9-OVR` و`FE-EXC`؛ إن قرر المالك ترميز رسالتي `403` و`400` فيه فيُضاف لسطر `GO`، وإلا يُترك دون تعديل (مع الإشارة إلى أن `ApiErrorText.of` يترجم `403` تلقائياً بالفعل، وأن الحوار يتحقق من طول المبرر `>= 5` محلياً).
- `frontend/lib/core/constants/api_constants.dart`: **غير مؤكد** — المسارات الحالية في `cargo_insurance_provider.dart` و`import_documentation_provider.dart` تُبنى عبر `${ApiConstants.baseUrl}/...` مباشرة؛ يُضاف لسطر `GO` فقط إذا فضّل المالك إضافة getter `bankForm4` مركزياً.
- `frontend/lib/core/localization/app_ar.arb` و`frontend/lib/core/localization/app_en.arb`: **غير مؤكد** — بالرجوع إلى Commit `FE-EXC` (`a71abd57`) لم تُلمس ملفات `.arb` وأُضيفت المفاتيح في `app_localizations*.dart` فقط؛ لم يُتحقق من وجود أداة توليد تعتمد `.arb` خارج اختبارات هذا الفرع، لذا يبقى **غير مؤكد** إن كان المالك يشترط تحديث `.arb` بالتوازي.
- `frontend/lib/core/widgets/error_details_dialog.dart`: **غير مؤكد** (يُوصى **بعدم** إضافته لـ `GO W2.4` لتجنب المساس بملكية `F1` لـ `core/widgets/`، والاكتفاء بعرض أخطاء `W2.4` عبر `ApiErrorText.of` ومكون مخصص داخل `import_documentation/`).
- `frontend/test/visual_tokens_ratchet_baseline.json`: **غير مطلوب في سطر `GO`** بشرط التزام كل ملفات المرحلة 2 الجديدة/المعدلة بصفر `Color(0x...)` / `Colors.*` / إيموجي.

*(ملاحظة ختامية لنطاق الميزات: ملفات الميزات `frontend/lib/features/cargo_insurance/**` و`frontend/lib/features/import_documentation/**` — بما فيها `material_exception_dialog.dart` — وملفات الاختبارات الجديدة `tests/unit/test_w24_insurance_and_bank_package.py` و`frontend/test/**` تقع ضمن نطاق عمل W2.4 م2 نفسه مع ضرورة تسجيل أنماطها في `CLAIMS` قبل البدء ومراعاة ملكية `B.txt` الحالية).*
