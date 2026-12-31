"""
Unit Tests for Logistics Invoice Tax Remediation (BLK-01 & BLK-02)
===================================================================
Verifies:
1. Canonical percentage representation for VAT_STANDARD_RATE (14.0%) and WHT (1.0%).
2. seed_default_parameters updates VAT_STANDARD_RATE if and only if stored exactly as "0.14".
3. get_prefill_lines emits 14.0% for VAT and 1.0% for WHT on professional fee lines.
4. Invoice math: 10,000 EGP invoice produces exactly 1,400.0 EGP VAT and 100.0 EGP WHT.
"""

from datetime import date
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base
from modules.common.system_parameters import (
    SystemParameter,
    seed_default_parameters,
    get_float_parameter,
)
from modules.currencies.model import Currency, ExchangeRate
from modules.external_service_providers.model import ExternalServiceProvider
from modules.import_files.model import ImportFile
from modules.logistics_invoices.model import LogisticsServiceInvoice
from modules.logistics_invoices.schemas import (
    LogisticsInvoiceCreate,
    LogisticsInvoiceLineCreate,
)
from modules.logistics_invoices.service import LogisticsInvoicesService


@pytest.fixture
def tax_db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        echo=False,
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = Session()

    curr = Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_base_currency=False)
    session.add(curr)
    session.flush()

    rate = ExchangeRate(currency_id=curr.currency_id, commercial_rate=50.0, customs_rate=50.0, effective_date=date.today())
    session.add(rate)

    shipment = ImportFile(
        import_file_code="IMP-2026-TAX-01",
        company_name="Sorour Logistics Co.",
        supplier_name="Global Supplier",
        bl_number="MSCU123987",
        estimated_cost=10000.0,
        estimated_cost_currency="USD",
    )
    session.add(shipment)

    shipping_line = ExternalServiceProvider(partner_code="PRV-FR-01", partner_name="Ocean Line", partner_type="Shipping Line")
    broker = ExternalServiceProvider(partner_code="PRV-CL-01", partner_name="Clearance Agent", partner_type="Customs Broker")
    session.add_all([shipping_line, broker])
    session.commit()

    try:
        yield session
    finally:
        session.close()


def test_seed_updates_only_legacy_0_14(tax_db_session):
    # 1. When exactly "0.14" is stored, seed_default_parameters updates it to "14.0"
    tax_db_session.add(SystemParameter(param_key="VAT_STANDARD_RATE", param_value="0.14"))
    tax_db_session.commit()

    seed_default_parameters(tax_db_session)

    param = tax_db_session.query(SystemParameter).filter(SystemParameter.param_key == "VAT_STANDARD_RATE").first()
    assert param is not None
    assert param.param_value == "14.0"

    # 2. When a customized value like "12.0" is stored, seed_default_parameters does NOT overwrite it
    param.param_value = "12.0"
    tax_db_session.commit()

    seed_default_parameters(tax_db_session)
    tax_db_session.refresh(param)
    assert param.param_value == "12.0"


def test_prefill_lines_emits_percentage_representation(tax_db_session):
    seed_default_parameters(tax_db_session)
    service = LogisticsInvoicesService(tax_db_session)

    # Freight prefill
    freight_prefill = service.get_prefill_lines(shipment_id=1, partner_type="freight")
    assert freight_prefill.lines
    ocean_freight = next(l for l in freight_prefill.lines if l.expense_code == "EXP-OF-001")
    assert ocean_freight.tax_type == "professional_fee"
    assert ocean_freight.vat_rate == 14.0  # Percentage, not 0.14!
    assert ocean_freight.wht_rate == 1.0   # Percentage, not 0.01!

    gov_fee = next(l for l in freight_prefill.lines if l.expense_code == "EXP-OF-004")
    assert gov_fee.tax_type == "government_fee"
    assert gov_fee.vat_rate == 0.0
    assert gov_fee.wht_rate == 0.0

    # Clearance prefill
    clearance_prefill = service.get_prefill_lines(shipment_id=1, partner_type="clearance")
    assert clearance_prefill.lines
    clearance_fee = next(l for l in clearance_prefill.lines if l.expense_code == "EXP-CLR-001")
    assert clearance_fee.tax_type == "professional_fee"
    assert clearance_fee.vat_rate == 14.0
    assert clearance_fee.wht_rate == 1.0


def test_10000_egp_invoice_tax_calculation_math(tax_db_session):
    seed_default_parameters(tax_db_session)
    service = LogisticsInvoicesService(tax_db_session)

    subtotal = 10000.0
    vat_rate = 14.0
    wht_rate = 1.0

    expected_vat = round(subtotal * (vat_rate / 100.0), 2)  # 1,400.0 EGP
    expected_wht = round(subtotal * (wht_rate / 100.0), 2)  # 100.0 EGP
    expected_net = round(subtotal + expected_vat - expected_wht, 2)  # 11,300.0 EGP

    assert expected_vat == 1400.0
    assert expected_wht == 100.0
    assert expected_net == 11300.0

    payload = LogisticsInvoiceCreate(
        shipment_id=1,
        partner_id=1,
        partner_type="freight",
        partner_name="Ocean Line",
        invoice_number="INV-2026-TAX-01",
        currency="EGP",
        total_amount_fx=subtotal,
        exchange_rate=1.0,
        total_amount_egp=subtotal,
        vat_included=False,  # subtotal is explicitly before VAT in this test
        vat_amount=expected_vat,
        wht_deducted=True,
        wht_amount=expected_wht,
        net_payable_egp=expected_net,
        lines=[
            LogisticsInvoiceLineCreate(
                line_description="Terminal Handling Charges (THC)",
                line_group="port_charges",
                quantity=1.0,
                unit_price_fx=subtotal,
                currency="EGP",
                amount_fx=subtotal,
                exchange_rate=1.0,
                amount_egp=subtotal,
                tax_type="professional_fee",
                vat_rate=vat_rate,
                vat_amount=expected_vat,
                wht_rate=wht_rate,
                wht_amount=expected_wht,
                net_amount_egp=expected_net,
            )
        ],
    )

    created = service.create_invoice(payload)
    assert created.total_amount_egp == 10000.0
    assert created.vat_amount == 1400.0
    assert created.wht_amount == 100.0
    assert created.net_payable_egp == 11300.0

    db_inv = tax_db_session.query(LogisticsServiceInvoice).filter_by(invoice_id=created.invoice_id).first()
    assert db_inv.vat_amount == 1400.0
    assert db_inv.wht_amount == 100.0
    assert db_inv.lines[0].vat_rate == 14.0
    assert db_inv.lines[0].vat_amount == 1400.0
    assert db_inv.lines[0].wht_rate == 1.0
    assert db_inv.lines[0].wht_amount == 100.0
