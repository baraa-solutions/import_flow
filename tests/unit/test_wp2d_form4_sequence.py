"""
Unit Tests for WP-2D: Bank Form 4 Sequence Rules and Timeline (Batch 2).
tests/unit/test_wp2d_form4_sequence.py
"""

from datetime import date, datetime, timezone
import pytest
from unittest.mock import MagicMock, patch

from modules.bank_form4.sequence_rules import (
    FORM4_BEFORE_FINAL_DOCS,
    build_form4_timeline,
    validate_form4_sequence,
)
from modules.bank_form4.validators import check_form4_sequence
from modules.bank_form4.service import BankForm4Service


# ==============================================================================
# Reference Shipment Constants (SCAS / Suzhou Yuheng Textile)
# ==============================================================================
REF_ACID = "5281534391025810014"
REF_IMPORTER_EN = "SCAS FOR CONSTRUCTION AND FINISHING"
REF_IMPORTER_AR = "سكاس للتشييد والبناء والتشطيبات"
REF_BL_NUMBER = "NBCY2609067"
REF_ON_BOARD_DATE = date(2026, 10, 14)
REF_COO_ISSUE_DATE = date(2026, 10, 22)
REF_FORM4_NUMBER = "540024412600076900"
REF_FORM4_ISSUE_DATE = date(2026, 11, 9)


# ==============================================================================
# 1. Reference Shipment & Normal Sequence Tests
# ==============================================================================

def test_reference_shipment_form4_after_on_board_produces_no_finding():
    """
    Business Decision:
    A Form 4 issued AFTER the on-board date is NORMAL (the bank requires the final
    stamped shipment documents first). Never warn for that.
    Reference shipment: On-board 2026-10-14, Form 4 2026-11-09.
    """
    # Docs approved on 2026-10-25, Form 4 issued on 2026-11-09, On-board 2026-10-14
    findings = validate_form4_sequence(
        form4_issue_date=REF_FORM4_ISSUE_DATE,
        docs_approval_date=date(2026, 10, 25),
        on_board_date=REF_ON_BOARD_DATE,
    )
    assert findings == [], "Form 4 issued after on-board and after docs approval must produce NO finding"


def test_form4_after_on_board_without_docs_approval_date_produces_no_finding():
    """Form 4 on 2026-11-09 with on-board 2026-10-14 and missing docs approval produces nothing."""
    findings = validate_form4_sequence(
        form4_issue_date=REF_FORM4_ISSUE_DATE,
        docs_approval_date=None,
        on_board_date=REF_ON_BOARD_DATE,
    )
    assert findings == []


# ==============================================================================
# 2. Anomaly: Form 4 BEFORE Final Docs Approval Tests
# ==============================================================================

def test_form4_before_docs_approval_produces_warning():
    """
    Anomalous sequence: Form 4 issue date is earlier than final documents approval date.
    Must produce FORM4_BEFORE_FINAL_DOCS warning.
    """
    f4_date = date(2026, 10, 10)
    docs_approval = date(2026, 10, 20)
    on_board = REF_ON_BOARD_DATE  # 2026-10-14

    findings = validate_form4_sequence(
        form4_issue_date=f4_date,
        docs_approval_date=docs_approval,
        on_board_date=on_board,
    )

    assert len(findings) == 1
    finding = findings[0]
    assert finding["issue_code"] == FORM4_BEFORE_FINAL_DOCS
    assert finding["severity"] == "WARNING"
    assert finding["field"] == "form4_issue_date"
    assert finding["form4_issue_date"] == "2026-10-10"
    assert finding["docs_approval_date"] == "2026-10-20"
    assert finding["on_board_date"] == "2026-10-14"

    # Bilingual messages
    assert "2026-10-10" in finding["message_ar"]
    assert "2026-10-20" in finding["message_ar"]
    assert "سابق لتاريخ اعتماد المستندات" in finding["message_ar"]

    assert "2026-10-10" in finding["message_en"]
    assert "2026-10-20" in finding["message_en"]
    assert "earlier than final documents approval date" in finding["message_en"]


def test_form4_on_same_day_as_docs_approval_produces_no_finding():
    """Form 4 issued on the exact same date as docs approval is valid."""
    same_date = date(2026, 10, 20)
    findings = validate_form4_sequence(
        form4_issue_date=same_date,
        docs_approval_date=same_date,
        on_board_date=REF_ON_BOARD_DATE,
    )
    assert findings == []


# ==============================================================================
# 3. Missing Dates Tests
# ==============================================================================

def test_missing_dates_produce_nothing():
    """Missing dates must gracefully produce no findings."""
    assert validate_form4_sequence(None, None) == []
    assert validate_form4_sequence(None, date(2026, 10, 20)) == []
    assert validate_form4_sequence(date(2026, 11, 9), None) == []
    assert validate_form4_sequence("", "") == []
    assert validate_form4_sequence(None, None, on_board_date=REF_ON_BOARD_DATE) == []


def test_string_dates_parsing_support():
    """Supports ISO string formatted dates."""
    findings = validate_form4_sequence(
        form4_issue_date="2026-10-05",
        docs_approval_date="2026-10-15",
        on_board_date="2026-10-14",
    )
    assert len(findings) == 1
    assert findings[0]["issue_code"] == FORM4_BEFORE_FINAL_DOCS


# ==============================================================================
# 4. Timeline Construction Tests
# ==============================================================================

def test_build_form4_timeline_structure():
    """Verify complete 4-milestone timeline structure with reference milestone."""
    timeline = build_form4_timeline(
        import_file_id=101,
        form4_issue_date=REF_FORM4_ISSUE_DATE,
        docs_approval_date=date(2026, 10, 20),
        request_date=date(2026, 10, 22),
        on_board_date=REF_ON_BOARD_DATE,
    )

    assert timeline["import_file_id"] == 101
    assert timeline["has_warnings"] is False
    assert timeline["is_valid_sequence"] is True
    assert len(timeline["milestones"]) == 4

    keys = [m["milestone_key"] for m in timeline["milestones"]]
    assert keys == ["final_docs_approved", "submitted_to_bank", "form4_issued", "shipped_on_board"]

    # Shipped on-board is explicitly marked as reference only
    ob_milestone = next(m for m in timeline["milestones"] if m["milestone_key"] == "shipped_on_board")
    assert ob_milestone["is_reference"] is True
    assert ob_milestone["step_number"] is None
    assert "مرجعي" in ob_milestone["label_ar"]
    assert "Reference" in ob_milestone["label_en"]

    # Other milestones are ordered operational steps
    docs_milestone = next(m for m in timeline["milestones"] if m["milestone_key"] == "final_docs_approved")
    assert docs_milestone["is_reference"] is False
    assert docs_milestone["step_number"] == 1
    assert docs_milestone["status"] == "COMPLETED"
    assert docs_milestone["date"] == "2026-10-20"


def test_build_form4_timeline_with_warning():
    """Verify timeline reflects warning when Form 4 precedes docs approval."""
    timeline = build_form4_timeline(
        import_file_id=101,
        form4_issue_date=date(2026, 10, 10),
        docs_approval_date=date(2026, 10, 20),
        on_board_date=REF_ON_BOARD_DATE,
    )

    assert timeline["has_warnings"] is True
    assert timeline["is_valid_sequence"] is False
    assert len(timeline["findings"]) == 1
    assert timeline["findings"][0]["issue_code"] == FORM4_BEFORE_FINAL_DOCS


# ==============================================================================
# 5. Service & Validator Integration Tests
# ==============================================================================

def test_validators_check_form4_sequence_wrapper():
    """Test check_form4_sequence helper in modules.bank_form4.validators."""
    findings = check_form4_sequence(
        form4_issue_date=date(2026, 10, 10),
        docs_approval_date=date(2026, 10, 20),
    )
    assert len(findings) == 1
    assert findings[0]["issue_code"] == FORM4_BEFORE_FINAL_DOCS


def test_bank_form4_service_timeline_resolution():
    """Test BankForm4Service.get_record_timeline and get_file_timeline with mocked DB."""
    mock_db = MagicMock()
    service = BankForm4Service(mock_db)

    # Mock get_record
    mock_record = MagicMock()
    mock_record.import_file_id = 42
    mock_record.form4_issue_date = REF_FORM4_ISSUE_DATE
    service.repo.get_by_id = MagicMock(return_value=mock_record)

    with patch("modules.bank_form4.sequence_rules.resolve_final_docs_approval_date", return_value=date(2026, 10, 20)):
        with patch("modules.bank_form4.sequence_rules.resolve_on_board_date", return_value=REF_ON_BOARD_DATE):
            timeline = service.get_record_timeline(form4_id=1)

            assert timeline["import_file_id"] == 42
            assert timeline["is_valid_sequence"] is True
            assert timeline["form4_issue_date"] == "2026-11-09"
            assert timeline["docs_approval_date"] == "2026-10-20"
            assert timeline["on_board_date"] == "2026-10-14"


def test_banking_document_service_enrich_response_timeline():
    """Test enrich_banking_response attaches timeline and sequence findings."""
    from modules.import_documentation.banking_document_service import enrich_banking_response
    from modules.import_documentation.model import BankingDocumentSession

    mock_db = MagicMock()
    mock_doc = MagicMock(spec=BankingDocumentSession)
    mock_doc.bank_doc_id = 1
    mock_doc.bank_doc_code = "BD-001"
    mock_doc.doc_type = "Form 4"
    mock_doc.import_file_id = 99
    mock_doc.po_id = 10
    mock_doc.bank_id = 5
    mock_doc.bank_name = "National Bank of Egypt"
    mock_doc.doc_reference_number = "540024412600076900"
    mock_doc.amount = 39820.0
    mock_doc.currency_code = "USD"
    mock_doc.request_date = date(2026, 10, 25)
    mock_doc.received_date = REF_FORM4_ISSUE_DATE  # 2026-11-09
    mock_doc.execution_days = 15
    mock_doc.issue_date = REF_FORM4_ISSUE_DATE
    mock_doc.expiry_date = None
    mock_doc.status = "Received"
    mock_doc.notes = None
    mock_doc.tax_coding_sheet_status = "UPLOADED_BY_ACCOUNTANT"
    mock_doc.tax_coding_sheet_file_url = None
    mock_doc.tax_coding_pulled_date = date(2026, 10, 18)
    mock_doc.tax_coding_broker_id = None
    mock_doc.tax_coding_broker_name = None
    mock_doc.tax_coding_uploaded_date = date(2026, 10, 19)
    mock_doc.tax_coding_accountant_name = "Accountant"
    mock_doc.items_pulled_verified = True
    mock_doc.items_pulled_date = date(2026, 10, 20)
    mock_doc.items_count_total = 180
    mock_doc.items_count_coded = 180
    mock_doc.regulatory_bodies_detected = []
    mock_doc.nafeza_bank_link_status = "LINKED_TO_BANK"
    mock_doc.nafeza_bank_link_date = date(2026, 10, 21)
    mock_doc.nafeza_linked_bank_id = 5
    mock_doc.nafeza_linked_bank_name = "National Bank of Egypt"
    mock_doc.swift_executing_bank_id = 5
    mock_doc.swift_executing_bank_name = "National Bank of Egypt"
    mock_doc.swift_reference_no = "SWIFT98765"
    mock_doc.is_bank_matching_swift = True
    mock_doc.is_active = True
    mock_doc.created_at = datetime.now(timezone.utc)
    mock_doc.updated_at = datetime.now(timezone.utc)
    mock_doc.created_by = "test"
    mock_doc.updated_by = "test"

    with patch("modules.import_documentation.banking_document_service.get_swift_coverage_for_file", return_value=None):
        with patch("modules.bank_form4.sequence_rules.resolve_final_docs_approval_date", return_value=date(2026, 10, 20)):
            with patch("modules.bank_form4.sequence_rules.resolve_on_board_date", return_value=REF_ON_BOARD_DATE):
                enriched = enrich_banking_response(mock_db, mock_doc)

                assert enriched.can_submit_form4 is True
                assert hasattr(enriched, "timeline")
                timeline = getattr(enriched, "timeline")
                assert timeline is not None
                assert timeline["is_valid_sequence"] is True
                assert len(timeline["findings"]) == 0
