# تقرير تنفيذ المهمة — FIX-KNOWN-TESTS & ENV-KEY-FIX

- **Task ID:** `FIX-KNOWN-TESTS` + `GO ENV-KEY-FIX` (الجلسة C)
- **الفرع (Branch):** `test/fix-known-failures`
- **الـ Worktree:** `F:\wt\fix-known`
- **الأساس (Base SHA):** `2f1d1ef2`
- **المرجع:** `docs/reports/tasks/VERIFY-TOOLS.md` و`F:\sorour_program\COORD\DECISIONS.md` (السطر 44)
- **الحالة:** القواعد **1–4 و6–8** وتصفية `known_failures.json` **مكتملة ومرفوعة على الفرع** (`1808/1808` في `pr-gate`)؛ **البند 5** (ترحيل `.env` داخل `installer/importflow_setup.iss`) **متوقف (`يحتاج قرار المالك`)** لحاجته لإضافة `scripts/release/bundle_guard.py` و`tests/unit/test_bundle_guard.py` إلى `GO ENV-KEY-FIX` في `DECISIONS.md`. لا دمج في `main` ولا `push` ولا مساس بـ `sorour_logistics.db` أو `.env` الحقيقي للجهاز.

---

## ملخص التنفيذ والـ Commits

| المرحلة / البند | الحالة | Commit SHA | الملفات | الملخص |
|---|---|---|---|---|
| **COO (`FIX-KNOWN-TESTS` #1)** | **تم** | `87e54a53` | `tests/unit/test_coo_multi_origin.py` | استخراج `_ensure_base_master_data(db_session)` لإنشاء بيانات الأساس ذاتياً بدلاً من الاعتماد على ترتيب التشغيل. |
| **`backup_guard` (`FIX-KNOWN-TESTS` #2)** | **تم** | `14da278f` | `tests/unit/test_db_safety_secrets.py` | عزل `APPDATA`, `LOCALAPPDATA`, `USERPROFILE`, `HOME` وحذف `SECRET_KEY` داخل السوب-بروسيس. |
| **اختبارا Flutter (`FIX-KNOWN-TESTS` #4)** | **تم** | `9ffe83dc` | `frontend/test/dynamic_report_templates_test.dart`, `frontend/test/features/freight_quotations/freight_quotations_comparison_table_test.dart` | تحديث توقعات `AppLocalizationsAr` للنصوص العربية المعتمدة وتغليف الاختبار بـ `ProviderScope`. |
| **حذف الـ 4 بنود المصلحة (`#5` جزء 1)** | **تم** | `50d17b83` | `scripts/ci/known_failures.json` | حذف بنود COO و`backup_guard` وFlutter الأربعة فقط. |
| **التقرير الأولي والتوقف قبل `GO`** | **تم** | `ec139200` | `docs/reports/tasks/FIX-KNOWN-TESTS.md` | توثيق الأدلة على `666caf0d` والتوقف لطلب قرار المالك. |
| **قواعد `ENV-KEY-FIX` (1–4, 6–7)** | **تم** | `60817401` | `utils/db_safety.py`, `utils/crypto_utils.py`, `settings.py`, `tests/unit/test_db_safety_frozen_paths.py` | ترحيل آمن غير متلف لـ `.env` نحو `%APPDATA%\SorourLogistics\.env`، عدم استبدال/حذف أي مفتاح، حسم التعارض بفك البيانات/النسخ المشفرة الفعلية مع الرفض عند التعذر، منع توليد `BACKUP_ENCRYPTION_KEY` عند وجود نسخ احتياطية مشفرة، توحيد `crypto_utils.ENV_PATH = env_file_path()`، وعزل وضع التطوير عن `%APPDATA%` للجهاز مع اختبارات شاملة على مجلدات مؤقتة. |
| **تحديث `test_verify_all.py` (قاعدة 8)** | **تم** | `a6e59a5c` | `tests/unit/test_verify_all.py` | إزالة الاعتماد على العدد الثابت (`5`/`2`) مع بقاء التحقق من البنية (`status`, `root_cause`/`id`/`file`/`test_name`) واختبارات المطابقة والزيادة (حتى عند تفريغ `known_failures.json`). |
| **حذف بنود `frozen_paths`** | **تم** | `7a3284be` | `scripts/ci/known_failures.json` | حذف الـ 3 بنود الأخيرة بعد نجاح `test_db_safety_frozen_paths.py` (`22/22`) فأصبح الملف فارغاً (`pytest=[]`, `flutter=[]`). |
| **ترحيل `.env` في المثبّت (قاعدة 5)** | **توقف — يحتاج قرار المالك** | *(لم يُعدّل)* | `installer/importflow_setup.iss` (محظور حالياً من `scripts/release/bundle_guard.py`) | انظر القسم التالي. |

---

## تفاصيل التوقف في القاعدة 5 (المثبّت `installer/importflow_setup.iss`)

- **السبب البرمجي المثبت:**
  - حارس [`scripts/release/bundle_guard.py`](file:///F:/wt/fix-known/scripts/release/bundle_guard.py#L119) يقيد عمليات `RenameFile` في `R2m` بالملفات الثلاثة `LIVE_DB_NAMES = ("sorour_logistics.db", "sorour_logistics.db-wal", "sorour_logistics.db-shm")` فقط (السطور `457-468`)، ويمنع أي `CopyFile` خارج `{tmp}` و`{app}\backups\pre_install_*` و`{app}\backups\pre_migrate_*` (السطور `491-505`).
  - اختبار [`tests/unit/test_bundle_guard.py:440`](file:///F:/wt/fix-known/tests/unit/test_bundle_guard.py#L440) و`:185` يتحقق صراحةً من رفض `RenameFile` لـ `.env` داخل `importflow_setup.iss` ومن اجتياز `check_iss_file(ISS_PATH)`.
  - كلا الملفين (`scripts/release/bundle_guard.py` و`tests/unit/test_bundle_guard.py`) غير مدرجين في `GO ENV-KEY-FIX` بالسطر 44 من `DECISIONS.md`.
- **الإجراء المنفذ:** تسجيل `طلب تعديل مشترك` في [`LEDGER.md`](file:///F:/sorour_program/COORD/LEDGER.md) وإرجاء تعديل `importflow_setup.iss` لحين موافقة المالك على شمول `bundle_guard.py` و`test_bundle_guard.py` ضمن `GO ENV-KEY-FIX` (مع الإبقاء على `installer/importflow_setup.iss` نظيفاً ومطابقاً للحارس الحالي).

---

## المخرجات الخام للاختبارات والتحقق (عبر `run_safe.ps1 -Session C`)

1. **اختبارات الأمان والمسارات المتجمدة (بعد تعديلات القواعد 1–4 و6–7):**
   - `tests/unit/test_db_safety_frozen_paths.py` (22 اختباراً، شاملة اختبارات القواعد الجديدة المعزولة بالكامل في `tmp_path`) + `tests/unit/test_db_safety_secrets.py` (39) + `tests/unit/test_db_safety_hardening.py` (21):
     - **`82 passed, 1 warning in 179.02s (0:02:59)`**
2. **اختبارات الحراس والتغليف والأسرار (بعد تصفية `known_failures.json`):**
   - `tests/unit/test_secrets_scan.py` + `tests/unit/test_secrets_and_crypto.py` + `tests/unit/test_packaging_runtime_files.py` + `tests/unit/test_installer_safety.py` + `tests/unit/test_bundle_guard.py`: كلها ناجحة (`274 passed` من نفس التشغيل)، وبعد إصلاح شكل `synthetic_known` في `test_verify_all.py`:
   - `tests/unit/test_verify_all.py` (5/5) + `tests/unit/test_default_admin_forced_change.py` (53/53):
     - **`58 passed, 3 warnings in 101.98s (0:01:41)`**
3. **بوابة الـ PR الكاملة (`guardrails.py pr-gate --base 2f1d1ef2`) بعد آخر Commit برمجي (`7a3284be`):**
   - `Boot check: import main OK`
   - `Alembic: single head d8f3a1b2c4e5`
   - `Running 17 test file(s): guard tests + tests of touched modules`
   - **`Tests: total=1808 passed=1808 failed=0 errors=0 skipped=0 exit=0`**
   - `PR gate passed.`
   - **تنبيه البوابة قبل الدمج:** تعديل الملفات المشتركة (`settings.py`, `utils/crypto_utils.py`, `utils/db_safety.py`) يستلزم تشغيل الحزمة الكاملة (`full-tests` أو `python scripts/release/run_release_tests.py`) ومراجعة المالك للمسارات المحمية (`scripts/ci/known_failures.json`, `settings.py`).
4. **تشغيل تجريبي لغلاف التحقق (`scripts/ci/verify_all.py --dry-run --session C --base 2f1d1ef2`):**
   - **`مطابق (known_temporary: pytest=0/0, flutter=0/0)`**

---

## خطوات تجربة ترقية يدوية (بعد البناء الفعلي وعلى بيئة اختبار معزولة)

> **تنبيه:** لا تطبّق هذه التجربة على مجلد الإنتاج الحي أو `%APPDATA%\SorourLogistics` الخاص بالمستخدم مباشرة؛ نفّذها في بيئة Sandbox أو حساب مستخدم تجريبي مع نسخة من البيانات.

### تجربة 1 — نسخة قديمة تملك `.env` بجوار `backend.exe` فقط (بدون `%APPDATA%\SorourLogistics\.env`)
1. ضع نسخة قديمة (أو مجلد اختبار يحتوي `frontend.exe`, `backend.exe`, `sorour_logistics.db` بها بيانات مشفرة، و`.env` بجواره يحتوي `SECRET_KEY` و`BACKUP_ENCRYPTION_KEY` الأصلية).
2. تأكد أن `%APPDATA%\SorourLogistics\.env` غير موجود.
3. شغّل التطبيق ثم تحقق من الآتي:
   - تم إنشاء `%APPDATA%\SorourLogistics\.env` وبداخله **نفس** `SECRET_KEY` و`BACKUP_ENCRYPTION_KEY` وباقي المفاتيح حرفياً.
   - ملف `.env` القديم بجوار `backend.exe` **لم يُحذف ولم يُعدل**.
   - تفتح إعدادات البريد (`email_settings`) ورموز نافذة (`import_companies.nafeza_token`) والنسخ الاحتياطية المشفرة السابقة دون أي خطأ فك تشفير.

### تجربة 2 — وجود ملفين `.env` (بجوار `backend.exe` وفي `%APPDATA%\SorourLogistics\.env`) بمفاتيح مختلفة
- **حالة (أ) — يمكن تحديد المفتاح الصحيح من البيانات المشفرة:**
  1. ضع في أحد الملفين المفتاح الذي يشفر `email_settings.password` أو `import_companies.nafeza_token` أو `backups/*.db.enc` في المجلد، وفي الملف الآخر مفتاحاً مختلفاً.
  2. شغّل التطبيق وتأكد أن التشغيل ينجح باستخدام المفتاح الصحيح الذي يفك البيانات، مع **بقاء الملفين دون حذف أو تعديل** وظهور تحذير في السجل.
- **حالة (ب) — لا يمكن التحديد (لا توجد بيانات/نسخ مشفرة تحسم، أو لا يفك أي منهما):**
  1. ضع مفتاحين مختلفين في الملفين على قاعدة بيانات بلا صفوف مشفرة (أو مشفرة بمفتاح ثالث).
  2. شغّل التطبيق وتأكد أنه **يرفض التشغيل فوراً** برسالة خطأ واضحة بالعربية والإنجليزية تذكر مساري الملفين، مع **بقاء كلا الملفين دون تعديل أو حذف**.

### تجربة 3 — منع توليد مفتاح جديد مع وجود نسخ احتياطية مشفرة
1. احذف/انقل `.env` من مجلد التجربة مع إبقاء ملف `backups\daily_backup_*.db.enc` (`SL_AESGCM_V1`) في مجلد النسخ الاحتياطية.
2. شغّل التطبيق وتأكد من **رفض التشغيل** وعدم توليد مفتاح `BACKUP_ENCRYPTION_KEY` جديد في `%APPDATA%\SorourLogistics\.env`.

### تجربة 4 — ترقية المثبّت من `Program Files` (`importflow_setup.iss` R2m) — *(مؤجلة لحين اعتماد البند 5)*
1. بعد الحصول على موافقة تعديل `scripts/release/bundle_guard.py` وإضافة ترحيل `.env` إلى `installer/importflow_setup.iss` وبناء المثبّت، شغّل المثبّت تفاعلياً على جهاز/Sandbox يحتوي تثبيتاً قديماً تحت `Program Files` مع `sorour_logistics.db` و`.env`.
2. تحقق من انتقال `sorour_logistics.db` و`.env` إلى `{localappdata}\Programs\Sorour Logistics\` (دون الكتابة فوق أي `.env` موجود مسبقاً)، وبقاء القديم دون تعديل قبل مرحلة `ssPostInstall`، ثم نجاح إقلاع النسخة الجديدة بنفس مفاتيح التشفير القديمة.
