"""
Batch 3 Stage 1 (PR-3A / D16) tests:
Form 4 Classification, 13 Configurable Exemptions Table, Strict SoD,
Bounded Attachment Uploads, FOC Non-Blocking Warning, Clearance/Declaration-46 Gate,
RBAC, and Alembic Roundtrip.
"""

from __future__ import annotations

import io
import sqlite3
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main
import modules.auth.permissions as auth_permissions
from database.database import Base, get_db
from modules.audit_logs.model import AuditLog
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.security import create_access_token, hash_password
from modules.auth.seed_rbac import seed_rbac
from modules.bank_form4 import exemption_service as ex_svc
from modules.bank_form4.exemption_seed import DEFAULT_FORM4_EXEMPTIONS, seed_default_form4_exemptions
from modules.bank_form4.model import BankForm4Record, Form4ExemptionRule, ImportFileForm4Exemption
from modules.currencies.model import Currency, ExchangeRate
from modules.customs_clearance import declaration_46_service, service as cc_service
from modules.customs_clearance.schemas import CustomsDeclaration46Submit
from modules.import_companies.model import ImportCompany
from modules.import_files.model import ImportFile
from modules.notifications.model import SystemNotification
from modules.supplier_invoices.model import SupplierInvoice, SupplierInvoiceLine
from modules.suppliers.model import Supplier
from modules.users.model import Role, User

REPO_ROOT = Path(__file__).resolve().parents[2]
PREV_REVISION = "a7b9c1d3e5f8"
NEW_REVISION = "b8c0d2e4f6a9"
PDF_BYTES = b"%PDF-1.4\n% Form 4 exemption supporting document\n%%EOF\n"
PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


@pytest.fixture()
def isolated_uploads(tmp_path, monkeypatch):
    root = tmp_path / "uploads" / "form4_exemptions"
    root.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(ex_svc, "_upload_root", lambda: root)
    return root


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
    seed_default_form4_exemptions(session)
    invalidate_permission_cache()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)
        invalidate_permission_cache()


@pytest.fixture()
def client(db_session, monkeypatch, isolated_uploads):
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


def _create_user(db, username: str, role_code: str) -> User:
    role_obj = db.query(Role).filter(Role.role_code == role_code).one()
    user = User(
        username=username,
        email=f"{username}@sorour.test",
        full_name=username,
        hashed_password=hash_password("Pass123!"),
        role=role_obj.role_code,
        role_id=role_obj.role_id,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def _headers(user: User) -> dict[str, str]:
    token = create_access_token({"sub": str(user.user_id), "role": user.role, "tv": user.token_version or 0})
    return {"Authorization": f"Bearer {token}"}


def _seed_company_supplier(db, suffix: str = "1") -> tuple[ImportCompany, Supplier]:
    comp = ImportCompany(
        importer_name=f"Sorour Import Co {suffix}",
        address="Cairo",
        country="Egypt",
        is_active=True,
    )
    sup = Supplier(
        supplier_code=f"SUP-D16-{suffix}",
        company_name=f"Supplier D16 {suffix}",
        supplier_type="Manufacturer",
        registration_type="CargoX",
        foreign_exporter_id=f"DE-D16-{suffix}",
        foreign_exporter_country="Germany",
        foreign_exporter_country_code="DE",
        address="Munich",
        is_active=True,
    )
    db.add_all([comp, sup])
    db.commit()
    db.refresh(comp)
    db.refresh(sup)
    return comp, sup


def _seed_import_file(
    db,
    code: str,
    *,
    company: ImportCompany | None = None,
    supplier: Supplier | None = None,
    enforced: bool = True,
    estimated_cost: float = 0.0,
    estimated_cost_currency: str = "USD",
    parent_import_file_id: int | None = None,
    form4_no: str | None = None,
    notes: str | None = None,
) -> ImportFile:
    if company is None or supplier is None:
        c, s = _seed_company_supplier(db, code)
        company = company or c
        supplier = supplier or s
    imp = ImportFile(
        import_file_code=code,
        company_id=company.company_id,
        company_name=company.importer_name,
        supplier_id=supplier.supplier_id,
        supplier_name=supplier.company_name,
        estimated_cost=estimated_cost,
        estimated_cost_currency=estimated_cost_currency,
        parent_import_file_id=parent_import_file_id,
        form4_no=form4_no,
        form4_classification_enforced=enforced,
        notes=notes,
        is_active=True,
    )
    db.add(imp)
    db.commit()
    db.refresh(imp)
    return imp


def _upload_pdf(client: TestClient, ex_id: int, headers: dict[str, str], filename: str = "proof.pdf"):
    return client.post(
        f"/api/v1/bank-form4/exemptions/{ex_id}/attachment",
        headers=headers,
        files={"file": (filename, io.BytesIO(PDF_BYTES), "application/pdf")},
    )


def _decl46_payload(import_file_id: int, dec_no: str = "DEC-46-D16-001") -> CustomsDeclaration46Submit:
    return CustomsDeclaration46Submit(
        import_file_id=import_file_id,
        declaration_46_no=dec_no,
        channel_type="Green",
        customs_office_name="Alexandria Port Customs",
    )


# ── 1. Seeding & Exemption Rules ────────────────────────────────────────────

def test_13_exemptions_seeded_idempotently_and_temporary(db_session):
    expected_codes = {
        "UNDER_2000_USD_NON_SPLIT",
        "PRIVATE_USE_25K_6M",
        "FREE_SAMPLES_PROMO",
        "DAMAGED_REPLACEMENT",
        "PERSONAL_USE",
        "TEMP_ADMISSION",
        "TEMP_RELEASE",
        "FREE_ZONE",
        "IN_KIND_SHARE",
        "EXPORT_RETURN",
        "EMBASSIES_INTL_GRANTS",
        "EGYPTIAN_PROJECTS_ABROAD",
        "MINISTER_APPROVAL",
    }
    rows = db_session.query(Form4ExemptionRule).all()
    assert len(rows) == 13
    assert {r.rule_code for r in rows} == expected_codes
    assert all(r.verification_status == "TEMPORARY" for r in rows)
    assert all(r.source_reference == "PENDING_OWNER_VERIFICATION" for r in rows)

    by_code = {r.rule_code: r for r in rows}
    assert by_code["UNDER_2000_USD_NON_SPLIT"].max_amount_usd == 2000.0
    assert by_code["UNDER_2000_USD_NON_SPLIT"].non_split_check is True
    assert by_code["PRIVATE_USE_25K_6M"].max_amount_usd == 25000.0
    assert by_code["PRIVATE_USE_25K_6M"].window_months == 6
    assert by_code["DAMAGED_REPLACEMENT"].requires_original_shipment_link is True

    # Edit one row and re-run seed -> idempotent, must NOT overwrite edit
    by_code["FREE_ZONE"].source_reference = "Ministerial Decree 99/2026"
    db_session.commit()
    res = seed_default_form4_exemptions(db_session)
    assert res == {"created": 0, "existing": 13, "total": len(DEFAULT_FORM4_EXEMPTIONS)}
    assert db_session.query(Form4ExemptionRule).filter_by(rule_code="FREE_ZONE").one().source_reference == "Ministerial Decree 99/2026"


def test_exemption_rules_rbac_and_cas_update(client, db_session):
    op = _create_user(db_session, "op_rules", "LOGISTICS_OPERATOR")
    mgr = _create_user(db_session, "mgr_rules", "GENERAL_MANAGER")

    # List works for operator
    r_list = client.get("/api/v1/bank-form4/exemption-rules", headers=_headers(op))
    assert r_list.status_code == 200
    assert r_list.json()["total"] == 13

    # Create/Update blocked for operator
    create_body = {
        "rule_code": "CUSTOM_TEMP_RULE",
        "name_ar": "قاعدة مؤقتة",
        "name_en": "Temporary Custom Rule",
        "reason": "Testing rule governance RBAC",
    }
    assert client.post("/api/v1/bank-form4/exemption-rules", headers=_headers(op), json=create_body).status_code == 403
    rule_id = r_list.json()["items"][0]["rule_id"]
    assert client.put(
        f"/api/v1/bank-form4/exemption-rules/{rule_id}",
        headers=_headers(op),
        json={"source_reference": "Blocked edit", "reason": "Unauthorized edit"},
    ).status_code == 403

    # Manager creates and updates with CAS
    r_create = client.post("/api/v1/bank-form4/exemption-rules", headers=_headers(mgr), json=create_body)
    assert r_create.status_code == 201
    new_rule = r_create.json()
    assert new_rule["rule_code"] == "CUSTOM_TEMP_RULE"

    r_upd = client.put(
        f"/api/v1/bank-form4/exemption-rules/{new_rule['rule_id']}",
        headers=_headers(mgr),
        json={
            "source_reference": "Owner circular 2026-12",
            "verification_status": "CONFIRMED",
            "expected_version": new_rule["version"],
            "reason": "Confirmed by owner",
        },
    )
    assert r_upd.status_code == 200
    assert r_upd.json()["version"] == new_rule["version"] + 1
    assert r_upd.json()["verification_status"] == "CONFIRMED"

    # Stale CAS version rejected with 409
    r_stale = client.put(
        f"/api/v1/bank-form4/exemption-rules/{new_rule['rule_id']}",
        headers=_headers(mgr),
        json={
            "source_reference": "Stale overwrite",
            "expected_version": new_rule["version"],
            "reason": "Should conflict",
        },
    )
    assert r_stale.status_code == 409


# ── 2. Classification, Attachment Upload, Strict SoD, RBAC ──────────────────

def test_subject_exempt_excepted_workflow_and_strict_sod(client, db_session, isolated_uploads, monkeypatch):
    op = _create_user(db_session, "op_d16", "LOGISTICS_OPERATOR")
    admin_creator = _create_user(db_session, "admin_creator", "ADMIN")
    mgr_approver = _create_user(db_session, "mgr_approver", "OPERATIONS_MANAGER")
    imp = _seed_import_file(db_session, "IMP-D16-SOD", estimated_cost=1200.0)

    # Classify as SUBJECT first
    r_subj = client.post(
        f"/api/v1/bank-form4/classification/{imp.import_file_id}",
        headers=_headers(op),
        json={"classification": "SUBJECT"},
    )
    assert r_subj.status_code == 200
    assert r_subj.json()["form4_classification"] == "SUBJECT"
    assert r_subj.json()["clearance_gate_satisfied"] is False  # no Form 4 yet

    # Admin creates EXEMPT claim -> still cannot self-approve (NO admin bypass!)
    r_ex = client.post(
        f"/api/v1/bank-form4/classification/{imp.import_file_id}",
        headers=_headers(admin_creator),
        json={
            "classification": "EXEMPT",
            "rule_code": "FREE_SAMPLES_PROMO",
            "reason": "Free promotional sample shipment",
        },
    )
    assert r_ex.status_code == 200
    ex_id = r_ex.json()["active_exemption"]["exemption_id"]
    assert r_ex.json()["active_exemption"]["status"] == "PENDING"

    # Bad upload type & bad magic bytes rejected
    r_bad_ext = client.post(
        f"/api/v1/bank-form4/exemptions/{ex_id}/attachment",
        headers=_headers(op),
        files={"file": ("bad.exe", io.BytesIO(b"MZ\x90\x00"), "application/octet-stream")},
    )
    assert r_bad_ext.status_code == 415
    assert r_bad_ext.json()["detail"]["code"] == "FORM4_D16_ATTACHMENT_INVALID_TYPE"

    r_bad_magic = client.post(
        f"/api/v1/bank-form4/exemptions/{ex_id}/attachment",
        headers=_headers(op),
        files={"file": ("fake.pdf", io.BytesIO(b"NOT_A_PDF"), "application/pdf")},
    )
    assert r_bad_magic.status_code == 415

    # Oversized upload rejected
    import modules.bank_form4.router as bf4_router
    monkeypatch.setattr(bf4_router, "DEFAULT_MAX_UPLOAD_BYTES", 10)
    r_big = client.post(
        f"/api/v1/bank-form4/exemptions/{ex_id}/attachment",
        headers=_headers(op),
        files={"file": ("big.pdf", io.BytesIO(PDF_BYTES), "application/pdf")},
    )
    assert r_big.status_code == 413
    monkeypatch.setattr(bf4_router, "DEFAULT_MAX_UPLOAD_BYTES", 20 * 1024 * 1024)

    # Approve without attachment fails 422 for EXEMPT
    r_no_doc = client.post(
        f"/api/v1/bank-form4/exemptions/{ex_id}/approve",
        headers=_headers(mgr_approver),
        json={},
    )
    assert r_no_doc.status_code == 422
    assert r_no_doc.json()["detail"]["code"] == "FORM4_D16_ATTACHMENT_REQUIRED"

    # Operator uploads first PDF, then manager uploads second PDF (prior file retained on disk!)
    r_up1 = _upload_pdf(client, ex_id, _headers(mgr_approver), filename="first_proof.pdf")
    assert r_up1.status_code == 200
    first_path = isolated_uploads / r_up1.json()["attachment_path"]
    assert first_path.is_file()

    # Approve -> prior attachment uploader (mgr_approver) STILL blocked even after a second upload by someone else!
    third_uploader = _create_user(db_session, "uploader_c", "LOGISTICS_OPERATOR")
    r_up2 = _upload_pdf(client, ex_id, _headers(third_uploader), filename="second_proof.pdf")
    assert r_up2.status_code == 200
    second_path = isolated_uploads / r_up2.json()["attachment_path"]
    assert second_path.is_file()
    assert first_path.is_file()  # retained for auditability

    # LOGISTICS_OPERATOR cannot approve / reject / revoke (403, even for non-existent id -> 403 before 404!)
    assert client.post(f"/api/v1/bank-form4/exemptions/{ex_id}/approve", headers=_headers(op), json={}).status_code == 403
    assert client.post("/api/v1/bank-form4/exemptions/999999/approve", headers=_headers(op), json={}).status_code == 403
    assert client.post(
        f"/api/v1/bank-form4/exemptions/{ex_id}/reject",
        headers=_headers(op),
        json={"reason": "Operator cannot reject"},
    ).status_code == 403

    # Admin creator cannot approve their own claim (strict SoD, no admin bypass!)
    r_sod_creator = client.post(
        f"/api/v1/bank-form4/exemptions/{ex_id}/approve",
        headers=_headers(admin_creator),
        json={},
    )
    assert r_sod_creator.status_code == 403
    assert r_sod_creator.json()["detail"]["code"] == "FORM4_D16_SOD_VIOLATION"

    # Prior uploader (mgr_approver) cannot approve even though uploader_c uploaded the latest attachment (MEDIUM #3)!
    r_sod_uploader = client.post(
        f"/api/v1/bank-form4/exemptions/{ex_id}/approve",
        headers=_headers(mgr_approver),
        json={},
    )
    assert r_sod_uploader.status_code == 403
    assert r_sod_uploader.json()["detail"]["code"] == "FORM4_D16_SOD_VIOLATION"

    # Fresh independent MANAGER approves!
    independent_mgr = _create_user(db_session, "gm_independent", "GENERAL_MANAGER")
    r_ok = client.post(
        f"/api/v1/bank-form4/exemptions/{ex_id}/approve",
        headers=_headers(independent_mgr),
        json={"reason": "Verified sample exemption documents"},
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["status"] == "APPROVED"
    assert r_ok.json()["approved_by"] == "gm_independent"

    # Audit log recorded post-commit
    assert db_session.query(AuditLog).filter_by(
        entity_type="ImportFileForm4Exemption",
        entity_id=ex_id,
        action="APPROVE",
    ).count() == 1

    # Revoke works for manager, operator blocked
    assert client.post(
        f"/api/v1/bank-form4/exemptions/{ex_id}/revoke",
        headers=_headers(op),
        json={"reason": "Operator cannot revoke"},
    ).status_code == 403
    r_rev = client.post(
        f"/api/v1/bank-form4/exemptions/{ex_id}/revoke",
        headers=_headers(independent_mgr),
        json={"reason": "Sample turned out to be commercial goods"},
    )
    assert r_rev.status_code == 200
    assert r_rev.json()["status"] == "REVOKED"

    # EXCEPTED workflow (no rule_code, attachment optional)
    r_exc = client.post(
        f"/api/v1/bank-form4/classification/{imp.import_file_id}",
        headers=_headers(op),
        json={"classification": "EXCEPTED", "reason": "Urgent executive override exception"},
    )
    assert r_exc.status_code == 200
    exc_id = r_exc.json()["active_exemption"]["exemption_id"]
    r_exc_ok = client.post(
        f"/api/v1/bank-form4/exemptions/{exc_id}/approve",
        headers=_headers(independent_mgr),
        json={},
    )
    assert r_exc_ok.status_code == 200
    assert r_exc_ok.json()["status"] == "APPROVED"


# ── 3. Rule Validations (2K non-split, 25K/6M rolling cap, Damaged Replacement) ─

def test_under_2000_and_non_split_rule(client, db_session):
    op = _create_user(db_session, "op_2k", "LOGISTICS_OPERATOR")
    comp, sup = _seed_company_supplier(db_session, "2K")
    big_imp = _seed_import_file(db_session, "IMP-2K-BIG", company=comp, supplier=sup, estimated_cost=2500.0)

    r_big = client.post(
        f"/api/v1/bank-form4/classification/{big_imp.import_file_id}",
        headers=_headers(op),
        json={"classification": "EXEMPT", "rule_code": "UNDER_2000_USD_NON_SPLIT", "reason": "Attempt over limit"},
    )
    assert r_big.status_code == 422
    assert r_big.json()["detail"]["code"] == "FORM4_D16_UNDER_2000_EXCEEDED"

    # Split shipments: parent 1200 + child 1100 = 2300 > 2000 -> rejected!
    parent = _seed_import_file(db_session, "IMP-2K-P", company=comp, supplier=sup, estimated_cost=1200.0)
    child = _seed_import_file(
        db_session,
        "IMP-2K-C",
        company=comp,
        supplier=sup,
        estimated_cost=1100.0,
        parent_import_file_id=parent.import_file_id,
    )
    r_split = client.post(
        f"/api/v1/bank-form4/classification/{child.import_file_id}",
        headers=_headers(op),
        json={"classification": "EXEMPT", "rule_code": "UNDER_2000_USD_NON_SPLIT", "reason": "Split attempt"},
    )
    assert r_split.status_code == 422
    assert r_split.json()["detail"]["code"] == "FORM4_D16_SPLIT_LIMIT_EXCEEDED"

    # Valid <= 2000 non-split shipment passes
    ok_imp = _seed_import_file(db_session, "IMP-2K-OK", company=comp, supplier=sup, estimated_cost=1950.0)
    r_ok = client.post(
        f"/api/v1/bank-form4/classification/{ok_imp.import_file_id}",
        headers=_headers(op),
        json={"classification": "EXEMPT", "rule_code": "UNDER_2000_USD_NON_SPLIT", "reason": "Small valid shipment"},
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["active_exemption"]["amount_usd_snapshot"] == 1950.0


def test_private_use_25k_rolling_6m_cap(client, db_session):
    op = _create_user(db_session, "op_25k", "LOGISTICS_OPERATOR")
    mgr = _create_user(db_session, "mgr_25k", "GENERAL_MANAGER")
    comp, sup = _seed_company_supplier(db_session, "25K")
    other_comp, other_sup = _seed_company_supplier(db_session, "OTHER")

    # Approved 18,000 USD inside 6m window
    f1 = _seed_import_file(db_session, "IMP-25K-1", company=comp, supplier=sup, estimated_cost=18000.0)
    r1 = client.post(
        f"/api/v1/bank-form4/classification/{f1.import_file_id}",
        headers=_headers(op),
        json={"classification": "EXEMPT", "rule_code": "PRIVATE_USE_25K_6M", "reason": "Private use batch 1"},
    )
    assert r1.status_code == 200
    ex1 = r1.json()["active_exemption"]["exemption_id"]
    assert _upload_pdf(client, ex1, _headers(op)).status_code == 200
    assert client.post(f"/api/v1/bank-form4/exemptions/{ex1}/approve", headers=_headers(mgr), json={}).status_code == 200

    # Old approved 15,000 USD outside 6m window (should NOT count)
    f_old = _seed_import_file(db_session, "IMP-25K-OLD", company=comp, supplier=sup, estimated_cost=15000.0)
    db_session.add(
        ImportFileForm4Exemption(
            exemption_code="F4E-OLD-0001",
            import_file_id=f_old.import_file_id,
            classification="EXEMPT",
            rule_code="PRIVATE_USE_25K_6M",
            amount_usd_snapshot=15000.0,
            reason="Older than 6 months",
            status="APPROVED",
            approved_by="mgr_25k",
            approved_role="MANAGER",
            approved_at=datetime.now(timezone.utc) - timedelta(days=220),
            is_active=True,
            version=1,
            created_by="op_25k",
            updated_by="mgr_25k",
        )
    )
    # Different company approved 20,000 USD (should NOT count)
    f_other = _seed_import_file(db_session, "IMP-25K-OTH", company=other_comp, supplier=other_sup, estimated_cost=20000.0)
    db_session.add(
        ImportFileForm4Exemption(
            exemption_code="F4E-OTH-0001",
            import_file_id=f_other.import_file_id,
            classification="EXEMPT",
            rule_code="PRIVATE_USE_25K_6M",
            amount_usd_snapshot=20000.0,
            reason="Other company",
            status="APPROVED",
            approved_by="mgr_25k",
            approved_role="MANAGER",
            approved_at=datetime.now(timezone.utc) - timedelta(days=10),
            is_active=True,
            version=1,
            created_by="op_25k",
            updated_by="mgr_25k",
        )
    )
    db_session.commit()

    # 18,000 + 8,000 = 26,000 > 25,000 -> rejected!
    f2_bad = _seed_import_file(db_session, "IMP-25K-2B", company=comp, supplier=sup, estimated_cost=8000.0)
    r2_bad = client.post(
        f"/api/v1/bank-form4/classification/{f2_bad.import_file_id}",
        headers=_headers(op),
        json={"classification": "EXEMPT", "rule_code": "PRIVATE_USE_25K_6M", "reason": "Exceeds 6m cap"},
    )
    assert r2_bad.status_code == 422
    assert r2_bad.json()["detail"]["code"] == "FORM4_D16_PRIVATE_USE_CAP_EXCEEDED"

    # 18,000 + 7,000 = 25,000 <= 25,000 -> allowed!
    f2_ok = _seed_import_file(db_session, "IMP-25K-2OK", company=comp, supplier=sup, estimated_cost=7000.0)
    r2_ok = client.post(
        f"/api/v1/bank-form4/classification/{f2_ok.import_file_id}",
        headers=_headers(op),
        json={"classification": "EXEMPT", "rule_code": "PRIVATE_USE_25K_6M", "reason": "Exactly at cap"},
    )
    assert r2_ok.status_code == 200
    assert r2_ok.json()["active_exemption"]["rolling_window_usd_snapshot"] == 25000.0


def test_damaged_replacement_requires_valid_original_shipment(client, db_session):
    op = _create_user(db_session, "op_dmg", "LOGISTICS_OPERATOR")
    comp, sup = _seed_company_supplier(db_session, "DMG")
    orig = _seed_import_file(db_session, "IMP-DMG-ORIG", company=comp, supplier=sup)
    repl = _seed_import_file(db_session, "IMP-DMG-REPL", company=comp, supplier=sup)

    # Missing original_import_file_id
    r_missing = client.post(
        f"/api/v1/bank-form4/classification/{repl.import_file_id}",
        headers=_headers(op),
        json={"classification": "EXEMPT", "rule_code": "DAMAGED_REPLACEMENT", "reason": "Damaged goods replacement"},
    )
    assert r_missing.status_code == 422
    assert r_missing.json()["detail"]["code"] == "FORM4_D16_ORIGINAL_SHIPMENT_REQUIRED"

    # Self reference rejected
    r_self = client.post(
        f"/api/v1/bank-form4/classification/{repl.import_file_id}",
        headers=_headers(op),
        json={
            "classification": "EXEMPT",
            "rule_code": "DAMAGED_REPLACEMENT",
            "reason": "Damaged goods self link",
            "original_import_file_id": repl.import_file_id,
        },
    )
    assert r_self.status_code == 422

    # Valid original shipment succeeds
    r_ok = client.post(
        f"/api/v1/bank-form4/classification/{repl.import_file_id}",
        headers=_headers(op),
        json={
            "classification": "EXEMPT",
            "rule_code": "DAMAGED_REPLACEMENT",
            "reason": "Damaged replacement linked to original shipment",
            "original_import_file_id": orig.import_file_id,
        },
    )
    assert r_ok.status_code == 200
    assert r_ok.json()["active_exemption"]["original_import_file_id"] == orig.import_file_id


# ── 4. Non-blocking FOC Warning ─────────────────────────────────────────────

def test_foc_warning_triggers_idempotently_without_blocking(client, db_session):
    viewer = _create_user(db_session, "aud_foc", "AUDITOR_VIEWER")
    comp, sup = _seed_company_supplier(db_session, "FOC")

    # Case A: is_free_of_charge line + zero total invoice without phrase
    f_foc = _seed_import_file(db_session, "IMP-FOC-A", company=comp, supplier=sup)
    inv_a = SupplierInvoice(
        supplier_id=sup.supplier_id,
        import_file_id=f_foc.import_file_id,
        invoice_role="COMMERCIAL",
        invoice_number="INV-FOC-A",
        normalized_invoice_number="invfoca",
        currency_code="USD",
        computed_total_fx=Decimal("0.00"),
        approval_status="APPROVED",
        is_active=True,
    )
    db_session.add(inv_a)
    db_session.flush()
    db_session.add(
        SupplierInvoiceLine(
            invoice_id=inv_a.invoice_id,
            line_no=1,
            line_kind="FREE_OF_CHARGE",
            quantity=Decimal("10"),
            uom_code="PCS",
            is_free_of_charge=True,
            description_en="Demo sample units",
        )
    )
    db_session.commit()

    # GET /foc-check is strictly read-only for AUDITOR_VIEWER -> NO DB notification created!
    r1 = client.get(f"/api/v1/bank-form4/foc-check/{f_foc.import_file_id}", headers=_headers(viewer))
    assert r1.status_code == 200
    d1 = r1.json()
    assert d1["warning_triggered"] is True
    assert d1["has_foc_lines"] is True
    assert d1["has_zero_value_invoice"] is True
    assert d1["missing_customs_value_phrase"] is True
    assert d1["blocking"] is False
    assert d1["notification_created"] is False
    assert d1["notification_id"] is None
    assert db_session.query(SystemNotification).filter_by(
        msg_code="FORM4_FOC_WARNING", entity_id=f_foc.import_file_id
    ).count() == 0

    # POST /classification emits the persistent idempotent FORM4_FOC_WARNING notification
    op = _create_user(db_session, "op_foc_emit", "LOGISTICS_OPERATOR")
    assert client.post(
        f"/api/v1/bank-form4/classification/{f_foc.import_file_id}",
        headers=_headers(op),
        json={"classification": "SUBJECT"},
    ).status_code == 200
    assert db_session.query(SystemNotification).filter_by(
        msg_code="FORM4_FOC_WARNING", entity_id=f_foc.import_file_id
    ).count() == 1

    # Re-classifying again stays idempotent (still 1 notification)
    assert client.post(
        f"/api/v1/bank-form4/classification/{f_foc.import_file_id}",
        headers=_headers(op),
        json={"classification": "SUBJECT"},
    ).status_code == 200
    assert db_session.query(SystemNotification).filter_by(
        msg_code="FORM4_FOC_WARNING", entity_id=f_foc.import_file_id
    ).count() == 1

    # Subsequent read-only GET reports the existing notification_id
    r2 = client.get(f"/api/v1/bank-form4/foc-check/{f_foc.import_file_id}", headers=_headers(viewer))
    assert r2.status_code == 200
    assert r2.json()["notification_created"] is False
    assert r2.json()["notification_id"] is not None

    # Case B: phrase present on notes
    f_phrase = _seed_import_file(
        db_session,
        "IMP-FOC-B",
        company=comp,
        supplier=sup,
        notes="Free of Charge - Value for Customs Purposes Only",
    )
    r3 = client.get(f"/api/v1/bank-form4/foc-check/{f_phrase.import_file_id}", headers=_headers(viewer))
    assert r3.status_code == 200
    assert r3.json()["warning_triggered"] is True
    assert r3.json()["has_customs_value_phrase"] is True
    assert r3.json()["missing_customs_value_phrase"] is False
    assert r3.json()["blocking"] is False


# ── 5. Clearance & Declaration-46 Gate ──────────────────────────────────────

def test_declaration_46_and_bank_link_gate(client, db_session):
    op = _create_user(db_session, "op_gate", "LOGISTICS_OPERATOR")
    mgr = _create_user(db_session, "mgr_gate", "GENERAL_MANAGER")
    comp, sup = _seed_company_supplier(db_session, "GATE")

    # Legacy file (enforced=False) MUST stay unblocked!
    legacy = _seed_import_file(db_session, "IMP-GATE-LEG", company=comp, supplier=sup, enforced=False)
    declaration_46_service.register_customs_declaration_46_service(
        db_session, _decl46_payload(legacy.import_file_id, "DEC-LEG-001"), user="op_gate"
    )
    # Also ensure service.py entry point stays unblocked for legacy
    legacy2 = _seed_import_file(db_session, "IMP-GATE-LEG2", company=comp, supplier=sup, enforced=False)
    cc_service.register_customs_declaration_46_service(
        db_session, _decl46_payload(legacy2.import_file_id, "DEC-LEG-002"), user="op_gate"
    )

    # Enforced unclassified -> blocked with FORM4_D16_CLASSIFICATION_REQUIRED
    enf = _seed_import_file(db_session, "IMP-GATE-ENF", company=comp, supplier=sup, enforced=True, estimated_cost=1000.0)
    with pytest.raises(Exception) as exc1:
        declaration_46_service.register_customs_declaration_46_service(
            db_session, _decl46_payload(enf.import_file_id, "DEC-ENF-001"), user="op_gate"
        )
    assert exc1.value.status_code == 422
    assert exc1.value.detail["code"] == "FORM4_D16_CLASSIFICATION_REQUIRED"

    # Also reported in _evaluate_bank_link_preconditions with Arabic message_ar
    reasons = cc_service._evaluate_bank_link_preconditions(db_session, enf)
    d16_reasons = [r for r in reasons if r["condition"] == "FORM4_D16_CLASSIFICATION_REQUIRED"]
    assert d16_reasons
    assert any("\u0600" <= ch <= "\u06ff" for ch in d16_reasons[0]["message_ar"])

    # SUBJECT without Form 4 -> blocked with FORM4_D16_FORM4_REQUIRED
    client.post(
        f"/api/v1/bank-form4/classification/{enf.import_file_id}",
        headers=_headers(op),
        json={"classification": "SUBJECT"},
    )
    db_session.refresh(enf)
    with pytest.raises(Exception) as exc2:
        cc_service.register_customs_declaration_46_service(
            db_session, _decl46_payload(enf.import_file_id, "DEC-ENF-002"), user="op_gate"
        )
    assert exc2.value.status_code == 422
    assert exc2.value.detail["code"] == "FORM4_D16_FORM4_REQUIRED"

    # SUBJECT with BankForm4Record.form4_number -> allowed!
    db_session.add(
        BankForm4Record(
            import_file_id=enf.import_file_id,
            import_file_code=enf.import_file_code,
            bank_name="CIB Egypt",
            fx_amount=1000.0,
            form4_number="F4-GATE-999",
            created_by="op_gate",
            updated_by="op_gate",
        )
    )
    db_session.commit()
    rec_subj = declaration_46_service.register_customs_declaration_46_service(
        db_session, _decl46_payload(enf.import_file_id, "DEC-ENF-OK1"), user="op_gate"
    )
    assert rec_subj.declaration_46_no == "DEC-ENF-OK1"

    # EXEMPT with PENDING exemption -> blocked with FORM4_D16_EXEMPTION_APPROVAL_REQUIRED
    enf_ex = _seed_import_file(db_session, "IMP-GATE-EX", company=comp, supplier=sup, enforced=True, estimated_cost=900.0)
    r_ex = client.post(
        f"/api/v1/bank-form4/classification/{enf_ex.import_file_id}",
        headers=_headers(op),
        json={"classification": "EXEMPT", "rule_code": "UNDER_2000_USD_NON_SPLIT", "reason": "Small shipment"},
    )
    ex_id = r_ex.json()["active_exemption"]["exemption_id"]
    with pytest.raises(Exception) as exc3:
        declaration_46_service.register_customs_declaration_46_service(
            db_session, _decl46_payload(enf_ex.import_file_id, "DEC-EX-FAIL"), user="op_gate"
        )
    assert exc3.value.status_code == 422
    assert exc3.value.detail["code"] == "FORM4_D16_EXEMPTION_APPROVAL_REQUIRED"

    # Approve exemption -> allowed!
    assert _upload_pdf(client, ex_id, _headers(op)).status_code == 200
    assert client.post(f"/api/v1/bank-form4/exemptions/{ex_id}/approve", headers=_headers(mgr), json={}).status_code == 200
    rec_ex = declaration_46_service.register_customs_declaration_46_service(
        db_session, _decl46_payload(enf_ex.import_file_id, "DEC-EX-OK"), user="op_gate"
    )
    assert rec_ex.declaration_46_no == "DEC-EX-OK"


# ── 6. Auditor Read-Only Enforcement ────────────────────────────────────────

def test_auditor_viewer_forbidden_on_all_write_routes(client, db_session):
    auditor = _create_user(db_session, "aud_d16", "AUDITOR_VIEWER")
    imp = _seed_import_file(db_session, "IMP-D16-AUD")
    hdr = _headers(auditor)

    assert client.get("/api/v1/bank-form4/exemption-rules", headers=hdr).status_code == 200
    assert client.get(f"/api/v1/bank-form4/classification/{imp.import_file_id}", headers=hdr).status_code == 200
    assert client.get(f"/api/v1/bank-form4/foc-check/{imp.import_file_id}", headers=hdr).status_code == 200

    assert client.post("/api/v1/bank-form4/exemption-rules", headers=hdr, json={
        "rule_code": "X", "name_ar": "سس", "name_en": "XX"
    }).status_code == 403
    assert client.put("/api/v1/bank-form4/exemption-rules/1", headers=hdr, json={"source_reference": "no"}).status_code == 403
    assert client.post(f"/api/v1/bank-form4/classification/{imp.import_file_id}", headers=hdr, json={"classification": "SUBJECT"}).status_code == 403
    assert client.post("/api/v1/bank-form4/exemptions/1/attachment", headers=hdr, files={"file": ("a.pdf", io.BytesIO(PDF_BYTES), "application/pdf")}).status_code == 403
    assert client.post("/api/v1/bank-form4/exemptions/1/approve", headers=hdr, json={}).status_code == 403
    assert client.post("/api/v1/bank-form4/exemptions/1/reject", headers=hdr, json={"reason": "blocked"}).status_code == 403
    assert client.post("/api/v1/bank-form4/exemptions/1/revoke", headers=hdr, json={"reason": "blocked"}).status_code == 403


    # ── 8. Targeted Review Regression Tests (HIGH #1, #2; MEDIUM #4, #6) ─────

def _seed_fx_rate(db, code: str, commercial_rate: float) -> None:
    cur = db.query(Currency).filter_by(currency_code=code).first()
    if cur is None:
        cur = Currency(
            currency_code=code,
            currency_name=code,
            currency_symbol=code,
            is_base_currency=(code == "EGP"),
            is_active=True,
        )
        db.add(cur)
        db.flush()
    db.add(
        ExchangeRate(
            currency_id=cur.currency_id,
            commercial_rate=Decimal(str(commercial_rate)),
            customs_rate=Decimal(str(commercial_rate)),
            effective_date=datetime.now(timezone.utc).date(),
            is_active=True,
        )
    )
    db.commit()


def test_review_high1_authoritative_amount_cannot_be_bypassed_and_rechecked_on_approve(client, db_session):
    op = _create_user(db_session, "op_h1", "LOGISTICS_OPERATOR")
    mgr = _create_user(db_session, "mgr_h1", "GENERAL_MANAGER")
    comp, sup = _seed_company_supplier(db_session, "H1")

    # Authoritative $50k file: client sends amount_usd=1000 -> MUST be rejected!
    f_big = _seed_import_file(db_session, "IMP-H1-BIG", company=comp, supplier=sup, estimated_cost=50000.0)
    r_bypass = client.post(
        f"/api/v1/bank-form4/classification/{f_big.import_file_id}",
        headers=_headers(op),
        json={
            "classification": "EXEMPT",
            "rule_code": "UNDER_2000_USD_NON_SPLIT",
            "reason": "Client understating value",
            "amount_usd": 1000.0,
        },
    )
    assert r_bypass.status_code == 422
    assert r_bypass.json()["detail"]["code"] == "FORM4_D16_UNDER_2000_EXCEEDED"

    # File created at $1,500, then estimated_cost raised to $5,000 before approval -> approve MUST reject!
    f_raise = _seed_import_file(db_session, "IMP-H1-RAISE", company=comp, supplier=sup, estimated_cost=1500.0)
    r_ok = client.post(
        f"/api/v1/bank-form4/classification/{f_raise.import_file_id}",
        headers=_headers(op),
        json={"classification": "EXEMPT", "rule_code": "UNDER_2000_USD_NON_SPLIT", "reason": "Originally small"},
    )
    assert r_ok.status_code == 200
    ex_id = r_ok.json()["active_exemption"]["exemption_id"]
    assert _upload_pdf(client, ex_id, _headers(op)).status_code == 200

    f_raise.estimated_cost = 5000.0
    db_session.commit()

    r_app = client.post(f"/api/v1/bank-form4/exemptions/{ex_id}/approve", headers=_headers(mgr), json={})
    assert r_app.status_code == 422
    assert r_app.json()["detail"]["code"] == "FORM4_D16_UNDER_2000_EXCEEDED"


def test_review_high2_non_usd_currency_converted_and_missing_fx_fails_closed(client, db_session):
    op = _create_user(db_session, "op_h2", "LOGISTICS_OPERATOR")
    comp, sup = _seed_company_supplier(db_session, "H2")
    imp = _seed_import_file(db_session, "IMP-H2-EUR", company=comp, supplier=sup)

    # USD $1,500 PROFORMA + EUR €50,000 FINAL
    db_session.add(
        SupplierInvoice(
            supplier_id=sup.supplier_id,
            import_file_id=imp.import_file_id,
            invoice_role="PROFORMA",
            invoice_number="PI-H2-1",
            normalized_invoice_number="pih21",
            currency_code="USD",
            computed_total_fx=Decimal("1500.00"),
            approval_status="APPROVED",
            is_active=True,
        )
    )
    db_session.add(
        SupplierInvoice(
            supplier_id=sup.supplier_id,
            import_file_id=imp.import_file_id,
            invoice_role="FINAL",
            invoice_number="FI-H2-1",
            normalized_invoice_number="fih21",
            currency_code="EUR",
            computed_total_fx=Decimal("50000.00"),
            approval_status="APPROVED",
            is_active=True,
        )
    )
    db_session.commit()

    # Missing EUR/USD FX rate -> fails closed with 422!
    r_nofx = client.post(
        f"/api/v1/bank-form4/classification/{imp.import_file_id}",
        headers=_headers(op),
        json={"classification": "EXEMPT", "rule_code": "UNDER_2000_USD_NON_SPLIT", "reason": "No FX seeded"},
    )
    assert r_nofx.status_code == 422

    # Seed USD=50 EGP and EUR=55 EGP -> EUR 50,000 = $55,000 USD -> rejected!
    _seed_fx_rate(db_session, "USD", 50.0)
    _seed_fx_rate(db_session, "EUR", 55.0)
    r_eur = client.post(
        f"/api/v1/bank-form4/classification/{imp.import_file_id}",
        headers=_headers(op),
        json={"classification": "EXEMPT", "rule_code": "UNDER_2000_USD_NON_SPLIT", "reason": "EUR final over limit"},
    )
    assert r_eur.status_code == 422
    assert r_eur.json()["detail"]["code"] == "FORM4_D16_UNDER_2000_EXCEEDED"
    assert r_eur.json()["detail"]["params"]["amount"] == 55000.0


def test_review_medium4_reclassification_supersedes_pending_and_revokes_approved(client, db_session):
    op = _create_user(db_session, "op_m4", "LOGISTICS_OPERATOR")
    mgr = _create_user(db_session, "mgr_m4", "GENERAL_MANAGER")
    comp, sup = _seed_company_supplier(db_session, "M4")

    # Approve a $20,000 PRIVATE_USE_25K_6M exemption on f1
    f1 = _seed_import_file(db_session, "IMP-M4-1", company=comp, supplier=sup, estimated_cost=20000.0)
    r1 = client.post(
        f"/api/v1/bank-form4/classification/{f1.import_file_id}",
        headers=_headers(op),
        json={"classification": "EXEMPT", "rule_code": "PRIVATE_USE_25K_6M", "reason": "First private use"},
    )
    ex1 = r1.json()["active_exemption"]["exemption_id"]
    assert _upload_pdf(client, ex1, _headers(op)).status_code == 200
    assert client.post(f"/api/v1/bank-form4/exemptions/{ex1}/approve", headers=_headers(mgr), json={}).status_code == 200

    # Operator trying to re-classify away from APPROVED -> 403!
    r_deny = client.post(
        f"/api/v1/bank-form4/classification/{f1.import_file_id}",
        headers=_headers(op),
        json={"classification": "SUBJECT"},
    )
    assert r_deny.status_code == 403

    # Manager re-classifies f1 to SUBJECT -> revokes/deactivates ex1 and frees the $20k cap!
    r_re = client.post(
        f"/api/v1/bank-form4/classification/{f1.import_file_id}",
        headers=_headers(mgr),
        json={"classification": "SUBJECT", "reason": "Converted to Form 4 subject"},
    )
    assert r_re.status_code == 200
    revoked_row = db_session.query(ImportFileForm4Exemption).filter_by(exemption_id=ex1).one()
    assert revoked_row.status == "REVOKED"
    assert revoked_row.is_active is False

    # Now f2 with $10,000 passes (previously 20k + 10k > 25k would fail!)
    f2 = _seed_import_file(db_session, "IMP-M4-2", company=comp, supplier=sup, estimated_cost=10000.0)
    r2 = client.post(
        f"/api/v1/bank-form4/classification/{f2.import_file_id}",
        headers=_headers(op),
        json={"classification": "EXEMPT", "rule_code": "PRIVATE_USE_25K_6M", "reason": "Now within cap"},
    )
    assert r2.status_code == 200
    assert r2.json()["active_exemption"]["rolling_window_usd_snapshot"] == 10000.0

    # Re-classifying f2 with PENDING exemption supersedes it
    pending_id = r2.json()["active_exemption"]["exemption_id"]
    assert client.post(
        f"/api/v1/bank-form4/classification/{f2.import_file_id}",
        headers=_headers(op),
        json={"classification": "SUBJECT"},
    ).status_code == 200
    pend_row = db_session.query(ImportFileForm4Exemption).filter_by(exemption_id=pending_id).one()
    assert pend_row.status == "REVOKED"
    assert pend_row.is_active is False


def test_review_medium6_three_level_split_and_whitespace_form4_rejected(client, db_session):
    op = _create_user(db_session, "op_m6", "LOGISTICS_OPERATOR")
    comp, sup = _seed_company_supplier(db_session, "M6")

    # 3-level chain: gp (800) -> parent (800) -> child (800) = 2400 > 2000
    gp = _seed_import_file(db_session, "IMP-M6-GP", company=comp, supplier=sup, estimated_cost=800.0)
    parent = _seed_import_file(
        db_session, "IMP-M6-P", company=comp, supplier=sup, estimated_cost=800.0, parent_import_file_id=gp.import_file_id
    )
    child = _seed_import_file(
        db_session, "IMP-M6-C", company=comp, supplier=sup, estimated_cost=800.0, parent_import_file_id=parent.import_file_id
    )
    r_split = client.post(
        f"/api/v1/bank-form4/classification/{child.import_file_id}",
        headers=_headers(op),
        json={"classification": "EXEMPT", "rule_code": "UNDER_2000_USD_NON_SPLIT", "reason": "3-level split"},
    )
    assert r_split.status_code == 422
    assert r_split.json()["detail"]["code"] == "FORM4_D16_SPLIT_LIMIT_EXCEEDED"
    assert r_split.json()["detail"]["params"]["combined_amount"] == 2400.0

    # Whitespace-only form4_number MUST be rejected by gate
    ws_file = _seed_import_file(db_session, "IMP-M6-WS", company=comp, supplier=sup, enforced=True)
    client.post(
        f"/api/v1/bank-form4/classification/{ws_file.import_file_id}",
        headers=_headers(op),
        json={"classification": "SUBJECT"},
    )
    db_session.add(
        BankForm4Record(
            import_file_id=ws_file.import_file_id,
            import_file_code=ws_file.import_file_code,
            bank_name="CIB Egypt",
            fx_amount=1000.0,
            form4_number="   ",
            created_by="op_m6",
            updated_by="op_m6",
        )
    )
    db_session.commit()
    with pytest.raises(Exception) as exc:
        declaration_46_service.register_customs_declaration_46_service(
            db_session, _decl46_payload(ws_file.import_file_id, "DEC-WS-001"), user="op_m6"
        )
    assert exc.value.status_code == 422
    assert exc.value.detail["code"] == "FORM4_D16_FORM4_REQUIRED"


# ── 7. Alembic Roundtrip ────────────────────────────────────────────────────

def test_alembic_roundtrip_d16(tmp_path):
    db_file = tmp_path / "d16_mig.db"
    cfg = Config(str(REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "alembic"))
    cfg.attributes["url"] = f"sqlite:///{db_file.as_posix()}"
    cfg.attributes["configure_logger"] = False

    # Seed full schema at HEAD via SQLAlchemy metadata, stamp at NEW_REVISION, downgrade to PREV_REVISION
    engine = create_engine(f"sqlite:///{db_file.as_posix()}")
    Base.metadata.create_all(bind=engine)
    engine.dispose()

    command.stamp(cfg, NEW_REVISION)
    command.downgrade(cfg, PREV_REVISION)

    # Insert a pre-existing import_files row to confirm preservation across upgrade/downgrade
    conn = sqlite3.connect(db_file)
    conn.execute(
        "INSERT INTO import_files (import_file_code, company_name, supplier_name, shipment_mode, incoterm_code, "
        "priority, shipment_category, is_customs_released, is_mock, is_simulated, estimated_cost, "
        "estimated_cost_currency, current_module, current_stage, next_action, status, owner, is_active, "
        "created_at, created_by, updated_at, updated_by, version, po_linkage_enforced, is_partial_shipment, "
        "is_uninsured, deemed_insurance_rate, deemed_insurance_amount_egp) "
        "VALUES ('IMP-PRE-D16', 'Co', 'Sup', 'SEA_FCL', 'FOB', 'High', 'New Purchase', 0, 0, 0, 100, 'USD', "
        "'M', 'S', 'N', 'Open', 'O', 1, '2026-01-01', 'sys', '2026-01-01', 'sys', 1, 0, 0, 0, 0.005, 0.0)"
    )
    conn.commit()
    conn.close()

    # Upgrade -> double upgrade idempotency
    command.upgrade(cfg, NEW_REVISION)
    command.upgrade(cfg, NEW_REVISION)

    conn = sqlite3.connect(db_file)
    conn.execute("PRAGMA foreign_keys = ON")

    # 13 rules seeded with TEMPORARY
    count, temp_count = conn.execute(
        "SELECT COUNT(*), SUM(CASE WHEN verification_status='TEMPORARY' THEN 1 ELSE 0 END) FROM form4_exemption_rules"
    ).fetchone()
    assert count == 13 and temp_count == 13

    # Pre-existing row preserved with enforced=0
    row = conn.execute(
        "SELECT import_file_code, form4_classification_enforced FROM import_files WHERE import_file_code='IMP-PRE-D16'"
    ).fetchone()
    assert row == ("IMP-PRE-D16", 0)

    # DB CHECK on import_files.form4_classification
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute("UPDATE import_files SET form4_classification='BAD' WHERE import_file_code='IMP-PRE-D16'")

    # Insert second file to verify ON DELETE SET NULL on original_import_file_id + SoD CHECK
    conn.execute(
        "INSERT INTO import_files (import_file_code, company_name, supplier_name, shipment_mode, incoterm_code, "
        "priority, shipment_category, is_customs_released, is_mock, is_simulated, estimated_cost, "
        "estimated_cost_currency, current_module, current_stage, next_action, status, owner, is_active, "
        "created_at, created_by, updated_at, updated_by, version, po_linkage_enforced, is_partial_shipment, "
        "is_uninsured, deemed_insurance_rate, deemed_insurance_amount_egp, form4_classification_enforced) "
        "VALUES ('IMP-ORIG-D16', 'Co', 'Sup', 'SEA_FCL', 'FOB', 'High', 'New Purchase', 0, 0, 0, 100, 'USD', "
        "'M', 'S', 'N', 'Open', 'O', 1, '2026-01-01', 'sys', '2026-01-01', 'sys', 1, 0, 0, 0, 0.005, 0.0, 0)"
    )
    pre_id = conn.execute("SELECT import_file_id FROM import_files WHERE import_file_code='IMP-PRE-D16'").fetchone()[0]
    orig_id = conn.execute("SELECT import_file_id FROM import_files WHERE import_file_code='IMP-ORIG-D16'").fetchone()[0]

    # DB SoD CHECK blocks self-approval
    with pytest.raises(sqlite3.IntegrityError):
        conn.execute(
            "INSERT INTO import_file_form4_exemptions (exemption_code, import_file_id, classification, reason, "
            "status, approved_by, is_active, version, created_at, created_by, updated_at, updated_by) "
            "VALUES ('F4E-SOD-1', ?, 'EXEMPT', 'test reason', 'APPROVED', 'alice', 1, 1, '2026-01-01', 'alice', '2026-01-01', 'alice')",
            (pre_id,),
        )

    # Valid row with original_import_file_id -> ON DELETE SET NULL when orig deleted
    conn.execute(
        "INSERT INTO import_file_form4_exemptions (exemption_code, import_file_id, classification, rule_code, "
        "original_import_file_id, reason, status, approved_by, is_active, version, created_at, created_by, updated_at, updated_by) "
        "VALUES ('F4E-FK-1', ?, 'EXEMPT', 'DAMAGED_REPLACEMENT', ?, 'replacement', 'APPROVED', 'bob', 1, 1, '2026-01-01', 'alice', '2026-01-01', 'bob')",
        (pre_id, orig_id),
    )
    conn.execute("DELETE FROM import_files WHERE import_file_id = ?", (orig_id,))
    assert conn.execute(
        "SELECT original_import_file_id FROM import_file_form4_exemptions WHERE exemption_code='F4E-FK-1'"
    ).fetchone()[0] is None
    conn.commit()
    conn.close()

    # Downgrade preserves import_files row, then re-upgrade succeeds
    command.downgrade(cfg, PREV_REVISION)
    conn = sqlite3.connect(db_file)
    assert conn.execute("SELECT COUNT(*) FROM import_files WHERE import_file_code='IMP-PRE-D16'").fetchone()[0] == 1
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "form4_exemption_rules" not in tables
    assert "import_file_form4_exemptions" not in tables
    conn.close()

    command.upgrade(cfg, NEW_REVISION)
    conn = sqlite3.connect(db_file)
    assert conn.execute("SELECT COUNT(*) FROM form4_exemption_rules").fetchone()[0] == 13
    conn.close()
