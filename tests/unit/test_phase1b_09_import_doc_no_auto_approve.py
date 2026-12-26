"""Phase 1B-09: Stop auto-approving drafts and defaulting nullable received_date to today (synthetic data)."""
from __future__ import annotations

from datetime import date
from unittest.mock import MagicMock, patch

from modules.import_documentation import repository as repo
from modules.import_documentation.schemas import AcidRegistrationCreate, ShipmentDocumentCreate


def test_create_shipment_document_defaults_to_draft_and_keeps_missing_received_date_null():
    db = MagicMock()
    schema = ShipmentDocumentCreate(
        doc_name="Commercial Invoice",
        doc_number="SYN-DOC-001",
        issue_date=date(2026, 6, 1),
        received_date=None,
    )
    with patch("modules.import_documentation.repository.generate_shipment_doc_code", return_value="DOC-2026-001"):
        item = repo.create_shipment_document(db, schema, commit=False, user="tester")

    assert item.status == "Draft"
    assert item.status != "Approved"
    assert item.received_date is None
    assert item.issue_date == date(2026, 6, 1)


def test_create_acid_session_does_not_auto_verify_or_accept_discrepancy():
    db = MagicMock()
    schema = AcidRegistrationCreate(
        acid_number="1234567890123456789",
        importer_name="Synthetic Importer",
        importer_tax_id="123456789",
        exporter_name="Synthetic Exporter",
        exporter_reg_id="EX-1",
        exporter_country="DE",
        proforma_invoice_no="SYN-PI-1",
        pol_name="Hamburg",
        pod_name="Alexandria",
        requested_date=date(2026, 6, 1),
        generated_date=date(2026, 6, 2),
        discrepancies_data={"has_discrepancies": True},
        discrepancy_override_reason="Auto test override",
    )
    with patch("modules.import_documentation.repository.generate_acid_code", return_value="ACID-2026-001"):
        item = repo.create_acid_session(db, schema, commit=False, user="tester")

    assert item.status == "Generated"
    assert item.status not in ("Verified", "Discrepancy_Accepted")
