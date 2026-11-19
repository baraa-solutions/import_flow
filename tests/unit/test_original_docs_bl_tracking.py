"""
Unit Tests for WP-1B: Originals Collection Full-Set B/L Tracking
tests/unit/test_original_docs_bl_tracking.py
"""

from unittest.mock import MagicMock
import pytest

from modules.original_documents_collection.schemas import (
    OriginalDocumentItem,
    BLOriginalCopyRow,
)
from modules.original_documents_collection.service import (
    check_bl_originals_completeness,
    resolve_draft_bl_originals_issued,
)


def test_bl_originals_3_of_3_ok():
    """When all 3 issued originals are received, no warning is triggered."""
    copies = [
        BLOriginalCopyRow(copy_number=1, is_received=True, received_by="Ahmed"),
        BLOriginalCopyRow(copy_number=2, is_received=True, received_by="Ahmed"),
        BLOriginalCopyRow(copy_number=3, is_received=True, received_by="Ahmed"),
    ]
    doc = OriginalDocumentItem(
        category="Shipping",
        document_name="Final House Bill of Lading",
        originals_issued=3,
        originals_received_count=3,
        original_copies=copies,
        is_received=True,
    )
    finding = check_bl_originals_completeness([doc])
    assert finding is None


def test_bl_originals_2_of_3_triggers_warning():
    """When 2 of 3 originals are received, trigger ORIG_BL_SET_INCOMPLETE warning."""
    copies = [
        BLOriginalCopyRow(copy_number=1, is_received=True, received_by="Ahmed"),
        BLOriginalCopyRow(copy_number=2, is_received=True, received_by="Ahmed"),
        BLOriginalCopyRow(copy_number=3, is_received=False),
    ]
    doc = OriginalDocumentItem(
        category="Shipping",
        document_name="Final House Bill of Lading",
        originals_issued=3,
        originals_received_count=2,
        original_copies=copies,
        is_received=False,
    )
    finding = check_bl_originals_completeness([doc])
    assert finding is not None
    assert finding["code"] == "ORIG_BL_SET_INCOMPLETE"
    assert finding["severity"] == "WARNING"
    assert finding["is_blocking"] is False
    assert finding["received"] == 2
    assert finding["issued"] == 3
    assert "2 of 3" in finding["message_en"]
    assert "2 of 3" in finding["summary_display"]
    assert "2" in finding["message_ar"] and "3" in finding["message_ar"]


def test_bl_originals_electronic_suppression():
    """Electronic B/L (CargoX / Telex release) suppresses incomplete set warning."""
    # Marked electronic via flag
    doc1 = OriginalDocumentItem(
        category="Shipping",
        document_name="Final House Bill of Lading",
        originals_issued=3,
        originals_received_count=1,
        is_electronic=True,
    )
    assert check_bl_originals_completeness([doc1]) is None

    # Marked electronic via platform
    doc2 = OriginalDocumentItem(
        category="Shipping",
        document_name="Final House Bill of Lading",
        originals_issued=3,
        originals_received_count=1,
        electronic_platform="CargoX",
    )
    assert check_bl_originals_completeness([doc2]) is None

    # Marked electronic via remarks (e.g. CargoX / Telex Release)
    doc3 = OriginalDocumentItem(
        category="Shipping",
        document_name="Bill of Lading",
        originals_issued=3,
        originals_received_count=0,
        remarks="Transferred via CargoX electronic platform",
    )
    assert check_bl_originals_completeness([doc3]) is None


def test_bl_originals_no_issued_value_no_rule_fires():
    """When originals_issued is None or 0, no rule fires."""
    doc = OriginalDocumentItem(
        category="Shipping",
        document_name="Final House Bill of Lading",
        originals_issued=None,
        is_received=False,
    )
    assert check_bl_originals_completeness([doc]) is None

    doc_zero = OriginalDocumentItem(
        category="Shipping",
        document_name="Final House Bill of Lading",
        originals_issued=0,
        is_received=False,
    )
    assert check_bl_originals_completeness([doc_zero]) is None


def test_resolve_draft_bl_originals_issued_getattr_guard():
    """Resolves originals_issued from DraftBLReviewSession using getattr guard."""
    mock_db = MagicMock()
    mock_session = MagicMock()
    mock_session.originals_issued = 3
    mock_db.query.return_value.filter.return_value.order_by.return_value.first.return_value = mock_session

    val = resolve_draft_bl_originals_issued(mock_db, 101)
    assert val == 3

    # When attribute does not exist on legacy session row
    del mock_session.originals_issued
    val_none = resolve_draft_bl_originals_issued(mock_db, 101)
    assert val_none is None
