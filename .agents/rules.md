# ImportFlow ERP — shared engineering instructions

Start at [AGENTS.md](../AGENTS.md). Read the following rules explicitly when the client does
not import them. The numbered references below preserve the existing section numbers.

## SECTION 0 — Project context

[AGENTS.md](../AGENTS.md) defines the stack, languages, database safety and skill locations.

## SECTION 1 — Hard limits

[GUARDRAILS.md](rules/GUARDRAILS.md) owns protected operations, owner approval and the PR gate.
Apply [R-01 through R-06](rules/core-engineering-rules.md) in every session.

## SECTION 2 — Workflow

[AI_WORKFLOW.md](rules/AI_WORKFLOW.md) owns session isolation, Git, local execution, tests and review.
For external review tasks also apply [TASK_INTAKE.md](rules/TASK_INTAKE.md).
A merge does not authorize tagging, deleting branches or removing worktrees.

## SECTION 3 — Core rules

[CORE_RULES.md](rules/CORE_RULES.md) owns architecture, validation, security, localization and audit fields.

## SECTION 4 — Domain rules

Read [DOMAIN_RULES.md](rules/DOMAIN_RULES.md) before lifecycle, customs, landed cost, freight,
master data or packaging work. Do not change financial logic without owner approval.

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
// Use the current tokens in frontend/lib/core/theme/app_theme.dart.
AppTheme.cobalt    // Primary
AppTheme.emerald   // Success
AppTheme.crimson   // Danger
AppTheme.orange    // Warning
AppTheme.charcoal  // Dark headers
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

- عند التفويض المسموح به، خصّص لكل منفّذ فرعًا ومساحة عمل مستقلين. لا تشغّل اختبارات ثقيلة بالتوازي.
- لا يلمس أي agent ملفات خارج نطاق مهمته المحددة.
- كل agent يلتزم بـ Zero-Trust Audit قبل إعلان الانتهاء.
- **ليس لنا علاقة بمهام Trello** — العمل فقط على الكود والملفات المحددة.
- لا تعارض بين agents على نفس الملف — قسّم الملفات مسبقاً.

---

# 🏗️ SECTION 8 — PRE-BUILD & TESTING SUITE

For release work apply [production-gate](skills/production-gate/SKILL.md), the
[distribution runbook](../docs/UPDATE_DISTRIBUTION_RUNBOOK.md) and R-04 through R-06.
Run `python scripts/ci/pre_deploy_gate.py --target backend` or `--target client` at the documented stage.
A checklist or local diagnostic alone cannot approve a release. Track 1 leaves versions and packaging untouched.

# 📋 SECTION 9 — Task completion

Follow [AI_WORKFLOW.md sections 5–7](rules/AI_WORKFLOW.md). Report actual results and any
outstanding gates. Update documentation as needed and append to the daily history.
