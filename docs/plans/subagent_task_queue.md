# 📋 قائمة المهام الموجهة للـ Sub-Agents للتنفيذ المتوازي دون تعارض
**ImportFlow ERP — Sorour Logistics**  
**تاريخ الإعداد:** 30 نوفمبر 2026  
**خط الأساس المعتمد:** `main` عند الـ commit `ac97cfd2`  
**المرجع:** `F:\sorour_program\REGISTER.md` + `F:\sorour_program\VERIFICATION_AND_RESOLUTION.md` + `docs/plans/integrated_release_plan_2026_11_30.md`  
**الحالة:** وثيقة تشغيلية جاهزة للتنفيذ الفوري (دون أي تعديل على الكود)

---

## 1. خريطة التتابع والتوازي (Execution Waves DAG)

يعتمد هذا الجدول على قاعدة أساسية: **لا يتشارك منفذان في أي ملف أو مجلد واحد في نفس الموجة**، بينما تبقى **الملفات المشتركة للمنسق وحده**.

```mermaid
flowchart TD
    WA["الموجة A: حصر المرحلة 1 (A1-A8) [مكتملة]"] --> G1
    WB0["الموجة B0: B0-T02 إصلاح اختبار التاريخ [منفرد مع A]"] --> G1
    G1{"بوابة 1: اعتماد REGISTER.md + حسم OD-06 + تأكيد T01"} --> WB1
    WB1["الموجة B1: B1-SHARED أكواد الرسائل وبارامترات النظام [المنسق فقط]"] --> WB2

    subgraph WB2["الموجة B2: 5 مسارات أمان متوازية (حتى 4 معاً)"]
        L1["L1: Auth 199m + WebSocket (T20, T27)"]
        L2["L2: Four-Eyes Approval (T28 + التحقق من T21)"]
        L3["L3: الإفراج والتعريفة (T22, T23 من stash@{1})"]
        L4["L4: تدقيق المالية (التحقق من T24 + فجوة T13)"]
        L5["L5: CargoX Mock + تدوير nafeza_token + LLM Gate (T25, T26, T29)"]
    end

    WB2 --> REV_B["مراجع مستقل REV-B يراجع كل Draft PR"]
    REV_B --> WC

    subgraph WC["الموجة C: تغييرات القاعدة والتزامن (تتابع صارم 1×1)"]
        C1["C1: هجرة GOEIC + أعمدة CargoX Mock (T30)"] --> C2["C2: القفل المتفائل (T31)"] --> C3["C3: موديول Stage Evidence (T32)"]
    end

    WC --> WD

    subgraph WD["الموجة D: الميزات المتقدمة والتقارير (5 مسارات متوازية)"]
        D1["D1: تأمين CIF و ACC3-T07/08/09 و BE45-T08 (T45)"]
        D2["D2: رادار الحاويات والعداد المزدوج و CBM (T46)"]
        D3["D3: مجدول نافذة والتعريفة الزمنية (T47, T43)"]
        D4["D4: فحص EUR.1 و UN/LOCODE (T42, T49)"]
        D5["D5: التسوية، قرار 43، أسعار الصرف، الدوسيه (T40, T41, T44, T48, T14, T15)"]
    end

    WD --> WE

    subgraph WE["الموجة E: تفكيك الشاشات والكثافة وحصانة الـ Overflow (4 مسارات)"]
        E1["E1: شاشات 80-83 (T50-A)"]
        E2["E2: شاشات 84-87 + جدول 86 (T50-B, T52 جزء)"]
        E3["E3: حماية الديالوجات من Overflow (T51)"]
        E4["E4: الجداول العريضة + تعميم الكثافة (T52, T53)"]
    end

    WE --> CP{"نقطة تفتيش المالك: إطلاق وظيفي مستقر أو المتابعة لـ v2"}
    CP --> WF["الموجة F (المرحلة 6): ثيم v2 والـ Design Tokens (T60-T63)"]
    WF --> WG["الموجة G (المرحلتان 7 و 8): التحصين، الاختبار الشامل، والإطلاق (T70-T80)"]
```

---

## 2. القواعد الملزمة لكل Sub-Agent (قواعد منع التعارض السبع)

1. **بيئة معزولة 100%:** لكل مسار `<ID>` مسار عمل مستقل في `F:\wt\<ID>`، وفرع جديد مشتق من أحدث `main` بعد الموجة السابقة، ومنفذ شبكة مستقل (`<port>`)، ونسخة قاعدة بيانات خاصة `F:\sorour_program\db\<ID>.db` مأخوذة بـ `sqlite backup` فقط.
2. **الأوامر المحظورة على الجميع:** يمنع استخدام `git stash`، `git stash apply`، `git gc`، `git branch -D`، `git worktree remove`، `git worktree prune`، `git rebase`، `--force`، `git merge` في `main`، أو `git push` على `main`.
3. **الدفع والـ PR:** المنفذ يدفع فرعه الفرعي فقط ويفتح `Draft PR`؛ لا يُسمح بالدمج الذاتي.
4. **حد الاختبارات:** المنفذ يشغّل اختبارات مساره المستهدفة فقط. البوابة الثقيلة الكاملة (`7785+` اختبار خلفية أو `2814+` اختبار فلاتر) تُشغّل واحدة فقط على الجهاز بإذن وجدولة **المنسق**.
5. **الكتابة خارج المستودع للتقارير:** كل تقارير المسارات تُكتب في `F:\sorour_program\reports\<ID>.md` (وليس داخل المستودع).
6. **تأمين القاعدة الحية:** يُحظر تماماً لمس `F:\Sorour_Logistics\sorour_logistics.db` أو قراءة `.env` في السجلات أو طباعة أي سر.
7. **التوقف الفوري (Stop the Line):** يتوقف الـ Sub-Agent فوراً ويرسل تقريراً للمنسق عند: الحاجة لتعديل ملف خارج قائمته، أو اكتشاف سر ظاهر، أو تعارض مع قاعدة تجارية أو مع `REGISTER.md`.

### 🔒 قائمة الملفات المشتركة (حكر للمنسق وحده — محظورة على جميع المنفذين)
- `alembic/` (ما عدا مسارات الموجة C المتتابعة بإذن المنسق)
- `database/models.py`
- `main.py`
- `settings.py`
- `modules/common/` (`system_messages.py`, `system_parameters.py`, `registration_validity.py`, إلخ)
- `docs/system_message_codes.json`
- `frontend/lib/core/localization/` (ملفات `.arb` و `app_localizations*.dart` و `system_message_catalog_*.dart`)
- `frontend/lib/core/theme/app_theme.dart`
- `utils/export_import_helper.py`
- `version.json`

> **قاعدة الطلبات المشتركة:** أي منفذ يحتاج تعديلاً في هذه الملفات (مثل إضافة كود رسالة أو بارامتر أو تسجيل راوتر) يتوقف عند تلك النقطة أو يترك الواجهة المحددة ويكتب **طلب تعديل ملف مشترك** في `F:\sorour_program\reports\<ID>.md` ليُنفَّذ عبر المنسق.

---

## 3. الموجة B0 — إصلاح خط الأساس الأخضر (تعمل فوراً بالتوازي / منفردة)

| المعرف | الدور | المهام | الفرع و الـ Worktree | المنفذ والقاعدة | الملفات المسموحة حصراً | شرط البدء | شرط الانتهاء |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **B0-T02** | منفذ | `T02` (إصلاح `test_execution_days_calculation` + فحص التواريخ الثابتة) — **منجز (`PR #1` / مراجعة `REV-B0`: مقبول)** | `F:\wt\B0-T02`<br>`fix/t02-acid-execution-days-test` (`b53b316e`) | `8002`<br>`F:\sorour_program\db\B0.db` | `tests/unit/test_dc01_acid_registration_verification.py` *(بموافقة المنسق بعد التحقق من `test_phase03a_characterization.py`: 24/24)* | تأكيد المالك للنسخة الاحتياطية `T01` | فشل الاختبار موثق قبل التعديل، نجاحه بعد التعديل، Draft PR `#1`، ومراجعة `REV-B0` (`مقبول`) |

### برومبت تشغيل Sub-Agent `B0-T02`
```text
أنت منفذ المسار B0-T02. المهمة: T02 (إصلاح اختبار test_execution_days_calculation وفحص افتراضات التواريخ الثابتة في اختبارات التوصيف).
القاعدة: main عند ac97cfd2.
worktree: F:\wt\B0-T02 ، الفرع: fix/t02-acid-execution-days-test ، المنفذ: 8002
DATABASE_PATH: F:\sorour_program\db\B0.db (نسخة من sorour_logistics.db عبر sqlite backup).
الملفات المسموحة:
- tests/unit/test_phase03a_characterization.py
(مسموح قراءة بقية tests/unit/ لاكتشاف أي تواريخ ثابتة أخرى وتوثيقها في التقرير دون تعديلها إلا بموافقة المنسق).
غيرها: توقف واكتب طلباً.

ممنوع: push على main، merge، rebase، --force، stash، gc، حذف فروع أو worktrees، stash apply، لمس القاعدة الحية أو .env، تشغيل البوابة الكاملة.

الخطوات:
1. تأكد من تأكيد المنسق لوجود النسخة الاحتياطية (T01).
2. اقرأ F:\sorour_program\REGISTER.md وقواعد المشروع في AGENTS.md، واعرض خطتك وانتظر موافقة المنسق.
3. شغّل الاختبار المعني أولاً وسجّل مخرجات الفشل الخام.
4. أصلح الاعتماد على التاريخ الثابت باستخدام تواريخ نسبية آمنة (relative dates) تحافظ على نفس القاعدة التجارية للاختبار دون تخفيف أي assertion.
5. شغّل tests/unit/test_phase03a_characterization.py فقط، وسجّل أي اختبارات أخرى تحتوي على تواريخ ثابتة مهددة بالانكسار.
6. اعمل commit نظيف، وادفع فرعك فقط، وافتح Draft PR.
7. اكتب تقريرك في F:\sorour_program\reports\B0-T02.md: الملفات، commits، النتائج الخام، والمخاطر.
```

---

## 4. بوابة 1 (Gate 1) + الموجة B1 — تجهيز الملفات المشتركة (المنسق فقط)

> [!IMPORTANT]
> **شرط تجاوز بوابة 1 قبل انطلاق B1:**
> 1. اعتماد المالك لـ `F:\sorour_program\REGISTER.md` (بما فيه حذف `T21` و`T24` كأعمال معلقة بعد إثبات دمجهما، وتثبيت `T22` و`T23` من `stash@{1}`).
> 2. إرفاق نص طلب المالك الأصلي لقرار 43 والقائمة البيضاء (`OD-06`) أو اعتماد الاستمرار على المحرك الحالي مؤقتاً.
> 3. دمج PR الخاص بـ `T02` ليصبح `main` أخضر.

| المعرف | الدور | المهام | الفرع و الـ Worktree | الملفات المسموحة حصراً | شرط البدء | شرط الانتهاء |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **B1-SHARED** | المنسق وحده | إضافة أكواد رسائل `stash@{1}` المطلوبة لـ `T22`/`T23` + تعريف بارامتر `EXTERNAL_LLM_PARSING_ENABLED` المطلوب لـ `T29` | `F:\wt\B1`<br>`chore/b1-shared-codes-and-params` | `docs/system_message_codes.json`<br>`modules/common/system_messages.py`<br>`modules/common/system_parameters.py`<br>`frontend/lib/core/localization/system_messages/system_message_catalog_{ar,en}.dart` | تجاوز بوابة 1 | نجاح اختبارات تكافؤ رسائل النظام، دمج PR لـ B1 في `main` قبل بدء Wave B2 |

### برومبت تشغيل `B1-SHARED` (المنسق)
```text
أنت المنسق المنفذ للموجة التحضيرية المشتركة B1-SHARED على main الأخضر بعد T02.
worktree: F:\wt\B1 ، الفرع: chore/b1-shared-codes-and-params ، المنفذ: 8003
DATABASE_PATH: F:\sorour_program\db\B1.db (نسخة بـ sqlite backup).
المهمة (بدون أي منطق ميزات):
1. أضف أكواد الرسائل التالية (المرجعية من git diff "stash@{1}^" "stash@{1}") إلى docs/system_message_codes.json و modules/common/system_messages.py وكتالوجات الواجهة system_message_catalog_ar.dart و system_message_catalog_en.dart:
   - CC_ALREADY_RELEASED
   - CC_ALREADY_PAID
   - CC_DELETE_NOT_ALLOWED
   - CC_INVOICE_DUPLICATE
   - CCQ_RFQ_AWARDED
   - CT_TARIFF_RATE_MISSING
   (ملاحظة: DCA_SAME_REVIEWER و DCA_TICKET_CLOSED موجودان مسبقاً في main — لا تكررها).
2. أضف تعريف البارامتر EXTERNAL_LLM_PARSING_ENABLED (القيمة الافتراضية False) في modules/common/system_parameters.py تمهيداً للمهمة T29.
3. شغّل اختبارات نظام الرسائل والترجمة والـ contract parity الخاصة بها فقط.
4. افتح Draft PR بعد التحقق واطلب مراجعة المراجع REV-B قبل الدمج في main.
```

---

## 5. الموجة B2 — مسارات الأمان وسلامة البيانات (5 مسارات متوازية خالية من التعارض)

> [!NOTE]
> يُنصح بتشغيل **3 إلى 4 مسارات معاً بالتوازي** (مثلاً `L1 + L2 + L3 + L5` معاً، بينما `L4` خفيف وسريع ويمكن إلحاقه فور انتهاء أي مسار). التداخل في الملكية بين `L1..L5` يساوي **صفر (0 ملف مشترك)**.

### مصفوفة مسارات الموجة B2
| المسار | المهام | الـ Worktree والفرع | المنفذ والقاعدة | الملفات المسموحة حصراً | الملفات الممنوعة / الملاحظات |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **L1** | `T20` ثم `T27` | `F:\wt\L1`<br>`feat/b2-l1-auth-ws-hardening` | `8011`<br>`F:\sorour_program\db\L1.db` | `modules/auth/`<br>`modules/notifications/`<br>`modules/users/service.py` (استدعاء فصل WebSocket فقط)<br>`frontend/lib/features/auth/`<br>`frontend/lib/core/network/api_client.dart`<br>`frontend/test/auth_auto_refresh_lifecycle_test.dart`<br>`tests/unit/test_auth_*.py` + `tests/unit/test_ws_user_revocation.py` | يُحظر لمس `alembic/` و `settings.py` و `scripts/ci/`; إذا تطلبت `T20` تعديلاً في `settings.py` من فرع `feat/auto-refresh-access-token` يُكتب طلب للمنسق |
| **L2** | `T28` (`BE03-T10`) + تحقق `T21` | `F:\wt\L2`<br>`feat/b2-l2-four-eyes-approval` | `8012`<br>`F:\sorour_program\db\L2.db` | `modules/docs_customs_approval/router.py`<br>`modules/docs_customs_approval/service.py`<br>`modules/docs_customs_approval/validators.py`<br>`tests/unit/test_docs_customs_approval.py` | **تنبيه:** `T21` مدمجة بالفعل في `modules/import_documentation/` — قراءة وتشغيل `test_phase03a_service.py` للتأكيد فقط دون تعديل |
| **L3** | `T22` ثم `T23` | `F:\wt\L3`<br>`feat/b2-l3-clearance-tariff-guards` | `8013`<br>`F:\sorour_program\db\L3.db` | `modules/customs_clearance/service.py`<br>`modules/customs_clearance/validators.py`<br>`modules/customs_tariff/repository.py`<br>`modules/customs_tariff/router.py`<br>`modules/customs_tariff/service.py`<br>`tests/unit/test_t22_clearance_release_lock.py`<br>`tests/unit/test_t23_same_day_tariff.py` | **حظر `git stash apply` نهائياً!** استخدم `git diff "stash@{1}^" "stash@{1}"` كمرجع قراءة فقط، وأعد الكتابة على `main` بعد `B1`. ممنوع لمس `modules/auth/permissions.py` أو `docs/system_message_codes.json` |
| **L4** | تحقق `T24` + فجوة `T13` (`created_by` الفارغ) | `F:\wt\L4`<br>`test/b2-l4-financial-audit-verify` | `8014`<br>`F:\sorour_program\db\L4.db` | `modules/financial_approval/` (فقط إن وُجدت فجوة)<br>`tests/unit/test_t24_financial_audit_fields.py` | **تنبيه:** `T24` مدمجة مسبقاً (`adf350e56`). ركّز على توثيق تغطية `created_by`/`updated_by` وسد ثغرة `created_by` الفارغ المؤجلة من `T13` |
| **L5** | `T25` + `T26` + `T29` | `F:\wt\L5`<br>`feat/b2-l5-integrations-crypto-llm-gate` | `8015`<br>`F:\sorour_program\db\L5.db` | `modules/cargox/` (عدا تعديلات الأعمدة لو لزم هجرة)<br>`modules/integrations/`<br>`scripts/rotate_secret_key.py`<br>`modules/import_companies/repository.py` (قراءة/توافق التشفير فقط لو لزم)<br>`utils/crypto_utils.py`<br>`modules/import_documentation/ai_document_parser.py`<br>`modules/import_documentation/service.py`<br>`tests/unit/test_t25_cargox_mock_isolation.py`<br>`tests/unit/test_rotate_secret_key.py`<br>`tests/unit/test_pl04_smart_doc_extraction.py` | لا تعدّل `alembic/` أو `database/models.py` أو `settings.py` أو `modules/common/`. اكتب طلب هجرة أعمدة `is_mock`/`is_simulated` لجدول `cargox_envelopes` للمنسق لتُنفذ في الموجة `C1`، ونفّذ الآن عزل مسار العمل `_handle_cargox_seal_transfer_workflow` وحظر توليد ACID الوهمي في وضع الإنتاج |

---

### برومبتات تشغيل Wave B2 الجاهزة

#### أ. برومبت Sub-Agent `L1` (`T20` + `T27`)
```text
أنت منفذ المسار L1. المهام: T20 (تطبيق فرع التوكن الممتد 199 دقيقة من feat/auto-refresh-access-token) ثم T27 (إعادة التحقق الدوري من تفعيل المستخدم في WebSocket وإغلاق القنوات عند التعطيل أو تغيير كلمة المرور).
القاعدة: main بعد دمج الموجة B1 (<B1_HEAD_SHA>).
worktree: F:\wt\L1 ، الفرع: feat/b2-l1-auth-ws-hardening ، المنفذ: 8011
DATABASE_PATH: F:\sorour_program\db\L1.db (نسخة بـ sqlite backup).

الملفات المسموحة حصراً:
- modules/auth/**
- modules/notifications/**
- modules/users/service.py (استدعاء disconnect_user_sockets عند التعطيل/تغيير كلمة المرور فقط)
- frontend/lib/features/auth/**
- frontend/lib/core/network/api_client.dart
- frontend/test/auth_auto_refresh_lifecycle_test.dart
- tests/unit/test_auth_*.py و tests/unit/test_ws_user_revocation.py
غيرها (بما في ذلك settings.py أو alembic/ أو scripts/ci/): توقف واكتب طلباً صريحاً للمنسق.

ممنوع: push على main، merge، rebase، --force، stash، gc، حذف فروع أو worktrees، stash apply، لمس القاعدة الحية أو .env، تشغيل البوابة الكاملة.

الخطوات:
1. اقرأ F:\sorour_program\REGISTER.md وتقرير A6 (بند A6-03) وقواعد المشروع، واعرض خطتك وانتظر موافقة المنسق.
2. لا تدمج فرع feat/auto-refresh-access-token تلقائياً؛ قارن ملفاته ضمن قائمتك المسموحة وأعد كتابة التغييرات بنظافة فوق main الحالي، واطلب من المنسق أي سطر لازم في settings.py أو backend_checks.py.
3. بالنسبة لـ T27: اكتب اختباراً يفشل أولاً يثبت بقاء اتصال WebSocket نشطاً بعد تعطيل المستخدم، ثم اربط ConnectionManager بـ user_id وتحقق من is_active و token_version دورياً وأغلق المقبس بكود 1008 فور التعطيل.
4. شغّل اختبارات المصادقة والـ WebSocket الخاصة بمسارك فقط + اختبارات الواجهة test/auth_auto_refresh_lifecycle_test.dart، واذكر ما لم تختبره (مثل نوافذ الملفات أو sleep إذا لم تُختبر يدوياً).
5. اعمل commit نظيف، وادفع فرعك فقط، وافتح Draft PR.
6. اكتب تقريرك في F:\sorour_program\reports\L1.md: الملفات، commits، النتائج الخام، المخاطر، وأي طلبات على الملفات المشتركة.
```

#### ب. برومبت Sub-Agent `L2` (`T28` + تحقق `T21`)
```text
أنت منفذ المسار L2. المهمة الرئيسية: T28 (تطبيق مبدأ المراجعة الرباعية Four-Eyes وقفل تعديل تذاكر التصحيح المغلقة BE03-T10، بالمرجعية من commit 9265afde).
ملحوظة: المهمة T21 (DOC_ACID_CONFLICT في modules/import_documentation/) مدمجة مسبقاً في main — لا تعدّل ملفاتها، فقط شغّل test_phase03a_service.py للتأكد.
القاعدة: main بعد دمج الموجة B1 (<B1_HEAD_SHA>).
worktree: F:\wt\L2 ، الفرع: feat/b2-l2-four-eyes-approval ، المنفذ: 8012
DATABASE_PATH: F:\sorour_program\db\L2.db (نسخة بـ sqlite backup).

الملفات المسموحة حصراً:
- modules/docs_customs_approval/router.py
- modules/docs_customs_approval/service.py
- modules/docs_customs_approval/validators.py
- tests/unit/test_docs_customs_approval.py
غيرها (بما في ذلك docs/system_message_codes.json): توقف واكتب طلباً للمنسق.

ممنوع: push على main، merge، rebase، --force، stash، gc، حذف فروع أو worktrees، stash apply، لمس القاعدة الحية أو .env، تشغيل البوابة الكاملة.

الخطوات:
1. اقرأ F:\sorour_program\REGISTER.md وتفاصيل A1-30 في reports\A1.md، واعرض خطتك وانتظر موافقة المنسق.
2. اكتب الاختبارات في tests/unit/test_docs_customs_approval.py لتفشل أولاً:
   - رفض اعتماد الجلسة برمز 409 DCA_SAME_REVIEWER إذا تطابق المراجع التجاري والمراجع الجمركي.
   - رفض تعديل تذاكر التصحيح المغلقة أو المحلولة برمز 409 DCA_TICKET_CLOSED.
   - حصر تغيير الحالة في PUT /tickets/{id} على Open / Sent to Supplier (422 لغير ذلك).
3. افحص git show 9265afde كمرجع قراءة فقط، وأعد كتابة التغييرات نظيفة على الكود الحالي في modules/docs_customs_approval/.
4. شغّل tests/unit/test_docs_customs_approval.py و tests/unit/test_phase03a_service.py فقط.
5. اعمل commit نظيف، وادفع فرعك فقط، وافتح Draft PR.
6. اكتب تقريرك في F:\sorour_program\reports\L2.md: الملفات، commits، النتائج الخام، المخاطر، وأي طلبات على الملفات المشتركة.
```

#### ج. برومبت Sub-Agent `L3` (`T22` + `T23`)
```text
أنت منفذ المسار L3. المهام: T22 (منع تعديل أو سداد الرسوم الجمركية بعد الإفراج النهائي أو السداد الكامل) ثم T23 (معالجة تحديث التعريفة الجمركية في نفس اليوم ومنع النسخ الوهمية عند عدم تغير النسب).
القاعدة: main بعد دمج الموجة B1 (<B1_HEAD_SHA>). (الأكواد CC_ALREADY_RELEASED, CC_ALREADY_PAID, CC_DELETE_NOT_ALLOWED, CC_INVOICE_DUPLICATE, CT_TARIFF_RATE_MISSING جاهزة بالفعل في main من B1).
worktree: F:\wt\L3 ، الفرع: feat/b2-l3-clearance-tariff-guards ، المنفذ: 8013
DATABASE_PATH: F:\sorour_program\db\L3.db (نسخة بـ sqlite backup).

الملفات المسموحة حصراً:
- modules/customs_clearance/service.py
- modules/customs_clearance/validators.py
- modules/customs_tariff/repository.py
- modules/customs_tariff/router.py
- modules/customs_tariff/service.py
- tests/unit/test_t22_clearance_release_lock.py
- tests/unit/test_t23_same_day_tariff.py
غيرها (خاصة modules/auth/permissions.py و docs/system_message_codes.json و modules/common/system_messages.py): ممنوع لمسها نهائياً؛ إن احتجت إضافة عليها اكتب طلباً للمنسق.

ممنوع: git stash apply (ممنوع منعاً باتاً)، push على main، merge، rebase، --force، stash، gc، حذف فروع أو worktrees، لمس القاعدة الحية أو .env، تشغيل البوابة الكاملة.

الخطوات:
1. اقرأ F:\sorour_program\REGISTER.md وتقرير A8، وافحص التعديلات المرجعية عبر:
   git diff "stash@{1}^" "stash@{1}" -- modules/customs_clearance modules/customs_tariff
   اعرض خطتك للمنسق وانتظر موافقته قبل الكتابة.
2. اكتب اختبارات تفشل أولاً في test_t22_clearance_release_lock.py و test_t23_same_day_tariff.py تغطي:
   - 409 CC_ALREADY_RELEASED و CC_ALREADY_PAID في مسارات CS-03 و CL-01..CL-04 والحذف.
   - تحديث التعريفة في نفس يوم effective_from بدون خطأ قيد تفرد، ومنع إنشاء نسخة تاريخية مع عدم تغير النسب (_has_rate_change).
3. أعد كتابة التغييرات نظيفة على الكود الحالي، وشغّل اختبارات التخليص والتعريفة لمسارك فقط.
4. اعمل commit نظيف، وادفع فرعك فقط، وافتح Draft PR.
5. اكتب تقريرك في F:\sorour_program\reports\L3.md: الملفات، commits، النتائج الخام، المخاطر، وأي طلبات على الملفات المشتركة.
```

#### د. برومبت Sub-Agent `L4` (تحقق `T24` وسد فجوة `created_by` الفارغ)
```text
أنت منفذ المسار L4. المهمة: مراجعة وتحقق T24 (إلزامية created_by و updated_by في modules/financial_approval/ المدمجة مسبقاً بالكوميت adf350e56) + سد اختبار created_by الفارغ المؤجل في T13.
القاعدة: main بعد دمج الموجة B1 (<B1_HEAD_SHA>).
worktree: F:\wt\L4 ، الفرع: test/b2-l4-financial-audit-verify ، المنفذ: 8014
DATABASE_PATH: F:\sorour_program\db\L4.db (نسخة بـ sqlite backup).

الملفات المسموحة حصراً:
- modules/financial_approval/**
- tests/unit/test_t24_financial_audit_fields.py
غيرها: توقف واكتب طلباً للمنسق.

ممنوع: push على main، merge، rebase، --force، stash، gc، حذف فروع أو worktrees، stash apply، لمس القاعدة الحية أو .env، تشغيل البوابة الكاملة.

الخطوات:
1. افحص كل مسارات الإنشاء والاعتماد والصرف والتسوية والاستنساخ في modules/financial_approval/ (بما فيها payment_request_service.py و budget_variance_service.py و repository.py).
2. تحقق مما يحدث عند تمرير created_by فارغ أو None أو الاعتماد على التوكن الحالي، واكتب اختبارات شاملة في tests/unit/test_t24_financial_audit_fields.py (تبدأ بفحص أي فجوة فعلية قبل إغلاقها إن وُجدت).
3. شغّل اختبارات financial_approval الخاصة بمسارك فقط.
4. اعمل commit، وادفع فرعك فقط، وافتح Draft PR (أو تقريراً بالإتمام إذا كانت كل الاختبارات ناجحة بدون حاجة لتعديل كود).
5. اكتب تقريرك في F:\sorour_program\reports\L4.md: الملفات، commits، النتائج الخام، والمخاطر.
```

#### هـ. برومبت Sub-Agent `L5` (`T25` + `T26` + `T29`)
```text
أنت منفذ المسار L5. المهام الثلاث:
- T25: عزل وضع المحاكاة في CargoX/Nafeza بحيث يمنع _handle_cargox_seal_transfer_workflow نقل المرحلة الرسمية (LifecycleBoard STEP_10 -> STEP_11) وتوليد مهام SH-04 وتحديث import_files عند تفعيل المحاكاة (is_mock == True)، ومنع توليد أرقام ACID وهمية بوضع PRODUCTION (فشل مغلق Fail-closed).
- T26: توسيع سكربت scripts/rotate_secret_key.py ليدعم تدوير BACKUP_ENCRYPTION_KEY وإعادة تشفير import_companies.nafeza_token (AES-256-GCM) دون فقدان صامت أو إتلاف البيانات.
- T29: تفعيل بوابة حظر استدعاء LLM الخارجية عند تعطيل EXTERNAL_LLM_PARSING_ENABLED (المهمة BE03-T20 من commit 643ac53a).

القاعدة: main بعد دمج الموجة B1 (<B1_HEAD_SHA>) الذي يتضمن EXTERNAL_LLM_PARSING_ENABLED.
worktree: F:\wt\L5 ، الفرع: feat/b2-l5-integrations-crypto-llm-gate ، المنفذ: 8015
DATABASE_PATH: F:\sorour_program\db\L5.db (نسخة بـ sqlite backup).

الملفات المسموحة حصراً:
- modules/cargox/cargox_envelope_service.py
- modules/cargox/mock_mode.py
- modules/cargox/nafeza_client.py
- modules/cargox/schemas.py
- modules/integrations/cargox_client.py
- modules/integrations/nafeza_client.py
- scripts/rotate_secret_key.py
- utils/crypto_utils.py
- modules/import_companies/repository.py (قراءة/مواءمة تشفير التوكن عند الحاجة فقط)
- modules/import_documentation/ai_document_parser.py
- modules/import_documentation/service.py
- tests/unit/test_t25_cargox_mock_isolation.py
- tests/unit/test_rotate_secret_key.py
- tests/unit/test_pl04_smart_doc_extraction.py

ممنوع لمسها: alembic/، database/models.py، settings.py، modules/common/، docs/system_message_codes.json.
⚠️ تنبيه قاعدة البيانات لـ T25: إضافة أعمدة دائمة مثل is_mock/is_simulated على جدولي cargox_envelopes و import_files تتطلب Alembic Migration من اختصاص الموجة C1؛ لذلك نفّذ الآن حماية طبقة الخدمات والـ API والـ Response، وسجّل في تقريرك طلباً محدداً للمنسق بإضافة هجرة العمود في الموجة C1 (مع فحص startup check لـ nafeza_token في settings.py).

ممنوع: push على main، merge، rebase، --force، stash، gc، حذف فروع أو worktrees، stash apply، لمس القاعدة الحية أو .env، تشغيل البوابة الكاملة.

الخطوات:
1. اقرأ F:\sorour_program\REGISTER.md وتقريري A6 و VERIFICATION_AND_RESOLUTION.md (بند 3) و git show 643ac53a، واعرض خطتك وانتظر موافقة المنسق.
2. لكل من T25 و T26 و T29: اكتب اختباراً يفشل أولاً ثم أعد كتابة الحل نظيفاً على main.
3. شغّل اختبارات مسارك فقط (cargox/integrations, rotate_secret_key, pl04_smart_doc_extraction) مع التأكد من عدم طباعة أي سر أو مفتاح تشفير.
4. اعمل commit نظيف، وادفع فرعك فقط، وافتح Draft PR.
5. اكتب تقريرك في F:\sorour_program\reports\L5.md مع قسم صريح لطلبات الملفات المشتركة وهجرة الموجة C1.
```

---

## 6. مراجع PRs المستقل — `REV-B` (1 إلى 2 Sub-Agents بالتوازي قراءة فقط)

| المعرف | الدور | النطاق | الملفات المسموحة | شرط البدء |
| :--- | :--- | :--- | :--- | :--- |
| **REV-B1 / REV-B2** | مراجع مستقل | مراجعة كل `Draft PR` ناتج من `B0`, `B1`, `L1..L5` واللاحق من الموجات `C`, `D`, `E` | قراءة فقط (`git diff` + تشغيل اختبارات الـ PR في worktree معزول دون أي تعديل) | فتح أي Draft PR (بشرط أن المراجع لم يكتب كود الـ PR) |

### برومبت تشغيل Sub-Agent المراجع (`REV`)
```text
أنت المراجع المستقل (Reviewer) لـ PR رقم <PR_NUM> الخاص بالمسار <TRACK_ID>. لم تكتب هذا الكود. وضعك: قراءة فقط — ممنوع تعديل أو حفظ أي ملف داخل المستودع.
تحقق بدقة من البنود الستة التالية:
1. كافة الملفات المعدلة تقع حصراً ضمن القائمة المسموحة للمسار <TRACK_ID> (لا مساس بملفات مشتركة أو مسارات أخرى).
2. يوجد اختبار حقيقي يفشل بدون التغيير وينجح بعده (تأكد من منطق الاختبار وعدم تخفيف أو تعطيل أي assertion سابق).
3. الالتزام التام بقواعد الأمان، الصلاحيات، حظر الأسرار، وعدم لمس القاعدة الحية sorour_logistics.db.
4. عدم وجود تسرب نصوص عربية صريحة في الكود أو قاعدة البيانات (استخدام نظام الأكواد والترجمة فقط).
5. جميع النتائج والاختبارات مرفوعة على نفس رقم الـ commit الأخير في الـ PR.
6. إذا تضمن المسار طلباً لملف مشترك، تأكد من وضوحه واكتماله.

أخرج حكمك في F:\sorour_program\reports\REV_<TRACK_ID>.md بصيغة حاسمة:
(مقبول / مرفوض) مع ذكر الملف والسطر والأدلة الخام لكل ملاحظة. لا تعدل شيئاً.
```

---

## 7. الموجة C — قاعدة البيانات والتزامن (تتابع صارم 100% بعد دمج كل B2)

> [!CAUTION]
> **القاعدة الذهبية للموجة C:** تغييرات Alembic تُنفّذ وتُدمج **واحدة تلو الأخرى بالتتابع الصارم** (لا يبدأ `C2` حتى يُدمج `C1` في `main`؛ ولا يبدأ `C3` حتى يُدمج `C2` في `main`) لضمان رأس Alembic واحد نظيف بدون تشعب (`multiple heads`).

| الترتيب | المعرف | المهام | الفرع و الـ Worktree | النطاق والملفات المسموحة | شرط البدء |
| :---: | :--- | :--- | :--- | :--- | :--- |
| **1** | **C1-T30** | `T30` هجرة دفاعية لجداول GOEIC والخطوات والشهادات + عمود `is_mock`/`is_simulated` لـ `cargox_envelopes` و `import_files` | `F:\wt\C1`<br>`feat/c1-t30-defensive-migration` | `alembic/versions/<new>_goeic_defensive_and_mock_cols.py` + تحديث موديلات `cargox/model.py` و `import_files/model.py` وربط الفحص في `L5` | دمج كل PRs الموجة B2 |
| **2** | **C2-T31** | `T31` القفل المتفائل (من `feat/optimistic-locking` — 9 commits للخلفية + 409 بالواجهة) | `F:\wt\C2`<br>`feat/c2-t31-optimistic-locking` | تعديلات عمود `version` وهجرة Alembic جديدة فوق رأس `C1`، `modules/common/record_version.py`، العقود المتأثرة، ومكون 409 في `frontend/` | دمج `C1-T30` في `main` |
| **3a** | **C3-T32-BE** | `T32` باك إند وهجرة موديول أدلة المراحل `Stage Evidence` (من `feat/track4` commit `1844cfb4`) | `F:\wt\C3-BE`<br>`feat/c3-t32-stage-evidence-be` | `alembic/versions/<new>_stage_evidence_logs_table.py` (فوق رأس `C2`)، `modules/stage_evidence/`، `tests/unit/test_stage_evidence.py` (وطلب `main.py` و `database/models.py` و `seed_rbac.py` من المنسق) | دمج `C2-T31` في `main` |
| **3b** | **C3-T32-FE** | `T32` واجهة أدلة المراحل `Stage Evidence` | `F:\wt\C3-FE`<br>`feat/c3-t32-stage-evidence-fe` | `frontend/lib/features/stage_evidence/`، ربطها في `customs_clearance_screen.dart`، `frontend/test/stage_evidence_test.dart` (بعد تسليم عقود الـ API من `C3-BE`) | اعتماد عقد الـ API في `C3-BE` |

*(يُستخدم مع كل من `C1`, `C2`, `C3-BE`, `C3-FE` نفس قالب **برومبت المنفذ** مع تجربة الترقية الإلزامية على نسخة من القاعدة الحية عند `31d07e809725` والتأكد من `alembic heads` = رأس واحد فقط وتمرير `scripts/check_schema_drift.py`).*

---

## 8. الموجة D — الوظائف المتقدمة والتقارير المالية (5 مسارات متوازية بعد دمج C)

تتوزع المهام `T40`–`T49` + `T14`–`T15` على **5 مسارات معزولة تماماً في الملفات** (بالإضافة إلى أي تعديل مشترك في `utils/export_import_helper.py` أو `modules/common/` يتولاه المنسق):

| المسار | المهام المشمولة | الـ Worktree والفرع | الملفات المسموحة حصراً | القرار المطلوب قبل التنفيذ |
| :--- | :--- | :--- | :--- | :--- |
| **D1** | `T45` (تأمين CIF `ACC3-T12`) + `ACC3-T07` + `ACC3-T08` + `ACC3-T09` + `BE45-T08` | `F:\wt\D1`<br>`feat/d1-insurance-cif-rfq` | `modules/cargo_insurance/`<br>`modules/freight_quotations/`<br>`frontend/lib/features/cargo_insurance/`<br>`tests/unit/test_cargo_insurance.py`<br>`tests/unit/test_freight_quotations.py`<br>`tests/unit/test_be45_insurance_bounds.py` | اعتماد المالك لأحد خياري معادلة CIF (`CONF-04`: `Invoice + Freight` أم `+ Other Costs`) |
| **D2** | `T46` (رادار الحاويات المرجعة `ACC3-T10` + العداد المزدوج `LOG-DUAL-001`) + `BE45-T07` + `BE45-T22` + `ACC3-T13` | `F:\wt\D2`<br>`feat/d2-demurrage-radar-cbm` | `modules/demurrage_detention/`<br>`modules/cbm_calculator/`<br>`tests/unit/test_tr02_demurrage_detention_radar.py`<br>`tests/unit/test_session3_track3_logistics_wr_dual_clock.py`<br>`tests/unit/test_be45_policy_validation.py`<br>`tests/unit/test_be45_bk02_response.py`<br>`tests/unit/test_cbm_calculator.py` | لا يوجد قرار معلق |
| **D3** | `T47` (مجدول نافذة `nafeza_scheduler.py` + `ACC1-T05` رسوم الاستشارة من `feat/track2`) + `T43` (سريان التعريفة الزمنية) | `F:\wt\D3`<br>`feat/d3-nafeza-scheduler-tariff-dates` | `modules/integrations/nafeza_scheduler.py`<br>`modules/customs_consultation/`<br>`modules/customs_tariff/`<br>`frontend/lib/features/customs_tariff/`<br>`tests/unit/test_track2_*.py` | تأكيد المنسق على الحاجة لهجرة عمود `decree_reference` في `customs_tariffs` (الملاحظة A5-02 تشير إلى وجود هجرة `bb11aa22cc44` مسبقاً — تحقق قبل الطلب) |
| **D4** | `T42` (محرك تحقق خانات EUR.1 من `feat/eur1-boxes-validation`) + `T49` (رموز UN/LOCODE الخماسية ومنع ابتلاع أخطاء الواجهة) | `F:\wt\D4`<br>`feat/d4-eur1-unlocode` | `modules/import_documentation/` (تحقق EUR.1 فقط)<br>`modules/transport_locations/`<br>`frontend/lib/features/import_documentation/`<br>`frontend/lib/features/transport_locations/`<br>`tests/unit/test_eur1_boxes_validation.py`<br>`tests/unit/test_transport_locations.py` | لا يوجد قرار معلق |
| **D5** | `T40` (تحقق تسوية track1) + `T41` (تصدير حقول قرار 43) + `T44` (أسعار الصرف التاريخية) + `T48` (تصفير تصدير الدوسيه) + `T14`/`T15` (التصدير والدوسيه) | `F:\wt\D5`<br>`feat/d5-settlement-fx-dossier-export` | `modules/financial_settlement/`<br>`modules/currencies/`<br>`modules/file_closure/`<br>`frontend/lib/features/currencies/`<br>`frontend/lib/features/comprehensive_report/`<br>`frontend/lib/features/financial_settlement/`<br>(وطلب أي تحديث على `utils/export_import_helper.py` من المنسق) | **قرار `OD-07`** (سياسة تصفير تاريخ تصدير الدوسيه عند إعادة الفتح) + **`OD-06`** (نص قرار 43 النهائي لـ `T41`) |

### قالب برومبت موحد لمسارات الموجة D (`D1`–`D5`)
```text
أنت منفذ المسار <D_ID> ضمن الموجة D. المهام المسندة إليك: <T_LIST>.
القاعدة: main بعد دمج الموجة C بالكامل (<WAVE_C_HEAD_SHA>).
worktree: F:\wt\<D_ID> ، الفرع: <BRANCH_NAME> ، المنفذ: <8021..8025>
DATABASE_PATH: F:\sorour_program\db\<D_ID>.db (نسخة بـ sqlite backup).
الملفات المسموحة حصراً: <LIST_FROM_TABLE>.
غيرها (بما في ذلك alembic/ و database/models.py و modules/common/ و utils/export_import_helper.py و docs/system_message_codes.json): ممنوع لمسها؛ توقف واكتب طلباً للمنسق.

ممنوع: push على main، merge، rebase، --force، stash، gc، حذف فروع أو worktrees، stash apply، لمس القاعدة الحية أو .env، تشغيل البوابة الكاملة.

الخطوات:
1. تحقق من حسم أي قرار مالك مرتبط بمسارك (مثل CONF-04 لـ D1 أو OD-07 لـ D5) في REGISTER.md، واعرض خطتك للمنسق وانتظر الموافقة.
2. إذا كانت مهمتك تنقل شغلاً من فرع قديم (feat/track2 أو feat/track3 أو feat/eur1-boxes-validation): لا تدمج الفرع القديم؛ افحص الفروق كمرجع فقط وأعد الكتابة نظيفة على main مع اختبار يفشل قبل التعديل وينجح بعده.
3. شغّل اختبارات مسارك فقط (الخلفية + الواجهة إن شملها المسار).
4. commit، وادفع فرعك فقط، وافتح Draft PR.
5. اكتب تقريرك في F:\sorour_program\reports\<D_ID>.md متضمناً نتائج الحسابات المرجعية ومعايير القبول.
```

---

## 9. الموجة E — تفكيك الشاشات والكثافة وحصانة الـ Overflow (4 مسارات متوازية + نقطة تفتيش)

> [!IMPORTANT]
> **ملف الترجمة المشترك (`app_localizations` & `.arb`):** لأن كافة مسارات الموجة E تفصل نصوصاً عربية صريحة للترجمة، يُمنع تعديل ملفات `frontend/lib/core/localization/` مباشرة من قِبل `E1..E4`. يلتزم كل مسار بإرفاق ملف JSON/جدول مفاتيح الترجمة المقترحة في تقريره `reports\<E_ID>.md`، ويقوم **المنسق** بدمج المفاتيح في دفعة واحدة نظيفة قبل فتح اختبار التحليل (`flutter analyze`).

| المسار | المهام | الـ Worktree والفرع | المجلدات المسموحة حصراً | الهدف ومعيار القبول |
| :--- | :--- | :--- | :--- | :--- |
| **E1** | `T50-A` (شاشات 80 إلى 83) | `F:\wt\E1`<br>`feat/e1-screens-80-83-density-i18n` | `frontend/lib/features/container_tracking/`<br>`frontend/lib/features/split_shipments/`<br>`frontend/lib/features/multimodal_freight/`<br>`frontend/lib/features/customs_regimes/` | ربط `displayDensityProvider`، إزالة النصوص الصريحة، التزام سقف `<400` سطر للملف، وإزالة العروض الثابتة الخطرة (380px, 440px, 480px) |
| **E2** | `T50-B` (شاشات 84 إلى 87 + جدول 86 في `T52`) | `F:\wt\E2`<br>`feat/e2-screens-84-87-density-i18n` | `frontend/lib/features/trade_agreements/`<br>`frontend/lib/features/logistics_exceptions/`<br>`frontend/lib/features/deposits_recovery/`<br>`frontend/lib/features/vendor_quality/` | ربط `displayDensityProvider` لشاشات 84-86، إصلاح أعمدة جدول 86 (`1184px`) بالتمرير الأفقي، وتفكيك حوار إضافة تقييم المورد في 87 (`<180` سطر للشاشة) |
| **E3** | `T51` (حماية النوافذ الحوارية من الـ Overflow على 1366×768) | `F:\wt\E3`<br>`feat/e3-t51-dialog-overflow-guard` | نوافذ الديالوج في المجالات غير المتقاطعة:<br>`frontend/lib/features/cargox/`<br>`frontend/lib/features/customs_clearance/`<br>`frontend/lib/features/financial_approval/`<br>`frontend/lib/features/import_files/`<br>`frontend/lib/features/comprehensive_report/`<br>(الديالوجات في `core/widgets/` يطلب تعديلها من المنسق) | استبدال `height: 720..780` و `maxHeight: 720..780` بنسب مرنة `MediaQuery.sizeOf(context).height * 0.85` مع `SingleChildScrollView` |
| **E4** | `T52` (الجداول العريضة الـ 12) + `T53` (تعميم الكثافة الثلاثية) | `F:\wt\E4`<br>`feat/e4-t52-t53-tables-and-density` | `frontend/lib/features/lifecycle_board/` (`kanban_shipments_table.dart` — `1930px`)<br>`frontend/lib/features/purchase_orders/` (`po_reconciliation_history_section.dart` — `1737px`)<br>`frontend/lib/features/shipping_scenarios/`<br>`frontend/lib/features/import_documentation/`<br>`frontend/lib/features/legal_claims/`<br>`frontend/lib/features/customs_tariff/`<br>(والشاشات خارج نطاق `E1, E2, E3`) | تمكين التمرير الأفقي الحر أو `EnterpriseDataTable` لكل جدول يتجاوز 1000px، وتعميم `displayDensityProvider` على باقي الشاشات الـ 90 |

### قالب برومبت مسارات الموجة E (`E1`–`E4`)
```text
أنت منفذ المسار <E_ID> ضمن الموجة E. المهام: <T_LIST>.
القاعدة: main بعد دمج الموجة D (<WAVE_D_HEAD_SHA>).
worktree: F:\wt\<E_ID> ، الفرع: <BRANCH_NAME>
المجلدات المسموحة حصراً: <ALLOWED_DIRS>.

ممنوع لمسها: frontend/lib/core/localization/، frontend/lib/core/widgets/، frontend/lib/core/theme/app_theme.dart، أو مجلدات مسار E آخر.
تنبيه الترجمة: لا تعدّل ملفات arb أو app_localizations مباشرة؛ اجمع مفاتيح الترجمة العربية/الإنجليزية المطلوبة في جدول بقسم "طلبات المنسق" داخل تقريرك ليدمجها المنسق دفعة واحدة في B/E-L10N قبل الدمج.

الخطوات:
1. اقرأ مهارة ui-screen-standards و widget-unification وتقرير A7 (reports\A7.md).
2. اكتب widget test يفشل على مقاس 1366×768 (و 1024×600 للحد الأدنى) يثبت الـ Overflow أو غياب استجابة الكثافة الثلاثية أو وجود نص صريح، ثم أصلح المكونات ضمن مجلداتك المسموحة.
3. التزم بسقف الأسطر (< 400 سطر لكل ملف شاشة) وبالمكونات المركزية المعتمدة (VerticalStageScaffold / PageHeader / EnterpriseDataTable).
4. شغّل اختبارات الميزات التي عدلتها واختبار layout/overflow على مجلدك فقط.
5. اعمل commit نظيف، وادفع فرعك فقط، وافتح Draft PR.
6. اكتب تقريرك في F:\sorour_program\reports\<E_ID>.md.
```

> 🛑 **نقطة تفتيش المالك (Checkpoint بعد Wave E):** يتوقف العمل التنفيذي بعد دمج `E1..E4` وملف الترجمة الموحد. يقرر المالك إما **إطلاق الإصدار الوظيفي المستقر** فوراً (قفزاً للموجة G: `T70`–`T80`)، أو **الاستمرار في المرحلة 6 (v2 Overhaul)**.

---

## 10. الموجتان المستقبليتان F و G (تُفعّلان بعد نقطة التفتيش)

### الموجة F — واجهات v2 (المرحلة 6: `T60`–`T63`)
| الخطوة | المعرف | النطاق والمسؤول | شرط البدء |
| :---: | :--- | :--- | :--- |
| **1** | **F0-T60** | حسم المالك للقرارات المعلقة: `OD-01` (الخطوط)، `OD-02` (1631 إيموجي)، `OD-03` (1354 مصطلحاً إنجليزياً)، `OD-05` (وضع الشاشتين `>=1920px`) | قرار الاستمرار لـ v2 |
| **2** | **F1-T61** | **المنسق + منفذ ثيم واحد:** بناء الـ Design Tokens التكيفية في `core/theme/app_theme.dart` وتنظيف `core/widgets/` الـ 68 ملفاً (259 Hex + 663 `Colors.*`) — **متتابع قبل أي شاشة** | إغلاق `F0-T60` |
| **3** | **F2-T62** | **2–3 منفذين معزولين:** بناء الشاشات التجريبية الرائدة (الشحنات، الدوسيه، الاعتماد المالي) وعرضها على المالك للاعتماد | دمج `F1-T61` |
| **4** | **F3-T63** | **3–4 منفذين بالتوازي على دفعات الشاشات الـ 90:** كل منفذ يستلم مجموعة ميزات غير متقاطعة لاستبدال الألوان المباشرة (837 Hex + 4289 `Colors.*`) والإيموجي (1631)، مع المراجعة والمقارنة على `1366×768` و `1920×1080` في الوضعين الفاتح والداكن، مع تحقيق شروط قبول الدفعات أدناه | اعتماد المالك لـ `F2-T62` |

**شروط قبول دفعات الموجة F (`F1` / `F2` / `F3`):**
- يجب نجاح `flutter test test/rtl_directional_guard_test.dart` (من داخل `frontend/`) لكل دفعة قبل إعلانها "جاهزة"، وقبل قبول دمجها ضمن `MERGE-BATCH <N>` / `verify_all`.
- يُمنع استخدام واجهات الاتجاه الفيزيائي (`left` / `right` مثل `EdgeInsets.only(left:)`, `Alignment.centerLeft`, `TextAlign.left`, `Positioned(left:)`)؛ استبدلها بمقابلاتها الاتجاهية (`EdgeInsetsDirectional`, `AlignmentDirectional`, `TextAlign.start/end`, `PositionedDirectional`).
- عند إزالة استخدامات قديمة، يفشل الحارس حتى يُحدَّث خط الأساس `frontend/test/rtl_directional_baseline.json` بواسطة المنسق عبر `UPDATE_RTL_BASELINE=1 flutter test test/rtl_directional_guard_test.dart`؛ ويُمنع إضعاف الحارس أو تخطّيه.

### الموجة G — النسخة المرشحة والإطلاق (المرحلتان 7 و 8: `T70`–`T80`)
| الترتيب | المعرف | المهام | المسؤول | شرط الإطلاق |
| :---: | :--- | :--- | :--- | :--- |
| **1** | **G1-T70** | إعداد وتحصين `SECRET_KEY` الإنتاجي + إضافة `ProxyHeadersMiddleware` مشروطاً بـ `TRUSTED_PROXY_IPS` في `main.py` | المنسق / منفذ أمني واحد | تجاوز المرحلة 5 أو 6 |
| **2** | **G2-T71** | تجميد الـ commit، تحديث `version.json`، وتشغيل البوابتين الكاملتين بالتتابع (`7785+` Backend و `2814+` Flutter + `Gitleaks` + `pip-audit` + Bundle Guard) على نفس الـ commit | **المنسق وحده** (اختبار ثقيل واحد على الجهاز) | دمج `G1-T70` |
| **3** | **G3-T72** | اختبار تثبيت نظيف وترقية نسخة من القاعدة الحية (`31d07e809725` -> أحدث رأس Alembic) على بيئة معزولة + `check_schema_drift.py` | منفذ تحقق القاعدة (`F:\wt\G3`) | نجاح `G2-T71` |
| **4** | **G4-T73** | تنفيذ سيناريو تجربة المستخدم الشامل (`E2E Acceptance Workbook`) من فتح أمر الشراء حتى إغلاق الملف واسترداد التأمينات | المراجع / المالك + وكيل E2E | نجاح `G3-T72` |
| **5** | **G5-T80** | نسخة USB مشفرة مطابقة للهاش، تطبيق الترقية الحية، المراقبة، وأرشفة الفروع الـ 40 والـ 29 worktrees بأمر المالك المباشر | المالك + المنسق | موافقة المالك الصريحة للإطلاق |
