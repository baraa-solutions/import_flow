"""
Regression tests for C2-T31-FIX: mapper-based primary key resolution in
modules/common/record_version.py.
"""
from __future__ import annotations

import os
import tempfile
from datetime import date
from pathlib import Path
from types import SimpleNamespace
from typing import Generator

import pytest
from fastapi import HTTPException
from sqlalchemy import Column, Integer, String, create_engine, event, inspect, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from database.database import Base
from modules.common.record_version import (
    bump_version_only,
    get_primary_key_name,
    get_record_id,
    verify_and_bump_version,
)
from modules.currencies.model import Currency, ExchangeRate
from modules.currencies.schemas import ExchangeRateCreate
from modules.currencies.service import CurrencyService
from modules.external_service_providers.model import ExternalServiceProvider
from modules.financial_settlement.model import LandedCostSettlementRecord
from modules.financial_settlement.schemas import FinancialSettlementUpdate
from modules.financial_settlement.settlement_crud_service import update_settlement_service
from modules.import_files.model import ImportFile
from modules.logistics_invoices.model import LogisticsServiceInvoice


@pytest.fixture
def isolated_wal_db() -> Generator[tuple[sessionmaker, object, str], None, None]:
    fd, db_path = tempfile.mkstemp(suffix="_c2_t31_fix_pk.db")
    os.close(fd)

    engine = create_engine(f"sqlite:///{db_path}", connect_args={"timeout": 15})
    with engine.connect() as conn:
        conn.execute(text("PRAGMA journal_mode=WAL;"))
        conn.execute(text("PRAGMA busy_timeout=5000;"))
        conn.commit()

    Base.metadata.create_all(engine)
    sm = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    yield sm, engine, db_path

    engine.dispose()
    for ext in ("", "-wal", "-shm"):
        f = Path(f"{db_path}{ext}")
        if f.exists():
            try:
                f.unlink()
            except OSError:
                pass


@pytest.fixture
def pk_db(isolated_wal_db: tuple[sessionmaker, object, str]) -> Generator[Session, None, None]:
    sm, _, _ = isolated_wal_db
    session = sm()
    try:
        yield session
    finally:
        session.close()


def test_pk_mapper_matches_all_five_core_models():
    """All 5 core optimistic-locking models resolve get_primary_key_name from mapper.primary_key."""
    models = (
        ImportFile,
        LandedCostSettlementRecord,
        LogisticsServiceInvoice,
        Currency,
        ExchangeRate,
    )
    for model_cls in models:
        expected_pk = inspect(model_cls).primary_key[0].key
        instance = model_cls()
        assert get_primary_key_name(instance) == expected_pk, (
            f"{model_cls.__name__}: expected PK '{expected_pk}', got '{get_primary_key_name(instance)}'"
        )


def test_pk_resolution_import_file_invoice_and_currency(pk_db: Session):
    """ImportFile, LogisticsServiceInvoice, and Currency use their mapper primary keys and IDs."""
    curr = Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", version=1)
    pk_db.add(curr)
    imp = ImportFile(
        import_file_code="IF-PK-001",
        company_name="PK Test Co",
        supplier_name="PK Test Sup",
        shipment_mode="Sea FCL",
        version=1,
    )
    pk_db.add(imp)
    partner = ExternalServiceProvider(
        partner_code="PRV-PK-001",
        partner_name="Maersk",
        partner_type="Shipping Line",
        is_active=True,
    )
    pk_db.add(partner)
    pk_db.flush()

    inv = LogisticsServiceInvoice(
        invoice_code="LSI-PK-001",
        shipment_id=imp.import_file_id,
        partner_id=partner.provider_id,
        partner_type="freight",
        partner_name="Maersk",
        invoice_number="INV-PK-1",
        status="DRAFT",
        version=1,
    )
    pk_db.add(inv)
    pk_db.commit()

    assert get_primary_key_name(imp) == inspect(ImportFile).primary_key[0].key == "import_file_id"
    assert get_record_id(imp) == imp.import_file_id

    assert get_primary_key_name(inv) == inspect(LogisticsServiceInvoice).primary_key[0].key == "invoice_id"
    assert get_record_id(inv) == inv.invoice_id

    assert get_primary_key_name(curr) == inspect(Currency).primary_key[0].key == "currency_id"
    assert get_record_id(curr) == curr.currency_id


def test_exchange_rate_cas_updates_only_target_rate_same_currency(pk_db: Session):
    """Updating one ExchangeRate via CAS must bump only that rate_id, leaving sibling rates untouched."""
    curr = Currency(currency_code="EUR", currency_name="Euro", currency_symbol="€", version=1)
    pk_db.add(curr)
    pk_db.flush()

    # Ensure currency_id != rate_id values or multiple rates sharing currency_id
    rate_one = ExchangeRate(
        currency_id=curr.currency_id,
        effective_date=date(2026, 11, 1),
        commercial_rate=51.0,
        customs_rate=50.5,
        is_active=True,
        version=1,
    )
    rate_two = ExchangeRate(
        currency_id=curr.currency_id,
        effective_date=date(2026, 11, 2),
        commercial_rate=52.0,
        customs_rate=51.5,
        is_active=True,
        version=1,
    )
    pk_db.add_all([rate_one, rate_two])
    pk_db.commit()
    pk_db.refresh(rate_one)
    pk_db.refresh(rate_two)

    assert get_record_id(rate_one) == rate_one.rate_id
    assert get_record_id(rate_two) == rate_two.rate_id

    # Replace only rate_one (2026-11-01) with version=1 via CurrencyService
    svc = CurrencyService(pk_db)
    svc.add_exchange_rate(
        ExchangeRateCreate(
            currency_id=curr.currency_id,
            effective_date=date(2026, 11, 1),
            commercial_rate=51.25,
            customs_rate=50.75,
            replace=True,
            version=1,
        )
    )

    pk_db.expire_all()
    refreshed_one = pk_db.query(ExchangeRate).filter(ExchangeRate.rate_id == rate_one.rate_id).first()
    refreshed_two = pk_db.query(ExchangeRate).filter(ExchangeRate.rate_id == rate_two.rate_id).first()

    assert refreshed_one is not None and refreshed_one.version == 2
    assert refreshed_two is not None and refreshed_two.version == 1, (
        f"Sibling rate_id={rate_two.rate_id} version was mutated to {refreshed_two.version}"
    )


def test_exchange_rate_bump_version_only_isolates_target_row(pk_db: Session):
    """bump_version_only on one ExchangeRate must not alter other active or inactive rates of the same currency."""
    curr = Currency(currency_code="GBP", currency_name="Pound", currency_symbol="£", version=1)
    pk_db.add(curr)
    pk_db.flush()

    inactive_rate = ExchangeRate(
        currency_id=curr.currency_id,
        effective_date=date(2026, 10, 1),
        commercial_rate=60.0,
        customs_rate=59.5,
        is_active=False,
        version=1,
    )
    active_target = ExchangeRate(
        currency_id=curr.currency_id,
        effective_date=date(2026, 10, 2),
        commercial_rate=61.0,
        customs_rate=60.5,
        is_active=True,
        version=1,
    )
    active_sibling = ExchangeRate(
        currency_id=curr.currency_id,
        effective_date=date(2026, 10, 3),
        commercial_rate=62.0,
        customs_rate=61.5,
        is_active=True,
        version=1,
    )
    pk_db.add_all([inactive_rate, active_target, active_sibling])
    pk_db.commit()
    pk_db.refresh(inactive_rate)
    pk_db.refresh(active_target)
    pk_db.refresh(active_sibling)

    new_ver = bump_version_only(active_target, table_name="exchange_rates", db=pk_db)
    pk_db.commit()
    assert new_ver == 2

    pk_db.expire_all()
    assert pk_db.query(ExchangeRate).filter(ExchangeRate.rate_id == active_target.rate_id).first().version == 2
    assert pk_db.query(ExchangeRate).filter(ExchangeRate.rate_id == inactive_rate.rate_id).first().version == 1
    assert pk_db.query(ExchangeRate).filter(ExchangeRate.rate_id == active_sibling.rate_id).first().version == 1


def test_exchange_rate_cas_works_on_inactive_row_by_rate_id(pk_db: Session):
    """Removing the is_active workaround allows verify_and_bump_version to CAS-update a rate by rate_id."""
    curr = Currency(currency_code="CHF", currency_name="Swiss Franc", currency_symbol="CHF", version=1)
    pk_db.add(curr)
    pk_db.flush()

    inactive_rate = ExchangeRate(
        currency_id=curr.currency_id,
        effective_date=date(2026, 10, 10),
        commercial_rate=55.0,
        customs_rate=54.5,
        is_active=False,
        version=1,
    )
    active_rate = ExchangeRate(
        currency_id=curr.currency_id,
        effective_date=date(2026, 10, 11),
        commercial_rate=56.0,
        customs_rate=55.5,
        is_active=True,
        version=1,
    )
    pk_db.add_all([inactive_rate, active_rate])
    pk_db.commit()
    pk_db.refresh(inactive_rate)
    pk_db.refresh(active_rate)

    new_v = verify_and_bump_version(inactive_rate, expected_version=1, table_name="exchange_rates", db=pk_db)
    pk_db.commit()
    assert new_v == 2

    pk_db.expire_all()
    assert pk_db.query(ExchangeRate).filter(ExchangeRate.rate_id == inactive_rate.rate_id).first().version == 2
    assert pk_db.query(ExchangeRate).filter(ExchangeRate.rate_id == active_rate.rate_id).first().version == 1


def test_settlement_cas_and_bump_isolate_same_import_file(pk_db: Session):
    """Two settlements on the same import_file_id (one soft-deleted) must stay isolated on CAS and bump."""
    imp = ImportFile(
        import_file_code="IF-SETTLE-ISO-01",
        company_name="Settle Co",
        supplier_name="Settle Sup",
        shipment_mode="Sea FCL",
        version=1,
    )
    pk_db.add(imp)
    pk_db.flush()

    deleted_settlement = LandedCostSettlementRecord(
        settlement_code="LCS-ISO-OLD",
        import_file_id=imp.import_file_id,
        incoterm_code="FOB",
        status="Draft",
        is_active=False,
        version=1,
    )
    active_settlement = LandedCostSettlementRecord(
        settlement_code="LCS-ISO-ACT",
        import_file_id=imp.import_file_id,
        incoterm_code="FOB",
        status="Draft",
        is_active=True,
        version=1,
    )
    pk_db.add_all([deleted_settlement, active_settlement])
    pk_db.commit()
    pk_db.refresh(deleted_settlement)
    pk_db.refresh(active_settlement)

    assert get_record_id(deleted_settlement) == deleted_settlement.settlement_id
    assert get_record_id(active_settlement) == active_settlement.settlement_id
    assert deleted_settlement.settlement_id != imp.import_file_id or active_settlement.settlement_id != imp.import_file_id

    # CAS via update_settlement_service on active_settlement
    updated = update_settlement_service(
        pk_db,
        active_settlement.settlement_id,
        FinancialSettlementUpdate(notes="Isolated CAS update", version=1),
    )
    assert updated.version == 2

    pk_db.expire_all()
    assert pk_db.query(LandedCostSettlementRecord).filter(
        LandedCostSettlementRecord.settlement_id == deleted_settlement.settlement_id
    ).first().version == 1

    # bump_version_only on active_settlement
    bumped_v = bump_version_only(active_settlement, table_name="financial_settlement_records", db=pk_db)
    pk_db.commit()
    assert bumped_v == 3

    pk_db.expire_all()
    assert pk_db.query(LandedCostSettlementRecord).filter(
        LandedCostSettlementRecord.settlement_id == deleted_settlement.settlement_id
    ).first().version == 1


def test_unmapped_object_fallback_and_composite_pk_rejection():
    """Unmapped objects fall back to the legacy attribute list; composite PKs raise explicitly."""
    unmapped = SimpleNamespace(rate_id=42, version=1)
    assert get_primary_key_name(unmapped) == "rate_id"
    assert get_record_id(unmapped) == 42

    class _LocalBase(DeclarativeBase):
        pass

    class _CompositeModel(_LocalBase):
        __tablename__ = "tmp_composite_items"
        tenant_id = Column(Integer, primary_key=True)
        item_code = Column(String(20), primary_key=True)
        version = Column(Integer, default=1)

    comp = _CompositeModel(tenant_id=7, item_code="A1", version=1)
    with pytest.raises(ValueError, match="Composite primary key"):
        get_primary_key_name(comp)
    assert get_record_id(comp) == (7, "A1")


def test_sql_update_echo_uses_primary_key_for_single_row(isolated_wal_db: tuple[sessionmaker, object, str]):
    """Inspect emitted SQL statements to confirm UPDATEs filter strictly by the table's real PK."""
    sm, engine, _ = isolated_wal_db
    db = sm()
    statements: list[str] = []

    def _capture_sql(conn, cursor, statement, parameters, context, executemany):
        if statement.lstrip().upper().startswith("UPDATE "):
            statements.append(statement)

    event.listen(engine, "before_cursor_execute", _capture_sql)
    try:
        curr = Currency(currency_code="SAR", currency_name="Saudi Riyal", currency_symbol="SAR", version=1)
        db.add(curr)
        db.flush()
        rate = ExchangeRate(
            currency_id=curr.currency_id,
            effective_date=date(2026, 12, 1),
            commercial_rate=13.0,
            customs_rate=13.0,
            is_active=True,
            version=1,
        )
        db.add(rate)
        imp = ImportFile(
            import_file_code="IF-SQL-01",
            company_name="SQL Co",
            supplier_name="SQL Sup",
            shipment_mode="Sea FCL",
            version=1,
        )
        db.add(imp)
        db.flush()
        settlement = LandedCostSettlementRecord(
            settlement_code="LCS-SQL-01",
            import_file_id=imp.import_file_id,
            incoterm_code="FOB",
            status="Draft",
            is_active=True,
            version=1,
        )
        db.add(settlement)
        db.commit()

        statements.clear()
        verify_and_bump_version(rate, expected_version=1, table_name="exchange_rates", db=db)
        cas_updates = [s for s in statements if "UPDATE " in s.upper()]
        assert len(cas_updates) == 1, cas_updates
        assert "exchange_rates" in cas_updates[0]
        assert "rate_id" in cas_updates[0]
        assert "currency_id" not in cas_updates[0]

        statements.clear()
        bump_version_only(settlement, table_name="financial_settlement_records", db=db)
        bump_updates = [s for s in statements if "UPDATE " in s.upper()]
        assert len(bump_updates) == 1, bump_updates
        assert "financial_settlement_records" in bump_updates[0]
        assert "settlement_id" in bump_updates[0]
        assert "import_file_id" not in bump_updates[0]
        db.commit()
    finally:
        event.remove(engine, "before_cursor_execute", _capture_sql)
        db.close()


def test_operational_error_database_locked_retries_once_and_maps_to_409(pk_db: Session):
    """database is locked retries once and raises HTTP 409 RECORD_VERSION_CONFLICT instead of 500."""
    curr = Currency(currency_code="KWD", currency_name="Kuwaiti Dinar", currency_symbol="KD", version=1)
    pk_db.add(curr)
    pk_db.commit()
    pk_db.refresh(curr)

    class _LockedQueryProxy:
        def __init__(self, real_query, fail_times: int, exc_msg: str = "database is locked"):
            self._real_query = real_query
            self._state = {"remaining_fails": fail_times}
            self._exc_msg = exc_msg

        def filter(self, *args, **kwargs):
            self._real_query = self._real_query.filter(*args, **kwargs)
            return self

        def first(self):
            return self._real_query.first()

        def update(self, *args, **kwargs):
            if self._state["remaining_fails"] > 0:
                self._state["remaining_fails"] -= 1
                raise OperationalError("UPDATE currencies SET version=?", {}, Exception(self._exc_msg))
            return self._real_query.update(*args, **kwargs)

    class _SessionProxy:
        def __init__(self, real_db: Session, fail_times: int, exc_msg: str = "database is locked"):
            self._db = real_db
            self._fail_times = fail_times
            self._exc_msg = exc_msg
            self.rollback_calls = 0

        def query(self, *args, **kwargs):
            return _LockedQueryProxy(self._db.query(*args, **kwargs), self._fail_times, self._exc_msg)

        def refresh(self, *args, **kwargs):
            return self._db.refresh(*args, **kwargs)

        def rollback(self):
            self.rollback_calls += 1
            return self._db.rollback()

    # 1. Persistent lock -> verify_and_bump_version raises 409 RECORD_VERSION_CONFLICT
    persistent_cas_proxy = _SessionProxy(pk_db, fail_times=5)
    with pytest.raises(HTTPException) as cas_exc:
        verify_and_bump_version(curr, expected_version=1, table_name="currencies", db=persistent_cas_proxy)
    assert cas_exc.value.status_code == 409
    assert cas_exc.value.detail["code"] == "RECORD_VERSION_CONFLICT"
    assert persistent_cas_proxy.rollback_calls == 1

    # 2. Persistent lock -> bump_version_only raises 409 RECORD_VERSION_CONFLICT
    persistent_bump_proxy = _SessionProxy(pk_db, fail_times=5)
    with pytest.raises(HTTPException) as bump_exc:
        bump_version_only(curr, table_name="currencies", db=persistent_bump_proxy)
    assert bump_exc.value.status_code == 409
    assert bump_exc.value.detail["code"] == "RECORD_VERSION_CONFLICT"
    assert persistent_bump_proxy.rollback_calls == 1

    # 3. Single transient lock -> retry once succeeds and bumps version 1 -> 2
    shared_state = {"remaining_fails": 1}

    class _TransientSessionProxy(_SessionProxy):
        def query(self, *args, **kwargs):
            q = _LockedQueryProxy(self._db.query(*args, **kwargs), 0)
            q._state = shared_state
            return q

    new_v = verify_and_bump_version(curr, expected_version=1, table_name="currencies", db=_TransientSessionProxy(pk_db, 1))
    pk_db.commit()
    assert new_v == 2

    # 4. Non-lock OperationalError must NOT be masked as 409
    non_lock_proxy = _SessionProxy(pk_db, fail_times=5, exc_msg="no such column: bogus_col")
    with pytest.raises(OperationalError, match="bogus_col"):
        verify_and_bump_version(curr, expected_version=2, table_name="currencies", db=non_lock_proxy)


def test_env_example_documents_require_record_version_default_false(monkeypatch: pytest.MonkeyPatch):
    """REQUIRE_RECORD_VERSION=false is documented in .env.example and default behavior remains permissive."""
    from modules.common.record_version import is_record_version_required

    env_example = Path(__file__).resolve().parents[2] / ".env.example"
    content = env_example.read_text(encoding="utf-8")
    assert "REQUIRE_RECORD_VERSION=false" in content

    monkeypatch.delenv("REQUIRE_RECORD_VERSION", raising=False)
    assert is_record_version_required() is False

