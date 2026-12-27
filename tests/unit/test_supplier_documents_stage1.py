"""Comprehensive tests for Batch 1 Stage 1 (PR-1A: DEC-EXT-06/07 Document Identity, Versions & Item/Catalog Hygiene)."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

import main
import modules.auth.permissions as auth_permissions
from database import migration_runner
from database.database import Base, get_db
from modules.audit_logs.model import AuditLog
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.security import create_access_token
from modules.auth.seed_rbac import seed_rbac
from modules.import_files.model import ImportFile
from modules.master_items.model import ItemSupplierCatalog, MasterItem
from modules.supplier_documents.model import (
    ImportSupplierDocument,
    ImportSupplierDocumentVersion,
    ItemUomConversion,
    SupplierCodeAlias,
    SupplierMaterialCode,
)
from modules.suppliers.model import Supplier
from modules.users.model import Role, User
from utils.cache_manager import memory_cache

PREV_REV = "d2e5f8a1b3c7"
NEW_REV = "e3f6a9b2c4d8"


@pytest.fixture
def env(tmp_path: Path, monkeypatch):
    memory_cache.clear_all()
    invalidate_permission_cache()
    monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)

    db_file = tmp_path / "stage1_supplier_docs.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        connect_args={"check_same_thread": False},
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    db = TestingSessionLocal()
    seed_rbac(db)
    roles = {r.role_code: r for r in db.query(Role).all()}

    def _add_user(username: str, role_code: str) -> tuple[User, dict[str, str]]:
        u = User(
            username=username,
            email=f"{username}@test.local",
            hashed_password="x",
            full_name=username,
            role=role_code,
            role_id=roles[role_code].role_id,
            is_active=True,
        )
        db.add(u)
        db.commit()
        db.refresh(u)
        tok = create_access_token(
            {"sub": str(u.user_id), "username": u.username, "role": u.role, "tv": u.token_version or 0}
        )
        return u, {"Authorization": f"Bearer {tok}"}

    admin_user, admin_headers = _add_user("s1_admin", "ADMIN")
    viewer_user, viewer_headers = _add_user("s1_viewer", "AUDITOR_VIEWER")

    def _make_supplier(name: str) -> Supplier:
        uid = uuid.uuid4().hex[:6].upper()
        return Supplier(
            supplier_code=f"SUP-{uid}",
            company_name=name,
            supplier_type="MANUFACTURER",
            registration_type="FACTORY",
            foreign_exporter_id=f"EXP-{uid}",
            foreign_exporter_country="Germany",
            foreign_exporter_country_code="DE",
            address="1 Test Street, Berlin",
        )

    sup = _make_supplier("Stage1 Test Supplier")
    db.add(sup)
    db.commit()
    db.refresh(sup)

    sup2 = _make_supplier("Stage1 Test Supplier 2")
    db.add(sup2)
    db.commit()
    db.refresh(sup2)

    imp = ImportFile(
        import_file_code=f"IMP-{uuid.uuid4().hex[:6].upper()}",
        company_name="Stage1 Co",
        supplier_id=sup.supplier_id,
        supplier_name=sup.company_name,
    )
    db.add(imp)
    db.commit()
    db.refresh(imp)

    item1 = MasterItem(
        item_code=f"ITM-{uuid.uuid4().hex[:6].upper()}",
        description_ar="صنف اختبار 1",
        description_en="Test Item 1",
    )
    item2 = MasterItem(
        item_code=f"ITM-{uuid.uuid4().hex[:6].upper()}",
        description_ar="صنف اختبار 2",
        description_en="Test Item 2",
    )
    db.add_all([item1, item2])
    db.commit()
    db.refresh(item1)
    db.refresh(item2)

    cat1 = ItemSupplierCatalog(
        item_id=item1.item_id,
        supplier_id=sup.supplier_id,
        supplier_item_code="  abc-100  ",
    )
    cat2 = ItemSupplierCatalog(
        item_id=item2.item_id,
        supplier_id=sup.supplier_id,
        supplier_item_code="ABC-100",
    )
    db.add_all([cat1, cat2])
    db.commit()
    db.refresh(cat1)
    db.refresh(cat2)
    ids = {
        "supplier_id": sup.supplier_id,
        "supplier2_id": sup2.supplier_id,
        "import_file_id": imp.import_file_id,
        "item1_id": item1.item_id,
        "item2_id": item2.item_id,
        "cat1_id": cat1.catalog_id,
        "cat2_id": cat2.catalog_id,
    }
    db.close()

    def override_get_db():
        session = TestingSessionLocal()
        try:
            yield session
        finally:
            session.close()

    previous_overrides = dict(main.app.dependency_overrides)
    main.app.dependency_overrides[get_db] = override_get_db
    client = TestClient(main.app)
    try:
        yield {
            "client": client,
            "SessionLocal": TestingSessionLocal,
            "admin_headers": admin_headers,
            "viewer_headers": viewer_headers,
            **ids,
        }
    finally:
        main.app.dependency_overrides.clear()
        main.app.dependency_overrides.update(previous_overrides)
        invalidate_permission_cache()
        memory_cache.clear_all()
        engine.dispose()


def test_supplier_document_crud_versions_optimistic_lock_and_audit(env):
    client = env["client"]
    admin = env["admin_headers"]
    SessionLocal = env["SessionLocal"]

    # Create document
    create_resp = client.post(
        "/api/v1/supplier-documents",
        json={
            "supplier_id": env["supplier_id"],
            "import_file_id": env["import_file_id"],
            "doc_category": "COMMERCIAL",
            "external_doc_number": "  inv-2026-01 ",
            "lifecycle_status": "DRAFT",
        },
        headers=admin,
    )
    assert create_resp.status_code == 201, create_resp.text
    doc = create_resp.json()
    doc_id = doc["document_id"]
    assert doc["external_doc_number"] == "INV-2026-01"
    assert doc["version"] == 1
    assert doc["created_by"] == "s1_admin"
    assert doc["current_version_id"] is None

    # Duplicate UID rejected with 409
    dup_uid = client.post(
        "/api/v1/supplier-documents",
        json={"document_uid": doc["document_uid"], "doc_category": "PROFORMA"},
        headers=admin,
    )
    assert dup_uid.status_code == 409
    assert dup_uid.json()["detail"]["code"] == "SUPPLIER_DOC_UID_EXISTS"

    # Append-only versions auto-increment version_no
    sha1 = "a" * 64
    sha2 = "b" * 64
    v1_resp = client.post(
        f"/api/v1/supplier-documents/{doc_id}/versions",
        json={
            "file_storage_path": "docs/inv1.pdf",
            "file_sha256": sha1.upper(),
            "source_channel": "MANUAL_UPLOAD",
            "mime_type": "application/pdf",
            "page_count": 2,
            "requires_review": True,
            "review_status": "NEEDS_REVIEW",
        },
        headers=admin,
    )
    assert v1_resp.status_code == 201, v1_resp.text
    v1 = v1_resp.json()
    assert v1["version_no"] == 1
    assert v1["file_sha256"] == sha1

    # Invalid sha256 rejected
    bad_sha = client.post(
        f"/api/v1/supplier-documents/{doc_id}/versions",
        json={"source_channel": "MANUAL_UPLOAD", "file_sha256": "not-a-sha"},
        headers=admin,
    )
    assert bad_sha.status_code == 422
    assert bad_sha.json()["detail"]["code"] == "SUPPLIER_DOC_VERSION_SHA_INVALID"

    v2_resp = client.post(
        f"/api/v1/supplier-documents/{doc_id}/versions",
        json={
            "file_storage_path": "docs/inv1_v2.pdf",
            "file_sha256": sha2,
            "source_channel": "SMART_EXTRACT",
            "parser_name": "smart_doc",
            "parser_version": "1.2.0",
            "extraction_warnings_json": ["LOW_CONFIDENCE_TOTAL"],
            "extraction_provenance_json": {"total": {"page": 1, "raw": "1000"}},
            "supersedes_version_id": v1["version_id"],
            "review_status": "PENDING",
        },
        headers=admin,
    )
    assert v2_resp.status_code == 201, v2_resp.text
    v2 = v2_resp.json()
    assert v2["version_no"] == 2
    assert v2["supersedes_version_id"] == v1["version_id"]

    # Document current_version_id updated to v2 and version bumped (1 -> 2 -> 3)
    got = client.get(f"/api/v1/supplier-documents/{doc_id}", headers=admin).json()
    assert got["current_version_id"] == v2["version_id"]
    assert got["version"] == 3

    # Version list returns both append-only rows in order
    versions_resp = client.get(f"/api/v1/supplier-documents/{doc_id}/versions", headers=admin)
    assert versions_resp.status_code == 200
    assert [v["version_no"] for v in versions_resp.json()["items"]] == [1, 2]

    # DB UNIQUE(document_id, version_no) enforced
    db = SessionLocal()
    try:
        db.add(
            ImportSupplierDocumentVersion(
                document_id=doc_id,
                version_no=1,
                source_channel="MANUAL_UPLOAD",
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
    finally:
        db.close()

    # Update with matching expected_version bumps version to 4
    upd = client.put(
        f"/api/v1/supplier-documents/{doc_id}",
        json={"lifecycle_status": "ACTIVE", "expected_version": 3},
        headers=admin,
    )
    assert upd.status_code == 200, upd.text
    assert upd.json()["lifecycle_status"] == "ACTIVE"
    assert upd.json()["version"] == 4

    # Update with stale expected_version returns 409 conflict
    conflict = client.put(
        f"/api/v1/supplier-documents/{doc_id}",
        json={"lifecycle_status": "ARCHIVED", "expected_version": 3},
        headers=admin,
    )
    assert conflict.status_code == 409

    # Soft delete with stale version -> 409, matching version -> 200
    del_conflict = client.delete(
        f"/api/v1/supplier-documents/{doc_id}?expected_version=3",
        headers=admin,
    )
    assert del_conflict.status_code == 409

    del_ok = client.delete(
        f"/api/v1/supplier-documents/{doc_id}?expected_version=4",
        headers=admin,
    )
    assert del_ok.status_code == 200
    assert del_ok.json()["is_active"] is False

    # Hidden from default list, visible with include_inactive=true
    assert client.get("/api/v1/supplier-documents", headers=admin).json()["total"] == 0
    assert client.get("/api/v1/supplier-documents?include_inactive=true", headers=admin).json()["total"] == 1

    # Audit logs recorded for CREATE, UPDATE, DELETE
    db = SessionLocal()
    try:
        actions = [
            row.action
            for row in db.query(AuditLog)
            .filter(AuditLog.entity_type == "ImportSupplierDocument", AuditLog.entity_id == doc_id)
            .order_by(AuditLog.log_id.asc())
            .all()
        ]
        assert actions == ["CREATE", "UPDATE", "DELETE"]
    finally:
        db.close()


def test_aliases_material_codes_uom_conversions_and_duplicate_precheck(env):
    client = env["client"]
    admin = env["admin_headers"]

    # Code aliases: unique partial index on (supplier_id, normalized_alias_code) WHERE is_active = 1
    a1 = client.post(
        "/api/v1/supplier-documents/code-aliases",
        json={
            "catalog_id": env["cat1_id"],
            "supplier_id": env["supplier_id"],
            "alias_code": "  alt-01  ",
            "code_role": "SUPPLIER",
        },
        headers=admin,
    )
    assert a1.status_code == 201, a1.text
    assert a1.json()["normalized_alias_code"] == "ALT-01"

    dup_a = client.post(
        "/api/v1/supplier-documents/code-aliases",
        json={
            "catalog_id": env["cat1_id"],
            "supplier_id": env["supplier_id"],
            "alias_code": "alt-01",
            "code_role": "ERP",
        },
        headers=admin,
    )
    assert dup_a.status_code == 409
    assert dup_a.json()["detail"]["code"] == "SUPPLIER_CODE_ALIAS_EXISTS"

    # Soft delete frees partial unique index for re-creation
    assert client.delete(
        f"/api/v1/supplier-documents/code-aliases/{a1.json()['alias_id']}?expected_version=1",
        headers=admin,
    ).status_code == 200
    recreated = client.post(
        "/api/v1/supplier-documents/code-aliases",
        json={
            "catalog_id": env["cat1_id"],
            "supplier_id": env["supplier_id"],
            "alias_code": "ALT-01",
            "code_role": "BARCODE",
        },
        headers=admin,
    )
    assert recreated.status_code == 201

    # Material codes
    m1 = client.post(
        "/api/v1/supplier-documents/material-codes",
        json={
            "supplier_id": env["supplier_id"],
            "material_code": " mat 99 ",
            "material_name_en": "Oak Veneer",
            "color_code": "NAT",
        },
        headers=admin,
    )
    assert m1.status_code == 201
    assert m1.json()["normalized_material_code"] == "MAT 99"

    dup_m = client.post(
        "/api/v1/supplier-documents/material-codes",
        json={"supplier_id": env["supplier_id"], "material_code": "MAT   99"},
        headers=admin,
    )
    assert dup_m.status_code == 409
    assert dup_m.json()["detail"]["code"] == "SUPPLIER_MATERIAL_CODE_EXISTS"

    # UOM conversions: factor <= 0 rejected with 422
    for bad_factor in (0, -1.5):
        bad_uom = client.post(
            "/api/v1/supplier-documents/uom-conversions",
            json={
                "master_item_id": env["item1_id"],
                "from_uom_code": "ctn",
                "to_uom_code": "pcs",
                "factor": bad_factor,
            },
            headers=admin,
        )
        assert bad_uom.status_code == 422

    u1 = client.post(
        "/api/v1/supplier-documents/uom-conversions",
        json={
            "master_item_id": env["item1_id"],
            "supplier_id": env["supplier_id"],
            "from_uom_code": "ctn",
            "to_uom_code": "pcs",
            "factor": "12.500000",
            "source_note": "Packing spec sheet",
            "is_verified": True,
        },
        headers=admin,
    )
    assert u1.status_code == 201, u1.text
    assert u1.json()["from_uom_code"] == "CTN"
    assert Decimal(str(u1.json()["factor"])) == Decimal("12.500000")

    # Duplicate pre-check report is read-only and catches normalized duplicates without merging
    rep = client.get("/api/v1/supplier-documents/catalog-hygiene/duplicates", headers=admin)
    assert rep.status_code == 200
    body = rep.json()
    assert body["read_only"] is True
    assert body["total_duplicate_groups"] == 1
    assert body["total_duplicate_rows"] == 2
    assert body["groups"][0]["normalized_supplier_item_code"] == "ABC-100"
    assert sorted(body["groups"][0]["catalog_ids"]) == sorted([env["cat1_id"], env["cat2_id"]])

    # Verify DB still has both catalog rows untouched
    db = env["SessionLocal"]()
    try:
        assert db.query(ItemSupplierCatalog).count() == 2
    finally:
        db.close()


def test_rbac_enforcement_401_and_403(env):
    client = env["client"]
    viewer = env["viewer_headers"]

    # Unauthenticated -> 401
    assert client.get("/api/v1/supplier-documents").status_code == 401
    assert client.get("/api/v1/supplier-documents/catalog-hygiene/duplicates").status_code == 401
    assert client.post("/api/v1/supplier-documents", json={"doc_category": "OTHER"}).status_code == 401

    # Read-only AUDITOR_VIEWER can read, cannot write (403)
    assert client.get("/api/v1/supplier-documents", headers=viewer).status_code == 200
    assert client.get("/api/v1/supplier-documents/catalog-hygiene/duplicates", headers=viewer).status_code == 200
    assert client.post("/api/v1/supplier-documents", json={"doc_category": "OTHER"}, headers=viewer).status_code == 403
    assert client.post(
        "/api/v1/supplier-documents/code-aliases",
        json={"catalog_id": env["cat1_id"], "supplier_id": env["supplier_id"], "alias_code": "X", "code_role": "ERP"},
        headers=viewer,
    ).status_code == 403
    assert client.post(
        "/api/v1/supplier-documents/material-codes",
        json={"supplier_id": env["supplier_id"], "material_code": "M1"},
        headers=viewer,
    ).status_code == 403
    assert client.post(
        "/api/v1/supplier-documents/uom-conversions",
        json={"from_uom_code": "CTN", "to_uom_code": "PCS", "factor": 10},
        headers=viewer,
    ).status_code == 403


def test_alembic_roundtrip_preserves_legacy_catalog_rows(tmp_path: Path):
    db_file = tmp_path / "roundtrip_stage1.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}")
    try:
        # Build schema at PREV_REV (without Stage 1 tables or new catalog columns)
        Base.metadata.create_all(bind=engine)
        with engine.begin() as conn:
            cfg = migration_runner.build_alembic_config(connection=conn)
            command.stamp(cfg, NEW_REV)
            command.downgrade(cfg, PREV_REV)

        # Insert legacy item_supplier_catalog rows (including duplicate codes!)
        now_iso = datetime.now(timezone.utc).isoformat()
        with engine.begin() as conn:
            conn.execute(
                text(
                    "INSERT INTO suppliers ("
                    "supplier_id, supplier_code, company_name, supplier_type, registration_type, "
                    "foreign_exporter_id, currency, foreign_exporter_country, foreign_exporter_country_code, "
                    "address, has_iso, has_wipo, has_euipo, has_global_brand, has_iso_9001, "
                    "registered_decree_43, white_list_registered, credit_limit, credit_limit_policy, "
                    "rating, is_active, created_at, updated_at"
                    ") VALUES ("
                    "1, 'SUP-1', 'Legacy Sup', 'MANUFACTURER', 'FACTORY', "
                    "'EXP-LEGACY-1', 'USD', 'Germany', 'DE', "
                    "'1 Legacy St', 0, 0, 0, 0, 0, "
                    "0, 0, 0.0, 'BLOCK', "
                    "5.0, 1, :now, :now"
                    ")"
                ),
                {"now": now_iso},
            )
            conn.execute(
                text(
                    "INSERT INTO master_items (item_id, item_code, description_ar, is_active, created_at) "
                    "VALUES (10, 'M-10', 'Item 10', 1, :now), (11, 'M-11', 'Item 11', 1, :now)"
                ),
                {"now": now_iso},
            )
            conn.execute(
                text(
                    "INSERT INTO item_supplier_catalog (catalog_id, item_id, supplier_id, supplier_item_code, is_preferred_supplier, is_active, created_at) "
                    "VALUES (100, 10, 1, 'DUP-CODE', 0, 1, :now), (101, 11, 1, 'dup-code', 0, 1, :now)"
                ),
                {"now": now_iso},
            )

        # Upgrade PREV_REV -> NEW_REV
        with engine.begin() as conn:
            cfg = migration_runner.build_alembic_config(connection=conn)
            command.upgrade(cfg, NEW_REV)
        insp = inspect(engine)
        tables = set(insp.get_table_names())
        assert {
            "import_supplier_documents",
            "import_supplier_document_versions",
            "supplier_code_aliases",
            "supplier_material_codes",
            "item_uom_conversions",
        } <= tables

        cat_cols = {c["name"] for c in insp.get_columns("item_supplier_catalog")}
        assert {
            "normalized_supplier_item_code",
            "default_uom_code",
            "price_basis_uom_code",
            "spec_variant_key",
        } <= cat_cols

        # Legacy duplicate rows preserved intact with NULL new columns
        with engine.connect() as conn:
            rows = conn.execute(
                text(
                    "SELECT catalog_id, supplier_item_code, normalized_supplier_item_code, "
                    "default_uom_code, price_basis_uom_code, spec_variant_key "
                    "FROM item_supplier_catalog ORDER BY catalog_id"
                )
            ).fetchall()
            assert rows == [
                (100, "DUP-CODE", None, None, None, None),
                (101, "dup-code", None, None, None, None),
            ]

        # Downgrade NEW_REV -> PREV_REV -> re-upgrade NEW_REV (idempotent roundtrip)
        with engine.begin() as conn:
            cfg = migration_runner.build_alembic_config(connection=conn)
            command.downgrade(cfg, PREV_REV)
        insp_down = inspect(engine)
        assert "import_supplier_documents" not in set(insp_down.get_table_names())
        assert "normalized_supplier_item_code" not in {
            c["name"] for c in insp_down.get_columns("item_supplier_catalog")
        }

        with engine.begin() as conn:
            cfg = migration_runner.build_alembic_config(connection=conn)
            command.upgrade(cfg, NEW_REV)
        insp_up2 = inspect(engine)
        assert "import_supplier_documents" in set(insp_up2.get_table_names())
        assert "normalized_supplier_item_code" in {
            c["name"] for c in insp_up2.get_columns("item_supplier_catalog")
        }
        with engine.connect() as conn:
            assert conn.execute(text("SELECT COUNT(*) FROM item_supplier_catalog")).scalar() == 2
    finally:
        engine.dispose()


def test_explicit_null_on_not_null_update_fields_returns_422(env):
    client = env["client"]
    admin = env["admin_headers"]

    doc = client.post(
        "/api/v1/supplier-documents",
        json={"doc_category": "COMMERCIAL", "lifecycle_status": "DRAFT"},
        headers=admin,
    )
    assert doc.status_code == 201, doc.text
    doc_id = doc.json()["document_id"]

    for field in ("doc_category", "lifecycle_status"):
        resp = client.put(
            f"/api/v1/supplier-documents/{doc_id}",
            json={field: None},
            headers=admin,
        )
        assert resp.status_code == 422, f"{field}: {resp.status_code} {resp.text}"

    alias = client.post(
        "/api/v1/supplier-documents/code-aliases",
        json={
            "catalog_id": env["cat1_id"],
            "supplier_id": env["supplier_id"],
            "alias_code": "NULL-TEST-1",
            "code_role": "SUPPLIER",
        },
        headers=admin,
    )
    assert alias.status_code == 201, alias.text
    alias_id = alias.json()["alias_id"]

    for field in ("catalog_id", "alias_code", "code_role"):
        resp = client.put(
            f"/api/v1/supplier-documents/code-aliases/{alias_id}",
            json={field: None},
            headers=admin,
        )
        assert resp.status_code == 422, f"{field}: {resp.status_code} {resp.text}"

    mat = client.post(
        "/api/v1/supplier-documents/material-codes",
        json={"supplier_id": env["supplier_id"], "material_code": "MAT-NULL-1"},
        headers=admin,
    )
    assert mat.status_code == 201, mat.text
    mat_id = mat.json()["material_code_id"]

    resp = client.put(
        f"/api/v1/supplier-documents/material-codes/{mat_id}",
        json={"material_code": None},
        headers=admin,
    )
    assert resp.status_code == 422, resp.text

    uom = client.post(
        "/api/v1/supplier-documents/uom-conversions",
        json={
            "master_item_id": env["item1_id"],
            "supplier_id": env["supplier_id"],
            "from_uom_code": "CTN",
            "to_uom_code": "PCS",
            "factor": "10",
            "is_verified": False,
        },
        headers=admin,
    )
    assert uom.status_code == 201, uom.text
    conv_id = uom.json()["conversion_id"]

    for field in ("from_uom_code", "to_uom_code", "factor", "is_verified"):
        resp = client.put(
            f"/api/v1/supplier-documents/uom-conversions/{conv_id}",
            json={field: None},
            headers=admin,
        )
        assert resp.status_code == 422, f"{field}: {resp.status_code} {resp.text}"


def test_code_alias_rejects_cross_supplier_catalog_link(env):
    client = env["client"]
    admin = env["admin_headers"]
    db = env["SessionLocal"]()
    try:
        cat_other = ItemSupplierCatalog(
            item_id=env["item1_id"],
            supplier_id=env["supplier2_id"],
            supplier_item_code="OTHER-SUP-100",
        )
        db.add(cat_other)
        db.commit()
        db.refresh(cat_other)
        other_catalog_id = cat_other.catalog_id
    finally:
        db.close()

    # Create with catalog belonging to another supplier -> 422
    bad_create = client.post(
        "/api/v1/supplier-documents/code-aliases",
        json={
            "catalog_id": other_catalog_id,
            "supplier_id": env["supplier_id"],
            "alias_code": "XSUP-1",
            "code_role": "SUPPLIER",
        },
        headers=admin,
    )
    assert bad_create.status_code == 422, bad_create.text
    assert bad_create.json()["detail"]["code"] == "SUPPLIER_DOC_INVALID_REF"

    # Valid create for matching supplier succeeds
    ok = client.post(
        "/api/v1/supplier-documents/code-aliases",
        json={
            "catalog_id": env["cat1_id"],
            "supplier_id": env["supplier_id"],
            "alias_code": "XSUP-1",
            "code_role": "SUPPLIER",
        },
        headers=admin,
    )
    assert ok.status_code == 201, ok.text
    alias_id = ok.json()["alias_id"]

    # Update to catalog belonging to another supplier -> 422
    bad_update = client.put(
        f"/api/v1/supplier-documents/code-aliases/{alias_id}",
        json={"catalog_id": other_catalog_id},
        headers=admin,
    )
    assert bad_update.status_code == 422, bad_update.text
    assert bad_update.json()["detail"]["code"] == "SUPPLIER_DOC_INVALID_REF"


def test_append_version_rejects_inactive_doc_and_bumps_parent_version(env):
    client = env["client"]
    admin = env["admin_headers"]

    create_resp = client.post(
        "/api/v1/supplier-documents",
        json={"doc_category": "PROFORMA"},
        headers=admin,
    )
    assert create_resp.status_code == 201, create_resp.text
    doc_id = create_resp.json()["document_id"]
    assert create_resp.json()["version"] == 1

    # Appending with set_as_current=True bumps parent version (1 -> 2)
    v1_resp = client.post(
        f"/api/v1/supplier-documents/{doc_id}/versions",
        json={"source_channel": "MANUAL_UPLOAD", "set_as_current": True},
        headers=admin,
    )
    assert v1_resp.status_code == 201, v1_resp.text
    v1_id = v1_resp.json()["version_id"]

    got = client.get(f"/api/v1/supplier-documents/{doc_id}", headers=admin).json()
    assert got["current_version_id"] == v1_id
    assert got["version"] == 2

    # Stale expected_version=1 on PUT now fails with 409
    stale_put = client.put(
        f"/api/v1/supplier-documents/{doc_id}",
        json={"lifecycle_status": "ACTIVE", "expected_version": 1},
        headers=admin,
    )
    assert stale_put.status_code == 409, stale_put.text

    # Appending with set_as_current=False leaves parent version and current_version_id unchanged
    v2_resp = client.post(
        f"/api/v1/supplier-documents/{doc_id}/versions",
        json={"source_channel": "EMAIL", "set_as_current": False},
        headers=admin,
    )
    assert v2_resp.status_code == 201, v2_resp.text
    got_after_v2 = client.get(f"/api/v1/supplier-documents/{doc_id}", headers=admin).json()
    assert got_after_v2["current_version_id"] == v1_id
    assert got_after_v2["version"] == 2

    # Soft delete doc, then verify append_version rejects it with 404 SUPPLIER_DOC_NOT_FOUND
    del_resp = client.delete(
        f"/api/v1/supplier-documents/{doc_id}?expected_version=2",
        headers=admin,
    )
    assert del_resp.status_code == 200, del_resp.text

    v3_resp = client.post(
        f"/api/v1/supplier-documents/{doc_id}/versions",
        json={"source_channel": "MANUAL_UPLOAD"},
        headers=admin,
    )
    assert v3_resp.status_code == 404, v3_resp.text
    assert v3_resp.json()["detail"]["code"] == "SUPPLIER_DOC_NOT_FOUND"

    # Version list still has only the 2 versions added while active
    versions = client.get(f"/api/v1/supplier-documents/{doc_id}/versions", headers=admin).json()
    assert [v["version_no"] for v in versions["items"]] == [1, 2]
