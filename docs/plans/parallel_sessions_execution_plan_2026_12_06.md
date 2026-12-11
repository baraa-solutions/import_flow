# خطة التشغيل المتوازي للإصدار (نسخة 2) — Sorour Logistics (ImportFlow ERP)

**تاريخ التوثيق:** 2026-12-06  
**المسار:** `docs/plans/parallel_sessions_execution_plan_2026_12_06.md`  
**المرجع التنسيقي:** `F:/sorour_program/COORD/` (`CHARTER.md`, `DECISIONS.md`, `LEDGER.md`, `CLAIMS/`, `LOCKS/`)  
**المرجع السابق:** [`docs/plans/integrated_release_plan_2026_11_30.md`](integrated_release_plan_2026_11_30.md) و[`docs/plans/parallel_execution_protocol.md`](parallel_execution_protocol.md)

---

## 1. آلية العمل العامة

1. كل جلسة تبدأ ببرومت قائم بذاته دون حاجة لإضافات، والاستثناء الوحيد هو سطور الموافقة (`GO-...`) التي يضيفها المالك في `F:/sorour_program/COORD/DECISIONS.md`.
2. الدستور لا يُلصق في كل جلسة؛ **الجلسة 0** تكتبه مرة واحدة في `F:/sorour_program/COORD/CHARTER.md`، وكل جلسة تقرؤه من هناك وتؤكد قراءته وبنوده الثمانية عشر.
3. تُشغَّل **الجلسة 0** مرة واحدة.
4. تُشغَّل **W1-A** و**W1-B** و**W1-C** معاً في ثلاث جلسات منفصلة بالتوازي.
5. كل موجة لاحقة لا تبدأ قبل أن يكتب المالك سطر الموافقة الخاص بها في `DECISIONS.md`.
6. إن توقفت جلسة (بسبب الحصة أو خطأ)، يُستخدم **برومت الاستئناف** بالاعتماد على آخر مذكرة تسليم في `LEDGER.md`.

---

## 2. الجلسة 0 — التهيئة (`SESSION-0`)

- **النطاق:** تهيئة مجلد التنسيق `F:/sorour_program/COORD/` للجلسات المتوازية (بلا كود ولا فروع ولا اختبارات ولا لمس لأي ملف داخل المستودع).
- **البنية المطلوبة:** `CHARTER.md`، `DECISIONS.md`، `LEDGER.md`، `CLAIMS/` (فارغ)، `LOCKS/` (فارغ)، `run_safe.ps1`، `ledger.ps1`.
- **`ledger.ps1`:** يأخذ `-Session` و`-Event` ويلحق سطراً بصيغة `"<UTC ISO> | <Session> | <Event>"` في `LEDGER.md` (إلحاق فقط مع قفل لحظة الكتابة).
- **`run_safe.ps1`:** الاستخدام: `run_safe.ps1 -Session <A|B|C> [-Heavy] -- <الأمر وأعلامه>`:
  - يضبط `DATABASE_PATH` إلى `%TEMP%\sorour_<Session>\work.db` (ينشئ المجلد) ويطبع قيمته قبل التنفيذ.
  - يرفض التشغيل (`exit 1`) إذا حُلّ المسار إلى `sorour_logistics.db` الحية أو إلى أي `.db` / `.sqlite` داخل `F:/Sorour_Logistics/` أو أي worktree تحت `F:/wt/`.
  - مع `-Heavy`: ينشئ `LOCKS/heavy.lock` ذرياً (`CreateNew`) ويكتب الجلسة والأمر والوقت؛ ينتظر ويعيد المحاولة كل 5 دقائق إن كان موجوداً؛ وإن مرّ على القفل أكثر من 3 ساعات يخرج بـ `exit 2` ("قفل قديم يحتاج المالك"). يحذف القفل في `finally` ويسجل بدء الأمر ونهايته وكود خروجه في `LEDGER.md`.
  - يمرّر كود خروج الأمر الأصلي.
- **الاختبارات المطلوبة في الجلسة 0:** (أ) طباعة `DATABASE_PATH`، (ب) رفض المسار الحي، (ج) اختبار قفل `-Heavy` بين A وB، (د) اختبار `ledger.ps1`، ثم تسجيل `"SESSION-0 DONE"`.

---

## 3. دستور الجلسات المتوازية (نسخة 2 — 18 بنداً)

يسري على كل جلسة (`A`, `B`, `C`) وعلى كل وكيل فرعي فيها، وتُقاس به مطابقة بداية كل جلسة ومهمة:

- **بداية كل جلسة وكل موجة:**
  - (أ) قراءة `CHARTER.md` كاملاً ثم `DECISIONS.md` و`CLAIMS/` و`LEDGER.md`.
  - (ب) قراءة `.agents/rules/core-engineering-rules.md` (`R-01..R-06`) و`rules.md` و`task-kickoff/SKILL.md` و`UI_SCREEN_STANDARDS.md` من نسخة الأساس.
  - (ج) كتابة `"أقرّ بقراءة الدستور"` مع قائمة أرقام بنوده الثمانية عشر وكلمة واحدة لكل بند.
  - (د) تسجيل حدث البدء في `LEDGER.md` عبر `ledger.ps1`.
  - (هـ) كتابة أنماط الملكية في `CLAIMS/<جلستك>.txt` بعد فحص عدم التداخل مع بقية `CLAIMS/`.
- **بداية كل مهمة:** إصدار `IMPORTFLOW TASK KICKOFF REPORT` (Step 1..3 من `task-kickoff`) والالتزام بشروط الإيقاف الفوري.
- **أولاً — السلامة (1–5):**
  1. حظر القاعدة الحية `sorour_logistics.db` (و`wal`/`shm`)؛ كل أمر يمر عبر `run_safe.ps1`؛ الفحص الساكن لأي بوابة قبل تشغيلها للتأكد من احترام `DATABASE_PATH`.
  2. عدم لمس الملفات المحمية (`.agents/rules/`، `.env`، `*.db`، `*.sqlite`، `version.json`) إلا بسطر `GO` صريح.
  3. العمل في worktree جديد `F:/wt/<جلسة>-<مهمة>` وفرع جديد `<type>/<task-name>`؛ منع حذف أي worktree أو فرع أو لمس `F:\wt\c2-t31-optlock` المتسخ.
  4. أساس الفروع: `origin/main` الحالي بعد `git fetch --prune` (إلا الاستثناء المنصوص في `DECISIONS.md`)؛ منع تعديل أي فرع مدفوع سابقاً أو `integration/2026-12-05-rc`.
  5. منع فتح PR أو الدمج أو تعديل الملصقات أو تشغيل workflow إلا الجلسة A وبسطر `GO` مقابل؛ منع `force-push`.
- **ثانياً — التنسيق (6–10):**
  6. الملكية داخل `CLAIMS/<جلستك>.txt` فقط؛ أي ملف مشترك يتوقف ويُسجَّل `"طلب تعديل مشترك: ملف | سطر | النص | السبب"` في `LEDGER.md`.
  7. التشغيل الثقيل (`pre_deploy_gate`، `pytest` الكامل، `flutter test` الكامل، `flutter build`، `git push`) عبر `run_safe.ps1 -Heavy` مرة واحدة على الرأس النهائي.
  8. التاريخ: منع لمس `history/` و`REGISTER.md` وملفات الخطة من غير الجلسة A؛ تُسجَّل المداخل في `LEDGER.md` وتلحقها A في `history/YYYY-MM-DD.md`.
  9. الحد الأقصى: وكيلان فرعيان متزامنان لكل جلسة.
  10. نقاط التوقف ومذكرات التسليم في `LEDGER.md` عند التوقف أو الغموض (`"يحتاج قرار المالك"`).
- **ثالثاً — الجودة (11–18):**
  11. حارس المسميات 8/8؛ لا إسناد لوكلاء الذكاء الاصطناعي في commits؛ لا أرقام مواد قانونية في الكود أو الرسائل.
  12. كل ادعاء نجاح بمخرج خام (`PASS` أو `FAIL` فقط؛ لا `WARN` ولا `SKIP` ولا `N/A`)؛ لا اجتياز بوابة إلا بـ 10 بنود `pre_deploy_gate --strict` لكل target.
  13. RED خام ثم GREEN، اختبارات المستوى الواحد (1-hop)، مراجع مستقل جديد بـ `PASS/FAIL`، وأوراكل `Decimal` مستقل بلا استيراد من `modules/` للكود المالي.
  14. الباك إند: `Decimal` + `ROUND_HALF_UP`، الأسعار والنسب من `system_parameters`، نقص السعر أو HS Code = `422`، المجهول يبقى مجهولاً.
  15. Flutter (للكود الجديد/المعدّل): لا حسابات مالية في Flutter؛ `package:frontend/core/widgets/widgets.dart`؛ حظر `ElevatedButton`/`TextButton`/`DropdownButtonFormField`/`showDatePicker`/`Clipboard.setData`/التنزيل الصامت/`Colors.*`/`Color(0x...)`؛ `SelectionArea`؛ `AppConfirmDialog`؛ `AppLoadingState`/`AppEmptyState`/`AppErrorState`؛ `EdgeInsetsDirectional`/`AlignmentDirectional`؛ `context.l10n` بلغة خالصة؛ `displayDensityProvider` + `clampFontSize` (أدنى 11px)؛ `1366×768` وأدنى عرض `1024`؛ أي ملف Dart ≤ 400 سطر؛ لا ديالوج بارتفاع ثابت؛ `ref.invalidate(...)` بعد التعديل؛ تسجيل المخالفات القديمة دون إصلاحها (مؤجلة لموجة F).
  16. استعادة `frontend/windows/flutter/generated_plugin_registrant.*` و`generated_plugins.cmake` بعد `flutter pub get` قبل أي commit.
  17. هجرات Alembic: رأس واحد خطي، معرّف فريد غير موجود بأي فرع، و`downgrade` عاكس مع اختبار round-trip.
  18. التقرير النهائي بالعربية متضمناً المخرجات الخام، SHA الأساس والرأس، حكم المراجع المستقل، غير المنفذ، وما يلزم قرار المالك.

---

## 4. قرارات المالك المرجعية (`DECISIONS.md` الأولية)

- **D1:** العقود الشاملة للتأمين في سعر الفاتورة = `CIF` و`CIP` فقط؛ `DAP`/`DPU`/`DDP` تبقى على سلوكها الحالي مع تنبيه في التقارير بأن حكمها الجمركي غير محسوم.
- **D2:** تطبيع الرموز في مصدر واحد: `EXFACTORY→EXW`، `C&F→CFR`، `DAT→DPU`، دون إعادة تسمية أي رمز مخزَّن ودون رموز جديدة.
- **D3:** وثيقة تأمين صادرة على عقد `CIF`/`CIP`: تُستبعد من الوعاء الجمركي وتبقى في تكلفة الوصول.
- **D4:** رأس `landed-cost` يتبع منطق محرك الجمارك عند نولون `MISSING`.
- **D5:** `set_uninsured` على `CIF`/`CIP` يصفّر المبلغ الحكمي بلا رمز خطأ جديد، ومواءمة افتراضي `0.005` في `ImportFile` إن لم تلزم هجرة (وإلا يُذكر ولا يُنفَّذ).
- **CONF-04:** `other_logistics_costs` خارج CIF؛ التأمين الحكمي = `(FOB + الشحن) × النسبة` من `system_parameters` (الافتراضي 1% والصفر مسموح)، وإن وُجدت وثيقة فعلية صادرة يُعتمد قسطها (إلا حسب D3).
- شحن صفر صريح مع وثيقة شحن (أو عقد يشمل الشحن) = شحن صفر بلا شحن حكمي؛ وغياب أي وثيقة شحن على عقد يتحمل المستورد نولونه يبقى على الشحن الحكمي.
- **موجة F (إعادة التصميم v2 وتنظيف الألوان القديمة):** مؤجلة لإصدار لاحق بقرار المالك بتاريخ `2026-12-07` (خارج هذا الإصدار وممنوع لمسها في الموجات 1–5).
- لا PR ولا دمج ولا تعديل ملصقات ولا workflow إلا بسطر `GO`.
- لا تغيير في الملفات المحمية إلا بسطر `GO` صريح (وتعديل R-01 سقف TTL = 5400 ضمن PR #18 يوافق عليه المالك عند الدمج).
- **استثناء الأساس:** فروع الموجة 1 لـ B وC مبنية فوق `integration/2026-12-05-rc` (`50e82a23f3c47d5a1457cab3465745697bf26a29`).
- **قاعدة Flutter:** لا حسابات مالية محلية في Flutter؛ تُزال المعاينة اللحظية المحلية وتعرض الواجهة ما يرجعه الباك إند فقط.
- **تصريح الموجة 1:** الجلسة A تعدّل مصادر الجمارك والتأمين وفق D1..D5، والجلسة C تضيف `INSURANCE_FIXED_AMOUNTS_CURRENCY` إلى `DEFAULT_PARAMETERS`.

---

## 5. خريطة الموجات والمهام المخططة

### الموجة 1 (ثلاث جلسات متوازية)
| الجلسة | المهام المخططة | النطاق / الفروع المستهدفة |
|---|---|---|
| **W1-A** | فحوص ساكنة (أ–ج)، `G-DB`، `G-REQ`، `G-UPG`، `G-F4` (`fix/incoterm-insurance-v1` من `50e82a23`)، واختيارياً PR وCI عند ظهور `GO-PR` | `incoterm_freight_rules.py`, `tariff_calculation_service.py`, `landed_cost_simulation_service.py`, `cargo_insurance/**`, اختبارات CIF/التأمين |
| **W1-B** | `B0` (`fix/cif-frontend-no-local-calc-v1`)، `B1` (`feat/shared-s2-l10n-e1-e2-v1`: 88+ مفتاحاً)، `B2` (`feat/shared-s3-core-dialogs-v1`: `system_settings_dialog` و`universal_entity_extractor_dialog`)، `B3` (تحضير `E4_PLAN.md`) | `frontend/**` |
| **W1-C** | `C1` (`feat/shared-s1-currency-param-v1`: مفتاح `INSURANCE_FIXED_AMOUNTS_CURRENCY`)، `C2-PREP` (مذكرة `F:/sorour_program/reports/C2_PREP.md`) | `modules/common/system_parameters.py`, `modules/system_parameters/**`, `tests/unit/test_system_parameters*.py` |

### الموجة 2 (بعد دمج RC في `main` و`GO-RC-MERGED`)
| الجلسة | الشرط | المهام |
|---|---|---|
| **W2-A** | `GO-RC-MERGED` | إثبات `is-ancestor` لـ RC وفروع الموجة 1، إغلاق PRs المتجاوزة (`#16, #17, #19, #20, #21, #22, #23`)، فحص رأس Alembic واحد و`git status`، إلحاق `history/YYYY-MM-DD.md`، تحديث `REGISTER.md`، تقرير تحقق المرحلة |
| **W2-B** | `GO-RC-MERGED` + `GO-E4` + انتهاء B3 | تنفيذ `E4_PLAN.md` (T52 الجداول العريضة + T53 الكثافة) في مسارات متوازية منفصلة الملفات (`feat/e4-<name>-v1`)، وكيلان بحد أقصى |
| **W2-C** | `GO-RC-MERGED` + `GO-C2: v4-مع-تعديلات` + `G-F4 PUSHED` في `LEDGER.md` | تنفيذ `C2-T31` (جدولان تجريبيان: `currencies`, `logistics_service_invoices`، هجرة `f9a1b2c3d4e5`، `begin_write_tx`، تحويل `SQLITE_BUSY` إلى `503`، توحيد `409 ConcurrencyConflictException`، إزالة `REQUIRE_RECORD_VERSION`) عبر 3 فروع متتابعة، ثم `C2 PUSHED <sha>` |

### الموجة 3 (بعد دمج C2 في `main` و`GO-C3`)
| الجلسة | الشرط | المهام |
|---|---|---|
| **W3-C (A)** | `GO-C3` + إثبات دمج فروع C2 الثلاثة | `C3-T32` باك إند (`feat/c3-t32-stage-evidence-be-v1`): نقل نظيف لـ `stage_evidence` من `1844cfb4` بهجرة جديدة فريدة (غير `c9d0e1f2a3b4`) + كتابة `C3_API_CONTRACT.md` + `C3-BE PUSHED <sha>` |
| **W3-B** | `GO-C3` + `C3-BE PUSHED` + دمج `C3-BE` في `main` | `C3-T32` واجهة (`feat/c3-t32-stage-evidence-fe-v1`) وفق `C3_API_CONTRACT.md`، ثم `C3-FE PUSHED <sha>` |
| **W3-C (B)** | دمج `C3-BE` + `GO-G1` | `G1-T70` (`feat/g1-t70-proxy-headers-v1`): `ProxyHeadersMiddleware` مشروطاً بـ `TRUSTED_PROXY_IPS` والتحقق الإنتاجي من `SECRET_KEY` |

### الموجة 4 (قرارات المالك `GO-OD`)
| الجلسة | الشرط | المهام |
|---|---|---|
| **W4-C** | `GO-OD` بنصوص صريحة لكل بند | `T41` (`OD-06` -> `feat/d5-t41-export-decree43-v1`)، `T48` (`OD-07` -> `feat/d5-t48-reopen-reset-dossier-v1`)، `T47` (`OD-T47: تنفيذ|إسقاط` -> `feat/d3-t47-nafeza-scheduler-v1`) |

### الموجة 5 (التجميد والإطلاق — الجلسة A منفردة)
| الجلسة | الشرط | المهام |
|---|---|---|
| **W5-A** | دمج كل الموجات + `GO-G2: VERSION=<رقم>` + توقف B وC في `LEDGER.md` | `G2-T71` (`release/v<VERSION>-freeze`، تحديث `version.json`، البوابات الكاملة backend/client، `gitleaks`، `pip-audit`، Bundle Guard من commit واحد)، `G3-T72` (بروفة التثبيت والترقية وحذف `missing_table:refresh_tokens` في فرع تحضير)، `G4-T73` (`E2E Acceptance Workbook` إن وُجد)، `G5-T80` (كتابة runbook الإطلاق الحي وأرشفة الفروع بدون تنفيذ على القاعدة الحية) |

### جدول سطور الموافقة (`GO-*`)
| التوقيت | الأمر في PowerShell |
|---|---|
| حل الفوترة وطلب PR وCI على RC | `Add-Content F:\sorour_program\COORD\DECISIONS.md "GO-PR: $(Get-Date -Format s)"` |
| بعد دمج RC في `main` | `Add-Content F:\sorour_program\COORD\DECISIONS.md "GO-RC-MERGED: $(Get-Date -Format s)"` |
| تنفيذ E4 | `Add-Content F:\sorour_program\COORD\DECISIONS.md "GO-E4: $(Get-Date -Format s)"` |
| تنفيذ C2 | `Add-Content F:\sorour_program\COORD\DECISIONS.md "GO-C2: v4-مع-تعديلات $(Get-Date -Format s)"` |
| تنفيذ C3 (بعد دمج C2) | `Add-Content F:\sorour_program\COORD\DECISIONS.md "GO-C3: $(Get-Date -Format s)"` |
| تنفيذ G1 (بعد دمج C3-BE) | `Add-Content F:\sorour_program\COORD\DECISIONS.md "GO-G1: $(Get-Date -Format s)"` |
| قرارات T41 وT48 وT47 | `Add-Content F:\sorour_program\COORD\DECISIONS.md "GO-OD: OD-06: <النص> \| OD-07: <النص> \| OD-T47: <تنفيذ أو إسقاط>"` |
| التجميد والإطلاق | `Add-Content F:\sorour_program\COORD\DECISIONS.md "GO-G2: VERSION=<الرقم>"` |

---

## 6. جرد الحالة الفعلية المرصودة (حتى 2026-12-06 20:53+02:00)

> تم استخلاص هذه الحالة من فحص `F:/sorour_program/COORD/{LEDGER.md,DECISIONS.md,CLAIMS/*,LOCKS/heavy.lock}` و`F:/sorour_program/{reports,db}/` وحالة الفروع والـ worktrees و`git ls-remote origin`.

### أ. المهام المنتهية بالكامل
1. **`SESSION-0`:** منتهية بالكامل (`2026-12-06T13:41:15Z | SESSION-0 | SESSION-0 DONE`).
2. **`W1-C / C1` (`feat/shared-s1-currency-param-v1`):** منتهية ومدفوعة إلى `origin` عند `109a32e71e63b70d7dcebeb882d6f0e19ff53a0a` (مبنية على `50e82a23`)؛ اجتازت RED/GREEN و`guardrails pr-gate` (1744/1744) و`pre_push` (2493/2493) ومزامنة الإقلاع على قاعدة مؤقتة ومراجعة المراجع المستقل.
3. **`W1-C / C2-PREP`:** منتهية بتسليم التقرير التحليلي [`F:/sorour_program/reports/C2_PREP.md`](file:///F:/sorour_program/reports/C2_PREP.md).
4. **`W1-B / B3` (تحضير E4):** منتهية بتسليم خطة المسارات الخمسة المتوازية في [`F:/sorour_program/reports/E4_PLAN.md`](file:///F:/sorour_program/reports/E4_PLAN.md).
5. **`W1-A` (الفحوص الساكنة و`G-DB` و`G-UPG`):** أُنشئت لقطات النسخ الجنائي (`live_after_open_20261206_*`) ومجلدات بروفة الترقية (`g_upg_rehearsal_A_20261206_*`)، وسجّلت الجلسة A حدث `SESSION A COMPLETE` في `LEDGER.md` (`17:37:12Z`) قبل توقف البوابة والدفع، ثم سُلِّمت نتائج `TASK A-2` التدقيقية. *(ملاحظة: نتائج فحص `G-REQ` التفصيلية لم تُحفظ كملف تقرير مستقل في `F:/sorour_program/reports/` عند هذا الجرد).*
6. **`TASK A-2` (مهمة تدقيق مضافة):** انتهت بمقارنة `fix/incoterm-insurance-v1@16b532ff` مع `fix/A-incoterm-insurance-v1@10ff0dc3`؛ وبناءً عليها أصدر المالك في `DECISIONS.md` سطور `GO-D4`, `GO-D5-LITERAL`, `GO-A-EXT`, و`SUPERSEDED`.

### برومت استئناف أي جلسة توقفت
```text
أنت الجلسة <A|B|C>. اقرأ F:/sorour_program/COORD/CHARTER.md كاملاً ثم DECISIONS.md وCLAIMS/ وLEDGER.md، وطبّق بداية كل جلسة، واكتب "أقرّ بقراءة الدستور" مع بنوده الثمانية عشر. ثم ابحث في LEDGER عن آخر "مذكرة تسليم" لجلستك وتابع منها حرفياً: تحقق أن الـ worktree والفرع وSHA المكتوبة ما زالت كما هي (git status وgit log)، وأعد قراءة ملكيتك في CLAIMS، وأكمل الخطوة التالية المذكورة فقط. أي فرق بين المذكرة والواقع: اكتب "يحتاج قرار المالك" وتوقف. لا تعد تنفيذ ما اكتمل.
```

### ب. المهام المنجزة محلياً أو قيد التنفيذ (لم تصل بعد لمرحلة الدفع/الانتهاء الكامل)
1. **`W1-B / B0` (`fix/cif-frontend-no-local-calc-v1` في `F:/wt/B-B0`):** الكود ملتزم محلياً (`61b5e79c` → `ea2a47ff`)، وتعمل عليه الآن مهمة `heavy_test_and_push.ps1` (PID `23960` حائز `LOCKS/heavy.lock` منذ `18:50:46Z`). لم يظهر على `origin` بعد.
2. **`W1-B / B1` (`feat/shared-s2-l10n-e1-e2-v1` في `F:/wt/B-B1`):** الكود ملتزم محلياً (`c3f57f03` → `a995a3f7`)، ينتظر دوره في `heavy.lock` للدفع وتسليم جدول المفاتيح للمالك.
3. **`W1-B / B2` (`feat/shared-s3-core-dialogs-v1` في `F:/wt/B-B2`):** الكود ملتزم محلياً (`f1544e28`)، ينتظر دوره في `heavy.lock` للدفع.
4. **`W1-A / G-F4` (جولة 1 `fix/A-incoterm-insurance-v1@10ff0dc3` ← جولة 2 `TASK A-3` على `fix/A-incoterm-insurance-v2` في `F:/wt/A-incoterm-v2`):**
   - توقفت جولة 1 قبل البوابة والدفع بسبب تجاهل `scripts/check_schema_drift.py` لمتغير `DATABASE_PATH` ووجود ملفات خارج `CLAIMS/A.txt`.
   - بعد صدور `GO-D4` و`GO-D5-LITERAL` و`GO-A-EXT`، فتحت A فرع `fix/A-incoterm-insurance-v2`؛ حالياً توجد 5 ملفات اختبار معدَّلة غير ملتزمة، ولم يُدفع الفرع ولم يُسجَّل `"G-F4 PUSHED"` في `LEDGER.md`.
5. **`TASK C-2` (`fix/gate-respect-database-path-v1` في `F:/wt/C-gate-db-path` بناءً على `GO-GATE`):**
   - أضاف المالك `GO-GATE` في `DECISIONS.md` لإصلاح احترام `DATABASE_PATH` في `scripts/check_schema_drift.py` و`scripts/ci/gate_checks/backend_checks.py`.
   - الفحص القرائي لـ `utils/db_safety.py` أُنجز، والعمل على `F:/wt/C-gate-db-path` لا يزال جارياً / غير مدفوع.
6. **`W1-A` خامساً (PR وCI على RC):** لم يبدأ؛ ينتظر إنهاء `G-F4` و`GO-GATE` وإضافة `GO-PR` في `DECISIONS.md`.

### ج. خطة المهام المتبقية (بالتسلسل والاعتماديات)

1. **استكمال وإغلاق الموجة 1 (الآن):**
   - إنهاء ودفع `TASK C-2` (`fix/gate-respect-database-path-v1`) حتى يحترم فحص الـ drift والبوابة متغير `DATABASE_PATH`.
   - إتمام ودفع `TASK B0/B1/B2` في الجلسة B بالترتيب عبر `run_safe -Heavy`، مع تسليم جدول مفاتيح `B1` لمراجعة المالك.
   - إتمام `TASK A-3` (`fix/A-incoterm-insurance-v2`) وتشغيل `pre_deploy_gate --target backend --strict` و`flutter analyze`/`flutter test`، ثم الدفع وتسجيل **`G-F4 PUSHED <sha>`** في `LEDGER.md`.
   - *(عند جاهزية الفوترة وإصدار المالك `GO-PR`)*: فتح Draft PR من `integration/2026-12-05-rc` (مع فروع الموجة 1 أو دمجها) إلى `main`، تشغيل `full-tests` مرة واحدة، ثم دمج المالك في `main`.
2. **الموجة 2 (بعد الدمج في `main` + `GO-RC-MERGED`):**
   - **W2-A:** التحقق بعد الدمج وإغلاق PRs المتجاوزة وإلحاق `history/YYYY-MM-DD.md` وتحديث `REGISTER.md`.
   - **W2-B (بعد `GO-E4`):** تنفيذ المسارات الخمسة `E4-T1..E4-T5` حسب `E4_PLAN.md` (55 ميزة، 100 جدول، تفكيك 18 ملفاً > 400 سطر).
   - **W2-C (بعد `GO-C2: v4-مع-تعديلات` + `G-F4 PUSHED`):** تنفيذ `C2-T31` للجدولين التجريبيين (`currencies` و`logistics_service_invoices`) وهجرة `f9a1b2c3d4e5` عبر 3 PRs/فروع متتابعة، ثم `C2 PUSHED <sha>` (مع تنسيق ترتيب PR-1/PR-2 الموضح في `C2_PREP.md`).
3. **الموجة 3 (بعد دمج `C2` في `main` + `GO-C3`):**
   - **W3-C (A):** نقل نظيف لـ `stage_evidence` (`C3-T32` باك إند) + `C3_API_CONTRACT.md` + `C3-BE PUSHED`.
   - **W3-B (بعد دمج `C3-BE`):** تنفيذ واجهة `C3-T32` وفق العقد + `C3-FE PUSHED`.
   - **W3-C (B) (بعد دمج `C3-BE` + `GO-G1`):** تنفيذ `G1-T70` (`ProxyHeadersMiddleware` و`SECRET_KEY`).
4. **الموجة 4 (بعد `GO-OD` بالنصوص الصريحة):**
   - **W4-C:** تنفيذ `T41` (`OD-06`)، `T48` (`OD-07`)، و`T47` (`OD-T47` تنفيذ أو إسقاط).
5. **الموجة 5 (بعد دمج كل الموجات + توقف B وC + `GO-G2: VERSION=<رقم>`):**
   - **W5-A:** تجميد الإصدار `G2-T71`، بروفة الترقية `G3-T72`، السيناريو الشامل `G4-T73`، وتحضير runbook الإطلاق الحي `G5-T80`.

---

مؤجل لإصدار لاحق: موجة F (ثيم v2) بقرار المالك بتاريخ 2026-12-07
