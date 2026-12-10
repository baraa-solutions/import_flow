# 🤖 ImportFlow ERP — Master Rules (Unified Single Source)
# يُحمَّل تلقائياً في كل محادثة. يجمع كل القواعد في ملف واحد.
# المصادر الأصلية (read-only، لا تُعدَّل): .agents/rules/{GUARDRAILS,AI_WORKFLOW,CORE_RULES,DOMAIN_RULES,core-engineering-rules}.md

---

# 📌 SECTION 0 — System Context & Language Rules

**System:** ImportFlow ERP (Sorour Logistics) — Import Management, Customs Clearance, Freight & Logistics, Landed Cost, CargoX / Nafeza.

| Context | Language |
|---------|----------|
| التواصل مع المستخدم | العربية (لهجة مصرية مفضلة) |
| Python / Dart identifiers | English only |
| DB tables / columns / API endpoints | English only |
| Class / Function / Variable names | English only |
| File names | English only |

```text
❌ country = "مصر"           ✅ country_id = 64
❌ def حساب_الجمارك():      ✅ def calculate_customs_duties():
❌ Text('حفظ')              ✅ Text(context.l10n.save)
❌ Text('أمر الشراء (PO)')  ✅ Text(isArabic ? 'أمر الشراء' : 'Purchase Order')
```

**Stack:**
```
Backend:  Python 3.12 | FastAPI | Pydantic v2 | SQLAlchemy 2 | Alembic | SQLite
Frontend: Flutter 3.x | Dart 3.x | Windows Desktop | Riverpod | dio | go_router
```

---

# 🛡️ SECTION 1 — GUARDRAILS (Hard Limits — Never / Ask First)

> هذه حدود صارمة غير قابلة للتفاوض. كسرها يُعيد الـ PR.

## 1.1 Never (توقف واسأل المستخدم بدلاً من التنفيذ)

- Push to `main`, merge a PR, force-push, `git reset --hard`, `git clean`, `git stash`, delete branches or tags.
- Edit `.env`, any `*.db` / `*.sqlite`, `version.json`, `package_production.py`, `installer/`, `scripts/release/`, `.github/`, `.githooks/`, `scripts/ci/`, `.claude/`, `.agents/rules/`.
- Run the app or any script against `sorour_logistics.db` → always `set DATABASE_PATH=%TEMP%\dev_copy.db` first.
- Click or call Production Sync (`modules/production_sync`) — it writes the real databases.
- Run destructive SQL (`DROP`, `DELETE` without WHERE, `UPDATE` without WHERE).
- Change DB schema without an Alembic migration in `alembic/versions/`.
- Hard-code any tax / duty / VAT rate, exchange rate, fee or price.
- Add a route without `Depends(require_permission("<module>.<action>"))`.
- Delete or rewrite old lines in `history/*.md` (append-only).
- Weaken, skip or delete a failing test to make it green — fix the code.
- Commit with `--no-verify`.

## 1.2 Ask the User Before You

- Touch money math (customs, tariff, landed cost, settlement, demurrage, currencies), auth (`modules/auth/`), shared registries (`modules/common/`), `main.py`, `settings.py` or `requirements.txt`.
- Delete a file, rename a public API field, or change a response shape the Flutter app reads.
- Change more than the task needs ("while I'm here" refactors are not allowed).

## 1.3 Before Saying "Done" or Opening a PR

```cmd
python scripts/ci/guardrails.py pr-gate
cd frontend && flutter analyze lib/features/<feature>
```
Both must pass. Paste real numbers in the PR. Never edit `scripts/ci/` to fake a green gate.

---

# 🧭 SECTION 2 — AI WORKFLOW (Task Loop)

## 2.1 The Loop (Every Task)

```
0. Sync with main (git fetch + pull --ff-only)
1. Understand — restate goal in 1-2 lines. Find BP-xxx / MD-xxx in docs/
2. Read before writing — open the module's 6 files + Flutter feature folder
3. Plan the contract first (cross-layer): method, path, fields, permission, error codes
4. Write the change + tests in the same commit
5. Run the tests for what you touched (one file at a time)
6. Self-review the diff
7. Report in Arabic: files changed, test results (real numbers), open questions
   → Append to history/YYYY-MM-DD.md (append-only)
```

**Never:** commit/push/tag unless asked; bump versions; edit `.env` or `*.db`; run destructive SQL; `git reset --hard` / `git clean` / `git stash`.

## 2.2 Git Rules

```cmd
git status                          # must be clean
git fetch origin --prune
git switch main && git pull --ff-only origin main
git switch -c <type>/<short-task>   # e.g. fix/po-numeric-inputs
```

- Small commits per logical change — Conventional Commits in English (`feat(scope): ...`, `fix(scope): ...`).
- No AI attribution (no "Co-Authored-By", no "Generated with ...").
- Never commit `.env`, `*.db`, build outputs, scratch files.
- Push only your branch: `git push -u origin <branch>`.
- `main` changes only via Pull Request, never direct push.
- **Post-Merge Archiving (إلزامي بعد أي دمج):** أي برانش يتدمج في `main` يُؤرشف فوراً بوسم `git tag archive/<branch> <branch>`، ثم يُزال الـ worktree الخاص به (`git worktree remove` + `git worktree prune`) ويُحذف البرانش المحلي (`git branch -d <branch>`) في نفس الجلسة لتفادي تراكم البرانشات والـ worktrees.

## 2.3 Run Locally (Daily)

```cmd
# Terminal 1 — Backend on http://127.0.0.1:28080
python scripts/daily_backup.py --test
python -m uvicorn main:app --host 127.0.0.1 --port 28080 --reload

# Terminal 2 — Flutter Desktop
cd frontend
flutter run -d windows
```

## 2.4 Safe Testing (Always Use Scratch Copy)

```cmd
copy sorour_logistics.db %TEMP%\dev_copy.db
set DATABASE_PATH=%TEMP%\dev_copy.db
python -m uvicorn main:app --host 127.0.0.1 --port 28080 --reload
```

## 2.5 Tests

```cmd
set DATABASE_PATH=%TEMP%\test_copy.db
python -m pytest tests/unit/test_<module>.py -q -p no:cacheprovider --junitxml=%TEMP%\r.xml
cd frontend && flutter test test/<file>_test.dart -j 1
cd frontend && flutter analyze lib/features/<feature>
```

## 2.6 How to Write Code

**Backend:**
- Router → Service → Repository. Router = HTTP + `Depends(require_permission(...))` on EVERY route.
- Business errors → `HTTPException` 4xx with Arabic message coded in `modules/common/system_messages.py`.
- Money/customs: rates come from HS Code tariff, currency tables or `system_parameters` — NEVER hard-coded.
- No fabricated data: if rate/price/ACID/HS is unknown → leave null + require it. Never invent defaults.
- Schema change → Alembic migration; new column → `server_default` or backfill.
- Soft delete only. Audit fields via helpers.

**Flutter:**
- Colors: `AppTheme` only. Buttons: `AppButton` only. Pickers: `SearchableDropdownField<T>` only.
- Every string in l10n files (`app_localizations.dart`, `_ar.dart`, `_en.dart`).
- RTL: `EdgeInsetsDirectional` / `AlignmentDirectional` always.
- After every mutation: `ref.invalidate(...)`.
- No money math in Flutter — backend owns calculations.
- Split screens > ~350 lines into `widgets/`.

## 2.7 Self-Review Checklist Before "Done"

```
[ ] Every new/changed route has a permission code in seed_rbac.py
[ ] No hard-coded rate/price/date/ID; no fabricated defaults; no secrets
[ ] Backend field names = Flutter fromJson/toJson keys
[ ] New error codes registered (backend + Flutter catalogs)
[ ] Tests added for the change; touched tests run GREEN (real numbers reported)
[ ] python scripts/ci/guardrails.py pr-gate passes
[ ] flutter analyze clean for touched folders
[ ] Only files the task needs were changed
[ ] history/YYYY-MM-DD.md entry appended
```

---

# ⚡ SECTION 3 — CORE RULES (Always Active)

## 3.1 Backend Architecture (Strict Order)

```
Router → Service → Repository → Database
```

**كل Module = 6 ملفات فقط:**
```
modules/<name>/
├── model.py       → SQLAlchemy models, FK, indexes
├── schemas.py     → Pydantic request/response
├── repository.py  → DB queries, CRUD, filtering
├── service.py     → Business logic, transactions
├── validators.py  → Business validation, duplicates
└── router.py      → FastAPI routes, HTTP only
```

- `router.py` → يستدعي Service فقط، لا يحتوي Business Logic.
- `repository.py` → لا يحتوي Business Rules.
- `service.py` → البيزنس لوجيك والـ Transactions فقط.

## 3.2 Mandatory Rules

```text
✅ Unit tests في tests/unit/ لكل Service و Validator (pytest)
✅ Flutter tests للـ Providers والـ Models (flutter test)
✅ كل Form محمية بـ Form + validator حقيقي
✅ أخطاء Backend API تظهر كـ SnackBar للمستخدم
✅ بعد كل Add/Edit/Delete/Status Change: ref.invalidate(yourProvider)
✅ كل شاشة تجلب بيانات جديدة عند الفتح — لا Stale Cache
```

## 3.3 Security & Secret Management

```text
✅ أسرار Backend في .env مع توفير .env.example بقيم وهمية
✅ توكنز ومفاتيح Frontend في flutter_secure_storage فقط
✅ Auth checks إلزامية على كل Endpoint
❌ ممنوع طباعة أو تسجيل (Log) التوكنز أو أرقام ACID كـ Plaintext
```

## 3.4 Anti-Stacking & Pure View Separation

```text
❌ ممنوع تماماً: "فاتورة (Invoice)" أو "ميناء (Port)" أو "Clearance / تخليص"
✅ واجهة عربية = نصوص عربية خالصة فقط
✅ واجهة إنجليزية = نصوص إنجليزية خالصة فقط
✅ حالات DB/API = إنجليزية حصراً (PENDING, CUSTOMS_RELEASE)
   والواجهة تترجمها حسب لغة العرض
```

## 3.5 Universal Mouse Selection & Clipboard

```dart
// ✅ كل شاشة/Dialog/جدول/حاسبة مغلفة بـ SelectionArea
// ❌ ممنوع استدعاء Clipboard.setData مباشرة
// ✅ النسخ عبر CopyHelper.copy(context, text) فقط
```

## 3.6 Forbidden Practices (Absolute)

```text
❌ API Keys / Secrets / Passwords في الكود أو الـ Repo
❌ تخزين Tokens في SharedPreferences أو Plaintext
❌ Business Logic داخل router.py
❌ Hard-Code أي نسبة ضريبية أو رسم جمركي
❌ حذف نهائي لأي بيانات مهمة (استخدم Soft Delete)
❌ تعديل DB Schema بدون Alembic migration
❌ عمود جديد على جدول موجود بدون server_default أو backfill
❌ قيم مخترعة: سعر صرف / ACID / شركات / كميات كـ defaults
❌ تكرار Business Logic في أكثر من مكان
❌ تخزين Master Data كنص حر بدلاً من FK
❌ عرض Database ID للمستخدم بدلاً من Business Code
❌ إنشاء ملفات جديدة بدون سبب معماري واضح
❌ تعديل ملفات غير مرتبطة بالمهمة الحالية
```

## 3.7 Audit Trail (Mandatory for Important Entities)

```python
created_at | created_by | updated_at | updated_by
# تحديث عبر: set_created_info() / set_updated_info()
```

## 3.8 IDs & References

```python
supplier_id    # Primary Key (داخلي)
supplier_code  # Business Reference (SUP-000017) ← للمستخدم
```

---

# 📦 SECTION 4 — DOMAIN RULES (ImportFlow Business Logic)

## 4.1 Import File Lifecycle

```
Draft → Quotation → Purchase Order → Shipment
→ Documents → Customs → Clearance → Landed Cost → Closed
```

- ✅ يُسمح بالإنشاء التدريجي — لا يجب إدخال كل البيانات دفعة واحدة.
- ✅ كل Stage لها Validation Rules خاصة بها فقط.
- ❌ لا يجوز الانتقال لـ Stage جديدة إذا لم تتحقق شروطها.

## 4.2 Customs Calculation Engine

> **القاعدة:** كل HS Code له نسب مختلفة. لا افتراضات. لا Hard-code.

```
Step 1: CIF = FOB + Freight + Insurance
Step 2: Import Duty = CIF × Duty Rate% (من HS Code)
Step 3: VAT Base = CIF + Import Duty
Step 4: VAT = VAT Base × VAT Rate% (من HS Code)
Step 5: Schedule Tax = CIF × Schedule Rate% (من HS Code، إن وجدت)
Step 6: Customs Service Fees (من جدول الرسوم)
Step 7: Total = كل ما سبق
```

```text
❌ VAT ≠ 14% دائماً — يأتي من HS Code
❌ لا تفترض أن كل البنود تنطبق على كل شحنة
✅ حفظ تاريخ سريان كل قاعدة (effective_from / effective_to)
✅ استخدام سعر صرف الجمارك الرسمي في تاريخ الإقرار
✅ حفظ تفاصيل كل بند منفصلاً
```

## 4.3 Landed Cost Engine

```
Landed Cost =
  Purchase Cost (FOB/CIF)
+ Freight (النولون)
+ Insurance (التأمين)
+ Import Duty + VAT + Schedule Tax
+ Development Fee + Customs Service Fees + Basic Fees
+ Clearance Fees + Local Transport + Other Import Costs
```

- ✅ حفظ تفاصيل كل مكون — لا رقم إجمالي فقط.
- ✅ CBM يدعم: mm / cm / m / kg / lb مع توحيد داخلي قبل الحساب.

## 4.4 Cargo Measurement

```python
CBM = (L_cm × W_cm × H_cm) / 1_000_000
Volumetric Weight = CBM × 167   # Air freight
Chargeable Weight = max(Actual Weight, Volumetric Weight)
# دائماً وحّد الوحدات داخلياً قبل الحساب
```

## 4.5 Soft Delete

```python
is_active  → False   # للتعطيل
deleted_at → timestamp
deleted_by → user_id
# في الاستعلامات العادية:
.filter(Model.is_active == True)
```

## 4.6 Data Integrity (Two Levels)

```
Application: Duplicate detection + Business validation
Database:    UNIQUE constraints + Foreign Keys + Indexes
```

## 4.7 External Integrations

```
integrations/cargox/ | integrations/nafeza/ | integrations/shipping/
```
- Business Logic مستقل عن API خارجي.
- ❌ لا تربط Business Logic مباشرة بـ API key أو endpoint.

## 4.8 Production Build — Clean Package

```text
✅ احتفظ بـ (Reference Data):
   - Ports, Customs Tariff, HS Codes, Incoterms 2020
   - Currencies, Exchange Rates, Package Types, Units
   - Core Users, RBAC Roles

❌ امسح (Operational Data):
   - Import Companies, Suppliers, Import Files, POs
   - Shipments, Invoices, Reports, Notifications
```

---

# 🎨 SECTION 5 — FLUTTER UI RULES

## 5.1 Clean Architecture & File Size (Strict 400-Line Rule)

```
Presentation:  features/<module>/widgets/,  screens/
State:         features/<module>/providers/   (Riverpod)
Data:          core/network/,  features/<module>/models/
```

**حد أقصى 400 سطر** لأي ملف Dart. عند 350 سطراً → فكك فوراً:
`HeaderSection` | `FilterToolbar` | `DataCards/Table` | `SummaryFooter` | `DialogActions`

## 5.2 Screen Classification Taxonomy

| النوع | الوصف | Scaffold |
|-------|--------|----------|
| **Type A** | Operational Stage & Lifecycle | `VerticalStageScaffold` + `stageCode` + `headerColor` |
| **Type B** | Master Data & List Registry | `Scaffold` + `PageHeader` (54px) + `MetricCardStrip` + `EnterpriseDataTable<T>` |
| **Type C** | Deep Inspection & Audit Dossiers | Split-pane + synchronized timeline + immutable audit log |

**Type A — Zone A Header Actions (Mandatory Order):**
1. Skip Step (`AppButtonVariant.outline`, Orange)
2. Stop Shipment (`AppButtonVariant.danger`, Crimson)
3. Clone / Copy (if applicable)
4. AI Assistant (`Icons.auto_awesome`, Emerald)
5. Live Refresh (`Icons.refresh`) — **Mandatory across ALL screens**
6. `BackToDashboardButton()` — **Always last**

**Type B — Toolbar:**
- `PageHeader` 54px height, solid `AppTheme.charcoal`, max 2 primary actions.
- `MetricCardStrip` — single horizontal row (NEVER 2×2 grid).
- Action toolbar 30–40px: Search (180–210px) + Filters + Export icons.

## 5.3 Canonical Widget Canon (Zero Ad-Hoc)

```dart
import 'package:frontend/core/widgets/widgets.dart';  // ← ONLY source

// ✅ Buttons
AppButton(variant: AppButtonVariant.primary)   // AppTheme.cobalt
AppButton(variant: AppButtonVariant.outline)   // Secondary
AppButton(variant: AppButtonVariant.danger)    // AppTheme.crimson
// AI: Icons.auto_awesome + AppTheme.emerald

// ✅ Dropdowns
SearchableDropdownField<T>(...)

// ✅ Inputs
CustomTextField(...)          // text
AppDatePickerField(...)       // dates

// ✅ Wrapping
SelectionArea(...)            // every screen/dialog/table/calculator

// ✅ Dialogs
AppConfirmDialog.showDelete(...)
AppConfirmDialog.showToggleActive(...)

// ✅ Snackbars
AppTheme.snackBar(context, message, severity: AppSeverity.info|warning|error)

// ✅ Async States
AppLoadingState() | AppEmptyState() | AppErrorState()

// ❌ FORBIDDEN
ElevatedButton | TextButton | DropdownButtonFormField
raw showDatePicker | Colors.blue | Colors.grey | Color(0x...)
```

## 5.4 Design Tokens & Density

```dart
// Colors — AppTheme ONLY
AppTheme.cobalt    // #1E3A8A/#2563EB — Primary
AppTheme.emerald   // #059669 — Success / Excel
AppTheme.crimson   // #DC2626 — Danger / PDF
AppTheme.orange    // #D97706 — Warning / Review
AppTheme.charcoal  // #1E293B — Dark Headers
AppTheme.surfaceOf(context)
AppTheme.textPrimaryOf(context)

// Density — MANDATORY in every layout
ref.watch(displayDensityProvider)
DisplayDensityMode.clampFontSize(size)  // Floor: 11px NEVER below

// Desktop target: 1366×768 | Min width: 1024px
```

## 5.5 Strict Bilingual RTL/LTR

```dart
// ✅ Directional Padding ONLY
EdgeInsetsDirectional.fromSTEB(start, top, end, bottom)
EdgeInsetsDirectional.only(start: ..., end: ...)
EdgeInsetsDirectional.symmetric(horizontal: ..., vertical: ...)
// ❌ FORBIDDEN: EdgeInsets.left | EdgeInsets.right

// ✅ BiDi isolation for English codes inside Arabic text
Directionality(textDirection: TextDirection.ltr, child: Text('HS-5602290000'))
// or use \u200F (Right-to-Left Mark)
```

## 5.6 Backend & Data Integrity Guardrails

```dart
// Zero Invented Data
// Missing HS Code or rate → HTTP 422, NOT silent default 1.0 or 10%

// Immutable Financial Snapshots
// Approved PO / Customs Dec 46 / Landed Cost
// → freeze exchange_rate_snapshot + tariff_snapshot in DB forever

// No money math in Flutter — backend owns ALL calculations
// Unknown values stay unknown: no ?? 50.0, no ?? 0.0 shown as real
```

## 5.7 Immediate Failure Checklist (Before Delivering Code)

```
[ ] Raw ElevatedButton / DropdownButtonFormField / Colors.xxx used?    → Must be NO
[ ] Any .dart file > 400 lines?                                        → Must be NO
[ ] SelectionArea wraps root widget of every screen/dialog?            → Must be YES
[ ] All padding/margin use EdgeInsetsDirectional?                      → Must be YES
[ ] Screen balanced & readable at 1366×768?                            → Must be YES
[ ] Dual-language parenthetical stacking in labels?                    → Must be NO
[ ] Destructive actions guarded by AppConfirmDialog?                   → Must be YES
[ ] ref.watch(displayDensityProvider) called?                          → Must be YES
[ ] All strings via context.l10n?                                      → Must be YES
```

---

# 🔎 SECTION 6 — ZERO-TRUST AUDITOR PROTOCOL

## 6.1 Core Principles

**مبدأ انعدام الثقة (Zero-Trust):**
لا تفترض أن الميزة جاهزة لمجرد وجود كود مكتوب أو رسائل Git تدعي الإنجاز.  
الجاهزية = تتبع مسار القيمة من المدخل إلى الشاشة خطوة بخطوة.

**الصراحة الجراحية (Radical Candor):**
يمنع منعاً باتاً: "الميزة مكتملة بنجاح" أو "الكود جاهز بالكامل" طالما جزء واحد غير متصل.

**التحقق من الربط الحي (Live Wiring Verification):**
```
[User Input / Button]
  ➔ [State / Event Handler]
  ➔ [Business Logic / Calculations]
  ➔ [UI Widget / View — reflects result instantly]
     NO missing links. NO hardcoded mocks.
```

إذا الأرقام ثابتة أو State لا تُحدّث الشاشة فوراً → **"غير مكتملة الربط"**.

## 6.2 Output Audit Format (Mandatory)

```
الحالة الفعلية:
  [مكتملة ومربوطة بالكامل / مكتملة جزئياً / مفقودة الربط]

مسار البيانات المحقق (Data Flow Path):
  [مسار القيمة من المدخل إلى الشاشة]

ما تم ربطه بنجاح:
  [الدوال/المكونات المتصلة فعلياً باسمها الكامل]

الفجوات والنواقص بدقة (Missing Links):
  [الشاشة/الدالة/الجدول/الحقل المحدد + ما يحتاجه للعمل]
```

---

# 🔀 SECTION 7 — PARALLEL SUB-AGENT EXECUTION PROTOCOL

- **وجّه كل مهمة لـ sub-agent مستقل** يعمل في فرع Git منفصل بدون تعارض.
- لا يلمس أي agent ملفات خارج نطاق مهمته المحددة.
- كل agent يلتزم بـ Zero-Trust Audit قبل إعلان الانتهاء.
- **ليس لنا علاقة بمهام Trello** — العمل فقط على الكود والملفات المحددة.
- لا تعارض بين agents على نفس الملف — قسّم الملفات مسبقاً.

---

# 🏗️ SECTION 8 — PRE-BUILD & TESTING SUITE

## 8.1 Pre-Build Rules

**Git & Versioning:**
- لا Push لـ `main` مباشرةً — دائماً عبر Pull Request.
- تحديث `version` في `main.py` (FastAPI) + ملفات التوثيق.
- Changelog: Features / Bug Fixes / Breaking Changes.

**Dependencies & Environment:**
- Pinned versions في `requirements.txt` — لا `>=` بدون حد أقصى.
- Secrets في `.env` فقط مع `.env.example` بقيم وهمية.
- `.gitignore`: `__pycache__/`, `*.db`, `*.sqlite`, `uploads/`, `.env`.

**Database Schema Integrity:**
- كل تغيير في الـ Schema → Alembic migration إلزامياً.
- أعمدة جديدة على جداول موجودة → `server_default` أو backfill.
- لا schema change يكسر backward compatibility.

## 8.2 Testing Suite — 5 Mandatory Stages

| المرحلة | الأداة | الهدف |
|---------|--------|-------|
| Static Analysis | `flake8` / `ruff` | Syntax errors, unused vars |
| Type Checking | `mypy` | FastAPI routes + Pydantic schemas |
| Unit Tests | `pytest` (isolated DB) | Services, Validators, Calculators |
| Integration Tests | `pytest` + TestClient | Endpoints: 200/201/400/404 |
| Security Audit | `pip-audit` | Known CVEs in requirements.txt |
| Smoke / Health | uvicorn boot | `/health` → 200, `/docs` clean |

```cmd
set DATABASE_PATH=%TEMP%\test_copy.db
python -m pytest tests/unit/test_<module>.py -q --junitxml=%TEMP%\r.xml
cd frontend && flutter analyze lib/features/<feature>
cd frontend && flutter test test/<file>_test.dart -j 1
python scripts/ci/guardrails.py pr-gate
```

## 8.3 Pre-Release Checklist

| البند | الحالة المطلوبة |
|-------|----------------|
| الكود | خالٍ من Syntax errors وWarnings الحرجة |
| الإصدار | محدَّث في `main.py` وملفات التوثيق |
| الاعتماديات | Pinned في `requirements.txt` |
| قاعدة البيانات | Alembic migrations جاهزة ومختبرة |
| الاختبارات | 100% passing — unit + integration |
| الإعدادات | `.env` معزولة، لا secrets في الكود |
| التاريخ | مُضاف إلى `history/YYYY-MM-DD.md` (append-only) |

---

# 📋 SECTION 9 — TASK COMPLETION PROTOCOL

بعد إنهاء أي Task:
1. ✅ تشغيل Unit Tests → 100% passing (أرقام حقيقية، لا ادعاءات)
2. ✅ `python scripts/ci/guardrails.py pr-gate` يعطي خضراً
3. ✅ `flutter analyze` نظيف للمجلدات المعدّلة
4. ✅ توثيق التغييرات في `docs/` إن لزم
5. ✅ تسجيل في `history/YYYY-MM-DD.md` (Append-only — لا تعديل سطور قديمة)

```
Quick Fix < Correct Architecture
عند التعارض: اختر دائماً الـ Architecture الصحيح حتى لو أخذ وقتاً أطول.
```
