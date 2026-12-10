# قائمة مهام السرب ودليل المنسق (Swarm Task List) — ImportFlow ERP

**تاريخ التصميم:** 2026-12-06  
**المرجع:** [`docs/plans/parallel_sessions_execution_plan_2026_12_06.md`](parallel_sessions_execution_plan_2026_12_06.md)  
**الهدف:** تنفيذ المهام المتبقية عبر سرب من الوكلاء المتخصصين مع حصر دور المنسق في التوزيع، فرض الملكية والبوابات، استلام أحكام المراجع المستقل، وإصدار التقرير النهائي للمالك دون كتابة أي سطر كود.

---

## 1. ميثاق المنسق والوكلاء (Coordinator & Swarm Rules)

### أ. صلاحيات وممنوعات المنسق (Zero-Code Coordinator)
- **ممنوع على المنسق:** كتابة أو تعديل أي كود إنتاج أو اختبارات أو ملفات ترجمة أو هجرات، أو تشغيل بوابات أو أوامر git write بنفسه على الفروع التنفيذية.
- **مهام المنسق الحصرية:**
  1. قراءة `F:/sorour_program/COORD/{CHARTER.md,DECISIONS.md,LEDGER.md,CLAIMS/*,LOCKS/heavy.lock}` قبل أي موجة.
  2. عدم إطلاق أي مهمة أو موجة إلا بعد التحقق من وجود سطر `GO-*` المطابق في `DECISIONS.md` وتحقق اعتماديات السلف عبر `git merge-base --is-ancestor`.
  3. منع أي تداخل ملفات بين عمال السرب (مقارنة `CLAIMS` قبل التوزيع).
  4. تنظيم الطابور على `run_safe.ps1 -Heavy` (أمر ثقيل واحد فقط في اللحظة، وعدم كسر أي قفل قائم مثل قفل الجلسة B الجاري).
  5. إسناد كل فرع منتهٍ إلى **وكيل مراجع مستقل** (`reviewer`) لم يشارك في كتابته.
  6. تجميع المخرجات الخام وإصدار **التقرير النهائي الموحد** للمالك للمتابعة والمراجعة والدمج.

### ب. هيكل وكلاء السرب (Swarm Roles)
| اسم الدور | نوع مساحة العمل | الملكية والمسؤولية |
|---|---|---|
| **`coordinator`** (أنت) | قراءة وتنسيق فقط | توزيع المهام، التحقق من `GO-*` و`CLAIMS`، استلام المراجعات، إصدار التقرير النهائي |
| **`ops-release`** | `share` / `F:/wt/A-*` | فحوص ما بعد الدمج، `REGISTER.md`, `history/`, تجميد الإصدار `G2..G5` (لا كود ميزات) |
| **`be-core`** / **`be-lock`** / **`be-od-*`** | `share` / `F:/wt/C-*` | مهام الباك إند والهجرات (`C-2`, `C2-T31`, `C3-T32 BE`, `G1-T70`, `T41/T48/T47`) |
| **`fe-e4-1..5`** / **`fe-c3`** | `share` / `F:/wt/B-*` | مهام Flutter المعزولة الملفات (`E4-T1..T5`, `C3-T32 FE`) |
| **`reviewer`** (مستقل لكل فرع) | `inherit` (قراءة فقط) | تدقيق الكود والـ RED/GREEN وأوراكل `Decimal` وبنود الدستور 18 وR-06 وإصدار `PASS/FAIL` فقط |
| **`monitor`** (اختياري) | `inherit` (قراءة فقط) | متابعة تعثر العمال وحالة `heavy.lock` و`LEDGER.md` في الموجات الطويلة |

---

## 2. قائمة المهام الكاملة للسرب (Swarm Task Backlog)

> **قاعدة الانطلاق الفوري:** الموجة 1 تعمل فيها الآن جلسات خلفية (`B` في `B0/B1/B2`، و`A` في `A-3`، و`C` في `C-2`). لذلك تبدأ المرحلة 0 بالتحقق السلمي من انتهائها قبل فتح أي مهام جديدة على نفس الملفات.

### المرحلة 0 — جرد وإغلاق ذيل الموجة 1 (تُنفَّذ أولاً)
| المعرّف | المهمة | الوكيل | شرط البدء / القفل | مخرج القبول (Done) |
|---|---|---|---|---|
| **SW-00** | التحقق من إغلاق الجلسات الخلفية الجارية (`B0/B1/B2`, `A-3`, `C-2`) وخلو `heavy.lock` | `coordinator` + `ops-release` (قراءة) | فوراً دون لمس worktree جارٍ | تأكيد وجود `B0, B1, B2` و`fix/gate-respect-database-path-v1` و`G-F4 PUSHED` في `LEDGER.md` و`origin` |
| **SW-01** | استكمال/دفع `fix/gate-respect-database-path-v1` *(فقط إذا توقفت C قبل إتمامه)* | `be-core` | تحقق SW-00 + `GO-GATE` + خلو `heavy.lock` | `check_schema_drift.py` و`backend_checks.py` يحترمان `DATABASE_PATH` + اختبار وحدة + دفع الفرع + `reviewer: PASS` |
| **SW-02** | استكمال/دفع `fix/A-incoterm-insurance-v2` *(فقط إذا توقفت A قبل `G-F4 PUSHED`)* | `be-core` (أو `ops-release`) | `SW-01` + `GO-D4/D5/A-EXT` + خلو `heavy.lock` | `verify_incoterm_oracle` 30/30 + `pre_deploy_gate --target backend --strict` (10/10) + دفع + تسجيل `G-F4 PUSHED` |
| **SW-03** | استكمال دفع `B0`, `B1`, `B2` بالتسلسل *(فقط لأي فرع لم تكمله الجلسة B)* | `fe-e4-1` | توقف الجلسة B + خلو `heavy.lock` | دفع الفروع المتبقية + إخراج جدول الـ 88+ مفتاحاً لـ `B1` لمراجعة المالك |
| **SW-04** | مراجعة مستقلة لأي فرع تم إغلاقه في `SW-01..03` | `reviewer` | انتهاء الفرع المعني | تقرير `PASS/FAIL` بالبنود الـ 18 والـ SHA النهائي |

---

### المرحلة 1 — بوابة PR ودمج RC وفروع الموجة 1 في `main`
| المعرّف | المهمة | الوكيل | شرط البدء | مخرج القبول (Done) |
|---|---|---|---|---|
| **SW-10** | فتح Draft PR واحد من `integration/2026-12-05-rc` (مع فروع الموجة 1 المنجزة) إلى `main` + وسم `full-tests` مرة واحدة | `ops-release` | `SW-00..04` + ظهور `GO-PR` في `DECISIONS.md` | رابط PR + رصد نتيجة CI + تصنيف أي إخفاق (جديد/موجود على `main`) دون دمج |
| **SW-11** | نقطة قرار المالك: مراجعة جدول مفاتيح `B1` ونتائج `SW-10` والدمج اليدوي في `main` | **المالك** | انتهاء `SW-10` | دمج `main` وإضافة سطر `GO-RC-MERGED` في `DECISIONS.md` |

---

### المرحلة 2 — الموجة 2 (توازي مضبوط بعد `GO-RC-MERGED`)
> **توازي هذه الموجة:** `SW-20` (توثيق وتحقق فقط) + `SW-21..SW-25` (5 مسارات واجهة معزولة الملفات تُشغَّل على دفعتين بحد أقصى وكيلين/أو حسب سعة السرب دون تداخل) + `SW-26..SW-28` (باك إند وواجهة `C2-T31` بتتابع صارم).
> **انتبه للتقاطع:** `SW-22` (`E4-T2`) و`SW-28` (`C2-T31 PR-3`) كلاهما قد يلمس `currencies` و`logistics_invoices`؛ لذا تُنفَّذ `SW-28` بعد أو قبل `SW-22` بالتسلسل الصريح على نفس الملفات!

| المعرّف | المهمة | الفرع | الوكيل | شرط البدء | مخرج القبول (Done) |
|---|---|---|---|---|---|
| **SW-20** | التحقق بعد الدمج (`W2-A`): إثبات `is-ancestor`، إغلاق PRs المتجاوزة (`#16,#17,#19..#23`)، فحص رأس Alembic، إلحاق `history/`، تحديث `REGISTER.md` | — | `ops-release` | `GO-RC-MERGED` | تقرير تحقق المرحلة + إثبات السلف لكل فرع + تحديث `REGISTER.md` |
| **SW-21** | `E4-T1`: التجارة والجمارك الأساسية (`cargox`, `customs_clearance`, `customs_tariff`, `customs_clearance_quotations`, `customs_declaration_46`) | `feat/e4-t1-cargox-customs-v1` | `fe-e4-1` | `GO-RC-MERGED` + `GO-E4` | RED/GREEN على `1024×600` و`1366×768` + تفكيك 3 ملفات >400L + `flutter analyze` + `reviewer: PASS` + دفع |
| **SW-22** | `E4-T2`: الاستشارات والمالية (`customs_consultation`, `financial_approval`, `financial_settlement`, `currencies`, `trade_finance`) | `feat/e4-t2-finance-consultation-v1` | `fe-e4-2` | `GO-RC-MERGED` + `GO-E4` *(قبل SW-28)* | RED/GREEN + تفكيك 5 ملفات >400L + `flutter analyze` + `reviewer: PASS` + دفع |
| **SW-23** | `E4-T3`: مستندات الاستيراد (`import_documentation/**` — 29 جدولاً، 8 ملفات >400L) | `feat/e4-t3-import-docs-v1` | `fe-e4-3` | `GO-RC-MERGED` + `GO-E4` | RED/GREEN + تفكيك 8 ملفات >400L + `flutter analyze` + `reviewer: PASS` + دفع |
| **SW-24** | `E4-T4`: أوامر الشراء والشحن والتقارير (10 ميزات حسب `E4_PLAN.md`) | `feat/e4-t4-po-shipping-lifecycle-v1` | `fe-e4-4` | `GO-RC-MERGED` + `GO-E4` | RED/GREEN + `flutter analyze` + `reviewer: PASS` + دفع |
| **SW-25** | `E4-T5`: البيانات المرجعية والمخازن والواجهة الرئيسية (28 ميزة، ملفان >400L) | `feat/e4-t5-master-warehouse-core-v1` | `fe-e4-5` | `GO-RC-MERGED` + `GO-E4` | RED/GREEN + تفكيك ملفين >400L + `flutter analyze` + `reviewer: PASS` + دفع |
| **SW-26** | `C2-T31` الدفعة 1: البنية المشتركة (`begin_write_tx`, CAS, `SQLITE_BUSY->503`, عقد `CONCURRENCY_CONFLICT`) | `feat/c2-t31-write-tx-503-v1` *(أو التسمية المعتمدة مع المالك)* | `be-lock` | `GO-RC-MERGED` + `GO-C2` + `G-F4 PUSHED` | اختبارات `test_concurrency_helpers` + `pr-gate` + كتالوج الرسائل + `reviewer: PASS` + دفع |
| **SW-27** | `C2-T31` الدفعة 2: الجدولان التجريبيان (`currencies`, `logistics_service_invoices`) + هجرة `f9a1b2c3d4e5` + إبطال الكاش (`nafeza_client`, `CBE`) | `feat/c2-t31-pilot-tables-v1` | `be-lock` | رأس `SW-26` المدفوع | round-trip هجرة + `check_schema_drift --strict` + اختبار 10 خيوط (`1` `200`, `9` `409`, `0` `500`) + `pre_deploy_gate` 10/10 + `reviewer: PASS` + دفع |
| **SW-28** | `C2-T31` الدفعة 3: إرسال `version` في واجهة `currencies` و`logistics_invoices` ومعالجة `409` | `feat/c2-t31-remaining-v1` | `fe-c3` (أو `be-lock` على Flutter) | رأس `SW-27` + انتهاء `SW-22` (لمنع تداخل `currencies`) | `currencies_concurrency_test` + `logistics_invoices_concurrency_test` + `flutter analyze` + `reviewer: PASS` + دفع + تسجيل `C2 PUSHED` |
| **SW-29** | مراجعة مستقلة جماعية لكل فرع من فروع الموجة 2 | — | `reviewer` | عند جاهزية كل فرع | تقارير `PASS/FAIL` مكتملة قبل دمج المالك للموجة 2 |

---

### المرحلة 3 — الموجة 3 (تنتظر دمج `C2` في `main` + `GO-C3`)
| المعرّف | المهمة | الفرع | الوكيل | شرط البدء | مخرج القبول (Done) |
|---|---|---|---|---|---|
| **SW-30** | `C3-T32` باك إند: نقل نظيف لـ `modules/stage_evidence/**` من `1844cfb4` + هجرة جديدة فريدة (غير `c9d0e1f2a3b4`) + `seed_rbac` + رسائل + كتابة `F:/sorour_program/reports/C3_API_CONTRACT.md` | `feat/c3-t32-stage-evidence-be-v1` | `be-core` | إثبات `is-ancestor` لفروع C2 في `origin/main` + `GO-C3` | RED/GREEN + round-trip + `check_schema_drift --strict` + `pre_deploy_gate` 10/10 + `reviewer: PASS` + دفع + تسجيل `C3-BE PUSHED` |
| **SW-31** | `C3-T32` واجهة: بناء `frontend/lib/features/stage_evidence/**` وربطه في `customs_clearance_screen.dart` وفق `C3_API_CONTRACT.md` حرفياً | `feat/c3-t32-stage-evidence-fe-v1` | `fe-c3` | `GO-C3` + `C3-BE PUSHED` + دمج `C3-BE` في `origin/main` | `flutter analyze` + اختبارات الميزة + سلسلة الربط الحي + `flutter test` الكامل + `reviewer: PASS` + دفع + `C3-FE PUSHED` |
| **SW-32** | `G1-T70`: إضافة `ProxyHeadersMiddleware` مشروطاً بـ `TRUSTED_PROXY_IPS` والتحقق الإنتاجي من `SECRET_KEY` دون كسر وضع التطوير | `feat/g1-t70-proxy-headers-v1` | `be-core` | دمج `C3-BE` في `origin/main` + `GO-G1` | اختبارات `X-Forwarded-For` موثوق/غير موثوق + `SECRET_KEY` مفقود + `pre_deploy_gate` 10/10 + `reviewer: PASS` + دفع |

---

### المرحلة 4 — الموجة 4 (قرارات المالك `GO-OD` — بالتوازي بين موديولات منفصلة)
| المعرّف | المهمة | الفرع | الوكيل | شرط البدء | مخرج القبول (Done) |
|---|---|---|---|---|---|
| **SW-40** | `T41 (OD-06)`: أعمدة قرار 43 والقائمة البيضاء في تصدير `import_companies`, `customs_tariff`, `goeic`, `certifications` باحترام `lang` | `feat/d5-t41-export-decree43-v1` | `be-od-1` | `GO-OD` متضمناً نص `OD-06` حرفياً | RED/GREEN + 1-hop + حارس المسميات + `reviewer: PASS` |
| **SW-41** | `T48 (OD-07)`: سياسة تصفير `imp.dossier_exported_at` في `file_closure_reopen_service.py` | `feat/d5-t48-reopen-reset-dossier-v1` | `be-od-2` | `GO-OD` متضمناً نص `OD-07` حرفياً | RED/GREEN + 1-hop + حارس المسميات + `reviewer: PASS` |
| **SW-42** | `T47 (OD-T47)`: نقل `nafeza_scheduler.py` من `9fbe8d1c` بعزل المحاكاة `T25` (أو تسجيل الإسقاط في `LEDGER.md`) | `feat/d3-t47-nafeza-scheduler-v1` | `be-od-1` (بعد `SW-40`) | `GO-OD` متضمناً `OD-T47: تنفيذ\|إسقاط` | RED/GREEN + `T25` isolation + `reviewer: PASS` |
| **SW-43** | بوابة backend مجمَّعة للفروع المعتمدة في worktree مؤقت + دفع الفروع | — | `ops-release` (أو `be-od-1`) | انتهاء `SW-40..42` | `pre_deploy_gate --target backend --strict` (10/10) مرة واحدة + دفع الفروع |

---

### المرحلة 5 — الموجة 5 (التجميد): التجميد، الاختبارات الشاملة، والتحضير للإطلاق (تُغلَق كل الجلسات الأخرى)
| المعرّف | المهمة | الفرع | الوكيل | شرط البدء | مخرج القبول (Done) |
|---|---|---|---|---|---|
| **SW-50** | `G2-T71` تجميد الإصدار: تحديث `version.json` بالرقم المحدد + تشغيل `backend_checks` (10/10) + `client` (`flutter build windows`, Inno Setup, portable, rollback) + `flutter test` + تصنيف الـ 95 skipped + `gitleaks v8.18.4` + `pip-audit` + Bundle Guard على الـ SHA نفسه | `release/v<VERSION>-freeze` | `ops-release` | دمج كل الموجات + توقف عمال B/C في `LEDGER.md` + `GO-G2: VERSION=<رقم>` | جدول `PASS/FAIL` خام لكل بند بدون `WARN/SKIP` + موافقة `reviewer: PASS` |
| **SW-51** | `G3-T72` بروفة الترقية: تثبيت نظيف + ترقية نسخة جديدة من القاعدة الحية + `check_schema_drift --strict` (في فرع تحضير يحذف `missing_table:refresh_tokens`) + round-trip + إقلاع + مقارنة البيانات و`settlement.deemed_insurance_pct` | `release/v<VERSION>-freeze` + فرع حذف السطر | `ops-release` | انتهاء `SW-50` | تقرير مقارنة الجداول والصفوف و`system_parameters` خاماً |
| **SW-52** | `G4-T73` السيناريو الشامل: البحث عن `E2E Acceptance Workbook` في `docs/plans` و`F:/sorour_program`؛ وإن وُجد تنفيذه بـ API على قاعدة مؤقتة من PO لإغلاق الملف | — | `ops-release` | انتهاء `SW-51` | نتيجة كل خطوة `PASS/FAIL` خاماً (أو التوقف بـ `"يحتاج قرار المالك"` إن لم يوجد) |
| **SW-53** | `G5-T80` تحضير Runbook الإطلاق الحي: أوامر جاهزة للنسخ الاحتياطي، USB + SHA256، تطبيق الترقية الحية، دمج حذف سطر `refresh_tokens`، ضبط `deemed_insurance_pct`، المراقبة، وأرشفة الفروع (دون تنفيذ) | — | `ops-release` | انتهاء `SW-52` | وثيقة Runbook جاهزة للمالك + تحديث `REGISTER.md` و`history/` |
| **SW-54** | **التقرير النهائي للمنسق** | — | **`coordinator`** (أنت) | انتهاء كل الموجات و`reviewer: PASS` | التقرير النهائي الموحد للمالك للمتابعة والمراجعة |

---

## 3. هيكل التقرير النهائي للمنسق (Final Coordinator Report)

لا يصدر المنسق حكماً بانتهاء أي مرحلة أو مهمة إلا بهذه البنية الموثقة بالمخرجات الخام:
1. **ملخص تنفيذي وحالة الموجات (SW-00 إلى SW-54):** `PASS` / `FAIL` / `محجوب بقرار المالك` (بلا `WARN` أو `SKIP`).
2. **جدول الأفرع والـ SHAs:** `(المهمة | الفرع | SHA الأساس | SHA الرأس | حالة الدفع | حالة الدمج في main | حكم المراجع المستقل)`.
3. **نتائج البوابات والأدلة الخام:**
   - الباك إند (`pre_deploy_gate --target backend --strict` 10/10، `check_schema_drift.py --strict`، أوراكل `Decimal` المستقل).
   - الواجهة (`flutter analyze --fatal-infos --fatal-warnings`، `flutter test`، اختبارات `1024×600` و`1366×768`، وحد الـ 400 سطر).
   - الأمان والبناء (`gitleaks v8.18.4`، `pip-audit`، `pre_deploy_gate --target client`، Bundle Guard).
4. **المراجعات والتنبيهات المتروكة للمالك:**
   - جدول مفاتيح `B1` (88+ مفتاحاً) للمراجعة اللغوية.
   - تنبيه عقود `DAP/DPU/DDP` غير المحسومة جمركياً.
   - تحذير المراقبة فقط في `C2-T31` للجداول المؤجلة خارج الجدولين التجريبيين.
5. **أوامر `GO-*` والقرارات المطلوبة من المالك + Runbook الإطلاق الحي (`G5-T80`).**

---

مؤجل لإصدار لاحق: موجة F (ثيم v2) بقرار المالك بتاريخ 2026-12-07
