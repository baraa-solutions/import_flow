"""Tests for RECALC-ADJ (OWN-09):
RECALC-ADJ-* adjustment rows created by apply_settlement_field_total must carry
explicit payer="Importer" and is_seller_paid=False so positive freight adjustments
under exporter-pays Incoterms (e.g. CIF) are not misclassified as seller-paid.
"""
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main
from database.database import Base, get_db
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.security import create_access_token, hash_password
from modules.currencies import service as currency_service
from modules.financial_settlement.landed_cost_engine_service import (
    apply_settlement_field_total,
    calculate_landed_cost_engine,
    is_seller_paid_expense,
    settlement_field_total,
)
from modules.financial_settlement.model import LandedCostSettlementRecord
from modules.financial_settlement.schemas import ExpenseInvoiceSchema
from modules.import_files.model import ImportFile
from modules.recalculation.service import _apply_field_to_entity, _get_entity_field_value
from modules.users.model import User


def _expense_row(invoice_no, category="Freight", amount_fx=1000.0, **extra):
    row = {
        "invoice_no": invoice_no,
        "category": category,
        "provider_name": "Carrier Co",
        "currency": "EGP",
        "amount_fx": amount_fx,
        "exchange_rate": 1.0,
        "amount_egp": amount_fx,
        "allocation_rule": "Volume-Based",
    }
    row.update(extra)
    return row


def _base_item():
    return {
        "item_code": "ITM-01",
        "item_name": "Industrial Pump",
        "qty": 1,
        "gross_weight_kg": 100.0,
        "cbm": 1.0,
        "fob_unit_egp": 10000.0,
        "fob_total_egp": 10000.0,
    }


@pytest.fixture
def db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    session = sessionmaker(autocommit=False, autoflush=False, bind=engine)()
    currency_service.clear_currency_cache()
    try:
        yield session
    finally:
        session.close()
        currency_service.clear_currency_cache()
        engine.dispose()


@pytest.fixture
def client_and_headers(db):
    user = User(
        username="admin_recalc_adj",
        email="admin_recalc_adj@example.com",
        full_name="Recalc Adj Admin",
        hashed_password=hash_password("TestPass123!"),
        role="ADMIN",
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token({"sub": str(user.user_id), "role": user.role})
    headers = {"Authorization": f"Bearer {token}"}

    invalidate_permission_cache()
    main.app.dependency_overrides[get_db] = lambda: db
    try:
        yield TestClient(main.app), headers
    finally:
        main.app.dependency_overrides.pop(get_db, None)
        invalidate_permission_cache()


def test_positive_freight_adjustment_under_cif_sets_importer_payer_and_is_idempotent():
    """Positive freight_cost_egp adjustment under CIF must carry payer=Importer,
    is_seller_paid=False, count in settlement_field_total & engine, and be idempotent."""
    base_rows = [_expense_row("FRT-SELLER-UNFLAGGED", category="Freight", amount_fx=11000.0)]

    first_rows = apply_settlement_field_total(base_rows, "freight_cost_egp", 5000.0, incoterm="CIF")
    adj_rows = [r for r in first_rows if r.get("invoice_no") == "RECALC-ADJ-freight_cost_egp"]
    assert len(adj_rows) == 1
    adj = adj_rows[0]
    assert adj["amount_egp"] == 5000.0
    assert adj["is_recalc_adjustment"] is True
    assert adj.get("payer") == "Importer"
    assert adj.get("is_seller_paid") is False
    assert is_seller_paid_expense(adj, incoterm="CIF") is False

    # Re-reading under CIF counts the adjustment instead of returning 0.0.
    assert settlement_field_total(first_rows, "freight_cost_egp", incoterm="CIF") == 5000.0

    # Landed cost engine includes the adjustment row under CIF (seller's 11,000 stays excluded).
    calc = calculate_landed_cost_engine([dict(r) for r in first_rows], [_base_item()], incoterm="CIF")
    assert calc["total_expenses_egp"] == 5000.0
    assert calc["total_landed_cost_egp"] == 15000.0

    # Re-applying the same target under CIF is idempotent (one adj row, still 5,000.0).
    second_rows = apply_settlement_field_total(first_rows, "freight_cost_egp", 5000.0, incoterm="CIF")
    second_adj_rows = [r for r in second_rows if r.get("invoice_no") == "RECALC-ADJ-freight_cost_egp"]
    assert len(second_adj_rows) == 1
    assert second_adj_rows[0]["amount_egp"] == 5000.0
    assert second_adj_rows[0].get("payer") == "Importer"
    assert second_adj_rows[0].get("is_seller_paid") is False
    assert settlement_field_total(second_rows, "freight_cost_egp", incoterm="CIF") == 5000.0

    # Recalculation helper round-trip under CIF also reads 5,000.0 and stays idempotent.
    settlement = SimpleNamespace(incoterm_code="CIF", expense_invoices=list(base_rows))
    assert _get_entity_field_value(settlement, "freight_cost_egp", "financial_settlement") == 0.0
    _apply_field_to_entity(settlement, "freight_cost_egp", 5000.0, "financial_settlement")
    assert _get_entity_field_value(settlement, "freight_cost_egp", "financial_settlement") == 5000.0
    _apply_field_to_entity(settlement, "freight_cost_egp", 5000.0, "financial_settlement")
    assert _get_entity_field_value(settlement, "freight_cost_egp", "financial_settlement") == 5000.0
    assert len([r for r in settlement.expense_invoices if r.get("invoice_no") == "RECALC-ADJ-freight_cost_egp"]) == 1


@pytest.mark.parametrize("incoterm", ["FOB", "EXW"])
def test_negative_and_positive_freight_adjustments_under_fob_and_exw(incoterm):
    base_rows = [_expense_row("FRT-1", category="Freight", amount_fx=11000.0)]

    # Negative adjustment: 11,000 -> 5,000 (-6,000)
    down_rows = apply_settlement_field_total(base_rows, "freight_cost_egp", 5000.0, incoterm=incoterm)
    down_adj = next(r for r in down_rows if r.get("invoice_no") == "RECALC-ADJ-freight_cost_egp")
    assert down_adj["amount_egp"] == -6000.0
    assert down_adj.get("payer") == "Importer"
    assert down_adj.get("is_seller_paid") is False
    assert settlement_field_total(down_rows, "freight_cost_egp", incoterm=incoterm) == 5000.0

    # Re-apply same target is idempotent
    down_again = apply_settlement_field_total(down_rows, "freight_cost_egp", 5000.0, incoterm=incoterm)
    assert settlement_field_total(down_again, "freight_cost_egp", incoterm=incoterm) == 5000.0
    assert len([r for r in down_again if r.get("invoice_no") == "RECALC-ADJ-freight_cost_egp"]) == 1

    # Positive adjustment: 11,000 -> 14,500 (+3,500)
    up_rows = apply_settlement_field_total(base_rows, "freight_cost_egp", 14500.0, incoterm=incoterm)
    up_adj = next(r for r in up_rows if r.get("invoice_no") == "RECALC-ADJ-freight_cost_egp")
    assert up_adj["amount_egp"] == 3500.0
    assert up_adj.get("payer") == "Importer"
    assert up_adj.get("is_seller_paid") is False
    assert settlement_field_total(up_rows, "freight_cost_egp", incoterm=incoterm) == 14500.0


@pytest.mark.parametrize(
    "field_name,category",
    [
        ("customs_duties_egp", "Customs Duty"),
        ("clearance_fees_egp", "Brokerage"),
    ],
)
def test_other_recalc_adj_fields_also_set_importer_payer(field_name, category):
    rows = apply_settlement_field_total([], field_name, 2500.0, incoterm="CIF")
    adj = next(r for r in rows if r.get("invoice_no") == f"RECALC-ADJ-{field_name}")
    assert adj["category"] == category
    assert adj["amount_egp"] == 2500.0
    assert adj.get("payer") == "Importer"
    assert adj.get("is_seller_paid") is False
    assert settlement_field_total(rows, field_name, incoterm="CIF") == 2500.0


def test_recalc_adj_round_trip_schema_and_put_endpoint(db, client_and_headers):
    client, headers = client_and_headers
    base_rows = [_expense_row("FRT-SELLER-UNFLAGGED", category="Freight", amount_fx=11000.0)]
    stored_expenses = apply_settlement_field_total(base_rows, "freight_cost_egp", 5000.0, incoterm="CIF")
    adj = next(r for r in stored_expenses if r.get("invoice_no") == "RECALC-ADJ-freight_cost_egp")

    # Direct ExpenseInvoiceSchema accepts payer="Importer", is_seller_paid=False, is_recalc_adjustment=True.
    parsed = ExpenseInvoiceSchema(**adj)
    assert parsed.payer == "Importer"
    assert parsed.is_seller_paid is False
    assert parsed.amount_egp == 5000.0

    imp = ImportFile(
        import_file_code="IMP-RECALC-ADJ-PUT",
        company_name="Delta Importer",
        supplier_name="Global Exporter",
        incoterm_code="CIF",
        is_active=True,
    )
    db.add(imp)
    db.commit()
    db.refresh(imp)

    calc = calculate_landed_cost_engine([dict(r) for r in stored_expenses], [_base_item()], incoterm="CIF")
    rec = LandedCostSettlementRecord(
        settlement_code="LCS-RECALC-ADJ-01",
        import_file_id=imp.import_file_id,
        incoterm_code="CIF",
        expense_invoices=stored_expenses,
        item_landed_costs=calc["item_landed_costs"],
        total_fob_egp=calc["total_fob_egp"],
        total_expenses_egp=calc["total_expenses_egp"],
        total_landed_cost_egp=calc["total_landed_cost_egp"],
        average_markup_factor=calc["average_markup_factor"],
        status="Draft",
        accountant_name="tester",
        is_active=True,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)

    res = client.put(
        f"/api/v1/financial-settlement/{rec.settlement_id}",
        json={
            "version": rec.version,
            "incoterm_code": "CIF",
            "expense_invoices": stored_expenses,
        },
        headers=headers,
    )
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["total_expenses_egp"] == 5000.0
    assert body["total_landed_cost_egp"] == 15000.0
    adj_after = next(r for r in body["expense_invoices"] if r["invoice_no"] == "RECALC-ADJ-freight_cost_egp")
    assert adj_after["payer"] == "Importer"
    assert adj_after["is_seller_paid"] is False
    assert adj_after["amount_egp"] == 5000.0
