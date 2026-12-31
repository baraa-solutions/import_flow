"""
Tracing tests for every normal path that sets ``actual_duty_total`` or ``total_duty_payable``
on ``CustomsClearanceRecord``, run end-to-end into ``approve_actual_landed_cost_service``
WITHOUT calling ``reconcile-duty-components``.

Production code is NOT modified. Tests record actual current behavior on ``5e418f47``:
- Paths that succeed cleanly into Approved settlement without reconcile.
- Paths that fail with 409 ``SETTLEMENT_CUSTOMS_COMPONENTS_INCOMPLETE`` (exposed honestly).
"""

from datetime import date, datetime, timezone

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main  # noqa: F401 - register all ORM models
from database.database import Base
from modules.currencies.model import Currency
from modules.customs_clearance.model import CustomsClearanceRecord
from modules.customs_clearance.schemas import (
    CustomsClearanceCreate,
    CustomsClearanceUpdate,
    CustomsDeclaration46Submit,
    DutyPaymentRequestSubmit,
    FinalDutyAssessmentSubmit,
)
from modules.customs_clearance.service import (
    assess_final_customs_duties_service,
    create_customs_clearance_service,
    record_duty_payment_request_service,
    register_customs_declaration_46_service,
    update_customs_clearance_service,
)
from modules.financial_settlement.schemas import ApproveActualLandedCostRequest
from modules.financial_settlement.service import approve_actual_landed_cost_service
from modules.financial_settlement.validators import SETTLEMENT_CUSTOMS_COMPONENTS_INCOMPLETE
from modules.import_companies.model import ImportCompany
from modules.import_files.model import ImportFile
from modules.incoterms.model import Incoterm
from modules.projects.model import Project
from modules.purchase_orders.model import POLineItem, PurchaseOrder
from modules.suppliers.model import Supplier


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


def _seed_settled_file(db, *, code: str = "IMP-TR-001") -> ImportFile:
    if db.query(ImportCompany).filter_by(company_id=1).first() is None:
        db.add(
            ImportCompany(
                company_id=1,
                importer_name="Sorour Trace Co",
                vat_id="100-200-300",
                registration_number="REG-TR",
                address="Cairo",
                country="Egypt",
                importer_id="IMP-CO-TR",
                importer_id_expiry=date(2029, 1, 1),
                vat_id_expiry=date(2029, 1, 1),
                registration_expiry=date(2029, 1, 1),
                is_active=True,
            )
        )
    if db.query(Supplier).filter_by(supplier_id=1).first() is None:
        db.add(
            Supplier(
                supplier_id=1,
                supplier_code="SUP-TR-1",
                company_name="Supplier Trace",
                supplier_type="Manufacturer",
                registration_type="CargoX",
                foreign_exporter_id="IT-TR-1",
                foreign_exporter_country="Italy",
                foreign_exporter_country_code="IT",
                address="Bologna",
                is_active=True,
            )
        )
    if db.query(Incoterm).filter_by(incoterm_id=1).first() is None:
        db.add(Incoterm(incoterm_id=1, incoterm_code="CIF", incoterm_name="Cost Insurance Freight", is_active=True))
    if db.query(Currency).filter_by(currency_id=1).first() is None:
        db.add(Currency(currency_id=1, currency_code="EGP", currency_name="Egyptian Pound", currency_symbol="EGP", is_base_currency=True, is_active=True))
    if db.query(Project).filter_by(project_id=1).first() is None:
        db.add(
            Project(
                project_id=1,
                project_code="PRJ-TR-1",
                project_name="Trace Project",
                project_owner="Ops",
                company_id=1,
                supplier_id=1,
                incoterm_id=1,
                is_active=True,
            )
        )
    db.flush()

    imp = ImportFile(
        import_file_code=code,
        company_id=1,
        company_name="Sorour Trace Co",
        supplier_id=1,
        supplier_name="Supplier Trace",
        status="Under Customs Clearance",
        financial_settlement_status="INVOICES_SETTLED",
        is_active=True,
    )
    db.add(imp)
    db.flush()

    po = PurchaseOrder(
        po_number=f"PO-{code}",
        import_file_id=imp.import_file_id,
        company_id=1,
        supplier_id=1,
        project_id=1,
        incoterm_id=1,
        currency_id=1,
        total_amount_fob=10000.0,
        fulfillment_status="OPEN",
        is_active=True,
    )
    db.add(po)
    db.flush()
    db.add(
        POLineItem(
            po_id=po.po_id,
            item_code="ITEM-TR-1",
            main_description="Trace Item",
            quantity=10.0,
            unit_price=1000.0,
            total_price=10000.0,
        )
    )
    db.commit()
    db.refresh(imp)
    return imp


def _approve(db, imp: ImportFile):
    return approve_actual_landed_cost_service(
        db,
        ApproveActualLandedCostRequest(import_file_id=imp.import_file_id),
        actor="trace_fin",
    )


def _seed_decl46_stub(db, imp: ImportFile, *, dec_no: str = "D46-TR-1") -> CustomsClearanceRecord:
    rec = CustomsClearanceRecord(
        clearance_code=f"CLR-{imp.import_file_code}",
        import_file_id=imp.import_file_id,
        declaration_46_no=dec_no,
        declaration_46_date=datetime(2026, 12, 1, 10, 0, 0, tzinfo=timezone.utc),
        status="Under Customs Clearance",
        is_active=True,
    )
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return rec


def test_trace_1_cl02_with_all_components_no_override_settles_ok(db_session):
    imp = _seed_settled_file(db_session, code="IMP-TR-CL02-OK")
    stub = _seed_decl46_stub(db_session, imp, dec_no="D46-CL02-OK")
    rec = assess_final_customs_duties_service(
        db_session,
        FinalDutyAssessmentSubmit(
            import_file_id=imp.import_file_id,
            nafeza_claim_number="CLM-TR-OK",
            import_duty_amount=500.0,
            vat_amount=400.0,
            customs_service_fees=70.0,
            lab_service_fees=30.0,
            version=stub.version,
        ),
        user="broker",
    )
    assert rec.actual_duty_total == 1000.0
    assert rec.total_duty_payable == 1000.0
    assert rec.actual_duty_source == "NAFEZA_ACTUAL"
    res = _approve(db_session, imp)
    assert res.success is True
    assert res.financial_settlement_status == "COST_ALLOCATED"
    assert res.actual_landed_cost_total_egp == 11000.0


def test_trace_2_cl02_with_override_total_blocks_settlement_409(db_session):
    imp = _seed_settled_file(db_session, code="IMP-TR-CL02-OVR")
    stub = _seed_decl46_stub(db_session, imp, dec_no="D46-CL02-OVR")
    rec = assess_final_customs_duties_service(
        db_session,
        FinalDutyAssessmentSubmit(
            import_file_id=imp.import_file_id,
            nafeza_claim_number="CLM-TR-OVR",
            import_duty_amount=500.0,
            vat_amount=400.0,
            actual_duty_total=1000.0,  # override > sum(7)=900
            version=stub.version,
        ),
        user="broker",
    )
    assert rec.actual_duty_total == 1000.0
    assert rec.actual_duty_source == "NAFEZA_ACTUAL"
    with pytest.raises(HTTPException) as exc:
        _approve(db_session, imp)
    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == SETTLEMENT_CUSTOMS_COMPONENTS_INCOMPLETE
    assert exc.value.detail["difference_egp"] == 100.0


def test_trace_3_decl46_with_matching_import_and_vat_settles_ok(db_session):
    imp = _seed_settled_file(db_session, code="IMP-TR-D46-OK")
    rec = register_customs_declaration_46_service(
        db_session,
        CustomsDeclaration46Submit(
            import_file_id=imp.import_file_id,
            declaration_46_no="D46-TR-MATCH",
            channel_type="Green Channel",
            customs_office_name="Alexandria",
            import_duty_amount=600.0,
            vat_amount=400.0,
            actual_duty_total=1000.0,
        ),
        user="broker",
    )
    assert rec.actual_duty_total == 1000.0
    assert rec.actual_duty_source == "NAFEZA_ACTUAL"
    res = _approve(db_session, imp)
    assert res.success is True
    assert res.financial_settlement_status == "COST_ALLOCATED"
    assert res.actual_landed_cost_total_egp == 11000.0


def test_trace_4_decl46_with_claim_and_total_only_blocks_settlement_409(db_session):
    """FIX-CUSTOMS-SILENT-ZERO: claim number alone is a reference, not a verified actual total,
    so settlement must NOT silently drop total_duty_payable=1000.0 to 0.0."""
    imp = _seed_settled_file(db_session, code="IMP-TR-D46-TOT")
    rec = register_customs_declaration_46_service(
        db_session,
        CustomsDeclaration46Submit(
            import_file_id=imp.import_file_id,
            declaration_46_no="D46-TR-TOTONLY",
            channel_type="Green Channel",
            customs_office_name="Alexandria",
            nafeza_claim_number="CLM-D46-ONLY",
            total_duty_payable=1000.0,
        ),
        user="broker",
    )
    assert rec.total_duty_payable == 1000.0
    assert rec.actual_duty_source != "NAFEZA_ACTUAL"
    with pytest.raises(HTTPException) as exc:
        _approve(db_session, imp)
    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == SETTLEMENT_CUSTOMS_COMPONENTS_INCOMPLETE


def test_trace_4b_decl46_with_actual_duty_total_only_blocks_settlement_409(db_session):
    imp = _seed_settled_file(db_session, code="IMP-TR-D46-ACTONLY")
    rec = register_customs_declaration_46_service(
        db_session,
        CustomsDeclaration46Submit(
            import_file_id=imp.import_file_id,
            declaration_46_no="D46-TR-ACTONLY",
            channel_type="Green Channel",
            customs_office_name="Alexandria",
            actual_duty_total=1000.0,
        ),
        user="broker",
    )
    assert rec.actual_duty_total == 1000.0
    assert rec.actual_duty_source == "NAFEZA_ACTUAL"
    with pytest.raises(HTTPException) as exc:
        _approve(db_session, imp)
    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == SETTLEMENT_CUSTOMS_COMPONENTS_INCOMPLETE
    assert exc.value.detail["components_sum"] == 0.0
    assert len(exc.value.detail["missing_components"]) == 7


def test_trace_5_request_duty_payment_legacy_null_source_settles_ok(db_session):
    imp = _seed_settled_file(db_session, code="IMP-TR-REQ-NULL")
    rec = record_duty_payment_request_service(
        db_session,
        DutyPaymentRequestSubmit(
            import_file_id=imp.import_file_id,
            nafeza_claim_number="CLM-REQ-1",
            total_duty_payable=1000.0,
        ),
        user="broker",
    )
    assert rec.total_duty_payable == 1000.0
    assert rec.actual_duty_source is None
    res = _approve(db_session, imp)
    assert res.success is True
    assert res.financial_settlement_status == "COST_ALLOCATED"
    assert res.actual_landed_cost_total_egp == 11000.0


def test_trace_6_request_duty_payment_after_decl46_claim_keeps_duty_amount(db_session):
    """FIX-CUSTOMS-SILENT-ZERO: Form 46 claim reference alone does not stamp NAFEZA_ACTUAL
    with actual_duty_total=0.0, so request-duty-payment duty of 1000.0 EGP is preserved."""
    imp = _seed_settled_file(db_session, code="IMP-TR-REQ-NAF")
    stub = register_customs_declaration_46_service(
        db_session,
        CustomsDeclaration46Submit(
            import_file_id=imp.import_file_id,
            declaration_46_no="D46-TR-REQ",
            channel_type="Green Channel",
            customs_office_name="Alexandria",
            nafeza_claim_number="CLM-D46-REQ",
        ),
        user="broker",
    )
    rec = record_duty_payment_request_service(
        db_session,
        DutyPaymentRequestSubmit(
            import_file_id=imp.import_file_id,
            total_duty_payable=1000.0,
            version=stub.version,
        ),
        user="broker",
    )
    assert rec.total_duty_payable == 1000.0
    assert rec.actual_duty_source is None
    res = _approve(db_session, imp)
    assert res.success is True
    assert res.actual_landed_cost_total_egp == 11000.0


def test_trace_7_create_clearance_with_components_settles_ok(db_session):
    imp = _seed_settled_file(db_session, code="IMP-TR-CR-OK")
    rec = create_customs_clearance_service(
        db_session,
        CustomsClearanceCreate(
            import_file_id=imp.import_file_id,
            import_duty_amount=700.0,
            vat_amount=300.0,
        ),
        user="broker",
    )
    assert rec.actual_duty_total == 1000.0
    assert rec.total_duty_payable == 1000.0
    assert rec.actual_duty_source is None
    res = _approve(db_session, imp)
    assert res.success is True
    assert res.financial_settlement_status == "COST_ALLOCATED"
    assert res.actual_landed_cost_total_egp == 11000.0


def test_trace_8_put_unassessed_record_with_existing_actual_total_diverges_409(db_session):
    imp = _seed_settled_file(db_session, code="IMP-TR-PUT-DIV")
    rec = create_customs_clearance_service(
        db_session,
        CustomsClearanceCreate(
            import_file_id=imp.import_file_id,
            import_duty_amount=700.0,
            vat_amount=300.0,
        ),
        user="broker",
    )
    # Record is not yet assessed (no nafeza_claim_number), actual_duty_total is already 1000.0.
    # PUT updates import_duty_amount to 800 -> total_duty_payable becomes 1100, actual_duty_total stays 1000.
    updated = update_customs_clearance_service(
        db_session,
        rec.customs_clearance_id,
        CustomsClearanceUpdate(import_duty_amount=800.0, version=rec.version),
        user="broker",
    )
    assert updated.total_duty_payable == 1100.0
    assert updated.actual_duty_total == 1000.0
    with pytest.raises(HTTPException) as exc:
        _approve(db_session, imp)
    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == SETTLEMENT_CUSTOMS_COMPONENTS_INCOMPLETE
    assert exc.value.detail["difference_egp"] == -100.0
