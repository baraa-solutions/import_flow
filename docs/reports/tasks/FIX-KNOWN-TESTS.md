# تقرير تنفيذ المهمة — FIX-KNOWN-TESTS & ENV-KEY-FIX

- **Task ID:** `FIX-KNOWN-TESTS` + `GO ENV-KEY-FIX` (الجلسة C)
- **الفرع (Branch):** `test/fix-known-failures`
- **الـ Worktree:** `F:\wt\fix-known`
- **الأساس (Base SHA):** `2f1d1ef2`
- **المرجع:** `docs/reports/tasks/VERIFY-TOOLS.md` و`F:\sorour_program\COORD\DECISIONS.md` (الأسطر 44، 57–58)
- **الحالة:** جميع بنود `FIX-KNOWN-TESTS` و`GO ENV-KEY-FIX` (القواعد **1–8**) وتفريغ `known_failures.json` (`pytest=[]`, `flutter=[]`) **مكتملة ومُلتزَمة ومُختبرة بالكامل** على الفرع. تم التحقق من `guardrails.py pr-gate --base 2f1d1ef2` (`2050/2050`) ومن `verify_all.py --session C --base 2f1d1ef2` (`مطابق (known_temporary: pytest=0/0, flutter=0/0)`، `exit_code=0`). لا دمج في `main` ولا `push` ولا لمس `F:\Sorour_Logistics` أو `sorour_logistics.db` أو `.env` الحقيقي للجهاز.

---

## ملخص التنفيذ والـ Commits

| المرحلة / البند | الحالة | Commit SHA | الملفات | الملخص |
|---|---|---|---|---|
| **COO (`FIX-KNOWN-TESTS` #1)** | **تم + مُختبر** | `87e54a53` | `tests/unit/test_coo_multi_origin.py` | استخراج `_ensure_base_master_data(db_session)` لإنشاء بيانات الأساس ذاتياً بدلاً من الاعتماد على ترتيب التشغيل. |
| **`backup_guard` (`FIX-KNOWN-TESTS` #2)** | **تم + مُختبر** | `14da278f` | `tests/unit/test_db_safety_secrets.py` | عزل `APPDATA`, `LOCALAPPDATA`, `USERPROFILE`, `HOME` وحذف `SECRET_KEY` داخل السوب-بروسيس. |
| **اختبارا Flutter (`FIX-KNOWN-TESTS` #4)** | **تم + مُختبر** | `9ffe83dc` | `frontend/test/dynamic_report_templates_test.dart`, `frontend/test/features/freight_quotations/freight_quotations_comparison_table_test.dart` | تحديث توقعات `AppLocalizationsAr` للنصوص العربية المعتمدة وتغليف الاختبار بـ `ProviderScope`. |
| **حذف الـ 4 بنود المصلحة (`#5` جزء 1)** | **تم + مُختبر** | `50d17b83` | `scripts/ci/known_failures.json` | حذف بنود COO و`backup_guard` وFlutter الأربعة فقط. |
| **التقرير الأولي والتوقف قبل `GO`** | **تم** | `ec139200` | `docs/reports/tasks/FIX-KNOWN-TESTS.md` | توثيق الأدلة على `666caf0d` والتوقف لطلب قرار المالك. |
| **قواعد `ENV-KEY-FIX` (1–4, 6–7)** | **تم + مُختبر** | `60817401` | `utils/db_safety.py`, `utils/crypto_utils.py`, `settings.py`, `tests/unit/test_db_safety_frozen_paths.py` | ترحيل آمن غير متلف لـ `.env` نحو `%APPDATA%\SorourLogistics\.env`، عدم استبدال/حذف أي مفتاح، حسم التعارض بفك البيانات/النسخ المشفرة الفعلية مع الرفض عند التعذر، منع توليد `BACKUP_ENCRYPTION_KEY` عند وجود نسخ احتياطية مشفرة، توحيد `crypto_utils.ENV_PATH = env_file_path()`، وعزل وضع التطوير عن `%APPDATA%` للجهاز مع اختبارات شاملة على مجلدات مؤقتة. |
| **تحديث `test_verify_all.py` (قاعدة 8)** | **تم + مُختبر** | `a6e59a5c` | `tests/unit/test_verify_all.py` | إزالة الاعتماد على العدد الثابت (`5`/`2`) مع بقاء التحقق من البنية (`status`, `root_cause`/`id`/`file`/`test_name`) واختبارات المطابقة والزيادة (حتى عند تفريغ `known_failures.json`). |
| **حذف بنود `frozen_paths`** | **تم + مُختبر** | `7a3284be` | `scripts/ci/known_failures.json` | حذف الـ 3 بنود الأخيرة بعد نجاح `test_db_safety_frozen_paths.py` (`22/22`) فأصبح الملف فارغاً (`pytest=[]`, `flutter=[]`). |
| **التقرير المرحلي قبل القاعدة 5** | **تم** | `e228830b` | `docs/reports/tasks/FIX-KNOWN-TESTS.md` | تسجيل نتائج `pr-gate` (`1808/1808`) وخطوات الترقية اليدوية. |
| **ترحيل `.env` في المثبّت (قاعدة 5)** | **تم + مُختبر** | `aad61ece`, `24d639a8` | `installer/importflow_setup.iss`, `scripts/release/bundle_guard.py`, `tests/unit/test_bundle_guard.py`, `tests/unit/test_installer_safety.py` | إضافة `StageOldInstallEnv` و`PlaceOldInstallEnv` داخل `R2m` لنقل `OldDir\.env` عبر نسخة احتياطية+staging محققة بالـ SHA-256 ثم `RenameFile` ذري نحو `{app}\.env` فقط عند عدم وجود `{app}\.env` (مع rollback في `UndoPlacedFiles`)، وتوسيع `LIVE_MIGRATABLE_NAMES` في `bundle_guard.py` ليسمح بـ `.env` في `R2m` فقط، وإصلاح تعليقات `{app}` مع الحفاظ على UTF-8 BOM. |
| **التحقق النهائي الشامل (`pr-gate` + `verify_all`)** | **تم + مُختبر** | `253e2669` | `docs/reports/tasks/ENV-KEY-INVESTIGATION.md`, `docs/reports/tasks/FIX-KNOWN-TESTS.md` | كتابة تقرير التحقيق في `F:\env_backup_2026_12_14` ومقارنة التصميمين، واجتياز `pr-gate` (`2050/2050`) و`verify_all` (`مطابق 0/0`). |

---

## نتائج `ENV-KEY-INVESTIGATION` على نسخ `F:\env_backup_2026_12_14` (قراءة فقط، بدون طباعة أي مفاتيح)

تم فحص النسخ الاحتياطية في `F:\env_backup_2026_12_14` (`appdata.env`, `project.env`, والنسخ الأربع للقواعد) بفتح القواعد `?mode=ro` دون لمس `F:\Sorour_Logistics` أو `%APPDATA%` الحقيقي:

1. **مقارنة ملفَي `.env` (بصمات SHA-256 فقط):**
   - **`appdata.env`** (198 بايت، تعديل `2026-12-12 17:33:44`): يحتوي 3 مفاتيح فقط (`ALLOW_DEV_AUTH_BYPASS`, `BACKUP_ENCRYPTION_KEY`, `SECRET_KEY`).
   - **`project.env`** (1159 بايت، تعديل `2026-11-21 19:24:19`): يحتوي 12 مفتاحاً (`ADMIN_INITIAL_PASSWORD`, `ALLOW_DEV_AUTH_BYPASS`, مفاتيح API، `BACKUP_ENCRYPTION_KEY`, `DATABASE_PATH`, `DEBUG`, `SECRET_KEY`).
   - **الفروقات الحرجة:**
     - `SECRET_KEY`: **مختلفان تماماً** (`appdata`: `len=64, sha256=df7fa6dfee0d` مقابل `project`: `len=64, sha256=890c79e0617e`).
     - `BACKUP_ENCRYPTION_KEY`: **مختلفان تماماً** (`appdata`: `len=64, sha256=a26b598ed0c3` مقابل `project`: `len=64, sha256=68e9e38b36b6`).
     - `ALLOW_DEV_AUTH_BYPASS`: متطابق (`sha256=fcbcf165908d`).

2. **نتائج فحص التشفير على نسخ القاعدة داخل `F:\env_backup_2026_12_14`:**
   - **`sorour_logistics.db`** (`2026-12-12 17:32:35`): `email_total=0`, `email_enc=0` | `nafeza_total=0`, `nafeza_enc=0` (قاعدة خالية من الصفوف المشفرة).
   - **`sorour_logistics.db.backup_p0`** (`2026-10-18`), **`backup_session3`** (`2026-10-19`), **`backup_session4`** (`2026-10-19`): في كل نسخة `email_total=1, email_enc=1` و`nafeza_enc=0`، وكلا المفتاحين الحاليين أعادا `0/1` (`appdata=0/1`, `project=0/1`) أي أنه سجل اختباري أقدم لم يُشفّر بأي من مفتاحي نوفمبر/ديسمبر.

3. **دلالة التحقيق:** تزامن تعديل `sorour_logistics.db` (`17:32:35`) مع إنشاء `appdata.env` (`17:33:44`) يوم `2026-12-12` بمفاتيح جديدة مغايرة لـ `project.env` (`2026-11-21`) يثبت عملياً خطورة اختيار أحد الملفين تلقائياً دون حسم تشفيري أو رفض عند الغموض.

---

## مقارنة تصميمنا (`F:\wt\fix-known`) مع التصميم الموازي (`main_dirty.patch`, قراءة فقط)

| القاعدة / الحالة | تصميمنا (`F:\wt\fix-known`) | التصميم الموازي (`main_dirty.patch`) |
|---|---|---|
| **1. عدم الحذف وعدم استبدال مفتاح موجود** | لا يحذف أي `.env`، وينسخ فقط عند غياب الهدف بـ `O_CREAT \| O_EXCL`، ولا يستبدل أي مفتاح موجود. | لا يحذف ملفاً؛ وعند الحفظ يستخدم upsert ذري يعالج المكررات، لكن قد يغيّر تنسيق السطور في الملف المستهدف. |
| **2. `.env` بجوار `exe` فقط** | ينسخه غير متلف إلى `%APPDATA%\SorourLogistics\.env` مع بقاء الأصلي بجوار `exe` وتوحيد القراءة على `%APPDATA%`. | يُبقي `.env` بجوار `exe` إذا كان المجلد قابلاً للكتابة، ولا ينسخه إلى `%APPDATA%`؛ في `Program Files` غير القابل للكتابة يكتب المفاتيح الناقصة فقط في `%APPDATA%`. |
| **3. الملفان موجودان بمفاتيح مختلفة** | يختبر أي مفتاح يفك فعلياً `email_settings` / `nafeza_token` / `backups/*.enc`؛ وإذا تعذر التحديد **يرفض التشغيل فوراً (`RuntimeError`)** مع بقاء الملفين. | يقدّم المحلي (`local_env`) متى كان قابلاً للكتابة دون اختبار التشفير؛ وإن كان للقراءة فقط يقرأ المحلي أولاً ثم `%APPDATA%` للناقص فقط، ولا يرفض التشغيل عند التعارض. |
| **4. منع التوليد مع بيانات أو نسخ مشفرة** | يحظر توليد `BACKUP_ENCRYPTION_KEY` عند وجود صفوف مشفرة **أو ملفات نسخ احتياطية مشفرة `.enc` / `SL_AESGCM_V1`**. | يفحص القاعدة فقط (`email_settings`, `nafeza_token`) ولا يفحص وجود ملفات `.enc` في `backups/` إذا خلت القاعدة من صفوف مشفرة. |
| **5. المثبّت يرحّل `.env` مع القاعدة** | ينسخ `OldDir\.env` بـ SHA-256 وينقله عبر `RenameFile` ذري إلى `{app}\.env` فقط إن لم يكن موجوداً، مع rollback ذري وتحديث `bundle_guard.py`. | ينسخ `{app}\.env` و`%APPDATA%\.env` احتياطياً في `pre_install_*` / `pre_migrate_*` (تحت `backups\`) ويستعيد الناقص عند تشغيل الباك إند عبر `recover_missing_env_keys`. |
| **6. `crypto_utils` ومصدر المسار** | `ENV_PATH = env_file_path()` + حسم تعارض المفاتيح في الاستدعاء المستقل في الوضع المتجمد. | `ENV_PATH = env_file_path()` + `upsert_env_values`/`read_env_key`، دون حسم تعارض عند الاستدعاء المستقل. |
| **7. اختبارات معزولة عن `.env` الحقيقي** | تغطي كل الحالات 1–4 و6 في `test_db_safety_frozen_paths.py` و5 في `test_installer_safety.py`/`test_bundle_guard.py` على `tmp_path` فقط. | اختبارات ترقية واستعادة في `test_verify_all.py` مع عزل `APPDATA` (لا تغطي حسم تعارض المفتاحين بالتشفير). |
| **8. `test_verify_all.py`** | أزال الأعداد الثابتة (`5`/`2`) مع إبقاء فحص `status` والسبب والمطابقة والزيادة حتى عند `0/0`. | أبقى تأكيد عدد `1/5` المؤقت ودمج اختبارات `ENV-KEY-FIX` داخل نفس الملف. |

### التقييم الأمني وملاحظة `pre_upgrade_env_backups`
- **أيهما أأمن عند اختلاف الملفين؟** **تصميمنا (`F:\wt\fix-known`) أأمن**؛ لأنه **fail-closed حقيقي** يعتمد الدليل التشفيري الفعلي ثم يرفض التشغيل عند الغموض بدلاً من ترجيح أحد الملفين تلقائياً (كما أثبتت حالة `F:\env_backup_2026_12_14` حيث يختلف `appdata.env` عن `project.env` على قاعدة بلا صفوف مشفرة).
- **هل فكرة `pre_upgrade_env_backups` (نسخ `.env` احتياطياً قبل الترقية داخل `pre_install_*` / `pre_migrate_*`) تضيف أماناً؟**
  - **نعم، تضيف أماناً ملموساً جداً**: حفظ لقطة مقروءة فقط ومحققة الحجم والـ SHA-256 لملفي `{app}\.env` و`%APPDATA%\SorourLogistics\.env` في مجلدات `pre_install_*` / `pre_migrate_*` (المحمية من التقليم التلقائي) يحمي المستخدم في حالات الترقية داخل نفس المجلد أو الترقية من `Program Files` إذا فقد أحد الملفين أو تعطل مفتاح قبل كتابته. وعند دمج الفكرة مستقبلاً، يكفي أن تقتصر الاستعادة التلقائية على حالة غياب المفتاح من جميع المسارات الحية دون أي تعارض مع مفاتيح حية موجودة.

---

## المخرجات الخام للتحقق (عبر `run_safe.ps1 -Session C`)

1. **اختبارات الأمان والمسارات المتجمدة (على `60817401` عبر `run_safe.ps1 -Session C`):**
   - `test_db_safety_frozen_paths.py` (22) + `test_db_safety_secrets.py` (39) + `test_db_safety_hardening.py` (21): **`82 passed, 1 warning in 179.02s (0:02:59)`**
2. **اختبارات الحراس والتحقق (على `7a3284be` / `a6e59a5c` عبر `run_safe.ps1 -Session C`):**
   - `test_verify_all.py` (5/5) + `test_default_admin_forced_change.py` (53/53): **`58 passed, 3 warnings in 101.98s (0:01:41)`**
3. **بوابة `guardrails.py pr-gate --base 2f1d1ef2` (على `7a3284be`):**
   - `Boot check: import main OK` · `Alembic: single head d8f3a1b2c4e5` · `Tests: total=1808 passed=1808 failed=0 errors=0 skipped=0 exit=0` · **`PR gate passed.`**
4. **`scripts/ci/verify_all.py --dry-run --session C --base 2f1d1ef2` (على `7a3284be`):**
   - **`مطابق (known_temporary: pytest=0/0, flutter=0/0)`**
5. **اختبارات القاعدة 5 المستهدفة (على `24d639a8` عبر `run_safe.ps1 -Session C`):**
   - `pytest tests/unit/test_bundle_guard.py tests/unit/test_installer_safety.py tests/unit/test_packaging_runtime_files.py tests/unit/test_release_check.py -v`: **`299 passed, 1 warning in 42.71s`** (`BOM: True`).
6. **بوابة `guardrails.py pr-gate --base 2f1d1ef2` النهائية (على `253e2669`):**
   - `PR gate: 16 file(s) changed vs 2f1d1ef2`
   - `Boot check: import main OK` · `Alembic: single head d8f3a1b2c4e5`
   - `Tests: total=2050 passed=2050 failed=0 errors=0 skipped=0 exit=0` · **`PR gate passed.`**
7. **`scripts/ci/verify_all.py --session C --base 2f1d1ef2` الشامل (على `253e2669`):**
   - `pr-gate`: `Tests: total=2050 passed=2050 failed=0 errors=0 skipped=0 exit=0`
   - 4 حزم `pytest` مجزأة (`shards=4`) عبر `run_safe.ps1 -Session C -Heavy`
   - `flutter analyze --no-pub`: `No issues found! (ran in 49.0s)`
   - `flutter test --no-pub -j 2 --timeout 120s --reporter json` عبر `run_safe.ps1 -Session C -Heavy`
   - الخلاصة (`exit_code=0`): **`مطابق (known_temporary: pytest=0/0, flutter=0/0)`** (`extra_pytest=[]`, `extra_flutter=[]`, `infra_errors=[]`)

---

## خطوات تجربة ترقية يدوية (بعد البناء الفعلي وعلى بيئة اختبار معزولة)

> **تنبيه:** لا تطبّق هذه التجربة على مجلد الإنتاج الحي أو `%APPDATA%\SorourLogistics` الخاص بالمستخدم مباشرة؛ نفّذها في بيئة Sandbox أو حساب مستخدم تجريبي مع نسخة من البيانات.

### تجربة 1 — نسخة قديمة تملك `.env` بجوار `backend.exe` فقط (بدون `%APPDATA%\SorourLogistics\.env`)
1. ضع نسخة قديمة (تحتوي `frontend.exe`, `backend.exe`, `sorour_logistics.db` بها بيانات مشفرة، و`.env` بجواره يحوي `SECRET_KEY` و`BACKUP_ENCRYPTION_KEY`).
2. تأكد أن `%APPDATA%\SorourLogistics\.env` غير موجود، ثم شغّل التطبيق وتحقق من نسخ المفاتيح حرفياً إلى `%APPDATA%\SorourLogistics\.env` مع بقاء `.env` القديم سليماً ونجاح فك التشفير.

### تجربة 2 — وجود ملفين `.env` بمفاتيح مختلفة
- **حالة (أ):** مع وجود بيانات/نسخ مشفرة يطابقها أحد الملفين: يتعرف التطبيق على المفتاح الصحيح، يعمل بنجاح، ويُبقي الملفين كما هما.
- **حالة (ب):** بلا بيانات/نسخ مشفرة أو مع مفتاح ثالث: يرفض التشغيل فوراً برسالة واضحة ويُبقي الملفين دون تغيير.

### تجربة 3 — منع توليد مفتاح جديد مع وجود نسخ احتياطية مشفرة
- انقل `.env` مؤقتاً مع إبقاء `backups\daily_backup_*.db.enc` (`SL_AESGCM_V1`) وتأكد من رفض التشغيل وعدم توليد `BACKUP_ENCRYPTION_KEY` جديد.

### تجربة 4 — ترقية المثبّت من `Program Files` (`importflow_setup.iss` R2m — commit `aad61ece`)
1. شغّل المثبّت تفاعلياً في Sandbox به تثبيت قديم مسجل مع `sorour_logistics.db` و`.env` (ولنختبر الحالتين: عدم وجود `{app}\.env` في الوجهة، ثم وجود `{app}\.env` مسبقاً).
2. تحقق من نسخ `OldDir\.env` بـ SHA-256 في `pre_migrate_*` ونقله عبر `staging\.env` إلى `{app}\.env` فقط عند عدم وجوده مسبقاً (دون الكتابة فوق الموجود أبداً)، وبقاء `OldDir\.env` غير محذوف حتى التقاعد في `ssPostInstall`، ثم نجاح إقلاع النسخة الجديدة بنفس مفاتيح التشفير القديمة.


### استكمال القاعدة 5 والتحقيق (`aad61ece`, `24d639a8`)
- **اختبارات القاعدة 5 (`run_safe.ps1 -Session C`):** تشغيل `pytest tests/unit/test_bundle_guard.py tests/unit/test_installer_safety.py tests/unit/test_packaging_runtime_files.py tests/unit/test_release_check.py -v` بعد إصلاح تعليقات `{app}` في [importflow_setup.iss](file:///F:/wt/fix-known/installer/importflow_setup.iss) (`24d639a8`) أعطى: **`299 passed, 1 warning in 42.71s`** (`BOM: True`).
- **تقرير التحقيق في `F:\env_backup_2026_12_14` ومقارنة التصميمين:** محفوظ في [ENV-KEY-INVESTIGATION.md](file:///F:/wt/fix-known/docs/reports/tasks/ENV-KEY-INVESTIGATION.md).
- **الحالة النهائية على `253e2669`:** `guardrails.py pr-gate --base 2f1d1ef2` = `2050 passed, 0 failed, 0 errors, 0 skipped` | `verify_all.py --session C --base 2f1d1ef2` = `مطابق (known_temporary: pytest=0/0, flutter=0/0)` (`exit_code=0`).
