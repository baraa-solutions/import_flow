# تقرير تنفيذ المهمة — PKG-FIX (إصلاح تغليف ملفات وقت التشغيل والـ Packaging)

- **Task ID:** `PKG-FIX`
- **الفرع (Branch):** `fix/packaging-runtime-files`
- **الـ Worktree:** `F:\wt\pkg-fix`
- **الأساس (Base SHA):** `d78aa095`
- **المرجع:** `reports_archive/wave2/packaging_runtime_files_audit.md`
- **الحالة:** مكتمل على الفرع (بدون بناء `.exe`، بدون تشغيل المثبّت، بدون دمج في `main` أو `push`)

---

## ملخص البنود المنفذة والـ Commits

| البند | Commit SHA | الملفات المعدلة / المضافة | ملخص التغيير |
|---|---|---|---|
| **1. اعتماد المسار الرسمي وتثبيت deprecation** | `1d81edab` | `scripts/package_clean_production_build.py`, `tests/unit/test_packaging_runtime_files.py` | التحقق من `.github/workflows/build_and_release.yml` و`installer/importflow_setup.iss` أن المسار الرسمي هو `build_backend_exe.py` -> `package_production.py` -> `scripts/release/bundle_guard.py` -> `installer/importflow_setup.iss` بدون أي إشارة لـ `package_clean_production_build.py`. تعليم `scripts/package_clean_production_build.py` بـ `DEPRECATED = True` وإزالة منطق نسخ/فحص SQLite بالكامل، وإضافة `find_forbidden_db_files()` و`fail_if_db_present()` بحيث يفشل بكود خروج `1` عند وجود أي ملف `*.db*` أو `*.sqlite*` (مع الإبقاء على الملف بدون حذف). |
| **2. تضمين ملفات التشغيل المطلوبة** | `1ef3459c` | `build_backend_exe.py`, `package_production.py`, `modules/cargox/excel_invoice_service.py`, `modules/cargox/city_port_resolver.py`, `tests/unit/test_packaging_runtime_files.py` | إضافة `RUNTIME_BUNDLE_ASSETS` في `build_backend_exe.py` (`cargox_invoice_template.xlsx`، `cargox_cities_cache.json`، `incoterms_data.json`) مع `--add-data` والتحقق المسبق قبل البناء، وإضافة `REQUIRED_RUNTIME_FILES` في `package_production.py` (شاملة `version.json` بجانب `backend.exe` بدون تعديله عند `--no-bump`)، مع حل المسارات عبر `app_base_dir()` عند غياب المسار المحلي دون تغيير منطق توليد CargoX. |
| **3. ترحيل وقراءة/كتابة `broker_mappings.json` في AppData** | `459efd25` | `modules/expense_catalog/broker_mapping_service.py`, `tests/unit/test_packaging_runtime_files.py` | إضافة `resolve_mappings_file()` لاستخدام `user_config_dir() / "data" / "broker_mappings.json"` عند تفعيل `is_frozen_build()` (`sys.frozen`) مع الحفاظ على متغيرات الاختبار (`MAPPINGS_FILE`/`DATA_DIR`)، وإضافة `_legacy_mappings_candidates()` و`_migrate_legacy_if_needed()` لنسخ الملف القديم غير الموجود في AppData عبر `shutil.copy2` بدون حذف الملف القديم، مع اختبارات `sys.frozen`. |
| **4. تحذير واحد في السجل عند غياب ملف وقت تشغيل** | `9fbd9383` | `modules/cargox/excel_invoice_service.py`, `modules/cargox/city_port_resolver.py`, `modules/incoterms/incoterms_matrix.py`, `utils/db_safety.py`, `modules/expense_catalog/broker_mapping_service.py`, `modules/system_observability/alert_dispatcher.py`, `scripts/check_schema_drift.py`, `tests/unit/test_packaging_runtime_files.py` | تسجيل تحذير واحد فقط (`logger.warning(...)` لكل مسار مفقود عبر `_warn_missing_once` / مجموعة مسارات محذَّر عنها) عند غياب الملف في وقت التشغيل، مع الحفاظ على نفس السلوك والاستثناءات/القيم الافتراضية السابقة. |
| **5. Manifest ملفات التشغيل واختبار المطابقة** | `0c4c63c7` | `scripts/release/runtime_files_manifest.json`, `tests/unit/test_packaging_runtime_files.py` | إنشاء `scripts/release/runtime_files_manifest.json` وتوثيق مسار الإصدار الرسمي، السكربتات المهملة، الأصول المضمّنة، ملف AppData (`data/broker_mappings.json`)، الملفات الاختيارية ذات التحذير الواحد، والممنوعات من الحزمة، مع اختبار `test_runtime_files_manifest_matches_packaging_scripts` لمطابقته مع `build_backend_exe.py` و`package_production.py` و`.github/workflows/build_and_release.yml` و`installer/importflow_setup.iss` و`scripts/release/bundle_guard.py`. |

---

## التحقق من المسار الرسمي في CI والمثبّت (البند 1)

- **`.github/workflows/build_and_release.yml`:** ينفذ `build_backend_exe.py` ثم `package_production.py --no-bump` ثم `scripts/release/bundle_guard.py` ثم `ISCC.exe installer/importflow_setup.iss`. لا يحتوي على أي إشارة لـ `package_clean_production_build.py`.
- **`installer/importflow_setup.iss`:** يحزّم `..\dist\Sorour_Logistics_Standalone\*` مباشرة عبر Inno Setup مع استثناء الـ launchers القديمة وملفات القواعد/البيانات.
- **`Build_Installer_EXE.bat`:** ينادي `build_backend_exe.py` ثم `package_production.py --no-bump` ثم `scripts/release/bundle_guard.py` ثم `ISCC.exe`.

---

## نتائج الاختبارات المستهدفة وبوابة PR (بدون تعديل `sorour_logistics.db`)

كل الاختبارات تم تشغيلها عبر `F:\sorour_program\COORD\run_safe.ps1 -Session B` باستخدام قاعدة بيانات مؤقتة (`C:\Users\Hp\AppData\Local\Temp\sorour_B\work.db`):

1. **بوابة الـ PR بعد آخر Commit برمجي (`0c4c63c7`):**
   - الأمر: `powershell -NoProfile -ExecutionPolicy Bypass -File F:\sorour_program\COORD\run_safe.ps1 -Session B -- F:\Sorour_Logistics\.venv\Scripts\python.exe scripts/ci/guardrails.py pr-gate --base d78aa095`
   - النتيجة الخام:
     - `Boot check: import main OK`
     - `Alembic: single head d8f3a1b2c4e5`
     - `Running 24 test file(s): guard tests + tests of touched modules`
     - `Tests: total=1865 passed=1865 failed=0 errors=0 skipped=0 exit=0`
     - `PR gate passed.`
   - **ملاحظة حتمية من `pr-gate` قبل الدمج:**
     - المسارات المحمية الملموسة: `package_production.py` و`scripts/release/runtime_files_manifest.json` (تحتاج مراجعة المالك وفق `.github/CODEOWNERS`).
     - تم تعديل ملف مشترك (`utils/db_safety.py`)، لذلك ينبه `pr-gate` بضرورة تشغيل الحزمة الكاملة قبل الدمج (`full-tests` label أو `scripts/release/run_release_tests.py`). (لم تُشغّل الحزمة الكاملة في هذه الجلسة التزاماً بتعليمات المهمة: «اختبارات مستهدفة فقط»).

2. **حزم الاختبارات المستهدفة خلال التنفيذ (قبل Commit `0c4c63c7`):**
   - بعد البند 5 (وقبل commit `0c4c63c7`): `tests/unit/test_packaging_runtime_files.py`, `tests/unit/test_build_backend_exe.py`, `tests/unit/test_ocr_bundle.py`, `tests/unit/test_bundle_guard.py` -> `195 passed, 4 warnings in 29.86s`.
   - بعد البند 4: 84 اختباراً شملت `test_packaging_runtime_files.py` (14/14)، `test_incoterms_matrix.py` (16/16)، `test_check_schema_drift.py` (13/13)، `test_db_safety_hardening.py` (21/21)، `test_broker_mapping_memory.py` (5/5)، بالإضافة لـ `test_db_safety_frozen_paths.py` حيث سجلت `81 passed, 3 failed` — والفشلات الثلاث (`test_runtime_paths_resolve_under_exe_dir`، `test_frozen_settings_env_lives_next_to_exe_and_secret_persists`، `test_frozen_settings_keeps_existing_env_values`) كانت بسبب وجود ملف بيئة مسبق على الجهاز المضـيف `C:\Users\Hp\AppData\Roaming\SorourLogistics\.env` يتقدم في `env_file_path()`.

---

## قائمة ملفات `dist/` وAppData للتحقق اليدوي بعد البناء الفعلي

عند تنفيذ دورة البناء الرسمية (`build_backend_exe.py` ثم `package_production.py` ثم `ISCC.exe installer/importflow_setup.iss`) يجب التحقق يدوياً من القائمة التالية:

### 1) مجلد التطبيق المستقل: `dist/Sorour_Logistics_Standalone/`
- [ ] `frontend.exe` + مكتبات Flutter Release ومجلد `data/` (من `frontend/build/windows/x64/runner/Release`)
- [ ] `backend.exe` (ناتج PyInstaller `--onefile`)
- [ ] `app_icon.ico`
- [ ] `version_manager.py` (إن وجد في الجذر)
- [ ] `version.json` (مطابق للمحتوى الأصلي عند تشغيل `--no-bump`)
- [ ] `incoterms_data.json`
- [ ] `modules/cargox/templates/cargox_invoice_template.xlsx`
- [ ] `modules/cargox/templates/cargox_cities_cache.json`
- [ ] `Launch_Sorour_Logistics.vbs` (للحزمة المحمولة Standalone فقط؛ مستثنى داخل المثبّت `importflow_setup.iss`)
- [ ] `Launch_ImportFlow.vbs` (للحزمة المحمولة Standalone فقط؛ مستثنى داخل المثبّت `importflow_setup.iss`)
- [ ] `Sorour_Logistics_App.bat` (للحزمة المحمولة Standalone فقط؛ مستثنى داخل المثبّت `importflow_setup.iss`)

### 2) محتويات `sys._MEIPASS` داخل `backend.exe`
- [ ] `alembic/` (ملفات التهجير و`env.py`)
- [ ] `modules/import_documentation/models/arabic_ocr/rec.onnx`
- [ ] `modules/import_documentation/models/arabic_ocr/dict.txt`
- [ ] `modules/cargox/templates/cargox_invoice_template.xlsx`
- [ ] `modules/cargox/templates/cargox_cities_cache.json`
- [ ] `incoterms_data.json`
- [ ] **التحقق العكسي:** `version.json` غير مضمن داخل `sys._MEIPASS` (يُقرأ من جانب `backend.exe` حتى لا تتعطل مقارنة التحديثات).

### 3) مخرجات `dist/` و`dist/releases/`
- [ ] `dist/Start_Sorour_Logistics_Production.bat`
- [ ] `dist/Start_ImportFlow_Production.bat`
- [ ] `dist/Sorour_Logistics_Desktop/` (نسخة عميل سطح المكتب)
- [ ] `dist/Sorour_Logistics_Web/` (اختياري، إذا كانت حزمة الويب مبنية مسبقاً)
- [ ] `dist/releases/Sorour_Logistics_v<version>_Windows_Portable.zip`
- [ ] `dist/releases/Sorour_Logistics_Setup_v<version>.exe`
- [ ] `dist/releases/latest_release.json`

### 4) ملفات ممنوع وجودها تماماً داخل `dist/` أو المثبّت (تفحصها `bundle_guard.py`)
- [ ] **لا يوجد** أي `*.db`, `*.db-wal`, `*.db-shm`, `*.db-journal`, `*.sqlite*`
- [ ] **لا يوجد** `.env` أو `.env.*`
- [ ] **لا يوجد** `*.key`, `*.pem`, `*.pfx`, `*.p12`
- [ ] **لا يوجد** مجلدات `backups/` أو `updates/`
- [ ] **لا يوجد** سكربتات صيانة مدمرة (`reset_clean_production_db.py`, `clean_and_isolate_databases.py`, `sync_to_production.py`)

### 5) التحقق عند تشغيل النسخة المثبّتة (`sys.frozen`)
- [ ] ملف `broker_mappings.json` يُقرأ ويُكتب تحت `%APPDATA%\SorourLogistics\data\broker_mappings.json` (ومع وجود ملف قديم، يتم نسخه مرة واحدة عند عدم وجود الجديد دون حذف الملف القديم).
- [ ] في حالة تعمّد حذف أحد الملفات الاختيارية أو المفقودة وقت التشغيل، يظهر **تحذير واحد فقط** في السجل لكل مسار مفقود دون تغيير السلوك.
