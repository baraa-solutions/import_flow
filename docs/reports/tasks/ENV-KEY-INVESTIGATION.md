# تقرير التحقيق الأمني في مفاتيح البيئة والتشفير — `ENV-KEY-INVESTIGATION`

- **Task ID:** `ENV-KEY-INVESTIGATION` (الجلسة C)
- **المصادر المفحوصة (قراءة فقط):** `F:\wt\fix-known` و`F:\env_backup_2026_12_14` ومجلدات التطبيق والنسخ على الجهاز
- **عزل العمل المؤقت:** نُفّذت كافة اختبارات قواعد البيانات والمفاتيح على نسخ مؤقتة داخل `%TEMP%\sorour_C\env_inv_tmp_20261215` فقط عبر `run_safe.ps1 -Session C`، ثم حُذف المجلد المؤقت بعد الانتهاء. لم يُعدَّل أي ملف أصلي أو `.env` أو القاعدة الحية، ولم يُطبع أو يُسجَّل أي مفتاح أو قيمة مفكوكة.

---

## 1. ما يُشفَّر بكل من `SECRET_KEY` و`BACKUP_ENCRYPTION_KEY` (ملف وسطر)

### أ) استخدامات `SECRET_KEY`
1. **تشفير كلمات مرور البريد في قاعدة البيانات (`email_settings.password`) — Fernet (مشتق من SHA-256 لـ `SECRET_KEY`):**
   - `modules/smart_email_listener/model.py:49-55` — العمود `_password = Column("password", String(255), nullable=False)` مع property التشفير/فك التشفير عند القراءة والكتابة.
   - `modules/smart_email_listener/crypto.py:36-87` — `_fernet_for`، `_get_fernet_cipher`، و`encrypt_email_password` (ينتج بادئة `enc:` + رمز Fernet).
   - `modules/smart_email_listener/crypto.py:107-125` — `decrypt_email_password` (عبر `MultiFernet` مع دعم `PREVIOUS_SECRET_KEYS` ورموز `gAAAAA` القديمة).
   - `modules/smart_email_listener/repository.py:446, 466` و`modules/smart_email_listener/service.py:653, 883` — ترحيل وتفكيك كلمات مرور البريد عند المزامنة.
   - `database/schema_upgrade_service.py:171-186, 445` — تدوير كلمات مرور البريد المخزنة عند الإقلاع.
   - `scripts/rotate_secret_key.py:104, 200-271, 405-415` — تدوير مفتاح `email_settings.password`.
2. **توقيع والتحقق من رموز JWT للجلسات (لا تُخزَّن في قاعدة البيانات):**
   - `modules/auth/security.py:17, 104, 121, 133, 166` — توقيع والتحقق عبر `HS256`.
3. **ذاكرة التحديث المؤقتة في الذاكرة RAM فقط (لا تُخزَّن في القاعدة):**
   - `modules/auth/grace_cache.py:133-141, 232, 388` — اشتقاق مفتاح عبر `HKDF(SHA-256)` باستخدام `SECRET_KEY` كـ `salt` مع `AESGCM` داخل RAM فقط.
4. **حراسة البدء وحسم تعارض المفاتيح:**
   - `settings.py:66-70, 73-261, 372-380, 408`.

### ب) استخدامات `BACKUP_ENCRYPTION_KEY`
1. **تشفير رمز نافذة للشركات في قاعدة البيانات (`import_companies.nafeza_token`) — AES-256-GCM (بادئة `enc:`):**
   - `modules/import_companies/model.py:128-132` — العمود `nafeza_token`.
   - `modules/import_companies/repository.py:69-71, 241-243` — تشفير الرمز عبر `encrypt_secret_text` عند الإنشاء والتحديث.
   - `utils/crypto_utils.py:528-656` — `encrypt_secret_text`، `decrypt_secret_text`، `rotate_encrypted_secret_text`، و`unmask_token_if_needed`.
   - `scripts/rotate_secret_key.py:42-44, 149-192, 264-388` — تدوير `import_companies.nafeza_token`.
2. **تشفير وفك تشفير ملفات النسخ الاحتياطية (`.enc` / `SL_AESGCM_V1`) — AES-256-GCM:**
   - `utils/crypto_utils.py:44, 423-518` — `MAGIC_HEADER = b"SL_AESGCM_V1"`، `encrypt_backup_file`، و`decrypt_backup_file`.
   - `scripts/daily_backup.py:29-31, 164` — تشفير النسخة المزامنة خارجياً (Google Drive / `sandbox_drive`).
   - `scripts/restore_database.py:33, 116` — فك تشفير النسخة عند الاستعادة.
3. **حراسة البدء وحسم تعارض المفاتيح:**
   - `utils/crypto_utils.py:91-125, 148-371` و`settings.py:382-392, 404-409`.

### ج) هل توجد أي أعمدة مشفرة أخرى؟
- بفحص جميع نماذج SQLAlchemy (`modules/**/model.py`) وجميع الجداول والأعمدة النصية (173 جدولاً) في نسخة القاعدة المؤقتة:
  - الأعمدة المشفرة الوحيدة هي **`email_settings.password`** (`SECRET_KEY`) و**`import_companies.nafeza_token`** (`BACKUP_ENCRYPTION_KEY`).
  - بقية الأعمدة الحساسة (`users.hashed_password` في `modules/users/model.py:81`، و`token_hash` / `replaced_by` في `modules/auth/refresh_token_model.py:15, 19` و`revoked_token_model.py:10`) هي hashes أحادية الاتجاه وليست مشفرة بـ `SECRET_KEY` أو `BACKUP_ENCRYPTION_KEY`.

---

## 2. نتائج فك التشفير على نسخ القاعدة المؤقتة (`F:\env_backup_2026_12_14`)

تم اختبار كل صف في كل عمود مشفر باستخدام المفتاحين `project.env` و`appdata.env` (أعداد فقط، بدون أي مفتاح أو نص مفكوك):

| نسخة القاعدة (النسخة المؤقتة) | العمود المشفر | إجمالي الصفوف المشفرة | يفكها `project` | يفكها `appdata` | لا يفكها أي منهما |
|---|---|---:|---:|---:|---:|
| `sorour_logistics.db` (`2026-12-12 17:32:35`, 173 جدولاً) | `email_settings.password` | `0` (الجدول `0` صف) | `0` | `0` | `0` |
| `sorour_logistics.db` (`2026-12-12 17:32:35`, 173 جدولاً) | `import_companies.nafeza_token` | `0` (صفّا شركات بلا token) | `0` | `0` | `0` |
| `sorour_logistics.db.backup_p0` (`2026-10-18`, 125 جدولاً) | `email_settings.password` | `1` | `0` | `0` | `1` |
| `sorour_logistics.db.backup_p0` (`2026-10-18`, 125 جدولاً) | `import_companies.nafeza_token` | `0` | `0` | `0` | `0` |
| `sorour_logistics.db.backup_session3` (`2026-10-19`, 125 جدولاً) | `email_settings.password` | `1` | `0` | `0` | `1` |
| `sorour_logistics.db.backup_session3` (`2026-10-19`, 125 جدولاً) | `import_companies.nafeza_token` | `0` | `0` | `0` | `0` |
| `sorour_logistics.db.backup_session4` (`2026-10-19`, 129 جدولاً) | `email_settings.password` | `1` | `0` | `0` | `1` |
| `sorour_logistics.db.backup_session4` (`2026-10-19`, 129 جدولاً) | `import_companies.nafeza_token` | `0` | `0` | `0` | `0` |

*(كما أكّد المسح الشامل على كل الأعمدة النصية عبر جميع الجداول عدم وجود أي قيم أخرى تبدأ بـ `enc:` أو `gAAAAA`.)*

---

## 3. البحث عن مجلدات النسخ الاحتياطية المشفرة (`.enc` و`SL_AESGCM_V1`) على الجهاز

تم فحص مسارات التثبيت والبيانات ومستودعات المشروع على الجهاز (قراءة فقط؛ وفكّ الاختبار جرى على نسخ مؤقتة داخل `%TEMP%\sorour_C`):

| المجلد المفحوص | العدد | الملفات والتواريخ (رأس `SL_AESGCM_V1`) | يفتحها `project` | يفتحها `appdata` |
|---|---:|---|---:|---:|
| `F:\Sorour_Logistics\backups\sandbox_drive\SorourLogistics-Backups\` | `2` | `daily_backup_20260919_141347.db.enc` (`2026-09-19 14:13:47`, `8,904,744` بايت)<br>`daily_backup_20260919_142031.db.enc` (`2026-09-19 14:20:31`, `8,904,744` بايت) | `2` | `0` |
| `F:\SorourLogistics\backups\sandbox_drive\SorourLogistics-Backups\` (مستودع أقدم حتى `2026-11-15` يحوي نسخة من نفس الملفين) | `2` | نفس ملفي `2026-09-19` (`14:13:47` و`14:20:31`) | `2` | `0` |
| `%APPDATA%\SorourLogistics\` | `0` | — | `0` | `0` |
| `%LOCALAPPDATA%\SorourLogistics\` | `0` | — | `0` | `0` |
| `C:\Users\Hp\AppData\Local\Programs\Sorour Logistics\` (بما فيه `backups/`) | `0` | — | `0` | `0` |
| `F:\env_backup_2026_12_14\` و`F:\sorour_program\` و`F:\ImportFlow ERP\` | `0` | — | `0` | `0` |

- ملاحظة: `F:\flutter\dev\bots\serviceaccount.enc` ملف خاص بـ SDK فلاتر (`2024-08-06`) ولا علاقة له بالنظام أو رأس `SL_AESGCM_V1`.

---

## 4. ماذا يختار الكود الجديد في `F:\wt\fix-known` عند التجربة على النسخ المؤقتة؟

تمت تجربة الدالتين `resolve_conflicting_secret_key` و`resolve_conflicting_backup_key` وكذلك محاكاة استيراد `settings.py` في عمليات فرعية معزولة داخل `%TEMP%\sorour_C`:

### أ) نتائج `resolve_conflicting_secret_key` و`resolve_conflicting_backup_key` مباشرةً
| الحالة (على النسخ المؤقتة) | `resolve_conflicting_secret_key` | `resolve_conflicting_backup_key` (بدون `.enc`) | `resolve_conflicting_backup_key` (مع مجلد `backups\sandbox_drive\...`) |
|---|---|---|---|
| `sorour_logistics.db` (`2026-12-12`) | **رفض التشغيل (`RuntimeError`)** (0 صفوف في `email_settings`) | **رفض التشغيل (`RuntimeError`)** | **يختار `project` (`local`)** (`2/2` مقابل `0/2`) عبر `find_encrypted_backups` (`rglob`) |
| `sorour_logistics.db.backup_p0` | **رفض التشغيل (`RuntimeError`)** (`0/1` لكل مفتاح) | **رفض التشغيل (`RuntimeError`)** | **يختار `project` (`local`)** (`2/2` مقابل `0/2`) |
| `sorour_logistics.db.backup_session3` | **رفض التشغيل (`RuntimeError`)** (`0/1` لكل مفتاح) | **رفض التشغيل (`RuntimeError`)** | **يختار `project` (`local`)** (`2/2` مقابل `0/2`) |
| `sorour_logistics.db.backup_session4` | **رفض التشغيل (`RuntimeError`)** (`0/1` لكل مفتاح) | **رفض التشغيل (`RuntimeError`)** | **يختار `project` (`local`)** (`2/2` مقابل `0/2`) |

### ب) محاكاة الإقلاع الكامل (`import settings`) في الوضعين على النسخ المؤقتة
1. **الوضع المتجمد (`sys.frozen=True`) مع وجود `project.env` و`appdata.env` معاً بمفاتيح مختلفة (حتى مع وجود `sandbox_drive\*.enc`):**
   - تنجح `resolve_conflicting_backup_key` في اختيار `project` بناءً على ملفي `2026-09-19 .enc`، لكن **`resolve_conflicting_secret_key` يرفض التشغيل فوراً بـ `RuntimeError`** لعدم وجود صفوف في `email_settings` تحسم `SECRET_KEY`، مع بقاء الملفين دون حذف أو تعديل.
2. **الوضع المتجمد (`sys.frozen=True`) مع وجود `project.env` فقط (بجوار `exe`):**
   - ينسخه غير متلف إلى `%APPDATA%\SorourLogistics\.env` وتُحمّل مفاتيح `project.env` بنجاح.
3. **الوضع المتجمد (`sys.frozen=True`) مع وجود `appdata.env` فقط:**
   - يقرأ مفاتيح `appdata.env` بنجاح.
4. **وضع التطوير (`sys.frozen=False`، مثل التشغيل من `F:\Sorour_Logistics`):**
   - يقرأ `project.env` المحلي فقط ويتجاهل `%APPDATA%\SorourLogistics\.env` بالكامل، فيقلع بنجاح دون تعارض.

---

## 5. القاعدة الحية التي يستخدمها البرنامج فعلاً (قراءة المسار فقط)

- **البرنامج المثبّت الفعلي (تطبيق سطح المكتب v2.7.0 للمستخدم):**
  - اختصار سطح المكتب `C:\Users\Hp\Desktop\Sorour Logistics.lnk` يشير إلى:
    `C:\Users\Hp\AppData\Local\Programs\Sorour Logistics\frontend.exe` (بمجلد عمل `C:\Users\Hp\AppData\Local\Programs\Sorour Logistics`).
  - سجلّا `C:\Users\Hp\AppData\Local\SorourLogistics\logs\launcher.log` و`backend_server.log` يثبتان أن آخر تشغيل للتطبيق المثبّت كان بتاريخ `2026-12-11 23:45:22–23:45:38` وأطلق `C:\Users\Hp\AppData\Local\Programs\Sorour Logistics\backend.exe`.
  - ملف `.env` في مجلد التثبيت (`C:\Users\Hp\AppData\Local\Programs\Sorour Logistics\.env` بتاريخ `2026-09-29`, 108 بايت) لا يعرّف `DATABASE_PATH` (يعرّف `SECRET_KEY` و`ALLOW_DEV_AUTH_BYPASS` فقط).
  - وبحسب `default_db_path()` في `settings.py`، فإن القاعدة الحية للبرنامج المثبّت هي:
    **`C:\Users\Hp\AppData\Local\Programs\Sorour Logistics\sorour_logistics.db`** (مع `-wal` بحجم `770,472` بايت حتى `2026-12-11 23:45:11`).
- **قاعدة مستودع التطوير (`F:\Sorour_Logistics`):**
  - `F:\Sorour_Logistics\sorour_logistics.db` (`4,468,736` بايت، آخر تعديل `2026-12-12 17:32:35`) هي القاعدة التي يشير إليها `DATABASE_PATH='sorour_logistics.db'` في `project.env` عند التشغيل في وضع التطوير من `F:\Sorour_Logistics`، وهي المصدر المنسوخ في `F:\env_backup_2026_12_14`.

---

## 6. ما الذي أنشأ وحدّث ملف `AppData` (`%APPDATA%\SorourLogistics\.env`)؟ (بدليل من `history` و`LEDGER` والملفات)

1. **الإنشاء الأولي (`CreationTime = 2026-11-21 14:10:47`):**
   - في [`history/2026-11-21.md`](file:///F:/wt/fix-known/history/2026-11-21.md#L215-L276) (`WP-3.8` بتوقيت `2026-11-21 14:15:00`، وcommit `7c5be834` عند `14:14:51` و`666caf0d`)، أُضيف مسار `%APPDATA%\SorourLogistics\.env` في `utils/db_safety.py` و`settings.py`. تشغيل اختبارات/استيراد `settings.py` آنذاك دون عزل `APPDATA` أنشأ `C:\Users\Hp\AppData\Roaming\SorourLogistics\.env` في `2026-11-21 14:10:47` (قبل commit `WP-3.8` بـ 4 دقائق).
2. **التعديل الأخير (`LastWriteTime = 2026-12-12 17:33:44`):**
   - **في `LEDGER.md` و`history/`:** لا يوجد في `F:\sorour_program\COORD\LEDGER.md` أي قيد ليوم `2026-12-12` (القيود تغطي `2026-12-06..08` ثم `2026-12-13..14`)، ولا يوجد ملف `history/2026-12-12.md`.
   - **الأدلة المباشرة على القرص و`git log`:**
     - **ليس من البرنامج المثبّت:** سجل `launcher.log` و`backend_server.log` يثبتان أن التطبيق المثبّت (`frontend.exe`/`backend.exe`) لم يعمل في `2026-12-12` (آخر تشغيل له كان `2026-12-11 23:45`).
     - **وقع أثناء تشغيل/اختبار داخل مستودع التطوير `F:\Sorour_Logistics`:**
       1. في `git log` يوم `2026-12-12` بين checkpoint `47493190` (`17:15:34`) و`101882dc` (`17:47:22`)، أنتج تشغيل/إقلاع على قاعدة التطوير `F:\Sorour_Logistics\sorour_logistics.db` نسخة `F:\Sorour_Logistics\backups\daily_backup_20261212_173235.db` و`.json` (`created_at_utc = 2026-12-12T15:32:35Z` أي `17:32:35 +02:00`، `backup_type = Daily Automated`).
       2. بعد ذلك بـ 69 ثانية (`17:33:44`) عُدّل `C:\Users\Hp\AppData\Roaming\SorourLogistics\.env`، وبنيته المقروءة دون قيم تحتوي 5 أسطر بالترتيب المطابق حرفياً لاستدعاءَي `_append_env_lines` في `settings.py` القديم (`2f1d1ef2`): `(SECRET_KEY + ALLOW_DEV_AUTH_BYPASS)` ثم `(BACKUP_ENCRYPTION_KEY)`. وبما أن `env_file_path()` في الكود القديم (`2f1d1ef2:utils/db_safety.py:81-83`) كان يفضّل `%APPDATA%\SorourLogistics\.env` متى وُجد حتى في وضع التطوير/الاختبار (وهو السبب نفسه الذي كشفه `docs/reports/tasks/VERIFY-TOOLS.md` في فشل `test_backup_guard_startup_import_settings_fails_closed_subprocess`)، فإن تشغيلاً/اختباراً في `F:\Sorour_Logistics` استورد `settings.py` دون عزل `APPDATA` هو الذي حدّث الملف في `17:33:44`.

---

## 7. حالة مستودع `F:\Sorour_Logistics` والمجلد المؤقت

- `git -C F:\Sorour_Logistics status --short --untracked-files=no`: **فارغ (نظيف تماماً)**.
- المجلد المؤقت الخاص بالجلسة C (`%TEMP%\sorour_C\env_inv_tmp_20261215` وسكربت الفحص المؤقت): **محذوف بالكامل** بعد انتهاء التجارب.

---

## الحكم النهائي للدمج

- الكود في فرع `test/fix-known-failures` يعزل وضع التطوير/الاختبارات عن `%APPDATA%` نهائياً فلا يتكرر تلوّث ملف `AppData`، ولا يحذف أو يكتب فوق أي `.env` موجود، ويحسم تعارض `BACKUP_ENCRYPTION_KEY` عبر `nafeza_token` وملفات `.enc` (وقد اختار `project` بدقة على ملفي `2026-09-19 .enc`)، ويرفض الإقلاع بأمان (`fail-closed` + رسالة واضحة دون مساس بالملفين) عندما يتعارض `SECRET_KEY` دون دليل تشفيري حاسم في `email_settings`. *(ملاحظة تشغيلية للمالك فقط قبل أي تشغيل مستقبلي لنسخة exe جديدة على هذا الجهاز نفسه: ملف `%APPDATA%\SorourLogistics\.env` الحالي على الجهاز ناتج عن اختبارات التطوير بتاريخ 11-21 / 12-12، بينما تثبيت v2.7.0 في `AppData\Local\Programs\Sorour Logistics\` يحمل `.env` خاصاً به بتاريخ 09-29.)*

الخلاصة: آمن للدمج
