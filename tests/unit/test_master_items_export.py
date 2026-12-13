"""
Unit & RBAC tests for Master Items Export Endpoints (W2.6 / G-04):
- /api/v1/master-items/export-csv
- /api/v1/master-items/export-excel
- /api/v1/master-items/export-pdf
"""

import io
import openpyxl
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import modules.auth.permissions as auth_permissions
from database.database import Base, get_db
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.security import create_access_token, hash_password
from modules.customs_tariff.model import CustomsTariff
from modules.master_items.model import MasterItem
from modules.master_items.router import router as master_items_router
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
def master_items_export_env(monkeypatch):
    monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    session_local = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = session_local()

    p_view = Permission(
        permission_code="master_data.view",
        module_name="master_data",
        action="view",
        name_en="View Master Data",
        name_ar="عرض البيانات المرجعية",
    )
    p_other = Permission(
        permission_code="users.view",
        module_name="users",
        action="view",
        name_en="View Users",
        name_ar="عرض المستخدمين",
    )
    db.add_all([p_view, p_other])
    db.flush()

    role_no_access = Role(role_code="NO_MASTER_VIEW", name_en="Restricted", name_ar="مقيد", is_active=True)
    role_viewer = Role(role_code="MASTER_VIEWER", name_en="Viewer", name_ar="عارض", is_active=True)
    db.add_all([role_no_access, role_viewer])
    db.flush()

    db.add(RolePermission(role_id=role_no_access.role_id, permission_id=p_other.permission_id))
    db.add(RolePermission(role_id=role_viewer.role_id, permission_id=p_view.permission_id))
    db.flush()

    restricted_user = User(
        username="mi_restricted",
        email="mi_restricted@example.com",
        hashed_password=hash_password("TestPass123!"),
        full_name="Restricted User",
        role="NO_MASTER_VIEW",
        role_id=role_no_access.role_id,
        is_active=True,
    )
    viewer_user = User(
        username="mi_viewer",
        email="mi_viewer@example.com",
        hashed_password=hash_password("TestPass123!"),
        full_name="Master Data Viewer",
        role="MASTER_VIEWER",
        role_id=role_viewer.role_id,
        is_active=True,
    )
    db.add_all([restricted_user, viewer_user])
    db.commit()
    db.refresh(restricted_user)
    db.refresh(viewer_user)

    app = FastAPI()
    app.include_router(master_items_router)

    def override_get_db():
        try:
            yield db
        finally:
            pass

    app.dependency_overrides[get_db] = override_get_db
    invalidate_permission_cache()

    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            yield client, db, restricted_user, viewer_user
    finally:
        app.dependency_overrides.clear()
        invalidate_permission_cache()
        db.close()
        engine.dispose()


def _seed_sample_items(db):
    tariff = CustomsTariff(
        tariff_id=501,
        hs_code="8415.82.00.10",
        hs_description="وحدات تكييف وتبريد صناعية",
        customs_duty_rate=5.0,
        vat_rate=14.0,
        schedule_tax_rate=8.0,
        requires_acid=True,
        requires_coo=True,
        requires_inspection=True,
        requires_decree_43=True,
        subject_to_goeic_inspection=True,
        regulatory_authority="GOEIC / الصناعة",
        is_active=True,
    )
    db.add(tariff)
    db.flush()

    item1 = MasterItem(
        item_code="CHILLER-50T",
        description_ar="وحدة تبريد مياه صناعية ٥٠ طن",
        description_en="50 Ton Industrial Water Chiller",
        tariff_id=501,
        default_uom="SET",
        default_pkg_type="Wooden Crate",
        cbm_per_unit=4.5,
        gross_weight_kg=1200.0,
        net_weight_kg=1100.0,
        last_customs_duty_pct=5.0,
        last_vat_pct=14.0,
        last_schedule_tax_pct=8.0,
        product_category="Machinery & Equipment",
        product_subcategory="HVAC",
        notes="يتطلب موافقة مسبقة",
        is_active=True,
    )
    item2 = MasterItem(
        item_code="VALVE-02",
        description_ar="صمام أمان نحاس",
        description_en="Brass Safety Valve",
        product_category="Spare Parts",
        is_active=False,
    )
    db.add_all([item1, item2])
    db.commit()


def test_master_items_exports_rbac(master_items_export_env):
    client, _db, restricted_user, viewer_user = master_items_export_env
    endpoints = (
        "/api/v1/master-items/export-csv",
        "/api/v1/master-items/export-excel",
        "/api/v1/master-items/export-pdf",
    )

    for path in endpoints:
        assert client.get(path).status_code == 401
        assert client.get(path, headers=_bearer(restricted_user)).status_code == 403
        assert client.get(f"{path}?lang=ar", headers=_bearer(viewer_user)).status_code == 200
        assert client.get(f"{path}?lang=en", headers=_bearer(viewer_user)).status_code == 200


def test_master_items_exports_empty_dataset(master_items_export_env):
    client, _db, _restricted, viewer = master_items_export_env
    headers = _bearer(viewer)

    csv_res = client.get("/api/v1/master-items/export-csv?lang=ar", headers=headers)
    assert csv_res.status_code == 200
    assert csv_res.content.startswith(b"\xef\xbb\xbf")
    csv_lines = csv_res.content.decode("utf-8-sig").splitlines()
    assert len(csv_lines) == 1
    assert "كود الصنف" in csv_lines[0]
    assert "بند التعريفة" in csv_lines[0]

    xlsx_res = client.get("/api/v1/master-items/export-excel?lang=en", headers=headers)
    assert xlsx_res.status_code == 200
    assert xlsx_res.content[:2] == b"PK"
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_res.content))
    ws = wb.active
    assert ws.max_row == 1
    assert ws.cell(row=1, column=1).value == "Item Code"

    pdf_res = client.get("/api/v1/master-items/export-pdf?lang=ar", headers=headers)
    assert pdf_res.status_code == 200
    assert pdf_res.content[:4] == b"%PDF"


def test_master_items_exports_include_arabic_hs_code_and_requirements(master_items_export_env):
    client, db, _restricted, viewer = master_items_export_env
    _seed_sample_items(db)
    headers = _bearer(viewer)

    # 1. CSV UTF-8 Arabic check
    csv_ar = client.get("/api/v1/master-items/export-csv?lang=ar", headers=headers)
    assert csv_ar.status_code == 200
    assert csv_ar.content.startswith(b"\xef\xbb\xbf")
    text_ar = csv_ar.content.decode("utf-8-sig")
    assert "CHILLER-50T" in text_ar
    assert "وحدة تبريد مياه صناعية ٥٠ طن" in text_ar
    assert "8415.82.00.10" in text_ar
    assert "GOEIC / الصناعة" in text_ar
    assert "VALVE-02" in text_ar

    # 2. Excel XLSX check (Arabic + English + HS code + import requirements)
    xlsx_en = client.get("/api/v1/master-items/export-excel?lang=en", headers=headers)
    assert xlsx_en.status_code == 200
    wb = openpyxl.load_workbook(io.BytesIO(xlsx_en.content))
    ws = wb.active
    header_row = [ws.cell(row=1, column=c).value for c in range(1, ws.max_column + 1)]
    assert "Item Code" in header_row
    assert "HS Code" in header_row
    assert "Requires ACID" in header_row
    assert "Requires COO" in header_row
    assert "Requires Inspection" in header_row
    assert "Decree 43" in header_row
    assert "GOEIC Inspection" in header_row
    assert "Regulatory Authority" in header_row

    # Sorted by item_code asc: CHILLER-50T then VALVE-02
    assert ws.cell(row=2, column=1).value == "CHILLER-50T"
    assert ws.cell(row=2, column=2).value == "وحدة تبريد مياه صناعية ٥٠ طن"
    assert ws.cell(row=2, column=header_row.index("HS Code") + 1).value == "8415.82.00.10"
    assert ws.cell(row=2, column=header_row.index("Requires ACID") + 1).value == "Yes"
    assert ws.cell(row=2, column=header_row.index("Requires COO") + 1).value == "Yes"
    assert ws.cell(row=2, column=header_row.index("Decree 43") + 1).value == "Yes"
    assert ws.cell(row=2, column=header_row.index("Regulatory Authority") + 1).value == "GOEIC / الصناعة"

    # Arabic XLSX sets RTL sheetView
    xlsx_ar = client.get("/api/v1/master-items/export-excel?lang=ar", headers=headers)
    wb_ar = openpyxl.load_workbook(io.BytesIO(xlsx_ar.content))
    assert wb_ar.active.views.sheetView[0].rightToLeft is True

    # 3. Filtering support (category & include_inactive)
    filtered_csv = client.get(
        "/api/v1/master-items/export-csv?lang=en&category=Machinery+%26+Equipment&include_inactive=false",
        headers=headers,
    )
    filtered_text = filtered_csv.content.decode("utf-8-sig")
    assert "CHILLER-50T" in filtered_text
    assert "VALVE-02" not in filtered_text

    # 4. PDF output
    pdf_ar = client.get("/api/v1/master-items/export-pdf?lang=ar", headers=headers)
    assert pdf_ar.status_code == 200
    assert "application/pdf" in pdf_ar.headers["content-type"]
    assert pdf_ar.content[:4] == b"%PDF"
