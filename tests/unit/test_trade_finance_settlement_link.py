"""Unit tests verifying Trade Finance LC charges and FX hedging variance link into actual settlement aggregation."""

from datetime import date

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import main  # noqa: F401 - registers all models on Base.metadata
from database.database import Base
from modules.financial_settlement.actual_settlement_service import (
    aggregate_shipment_invoices_service,
)
from modules.import_companies.model import ImportCompany
from modules.import_files.model import ImportFile
from modules.trade_finance.model import (
    FxHedgingAndVariance,
    ImportFinanceInstrument,
    LcBankCharge,
)


def test_aggregate_invoices_includes_trade_finance_charges_and_fx_loss():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()
    try:
        today = date.today()
        company = ImportCompany(
            importer_name="TMF Settlement Co",
            vat_id="888-777-666",
            registration_number="88776",
            address="Alexandria, Egypt",
            country="Egypt",
            importer_id="IMP-TMF-01",
            importer_id_expiry=date(2028, 1, 1),
            vat_id_expiry=date(2028, 1, 1),
            registration_expiry=date(2028, 1, 1),
        )
        db.add(company)
        db.flush()

        imp = ImportFile(
            import_file_code="IMP-TMF-001",
            company_id=company.company_id,
            company_name=company.importer_name,
            supplier_name="TMF Supplier",
            status="Active",
            is_active=True,
        )
        db.add(imp)
        db.flush()

        inst = ImportFinanceInstrument(
            instrument_type="LC",
            instrument_number="LC-TMF-001",
            import_file_id=imp.import_file_id,
            issuing_bank="National Bank of Egypt",
            currency="USD",
            amount=10000.0,
            status="ISSUED",
            is_active=True,
        )
        db.add(inst)
        db.flush()

        charge = LcBankCharge(
            finance_instrument_id=inst.id,
            charge_type="ISSUANCE_COMMISSION",
            currency="EGP",
            amount=5000.0,
            amount_egp=5000.0,
            debit_date=today,
            swift_reference="SWF-TMF-01",
            is_active=True,
        )
        fx_loss = FxHedgingAndVariance(
            finance_instrument_id=inst.id,
            foreign_currency="USD",
            original_amount=1000.0,
            booking_date=today,
            booking_rate=48.0,
            booking_total_egp=48000.0,
            settlement_date=today,
            settlement_rate=50.0,
            settlement_total_egp=50000.0,
            hedging_contract_ref="FX-TMF-01",
            variance_amount_egp=2000.0,
            variance_nature="UNFAVORABLE_LOSS",
            is_active=True,
        )
        db.add_all([charge, fx_loss])
        db.commit()

        res = aggregate_shipment_invoices_service(db, imp.import_file_id)
        by_id = {inv.invoice_id: inv for inv in res.invoices}

        assert f"TMF-CHG-{charge.id}" in by_id
        assert by_id[f"TMF-CHG-{charge.id}"].amount_egp == 5000.0
        assert by_id[f"TMF-CHG-{charge.id}"].party_name == "National Bank of Egypt"

        assert f"TMF-FX-{fx_loss.id}" in by_id
        assert by_id[f"TMF-FX-{fx_loss.id}"].amount_egp == 2000.0
        assert res.total_invoices_count >= 2
        assert sum(inv.amount_egp for inv in res.invoices) >= 7000.0
    finally:
        db.close()
