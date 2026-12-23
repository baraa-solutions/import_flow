# STATUS — ImportFlow ERP

> **اللقطة:** 2026-12-15 ~15:05 (+02:00) · الجلسة D · `STATUS-HANDOFF` (P11) · قراءة فقط من `git` و`F:\sorour_program\COORD\`.
> التفاصيل والأدلة الكاملة: [`docs/handoff/README.md`](handoff/README.md). أي بند بلا دليل مكتوب «غير مؤكد».

## 1. git

| البند | القيمة | الدليل |
|---|---|---|
| `main` المحلي | `43f317bb` — `merge: Batch 3b (fix/w2-4-insurance-bank-package)` (2026-12-15 13:16) | `git rev-parse main`؛ LEDGER `MERGE-BATCH-3b DONE` |
| `origin/main` | `998a37a2` — `main` متقدم **108** commit، ولم يحدث أي push | `git rev-list --count origin/main..main` |
| رأس Alembic على `main` | `e9b4c2d1f0a3` (رأس واحد من 80 مراجعة؛ `down_revision = d8f3a1b2c4e5`) | فحص ثابت لـ `alembic/versions` على `main` |
| الوسوم | `pre-wave1-wave2a`=`998a37a2` · `pre-wave2b`=`b5fc8e47` · `pre-batch1`=`d78aa095` · `pre-batch2`=`2f1d1ef2` · `pre-batch3b`=`b8d8b8ee` | `git tag -l "pre-*"` |
| `heavy.lock` | محجوز للجلسة **A**: `flutter test` لـ `MERGE-BATCH-4` منذ `12:48:55Z` | `COORD/LOCKS/heavy.lock` |

## 2. المهام

| المهمة | الفرع @ الرأس | الحالة | المانع / الملاحظة |
|---|---|---|---|
| Wave 1 + 2A | — | مدمج `00582dca` | — |
| Wave 2B | `integration/wave2b` | مدمج `d78aa095` | — |
| Batch 1: VERIFY-TOOLS, PKG-FIX, W2.9-OVR | — | مدمج `2f1d1ef2` | — |
| Batch 2: FE-EXC | `fix/fe-exc` | مدمج `b8d8b8ee` | — |
| W2.4 المرحلة 1 | `fix/w2-4-insurance-bank-package@bc870d7b` | مدمج `43f317bb` (Batch 3b) | — |
| MERGE-BATCH-3 | `integration/batch3@18dd569d` | **BLOCKED** ثم بُدّل بـ 3b + 4 | `verify_all`: زيادة 1 (`test_cargo_insurance_legacy_row`). الفرع باقٍ ولم يُدمج |
| ENV-KEY-FIX + FIX-KNOWN-TESTS | `test/fix-known-failures@fe4b646b` | منتهٍ على الفرع (`verify_all` مطابق 0/0، و`pr-gate` 2050/2050) | ينتظر نهاية MERGE-BATCH-4 |
| **MERGE-BATCH-4** | `integration/batch4@0196ab59` | **جارٍ**: شرائح pytest الأربع exit=0، وflutter test شغال | النتيجة النهائية **غير مؤكدة**. ولا يوجد سطر GO باسمها؛ أقرب سند هو `GO MERGE-BATCH-3` |
| W2.4 المرحلة 2 | `fix/w2-4-phase2@260a5356` (+5 على `main`) | `DONE @85e1c514`، ثم 4 commits إصلاح (CONTRACT-CHECK، الساعة 14:54–14:57) | لا يوجد سطر `DONE` لدفعة الإصلاح في LEDGER (**غير مؤكد**). لا يوجد GO دمج. في الـ worktree 3 ملفات `generated_plugin*` معدّلة وغير ملتزمة |
| RBAC-176 | `docs/rbac-plan@77332cb9` | الخطة اعتُمدت مبدئياً (2026-12-14) | التنفيذ يبدأ بعد دمج W2.4 م2. سطور GO للدفعات لم تُكتب |
| GLOSSARY-FIELD-PACK | `docs/glossary-pack@d78a8ee2` | منتهٍ (321 مصطلحاً) | اعتماد المالك للمصطلحات **غير مؤكد** |
| F-PALETTE | `docs/palette-decision@13cafb2a` | منتهٍ، وعليه `GO F-PALETTE` (2026-12-14) | — |
| W2.4-P2 plan / RELEASE-INVENTORY | `docs/w24-p2-plan@ed63470b` · `docs/release-inventory@f88dca55` | منتهٍ (توثيق) | الجرد مبني على `2f1d1ef2` وصار قديماً |
| F0-INVENTORY | لا فرع (`docs/plans/f0_inventory.md` غير متتبع في `main`) | منتهٍ وغير ملتزم | يحتاج قرار commit |
| F1 → F2 → F3-PREP → F3 (12 دفعة) → FINAL-VERIFY → البناء | — | لم تبدأ | F1 مشروطة بـ «بعد دمج W2.4». شمول المرحلة 2 في الشرط **غير مؤكد** |
| STATUS-HANDOFF | `docs/status-handoff` | هذا التحديث | — |

## 3. القرارات المطلوبة من المالك

1. **MERGE-BATCH-4:** اعتماد النتيجة بعد انتهاء flutter test، وتأكيد أن `GO MERGE-BATCH-3` يغطيها (أو كتابة GO منفصل).
2. **W2.4 المرحلة 2:** برومت دمج وسطر GO بعد التحقق من commits الإصلاح الأربعة، والبتّ في ملفات `generated_plugin*` (commit أو تجاهل).
3. **RBAC-176:** سطور GO لكل دفعة بملفاتها، من قسم 5 في الخطة.
4. **الموجة F:** هل «بعد دمج W2.4» يشمل المرحلة 2؟ واعتماد الـ 321 مصطلحاً قبل `F3-PREP`.
5. **التوثيق المعلّق:** دمج فروع `docs/*` الستة، وcommit الملفات غير المتتبعة في `main` (`docs/dictionary/`، `f0_inventory.md`، `palette_preview.html`، `rules_audit_2026_12_13.md`، `wave_f_execution_prompts_2026_12_14.md`، `history/2026-12-14.md`).
6. **مصير `integration/batch3`** (موقوف ومستبدل)، و**push** الـ 108 commit إلى `origin`.
7. **معلّقات قديمة:** `OD-06` و`OD-07` و`A5-03/T47` ما زالت تنتظر نصوصها تحت `GO-OD`.
