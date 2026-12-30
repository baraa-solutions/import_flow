"""Independent Decimal oracle verification for CIF, deemed insurance, and freight rules (S1..S8 + edge cases)."""

from datetime import date, timedelta
from decimal import Decimal, ROUND_FLOOR, ROUND_HALF_UP
from typing import Dict, List, Optional

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base
from modules.cargo_insurance.schemas import CargoInsuranceCertificateCreate
from modules.cargo_insurance.service import CargoInsuranceService
from modules.common.system_parameters import SystemParameter, seed_default_parameters
from modules.currencies.model import Currency, ExchangeRate
from modules.customs_tariff.model import CustomsTariff, FeeCode
from modules.customs_tariff.schemas import (
    CustomsTariffCreate,
    ImportFileCustomsSimulationRequest,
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


# =============================================================================
# Independent Pure-Decimal Oracle (ZERO imports from modules/)
# =============================================================================

_EXPORTER_PAYS_FREIGHT_INCOTERMS = {"CIF", "CFR", "CPT", "CIP", "DDP", "DAP", "DPU"}
_INSURANCE_INCLUDED_INCOTERMS = {"CIF", "CIP"}
_INCOTERM_ALIASES = {
    "EXFACTORY": "EXW",
    "C&F": "CFR",
    "DAT": "DPU",
}


def _normalize_oracle_incoterm(incoterm_code: str) -> str:
    cleaned = " ".join((incoterm_code or "FOB").strip().upper().split())
    compact = cleaned.replace("-", "").replace(" ", "")
    if compact in _INCOTERM_ALIASES:
        return _INCOTERM_ALIASES[compact]
    return _INCOTERM_ALIASES.get(cleaned, cleaned)


def _r2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _allocate_remainder_to_last(total: Decimal, weights: List[Decimal]) -> List[Decimal]:
    """Pure-Decimal remainder-to-last-eligible-positive-item allocator (matches M4 policy, zero modules/ imports)."""
    target = _r2(total)
    total_w = sum(weights)
    if total_w <= Decimal("0.00"):
        return [Decimal("0.00")] * len(weights)
    shares = [(w / total_w) * target for w in weights]
    bases = [s.quantize(Decimal("0.01"), rounding=ROUND_FLOOR) for s in shares]
    diff = target - sum(bases)
    cents = int((diff * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if cents > 0:
        pos_indices = [i for i, w in enumerate(weights) if w > Decimal("0.00")]
        sink_idx = pos_indices[-1] if pos_indices else (len(weights) - 1)
        bases[sink_idx] += Decimal(cents) * Decimal("0.01")
    elif cents < 0:
        remaining = -cents
        for i in range(len(weights) - 1, -1, -1):
            if remaining == 0:
                break
            avail = int((bases[i] * Decimal("100")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
            if weights[i] >= Decimal("0.00") and avail > 0:
                take = min(remaining, avail)
                bases[i] -= Decimal(take) * Decimal("0.01")
                remaining -= take
    return [_r2(b) for b in bases]


def compute_cif_oracle(
    *,
    exchange_rate: Decimal,
    lines: List[Dict[str, Decimal]],
    has_freight_document: bool,
    actual_freight_egp: Decimal,
    deemed_freight_rate: Decimal = Decimal("0.020"),
    has_valid_issued_cert: bool = False,
    actual_cert_premium_egp: Decimal = Decimal("0.00"),
    deemed_insurance_pct: Decimal = Decimal("1.0"),
    flat_extra_fees_egp: Decimal = Decimal("0.00"),
    other_logistics_costs_egp: Decimal = Decimal("0.00"),
    incoterm_code: str = "FOB",
) -> Dict[str, object]:
    """Pure Decimal oracle implementing the approved CIF & customs duty rule without importing modules/."""
    _ = other_logistics_costs_egp  # Explicitly excluded from CIF base
    total_fc = sum((l["value_fc"] for l in lines), Decimal("0.00"))
    goods_value_egp = _r2(total_fc * exchange_rate)

    inco = _normalize_oracle_incoterm(incoterm_code)
    if inco in _EXPORTER_PAYS_FREIGHT_INCOTERMS and actual_freight_egp <= Decimal("0.00"):
        freight_egp = Decimal("0.00")
        freight_source = "actual"
    elif has_freight_document and actual_freight_egp >= Decimal("0.00"):
        freight_egp = _r2(actual_freight_egp)
        freight_source = "actual"
    else:
        freight_egp = _r2(goods_value_egp * deemed_freight_rate)
        freight_source = "deemed"

    rate = deemed_insurance_pct / Decimal("100")
    if inco in _INSURANCE_INCLUDED_INCOTERMS:
        # D1 + D3: CIF/CIP price already includes insurance; no deemed insurance and issued certs are excluded from customs base
        insurance_egp = Decimal("0.00")
        insurance_source = "actual"
        landed_insurance_egp = (
            _r2(actual_cert_premium_egp)
            if (has_valid_issued_cert and actual_cert_premium_egp > Decimal("0.00"))
            else Decimal("0.00")
        )
    elif has_valid_issued_cert and actual_cert_premium_egp > Decimal("0.00"):
        insurance_egp = _r2(actual_cert_premium_egp)
        insurance_source = "actual"
        landed_insurance_egp = insurance_egp
    else:
        insurance_egp = _r2((goods_value_egp + freight_egp) * rate)
        insurance_source = "deemed"
        landed_insurance_egp = insurance_egp

    cif_total_egp = goods_value_egp + freight_egp + insurance_egp
    weights = [l["value_fc"] for l in lines]
    alloc_if = _allocate_remainder_to_last(insurance_egp + freight_egp, weights)

    line_results = []
    total_duty = Decimal("0.00")
    total_sched = Decimal("0.00")
    total_vat = Decimal("0.00")
    total_svc = Decimal("0.00")
    total_dev = Decimal("0.00")
    total_imp = Decimal("0.00")

    for idx, line in enumerate(lines):
        line_goods_egp = _r2(line["value_fc"] * exchange_rate)
        line_cif = line_goods_egp + alloc_if[idx]
        duty = _r2(line_cif * (line["duty_rate"] / Decimal("100")))
        sched = _r2(line_cif * (line["sched_rate"] / Decimal("100")))
        svc = _r2(line_cif * (line["svc_rate"] / Decimal("100")))
        dev = _r2(line_cif * (line.get("dev_rate", Decimal("0.00")) / Decimal("100")))
        imp_fee = _r2(line_cif * (line.get("imp_rate", Decimal("0.00")) / Decimal("100")))
        vat_base = line_cif + duty
        vat = _r2(vat_base * (line["vat_rate"] / Decimal("100")))

        total_duty += duty
        total_sched += sched
        total_vat += vat
        total_svc += svc
        total_dev += dev
        total_imp += imp_fee
        line_results.append(
            {
                "line_no": line["line_no"],
                "cif_egp": line_cif,
                "duty_egp": duty,
                "sched_egp": sched,
                "vat_base_egp": vat_base,
                "vat_egp": vat,
                "svc_egp": svc,
            }
        )

    items_taxes_total = total_duty + total_sched + total_vat + total_svc + total_dev + total_imp
    grand_total_payable = items_taxes_total + _r2(flat_extra_fees_egp)

    return {
        "goods_value_egp": goods_value_egp,
        "freight_egp": freight_egp,
        "freight_source": freight_source,
        "insurance_egp": insurance_egp,
        "landed_insurance_egp": landed_insurance_egp,
        "insurance_source": insurance_source,
        "cif_total_egp": cif_total_egp,
        "total_duty_egp": total_duty,
        "total_schedule_tax_egp": total_sched,
        "total_vat_egp": total_vat,
        "total_service_fee_egp": total_svc,
        "items_taxes_total_egp": items_taxes_total,
        "grand_total_payable_egp": grand_total_payable,
        "lines": line_results,
    }


# =============================================================================
# Test Fixture & Seed Helpers
# =============================================================================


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
    db.add_all(
        [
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
        ]
    )
    usd = Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True)
    egp = Currency(currency_code="EGP", currency_name="Egyptian Pound", currency_symbol="EGP", is_active=True)
    db.add_all([usd, egp])
    db.flush()
    db.add(
        ExchangeRate(
            currency_id=usd.currency_id,
            commercial_rate=Decimal("50.00"),
            customs_rate=Decimal("50.00"),
            effective_date=date(2025, 1, 1),
            is_active=True,
        )
    )
    db.commit()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)


FLAT_FEES_EGP = Decimal("4538.00")  # 1081 + 3457


def _set_deemed_pct(db, value: str) -> None:
    row = db.query(SystemParameter).filter(SystemParameter.param_key == PARAM_DEEMED_INSURANCE_PCT).first()
    if row:
        row.param_value = value
        row.is_active = True
    else:
        db.add(SystemParameter(param_key=PARAM_DEEMED_INSURANCE_PCT, param_value=value, is_active=True))
    db.commit()


def _seed_tariff(
    db,
    hs_code: str,
    *,
    duty_rate: Decimal,
    vat_rate: Decimal,
    sched_rate: Decimal = Decimal("0.00"),
    svc_rate: Decimal = Decimal("1.00"),
):
    existing = db.query(CustomsTariff).filter(CustomsTariff.hs_code == hs_code).first()
    if existing:
        return existing
    return create_tariff_service(
        db,
        CustomsTariffCreate(
            hs_code=hs_code,
            hs_description=f"Tariff {hs_code}",
            customs_duty_rate=duty_rate,
            vat_rate=vat_rate,
            schedule_tax_rate=sched_rate,
            development_fee_rate=Decimal("0.00"),
            import_fee_rate=Decimal("0.00"),
            customs_service_fee_rate=svc_rate,
        ),
    )


def _seed_shipment_lines(
    db,
    *,
    code: str,
    currency_code: str,
    incoterm_code: str,
    lines_spec: List[Dict[str, Decimal]],
):
    inco = db.query(Incoterm).filter(Incoterm.incoterm_code == incoterm_code).first()
    if not inco:
        inco = Incoterm(incoterm_code=incoterm_code, incoterm_name=incoterm_code, is_active=True)
        db.add(inco)
        db.flush()

    supplier = db.query(Supplier).filter(Supplier.supplier_code == "SUP-ORACLE-01").first()
    if not supplier:
        supplier = Supplier(
            supplier_code="SUP-ORACLE-01",
            company_name="Global Oracle Supplier",
            supplier_type="Manufacturer",
            registration_type="CargoX",
            foreign_exporter_id="EXP-OR-01",
            foreign_exporter_country="Germany",
            foreign_exporter_country_code="DE",
            address="Germany",
            is_active=True,
        )
        db.add(supplier)
        db.flush()

    project = Project(
        project_code=f"PRJ-{code}",
        project_name=f"Project {code}",
        project_owner="tester",
        company_id=1,
        supplier_id=supplier.supplier_id,
        incoterm_id=inco.incoterm_id,
        is_active=True,
    )
    db.add(project)
    db.flush()

    total_fc = float(sum((l["value_fc"] for l in lines_spec), Decimal("0.00")))
    ccy = db.query(Currency).filter(Currency.currency_code == currency_code).one()
    imp_file = ImportFile(
        import_file_code=code,
        company_id=1,
        company_name="Al Sorour Trading",
        supplier_id=supplier.supplier_id,
        supplier_name="Global Oracle Supplier",
        shipment_mode="Sea FCL",
        incoterm_code=incoterm_code,
        estimated_cost=total_fc,
        estimated_cost_currency=currency_code,
        hs_code=lines_spec[0]["hs_code"],
        status="Open",
        is_uninsured=False,
        is_active=True,
    )
    db.add(imp_file)
    db.flush()

    po = PurchaseOrder(
        po_number=f"PO-{code}",
        import_file_id=imp_file.import_file_id,
        project_id=project.project_id,
        company_id=1,
        supplier_id=supplier.supplier_id,
        incoterm_id=inco.incoterm_id,
        currency_id=ccy.currency_id,
        total_amount_fob=total_fc,
        country_of_origin="CN",
        status="Approved",
        is_active=True,
    )
    db.add(po)
    db.flush()

    for idx, line in enumerate(lines_spec, start=1):
        tariff = _seed_tariff(
            db,
            line["hs_code"],
            duty_rate=line["duty_rate"],
            vat_rate=line["vat_rate"],
            sched_rate=line["sched_rate"],
            svc_rate=line["svc_rate"],
        )
        val_fc = float(line["value_fc"])
        db.add(
            POLineItem(
                po_id=po.po_id,
                item_code=f"ITM-{code}-{idx:02d}",
                main_description=f"Item {idx}",
                description_en=f"Item {idx}",
                description_ar=f"صنف {idx}",
                tariff_id=tariff.tariff_id,
                quantity=1.0,
                unit_price=val_fc,
                total_price=val_fc,
                gross_weight_kg=100.0,
                total_cbm=1.0,
                country_of_origin="CN",
            )
        )
    db.commit()
    return imp_file


def _seed_awarded_freight(db, import_file_id: int, cost: float, currency_code: str = "USD"):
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
    db.add(rfq)
    db.flush()
    quote = FreightQuotationItem(
        rfq_id=rfq.rfq_id,
        provider_id=1,
        provider_name="Maersk Line",
        ocean_freight_cost=cost,
        total_cost=cost,
        currency_code=currency_code,
        sailing_date=date.today(),
        estimated_arrival_date=date.today() + timedelta(days=20),
        transit_days=20,
        is_awarded=True,
    )
    db.add(quote)
    db.flush()
    rfq.selected_quotation_id = quote.quotation_id
    db.commit()


def _create_cert(
    db,
    import_file_id: int,
    *,
    status: str = "ISSUED",
    is_uninsured: bool = False,
    other_logistics_costs: float = 0.0,
    net_premium_egp: float = 2000.0,
):
    svc = CargoInsuranceService(db)
    cert = svc.create_certificate(
        CargoInsuranceCertificateCreate(
            import_file_id=import_file_id,
            insured_entity_name="Al Sorour Co",
            insurance_company_name="Delta Insurance",
            port_of_loading="Shanghai",
            port_of_discharge="Alexandria",
            currency="USD",
            exchange_rate=50.0,
            invoice_value=10000.0,
            freight_cost=2000.0,
            other_logistics_costs=other_logistics_costs,
            is_uninsured=is_uninsured,
            net_premium_egp=net_premium_egp,
            stamp_duty_rate=0.055,
            supervisory_fee_rate=0.009,
            specific_tax_egp=3.0,
            issuance_fee_egp=50.0,
        )
    )
    if status == "ISSUED":
        cert = svc.issue_certificate(cert.certificate_id)
    elif status == "CANCELLED":
        cert = svc.issue_certificate(cert.certificate_id)
        cert.status = "CANCELLED"
        db.commit()
        db.refresh(cert)
    return cert


def _assert_matches_estimate(res, oracle: Dict[str, object]) -> None:
    assert res.fob_value_egp == oracle["goods_value_egp"]
    assert res.freight_egp == oracle["freight_egp"]
    assert res.freight_source == oracle["freight_source"]
    assert res.insurance_egp == oracle["insurance_egp"]
    assert res.insurance_source == oracle["insurance_source"]
    assert res.cif_total_egp == oracle["cif_total_egp"]
    assert res.total_duty_egp == oracle["total_duty_egp"]
    assert res.total_schedule_tax_egp == oracle["total_schedule_tax_egp"]
    assert res.total_vat_egp == oracle["total_vat_egp"]
    assert res.total_customs_service_fee_egp == oracle["total_service_fee_egp"]
    assert res.items_taxes_total_egp == oracle["items_taxes_total_egp"]
    assert res.grand_total_payable_egp == oracle["grand_total_payable_egp"]
    for actual_line, exp_line in zip(res.lines, oracle["lines"]):
        assert actual_line.cif_value_egp == exp_line["cif_egp"]
        assert actual_line.duty_egp == exp_line["duty_egp"]
        assert actual_line.schedule_tax_egp == exp_line["sched_egp"]
        assert actual_line.vat_base_egp == exp_line["vat_base_egp"]
        assert actual_line.vat_egp == exp_line["vat_egp"]
        assert actual_line.customs_service_fee_egp == exp_line["svc_egp"]


def _assert_matches_landed_cost(res, oracle: Dict[str, object], *, allow_missing_freight_header: bool = False) -> None:
    assert res.total_fob_egp == float(oracle["goods_value_egp"])
    if not allow_missing_freight_header:
        assert res.total_freight_egp == float(oracle["freight_egp"])
    expected_ins = oracle.get("landed_insurance_egp", oracle["insurance_egp"])
    assert res.total_insurance_egp == float(expected_ins)
    assert res.total_customs_duty_egp == float(oracle["total_duty_egp"])
    expected_vat_and_fees = float(oracle["items_taxes_total_egp"] - oracle["total_duty_egp"])
    assert res.total_vat_and_fees_egp == expected_vat_and_fees
    assert res.total_customs_and_taxes_egp == float(oracle["items_taxes_total_egp"])


SINGLE_LINE_10K = [
    {
        "line_no": 1,
        "hs_code": "8536410000",
        "value_fc": Decimal("10000.00"),
        "duty_rate": Decimal("10.00"),
        "vat_rate": Decimal("14.00"),
        "sched_rate": Decimal("0.00"),
        "svc_rate": Decimal("1.00"),
    }
]

SINGLE_LINE_500K_EGP = [
    {
        "line_no": 1,
        "hs_code": "8536410000",
        "value_fc": Decimal("500000.00"),
        "duty_rate": Decimal("10.00"),
        "vat_rate": Decimal("14.00"),
        "sched_rate": Decimal("0.00"),
        "svc_rate": Decimal("1.00"),
    }
]

MULTI_LINES_MIXED = [
    {
        "line_no": 1,
        "hs_code": "8471300000",
        "value_fc": Decimal("4000.00"),
        "duty_rate": Decimal("5.00"),
        "vat_rate": Decimal("14.00"),
        "sched_rate": Decimal("0.00"),
        "svc_rate": Decimal("1.00"),
    },
    {
        "line_no": 2,
        "hs_code": "8504409000",
        "value_fc": Decimal("6000.00"),
        "duty_rate": Decimal("10.00"),
        "vat_rate": Decimal("14.00"),
        "sched_rate": Decimal("5.00"),
        "svc_rate": Decimal("1.00"),
    },
    {
        "line_no": 3,
        "hs_code": "8517620000",
        "value_fc": Decimal("3333.33"),
        "duty_rate": Decimal("20.00"),
        "vat_rate": Decimal("5.00"),
        "sched_rate": Decimal("10.00"),
        "svc_rate": Decimal("1.00"),
    },
]


# =============================================================================
# Oracle Scenarios S1..S8 + Extra Cases
# =============================================================================


def test_s1_no_cert_egp_default_1pct(db_session):
    imp = _seed_shipment_lines(db_session, code="IMP-S1", currency_code="EGP", incoterm_code="FOB", lines_spec=SINGLE_LINE_500K_EGP)
    _seed_awarded_freight(db_session, imp.import_file_id, cost=100000.0, currency_code="EGP")

    oracle = compute_cif_oracle(
        exchange_rate=Decimal("1.00"),
        lines=SINGLE_LINE_500K_EGP,
        has_freight_document=True,
        actual_freight_egp=Decimal("100000.00"),
        flat_extra_fees_egp=FLAT_FEES_EGP,
    )

    est = estimate_multi_item_customs_duty_service(
        db_session,
        MultiItemCustomsEstimateRequest(
            currency="EGP",
            exchange_rate=Decimal("1.00"),
            freight_egp=Decimal("100000.00"),
            insurance_egp=Decimal("0.00"),
            has_freight_document=True,
            has_insurance_document=False,
            lines=[MultiItemCustomsEstimateLine(line_no=1, hs_code="8536410000", value_fc=Decimal("500000.00"))],
        ),
    )
    _assert_matches_estimate(est, oracle)

    sim = simulate_import_file_customs_duty_service(db_session, imp.import_file_id)
    _assert_matches_estimate(sim.breakdown, oracle)

    lc = simulate_estimated_landed_cost_service(db_session, imp.import_file_id)
    _assert_matches_landed_cost(lc, oracle)


def test_s2_no_cert_usd_rate50(db_session):
    imp = _seed_shipment_lines(db_session, code="IMP-S2", currency_code="USD", incoterm_code="FOB", lines_spec=SINGLE_LINE_10K)
    _seed_awarded_freight(db_session, imp.import_file_id, cost=2000.0, currency_code="USD")

    oracle = compute_cif_oracle(
        exchange_rate=Decimal("50.00"),
        lines=SINGLE_LINE_10K,
        has_freight_document=True,
        actual_freight_egp=Decimal("100000.00"),
        flat_extra_fees_egp=FLAT_FEES_EGP,
    )

    est = estimate_multi_item_customs_duty_service(
        db_session,
        MultiItemCustomsEstimateRequest(
            currency="USD",
            exchange_rate=Decimal("50.00"),
            freight_egp=Decimal("100000.00"),
            insurance_egp=Decimal("0.00"),
            has_freight_document=True,
            has_insurance_document=False,
            lines=[MultiItemCustomsEstimateLine(line_no=1, hs_code="8536410000", value_fc=Decimal("10000.00"))],
        ),
    )
    _assert_matches_estimate(est, oracle)

    sim = simulate_import_file_customs_duty_service(db_session, imp.import_file_id)
    _assert_matches_estimate(sim.breakdown, oracle)

    lc = simulate_estimated_landed_cost_service(db_session, imp.import_file_id)
    _assert_matches_landed_cost(lc, oracle)


def test_s3_issued_cert_adopted(db_session):
    imp = _seed_shipment_lines(db_session, code="IMP-S3", currency_code="USD", incoterm_code="FOB", lines_spec=SINGLE_LINE_10K)
    _seed_awarded_freight(db_session, imp.import_file_id, cost=2000.0, currency_code="USD")
    cert = _create_cert(db_session, imp.import_file_id, status="ISSUED", net_premium_egp=2000.0)
    premium = Decimal(str(round(cert.total_premium_egp, 2)))
    assert premium == Decimal("2181.00")

    oracle = compute_cif_oracle(
        exchange_rate=Decimal("50.00"),
        lines=SINGLE_LINE_10K,
        has_freight_document=True,
        actual_freight_egp=Decimal("100000.00"),
        has_valid_issued_cert=True,
        actual_cert_premium_egp=premium,
        flat_extra_fees_egp=FLAT_FEES_EGP,
    )

    est = estimate_multi_item_customs_duty_service(
        db_session,
        MultiItemCustomsEstimateRequest(
            currency="USD",
            exchange_rate=Decimal("50.00"),
            freight_egp=Decimal("100000.00"),
            insurance_egp=premium,
            has_freight_document=True,
            has_insurance_document=True,
            lines=[MultiItemCustomsEstimateLine(line_no=1, hs_code="8536410000", value_fc=Decimal("10000.00"))],
        ),
    )
    _assert_matches_estimate(est, oracle)

    sim = simulate_import_file_customs_duty_service(db_session, imp.import_file_id)
    _assert_matches_estimate(sim.breakdown, oracle)

    lc = simulate_estimated_landed_cost_service(db_session, imp.import_file_id)
    _assert_matches_landed_cost(lc, oracle)


@pytest.mark.parametrize("cert_case", ["DRAFT", "CANCELLED", "UNINSURED"])
def test_s4_non_adopted_certificates_fallback_to_deemed(db_session, cert_case):
    imp = _seed_shipment_lines(
        db_session, code=f"IMP-S4-{cert_case}", currency_code="USD", incoterm_code="FOB", lines_spec=SINGLE_LINE_10K
    )
    _seed_awarded_freight(db_session, imp.import_file_id, cost=2000.0, currency_code="USD")
    if cert_case == "DRAFT":
        _create_cert(db_session, imp.import_file_id, status="DRAFT")
    elif cert_case == "CANCELLED":
        _create_cert(db_session, imp.import_file_id, status="CANCELLED")
    else:
        _create_cert(db_session, imp.import_file_id, status="ISSUED", is_uninsured=True)

    oracle = compute_cif_oracle(
        exchange_rate=Decimal("50.00"),
        lines=SINGLE_LINE_10K,
        has_freight_document=True,
        actual_freight_egp=Decimal("100000.00"),
        has_valid_issued_cert=False,
        flat_extra_fees_egp=FLAT_FEES_EGP,
    )

    est = estimate_multi_item_customs_duty_service(
        db_session,
        MultiItemCustomsEstimateRequest(
            currency="USD",
            exchange_rate=Decimal("50.00"),
            freight_egp=Decimal("100000.00"),
            insurance_egp=Decimal("0.00"),
            has_freight_document=True,
            has_insurance_document=False,
            lines=[MultiItemCustomsEstimateLine(line_no=1, hs_code="8536410000", value_fc=Decimal("10000.00"))],
        ),
    )
    _assert_matches_estimate(est, oracle)

    sim = simulate_import_file_customs_duty_service(db_session, imp.import_file_id)
    _assert_matches_estimate(sim.breakdown, oracle)

    lc = simulate_estimated_landed_cost_service(db_session, imp.import_file_id)
    _assert_matches_landed_cost(lc, oracle)


def test_s5_deemed_rate_zero(db_session):
    imp = _seed_shipment_lines(db_session, code="IMP-S5", currency_code="USD", incoterm_code="FOB", lines_spec=SINGLE_LINE_10K)
    _seed_awarded_freight(db_session, imp.import_file_id, cost=2000.0, currency_code="USD")
    _set_deemed_pct(db_session, "0")

    oracle = compute_cif_oracle(
        exchange_rate=Decimal("50.00"),
        lines=SINGLE_LINE_10K,
        has_freight_document=True,
        actual_freight_egp=Decimal("100000.00"),
        deemed_insurance_pct=Decimal("0"),
        flat_extra_fees_egp=FLAT_FEES_EGP,
    )

    est = estimate_multi_item_customs_duty_service(
        db_session,
        MultiItemCustomsEstimateRequest(
            currency="USD",
            exchange_rate=Decimal("50.00"),
            freight_egp=Decimal("100000.00"),
            insurance_egp=Decimal("0.00"),
            has_freight_document=True,
            has_insurance_document=False,
            lines=[MultiItemCustomsEstimateLine(line_no=1, hs_code="8536410000", value_fc=Decimal("10000.00"))],
        ),
    )
    _assert_matches_estimate(est, oracle)

    sim = simulate_import_file_customs_duty_service(db_session, imp.import_file_id)
    _assert_matches_estimate(sim.breakdown, oracle)

    lc = simulate_estimated_landed_cost_service(db_session, imp.import_file_id)
    _assert_matches_landed_cost(lc, oracle)


def test_s6_freight_zero_with_doc(db_session):
    imp = _seed_shipment_lines(db_session, code="IMP-S6", currency_code="USD", incoterm_code="FOB", lines_spec=SINGLE_LINE_10K)

    oracle = compute_cif_oracle(
        exchange_rate=Decimal("50.00"),
        lines=SINGLE_LINE_10K,
        has_freight_document=True,
        actual_freight_egp=Decimal("0.00"),
        flat_extra_fees_egp=FLAT_FEES_EGP,
    )

    est = estimate_multi_item_customs_duty_service(
        db_session,
        MultiItemCustomsEstimateRequest(
            currency="USD",
            exchange_rate=Decimal("50.00"),
            freight_egp=Decimal("0.00"),
            insurance_egp=Decimal("0.00"),
            has_freight_document=True,
            has_insurance_document=False,
            lines=[MultiItemCustomsEstimateLine(line_no=1, hs_code="8536410000", value_fc=Decimal("10000.00"))],
        ),
    )
    _assert_matches_estimate(est, oracle)

    sim = simulate_import_file_customs_duty_service(
        db_session,
        imp.import_file_id,
        ImportFileCustomsSimulationRequest(freight_egp=Decimal("0.00")),
    )
    _assert_matches_estimate(sim.breakdown, oracle)

    from modules.financial_settlement.schemas import EstimatedLandedCostSimulationRequest

    lc = simulate_estimated_landed_cost_service(
        db_session,
        imp.import_file_id,
        EstimatedLandedCostSimulationRequest(freight_amount_egp_override=0.0),
    )
    _assert_matches_landed_cost(lc, oracle)


def test_s7_other_logistics_costs_excluded(db_session):
    imp = _seed_shipment_lines(db_session, code="IMP-S7", currency_code="USD", incoterm_code="FOB", lines_spec=SINGLE_LINE_10K)
    _seed_awarded_freight(db_session, imp.import_file_id, cost=2000.0, currency_code="USD")
    cert = _create_cert(
        db_session,
        imp.import_file_id,
        status="ISSUED",
        other_logistics_costs=4000.0,
        net_premium_egp=2000.0,
    )
    premium = Decimal(str(round(cert.total_premium_egp, 2)))

    oracle = compute_cif_oracle(
        exchange_rate=Decimal("50.00"),
        lines=SINGLE_LINE_10K,
        has_freight_document=True,
        actual_freight_egp=Decimal("100000.00"),
        has_valid_issued_cert=True,
        actual_cert_premium_egp=premium,
        other_logistics_costs_egp=Decimal("200000.00"),
        flat_extra_fees_egp=FLAT_FEES_EGP,
    )

    est = estimate_multi_item_customs_duty_service(
        db_session,
        MultiItemCustomsEstimateRequest(
            currency="USD",
            exchange_rate=Decimal("50.00"),
            freight_egp=Decimal("100000.00"),
            insurance_egp=premium,
            has_freight_document=True,
            has_insurance_document=True,
            lines=[MultiItemCustomsEstimateLine(line_no=1, hs_code="8536410000", value_fc=Decimal("10000.00"))],
        ),
    )
    _assert_matches_estimate(est, oracle)

    sim = simulate_import_file_customs_duty_service(db_session, imp.import_file_id)
    _assert_matches_estimate(sim.breakdown, oracle)

    from modules.financial_settlement.schemas import EstimatedLandedCostSimulationRequest

    lc = simulate_estimated_landed_cost_service(
        db_session,
        imp.import_file_id,
        EstimatedLandedCostSimulationRequest(other_expenses_egp_override=200000.0),
    )
    _assert_matches_landed_cost(lc, oracle)


def test_s8_multi_item_mixed_rates_half_up_precision(db_session):
    imp = _seed_shipment_lines(db_session, code="IMP-S8", currency_code="USD", incoterm_code="FOB", lines_spec=MULTI_LINES_MIXED)
    _seed_awarded_freight(db_session, imp.import_file_id, cost=2000.0, currency_code="USD")

    oracle = compute_cif_oracle(
        exchange_rate=Decimal("50.00"),
        lines=MULTI_LINES_MIXED,
        has_freight_document=True,
        actual_freight_egp=Decimal("100000.00"),
        flat_extra_fees_egp=FLAT_FEES_EGP,
    )
    assert oracle["insurance_egp"] == Decimal("7666.67")

    est = estimate_multi_item_customs_duty_service(
        db_session,
        MultiItemCustomsEstimateRequest(
            currency="USD",
            exchange_rate=Decimal("50.00"),
            freight_egp=Decimal("100000.00"),
            insurance_egp=Decimal("0.00"),
            has_freight_document=True,
            has_insurance_document=False,
            lines=[
                MultiItemCustomsEstimateLine(
                    line_no=l["line_no"], hs_code=l["hs_code"], value_fc=l["value_fc"]
                )
                for l in MULTI_LINES_MIXED
            ],
        ),
    )
    _assert_matches_estimate(est, oracle)

    sim = simulate_import_file_customs_duty_service(db_session, imp.import_file_id)
    _assert_matches_estimate(sim.breakdown, oracle)

    lc = simulate_estimated_landed_cost_service(db_session, imp.import_file_id)
    _assert_matches_landed_cost(lc, oracle)


def test_extra_freight_zero_without_doc_uses_deemed_freight(db_session):
    imp = _seed_shipment_lines(db_session, code="IMP-NOFRT", currency_code="USD", incoterm_code="FOB", lines_spec=SINGLE_LINE_10K)

    oracle = compute_cif_oracle(
        exchange_rate=Decimal("50.00"),
        lines=SINGLE_LINE_10K,
        has_freight_document=False,
        actual_freight_egp=Decimal("0.00"),
        flat_extra_fees_egp=FLAT_FEES_EGP,
    )

    est = estimate_multi_item_customs_duty_service(
        db_session,
        MultiItemCustomsEstimateRequest(
            currency="USD",
            exchange_rate=Decimal("50.00"),
            freight_egp=Decimal("0.00"),
            insurance_egp=Decimal("0.00"),
            has_freight_document=False,
            has_insurance_document=False,
            lines=[MultiItemCustomsEstimateLine(line_no=1, hs_code="8536410000", value_fc=Decimal("10000.00"))],
        ),
    )
    _assert_matches_estimate(est, oracle)

    sim = simulate_import_file_customs_duty_service(db_session, imp.import_file_id)
    _assert_matches_estimate(sim.breakdown, oracle)

    lc = simulate_estimated_landed_cost_service(db_session, imp.import_file_id)
    assert lc.freight_status == "MISSING"
    assert lc.total_freight_egp == 0.0
    assert any(m.code == "XCHK_EXW_FREIGHT_BLANK" for m in lc.messages)
    _assert_matches_landed_cost(lc, oracle, allow_missing_freight_header=True)


def test_extra_cif_contract_zero_freight_no_deemed(db_session):
    imp = _seed_shipment_lines(db_session, code="IMP-CIF-CONTRACT", currency_code="USD", incoterm_code="CIF", lines_spec=SINGLE_LINE_10K)

    oracle = compute_cif_oracle(
        exchange_rate=Decimal("50.00"),
        lines=SINGLE_LINE_10K,
        has_freight_document=True,
        actual_freight_egp=Decimal("0.00"),
        incoterm_code="CIF",
        flat_extra_fees_egp=FLAT_FEES_EGP,
    )

    sim = simulate_import_file_customs_duty_service(db_session, imp.import_file_id)
    _assert_matches_estimate(sim.breakdown, oracle)

    lc = simulate_estimated_landed_cost_service(db_session, imp.import_file_id)
    assert lc.freight_status == "NOT_APPLICABLE"
    _assert_matches_landed_cost(lc, oracle)


@pytest.mark.parametrize(
    "raw_incoterm,expected_freight_status,expect_zero_insurance",
    [
        ("EXW", "MISSING", False),
        ("EXFACTORY", "MISSING", False),
        ("FOB", "MISSING", False),
        ("CFR", "NOT_APPLICABLE", False),
        ("C&F", "NOT_APPLICABLE", False),
        ("CIF", "NOT_APPLICABLE", True),
        ("CIP", "NOT_APPLICABLE", True),
        ("DAT", "NOT_APPLICABLE", False),
        ("DPU", "NOT_APPLICABLE", False),
        ("DAP", "NOT_APPLICABLE", False),
        ("DDP", "NOT_APPLICABLE", False),
    ],
)
def test_incoterm_oracle_scenarios(
    db_session, raw_incoterm, expected_freight_status, expect_zero_insurance
):
    """D1/D2/D4 pure-Decimal oracle matrix across EXW, FOB, CFR, CIF, CIP, aliases, and D-terms."""
    large_line_100k = [
        {
            "line_no": 1,
            "hs_code": "8536410000",
            "value_fc": Decimal("100000.00"),
            "duty_rate": Decimal("10.00"),
            "vat_rate": Decimal("14.00"),
            "sched_rate": Decimal("0.00"),
            "svc_rate": Decimal("1.00"),
        }
    ]
    code_slug = raw_incoterm.replace("&", "AND")
    imp = _seed_shipment_lines(
        db_session,
        code=f"IMP-INCO-{code_slug}",
        currency_code="USD",
        incoterm_code=raw_incoterm,
        lines_spec=large_line_100k,
    )

    oracle = compute_cif_oracle(
        exchange_rate=Decimal("50.00"),
        lines=large_line_100k,
        has_freight_document=False,
        actual_freight_egp=Decimal("0.00"),
        incoterm_code=raw_incoterm,
        flat_extra_fees_egp=FLAT_FEES_EGP,
    )
    if expect_zero_insurance:
        assert oracle["insurance_egp"] == Decimal("0.00")

    est = estimate_multi_item_customs_duty_service(
        db_session,
        MultiItemCustomsEstimateRequest(
            currency="USD",
            exchange_rate=Decimal("50.00"),
            freight_egp=Decimal("0.00"),
            insurance_egp=Decimal("0.00"),
            has_freight_document=False,
            has_insurance_document=False,
            lines=[MultiItemCustomsEstimateLine(line_no=1, hs_code="8536410000", value_fc=Decimal("100000.00"))],
        ),
        incoterm=raw_incoterm,
    )
    _assert_matches_estimate(est, oracle)

    sim = simulate_import_file_customs_duty_service(db_session, imp.import_file_id)
    _assert_matches_estimate(sim.breakdown, oracle)

    lc = simulate_estimated_landed_cost_service(db_session, imp.import_file_id)
    assert lc.freight_status == expected_freight_status
    _assert_matches_landed_cost(
        lc,
        oracle,
        allow_missing_freight_header=(expected_freight_status == "MISSING"),
    )


@pytest.mark.parametrize("raw_incoterm", ["CIF", "CIP"])
def test_cif_cip_issued_cert_excluded_from_customs_kept_in_landed_cost(db_session, raw_incoterm):
    """D3: An issued insurance policy on CIF/CIP stays in landed cost and is excluded from customs base."""
    imp = _seed_shipment_lines(
        db_session,
        code=f"IMP-D3-{raw_incoterm}",
        currency_code="USD",
        incoterm_code=raw_incoterm,
        lines_spec=SINGLE_LINE_10K,
    )
    cert = _create_cert(db_session, imp.import_file_id, status="ISSUED", net_premium_egp=2000.0)
    premium = Decimal(str(round(cert.total_premium_egp, 2)))
    assert premium == Decimal("2181.00")

    oracle = compute_cif_oracle(
        exchange_rate=Decimal("50.00"),
        lines=SINGLE_LINE_10K,
        has_freight_document=False,
        actual_freight_egp=Decimal("0.00"),
        has_valid_issued_cert=True,
        actual_cert_premium_egp=premium,
        incoterm_code=raw_incoterm,
        flat_extra_fees_egp=FLAT_FEES_EGP,
    )
    assert oracle["insurance_egp"] == Decimal("0.00")
    assert oracle["landed_insurance_egp"] == Decimal("2181.00")

    est = estimate_multi_item_customs_duty_service(
        db_session,
        MultiItemCustomsEstimateRequest(
            currency="USD",
            exchange_rate=Decimal("50.00"),
            freight_egp=Decimal("0.00"),
            insurance_egp=premium,
            has_freight_document=False,
            has_insurance_document=True,
            lines=[MultiItemCustomsEstimateLine(line_no=1, hs_code="8536410000", value_fc=Decimal("10000.00"))],
        ),
        incoterm=raw_incoterm,
    )
    _assert_matches_estimate(est, oracle)

    sim = simulate_import_file_customs_duty_service(db_session, imp.import_file_id)
    _assert_matches_estimate(sim.breakdown, oracle)

    lc = simulate_estimated_landed_cost_service(db_session, imp.import_file_id)
    assert lc.total_insurance_egp == 2181.0
    _assert_matches_landed_cost(lc, oracle)


@pytest.mark.parametrize("raw_incoterm", ["CIF", "CIP"])
def test_cif_cip_no_docs_no_phantom_50k_insurance(db_session, raw_incoterm):
    """D1: 100,000 USD * 50 = 5,000,000 EGP CIF/CIP without docs must have 0.00 customs insurance (no +50,000 phantom)."""
    large_line_100k = [
        {
            "line_no": 1,
            "hs_code": "8536410000",
            "value_fc": Decimal("100000.00"),
            "duty_rate": Decimal("10.00"),
            "vat_rate": Decimal("14.00"),
            "sched_rate": Decimal("0.00"),
            "svc_rate": Decimal("1.00"),
        }
    ]
    imp = _seed_shipment_lines(
        db_session,
        code=f"IMP-NO50K-{raw_incoterm}",
        currency_code="USD",
        incoterm_code=raw_incoterm,
        lines_spec=large_line_100k,
    )
    sim = simulate_import_file_customs_duty_service(db_session, imp.import_file_id)
    assert sim.breakdown.insurance_egp == Decimal("0.00")
    assert sim.breakdown.cif_total_egp == Decimal("5000000.00")

    lc = simulate_estimated_landed_cost_service(db_session, imp.import_file_id)
    assert lc.total_insurance_egp == 0.0


@pytest.mark.parametrize("bad_pct", ["-5.0", "150.0"])
def test_extra_deemed_insurance_pct_clamped_across_engines(db_session, bad_pct):
    imp = _seed_shipment_lines(
        db_session,
        code=f"IMP-CLAMP-{bad_pct}",
        currency_code="USD",
        incoterm_code="FOB",
        lines_spec=SINGLE_LINE_10K,
    )
    _seed_awarded_freight(db_session, imp.import_file_id, cost=2000.0, currency_code="USD")
    _set_deemed_pct(db_session, bad_pct)

    # Out-of-range [0.0, 100.0] falls back to default 1.0% in all engines
    oracle = compute_cif_oracle(
        exchange_rate=Decimal("50.00"),
        lines=SINGLE_LINE_10K,
        has_freight_document=True,
        actual_freight_egp=Decimal("100000.00"),
        deemed_insurance_pct=Decimal("1.0"),
        flat_extra_fees_egp=FLAT_FEES_EGP,
    )

    sim = simulate_import_file_customs_duty_service(db_session, imp.import_file_id)
    _assert_matches_estimate(sim.breakdown, oracle)

    lc = simulate_estimated_landed_cost_service(db_session, imp.import_file_id)
    _assert_matches_landed_cost(lc, oracle)


@pytest.mark.parametrize(
    "raw_incoterm,expected_freight_egp,expected_insurance_egp",
    [
        ("CIF", "0.00", "0.00"),
        ("CIP", "0.00", "0.00"),
        ("DAP", "0.00", "5000.00"),
        ("DPU", "0.00", "5000.00"),
        ("DAT", "0.00", "5000.00"),
        ("DDP", "0.00", "5000.00"),
        ("EX FACTORY", "10000.00", "5100.00"),
        ("EX-FACTORY", "10000.00", "5100.00"),
        ("C & F", "0.00", "5000.00"),
    ],
)
def test_estimate_multi_schema_and_http_incoterm_path(
    db_session, raw_incoterm, expected_freight_egp, expected_insurance_egp
):
    """Schema + HTTP POST /api/v1/customs-tariff/estimate-multi respects request.incoterm (D1, D2)."""
    from fastapi.testclient import TestClient
    from database.database import get_db
    from main import app
    from modules.auth.security import create_access_token
    from modules.users.model import User

    _seed_tariff(db_session, "8536410000", duty_rate=Decimal("10.00"), vat_rate=Decimal("14.00"))
    oracle = compute_cif_oracle(
        exchange_rate=Decimal("50.00"),
        lines=SINGLE_LINE_10K,
        has_freight_document=False,
        actual_freight_egp=Decimal("0.00"),
        incoterm_code=raw_incoterm,
        flat_extra_fees_egp=FLAT_FEES_EGP,
    )
    assert str(oracle["freight_egp"]) == expected_freight_egp
    assert str(oracle["insurance_egp"]) == expected_insurance_egp

    req = MultiItemCustomsEstimateRequest(
        currency="USD",
        exchange_rate=Decimal("50.00"),
        freight_egp=Decimal("0.00"),
        insurance_egp=Decimal("0.00"),
        has_freight_document=False,
        has_insurance_document=False,
        incoterm=raw_incoterm,
        lines=[MultiItemCustomsEstimateLine(line_no=1, hs_code="8536410000", value_fc=Decimal("10000.00"))],
    )
    assert req.incoterm == raw_incoterm
    est = estimate_multi_item_customs_duty_service(db_session, req)
    _assert_matches_estimate(est, oracle)

    user = User(
        username=f"u_{raw_incoterm.replace(' ', '_').replace('&', 'A').replace('-', '_')}",
        email="est@test.com",
        full_name="Tester",
        hashed_password="x",
        role="ADMIN",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    token = create_access_token({"sub": str(user.user_id), "role": user.role})

    def _override_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_db
    try:
        client = TestClient(app)
        resp = client.post(
            "/api/v1/customs-tariff/estimate-multi",
            json={
                "currency": "USD",
                "exchange_rate": "50.00",
                "freight_egp": "0.00",
                "insurance_egp": "0.00",
                "has_freight_document": False,
                "has_insurance_document": False,
                "incoterm": raw_incoterm,
                "lines": [{"line_no": 1, "hs_code": "8536410000", "value_fc": "10000.00"}],
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert Decimal(str(body["freight_egp"])) == oracle["freight_egp"]
        assert Decimal(str(body["insurance_egp"])) == oracle["insurance_egp"]
        assert Decimal(str(body["cif_total_egp"])) == oracle["cif_total_egp"]
        assert Decimal(str(body["items_taxes_total_egp"])) == oracle["items_taxes_total_egp"]
    finally:
        app.dependency_overrides.clear()


def test_estimate_multi_http_cif_issued_cert_excluded_from_customs(db_session):
    """HTTP /estimate-multi with incoterm=CIF and issued insurance premium excludes it from customs base (D3)."""
    from fastapi.testclient import TestClient
    from database.database import get_db
    from main import app
    from modules.auth.security import create_access_token
    from modules.users.model import User

    _seed_tariff(db_session, "8536410000", duty_rate=Decimal("10.00"), vat_rate=Decimal("14.00"))
    oracle = compute_cif_oracle(
        exchange_rate=Decimal("50.00"),
        lines=SINGLE_LINE_10K,
        has_freight_document=False,
        actual_freight_egp=Decimal("0.00"),
        has_valid_issued_cert=True,
        actual_cert_premium_egp=Decimal("2181.00"),
        incoterm_code="CIF",
        flat_extra_fees_egp=FLAT_FEES_EGP,
    )
    assert oracle["insurance_egp"] == Decimal("0.00")

    user = User(
        username="u_cif_d3_http",
        email="d3@test.com",
        full_name="Tester",
        hashed_password="x",
        role="ADMIN",
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    token = create_access_token({"sub": str(user.user_id), "role": user.role})

    def _override_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_db
    try:
        client = TestClient(app)
        resp = client.post(
            "/api/v1/customs-tariff/estimate-multi",
            json={
                "currency": "USD",
                "exchange_rate": "50.00",
                "freight_egp": "0.00",
                "insurance_egp": "2181.00",
                "has_freight_document": False,
                "has_insurance_document": True,
                "incoterm": "CIF",
                "lines": [{"line_no": 1, "hs_code": "8536410000", "value_fc": "10000.00"}],
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert Decimal(str(body["insurance_egp"])) == Decimal("0.00")
        assert Decimal(str(body["cif_total_egp"])) == Decimal("500000.00")
        assert Decimal(str(body["items_taxes_total_egp"])) == oracle["items_taxes_total_egp"]
    finally:
        app.dependency_overrides.clear()


def test_landed_cost_missing_freight_reads_deemed_freight_pct_parameter(db_session):
    """GO-D4: Changing settlement.deemed_freight_pct (2% -> 5%) updates deemed insurance base without entering total_freight_egp or total_expenses_egp."""
    from modules.financial_settlement.landed_cost_simulation_service import PARAM_DEEMED_FREIGHT_PCT

    imp = _seed_shipment_lines(
        db_session,
        code="IMP-D4-PARAM5",
        currency_code="USD",
        incoterm_code="FOB",
        lines_spec=SINGLE_LINE_10K,
    )
    row = db_session.query(SystemParameter).filter(SystemParameter.param_key == PARAM_DEEMED_FREIGHT_PCT).first()
    if row:
        row.param_value = "5.0"
        row.is_active = True
    else:
        db_session.add(SystemParameter(param_key=PARAM_DEEMED_FREIGHT_PCT, param_value="5.0", is_active=True))
    db_session.commit()

    # Pure Decimal oracle with 5% deemed freight:
    # FOB = 500,000; deemed freight = 25,000; deemed insurance = (500,000 + 25,000) * 1% = 5,250.00
    oracle = compute_cif_oracle(
        exchange_rate=Decimal("50.00"),
        lines=SINGLE_LINE_10K,
        has_freight_document=False,
        actual_freight_egp=Decimal("0.00"),
        deemed_freight_rate=Decimal("0.050"),
        incoterm_code="FOB",
        flat_extra_fees_egp=FLAT_FEES_EGP,
    )
    assert oracle["freight_egp"] == Decimal("25000.00")
    assert oracle["insurance_egp"] == Decimal("5250.00")

    lc = simulate_estimated_landed_cost_service(db_session, imp.import_file_id)
    assert lc.freight_status == "MISSING"
    assert lc.total_freight_egp == 0.0
    assert any(m.code == "XCHK_EXW_FREIGHT_BLANK" for m in lc.messages)
    assert lc.total_insurance_egp == 5250.0
    _assert_matches_landed_cost(lc, oracle, allow_missing_freight_header=True)
    expected_expenses = round(
        0.0
        + lc.total_insurance_egp
        + lc.total_customs_and_taxes_egp
        + lc.total_clearance_and_port_egp
        + lc.total_inland_transport_egp
        + lc.total_other_expenses_egp,
        2,
    )
    assert lc.total_expenses_egp == expected_expenses
