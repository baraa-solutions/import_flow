"""Batch E3 optimistic-locking `version` column & CAS 409 tests (27 tables / 13 modules)."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal
import pytest
from fastapi import HTTPException
from sqlalchemy import Integer, create_engine
from sqlalchemy.orm import sessionmaker

from database.database import Base

from modules.bank_form4.model import CairoBankHoliday, Form4SlaPause
from modules.bank_form4.schemas import CairoBankHolidayUpdate, Form4SlaPauseResume
from modules.bank_form4.sla_service import (
    delete_bank_holiday_service,
    resume_form4_sla_pause_service,
    update_bank_holiday_service,
)
from modules.broker_custody.model import (
    BrokerCustodyAdvance,
    BrokerSettlementReceipt,
    CustomsBrokerAdvance,
)
from modules.broker_custody.schemas import (
    BrokerCustodyAdvanceUpdate,
    BrokerSettlementReceiptUpdate,
    CustomsBrokerAdvanceUpdate,
)
from modules.broker_custody.service import BrokerCustodyService
from modules.cbm_calculator.model import CBMCalculation
from modules.cbm_calculator.schemas import CBMCalculationUpdate
from modules.cbm_calculator.service import CBMService
from modules.container_deposit.model import ContainerDepositLedger
from modules.container_deposit.schemas import (
    ContainerDepositUpdate,
    DisputeDeductionRequest,
    RecordDepositRefundRequest,
    RecordEIRReturnRequest,
)
from modules.container_deposit.service import ContainerDepositService
from modules.container_loader.model import ContainerLoaderSessionModel, ContainerSpecModel
from modules.container_tracking.model import ContainerDemurrageCharge, ContainerLifecycleUnit
from modules.container_tracking.schemas import (
    ContainerDemurrageUpdate,
    ContainerLifecycleUnitUpdate,
)
from modules.container_tracking.service import ContainerTrackingService
from modules.containers.model import ShipmentContainer
from modules.containers.schemas import (
    ContainerEirReturnRequest,
    ContainerGateOutRequest,
    ContainerUpdate,
)
from modules.containers.service import (
    delete_container_service,
    empty_return_eir_service,
    gate_out_container_service,
    update_container_service,
)
from modules.demurrage_detention.model import (
    Carrier,
    CarrierDemurrageRate,
    DemurragePolicy,
    DemurrageTracking,
    Terminal,
    TerminalStorageRate,
)
from modules.demurrage_detention.schemas import (
    CarrierUpdate,
    ContainerIndividualUpdate,
    DemurragePolicyUpdate,
    DemurrageTrackingUpdate,
    TerminalUpdate,
)
from modules.demurrage_detention.service import (
    delete_demurrage_policy_service,
    delete_demurrage_tracking_service,
    recalculate_and_update_tracking_service,
    restore_demurrage_tracking_service,
    update_carrier_service,
    update_demurrage_policy_service,
    update_single_container_service,
    update_terminal_service,
)
from modules.deposits_recovery.model import RefundableDeposit
from modules.deposits_recovery.schemas import (
    BankLgReleaseRequest,
    EirReturnLinkRequest,
    RefundClaimSubmitRequest,
    RefundSettlementRequest,
    RefundableDepositUpdate,
)
from modules.deposits_recovery.service import RefundableDepositsService
from modules.external_service_providers.model import ExternalServiceProvider
from modules.freight_data_connector.model import DemurrageRule, PortDemurrageTariff
from modules.freight_data_connector.repository import FreightDataRepository
from modules.import_files.model import ImportFile
from modules.logistics_invoices.model import InsurancePolicy, LogisticsPaymentVoucher
from modules.logistics_invoices.schemas import (
    InsurancePolicyClaimCreate,
    InsurancePolicyClaimStatusUpdate,
)
from modules.logistics_invoices.service import LogisticsInvoicesService
from modules.port_storage.model import PortStorageAccrual, PortTerminalRate
from modules.port_storage.schemas import (
    PortStorageAccrualCreate,
    PortStorageAccrualStatusUpdate,
    PortStorageAccrualUpdate,
    PortTerminalRateUpdate,
)
from modules.port_storage.service import (
    create_storage_accrual_service,
    delete_storage_accrual_service,
    delete_terminal_rate_service,
    update_storage_accrual_service,
    update_storage_accrual_status_service,
    update_terminal_rate_service,
)
from modules.trade_finance.model import FxHedgingAndVariance, ImportFinanceInstrument
from modules.trade_finance.schemas import (
    FxHedgingAndVarianceUpdate,
    ImportFinanceInstrumentUpdate,
)
from modules.trade_finance.service import TradeFinanceService


BATCH_E3_MODELS = [
    ("carrier_demurrage_rates", CarrierDemurrageRate),
    ("carriers", Carrier),
    ("demurrage_policies", DemurragePolicy),
    ("demurrage_trackings", DemurrageTracking),
    ("terminal_storage_rates", TerminalStorageRate),
    ("terminals", Terminal),
    ("broker_custody_advances", BrokerCustodyAdvance),
    ("broker_settlement_receipts", BrokerSettlementReceipt),
    ("customs_broker_advances", CustomsBrokerAdvance),
    ("cairo_bank_holidays", CairoBankHoliday),
    ("form4_sla_pauses", Form4SlaPause),
    ("container_loader_sessions", ContainerLoaderSessionModel),
    ("container_specs", ContainerSpecModel),
    ("container_demurrage_charges", ContainerDemurrageCharge),
    ("container_lifecycle_units", ContainerLifecycleUnit),
    ("demurrage_rules", DemurrageRule),
    ("port_demurrage_tariff", PortDemurrageTariff),
    ("insurance_policies", InsurancePolicy),
    ("logistics_payment_vouchers", LogisticsPaymentVoucher),
    ("port_storage_accruals", PortStorageAccrual),
    ("port_terminal_rates", PortTerminalRate),
    ("fx_hedging_and_variance", FxHedgingAndVariance),
    ("import_finance_instruments", ImportFinanceInstrument),
    ("cbm_calculations", CBMCalculation),
    ("container_deposit_ledgers", ContainerDepositLedger),
    ("shipment_containers", ShipmentContainer),
    ("refundable_deposits_ledger", RefundableDeposit),
]


@pytest.fixture()
def db_session():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(bind=engine)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
        engine.dispose()


def _seed_import_file(db, code="IMP-E3-0001"):
    rec = ImportFile(
        import_file_code=code,
        company_name="Sorour Logistics",
        supplier_name="Supplier E3",
        current_stage="SHIPPED",
        progress_percent=50.0,
        is_active=True,
    )
    db.add(rec)
    db.flush()
    return rec


def _seed_provider(db, name="Broker E3", ptype="Customs Broker"):
    rec = ExternalServiceProvider(
        partner_code=f"PRV-{name[:3].upper()}-{db.query(ExternalServiceProvider).count() + 1}",
        partner_name=name,
        partner_type=ptype,
        wht_subject=True,
        is_active=True,
    )
    db.add(rec)
    db.flush()
    return rec


def _assert_409_conflict(fn, expected_table: str, expected_client_version):
    with pytest.raises(HTTPException) as exc:
        fn()
    assert exc.value.status_code == 409
    assert exc.value.detail["code"] == "RECORD_VERSION_CONFLICT"
    assert exc.value.detail["table"] == expected_table
    assert exc.value.detail["client_version"] == expected_client_version


@pytest.mark.parametrize("table_name,model_cls", BATCH_E3_MODELS)
def test_batch_e3_model_version_column_spec(table_name, model_cls):
    assert model_cls.__tablename__ == table_name
    col = model_cls.__table__.c["version"]
    assert isinstance(col.type, Integer)
    assert col.nullable is False
    assert col.default is not None and col.default.arg == 1
    assert col.server_default is not None
    assert "1" in str(col.server_default.arg)


def test_port_demurrage_tariff_keeps_tariff_version_and_adds_version(db_session):
    assert "tariff_version" in PortDemurrageTariff.__table__.c
    assert "version" in PortDemurrageTariff.__table__.c

    tariff = PortDemurrageTariff(
        port_authority="Alexandria",
        container_type="40HC",
        free_days=4,
        rate_slabs=[{"from_day": 1, "to_day": 4, "rate_per_day": 0.0}],
        tariff_version="Decision-554-2024",
        effective_from=date(2024, 7, 1),
    )
    db_session.add(tariff)
    db_session.commit()
    db_session.refresh(tariff)
    assert tariff.tariff_version == "Decision-554-2024"
    assert tariff.version == 1


def test_demurrage_rule_upsert_bumps_version(db_session):
    repo = FreightDataRepository(db_session)
    rule = DemurrageRule(
        shipping_line="maersk",
        country_code="EG",
        container_type="40HC",
        default_free_days=14,
        rate_slabs=[{"from_day": 1, "to_day": 14, "rate_per_day": 0.0}],
    )
    saved = repo.upsert_demurrage_rule(rule)
    assert saved.version == 1

    updated = repo.upsert_demurrage_rule(
        DemurrageRule(
            shipping_line="maersk",
            country_code="EG",
            container_type="40HC",
            default_free_days=21,
            rate_slabs=[{"from_day": 1, "to_day": 21, "rate_per_day": 0.0}],
        )
    )
    assert updated.version == 2
    assert updated.default_free_days == 21


def test_demurrage_detention_cas_guards(db_session):
    imp = _seed_import_file(db_session, "IMP-E3-DD")
    term = Terminal(terminal_code="T-E3", terminal_name="E3 Term", port_name="Alexandria")
    carr = Carrier(carrier_code="C-E3", carrier_name="E3 Carrier")
    pol = DemurragePolicy(carrier_name="E3 Carrier", container_type="40HC")
    trk = DemurrageTracking(
        tracking_code="DND-2026-9901",
        import_file_id=imp.import_file_id,
        carrier_name="E3 Carrier",
        bill_of_lading_no="BL-E3-1",
        port_name="Alexandria",
        discharge_date=date(2026, 1, 10),
        containers=[{"container_no": "MSCU1234567", "container_type": "40HC"}],
        exchange_rate=Decimal("50"),
    )
    db_session.add_all([term, carr, pol, trk])
    db_session.commit()

    # Policy: missing -> 409, wrong -> 409, correct -> 200 (v2), delete wrong -> 409, delete correct -> v3
    _assert_409_conflict(
        lambda: update_demurrage_policy_service(db_session, pol.policy_id, DemurragePolicyUpdate(notes="x")),
        "demurrage_policies",
        None,
    )
    _assert_409_conflict(
        lambda: update_demurrage_policy_service(db_session, pol.policy_id, DemurragePolicyUpdate(notes="x", version=9)),
        "demurrage_policies",
        9,
    )
    pol = update_demurrage_policy_service(db_session, pol.policy_id, DemurragePolicyUpdate(notes="ok", version=1))
    assert pol.version == 2
    _assert_409_conflict(
        lambda: delete_demurrage_policy_service(db_session, pol.policy_id, expected_version=1),
        "demurrage_policies",
        1,
    )
    pol = delete_demurrage_policy_service(db_session, pol.policy_id, expected_version=2)
    assert pol.version == 3 and pol.is_active is False

    # Terminal
    _assert_409_conflict(
        lambda: update_terminal_service(db_session, term.terminal_id, TerminalUpdate(notes="x")),
        "terminals",
        None,
    )
    term = update_terminal_service(db_session, term.terminal_id, TerminalUpdate(notes="ok", version=1))
    assert term.version == 2

    # Carrier
    _assert_409_conflict(
        lambda: update_carrier_service(db_session, carr.carrier_id, CarrierUpdate(notes="x", version=2)),
        "carriers",
        2,
    )
    carr = update_carrier_service(db_session, carr.carrier_id, CarrierUpdate(notes="ok", version=1))
    assert carr.version == 2

    # Tracking: update, single container, delete, restore
    _assert_409_conflict(
        lambda: recalculate_and_update_tracking_service(
            db_session, trk.tracking_id, DemurrageTrackingUpdate(notes="x")
        ),
        "demurrage_trackings",
        None,
    )
    trk = recalculate_and_update_tracking_service(
        db_session, trk.tracking_id, DemurrageTrackingUpdate(notes="ok", version=1)
    )
    assert trk.version == 2
    _assert_409_conflict(
        lambda: update_single_container_service(
            db_session, trk.tracking_id, "MSCU1234567", ContainerIndividualUpdate(seal_no="S1", version=1)
        ),
        "demurrage_trackings",
        1,
    )
    trk = update_single_container_service(
        db_session, trk.tracking_id, "MSCU1234567", ContainerIndividualUpdate(seal_no="S1", version=2)
    )
    assert trk.version == 3
    trk = delete_demurrage_tracking_service(db_session, trk.tracking_id, expected_version=3)
    assert trk.version == 4 and trk.is_active is False
    _assert_409_conflict(
        lambda: restore_demurrage_tracking_service(db_session, trk.tracking_id, expected_version=3),
        "demurrage_trackings",
        3,
    )
    trk = restore_demurrage_tracking_service(db_session, trk.tracking_id, expected_version=4)
    assert trk.version == 5 and trk.is_active is True


def test_broker_custody_cas_guards(db_session):
    imp = _seed_import_file(db_session, "IMP-E3-BC")
    broker = _seed_provider(db_session, "Broker E3")
    svc = BrokerCustodyService(db_session)

    adv = CustomsBrokerAdvance(
        advance_code="CBA-E3-1",
        import_file_id=imp.import_file_id,
        broker_id=broker.provider_id,
        broker_name=broker.partner_name,
        advance_amount=Decimal("10000"),
        disbursement_date=date(2026, 1, 1),
        remaining_balance=Decimal("10000"),
    )
    leg = BrokerCustodyAdvance(
        advance_code="BCA-E3-1",
        import_file_id=imp.import_file_id,
        broker_id=broker.provider_id,
        broker_name=broker.partner_name,
        advance_amount=Decimal("5000"),
        disbursement_date=date(2026, 1, 1),
        remaining_balance=Decimal("5000"),
    )
    db_session.add_all([adv, leg])
    db_session.flush()
    rec = BrokerSettlementReceipt(
        advance_id=adv.id,
        receipt_type="WHITE_RECEIPT_CUSTOMS_DUTIES",
        receipt_number="WR-1",
        receipt_date=date(2026, 1, 2),
        issuing_entity="Customs",
        amount=Decimal("1000"),
        net_amount=Decimal("1000"),
    )
    db_session.add(rec)
    db_session.commit()

    _assert_409_conflict(
        lambda: svc.update_customs_advance(adv.id, CustomsBrokerAdvanceUpdate(notes="no-ver")),
        "customs_broker_advances",
        None,
    )
    adv = svc.update_customs_advance(adv.id, CustomsBrokerAdvanceUpdate(notes="ok", version=1))
    assert adv.version == 2

    _assert_409_conflict(
        lambda: svc.update_settlement_receipt(rec.id, BrokerSettlementReceiptUpdate(notes="stale", version=9)),
        "broker_settlement_receipts",
        9,
    )
    rec = svc.update_settlement_receipt(rec.id, BrokerSettlementReceiptUpdate(notes="ok", version=1))
    assert rec.version == 2
    db_session.refresh(adv)
    assert adv.version == 3  # internal balance recalc bumped advance version

    svc.delete_settlement_receipt(rec.id, expected_version=2)
    svc.delete_customs_advance(adv.id, expected_version=4)  # bumped once more on receipt delete recalc

    _assert_409_conflict(
        lambda: svc.update_advance(leg.advance_id, BrokerCustodyAdvanceUpdate(notes="missing")),
        "broker_custody_advances",
        None,
    )
    leg = svc.update_advance(leg.advance_id, BrokerCustodyAdvanceUpdate(notes="ok", version=1))
    assert leg.version == 2
    svc.delete_advance(leg.advance_id, expected_version=2)


def test_bank_form4_holiday_and_pause_cas_guards(db_session, monkeypatch):
    monkeypatch.setattr(
        "modules.bank_form4.sla_service.validate_manager_override_authority",
        lambda db, **kwargs: {"approved_by": "gm", "approved_role": "GM"},
    )
    imp = _seed_import_file(db_session, "IMP-E3-F4")
    hol = CairoBankHoliday(
        holiday_date=date(2026, 4, 25),
        name_ar="تحرير سيناء",
        name_en="Sinai Liberation Day",
    )
    pause = Form4SlaPause(
        import_file_id=imp.import_file_id,
        pause_start_date=date(2026, 1, 10),
        reason="Missing SWIFT copy",
        created_by="op",
        updated_by="op",
    )
    db_session.add_all([hol, pause])
    db_session.commit()

    _assert_409_conflict(
        lambda: update_bank_holiday_service(
            db_session, hol.holiday_id, CairoBankHolidayUpdate(name_en="Updated")
        ),
        "cairo_bank_holidays",
        None,
    )
    hol = update_bank_holiday_service(
        db_session, hol.holiday_id, CairoBankHolidayUpdate(name_en="Updated", version=1)
    )
    assert hol.version == 2
    _assert_409_conflict(
        lambda: delete_bank_holiday_service(db_session, hol.holiday_id, expected_version=1),
        "cairo_bank_holidays",
        1,
    )
    delete_bank_holiday_service(db_session, hol.holiday_id, expected_version=2)
    db_session.refresh(hol)
    assert hol.version == 3 and hol.is_active is False

    _assert_409_conflict(
        lambda: resume_form4_sla_pause_service(
            db_session, pause.pause_id, Form4SlaPauseResume(pause_end_date=date(2026, 1, 12))
        ),
        "form4_sla_pauses",
        None,
    )
    resumed = resume_form4_sla_pause_service(
        db_session, pause.pause_id, Form4SlaPauseResume(pause_end_date=date(2026, 1, 12), version=1)
    )
    assert resumed["version"] == 2


def test_container_tracking_and_port_storage_cas_guards(db_session):
    imp = _seed_import_file(db_session, "IMP-E3-CT")
    unit = ContainerLifecycleUnit(
        container_number="MSKU1234567",
        iso_type="40HC",
        shipment_id=imp.import_file_id,
        discharge_date=date(2026, 1, 1),
    )
    db_session.add(unit)
    db_session.flush()
    charge = ContainerDemurrageCharge(container_id=unit.id, free_time_days=10, daily_demurrage_rate=Decimal("50"))
    db_session.add(charge)
    db_session.commit()

    ct_svc = ContainerTrackingService(db_session)
    _assert_409_conflict(
        lambda: ct_svc.update_container(unit.id, ContainerLifecycleUnitUpdate(notes="no-ver")),
        "container_lifecycle_units",
        None,
    )
    unit = ct_svc.update_container(unit.id, ContainerLifecycleUnitUpdate(notes="ok", version=1))
    assert unit.version == 2
    db_session.refresh(charge)
    assert charge.version == 2  # recalc bumped demurrage charge

    _assert_409_conflict(
        lambda: ct_svc.update_demurrage_settings(
            unit.id, ContainerDemurrageUpdate(free_time_days=12, version=1)
        ),
        "container_demurrage_charges",
        1,
    )
    charge = ct_svc.update_demurrage_settings(
        unit.id, ContainerDemurrageUpdate(free_time_days=12, version=2)
    )
    assert charge.version == 3
    ct_svc.soft_delete_container(unit.id, expected_version=2)

    # Port storage rate & accrual + cross-module back-link bump on DemurrageTracking
    rate = PortTerminalRate(
        terminal_code="ACCHCO",
        terminal_name="Alexandria",
        container_size="40ft",
        effective_date=date(2026, 1, 1),
    )
    trk = DemurrageTracking(
        tracking_code="DND-2026-9902",
        import_file_id=imp.import_file_id,
        carrier_name="MSC",
        bill_of_lading_no="BL-E3-PS",
        port_name="Alexandria",
        discharge_date=date(2026, 1, 5),
        containers=[{"container_no": "MSCU7654321", "container_type": "40ft"}],
        exchange_rate=Decimal("50"),
    )
    db_session.add_all([rate, trk])
    db_session.commit()

    _assert_409_conflict(
        lambda: update_terminal_rate_service(db_session, rate.rate_id, PortTerminalRateUpdate(notes="x")),
        "port_terminal_rates",
        None,
    )
    rate = update_terminal_rate_service(db_session, rate.rate_id, PortTerminalRateUpdate(notes="ok", version=1))
    assert rate.version == 2
    assert delete_terminal_rate_service(db_session, rate.rate_id, expected_version=2) is True

    accrual = create_storage_accrual_service(
        db_session,
        PortStorageAccrualCreate(
            import_file_id=imp.import_file_id,
            terminal_code="ACCHCO",
            container_number="MSCU7654321",
            container_size_type="40ft",
            gate_in_date=date(2026, 1, 5),
            auto_calculate=False,
        ),
    )
    assert accrual.version == 1
    db_session.refresh(trk)
    assert trk.port_storage_accrual_id == accrual.accrual_id
    assert trk.version == 2  # cross-module back-link bumped version

    _assert_409_conflict(
        lambda: update_storage_accrual_service(
            db_session, accrual.accrual_id, PortStorageAccrualUpdate(notes="stale", version=5)
        ),
        "port_storage_accruals",
        5,
    )
    accrual = update_storage_accrual_service(
        db_session, accrual.accrual_id, PortStorageAccrualUpdate(notes="ok", version=1)
    )
    assert accrual.version == 2
    accrual = update_storage_accrual_status_service(
        db_session,
        accrual.accrual_id,
        PortStorageAccrualStatusUpdate(status="INVOICED", version=2),
    )
    assert accrual.version == 3
    assert delete_storage_accrual_service(db_session, accrual.accrual_id, expected_version=3) is True


def test_insurance_trade_finance_cbm_deposits_containers_cas_guards(db_session):
    imp = _seed_import_file(db_session, "IMP-E3-ALL")
    ins_co = _seed_provider(db_session, "InsCo E3", ptype="Insurance")

    # InsurancePolicy & LogisticsPaymentVoucher
    pol = InsurancePolicy(
        policy_code="POL-E3-1",
        shipment_id=imp.import_file_id,
        insurance_company_id=ins_co.provider_id,
        insurance_company_name=ins_co.partner_name,
        policy_number="PN-E3-1",
    )
    voucher = LogisticsPaymentVoucher(
        voucher_code="VCH-E3-1",
        partner_id=ins_co.provider_id,
        partner_name=ins_co.partner_name,
        amount=Decimal("1000"),
        amount_egp=Decimal("1000"),
    )
    db_session.add_all([pol, voucher])
    db_session.commit()
    assert voucher.version == 1

    lsi_svc = LogisticsInvoicesService(db_session)
    _assert_409_conflict(
        lambda: lsi_svc.record_insurance_claim(
            pol.policy_id, InsurancePolicyClaimCreate(claim_reference="CLM-1", claim_amount_egp=100)
        ),
        "insurance_policies",
        None,
    )
    pol = lsi_svc.record_insurance_claim(
        pol.policy_id, InsurancePolicyClaimCreate(claim_reference="CLM-1", claim_amount_egp=100, version=1)
    )
    assert pol.version == 2
    pol = lsi_svc.update_claim_status(
        pol.policy_id, InsurancePolicyClaimStatusUpdate(claim_status="under_inspection", version=2)
    )
    assert pol.version == 3

    # Trade Finance
    inst = ImportFinanceInstrument(
        instrument_type="LC",
        instrument_number="LC-E3-1",
        import_file_id=imp.import_file_id,
        issuing_bank="CIB",
        amount=Decimal("50000"),
    )
    db_session.add(inst)
    db_session.flush()
    fx = FxHedgingAndVariance(
        finance_instrument_id=inst.id,
        original_amount=Decimal("50000"),
        booking_date=date(2026, 1, 1),
        booking_rate=Decimal("50"),
        booking_total_egp=Decimal("2500000"),
    )
    db_session.add(fx)
    db_session.commit()

    tf_svc = TradeFinanceService(db_session)
    _assert_409_conflict(
        lambda: tf_svc.update_instrument(inst.id, ImportFinanceInstrumentUpdate(notes="no-ver")),
        "import_finance_instruments",
        None,
    )
    inst = tf_svc.update_instrument(inst.id, ImportFinanceInstrumentUpdate(notes="ok", version=1))
    assert inst.version == 2
    _assert_409_conflict(
        lambda: tf_svc.update_fx_record(fx.id, FxHedgingAndVarianceUpdate(notes="stale", version=9)),
        "fx_hedging_and_variance",
        9,
    )
    fx = tf_svc.update_fx_record(fx.id, FxHedgingAndVarianceUpdate(settlement_rate=51.0, version=1))
    assert fx.version == 2
    tf_svc.delete_fx_record(fx.id, expected_version=2)
    tf_svc.delete_instrument(inst.id, expected_version=2)

    # CBM Calculation
    calc = CBMCalculation(calc_code="CBM-E3-1", title="Initial")
    db_session.add(calc)
    db_session.commit()
    _assert_409_conflict(
        lambda: CBMService.update_calculation_service(db_session, calc.calc_id, CBMCalculationUpdate(title="X")),
        "cbm_calculations",
        None,
    )
    resp = CBMService.update_calculation_service(
        db_session, calc.calc_id, CBMCalculationUpdate(title="Updated", version=1)
    )
    assert resp.version == 2
    CBMService.link_to_po_service(db_session, calc.calc_id, import_file_id=imp.import_file_id, expected_version=2)
    CBMService.soft_delete_service(db_session, calc.calc_id, expected_version=3)
    resp = CBMService.restore_service(db_session, calc.calc_id, expected_version=4)
    assert resp.version == 5

    # Container Deposit Ledger
    dep = ContainerDepositLedger(
        import_file_id=imp.import_file_id,
        carrier_name="MSC",
        container_number="MSCU1111111",
        container_type="40HC",
        deposit_amount_egp=Decimal("20000"),
        payment_date=date(2026, 1, 1),
    )
    db_session.add(dep)
    db_session.commit()
    _assert_409_conflict(
        lambda: ContainerDepositService.update_deposit(db_session, dep.deposit_id, ContainerDepositUpdate(notes="x")),
        "container_deposit_ledgers",
        None,
    )
    dep = ContainerDepositService.update_deposit(
        db_session, dep.deposit_id, ContainerDepositUpdate(notes="ok", version=1)
    )
    assert dep.version == 2
    dep = ContainerDepositService.record_eir_return(
        db_session,
        dep.deposit_id,
        RecordEIRReturnRequest(
            eir_return_number="EIR-1",
            eir_return_date=date(2026, 1, 15),
            container_condition="DAMAGE_CLAIMED",
            deduction_amount_egp=500,
            version=2,
        ),
    )
    assert dep.version == 3
    dep = ContainerDepositService.dispute_deduction(
        db_session,
        dep.deposit_id,
        DisputeDeductionRequest(dispute_reason="Clean", waived=True, version=3),
    )
    assert dep.version == 4
    dep = ContainerDepositService.record_refund(
        db_session,
        dep.deposit_id,
        RecordDepositRefundRequest(
            refund_cheque_or_transfer_no="CHK-1",
            refund_received_date=date(2026, 1, 20),
            refund_amount_egp=20000,
            version=4,
        ),
    )
    assert dep.version == 5
    ContainerDepositService.soft_delete_deposit(db_session, dep.deposit_id, expected_version=5)

    # ShipmentContainer
    sc = ShipmentContainer(
        container_number="MSCU2222222",
        container_type="40HC",
        import_file_id=imp.import_file_id,
        discharge_date=date(2026, 1, 1),
    )
    db_session.add(sc)
    db_session.commit()
    _assert_409_conflict(
        lambda: update_container_service(db_session, sc.container_id, ContainerUpdate(notes="x")),
        "shipment_containers",
        None,
    )
    sc = update_container_service(db_session, sc.container_id, ContainerUpdate(notes="ok", version=1))
    assert sc.version == 2
    sc = gate_out_container_service(
        db_session, sc.container_id, ContainerGateOutRequest(gate_out_date=date(2026, 1, 5), version=2)
    )
    assert sc.version == 3
    sc = empty_return_eir_service(
        db_session,
        sc.container_id,
        ContainerEirReturnRequest(eir_number="EIR-2", empty_return_date=date(2026, 1, 10), version=3),
    )
    assert sc.version == 4
    sc = delete_container_service(db_session, sc.container_id, expected_version=4)
    assert sc.version == 5 and sc.is_active is False

    # RefundableDeposit
    rd_svc = RefundableDepositsService(db_session)
    rd = RefundableDeposit(
        deposit_code="DEP-E3-1",
        import_file_id=imp.import_file_id,
        deposit_type="BANK_LETTER_OF_GUARANTEE",
        beneficiary_type="BANK",
        beneficiary_name="CIB",
        deposit_amount=Decimal("15000"),
    )
    db_session.add(rd)
    db_session.commit()
    _assert_409_conflict(
        lambda: rd_svc.update_deposit(rd.id, RefundableDepositUpdate(notes="x")),
        "refundable_deposits_ledger",
        None,
    )
    rd = rd_svc.update_deposit(rd.id, RefundableDepositUpdate(notes="ok", version=1))
    assert rd.version == 2
    rd = rd_svc.link_eir_return(
        rd.id,
        EirReturnLinkRequest(container_number="MSCU2222222", eir_number="EIR-3", eir_return_date=date(2026, 1, 10), version=2),
    )
    assert rd.version == 3
    rd = rd_svc.submit_claim(
        rd.id, RefundClaimSubmitRequest(claim_submission_date=date(2026, 1, 12), version=3)
    )
    assert rd.version == 4
    rd = rd_svc.settle_refund(
        rd.id, RefundSettlementRequest(refunded_amount=15000, refund_date=date(2026, 1, 20), version=4)
    )
    assert rd.version == 5
    rd = rd_svc.release_bank_lg(
        rd.id,
        BankLgReleaseRequest(release_letter_reference="LG-REL-1", release_date=date(2026, 1, 25), version=5),
    )
    assert rd.version == 6
    rd_svc.delete_deposit(rd.id, expected_version=6)
    db_session.refresh(rd)
    assert rd.version == 7 and rd.is_deleted is True
