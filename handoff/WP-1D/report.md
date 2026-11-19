# WP-1D Report: EXW with Blank Freight (Warning + Estimated Accrual)

## A. Current State & Findings
- **Audit in `cross_checker.py` (lines 303-318):**
  Previously, if an incoterm was in `['FOB', 'EXW', 'FCA', 'FAS']`, the code only checked for a conflict if `freight_term` contained `'PREPAID'`. If `freight_term` was blank/None/empty, it fell into the `else:` branch, setting `incoterm_conflict = False` and reporting a PASS status without raising any warnings.
- **Accrual Gap:**
  If an EXW/FOB shipment lacked a registered freight invoice, landed cost calculations lacked the buyer-borne ocean freight expense unless manually entered, or would require synthetic estimation.
- **Decision:** Partially covered -> Implemented dedicated blank freight validation rule + strict estimated accrual synchronization.

## B. Implementation
1. **Rule File:** `modules/smart_document_upload/exw_freight_rules.py`:
   - `check_blank_freight(incoterm, freight_term, has_freight_invoice=False) -> Optional[Dict[str, Any]]`:
     Evaluates `blank_freight_with_importer_pays(incoterm, freight_term)` from `modules.common.incoterm_freight_rules`.
     If true and no freight invoice is registered, emits finding `XCHK_EXW_FREIGHT_BLANK` with severity `warning`.
2. **Accrual Service:** `modules/financial_settlement/exw_freight_accrual.py`:
   - `resolve_awarded_freight_estimate(db, import_file_id)`:
     Queries `FreightRFQRequest` -> `FreightQuotationItem` (winning quotation `selected_quotation_id`), falling back to `ShipmentBooking.total_freight_cost_usd` / `cost_charges_data`.
     Returns real amount and currency; **NEVER** invents figures. Returns `None` if unquoted.
   - `has_actual_freight_invoice(db, import_file_id, existing_expenses)`:
     Verifies if a real (non-estimated) freight invoice exists in expenses or `LogisticsServiceInvoice`.
   - `sync_exw_freight_accrual(db, import_file_id, incoterm, existing_expenses)`:
     - If actual freight invoice exists: removes any estimated accrual line (`EST-FRT-ACCRUAL`).
     - If incoterm is CIF/CFR (exporter pays): removes any estimated accrual line.
     - If incoterm is EXW/FOB and no actual invoice exists:
       - If awarded quote found: creates/updates `invoice_number: "EST-FRT-ACCRUAL"`, `category: "Freight"`, `bucket: "Freight"`, `is_estimated: True`.
       - If no awarded quote found: does **not** fabricate numbers; leaves expenses unmodified.

## C. Tests
- `tests/unit/test_exw_freight_accrual.py`: 10/10 passed (100% green).
  - EXW + blank freight + no invoice -> warning emitted.
  - EXW + blank freight + actual invoice exists -> silent.
  - EXW + COLLECT -> silent.
  - CIF + blank freight -> silent.
  - Awarded quote resolution from RFQ / Booking verified.
  - Accrual line auto-generation with awarded quote.
  - Accrual line auto-replacement upon arrival of actual freight invoice.
  - Strict preservation of data (never fabricating estimates when quote absent).

## D. Risks & Mitigation
- **Risk:** Premature accrual blocking settlement closure.
  - **Mitigation:** Marked clearly with `is_estimated: True`, invoice number `EST-FRT-ACCRUAL`, and notes specifying it is an estimate from the awarded quote. It is replaced automatically when an actual invoice is entered.
