# Work Package A3: Characterization Goldens Review & Verification

- **Package:** WP-A3 (Characterization Goldens)
- **Engineer:** WP-A3 Subagent
- **Date:** 2026-11-22
- **Status:** Complete & Verified Green

---

## A. Current State with File:Line Evidence

### 1. The 4 Failures in `tests/unit/test_phase09_characterization.py`
Running `pytest tests/unit/test_phase09_characterization.py` resulted in 4 failures out of 13 tests:
- `test_simulation_golden_with_defaults` (`tests/unit/test_phase09_characterization.py:255-256`)
- `test_actual_landed_cost_golden[Value-Based]` (`tests/unit/test_phase09_characterization.py:291-298`)
- `test_actual_landed_cost_golden[Weight-Based]` (`tests/unit/test_phase09_characterization.py:291-298`)
- `test_actual_landed_cost_golden[Equal]` (`tests/unit/test_phase09_characterization.py:291-298`)

#### Evidence in Codebase:
1. **Removal of 2% Deemed Freight Fallback (WP-1.7):**
   - File: `modules/financial_settlement/landed_cost_simulation_service.py:323-331`
   - Implementation:
     ```python
     # REMOVED 2% DEEMED FREIGHT FALLBACK (WP-1.7):
     # When no awarded quote or booking exists, return an explicit "freight unknown" state (0.0 flagged MISSING)
     # plus the XCHK_EXW_FREIGHT_BLANK warning. NEVER fabricate total_fob_egp * 0.02.
     freight_egp = 0.0
     freight_src = "نولون الشحن غير محدد (Missing Freight)"
     freight_status = "MISSING"
     has_freight_doc = False
     messages.append(_message("XCHK_EXW_FREIGHT_BLANK", severity="warning", incoterm=incoterm_code))
     ```
   - Prior to WP-1.7, simulations on importer-pays shipments (e.g. FOB) without an awarded quote or booking invented `total_fob_egp * 0.02` (2% deemed freight = `20,000.00 EGP` / `$400.00 USD`). Under WP-1.7, fabricating freight numbers was abolished, defaulting to `0.00 EGP` flagged `MISSING` with warning `XCHK_EXW_FREIGHT_BLANK`.

2. **Actual Landed Cost Suppression of Phantom Freight Variances:**
   - File: `modules/financial_settlement/actual_settlement_service.py:868-874`
   - Implementation:
     ```python
     # Baseline shows "no estimate" (None) when freight is MISSING (WP-1.7)
     if getattr(sim, "freight_status", None) == "MISSING" or (
         sim.total_freight_egp == 0.0 and getattr(sim, "incoterm", "FOB") in IMPORTER_PAYS_FREIGHT
     ):
         est_freight = None
     else:
         est_freight = sim.total_freight_egp
     ```
   - When estimated freight is `None`, lines 1020–1024 set `estimated_egp = None`, `variance_egp = None`, `variance_pct = None` for the Freight category.
   - The stale golden `GOLDEN_ACTUAL` asserted `('Freight', 15000.0, 1, 20000.0, -5000.0, -25.0)` derived from the deleted 2% fabricated baseline.
   - Downstream header variances also changed accordingly:
     - `estimated_total_expenses_egp`: `310768.75` -> `290768.75` (difference = `20000.00`)
     - `expenses_variance_egp`: `-105768.75` -> `-85768.75`
     - `expenses_variance_pct`: `-34.03%` -> `-29.5%`
     - `estimated_total_landed_cost_egp`: `1310768.75` -> `1290768.75`
     - `landed_variance_egp`: `-135768.75` -> `-115768.75`
     - `landed_variance_pct`: `-10.36%` -> `-8.97%`
     - `estimated_markup_factor`: `1.3108` -> `1.2908`

### 2. The 21st Draft B/L Matrix Field in `test_phase03a_characterization.py`
- File: `modules/import_documentation/draft_bl_service.py:358`
  ```python
  ("shipped_on_board_date", "تاريخ الشحن على المتن (On-Board Date)", "Shipped On-Board Date", "Final Booking", False, "date", "Shipping Provider")
  ```
- File: `tests/unit/test_phase03a_characterization.py:251-253`
  ```python
  assert len(res["comparison_matrix"]) == 21
  assert "shipped_on_board_date" in m
  ```
- The Draft B/L review specification defines 21 fields comparing draft documents against system booking data.
- When `shipped_on_board_date` is not provided in draft inputs, it produces:
  - `match_status = "MISSING_IN_DRAFT"`
  - `severity = "WARNING"` (non-critical, `is_critical = False`)
  - `source_entity = "Final Booking"`
  - `details_code = "DOC_DRAFT_FIELD_MISSING"`

---

## B. Decision (Confirmed/Partial/Not an issue)

**Decision: Confirmed.**

1. **Phase 09 Golden Failures:**
   - Every difference between actual execution and `GOLDEN_SIM_DEFAULTS` / `GOLDEN_ACTUAL` is 100% mathematically accounted for by the removal of the 2% invented deemed freight default (`20,000.00 EGP` / `$400.00 USD`) in WP-1.7.
   - All other 8 expense categories (`Marine Insurance`, `Customs Duties`, `VAT & Taxes`, `Customs Clearance & Brokerage`, `Port & Terminal Handling`, `Inland Transport`, `Banking & Form 4 Fees`, `Inspection & Administrative`), item fob allocations, and Odoo journal export totals (`279283.83 EGP`) remain completely identical.
   - The test assertions were outdated relative to the agreed WP-1.7 business rule: "never fabricate freight; flag as MISSING and suppress false baseline variances". Updating these goldens is the correct and intended action.

2. **Phase 03a 21st Field:**
   - The addition of `shipped_on_board_date` to the comparison matrix (bringing the field count to 21) was an intentional domain upgrade under Draft B/L review standards (WP-2A / WP-1.7).
   - Its behavior strictly adheres to non-critical date comparison rules (`match_type="date"`, `is_critical=False`).
   - Pinning this 21st field explicitly and adding negative discrepancy coverage ensures long-term regression safety.

---

## C. Minimal Implementation

### 1. `tests/unit/test_phase09_characterization.py`
- Updated `GOLDEN_SIM_DEFAULTS`:
  - `expenses`: `('Ocean/Air Freight', 0.0, 0.0, 'USD', 'Value-Based')`
  - `header`: total freight `0.0`, total expenses `290768.75`, total landed cost `1290768.75`, markup `1.2908` (`29.08%`).
  - `items`: line item freight allocation `0.0`, total allocated expenses updated from `212111.25`/`98657.5` to `197111.25`/`93657.5`.
- Updated `GOLDEN_ACTUAL` across all three allocation preferences (`Equal`, `Value-Based`, `Weight-Based`):
  - `categories`: `('Freight', 15000.0, 1, None, None, None)` reflecting suppressed estimate/variance when freight estimate is `MISSING`.
  - `header`: estimated expenses `290768.75`, expense variance `-85768.75` (`-29.5%`), estimated landed cost `1290768.75`, landed variance `-115768.75` (`-8.97%`), estimated markup `1.2908`.
- Added negative regression test `test_simulation_and_actual_missing_freight_negative`.

### 2. `tests/unit/test_phase03a_characterization.py`
- Pinned `shipped_on_board_date` status in `test_05_draft_bl_compare_golden_matrix`:
  ```python
  assert (m["shipped_on_board_date"]["match_status"], m["shipped_on_board_date"]["severity"]) == ("MISSING_IN_DRAFT", "WARNING")
  assert m["shipped_on_board_date"]["source_entity"] == "Final Booking"
  ```
- Added comprehensive negative test `test_05b_draft_bl_shipped_on_board_date_mismatch_negative`.

---

## D. Tests Including Negative Tests

### Negative Test 1: Missing Freight State & Variance Suppression (`test_phase09_characterization.py`)
```python
def test_simulation_and_actual_missing_freight_negative(db):
    """Negative test for WP-1.7: When no freight RFQ or booking exists, simulation must not invent
    deemed freight (2% fallback removed), must emit XCHK_EXW_FREIGHT_BLANK warning, and actual landed
    cost must report None for freight variance rather than computing variance against fabricated figures."""
    imp = seed_shipment(db, cbm=(12.0, 4.0))
    sim_res = simulate_estimated_landed_cost_service(db, imp.import_file_id, None)
    assert sim_res.total_freight_egp == 0.0
    msg_codes = [m.code for m in sim_res.messages]
    assert "XCHK_EXW_FREIGHT_BLANK" in msg_codes

    seed_actual_sources(db, imp)
    act_res = calculate_actual_landed_cost_service(
        db, imp.import_file_id, ActualLandedCostCalculationRequest(allocation_preference="Value-Based")
    )
    frt_cat = next(c for c in act_res.categories_breakdown if c.category == "Freight")
    assert frt_cat.actual_egp == 15000.0
    assert frt_cat.estimated_egp is None
    assert frt_cat.variance_egp is None
    assert frt_cat.variance_pct is None
```

### Negative Test 2: Shipped On-Board Date Mismatch & Unparseable Input (`test_phase03a_characterization.py`)
```python
def test_05b_draft_bl_shipped_on_board_date_mismatch_negative(db, monkeypatch):
    """Negative test for 21st Draft B/L field (shipped_on_board_date):
    When draft on-board date differs from system booking on-board date, or when an invalid date is provided,
    verify that MISMATCH_MINOR and WARNING severity are raised, and the field is included in revision report."""
    sys_data = dict(_SNAPSHOT)
    sys_data["shipped_on_board_date"] = "2026-03-01"
    monkeypatch.setattr(service, "_build_system_bl_snapshot", lambda _db, _fid: sys_data)

    # 1. Date mismatch (2026-03-10 vs 2026-03-01)
    res_mismatch = service.compare_draft_bl_service(
        db,
        DraftBLComparisonRequest(
            import_file_id=1,
            draft_fields={
                "shipper": "abcdefghij",
                "consignee": "abcdefghij",
                "booking_no": "BK-777",
                "acid_number": ACID_19,
                "total_gross_weight_kg": 1000.0,
                "total_net_weight_kg": 1000.0,
                "shipped_on_board_date": "2026-03-10",
            },
        ),
    )
    m_diff = {r["field_key"]: r for r in res_mismatch["comparison_matrix"]}
    assert m_diff["shipped_on_board_date"]["match_status"] == "MISMATCH_MINOR"
    assert m_diff["shipped_on_board_date"]["severity"] == "WARNING"
    assert m_diff["shipped_on_board_date"]["details_code"] == "DOC_DRAFT_APPROVED_VALUE_MISMATCH"
    assert "Shipped On-Board Date" in [r["item"] for r in res_mismatch["revision_report_data"]]

    # 2. Invalid date format fallback
    res_invalid = service.compare_draft_bl_service(
        db,
        DraftBLComparisonRequest(
            import_file_id=1,
            draft_fields={
                "shipper": "abcdefghij",
                "consignee": "abcdefghij",
                "booking_no": "BK-777",
                "acid_number": ACID_19,
                "total_gross_weight_kg": 1000.0,
                "total_net_weight_kg": 1000.0,
                "shipped_on_board_date": "INVALID-DATE-FORMAT",
            },
        ),
    )
    m_inv = {r["field_key"]: r for r in res_invalid["comparison_matrix"]}
    assert m_inv["shipped_on_board_date"]["match_status"] == "MISMATCH_MINOR"
    assert m_inv["shipped_on_board_date"]["severity"] == "WARNING"

    # 3. Matching date
    res_match = service.compare_draft_bl_service(
        db,
        DraftBLComparisonRequest(
            import_file_id=1,
            draft_fields={
                "shipper": "abcdefghij",
                "consignee": "abcdefghij",
                "booking_no": "BK-777",
                "acid_number": ACID_19,
                "total_gross_weight_kg": 1000.0,
                "total_net_weight_kg": 1000.0,
                "shipped_on_board_date": "2026-03-01",
            },
        ),
    )
    m_match = {r["field_key"]: r for r in res_match["comparison_matrix"]}
    assert m_match["shipped_on_board_date"]["match_status"] == "MATCH"
    assert m_match["shipped_on_board_date"]["severity"] == "NONE"
    assert m_match["shipped_on_board_date"]["details_code"] == "DOC_DRAFT_TEXT_MATCH"
```

### Execution Results:
```
pytest tests/unit/test_phase09_characterization.py tests/unit/test_phase03a_characterization.py -v
============================= 38 passed in 30.42s =============================
```
- `test_phase09_characterization.py`: 14 passed (13 original + 1 negative)
- `test_phase03a_characterization.py`: 24 passed (23 original + 1 negative)

---

## E. Risks

1. **Risk of Financial Calculation Regression:**
   - **Severity:** Negligible.
   - **Analysis:** All underlying core formulas in `calculate_landed_cost_engine`, actual invoice aggregation, currency conversions, and Odoo journal balancing remain unchanged. The golden updates strictly adjust the baseline comparison against the simulation where freight was previously fabricated.
2. **Draft B/L Validation Severity Risk:**
   - **Severity:** Low.
   - **Analysis:** `shipped_on_board_date` is configured with `is_critical=False`. Discrepancies or missing values raise `WARNING` (non-blocking) rather than `BLOCKING`, preventing accidental workflow stoppages while preserving operational auditability.
3. **Database & Environment Safety:**
   - **Severity:** Zero.
   - **Analysis:** Active database `sorour_logistics.db` and environment file `.env` were completely untouched. Tests utilize isolated in-memory SQLite fixtures (`sqlite:///:memory:`).
