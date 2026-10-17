"""
Unit tests for BE01-T17:
Recalculation: no silent zero freight / insurance, no fabricated file code (BE01-F19).

Verifies:
1. Tariff fixture valid on date, PO line USD 1000, customs rate 50.0, no freight ->
   final_fob_egp == 50000.00, final_cif_egp == 50000.00, freight_provided is False,
   insurance_provided is False, RECALC_FREIGHT_MISSING in messages.
2. With freight_egp=5000, insurance_egp=500 ->
   final_cif_egp == 55500.00, freight_provided is True, insurance_provided is True.
3. Negative values rejected: freight_egp=-1 -> 422, insurance_egp=-1 -> 422.
4. import_file_code uses the real column without fallback fabrication.
"""
from datetime import date, timedelta
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base, get_db
from main import app
from modules.auth.permissions import require_permission
from modules.auth.router import get_current_user
from modules.currencies.model import Currency
from modules.customs_consultation.service import CustomsConsultationService
from modules.customs_tariff.model import CustomsTariff
from modules.import_companies.model import ImportCompany
from modules.import_documentation.model import POPackingReconciliationSession
from modules.import_files.model import ImportFile
from modules.incoterms.model import Incoterm
from modules.projects.model import Project
from modules.purchase_orders.model import POLineItem, PurchaseOrder
from modules.suppliers.model import Supplier
from modules.users.model import User


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine, autoflush=False)()

    try:
        # 1. Master data
        comp = ImportCompany(
            importer_name="الشركة المصرية للاستيراد",
            address="Cairo, Egypt",
            country="Egypt",
            importer_id="IMP-REG-01",
            importer_id_expiry=date.today() + timedelta(days=365),
            vat_id="VAT-EG-01",
            vat_id_expiry=date.today() + timedelta(days=365),
            registration_number="CR-1001",
            registration_expiry=date.today() + timedelta(days=365),
            phone="+201000000001",
            email="import@company.eg",
        )
        session.add(comp)

        sup = Supplier(
            supplier_code="SUP-CN-01",
            company_name="Shanghai Trading Co",
            supplier_type="Exporter",
            registration_type="Commercial",
            foreign_exporter_id="EXP-CN-01",
            foreign_exporter_country="China",
            foreign_exporter_country_code="CN",
            address="Shanghai",
            phone="+8610000001",
            email="export@shanghai.cn",
        )
        session.add(sup)

        incoterm = Incoterm(incoterm_code="FOB", incoterm_name="Free On Board", is_active=True)
        currency = Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True)
        session.add_all([incoterm, currency])
        session.commit()

        proj = Project(
            project_code="PRJ-2026-01",
            project_name="Customs Recalc Project",
            project_owner="Logistics Lead",
            company_id=comp.company_id,
            supplier_id=sup.supplier_id,
            incoterm_id=incoterm.incoterm_id,
            is_active=True,
        )
        session.add(proj)
        session.commit()

        # Tariff fixture valid on date: customs duty 10%, VAT 14%
        tariff = CustomsTariff(
            hs_code="6802.99",
            hs_description="جرانيت ورخام مشغل",
            customs_duty_rate=10.0,
            vat_rate=14.0,
            schedule_tax_rate=0.0,
            development_fee_rate=0.0,
            customs_service_fee_rate=0.0,
            effective_from=date(2020, 1, 1),
            effective_to=date(2030, 12, 31),
        )
        session.add(tariff)
        session.commit()

        # Import file with real code
        imp_file = ImportFile(
            import_file_code="REAL-FILE-2026-99",
            company_id=comp.company_id,
            company_name=comp.importer_name,
            supplier_id=sup.supplier_id,
            supplier_name=sup.company_name,
            pi_number="PI-2026-99",
            status="In Progress",
        )
        session.add(imp_file)
        session.commit()

        # PO Line: 10 units @ 100 USD = 1000 USD
        po = PurchaseOrder(
            po_number="PO-2026-99",
            import_file_id=imp_file.import_file_id,
            project_id=proj.project_id,
            company_id=comp.company_id,
            supplier_id=sup.supplier_id,
            incoterm_id=incoterm.incoterm_id,
            currency_id=currency.currency_id,
            total_amount_fob=1000.0,
        )
        session.add(po)
        session.commit()

        po_item = POLineItem(
            po_id=po.po_id,
            description_ar="رخام جرانيت",
            tariff_id=tariff.tariff_id,
            quantity=10.0,
            unit_price=100.0,
            total_price=1000.0,
            country_of_origin="CN",
        )
        session.add(po_item)
        session.commit()

        # Reconciled invoice matching PO line: 10 units @ 100 USD = 1000 USD
        reconciliation = POPackingReconciliationSession(
            session_code="REC-2026-001",
            import_file_id=imp_file.import_file_id,
            final_invoice_number="INV-FINAL-2026-01",
            currency="USD",
            total_invoice_amount=1000.0,
            is_safe_for_certification=True,
            overall_status="FULLY_MATCHED",
            reconciled_invoice_items=[
                {
                    "item_name": "رخام جرانيت",
                    "hs_code": "6802.99",
                    "quantity": 10.0,
                    "unit_price": 100.0,
                    "total_price": 1000.0,
                    "country_of_origin": "CN",
                }
            ],
        )
        session.add(reconciliation)
        session.commit()

        yield session
    finally:
        session.close()
        engine.dispose()


@pytest.fixture
def client(db_session):
    test_user = User(
        user_id=1,
        username="tester",
        email="tester@company.eg",
        full_name="Tester",
        role="Admin",
        is_active=True,
    )

    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_user] = lambda: test_user
    app.dependency_overrides[require_permission("customs_clearance.view")] = lambda: test_user

    with TestClient(app) as c:
        yield c

    app.dependency_overrides.clear()


def test_recalculation_without_freight_flags_and_warning(db_session):
    """When freight_egp is None, CIF = FOB, freight_provided=False, RECALC_FREIGHT_MISSING present."""
    imp_file = db_session.query(ImportFile).first()

    res = CustomsConsultationService.recalculate_from_reconciliation_service(
        db_session,
        import_file_id=imp_file.import_file_id,
        exchange_rate=50.0,
        freight_egp=None,
        insurance_egp=None,
        estimate_date=date(2026, 6, 1),
    )

    # 1000 USD * 50.0 = 50,000 EGP FOB
    assert res.final_fob_egp == 50000.00
    # No freight / insurance provided -> CIF = FOB = 50,000 EGP
    assert res.final_cif_egp == 50000.00
    assert res.freight_provided is False
    assert res.insurance_provided is False
    # import_file_code must match the real column (no fabricated IMP-000x fallback)
    assert res.import_file_code == "REAL-FILE-2026-99"

    # Warning message RECALC_FREIGHT_MISSING must be present
    message_codes = [m.code for m in res.messages]
    assert "RECALC_FREIGHT_MISSING" in message_codes


def test_recalculation_with_freight_and_insurance(db_session):
    """When freight and insurance are provided, CIF = FOB + freight + insurance, flags are True."""
    imp_file = db_session.query(ImportFile).first()

    res = CustomsConsultationService.recalculate_from_reconciliation_service(
        db_session,
        import_file_id=imp_file.import_file_id,
        exchange_rate=50.0,
        freight_egp=5000.0,
        insurance_egp=500.0,
        estimate_date=date(2026, 6, 1),
    )

    assert res.final_fob_egp == 50000.00
    # CIF = 50,000 + 5,000 + 500 = 55,500 EGP
    assert res.final_cif_egp == 55500.00
    assert res.freight_provided is True
    assert res.insurance_provided is True
    assert res.import_file_code == "REAL-FILE-2026-99"

    # No RECALC_FREIGHT_MISSING message
    message_codes = [m.code for m in res.messages]
    assert "RECALC_FREIGHT_MISSING" not in message_codes


def test_recalculation_endpoint_validation_negative_freight(client, db_session):
    """Endpoint rejects negative freight_egp with HTTP 422."""
    imp_file = db_session.query(ImportFile).first()

    payload = {
        "import_file_id": imp_file.import_file_id,
        "exchange_rate": 50.0,
        "freight_egp": -1.0,
    }
    response = client.post("/api/v1/customs-consultations/recalculate-from-reconciliation", json=payload)
    assert response.status_code == 422


def test_recalculation_endpoint_validation_negative_insurance(client, db_session):
    """Endpoint rejects negative insurance_egp with HTTP 422."""
    imp_file = db_session.query(ImportFile).first()

    payload = {
        "import_file_id": imp_file.import_file_id,
        "exchange_rate": 50.0,
        "insurance_egp": -1.0,
    }
    response = client.post("/api/v1/customs-consultations/recalculate-from-reconciliation", json=payload)
    assert response.status_code == 422


def test_recalculation_endpoint_success_contract(client, db_session):
    """Endpoint returns additive flags, messages, and real import_file_code in API response."""
    imp_file = db_session.query(ImportFile).first()

    # Case A: without freight -> flags False, message present
    payload_no_freight = {
        "import_file_id": imp_file.import_file_id,
        "exchange_rate": 50.0,
    }
    resp = client.post(
        "/api/v1/customs-consultations/recalculate-from-reconciliation",
        json=payload_no_freight,
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["import_file_code"] == "REAL-FILE-2026-99"
    assert data["final_fob_egp"] == 50000.00
    assert data["final_cif_egp"] == 50000.00
    assert data["freight_provided"] is False
    assert data["insurance_provided"] is False
    assert any(m["code"] == "RECALC_FREIGHT_MISSING" for m in data["messages"])

    # Case B: with freight and insurance -> flags True, CIF increased, no missing freight message
    payload_with_freight = {
        "import_file_id": imp_file.import_file_id,
        "exchange_rate": 50.0,
        "freight_egp": 5000.0,
        "insurance_egp": 500.0,
    }
    resp2 = client.post(
        "/api/v1/customs-consultations/recalculate-from-reconciliation",
        json=payload_with_freight,
    )
    assert resp2.status_code == 200, resp2.text
    data2 = resp2.json()
    assert data2["import_file_code"] == "REAL-FILE-2026-99"
    assert data2["final_fob_egp"] == 50000.00
    assert data2["final_cif_egp"] == 55500.00
    assert data2["freight_provided"] is True
    assert data2["insurance_provided"] is True
    assert not any(m["code"] == "RECALC_FREIGHT_MISSING" for m in data2["messages"])
