# جرد الموجة F — تصميم v2 (`F0-INVENTORY`)

> **Task-ID:** `F0-INVENTORY` | **الوضع:** قراءة و`grep` فقط (بدون تعديل كود أو قاعدة بيانات) | **تاريخ الجرد:** 2026-12-14  
> **النطاق:** `frontend/lib/` (**2,072** ملف Dart، **532,468+** سطر عبر `features/` و`core/` و`main.dart`) و`frontend/test/` (**605** ملف اختبار) و`tests/unit/test_naming_freeze_guard.py`.

> [!IMPORTANT]
> **حالة الموجة F في الحوكمة الحالية:** طبقاً لملف [`DECISIONS.md`](file:///F:/sorour_program/COORD/DECISIONS.md#L10) (سطر 10)، فإن **الموجة F (إعادة التصميم v2 وتنظيف ألوان `core/widgets` القديمة) مؤجلة لإصدار لاحق وممنوع لمس أي من مهامها التنفيذية** قبل صدور سطر `GO` صريح من المالك. هذه الوثيقة تمثّل جرداً تخطيطياً واستكشافياً (`F0-INVENTORY`) فقط.

---

## 1. ملخص مواصفات الموجة F (T60–T63، A7.md، owner_decisions.md)

### 1.1 تسلسل مراحل الموجة F في [`subagent_task_queue.md`](file:///F:/Sorour_Logistics/docs/plans/subagent_task_queue.md#L429-L438)
| الخطوة | المعرف | النطاق والمسؤول | شرط البدء | مقارنة بالواقع الحالي في `main` |
|:---:|:---|:---|:---|:---|
| 1 | **F0-T60** | حسم المالك للقرارات المعلقة: `OD-01` (الخطوط)، `OD-02` (الإيموجي)، `OD-03` (1,354 مصطلحاً إنجليزياً)، `OD-05` (وضع الشاشتين `>=1920px`) | قرار الانتقال لـ v2 | ما زالت معلقة؛ وتضاف إليها حسم الفجوات بين `palette_tokens.md` و`token_map_v2.md` |
| 2 | **F1-T61** | **المنسق + منفذ ثيم واحد (متتابع قبل أي شاشة):** بناء Design Tokens التكيفية في `app_theme.dart` وتنظيف `core/widgets/` | إغلاق `F0-T60` | نمى `core/widgets/` من **68** ملفاً في `A7.md` إلى **123** ملفاً حالياً، مع بقاء **259** `Color(0x)` و**659** `Colors.*` و**61** إيموجي |
| 3 | **F2-T62** | **2–3 منفذين معزولين:** بناء الشاشتين/الشاشات التجريبية الرائدة وعرضها على المالك للاعتماد | دمج `F1-T61` | مقترح القسم 4 أدناه: `ImportFilesScreen` (جدول كبير) + `NafezaAcidScreen` (نموذج) |
| 4 | **F3-T63** | **3–4 منفذين بالتوازي على دفعات الشاشات:** استبدال الألوان المباشرة والإيموجي والنصوص العربية الثابتة، والمراجعة على `1366×768` و`1920×1080` (فاتح/داكن) | اعتماد المالك لـ `F2-T62` | تقسيم **73** مجلد ميزة غير مشترك إلى 12 دفعة غير متقاطعة (القسم 5) مع عزل `home/` للمنسق |

### 1.2 نتائج الفحص المرجعي [`A7.md`](file:///F:/sorour_program/reports/A7.md) (30 نوفمبر 2026) مقابل الفحص الحالي (2026-12-14)
| المؤشر | رقم `A7.md` (نوفمبر 2026) | الفحص الحالي (2026-12-14) | التفسير الهندسي للفارق |
|:---|:---:|:---:|:---|
| إجمالي ملفات Dart في `frontend/lib` | 2,027 | **2,072** (`features`: 1,867، `core`: 204، `main.dart`: 1) | توسع ميزات Wave 1 & Wave 2A (مثل `certifications` + تفكيك ملفات) |
| مدخلات السجل الرسمي [`home_screen_registry.dart`](file:///F:/Sorour_Logistics/frontend/lib/features/home/widgets/home_screen_registry.dart) | 90 (0..89) | **91** (`0..90` بإضافة `CertificatesCenterScreen`) | أُضيف الفهرس 90 ضمن Wave 2.7 وموثّق في `test_naming_freeze_guard.py` |
| ملفات `core/widgets/` | 68 | **123** ملفاً (35,607 أسطر) | تفكيك مكونات مركزية إضافية داخل مجلدات فرعية |
| `Color(0x...)` في `core/widgets/` | 259 | **259** | لم يُنظف بعد (مؤجل للموجة F) |
| `Color(0x...)` خارج `core/theme/` | 755 (837 بالإجمالي) | **755** (`features`: 479 + `core` عدا `theme`: 276)؛ **837** شاملة `app_theme.dart` (82) | تطابق تام مع رقم الأساس؛ `core/theme` يحتوي 82 تعريف Hex |
| `Colors.*` خارج `core/theme/` | 4,289 (في `A7-04`) | **3,305** (`features`: 2,620 + `core`: 679 + `main.dart`: 6) | انخفاض ~984 نتيجة تنظيفات الموجة E في بعض الشاشات والمكونات |
| الإيموجي | 1,631 (تقدير `owner_decisions.md`) | **1,282** إيموجي تصويرياً (`features`: 566، `core/localization`: 543، `core/services`: 84، `core/widgets`: 61، `core/utils`: 28) + **152** رمزاً طباعياً (`➔ ✔ ✓ ✕ ➕ ...`) = **1,434** | فصل الرموز الهندسية/الطباعية (`➔ ✔ ✓ ✕`) عن الإيموجي الملونة (`✅ ⚠️ 📋 ⚡ ❌`) يفسر الفارق |
| تبني `displayDensityProvider` | 70 ملفاً | **47** مجلد ميزة من أصل 74 مرتبط جزئياً أو كلياً (27 مجلداً لم يربط بعد) | تقدّم الموجة E واضح، مع بقاء 27 مجلد ميزة وملفات فرعية غير مربوطة |

### 1.3 حالة قرارات المالك في [`owner_decisions.md`](file:///F:/Sorour_Logistics/design_review/draft_2_warm_executive/v2/audit/owner_decisions.md)
- **`OD-01` (الخطوط):** *معلق* — التوصية الفنية: الخيار (أ) `Segoe UI` + `Tahoma` + `Consolas` (0 MB إضافية)، وتأجيل `Cairo` + `JetBrains Mono` (~4.2 MB، OFL 1.1) لمرحلة لاحقة.
- **`OD-02` (ترحيل الإيموجي):** *معلق* — التوصية الفنية: الخيار (أ) الاستبدال المتزامن والمرحلي للإيموجي بـ Material Icons / رموز هندسية محايدة مع تحديث `app_localizations_{ar,en}.dart` واختبارات الواجهة في نفس الدفعة.
- **`OD-03` (قاموس المصطلحات الإنجليزية `[NEW-STRING]`):** *معلق* — اعتماد 1,354 مصطلحاً في `v2/en/string_audit.md` وإدراجها في `app_localizations_en.dart`.
- **`OD-04` (منطقة النقر في Ultra-Compact):** **معتمد (بموجب D3)** — تثبيت **28.0 px** لمنطقة النقر (مطابقة `density_provider.dart:91`) و16–18px للأيقونة الداخلية (ورفض 24px الموجودة في مسودات HTML).
- **`OD-05` (وضع الشاشتين Dual-Pane عند `>= 1920px`):** *معلق* — تفعيل `EnterpriseMultiPaneLayout` (`responsiveBreakpoint: 1920.0`) في شاشات دورة الحياة وملفات الشحنات.
- **`[MOCK-ONLY]`:** التأكيد على أن `cargox_simulation.html` ماكيت استكشافي فقط مرتبط وظيفياً بالشاشة رقم 34 (`OriginalDocsAndCargoXScreen`) وليس شاشة مستقلة في `kHomeScreenRegistry`.

---

## 2. الجرد الكمي التفصيلي لكل مجلد ميزة (`features/`) و`core/` والاختبارات المرشحة للكسر

> **منهجية العدّ:**
> - **الشاشات (`ش/ك`):** `ملفات *screen*/*page*` / `كلاسات *Screen/*Page` داخل المجلد (ملاحظة: شاشة واحدة قد تُسجَّل بأكثر من تبويب داخل `kHomeScreenRegistry` البالغ 91 مدخلاً).
> - **الألوان المباشرة:** عدّ جميع `Color(0x...)` و`Colors.*` في كود Dart خارج التعليقات (`//` و`/* */`).
> - **الإيموجي (4 فئات):** عدّ الإيموجي التصويرية داخل السلاسل النصية وتصنيفها حسب السياق إلى **ويدجت** (`screens/`/`widgets/`/`dialogs/`/`cards/`)، **كتالوج** (`localization/`/`models/`/`constants/`/`registry`)، **تصدير** (`*export*`/`*pdf*`/`*excel*`/`pw.`)، **بيانات** (`services/`/`providers/`/`utils/` غير التصدير). الرموز الهندسية/الطباعية (`➔ ✔ ✓ ✕ ➕ ▾ ● ↗ ↩ ⬅ ❯ ℹ️`) مُستبعدة من عمود الإيموجي وموثّقة كإجمالي منفصل (`152` في كامل `lib/`).
> - **النصوص العربية الثابتة:** عدد السلاسل النصية المحتوية على أحرف عربية داخل كود المجلد (في `features/` تمثل نصوصاً غير ممرّرة عبر `context.l10n` أو نصوصاً مخزنة في الموديلات والخدمات؛ بينما في `core/localization/` تمثل الكتالوج الرسمي للترجمة).

### 2.1 جدول الـ 74 مجلد ميزة (`frontend/lib/features/*`)

| # | مجلد الميزة (`features/`) | ملفات / أسطر | الشاشات (ملف/كلاس) | `Color(0x)` | `Colors.*` | إيموجي (ويدجت/كتالوج/تصدير/بيانات = إجمالي) | نصوص عربية ثابتة | ربط الكثافة | اختبارات مرشحة للكسر |
|:---:|:---|---:|:---:|---:|---:|:---:|---:|:---:|:---|
| 1 | `air_freight` | 4 / 776 | 1 / 1 | 0 | 0 | 0/0/0/0 = 0 | 29 | ✅ | — |
| 2 | `app_update` | 17 / 2,601 | 0 / 0 | 0 | 0 | 0/0/0/0 = 0 | 0 | ❌ | `app_update_notifier_host_test.dart` |
| 3 | `audit_logs` | 5 / 875 | 1 / 1 | 3 | 26 | 5/0/0/0 = **5** | 1 | ✅ | — |
| 4 | `auth` | 28 / 5,356 | 3 / 3 | 2 | 52 | 0/0/0/0 = 0 | 26 | ❌ | — |
| 5 | `broker_custody` | 6 / 852 | 0 / 0 | 0 | 21 | 0/0/0/0 = 0 | 52 | ❌ | — |
| 6 | `cargo_insurance` | 17 / 4,058 | 1 / 1 | 0 | 2 | 2/0/0/0 = **2** | 38 | ✅ | — |
| 7 | `cargo_shipping` | 32 / 7,138 | 1 / 1 | 0 | 3 | 0/0/0/0 = 0 | 14 | ❌ | — |
| 8 | `cargox` | 40 / 10,234 | 1 / 1 | 18 | 129 | 0/2/0/0 = **2** | 135 | ✅ | `e4_t1_cargox_customs_responsive_density_test.dart`, `cargox_hub_test.dart` |
| 9 | `cbm_calculator` | 34 / 8,262 | 2 / 1 | 0 | 21 | 0/0/0/0 = 0 | 77 | ❌ | `cbm_calculator_localization_test.dart`, `responsive_and_clone_screen3_test.dart` |
| 10 | `certifications` | 4 / 905 | 1 / 1 | 0 | 0 | 0/0/0/0 = 0 | 0 | ❌ | — |
| 11 | `comprehensive_report` | 64 / 12,081 | 2 / 1 | 87 | 239 | 12/0/9/0 = **21** | 584 | ✅ | — |
| 12 | `container_loader` | 4 / 815 | 0 / 0 | 9 | 6 | 6/0/0/0 = **6** | 28 | ❌ | `visual_container_load_planner_dialog_test.dart` |
| 13 | `container_tracking` | 5 / 1,229 | 1 / 1 | 0 | 0 | 0/0/0/0 = 0 | 0 | ✅ | `e1_screens_80_83_test.dart` |
| 14 | `currencies` | 9 / 2,753 | 1 / 1 | 0 | 18 | 0/0/0/0 = 0 | 6 | ✅ | `e4_t2_finance_consultation_responsive_test.dart`, `responsive_and_clone_screen8_test.dart` |
| 15 | `custody_release` | 7 / 1,307 | 1 / 1 | 5 | 16 | 14/0/0/0 = **14** | 60 | ❌ | — |
| 16 | `customs_clearance` | 81 / 20,582 | 2 / 1 | 4 | 72 | 7/5/0/0 = **12** | 427 | ✅ | `e4_t1_cargox_customs_responsive_density_test.dart`, `phase6_draft_reviews_and_compliance_test.dart` |
| 17 | `customs_clearance_quotations` | 20 / 4,130 | 1 / 1 | 0 | 2 | 0/0/4/0 = **4** | 5 | ✅ | — |
| 18 | `customs_consultation` | 92 / 23,705 | 1 / 1 | 0 | 2 | 22/0/12/0 = **34** | 554 | ✅ | `customs_consultation_localization_test.dart`, `e4_t2_finance_consultation_responsive_test.dart` |
| 19 | `customs_declaration_46` | 4 / 885 | 1 / 1 | 0 | 1 | 0/0/0/0 = 0 | 30 | ✅ | — |
| 20 | `customs_regimes` | 5 / 1,071 | 1 / 1 | 0 | 1 | 0/0/0/0 = 0 | 0 | ✅ | `e1_screens_80_83_test.dart` |
| 21 | `customs_tariff` | 42 / 10,854 | 2 / 2 | 13 | 223 | 23/0/3/1 = **27** | 358 | ✅ | `duty_calculator_cif_alignment_test.dart` |
| 22 | `demurrage_detention` | 53 / 12,716 | 1 / 1 | 0 | 37 | 18/2/0/0 = **20** | 310 | ✅ | `simulator_and_ancillary_test.dart` |
| 23 | `deposits_recovery` | 5 / 1,184 | 1 / 1 | 0 | 0 | 0/0/0/0 = 0 | 0 | ✅ | `e2_screens_84_87_test.dart` |
| 24 | `dynamic_reporting` | 10 / 2,524 | 1 / 1 | 0 | 12 | 0/0/0/0 = 0 | 23 | ❌ | — |
| 25 | `expense_catalog` | 6 / 1,162 | 1 / 1 | 7 | 13 | 0/0/0/0 = 0 | 41 | ❌ | — |
| 26 | `experience_guide` | 20 / 4,735 | 0 / 0 | 16 | 88 | 3/0/0/0 = **3** | 197 | ❌ | — |
| 27 | `external_service_providers` | 30 / 6,519 | 1 / 1 | 21 | 115 | 15/0/0/0 = **15** | 36 | ✅ | `master_data_details_and_export_test.dart` |
| 28 | `file_closure` | 18 / 3,296 | 3 / 1 | 0 | 0 | 0/0/0/0 = 0 | 6 | ✅ | — |
| 29 | `financial_approval` | 89 / 21,138 | 2 / 2 | 0 | 1 | 2/0/0/0 = **2** | 144 | ✅ | `swift_smart_reconcile_guard_test.dart`, `e4_t2_finance_consultation_responsive_test.dart` |
| 30 | `financial_settlement` | 43 / 9,911 | 2 / 2 | 1 | 3 | 0/0/0/0 = 0 | 30 | ✅ | `e4_t2_finance_consultation_responsive_test.dart` |
| 31 | `formal_letters` | 6 / 888 | 1 / 1 | 7 | 5 | 0/0/0/0 = 0 | 31 | ❌ | — |
| 32 | `freight_booking` | 57 / 10,459 | 1 / 1 | 2 | 0 | 0/0/0/0 = 0 | 134 | ✅ | — |
| 33 | `freight_quotations` | 29 / 6,515 | 2 / 2 | 0 | 125 | 105/0/0/0 = **105** | 277 | ✅ | `freight_quotations_extractor_test.dart`, `inquiries_hub_navigation_test.dart`, `freight_rfq_test.dart` (+1) |
| 34 | `home` | 8 / 1,933 | 2 / 1 | 10 | 77 | 0/0/0/0 = 0 | 110 | ✅ | `home_shell_rtl_test.dart`, `home_update_mount_test.dart`, `inquiries_hub_navigation_test.dart` (+1) |
| 35 | `import_companies` | 21 / 4,399 | 1 / 1 | 0 | 0 | 0/0/0/0 = 0 | 100 | ✅ | `master_data_details_and_export_test.dart` |
| 36 | `import_documentation` | 240 / 65,840 | 13 / 13 | 0 | 14 | 20/0/0/0 = **20** | 389 | ✅ | `extraction_match_status_chip_test.dart`, `invoice_bl_match_sessions_test.dart`, `visual_draft_coo_and_inspection_test.dart` (+2) |
| 37 | `import_files` | 81 / 19,756 | 1 / 1 | 75 | 430 | 80/0/0/0 = **80** | 840 | ✅ | `booking_tracking_components_test.dart`, `import_files_tracking_columns_test.dart` |
| 38 | `import_requirements` | 42 / 9,302 | 1 / 1 | 0 | 2 | 0/0/0/0 = 0 | 42 | ❌ | `import_requirements_screen_test.dart` |
| 39 | `incoterms` | 8 / 2,261 | 1 / 1 | 1 | 15 | 2/0/0/0 = **2** | 1 | ✅ | — |
| 40 | `inland_transport` | 8 / 1,972 | 0 / 0 | 0 | 0 | 0/0/0/0 = 0 | 0 | ❌ | — |
| 41 | `inspection_requests` | 9 / 1,881 | 1 / 1 | 0 | 0 | 0/0/0/0 = 0 | 104 | ❌ | — |
| 42 | `legal_claims` | 5 / 892 | 0 / 0 | 0 | 4 | 0/0/0/0 = 0 | 72 | ❌ | — |
| 43 | `lifecycle_board` | 51 / 10,383 | 2 / 2 | 52 | 59 | 0/0/0/0 = 0 | 71 | ✅ | `lifecycle_compact_matrix_test.dart`, `e4_t4_po_shipping_lifecycle_responsive_density_test.dart` |
| 44 | `logistics_exceptions` | 5 / 1,425 | 1 / 1 | 0 | 0 | 0/0/0/0 = 0 | 0 | ✅ | `e2_screens_84_87_test.dart` |
| 45 | `logistics_invoices` | 21 / 5,192 | 2 / 1 | 34 | 78 | 10/0/0/0 = **10** | 167 | ✅ | — |
| 46 | `logistics_rules` | 8 / 1,307 | 1 / 1 | 0 | 0 | 0/0/0/0 = 0 | 90 | ✅ | `logistics_rules_test.dart` |
| 47 | `master_items` | 34 / 6,481 | 2 / 2 | 17 | 0 | 2/0/6/0 = **8** | 297 | ✅ | `master_items_screen_widget_test.dart` |
| 48 | `multimodal_freight` | 5 / 1,067 | 1 / 1 | 0 | 0 | 0/0/0/0 = 0 | 0 | ✅ | `e1_screens_80_83_test.dart` |
| 49 | `notifications` | 3 / 625 | 0 / 0 | 1 | 21 | 0/0/0/0 = 0 | 18 | ❌ | — |
| 50 | `operational_dashboard` | 64 / 12,616 | 1 / 1 | 8 | 87 | 2/0/3/0 = **5** | 469 | ✅ | `operational_dashboard_cards_test.dart`, `operational_dashboard_export_service_test.dart`, `responsive_and_rtl_screen0_test.dart` (+1) |
| 51 | `production_sync` | 19 / 4,598 | 1 / 1 | 16 | 111 | 14/0/0/22 = **36** | 46 | ❌ | — |
| 52 | `projects` | 16 / 3,128 | 1 / 1 | 7 | 52 | 1/0/0/0 = **1** | 23 | ✅ | — |
| 53 | `pulse` | 3 / 497 | 1 / 1 | 0 | 0 | 0/0/0/0 = 0 | 19 | ✅ | `live_pulse_badge_test.dart` |
| 54 | `purchase_orders` | 100 / 20,096 | 1 / 1 | 0 | 7 | 49/0/0/0 = **49** | 338 | ✅ | `e4_t4_po_shipping_lifecycle_responsive_density_test.dart`, `po_balance_and_radar_localization_test.dart` |
| 55 | `recalculation` | 2 / 315 | 0 / 0 | 0 | 0 | 0/0/0/0 = 0 | 0 | ❌ | — |
| 56 | `regulatory_matrix` | 5 / 453 | 1 / 1 | 0 | 8 | 0/0/0/0 = 0 | 36 | ❌ | — |
| 57 | `shipment_inquiry` | 12 / 3,330 | 2 / 1 | 1 | 72 | 0/0/3/0 = **3** | 8 | ❌ | — |
| 58 | `shipment_updates` | 11 / 2,501 | 1 / 1 | 0 | 0 | 0/0/0/0 = 0 | 3 | ✅ | — |
| 59 | `shipping_scenarios` | 33 / 8,625 | 1 / 1 | 0 | 5 | 42/0/0/0 = **42** | 91 | ✅ | `shipping_scenarios_localization_test.dart`, `e4_t4_po_shipping_lifecycle_responsive_density_test.dart` |
| 60 | `simulation` | 4 / 1,304 | 0 / 0 | 0 | 30 | 2/0/0/0 = **2** | 6 | ❌ | — |
| 61 | `smart_checklists` | 4 / 1,176 | 0 / 0 | 7 | 100 | 18/0/0/0 = **18** | 44 | ❌ | `smart_checklist_widget_test.dart` |
| 62 | `smart_document_upload` | 6 / 1,001 | 1 / 1 | 6 | 18 | 0/0/0/0 = 0 | 26 | ❌ | — |
| 63 | `smart_tasks` | 22 / 5,030 | 1 / 1 | 20 | 61 | 1/0/10/0 = **11** | 93 | ✅ | `shipment_task_formatter_test.dart` |
| 64 | `split_shipments` | 6 / 1,097 | 1 / 1 | 0 | 0 | 0/0/0/0 = 0 | 0 | ✅ | `e1_screens_80_83_test.dart` |
| 65 | `streamlit_board` | 3 / 525 | 1 / 1 | 2 | 21 | 0/0/0/0 = 0 | 45 | ❌ | — |
| 66 | `suppliers` | 29 / 6,208 | 1 / 1 | 0 | 1 | 5/0/0/0 = **5** | 75 | ✅ | `master_data_details_and_export_test.dart` |
| 67 | `system_observability` | 10 / 2,000 | 1 / 1 | 1 | 44 | 0/0/0/0 = 0 | 78 | ❌ | — |
| 68 | `system_parameters` | 4 / 603 | 0 / 0 | 6 | 6 | 0/0/0/0 = 0 | 16 | ❌ | — |
| 69 | `trade_agreements` | 6 / 1,253 | 1 / 1 | 0 | 0 | 0/0/0/0 = 0 | 0 | ✅ | `e2_screens_84_87_test.dart` |
| 70 | `trade_finance` | 6 / 1,058 | 1 / 1 | 0 | 25 | 0/0/0/0 = 0 | 67 | ✅ | — |
| 71 | `transport_locations` | 6 / 1,103 | 1 / 1 | 0 | 14 | 0/0/0/0 = 0 | 1 | ✅ | — |
| 72 | `vendor_quality` | 10 / 2,343 | 1 / 1 | 0 | 0 | 0/0/0/0 = 0 | 3 | ✅ | `e2_screens_84_87_test.dart` |
| 73 | `vessel_tracking` | 23 / 5,247 | 1 / 1 | 20 | 25 | 1/0/0/0 = **1** | 235 | ✅ | — |
| 74 | `warehouse_receiving` | 28 / 7,532 | 4 / 4 | 0 | 0 | 1/0/0/0 = **1** | 48 | ✅ | — |
| — | **الإجمالي (`74` مجلد ميزة)** | **1,867 / 429,871** | **94 / 86** | **479** | **2,620** | **484/9/50/23 = 566** | **7,724** | **47/74** | انظر 2.3 |

### 2.2 ملخص مجلدات النواة (`frontend/lib/core/*`) و`main.dart`

| المجلد (`core/*` / الجذر) | ملفات / أسطر | `Color(0x)` | `Colors.*` | إيموجي (ويدجت/كتالوج/تصدير/بيانات = إجمالي) | رموز طباعية (`➔✔✕`) | نصوص عربية في السلاسل | ملاحظة المواءمة |
|:---|---:|---:|---:|:---:|---:|---:|:---|
| `core/constants` | 2 / 193 | 0 | 0 | 0/0/0/0 = 0 | 0 | 0 | — |
| `core/export` | 4 / 1,305 | 11 | 4 | 0/0/0/0 = 0 | 0 | 160 | — |
| `core/helpers` | 3 / 570 | 0 | 4 | 0/0/0/0 = 0 | 0 | 9 | — |
| `core/localization` | 12 / 46,913 | 0 | 0 | 0/517/26/0 = **543** | 73 | 12,665 | ملفات الترجمة المولدة (`app_localizations_{ar,en}.dart`: 271+272 إيموجي؛ `.arb` و`system_message_catalog`: 0) |
| `core/models` | 3 / 373 | 0 | 0 | 0/0/0/0 = 0 | 0 | 0 | — |
| `core/network` | 4 / 365 | 0 | 0 | 0/0/0/0 = 0 | 0 | 0 | — |
| `core/performance` | 4 / 413 | 0 | 0 | 0/0/0/0 = 0 | 0 | 0 | — |
| `core/providers` | 4 / 1,628 | 0 | 0 | 0/0/0/0 = 0 | 0 | 130 | — |
| `core/services` | 35 / 12,081 | 6 | 12 | 0/0/80/4 = **84** | 2 | 1,270 | — |
| `core/theme` | 3 / 994 | 82 | 4 | 0/0/0/0 = 0 | 0 | 3 | تعريف الثيم (الهدف الأساسي في F1) |
| `core/utils` | 7 / 2,155 | 0 | 0 | 0/0/0/28 = **28** | 0 | 154 | — |
| `core/widgets` | 123 / 35,607 | 259 | 659 | 61/0/0/0 = **61** | 7 | 728 | 123 ملف مكون مشترك — أولوية F1 |
| `main.dart` (الجذر) | 1 / — | 0 | 6 | 0/0/0/0 = 0 | 0 | 1 | تهيئة النافذة والسمة |
| **إجمالي `core/` + `main.dart`** | **205 / 102,597+** | **358** | **689** | **61/517/106/32 = 716** | **82** | **15,120** | (276 Hex و685 `Colors.*` خارج `core/theme`) |

### 2.3 الاختبارات المرشحة للكسر في الموجة F (`frontend/test/` و`tests/unit/`)

من أصل **605** ملف اختبار في `frontend/test/`، تم رصد **73** ملفاً مرشحاً للكسر أو المراجعة عند تطبيق v2 (**66** منها عالية الاحتمال لوجود تأكيدات مباشرة على الألوان/الإيموجي/ثوابت `AppTheme` أو كثافة `DisplayDensityMode`، و**7** متوسطة الاحتمال لتأكيدات الهندسة/الأبعاد)، إضافةً إلى حراس المستودع:

| فئة الاختبار المعرض للكسر | العدد | أمثلة حاسمة (ملف + سبب الكسر المباشر) | الإجراء الوقائي في F1/F3 |
|:---|:---:|:---|:---|
| **1. اختبارات ثوابت `AppTheme` والألوان المباشرة** | 15 | `theme_test.dart` (يفحص `AppTheme.cobalt`, `cloudWhite`, `charcoal`, `darkScaffoldBackground`, `Colors.white` في `cardDecorationOf`)؛ `quotation_validation_layer_test.dart` (`AppTheme.emerald` + 2 Hex + 2 `Colors.*`)؛ `entity_details_dialog_test.dart` (`AppTheme.orange`, `orangeLight`)؛ `extraction_match_status_chip_test.dart` (`orange`, `emerald`, `crimson`, `charcoal`)؛ `swift_smart_reconcile_guard_test.dart` (`AppTheme.orange`, `wcagOrange`)؛ `responsive_and_rtl_screen0_test.dart` (`darkCardBackground`, `darkElevatedSurface`, `darkHyperlink`)؛ `responsive_and_clone_screen{4,6,7,8,9,10,11}_test.dart`؛ `logistics_rules_test.dart` (`BorderRadius`, `emerald`, `crimson`) | تحديث توقعات `theme_test.dart` في F1 بالتوازي مع `app_theme.dart`؛ عدم حذف أسماء الثوابت المرجعية دون تحديث مستهلكيها في الاختبارات (أو إبقاء aliases مؤقتة مع تحديث الاختبارات) |
| **2. اختبارات تعتمد على الإيموجي في `find.text` / `expect`** | 26 | `shipment_task_formatter_test.dart` (**25** إيموجي)؛ `system_live_clock_test.dart` (**18** إيموجي)؛ `master_data_details_and_export_test.dart` (**13** إيموجي)؛ `ai_bilingual_assistant_test.dart` (**6** إيموجي)؛ `freight_quotations_extractor_test.dart` (**5** إيموجي)؛ `customs_consultation_localization_test.dart` (**4**)؛ `po_balance_and_radar_localization_test.dart` (**4**)؛ `smart_checklist_widget_test.dart` (**4**)؛ `operational_dashboard_export_service_test.dart` (**4**)؛ `invoice_bl_match_sessions_test.dart` (**3**)؛ `import_requirements_screen_test.dart` (**3**)؛ `visual_draft_coo_and_inspection_test.dart` (**3**)؛ `ai_assistant_localization_test.dart` (**4**)؛ `core/strict_ui_standards_compliance_test.dart` (**1** في عنوان `group`) | تنفيذ `OD-02` الخيار (أ): تحديث النص المتوقع في الاختبار في نفس الدفعة التي تزيل الإيموجي من الكود/التعريب |
| **3. اختبارات أبعاد وهندسة والكثافة (`DisplayDensityMode` / `getSize` / `getRect`)** | 18 | `core_metric_card_app_button_overflow_test.dart` (`density` + `getSize` + `Colors.*`)؛ `metric_strip_short_label_test.dart` (`density` + 8 `Colors.*`)؛ `unified_top_bar_and_density_test.dart` (`tableRowHeight`, 13 `density`)؛ `density_typography_scale_test.dart` (`clampFontSize`, 26 `density`)؛ `e1_screens_80_83_test.dart` (`tableRowHeight`, 25 `density`)؛ `e2_screens_84_87_test.dart` (`headerHeight`, `rowHeight`, `tableRowHeight`, 27 `density`)؛ `e4_t1_cargox_customs_responsive_density_test.dart` (39 `density`)؛ `e4_t2_finance_consultation_responsive_test.dart` (34 `density`)؛ `e4_t4_po_shipping_lifecycle_responsive_density_test.dart` (19 `density`)؛ `dedicated_stage_scaffold_test.dart`؛ `system_basic_settings_test.dart`؛ `enterprise_data_table_test.dart`؛ `enterprise_data_table_sticky_header_test.dart`؛ `e3_t51_dialogs_test.dart` | عدم تغيير قيم `density_provider.dart` التعاقدية بدون مراجعة وتحديث الاختبارات التي تؤكد على `tableRowHeight`/`headerHeight`/`buttonHeight` (ملاحظة: `buttonHeight = 28.0` في `ultraCompact` معتمد فعلياً في `OD-04`؛ أما تخفيض `headerHeight` أو `buttonHeight` إلى 24px سيكسر هذه الاختبارات) |
| **4. حراس المستودع الدائمون (CI & Freeze Guards)** | 4 | [`tests/unit/test_naming_freeze_guard.py`](file:///F:/Sorour_Logistics/tests/unit/test_naming_freeze_guard.py) (يفحص regex حرفي على `kHomeScreenRegistry` و`_buildMenuItem(...)` في `home_sidebar_nav_list.dart` والـ 6 مراحل المجمّدة)؛ [`rtl_directional_guard_test.dart`](file:///F:/Sorour_Logistics/frontend/test/rtl_directional_guard_test.dart) (يفحص `rtl_directional_baseline.json`: أي تقليص في الهوامش الفيزيائية يُلزم بتحديث ملف الأساس وإلا يفشل!)؛ [`strict_ui_standards_compliance_test.dart`](file:///F:/Sorour_Logistics/frontend/test/core/strict_ui_standards_compliance_test.dart) (حظر `DropdownButtonFormField` و`Clipboard.setData` وتكديس اللغات في `app_localizations_ar.dart`)؛ `inquiries_hub_navigation_test.dart` (مطابقة نصوص عربية/إنجليزية حرفية) | تحديث `rtl_directional_baseline.json` عبر المنسق عند إزالة أي API فيزيائي؛ الحفاظ على صيغة `_buildMenuItem` وأسماء المراحل المجمّدة الـ 6؛ عدم استخدام تكديس اللغات أثناء استخراج النصوص العربية |

---

## 3. لوحة `AppTheme` الفعلية مقابل لوحة v2 في المواصفات وأوجه الاختلاف

### 3.1 اللوحة الفعلية في [`app_theme.dart`](file:///F:/Sorour_Logistics/frontend/lib/core/theme/app_theme.dart) والوضع الحالي
- **ألوان العلامة (`app_theme.dart:42-49`):** `sorourNavy` (`#0F386A`)، `sorourDeepBlue` (`#074E8C`)، `sorourCobalt` (`#0B68A6`)، `sorourSky` (`#077DBE`)، `sorourIceBlue` (`#88B6D2`)، `sorourWatermarkTint` (`#3A5A80`)، `sorourSurfaceTint` (`#F0F5FA`).
- **اللوحة المسطحة الحالية (`app_theme.dart:51-59`):** `charcoal` (`#2C3E50`)، `cobalt` (`#3498DB`)، `emerald` (`#27AE60`)، `orange` (`#E67E22`)، `crimson` (`#C0392B`)، `cloudWhite` (`#ECF0F1`)، `transitPurple` (`#6366F1`).
- **أكسنتات WCAG (`app_theme.dart:94-98`):** `wcagEmerald` (`#1E8449`)، `wcagCobalt` (`#2563EB`)، `wcagCrimson` (`#C0392B`)، `wcagOrange` (`#B45309`).
- **السطوح والحدود النهارية (`app_theme.dart:117-129`):** `surface` (`#FFFFFF`)، `surfaceAlt` (`#F7F9FB`)، `border` (`#E2E8F0`)، `borderStrong` (`#CBD5E1`)، `textPrimary` (`charcoal` `#2C3E50`)، `textCaption` (`#64748B`)، و`scaffoldBackgroundColor` في `lightTheme` = `cloudWhite` (`#ECF0F1`).
- **الوضع الداكن الحالي (`app_theme.dart:81-92`):** `darkScaffoldBackground` (`#182029`)، `darkSurface` (`#242E3D`)، `darkCardBackground` (`#253140`)، `darkElevatedSurface` (`#2C3E50`)، `darkBorder` (`#334155`)، `darkBorderLight` (`#3E4E63`)، `darkInputBackground` (`#1E2631`)، `darkTextPrimary` (`#ECF0F1`)، `darkTextSecondary` (`#94A3B8`)، `darkTextMuted` (`#8DA2BA`)، `darkHyperlink` (`#38BDF8`).
- **الزوايا والظلال (`app_theme.dart:147-164`):** `radiusSm=6.0`، `radiusMd=8.0`، `radiusLg=12.0`، `radiusXl=16.0`؛ `shadowSoft` (طبقتا ظل بـ blur 12 و2)، `shadowFloating` (blur 24 و4)، `dialogTheme.elevation=12`، `popupMenuTheme.elevation=8`، `snackBarTheme.elevation=6`.
- **نقاط الانكسار (`app_theme.dart:5-12`):** `desktopBreakpoint=1200`، `tabletBreakpoint=768`، `breakpointXl=1600` (ولا توجد `1920.0` أو `2560.0`).

### 3.2 جدول المقارنة والاختلافات بين `app_theme.dart` ومواصفات v2 ([`palette_tokens.md`](file:///F:/Sorour_Logistics/design_review/draft_2_warm_executive/v2/palette_tokens.md) و[`token_map_v2.md`](file:///F:/Sorour_Logistics/design_review/draft_2_warm_executive/v2/token_map_v2.md))

| العنصر / الرمز الدلالي | القيمة الفعلية في `app_theme.dart` | القيمة في `palette_tokens.md` (v2) | القيمة في `token_map_v2.md` (v2) | حالة الاختلاف / التعارض المطلوب حسمه في F1 |
|:---|:---:|:---:|:---:|:---|
| **اللون الأساسي / الكحلي المرجعي** | `charcoal = #2C3E50`<br>`sorourNavy = #0F386A` | `navyBase = #0A192F`<br>`navySoft = #1E293B` | `deepHarborNavy = #0A192F`<br>`harborNavySec = #0F223D` | **اختلاف جذري + اختلاف تسمية:** استبدال `#2C3E50`/`#0F386A` بـ `#0A192F`؛ وتوحيد اسم الثانوي (`#1E293B` vs `#0F223D`) |
| **خلفية التطبيق النهارية (`scaffold`)** | `cloudWhite = #ECF0F1` | `sandGround = #FBF9F5` | `sandPaperGround = #FBF9F5` | **اختلاف جذري:** الانتقال من الرمادي البارد `#ECF0F1` إلى الرملي الدافئ `#FBF9F5` |
| **سطح البطاقات والصفوف (`surface`)** | `surface = #FFFFFF` | `cardSurface = #FFFFFF` | `paperWhite = #FAFCFA` | **تضارب داخلي بين وثائق v2:** `#FFFFFF` أم `#FAFCFA` |
| **سطح الصفوف المتبادلة / الترويسة** | `surfaceAlt = #F7F9FB` | `ledgerTint = #F3EFE6` | `ledgerTint = #F4F8F5` | **اختلاف + تضارب داخلي في v2:** `#F7F9FB` في الكود مقابل `#F3EFE6` (بيج دافئ) vs `#F4F8F5` (أخضر مائل للرمادي) |
| **الحدود الشبكية (`border` / `borderStrong`)** | `border = #E2E8F0`<br>`borderStrong = #CBD5E1` | `borderLight = #CBD5E1`<br>`borderHeavy = #94A3B8` | `slateBorder = #CBD5E1`<br>`slateBorderHeavy = #94A3B8` | **ترقية درجة الحدود:** `#E2E8F0` يصبح `#CBD5E1`، والحد المركّز يصبح `#94A3B8` |
| **الأزرق التفاعلي (`cobalt` / `primary`)** | `cobalt = #3498DB` (تباين ضعيف على أبيض)<br>`wcagCobalt = #2563EB` | `signalInfo = #1D4ED8` | `cobalt = #1D4ED8` | **توحيد وإصلاح WCAG:** `#3498DB` لا يجتاز WCAG AA للنصوص؛ التحول إلى `#1D4ED8` |
| **الأخضر (`emerald`)** | `emerald = #27AE60`<br>`wcagEmerald = #1E8449` | `signalApproved = #047857` | `emerald = #047857` | ترقية من `#27AE60`/`#1E8449` إلى `#047857` |
| **البرتقالي / الكهرمان (`orange` / `alert`)** | `orange = #E67E22` (مستعمل عام)<br>`wcagOrange = #B45309` | `signalAlert = #B45309`<br>`signalAlertAlt = #C2410C` *(معزول للتحذيرات فقط)* | `alertAmber = #B45309`<br>`alertAmberDeep = #C2410C` *(حذف `#E67E22`)* | **اختلاف حرج:** إزالة `#E67E22` تماماً وعزل `#B45309`/`#C2410C` لحالات التحذير الـ 4 فقط |
| **الأحمر (`crimson`)** | `crimson = #C0392B` | `signalDanger = #B91C1C` | `crimson = #B91C1C` | ترقية طفيفة إلى `#B91C1C` + إضافة خلفية زر خطر `#FEF2F2` |
| **الوضع الداكن — الخلفية والسطوح** | `#182029` / `#242E3D` / `#253140` | `#07101E` / `#0C1A2E` / `#13233A` | `#07101E` / `#0C1A2E` / `#162438` | **اختلاف جذري + تضارب طفيف في v2:** التحول من Slate رمادي إلى Archival Navy الداكن؛ وتوحيد `#13233A`/`#1A2F4C` vs `#162438` |
| **الوضع الداكن — الحدود والنصوص** | `#334155` / `#ECF0F1` / `#38BDF8` | `#1F3554` / `#F8FAFC` / `#60A5FA` | `#1E3A5F` / `#F1F5F9` / `#60A5FA` | **تضارب داخلي في v2:** `#1F3554` vs `#1E3A5F` للحدود، و`#F8FAFC` vs `#F1F5F9` للنص الأساسي |
| **الوضع الداكن — ألوان الإشارة** | `emerald #27AE60`, `orange #E67E22`, `crimson #E5655A`, `cobalt #3498DB` | `#34D399` / `#FB923C` / `#F87171` / `#60A5FA` | `#34D399` / `#FB923C` / `#F87171` / `#60A5FA` | متطابق بين وثيقتي v2 ومختلف كلياً عن `severityColor(dark: true)` في `app_theme.dart:182-193` |
| **الزوايا (`radius*`) والظلال (`shadow*`)** | `6 / 8 / 12 / 16 px` + `shadowSoft` + `shadowFloating` + `elevation: 6..12` | `0.0..2.0 px` + `elevationZero = 0.0` | `2.0 px` لجميع `radiusSm..Xl` + `shadowSoft = []`, `shadowFloating = []` | **اختلاف معماري:** إزالة كل الظلال وتقليص الزوايا إلى `0–2px` |
| **أبعاد زر `ultraCompact`** | `density_provider.dart:91`: **`28.0 px`** | `24.0 px` (في `palette_tokens.md:212`) | `28.0 px` (في الجدول §9) مقابل `24.0 px` (في §4.1 و§10.2) | **محسوم بـ `OD-04`:** المعتمد هو **`28.0 px`** لمنطقة النقر (كما في `density_provider.dart`) لا `24px` |
| **نقطة الانكسار العريضة (`>=1920px`)** | غير موجودة (أقصى حد `breakpointXl = 1600`) | غير مذكورة في `palette_tokens.md` | `breakpointWide = 1920.0`, `breakpointUltrawide = 2560.0` | إضافة مشروطة بقرار `OD-05` |

> **ملاحظة خاصة بالتنفيذ في `F1-T61`:** قبل كتابة سطر واحد في `app_theme.dart`، يلزم توحيد القيم المتضاربة بين `palette_tokens.md` و`token_map_v2.md` (تحديداً: `cardSurface` `#FFFFFF` vs `#FAFCFA`، `ledgerTint` `#F3EFE6` vs `#F4F8F5`، ودرجات `darkCard`/`darkBorder`/`darkTextPrimary`) واعتماد `buttonHeight = 28.0px` طبقاً لـ `OD-04`.

---

## 4. الشاشتان التجريبيتان المقترحتان لـ `F2-T62` (جدول كبير + نموذج عليهما استخدام فعلي)

| النوع | الشاشة المقترحة | المسار والفهرس في السجل | لماذا هما الأنسب للتجربة؟ (أدلة الاستخدام والتغطية) |
|:---:|:---|:---|:---|
| **1. جدول كبير** | **`ImportFilesScreen`** *(ملفات الشحنات الاستيرادية)* | [`import_files_screen.dart`](file:///F:/Sorour_Logistics/frontend/lib/features/import_files/screens/import_files_screen.dart) (388 سطراً) + [`import_files_table_columns.dart`](file:///F:/Sorour_Logistics/frontend/lib/features/import_files/widgets/sections/import_files_table_columns.dart) — **الفهرس `1`** في `kHomeScreenRegistry` | 1. **أعلى شاشة استخداماً فعلياً:** السجل التشغيلي الرئيسي لجميع الشحنات، ومرتبط بها **36 ميزة** أخرى في النظام.<br>2. **جدول مؤسسي كبير:** يحتوي `EnterpriseDataTable` على **15 عموداً** مع `PagedDataTable`، شريط أدوات مدمج، شريط مؤشرات، وحوارات تفاصيل/إضافة/استنساخ.<br>3. **أكبر تركيز ديون بصرية:** المجلد `import_files/` يضم **75** `Color(0x)` و**430** `Colors.*` و**80** إيموجي و**840** نصاً عربياً ثابتاً.<br>4. **اختبار مباشر لفرضيات v2:** تقيس ارتفاع صف `34px`، ميزانية الهيدر `<=72px` على `1366×768`، وتخطيط Dual-Pane على `1920×1080` (`OD-05`) — ومطابقة أيضاً لاقتراح `token_map_v2.md §12`. |
| **2. نموذج تشغيلي** | **`NafezaAcidScreen`** *(محور نافذة وACID — تبويب تسجيل ACID)* | [`nafeza_acid_screen.dart`](file:///F:/Sorour_Logistics/frontend/lib/features/import_documentation/screens/nafeza_acid_screen.dart) (352 سطراً) + [`nafeza_acid_registration_tab.dart`](file:///F:/Sorour_Logistics/frontend/lib/features/import_documentation/widgets/nafeza_acid_registration_tab.dart) — **الفهارس `11..15`** في `kHomeScreenRegistry` | 1. **استخدام يومي إلزامي:** كل شحنة استيرادية لمصر تمر عبر نموذج تسجيل ACID (المستورد، المصدّر/CargoX ID، الفاتورة المبدئية، الموانئ، المستخلص، وإشعارات الإرسال).<br>2. **نموذج مركّب غني:** `VerticalStageScaffold` بـ 5 تبويبات + `Form` + `CustomTextField` + `SearchableDropdownField` + `AppDatePickerField` + أشرطة تتبع `ACID` + استنساخ وParser.<br>3. **فجوة حقيقية للتحقق:** غير مربوطة بعد بـ `displayDensityProvider` داخل الشاشة وتحتوي على مزيج نصوص وأيقونات، فاختبارها في `F2` يثبت كفاءة `InputDecorationTheme` و`AppButton` وحقول الإدخال على `1366×768` و`1024×600` في الوضعين الفاتح والداكن. |

> [!WARNING]
> **بدائل مستبعدة / ثانوية للعلم:**
> - **يُحذر من اختيار `CustomsDeclaration46Screen`** (فهارس `23..24`) كنموذج تجريبي؛ لأن الكود الفعلي في [`customs_declaration46_screen.dart:105`](file:///F:/Sorour_Logistics/frontend/lib/features/customs_declaration_46/screens/customs_declaration46_screen.dart#L105) يصرّح بأنها *"نسخة أرشيفية للمعاينة فقط ولا تحفظ بيانات"*.
> - كبديل ثانٍ للنموذج إذا رغب المالك في نموذج مالي/كمي بدلاً من `NafezaAcidScreen`: يمكن اختيار `FinancialApprovalScreen` (فهارس `8..10` — طلبات الدفع والموازنة التقديرية) أو `PurchaseOrdersScreen` + `POFormDialog` (فهرس `2`).

---

## 5. تقسيم الموجة F3 (`T63`) إلى دفعات بمجلدات لا تتقاطع + الملفات المشتركة

### 5.1 قواعد عدم التعارض وتقسيم الـ 73 مجلد ميزة إلى 12 دفعة (3 أمواج × 4 مسارات متوازية)
- **قاعدة الملكية المطلقة:** كل مسار يمتلك مجلدات `frontend/lib/features/<name>/` المسندة إليه حصراً وملفات اختبارها المباشرة في `frontend/test/` (إن لم تكن مشتركة). **صفر تقاطع في المجلدات بين أي مسارين.**
- **حماية التواقيع عبر الميزات:** لأن ميزات مثل `import_files` (مستورد من **36** ميزة)، `purchase_orders` (**16**)، `currencies` (**15**)، `smart_tasks` (**13**)، `customs_clearance` (**12**)، `auth` (**11**)، `external_service_providers` (**11**)، `suppliers` (**10**) تُستورد من مجلدات أخرى، يُحظر في F3 تغيير أسماء أو مُعاملات الكلاسات/الودجات العامة (`constructors`) داخل تلك المجلدات.
- **استثناء `features/home/`:** لا يُدرج ضمن مسارات F3 الموازية؛ يُعالج في مسار الغلاف المشترك للمنسق (أو F1 نهايةً) لحماية `home_screen_registry.dart` و`home_sidebar_nav_list.dart` المرتبطين بـ `test_naming_freeze_guard.py`.

| الموجة | معرف المسار | مجلدات الميزة المملوكة حصراً (`frontend/lib/features/...`) | إجمالي الملفات | الشاشات | `Color(0x)` | `Colors.*` | إيموجي | نصوص عربية |
|:---:|:---|:---|---:|---:|---:|---:|---:|---:|
| **F3-A** | **F3-A1** | `import_files`, `shipment_inquiry`, `shipment_updates`, `recalculation`<br>*(ملفات الشحنات والاستعلام والتحديثات (استكمال ما بعد F2 لـ `import_files`))* | 106 | 3 | 76 | 502 | 83 | 851 |
| **F3-A** | **F3-A2** | `comprehensive_report`, `operational_dashboard`, `dynamic_reporting`, `pulse`<br>*(التقارير الشاملة ولوحة العمليات والنبض)* | 141 | 4 | 95 | 338 | 26 | 1,095 |
| **F3-A** | **F3-A3** | `purchase_orders`, `lifecycle_board`, `shipping_scenarios`, `split_shipments`, `simulation`<br>*(أوامر الشراء ولوحة الدورة والسيناريوهات والتجزئة)* | 194 | 5 | 52 | 101 | 93 | 506 |
| **F3-A** | **F3-A4** | `freight_quotations`, `freight_booking`, `cargo_shipping`, `air_freight`, `multimodal_freight`<br>*(عروض النولون وحجوزات الشحن والنقل متعدد الوسائط)* | 127 | 6 | 2 | 128 | 105 | 454 |
| **F3-B** | **F3-B1** | `customs_tariff`, `customs_regimes`, `trade_agreements`, `incoterms`, `regulatory_matrix`, `import_requirements`<br>*(التعريفة والأنظمة الجمركية والاتفاقيات والإنكوترمز والمتطلبات)* | 108 | 7 | 14 | 249 | 29 | 437 |
| **F3-B** | **F3-B2** | `customs_clearance`, `customs_consultation`, `customs_clearance_quotations`, `custody_release`, `broker_custody`, `customs_declaration_46`<br>*(التخليص الجمركي والاستشارة وعروض المستخلصين والعهدة والإفراج)* | 210 | 5 | 9 | 114 | 64 | 1,128 |
| **F3-B** | **F3-B3** | `import_documentation`, `cargox`, `smart_document_upload`, `certifications`, `formal_letters`<br>*(المستندات الاستيرادية (استكمال ما بعد F2) وCargoX والشهادات والخطابات)* | 296 | 17 | 31 | 166 | 22 | 581 |
| **F3-B** | **F3-B4** | `production_sync`, `smart_checklists`, `experience_guide`, `smart_tasks`, `logistics_rules`, `notifications`<br>*(المزامنة والقوائم الذكية ودليل الخبرة والمهام والقواعد والإشعارات)* | 76 | 3 | 60 | 381 | 68 | 488 |
| **F3-C** | **F3-C1** | `logistics_invoices`, `financial_approval`, `financial_settlement`, `currencies`, `trade_finance`, `cargo_insurance`, `deposits_recovery`, `file_closure`<br>*(الفواتير اللوجستية والاعتماد والتسوية والعملات والتمويل والتأمينات والإغلاق)* | 208 | 10 | 35 | 127 | 14 | 458 |
| **F3-C** | **F3-C2** | `demurrage_detention`, `vessel_tracking`, `container_loader`, `container_tracking`, `warehouse_receiving`, `inland_transport`, `cbm_calculator`, `transport_locations`<br>*(الأرضيات والموانئ والحاويات والمخازن والنقل البري وحاسبة CBM)* | 161 | 9 | 29 | 103 | 28 | 699 |
| **F3-C** | **F3-C3** | `external_service_providers`, `projects`, `master_items`, `suppliers`, `import_companies`, `expense_catalog`, `vendor_quality`<br>*(البيانات الأساسية: الشركاء والمشاريع والأصناف والموردين والشركات والمصروفات والجودة)* | 146 | 8 | 52 | 181 | 29 | 575 |
| **F3-C** | **F3-C4** | `auth`, `audit_logs`, `system_observability`, `system_parameters`, `app_update`, `streamlit_board`, `legal_claims`, `inspection_requests`, `logistics_exceptions`<br>*(الحوكمة والمستخدمون والتدقيق والمراقبة والبارامترات والتحديثات والمنازعات)* | 86 | 8 | 14 | 153 | 5 | 342 |

### 5.2 قائمة الملفات المشتركة (محظورة على منفذي F3 — حكر للمنسق أو مرحلة F1)

أي تعديل في الملفات التالية **يُمنع على منفذي F3** ويُرفع عبر طلب تعديل ملف مشترك للمنسق (أو يُحسم في F1 قبل انطلاق F3):

1. **ملفات الثيم والكثافة:** `frontend/lib/core/theme/app_theme.dart`، `frontend/lib/core/theme/density_provider.dart`، `frontend/lib/core/theme/theme_provider.dart`، `frontend/lib/main.dart`.
2. **المكونات المشتركة المركزية:** `frontend/lib/core/widgets/**` (123 ملفاً — ملكية F1-T61 بالكامل) و`frontend/lib/core/widgets/widgets.dart`.
3. **ملفات التعريب والكتالوجات:** `frontend/lib/core/localization/**` (`app_ar.arb`, `app_en.arb`, `app_localizations*.dart`, `domain_enum_labels.dart`, `system_message_catalog_{ar,en}.dart`) — تحتوي وحدها على **543** إيموجي (`271` في `ar` + `272` في `en`)؛ يقدم كل منفذ في F3 جدول مفاتيح/تنظيفات لتُدمج مركزياً عبر المنسق.
4. **الخدمات والأدوات والتصدير المركزية في `core/`:** `frontend/lib/core/services/**` (84 إيموجي)، `frontend/lib/core/export/**` (11 Hex + 4 `Colors.*`)، `frontend/lib/core/utils/**` (28 إيموجي)، `frontend/lib/core/helpers/**`، `frontend/lib/core/providers/**`، `frontend/lib/core/constants/**`.
5. **غلاف التطبيق وسجل الشاشات والقائمة الجانبية:** `frontend/lib/features/home/**` (بما فيها `home_screen_registry.dart` و`home_sidebar_nav_list.dart` المحميتين بـ `tests/unit/test_naming_freeze_guard.py`).
6. **ملفات الحزم والاختبارات الحارسة المشتركة:** `frontend/pubspec.yaml`، `frontend/pubspec.lock`، `frontend/test/rtl_directional_baseline.json`، `frontend/test/theme_test.dart`، `frontend/test/core/**`، وملفات التسجيل في Windows (`frontend/windows/flutter/generated_*`).
