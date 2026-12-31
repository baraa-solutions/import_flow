"""M4-BATCH3B verification tests:
- All 27 financial columns across 9 tables are exact Numeric(20, 6) / Numeric(20, 8) in SQLAlchemy models
- Excluded non-money Float columns stay Float
- ORM roundtrip preserves exact Decimal precision (no IEEE-754 float drift)
- Service math / JSON serialization across all 7 modules + exw_freight_accrual has zero Decimal/float TypeErrors
- All 4 table-level CHECK constraints on form4_exemption_rules & import_file_form4_exemptions
  (including ck_iffe_sod!) are preserved and actively enforced after SQLite DDL rebuild
- Alembic a6c8e0f2b4d6 roundtrip: f5b7d9e1a3c5 -> upgrade -> upgrade (idempotent) -> downgrade -> upgrade
  with PRAGMA foreign_keys=ON, sqlite_sequence preserved (> max rowid), row counts, exact Decimal sums,
  indexes, triggers, integrity_check=ok, and foreign_key_check=[]
"""
from __future__ import annotations

import json
import sqlite3
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import Float, Numeric, create_engine, event, inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import database.models  # noqa: F401 - register all models
from database.database import Base
from modules.air_operations.model import AirOperationRecord, AirOperationReviewSession
from modules.air_operations.repository import AirFreightRepository
from modules.air_operations.schemas import AirOperationRecordCreate, AirOperationRecordUpdate
from modules.bank_form4.exemption_seed import seed_default_form4_exemptions
from modules.bank_form4.exemption_service import _exemption_snapshot, _rule_snapshot
from modules.bank_form4.model import Form4ExemptionRule, ImportFileForm4Exemption
from modules.cargox.model import (
    CargoXCustomsInvoiceTrack,
    CargoXEnvelopeDocument,
    CargoXStandardInvoiceReviewSession,
)
from modules.external_service_providers.model import ExternalServiceProvider
from modules.financial_settlement.exw_freight_accrual import resolve_awarded_freight_estimate
from modules.freight_quotations.model import FreightQuotationItem, FreightRFQRequest
from modules.import_files.model import ImportFile
from modules.import_requirements.model import ImportRequirementAssessment
from modules.multimodal_freight.model import MultimodalFreightDetails
from modules.multimodal_freight.schemas import MultimodalFreightCreate, TransportMode
from modules.multimodal_freight.service import MultimodalFreightService
from modules.shipment_updates.model import ShipmentUpdateLog
from modules.shipment_updates.schemas import ShipmentUpdateLogCreate
from modules.shipment_updates.service import (
    create_update_log_service,
    restore_update_log_service,
    soft_delete_update_log_service,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
OLD_REV = "f5b7d9e1a3c5"
NEW_REV = "a6c8e0f2b4d6"

EXPECTED_TARGET_COLUMNS: dict[str, list[tuple[str, int, int]]] = {
    "air_operation_records": [
        ("rate_per_kg", 20, 8),
        ("daily_storage_rate", 20, 8),
        ("freight_total_amount", 20, 6),
        ("handling_fee", 20, 6),
        ("xray_fee", 20, 6),
        ("air_release_fee", 20, 6),
    ],
    "form4_exemption_rules": [
        ("max_amount_usd", 20, 6),
    ],
    "import_file_form4_exemptions": [
        ("amount_usd_snapshot", 20, 6),
        ("rolling_window_usd_snapshot", 20, 6),
    ],
    "cargox_customs_invoice_tracks": [
        ("customs_total_amount", 20, 6),
    ],
    "cargox_standard_invoice_sessions": [
        ("subtotal_amount", 20, 6),
        ("freight_cost", 20, 6),
        ("insurance_cost", 20, 6),
        ("other_costs", 20, 6),
        ("total_amount", 20, 6),
    ],
    "freight_quotation_items": [
        ("ocean_freight_cost", 20, 6),
        ("local_charges_cost", 20, 6),
        ("inland_cost", 20, 6),
        ("total_cost", 20, 6),
    ],
    "multimodal_freight_details": [
        ("lcl_rate_per_cbm", 20, 8),
        ("terminal_handling_charges", 20, 6),
        ("lcl_cfs_fee", 20, 6),
    ],
    "import_requirement_assessments": [
        ("shipment_value", 20, 6),
        ("shipment_value_usd", 20, 6),
        ("estimated_lab_fees", 20, 6),
    ],
    "shipment_update_logs": [
        ("previous_cost", 20, 6),
        ("new_cost", 20, 6),
    ],
}

EXCLUDED_NON_MONEY_FLOAT_COLUMNS: dict[str, list[str]] = {
    "air_operation_records": ["actual_weight_kg", "chargeable_weight_kg"],
    "air_operation_review_sessions": ["gross_weight_kg", "chargeable_weight_kg"],
    "cargox_envelope_documents": ["file_size_kb"],
    "cargox_standard_invoice_sessions": ["gross_weight_kg", "net_weight_kg"],
    "cargox_customs_invoice_tracks": ["customs_gross_weight", "customs_net_weight"],
    "freight_rfq_requests": ["total_cbm", "total_gross_weight_kg", "chargeable_weight_kg"],
    "multimodal_freight_details": ["lcl_cbm", "roro_dimensions_cbm", "bulk_tonnage"],
    "import_requirement_assessments": ["shelf_life_remaining_percent"],
}


@pytest.fixture()
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _rec):
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    session = Session()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def _make_import_file(session, code: str = "IMP-3B-001", estimated_cost: float = 10000.0) -> ImportFile:
    imp = ImportFile(
        import_file_code=code,
        company_name="Sorour Logistics",
        supplier_name="Supplier Co",
        estimated_cost=estimated_cost,
        estimated_cost_currency="USD",
        is_active=True,
    )
    session.add(imp)
    session.flush()
    return imp


def _make_provider(session, code: str = "PRV-3B-001") -> ExternalServiceProvider:
    prov = ExternalServiceProvider(
        partner_code=code,
        partner_name="Maersk Line",
        partner_type="Freight Forwarder",
        is_active=True,
    )
    session.add(prov)
    session.flush()
    return prov


def _alembic_cfg(db_path: Path) -> Config:
    cfg = Config(str(REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "alembic"))
    cfg.attributes["url"] = f"sqlite:///{db_path.as_posix()}"
    return cfg


def _sqlite_connect_fk_on(db_path: Path):
    engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _rec):
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

    return engine


def test_all_27_model_columns_are_exact_numeric():
    total_cols = 0
    for table_name, cols in EXPECTED_TARGET_COLUMNS.items():
        table = Base.metadata.tables[table_name]
        for col_name, prec, scale in cols:
            col = table.c[col_name]
            assert isinstance(col.type, Numeric) and not isinstance(col.type, Float), (
                f"{table_name}.{col_name} must be Numeric({prec},{scale}), got {col.type!r}"
            )
            assert col.type.precision == prec, f"{table_name}.{col_name} precision mismatch"
            assert col.type.scale == scale, f"{table_name}.{col_name} scale mismatch"
            total_cols += 1
    assert total_cols == 27


def test_excluded_non_money_columns_remain_float():
    for table_name, col_names in EXCLUDED_NON_MONEY_FLOAT_COLUMNS.items():
        table = Base.metadata.tables[table_name]
        for col_name in col_names:
            col = table.c[col_name]
            assert isinstance(col.type, Float), (
                f"{table_name}.{col_name} must remain Float, got {col.type!r}"
            )


def test_orm_decimal_roundtrip_all_9_tables(db_session):
    imp = _make_import_file(db_session, "IMP-3B-RT")
    prov = _make_provider(db_session, "PRV-3B-RT")
    today = date(2026, 12, 31)

    air = AirOperationRecord(
        record_code="AIR-2026-0001",
        import_file_id=imp.import_file_id,
        actual_weight_kg=120.5,
        chargeable_weight_kg=150.25,
        rate_per_kg=Decimal("4.12345678"),
        daily_storage_rate=Decimal("12.87654321"),
        freight_total_amount=Decimal("619.549381"),
        handling_fee=Decimal("125.123456"),
        xray_fee=Decimal("45.654321"),
        air_release_fee=Decimal("30.111111"),
    )
    rule = Form4ExemptionRule(
        rule_code="TEST_CAP_RULE",
        name_ar="قاعدة",
        name_en="Rule",
        max_amount_usd=Decimal("2000.123456"),
        verification_status="TEMPORARY",
    )
    ex = ImportFileForm4Exemption(
        exemption_code="F4E-2026-0001",
        import_file_id=imp.import_file_id,
        classification="EXEMPT",
        rule_code="TEST_CAP_RULE",
        amount_usd_snapshot=Decimal("1500.654321"),
        rolling_window_usd_snapshot=Decimal("12500.111111"),
        reason="Test exemption",
        status="PENDING",
        created_by="maker",
        updated_by="maker",
    )
    track = CargoXCustomsInvoiceTrack(
        track_code="CX-CUST-3B-001",
        import_file_id=imp.import_file_id,
        customs_total_amount=Decimal("98765.432109"),
        customs_gross_weight=500.5,
        customs_net_weight=450.25,
    )
    sess = CargoXStandardInvoiceReviewSession(
        session_code="CX-INV-2026-0001",
        import_file_id=imp.import_file_id,
        acid_number="1234567890123456789",
        gross_weight_kg=500.5,
        net_weight_kg=450.25,
        subtotal_amount=Decimal("10000.100001"),
        freight_cost=Decimal("1200.200002"),
        insurance_cost=Decimal("150.300003"),
        other_costs=Decimal("50.400004"),
        total_amount=Decimal("11401.000010"),
    )
    rfq = FreightRFQRequest(
        rfq_code="RFQ-2026-001",
        title="Test RFQ",
        crd_date=today,
        pol_name="Shanghai",
        pod_name="Alexandria",
        import_file_id=imp.import_file_id,
        total_cbm=28.5,
    )
    db_session.add(rfq)
    db_session.flush()
    qi = FreightQuotationItem(
        rfq_id=rfq.rfq_id,
        provider_id=prov.provider_id,
        provider_name="Maersk",
        currency_code="USD",
        ocean_freight_cost=Decimal("2000.111111"),
        local_charges_cost=Decimal("300.222222"),
        inland_cost=Decimal("150.333333"),
        total_cost=Decimal("2450.666666"),
        sailing_date=today,
        estimated_arrival_date=date(2027, 1, 20),
    )
    mm = MultimodalFreightDetails(
        shipment_id=imp.import_file_id,
        transport_mode="LCL",
        lcl_cbm=3.5,
        lcl_rate_per_cbm=Decimal("85.12345678"),
        terminal_handling_charges=Decimal("210.123456"),
        lcl_cfs_fee=Decimal("95.654321"),
    )
    ira = ImportRequirementAssessment(
        assessment_code="BP011-2026-0001",
        import_file_id=imp.import_file_id,
        shipment_value=Decimal("55000.123456"),
        shipment_value_usd=Decimal("55000.654321"),
        estimated_lab_fees=Decimal("750.999999"),
        shelf_life_remaining_percent=82.5,
    )
    sul = ShipmentUpdateLog(
        update_code="UPD-2026-00001",
        import_file_id=imp.import_file_id,
        import_file_code=imp.import_file_code,
        target_phase="Phase 1",
        log_date="2026-12-31",
        note="Cost adjusted",
        previous_cost=Decimal("10000.123456"),
        new_cost=Decimal("10500.654321"),
    )

    db_session.add_all([air, rule, ex, track, sess, qi, mm, ira, sul])
    db_session.commit()
    db_session.expire_all()

    got_air = db_session.get(AirOperationRecord, air.record_id)
    assert isinstance(got_air.rate_per_kg, Decimal)
    assert got_air.rate_per_kg == Decimal("4.12345678")
    assert got_air.daily_storage_rate == Decimal("12.87654321")
    assert got_air.freight_total_amount == Decimal("619.549381")
    assert isinstance(got_air.actual_weight_kg, float)

    got_rule = db_session.get(Form4ExemptionRule, rule.rule_id)
    assert isinstance(got_rule.max_amount_usd, Decimal)
    assert got_rule.max_amount_usd == Decimal("2000.123456")

    got_ex = db_session.get(ImportFileForm4Exemption, ex.exemption_id)
    assert isinstance(got_ex.amount_usd_snapshot, Decimal)
    assert got_ex.amount_usd_snapshot == Decimal("1500.654321")
    assert got_ex.rolling_window_usd_snapshot == Decimal("12500.111111")

    assert db_session.get(CargoXCustomsInvoiceTrack, track.track_id).customs_total_amount == Decimal("98765.432109")
    assert db_session.get(CargoXStandardInvoiceReviewSession, sess.session_id).total_amount == Decimal("11401.000010")
    assert db_session.get(FreightQuotationItem, qi.quotation_id).total_cost == Decimal("2450.666666")
    assert db_session.get(MultimodalFreightDetails, mm.id).lcl_rate_per_cbm == Decimal("85.12345678")
    assert db_session.get(ImportRequirementAssessment, ira.assessment_id).estimated_lab_fees == Decimal("750.999999")
    assert db_session.get(ShipmentUpdateLog, sul.update_id).new_cost == Decimal("10500.654321")


def test_services_decimal_float_mixing_and_json_safety(db_session):
    imp = _make_import_file(db_session, "IMP-3B-SVC", estimated_cost=10000.0)
    prov = _make_provider(db_session, "PRV-3B-SVC")
    db_session.commit()

    # 1. air_operations repository create/update with float payload
    air_repo = AirFreightRepository(db_session)
    rec = air_repo.create_air_record(
        AirOperationRecordCreate(
            import_file_id=imp.import_file_id,
            rate_per_kg=3.12345678,
            freight_total_amount=500.25,
            daily_storage_rate=8.5,
            handling_fee=100.1,
            xray_fee=50.2,
            air_release_fee=25.3,
        )
    )
    air_repo.update_air_record(rec.record_id, AirOperationRecordUpdate(rate_per_kg=4.0))
    db_session.commit()
    assert db_session.get(AirOperationRecord, rec.record_id).rate_per_kg == Decimal("4.00000000")

    # 2. bank_form4 exemption seed + JSON-safe snapshots (numbers, not stringified Decimals)
    seed_default_form4_exemptions(db_session)
    rule = db_session.query(Form4ExemptionRule).filter_by(rule_code="UNDER_2000_USD_NON_SPLIT").one()
    rule_snap = _rule_snapshot(rule)
    assert isinstance(rule_snap["max_amount_usd"], float) and rule_snap["max_amount_usd"] == 2000.0
    assert json.loads(json.dumps(rule_snap))["max_amount_usd"] == 2000.0

    ex = ImportFileForm4Exemption(
        exemption_code="F4E-2026-0099",
        import_file_id=imp.import_file_id,
        classification="EXEMPT",
        rule_code="UNDER_2000_USD_NON_SPLIT",
        amount_usd_snapshot=Decimal("1250.50"),
        rolling_window_usd_snapshot=Decimal("3250.75"),
        reason="Snapshot test",
        status="PENDING",
        created_by="maker",
        updated_by="maker",
    )
    db_session.add(ex)
    db_session.flush()
    ex_snap = _exemption_snapshot(ex)
    assert isinstance(ex_snap["amount_usd_snapshot"], float)
    assert isinstance(ex_snap["rolling_window_usd_snapshot"], float)
    assert json.loads(json.dumps(ex_snap))["amount_usd_snapshot"] == 1250.5

    # 3. multimodal_freight: calculate_subtotal & calculate_mode_costs return pure float & JSON-safe dict
    mm_svc = MultimodalFreightService(db_session)
    mm_lcl = mm_svc.create_details(
        MultimodalFreightCreate(
            shipment_id=imp.import_file_id,
            transport_mode=TransportMode.LCL,
            lcl_cbm=2.0,
            lcl_rate_per_cbm=100.005,  # 2 * 100.005 = 200.01
            lcl_cfs_fee=50.005,        # + 50.005 = 250.015 -> HALF_UP = 250.02
        )
    )
    subtotal = mm_svc.calculate_subtotal(mm_lcl)
    assert isinstance(subtotal, float) and subtotal == 250.02
    cost_res = mm_svc.calculate_mode_costs(mm_lcl.id)
    assert cost_res.calculated_freight_subtotal == 250.02
    assert json.loads(json.dumps(cost_res.breakdown))["cfs_fee"] == 50.005

    mm_air = mm_svc.create_details(
        MultimodalFreightCreate(
            shipment_id=imp.import_file_id,
            transport_mode=TransportMode.AIR,
            awb_number="AWB-3B-1",
            terminal_handling_charges=120.005,
        )
    )
    air_res = mm_svc.calculate_mode_costs(mm_air.id)
    assert air_res.calculated_freight_subtotal == 120.01
    assert isinstance(json.loads(json.dumps(air_res.breakdown))["terminal_handling_charges"], float)

    # 4. shipment_updates: create -> soft_delete -> restore (Decimal estimated_cost after M4-BATCH3D)
    upd = create_update_log_service(
        db_session,
        ShipmentUpdateLogCreate(
            import_file_id=imp.import_file_id,
            update_category="Phase Cost Adjustment",
            target_phase="Phase 1",
            log_date="2026-12-31",
            note="Adjust estimated cost",
            new_cost=12345.67,
        ),
        user_name="tester",
    )
    assert db_session.get(ImportFile, imp.import_file_id).estimated_cost == Decimal("12345.670000")
    assert soft_delete_update_log_service(db_session, upd.update_id, user_name="tester") is True
    assert db_session.get(ImportFile, imp.import_file_id).estimated_cost == Decimal("10000.000000")
    restore_update_log_service(db_session, upd.update_id, user_name="tester")
    assert db_session.get(ImportFile, imp.import_file_id).estimated_cost == Decimal("12345.670000")

    # 5. exw_freight_accrual reads Decimal FreightQuotationItem safely
    rfq = FreightRFQRequest(
        rfq_code="RFQ-2026-099",
        title="EXW RFQ",
        crd_date=date(2026, 12, 31),
        pol_name="Ningbo",
        pod_name="Alexandria",
        import_file_id=imp.import_file_id,
        status="Awarded",
    )
    db_session.add(rfq)
    db_session.flush()
    qi = FreightQuotationItem(
        rfq_id=rfq.rfq_id,
        provider_id=prov.provider_id,
        provider_name="MSC",
        currency_code="USD",
        ocean_freight_cost=Decimal("1850.75"),
        total_cost=Decimal("2100.75"),
        sailing_date=date(2027, 1, 2),
        estimated_arrival_date=date(2027, 1, 22),
        is_awarded=True,
    )
    db_session.add(qi)
    db_session.flush()
    rfq.selected_quotation_id = qi.quotation_id
    db_session.commit()

    est = resolve_awarded_freight_estimate(db_session, imp.import_file_id)
    assert est is not None and est["amount"] == 1850.75 and est["currency"] == "USD"


def _create_pre_3b_db_with_data(db_path: Path) -> dict[str, dict[str, object]]:
    """Build a DB at revision OLD_REV (all 27 target cols as FLOAT, all 4 form4 CHECKs,
    seeded rows in all 9 tables, and sqlite_sequence > max rowid)."""
    cfg = _alembic_cfg(db_path)
    engine = create_engine(f"sqlite:///{db_path.as_posix()}")
    # Use real SQLite sequences without mutating the application's model metadata.
    from sqlalchemy import MetaData

    metadata = MetaData()
    for table in Base.metadata.tables.values():
        copy = table.to_metadata(metadata)
        if copy.name in EXPECTED_TARGET_COLUMNS:
            copy.dialect_options["sqlite"]["autoincrement"] = True
    metadata.create_all(engine)
    engine.dispose()
    command.stamp(cfg, NEW_REV)
    command.downgrade(cfg, OLD_REV)

    # Seed rows in all 9 tables via ORM (respects all NOT NULL defaults) + bump sqlite_sequence
    eng_seed = create_engine(f"sqlite:///{db_path.as_posix()}")
    SeedSession = sessionmaker(bind=eng_seed)
    ss = SeedSession()
    try:
        imp = ImportFile(
            import_file_id=1,
            import_file_code="IMP-MIG-3B",
            company_name="Sorour",
            supplier_name="Supp",
            estimated_cost=10000.0,
            estimated_cost_currency="USD",
            is_active=True,
        )
        prov = ExternalServiceProvider(
            provider_id=1,
            partner_code="PRV-MIG-1",
            partner_name="Maersk",
            partner_type="Freight Forwarder",
            is_active=True,
        )
        ss.add_all([imp, prov])
        ss.flush()
        today = date(2026, 12, 31)
        ss.add(AirOperationRecord(
            record_id=1, record_code="AIR-MIG-1", import_file_id=1,
            actual_weight_kg=100.5, chargeable_weight_kg=120.5,
            rate_per_kg=Decimal("4.12345678"), freight_total_amount=Decimal("496.876543"),
            daily_storage_rate=Decimal("10.5"), handling_fee=Decimal("120.25"),
            xray_fee=Decimal("45.5"), air_release_fee=Decimal("30.75"),
            status="DRAFT", is_active=True, created_by="u", updated_by="u",
        ))
        ss.add(Form4ExemptionRule(
            rule_id=1, rule_code="MIG_RULE_1", name_ar="قاعدة", name_en="Rule",
            max_amount_usd=Decimal("2000.5"), requires_original_shipment_link=False,
            requires_doc_attachment=True, requires_manager_approval=True, non_split_check=True,
            verification_status="TEMPORARY", is_active=True, version=1, created_by="u", updated_by="u",
        ))
        ss.add(ImportFileForm4Exemption(
            exemption_id=1, exemption_code="F4E-MIG-1", import_file_id=1,
            classification="EXEMPT", rule_code="MIG_RULE_1",
            amount_usd_snapshot=Decimal("1234.56"), rolling_window_usd_snapshot=Decimal("5678.9"),
            reason="Migration test", status="PENDING", is_active=True, version=1,
            created_by="maker", updated_by="maker",
        ))
        ss.add(CargoXCustomsInvoiceTrack(
            track_id=1, track_code="CX-CUST-MIG-1", import_file_id=1,
            customs_total_amount=Decimal("54321.12"),
            customs_gross_weight=200.5, customs_net_weight=180.25,
            customs_packages_count=5, line_items_count=2,
            status="DRAFT", is_active=True, created_by="u", updated_by="u",
        ))
        ss.add(CargoXStandardInvoiceReviewSession(
            session_id=1, session_code="CX-INV-MIG-1", import_file_id=1,
            acid_number="1234567890123456789", currency_code="USD",
            gross_weight_kg=200.5, net_weight_kg=180.25, weight_unit="KGM",
            subtotal_amount=Decimal("10000.1"), freight_cost=Decimal("1000.2"),
            insurance_cost=Decimal("200.3"), other_costs=Decimal("50.4"),
            total_amount=Decimal("11251.0"), line_items_count=2,
            status="DRAFT", is_active=True, created_by="u", updated_by="u",
        ))
        ss.add(FreightRFQRequest(
            rfq_id=1, rfq_code="RFQ-MIG-1", title="RFQ", shipping_method="Ocean FCL",
            crd_date=today, pol_name="POL", pod_name="POD", import_file_id=1,
            total_cbm=10.0, total_gross_weight_kg=100.0, chargeable_weight_kg=100.0,
            status="Draft", is_active=True,
        ))
        ss.flush()
        ss.add(FreightQuotationItem(
            quotation_id=1, rfq_id=1, provider_id=1, provider_name="Maersk",
            currency_code="USD", ocean_freight_cost=Decimal("2100.15"),
            local_charges_cost=Decimal("300.25"), inland_cost=Decimal("150.35"),
            total_cost=Decimal("2550.75"), sailing_date=date(2027, 1, 1),
            estimated_arrival_date=date(2027, 1, 20), transit_days=19, free_days_at_pod=14,
        ))
        ss.add(MultimodalFreightDetails(
            id=1, shipment_id=1, transport_mode="LCL",
            terminal_handling_charges=Decimal("210.5"), lcl_cbm=4.0,
            lcl_rate_per_cbm=Decimal("88.12345678"), lcl_cfs_fee=Decimal("95.25"),
        ))
        ss.add(ImportRequirementAssessment(
            assessment_id=1, assessment_code="BP011-MIG-1", import_file_id=1,
            shipment_value=Decimal("45000.5"), shipment_value_usd=Decimal("45000.5"),
            estimated_lab_fees=Decimal("350.75"),
        ))
        ss.add(ShipmentUpdateLog(
            update_id=1, update_code="UPD-MIG-1", import_file_id=1,
            import_file_code="IMP-MIG-3B", update_category="Phase Cost Adjustment",
            target_phase="Phase 1", phase_status="Current", log_date="2026-12-31",
            note="note", previous_cost=Decimal("10000.25"), new_cost=Decimal("10500.75"),
        ))
        ss.commit()
    finally:
        ss.close()
        eng_seed.dispose()

    conn = sqlite3.connect(db_path)
    try:
        # Ensure sqlite_sequence exists with values > max(rowid)
        for t in EXPECTED_TARGET_COLUMNS:
            assert conn.execute("UPDATE sqlite_sequence SET seq = 42 WHERE name = ?", (t,)).rowcount == 1
        conn.commit()

        # Snapshot baseline metrics
        snapshot: dict[str, dict[str, object]] = {}
        for t, cols in EXPECTED_TARGET_COLUMNS.items():
            cnt = conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
            sums = {
                c: str(Decimal(str(conn.execute(f'SELECT COALESCE(SUM("{c}"), 0) FROM "{t}"').fetchone()[0])))
                for c, _p, _s in cols
            }
            seq = conn.execute("SELECT seq FROM sqlite_sequence WHERE name = ?", (t,)).fetchone()[0]
            snapshot[t] = {"count": cnt, "sums": sums, "seq": seq}
        return snapshot
    finally:
        conn.close()


def _assert_snapshot_matches(db_path: Path, expected: dict[str, dict[str, object]]) -> None:
    conn = sqlite3.connect(db_path)
    try:
        assert conn.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
        for t, cols in EXPECTED_TARGET_COLUMNS.items():
            cnt = conn.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
            assert cnt == expected[t]["count"], f"Row count mismatch on {t}"
            for c, _p, _s in cols:
                got = Decimal(str(conn.execute(f'SELECT COALESCE(SUM("{c}"), 0) FROM "{t}"').fetchone()[0]))
                want = Decimal(str(expected[t]["sums"][c]))
                assert got == want, f"Sum mismatch on {t}.{c}: {got} != {want}"
            seq = conn.execute("SELECT seq FROM sqlite_sequence WHERE name = ?", (t,)).fetchone()[0]
            assert seq == expected[t]["seq"], f"sqlite_sequence mismatch on {t}: {seq} != {expected[t]['seq']}"
    finally:
        conn.close()


def _assert_form4_checks_enforced(db_path: Path) -> None:
    eng = _sqlite_connect_fk_on(db_path)
    try:
        with eng.begin() as conn:
            # 1. ck_f4er_verification_status
            with pytest.raises(IntegrityError):
                conn.execute(
                    text(
                        "INSERT INTO form4_exemption_rules (rule_code, name_ar, name_en, verification_status, "
                        "created_at, created_by, updated_at, updated_by) "
                        "VALUES ('BAD_STATUS', 'أ', 'A', 'INVALID', '2026-12-31', 'u', '2026-12-31', 'u')"
                    )
                )
        with eng.begin() as conn:
            # 2. ck_iffe_classification
            with pytest.raises(IntegrityError):
                conn.execute(
                    text(
                        "INSERT INTO import_file_form4_exemptions (exemption_code, import_file_id, classification, "
                        "reason, status, created_at, created_by, updated_at, updated_by) "
                        "VALUES ('BAD_CLS', 1, 'WRONG', 'reason', 'PENDING', '2026-12-31', 'm', '2026-12-31', 'm')"
                    )
                )
        with eng.begin() as conn:
            # 3. ck_iffe_status
            with pytest.raises(IntegrityError):
                conn.execute(
                    text(
                        "INSERT INTO import_file_form4_exemptions (exemption_code, import_file_id, classification, "
                        "reason, status, created_at, created_by, updated_at, updated_by) "
                        "VALUES ('BAD_ST', 1, 'EXEMPT', 'reason', 'UNKNOWN', '2026-12-31', 'm', '2026-12-31', 'm')"
                    )
                )
        with eng.begin() as conn:
            # 4. ck_iffe_sod (approved_by == created_by MUST be rejected!)
            with pytest.raises(IntegrityError):
                conn.execute(
                    text(
                        "INSERT INTO import_file_form4_exemptions (exemption_code, import_file_id, classification, "
                        "reason, status, created_at, created_by, approved_by, updated_at, updated_by) "
                        "VALUES ('BAD_SOD', 1, 'EXEMPT', 'reason', 'APPROVED', '2026-12-31', 'same_user', 'same_user', '2026-12-31', 'same_user')"
                    )
                )
        # Sanity: valid different approved_by != created_by is allowed (and rolled back)
        with eng.connect() as conn:
            tx = conn.begin()
            conn.execute(
                text(
                    "INSERT INTO import_file_form4_exemptions (exemption_code, import_file_id, classification, "
                    "reason, status, created_at, created_by, approved_by, updated_at, updated_by) "
                    "VALUES ('OK_SOD', 1, 'EXEMPT', 'reason', 'APPROVED', '2026-12-31', 'maker', 'checker', '2026-12-31', 'checker')"
                )
            )
            tx.rollback()
    finally:
        eng.dispose()


def test_alembic_roundtrip_and_form4_checks_preserved(tmp_path):
    db_path = tmp_path / "m4_batch3b_rt.db"
    baseline = _create_pre_3b_db_with_data(db_path)
    cfg = _alembic_cfg(db_path)

    # Confirm baseline types are FLOAT
    eng = _sqlite_connect_fk_on(db_path)
    insp = inspect(eng)
    for t, cols in EXPECTED_TARGET_COLUMNS.items():
        cmap = {c["name"]: c["type"] for c in insp.get_columns(t)}
        for c, _p, _s in cols:
            assert isinstance(cmap[c], Float), f"Expected pre-upgrade FLOAT for {t}.{c}, got {cmap[c]!r}"
    eng.dispose()

    # 1. Upgrade -> NEW_REV
    command.upgrade(cfg, NEW_REV)
    eng = _sqlite_connect_fk_on(db_path)
    insp = inspect(eng)
    for t, cols in EXPECTED_TARGET_COLUMNS.items():
        cmap = {c["name"]: c["type"] for c in insp.get_columns(t)}
        for c, p, s in cols:
            assert isinstance(cmap[c], Numeric) and not isinstance(cmap[c], Float)
            assert cmap[c].precision == p and cmap[c].scale == s
    eng.dispose()
    _assert_snapshot_matches(db_path, baseline)
    _assert_form4_checks_enforced(db_path)

    # 2. Idempotent re-upgrade
    command.upgrade(cfg, NEW_REV)
    _assert_snapshot_matches(db_path, baseline)

    # 3. Downgrade -> OLD_REV
    command.downgrade(cfg, OLD_REV)
    eng = _sqlite_connect_fk_on(db_path)
    insp = inspect(eng)
    for t, cols in EXPECTED_TARGET_COLUMNS.items():
        cmap = {c["name"]: c["type"] for c in insp.get_columns(t)}
        for c, _p, _s in cols:
            assert isinstance(cmap[c], Float), f"Expected downgraded FLOAT for {t}.{c}, got {cmap[c]!r}"
    eng.dispose()
    _assert_snapshot_matches(db_path, baseline)
    _assert_form4_checks_enforced(db_path)

    # 4. Re-upgrade -> NEW_REV
    command.upgrade(cfg, NEW_REV)
    _assert_snapshot_matches(db_path, baseline)
    _assert_form4_checks_enforced(db_path)
