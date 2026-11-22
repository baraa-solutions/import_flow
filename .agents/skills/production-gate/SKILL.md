---
name: production-gate
description: >-
  بوابة الإنتاج والـ Release لـ ImportFlow ERP.
  يُفعَّل بكتابة /انتاج قبل أي Build أو Release أو PR.
  يُشغِّل Pre-Build Rules كاملة + Testing Suite الـ5 مراحل
  + Pre-Release Checklist ويرفض الإنتاج حتى يتجاوز كل البنود.
triggers:
  - /انتاج
  - /release
  - /build
  - /pr-gate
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
> **لا يُسمح بالدمج أو البناء حتى يعيد الاسكريبت exit code 0.**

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

**تحديث الإصدار:**
```python
# في main.py — FastAPI app definition
app = FastAPI(
    title="ImportFlow ERP",
    version="X.Y.Z",   # ← حدّث هذا
)
```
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

**تثبيت وتحديث `requirements.txt`:**
```cmd
# تحقق من Pinned versions (لا >= بدون حد)
findstr /R "^[a-z].*>=" requirements.txt
# يجب أن يكون الناتج فارغاً أو مقبولاً
```

```python
# ✅ صحيح — Pinned
fastapi==0.115.0
pydantic==2.9.2
sqlalchemy==2.0.36

# ❌ خطأ — Unpinned
fastapi>=0.100
```

**عزل Secrets:**
```cmd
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

**فحص تسرّب الأسرار:**
```cmd
# ابحث عن أي مفاتيح مضمنة في الكود
Select-String -Path modules\* -Pattern "api_key\s*=\s*['\"]" -Recurse
Select-String -Path modules\* -Pattern "password\s*=\s*['\"]" -Recurse
# يجب أن يكون الناتج فارغاً
```

---

### 1.3 Database Schema Integrity

```cmd
# تحقق من Alembic head واحد فقط
set DATABASE_PATH=%TEMP%\dev_copy.db
python -m alembic heads
# يجب: سطر واحد فقط (head)

# تحقق من تاريخ الـ Migrations
python -m alembic history --verbose | head -20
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
set DATABASE_PATH=%TEMP%\test_copy.db

# Backend
python -m flake8 modules/ --max-line-length=120 --count
python -m ruff check modules/

# Flutter
cd frontend
flutter analyze lib/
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

```cmd
set DATABASE_PATH=%TEMP%\test_copy.db

# Backend unit tests (module واحد في كل مرة)
python -m pytest tests/unit/test_<module>.py -v -p no:cacheprovider --junitxml=%TEMP%\unit_results.xml

# Flutter unit tests
cd frontend
flutter test test/<feature>_test.dart -j 1
```

**معايير القبول:**
```
Backend:  X passed, 0 failed, 0 errors
Flutter:  All tests passed!
Coverage: لا تقل عن 80% للـ Services والـ Validators
```

**مثال اختبار Backend (Service):**
```python
# tests/unit/test_customs_tariff.py
def test_calculate_import_duty_uses_hs_rate(db):
    """لا hard-coded rates — الحساب من HS Code فقط"""
    result = customs_service.calculate_duty(
        cif=10000.0, hs_code="5602290000", db=db
    )
    assert result["import_duty"] == pytest.approx(10000.0 * hs_rate, abs=0.01)
    assert result["vat"] != pytest.approx(10000.0 * 0.14)  # ليس 14% دائماً
```

---

### Stage 4 — Integration & API Tests

```cmd
set DATABASE_PATH=%TEMP%\integration_test.db

# Integration tests
python -m pytest tests/integration/ -v --junitxml=%TEMP%\integration_results.xml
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

**Smoke / Health Check:**
```cmd
set DATABASE_PATH=%TEMP%\smoke_test.db

# تشغيل Backend
start /B python -m uvicorn main:app --host 127.0.0.1 --port 28081

# انتظر 3 ثوانٍ ثم اختبر
timeout /t 3
curl http://127.0.0.1:28081/health
# المتوقع: {"status": "ok"}

curl http://127.0.0.1:28081/docs
# المتوقع: 200 OK (Swagger UI)

# أوقف السيرفر
taskkill /f /im uvicorn.exe
```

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
[ ] version محدَّث في main.py (FastAPI)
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

```cmd
# قبل فتح الـ PR:
git fetch origin
git merge origin/main   # تحقق من التعارضات

# فتح PR
gh pr create --base main \
  --title "fix(po-extractor): deduplicate 13→7 items via two-pass reconciliation" \
  --body "## Summary
...
## Test Results
Backend: X passed, 0 failed
Flutter: All tests passed
Gate: pr-gate PASS"
```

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
║  All 20 items:          [ PASS / FAIL ]              ║
╠══════════════════════════════════════════════════════╣
║ VERDICT: [ ✅ APPROVED FOR RELEASE / ❌ BLOCKED ]    ║
╚══════════════════════════════════════════════════════╝
```

> ❌ **BLOCKED** = لا يُسمح بالمتابعة حتى يتحوّل كل بند لـ PASS.
