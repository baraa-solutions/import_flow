"""M5 Red->Green tests: eliminate swallowed errors & confirmed critical financial bugs.

Note: Item 4a (customs_clearance/service.py:3150 vat_included=True) is DEFERRED
pending CTO decision Q2 (see comment at modules/customs_clearance/service.py:3149).
"""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import json
import os
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.setdefault("DATABASE_PATH", str(Path("F:/wt/tmp/m5-errors/test_m5.sqlite").resolve()))

from database.database import Base
import modules  # noqa: F401 - register models

from modules.audit_logs.model import AuditLog
from modules.cargo_insurance.schemas import CargoInsuranceCertificateCreate
from modules.cargo_insurance.service import CargoInsuranceService
from modules.currencies.model import Currency, ExchangeRate
from modules.currencies.service import CurrencyService, clear_currency_cache
from modules.customs_clearance.declaration_46_service import get_approved_booking_freight_service
from modules.customs_clearance.model import CustomsClearanceRecord
from modules.customs_clearance.schemas import DutyComponentsReconcileSubmit, NafezaBankLinkWebhookPayload
from modules.customs_clearance.service import (
    process_nafeza_bank_link_message_service,
    reconcile_duty_components_service,
)
from modules.customs_tariff.tariff_calculation_service import _parse_decimal
from modules.demurrage_detention.demurrage_calculation_service import _resolve_tariff
from modules.file_closure.file_closure_workflow_service import get_comprehensive_shipment_dossier_service
from modules.financial_approval.budget_variance_service import (
    VARIANCE_THRESHOLD_KEY,
    get_variance_threshold_service,
    update_import_budget_service,
)
from modules.financial_approval.model import (
    BudgetVarianceSetting,
    ImportBudgetApproval,
    PaymentRequestSession,
    SwiftExtractionBatch,
    SwiftExtractionField,
)
from modules.financial_approval.schemas import ImportBudgetUpdate, SwiftBatchReconcileRequest
from modules.financial_approval.swift_reconciliation_service import reconcile_reviewed_batch_service
from modules.financial_approval.validators import _to_money_decimal
from modules.financial_settlement.actual_settlement_service import get_shipment_fx_reconciliation
from modules.financial_settlement.exw_freight_accrual import resolve_awarded_freight_estimate
from modules.financial_settlement.fob_valuation_service import _float as fob_float
from modules.financial_settlement.schemas import SettlementMessage
from modules.import_files.model import ImportFile
from modules.integrations.cbe_client import CbeFetchResult, CbeRateEntry
from modules.integrations.nafeza_client import NafezaIntegrationClient, get_external_tracking_mode
from modules.freight_booking.model import ShipmentBooking
from modules.suppliers.ledger_service import supplier_statement_service
from modules.suppliers.model import Supplier
from modules.trade_finance.model import ImportFinanceInstrument


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    session = SessionLocal()
    clear_currency_cache()
    try:
        yield session
    finally:
        session.close()
        clear_currency_cache()
        engine.dispose()


def _make_import_file(db, code, **kwargs):
    imp = ImportFile(
        import_file_code=code,
        company_name=kwargs.pop("company_name", "Sorour Test Co"),
        supplier_name=kwargs.pop("supplier_name", "Test Supplier"),
        is_active=True,
        **kwargs,
    )
    db.add(imp)
    db.flush()
    return imp


def _make_supplier(db, code="SUP-M5"):
    s = Supplier(
        supplier_code=code,
        company_name="Test Supplier Co",
        supplier_type="Foreign",
        registration_type="Standard",
        foreign_exporter_id=f"EXP-{code}",
        foreign_exporter_country="China",
        foreign_exporter_country_code="CN",
        address="Shanghai",
        is_active=True,
    )
    db.add(s)
    db.flush()
    return s


def _seed_usd_and_eur(db, *, usd_commercial=50.0, usd_customs=48.0, eur_commercial=55.0, eur_customs=52.0):
    usd = Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True)
    eur = Currency(currency_code="EUR", currency_name="Euro", currency_symbol="EUR", is_active=True)
    egp = Currency(
        currency_code="EGP",
        currency_name="Egyptian Pound",
        currency_symbol="EGP",
        is_base_currency=True,
        is_active=True,
    )
    db.add_all([egp, usd, eur])
    db.flush()
    eff_date = date.today() - timedelta(days=2)
    db.add_all([
        ExchangeRate(
            currency_id=usd.currency_id,
            commercial_rate=Decimal(str(usd_commercial)),
            customs_rate=Decimal(str(usd_customs)),
            effective_date=eff_date,
            is_active=True,
        ),
        ExchangeRate(
            currency_id=eur.currency_id,
            commercial_rate=Decimal(str(eur_commercial)),
            customs_rate=Decimal(str(eur_customs)),
            effective_date=eff_date,
            is_active=True,
        ),
    ])
    db.commit()
    return usd, eur, egp


# ── 1a. nafeza_client.sync_official_customs_exchange_rates ────────────────────

def test_1a_nafeza_sync_fails_closed_without_rates_override(db_session):
    client = NafezaIntegrationClient(mode="MOCK")
    with pytest.raises(HTTPException) as exc:
        client.sync_official_customs_exchange_rates(db_session, rates_override=None)
    assert exc.value.status_code in (422, 503)
    assert db_session.query(ExchangeRate).count() == 0


def test_1a_nafeza_sync_does_not_fabricate_commercial_rate_and_clears_cache(db_session):
    usd, _, _ = _seed_usd_and_eur(db_session, usd_commercial=50.25, usd_customs=48.00)
    svc = CurrencyService(db_session)
    # Warm cache with old customs rate
    old_rate, _, _ = svc._get_rate_to_egp("USD", rate_type="customs")
    assert old_rate == 48.0

    client = NafezaIntegrationClient(mode="MOCK")
    res = client.sync_official_customs_exchange_rates(db_session, rates_override={"USD": 49.10})
    assert res.status == "SUCCESS"
    assert res.synced_count == 1

    latest = (
        db_session.query(ExchangeRate)
        .filter(ExchangeRate.currency_id == usd.currency_id, ExchangeRate.is_active.is_(True))
        .order_by(ExchangeRate.rate_id.desc())
        .first()
    )
    assert float(latest.customs_rate) == pytest.approx(49.10)
    # Must preserve real commercial rate 50.25, NOT fabricate 49.10 * 1.005 = 49.3455
    assert float(latest.commercial_rate) == pytest.approx(50.25)

    # Cache must have been cleared so lookup returns new customs rate
    new_rate, _, _ = svc._get_rate_to_egp("USD", rate_type="customs")
    assert new_rate == pytest.approx(49.10)


# ── 1b. nafeza_client.get_external_tracking_mode propagates DB errors ─────────

def test_1b_get_external_tracking_mode_propagates_db_error(db_session, monkeypatch):
    monkeypatch.delenv("EXTERNAL_TRACKING_MODE", raising=False)
    import modules.common.system_parameters as sp

    def _boom(db, key):
        raise RuntimeError("db down")

    monkeypatch.setattr(sp, "get_parameter", _boom)
    with pytest.raises(RuntimeError, match="db down"):
        get_external_tracking_mode(db=db_session)


# ── 2. exw_freight_accrual broken SettlementFx import ─────────────────────────

def test_2_exw_freight_accrual_mixed_currency_uses_real_settlement_fx(db_session):
    _seed_usd_and_eur(db_session, usd_commercial=50.0, eur_commercial=55.0)
    imp = _make_import_file(db_session, "IMP-M5-EXW", incoterm_code="EXW")
    db_session.add(ShipmentBooking(
        import_file_id=imp.import_file_id,
        booking_code="BK-M5-EXW",
        status="Confirmed",
        cost_charges_data=[
            {"charge_category": "FREIGHT", "currency": "USD", "amount": 1000.0},
            {"charge_category": "FREIGHT", "currency": "EUR", "amount": 500.0},
        ],
        is_active=True,
    ))
    db_session.commit()

    result = resolve_awarded_freight_estimate(db_session, imp.import_file_id)
    assert result is not None
    assert result["currency"] == "USD"
    # 1000 + 500 * (55 / 50) = 1550.0
    assert result["amount"] == pytest.approx(1550.0)


# ── 3. declaration_46_service tuple unpacking ─────────────────────────────────

def test_3_declaration_46_freight_prefill_unpacks_rate_tuple(db_session):
    _seed_usd_and_eur(db_session, usd_customs=48.50)
    imp = _make_import_file(db_session, "IMP-M5-D46")
    db_session.add(ShipmentBooking(
        import_file_id=imp.import_file_id,
        booking_code="BK-M5-D46",
        status="Confirmed",
        total_freight_cost_usd=1000.0,
        is_active=True,
    ))
    db_session.commit()

    result = get_approved_booking_freight_service(db_session, imp.import_file_id)
    assert result["has_booking"] is True
    assert result["exchange_rate_used"] == pytest.approx(48.50)
    assert result["freight_cost_egp"] == pytest.approx(48500.0)


# ── 4b & 4c. customs_clearance/service.py swallowed errors ────────────────────

def test_4b_bank_link_rejects_malformed_raw_body_json(db_session, monkeypatch):
    imp = _make_import_file(db_session, "IMP-M5-JSON")
    db_session.commit()
    monkeypatch.setenv("ALLOW_MOCK_BANK_LINK", "true")
    payload = NafezaBankLinkWebhookPayload(import_file_id=imp.import_file_id, external_message_ref="REF-M5-JSON")
    with pytest.raises(HTTPException) as exc:
        process_nafeza_bank_link_message_service(
            db_session,
            payload,
            raw_body="{not-valid-json",
            verify_signature=False,
        )
    assert exc.value.status_code == 400


def test_4c_reconcile_duty_components_fails_on_corrupt_audit_log_json(db_session):
    imp = _make_import_file(db_session, "IMP-M5-AUD")
    rec = CustomsClearanceRecord(
        clearance_code="CC-M5-AUD",
        import_file_id=imp.import_file_id,
        is_active=True,
        actual_duty_total=100.0,
        total_duty_payable=100.0,
    )
    db_session.add(rec)
    db_session.flush()
    db_session.add(AuditLog(
        entity_type="CustomsClearanceRecord",
        entity_id=rec.customs_clearance_id,
        action="DUTY_COMPONENTS_RECONCILED",
        new_values="{corrupt-json",
    ))
    db_session.commit()

    payload = DutyComponentsReconcileSubmit(
        expected_updated_at=rec.updated_at,
        idempotency_key="idem-m5-1",
        reason="Test corrupt audit log handling",
    )
    with pytest.raises(HTTPException) as exc:
        reconcile_duty_components_service(db_session, rec.customs_clearance_id, payload)
    assert exc.value.status_code == 500


# ── 5a & 5b. currencies/service.py case sensitivity & CBE customs preservation ─

def test_5a_get_rate_to_egp_is_case_insensitive_for_commercial(db_session):
    _seed_usd_and_eur(db_session, usd_commercial=50.75, usd_customs=48.10)
    svc = CurrencyService(db_session)
    rate_upper, _, _ = svc._get_rate_to_egp("USD", rate_type="COMMERCIAL")
    rate_lower, _, _ = svc._get_rate_to_egp("USD", rate_type="commercial")
    assert rate_upper == pytest.approx(50.75)
    assert rate_lower == pytest.approx(50.75)


def test_5b_cbe_sync_preserves_existing_customs_rate(db_session):
    usd, _, _ = _seed_usd_and_eur(db_session, usd_commercial=50.00, usd_customs=48.25)
    svc = CurrencyService(db_session)
    fake_result = CbeFetchResult(
        source="CBE_LIVE",
        effective_date=date.today(),
        entries=[CbeRateEntry(currency_code="USD", currency_name="US Dollar", buy_rate=51.0, sell_rate=51.50, unit_divisor=1, effective_date=date.today())],
    )
    svc._apply_cbe_fetch_result(fake_result, created_by="CBE_AUTO_SYNC")
    latest = svc.repo.get_latest_rate(usd.currency_id, target_date=date.today())
    assert float(latest.commercial_rate) == pytest.approx(51.50)
    assert float(latest.customs_rate) == pytest.approx(48.25)


# ── 6, 7, 8. Numeric parsing helpers fail loudly ──────────────────────────────

def test_6_fob_float_rejects_corrupt_values():
    assert fob_float(None) == 0.0
    assert fob_float("") == 0.0
    with pytest.raises(ValueError):
        fob_float("not-a-number")


def test_7_parse_decimal_rejects_corrupt_values():
    assert _parse_decimal(None) == Decimal("0.00")
    assert _parse_decimal("  ") == Decimal("0.00")
    with pytest.raises(ValueError):
        _parse_decimal("abc")


def test_8_to_money_decimal_rejects_corrupt_values():
    assert _to_money_decimal(None) == Decimal("0.00")
    with pytest.raises(ValueError):
        _to_money_decimal("invalid-amt")


# ── 9. swift_reconciliation_service flags unparseable :33B:/:71F:/:71G: ───────

def test_9_swift_reconcile_flags_unparseable_charge_fields(db_session):
    _seed_usd_and_eur(db_session, usd_commercial=50.0, usd_customs=48.0)
    imp = _make_import_file(db_session, "IMP-M5-SW")
    pay = PaymentRequestSession(
        payment_code="PAY-M5-SW",
        import_file_id=imp.import_file_id,
        title="Test SWIFT",
        supplier_name="Acme",
        status="Approved",
        currency_code="USD",
        requested_amount=1000.0,
        requested_amount_egp=50000.0,
        exchange_rate=50.0,
        due_date=date.today(),
        is_active=True,
    )
    db_session.add(pay)
    db_session.flush()
    batch = SwiftExtractionBatch(
        batch_code="SWB-M5-SW",
        raw_source_text="MT103 sample",
        status="REVIEWED_CONFIRMED",
    )
    db_session.add(batch)
    db_session.flush()
    fields = [
        ("transaction_reference", "SW-M5-001"),
        ("value_date", date.today().isoformat()),
        ("amount", "1000.00"),
        ("currency", "USD"),
        ("charge_details", "OUR"),
        ("receiver_charges_amount", "bad_fee"),
        ("receiver_charges_currency", "USD"),
    ]
    for k, v in fields:
        db_session.add(SwiftExtractionField(
            batch_id=batch.batch_id,
            field_key=k,
            field_label=k,
            parsed_value=v,
            final_value=v,
            confidence_score=0.95,
        ))
    db_session.commit()

    payload = SwiftBatchReconcileRequest(payment_id=pay.payment_id)
    reconcile_reviewed_batch_service(db_session, batch.batch_id, payload)
    db_session.refresh(pay)
    assert pay.charge_bearer_needs_review is True
    assert "71G" in (pay.swift_reconciliation_notes or "") and "receiver_charges_amount" in (pay.swift_reconciliation_notes or "")


# ── 10a & 10b. budget_variance_service fail closed ────────────────────────────

def test_10a_update_budget_missing_rate_for_non_egp_fails_closed(db_session):
    db_session.add(Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True))
    imp = _make_import_file(db_session, "IMP-M5-BV")
    budget = ImportBudgetApproval(
        budget_code="BDG-M5-BV",
        title="Test Budget",
        import_file_id=imp.import_file_id,
        invoice_currency="USD",
        invoice_amount_foreign=1000.0,
        invoice_amount_egp=0.0,
        exchange_rate=None,
        budget_status="Draft",
        is_active=True,
    )
    db_session.add(budget)
    db_session.commit()

    with pytest.raises(HTTPException) as exc:
        update_import_budget_service(
            db_session,
            budget.budget_id,
            ImportBudgetUpdate(invoice_amount_foreign=1200.0),
        )
    assert exc.value.status_code in (400, 409, 422)


def test_10b_get_variance_threshold_fails_on_corrupt_setting(db_session):
    db_session.add(BudgetVarianceSetting(
        setting_key=VARIANCE_THRESHOLD_KEY,
        setting_value="not-a-float",
    ))
    db_session.commit()
    with pytest.raises(ValueError):
        get_variance_threshold_service(db_session)


# ── 11. suppliers/ledger_service does not book 0.0 EGP for missing FX ─────────

def test_11_supplier_ledger_missing_instrument_fx_warns_instead_of_booking_zero(db_session):
    s = _make_supplier(db_session, "SUP-M5")
    imp = _make_import_file(db_session, "IMP-M5-LED", supplier_id=s.supplier_id, payment_term="LC")
    db_session.add(ImportFinanceInstrument(
        instrument_type="LC",
        instrument_number="LC-M5-NOFX",
        import_file_id=imp.import_file_id,
        issuing_bank="NBE",
        currency="USD",
        amount=10000.0,
        status="ISSUED",
        issue_date=date.today(),
        is_active=True,
    ))
    db_session.commit()

    st = supplier_statement_service(db_session, s.supplier_id, "tester")
    lc_entries = [
        ln for stmt in st.statements for ln in stmt.lines if ln.entry_type == "LC_COMMITTED"
    ]
    assert lc_entries == []
    assert any("FX" in w.code for w in st.warnings)


# ── 12. file_closure_workflow_service does not swallow fx_recon error ─────────

def test_12_dossier_propagates_fx_reconciliation_error(db_session):
    imp = _make_import_file(db_session, "IMP-M5-CLO")
    db_session.commit()
    with patch(
        "modules.financial_settlement.service.get_shipment_fx_reconciliation",
        side_effect=RuntimeError("fx recon boom"),
    ):
        with pytest.raises(RuntimeError, match="fx recon boom"):
            get_comprehensive_shipment_dossier_service(db_session, imp.import_file_id)


# ── 13. get_shipment_fx_reconciliation groups by currency & Paid only ─────────

def test_13_fx_reconciliation_groups_by_currency_and_excludes_approved(db_session):
    imp = _make_import_file(db_session, "IMP-M5-FXR")
    db_session.add(CustomsClearanceRecord(
        clearance_code="CC-M5-FXR",
        import_file_id=imp.import_file_id,
        customs_exchange_rate=48.0,
        is_active=True,
    ))
    db_session.add_all([
        PaymentRequestSession(
            payment_code="PAY-M5-USD",
            import_file_id=imp.import_file_id,
            title="Paid USD",
            supplier_name="S1",
            status="Paid",
            currency_code="USD",
            requested_amount=100.0,
            requested_amount_egp=5000.0,
            exchange_rate=50.0,
            due_date=date.today(),
            is_active=True,
        ),
        PaymentRequestSession(
            payment_code="PAY-M5-EUR",
            import_file_id=imp.import_file_id,
            title="Paid EUR",
            supplier_name="S2",
            status="Paid",
            currency_code="EUR",
            requested_amount=200.0,
            requested_amount_egp=11000.0,
            exchange_rate=55.0,
            due_date=date.today(),
            is_active=True,
        ),
        PaymentRequestSession(
            payment_code="PAY-M5-APP",
            import_file_id=imp.import_file_id,
            title="Unpaid Approved USD",
            supplier_name="S3",
            status="Approved",
            currency_code="USD",
            requested_amount=999.0,
            requested_amount_egp=99900.0,
            exchange_rate=100.0,
            due_date=date.today(),
            is_active=True,
        ),
    ])
    db_session.commit()

    recon = get_shipment_fx_reconciliation(db_session, imp.import_file_id)
    assert recon["mixed_currencies"] is True
    assert recon["commercial_bank_exchange_rate"] is None
    assert recon["by_currency"]["USD"]["total_foreign_currency_paid"] == pytest.approx(100.0)
    assert recon["by_currency"]["USD"]["commercial_bank_exchange_rate"] == pytest.approx(50.0)
    assert recon["by_currency"]["EUR"]["total_foreign_currency_paid"] == pytest.approx(200.0)
    assert recon["by_currency"]["EUR"]["commercial_bank_exchange_rate"] == pytest.approx(55.0)


# ── 14. SettlementMessage preserves message field ─────────────────────────────

def test_14_settlement_message_preserves_message_field():
    msg = SettlementMessage(code="WARN_CODE", message="Explicit warning text")
    assert msg.message == "Explicit warning text"


# ── 15a & 15b. demurrage_calculation_service & cargo_insurance/service ────────

def test_15a_resolve_tariff_propagates_esp_db_error(db_session):
    orig_query = db_session.query

    def _boom_query(*args, **kwargs):
        if args and getattr(args[0], "__name__", "") == "ExternalServiceProvider":
            raise RuntimeError("esp query failed")
        return orig_query(*args, **kwargs)

    with patch.object(db_session, "query", side_effect=_boom_query):
        with pytest.raises(RuntimeError, match="esp query failed"):
            _resolve_tariff(db_session, policy=None, carrier_id=999)


def test_15b_cargo_insurance_syncs_import_file_on_integrity_error_retry(db_session):
    imp = _make_import_file(db_session, "IMP-M5-INS")
    db_session.commit()

    svc = CargoInsuranceService(db_session)
    data = CargoInsuranceCertificateCreate(
        import_file_id=imp.import_file_id,
        insured_entity_name="Sorour Logistics",
        port_of_loading="CNSHA",
        port_of_discharge="EGALY",
        invoice_value=10000.0,
        currency="USD",
        exchange_rate=50.0,
        freight_cost=0.0,
        is_uninsured=True,
    )
    from sqlalchemy.exc import IntegrityError
    orig_commit = db_session.commit
    state = {"raised": False}

    def _fail_once():
        if not state["raised"]:
            state["raised"] = True
            raise IntegrityError("stmt", {}, Exception("dup"))
        return orig_commit()

    with patch.object(db_session, "commit", side_effect=_fail_once):
        svc.create_certificate(data, current_user="tester")

    db_session.refresh(imp)
    assert imp.is_uninsured is True
    assert imp.deemed_insurance_amount_egp is not None and imp.deemed_insurance_amount_egp > 0


# ── Review follow-ups: M-1, L-1, L-3, L-4 ─────────────────────────────────────

def test_m1_swift_reconcile_flags_infinity_charge_field(db_session):
    _seed_usd_and_eur(db_session, usd_commercial=50.0, usd_customs=48.0)
    imp = _make_import_file(db_session, "IMP-M5-INF")
    pay = PaymentRequestSession(
        payment_code="PAY-M5-INF",
        import_file_id=imp.import_file_id,
        title="Test SWIFT Inf",
        supplier_name="Acme",
        status="Approved",
        currency_code="USD",
        requested_amount=1000.0,
        requested_amount_egp=50000.0,
        exchange_rate=50.0,
        due_date=date.today(),
        is_active=True,
    )
    db_session.add(pay)
    db_session.flush()
    batch = SwiftExtractionBatch(
        batch_code="SWB-M5-INF",
        raw_source_text="MT103 sample inf",
        status="REVIEWED_CONFIRMED",
    )
    db_session.add(batch)
    db_session.flush()
    for k, v in [
        ("transaction_reference", "SW-M5-INF"),
        ("value_date", date.today().isoformat()),
        ("amount", "1000.00"),
        ("currency", "USD"),
        ("charge_details", "OUR"),
        ("receiver_charges_amount", "Infinity"),
        ("receiver_charges_currency", "USD"),
    ]:
        db_session.add(SwiftExtractionField(
            batch_id=batch.batch_id,
            field_key=k,
            field_label=k,
            parsed_value=v,
            final_value=v,
            confidence_score=0.95,
        ))
    db_session.commit()

    reconcile_reviewed_batch_service(db_session, batch.batch_id, SwiftBatchReconcileRequest(payment_id=pay.payment_id))
    db_session.refresh(pay)
    assert pay.charge_bearer_needs_review is True
    assert pay.our_bank_commission_amount is None
    assert "71G" in (pay.swift_reconciliation_notes or "") and "receiver_charges_amount" in (pay.swift_reconciliation_notes or "")


@pytest.mark.parametrize("raw_json", ["null", "[]"])
def test_l1_reconcile_duty_components_rejects_non_dict_audit_log_json(db_session, raw_json):
    imp = _make_import_file(db_session, f"IMP-M5-ND-{raw_json}")
    rec = CustomsClearanceRecord(
        clearance_code=f"CC-M5-ND-{raw_json}",
        import_file_id=imp.import_file_id,
        is_active=True,
        actual_duty_total=100.0,
        total_duty_payable=100.0,
    )
    db_session.add(rec)
    db_session.flush()
    db_session.add(AuditLog(
        entity_type="CustomsClearanceRecord",
        entity_id=rec.customs_clearance_id,
        action="DUTY_COMPONENTS_RECONCILED",
        new_values=raw_json,
    ))
    db_session.commit()

    payload = DutyComponentsReconcileSubmit(
        expected_updated_at=rec.updated_at,
        idempotency_key="idem-m5-nd",
        reason="Test non-dict audit log handling",
    )
    with pytest.raises(HTTPException) as exc:
        reconcile_duty_components_service(db_session, rec.customs_clearance_id, payload)
    assert exc.value.status_code == 500


@pytest.mark.parametrize("bad_val", ["NaN", "inf", "-Infinity"])
def test_l3_get_variance_threshold_rejects_non_finite_setting(db_session, bad_val):
    db_session.add(BudgetVarianceSetting(
        setting_key=VARIANCE_THRESHOLD_KEY,
        setting_value=bad_val,
    ))
    db_session.commit()
    with pytest.raises(ValueError):
        get_variance_threshold_service(db_session)


@pytest.mark.parametrize("bad_bool", [True, False])
def test_l4_nafeza_sync_rejects_bool_rate(db_session, bad_bool):
    client = NafezaIntegrationClient(mode="MOCK")
    with pytest.raises(HTTPException) as exc:
        client.sync_official_customs_exchange_rates(db_session, rates_override={"USD": bad_bool})
    assert exc.value.status_code == 422


@pytest.mark.parametrize("bad_bool", [True, False])
def test_l4_fob_float_rejects_bool(bad_bool):
    with pytest.raises(ValueError):
        fob_float(bad_bool)
