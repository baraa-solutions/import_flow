"""WHT policy regressions. No production database or historical invoice writes."""
from datetime import date, datetime, timezone
from decimal import Decimal

import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

import main  # noqa: F401 -- register ORM models before creating the private schema
from database.database import Base
from modules.customs_clearance.schemas import ClearanceExpenseInvoiceCreate
from modules.customs_clearance.service import record_clearance_invoice_service
from modules.external_service_providers.model import ExternalServiceProvider
from modules.financial_settlement.model import TaxRate, WHT_CLEARANCE_SERVICES
from modules.import_files.model import ImportFile
from modules.logistics_invoices.schemas import LogisticsInvoiceCreate, LogisticsInvoiceUpdate
from modules.logistics_invoices.service import LogisticsInvoicesService


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine, autoflush=False) as session:
        session.add(ImportFile(import_file_code="WH-01", company_name="Example", supplier_name="Seller"))
        for n, country in enumerate(["Egypt", "China", "EG"], 1):
            master = ExternalServiceProvider(
                partner_code=f"WH-{n}", partner_name=f"Broker {n}", partner_type="Customs Broker", country=country,
            )
            master.wht_subject = n == 1
            session.add(master)
        session.add(TaxRate(tax_code=WHT_CLEARANCE_SERVICES, rate_percent=1, effective_from=date(2000, 1, 1)))
        session.commit()
        yield session
    engine.dispose()


def clearance(db, **kwargs):
    data = dict(import_file_id=1, invoice_number="CL-1", provider_id=1, provider_name="Broker 1",
                expense_category="BROKER_FEES", amount_egp=11400, vat_included=True, vat_amount=1400)
    return record_clearance_invoice_service(db, ClearanceExpenseInvoiceCreate(**(data | kwargs)), current_user="tester")


def lsi(db, **kwargs):
    line = dict(line_description="Fees", amount_egp=11400, vat_amount=1400, wht_rate=1, wht_amount=999)
    data = dict(shipment_id=1, partner_id=1, partner_name="Broker 1", partner_type="clearance",
                invoice_number="LS-1", total_amount_egp=11400, vat_included=True, vat_amount=1400,
                wht_amount=999, net_payable_egp=123, lines=[line])
    return LogisticsInvoicesService(db).create_invoice(LogisticsInvoiceCreate(**(data | kwargs)))


@pytest.mark.parametrize(("included", "value"), [(True, 11400), (False, 10000)])
def test_clearance_uses_pre_vat_amount_and_master_default(db, included, value):
    inv = clearance(db, amount_egp=value, vat_included=included, wht_amount=999)
    assert inv.wht_amount == 100
    assert inv.wht_subject and inv.wht_deducted
    assert inv.net_payable_egp == 11300


@pytest.mark.parametrize("factory", [clearance, lsi])
def test_taxable_inclusive_without_explicit_vat_stops(db, factory):
    with pytest.raises(HTTPException) as exc:
        factory(db, vat_amount=0)
    assert exc.value.detail["code"] == "WHT_VAT_REQUIRED"


@pytest.mark.parametrize("factory,key", [(clearance, "provider_id"), (lsi, "partner_id")])
def test_foreign_cannot_be_overridden_or_spoofed_by_payload(db, factory, key):
    with pytest.raises(HTTPException) as exc:
        factory(db, **{key: 2, "wht_subject": True, "wht_amount": 1})
    assert exc.value.detail["code"] == "WHT_FOREIGN_FORBIDDEN"


@pytest.mark.parametrize("factory", [clearance, lsi])
def test_explicit_exemption_disables_wht_even_if_client_sent_amount(db, factory):
    inv = factory(db, wht_subject=False, wht_amount=999)
    assert inv.wht_amount == 0 and not inv.wht_deducted
    assert inv.net_payable_egp == 11400


def test_lsi_header_and_lines_recomputed_on_create_and_patch(db):
    inv = lsi(db)
    assert inv.wht_amount == inv.lines[0].wht_amount == 100
    assert inv.net_payable_egp == inv.lines[0].net_amount_egp == 11300
    svc = LogisticsInvoicesService(db)
    updated = svc.update_invoice(inv.invoice_id, LogisticsInvoiceUpdate(version=inv.version, wht_subject=False))
    assert updated.wht_amount == updated.lines[0].wht_amount == 0
    assert updated.remaining_amount_egp == updated.lines[0].net_amount_egp == 11400


def test_clearance_rate_preview_matches_saved_invoice_and_conflicts_on_missing_rate(db):
    from modules.customs_clearance.router import clearance_wht_rate

    assert clearance_wht_rate(date(1999, 12, 31), db=db) == {"rate_percent": None}
    assert clearance_wht_rate(date(2026, 1, 1), db=db) == {"rate_percent": 1.0}
    with pytest.raises(HTTPException) as exc:
        clearance(db, invoice_date=datetime(1999, 12, 31, 10, tzinfo=timezone.utc))
    assert exc.value.detail["code"] == "WHT_RATE_NOT_CONFIGURED"
    with pytest.raises(HTTPException) as exc:
        clearance(db, provider_id=None, wht_subject=True)
    assert exc.value.detail["code"] == "WHT_PROVIDER_REQUIRED"


def test_wht_master_changes_and_country_authority(db):
    from modules.common.withholding_tax import check_master, is_foreign_country
    from modules.import_files.import_file_lifecycle_service import _invoice_subjects
    from modules.suppliers.model import Supplier

    assert not is_foreign_country("جمهورية مصر العربية")
    assert not is_foreign_country("Egypt", " EG ")
    assert is_foreign_country("Egypt", "GB")
    assert is_foreign_country(None)
    change = {"country": "China"}
    check_master(change, db.get(ExternalServiceProvider, 1))
    assert change["wht_subject"] is False
    with pytest.raises(HTTPException) as exc:
        check_master({"wht_subject": True}, db.get(ExternalServiceProvider, 2))
    assert exc.value.detail["code"] == "WHT_FOREIGN_FORBIDDEN"

    supplier = Supplier(supplier_code="WH-S", company_name="Seller", supplier_type="Manufacturer",
                        registration_type="Foreign Exporter", foreign_exporter_id="WH-1",
                        foreign_exporter_country="China", foreign_exporter_country_code="CN",
                        address="Shanghai")
    db.add(supplier)
    db.flush()
    clean = _invoice_subjects(db, supplier.supplier_id, [{"amount": 100}])
    assert clean == [{"amount": 100, "wht_subject": False}]
    with pytest.raises(HTTPException) as exc:
        _invoice_subjects(db, supplier.supplier_id, [{"amount": 100, "wht_subject": False, "wht_amount": 1}])
    assert exc.value.detail["code"] == "WHT_FOREIGN_FORBIDDEN"


@pytest.mark.parametrize("legacy", [True, False])
def test_broker_custody_pre_vat_and_patch_and_foreign(db, legacy):
    from modules.broker_custody.schemas import (
        BrokerCustodyAdvanceCreate, BrokerExpenseItemCreate, BrokerExpenseItemUpdate,
        BrokerSettlementReceiptCreate, BrokerSettlementReceiptUpdate, CustomsBrokerAdvanceCreate,
    )
    from modules.broker_custody.service import BrokerCustodyService

    svc = BrokerCustodyService(db)
    def post(provider_id):
        common = dict(import_file_id=1, broker_id=provider_id, advance_amount=30000, disbursement_date=date.today())
        values = dict(amount=11400, vat_included=True, vat_amount=1400, tax_withholding_rate=0.01)
        if legacy:
            adv = svc.create_advance(BrokerCustodyAdvanceCreate(**common))
            return svc.add_expense_item(adv.advance_id, BrokerExpenseItemCreate(
                expense_category="HANDLING_AND_PORTERAGE", **values,
            ))
        adv = svc.create_customs_advance(CustomsBrokerAdvanceCreate(**common))
        return svc.add_settlement_receipt(adv.id, BrokerSettlementReceiptCreate(
            receipt_type="BROKER_SERVICE_FEE", receipt_number=f"RB-{provider_id}",
            receipt_date=date.today(), issuing_entity="Broker", **values,
        ))
    row = post(1)
    assert row.tax_withheld_amount == 100
    assert (row.net_settled_amount if legacy else row.net_amount) == 11300
    if legacy:
        changed = svc.update_expense_item(row.item_id, BrokerExpenseItemUpdate(wht_subject=False))
    else:
        changed = svc.update_settlement_receipt(
            row.id, BrokerSettlementReceiptUpdate(wht_subject=False, version=row.version)
        )
    assert changed.tax_withheld_amount == 0
    with pytest.raises(HTTPException) as exc:
        post(2)
    assert exc.value.detail["code"] == "WHT_FOREIGN_FORBIDDEN"


def test_settlement_legacy_base_and_domicile_checks_without_persisting_corrections(db):
    from modules.customs_clearance.model import ClearanceExpenseInvoice
    from modules.financial_settlement.settlement_invoice_aggregators import aggregate_clearance_invoices

    row = ClearanceExpenseInvoice(
        import_file_id=1, invoice_code="LEGACY-1", invoice_number="L-1", provider_id=1, provider_name="Older",
        expense_category="BROKER_FEES", amount_egp=11400, currency="EGP", vat_amount=1400,
        vat_included=True, wht_deducted=True, wht_amount=0, net_payable_egp=11400,
    )
    db.add(row)
    db.commit()
    imp = db.get(ImportFile, 1)
    def aggregate():
        return aggregate_clearance_invoices(db, 1, None, imp, [], [])[0]
    assert aggregate().withholding_tax_amount_egp == 100
    assert aggregate().net_payable_egp == 11300
    assert row.wht_amount == 0 and row.net_payable_egp == 11400 and not db.dirty
    row.provider_id = 2
    db.commit()
    assert aggregate().withholding_tax_amount_egp == 0
    assert aggregate().net_payable_egp == 11400


def test_form_41_and_prefill_use_pre_vat_and_domicile(db):
    svc = LogisticsInvoicesService(db)
    inv = lsi(db)
    report = svc.get_wht_form41_report(inv.invoice_date.year)
    assert report.total_gross_amount_egp == 10000
    assert report.records[0].wht_rate == 1
    for partner_id in (2, 3):
        assert all(line.wht_rate == 0 for line in svc.get_prefill_lines(1, "clearance", partner_id).lines)


def test_wht_migration_roundtrip_keeps_legacy_records_untouched():
    import sqlalchemy as sa
    from sqlalchemy.exc import IntegrityError
    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from pathlib import Path
    import runpy

    path = Path(__file__).resolve().parents[2] / "alembic" / "versions" / "e0f2a4c6b8d1_wht_policy.py"
    rev = runpy.run_path(str(path))
    tables = set(rev["_MASTERS"] + rev["_INVOICES"] + rev["_BROKER"])
    with create_engine("sqlite:///:memory:").begin() as conn:
        for name in tables:
            conn.exec_driver_sql(f"CREATE TABLE {name} (id INTEGER PRIMARY KEY, amount NUMERIC)")
            conn.exec_driver_sql(f"INSERT INTO {name} (amount) VALUES (11400.123456)")
        with Operations.context(MigrationContext.configure(conn)):
            rev["upgrade"]()
            rev["upgrade"]()
            for name in tables:
                assert conn.exec_driver_sql(f"SELECT amount, wht_subject FROM {name}").one() == (11400.123456, None)
            for name in rev["_BROKER"]:
                with pytest.raises(IntegrityError):
                    conn.exec_driver_sql(f"INSERT INTO {name} (amount, vat_amount) VALUES (100, -1)")
            rev["downgrade"]()
            for name in tables:
                assert {col["name"] for col in sa.inspect(conn).get_columns(name)} == {"id", "amount"}
                assert conn.exec_driver_sql(f"SELECT amount FROM {name}").scalar_one() == 11400.123456
            rev["upgrade"]()


def test_broker_expense_item_defaults_to_zero_wht_rate(db):
    from modules.broker_custody.model import BrokerExpenseItem
    from modules.broker_custody.schemas import (
        BrokerCustodyAdvanceCreate,
        BrokerExpenseItemCreate,
        BrokerExpenseItemResponse,
    )
    from modules.broker_custody.service import BrokerCustodyService

    assert BrokerExpenseItem.tax_withholding_rate.default.arg == Decimal("0")
    assert BrokerExpenseItemCreate(expense_category="HANDLING_AND_PORTERAGE", amount=1000).tax_withholding_rate == 0.0
    assert BrokerExpenseItemResponse.model_fields["tax_withholding_rate"].default == 0.0

    svc = BrokerCustodyService(db)
    adv = svc.create_advance(
        BrokerCustodyAdvanceCreate(
            import_file_id=1, broker_id=1, advance_amount=20000, disbursement_date=date.today()
        )
    )
    item = svc.add_expense_item(
        adv.advance_id,
        BrokerExpenseItemCreate(expense_category="OFFICIAL_DUTIES_TAXES", amount=5000),
    )
    assert item.tax_withholding_rate == 0
    assert item.tax_withheld_amount == 0
    assert item.net_settled_amount == 5000


def test_settlement_fallback_and_transport_aggregators_respect_wht_policy(db):
    from modules.financial_settlement.model import WHT_TRANSPORT_SERVICES
    from modules.financial_settlement.settlement_invoice_aggregators import (
        aggregate_clearance_invoices,
        aggregate_inland_transport_invoices,
    )
    from modules.inland_transport.model import InlandTransportBooking

    db.add(TaxRate(tax_code=WHT_TRANSPORT_SERVICES, rate_percent=1, effective_from=date(2000, 1, 1)))
    imp = db.get(ImportFile, 1)
    imp.total_clearance_expenses_egp = 10000
    imp.inland_transport_cost_egp = 5000
    # Unlinked broker / carrier -> WHT must be 0
    imp.broker_id = None
    imp.inland_carrier_name = None
    db.flush()
    assert aggregate_clearance_invoices(db, 1, None, imp, [], [])[0].withholding_tax_amount_egp == 0
    assert aggregate_inland_transport_invoices(db, 1, imp, [], [])[0].withholding_tax_amount_egp == 0

    # Foreign broker / carrier -> WHT must be 0
    imp.broker_id = 2
    imp.inland_carrier_name = "Broker 2"
    db.flush()
    assert aggregate_clearance_invoices(db, 1, None, imp, [], [])[0].withholding_tax_amount_egp == 0
    assert aggregate_inland_transport_invoices(db, 1, imp, [], [])[0].withholding_tax_amount_egp == 0

    # Non-subject domestic broker / carrier -> WHT must be 0
    imp.broker_id = 3
    imp.inland_carrier_name = "Broker 3"
    db.flush()
    assert aggregate_clearance_invoices(db, 1, None, imp, [], [])[0].withholding_tax_amount_egp == 0
    assert aggregate_inland_transport_invoices(db, 1, imp, [], [])[0].withholding_tax_amount_egp == 0

    # Subject domestic broker / carrier -> WHT = 1%
    imp.broker_id = 1
    imp.inland_carrier_name = "Broker 1"
    db.flush()
    assert aggregate_clearance_invoices(db, 1, None, imp, [], [])[0].withholding_tax_amount_egp == 100
    assert aggregate_inland_transport_invoices(db, 1, imp, [], [])[0].withholding_tax_amount_egp == 50

    # InlandTransportBooking + TR-WAIT: foreign carrier -> 0, subject domestic -> 1%
    booking = InlandTransportBooking(
        import_file_id=1, transport_code="TR-WHT-1", waybill_number="WB-WHT-1", carrier_id=2, carrier_name="Broker 2",
        truck_plate_number="ABC-123", driver_name="Driver", driver_phone="01000000000",
        pickup_port_location="Alexandria", destination_warehouse="Cairo WH",
        planned_departure_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        expected_arrival_at=datetime(2026, 1, 2, tzinfo=timezone.utc),
        booking_date=datetime(2026, 1, 1, tzinfo=timezone.utc), transport_fare_egp=4000,
        waiting_term_status="CALCULATED", waiting_cost_egp=1000, waiting_currency="EGP",
    )
    db.add(booking)
    db.flush()
    rows_foreign = aggregate_inland_transport_invoices(db, 1, imp, [], [])
    assert [r.invoice_id for r in rows_foreign] == ["TR-1", "TR-WAIT-1"]
    assert all(r.withholding_tax_amount_egp == 0 for r in rows_foreign)

    booking.carrier_id = 1
    db.flush()
    db.expire(booking, ["carrier"])
    rows_domestic = aggregate_inland_transport_invoices(db, 1, imp, [], [])
    assert [r.withholding_tax_amount_egp for r in rows_domestic] == [40, 10]


def test_odoo_export_guard_rejects_foreign_or_nonsubject_wht(db):
    from modules.financial_settlement.model import LandedCostSettlementRecord
    from modules.financial_settlement.odoo_export_service import generate_odoo_journal_entry_service

    imp = db.get(ImportFile, 1)
    settlement = LandedCostSettlementRecord(
        import_file_id=imp.import_file_id, settlement_code="SET-WHT-GUARD",
        incoterm_code="FOB", expense_invoices=[], item_landed_costs=[],
    )
    db.add(settlement)
    db.flush()
    for bad_exp, expected_code in [
        ({"invoice_no": "F-1", "category": "Freight", "currency": "EGP", "amount_egp": 1000,
          "wht_amount_egp": 10, "is_foreign": True}, "WHT_FOREIGN_FORBIDDEN"),
        ({"invoice_no": "N-1", "category": "Clearance", "currency": "EGP", "amount_egp": 1000,
          "wht_amount_egp": 10, "wht_subject": False}, "WHT_VAT_INVALID"),
    ]:
        settlement.expense_invoices = [bad_exp]
        db.flush()
        with pytest.raises(HTTPException) as exc:
            generate_odoo_journal_entry_service(db, settlement.settlement_id)
        assert exc.value.detail["code"] == expected_code

    # Finding #1: Odoo guard falls back to live ExternalServiceProvider lookup by provider_id
    settlement.expense_invoices = [
        {"invoice_no": "F-LIVE", "category": "Freight", "currency": "EGP",
         "amount_egp": 1000, "wht_amount_egp": 10, "provider_id": 2}
    ]
    db.flush()
    with pytest.raises(HTTPException) as exc:
        generate_odoo_journal_entry_service(db, settlement.settlement_id)
    assert exc.value.detail["code"] == "WHT_FOREIGN_FORBIDDEN"

    settlement.expense_invoices = [
        {"invoice_no": "N-LIVE", "category": "Clearance", "currency": "EGP",
         "amount_egp": 1000, "wht_amount_egp": 10, "provider_id": 3}
    ]
    db.flush()
    with pytest.raises(HTTPException) as exc:
        generate_odoo_journal_entry_service(db, settlement.settlement_id)
    assert exc.value.detail["code"] == "WHT_VAT_INVALID"

    # R3 Finding #3: live DB master overrides stale is_foreign=False snapshot, plus provider_name fallback
    settlement.expense_invoices = [
        {"invoice_no": "F-STALE", "category": "Freight", "currency": "EGP",
         "amount_egp": 1000, "wht_amount_egp": 10, "provider_id": 2, "is_foreign": False}
    ]
    db.flush()
    with pytest.raises(HTTPException) as exc:
        generate_odoo_journal_entry_service(db, settlement.settlement_id)
    assert exc.value.detail["code"] == "WHT_FOREIGN_FORBIDDEN"

    settlement.expense_invoices = [
        {"invoice_no": "F-NAME", "category": "Freight", "currency": "EGP",
         "amount_egp": 1000, "wht_amount_egp": 10, "provider_name": "Broker 2"}
    ]
    db.flush()
    with pytest.raises(HTTPException) as exc:
        generate_odoo_journal_entry_service(db, settlement.settlement_id)
    assert exc.value.detail["code"] == "WHT_FOREIGN_FORBIDDEN"


def test_r2_settlement_crud_and_expense_row_propagate_and_enforce_wht(db):
    from modules.financial_settlement.actual_settlement_service import settlement_expense_row
    from modules.financial_settlement.landed_cost_engine_service import _validate_expense_wht_policy
    from modules.financial_settlement.schemas import AggregatedInvoiceItemSchema

    agg = AggregatedInvoiceItemSchema(
        invoice_no="CL-9", party_type="BROKER", party_type_ar="مخلص", party_name="Broker 2",
        category="Clearance", category_ar="تخليص", currency="EGP", exchange_rate=1.0,
        amount_fc=1000, amount_egp=1000, net_payable_egp=1000,
        provider_id=2, is_foreign=True, wht_subject=False,
    )
    row = settlement_expense_row(agg, "Equal")
    assert row["provider_id"] == 2
    assert row["is_foreign"] is True
    assert row["wht_subject"] is False

    for bad, code in [
        ([{"invoice_no": "X1", "provider_id": 2, "wht_amount_egp": 10}], "WHT_FOREIGN_FORBIDDEN"),
        ([{"invoice_no": "X2", "provider_name": "Broker 2", "wht_amount_egp": 10}], "WHT_FOREIGN_FORBIDDEN"),
        ([{"invoice_no": "X3", "provider_id": 3, "wht_amount_egp": 10}], "WHT_VAT_INVALID"),
        # R3 Finding #1: missing/unknown provider fails closed with WHT_PROVIDER_REQUIRED
        ([{"invoice_no": "X4", "wht_amount_egp": 10, "is_foreign": False}], "WHT_PROVIDER_REQUIRED"),
        ([{"invoice_no": "X5", "provider_name": "Nonexistent", "wht_amount_egp": 10}], "WHT_PROVIDER_REQUIRED"),
    ]:
        with pytest.raises(HTTPException) as exc:
            _validate_expense_wht_policy(db, bad)
        assert exc.value.detail["code"] == code

    # R3 Finding #2: domestic master with wht_subject=False allows explicit wht_subject=True override
    override_row = [{"invoice_no": "OK-OVR", "provider_id": 3, "wht_subject": True, "wht_amount_egp": 10}]
    _validate_expense_wht_policy(db, override_row)
    assert override_row[0]["wht_subject"] is True
    # Foreign master still rejects explicit wht_subject=True override
    with pytest.raises(HTTPException) as exc:
        _validate_expense_wht_policy(
            db, [{"invoice_no": "BAD-OVR", "provider_id": 2, "wht_subject": True, "wht_amount_egp": 10}]
        )
    assert exc.value.detail["code"] == "WHT_FOREIGN_FORBIDDEN"


def test_r2_is_foreign_country_conflict_and_supplier_update(db):
    from modules.common.withholding_tax import check_master, is_foreign_country
    from modules.suppliers.model import Supplier

    assert is_foreign_country("China", "EG") is True
    assert is_foreign_country("Egypt", "GB") is True
    assert is_foreign_country("Egypt", "EG") is False
    assert is_foreign_country(None, "EG") is False
    assert is_foreign_country(None, None) is True

    sup = Supplier(
        supplier_code="SUP-DOM", company_name="Local Co", supplier_type="Manufacturer",
        registration_type="Local", foreign_exporter_id="LOC-1",
        foreign_exporter_country="Egypt", foreign_exporter_country_code="EG",
        address="Cairo", wht_subject=True,
    )
    changes = {"foreign_exporter_country": "China"}
    check_master(changes, sup, supplier=True)
    assert changes["wht_subject"] is False
    with pytest.raises(HTTPException) as exc:
        check_master({"foreign_exporter_country": "China", "wht_subject": True}, sup, supplier=True)
    assert exc.value.detail["code"] == "WHT_FOREIGN_FORBIDDEN"


def test_r2_validate_supplier_invoice_strict_parsing(db):
    from modules.common.withholding_tax import validate_supplier_invoice
    from modules.suppliers.model import Supplier

    dom = Supplier(
        supplier_code="SUP-DOM2", company_name="Local Co 2", supplier_type="Manufacturer",
        registration_type="Local", foreign_exporter_id="LOC-2",
        foreign_exporter_country="Egypt", foreign_exporter_country_code="EG",
        address="Cairo", wht_subject=True,
    )
    db.add(dom)
    db.flush()

    with pytest.raises(HTTPException) as exc:
        validate_supplier_invoice(dom, {"amount": 1000, "wht_amount": True})
    assert exc.value.detail["code"] == "WHT_VAT_INVALID"

    assert validate_supplier_invoice(dom, {"amount": 1000, "wht_subject": "false", "wht_deducted": "false"}) is False

    with pytest.raises(HTTPException) as exc:
        validate_supplier_invoice(dom, {"amount": 1000, "wht_subject": False, "vat_amount": -5})
    assert exc.value.detail["code"] == "WHT_VAT_INVALID"

    with pytest.raises(HTTPException) as exc:
        validate_supplier_invoice(dom, {"amount_egp": 11400, "vat_included": "true", "vat_amount": 0})
    assert exc.value.detail["code"] == "WHT_VAT_REQUIRED"


def test_r2_form41_skips_legacy_unresolvable_rows_instead_of_crashing(db):
    from modules.logistics_invoices.model import LogisticsServiceInvoice

    valid = lsi(db, invoice_number="LS-VALID")
    legacy_bad_vat = LogisticsServiceInvoice(
        shipment_id=1, partner_id=1, partner_name="Broker 1", partner_type="clearance",
        invoice_code="LSI-LEG-VAT", invoice_number="LS-LEG-1",
        invoice_date=valid.invoice_date, currency="EGP", exchange_rate=1,
        total_amount_egp=11400, vat_included=True, vat_amount=0,
        wht_subject=None, wht_deducted=True, wht_amount=114, net_payable_egp=11286,
        is_active=True,
    )
    db.add(legacy_bad_vat)
    db.commit()

    report = LogisticsInvoicesService(db).get_wht_form41_report(valid.invoice_date.year)
    assert [r.invoice_number for r in report.records] == ["LS-VALID"]


def test_r2_broker_custody_legacy_foreign_patch_and_model_checks(db):
    from modules.broker_custody.model import (
        BrokerCustodyAdvance, BrokerExpenseItem, BrokerSettlementReceipt,
    )
    from modules.broker_custody.schemas import BrokerExpenseItemUpdate
    from modules.broker_custody.service import BrokerCustodyService

    bsr_cks = {c.name for c in BrokerSettlementReceipt.__table__.constraints if getattr(c, "name", None)}
    bei_cks = {c.name for c in BrokerExpenseItem.__table__.constraints if getattr(c, "name", None)}
    assert any("ck_bsr_vat_amount_nonneg" in n for n in bsr_cks)
    assert any("ck_bei_vat_amount_nonneg" in n for n in bei_cks)

    adv = BrokerCustodyAdvance(
        advance_code="ADV-LEG-F", import_file_id=1, broker_id=2, broker_name="Broker 2",
        advance_amount=5000, disbursement_date=date.today(),
    )
    db.add(adv)
    db.flush()
    item = BrokerExpenseItem(
        advance_id=adv.advance_id, expense_category="HANDLING_AND_PORTERAGE",
        amount=1000, tax_withholding_rate=Decimal("0.01"), tax_withheld_amount=Decimal("10"),
        net_settled_amount=Decimal("990"),
    )
    db.add(item)
    db.commit()

    svc = BrokerCustodyService(db)
    with pytest.raises(HTTPException) as exc:
        svc.update_expense_item(item.item_id, BrokerExpenseItemUpdate(amount=1200))
    assert exc.value.detail["code"] == "WHT_FOREIGN_FORBIDDEN"

    cleared = svc.update_expense_item(item.item_id, BrokerExpenseItemUpdate(wht_subject=False))
    assert cleared.tax_withholding_rate == 0
    assert cleared.tax_withheld_amount == 0
    assert cleared.net_settled_amount == 1000


def test_r2_unpriced_lsi_and_fx_repriced_clearance_warning(db):
    from modules.customs_clearance.model import ClearanceExpenseInvoice
    from modules.financial_settlement.settlement_invoice_aggregators import (
        aggregate_clearance_invoices, aggregate_logistics_service_invoices,
    )
    from modules.logistics_invoices.model import LogisticsServiceInvoice

    unpriced_lsi = LogisticsServiceInvoice(
        shipment_id=1, partner_id=1, partner_name="Broker 1", partner_type="clearance",
        invoice_code="LSI-UNP", invoice_number="LS-UNP",
        invoice_date=date(2026, 1, 1), currency="USD", exchange_rate=0,
        total_amount_fx=100, total_amount_egp=0, vat_included=False, vat_amount=0,
        wht_subject=True, wht_deducted=True, wht_amount=50, net_payable_egp=0,
        is_active=True,
    )
    db.add(unpriced_lsi)
    fx_cl = ClearanceExpenseInvoice(
        import_file_id=1, invoice_code="CL-FX-WARN", invoice_number="CL-FX-1",
        invoice_date=datetime(2026, 1, 1, tzinfo=timezone.utc),
        provider_id=1, provider_name="Broker 1", expense_category="BROKER_FEES",
        currency="USD", amount_fx=100, exchange_rate=1.0, amount_egp=100,
        vat_included=False, vat_amount=14, wht_subject=True, wht_deducted=True,
        wht_amount=1, net_payable_egp=113,
    )
    db.add(fx_cl)
    db.commit()

    lsi_rows = aggregate_logistics_service_invoices(db, 1, preview=True, messages=[])
    assert lsi_rows[0].amount_egp is None
    assert lsi_rows[0].withholding_tax_amount_egp == 0.0

    from modules.currencies.model import Currency, ExchangeRate
    usd = Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$")
    db.add(usd)
    db.flush()
    db.add(ExchangeRate(currency_id=usd.currency_id, commercial_rate=Decimal("50"),
                        customs_rate=Decimal("50"), effective_date=date(2026, 1, 1)))
    db.commit()
    from modules.financial_settlement.landed_cost_engine_service import SettlementFx
    msgs = []
    imp = db.get(ImportFile, 1)
    aggregate_clearance_invoices(db, 1, SettlementFx(db, "commercial"), imp, msgs, [], preview=True)
    assert any(m.code == "WHT_VAT_INVALID" for m in msgs)
    # R3 Finding #4: preview=False blocks ambiguous FX-repriced tax/WHT amounts
    with pytest.raises(HTTPException) as exc:
        aggregate_clearance_invoices(db, 1, SettlementFx(db, "commercial"), imp, [], [], preview=False)
    assert exc.value.detail["code"] == "WHT_VAT_INVALID"
