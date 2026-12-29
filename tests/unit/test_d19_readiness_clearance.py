"""
Comprehensive tests for Batch 6 Stage 2 — D19:
7-Document Readiness / Supplier Upload Clearance & Alembic migration c5d7e9f1a3b6.
"""

from __future__ import annotations

import io
import sqlite3
from datetime import date, datetime, timezone
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import database.models  # noqa: F401
import main
import modules.auth.permissions as auth_permissions
from database.database import Base, get_db
from modules.audit_logs.model import AuditLog
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.security import create_access_token, hash_password
from modules.auth.seed_rbac import seed_rbac
from modules.cargox.model import CargoXStandardInvoiceReviewSession
from modules.import_companies.model import ImportCompany
from modules.import_documentation.model import (
    ActionBlockOverride,
    CertificateOfOriginReviewSession,
    DocumentReadinessClearance,
    DocumentReadinessWaiver,
    DraftBLReviewSession,
    InspectionCertificateReviewSession,
    POPackingReconciliationSession,
    READINESS_DOC_KEYS,
    ShipmentDocumentItem,
)
from modules.import_files.model import ImportFile
from modules.import_requirements.model import ImportRequirementAssessment
from modules.notifications.model import SystemNotification
from modules.suppliers.model import Supplier
from modules.users.model import Role, User

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = SessionLocal()
    seed_rbac(session)
    invalidate_permission_cache()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        invalidate_permission_cache()


@pytest.fixture()
def client(db_session, monkeypatch):
    monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)

    def _override_get_db():
        try:
            yield db_session
        finally:
            pass

    main.app.dependency_overrides[get_db] = _override_get_db
    with TestClient(main.app) as c:
        yield c
    main.app.dependency_overrides.clear()


def _create_user(db, username: str, role_code: str, *, active: bool = True) -> User:
    role_obj = db.query(Role).filter(Role.role_code == role_code).one()
    user = User(
        username=username,
        email=f"{username}@sorour.test",
        full_name=username,
        hashed_password=hash_password("Pass123!"),
        role=role_obj.role_code,
        role_id=role_obj.role_id,
        is_active=active,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _auth_header(user: User) -> dict[str, str]:
    token = create_access_token({"sub": str(user.user_id), "role": user.role, "tv": user.token_version or 0})
    return {"Authorization": f"Bearer {token}"}


def _seed_import_file(db, code: str = "IMP-2026-D19-001") -> ImportFile:
    company = ImportCompany(
        importer_name="Sorour Import Co",
        address="Cairo, Egypt",
        country="Egypt",
        vat_id="123456789",
        is_active=True,
    )
    supplier = Supplier(
        supplier_code=f"SUP-{code}",
        company_name="Euro Supplier GmbH",
        supplier_type="Manufacturer",
        registration_type="VAT",
        foreign_exporter_id=f"DE-{code}",
        foreign_exporter_country="Germany",
        foreign_exporter_country_code="DE",
        address="Berlin, Germany",
        is_active=True,
    )
    db.add_all([company, supplier])
    db.flush()
    imp_file = ImportFile(
        import_file_code=code,
        custom_file_number=code,
        company_id=company.company_id,
        company_name=company.importer_name,
        supplier_id=supplier.supplier_id,
        supplier_name=supplier.company_name,
        acid_number="1234567890123456789",
        status="Active",
        is_active=True,
    )
    db.add(imp_file)
    db.commit()
    db.refresh(imp_file)
    return imp_file


def _seed_all_seven_approved(db, imp_file: ImportFile):
    db.add(
        InspectionCertificateReviewSession(
            inspection_review_code=f"INSP-{imp_file.import_file_id}",
            import_file_id=imp_file.import_file_id,
            certificate_number="COC-100",
            status="Approved",
            has_discrepancies=False,
            has_critical_mismatch=False,
            is_active=True,
        )
    )
    db.add(
        DraftBLReviewSession(
            bl_review_code=f"BLR-{imp_file.import_file_id}",
            import_file_id=imp_file.import_file_id,
            draft_bl_number="HBL-100",
            hbl_no="HBL-100",
            status="FINAL",
            has_blocking_mismatch=False,
            open_discrepancies_count=0,
            is_active=True,
        )
    )
    db.add(
        CertificateOfOriginReviewSession(
            coo_review_code=f"EUR1-{imp_file.import_file_id}",
            import_file_id=imp_file.import_file_id,
            certificate_type="EUR.1",
            certificate_number="EUR1-100",
            exporter_name="Euro Supplier GmbH",
            importer_name="Sorour Import Co",
            country_of_origin="Germany",
            status="Approved",
            has_discrepancies=False,
            has_critical_mismatch=False,
            is_active=True,
        )
    )
    db.add(
        CertificateOfOriginReviewSession(
            coo_review_code=f"COO-{imp_file.import_file_id}",
            import_file_id=imp_file.import_file_id,
            certificate_type="Standard COO",
            certificate_number="COO-100",
            exporter_name="Euro Supplier GmbH",
            importer_name="Sorour Import Co",
            country_of_origin="Germany",
            status="Approved",
            has_discrepancies=False,
            has_critical_mismatch=False,
            is_active=True,
        )
    )
    db.add(
        POPackingReconciliationSession(
            session_code=f"POR-{imp_file.import_file_id}",
            import_file_id=imp_file.import_file_id,
            final_invoice_number="INV-100",
            final_packing_list_number="PL-100",
            total_packages=10,
            overall_status="FULLY_MATCHED",
            is_safe_for_certification=True,
            critical_discrepancies_count=0,
            is_active=True,
        )
    )
    db.add(
        CargoXStandardInvoiceReviewSession(
            session_code=f"CGX-{imp_file.import_file_id}",
            import_file_id=imp_file.import_file_id,
            acid_number="1234567890123456789",
            invoice_number="EINV-100",
            status="APPROVED",
            has_discrepancies=False,
            has_critical_mismatch=False,
            is_active=True,
        )
    )
    db.commit()


def test_d19_seven_docs_auto_derived_and_auth_guards(client, db_session):
    imp_file = _seed_import_file(db_session, "IMP-D19-AUTO")
    # Unauthenticated -> 401
    assert client.get(f"/api/v1/import-documentation/readiness-clearance/{imp_file.import_file_id}").status_code == 401

    viewer = _create_user(db_session, "d19_viewer", "AUDITOR_VIEWER")
    admin = _create_user(db_session, "d19_admin", "ADMIN")

    # Missing file -> 404
    assert client.get("/api/v1/import-documentation/readiness-clearance/999999", headers=_auth_header(viewer)).status_code == 404

    # All 7 docs auto-derived as PENDING initially with stage_link and pending_items
    resp = client.get(f"/api/v1/import-documentation/readiness-clearance/{imp_file.import_file_id}", headers=_auth_header(viewer))
    assert resp.status_code == 200
    body = resp.json()
    assert body["all_ready"] is False
    assert body["readiness_status"] == "BLOCKED"
    doc_keys = [d["doc_key"] for d in body["documents"]]
    assert doc_keys == list(READINESS_DOC_KEYS)
    for d in body["documents"]:
        assert d["status"] == "PENDING"
        assert d["stage_link"]["import_file_id"] == imp_file.import_file_id
        assert d["pending_items"]

    # Viewer lacks import_documentation.approve -> 403
    assert client.post(
        "/api/v1/import-documentation/readiness-clearance/issue",
        json={"import_file_id": imp_file.import_file_id},
        headers=_auth_header(viewer),
    ).status_code == 403

    # Missing docs block issuance -> 409
    blk = client.post(
        "/api/v1/import-documentation/readiness-clearance/issue",
        json={"import_file_id": imp_file.import_file_id},
        headers=_auth_header(admin),
    )
    assert blk.status_code == 409
    assert blk.json()["detail"]["code"] == "DOC_READINESS_CLEARANCE_BLOCKED"


def test_d19_full_approval_issues_clearance_and_waiver_rules(client, db_session):
    imp_file = _seed_import_file(db_session, "IMP-D19-ISSUE")
    operator = _create_user(db_session, "d19_operator", "LOGISTICS_OPERATOR")
    gm = _create_user(db_session, "d19_gm", "GENERAL_MANAGER")
    ops = _create_user(db_session, "d19_ops", "OPERATIONS_MANAGER")
    admin = _create_user(db_session, "d19_admin2", "ADMIN")

    # Add assessment marking inspection NOT required (COC_COI optional), COO/EUR1 required
    db_session.add(
        ImportRequirementAssessment(
            assessment_code="BP011-D19-1",
            import_file_id=imp_file.import_file_id,
            country_of_origin="Germany",
            coo_required=True,
            coo_type="EUR.1",
            inspection_required=False,
            is_active=True,
        )
    )
    db_session.commit()

    # Short reason -> 422
    r_short = client.post(
        "/api/v1/import-documentation/readiness-clearance/waivers",
        json={"import_file_id": imp_file.import_file_id, "doc_key": "COC_COI", "reason": "no"},
        headers=_auth_header(operator),
    )
    assert r_short.status_code == 422

    # Non-manager can waive a doc the system does NOT consider required (COC_COI)
    r_ok_opt = client.post(
        "/api/v1/import-documentation/readiness-clearance/waivers",
        json={
            "import_file_id": imp_file.import_file_id,
            "doc_key": "COC_COI",
            "reason": "Not subject to GOEIC pre-shipment inspection",
        },
        headers=_auth_header(operator),
    )
    assert r_ok_opt.status_code == 201
    assert r_ok_opt.json()["system_considers_required"] is False

    # Non-manager CANNOT waive a system-required doc (EUR1) -> 403 coded DOC_READINESS_WAIVER_MANAGER_REQUIRED
    r_denied = client.post(
        "/api/v1/import-documentation/readiness-clearance/waivers",
        json={
            "import_file_id": imp_file.import_file_id,
            "doc_key": "EUR1",
            "reason": "Supplier cannot obtain EUR.1 for this shipment",
        },
        headers=_auth_header(operator),
    )
    assert r_denied.status_code == 403
    assert r_denied.json()["detail"]["code"] == "DOC_READINESS_WAIVER_MANAGER_REQUIRED"

    # Managers (ADMIN / GENERAL_MANAGER / OPERATIONS_MANAGER) CAN waive a system-required doc
    for idx, mgr in enumerate((gm, ops, admin)):
        r_mgr = client.post(
            "/api/v1/import-documentation/readiness-clearance/waivers",
            json={
                "import_file_id": imp_file.import_file_id,
                "doc_key": "EUR1",
                "reason": f"Manager waiver test #{idx} approved",
            },
            headers=_auth_header(mgr),
        )
        assert r_mgr.status_code == 201, r_mgr.text
        assert r_mgr.json()["system_considers_required"] is True
        # Revoke between managers
        del_r = client.delete(
            f"/api/v1/import-documentation/readiness-clearance/waivers/{r_mgr.json()['waiver_id']}",
            headers=_auth_header(mgr),
        )
        assert del_r.status_code == 200

    # Approve all 7 docs and issue clearance automatically without exception
    _seed_all_seven_approved(db_session, imp_file)
    issued = client.post(
        "/api/v1/import-documentation/readiness-clearance/issue",
        json={"import_file_id": imp_file.import_file_id},
        headers=_auth_header(operator),
    )
    assert issued.status_code == 201, issued.text
    payload = issued.json()
    assert payload["status"] == "ISSUED"
    assert payload["is_exception"] is False
    assert payload["manifest_files"]
    assert "Upload Clearance Granted" in payload["supplier_message_draft_en"]
    assert "إذن رفع المستندات" in payload["supplier_message_draft_ar"]


def test_d19_dual_manager_exception_validation(client, db_session):
    imp_file = _seed_import_file(db_session, "IMP-D19-EXC")
    mgr1 = _create_user(db_session, "MgrOne", "ADMIN")
    mgr2 = _create_user(db_session, "MgrTwo", "GENERAL_MANAGER")
    inactive_mgr = _create_user(db_session, "MgrInactive", "OPERATIONS_MANAGER", active=False)
    operator = _create_user(db_session, "PlainOp", "LOGISTICS_OPERATOR")

    # 1. Missing 2nd manager -> 403
    assert client.post(
        "/api/v1/import-documentation/readiness-clearance/exception",
        json={"import_file_id": imp_file.import_file_id, "exception_reason": "Urgent customs cutoff"},
        headers=_auth_header(mgr1),
    ).status_code == 403

    # 2. Same manager twice (different case!) -> 409 (no self-dual-approval even for ADMIN!)
    assert client.post(
        "/api/v1/import-documentation/readiness-clearance/exception",
        json={
            "import_file_id": imp_file.import_file_id,
            "approver_2_username": "mgrone",
            "exception_reason": "Trying to self-approve twice",
        },
        headers=_auth_header(mgr1),
    ).status_code == 409

    # 3. 2nd approver is non-manager -> 403
    assert client.post(
        "/api/v1/import-documentation/readiness-clearance/exception",
        json={
            "import_file_id": imp_file.import_file_id,
            "approver_2_user_id": operator.user_id,
            "exception_reason": "Non-manager co-sign attempt",
        },
        headers=_auth_header(mgr1),
    ).status_code == 403

    # 4. 2nd approver inactive -> 403
    assert client.post(
        "/api/v1/import-documentation/readiness-clearance/exception",
        json={
            "import_file_id": imp_file.import_file_id,
            "approver_2_user_id": inactive_mgr.user_id,
            "exception_reason": "Inactive manager co-sign attempt",
        },
        headers=_auth_header(mgr1),
    ).status_code == 403

    # 5. Unknown 2nd approver -> 403
    assert client.post(
        "/api/v1/import-documentation/readiness-clearance/exception",
        json={
            "import_file_id": imp_file.import_file_id,
            "approver_2_user_id": 888888,
            "exception_reason": "Unknown user co-sign attempt",
        },
        headers=_auth_header(mgr1),
    ).status_code == 403

    # 6. Short reason (<5 chars) -> 422
    assert client.post(
        "/api/v1/import-documentation/readiness-clearance/exception",
        json={
            "import_file_id": imp_file.import_file_id,
            "approver_2_user_id": mgr2.user_id,
            "exception_reason": "no",
        },
        headers=_auth_header(mgr1),
    ).status_code == 422

    # 7. Two DISTINCT active DB-verified managers + valid reason -> 201 + AuditLog!
    ok = client.post(
        "/api/v1/import-documentation/readiness-clearance/exception",
        json={
            "import_file_id": imp_file.import_file_id,
            "approver_2_user_id": mgr2.user_id,
            "exception_reason": "Executive approval to upload draft before COO final stamp",
        },
        headers=_auth_header(mgr1),
    )
    assert ok.status_code == 201, ok.text
    data = ok.json()
    assert data["status"] == "EXCEPTION_ISSUED"
    assert data["is_exception"] is True
    assert data["approved_by_1"] == "MgrOne"
    assert data["approved_by_2"] == "MgrTwo"

    audit = (
        db_session.query(AuditLog)
        .filter(
            AuditLog.entity_type == "DocumentReadinessClearance",
            AuditLog.entity_id == data["clearance_id"],
            AuditLog.action == "READINESS_CLEARANCE_EXCEPTION_ISSUED",
        )
        .first()
    )
    assert audit is not None


def test_d19_post_approval_upload_and_rollback_revoke_clearance(client, db_session, tmp_path, monkeypatch):
    from modules.import_documentation import shipment_document_service as sds

    monkeypatch.setattr(sds, "STORAGE_DIR", str(tmp_path / "docs"))

    imp_file = _seed_import_file(db_session, "IMP-D19-REV")
    admin = _create_user(db_session, "d19_rev_admin", "ADMIN")
    _seed_all_seven_approved(db_session, imp_file)

    doc = ShipmentDocumentItem(
        document_code="DOC-BL-REV-1",
        import_file_id=imp_file.import_file_id,
        doc_name="Bill of Lading (B/L)",
        doc_number="HBL-REV-1",
        issue_date=date.today(),
        status="Approved",
        is_active=True,
    )
    db_session.add(doc)
    db_session.commit()
    db_session.refresh(doc)

    # Issue clearance
    issued = client.post(
        "/api/v1/import-documentation/readiness-clearance/issue",
        json={"import_file_id": imp_file.import_file_id},
        headers=_auth_header(admin),
    )
    assert issued.status_code == 201
    clearance_id = issued.json()["clearance_id"]

    # Upload a new version of B/L -> drops DraftBLReviewSession out of FINAL & REVOKES clearance!
    up = client.post(
        f"/api/v1/import-documentation/shipment-documents/{doc.document_id}/versions",
        files={"file": ("bl_v1.pdf", io.BytesIO(b"%PDF-1.4 v1"), "application/pdf")},
        data={"notes": "Initial upload"},
        headers=_auth_header(admin),
    )
    assert up.status_code == 201, up.text
    v1_id = up.json()["version_id"]

    db_session.expire_all()
    clearance = db_session.query(DocumentReadinessClearance).filter_by(clearance_id=clearance_id).one()
    assert clearance.status == "REVOKED"
    assert clearance.revoked_reason is not None
    assert db_session.query(AuditLog).filter_by(
        entity_type="DocumentReadinessClearance",
        entity_id=clearance_id,
        action="READINESS_CLEARANCE_REVOKED",
    ).first() is not None
    assert db_session.query(SystemNotification).filter_by(
        msg_code="DOC_READINESS_CLEARANCE_REVOKED",
        entity_id=clearance_id,
    ).first() is not None

    # Derived status for HBL_MBL is no longer FINAL_APPROVED
    live = client.get(
        f"/api/v1/import-documentation/readiness-clearance/{imp_file.import_file_id}",
        headers=_auth_header(admin),
    ).json()
    hbl_entry = next(d for d in live["documents"] if d["doc_key"] == "HBL_MBL")
    assert hbl_entry["status"] != "FINAL_APPROVED"

    # Re-approve B/L, re-issue, upload v2, then rollback to v1 -> ALSO revokes clearance!
    bl = db_session.query(DraftBLReviewSession).filter_by(import_file_id=imp_file.import_file_id).first()
    bl.status = "FINAL"
    db_session.commit()

    issued2 = client.post(
        "/api/v1/import-documentation/readiness-clearance/issue",
        json={"import_file_id": imp_file.import_file_id},
        headers=_auth_header(admin),
    )
    assert issued2.status_code == 201
    c2_id = issued2.json()["clearance_id"]

    rb = client.post(
        f"/api/v1/import-documentation/shipment-documents/{doc.document_id}/versions/{v1_id}/rollback",
        headers=_auth_header(admin),
    )
    assert rb.status_code == 200
    db_session.expire_all()
    assert db_session.query(DocumentReadinessClearance).filter_by(clearance_id=c2_id).one().status == "REVOKED"


def test_pr6b_alembic_roundtrip_parity_and_constraints(tmp_path: Path):
    db_file = tmp_path / "pr6b_roundtrip.db"
    db_url = f"sqlite:///{db_file.as_posix()}"

    # Build schema representing PR-6A head (all tables except the 3 new PR-6B tables)
    base_engine = create_engine(db_url)
    try:
        Base.metadata.create_all(bind=base_engine)
        with base_engine.begin() as conn:
            conn.execute(text("DROP TABLE IF EXISTS action_block_overrides"))
            conn.execute(text("DROP TABLE IF EXISTS document_readiness_waivers"))
            conn.execute(text("DROP TABLE IF EXISTS document_readiness_clearances"))
    finally:
        base_engine.dispose()

    cfg = Config(str(REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "alembic"))
    cfg.attributes["url"] = db_url
    cfg.attributes["configure_logger"] = False

    # Stamp at PR-6A head, then upgrade to PR-6B
    command.stamp(cfg, "b4c6d8e0f2a5")
    command.upgrade(cfg, "c5d7e9f1a3b6")

    engine = create_engine(f"sqlite:///{db_file.as_posix()}")
    try:
        insp = inspect(engine)
        for tbl_name, model_cls in (
            ("document_readiness_clearances", DocumentReadinessClearance),
            ("document_readiness_waivers", DocumentReadinessWaiver),
            ("action_block_overrides", ActionBlockOverride),
        ):
            migrated_cols = {c["name"] for c in insp.get_columns(tbl_name)}
            model_cols = {c.name for c in model_cls.__table__.columns}
            assert migrated_cols == model_cols, f"Column mismatch on {tbl_name}: {migrated_cols ^ model_cols}"

        # Verify ck_drc_distinct_managers & ON DELETE RESTRICT on follow_up_task_id
        with engine.begin() as conn:
            conn.execute(text("PRAGMA foreign_keys = ON"))
            conn.execute(
                text(
                    """
                    INSERT INTO import_files (
                        import_file_code, company_name, supplier_name, shipment_mode,
                        incoterm_code, priority, shipment_category, is_customs_released,
                        estimated_cost, estimated_cost_currency, current_module, current_stage,
                        next_action, status, owner, is_active, created_at, created_by, updated_at, updated_by
                    ) VALUES (
                        'IMP-RT-1', 'Test Co', 'Test Supplier', 'SEA',
                        'FOB', 'Medium', 'Standard', 0,
                        0.0, 'USD', 'Phase 1', 'Draft',
                        'Pending', 'Active', 'admin', 1, '2026-12-29 00:00:00', 'admin', '2026-12-29 00:00:00', 'admin'
                    )
                    """
                )
            )
            imp_id = conn.execute(text("SELECT import_file_id FROM import_files WHERE import_file_code='IMP-RT-1'")).scalar()

            # Same manager twice (case-insensitive) rejected by DB CHECK constraint
            with pytest.raises(IntegrityError):
                conn.execute(
                    text(
                        """
                        INSERT INTO document_readiness_clearances
                            (clearance_code, import_file_id, status, is_exception, approved_by_1, approved_by_2, version, is_active, created_at)
                        VALUES
                            ('DRC-BAD', :imp_id, 'EXCEPTION_ISSUED', 1, 'Alice', 'alice', 1, 1, '2026-12-29 00:00:00')
                        """
                    ),
                    {"imp_id": imp_id},
                )

        with engine.begin() as conn:
            conn.execute(text("PRAGMA foreign_keys = ON"))
            imp_id = conn.execute(text("SELECT import_file_id FROM import_files WHERE import_file_code='IMP-RT-1'")).scalar()
            conn.execute(
                text(
                    """
                    INSERT INTO smart_tasks
                        (task_code, title, task_type, priority, reminder_type, status, is_active, created_at)
                    VALUES
                        ('TSK-RT-1', 'Follow up', 'System Generated', 'High', 'General', 'Pending', 1, '2026-12-29 00:00:00')
                    """
                )
            )
            task_id = conn.execute(text("SELECT task_id FROM smart_tasks WHERE task_code='TSK-RT-1'")).scalar()
            conn.execute(
                text(
                    """
                    INSERT INTO action_block_overrides
                        (import_file_id, action_type, entity_type, override_reason, approved_by, approved_by_role, follow_up_task_id, created_at)
                    VALUES
                        (:imp_id, 'START_CLEARANCE', 'ImportFile', 'Valid override reason', 'admin', 'ADMIN', :task_id, '2026-12-29 00:00:00')
                    """
                ),
                {"imp_id": imp_id, "task_id": task_id},
            )
            # Deleting referenced SmartTask MUST fail due to ON DELETE RESTRICT
            with pytest.raises(IntegrityError):
                conn.execute(text("DELETE FROM smart_tasks WHERE task_id = :tid"), {"tid": task_id})
    finally:
        engine.dispose()

    # Clean downgrade & re-upgrade
    command.downgrade(cfg, "b4c6d8e0f2a5")
    conn = sqlite3.connect(db_file)
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert "document_readiness_clearances" not in tables
        assert "document_readiness_waivers" not in tables
        assert "action_block_overrides" not in tables
    finally:
        conn.close()

    command.upgrade(cfg, "c5d7e9f1a3b6")
    conn = sqlite3.connect(db_file)
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {
            "document_readiness_clearances",
            "document_readiness_waivers",
            "action_block_overrides",
        }.issubset(tables)
    finally:
        conn.close()


def test_d19_boundary_matching_snapshot_no_arabic_and_waiver_supersede(client, db_session, tmp_path, monkeypatch):
    import re
    from modules.import_documentation import shipment_document_service as sds
    from modules.import_documentation.readiness_clearance_service import _is_eu_origin_text

    monkeypatch.setattr(sds, "STORAGE_DIR", str(tmp_path / "docs_boundary"))

    # 1. EU boundary matching: "neutral" and "reunion" must NOT match EU
    assert _is_eu_origin_text("neutral") is False
    assert _is_eu_origin_text("reunion") is False
    assert _is_eu_origin_text("Reunion Island") is False
    assert _is_eu_origin_text("Germany") is True
    assert _is_eu_origin_text("EU") is True

    imp_file = _seed_import_file(db_session, "IMP-D19-BND")
    admin = _create_user(db_session, "d19_bnd_admin", "ADMIN")
    _seed_all_seven_approved(db_session, imp_file)

    # Issue clearance and confirm stored required_docs_snapshot JSON has ZERO Arabic chars
    issued = client.post(
        "/api/v1/import-documentation/readiness-clearance/issue",
        json={"import_file_id": imp_file.import_file_id},
        headers=_auth_header(admin),
    )
    assert issued.status_code == 201
    clearance_id = issued.json()["clearance_id"]
    row = db_session.query(DocumentReadinessClearance).filter_by(clearance_id=clearance_id).one()
    assert row.required_docs_snapshot
    assert re.search(r"[\u0600-\u06FF]", row.required_docs_snapshot) is None

    # 2. Uploading unrelated docs containing "bl" substring must NOT reset DraftBL or revoke clearance
    for doc_name in ("cable_spec.pdf", "public_notice.pdf", "billing_note.pdf"):
        doc = ShipmentDocumentItem(
            document_code=f"DOC-{doc_name}",
            import_file_id=imp_file.import_file_id,
            doc_name=doc_name,
            doc_number="REF-1",
            issue_date=date.today(),
            status="Approved",
            is_active=True,
        )
        db_session.add(doc)
        db_session.commit()
        db_session.refresh(doc)
        up = client.post(
            f"/api/v1/import-documentation/shipment-documents/{doc.document_id}/versions",
            files={"file": (doc_name, io.BytesIO(b"%PDF-1.4 benign"), "application/pdf")},
            headers=_auth_header(admin),
        )
        assert up.status_code == 201, up.text

    db_session.expire_all()
    assert db_session.query(DocumentReadinessClearance).filter_by(clearance_id=clearance_id).one().status == "ISSUED"
    assert db_session.query(DraftBLReviewSession).filter_by(import_file_id=imp_file.import_file_id).one().status == "FINAL"

    # 3. Superseding a waiver then revoking the new one must NOT resurrect the older waiver
    w1 = client.post(
        "/api/v1/import-documentation/readiness-clearance/waivers",
        json={"import_file_id": imp_file.import_file_id, "doc_key": "COO", "reason": "First waiver reason"},
        headers=_auth_header(admin),
    )
    assert w1.status_code == 201
    w1_id = w1.json()["waiver_id"]

    w2 = client.post(
        "/api/v1/import-documentation/readiness-clearance/waivers",
        json={"import_file_id": imp_file.import_file_id, "doc_key": "COO", "reason": "Second superseding waiver"},
        headers=_auth_header(admin),
    )
    assert w2.status_code == 201
    w2_id = w2.json()["waiver_id"]

    del_w2 = client.delete(
        f"/api/v1/import-documentation/readiness-clearance/waivers/{w2_id}",
        headers=_auth_header(admin),
    )
    assert del_w2.status_code == 200

    db_session.expire_all()
    old_w1 = db_session.query(DocumentReadinessWaiver).filter_by(waiver_id=w1_id).one()
    assert old_w1.is_active is False
    assert old_w1.revoked_at is not None
    live = client.get(
        f"/api/v1/import-documentation/readiness-clearance/{imp_file.import_file_id}",
        headers=_auth_header(admin),
    ).json()
    coo_entry = next(d for d in live["documents"] if d["doc_key"] == "COO")
    assert coo_entry["waiver"] is None

