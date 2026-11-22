"""Unit tests for the Today Operational Pulse endpoint and service."""

from datetime import date, timedelta

from fastapi.testclient import TestClient

import main
import modules.auth.permissions as auth_permissions
from modules.currencies.model import Currency, ExchangeRate
from modules.demurrage_detention.model import DemurrageTracking
from modules.file_closure.validators import FILE_STATUS_CLOSED_PENDING
from modules.import_companies.model import ImportCompany
from modules.import_documentation.model import ShipmentDocumentItem
from modules.import_files.model import ImportFile
from modules.pulse.service import get_today_pulse_service


def test_pulse_today_requires_authentication(monkeypatch):
    monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)
    client = TestClient(main.app)
    res = client.get("/api/v1/pulse/today")
    assert res.status_code == 401


def test_pulse_today_endpoint_returns_expected_contract():
    client = TestClient(main.app)
    res = client.get("/api/v1/pulse/today")
    assert res.status_code == 200
    body = res.json()
    assert "date" in body
    assert "active_files_count" in body
    assert "active_files" in body
    assert "alerts" in body
    assert set(body["alerts"].keys()) == {
        "demurrage_expiring_48h",
        "cost_overruns",
        "blocking_missing_docs",
    }
    assert set(body["summary"].keys()) == {
        "critical",
        "warning",
        "pending_closure_files",
    }


def test_pulse_service_aggregates_all_three_alerts_and_pending_closure(db_session):
    today = date.today()
    company = ImportCompany(
        importer_name="Pulse Test Company",
        vat_id="999-888-777",
        registration_number="99887",
        address="Cairo, Egypt",
        country="Egypt",
        importer_id="IMP-PULSE-01",
        importer_id_expiry=date(2028, 1, 1),
        vat_id_expiry=date(2028, 1, 1),
        registration_expiry=date(2028, 1, 1),
    )
    db_session.add(company)
    db_session.flush()

    usd = db_session.query(Currency).filter(Currency.currency_code == "USD").first()
    if not usd:
        usd = Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True)
        db_session.add(usd)
        db_session.flush()
    db_session.add(
        ExchangeRate(
            currency_id=usd.currency_id,
            effective_date=today,
            customs_rate=50.0,
            commercial_rate=50.0,
            is_active=True,
        )
    )

    active_file = ImportFile(
        import_file_code="IMP-PULSE-ACTIVE-01",
        company_id=company.company_id,
        company_name=company.importer_name,
        supplier_name="Pulse Supplier",
        status="Active",
        estimated_cost=1000.0,
        estimated_cost_currency="USD",
        actual_landed_cost_total_egp=65000.0,
        is_customs_released=False,
        is_active=True,
    )
    pending_closure_file = ImportFile(
        import_file_code="IMP-PULSE-PENDING-02",
        company_id=company.company_id,
        company_name=company.importer_name,
        supplier_name="Pulse Supplier",
        status=FILE_STATUS_CLOSED_PENDING,
        is_active=True,
    )
    db_session.add_all([active_file, pending_closure_file])
    db_session.flush()

    # Discharge 13 days ago with default 14 free days => 1 day remaining (<= 2 days)
    db_session.add(
        DemurrageTracking(
            tracking_code="DND-PULSE-001",
            import_file_id=active_file.import_file_id,
            import_file_code=active_file.import_file_code,
            carrier_name="Maersk",
            bill_of_lading_no="BL-PULSE-01",
            port_name="Alexandria",
            discharge_date=today - timedelta(days=13),
            exchange_rate=50.0,
            status="Warning",
            is_active=True,
        )
    )

    db_session.add(
        ShipmentDocumentItem(
            document_code="DOC-PULSE-001",
            import_file_id=active_file.import_file_id,
            doc_name="Bill of Lading (B/L)",
            doc_number="BL-DOC-01",
            status="Draft",
            received_date=None,
            is_active=True,
        )
    )
    db_session.flush()

    pulse = get_today_pulse_service(db_session)

    overrun_codes = {a.import_file_code for a in pulse.alerts.cost_overruns}
    demurrage_codes = {a.tracking_code for a in pulse.alerts.demurrage_expiring_48h}
    doc_codes = {a.document_code for a in pulse.alerts.blocking_missing_docs}
    active_codes = {f.import_file_code for f in pulse.active_files}

    assert "IMP-PULSE-ACTIVE-01" in active_codes
    assert "IMP-PULSE-PENDING-02" not in active_codes
    assert "IMP-PULSE-ACTIVE-01" in overrun_codes
    assert "DND-PULSE-001" in demurrage_codes
    assert "DOC-PULSE-001" in doc_codes
    assert pulse.summary.pending_closure_files >= 1
    assert pulse.summary.critical >= 2
    assert pulse.summary.warning >= 2
