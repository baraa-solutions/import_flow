"""
Unit tests for Docs Customs Approval Hub (DCA-001)
"""

import main
import pytest
from datetime import date
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from database.database import Base

from modules.import_companies.model import ImportCompany
from modules.suppliers.model import Supplier
from modules.purchase_orders.model import PurchaseOrder, POLineItem
from modules.import_files.model import ImportFile
from modules.import_documentation.model import AcidRegistrationSession
from fastapi import HTTPException
from modules.docs_customs_approval.model import (
    CustomsDocumentApproval,
    DiscrepancyRectificationTicket,
    DocsCustomsApprovalSession,
)
from modules.docs_customs_approval.schemas import (
    CustomsDocumentApprovalCreate,
    CommercialReviewPayload,
    CustomsBrokerReviewPayload,
    DiscrepancyTicketCreate,
    DiscrepancyTicketUpdate,
    DiscrepancyTicketResolve,
    DocsCustomsApprovalSessionCreate,
)
from modules.users.model import User, Role
from modules.auth.seed_rbac import seed_rbac
from modules.auth.security import create_access_token, hash_password
from modules.auth.permissions import invalidate_permission_cache

import modules.docs_customs_approval.service as service


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:", echo=False)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture
def setup_import_data(db_session):
    company = ImportCompany(
        company_id=1,
        importer_name="Al-Ahram Trading",
        vat_id="100-200-300",
        vat_id_expiry=date(2028, 1, 1),
        registration_number="CR-12345",
        registration_expiry=date(2028, 1, 1),
        importer_id="CARD-999",
        importer_id_expiry=date(2028, 1, 1),
        address="Cairo, Egypt",
        country="Egypt",
        is_active=True,
    )
    db_session.add(company)

    supplier = Supplier(
        supplier_id=1,
        company_name="Shanghai Machinery Corp",
        supplier_code="SUP-CN-001",
        supplier_type="Manufacturer",
        registration_type="Foreign Exporter",
        foreign_exporter_id="VAT-CN-999",
        foreign_exporter_country="China",
        foreign_exporter_country_code="CN",
        address="Shanghai, China",
        is_active=True,
    )
    db_session.add(supplier)
    db_session.commit()

    po = PurchaseOrder(
        po_id=1,
        po_number="PO-2026-9001",
        project_id=1,
        company_id=company.company_id,
        supplier_id=supplier.supplier_id,
        incoterm_id=1,
        currency_id=1,
        total_amount_fob=50000.0,
        is_active=True,
    )
    db_session.add(po)
    db_session.commit()

    line = POLineItem(
        po_id=po.po_id,
        item_code="ITM-01",
        description_ar="أجهزة تكييف الهواء",
        description_en="Air Conditioners",
        country_of_origin="China",
        quantity=100.0,
        unit_price=500.0,
        total_price=50000.0,
    )
    db_session.add(line)
    db_session.commit()

    file = ImportFile(
        import_file_id=1,
        import_file_code="IMP-2026-8888",
        custom_file_number="FILE-8888",
        company_id=company.company_id,
        company_name="Al-Ahram Trading",
        supplier_name="Shanghai Machinery Corp",
        po_number="PO-2026-9001",
        acid_number="1234567890123456789",
        status="In Progress",
        current_stage="STAGE_05_DRAFT_DOCS",
        is_active=True,
    )
    db_session.add(file)
    db_session.commit()

    acid = AcidRegistrationSession(
        acid_code="ACID-2026-0001",
        acid_number="1234567890123456789",
        import_file_id=file.import_file_id,
        importer_name="Al-Ahram Trading",
        importer_tax_id="100-200-300",
        exporter_name="Shanghai Machinery Corp",
        exporter_reg_id="VAT-CN-999",
        exporter_country="China",
        proforma_invoice_no="PI-2026-01",
        pol_name="Shanghai",
        pod_name="Alexandria",
        expiry_date=date(2028, 1, 1),
        is_active=True,
    )
    db_session.add(acid)
    db_session.commit()

    return file


def test_create_and_auto_generate_approvals(db_session, setup_import_data):
    file = setup_import_data

    # 1. Create specific approval
    payload = CustomsDocumentApprovalCreate(
        import_file_id=file.import_file_id,
        document_type="Commercial Invoice",
        document_reference_no="INV-2026-01",
        document_date=date(2026, 8, 15),
    )
    approval = service.create_approval_service(db_session, payload)
    assert approval.approval_id is not None
    assert approval.approval_code.startswith(f"CDA-{date.today().year}-")
    assert approval.document_type == "Commercial Invoice"

    # 2. Auto generate remaining checklist
    all_approvals = service.auto_generate_approvals_for_import_file_service(db_session, file.import_file_id)
    assert len(all_approvals) >= 7
    types = [a.document_type for a in all_approvals]
    assert "Bill of Lading" in types
    assert "Certificate of Origin" in types
    assert "Bank Form 4" in types


def test_cross_document_matrix_audit(db_session, setup_import_data):
    file = setup_import_data

    audit_res = service.run_cross_document_matrix_check_service(db_session, file.import_file_id)
    assert audit_res.import_file_id == file.import_file_id
    assert audit_res.total_checks >= 5
    assert audit_res.overall_compliance in ("Fully Compliant", "Discrepancies Found")

    # Verify ACID check was performed and matched
    acid_check = next((c for c in audit_res.checks if "ACID" in c.parameter), None)
    assert acid_check is not None
    assert acid_check.status == "Match"


def test_dual_tiered_review_flow(db_session, setup_import_data):
    file = setup_import_data

    payload = CustomsDocumentApprovalCreate(
        import_file_id=file.import_file_id,
        document_type="Bill of Lading",
        document_reference_no="MSCU1234567",
    )
    approval = service.create_approval_service(db_session, payload)

    # 1. Commercial Review
    comm_payload = CommercialReviewPayload(
        reviewer_name="Ahmed Import Specialist",
        status="Approved",
        notes="All commercial terms verified.",
    )
    updated_comm = service.submit_commercial_review_service(db_session, approval.approval_id, comm_payload)
    assert updated_comm.commercial_status == "Approved"
    assert updated_comm.commercial_reviewed_by == "Ahmed Import Specialist"
    assert updated_comm.overall_status == "Under Review"

    # 2. Customs Broker Review
    broker_payload = CustomsBrokerReviewPayload(
        broker_name="Nile Customs Clearance LLC",
        reviewer_name="Mohamed Licensed Broker",
        status="Approved",
        notes="Customs tariff and Egyptian regulatory approvals verified.",
    )
    updated_broker = service.submit_customs_broker_review_service(db_session, approval.approval_id, broker_payload)
    assert updated_broker.customs_status == "Approved"
    assert updated_broker.overall_status == "Approved for Clearance"


def test_discrepancy_rectification_ticket_lifecycle(db_session, setup_import_data):
    file = setup_import_data

    # 1. Create Ticket
    ticket_payload = DiscrepancyTicketCreate(
        import_file_id=file.import_file_id,
        issue_category="HS Code Mismatch",
        severity="Critical",
        description="Invoice HS code 8415.90 differs from PO and ACID 8415.10",
        expected_value="8415.10",
        found_value="8415.90",
        supplier_action_required="Please reissue draft invoice with correct HS Code 8415.10",
    )
    ticket = service.create_rectification_ticket_service(db_session, ticket_payload)
    assert ticket.ticket_id is not None
    assert ticket.ticket_code.startswith(f"RECT-{date.today().year}-")
    assert ticket.status == "Open"

    # 2. Resolve Ticket
    resolve_payload = DiscrepancyTicketResolve(
        supplier_response="Amended draft invoice uploaded to CargoX with HS Code 8415.10.",
        resolved_by="Customs Compliance Manager",
        new_status="Resolved",
        version=ticket.version,
    )
    resolved = service.resolve_rectification_ticket_service(db_session, ticket.ticket_id, resolve_payload)
    assert resolved.status == "Resolved"
    assert resolved.resolved_by == "Customs Compliance Manager"
    assert resolved.resolved_at is not None


def test_be03_t11_dca_po_of_another_file_sharing_po_number_hs_not_checked(db_session, setup_import_data):
    file1 = setup_import_data
    file2 = ImportFile(
        import_file_id=20,
        import_file_code="IMP-2026-9999",
        custom_file_number="FILE-9999",
        company_name="Al-Ahram Trading",
        supplier_name="Shanghai Machinery Corp",
        po_number="PO-SHARED-123",
        acid_number="9994567890123456789",
        status="In Progress",
        current_stage="STAGE_05_DRAFT_DOCS",
        is_active=True,
    )
    db_session.add(file2)
    file1.po_number = "PO-SHARED-123"
    po2 = PurchaseOrder(
        po_id=201,
        po_number="PO-SHARED-123",
        project_id=1,
        company_id=1,
        supplier_id=1,
        incoterm_id=1,
        currency_id=1,
        import_file_id=file2.import_file_id,
        total_amount_fob=50000.0,
        is_active=True,
    )
    db_session.add(po2)
    db_session.add(POLineItem(po_id=201, item_code="ITM-99", description_ar="Item", quantity=10, unit_price=10.0))
    db_session.commit()

    audit_res = service.run_cross_document_matrix_check_service(db_session, file1.import_file_id)
    hs_check = next((c for c in audit_res.checks if c.parameter == "HS Code Classification"), None)
    assert hs_check is not None
    assert hs_check.status == "Not Checked"


# ── BE03-T08 DCA Final Session Approvals Tests ──────────────────────────────

def test_be03_t08_final_save_rejected_status_raises_400_lifecycle_not_advanced(db_session, setup_import_data):
    file = setup_import_data
    file.progress_percent = 40.0
    file.current_module = "STEP_08_PO"
    db_session.commit()

    # Create approved rows for all 4 core docs
    doc_types = ["Commercial Invoice", "Packing List", "Bill of Lading", "Certificate of Origin"]
    for i, dt in enumerate(doc_types, start=1):
        db_session.add(CustomsDocumentApproval(
            approval_code=f"CDA-T08-1-{i}",
            import_file_id=file.import_file_id,
            document_type=dt,
            overall_status="Approved for Clearance",
            is_active=True,
        ))
    db_session.commit()

    # Final save with final_invoice_status="Rejected"
    payload = DocsCustomsApprovalSessionCreate(
        import_file_id=file.import_file_id,
        is_draft=False,
        final_invoice_ref="INV-001",
        final_invoice_status="Rejected",
        final_pl_status="Approved",
        draft_bl_status="Approved",
        coo_status="Approved",
        coc_status="Waived / Not Required",
    )

    with pytest.raises(HTTPException) as exc_info:
        service.create_customs_approval_session_service(db_session, payload)

    assert exc_info.value.status_code == 400
    assert exc_info.value.detail["code"] == "DCA_SESSION_NOT_READY"

    # Verify lifecycle not advanced
    db_session.refresh(file)
    assert file.progress_percent == 40.0
    assert "STEP_10" not in (file.current_module or "")


def test_be03_t08_approval_row_under_review_raises_400_with_unapproved_documents(db_session, setup_import_data):
    file = setup_import_data

    # Commercial Invoice, Packing List, Certificate of Origin are "Approved for Clearance"
    # Bill of Lading is "Under Review"
    statuses = {
        "Commercial Invoice": "Approved for Clearance",
        "Packing List": "Approved for Clearance",
        "Bill of Lading": "Under Review",
        "Certificate of Origin": "Approved for Clearance",
    }
    for i, (dt, st) in enumerate(statuses.items(), start=1):
        db_session.add(CustomsDocumentApproval(
            approval_code=f"CDA-T08-2-{i}",
            import_file_id=file.import_file_id,
            document_type=dt,
            overall_status=st,
            is_active=True,
        ))
    db_session.commit()

    payload = DocsCustomsApprovalSessionCreate(
        import_file_id=file.import_file_id,
        is_draft=False,
        final_invoice_status="Approved",
        final_pl_status="Approved",
        draft_bl_status="Approved",
        coo_status="Approved",
        coc_status="Waived / Not Required",
    )

    with pytest.raises(HTTPException) as exc_info:
        service.create_customs_approval_session_service(db_session, payload)

    assert exc_info.value.status_code == 400
    assert exc_info.value.detail["code"] == "DCA_SESSION_NOT_READY"
    assert exc_info.value.detail["unapproved_documents"] == ["Bill of Lading"]


def test_be03_t08_all_approved_returns_session_and_advances_lifecycle(db_session, setup_import_data):
    file = setup_import_data
    file.progress_percent = 40.0
    db_session.commit()

    doc_types = ["Commercial Invoice", "Packing List", "Bill of Lading", "Certificate of Origin"]
    for i, dt in enumerate(doc_types, start=1):
        db_session.add(CustomsDocumentApproval(
            approval_code=f"CDA-T08-3-{i}",
            import_file_id=file.import_file_id,
            document_type=dt,
            overall_status="Approved for Clearance",
            is_active=True,
        ))
    db_session.commit()

    payload = DocsCustomsApprovalSessionCreate(
        import_file_id=file.import_file_id,
        is_draft=False,
        overall_status="DRAFT",  # Should be ignored and set to APPROVED
        final_invoice_status="Approved",
        final_pl_status="Approved",
        draft_bl_status="Approved",
        coo_status="Approved",
        coc_status="Waived / Not Required",
    )

    res = service.create_customs_approval_session_service(db_session, payload)
    assert res.session_id is not None
    assert res.is_draft is False
    assert res.overall_status == "APPROVED"

    db_session.refresh(file)
    assert file.progress_percent >= 60.0
    assert "STEP_10" in (file.current_module or "")


def test_be03_t08_invalid_session_status_value_raises_422(db_session, setup_import_data):
    file = setup_import_data
    from pydantic import ValidationError

    # When constructing schema with invalid status
    with pytest.raises(ValidationError):
        DocsCustomsApprovalSessionCreate(
            import_file_id=file.import_file_id,
            is_draft=True,
            final_invoice_status="INVALID_STATUS",
        )


def test_be03_t08_body_overall_status_ignored_draft_is_draft_final_is_approved(db_session, setup_import_data):
    file = setup_import_data

    # Draft session with client overall_status="APPROVED" -> server sets "DRAFT"
    draft_payload = DocsCustomsApprovalSessionCreate(
        import_file_id=file.import_file_id,
        is_draft=True,
        overall_status="APPROVED",
    )
    draft_res = service.create_customs_approval_session_service(db_session, draft_payload)
    assert draft_res.is_draft is True
    assert draft_res.overall_status == "DRAFT"


# ── BE03-T10 Ticket Open Guards & Session Four-Eyes Workflow ────────────────

def _make_dca_user(db, username: str, role_code: str = "ADMIN") -> User:
    role = db.query(Role).filter(Role.role_code == role_code).one()
    user = User(
        username=username,
        email=f"{username}@test.com",
        full_name=username,
        hashed_password=hash_password("Password123"),
        role=role.role_code,
        role_id=role.role_id,
        is_active=True,
        token_version=0,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _make_dca_api_client():
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from sqlalchemy.pool import StaticPool
    from database.database import get_db
    import modules.docs_customs_approval.router as dca_router

    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()
    seed_rbac(db)
    invalidate_permission_cache()

    file = ImportFile(
        import_file_code="IMP-2026-T10",
        custom_file_number="FILE-T10",
        company_name="Al-Ahram Trading",
        supplier_name="Shanghai Machinery Corp",
        po_number="PO-2026-T10",
        acid_number="1234567890123456789",
        status="In Progress",
        current_stage="STAGE_05_DRAFT_DOCS",
        is_active=True,
    )
    db.add(file)
    db.commit()
    db.refresh(file)

    app = FastAPI()
    app.include_router(dca_router.router)

    def _override_get_db():
        try:
            yield db
        finally:
            pass

    app.dependency_overrides[get_db] = _override_get_db
    client = TestClient(app)
    return client, db, file, engine


def _auth_header(user: User) -> dict:
    token = create_access_token({"sub": str(user.user_id), "role": user.role, "tv": user.token_version or 0})
    return {"Authorization": f"Bearer {token}"}


def test_be03_t10_put_ticket_status_closed_raises_422(db_session, setup_import_data):
    file = setup_import_data
    ticket = service.create_rectification_ticket_service(
        db_session,
        DiscrepancyTicketCreate(
            import_file_id=file.import_file_id,
            issue_category="HS Code Mismatch",
            severity="Major",
            description="HS Code discrepancy line 1",
        ),
    )
    assert ticket.status == "Open"

    for disallowed in ("Closed", "Resolved", "Waived"):
        with pytest.raises(HTTPException) as exc_info:
            service.update_rectification_ticket_service(
                db_session,
                ticket.ticket_id,
                DiscrepancyTicketUpdate(status=disallowed, version=ticket.version),
            )
        assert exc_info.value.status_code == 422
        db_session.refresh(ticket)
        assert ticket.status == "Open"

    updated = service.update_rectification_ticket_service(
        db_session,
        ticket.ticket_id,
        DiscrepancyTicketUpdate(status="Sent to Supplier", version=ticket.version),
    )
    assert updated.status == "Sent to Supplier"


def test_be03_t10_put_ticket_endpoint_restricts_status_to_open_or_sent_to_supplier():
    client, db, file, engine = _make_dca_api_client()
    try:
        user = _make_dca_user(db, "ticket_editor")
        ticket = service.create_rectification_ticket_service(
            db,
            DiscrepancyTicketCreate(
                import_file_id=file.import_file_id,
                issue_category="HS Code Mismatch",
                severity="Major",
                description="HS Code discrepancy line 1",
            ),
        )

        bad_resp = client.put(
            f"/api/v1/docs-customs-approval/tickets/{ticket.ticket_id}",
            headers=_auth_header(user),
            json={"status": "Closed", "version": ticket.version},
        )
        assert bad_resp.status_code == 422

        ok_resp = client.put(
            f"/api/v1/docs-customs-approval/tickets/{ticket.ticket_id}",
            headers=_auth_header(user),
            json={"status": "Sent to Supplier", "version": ticket.version},
        )
        assert ok_resp.status_code == 200
        assert ok_resp.json()["status"] == "Sent to Supplier"
    finally:
        invalidate_permission_cache()
        db.close()
        engine.dispose()


def test_be03_t10_resolve_then_put_raises_409_dca_ticket_closed(db_session, setup_import_data):
    file = setup_import_data
    ticket = service.create_rectification_ticket_service(
        db_session,
        DiscrepancyTicketCreate(
            import_file_id=file.import_file_id,
            issue_category="HS Code Mismatch",
            severity="Major",
            description="HS Code discrepancy line 1",
        ),
    )
    service.resolve_rectification_ticket_service(
        db_session,
        ticket.ticket_id,
        DiscrepancyTicketResolve(supplier_response="Fixed by supplier", new_status="Resolved", version=ticket.version),
        current_user_name="admin",
    )
    db_session.refresh(ticket)
    assert ticket.status == "Resolved"

    with pytest.raises(HTTPException) as exc_info:
        service.update_rectification_ticket_service(
            db_session,
            ticket.ticket_id,
            DiscrepancyTicketUpdate(description="Attempted update after resolved", version=ticket.version),
        )
    assert exc_info.value.status_code == 409
    assert exc_info.value.detail["code"] == "DCA_TICKET_CLOSED"


def test_be03_t10_put_closed_ticket_endpoint_returns_409_dca_ticket_closed():
    client, db, file, engine = _make_dca_api_client()
    try:
        user = _make_dca_user(db, "ticket_locker")
        ticket = service.create_rectification_ticket_service(
            db,
            DiscrepancyTicketCreate(
                import_file_id=file.import_file_id,
                issue_category="Value Mismatch",
                severity="Critical",
                description="Invoice value mismatch",
            ),
        )
        service.resolve_rectification_ticket_service(
            db,
            ticket.ticket_id,
            DiscrepancyTicketResolve(supplier_response="Closed out", new_status="Closed", version=ticket.version),
            current_user_name=user.username,
        )

        resp = client.put(
            f"/api/v1/docs-customs-approval/tickets/{ticket.ticket_id}",
            headers=_auth_header(user),
            json={"description": "Should be rejected", "version": ticket.version},
        )
        assert resp.status_code == 409
        assert resp.json()["detail"]["code"] == "DCA_TICKET_CLOSED"
    finally:
        invalidate_permission_cache()
        db.close()
        engine.dispose()


def test_be03_t10_session_four_eyes_commercial_and_customs_distinct_reviewers(db_session, setup_import_data):
    file = setup_import_data
    seed_rbac(db_session)

    user_a = _make_dca_user(db_session, "dca_reviewer_a", "ADMIN")
    user_a_case = _make_dca_user(db_session, "DCA_Reviewer_A", "ADMIN")
    user_b = _make_dca_user(db_session, "dca_reviewer_b", "ADMIN")

    doc_types = ["Commercial Invoice", "Packing List", "Bill of Lading", "Certificate of Origin"]
    for i, dt in enumerate(doc_types, start=1):
        db_session.add(CustomsDocumentApproval(
            approval_code=f"CDA-T10-{i}",
            import_file_id=file.import_file_id,
            document_type=dt,
            overall_status="Approved for Clearance",
            is_active=True,
        ))
    db_session.commit()

    draft_payload = DocsCustomsApprovalSessionCreate(
        import_file_id=file.import_file_id,
        is_draft=True,
        final_invoice_status="Approved",
        final_pl_status="Approved",
        draft_bl_status="Approved",
        coo_status="Approved",
        coc_status="Waived / Not Required",
    )
    draft_res = service.create_customs_approval_session_service(db_session, draft_payload, current_user=user_a)
    assert draft_res.is_draft is True
    assert draft_res.commercial_signoff_by == "dca_reviewer_a"

    final_payload = DocsCustomsApprovalSessionCreate(
        import_file_id=file.import_file_id,
        is_draft=False,
        final_invoice_status="Approved",
        final_pl_status="Approved",
        draft_bl_status="Approved",
        coo_status="Approved",
        coc_status="Waived / Not Required",
    )
    for same_user in (user_a, user_a_case):
        with pytest.raises(HTTPException) as exc_info:
            service.create_customs_approval_session_service(db_session, final_payload, current_user=same_user)
        assert exc_info.value.status_code == 409
        assert exc_info.value.detail["code"] == "DCA_SAME_REVIEWER"

    final_res = service.create_customs_approval_session_service(db_session, final_payload, current_user=user_b)
    assert final_res.is_draft is False
    assert final_res.overall_status == "APPROVED"
    assert final_res.commercial_signoff_by == "dca_reviewer_a"
    assert final_res.customs_signoff_by == "dca_reviewer_b"


def test_be03_t10_session_four_eyes_api_endpoint_rejects_same_reviewer():
    client, db, file, engine = _make_dca_api_client()
    try:
        user_a = _make_dca_user(db, "api_reviewer_a", "ADMIN")
        user_b = _make_dca_user(db, "api_reviewer_b", "ADMIN")
        doc_types = ["Commercial Invoice", "Packing List", "Bill of Lading", "Certificate of Origin"]
        for i, dt in enumerate(doc_types, start=1):
            db.add(CustomsDocumentApproval(
                approval_code=f"CDA-T10-API-{i}",
                import_file_id=file.import_file_id,
                document_type=dt,
                overall_status="Approved for Clearance",
                is_active=True,
            ))
        db.commit()

        draft_resp = client.post(
            "/api/v1/docs-customs-approval/sessions",
            headers=_auth_header(user_a),
            json={
                "import_file_id": file.import_file_id,
                "is_draft": True,
                "final_invoice_status": "Approved",
                "final_pl_status": "Approved",
                "draft_bl_status": "Approved",
                "coo_status": "Approved",
                "coc_status": "Waived / Not Required",
            },
        )
        assert draft_resp.status_code == 201
        assert draft_resp.json()["commercial_signoff_by"] == "api_reviewer_a"

        same_resp = client.post(
            "/api/v1/docs-customs-approval/sessions",
            headers=_auth_header(user_a),
            json={
                "import_file_id": file.import_file_id,
                "is_draft": False,
                "final_invoice_status": "Approved",
                "final_pl_status": "Approved",
                "draft_bl_status": "Approved",
                "coo_status": "Approved",
                "coc_status": "Waived / Not Required",
            },
        )
        assert same_resp.status_code == 409
        assert same_resp.json()["detail"]["code"] == "DCA_SAME_REVIEWER"

        ok_resp = client.post(
            "/api/v1/docs-customs-approval/sessions",
            headers=_auth_header(user_b),
            json={
                "import_file_id": file.import_file_id,
                "is_draft": False,
                "final_invoice_status": "Approved",
                "final_pl_status": "Approved",
                "draft_bl_status": "Approved",
                "coo_status": "Approved",
                "coc_status": "Waived / Not Required",
            },
        )
        assert ok_resp.status_code == 201
        body = ok_resp.json()
        assert body["is_draft"] is False
        assert body["overall_status"] == "APPROVED"
        assert body["commercial_signoff_by"] == "api_reviewer_a"
        assert body["customs_signoff_by"] == "api_reviewer_b"
    finally:
        invalidate_permission_cache()
        db.close()
        engine.dispose()


