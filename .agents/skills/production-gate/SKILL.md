---
name: production-gate
description: >-
  بوابة الإنتاج والـ Release لـ ImportFlow ERP.
  يُفعَّل بكتابة /انتاج قبل أي Build أو Release أو PR.
  يُشغِّل Pre-Build Rules كاملة + Testing Suite الـ5 مراحل
  + Pre-Release Checklist ويرفض الإنتاج حتى يتجاوز كل البنود.
  Alternate prompts: /انتاج, /release, /build, /pr-gate.
---

# 🏭 /انتاج — Production Gate Protocol

> **مصدر الحقيقة البرمجي الإلزامي (R-05):**  
> البوابة المعتمدة برمجياً وقطعية الإيقاف هي `scripts/ci/pre_deploy_gate.py`.  
> القوائم النصية استرشادية، وممنوع وسم أي بند بـ PASS ما لم يستوفِ شروط الكود البرمجي (R-06).  
> ```cmd
> # فحص مسار الخادم وقاعدة البيانات (قبل البناء)
> python scripts/ci/pre_deploy_gate.py --target backend
>
> # فحص مسار العميل المكتبي والتثبيت (بعد خطوات البناء)
> python scripts/ci/pre_deploy_gate.py --target client
> ```
> لازم بوابة الخادم تنجح قبل البناء، وبوابة العميل تنجح بعد تجهيز مخرجاته وقبل التوزيع.
> شغّل كل فحص من جذر نسخة معزولة حسب `.agents/rules/AI_WORKFLOW.md`، القسمين 2 و4.
> لو فيه رفع أو اختبارات تقيلة شغالة، استنّى انتهاءها. تشغيل الفحص لا يصرّح بالنشر أو تعديل الإصدار.

---

## GATE 1 — Pre-Build Rules 🔧

### 1.1 Git & Versioning

```cmd
# تحقق من نظافة الفرع
git status         # يجب أن يكون نظيفاً تماماً
git log --oneline -5    # راجع آخر 5 commits
```

| البند | المطلوب |
|-------|---------|
| الكود على فرع إصدار | `main` أو `release/vX.X` |
| لا Untracked Files | `git status` = نظيف |
| لا كود غير مكتمل | لا `TODO`, لا `FIXME`, لا `pass  #` |
| رسائل Commits | Conventional Commits بالإنجليزية |
| لا AI attribution | لا "Co-Authored-By AI", لا "Generated with" |

**مصدر الإصدار**

راجع توافق `version.json` و`frontend/pubspec.yaml` و`installer/importflow_setup.iss` حسب
`docs/UPDATE_DISTRIBUTION_RUNBOOK.md`. يقرأ `main.py` الإصدار من `read_installed_version()`.
لا تكتب رقم إصدار ثابت في الكود. تعديل ملفات الإصدار يتطلب طلب إصدار صريح ومراعاة المسارات المحمية.

**نمط الإصدار (Semantic Versioning):**
```
X.Y.Z
│ │ └─ Patch: Bug fixes
│ └─── Minor: New features (backward-compatible)
└───── Major: Breaking changes
```

**تجهيز Changelog:**
```markdown
## [X.Y.Z] — YYYY-MM-DD
### Added
- ...
### Fixed
- ...
### Changed (Breaking)
- ...
```

---

### 1.2 Dependencies & Environment

راجع الإصدارات الفعلية في `requirements.txt` وتأكد من تثبيتها حسب القواعد المعتمدة.
لا تغيّر الاعتماديات أثناء الفحص.

**عزل Secrets:**
```powershell
# تحقق من وجود .env.example
Get-Item .env.example

# تحقق من .gitignore يغطي الملفات الحساسة
Select-String -Path .gitignore -Pattern "\.env$|\.db$|uploads/"
```

```
✅ يجب أن يغطي .gitignore:
   .env
   *.db
   *.sqlite
   __pycache__/
   uploads/
   .tmp_*
   *.pkg*_files.txt
```

استخدم نتيجة فحص `gitleaks` من بوابة الخادم طبقًا لـ R-06. لا تعرض القيم الحساسة في التقرير.

---

### 1.3 Database Schema Integrity

```cmd
# تحقق من Alembic head واحد فقط
python -m alembic heads
# يجب: سطر واحد فقط (head)

# تحقق من تاريخ الـ Migrations
python -m alembic history --verbose
```

| البند | المطلوب |
|-------|---------|
| Alembic head | سطر واحد فقط |
| كل Schema change له migration | ✅ |
| أعمدة جديدة بـ server_default | ✅ |
| لا DROP بدون سبب | ✅ |
| Backward-compatible | ✅ |

```python
# ✅ عمود جديد آمن
op.add_column('import_files',
    sa.Column('acid_verified_at', sa.DateTime(),
              server_default=None, nullable=True)
)

# ❌ خطأ — يكسر السجلات القديمة
op.add_column('import_files',
    sa.Column('acid_verified_at', sa.DateTime(), nullable=False)
    # بدون server_default → السجلات القديمة تفشل
)
```

---

## GATE 2 — Testing Suite (5 Stages) 🧪

> **قاعدة صارمة:** لا تُسلِّم Task بدون اجتياز كل المراحل.
> أرقام حقيقية مُبلَّغة — لا ادعاءات.

### Stage 1 — Static Analysis & Linting

```cmd

# Backend
python -m flake8 modules/ --max-line-length=120 --count
python -m ruff check modules/

# Flutter
cd frontend && flutter analyze lib/
```

| الأداة | النتيجة المقبولة |
|--------|-----------------|
| `flake8` | 0 errors |
| `ruff` | 0 errors |
| `flutter analyze` | No issues found |

---

### Stage 2 — Type Checking

```cmd
# Backend — mypy strict
python -m mypy modules/ --ignore-missing-imports --no-error-summary

# يجب: "Success: no issues found" أو 0 errors
```

---

### Stage 3 — Unit Tests

```powershell
# Backend unit tests (module واحد في كل مرة)
python -m pytest tests/unit/test_<module>.py -v -p no:cacheprovider --junitxml="$run/unit_results.xml"

# Flutter unit tests
Push-Location frontend
try { flutter test test/<feature>_test.dart -j 1 } finally { Pop-Location }
```

**معايير القبول:**
```
Backend:  X passed, 0 failed, 0 errors
Flutter:  All tests passed!
Coverage: لا تقل عن 80% للـ Services والـ Validators
```

استخدم بيانات اختبار معروفة ومعدل الضريبة المرتبط بالبند، وقارن الحساب بنتيجة مستقلة.
لا تفترض أن معدلًا بعينه مستحيل.

---

### Stage 4 — Integration & API Tests

```powershell
# Integration tests
python -m pytest tests/integration/ -v --junitxml="$run/integration_results.xml"
```

**أكواد الرد المطلوبة:**
```
POST /api/v1/<resource>     → 201 Created
GET  /api/v1/<resource>     → 200 OK
GET  /api/v1/<resource>/999 → 404 Not Found
POST /api/v1/<resource>     (bad data) → 400 Bad Request / 422 Unprocessable
GET  /api/v1/<resource>     (no token) → 401 Unauthorized
```

**مثال اختبار Integration:**
```python
# tests/integration/test_import_companies.py
def test_create_company_requires_auth(client):
    res = client.post("/api/v1/import-companies", json={...})
    assert res.status_code == 401

def test_create_company_validates_required_fields(auth_client):
    res = auth_client.post("/api/v1/import-companies", json={})
    assert res.status_code == 422

def test_create_company_success(auth_client, valid_payload):
    res = auth_client.post("/api/v1/import-companies", json=valid_payload)
    assert res.status_code == 201
    assert "id" in res.json()
```

---

### Stage 5 — Security & Smoke Test

**Security Audit:**
```cmd
# فحص CVEs في الاعتماديات
python -m pip_audit -r requirements.txt --format=json

# فحص Auth على كل Endpoint
python scripts/ci/guardrails.py pr-gate
```

**Smoke / Health Check**

استخدم فحص الصحة في بوابة الخادم. للفحص اليدوي شغّل نسخة مؤقتة على منفذ محلي متاح
بقاعدة معزولة، وتحقّق من `/health` و`/docs` في النسخة نفسها. أوقف فقط العملية التي بدأتها.
لا توقف عمليات بالاسم ولا تستخدم خادم جلسة أخرى لإثبات نجاح الفحص.

**معايير القبول:**
| الفحص | المتوقع |
|-------|---------|
| `/health` | `{"status": "ok"}` أو 200 |
| `/docs` | 200 — Swagger يبني بدون خطأ |
| `/redoc` | 200 — ReDoc يبني بدون خطأ |
| لا `ImportError` في الـ logs | ✅ |
| لا `WARNING: Skipping` في الـ logs | ✅ |

---

## GATE 3 — Pre-Release Checklist (استرشادي - الإنفاذ الفعلي عبر `pre_deploy_gate.py`) ✅

> **تنبيه R-05 و R-06:** أي بند أدناه لا يُفحص ويُنفّذ عبر `scripts/ci/pre_deploy_gate.py` يعتبر بنداً يدوياً (يدوي - غير مفعّل برمجياً) ولا يُعتد به لاعتماد الإصدار.

```
الكود
[ ] 0 Syntax errors
[ ] 0 Flake8 / Ruff warnings حرجة
[ ] 0 mypy errors
[ ] لا TODO / FIXME / pass # في الكود الجديد

الإصدار
[ ] الإصدار مطابق لملفات التوزيع وقراءة FastAPI
[ ] CHANGELOG.md مُحدَّث بـ Features/Fixes/Breaking

الاعتماديات
[ ] كل packages مُثبَّتة الإصدارات في requirements.txt
[ ] pip-audit يُعطي 0 known vulnerabilities حرجة

قاعدة البيانات
[ ] python -m alembic heads → سطر واحد فقط
[ ] كل migration مختبرة على copy من الـ DB
[ ] لا backward-incompatible schema changes

الاختبارات
[ ] Unit tests: X passed, 0 failed
[ ] Integration tests: X passed, 0 failed
[ ] flutter analyze: No issues found
[ ] flutter test: All tests passed
[ ] python scripts/ci/guardrails.py pr-gate → PASS

الأمان
[ ] لا secrets في الكود (grep نظيف)
[ ] .env معزولة، .env.example موجودة
[ ] كل endpoints لها permission check
[ ] /health → 200, /docs → 200

التوثيق
[ ] history/YYYY-MM-DD.md مُحدَّث (append-only)
[ ] docs/ مُحدَّثة إن تغيّر API أو Business Logic
```

---

## GATE 4 — PR Creation

إنشاء PR يتطلب طلبًا صريحًا. طبّق `.agents/workflows/pre-pr-check.md`، وأعد التحقق من
الفرع ونتائج الاختبارات بعد أي مزامنة مصرح بها. لا تنفّذ دمجًا أو رفعًا تلقائيًا.

**قواعد الـ PR:**
```
✅ عنوان Conventional Commits
✅ Body يحتوي نتائج الاختبارات الحقيقية
✅ PR Checks يجب أن تكون خضراء
❌ لا merge بدون مراجعة المالك
❌ لا force-push على فرع مُرسَل
```

---

## 🚦 Production Gate Summary

```
╔══════════════════════════════════════════════════════╗
║          🏭 IMPORTFLOW PRODUCTION GATE REPORT        ║
╠══════════════════════════════════════════════════════╣
║ GATE 1 — Pre-Build Rules                             ║
║  Git & Branch:          [ PASS / FAIL ]              ║
║  Version Updated:       [ PASS / FAIL ]              ║
║  Dependencies Pinned:   [ PASS / FAIL ]              ║
║  Secrets Isolated:      [ PASS / FAIL ]              ║
║  Alembic Head:          [ PASS / FAIL ]              ║
╠══════════════════════════════════════════════════════╣
║ GATE 2 — Testing Suite                               ║
║  Stage 1 - Linting:     [ PASS / FAIL ] (X errors)  ║
║  Stage 2 - Type Check:  [ PASS / FAIL ] (X errors)  ║
║  Stage 3 - Unit Tests:  [ PASS / FAIL ] (X/Y)       ║
║  Stage 4 - Integration: [ PASS / FAIL ] (X/Y)       ║
║  Stage 5 - Smoke:       [ PASS / FAIL ]              ║
╠══════════════════════════════════════════════════════╣
║ GATE 3 — Pre-Release Checklist                       ║
║  All required items:          [ PASS / FAIL ]              ║
╠══════════════════════════════════════════════════════╣
║ VERDICT: [ ✅ APPROVED FOR RELEASE / ❌ BLOCKED ]    ║
╚══════════════════════════════════════════════════════╝
```

> ❌ **BLOCKED** = لا يُسمح بالمتابعة حتى يتحوّل كل بند لـ PASS.
