"""
T23 tests: Same-day customs tariff updates without unique-constraint error,
_has_rate_change preventing spurious history rows, CT_TARIFF_RATE_MISSING, and CSV upload guards.
"""
from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import main  # noqa: F401 - register all SQLAlchemy models
from database.database import Base, get_db
from modules.auth.router import get_current_user
from modules.customs_tariff import repository
from modules.customs_tariff.model import CustomsTariff
from modules.customs_tariff.router import can_edit, customs_tariff_router
from modules.customs_tariff.schemas import (
    CustomsDutyEstimateRequest,
    CustomsTariffCreate,
    CustomsTariffUpdate,
    MultiItemCustomsEstimateLine,
    MultiItemCustomsEstimateRequest,
    TariffVerificationRequest,
)
from modules.customs_tariff.service import (
    bulk_import_tariffs_service,
    create_tariff_service,
    estimate_customs_duty_service,
    estimate_multi_item_customs_duty_service,
    update_tariff_service,
    verify_and_update_tariff_service,
)
from modules.users.model import User


@pytest.fixture
def db():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=engine)


def test_same_day_verify_updates_in_place_without_unique_constraint_error(db):
    """Two rate-changing verify calls on the same day update in place without IntegrityError."""
    hs = "8536.41.10"
    created = create_tariff_service(
        db,
        CustomsTariffCreate(
            hs_code=hs,
            hs_description="Relays same-day test",
            customs_duty_rate=Decimal("10.00"),
            vat_rate=Decimal("14.00"),
            customs_service_fee_rate=Decimal("1.00"),
            effective_from=date.today(),
        ),
    )

    first = verify_and_update_tariff_service(
        db,
        hs,
        TariffVerificationRequest(
            vat_rate=Decimal("10.00"),
            verified_by="auditor1",
            version=created.version,
        ),
    )
    assert first.tariff_id == created.tariff_id
    assert first.vat_rate == Decimal("10.00")

    second = verify_and_update_tariff_service(
        db,
        hs,
        TariffVerificationRequest(
            vat_rate=Decimal("5.00"),
            verified_by="auditor2",
            version=first.version,
        ),
    )
    assert second.tariff_id == created.tariff_id
    assert second.vat_rate == Decimal("5.00")

    versions = repository.get_all_tariff_versions_by_hs_code(db, hs)
    assert len(versions) == 1
    assert versions[0].is_active is True


def test_archive_and_create_new_tariff_version_same_day_in_place(db):
    """Direct repository call with effective_date == current_tariff.effective_from updates in place."""
    hs = "8471.30.99"
    tariff = create_tariff_service(
        db,
        CustomsTariffCreate(
            hs_code=hs,
            hs_description="Tablets",
            customs_duty_rate=Decimal("5.00"),
            vat_rate=Decimal("14.00"),
            effective_from=date.today(),
        ),
    )
    updated = repository.archive_and_create_new_tariff_version(
        db,
        tariff,
        {"customs_duty_rate": Decimal("12.00"), "hs_description": "Updated Tablets"},
        effective_date=date.today(),
    )
    db.commit()
    assert updated.tariff_id == tariff.tariff_id
    assert updated.customs_duty_rate == Decimal("12.00")
    assert updated.hs_description == "Updated Tablets"
    assert len(repository.get_all_tariff_versions_by_hs_code(db, hs)) == 1


def test_has_rate_change_helper_and_no_spurious_history_row(db):
    """_has_rate_change detects any of the 6 rate fields (including None->val) and ignores metadata."""
    from modules.customs_tariff.service import _has_rate_change

    hs = "8504.40.10"
    past_date = date.today() - timedelta(days=15)
    tariff = CustomsTariff(
        hs_code=hs,
        hs_description="Static converters",
        customs_duty_rate=Decimal("5.00"),
        vat_rate=Decimal("14.00"),
        schedule_tax_rate=Decimal("0.00"),
        development_fee_rate=Decimal("0.00"),
        import_fee_rate=Decimal("0.00"),
        customs_service_fee_rate=Decimal("1.00"),
        effective_from=past_date,
        is_active=True,
    )
    db.add(tariff)
    db.commit()
    db.refresh(tariff)

    # Identical rates + metadata change -> _has_rate_change is False
    assert _has_rate_change(
        tariff,
        {
            "customs_duty_rate": Decimal("5.0"),
            "vat_rate": Decimal("14.0"),
            "hs_description": "Updated description",
        },
    ) is False

    # Changing customs_service_fee_rate alone -> _has_rate_change is True
    assert _has_rate_change(tariff, {"customs_service_fee_rate": Decimal("0.50")}) is True

    # Non-rate PUT update on past-dated tariff must NOT create a spurious history row
    updated = update_tariff_service(
        db,
        tariff.tariff_id,
        CustomsTariffUpdate(hs_description="Static converters updated", version=tariff.version),
    )
    assert updated.tariff_id == tariff.tariff_id
    assert len(repository.get_all_tariff_versions_by_hs_code(db, hs)) == 1

    # Non-rate verify on past-dated tariff must NOT create a spurious history row
    verified = verify_and_update_tariff_service(
        db,
        hs,
        TariffVerificationRequest(
            customs_duty_rate=Decimal("5.0"),
            vat_rate=Decimal("14.0"),
            source_url="https://www.nafeza.gov.eg/ar/tarrif?code=85044010",
            verified_by="reviewer",
            version=updated.version,
        ),
    )
    assert verified.tariff_id == tariff.tariff_id
    assert len(repository.get_all_tariff_versions_by_hs_code(db, hs)) == 1

    # Changing customs_service_fee_rate on past-dated tariff via verify DOES create a new version
    new_ver = verify_and_update_tariff_service(
        db,
        hs,
        TariffVerificationRequest(
            customs_service_fee_rate=Decimal("0.50"),
            verified_by="reviewer",
            version=verified.version,
        ),
    )
    assert new_ver.tariff_id != tariff.tariff_id
    assert new_ver.customs_service_fee_rate == Decimal("0.50")
    versions = repository.get_all_tariff_versions_by_hs_code(db, hs)
    assert len(versions) == 2


def test_missing_tariff_rate_raises_422_ct_tariff_rate_missing(db):
    """NULL customs_service_fee_rate (or other required rate) raises 422 CT_TARIFF_RATE_MISSING instead of 1.00 fallback."""
    hs = "8419.89.00"
    tariff = CustomsTariff(
        hs_code=hs,
        hs_description="Industrial heat exchangers",
        customs_duty_rate=Decimal("10.00"),
        vat_rate=Decimal("14.00"),
        schedule_tax_rate=Decimal("0.00"),
        development_fee_rate=Decimal("0.00"),
        import_fee_rate=Decimal("0.00"),
        customs_service_fee_rate=Decimal("1.00"),
        effective_from=date.today() - timedelta(days=5),
        is_active=True,
    )
    db.add(tariff)
    db.commit()
    db.refresh(tariff)

    # Simulate legacy/incomplete row with NULL customs_service_fee_rate
    tariff.customs_service_fee_rate = None

    with pytest.raises(HTTPException) as exc_single:
        estimate_customs_duty_service(
            db,
            CustomsDutyEstimateRequest(
                hs_code=hs,
                cif_value=Decimal("10000.00"),
                freight=Decimal("0.00"),
            ),
        )
    assert exc_single.value.status_code == 422
    assert exc_single.value.detail["code"] == "CT_TARIFF_RATE_MISSING"
    assert exc_single.value.detail["hs_code"] == hs

    with pytest.raises(HTTPException) as exc_multi:
        estimate_multi_item_customs_duty_service(
            db,
            MultiItemCustomsEstimateRequest(
                currency="EGP",
                exchange_rate=Decimal("1.00"),
                lines=[
                    MultiItemCustomsEstimateLine(
                        line_no=1,
                        hs_code=hs,
                        value_fc=Decimal("10000.00"),
                    )
                ],
            ),
        )
    assert exc_multi.value.status_code == 422
    assert exc_multi.value.detail["code"] == "CT_TARIFF_RATE_MISSING"
    assert exc_multi.value.detail["hs_code"] == hs


def test_multi_item_vat_rate_override_zero_is_honoured(db):
    hs = "3004.90.00"
    create_tariff_service(
        db,
        CustomsTariffCreate(
            hs_code=hs,
            hs_description="Medicaments",
            customs_duty_rate=Decimal("10.00"),
            vat_rate=Decimal("14.00"),
            customs_service_fee_rate=Decimal("1.00"),
        ),
    )
    res = estimate_multi_item_customs_duty_service(
        db,
        MultiItemCustomsEstimateRequest(
            currency="EGP",
            exchange_rate=Decimal("1.00"),
            insurance_egp=Decimal("0.00"),
            freight_egp=Decimal("0.00"),
            has_insurance_document=True,
            has_freight_document=True,
            cif_declared_total_egp=Decimal("10000.00"),
            vat_rate_override=Decimal("0.00"),
            lines=[
                MultiItemCustomsEstimateLine(
                    line_no=1,
                    hs_code=hs,
                    value_fc=Decimal("10000.00"),
                )
            ],
        ),
    )
    assert res.total_vat_egp == Decimal("0.00")
    assert res.lines[0].vat_rate == Decimal("0.00")


def test_csv_upload_rejects_bad_rates_and_non_csv_and_oversized(db):
    """Bulk CSV import rejects invalid rates as row errors and router enforces .csv and 5 MB limits."""
    csv_bytes = (
        "hs_code,hs_description,customs_duty_rate,vat_rate,customs_service_fee_rate\n"
        "8471.10.00,Good row,5.00,14.00,1.00\n"
        "8471.20.00,Bad VAT row,5.00,,1.00\n"
        "8471.30.00,Bad duty row,abc,14.00,1.00\n"
    ).encode("utf-8")

    res = bulk_import_tariffs_service(db, csv_bytes, "tariffs.csv")
    assert res["imported"] == 1
    assert len(res["errors"]) == 2
    assert repository.get_tariff_by_hs_code(db, "8471.20.00") is None
    assert repository.get_tariff_by_hs_code(db, "8471.30.00") is None

    app = FastAPI()
    app.include_router(customs_tariff_router)
    dummy_user = User(user_id=1, username="admin", role="ADMIN", is_active=True)
    app.dependency_overrides[get_db] = lambda: db
    app.dependency_overrides[get_current_user] = lambda: dummy_user
    app.dependency_overrides[can_edit.dependency] = lambda: dummy_user
    client = TestClient(app)

    bad_ext = client.post(
        "/api/v1/customs-tariff/upload-excel",
        files={"file": ("tariffs.xlsx", b"dummy", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert bad_ext.status_code == 415

    oversized = client.post(
        "/api/v1/customs-tariff/upload-excel",
        files={"file": ("big.csv", b"a" * (5 * 1024 * 1024 + 10), "text/csv")},
    )
    assert oversized.status_code == 413
