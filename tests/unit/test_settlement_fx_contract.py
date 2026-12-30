"""CLO-01/02 HTTP contract. Only authentication and the database dependency are replaced."""
from datetime import date
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from modules.currencies.model import Currency, ExchangeRate
from modules.currencies.service import clear_currency_cache
from modules.financial_settlement import router as routes
from modules.financial_settlement.landed_cost_engine_service import SettlementFx
from modules.financial_settlement.model import LandedCostSettlementRecord
from modules.freight_quotations.model import FreightQuotationItem, FreightRFQRequest
from modules.purchase_orders.model import PurchaseOrder
from tests.unit.test_phase09_characterization import db, seed_shipment  # noqa: F401

ROOT = "/api/v1/financial-settlement"
MISSING = "SETTLEMENT_FX_RATE_MISSING"


@pytest.fixture
def api(db):
    app = FastAPI()
    app.include_router(routes.router)
    app.dependency_overrides[routes.get_db] = lambda: db
    for dep in (routes.get_current_user, routes.CALCULATE, routes.VIEW):
        app.dependency_overrides[dep] = lambda: SimpleNamespace(username="fx-test")
    with TestClient(app) as client:
        yield client


@pytest.fixture
def shipment(db):
    imp = seed_shipment(db, commercial_rate="50", po_rate=50, cbm=(10, 5))
    imp.financial_settlement_status = "PENDING_SETTLEMENT"
    imp.incoterm_code = "EXW"
    imp.estimated_cost = 25000
    imp.invoices_data = [dict(imp.invoices_data[0], amount=25000, exchange_rate=50)]
    imp.swift_no = "TEST-PAID"
    po = db.query(PurchaseOrder).filter_by(import_file_id=imp.import_file_id).one()
    po.total_amount_fob = 25000
    po.incoterm.incoterm_code = "EXW"
    machine = next(line for line in po.line_items if line.item_code == "ITM-MAC-01")
    machine.unit_price = 2000
    machine.total_price = 20000
    db.add(Currency(currency_code="EUR", currency_name="Euro", currency_symbol="EUR"))
    db.commit()
    return imp


def add_rate(db, value=55):
    eur = db.query(Currency).filter_by(currency_code="EUR").one()
    row = ExchangeRate(currency_id=eur.currency_id, commercial_rate=value, customs_rate=value,
                       effective_date=date(2020, 1, 1), is_active=True)
    db.add(row)
    db.commit()
    return row


def award(db, imp, amount, currency="EUR"):
    rfq = FreightRFQRequest(import_file_id=imp.import_file_id, rfq_code="FX-RFQ", title="FX",
                            pol_name="Origin", pod_name="Destination", crd_date=date.today(), status="Awarded")
    db.add(rfq)
    db.flush()
    quote = FreightQuotationItem(rfq_id=rfq.rfq_id, provider_id=1, provider_name="Carrier",
                                 currency_code=currency, ocean_freight_cost=amount, total_cost=amount,
                                 sailing_date=date.today(), estimated_arrival_date=date.today(), is_awarded=True)
    db.add(quote)
    db.flush()
    rfq.selected_quotation_id = quote.quotation_id
    db.commit()


def confirm(api, imp, ack=False):
    body = {"import_file_id": imp.import_file_id}
    if ack:
        body["acknowledge_unpaid"] = True
    return api.post(f"{ROOT}/confirm-invoices-settlement", json=body)


def approve(api, imp):
    return api.post(f"{ROOT}/approve-actual-landed-cost", json={"import_file_id": imp.import_file_id})


def assert_blocked(response, db, imp, *, currency="EUR", item=None, code=MISSING):
    db.expire_all()
    rec = db.query(LandedCostSettlementRecord).filter_by(import_file_id=imp.import_file_id).first()
    assert response.status_code == 409, (response.json(), rec and rec.expense_invoices)
    detail = response.json()["detail"]
    assert detail["code"] == code, detail
    if currency:
        assert detail["currency"] == currency
    if item:
        assert item in str(detail), detail
    assert rec is None
    assert imp.financial_settlement_status != "COST_ALLOCATED"


@pytest.mark.parametrize("amount,ack", [(100, False), (1000, False), (1000, True)])
def test_missing_freight_rate_precedes_unpaid_gate(db, shipment, api, amount, ack):
    award(db, shipment, amount)
    response = confirm(api, shipment, ack)
    assert_blocked(response, db, shipment, item="EST-FRT-ACCRUAL")
    assert shipment.financial_settlement_status == "PENDING_SETTLEMENT"


def test_approval_rejects_unpriced_freight_on_legacy_confirmation(db, shipment, api):
    award(db, shipment, 100)
    shipment.financial_settlement_status = "INVOICES_SETTLED"
    db.commit()
    assert_blocked(approve(api, shipment), db, shipment, item="EST-FRT-ACCRUAL")


@pytest.mark.parametrize("view", ["invoices-aggregation", "calculate-actual-landed-cost", "simulate-file"])
def test_unpriced_preview_warns_without_inventing_an_egp_amount(db, shipment, api, view):
    award(db, shipment, 100)
    url = f"{ROOT}/{view}/{shipment.import_file_id}"
    aggregation = view == "invoices-aggregation"
    response = api.get(url) if aggregation else api.post(url, json={})
    assert response.status_code == 200, response.text
    data = response.json()
    if aggregation:
        line = next(r for r in data["invoices"] if r["invoice_no"] == "EST-FRT-ACCRUAL")
        assert line["amount_egp"] is None and line["exchange_rate"] is None, line
    elif view == "simulate-file":
        assert data["total_freight_egp"] is None
    else:
        assert data["actual_total_landed_cost_egp"] is None
    assert any(m["code"] == MISSING and "EUR" in str(m["params"])
               and "EST-FRT-ACCRUAL" in str(m["params"]) for m in data["messages"])


def test_eur_55_reaches_approved_expense_and_item_totals(db, shipment, api):
    award(db, shipment, 100)
    add_rate(db)
    assert confirm(api, shipment, True).json()["total_settled_egp"] == 1255500
    assert approve(api, shipment).status_code == 200
    db.expire_all()
    rec = db.query(LandedCostSettlementRecord).one()
    assert rec.status == "Approved" and rec.total_landed_cost_egp == 1255500
    row, = rec.expense_invoices
    assert (row["currency"], row["amount_fx"], row["exchange_rate"], row["amount_egp"]) == ("EUR", 100, 55, 5500)
    assert sum(line["allocated_freight_egp"] for line in rec.item_landed_costs) == 5500


def test_late_rate_does_not_retroactively_confirm_failed_request(db, shipment, api):
    award(db, shipment, 100)
    first = confirm(api, shipment)
    add_rate(db)
    second = approve(api, shipment)
    assert (first.status_code, second.status_code) == (409, 409), (first.json(), second.json())
    assert first.json()["detail"]["code"] == MISSING
    assert second.json()["detail"]["code"] == "INVOICES_NOT_SETTLED"
    assert db.query(LandedCostSettlementRecord).count() == 0


@pytest.mark.parametrize(
    "change,clear_cache",
    [
        pytest.param("disappear", False, id="disappear-warm"),
        pytest.param("disappear", True, id="disappear-cleared"),
        pytest.param("change", False, id="change-warm"),
        pytest.param("change", True, id="change-cleared"),
    ],
)
def test_confirmation_rate_must_still_match_at_approval(db, shipment, api, clear_cache, change):
    award(db, shipment, 100)
    rate = add_rate(db)
    assert confirm(api, shipment, True).json()["total_settled_egp"] == 1255500
    assert SettlementFx(db).rate("EUR") == 55
    # Simulate an external writer without invalidating the process cache.
    if change == "disappear":
        rate.is_active = False
    else:
        rate.commercial_rate = 60
    db.commit()
    if clear_cache:
        clear_currency_cache()
    response = approve(api, shipment)
    db.expire_all()
    assert response.status_code == 409, response.text
    detail = response.json()["detail"]
    expected_code = MISSING if change == "disappear" else "SETTLEMENT_FX_RATE_CHANGED"
    assert detail["code"] == expected_code, detail
    assert "EUR" in str(detail)
    assert db.query(LandedCostSettlementRecord).count() == 0
    assert shipment.financial_settlement_status == "INVOICES_SETTLED"


@pytest.mark.parametrize("remaining,ack,expected", [(100, False, 409), (100, True, 200),
                                                    (0.02, False, 409), (0.01, False, 200)])
def test_readiness_gate_uses_egp_balance_independently_of_fx(db, shipment, api, remaining, ack, expected):
    award(db, shipment, remaining, "EGP")
    response = confirm(api, shipment, ack)
    assert response.status_code == expected, response.text
    if expected == 409:
        assert response.json()["detail"]["code"] == "INVOICES_NOT_READY"
        assert shipment.financial_settlement_status == "PENDING_SETTLEMENT"
    else:
        assert response.json()["total_settled_egp"] == 1250000 + remaining


def test_readiness_display_truncates_99_992_percent(db, shipment, api):
    award(db, shipment, 100, "EGP")
    data = api.get(f"{ROOT}/invoices-aggregation/{shipment.import_file_id}").json()
    assert (data["total_paid_egp"], data["total_remaining_egp"]) == (1250000, 100)
    assert data["settlement_readiness_percent"] == 99.99


def test_foreign_quote_without_currency_cannot_borrow_usd(db, shipment, api):
    award(db, shipment, 100, None)
    assert_blocked(confirm(api, shipment, True), db, shipment, currency=None,
                   code="SETTLEMENT_CURRENCY_MISSING")


def test_documented_parity_is_distinct_from_missing_rate(db, shipment, api):
    award(db, shipment, 100)
    add_rate(db, 1)
    response = confirm(api, shipment, True)
    assert response.status_code == 200 and response.json()["total_settled_egp"] == 1250100
    assert approve(api, shipment).json()["actual_landed_cost_total_egp"] == 1250100


def test_reconfirm_after_rate_change_approves_at_new_live_rate(db, shipment, api):
    award(db, shipment, 100)
    rate = add_rate(db, 55)
    assert confirm(api, shipment, True).json()["total_settled_egp"] == 1255500
    rate.commercial_rate = 60
    db.commit()

    blocked = approve(api, shipment)
    assert blocked.status_code == 409, blocked.text
    detail = blocked.json()["detail"]
    assert detail["code"] == "SETTLEMENT_FX_RATE_CHANGED"
    assert detail["currency"] == "EUR"
    assert db.query(LandedCostSettlementRecord).count() == 0

    # Re-open confirmation status and re-confirm at live rate 60.
    shipment.financial_settlement_status = "PENDING_SETTLEMENT"
    db.commit()
    reconfirmed = confirm(api, shipment, True)
    assert reconfirmed.status_code == 200, reconfirmed.text
    assert reconfirmed.json()["total_settled_egp"] == 1256000

    approved = approve(api, shipment)
    assert approved.status_code == 200, approved.text
    db.expire_all()
    rec = db.query(LandedCostSettlementRecord).one()
    assert rec.status == "Approved" and rec.total_landed_cost_egp == 1256000
    assert rec.expense_invoices[0]["exchange_rate"] == 60


def test_approval_detects_high_precision_decimal_drift_with_warm_cache(db, shipment, api):
    from decimal import Decimal

    award(db, shipment, 100)
    rate = add_rate(db, Decimal("55.12345678"))
    confirmed = confirm(api, shipment, True)
    assert confirmed.status_code == 200, confirmed.text
    rate.commercial_rate = Decimal("55.12345679")
    db.commit()

    response = approve(api, shipment)
    assert response.status_code == 409, response.text
    detail = response.json()["detail"]
    assert detail["code"] == "SETTLEMENT_FX_RATE_CHANGED"
    assert detail["currency"] == "EUR"
    assert detail["confirmed_rate"] == "55.12345678"
    assert detail["live_rate"] == "55.12345679"
    assert db.query(LandedCostSettlementRecord).count() == 0


def test_approval_detects_deactivated_currency_with_warm_cache(db, shipment, api):
    award(db, shipment, 100)
    add_rate(db, 55)
    assert confirm(api, shipment, True).status_code == 200
    eur = db.query(Currency).filter_by(currency_code="EUR").one()
    eur.is_active = False
    db.commit()

    response = approve(api, shipment)
    assert response.status_code == 409, response.text
    detail = response.json()["detail"]
    assert detail["code"] == MISSING
    assert detail["currency"] == "EUR"
    assert db.query(LandedCostSettlementRecord).count() == 0


def test_approval_detects_newer_effective_date_rate_row_with_warm_cache(db, shipment, api):
    award(db, shipment, 100)
    add_rate(db, 55)
    assert confirm(api, shipment, True).status_code == 200
    eur = db.query(Currency).filter_by(currency_code="EUR").one()
    db.add(ExchangeRate(
        currency_id=eur.currency_id,
        commercial_rate=60,
        customs_rate=60,
        effective_date=date.today(),
        is_active=True,
    ))
    db.commit()

    response = approve(api, shipment)
    assert response.status_code == 409, response.text
    detail = response.json()["detail"]
    assert detail["code"] == "SETTLEMENT_FX_RATE_CHANGED"
    assert detail["currency"] == "EUR"
    assert db.query(LandedCostSettlementRecord).count() == 0


@pytest.mark.parametrize("change", ["change", "disappear"])
def test_approval_detects_customs_fx_rate_drift_with_warm_cache(db, shipment, api, change):
    from datetime import datetime

    usd = db.query(Currency).filter_by(currency_code="USD").one()
    usd_rate = db.query(ExchangeRate).filter_by(currency_id=usd.currency_id).one()
    shipment.form46_date = datetime(2026, 5, 1)
    db.commit()

    confirmed = confirm(api, shipment, True)
    assert confirmed.status_code == 200, confirmed.text
    snap_rates = shipment.financial_settlement_fx_snapshot["rates"]
    assert any(r["currency"] == "USD" and r["rate_type"] == "customs" for r in snap_rates), snap_rates

    if change == "change":
        usd_rate.customs_rate = 58
    else:
        usd_rate.is_active = False
    db.commit()

    response = approve(api, shipment)
    db.expire_all()
    assert response.status_code == 409, response.text
    detail = response.json()["detail"]
    assert detail["code"] == (MISSING if change == "disappear" else "SETTLEMENT_FX_RATE_CHANGED"), detail
    assert detail["currency"] == "USD"
    assert db.query(LandedCostSettlementRecord).count() == 0
    assert shipment.financial_settlement_status == "INVOICES_SETTLED"


def test_approval_rejects_new_currency_added_after_confirmation(db, shipment, api):
    from modules.demurrage_detention.model import DemurrageTracking

    award(db, shipment, 100)
    add_rate(db, 55)
    assert confirm(api, shipment, True).status_code == 200

    # Add a new USD line using the dynamic commercial rate (exchange_rate=0 -> live lookup).
    db.add(DemurrageTracking(
        import_file_id=shipment.import_file_id,
        tracking_code="DND-NEW-USD",
        currency="USD",
        carrier_name="Carrier",
        bill_of_lading_no="BL-NEW",
        port_name="Port",
        discharge_date=date.today(),
        total_demurrage_fx=10,
        exchange_rate=0,
        total_cost_egp=0,
    ))
    db.commit()

    response = approve(api, shipment)
    db.expire_all()
    assert response.status_code == 409, response.text
    detail = response.json()["detail"]
    assert detail["code"] == "SETTLEMENT_FX_RATE_CHANGED", detail
    assert detail["currency"] == "USD"
    assert detail["confirmed_rate"] is None
    assert db.query(LandedCostSettlementRecord).count() == 0


def test_approval_rejects_foreign_line_added_to_egp_only_confirmation(db, shipment, api):
    from modules.demurrage_detention.model import DemurrageTracking

    shipment.invoices_data = [dict(shipment.invoices_data[0], currency="EGP", exchange_rate=1)]
    po = db.query(PurchaseOrder).filter_by(import_file_id=shipment.import_file_id).one()
    egp = db.query(Currency).filter_by(currency_code="EGP").first()
    if egp is None:
        egp = Currency(currency_code="EGP", currency_name="Egyptian Pound", currency_symbol="EGP", is_base_currency=True)
        db.add(egp)
        db.flush()
    po.currency = egp
    po.exchange_rate = 1
    db.commit()

    add_rate(db, 55)
    assert confirm(api, shipment, True).status_code == 200
    assert shipment.financial_settlement_fx_snapshot["rates"] == []

    db.add(DemurrageTracking(
        import_file_id=shipment.import_file_id,
        tracking_code="DND-EGP-TO-EUR",
        currency="EUR",
        carrier_name="Carrier",
        bill_of_lading_no="BL-EUR",
        port_name="Port",
        discharge_date=date.today(),
        total_demurrage_fx=10,
        exchange_rate=0,
        total_cost_egp=0,
    ))
    db.commit()

    response = approve(api, shipment)
    db.expire_all()
    assert response.status_code == 409, response.text
    detail = response.json()["detail"]
    assert detail["code"] == "SETTLEMENT_FX_RATE_CHANGED", detail
    assert detail["currency"] == "EUR"
    assert detail["confirmed_rate"] is None
    assert db.query(LandedCostSettlementRecord).count() == 0


def test_approval_rejects_different_on_date_added_after_confirmation(db, shipment, api):
    from datetime import timedelta
    from modules.demurrage_detention.model import DemurrageTracking

    award(db, shipment, 100)
    add_rate(db, 55)
    assert confirm(api, shipment, True).status_code == 200

    earlier_date = date.today() - timedelta(days=5)
    db.add(DemurrageTracking(
        import_file_id=shipment.import_file_id,
        tracking_code="DND-NEW-DATE",
        currency="EUR",
        carrier_name="Carrier",
        bill_of_lading_no="BL-DATE",
        port_name="Port",
        discharge_date=earlier_date,
        total_demurrage_fx=10,
        exchange_rate=0,
        total_cost_egp=0,
    ))
    db.commit()

    response = approve(api, shipment)
    db.expire_all()
    assert response.status_code == 409, response.text
    detail = response.json()["detail"]
    assert detail["code"] == "SETTLEMENT_FX_RATE_CHANGED", detail
    assert detail["currency"] == "EUR"
    assert detail["on_date"] == earlier_date.isoformat()
    assert detail["confirmed_rate"] is None
    assert db.query(LandedCostSettlementRecord).count() == 0


@pytest.mark.parametrize("bad_snapshot", ["corrupted", {"rates": "not-a-list"}, {"rates": ["bad-entry"]}])
def test_approval_fails_closed_on_corrupted_snapshot(db, shipment, api, bad_snapshot):
    shipment.financial_settlement_status = "INVOICES_SETTLED"
    shipment.financial_settlement_fx_snapshot = bad_snapshot
    db.commit()

    response = approve(api, shipment)
    db.expire_all()
    assert response.status_code == 409, response.text
    assert response.json()["detail"]["code"] == "SETTLEMENT_FX_RATE_CHANGED"
    assert db.query(LandedCostSettlementRecord).count() == 0


def test_approval_rejects_nan_live_rate_as_409_not_500(db, shipment, api):
    from decimal import Decimal
    from unittest.mock import patch

    award(db, shipment, 100)
    add_rate(db, 55)
    assert confirm(api, shipment, True).status_code == 200

    with patch(
        "modules.currencies.service.CurrencyService.get_exact_rate_to_egp",
        return_value=(Decimal("NaN"), date(2020, 1, 1), 1),
    ):
        response = approve(api, shipment)
    db.expire_all()
    assert response.status_code == 409, response.text
    detail = response.json()["detail"]
    assert detail["code"] == MISSING, detail
    assert detail["currency"] == "EUR"
    assert db.query(LandedCostSettlementRecord).count() == 0
