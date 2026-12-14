# جرد حالة إصدار الموجة F — `RELEASE-INVENTORY`

- **Task ID:** `RELEASE-INVENTORY`
- **اسم الجلسة:** `RELEASE-INVENTORY`
- **الوضع:** قراءة فقط للكود والاختبارات والقاعدة وملفات التنسيق؛ المخرج الوحيد هو هذا التقرير.
- **الـ Worktree:** `F:\wt\release-inventory` (أُنشئ بأمر `git worktree add` منفصل من `main` عند `2f1d1ef2` على فرع `docs/release-inventory`).
- **لحظة الجرد:** `2026-12-14 22:03` توقيت القاهرة (`2026-12-14T20:03:31Z`).
- **تنبيه التزامن:** جلسة دمج `MERGE-BATCH-2` (الجلسة A) كانت نشطة أثناء الجرد وتشغّل `flutter test` تحت قفل `LOCKS/heavy.lock`؛ لم يُشغّل أي اختبار أو أداة تحقق من هذه الجلسة.

---

## أ) لقطة الحالة

| العنصر | الحالة الفعلية | الدليل |
|---|---|---|
| رأس `main` المحلي الحالي | `2f1d1ef2d00eed5612aa3f7aa93602abb82120b3` (`merge: Batch 1 (verify-tools, packaging-runtime-files, w2-9-override-role)`) | `git rev-parse main`؛ `docs/reports/merge_batch1.md:8` |
| `origin/main` | `998a37a25dc3422d1c64ee0e6cb99f609de720fa` — متأخر بـ **99 commit** عن `main` المحلي | `git branch -a -v` (`[ahead 99]`) |
| آخر وسم (`tag`) | `pre-batch1` → `d78aa0957f0870f589bcfd110b0e7a94bef257ed` (وسم `pre-wave2b` → `b5fc8e47c6c2f3da6b5317c12a9195b769b64cad`؛ **لا يوجد `pre-batch2` بعد**) | `git tag --list`؛ `git rev-parse pre-wave2b pre-batch1` |
| الجلسة A (الكود والدمج) | **شغالة الآن:** `MERGE-BATCH-2` لدمج `fix/fe-exc` (`a71abd57`)؛ أنشأت `integration/batch2` عند `32eef103`، وبدأت التشغيل الشامل في `15:12:56Z`، وآخر خطوة مسجلة `flutter test --no-pub -j 2 --timeout 120s --reporter json` | `LEDGER.md:210–221`؛ `LOCKS/heavy.lock` (Session A, PID 24900, acquired `2026-12-14T19:56:21Z`) |
| الجلسة B | **شغالة الآن:** `FIX-W2.4-REVIEW` على `F:\wt\w2-4` (فرع `fix/w2-4-insurance-bank-package`) لمعالجة مانعَي الدمج R1 وR2؛ يوجد **19 ملفاً متتبعاً معدلاً غير ملتزم** | `LEDGER.md:212`؛ `git -C F:/wt/w2-4 status --short` |
| الجلسة C | **منتظرة قفل التشغيل الثقيل:** القاعدة 5 من `ENV-KEY-FIX` (`aad61ece`) مُلتزمة على `test/fix-known-failures` (الرأس الحالي `33838ac5` بعد commit التقرير)، والاختبارات مؤجلة حتى ظهور `MERGE-BATCH-2 DONE` | `LEDGER.md:211`؛ `git show test/fix-known-failures:docs/reports/tasks/FIX-KNOWN-TESTS.md` |
| جلسة `RELEASE-INVENTORY` | قراءة فقط؛ كتابة التقرير في `F:\wt\release-inventory` فقط | `git status --short` (نظيف قبل هذا الملف) |
| دمج غير منتهٍ في `LEDGER` | 1) `MERGE-BATCH-2` جارٍ ولم يُغلق بعد (`main` ما زال على `2f1d1ef2`). 2) محاولة أولى لـ `MERGE-BATCH-2` توقفت في `14:00:46Z` بسبب ملفات متسخة في `main` من جلسة C ثم أُعيد فتحها في `15:12:56Z`. 3) `W2.4` غير مدمج (مانعا مراجعة + مرحلة ثانية). 4) `test/fix-known-failures` غير مدمج (بانتظار اختبار القاعدة 5) | `LEDGER.md:203–221`؛ `git branch --no-merged main` |

---

## ب) جدول «المنتهي فعلاً»

> قاعدة الحكم المطبقة: **لا تُعتبر المهمة منتهية ومؤكدة إلا بوجود commit + تقرير + نتيجة تحقق**. ما نقصه دليل يُذكر صراحةً.

### 1. مدمج في `main`

| المهمة | الفرع | SHA الرأس | SHA الدمج في `main` | نتيجة التحقق | التقرير | الدليل |
|---|---|---|---|---|---|---|
| `FIX-WAVE2B-REMAINING` (Wave 2B) | `integration/wave2b` | `2b2125c6573827d42bef7785f2de65b6acd06154` | `d78aa0957f0870f589bcfd110b0e7a94bef257ed` | مطابق: `pr-gate=2525/2525`؛ `pytest=8428/8433` (الـ 5 المرجعية فقط)؛ `flutter=3000/3002` (الـ 2 المرجعيان فقط)؛ `analyze=0`؛ Alembic=`d8f3a1b2c4e5` | `docs/reports/integration_wave2b.md` + `reports_archive/wave2/integration_wave2b.md` | Commits `5471f73b`, `2762f68d`, `2b2125c6`؛ `LEDGER.md:161–165` |
| `STRICT-MERGE-WAVE2B` | `integration/wave2b` → `main` | `2b2125c6` | `d78aa0957f0870f589bcfd110b0e7a94bef257ed` | مطابق: `main^{tree}=7da372ac` == `integration/wave2b^{tree}`؛ `pr-gate=2525/2525`؛ الأدوار 4/4 PASS | `docs/reports/main_merge_wave2b.md` + `reports_archive/wave2/main_merge_wave2b.md` | وسم `pre-wave2b@b5fc8e47`؛ `LEDGER.md:166–169` |
| `W2.9-OVR` | `fix/w2-9-override-role` | `7ef085bae72d3f7627e2af7263134a074f3dec67` | `d692278c` ضمن `2f1d1ef2` | مطابق: `pr-gate=2025/2025`؛ مستهدف `30/30`؛ المخوّلون فعلياً `ADMIN, GENERAL_MANAGER, OPERATIONS_MANAGER` | **غير موجود كملف مستقل** `docs/reports/tasks/W2.9-OVR.md`؛ النتيجة موثقة في `docs/reports/merge_batch1.md:99` و`LEDGER.md:175` | Commit `7ef085ba` يضيف `tests/unit/test_w29_override_role.py` (278 سطراً) ويوحّد `MANAGER_OVERRIDE_ROLE_CODES` |
| `PKG-FIX` | `fix/packaging-runtime-files` | `104a1823` | `df2b9518` ضمن `2f1d1ef2` | مطابق: `pr-gate=1865/1865`؛ مستهدف `195/195`؛ تحقق شامل في الدفعة 1 | `docs/reports/tasks/PKG-FIX.md` (على الفرع) + `docs/reports/merge_batch1.md` | 5 commits (`1d81edab`..`104a1823`)؛ `LEDGER.md:174` |
| `VERIFY-TOOLS` | `chore/verify-tools` | `17f5bb98` | `ff6f27d6` ضمن `2f1d1ef2` | مطابق: `pr-gate=1742/1742`؛ ratchet `2/2`؛ `test_verify_all+guardrails=59/59` | `docs/reports/tasks/VERIFY-TOOLS.md` | `LEDGER.md:172–173`؛ ملفات `verify_all.py`, `known_failures.json`, `visual_tokens_ratchet_guard_test.dart` |
| `MERGE-BATCH-1` | `integration/batch1` → `main` | `d692278c` | `2f1d1ef2d00eed5612aa3f7aa93602abb82120b3` | مطابق (`verify_all`): `pytest` الفاشل 5/5 من المرجع فقط؛ `flutter` 2/2 من المرجع فقط؛ `pr-gate=2158/2158`؛ `analyze=0`؛ تطابق `tree=a0b0092f` | `docs/reports/merge_batch1.md` + `reports_archive/wave2/merge_batch1.md` | وسم `pre-batch1@d78aa095`؛ `LEDGER.md:176–188` |
| موجات سابقة مدموجة (`W1.1`–`W1.5`, `W2.1`–`W2.3`, `W2.5`–`W2.8`, `TEST-AUTH-FLAKE`, `W1.2-NORM`, `SEC-DEMO-TOKEN`) | فروع `fix/w*` و`integration/wave1-wave2a` و`integration/wave2b` | انظر `git log` | `cb5ae09a` / `d78aa095` / `dad7d254` | كل فرع اجتاز `pr-gate` ومراجعته المستقلة قبل دمجه | `docs/reports/tasks/W1.*.md`, `docs/reports/tasks/W2.*.md`, `reports_archive/wave2/` | `docs/reports/main_merge_report.md`؛ `docs/reports/main_merge_wave2b.md` |

### 2. منتهٍ على فرع (أو في مجلد العمل) ولم يُدمج في `main`

| المهمة | الفرع / المكان | SHA الرأس | حالة الدمج | نتيجة التحقق | التقرير / الدليل |
|---|---|---|---|---|---|
| `FE-EXC` | `fix/fe-exc` (مدموج في `integration/batch2` عند `32eef103`) | `a71abd57e6d4efad57c22d6c64f649c3a5f4a6a1` | **لم يُدمج في `main` بعد** — `MERGE-BATCH-2` جارٍ الآن | `flutter analyze=0`؛ `66/66` اختباراً ناجحاً؛ `ratchet=PASS`؛ إضافة 23 مفتاح ترجمة فقط | `docs/reports/tasks/FE-EXC.md` (على الفرع)؛ `LEDGER.md:189–202` |
| `DICT-EN` | غير متتبع في `F:\Sorour_Logistics\docs\dictionary\` | لا يوجد commit | غير مدمج (ملفات محلية غير متتبعة) | استخراج `4,022` موضعاً (`3,476` نصاً فريداً)، `0` مفاتيح ناقصة في `app_localizations_en.dart`؛ لم يُشغّل اختبارات (قراءة فقط) | `docs/dictionary/terms_en.csv` و`docs/dictionary/glossary_review.md` |
| `F0-INVENTORY` | غير متتبع في `F:\Sorour_Logistics\docs\plans\f0_inventory.md` | لا يوجد commit | غير مدمج | جرد كامل لـ 74 مجلد ميزة + `core/` + 73 اختباراً معرضاً للكسر؛ مقترح شاشتي F2 و12 دفعة F3 | `docs/plans/f0_inventory.md` |
| `F-PALETTE-PREVIEW` | غير متتبع في `F:\Sorour_Logistics\docs\plans\palette_preview.html` | لا يوجد commit | غير مدمج | معاينة HTML ثابتة (1,433 سطراً) تقارن الثيم الحالي و`palette_tokens.md` و`token_map_v2.md` فاتح/داكن؛ تنتظر قرار المالك | `docs/plans/palette_preview.html:859–875` |
| `RULES-AUDIT` (مهمة إضافية مكتشفة) | غير متتبع في `F:\Sorour_Logistics\docs\plans\rules_audit_2026_12_13.md` | لا يوجد commit | غير مدمج | تدقيق قراءة فقط لملفات القواعد والحراس وأدوات التحقق | `docs/plans/rules_audit_2026_12_13.md` |
| `ENV-KEY-INVESTIGATION` | `test/fix-known-failures` | موثق ضمن `33838ac5` | غير مدمج | مقارنة بصمات SHA-256 لملفي `.env` وفحص 4 نسخ قاعدة بيانات قراءة فقط (0 مفاتيح مطبوعة)؛ إثبات اختلاف `SECRET_KEY` و`BACKUP_ENCRYPTION_KEY` | قسم «نتائج ENV-KEY-INVESTIGATION» في `docs/reports/tasks/FIX-KNOWN-TESTS.md` |
| `REVIEW-W2.4` | قراءة فقط على `F:\wt\w2-4` | `a54e3c23` | تقرير مراجعة داخل `main` | رصد مانعَي دمج R1 وR2 و6 ملاحظات R3–R8 | `docs/reports/reviews/W2.4-review.md` |

### 3. منتهٍ جزئياً (والمتبقي تحديداً)

| المهمة | الفرع | SHA الرأس | ما أُنجز وتحقق | المتبقي / سبب عدم الاكتمال | التقرير |
|---|---|---|---|---|---|
| `FIX-KNOWN-TESTS` + `ENV-KEY-FIX` | `test/fix-known-failures` | `33838ac5` (آخر commit كود `aad61ece`) | القواعد 1–4 و6–8: `pr-gate=1808/1808`؛ `test_db_safety_*` = `82 passed`؛ `known_failures.json` أصبح `pytest=[]`, `flutter=[]` | **القاعدة 5 (`aad61ece`)**: ترحيل `.env` في المثبّت وتعديل `bundle_guard.py`؛ مُلتزمة لكن **لم تُختبر بعد** انتظاراً لـ `MERGE-BATCH-2 DONE` | `docs/reports/tasks/FIX-KNOWN-TESTS.md`؛ `LEDGER.md:205–211` |
| `W2.4` (المرحلة 1) | `fix/w2-4-insurance-bank-package` | `a54e3c237cb5d0ed5893b2d378c228c98128a5cc` | model + migration `e9b4c2d1f0a3` (من `d8f3a1b2c4e5`) + service + اختبارات: `targeted=123/123`؛ `pr-gate=2058/2058` | 1) مانعا دمج **R1** (إنشاء `Form 4` بحالة `Received` عبر `POST /banking-documents` يتخطى البوابة) و**R2** (تجاوز البوابة عند خلو الملف من المستندات في 5 مسارات). 2) ملاحظات R3–R7. 3) **19 ملفاً معدلاً غير ملتزم** حالياً في `F:\wt\w2-4` ضمن `FIX-W2.4-REVIEW`. 4) لا يوجد ملف تقرير مستقل `W2.4.md` في الفرع. 5) **المرحلة 2** (الرسائل والواجهة) لم تبدأ | `LEDGER.md:203,212`؛ `docs/reports/reviews/W2.4-review.md` |
| `STATUS-HANDOFF` | — | — | لا شيء | `docs/STATUS.md` و`docs/handoff/README.md` **غير موجودين** | — |

---

## ج) جدول «المتبقي»

| المهمة | الحالة | تبدأ بعد ماذا | الجلسة المقترحة | تحتاج تشغيلاً ثقيلاً؟ | GO مكتوب في `DECISIONS.md`؟ |
|---|---|---|---|---|---|
| إنهاء `MERGE-BATCH-2` (دمج `FE-EXC`) | **شغالة الآن** (في `flutter test` تحت `heavy.lock`) | تكتمل عند ظهور `MERGE-BATCH-2 DONE` ووسم `pre-batch2` ودمج `main` | A | نعم (جارٍ فعلاً) | نعم — صلاحية الدمج المحلي لجلسة A في برومت P10 (`LEDGER.md:210`) |
| اختبار القاعدة 5 من `ENV-KEY-FIX` ودمج `test/fix-known-failures` | **متوقفة مؤقتاً** بانتظار انتهاء الدمج الشغال | بعد `MERGE-BATCH-2 DONE` مباشرة | C للاختبار، ثم A للدمج في دفعة | نعم (`pr-gate` + `verify_all` عند الدمج) | **نعم** — `DECISIONS.md:44,57,58` |
| `FIX-W2.4-REVIEW` وإعادة مراجعة R1/R2 ثم دمج W2.4 Phase 1 | **شغالة الآن** (19 ملفاً غير ملتزم في `F:\wt\w2-4`) | إنهاء التعديلات واختبارها ثم مراجع مستقل ودمج عبر P10 | B للإصلاح، ثم A للدمج | نعم | **نعم** — `DECISIONS.md:40` |
| `W2.4` المرحلة 2 (أكواد الرسائل + الواجهة + حوار الاستثناء المشترك) | **لم تبدأ** | بعد دمج `FE-EXC` (الدفعة 2) ودمج/تحديث W2.4 Phase 1 بـ `git merge main` | B (ثم A للدمج) | نعم | **نعم** — `DECISIONS.md:39,40` |
| `STATUS-HANDOFF` (`docs/STATUS.md` + `docs/handoff/README.md`) | **لم تبدأ** | يمكن تنفيذها فوراً بعد إغلاق الدفعة الحالية كتحديث مستمر | C | لا | لا يحتاج GO كود (تقارير فقط) |
| `F1-T61` (tokens الثيم v2 + خطوط Cairo/JetBrains Mono + تنظيف `core/widgets`) | **لم تبدأ** | بعد دمج W2.4 **وبعد قرار المالك للوحة الألوان** | A فقط | نعم (P10 شامل) | **مشروط** — `GO الموجة F` مكتوب (`DECISIONS.md:43,56`) لكنه ينتظر دمج FE-EXC وW2.4، وقرار اللوحة نفسه غير مكتوب |
| `F2-T62` (الشاشتان التجريبيتان + `f3_screen_recipe.md`) | **لم تبدأ** | بعد دمج F1 | A | نعم | يحتاج **GO صريحاً من المالك بعد معاينة F2** قبل الانتقال لـ F3 |
| `F3-PREP` (إضافة مفاتيح الإنجليزي من `terms_en.csv`) | **لم تبدأ** | بعد GO على F2 + اعتماد الـ 321 مصطلحاً | A | `flutter analyze` خفيف؛ والدمج عبر P10 ثقيل | مشروط باعتماد القاموس |
| `F3` — **12 دفعة** (`F3-A1..A4`, `F3-B1..B4`, `F3-C1..C4`) | **لم تبدأ** | بعد دمج F3-PREP (موجتان: A+B بالتوازي، ودمج الدفعتين عبر P10) | A وB | نعم (6 عمليات دمج وتشغيل شامل على الأقل) | نعم من حيث المبدأ (`DECISIONS.md:43`) بعد اجتياز F2 |
| `FINAL-VERIFY` (`P16`) | **لم تبدأ** | بعد آخر دفعة F3 | A وحدها | نعم (`verify_all` كامل + فحص `test_db_safety_*` + upgrade على نسخة مؤقتة) | ممنوع البناء قبل موافقة المالك |
| البناء (`package_production.py` + المثبّت `ISCC`) والتحقق اليدوي من `dist/` | **لم يبدأ** | بعد `FINAL-VERIFY` وموافقة المالك الصريحة | A | نعم (بناء ثقيل) | **يحتاج GO منفصلاً** للبناء |
| التحقق على جهاز نظيف + قائمة ما قبل الإنتاج + التسليم | **لم يبدأ** | بعد البناء | المالك / المبرمج المستلم | لا (اختبار يدوي) | جزء من تسليم المالك |

**مهام إضافية مكتشفة ولم تُذكر في قائمة البرومتات:**
1. **معالجة مصفوفة الـ 176 مساراً التراثية** (`docs/reports/rbac_legacy_routes_triage.md:32–60`): تطبيق قرار المالك على 97 مساراً محتاجاً لصلاحية + 57 خطراً عالياً + 3 غير محسومة (+ 28 مساراً تعتمد على حارس دور فقط).
2. **إيداع ملفات الجرد والقاموس غير المتتبعة** (`docs/dictionary/`, `f0_inventory.md`, `palette_preview.html`, `rules_audit_2026_12_13.md`) في فروع `docs/*` بدلاً من تركها غير متتبعة في `F:\Sorour_Logistics`.
3. **تحديث `F:\sorour_program\REGISTER.md` المتوقف منذ 2026-12-08** ومزامنة تناقض القواعد الموثق في `rules_audit_2026_12_13.md`.
4. **فجوات مؤجلة خارج النطاق الحالي** (مثل G-17/G-18 الربط الحي CargoX/Nafeza، وG-38 بوابة المشاركة الخارجية في `docs/reports/system_gaps_register.md`) تحتاج قراراً صريحاً بأنها خارج هذا الإصدار.

---

## د) قرارات معلّقة على المالك

1. **ألوان الثيم v2 (`F-PALETTE-PREVIEW`):**
   - الاختيار بين `palette_tokens.md` و`token_map_v2.md` أو دمجهما في لوحة واحدة معتمدة قبل بدء `F1-T61`.
   - بنود التعارض الموثقة في `docs/plans/f0_inventory.md:174–194`: لون البطاقة `#FFFFFF` مقابل `#FAFCFA`، لون الصفوف المتبادلة `#F3EFE6` مقابل `#F4F8F5`، حدود وبطاقات ونصوص الوضع الداكن، وإلغاء الظلال وتقليص الزوايا إلى `0–2px`.
2. **321 مصطلحاً فريداً (375 صفاً) في `docs/dictionary/glossary_review.md`:**
   - مصطلحات ميدانية مصرية تحتاج اعتماداً (`glossary_review.md:91–111`): الإيصال الأبيض/الأحمر، `أ.ت.ص` (`CIT (1%)` مقابل `WHT (1%)`)، `المهمل` (`Abandoned Goods (Mohmal)` مقابل `Unclaimed Cargo`)، `الدروباك`، `العينة الثلاثية`، `بياتة شاحنة`، `جامبو`/`فرداني`.
   - أخطاء كتابية مقترح تصحيحها (`glossary_review.md:115–118`): «البنوك الجمركية» ← «البنود الجمركية»، و«أ.ن.ص (1%)» ← «أ.ت.ص (1%)».
   - بيانات تجريبية ثابتة بأسماء أشخاص وشركات داخل الواجهة (`glossary_review.md:122–127`)، ومفتاحان عربيان في `app_localizations_en.dart:7783,7785`.
3. **مصفوفة صلاحيات الـ 176 مساراً:** اعتماد الصلاحيات المقترحة في `rbac_legacy_routes_triage.md` وتحديد ما إذا كانت ضمن هذا الإصدار أو مؤجلة.
4. **مراجعة ملفات Form 4 الناقصة وسلوك W2.4:** حسم معالجة مانعَي الدمج R1 وR2 وملاحظات R3–R7 (`W2.4-review.md:95–99`)، خصوصاً سلوك الملفات القائمة التي بدأت Form 4 قبل التحديث ولا تملك مستندات كافية، وقبول تعديل `test_w15_rbac_gaps.py` من 41 إلى 44 مساراً (مشروح في `W2.4-review.md:68–70`).
5. **قرار ENV-KEY (بعد التحقيق):**
   - اعتماد التصميم المعروض في `FIX-KNOWN-TESTS.md` (الرفض الفوري `RuntimeError` عند اختلاف المفتاحين وتعذر الحسم التشفيري، وترحيل `.env` في R2m)، وما إذا كانت فكرة نسخ `pre_upgrade_env_backups` الإضافية مطلوبة في هذا الإصدار.
   - الإجراءات اليدوية قبل الإنتاج: إلغاء مفتاح Gemini القديم، تدوير/تأمين مفاتيح التشفير، إقفال `ALLOW_DEV_AUTH_BYPASS`، وضبط `NAFEZA_WEBHOOK_SECRET`.
6. **قرارات حوكمة إضافية موجودة في `DECISIONS.md` نفسه:**
   - الفقرة الخاصة بقرارات `2026-12-14` مكررة حرفياً مرتين (`DECISIONS.md:33–44` و`46–57`).
   - `GO-LOCAL-MERGE` (`DECISIONS.md:31`) يقيّد الدمج المحلي بفرع `local/integration-w2`، بينما الدمج الفعلي للموجة الحالية يتم على `main` المحلي عبر P2/P10؛ يُستحسن تسجيل سطر GO صريح يوثق هذا الاستثناء.
   - دعم `msg_code` لعرض `ShipmentUpdateLog.note` بالعربية في الواجهة مؤجل للإصدار التالي (`integration_wave2b.md:38–40`).

---

## هـ) مخاطر وتعارضات

### 1. ملفات تعدّلها أكثر من فرع أو مهمة

| الملف / المسار | الفروع / المهام التي تلمسه | الخطر وإجراء المنع |
|---|---|---|
| `frontend/lib/core/localization/app_localizations{,_ar,_en}.dart` | `FE-EXC` (+27 سطراً) ← ثم `W2.4` Phase 2 ← ثم `F3-PREP` و`F3` | تسلسل صارم: FE-EXC أولاً ثم W2.4 ثم F3-PREP، ولا يسمح بأكثر من جلسة واحدة في الملفات المشتركة |
| `utils/db_safety.py` | `PKG-FIX` (مدمجة في Batch 1) و`ENV-KEY-FIX` (على `test/fix-known-failures`) | مبني على `2f1d1ef2` الذي يضم تعديل PKG-FIX؛ يجب اجتياز `pr-gate` بعد اختبار القاعدة 5 |
| `scripts/ci/known_failures.json` و`tests/unit/test_verify_all.py` | `VERIFY-TOOLS` (أنشأها بـ 5+2) و`FIX-KNOWN-TESTS` (أفرغها إلى 0/0) | عند دمج `FE-EXC` ثم `test/fix-known-failures` يصبح المرجع `0/0`، فأي فشل قديم أو جديد سيظهر كـ «زيادة» ويوقف الدمج |
| `modules/import_documentation/router.py`, `banking_document_service.py`, `schemas.py` | `W2.4` Phase 1 / `FIX-W2.4-REVIEW` (19 ملفاً معدلاً الآن) | أي تعديل موازٍ في `import_documentation` قد يسبب تعارضاً؛ لا توجد جلسة أخرى تعدّل هذه الملفات حالياً |
| `frontend/lib/features/home/widgets/home_collapsed_rail.dart` و`auth/*` | `FE-EXC` (أضاف ألوان `AppTheme` لـ `OPERATIONS_MANAGER` في `home_collapsed_rail.dart:4`) | ستحتاج ألوان الأدوار هذه إلى مراجعة في `F1` عند تطبيق tokens v2 |

### 2. فروع قديمة ومتأخرات

- `fix/incoterm-insurance-v1` (`16b532ff`) و`fix/gate-respect-database-path-v1`: موثق في `DECISIONS.md:24,27` أنهما `SUPERSEDED` — لا تُدمجان ولا تُحذفان.
- `fix/step-config-table-scrollable` (`52cbb98a`) مدموج سابقاً في `main`.
- وسم `origin/main` يشير إلى `998a37a2` ومتأخر بـ 99 commit عن العمل المحلي؛ لا يوجد أي نسخة احتياطية بعيدة للدمجات الأخيرة ما دام `push` ممنوعاً.

### 3. تعديلات غير ملتزمة في الـ Worktrees (من `git status` فقط)

- `F:\wt\w2-4`: **19 ملفاً متتبعاً معدلاً** غير ملتزم (جزء من `FIX-W2.4-REVIEW` النشطة في الجلسة B).
- `F:\Sorour_Logistics`: **0 ملفات متتبعة معدلة**؛ توجد 6 عناصر غير متتبعة فقط:
  `docs/dictionary/`, `docs/plans/f0_inventory.md`, `docs/plans/palette_preview.html`, `docs/plans/rules_audit_2026_12_13.md`, `docs/plans/wave_f_execution_prompts_2026_12_14.md`, `history/2026-12-14.md`.
- بقية الـ 28 worktree (بما فيها `integration-batch2` و`fix-known` و`fe-exc`) نظيفة.

### 4. أحداث `BLOCKED` / `PARTIAL` في `LEDGER.md`

| السطر | الحدث | الحالة الحالية |
|---:|---|---|
| 162 | `FIX-WAVE2B-REMAINING BLOCKED ITEM 1` (قرار عرض `ShipmentUpdateLog.note`) | أُغلق بقرار المالك واكتمل في السطر 165 |
| 192 | `FIX-KNOWN-TESTS STOPPED AT ITEM 3` (`666caf0d` + `test_verify_all`) | عولج ضمن `ENV-KEY-FIX` (`60817401` و`7a3284be`) |
| 204 | `ENV-KEY-FIX BLOCKED` (غياب سطر GO) | ظهر GO وبدأت الجلسة C في السطر 205 |
| 206 | `MERGE-BATCH-2 BLOCKED` (ملفات متسخة في `main`) | أُعيد تشغيل الدمج في `15:12:56Z` (سطر 210) وهو جارٍ الآن |
| 207 | طلب تعديل مشترك في `bundle_guard.py` و`test_bundle_guard.py` | أُضيف GO في `DECISIONS.md:58` وأُنجز في `aad61ece` |
| 208 | `ENV-KEY-FIX PARTIAL-DONE` | اكتمل الالتزام في السطر 211، وينتظر تشغيل الاختبارات فقط |
| 209 | توقف C عند اكتشاف تعديلات موازية في `main` | وُثقت المقارنة في `FIX-KNOWN-TESTS.md` ولم يُكتب فوقها |

### 5. مخاطر إضافية

- **قفل ثقيل نشط:** `LOCKS/heavy.lock` بيد جلسة A (PID 24900 منذ `19:56:21Z`)؛ أي تشغيل اختبارات موازٍ سيخالف الدستور.
- **تقارير مهام ناقصة كملفات:** لا يوجد ملف `docs/reports/tasks/W2.9-OVR.md` في فرع W2.9 ولا `docs/reports/tasks/W2.4.md` في فرع W2.4؛ التحقق موجود في `LEDGER` و`merge_batch1.md` و`W2.4-review.md`، لكن يُفضّل استكمال ملفات التقارير عند دمج W2.4.
- **تسلسل الهجرات:** هجرة W2.4 `e9b4c2d1f0a3` تتفرع من `d8f3a1b2c4e5`؛ لا توجد هجرات أخرى على الفروع الحالية، ومع ذلك يجب إعادة فحص `alembic heads` بعد كل دمج.

---

## و) جدول المواعيد ونسبة الإنجاز

### 1. تقييم المواعيد المستهدفة

| الموعد | النطاق المستهدف | حجم العمل المتبقي فعلياً | هل الموعد واقعي؟ |
|---|---|---|---|
| **17/12** (بعد 3 أيام) | الإصدار الوظيفي | إغلاق `MERGE-BATCH-2`، اختبار ودمج `ENV-KEY-FIX`، إنهاء `FIX-W2.4-REVIEW` ومراجعته ودمجه، تنفيذ `W2.4` Phase 2، تشغيل شامل (`verify_all` كامل استغرق في الدفعة 1 و2 نحو **4.5–5 ساعات** للـ 4 shards + Flutter)، `STATUS-HANDOFF`، `FINAL-VERIFY`، البناء، والتحقق على جهاز نظيف | **واقعي بشروط صارمة** إذا اقتصر 17/12 على المسار الوظيفي وبدأ `W2.4` Phase 2 فور إغلاق الدفعة الثانية، وصدرت قرارات المالك (ENV-KEY وW2.4) خلال 24 ساعة. أما إذا تأخر قرار المالك أو شُغّلت مهام F1 بالتوازي فالموعد **غير واقعي** |
| **27/12** (بعد 13 يوماً) | اكتمال الموجة F | `F1` (123 ملف `core/widgets`: 259 Hex + 659 `Colors.*` + 61 إيموجي)، `F2` (شاشتان + recipe)، ثم **12 دفعة F3** تغطي 73 مجلد ميزة (479 Hex + 2,620 `Colors.*` + 566 إيموجي + 7,724 نصاً عربياً) و543 إيموجي في `core/localization`، مع 6 عمليات دمج `P10` ثقيلة على الأقل و73 اختباراً مرشحاً للكسر | **ممكن لكنه مضغوط جداً:** يتطلب حسم لوحة الألوان فوراً، وبدء F1 بعد دمج W2.4 مباشرة، وتشغيل مسارين متوازيين A/B في F3 مع دمج دفعتين كل مرة. تأخير 2–3 أيام في قرار اللوحة أو موافقة F2 يهدد الموعد |
| **31/12** (بعد 17 يوماً) | الإنجليزية الكاملة | `F3-PREP` لـ 3,476 نصاً فريداً (4,022 موضعاً) + ترجمة 321 مصطلحاً معتمداً + تنظيف الإيموجي والتكديس ثنائي اللغة ضمن دفعات F3 + اختبارات RTL/LTR | **واقعي:** يتبع المسار الزمني لـ F3 مع 4 أيام هامش قبل 31/12 للمراجعة النهائية، بشرط اعتماد المالك للـ 321 مصطلحاً قبل بدء `F3-PREP` |

### 2. نسبة الإنجاز الحالية

#### أ. المسار الوظيفي وإصدار Wave 2 (من قائمة الـ 16 مهمة المفحوصة)

- **مدمجة فعلياً في `main` بتحقق كامل:** **6 من 16 (37.5%)** — `FIX-WAVE2B-REMAINING`, `STRICT-MERGE-WAVE2B`, `W2.9-OVR`, `PKG-FIX`, `VERIFY-TOOLS`, `MERGE-BATCH-1`.
- **منتهية ومتحققة على فرع أو كتقرير جرد (لم تُدمج بعد):** **5 من 16** — `FE-EXC` (داخل `integration/batch2`)، `DICT-EN`، `F0-INVENTORY`، `F-PALETTE-PREVIEW`، `ENV-KEY-INVESTIGATION`، ومعها `REVIEW-W2.4` و`FIX-KNOWN-TESTS` (حتى `7a3284be`) = **11 من 16 (68.8%)** إجمالاً لمن اجتاز التحقق ولو لم يُدمج.
- **جارية الآن أو جزئية / لم تبدأ:** 5 مهام — `MERGE-BATCH-2` (جارية)، `FIX-W2.4-REVIEW` (جارية)، `ENV-KEY-FIX` (القاعدة 5 بانتظار الاختبار)، `W2.4` Phase 2 (لم تبدأ)، `STATUS-HANDOFF` (لم تبدأ).
- **ملاحظة:** الموجات الوظيفية السابقة (Wave 1 وWave 2A ومعظم فروع Wave 2B مثل W2.1–W2.8) مدموجة بالفعل في `main` ولا تدخل في مقام الـ 16 مهمة أعلاه.

#### ب. مسار الموجة F والإطلاق النهائي (18 محطة من F0 حتى التحقق على جهاز نظيف)

- **منتهية كمخرجات تخطيط (غير ملتزمة بعد):** **2 من 18 (11.1%)** — `F0-INVENTORY` و`F-PALETTE-PREVIEW`.
- **مدمجة في `main`:** **0 من 18 (0%)**.
- **لم تبدأ:** `F1`، `F2`، `F3-PREP`، دفعات `F3` الـ 12، `FINAL-VERIFY`، البناء.

---

## خلاصة القرارات المطلوبة من المالك الآن

1. الانتظار لإغلاق `MERGE-BATCH-2` الحالي دون تشغيل أي اختبارات موازية، ثم إعطاء الجلسة C إشارة اختبار القاعدة 5 لـ `ENV-KEY-FIX`.
2. اعتماد اللوحة النهائية للثيم v2 من `docs/plans/palette_preview.html` قبل فتح `F1-T61`.
3. اعتماد ترجمة الـ 321 مصطلحاً في `docs/dictionary/glossary_review.md` (أو تفويض اعتمادها للجلسة مع استثناء البنود الحرجة).
4. حسم توقيت معالجة مصفوفة الـ 176 مساراً (داخل الإصدار أم مؤجل) واعتماد معالجة مانعَي `W2.4` R1/R2.
