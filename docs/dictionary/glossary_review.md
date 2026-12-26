# English Dictionary & Glossary Review (`DICT-EN`)

> **المصدر:** استخراج مباشر من `frontend/lib/` (لا توجد قائمة مصطلحات جاهزة لـ Flutter في `docs/plans/`؛ المرجع المذكور `1,354` في `docs/plans/subagent_task_queue.md` (`OD-03`) و`REGISTER.md` يشير إلى `design_review/draft_2_warm_executive/v2/en/string_audit.md` الخاص بنماذج HTML التجريبية، وليس بكود Dart).
> **الملف الناتج:** [`docs/dictionary/terms_en.csv`](terms_en.csv)

---

## 1. الملخص التنفيذي وفحص `app_localizations_en.dart`

- **فحص اكتمال المفاتيح في ملفات الترجمة الحالية:**
  - `app_localizations.dart` مقابل `app_localizations_ar.dart` و`app_localizations_en.dart`: **11,198** عنصراً متطابقاً في اللغتين (**0** مفاتيح ناقصة، **0** قيم فارغة).
  - `system_message_catalog_ar.dart` مقابل `system_message_catalog_en.dart`: **657** كود رسالة متطابق بالكامل (**0** أجزاء ناقصة في الإنجليزية).
  - `app_ar.arb` مقابل `app_en.arb`: **10** مفاتيح متطابقة بالكامل (**0** مفاتيح ناقصة).
  - **ملاحظة في `app_localizations_en.dart`:** مفتاحان فقط ما زالا يحتويان حروفاً عربية وهما مُدرجان في `terms_en.csv` للمراجعة (`needs_review=yes`):
    - `poReportLanguageToggleTooltip` (`core/localization/app_localizations_en.dart:7783`): `'Switch report language (العربية / English)'`
    - `poReportSwitchLanguageBtn` (`core/localization/app_localizations_en.dart:7785`): `'العربية'`
- **نتيجة استخراج النصوص العربية الظاهرة الثابتة في `frontend/lib`:**
  - إجمالي الصفوف في `terms_en.csv` (بدون رأس الجدول): **4,022** موضعاً.
  - عدد النصوص العربية الفريدة: **3,476** نصاً فريداً (مقابل **3,476** مفتاحاً مقترحاً فريداً بدون تعارض مع المفاتيح الـ 11,198 الحالية).
  - نصوص متطابقة حرفياً مع مفاتيح موجودة مسبقاً في `app_localizations_ar.dart` / `app_localizations_en.dart`: **469** صفاً (**252** نصاً فريداً أُعيد استخدام مفتاحها وترجمتها المعتمدة).
  - تحتاج مراجعة المالك (`needs_review=yes`): **375** صفاً (**321** نصاً فريداً).
  - جاهزة بدون حاجة لمراجعة (`needs_review=no`): **3,647** صفاً (**3,155** نصاً فريداً).
- **ملاحظة تصنيفية:** تم استبعاد النصوص غير الظاهرة للمستخدم (التعليقات البرمجية، أنماط `RegExp`، مقارنات القيم التراثية `==` / `domain_enum_labels.dart` `_legacy`، كلمات البحث `keywords`، وقوائم `ai_glossary.dart`) وكذلك **4,805** موضعاً ثنائي اللغة مدمجاً (`isArabic ? '...' : '...'` / `ExportLanguage.ar` / `titleAr+titleEn`) لأن الإنجليزية موجودة بجانبها بالفعل في الكود.

---

## 2. الإحصائيات لكل `feature_folder`

| `feature_folder` | إجمالي النصوص (`total`) | الفريدة (`unique_ar`) | تحتاج مراجعة (`needs_review=yes`) | مطابقة لمفاتيح حالية (`existing_match`) |
| :--- | ---: | ---: | ---: | ---: |
| `comprehensive_report` | 475 | 449 | 7 | 47 |
| `core/services` | 360 | 321 | 5 | 47 |
| `import_files` | 319 | 203 | 40 | 84 |
| `customs_clearance` | 318 | 292 | 30 | 25 |
| `demurrage_detention` | 236 | 227 | 10 | 15 |
| `core/widgets` | 211 | 203 | 7 | 43 |
| `operational_dashboard` | 211 | 169 | 19 | 13 |
| `master_items` | 160 | 143 | 6 | 21 |
| `experience_guide` | 157 | 148 | 4 | 23 |
| `purchase_orders` | 141 | 108 | 103 | 0 |
| `customs_tariff` | 139 | 132 | 18 | 11 |
| `import_documentation` | 135 | 132 | 4 | 8 |
| `financial_approval` | 129 | 121 | 0 | 3 |
| `customs_consultation` | 105 | 99 | 9 | 27 |
| `inspection_requests` | 97 | 97 | 8 | 12 |
| `vessel_tracking` | 95 | 75 | 8 | 4 |
| `logistics_rules` | 90 | 86 | 13 | 9 |
| `smart_tasks` | 78 | 72 | 15 | 7 |
| `core/providers` | 71 | 69 | 0 | 17 |
| `legal_claims` | 68 | 62 | 10 | 6 |
| `trade_finance` | 63 | 60 | 1 | 7 |
| `broker_custody` | 52 | 52 | 3 | 6 |
| `streamlit_board` | 39 | 39 | 22 | 0 |
| `regulatory_matrix` | 36 | 36 | 6 | 8 |
| `import_requirements` | 33 | 32 | 2 | 1 |
| `production_sync` | 28 | 26 | 0 | 0 |
| `cargox` | 26 | 25 | 0 | 1 |
| `core/utils` | 23 | 23 | 5 | 3 |
| `auth` | 20 | 12 | 3 | 0 |
| `freight_quotations` | 16 | 16 | 0 | 0 |
| `shipping_scenarios` | 13 | 13 | 8 | 0 |
| `cargo_shipping` | 12 | 11 | 0 | 8 |
| `suppliers` | 9 | 3 | 0 | 8 |
| `external_service_providers` | 8 | 8 | 0 | 2 |
| `import_companies` | 6 | 6 | 2 | 1 |
| `lifecycle_board` | 6 | 6 | 0 | 0 |
| `system_observability` | 6 | 6 | 0 | 0 |
| `file_closure` | 6 | 6 | 0 | 0 |
| `financial_settlement` | 4 | 4 | 0 | 1 |
| `currencies` | 3 | 3 | 0 | 0 |
| `core/localization` | 2 | 2 | 2 | 0 |
| `container_loader` | 2 | 2 | 0 | 0 |
| `customs_clearance_quotations` | 2 | 2 | 2 | 0 |
| `home` | 2 | 2 | 0 | 0 |
| `logistics_invoices` | 2 | 2 | 2 | 0 |
| `shipment_inquiry` | 2 | 2 | 1 | 1 |
| `cargo_insurance` | 1 | 1 | 0 | 0 |
| `core/helpers` | 1 | 1 | 0 | 0 |
| `customs_declaration_46` | 1 | 1 | 0 | 0 |
| `freight_booking` | 1 | 1 | 0 | 0 |
| `main.dart` | 1 | 1 | 0 | 0 |
| `smart_checklists` | 1 | 1 | 0 | 0 |
| **الإجمالي** | **4,022** | **3,476** | **375** | **469** |

---

## 3. أهم المصطلحات والبنود المحتاجة مراجعة المالك

### أ. مصطلحات الجمارك والضرائب والشحن المصرية التخصصية

| المصطلح العربي | الملف والسطر | المفتاح المقترح | الترجمة الإنجليزية المقترحة | سبب المراجعة |
| :--- | :--- | :--- | :--- | :--- |
| `إيصال سداد جمركي أبيض (ضرائب ورسوم)` | `features/broker_custody/models/broker_custody_model.dart:56` | `brokerReceiptTypeWhiteCustoms` | `White Customs Payment Receipt (Duties & Taxes)` | مصطلح ميداني مصري (إيصال أبيض) — تأكيد اعتماده أو استبداله بمصطلح رسمي |
| `إيصال كشف ومعاينة أحمر (لجان فحص)` | `features/broker_custody/models/broker_custody_model.dart:58` | `brokerReceiptTypeRedInspection` | `Red Inspection & Examination Receipt (Inspection Committees)` | مصطلح ميداني مصري (إيصال أحمر) — تأكيد اعتماده |
| `فاتورة أتعاب التخليص الجمركي (أ.ت.ص)` | `features/broker_custody/models/broker_custody_model.dart:62` | `brokerReceiptTypeBrokerInvoice` | `Customs Brokerage Fee Invoice` | يذكر اختصار `أ.ت.ص` (ضريبة الأرباح التجارية والصناعية) ضمن مسمى الفاتورة |
| `أ.ت.ص` | `features/customs_consultation/services/customs_export_service.dart:82` | `commercialIndustrialTaxAbbr` | `CIT (1%)` | تأكيد الاختصار المعتمد بالإنجليزية: `CIT (1%)` أم `WHT (1%)` |
| `رسم الوارد: ${tariff.importFeeRate}%` | `core/services/export_delegates/tariff_export_delegate.dart:259` | `tariffWaImportFeeLine` | `• Import Fee: ${tariff.importFeeRate}%` | التمييز الدقيق بين `ضريبة الوارد` (`Import Duty`) و`رسم الوارد` (`Import Fee`) |
| `نموذج 41` / `ضريبة الخصم 1% (نموذج 41)` | `features/customs_clearance/widgets/broker_custody_settlement_dialog.dart:219` | `brokerCustodySettlementSubtitle` | `...calculate 1% withholding tax (Form 41)...` | تأكيد الصياغة الموحدة `Form 41 (1% WHT)` |
| `إقرار 46 ك.م` | `features/import_files/widgets/import_files_timeline_dialog.dart:42` | `declaration46KmRegistrationStage` | `Declaration 46 (46 KM) Registration & Matching` | تأكيد طريقة كتابة الاختصار `46 KM` مقابل `Declaration 46` |
| `تحت حصر المهمل ⛔` / `المهمل الجمركي` | `features/demurrage_detention/widgets/abandonment_radar_card.dart:41` | `underMohmalInventoryBadge` | `Under Abandoned Goods (Mohmal) ⛔` | تأكيد ترجمة "المهمل": `Abandoned Goods (Mohmal)` أم `Unclaimed Cargo` |
| `مظهر الصادر الجمركي` | `features/customs_clearance/widgets/reexport_protocol/reexport_sub_dialogs.dart:123` | `approvedOutboundManifestNoLabel` | `Approved Outbound Customs Manifest Number` | تأكيد ترجمة "مظهر الصادر" في بروتوكول إعادة التصدير |
| `الدروباك` (`ملف استرداد الرسوم`) | `features/customs_clearance/widgets/reexport_protocol_dialog.dart:135` | `reExportDrawbackUpdatedSuccess` | `Duty drawback refund file registered and updated` | تأكيد المصطلح الرسمي `Duty Drawback` |
| `العينة الثلاثية` / `التحكيم الثلاثي` | `features/customs_clearance/models/inspection_appeal_model.dart:27` | `labAppealStageTriplicate` | `Triplicate Sample (Lab Arbitration)` | مصطلح لجان التحكيم المعملية بالرقابة على الصادرات والواردات |
| `رسوم الوقوف` | `core/widgets/smart_upload_button.dart:38` | `docTypeDemurrageStorageFees` | `Demurrage / Storage Fees` | قد تعني أرضيات الميناء أو غرامة الخط الملاحي أو وقوف الشاحنة |
| `تعتيق ميناء أبوقير` | `features/customs_consultation/widgets/price_list/price_list_match_helper.dart:117` | `abuQirPortStevedoringFee` | `Abu Qir Port Stevedoring & Handling` | مصطلح ميناء دارج ("تعتيق") |
| `بياتة شاحنة 40*1` | `features/customs_consultation/widgets/price_list/price_list_match_helper.dart:115` | `overnightTruck1x40Fee` | `Overnight Truck Detention (1x40ft)` | مصطلح نقل بري دارج ("بياتة") — تأكيد `Overnight Truck Detention` |
| `سيارة جامبو` / `سيارة فرداني` | `features/customs_consultation/widgets/price_list/price_list_match_helper.dart:108-109` | `jumboTruck4TonAlexCairoRoute`, `soloTruck7TonAlexCairoRoute` | `Jumbo Truck up to 4 Tons`, `Solo Truck up to 7 Tons` | مسميات شاحنات محلية تحتاج اعتماد التسمية الإنجليزية |
| `إفراج تحت التحفظ` | `features/regulatory_matrix/models/regulatory_requirement.dart:76` | `releaseUnderReserveStatus` | `Release Under Reserve` | التوحيد مع `Under-Bond Release` المستخدمة في `DomainEnums` |
| `تحصيل مستندي ومستندات برسم التحصيل` | `features/trade_finance/models/trade_finance_model.dart:198` | `instrumentDocumentaryCollection` | `Documentary Collection (CAD / D/P / D/A)` | تأكيد توحيد صيغة التحصيل المستندي في الاعتمادات البنكية |
| `المادة 67 و 70 من قانون الجمارك 207/2020` | `features/customs_clearance/widgets/reexport_protocol_dialog.dart:214` | `reExportLegalNoticeBanner` | `Customs Law 207/2020 Art. 67 & 70: ...` | يخالف قاعدة عدم ذكر أرقام مواد قانونية في الكود/الرسائل (تحتاج مراجعة المالك) |
| `منشورات وقرارات نافذة (ر6668, ق4518, ق4547, ق9994, ر7042)` | `features/customs_tariff/services/customs_exemption_engine.dart`, `nafeza_details_dialog.dart` | `circularR6668Ref`, `decree4518PriorApprovalLine`, ... | `Circular R6668`, `Decree 4518`, ... | تأكيد صيغة الإشارة للمنشورات (`Circular R...`) والقرارات (`Decree ...`) |

### ب. أخطاء كتابية مكتشفة في النصوص العربية بالكود

| النص الحالي في الكود | الملف والسطر | الملاحظة |
| :--- | :--- | :--- |
| `المتطلبات الرقابية للبنوك الجمركية` | `features/regulatory_matrix/screens/regulatory_matrix_screen.dart:42` | خطأ مطبعي واضح: المقصود **للبنود الجمركية** وليس البنوك (وتكرر في `hs_regulatory_rule_table.dart:26,31`) |
| `أ.ن.ص (1%)` | `features/customs_tariff/services/customs_pdf_service.dart:152` | خطأ مطبعي: المقصود **أ.ت.ص (1%)** |

### ج. بيانات تجريبية / أسماء أشخاص وشركات ثابتة داخل كود الواجهة (تحتاج قرار إزالة أو توطين)

- `features/import_files/widgets/sections/timeline_matrix_section.dart:202-226`: **25** ملاحظة زمنية تجريبية ثابتة تذكر أسماء وأرقاماً حقيقية/وهمية (`Wan Hai Lines`, `SCAS`, `نبيل نصيف`, `ACID 5281534391025810014`, `39,820 USD`).
- `features/operational_dashboard/providers/operational_dashboard_provider.dart:169-170`: أسماء مخلصين افتراضيين (`الأمين للتخليص الجمركي`, `النصر للخدمات اللوجستية`).
- `features/operational_dashboard/widgets/split_pane/split_pane_models.dart:200-339` و`features/vessel_tracking/...`: أسماء مشاريع وشركات تجريبية (`مشروع التوريدات المركزي`, `مشروع أبراج العاصمة الإدارية`, `الشركة المصرية للصناعات`, `مستودع 6 أكتوبر`, `مستودع السادات`).
- `features/comprehensive_report/widgets/carrier_tracking/report_carrier_booking_and_tracking_card.dart:107`: اسم ثابت (`م. أحمد إبراهيم`).
- `features/import_requirements/widgets/form/sections/import_requirements_controllers.dart:22`: اسم ثابت (`كمال - استشاري التخليص الجمركي`).
- `features/customs_clearance_quotations/widgets/quotation_sample_texts.dart:3,16`: نماذج مقايسات كاملة بأسماء مكاتب حقيقية/تجريبية.

### د. تداخل حقول عربية داخل النصوص المركّبة (Interpolations) وتكديس اللغتين

- **حقول عربية مستدعاة داخل نص الواجهة:**
  - `core/services/export_delegates/tariff_export_delegate.dart:252,289` (`${tariff.categoryLabelArabic}`)
  - `features/demurrage_detention/widgets/deposit_ledger/deposit_ledger_card.dart:132` (`${item.containerCondition.labelAr}`)
  - `features/comprehensive_report/widgets/timeline/timeline_export_helper.dart:26` (`${m.nameAr}`)
  - `core/widgets/smart_upload_button.dart:424` (`${widget.module.arabicLabel}`)
- **تكديس عربي/إنجليزي في نص واحد (`purchase_orders`, `streamlit_board`, `customs_clearance`, `comprehensive_report`):**
  - 95+ خياراً في `features/purchase_orders/models/purchase_order_model.dart` و`po_line_item_constants.dart` مثل `'CT - Carton (كرتونة)'` و`'CN - الصين (China)'`.
  - 21 خطوة في `features/streamlit_board/widgets/streamlit_workflow_pipeline_card.dart` مثل `'Declaration 46 (إقرار 46 ك.م)'`.
  - رؤوس أعمدة مدمجة في `comprehensive_report_export_service.dart` مثل `'Stage Name / المرحلة'`.
- **تعبيرات غير قابلة للترجمة الآلية المباشرة:**
  - `features/smart_tasks/widgets/email_settings_dialog.dart:256`: `'ص'` (صباحاً `AM`؛ مع `'م'` للـ `PM`).
  - `core/widgets/app_confirm_dialog.dart:45,73,83`: لاحقة `entitySuffix` + علامة الاستفهام العربية `؟` (`${l.confirmSoftDelete}$entitySuffix؟`).
  - `core/localization/app_localizations_en.dart:7783,7785`: مفتاحا تبديل لغة تقرير أمر الشراء اللذان يحويان نصاً عربياً داخل الملف الإنجليزي.
