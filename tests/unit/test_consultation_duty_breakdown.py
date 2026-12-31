"""Phase 1 tests: duty_breakdown_json persistence, legacy NULL safety, and Alembic upgrade/downgrade."""

from datetime import date
from decimal import Decimal

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base
from modules.currencies.model import Currency, ExchangeRate
from modules.customs_consultation.model import CustomsConsultationSession
from modules.customs_consultation.schemas import (
    CloneConsultationRequest,
    CustomsConsultationCreate,
    CustomsConsultationUpdate,
)
from modules.customs_consultation.service import CustomsConsultationService
from modules.customs_tariff.model import CustomsTariff, FeeCode
from modules.customs_tariff.schemas import ImportFileCustomsSimulationRequest
from modules.customs_tariff.tariff_calculation_service import simulate_import_file_customs_duty_service
from modules.external_service_providers.model import ExternalServiceProvider
from modules.import_companies.model import ImportCompany
from modules.import_files.model import ImportFile
from modules.incoterms.model import Incoterm
from modules.projects.model import Project
from modules.purchase_orders.model import POLineItem, PurchaseOrder
from modules.suppliers.model import Supplier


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
        curr_usd = Currency(
            currency_id=1,
            currency_code="USD",
            currency_name="US Dollar",
            currency_symbol="$",
            is_active=True,
        )
        session.add_all([broker, curr_usd])
        session.flush()

        session.add(
            ExchangeRate(
                currency_id=curr_usd.currency_id,
                customs_rate=56.198624,
                commercial_rate=56.25,
                effective_date=date(2026, 12, 18),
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
        session.add(tariff)
        session.flush()

        session.add_all([
            FeeCode(code="77", name_ar="ضريبة مهن حرة", collection_group="رسم مستخلص", calculation_type="flat", flat_amount=Decimal("50.00"), effective_from=date(2026, 1, 1), is_active=True),
            FeeCode(code="1", name_ar="ضريبة الوارد", collection_group="ضريبة جمارك", calculation_type="reference", reference_source="duty_amount", effective_from=date(2026, 1, 1), is_active=True),
            FeeCode(code="37", name_ar="ضريبة أ.ت.ص", collection_group="أ.ت.ص", calculation_type="reference", reference_source="service_fee_amount", effective_from=date(2026, 1, 1), is_active=True),
            FeeCode(code="32", name_ar="ضريبة قيمة مضافة", collection_group="ض.مبيعات", calculation_type="reference", reference_source="vat_amount", effective_from=date(2026, 1, 1), is_active=True),
            FeeCode(code="390", name_ar="خدمات جمركية", collection_group="رسوم النافذة الموحدة", calculation_type="flat", flat_amount=Decimal("1081.00"), effective_from=date(2026, 1, 1), is_active=True),
            FeeCode(code="392", name_ar="خدمات معلوماتية", collection_group="رسوم النافذة الموحدة", calculation_type="flat", flat_amount=Decimal("3457.00"), effective_from=date(2026, 1, 1), is_active=True),
            FeeCode(code="394", name_ar="ضريبة قيمة مضافة على خدمات نافذة", collection_group="رسوم النافذة الموحدة", calculation_type="derived", derived_formula_base_codes="390,392", derived_formula_rate=Decimal("14.00"), effective_from=date(2026, 1, 1), is_active=True),
        ])

        comp = ImportCompany(
            company_id=1,
            importer_name="Delta Tech",
            address="Cairo, Egypt",
            country="Egypt",
            importer_id="IMP-EG-100",
            vat_id="VAT-EG-200",
            registration_number="CR-EG-300",
            phone="+2010000000",
            email="info@deltatech.com",
            is_active=True,
        )
        sup = Supplier(
            supplier_id=1,
            supplier_code="SUP-001",
            company_name="China Textile Co",
            supplier_type="Manufacturer",
            registration_type="Commercial Registry",
            foreign_exporter_id="EX-CN-100",
            foreign_exporter_country="China",
            foreign_exporter_country_code="CN",
            address="Ningbo, China",
            phone="+860000",
            email="export@china.cn",
            is_active=True,
        )
        inco = Incoterm(incoterm_id=1, incoterm_code="EXW", incoterm_name="Ex Works", is_active=True)
        session.add_all([comp, sup, inco])
        session.flush()

        proj = Project(
            project_id=1,
            project_code="PRJ-2026-001",
            project_name="Textile Project",
            project_owner="Owner",
            company_id=comp.company_id,
            supplier_id=sup.supplier_id,
            incoterm_id=inco.incoterm_id,
            is_active=True,
        )
        session.add(proj)
        session.flush()

        imp_file = ImportFile(
            import_file_id=1,
            import_file_code="IMP-2026-0099",
            company_id=comp.company_id,
            company_name="Delta Tech",
            supplier_id=sup.supplier_id,
            supplier_name="China Textile Co",
            broker_id=broker.provider_id,
            incoterm_code="EXW",
            is_active=True,
        )
        session.add(imp_file)
        session.flush()

        po = PurchaseOrder(
            po_id=1,
            po_number="PO-2026-0099",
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

        session.add(
            POLineItem(
                item_id=1,
                po_id=po.po_id,
                description_ar="لباد صناعي",
                tariff_id=tariff.tariff_id,
                quantity=720,
                unit_price=Decimal("43704.00") / Decimal("720"),
                total_price=43704.00,
            )
        )
        session.commit()
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


def test_estimate_duties_persists_duty_breakdown_json_and_preserves_legacy_null(db_session):
    legacy = CustomsConsultationService.create_consultation(
        db_session,
        CustomsConsultationCreate(
            title="Legacy Consultation Without Breakdown",
            broker_id=1,
            broker_name="Al-Ahram Customs Brokerage",
            import_file_id=None,
            estimated_duties_egp=611546.07,
        ),
    )
    assert legacy.duty_breakdown_json is None

    cloned_legacy = CustomsConsultationService.clone_consultation(
        db_session,
        legacy.consultation_id,
        CloneConsultationRequest(new_title="Legacy Clone"),
    )
    assert cloned_legacy.duty_breakdown_json is None

    linked = CustomsConsultationService.create_consultation(
        db_session,
        CustomsConsultationCreate(
            title="New Consultation With Engine Breakdown",
            broker_id=1,
            broker_name="Al-Ahram Customs Brokerage",
            import_file_id=1,
            estimated_duties_egp=0.0,
        ),
    )
    req = ImportFileCustomsSimulationRequest(
        exchange_rate=Decimal("56.198624"),
        freight_egp=Decimal("445939.34"),  # 7750 * 56.198624 = 435539.34 + 8800 + 1600? Wait: use packaging for exact CIF test via engine
        insurance_egp=Decimal("1591.00"),
        has_freight_document=True,
        has_insurance_document=True,
        estimate_date=date(2026, 12, 18),
    )
    sim_res = CustomsConsultationService.estimate_duties_service(
        db_session, linked.consultation_id, req, modified_by="Tester"
    )
    assert sim_res.breakdown is not None

    refetched = CustomsConsultationService.get_consultation(db_session, linked.consultation_id)
    assert refetched.duty_breakdown_json is not None
    assert refetched.duty_breakdown_json["fee_codes_breakdown"]["by_code"]["1"] == float(sim_res.breakdown.total_duty_egp)
    assert refetched.duty_breakdown_json["fee_codes_breakdown"]["by_code"]["32"] == float(sim_res.breakdown.total_vat_egp)
    assert refetched.duty_breakdown_json["fee_codes_breakdown"]["by_code"]["37"] == float(sim_res.breakdown.total_customs_service_fee_egp)

    # Partial update omitting duty_breakdown_json or passing None must NOT erase stored breakdown
    CustomsConsultationService.update_consultation(
        db_session,
        linked.consultation_id,
        CustomsConsultationUpdate(title="Updated Title", duty_breakdown_json=None, version=refetched.version),
    )
    after_update = CustomsConsultationService.get_consultation(db_session, linked.consultation_id)
    assert after_update.duty_breakdown_json is not None
    assert after_update.title == "Updated Title"

    # Simulate with save_to_consultation=True also writes duty_breakdown_json
    simulate_import_file_customs_duty_service(
        db_session,
        1,
        ImportFileCustomsSimulationRequest(
            exchange_rate=Decimal("56.198624"),
            freight_egp=Decimal("435539.34"),
            insurance_egp=Decimal("1591.00"),
            has_freight_document=True,
            has_insurance_document=True,
            estimate_date=date(2026, 12, 18),
            save_to_consultation=True,
        ),
    )
    after_sim = CustomsConsultationService.get_consultation(db_session, linked.consultation_id)
    assert after_sim.duty_breakdown_json is not None


def test_alembic_upgrade_and_downgrade_duty_breakdown_json(tmp_path):
    db_file = tmp_path / "migration_test.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    # Create pre-migration schema at e9b4c2d1f0a3 with a legacy consultation row
    engine = create_engine(db_url)
    Base.metadata.create_all(bind=engine)
    with engine.begin() as conn:
        cols_before = {c["name"] for c in inspect(conn).get_columns("customs_consultation_sessions")}
        if "duty_breakdown_json" in cols_before:
            conn.execute(text("ALTER TABLE customs_consultation_sessions DROP COLUMN duty_breakdown_json"))
        conn.execute(
            text(
                "INSERT INTO customs_consultation_sessions "
                "(consultation_code, title, overall_status, has_blocking_issues, readiness_percentage, "
                "estimated_duties_egp, total_broker_fees_egp, is_active, created_at, updated_at) "
                "VALUES ('CUS-LEGACY-1', 'Legacy Row', 'Pending Review', 0, 0.0, 611546.07, 0.0, 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
            )
        )
    engine.dispose()

    cfg = Config("alembic.ini")
    cfg.attributes["url"] = db_url
    cfg.attributes["configure_logger"] = False
    command.stamp(cfg, "e9b4c2d1f0a3")
    command.upgrade(cfg, "9f4c2a1b8e7d")

    eng_after_up = create_engine(db_url)
    with eng_after_up.connect() as conn:
        cols = {c["name"] for c in inspect(conn).get_columns("customs_consultation_sessions")}
        assert "duty_breakdown_json" in cols
        row = conn.execute(
            text("SELECT estimated_duties_egp, duty_breakdown_json FROM customs_consultation_sessions WHERE consultation_code='CUS-LEGACY-1'")
        ).fetchone()
        assert row is not None
        assert float(row[0]) == 611546.07
        assert row[1] is None
    eng_after_up.dispose()

    command.downgrade(cfg, "e9b4c2d1f0a3")
    eng_after_down = create_engine(db_url)
    with eng_after_down.connect() as conn:
        cols_down = {c["name"] for c in inspect(conn).get_columns("customs_consultation_sessions")}
        assert "duty_breakdown_json" not in cols_down
        row = conn.execute(
            text("SELECT estimated_duties_egp FROM customs_consultation_sessions WHERE consultation_code='CUS-LEGACY-1'")
        ).fetchone()
        assert row is not None and float(row[0]) == 611546.07
    eng_after_down.dispose()
