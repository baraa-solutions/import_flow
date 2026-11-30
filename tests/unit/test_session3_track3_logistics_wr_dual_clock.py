"""
Tests for Session 3: Freight, Logistics, Demurrage & Warehousing (Track 3)
Focusing on:
1. LOG-DUAL-001: Dual-Clock Demurrage Radar (Line Demurrage USD vs Port Storage EGP).
2. LOG-CONT-002: Container-level lifecycle, EIR empty return, and security deposit zeroing.
3. WR-02: Warehouse receiving technical inspection protocol on GRN-2026-0001 and duplicate guard.
"""

from datetime import date, datetime, timedelta, timezone
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient

import main
from database.database import Base, get_db
from modules.currencies.model import Currency
from modules.import_files.model import ImportFile
from modules.demurrage_detention.model import DemurragePolicy, DemurrageTracking
from modules.demurrage_detention.schemas import (
    EmptyContainerReturnSubmit,
    ContainerIndividualUpdate,
)
from modules.demurrage_detention.service import (
    get_dual_clock_status_service,
    get_dual_clock_by_file_service,
    update_single_container_service,
    record_empty_container_return_service,
    get_containers_radar_overview_service,
)
from modules.inland_transport.model import InlandTransportBooking
from modules.smart_tasks.model import SmartTask
from modules.warehouse_receiving.model import WarehouseReceivingRecord
from modules.warehouse_receiving.schemas import (
    WarehouseReceivingCreate,
    WarehouseInspectionSubmit,
    GrnItemSchema,
)
from modules.warehouse_receiving.service import (
    create_warehouse_receiving_service,
    submit_warehouse_inspection_protocol_service,
)
from modules.containers.model import ShipmentContainer

SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"
engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture(scope="function")
def db_session():
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    db.add(Currency(currency_code="EGP", currency_name="Egyptian Pound", currency_symbol="E£", is_active=True))
    db.add(Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True))
    db.commit()
    try:
        yield db
    finally:
        db.close()
        Base.metadata.drop_all(bind=engine)


@pytest.fixture(scope="function")
def client(db_session):
    def override_get_db():
        try:
            yield db_session
        finally:
            pass

    main.app.dependency_overrides[get_db] = override_get_db
    with TestClient(main.app) as c:
        yield c
    main.app.dependency_overrides.clear()


class TestSession3Track3DualClockAndEir:

    def test_log_dual_001_radar_dual_clock_separation(self, db_session, client):
        """
        LOG-DUAL-001: فصل رادار ساعتي الغرامات (Line Demurrage USD مقابل Port Storage EGP)
        - عداد الخط الملاحي بعملة USD وسماح 14 يوم
        - عداد أرضيات الميناء بعملة EGP وسماح 5 أيام بمعدل 250 ج.م/يوم
        - تنبيه 72 ساعة الحرج عند بقاء الحاوية بالميناء واقتراب انتهاء سماح الأرضيات
        """
        imp_file = ImportFile(
            import_file_code="IMP-2026-0001",
            company_name="ECO ASSOCIATES",
            supplier_name="Global Chillers Ltd",
            current_stage="Port Operations & Clearance",
            progress_percent=88.0,
            is_active=True,
        )
        db_session.add(imp_file)
        db_session.commit()
        db_session.refresh(imp_file)

        policy = DemurragePolicy(
            carrier_name="Maersk Line",
            container_type="40ft High Cube",
            demurrage_free_days=14,
            detention_free_days=7,
            port_storage_free_days=5,
            port_storage_daily_rate_egp=250.0,
            currency="USD",
            is_active=True,
        )
        db_session.add(policy)
        db_session.commit()
        db_session.refresh(policy)

        today = date.today()
        # Discharged 3 days ago (Port storage days consumed = 3, remaining = 2 -> Critical 72h alert)
        discharge = today - timedelta(days=3)

        tracking = DemurrageTracking(
            tracking_code="TRK-2026-0001",
            import_file_id=imp_file.import_file_id,
            import_file_code=imp_file.import_file_code,
            policy_id=policy.policy_id,
            carrier_name="Maersk Line",
            bill_of_lading_no="MAEU123456789",
            port_name="Alexandria Port Berth 42",
            discharge_date=discharge,
            containers=[
                {
                    "container_no": "MSKU1234567",
                    "container_type": "40ft High Cube",
                    "gate_out_date": None,
                    "empty_return_date": None,
                    "seal_no": "ML-EG-99881",
                }
            ],
            currency="USD",
            exchange_rate=50.0,
            status="Free Time Active",
            is_active=True,
        )
        db_session.add(tracking)
        db_session.commit()

        # 1. Direct Service Call
        dual_clock = get_dual_clock_status_service(db_session, tracking.tracking_id)
        assert dual_clock.carrier_clock.carrier_name == "Maersk Line"
        assert dual_clock.carrier_clock.free_days_allowed == 14
        assert dual_clock.carrier_clock.days_consumed == 3
        assert dual_clock.carrier_clock.days_remaining == 11
        assert dual_clock.carrier_clock.currency == "USD"
        assert dual_clock.carrier_clock.status == "SAFE"

        assert dual_clock.port_storage_clock.storage_free_days == 5
        assert dual_clock.port_storage_clock.days_consumed == 3
        assert dual_clock.port_storage_clock.days_remaining == 2
        assert dual_clock.port_storage_clock.daily_rate_egp == 250.0
        assert dual_clock.port_storage_clock.is_critical_72h_warning is True
        assert dual_clock.port_storage_clock.status == "CRITICAL_72H_ALERT"
        assert dual_clock.overall_alert_level == "URGENT_STORAGE_72H"

        # 2. By File Service Call
        by_file_clock = get_dual_clock_by_file_service(db_session, imp_file.import_file_id)
        assert by_file_clock.tracking_id == tracking.tracking_id

        # 3. HTTP API Endpoints
        res1 = client.get(f"/api/v1/demurrage-detention/trackings/{tracking.tracking_id}/dual-clock")
        assert res1.status_code == 200
        data1 = res1.json()
        assert data1["carrier_clock"]["currency"] == "USD"
        assert data1["port_storage_clock"]["is_critical_72h_warning"] is True

        res2 = client.get(f"/api/v1/demurrage-detention/by-file/{imp_file.import_file_id}/dual-clock")
        assert res2.status_code == 200
        data2 = res2.json()
        assert data2["tracking_code"] == "TRK-2026-0001"

    def test_log_cont_002_container_lifecycle_eir_and_deposit_zeroing(self, db_session):
        """
        LOG-CONT-002: تتبع استلام وإرجاع الحاوية وتسجيل تقرير الفحص (EIR) وتصفير التأمين
        - تتبع كل حاوية: خروج البوابة (Gate-out) وإرجاع الحاوية الفارغة (EIR)
        - إيقاف عداد غرامات التأخير وتصفير تأمين الحاوية (Security Deposit Zeroing)
        """
        imp_file = ImportFile(
            import_file_code="IMP-2026-0001",
            company_name="ECO ASSOCIATES",
            supplier_name="Global Chillers Ltd",
            current_stage="Phase 8 - Warehouse Receiving",
            progress_percent=98.0,
            is_active=True,
        )
        db_session.add(imp_file)
        db_session.commit()

        policy = DemurragePolicy(
            carrier_name="Maersk Line",
            container_type="40ft High Cube",
            demurrage_free_days=14,
            detention_free_days=7,
            port_storage_free_days=5,
            port_storage_daily_rate_egp=250.0,
            currency="USD",
            is_active=True,
        )
        db_session.add(policy)
        db_session.commit()

        today = date.today()
        discharge = today - timedelta(days=6)
        gate_out = today - timedelta(days=1)

        tracking = DemurrageTracking(
            tracking_code="TRK-2026-0001",
            import_file_id=imp_file.import_file_id,
            import_file_code=imp_file.import_file_code,
            policy_id=policy.policy_id,
            carrier_name="Maersk Line",
            bill_of_lading_no="MAEU123456789",
            port_name="Alexandria Port Berth 42",
            discharge_date=discharge,
            containers=[
                {
                    "container_no": "MSKU1234567",
                    "container_type": "40ft High Cube",
                    "gate_out_date": gate_out.isoformat(),
                    "empty_return_date": None,
                    "seal_no": "ML-EG-99881",
                }
            ],
            currency="USD",
            exchange_rate=50.0,
            status="Free Time Active",
            is_active=True,
        )
        db_session.add(tracking)

        # Create Inland Transport Booking
        now_dt = datetime.now(timezone.utc)
        tb = InlandTransportBooking(
            transport_code="TRP-2026-0001",
            import_file_id=imp_file.import_file_id,
            waybill_number="WB-ALX-2026-001",
            carrier_name="Al-Buraq Transport",
            truck_plate_number="أ ل ج 9812",
            truck_type="FLATBED",
            driver_name="Ahmed Mansour",
            driver_phone="01012345678",
            pickup_port_location="Alexandria Port Berth 42",
            destination_warehouse="Tenth of Ramadan Factory Warehouse",
            planned_departure_at=now_dt,
            expected_arrival_at=now_dt,
            status="Arrived at Warehouse",
            is_active=True,
        )
        db_session.add(tb)

        # Create ShipmentContainer entity
        sc = ShipmentContainer(
            container_number="MSKU1234567",
            container_type="40ft High Cube",
            seal_number="ML-EG-99881",
            import_file_id=imp_file.import_file_id,
            status="At Warehouse",
            gate_out_date=gate_out,
            is_active=True,
        )
        db_session.add(sc)

        # Create pending TR-05 SmartTask
        tsk = SmartTask(
            task_code="TASK-TR05-001",
            import_file_id=imp_file.import_file_id,
            title="Empty container return and EIR verification",
            task_type="EIR",
            status="Pending",
            is_active=True,
        )
        db_session.add(tsk)
        db_session.commit()

        # Step 1: Submit Empty Return EIR with deposit zeroing
        eir_payload = EmptyContainerReturnSubmit(
            import_file_id=imp_file.import_file_id,
            eir_number="EIR-2026-9011",
            empty_return_date=today,
            depot_name="Dekheila Carrier Yard",
            returned_containers=["MSKU1234567"],
            container_condition="SOUND_CLEAN",
            security_deposit_refund_amount=15000.0,
            notes="Container returned clean and undamaged. Full deposit refunded.",
        )

        res = record_empty_container_return_service(
            db=db_session,
            payload=eir_payload,
            user="Logistics Coordinator",
        )

        # Verification of EIR return and security deposit zeroing
        assert res.eir_number == "EIR-2026-9011"
        assert res.containers_returned_count == 1
        assert res.all_containers_returned is True
        assert res.container_condition == "SOUND_CLEAN"
        assert res.security_deposit_zeroed is True
        assert res.security_deposit_refund_status == "ZEROED_REFUNDED"
        assert res.security_deposit_refund_amount == 15000.0
        assert "تصفير تأمين الحاويات بالكامل" in res.message_ar

        # Verify DB records
        db_session.refresh(tracking)
        assert tracking.status == "All Containers Returned"
        c_dict = tracking.containers[0]
        assert c_dict["empty_return_date"] == today.isoformat()
        assert c_dict["security_deposit_zeroed"] is True
        assert c_dict["deposit_refund_status"] == "ZEROED_REFUNDED"

        db_session.refresh(sc)
        assert sc.status == "Returned Empty"
        assert sc.eir_number == "EIR-2026-9011"
        assert "deposit zeroed" in sc.notes.lower()

        db_session.refresh(tb)
        assert tb.status == "Completed"

        db_session.refresh(tsk)
        assert tsk.status == "Completed"
        assert tsk.is_auto_closed is True

    def test_wr_02_warehouse_inspection_protocol_and_duplicate_guard(self, db_session):
        """
        WR-02: الفحص الفني ومحضر المطابقة المخزنية على GRN-2026-0001
        - اعتماد محضر الفحص الفني والمطابقة بنتيجة ACCEPTED_FULL
        - إعطاء رقم محضر INSP-2026-0001
        - ترقية حالة الملف إلى QC_PASSED بنسبة 99%
        - حظر تكرار إصدار GRN لنفس الملف بـ 409 WR_GRN_EXISTS
        """
        imp_file = ImportFile(
            import_file_code="IMP-2026-0001",
            company_name="ECO ASSOCIATES",
            supplier_name="Global Chillers Ltd",
            current_stage="Goods Received",
            current_stage_code="GOODS_RECEIVED",
            progress_percent=98.0,
            is_customs_released=True,
            customs_release_permit_no="REL-ALX-2026-0091",
            is_active=True,
        )
        db_session.add(imp_file)
        db_session.commit()

        # 1. Create initial GRN-2026-0001
        grn_create = WarehouseReceivingCreate(
            import_file_id=imp_file.import_file_id,
            warehouse_name="Tenth of Ramadan Factory Warehouse",
            arrival_datetime=datetime.now(timezone.utc),
            truck_plate_number="أ ل ج 9812",
            driver_name="Ahmed Kamal",
            seal_number="ML-EG-99881",
            seal_intact=True,
            grn_items=[
                GrnItemSchema(
                    item_code="CHL-AC-500TR",
                    item_name="Air Cooled Water Chillers 500TR",
                    invoiced_qty=2,
                    accepted_qty=2,
                    shortage_qty=0,
                    damaged_qty=0,
                    quarantine_flag=False,
                )
            ],
            notes="Goods received safely.",
        )
        grn_record = create_warehouse_receiving_service(db_session, grn_create, user="Warehouse Manager")
        assert grn_record.grn_code.startswith("GRN-")
        assert grn_record.status == "Goods Received"
        assert grn_record.inspection_verdict == "PENDING"

        # 2. WR-02 Duplicate GRN Guard: Creating a second GRN must raise 409 WR_GRN_EXISTS
        with pytest.raises(Exception) as exc_info:
            create_warehouse_receiving_service(db_session, grn_create, user="Warehouse Manager")
        assert "409" in str(exc_info.value) or exc_info.value.status_code == 409

        # Create active inspection task for TR-04 / WR-02
        smart_task = SmartTask(
            task_code="TSK-2026-0038",
            import_file_id=imp_file.import_file_id,
            title="Technical inspection and shortage & damage reconciliation (TR-04) - GRN-2026-0001",
            task_type="TR-04",
            status="Pending",
            is_active=True,
        )
        db_session.add(smart_task)
        db_session.commit()

        # 3. Submit Technical Inspection Protocol (WR-02 / TR-04)
        inspection_payload = WarehouseInspectionSubmit(
            inspection_date=datetime.now(timezone.utc),
            inspection_committee="لجنة الفحص الفني والمطابقة المخزنية (م. كمال عبد العزيز، م. حسام الدين)",
            inspection_verdict="ACCEPTED_FULL",
            notes="مطابق للمواصفات الفنية المعتمدة وأمر الشراء 100%. خالي من العجز والتلف.",
        )

        inspected = submit_warehouse_inspection_protocol_service(
            db=db_session,
            record_id=grn_record.receiving_id,
            schema=inspection_payload,
            user_name="Quality Inspector",
        )

        assert inspected.inspection_protocol_number is not None
        assert inspected.inspection_protocol_number.startswith("INSP-")
        assert inspected.inspection_verdict == "ACCEPTED_FULL"
        assert inspected.status == "Inspection Passed / Clean Receipt"
        assert inspected.discrepancy_rate_percent == 0.0

        # Check Import File advancement
        db_session.refresh(imp_file)
        assert imp_file.current_stage_code == "QC_PASSED"
        assert imp_file.progress_percent >= 99.0

        # Check SmartTask auto-close
        db_session.refresh(smart_task)
        assert smart_task.status == "Completed"
        assert "INSP-" in (smart_task.resolution_notes or "")
