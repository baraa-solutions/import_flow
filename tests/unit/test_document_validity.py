"""Comprehensive tests for Phase 3 Stream 1: document_validity module, GAFTA engine, seed, audit, and export."""

from __future__ import annotations

import io
import json
from datetime import date, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

import main
from database.database import Base, get_db
from modules.audit_logs.model import AuditLog
from modules.auth import permissions as auth_permissions
from modules.auth.permissions import invalidate_permission_cache
from modules.external_service_providers.model import ExternalServiceProvider
from modules.auth.security import create_access_token
from modules.auth.seed_rbac import seed_rbac
from modules.cargo_insurance.model import CargoInsuranceCertificate
from modules.common import system_messages as sm
from modules.document_validity.model import DocumentValidityRule, GaftaMemberCountry
from modules.document_validity.seed import seed_document_validity
from modules.document_validity.validators import (
    LEGACY_UNSPECIFIED_AR,
    NEWS_SOURCE_TAG,
    add_months,
    compute_expiry_from_duration,
    evaluate_validity_status,
)
from modules.import_documentation.model import (
    CertificateOfOriginReviewSession,
    InspectionCertificateReviewSession,
)
from modules.import_files.model import ImportFile
from modules.inspection_requests.model import InspectionRequest
from modules.users.model import Permission, Role, User, UserPermission
from utils.cache_manager import memory_cache

PHASE3_CODES = (
    "GAFTA_OWNER_APPROVAL_REQUIRED",
    "DOC_VALIDITY_RULE_NOT_FOUND",
    "DOC_VALIDITY_RULE_EXISTS",
    "GAFTA_COUNTRY_NOT_FOUND",
    "INSPECTION_REQUEST_ID_REQUIRED",
    "INVALID_OPEN_POLICY_DATE_RANGE",
)


@pytest.fixture
def dv_env(tmp_path: Path):
    memory_cache.clear_all()
    invalidate_permission_cache()
    db_file = tmp_path / "document_validity_test.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    db = TestingSessionLocal()
    seed_rbac(db)
    roles = {r.role_code: r for r in db.query(Role).all()}
    perms = {p.permission_code: p for p in db.query(Permission).all()}

    admin = User(
        username="dv_admin",
        email="dv_admin@example.com",
        hashed_password="x",
        full_name="DV Admin",
        role="ADMIN",
        role_id=roles["ADMIN"].role_id,
        is_active=True,
    )
    viewer = User(
        username="dv_viewer",
        email="dv_viewer@example.com",
        hashed_password="x",
        full_name="DV Viewer",
        role="AUDITOR_VIEWER",
        role_id=roles["AUDITOR_VIEWER"].role_id,
        is_active=True,
    )
    md_viewer = User(
        username="dv_md_viewer",
        email="dv_md_viewer@example.com",
        hashed_password="x",
        full_name="DV MD Viewer",
        role="AUDITOR_VIEWER",
        role_id=roles["AUDITOR_VIEWER"].role_id,
        is_active=True,
    )
    db.add_all([admin, viewer, md_viewer])
    db.flush()

    # Grant md_viewer master_data.view + reports.view only (NO master_data.edit, NO reports.export)
    for perm_code in ("master_data.view", "reports.view"):
        if perm_code in perms:
            db.add(
                UserPermission(
                    user_id=md_viewer.user_id,
                    permission_id=perms[perm_code].permission_id,
                    is_granted=True,
                )
            )
    db.commit()
    for u in (admin, viewer, md_viewer):
        db.refresh(u)

    tokens = {
        "admin": create_access_token({"sub": str(admin.user_id), "tv": admin.token_version or 0}),
        "viewer": create_access_token({"sub": str(viewer.user_id), "tv": viewer.token_version or 0}),
        "md_viewer": create_access_token({"sub": str(md_viewer.user_id), "tv": md_viewer.token_version or 0}),
    }
    db.close()

    def override_get_db():
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    prev_overrides = dict(main.app.dependency_overrides)
    main.app.dependency_overrides[get_db] = override_get_db
    client = TestClient(main.app)
    try:
        yield {
            "client": client,
            "SessionLocal": TestingSessionLocal,
            "tokens": tokens,
        }
    finally:
        main.app.dependency_overrides.clear()
        main.app.dependency_overrides.update(prev_overrides)
        invalidate_permission_cache()
        memory_cache.clear_all()
        engine.dispose()


def _auth(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


# ── Pure date-boundary unit tests ────────────────────────────────────────────

def test_date_boundary_classification():
    today = date(2026, 6, 15)
    assert evaluate_validity_status(None, today=today, warning_days=14) == ("MISSING_DATE", None)
    assert evaluate_validity_status(today - timedelta(days=1), today=today, warning_days=14) == ("EXPIRED", -1)
    assert evaluate_validity_status(today, today=today, warning_days=14) == ("EXPIRING_SOON", 0)
    assert evaluate_validity_status(today + timedelta(days=14), today=today, warning_days=14) == ("EXPIRING_SOON", 14)
    assert evaluate_validity_status(today + timedelta(days=15), today=today, warning_days=14) == ("VALID", 15)


def test_duration_computation_and_month_clamping():
    ref = date(2026, 1, 31)
    assert add_months(ref, 1) == date(2026, 2, 28)
    assert compute_expiry_from_duration(None, 30, None) is None
    assert compute_expiry_from_duration(ref, None, None) is None
    assert compute_expiry_from_duration(ref, 10, None) == date(2026, 2, 10)
    assert compute_expiry_from_duration(ref, None, 1) == date(2026, 2, 28)


# ── Message code parity tests ────────────────────────────────────────────────

def test_phase3_message_codes_full_parity():
    root = Path(__file__).resolve().parents[2]
    contract = json.loads((root / "docs" / "system_message_codes.json").read_text(encoding="utf-8"))
    ar_dart = (
        root / "frontend" / "lib" / "core" / "localization" / "system_messages" / "system_message_catalog_ar.dart"
    ).read_text(encoding="utf-8")
    en_dart = (
        root / "frontend" / "lib" / "core" / "localization" / "system_messages" / "system_message_catalog_en.dart"
    ).read_text(encoding="utf-8")

    for code in PHASE3_CODES:
        assert code in sm.CATALOG, f"Missing {code} in system_messages.CATALOG"
        assert code in contract, f"Missing {code} in docs/system_message_codes.json"
        assert f"'{code}':" in ar_dart, f"Missing {code} in AR dart catalog"
        assert f"'{code}':" in en_dart, f"Missing {code} in EN dart catalog"


# ── Seed idempotency & invariants ────────────────────────────────────────────

def test_seed_endpoint_is_idempotent_and_preserves_unknown_nulls(dv_env):
    client = dv_env["client"]
    tokens = dv_env["tokens"]
    SessionLocal = dv_env["SessionLocal"]

    res1 = client.post("/api/v1/document-validity/seed", headers=_auth(tokens["admin"]))
    assert res1.status_code == 200
    body1 = res1.json()
    assert body1 == {
        "rules_created": 5,
        "rules_existing": 0,
        "gafta_created": 20,
        "gafta_existing": 0,
    }

    # Verify rules keep unknown legal durations/dates NULL and TEMPORARY
    rules_resp = client.get("/api/v1/document-validity/rules", headers=_auth(tokens["admin"]))
    assert rules_resp.status_code == 200
    rules_data = rules_resp.json()
    assert rules_data["total"] == 5
    for rule in rules_data["items"]:
        assert rule["verification_status"] == "TEMPORARY"
        assert rule["validity_days"] is None
        assert rule["validity_months"] is None
        assert rule["effective_date"] is None
        assert rule["warning_days_before"] is None

    # Verify 20 GAFTA countries & exact owner statuses
    gafta_resp = client.get("/api/v1/document-validity/gafta-members", headers=_auth(tokens["admin"]))
    assert gafta_resp.status_code == 200
    gafta_data = gafta_resp.json()
    assert gafta_data["total"] == 20
    by_code = {m["country_code"]: m for m in gafta_data["items"]}
    assert by_code["SO"]["application_status"] == "NOT_APPLIED"
    assert by_code["MR"]["application_status"] == "NOT_APPLIED"
    assert by_code["PS"]["application_status"] == "SPECIAL_TREATMENT"
    assert by_code["SY"]["application_status"] == "APPLIED"
    assert by_code["SY"]["source_tag"] == NEWS_SOURCE_TAG
    assert by_code["DZ"]["application_status"] == "APPLIED"
    assert by_code["DZ"]["source_tag"] == NEWS_SOURCE_TAG
    for code in ("BH", "EG", "IQ", "JO", "KW", "LB", "LY", "MA", "OM", "QA", "SA", "SD", "TN", "AE", "YE"):
        assert by_code[code]["application_status"] == "APPLIED"
    for member in gafta_data["items"]:
        assert member["rule_status"] == "TEMPORARY"
        assert member["effective_date"] is None
        assert member["free_zone_warning"] is True
        assert member["requires_arab_coo_and_roo"] is True

    # Edit one record then re-seed: must NOT overwrite existing row
    db = SessionLocal()
    try:
        eg = db.query(GaftaMemberCountry).filter_by(country_code="EG").first()
        eg.notes = "Custom owner note"
        db.commit()
    finally:
        db.close()

    res2 = client.post("/api/v1/document-validity/seed", headers=_auth(tokens["admin"]))
    assert res2.status_code == 200
    assert res2.json() == {
        "rules_created": 0,
        "rules_existing": 5,
        "gafta_created": 0,
        "gafta_existing": 20,
    }

    db = SessionLocal()
    try:
        eg = db.query(GaftaMemberCountry).filter_by(country_code="EG").first()
        assert eg.notes == "Custom owner note"
    finally:
        db.close()


# ── Rules CRUD, Owner Approval Guard, Soft Delete, AuditLog ─────────────────

def test_rules_crud_audit_log_and_owner_approval(dv_env):
    client = dv_env["client"]
    tokens = dv_env["tokens"]
    SessionLocal = dv_env["SessionLocal"]

    # Create directly as CONFIRMED without owner approval -> 403
    blocked_create = client.post(
        "/api/v1/document-validity/rules",
        json={
            "rule_code": "test_confirmed",
            "document_type": "coo",
            "rule_name_ar": "قاعدة اختبار",
            "rule_name_en": "Test Rule",
            "verification_status": "CONFIRMED",
        },
        headers=_auth(tokens["admin"]),
    )
    assert blocked_create.status_code == 403
    assert blocked_create.json()["detail"]["code"] == "GAFTA_OWNER_APPROVAL_REQUIRED"

    # Create as TEMPORARY -> 201
    created = client.post(
        "/api/v1/document-validity/rules",
        json={
            "rule_code": "coo_test_rule",
            "document_type": "coo",
            "rule_name_ar": "قاعدة منشأ اختبارية",
            "rule_name_en": "Test COO Rule",
            "validity_days": 90,
            "warning_days_before": 14,
            "verification_status": "TEMPORARY",
        },
        headers=_auth(tokens["admin"]),
    )
    assert created.status_code == 201
    rule = created.json()
    rule_id = rule["rule_id"]
    assert rule["rule_code"] == "COO_TEST_RULE"
    assert rule["document_type"] == "COO"

    # Duplicate code -> 409
    dup = client.post(
        "/api/v1/document-validity/rules",
        json={
            "rule_code": "COO_TEST_RULE",
            "document_type": "COO",
            "rule_name_ar": "مكرر",
            "rule_name_en": "Duplicate",
        },
        headers=_auth(tokens["admin"]),
    )
    assert dup.status_code == 409
    assert dup.json()["detail"]["code"] == "DOC_VALIDITY_RULE_EXISTS"

    # Promote TEMPORARY -> CONFIRMED without owner_approved -> 403
    blocked_update = client.put(
        f"/api/v1/document-validity/rules/{rule_id}",
        json={"verification_status": "CONFIRMED"},
        headers=_auth(tokens["admin"]),
    )
    assert blocked_update.status_code == 403
    assert blocked_update.json()["detail"]["code"] == "GAFTA_OWNER_APPROVAL_REQUIRED"

    # Promote with owner_approved=True -> 200
    promoted = client.put(
        f"/api/v1/document-validity/rules/{rule_id}",
        json={"verification_status": "CONFIRMED", "owner_approved": True, "validity_days": 120, "version": rule["version"]},
        headers=_auth(tokens["admin"]),
    )
    assert promoted.status_code == 200
    assert promoted.json()["verification_status"] == "CONFIRMED"
    assert promoted.json()["validity_days"] == 120

    # Mutating a substantive field on an already-CONFIRMED rule WITHOUT owner_approved -> 403
    blocked_confirmed_edit = client.put(
        f"/api/v1/document-validity/rules/{rule_id}",
        json={"validity_days": 180},
        headers=_auth(tokens["admin"]),
    )
    assert blocked_confirmed_edit.status_code == 403
    assert blocked_confirmed_edit.json()["detail"]["code"] == "GAFTA_OWNER_APPROVAL_REQUIRED"

    # Soft delete of already-CONFIRMED rule WITHOUT owner_approved=true -> 403
    blocked_delete = client.delete(
        f"/api/v1/document-validity/rules/{rule_id}",
        headers=_auth(tokens["admin"]),
    )
    assert blocked_delete.status_code == 403
    assert blocked_delete.json()["detail"]["code"] == "GAFTA_OWNER_APPROVAL_REQUIRED"

    # Soft delete WITH owner_approved=true -> 200
    deleted = client.delete(
        f"/api/v1/document-validity/rules/{rule_id}?owner_approved=true&version={promoted.json()['version']}",
        headers=_auth(tokens["admin"]),
    )
    assert deleted.status_code == 200
    assert deleted.json()["is_active"] is False

    # Hidden from default list, present with include_inactive=true
    assert client.get("/api/v1/document-validity/rules", headers=_auth(tokens["admin"])).json()["total"] == 0
    assert (
        client.get(
            "/api/v1/document-validity/rules?include_inactive=true",
            headers=_auth(tokens["admin"]),
        ).json()["total"]
        == 1
    )

    # Not found -> 404
    nf = client.put(
        "/api/v1/document-validity/rules/999999",
        json={"notes": "missing"},
        headers=_auth(tokens["admin"]),
    )
    assert nf.status_code == 404
    assert nf.json()["detail"]["code"] == "DOC_VALIDITY_RULE_NOT_FOUND"

    # Verify AuditLog recorded CREATE, UPDATE, DELETE with old/new JSON & username
    db = SessionLocal()
    try:
        logs = (
            db.query(AuditLog)
            .filter_by(entity_type="DocumentValidityRule", entity_id=rule_id)
            .order_by(AuditLog.log_id.asc())
            .all()
        )
        assert [l.action for l in logs] == ["CREATE", "UPDATE", "DELETE"]
        assert all(l.performed_by == "dv_admin" for l in logs)
        assert logs[0].old_values is None
        assert json.loads(logs[0].new_values)["validity_days"] == 90
        assert json.loads(logs[1].old_values)["verification_status"] == "TEMPORARY"
        assert json.loads(logs[1].new_values)["verification_status"] == "CONFIRMED"
        assert json.loads(logs[2].old_values)["is_active"] is True
        assert json.loads(logs[2].new_values)["is_active"] is False
    finally:
        db.close()


# ── GAFTA Member Updates & Evaluation Engine ────────────────────────────────

def test_gafta_update_guard_and_evaluator_rules(dv_env):
    client = dv_env["client"]
    tokens = dv_env["tokens"]
    SessionLocal = dv_env["SessionLocal"]

    client.post("/api/v1/document-validity/seed", headers=_auth(tokens["admin"]))

    # Missing country -> 404
    nf = client.put(
        "/api/v1/document-validity/gafta-members/ZZ",
        json={"notes": "nope"},
        headers=_auth(tokens["admin"]),
    )
    assert nf.status_code == 404
    assert nf.json()["detail"]["code"] == "GAFTA_COUNTRY_NOT_FOUND"

    # TEMPORARY -> CONFIRMED blocked without owner_approved
    blocked = client.put(
        "/api/v1/document-validity/gafta-members/EG",
        json={"rule_status": "CONFIRMED"},
        headers=_auth(tokens["admin"]),
    )
    assert blocked.status_code == 403
    assert blocked.json()["detail"]["code"] == "GAFTA_OWNER_APPROVAL_REQUIRED"

    # Approved promotion succeeds + writes AuditLog with int entity_id
    ok = client.put(
        "/api/v1/document-validity/gafta-members/EG",
        json={"rule_status": "CONFIRMED", "owner_approved": True, "source": "Official Gazette", "version": 1},
        headers=_auth(tokens["admin"]),
    )
    assert ok.status_code == 200
    assert ok.json()["rule_status"] == "CONFIRMED"
    assert ok.json()["verified_at"] is not None

    # Mutating a substantive field on an already-CONFIRMED GAFTA member WITHOUT owner_approved -> 403
    blocked_confirmed_gafta = client.put(
        "/api/v1/document-validity/gafta-members/EG",
        json={"source": "Unapproved Override"},
        headers=_auth(tokens["admin"]),
    )
    assert blocked_confirmed_gafta.status_code == 403
    assert blocked_confirmed_gafta.json()["detail"]["code"] == "GAFTA_OWNER_APPROVAL_REQUIRED"

    db = SessionLocal()
    try:
        log = db.query(AuditLog).filter_by(entity_type="GaftaMemberCountry", entity_code="EG").first()
        assert log is not None
        assert isinstance(log.entity_id, int)
        assert log.performed_by == "dv_admin"
        assert json.loads(log.old_values)["rule_status"] == "TEMPORARY"
        assert json.loads(log.new_values)["rule_status"] == "CONFIRMED"
    finally:
        db.close()

    # Evaluator checks (md_viewer has master_data.view)
    eg_ok = client.post(
        "/api/v1/document-validity/evaluate-gafta",
        json={
            "country_code": "eg",
            "is_free_zone": False,
            "has_valid_arab_coo": True,
            "meets_rules_of_origin": True,
        },
        headers=_auth(tokens["md_viewer"]),
    )
    assert eg_ok.status_code == 200
    assert eg_ok.json()["country_code"] == "EG"
    assert eg_ok.json()["application_status"] == "APPLIED"
    assert eg_ok.json()["eligible_for_exemption"] is True

    # SO / MR -> NOT_APPLIED
    for code in ("SO", "MR"):
        r = client.post(
            "/api/v1/document-validity/evaluate-gafta",
            json={
                "country_code": code,
                "is_free_zone": False,
                "has_valid_arab_coo": True,
                "meets_rules_of_origin": True,
            },
            headers=_auth(tokens["md_viewer"]),
        )
        assert r.status_code == 200
        assert r.json()["application_status"] == "NOT_APPLIED"
        assert r.json()["eligible_for_exemption"] is False

    # PS -> SPECIAL_TREATMENT (unilateral preference)
    ps = client.post(
        "/api/v1/document-validity/evaluate-gafta",
        json={
            "country_code": "PS",
            "is_free_zone": False,
            "has_valid_arab_coo": True,
            "meets_rules_of_origin": True,
        },
        headers=_auth(tokens["md_viewer"]),
    )
    assert ps.status_code == 200
    assert ps.json()["application_status"] == "SPECIAL_TREATMENT"
    assert any("أحادي" in w for w in ps.json()["warnings"])
    assert "أحادي" in ps.json()["reason_ar"]

    # SY / DZ -> news source warning
    for code in ("SY", "DZ"):
        r = client.post(
            "/api/v1/document-validity/evaluate-gafta",
            json={
                "country_code": code,
                "is_free_zone": False,
                "has_valid_arab_coo": True,
                "meets_rules_of_origin": True,
            },
            headers=_auth(tokens["md_viewer"]),
        )
        assert r.status_code == 200
        assert r.json()["source_tag"] == NEWS_SOURCE_TAG
        assert any(NEWS_SOURCE_TAG in w for w in r.json()["warnings"])

    # Free zone ALWAYS sets eligible=False + warning
    fz = client.post(
        "/api/v1/document-validity/evaluate-gafta",
        json={
            "country_code": "EG",
            "is_free_zone": True,
            "has_valid_arab_coo": True,
            "meets_rules_of_origin": True,
        },
        headers=_auth(tokens["md_viewer"]),
    )
    assert fz.status_code == 200
    assert fz.json()["eligible_for_exemption"] is False
    assert any("منطقة حرة" in w for w in fz.json()["warnings"])

    # Missing Arab COO or rules of origin ALWAYS sets eligible=False
    no_coo = client.post(
        "/api/v1/document-validity/evaluate-gafta",
        json={
            "country_code": "EG",
            "is_free_zone": False,
            "has_valid_arab_coo": False,
            "meets_rules_of_origin": True,
        },
        headers=_auth(tokens["md_viewer"]),
    )
    assert no_coo.status_code == 200
    assert no_coo.json()["eligible_for_exemption"] is False

    no_roo = client.post(
        "/api/v1/document-validity/evaluate-gafta",
        json={
            "country_code": "EG",
            "is_free_zone": False,
            "has_valid_arab_coo": True,
            "meets_rules_of_origin": False,
        },
        headers=_auth(tokens["md_viewer"]),
    )
    assert no_roo.status_code == 200
    assert no_roo.json()["eligible_for_exemption"] is False


# ── Report Aggregation, Filtering, Excel Export & RBAC ──────────────────────

def test_report_aggregation_filters_and_excel_export(dv_env):
    client = dv_env["client"]
    tokens = dv_env["tokens"]
    SessionLocal = dv_env["SessionLocal"]
    today = date.today()

    db = SessionLocal()
    try:
        seed_document_validity(db, actor="dv_admin")
        imp = ImportFile(
            import_file_code="IF-DV-001",
            company_name="Sorour Co",
            supplier_name="ACME",
            current_step_code="STEP_08_COO",
            is_active=True,
        )
        db.add(imp)
        db.flush()

        # COO with missing rule duration -> MISSING_DATE
        db.add(
            CertificateOfOriginReviewSession(
                coo_review_code="COO-REV-001",
                import_file_id=imp.import_file_id,
                certificate_type="EUR.1",
                certificate_number="EUR1-998",
                exporter_name="ACME",
                importer_name="Sorour Co",
                country_of_origin="Germany",
                certification_date=today - timedelta(days=5),
                is_active=True,
            )
        )

        # Cargo Insurance expiring soon (today + 7)
        db.add(
            CargoInsuranceCertificate(
                certificate_code="INS-DV-001",
                policy_number="POL-OPEN-77",
                policy_type="OPEN_DECLARATION",
                import_file_id=imp.import_file_id,
                insured_entity_name="Sorour Co",
                port_of_loading="Hamburg",
                port_of_discharge="Alexandria",
                policy_issue_date=today - timedelta(days=30),
                open_policy_valid_from=today - timedelta(days=30),
                open_policy_valid_to=today + timedelta(days=7),
                is_active=True,
            )
        )

        # Legacy Inspection session (inspection_request_id=None) -> EXPIRED & "غير محدد"
        db.add(
            InspectionCertificateReviewSession(
                inspection_review_code="INSP-REV-LEG",
                import_file_id=imp.import_file_id,
                inspection_request_id=None,
                certificate_number="COC-LEGACY-1",
                issue_date=today - timedelta(days=60),
                expiry_date=today - timedelta(days=1),
                is_active=True,
            )
        )

        # Linked Inspection session -> VALID (today + 45)
        provider = ExternalServiceProvider(
            partner_code="INSP-SGS-01",
            partner_name="SGS",
            partner_type="Inspection Agency",
        )
        db.add(provider)
        db.flush()
        req = InspectionRequest(
            request_code="IR-DV-2026-01",
            import_file_id=imp.import_file_id,
            inspection_body_id=provider.provider_id,
            inspection_body_name="SGS",
            requested_inspection_date=today - timedelta(days=10),
            status="COMPLETED",
        )
        db.add(req)
        db.flush()
        db.add(
            InspectionCertificateReviewSession(
                inspection_review_code="INSP-REV-LINK",
                import_file_id=imp.import_file_id,
                inspection_request_id=req.request_id,
                certificate_number="COC-VALID-2",
                issue_date=today - timedelta(days=5),
                expiry_date=today + timedelta(days=45),
                is_active=True,
            )
        )
        db.commit()
    finally:
        db.close()

    # Full report
    resp = client.get("/api/v1/document-validity/report", headers=_auth(tokens["md_viewer"]))
    assert resp.status_code == 200
    data = resp.json()
    assert data["summary"] == {
        "total": 4,
        "valid": 1,
        "expiring_soon": 1,
        "expired": 1,
        "missing_date": 1,
        "unspecified_legacy_inspection": 1,
    }
    by_doc = {item["document_number"]: item for item in data["items"]}
    assert by_doc["EUR1-998"]["validity_status"] == "MISSING_DATE"
    assert by_doc["EUR1-998"]["is_legacy_unlinked_inspection"] is False
    assert by_doc["EUR1-998"]["verification_status"] == "TEMPORARY"
    assert by_doc["POL-OPEN-77"]["validity_status"] == "EXPIRING_SOON"
    assert by_doc["POL-OPEN-77"]["days_remaining"] == 7
    assert by_doc["POL-OPEN-77"]["is_legacy_unlinked_inspection"] is False
    assert by_doc["POL-OPEN-77"]["verification_status"] == "TEMPORARY"
    assert by_doc["COC-LEGACY-1"]["validity_status"] == "EXPIRED"
    assert by_doc["COC-LEGACY-1"]["originating_request_code"] == LEGACY_UNSPECIFIED_AR
    assert by_doc["COC-LEGACY-1"]["is_legacy_unlinked_inspection"] is True
    assert by_doc["COC-LEGACY-1"]["verification_status"] == "TEMPORARY"
    assert by_doc["COC-VALID-2"]["validity_status"] == "VALID"
    assert by_doc["COC-VALID-2"]["originating_request_code"] == "IR-DV-2026-01"
    assert by_doc["COC-VALID-2"]["is_legacy_unlinked_inspection"] is False
    assert by_doc["COC-VALID-2"]["verification_status"] == "TEMPORARY"

    # Filters
    f_status = client.get(
        "/api/v1/document-validity/report?status=EXPIRED",
        headers=_auth(tokens["md_viewer"]),
    )
    assert f_status.status_code == 200
    assert f_status.json()["summary"]["total"] == 1
    assert f_status.json()["items"][0]["document_number"] == "COC-LEGACY-1"

    f_type = client.get(
        "/api/v1/document-validity/report?document_type=INSURANCE",
        headers=_auth(tokens["md_viewer"]),
    )
    assert f_type.status_code == 200
    assert f_type.json()["summary"]["total"] == 1
    assert f_type.json()["items"][0]["document_number"] == "POL-OPEN-77"

    f_search = client.get(
        "/api/v1/document-validity/report?search=IR-DV-2026-01",
        headers=_auth(tokens["md_viewer"]),
    )
    assert f_search.status_code == 200
    assert f_search.json()["summary"]["total"] == 1
    assert f_search.json()["items"][0]["document_number"] == "COC-VALID-2"

    # Export denied for user without reports.export
    exp_denied = client.get(
        "/api/v1/document-validity/report/export",
        headers=_auth(tokens["md_viewer"]),
    )
    assert exp_denied.status_code == 403

    # Export allowed for admin -> valid .xlsx with Arabic summary + details sheets
    exp = client.get("/api/v1/document-validity/report/export", headers=_auth(tokens["admin"]))
    assert exp.status_code == 200
    assert exp.headers["content-disposition"] == 'attachment; filename="Document Validity - ALL.xlsx"'
    wb = load_workbook(io.BytesIO(exp.content))
    assert wb.sheetnames == ["الملخص", "تقرير الصلاحية"]
    assert wb["تقرير الصلاحية"].max_row == 5  # 1 header + 4 items
    assert wb["الملخص"].cell(row=3, column=2).value == 4


def test_rbac_blocks_unauthorized_and_unauthenticated(dv_env, monkeypatch):
    client = dv_env["client"]
    tokens = dv_env["tokens"]
    monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)

    assert client.get("/api/v1/document-validity/rules").status_code == 401
    assert client.post("/api/v1/document-validity/seed").status_code == 401
    assert client.get("/api/v1/document-validity/report").status_code == 401
    assert client.get("/api/v1/document-validity/report/export").status_code == 401

    assert client.post("/api/v1/document-validity/seed", headers=_auth(tokens["viewer"])).status_code == 403
    assert (
        client.post(
            "/api/v1/document-validity/rules",
            json={
                "rule_code": "NOPE",
                "document_type": "COO",
                "rule_name_ar": "مرفوض",
                "rule_name_en": "Denied",
            },
            headers=_auth(tokens["viewer"]),
        ).status_code
        == 403
    )
    assert (
        client.put(
            "/api/v1/document-validity/gafta-members/EG",
            json={"notes": "nope"},
            headers=_auth(tokens["viewer"]),
        ).status_code
        == 403
    )
    assert (
        client.put(
            "/api/v1/document-validity/gafta-members/EG",
            json={"notes": "nope"},
            headers=_auth(tokens["md_viewer"]),
        ).status_code
        == 403
    )


def test_non_admin_with_master_data_edit_cannot_bypass_owner_approval(dv_env):
    client = dv_env["client"]
    tokens = dv_env["tokens"]
    SessionLocal = dv_env["SessionLocal"]

    db = SessionLocal()
    try:
        roles = {r.role_code: r for r in db.query(Role).all()}
        perms = {p.permission_code: p for p in db.query(Permission).all()}
        md_editor = User(
            username="dv_md_editor",
            email="dv_md_editor@example.com",
            hashed_password="x",
            full_name="DV MD Editor",
            role="AUDITOR_VIEWER",
            role_id=roles["AUDITOR_VIEWER"].role_id,
            is_active=True,
        )
        db.add(md_editor)
        db.flush()
        for perm_code in ("master_data.view", "master_data.edit"):
            db.add(
                UserPermission(
                    user_id=md_editor.user_id,
                    permission_id=perms[perm_code].permission_id,
                    is_granted=True,
                )
            )
        db.commit()
        db.refresh(md_editor)
        md_editor_token = create_access_token(
            {"sub": str(md_editor.user_id), "tv": md_editor.token_version or 0}
        )
    finally:
        db.close()

    # Seed GAFTA members + create a TEMPORARY rule that md_editor tries to promote
    assert client.post("/api/v1/document-validity/seed", headers=_auth(tokens["admin"])).status_code == 200
    created_temp = client.post(
        "/api/v1/document-validity/rules",
        json={
            "rule_code": "NON_ADMIN_TEMP",
            "document_type": "COO",
            "rule_name_ar": "قاعدة مؤقتة",
            "rule_name_en": "Temp Rule",
            "verification_status": "TEMPORARY",
        },
        headers=_auth(md_editor_token),
    )
    assert created_temp.status_code == 201
    temp_rule_id = created_temp.json()["rule_id"]

    # Non-ADMIN sending owner_approved=true on POST /rules (CONFIRMED) -> 403
    r_post = client.post(
        "/api/v1/document-validity/rules",
        json={
            "rule_code": "SPOOF_CONFIRMED",
            "document_type": "COO",
            "rule_name_ar": "محاولة تجاوز",
            "rule_name_en": "Spoof Confirmed",
            "verification_status": "CONFIRMED",
            "owner_approved": True,
        },
        headers=_auth(md_editor_token),
    )
    assert r_post.status_code == 403
    assert r_post.json()["detail"]["code"] == "GAFTA_OWNER_APPROVAL_REQUIRED"

    # Non-ADMIN sending owner_approved=true on PUT /rules/{id} -> 403
    r_put = client.put(
        f"/api/v1/document-validity/rules/{temp_rule_id}",
        json={"verification_status": "CONFIRMED", "owner_approved": True},
        headers=_auth(md_editor_token),
    )
    assert r_put.status_code == 403
    assert r_put.json()["detail"]["code"] == "GAFTA_OWNER_APPROVAL_REQUIRED"

    # Admin confirms the rule, then non-ADMIN tries DELETE /rules/{id}?owner_approved=true -> 403
    assert (
        client.put(
            f"/api/v1/document-validity/rules/{temp_rule_id}",
            json={
                "verification_status": "CONFIRMED",
                "owner_approved": True,
                "version": created_temp.json()["version"],
            },
            headers=_auth(tokens["admin"]),
        ).status_code
        == 200
    )
    r_del = client.delete(
        f"/api/v1/document-validity/rules/{temp_rule_id}?owner_approved=true",
        headers=_auth(md_editor_token),
    )
    assert r_del.status_code == 403
    assert r_del.json()["detail"]["code"] == "GAFTA_OWNER_APPROVAL_REQUIRED"

    # Non-ADMIN sending owner_approved=true on PUT /gafta-members/EG -> 403
    r_gafta = client.put(
        "/api/v1/document-validity/gafta-members/EG",
        json={"rule_status": "CONFIRMED", "owner_approved": True},
        headers=_auth(md_editor_token),
    )
    assert r_gafta.status_code == 403
    assert r_gafta.json()["detail"]["code"] == "GAFTA_OWNER_APPROVAL_REQUIRED"


def test_excel_export_sanitizes_formula_injection(dv_env):
    client = dv_env["client"]
    tokens = dv_env["tokens"]
    SessionLocal = dv_env["SessionLocal"]
    today = date.today()

    db = SessionLocal()
    try:
        seed_document_validity(db, actor="dv_admin")
        imp = ImportFile(
            import_file_code="+SUM(1,2)",
            company_name="Sorour Co",
            supplier_name="ACME",
            current_step_code="-1+1",
            is_active=True,
        )
        db.add(imp)
        db.flush()

        db.add(
            CertificateOfOriginReviewSession(
                coo_review_code="COO-INJ-1",
                import_file_id=imp.import_file_id,
                certificate_type="EUR.1",
                certificate_number="=CMD|'/C calc'!A0",
                exporter_name="ACME",
                importer_name="Sorour Co",
                country_of_origin="Germany",
                certification_date=today - timedelta(days=5),
                is_active=True,
            )
        )
        db.add(
            CargoInsuranceCertificate(
                certificate_code="INS-INJ-1",
                policy_number="@HYPERLINK(\"http://evil\")",
                policy_type="OPEN_DECLARATION",
                import_file_id=imp.import_file_id,
                insured_entity_name="Sorour Co",
                port_of_loading="Hamburg",
                port_of_discharge="Alexandria",
                open_policy_valid_from=today - timedelta(days=10),
                open_policy_valid_to=today + timedelta(days=10),
                is_active=True,
            )
        )
        db.commit()
    finally:
        db.close()

    exp = client.get("/api/v1/document-validity/report/export", headers=_auth(tokens["admin"]))
    assert exp.status_code == 200
    wb = load_workbook(io.BytesIO(exp.content))
    ws = wb["تقرير الصلاحية"]
    rows = {ws.cell(row=r, column=3).value: r for r in range(2, ws.max_row + 1)}

    assert "'=CMD|'/C calc'!A0" in rows
    coo_row = rows["'=CMD|'/C calc'!A0"]
    assert ws.cell(row=coo_row, column=1).value == "'+SUM(1,2)"
    assert ws.cell(row=coo_row, column=4).value == "'-1+1"

    assert "'@HYPERLINK(\"http://evil\")" in rows


def test_alembic_d2e5f8a1b3c7_roundtrip_preserves_existing_rows(tmp_path: Path):
    db_file = tmp_path / "phase3_roundtrip.db"
    db_url = f"sqlite:///{db_file.as_posix()}"
    engine = create_engine(db_url, connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    # Seed existing pre-Phase-3 rows using ORM, then strip Phase 3 tables & columns
    db = SessionLocal()
    try:
        imp = ImportFile(
            import_file_code="IF-RT-001",
            company_name="Sorour Co",
            supplier_name="ACME",
            current_step_code="STEP_08_COO",
            is_active=True,
        )
        db.add(imp)
        db.flush()
        db.add(
            CertificateOfOriginReviewSession(
                coo_review_code="COO-RT-001",
                import_file_id=imp.import_file_id,
                certificate_type="EUR.1",
                certificate_number="EUR1-RT-1",
                exporter_name="ACME",
                importer_name="Sorour Co",
                country_of_origin="Germany",
                is_active=True,
            )
        )
        db.add(
            CargoInsuranceCertificate(
                certificate_code="INS-RT-001",
                policy_number="POL-RT-1",
                policy_type="OPEN_DECLARATION",
                import_file_id=imp.import_file_id,
                insured_entity_name="Sorour Co",
                port_of_loading="Hamburg",
                port_of_discharge="Alexandria",
                is_active=True,
            )
        )
        db.commit()
    finally:
        db.close()

    with engine.begin() as conn:
        insp = inspect(conn)
        if "gafta_member_countries" in insp.get_table_names():
            conn.execute(text("DROP TABLE gafta_member_countries"))
        if "document_validity_rules" in insp.get_table_names():
            conn.execute(text("DROP TABLE document_validity_rules"))
        for col in ("eur1_revised_rules", "origin_regime"):
            if col in {c["name"] for c in inspect(conn).get_columns("certificate_of_origin_review_sessions")}:
                conn.execute(text(f"ALTER TABLE certificate_of_origin_review_sessions DROP COLUMN {col}"))
        for col in ("open_policy_valid_from", "open_policy_valid_to", "policy_issue_date"):
            if col in {c["name"] for c in inspect(conn).get_columns("cargo_insurance_certificates")}:
                conn.execute(text(f"ALTER TABLE cargo_insurance_certificates DROP COLUMN {col}"))
    engine.dispose()

    root = Path(__file__).resolve().parents[2]
    cfg = Config(str(root / "alembic.ini"))
    cfg.attributes["url"] = db_url
    cfg.attributes["configure_logger"] = False

    def _assert_upgraded() -> None:
        eng = create_engine(db_url)
        try:
            with eng.connect() as conn:
                insp = inspect(conn)
                tables = set(insp.get_table_names())
                assert "document_validity_rules" in tables
                assert "gafta_member_countries" in tables
                coo_cols = {c["name"] for c in insp.get_columns("certificate_of_origin_review_sessions")}
                assert {"eur1_revised_rules", "origin_regime"}.issubset(coo_cols)
                ins_cols = {c["name"] for c in insp.get_columns("cargo_insurance_certificates")}
                assert {"open_policy_valid_from", "open_policy_valid_to", "policy_issue_date"}.issubset(ins_cols)
                coo_row = conn.execute(
                    text("SELECT certificate_number, eur1_revised_rules, origin_regime FROM certificate_of_origin_review_sessions WHERE coo_review_code='COO-RT-001'")
                ).fetchone()
                assert coo_row == ("EUR1-RT-1", None, None)
                ins_row = conn.execute(
                    text("SELECT policy_number, open_policy_valid_from, open_policy_valid_to, policy_issue_date FROM cargo_insurance_certificates WHERE certificate_code='INS-RT-001'")
                ).fetchone()
                assert ins_row == ("POL-RT-1", None, None, None)
        finally:
            eng.dispose()

    def _assert_downgraded() -> None:
        eng = create_engine(db_url)
        try:
            with eng.connect() as conn:
                insp = inspect(conn)
                tables = set(insp.get_table_names())
                assert "document_validity_rules" not in tables
                assert "gafta_member_countries" not in tables
                coo_cols = {c["name"] for c in insp.get_columns("certificate_of_origin_review_sessions")}
                assert not ({"eur1_revised_rules", "origin_regime"} & coo_cols)
                ins_cols = {c["name"] for c in insp.get_columns("cargo_insurance_certificates")}
                assert not ({"open_policy_valid_from", "open_policy_valid_to", "policy_issue_date"} & ins_cols)
                coo_row = conn.execute(
                    text("SELECT certificate_number FROM certificate_of_origin_review_sessions WHERE coo_review_code='COO-RT-001'")
                ).fetchone()
                assert coo_row == ("EUR1-RT-1",)
                ins_row = conn.execute(
                    text("SELECT policy_number FROM cargo_insurance_certificates WHERE certificate_code='INS-RT-001'")
                ).fetchone()
                assert ins_row == ("POL-RT-1",)
        finally:
            eng.dispose()

    command.stamp(cfg, "c1d4e7f2a8b5")
    command.upgrade(cfg, "d2e5f8a1b3c7")
    _assert_upgraded()

    command.downgrade(cfg, "c1d4e7f2a8b5")
    _assert_downgraded()

    command.upgrade(cfg, "d2e5f8a1b3c7")
    _assert_upgraded()
