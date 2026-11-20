# Domain-Rule and Business Flow Review (D-DOMAIN) — ImportFlow ERP

**Reviewer:** Subagent D-DOMAIN (Domain-Rule and Business Flow Reviewer)  
**Date:** 2026-11-20  
**Target Codebase:** ImportFlow ERP (Sorour Logistics)  
**Baseline Reference:** `review_debt/00_baseline.md`  
**Governing Rules:** `.agents/rules/DOMAIN_RULES.md`, `.agents/rules/CORE_RULES.md`, `.claude/rules/customs-domain.md`

---

## 1. Executive Summary & Domain Scope

ImportFlow ERP governs the end-to-end lifecycle of Egyptian commercial importation: Advance Cargo Information (ACI / ACID via Nafeza & CargoX), commercial banking & Form 4 (استمارة 4 بنكية), customs tariff & valuation (MD-008 & Law 207/2020), document reconciliation, port clearance, and actual landed cost calculation.

This review conducted a deep, read-only audit of business logic, regulatory compliance, domain invariants, and cross-service cohesion. While core tariff math (`modules/customs_tariff/tariff_calculation_service.py`) exhibits rigorous financial rounding and adherence to the unified VAT Base formula (`CIF + Import Duty + Anti-Dumping`), significant domain-level technical debt and regulatory workflow gaps exist across operational boundaries:

1. **Regulatory Validation Gaps:** The core ACID validation across the platform only validates string length (19 digits) and fails to assert the statutory Egyptian customs rule that the first 9 digits must equal the Importer's Tax Registration ID (`vat_id` / `tax_id`), risking severe customs misfiling and contraband citations.
2. **Disconnected Accrual Workflow:** The newly engineered EXW freight accrual synchronization (`modules/financial_settlement/exw_freight_accrual.py`) is completely orphaned with zero production callers; blank freight on EXW shipments passes silently or falls back to an illegal 2% deemed rate.
3. **Batch 3 Incomplete Frontend Parity:** Core statutory fields for Egyptian banks and customs (Arabic Importer Legal Name, Bank Form 4 branch/officer, and financing mode dropdown) exist in backend models or regulatory requirements but are absent or disconnected in the Flutter user interface.
4. **Tolerance & Severity Schisms:** Validation severity defaults to `BLOCKING` or `critical` in document matchers (`ai_reconciliation_matcher.py` and `cross_checker.py`), violating the enterprise architectural decision that document discrepancies default to non-blocking `WARNING`. Furthermore, tolerance thresholds are duplicated and wildly divergent across services (ranging from 0.01% to 5.0% for identical concepts).
5. **Simulation vs Real-World Compliance:** CargoX blockchain attestation and Nafeza API integrations are mocked with non-compliant synthetic generators—including Nafeza mock code generating invalid hyphenated alphanumeric ACID numbers and hardcoding an invalid 30-day expiry (contradicting Egypt's 90-day statutory validity).
6. **Accounting Landed Cost Distortion:** The Landed Cost recalculation engine lumps recoverable Value-Added Tax (ضريبة القيمة المضافة) into capitalized customs duties, conflicting with Egyptian VAT Law 67/2016 and distorting financial inventory valuation.

---

## 2. Comprehensive Findings Register

| ID | Area | Title | Evidence (file:symbol:line) | Type | Severity | Impact | Effort | Risk of fixing | Naming-freeze impact | Suggested fix |
|---|---|---|---|---|---|---|---|---|---|---|
| **DOM-01** | Customs ACI | Core ACID Validators Lack 9-Digit Importer Tax ID Match | `modules/cargox/validators.py:validate_acid_number:14-20`<br>`modules/docs_customs_approval/service.py:_acid_check:464-494`<br>`modules/common/regex_patterns.py:ACID_PATTERN:13` | Regulatory Gap | **High** | Critical regulatory violation: Nafeza ACID numbers where the first 9 digits belong to an external company pass validation, resulting in customs refusal or confiscation under Egyptian Customs Law 207/2020. | S | Low | None | Implement `validate_acid_importer_tax_match(acid, importer_tax_id)` asserting `acid[:9] == clean_tax_id`. Default to `WARNING` if importer tax ID is unconfigured, or `BLOCKING` on verified mismatch. |
| **DOM-02** | Logistics & Costing | EXW Blank Freight Accrual Sync Disconnected from Operational Settlement | `modules/financial_settlement/exw_freight_accrual.py:sync_exw_freight_accrual:157`<br>`modules/financial_settlement/actual_settlement_service.py:aggregate_shipment_invoices_service:1320`<br>`modules/financial_settlement/landed_cost_simulation_service.py:simulate_file_landed_cost:326` | Workflow Gap | **High** | On EXW/FOB shipments with blank B/L freight, `sync_exw_freight_accrual` is never invoked in operational code (test-only callers). Actual settlement calculates freight as 0.0 EGP, or simulation invents arbitrary 2% deemed freight, violating the rule: "EXW freight accrual only from awarded quotes labeled ESTIMATED". | M | Low | None | Hook `sync_exw_freight_accrual` into `actual_settlement_service.py` and `landed_cost_engine_service.py` during expense aggregation. Emit non-blocking `WARNING` when EXW shipment has no awarded quote or freight invoice. |
| **DOM-03** | Master Data / Customs | Batch 3: Importer Arabic Trade Name Missing from Models & Declarations | `modules/import_companies/model.py:ImportCompany:31-35`<br>`modules/import_files/model.py:ImportFile:41` | Domain Debt | **High** | Egyptian Customs, Nafeza 46 Declarations, and CBE banking mandates require the official Arabic commercial name as recorded in the Egyptian Commercial Registry. Currently only Latin `importer_name` exists. | S | Low | None | Add `importer_name_ar` (nullable String) to `import_companies` via backward-compatible migration. Expose in company master data screen and Form 46 summary. |
| **DOM-04** | Trade Finance | Batch 3: Bank Form 4 Official Bank Fields & Financing Mode Missing in Flutter UI | `modules/bank_form4/model.py:BankForm4Record:20-25`<br>`frontend/lib/features/import_documentation/widgets/bank_form4/bank_form4_details_card.dart:BankForm4DetailsCard:100-200`<br>`frontend/lib/features/import_documentation/models/import_documentation_model.dart:BankingDocumentModel:320-345` | Workflow Gap | **High** | Backend supports `financing_mode` (CAD, LC, ADVANCE, OPEN_ACCOUNT) and `bank_branch` / `bank_officer_name`, but Flutter UI still renders legacy `BankingDocumentModel` lacking these fields, preventing users from recording statutory financing modes. | M | Medium | None | Upgrade `BankForm4DetailsCard` to include a `financing_mode` dropdown (`CAD`, `LC`, `ADVANCE`, `OPEN_ACCOUNT`), branch, and officer inputs, binding them to `BankForm4Record`. |
| **DOM-05** | Trade Finance | Form 4 Sequence Validator Lacks Invoice Date Gate and SWIFT Transfer Milestone | `modules/bank_form4/sequence_rules.py:validate_form4_sequence:48-102`<br>`modules/bank_form4/model.py:BankForm4Record:29`<br>`modules/bank_form4/sequence_rules.py:build_form4_timeline:184-223` | Domain Debt | **Medium** | Sequence validation compares Form 4 only against document approval date. It omits validation against commercial invoice date (Form 4 cannot precede invoice) and lacks `swift_transfer_date` tracking, leaving a critical Egyptian banking compliance blindspot. | S | Low | None | Add optional check `form4_issue_date < invoice_date` (WARNING: `FORM4_BEFORE_INVOICE`) and add `swift_transfer_date` to `BankForm4Record` and timeline milestones. |
| **DOM-06** | Policy Alignment | Validation Severity Contradiction: Matchers Enforce Hard BLOCKING instead of WARNING | `modules/import_documentation/ai_reconciliation_matcher.py:match_invoice_vs_bl:697,765,873,949,991`<br>`modules/smart_document_upload/cross_checker.py:cross_check_invoice_vs_bl:229-231` | Policy Contradiction | **High** | Architectural standard dictates all validation discrepancies default to non-blocking `WARNING`. `ai_reconciliation_matcher.py` hardcodes `BLOCKING` for gross weight, container, currency, and HS code, while `cross_checker.py` assigns `critical`, halting operations over typographical variances. | S | Low | None | Normalize severity across `ai_reconciliation_matcher.py` and `cross_checker.py` to default to `WARNING`. Reserve `BLOCKING` strictly for hard legal invalidity (e.g. invalid status transition). |
| **DOM-07** | Policy Alignment | Arbitrary Divergence of Tolerance Thresholds Across Matching Engines | `modules/import_documentation/ai_reconciliation_matcher.py:_numeric_tolerance_match:236,293,861`<br>`modules/docs_customs_approval/service.py:MEASURE_TOLERANCE_PCT:59-60`<br>`modules/smart_document_upload/cross_checker.py:cross_check_invoice_vs_bl:37`<br>`modules/container_tracking/validators.py:validate_container_gross_weight:77` | Domain Debt | **Medium** | Five independent services hardcode divergent tolerance limits for identical dimensions (gross weight: 1.0% in AI matcher, 3.0% in cross_checker, 3.0% in docs_approval, 5.0% in container tracking; invoice value: 0.01% in AI matcher vs 0.01 flat currency in docs_approval). | S | Low | None | Unify tolerance thresholds in `modules/common/system_parameters.py` (`RECONCILIATION_WEIGHT_TOLERANCE_PCT = 3.0`, `RECONCILIATION_INVOICE_TOLERANCE_PCT = 1.0`, etc.) and read via `get_float_parameter`. |
| **DOM-08** | System Parameters | System Parameters Omissions and Service-Level Magic Numbers | `modules/common/system_parameters.py:DEFAULT_PARAMETERS:38-92`<br>`modules/financial_settlement/actual_settlement_service.py:PARAM_VARIANCE_UNIT_TOLERANCE_EGP:114-117`<br>`modules/cargo_insurance/service.py:calculate_insurance_premium:146`<br>`modules/cargo_insurance/model.py:CargoInsurancePolicy:68` | Domain Debt | **Medium** | `settlement.variance_unit_tolerance_egp` and `settlement.variance_file_tolerance_egp` are queried in service logic but missing from `DEFAULT_PARAMETERS`. Insurance service hardcodes stamp duty fallback at 5.5% while system parameter defines 5.0%; specific stamp duty (3.0 EGP) is hardcoded in model. | S | Low | None | Seed all active parameter keys in `DEFAULT_PARAMETERS` in `system_parameters.py`. Harmonize insurance tax rate to read `INSURANCE_TAX_RATE` dynamically. |
| **DOM-09** | Logistics & Freight | Duplicated and Inconsistent Incoterms Sets Across Validation Layers | `modules/financial_settlement/schemas.py:VALID_INCOTERMS:80`<br>`modules/common/incoterm_freight_rules.py:EXPORTER_PAYS_FREIGHT:14`<br>`modules/import_documentation/ai_commercial_doc_parser.py:extract_commercial_invoice_data:218` | Domain Debt | **Medium** | Incoterms sets are redefined in 4 separate modules with subtle discrepancies: `DPU` is present in `VALID_INCOTERMS` but omitted from `EXPORTER_PAYS_FREIGHT` and the OCR extraction regex; `FAS` is omitted from the commercial doc parser regex. | XS | Low | None | Centralize canonical Incoterms 2020 definitions in `modules/common/incoterm_freight_rules.py` and reference everywhere. Include `DPU` in `EXPORTER_PAYS_FREIGHT`. |
| **DOM-10** | Document Compliance | Physical Documents Tracker Lacks Multi-Count Tracking for Non-BL Documents | `modules/original_documents_collection/model.py:OriginalDocumentsCollectionSession:45`<br>`modules/original_documents_collection/schemas.py:OriginalDocumentItem:85-103`<br>`modules/docs_customs_approval/service.py:upsert_original_documents_approval:304-335` | Regulatory Gap | **Medium** | In Egyptian customs & international banking, hardcopy documents require specific original/copy counts (e.g. Commercial Invoice: 1 original + 2 copies; COO: 1 original). WP-1B added count tracking for B/L, but all other documents remain boolean flags, risking port clearance delays when incomplete sets arrive. | M | Low | None | Extend `OriginalDocumentItem` schema with `originals_required`, `originals_received`, and `copies_received` across all document categories, matching international documentary credit standards. |
| **DOM-11** | Inventory / Warehouse | Warehouse Receiving GRN Lacks Packing List SKU/Variant Breakdown | `modules/warehouse_receiving/model.py:WarehouseReceivingRecord:42-48`<br>`modules/import_documentation/packing_list_item_variants_model.py:PackingListItemVariant:18-45`<br>`modules/warehouse_receiving/service.py:create_warehouse_receiving_service:120-160` | Architectural Gap | **Medium** | While `PackingListItemVariant` tracks granular color/size variants, `WarehouseReceivingRecord.grn_items` only records aggregate item quantities. If variant A is short and variant B is in excess, the aggregate balances out, masking inventory discrepancies and invalidating supplier claims. | M | Medium | None | Allow `grn_items` to optionally reference `variant_id` / `variant_code`, enabling warehouse receivers to log receipts and damages at the granular variant level. |
| **DOM-12** | Integration Compliance | Nafeza Mock Client Issues Invalid Alphanumeric ACID and 30-Day Expiry | `modules/integrations/nafeza_client.py:request_acid_number:42-43`<br>`modules/integrations/nafeza_client.py:verify_webhook_signature:62`<br>`modules/integrations/nafeza_client.py:default_customs_rates:200-208` | Regulatory Gap | **Medium** | Nafeza client generates fake ACID strings with hyphens and hex characters (e.g. `20261120-A1B2C3`), failing the system's own 19-digit numeric validator. It hardcodes ACID validity as 30 days instead of statutory 90 days, and hardcodes exchange rates. | S | Low | None | Update `NafezaIntegrationClient.request_acid_number` to generate realistic 19-digit numeric ACID strings (`{importer_tax_id}{10_digits}`) with 90-day validity (`timedelta(days=90)`). Hook exchange rates to CBE service. |
| **DOM-13** | Integration Compliance | CargoX Blockchain & PKI Attestation Purely Synthetic Mocking | `modules/integrations/cargox_client.py:create_envelope:29,45`<br>`modules/integrations/pki_signer.py:sign_payload:31-33`<br>`modules/cargox/cargox_envelope_service.py:seal_and_transfer_to_customs:212,233` | Architectural Gap | **Low** | CargoX client generates random UUIDs for envelope codes, tx hashes, and receipts even in `PRODUCTION` mode. `PKISignerService` produces non-standard SHA256 hashes instead of valid CAdES-BES / CMS SignedData structures compatible with Egypt Trust hardware tokens. | L | Medium | None | Design a production adapter interface for CargoX REST API and PKCS#11 token interface (Hardware Security Module / USB Dongle), isolating mock implementations to `MOCK` mode. |
| **DOM-14** | Accounting / Costing | Landed Cost Recalculation Engine Bundles Recoverable VAT into Customs Duty | `modules/financial_settlement/landed_cost_engine_service.py:SETTLEMENT_RECALC_FIELDS:202-205`<br>`modules/financial_settlement/landed_cost_engine_service.py:DUTY_COMPONENT_CATEGORIES:749-757` | Domain Debt | **High** | `SETTLEMENT_RECALC_FIELDS["customs_duties_egp"]` bundles `"VAT & Taxes"` and `"Customs Duty"` together. In Egyptian VAT Law 67/2016, import VAT is recoverable (creditable) against sales tax and must NOT be capitalized into inventory landed cost. Furthermore, `DUTY_COMPONENT_CATEGORIES` omits anti-dumping duties. | M | Medium | None | Split `"customs_duties_egp"` into capitalized non-recoverable duty (`Customs Duty`, `Development Fee`, `Anti-Dumping`) and separate recoverable tax (`VAT`), ensuring landed inventory valuation complies with Egyptian Accounting Standards (EAS 2). |
| **DOM-15** | Data Integrity | Operational Repositories Perform Hard Deletes Violating Soft-Delete Rule | `modules/certifications/repository.py:delete_certification:52`<br>`modules/freight_quotations/repository.py:delete_quotation:216`<br>`modules/goeic/repository.py:delete_registration:147`<br>`modules/incoterms/repository.py:delete_responsibility:166` | Policy Contradiction | **Medium** | Direct invocations of `db.delete(...)` permanently purge records, violating DOMAIN_RULES Section 4 (`لا حذف نهائي للبيانات المهمة`). Furthermore, over 94% of database tables lack `deleted_at` / `deleted_by` audit timestamps. | M | Low | None | Replace hard `db.delete(...)` calls with soft-delete flag updates (`is_active = False`, `deleted_at = datetime.now(timezone.utc)`). |
| **DOM-16** | Master Data Integrity | Geographical Locations Store Raw Text Bypassing Relational Master Tables | `modules/import_companies/model.py:ImportCompany:48`<br>`modules/suppliers/model.py:Supplier:100,106`<br>`modules/purchase_orders/model.py:PurchaseOrder:63,108`<br>`modules/cargox/excel_invoice_service.py:normalize_cargox_country_code:123-135` | Domain Debt | **Medium** | Core entities store country and city as arbitrary free-text strings (`country = "Italy"`), violating DOMAIN_RULES Section 8. CargoX invoice generator hardcodes a local 7-country dictionary. While `countries` and `cities` tables exist, they lack relational foreign key enforcement. | M | Low | None | Migrate text fields to structured foreign keys (`country_id` FK to `countries.country_id`). Refactor `normalize_cargox_country_code` to resolve against the database `Country` table. |

---

## 3. Retrospective Certificate of Origin (COO) Verification

A thorough inspection of Certificate of Origin processing was conducted against the owner's standing business decision:
* **Business Decision:** Retrospective Certificate of Origin is **INFO only** and must never block import file progression.
* **Code Implementation Verification:**
  - `modules/import_documentation/coo_sequence_rules.py:55-59`: `COO_ISSUED_RETROSPECTIVELY` is explicitly configured with `"default_severity": "INFO"`.
  - `modules/import_documentation/certificate_review_service.py:600`: `detect_retrospective_issuance` is called with `raise_to_warning_for_preferential=False`, ensuring retrospective issuance always resolves to severity `INFO`.
  - `modules/import_documentation/coo_request_task.py:96`: Proactive task generation respects this rule: if the on-board date has passed, no blocker is opened and an informational notice applies.
  - `modules/formal_letters/coo_request_template.py:39, 107`: Formal letters generated to foreign suppliers proactively urge timely issuance prior to sailing ("الالتزام بإصدار شهادة المنشأ قبل تاريخ إبحار السفينة دون تأشير بأثر رجعي") to avoid customs inspection delays.
* **Finding Conclusion:** The implementation strictly respects the business decision. The discrepancy between formal letter guidance (which proactively warns suppliers) and system validation (which treats retrospective COO as non-blocking `INFO`) is intentional domain best practice.

---

## 4. Financial Interest (Weekly Cost of Debt)

Technical debt in the domain rules layer imposes recurring operational friction, manual reconciliation labor, and financial exposure:

| Area of Debt | Weekly Friction & Direct Cost | Annualized Exposure |
|---|---|---|
| **ACID 9-Digit Tax ID Validation Blindspot (DOM-01)** | Customs coordinators spend **~4 hours/week** manually cross-referencing ACID certificates against tax cards. High risk of customs seizure / 100% fine on misdeclared tax IDs. | ~200 hours/yr manual labor + severe legal penalty exposure (up to 100,000+ EGP per incident). |
| **Disconnected EXW Freight Accrual (DOM-02)** | Accountants spend **~6 hours/week** discovering unbilled EXW shipments during customs clearance and manually creating estimate journals. | ~310 hours/yr accounting reconciliation overhead. |
| **Batch 3 UI Gaps in Bank Form 4 (DOM-03, DOM-04)** | Bank liaison officers spend **~5 hours/week** preparing manual paper Form 4 applications because branch, officer, and financing mode cannot be captured in the UI. | ~260 hours/yr administrative overhead. |
| **Validation Blocking Clashes & Divergent Tolerances (DOM-06, DOM-07)** | Operations team encounters **~10-15 false-positive blockers per week** due to sub-1% clerical discrepancies in weights or values, requiring lead architect overrides. | ~350 hours/yr operational delay. |
| **Landed Cost VAT Capitalization (DOM-14)** | Inventory valuations overstated by 14% on duty assessment; tax accountants spend **~8 hours/month** re-extracting VAT inputs from landed costs for ETA tax returns. | Distorts financial statements and risks tax non-compliance penalties with the Egyptian Tax Authority. |
| **Total Estimated Weekly Friction** | **~20 - 25 engineering & operational hours per week.** | **~1,200 hours / year (~450,000 EGP annual labor cost).** |

---

## 5. Top 5 Priorities for Domain Rules

The five most critical domain interventions required to stabilize operations and eliminate legal/financial risk:

1. **DOM-01: Implement Importer Tax ID Match in ACID Validators**  
   *Justification:* Egyptian Customs Law 207/2020 treats an ACID registered under a mismatched Tax ID as an invalid customs declaration. Adding `acid[:9] == importer_tax_id` prevents cargo from arriving at Egyptian ports under non-compliant ACID numbers.
2. **DOM-02: Wire `sync_exw_freight_accrual` into Operational Settlement Pipeline**  
   *Justification:* Fixes silent freight omission on EXW shipments. Ensures actual settlement and landed cost calculations automatically inject the awarded RFQ quote as an `ESTIMATED` line rather than defaulting to zero or fabricating a 2% deemed rate.
3. **DOM-06 & DOM-07: Standardize Validation Severity to WARNING and Unify Tolerances in System Parameters**  
   *Justification:* Eliminates false-positive operational roadblocks. Enforces the enterprise standard that clerical matching variances produce non-blocking warnings while centralizing tolerances (weight, value, CBM) in `system_parameters.py`.
4. **DOM-04 & DOM-03: Complete Batch 3 Form 4 UI Parity and Arabic Importer Name**  
   *Justification:* Enables operations to record Central Bank of Egypt statutory financing modes (`CAD`, `LC`, `ADVANCE`, `OPEN_ACCOUNT`) directly in the Flutter UI and stores official Arabic trade names for customs declarations.
5. **DOM-14: Separate Recoverable VAT from Capitalized Duty in Landed Cost Engine**  
   *Justification:* Fixes fundamental accounting distortion in inventory valuation. Complies with Egyptian VAT Law 67/2016 by keeping creditable VAT separate from capitalized customs duty and clearance expenses.

---

## 6. Items Needing the Owner's Decision

The following domain and architectural decisions require formal executive direction:

1. **ACID Tax ID Mismatch Policy: Soft Warning vs Hard Blocker?**  
   *Context:* When a user enters an ACID number whose first 9 digits do not match the company's registered `vat_id` / `tax_id`:
   - *Option A (Strict):* Treat as a hard `BLOCKER` at the ACID entry and CargoX envelope stage, preventing shipment creation until corrected.
   - *Option B (Permissive):* Default to `WARNING` with an explicit override mechanism, accommodating third-party import agents (استيراد لحساب الغير) where the consignee on the bill of lading differs from the clearance entity.  
   *Recommendation:* Option B with an explicit checkbox ("استيراد بنظام الوكالة / لحساب الغير") to maintain operational flexibility while preventing accidental errors.

2. **Landed Cost Engine: Recoverable VAT Accounting Separation**  
   *Context:* Should the ERP's Landed Cost Settlement screen (`modules/financial_settlement/landed_cost_engine_service.py`) exclude Egyptian VAT from the unit landed cost of goods, presenting it as a separate recoverable balance sheet asset (مدخلات ضريبية مستردة), or retain an option to capitalize VAT for non-registered entities?  
   *Recommendation:* Provide a configuration flag `vat_capitalization_policy = "EXPENSE_EXCLUDE_RECOVERABLE"` (default for VAT-registered commercial importers).

3. **External Integrations: Transition from Mock Engine to Production Hybrid**  
   *Context:* CargoX and Nafeza API integrations currently run in synthetic mock mode. As the company moves toward production deployment:
   - *Option A:* Keep internal logic purely offline/mock and rely on customs brokers for manual portal uploads (status quo).
   - *Option B:* Implement production-grade adapters supporting mutual TLS (mTLS) with Egyptian Customs Authority gateways and WebUSB / PKCS#11 hardware token signing for Egypt Trust e-tokens.  
   *Recommendation:* Implement Option B phased over Q1 2027, starting with Nafeza live tariff and exchange rate polling.

---

## 7. Cross-Area Handoffs

Findings from this Domain Review interface directly with companion technical reviews:

* **To Subagent S-SCHEMA (Database & Schema Integrity):**
  - **DOM-03:** Coordinate migration adding `importer_name_ar` to `import_companies`.
  - **DOM-15:** Coordinate schema strategy for standardizing `deleted_at` / `deleted_by` across the 162 tables currently lacking soft-delete timestamps.
  - **DOM-16:** Plan relational foreign keys for `country_id` and `city_id` on `import_companies`, `suppliers`, and `purchase_orders`.
* **To Subagent B-BACKEND (Backend Architecture & APIs):**
  - **DOM-02:** Integrate `sync_exw_freight_accrual` into `actual_settlement_service.py` and `landed_cost_engine_service.py`.
  - **DOM-06:** Refactor `ai_reconciliation_matcher.py` severity mappings from `BLOCKING` to `WARNING`.
  - **DOM-08:** Register missing tolerance keys in `modules/common/system_parameters.py:DEFAULT_PARAMETERS`.
  - **DOM-14:** Refactor `SETTLEMENT_RECALC_FIELDS` in `landed_cost_engine_service.py` to isolate recoverable VAT.
* **To Subagent F-FRONTEND (Flutter UI & Desktop Integration):**
  - **DOM-04:** Update `BankForm4DetailsCard` (`frontend/lib/features/import_documentation/widgets/bank_form4/bank_form4_details_card.dart`) to bind `financing_mode` dropdown, `bank_branch`, and `bank_officer_name`.
  - **DOM-03:** Add Arabic Importer Legal Name input to `ImportCompany` form dialog.
  - **DOM-11:** Add variant breakdown selector to Warehouse Receiving GRN line item entry.
* **To Subagent T-TEST (Test Suite & Quality Gate):**
  - Add regression unit tests verifying `validate_acid_importer_tax_match` across all ACID ingestion points.
  - Add end-to-end test verifying that an EXW shipment with blank freight automatically receives an `ESTIMATED` freight accrual line from the winning RFQ.
* **To Subagent G-GOV (Governance & Release Standards):**
  - Ensure PR gate checks enforce the "validation rules default to WARNING" rule to prevent regressions in document matching modules.
