"""Tests for F32:18 & ACC3-T14: ExpenseInvoiceSchema payer/is_seller_paid/invoice_date
validation & persistence, Incoterm-aware exclusion, and shared is_seller_paid_expense reuse.
"""
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main
from database.database import Base, get_db
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.security import create_access_token, hash_password
from modules.cargo_insurance.model import CargoInsuranceCertificate
from modules.currencies import service as currency_service
from modules.currencies.model import Currency, ExchangeRate
from modules.financial_settlement import odoo_export_service
from modules.financial_settlement.actual_settlement_service import settlement_expense_row
from modules.financial_settlement.landed_cost_engine_service import (
    SettlementFx,
    apply_settlement_field_total,
    calculate_landed_cost_engine,
    is_seller_paid_expense,
    settlement_field_total,
)
from modules.financial_settlement.model import LandedCostSettlementRecord
from modules.financial_settlement.odoo_export_service import generate_odoo_journal_entry_service
from modules.financial_settlement.settlement_invoice_aggregators import (
    aggregate_freight_invoices,
    aggregate_insurance_invoices,
)
from modules.freight_booking.model import ShipmentBooking
from modules.import_files.model import ImportFile
from modules.users.model import User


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
        username="admin_payer_test",
        email="admin_payer_test@example.com",
        full_name="Payer Test Admin",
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


def _seed_import_file(db, code="IMP-PAYER-001", incoterm="CIF"):
    imp = ImportFile(
        import_file_code=code,
        company_name="Delta Importer",
        supplier_name="Global Exporter",
        incoterm_code=incoterm,
        is_active=True,
    )
    db.add(imp)
    db.commit()
    db.refresh(imp)
    return imp


def _seed_usd_rate(db, rate="50.0000"):
    usd = Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True)
    db.add(usd)
    db.flush()
    db.add(
        ExchangeRate(
            currency_id=usd.currency_id,
            commercial_rate=Decimal(rate),
            customs_rate=Decimal(rate),
            effective_date=date(2020, 1, 1),
            is_active=True,
        )
    )
    db.commit()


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


def _expense_row(invoice_no, category="Freight", amount_fx=1000.0, **extra):
    row = {
        "invoice_no": invoice_no,
        "category": category,
        "provider_name": "Carrier Co",
        "currency": "EGP",
        "amount_fx": amount_fx,
        "exchange_rate": 1.0,
        "amount_egp": amount_fx,
        "allocation_rule": "Value-Based",
    }
    row.update(extra)
    return row


def test_post_cif_persists_fields_and_excludes_seller_and_unflagged_freight(db, client_and_headers):
    client, headers = client_and_headers
    imp = _seed_import_file(db, "IMP-CIF-POST", "CIF")

    payload = {
        "import_file_id": imp.import_file_id,
        "incoterm_code": "CIF",
        "expense_invoices": [
            _expense_row(
                "FRT-SELLER",
                amount_fx=5000.0,
                is_seller_paid=True,
                payer="SELLER",
                invoice_date="2025-02-01",
            ),
            _expense_row(
                "FRT-UNFLAGGED",
                amount_fx=6000.0,
                invoice_date="2025-02-02",
            ),
        ],
        "item_landed_costs": [_base_item()],
    }

    r = client.post("/api/v1/financial-settlement", json=payload, headers=headers)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["incoterm_code"] == "CIF"
    assert body["total_fob_egp"] == 10000.0
    assert body["total_expenses_egp"] == 0.0
    assert body["total_landed_cost_egp"] == 10000.0

    by_no = {row["invoice_no"]: row for row in body["expense_invoices"]}
    assert by_no["FRT-SELLER"]["payer"] == "Seller"
    assert by_no["FRT-SELLER"]["is_seller_paid"] is True
    assert by_no["FRT-SELLER"]["invoice_date"] == "2025-02-01"
    assert by_no["FRT-UNFLAGGED"]["invoice_date"] == "2025-02-02"
    assert by_no["FRT-UNFLAGGED"]["payer"] is None
    assert by_no["FRT-UNFLAGGED"]["is_seller_paid"] is None


def test_post_cif_explicit_importer_paid_freight_is_included(db, client_and_headers):
    client, headers = client_and_headers
    imp = _seed_import_file(db, "IMP-CIF-EXPLICIT", "CIF")

    payload = {
        "import_file_id": imp.import_file_id,
        "incoterm_code": "CIF",
        "expense_invoices": [
            _expense_row(
                "FRT-IMPORTER",
                amount_fx=2500.0,
                payer="Importer",
                invoice_date="2025-02-05",
            ),
            _expense_row(
                "FRT-BUYER",
                amount_fx=1500.0,
                is_seller_paid=False,
                payer="BUYER",
                invoice_date="2025-02-06",
            ),
        ],
        "item_landed_costs": [_base_item()],
    }

    r = client.post("/api/v1/financial-settlement", json=payload, headers=headers)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["total_expenses_egp"] == 4000.0
    assert body["total_landed_cost_egp"] == 14000.0

    by_no = {row["invoice_no"]: row for row in body["expense_invoices"]}
    assert by_no["FRT-IMPORTER"]["payer"] == "Importer"
    assert by_no["FRT-IMPORTER"]["is_seller_paid"] is False
    assert by_no["FRT-BUYER"]["payer"] == "Buyer"
    assert by_no["FRT-BUYER"]["is_seller_paid"] is False


def test_put_cfr_persists_fields_and_excludes_unflagged_freight(db, client_and_headers):
    client, headers = client_and_headers
    imp = _seed_import_file(db, "IMP-CFR-PUT", "FOB")

    create_payload = {
        "import_file_id": imp.import_file_id,
        "incoterm_code": "FOB",
        "expense_invoices": [
            _expense_row("FRT-1", amount_fx=4000.0, invoice_date="2025-03-01"),
        ],
        "item_landed_costs": [_base_item()],
    }
    created = client.post("/api/v1/financial-settlement", json=create_payload, headers=headers)
    assert created.status_code == 201, created.text
    created_body = created.json()
    assert created_body["total_expenses_egp"] == 4000.0
    assert created_body["total_landed_cost_egp"] == 14000.0
    assert created_body["expense_invoices"][0]["invoice_date"] == "2025-03-01"

    put_payload = {
        "version": created_body["version"],
        "incoterm_code": "CFR",
        "expense_invoices": [
            _expense_row("FRT-1", amount_fx=4000.0, invoice_date="2025-04-01"),
            _expense_row("FRT-2", amount_fx=3000.0, payer="Seller", invoice_date="2025-04-02"),
        ],
    }
    updated = client.put(
        f"/api/v1/financial-settlement/{created_body['settlement_id']}",
        json=put_payload,
        headers=headers,
    )
    assert updated.status_code == 200, updated.text
    body = updated.json()
    assert body["incoterm_code"] == "CFR"
    assert body["total_expenses_egp"] == 0.0
    assert body["total_landed_cost_egp"] == 10000.0

    by_no = {row["invoice_no"]: row for row in body["expense_invoices"]}
    assert by_no["FRT-1"]["invoice_date"] == "2025-04-01"
    assert by_no["FRT-2"]["payer"] == "Seller"
    assert by_no["FRT-2"]["is_seller_paid"] is True
    assert by_no["FRT-2"]["invoice_date"] == "2025-04-02"


@pytest.mark.parametrize(
    "payer,is_seller_paid",
    [
        ("Seller", False),
        ("SELLER", False),
        ("Exporter", False),
        ("Importer", True),
        ("BUYER", True),
    ],
)
def test_post_rejects_payer_conflict_422(db, client_and_headers, payer, is_seller_paid):
    client, headers = client_and_headers
    imp = _seed_import_file(db, f"IMP-CONF-{payer}-{is_seller_paid}", "CIF")

    payload = {
        "import_file_id": imp.import_file_id,
        "incoterm_code": "CIF",
        "expense_invoices": [
            _expense_row("FRT-CONF", amount_fx=3000.0, payer=payer, is_seller_paid=is_seller_paid),
        ],
        "item_landed_costs": [_base_item()],
    }
    r = client.post("/api/v1/financial-settlement", json=payload, headers=headers)
    assert r.status_code == 422, r.text


def test_put_rejects_payer_conflict_and_unknown_payer_422(db, client_and_headers):
    client, headers = client_and_headers
    imp = _seed_import_file(db, "IMP-PUT-422", "FOB")

    created = client.post(
        "/api/v1/financial-settlement",
        json={"import_file_id": imp.import_file_id, "incoterm_code": "FOB", "item_landed_costs": [_base_item()]},
        headers=headers,
    )
    assert created.status_code == 201, created.text
    s_id = created.json()["settlement_id"]
    ver = created.json()["version"]

    r_conflict = client.put(
        f"/api/v1/financial-settlement/{s_id}",
        json={
            "version": ver,
            "expense_invoices": [_expense_row("FRT-C", payer="Seller", is_seller_paid=False)],
        },
        headers=headers,
    )
    assert r_conflict.status_code == 422, r_conflict.text

    r_unknown = client.put(
        f"/api/v1/financial-settlement/{s_id}",
        json={
            "version": ver,
            "expense_invoices": [_expense_row("FRT-U", payer="THIRD_PARTY")],
        },
        headers=headers,
    )
    assert r_unknown.status_code == 422, r_unknown.text


@pytest.mark.parametrize("bad_payer", ["ALIEN_PARTY", "", "   ", "ThirdParty"])
def test_post_rejects_unknown_payer_422(db, client_and_headers, bad_payer):
    client, headers = client_and_headers
    imp = _seed_import_file(db, f"IMP-UNK-{abs(hash(bad_payer))}", "CIF")

    payload = {
        "import_file_id": imp.import_file_id,
        "incoterm_code": "CIF",
        "expense_invoices": [_expense_row("FRT-UNK", payer=bad_payer)],
        "item_landed_costs": [_base_item()],
    }
    r = client.post("/api/v1/financial-settlement", json=payload, headers=headers)
    assert r.status_code == 422, r.text


def test_post_rejects_invalid_invoice_date_422(db, client_and_headers):
    client, headers = client_and_headers
    imp = _seed_import_file(db, "IMP-BAD-DATE", "FOB")

    payload = {
        "import_file_id": imp.import_file_id,
        "incoterm_code": "FOB",
        "expense_invoices": [_expense_row("FRT-DATE", invoice_date="not-a-date")],
        "item_landed_costs": [_base_item()],
    }
    r = client.post("/api/v1/financial-settlement", json=payload, headers=headers)
    assert r.status_code == 422, r.text


def test_direct_engine_rejects_conflict_and_unknown_payer():
    items = [_base_item()]

    with pytest.raises(HTTPException) as exc1:
        calculate_landed_cost_engine(
            [_expense_row("C1", is_seller_paid=True, payer="BUYER")],
            items,
            incoterm="CIF",
        )
    assert exc1.value.status_code == 422

    with pytest.raises(HTTPException) as exc2:
        calculate_landed_cost_engine(
            [_expense_row("C2", is_seller_paid=False, payer="SELLER")],
            items,
            incoterm="CIF",
        )
    assert exc2.value.status_code == 422

    with pytest.raises(HTTPException) as exc3:
        calculate_landed_cost_engine(
            [_expense_row("U1", payer="ALIEN_PARTY")],
            items,
            incoterm="FOB",
        )
    assert exc3.value.status_code == 422


def test_direct_engine_incoterm_exclusion_matrix():
    expenses = [
        _expense_row("FRT", category="Freight", amount_fx=11000.0),
        _expense_row("INS", category="Insurance", amount_fx=1000.0),
        _expense_row("CUST", category="Customs Duty", amount_fx=2500.0),
    ]

    # CIF: seller pays freight & insurance; customs duty stays importer-paid.
    res_cif = calculate_landed_cost_engine([dict(e) for e in expenses], [_base_item()], incoterm="CIF")
    assert res_cif["total_expenses_egp"] == 2500.0
    assert res_cif["total_landed_cost_egp"] == 12500.0

    # CIF with no items: still excludes unflagged freight & insurance.
    res_cif_no_items = calculate_landed_cost_engine([dict(e) for e in expenses], [], incoterm="CIF")
    assert res_cif_no_items["total_expenses_egp"] == 2500.0
    assert res_cif_no_items["total_landed_cost_egp"] == 2500.0

    # CFR: seller pays freight ONLY; insurance is NOT included in CFR.
    res_cfr = calculate_landed_cost_engine([dict(e) for e in expenses], [_base_item()], incoterm="CFR")
    assert res_cfr["total_expenses_egp"] == 3500.0

    # CIP: seller pays freight & insurance.
    res_cip = calculate_landed_cost_engine([dict(e) for e in expenses], [_base_item()], incoterm="CIP")
    assert res_cip["total_expenses_egp"] == 2500.0

    # DDP: seller pays freight; insurance not included by is_insurance_included.
    res_ddp = calculate_landed_cost_engine([dict(e) for e in expenses], [_base_item()], incoterm="DDP")
    assert res_ddp["total_expenses_egp"] == 3500.0

    # FOB: importer pays everything.
    res_fob = calculate_landed_cost_engine([dict(e) for e in expenses], [_base_item()], incoterm="FOB")
    assert res_fob["total_expenses_egp"] == 14500.0

    # Explicit importer payer overrides CIF default.
    res_cif_override = calculate_landed_cost_engine(
        [_expense_row("FRT-OVR", category="Freight", amount_fx=4000.0, payer="Importer")],
        [_base_item()],
        incoterm="CIF",
    )
    assert res_cif_override["total_expenses_egp"] == 4000.0


def test_odoo_export_reuses_is_seller_paid_expense_and_excludes_incoterm_freight(db):
    assert not hasattr(odoo_export_service, "_is_seller_paid")
    assert odoo_export_service.is_seller_paid_expense is is_seller_paid_expense

    imp = _seed_import_file(db, "IMP-ODOO-CIF", "CIF")
    expenses = [
        _expense_row("FRT-SELLER", category="Freight", amount_fx=5000.0, payer="Seller", is_seller_paid=True),
        _expense_row("FRT-UNFLAGGED", category="Freight", amount_fx=6000.0),
        _expense_row("CU-1", category="Customs Duty", amount_fx=2000.0),
    ]
    calc = calculate_landed_cost_engine([dict(e) for e in expenses], [_base_item()], incoterm="CIF")
    assert calc["total_expenses_egp"] == 2000.0
    assert calc["total_landed_cost_egp"] == 12000.0

    rec = LandedCostSettlementRecord(
        settlement_code="LCS-ODOO-CIF-01",
        import_file_id=imp.import_file_id,
        incoterm_code="CIF",
        expense_invoices=expenses,
        total_fob_egp=calc["total_fob_egp"],
        total_expenses_egp=calc["total_expenses_egp"],
        total_landed_cost_egp=calc["total_landed_cost_egp"],
        average_markup_factor=calc["average_markup_factor"],
        item_landed_costs=calc["item_landed_costs"],
        status="Approved",
        accountant_name="acc",
        created_at=datetime(2026, 3, 10, 9, 30),
        is_active=True,
    )
    db.add(rec)
    db.commit()

    entry = generate_odoo_journal_entry_service(db, rec.settlement_id)
    assert entry.is_balanced is True
    assert entry.total_debit == 12000.0
    assert entry.total_credit == 12000.0
    labels = " ".join(line.label for line in entry.lines)
    assert "FRT-SELLER" not in labels
    assert "FRT-UNFLAGGED" not in labels
    assert "CU-1" in labels


def test_aggregators_tag_freight_and_insurance_under_exporter_pays_incoterms(db):
    _seed_usd_rate(db, "50.0000")
    fx = SettlementFx(db, "commercial")

    imp_cif = _seed_import_file(db, "IMP-AGG-CIF", "CIF")
    imp_fob = _seed_import_file(db, "IMP-AGG-FOB", "FOB")
    imp_cfr = _seed_import_file(db, "IMP-AGG-CFR", "CFR")

    for idx, imp in enumerate((imp_cif, imp_fob, imp_cfr), start=1):
        db.add(
            ShipmentBooking(
                booking_code=f"BKG-PAYER-{idx}",
                booking_confirmation_no=f"CONF-{idx}",
                import_file_id=imp.import_file_id,
                total_freight_cost_usd=1000.0,
                stripping_fees_egp=500.0,
                status="Confirmed",
                booking_confirmation_date=datetime.now(timezone.utc),
                is_active=True,
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
            )
        )
        db.add(
            CargoInsuranceCertificate(
                certificate_code=f"INS-PAYER-{idx}",
                policy_number=f"POL-PAYER-{idx}",
                import_file_id=imp.import_file_id,
                insured_entity_name="Delta",
                insurance_company_name="Misr Insurance",
                port_of_loading="Shanghai",
                port_of_discharge="Alexandria",
                currency="EGP",
                total_payable_premium=1000.0,
                exchange_rate=1.0,
                is_active=True,
                created_at=datetime.now(timezone.utc),
                updated_at=datetime.now(timezone.utc),
            )
        )
    db.commit()

    # CIF: freight & insurance tagged seller-paid; CFS stripping is NOT.
    cif_frt_rows = aggregate_freight_invoices(db, imp_cif.import_file_id, fx, imp_cif)
    cif_main_frt = next(r for r in cif_frt_rows if r.category == "Ocean/Air Freight")
    cif_strip = next(r for r in cif_frt_rows if r.category_code == "CFS_STRIPPING_FEE")
    assert cif_main_frt.is_seller_paid is True and cif_main_frt.payer == "Seller"
    assert cif_strip.is_seller_paid is not True

    cif_ins_rows = aggregate_insurance_invoices(db, imp_cif.import_file_id, fx, incoterm=imp_cif.incoterm_code)
    assert cif_ins_rows[0].is_seller_paid is True and cif_ins_rows[0].payer == "Seller"

    # settlement_expense_row propagates payer & is_seller_paid
    stored_row = settlement_expense_row(cif_main_frt, "Value-Based")
    assert stored_row["is_seller_paid"] is True
    assert stored_row["payer"] == "Seller"

    # CFR: freight tagged seller-paid; insurance NOT seller-paid.
    cfr_frt_rows = aggregate_freight_invoices(db, imp_cfr.import_file_id, fx, imp_cfr)
    cfr_main_frt = next(r for r in cfr_frt_rows if r.category == "Ocean/Air Freight")
    assert cfr_main_frt.is_seller_paid is True and cfr_main_frt.payer == "Seller"
    cfr_ins_rows = aggregate_insurance_invoices(db, imp_cfr.import_file_id, fx, incoterm=imp_cfr.incoterm_code)
    assert cfr_ins_rows[0].is_seller_paid is False and cfr_ins_rows[0].payer == "Importer"

    # FOB: freight & insurance tagged importer-paid.
    fob_frt_rows = aggregate_freight_invoices(db, imp_fob.import_file_id, fx, imp_fob)
    fob_main_frt = next(r for r in fob_frt_rows if r.category == "Ocean/Air Freight")
    assert fob_main_frt.is_seller_paid is False and fob_main_frt.payer == "Importer"
    fob_ins_rows = aggregate_insurance_invoices(db, imp_fob.import_file_id, fx, incoterm=imp_fob.incoterm_code)
    assert fob_ins_rows[0].is_seller_paid is False and fob_ins_rows[0].payer == "Importer"


# ── Review Round 1 findings (#1 CRITICAL, #2 HIGH, #3 MEDIUM, #4 MEDIUM) ─────

def test_r1_critical1_cif_approve_actual_and_odoo_journal_balanced(db):
    """CRITICAL #1: CIF approve_actual_landed_cost_service excludes seller-paid freight/insurance
    from total_landed_cost_egp so the generated Odoo journal stays balanced."""
    from modules.customs_clearance.model import CustomsClearanceRecord
    from modules.financial_settlement.actual_settlement_service import (
        approve_actual_landed_cost_service,
        calculate_actual_landed_cost_service,
    )
    from modules.financial_settlement.schemas import ApproveActualLandedCostRequest
    from modules.incoterms.model import Incoterm
    from modules.projects.model import Project
    from modules.purchase_orders.model import POLineItem, PurchaseOrder
    from modules.suppliers.model import Supplier

    _seed_usd_rate(db, "50.0000")
    usd = db.query(Currency).filter(Currency.currency_code == "USD").first()
    supplier = Supplier(
        supplier_code="SUP-R1-CIF",
        company_name="CIF Exporter",
        supplier_type="Manufacturer",
        registration_type="CargoX",
        foreign_exporter_id="EXP-R1",
        foreign_exporter_country="Germany",
        foreign_exporter_country_code="DE",
        address="DE",
        is_active=True,
    )
    inc = Incoterm(incoterm_code="CIF", incoterm_name="Cost Insurance Freight", is_active=True)
    db.add_all([supplier, inc])
    db.flush()
    project = Project(
        project_code="PRJ-R1-CIF",
        project_name="R1 CIF Project",
        project_owner="ops",
        company_id=1,
        supplier_id=supplier.supplier_id,
        incoterm_id=inc.incoterm_id,
        is_active=True,
    )
    db.add(project)
    db.flush()
    imp = ImportFile(
        import_file_code="IMP-R1-CIF",
        company_id=1,
        company_name="Delta Importer",
        supplier_id=supplier.supplier_id,
        supplier_name="CIF Exporter",
        incoterm_code="CIF",
        financial_settlement_status="INVOICES_SETTLED",
        invoices_data=[
            {
                "invoice_no": "CI-R1-1",
                "currency": "USD",
                "amount": 10000.0,
                "exchange_rate": 50.0,
                "payment_status": "PAID",
                "invoice_date": "2026-03-01",
            }
        ],
        is_active=True,
    )
    db.add(imp)
    db.flush()
    po = PurchaseOrder(
        po_number="PO-R1-CIF",
        import_file_id=imp.import_file_id,
        project_id=project.project_id,
        company_id=1,
        supplier_id=supplier.supplier_id,
        incoterm_id=inc.incoterm_id,
        currency_id=usd.currency_id,
        total_amount_fob=10000.0,
        exchange_rate=50.0,
        country_of_origin="DE",
        is_active=True,
    )
    db.add(po)
    db.flush()
    db.add(
        POLineItem(
            po_id=po.po_id,
            item_code="ITM-R1-1",
            description_ar="مضخة",
            description_en="Pump",
            quantity=10.0,
            unit_price=1000.0,
            total_price=10000.0,
            gross_weight_kg=500.0,
            total_cbm=4.0,
            country_of_origin="DE",
        )
    )
    db.add(
        ShipmentBooking(
            booking_code="BKG-R1-CIF",
            booking_confirmation_no="CONF-R1-CIF",
            import_file_id=imp.import_file_id,
            total_freight_cost_usd=2000.0,  # 100,000 EGP — seller-paid under CIF
            status="Confirmed",
            booking_confirmation_date=datetime(2026, 3, 1, tzinfo=timezone.utc),
            is_active=True,
            created_at=datetime(2026, 3, 1, tzinfo=timezone.utc),
            updated_at=datetime(2026, 3, 1, tzinfo=timezone.utc),
        )
    )
    db.add(
        CargoInsuranceCertificate(
            certificate_code="INS-R1-CIF",
            policy_number="POL-R1-CIF",
            import_file_id=imp.import_file_id,
            insured_entity_name="Delta Importer",
            insurance_company_name="Misr Insurance",
            port_of_loading="Hamburg",
            port_of_discharge="Alexandria",
            currency="USD",
            total_payable_premium=200.0,  # 10,000 EGP — seller-paid under CIF
            exchange_rate=50.0,
            is_active=True,
            created_at=datetime(2026, 3, 1, tzinfo=timezone.utc),
            updated_at=datetime(2026, 3, 1, tzinfo=timezone.utc),
        )
    )
    db.add(
        CustomsClearanceRecord(
            clearance_code="CLR-R1-CIF",
            import_file_id=imp.import_file_id,
            declaration_46_no="D46-R1-CIF",
            total_duty_payable=40000.0,
            duty_paid_amount=40000.0,
            status="Final Release Granted",
            is_active=True,
        )
    )
    db.commit()

    calc = calculate_actual_landed_cost_service(db, imp.import_file_id)
    assert calc.actual_total_fob_egp == 500000.0
    assert calc.actual_total_expenses_egp == 40000.0
    assert calc.actual_total_landed_cost_egp == 540000.0

    approved = approve_actual_landed_cost_service(
        db,
        ApproveActualLandedCostRequest(import_file_id=imp.import_file_id),
        actor="finance",
    )
    assert approved.actual_landed_cost_total_egp == 540000.0
    rec = db.get(LandedCostSettlementRecord, approved.settlement_id)
    assert rec.total_expenses_egp == 40000.0
    assert rec.total_landed_cost_egp == 540000.0
    tagged_seller_rows = [e for e in rec.expense_invoices if e.get("is_seller_paid") is True]
    assert len(tagged_seller_rows) == 2
    assert all(e.get("payer") == "Seller" for e in tagged_seller_rows)

    entry = generate_odoo_journal_entry_service(db, approved.settlement_id)
    assert entry.is_balanced is True
    assert entry.total_debit == 540000.0
    assert entry.total_credit == 540000.0


@pytest.mark.parametrize(
    "category",
    [
        "Inland Freight",
        "Local Freight",
        "Domestic Freight",
        "شحن داخلي",
        "تحميل وشحن",
        "Container Repair",
        "Equipment Repair",
    ],
)
@pytest.mark.parametrize("incoterm", ["CIF", "CFR", "CIP", "CPT", "DAP", "DPU", "DDP"])
def test_r1_high2_non_international_freight_and_repair_not_excluded(category, incoterm):
    """HIGH #2: Inland/local/domestic freight, loading & shipping, and repair rows must NOT be
    classified as international freight or excluded under exporter-pays Incoterms."""
    exp = _expense_row("ROW-1", category=category, amount_fx=1500.0)
    assert is_seller_paid_expense(exp, incoterm=incoterm) is False
    calc = calculate_landed_cost_engine([dict(exp)], [_base_item()], incoterm=incoterm)
    assert calc["total_expenses_egp"] == 1500.0
    assert calc["total_landed_cost_egp"] == 11500.0


def test_r1_medium3_trailing_whitespace_shipping_excluded_under_cif():
    """MEDIUM #3: Category 'Shipping ' with trailing whitespace is normalized and excluded under CIF."""
    exp = _expense_row("SHP-1", category="Shipping ", amount_fx=3000.0)
    assert is_seller_paid_expense(exp, incoterm="CIF") is True
    calc = calculate_landed_cost_engine([dict(exp)], [_base_item()], incoterm="CIF")
    assert calc["total_expenses_egp"] == 0.0
    assert calc["total_landed_cost_egp"] == 10000.0


@pytest.mark.parametrize("bad_date", ["not-a-date", "2026-01-15garbage", "2026-13-01"])
def test_r1_medium4_invalid_invoice_date_rejected_http_and_engine(db, client_and_headers, bad_date):
    """MEDIUM #4: Full invoice_date string must be validated in both HTTP schema and direct engine calls."""
    client, headers = client_and_headers
    imp = _seed_import_file(db, f"IMP-BADDATE-{abs(hash(bad_date))}", "FOB")
    payload = {
        "import_file_id": imp.import_file_id,
        "incoterm_code": "FOB",
        "expense_invoices": [_expense_row("DT-BAD", invoice_date=bad_date)],
        "item_landed_costs": [_base_item()],
    }
    r = client.post("/api/v1/financial-settlement", json=payload, headers=headers)
    assert r.status_code == 422, r.text

    with pytest.raises(HTTPException) as exc:
        calculate_landed_cost_engine(
            [_expense_row("DT-BAD", invoice_date=bad_date)],
            [_base_item()],
            incoterm="FOB",
        )
    assert exc.value.status_code == 422


def test_settlement_field_total_and_apply_honor_incoterm():
    """MEDIUM #3: settlement_field_total and apply_settlement_field_total must forward incoterm."""
    rows = [_expense_row("FRT-UNFLAGGED", category="Freight", amount_fx=11000.0)]

    assert settlement_field_total(rows, "freight_cost_egp", incoterm="CIF") == 0.0
    assert settlement_field_total(rows, "freight_cost_egp", incoterm="FOB") == 11000.0

    # Under CIF with target 0.0, seller-paid freight must NOT produce a negative adjustment row.
    cif_zero = apply_settlement_field_total(rows, "freight_cost_egp", 0.0, incoterm="CIF")
    assert not any(r.get("invoice_no") == "RECALC-ADJ-freight_cost_egp" for r in cif_zero)

    # Under CIF with target 5000.0, adjustment is +5000.0 (not -6000.0).
    cif_applied = apply_settlement_field_total(rows, "freight_cost_egp", 5000.0, incoterm="CIF")
    cif_adj = [r for r in cif_applied if r.get("invoice_no") == "RECALC-ADJ-freight_cost_egp"]
    assert len(cif_adj) == 1
    assert cif_adj[0]["amount_egp"] == 5000.0

    # Under FOB with target 5000.0, adjustment is -6000.0 against the importer's 11,000 freight.
    fob_applied = apply_settlement_field_total(rows, "freight_cost_egp", 5000.0, incoterm="FOB")
    fob_adj = [r for r in fob_applied if r.get("invoice_no") == "RECALC-ADJ-freight_cost_egp"]
    assert len(fob_adj) == 1
    assert fob_adj[0]["amount_egp"] == -6000.0


def test_recalculation_helpers_honor_settlement_incoterm_code():
    """MEDIUM #3: recalculation helpers must honor entity.incoterm_code so CIF freight is not treated as importer cost."""
    from types import SimpleNamespace

    from modules.recalculation.service import _apply_field_to_entity, _get_entity_field_value

    cif_settlement = SimpleNamespace(
        incoterm_code="CIF",
        expense_invoices=[_expense_row("FRT-UNFLAGGED", category="Freight", amount_fx=11000.0)],
    )
    assert _get_entity_field_value(cif_settlement, "freight_cost_egp", "financial_settlement") == 0.0

    _apply_field_to_entity(cif_settlement, "freight_cost_egp", 0.0, "financial_settlement")
    assert not any(
        r.get("invoice_no") == "RECALC-ADJ-freight_cost_egp"
        for r in cif_settlement.expense_invoices
    )

    _apply_field_to_entity(cif_settlement, "freight_cost_egp", 5000.0, "financial_settlement")
    cif_adj = [
        r for r in cif_settlement.expense_invoices
        if r.get("invoice_no") == "RECALC-ADJ-freight_cost_egp"
    ]
    assert len(cif_adj) == 1
    assert cif_adj[0]["amount_egp"] == 5000.0

    fob_settlement = SimpleNamespace(
        incoterm_code="FOB",
        expense_invoices=[_expense_row("FRT-UNFLAGGED", category="Freight", amount_fx=11000.0)],
    )
    assert _get_entity_field_value(fob_settlement, "freight_cost_egp", "financial_settlement") == 11000.0
