"""Phase 3 & E2E Acceptance tests:
- Settlement incomplete customs components:
  * Preview (calculate_actual_landed_cost_service & aggregate_shipment_invoices_service) NEVER drops diff
  * Preview emits SETTLEMENT_CUSTOMS_COMPONENTS_INCOMPLETE warning with missing fields & diff
  * Approve (approve_actual_landed_cost_service + HTTP endpoint) rejects with 409 Conflict
    listing missing component names AND numeric difference
  * Approval succeeds cleanly when components sum to c_duty (611,546.07)
- Closed audit paths verified on reference case (611,546.07):
  * Engine direct: 611,546.07 (Box 34=600,721.25, Box 36=10,824.82, Box 38=611,546.07)
  * Saved consultation (estimate_duties_service): 611,546.07
  * Form 46 registration (POST /api/v1/customs-clearance/register-declaration-46): 611,546.07
- Clean DB Alembic downgrade then upgrade for 9f4c2a1b8e7d
"""

from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base, get_db
from main import app
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.router import get_current_user
from modules.auth.seed_rbac import seed_rbac
from modules.cargo_insurance.model import CargoInsuranceCertificate
from modules.currencies.model import Currency, ExchangeRate
from modules.customs_clearance.model import CustomsClearanceRecord
from modules.customs_consultation.schemas import CustomsConsultationCreate
from modules.customs_consultation.service import CustomsConsultationService
from modules.customs_tariff.model import CustomsTariff, FeeCode, PreferentialAgreement, TradeRemedyMeasure
from modules.customs_tariff.schemas import (
    ImportFileCustomsSimulationRequest,
    MultiItemCustomsEstimateLine,
    MultiItemCustomsEstimateRequest,
)
from modules.customs_tariff.tariff_calculation_service import estimate_multi_item_customs_duty_service
from modules.financial_settlement.model import LandedCostSettlementRecord
from modules.financial_settlement.schemas import (
    ActualLandedCostCalculationRequest,
    ApproveActualLandedCostRequest,
)
from modules.financial_settlement.service import (
    aggregate_shipment_invoices_service,
    approve_actual_landed_cost_service,
    calculate_actual_landed_cost_service,
    get_settlement_by_import_file_id,
)
from modules.financial_settlement.validators import SETTLEMENT_CUSTOMS_COMPONENTS_INCOMPLETE
from modules.freight_booking.model import ShipmentBooking
from modules.import_companies.model import ImportCompany
from modules.import_files.model import ImportFile
from modules.incoterms.model import Incoterm
from modules.projects.model import Project
from modules.purchase_orders.model import POLineItem, PurchaseOrder
from modules.suppliers.model import Supplier
from modules.users.model import User


REF_FX = Decimal("56.198624")
REF_FOB_USD = Decimal("43704.00")
REF_FREIGHT_USD = Decimal("7750.00")
REF_INSURANCE_EGP = Decimal("1591.00")
REF_UNLOADING_EGP = Decimal("8800.00")
REF_FREIGHT_EGP = (REF_FREIGHT_USD * REF_FX).quantize(Decimal("0.01"))  # 435,539.34
REF_EXPECTED_TOTAL = 611546.07
REF_PARTIAL_SUM = 600721.25  # 145101.75 + 426599.15 + 29020.35
REF_GAP = 10824.82


def _seed_nafeza_fee_codes(session):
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
        session.add(usd)
        session.flush()
        session.add(
            ExchangeRate(
                currency_id=usd.currency_id,
                customs_rate=REF_FX,
                commercial_rate=REF_FX,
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
        session.add(tariff)
        _seed_nafeza_fee_codes(session)

        comp = ImportCompany(
            company_id=1,
            importer_name="Delta Industrial Co",
            address="Cairo",
            country="Egypt",
            importer_id="IMP-REF-01",
            vat_id="VAT-REF-01",
            registration_number="CR-REF-01",
            phone="+2010",
            email="ops@delta.local",
            is_active=True,
        )
        sup = Supplier(
            supplier_id=1,
            supplier_code="SUP-REF-CN",
            company_name="Supplier Exporter Ltd",
            supplier_type="Manufacturer",
            registration_type="CargoX",
            foreign_exporter_id="EXP-CN-01",
            foreign_exporter_country="China",
            foreign_exporter_country_code="CN",
            address="Ningbo",
            phone="+86100",
            email="exp@china.local",
            is_active=True,
        )
        inc = Incoterm(incoterm_code="EXW", incoterm_name="Ex Works", is_active=True)
        session.add_all([comp, sup, inc])
        session.flush()

        proj = Project(
            project_code="PRJ-REF-01",
            project_name="Reference Textile Project",
            project_owner="Ops",
            company_id=comp.company_id,
            supplier_id=sup.supplier_id,
            incoterm_id=inc.incoterm_id,
            is_active=True,
        )
        session.add(proj)
        session.flush()

        imp = ImportFile(
            import_file_id=1,
            import_file_code="IMP-REF-2026",
            company_id=comp.company_id,
            company_name=comp.importer_name,
            supplier_id=sup.supplier_id,
            supplier_name=sup.company_name,
            incoterm_code="EXW",
            hs_code="5602290000",
            product_category="Nonwoven felt textile",
            estimated_cost=float(REF_FOB_USD),
            estimated_cost_currency="USD",
            financial_settlement_status="INVOICES_SETTLED",
            invoices_data=[{
                "invoice_no": "CI-REF-01",
                "currency": "USD",
                "amount": float(REF_FOB_USD),
                "exchange_rate": float(REF_FX),
                "payment_status": "PAID",
                "invoice_date": "2026-12-01",
            }],
            is_active=True,
        )
        session.add(imp)
        session.flush()

        po = PurchaseOrder(
            po_number="PO-REF-01",
            import_file_id=imp.import_file_id,
            project_id=proj.project_id,
            company_id=comp.company_id,
            supplier_id=sup.supplier_id,
            incoterm_id=inc.incoterm_id,
            currency_id=usd.currency_id,
            total_amount_fob=float(REF_FOB_USD),
            exchange_rate=float(REF_FX),
            country_of_origin="CN",
            is_active=True,
        )
        session.add(po)
        session.flush()
        session.add(
            POLineItem(
                po_id=po.po_id,
                item_code="ITM-560229",
                description_ar="لباد صناعي غير منسوج",
                description_en="Nonwoven felt textile",
                quantity=720.0,
                unit_price=float(REF_FOB_USD / Decimal("720")),
                total_price=float(REF_FOB_USD),
                tariff_id=tariff.tariff_id,
                gross_weight_kg=10510.0,
                total_cbm=28.0,
                country_of_origin="CN",
            )
        )
        session.add(
            ShipmentBooking(
                booking_code="BKG-REF-01",
                booking_confirmation_no="BKG-REF-CONF",
                bill_of_lading_no="BL-REF-01",
                import_file_id=imp.import_file_id,
                freight_forwarder_name="Carrier Line",
                total_freight_cost_usd=float(REF_FREIGHT_USD),
                booking_confirmation_date=datetime(2026, 12, 1),
                status="Confirmed",
                is_active=True,
            )
        )
        session.add(
            CargoInsuranceCertificate(
                certificate_code="INS-REF-01",
                policy_number="POL-REF-01",
                import_file_id=imp.import_file_id,
                insurance_company_name="Misr Insurance",
                insured_entity_name="Delta Industrial Co",
                port_of_loading="Ningbo",
                port_of_discharge="Alexandria",
                currency="EGP",
                exchange_rate=1.0,
                total_payable_premium=float(REF_INSURANCE_EGP),
            )
        )
        admin = User(
            user_id=99,
            username="finance_auditor",
            email="auditor@delta.local",
            full_name="Finance Auditor",
            hashed_password="x",
            role="ADMIN",
            is_active=True,
        )
        session.add(admin)
        session.commit()
        yield session
    finally:
        session.close()
        invalidate_permission_cache()
        Base.metadata.drop_all(bind=engine)


def test_settlement_incomplete_components_warns_keeps_full_cost_and_rejects_409(db_session):
    """
    Phase 3 guard:
    - When c_duty=611,546.07 and components only cover 600,721.25 (missing 10,824.82):
      1) aggregate_shipment_invoices_service attaches warning + missing_components + diff=10824.82
      2) calculate_actual_landed_cost_service preview includes full 611,546.07 (never drops 10,824.82) + warning message
      3) approve_actual_landed_cost_service AND HTTP endpoint reject with 409 Conflict naming missing components & 10,824.82
    - Once full components summing to 611,546.07 are supplied, approve succeeds with 611,546.07.
    """
    clr = CustomsClearanceRecord(
        clearance_code="CLR-REF-01",
        import_file_id=1,
        declaration_46_no="46-REF-01",
        actual_duty_total=REF_EXPECTED_TOTAL,
        total_duty_payable=REF_EXPECTED_TOTAL,
        duty_paid_amount=REF_EXPECTED_TOTAL,
        import_duty_amount=145101.75,
        vat_amount=426599.15,
        wht_amount=29020.35,
        # Missing: schedule_tax_amount, development_fee_amount, customs_service_fees, lab_service_fees (gap = 10,824.82)
        status="Final Release Granted",
        is_active=True,
    )
    db_session.add(clr)
    db_session.commit()

    # 1. Aggregation checks
    agg = aggregate_shipment_invoices_service(db_session, 1)
    cust_inv = next(inv for inv in agg.invoices if inv.party_type == "CUSTOMS")
    assert cust_inv.amount_egp == REF_EXPECTED_TOTAL
    assert round(sum(c.amount_egp for c in cust_inv.components), 2) == REF_PARTIAL_SUM
    assert cust_inv.components_difference_egp == REF_GAP
    for missing_col in ("customs_service_fees", "development_fee_amount", "schedule_tax_amount", "lab_service_fees"):
        assert missing_col in cust_inv.missing_components
    mismatch_msgs = [m for m in agg.messages if m.code == SETTLEMENT_CUSTOMS_COMPONENTS_INCOMPLETE]
    assert len(mismatch_msgs) == 1
    assert mismatch_msgs[0].params["difference_egp"] == REF_GAP

    # 2. Preview checks (diff NOT dropped -> customs total remains 611,546.07)
    preview = calculate_actual_landed_cost_service(db_session, 1, ActualLandedCostCalculationRequest())
    cats = {c.category: c.actual_egp for c in preview.categories_breakdown}
    actual_customs_sum = round(cats["Customs Duty"] + cats["VAT & Taxes"] + cats["Clearance & Port"], 2)
    assert actual_customs_sum == REF_EXPECTED_TOTAL
    assert any(m.code == SETTLEMENT_CUSTOMS_COMPONENTS_INCOMPLETE for m in preview.messages)

    # 3a. Direct approve service raises 409 Conflict with component names & numeric diff
    with pytest.raises(HTTPException) as exc:
        approve_actual_landed_cost_service(
            db_session, ApproveActualLandedCostRequest(import_file_id=1), actor="finance_auditor"
        )
    assert exc.value.status_code == 409
    detail = exc.value.detail
    assert detail["code"] == SETTLEMENT_CUSTOMS_COMPONENTS_INCOMPLETE
    assert "10,824.82" in detail["message"]
    assert "customs_service_fees" in detail["message"]
    assert "lab_service_fees" in detail["message"]
    assert "يرجى مراجعة الإدارة المالية أو مسؤول التخليص لاستكمال المكونات" in detail["message"]

    # 3b. HTTP API endpoint returns 409 with exact message preserved
    admin = db_session.query(User).filter(User.username == "finance_auditor").one()
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_user] = lambda: admin
    try:
        client = TestClient(app)
        resp = client.post(
            "/api/v1/financial-settlement/approve-actual-landed-cost",
            json={"import_file_id": 1, "allocation_preference": "Value-Based"},
        )
    finally:
        app.dependency_overrides.clear()

    assert resp.status_code == 409
    http_detail = resp.json()["detail"]
    assert http_detail["code"] == SETTLEMENT_CUSTOMS_COMPONENTS_INCOMPLETE
    assert "10,824.82" in http_detail["message"]
    assert "customs_service_fees" in http_detail["message"]
    assert "يرجى مراجعة الإدارة المالية أو مسؤول التخليص لاستكمال المكونات" in http_detail["message"]
    assert get_settlement_by_import_file_id(db_session, 1) is None

    # 4. Complete components matching c_duty (611,546.07) approve cleanly
    clr.customs_service_fees = 9944.82
    clr.lab_service_fees = 880.00
    db_session.commit()

    clean_preview = calculate_actual_landed_cost_service(db_session, 1, ActualLandedCostCalculationRequest())
    assert not any(m.code == SETTLEMENT_CUSTOMS_COMPONENTS_INCOMPLETE for m in clean_preview.messages)
    app_res = approve_actual_landed_cost_service(
        db_session, ApproveActualLandedCostRequest(import_file_id=1), actor="finance_auditor"
    )
    assert app_res.success is True
    settled = get_settlement_by_import_file_id(db_session, 1)
    assert settled is not None
    assert round(
        sum(e["amount_egp"] for e in settled.expense_invoices if e.get("duty_component")),
        2,
    ) == REF_EXPECTED_TOTAL


def test_closed_audit_paths_match_reference_611546_07(db_session):
    """
    Verify all previously discrepant backend paths converge to exact 611,546.07 on reference inputs:
    - Engine direct (Box 34=600,721.25, Box 36=10,824.82, Box 38=611,546.07)
    - Saved consultation estimate_duties_service
    - Form 46 registration endpoint accepting UI duty fields
    """
    # 1. Engine direct
    req = MultiItemCustomsEstimateRequest(
        currency="USD",
        exchange_rate=REF_FX,
        freight_egp=REF_FREIGHT_EGP,
        insurance_egp=REF_INSURANCE_EGP,
        unloading_egp=REF_UNLOADING_EGP,
        incoterm="EXW",
        include_fee_codes=True,
        estimate_date=date(2026, 12, 18),
        lines=[
            MultiItemCustomsEstimateLine(
                line_no=1,
                hs_code="5602290000",
                item_name="Nonwoven felt textile",
                origin_country="CN",
                quantity=Decimal("720"),
                unit_price_fc=REF_FOB_USD / Decimal("720"),
                value_fc=REF_FOB_USD,
            )
        ],
    )
    eng = estimate_multi_item_customs_duty_service(db_session, req)
    assert float(eng.cif_total_egp) == 2902035.00
    assert float(eng.total_duty_egp) == 145101.75
    assert float(eng.total_vat_egp) == 426599.15
    assert float(eng.total_customs_service_fee_egp) == 29020.35
    assert float(eng.grand_total_payable_egp) == REF_EXPECTED_TOTAL
    box34 = float(eng.total_duty_egp + eng.total_vat_egp + eng.total_customs_service_fee_egp)
    box38 = float(eng.grand_total_payable_egp)
    box36 = round(box38 - box34, 2)
    assert box34 == 600721.25
    assert box36 == 10824.82
    assert box38 == REF_EXPECTED_TOTAL

    # 2. Saved consultation (was 617,740.89 in 45/45/10 export)
    cons = CustomsConsultationService.create_consultation(
        db_session,
        CustomsConsultationCreate(
            title="Reference Audit Consultation",
            broker_id=None,
            broker_name="Broker",
            import_file_id=1,
            estimated_duties_egp=0.0,
        ),
    )
    sim_res = CustomsConsultationService.estimate_duties_service(
        db_session,
        cons.consultation_id,
        ImportFileCustomsSimulationRequest(
            exchange_rate=REF_FX,
            freight_egp=REF_FREIGHT_EGP,
            insurance_egp=REF_INSURANCE_EGP,
            unloading_egp=REF_UNLOADING_EGP,
            has_freight_document=True,
            has_insurance_document=True,
            estimate_date=date(2026, 12, 18),
        ),
        modified_by="finance_auditor",
    )
    refetched = CustomsConsultationService.get_consultation(db_session, cons.consultation_id)
    assert refetched.estimated_duties_egp == REF_EXPECTED_TOTAL
    assert refetched.duty_breakdown_json is not None
    assert float(refetched.duty_breakdown_json["grand_total_payable_egp"]) == REF_EXPECTED_TOTAL

    # 3. Form 46 registration endpoint accepting UI duty fields (total = 611,546.07)
    admin = db_session.query(User).filter(User.username == "finance_auditor").one()
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_user] = lambda: admin
    try:
        client = TestClient(app)
        resp = client.post(
            "/api/v1/customs-clearance/register-declaration-46",
            json={
                "import_file_id": 1,
                "declaration_46_no": "46-REF-2026-01",
                "customs_office_name": "Alexandria Port",
                "channel_type": "Green",
                "freight_egp": float(REF_FREIGHT_EGP),
                "insurance_egp": float(REF_INSURANCE_EGP),
                "other_charges_egp": float(REF_UNLOADING_EGP),
                "customs_value_egp": 2902035.00,
                "import_duty_amount": 145101.75,
                "vat_amount": 426599.15,
                "wht_amount": 29020.35,
                "customs_service_fees": 9944.82,
                "lab_service_fees": 880.00,
                "total_duty_payable": REF_EXPECTED_TOTAL,
            },
        )
    finally:
        app.dependency_overrides.clear()

    assert resp.status_code == 200
    clr = db_session.query(CustomsClearanceRecord).filter(
        CustomsClearanceRecord.declaration_46_no == "46-REF-2026-01"
    ).one()
    assert clr.total_duty_payable == Decimal("611546.07")
    assert clr.vat_amount == Decimal("426599.15")
    assert clr.import_duty_amount == Decimal("145101.75")
    assert clr.actual_duty_source == "ENGINE_ESTIMATE"


def test_clean_db_alembic_downgrade_then_upgrade(tmp_path):
    """Verify a3c7e1b9d4f2 -> 9f4c2a1b8e7d linear migration chain cleanly downgrades and re-upgrades on a clean DB."""
    from sqlalchemy import text

    repo_root = Path(__file__).resolve().parents[2]
    db_file = tmp_path / "alembic_clean_cycle.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    # Initialize baseline schema matching e9b4c2d1f0a3 (before 9f4c2a1b8e7d and a3c7e1b9d4f2)
    eng = create_engine(db_url)
    Base.metadata.create_all(bind=eng)
    with eng.begin() as conn:
        cols_init = {c["name"] for c in inspect(conn).get_columns("customs_consultation_sessions")}
        if "duty_breakdown_json" in cols_init:
            conn.execute(text("ALTER TABLE customs_consultation_sessions DROP COLUMN duty_breakdown_json"))
        clr_cols_init = {c["name"] for c in inspect(conn).get_columns("customs_clearance_records")}
        if "actual_duty_source" in clr_cols_init:
            conn.execute(text("ALTER TABLE customs_clearance_records DROP COLUMN actual_duty_source"))
    eng.dispose()

    cfg = Config(str(repo_root / "alembic.ini"))
    cfg.attributes["url"] = db_url
    cfg.attributes["configure_logger"] = False
    sd = ScriptDirectory.from_config(cfg)
    heads = sd.get_heads()
    assert len(heads) == 1, f"Expected a single Alembic head, got {heads}"
    head = heads[0]

    command.stamp(cfg, "e9b4c2d1f0a3")
    command.upgrade(cfg, "9f4c2a1b8e7d")
    eng = create_engine(db_url)
    cols_after_mid = {c["name"] for c in inspect(eng).get_columns("customs_consultation_sessions")}
    eng.dispose()
    assert "duty_breakdown_json" in cols_after_mid

    command.upgrade(cfg, head)
    eng = create_engine(db_url)
    clr_cols_after_up = {c["name"] for c in inspect(eng).get_columns("customs_clearance_records")}
    eng.dispose()
    assert "actual_duty_source" in clr_cols_after_up

    command.downgrade(cfg, "e9b4c2d1f0a3")
    eng = create_engine(db_url)
    cols_after_down = {c["name"] for c in inspect(eng).get_columns("customs_consultation_sessions")}
    clr_cols_after_down = {c["name"] for c in inspect(eng).get_columns("customs_clearance_records")}
    eng.dispose()
    assert "duty_breakdown_json" not in cols_after_down
    assert "actual_duty_source" not in clr_cols_after_down

    command.upgrade(cfg, head)
    eng = create_engine(db_url)
    cols_after_reup = {c["name"] for c in inspect(eng).get_columns("customs_consultation_sessions")}
    clr_cols_after_reup = {c["name"] for c in inspect(eng).get_columns("customs_clearance_records")}
    eng.dispose()
    assert "duty_breakdown_json" in cols_after_reup
    assert "actual_duty_source" in clr_cols_after_reup


def test_previously_approved_settlement_unaffected_and_001_rounding_no_false_409(db_session):
    """
    1. Previously approved settlements (even with incomplete clearance components on historical data)
       remain readable and unaffected by the Phase 3 approval guard, while NEW approvals on
       incomplete files still reject with 409.
    2. Multi-item penny-rounding drift of <= 0.01 EGP between c_duty and summed components
       is tolerated and does NOT cause a false 409.
    """
    # Part 1: Historical approved settlement on import_file_id=1 with incomplete clearance components
    clr_incomplete = CustomsClearanceRecord(
        clearance_code="CLR-HIST-01",
        import_file_id=1,
        declaration_46_no="46-HIST-01",
        actual_duty_total=REF_EXPECTED_TOTAL,
        total_duty_payable=REF_EXPECTED_TOTAL,
        duty_paid_amount=REF_EXPECTED_TOTAL,
        import_duty_amount=145101.75,
        vat_amount=426599.15,
        wht_amount=29020.35,
        status="Final Release Granted",
        is_active=True,
    )
    existing_approved = LandedCostSettlementRecord(
        settlement_code="LCS-HIST-2026-0001",
        import_file_id=1,
        incoterm_code="EXW",
        expense_invoices=[{"invoice_no": "46-HIST-01", "category": "Customs Duty", "amount_egp": REF_EXPECTED_TOTAL}],
        total_fob_egp=2456104.66,
        total_expenses_egp=REF_EXPECTED_TOTAL,
        total_landed_cost_egp=2456104.66 + REF_EXPECTED_TOTAL,
        average_markup_factor=1.25,
        item_landed_costs=[{"item_code": "5602290000", "qty": 720, "total_landed_cost_egp": 3067650.73}],
        status="Approved",
        accountant_name="finance_auditor",
        is_active=True,
    )
    db_session.add_all([clr_incomplete, existing_approved])
    db_session.commit()

    # Historical settlement can still be fetched cleanly via service and HTTP API
    fetched = get_settlement_by_import_file_id(db_session, 1)
    assert fetched is not None
    assert fetched.status == "Approved"
    admin = db_session.query(User).filter(User.username == "finance_auditor").one()
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_user] = lambda: admin
    try:
        client = TestClient(app)
        list_resp = client.get("/api/v1/financial-settlement/")
        detail_resp = client.get(f"/api/v1/financial-settlement/{existing_approved.settlement_id}")
    finally:
        app.dependency_overrides.clear()
    assert list_resp.status_code == 200
    assert detail_resp.status_code == 200
    assert detail_resp.json()["status"] == "Approved"

    # Part 2: New ImportFile with multi-item 0.01 EGP rounding drift approves cleanly (no false 409)
    usd_row = db_session.query(Currency).filter(Currency.currency_code == "USD").one()
    tariff_row = db_session.query(CustomsTariff).filter(CustomsTariff.hs_code == "5602290000").one()
    proj_row = db_session.query(Project).first()
    inc_row = db_session.query(Incoterm).filter(Incoterm.incoterm_code == "EXW").one()

    imp2 = ImportFile(
        import_file_id=2,
        import_file_code="IMP-ROUND-02",
        company_id=1,
        company_name="Delta Industrial Co",
        supplier_id=1,
        supplier_name="Supplier Exporter Ltd",
        incoterm_code="EXW",
        hs_code="5602290000",
        product_category="Nonwoven felt textile",
        estimated_cost=float(REF_FOB_USD),
        estimated_cost_currency="USD",
        financial_settlement_status="INVOICES_SETTLED",
        invoices_data=[{
            "invoice_no": "CI-ROUND-02",
            "currency": "USD",
            "amount": float(REF_FOB_USD),
            "exchange_rate": float(REF_FX),
            "payment_status": "PAID",
            "invoice_date": "2026-12-01",
        }],
        is_active=True,
    )
    db_session.add(imp2)
    db_session.flush()

    po2 = PurchaseOrder(
        po_id=2,
        po_number="PO-ROUND-2026",
        import_file_id=2,
        project_id=proj_row.project_id,
        company_id=1,
        supplier_id=1,
        incoterm_id=inc_row.incoterm_id,
        currency_id=usd_row.currency_id,
        total_amount_fob=float(REF_FOB_USD),
        exchange_rate=float(REF_FX),
        country_of_origin="CN",
        is_active=True,
    )
    db_session.add(po2)
    db_session.flush()
    db_session.add_all([
        POLineItem(
            po_id=2,
            item_code="ITM-RND-A",
            description_ar="صنف أ",
            description_en="Line A",
            quantity=360.0,
            unit_price=60.70,
            total_price=21852.00,
            tariff_id=tariff_row.tariff_id,
            gross_weight_kg=5255.0,
            total_cbm=14.0,
            country_of_origin="CN",
        ),
        POLineItem(
            po_id=2,
            item_code="ITM-RND-B",
            description_ar="صنف ب",
            description_en="Line B",
            quantity=360.0,
            unit_price=60.70,
            total_price=21852.00,
            tariff_id=tariff_row.tariff_id,
            gross_weight_kg=5255.0,
            total_cbm=14.0,
            country_of_origin="CN",
        ),
    ])
    # Sum of components = 611,546.07; header c_duty = 611,546.08 (+0.01 multi-item rounding drift)
    clr_drift = CustomsClearanceRecord(
        clearance_code="CLR-ROUND-02",
        import_file_id=2,
        declaration_46_no="46-ROUND-02",
        actual_duty_total=611546.08,
        total_duty_payable=611546.08,
        duty_paid_amount=611546.08,
        import_duty_amount=145101.75,
        vat_amount=426599.15,
        wht_amount=29020.35,
        customs_service_fees=9944.82,
        lab_service_fees=880.00,
        status="Final Release Granted",
        is_active=True,
    )
    db_session.add(clr_drift)
    db_session.commit()

    preview_drift = calculate_actual_landed_cost_service(db_session, 2, ActualLandedCostCalculationRequest())
    assert not any(m.code == SETTLEMENT_CUSTOMS_COMPONENTS_INCOMPLETE for m in preview_drift.messages)

    approve_drift = approve_actual_landed_cost_service(
        db_session, ApproveActualLandedCostRequest(import_file_id=2), actor="finance_auditor"
    )
    assert approve_drift.success is True
    settled2 = get_settlement_by_import_file_id(db_session, 2)
    assert settled2 is not None
    assert settled2.status == "Approved"


def test_engine_scenarios_vs_independent_decimal_reference(db_session):
    """
    Independent Decimal ROUND_HALF_UP verification across:
    1) Exempt item (duty=0%, ATS=1% NEVER exempted, VAT=14% on CIF)
    2) Anti-dumping / Trade remedy measure (10% CIF -> added to VAT base!)
    3) Multi-item CIF allocation + boundary half-up rounding (.xx5)
    4) Nafeza fee codes 37 (ATS), 394 (14% of 390+392 = 635.32), 232 (100.00), 77 (50.00)
    """
    def r2(v: Decimal) -> Decimal:
        return v.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    # Seed additional tariff + anti-dumping measure for scenario coverage
    db_session.add(
        CustomsTariff(
            hs_code="7306300000",
            hs_description="Welded steel tubes",
            customs_category="METALS",
            customs_duty_rate=Decimal("10.00"),
            vat_rate=Decimal("14.00"),
            schedule_tax_rate=Decimal("8.00"),
            development_fee_rate=Decimal("2.00"),
            import_fee_rate=Decimal("0.50"),
            customs_service_fee_rate=Decimal("1.00"),
            effective_from=date(2026, 1, 1),
            is_active=True,
        )
    )
    db_session.add(
        TradeRemedyMeasure(
            measure_code="TRM-AD-2026-01",
            measure_type="ANTI_DUMPING",
            hs_code="7306300000",
            origin_country="CN",
            exporter_name=None,
            duty_basis="PERCENT_OF_CIF",
            rate_percent=Decimal("10.000"),
            fixed_amount=None,
            fixed_currency=None,
            decree_ref="Ministerial Decree 99/2026",
            effective_from=date(2026, 1, 1),
            is_active=True,
        )
    )
    db_session.commit()

    # Seed active full-exemption agreement for Scenario 1 (FIX-07 / EX-RATE: no exemption without agreement)
    db_session.add(
        PreferentialAgreement(
            hs_code="5602290000",
            agreement_name="Test Full Exemption Agreement",
            origin_countries="CN",
            reduction_type="full_duty_exemption",
            reduction_percentage=Decimal("1.00"),
            effective_from=date(2026, 1, 1),
        )
    )
    db_session.commit()

    # Scenario 1: Exempt item (exemption_conditions_met=True + matching agreement) — duty=0%, ATS=1% MUST still apply
    exempt_req = MultiItemCustomsEstimateRequest(
        currency="USD",
        exchange_rate=Decimal("50.00"),
        freight_egp=Decimal("10000.00"),
        insurance_egp=Decimal("500.00"),
        unloading_egp=Decimal("1500.00"),
        incoterm="EXW",
        include_fee_codes=True,
        estimate_date=date(2026, 12, 18),
        lines=[
            MultiItemCustomsEstimateLine(
                line_no=1,
                hs_code="5602290000",
                item_name="Exempt Felt",
                origin_country="CN",
                quantity=Decimal("100"),
                unit_price_fc=Decimal("200.00"),
                value_fc=Decimal("20000.00"),
                is_exemption_conditions_met=True,
            )
        ],
    )
    exempt_res = estimate_multi_item_customs_duty_service(db_session, exempt_req)
    exp_cif_ex = r2(Decimal("20000.00") * Decimal("50.00") + Decimal("10000.00") + Decimal("500.00") + Decimal("1500.00"))
    exp_duty_ex = Decimal("0.00")
    exp_ats_ex = r2(exp_cif_ex * Decimal("0.01"))
    exp_vat_ex = r2((exp_cif_ex + exp_duty_ex) * Decimal("0.14"))
    assert exempt_res.cif_total_egp == exp_cif_ex
    assert exempt_res.total_duty_egp == exp_duty_ex
    assert exempt_res.total_customs_service_fee_egp == exp_ats_ex
    assert exempt_res.total_vat_egp == exp_vat_ex
    # Check specific Nafeza fee codes
    fc_ex = exempt_res.fee_codes_breakdown["by_code"]
    assert Decimal(str(fc_ex["37"])) == exp_ats_ex
    assert Decimal(str(fc_ex["394"])) == Decimal("635.32")  # 14% * (1081 + 3457)
    assert Decimal(str(fc_ex["232"])) == Decimal("100.00")
    assert Decimal(str(fc_ex["77"])) == Decimal("50.00")

    # Scenario 2 + 3: Multi-item + Anti-dumping + boundary half-up (.xx5) rounding
    multi_req = MultiItemCustomsEstimateRequest(
        currency="USD",
        exchange_rate=Decimal("50.00"),
        freight_egp=Decimal("10000.00"),
        insurance_egp=Decimal("1000.00"),
        unloading_egp=Decimal("2000.00"),
        incoterm="EXW",
        include_fee_codes=True,
        estimate_date=date(2026, 12, 18),
        lines=[
            MultiItemCustomsEstimateLine(
                line_no=1,
                hs_code="5602290000",
                item_name="Felt Boundary .005",
                origin_country="CN",
                quantity=Decimal("1"),
                # Value_fc=100.00 -> FOB=5000, proportional pre-cif share of 13,000 = 13,000*(100/400) = 3,250.00
                # Wait: choose fractional values testing allocation + half-up rounding:
                unit_price_fc=Decimal("100.00"),
                value_fc=Decimal("100.00"),
                weight_kg=Decimal("100.00"),
            ),
            MultiItemCustomsEstimateLine(
                line_no=2,
                hs_code="7306300000",
                item_name="Steel Tubes Anti-Dumping",
                origin_country="CN",
                quantity=Decimal("300"),
                unit_price_fc=Decimal("1.00"),
                value_fc=Decimal("300.00"),
                weight_kg=Decimal("900.00"),
            ),
        ],
    )
    multi_res = estimate_multi_item_customs_duty_service(db_session, multi_req)
    # Independent Decimal reference
    pre_total = Decimal("10000.00") + Decimal("1000.00") + Decimal("2000.00")  # 13000
    alloc_1 = r2(pre_total * (Decimal("100.00") / Decimal("400.00")))  # 3250.00
    alloc_2 = pre_total - alloc_1  # 9750.00
    cif_1 = r2(Decimal("100.00") * Decimal("50.00")) + alloc_1  # 8250.00
    cif_2 = r2(Decimal("300.00") * Decimal("50.00")) + alloc_2  # 24750.00
    duty_1 = r2(cif_1 * Decimal("0.05"))
    ats_1 = r2(cif_1 * Decimal("0.01"))
    vat_1 = r2((cif_1 + duty_1) * Decimal("0.14"))

    duty_2 = r2(cif_2 * Decimal("0.10"))
    sched_2 = r2(cif_2 * Decimal("0.08"))
    dev_2 = r2(cif_2 * Decimal("0.02"))
    imp_2 = r2(cif_2 * Decimal("0.005"))  # 123.75
    ats_2 = r2(cif_2 * Decimal("0.01"))
    dump_2 = r2(cif_2 * Decimal("0.10"))  # 10% anti-dumping on CIF
    vat_2 = r2((cif_2 + duty_2 + dump_2) * Decimal("0.14"))

    assert multi_res.cif_total_egp == cif_1 + cif_2
    assert multi_res.total_duty_egp == duty_1 + duty_2
    assert multi_res.total_trade_remedy_duty_egp == dump_2
    assert multi_res.total_schedule_tax_egp == sched_2
    assert multi_res.total_development_fee_egp == dev_2
    assert multi_res.total_import_fee_egp == imp_2
    assert multi_res.total_customs_service_fee_egp == ats_1 + ats_2
    assert multi_res.total_vat_egp == vat_1 + vat_2
    # Check boundary half-up rounding explicitly on 2500.01 -> 5% = 125.0005 -> wait: 10.05 USD * 10 FX = 100.50 -> 5% = 5.025 -> 5.03
    bnd_req = MultiItemCustomsEstimateRequest(
        currency="USD",
        exchange_rate=Decimal("10.00"),
        freight_egp=Decimal("0.00"),
        insurance_egp=Decimal("0.00"),
        unloading_egp=Decimal("0.00"),
        incoterm="CIF",
        include_fee_codes=False,
        estimate_date=date(2026, 12, 18),
        lines=[
            MultiItemCustomsEstimateLine(
                line_no=1,
                hs_code="5602290000",
                item_name="Half-up .005 boundary",
                origin_country="CN",
                quantity=Decimal("1"),
                unit_price_fc=Decimal("10.05"),
                value_fc=Decimal("10.05"),
            )
        ],
    )
    bnd_res = estimate_multi_item_customs_duty_service(db_session, bnd_req)
    assert bnd_res.cif_total_egp == Decimal("100.50")
    assert bnd_res.total_duty_egp == Decimal("5.03")  # 100.50 * 0.05 = 5.025 -> 5.03 (ROUND_HALF_UP)
    assert Decimal(str(multi_res.fee_codes_breakdown["by_code"]["37"])) == ats_1 + ats_2
    assert Decimal(str(multi_res.fee_codes_breakdown["by_code"]["394"])) == Decimal("635.32")
    assert Decimal(str(multi_res.fee_codes_breakdown["by_code"]["232"])) == Decimal("100.00")
    assert Decimal(str(multi_res.fee_codes_breakdown["by_code"]["77"])) == Decimal("50.00")
