"""FX boundaries for operational sources, persistence, recalculation and local controls."""
from datetime import date, datetime
from unittest.mock import patch

import pytest
from fastapi import HTTPException

from modules.cargo_insurance.model import CargoInsuranceCertificate
from modules.cargo_insurance.schemas import InsuranceCalculationInput
from modules.cargo_insurance.service import CargoInsuranceService
from modules.currencies.model import Currency, ExchangeRate
from modules.customs_clearance.model import ClearanceExpenseInvoice, CustomsClearanceRecord
from modules.demurrage_detention.model import DemurrageTracking
from modules.financial_approval.model import PaymentRequestSession
from modules.financial_settlement.actual_settlement_service import get_shipment_fx_reconciliation, settlement_expense_row
from modules.financial_settlement.exw_freight_accrual import get_actual_freight_invoiced_egp
from modules.financial_settlement.landed_cost_engine_service import (
    SettlementFx, _resolve_client_expense_rates, row_amount_egp,
)
from modules.financial_settlement.repository import _with_amount_egp
from modules.financial_settlement.schemas import AggregatedInvoiceItemSchema
from modules.freight_booking.model import ShipmentBooking
from modules.freight_booking.service import calculate_transit_time_and_costs
from modules.inland_transport.model import InlandTransportBooking
from modules.logistics_invoices.model import LogisticsServiceInvoice
from modules.logistics_invoices.service import LogisticsInvoicesService
from modules.purchase_orders.model import PurchaseOrder
from modules.recalculation import service as rc
from modules.recalculation.schemas import RecalculationApplyRequest
from modules.users.model import User
from tests.unit.test_phase09_characterization import db  # noqa: F401
from tests.unit.test_phase09_regressions import _seed_deps, _settlement
from tests.unit.test_settlement_fx_contract import (
    MISSING, ROOT, add_rate, api, approve, assert_blocked, confirm, shipment,  # noqa: F401
)


def _booking(fid, **values):
    return ShipmentBooking(import_file_id=fid, booking_code="FX-BOOK", booking_confirmation_no="BILL-1",
                           status="Confirmed", is_active=True, **values)


def _source(db, imp, kind):
    fid = imp.import_file_id
    if kind == "goods":
        imp.invoices_data = [dict(imp.invoices_data[0], currency="EUR", exchange_rate=1)]
    elif kind == "po":
        po = db.query(PurchaseOrder).filter_by(import_file_id=fid).one()
        po.currency = db.query(Currency).filter_by(currency_code="EUR").one()
        po.exchange_rate = 1
    elif kind == "booking":
        db.query(ExchangeRate).filter_by(currency_id=db.query(Currency).filter_by(
            currency_code="USD").one().currency_id).one().is_active = False
        db.add(_booking(fid, total_freight_cost_usd=100))
    elif kind == "storage":
        db.add(_booking(fid, cost_charges_data=[
            {"charge_category": "STORAGE", "charge_type": "Storage", "currency": "EUR", "total": 100}
        ]))
    elif kind == "insurance":
        db.add(CargoInsuranceCertificate(import_file_id=fid, certificate_code="INS-FX", currency="EUR",
                                         insured_entity_name="Importer", port_of_loading="A", port_of_discharge="B",
                                         exchange_rate=1, total_payable_premium=100))
    elif kind == "delivery":
        db.add(CustomsClearanceRecord(import_file_id=fid, clearance_code="FX-CLR", delivery_order_fees=100,
                                      delivery_order_currency="EUR", delivery_order_number="DO-FX"))
    elif kind.startswith("clearance"):
        db.add(ClearanceExpenseInvoice(import_file_id=fid, invoice_code="FX-CLR", invoice_number="CL-1",
                                       provider_name="Broker", expense_category="Clearance", currency="EUR", amount_fx=100,
                                       exchange_rate=1, amount_egp=100 if kind == "clearance-stored" else 0))
    elif kind.startswith("logistics"):
        db.add(LogisticsServiceInvoice(shipment_id=fid, invoice_code="FX-LSI", partner_id=1,
                                       partner_type="inspection", partner_name="Inspector", invoice_number="LSI-1",
                                       currency="" if kind == "logistics-blank" else "EUR", total_amount_fx=100,
                                       exchange_rate=1, total_amount_egp=100, net_payable_egp=100,
                                       remaining_amount_egp=100, status="APPROVED"))
    elif kind.startswith("demurrage"):
        db.add(DemurrageTracking(import_file_id=fid, tracking_code="FX-DND", currency="EUR",
                                 carrier_name="Carrier", bill_of_lading_no="BL-1", port_name="Port",
                                 discharge_date=date.today(), total_demurrage_fx=100,
                                 exchange_rate=1 if kind == "demurrage" else 0, total_cost_egp=100))
    else:
        raise ValueError(kind)
    db.commit()


SOURCES = {
    "goods": "CI-1", "booking": "BILL-1", "storage": "STOR-BILL-1-1",
    "insurance": "INS-FX", "delivery": "DO-FX", "clearance": "CL-1",
    "clearance-stored": "CL-1", "logistics": "LSI-1", "logistics-blank": "LSI-1",
    "demurrage": "DND-FX-DND", "demurrage-zero": "DND-FX-DND",
}


@pytest.mark.parametrize("kind", SOURCES)
@pytest.mark.parametrize("stage", ["confirm", "approve"])
def test_missing_source_rate_does_not_pass_write_gate(db, shipment, api, kind, stage):
    _source(db, shipment, kind)
    if stage == "approve":
        shipment.financial_settlement_status = "INVOICES_SETTLED"
        db.commit()
        response = approve(api, shipment)
    else:
        response = confirm(api, shipment, True)
    if kind == "logistics-blank":
        assert_blocked(response, db, shipment, currency=None, code="SETTLEMENT_CURRENCY_MISSING", item="LSI-1")
    else:
        assert_blocked(response, db, shipment, currency="USD" if kind == "booking" else "EUR",
                       item=SOURCES[kind])


@pytest.mark.parametrize("kind", SOURCES)
def test_invoice_preview_returns_an_unpriced_line_and_warning(db, shipment, api, kind):
    _source(db, shipment, kind)
    response = api.get(f"{ROOT}/invoices-aggregation/{shipment.import_file_id}")
    assert response.status_code == 200, response.text
    body = response.json()
    code = "SETTLEMENT_CURRENCY_MISSING" if kind == "logistics-blank" else MISSING
    assert any(m["code"] == code and SOURCES[kind] in str(m["params"])
               for m in body["messages"]), body["messages"]
    line = next((r for r in body["invoices"] if r["invoice_no"] == SOURCES[kind]), None)
    assert line and line["amount_egp"] is None and line["exchange_rate"] is None, line


def test_missing_po_rate_cannot_allocate_items(db, shipment, api):
    _source(db, shipment, "po")
    shipment.financial_settlement_status = "INVOICES_SETTLED"
    db.commit()
    assert_blocked(approve(api, shipment), db, shipment)


def test_po_preview_reports_unavailable_item_cost(db, shipment, api):
    _source(db, shipment, "po")
    response = api.post(f"{ROOT}/calculate-actual-landed-cost/{shipment.import_file_id}", json={})
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["actual_total_landed_cost_egp"] is None
    assert any(m["code"] == MISSING and "EUR" in str(m["params"]) for m in data["messages"])


def test_missing_invoice_currency_does_not_default_to_local(db, shipment, api):
    shipment.invoices_data = [dict(shipment.invoices_data[0], currency="")]
    db.commit()
    assert_blocked(confirm(api, shipment, True), db, shipment, currency=None,
                   code="SETTLEMENT_CURRENCY_MISSING", item="CI-1")


def test_missing_rate_on_estimated_goods_is_blocked(db, shipment, api):
    shipment.invoices_data = []
    shipment.estimated_cost_currency = "EUR"
    db.commit()
    assert_blocked(confirm(api, shipment, True), db, shipment)


def test_positive_stored_expense_rate_is_not_replaced_with_market_rate(db, shipment):
    add_rate(db, 55)
    row = dict(invoice_no="M-2", amount_fx=100, currency="EUR", exchange_rate=54)
    _resolve_client_expense_rates([row], SettlementFx(db))
    assert row_amount_egp(row) == 5400


@pytest.mark.parametrize("kind", ["goods", "insurance", "delivery", "clearance"])
def test_resolvable_eur_rate_is_used_for_actual_cost(db, shipment, api, kind):
    _source(db, shipment, kind)
    add_rate(db)
    response = confirm(api, shipment, True)
    assert response.status_code == 200, response.text
    assert response.json()["total_settled_egp"] == (1375000 if kind == "goods" else 1255500)
    assert approve(api, shipment).json()["actual_landed_cost_total_egp"] == response.json()["total_settled_egp"]


def test_local_expenses_do_not_require_foreign_rates(db, shipment, api):
    fid = shipment.import_file_id
    db.add_all([
        _booking(fid, stripping_fees_egp=30),
        CustomsClearanceRecord(import_file_id=fid, clearance_code="CLR", total_duty_payable=40,
                               import_duty_amount=40, duty_paid_amount=40),
        ClearanceExpenseInvoice(import_file_id=fid, invoice_code="CLR-EXP", invoice_number="CL-1",
                                provider_name="Broker", expense_category="Clearance", currency="EGP", amount_egp=20),
        InlandTransportBooking(import_file_id=fid, transport_code="TR", transport_fare_egp=10,
                               waybill_number="WB", carrier_name="Carrier", truck_plate_number="1",
                               driver_name="Driver", driver_phone="010", pickup_port_location="A",
                               destination_warehouse="B", planned_departure_at=datetime(2026, 3, 1),
                               expected_arrival_at=datetime(2026, 3, 2)),
    ])
    db.commit()
    with patch.object(SettlementFx, "rate", autospec=True, side_effect=AssertionError("unexpected FX lookup")):
        # Goods and PO use documented stored rates. CLO-01 needs no other rate.
        response = confirm(api, shipment, True)
    assert response.status_code == 200, response.text
    assert response.json()["total_settled_egp"] == 1250100
    assert approve(api, shipment).json()["actual_landed_cost_total_egp"] == 1250100


def test_egp_storage_does_not_require_a_usd_rate(db, shipment, api):
    usd = db.query(Currency).filter_by(currency_code="USD").one()
    db.query(ExchangeRate).filter_by(currency_id=usd.currency_id).one().is_active = False
    db.add(_booking(shipment.import_file_id, cost_charges_data=[
        {"charge_category": "STORAGE", "charge_type": "Storage", "currency": "EGP", "total": 70}
    ]))
    db.commit()
    response = confirm(api, shipment, True)
    assert response.status_code == 200, response.text
    assert response.json()["total_settled_egp"] == 1250070


def test_reconciliation_missing_customs_rate_is_not_a_zero_variance(db, shipment):
    db.add(PaymentRequestSession(payment_code="FX-PAY", import_file_id=shipment.import_file_id,
                                 title="Paid goods", supplier_name="Supplier", status="Paid",
                                 currency_code="USD", requested_amount=100, requested_amount_egp=5000,
                                 exchange_rate=50, due_date=date.today(), is_active=True))
    db.commit()
    result = get_shipment_fx_reconciliation(db, shipment.import_file_id)
    assert result["commercial_bank_exchange_rate"] == 50
    assert result["customs_exchange_rate"] is None
    assert result["fx_variance_total_egp"] is None, result


@pytest.mark.parametrize("rate", [None, 0, 1])
@pytest.mark.parametrize("reader", [row_amount_egp, _with_amount_egp])
def test_invalid_foreign_expense_is_not_silently_zero_or_one(reader, rate):
    row = dict(invoice_no="X-1", amount_fx=100, currency="EUR", exchange_rate=rate)
    with pytest.raises(HTTPException) as exc:
        amount = reader([row]) if reader is _with_amount_egp else reader(row)
        pytest.fail(f"{reader.__name__} accepted EUR 100 at {rate!r}: {amount}")
    assert exc.value.status_code == 409 and exc.value.detail["code"] == MISSING


def test_approved_row_serializer_does_not_substitute_one():
    inv = AggregatedInvoiceItemSchema(invoice_no="DND-FX", party_type_ar="Carrier", party_name="Carrier",
                                      category="Demurrage", category_ar="Fee", currency="EUR", amount_fc=100,
                                      amount_egp=100, exchange_rate=0)
    with pytest.raises(HTTPException) as exc:
        row = settlement_expense_row(inv, "Value-Based")
        pytest.fail(f"approved row would store {row['exchange_rate']}")
    assert exc.value.status_code == 409 and exc.value.detail["code"] == MISSING


def test_manual_expense_one_requires_a_documented_rate(db):
    row = dict(invoice_no="M-1", amount_fx=100, currency="EUR", exchange_rate=1)
    with pytest.raises(HTTPException) as exc:
        _resolve_client_expense_rates([row], SettlementFx(db))
    assert exc.value.status_code == 409 and exc.value.detail["code"] == MISSING


def test_partial_freight_does_not_borrow_unrelated_quote_rate():
    invoice = dict(invoice_no="F-1", currency="EUR", category="Freight", amount_fc=100)
    with pytest.raises(HTTPException) as exc:
        value = get_actual_freight_invoiced_egp([invoice], default_fx=50)
        pytest.fail(f"unpriced EUR freight silently valued at {value} EGP from the USD quote")
    assert exc.value.status_code == 409


def test_logistics_rate_lookup_does_not_invent_parity(db):
    service = LogisticsInvoicesService(db)
    assert service.get_cbe_exchange_rate("EGP") == 1
    try:
        rate = service.get_cbe_exchange_rate("EUR")
    except HTTPException as exc:
        assert exc.status_code == 409
    else:
        assert rate is None, "missing rate lookup must not return a usable price"


def test_insurance_freight_cannot_borrow_the_invoice_rate(db, shipment):
    payload = InsuranceCalculationInput(currency="USD", exchange_rate=50, invoice_value=1000,
                                        freight_currency="EUR", freight_cost=100)
    try:
        result = CargoInsuranceService(db).calculate_insurance(payload)
    except HTTPException as exc:
        assert exc.status_code == 409 and "EUR" in str(exc.detail)
    else:
        assert result.freight_egp is None, "no EUR rate exists for the USD invoice"


@pytest.mark.parametrize("reverse", [False, True])
def test_mixed_booking_freight_converts_each_charge_before_summing(db, shipment, api, reverse):
    add_rate(db)
    charges = [
        {"charge_type": "Ocean Freight", "charge_category": "FREIGHT", "currency": ccy, "rate": 100}
        for ccy in ("USD", "EUR")
    ]
    booking = _booking(shipment.import_file_id, cost_charges_data=charges[::-1] if reverse else charges)
    calculate_transit_time_and_costs(booking, db)
    assert booking.total_freight_cost_usd == 210
    db.add(booking)
    db.commit()
    response = confirm(api, shipment, True)
    assert response.status_code == 200, response.text
    approved = approve(api, shipment)
    assert approved.status_code == 200, approved.text
    expected = 1250000 + 100 * 50 + 100 * 55
    assert (response.json()["total_settled_egp"], approved.json()["actual_landed_cost_total_egp"]) == (
        expected, expected
    )


def test_approved_recalculation_cannot_erase_unpriced_expenses(db):
    _seed_deps(db)
    rec = _settlement(db, status="Approved")
    rec.expense_invoices = [dict(rec.expense_invoices[0], currency="EUR", amount_fx=200,
                                 exchange_rate=None, amount_egp=None), *rec.expense_invoices[1:]]
    user = User(username="fx-review", full_name="Review", email="fx@example.org",
                role="ADMIN", is_active=True, hashed_password="x")
    db.add(user)
    db.commit()
    req = RecalculationApplyRequest(target_entity_type="financial_settlement",
                                    target_entity_id=rec.settlement_id, source_page="test",
                                    justification="Documented change to PO amount")
    result = None
    with patch.dict(rc._SOURCE_FETCHERS, purchase_orders=lambda *args: 106000.0), \
            patch.object(rc, "has_user_permission", return_value=True):
        try:
            result = rc.apply(db, req, user)
        except HTTPException as exc:
            assert exc.status_code == 409 and exc.detail["code"] == MISSING
            db.rollback()
    db.refresh(rec)
    assert (rec.status, rec.total_expenses_egp, rec.total_landed_cost_egp) == ("Approved", 25000, 125000)
    if result is not None:
        assert result.action_taken == "no_op" and result.message_code == "RECALC_RATE_MISSING"


def test_approved_recalculation_skips_po_without_rate(db, shipment):
    _seed_deps(db)
    _source(db, shipment, "po")
    rec = _settlement(db, status="Approved")
    assert rec.import_file_id == shipment.import_file_id
    user = User(username="fx-po", full_name="Review", email="po@example.org",
                role="ADMIN", is_active=True, hashed_password="x")
    db.add(user)
    db.commit()
    req = RecalculationApplyRequest(target_entity_type="financial_settlement",
                                    target_entity_id=rec.settlement_id, source_page="test",
                                    justification="Revalue using current purchase order")
    with patch.object(rc, "has_user_permission", return_value=True):
        result = rc.apply(db, req, user)
    db.refresh(rec)
    assert (rec.status, rec.total_expenses_egp, rec.total_landed_cost_egp) == ("Approved", 25000, 125000)
    assert result.action_taken == "no_op" and result.message_code == "RECALC_RATE_MISSING"


def test_approved_recalculation_refusal_rolls_back_and_logs_audit(db):
    from sqlalchemy.orm import sessionmaker
    from modules.financial_settlement.model import LandedCostSettlementRecord
    from modules.recalculation.model import RecalculationLog

    _seed_deps(db)
    rec = _settlement(db, status="Approved")
    rec.expense_invoices = [dict(rec.expense_invoices[0], currency="EUR", amount_fx=200,
                                 exchange_rate=None, amount_egp=None), *rec.expense_invoices[1:]]
    user = User(username="fx-audit", full_name="Review", email="audit@example.org",
                role="ADMIN", is_active=True, hashed_password="x")
    db.add(user)
    db.commit()
    req = RecalculationApplyRequest(target_entity_type="financial_settlement",
                                    target_entity_id=rec.settlement_id, source_page="test",
                                    justification="Documented change to PO amount")
    with patch.dict(rc._SOURCE_FETCHERS, purchase_orders=lambda *args: 106000.0), \
            patch.object(rc, "has_user_permission", return_value=True):
        with pytest.raises(HTTPException) as exc:
            rc.apply(db, req, user)
    assert exc.value.status_code == 409 and exc.value.detail["code"] == MISSING
    # In-memory state restored cleanly without needing a caller rollback.
    assert (rec.status, rec.total_fob_egp, rec.total_expenses_egp, rec.total_landed_cost_egp) == (
        "Approved", 100000, 25000, 125000
    )
    # Verify both the untouched settlement and the refusal audit row from a fresh DB session.
    fresh_session = sessionmaker(bind=db.get_bind())()
    try:
        fresh_rec = fresh_session.get(LandedCostSettlementRecord, rec.settlement_id)
        assert (fresh_rec.status, fresh_rec.total_fob_egp, fresh_rec.total_expenses_egp, fresh_rec.total_landed_cost_egp) == (
            "Approved", 100000, 25000, 125000
        )
        log = (
            fresh_session.query(RecalculationLog)
            .filter_by(target_entity_id=rec.settlement_id)
            .order_by(RecalculationLog.id.desc())
            .first()
        )
        assert log is not None and log.result_status == "blocked_fx_rate_missing"
        assert log.justification == "Documented change to PO amount"
    finally:
        fresh_session.close()


def test_approved_recalculation_with_justification_and_valid_rates_logs_change(db):
    from modules.recalculation.model import RecalculationLog

    _seed_deps(db)
    rec = _settlement(db, status="Approved")
    rec.item_landed_costs = [dict(rec.item_landed_costs[0], fob_total_egp=100000.0)]
    user = User(username="fx-ok", full_name="Review", email="ok@example.org",
                role="ADMIN", is_active=True, hashed_password="x")
    db.add(user)
    db.commit()
    req = RecalculationApplyRequest(target_entity_type="financial_settlement",
                                    target_entity_id=rec.settlement_id, source_page="test",
                                    justification="Confirmed revised supplier invoice")
    with patch.dict(rc._SOURCE_FETCHERS, purchase_orders=lambda *args: 106000.0), \
            patch.object(rc, "has_user_permission", return_value=True):
        result = rc.apply(db, req, user)
    db.refresh(rec)
    assert result.action_taken == "recalculated"
    assert (rec.status, rec.total_fob_egp, rec.total_expenses_egp, rec.total_landed_cost_egp) == (
        "Approved", 106000, 25000, 131000
    )
    log = db.query(RecalculationLog).filter_by(id=result.log_id).one()
    assert log.result_status == "success" and log.action_taken == "recalculated_approved"
    assert log.justification == "Confirmed revised supplier invoice"
