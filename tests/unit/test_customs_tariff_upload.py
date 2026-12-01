"""
Tests verifying synchronous CSV upload via POST /api/v1/customs-tariff/upload-excel.
"""
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main  # noqa: F401 - register all SQLAlchemy models
from database.database import Base, get_db
from modules.auth.router import get_current_user
from modules.customs_tariff import repository
from modules.customs_tariff.router import can_edit, customs_tariff_router
from modules.users.model import User


def _build_client(db):
    app = FastAPI()
    app.include_router(customs_tariff_router)
    dummy_user = User(user_id=1, username="admin", role="ADMIN", is_active=True)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: dummy_user
    app.dependency_overrides[can_edit.dependency] = lambda: dummy_user
    return TestClient(app)


def test_upload_customs_tariffs_valid_csv_succeeds():
    """Valid CSV uploaded to /api/v1/customs-tariff/upload-excel imports rows and returns 200."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = TestingSessionLocal()
    try:
        client = _build_client(db)
        csv_bytes = (
            "hs_code,hs_description,customs_duty_rate,vat_rate,customs_service_fee_rate\n"
            "8471.41.00,Portable automatic data processing machines,5.00,14.00,1.00\n"
        ).encode("utf-8")

        resp = client.post(
            "/api/v1/customs-tariff/upload-excel",
            files={"file": ("tariffs.csv", csv_bytes, "text/csv")},
        )
        assert resp.status_code == 200, resp.text
        body = resp.json()
        assert body["imported"] == 1
        assert body["errors"] == []

        saved = repository.get_tariff_by_hs_code(db, "8471.41.00")
        assert saved is not None
        assert float(saved.customs_duty_rate) == 5.00
        assert float(saved.vat_rate) == 14.00
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)
