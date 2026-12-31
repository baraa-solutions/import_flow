import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base
from modules.demurrage_detention.schemas import DemurragePolicyCreate, DemurragePolicyUpdate
from modules.demurrage_detention.service import (
    create_demurrage_policy_service,
    update_demurrage_policy_service,
)


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


def test_duplicate_policy_create_rejected_409(db_session):
    p1 = DemurragePolicyCreate(
        carrier_name="Maersk Line",
        container_type="40HC",
        demurrage_free_days=14,
        detention_free_days=7,
        port_storage_free_days=5,
        port_storage_daily_rate_egp=250.0,
    )
    created = create_demurrage_policy_service(db_session, p1, user="tester")
    assert created.policy_id is not None

    # Exact duplicate
    p2 = DemurragePolicyCreate(
        carrier_name="maersk line",  # Case insensitive
        container_type="40hc",
        demurrage_free_days=21,
    )
    with pytest.raises(Exception) as exc_info:
        create_demurrage_policy_service(db_session, p2, user="tester")
    assert "409" in str(exc_info.value)
    assert "توجد بالفعل سياسة نشطة" in str(exc_info.value)


def test_policy_update_duplicate_rejected_409(db_session):
    p1 = create_demurrage_policy_service(
        db_session,
        DemurragePolicyCreate(carrier_name="MSC", container_type="20GP"),
        user="tester",
    )
    p2 = create_demurrage_policy_service(
        db_session,
        DemurragePolicyCreate(carrier_name="Hapag-Lloyd", container_type="20GP"),
        user="tester",
    )

    # Try updating p2 to have carrier="MSC"
    with pytest.raises(Exception) as exc_info:
        update_demurrage_policy_service(
            db_session,
            p2.policy_id,
            DemurragePolicyUpdate(carrier_name="MSC", version=p2.version),
            user="tester",
        )
    assert "409" in str(exc_info.value)

    # Self-update with same carrier should succeed
    updated = update_demurrage_policy_service(
        db_session,
        p1.policy_id,
        DemurragePolicyUpdate(carrier_name="MSC", notes="Updated notes", version=p1.version),
        user="tester",
    )
    assert updated.notes == "Updated notes"


def test_empty_tiers_on_update_rejected_422(db_session):
    p = create_demurrage_policy_service(
        db_session,
        DemurragePolicyCreate(carrier_name="CMA CGM", container_type="40HC"),
        user="tester",
    )

    with pytest.raises(Exception) as exc_info:
        update_demurrage_policy_service(
            db_session,
            p.policy_id,
            DemurragePolicyUpdate(demurrage_tiers=[], version=p.version),
            user="tester",
        )
    assert "422" in str(exc_info.value)
    assert "يجب إدخال شريحة واحدة على الأقل" in str(exc_info.value)

    with pytest.raises(Exception) as exc_info:
        update_demurrage_policy_service(
            db_session,
            p.policy_id,
            DemurragePolicyUpdate(detention_tiers=[], version=p.version),
            user="tester",
        )
    assert "422" in str(exc_info.value)
    assert "يجب إدخال شريحة واحدة على الأقل" in str(exc_info.value)


def test_negative_values_on_schema_update_rejected_422():
    # Negative port_storage_daily_rate_egp
    with pytest.raises(ValueError):
        DemurragePolicyUpdate(port_storage_daily_rate_egp=-100.0)

    # Negative free days
    with pytest.raises(ValueError):
        DemurragePolicyUpdate(demurrage_free_days=-5)

    with pytest.raises(ValueError):
        DemurragePolicyUpdate(detention_free_days=-1)

    with pytest.raises(ValueError):
        DemurragePolicyUpdate(port_storage_free_days=-1)


def test_reactivate_inactive_duplicate_rejected_409(db_session):
    p1 = create_demurrage_policy_service(
        db_session,
        DemurragePolicyCreate(carrier_name="ONE", container_type="40HC"),
        user="tester",
    )
    create_demurrage_policy_service(
        db_session,
        DemurragePolicyCreate(carrier_name="ONE", container_type="20GP"),
        user="tester",
    )
    # Deactivate p1
    p1 = update_demurrage_policy_service(
        db_session, p1.policy_id, DemurragePolicyUpdate(is_active=False, version=p1.version), user="tester"
    )

    # Now create another 40HC policy
    create_demurrage_policy_service(
        db_session,
        DemurragePolicyCreate(carrier_name="ONE", container_type="40HC"),
        user="tester",
    )

    # Trying to reactivate p1 now conflicts with p3
    with pytest.raises(Exception) as exc_info:
        update_demurrage_policy_service(
            db_session, p1.policy_id, DemurragePolicyUpdate(is_active=True, version=p1.version), user="tester"
        )
    assert "409" in str(exc_info.value)
