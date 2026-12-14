# تقرير تنفيذ المهمة — FIX-KNOWN-TESTS

- **Task ID:** `FIX-KNOWN-TESTS`
- **الفرع (Branch):** `test/fix-known-failures`
- **الـ Worktree:** `F:\wt\fix-known`
- **الأساس (Base SHA):** `2f1d1ef2`
- **المرجع:** `docs/reports/tasks/VERIFY-TOOLS.md`
- **الحالة:** **متوقف عند البند 3 (`يحتاج قرار المالك`)** بعد تنفيذ ورفع commits للبنود 1 و2 و4 و5 (دون أي تعديل على كود الإنتاج، ودون `push` أو دمج في `main` أو لمس `sorour_logistics.db`).

---

## ملخص التنفيذ والـ Commits

| البند | الحالة | Commit SHA | الملف | الملخص |
|---|---|---|---|---|
| **1. اختبار COO** | **تم** | `87e54a53` | `tests/unit/test_coo_multi_origin.py` | استخراج `_ensure_base_master_data(db_session)` ليُنشئ `test_china_ccpit_coo_box_6_and_7_formatting_and_english_words` بياناته الأساسية (`ImportCompany`, `Supplier`, `Incoterm`, `Project`, `Currency`) بنفسه بدلاً من الاعتماد على ترتيب التشغيل أو معرّف افتراضي `1`. |
| **2. اختبار `backup_guard`** | **تم** | `14da278f` | `tests/unit/test_db_safety_secrets.py` | عزل `APPDATA` و`LOCALAPPDATA` و`USERPROFILE` و`HOME` إلى مجلدات مؤقتة داخل `tmp_path` (وحذف `SECRET_KEY` من بيئة السوب-بروسيس) في `test_backup_guard_startup_import_settings_fails_closed_subprocess`. |
| **3. اختبارات `frozen_paths` الثلاثة** | **توقف — يحتاج قرار المالك** | *(لم يُعدّل)* | `tests/unit/test_db_safety_frozen_paths.py` | تم إثبات أن النقل إلى `%APPDATA%` مقصود من `666caf0d`، لكن ثبت بالتحقيق وجود حالات فعلية قد يفقد فيها المستخدم القديم إعداداته أو مفاتيحه أو تتعطل فيها الترقية؛ لذا تم التوقف قبل تعديل الاختبارات وفق شرط المهمة. |
| **4. اختبارا Flutter** | **تم** | `9ffe83dc` | `frontend/test/dynamic_report_templates_test.dart`, `frontend/test/features/freight_quotations/freight_quotations_comparison_table_test.dart` | تحديث توقعات `AppLocalizationsAr` في `dynamic_report_templates_test.dart` للنصوص العربية المترجمة فعلياً في `app_localizations_ar.dart` (لا عيب في الشاشة)، وتغليف `localizedApp(...)` بـ `ProviderScope` في `freight_quotations_comparison_table_test.dart` (الشاشة الحقيقية مغلفة بـ `ProviderScope` في `main.dart:205`). |
| **5. تحديث `known_failures.json`** | **تم** | `50d17b83` | `scripts/ci/known_failures.json` | حذف البنود الأربعة التي تم إصلاحها فقط (COO + `backup_guard` + اختبارا Flutter)، وإبقاء الـ 3 بنود الخاصة بـ `test_db_safety_frozen_paths.py` لحين قرار المالك في البند 3. |

---

## تفاصيل البند 3 — التحقيق وأدلة `666caf0d` وأثره على النسخ القديمة

### أ) إثبات أن النقل إلى `%APPDATA%` مقصود
- **المرجع في التاريخ:** [`history/2026-11-21.md:276`](file:///F:/wt/fix-known/history/2026-11-21.md#L276) ضمن `WP-3.8: Operations, Configuration & Hygiene`:
  > *"Config safety: Implemented `%APPDATA%\SorourLogistics\.env` runtime fallback in `utils/db_safety.py` and `settings.py` for installs under `Program Files`."*
- **الـ Commit:** `666caf0dafc453c87a481f98ad321b20ba3a177d` (مدمج في `cb5ae09a`) أضاف `user_config_dir()` و`user_env_file_path()` في [`utils/db_safety.py`](file:///F:/wt/fix-known/utils/db_safety.py#L62-L98) و`USER_ENV_PATH` / `LOCAL_ENV_PATH` في [`settings.py`](file:///F:/wt/fix-known/settings.py#L28-L30).

### ب) ماذا يحدث لنسخة قديمة عندها `.env` بجوار `exe` (`app_dir/.env`)؟
بالفحص المباشر للكود الحالي في `utils/db_safety.py` و`settings.py` و`utils/crypto_utils.py` و`installer/importflow_setup.iss`:

1. **خطر فقدان/طمس الإعدادات والمفاتيح عند وجود `%APPDATA%\SorourLogistics\.env` (`override=True` وأسبقية `user_env`):**
   - في `utils/db_safety.py:81-83`: دالة `env_file_path()` تُرجع `user_env` (`%APPDATA%\SorourLogistics\.env`) **قبل** التحقق من وجود وقابلية كتابة `local_env` (`app_dir/.env`).
   - في `settings.py:236-239`:
     ```python
     if LOCAL_ENV_PATH.exists():
         load_dotenv(LOCAL_ENV_PATH)
     if USER_ENV_PATH.exists() and USER_ENV_PATH != LOCAL_ENV_PATH:
         load_dotenv(USER_ENV_PATH, override=True)
     ```
   - **النتيجة الفعلية:** إذا وُجد ملف `%APPDATA%\SorourLogistics\.env` على نفس حساب الويندوز (من نسخة محمولة/اختبار/تشغيل تطويري أو من كتابة جزئية سابقة)، فإن `USER_ENV_PATH` يطمس مفاتيح `app_dir/.env` للنسخة القديمة (`SECRET_KEY`, `BACKUP_ENCRYPTION_KEY`, وغيرها). وقد ظهر هذا عملياً في مخرج `test_frozen_settings_keeps_existing_env_values` حيث كُتب `SECRET_KEY="k"*40` في `app_dir/.env` لكن `settings.SECRET_KEY` أرجع المفتاح الموجود في `C:\Users\Hp\AppData\Roaming\SorourLogistics\.env` (`'2ce3d588e4eb...'`).
   - هذا الطمس يكسر فك تشفير بيانات الاعتماد المخزنة في قاعدة بيانات النسخة القديمة (`email_settings.password`, `import_companies.nafeza_token`) أو النسخ الاحتياطية المشفرة.

2. **الترقية من تثبيت قديم تحت `Program Files` عبر المثبّت (`importflow_setup.iss` R2m):**
   - المثبّت [`installer/importflow_setup.iss`](file:///F:/wt/fix-known/installer/importflow_setup.iss#L65) يفرض `PrivilegesRequired=lowest` (ينصب في `{localappdata}\Programs\Sorour Logistics`)، ودالة `MigrateDatabaseFromOtherFolder` تنقل ملفات القاعدة فقط (`sorour_logistics.db`, `-wal`, `-shm`) من المجلد القديم **ولا تنسخ `OldDir\.env`** إلى المجلد الجديد أو `%APPDATA%\SorourLogistics\.env`، كما لا توجد دالة ترحيل في `utils/db_safety.py`.
   - **النتيجة عند تشغيل النسخة الجديدة:** إذا احتوت القاعدة القديمة على بيانات مشفرة، يتوقف التشغيل برفض مغلق (`RuntimeError`) ويطلب استعادة `.env` يدوياً إلى `%APPDATA%\SorourLogistics\.env`؛ وإذا لم تحتوِ على صفوف مشفرة (لكن لدى العميل نسخ احتياطية مشفرة قديمة خارجياً)، يولّد البرنامج **مفاتيح جديدة تلقائياً** في `%APPDATA%\SorourLogistics\.env`، فيفقد المستخدم مفتاح `BACKUP_ENCRYPTION_KEY` للنسخ القديمة.

3. **عدم اتساق `utils/crypto_utils.py` مع `%APPDATA%`:**
   - في [`utils/crypto_utils.py:31-32`](file:///F:/wt/fix-known/utils/crypto_utils.py#L31-L32): ما زال يعرّف `ENV_PATH = app_base_dir() / ".env"` دون استخدام `env_file_path()`، ما يجعله غير متزامن مع `%APPDATA%\SorourLogistics\.env` عند الاستدعاء المستقل.

### ج) قرار المالك المطلوب للبند 3
عملاً بتعليمات المهمة (*"لو المستخدم القديم ممكن يفقد إعداداته أو مفتاحه: وقف واسألني"* و*"لا تعدّل كود الإنتاج"*):
- هل نفتح مهمة/تصريحاً لإصلاح كود الإنتاج أولاً (جعل `local_env` الموجود والقابل للكتابة يسبق `user_env`، وترحيل `local_env` غير المتلف إلى `user_env` عند عدم قابلية الكتابة/أثناء الترقية، وتوحيد `crypto_utils.ENV_PATH`) ثم نحدّث اختبارات `test_db_safety_frozen_paths.py`، أم نحدّث الاختبارات للسلوك الحالي المعزول كما هو؟

---

## ملاحظة جانبية مكتشفة بعد البند 5 (`tests/unit/test_verify_all.py`)

بعد تنفيذ البند 5 بحذف البنود الـ 4 المصلحة فقط من [`scripts/ci/known_failures.json`](file:///F:/wt/fix-known/scripts/ci/known_failures.json) (فأصبح العدد `pytest=3`, `flutter=0`)، وتشغيل `tests/unit/test_verify_all.py`:
- سقطت **حالتا اختبار** من 5 في `tests/unit/test_verify_all.py`:
  1. `test_known_failures_json_has_5_pytest_and_2_flutter_temporary`: يفترض ثبات العدد (`assert len(data["pytest"]) == 5` و`assert len(data["flutter"]) == 2`).
  2. `test_compare_failures_returns_exact_match_exit_0`: يمرر `flutter_test_exit=1` مفترضاً وجود فشل Flutter معروف في `known["flutter"]`، ومع فراغ `known["flutter"]` أرجع `"زيادة"`.
- لم نعدّل `tests/unit/test_verify_all.py` التزاماً بقواعد `CHARTER.md` (عدم لمس ملفات خارج `CLAIMS` أو تعديل توقعات اختبار باسم ثابت دون قرار). نرجو تأكيد طريقة التحديث المعتمدة له بعد حسم البند 3.

---

## المخرجات الخام للاختبارات والتحقق (عبر `run_safe.ps1 -Session B`)

1. **البند 1 (`tests/unit/test_coo_multi_origin.py`):**
   - قبل الإصلاح (تشغيل منفرد): `FAILED ... sqlalchemy.exc.IntegrityError: (sqlite3.IntegrityError) FOREIGN KEY constraint failed` -> `1 failed, 4 deselected in 8.31s`.
   - بعد الإصلاح (تشغيل منفرد): `1 passed, 4 deselected in 8.33s`.
   - بعد الإصلاح (الملف كاملاً): `5 passed in 7.47s`.
2. **البند 2 (`tests/unit/test_db_safety_secrets.py`):**
   - قبل الإصلاح: `test_backup_guard_startup_import_settings_fails_closed_subprocess` فشل (`assert 0 != 0`).
   - بعد الإصلاح: `39 passed in 100.18s (0:01:40)`.
3. **البند 4 (ملفا Flutter):**
   - قبل الإصلاح: `2 failed` (`dynamic_report_templates_test.dart` توقع إنجليزي vs نص عربي، و`freight_quotations_comparison_table_test.dart` عبر `Bad state: No ProviderScope found`).
   - بعد الإصلاح:
     - `flutter analyze --no-pub test/dynamic_report_templates_test.dart test/features/freight_quotations/freight_quotations_comparison_table_test.dart` -> `No issues found! (ran in 50.7s)`
     - `flutter test --no-pub ...` -> `+11: All tests passed!`
4. **البند 5 (`tests/unit/test_verify_all.py`):**
   - بعد تحديث `known_failures.json`: `2 failed, 3 passed in 7.04s` (تفاصيل السبب في القسم أعلاه).
5. **بوابة `guardrails.py pr-gate --base 2f1d1ef2 --skip-tests` (بعد Commit `50d17b83`):**
   - `PR gate: 5 file(s) changed vs 2f1d1ef2`
   - `Protected paths touched (owner review required, .github/CODEOWNERS): scripts/ci/known_failures.json`
   - `Boot check: import main OK`
   - `Alembic: single head d8f3a1b2c4e5`
   - `PR gate passed.` (بدون تشغيل الحزمة الكاملة أو `test_verify_all.py` داخل `pr-gate` للأسباب الموثقة أعلاه).
