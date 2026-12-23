# تحديث نتائج خطة إصدار الموجة F والمتبقي منها — `RELEASE-INVENTORY`

- **Task ID:** `RELEASE-INVENTORY-UPDATE`
- **التاريخ:** `2026-12-15 22:40` توقيت القاهرة (`2026-12-15T20:40Z`)
- **المرجع السابق:** [`release_inventory_2026_12_14.md`](release_inventory_2026_12_14.md)
- **الخطة الموثقة:** `docs/plans/wave_f_execution_prompts_2026_12_14.md` (`P1`–`P16`)
- **الوضع:** قراءة فقط للكود والاختبارات والقاعدة؛ كتابة هذا التقرير فقط في `F:\wt\release-inventory`.

---

## 1. لقطة الحالة الحالية

| البند | الحالة عند 2026-12-15 22:40 | الدليل |
|---|---|---|
| رأس `main` المحلي | `4115caa3fd0bb7289aa20857f60b78d3b7a39a82` (`merge: Batch 4 (test/fix-known-failures)`) | `git rev-parse main`؛ `LEDGER.md:281` |
| رأس Alembic على `main` | `e9b4c2d1f0a3` (رأس واحد، `down_revision = d8f3a1b2c4e5`) | `docs/reports/merge_batch4.md`؛ `LEDGER.md:266,281` |
| `known_failures.json` | **`0 / 0`** (صفر pytest وصفر Flutter) — تم حذف جميع الأعطال المؤقتة السبعة | `LEDGER.md:240,281`؛ `docs/reports/tasks/FIX-KNOWN-TESTS.md` |
| الوسوم المرجعية | `pre-wave2b@b5fc8e47` · `pre-batch1@d78aa095` · `pre-batch2@2f1d1ef2` · `pre-batch3b@b8d8b8ee` · `pre-batch4@43f317bb` | `git tag --list 'pre-*'` |
| الجلسة A (الدمج) | **شغالة الآن:** `MERGE-BATCH-5` لدمج `fix/w2-4-phase2` (`75a52ef2`) عبر `integration/batch5` (`2b625334`)؛ تعمل `pytest_shard_3.xml` تحت `heavy.lock` منذ `20:22:38Z` (PID 19816) | `LEDGER.md:283–291`؛ `LOCKS/heavy.lock` |
| الجلسة B | أنهت `W2.4-PHASE2` و`FIX-W2.4-PHASE2` على `fix/w2-4-phase2@75a52ef2` (41/41 اختبار Flutter، `analyze` نظيف)؛ حالياً في انتظار نتيجة Batch 5 | `LEDGER.md:282`؛ `docs/reports/tasks/W2.4-PHASE2.md` |
| الجلسة C | `ENV-KEY-FOLLOWUP` على فرع `fix/env-key-followup` في `F:\wt\env-followup`: كود واختبارات وتقرير مسودة مكتوبة، و3 ملفات معدلة غير ملتزمة، ومتوقفة عن التشغيل لحين انتهاء Batch 5 | `LEDGER.md:285`؛ `git -C F:/wt/env-followup status --short` |
| الجلسة D / `STATUS-HANDOFF` | أنهت تحديث `docs/STATUS.md` وإنشاء `docs/handoff/README.md` على فرع `docs/status-handoff@d867d34f` (غير مدموج في `main` بعد) | Commit `d867d34f` |

---

## 2. نتائج الخطة `P1`–`P16` بعد التحديث

| البرومت | المهمة | الحالة الحالية | SHA الدمج / الرأس | نتيجة التحقق | التقرير / الملاحظة |
|---|---|---|---|---|---|
| **P1** | `FIX-WAVE2B-REMAINING` | **مدمج في `main`** | `2b2125c6` → `d78aa095` | `pr-gate=2525/2525`؛ وقتها 5+2 مرجعية فقط | `docs/reports/integration_wave2b.md` |
| **P2** | `STRICT-MERGE-WAVE2B` | **مدمج في `main`** | `d78aa095` | تطابق `tree`؛ الأدوار 4/4 | `docs/reports/main_merge_wave2b.md` |
| **P3** | `DICT-EN` + `GLOSSARY-FIELD-PACK` | **منتهٍ على فرع / غير مدموج** | `docs/glossary-pack@d78a8ee2` | 4,022 موضعاً (`3,476` فريداً) + حزمة قرارات 321 مصطلحاً؛ بانتظار اعتماد المالك | `docs/dictionary/terms_en.csv` (غير متتبع) + `docs/dictionary/glossary_decisions.md` |
| **P4** | `F0-INVENTORY` | **منتهٍ محلياً (غير متتبع)** | — | جرد 74 مجلد ميزة + 12 دفعة F3 + الشاشتان التجريبيتان | `docs/plans/f0_inventory.md` |
| **P5** | `W2.9-OVR` | **مدمج في `main`** | `7ef085ba` → `2f1d1ef2` (Batch 1) | `pr-gate=2025/2025`؛ الأدوار الثلاثة الفعالة | `LEDGER.md:175` + `merge_batch1.md` |
| **P6** | `FE-EXC` | **مدمج في `main`** | `a71abd57` → `b8d8b8ee` (Batch 2) | `66/66` اختبار Flutter؛ `ratchet=PASS` | `docs/reports/tasks/FE-EXC.md`؛ `LEDGER.md:223` |
| **P7** | `PKG-FIX` | **مدمج في `main`** | `104a1823` → `2f1d1ef2` (Batch 1) | `pr-gate=1865/1865` | `docs/reports/tasks/PKG-FIX.md` |
| **P8** | `W2.4` (مرحلتان) | **م1 مدموجة؛ م2 في الدمج الآن** | م1: `bc870d7b` → `43f317bb` (Batch 3b)؛ م2: `75a52ef2` في `integration/batch5@2b625334` | م1: `297/297` مستهدف و`pr_gate=2249/2249` بعد إصلاح R1/R2؛ م2: `41/41` Flutter و`analyze=0` | `docs/reports/reviews/W2.4-review.md` + `docs/reports/tasks/W2.4-PHASE2.md` (على القرص، غير ملتزم بسبب `.gitignore`) |
| **P9** | `VERIFY-TOOLS` | **مدمج في `main`** | `17f5bb98` → `2f1d1ef2` (Batch 1) | `pr-gate=1742/1742`؛ ratchet `2/2` | `docs/reports/tasks/VERIFY-TOOLS.md` |
| **P10** | `MERGE-BATCH` (متكرر) | **4 دفعات مدموجة + Batch 5 جارية** | Batch 1 `2f1d1ef2` · Batch 2 `b8d8b8ee` · Batch 3b `43f317bb` · Batch 4 `4115caa3` | Batch 4: `verify_all=مطابق (0/0, 0/0)` و`pr-gate` ناجح | Batch 3 الأصلية (`18dd569d`) توقفت عند `test_cargo_insurance_legacy_row` واستُبدلت بـ 3b |
| **P11** | `STATUS-HANDOFF` | **منتهٍ على فرع وغير مدموج** | `docs/status-handoff@d867d34f` | قراءة فقط؛ لقطة على `43f317bb` | `docs/STATUS.md` و`docs/handoff/README.md` |
| **P12** | `F1-T61` (الثيم) | **لم تبدأ** | — | شرط البدء المكتوب في `DECISIONS.md:68`: بعد دمج W2.4 بمرحلتيه | **تغيير جوهري:** قرار `DECISIONS.md:69` يفرض بقاء الشكل الحالي افتراضياً وإضافة v2 كثيم اختياري قابل للتبديل |
| **P13** | `F2-T62` (الشاشتان التجريبيتان) | **لم تبدأ** | — | تنتظر دمج F1 | `ImportFilesScreen` + `NafezaAcidScreen` مقترحتان في F0 |
| **P14** | `F3-PREP` (مفاتيح الإنجليزي) | **لم تبدأ** | — | تنتظر GO على F2 واعتماد الـ 321 مصطلحاً | `docs/dictionary/terms_en.csv` |
| **P15** | `F3` (12 دفعة) | **لم تبدأ** | — | تنتظر دمج F3-PREP | 73 مجلد ميزة غير متقاطع في `f0_inventory.md` |
| **P16** | `FINAL-VERIFY` والبناء | **لم تبدأ** | — | تنتظر آخر دفعة F3 + موافقة المالك على البناء | — |

### مهام إضافية ظهرت بعد توثيق الخطة

| المهمة | الفرع / الرأس | الحالة | المتبقي |
|---|---|---|---|
| `RBAC-176-PLAN` | `docs/rbac-plan@77332cb9` | الخطة مكتملة ومعتمدة مبدئياً (`DECISIONS.md:60,62`) | تنفيذ المصفوفة على دفعات بعد دمج W2.4 م2، وسطور GO لكل دفعة لم تُكتب بعد |
| `ENV-KEY-FOLLOWUP` | `fix/env-key-followup` (في `F:\wt\env-followup`) | كود + اختبارات + مسودة تقرير مكتوبة (3 ملفات غير ملتزمة) | تشغيل تحقيق `installed_app` على نسخة مؤقتة + `pytest` مستهدف بعد إغلاق Batch 5 |
| `F-PALETTE-DECISION` / `DESIGN-GALLERY` | `docs/palette-decision@13cafb2a` · `docs/palette-preview@2aea1a31` | معاينات HTML مكتملة | قرار `DECISIONS.md:69` الأحدث لم يحسم بعد أي لوحة v2 (`palette_tokens` أم `token_map`) |
| `W2.4-P2-PLAN` | `docs/w24-p2-plan@ed63470b` | منتهٍ | غير مدموج في `main` |

---

## 3. نسبة الإنجاز المحدثة

- **مدمج بالكامل في `main`:** **6 برومتات كاملة من 16 (37.5%)** (`P1`, `P2`, `P5`, `P6`, `P7`, `P9`) + المرحلة 1 من `P8`. بمجرد إغلاق Batch 5 تصبح **7 من 16 (43.8%)** مدموجة بالكامل.
- **منتهٍ ومتحقق (مدموج أو على فرع):** **10.5 من 16 ≈ 65.6%** (تشمل `P3`, `P4`, `P8` بمرحلتيه, `P11`, ودفعات `P10` المنفذة).
- **المسار الوظيفي (`P1`–`P11`):** **≈ 90%**؛ لم يتبقَ منه سوى إغلاق Batch 5، و`ENV-KEY-FOLLOWUP`، ودمج فروع التوثيق، وقرار دفعات RBAC-176.
- **مسار الموجة F والإطلاق النهائي (`P12`–`P16`):** **0%** تنفيذاً؛ لم يبدأ `F1` بعد.

---

## 4. المتبقي وما يحتاج قرار المالك

### أ. المتبقي التنفيذي بالترتيب
1. إنهاء `MERGE-BATCH-5` (دمج `W2.4` مرحلة 2 في `main`).
2. إكمال `ENV-KEY-FOLLOWUP` (الجلسة C) واختباره ودمجه.
3. تنفيذ دفعات `RBAC-176` بعد كتابة سطور GO لها.
4. تحديث `F1-T61` لتصبح «ثيم v2 إضافي قابل للتبديل مع بقاء الحالي افتراضياً» ثم تنفيذها.
5. `F2` (شاشتان تجريبيتان + موافقة المالك) ← `F3-PREP` ← `F3` (12 دفعة) ← `FINAL-VERIFY` ← البناء ← التحقق على جهاز نظيف.

### ب. قرارات معلّقة على المالك
1. **لوحة ألوان v2:** اختيار `palette_tokens` أو `token_map` أو دمجهما في ظل قرار الثيم الاختياري (`DECISIONS.md:69`).
2. **اعتماد الـ 321 مصطلحاً:** مراجعة حزمة `docs/dictionary/glossary_decisions.md` قبل `F3-PREP`.
3. **سطور GO لدفعات `RBAC-176`:** تحديد الملفات لكل دفعة من قسم 5 في `docs/plans/rbac_176_final_plan.md`.
4. **دمج فروع `docs/*` والملفات غير المتتبعة:** `docs/release-inventory`, `docs/status-handoff`, `docs/glossary-pack`, `docs/rbac-plan`, `docs/palette-decision`, `docs/palette-preview`, `docs/w24-p2-plan`، بالإضافة إلى الملفات المحلية غير المتتبعة في `F:\Sorour_Logistics`.
5. **ملاحظة تقنية مهمة:** تقارير `docs/reports/merge_batch2.md` إلى `merge_batch4.md` و`docs/reports/tasks/W2.4-PHASE2.md` موجودة على القرص فقط وغير ملتزمة في git لأن `.gitignore` يتجاهل مسار `reports/`؛ تحتاج `git add -f` عند الدمج.
6. **مهام ما قبل الإنتاج اليدوية:** إلغاء مفتاح Gemini القديم، نسخة احتياطية من قاعدة الإنتاج ثم `upgrade` و`seed_rbac`، إقفال `ALLOW_DEV_AUTH_BYPASS` وضبط `NAFEZA_WEBHOOK_SECRET`، تجربة `STEP_08_COC` / `STEP_08_COO` / `STEP_11`، واختبار النسخة على جهاز نظيف.
