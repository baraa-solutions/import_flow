# تقرير مهمة `VERIFY-TOOLS`

- **المعرف:** `VERIFY-TOOLS`
- **الفرع:** `chore/verify-tools`
- **مسار العمل (Worktree):** `F:\wt\verify-tools`
- **الأساس (`main`):** `d78aa095` (`d78aa0957f0870f589bcfd110b0e7a94bef257ed`)
- **الحالة:** **PASS** (الأدوات والاختبارات المستهدفة مكتملة؛ لم يُشغّل `verify_all.py` كاملاً تنفيذاً للتعليمات)

---

## 1. سجل الفشل المؤقت (`scripts/ci/known_failures.json`) والتحقيق في سبب وتوقيت البدء

### حالة `F:\wt\A-base`
- بالتحقق المباشر، مجلد `F:\wt\A-base` **غير موجود على القرص** (`Test-Path F:\wt\A-base == False`)؛ وكان يشير سابقاً (وفق `F:\sorour_program\reports\LOCAL_BASELINE.md`) إلى `origin/main` عند `4dd9e25c` قبل دمجات `cb5ae09a` و`998a37a2`.
- حالياً `origin/main` يقف عند `998a37a25dc3422d1c64ee0e6cb99f609de720fa` (`pre-wave1-wave2a`، بتاريخ `2026-12-11`).
- تم فحص الـ 5 اختبارات `pytest` على نسخة معزولة من `origin/main` (`998a37a2` عبر `git archive` في `%TEMP%\sorour_A\abase_998a37a2`) وعلى `main` (`d78aa095` في `F:\wt\verify-tools`) عبر `run_safe.ps1`:
  - **على `origin/main` (`998a37a2`):** **5 failed in 12.44s** (نفس الـ 5 إخفاقات بالضبط).
  - **على `main` (`d78aa095`):** **5 failed in 9.08s** (نفس الـ 5 إخفاقات بالضبط).

### الأدلة التفصيلية: متى بدأ كل فشل وسببه

| # | الاختبار | متى بدأ الفشل؟ | السبب الجذري والدليل الخام |
|---:|---|---|---|
| 1 | `tests/unit/test_coo_multi_origin.py::test_china_ccpit_coo_box_6_and_7_formatting_and_english_words` | عند تشغيله منفرداً أو عبر `tests/sharding.py` (`c1f11e06`) مع تفعيل `PRAGMA foreign_keys=ON` (`77f93672`) | الاختبار في السطرين `370, 389` يبحث عن `Project.first()` وعند عدم وجوده يمرر `project_id=1`، معتمداً على تشغيل `test_multi_origin_and_multi_hs_code_extraction` قبله في نفس الجلسة. عند فصل الاختبارين في الشاردينغ (`Shard 0`) يفشل بـ `sqlite3.IntegrityError: FOREIGN KEY constraint failed`. **الدليل التجريبي:** تشغيل الملف كاملاً مرّ **`5 passed in 10.38s`**. |
| 2 | `tests/unit/test_db_safety_secrets.py::test_backup_guard_startup_import_settings_fails_closed_subprocess` | بعد دمج **`666caf0d`** (في `cb5ae09a`) + وجود `%APPDATA%\SorourLogistics\.env` على الجهاز (تاريخ إنشائه `2026-12-12 17:33:44`) | دالة `utils/db_safety.py:81-83` (`env_file_path()`) تعيد `%APPDATA%\SorourLogistics\.env` قبل فحص `app_dir/.env`، فيحمّل السوب-بروسيس مفتاح الجهاز بدلاً من الفشل المغلق. **الدليل التجريبي:** عند تمرير `APPDATA` لمجلد فارغ نجح الاختبار فوراً (**`PASSED`**). |
| 3 | `tests/unit/test_db_safety_frozen_paths.py::test_runtime_paths_resolve_under_exe_dir` | عند دمج **`666caf0d`** (في `cb5ae09a` — غير موجود في `4dd9e25c`, موجود في `998a37a2`) | عدّل `666caf0d` دالة `env_file_path()` في الوضع المتجمد (`sys.frozen=True`) لتعيد `%APPDATA%\SorourLogistics\.env` بدلاً من `app_dir/.env`، بينما الاختبار يتوقع `app_dir / ".env"`. |
| 4 | `tests/unit/test_db_safety_frozen_paths.py::test_frozen_settings_env_lives_next_to_exe_and_secret_persists` | عند دمج **`666caf0d`** (في `cb5ae09a`) | نفس السبب: `settings.ENV_PATH` يحل إلى `%APPDATA%\SorourLogistics\.env` بدلاً من `app_dir / ".env"`. |
| 5 | `tests/unit/test_db_safety_frozen_paths.py::test_frozen_settings_keeps_existing_env_values` | عند دمج **`666caf0d`** (في `cb5ae09a`) | يفضّل `env_file_path()` قراءة `%APPDATA%\SorourLogistics\.env` إن وُجد، فتأتي قيمة `SECRET_KEY` منه بدلاً من `app_dir / ".env"`. |
| 6 | Flutter: `test/dynamic_report_templates_test.dart` (`SCAS and ECO specific column getters...`) | **`e818efa1`** (مدمج في `666caf0d` / `cb5ae09a`) | ترجم `e818efa1` مفاتيح `AppLocalizationsAr` إلى العربية (`'اسم المخلص الجمركي'`) دون تحديث توقعات الاختبار الإنجليزية القديمة (`'Custom Broker Name'`). |
| 7 | Flutter: `test/features/freight_quotations/freight_quotations_comparison_table_test.dart` | **`09e3eae7`** (مدمج في `fb05144b`) | حوّل `FreightQuotationsComparisonTable` إلى `ConsumerStatefulWidget` لقراءة `displayDensityProvider`، والاختبار يستخدم `localizedApp(...)` دون `ProviderScope` (`Bad state: No ProviderScope found`). |

- أُنشئ [`scripts/ci/known_failures.json`](file:///F:/wt/verify-tools/scripts/ci/known_failures.json) محتوياً الـ 5 `pytest` + الـ 2 `Flutter` بعلامة `"status": "temporary"` مع السبب وتاريخ/كوميت الإدخال.

---

## 2. غلاف التحقق الموحد (`scripts/ci/verify_all.py`)

- أُنشئ [`scripts/ci/verify_all.py`](file:///F:/wt/verify-tools/scripts/ci/verify_all.py) ليلف حول:
  1. `F:\sorour_program\COORD\run_safe.ps1` (دون أي قفل ثانٍ: لا `.lock` إضافي؛ `-Heavy` لخطوات `pytest` و`flutter test` فقط).
  2. `scripts/ci/guardrails.py pr-gate --base <ref>`.
  3. `pytest` مقسماً إلى 4 shards عبر `tests/sharding.py` (`IMPORTFLOW_PYTEST_SHARD_INDEX` و`IMPORTFLOW_PYTEST_SHARD_TOTAL`) مع `--junitxml`.
  4. `flutter analyze --no-pub` و`flutter test --no-pub -j 2 --timeout 120s --reporter json`.
- يقارن المخرجات بـ `scripts/ci/known_failures.json` ويطبع:
  - `"مطابق (...)"` مع `exit_code = 0` عند تطابق الفشل مع القائمة المؤقتة فقط ونجاح `pr-gate` و`flutter analyze`.
  - `"زيادة: ..."` مع `exit_code = 1` عند ظهور أي فشل جديد أو تعطل أداة.
- أُضيفت اختبارات الوحدة [`tests/unit/test_verify_all.py`](file:///F:/wt/verify-tools/tests/unit/test_verify_all.py) ونجحت مع `test_guardrails.py` (**`59 passed in 21.95s`**).
- نُفذ `verify_all.py --dry-run` عبر `run_safe.ps1`: خرج `exit=0` وطبعت الأوامر المغلفة والنتيجة `مطابق (known_temporary: pytest=0/5, flutter=0/2)`. *(لم يُشغّل `verify_all.py` كاملاً تنفيذاً للتعليمات.)*

---

## 3. حارس Ratchet للألوان الصلبة والإيموجي (`frontend/test/`)

- أُنشئ [`frontend/test/visual_tokens_ratchet_guard_test.dart`](file:///F:/wt/verify-tools/frontend/test/visual_tokens_ratchet_guard_test.dart) وخط الأساس [`frontend/test/visual_tokens_ratchet_baseline.json`](file:///F:/wt/verify-tools/frontend/test/visual_tokens_ratchet_baseline.json).
- يفحص كل ملف `.dart` في `frontend/lib/` (باستثناء `lib/core/theme/app_theme.dart` والملفات المولدة `.g.dart`، مع تجاهل التعليقات) للألوان الصلبة `Color(0x...)` و`Colors.*` والإيموجي، ويفشل فوراً عند زيادة أي ملف عن خط أساسه (وأي ملف جديد يبدأ عند `0/0/0`).
- إحصائيات خط الأساس الحالي: **614** ملفاً (`hex: 756`, `colors: 3311`, `emoji: 1407`).
- التحقق المستهدف عبر `run_safe.ps1`:
  - `flutter test --no-pub test/visual_tokens_ratchet_guard_test.dart`: **`+2: All tests passed!`**
  - `flutter analyze --no-pub test/visual_tokens_ratchet_guard_test.dart`: **`No issues found! (26.0s)`**

---

## 4. المخرجات والملفات المضافة
- `scripts/ci/known_failures.json`
- `scripts/ci/verify_all.py`
- `tests/unit/test_verify_all.py`
- `frontend/test/visual_tokens_ratchet_guard_test.dart`
- `frontend/test/visual_tokens_ratchet_baseline.json`
- `docs/reports/tasks/VERIFY-TOOLS.md`
