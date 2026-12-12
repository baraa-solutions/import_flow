"""
Unit tests for General Document Versioning & Rollback (G-36).

Verifies:
1. Uploading v1 and v2 increments version_number, tracks uploaded_by & uploaded_at,
   marks new version as is_current=True, and preserves older versions without deletion.
2. Rolling back / restoring to an older version sets target is_current=True while
   preserving all existing versions (no deletion) and subsequent uploads increment cleanly.
3. Downloading any version returns its exact binary bytes.
4. RBAC enforcement (view vs upload) and validation (400/404).
"""

from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import database.models  # noqa: F401
from database.database import Base, get_db
from modules.auth import permissions as auth_permissions
from modules.auth.permissions import require_permission
from modules.auth.security import create_access_token
from modules.auth.router import get_current_user
from modules.import_documentation import shipment_document_service
from modules.import_documentation.model import ShipmentDocumentItem, ShipmentDocumentVersion
from modules.import_documentation.router import can_upload, can_view, router as import_doc_router
from modules.users.model import Permission, Role, RolePermission, User


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture
def isolated_storage(tmp_path, monkeypatch):
    storage_dir = tmp_path / "import_documents"
    storage_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(shipment_document_service, "STORAGE_DIR", str(storage_dir))
    return storage_dir


def _get_or_create_perm(db_session, code: str, action: str) -> Permission:
    perm = db_session.query(Permission).filter_by(permission_code=code).first()
    if perm is None:
        perm = Permission(
            permission_code=code,
            module_name="import_documentation",
            action=action,
            name_en=action.title(),
            name_ar=action,
        )
        db_session.add(perm)
        db_session.flush()
    return perm


@pytest.fixture
def uploader_user(db_session):
    role = Role(role_code="UPLOADER", name_en="Uploader", name_ar="رافع", is_system_role=False)
    perm_view = _get_or_create_perm(db_session, "import_documentation.view", "view")
    perm_upload = _get_or_create_perm(db_session, "import_documentation.upload", "upload")
    db_session.add(role)
    db_session.flush()
    db_session.add_all([
        RolePermission(role_id=role.role_id, permission_id=perm_view.permission_id),
        RolePermission(role_id=role.role_id, permission_id=perm_upload.permission_id),
    ])
    user = User(
        username="doc_uploader",
        email="uploader@importflow.local",
        hashed_password="x",
        full_name="Doc Uploader",
        role="UPLOADER",
        role_id=role.role_id,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture
def viewer_user(db_session):
    role = Role(role_code="VIEWER", name_en="Viewer", name_ar="مشاهد", is_system_role=False)
    perm_view = _get_or_create_perm(db_session, "import_documentation.view", "view")
    db_session.add(role)
    db_session.flush()
    db_session.add(RolePermission(role_id=role.role_id, permission_id=perm_view.permission_id))
    user = User(
        username="doc_viewer",
        email="viewer@importflow.local",
        hashed_password="x",
        full_name="Doc Viewer",
        role="VIEWER",
        role_id=role.role_id,
        is_active=True,
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    return user


@pytest.fixture
def sample_doc(db_session):
    doc = ShipmentDocumentItem(
        document_code="DOC-2026-0001",
        doc_name="Commercial Invoice",
        doc_number="INV-9001",
        status="Approved",
        is_active=True,
    )
    db_session.add(doc)
    db_session.commit()
    db_session.refresh(doc)
    return doc


def _make_client(db_session, user: User) -> TestClient:
    app = FastAPI()
    app.include_router(import_doc_router)
    app.dependency_overrides[get_db] = lambda: db_session
    app.dependency_overrides[get_current_user] = lambda: user
    token = create_access_token({"sub": str(user.user_id), "tv": user.token_version or 0})
    return TestClient(app, headers={"Authorization": f"Bearer {token}"})


def test_upload_versions_and_rollback_preserves_history(
    db_session, isolated_storage, uploader_user, sample_doc
):
    client = _make_client(db_session, uploader_user)
    doc_id = sample_doc.document_id

    # 1. Upload v1
    r1 = client.post(
        f"/api/v1/import-documentation/shipment-documents/{doc_id}/versions",
        files={"file": ("invoice_v1.pdf", b"%PDF-1.4 v1 content", "application/pdf")},
        data={"notes": "Initial commercial invoice"},
    )
    assert r1.status_code == 201, r1.text
    v1 = r1.json()
    assert v1["version_number"] == 1
    assert v1["is_current"] is True
    assert v1["uploaded_by"] == "doc_uploader"
    assert v1["uploaded_at"]
    assert v1["file_name"] == "invoice_v1.pdf"

    # 2. Upload v2 -> v2 becomes current, v1 preserved with is_current=False
    r2 = client.post(
        f"/api/v1/import-documentation/shipment-documents/{doc_id}/versions",
        files={"file": ("invoice_v2.pdf", b"%PDF-1.4 v2 revised", "application/pdf")},
        data={"notes": "Updated HS codes"},
    )
    assert r2.status_code == 201, r2.text
    v2 = r2.json()
    assert v2["version_number"] == 2
    assert v2["is_current"] is True
    assert v2["uploaded_by"] == "doc_uploader"

    # Verify history preserves both v2 and v1
    hist = client.get(f"/api/v1/import-documentation/shipment-documents/{doc_id}/versions")
    assert hist.status_code == 200
    items = hist.json()
    assert len(items) == 2
    assert [i["version_number"] for i in items] == [2, 1]
    assert items[0]["is_current"] is True
    assert items[1]["is_current"] is False

    # Verify document listing summarizes current version
    docs_res = client.get("/api/v1/import-documentation/shipment-documents")
    assert docs_res.status_code == 200
    doc_row = next(d for d in docs_res.json() if d["document_id"] == doc_id)
    assert doc_row["current_version_number"] == 2
    assert doc_row["versions_count"] == 2
    assert doc_row["current_file_name"] == "invoice_v2.pdf"

    # 3. Rollback to v1 -> v1 becomes current WITHOUT deleting v2
    rb = client.post(
        f"/api/v1/import-documentation/shipment-documents/{doc_id}/versions/{v1['version_id']}/rollback"
    )
    assert rb.status_code == 200, rb.text
    restored = rb.json()
    assert restored["version_id"] == v1["version_id"]
    assert restored["is_current"] is True

    hist_after = client.get(f"/api/v1/import-documentation/shipment-documents/{doc_id}/versions").json()
    assert len(hist_after) == 2  # Neither version deleted
    by_num = {i["version_number"]: i for i in hist_after}
    assert by_num[1]["is_current"] is True
    assert by_num[2]["is_current"] is False

    # Download both v1 and v2 successfully
    dl1 = client.get(f"/api/v1/import-documentation/shipment-documents/{doc_id}/versions/{v1['version_id']}/download")
    dl2 = client.get(f"/api/v1/import-documentation/shipment-documents/{doc_id}/versions/{v2['version_id']}/download")
    assert dl1.status_code == 200 and dl1.content == b"%PDF-1.4 v1 content"
    assert dl2.status_code == 200 and dl2.content == b"%PDF-1.4 v2 revised"

    # 4. Subsequent upload creates v3 cleanly
    r3 = client.post(
        f"/api/v1/import-documentation/shipment-documents/{doc_id}/versions",
        files={"file": ("invoice_v3.pdf", b"%PDF-1.4 v3 final", "application/pdf")},
    )
    assert r3.status_code == 201
    assert r3.json()["version_number"] == 3
    assert r3.json()["is_current"] is True
    assert db_session.query(ShipmentDocumentVersion).filter_by(document_id=doc_id, is_active=True).count() == 3


def test_document_versioning_rbac_and_validation(
    db_session, isolated_storage, monkeypatch, viewer_user, uploader_user, sample_doc
):
    monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)
    doc_id = sample_doc.document_id

    # Viewer cannot upload (403)
    viewer_client = _make_client(db_session, viewer_user)
    denied = viewer_client.post(
        f"/api/v1/import-documentation/shipment-documents/{doc_id}/versions",
        files={"file": ("test.pdf", b"abc", "application/pdf")},
    )
    assert denied.status_code == 403

    # Uploader creates v1, viewer can list versions (200) but cannot rollback (403)
    uploader_client = _make_client(db_session, uploader_user)
    up = uploader_client.post(
        f"/api/v1/import-documentation/shipment-documents/{doc_id}/versions",
        files={"file": ("test.pdf", b"abc", "application/pdf")},
    )
    assert up.status_code == 201
    vid = up.json()["version_id"]

    assert viewer_client.get(f"/api/v1/import-documentation/shipment-documents/{doc_id}/versions").status_code == 200
    assert viewer_client.post(f"/api/v1/import-documentation/shipment-documents/{doc_id}/versions/{vid}/rollback").status_code == 403

    # Unsupported extension rejected (400)
    bad_ext = uploader_client.post(
        f"/api/v1/import-documentation/shipment-documents/{doc_id}/versions",
        files={"file": ("malware.exe", b"MZ", "application/octet-stream")},
    )
    assert bad_ext.status_code == 400

    # Non-existent doc -> 404
    assert uploader_client.get("/api/v1/import-documentation/shipment-documents/999999/versions").status_code == 404
