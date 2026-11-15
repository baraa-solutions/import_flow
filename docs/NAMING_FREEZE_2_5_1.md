# 🔒 وثيقة تجميد المسميات وهيكل الـ 6 مراحل (الإصدار المرجعي 2.5.1)
# Permanent Naming & 6-Phase Architecture Freeze Document (Release 2.5.1 Reference)

---

## 1. الغرض والهدف (Purpose & Governance)
هذه الوثيقة تُمثّل **العقد المعماري المجمّد وغير القابل للتغيير (Immutable Architectural Contract)** لنظام ImportFlow ERP (Sorour Logistics)، متوافقاً 100% مع الإصدار المرجعي المعتمد **2.5.1 (`main`)**.

### ⚠️ القواعد الصارمة الملزمة لفرق العمل:
1. **المرجع الوحيد (Single Source of Truth):** فرع `main` (إصدار 2.5.1) هو المرجع الحصري لجميع المسميات الظاهرة، الأكواد الداخلية، ترقيم المراحل، والخطوات التشغيلية.
2. **منع التعديل المتوازي (Parallel Team Guard):** نظراً لوجود فرق برمجية تعمل بالتوازي على المشروع، يُمْنَع منعاً باتاً تعديل أي اسم معتمد، أو كود داخلي (`STEP_*`, `PHASE_*`, `BP-*`)، أو مسار API، أو اسم جدول/حقل تم اعتماده في 2.5.1.
3. **عدد المراحل ستة فقط:** المراحل التشغيلية الكبرى محصورة حصراً من `PHASE_1` إلى `PHASE_6`. لا وجود لـ `PHASE_7` أو `PHASE_8` أو `PHASE_9` كمراحل في دورة الحياة.
4. **عدد الخطوات 25 خطوة:** خطوات دورة الحياة في مصفوفة `ORDERED_STEP_CODES` محصورة بـ 25 خطوة مرتبة (`STEP_01` إلى `STEP_21` شاملة الخطوات الفرعية لـ `STEP_08`).
5. **شاشات الواجهة ليست خطوات تشغيلية:** أرقام الشاشات في `home_screen_registry.dart` (مثل: 51، 65، 70، 71، 73، 74، 79، 80، 81، 82، 83، 85، 86، 87، 88، 89) هي معرّفات تنقل واجهات (UI Navigation Indices) فقط، ويُحظر تماماً إضافتها كأكواد خطوات تشغيلية في الباك إند أو تحويلها إلى `STEP_88` أو غيرها.

---

## 2. جدول المراحل التشغيلية الست المعتمدة (Canonical 6 Phases)

| رقم المرحلة | الكود الداخلي | الاسم الرسمي باللغة العربية | Official English Title | اللون | الخطوات التابعة |
|:---:|:---:|---|---|:---:|---|
| **1** | `PHASE_1` | **المرحلة الأولى: التخطيط والدراسات المسبقة** | **1. Pre-Planning & Studies** | `#D97706` | `STEP_01`, `STEP_02`, `STEP_03` |
| **2** | `PHASE_2` | **المرحلة الثانية: بداية الشحنة** | **2. Shipment Initiation** | `#3498DB` | `STEP_04`, `STEP_05` |
| **3** | `PHASE_3` | **المرحلة الثالثة: حجز الشحن والتدقيق المستندي المبدئي** | **3. Booking & Doc Prep** | `#16A085` | `STEP_06` إلى `STEP_09` (8 خطوات) |
| **4** | `PHASE_4` | **المرحلة الرابعة: التوثيق الرقمي والاعتماد البنكي** | **4. Digital & Banking** | `#C0392B` | `STEP_10`, `STEP_11`, `STEP_12` |
| **5** | `PHASE_5` | **المرحلة الخامسة: عمليات الميناء والتخليص الجمركي** | **5. Port Operations & Clearance** | `#8E44AD` | `STEP_13` إلى `STEP_18` (6 خطوات) |
| **6** | `PHASE_6` | **المرحلة السادسة: الاستلام المخزني والتسوية المالية** | **6. Inbound & Final Closure** | `#27AE60` | `STEP_19`, `STEP_20`, `STEP_21` |

---

## 3. مصفوفة الخطوات الـ 25 المعتمدة (Canonical 25 Steps)

| الترتيب | كود الخطوة | المرحلة | اسم الخطوة بالعربية | English Step Name | كود الإجراء المرتبط (BP) |
|:---:|:---:|:---:|---|---|---|
| 1 | `STEP_01` | 1 | دراسات ومفاضلة نولون الشحن | Freight Studies | `BP-001 Receive PO & Planning` |
| 2 | `STEP_02` | 1 | الدراسات والاستشارات الجمركية | Customs Studies | `BP-002 Freight Comparison` |
| 3 | `STEP_03` | 1 | متطلبات واشتراطات الاستيراد للشحنة | Import Regulatory Requirements | `BP-003 Tariff & Taxes Analysis` |
| 4 | `STEP_04` | 2 | اعتمادات الميزانية وسداد الموردين | Finance Approvals & Budget | `BP-004 Supplier Proforma & Advance` |
| 5 | `STEP_05` | 2 | الرقم التعريفي المبدئي للشحنة ACID | ACID Operations | `BP-005 Issue ACID` |
| 6 | `STEP_06` | 3 | حجز النولون وتأكيد الخط الملاحي | Freight Booking | `BP-006 Freight Booking & Sailing` |
| 7 | `STEP_07` | 3 | تخصيص وتوزيع الحاويات والبضائع | Freight Allocations | `BP-007 Freight Allocations` |
| 8 | `STEP_08_PO` | 3 | مطابقة الفاتورة وقائمة التعبئة مع أمر الشراء | PO & Packing Reconciliation | `BP-008 Review Draft BL & Docs` |
| 9 | `STEP_08_BL` | 3 | مراجعة واعتماد مسودة بوليصة الشحن | Draft B/L Review & Approval | `BP-008 Review Draft BL & Docs` |
| 10 | `STEP_08_MATCH` | 3 | المطابقة الذكية بين الفاتورة والبوليصة | Smart Invoice vs B/L Match | `BP-008 Review Draft BL & Docs` |
| 11 | `STEP_08_COO` | 3 | مسودة شهادة المنشأ و EUR.1 | Draft COO & EUR.1 Review | `BP-008 Review Draft BL & Docs` |
| 12 | `STEP_08_COC` | 3 | شهادات الفحص والتفتيش والمطابقة | Draft Inspection Review | `BP-008 Review Draft BL & Docs` |
| 13 | `STEP_09` | 3 | الاعتماد النهائي للمستندات الجمركية وتعديلات المورد | Docs Customs Approval | `BP-009 Approve Final Docs & Rectifications` |
| 14 | `STEP_10` | 4 | رفع ومتابعة مستندات CargoX | CargoX Follow-up / Upload | `BP-010 CargoX Digital Upload` |
| 15 | `STEP_11` | 4 | تحصيل واستلام أصول المستندات | Originals Collection | `BP-011 Collect Original Documents` |
| 16 | `STEP_12` | 4 | استخراج واعتماد نموذج 4 البنكي | Bank Form 4 | `BP-012 Issue Form 4 Fin-Approval` |
| 17 | `STEP_13` | 5 | قيد ومطابقة إقرار 46 ك.م | Customs Declaration 46 | `BP-013 Customs Declaration 46` |
| 18 | `STEP_14` | 5 | متابعة الكشف والتثمين | Clearance Follow-up | `BP-014 Customs Inspection & Valuation` |
| 19 | `STEP_15` | 5 | سحب العينات / محاضر العجز | Drawing Samples / Shortage | `BP-015 Sample Withdrawal & Shortages` |
| 20 | `STEP_16` | 5 | محاضر المعاينة والأضرار | Cargo Discrepancy / Damage | `BP-016 Damage Reports & Discrepancies` |
| 21 | `STEP_17` | 5 | الحساب والسداد الجمركي النهائي | Final Customs Calculation | `BP-017 Settle Duties & Port Taxes` |
| 22 | `STEP_18` | 5 | إدارة الغرامات وفترات السماح | Demurrage & Detention | `BP-018 Container Tracking & Demurrage` |
| 23 | `STEP_19` | 6 | إذن الإضافة والاستلام المخزني | Warehouse Receiving GRN | `BP-019 Inbound Transport & Storage` |
| 24 | `STEP_20` | 6 | تسوية التكلفة الاستيرادية الشاملة | Landed Cost Settlement | `BP-020 Landed Cost Settlement` |
| 25 | `STEP_21` | 6 | الإغلاق النهائي للملف الاستيرادي | Import File Final Closure | `BP-021 Close Import File & Archive` |

---

## 4. توزيع الشاشات والأقسام في الشريط الجانبي (Sidebar Hub Architecture)
تتوزع شاشات التطبيق الـ 90 تحت 10 أقسام رئيسية (Hubs):
1. **البيانات والجداول الأساسية (Master Data & Tables)**
2. **تخطيط الشحنة وأوامر الشراء (Shipment Planning)**
3. **المرحلة 1: التخطيط والدراسات المسبقة (1. Pre-Planning & Studies)**
4. **المرحلة 2: بداية الشحنة والتسجيل المسبق (2. Shipment Initiation)**
5. **المرحلة 3: حجز الشحن والتدقيق المستندي المبدئي (3. Booking & Doc Prep)** — تضم شاشة الشحن الجوي رقم **88**.
6. **المرحلة 4: التوثيق الرقمي والاعتماد البنكي (4. Digital & Banking)**
7. **المرحلة 5: الميناء والتخليص الجمركي (5. Port & Clearance)**
8. **المرحلة 6: الاستلام المخزني والتسوية المالية (6. Inbound & Closure)** — تضم شاشة فواتير ومدفوعات الخدمات اللوجستية رقم **70** (استثناء معتمد نقل من المرحلة 2).
9. **استعلامات (Inquiries)**
10. **لوحة القيادة والتقارير والرقابة (Dashboard & Reports)** — تضم شاشة نبضة اليوم رقم **89**، ولوحة تتبع المراحل رقم **48**.

---

## 5. الاختبارات الحارسة الدائمة (Permanent Freeze Guards)
لضمان عدم حدوث أي انحراف معماري مستقبلاً، تم تضمين اختبارات حارسة آلية تعمل في بيئات الاختبار وخط الإنتاج:
- **الباك إند:** `tests/unit/test_naming_freeze_guard.py`
  - يتحقق من ثبات الـ 6 مراحل ومسمياتها.
  - يتحقق من ثبات الـ 25 خطوة وأكوادها وترتيبها.
  - يمنع أي محاولة لإضافة `PHASE_7..10` إلى `enum_codes.py` أو `docs/enum_codes.json`.
  - يمنع إدراج أرقام الشاشات كخطوات تشغيلية.
  - يتحقق من صحة نسب الإنجاز وحسابات `compute_file_formulas` لإقرار 46 (65.0%).
  - يتحقق من مطابقة سجل الشاشات 0..87 في `home_screen_registry.dart` ومواضع القائمة الجانبية في `home_sidebar_nav_list.dart` للمرجع A، ويفحص الاستثناءات المتفق عليها بدقة.
- **الفرونت إند:** `frontend/test/naming_freeze_guard_test.dart`
  - يتحقق من ثبات `SystemMessageRenderer.phaseTitles` على 6 مراحل حصراً.
  - يتحقق من أن `STEP_07` يُترجم حصراً إلى `Container Allocation` / `تخصيص وتوزيع الحاويات والبضائع`.
  - يتحقق من خلو `DomainEnums` من أي مراحل زائدة.
  - يتحقق من سلامة نصوص التعريب في `AppLocalizations`.
  - يتحقق من مطابقة جميع الشاشات في Registry و Sidebar للمرجع وقسم `agreed_deviations`.
- **ملف المرجع المجمّد:** `docs/frozen_reference_2_5_1.json`
  - يحتوي على البيانات المعيارية المرجعية المستخرجة من commit `57c79415` في المشروع A، مضافاً إليها قسم الاستثناءات المعتمدة `agreed_deviations` والإضافات المسموحة في B.

---

## 6. حوكمة نقل الشاشات والاستثناءات المتفق عليها (Screen Relocation Governance & Agreed Deviations)

### (أ) ضوابط نقل وتعديل مواضع الشاشات الموجودة في المرجع A:
أي شاشة مسجلة وموجودة في المشروع المرجعي ImportFlow (A) إصدار 2.5.1 يُحظر تماماً نقلها من قسمها (Hub) في القائمة الجانبية أو تعديل رقمها أو اسمها دون الحصول المسبق على **موافقة صريحة وموثقة من صاحب المشروع A**. المرجع A هو الأساس الحاكم للتطبيق، وأي تغيير أحادي يُعد انحرافاً معمارياً مرفوضاً تفشله الاختبارات الحارسة تلقائياً في الباك إند والفرونت إند.

### (ب) قائمة الاستثناءات المتفق عليها (Agreed Deviations) وإدارتها:
في حال الاتفاق المعتمد بين طرفي المشروعين على نقل موضع شاشة أو تعديل استثنائي، يُدار هذا الاستثناء عبر بروتوكول صارم وموثق برمجياً:
1. **التوثيق في المرجع المجمّد:** يتم تسجيل الاستثناء حصراً في مصفوفة `agreed_deviations` داخل `docs/frozen_reference_2_5_1.json` متضمناً:
   - `screen_index`: رقم الشاشة.
   - `screen_name`: اسم الويدجت/الشاشة.
   - `agreed_hub_en` و `agreed_hub_ar`: القسم المعتمد الجديد باللغتين.
   - `base_hub_en` و `base_hub_ar`: القسم الأصلي في المرجع A.
   - `reason`: سبب الاستثناء المعتمد (مثال: "اتفاق مع صاحب A").
   - `date`: تاريخ الاعتماد.
2. **الحراسة الآلية المزدوجة (Dual-Automated Guarding):**
   - **الباك إند (`test_naming_freeze_guard.py`):** يتحقق تلقائياً من أن كل شاشة في B تطابق موضعها في A. الشاشات المسجلة في `agreed_deviations` تُستثنى من موضع A الأصلي ويتم التحقق الصارم من وجودها حصراً في القسم المتفق عليه (`agreed_hub_en`). أي استثناء غير مسجل في الملف، أو أي انحراف عن الموضع المتفق عليه، يُسقط الاختبار فوراً ويمنع الـ PR.
   - **الفرونت إند (`naming_freeze_guard_test.dart`):** يتحقق من مطابقة سجل الشاشات `home_screen_registry.dart` ومصفوفة القائمة الجانبية `home_sidebar_nav_list.dart` لجميع شاشات المرجع A وللشاشات الواردة في `agreed_deviations`.
3. **الاستثناء الحالي المعتمد الوحيد:**
   - **الشاشة 70 (`LogisticsInvoicesScreen`):** تم نقل موضعها من Phase 2 (في المرجع A المحفوظ بـ commit `57c79415` سطر 267) إلى **Phase 6 (`6. Inbound & Closure`)** بالترتيب المعتمد داخل Hub المرحلة 6: `[28]` ثم `[86]` ثم `[70]` ثم `[29]` ثم `[30]`.
4. **الإضافات المستقلة المسموحة في B:**
   - الشاشتان رقم **88** (`AirFreightScreen` في Phase 3) و **89** (`PulseScreen` في Dashboard Hub) هما إضافتان معتمدتان ومسجلتان في `allowed_b_additional_screens` داخل المرجع، ولا يُسمح بأي إضافة أخرى دون تحديث العقد المرجعي.
