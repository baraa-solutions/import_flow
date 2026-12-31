"""Phase 2 tests: unloading_egp once in CIF, declared CIF no double count, Form 46 accepted fields + legacy preservation, nafeza-declaration validator."""

from datetime import date, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base, get_db
from main import app
from modules.auth.router import get_current_user
from modules.customs_clearance.model import CustomsClearanceRecord
from modules.customs_tariff.model import CustomsTariff, FeeCode
from modules.customs_tariff.schemas import MultiItemCustomsEstimateLine, MultiItemCustomsEstimateRequest
from modules.customs_tariff.tariff_calculation_service import estimate_multi_item_customs_duty_service
from modules.import_companies.model import ImportCompany
from modules.import_files.model import ImportFile
from modules.smart_document_upload.validators import validate_module_name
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
        session.add(
            CustomsTariff(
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
        )
        session.add_all([
            FeeCode(code="77", name_ar="ضريبة مهن حرة", collection_group="رسم مستخلص", calculation_type="flat", flat_amount=Decimal("50.00"), effective_from=date(2026, 1, 1), is_active=True),
            FeeCode(code="250", name_ar="رسم طباعة بيان جمركي موحد", collection_group="ضريبة جمارك", calculation_type="flat", flat_amount=Decimal("55.00"), effective_from=date(2026, 1, 1), is_active=True),
            FeeCode(code="798", name_ar="رسم نموذج 19 ك م", collection_group="ضريبة جمارك", calculation_type="flat", flat_amount=Decimal("35.00"), effective_from=date(2026, 1, 1), is_active=True),
            FeeCode(code="60", name_ar="دمغة إقرار مميكن", collection_group="ضريبة جمارك", calculation_type="flat", flat_amount=Decimal("4.50"), effective_from=date(2026, 1, 1), is_active=True),
            FeeCode(code="74", name_ar="رسم خدمات مميكنة", collection_group="ضريبة جمارك", calculation_type="flat", flat_amount=Decimal("20.00"), effective_from=date(2026, 1, 1), is_active=True),
            FeeCode(code="107", name_ar="رسم تنمية محررات", collection_group="ضريبة جمارك", calculation_type="flat", flat_amount=Decimal("2.00"), effective_from=date(2026, 1, 1), is_active=True),
            FeeCode(code="1", name_ar="ضريبة الوارد", collection_group="ضريبة جمارك", calculation_type="reference", reference_source="duty_amount", effective_from=date(2026, 1, 1), is_active=True),
            FeeCode(code="3", name_ar="رسم مصاريف إدارية", collection_group="ضريبة جمارك", calculation_type="flat", flat_amount=Decimal("4500.00"), effective_from=date(2026, 1, 1), is_active=True),
            FeeCode(code="37", name_ar="ضريبة أ.ت.ص", collection_group="أ.ت.ص", calculation_type="reference", reference_source="service_fee_amount", effective_from=date(2026, 1, 1), is_active=True),
            FeeCode(code="232", name_ar="تحت حساب قيمة مضافة", collection_group="ض.مبيعات", calculation_type="flat", flat_amount=Decimal("100.00"), effective_from=date(2026, 1, 1), is_active=True),
            FeeCode(code="32", name_ar="ضريبة قيمة مضافة", collection_group="ض.مبيعات", calculation_type="reference", reference_source="vat_amount", effective_from=date(2026, 1, 1), is_active=True),
            FeeCode(code="397", name_ar="صندوق تكريم الشهداء", collection_group="رسوم النافذة الموحدة", calculation_type="flat", flat_amount=Decimal("5.00"), effective_from=date(2026, 1, 1), is_active=True),
            FeeCode(code="390", name_ar="خدمات جمركية", collection_group="رسوم النافذة الموحدة", calculation_type="flat", flat_amount=Decimal("1081.00"), effective_from=date(2026, 1, 1), is_active=True),
            FeeCode(code="392", name_ar="خدمات معلوماتية", collection_group="رسوم النافذة الموحدة", calculation_type="flat", flat_amount=Decimal("3457.00"), effective_from=date(2026, 1, 1), is_active=True),
            FeeCode(code="394", name_ar="ضريبة قيمة مضافة على خدمات نافذة", collection_group="رسوم النافذة الموحدة", calculation_type="derived", derived_formula_base_codes="390,392", derived_formula_rate=Decimal("14.00"), effective_from=date(2026, 1, 1), is_active=True),
            FeeCode(code="XRAY", name_ar="فحص أشعة", collection_group="فحص أشعة", calculation_type="flat", flat_amount=Decimal("880.00"), effective_from=date(2026, 1, 1), is_active=True),
        ])

        comp = ImportCompany(
            company_id=1,
            importer_name="Delta Tech",
            address="Cairo",
            country="Egypt",
            importer_id="IMP-1",
            vat_id="VAT-1",
            registration_number="CR-1",
            phone="+2010",
            email="a@b.c",
            is_active=True,
        )
        sup = Supplier(
            supplier_id=1,
            supplier_code="SUP-1",
            company_name="China Co",
            supplier_type="Manufacturer",
            registration_type="CR",
            foreign_exporter_id="EX-1",
            foreign_exporter_country="China",
            foreign_exporter_country_code="CN",
            address="Ningbo",
            phone="+86",
            email="c@d.e",
            is_active=True,
        )
        session.add_all([comp, sup])
        session.flush()

        session.add(
            ImportFile(
                import_file_id=1,
                import_file_code="IMP-2026-0461",
                company_id=1,
                company_name="Delta Tech",
                supplier_id=1,
                supplier_name="China Co",
                incoterm_code="EXW",
                is_active=True,
            )
        )
        session.commit()
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client(db_session):
    def override_get_db():
        yield db_session

    def override_user():
        return User(
            user_id=1,
            username="tester",
            full_name="Tester",
            email="t@s.local",
            role="admin",
            is_active=True,
        )

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_user
    yield TestClient(app)
    app.dependency_overrides.clear()


def _ref_request(**overrides) -> MultiItemCustomsEstimateRequest:
    base = dict(
        currency="USD",
        exchange_rate=Decimal("56.198624"),
        insurance_egp=Decimal("1591.00"),
        freight_currency="USD",
        freight_foreign_amount=Decimal("7750.00"),
        freight_exchange_rate=Decimal("56.198624"),
        has_insurance_document=True,
        has_freight_document=True,
        estimate_date=date(2026, 12, 18),
        incoterm="EXFACTORY",
        lines=[
            MultiItemCustomsEstimateLine(
                line_no=1,
                hs_code="5602290000",
                value_fc=Decimal("43704.00"),
                qty=Decimal("720"),
                weight_kg=Decimal("10510"),
                origin_country="CN",
            )
        ],
    )
    base.update(overrides)
    return MultiItemCustomsEstimateRequest(**base)


def test_unloading_egp_reference_exact_and_no_double_count(db_session):
    # 1. With unloading_egp=8800.00 -> exact 611,546.07; gap -1,821.60 disappears
    with_unloading = estimate_multi_item_customs_duty_service(
        db_session, _ref_request(unloading_egp=Decimal("8800.00"))
    )
    assert with_unloading.fob_value_egp == Decimal("2456104.66")
    assert with_unloading.unloading_egp == Decimal("8800.00")
    assert with_unloading.cif_total_egp == Decimal("2902035.00")
    assert with_unloading.total_duty_egp == Decimal("145101.75")
    assert with_unloading.total_vat_egp == Decimal("426599.15")
    assert with_unloading.total_customs_service_fee_egp == Decimal("29020.35")
    assert with_unloading.items_taxes_total_egp == Decimal("600721.25")
    assert with_unloading.additional_fees_egp == Decimal("10824.82")
    assert with_unloading.grand_total_payable_egp == Decimal("611546.07")

    # 2. With cif_declared_total_egp=2902035.00 AND unloading_egp=8800.00 -> NOT double-counted
    declared_with_unloading = estimate_multi_item_customs_duty_service(
        db_session,
        _ref_request(
            unloading_egp=Decimal("8800.00"),
            cif_declared_total_egp=Decimal("2902035.00"),
        ),
    )
    assert declared_with_unloading.cif_total_egp == Decimal("2902035.00")
    assert declared_with_unloading.grand_total_payable_egp == Decimal("611546.07")

    # 3. Without unloading_egp -> legacy result unchanged (2,893,235.00 / 609,724.47, difference 1,821.60)
    without_unloading = estimate_multi_item_customs_duty_service(db_session, _ref_request())
    assert without_unloading.unloading_egp == Decimal("0.00")
    assert without_unloading.cif_total_egp == Decimal("2893235.00")
    assert without_unloading.grand_total_payable_egp == Decimal("609724.47")
    assert with_unloading.grand_total_payable_egp - without_unloading.grand_total_payable_egp == Decimal("1821.60")


def test_form46_accepts_ui_fields_and_preserves_legacy_records(db_session, client):
    # Pre-existing record with stored values
    legacy_rec = CustomsClearanceRecord(
        clearance_code="CLR-LEGACY-46",
        import_file_id=1,
        declaration_46_no="46-OLD-001",
        customs_office_name="Alexandria Port Customs",
        channel_type="Green Channel",
        import_duty_amount=120000.0,
        vat_amount=350000.0,
        total_duty_payable=495000.0,
        estimated_duty_total=480000.0,
        actual_duty_total=495000.0,
        nafeza_claim_number="OLD-CLAIM-1",
        is_active=True,
    )
    db_session.add(legacy_rec)
    db_session.commit()
    db_session.refresh(legacy_rec)

    # Re-submitting Form 46 WITHOUT the 10 optional fields must NOT overwrite existing stored fields
    resp_omit = client.post(
        "/api/v1/customs-clearance/register-declaration-46",
        json={
            "import_file_id": 1,
            "declaration_46_no": "46-OLD-001",
            "customs_office_name": "Alexandria Port Customs",
            "channel_type": "Green Channel",
            "version": legacy_rec.version,
        },
    )
    assert resp_omit.status_code == 200
    db_session.refresh(legacy_rec)
    assert legacy_rec.import_duty_amount == 120000.0
    assert legacy_rec.vat_amount == 350000.0
    assert legacy_rec.actual_duty_total == 495000.0
    assert legacy_rec.nafeza_claim_number == "OLD-CLAIM-1"

    # Submitting WITH the 10 fields persists them cleanly instead of silently dropping
    resp_full = client.post(
        "/api/v1/customs-clearance/register-declaration-46",
        json={
            "import_file_id": 1,
            "declaration_46_no": "46-NEW-2026",
            "customs_office_name": "El Dekheila Port Customs",
            "channel_type": "Yellow Channel",
            "customs_exchange_rate": 56.1986,
            "import_duty_amount": 145101.75,
            "vat_amount": 426599.15,
            "total_duty_payable": 611546.07,
            "estimated_duty_total": 609724.47,
            "actual_duty_total": 611546.07,
            "duty_variance_amount": 1821.60,
            "duty_variance_percentage": 0.30,
            "nafeza_claim_number": "NAF-2026-100",
            "nafeza_claim_date": "2026-12-18T10:00:00",
            "version": legacy_rec.version,
        },
    )
    assert resp_full.status_code == 200
    body = resp_full.json()
    assert body["import_duty_amount"] == 145101.75
    assert body["vat_amount"] == 426599.15
    assert body["total_duty_payable"] == 611546.07
    assert body["actual_duty_total"] == 611546.07
    assert body["estimated_duty_total"] == 609724.47
    assert body["nafeza_claim_number"] == "NAF-2026-100"


def test_nafeza_declaration_module_is_supported():
    validate_module_name("nafeza-declaration")
