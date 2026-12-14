# STATUS — ImportFlow ERP (`Sorour_Logistics`)

> **آخر تحديث:** 2026-12-14 (الجلسة D — مهمة `STATUS-HANDOFF`)  
> **الفرع الحالي للتقرير:** `docs/status-handoff` (في `F:\wt\status-handoff`، غير مدمج في `main`)  
> **المصدر:** قراءة مباشرة من `git` و`F:\sorour_program\COORD\` (`DECISIONS.md`, `LEDGER.md`, `CLAIMS/`, `LOCKS/`, `main_dirty_snapshot_2026_12_14/`) وتقارير `docs/reports/` و`reports_archive/wave2/`.

---

## 1. لقطة الحالة الحالية

| البند | القيمة الفعلية | الدليل |
|---|---|---|
| `main` المحلي الحالي (`F:\Sorour_Logistics`) | `b8d8b8eed9249e376e98bbef07553f4744324c19` (`b8d8b8ee`) — `merge: Batch 2 (fix/fe-exc)` | `git rev-parse main`؛ `merge_batch2.md` |
| `origin/main` | `998a37a25dc3422d1c64ee0e6cb99f609de720fa` (`998a37a2`) — `main` متقدم بـ **102 commit** | `git rev-parse origin/main`؛ `git rev-list --count origin/main..main` |
| رأس `Alembic` على `main` | `d8f3a1b2c4e5` (رأس واحد خطي) | `alembic/versions/d8f3a1b2c4e5_w2_5_external_tracking_and_bank_link_events.py`؛ `merge_batch2.md` |
| وسم `pre-wave2b` | `b5fc8e47c6c2f3da6b5317c12a9195b769b64cad` (`b5fc8e47`) | `git rev-parse pre-wave2b` |
| وسم `pre-batch1` | `d78aa0957f0870f589bcfd110b0e7a94bef257ed` (`d78aa095`) | `git rev-parse pre-batch1` |
| وسم `pre-batch2` | `2f1d1ef2d00eed5612aa3f7aa93602abb82120b3` (`2f1d1ef2`) | `git rev-parse pre-batch2` |
| قفل التشغيل الثقيل (`heavy.lock`) | **محجوز للجلسة C** منذ `2026-12-14T21:49:01Z` (`PID 27764`) لتشغيل `pytest_shard_1.xml` | `F:\sorour_program\COORD\LOCKS\heavy.lock` |

### الفروع غير المدموجة في `main` (`git branch --no-merged main`)

| الفرع | الرأس (SHA) | الـ Worktree | الأساس (`merge-base` مع `main`) | الحالة المختصرة |
|---|---|---|---|---|
| `docs/palette-decision` | `13cafb2a` (`13cafb2a2ac18af867dbdd913d3b9304e4be1589`) | `F:/wt/palette-decision` | `b8d8b8ee` (`+1`) | أداة HTML للمقارنة واعتماد اللوحة (`palette_decision.html`) |
| `docs/rbac-plan` | `77332cb9` (`77332cb94892dec86b58eeb3ba83c6b33775059f`) | `F:/wt/rbac-plan` | `b8d8b8ee` (`+1`) | خطة الـ 176 مساراً و5 دفعات (`rbac_176_final_plan.md`)؛ تنتظر `GO RBAC-176` |
| `docs/release-inventory` | `f88dca55` (`f88dca55e4cd1a97ffd1b2c57aabd15c2e0769cc`) | `F:/wt/release-inventory` | `2f1d1ef2` (`+1`) | جرد الإصدار قبل إغلاق Batch 2 (`release_inventory_2026_12_14.md`) |
| `fix/w2-4-insurance-bank-package` | `759a7d18` (`759a7d187c394484585ca172ebb253c738352913`) | `F:/wt/w2-4` | `d78aa095` (`+3`) | المرحلة 1 + إصلاحات مراجعة R1/R2 + اختبار `LEGACY-STEP13`؛ حالة المراجعة النهائية بعد الإصلاح **غير مؤكد** |
| `test/fix-known-failures` | `253e2669` (`253e2669b610d10d58c8557c69b8bd67d7e8528f`) | `F:/wt/fix-known` | `2f1d1ef2` (`+13`) | `FIX-KNOWN-TESTS` + `ENV-KEY-FIX`؛ الجلسة C تشغّل `verify_all` الآن (النتيجة النهائية **غير مؤكد — جارٍ**) |

---

## 2. ملخص الحالة الوظيفية ومسار الإصدار

| المسار / البند | الحالة | الدليل |
|---|---|---|
| **Wave 1 + Wave 2A** (`W1.1`–`W1.5`, `W2.1`, `W2.2`, `W2.6`, `W2.7`) | **مدمج في `main`** (`00582dca`) | `main_merge_report.md` وتقارير `docs/reports/tasks/` |
| **Wave 2B** (`TEST-AUTH-FLAKE`, `W1.2-NORM`, `SEC-DEMO-TOKEN`, `W2.8`, `W2.3`, `W2.5`, `FIX-WAVE2B-REMAINING`) | **مدمج في `main`** (`d78aa095`) | `integration_wave2b.md`, `main_merge_wave2b.md` |
| **Batch 1** (`VERIFY-TOOLS`, `PKG-FIX`, `W2.9-OVR`) | **مدمج في `main`** (`2f1d1ef2`) | `merge_batch1.md`, `VERIFY-TOOLS.md`, `PKG-FIX.md`, `7ef085ba` |
| **Batch 2** (`FE-EXC`) | **مدمج في `main`** (`b8d8b8ee`) | `merge_batch2.md`, `FE-EXC.md` |
| **`ENV-KEY-FIX` + `FIX-KNOWN-TESTS`** (`test/fix-known-failures`) | **منتهٍ على فرع — قيد التحقق الشامل** | `253e2669`, `FIX-KNOWN-TESTS.md`, `ENV-KEY-INVESTIGATION.md`, `LEDGER.md:227-229` |
| **`W2.4` المرحلة 1** (`fix/w2-4-insurance-bank-package`) | **منتهٍ على فرع — ينتظر حسم المراجعة والدمج** | `759a7d18`, `W2.4-review.md`, `LEDGER.md:225-226` |
| **`W2.4` المرحلة 2** (`docs/w24-p2-plan` عند `b8d8b8ee`) | **متبقٍ** (ينتظر دمج المرحلة 1) | `F:/wt/w24-p2-plan`، `wave_f_execution_prompts_2026_12_14.md` |
| **`RBAC-176`** (5 دفعات) | **متبقٍ** (خطة جاهزة؛ ينتظر `GO RBAC-176` ودمج `W2.4`) | `77332cb9` (`rbac_176_final_plan.md`) |
| **الموجة F (`F1`, `F2`, `F3-PREP`, `F3` الـ 12 دفعة)** | **متبقٍ** (الجرد `f0_inventory.md` والقاموس `docs/dictionary/` غير متتبعين) | `f0_inventory.md`, `wave_f_execution_prompts_2026_12_14.md` |
| **`FINAL-VERIFY` + البناء الرسمي + الدفع إلى `origin/main`** | **متبقٍ** | `wave_f_execution_prompts_2026_12_14.md`؛ `DECISIONS.md` |

---

## 3. المعلّق والمنتظر لقرار المالك الآن

1. **دمج `ENV-KEY-FIX` (`test/fix-known-failures`):** ينتظر انتهاء `verify_all` الجارية مع الجلسة C ومطابقتها على `main` الحالي + سطر `GO` صريح من المالك (`DECISIONS.md:61`).
2. **اعتماد `W2.4` المرحلة 1 ودمجها:** تأكيد إغلاق مانعَي `R1`/`R2` (بعد commits `a0fb1958` و`759a7d18`) وإصدار توجيه الدمج قبل فتح المرحلة 2.
3. **إطلاق `RBAC-176`:** إصدار `GO RBAC-176` لقائمة الملفات الواردة في `rbac_176_final_plan.md` (قسم 5) بعد دمج `W2.4`.
4. **مراجعة قاموس الإنجليزي:** اعتماد الـ 321 مصطلحاً في `docs/dictionary/glossary_review.md` قبل `F3-PREP`.
5. **المعلّقات الأقدم في `DECISIONS.md:17-18`:** `OD-06` و`OD-07` و`A5-03/T47` ما زالت مسجلة تحت «قرارات معلّقة» بانتظار نصوصها تحت `GO-OD` (مع وجود وسم أرشيفي `archive/fix/od06-remove-fake-goeic-defaults`؛ حالة `C2-T31` أُغلق لها `GO-C2` ودُمج فرعها `d5e94d73` في `origin/main` وفق `branch-status-2026-12-11.md`).

> التفاصيل الكاملة والأدلة وحادثة `main` ودليل الاستئناف من الصفر موثّقة في [`docs/reports/handoff_2026_12_14.md`](reports/handoff_2026_12_14.md).
