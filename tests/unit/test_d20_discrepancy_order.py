"""Comprehensive tests for D20: Canonical 4-Tier Discrepancy Severity Order."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import database.models  # noqa: F401
from database.database import Base
from modules.docs_customs_approval.model import DiscrepancyRectificationTicket
from modules.docs_customs_approval.service import list_rectification_tickets_service
from modules.import_documentation.discrepancy_order import (
    TIER_1_CODE,
    TIER_2_CODE,
    TIER_3_CODE,
    TIER_4_CODE,
    classify_discrepancy_tier,
    sort_discrepancies,
)
from modules.import_documentation.doc_comparison_engine import (
    FieldComparisonSpec,
    compare_records,
)
from modules.import_documentation.model import (
    DraftBLReviewSession,
    POPackingReconciliationSession,
)
from modules.import_documentation.shipment_document_service import get_central_archive_service
from modules.import_files.model import ImportFile
from modules.smart_document_upload.cross_checker import cross_check_invoice_vs_bl


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    try:
        yield db
    finally:
        db.close()
        engine.dispose()


def test_classify_and_sort_discrepancy_order_canonical():
    assert classify_discrepancy_tier("acid_number") == (1, TIER_1_CODE)
    assert classify_discrepancy_tier("hs_code") == (1, TIER_1_CODE)
    assert classify_discrepancy_tier("pod") == (1, TIER_1_CODE)
    assert classify_discrepancy_tier("total_gross_weight_kg") == (2, TIER_2_CODE)
    assert classify_discrepancy_tier("quantity") == (2, TIER_2_CODE)
    assert classify_discrepancy_tier("uom") == (2, TIER_2_CODE)
    assert classify_discrepancy_tier("currency_code") == (3, TIER_3_CODE)
    assert classify_discrepancy_tier("incoterm") == (3, TIER_3_CODE)
    assert classify_discrepancy_tier("eur1_status") == (3, TIER_3_CODE)
    assert classify_discrepancy_tier("insurance_cost") == (3, TIER_3_CODE)
    assert classify_discrepancy_tier("marks_and_numbers") == (4, TIER_4_CODE)

    items = [
        {"field_key": "marks_and_numbers", "severity": "BLOCKING"},
        {"field_key": "total_amount", "severity": "BLOCKING"},
        {"field_key": "quantity", "severity": "WARNING"},
        {"field_key": "acid_number", "severity": "WARNING"},
        {"field_key": "hs_code", "severity": "BLOCKING"},
    ]
    ordered = sort_discrepancies(items)
    assert [i["field_key"] for i in ordered] == [
        "hs_code",
        "acid_number",
        "quantity",
        "total_amount",
        "marks_and_numbers",
    ]


def test_doc_comparison_engine_orders_by_d20_tier():
    specs = [
        FieldComparisonSpec("marks_and_numbers", "علامات الشحن", "Marks & Numbers", "text"),
        FieldComparisonSpec("currency_code", "العملة", "Currency", "text"),
        FieldComparisonSpec("total_gross_weight_kg", "الوزن القائم", "Gross Weight", "weight"),
        FieldComparisonSpec("acid_number", "رقم ACID", "ACID Number", "acid"),
    ]
    res = compare_records(
        specs,
        expected_data={
            "marks_and_numbers": "M-1",
            "currency_code": "USD",
            "total_gross_weight_kg": 1000,
            "acid_number": "1234567890123456789",
        },
        actual_data={
            "marks_and_numbers": "M-2",
            "currency_code": "EUR",
            "total_gross_weight_kg": 1100,
            "acid_number": "9876543210987654321",
        },
        doc_type="DRAFT_BL",
    )
    tiers = [row["discrepancy_tier"] for row in res["field_results"]]
    assert tiers == [1, 2, 3, 4]
    assert [row["field_key"] for row in res["field_results"]] == [
        "acid_number",
        "total_gross_weight_kg",
        "currency_code",
        "marks_and_numbers",
    ]


def test_cross_checker_annotates_and_sorts_tiers():
    res = cross_check_invoice_vs_bl(
        invoice_data={
            "acid_number": "1234567890123456789",
            "total_gross_weight_kg": 1000,
            "incoterms": "FOB",
            "invoice_date": "2026-12-05",
        },
        bl_data={
            "acid_number": "9999999999999999999",
            "total_gross_weight_kg": 1500,
            "freight_payment_term": "FREIGHT PREPAID",
            "issue_date": "2026-12-01",
        },
    )
    tiers = [row["discrepancy_tier"] for row in res["audit_matrix"]]
    assert tiers == sorted(tiers)
    assert res["audit_matrix"][0]["discrepancy_tier"] == 1
    assert res["issues"]
    issue_tiers = [i["discrepancy_tier"] for i in res["issues"]]
    assert issue_tiers == sorted(issue_tiers)


def test_central_archive_and_dca_tickets_follow_d20_order(db_session):
    imp = ImportFile(
        import_file_code="IMP-D20-01",
        company_name="Comp",
        supplier_name="Supp",
        status="Open",
        is_active=True,
    )
    db_session.add(imp)
    db_session.flush()

    db_session.add(
        POPackingReconciliationSession(
            session_code="POPR-D20-01",
            import_file_id=imp.import_file_id,
            final_invoice_number="INV-1",
            total_invoice_amount=1000.0,
            total_packages=10,
            total_gross_weight_kg=500.0,
            currency="USD",
            header_discrepancies=[
                {"field": "invoice_amount", "severity": "CRITICAL", "issue": "Amount diff"},
                {"field": "gross_weight_kg", "severity": "WARNING", "issue": "Weight diff"},
            ],
            is_active=True,
        )
    )
    db_session.add(
        DraftBLReviewSession(
            bl_review_code="DBL-D20-01",
            import_file_id=imp.import_file_id,
            draft_bl_number="BL-1",
            status="MODIFICATIONS_REQUESTED",
            comparison_matrix=[
                {"field_key": "marks_and_numbers", "status": "MISMATCH_MINOR", "severity": "WARNING"},
                {"field_key": "acid_number", "status": "MISMATCH_CRITICAL", "severity": "BLOCKING"},
            ],
            is_active=True,
        )
    )
    db_session.add_all(
        [
            DiscrepancyRectificationTicket(
                ticket_code="TCK-D20-4",
                import_file_id=imp.import_file_id,
                issue_category="Other",
                severity="Critical",
                description="Stamp missing",
                status="Open",
                created_at=datetime.now(timezone.utc),
            ),
            DiscrepancyRectificationTicket(
                ticket_code="TCK-D20-3",
                import_file_id=imp.import_file_id,
                issue_category="Value Mismatch",
                severity="Major",
                description="Total differs",
                status="Open",
                created_at=datetime.now(timezone.utc),
            ),
            DiscrepancyRectificationTicket(
                ticket_code="TCK-D20-2",
                import_file_id=imp.import_file_id,
                issue_category="Weight Discrepancy",
                severity="Minor",
                description="Gross weight differs",
                status="Open",
                created_at=datetime.now(timezone.utc),
            ),
            DiscrepancyRectificationTicket(
                ticket_code="TCK-D20-1",
                import_file_id=imp.import_file_id,
                issue_category="Missing ACID",
                severity="Minor",
                description="ACID missing",
                status="Open",
                created_at=datetime.now(timezone.utc),
            ),
        ]
    )
    db_session.commit()

    archive = get_central_archive_service(db_session, imp.import_file_id)
    arc_tiers = [d["discrepancy_tier"] for d in archive.all_rectifications_checklist]
    assert arc_tiers == [1, 2, 3, 4]

    tickets = list_rectification_tickets_service(db_session, import_file_id=imp.import_file_id)
    assert [t.discrepancy_tier for t in tickets] == [1, 2, 3, 4]
    assert [t.ticket_code for t in tickets] == ["TCK-D20-1", "TCK-D20-2", "TCK-D20-3", "TCK-D20-4"]


def test_boundary_aware_negative_collisions_and_ticket_pagination(db_session):
    # Negative collision checks (boundary-aware token matching)
    assert classify_discrepancy_tier("insurance_policy") == (3, TIER_3_CODE)
    assert classify_discrepancy_tier("insurance_policy_no") == (3, TIER_3_CODE)
    assert classify_discrepancy_tier("original_invoice_received") == (4, TIER_4_CODE)
    assert classify_discrepancy_tier("original_documents_delay") == (4, TIER_4_CODE)
    assert classify_discrepancy_tier("discount_amount") == (3, TIER_3_CODE)
    assert classify_discrepancy_tier("unit_price") == (3, TIER_3_CODE)
    assert classify_discrepancy_tier("bank_account_no") == (4, TIER_4_CODE)
    assert classify_discrepancy_tier("CHK_HDR_EXP_REG") == (1, TIER_1_CODE)

    # Category precedence + pagination ordering (Tier 1 older ticket MUST appear on page 1)
    imp = ImportFile(
        import_file_code="IMP-D20-PAG",
        company_name="Comp",
        supplier_name="Supp",
        status="Open",
        is_active=True,
    )
    db_session.add(imp)
    db_session.flush()

    t_tier1_old = DiscrepancyRectificationTicket(
        ticket_code="TCK-PAG-1",
        import_file_id=imp.import_file_id,
        issue_category="Missing ACID",
        severity="Minor",
        description="Old tier 1 ticket",
        status="Open",
        created_at=datetime.now(timezone.utc),
    )
    t_tier3_orig = DiscrepancyRectificationTicket(
        ticket_code="TCK-PAG-3A",
        import_file_id=imp.import_file_id,
        issue_category="Value Mismatch",
        severity="Major",
        description="FOB value differs from original proforma",
        status="Open",
        created_at=datetime.now(timezone.utc),
    )
    t_tier3_disc = DiscrepancyRectificationTicket(
        ticket_code="TCK-PAG-3B",
        import_file_id=imp.import_file_id,
        issue_category="Value Mismatch",
        severity="Major",
        description="Supplier discount not applied",
        status="Open",
        created_at=datetime.now(timezone.utc),
    )
    t_tier4_new = DiscrepancyRectificationTicket(
        ticket_code="TCK-PAG-4",
        import_file_id=imp.import_file_id,
        issue_category="Other",
        severity="Critical",
        description="Stamp missing",
        status="Open",
        created_at=datetime.now(timezone.utc),
    )
    db_session.add_all([t_tier1_old, t_tier3_orig, t_tier3_disc, t_tier4_new])
    db_session.commit()

    page1, total = list_rectification_tickets_service(
        db_session, import_file_id=imp.import_file_id, skip=0, limit=1, return_total=True
    )
    assert total == 4
    assert [t.ticket_code for t in page1] == ["TCK-PAG-1"]
    assert page1[0].discrepancy_tier == 1

    all_tickets = list_rectification_tickets_service(db_session, import_file_id=imp.import_file_id)
    by_code = {t.ticket_code: t.discrepancy_tier for t in all_tickets}
    assert by_code["TCK-PAG-3A"] == 3
    assert by_code["TCK-PAG-3B"] == 3
    assert by_code["TCK-PAG-4"] == 4
