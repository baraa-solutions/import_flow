"""
Unit tests for Batch 5 Stage 2 — D18 Free Days Contract/Tariff & Anti-Double-Count
plus Alembic roundtrip f2a4b6c8d0e3 <-> a3b5c7d9e1f4.
"""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi import HTTPException
from sqlalchemy import create_engine, inspect as sa_inspect
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import database.models  # noqa: F401
from database.database import Base
from modules.bank_form4.model import CairoBankHoliday
from modules.container_tracking.model import ContainerDemurrageCharge, ContainerLifecycleUnit
from modules.container_tracking.schemas import ContainerDemurrageUpdate, ContainerLifecycleUnitCreate
from modules.container_tracking.service import ContainerTrackingService
from modules.demurrage_detention.free_days_calendar import (
    HOLIDAYS_EMPTY_WARNING_CODE,
    STATUS_CALCULATED,
    STATUS_UNDETERMINED,
    UNDETERMINED_LABEL_AR,
    count_chargeable_days,
    load_holidays_for_range,
    resolve_authoritative_free_days,
)
from modules.demurrage_detention.model import (
    Carrier,
    CarrierDemurrageRate,
    DemurragePolicy,
    DemurrageTracking,
)
from modules.demurrage_detention.schemas import ContainerItemInput, DemurrageTrackingCreate
from modules.demurrage_detention.service import create_demurrage_tracking_service
from modules.financial_settlement.landed_cost_engine_service import SettlementFx
from modules.financial_settlement.settlement_invoice_aggregators import aggregate_demurrage_invoices
from modules.freight_booking.model import ShipmentBooking
from modules.import_companies.model import ImportCompany
from modules.import_files.model import ImportFile
from modules.port_storage.model import PortStorageAccrual
from modules.port_storage.service import calculate_terminal_storage
from modules.suppliers.model import Supplier

REPO_ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    db = Session()
    try:
        yield db
    finally:
        db.close()
        engine.dispose()


def _seed_file(db, code: str = "IMP-D18-001"):
    company = ImportCompany(
        importer_name="El-Sorour D18 Co",
        country="Egypt",
        address="Cairo",
        importer_id=f"ID-{code}",
        importer_id_expiry=date(2030, 1, 1),
        vat_id=f"VAT-{code}",
        vat_id_expiry=date(2030, 1, 1),
        registration_number=f"REG-{code}",
        registration_expiry=date(2030, 1, 1),
    )
    supplier = Supplier(
        company_name=f"Supplier {code}",
        supplier_code=f"SUP-{code}",
        supplier_type="Manufacturer",
        registration_type="Commercial Registration",
        foreign_exporter_id=f"CN-{code}",
        foreign_exporter_country="China",
        foreign_exporter_country_code="CN",
        address="Shanghai",
    )
    db.add_all([company, supplier])
    db.flush()

    imp = ImportFile(
        import_file_code=code,
        company_id=company.company_id,
        company_name=company.importer_name,
        supplier_id=supplier.supplier_id,
        supplier_name=supplier.company_name,
        shipment_mode="SEA_FCL",
        status="Open",
        is_active=True,
    )
    db.add(imp)
    db.commit()
    db.refresh(imp)
    return imp


def test_count_chargeable_days_all_triggers_and_include_last_day():
    # Wed 2026-06-03 to Mon 2026-06-08 (6 calendar days inclusive)
    start = date(2026, 6, 3)
    end = date(2026, 6, 8)

    for trigger in ("DISCHARGE_DATE", "GATE_IN", "ATA"):
        res_inc = count_chargeable_days(
            start, end, 2, start_trigger=trigger, include_last_day=True, holiday_rule="CALENDAR_DAYS"
        )
        assert res_inc["status"] == STATUS_CALCULATED
        assert res_inc["total_elapsed_days"] == 6
        assert res_inc["chargeable_days"] == 4

        res_exc = count_chargeable_days(
            start, end, 2, start_trigger=trigger, include_last_day=False, holiday_rule="CALENDAR_DAYS"
        )
        assert res_exc["total_elapsed_days"] == 5
        assert res_exc["chargeable_days"] == 3

    # DAY_AFTER_DISCHARGE shifts start to 2026-06-04
    res_after = count_chargeable_days(
        start, end, 2, start_trigger="DAY_AFTER_DISCHARGE", include_last_day=True, holiday_rule="CALENDAR_DAYS"
    )
    assert res_after["total_elapsed_days"] == 5
    assert res_after["chargeable_days"] == 3


def test_count_chargeable_days_holiday_rules_reuse_cairo_bank_holidays(db_session):
    # Wed 2026-06-03 .. Mon 2026-06-08 includes Fri 06-05, Sat 06-06 (Egyptian weekend)
    start = date(2026, 6, 3)
    end = date(2026, 6, 8)

    # Empty year -> warning HOLIDAYS_CALENDAR_EMPTY_FOR_YEAR
    holidays_empty, empty_years = load_holidays_for_range(db_session, start, end)
    assert empty_years == [2026]
    res_warn = count_chargeable_days(
        start,
        end,
        0,
        start_trigger="DISCHARGE_DATE",
        include_last_day=True,
        holiday_rule="EXCLUDE_HOLIDAYS",
        holidays=holidays_empty,
        empty_holiday_years=empty_years,
    )
    assert res_warn["total_elapsed_days"] == 6
    assert any(w["code"] == HOLIDAYS_EMPTY_WARNING_CODE and w["year"] == 2026 for w in res_warn["warnings"])

    # Seed one CairoBankHoliday on Sun 2026-06-07
    db_session.add(
        CairoBankHoliday(
            holiday_date=date(2026, 6, 7),
            name_ar="عطلة اختبارية",
            name_en="Test Holiday",
            verification_status="CONFIRMED",
            is_active=True,
        )
    )
    db_session.commit()

    holidays, empty_years2 = load_holidays_for_range(db_session, start, end)
    assert empty_years2 == []

    # EXCLUDE_WEEKENDS -> 6 - 2 (Fri/Sat) = 4
    r_wk = count_chargeable_days(
        start, end, 1, start_trigger="DISCHARGE_DATE", include_last_day=True, holiday_rule="EXCLUDE_WEEKENDS", holidays=holidays, empty_holiday_years=empty_years2
    )
    assert r_wk["total_elapsed_days"] == 4
    assert r_wk["chargeable_days"] == 3

    # EXCLUDE_HOLIDAYS -> 6 - 1 (Sun holiday) = 5, no warning
    r_hol = count_chargeable_days(
        start, end, 1, start_trigger="DISCHARGE_DATE", include_last_day=True, holiday_rule="EXCLUDE_HOLIDAYS", holidays=holidays, empty_holiday_years=empty_years2
    )
    assert r_hol["total_elapsed_days"] == 5
    assert r_hol["chargeable_days"] == 4
    assert r_hol["warnings"] == []

    # EXCLUDE_BOTH -> 6 - 2 (Fri/Sat) - 1 (Sun holiday) = 3
    r_both = count_chargeable_days(
        start, end, 1, start_trigger="DISCHARGE_DATE", include_last_day=True, holiday_rule="EXCLUDE_BOTH", holidays=holidays, empty_holiday_years=empty_years2
    )
    assert r_both["total_elapsed_days"] == 3
    assert r_both["chargeable_days"] == 2
    assert r_both["warnings"] == []


def test_missing_free_days_terms_return_undetermined():
    res = count_chargeable_days(
        date(2026, 6, 1),
        date(2026, 6, 10),
        7,
        start_trigger=None,
        include_last_day=None,
        holiday_rule="CALENDAR_DAYS",
    )
    assert res["status"] == STATUS_UNDETERMINED
    assert res["status_label_ar"] == UNDETERMINED_LABEL_AR
    assert set(res["missing_terms"]) == {"free_days_start_trigger", "include_last_day"}
    assert res["chargeable_days"] is None


def test_resolve_authoritative_free_days_precedence(db_session):
    imp = _seed_file(db_session, "IMP-D18-AUTH")
    carrier = Carrier(carrier_code="MSC-T", carrier_name="MSC Test", is_active=True)
    db_session.add(carrier)
    db_session.flush()
    db_session.add(
        CarrierDemurrageRate(
            carrier_id=carrier.carrier_id,
            container_type="40ft High Cube",
            demurrage_free_days_standard=10,
            detention_free_days_standard=7,
            demurrage_tiers=[{"from_day": 1, "to_day": None, "rate_per_day": 50.0}],
            detention_tiers=[{"from_day": 1, "to_day": None, "rate_per_day": 40.0}],
            currency="USD",
            effective_date=date(2026, 1, 1),
            free_days_start_trigger="DAY_AFTER_DISCHARGE",
            include_last_day=True,
            holiday_rule="EXCLUDE_WEEKENDS",
            source_type="TARIFF",
            contract_reference="TRF-MSC-2026",
            is_active=True,
        )
    )
    db_session.add(
        ShipmentBooking(
            booking_code="BKG-D18-01",
            booking_confirmation_no="CNT-MSC-9988",
            import_file_id=imp.import_file_id,
            free_demurrage_days=14,
            status="Confirmed",
            is_active=True,
        )
    )
    db_session.commit()

    resolved = resolve_authoritative_free_days(
        db_session,
        import_file_id=imp.import_file_id,
        carrier_id=carrier.carrier_id,
        container_type="40ft High Cube",
        target_date=date(2026, 6, 1),
    )
    assert resolved["status"] == STATUS_CALCULATED
    assert resolved["source_type"] == "CONTRACT"
    assert resolved["free_days"] == 14
    assert resolved["contract_reference"] == "CNT-MSC-9988"
    assert resolved["free_days_start_trigger"] == "DAY_AFTER_DISCHARGE"
    assert resolved["holiday_rule"] == "EXCLUDE_WEEKENDS"


def test_port_storage_delegates_to_shared_calendar_and_preserves_legacy(db_session):
    # Legacy (no semantics): inclusive 2026-06-03..2026-06-08 = 6 days
    legacy = calculate_terminal_storage(
        "ACCHCO", "40ft", False, date(2026, 6, 3), date(2026, 6, 8), db=db_session
    )
    assert legacy.total_days == 6

    # With D18 semantics (EXCLUDE_WEEKENDS): 6 - 2 = 4 days
    contracted = calculate_terminal_storage(
        "ACCHCO",
        "40ft",
        False,
        date(2026, 6, 3),
        date(2026, 6, 8),
        db=db_session,
        start_trigger="DISCHARGE_DATE",
        include_last_day=True,
        holiday_rule="EXCLUDE_WEEKENDS",
    )
    assert contracted.total_days == 4


def test_anti_double_count_manual_vs_tracked_returns_409_and_settlement_dedups(db_session):
    imp = _seed_file(db_session, "IMP-D18-DEDUP")
    policy = DemurragePolicy(
        carrier_name="MSC",
        container_type="40ft High Cube",
        demurrage_free_days=5,
        detention_free_days=7,
        port_storage_free_days=5,
        currency="USD",
        port_storage_daily_rate_egp=250.0,
        is_active=True,
    )
    db_session.add(policy)
    db_session.commit()

    # 1. Create active tracked DemurrageTracking for container MSCU1234567
    trk = create_demurrage_tracking_service(
        db_session,
        DemurrageTrackingCreate(
            import_file_id=imp.import_file_id,
            carrier_name="MSC",
            bill_of_lading_no="BL-D18-001",
            port_name="Alexandria",
            discharge_date=date(2026, 5, 1),
            gate_out_date=date(2026, 5, 12),
            empty_return_date=date(2026, 5, 15),
            containers=[ContainerItemInput(container_no="MSCU1234567", container_type="40ft High Cube")],
            exchange_rate=50.0,
        ),
        user="ops",
    )
    assert trk.source_mode == "TRACKED"
    assert trk.total_demurrage_fx > 0
    assert trk.total_storage_egp > 0

    # 2. Manual ContainerDemurrageCharge with daily_demurrage_rate > 0 while active tracking exists -> 409
    svc = ContainerTrackingService(db_session)
    with pytest.raises(HTTPException) as exc_create:
        svc.create_container(
            ContainerLifecycleUnitCreate(
                container_number="MSCU1234567",
                shipment_id=imp.import_file_id,
                daily_demurrage_rate=75.0,
            )
        )
    assert exc_create.value.status_code == 409
    assert exc_create.value.detail["code"] == "DEMURRAGE_DUPLICATE_MANUAL_AND_TRACKED"

    # Creating unit with 0 rate succeeds, then updating demurrage settings -> 409
    unit = svc.create_container(
        ContainerLifecycleUnitCreate(
            container_number="MSCU1234567",
            shipment_id=imp.import_file_id,
            daily_demurrage_rate=0.0,
        )
    )
    with pytest.raises(HTTPException) as exc_upd:
        svc.update_demurrage_settings(unit.id, ContainerDemurrageUpdate(daily_demurrage_rate=80.0))
    assert exc_upd.value.status_code == 409
    assert exc_upd.value.detail["code"] == "DEMURRAGE_DUPLICATE_MANUAL_AND_TRACKED"

    # 3. Settlement aggregator excludes total_storage_egp when port_storage_accrual_id is set
    accrual = PortStorageAccrual(
        import_file_id=imp.import_file_id,
        terminal_code="ACCHCO",
        container_number="MSCU1234567",
        container_size_type="40ft",
        gate_in_date=date(2026, 5, 1),
        free_days_allowed=3,
        chargeable_days=8,
        storage_charges_egp=2400.0,
        total_port_storage_egp=2400.0,
        is_active=True,
    )
    db_session.add(accrual)
    db_session.flush()
    trk.port_storage_accrual_id = accrual.accrual_id
    db_session.commit()

    fx = SettlementFx(db_session)
    invoices = aggregate_demurrage_invoices(db_session, imp.import_file_id, fx)
    assert len(invoices) == 1
    expected_carrier_egp = round((trk.total_demurrage_fx + trk.total_detention_fx) * Decimal("50.0"), 2)
    assert invoices[0].amount_egp == float(expected_carrier_egp)
    # Storage was NOT double-counted on top of carrier FX!
    assert invoices[0].amount_egp < trk.total_cost_egp


def test_batch5b_alembic_roundtrip(tmp_path):
    db_file = tmp_path / "batch5b_roundtrip.db"
    engine = create_engine(f"sqlite:///{db_file.as_posix()}")
    Base.metadata.create_all(bind=engine)

    # Seed one legacy row before downgrade to confirm data preservation
    Session = sessionmaker(bind=engine)
    sess = Session()
    sess.add(
        DemurrageTracking(
            tracking_code="DND-2026-0099",
            carrier_name="MSC",
            bill_of_lading_no="BL-RT-01",
            port_name="Alexandria",
            discharge_date=date(2026, 5, 1),
            containers=[],
            ancillary_fees=[],
            currency="USD",
            exchange_rate=50.0,
        )
    )
    sess.commit()
    sess.close()

    with engine.begin() as conn:
        cfg = Config(str(REPO_ROOT / "alembic.ini"))
        cfg.set_main_option("script_location", str(REPO_ROOT / "alembic"))
        cfg.attributes["connection"] = conn
        cfg.attributes["configure_logger"] = False

        command.stamp(cfg, "a3b5c7d9e1f4")
        # a3b5c7d9e1f4 -> f2a4b6c8d0e3
        command.downgrade(cfg, "f2a4b6c8d0e3")
        insp_down = sa_inspect(conn)
        assert "arrival_date_source" not in {c["name"] for c in insp_down.get_columns("demurrage_trackings")}
        assert "port_storage_accrual_id" not in {c["name"] for c in insp_down.get_columns("demurrage_trackings")}
        assert "eta_override_reason" not in {c["name"] for c in insp_down.get_columns("shipment_bookings")}
        assert "free_days_start_trigger" not in {c["name"] for c in insp_down.get_columns("carrier_demurrage_rates")}
        assert "holiday_rule" not in {c["name"] for c in insp_down.get_columns("terminal_storage_rates")}
        assert "source_type" not in {c["name"] for c in insp_down.get_columns("demurrage_policies")}

        # f2a4b6c8d0e3 -> a3b5c7d9e1f4 (twice for idempotency)
        command.upgrade(cfg, "a3b5c7d9e1f4")
        command.upgrade(cfg, "a3b5c7d9e1f4")
        insp_up = sa_inspect(conn)
        dt_cols = {c["name"] for c in insp_up.get_columns("demurrage_trackings")}
        assert {
            "arrival_date_source",
            "arrival_is_estimated",
            "arrival_override_reason",
            "arrival_overridden_by",
            "arrival_overridden_at",
            "source_mode",
            "linked_container_charge_id",
            "port_storage_accrual_id",
        } <= dt_cols
        assert "eta_override_reason" in {c["name"] for c in insp_up.get_columns("shipment_bookings")}
        for tbl in ("carrier_demurrage_rates", "terminal_storage_rates", "demurrage_policies"):
            cols = {c["name"] for c in insp_up.get_columns(tbl)}
            assert {
                "free_days_start_trigger",
                "include_last_day",
                "holiday_rule",
                "source_type",
                "contract_reference",
            } <= cols

        # Existing legacy row preserved intact
        row = conn.exec_driver_sql(
            "SELECT tracking_code, carrier_name FROM demurrage_trackings WHERE tracking_code='DND-2026-0099'"
        ).fetchone()
        assert row == ("DND-2026-0099", "MSC")

        # Real metadata column-parity check across ALL 5 modified tables after upgrade
        for table_name in (
            "demurrage_trackings",
            "shipment_bookings",
            "carrier_demurrage_rates",
            "terminal_storage_rates",
            "demurrage_policies",
        ):
            migrated_cols = {c["name"] for c in insp_up.get_columns(table_name)}
            model_cols = {c.name for c in Base.metadata.tables[table_name].columns}
            missing = model_cols - migrated_cols
            assert not missing, f"Schema drift on {table_name}: missing {sorted(missing)}"

    engine.dispose()


def test_review_fixes_rename_late_accrual_ancillary_enum_and_invalid_terms(db_session):
    from pydantic import ValidationError
    from modules.demurrage_detention.schemas import (
        CarrierDemurrageRateCreate,
        DemurragePolicyCreate,
        DemurragePolicyUpdate,
        TerminalStorageRateCreate,
    )
    from modules.demurrage_detention.service import create_demurrage_policy_service, update_demurrage_policy_service
    from modules.container_tracking.schemas import ContainerLifecycleUnitUpdate
    from modules.port_storage.schemas import PortStorageAccrualCreate
    from modules.port_storage.service import create_storage_accrual_service

    # HIGH #4: invalid enums rejected with ValidationError (HTTP 422)
    with pytest.raises(ValidationError):
        DemurragePolicyCreate(carrier_name="MSC", container_type="40ft", free_days_start_trigger="BAD_TRIGGER")
    with pytest.raises(ValidationError):
        TerminalStorageRateCreate(
            container_type="40ft", free_days=5, currency="USD", effective_date=date(2026, 1, 1), holiday_rule="BAD_RULE"
        )
    with pytest.raises(ValidationError):
        CarrierDemurrageRateCreate(
            container_type="40ft",
            demurrage_free_days_standard=7,
            detention_free_days_standard=7,
            currency="USD",
            effective_date=date(2026, 1, 1),
            source_type="BAD_SOURCE",
        )

    # LOW #12: explicit JSON null clears nullable D18 columns on update_policy
    pol = create_demurrage_policy_service(
        db_session,
        DemurragePolicyCreate(
            carrier_name="CMA",
            container_type="40ft High Cube",
            demurrage_free_days=7,
            detention_free_days=7,
            port_storage_free_days=5,
            port_storage_daily_rate_egp=200.0,
            free_days_start_trigger="DISCHARGE_DATE",
            include_last_day=True,
            holiday_rule="CALENDAR_DAYS",
            source_type="CONTRACT",
            contract_reference="CTR-01",
        ),
        user="ops",
    )
    cleared = update_demurrage_policy_service(
        db_session,
        pol.policy_id,
        DemurragePolicyUpdate(free_days_start_trigger=None, contract_reference=None, version=pol.version),
        user="ops",
    )
    assert cleared.free_days_start_trigger is None
    assert cleared.contract_reference is None
    assert cleared.holiday_rule == "CALENDAR_DAYS"  # omitted field preserved

    # MEDIUM #9: partially configured / invalid semantics in calculate_terminal_storage -> 422 (no silent fallback)
    with pytest.raises(HTTPException) as exc_terms:
        calculate_terminal_storage(
            "ACCHCO", "40ft", False, date(2026, 6, 3), date(2026, 6, 8), db=db_session, start_trigger="DISCHARGE_DATE"
        )
    assert exc_terms.value.status_code == 422

    # HIGH #2 + #3: rename blocked (409), late PortStorageAccrual back-links, ancillary preserved, zero-cost doesn't poison dedup
    imp = _seed_file(db_session, "IMP-D18-REVFIX")
    svc = ContainerTrackingService(db_session)
    unit = svc.create_container(
        ContainerLifecycleUnitCreate(
            container_number="CSQU1111111",
            shipment_id=imp.import_file_id,
            daily_demurrage_rate=50.0,
        )
    )
    trk = DemurrageTracking(
        tracking_code="DND-2026-7701",
        import_file_id=imp.import_file_id,
        carrier_name="CMA",
        bill_of_lading_no="BL-REV-1",
        port_name="Alexandria",
        discharge_date=date(2026, 5, 1),
        containers=[{"container_no": "MSCU9999999", "container_type": "40ft High Cube"}],
        ancillary_fees=[{"fee_type": "SCAN", "amount_egp": 400.0}],
        total_demurrage_fx=100.0,
        total_detention_fx=0.0,
        total_storage_egp=2000.0,
        total_cost_egp=7400.0,  # 5000 FX + 2000 storage + 400 ancillary
        currency="USD",
        exchange_rate=50.0,
        source_mode="TRACKED",
        is_active=True,
    )
    # Newer zero-cost row for same container must NOT poison seen keys
    zero_trk = DemurrageTracking(
        tracking_code="DND-2026-7702",
        import_file_id=imp.import_file_id,
        carrier_name="CMA",
        bill_of_lading_no="BL-REV-2",
        port_name="Alexandria",
        discharge_date=date(2026, 5, 2),
        containers=[{"container_no": "MSCU9999999", "container_type": "40ft High Cube"}],
        ancillary_fees=[],
        total_demurrage_fx=0.0,
        total_detention_fx=0.0,
        total_storage_egp=0.0,
        total_cost_egp=0.0,
        currency="USD",
        exchange_rate=50.0,
        source_mode="TRACKED",
        is_active=True,
    )
    db_session.add_all([trk, zero_trk])
    db_session.commit()

    # Renaming CSQU1111111 (has rate=50) -> MSCU9999999 (tracked) raises 409
    with pytest.raises(HTTPException) as exc_rename:
        svc.update_container(unit.id, ContainerLifecycleUnitUpdate(container_number="MSCU9999999", version=unit.version))
    assert exc_rename.value.status_code == 409
    assert exc_rename.value.detail["code"] == "DEMURRAGE_DUPLICATE_MANUAL_AND_TRACKED"

    # Late PortStorageAccrual creation auto-back-links existing DemurrageTracking
    accrual = create_storage_accrual_service(
        db_session,
        PortStorageAccrualCreate(
            import_file_id=imp.import_file_id,
            terminal_code="ACCHCO",
            container_number="MSCU9999999",
            container_size_type="40ft",
            gate_in_date=date(2026, 5, 1),
            gate_out_date=date(2026, 5, 10),
        ),
        user="ops",
    )
    db_session.refresh(trk)
    assert trk.port_storage_accrual_id == accrual.accrual_id

    # Settlement aggregator preserves 400 EGP ancillary fee (7400 - 2000 = 5400) and emits row despite newer zero_trk
    fx = SettlementFx(db_session)
    invoices = aggregate_demurrage_invoices(db_session, imp.import_file_id, fx)
    assert len(invoices) == 1
    assert invoices[0].invoice_no == "DND-DND-2026-7701"
    assert invoices[0].amount_egp == 5400.0


def test_partial_container_overlap_and_partial_storage_accrual_preserved(db_session):
    imp = _seed_file(db_session, "IMP-D18-PARTIAL")

    # Older tracking covers [CONT_A, CONT_B] with per-container breakdowns:
    # CONT_A: 100 USD (5000 EGP) + 1000 EGP storage = 6000 EGP
    # CONT_B:  80 USD (4000 EGP) +  750 EGP storage = 4750 EGP
    # Total:  180 USD (9000 EGP) + 1750 EGP storage = 10750 EGP
    older = DemurrageTracking(
        tracking_code="DND-2026-8801",
        import_file_id=imp.import_file_id,
        carrier_name="MSC",
        bill_of_lading_no="BL-PART-OLD",
        port_name="Alexandria",
        discharge_date=date(2026, 5, 1),
        containers=[
            {
                "container_no": "CONT_A",
                "container_type": "40ft",
                "demurrage_fx": 100.0,
                "detention_fx": 0.0,
                "storage_egp": 1000.0,
                "total_egp": 6000.0,
            },
            {
                "container_no": "CONT_B",
                "container_type": "40ft",
                "demurrage_fx": 80.0,
                "detention_fx": 0.0,
                "storage_egp": 750.0,
                "total_egp": 4750.0,
            },
        ],
        ancillary_fees=[],
        total_demurrage_fx=180.0,
        total_detention_fx=0.0,
        total_storage_egp=1750.0,
        total_cost_egp=10750.0,
        currency="USD",
        exchange_rate=50.0,
        source_mode="TRACKED",
        is_active=True,
    )
    # Newer tracking supersedes CONT_A only:
    # CONT_A: 120 USD (6000 EGP) + 1200 EGP storage = 7200 EGP
    newer = DemurrageTracking(
        tracking_code="DND-2026-8802",
        import_file_id=imp.import_file_id,
        carrier_name="MSC",
        bill_of_lading_no="BL-PART-NEW",
        port_name="Alexandria",
        discharge_date=date(2026, 5, 1),
        containers=[
            {
                "container_no": "CONT_A",
                "container_type": "40ft",
                "demurrage_fx": 120.0,
                "detention_fx": 0.0,
                "storage_egp": 1200.0,
                "total_egp": 7200.0,
            },
        ],
        ancillary_fees=[],
        total_demurrage_fx=120.0,
        total_detention_fx=0.0,
        total_storage_egp=1200.0,
        total_cost_egp=7200.0,
        currency="USD",
        exchange_rate=50.0,
        source_mode="TRACKED",
        is_active=True,
    )
    db_session.add_all([older, newer])
    db_session.commit()

    fx = SettlementFx(db_session)
    invoices = aggregate_demurrage_invoices(db_session, imp.import_file_id, fx)
    by_no = {inv.invoice_no: inv for inv in invoices}
    assert set(by_no.keys()) == {"DND-DND-2026-8802", "DND-DND-2026-8801"}
    # Newer CONT_A counted once (full 7200 EGP)
    assert by_no["DND-DND-2026-8802"].amount_fc == 120.0
    assert by_no["DND-DND-2026-8802"].amount_egp == 7200.0
    # Older preserves CONT_B ONLY (80 USD / 4750 EGP) — CONT_A not double-counted
    assert by_no["DND-DND-2026-8801"].amount_fc == 80.0
    assert by_no["DND-DND-2026-8801"].amount_egp == 4750.0

    # Stale back-link on older pointing to CONT_A's accrual must NOT wipe CONT_B's unaccrued 750 EGP storage
    accrual_old_a = PortStorageAccrual(
        import_file_id=imp.import_file_id,
        terminal_code="ACCHCO",
        container_number="CONT_A",
        container_size_type="40ft",
        gate_in_date=date(2026, 5, 1),
        free_days_allowed=3,
        chargeable_days=5,
        storage_charges_egp=1200.0,
        total_port_storage_egp=1200.0,
        is_active=True,
    )
    db_session.add(accrual_old_a)
    db_session.flush()
    older.port_storage_accrual_id = accrual_old_a.accrual_id
    db_session.commit()

    invoices_stale = aggregate_demurrage_invoices(db_session, imp.import_file_id, fx)
    by_no_stale = {inv.invoice_no: inv for inv in invoices_stale}
    # Newer CONT_A strips its 1200 EGP storage -> 6000 EGP carrier FX only
    assert by_no_stale["DND-DND-2026-8802"].amount_egp == 6000.0
    # Older CONT_B keeps its unaccrued 750 EGP storage -> 4750 EGP (NOT 4000 EGP)
    assert by_no_stale["DND-DND-2026-8801"].amount_egp == 4750.0

    # Partial storage accrual: PortStorageAccrual exists for CONT_A only on a fresh file
    imp2 = _seed_file(db_session, "IMP-D18-PARTSTOR")
    mixed = DemurrageTracking(
        tracking_code="DND-2026-8803",
        import_file_id=imp2.import_file_id,
        carrier_name="MSC",
        bill_of_lading_no="BL-PART-STOR",
        port_name="Alexandria",
        discharge_date=date(2026, 5, 1),
        containers=[
            {"container_no": "CONT_A", "container_type": "40ft", "demurrage_fx": 50.0, "detention_fx": 0.0, "storage_egp": 1000.0},
            {"container_no": "CONT_B", "container_type": "40ft", "demurrage_fx": 50.0, "detention_fx": 0.0, "storage_egp": 750.0},
        ],
        ancillary_fees=[],
        total_demurrage_fx=100.0,
        total_detention_fx=0.0,
        total_storage_egp=1750.0,
        total_cost_egp=6750.0,  # 5000 FX + 1000 (A) + 750 (B)
        currency="USD",
        exchange_rate=50.0,
        source_mode="TRACKED",
        is_active=True,
    )
    accrual_a = PortStorageAccrual(
        import_file_id=imp2.import_file_id,
        terminal_code="ACCHCO",
        container_number="CONT_A",
        container_size_type="40ft",
        gate_in_date=date(2026, 5, 1),
        free_days_allowed=3,
        chargeable_days=5,
        storage_charges_egp=1000.0,
        total_port_storage_egp=1000.0,
        is_active=True,
    )
    db_session.add_all([mixed, accrual_a])
    db_session.commit()

    invoices2 = aggregate_demurrage_invoices(db_session, imp2.import_file_id, fx)
    assert len(invoices2) == 1
    # Only CONT_A's 1000 EGP storage subtracted -> 5000 FX + 750 (CONT_B storage) = 5750 EGP
    assert invoices2[0].amount_egp == 5750.0
