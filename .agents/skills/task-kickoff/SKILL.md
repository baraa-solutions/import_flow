---
name: task-kickoff
description: >-
  بروتوكول بدء المهمة الرسمي لـ ImportFlow ERP.
  يُفعَّل بكتابة /roll قبل أي مهمة تطويرية.
  يُحمِّل Zero-Trust Auditor + Flutter Engineering Rules + Self-Audit Checklist
  + Parallel Sub-Agent Protocol، ويُهيّئ فرع Git نظيف، ويُعلن وضع المستودع.
  للإنتاج والـ Release استخدم /انتاج بدلاً من هذا.
triggers:
  - /roll
  - /kickoff
  - /start-task
---

# 🚀 /roll — Task Kickoff Protocol

> قبل أي مهمة تطويرية اكتب:
> ```
> /roll <وصف المهمة>
> ```
> **مثال:** `/roll إصلاح محرك الاستخراج — 7 أصناف بدلاً من 13`

---

## STEP 1 — Zero-Trust Pre-Audit 🔎

### المبادئ الثلاثة (Core Principles)

**① مبدأ انعدام الثقة (Zero-Trust Auditing)**
لا تفترض أن الميزة جاهزة لمجرد وجود كود مكتوب أو رسائل Git تدعي الإنجاز.
الجاهزية = تتبع مسار القيمة من المدخل إلى الشاشة خطوة بخطوة.

**② الصراحة الجراحية (Radical Candor)**
يُمنع منعاً باتاً: "الميزة مكتملة بنجاح" طالما جزء واحد غير متصل.
حدّد الموضع والخلل بدقة:
> ✅ "الحسابات مدمجة في محرك الشحن، لكنها غير معروضة في خانة CBM — تحتاج ربطاً مباشراً بين الـ Widget والحقل."

**③ التحقق من الربط الحي (Live Wiring Verification)**
```
[User Input / Button]
  ➔ [State / Event Handler]       ← متصل؟
  ➔ [Business Logic / API]        ← يمرر البيانات؟
  ➔ [UI Widget / View]            ← يعكس النتيجة فوراً؟
     NO hardcoded mocks. NO stale cache.
```
إذا الأرقام ثابتة أو State لا تُحدّث الشاشة فوراً → **"غير مكتملة الربط"**.

### بروتوكول تقرير الجاهزية (Output Audit Format)

```
الحالة الفعلية:
  [مكتملة ومربوطة بالكامل / مكتملة جزئياً / مفقودة الربط]

مسار البيانات المحقق (Data Flow Path):
  [مسار القيمة من المدخل إلى الشاشة]

ما تم ربطه بنجاح:
  [أسماء الدوال/المكونات المتصلة فعلياً]

الفجوات والنواقص بدقة (Missing Links):
  [الشاشة/الدالة/الجدول/الحقل المحدد + ما يحتاجه للعمل]
```

### أسئلة Pre-Audit (أجب عليها قبل لمس الكود)

```
① ما الملفات التي تمس هذه المهمة بالضبط؟
② هل تمس: أموال / جمارك / auth / shared registries؟
   → إذا نعم: توقف واسأل المستخدم أولاً
③ ما السلسلة الكاملة (Wiring Chain) التي يجب التحقق منها؟
④ هل هناك hardcoded values أو stale state في الكود الحالي؟
```

---

## STEP 2 — Git Sync & Branch Creation 🌿

```cmd
cd f:\Sorour_Logistics
git status
```
**إذا غير نظيف:** توقف واسأل المستخدم.

```cmd
git fetch origin --prune
git switch main
git pull --ff-only origin main
git switch -c <type>/<task-name>
```

| النوع | مثال |
|-------|------|
| `fix/` | `fix/po-extractor-dedup-13-to-7` |
| `feat/` | `feat/vendor-quality-bilingual` |
| `refactor/` | `refactor/cbm-screen-decompose` |
| `test/` | `test/smart-extract-two-pass` |
| `docs/` | `docs/api-contract-update` |

---

## STEP 3 — Task Classification & Scope 📋

```
📋 تصنيف المهمة:
  النوع:    [fix / feat / refactor / test / docs]
  الطبقة:   [Backend فقط / Flutter فقط / Full-Stack / اختبارات فقط]
  الخطورة:  [منخفضة / متوسطة / عالية (تمس أموال/auth)]

📁 الملفات المستهدفة:
  Backend:  modules/<name>/{model,schemas,service,router}.py
  Flutter:  frontend/lib/features/<name>/{screens,widgets,providers}/

🧪 اختبارات مطلوبة:
  Backend:  tests/unit/test_<module>.py
  Flutter:  frontend/test/<feature>_test.dart

⛔ لا تلمس (محمية بـ GUARDRAILS):
  .agents/rules/   .env   *.db   *.sqlite   version.json
```

---

## STEP 4 — Flutter Engineering Rules 🎨

### Rule 1: Architecture & 400-Line Limit

```
Presentation:  features/<module>/widgets/,  screens/
State:         features/<module>/providers/   (Riverpod)
Data:          core/network/,  features/<module>/models/
```
حد أقصى **400 سطر** لأي ملف Dart. عند 350 → فكّك فوراً:
`HeaderSection` | `FilterToolbar` | `DataCards/Table` | `SummaryFooter` | `DialogActions`

### Rule 2: Screen Classification

| Type | الوصف | Scaffold |
|------|--------|----------|
| **A** | Operational Stage & Lifecycle | `VerticalStageScaffold` + `stageCode` + `headerColor` |
| **B** | Master Data & List Registry | `Scaffold` + `PageHeader` (54px) + `MetricCardStrip` + `EnterpriseDataTable<T>` |
| **C** | Deep Inspection & Audit Dossiers | Split-pane + synchronized timeline |

**Type A — Zone A Header (ترتيب إلزامي):**
1. Skip Step (`AppButtonVariant.outline`, Orange)
2. Stop Shipment (`AppButtonVariant.danger`, Crimson)
3. Clone / Copy (إن وُجد)
4. AI Assistant (`Icons.auto_awesome`, Emerald)
5. Live Refresh (`Icons.refresh`) ← **إلزامي في كل الشاشات**
6. `BackToDashboardButton()` ← **دائماً الأخير**

### Rule 3: Canonical Widget Canon

```dart
import 'package:frontend/core/widgets/widgets.dart'; // ← المصدر الوحيد

// ✅ Buttons
AppButton(variant: AppButtonVariant.primary)   // cobalt
AppButton(variant: AppButtonVariant.outline)   // secondary
AppButton(variant: AppButtonVariant.danger)    // crimson

// ✅ Dropdowns, Inputs, Dates
SearchableDropdownField<T>(...) | CustomTextField(...) | AppDatePickerField(...)

// ✅ Wrapping
SelectionArea(...)   // كل شاشة/dialog/جدول/حاسبة

// ✅ Dialogs & Feedback
AppConfirmDialog.showDelete(...) | AppConfirmDialog.showToggleActive(...)
AppTheme.snackBar(context, msg, severity: AppSeverity.info|warning|error)
AppLoadingState() | AppEmptyState() | AppErrorState()

// ❌ FORBIDDEN
ElevatedButton | TextButton | DropdownButtonFormField
raw showDatePicker | Colors.blue | Colors.grey | Color(0x...)
```

### Rule 4: Design Tokens & Density

```dart
AppTheme.cobalt   | AppTheme.emerald | AppTheme.crimson
AppTheme.orange   | AppTheme.charcoal
AppTheme.surfaceOf(context) | AppTheme.textPrimaryOf(context)

ref.watch(displayDensityProvider)              // في كل layout
DisplayDensityMode.clampFontSize(size)         // 11px minimum
// Desktop: 1366×768 | Min width: 1024px
```

### Rule 5: Bilingual RTL/LTR & Anti-Stacking

```dart
// ✅ ONLY
EdgeInsetsDirectional.fromSTEB(...) | EdgeInsetsDirectional.only(...)
// ❌ FORBIDDEN: EdgeInsets.left | EdgeInsets.right

// ✅ Pure locale: Arabic = خالص عربي | English = pure English
// ❌ FORBIDDEN: "فاتورة (Invoice)" — no dual-language stacking

// ✅ BiDi for English codes inside Arabic
Directionality(textDirection: TextDirection.ltr, child: Text('HS-5602'))
```

### Rule 6: Backend & Data Integrity

```dart
// Missing rate/HS → HTTP 422, NOT silent default 1.0 or 10%
// Approved transaction → freeze exchange_rate_snapshot + tariff_snapshot
// No money math in Flutter — backend owns ALL calculations
// Unknown values: no ?? 50.0 shown as real
```

---

## STEP 5 — Self-Audit Checklist ✅

```
[ ] Raw ElevatedButton / DropdownButtonFormField / Colors.xxx used?    → Must be NO
[ ] Any .dart file > 400 lines?                                        → Must be NO
[ ] SelectionArea wraps every screen / dialog / table?                 → Must be YES
[ ] All padding/margin use EdgeInsetsDirectional?                      → Must be YES
[ ] Screen balanced & readable at 1366×768?                            → Must be YES
[ ] Dual-language parenthetical stacking in labels?                    → Must be NO
[ ] Destructive actions guarded by AppConfirmDialog?                   → Must be YES
[ ] ref.watch(displayDensityProvider) called?                          → Must be YES
[ ] All strings via context.l10n?                                      → Must be YES
[ ] No hardcoded rates / fabricated data / invented defaults?          → Must be YES
[ ] ref.invalidate() called after every mutation?                      → Must be YES
```

---

## STEP 6 — Parallel Sub-Agent Protocol 🔀

للمهام التي تتطلب أكثر من agent:

```
Agent A → [الملفات: ...] → [الفرع: ...]
Agent B → [الملفات: ...] → [الفرع: ...]

قاعدة صارمة: لا تعارض في الملفات بين الـ Agents.
كل agent يُعلن انتهاءه بـ Zero-Trust Audit Report.
ليس لنا علاقة بمهام Trello.
```

---

## STEP 7 — Kickoff Report 📊

```
╔══════════════════════════════════════════════════════╗
║           🚀 IMPORTFLOW TASK KICKOFF REPORT          ║
╠══════════════════════════════════════════════════════╣
║ المهمة:     <وصف المهمة>                             ║
║ الفرع:      <git branch name>                        ║
║ التصنيف:    <fix/feat/refactor/test/docs>            ║
║ الطبقة:     <Backend/Flutter/Full-Stack>             ║
╠══════════════════════════════════════════════════════╣
║ ZERO-TRUST STATUS                                    ║
║ الحالة:        [مكتملة / جزئية / مفقودة الربط]      ║
║ Wiring Chain:  [سيتم التحقق خلال التنفيذ]           ║
╠══════════════════════════════════════════════════════╣
║ GUARDRAILS CHECK                                     ║
║ يمس أموال/auth؟    [نعم → أُبلّغ المستخدم / لا]     ║
║ Schema changes؟    [نعم → Alembic ready / لا]       ║
╠══════════════════════════════════════════════════════╣
║ TESTS PLAN                                           ║
║ Backend:  tests/unit/test_<module>.py                ║
║ Flutter:  frontend/test/<feature>_test.dart          ║
╚══════════════════════════════════════════════════════╝
```

---

## 🚫 Immediate Abort Conditions

```
❌ الفرع الحالي ≠ main بعد الـ pull (تعارض)
❌ المهمة تمس .agents/rules/ أو .env أو *.db
❌ money math / auth بدون إذن صريح من المستخدم
❌ Alembic migration مطلوبة بدون مراجعة المستخدم
```

---

## ✅ Done Checklist (قبل إعلان "تم")

```
[ ] الاختبارات خضراء 100% — أرقام حقيقية مُبلَّغة
[ ] Zero-Trust Wiring Chain مُتحقَّق منها بالكامل
[ ] لا hardcoded values, لا fabricated data
[ ] history/YYYY-MM-DD.md مُحدَّث (append-only)
[ ] فقط الملفات المُعلَنة في STEP 3 تم تعديلها
[ ] جاهز لـ /انتاج عند اكتمال المهمة
```

> 🏁 للإنتاج والـ Release Gate استخدم: `/انتاج`
