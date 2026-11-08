# 📋 سجل ومواصفات المهام الفنية القادمة (Technical Tasks & Roadmap Backlog)
**ImportFlow ERP — Sorour Logistics**  
**تاريخ التوثيق والاعتماد:** 2026-11-08  
**الحالة:** 📌 محفوظة في سجل الـ Backlog وجاهزة للتنفيذ لاحقاً (Preserved for Future Implementation)  
**لوحة تريلو الرسمية:** [ImportFlow Kanban Board](https://trello.com/b/vB8PQSdk/importflow)

---

## 🏛️ 1. القرارات المعمارية والمحركات الأساسية (Architectural Spikes & Core Engines)

### 1️⃣ المزامنة التلقائية لأسعار الصرف والتعريفة من "نافذة" (INT-NAFEZA-008)
- **الكارت على تريلو:** [INT-NAFEZA-008: Automated Nafeza Daily FX Rate & Tariff Sync (Card 15)](https://trello.com/c/xNH4ufN6)
- **الحالة الحالية:** ⏸️ معلقة رسمياً كقرار معماري (On Hold / Architectural Spike).
- **السبب الفني:**
  - لا توجد واجهة برمجية مفتوحة ومجانية (Public Open-Source REST API) من شركة MTS / منظومة نافذة.
  - الـ Web Scraping المجدول عبر الـ IP العادي يتعرض للحجب الفوري عبر أنظمة الحماية الحكومية (WAF / Cloudflare / CAPTCHA / e-Token Signature).
- **البديل الذكي المعتمد والمنفذ حالياً في النظام:**
  - تم بناء محلل نصوص نافذة الذكي (Smart Text Parser) في [`frontend/lib/features/customs_tariff/widgets/nafeza_tariff_sync_dialog.dart`](file:///f:/Sorour_Logistics/frontend/lib/features/customs_tariff/widgets/nafeza_tariff_sync_dialog.dart).
  - **آلية العمل:** يقوم موظف الاستيراد أو التخليص بنسخ كتلة النص الرسمية للبند من نافذة ولصقها في الديالوج، فيقوم محرك الـ Regex باستخراج: البند الجمركي (10 أرقام)، الوصف العربي، ضريبة الوارد %، ضريبة القيمة المضافة %، رسم التنمية %، والاتفاقيات الدولية وحفظها بنقرة واحدة.
- **شروط التفعيل المستقبلي:** عند إطلاق نافذة لبوابة ربط رسمية (Official B2B Gateway)، يتم استخدام توقيع التوكن الرقمي المجهز مسبقاً في `modules/integrations/pki_signer.py` وجدولة مهمة منتصف الليل (00:05 AM).

---

### 2️⃣ [Feature 14] فترات سريان التعريفة الجمركية (Customs Tariff Temporal Validity)
- **الكارت على تريلو:** [Card 14: Customs Tariff Temporal Validity (effective_from / effective_to)](https://trello.com/c/PeVs61Cj)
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

### 3️⃣ [Feature 13] استدعاء سعر العملة وربطه بالتاريخ في الشاشات (Historical Currency Rates)
- **الكارت على تريلو:** [Card 13: Historical Currency Rates Auto-Fetch](https://trello.com/c/MzO3XGmf)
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

## 📦 2. باقة المهام والتحسينات التشغيلية (Operational Enhancements & Backlog)

### 4️⃣ [Bug 7] Form State & Cache Reset: منع استدعاء البيانات القديمة عند فتح نوافذ الإضافة
- **الكارت على تريلو:** [Card 7: Form State & Cache Reset](https://trello.com/c/yeYQfMBC)
- **الهدف والقيمة البرمجية:** منع النوافذ المنبثقة (إضافة شركة جديدة، حاسبة الرسوم الجمركية، إضافة شحنة) من وراثة بيانات سابقة من الذاكرة المؤقتة أو اختيار أول عنصر في الجداول تلقائياً.
- **الشرح الفني والملفات المستهدفة:**
  - إعادة ضبط ومسح متحكمات الإدخال `TextEditingController.clear()` في دورة حياة `initState()` لكل نافذة عند فتحها بوضع الإضافة (`entityToEdit == null`).
  - إلغاء افتراض `items.first` في القوائم المنسدلة (`DropdownButtonFormField`) واستبدالها بالقيمة `null` مع نص إرشادي Hint: *اختر...*.
  - تصفير مدخلات حاسبة الرسوم الجمركية `CustomsDutyCalculatorDialog` بالكامل عند الفتح الجديد.

---

### 5️⃣ [Bug 8] Universal AI Entity Extractor: إصلاح سحب بيانات الصور/PDF ورفع دقة استخراج النصوص
- **الكارت على تريلو:** [Card 8: Universal AI Entity Extractor](https://trello.com/c/v9QVwJlh)
- **الهدف والقيمة البرمجية:** إصلاح خط أنابيب الـ OCR لتمكين استخراج البيانات آلياً من ملفات PDF الممسوحة ضوئياً وصور الفواتير وبطاقات الموردين، ورفع دقة التعرف على الحقول الحساسة لأكثر من 95%.
- **الشرح الفني والملفات المستهدفة:**
  - تفعيل معالجة الصور عبر PIL/OpenCV ثم إرسالها لموديل الرؤية / محرك OCR (Tesseract / Vision AI) بدلاً من فشل الاستخراج الحالي.
  - إعادة صياغة قوالب الـ Schema وموجهات الذكاء الاصطناعي لالتقاط الحقول المعطلة: `CargoX Platform ID`, `Account Number / IBAN`, `Website URL`, `Secondary Email`.
  - التعرف الآلي على شهادات العلامات التجارية وجودة ISO (WIPO, EUIPO, Global Brand, ISO 9001) وتفعيل مربعات الاختيار تلقائياً في الشاشة.

---

### 6️⃣ [Feature 9] Multi-Currency Partner Ledger: كشف حساب الشريك متعدد العملات وربطه بالفواتير والمدفوعات
- **الكارت على تريلو:** [Card 9: Multi-Currency Partner Ledger](https://trello.com/c/ILnIjc2N)
- **الهدف والقيمة البرمجية:** بناء كشف حساب محاسبي متكامل ومفصول لكل عملة على حدة (جنيه مصري، دولار أمريكي، يورو، جنيه إسترليني) دون دمج مبالغ العملات المختلفة في إجمالي واحد.
- **الشرح الفني والملفات المستهدفة:**
  - ربط سجلات الفواتير والمصروفات المسجلة في `RECORD EXPENSES` لتظهر كأرصدة دائنة (Payables) للمورد/الشريك.
  - ربط أذون الصرف المسجلة في `RECORD PAYMENT` لتظهر كأرصدة مدينة (Debits).
  - إضافة تبويبات فلترة بالعملة (EGP, USD, EUR, GBP) في واجهة `PartnerStatementDialog`، مع توفير زر تصدير PDF/Excel رسمي معتمد بسعر البنك المركزي للجمارك.

---

### 7️⃣ [Feature 10] Freight Forwarder Terms: إضافة مهلة السماح وشروط السداد والحد الائتماني لوكلاء الشحن
- **الكارت على تريلو:** [Card 10: Freight Forwarder Terms](https://trello.com/c/r1CoQtEK)
- **الهدف والقيمة البرمجية:** توحيد حقول الشروط المالية والائتمانية لوكلاء الشحن والنولون، وحساب تاريخ استحقاق الفاتورة (Due Date) تلقائياً.
- **الشرح الفني والملفات المستهدفة:**
  - إضافة حقول: `default_free_days` (مهلة السماح الافتراضية بالأيام)، `payment_terms` (شروط السداد مثل Net 30)، و `credit_limit` (الحد الائتماني) داخل نافذة تكويد وتعديل الشركاء في تبويب وكيل الشحن.
  - حفظ الحقول في جدول `external_service_providers` وعرضها داخل نافذة استعراض التفاصيل `PartnerDetailsDialog`.
  - استخدام مهلة السماح لتغذية رادار غرامات الحاويات تلقائياً عند فتح ملف شحنة جديد مع هذا الوكيل.

---

### 8️⃣ [Feature 11] Projects & Cost Centers: إضافة فئة البريد السريع Courier وعملة الميزانية التقديرية
- **الكارت على تريلو:** [Card 11: Projects & Cost Centers Courier](https://trello.com/c/mKE0389V)
- **الهدف والقيمة البرمجية:** تمكين مديري المشاريع من إدراج شحنات العينات السريعة (DHL / FedEx / Aramex) وتحديد عملة ميزانية المشروع التقديرية بحرية.
- **الشرح الفني والملفات المستهدفة:**
  - إضافة خيار `Courier` (البريد السريع) إلى قائمة Allowed Shipment Categories في نافذة `ProjectDialog`.
  - إضافة عمود `budget_currency` (VARCHAR(10)) بجوار ميزانية المشروع Total Budget في جدول `projects` وفي واجهة المستخدم لمنع حصر الميزانية بالدولار فقط.

---

### 9️⃣ [Feature 12] Export & Share Engine: تسمية الملفات بأسماء الشركات وتنسيق التواريخ واللغة
- **الكارت على تريلو:** [Card 12: Export & Share Engine](https://trello.com/c/uekjGH70)
- **الهدف والقيمة البرمجية:** إخراج ملفات Excel وتقارير PDF ورسائل WhatsApp/Email بأسماء الشركات والشحنات الفعلية بدلاً من الأكواد الرقمية الداخلية، مع ضبط اتجاه النصوص (RTL/LTR) وتنسيق التواريخ.
- **الشرح الفني والملفات المستهدفة:**
  - بناء دالة تسمية ديناميكية في `master_data_export_service.dart`:
    `<Company_Name>_<Doc_Type>_<YYYY-MM-DD>.xlsx` (مثل: `Archi_Brands_Profile_2026-11-08.xlsx`).
  - توحيد صيغ التواريخ في كافة الخلايا المصدرة إلى الصيغة القياسية YYYY-MM-DD وتعيين اتجاه ورقة الإكسل إلى `isRTL = true` في الواجهة العربية.

---

### 🔟 [Bug 16] Freight Shipping Scenarios: إصلاح التحويل التلقائي للتاب عند التعديل
- **الكارت على تريلو:** [Card 16: Freight Scenarios Edit Tab Bug](https://trello.com/c/yJbJO88C)
- **الهدف والقيمة البرمجية:** عند النقر على زر التعديل (Edit) لأي دراسة شحن محفوظة، يجب أن تنتقل الشاشة فوراً من التاب الثاني (`SavedScenariosRegistryTab`) إلى التاب الأول (`Scenarios Evaluator`) مع تعبئة البيانات في النموذج تلقائياً.
- **الملف المستهدف:** [`frontend/lib/features/shipping_scenarios/screens/shipping_scenarios_screen.dart`](file:///f:/Sorour_Logistics/frontend/lib/features/shipping_scenarios/screens/shipping_scenarios_screen.dart).

---

### 1️⃣1️⃣ [Bug 18] Customs Broker Quotation Extractor: إصلاح تطبيع الأرقام المشرقية ومطابقة بنود النقل والموانئ التوأم
- **الكارت على تريلو:** [Card 18: Customs Broker Quotation Extractor Fix](https://trello.com/c/AvoyoIyL)
- **الهدف والقيمة البرمجية:** رفع دقة استخراج بنود لائح أسعار وعروض المخلصين الجمركيين بنسبة 100% ومنع بتر الكلمات أو تشوه الأرقام المشرقية أو انقلاب العناوين ثنائية الاتجاه (BiDi) وضمان التقاط الموانئ التوأم وبنود النقل.
- **الأسباب الجذرية المرصودة:**
  1. النصوص والأرقام المشرقية: بتر عبارة "بخلاف مصاريف"، تحويل الأرقام المشرقية `۱۰۰۰` إلى `1`، وسقوط الشرط الثاني.
  2. مطابقة بنود النقل: سقوط `أكثر من 10 طن` بسبب البحث عن `أكبر من`، وسقوط `الحاوية 40 قدم` لعدم تكرار كلمة `نقل`.
  3. تشوه العنوان والموانئ: دمج `Alexandria Port` بالإنجليزية سبب انقلاب BiDi، وتجاهل ميناء `الدخيلة` التوأم.
  4. اسم المخلص ظل فارغاً لأن الخطاب موجه للمستورد.
- **خطة المعالجة الهندسية (4 مراحل):**
  - المرحلة 1: إضافة `normalize_arabic_indic_numerals` في `modules/expense_catalog/broker_mapping_service.py` لتحويل `[٠-٩]` إلى `[0-9]` وتوحيد فواصل المدى السعري.
  - المرحلة 2: دعم مرادفات اللهجة المصرية لفئات الوزن (`["اكثر", "أكثر", "اكبر", "أكبر", "زيادة", ">"]`) ووراثة سياق القسم لبنود النقل 40 قدم في `customs_broker_quotation.py`.
  - المرحلة 3: دعم الموانئ التوأم المشتركة (الإسكندرية + الدخيلة) وتوليد مسمى اللائحة بالعربية الصافية لمنع انقلاب BiDi.
  - المرحلة 4: تحسين قواطع الأسطر للشروط السفلية لتبدأ من "بخلاف" والتقاط الشروط الـ 4 كاملة دون بتر.

---

## 📌 جدول تتبع كروت تريلو (Trello Mapping Summary)

| رقم الكارت | اسم المهمة | النوع | الرابط المباشر على Trello | القائمة الحالية |
|---|---|---|---|---|
| 13 | Historical Currency Rates Auto-Fetch | Feature | [c/MzO3XGmf](https://trello.com/c/MzO3XGmf) | 📋 Ready for Dev |
| 14 | Customs Tariff Temporal Validity | Feature | [c/PeVs61Cj](https://trello.com/c/PeVs61Cj) | 📋 Ready for Dev |
| 15 | Automated Nafeza Daily FX Sync | Spike | [c/xNH4ufN6](https://trello.com/c/xNH4ufN6) | 📌 Backlog & Requirements |
| 7 | Form State & Cache Reset | Bug | [c/yeYQfMBC](https://trello.com/c/yeYQfMBC) | 📋 Ready for Dev |
| 8 | Universal AI Entity Extractor OCR | Bug | [c/v9QVwJlh](https://trello.com/c/v9QVwJlh) | 📋 Ready for Dev |
| 9 | Multi-Currency Partner Ledger | Feature | [c/ILnIjc2N](https://trello.com/c/ILnIjc2N) | 📋 Ready for Dev |
| 10 | Freight Forwarder Terms | Feature | [c/r1CoQtEK](https://trello.com/c/r1CoQtEK) | 📋 Ready for Dev |
| 11 | Projects & Cost Centers Courier | Feature | [c/mKE0389V](https://trello.com/c/mKE0389V) | 📋 Ready for Dev |
| 12 | Export & Share Engine Naming | Feature | [c/uekjGH70](https://trello.com/c/uekjGH70) | 📋 Ready for Dev |
| 16 | Freight Scenarios Edit Tab Switch | Bug | [c/yJbJO88C](https://trello.com/c/yJbJO88C) | 📋 Ready for Dev |
| 18 | Customs Broker Quotation Extractor Fix | Bug | [c/AvoyoIyL](https://trello.com/c/AvoyoIyL) | 📋 Ready for Dev |
