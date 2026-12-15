# حزمة تسليم المبرمج — ImportFlow ERP

> **اللقطة:** 2026-12-15 ~15:05 (+02:00) · `main=43f317bb` · Alembic `e9b4c2d1f0a3` · الجلسة D · `STATUS-HANDOFF` (P11).
> **المصادر:** `git` (قراءة فقط)، و`F:\sorour_program\COORD\{DECISIONS,LEDGER}.md` و`CLAIMS/` و`LOCKS/`، وتقارير `reports_archive/wave2/` و`docs/reports/`.
> لوحة الحالة المختصرة في [`docs/STATUS.md`](../STATUS.md). أي معلومة بلا دليل مكتوب «غير موجود» أو «غير مؤكد».
> تبقى اللقطة السابقة [`docs/reports/handoff_2026_12_14.md`](../reports/handoff_2026_12_14.md) كما هي للتاريخ، وفيها حادثة `main` بنصها.

---

## 1. ملخص الموجات

| الموجة / الدفعة | المحتوى | الدمج في `main` | الوسم قبل الدمج | Alembic بعد الدمج | الدليل |
|---|---|---|---|---|---|
| Wave 1 + 2A | W1.1–W1.5، W2.1، W2.2، W2.6، W2.7 | `00582dca` (2026-12-13) | `pre-wave1-wave2a`=`998a37a2` | `c7e2f8a1b3d9` | تقارير `docs/reports/tasks/W1.*`, `W2.*` |
| Wave 2B | TEST-AUTH-FLAKE، W1.2-NORM، SEC-DEMO-TOKEN، W2.3، W2.5، W2.8، FIX-WAVE2B-REMAINING | `d78aa095` (2026-12-14) | `pre-wave2b`=`b5fc8e47` | `d8f3a1b2c4e5` | `main_merge_wave2b.md`؛ LEDGER `STRICT-MERGE-WAVE2B DONE` |
| Batch 1 | VERIFY-TOOLS، PKG-FIX، W2.9-OVR | `2f1d1ef2` | `pre-batch1`=`d78aa095` | `d8f3a1b2c4e5` | `merge_batch1.md`؛ `verify_all` مطابق (5/5، 2/2) |
| Batch 2 | FE-EXC | `b8d8b8ee` | `pre-batch2`=`2f1d1ef2` | `d8f3a1b2c4e5` | `merge_batch2.md` |
| Batch 3 | fix-known + W2.4 | **لم يُدمج** (BLOCKED) | لا يوجد `pre-batch3` | — | `merge_batch3.md`: زيادة 1 (`test_cargo_insurance_legacy_row`) |
| Batch 3b | W2.4 المرحلة 1 (`bc870d7b`) | `43f317bb` (2026-12-15 13:16) | `pre-batch3b`=`b8d8b8ee` | `e9b4c2d1f0a3` | `merge_batch3b.md`؛ `verify_all` مطابق (5/5، 2/2) |
| Batch 4 | ENV-KEY-FIX + FIX-KNOWN-TESTS (`fe4b646b`) | **جارٍ** على `integration/batch4@0196ab59` | — | بلا هجرة | LEDGER: `MERGE-BATCH-4 START` 11:33Z، وpytest 4/4 exit=0، وflutter شغال |
| W2.4 المرحلة 2 | واجهة التأمين المؤجل وحزمة البنك، وأكواد رسائل | لم يُدمج (`fix/w2-4-phase2@260a5356`) | — | بلا هجرة | LEDGER `W2.4-PHASE2 DONE @85e1c514`؛ تقرير `F:\wt\w2-4-p2\docs\reports\tasks\W2.4-PHASE2.md` (غير متتبع) |
| الموجة F (F0–F3) | ثيم v2، وخط Cairo، وواجهة إنجليزية | لم تبدأ (توجد مخرجات تخطيط فقط) | — | — | `wave_f_execution_prompts_2026_12_14.md` (غير متتبع في `main`) |

## 2. قرارات المالك وسببها

المصدر `F:\sorour_program\COORD\DECISIONS.md`. حين لا يوجد سبب مكتوب في الملف نكتب «السبب غير مسجل».

| التاريخ | القرار | السبب المسجّل |
|---|---|---|
| غير مؤرخ (قبل 12-07) | D1–D5 وCONF-04: قواعد CIF/CIP، والتأمين والشحن الحكميان، وتطبيع رموز Incoterms | السبب غير مسجل. حكم DAP/DPU/DDP الجمركي «غير محسوم» بنص D1 |
| غير مؤرخ | Flutter لا يحسب أي مبلغ مالي محلياً | قاعدة «لا حسابات مالية في Flutter» |
| غير مؤرخ | لا PR ولا دمج ولا workflow إلا بسطر GO، ولا لمس للملفات المحمية (`.agents/rules/`، `.env`، `*.db`، `version.json`) | «الفوترة قراري» |
| 2026-12-07 / 12-08 | GO-D4 (Interpretation A)، وGO-D5-LITERAL، وGO-C2 (v4 على جدولين تجريبيين)، وGO-RC-MERGED، وGO-PR25-MERGE، وGO-LOCAL-MERGE | الأخير بسبب الفوترة: دمج محلي فقط بلا push |
| 2026-12-14 | الموجة F كاملة ضمن الإصدار، مع Cairo وواجهة إنجليزية، وOD-05 خارج الإصدار | يعدّل قرار 2026-12-07. السبب غير مسجل |
| 2026-12-14 | OPERATIONS_MANAGER دور ثالث للاستثناء الجوهري، والتغليف المعتمد `package_production.py` + المثبّت، و`ShipmentUpdateLog.note` بالإنجليزية فقط | السبب غير مسجل |
| 2026-12-14 | سطور GO: W2.9-OVR، FE-EXC، W2.4، PKG-FIX، أدوات التحقق، الموجة F (بعد دمج FE-EXC وW2.4)، وENV-KEY-FIX (+ `bundle_guard`) | تحديد الملفات المسموح بها لكل مهمة |
| 2026-12-14 | GO F-PALETTE: v2 حسب `palette_tokens.md` مع استثناء `#F4F8F5` | لتحقيق تباين AA |
| 2026-12-14 | RBAC-176: «كلهم» تعني 5 أدوار، و`master_data.create/edit/delete` بقيم افتراضية، وFINANCE_OFFICER الخيار 1 | «قرار مقصود»: OPERATIONS_MANAGER يختلف عن LOGISTICS_OPERATOR بحق التعديل |
| 2026-12-14 | ENV-KEY: اعتماد الرفض عند اختلاف المفتاحين (fail-closed) مع رسالة عربية/إنجليزية، ونسخة `.env` قبل الترقية | التحقيق: لا بيانات مشفرة في القاعدة الحالية، ونسخ أكتوبر لا يفتحها أي من المفتاحين |
| 2026-12-14 | GO MERGE-BATCH-3 (fix-known ثم W2.4) بشرط `verify_all` مطابق | — |
| 2026-12-15 | GO W2.4-LEGACY-TEST، وGO W2.4-PHASE2 (إضافة أكواد فقط)، وGO W2.4-PHASE2-FIX (واجهة فقط، بلا لمس للـ backend ولا لـ `current_permissions_provider.dart`) | إصلاح ملاحظات CONTRACT-CHECK |
| **معلّق** | C2-T31 (أُغلق لاحقاً بـ GO-C2)، و**OD-06 وOD-07 وA5-03/T47** (تنتظر GO-OD) | — |

## 3. خريطة الخطر: `git diff --stat 4dd9e25c..main`

- **`4dd9e25c`** = `Merge pull request #24 … integration/2026-12-07-rc-w1` (2026-12-07).
- **الإجمالي:** 492 ملفاً، **+66,895 / −12,900**.
- الأرقام أدناه تجميع لـ `git diff --numstat` حسب المجال.

| المجال | الملفات | + / − | أعلى الملفات وزناً | مستوى الخطر |
|---|---:|---:|---|---|
| **المالية** | 36 | +3,642 / −582 | `bank_form4/bank_package_service.py` (+751)، `cargo_insurance/service.py` (+572)، `file_closure/dossier_builders.py` (+544) و`file_closure_workflow_service.py` (+54/−427)، `supplier_refunds/*` (6 ملفات جديدة، +545)، `financial_settlement/*` (+51)، `currencies/*` (+46/−5) | **عالٍ**: منطق جديد للتأمين المؤجل، وحزمة البنك، ومرتجعات الموردين، وإعادة هيكلة إغلاق الملف |
| **الجمارك** | 22 | +2,833 / −217 | `customs_clearance/service.py` (+858/−25)، `integrations/nafeza_client.py` (+616/−4)، `cargox/cargox_document_service.py` (+421/−27)، `cargox/excel_invoice_service.py` (+243/−56)، `goeic/model.py` (+244)، `compliance/service.py` (+93/−82)، `incoterms_matrix.py` (+12/−1) | **عالٍ**: الوعاء الجمركي وتكامل نافذة وCargoX |
| **الصلاحيات** | 1 مباشر | +215 / −0 | `modules/auth/seed_rbac.py` (+215). وتوجد تعديلات `require_permission` داخل routers الوحدات (W1.5، W2.8، W2.9) محسوبة ضمن مجالاتها | **متوسط إلى عالٍ**: `seed_rbac` يحتاج backup قبل الإنتاج (قرار RBAC-176) |
| **قاعدة البيانات** | 12 | +1,378 / −9 | 8 هجرات Alembic (+616)، `common/record_version.py` (+393)، `common/concurrency.py` (+323/−5)، `utils/db_safety.py` (+43/−3)، `database/models.py` (+3/−1) | **عالٍ**: 8 هجرات أمامية على القاعدة الحية، وقفل تفاؤلي |
| **التغليف** | 7 | +209 / −19 | `scripts/release/runtime_files_manifest.json` (+95)، `settings.py` (+40/−3)، `build_backend_exe.py` (+29)، `package_production.py` (+26/−7)، `requirements.txt` (−8)، `.env.example` (+9/−1) | **متوسط** |

**الهجرات الثماني** (بالترتيب الأبجدي للملفات):
- `8dc741adca85` whitelist dynamic fields
- `a1b2c3d4e5f7` ETA source
- `c7e2f8a1b3d9` doc versions/certs
- `d8f3a1b2c4e5` external tracking/bank link
- `e9b4c2d1f0a3` deferred cargo insurance
- `f9a1b2c3d4e5` optimistic locking
- `g1a2b3c4d5e6` PO linkage
- `w11a2b3c4d5e6` supplier refunds/SWIFT

**ما ينتظر الدمج وما زال خارج `main`:**
- **Batch 4** (16 ملفاً، +1,271/−200): `settings.py` (+181)، `utils/crypto_utils.py` (+252)، `utils/db_safety.py` (+122)، `installer/importflow_setup.iss` (+86)، `scripts/release/bundle_guard.py` (+20). **خطر عالٍ على مفاتيح التشفير و`.env`.**
- **W2.4 المرحلة 2** (29 ملفاً، +3,292/−254): واجهة فقط، بالإضافة إلى `modules/common/system_messages.py` (إضافة أكواد).

**ملف محمي:** `.agents/rules.md` (+1) في `dee8b934` (2026-12-10). هذا الـ commit موجود أصلاً في `origin/main`. وجود سطر GO له «غير مؤكد».

## 4. المشاكل المعروفة

1. **إخفاقات مؤقتة مسجلة على `main`** في `scripts/ci/known_failures.json`: 5 اختبارات pytest (COO CCPIT، و`backup_guard`، و3 في `frozen_paths`) و2 Flutter (`dynamic_report_templates`، و`freight_quotations_comparison_table`). Batch 4 يزيلها كلها. ولهذا يقول `verify_all` «مطابق (5/5، 2/2)» على `main` الحالي.
2. **Batch 4 لم يُحسم بعد**، وقفل `heavy.lock` مع الجلسة A.
3. **W2.4 المرحلة 2:**
   - دفعة الإصلاح (4 commits) بلا سطر `DONE` في LEDGER.
   - `api_error_text.dart` يقرأ `code` و`error_code` معاً لأن الـ backend لم يوحّد المفتاح.
   - 3 ملفات `frontend/windows/flutter/generated_plugin*` معدّلة وغير ملتزمة في `F:\wt\w2-4-p2` و`F:\wt\integration-batch4`.
4. **`integration/batch3@18dd569d` يتيم:** موقوف ومستبدل بـ 3b + 4، وغير محذوف.
5. **أدلة غير متتبعة في git:**
   - `.gitignore:44` (`reports/`) يتجاهل `docs/reports/`، فتقارير `W2.4.md` و`W2.4-PHASE2.md` و`merge_batch*.md` موجودة على القرص فقط (الملتزم منها 12 تقريراً بالقوة).
   - في `main` ملفات غير متتبعة: `docs/dictionary/`، و`docs/plans/f0_inventory.md`، و`palette_preview.html`، و`rules_audit_2026_12_13.md`، و`wave_f_execution_prompts_2026_12_14.md`، و`history/2026-12-14.md`.
6. **`origin/main` متأخر 108 commit.** لا نسخة بعيدة لأي عمل منذ 2026-12-11.
7. **حادثة `main` (2026-12-14):** تعديلات من كاتب مجهول على 5 ملفات، أُعيدت بقرار المالك، والـ patch محفوظ في `F:\sorour_program\COORD\main_dirty_snapshot_2026_12_14\main_dirty.patch`. النص الكامل في `handoff_2026_12_14.md` §4.
8. **قيود دومين باقية:**
   - حكم DAP/DPU/DDP الجمركي غير محسوم (D1).
   - OD-05 خارج الإصدار.
   - جرد الإصدار `docs/release-inventory` مبني على `2f1d1ef2` وصار قديماً.

## 5. أوامر التشغيل

المرجع: `.agents/rules.md` §2.3–2.5، و`scripts/ci/guardrails.py`، و`scripts/ci/verify_all.py`، و`COORD/run_safe.ps1`.

```powershell
# التشغيل اليومي (Backend على 127.0.0.1:28080)
python scripts/daily_backup.py --test
python -m uvicorn main:app --host 127.0.0.1 --port 28080 --reload
# Flutter
cd frontend; flutter run -d windows

# أي تجربة: على نسخة مؤقتة من القاعدة، وليس على sorour_logistics.db
Copy-Item sorour_logistics.db $env:TEMP\dev_copy.db; $env:DATABASE_PATH = "$env:TEMP\dev_copy.db"

# قبل الإبلاغ عن جدول أو عمود ناقص
python scripts/check_schema_drift.py

# البوابة السريعة
python scripts/ci/guardrails.py pr-gate --base <ref>

# التحقق الكامل (يأخذ heavy.lock، وDATABASE_PATH مؤقت)
powershell -File F:\sorour_program\COORD\run_safe.ps1 -Session <A|B|C> -- python scripts/ci/verify_all.py --session <A|B|C> --base <ref> --json <out.json>
```

- **التغليف:** المعتمد `package_production.py` + المثبّت (`installer/importflow_setup.iss`، و`Build_Installer_EXE.bat`). المعاملات الدقيقة لأمر البناء **غير مؤكدة**؛ راجع `docs/plans/cto_first_release_checklist.md`.

## 6. خطوات الرجوع

> [!CAUTION]
> `reset --hard` ممنوع على الجلسات، والرجوع قرار المالك وحده. خذ نسخة من `sorour_logistics.db` و`-wal` و`-shm` قبل أي رجوع.

| الرجوع إلى | الوسم / SHA | Alembic المقابل |
|---|---|---|
| قبل Batch 3b (إلغاء W2.4 م1) | `pre-batch3b` = `b8d8b8ee` | `d8f3a1b2c4e5` |
| قبل Batch 2 | `pre-batch2` = `2f1d1ef2` | `d8f3a1b2c4e5` |
| قبل Batch 1 | `pre-batch1` = `d78aa095` | `d8f3a1b2c4e5` |
| قبل Wave 2B | `pre-wave2b` = `b5fc8e47` | `c7e2f8a1b3d9` |
| قبل Wave 1 + 2A (= `origin/main`) | `pre-wave1-wave2a` = `998a37a2` | غير مؤكد |

1. **الكود (الطريقة غير الهدّامة، وهي المفضلة):** على فرع جديد من `main`، نفّذ `git revert -m 1 <merge-sha>` لكل دمج بالترتيب العكسي:
   - `43f317bb`
   - ثم `b8d8b8ee`
   - ثم `2f1d1ef2`
   - ثم `d78aa095`
   
   بعدها `verify_all`، ثم الدمج عبر برومت دمج.
2. **القاعدة:** جرّب الرجوع على نسخة أولاً، مثلاً `alembic downgrade d8f3a1b2c4e5` لإلغاء `e9b4c2d1f0a3` (10 أعمدة في `cargo_insurance_certificates`)، ثم شغّل `check_schema_drift.py`. وفي الإنتاج: الأفضل استعادة نسخة القاعدة المأخوذة قبل الترقية (`backups/pre_install_*` و`pre_migrate_*`) بدل الـ downgrade.
3. **`.env`:** التصميم لا يحذف `.env` ولا يكتب فوقه أبداً. النسخ في `backups/pre_install_*` و`pre_migrate_*`، ونسخة التحقيق في `F:\env_backup_2026_12_14`. هذا ينطبق بعد دمج Batch 4 فقط.
4. **مثبّت سابق:** خطوات ترقية المثبّت ورجوعه اليدوية موثقة في `FIX-KNOWN-TESTS.md` (تجربة 4 / R2m) على `test/fix-known-failures`.

## 7. أسئلة للمبرمج

1. **ENV-KEY (fail-closed):** هل رسالة الرفض عند اختلاف المفتاحين كافية للعميل؟ ونحتاج تنفيذ تجربة الترقية من `Program Files` في Sandbox (تجربة 4) قبل الإصدار.
2. **حزمة البنك والتأمين المؤجل:** هل تتسق مع D1–D5 وCONF-04 في الوعاء الجمركي وتكلفة الوصول؟ لا يوجد تقرير مراجعة جمركية مستقل للمرحلة 2 (غير موجود).
3. **توحيد كود الخطأ:** هل نوحّد مفتاح الخطأ في الـ backend (`code` مقابل `error_code`) بدل الحل المزدوج في `api_error_text.dart`؟
4. **RBAC-176:** ما أثر الخيار 1 لـ FINANCE_OFFICER؟ وما خطة تشغيل `seed_rbac` على قاعدة الإنتاج بعد backup؟
5. **`ShipmentUpdateLog.note` بالإنجليزية فقط:** هل نحتاج ترحيلاً للملاحظات العربية الموجودة؟ (غير موجود في أي تقرير.)
6. **سياسة الـ commit:** ملفات `generated_plugin*` المعدّلة في الـ worktrees، هل نلتزم بها أم نتجاهلها؟ وهل نلتزم بالتقارير المتجاهَلة في `docs/reports/`؟
7. **الرفع:** ما خطة رفع الـ 108 commit إلى `origin` (PR واحد أم دفعات)، مع وجود قرار «لا PR بلا GO»؟
8. **الجدول الزمني:** هل نطاق الموجة F (12 دفعة F3) واقعي قبل 2026-12-31؟ (المرجع: جرد الإصدار، والتقدير فيه غير محدّث.)
