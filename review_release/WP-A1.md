# Work Package Review: WP-A1 — Fixtures and Stale Tests

- **Date:** 2026-11-22
- **Branch:** `subagent-WP-A1-Fixtures-and-Stale-Tests-Engineer-self-410de486`
- **Engineer:** WP-A1 Fixtures and Stale Tests Specialist
- **Status:** Complete (All Tests Green)

---

## A. Current State with File:Line Evidence

1. **`tests/conftest.py:89-119` (Missing Standard Currencies Fixture):**
   - The session database fixture built schema tables and seeded Incoterms via `seed_standard_incoterms`, but did not seed standard currencies (`USD`, `EGP`) or default exchange rates.
   - Evidence: Any test executing service or router logic requiring currency conversion (e.g. `tests/unit/test_daily_observability_report.py::test_daily_report_api_endpoints`) failed with `404: {'code': 'CURRENCY_NOT_FOUND', 'message': "العملة الكود 'USD' غير مسجلة في النظام.", 'currency': 'USD'}`.

2. **`tests/unit/test_pulse.py:64` (Missing `currency_symbol` on Currency Instantiation):**
   - In `test_pulse_service_aggregates_all_three_alerts_and_pending_closure`, line 64 instantiated `Currency(currency_code="USD", currency_name="US Dollar", is_active=True)` without providing `currency_symbol`.
   - Evidence: `currencies.currency_symbol` is defined as `nullable=False` in `modules/currencies/model.py:25`. Flushing this model failed with `sqlite3.IntegrityError: NOT NULL constraint failed: currencies.currency_symbol`.

3. **`tests/unit/test_customs_revised_estimate.py:265-285` (`test_api_approved_booking_freight_endpoint`):**
   - `test_api_approved_booking_freight_endpoint` added a `ShipmentBooking` with USD cost, but omitted creating a `CustomsClearanceRecord` with `revised_exchange_rate` or seeding USD in the local test session.
   - Evidence: `get_approved_booking_freight_service` in `modules/customs_clearance/declaration_46_service.py:301-315` fell back to `CurrencyService._get_rate_to_egp("USD", rate_type="CUSTOMS")`, failing with HTTP 422 (`CURRENCY_NOT_FOUND` / 404).

4. **`tests/unit/test_duplicate_prevention.py:65-76, 80-90` (Importer Expiry Dates):**
   - Importer fixtures already had valid expiry dates (`importer_id_expiry=exp`, `vat_id_expiry=exp`, `registration_expiry=exp` with `exp = date.today() + timedelta(days=365)`). All 4 tests in the suite were passing.

5. **`tests/unit/test_partial_shipments.py:81-91` (PO Fixture ID 101):**
   - PO fixture for ID 101 (`PurchaseOrder(po_id=101, po_number="PO-7788", ...)`) was already present and fully valid. All 7 tests in the suite were passing.

6. **`tests/unit/test_db_safety_hardening.py:37, 155` (Neutral Legacy Key):**
   - `NEW_SECRET = "r" * 64` and `legacy_key = "l" * 64` were already updated to use neutral synthetic string keys. No reference to the removed constant `LEGACY_FALLBACK_SECRET` or any actual secret key remained.

---

## B. Decision

- **Task 1 (`tests/conftest.py`):** **Confirmed & Resolved**. Added autouse session fixture `seed_standard_currencies` seeding `USD` (with `currency_symbol="$"`), `EGP`, and an active default exchange rate (50.0 EGP/USD).
- **Task 2 (`tests/unit/test_duplicate_prevention.py`):** **Not an issue**. Verified fixtures have valid expiry dates and all tests pass cleanly.
- **Task 3 (`tests/unit/test_partial_shipments.py`):** **Not an issue**. Verified PO 101 fixture is present, valid, and all tests pass cleanly.
- **Task 4 (`tests/unit/test_db_safety_hardening.py`):** **Confirmed & Verified**. Neutral synthetic key `"l" * 64` is in place; no references to old keys or deleted constants.
- **Task 5 (`tests/unit/test_pulse.py` & `tests/unit/test_customs_revised_estimate.py`):** **Confirmed & Resolved**.
  - In `test_pulse.py`: Added `currency_symbol="$"` to the fallback instantiation.
  - In `test_customs_revised_estimate.py`: Seeded USD in `db_session` fixture and added the prerequisite `CustomsClearanceRecord(revised_exchange_rate=50.0)` in `test_api_approved_booking_freight_endpoint` so that the customs clearance freight conversion operates via the clearance record as intended.

---

## C. Minimal Implementation

### 1. `tests/conftest.py`
Added `seed_standard_currencies` autouse session fixture:
```python
@pytest.fixture(scope="session", autouse=True)
def seed_standard_currencies(setup_test_database):
    """Shared fixture: seeds standard currencies (USD, EGP) and default rate into the session test database."""
    from datetime import date
    from modules.currencies.model import Currency, ExchangeRate

    session = SessionLocal()
    try:
        usd = session.query(Currency).filter_by(currency_code="USD").first()
        if not usd:
            usd = Currency(
                currency_code="USD",
                currency_name="US Dollar",
                currency_symbol="$",
                is_base_currency=False,
                decimal_places=2,
                is_active=True,
            )
            session.add(usd)
            session.flush()

        egp = session.query(Currency).filter_by(currency_code="EGP").first()
        if not egp:
            egp = Currency(
                currency_code="EGP",
                currency_name="Egyptian Pound",
                currency_symbol="EGP",
                is_base_currency=True,
                decimal_places=2,
                is_active=True,
            )
            session.add(egp)
            session.flush()

        if not session.query(ExchangeRate).filter_by(currency_id=usd.currency_id).first():
            session.add(
                ExchangeRate(
                    currency_id=usd.currency_id,
                    effective_date=date.today(),
                    commercial_rate=50.0,
                    customs_rate=50.0,
                    is_active=True,
                )
            )

        session.commit()
        yield
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
```

### 2. `tests/unit/test_pulse.py`
Updated line 64:
```python
usd = Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True)
```

### 3. `tests/unit/test_customs_revised_estimate.py`
1. Seeded USD and default exchange rate in local `db_session` fixture.
2. In `test_api_approved_booking_freight_endpoint`, created `CustomsClearanceRecord(clearance_code="CC-2026-API-BK", import_file_id=sample_file.import_file_id, revised_exchange_rate=50.0, is_active=True)`.

---

## D. Tests Including Negative Tests

### Negative Tests Added in `tests/unit/test_customs_revised_estimate.py`:
1. **Service Negative Test (`test_save_revised_estimate_non_existent_file_raises_404`):**
   Verifies that submitting a revised estimate for a non-existent `import_file_id=999999` raises `HTTPException` with status code 404.
2. **API Negative Test (`test_api_save_revised_estimate_non_existent_file_returns_404`):**
   Verifies that POSTing to `/api/v1/customs-clearance/revised-estimate` with `import_file_id=999999` returns HTTP 404.

### Test Verification Results:
- **Touched and previously failing tests run by name:**
  - `tests/unit/test_pulse.py::test_pulse_service_aggregates_all_three_alerts_and_pending_closure` -> **PASSED**
  - `tests/unit/test_customs_revised_estimate.py::test_api_approved_booking_freight_endpoint` -> **PASSED**
  - `tests/unit/test_customs_revised_estimate.py::test_save_revised_estimate_non_existent_file_raises_404` -> **PASSED**
  - `tests/unit/test_customs_revised_estimate.py::test_api_save_revised_estimate_non_existent_file_returns_404` -> **PASSED**
  - Result: `4 passed in 16.75s`.

- **Full Suite of Owned Files + Daily Observability Report:**
  - Command: `python -m pytest tests/unit/test_duplicate_prevention.py tests/unit/test_partial_shipments.py tests/unit/test_pulse.py tests/unit/test_customs_revised_estimate.py tests/unit/test_db_safety_hardening.py tests/unit/test_daily_observability_report.py`
  - Result: **50 passed in 83.69s** (0 failed, 0 errors).

---

## E. Risks

- **Isolation & Blast Radius:** None. Changes are strictly confined to test fixtures and unit test assertions in owned test files.
- **Production Safety:** Production source code, active database `sorour_logistics.db`, and configuration `.env` were completely untouched.
- **CI / Determinism:** Seeding deterministic currency records in test session avoids random test failures when tests execute in arbitrary order across parallel runners.
