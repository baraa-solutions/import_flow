# 📋 سجل ومواصفات المهام الفنية للمشروع المستقل (Internal Engineering Backlog)
**ImportFlow ERP — Sorour Logistics (نسخة مستقلة بالكامل)**  
**تاريخ التوثيق والاعتماد:** 2026-11-08  
**الحالة:** 📌 سجل هندسي داخلي مغلق ومستقل 100% (Standalone Internal Engineering Backlog)  
**نظام الإدارة:** توثيق ذاتي مغلق عبر مستودع الكود (`docs/` و `history/`) دون أي ارتباط بأي منصات أو أدوات خارجية.

---

## 🏛️ 1. القرارات المعمارية والمحركات الأساسية (Architectural & Core Engines)

### 1️⃣ المزامنة التلقائية لأسعار الصرف والتعريفة من "نافذة" (INT-NAFEZA-008)
- **الكود الداخلي:** `INT-NAFEZA-008`
- **الحالة الحالية:** ⏸️ معلقة رسمياً كقرار معماري داخلي (Architectural Spike).
- **السبب الفني:**
  - لا توجد واجهة برمجية مفتوحة ومجانية (Public Open-Source REST API) من شركة MTS / منظومة نافذة.
  - الـ Web Scraping المجدول عبر الـ IP العادي يتعرض للحجب الفوري عبر أنظمة الحماية الحكومية (WAF / Cloudflare / CAPTCHA / e-Token Signature).
- **البديل الذكي المعتمد والمنفذ حالياً في النظام:**
  - تم بناء محلل نصوص نافذة الذكي (Smart Text Parser) في [`frontend/lib/features/customs_tariff/widgets/nafeza_tariff_sync_dialog.dart`](file:///f:/Sorour_Logistics/frontend/lib/features/customs_tariff/widgets/nafeza_tariff_sync_dialog.dart).
  - **آلية العمل:** يقوم موظف الاستيراد أو التخليص بنسخ كتلة النص الرسمية للبند من نافذة ولصقها في الديالوج، فيقوم محرك الـ Regex باستخراج: البند الجمركي (10 أرقام)، الوصف العربي، ضريبة الوارد %، ضريبة القيمة المضافة %، رسم التنمية %، والاتفاقيات الدولية وحفظها بنقرة واحدة.
- **شروط التفعيل المستقبلي:** عند إطلاق نافذة لبوابة ربط رسمية (Official B2B Gateway)، يتم استخدام توقيع التوكن الرقمي المجهز مسبقاً في `modules/integrations/pki_signer.py` وجدولة مهمة منتصف الليل (00:05 AM).

---

### 2️⃣ فترات سريان التعريفة الجمركية (Customs Tariff Temporal Validity)
- **الكود الداخلي:** `TASK-TARIFF-001`
- **الهدف الهندسي:** التعريفة الجمركية ونسب الضرائب والاتفاقيات الدولية تتغير دورياً بقرارات وزارية تصدر بالجريدة الرسمية. حساب الرسوم الجمركية لشحنة وصلت قبل شهر يجب أن يحتسب بنسب التاريخ الذي قُيد فيه البيان الجمركي (46 ك.م)، دون التأثر بأي قرار وزاري صدر لاحقاً.
- **التعديلات المطلوبة في الـ Backend:**
  - جدول `customs_tariffs`: الحقول مدعومة بالفعل في الموديل (`effective_from` و `effective_to` مع قيد `uq_customs_tariff_hs_code_eff_from`). مطلوب إضافة عمود `decree_reference` (VARCHAR(150), nullable=True).
  - جدول `preferential_agreements`: التأكد من مطابقة فترات السريان مع بنود التعريفة.
  - محرك الحسابات الجمركية (`modules/customs_tariff/service.py`): تطبيق الاستعلام الزمني الصارم:
    ```sql
    SELECT * FROM customs_tariffs 
    WHERE hs_code = :code 
      AND effective_from <= :declaration_date 
      AND (effective_to IS NULL OR effective_to >= :declaration_date);
    ```
  - نظام الـ Versioning: عند إدخال تعديل على نسبة ضريبة لبند قديم، يتم إغلاق السجل القديم (`effective_to = yesterday`) وإنشاء سجل جديد (`effective_from = today`).
- **التعديلات المطلوبة في الـ Frontend:**
  - في `tariff_form_dialog.dart`: إضافة حقلي اختيار تاريخ (DatePicker) لتاريخ بداية السريان وتاريخ نهايته، ورقم القرار الوزاري المرجعي (`decree_reference`).
  - في جدول شاشة التعريفة: إضافة شارة ملونة توضح حالة السريان (🟢 سارية / 🔴 منتهية الصلاحية مع الفلترة).

---

### 3️⃣ استدعاء سعر العملة وربطه بالتاريخ في الشاشات (Historical Currency Rates Auto-Fetch)
- **الكود الداخلي:** `TASK-CURR-001`
- **الهدف الهندسي:** منع الخطأ البشري وتشوه الأوعية الضريبية وتكاليف الوصول (Landed Cost)، عبر سحب سعر الصرف الرسمي المعلن (سواء الدولار الجمركي أو السعر التجاري) المطابق لتاريخ العملية تلقائياً.
- **الشاشات المعنية بالربط:**
  1. حاسبة الرسوم الجمركية (`CustomsDutyCalculatorDialog`): ربط السعر بتاريخ البيان الجمركي بدلاً من الإدخال اليدوي.
  2. أوامر الشراء (`PurchaseOrdersScreen`): تثبيت سعر الصرف في تاريخ توقيع أمر الشراء (CRD/PO Date).
  3. التحويلات البنكية ومطابقة السويفت (`SwiftReconciliationScreen`): جلب السعر بتاريخ تنفيذ التحويل.
  4. إقرار 46 ك.م والتسوية النهائية (`FinancialSettlementScreen`): تثبيت السعر في تاريخ الإفراج النهائي.
- **التعديلات الهندسية في الكود:**
  - إضافة نقطة نهاية سريعة في الـ Backend: `GET /api/v1/currencies/rate?code={code}&as_of_date={date}&rate_type={customs|commercial}` اعتماداً على `CurrencyRepository.get_latest_rate`.
  - استدعاء دالة `fetchCustomsExchangeRate(currencyCode, onDate)` الموجودة بالفعل في `currencies_provider.dart`.
  - في الـ Frontend: عند تغيير التاريخ في أي فورم، يتم تشغيل استعلام غير متزامن وجلب السعر وعرض إشعار توثيقي أسفل الحقل:  
    `"السعر الجمركي الرسمي المعلن بتاريخ DD/MM/YYYY: 1 USD = 50.25 EGP"`.
  - تجميد لقطة السعر (`exchange_rate_snapshot`) في قاعدة البيانات على المعاملة بمجرد اعتمادها لضمان ثبات التدقيق المالي وميزان المراجعة.

---

## 📦 2. باقة المهام والتحسينات التشغيلية (Operational Enhancements & Tasks)

### 4️⃣ Form State & Cache Reset: منع استدعاء البيانات القديمة عند فتح نوافذ الإضافة
- **الكود الداخلي:** `TASK-FORM-001`
- **الهدف والقيمة البرمجية:** منع النوافذ المنبثقة (إضافة شركة جديدة، حاسبة الرسوم الجمركية، إضافة شحنة) من وراثة بيانات سابقة من الذاكرة المؤقتة أو اختيار أول عنصر في الجداول تلقائياً.
- **الشرح الفني والملفات المستهدفة:**
  - إعادة ضبط ومسح متحكمات الإدخال `TextEditingController.clear()` في دورة حياة `initState()` لكل نافذة عند فتحها بوضع الإضافة (`entityToEdit == null`).
  - إلغاء افتراض `items.first` في القوائم المنسدلة (`DropdownButtonFormField`) واستبدالها بالقيمة `null` مع نص إرشادي Hint: *اختر...*.
  - تصفير مدخلات حاسبة الرسوم الجمركية `CustomsDutyCalculatorDialog` بالكامل عند الفتح الجديد.

---

### 5️⃣ Universal AI Entity Extractor: إصلاح سحب بيانات الصور/PDF ورفع دقة استخراج النصوص
- **الكود الداخلي:** `TASK-AI-001`
- **الهدف والقيمة البرمجية:** إصلاح خط أنابيب الـ OCR لتمكين استخراج البيانات آلياً من ملفات PDF الممسوحة ضوئياً وصور الفواتير وبطاقات الموردين، ورفع دقة التعرف على الحقول الحساسة لأكثر من 95%.
- **الشرح الفني والملفات المستهدفة:**
  - تفعيل معالجة الصور عبر PIL/OpenCV ثم إرسالها لموديل الرؤية / محرك OCR (Tesseract / Vision AI) بدلاً من فشل الاستخراج الحالي.
  - إعادة صياغة قوالب الـ Schema وموجهات الذكاء الاصطناعي لالتقاط الحقول المعطلة: `CargoX Platform ID`, `Account Number / IBAN`, `Website URL`, `Secondary Email`.
  - التعرف الآلي على شهادات العلامات التجارية وجودة ISO (WIPO, EUIPO, Global Brand, ISO 9001) وتفعيل مربعات الاختيار تلقائياً في الشاشة.

---

### 6️⃣ Multi-Currency Partner Ledger: كشف حساب الشريك متعدد العملات وربطه بالفواتير والمدفوعات
- **الكود الداخلي:** `TASK-LEDGER-001`
- **الهدف والقيمة البرمجية:** بناء كشف حساب محاسبي متكامل ومفصول لكل عملة على حدة (جنيه مصري، دولار أمريكي، يورو، جنيه إسترليني) دون دمج مبالغ العملات المختلفة في إجمالي واحد.
- **الشرح الفني والملفات المستهدفة:**
  - ربط سجلات الفواتير والمصروفات المسجلة في `RECORD EXPENSES` لتظهر كأرصدة دائنة (Payables) للمورد/الشريك.
  - ربط أذون الصرف المسجلة في `RECORD PAYMENT` لتظهر كأرصدة مدينة (Debits).
  - إضافة تبويبات فلترة بالعملة (EGP, USD, EUR, GBP) في واجهة `PartnerStatementDialog`، مع توفير زر تصدير PDF/Excel رسمي معتمد بسعر البنك المركزي للجمارك.

---

### 7️⃣ Freight Forwarder Terms: إضافة مهلة السماح وشروط السداد والحد الائتماني لوكلاء الشحن
- **الكود الداخلي:** `TASK-FF-001`
- **الهدف والقيمة البرمجية:** توحيد حقول الشروط المالية والائتمانية لوكلاء الشحن والنولون، وحساب تاريخ استحقاق الفاتورة (Due Date) تلقائياً.
- **الشرح الفني والملفات المستهدفة:**
  - إضافة حقول: `default_free_days` (مهلة السماح الافتراضية بالأيام)، `payment_terms` (شروط السداد مثل Net 30)، و `credit_limit` (الحد الائتماني) داخل نافذة تكويد وتعديل الشركاء في تبويب وكيل الشحن.
  - حفظ الحقول في جدول `external_service_providers` وعرضها داخل نافذة استعراض التفاصيل `PartnerDetailsDialog`.
  - استخدام مهلة السماح لتغذية رادار غرامات الحاويات تلقائياً عند فتح ملف شحنة جديد مع هذا الوكيل.

---

### 8️⃣ Projects & Cost Centers: إضافة فئة البريد السريع Courier وعملة الميزانية التقديرية
- **الكود الداخلي:** `TASK-PROJ-001`
- **الهدف والقيمة البرمجية:** تمكين مديري المشاريع من إدراج شحنات العينات السريعة (DHL / FedEx / Aramex) وتحديد عملة ميزانية المشروع التقديرية بحرية.
- **الشرح الفني والملفات المستهدفة:**
  - إضافة خيار `Courier` (البريد السريع) إلى قائمة Allowed Shipment Categories في نافذة `ProjectDialog`.
  - إضافة عمود `budget_currency` (VARCHAR(10)) بجوار ميزانية المشروع Total Budget في جدول `projects` وفي واجهة المستخدم لمنع حصر الميزانية بالدولار فقط.

---

### 9️⃣ Export & Share Engine: تسمية الملفات بأسماء الشركات وتنسيق التواريخ واللغة
- **الكود الداخلي:** `TASK-EXPORT-001`
- **الهدف والقيمة البرمجية:** إخراج ملفات Excel وتقارير PDF ورسائل WhatsApp/Email بأسماء الشركات والشحنات الفعلية بدلاً من الأكواد الرقمية الداخلية، مع ضبط اتجاه النصوص (RTL/LTR) وتنسيق التواريخ.
- **الشرح الفني والملفات المستهدفة:**
  - بناء دالة تسمية ديناميكية في `master_data_export_service.dart`:
    `<Company_Name>_<Doc_Type>_<YYYY-MM-DD>.xlsx` (مثل: `Archi_Brands_Profile_2026-11-08.xlsx`).
  - توحيد صيغ التواريخ في كافة الخلايا المصدرة إلى الصيغة القياسية YYYY-MM-DD وتعيين اتجاه ورقة الإكسل إلى `isRTL = true` في الواجهة العربية.

---

### 🔟 Freight Shipping Scenarios: إصلاح التحويل التلقائي للتاب عند التعديل
- **الكود الداخلي:** `TASK-SCENARIO-001`
- **الهدف والقيمة البرمجية:** عند النقر على زر التعديل (Edit) لأي دراسة شحن محفوظة، يجب أن تنتقل الشاشة فوراً من التاب الثاني (`SavedScenariosRegistryTab`) إلى التاب الأول (`Scenarios Evaluator`) مع تعبئة البيانات في النموذج تلقائياً.
- **الملف المستهدف:** [`frontend/lib/features/shipping_scenarios/screens/shipping_scenarios_screen.dart`](file:///f:/Sorour_Logistics/frontend/lib/features/shipping_scenarios/screens/shipping_scenarios_screen.dart).

---

### 1️⃣1️⃣ Customs Broker Quotation Extractor: إصلاح تطبيع الأرقام المشرقية ومطابقة بنود النقل والموانئ التوأم
- **الكود الداخلي:** `TASK-OCR-001`
- **الهدف والقيمة البرمجية:** رفع دقة استخراج بنود لوائح أسعار وعروض المخلصين الجمركيين بنسبة 100% ومنع بتر الكلمات أو تشوه الأرقام المشرقية أو انقلاب العناوين ثنائية الاتجاه (BiDi) وضمان التقاط الموانئ التوأم وبنود النقل.
- **الأسباب الجذرية المرصودة:**
  1. النصوص والأرقام المشرقية: بتر عبارة "بخلاف مصاريف"، تحويل الأرقام المشرقية `۱۰۰۰` إلى `1`، وسقوط الشرط الثاني.
  2. مطابقة بنود النقل: سقوط `أكثر من 10 طن` بسبب البحث عن `أكبر من`، وسقوط `الحاوية 40 قدم` لعدم تكرار كلمة `نقل`.
  3. تشوه العنوان والموانئ: دمج `Alexandria Port` بالإنجليزية سبب انقلاب BiDi، وتجاهل ميناء `الدخيلة` التوأم.
  4. اسم المخلص ظل فارغاً لأن الخطاب موجه للمستورد.
- **خطة المعالجة الهندسية (4 مراحل):**
  - **المرحلة 1**: إضافة دالة `normalize_arabic_indic_numerals` في `modules/expense_catalog/broker_mapping_service.py` لتحويل `[٠-٩]` إلى `[0-9]` وتوحيد فواصل المدى السعري.
  - **المرحلة 2**: دعم مرادفات اللهجة المصرية لفئات الوزن (`["اكثر", "أكثر", "اكبر", "أكبر", "زيادة", ">"]`) ووراثة سياق القسم لبنود النقل 40 قدم في `customs_broker_quotation.py`.
  - **المرحلة 3**: دعم الموانئ التوأم المشتركة (الإسكندرية + الدخيلة) وتوليد مسمى اللائحة بالعربية الصافية لمنع انقلاب BiDi.
  - **المرحلة 4**: تحسين قواطع الأسطر للشروط السفلية لتبدأ من "بخلاف" والتقاط الشروط الـ 4 كاملة دون بتر.

---

### 1️⃣2️⃣ Smart Extract (PI / PL): فصل مسارات الاستخراج ومحرك مطابقة ودمج البنود (حل مشكلة 13 صنفاً بدلاً من 7)
- **الكود الداخلي:** `TASK-EXTRACT-001`
- **الهدف والقيمة البرمجية:** معالجة مشكلة تكرار الأصناف عند استخراج أوامر الشراء من المستندات المجمعة للفاتورة وقائمة التعبئة (PI + PL) وضمان استخراج 7 أصناف فقط ببياناتها المالية واللوجستية الكاملة دون تكرار إلى 13 صنفاً.
- **الأسباب الجذرية المرصودة:**
  1. مسح النص بالكامل بنمط Regex واحد (`color_item_pattern`) يلتقط بنود الفاتورة ثم يعيد التقاط بنود الباكينج ليست.
  2. غياب آلية إلغاء التكرار والدمج بالـ `item_code`، مما أدى لعمل `append` لكلا الجدولين ورفع العدد إلى 13 بنداً.
- **خطة المعالجة الهندسية:**
  - **المرحلة 1 (Two-Pass Extraction)**: فصل الاستخراج إلى مسارين: مسار الفاتورة لاستخراج (`item_code`, `description`, `quantity`, `unit_price`, `total_price`) ومسار الباكينج ليست لاستخراج (`packages_count`, `package_type`, `gross_weight`, `net_weight`, `cbm`).
  - **المرحلة 2 (Reconciliation Engine)**: مطابقة ودمج البنود اعتماداً على `item_code` كمفتاح وحيد فريد وحقن بيانات التعبئة داخل الصنف المالي لمنع التكرار.

---

### 1️⃣3️⃣ Pre-Shipment Inspection & Vendor Quality: تطبيق إعدادات فصل اللغة النقي والتفكيك المعماري (< 400 سطر)
- **الكود الداخلي:** `TASK-I18N-PSI-001`
- **الهدف والقيمة البرمجية:** تحقيق فصل لغوي نقي 100% (Pure Language Separation) لشاشة فحص ما قبل الشحن وتقييم أداء الموردين (`VendorQualityScreen`) وتفكيك النوافذ المضمنة للالتزام بسقف 400 سطر للملف.
- **الأسباب الجذرية المرصودة:**
  1. شاشة الموردين وويدجاتها تحتوي على نصوص عربية صلبة بدون أي استدعاء لـ `context.l10n`.
  2. دالة `_showNewAssessmentDialog` مضمنة بنحو 80 سطراً داخل الشاشة الرئيسية.
- **خطة المعالجة الهندسية:**
  - **المرحلة 1**: استخراج كافة النصوص وخيارات جهات الفحص (SGS, TUV, Bureau Veritas...) ومقاييس التقييم إلى `app_localizations.dart` وملفات `ar/en`.
  - **المرحلة 2**: استخراج الديالوج إلى ويدجت مستقلة `new_vendor_assessment_dialog.dart` لتخفيض الشاشة تحت 180 سطراً.
  - **المرحلة 3**: التغليف بـ `SelectionArea` واستخدام `EdgeInsetsDirectional` وربط `displayDensityProvider`.

---

### 1️⃣4️⃣ Multimodal Freight Operations (Air, LCL, Ro-Ro, Bulk): فصل اللغة النقي والتفكيك المعماري
- **الكود الداخلي:** `TASK-I18N-MULTI-001`
- **الهدف والقيمة البرمجية:** تحقيق فصل لغوي نقي 100% ثنائي اللغة لشاشة وسائط الشحن المتعدد (`MultimodalFreightScreen` / Route 82) التي تغطي الشحن الجوي والـ LCL والصب والمدحرج دون أي نصوص مكدسة أو صلبة.
- **الملفات المستهدفة:** `frontend/lib/features/multimodal_freight/` (`multimodal_freight_screen.dart`, `air_freight_details_card.dart`, `lcl_consolidation_card.dart`, `roro_bulk_specs_card.dart`).
- **خطة المعالجة:** توطين مصطلحات الشحن المتعدد (AWB, ULD, Chargeable Weight, CFS, Stowage, VINs) في `context.l10n`، والتغليف بـ `SelectionArea` و `EdgeInsetsDirectional`.

---

### 1️⃣5️⃣ Logistics Exceptions & Disruptions: فصل اللغة النقي والتفكيك المعماري
- **الكود الداخلي:** `TASK-I18N-EXCEPT-001`
- **الهدف والقيمة البرمجية:** توطين وإعادة هيكلة شاشة إدارة الاستثناءات والاضطرابات اللوجستية (`LogisticsExceptionsScreen` / Route 85) لمعالجة ترحيل الشحنات ونزاعات التقييم الجمركي وأثر الـ ACID.
- **الملفات المستهدفة:** `frontend/lib/features/logistics_exceptions/` (`logistics_exceptions_screen.dart`, `acid_impact_resolver_card.dart`, `exception_logger_dialog.dart`, `valuation_appeal_tracker.dart`).
- **خطة المعالجة:** توطين تصنيفات الاستثناءات ومسارات الطعون الجمركية ونماذج التسجيل في `AppLocalizations`، واستخراج الديالوجات لضمان عدم تجاوز أي ملف 400 سطر.

---

### 1️⃣6️⃣ Suspended Customs Regimes: فصل اللغة النقي والتفكيك المعماري
- **الكود الداخلي:** `TASK-I18N-REGIMES-001`
- **الهدف والقيمة البرمجية:** تطبيق إعدادات فصل اللغة النقي لشاشة الأنظمة الجمركية المعلقة (`CustomsRegimesScreen` / Route 83) التي تغطي السماح المؤقت والدروباك والمناطق الحرة والإفراج المؤقت تحت التحفظ.
- **الملفات المستهدفة:** `frontend/lib/features/customs_regimes/` (`customs_regimes_screen.dart`, `guarantee_bond_tracking_table.dart`, `regime_selection_stepper.dart`, `re_export_reconciliation_card.dart`).
- **خطة المعالجة:** توطين شروط التعهدات والضمانات البنكية وإعادة التصدير وتتبع فترات السماح الجمركي بالكامل.

---

### 1️⃣7️⃣ Container Lifecycle & Demurrage Board: فصل اللغة النقي والتفكيك المعماري
- **الكود الداخلي:** `TASK-I18N-CONTAINER-001`
- **الهدف والقيمة البرمجية:** فصل لغوي متكامل لشاشة لوحة تتبع دورة حياة الحاويات الفردية وغراماتها (`ContainerTrackingBoardScreen` / Route 80).
- **الملفات المستهدفة:** `frontend/lib/features/container_tracking/` (`container_tracking_board_screen.dart`, `container_timeline_drawer.dart`, `container_tracker_table.dart`, `demurrage_per_container_card.dart`).
- **خطة المعالجة:** توطين مراحل حركة الحاوية (Gate-in, Discharge, Free Time, Return empty) ومؤشرات الغرامات ورادار الفترات الحرة دون نصوص صلبة.

---

### 1️⃣8️⃣ Container Deposits & Bank Guarantee Recovery: فصل اللغة النقي والتفكيك المعماري
- **الكود الداخلي:** `TASK-I18N-DEPOSITS-001`
- **الهدف والقيمة البرمجية:** توطين وتفكيك شاشة استرداد تأمينات الحاويات وفك الضمانات البنكية الخطابية (`DepositsRecoveryScreen` / Route 86).
- **الملفات المستهدفة:** `frontend/lib/features/deposits_recovery/` (`deposits_recovery_screen.dart`, `bank_lg_release_tracker.dart`, `carrier_deposit_claims_table.dart`, `pending_recovery_strip.dart`).
- **خطة المعالجة:** توطين دورة استرداد إيصالات التأمين (Receipt / Claims / Refund / LG Release)، وتجريد الجداول والمطالبات بالكامل.

---

## 📌 جدول تتبع المهام الداخلية للمشروع (Internal Tasks Index)

| الكود الداخلي | اسم المهمة | النوع | الموديول المستهدف |
|---|---|---|---|
| `TASK-CURR-001` | Historical Currency Rates Auto-Fetch | Feature | `modules/currencies/` |
| `TASK-TARIFF-001` | Customs Tariff Temporal Validity | Feature | `modules/customs_tariff/` |
| `INT-NAFEZA-008` | Automated Nafeza Daily FX Sync | Spike | `modules/integrations/` |
| `TASK-FORM-001` | Form State & Cache Reset | Bug | `frontend/lib/features/*/widgets/` |
| `TASK-AI-001` | Universal AI Entity Extractor OCR | Bug | `modules/smart_document_upload/` |
| `TASK-LEDGER-001` | Multi-Currency Partner Ledger | Feature | `modules/partners/` & `frontend/lib/features/partners/` |
| `TASK-FF-001` | Freight Forwarder Terms | Feature | `modules/partners/` |
| `TASK-PROJ-001` | Projects & Cost Centers Courier | Feature | `modules/projects/` |
| `TASK-EXPORT-001` | Export & Share Engine Naming | Feature | `frontend/lib/core/services/` |
| `TASK-SCENARIO-001` | Freight Scenarios Edit Tab Switch | Bug | `frontend/lib/features/shipping_scenarios/` |
| `TASK-OCR-001` | Customs Broker Quotation Extractor Fix | Bug | `modules/smart_document_upload/` |
| `TASK-EXTRACT-001` | Smart Extract Two-Pass & Deduplication | Bug / Feat | `modules/smart_document_upload/` & `frontend/lib/features/purchase_orders/` |
| `TASK-I18N-PSI-001` | Pre-Shipment Inspection Pure Language & Decomp | Refactor / i18n | `frontend/lib/features/vendor_quality/` |
| `TASK-I18N-MULTI-001` | Multimodal Freight Pure Language & Decomp | Refactor / i18n | `frontend/lib/features/multimodal_freight/` |
| `TASK-I18N-EXCEPT-001` | Logistics Exceptions Pure Language & Decomp | Refactor / i18n | `frontend/lib/features/logistics_exceptions/` |
| `TASK-I18N-REGIMES-001` | Suspended Customs Regimes Pure Language & Decomp | Refactor / i18n | `frontend/lib/features/customs_regimes/` |
| `TASK-I18N-CONTAINER-001` | Container Lifecycle Pure Language & Decomp | Refactor / i18n | `frontend/lib/features/container_tracking/` |
| `TASK-I18N-DEPOSITS-001` | Deposits & Guarantees Recovery Pure Language & Decomp | Refactor / i18n | `frontend/lib/features/deposits_recovery/` |
