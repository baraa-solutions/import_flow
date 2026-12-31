"""
Unit tests for ACC1-T05: Customs consultation estimated duties are server-owned,
never overwritten by client input on PUT, and populated via central simulation engine
and POST /api/v1/customs-consultations/{consultation_id}/estimate-duties.
"""

from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base, get_db
from main import app
from modules.auth.router import get_current_user
from modules.currencies.model import Currency, ExchangeRate
from modules.customs_consultation.model import CustomsConsultationSession
from modules.customs_consultation.schemas import (
    CustomsConsultationCreate,
    CustomsConsultationUpdate,
)
from modules.customs_consultation.service import CustomsConsultationService
from modules.customs_tariff.model import CustomsTariff
from modules.customs_tariff.schemas import ImportFileCustomsSimulationRequest
from modules.external_service_providers.model import ExternalServiceProvider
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
    try:
        broker = ExternalServiceProvider(
            provider_id=1,
            partner_code="PRV-001",
            partner_name="Al-Ahram Customs Brokerage",
            partner_type="Customs Broker",
            is_active=True,
        )
        session.add(broker)

        curr_usd = Currency(
            currency_id=1,
            currency_code="USD",
            currency_name="US Dollar",
            currency_symbol="$",
            is_active=True,
        )
        session.add(curr_usd)
        session.flush()

        rate_usd = ExchangeRate(
            currency_id=curr_usd.currency_id,
            customs_rate=50.0,
            commercial_rate=50.0,
            effective_date=date.today(),
        )
        session.add(rate_usd)

        tariff = CustomsTariff(
            hs_code="8471.30.00",
            hs_description="Laptops and portable computers",
            customs_category="MACHINERY_EQUIPMENT",
            customs_duty_rate=Decimal("10.00"),
            vat_rate=Decimal("14.00"),
            schedule_tax_rate=Decimal("0.00"),
            development_fee_rate=Decimal("0.00"),
            import_fee_rate=Decimal("0.00"),
            customs_service_fee_rate=Decimal("1.00"),
            effective_from=date(2026, 1, 1),
            is_active=True,
        )
        session.add(tariff)
        session.flush()

        comp = ImportCompany(
            company_id=1,
            importer_name="Delta Tech",
            address="Cairo, Egypt",
            country="Egypt",
            importer_id="IMP-EG-100",
            importer_id_expiry=date.today() + timedelta(days=180),
            vat_id="VAT-EG-200",
            vat_id_expiry=date.today() + timedelta(days=180),
            registration_number="CR-EG-300",
            registration_expiry=date.today() + timedelta(days=180),
            phone="+2010000000",
            email="info@deltatech.com",
            is_active=True,
        )
        sup = Supplier(
            supplier_id=1,
            supplier_code="SUP-001",
            company_name="Global Tech Supplier",
            supplier_type="Manufacturer",
            registration_type="Commercial Registry",
            foreign_exporter_id="EX-DE-881",
            foreign_exporter_country="Germany",
            foreign_exporter_country_code="DE",
            address="Munich, Germany",
            phone="+498912345",
            email="export@supplier.de",
            is_active=True,
        )
        inco = Incoterm(incoterm_id=1, incoterm_code="FOB", incoterm_name="Free On Board", is_active=True)
        session.add_all([comp, sup, inco])
        session.flush()

        proj = Project(
            project_id=1,
            project_code="PRJ-2026-001",
            project_name="Tech Upgrade 2026",
            project_owner="Ahmed Sorour",
            company_id=comp.company_id,
            supplier_id=sup.supplier_id,
            incoterm_id=inco.incoterm_id,
            is_active=True,
        )
        session.add(proj)
        session.flush()

        imp_file = ImportFile(
            import_file_id=1,
            import_file_code="IMP-2026-0001",
            company_id=comp.company_id,
            company_name="Delta Tech",
            supplier_id=sup.supplier_id,
            supplier_name="Global Tech Supplier",
            broker_id=broker.provider_id,
            is_active=True,
        )
        session.add(imp_file)
        session.flush()

        po = PurchaseOrder(
            po_id=1,
            po_number="PO-2026-0001",
            import_file_id=imp_file.import_file_id,
            company_id=comp.company_id,
            supplier_id=sup.supplier_id,
            incoterm_id=inco.incoterm_id,
            project_id=proj.project_id,
            currency_id=curr_usd.currency_id,
            is_active=True,
        )
        session.add(po)
        session.flush()

        po_line = POLineItem(
            item_id=1,
            po_id=po.po_id,
            description_ar="أجهزة كمبيوتر محمولة",
            tariff_id=tariff.tariff_id,
            quantity=10,
            unit_price=2000.0,
            total_price=20000.0,
        )
        session.add(po_line)
        session.commit()

        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    def override_current_user():
        return User(
            user_id=1,
            username="customs_tester",
            full_name="Customs Tester",
            email="tester@sorour.local",
            role="admin",
            is_active=True,
        )

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_current_user
    test_client = TestClient(app)
    yield test_client
    app.dependency_overrides.clear()


def test_put_ignores_client_estimated_duties(db_session):
    create_payload = CustomsConsultationCreate(
        title="دراسة استيرادية للأجهزة",
        broker_id=1,
        broker_name="Al-Ahram Customs Brokerage",
        import_file_id=1,
        estimated_duties_egp=0.0,
    )
    res = CustomsConsultationService.create_consultation(db_session, create_payload)
    consultation_id = res.consultation_id
    assert res.estimated_duties_egp == 0.0

    update_payload = CustomsConsultationUpdate(
        title="تحديث دراسة الاستشارة الجمركية",
        estimated_duties_egp=50000.0,
        version=res.version,
    )
    updated = CustomsConsultationService.update_consultation(
        db_session, consultation_id, update_payload, modified_by="TestUser"
    )
    assert updated.estimated_duties_egp == 0.0


def test_central_estimate_duties_populates_consultation(db_session):
    create_payload = CustomsConsultationCreate(
        title="دراسة رسمية للأجهزة المحمولة",
        broker_id=1,
        broker_name="Al-Ahram Customs Brokerage",
        import_file_id=1,
        estimated_duties_egp=0.0,
    )
    consultation = CustomsConsultationService.create_consultation(db_session, create_payload)
    consultation_id = consultation.consultation_id

    req = ImportFileCustomsSimulationRequest(
        freight_egp=Decimal("50000.00"),
        insurance_egp=Decimal("25000.00"),
        has_freight_document=True,
        has_insurance_document=True,
    )
    sim_res = CustomsConsultationService.estimate_duties_service(
        db_session, consultation_id, req, modified_by="Customs Specialist"
    )

    assert sim_res.breakdown is not None
    assert float(sim_res.breakdown.grand_total_payable_egp) == 283800.0

    rec = db_session.query(CustomsConsultationSession).filter_by(consultation_id=consultation_id).first()
    assert rec.estimated_duties_egp == 283800.0

    update_payload = CustomsConsultationUpdate(estimated_duties_egp=50000.0, version=rec.version)
    updated = CustomsConsultationService.update_consultation(
        db_session, consultation_id, update_payload, modified_by="Hacker"
    )
    assert updated.estimated_duties_egp == 283800.0


def test_estimate_duties_endpoint_and_missing_import_file(db_session, client):
    # 1. Consultation linked to import_file_id=1 -> POST estimate-duties succeeds
    linked = CustomsConsultationService.create_consultation(
        db_session,
        CustomsConsultationCreate(
            title="دراسة اختبار Endpoint تقدير الجمارك",
            broker_id=1,
            broker_name="Al-Ahram Customs Brokerage",
            import_file_id=1,
            estimated_duties_egp=0.0,
        ),
    )

    resp = client.post(
        f"/api/v1/customs-consultations/{linked.consultation_id}/estimate-duties",
        json={
            "freight_egp": "50000.00",
            "insurance_egp": "25000.00",
            "has_freight_document": True,
            "has_insurance_document": True,
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert float(body["breakdown"]["grand_total_payable_egp"]) == 283800.0

    rec = db_session.query(CustomsConsultationSession).filter_by(consultation_id=linked.consultation_id).first()
    assert rec.estimated_duties_egp == 283800.0

    # 2. Consultation without import_file_id -> 400 Bad Request
    unlinked = CustomsConsultationService.create_consultation(
        db_session,
        CustomsConsultationCreate(
            title="دراسة بدون ملف استيراد",
            broker_id=1,
            broker_name="Al-Ahram Customs Brokerage",
            import_file_id=None,
            estimated_duties_egp=0.0,
        ),
    )
    with pytest.raises(HTTPException) as exc_info:
        CustomsConsultationService.estimate_duties_service(
            db_session, unlinked.consultation_id, ImportFileCustomsSimulationRequest()
        )
    assert exc_info.value.status_code == 400
