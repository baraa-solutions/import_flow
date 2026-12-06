"""Unit tests for CIF base and statutory deemed insurance rules across modules."""

from datetime import date, timedelta
from decimal import Decimal
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base
from modules.cargo_insurance.schemas import (
    CargoInsuranceCertificateCreate,
    InsuranceCalculationInput,
)
from modules.cargo_insurance.service import (
    CargoInsuranceService,
    calculate_cargo_insurance_engine,
)
from modules.common.system_parameters import SystemParameter, seed_default_parameters
from modules.currencies.model import Currency, ExchangeRate
from modules.customs_tariff.model import FeeCode
from modules.customs_tariff.schemas import (
    CustomsTariffCreate,
    MultiItemCustomsEstimateLine,
    MultiItemCustomsEstimateRequest,
)
from modules.customs_tariff.service import (
    create_tariff_service,
    estimate_multi_item_customs_duty_service,
    simulate_import_file_customs_duty_service,
)
from modules.financial_settlement.landed_cost_simulation_service import (
    PARAM_DEEMED_INSURANCE_PCT,
    simulate_estimated_landed_cost_service,
)
from modules.freight_quotations.model import FreightQuotationItem, FreightRFQRequest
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
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()
    seed_default_parameters(db)
    db.add_all([
        FeeCode(
            code="390",
            name_ar="خدمات جمركية",
            collection_group="رسوم النافذة الموحدة",
            calculation_type="flat",
            flat_amount=Decimal("1081.00"),
            is_active=True,
        ),
        FeeCode(
            code="392",
            name_ar="خدمات معلوماتية",
            collection_group="رسوم النافذة الموحدة",
            calculation_type="flat",
            flat_amount=Decimal("3457.00"),
            is_active=True,
        ),
    ])
    usd = Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True)
    eur = Currency(currency_code="EUR", currency_name="Euro", currency_symbol="EUR", is_active=True)
    egp = Currency(currency_code="EGP", currency_name="Egyptian Pound", currency_symbol="EGP", is_active=True)
    db.add_all([usd, eur, egp])
    db.flush()
    db.add_all([
        ExchangeRate(
            currency_id=usd.currency_id,
            commercial_rate=Decimal("50.00"),
            customs_rate=Decimal("50.00"),
            effective_date=date(2025, 1, 1),
            is_active=True,
        ),
        ExchangeRate(
            currency_id=eur.currency_id,
            commercial_rate=Decimal("55.00"),
            customs_rate=Decimal("54.50"),
            effective_date=date(2025, 1, 1),
            is_active=True,
        ),
    ])
    db.commit()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)


def _seed_tariff_and_shipment(db_session, *, code: str = "IMP-CIF-001", currency_code: str = "USD"):
    from modules.customs_tariff.model import CustomsTariff

    tariff = db_session.query(CustomsTariff).filter(CustomsTariff.hs_code == "8536410000").first()
    if not tariff:
        tariff = create_tariff_service(
            db_session,
            CustomsTariffCreate(
                hs_code="8536410000",
                hs_description="Electrical relays",
                customs_duty_rate=Decimal("10.00"),
                vat_rate=Decimal("14.00"),
                schedule_tax_rate=Decimal("0.00"),
                development_fee_rate=Decimal("0.00"),
                import_fee_rate=Decimal("0.00"),
                customs_service_fee_rate=Decimal("1.00"),
            ),
        )
    incoterm = db_session.query(Incoterm).filter(Incoterm.incoterm_code == "FOB").first()
    if not incoterm:
        incoterm = Incoterm(incoterm_code="FOB", incoterm_name="Free On Board", is_active=True)
        db_session.add(incoterm)
        db_session.flush()

    supplier = db_session.query(Supplier).filter(Supplier.supplier_code == "SUP-CIF-001").first()
    if not supplier:
        supplier = Supplier(
            supplier_code="SUP-CIF-001",
            company_name="Global Exporter",
            supplier_type="Manufacturer",
            registration_type="CargoX",
            foreign_exporter_id="EXP-DE-001",
            foreign_exporter_country="Germany",
            foreign_exporter_country_code="DE",
            address="Germany",
            is_active=True,
        )
        db_session.add(supplier)
        db_session.flush()

    project = db_session.query(Project).filter(Project.project_code == f"PRJ-{code}").first()
    if not project:
        project = Project(
            project_code=f"PRJ-{code}",
            project_name=f"Project {code}",
            project_owner="tester",
            company_id=1,
            supplier_id=supplier.supplier_id,
            incoterm_id=incoterm.incoterm_id,
            is_active=True,
        )
        db_session.add(project)
        db_session.flush()

    ccy = db_session.query(Currency).filter(Currency.currency_code == currency_code).first()
    imp_file = ImportFile(
        import_file_code=code,
        company_id=1,
        company_name="Al Sorour Trading",
        supplier_id=supplier.supplier_id,
        supplier_name="Global Exporter",
        shipment_mode="Sea FCL",
        incoterm_code="FOB",
        estimated_cost=10000.0,
        estimated_cost_currency=currency_code,
        hs_code="8536410000",
        status="Open",
        owner="tester",
        is_uninsured=False,
        is_active=True,
    )
    db_session.add(imp_file)
    db_session.flush()

    po = PurchaseOrder(
        po_number=f"PO-{code}",
        import_file_id=imp_file.import_file_id,
        project_id=project.project_id,
        company_id=1,
        supplier_id=supplier.supplier_id,
        incoterm_id=incoterm.incoterm_id,
        currency_id=ccy.currency_id,
        total_amount_fob=10000.0,
        country_of_origin="CN",
        status="Approved",
        is_active=True,
    )
    db_session.add(po)
    db_session.flush()

    po_item = POLineItem(
        po_id=po.po_id,
        item_code="ITM-001",
        main_description="Control Relay",
        description_en="Control Relay",
        description_ar="مرحل تحكم",
        tariff_id=tariff.tariff_id,
        quantity=10.0,
        unit_price=1000.0,
        total_price=10000.0,
        gross_weight_kg=500.0,
        total_cbm=2.0,
        country_of_origin="CN",
    )
    db_session.add(po_item)
    db_session.commit()
    return imp_file, po, po_item, tariff


def _seed_awarded_freight(db_session, import_file_id: int, cost_usd: float = 2000.0):
    rfq = FreightRFQRequest(
        import_file_id=import_file_id,
        rfq_code=f"RFQ-{import_file_id}",
        title="Ocean Freight RFQ",
        shipping_method="Ocean FCL",
        crd_date=date.today(),
        pol_name="Shanghai",
        pod_name="Alexandria",
        status="Awarded",
        is_active=True,
    )
    db_session.add(rfq)
    db_session.flush()
    quote = FreightQuotationItem(
        rfq_id=rfq.rfq_id,
        provider_id=1,
        provider_name="Maersk Line",
        ocean_freight_cost=cost_usd,
        total_cost=cost_usd,
        currency_code="USD",
        sailing_date=date.today(),
        estimated_arrival_date=date.today() + timedelta(days=20),
        transit_days=20,
        is_awarded=True,
    )
    db_session.add(quote)
    db_session.flush()
    rfq.selected_quotation_id = quote.quotation_id
    db_session.commit()
    return quote


def _set_param(db_session, key: str, value: str):
    row = db_session.query(SystemParameter).filter(SystemParameter.param_key == key).first()
    if row:
        row.param_value = value
        row.is_active = True
    else:
        db_session.add(SystemParameter(param_key=key, param_value=value, is_active=True))
    db_session.commit()


# =============================================================================
# Rule 1: other_logistics_costs NEVER enters CIF base
# =============================================================================


def test_rule1_other_logistics_costs_never_enters_cargo_insurance_cif(db_session):
    base_res = calculate_cargo_insurance_engine(
        InsuranceCalculationInput(
            invoice_value=10000.0,
            freight_cost=2000.0,
            other_costs=0.0,
            currency="USD",
            exchange_rate=50.0,
        )
    )
    with_other_res = calculate_cargo_insurance_engine(
        InsuranceCalculationInput(
            invoice_value=10000.0,
            freight_cost=2000.0,
            other_costs=3500.0,
            currency="USD",
            exchange_rate=50.0,
        )
    )
    assert base_res.cif_value == 12000.0
    assert with_other_res.cif_value == base_res.cif_value
    assert with_other_res.cif_value_egp == 600000.0
    assert with_other_res.cif_value_egp == base_res.cif_value_egp

    svc = CargoInsuranceService(db_session)
    cert = svc.create_certificate(
        CargoInsuranceCertificateCreate(
            insured_entity_name="Al Sorour Co",
            insurance_company_name="Delta Insurance",
            port_of_loading="Shanghai",
            port_of_discharge="Alexandria",
            currency="USD",
            exchange_rate=50.0,
            invoice_value=10000.0,
            freight_cost=2000.0,
            other_logistics_costs=3500.0,
        )
    )
    assert cert.other_logistics_costs == 3500.0
    assert cert.cif_value == 12000.0
    assert cert.cif_value_egp == 600000.0


def test_rule1_other_logistics_costs_never_enters_customs_or_landed_cost_cif(db_session):
    imp_file, _, _, _ = _seed_tariff_and_shipment(db_session, code="IMP-R1-01")
    _seed_awarded_freight(db_session, imp_file.import_file_id, cost_usd=2000.0)

    cert = CargoInsuranceService(db_session).create_certificate(
        CargoInsuranceCertificateCreate(
            import_file_id=imp_file.import_file_id,
            insured_entity_name="Al Sorour Co",
            insurance_company_name="Delta Insurance",
            port_of_loading="Shanghai",
            port_of_discharge="Alexandria",
            currency="USD",
            exchange_rate=50.0,
            invoice_value=10000.0,
            freight_cost=2000.0,
            other_logistics_costs=4000.0,
            net_premium_egp=1200.0,
        )
    )
    CargoInsuranceService(db_session).issue_certificate(cert.certificate_id)

    sim_customs = simulate_import_file_customs_duty_service(db_session, imp_file.import_file_id)
    # other_logistics_costs (4000 USD = 200,000 EGP) must NEVER appear in CIF
    assert sim_customs.breakdown.cif_total_egp < Decimal("650000.00")

    sim_landed = simulate_estimated_landed_cost_service(db_session, imp_file.import_file_id)
    assert sim_landed.total_fob_egp == 500000.0
    assert sim_landed.total_freight_egp == 100000.0


# =============================================================================
# Rule 2: Valid actual cargo insurance certificate -> actual premium adopted in CIF
# =============================================================================


def test_rule2_actual_insurance_adopted_when_passed_explicitly_to_customs_engine(db_session):
    _seed_tariff_and_shipment(db_session, code="IMP-R2-DIRECT")
    req = MultiItemCustomsEstimateRequest(
        currency="USD",
        exchange_rate=Decimal("50.00"),
        freight_egp=Decimal("100000.00"),
        insurance_egp=Decimal("1850.00"),
        has_freight_document=True,
        has_insurance_document=True,
        lines=[
            MultiItemCustomsEstimateLine(
                line_no=1,
                hs_code="8536410000",
                value_fc=Decimal("10000.00"),
            )
        ],
    )
    res = estimate_multi_item_customs_duty_service(db_session, req)
    assert res.insurance_source == "actual"
    assert res.insurance_egp == Decimal("1850.00")
    assert res.cif_total_egp == Decimal("601850.00")


def test_rule2_import_file_customs_simulation_adopts_issued_certificate_premium(db_session):
    imp_file, _, _, _ = _seed_tariff_and_shipment(db_session, code="IMP-R2-SIM")
    _seed_awarded_freight(db_session, imp_file.import_file_id, cost_usd=2000.0)

    svc = CargoInsuranceService(db_session)
    cert = svc.create_certificate(
        CargoInsuranceCertificateCreate(
            import_file_id=imp_file.import_file_id,
            insured_entity_name="Al Sorour Co",
            insurance_company_name="Delta Insurance",
            port_of_loading="Shanghai",
            port_of_discharge="Alexandria",
            currency="USD",
            exchange_rate=50.0,
            invoice_value=10000.0,
            freight_cost=2000.0,
            net_premium_egp=2000.0,
            stamp_duty_rate=0.055,
            supervisory_fee_rate=0.009,
            specific_tax_egp=3.0,
            issuance_fee_egp=50.0,
        )
    )
    svc.issue_certificate(cert.certificate_id)

    sim = simulate_import_file_customs_duty_service(db_session, imp_file.import_file_id)
    expected_actual_premium = Decimal(str(round(cert.total_premium_egp, 2)))
    assert sim.breakdown.insurance_source == "actual"
    assert sim.breakdown.insurance_egp == expected_actual_premium
    assert sim.breakdown.cif_total_egp == Decimal("500000.00") + Decimal("100000.00") + expected_actual_premium


def test_rule2_landed_cost_simulation_adopts_issued_certificate_premium(db_session):
    imp_file, _, _, _ = _seed_tariff_and_shipment(db_session, code="IMP-R2-LC")
    _seed_awarded_freight(db_session, imp_file.import_file_id, cost_usd=2000.0)

    svc = CargoInsuranceService(db_session)
    cert = svc.create_certificate(
        CargoInsuranceCertificateCreate(
            import_file_id=imp_file.import_file_id,
            insured_entity_name="Al Sorour Co",
            insurance_company_name="Delta Insurance",
            port_of_loading="Shanghai",
            port_of_discharge="Alexandria",
            currency="USD",
            exchange_rate=50.0,
            invoice_value=10000.0,
            freight_cost=2000.0,
            net_premium_egp=2000.0,
            stamp_duty_rate=0.055,
            supervisory_fee_rate=0.009,
            specific_tax_egp=3.0,
            issuance_fee_egp=50.0,
        )
    )
    svc.issue_certificate(cert.certificate_id)

    lc_res = simulate_estimated_landed_cost_service(db_session, imp_file.import_file_id)
    assert lc_res.total_insurance_egp == pytest.approx(cert.total_premium_egp, abs=0.01)


# =============================================================================
# Rule 3: No actual certificate -> deemed = (goods_value + freight) * rate,
#         CIF = goods_value + freight + insurance, rate read from system_parameters
# =============================================================================


def test_rule3_deemed_insurance_uses_goods_plus_freight_without_grossup_in_customs(db_session):
    _seed_tariff_and_shipment(db_session, code="IMP-R3-CUST")
    _set_param(db_session, PARAM_DEEMED_INSURANCE_PCT, "0.5")

    req = MultiItemCustomsEstimateRequest(
        currency="USD",
        exchange_rate=Decimal("50.00"),
        freight_egp=Decimal("100000.00"),
        insurance_egp=Decimal("0.00"),
        has_freight_document=True,
        has_insurance_document=False,
        deemed_insurance_rate=Decimal("0.005"),
        lines=[
            MultiItemCustomsEstimateLine(
                line_no=1,
                hs_code="8536410000",
                value_fc=Decimal("10000.00"),
            )
        ],
    )
    res = estimate_multi_item_customs_duty_service(db_session, req)

    # goods_value = 500,000; freight = 100,000; rate = 0.005
    # deemed insurance = (500,000 + 100,000) * 0.005 = 3,000.00 (NO gross-up)
    # CIF = 500,000 + 100,000 + 3,000 = 603,000.00
    assert res.insurance_source == "deemed"
    assert res.insurance_egp == Decimal("3000.00")
    assert res.cif_total_egp == Decimal("603000.00")


def test_rule3_deemed_insurance_rate_read_from_system_parameter_in_customs_and_landed_cost(db_session):
    imp_file, _, _, _ = _seed_tariff_and_shipment(db_session, code="IMP-R3-PARAM")
    _seed_awarded_freight(db_session, imp_file.import_file_id, cost_usd=2000.0)
    _set_param(db_session, PARAM_DEEMED_INSURANCE_PCT, "0.5")

    # Customs simulation must read system parameter (0.5%) rather than a hardcoded magic number (2.5%)
    sim_customs = simulate_import_file_customs_duty_service(db_session, imp_file.import_file_id)
    assert sim_customs.breakdown.insurance_source == "deemed"
    assert sim_customs.breakdown.insurance_egp == Decimal("3000.00")
    assert sim_customs.breakdown.cif_total_egp == Decimal("603000.00")

    # Landed cost simulation must compute (goods_value + freight) * rate using the parameter
    sim_landed = simulate_estimated_landed_cost_service(db_session, imp_file.import_file_id)
    assert sim_landed.total_insurance_egp == 3000.0


def test_rule3_cargo_insurance_deemed_rate_reads_system_parameter(db_session):
    _set_param(db_session, PARAM_DEEMED_INSURANCE_PCT, "1.0")
    res = CargoInsuranceService(db_session).calculate_insurance(
        InsuranceCalculationInput(
            invoice_value=10000.0,
            freight_cost=2000.0,
            currency="USD",
            exchange_rate=50.0,
            is_uninsured=True,
        )
    )
    assert res.deemed_insurance_rate == 0.01
    assert res.deemed_insurance_amount_egp == 6000.0


# =============================================================================
# Rule 4: Boundary cases (rate = 0, freight = 0, non-EGP approved FX rate)
# =============================================================================


def test_rule4_boundary_rate_zero(db_session):
    imp_file, _, _, _ = _seed_tariff_and_shipment(db_session, code="IMP-R4-ZERO-RATE")
    _seed_awarded_freight(db_session, imp_file.import_file_id, cost_usd=2000.0)
    _set_param(db_session, PARAM_DEEMED_INSURANCE_PCT, "0")

    sim_customs = simulate_import_file_customs_duty_service(db_session, imp_file.import_file_id)
    assert sim_customs.breakdown.insurance_egp == Decimal("0.00")
    assert sim_customs.breakdown.cif_total_egp == Decimal("600000.00")

    sim_landed = simulate_estimated_landed_cost_service(db_session, imp_file.import_file_id)
    assert sim_landed.total_insurance_egp == 0.0


def test_rule4_boundary_freight_zero(db_session):
    _seed_tariff_and_shipment(db_session, code="IMP-R4-ZERO-FRT")
    req = MultiItemCustomsEstimateRequest(
        currency="USD",
        exchange_rate=Decimal("50.00"),
        freight_egp=Decimal("0.00"),
        insurance_egp=Decimal("0.00"),
        has_freight_document=True,
        has_insurance_document=False,
        deemed_insurance_rate=Decimal("0.005"),
        lines=[
            MultiItemCustomsEstimateLine(
                line_no=1,
                hs_code="8536410000",
                value_fc=Decimal("10000.00"),
            )
        ],
    )
    res = estimate_multi_item_customs_duty_service(db_session, req)
    assert res.freight_egp == Decimal("0.00")
    assert res.insurance_egp == Decimal("2500.00")
    assert res.cif_total_egp == Decimal("502500.00")


def test_rule4_boundary_non_egp_currency_uses_approved_exchange_rate(db_session):
    _seed_tariff_and_shipment(db_session, code="IMP-R4-EUR", currency_code="EUR")

    # Customs engine resolves approved EUR customs_rate = 54.50 when exchange_rate is omitted
    req = MultiItemCustomsEstimateRequest(
        currency="EUR",
        exchange_rate=None,
        freight_egp=Decimal("0.00"),
        insurance_egp=Decimal("0.00"),
        has_freight_document=True,
        has_insurance_document=False,
        deemed_insurance_rate=Decimal("0.005"),
        lines=[
            MultiItemCustomsEstimateLine(
                line_no=1,
                hs_code="8536410000",
                value_fc=Decimal("10000.00"),
            )
        ],
    )
    customs_res = estimate_multi_item_customs_duty_service(db_session, req)
    assert customs_res.exchange_rate == Decimal("54.50")
    assert customs_res.fob_value_egp == Decimal("545000.00")
    assert customs_res.insurance_egp == Decimal("2725.00")
    assert customs_res.cif_total_egp == Decimal("547725.00")

    # Cargo insurance service resolves approved EUR rate when exchange_rate is omitted (not 1.0)
    ins_res = CargoInsuranceService(db_session).calculate_insurance(
        InsuranceCalculationInput(
            invoice_value=10000.0,
            freight_cost=0.0,
            currency="EUR",
            exchange_rate=None,
            is_uninsured=True,
        )
    )
    assert ins_res.invoice_egp == 550000.0
    assert ins_res.cif_value_egp == 550000.0


def test_incoterm_normalization_and_insurance_included_rules():
    from modules.common import (
        INCOTERM_ALIASES,
        INSURANCE_INCLUDED_INCOTERMS,
        blank_freight_with_importer_pays,
        is_insurance_included,
        normalize_incoterm,
    )

    assert set(INSURANCE_INCLUDED_INCOTERMS) == {"CIF", "CIP"}
    assert INCOTERM_ALIASES["EXFACTORY"] == "EXW"
    assert normalize_incoterm("exfactory") == "EXW"
    assert normalize_incoterm("EX FACTORY") == "EXW"
    assert normalize_incoterm("  ex   factory ") == "EXW"
    assert normalize_incoterm("ex-factory") == "EXW"
    assert normalize_incoterm("EX - FACTORY") == "EXW"
    assert normalize_incoterm(" C&F ") == "CFR"
    assert normalize_incoterm("C & F") == "CFR"
    assert normalize_incoterm(" c  &  f ") == "CFR"
    assert normalize_incoterm("dat") == "DPU"
    assert normalize_incoterm("exw") == "EXW"
    assert is_insurance_included("cif") is True
    assert is_insurance_included("CIP") is True
    for non_ins in (
        "EXW", "EXFACTORY", "EX FACTORY", "EX-FACTORY",
        "FOB", "CFR", "C&F", "C & F", "DAP", "DPU", "DAT", "DDP",
    ):
        assert is_insurance_included(non_ins) is False
    for imp_pays in ("EXFACTORY", "EX FACTORY", "EX-FACTORY"):
        assert blank_freight_with_importer_pays(imp_pays, None) is True
