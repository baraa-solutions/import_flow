import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
import main
from database.database import Base
from modules.import_documentation.model import (
    CertificateOfOriginReviewSession,
    InspectionCertificateReviewSession,
)
from modules.import_documentation.schemas import (
    CertificateOfOriginReviewCreate,
    InspectionCertificateReviewCreate,
)
from modules.import_documentation.service import (
    create_coo_review_service,
    create_inspection_review_service,
)
from modules.import_files.model import ImportFile
from modules.suppliers.model import Supplier


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine)
    session = TestingSession()

    # Phase 3a DOC-03 / review #13: certified COO and inspection saves are compared on the server against the
    # master data, so the fixture carries a real supplier (origin) and an invoice number on the import file.
    session.add(Supplier(
        supplier_id=1,
        supplier_code="SUP-TEST-001",
        company_name="Global Tech",
        supplier_type="Manufacturer",
        registration_type="Factory",
        foreign_exporter_id="EXP-CN-001",
        foreign_exporter_country="China",
        foreign_exporter_country_code="CN",
        address="Shenzhen, China",
        is_active=True,
    ))
    imp_file = ImportFile(
        import_file_id=1,
        import_file_code="IMP-2026-001",
        supplier_id=1,
        supplier_name="Global Tech",
        company_name="Al Ahly Import",
        pi_number="PI-2026-001",
    )
    session.add(imp_file)
    session.commit()

    yield session
    session.close()


def test_coo_review_discrepancy_requires_override_reason(db_session):
    # Missing override_reason with discrepancies and approved status must raise 400
    schema = CertificateOfOriginReviewCreate(
        import_file_id=1,
        certificate_type="China Certificate of Origin (CCPIT)",
        certificate_number="CCPIT-9988",
        has_discrepancies=True,
        status="Discrepancy_Accepted",
        override_reason="",
        comparison_matrix=[{"field": "exporter_name", "match_status": "Mismatch"}],
    )
    with pytest.raises(HTTPException) as exc:
        create_coo_review_service(db_session, schema)
    assert exc.value.status_code == 400
    # FIX-W2.3-b: requires explicit manager_override=True + smart_checklists.override
    assert "manager_override=True" in exc.value.detail
    assert "smart_checklists.override" in exc.value.detail


def test_coo_review_discrepancy_with_valid_reason_saves_and_updates_duplicate(db_session):
    # 1. First save with valid reason
    schema1 = CertificateOfOriginReviewCreate(
        import_file_id=1,
        certificate_type="China Certificate of Origin (CCPIT)",
        certificate_number="CCPIT-9988",
        has_discrepancies=True,
        status="Discrepancy_Accepted",
        is_draft=True,
        override_reason="Approved by General Manager due to CCPIT trade endorsement",
        comparison_matrix=[{"field": "exporter_name", "match_status": "Mismatch"}],
        draft_input_data={"exporter_name": "Shenzhen Electric Co."},
    )
    saved1 = create_coo_review_service(db_session, schema1)
    assert saved1.coo_review_id is not None
    assert saved1.override_reason == "Approved by General Manager due to CCPIT trade endorsement"
    assert saved1.exporter_name == "Shenzhen Electric Co."

    # 2. Second save for same import_file_id (certified) should update draft rather than duplicate
    schema2 = CertificateOfOriginReviewCreate(
        import_file_id=1,
        certificate_type="China Certificate of Origin (CCPIT)",
        certificate_number="CCPIT-9988-V2",
        has_discrepancies=False,
        status="Verified",
        is_draft=False,
        override_reason=None,
        comparison_matrix=[{"field": "exporter_name", "match_status": "Match"}],
        # FIX-W2.3-b: strict missing gate requires all populated system fields (including exporter_reg_id & pod).
        draft_input_data={
            "exporter_reg_id": "EXP-CN-001",
            "exporter_name": "Global Tech",
            "importer_name": "Al Ahly Import",
            "country_of_origin": "China",
            "destination_country": "Egypt",
            "invoice_number": "PI-2026-001",
            "pod": "El Dekheila Port (non TMT)",
            "certificate_type": "China Certificate of Origin (CCPIT)",
        },
    )
    saved2 = create_coo_review_service(db_session, schema2)
    assert saved2.coo_review_id == saved1.coo_review_id
    assert saved2.certificate_number == "CCPIT-9988-V2"

    total_sessions = db_session.query(CertificateOfOriginReviewSession).filter(CertificateOfOriginReviewSession.import_file_id == 1).count()
    assert total_sessions == 1

    # 3. Third save when certified exists raises 409 (BE03-T16)
    with pytest.raises(HTTPException) as exc:
        create_coo_review_service(db_session, schema2)
    assert exc.value.status_code == 409


def test_inspection_review_discrepancy_requires_reason_and_updates_duplicate(db_session):
    from modules.inspection_requests.model import InspectionRequest
    from modules.external_service_providers.model import ExternalServiceProvider

    agency = ExternalServiceProvider(
        provider_id=10,
        partner_code="PRV-ANTI-SGS",
        partner_name="SGS",
        partner_type="Inspection Agency",
        is_active=True,
    )
    insp_req = InspectionRequest(
        request_code="REQ-ANTI-0001",
        import_file_id=1,
        inspection_body_id=10,
        inspection_body_name="SGS",
        inspection_scope="ILAC_COC",
        status="Issued",
        is_active=True,
    )
    db_session.add_all([agency, insp_req])
    db_session.commit()

    # 1. Missing reason raises 400
    schema_err = InspectionCertificateReviewCreate(
        import_file_id=1,
        inspection_request_id=insp_req.request_id,
        inspection_type="COC (Certificate of Conformity)",
        inspection_agency="SGS",
        certificate_number="SGS-001",
        has_discrepancies=True,
        status="Verified",
        override_reason=" ",
        comparison_matrix=[{"field": "acid", "match_status": "Mismatch"}],
    )
    with pytest.raises(HTTPException) as exc:
        create_inspection_review_service(db_session, schema_err)
    assert exc.value.status_code == 400

    # 2. FIX-W2.3-b: plain override_reason without manager_override=True is rejected (400); GM manager_override=True succeeds
    schema_ok = InspectionCertificateReviewCreate(
        import_file_id=1,
        inspection_request_id=insp_req.request_id,
        inspection_type="COC (Certificate of Conformity)",
        inspection_agency="SGS",
        certificate_number="SGS-001",
        has_discrepancies=True,
        status="Discrepancy_Accepted",
        override_reason="Physical test report verified by GOEIC approved laboratory",
        comparison_matrix=[{"field": "acid", "match_status": "Mismatch"}],
    )
    with pytest.raises(HTTPException) as exc_plain:
        create_inspection_review_service(db_session, schema_ok)
    assert exc_plain.value.status_code == 400

    from modules.users.model import Permission, Role, RolePermission, User
    role = Role(role_code="GENERAL_MANAGER", name_en="GM", name_ar="مدير عام", is_active=True)
    perm = Permission(
        permission_code="smart_checklists.override",
        module_name="checklists",
        action="override",
        name_en="Override Checklist",
        name_ar="تجاوز بنود قائمة التحقق",
        description="Override",
    )
    db_session.add_all([role, perm])
    db_session.flush()
    db_session.add(RolePermission(role_id=role.role_id, permission_id=perm.permission_id))
    gm_user = User(
        username="gm_insp",
        email="gm_insp@test.local",
        full_name="gm_insp",
        role="GENERAL_MANAGER",
        hashed_password="x",
        role_id=role.role_id,
        is_active=True,
    )
    db_session.add(gm_user)
    db_session.commit()

    schema_ok.manager_override = True
    saved = create_inspection_review_service(db_session, schema_ok, user="gm_insp", actor=gm_user)
    assert saved.inspection_review_id is not None
    assert saved.override_reason == "Physical test report verified by GOEIC approved laboratory"

    # 3. Duplicate prevention update with complete matching draft_input_data (clean, no discrepancies)
    insp_req_tuv = InspectionRequest(
        request_code="REQ-ANTI-0002",
        import_file_id=1,
        inspection_body_id=10,
        inspection_body_name="TUV",
        inspection_scope="ILAC_COC",
        status="Issued",
        is_active=True,
    )
    db_session.add(insp_req_tuv)
    db_session.commit()

    schema_update = InspectionCertificateReviewCreate(
        import_file_id=1,
        inspection_request_id=insp_req_tuv.request_id,
        inspection_type="COC (Certificate of Conformity)",
        inspection_agency="TUV",
        certificate_number="TUV-002",
        has_discrepancies=False,
        status="Verified",
        comparison_matrix=[],
        draft_input_data={
            "inspection_agency": "TUV",
            "importer_name": "Al Ahly Import",
            "exporter_name": "Global Tech",
            "regulatory_authority": "General Organization for Export and Import Control (GOEIC)",
            "invoice_number": "PI-2026-001",
            "certificate_number": "TUV-002",
            "country_of_origin": "China",
        },
    )
    saved_up = create_inspection_review_service(db_session, schema_update, user="gm_insp", actor=gm_user)
    assert saved_up.inspection_review_id == saved.inspection_review_id
    assert saved_up.inspection_agency == "TUV"

    total_insp = db_session.query(InspectionCertificateReviewSession).filter(InspectionCertificateReviewSession.import_file_id == 1).count()
    assert total_insp == 1
