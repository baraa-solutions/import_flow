"""
tests/unit/test_be01_po_exchange_rate.py
Tests for BE01-T07 (BE01-F08): PO exchange rate is required, never 1.0 by default.
"""
from datetime import date, timedelta
from decimal import Decimal
import pytest
from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from database.database import Base
from modules.currencies.model import Currency
from modules.customs_tariff.model import CustomsTariff
from modules.customs_tariff.schemas import CustomsTariffCreate
from modules.customs_tariff.service import create_tariff_service
from modules.import_companies.model import ImportCompany
from modules.import_companies.schemas import ImportCompanyCreate
from modules.import_companies.service import create_import_company
from modules.incoterms.model import Incoterm
from modules.projects.model import Project
from modules.purchase_orders.model import PurchaseOrder
from modules.purchase_orders.schemas import (
    ClonePurchaseOrderRequest,
    POLineItemCreate,
    PurchaseOrderCreate,
    PurchaseOrderResponse,
)
from modules.purchase_orders.service import PurchaseOrderService
from modules.suppliers.model import Supplier


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSessionLocal()

    # Seed master data
    company = create_import_company(
        session,
        ImportCompanyCreate(
            importer_name="Test Importer",
            address="Cairo",
            country="Egypt",
            importer_id="IMP-100200",
            importer_id_expiry=date.today() + timedelta(days=120),
            vat_id="VAT-998877",
            vat_id_expiry=date.today() + timedelta(days=90),
            registration_number="REG-554433",
            registration_expiry=date.today() + timedelta(days=60),
        ),
    )
    supplier = Supplier(
        supplier_code="SUP-001",
        company_name="Test Supplier",
        supplier_type="Manufacturer",
        registration_type="CargoX",
        foreign_exporter_id="EXP-123",
        foreign_exporter_country="Germany",
        foreign_exporter_country_code="DE",
        address="Berlin",
        is_active=True,
    )
    incoterm = Incoterm(incoterm_code="FOB", incoterm_name="Free On Board", is_active=True)
    usd = Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True)
    egp = Currency(currency_code="EGP", currency_name="Egyptian Pound", currency_symbol="E£", is_active=True, is_base_currency=True)

    session.add_all([company, supplier, incoterm, usd, egp])
    session.commit()

    project = Project(
        project_code="PRJ-2026-001",
        project_name="Test Project",
        project_owner="Eng. Test",
        company_id=company.company_id,
        supplier_id=supplier.supplier_id,
        incoterm_id=incoterm.incoterm_id,
        is_active=True,
    )
    session.add(project)
    session.commit()

    tariff = create_tariff_service(
        session,
        CustomsTariffCreate(
            hs_code="85414000",
            hs_description="Solar Panels",
            customs_duty_rate=Decimal("5.00"),
            vat_rate=Decimal("14.00"),
        ),
    )

    yield session
    session.close()


def test_purchase_order_create_schema_requires_exchange_rate():
    """PurchaseOrderCreate must require exchange_rate, raising ValidationError if omitted."""
    # Omitted exchange_rate
    with pytest.raises(ValidationError) as exc_info:
        PurchaseOrderCreate(
            project_id=1,
            company_id=1,
            supplier_id=1,
            incoterm_id=1,
            currency_id=1,
        )
    errors = exc_info.value.errors()
    missing_fields = [e["loc"][0] for e in errors if e["type"] == "missing"]
    assert "exchange_rate" in missing_fields

    # Non-positive exchange_rate
    with pytest.raises(ValidationError) as exc_info:
        PurchaseOrderCreate(
            project_id=1,
            company_id=1,
            supplier_id=1,
            incoterm_id=1,
            currency_id=1,
            exchange_rate=0.0,
        )
    assert any("exchange_rate" in str(e["loc"]) for e in exc_info.value.errors())

    # Valid positive exchange_rate
    po_create = PurchaseOrderCreate(
        project_id=1,
        company_id=1,
        supplier_id=1,
        incoterm_id=1,
        currency_id=1,
        exchange_rate=48.5,
    )
    assert po_create.exchange_rate == 48.5


def test_create_po_with_usd_stores_exact_exchange_rate(db_session):
    """Creating a USD PO with explicit exchange_rate stores the exact rate."""
    usd = db_session.query(Currency).filter_by(currency_code="USD").first()
    service = PurchaseOrderService(db_session)

    payload = PurchaseOrderCreate(
        project_id=1,
        company_id=1,
        supplier_id=1,
        incoterm_id=1,
        currency_id=usd.currency_id,
        exchange_rate=48.75,
        items=[
            POLineItemCreate(
                item_code="SOLAR-01",
                description_ar="خلايا شمسية",
                quantity=100,
                unit_price=50.0,
            )
        ],
    )
    po = service.create(payload, current_user_name="admin")
    assert po.exchange_rate == 48.75

    fetched = service.get_by_id(po.po_id)
    assert fetched.exchange_rate == 48.75


def test_clone_usd_po_with_rate_1_0_raises_400(db_session):
    """Cloning a foreign-currency (USD) PO that has exchange_rate=1.0 raises HTTP 400."""
    usd = db_session.query(Currency).filter_by(currency_code="USD").first()
    service = PurchaseOrderService(db_session)

    # Suppose a legacy PO exists in DB with exchange_rate=1.0
    legacy_po = PurchaseOrder(
        po_number="PO-LEGACY-USD",
        project_id=1,
        company_id=1,
        supplier_id=1,
        incoterm_id=1,
        currency_id=usd.currency_id,
        exchange_rate=1.0,
        status="DRAFT",
        is_active=True,
    )
    db_session.add(legacy_po)
    db_session.commit()

    with pytest.raises(HTTPException) as exc_info:
        service.clone_purchase_order(
            legacy_po.po_id,
            ClonePurchaseOrderRequest(new_po_number="PO-CLONED-USD"),
            current_user_name="admin",
        )
    assert exc_info.value.status_code == 400
    assert "سعر الصرف لأمر الشراء الأصلي غير مسجل. أدخل سعر الصرف قبل النسخ." in str(exc_info.value.detail)


def test_clone_egp_po_with_rate_1_0_succeeds(db_session):
    """Cloning an EGP PO that has exchange_rate=1.0 succeeds without error."""
    egp = db_session.query(Currency).filter_by(currency_code="EGP").first()
    service = PurchaseOrderService(db_session)

    egp_po = PurchaseOrder(
        po_number="PO-EGP-001",
        project_id=1,
        company_id=1,
        supplier_id=1,
        incoterm_id=1,
        currency_id=egp.currency_id,
        exchange_rate=1.0,
        status="DRAFT",
        is_active=True,
    )
    db_session.add(egp_po)
    db_session.commit()

    cloned = service.clone_purchase_order(
        egp_po.po_id,
        ClonePurchaseOrderRequest(new_po_number="PO-EGP-CLONED"),
        current_user_name="admin",
    )
    assert cloned.po_number == "PO-EGP-CLONED"
    assert cloned.exchange_rate == 1.0


def test_clone_usd_po_with_valid_exchange_rate_succeeds(db_session):
    """Cloning a USD PO that has a real exchange rate (e.g. 48.5) succeeds and copies the rate."""
    usd = db_session.query(Currency).filter_by(currency_code="USD").first()
    service = PurchaseOrderService(db_session)

    usd_po = PurchaseOrder(
        po_number="PO-USD-REAL",
        project_id=1,
        company_id=1,
        supplier_id=1,
        incoterm_id=1,
        currency_id=usd.currency_id,
        exchange_rate=48.5,
        status="DRAFT",
        is_active=True,
    )
    db_session.add(usd_po)
    db_session.commit()

    cloned = service.clone_purchase_order(
        usd_po.po_id,
        ClonePurchaseOrderRequest(new_po_number="PO-USD-CLONED"),
        current_user_name="admin",
    )
    assert cloned.po_number == "PO-USD-CLONED"
    assert cloned.exchange_rate == 48.5
