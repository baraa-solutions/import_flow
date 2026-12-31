"""Lane 3 targeted tests: Financial Precision Gaps cleanup.

Covers:
1. modules/financial_settlement/odoo_export_service.py
   - Pure Decimal + explicit ROUND_HALF_UP (e.g., 2.005 -> 2.01, not banker's 2.00)
   - schedule_tax_amount remains excluded from recoverable VAT
   - OdooExportConfig.journal_code respected by CSV/XLSX exports (default MISC)
2. Latent `or 0.0` traps (Decimal vs float safety):
   - modules/cargo_insurance/service.py:525
   - modules/customs_clearance/service.py:3175, 3187, 3189 (preserving Q2 vat_included & WHT basis)
   - modules/financial_settlement/actual_settlement_service.py:461, 471 (and 472)
3. modules/common/decimal_money.py:85-86
   - allocate_remainder_to_last raises clear ValueError (not raw InvalidOperation) for 1e27 / 29-digit values
   - normal ERP amounts up to trillions pass cleanly
4. modules/audit_logs/service.py:84-85
   - _values_equal_for_audit / log_activity eliminates spurious Decimal vs float / numeric-string diffs
   - real changes, bool vs int/Decimal, None vs 0, and non-numeric strings remain distinct
"""
from __future__ import annotations

import csv
import io
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

import openpyxl
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from database.database import Base
from modules.audit_logs.service import AuditLogService
from modules.cargo_insurance.model import CargoInsuranceCertificate
from modules.cargo_insurance.schemas import CargoInsuranceCertificateUpdate
from modules.cargo_insurance.service import CargoInsuranceService
from modules.common.decimal_money import allocate_remainder_to_last
from modules.customs_clearance.model import CustomsClearanceRecord
from modules.customs_clearance.service import record_clearance_invoice_service
from modules.financial_settlement.actual_settlement_service import (
    aggregate_shipment_invoices_service,
)
from modules.financial_settlement.model import LandedCostSettlementRecord
from modules.financial_settlement.odoo_export_service import (
    export_odoo_csv_service,
    export_odoo_excel_service,
    generate_odoo_journal_entry_service,
)
from modules.financial_settlement.schemas import (
    AggregatedInvoiceItemSchema,
    OdooExportConfig,
)
from modules.import_files.model import ImportFile


@pytest.fixture()
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def _make_import_file(db, code="IMP-PREC-001") -> ImportFile:
    imp = ImportFile(
        import_file_code=code,
        company_name="Test Co",
        supplier_name="Test Supplier",
        incoterm_code="FOB",
        is_active=True,
    )
    db.add(imp)
    db.commit()
    db.refresh(imp)
    return imp


# ---------------------------------------------------------------------------
# 1. Odoo Export: Decimal ROUND_HALF_UP, schedule_tax excluded, journal_code
# ---------------------------------------------------------------------------


def test_odoo_export_uses_round_half_up_for_vat_wht_and_uplift(db):
    imp = _make_import_file(db, "IMP-ODOO-RHU")
    # Two vendor VAT amounts summing to 2.005: banker's round(2.005, 2) -> 2.00, ROUND_HALF_UP -> 2.01
    settlement = LandedCostSettlementRecord(
        settlement_code="SET-RHU-001",
        import_file_id=imp.import_file_id,
        incoterm_code="FOB",
        total_fob_egp=Decimal("100.00"),
        total_landed_cost_egp=Decimal("120.00"),
        status="APPROVED",
        is_active=True,
        expense_invoices=[
            {
                "invoice_no": "V1",
                "category": "Clearance",
                "provider_name": "Broker A",
                "currency": "EGP",
                "amount_fx": 10.00,
                "exchange_rate": 1.0,
                "amount_egp": 10.00,
                "vat_amount_egp": 1.0025,
                "wht_amount_egp": 2.005,
                "net_payable_egp": None,
            },
            {
                "invoice_no": "V2",
                "category": "Transport",
                "provider_name": "Trucker B",
                "currency": "EGP",
                "amount_fx": 10.00,
                "exchange_rate": 1.0,
                "amount_egp": 10.00,
                "vat_amount_egp": 1.0025,
                "wht_amount_egp": 0.0,
                "net_payable_egp": None,
            },
            {
                "invoice_no": "SCHED-1",
                "category": "Customs Duty",
                "provider_name": "Customs",
                "currency": "EGP",
                "amount_fx": 5.00,
                "exchange_rate": 1.0,
                "amount_egp": 5.00,
                "duty_component": "schedule_tax_amount",
                "vat_amount_egp": 5.00,
            },
        ],
        item_landed_costs=[],
    )
    db.add(settlement)
    db.commit()
    db.refresh(settlement)

    cfg = OdooExportConfig(import_vat_recoverable=True)
    entry = generate_odoo_journal_entry_service(db, settlement.settlement_id, config=cfg)

    vat_lines = [l for l in entry.lines if l.account_code == cfg.vat_input_account_code]
    assert len(vat_lines) == 1
    # 1.0025 + 1.0025 = 2.005 -> ROUND_HALF_UP => 2.01 (schedule_tax_amount MUST stay excluded!)
    assert vat_lines[0].debit == 2.01

    wht_lines = [l for l in entry.lines if l.account_code == cfg.wht_payable_account_code]
    assert len(wht_lines) == 1
    # 2.005 -> ROUND_HALF_UP => 2.01; net payable = 10.00 - 2.01 = 7.99
    assert wht_lines[0].credit == 2.01
    broker_line = [l for l in entry.lines if l.account_code == cfg.customs_broker_account_code][0]
    assert broker_line.credit == 7.99


def test_odoo_export_amount_fx_round_half_up_and_decimal_net_payable(db):
    imp = _make_import_file(db, "IMP-ODOO-FX")
    settlement = LandedCostSettlementRecord(
        settlement_code="SET-FX-001",
        import_file_id=imp.import_file_id,
        incoterm_code="FOB",
        total_fob_egp=Decimal("100.00"),
        total_landed_cost_egp=Decimal("150.00"),
        status="APPROVED",
        is_active=True,
        expense_invoices=[
            {
                "invoice_no": "FX1",
                "category": "Freight",
                "provider_name": "Carrier",
                "currency": "USD",
                "amount_fx": 2.005,
                "exchange_rate": 24.937656,
                "amount_egp": 50.00,
                "wht_amount_egp": 0.00,
            },
        ],
        item_landed_costs=[],
    )
    db.add(settlement)
    db.commit()
    db.refresh(settlement)

    entry = generate_odoo_journal_entry_service(db, settlement.settlement_id)
    freight_line = [l for l in entry.lines if l.cost_category == "Freight"][0]
    # 2.005 -> ROUND_HALF_UP 2.01, negative because credit line
    assert freight_line.amount_currency == -2.01


def test_odoo_csv_and_excel_respect_config_journal_code(db):
    imp = _make_import_file(db, "IMP-ODOO-JRNL")
    settlement = LandedCostSettlementRecord(
        settlement_code="SET-JRNL-001",
        import_file_id=imp.import_file_id,
        incoterm_code="FOB",
        total_fob_egp=Decimal("100.00"),
        total_landed_cost_egp=Decimal("100.00"),
        status="Approved",
        is_active=True,
        expense_invoices=[],
        item_landed_costs=[],
    )
    db.add(settlement)
    db.commit()
    db.refresh(settlement)

    # Default remains MISC
    default_csv = export_odoo_csv_service(db, settlement.settlement_id)
    rows_default = list(csv.reader(io.StringIO(default_csv)))
    assert rows_default[1][3] == "MISC"

    # Explicit config.journal_code overrides MISC in both CSV and XLSX
    cfg = OdooExportConfig(journal_code="PURCH")
    custom_csv = export_odoo_csv_service(db, settlement.settlement_id, config=cfg)
    rows_custom = list(csv.reader(io.StringIO(custom_csv)))
    assert rows_custom[1][3] == "PURCH"

    xlsx_bytes = export_odoo_excel_service(db, settlement.settlement_id, config=cfg)
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes))
    assert wb["Odoo_GL_Import"]["D2"].value == "PURCH"

    # Whitespace-only journal_code falls back to MISC in both CSV and XLSX
    ws_cfg = OdooExportConfig(journal_code="   ")
    ws_csv = list(csv.reader(io.StringIO(export_odoo_csv_service(db, settlement.settlement_id, config=ws_cfg))))
    assert ws_csv[1][3] == "MISC"
    ws_wb = openpyxl.load_workbook(io.BytesIO(export_odoo_excel_service(db, settlement.settlement_id, config=ws_cfg)))
    assert ws_wb["Odoo_GL_Import"]["D2"].value == "MISC"

    # Formula-injection journal_code is escaped with leading apostrophe in both CSV and XLSX
    inj_cfg = OdooExportConfig(journal_code="=CMD|'/C calc'!A0")
    inj_csv = list(csv.reader(io.StringIO(export_odoo_csv_service(db, settlement.settlement_id, config=inj_cfg))))
    assert inj_csv[1][3] == "'=CMD|'/C calc'!A0"
    inj_wb = openpyxl.load_workbook(io.BytesIO(export_odoo_excel_service(db, settlement.settlement_id, config=inj_cfg)))
    assert inj_wb["Odoo_GL_Import"]["D2"].value == "'=CMD|'/C calc'!A0"


def test_odoo_export_valuation_uplift_round_half_up(db):
    imp = _make_import_file(db, "IMP-ODOO-UPLIFT")
    clr = CustomsClearanceRecord(
        clearance_code="CLR-UPLIFT-1",
        import_file_id=imp.import_file_id,
        is_active=True,
        is_valuation_uplifted=True,
        customs_assessed_cif_egp=Decimal("1000.00"),
        valuation_uplift_amount_egp=Decimal("500.00"),
    )
    settlement = LandedCostSettlementRecord(
        settlement_code="SET-UP-001",
        import_file_id=imp.import_file_id,
        incoterm_code="FOB",
        total_fob_egp=Decimal("100.00"),
        total_landed_cost_egp=Decimal("104.01"),
        status="APPROVED",
        is_active=True,
        expense_invoices=[
            {
                "invoice_no": "DUTY-1",
                "category": "Customs Duty",
                "provider_name": "Customs",
                "currency": "EGP",
                "amount_fx": 4.01,
                "exchange_rate": 1.0,
                "amount_egp": 4.01,
                "duty_component": "customs_duty_amount",
            }
        ],
        item_landed_costs=[],
    )
    db.add_all([clr, settlement])
    db.commit()
    db.refresh(settlement)

    entry = generate_odoo_journal_entry_service(db, settlement.settlement_id)
    uplift_lines = [l for l in entry.lines if l.cost_category == "Customs" and l.debit > 0]
    assert len(uplift_lines) == 1
    # 4.01 * (500 / 1000) = 2.005 -> ROUND_HALF_UP => 2.01 (not banker's 2.00)
    assert uplift_lines[0].debit == 2.01


# ---------------------------------------------------------------------------
# 2. Latent `or 0.0` traps (Decimal vs float safety)
# ---------------------------------------------------------------------------


def test_cargo_insurance_update_handles_decimal_zero_invoice_value_without_float_trap(db):
    imp = _make_import_file(db, "IMP-INS-ZERO")
    cert = CargoInsuranceCertificate(
        certificate_code="INS-ZERO-001",
        import_file_id=imp.import_file_id,
        insured_entity_name="Test Co",
        port_of_loading="Hamburg",
        port_of_discharge="Alexandria",
        invoice_value=Decimal("0.00"),
        invoice_currency="EUR",
        currency="USD",
        freight_cost=Decimal("100.00"),
        other_logistics_costs=Decimal("0.00"),
        markup_percentage=Decimal("0.10"),
        coverage_clause="ICC_A",
        transport_mode="OCEAN",
        include_war_and_strikes=False,
        is_uninsured=False,
        is_active=True,
    )
    db.add(cert)
    db.commit()
    db.refresh(cert)

    svc = CargoInsuranceService(db)
    with patch(
        "modules.cargo_insurance.service.resolve_insurance_fx_rate",
        return_value=Decimal("1.10"),
    ):
        updated = svc.update_certificate(
            cert.certificate_id,
            CargoInsuranceCertificateUpdate(
                remarks="recalc with Decimal zero invoice_value",
                exchange_rate=Decimal("50.00"),
            ),
        )
    assert updated.certificate_id == cert.certificate_id


def test_customs_clearance_invoice_handles_decimal_fields_and_preserves_q2(db):
    imp = _make_import_file(db, "IMP-CC-DEC")
    clr = CustomsClearanceRecord(
        clearance_code="CLR-DEC-001",
        import_file_id=imp.import_file_id,
        is_active=True,
    )
    db.add(clr)
    db.commit()
    db.refresh(clr)

    # Simulate Decimal values bypassing Pydantic float coercion (e.g. direct service call / future schema change)
    from modules.external_service_providers.model import ExternalServiceProvider
    from modules.financial_settlement.model import TaxRate, WHT_CLEARANCE_SERVICES

    provider = ExternalServiceProvider(partner_code="BRK-PREC", partner_name="Broker X",
                                       partner_type="Customs Broker", country="Egypt", wht_subject=True)
    db.add(provider)
    db.add(TaxRate(tax_code=WHT_CLEARANCE_SERVICES, effective_from=datetime(2000, 1, 1).date(), rate_percent=0))
    db.flush()
    payload_incl = SimpleNamespace(
        import_file_id=imp.import_file_id,
        customs_clearance_id=clr.customs_clearance_id,
        invoice_number="CC-INCL-1",
        invoice_date=datetime.now(timezone.utc),
        provider_id=provider.provider_id,
        provider_name="Broker X",
        expense_category="CLEARANCE_FEES",
        currency="EGP",
        amount_fx=Decimal("100.00"),
        exchange_rate=None,
        amount_egp=Decimal("100.00"),
        vat_included=True,
        vat_amount=Decimal("14.00"),
        wht_deducted=True,
        wht_amount=None,
        payment_status="Unpaid",
        payment_ref=None,
        document_url=None,
        allocation_rule="Equal",
        notes=None,
    )
    inv_incl = record_clearance_invoice_service(db, payload_incl, current_user="tester")
    # Q2: vat_included=True must NOT double-add vat_amount; None wht must NOT crash Decimal - float
    assert Decimal(str(inv_incl.net_payable_egp)) == Decimal("100.00")

    payload_excl = SimpleNamespace(
        **{
            **payload_incl.__dict__,
            "invoice_number": "CC-EXCL-1",
            "amount_egp": Decimal("100.00"),
            "vat_included": False,
            "vat_amount": Decimal("14.00"),
            "wht_amount": Decimal("0.00"),
        }
    )
    inv_excl = record_clearance_invoice_service(db, payload_excl, current_user="tester")
    assert Decimal(str(inv_excl.net_payable_egp)) == Decimal("114.00")

    # FX branch with Decimal amount_fx and None exchange_rate on EGP
    payload_fx = SimpleNamespace(
        **{
            **payload_incl.__dict__,
            "invoice_number": "CC-FX-1",
            "amount_egp": Decimal("0.00"),
            "amount_fx": Decimal("2.005"),
            "exchange_rate": Decimal("1.0"),
            "vat_included": False,
            "vat_amount": None,
            "wht_amount": None,
        }
    )
    inv_fx = record_clearance_invoice_service(db, payload_fx, current_user="tester")
    # 2.005 * 1.0 = 2.01 (ROUND_HALF_UP)
    assert Decimal(str(inv_fx.amount_egp)) == Decimal("2.01")


def test_actual_settlement_aggregation_handles_decimal_amounts_without_type_error(db):
    imp = _make_import_file(db, "IMP-AGG-DEC")
    # Bypass Pydantic coercion via model_construct to inject Decimal values directly
    inv = AggregatedInvoiceItemSchema.model_construct(
        invoice_id="1",
        invoice_no="INV-DEC-1",
        invoice_date="2026-01-01",
        party_type="BROKER",
        party_type_ar="مخلص",
        party_name="Broker A",
        category="Clearance",
        category_ar="تخليص",
        currency="EGP",
        exchange_rate=Decimal("1.0"),
        amount_fc=Decimal("100.00"),
        amount_egp=Decimal("100.00"),
        paid_amount_egp=Decimal("0.00"),
        remaining_amount_egp=Decimal("100.00"),
        net_payable_egp=Decimal("99.00"),
        withholding_tax_amount_egp=Decimal("1.00"),
        payment_status="UNPAID",
    )

    with patch(
        "modules.financial_settlement.settlement_invoice_aggregators.aggregate_clearance_invoices",
        return_value=[inv],
    ), patch(
        "modules.financial_settlement.actual_settlement_service.resolve_fob_valuation",
        return_value=SimpleNamespace(lines=[], basis="ESTIMATE", messages=[], total_fob_egp=0.0, total_net_fob_egp=0.0, fx_difference_egp=None),
    ), patch(
        "modules.financial_settlement.actual_settlement_service.ensure_no_fob_double_count",
        return_value=None,
    ), patch(
        "modules.financial_settlement.exw_freight_accrual.sync_exw_freight_accrual",
        side_effect=lambda **kw: kw["existing_expenses"],
    ), patch(
        "modules.financial_settlement.exw_freight_accrual.determine_freight_status",
        return_value="NOT_APPLICABLE",
    ):
        resp = aggregate_shipment_invoices_service(db, imp.import_file_id)

    assert resp.total_amount_egp == 100.0
    assert resp.total_paid_egp == 0.0
    assert resp.total_withholding_tax_egp == 1.0
    assert resp.total_net_payable_egp == 99.0


# ---------------------------------------------------------------------------
# 3. decimal_money.allocate_remainder_to_last magnitude / precision guard
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bad_target",
    [
        Decimal("1e27"),
        Decimal("-1e27"),
        Decimal("1" + "0" * 28),  # 29-digit integer Decimal
        Decimal("1e24"),
    ],
)
def test_allocate_remainder_to_last_rejects_excessive_magnitude_with_value_error(bad_target):
    with pytest.raises(ValueError, match="supported Decimal precision"):
        allocate_remainder_to_last([bad_target / 2, bad_target / 2], bad_target)


def test_allocate_remainder_to_last_sink_overflow_raises_value_error():
    # Each raw share and target is within 1e24, but deficit pushes the last sink to +1.8e26 scaled units.
    with pytest.raises(ValueError, match="supported Decimal precision"):
        allocate_remainder_to_last([Decimal("-9e23"), Decimal("-9e23")], Decimal("9e23"))


def test_allocate_remainder_to_last_accepts_trillions_cleanly():
    target = Decimal("1000000000000.00")  # 1 trillion EGP
    raw = [target / 3, target / 3, target / 3]
    out = allocate_remainder_to_last(raw, target)
    assert sum(out) == target
    assert out == [
        Decimal("333333333333.33"),
        Decimal("333333333333.33"),
        Decimal("333333333333.34"),
    ]


# ---------------------------------------------------------------------------
# 4. audit_logs/service.py: eliminate false-positive Decimal diffs
# ---------------------------------------------------------------------------


def test_audit_log_eliminates_false_positive_decimal_diffs_but_keeps_real_diffs(db):
    svc = AuditLogService(db)

    # Spurious diffs that MUST be suppressed
    no_diff = svc.log_activity(
        entity_type="Invoice",
        entity_id=1,
        action="UPDATE",
        performed_by="tester",
        old_data={
            "amount": Decimal("10.10"),
            "price": Decimal("10.00"),
            "count": Decimal("5"),
        },
        new_data={
            "amount": 10.1,
            "price": "10.00",
            "count": 5,
        },
    )
    assert no_diff.changes_summary == "Updated fields: No field values changed"

    # Real diffs that MUST still be recorded
    real_diff = svc.log_activity(
        entity_type="Invoice",
        entity_id=2,
        action="UPDATE",
        performed_by="tester",
        old_data={
            "amount": Decimal("10.00"),
            "flag": Decimal("1"),
            "nullable": None,
            "code": "abc",
            "str_num": "001",
        },
        new_data={
            "amount": 10.01,
            "flag": True,
            "nullable": 0,
            "code": "def",
            "str_num": "1",
        },
    )
    assert "amount:" in real_diff.changes_summary
    assert "flag:" in real_diff.changes_summary
    assert "nullable:" in real_diff.changes_summary
    assert "code:" in real_diff.changes_summary
    assert "str_num:" in real_diff.changes_summary

    # Signaling NaN Decimal must not crash audit diff, and trailing newline string != Decimal
    edge_diff = svc.log_activity(
        entity_type="Invoice",
        entity_id=3,
        action="UPDATE",
        performed_by="tester",
        old_data={
            "snan": Decimal("sNaN"),
            "newline": Decimal("10"),
        },
        new_data={
            "snan": Decimal("1.00"),
            "newline": "10\n",
        },
    )
    assert "snan:" in edge_diff.changes_summary
    assert "newline:" in edge_diff.changes_summary
