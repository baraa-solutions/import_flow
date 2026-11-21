# WP-1.7 EXW Freight: Real Wiring, Removal of Invented Fallback & API Status Exposure

## 1. Summary of Deliverables
1. **Production Settlement Wiring (`modules/financial_settlement/actual_settlement_service.py`):**
   - Connected `sync_exw_freight_accrual` directly into `aggregate_shipment_invoices_service` (the core service serving `/invoices-aggregation/{import_file_id}` and `/calculate-actual-landed-cost/{import_file_id}`).
   - Strictly idempotent: repeated calls produce no duplicate accrual lines.
   - Sourced exclusively from awarded RFQ quotation (`FreightRFQRequest` -> `FreightQuotationItem`) or confirmed booking (`ShipmentBooking`) via `resolve_awarded_freight_estimate`.
   - Labeled `[ESTIMATED]` with `is_estimated=True`.
   - Automatically replaced and purged when an actual forwarder invoice is registered.
   - When no quote exists, does NOT fabricate an estimated line; leaves freight amount at 0.0 and emits warning `XCHK_EXW_FREIGHT_BLANK`.
2. **Elimination of Fabricated 2% Deemed Freight Fallback (`modules/financial_settlement/landed_cost_simulation_service.py`):**
   - Completely deleted synthetic fallback formula `total_fob_egp * (deemed_freight_pct / 100.0)` from line 326.
   - When no source exists for an importer-pays incoterm (EXW/FOB/FCA/FAS), returns an explicit "freight unknown" state (`freight_egp = 0.0`, `freight_status = "MISSING"`), breakdown source `"نولون الشحن غير محدد (Missing Freight)"`, and warning `XCHK_EXW_FREIGHT_BLANK`.
   - Non-importer-pays incoterms (CIF, CFR, etc.) remain untouched with `freight_status = "NOT_APPLICABLE"` and `freight_egp = 0.0` (freight is seller-paid).
3. **API & Response Schema Exposure of `freight_status`:**
   - Added optional additive field `freight_status: Optional[str] = Field("MISSING", description="Freight status: ACTUAL, ESTIMATED, MISSING, or NOT_APPLICABLE")` across:
     - `InvoicesAggregationResponse`
     - `ActualLandedCostCalculationResponse`
     - `EstimatedLandedCostSimulationResponse`
   - Added `is_estimated: bool = Field(False, description="Whether this invoice line is an estimated accrual")` to `AggregatedInvoiceItemSchema`.
   - Implemented helper `determine_freight_status(incoterm, existing_expenses, db, import_file_id)` in `exw_freight_accrual.py` and exported through `service.py`.

## 2. Fabricated-Figure Sites Identified & Removed
| File | Symbol / Line | Previous Behavior | WP-1.7 Remediated Behavior |
|---|---|---|---|
| `modules/financial_settlement/landed_cost_simulation_service.py` | `simulate_estimated_landed_cost_service:326` | Fabricated `freight_egp = total_fob_egp * (deemed_freight_pct / 100.0)` (default 2% of FOB) | Removed. Queries `resolve_awarded_freight_estimate`. If missing: `freight_egp = 0.0`, `freight_status = "MISSING"`, warning `XCHK_EXW_FREIGHT_BLANK`. |
| `modules/financial_settlement/actual_settlement_service.py` | `aggregate_shipment_invoices_service:926-967` | Inline partial accrual without `freight_status` or `XCHK_EXW_FREIGHT_BLANK` warning emission | Replaced with `sync_exw_freight_accrual`, `determine_freight_status`, and `freight_status` exposure. |
| `tests/unit/test_pl08_estimated_landed_cost_simulation.py` | `test_estimated_landed_cost_basic:253` | Expected fabricated `20000.0` (2% of 1M FOB) | Updated to assert `total_freight_egp == 0.0`, `freight_status == "MISSING"`, and warning present. |

## 3. Reference Shipment Impact (Before vs After)
**Reference Shipment Facts:**
- Importer: SCAS FOR CONSTRUCTION AND FINISHING (Tax ID: 528153439)
- Exporter: Suzhou Yuheng Textile Co., Ltd.
- Commercial Invoice: YH20260901-3, USD 39,820.00, Incoterm EXW
- Customs Rate: 48.00 EGP/USD -> Total FOB = 1,911,360.00 EGP
- B/L NBCY2609067: Freight section blank, Delivery Agent Vertex Express

| Stage / Scenario | Before WP-1.7 | After WP-1.7 |
|---|---|---|
| **Simulation (No quote registered)** | Total Freight = **38,227.20 EGP** (Fabricated 2% deemed)<br>Status: Implicit deemed | Total Freight = **0.00 EGP**<br>Status: `MISSING`<br>Warning: `XCHK_EXW_FREIGHT_BLANK`<br>Source: `نولون الشحن غير محدد (Missing Freight)` |
| **Simulation / Settlement (With Vertex Express Awarded Quote $2,800 USD @ 48.0)** | Settlement ignored quote unless called via isolated mock test; simulation lacked booking check | Total Freight = **134,400.00 EGP**<br>Status: `ESTIMATED`<br>Label: `[ESTIMATED]`<br>Source: Awarded quote |
| **Settlement (Actual Forwarder Invoice Arrives $2,850 USD @ 48.0)** | Manual intervention needed to prevent duplicate deemed/estimated lines | Total Freight = **136,800.00 EGP**<br>Status: `ACTUAL`<br>Estimated line purged automatically |

## 4. Test Verification
- `tests/unit/test_wp17_exw_freight.py`: 8/8 passed
- `tests/unit/test_exw_freight_accrual.py`: 16/16 passed
- `tests/unit/test_pl08_estimated_landed_cost_simulation.py`: 4/4 passed
- `tests/integration/test_batch1_reference_shipment_e2e.py`: 1/1 passed
- `tests/unit/test_financial_settlement.py`: 29/29 passed
- Total: 58/58 tests passing green.
- Guardrails PR-gate: Passed (0 schema drift, single Alembic head `31d07e809725`).
