---
name: task-kickoff
description: >-
  بروتوكول بدء المهمة الرسمي لـ ImportFlow ERP.
  يُفعَّل بكتابة /roll قبل أي مهمة تطويرية.
  يُحمِّل Zero-Trust Auditor + Flutter Engineering Rules + Self-Audit Checklist
  + Parallel Sub-Agent Protocol، ويُهيّئ فرع Git نظيف، ويُعلن وضع المستودع.
  للإنتاج والـ Release استخدم /انتاج بدلاً من هذا.
  Alternate prompts: /roll, /kickoff, /start-task.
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

اقرأ `AGENTS.md` وطبّق القسم 2 من `.agents/rules/AI_WORKFLOW.md` في مجلد المهمة الحالي.
ابدأ بفحص للقراءة فقط. لو فيه رفع أو دمج شغّال، سيب مساحة العمل الأصلية زي ما هي.
سجّل الفرع ونسخة الأساس وأي تغييرات سابقة. ما تنقلش الجلسة تلقائيًا إلى `main`.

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

لشغل Flutter طبّق القسم 5 من `.agents/rules.md` ومهارتي `ui-screen-standards` و`widget-unification`.
راجع الألوان والـ Widgets في الكود الحالي قبل التنفيذ. تجاهل بنود الواجهة لو المهمة لا تمس Flutter.

## STEP 5 — Self-Audit Checklist ✅

```
[ ] Raw ElevatedButton / DropdownButtonFormField / Colors.xxx used?    → Must be NO
[ ] Dart files over the section 5.1 limit?                              → Must be NO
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
❌ تعارض على ملفات المهمة أو عملية Git جارية في نفس مساحة العمل
❌ تعديل مسار محمي بدون تصريح صريح وفق GUARDRAILS.md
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
