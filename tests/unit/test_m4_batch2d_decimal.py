"""M4-BATCH2D (Wave 4) verification tests:
- All 36 RELEASE_BLOCKER columns across 12 tables are exact Numeric(p, s) in SQLAlchemy models
- Deferred & non-financial Float columns remain Float:
  - cargo_claims_and_reservations.claimed_amount
  - shipment_containers weight columns
  - split_shipment_allocations quantity columns
  (Note: form4_exemption_rules.max_amount_usd and import_file_form4_exemptions.* were
  subsequently migrated to Numeric(20, 6) in M4-BATCH3B / a6c8e0f2b4d6.)
- ORM roundtrip preserves exact Decimal precision (no IEEE-754 float drift)
- Service math across Wave 4 modules uses pure Decimal + explicit ROUND_HALF_UP (no Decimal/float TypeError,
  JSON-safe dispute_history serialization)
- Alembic e4a6c8d0f2b4 roundtrip: d3f5b7c9e1a3 -> upgrade -> upgrade (idempotent) -> downgrade -> upgrade
  with PRAGMA foreign_keys=ON, row counts, exact totals, indexes, triggers, sqlite_sequence,
  inline CHECK constraints, integrity_check=ok, and foreign_key_check=[]
"""
from __future__ import annotations

import importlib.util
import json
import os
import sqlite3
from datetime import date, datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from alembic.operations import Operations
from alembic.runtime.migration import MigrationContext
from sqlalchemy import Float, Numeric, create_engine, event, inspect, text
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import database.models  # noqa: F401 - register all models
from database.database import Base
from modules.bank_form4.model import (
    BankForm4Record,
    Form4ExemptionRule,
    ImportFileForm4Exemption,
)
from modules.bank_form4.schemas import BankForm4Create, BankForm4Update, DelayCostCalculation
from modules.bank_form4.service import BankForm4Service
from modules.container_deposit.model import ContainerDepositLedger
from modules.container_deposit.schemas import (
    ContainerCondition,
    ContainerDepositCreate,
    DisputeDeductionRequest,
    RecordDepositRefundRequest,
    RecordEIRReturnRequest,
)
from modules.container_deposit.service import ContainerDepositService
from modules.container_tracking.model import ContainerDemurrageCharge, ContainerLifecycleUnit
from modules.container_tracking.schemas import (
    ContainerDemurrageUpdate,
    ContainerLifecycleUnitCreate,
)
from modules.container_tracking.service import ContainerTrackingService
from modules.containers.model import ShipmentContainer
from modules.containers.service import get_container_ledger_service
from modules.customs_regimes.model import CustomsSpecialRegime
from modules.customs_regimes.schemas import (
    CustomsRegimeCreate,
    CustomsRegimeSettle,
    GuaranteeType,
    RegimeType,
)
from modules.customs_regimes.service import CustomsRegimesService
from modules.deposits_recovery.model import RefundableDeposit
from modules.deposits_recovery.schemas import RefundableDepositCreate, RefundSettlementRequest
from modules.deposits_recovery.service import RefundableDepositsService
from modules.import_files.model import ImportFile
from modules.legal_claims.model import CargoClaimAndReservation
from modules.legal_claims.schemas import ClaimType, DamageNature, LegalClaimCreate, LegalClaimSettle
from modules.legal_claims.service import LegalClaimsService
from modules.port_storage.model import PortStorageAccrual, PortTerminalRate
from modules.port_storage.repository import PortStorageRepository
from modules.port_storage.service import calculate_terminal_storage
from modules.reexport_protocol.model import ReexportDossier
from modules.reexport_protocol.schemas import (
    CreditNoteRequest,
    DutyDrawbackRequest,
    DutyDrawbackStatus,
    ReexportDossierCreate,
    SupplierCreditNoteStatus,
)
from modules.reexport_protocol.service import ReexportProtocolService
from modules.split_shipments.model import SplitShipmentAllocation
from modules.split_shipments.schemas import (
    BatchAllocationCreate,
    BatchAllocationItem,
    ProratedCostCalculationRequest,
    SplitShipmentAllocationCreate,
)
from modules.split_shipments.service import SplitShipmentService
from modules.split_shipments.validators import validate_quantities
from modules.trade_agreements.model import PreferentialOriginVerification
from modules.trade_agreements.schemas import (
    AgreementName,
    CertificateType,
    TradeAgreementCreate,
)
from modules.trade_agreements.service import TradeAgreementsService

REPO_ROOT = Path(__file__).resolve().parents[2]
OLD_REV = "d3f5b7c9e1a3"
NEW_REV = "e4a6c8d0f2b4"

EXPECTED_TARGET_COLUMNS: dict[str, list[tuple[str, int, int]]] = {
    "port_storage_accruals": [
        ("storage_charges_egp", 20, 6),
        ("reefer_plugging_charges_egp", 20, 6),
        ("xray_scan_fee_egp", 20, 6),
        ("scale_fee_egp", 20, 6),
        ("total_port_storage_egp", 20, 6),
        ("paid_amount_egp", 20, 6),
    ],
    "port_terminal_rates": [
        ("tier1_rate_per_day", 20, 8),
        ("tier2_rate_per_day", 20, 8),
        ("penal_rate_per_day", 20, 8),
        ("reefer_plugging_daily_fee", 20, 6),
        ("xray_scan_fee", 20, 6),
        ("scale_fee", 20, 6),
    ],
    "bank_form4_records": [
        ("fx_amount", 20, 6),
        ("daily_financing_cost", 20, 6),
        ("total_financing_delay_cost", 20, 6),
    ],
    "refundable_deposits_ledger": [
        ("deposit_amount", 20, 6),
        ("refunded_amount", 20, 6),
        ("deduction_amount", 20, 6),
    ],
    "container_deposit_ledgers": [
        ("deposit_amount_egp", 20, 6),
        ("deduction_amount_egp", 20, 6),
    ],
    "customs_special_regimes": [
        ("guarantee_amount", 20, 6),
        ("drawback_refund_amount", 20, 6),
    ],
    "reexport_dossiers": [
        ("duty_amount_refundable_egp", 20, 6),
        ("credit_note_amount_usd", 20, 6),
    ],
    "preferential_origin_verifications": [
        ("provisional_escrow_amount", 20, 6),
    ],
    "shipment_containers": [
        ("demurrage_cost_fx", 20, 6),
        ("detention_cost_fx", 20, 6),
        ("storage_cost_egp", 20, 6),
        ("total_cost_egp", 20, 6),
        ("individual_demurrage_cost", 20, 6),
    ],
    "container_demurrage_charges": [
        ("daily_demurrage_rate", 20, 8),
        ("total_demurrage_amount", 20, 6),
    ],
    "split_shipment_allocations": [
        ("allocation_ratio", 20, 8),
        ("prorated_customs_cost", 20, 6),
        ("prorated_freight_cost", 20, 6),
    ],
    "cargo_claims_and_reservations": [
        ("settled_amount", 20, 6),
    ],
}

DEFERRED_OR_NON_FINANCIAL_FLOAT_COLUMNS: dict[str, list[str]] = {
    # cargo_claims_and_reservations.claimed_amount migrated to Numeric(20, 6) in M4-BATCH3D / c8e0a2b4d6f8
    # form4_exemption_rules.max_amount_usd & import_file_form4_exemptions.* migrated to Numeric(20, 6) in M4-BATCH3B / a6c8e0f2b4d6
    "shipment_containers": ["tare_weight_kg", "net_weight_kg", "gross_weight_kg", "vgm_weight_kg"],
    "split_shipment_allocations": ["allocated_quantity", "total_item_quantity"],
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


def _make_import_file(session, code: str = "IMP-W4-001") -> ImportFile:
    imp = ImportFile(
        import_file_code=code,
        company_name="Sorour Logistics",
        supplier_name="Supplier Co",
        estimated_cost=10000.0,
        estimated_cost_currency="USD",
        is_active=True,
    )
    session.add(imp)
    session.flush()
    return imp


def _sqlite_connect_fk_on(db_path: Path):
    engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False},
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_conn, _rec):
        dbapi_conn.execute("PRAGMA foreign_keys=ON")

    return engine


def _alembic_cfg(db_path: Path) -> Config:
    cfg = Config(str(REPO_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(REPO_ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path.as_posix()}")
    return cfg


def test_all_36_model_columns_are_exact_numeric():
    total_cols = 0
    for table_name, expected_cols in EXPECTED_TARGET_COLUMNS.items():
        table = Base.metadata.tables[table_name]
        for col_name, prec, scale in expected_cols:
            col = table.c[col_name]
            assert isinstance(col.type, Numeric) and not isinstance(col.type, Float), (
                f"{table_name}.{col_name} must be Numeric({prec},{scale}), got {col.type!r}"
            )
            assert col.type.precision == prec, f"{table_name}.{col_name} precision mismatch"
            assert col.type.scale == scale, f"{table_name}.{col_name} scale mismatch"
            total_cols += 1
    assert total_cols == 36


def test_deferred_and_non_financial_columns_remain_float():
    for table_name, col_names in DEFERRED_OR_NON_FINANCIAL_FLOAT_COLUMNS.items():
        table = Base.metadata.tables[table_name]
        for col_name in col_names:
            col = table.c[col_name]
            assert isinstance(col.type, Float), (
                f"{table_name}.{col_name} must remain Float, got {col.type!r}"
            )


def test_orm_decimal_roundtrip_all_12_tables(db_session):
    imp = _make_import_file(db_session, "IMP-RT-001")
    today = date(2026, 12, 30)

    rate = PortTerminalRate(
        terminal_code="ACCHCO",
        terminal_name="ACCHCO",
        container_size="40ft",
        is_reefer=True,
        tier1_rate_per_day=Decimal("123.45678912"),
        tier2_rate_per_day=Decimal("234.56789123"),
        penal_rate_per_day=Decimal("345.67891234"),
        reefer_plugging_daily_fee=Decimal("500.123456"),
        xray_scan_fee=Decimal("350.654321"),
        scale_fee=Decimal("150.111111"),
        effective_date=today,
    )
    accrual = PortStorageAccrual(
        import_file_id=imp.import_file_id,
        terminal_code="ACCHCO",
        container_number="MSCU1234567",
        container_size_type="40ft",
        is_reefer=True,
        gate_in_date=today,
        storage_charges_egp=Decimal("1000.123456"),
        reefer_plugging_charges_egp=Decimal("2000.234567"),
        xray_scan_fee_egp=Decimal("350.345678"),
        scale_fee_egp=Decimal("150.456789"),
        total_port_storage_egp=Decimal("3501.160490"),
        paid_amount_egp=Decimal("3501.160490"),
    )
    f4 = BankForm4Record(
        import_file_id=imp.import_file_id,
        import_file_code=imp.import_file_code,
        bank_name="NBE",
        fx_amount=Decimal("125000.123456"),
        daily_financing_cost=Decimal("42.345678"),
        total_financing_delay_cost=Decimal("423.456780"),
    )
    rdep = RefundableDeposit(
        deposit_code="DEP-RT-1",
        import_file_id=imp.import_file_id,
        deposit_type="SHIPPING_LINE_CONTAINER",
        beneficiary_type="CARRIER",
        beneficiary_name="Maersk",
        deposit_amount=Decimal("15000.123456"),
        refunded_amount=Decimal("14000.100000"),
        deduction_amount=Decimal("1000.023456"),
    )
    cdep = ContainerDepositLedger(
        import_file_id=imp.import_file_id,
        carrier_name="Maersk",
        container_number="MAEU7654321",
        container_type="40HC",
        deposit_amount_egp=Decimal("25000.123456"),
        payment_date=today,
        deduction_amount_egp=Decimal("500.654321"),
    )
    reg = CustomsSpecialRegime(
        regime_code="REG-RT-1",
        import_file_id=imp.import_file_id,
        regime_type="DRAWBACK",
        guarantee_amount=Decimal("80000.123456"),
        drawback_refund_amount=Decimal("12345.678901"),
    )
    reexp = ReexportDossier(
        import_file_id=imp.import_file_id,
        import_file_code=imp.import_file_code,
        rejection_authority="GOIEC",
        rejection_decree_number="DEC-RT-1",
        rejection_date=today,
        legal_reexport_deadline=date(2027, 1, 29),
        reexport_reason="Spec mismatch",
        duty_amount_refundable_egp=Decimal("9999.123456"),
        credit_note_amount_usd=Decimal("4567.654321"),
    )
    pov = PreferentialOriginVerification(
        verification_code="POV-RT-1",
        import_file_id=imp.import_file_id,
        agreement_name="EUR1",
        certificate_type="EUR.1",
        certificate_number="EUR1-001",
        issuing_country="Germany",
        issuing_date=today,
        provisional_escrow_required=True,
        provisional_escrow_amount=Decimal("18500.123456"),
    )
    sc = ShipmentContainer(
        container_number="HLXU1112223",
        container_type="40HC",
        import_file_id=imp.import_file_id,
        demurrage_cost_fx=Decimal("120.123456"),
        detention_cost_fx=Decimal("80.234567"),
        storage_cost_egp=Decimal("5000.345678"),
        total_cost_egp=Decimal("15000.456789"),
        individual_demurrage_cost=Decimal("200.358023"),
    )
    clu = ContainerLifecycleUnit(
        container_number="HLXU1112223",
        iso_type="40HC",
        shipment_id=imp.import_file_id,
    )
    db_session.add(clu)
    db_session.flush()
    cdc = ContainerDemurrageCharge(
        container_id=clu.id,
        daily_demurrage_rate=Decimal("75.12345678"),
        total_demurrage_amount=Decimal("751.234568"),
    )
    ssa = SplitShipmentAllocation(
        shipment_id=imp.import_file_id,
        parent_bl_number="MBL-1",
        split_bl_number="HBL-1",
        item_sku="SKU-1",
        allocated_quantity=10.0,
        total_item_quantity=30.0,
        allocation_ratio=Decimal("0.33333333"),
        prorated_customs_cost=Decimal("3333.333333"),
        prorated_freight_cost=Decimal("1666.666667"),
    )
    claim = CargoClaimAndReservation(
        claim_code="CLM-RT-1",
        import_file_id=imp.import_file_id,
        claim_type="CARRIER_DAMAGE",
        damage_nature="LATENT",
        time_bar_statute_of_limitations_date=date(2027, 12, 30),
        target_party="Maersk",
        claimed_amount=1000.5,
        settled_amount=Decimal("850.123456"),
    )

    db_session.add_all([rate, accrual, f4, rdep, cdep, reg, reexp, pov, sc, cdc, ssa, claim])
    db_session.commit()
    db_session.expire_all()

    assert db_session.get(PortTerminalRate, rate.rate_id).tier1_rate_per_day == Decimal("123.45678912")
    assert db_session.get(PortTerminalRate, rate.rate_id).scale_fee == Decimal("150.111111")
    got_acc = db_session.get(PortStorageAccrual, accrual.accrual_id)
    assert isinstance(got_acc.storage_charges_egp, Decimal)
    assert got_acc.total_port_storage_egp == Decimal("3501.160490")
    assert db_session.get(BankForm4Record, f4.form4_id).fx_amount == Decimal("125000.123456")
    assert db_session.get(RefundableDeposit, rdep.id).deduction_amount == Decimal("1000.023456")
    assert db_session.get(ContainerDepositLedger, cdep.deposit_id).deposit_amount_egp == Decimal("25000.123456")
    assert db_session.get(CustomsSpecialRegime, reg.id).drawback_refund_amount == Decimal("12345.678901")
    assert db_session.get(ReexportDossier, reexp.reexport_id).credit_note_amount_usd == Decimal("4567.654321")
    assert db_session.get(PreferentialOriginVerification, pov.id).provisional_escrow_amount == Decimal("18500.123456")
    assert db_session.get(ShipmentContainer, sc.container_id).individual_demurrage_cost == Decimal("200.358023")
    assert db_session.get(ContainerDemurrageCharge, cdc.id).daily_demurrage_rate == Decimal("75.12345678")
    assert db_session.get(SplitShipmentAllocation, ssa.id).allocation_ratio == Decimal("0.33333333")
    got_claim = db_session.get(CargoClaimAndReservation, claim.id)
    assert isinstance(got_claim.settled_amount, Decimal)
    assert got_claim.settled_amount == Decimal("850.123456")
    assert isinstance(got_claim.claimed_amount, Decimal)


def test_wave4_services_decimal_math_no_typeerror_and_round_half_up(db_session):
    imp = _make_import_file(db_session, "IMP-SVC-001")
    today = date(2026, 12, 30)

    # 1. port_storage: Decimal rate card + ROUND_HALF_UP + summary
    rate = PortTerminalRate(
        terminal_code="ACCHCO",
        terminal_name="ACCHCO",
        container_size="20ft",
        is_reefer=True,
        free_days=3,
        tier1_rate_per_day=Decimal("100.005"),  # 1 day * 100.005 -> HALF_UP = 100.01 (banker's would be 100.00)
        tier2_rate_per_day=Decimal("200.00"),
        penal_rate_per_day=Decimal("400.00"),
        reefer_plugging_daily_fee=Decimal("10.005"),  # 4 days * 10.005 = 40.02
        xray_scan_fee=Decimal("5.005"),  # HALF_UP = 5.01
        scale_fee=Decimal("2.345"),  # HALF_UP = 2.35
        effective_date=date(2026, 1, 1),
    )
    db_session.add(rate)
    db_session.add(
        PortStorageAccrual(
            import_file_id=imp.import_file_id,
            terminal_code="ACCHCO",
            container_number="MSCU0000001",
            container_size_type="20ft",
            is_reefer=False,
            gate_in_date=date(2026, 12, 20),
            storage_charges_egp=Decimal("100.10"),
            reefer_plugging_charges_egp=Decimal("0.00"),
            xray_scan_fee_egp=Decimal("10.20"),
            scale_fee_egp=Decimal("5.05"),
            total_port_storage_egp=Decimal("115.35"),
        )
    )
    db_session.add(
        PortStorageAccrual(
            import_file_id=imp.import_file_id,
            terminal_code="ACCHCO",
            container_number="MSCU0000002",
            container_size_type="20ft",
            is_reefer=False,
            gate_in_date=date(2026, 12, 20),
            storage_charges_egp=Decimal("200.20"),
            reefer_plugging_charges_egp=Decimal("0.00"),
            xray_scan_fee_egp=Decimal("10.20"),
            scale_fee_egp=Decimal("5.05"),
            total_port_storage_egp=Decimal("215.45"),
        )
    )
    db_session.commit()

    breakdown = calculate_terminal_storage(
        terminal_code="ACCHCO",
        container_size="20ft",
        is_reefer=True,
        gate_in=date(2026, 12, 1),
        current_or_gate_out=date(2026, 12, 4),  # 4 inclusive days: 3 free + 1 tier1
        db=db_session,
        include_xray=True,
        include_scale=True,
    )
    assert breakdown.tier1_amount == 100.01
    assert breakdown.reefer_plugging_charges_egp == 40.02
    assert breakdown.xray_scan_fee_egp == 5.01
    assert breakdown.scale_fee_egp == 2.35
    assert breakdown.total_port_storage_egp == 147.39

    summary = PortStorageRepository.get_summary(db_session, imp.import_file_id)
    assert summary["total_storage_charges_egp"] == 300.3
    assert summary["total_ancillary_fees_egp"] == 30.5
    assert summary["total_port_storage_egp"] == 330.8

    # 2. bank_form4: Decimal fx_amount * float interest rate / days
    f4_svc = BankForm4Service(db_session)
    rec = f4_svc.create_record(
        BankForm4Create(
            import_file_id=imp.import_file_id,
            import_file_code=imp.import_file_code,
            bank_name="NBE",
            fx_amount=10000.0,
            currency="USD",
            bank_delay_days=3,
            daily_financing_cost=10.005,
        )
    )
    assert Decimal(str(rec.total_financing_delay_cost)) == Decimal("30.02")
    updated_f4 = f4_svc.update_record(
        rec.form4_id,
        BankForm4Update(bank_delay_days=5, version=rec.version),
    )
    assert Decimal(str(updated_f4.total_financing_delay_cost)) == Decimal("50.03")
    calc_f4 = f4_svc.calculate_delay_costs(
        rec.form4_id,
        DelayCostCalculation(bank_delay_days=10, annual_interest_rate=10.0, version=updated_f4.version),
    )
    assert Decimal(str(calc_f4.daily_financing_cost)) == Decimal("2.74")
    assert Decimal(str(calc_f4.total_financing_delay_cost)) == Decimal("27.40")

    # 3. deposits_recovery
    dep_svc = RefundableDepositsService(db_session)
    dep = dep_svc.create_deposit(
        RefundableDepositCreate(
            import_file_id=imp.import_file_id,
            deposit_type="SHIPPING_LINE_CONTAINER",
            beneficiary_type="CARRIER",
            beneficiary_name="Maersk",
            deposit_amount=1000.10,
        )
    )
    settled_dep = dep_svc.settle_refund(
        dep.id,
        RefundSettlementRequest(
            refunded_amount=900.05,
            refund_date=today,
            refund_reference="REF-1",
            deduction_amount=100.05,
            version=dep.version,
        ),
    )
    assert settled_dep.recovery_status == "REFUNDED"
    metrics = dep_svc.get_metrics()
    assert metrics.recovered_amount_egp == 900.05
    assert metrics.total_deductions_egp == 100.05

    # 4. container_deposit (including JSON serialization of dispute_history!)
    cdep = ContainerDepositService.create_deposit(
        db_session,
        ContainerDepositCreate(
            import_file_id=imp.import_file_id,
            carrier_name="CMA CGM",
            container_number="CMAU1234567",
            container_type="40HC",
            deposit_amount_egp=10000.25,
            payment_date=date(2026, 11, 1),
        ),
    )
    cdep = ContainerDepositService.record_eir_return(
        db_session,
        cdep.deposit_id,
        RecordEIRReturnRequest(
            eir_return_number="EIR-1",
            eir_return_date=date(2026, 11, 15),
            container_condition=ContainerCondition.CLEANING_FEE_DEDUCTED,
            deduction_amount_egp=250.50,
            deduction_reason="Cleaning",
            version=cdep.version,
        ),
    )
    disputed = ContainerDepositService.dispute_deduction(
        db_session,
        cdep.deposit_id,
        DisputeDeductionRequest(
            dispute_reason="Disputed fee",
            revised_deduction_amount_egp=100.00,
            waived=False,
            version=cdep.version,
        ),
    )
    assert json.loads(json.dumps(disputed.dispute_history))[0]["original_deduction_egp"] == 250.5
    ContainerDepositService.record_refund(
        db_session,
        cdep.deposit_id,
        RecordDepositRefundRequest(
            refund_cheque_or_transfer_no="CHQ-1",
            refund_received_date=date(2026, 12, 1),
            refund_amount_egp=9900.25,
            version=disputed.version,
        ),
    )
    overview = ContainerDepositService.get_overview_and_alerts(db_session, as_of_date=date(2026, 12, 20))
    assert overview.total_refunded_amount_egp == 9900.25
    assert overview.total_deductions_egp == 100.0

    # 5. customs_regimes
    reg_svc = CustomsRegimesService(db_session)
    reg = reg_svc.create_regime(
        CustomsRegimeCreate(
            import_file_id=imp.import_file_id,
            regime_type=RegimeType.DRAWBACK,
            guarantee_type=GuaranteeType.CASH_DEPOSIT,
            guarantee_amount=50000.50,
        )
    )
    assert reg.guarantee_active is True
    reg_settled = reg_svc.settle_regime(
        reg.id,
        CustomsRegimeSettle(
            drawback_reconciliation_ref="DRB-1",
            drawback_refund_amount=4500.75,
            reconciled_date=today,
            version=reg.version,
        ),
    )
    assert reg_settled.drawback_refund_amount == 4500.75

    # 6. reexport_protocol
    dossier = ReexportProtocolService.create_dossier(
        db_session,
        ReexportDossierCreate(
            import_file_id=imp.import_file_id,
            import_file_code=imp.import_file_code,
            rejection_authority="NFSA",
            rejection_decree_number="DEC-SVC-1",
            rejection_date=today,
            reexport_reason="Failed lab",
            duty_amount_refundable_egp=3000.25,
            credit_note_amount_usd=1200.75,
        ),
    )
    dossier = ReexportProtocolService.record_credit_note(
        db_session,
        dossier.reexport_id,
        CreditNoteRequest(
            supplier_credit_note_status=SupplierCreditNoteStatus.RECEIVED,
            credit_note_amount_usd=1250.50,
            version=dossier.version,
        ),
    )
    ReexportProtocolService.record_duty_drawback(
        db_session,
        dossier.reexport_id,
        DutyDrawbackRequest(
            duty_drawback_status=DutyDrawbackStatus.APPROVED_REFUNDED,
            duty_amount_refundable_egp=3100.50,
            version=dossier.version,
        ),
    )

    # 7. trade_agreements
    ta_svc = TradeAgreementsService(db_session)
    ta = ta_svc.create_verification(
        TradeAgreementCreate(
            import_file_id=imp.import_file_id,
            agreement_name=AgreementName.EUR1,
            certificate_type=CertificateType.EUR1,
            certificate_number="EUR-SVC-1",
            issuing_country="Italy",
            issuing_date=today,
            provisional_escrow_required=True,
            provisional_escrow_amount=8500.25,
            provisional_escrow_deadline=date(2027, 2, 1),
        )
    )
    assert ta.provisional_escrow_amount == 8500.25

    # 8. containers ledger aggregation (Decimal + float mix check)
    db_session.add(
        ShipmentContainer(
            container_number="MSCU8889990",
            container_type="40HC",
            import_file_id=imp.import_file_id,
            demurrage_cost_fx=Decimal("100.10"),
            detention_cost_fx=Decimal("50.20"),
            storage_cost_egp=Decimal("1000.30"),
            total_cost_egp=Decimal("2500.45"),
            individual_demurrage_cost=Decimal("0.00"),
            currency="USD",
        )
    )
    db_session.commit()
    ledger = get_container_ledger_service(db_session, imp.import_file_id)
    assert ledger.total_demurrage_cost_fx == 150.3
    assert ledger.total_cost_egp == 2500.45

    # 9. container_tracking
    ct_svc = ContainerTrackingService(db_session)
    unit = ct_svc.create_container(
        ContainerLifecycleUnitCreate(
            shipment_id=imp.import_file_id,
            container_number="MSCU7776665",
            iso_type="40HC",
            discharge_date=date(2026, 12, 1),
            empty_returned_date=date(2026, 12, 18),  # free=14 -> 3 days overdue
            initial_free_time_days=14,
            daily_demurrage_rate=10.005,
        )
    )
    dem = ct_svc.update_demurrage_settings(
        unit.id,
        ContainerDemurrageUpdate(daily_demurrage_rate=10.005, version=unit.demurrage_charges[0].version),
    )
    assert Decimal(str(dem.total_demurrage_amount)) == Decimal("30.02")

    # 10. split_shipments
    assert validate_quantities(1, 3) == 0.333333
    ss_svc = SplitShipmentService(db_session)
    alloc = ss_svc.create_allocation(
        SplitShipmentAllocationCreate(
            shipment_id=imp.import_file_id,
            parent_bl_number="MBL-S1",
            split_bl_number="HBL-S1",
            item_sku="SKU-S1",
            allocated_quantity=1,
            total_item_quantity=3,
            customs_cost_pool=100.0,
            freight_cost_pool=50.0,
        )
    )
    batch = ss_svc.create_batch_allocations(
        BatchAllocationCreate(
            shipment_id=imp.import_file_id,
            parent_bl_number="MBL-S1",
            customs_cost_pool=100.0,
            freight_cost_pool=50.0,
            items=[
                BatchAllocationItem(
                    split_bl_number="HBL-S2",
                    item_sku="SKU-S1",
                    allocated_quantity=2,
                    total_item_quantity=3,
                )
            ],
        )
    )
    assert len(batch) == 1
    prorated = ss_svc.calculate_prorated_costs(
        ProratedCostCalculationRequest(
            shipment_id=imp.import_file_id,
            customs_cost_pool=1000.0,
            freight_cost_pool=500.0,
        )
    )
    assert prorated.total_allocations == 2
    assert alloc.id != batch[0].id

    # 11. legal_claims
    lc_svc = LegalClaimsService(db_session)
    clm = lc_svc.create_claim(
        LegalClaimCreate(
            import_file_id=imp.import_file_id,
            claim_type=ClaimType.CARRIER_DAMAGE,
            damage_nature=DamageNature.LATENT,
            delivery_date=today,
            target_party="Maersk",
            claimed_amount=5000.0,
        )
    )
    settled_clm = lc_svc.settle_claim(
        clm.id,
        LegalClaimSettle(settled_amount=4250.75, settlement_date=today),
    )
    assert settled_clm.settled_amount == 4250.75


def _seed_12_tables_via_sqlite(db_path: Path) -> None:
    engine = create_engine(f"sqlite:///{db_path.as_posix()}")
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    s = Session()
    today = date(2026, 12, 30)

    imp = ImportFile(
        import_file_id=1,
        import_file_code="IMP-MIG-1",
        company_name="Sorour Logistics",
        supplier_name="Supplier Co",
        estimated_cost=10000.0,
        estimated_cost_currency="USD",
        is_active=True,
    )
    s.add(imp)
    s.flush()

    s.add(PortTerminalRate(
        rate_id=1, terminal_code="ACCHCO", terminal_name="ACCHCO", container_size="40ft",
        is_reefer=True, free_days=3,
        tier1_rate_per_day=Decimal("240.12345678"), tier2_rate_per_day=Decimal("480.23456789"),
        penal_rate_per_day=Decimal("960.34567890"), reefer_plugging_daily_fee=Decimal("800.123456"),
        xray_scan_fee=Decimal("500.234567"), scale_fee=Decimal("200.345678"), effective_date=today,
    ))
    s.add(PortStorageAccrual(
        accrual_id=1, import_file_id=1, terminal_code="ACCHCO", container_number="MSCU1111111",
        container_size_type="40ft", is_reefer=True, gate_in_date=today,
        storage_charges_egp=Decimal("1000.25"), reefer_plugging_charges_egp=Decimal("800.50"),
        xray_scan_fee_egp=Decimal("500.00"), scale_fee_egp=Decimal("200.25"),
        total_port_storage_egp=Decimal("2501.00"), paid_amount_egp=Decimal("2501.00"),
    ))
    s.add(BankForm4Record(
        form4_id=1, import_file_id=1, import_file_code="IMP-MIG-1", bank_name="NBE",
        fx_amount=Decimal("50000.123456"), daily_financing_cost=Decimal("25.50"),
        total_financing_delay_cost=Decimal("255.00"),
    ))
    s.add(RefundableDeposit(
        id=1, deposit_code="DEP-MIG-1", import_file_id=1,
        deposit_type="SHIPPING_LINE_CONTAINER", beneficiary_type="CARRIER", beneficiary_name="Maersk",
        deposit_amount=Decimal("12000.50"), refunded_amount=Decimal("11000.25"), deduction_amount=Decimal("1000.25"),
    ))
    s.add(ContainerDepositLedger(
        deposit_id=1, import_file_id=1, carrier_name="Maersk", container_number="MAEU1111111",
        container_type="40HC", deposit_amount_egp=Decimal("18000.75"), payment_date=today,
        deduction_amount_egp=Decimal("500.25"),
    ))
    s.add(CustomsSpecialRegime(
        id=1, regime_code="REG-MIG-1", import_file_id=1, regime_type="DRAWBACK",
        guarantee_amount=Decimal("40000.50"), drawback_refund_amount=Decimal("8000.25"),
    ))
    s.add(ReexportDossier(
        reexport_id=1, import_file_id=1, import_file_code="IMP-MIG-1",
        rejection_authority="GOIEC", rejection_decree_number="DEC-MIG-1",
        rejection_date=today, legal_reexport_deadline=date(2027, 1, 29),
        reexport_reason="Damage", duty_amount_refundable_egp=Decimal("7500.50"),
        credit_note_amount_usd=Decimal("2500.25"),
    ))
    s.add(PreferentialOriginVerification(
        id=1, verification_code="POV-MIG-1", import_file_id=1, agreement_name="EUR1",
        certificate_type="EUR.1", certificate_number="EUR-MIG-1",
        issuing_country="Germany", issuing_date=today,
        provisional_escrow_required=True, provisional_escrow_amount=Decimal("9500.75"),
    ))
    s.add(ShipmentContainer(
        container_id=1, container_number="HLXU9999999", container_type="40HC", import_file_id=1,
        demurrage_cost_fx=Decimal("150.25"), detention_cost_fx=Decimal("75.50"),
        storage_cost_egp=Decimal("3200.00"), total_cost_egp=Decimal("14500.75"),
        individual_demurrage_cost=Decimal("225.75"),
    ))
    clu = ContainerLifecycleUnit(id=1, container_number="HLXU9999999", iso_type="40HC", shipment_id=1)
    s.add(clu)
    s.flush()
    s.add(ContainerDemurrageCharge(
        id=1, container_id=1, daily_demurrage_rate=Decimal("60.12345678"),
        total_demurrage_amount=Decimal("601.234568"),
    ))
    s.add(SplitShipmentAllocation(
        id=1, shipment_id=1, parent_bl_number="MBL-1", split_bl_number="HBL-1",
        item_sku="SKU-1", allocated_quantity=10.0, total_item_quantity=20.0,
        allocation_ratio=Decimal("0.50000000"), prorated_customs_cost=Decimal("5000.25"),
        prorated_freight_cost=Decimal("2500.75"),
    ))
    s.add(CargoClaimAndReservation(
        id=1, claim_code="CLM-MIG-1", import_file_id=1, claim_type="CARRIER_DAMAGE",
        damage_nature="LATENT", time_bar_statute_of_limitations_date=date(2027, 12, 30),
        target_party="Maersk", claimed_amount=3000.0, settled_amount=Decimal("2750.50"),
    ))
    s.commit()
    s.close()
    engine.dispose()

    # Convert the 12 tables back to FLOAT (with sqlite_sequence + trigger + inline CHECK) and stamp OLD_REV
    con = sqlite3.connect(db_path)
    con.execute("PRAGMA foreign_keys=OFF")
    for table_name in EXPECTED_TARGET_COLUMNS:
        orig_sql = con.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (table_name,)
        ).fetchone()[0]
        rows = con.execute(f'SELECT * FROM "{table_name}"').fetchall()
        col_names = [r[1] for r in con.execute(f'PRAGMA table_info("{table_name}")').fetchall()]
        objs = con.execute(
            "SELECT sql FROM sqlite_master WHERE tbl_name=? AND type='index' AND sql IS NOT NULL",
            (table_name,),
        ).fetchall()
        float_sql = orig_sql.replace("NUMERIC(20, 6)", "FLOAT").replace("NUMERIC(20, 8)", "FLOAT")
        # Inject an inline CHECK on port_storage_accruals and real AUTOINCREMENT PK to prove preservation
        if table_name == "port_storage_accruals":
            float_sql = float_sql.replace(
                "accrual_id INTEGER NOT NULL,",
                "accrual_id INTEGER PRIMARY KEY AUTOINCREMENT NOT NULL,",
            ).replace(
                "CONSTRAINT pk_port_storage_accruals PRIMARY KEY (accrual_id),",
                "",
            )
            last_paren = float_sql.rfind(")")
            float_sql = (
                float_sql[:last_paren]
                + ", CONSTRAINT ck_psa_test_nonneg CHECK (total_port_storage_egp >= 0))"
            )
        con.execute(f'DROP TABLE "{table_name}"')
        con.execute(float_sql)
        if rows:
            placeholders = ",".join("?" for _ in col_names)
            quoted = ",".join(f'"{c}"' for c in col_names)
            con.executemany(f'INSERT INTO "{table_name}" ({quoted}) VALUES ({placeholders})', rows)
        for (idx_sql,) in objs:
            con.execute(idx_sql)

    con.execute(
        "UPDATE sqlite_sequence SET seq = 42 WHERE name = 'port_storage_accruals'"
    )
    con.execute(
        "CREATE TRIGGER trg_psa_test_preserve AFTER INSERT ON port_storage_accruals "
        "BEGIN SELECT 1; END"
    )
    con.execute("CREATE TABLE IF NOT EXISTS alembic_version (version_num VARCHAR(32) NOT NULL)")
    con.execute("DELETE FROM alembic_version")
    con.execute("INSERT INTO alembic_version (version_num) VALUES (?)", (OLD_REV,))
    con.commit()
    con.close()


def _snapshot_metrics(db_path: Path):
    con = sqlite3.connect(db_path)
    try:
        counts = {
            t: con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
            for t in EXPECTED_TARGET_COLUMNS
        }
        totals = {
            "psa": con.execute(
                "SELECT SUM(storage_charges_egp), SUM(total_port_storage_egp), SUM(paid_amount_egp) "
                "FROM port_storage_accruals"
            ).fetchone(),
            "f4": con.execute(
                "SELECT SUM(fx_amount), SUM(daily_financing_cost), SUM(total_financing_delay_cost) "
                "FROM bank_form4_records"
            ).fetchone(),
            "sc": con.execute(
                "SELECT SUM(demurrage_cost_fx), SUM(detention_cost_fx), SUM(total_cost_egp) "
                "FROM shipment_containers"
            ).fetchone(),
            "ssa": con.execute(
                "SELECT SUM(allocation_ratio), SUM(prorated_customs_cost), SUM(prorated_freight_cost) "
                "FROM split_shipment_allocations"
            ).fetchone(),
        }
        triggers = {
            r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='trigger'").fetchall()
        }
        indexes = {
            t: sorted(
                r[0]
                for r in con.execute(
                    "SELECT name FROM sqlite_master WHERE tbl_name=? AND type='index' AND sql IS NOT NULL",
                    (t,),
                ).fetchall()
            )
            for t in EXPECTED_TARGET_COLUMNS
        }
        seq_row = (
            con.execute("SELECT seq FROM sqlite_sequence WHERE name='port_storage_accruals'").fetchone()
            if con.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='sqlite_sequence'"
            ).fetchone()
            else None
        )
        seq = seq_row[0] if seq_row else None
        psa_ddl = con.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name='port_storage_accruals'"
        ).fetchone()[0]
        return counts, totals, triggers, indexes, seq, psa_ddl
    finally:
        con.close()


def test_alembic_roundtrip_upgrade_idempotent_downgrade_upgrade(tmp_path):
    db_path = tmp_path / "m4_batch2d_roundtrip.db"
    _seed_12_tables_via_sqlite(db_path)
    counts_0, totals_0, triggers_0, indexes_0, seq_0, ddl_0 = _snapshot_metrics(db_path)
    assert all(c >= 1 for c in counts_0.values())
    assert "trg_psa_test_preserve" in triggers_0
    assert "ck_psa_test_nonneg" in ddl_0
    assert seq_0 == 42

    cfg = _alembic_cfg(db_path)
    prev_env = os.environ.get("DATABASE_PATH")
    os.environ["DATABASE_PATH"] = str(db_path)
    try:
        # 1. Upgrade with PRAGMA foreign_keys=ON enforced on the migration connection
        eng = _sqlite_connect_fk_on(db_path)
        with eng.connect() as conn:
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, NEW_REV)
        eng.dispose()

        eng = create_engine(f"sqlite:///{db_path.as_posix()}")
        insp = inspect(eng)
        for table_name, cols in EXPECTED_TARGET_COLUMNS.items():
            cmap = {c["name"]: c["type"] for c in insp.get_columns(table_name)}
            for col_name, prec, scale in cols:
                t = cmap[col_name]
                assert isinstance(t, Numeric) and not isinstance(t, Float) and t.precision == prec and t.scale == scale, (
                    f"{table_name}.{col_name} expected NUMERIC({prec}, {scale}), got {t!r}"
                )
        # Verify deferred column remained Float
        assert isinstance(
            {c["name"]: c["type"] for c in insp.get_columns("cargo_claims_and_reservations")}["claimed_amount"],
            Float,
        )
        with eng.connect() as conn:
            assert conn.execute(text("PRAGMA integrity_check")).scalar() == "ok"
            assert conn.execute(text("PRAGMA foreign_key_check")).fetchall() == []
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == NEW_REV
        eng.dispose()

        counts_1, totals_1, triggers_1, indexes_1, seq_1, ddl_1 = _snapshot_metrics(db_path)
        assert counts_1 == counts_0
        assert totals_1 == totals_0
        assert triggers_1 == triggers_0
        assert indexes_1 == indexes_0
        assert seq_1 == 42
        assert "ck_psa_test_nonneg" in ddl_1

        # 2. Idempotent re-run of upgrade()
        mig_files = list((REPO_ROOT / "alembic" / "versions").glob(f"{NEW_REV}_*.py"))
        assert len(mig_files) == 1
        spec = importlib.util.spec_from_file_location("m4_b2d_mig", mig_files[0])
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        eng = _sqlite_connect_fk_on(db_path)
        with eng.connect() as conn:
            ctx = MigrationContext.configure(conn)
            with Operations.context(ctx):
                mod.upgrade()
            conn.commit()
            assert conn.execute(text("PRAGMA integrity_check")).scalar() == "ok"
            assert conn.execute(text("PRAGMA foreign_key_check")).fetchall() == []
        eng.dispose()

        # 3. Downgrade back to OLD_REV (FLOAT)
        eng = _sqlite_connect_fk_on(db_path)
        with eng.connect() as conn:
            cfg.attributes["connection"] = conn
            command.downgrade(cfg, OLD_REV)
        eng.dispose()

        eng = create_engine(f"sqlite:///{db_path.as_posix()}")
        insp = inspect(eng)
        for table_name, cols in EXPECTED_TARGET_COLUMNS.items():
            cmap = {c["name"]: c["type"] for c in insp.get_columns(table_name)}
            for col_name, _p, _s in cols:
                assert isinstance(cmap[col_name], Float), f"Expected Float after downgrade on {table_name}.{col_name}"
        with eng.connect() as conn:
            assert conn.execute(text("PRAGMA integrity_check")).scalar() == "ok"
            assert conn.execute(text("PRAGMA foreign_key_check")).fetchall() == []
            assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar() == OLD_REV
        eng.dispose()

        # 4. Re-upgrade to NEW_REV
        eng = _sqlite_connect_fk_on(db_path)
        with eng.connect() as conn:
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, NEW_REV)
        eng.dispose()

        counts_2, totals_2, triggers_2, indexes_2, seq_2, ddl_2 = _snapshot_metrics(db_path)
        assert counts_2 == counts_0
        assert totals_2 == totals_0
        assert triggers_2 == triggers_0
        assert indexes_2 == indexes_0
        assert seq_2 == 42
        assert "ck_psa_test_nonneg" in ddl_2
    finally:
        if prev_env is None:
            os.environ.pop("DATABASE_PATH", None)
        else:
            os.environ["DATABASE_PATH"] = prev_env
