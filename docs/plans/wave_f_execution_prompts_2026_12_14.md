# برومتات إصدار الموجة F بالترتيب — خطة التشغيل والتنفيذ

**تاريخ التوثيق:** 2026-12-14  
**المسار:** `docs/plans/wave_f_execution_prompts_2026_12_14.md`  
**الحالة:** خطة تشغيل معتمدة للتوثيق — التنفيذ يتبع ترتيب المراحل وشروط البدء لكل برومت  
**القواعد الحاكمة:** دستور الجلسات المتوازية v2 ([`parallel_sessions_execution_plan_2026_12_06.md`](parallel_sessions_execution_plan_2026_12_06.md) و`F:/sorour_program/COORD/CHARTER.md`)، و[`AGENTS.md`](../../AGENTS.md)، وقرارات المالك 2026-12-14 في `F:/sorour_program/COORD/DECISIONS.md`.  
**المراجع المرتبطة:** [`subagent_task_queue.md`](subagent_task_queue.md) (الموجة F: `T60`–`T63`)، و`docs/plans/f0_inventory.md` (مخرج `P4`)، و`docs/STATUS.md` و`docs/handoff/README.md` (مخرجات `P11`).

---

## 1. خريطة التشغيل (3 جلسات)

| المرحلة | جلسة A (الكود والدمج) | جلسة B | جلسة C |
| :---: | :--- | :--- | :--- |
| **1 (الآن)** | `P1` ثم `P2` | `P3` قاموس | `P4` جرد `F0` |
| **2 (بعد P2)** | `P5` ثم `P10` (دمج `W2.9`) ثم `P6` | `P7` PKG-FIX ثم `P8` (W2.4 مرحلة أولى) | `P9` أدوات التحقق ثم `P11` STATUS |
| **3** | بعد `P6`: `P10` (دمج FE-EXC وPKG-FIX وVERIFY) | بعد دمج FE-EXC: `P8` المرحلة الثانية، ثم `P10` لـ W2.4 | انتظار |
| **4** | `P12` F1 ثم `P10` | — | — |
| **5** | `P13` F2 ثم `P10` ثم موافقتك | — | — |
| **6** | `P14` تجهيز المفاتيح ثم `P10` | — | — |
| **7** | `P15` دفعة F3 | `P15` دفعة F3 | — |
| **8** | `P16` التحقق النهائي والبناء | — | — |

---

## 2. قواعد منع التعارض

- جلسة A هي الوحيدة التي تدمج في `main`، دمج واحد في كل مرة.
- تشغيل ثقيل واحد على الجهاز (القفل). أثناءه لا تشغّل B أو C أي اختبارات.
- كتالوج الرسائل: `FE-EXC` أولاً ثم `W2.4`.
- `app_localizations` و`app_theme` و`core/widgets`: جلسة واحدة فقط تعدّلها (`P12` و`P13` و`P14`).
- لا تبدأ مرحلة قبل ظهور نتيجة التي تسبقها.

---

## 3. فهرس البرومتات

| البرومت | المهمة (`Task-id`) | الجلسة | الفرع / Worktree | التقرير / المخرج | الاعتمادية |
| :---: | :--- | :---: | :--- | :--- | :--- |
| **P1** | `FIX-WAVE2B-REMAINING` | A | `integration/wave2b` → `F:\wt\integration-wave2b` | `docs/reports/integration_wave2b.md` + `reports_archive\wave2\` | فوراً |
| **P2** | `STRICT-MERGE-WAVE2B` | A | `main` محلي في `F:\Sorour_Logistics` | `docs/reports/main_merge_wave2b.md` | بعد نجاح P1 |
| **P3** | `DICT-EN` | B | قراءة فقط | `docs/dictionary/terms_en.csv` و`glossary_review.md` | فوراً (تحديث إضافي بعد P2) |
| **P4** | `F0-INVENTORY` | C | قراءة وgrep فقط | `docs/plans/f0_inventory.md` | فوراً |
| **P5** | `W2.9-OVR` | A | `fix/w2-9-override-role` → `F:\wt\w2-9-ovr` | `docs/reports/tasks/W2.9-OVR.md` | بعد P2 |
| **P6** | `FE-EXC` | A | `fix/fe-exc` → `F:\wt\fe-exc` | `docs/reports/tasks/FE-EXC.md` | بعد دمج P5 |
| **P7** | `PKG-FIX` | B | `fix/packaging-runtime-files` → `F:\wt\pkg-fix` | تقرير + قائمة ملفات `dist/` للتحقق اليدوي | بعد P2 |
| **P8** | `W2.4` | B | `fix/w2-4-insurance-bank-package` → `F:\wt\w2-4` | تقرير المرحلتين | مرحلة 1 بعد P2؛ مرحلة 2 بعد دمج FE-EXC |
| **P9** | `VERIFY-TOOLS` | C | `chore/verify-tools` → `F:\wt\verify-tools` | تقرير أدوات التحقق | بعد P2 |
| **P10** | `MERGE-BATCH <N>` | A فقط | `integration/batch<N>` → `F:\wt\integration-batch<N>` | `docs/reports/merge_batch<N>.md` | حسب خريطة التشغيل |
| **P11** | `STATUS-HANDOFF` | C | قراءة فقط | `docs/STATUS.md` و`docs/handoff/README.md` | بعد P2 / عند التحديث |
| **P12** | `F1-T61` | A | `feat/f1-theme` | تقرير F1 | بعد دمج W2.4 |
| **P13** | `F2-T62` | A | `feat/f2-pilot` | تقرير F2 + `docs/plans/f3_screen_recipe.md` | بعد دمج F1 + موافقة المالك قبل F3 |
| **P14** | `F3-PREP` | A | `feat/f3-keys` | تقرير F3-PREP | بعد GO على F2 |
| **P15** | `F3-<BATCH>` | A وB | `feat/f3-<BATCH>` → `F:\wt\f3-<BATCH>` | تقرير كل دفعة | بعد دمج F3-PREP |
| **P16** | `FINAL-VERIFY` | A فقط | `main` بعد آخر دفعة | تقرير التحقق النهائي | بعد دمج كل دفعات F3 |

---

## 4. البرومتات الكاملة بالترتيب

### P1: إصلاحات integration/wave2b (جلسة A)

```text
القواعد: دستور الجلسات المتوازية v2 وAGENTS.md وقرارات 2026-12-14 في DECISIONS.md سارية. ممنوع push وreset --hard وclean وrebase وحذف فروع/worktrees، وممنوع لمس sorour_logistics.db (وwal وshm). أي Python/pytest/flutter test عبر run_safe.ps1 مع DATABASE_PATH مؤقت، والتشغيل الكامل بـ -Heavy. ممنوع إضعاف اختبار أو حارس. ملف محمي أو مشترك خارج GO = وقف واكتب "يحتاج قرار المالك". الدمج في main ممنوع إلا في برومت الدمج.

Task-id: FIX-WAVE2B-REMAINING | الفرع: integration/wave2b | Worktree: F:\wt\integration-wave2b
شروط البدء: الرأس dad7d254، status نظيف، main = b5fc8e47، ولا تشغيل ثقيل نشط.

commit منفصل لكل بند:
1. modules/customs_clearance/service.py (~1108-1112): ShipmentUpdateLog.note إنجليزي بالكامل. ابحث أولاً عن كل قارئ له؛ لو العرض العربي يحتاج تغيير API أو واجهة وقف واسأل. أضف اختبار على النص المخزّن. لا تعدّل الحارس.

   fix(w2.5): store English-only note in customs clearance update log
2. test_invoice_bl_match_session_lifecycle: أثبت بدليل هل رفض 400 للبيانات الناقصة مقصود في W2.3-b. لو مقصود: بيانات كاملة للاختبار الحالي + اختبار منفصل للـ 400 بدون حذف assertions. لو غير مؤكد: وقف عند البند.

   test(w2.3): update invoice-bl lifecycle test for strict validation, add 400 case
3. extraction_match_status_chip_test.dart: حدّثه على الويدجت الحالي (Container)، الحالات الـ 8 كلها تفضل، والويدجت لا يتعدل.

   test(w2.3): update extraction match status chip tests

ثم التشغيل الشامل المتسلسل (-Heavy): الحراس، alembic heads (رأس واحد d8f3a1b2c4e5)، فحوصات الأدوار الأربعة، pytest 4 shards، flutter analyze، flutter test --no-pub بدون perf.
المقبول بالظبط:
pytest 5: test_db_safety_frozen_paths (test_runtime_paths_resolve_under_exe_dir، test_frozen_settings_env_lives_next_to_exe_and_secret_persists، test_frozen_settings_keeps_existing_env_values)، test_coo_multi_origin::test_china_ccpit_coo_box_6_and_7_formatting_and_english_words، test_db_safety_secrets::test_backup_guard_startup_import_settings_fails_closed_subprocess.
Flutter 2: dynamic_report_templates_test (SCAS and ECO) وfreight_quotations_comparison_table_test (renders quotes and award action).
أي فشل زيادة يتعاد منفرداً مرة واحدة؛ لو فضل وقف.
التقرير: حدّث docs/reports/integration_wave2b.md وانسخه لـ reports_archive\wave2\ (SHA الجديد، الـ commits، دليل البند 2، النتائج). الحالة "Ready for main merge" فقط لو 5+2. وقف.
```

### P2: الدمج الصارم لـ Wave 2B (جلسة A)

```text
القواعد: دستور الجلسات المتوازية v2 وAGENTS.md وقرارات 2026-12-14 في DECISIONS.md سارية. ممنوع push وreset --hard وclean وrebase وحذف فروع/worktrees، وممنوع لمس sorour_logistics.db (وwal وshm). أي Python/pytest/flutter test عبر run_safe.ps1 مع DATABASE_PATH مؤقت، والتشغيل الكامل بـ -Heavy. ممنوع إضعاف اختبار أو حارس. ملف محمي أو مشترك خارج GO = وقف واكتب "يحتاج قرار المالك". الدمج في main ممنوع إلا في برومت الدمج.

Task-id: STRICT-MERGE-WAVE2B | المكان: F:\Sorour_Logistics (main محلي)
<INTEGRATION_HASH> = الرأس من تقرير P1.
شروط البدء (أي فشل = وقف): التقرير "Ready for main merge"؛ main = b5fc8e47c6c2f3da6b5317c12a9195b769b64cad؛ integration/wave2b = <INTEGRATION_HASH> ونظيف وmain سلف له؛ لا تعديلات على ملفات متتبعة ما عدا DECISIONS.md (تعديل المالك) (الملفات غير المتتبعة المسموحة: docs/plans/ وdocs/dictionary/ وdocs/reports/ وreports_archive/).
التنفيذ: git tag pre-wave2b b5fc8e47 ثم git merge --no-ff integration/wave2b -m "merge: integration/wave2b (Wave 2B)". أي تعارض: git merge --abort ووقف.
التحقق: main^{tree} يساوي integration/wave2b^{tree}؛ alembic heads رأس واحد d8f3a1b2c4e5؛ guardrails.py pr-gate --base pre-wave2b؛ فحوصات الأدوار.
بعد نجاح التحقق فقط: لو DECISIONS.md معدّل، اعمل له commit منفصل وحده (docs: owner decisions 2026-12-14) حتى تراه الفروع الجديدة.
التقرير: docs/reports/main_merge_wave2b.md. وقف.
```

### P3: قاموس الإنجليزي (جلسة B، قراءة فقط)

```text
القواعد: دستور الجلسات المتوازية v2 وAGENTS.md وقرارات 2026-12-14 في DECISIONS.md سارية. ممنوع push وreset --hard وclean وrebase وحذف فروع/worktrees، وممنوع لمس sorour_logistics.db (وwal وshm). أي Python/pytest/flutter test عبر run_safe.ps1 مع DATABASE_PATH مؤقت، والتشغيل الكامل بـ -Heavy. ممنوع إضعاف اختبار أو حارس. ملف محمي أو مشترك خارج GO = وقف واكتب "يحتاج قرار المالك". الدمج في main ممنوع إلا في برومت الدمج.

Task-id: DICT-EN | اقرأ من F:\Sorour_Logistics. اكتب فقط داخل docs/dictionary/. ممنوع تعديل أي كود وممنوع تشغيل اختبارات.
1. استخرج كل النصوص العربية الظاهرة في frontend/lib: المكتوبة ثابتة، والمفاتيح الناقصة في app_localizations_en.dart. ابدأ من قائمة المصطلحات الموجودة في docs/plans لو وجدت (حوالي 1,354).
2. docs/dictionary/terms_en.csv بالأعمدة: feature_folder, file, line, arabic, proposed_key, english, needs_review.
3. مصطلحات الجمارك والشحن: استخدم المصطلح المهني (Bill of Lading, Customs Release, ACID, Form 4) وأي مصطلح غير مؤكد needs_review=yes.
4. docs/dictionary/glossary_review.md: أهم المصطلحات المحتاجة مراجعة المالك، والعدد لكل feature_folder.

بعد دمج P2 أضف النصوص الجديدة فقط. وقف.
```

### P4: جرد F0 (جلسة C، قراءة فقط)

```text
القواعد: دستور الجلسات المتوازية v2 وAGENTS.md وقرارات 2026-12-14 في DECISIONS.md سارية. ممنوع push وreset --hard وclean وrebase وحذف فروع/worktrees، وممنوع لمس sorour_logistics.db (وwal وshm). أي Python/pytest/flutter test عبر run_safe.ps1 مع DATABASE_PATH مؤقت، والتشغيل الكامل بـ -Heavy. ممنوع إضعاف اختبار أو حارس. ملف محمي أو مشترك خارج GO = وقف واكتب "يحتاج قرار المالك". الدمج في main ممنوع إلا في برومت الدمج.

Task-id: F0-INVENTORY | قراءة وgrep فقط. المخرج الوحيد: docs/plans/f0_inventory.md.
1. اقرأ مواصفات الموجة F (subagent_task_queue.md T60–T63، A7.md، owner_decisions.md).
2. عدّ لكل feature folder: الشاشات، Color(0x) وColors.*، الإيموجي (ويدجت / كتالوج / تصدير / بيانات)، النصوص العربية الثابتة، الاختبارات المرشحة للكسر.
3. وثّق لوحة AppTheme الفعلية في app_theme.dart ولوحة v2 في المواصفات، وأي اختلاف.
4. اقترح شاشتين تجريبيتين (جدول كبير + نموذج) عليهما استخدام فعلي.
5. قسّم F3 إلى دفعات بمجلدات لا تتقاطع، واذكر الملفات المشتركة.

وقف.
```

### P5: دور مدير العمليات (جلسة A، بعد P2)

```text
القواعد: دستور الجلسات المتوازية v2 وAGENTS.md وقرارات 2026-12-14 في DECISIONS.md سارية. ممنوع push وreset --hard وclean وrebase وحذف فروع/worktrees، وممنوع لمس sorour_logistics.db (وwal وshm). أي Python/pytest/flutter test عبر run_safe.ps1 مع DATABASE_PATH مؤقت، والتشغيل الكامل بـ -Heavy. ممنوع إضعاف اختبار أو حارس. ملف محمي أو مشترك خارج GO = وقف واكتب "يحتاج قرار المالك". الدمج في main ممنوع إلا في برومت الدمج.

Task-id: W2.9-OVR | الفرع: fix/w2-9-override-role | Worktree: F:\wt\w2-9-ovr (من main بعد P2) | GO موجود في DECISIONS.md.
نتيجة الاستكشاف السابق: لا يوجد دور مدير عمليات. MANAGER_OVERRIDE_ROLE_CODES مكرر في material_exception_authority.py:25 وcustoms_clearance/service.py:1220 وcustoms_clearance/router.py:82.
1. أنشئ OPERATIONS_MANAGER (مدير العمليات) في ROLES_CONFIG: نسخة من صلاحيات LOGISTICS_OPERATOR، وhas_override=True. لا تعدّل أي دور آخر.
2. اجعل قائمة أدوار الاستثناء مصدراً واحداً في material_exception_authority.py ويستورده الملفان الآخران، وأضف OPERATIONS_MANAGER. اترك MANAGER القديم كما هو.
3. اختبار: المخوّلون فعلياً ADMIN وGENERAL_MANAGER وOPERATIONS_MANAGER فقط. LOGISTICS_OPERATOR وCUSTOMS_OFFICER وCUSTOMS_BROKER وWAREHOUSE_KEEPER مرفوضون (403).
4. حدّث اختبارات RBAC بعد التحقق من السلوك الفعلي. ابحث عن أسماء أدوار ثابتة في الواجهة واكتبها في التقرير.

اختبارات مستهدفة فقط. التقرير: docs/reports/tasks/W2.9-OVR.md مع بند seed_rbac بعد backup. وقف.
```

### P6: واجهة الاستثناءات (جلسة A، بعد دمج P5)

```text
القواعد: دستور الجلسات المتوازية v2 وAGENTS.md وقرارات 2026-12-14 في DECISIONS.md سارية. ممنوع push وreset --hard وclean وrebase وحذف فروع/worktrees، وممنوع لمس sorour_logistics.db (وwal وshm). أي Python/pytest/flutter test عبر run_safe.ps1 مع DATABASE_PATH مؤقت، والتشغيل الكامل بـ -Heavy. ممنوع إضعاف اختبار أو حارس. ملف محمي أو مشترك خارج GO = وقف واكتب "يحتاج قرار المالك". الدمج في main ممنوع إلا في برومت الدمج.

Task-id: FE-EXC | الفرع: fix/fe-exc | Worktree: F:\wt\fe-exc (من main بعد دمج P5) | GO: كتالوج الرسائل (إضافة أكواد فقط).
1. اقرأ تقرير W2.3-b وحدد كل endpoints الاستثناء (COO، الفحص، الفاتورة/البوليصة) وقارنها بالواجهة. CargoX موجود.
2. أضف لكل منها حوار استثناء بسبب إلزامي، بنفس نمط CargoX وبمكون مشترك واحد.
3. الزر يظهر حسب صلاحية ودور المستخدم من بيانات السيرفر، بدون أسماء أدوار مكتوبة في الواجهة. لو السيرفر لا يعطي المعلومة وقف واسأل.
4. قواعد الثيم: AppTheme.surfaceOf(context) وأخواتها، بدون Color(0x) أو Colors.* أو إيموجي. عربي وإنجليزي وRTL/LTR.
5. اختبارات: ظهور الزر وإخفاؤه، سبب فارغ، نجاح، 403.

التقرير: docs/reports/tasks/FE-EXC.md. وقف.
```

### P7: ملفات التشغيل المغلفة (جلسة B، بعد P2)

```text
القواعد: دستور الجلسات المتوازية v2 وAGENTS.md وقرارات 2026-12-14 في DECISIONS.md سارية. ممنوع push وreset --hard وclean وrebase وحذف فروع/worktrees، وممنوع لمس sorour_logistics.db (وwal وshm). أي Python/pytest/flutter test عبر run_safe.ps1 مع DATABASE_PATH مؤقت، والتشغيل الكامل بـ -Heavy. ممنوع إضعاف اختبار أو حارس. ملف محمي أو مشترك خارج GO = وقف واكتب "يحتاج قرار المالك". الدمج في main ممنوع إلا في برومت الدمج.

Task-id: PKG-FIX | الفرع: fix/packaging-runtime-files | Worktree: F:\wt\pkg-fix (من main) | GO موجود.
المرجع: reports_archive\wave2\packaging_runtime_files_audit.md. ممنوع بناء exe أو تشغيل المثبّت.
commit لكل بند:
1. تأكد أن المسار المعتمد package_production.py + المثبّت من installer/ وCI. علّم package_clean_production_build.py كـ deprecated واجعله يفشل لو وجد *.db. ممنوع الحذف.
2. ضمّن للتغليف: cargox_invoice_template.xlsx، cargox_cities_cache.json، incoterms_data.json، version.json (بدون تعديل محتواه).
3. broker_mappings.json: القراءة والكتابة في مجلد بيانات التطبيق، ونسخ القديم لو الجديد غير موجود (بدون حذف). اختبار بـ sys.frozen.
4. سجل WARNING/CRITICAL مرة واحدة عند غياب ملف، بدون تغيير السلوك.
5. scripts/release/runtime_files_manifest.json + اختبار يطابقه مع سكريبتات التغليف.

لا تعدّل منطق توليد CargoX ولا المقارنة. التقرير: قائمة ملفات dist/ للتحقق اليدوي. وقف.
```

### P8: التأمين وحزمة البنك (جلسة B، مرحلتان)

```text
القواعد: دستور الجلسات المتوازية v2 وAGENTS.md وقرارات 2026-12-14 في DECISIONS.md سارية. ممنوع push وreset --hard وclean وrebase وحذف فروع/worktrees، وممنوع لمس sorour_logistics.db (وwal وshm). أي Python/pytest/flutter test عبر run_safe.ps1 مع DATABASE_PATH مؤقت، والتشغيل الكامل بـ -Heavy. ممنوع إضعاف اختبار أو حارس. ملف محمي أو مشترك خارج GO = وقف واكتب "يحتاج قرار المالك". الدمج في main ممنوع إلا في برومت الدمج.

Task-id: W2.4 | الفرع: fix/w2-4-insurance-bank-package | Worktree: F:\wt\w2-4 (من main بعد P2) | Gaps G-15, G-20 | GO موجود.
المرحلة 1 (الآن): model + migration واحد (down_revision = alembic heads الحالي، أعمدة nullable أو default) + service + اختبارات. لا تلمس كتالوج الرسائل ولا app_localizations.
- تأمين مؤجل لما بعد الوصول: تاريخ متوقع، شركة، قسط، نسبة على CIF محسوبة من الشحنة، انتقالات متحقق منها، تنبيه عند الوصول.
- Checklist حزمة البنك على الإصدار الحالي للمستندات: مقارنات W2.3 وقاعدة الفاتورة/السويفت W1.1. لا يتقدم Form 4 على حزمة ناقصة إلا باستثناء مدير بسبب مسجل في AuditLog. لا تكرر المنطق الموجود.

اكتب التقرير وقف.
المرحلة 2 (بعد دمج FE-EXC): git merge main داخل الفرع، ثم أكواد الرسائل والواجهة (عربي وإنجليزي، قواعد الثيم) واستخدم حوار الاستثناء المشترك.
اختبارات: تأجيل ثم تفعيل، تفعيل بعد الوصول، CIF بعملات، قسط ناقص، حزمة ناقصة وكاملة، تغيّر إصدار مستند، استثناء، 403، upgrade/downgrade على قاعدة مؤقتة.
```

### P9: أدوات التحقق (جلسة C، بعد P2)

```text
القواعد: دستور الجلسات المتوازية v2 وAGENTS.md وقرارات 2026-12-14 في DECISIONS.md سارية. ممنوع push وreset --hard وclean وrebase وحذف فروع/worktrees، وممنوع لمس sorour_logistics.db (وwal وshm). أي Python/pytest/flutter test عبر run_safe.ps1 مع DATABASE_PATH مؤقت، والتشغيل الكامل بـ -Heavy. ممنوع إضعاف اختبار أو حارس. ملف محمي أو مشترك خارج GO = وقف واكتب "يحتاج قرار المالك". الدمج في main ممنوع إلا في برومت الدمج.

Task-id: VERIFY-TOOLS | الفرع: chore/verify-tools | Worktree: F:\wt\verify-tools (من main) | GO موجود.
1. scripts/ci/known_failures.json: الـ 5+2 بعلامة temporary وسبب كل واحد إن عُرف. شغّل الخمسة فقط على F:\wt\A-base وعلى main لمعرفة متى بدأ الفشل (لا تشغّلها أثناء تشغيل ثقيل).
2. scripts/ci/verify_all.py: يلف حول run_safe.ps1 وguardrails.py pr-gate وtests/sharding.py وflutter analyze/test، ويطبع "مطابق" أو "زيادة: ..." وexit code. لا تبنِ قفلاً ثانياً.
3. ratchet guard في frontend/test: خط أساس لعدد الألوان الصلبة والإيموجي لكل ملف، يفشل لو زاد.

لا تشغّل verify_all كاملاً. وقف عند التقرير.
```

### P10: برومت الدمج المتكرر (جلسة A فقط)

```text
القواعد: دستور الجلسات المتوازية v2 وAGENTS.md وقرارات 2026-12-14 في DECISIONS.md سارية. ممنوع push وreset --hard وclean وrebase وحذف فروع/worktrees، وممنوع لمس sorour_logistics.db (وwal وshm). أي Python/pytest/flutter test عبر run_safe.ps1 مع DATABASE_PATH مؤقت، والتشغيل الكامل بـ -Heavy. ممنوع إضعاف اختبار أو حارس. ملف محمي أو مشترك خارج GO = وقف واكتب "يحتاج قرار المالك". الدمج في main ممنوع إلا في برومت الدمج.

Task-id: MERGE-BATCH <N> | الفروع بالترتيب: <BRANCHES>
شروط البدء: كل فرع له تقرير "جاهز" وworktree نظيف؛ main بدون تعديلات على ملفات متتبعة.
1. أنشئ integration/batch<N> من main في F:\wt\integration-batch<N>.
2. git merge --no-ff لكل فرع بالترتيب. تعارض غير بديهي: abort ووقف.
3. التشغيل الشامل (-Heavy) بـ verify_all لو موجود، وإلا نفس خطوات P1. المقبول: known failures فقط. alembic رأس واحد.
4. لو نجح: tag pre-batch<N> على main، ثم git merge --no-ff integration/batch<N>، وتأكد من تطابق الـ tree.

التقرير: docs/reports/merge_batch<N>.md. وقف.
```

### P11: STATUS وحزمة تسليم المبرمج (جلسة C)

```text
القواعد: دستور الجلسات المتوازية v2 وAGENTS.md وقرارات 2026-12-14 في DECISIONS.md سارية. ممنوع push وreset --hard وclean وrebase وحذف فروع/worktrees، وممنوع لمس sorour_logistics.db (وwal وshm). أي Python/pytest/flutter test عبر run_safe.ps1 مع DATABASE_PATH مؤقت، والتشغيل الكامل بـ -Heavy. ممنوع إضعاف اختبار أو حارس. ملف محمي أو مشترك خارج GO = وقف واكتب "يحتاج قرار المالك". الدمج في main ممنوع إلا في برومت الدمج.

Task-id: STATUS-HANDOFF | قراءة فقط. المخرجات: docs/STATUS.md وdocs/handoff/README.md.
STATUS: صفحة واحدة من git: SHA، رأس alembic، كل مهمة وفرعها وحالتها ومانعها، والقرارات المطلوبة مني.
README: ملخص الموجات، القرارات وسببها، خريطة الخطر (git diff --stat 4dd9e25c..main للمالية والجمارك والصلاحيات وقاعدة البيانات والتغليف)، المشاكل المعروفة، أوامر التشغيل، خطوات الرجوع، أسئلة للمبرمج. غير الموجود يُكتب "غير موجود". وقف.
```

### P12: F1 الأساس (جلسة A، بعد دمج W2.4)

```text
القواعد: دستور الجلسات المتوازية v2 وAGENTS.md وقرارات 2026-12-14 في DECISIONS.md سارية. ممنوع push وreset --hard وclean وrebase وحذف فروع/worktrees، وممنوع لمس sorour_logistics.db (وwal وshm). أي Python/pytest/flutter test عبر run_safe.ps1 مع DATABASE_PATH مؤقت، والتشغيل الكامل بـ -Heavy. ممنوع إضعاف اختبار أو حارس. ملف محمي أو مشترك خارج GO = وقف واكتب "يحتاج قرار المالك". الدمج في main ممنوع إلا في برومت الدمج.

Task-id: F1-T61 | الفرع: feat/f1-theme | من main | GO موجود.
المرجع: مواصفات F وdocs/plans/f0_inventory.md.
1. تضمين Cairo (وJetBrains Mono للأكواد) في pubspec.
2. tokens الثيم v2 فاتح وداكن، وتنظيف core/widgets من الألوان الصلبة والإيموجي.
3. الشاشات القديمة يجب أن تظل سليمة على الـ tokens الجديدة.
4. اختبارات overflow على 1366x768 و1920x1080.

حد ملف Dart: 400 سطر. وقف عند التقرير، ثم P10.
```

### P13: F2 الشاشتان التجريبيتان (جلسة A)

```text
القواعد: دستور الجلسات المتوازية v2 وAGENTS.md وقرارات 2026-12-14 في DECISIONS.md سارية. ممنوع push وreset --hard وclean وrebase وحذف فروع/worktrees، وممنوع لمس sorour_logistics.db (وwal وshm). أي Python/pytest/flutter test عبر run_safe.ps1 مع DATABASE_PATH مؤقت، والتشغيل الكامل بـ -Heavy. ممنوع إضعاف اختبار أو حارس. ملف محمي أو مشترك خارج GO = وقف واكتب "يحتاج قرار المالك". الدمج في main ممنوع إلا في برومت الدمج.

Task-id: F2-T62 | الفرع: feat/f2-pilot | من main بعد دمج F1.
طبّق v2 كاملاً على الشاشتين المعتمدتين من f0_inventory: Material Icons بدل الإيموجي، إنجليزي كامل وLTR، فاتح وداكن.
اكتب docs/plans/f3_screen_recipe.md (خطوات تحويل أي شاشة) وأرفق لقطات قبل وبعد. وقف وانتظر كلمة GO مني بعد دمجها.
```

### P14: تجهيز مفاتيح الإنجليزي (جلسة A، بعد GO على F2)

```text
القواعد: دستور الجلسات المتوازية v2 وAGENTS.md وقرارات 2026-12-14 في DECISIONS.md سارية. ممنوع push وreset --hard وclean وrebase وحذف فروع/worktrees، وممنوع لمس sorour_logistics.db (وwal وshm). أي Python/pytest/flutter test عبر run_safe.ps1 مع DATABASE_PATH مؤقت، والتشغيل الكامل بـ -Heavy. ممنوع إضعاف اختبار أو حارس. ملف محمي أو مشترك خارج GO = وقف واكتب "يحتاج قرار المالك". الدمج في main ممنوع إلا في برومت الدمج.

Task-id: F3-PREP | الفرع: feat/f3-keys | من main.
من docs/dictionary/terms_en.csv أضف كل المفاتيح (عربي وإنجليزي) إلى ملفات الترجمة دفعة واحدة، بدون تعديل الشاشات. تحقق من عدم تكرار المفاتيح وflutter analyze. وقف، ثم P10.
```

### P15: دفعة F3 (جلسة A وB، كل واحدة بدفعة مختلفة)

```text
القواعد: دستور الجلسات المتوازية v2 وAGENTS.md وقرارات 2026-12-14 في DECISIONS.md سارية. ممنوع push وreset --hard وclean وrebase وحذف فروع/worktrees، وممنوع لمس sorour_logistics.db (وwal وshm). أي Python/pytest/flutter test عبر run_safe.ps1 مع DATABASE_PATH مؤقت، والتشغيل الكامل بـ -Heavy. ممنوع إضعاف اختبار أو حارس. ملف محمي أو مشترك خارج GO = وقف واكتب "يحتاج قرار المالك". الدمج في main ممنوع إلا في برومت الدمج.

Task-id: F3-<BATCH> | الفرع: feat/f3-<BATCH> | Worktree: F:\wt\f3-<BATCH> | من main.
مجلداتك فقط: <FOLDERS> (من f0_inventory). ممنوع تعديل app_theme وcore/ وملفات الترجمة؛ لو ناقص مفتاح أو مكوّن وقف واكتبه.
اتبع f3_screen_recipe.md: tokens، Material Icons، مفاتيح الترجمة، RTL وLTR، فاتح وداكن، overflow على المقاسين. حدّث اختبارات شاشاتك بدون حذف حالات. بدون تغيير منطق وظيفي. وقف عند التقرير. جلسة A تدمج الدفعتين بـ P10.
```

### P16: التحقق النهائي والبناء (جلسة A وحدها)

```text
القواعد: دستور الجلسات المتوازية v2 وAGENTS.md وقرارات 2026-12-14 في DECISIONS.md سارية. ممنوع push وreset --hard وclean وrebase وحذف فروع/worktrees، وممنوع لمس sorour_logistics.db (وwal وshm). أي Python/pytest/flutter test عبر run_safe.ps1 مع DATABASE_PATH مؤقت، والتشغيل الكامل بـ -Heavy. ممنوع إضعاف اختبار أو حارس. ملف محمي أو مشترك خارج GO = وقف واكتب "يحتاج قرار المالك". الدمج في main ممنوع إلا في برومت الدمج.

Task-id: FINAL-VERIFY | على main بعد آخر دفعة.
1. verify_all كامل، وافحص الـ test_db_safety_* الثلاثة: اشرح هل هي عيب فعلي في النسخة المغلفة. لو عيب وقف.
2. upgrade على نسخة مؤقتة من القاعدة (ليست الأصلية).
3. اعرض عليّ خطوات البناء بـ package_production.py والمثبّت وقائمة الملفات للتحقق، ولا تبنِ قبل موافقتي.
```

---

## 5. عليك أنت قبل التسليم (مهام المالك)

- [ ] إلغاء مفتاح Gemini القديم.
- [ ] نسخة احتياطية من قاعدة الإنتاج، ثم `upgrade` و`seed_rbac`.
- [ ] التأكد من إقفال `ALLOW_DEV_AUTH_BYPASS` وضبط `NAFEZA_WEBHOOK_SECRET`.
- [ ] تجربة `STEP_08_COC` و`STEP_08_COO` و`STEP_11` على ملف حقيقي.
- [ ] مراجعة الجلسات المعتمدة المتأثرة بالمقارنة الصارمة.
- [ ] تجربة النسخة على جهاز نظيف.
