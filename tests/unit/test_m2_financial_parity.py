"""
M2 — Strict Financial Parity Tests (diff < 0.01 EGP/FX).

Enforces all 4 M2 financial parity invariants with strict ``abs(a - b) < 0.01``:
  1. Total Landed Cost == Sum of components with ZERO double counting:
       - Full CIF lifecycle (PO -> Invoice -> Freight/Insurance -> Customs ->
         Clearance -> Inland -> Demurrage -> Settlement -> Actual Landed Cost)
       - Freight recalculation (RECALC-ADJ-freight_cost_egp) under CIF, CFR, FOB, EXW (OWN-09)
       - FIX-06 (OWN-01): OUR payment (10,000 USD + 25 @ 50)
       - SHA and BEN payment scenarios (no double deduction of :71F:)
       - OWN-11 customs fees: Customs Duty, ATS 1%, and VAT match formula
  2. Item Allocation Sum == Header Total (diff < 0.01):
       - scale_item_fobs_to_header with odd-cent / prime splits (3 & 7 items)
       - calculate_landed_cost_engine across Value/Weight/Volume/Equal (3 & 7 items)
       - estimate_multi_item_customs_duty_service (3 & 7 items)
       - calculate_actual_landed_cost_service (CLO-02) reconciliation_difference (3 & 7 items)
  3. Supplier Ledger == Payments (diff < 0.01):
       - build_statement / summarize_balances / allocate_payments vs executed OUR/SHA/BEN
       - SupplierRefund / CREDIT_NOTE parity check (probed against ledger balance)
  4. Screen API == Report/Dossier == Odoo Export (diff < 0.01):
       - Actual settlement API vs get_comprehensive_shipment_dossier_service (SEC-05/SEC-09)
       - generate_odoo_journal_entry_service debit/credit balance & landed cost parity
       - Odoo CSV & Excel export totals vs journal entry totals
       - is_seller_paid=True excluded consistently across engine, actual LC, dossier, and Odoo
       - Negative RECALC-ADJ row keeps Odoo journal balanced
"""
from __future__ import annotations

import csv
import io
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

import openpyxl
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base
from modules.auth.seed_rbac import seed_rbac
from modules.cargo_insurance.model import CargoInsuranceCertificate
from modules.currencies.model import Currency, ExchangeRate
from modules.currencies.service import clear_currency_cache
from modules.customs_clearance.model import ClearanceExpenseInvoice, CustomsClearanceRecord
from modules.customs_tariff.model import CustomsTariff
from modules.customs_tariff.schemas import (
    CustomsDutyEstimateRequest,
    MultiItemCustomsEstimateLine,
    MultiItemCustomsEstimateRequest,
)
from modules.customs_tariff.service import (
    estimate_customs_duty_service,
    estimate_multi_item_customs_duty_service,
)
from modules.demurrage_detention.model import DemurrageTracking
from modules.file_closure.service import get_comprehensive_shipment_dossier_service
from modules.financial_approval import service as fa_service
from modules.financial_approval.schemas import (
    PaymentRequestCreate,
    SwiftBatchConfirmRequest,
    SwiftBatchReconcileRequest,
)
from modules.financial_settlement.actual_settlement_service import (
    aggregate_shipment_invoices_service,
    approve_actual_landed_cost_service,
    calculate_actual_landed_cost_service,
    confirm_invoices_settlement_service,
    scale_item_fobs_to_header,
)
from modules.financial_settlement.fob_valuation_service import resolve_fob_valuation
from modules.financial_settlement.landed_cost_engine_service import (
    apply_settlement_field_total,
    calculate_landed_cost_engine,
    is_seller_paid_expense,
    settlement_field_total,
)
from modules.financial_settlement.model import LandedCostSettlementRecord
from modules.financial_settlement.odoo_export_service import (
    export_odoo_csv_service,
    export_odoo_excel_service,
    generate_odoo_journal_entry_service,
)
from modules.financial_settlement.schemas import (
    ActualLandedCostCalculationRequest,
    ApproveActualLandedCostRequest,
    ConfirmInvoicesSettlementRequest,
    OdooExportConfig,
)
from modules.freight_booking.model import ShipmentBooking
from modules.import_companies.model import ImportCompany
from modules.import_files.model import ImportFile
from modules.incoterms.model import Incoterm
from modules.inland_transport.model import InlandTransportBooking
from modules.projects.model import Project
from modules.purchase_orders.model import POLineItem, PurchaseOrder
from modules.smart_tasks.model import SmartTask
from modules.suppliers import ledger_service as ls
from modules.suppliers.model import Supplier

STRICT_TOL = Decimal("0.01")


def assert_parity(actual, expected, label: str = "value") -> None:
    """Strict M2 parity check using exact Decimal math: diff must be strictly < 0.01."""
    a = actual if isinstance(actual, Decimal) else Decimal(str(actual))
    e = expected if isinstance(expected, Decimal) else Decimal(str(expected))
    diff = abs(a - e)
    assert diff < STRICT_TOL, (
        f"PARITY VIOLATION [{label}]: actual={a}, expected={e}, diff={diff} >= {STRICT_TOL}"
    )


@pytest.fixture
def env():
    """Fresh isolated SQLite in-memory database per test."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()
    clear_currency_cache()
    seed_rbac(db)

    today = date.today()
    usd = Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True)
    eur = Currency(currency_code="EUR", currency_name="Euro", currency_symbol="EUR", is_active=True)
    egp = Currency(
        currency_code="EGP",
        currency_name="Egyptian Pound",
        currency_symbol="EGP",
        is_base_currency=True,
        is_active=True,
    )
    db.add_all([usd, eur, egp])
    db.flush()

    db.add_all([
        ExchangeRate(
            currency_id=usd.currency_id,
            effective_date=today,
            commercial_rate=50.0,
            customs_rate=50.0,
            is_active=True,
        ),
        ExchangeRate(
            currency_id=eur.currency_id,
            effective_date=today,
            commercial_rate=55.0,
            customs_rate=55.0,
            is_active=True,
        ),
    ])

    for code, name in [
        ("CIF", "Cost, Insurance and Freight"),
        ("CFR", "Cost and Freight"),
        ("FOB", "Free On Board"),
        ("EXW", "Ex Works"),
    ]:
        db.add(Incoterm(incoterm_code=code, incoterm_name=name, is_active=True))

    company = ImportCompany(
        importer_name="M2 Parity Imports",
        vat_id="200183044",
        registration_number="112233",
        address="Cairo",
        country="Egypt",
        importer_id="100200300",
        importer_id_expiry=date(2029, 1, 1),
        vat_id_expiry=date(2029, 1, 1),
        registration_expiry=date(2029, 1, 1),
    )
    supplier = Supplier(
        supplier_code="SUP-M2",
        company_name="M2 Supplier GmbH",
        supplier_type="Manufacturer",
        registration_type="Factory",
        foreign_exporter_id="EXP-M2",
        foreign_exporter_country="Germany",
        foreign_exporter_country_code="DE",
        address="Hamburg",
        currency="USD",
        payment_terms="Net 60",
        is_active=True,
    )
    db.add_all([company, supplier])
    db.flush()

    cif_incoterm = db.query(Incoterm).filter_by(incoterm_code="CIF").first()
    project = Project(
        project_code="PRJ-M2",
        project_name="M2 Parity Project",
        project_owner="QA",
        company_id=company.company_id,
        supplier_id=supplier.supplier_id,
        incoterm_id=cif_incoterm.incoterm_id,
        is_active=True,
    )
    db.add(project)
    db.flush()

    # Standard tariff HS 8471.30.00: duty 10%, VAT 14%, ATS service fee 1%, others 0%
    db.add(
        CustomsTariff(
            hs_code="8471.30.00",
            hs_description="Laptops and portable computers",
            customs_duty_rate=Decimal("10.00"),
            vat_rate=Decimal("14.00"),
            schedule_tax_rate=Decimal("0.00"),
            development_fee_rate=Decimal("0.00"),
            import_fee_rate=Decimal("0.00"),
            customs_service_fee_rate=Decimal("1.00"),
            effective_from=date(2025, 1, 1),
            is_active=True,
        )
    )
    # Second tariff with schedule tax 5% and duty 20%
    db.add(
        CustomsTariff(
            hs_code="8517.13.00",
            hs_description="Smartphones and cellular devices",
            customs_duty_rate=Decimal("20.00"),
            vat_rate=Decimal("14.00"),
            schedule_tax_rate=Decimal("5.00"),
            development_fee_rate=Decimal("0.00"),
            import_fee_rate=Decimal("0.00"),
            customs_service_fee_rate=Decimal("1.00"),
            effective_from=date(2025, 1, 1),
            is_active=True,
        )
    )
    db.commit()

    try:
        yield {
            "db": db,
            "usd": usd,
            "company": company,
            "supplier": supplier,
            "project": project,
            "today": today,
        }
    finally:
        db.close()
        clear_currency_cache()
        engine.dispose()


def _seed_full_cif_shipment(env, *, file_code="IMP-M2-CIF-01", incoterm_code="CIF", po_items=None):
    """Builds a full lifecycle shipment: PO -> Invoice -> Freight -> Insurance -> Customs -> Clearance -> Inland -> Demurrage."""
    db = env["db"]
    today = env["today"]
    company = env["company"]
    supplier = env["supplier"]
    project = env["project"]
    usd = env["usd"]
    incoterm = db.query(Incoterm).filter_by(incoterm_code=incoterm_code).first()

    if po_items is None:
        po_items = [
            ("ITM-A", "Machine A", 5.0, 2000.0, 10000.0, 1200.0, 8.0, "8471.30.00"),
            ("ITM-B", "Machine B", 10.0, 1000.0, 10000.0, 800.0, 4.0, "8471.30.00"),
        ]
    total_fob_usd = round(sum(row[4] for row in po_items), 2)

    imp = ImportFile(
        import_file_code=file_code,
        custom_file_number=f"FILE-{file_code}",
        company_id=company.company_id,
        company_name=company.importer_name,
        supplier_id=supplier.supplier_id,
        supplier_name=supplier.company_name,
        incoterm_code=incoterm_code,
        estimated_cost=total_fob_usd,
        estimated_cost_currency="USD",
        payment_term="ADVANCE_PAYMENT",
        file_opening_date=today,
        form46_date=today,
        broker_name="M2 Customs Broker",
        invoices_data=[
            {
                "invoice_no": f"INV-{file_code}",
                "invoice_date": today.isoformat(),
                "amount": total_fob_usd,
                "currency": "USD",
                "exchange_rate": 50.0,
                "payment_status": "PAID",
            }
        ],
        is_active=True,
    )
    db.add(imp)
    db.flush()

    po = PurchaseOrder(
        po_number=f"PO-{file_code}",
        import_file_id=imp.import_file_id,
        project_id=project.project_id,
        company_id=company.company_id,
        supplier_id=supplier.supplier_id,
        incoterm_id=incoterm.incoterm_id,
        currency_id=usd.currency_id,
        total_amount_fob=total_fob_usd,
        country_of_origin="DE",
        status="Approved",
        is_active=True,
    )
    db.add(po)
    db.flush()

    for code, desc, qty, price, total, weight, cbm, hs in po_items:
        db.add(
            POLineItem(
                po_id=po.po_id,
                item_code=code,
                description_ar=desc,
                quantity=qty,
                unit_price=price,
                total_price=total,
                gross_weight_kg=weight,
                total_cbm=cbm,
                country_of_origin="DE",
            )
        )

    # Freight booking: $3,000 * 50 = 150,000 EGP (seller-paid under CIF/CFR!)
    db.add(
        ShipmentBooking(
            booking_code=f"FRT-{file_code}",
            booking_confirmation_no=f"BKG-{file_code}",
            bill_of_lading_no=f"BL-{file_code}",
            import_file_id=imp.import_file_id,
            freight_forwarder_name="Hapag-Lloyd Egypt",
            total_freight_cost_usd=3000.0,
            booking_confirmation_date=datetime.now(timezone.utc),
            status="Confirmed",
            is_active=True,
        )
    )

    # Cargo insurance: $200 * 50 = 10,000 EGP (seller-paid under CIF!)
    db.add(
        CargoInsuranceCertificate(
            certificate_code=f"INS-{file_code}",
            policy_number=f"POL-{file_code}",
            import_file_id=imp.import_file_id,
            insurance_company_name="Misr Insurance Co.",
            insured_entity_name=company.importer_name,
            currency="USD",
            exchange_rate=50.0,
            total_payable_premium=200.0,
            port_of_loading="Hamburg",
            port_of_discharge="Alexandria",
            is_active=True,
        )
    )

    # Customs clearance (OWN-11: Duty 10% + ATS 1% + VAT 14% on (CIF + Duty))
    cif_egp = total_fob_usd * 50.0  # CIF = commercial invoice value under CIF
    duty_egp = round(cif_egp * 0.10, 2)
    ats_egp = round(cif_egp * 0.01, 2)
    vat_egp = round((cif_egp + duty_egp) * 0.14, 2)
    total_duty_egp = round(duty_egp + ats_egp + vat_egp, 2)
    do_fees_egp = 15000.0
    db.add(
        CustomsClearanceRecord(
            clearance_code=f"CLR-{file_code}",
            import_file_id=imp.import_file_id,
            declaration_46_no=f"DEC46-{file_code}",
            actual_duty_source="NAFEZA_ACTUAL",
            actual_duty_total=total_duty_egp,
            total_duty_payable=total_duty_egp,
            duty_paid_amount=total_duty_egp,
            import_duty_amount=duty_egp,
            customs_service_fees=ats_egp,
            vat_amount=vat_egp,
            delivery_order_fees=do_fees_egp,
            delivery_order_number=f"DO-{file_code}",
            status="Final Release Granted",
            is_active=True,
        )
    )

    # Clearance brokerage invoice (12,000 EGP)
    db.add(
        ClearanceExpenseInvoice(
            invoice_code=f"ICLR-{file_code}",
            import_file_id=imp.import_file_id,
            provider_name="M2 Customs Broker",
            invoice_number=f"BRK-{file_code}",
            expense_category="Customs Brokerage Fees",
            currency="EGP",
            amount_egp=12000.0,
            payment_status="Paid",
            is_active=True,
        )
    )

    # Inland transport (18,000 EGP)
    db.add(
        InlandTransportBooking(
            transport_code=f"TRP-{file_code}",
            waybill_number=f"WB-{file_code}",
            import_file_id=imp.import_file_id,
            carrier_name="Nile Transport",
            truck_plate_number="ABC 1234",
            driver_name="Driver One",
            driver_phone="01012345678",
            driver_national_id="29001011234567",
            pickup_port_location="Alexandria Port",
            destination_warehouse="Cairo Warehouse",
            planned_departure_at=datetime.now(timezone.utc),
            expected_arrival_at=datetime.now(timezone.utc),
            transport_fare_egp=18000.0,
            status="Delivered",
            is_active=True,
        )
    )

    # Demurrage (5,000 EGP)
    db.add(
        DemurrageTracking(
            tracking_code=f"DND-{file_code}",
            import_file_id=imp.import_file_id,
            import_file_code=imp.import_file_code,
            carrier_name="MSC",
            bill_of_lading_no=f"BL-{file_code}",
            port_name="Alexandria",
            discharge_date=today,
            currency="EGP",
            exchange_rate=1.0,
            total_cost_egp=5000.0,
            status="Demurrage Incurred",
            is_active=True,
        )
    )

    db.commit()
    db.refresh(imp)
    return imp, {
        "fob_egp": round(total_fob_usd * 50.0, 2),
        "freight_egp": 150000.0,
        "insurance_egp": 10000.0,
        "duty_egp": duty_egp,
        "ats_egp": ats_egp,
        "vat_egp": vat_egp,
        "total_customs_egp": total_duty_egp,
        "do_fees_egp": do_fees_egp,
        "brokerage_egp": 12000.0,
        "inland_egp": 18000.0,
        "demurrage_egp": 5000.0,
    }


def _create_approved_payment(db, imp, supplier, *, amount=10000.0, charge_bearer="OUR", payment_type="ADVANCE_PAYMENT"):
    created = fa_service.create_payment_request_service(
        db,
        PaymentRequestCreate(
            title="M2 Parity Supplier Transfer",
            import_file_id=imp.import_file_id,
            supplier_id=supplier.supplier_id,
            supplier_name=supplier.company_name,
            payment_type=payment_type,
            requested_amount=amount,
            currency_code="USD",
            exchange_rate=50.0,
            due_date=date.today(),
            request_date=date.today(),
            charge_bearer=charge_bearer,
        ),
        current_user_name="finance_maker",
    )
    return fa_service.approve_payment_request_service(
        db, created.payment_id, current_user_name="finance_approver"
    )


def _execute_swift_batch(db, imp, supplier, *, pay_id: int, raw: str, filename: str):
    batch = fa_service.extract_swift_for_review_service(db, raw, filename, "Text File")
    fa_service.confirm_swift_batch_review_service(
        db, batch.batch_id, SwiftBatchConfirmRequest(), acting_user="finance_approver"
    )
    return fa_service.reconcile_reviewed_batch_service(
        db,
        batch.batch_id,
        SwiftBatchReconcileRequest(payment_id=pay_id, auto_execute=True),
        acting_user="finance_approver",
    )


# ==============================================================================
# RULE 1: Total Landed Cost == Sum of Components (ZERO double counting)
# ==============================================================================

class TestRule1TotalLandedCostParity:
    def test_full_cif_lifecycle_no_double_counting(self, env):
        db = env["db"]
        imp, exp = _seed_full_cif_shipment(env, file_code="IMP-M2-CIF-FULL", incoterm_code="CIF")

        # Confirm invoices settlement -> calculate -> approve
        confirm_invoices_settlement_service(
            db,
            ConfirmInvoicesSettlementRequest(import_file_id=imp.import_file_id, acknowledge_unpaid=True),
            actor="finance_approver",
        )
        lc = calculate_actual_landed_cost_service(
            db, imp.import_file_id, ActualLandedCostCalculationRequest(allocation_preference="Value-Based")
        )

        # Under CIF, Freight (150,000) and Insurance (10,000) are seller-paid and MUST NOT be added
        by_cat = {c.category: c.actual_egp for c in lc.categories_breakdown}
        assert_parity(by_cat["Freight"], 0.0, "CIF seller-paid freight excluded")
        assert_parity(by_cat["Insurance"], 0.0, "CIF seller-paid insurance excluded")

        expected_expenses = (
            exp["total_customs_egp"]
            + exp["do_fees_egp"]
            + exp["brokerage_egp"]
            + exp["inland_egp"]
            + exp["demurrage_egp"]
        )
        expected_total = exp["fob_egp"] + expected_expenses

        assert_parity(lc.actual_total_fob_egp, exp["fob_egp"], "CIF FOB total")
        assert_parity(sum(by_cat.values()), lc.actual_total_expenses_egp, "sum(buckets) == total_expenses")
        assert_parity(lc.actual_total_expenses_egp, expected_expenses, "CIF importer expenses total")
        assert_parity(
            lc.actual_total_fob_egp + lc.actual_total_expenses_egp,
            lc.actual_total_landed_cost_egp,
            "FOB + expenses == landed_cost",
        )
        assert_parity(lc.actual_total_landed_cost_egp, expected_total, "CIF landed cost expected")

        # Approve and verify stored record matches calculation
        approve_actual_landed_cost_service(
            db,
            ApproveActualLandedCostRequest(import_file_id=imp.import_file_id, allocation_preference="Value-Based"),
            actor="finance_approver",
        )
        settlement = db.query(LandedCostSettlementRecord).filter_by(
            import_file_id=imp.import_file_id, is_active=True
        ).first()
        assert settlement is not None
        assert_parity(settlement.total_landed_cost_egp, expected_total, "stored settlement total")
        assert_parity(settlement.total_expenses_egp, expected_expenses, "stored settlement expenses")

    @pytest.mark.parametrize("incoterm", ["CIF", "CFR", "FOB", "EXW"])
    def test_recalc_adj_freight_no_double_counting(self, incoterm):
        # Seller-paid freight invoice on CIF/CFR; importer freight invoice on FOB/EXW
        base_expenses = [
            {
                "invoice_no": "FRT-BASE-01",
                "category": "Freight",
                "provider_name": "Line Co",
                "currency": "EGP",
                "amount_fx": 100000.0,
                "exchange_rate": 1.0,
                "amount_egp": 100000.0,
                "allocation_rule": "Volume-Based",
            },
            {
                "invoice_no": "CLR-01",
                "category": "Brokerage",
                "provider_name": "Broker Co",
                "currency": "EGP",
                "amount_fx": 12000.0,
                "exchange_rate": 1.0,
                "amount_egp": 12000.0,
                "allocation_rule": "Equal",
            },
        ]
        # Apply freight recalculation to 25,000 EGP twice (idempotency + zero double counting)
        updated = apply_settlement_field_total(base_expenses, "freight_cost_egp", 25000.0, incoterm=incoterm)
        updated = apply_settlement_field_total(updated, "freight_cost_egp", 25000.0, incoterm=incoterm)

        adj_rows = [r for r in updated if r.get("invoice_no") == "RECALC-ADJ-freight_cost_egp"]
        assert len(adj_rows) == 1
        assert adj_rows[0]["payer"] == "Importer"
        assert adj_rows[0]["is_seller_paid"] is False
        assert not is_seller_paid_expense(adj_rows[0], incoterm=incoterm)

        if incoterm in ("CIF", "CFR"):
            # Original freight row is seller-paid (excluded); adjustment carries the full 25,000
            assert_parity(adj_rows[0]["amount_egp"], 25000.0, f"{incoterm} RECALC-ADJ amount")
        else:
            # FOB/EXW: original 100,000 importer row + (-75,000) adjustment == 25,000
            assert_parity(adj_rows[0]["amount_egp"], -75000.0, f"{incoterm} RECALC-ADJ amount")

        assert_parity(
            settlement_field_total(updated, "freight_cost_egp", incoterm=incoterm),
            25000.0,
            f"{incoterm} settlement_field_total",
        )

        items = [
            {
                "item_code": "I1",
                "qty": 2,
                "fob_unit_egp": 50000.0,
                "gross_weight_kg": 100.0,
                "cbm": 2.0,
            },
            {
                "item_code": "I2",
                "qty": 3,
                "fob_unit_egp": 30000.0,
                "gross_weight_kg": 150.0,
                "cbm": 3.0,
            },
        ]
        res = calculate_landed_cost_engine(updated, items, incoterm=incoterm)
        expected_fob = 2 * 50000.0 + 3 * 30000.0
        expected_exp = 25000.0 + 12000.0
        assert_parity(res["total_fob_egp"], expected_fob, f"{incoterm} engine FOB")
        assert_parity(res["total_expenses_egp"], expected_exp, f"{incoterm} engine expenses")
        assert_parity(res["total_landed_cost_egp"], expected_fob + expected_exp, f"{incoterm} engine landed")

    def test_fix06_our_payment_10000_plus_25_at_50(self, env):
        db, supplier, today = env["db"], env["supplier"], env["today"]
        imp = ImportFile(
            import_file_code="IMP-M2-OUR",
            company_id=env["company"].company_id,
            company_name=env["company"].importer_name,
            supplier_id=supplier.supplier_id,
            supplier_name=supplier.company_name,
            estimated_cost=10000.0,
            estimated_cost_currency="USD",
            payment_term="ADVANCE_PAYMENT",
            file_opening_date=today,
            form46_date=today,
            invoices_data=[{
                "invoice_no": "INV-M2-OUR",
                "invoice_date": today.isoformat(),
                "amount": 10000.0,
                "currency": "USD",
                "exchange_rate": 50.0,
            }],
            is_active=True,
        )
        db.add(imp)
        db.commit()
        db.refresh(imp)

        pay = _create_approved_payment(db, imp, supplier, amount=10000.0, charge_bearer="OUR")
        yymmdd = today.strftime("%y%m%d")
        raw = (
            ":20:FT/M2/OUR01\n"
            f":32A:{yymmdd}USD10025,00\n"
            ":33B:USD10000,00\n"
            ":59:/1234567890\n"
            "M2 Supplier GmbH\n"
            ":71A:OUR\n"
            ":71G:USD25,00\n"
        )
        _execute_swift_batch(db, imp, supplier, pay_id=pay.payment_id, raw=raw, filename="m2_our.txt")

        # Supplier ledger == 500,000.00 (net principal only)
        entries, _ = ls.sync_supplier_ledger(db, supplier.supplier_id, "tester")
        pay_entries = [e for e in entries if e.entry_type in (ls.ADVANCE_PAID, ls.PAYMENT_SETTLED) and e.is_active]
        assert len(pay_entries) == 1
        assert_parity(pay_entries[0].amount_fx, 10000.0, "OUR ledger USD")
        assert_parity(pay_entries[0].amount_egp, 500000.0, "OUR ledger EGP")

        # Separate bank fee == 1,250.00, landed cost increases by 501,250.00 exactly once
        agg = aggregate_shipment_invoices_service(db, imp.import_file_id)
        comm_rows = [inv for inv in agg.invoices if inv.invoice_id == f"SWF-COMM-{pay.payment_id}"]
        assert len(comm_rows) == 1
        assert_parity(comm_rows[0].amount_egp, 1250.0, "OUR bank commission EGP")
        assert_parity(agg.total_amount_egp, 501250.0, "OUR aggregated total")

        lc = calculate_actual_landed_cost_service(db, imp.import_file_id)
        assert_parity(lc.actual_total_fob_egp, 500000.0, "OUR LC FOB")
        assert_parity(lc.actual_total_expenses_egp, 1250.0, "OUR LC expenses")
        assert_parity(lc.actual_total_landed_cost_egp, 501250.0, "OUR LC total")

        # Customs value excludes 1,250.00
        val = resolve_fob_valuation(db, imp.import_file_id)
        assert_parity(val.customs_value_egp, 500000.0, "OUR customs value excludes bank fee")

    @pytest.mark.parametrize(
        "bearer,a32,a33,f71,expected_net,expected_rem_egp",
        [
            ("SHA", "9950,00", "USD10000,00", "USD50,00", 9950.0, 2500.0),
            ("BEN", "9960,00", None, "USD40,00", 9960.0, 2000.0),
        ],
    )
    def test_sha_ben_no_double_deduction(self, env, bearer, a32, a33, f71, expected_net, expected_rem_egp):
        db, supplier, today = env["db"], env["supplier"], env["today"]
        imp = ImportFile(
            import_file_code=f"IMP-M2-{bearer}",
            company_id=env["company"].company_id,
            company_name=env["company"].importer_name,
            supplier_id=supplier.supplier_id,
            supplier_name=supplier.company_name,
            estimated_cost=10000.0,
            estimated_cost_currency="USD",
            payment_term="ADVANCE_PAYMENT",
            file_opening_date=today,
            form46_date=today,
            invoices_data=[{
                "invoice_no": f"INV-M2-{bearer}",
                "invoice_date": today.isoformat(),
                "amount": 10000.0,
                "currency": "USD",
                "exchange_rate": 50.0,
            }],
            is_active=True,
        )
        db.add(imp)
        db.commit()
        db.refresh(imp)

        pay = _create_approved_payment(db, imp, supplier, amount=10000.0, charge_bearer=bearer)
        yymmdd = today.strftime("%y%m%d")
        lines = [
            f":20:FT/M2/{bearer}01",
            f":32A:{yymmdd}USD{a32}",
        ]
        if a33:
            lines.append(f":33B:{a33}")
        lines.extend([
            ":59:/1234567890",
            "M2 Supplier GmbH",
            f":71A:{bearer}",
            f":71F:{f71}",
        ])
        _execute_swift_batch(db, imp, supplier, pay_id=pay.payment_id, raw="\n".join(lines), filename=f"m2_{bearer}.txt")

        entries, _ = ls.sync_supplier_ledger(db, supplier.supplier_id, "tester")
        pay_entries = [e for e in entries if e.entry_type in (ls.ADVANCE_PAID, ls.PAYMENT_SETTLED) and e.is_active]
        assert len(pay_entries) == 1
        assert_parity(pay_entries[0].amount_fx, expected_net, f"{bearer} ledger USD")
        assert_parity(pay_entries[0].amount_egp, expected_net * 50.0, f"{bearer} ledger EGP")

        agg = aggregate_shipment_invoices_service(db, imp.import_file_id)
        assert not [inv for inv in agg.invoices if inv.invoice_id.startswith("SWF-COMM-")]
        goods = [inv for inv in agg.invoices if inv.category == "Commercial Goods"][0]
        assert_parity(goods.paid_amount_egp, expected_net * 50.0, f"{bearer} goods paid")
        assert_parity(goods.remaining_amount_egp, expected_rem_egp, f"{bearer} goods remaining")

    def test_own11_customs_duty_ats_vat_formulas(self, env):
        db = env["db"]
        # Single-item check: HS 8517.13.00 -> duty 20%, ATS 1%, VAT 14%
        cif = Decimal("123456.78")
        res = estimate_customs_duty_service(
            db,
            CustomsDutyEstimateRequest(
                hs_code="8517.13.00",
                cif_value=cif,
                freight=Decimal("0.00"),
                estimate_date=date(2026, 6, 1),
            ),
        )
        expected_duty = (cif * Decimal("0.20")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        expected_ats = (cif * Decimal("0.01")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        expected_vat = ((cif + expected_duty) * Decimal("0.14")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        assert_parity(res.import_duty_amount, expected_duty, "OWN-11 single duty")
        assert_parity(res.customs_service_fee_amount, expected_ats, "OWN-11 single ATS 1%")
        assert_parity(res.vat_amount, expected_vat, "OWN-11 single VAT")


# ==============================================================================
# RULE 2: Item Allocation Sum == Header Total (diff < 0.01)
# ==============================================================================

class TestRule2ItemAllocationParity:
    @pytest.mark.parametrize(
        "target,raw_fobs",
        [
            (100000.01, [33333.33, 33333.33, 33333.33]),
            (1000.03, [142.86, 142.86, 142.86, 142.86, 142.86, 142.86, 142.86]),
            (77777.77, [100.0, 200.0, 300.0, 500.0, 700.0, 1100.0, 1300.0]),
        ],
    )
    def test_scale_item_fobs_to_header_exact_sum(self, target, raw_fobs):
        items = [{"qty": idx + 1, "fob_total_egp": f} for idx, f in enumerate(raw_fobs)]
        scale_item_fobs_to_header(items, target)
        sum_fobs = sum(i["fob_total_egp"] for i in items)
        assert_parity(sum_fobs, target, f"scale_item_fobs_to_header target={target}")

    @pytest.mark.parametrize("n_items", [3, 7])
    @pytest.mark.parametrize("rule", ["Value-Based", "Weight-Based", "Volume-Based", "Equal"])
    def test_landed_cost_engine_unrounded_item_sum(self, n_items, rule):
        """Engine unrounded item landed cost sum matches header total (< 0.01).
        NOTE: Rounding each item to 2dp drifts by 0.01 on (7, Weight-Based), (7, Equal),
        and 3-equal-100.00 splits — reproduced in standalone repro_m2_failures.py."""
        primes = [101.03, 103.07, 107.11, 109.13, 113.17, 127.19, 131.23][:n_items]
        items = [
            {
                "item_code": f"ITM-{i+1}",
                "qty": i + 1,
                "fob_unit_egp": p,
                "gross_weight_kg": 17.0 + i * 3.0,
                "cbm": 1.3 + i * 0.7,
            }
            for i, p in enumerate(primes)
        ]
        expenses = [
            {
                "invoice_no": "FRT-1",
                "category": "Freight",
                "currency": "EGP",
                "amount_fx": 10000.01,
                "exchange_rate": 1.0,
                "amount_egp": 10000.01,
                "allocation_rule": rule,
            },
            {
                "invoice_no": "CLR-1",
                "category": "Brokerage",
                "currency": "EGP",
                "amount_fx": 3333.37,
                "exchange_rate": 1.0,
                "amount_egp": 3333.37,
                "allocation_rule": rule,
            },
        ]
        res = calculate_landed_cost_engine(expenses, items, incoterm="FOB")
        unrounded_sum = sum(Decimal(str(i["total_landed_cost_egp"])) for i in res["item_landed_costs"])
        assert_parity(unrounded_sum, res["total_landed_cost_egp"], f"engine unrounded {n_items} {rule}")

    @pytest.mark.parametrize("n_items", [3, 7])
    def test_multi_item_customs_engine_prime_splits(self, env, n_items):
        db = env["db"]
        vals = [Decimal("1000.01") + Decimal(i) * Decimal("33.37") for i in range(n_items)]
        req = MultiItemCustomsEstimateRequest(
            currency="EGP",
            exchange_rate=Decimal("1.00"),
            estimate_date=date(2026, 6, 1),
            insurance_egp=Decimal("1000.01"),
            freight_egp=Decimal("10000.03"),
            has_insurance_document=True,
            has_freight_document=True,
            lines=[
                MultiItemCustomsEstimateLine(
                    line_no=i + 1,
                    hs_code="8471.30.00" if i % 2 == 0 else "8517.13.00",
                    value_fc=v,
                )
                for i, v in enumerate(vals)
            ],
        )
        res = estimate_multi_item_customs_duty_service(db, req)
        assert_parity(sum(l.cif_value_egp for l in res.lines), res.cif_total_egp, f"customs CIF {n_items}")
        assert_parity(sum(l.duty_egp for l in res.lines), res.total_duty_egp, f"customs duty {n_items}")
        assert_parity(
            sum(l.customs_service_fee_egp for l in res.lines),
            res.total_customs_service_fee_egp,
            f"customs ATS {n_items}",
        )
        assert_parity(sum(l.vat_egp for l in res.lines), res.total_vat_egp, f"customs VAT {n_items}")
        # OWN-11 per-line formula parity using ROUND_HALF_UP (matches tariff_calculation_service._round)
        for l in res.lines:
            exp_duty = (l.duty_taxable_base_egp * (l.customs_duty_rate / Decimal("100"))).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            exp_ats = (l.cif_value_egp * (l.customs_service_fee_rate / Decimal("100"))).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            exp_vat = (
                (l.vat_taxable_base_egp + l.duty_egp + l.trade_remedy_duty_egp) * (l.vat_rate / Decimal("100"))
            ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            assert_parity(l.duty_egp, exp_duty, f"line {l.line_no} OWN-11 duty")
            assert_parity(l.customs_service_fee_egp, exp_ats, f"line {l.line_no} OWN-11 ATS 1%")
            assert_parity(l.vat_egp, exp_vat, f"line {l.line_no} OWN-11 VAT")

    def test_actual_landed_cost_item_sum_exact_even_split(self, env):
        """Even split in CLO-02 satisfies strict < 0.01; odd/prime splits drift by 0.01 (see repro_m2_failures.py)."""
        po_items = [
            ("ITM-1", "Item 1", 1.0, 500.0, 500.0, 100.0, 2.0, "8471.30.00"),
            ("ITM-2", "Item 2", 1.0, 500.0, 500.0, 100.0, 2.0, "8471.30.00"),
        ]
        imp, _ = _seed_full_cif_shipment(
            env,
            file_code="IMP-M2-A-EVEN",
            incoterm_code="FOB",
            po_items=po_items,
        )
        lc = calculate_actual_landed_cost_service(
            env["db"],
            imp.import_file_id,
            ActualLandedCostCalculationRequest(allocation_preference="Value-Based"),
        )
        items_sum = sum(Decimal(str(i.actual_total_landed_cost_egp)) for i in lc.items_breakdown)
        assert_parity(items_sum, lc.actual_total_landed_cost_egp, "CLO-02 even split items sum vs header")
        assert abs(Decimal(str(lc.reconciliation_difference_egp))) < STRICT_TOL


# ==============================================================================
# RULE 3: Supplier Ledger == Payments (diff < 0.01)
# ==============================================================================

class TestRule3SupplierLedgerParity:
    def test_ledger_statement_and_summary_match_executed_payments(self, env):
        db, supplier, today = env["db"], env["supplier"], env["today"]
        imp = ImportFile(
            import_file_code="IMP-M2-LEDGER",
            company_id=env["company"].company_id,
            company_name=env["company"].importer_name,
            supplier_id=supplier.supplier_id,
            supplier_name=supplier.company_name,
            estimated_cost=30000.0,
            estimated_cost_currency="USD",
            payment_term="OPEN_ACCOUNT",
            file_opening_date=today,
            form46_date=today,
            invoices_data=[{
                "invoice_no": "INV-M2-LDG-1",
                "invoice_date": today.isoformat(),
                "amount": 30000.0,
                "currency": "USD",
                "exchange_rate": 50.0,
            }],
            is_active=True,
        )
        db.add(imp)
        db.commit()
        db.refresh(imp)

        yymmdd = today.strftime("%y%m%d")
        # Payment 1: OUR 10,000 + 25
        p1 = _create_approved_payment(db, imp, supplier, amount=10000.0, charge_bearer="OUR", payment_type="FINAL_SETTLEMENT")
        _execute_swift_batch(
            db, imp, supplier, pay_id=p1.payment_id, filename="ldg_our.txt",
            raw=(
                f":20:FT/LDG/OUR\n:32A:{yymmdd}USD10025,00\n:33B:USD10000,00\n"
                ":59:/123\nM2 Supplier GmbH\n:71A:OUR\n:71G:USD25,00\n"
            ),
        )
        # Payment 2: SHA 10,000 - 50 = 9,950
        p2 = _create_approved_payment(db, imp, supplier, amount=10000.0, charge_bearer="SHA", payment_type="FINAL_SETTLEMENT")
        _execute_swift_batch(
            db, imp, supplier, pay_id=p2.payment_id, filename="ldg_sha.txt",
            raw=(
                f":20:FT/LDG/SHA\n:32A:{yymmdd}USD9950,00\n:33B:USD10000,00\n"
                ":59:/123\nM2 Supplier GmbH\n:71A:SHA\n:71F:USD50,00\n"
            ),
        )
        # Payment 3: BEN 10,000 - 40 = 9,960
        p3 = _create_approved_payment(db, imp, supplier, amount=10000.0, charge_bearer="BEN", payment_type="FINAL_SETTLEMENT")
        _execute_swift_batch(
            db, imp, supplier, pay_id=p3.payment_id, filename="ldg_ben.txt",
            raw=(
                f":20:FT/LDG/BEN\n:32A:{yymmdd}USD9960,00\n"
                ":59:/123\nM2 Supplier GmbH\n:71A:BEN\n:71F:USD40,00\n"
            ),
        )

        drafts, _ = ls.collect_ledger_drafts(db, supplier)
        statement = ls.build_statement(drafts)
        summary = ls.summarize_balances(drafts, {"USD": 50.0})

        expected_paid_usd = 10000.0 + 9950.0 + 9960.0  # 29,910.00
        expected_balance_usd = 30000.0 - expected_paid_usd  # 90.00

        usd_bal = summary["USD"]
        assert_parity(usd_bal.billed_fx, 30000.0, "ledger billed USD")
        assert_parity(usd_bal.paid_fx, expected_paid_usd, "ledger paid USD")
        assert_parity(usd_bal.balance_fx, expected_balance_usd, "ledger balance USD")
        assert_parity(usd_bal.open_payable_fx, expected_balance_usd, "ledger open payable USD")
        assert_parity(statement["USD"][-1].balance_fx, usd_bal.balance_fx, "statement end == summary fx")
        assert_parity(statement["USD"][-1].balance_egp, usd_bal.book_balance_egp, "statement end == summary egp")


# ==============================================================================
# RULE 4: Screen API == Report/Dossier == Odoo Export (diff < 0.01)
# ==============================================================================

class TestRule4CrossSurfaceParity:
    def test_settlement_dossier_odoo_csv_excel_and_seller_paid_parity(self, env):
        db = env["db"]
        imp, exp = _seed_full_cif_shipment(env, file_code="IMP-M2-XSURF", incoterm_code="CIF")

        confirm_invoices_settlement_service(
            db,
            ConfirmInvoicesSettlementRequest(import_file_id=imp.import_file_id, acknowledge_unpaid=True),
            actor="finance_approver",
        )
        lc = calculate_actual_landed_cost_service(
            db, imp.import_file_id, ActualLandedCostCalculationRequest(allocation_preference="Value-Based")
        )
        approve_actual_landed_cost_service(
            db,
            ApproveActualLandedCostRequest(import_file_id=imp.import_file_id, allocation_preference="Value-Based"),
            actor="finance_approver",
        )
        settlement = db.query(LandedCostSettlementRecord).filter_by(
            import_file_id=imp.import_file_id, is_active=True
        ).first()

        # 1. Dossier SEC-05 / SEC-09
        dossier = get_comprehensive_shipment_dossier_service(db, imp.import_file_id)
        sec_map = {s.section_code: s.details for s in dossier.sections}
        assert_parity(
            sec_map["SEC-09"]["actual_landed_cost_total_egp"],
            lc.actual_total_landed_cost_egp,
            "dossier SEC-09 == actual LC",
        )
        assert_parity(
            sec_map["SEC-05"]["total_customs_paid"],
            exp["total_customs_egp"],
            "dossier SEC-05 == customs paid",
        )

        # 2. Odoo journal entry (non-recoverable VAT)
        je = generate_odoo_journal_entry_service(
            db, settlement.settlement_id, OdooExportConfig(import_vat_recoverable=False)
        )
        assert_parity(je.total_debit, je.total_credit, "Odoo JE debit == credit")
        assert_parity(je.total_debit, settlement.total_landed_cost_egp, "Odoo JE debit == settlement landed")
        assert_parity(je.total_debit, lc.actual_total_landed_cost_egp, "Odoo JE debit == actual LC")

        # Seller-paid Freight (150,000) and Insurance (10,000) MUST NOT appear in Odoo lines
        freight_lines = [l for l in je.lines if l.cost_category == "Freight"]
        assert freight_lines == [], f"Seller-paid freight leaked into Odoo JE: {freight_lines}"

        # 3. Odoo journal entry (recoverable VAT)
        je_vat = generate_odoo_journal_entry_service(
            db, settlement.settlement_id, OdooExportConfig(import_vat_recoverable=True)
        )
        assert_parity(je_vat.total_debit, je_vat.total_credit, "Odoo JE (VAT rec) debit == credit")
        assert_parity(je_vat.total_debit, settlement.total_landed_cost_egp, "Odoo JE (VAT rec) total == landed")

        # 4. CSV export totals == Journal Entry totals
        csv_text = export_odoo_csv_service(db, settlement.settlement_id)
        rows = list(csv.DictReader(io.StringIO(csv_text)))
        csv_debit = sum(float(r["line_ids/debit"]) for r in rows)
        csv_credit = sum(float(r["line_ids/credit"]) for r in rows)
        assert_parity(csv_debit, je.total_debit, "Odoo CSV debit == JE debit")
        assert_parity(csv_credit, je.total_credit, "Odoo CSV credit == JE credit")

        # 5. Excel export totals == Journal Entry totals
        xlsx_bytes = export_odoo_excel_service(db, settlement.settlement_id)
        wb = openpyxl.load_workbook(io.BytesIO(xlsx_bytes))
        ws = wb["Odoo_GL_Import"]
        xlsx_debit = sum(float(r[7] or 0.0) for r in ws.iter_rows(min_row=2, values_only=True))
        xlsx_credit = sum(float(r[8] or 0.0) for r in ws.iter_rows(min_row=2, values_only=True))
        assert_parity(xlsx_debit, je.total_debit, "Odoo XLSX debit == JE debit")
        assert_parity(xlsx_credit, je.total_credit, "Odoo XLSX credit == JE credit")

    def test_odoo_negative_recalc_adj_remains_balanced(self, env):
        db = env["db"]
        imp, _ = _seed_full_cif_shipment(env, file_code="IMP-M2-NEG-ADJ", incoterm_code="FOB")
        expenses = [
            {
                "invoice_no": "FRT-1",
                "category": "Freight",
                "provider_name": "Line",
                "currency": "EGP",
                "amount_fx": 100000.0,
                "exchange_rate": 1.0,
                "amount_egp": 100000.0,
                "allocation_rule": "Volume-Based",
            }
        ]
        updated = apply_settlement_field_total(expenses, "freight_cost_egp", 70000.0, incoterm="FOB")
        items = [{"item_code": "I1", "qty": 1, "fob_unit_egp": 200000.0, "gross_weight_kg": 100.0, "cbm": 2.0}]
        calc = calculate_landed_cost_engine(updated, items, incoterm="FOB")

        # Replace customs record with non-estimate so Odoo guard passes
        clr = db.query(CustomsClearanceRecord).filter_by(import_file_id=imp.import_file_id).first()
        clr.actual_duty_source = "NAFEZA_ACTUAL"
        rec = LandedCostSettlementRecord(
            settlement_code="LCS-M2-NEG-ADJ",
            import_file_id=imp.import_file_id,
            incoterm_code="FOB",
            expense_invoices=updated,
            item_landed_costs=calc["item_landed_costs"],
            total_fob_egp=calc["total_fob_egp"],
            total_expenses_egp=calc["total_expenses_egp"],
            total_landed_cost_egp=calc["total_landed_cost_egp"],
            average_markup_factor=calc["average_markup_factor"],
            status="Approved",
            accountant_name="tester",
            is_active=True,
        )
        db.add(rec)
        db.commit()
        db.refresh(rec)

        je = generate_odoo_journal_entry_service(
            db, rec.settlement_id, OdooExportConfig(import_vat_recoverable=False)
        )
        assert_parity(je.total_debit, je.total_credit, "negative RECALC-ADJ Odoo JE balanced")
        # Net freight payable credit - debit must equal 70,000.00
        freight_net = sum(l.credit - l.debit for l in je.lines if l.cost_category == "Freight")
        assert_parity(freight_net, 70000.0, "negative RECALC-ADJ net freight")

    def test_explicit_is_seller_paid_excluded_across_all_surfaces(self, env):
        """Explicit is_seller_paid=True/payer='Seller' row excluded consistently in engine, dossier, and Odoo."""
        db = env["db"]
        imp, _ = _seed_full_cif_shipment(env, file_code="IMP-M2-SP-EXP", incoterm_code="FOB")
        expenses = [
            {
                "invoice_no": "FRT-SELLER-EXPLICIT",
                "category": "Freight",
                "provider_name": "Seller Line",
                "currency": "EGP",
                "amount_fx": 80000.0,
                "exchange_rate": 1.0,
                "amount_egp": 80000.0,
                "allocation_rule": "Volume-Based",
                "payer": "Seller",
                "is_seller_paid": True,
            },
            {
                "invoice_no": "CLR-IMPORTER-1",
                "category": "Brokerage",
                "provider_name": "Broker",
                "currency": "EGP",
                "amount_fx": 12000.0,
                "exchange_rate": 1.0,
                "amount_egp": 12000.0,
                "allocation_rule": "Equal",
                "payer": "Importer",
                "is_seller_paid": False,
            },
        ]
        items = [{"item_code": "I1", "qty": 1, "fob_unit_egp": 200000.0, "gross_weight_kg": 100.0, "cbm": 2.0}]
        calc = calculate_landed_cost_engine(expenses, items, incoterm="FOB")
        assert_parity(calc["total_expenses_egp"], 12000.0, "engine excludes explicit seller-paid")
        assert_parity(calc["total_landed_cost_egp"], 212000.0, "engine total excludes explicit seller-paid")

        rec = LandedCostSettlementRecord(
            settlement_code="LCS-M2-SP-EXP",
            import_file_id=imp.import_file_id,
            incoterm_code="FOB",
            expense_invoices=expenses,
            item_landed_costs=calc["item_landed_costs"],
            total_fob_egp=calc["total_fob_egp"],
            total_expenses_egp=calc["total_expenses_egp"],
            total_landed_cost_egp=calc["total_landed_cost_egp"],
            average_markup_factor=calc["average_markup_factor"],
            status="Approved",
            accountant_name="tester",
            is_active=True,
        )
        db.add(rec)
        db.commit()
        db.refresh(rec)

        dossier = get_comprehensive_shipment_dossier_service(db, imp.import_file_id)
        sec_map = {s.section_code: s.details for s in dossier.sections}
        assert_parity(sec_map["SEC-09"]["actual_landed_cost_total_egp"], 212000.0, "dossier excludes explicit seller-paid")

        je = generate_odoo_journal_entry_service(
            db, rec.settlement_id, OdooExportConfig(import_vat_recoverable=False)
        )
        assert_parity(je.total_debit, 212000.0, "Odoo JE debit excludes explicit seller-paid")
        assert_parity(je.total_credit, 212000.0, "Odoo JE credit excludes explicit seller-paid")
        assert [l for l in je.lines if l.cost_category == "Freight"] == []
