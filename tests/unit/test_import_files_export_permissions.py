"""
Backend permission & contract verification for Import Files server export endpoints
(/api/v1/import-files/export-csv, /export-excel, /export-pdf).
"""
from fastapi import FastAPI
from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import modules.auth.permissions as auth_permissions
from database.database import Base, get_db
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.security import create_access_token, hash_password
from modules.import_files.model import ImportFile
from modules.import_files.router import router as import_files_router
from modules.users.model import Permission, Role, RolePermission, User


def _bearer(user: User) -> dict[str, str]:
    token = create_access_token(
        {
            "sub": str(user.user_id),
            "username": user.username,
            "role": user.role,
            "tv": user.token_version or 0,
        }
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def export_perm_env(monkeypatch):
    monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    session_local = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = session_local()

    # Roles & permissions: one with import_files.view only, one with reports.export too.
    p_view = Permission(
        permission_code="import_files.view",
        module_name="import_files",
        action="view",
        name_en="View Import Files",
        name_ar="عرض ملفات الاستيراد",
    )
    p_export = Permission(
        permission_code="reports.export",
        module_name="reports",
        action="export",
        name_en="Export Reports",
        name_ar="تصدير التقارير",
    )
    db.add_all([p_view, p_export])
    db.flush()

    role_viewer = Role(role_code="VIEWER_ONLY", name_en="Viewer", name_ar="عارض", is_active=True)
    role_exporter = Role(role_code="EXPORTER", name_en="Exporter", name_ar="مصدّر", is_active=True)
    db.add_all([role_viewer, role_exporter])
    db.flush()

    db.add(RolePermission(role_id=role_viewer.role_id, permission_id=p_view.permission_id))
    db.add_all(
        [
            RolePermission(role_id=role_exporter.role_id, permission_id=p_view.permission_id),
            RolePermission(role_id=role_exporter.role_id, permission_id=p_export.permission_id),
        ]
    )
    db.flush()

    viewer = User(
        username="if_viewer_only",
        email="viewer@example.com",
        hashed_password=hash_password("TestPass123!"),
        full_name="Viewer User",
        role="VIEWER_ONLY",
        role_id=role_viewer.role_id,
        is_active=True,
    )
    exporter = User(
        username="if_exporter",
        email="exporter@example.com",
        hashed_password=hash_password("TestPass123!"),
        full_name="Exporter User",
        role="EXPORTER",
        role_id=role_exporter.role_id,
        is_active=True,
    )
    db.add_all([viewer, exporter])
    db.add_all(
        [
            ImportFile(
                import_file_code="IMP-EXP-0001",
                company_name="Alpha Co",
                supplier_name="Supplier One",
                status="Open",
                is_active=True,
            ),
            ImportFile(
                import_file_code="IMP-EXP-0002",
                company_name="Beta Inactive Co",
                supplier_name="Supplier Two",
                status="Closed",
                is_active=False,
            ),
        ]
    )
    db.commit()
    db.refresh(viewer)
    db.refresh(exporter)

    app = FastAPI()
    app.include_router(import_files_router)

    def override_get_db():
        try:
            yield db
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    invalidate_permission_cache()

    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            yield client, viewer, exporter
    finally:
        app.dependency_overrides.clear()
        invalidate_permission_cache()
        db.close()
        engine.dispose()


def test_import_files_exports_require_reports_export_permission(export_perm_env):
    client, viewer, exporter = export_perm_env
    endpoints = (
        "/api/v1/import-files/export-csv",
        "/api/v1/import-files/export-excel",
        "/api/v1/import-files/export-pdf",
    )

    for path in endpoints:
        # Unauthenticated -> 401
        assert client.get(path).status_code == 401
        # Viewer with import_files.view ONLY (no reports.export) -> 403
        assert client.get(path, headers=_bearer(viewer)).status_code == 403

        # Exporter with reports.export -> 200 for both ar and en
        for lang in ("ar", "en"):
            res = client.get(f"{path}?lang={lang}", headers=_bearer(exporter))
            assert res.status_code == 200, f"{path}?lang={lang} failed: {res.text}"

    # Verify CSV includes both active and inactive rows regardless of screen pagination
    csv_en = client.get("/api/v1/import-files/export-csv?lang=en", headers=_bearer(exporter))
    text_en = csv_en.content.decode("utf-8-sig")
    assert "IMP-EXP-0001" in text_en
    assert "IMP-EXP-0002" in text_en
