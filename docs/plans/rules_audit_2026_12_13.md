# تدقيق القواعد وأدوات التحقق والحراسة للمشروع (`RULES-AUDIT`)

- **التاريخ:** 2026-12-13
- **الفرع:** `main` عند `b5fc8e47` (قراءة فقط — بدون تعديل كود أو قاعدة بيانات أو تشغيل اختبارات)
- **النطاق المفحوص:** `F:\Sorour_Logistics` (الجذر، `.agents/`، `.claude/`، `.github/`، `.githooks/`، `scripts/`، `tests/`، `frontend/test/`، `docs/`، `reports_archive/`، `history/`)، الـ worktrees في `F:\wt\*`، ومجلد التنسيق `F:\sorour_program\`.

---

## ملخص تنفيذي

1. قواعد الوكلاء موزعة حالياً على أكثر من 12 ملفاً (`AGENTS.md`, `CLAUDE.md`, `.antigravityrules`, `.agents/rules.md`, `.agents/rules/*.md`, `.claude/rules/*.md`, `COORD/CHARTER.md`) مع تكرار كبير وتضاربات في حدود الأسطر وألوان الثيم وعمر التوكن وآلية استقبال المهام.
2. لا يوجد مصدر حقيقة واحد متزامن لحالة المهام: `F:\sorour_program\REGISTER.md` متوقف عند `2026-12-08` ويعكس حالة Wave 1/B2 قبل دمج فروع C2 وD وE وWave 1/2A في `main`.
3. لا يوجد ملف مركزي لـ `known_failures`؛ قائمة `(5 pytest + 2 Flutter)` مكررة نصياً فقط في تقارير الدمج تحت `reports_archive/`، بينما `LOCAL_BASELINE.md` كان يسجل `0` فشل مسبق.
4. أدوات التحقق مجزأة بين `guardrails.py` (`pr-gate` لـ 13 حارساً)، و`pre_deploy_gate.py` (10 بنود صارمة)، و`run_release_tests.py` (اختبارات الإصدار بدون sharding)، و`F:\sorour_program\prompts\local_gate.ps1` (خارج المستودع، لا يدعم 4 shards ولا يقارن بـ `known_failures`).
5. الشاردينج (`tests/sharding.py`) موجود ومربوط بـ `tests/conftest.py`، وتستخدمه GitHub Actions بـ 3 shards وتقارير الدمج المحلية بـ 4 shards، لكن لا يوجد سكريبت محلي موحد يشغّل الـ 4 shards ويلخصها ويقارنها بالمرجع.
6. القفل لمنع التشغيل الموازي (`LOCKS/heavy.lock` عبر `run_safe.ps1 -Heavy`) موجود فقط خارج المستودع في `F:\sorour_program\COORD\` ولا يحمي أي أمر يشغَّل مباشرة داخل المستودع.
7. الحراسة المحلية via `.githooks/` (`pre-commit`, `pre-push`) موجودة في المستودع لكنها تعتمد على تفعيل `git config core.hooksPath .githooks` (مفعّل على `main`) ولا تفحص قواعد Flutter أو الأسماء المجمّدة أو عدم تخفيف `no_arabic_in_stored_writes`.
8. يوجد ratchet guard فعلي لـ RTL (`rtl_directional_guard_test.dart`) والكتابة العربية (`test_no_arabic_in_stored_writes.py`) وبوابة جزئية للـ widgets (`strict_ui_standards_compliance_test.dart`)، لكن **لا يوجد** ratchet guard للألوان الصلبة (`Colors.*` / `Color(0x...)`) ولا للإيموجي.
9. لا يوجد حارس تقني لقواعد "الملفات المشتركة المتعارضة" (`system_messages.py`, `seed_rbac.py`, `app_theme.dart`, `app_localizations*.dart`) سوى اتفاقيات `CLAIMS/` اليدوية خارج المستودع.
10. توجد قواعد متقادمة تتعارض مع قرارات الإصدار الحالي، أبرزها بقاء "الموجة F" في خطط `REGISTER.md` و`subagent_task_queue.md` رغم تأجيلها في `DECISIONS.md`، ووجود سكربت تغليف مخالف (`scripts/package_clean_production_build.py`) ينسخ `sorour_logistics.db` داخل `dist/` خلافاً لـ `package_production.py` + `bundle_guard.py`.

---

## أولاً: الجرد

### 1. ملفات التعليمات للوكلاء (الجذر، المجلدات الفرعية، والـ worktrees)

| المسار | آخر تعديل (ملف / Git) | ملخص (سطران) |
|---|---|---|
| [AGENTS.md](file:///F:/Sorour_Logistics/AGENTS.md) | ملف: `2026-11-27 23:41` / Git: `2026-11-22` (`6a3ab71e`) | فهرس رئيسي يربط ملفات `.agents/rules*` و`.claude/rules/` والمهارات، ويحدد لغة التواصل والـ Stack. يفرض قاعدة السلامة على `sorour_logistics.db` وتشغيل `check_schema_drift.py`. |
| [CLAUDE.md](file:///F:/Sorour_Logistics/CLAUDE.md) | ملف: `2026-11-19 15:38` / Git: `2026-11-18` (`c99d112a`) | يضمّن `@AGENTS.md` و`@.agents/rules/CORE_RULES.md` (بدون `.agents/rules.md`) ويضبط وكلاء `.claude/agents/` والخطافات. يوضح قيود Python 3.12 وقراءة `--junitxml` وقواعد Track 1 اليومية. |
| [.antigravityrules](file:///F:/Sorour_Logistics/.antigravityrules) | ملف: `2026-10-06 12:17` / Git: `2026-10-06` (`b11c79b5`) | قواعد دائمة خاصة بـ Antigravity تفرض `GUARDRAILS.md` أولاً ثم `AI_WORKFLOW`/`CORE_RULES`/`DOMAIN_RULES`/`TASK_INTAKE`. تلزم استخدام فروع غير `main` و`pr-gate` و`/run-task <id>`. |
| [.agents/rules.md](file:///F:/Sorour_Logistics/.agents/rules.md) | ملف: `2026-12-11 21:02` / Git: `2026-12-10` (`dee8b934`) | ملف موحّد من 606 أسطر يجمع الأقسام 0–9 (السياق، الحواجز، سير العمل، القواعد الأساسية، الدومين، Flutter، Zero-Trust، التوازي، وبوابة الاختبار). يحتوي أرشيفاً لأغلب القواعد لكنه غير مستدعى بـ `@` من `CLAUDE.md`. |
| [.agents/rules/core-engineering-rules.md](file:///F:/Sorour_Logistics/.agents/rules/core-engineering-rules.md) | ملف: `2026-12-07 12:04` / Git: `2026-12-02` (`fdaeedc8`) | الوثيقة الرسمية المعتمدة للقواعد الهندسية والأمنية `R-01` إلى `R-06` (التوكن <= 5400s، PyJWT HS256، `pip-audit`، فصل المسارين، الإنفاذ البرمجي، الصفرية `PASS/FAIL`). تشرح أيضاً استثناء `refresh_tokens` المؤقت. |
| [.agents/rules/GUARDRAILS.md](file:///F:/Sorour_Logistics/.agents/rules/GUARDRAILS.md) | ملف: `2026-11-08 11:24` / Git: `2026-11-08` (`a4a35fe6`) | الحدود الصلبة (Never / Ask First) لجميع الوكلاء وإلزام تفعيل `.githooks`. تفرض تشغيل `guardrails.py pr-gate` و`flutter analyze` قبل أي PR. |
| [.agents/rules/AI_WORKFLOW.md](file:///F:/Sorour_Logistics/.agents/rules/AI_WORKFLOW.md) | ملف: `2026-11-25` / Git: `2026-11-25` (`2ba88a18`) | حلقة العمل من 7 خطوات، قواعد Git والفروع، التشغيل المحلي بنسخة `DATABASE_PATH`، وكتابة كود الباك إند وFlutter. ينبه لمحدودية الذاكرة وعدم تشغيل pytest وflutter test معاً. |
| [.agents/rules/CORE_RULES.md](file:///F:/Sorour_Logistics/.agents/rules/CORE_RULES.md) | ملف: `2026-10-21` / Git: `2026-10-20` (`b5d300fa`) | القواعد المعمارية الثابتة: لغة واحدة، `Router->Service->Repository` (6 ملفات)، حظر التكديس ثنائي اللغة، `SelectionArea` و`CopyHelper`، وحظر القيم المخترعة. |
| [.agents/rules/DOMAIN_RULES.md](file:///F:/Sorour_Logistics/.agents/rules/DOMAIN_RULES.md) | ملف: `2026-10-06` / Git: `2026-10-05` (`1a29c471`) | قواعد مجال الاستيراد والجمارك: دورة حياة الملف، معادلة CIF وVAT Base، تكلفة الوصول، قياسات CBM، الحذف المنطقي، وفصل البيانات المرجعية عند البناء. |
| [.agents/rules/TASK_INTAKE.md](file:///F:/Sorour_Logistics/.agents/rules/TASK_INTAKE.md) | ملف: `2026-11-08` / Git: `2026-11-08` (`a4a35fe6`) | بوابة استقبال المهام قبل أي كود: فحص GitHub Issue #12 والـ PRs وتوثيق المهمة في `docs/plans/{frontend,backend}-review/TASKS.md`. يوقف العمل إذا كانت المهمة غير مشروحة بالكامل. |
| [.agents/rules/UI_SCREEN_STANDARDS.md](file:///F:/Sorour_Logistics/.agents/rules/UI_SCREEN_STANDARDS.md) | ملف: `2026-10-21` / Git: `2026-10-20` (`b5d300fa`) | إشارة مختصرة تحوّل معايير الواجهات إلى Skill `.agents/skills/ui-screen-standards/SKILL.md` مع ملخص سريع للأدوات الموحدة. |
| [.claude/settings.json](file:///F:/Sorour_Logistics/.claude/settings.json) و[.claude/rules/](file:///F:/Sorour_Logistics/.claude/rules) و[.claude/agents/](file:///F:/Sorour_Logistics/.claude/agents) | `settings.json`: `2026-10-17` (`028f5420`) / `rules/`: `2026-10-06..21` / `importflow-lead.md`: `2026-11-23` | ضبط وكيل `importflow-lead` وصلاحياته وخطافات Claude (`boot_gate`, `guard_bash`, `protect_files`, `session_context`, `smoke_import`). ملفات `rules/` تحقن قواعد خاصة عند لمس `modules/**` أو `frontend/**` أو ملفات الجمارك. |
| الـ worktrees الـ 19 تحت `F:\wt\*` | `2026-12-12` و`2026-12-13` (وقت إنشاء كل worktree) | جميع الـ worktrees المسجلة في `git worktree list` تحمل نسخ شجرة العمل من `AGENTS.md`, `CLAUDE.md`, `.antigravityrules`, `.agents/`, `.claude/`, `.githooks/`. لم يُعثر على ملفات قواعد منفصلة مضافة محلياً داخل `F:\wt\*`. |
| `.cursor/` و`.github/copilot-instructions.md` | **غير موجود** | تم التحقق عبر `Test-Path`: لا يوجد مجلد `.cursor/` ولا ملف `.github/copilot-instructions.md` (الموجود في `.github/` هو `CODEOWNERS` وملفات `workflows/` فقط). |

*(ملاحظة: توجد أيضاً ملفات workflows ومهارات تعليمية مساعدة في `.agents/workflows/{pre-pr-check,run-task}.md` و`.agents/skills/{task-kickoff,production-gate,ui-screen-standards,...}/SKILL.md`)*

---

### 2. القواعد المطلقة وبرومتات الدمج الصارم

تم البحث في `docs/` و`reports_archive/` و`history/` و`COORD/` و`F:\sorour_program\`.
- **برومت الدمج الصارم (المرحلة 4 من حزمة سابقة):** لم يُعثر على ملف يحمل نصاً حرفياً بعنوان "برومت الدمج الصارم (المرحلة 4)" في المستودع أو `F:\sorour_program\`. ما وُجد هو:
  1. تقارير الدمج المحلية الصارمة لـ Wave 1+2A وWave 2B: [main_merge_report.md](file:///F:/Sorour_Logistics/reports_archive/wave1-wave2a/main_merge_report.md) (`2026-12-13`) و[integration_wave2b.md](file:///F:/Sorour_Logistics/reports_archive/wave2/integration_wave2b.md) (`2026-12-13`) التي توثق مراحل الفحص (Phase 0..3: وسم مسبق، نسخ احتياطي للـ DB، `--no-ff`، تطابق diff، Alembic round-trip، 4-shard pytest + Flutter ومقارنة بالمرجع `5 pytest + 2 Flutter`).
  2. برومتات الدمج المحلي المتسلسلة في `F:\sorour_program\prompts\` (`12/8/2026`): [common.txt](file:///F:/sorour_program/prompts/common.txt), [lgate.txt](file:///F:/sorour_program/prompts/lgate.txt), [pr25local.txt](file:///F:/sorour_program/prompts/pr25local.txt), [lmerge-sw21.txt](file:///F:/sorour_program/prompts/lmerge-sw21.txt)..`lmerge-sw28.txt`, [master.txt](file:///F:/sorour_program/prompts/master.txt), [chain.txt](file:///F:/sorour_program/prompts/chain.txt), [amendments.txt](file:///F:/sorour_program/prompts/amendments.txt).
  3. برومتات الموجات القديمة في [parallel_execution_protocol.md](file:///F:/Sorour_Logistics/docs/plans/parallel_execution_protocol.md) و[subagent_task_queue.md](file:///F:/Sorour_Logistics/docs/plans/subagent_task_queue.md) (`2026-11-30`). *(كلمة "المرحلة 4" وردت في `integrated_release_plan_2026_11_30.md` و`REGISTER.md` و`swarm_task_list_2026_12_06.md` بمعنى الموجة D للوظائف والتقارير).*

**القواعد المتكررة المستخرجة من البرومتات والوثائق:**
1. **حظر تعديل التاريخ والدمج المباشر:** ممنوع `push` إلى `main` (أو `local/integration-w2`)، `force-push`، `merge`، `rebase`، `reset --hard`، `clean -f`، `stash` / `stash apply`، `gc`، وحذف الفروع أو الـ worktrees؛ الدمج فقط للمالك أو المنسق بتصريح `GO-LOCAL-MERGE` وعبر `--no-ff` على فرع مؤقت `tmp/merge-*` ثم `--ff-only`.
2. **عزل القاعدة الحية إلزامياً:** ممنوع فتح أو تعديل أو اختبار `sorour_logistics.db` (`-wal`/`-shm`)؛ تمرير `DATABASE_PATH` مؤقت عبر `run_safe.ps1` أو `%TEMP%` مع أخذ نسخة احتياطية خارجية قبل أي دمج أو تجربة ترقية.
3. **التشغيل المتسلسل للأحمال الثقيلة:** ممنوع تشغيل `pytest` و`flutter test` بالتوازي على الجهاز؛ كل فحص ثقيل أو push يمر واحداً بواحد تحت قفل `LOCKS/heavy.lock`، والدمج المحلي يتم بترتيب ثابت فرعاً بفرع مع تشغيل البوابة على كل خطوة.
4. **شروط البدء المسبقة (Preconditions):** قراءة `CHARTER.md` و`DECISIONS.md` و`CLAIMS/` و`LEDGER.md`، التحقق من سطور `GO-*` والاعتماديات في `LEDGER.md`، نظافة `git status`، والعمل داخل `F:\wt\<id>` مخصص.
5. **حدود الملكية والملفات المحمية:** الالتزام الصارم بـ `CLAIMS`؛ حظر لمس `.agents/rules/`, `.env`, `*.db`, `*.sqlite`, `version.json`, `DECISIONS.md`, `CLAIMS/`, وموجة F؛ عند الحاجة لملف مشترك (`system_messages`, `alembic`, `seed_rbac`, `main.py`, `settings.py`) يتوقف المنفذ ويسجّل طلباً.
6. **معايير الجودة والفحص الصارم:** RED خام قبل GREEN، منع تخفيف الاختبارات أو الحراس، `PASS`/`FAIL` فقط بلا `WARN`/`SKIP`/`N/A`، لا حسابات مالية في Flutter، أوراكل `Decimal` مستقل للماليات، ومراجعة مستقلة جديدة (`SW-29`) قبل الدمج.
7. **التقرير والتسجيل والتوقف الفوري:** تسجيل `START`/`PUSHED`/`PASS`/`END`/`CHAIN STOP` في `LEDGER.md`، كتابة التقرير بالمخرجات الخام وSHA الأساس والرأس والأعداد الحقيقية خارج المستودع (`F:\sorour_program\reports\`) أو في `reports_archive/`، والتوقف الفوري عند أي تعارض أو غموض أو ملف خارج النطاق.

---

### 3. الوثائق التنظيمية

| الوثيقة | آخر تعديل | ملخص (سطران) |
|---|---|---|
| [F:\sorour_program\COORD\DECISIONS.md](file:///F:/sorour_program/COORD/DECISIONS.md) | `2026-12-08 12:16` | سجل قرارات المالك المغلقة (`D1..D5`, `CONF-04`, تأجيل موجة F، حظر حسابات Flutter) والمعلقة وسطور `GO-*` التنفيذية (`GO-D4`, `GO-E4`, `GO-C2`, `GO-LOCAL-MERGE`). للقراءة فقط للجلسات. |
| [docs/plans/parallel_sessions_execution_plan_2026_12_06.md](file:///F:/Sorour_Logistics/docs/plans/parallel_sessions_execution_plan_2026_12_06.md) | ملف: `2026-12-11` / Git: `2026-12-10` (`b07608b5`) | خطة التشغيل المتوازي (نسخة 2) وموجات `W1..W5` وجرد الحالة حتى `2026-12-06`. **تنبيه:** القسم 3 يحتوي **18 بنداً** للدستور (وليس 15؛ البند رقم 15 فيه يخص قواعد Flutter). |
| [F:\sorour_program\COORD\CHARTER.md](file:///F:/sorour_program/COORD/CHARTER.md) | `2026-12-06 15:35` | النسخة التنفيذية لـ "دستور الجلسات المتوازية (نسخة 2) — 18 بنداً" الموزع على محاور السلامة (1–5) والتنسيق (6–10) والجودة (11–18)، ومطابق لقسم 3 في خطة `2026-12-06`. |
| [F:\sorour_program\REGISTER.md](file:///F:/sorour_program/REGISTER.md) | `2026-12-08 10:16` | السجل الموحد للمهام `T01..T80` ومصفوفة التعارضات `CONF-01..05` وقرارات المالك `OD-01..08` مع ملحق تحديث `SW-20` بتاريخ `2026-12-07`. |
| [docs/plans/subagent_task_queue.md](file:///F:/Sorour_Logistics/docs/plans/subagent_task_queue.md) | ملف: `2026-12-11` / Git: `2026-12-10` (`b07608b5`) | خريطة المسارات المتوازية للـ sub-agents من Wave A وB0/B1/B2 حتى الموجات C–G مع مصفوفة ملكية الملفات وقوالب البرومتات. |
| [docs/plans/swarm_task_list_2026_12_06.md](file:///F:/Sorour_Logistics/docs/plans/swarm_task_list_2026_12_06.md) | ملف: `2026-12-11` / Git: `2026-12-10` (`b07608b5`) | ميثاق المنسق بلا كود (`Zero-Code Coordinator`) وأدوار السرب وقائمة المهام `SW-00..SW-54` وهيكل التقرير النهائي للمنسق. |
| [docs/plans/integrated_release_plan_2026_11_30.md](file:///F:/Sorour_Logistics/docs/plans/integrated_release_plan_2026_11_30.md) | ملف: `2026-12-11` / Git: `2026-12-10` (`b07608b5`) | خطة الإصدار المتكاملة ذات الـ 9 مراحل (0 إلى 8) وسجل البداية `T01..T80` وقواعد العمل والمخاطر. تسبق قرارات `DECISIONS.md` اللاحقة بتأجيل الموجة F. |
| [docs/plans/parallel_execution_protocol.md](file:///F:/Sorour_Logistics/docs/plans/parallel_execution_protocol.md) | ملف: `2026-12-11` | النسخة الأولى من بروتوكول التشغيل المتوازي (`2026-11-30`) وتتضمن الأدوار وقواعد منع التعارض السبع وبرومتات المنسق والمنفذ والمراجع. |

---

### 4. أدوات التحقق الموجودة، Shards، والـ CI

| الأداة / الملف | آخر تعديل | الملخص والوظيفة |
|---|---|---|
| [scripts/ci/guardrails.py](file:///F:/Sorour_Logistics/scripts/ci/guardrails.py) | `2026-12-02 02:02` | حارس موحد بـ 4 أوامر (`pre-commit`, `pr-gate`, `pre-push`, `junit-summary`). في `pr-gate`: يفحص `history/*.md` append-only، `import main`، رأس Alembic واحد، قائمة `GUARD_TESTS` (13 ملفاً)، واختبارات الموديولات المعدلة. |
| [scripts/ci/pre_deploy_gate.py](file:///F:/Sorour_Logistics/scripts/ci/pre_deploy_gate.py) و`gate_checks/{backend,client}_checks.py`, `secrets.py` | `2026-11-27`..`2026-12-07` | بوابة الصفرية `R-04..R-06` (10 بنود `PASS/FAIL` فقط لـ `--target backend` و`--target client`). تتحقق من `.env`، `gitleaks v8.18.4`، `DEBUG=false`، Alembic round-trip و`drift --strict`، `pip-audit` + PyJWT TTL `[900,5400]`، **كامل `pytest tests/`** (تفشل على أي `skipped > 0`)، loopback/HTTPS، إخفاء الأسرار، `/health`، والنسخ الاحتياطي. |
| [scripts/check_schema_drift.py](file:///F:/Sorour_Logistics/scripts/check_schema_drift.py) | `2026-12-07 12:04` | مقارنة read-only بين `Base.metadata` وSQLite مع دعم `DATABASE_PATH` و`--strict` و`scripts/schema_drift_ignore.txt` والتحقق من عدم تعديل الهاش. |
| [scripts/ci/run_pip_audit.py](file:///F:/Sorour_Logistics/scripts/ci/run_pip_audit.py) | `2026-11-27 23:41` | مشغّل `pip-audit -r requirements.txt` مع استثناءات `.pip-audit-exceptions.json` والتحقق من صلاحية تواريخ انتهائها. |
| [scripts/release/run_release_tests.py](file:///F:/Sorour_Logistics/scripts/release/run_release_tests.py) | `2026-10-05 10:19` | بوابة اختبارات الإصدار المحلية: ترفض الشجرة المتسخة (خارج `.claude/`)، تشغل `pytest` كاملاً (بدون sharding)، ثم `flutter test -j 2 --timeout 120s --reporter json`، وتكتب `.release/tests_<sha>.json`. |
| [scripts/release/bundle_guard.py](file:///F:/Sorour_Logistics/scripts/release/bundle_guard.py) | `2026-10-05 10:19` | فحص حزمة التوزيع (`--iss`, `--dir`, `--zip`) لمنع شحن قواعد بيانات أو أسرار أو مجلدات `backups/`/`updates/` أو سكربتات تدميرية. |
| [scripts/release/{build,sign,verify}_manifest.py](file:///F:/Sorour_Logistics/scripts/release/build_manifest.py) | `2026-10-05` / `2026-11-27` | بناء وتوقيع والتحقق من manifest التحديث التلقائي (`Ed25519`). |
| [F:\sorour_program\prompts\local_gate.ps1](file:///F:/sorour_program/prompts/local_gate.ps1) | `2026-12-08 22:26` | سكربت خارجي (1064 سطراً) بمستويات `auto/fast/backend/frontend/full` يعمل عبر `run_safe.ps1 -Heavy` ويدعم الكاش حسب `tree_sha` و`schtasks`. **لا يستخدم 4 shards** لـ pytest ولا يقارن تلقائياً بمرجع `5 pytest + 2 Flutter`. |
| [tests/sharding.py](file:///F:/Sorour_Logistics/tests/sharding.py) و[tests/conftest.py](file:///F:/Sorour_Logistics/tests/conftest.py) | `2026-12-01 22:23` | **آلية الـ Shards:** `pytest_collection_modifyitems` تستدعي `apply_shard_filter` عند ضبط `IMPORTFLOW_PYTEST_SHARD_INDEX` و`IMPORTFLOW_PYTEST_SHARD_TOTAL`؛ ترتّب الاختبارات بـ `(file_path, collection_order)` وتوزعها بـ `rank % shard_total == shard_index`. |
| [pytest.ini](file:///F:/Sorour_Logistics/pytest.ini) | `2026-10-31 17:41` | `testpaths = tests`, `addopts = -ra -q`, `asyncio_default_fixture_loop_scope = function`. |
| [.github/workflows/pr_checks.yml](file:///F:/Sorour_Logistics/.github/workflows/pr_checks.yml) | `2026-12-01 12:00` | يكتشف التغييرات، ويشغّل `backend-gate` على **3 shards** (`pip-audit`, `gitleaks`, `pre_deploy_gate`, `guardrails pr-gate`) و`flutter-analyze` (`flutter analyze --fatal-infos --fatal-warnings` + اختبارات التطابق `system_message_catalog_parity_test.dart` و`enum_codes_parity_test.dart`). |
| [.github/workflows/full_tests.yml](file:///F:/Sorour_Logistics/.github/workflows/full_tests.yml) | `2026-12-11 21:02` | يعمل بالوسم `full-tests` أو يدوياً: `pytest -q -p no:cacheprovider --junitxml=...` و`flutter test -j 2 --timeout 120s`. |
| [.github/workflows/build_and_release.yml](file:///F:/Sorour_Logistics/.github/workflows/build_and_release.yml) | `2026-11-27 23:41` | بناء الإصدار على وسوم `v*`: `pip-audit` + `gitleaks` + `pre_deploy_gate --target backend` + `build_backend_exe.py` + `flutter build windows --release` + `bundle_guard` + `package_production.py --no-bump` + Inno Setup + `pre_deploy_gate --target client`. |
| أوامر Flutter المستخدمة | — | `flutter analyze --no-pub --fatal-infos --fatal-warnings`، `flutter test --no-pub -j 2 --timeout 120s` (بملف [frontend/dart_test.yaml](file:///F:/Sorour_Logistics/frontend/dart_test.yaml) الذي يتخطى وسم `perf` تلقائياً: `skip: "Machine-dependent..."`). |
| *(بقايا محذوفة)* `scripts/__pycache__/run_{pytest,backend}_chunks.cpython-312.pyc` | `2026-11-21` | ملفا `.pyc` فقط في الكاش لسكربتات تقسيم قديمة غير موجودة كمصدر `.py` حالياً. |

*(ملاحظة: لا يوجد `pyproject.toml` في الجذر).*

---

### 5. المرجع المقبول للفشل (`known_failures`)

- **في الكود والاختبارات:** **غير موجود.** لا يوجد ملف `known_failures.*` ولا قائمة مركزية للـ `xfail`.
  - في [tests/unit/test_phase03a_characterization.py](file:///F:/Sorour_Logistics/tests/unit/test_phase03a_characterization.py) وُجدت سابقاً علامات `xfail(strict=True)` أُزيلت جميعها في حزم D1/D2. الباقي في `tests/` هو `skipif` للنظام (Windows-only) و`importorskip("yaml")` فقط.
  - في Flutter: [frontend/dart_test.yaml](file:///F:/Sorour_Logistics/frontend/dart_test.yaml) يتخطى `test/perf/*` فقط (`~95` اختباراً).
- **أين توجد القائمة؟** في التقارير النصية فقط، ومع **تباين زمني بين نسختين**:
  1. **نسخة `2026-12-08` ([LOCAL_BASELINE.md](file:///F:/sorour_program/reports/LOCAL_BASELINE.md) على `4dd9e25c`):** `preexisting_failures = 0` (`pytest: 8058/8058`, `flutter: 2881/2881`).
  2. **نسخة `2026-12-13` (في [integration_wave1_wave2a.md](file:///F:/Sorour_Logistics/reports_archive/wave1-wave2a/integration_wave1_wave2a.md) و[main_merge_report.md](file:///F:/Sorour_Logistics/reports_archive/wave1-wave2a/main_merge_report.md) على `00582dca` و[integration_wave2b.md](file:///F:/Sorour_Logistics/reports_archive/wave2/integration_wave2b.md) على `dad7d254`):** قائمة مطابقة من **`5 pytest + 2 Flutter`**:
     - **Python (5):**
       1. `tests/unit/test_db_safety_frozen_paths.py::test_runtime_paths_resolve_under_exe_dir`
       2. `tests/unit/test_db_safety_frozen_paths.py::test_frozen_settings_env_lives_next_to_exe_and_secret_persists`
       3. `tests/unit/test_db_safety_frozen_paths.py::test_frozen_settings_keeps_existing_env_values`
       4. `tests/unit/test_coo_multi_origin.py::test_china_ccpit_coo_box_6_and_7_formatting_and_english_words`
       5. `tests/unit/test_db_safety_secrets.py::test_backup_guard_startup_import_settings_fails_closed_subprocess`
     - **Flutter (2):**
       1. `test/dynamic_report_templates_test.dart`: `SCAS and ECO specific column getters return localized text matching specifications`
       2. `test/features/freight_quotations/freight_quotations_comparison_table_test.dart`: `FreightQuotationsComparisonTable renders quotes and award action`
     - *(ملاحظة: `test/auth_token_refresh_test.dart` كان يظهر كـ flake متقطع عند التوازي في تقرير W1+W2A وأُصلح في فرع `fix/auth-token-refresh-test-stability` ضمن `integration/wave2b`).*

---

### 6. Git Hooks والحراسة المحلية

| العنصر | آخر تعديل | الحالة والوظيفة |
|---|---|---|
| `git config --get core.hooksPath` | — | مضبوط في المستودع على `.githooks` (وينطبق على الـ worktrees المشتركة في `.git/config`). |
| [.githooks/pre-commit](file:///F:/Sorour_Logistics/.githooks/pre-commit) | `2026-10-06 12:17` | يستدعي `.venv/Scripts/python.exe` على `scripts/ci/guardrails.py pre-commit`: يمنع `.env*`, `*.db*`, المفاتيح الخاصة، `version.json`, `package_production.py`، تعديل سطور قديمة في `history/*.md`، واستيراد وحدات Python مكسورة. |
| [.githooks/pre-push](file:///F:/Sorour_Logistics/.githooks/pre-push) | `2026-10-06 12:17` | يستدعي `scripts/ci/guardrails.py pre-push`: يشغّل `pr-gate` عند دفع الفروع (يتخطى الوسوم وحذف الفروع). **لا يمنع الدفع المباشر لـ `main` صراحةً في الكود** إلا إذا فشل `pr-gate` (والفشل لا يمنع إن كان `main` نظيفاً ومطابقاً لـ `origin/main`). |
| `.git/hooks/*.sample` | `2026-08-07` | نماذج git الافتراضية فقط (غير فعّالة لأن `core.hooksPath = .githooks`). |
| `.pre-commit-config.yaml` / `.husky/` | **غير موجود** | تم التحقق بـ `Test-Path`: غير موجودين. |
| خطافات Claude (`.claude/hooks/*.py`) | `2026-10-05..17` | `guard_bash.py`, `protect_files.py`, `smoke_import.py`, `boot_gate.py`, `session_context.py` — تعمل لـ Claude Code فقط ولا تحمي الوكلاء الآخرين أو git CLI المباشر. |

---

### 7. اختبارات الحراسة (Architectural, Security & Contract Guards)

#### أ. اختبارات Backend (`tests/unit/`)
- **في `GUARD_TESTS` داخل `scripts/ci/guardrails.py` (13 ملفاً يشغّلها `pr-gate` معاً):**
  1. [test_route_auth_coverage.py](file:///F:/Sorour_Logistics/tests/unit/test_route_auth_coverage.py) — يضمن وجود auth dependency و`401` على كل مسار غير مدرج في `PUBLIC_ROUTES`.
  2. [test_router_auth_tightening.py](file:///F:/Sorour_Logistics/tests/unit/test_router_auth_tightening.py) — يتحقق من الصلاحيات و`get_current_user` على مستوى الـ routers وعدم الوثوق بهيدر `X-User-Name`.
  3. [test_auth_privilege_escalation.py](file:///F:/Sorour_Logistics/tests/unit/test_auth_privilege_escalation.py) — يمنع تصعيد الصلاحيات إلى ADMIN من غير admin.
  4. [test_permission_codes_in_catalog.py](file:///F:/Sorour_Logistics/tests/unit/test_permission_codes_in_catalog.py) — يطابق كل رمز في `require_permission(...)` مع `PERMISSIONS_CATALOG` في `seed_rbac.py`.
  5. [test_system_messages_catalog.py](file:///F:/Sorour_Logistics/tests/unit/test_system_messages_catalog.py) — يطابق `docs/system_message_codes.json` مع `system_messages.py` ويمنع العربية في القوالب الإنجليزية.
  6. [test_migration_linter.py](file:///F:/Sorour_Logistics/tests/unit/test_migration_linter.py) — يفحص ملفات `alembic/versions/` ضد عمليات التدمير (`DROP_TABLE`, `DROP_COLUMN`).
  7. [test_migration_system_message_codes.py](file:///F:/Sorour_Logistics/tests/unit/test_migration_system_message_codes.py) — يفحص ترقية `stage_notes` (رغم اسمه).
  8. [test_check_schema_drift.py](file:///F:/Sorour_Logistics/tests/unit/test_check_schema_drift.py) — اختبارات أداة `check_schema_drift.py`.
  9. [test_guardrails.py](file:///F:/Sorour_Logistics/tests/unit/test_guardrails.py) — اختبارات وحدة لـ `scripts/ci/guardrails.py`.
  10. [test_pre_deploy_gate.py](file:///F:/Sorour_Logistics/tests/unit/test_pre_deploy_gate.py) — اختبارات وحدة لبوابة `pre_deploy_gate.py`.
  11. [test_async_route_unblocking.py](file:///F:/Sorour_Logistics/tests/unit/test_async_route_unblocking.py) — حارس عدم حجب event loop في مسارات `async`.
  12. `tests/unit/test_async_unblocking.py` — فحص عدم التجميد في المعالجات المتزامنة/غير المتزامنة.
  13. [test_review_wave_codes.py](file:///F:/Sorour_Logistics/tests/unit/test_review_wave_codes.py) — فحص AST لكل أكواد الرسائل المرفوعة في `modules/` ومطابقتها بالكتالوج ومعاملاتها.

- **حراس آخرون مهمون في `tests/unit/` غير مدرجين في `GUARD_TESTS` (لا تشغّلهم `pr-gate` تلقائياً):**
  - [test_naming_freeze_guard.py](file:///F:/Sorour_Logistics/tests/unit/test_naming_freeze_guard.py) — تجميد الـ 6 مراحل والـ 25 خطوة أمام `docs/frozen_reference_2_5_1.json`.
  - [test_no_arabic_in_stored_writes.py](file:///F:/Sorour_Logistics/tests/unit/test_no_arabic_in_stored_writes.py) — ratchet AST ضد تسرب العربية في كتابات DB مع `tests/unit/fixtures/arabic_stored_writes_baseline.json`.
  - [test_w15_rbac_gaps.py](file:///F:/Sorour_Logistics/tests/unit/test_w15_rbac_gaps.py) — مصفوفة الصلاحيات للـ 6 routers المغلقة (`41` مساراً).
  - [test_rbac_permissions.py](file:///F:/Sorour_Logistics/tests/unit/test_rbac_permissions.py) — محرك صلاحيات RBAC الفعلي.
  - [test_route_shadowing.py](file:///F:/Sorour_Logistics/tests/unit/test_route_shadowing.py) — منع حجب المسارات الثابتة خلف مسارات `{id}`.
  - [test_schema_drift_ignore_guard.py](file:///F:/Sorour_Logistics/tests/unit/test_schema_drift_ignore_guard.py) — منع بقاء استثناءات قديمة في `schema_drift_ignore.txt`.
  - [test_enum_codes.py](file:///F:/Sorour_Logistics/tests/unit/test_enum_codes.py) — توحيد رموز الحالات (Tier-3 English constants).
  - [test_bundle_guard.py](file:///F:/Sorour_Logistics/tests/unit/test_bundle_guard.py) و`test_installer_safety.py` — أمان الحزم والمثبت.
  - [test_secrets_scan.py](file:///F:/Sorour_Logistics/tests/unit/test_secrets_scan.py)، `test_secrets_and_crypto.py`، `test_gate_secrets.py`.
  - `test_db_safety_*.py` (8 ملفات: `frozen_paths`, `hardening`, `master_data`, `production_sync`, `retention`, `scripts`, `secrets`, `startup`).
  - `test_audit_softdelete_columns.py`، `test_audit_trail_actor.py`، `test_zero_auto_fetch_guards.py`، `test_financial_approval_guards.py`، `test_lifecycle_board_guards.py`، `test_module_docs_writer_guards.py`.

#### ب. اختبارات حراسة Flutter (`frontend/test/`)
- [rtl_directional_guard_test.dart](file:///F:/Sorour_Logistics/frontend/test/rtl_directional_guard_test.dart) (ratchet مع `rtl_directional_baseline.json`).
- [naming_freeze_guard_test.dart](file:///F:/Sorour_Logistics/frontend/test/naming_freeze_guard_test.dart) (تجميد 2.5.1 في الواجهة).
- [system_message_catalog_parity_test.dart](file:///F:/Sorour_Logistics/frontend/test/system_message_catalog_parity_test.dart) و`enum_codes_parity_test.dart` (تطابق JSON مع Dart).
- [strict_ui_standards_compliance_test.dart](file:///F:/Sorour_Logistics/frontend/test/core/strict_ui_standards_compliance_test.dart) (حظر `DropdownButtonFormField`, `Clipboard.setData` في `features/`, وبعض أنماط التكديس في `app_localizations_ar.dart`).
- `unsaved_changes_guard_test.dart`, `dirty_form_and_navigation_guard_test.dart`, `coo_export_guard_test.dart`, `payment_pathway_guard_test.dart`.

**هل يوجد ملف واحد يسردهم كلهم أو أمر موحد يشغلهم؟**
- **جزئياً فقط:** `scripts/ci/guardrails.py` (`GUARD_TESTS`) يغطي 13 حارساً للباك إند فقط، و`pr_checks.yml` يشغل 2 parity test في Flutter فقط؛ لا يوجد أمر موحد يجمع كل الحراس الأمنيين والمعماريين (بما فيها `test_w15_rbac_gaps`, `test_naming_freeze_guard`, `test_no_arabic_in_stored_writes`, `test_route_shadowing`, وحراس Flutter الأربعة).

---

### 8. ملفات الحالة والتتبع والمقارنة مع `git`

- لا يوجد ملف `STATUS.md` في المستودع.
- الملف المرجعي المسجَّل هو [F:\sorour_program\REGISTER.md](file:///F:/sorour_program/REGISTER.md) (آخر تعديل `2026-12-08 10:16`)، وبجانبه وثيقة نقطية مؤرخة في المستودع هي [docs/branch-status-2026-12-11.md](file:///F:/Sorour_Logistics/docs/branch-status-2026-12-11.md) (`2026-12-11`).
- **مقارنة 6 مهام بين `REGISTER.md` والواقع الفعلي في `git` على `main` (`b5fc8e47`):**

| المهمة في `REGISTER.md` | الحالة المكتوبة في `REGISTER.md` | الحالة الفعلية في `git log` / `git branch` | الفجوة |
|---|---|---|---|
| **T21** (حماية حالة ACID) | `غير مدمج` (سطر 100) | مدمجة بالفعل في `main` (حتى `subagent_task_queue.md` سطر 201 نص على أنها مدمجة مسبقاً) | متأخرة (مسجلة غير مدمجة) |
| **T22 / T23** (إفراج الجمارك والتعريفة) | `غير مدمج` (سطران 102–103) | مدمجة في `main` عبر PR `#8` (`211466f2`) من `feat/b2-l3-clearance-tariff-guards` (`e6b4dcc8`) ومؤرشفة في `2026-12-11` | متأخرة (مدمجة فعلياً) |
| **T24** (تدقيق `created_by`/`updated_by`) | `غير مدمج` (سطر 104) | مدمجة في `main` عبر PR `#4` (`1f9e3763`) من `test/b2-l4-financial-audit-verify` (`5596f313`) ومؤرشفة في `2026-12-11` | متأخرة (مدمجة فعلياً) |
| **T30 / T31** (GOEIC والقفل المتفائل) | في جدول Wave C القادمة (السطران 115–116) | مدمجة بالكامل في `main` (`ed319627`, `1884b1ee`, `6b4ca036`, `bfd84243`, `f7d6dab3`, `d5e94d73`) | متأخرة (مدمجة فعلياً) |
| **T42 / T49** (EUR.1 وUN/LOCODE) | في جدول Wave D القادمة (السطران 126، 133) | مدمجة في `main` عبر PR `#11` (`82066e12`) من `feat/d4-eur1-unlocode` (`5fc0eecd`) ومؤرشفة في `2026-12-11` | متأخرة (مدمجة فعلياً) |
| **Wave 1 + Wave 2A (`W1.1..W1.5`, `W2.1`, `W2.2`, `W2.6`, `W2.7`) + Wave 2B** | غير موجودة أصلاً في `REGISTER.md` | Wave 1 + 2A مدمجة في `main` عند `00582dca` (`2026-12-13`)؛ Wave 2B مجمّعة في `integration/wave2b` (`dad7d254`) وموقوفة قبل الدمج | غائبة كلياً عن `REGISTER.md` |

النتيجة: **`REGISTER.md` لم يعد مصدر الحقيقة الفعلي**، وهو متأخر بعدة موجات كاملة عن `git`.

---

## ثانياً: تحليل الفجوات والتضاربات والتكرارات

### جدول تحليل الفجوات

| # | البند المطلوب | الحالة | الدليل |
|---|---|---|---|
| 1 | ملف قواعد واحد مرجعي للوكلاء يتقرأ تلقائياً (بدل تكرار القواعد في كل برومت) | **موجود جزئياً (متضارب/مفتّت)** | يوجد `AGENTS.md` (فهرس) و`CLAUDE.md` (لا يضمّن `.agents/rules.md`) و`.antigravityrules` و`.agents/rules.md` (606 أسطر) و7 ملفات داخل `.agents/rules/` + 3 ملفات في `.claude/rules/`. وبسبب التشتت، لا تزال برومتات `F:\sorour_program\prompts\` تعيد لصق القواعد يدوياً. |
| 2 | سكريبت تحقق واحد يشغّل الحراس + pytest بالـ shards + flutter analyze + flutter test (بدون perf) ويقارن بالمرجع المقبول ويطبع "مطابق" أو "زيادة" | **موجود جزئياً** | `local_gate.ps1` (في `F:\sorour_program\prompts\`) يشغّل اغلب الفحوص لكنه: (1) خارج المستودع، (2) يشغّل `pytest` بدون sharding (أو `pre_deploy_gate` الذي يفشل على أي skip)، (3) لا يشغّل كل الحراس المستقلين غير المدرجين في `GUARD_TESTS`، (4) **لا** يقارن بملف `known_failures` ولا يطبع "مطابق / زيادة". أما `run_release_tests.py` فلا يشغّل sharding ولا يقارن بفشل مقبول. |
| 3 | ملف مرجع الفشل المسبق (`known_failures`) كمصدر واحد | **مفقود** | قائمة `(5 pytest + 2 Flutter)` مبعثرة نصياً في `reports_archive/wave1-wave2a/{main_merge_report,integration_wave1_wave2a}.md` و`reports_archive/wave2/integration_wave2b.md`، ولا يوجد ملف JSON/YAML معتمد في الكود أو `tests/` يعتمدها مرجعاً. |
| 4 | شرط "ممنوع تشغيل موازٍ" أثناء التشغيل الشامل: هل يُطبَّق بقفل أم بالنص؟ | **موجود جزئياً (خارج المستودع فقط)** | داخل المستودع (`run_release_tests.py`, `guardrails.py`, `AI_WORKFLOW.md`) هو **بالنص فقط** دون أي lock. خارج المستودع ينفّذه `F:\sorour_program\COORD\run_safe.ps1 -Heavy` بقفل ذري فعلي (`LOCKS/heavy.lock` مع مهلة 3 ساعات)، لكنه لا يمنع وكيلاً يعمل مباشرة داخل `F:\Sorour_Logistics` دون المرور بـ `run_safe.ps1`. |
| 5 | ملف حالة واحد متزامن مع `git` | **مفقود** | لا يوجد `STATUS.md`؛ و`F:\sorour_program\REGISTER.md` متوقف عند `2026-12-08` ويصنف مهاماً مدمجة فعلياً (T21–T24, T30–T31, T42/T49) على أنها غير مدمجة، كما يغيب عنه مسار W1/W2A/W2B. |
| 6 | hook محلي يشغّل الحراس السريعة (أو يمنع push) | **موجود جزئياً** | `.githooks/pre-commit` و`.githooks/pre-push` موجودان و`core.hooksPath = .githooks` مفعل، لكن: (1) لا يحظر `pre-push` الدفع المباشر لـ `main` إذا كانت البوابة خضراء، (2) `pr-gate` يغطي 13 حارساً فقط ويترك `test_naming_freeze_guard`, `test_no_arabic_in_stored_writes`, `test_w15_rbac_gaps`, وحراس Flutter خارج التغطية الإلزامية في كل دفع. |
| 7 | ratchet guard للألوان الصلبة والإيموجي (عدّاد خط أساس يفشل لو زاد) | **مفقود** | النمط التقني موجود فعلاً في المشروع عبر `rtl_directional_guard_test.dart` (`rtl_directional_baseline.json`) و`test_no_arabic_in_stored_writes.py` (`arabic_stored_writes_baseline.json`)، و`strict_ui_standards_compliance_test.dart` يفحص بعض أدوات UI فقط، لكن **لا يوجد أي ratchet أو test للألوان الصلبة (`Colors.*`/`Color(0x...)`) أو للإيموجي**. |
| 8 | حارس لقواعد "ملفات مشتركة بتتعارض" (كتالوج الرسائل، RBAC، `app_theme.dart`، `app_localizations`) | **مفقود (أو نصي فقط)** | التناسق يُفحص بعد التعديل (`test_system_messages_catalog.py`, `test_permission_codes_in_catalog.py`, parity tests) و`guardrails.py` يطبع تنبيهاً في `PROTECTED_PREFIXES`، لكن منع تعديل هذه الملفات المشتركة أثناء العمل المتوازي يتم يدوياً عبر `CLAIMS/` أو `review-shared-needs.md` دون فحص برمجي آلي قبل الدمج. |

---

### التضاربات المكتشفة (وثيقتان أو برومتان لنفس الموضوع)

1. **حد أسطر ملفات Dart:**
   - `.agents/rules.md` (سطر 147): "Split screens > ~350 lines".
   - `.agents/rules.md` (سطر 369) + `CHARTER.md` (بند 15) + `task-kickoff/SKILL.md`: حد أقصى **400 سطر** والتفكيك عند **350 سطراً**.
   - `.agents/rules/AI_WORKFLOW.md` (سطر 161): "Split screens > ~1,500 lines into `widgets/`".
2. **قيم ألوان `AppTheme`:**
   - `.agents/rules.md` (أسطر 433–437): `cobalt = #1E3A8A/#2563EB`، `emerald = #059669`، `crimson = #DC2626`، `orange = #D97706`، `charcoal = #1E293B`.
   - `.agents/rules/CORE_RULES.md` (أسطر 83–88): `cobalt = #3498DB`، `emerald = #27AE60`، `crimson = #C0392B`، `orange = #E67E22`، `charcoal = #2C3E50`.
3. **معاملة الاختبارات المتخطاة (`skipped`) في البوابات:**
   - `scripts/ci/gate_checks/backend_checks.py` (أسطر 813–827): أي `skipped > 0` في `pytest` يفشل `pre_deploy_gate` فوراً (`Zero-tolerance rule violation`).
   - `scripts/release/run_release_tests.py` (سطر 15) و`local_gate.ps1`: `Skipped tests are fine` ولا تفشل البوابة على skipped.
4. **بوابة استقبال المهام (`TASK_INTAKE.md`) مقابل مسار التوازي في ديسمبر:**
   - `TASK_INTAKE.md` + `.antigravityrules`: يجب البحث عن المهمة في `docs/plans/{frontend,backend}-review/TASKS.md` وفحص GitHub Issue #12، وإلا توقف ولا تكتب كوداً.
   - `parallel_sessions_execution_plan_2026_12_06.md` + `prompts/chain.txt`: المرجع هو `REGISTER.md` + `DECISIONS.md` + `CLAIMS/` دون المرور بـ `TASKS.md` أو GitHub (بسبب توقف الفوترة و`GO-LOCAL-MERGE`).
5. **قاعدة التطوير على `sorour_logistics.db`:**
   - `docs/DEV_WORKFLOW.md` (سطر 21, 36): في Track 1 يشغل المطور `python main.py` متصلاً مباشرة بـ `sorour_logistics.db` الحقيقية بعد backup.
   - `.agents/rules/GUARDRAILS.md` (سطر 12) + `.agents/rules.md` (سطر 42) + `CHARTER.md` (بند 1): يُحظر تشغيل التطبيق أو أي سكريبت على `sorour_logistics.db` دائماً؛ يجب `DATABASE_PATH` مؤقت.
6. **تسمية الـ Remote المرجعي:**
   - `.agents/rules/GUARDRAILS.md` (سطر 56): يذكر أن `AI_WORKFLOW.md` يسمي الـ remote `company`.
   - `.agents/rules/AI_WORKFLOW.md` (سطر 27): حُدّث ليكون `origin` فقط (بينما `guardrails.py` سطر 113 ما زال يدعم البحث عن `company` أو `origin`).
7. **إلزامية حذف الـ worktree بعد الدمج:**
   - `.agents/rules.md` (سطر 100): إزالة الـ worktree وحذف الفرع فوراً بعد الدمج إلزامي في نفس الجلسة.
   - `parallel_execution_protocol.md` (سطر 96) + `CHARTER.md` (بند 3): ممنوع `git worktree remove` و`git branch -D` و`git worktree prune` على الجلسات.

---

### التكرارات المرصودة (نفس القاعدة بنصوص مختلفة)

- **حظر أوامر Git المدمرة ولمس `sorour_logistics.db` والملفات المحمية:** مكررة في 7+ أماكن (`GUARDRAILS.md`, `AI_WORKFLOW.md`, `.agents/rules.md`, `.antigravityrules`, `CLAUDE.md`, `CHARTER.md`, `common.txt`, وكل ملف `prompts/sw*.txt` و`lmerge-*.txt`).
- **فصل اللغة ومنع التكديس والنسخ النظيف و`SelectionArea`:** مكررة بين `.agents/rules.md` (مرتين: قسم 3 وقسم 5)، `CORE_RULES.md`، `.claude/rules/flutter.md`، `task-kickoff/SKILL.md`، و`CHARTER.md` بند 15.
- **قواعد الجمارك (CIF, VAT Base, عدم اختراع قيم) ومبدأ Soft Delete و6 ملفات للـ Module:** مكررة بين `.agents/rules.md`، `CORE_RULES.md`، `DOMAIN_RULES.md`، `.claude/rules/{backend,customs-domain}.md`، و`CHARTER.md` بند 14.

---

### القواعد القديمة المتعارضة مع قرارات الإصدار الحالي

1. **الموجة F (ثيم v2 وتنظيف الألوان القديمة):** ما زالت مرسومة كمرحلة تالية ضمن `integrated_release_plan_2026_11_30.md`، `subagent_task_queue.md` (`T60..T63`)، و`REGISTER.md` (توصي بالانتقال الكامل)، بينما قرار المالك الصريح في `DECISIONS.md` (`2026-12-07`) و`parallel_sessions_execution_plan_2026_12_06.md` و`common.txt` جمّدها: **"موجة F مؤجلة لإصدار لاحق. ممنوع لمس أي من مهامها أو `core/widgets` القديمة"**.
2. **سكريبت التغليف المعتمد مقابل السكربتات القديمة:** المعتمد حالياً في `DEV_WORKFLOW.md` و`build_and_release.yml` هو `package_production.py` + `installer/importflow_setup.iss` + `bundle_guard.py`. لكن:
   - يوجد [scripts/package_clean_production_build.py](file:///F:/Sorour_Logistics/scripts/package_clean_production_build.py) الذي ينسخ `sorour_logistics.db` مباشرة في `dist/` (ممنوع كلياً وفق `bundle_guard.py` ومرصود في `packaging_runtime_files_audit.md`) كما يغفل `version.json` و`incoterms_data.json`.
   - يوجد [scripts/publish_release.py](file:///F:/Sorour_Logistics/scripts/publish_release.py) المتقادم (التحديثات انتقلت إلى `publish_update.yml` وHostinger وفق `docs/UPDATE_DISTRIBUTION_RUNBOOK.md`).
   - `.claude/hooks/guard_bash.py` و`GUARDRAILS.md` يحظران على الوكلاء تشغيل `package_production.py` في Track 1، وهو حظر سليم للوكلاء لكنه مكتوب بصيغة مطلقة في `CLAUDE.md` دون استثناء بوابة `build_and_release.yml` المذكورة في `DEV_WORKFLOW.md`.
3. **عمر رمز الوصول (`access_token`) 199 دقيقة:** لا يزال مذكوراً كهدف تنفيذي في `REGISTER.md` (`T20`), `subagent_task_queue.md` (`L1`), و`integrated_release_plan_2026_11_30.md`، بينما أُلغي هذا النص وحُسم في `core-engineering-rules.md` (`R-01`: الحد الأقصى **90 دقيقة = 5400s**) وفي `DECISIONS.md` سطر 12، وأصبح مفروضاً برمجياً في `backend_checks.py:666`.
4. **أرقام الهجرات الثابتة في الخطط القديمة:** `subagent_task_queue.md` يذكر `f9a1b2c3d4e5` كأمر مستقبلي لـ C2 بينما تم دمجه مسبقاً وأصبح الآن سلفاً لسلسلة `c7e2f8a1b3d9` ثم `d8f3a1b2c4e5`؛ كما تذكر `pre_deploy_gate_decisions.md` و`core-engineering-rules.md` وضع `sorour_logistics.db` عند `31d07e809725` رغم تجاوز المخطط عدة مراجعات بعدها.
5. **أدوات الفحص في `production-gate/SKILL.md`:** ما زال يشير إلى `flake8` و`mypy` و`/docs -> 200` كشروط قبول في Stage 1/2/5، بينما فعلياً `backend_checks.py:314` يشترط `ENABLE_API_DOCS=false` في الإنتاج (أي `/docs` مغلق، عكس `production-gate/SKILL.md`!) و`pr_checks.yml` لا يشغل `flake8` أو `mypy`.

---

## ثالثاً: المقترحات (مسودات داخل التقرير فقط — غير مطبّقة)

### 1. هيكل مقترح لملف القواعد المرجعي (`AGENTS.md` كـ Single Entrypoint)

يوصى بأن يصبح `AGENTS.md` في الجذر هو **الملف المرجعي الوحيد المختصر** الذي تقرأه كل الأدوات (ويُستدعى بـ `@AGENTS.md` من `CLAUDE.md` وبإشارة سطر واحد من `.antigravityrules`)، بحيث تُحذف النصوص المكررة من `.agents/rules.md` والملفات القديمة ويُشار منها فقط إلى هذا المرجع:

- **القسم 1 — الهوية واللغة والـ Stack:** التواصل بالعربية المصرية، الكود/DB/API بالإنجليزية، لا تكديس ثنائي اللغة، Stack ثابت (`Python 3.12 / FastAPI / SQLite` و`Flutter 3.x / Riverpod / Windows Desktop`).
- **القسم 2 — القواعد المطلقة (Never / Ask First):**
  - حظر `push` لـ `main`، `force-push`، `reset --hard`، `clean -f`، `stash`، `rebase`، وحذف فروع/worktrees بدون إذن.
  - حظر لمس `sorour_logistics.db` (`-wal`/`-shm`)، `.env`، `version.json`، `package_production.py`، `scripts/ci/`، `.githooks/`، و`history/*.md` (append-only).
  - إلزام `DATABASE_PATH` مؤقت لكل اختبار/تشغيل وتطبيق `run_safe.ps1` / القفل للأحمال الثقيلة.
  - طلب موافقة المالك قبل لمس: حسابات الأموال والجمارك، `modules/auth/`، السجلات المشتركة (`system_messages`, `seed_rbac`, `app_theme`, `app_localizations`)، `main.py`, `settings.py`, `alembic/`، والموجة F (مجمّدة).
- **القسم 3 — قواعد الهندسة المختصرة (Backend & Flutter & Domain):**
  - Backend: `Router -> Service -> Repository` (6 ملفات)، `require_permission` على كل مسار، `Decimal` + `ROUND_HALF_UP`، عدم اختراع قيم، Soft Delete، وAlembic رأس واحد خطي مع `server_default`/backfill وround-trip.
  - Flutter: لا حسابات مالية في Flutter، مصدر واحد للويدجت (`core/widgets/widgets.dart`)، `AppTheme` فقط، `EdgeInsetsDirectional`، `context.l10n`، `SelectionArea`، `CopyHelper`، `ref.invalidate(...)`، وحسم رقم الحد الأقصى للأسطر (توحيده إلى 400 / تفكيك عند 350).
  - Domain & Security: معادلات CIF / VAT Base، التحقق من `R-01..R-06` (`TTL <= 5400s`, PyJWT HS256).
- **القسم 4 — بروتوكول التحقق والانتهاء (Done Criteria):**
  - RED ثم GREEN، تشغيل سكريبت التحقق الموحد، عدم إضعاف أي اختبار/حارس، مطابقة المرجع المقبول (`known_failures`) بلا أي زيادة، وتحديث السجل (`STATUS.md` / `history/`).
- **ما يُحذف من البرومتات بعد اعتماد هذا الملف:**
  - تُزال من برومتات المهام والدمج (`common.txt`, `sw*.txt`, `lmerge-*.txt`, `rev-*.txt`) كل الفقرات المكررة الخاصة بأوامر Git المحظورة، وقواعد `sorour_logistics.db`، وقواعد Flutter/Decimal/Alembic العامة، وقائمة الملفات المحمية الثابتة.
  - يقتصر كل برومت مهمة على **5 أسطر متغيرة فقط:** `Task-ID & Branch/Worktree`، `Base SHA`، `Allowed Files (CLAIMS)`، `Task Acceptance Criteria`، و`Preconditions / GO-*`.

---

### 2. مواصفات سكريبت التحقق الموحد (مقترح: `scripts/ci/verify_all.py`)

**المدخلات (CLI Arguments):**
- `--mode {fast,backend,frontend,full}` (الافتراضي `full`)
- `--shards N` (الافتراضي `4` لتطابق التحقق المحلي المعتمد، و`1` لتعطيل التجزئة)
- `--known-failures PATH` (الافتراضي `scripts/ci/known_failures.json`)
- `--base REF` (الافتراضي `origin/main` لفحص `pr-gate`)
- `--include-release-gate` (اختياري لتشغيل `pre_deploy_gate.py --target backend --strict` بشرط استثناء الاختبارات المرجعية أو تشغيله منفصلاً)
- `--json PATH` (تصدير تقرير آلي)

**آلية منع التشغيل الموازي (Concurrency Lock):**
- في بداية التنفيذ، يكتسب السكريبت قفل ملف ذري (`%TEMP%\importflow_verify.lock` أو `F:\sorour_program\COORD\LOCKS\heavy.lock` إن وُجد مع متغير بيئة اختياري) يكتب فيه `PID` + `worktree` + `timestamp`.
- إذا كان القفل مشغولاً بعملية حية (التحقق عبر PID في Windows) ولم تتجاوز مهلة الـ 3 ساعات، يخرج فوراً أو ينتظر بحسب علم `--wait`؛ وإن كان الـ PID ميتاً يُسجَّل تحذيراً ولا يبدأ دون تنظيف صريح.

**خطوات التنفيذ بالترتيب الصارم (تسلسلي 100% — ممنوع تزامن pytest وflutter):**
1. **إعداد بيئة معزولة:** إنشاء مجلد مؤقت في `%TEMP%\verify_<uuid>` وضبط `DATABASE_PATH` و`DATABASE_URL` وتمرير `SECRET_KEY` تجريبي و`ALLOW_DEV_AUTH_BYPASS=false` (التحقق الساكن من أن المسار ليس داخل `F:\Sorour_Logistics\` أو `F:\wt\`).
2. **فحص Git والـ Schema السريع:**
   - `import main` (boot check)
   - `alembic heads` (التأكد من رأس واحد فقط)
   - `python scripts/check_schema_drift.py --strict` (على نسخة قاعدة مهداة بالرأس)
3. **تشغيل كافة الحراس المعمارية والأمنية (All Guards Suite):**
   - Backend guards: قائمة `GUARD_TESTS` الـ 13 + الحراس الإضافيين (`test_naming_freeze_guard.py`, `test_no_arabic_in_stored_writes.py`, `test_w15_rbac_gaps.py`, `test_rbac_permissions.py`, `test_route_shadowing.py`, `test_schema_drift_ignore_guard.py`, `test_enum_codes.py`, `test_secrets_scan.py`).
   - Flutter guards (في وضع `frontend`/`full`): `rtl_directional_guard_test.dart`, `naming_freeze_guard_test.dart`, `system_message_catalog_parity_test.dart`, `enum_codes_parity_test.dart`, `strict_ui_standards_compliance_test.dart`.
4. **اختبارات Backend بـ `pytest` على 4 shards متسلسلة** (`IMPORTFLOW_PYTEST_SHARD_TOTAL=4`, `INDEX=0..3` مع `--junitxml` لكل shard وبدون كاش) وتجميع كل أسماء الاختبارات الفاشلة.
5. **فحص وتحقق Flutter (بعد انتهاء pytest تماماً):**
   - `flutter analyze --no-pub --fatal-infos --fatal-warnings`
   - `flutter test --no-pub -j 2 --timeout 120s --reporter json` (يستبعد `test/perf` تلقائياً عبر `dart_test.yaml`) وتجميع كل أسماء الاختبارات الفاشلة.
6. **المقارنة مع `known_failures.json`:**
   - تقسيم الفشل الفعلي إلى: `expected_known` (موجود في المرجع)، `unexpected_new` (فشل غير موجود في المرجع)، و`fixed_known` (فشل مرجعي نجح الآن).

**صيغة الطباعة وكود الخروج:**
- يطبع جدولاً موحداً لكل مرحلة (Guards, Pytest Shards 0..3, Flutter Analyze, Flutter Test) بأعداد `Total / Passed / Failed / Skipped / Duration`.
- يطبع قسم **`Baseline Comparison`** بحكم قطعي:
  - **`مطابق (MATCH)`**: إذا كانت مجموعة `unexpected_new` فارغة (`0` فشل إضافي) وكل الحراس و`flutter analyze` و`alembic` نجحت. (وإذا نقصت الفشلات المرجعية يطبع إشعاراً بتحديث المرجع).
  - **`زيادة (REGRESSION)`**: إذا وُجد فشل واحد أو أكثر في `unexpected_new`، مع طباعة أسمائها كاملة.
- **كود الخروج:** `0` = مطابق (نجاح)، `1` = زيادة أو فشل حارس/تحليل/Alembic، `2` = خطأ بيئة/قفل موازٍ مشغول/أداة مفقودة.

---

### 3. قائمة `known_failures` المقترحة (`scripts/ci/known_failures.json`)

بناءً على أحدث التقارير الفعلية المعتمدة في المستودع (`main_merge_report.md` على `00582dca` و`integration_wave2b.md` على `dad7d254` بتاريخ `2026-12-13`)، القائمة الموثوقة الحالية هي `(5 pytest + 2 Flutter)`، مع التنبيه إلى أن `LOCAL_BASELINE.md` الأقدم (`2026-12-08`) كان بـ `0` فشل قبل دمج الموجات:

```json
{
  "schema_version": 1,
  "baseline_source": "reports_archive/wave1-wave2a/main_merge_report.md (00582dca) & wave2/integration_wave2b.md",
  "pytest": [
    "tests/unit/test_db_safety_frozen_paths.py::test_runtime_paths_resolve_under_exe_dir",
    "tests/unit/test_db_safety_frozen_paths.py::test_frozen_settings_env_lives_next_to_exe_and_secret_persists",
    "tests/unit/test_db_safety_frozen_paths.py::test_frozen_settings_keeps_existing_env_values",
    "tests/unit/test_coo_multi_origin.py::test_china_ccpit_coo_box_6_and_7_formatting_and_english_words",
    "tests/unit/test_db_safety_secrets.py::test_backup_guard_startup_import_settings_fails_closed_subprocess"
  ],
  "flutter": [
    "test/dynamic_report_templates_test.dart::SCAS and ECO specific column getters return localized text matching specifications",
    "test/features/freight_quotations/freight_quotations_comparison_table_test.dart::FreightQuotationsComparisonTable renders quotes and award action"
  ]
}
```
*(ملاحظة تحقق مطلوبة قبل الاعتماد النهائي: لم يتم تشغيل `pytest` أو `flutter test` في هذه الجلسة التزاماً بقواعد القراءة فقط، لذا يجب تأكيد هذه القائمة السباعية في أول تشغيل فعلي على `main @ b5fc8e47` قبل تجميد الملف، خاصة لمعرفة سبب ظهور فشل `test_db_safety_*` الثلاثة بعد `2026-12-08`).*

---

### 4. هيكل `STATUS.md` المقترح وعلاقته بـ `REGISTER.md`

- **التوصية:** **دمج الوظيفة التشغيلية وفصل المرجع التاريخي:**
  - يبقى [F:\sorour_program\REGISTER.md](file:///F:/sorour_program/REGISTER.md) أرشيفاً تاريخياً للتدقيق الأولي (Wave A / T01–T80)، أو يُنقل ملخص قرارات المالك الدائمة إلى وثيقة مستقلة.
  - يُنشأ ملف واحد متتبع داخل المستودع في `docs/STATUS.md` ليكون **مصدر الحقيقة الحالي المتزامن مع `git`** وتُحدَّث أسطره في نفس commit الدمج (أو عبر المنسق)، بالبنية التالية:
    1. **رأس الحالة (`Current Main Snapshot`):** `main SHA`، `Alembic Head`، `Version`، تاريخ آخر تحقق شامل، وعدد الفشلات مقابل `known_failures.json`.
    2. **جدول الموجات والمهام النشطة:** `(Task-ID | الموجة | الفرع / Worktree | الحالة [Planned / In-Progress / Ready-to-Merge / Merged / Blocked] | SHA / Tag | الملاحظة/القرار المطلوب)`.
    3. **الديون والبنود المؤجلة الصريحة:** (مثل الموجة F المؤجلة، بنود `packaging_runtime_files_audit.md` P0، والمسارات الـ 175 المتبقية خارج W1.5).
    4. **الـ Worktrees الحية:** القائمة النشطة فقط وما يجب أرشفته وإزالته بعد الدمج.

---

### 5. ترتيب التنفيذ المقترح (من الأصغر خطراً للأكبر)

| الترتيب | الخطوة | مستوى الخطر | الوصف المختصر | قرار المالك المطلوب؟ |
|---|---|---|---|---|
| **1** | تجميد `scripts/ci/known_failures.json` | منخفض جداً | تشغيل `pytest` و`flutter test` مرة واحدة على `main @ b5fc8e47` لتأكيد القائمة `(5 + 2)` وتوثيقها في JSON بدون تعديل أي كود إنتاج. | **نعم:** اعتماد هل تُصلح الـ 7 اختبارات لاحقاً أم تُعتمد مؤقتاً في المرجع. |
| **2** | توحيد القواعد في `AGENTS.md` وتصفية التضاربات | منخفض | حل التضاربات النصية (حد أسطر Dart، ألوان `AppTheme`، إلغاء إشارات 199 دقيقة/الموجة F من الخطط النشطة، توضيح `TASK_INTAKE` vs `COORD`) وربط `CLAUDE.md` و`.antigravityrules` بمرجع واحد. | **نعم:** حسم رقم حد الأسطر (`350/400` مقابل `1500`) وألوان `AppTheme` المعتمدة في الموجة الحالية. |
| **3** | إنشاء `docs/STATUS.md` وتحديثه من `git` | منخفض | ترحيل المهام المفتوحة فعلياً من `REGISTER.md` + تقارير `W1/W2A/W2B` + الـ 19 worktree إلى جدول حي واحد. | **لا** (مراجعة فقط بعد الإنشاء). |
| **4** | إضافة ratchet guards للألوان الصلبة والإيموجي وحماية الملفات المشتركة | متوسط | إضافة اختبار Flutter ratchet (على غرار `rtl_directional_guard_test.dart`) للألوان (`Colors.*`/`Color(0x...)`) والإيموجي مع baseline حالي، وإضافة فحص في `guardrails.py` ينبّه/يحظر تعديل الملفات المشتركة دون علم صريح أو على فروع غير مخولة. | **نعم:** تحديد مسارات الاستثناء في ratchet (هل يشمل `core/theme/` فقط أم `core/widgets/` المجمّدة لموجة F أيضاً). |
| **5** | توحيد سكريبت التحقق (`verify_all.py`) وتوسيع `guardrails.py` و`.githooks/pre-push` | متوسط–عالٍ | بناء سكريبت التحقق الشامل (قفل موازٍ + كل الحراس + 4 shards + Flutter + مقارنة `known_failures.json`)، ودمج الحراس المفقودين في `GUARD_TESTS`، وإضافة منع `push` المباشر إلى `main` في `.githooks/pre-push`، وتنظيف/حذف `scripts/package_clean_production_build.py` الخطير. | **نعم:** اعتماد حذف `package_clean_production_build.py`، واعتماد توقيت إلزام الحراس الجدد في `pre-push` حتى لا يبطئ الدفع اليومي أكثر من اللازم. |

---

## رابعاً: أسئلة مفتوحة للمالك

1. **مرجع `known_failures` (`5 pytest + 2 Flutter`):** هل نثبت القائمة السباعية الموثقة في تقارير `2026-12-13` داخل `known_failures.json` لتجاوزها مؤقتاً أثناء دمج Wave 2B، أم ترغب في إصلاح اختبارات `test_db_safety_*` الثلاثة أولاً قبل أي بناء/دمج؟
2. **حسم التضاربات النصية في القواعد:**
   - حد أسطر ملفات Dart: هل نثبت `400` سطر (تفكيك عند `350`) كما في `rules.md` و`CHARTER.md` ونحذف `~1,500` من `AI_WORKFLOW.md`؟
   - ألوان `AppTheme`: أيهما المعتمد فعلياً حالياً — لوحة `CORE_RULES.md` (`#3498DB` / `#27AE60`) أم لوحة `.agents/rules.md` (`#1E3A8A` / `#059669`)؟
3. **سياسة التطوير اليومي على `sorour_logistics.db` (`DEV_WORKFLOW.md` مقابل `GUARDRAILS.md`):** هل يبقى استثناء Track 1 للمطور البشري فقط مع منع صارم على الوكلاء في جميع الحالات، أم نلزم `DATABASE_PATH` مؤقتاً للجميع في السكربتات أيضاً؟
4. **سكربت التغليف القديم (`scripts/package_clean_production_build.py`):** ينسخ `sorour_logistics.db` مباشرة في `dist/`؛ هل توافق على حذفه أو أرشفته في `archive/` حتى لا يُشغَّل بالخطأ بدلاً من `package_production.py`؟
5. **نطاق `GUARD_TESTS` و`.githooks/pre-push`:** هل نضيف الحراس غير المدرجين (`test_naming_freeze_guard`, `test_no_arabic_in_stored_writes`, `test_w15_rbac_gaps`, `test_route_shadowing`) إلى `pr-gate`، وهل نفعّل منع `push` المباشر إلى `main` برمجياً داخل `.githooks/pre-push`؟
6. **تداخل `pre_deploy_gate` مع الـ skipped tests:** `backend_checks.py` يفشل عند وجود أي `skipped > 0` بينما `run_release_tests.py` و`flutter test` (`test/perf`) يتجاوزانها؛ هل يُستثنى فقط `test/perf` في Flutter أم تبقى قاعدة الصفر للباك إند (حيث أظهر تقرير W1+W2A وجود 0 skipped في pytest)؟
