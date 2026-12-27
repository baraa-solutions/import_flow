"""Comprehensive tests for Batch 1 optional EGS tool (PR-1E):
Strictly non-blocking EGS code mappings, segment assembly, warnings,
exact 10-column XLSX export with formula-injection sanitization,
read-only preview, atomic apply, reusability lookup, RBAC, concurrency,
upload guards, and Alembic roundtrip migration.
"""

from __future__ import annotations

import io
from datetime import date
from pathlib import Path

import pytest
from alembic import command
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import sessionmaker

import database.models  # noqa: F401
import main
import modules.auth.permissions as auth_permissions
from database import migration_runner
from database.database import Base, get_db
from modules.audit_logs.model import AuditLog
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.security import create_access_token, hash_password
from modules.auth.seed_rbac import seed_rbac
from modules.egs_codes.model import EgsCodeMapping
from modules.egs_codes.validators import EGS_MAX_UPLOAD_BYTES, EGS_XLSX_HEADERS
from modules.import_companies.model import ImportCompany
from modules.import_files.model import ImportFile
from modules.notifications.model import SystemNotification
from modules.suppliers.model import Supplier
from modules.users.model import Role, User

STAGE4_REV = "b6c9d2e5f7a1"
EGS_REV = "c7d0e3f6a8b2"


def _make_xlsx_bytes(headers, rows) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.append(list(headers))
    for r in rows:
        ws.append(list(r))
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@pytest.fixture()
def env(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)
    db_file = tmp_path / "egs_codes_pr1e.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = SessionLocal()
    seed_rbac(db)
    invalidate_permission_cache()

    def _make_user(username: str, role_code: str) -> User:
        role = db.query(Role).filter(Role.role_code == role_code).one()
        u = User(
            username=username,
            email=f"{username}@sorour.test",
            full_name=username,
            hashed_password=hash_password("Pass123!"),
            role=role.role_code,
            role_id=role.role_id,
            is_active=True,
        )
        db.add(u)
        db.commit()
        db.refresh(u)
        return u

    admin = _make_user("egs_admin", "ADMIN")
    finance = _make_user("egs_finance", "FINANCE_OFFICER")
    gm = _make_user("egs_gm", "GENERAL_MANAGER")
    broker = _make_user("egs_broker", "CUSTOMS_BROKER")
    viewer = _make_user("egs_viewer", "AUDITOR_VIEWER")
    warehouse = _make_user("egs_warehouse", "WAREHOUSE_KEEPER")

    comp_full = ImportCompany(
        importer_name="Sorour Imports Co",
        entity_type="LOCAL_IMPORTER",
        address="Cairo",
        country="Egypt",
        registration_number="REG-EGS-1",
        vat_id="123456789",
        importer_id="IMP-EGS-1",
        email="egs1@sorour.test",
        phone="01000000001",
        is_active=True,
    )
    comp_no_vat = ImportCompany(
        importer_name="No VAT Importer",
        entity_type="LOCAL_IMPORTER",
        address="Alex",
        country="Egypt",
        registration_number="REG-EGS-2",
        vat_id=None,
        importer_id="IMP-EGS-2",
        email="egs2@sorour.test",
        phone="01000000002",
        is_active=True,
    )
    sup_short_reg = Supplier(
        supplier_code="SUP-EGS-1",
        company_name="Acme GmbH",
        supplier_type="MANUFACTURER",
        registration_type="DE",
        foreign_exporter_id="EXP9988",
        foreign_exporter_country="Germany",
        foreign_exporter_country_code="DE",
        address="Berlin",
        is_active=True,
    )
    sup_free_reg = Supplier(
        supplier_code="SUP-EGS-2",
        company_name="FreeText Ltd",
        supplier_type="TRADER",
        registration_type="FOREIGN_FACTORY",
        foreign_exporter_id="EXP7766",
        foreign_exporter_country="China",
        foreign_exporter_country_code="CN",
        address="Shanghai",
        is_active=True,
    )
    sup_blank_fields = Supplier(
        supplier_code="SUP-EGS-3",
        company_name="Blank Fields Co",
        supplier_type="MANUFACTURER",
        registration_type="   ",
        foreign_exporter_id="EXP5544",
        foreign_exporter_country="Italy",
        foreign_exporter_country_code="IT",
        address="Milan",
        is_active=True,
    )
    db.add_all([comp_full, comp_no_vat, sup_short_reg, sup_free_reg, sup_blank_fields])
    db.flush()

    imp = ImportFile(
        import_file_code="IMP-EGS-001",
        company_id=comp_full.company_id,
        company_name=comp_full.importer_name,
        supplier_id=sup_short_reg.supplier_id,
        supplier_name=sup_short_reg.company_name,
    )
    db.add(imp)
    db.commit()
    db.refresh(imp)

    def _override_get_db():
        s = SessionLocal()
        try:
            yield s
        finally:
            s.close()

    main.app.dependency_overrides[get_db] = _override_get_db
    client = TestClient(main.app)

    def _headers(user: User) -> dict[str, str]:
        token = create_access_token(
            {"sub": str(user.user_id), "role": user.role, "tv": user.token_version or 0}
        )
        return {"Authorization": f"Bearer {token}"}

    try:
        yield {
            "db": db,
            "SessionLocal": SessionLocal,
            "client": client,
            "headers": _headers,
            "admin": admin,
            "finance": finance,
            "gm": gm,
            "broker": broker,
            "viewer": viewer,
            "warehouse": warehouse,
            "comp_full": comp_full,
            "comp_no_vat": comp_no_vat,
            "sup_short_reg": sup_short_reg,
            "sup_free_reg": sup_free_reg,
            "sup_blank_fields": sup_blank_fields,
            "imp": imp,
            "db_file": db_file,
        }
    finally:
        main.app.dependency_overrides.clear()
        db.close()
        engine.dispose()
        invalidate_permission_cache()


def test_exact_template_assembly_and_missing_segments_never_guessed(env):
    c = env["client"]
    h = env["headers"](env["admin"])

    # Full valid segments -> exact template EG-{tax_no}-{country}*{reg_type}*{exporter_reg}_{item_code}
    r1 = c.post(
        "/api/v1/egs-codes",
        headers=h,
        json={
            "import_company_id": env["comp_full"].company_id,
            "supplier_id": env["sup_short_reg"].supplier_id,
            "supplier_item_code": "SKU-001",
            "code_type": "EGS",
            "code_name": "Cotton Valve",
            "code_name_2_ar": "صمام قطني",
            "description": "Industrial cotton valve",
            "description_ar": "صمام قطني صناعي",
            "active_from": "2026-12-01",
            "active_to": "2027-12-01",
            "gpc_item_linked": "10000001",
            "egs_related_code": "REL-001",
            "last_import_file_id": env["imp"].import_file_id,
        },
    )
    assert r1.status_code == 201, r1.text
    d1 = r1.json()
    assert d1["generated_egs_code"] == "EG-123456789-DE*DE*EXP9988_SKU-001"
    assert d1["final_egs_code"] is None
    assert d1["validation_warnings_json"] == []

    # Missing vat_id & blank reg_type -> generated_egs_code MUST be None (never guessed!)
    r2 = c.post(
        "/api/v1/egs-codes",
        headers=h,
        json={
            "import_company_id": env["comp_no_vat"].company_id,
            "supplier_id": env["sup_blank_fields"].supplier_id,
            "supplier_item_code": "RAW-02",
        },
    )
    assert r2.status_code == 201, r2.text
    d2 = r2.json()
    assert d2["generated_egs_code"] is None
    codes2 = {w["code"] for w in d2["validation_warnings_json"]}
    assert "MISSING_SEGMENTS" in codes2

    # Pre-export summary reports exact missing segments and stays non-blocking
    summary = c.get("/api/v1/egs-codes/pre-export-summary", headers=h)
    assert summary.status_code == 200, summary.text
    sdata = summary.json()
    assert sdata["non_blocking"] is True
    assert sdata["total_rows"] == 2
    assert sdata["ready_rows"] == 1
    assert sdata["incomplete_rows"] == 1
    assert sdata["missing_segments"] == ["reg_type", "tax_no"]

    # Export XLSX still succeeds even with incomplete rows; ItemCode cell is blank (not guessed!)
    exp = c.get("/api/v1/egs-codes/export-xlsx", headers=h)
    assert exp.status_code == 200
    assert 'filename="EGS_Codes.xlsx"' in exp.headers.get("content-disposition", "")
    wb = load_workbook(io.BytesIO(exp.content))
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    assert list(rows[0]) == EGS_XLSX_HEADERS
    assert rows[1][1] == "EG-123456789-DE*DE*EXP9988_SKU-001"
    assert rows[2][1] in (None, "")

    # Zero critical notifications emitted
    assert env["db"].query(SystemNotification).filter_by(severity="CRITICAL").count() == 0


def test_non_blocking_warnings_whitespace_duplicate_format_arabic_and_reg_type(env):
    c = env["client"]
    h = env["headers"](env["admin"])

    # Raw whitespace preserved verbatim + Arabic fields without Arabic chars + unverified free-text reg_type
    r1 = c.post(
        "/api/v1/egs-codes",
        headers=h,
        json={
            "import_company_id": env["comp_full"].company_id,
            "supplier_id": env["sup_free_reg"].supplier_id,
            "supplier_item_code": "  AB-01  ",
            "code_name_2_ar": "English Only Name",
            "description_ar": "Still English",
        },
    )
    assert r1.status_code == 201, r1.text
    d1 = r1.json()
    # MUST NOT strip raw supplier_item_code!
    assert d1["supplier_item_code"] == "  AB-01  "
    assert d1["generated_egs_code"] == "EG-123456789-CN*FOREIGN_FACTORY*EXP7766_  AB-01  "
    w1 = {w["code"] for w in d1["validation_warnings_json"]}
    assert "ITEM_CODE_WHITESPACE" in w1
    assert "REG_TYPE_UNVERIFIED_FORMAT" in w1
    assert "ARABIC_FIELD_MISSING_ARABIC_CHARS" in w1

    # Double-space raw item code
    r_double = c.post(
        "/api/v1/egs-codes",
        headers=h,
        json={
            "import_company_id": env["comp_full"].company_id,
            "supplier_id": env["sup_free_reg"].supplier_id,
            "supplier_item_code": "AB  01",
        },
    )
    assert r_double.status_code == 201, r_double.text
    assert r_double.json()["supplier_item_code"] == "AB  01"

    # Lowercase variant of same normalized code
    r_lower = c.post(
        "/api/v1/egs-codes",
        headers=h,
        json={
            "import_company_id": env["comp_full"].company_id,
            "supplier_id": env["sup_free_reg"].supplier_id,
            "supplier_item_code": "ab-01",
        },
    )
    assert r_lower.status_code == 201, r_lower.text
    w_lower = {w["code"] for w in r_lower.json()["validation_warnings_json"]}
    assert "ITEM_CODE_DUPLICATE_FORMAT" in w_lower

    # Pre-export summary flags duplicate format across all 3 rows
    summary = c.get(
        "/api/v1/egs-codes/pre-export-summary",
        headers=h,
        params={
            "import_company_id": env["comp_full"].company_id,
            "supplier_id": env["sup_free_reg"].supplier_id,
        },
    )
    assert summary.status_code == 200
    assert summary.json()["warning_counts"]["ITEM_CODE_DUPLICATE_FORMAT"] == 3
    assert summary.json()["warning_counts"]["ITEM_CODE_WHITESPACE"] == 2
    assert summary.json()["warning_counts"]["REG_TYPE_UNVERIFIED_FORMAT"] == 3
    assert summary.json()["warning_counts"]["ARABIC_FIELD_MISSING_ARABIC_CHARS"] == 2


def test_xlsx_export_formula_injection_sanitization(env):
    c = env["client"]
    h = env["headers"](env["admin"])

    # Create with formula-prefixed values (including tab/CR and final_egs_code)
    res = c.post(
        "/api/v1/egs-codes",
        headers=h,
        json={
            "import_company_id": env["comp_full"].company_id,
            "supplier_id": env["sup_short_reg"].supplier_id,
            "supplier_item_code": "SAFE-1",
            "final_egs_code": "=EVIL_FINAL()",
            "code_type": "=CMD|'/C calc'!A0",
            "code_name": "+1+2",
            "code_name_2_ar": "-صنف",
            "description": "@SUM(A1:A2)",
            "description_ar": "وصف مبدئي",
            "gpc_item_linked": "=HYPERLINK('http://evil')",
            "egs_related_code": "REL-0",
        },
    )
    assert res.status_code == 201, res.text
    row_obj = env["db"].query(EgsCodeMapping).filter_by(egs_mapping_id=res.json()["egs_mapping_id"]).one()
    row_obj.description_ar = "\tعربي"
    row_obj.egs_related_code = "\rREL"
    env["db"].commit()

    exp = c.get("/api/v1/egs-codes/export-xlsx", headers=h)
    assert exp.status_code == 200
    wb = load_workbook(io.BytesIO(exp.content))
    ws = wb.active
    rows = list(ws.iter_rows(values_only=True))
    assert list(rows[0]) == EGS_XLSX_HEADERS
    data_row = rows[1]
    assert data_row[0] == "'=CMD|'/C calc'!A0"
    assert data_row[1] == "'=EVIL_FINAL()"
    assert data_row[2] == "'+1+2"
    assert data_row[3] == "'-صنف"
    assert data_row[4] == "'@SUM(A1:A2)"
    assert data_row[5] == "'\tعربي"
    assert data_row[8] == "'=HYPERLINK('http://evil')"
    assert data_row[9] == "'\rREL"


def test_import_preview_is_read_only_and_apply_persists_and_reuses_final_egs_code(env):
    c = env["client"]
    h_admin = env["headers"](env["admin"])
    h_broker = env["headers"](env["broker"])

    created = c.post(
        "/api/v1/egs-codes",
        headers=h_admin,
        json={
            "import_company_id": env["comp_full"].company_id,
            "supplier_id": env["sup_short_reg"].supplier_id,
            "supplier_item_code": "PART-77",
            "code_type": "EGS",
            "code_name": "Initial Name",
        },
    )
    assert created.status_code == 201, created.text
    mapping_id = created.json()["egs_mapping_id"]

    # Broker edits ItemCode (keeps template suffix _PART-77) + Arabic description + dates
    xlsx_data = _make_xlsx_bytes(
        EGS_XLSX_HEADERS,
        [
            [
                "EGS",
                "EG-123456789-DE*100*EXP9988_PART-77",
                "Broker Approved Name",
                "اسم معتمد من المخلص",
                "Final EN Desc",
                "وصف عربي نهائي",
                "2026-12-15",
                "2028-12-15",
                "10002233",
                "EGS-REL-77",
            ],
            [
                "EGS",
                "EG-UNKNOWN-ITEM-999",
                "Unmatched",
                None,
                None,
                None,
                None,
                None,
                None,
                None,
            ],
        ],
    )

    # Preview must be strictly read-only (zero DB writes!)
    preview = c.post(
        "/api/v1/egs-codes/import-preview",
        headers=h_broker,
        files={"file": ("returned.xlsx", xlsx_data, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={
            "import_company_id": str(env["comp_full"].company_id),
            "supplier_id": str(env["sup_short_reg"].supplier_id),
        },
    )
    assert preview.status_code == 200, preview.text
    pdata = preview.json()
    assert pdata["read_only"] is True
    assert pdata["total_rows"] == 2
    assert pdata["matched_rows"] == 1
    assert pdata["unmatched_rows"] == 1
    assert pdata["rows"][0]["egs_mapping_id"] == mapping_id
    assert pdata["rows"][0]["new_final_egs_code"] == "EG-123456789-DE*100*EXP9988_PART-77"
    assert "final_egs_code" in pdata["rows"][0]["diffs"]

    # Confirm DB was NOT modified by preview
    check_after_preview = env["db"].query(EgsCodeMapping).filter_by(egs_mapping_id=mapping_id).one()
    env["db"].expire_all()
    check_after_preview = env["db"].query(EgsCodeMapping).filter_by(egs_mapping_id=mapping_id).one()
    assert check_after_preview.final_egs_code is None
    assert check_after_preview.version == 1
    assert check_after_preview.tracking_status is None

    # Apply persists final_egs_code + tracking_status + audit log
    applied = c.post(
        "/api/v1/egs-codes/import-apply",
        headers=h_admin,
        files={"file": ("returned.xlsx", xlsx_data, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={
            "import_company_id": str(env["comp_full"].company_id),
            "supplier_id": str(env["sup_short_reg"].supplier_id),
            "tracking_status": "APPROVED",
        },
    )
    assert applied.status_code == 200, applied.text
    adata = applied.json()
    assert adata["applied_count"] == 1
    assert adata["unmatched_count"] == 1
    assert adata["tracking_status_applied"] == "APPROVED"
    assert adata["updated_mapping_ids"] == [mapping_id]

    # Reusable lookup returns the broker-approved final_egs_code
    lk = c.get(
        "/api/v1/egs-codes/lookup",
        headers=h_admin,
        params={
            "import_company_id": env["comp_full"].company_id,
            "supplier_id": env["sup_short_reg"].supplier_id,
            "supplier_item_code": "PART-77",
        },
    )
    assert lk.status_code == 200, lk.text
    assert lk.json()["found"] is True
    assert lk.json()["reusable_egs_code"] == "EG-123456789-DE*100*EXP9988_PART-77"
    assert lk.json()["mapping"]["tracking_status"] == "APPROVED"
    assert lk.json()["mapping"]["active_from"] == "2026-12-15"

    # Re-export reuses final_egs_code
    exp = c.get("/api/v1/egs-codes/export-xlsx", headers=h_admin)
    assert exp.status_code == 200
    wb = load_workbook(io.BytesIO(exp.content))
    ws = wb.active
    assert list(ws.iter_rows(values_only=True))[1][1] == "EG-123456789-DE*100*EXP9988_PART-77"

    # Audit log recorded for IMPORT_APPLY
    audit_rows = (
        env["db"]
        .query(AuditLog)
        .filter_by(entity_type="EgsCodeMapping", entity_id=mapping_id, action="IMPORT_APPLY")
        .all()
    )
    assert len(audit_rows) == 1
    # Zero critical notifications
    assert env["db"].query(SystemNotification).filter_by(severity="CRITICAL").count() == 0


def test_tracking_status_validation_and_filter(env):
    c = env["client"]
    h = env["headers"](env["admin"])

    for st, code in (("SENT", "T-1"), ("APPROVED", "T-2"), ("REJECTED", "T-3")):
        r = c.post(
            "/api/v1/egs-codes",
            headers=h,
            json={
                "import_company_id": env["comp_full"].company_id,
                "supplier_id": env["sup_short_reg"].supplier_id,
                "supplier_item_code": code,
                "tracking_status": st,
            },
        )
        assert r.status_code == 201, r.text

    bad = c.post(
        "/api/v1/egs-codes",
        headers=h,
        json={
            "import_company_id": env["comp_full"].company_id,
            "supplier_id": env["sup_short_reg"].supplier_id,
            "supplier_item_code": "T-BAD",
            "tracking_status": "PENDING_BLOCK",
        },
    )
    assert bad.status_code == 422

    bad_filter = c.get("/api/v1/egs-codes", headers=h, params={"tracking_status": "INVALID"})
    assert bad_filter.status_code == 422

    flt = c.get("/api/v1/egs-codes", headers=h, params={"tracking_status": "REJECTED"})
    assert flt.status_code == 200
    assert [i["supplier_item_code"] for i in flt.json()["items"]] == ["T-3"]


def test_upload_guards_reject_non_xlsx_bad_headers_and_oversized(env):
    c = env["client"]
    h = env["headers"](env["admin"])

    # Non-xlsx magic bytes
    for endpoint in ("/api/v1/egs-codes/import-preview", "/api/v1/egs-codes/import-apply"):
        r_bad_magic = c.post(
            endpoint,
            headers=h,
            files={"file": ("fake.xlsx", b"NOT_A_ZIP_FILE", "application/octet-stream")},
        )
        assert r_bad_magic.status_code == 422
        assert r_bad_magic.json()["detail"]["code"] == "EGS_UPLOAD_INVALID_XLSX"

        # Wrong extension even with ZIP magic
        valid_xlsx = _make_xlsx_bytes(EGS_XLSX_HEADERS, [])
        r_bad_ext = c.post(
            endpoint,
            headers=h,
            files={"file": ("data.csv", valid_xlsx, "text/csv")},
        )
        assert r_bad_ext.status_code == 422
        assert r_bad_ext.json()["detail"]["code"] == "EGS_UPLOAD_INVALID_XLSX"

        # Missing required headers
        bad_headers_xlsx = _make_xlsx_bytes(["CodeType", "ItemCode"], [["EGS", "X"]])
        r_bad_hdr = c.post(
            endpoint,
            headers=h,
            files={"file": ("bad_hdr.xlsx", bad_headers_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        assert r_bad_hdr.status_code == 422
        assert r_bad_hdr.json()["detail"]["code"] == "EGS_UPLOAD_INVALID_HEADERS"

        # Oversized (> 5 MB)
        oversized = b"PK\x03\x04" + b"0" * EGS_MAX_UPLOAD_BYTES
        r_big = c.post(
            endpoint,
            headers=h,
            files={"file": ("big.xlsx", oversized, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        )
        assert r_big.status_code == 413
        assert r_big.json()["detail"]["code"] == "EGS_UPLOAD_TOO_LARGE"


def test_crud_optimistic_lock_explicit_null_duplicate_and_rbac(env):
    c = env["client"]
    h_admin = env["headers"](env["admin"])
    h_viewer = env["headers"](env["viewer"])
    h_broker = env["headers"](env["broker"])

    # Unauthenticated -> 401
    assert c.get("/api/v1/egs-codes").status_code == 401

    # Viewer can view, cannot create/apply
    assert c.get("/api/v1/egs-codes", headers=h_viewer).status_code == 200
    assert (
        c.post(
            "/api/v1/egs-codes",
            headers=h_viewer,
            json={
                "import_company_id": env["comp_full"].company_id,
                "supplier_id": env["sup_short_reg"].supplier_id,
                "supplier_item_code": "V-1",
            },
        ).status_code
        == 403
    )

    # Broker without import_documentation.approve cannot import-apply
    valid_xlsx = _make_xlsx_bytes(EGS_XLSX_HEADERS, [])
    assert (
        c.post(
            "/api/v1/egs-codes/import-apply",
            headers=h_broker,
            files={"file": ("ok.xlsx", valid_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        ).status_code
        == 403
    )

    # Create
    r = c.post(
        "/api/v1/egs-codes",
        headers=h_admin,
        json={
            "import_company_id": env["comp_full"].company_id,
            "supplier_id": env["sup_short_reg"].supplier_id,
            "supplier_item_code": "CRUD-1",
        },
    )
    assert r.status_code == 201, r.text
    mid = r.json()["egs_mapping_id"]
    assert r.json()["version"] == 1

    # Duplicate active -> 409
    r_dup = c.post(
        "/api/v1/egs-codes",
        headers=h_admin,
        json={
            "import_company_id": env["comp_full"].company_id,
            "supplier_id": env["sup_short_reg"].supplier_id,
            "supplier_item_code": "CRUD-1",
        },
    )
    assert r_dup.status_code == 409
    assert r_dup.json()["detail"]["code"] == "EGS_MAPPING_DUPLICATE"

    # Explicit JSON null on NOT NULL field -> 422
    r_null = c.put(
        f"/api/v1/egs-codes/{mid}",
        headers=h_admin,
        json={"supplier_item_code": None},
    )
    assert r_null.status_code == 422

    # Valid update bumps version
    r_upd = c.put(
        f"/api/v1/egs-codes/{mid}",
        headers=h_admin,
        json={"code_name": "Updated Name", "expected_version": 1},
    )
    assert r_upd.status_code == 200, r_upd.text
    assert r_upd.json()["version"] == 2

    # Stale expected_version -> 409
    r_stale = c.put(
        f"/api/v1/egs-codes/{mid}",
        headers=h_admin,
        json={"code_name": "Stale Write", "expected_version": 1},
    )
    assert r_stale.status_code == 409

    # Soft delete with stale version -> 409
    assert c.delete(f"/api/v1/egs-codes/{mid}", headers=h_admin, params={"expected_version": 1}).status_code == 409

    # Soft delete with current version -> 200
    r_del = c.delete(f"/api/v1/egs-codes/{mid}", headers=h_admin, params={"expected_version": 2})
    assert r_del.status_code == 200
    assert r_del.json()["is_active"] is False

    # Re-create same active key after soft delete succeeds (partial unique index!)
    r_re = c.post(
        "/api/v1/egs-codes",
        headers=h_admin,
        json={
            "import_company_id": env["comp_full"].company_id,
            "supplier_id": env["sup_short_reg"].supplier_id,
            "supplier_item_code": "CRUD-1",
        },
    )
    assert r_re.status_code == 201, r_re.text


def test_pr1e_review_hardening_rbac_async_unblocking_and_parser_edge_cases(env):
    import ast
    import inspect
    import zipfile
    import modules.egs_codes.router as egs_router_mod
    from modules.egs_codes.export_import_service import extract_item_code_suffix
    from modules.egs_codes.validators import EGS_MAX_UNCOMPRESSED_BYTES

    c = env["client"]
    h_admin = env["headers"](env["admin"])
    h_finance = env["headers"](env["finance"])
    h_gm = env["headers"](env["gm"])
    h_broker = env["headers"](env["broker"])
    h_warehouse = env["headers"](env["warehouse"])

    # 1. Event-loop unblocking: async upload handlers delegate blocking XLSX/DB work to run_in_threadpool
    for fn in (egs_router_mod.preview_egs_import, egs_router_mod.apply_egs_import):
        assert inspect.iscoroutinefunction(fn)
    tree = ast.parse(inspect.getsource(egs_router_mod))
    async_handlers = {
        node.name: [
            ast.unparse(call.func)
            for call in ast.walk(node)
            if isinstance(call, ast.Call)
        ]
        for node in ast.walk(tree)
        if isinstance(node, ast.AsyncFunctionDef)
    }
    for name in ("preview_egs_import", "apply_egs_import"):
        assert any("run_in_threadpool" in call for call in async_handlers[name])

    # 2. FINANCE_OFFICER and GENERAL_MANAGER RBAC alignment (view/export/create/preview/apply allowed; delete ADMIN-only)
    assert c.get("/api/v1/egs-codes", headers=h_warehouse).status_code == 403
    assert c.get("/api/v1/egs-codes", headers=h_finance).status_code == 200
    assert c.get("/api/v1/egs-codes/export-xlsx", headers=h_finance).status_code == 200
    assert c.get("/api/v1/egs-codes", headers=h_gm).status_code == 200

    created = c.post(
        "/api/v1/egs-codes",
        headers=h_finance,
        json={
            "import_company_id": env["comp_full"].company_id,
            "supplier_id": env["sup_free_reg"].supplier_id,
            "supplier_item_code": "UND-01",
        },
    )
    assert created.status_code == 201, created.text
    mid = created.json()["egs_mapping_id"]

    # Non-ADMIN (finance, gm, broker) CANNOT soft-delete (master_data.delete is ADMIN-only)
    for hdrs in (h_finance, h_gm, h_broker):
        assert c.delete(f"/api/v1/egs-codes/{mid}", headers=hdrs).status_code == 403

    # GENERAL_MANAGER can preview and apply
    # Also validates extract_item_code_suffix when reg_type contains `_` (FOREIGN_FACTORY)
    assert extract_item_code_suffix("EG-123456789-CN*FOREIGN_FACTORY*EXP7766_UND-01") == "UND-01"
    gm_xlsx = _make_xlsx_bytes(
        EGS_XLSX_HEADERS,
        [
            [
                "EGS",
                "EG-123456789-CN*MODIFIED_TYPE*EXP7766_UND-01",
                "GM Name",
                "اسم عربي سليم",
                None,
                None,
                "2026-12-15xyz",
                "2027-01-01",
                None,
                None,
            ]
        ],
    )
    prev = c.post(
        "/api/v1/egs-codes/import-preview",
        headers=h_gm,
        files={"file": ("gm.xlsx", gm_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={
            "import_company_id": str(env["comp_full"].company_id),
            "supplier_id": str(env["sup_free_reg"].supplier_id),
        },
    )
    assert prev.status_code == 200, prev.text
    prow = prev.json()["rows"][0]
    assert prow["match_status"] == "MATCHED"
    assert prow["egs_mapping_id"] == mid
    assert any(w["code"] == "INVALID_DATE_FORMAT" for w in prow["warnings"])

    app_res = c.post(
        "/api/v1/egs-codes/import-apply",
        headers=h_gm,
        files={"file": ("gm.xlsx", gm_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={
            "import_company_id": str(env["comp_full"].company_id),
            "supplier_id": str(env["sup_free_reg"].supplier_id),
        },
    )
    assert app_res.status_code == 200, app_res.text
    assert app_res.json()["applied_count"] == 1

    # 3. Oversized cell value in XLSX import rejected cleanly with 422 (not 500)
    oversized_cell_xlsx = _make_xlsx_bytes(
        EGS_XLSX_HEADERS,
        [["EGS", "EG-123456789-CN*MODIFIED_TYPE*EXP7766_UND-01", "X" * 350, None, None, None, None, None, None, None]],
    )
    r_too_long = c.post(
        "/api/v1/egs-codes/import-apply",
        headers=h_admin,
        files={"file": ("long.xlsx", oversized_cell_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
        data={
            "import_company_id": str(env["comp_full"].company_id),
            "supplier_id": str(env["sup_free_reg"].supplier_id),
        },
    )
    assert r_too_long.status_code == 422

    # 4. ZIP missing xl/workbook.xml + uncompressed zip-bomb guard
    bad_zip_buf = io.BytesIO()
    with zipfile.ZipFile(bad_zip_buf, "w") as zf:
        zf.writestr("not_excel.txt", "hello")
    r_no_wb = c.post(
        "/api/v1/egs-codes/import-preview",
        headers=h_admin,
        files={"file": ("no_wb.xlsx", bad_zip_buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert r_no_wb.status_code == 422
    assert r_no_wb.json()["detail"]["code"] == "EGS_UPLOAD_INVALID_XLSX"

    bomb_buf = io.BytesIO()
    with zipfile.ZipFile(bomb_buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("xl/workbook.xml", b"0" * (EGS_MAX_UNCOMPRESSED_BYTES + 1024))
    r_bomb = c.post(
        "/api/v1/egs-codes/import-preview",
        headers=h_admin,
        files={"file": ("bomb.xlsx", bomb_buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert r_bomb.status_code == 413
    assert r_bomb.json()["detail"]["code"] == "EGS_UPLOAD_TOO_LARGE"

    # 5. EditLockEnforcementMiddleware blocks PUT when another user holds the edit lock (HTTP 423)
    lock_res = c.post(
        "/api/v1/record-locks/acquire",
        headers=h_admin,
        json={"entity_type": "egs_codes", "entity_id": str(mid)},
    )
    assert lock_res.status_code == 200, lock_res.text
    blocked_upd = c.put(
        f"/api/v1/egs-codes/{mid}",
        headers=h_finance,
        json={"code_name": "Should Be Locked"},
    )
    assert blocked_upd.status_code == 423, blocked_upd.text
    c.post(
        "/api/v1/record-locks/release",
        headers=h_admin,
        json={
            "entity_type": "egs_codes",
            "entity_id": str(mid),
            "lock_token": lock_res.json()["lock_token"],
        },
    )


def test_alembic_roundtrip_preserves_existing_rows(tmp_path: Path):
    from sqlalchemy.exc import IntegrityError

    db_file = tmp_path / "alembic_roundtrip_egs.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}")
    try:
        Base.metadata.create_all(bind=engine)
        cfg = migration_runner.build_alembic_config()
        cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_file.as_posix()}")
        # Drop egs_code_mappings and stamp Stage 4 head to simulate pre-PR-1E database
        with engine.begin() as conn:
            conn.execute(text("DROP TABLE IF EXISTS egs_code_mappings"))
            conn.execute(
                text(
                    "CREATE TABLE IF NOT EXISTS alembic_version (version_num VARCHAR(32) NOT NULL)"
                )
            )
            conn.execute(text("DELETE FROM alembic_version"))
            conn.execute(
                text("INSERT INTO alembic_version (version_num) VALUES (:rev)"),
                {"rev": STAGE4_REV},
            )
            conn.execute(
                text(
                    "INSERT INTO import_companies (importer_name, entity_type, address, country, is_active, has_wipo, has_euipo, has_global_brand, has_iso_9001, has_iso, registered_decree_43, white_list_registered, created_at, updated_at) "
                    "VALUES ('Roundtrip Co', 'LOCAL_IMPORTER', 'Cairo', 'Egypt', 1, 0, 0, 0, 0, 0, 0, 0, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
                )
            )
            conn.execute(
                text(
                    "INSERT INTO suppliers (supplier_code, company_name, supplier_type, registration_type, foreign_exporter_id, foreign_exporter_country, foreign_exporter_country_code, address, currency, has_iso, has_wipo, has_euipo, has_global_brand, has_iso_9001, registered_decree_43, white_list_registered, credit_limit, credit_limit_policy, rating, is_active, created_at, updated_at) "
                    "VALUES ('SUP-RT', 'RT Supplier', 'MANUFACTURER', 'DE', 'EXP-RT', 'Germany', 'DE', 'Berlin', 'USD', 0, 0, 0, 0, 0, 0, 0, 0, 'BLOCK', 5.0, 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
                )
            )

        with engine.begin() as conn:
            cfg.attributes["connection"] = conn
            # Upgrade b6c9d2e5f7a1 -> c7d0e3f6a8b2
            command.upgrade(cfg, EGS_REV)
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == EGS_REV
            insp = inspect(conn)
            assert "egs_code_mappings" in insp.get_table_names()
            idx_names = {idx["name"] for idx in insp.get_indexes("egs_code_mappings")}
            assert "uq_egs_company_supplier_item" in idx_names
            assert conn.execute(text("SELECT COUNT(*) FROM import_companies")).scalar_one() == 1
            assert conn.execute(text("SELECT COUNT(*) FROM suppliers")).scalar_one() == 1

            # Check constraint rejects invalid tracking_status
            sp = conn.begin_nested()
            with pytest.raises(IntegrityError):
                conn.execute(
                    text(
                        "INSERT INTO egs_code_mappings (import_company_id, supplier_id, supplier_item_code, normalized_item_code, tracking_status, version, is_active, created_at, updated_at) "
                        "VALUES (1, 1, 'X', 'x', 'INVALID', 1, 1, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)"
                    )
                )
            sp.rollback()

            # Downgrade c7d0e3f6a8b2 -> b6c9d2e5f7a1
            command.downgrade(cfg, STAGE4_REV)
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == STAGE4_REV
            assert "egs_code_mappings" not in inspect(conn).get_table_names()
            assert conn.execute(text("SELECT COUNT(*) FROM import_companies")).scalar_one() == 1
            assert conn.execute(text("SELECT COUNT(*) FROM suppliers")).scalar_one() == 1

            # Re-upgrade b6c9d2e5f7a1 -> c7d0e3f6a8b2
            command.upgrade(cfg, EGS_REV)
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == EGS_REV
            assert "egs_code_mappings" in inspect(conn).get_table_names()
            assert conn.execute(text("SELECT COUNT(*) FROM import_companies")).scalar_one() == 1
            assert conn.execute(text("SELECT COUNT(*) FROM suppliers")).scalar_one() == 1
    finally:
        engine.dispose()
