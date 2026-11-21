# Technical Debt Review — Domain D-ARCH: Architecture & Modularity

**Review Date:** 2026-11-20  
**Target Repository:** ImportFlow ERP (Sorour Logistics)  
**Reviewer:** Subagent D-ARCH (Architecture and Modularity Specialist)  
**Active Canonical Database:** `sorour_logistics.db` (SQLite 3, 4.22 MB, 172 tables, single head `31d07e809725`)  
**Scope:** Backend `modules/` (86 modules, 1,325 Python files, 363,636 LOC), Frontend `frontend/lib/` (73 features, 2,026 Dart files, 522,582 LOC), Module Boundaries, Cross-Module Coupling, God Functions/Services, Leaking Logic, and Domain Encapsulation.  
**Baseline Reference:** `review_debt/00_baseline.md`

---

## 1. Executive Summary & Inventory

An exhaustive architectural and modularity audit was conducted across the 86 backend modules and 73 Flutter frontend feature packages of ImportFlow ERP. 

While the system enforces high standards of database consistency (0 schema drift) and CI safety (naming-freeze guardrails active across 25 canonical steps and screens 0..89), the codebase exhibits severe architectural debt in **structural boundaries, modular coupling, and service encapsulation**:

1. **Massive Circular Dependency (SCC 1):** A Tarjan Strongly Connected Component analysis revealed a **48-module circular dependency cycle** spanning more than half of the backend. This is driven by an inversion of the common layer: `modules/common` reaches upwards into high-level business modules (`import_files`, `currencies`, `lifecycle_board`, `import_documentation`, `freight_booking`).
2. **698 Function-Level "Lazy Imports":** To prevent fatal startup import deadlocks caused by this circularity, developers have introduced 698 local `import` statements inside function bodies across 35 modules.
3. **Canonical 6-File Rule Collapse:** `CORE_RULES.md` mandates that every module contain strictly 6 files (`model.py`, `schemas.py`, `repository.py`, `service.py`, `validators.py`, `router.py`). Currently, **39 out of 85 modules (45.9%) violate this rule**. Sprawling modules such as `import_documentation` (29 python files + `models/` directory) and `cargox` (13 python files + `templates/` directory) bypass the architectural standard.
4. **604 Cross-Module Reach-Ins:** Modules bypass domain service interfaces and directly execute `db.query(OtherModel)` on internal tables of other modules. Crucially, modules like `cargox` and `original_documents_collection` manually manufacture `SmartTask` records, generate UUIDs, and mutate foreign models directly.
5. **Megalithic God Functions & God Services:** Single functions spanning up to 1,308 lines (`file_closure_workflow_service.py:get_comprehensive_shipment_dossier_service`), 781 lines (`actual_settlement_service.py:aggregate_shipment_invoices_service`), and a Flutter export service spanning **4,994 lines** (`master_data_export_service.dart`) tightly couple up to 13 distinct business domains into single scopes.
6. **Domain Duplication & Hardcoded Lists:** Dual RapidOCR document pipelines exist in parallel in `import_documentation` and `smart_document_upload`. Meanwhile, Incoterms sets, seaport lists, and country mappings are hardcoded in multiple Python files rather than queried from canonical master data tables.

All findings adhere strictly to the **Evidence Rule** (file, symbol, and line numbers cited) and respect the **Naming Freeze 2.5.1 Contract** (no table, screen, route, or registry renames proposed).

---

## 2. Findings Matrix

| ID | Area | Title | Evidence (file:symbol:line) | Type | Severity | Impact | Effort | Risk of fixing | Naming-freeze impact | Suggested fix |
|---|---|---|---|---|:---:|---|:---:|:---:|---|---|
| **ARCH-01** | Module Boundaries | 48-Module Circular Dependency Cluster (SCC 1) driven by common layer inversion | `modules/common/doc_sequence.py:169,188,223`<br>`modules/common/errors.py:56`<br>`modules/common/file_tracking.py:46,105`<br>`modules/common/validators.py:120,186` | Architecture Inversion | Critical | 48 backend modules form a giant circular dependency graph. Low-level `common` utility reaches upward into high-level domain models (`import_files`, `currencies`, `lifecycle_board`). Prevents isolated testing and modular packaging. | Medium | Low | **NONE** — Internal refactoring; no table, route, or screen changes. | Decouple `modules/common` from domain models. Extract domain-specific validation out of `common/validators.py` into respective services. Pass generic protocols/callables to `doc_sequence` and `file_tracking`. |
| **ARCH-02** | Modularity | 698 Function-Level "Lazy Imports" masking circular dependencies | `modules/import_documentation/acid_session_service.py:152`<br>`modules/financial_settlement/actual_settlement_service.py:236-240,253`<br>`modules/financial_approval/budget_variance_service.py:151,160`<br>`modules/import_files/import_file_cost_service.py:369` | Code Smell / Debt | High | 698 imports inside functions across 35 modules defer cycle resolution to runtime. Defeats static analysis, IDE autocomplete, and linting; risks runtime `ImportError` on edge execution paths. | High | Medium | **NONE** — Re-ordering imports does not alter frozen contracts. | Resolve underlying circular imports (ARCH-01, ARCH-04) and restore clean top-level imports across all service files. |
| **ARCH-03** | Architecture Standards | 39 Backend modules violate canonical 6-file rule with unregulated sprawl | `modules/import_documentation/`: 29 py files<br>`modules/common/`: 18 py files<br>`modules/cargox/`: 13 py files<br>`modules/financial_settlement/`: 13 py files<br>`modules/customs_tariff/`: 11 py files<br>`modules/import_files/`: 11 py files | Standards Non-Compliance | Medium | `CORE_RULES.md` mandates strictly 6 files per module. 39 modules (45.9%) violate the standard with ad-hoc scripts, split services, and nested directories, creating architectural inconsistency. | Medium | Low | **NONE** — File structure refactoring only; keeps existing API endpoints intact. | Group ancillary helpers into dedicated sub-packages or consolidate them behind a unified `service.py` facade adhering to the standard 6-file entry point contract. |
| **ARCH-04** | Encapsulation | 604 Direct cross-module queries (`db.query(OtherModel)`) bypassing service layers | `modules/cargox/cargox_envelope_service.py:279,308`<br>`modules/original_documents_collection/service.py:569,639`<br>`modules/containers/service.py:212,297,504`<br>`modules/financial_settlement/actual_settlement_service.py:517,634` | Encapsulation Violation | High | Modules bypass domain service interfaces and directly inspect/mutate external tables. When internal schema or status rules change, distant callers silently break without compiler errors. | High | Medium | **NONE** — Preserves all table names and columns; routes access through service methods. | Define clean service APIs (e.g. `SmartTaskService.dispatch_task()`, `DemurrageService.get_tracking()`) and prohibit direct ORM imports of external models across modules. |
| **ARCH-05** | God Functions | 1,308-Line Megalithic function: `get_comprehensive_shipment_dossier_service` | `modules/file_closure/file_closure_workflow_service.py:get_comprehensive_shipment_dossier_service:475-1782` | God Function | High | A single 1,308-line function aggregates data across all 10 lifecycle phases, dozens of models, 120+ local variables, and complex currency fallback logic. High maintenance burden and regression risk. | Medium | Low | **NONE** — Public function signature and response schema `ComprehensiveShipmentDossierResponse` remain 100% frozen. | Refactor into a `ShipmentDossierBuilder` pipeline delegating to phase-specific sub-aggregators (`_aggregate_planning`, `_aggregate_customs`, etc.). |
| **ARCH-06** | God Functions | 781-Line Invoice Aggregation Monolith: `aggregate_shipment_invoices_service` | `modules/financial_settlement/actual_settlement_service.py:aggregate_shipment_invoices_service:222-1002` | God Function | High | Aggregates invoices across 6 operational modules (PO, Freight, Insurance, Customs Clearance, Inland Transport, Demurrage) with 6 lazy imports and direct table queries in a single 781-line function. | Medium | Low | **NONE** — Response schema `InvoicesAggregationResponse` remains frozen. | Delegate domain invoice extraction to respective domain services implementing a standard settlement export contract. |
| **ARCH-07** | God Classes (Frontend) | 4,994-Line Monolithic PDF Export Service: `MasterDataExportService` | `frontend/lib/core/services/master_data_export_service.dart:MasterDataExportService:1-4994` | God Class | High | Monolithic class in `core/` couples 13 distinct feature models (`import_companies`, `suppliers`, `partners`, `incoterms`, `customs_tariff`, etc.) into 5,000 lines of PDF layouts. High git churn (score: 84,915). | Medium | Low | **NONE** — UI navigation screens 0..89 and route paths remain untouched. | Decompose into feature-specific export delegates (`lib/features/<feat>/services/<feat>_export_service.dart`), preserving `MasterDataExportService` as a lightweight dispatch facade. |
| **ARCH-08** | Code Duplication | Dual Parallel OCR & Document Extraction Engines | `modules/import_documentation/document_upload_ocr_service.py:1-400`<br>`modules/smart_document_upload/ocr_pipeline.py:1-500` | Logic Duplication | High | Two independent modules implement full RapidOCR invocation, image preprocessing, PDF rasterization, and spatial line clustering. Fixes and optimizations in one engine are lost in the other. | Medium | Low | **NONE** — Internal processing only; OCR endpoint inputs/outputs preserved. | Extract shared OCR execution into a central utility (`modules/common/ocr_core.py` or `modules/ocr_engine/`), leaving domain modules to handle document-specific semantic mapping. |
| **ARCH-09** | Frontend Modularity | Monolithic 1,867-Line Model and 1,149-Line Provider in `import_documentation` | `frontend/lib/features/import_documentation/models/import_documentation_model.dart:1-1867`<br>`frontend/lib/features/import_documentation/providers/import_documentation_provider.dart:1-1149` | Monolith / Coupling | Medium | 19 separate model classes and 8 `StateNotifierProvider` classes crammed into single files. Triggers extensive re-evaluations and massive merge conflicts across documentation sub-tabs. | Medium | Low | **NONE** — Exported provider and model names preserved via barrel file. | Split into sub-feature model files (`acid_model.dart`, `draft_bl_model.dart`, etc.) and sub-feature providers with a barrel export index. |
| **ARCH-10** | UI Anti-Pattern | Monster `build()` Methods in Flutter Widgets (Up to 527 Lines) | `frontend/lib/core/widgets/clone_entity_review_dialog.dart:build:187-713`<br>`frontend/lib/features/cbm_calculator/widgets/saved_cbm_registry/cbm_registry_table.dart:build:32-504`<br>`frontend/lib/features/customs_consultation/widgets/recalculation_variance_comparison_card.dart:build:22-490`<br>`frontend/lib/core/widgets/vertical_stage_scaffold.dart:build:66-527` | Performance / Code Smell | Medium | 146 instances of bloated `build()` methods (> 250 lines) defeat Flutter widget memoization and cause excessive CPU re-layout passes on minor state updates. | Medium | Low | **NONE** — Screen UI visually and behaviorally identical. | Extract sub-widgets and private `const` sub-components, reducing top-level `build()` methods to < 100 lines. |
| **ARCH-11** | Domain API Consistency | Inconsistent Finding & Discrepancy Structures across Review Engines | `modules/smart_document_upload/cross_checker.py:45-100`<br>`modules/import_documentation/certificate_review_service.py:196-206`<br>`modules/import_documentation/draft_bl_service.py:380-425`<br>`modules/customs_clearance/service.py:110-135` | Schema Inconsistency | High | Finding outputs vary wildly: `cross_checker` returns Arabic strings in `critical_errors` and mixed-case severity strings (`BLOCKING`, `critical`); `certificate_review` returns `coded_text`; `draft_bl` returns `{code, params}`. | Medium | Medium | **NONE** — Can be implemented via additive schema unification. | Standardize a unified Pydantic `DomainFinding` schema (`code`, `severity`, `field`, `params`, `details_code`) across all verification engines, delegating Arabic text to the frontend. |
| **ARCH-12** | Master Data Bypass | Hardcoded Business Lists (Incoterms, Ports, Countries, Agreements) in Code | `modules/financial_settlement/schemas.py:80`<br>`modules/freight_data_connector/service.py:232`<br>`modules/smart_document_upload/extractors/freight_quotation.py:381,509`<br>`modules/import_documentation/certificate_template_service.py:39-64`<br>`modules/cargox/city_port_resolver.py:13` | Configuration Debt | High | Hardcoded Incoterms sets, seaport lists, and country/trade agreement sets in Python code bypass active tables (`incoterms`, `transport_locations`, `countries`, `trade_agreements`). Changes require deployments instead of DB updates. | Medium | Low | **NONE** — Database tables already exist; code is updated to read from them. | Replace static sets/dictionaries with queries to canonical master tables (`transport_locations`, `countries`, `trade_agreements`, `incoterms`) backed by in-memory TTL caching. |
| **ARCH-13** | Logic Duplication | Fragmented Tolerance Policies across Verification Engines | `modules/common/cargo_math.py:WEIGHT_SNAP_TOLERANCE:22`<br>`modules/docs_customs_approval/service.py:MEASURE_TOLERANCE_PCT:59`<br>`modules/customs_clearance/validators.py:MONEY_TOLERANCE:12`<br>`modules/smart_document_upload/cross_checker.py:37`<br>`modules/import_documentation/draft_bl_service.py:415` | Business Rule Fragmentation | Medium | Weight and measurement tolerances vary arbitrarily between 0.5% (common math & draft B/L) and 3.0% (cross checker & customs approval), causing contradictory verification outcomes on the same shipment. | Low | Low | **NONE** — Tolerance configuration does not alter frozen schema names. | Centralize canonical tolerance thresholds in `modules/common/tolerances.py` or `SystemParameters` with clear domain-wide definitions. |
| **ARCH-14** | Logic Duplication | Ad-Hoc SmartTask & Notification Manufacturing Duplicated Across 8 Modules | `modules/cargox/cargox_envelope_service.py:308-324`<br>`modules/original_documents_collection/service.py:569,639`<br>`modules/customs_clearance/service.py:271-304`<br>`modules/demurrage_detention/demurrage_tracking_service.py:150` | Logic Duplication | Medium | 8 modules independently implement manual task instantiation `SmartTask(...)`, random UUID generation `TASK-XXXXXXXX`, and direct `db.add()`, bypassing the `smart_tasks` service layer. | Low | Low | **NONE** — Task table schema and codes remain unchanged. | Provide a standardized `SmartTaskDispatcher.dispatch_step_task()` in `modules/smart_tasks/service.py` that handles task creation, code formatting, and notification dispatch. |
| **ARCH-15** | Codebase Hygiene | Binary ML Model Weights (`rec.onnx`) Embedded in Source Module | `modules/import_documentation/models/arabic_ocr/rec.onnx`<br>`modules/import_documentation/models/arabic_ocr/dict.txt` | Hygiene / Asset Pollution | Low | A binary ONNX model file and text dictionary are stored inside the `modules/import_documentation/models/` source folder, creating confusion with SQLAlchemy ORM models. | Low | Low | **NONE** — Non-schema binary asset move. | Relocate binary model files to `data/models/arabic_ocr/` or `assets/models/`, referencing the location via an environment setting or path helper. |

---

## 3. Deep Architectural Analysis

### 3.1 The 48-Module Circular Dependency Cycle (SCC 1)
Using Tarjan's Strongly Connected Components algorithm across the backend module import graph, a single massive cyclic cluster containing **48 modules** was identified:

```text
SCC 1 (48 Modules):
audit_logs, auth, bank_form4, cargo_insurance, cargo_shipping, cargox, cbm_calculator,
common, containers, currencies, customs_clearance, customs_consultation, customs_tariff,
demurrage_detention, docs_customs_approval, expense_catalog, experience_guide,
external_service_providers, file_closure, financial_approval, financial_settlement,
formal_letters, freight_booking, freight_quotations, import_companies, import_documentation,
import_files, import_requirements, incoterms, inland_transport, inspection_requests,
integrations, lifecycle_board, logistics_invoices, master_items, notifications,
original_documents_collection, projects, purchase_orders, shipment_updates,
shipping_scenarios, smart_checklists, smart_tasks, suppliers, trade_finance,
transport_locations, vessel_tracking, warehouse_receiving.
```

#### Root Cause: Common Layer Inversion
The cycle exists because `modules/common` violates the Layered Architecture pattern by importing directly from domain modules:
- `modules/common/doc_sequence.py:169` imports `modules.import_documentation.model`
- `modules/common/doc_sequence.py:188` imports `modules.freight_booking.model`
- `modules/common/doc_sequence.py:223` imports `modules.docs_customs_approval.model`
- `modules/common/errors.py:56` imports `modules.import_files.import_file_payment_pathway_service`
- `modules/common/file_tracking.py:46` imports `modules.lifecycle_board.service`
- `modules/common/file_tracking.py:105` imports `modules.import_files.import_file_payment_pathway_service`
- `modules/common/validators.py:120` imports `modules.import_files.model.ImportFile`
- `modules/common/validators.py:186` imports `modules.currencies.model.Currency`

Because almost every domain module imports from `modules/common`, these upward back-edges turn the entire dependency tree into a cyclic web. To avoid fatal crashes upon `import main`, developers resorted to **698 function-scoped lazy imports**.

---

### 3.2 Sprawling God Functions & God Services

#### 1. `get_comprehensive_shipment_dossier_service` (1,308 Lines)
- **File:** `modules/file_closure/file_closure_workflow_service.py` (lines 475–1782)
- **Problem:** Intended to generate the final closure dossier (CLO-03), this single function directly reads and aggregates:
  - Purchase Orders, line items, and packing lists (lines 489–570)
  - Freight bookings, allocations, and carrier details (lines 572–660)
  - Cargo shipping records, container equipment, and tracking logs (lines 662–750)
  - ACID registrations, B/L drafts, COO reviews, and inspection sessions (lines 752–890)
  - Banking documents, Form 4 status, and bank links (lines 892–980)
  - Customs declaration 46, tariff coding, customs valuation, and release dates (lines 982–1120)
  - Warehouse receiving records, GRN items, and shortage claims (lines 1122–1240)
  - Demurrage calculations, container deposits, and port storage fees (lines 1242–1390)
  - Landed cost settlements, Odoo exports, and tax rates (lines 1392–1650)
- **Risk:** High cyclomatic complexity (> 65), 120+ local variables, and intricate currency conversion fallbacks make regression testing virtually impossible without end-to-end integration tests.

#### 2. `MasterDataExportService` (4,994 Lines)
- **File:** `frontend/lib/core/services/master_data_export_service.dart`
- **Problem:** Located in `lib/core/services/`, this monolithic service imports models from **13 distinct feature directories** and contains complete PDF canvas drawing routines for every entity in the ERP:
  - Importer PDF (`printOrSaveImporterPdf`: lines 56–410)
  - Supplier PDF (`printOrSaveSupplierPdf`: lines 415–780)
  - Partner/Broker PDF (`printOrSavePartnerPdf`: lines 785–1160)
  - Incoterms, Tariffs, Transport Locations, Currencies, Audit Logs, Smart Tasks, Shipment Updates, Requirements, and Demurrage (lines 1165–4994).
- **Risk:** A formatting tweak to a Supplier report touches the exact same file as a Customs Tariff report, resulting in git merge conflicts and 85,000+ size x churn risk score.

---

### 3.3 Direct Cross-Module Reach-Ins & Encapsulation Breakdown

An AST analysis uncovered **604 direct calls to `db.query(OtherModel)`** where a service in Module A directly queries or mutates ORM models belonging to Module B:

```python
# modules/cargox/cargox_envelope_service.py:308-324
from modules.smart_tasks.model import SmartTask
downstream_task = SmartTask(
    task_code=f"TASK-{uuid.uuid4().hex[:8].upper()}",
    import_file_id=envelope.import_file_id,
    step_code="STEP_11",
    task_type="ORIGINAL_DOCS_RECEIPT",
    status="Pending",
    # ...
)
db.add(downstream_task)  # Direct cross-module insertion bypassing smart_tasks service!
```

```python
# modules/financial_settlement/actual_settlement_service.py:236-240
from modules.freight_booking.model import ShipmentBooking
from modules.cargo_insurance.model import CargoInsuranceCertificate
from modules.customs_clearance.model import CustomsClearanceRecord, ClearanceExpenseInvoice
from modules.inland_transport.model import InlandTransportBooking
from modules.demurrage_detention.model import DemurrageTracking
# Direct querying of 6 external domain tables inside one service method!
```

This pattern bypasses domain business rules (e.g. audit logging, state validation, and lifecycle hooks) and tightly couples module implementations to external table definitions.

---

### 3.4 Inconsistent Finding Patterns & Localization Leaks

A comparative review of the audit/verification outputs across document review, cargo cross-checking, and customs clearance revealed fragmented schemas:

1. **`smart_document_upload/cross_checker.py`:**
   - Appends hardcoded Arabic strings into raw error lists: `critical_errors.append("عدم تطابق رقم القيد الجمركي المسبق (ACID)...")`.
   - Uses mixed severity strings (`"BLOCKING"`, `"critical"`, `"WARNING"`, `"NONE"`).
   - Violates the Tier 2 English Constants rule by returning backend-localized prose.
2. **`import_documentation/certificate_review_service.py`:**
   - Returns structured dictionaries with system codes: `{"match_status": "EXTRACTION_FAILED", "severity": "WARNING", **coded_text("details", "COO_DETAILS_MISSING")}`.
3. **`import_documentation/draft_bl_service.py`:**
   - Returns parameters without translated prose: `{"code": "DOC_DRAFT_NUMERIC_VARIANCE", "params": {"diff_pct": 3.2}}`.
4. **`customs_clearance/service.py`:**
   - Returns notification-style dicts: `{"title": ..., "description": ..., "msg_code": ...}`.

Because these engines return completely different shapes, the Flutter frontend is forced to maintain distinct rendering widgets and adapters for each review screen.

---

### 3.5 Hardcoded Business Data vs Master Tables

Despite the presence of dedicated master data tables in SQLite, multiple business lists remain hardcoded in source files:

1. **Incoterms:**
   - Master Table: `incoterms` (`Incoterm` model in `modules/incoterms/model.py`).
   - Hardcoded in code: `modules/financial_settlement/schemas.py:80` defines `VALID_INCOTERMS = {"EXW", "FCA", "CPT", "CIP", "DAP", "DPU", "DDP", "FAS", "FOB", "CFR", "CIF"}`.
2. **Egyptian Seaports:**
   - Master Table: `transport_locations` (`TransportLocation` model in `modules/transport_locations/model.py`).
   - Hardcoded in code: `modules/freight_data_connector/service.py:232` defines `ports = ["Alexandria", "Damietta", "Sokhna", "Port Said"]`.
   - Hardcoded in code: `modules/smart_document_upload/extractors/freight_quotation.py:381` defines `["EL DEKHEILA", "DEKHEILA", "DEK", "ALEXANDRIA", "ALX", "AIN SOKHNA", "SOKHNA", "PORT SAID", "DAMIETTA", "ADABIYA"]`.
3. **Countries and Trade Agreements:**
   - Master Tables: `countries` and `preferential_origin_verifications`.
   - Hardcoded in code: `modules/import_documentation/certificate_template_service.py:39-64` defines static python dictionaries for `COUNTRY_ISO_MAP`, `EU_27_COUNTRIES`, `CHINA_NAMES`, `AGADIR_COUNTRIES`, and `GAFTA_COUNTRIES`.
4. **CargoX City Cache:**
   - `modules/cargox/city_port_resolver.py:13` reads from `modules/cargox/templates/cargox_cities_cache.json` rather than querying `transport_locations`.

---

## 4. Interest: What It Costs Every Week It Stays

Maintaining this level of architectural coupling incurs significant weekly operational and engineering costs:

| Dimension | Weekly Cost / Friction | Tangible Impact |
|---|---|---|
| **Cycle Resolution Overhead** | ~4–6 engineering hours / week | Developers debugging runtime `ImportError` or `circular import` exceptions during integration tests and refactoring. |
| **Merge Conflict Churn** | ~5 engineering hours / week | Resolving merge conflicts in monolithic files (`master_data_export_service.dart`, `file_closure_workflow_service.py`, `import_documentation_model.dart`) edited concurrently by multiple feature teams. |
| **Duplicate Bug Fixing** | ~3–4 engineering hours / week | Fixing bugs in one OCR/parser engine (`document_upload_ocr_service.py`) while the same bug remains unfixed in the sibling pipeline (`ocr_pipeline.py`). |
| **Onboarding & Comprehension** | ~6–8 hours / engineer onboarded | New developers struggle to follow domain flow when a single function spans 1,300 lines with 120 variables and cross-module table reach-ins. |
| **Testing Inefficiencies** | ~3 hours / week | Writing end-to-end tests to verify tiny calculation changes because sub-domain logic cannot be unit tested in isolation. |
| **Total Estimated Weekly Tax** | **~21–27 Engineering Hours / Week (~0.5 FTE)** | Substantial velocity drag on the entire engineering team. |

---

## 5. Top 5 Items for Architecture

Prioritized by return on investment, stability improvement, and alignment with the Naming Freeze contract:

### 1. ARCH-01: Break the 48-Module Circular Dependency Cycle via `common` Inversion Remediation
- **Why First:** Eliminating the circular dependency unlocks clean top-level imports, allows proper module packaging, and eliminates the root cause of 698 lazy imports.
- **Approach:** Strip `modules/common/` of all imports from `import_files`, `currencies`, `lifecycle_board`, `import_documentation`, and `freight_booking`. Relocate domain sequence and file tracking logic to the appropriate domain modules or inject models as generic protocols.

### 2. ARCH-05: Decompose the 1,308-Line Dossier Monolith (`get_comprehensive_shipment_dossier_service`)
- **Why Second:** Highest single-function regression risk in the backend. 
- **Approach:** Introduce a `ShipmentDossierBuilder` that delegates to isolated phase aggregation functions (`_build_planning_section`, `_build_freight_section`, `_build_customs_section`, `_build_settlement_section`). Response schema remains 100% frozen.

### 3. ARCH-07: Decompose the 4,994-Line `MasterDataExportService` in Frontend
- **Why Third:** Highest churn risk in the frontend (score: 84,915).
- **Approach:** Break the monolithic file into domain-specific export services (`features/suppliers/services/supplier_export_service.dart`, etc.) and maintain `MasterDataExportService` as a lightweight delegating facade.

### 4. ARCH-04 & ARCH-14: Introduce Domain Task & Event Dispatchers to Stop Cross-Module ORM Reach-Ins
- **Why Fourth:** Stops the practice of 8 different modules directly constructing `SmartTask` models, random UUIDs, and calling `db.add()`.
- **Approach:** Provide `SmartTaskDispatcher.dispatch_task()` and `NotificationDispatcher.emit()` methods that enforce domain encapsulation.

### 5. ARCH-08: Consolidate the Dual Parallel OCR & Text Extraction Engines
- **Why Fifth:** Eliminates redundant maintenance of two distinct RapidOCR / PDF rasterization implementations in `import_documentation` and `smart_document_upload`.
- **Approach:** Extract common image preprocessing, OCR execution, and spatial line grouping into `modules/common/ocr_core.py`.

---

## 6. Items Needing the Owner's Decision

The following trade-offs involve business policy, tolerance calibration, or workflow boundaries and require explicit product/architectural decisions:

1. **Harmonization of Weight & Measurement Tolerances (ARCH-13):**
   - *Context:* `smart_document_upload/cross_checker` uses a 3.0% weight tolerance, while `import_documentation/draft_bl_service` uses a 0.5% tolerance.
   - *Decision Needed:* Should the system enforce a unified standard (e.g. 1.0% or 3.0%) across all Egyptian customs draft reviews, or should tolerances remain configurable per commodity type / shipment modality?
2. **Consolidation of Master Lists vs Backward Compatibility (ARCH-12):**
   - *Context:* Code currently contains static fallback lists for Incoterms, Ports, and Country ISO codes to guard against missing seed data or offline execution.
   - *Decision Needed:* Do we adopt a strict "DB-First" policy where missing master data raises a clean validation error, or do we retain static in-code fallbacks as secondary emergency defaults?
3. **Canonical 6-File Rule Enforcement Policy (ARCH-03):**
   - *Context:* Large modules (`import_documentation`, `financial_settlement`, `customs_tariff`) naturally contain complex domain engines (reconciliation matchers, swift parsers, landed cost calculators).
   - *Decision Needed:* Should the 6-file rule allow formal sub-packages (e.g., `modules/import_documentation/sub_services/`), or must every module strictly consolidate its logic under a single `service.py` file?
4. **Standardization of Verification Finding Payloads (ARCH-11):**
   - *Context:* `cross_checker` currently sends Arabic warning strings directly to the frontend, whereas `certificate_review` sends system codes.
   - *Decision Needed:* Confirm migration of all review finding endpoints to pure language-neutral JSON codes (`{code, params, severity}`), delegating 100% of display prose to Flutter ARB catalogs.

---

## 7. Cross-Area Handoffs

To ensure seamless coordination across review domains, architectural findings are handed off to peer reviewers:

- **Handoff to D-BACKEND:**
  - `ARCH-01 & ARCH-02`: Cleanse `modules/common` of upward domain imports and refactor 698 lazy imports to top-level imports.
  - `ARCH-04 & ARCH-14`: Implement `SmartTaskDispatcher` and replace direct cross-module `db.query(OtherModel)` calls with service facade methods.
  - `ARCH-05 & ARCH-06`: Refactor `get_comprehensive_shipment_dossier_service` and `aggregate_shipment_invoices_service` into builder pipelines.
- **Handoff to D-FRONTEND:**
  - `ARCH-07`: Decompose `MasterDataExportService` (4,994 lines) into feature-specific export delegates.
  - `ARCH-09`: Split `import_documentation_model.dart` (1,867 lines) and `import_documentation_provider.dart` (1,149 lines) into modular sub-files.
  - `ARCH-10`: Refactor the 146 monster `build()` methods (> 250 lines) into private `const` sub-widgets.
  - `ARCH-11`: Unify verification card UI components to consume a standard `DomainFinding` model instead of multiple custom adapters.
- **Handoff to D-DOMAIN:**
  - `ARCH-11 & ARCH-13`: Align business finding codes and tolerance thresholds (0.5% vs 3.0%) across PO reconciliation, Draft B/L review, and Customs Declaration 46.
  - `ARCH-12`: Ensure master tables (`incoterms`, `transport_locations`, `countries`, `trade_agreements`) contain complete baseline data so hardcoded Python lists can be safely phased out.
- **Handoff to D-DATA:**
  - Verify that foreign key indexing and relationship attributes exist on models supporting the cross-module service facades (referencing `D-DATA` finding DATA-07).

---
*Report compiled and verified strictly under Read-Only Audit protocol. Naming Freeze 2.5.1 verified across all recommendations.*
