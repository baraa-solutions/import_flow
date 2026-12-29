"""Tests for RECALC-ADJ (OWN-09):
RECALC-ADJ-* adjustment rows created by apply_settlement_field_total must carry
explicit payer="Importer" and is_seller_paid=False so positive freight adjustments
under exporter-pays Incoterms (e.g. CIF/CFR/CIP/DAP/DDP) are not misclassified as seller-paid.
Also verifies stale RECALC-ADJ-freight_cost_egp is dropped when incoterm_code switches
between IMPORTER_PAYS_FREIGHT and EXPORTER_PAYS_FREIGHT groups.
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


def _seed_settlement(db, code, incoterm, expenses):
    imp = ImportFile(
        import_file_code=f"IMP-{code}",
        company_name="Delta Importer",
        supplier_name="Global Exporter",
        incoterm_code=incoterm,
        is_active=True,
    )
    db.add(imp)
    db.commit()
    db.refresh(imp)

    calc = calculate_landed_cost_engine([dict(r) for r in expenses], [_base_item()], incoterm=incoterm)
    rec = LandedCostSettlementRecord(
        settlement_code=f"LCS-{code}",
        import_file_id=imp.import_file_id,
        incoterm_code=incoterm,
        expense_invoices=expenses,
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
    return rec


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


@pytest.mark.parametrize("incoterm", ["CIF", "CFR", "CIP", "DAP", "DDP"])
def test_positive_freight_adjustment_under_exporter_pays_sets_importer_payer_and_is_idempotent(incoterm):
    """Positive freight_cost_egp adjustment under exporter-pays Incoterms must carry
    payer=Importer, is_seller_paid=False, count in settlement_field_total & engine, and be idempotent."""
    base_rows = [_expense_row("FRT-SELLER-UNFLAGGED", category="Freight", amount_fx=11000.0)]

    first_rows = apply_settlement_field_total(base_rows, "freight_cost_egp", 5000.0, incoterm=incoterm)
    adj_rows = [r for r in first_rows if r.get("invoice_no") == "RECALC-ADJ-freight_cost_egp"]
    assert len(adj_rows) == 1
    adj = adj_rows[0]
    assert adj["amount_egp"] == 5000.0
    assert adj["is_recalc_adjustment"] is True
    assert adj.get("payer") == "Importer"
    assert adj.get("is_seller_paid") is False
    assert is_seller_paid_expense(adj, incoterm=incoterm) is False

    # Re-reading under the exporter-pays Incoterm counts the adjustment instead of returning 0.0.
    assert settlement_field_total(first_rows, "freight_cost_egp", incoterm=incoterm) == 5000.0

    # Landed cost engine includes the adjustment row (seller's 11,000 stays excluded).
    calc = calculate_landed_cost_engine([dict(r) for r in first_rows], [_base_item()], incoterm=incoterm)
    assert calc["total_expenses_egp"] == 5000.0
    assert calc["total_landed_cost_egp"] == 15000.0

    # Re-applying the same target is strictly idempotent.
    second_rows = apply_settlement_field_total(first_rows, "freight_cost_egp", 5000.0, incoterm=incoterm)
    assert second_rows == first_rows
    assert settlement_field_total(second_rows, "freight_cost_egp", incoterm=incoterm) == 5000.0

    # Recalculation helper round-trip also reads 5,000.0 and stays idempotent.
    settlement = SimpleNamespace(incoterm_code=incoterm, expense_invoices=list(base_rows))
    assert _get_entity_field_value(settlement, "freight_cost_egp", "financial_settlement") == 0.0
    _apply_field_to_entity(settlement, "freight_cost_egp", 5000.0, "financial_settlement")
    assert _get_entity_field_value(settlement, "freight_cost_egp", "financial_settlement") == 5000.0
    _apply_field_to_entity(settlement, "freight_cost_egp", 5000.0, "financial_settlement")
    assert _get_entity_field_value(settlement, "freight_cost_egp", "financial_settlement") == 5000.0
    assert len([r for r in settlement.expense_invoices if r.get("invoice_no") == "RECALC-ADJ-freight_cost_egp"]) == 1


def test_negative_freight_adjustment_under_cif_with_explicit_importer_freight():
    """Explicit importer-paid freight 11,000 under CIF adjusted down to 5,000 yields -6,000
    with payer=Importer, is_seller_paid=False, and stays idempotent."""
    base_rows = [
        _expense_row(
            "FRT-IMPORTER",
            category="Freight",
            amount_fx=11000.0,
            payer="Importer",
            is_seller_paid=False,
        )
    ]

    down_rows = apply_settlement_field_total(base_rows, "freight_cost_egp", 5000.0, incoterm="CIF")
    down_adj = next(r for r in down_rows if r.get("invoice_no") == "RECALC-ADJ-freight_cost_egp")
    assert down_adj["amount_egp"] == -6000.0
    assert down_adj.get("payer") == "Importer"
    assert down_adj.get("is_seller_paid") is False
    assert is_seller_paid_expense(down_adj, incoterm="CIF") is False
    assert settlement_field_total(down_rows, "freight_cost_egp", incoterm="CIF") == 5000.0

    calc = calculate_landed_cost_engine([dict(r) for r in down_rows], [_base_item()], incoterm="CIF")
    assert calc["total_expenses_egp"] == 5000.0
    assert calc["total_landed_cost_egp"] == 15000.0

    down_again = apply_settlement_field_total(down_rows, "freight_cost_egp", 5000.0, incoterm="CIF")
    assert down_again == down_rows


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

    # Re-apply same target is idempotent and keeps adjustment fields intact
    down_again = apply_settlement_field_total(down_rows, "freight_cost_egp", 5000.0, incoterm=incoterm)
    assert down_again == down_rows
    down_again_adj = [r for r in down_again if r.get("invoice_no") == "RECALC-ADJ-freight_cost_egp"]
    assert len(down_again_adj) == 1
    assert down_again_adj[0]["amount_egp"] == -6000.0
    assert down_again_adj[0].get("payer") == "Importer"
    assert down_again_adj[0].get("is_seller_paid") is False
    assert settlement_field_total(down_again, "freight_cost_egp", incoterm=incoterm) == 5000.0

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

    # Note: declaring is_recalc_adjustment and extra="forbid" on ExpenseInvoiceSchema is owned by M6;
    # until then, extra fields are ignored by Pydantic while payer & is_seller_paid are validated and kept.
    parsed = ExpenseInvoiceSchema(**adj)
    assert parsed.payer == "Importer"
    assert parsed.is_seller_paid is False
    assert parsed.amount_egp == 5000.0

    rec = _seed_settlement(db, "RECALC-ADJ-01", "CIF", stored_expenses)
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


@pytest.mark.parametrize("resend_invoices", [False, True])
def test_put_fob_to_cif_drops_stale_freight_recalc_adj(db, client_and_headers, resend_invoices):
    """Switching FOB (FRT-1=11000 + RECALC-ADJ=-6000 -> 5000) to CIF must NOT leave
    a stale -6000 adjustment producing total_expenses_egp = -6000.0.
    Non-freight adjustment rows (e.g. customs_duties_egp) must be preserved."""
    client, headers = client_and_headers
    base_rows = [_expense_row("FRT-1", category="Freight", amount_fx=11000.0)]
    stored = apply_settlement_field_total(base_rows, "freight_cost_egp", 5000.0, incoterm="FOB")
    stored = apply_settlement_field_total(stored, "customs_duties_egp", 2000.0, incoterm="FOB")
    rec = _seed_settlement(db, f"FOB-CIF-{int(resend_invoices)}", "FOB", stored)
    assert rec.total_expenses_egp == 7000.0  # 11000 - 6000 + 2000

    payload = {"version": rec.version, "incoterm_code": "CIF"}
    if resend_invoices:
        payload["expense_invoices"] = stored

    res = client.put(f"/api/v1/financial-settlement/{rec.settlement_id}", json=payload, headers=headers)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["incoterm_code"] == "CIF"
    # Stale RECALC-ADJ-freight_cost_egp (-6000) dropped; FRT-1 excluded as seller-paid; customs adj (2000) kept.
    assert not any(r["invoice_no"] == "RECALC-ADJ-freight_cost_egp" for r in body["expense_invoices"])
    assert any(r["invoice_no"] == "RECALC-ADJ-customs_duties_egp" for r in body["expense_invoices"])
    assert body["total_expenses_egp"] == 2000.0
    assert body["total_landed_cost_egp"] == 12000.0


def test_put_cif_to_fob_drops_stale_freight_recalc_adj_and_same_group_keeps_it(db, client_and_headers):
    client, headers = client_and_headers

    # CIF -> FOB drops stale positive freight adjustment.
    cif_base = [_expense_row("FRT-SELLER-UNFLAGGED", category="Freight", amount_fx=11000.0)]
    cif_stored = apply_settlement_field_total(cif_base, "freight_cost_egp", 5000.0, incoterm="CIF")
    cif_rec = _seed_settlement(db, "CIF-FOB-DROP", "CIF", cif_stored)
    assert cif_rec.total_expenses_egp == 5000.0

    res_cross = client.put(
        f"/api/v1/financial-settlement/{cif_rec.settlement_id}",
        json={"version": cif_rec.version, "incoterm_code": "FOB"},
        headers=headers,
    )
    assert res_cross.status_code == 200, res_cross.text
    cross_body = res_cross.json()
    assert cross_body["incoterm_code"] == "FOB"
    assert not any(r["invoice_no"] == "RECALC-ADJ-freight_cost_egp" for r in cross_body["expense_invoices"])
    assert cross_body["total_expenses_egp"] == 11000.0
    assert cross_body["total_landed_cost_egp"] == 21000.0

    # FOB -> EXW (same IMPORTER_PAYS_FREIGHT group) preserves RECALC-ADJ-freight_cost_egp.
    fob_base = [_expense_row("FRT-1", category="Freight", amount_fx=11000.0)]
    fob_stored = apply_settlement_field_total(fob_base, "freight_cost_egp", 5000.0, incoterm="FOB")
    fob_rec = _seed_settlement(db, "FOB-EXW-KEEP", "FOB", fob_stored)
    assert fob_rec.total_expenses_egp == 5000.0

    res_same = client.put(
        f"/api/v1/financial-settlement/{fob_rec.settlement_id}",
        json={"version": fob_rec.version, "incoterm_code": "EXW"},
        headers=headers,
    )
    assert res_same.status_code == 200, res_same.text
    same_body = res_same.json()
    assert same_body["incoterm_code"] == "EXW"
    adj_kept = next(r for r in same_body["expense_invoices"] if r["invoice_no"] == "RECALC-ADJ-freight_cost_egp")
    assert adj_kept["amount_egp"] == -6000.0
    assert same_body["total_expenses_egp"] == 5000.0
    assert same_body["total_landed_cost_egp"] == 15000.0
