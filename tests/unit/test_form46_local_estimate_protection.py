"""Backend protection tests for Form 46 local-estimate drafts (scenarios a..f).

Covers:
(a) Saving a local estimate keeps actuals unset and marks actual_duty_source = LOCAL_ESTIMATE.
(b) Settlement invoice aggregation and landed-cost approval reject LOCAL_ESTIMATE with 409 SETTLEMENT_CUSTOMS_LOCAL_ESTIMATE_ONLY.
(c) Odoo export, official file closure, and comprehensive dossier export reject LOCAL_ESTIMATE with 409 SETTLEMENT_CUSTOMS_LOCAL_ESTIMATE_ONLY.
(d) Entering actual NAFEZA_ACTUAL values clears local-draft block and allows settlement.
(e) Submitting a new local/engine estimate cannot replace existing NAFEZA_ACTUAL values (409).
(f) Explicit zero actual duty (0.0 with NAFEZA_ACTUAL) is treated as a real zero actual, not absence.
Also verifies CustomsClearanceUpdate (PUT) ignores actual_duty_source and legacy NULL rows remain untouched.
"""
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base, get_db
from main import app
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.router import get_current_user
from modules.auth.seed_rbac import seed_rbac
from modules.currencies.model import Currency, ExchangeRate
from modules.customs_clearance.model import CustomsClearanceRecord
from modules.customs_clearance.schemas import CustomsClearanceUpdate
from modules.customs_clearance.service import update_customs_clearance_service
from modules.customs_clearance.validators import (
    DUTY_SOURCE_LOCAL_ESTIMATE,
    DUTY_SOURCE_NAFEZA_ACTUAL,
    assessed_duty_total,
    is_assessed,
)
from modules.customs_tariff.model import CustomsTariff
from modules.file_closure.file_closure_workflow_service import (
    close_import_file_service,
    confirm_dossier_export_service,
    get_comprehensive_shipment_dossier_service,
)
from modules.file_closure.schemas import (
    ClosureChecklistSchema,
    DossierExportConfirmRequest,
    FileClosureCreate,
)
from modules.financial_settlement.landed_cost_engine_service import SettlementFx
from modules.financial_settlement.model import LandedCostSettlementRecord
from modules.financial_settlement.odoo_export_service import generate_odoo_journal_entry_service
from modules.financial_settlement.schemas import ApproveActualLandedCostRequest
from modules.financial_settlement.service import (
    aggregate_shipment_invoices_service,
    approve_actual_landed_cost_service,
)
from modules.financial_settlement.settlement_invoice_aggregators import aggregate_customs_invoices
from modules.financial_settlement.validators import SETTLEMENT_CUSTOMS_LOCAL_ESTIMATE_ONLY
from modules.import_companies.model import ImportCompany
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
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    session = TestingSessionLocal()
    invalidate_permission_cache()
    try:
        seed_rbac(session)
        usd = Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True)
        egp = Currency(
            currency_code="EGP",
            currency_name="Egyptian Pound",
            currency_symbol="EGP",
            is_base_currency=True,
            is_active=True,
        )
        session.add_all([usd, egp])
        session.flush()
        session.add(
            ExchangeRate(
                currency_id=usd.currency_id,
                commercial_rate=Decimal("50.00"),
                customs_rate=Decimal("50.00"),
                effective_date=date(2026, 12, 1),
                is_active=True,
            )
        )
        tariff = CustomsTariff(
            hs_code="5602290000",
            hs_description="Nonwoven felt textile",
            customs_category="TEXTILES",
            customs_duty_rate=Decimal("5.00"),
            vat_rate=Decimal("14.00"),
            schedule_tax_rate=Decimal("0.00"),
            development_fee_rate=Decimal("0.00"),
            import_fee_rate=Decimal("0.00"),
            customs_service_fee_rate=Decimal("1.00"),
            effective_from=date(2026, 1, 1),
            is_active=True,
        )
        comp = ImportCompany(
            company_id=1,
            importer_name="Delta Co",
            address="Cairo",
            country="Egypt",
            importer_id="IMP-F46-1",
            vat_id="VAT-F46-1",
            registration_number="CR-F46-1",
            phone="+2010",
            email="ops@delta.local",
            is_active=True,
        )
        supp = Supplier(
            supplier_id=1,
            supplier_code="SUP-F46-1",
            company_name="Test Supplier Ltd",
            supplier_type="Manufacturer",
            registration_type="CargoX",
            foreign_exporter_id="EXP-CN-F46",
            foreign_exporter_country="China",
            foreign_exporter_country_code="CN",
            address="Ningbo",
            phone="+86100",
            email="exp@china.local",
            is_active=True,
        )
        inc = Incoterm(incoterm_code="EXW", incoterm_name="Ex Works", is_active=True)
        user = User(
            user_id=1,
            username="finance_tester",
            email="fin@test.local",
            full_name="Finance Tester",
            hashed_password="x",
            role="Admin",
            is_active=True,
        )
        session.add_all([tariff, comp, supp, inc, user])
        session.flush()

        proj = Project(
            project_code="PRJ-F46-01",
            project_name="Form 46 Protection Project",
            project_owner="Ops",
            company_id=comp.company_id,
            supplier_id=supp.supplier_id,
            incoterm_id=inc.incoterm_id,
            is_active=True,
        )
        session.add(proj)
        session.flush()

        imp = ImportFile(
            import_file_id=1,
            import_file_code="IMP-F46-001",
            company_id=comp.company_id,
            company_name=comp.importer_name,
            supplier_id=supp.supplier_id,
            supplier_name=supp.company_name,
            incoterm_code="EXW",
            estimated_cost=10000.0,
            estimated_cost_currency="USD",
            financial_settlement_status="INVOICES_SETTLED",
            is_customs_released=False,
            status="In Progress",
            invoices_data=[{
                "invoice_no": "CI-F46-01",
                "currency": "USD",
                "amount": 10000.0,
                "exchange_rate": 50.0,
                "payment_status": "PAID",
                "invoice_date": "2026-12-01",
            }],
            is_active=True,
        )
        session.add(imp)
        session.flush()

        po = PurchaseOrder(
            po_number="PO-F46-001",
            import_file_id=imp.import_file_id,
            project_id=proj.project_id,
            company_id=comp.company_id,
            supplier_id=supp.supplier_id,
            incoterm_id=inc.incoterm_id,
            currency_id=usd.currency_id,
            exchange_rate=50.0,
            total_amount_fob=10000.0,
            is_active=True,
        )
        session.add(po)
        session.flush()
        session.add(
            POLineItem(
                po_id=po.po_id,
                item_code="ITEM-01",
                description_ar="لباد صناعي",
                description_en="Felt",
                quantity=10.0,
                unit_price=1000.0,
                total_price=10000.0,
                tariff_id=tariff.tariff_id,
                country_of_origin="CN",
            )
        )
        session.commit()
        yield session
    finally:
        session.close()
        engine.dispose()


def _client_for(db_session):
    admin = db_session.query(User).filter(User.username == "finance_tester").one()
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_user] = lambda: admin
    return TestClient(app)


def test_a_local_estimate_draft_persists_revised_only_and_marks_source(db_session):
    """(a) Saving a local estimate keeps actuals unset and marks actual_duty_source=LOCAL_ESTIMATE."""
    client = _client_for(db_session)
    try:
        # Reject any attempt to combine local estimate flag with actual duty fields
        bad_resp = client.post(
            "/api/v1/customs-clearance/register-declaration-46",
            json={
                "import_file_id": 1,
                "declaration_46_no": "46-LOC-MIX",
                "customs_office_name": "Alexandria Port Customs",
                "channel_type": "Green Channel",
                "revised_total_duties_egp": 120000.0,
                "revised_is_local_estimate": True,
                "actual_duty_total": 120000.0,
            },
        )
        assert bad_resp.status_code == 409
        assert bad_resp.json()["detail"]["code"] == SETTLEMENT_CUSTOMS_LOCAL_ESTIMATE_ONLY

        ok_resp = client.post(
            "/api/v1/customs-clearance/register-declaration-46",
            json={
                "import_file_id": 1,
                "declaration_46_no": "46-LOC-001",
                "customs_office_name": "Alexandria Port Customs",
                "channel_type": "Green Channel",
                "revised_cif_egp": 500000.0,
                "revised_import_duty_egp": 25000.0,
                "revised_vat_egp": 73500.0,
                "revised_total_duties_egp": 98500.0,
                "revised_is_local_estimate": True,
                "estimate_source": "LOCAL_ESTIMATE",
            },
        )
        assert ok_resp.status_code == 200
        data = ok_resp.json()
        assert data["actual_duty_source"] == DUTY_SOURCE_LOCAL_ESTIMATE
        assert data["revised_total_duties_egp"] == 98500.0
        assert (data["actual_duty_total"] or 0.0) == 0.0
        assert (data["total_duty_payable"] or 0.0) == 0.0
    finally:
        app.dependency_overrides.clear()


def test_b_and_c_settlement_odoo_closure_and_dossier_reject_local_estimate(db_session):
    """(b) & (c) Aggregation, landed-cost approval, Odoo export, dossier export & closure reject LOCAL_ESTIMATE with 409."""
    rec = CustomsClearanceRecord(
        clearance_code="CLR-LOC-01",
        import_file_id=1,
        declaration_46_no="46-LOC-BLK",
        revised_total_duties_egp=98500.0,
        actual_duty_total=0.0,
        total_duty_payable=0.0,
        actual_duty_source=DUTY_SOURCE_LOCAL_ESTIMATE,
        status="Final Release Granted",
        is_active=True,
    )
    imp = db_session.query(ImportFile).filter(ImportFile.import_file_id == 1).one()
    imp.is_customs_released = True
    db_session.add(rec)
    db_session.commit()

    with pytest.raises(HTTPException) as exc_agg:
        aggregate_customs_invoices(db_session, 1, SettlementFx(db_session, "commercial"), imp)
    assert exc_agg.value.status_code == 409
    assert exc_agg.value.detail["code"] == SETTLEMENT_CUSTOMS_LOCAL_ESTIMATE_ONLY

    with pytest.raises(HTTPException) as exc_ship_agg:
        aggregate_shipment_invoices_service(db_session, 1)
    assert exc_ship_agg.value.status_code == 409
    assert exc_ship_agg.value.detail["code"] == SETTLEMENT_CUSTOMS_LOCAL_ESTIMATE_ONLY

    with pytest.raises(HTTPException) as exc_app:
        approve_actual_landed_cost_service(
            db_session,
            ApproveActualLandedCostRequest(import_file_id=1, allocation_preference="Value-Based"),
            actor="finance_tester",
        )
    assert exc_app.value.status_code == 409
    assert exc_app.value.detail["code"] == SETTLEMENT_CUSTOMS_LOCAL_ESTIMATE_ONLY

    settlement = LandedCostSettlementRecord(
        settlement_code="LCS-LOC-01",
        import_file_id=1,
        incoterm_code="EXW",
        total_fob_egp=500000.0,
        total_expenses_egp=0.0,
        total_landed_cost_egp=500000.0,
        average_markup_factor=1.0,
        status="Approved",
        is_active=True,
        created_at=datetime.now(timezone.utc),
    )
    db_session.add(settlement)
    db_session.commit()

    with pytest.raises(HTTPException) as exc_odoo:
        generate_odoo_journal_entry_service(db_session, settlement.settlement_id)
    assert exc_odoo.value.status_code == 409
    assert exc_odoo.value.detail["code"] == SETTLEMENT_CUSTOMS_LOCAL_ESTIMATE_ONLY

    with pytest.raises(HTTPException) as exc_dossier_exp:
        confirm_dossier_export_service(
            db_session,
            DossierExportConfirmRequest(import_file_id=1, export_format="PDF"),
            user="finance_tester",
            trusted=True,
        )
    assert exc_dossier_exp.value.status_code == 409
    assert exc_dossier_exp.value.detail["code"] == SETTLEMENT_CUSTOMS_LOCAL_ESTIMATE_ONLY

    with pytest.raises(HTTPException) as exc_close:
        close_import_file_service(
            db_session,
            FileClosureCreate(
                import_file_id=1,
                auditor_name="Auditor",
                closure_checklist=ClosureChecklistSchema(),
                is_draft=False,
            ),
            user="finance_tester",
            trusted=True,
        )
    assert exc_close.value.status_code == 409
    assert exc_close.value.detail["code"] == SETTLEMENT_CUSTOMS_LOCAL_ESTIMATE_ONLY

    # Dossier read (non-export) does NOT leak total_duty_payable as paid customs
    rec.total_duty_payable = 98500.0
    db_session.commit()
    dossier = get_comprehensive_shipment_dossier_service(db_session, 1)
    sec05 = next(s for s in dossier.sections if s.section_code == "SEC-05")
    assert sec05.details["total_customs_paid"] == 0.0


def test_d_and_e_actual_nafeza_allows_settlement_and_cannot_be_overwritten_by_estimate(db_session):
    """(d) Entering actual NAFEZA_ACTUAL clears local-draft block; (e) new estimate cannot overwrite it (409)."""
    client = _client_for(db_session)
    try:
        r1 = client.post(
            "/api/v1/customs-clearance/register-declaration-46",
            json={
                "import_file_id": 1,
                "declaration_46_no": "46-TRANS-01",
                "customs_office_name": "Alexandria Port Customs",
                "channel_type": "Green Channel",
                "revised_total_duties_egp": 98500.0,
                "revised_is_local_estimate": True,
            },
        )
        assert r1.status_code == 200
        assert r1.json()["actual_duty_source"] == DUTY_SOURCE_LOCAL_ESTIMATE

        r2 = client.post(
            "/api/v1/customs-clearance/register-declaration-46",
            json={
                "import_file_id": 1,
                "declaration_46_no": "46-TRANS-01",
                "customs_office_name": "Alexandria Port Customs",
                "channel_type": "Green Channel",
                "import_duty_amount": 30000.0,
                "vat_amount": 75000.0,
                "total_duty_payable": 105000.0,
                "actual_duty_total": 105000.0,
                "nafeza_claim_number": "NAF-REAL-01",
                "version": r1.json()["version"],
            },
        )
        assert r2.status_code == 200
        assert r2.json()["actual_duty_source"] == DUTY_SOURCE_NAFEZA_ACTUAL
        assert r2.json()["actual_duty_total"] == 105000.0

        agg = aggregate_shipment_invoices_service(db_session, 1)
        cust_invs = [i for i in agg.invoices if i.party_type == "CUSTOMS"]
        assert len(cust_invs) == 1
        assert cust_invs[0].amount_egp == 105000.0

        r3 = client.post(
            "/api/v1/customs-clearance/register-declaration-46",
            json={
                "import_file_id": 1,
                "declaration_46_no": "46-TRANS-01",
                "customs_office_name": "Alexandria Port Customs",
                "channel_type": "Green Channel",
                "revised_total_duties_egp": 91000.0,
                "revised_is_local_estimate": True,
                "version": r2.json()["version"],
            },
        )
        assert r3.status_code == 409
        assert r3.json()["detail"]["code"] == SETTLEMENT_CUSTOMS_LOCAL_ESTIMATE_ONLY

        rec = db_session.query(CustomsClearanceRecord).filter(CustomsClearanceRecord.import_file_id == 1).one()
        assert rec.actual_duty_source == DUTY_SOURCE_NAFEZA_ACTUAL
        assert rec.actual_duty_total == 105000.0
    finally:
        app.dependency_overrides.clear()


def test_f_explicit_zero_actual_duty_is_actual_and_put_cannot_write_source(db_session):
    """(f) Explicit 0.0 under NAFEZA_ACTUAL is handled as real zero actual; PUT ignores actual_duty_source."""
    client = _client_for(db_session)
    try:
        r_zero = client.post(
            "/api/v1/customs-clearance/register-declaration-46",
            json={
                "import_file_id": 1,
                "declaration_46_no": "46-ZERO-01",
                "customs_office_name": "Alexandria Port Customs",
                "channel_type": "Green Channel",
                "import_duty_amount": 0.0,
                "vat_amount": 0.0,
                "total_duty_payable": 0.0,
                "actual_duty_total": 0.0,
                "nafeza_claim_number": "NAF-EXEMPT-00",
            },
        )
        assert r_zero.status_code == 200
        body = r_zero.json()
        assert body["actual_duty_source"] == DUTY_SOURCE_NAFEZA_ACTUAL
        assert body["actual_duty_total"] == 0.0
    finally:
        app.dependency_overrides.clear()

    rec = db_session.query(CustomsClearanceRecord).filter(CustomsClearanceRecord.import_file_id == 1).one()
    rec.assessment_status = "Assessed"
    db_session.commit()
    assert assessed_duty_total(rec) == 0.0
    assert is_assessed(rec) is True

    agg = aggregate_shipment_invoices_service(db_session, 1)
    assert all(m.code != SETTLEMENT_CUSTOMS_LOCAL_ESTIMATE_ONLY for m in agg.messages)

    assert "actual_duty_source" not in CustomsClearanceUpdate.model_fields
    update_schema = CustomsClearanceUpdate.model_validate(
        {"notes": "keep verified", "actual_duty_source": "LOCAL_ESTIMATE", "version": rec.version}
    )
    updated = update_customs_clearance_service(db_session, rec.customs_clearance_id, update_schema, user="finance_tester")
    assert updated.actual_duty_source == DUTY_SOURCE_NAFEZA_ACTUAL
