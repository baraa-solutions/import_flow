"""
Unit Tests for Smart Email Listener (INT-EMAIL-010)
"""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import re
import secrets
import threading

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

import main
from database.database import Base, get_db
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.security import create_access_token, hash_password
from modules.import_companies.model import ImportCompany
from modules.import_documentation.model import CustomsDeclarationDraft
from modules.suppliers.model import Supplier
from modules.external_service_providers.model import ExternalServiceProvider
from modules.import_files.model import ImportFile
from modules.smart_tasks.model import SmartTask
from modules.smart_email_listener.model import InboundEmailLog
from modules.users.model import User
from modules.smart_email_listener.schemas import (
    InboundEmailCreate,
    InboundEmailParsePreviewRequest,
    TaskRouteApprovalItem,
    TasksBatchApprovalRequest,
)
from modules.smart_email_listener.service import (
    preview_arrival_notice_service,
    process_inbound_email_service,
    approve_and_route_tasks_service,
)
import modules.smart_email_listener.repository as repo


@pytest.fixture
def db_session():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    Session = sessionmaker(bind=engine)
    session = Session()

    company = ImportCompany(
        importer_name="شركة الفتح للاستيراد والتصدير",
        country="Egypt",
        address="القاهرة - مصر",
        importer_id="IMP-TEST-001",
        importer_id_expiry=date(2030, 1, 1),
        vat_id="100200300",
        vat_id_expiry=date(2030, 1, 1),
        registration_number="REG-998877",
        registration_expiry=date(2030, 1, 1),
    )
    supplier = Supplier(
        company_name="Global Steel Mills Ltd",
        supplier_code="SUP-GSM-001",
        supplier_type="Manufacturer",
        registration_type="Commercial Registration",
        foreign_exporter_id="EXP-GSM-001",
        foreign_exporter_country="Germany",
        foreign_exporter_country_code="DE",
        address="Hamburg, Germany",
    )
    carrier = ExternalServiceProvider(
        partner_code="PRV-MSK-001",
        partner_name="Maersk Line Egypt",
        partner_type="Shipping Line",
    )
    session.add_all([company, supplier, carrier])
    session.commit()

    import_file = ImportFile(
        import_file_code="IMP-2026-00088",
        company_id=company.company_id,
        company_name=company.importer_name,
        supplier_id=supplier.supplier_id,
        supplier_name=supplier.company_name,
        status="Open",
        current_stage="Phase 3 - Cargo Preparation & Shipping",
        required_eta=date(2026, 9, 20),
    )
    session.add(import_file)
    session.commit()

    from modules.import_documentation.model import CustomsDeclarationDraft
    decl = CustomsDeclarationDraft(
        declaration_code="DEC-2026-001",
        import_file_id=import_file.import_file_id,
        acid_number="1234567890123456789",
        bl_number="MSK9876543210",
        declaration_status="Draft Prepared",
    )
    session.add(decl)
    session.commit()

    yield session
    session.close()


class TestSmartEmailListener:
    def test_preview_arrival_notice_parsing(self):
        email_body = """
        DEAR CUSTOMER,
        PLEASE BE ADVISED THAT VESSEL MSC OSCAR VOYAGE 2401W
        IS SCHEDULED TO ARRIVE AT ALEXANDRIA PORT.
        BILL OF LADING: MEDU123456789
        ESTIMATED TIME OF ARRIVAL (ETA): 2026-09-25
        CONTAINERS:
        MSCU1234567
        MSCU7654321
        KINDLY ARRANGE PAYMENT OF DELIVERY ORDER CHARGES.
        """
        req = InboundEmailParsePreviewRequest(
            subject="ARRIVAL NOTICE - B/L: MEDU123456789 - MSC OSCAR",
            body_text=email_body,
        )
        result = preview_arrival_notice_service(req)

        assert result.extracted_bl_number == "MEDU123456789"
        assert result.extracted_eta == date(2026, 9, 25)
        assert result.extracted_vessel == "MSC OSCAR"
        assert result.extracted_voyage == "2401W"
        assert "MSCU1234567" in result.extracted_containers
        assert "MSCU7654321" in result.extracted_containers

    def test_process_inbound_email_with_matching_import_file(self, db_session):
        email_body = """
        Arrival Notice / Cargo Notification
        Vessel: MAERSK MC-KINNEY MOLLER
        Voyage: 007E
        B/L No: MSK9876543210
        ETA: 2026-09-28
        Container: MSKU9988776
        Please settle all terminal & delivery order fees.
        """
        email_create = InboundEmailCreate(
            sender_email="arrival@maersk.com",
            subject="Notice of Cargo Arrival MSK9876543210",
            body_text=email_body,
        )

        res = process_inbound_email_service(db_session, email_create, user="TestAgent")

        assert res.is_matched_file is True
        assert res.import_file_id is not None
        assert res.import_file_code == "IMP-2026-00088"
        assert res.extracted_bl_number == "MSK9876543210"
        assert res.extracted_eta == date(2026, 9, 28)
        assert res.payment_task_created is True
        assert res.task_id is not None

        # Verify ImportFile ETA updated
        matched_file = db_session.query(ImportFile).filter_by(import_file_id=res.import_file_id).first()
        assert matched_file.required_eta == date(2026, 9, 28)

        # Verify SmartTask created
        task = db_session.query(SmartTask).filter_by(task_id=res.task_id).first()
        assert task is not None
        assert task.title.startswith("Pay the delivery order charges")
        assert task.msg_code == "EMAIL_TASK_DELIVERY_ORDER_PAYMENT"
        assert task.import_file_code == "IMP-2026-00088"
        assert task.priority == "High"

        # Verify Email Log created
        logs = repo.get_email_logs(db_session)
        assert len(logs) == 1
        assert logs[0].extracted_bl_number == "MSK9876543210"
        assert logs[0].task_id == task.task_id

    def test_process_inbound_email_without_matching_import_file(self, db_session):
        email_body = """
        ARRIVAL NOTICE
        B/L: CMA9999999999
        ETA: 2026-10-05
        VESSEL: CMA CGM ANTOINE
        """
        email_create = InboundEmailCreate(
            sender_email="import@cma-cgm.com",
            subject="Arrival Notice CMA9999999999",
            body_text=email_body,
        )

        res = process_inbound_email_service(db_session, email_create, user="TestAgent")

        assert res.is_matched_file is False
        assert res.import_file_id is None
        assert res.extracted_bl_number == "CMA9999999999"
        assert res.payment_task_created is False
        assert res.task_id is None

        logs = repo.get_email_logs(db_session)
        assert len(logs) == 1
        assert logs[0].processing_status == "Unmatched_BL"

    def test_process_inbound_email_with_acid_match(self, db_session):
        email_body = """
        Dear Sir,
        Please note the status update for Egyptian customs declaration.
        ACID: 1234567890123456789
        Estimated arrival date is 2026-09-30.
        """
        email_create = InboundEmailCreate(
            sender_email="customs@cargo-egypt.com",
            subject="ACID Update 1234567890123456789",
            body_text=email_body,
        )
        res = process_inbound_email_service(db_session, email_create, user="TestAgent")

        assert res.is_matched_file is True
        assert res.import_file_id is not None
        assert res.import_file_code == "IMP-2026-00088"
        assert res.payment_task_created is True

    def test_process_inbound_email_with_project_name_match(self, db_session):
        # Update import file custom name
        file = db_session.query(ImportFile).filter_by(import_file_code="IMP-2026-00088").first()
        file.custom_file_number = "Monorail Orascom Project"
        db_session.commit()

        email_create = InboundEmailCreate(
            sender_email="shipping@orascom.com",
            subject="RE: Condenser Fan Failure - Monorail Orascom Project",
            body_text="Kindly check the attached shipping invoice and ETA.",
        )
        res = process_inbound_email_service(db_session, email_create, user="TestAgent")

        assert res.is_matched_file is True
        assert res.import_file_id == file.import_file_id
        assert res.payment_task_created is True

    def test_false_positive_words_excluded_from_bl(self):
        email_body = """
        BL signed by carrier.
        BL loading confirmed for tomorrow.
        BL description attached.
        BL uemail acknowledged.
        """
        req = InboundEmailParsePreviewRequest(
            subject="Documentation updates",
            body_text=email_body,
        )
        res = preview_arrival_notice_service(req)
        assert res.extracted_bl_number is None

    def test_batch_approve_and_route_tasks(self, db_session):
        file = db_session.query(ImportFile).filter_by(import_file_code="IMP-2026-00088").first()
        req = TasksBatchApprovalRequest(
            tasks=[
                TaskRouteApprovalItem(
                    import_file_id=file.import_file_id,
                    import_file_code=file.import_file_code,
                    title="سداد مصاريف إذن تسليم ملاحي معتمد",
                    description="تم الاعتماد من المستخدم وتوجيهه لفريق التخليص",
                    assigned_user="Clearance Team",
                    priority="Critical",
                    due_date="2026-09-30",
                    reminder_type="Arrival Notice Payment",
                )
            ]
        )
        result = approve_and_route_tasks_service(db_session, req, user_name="Ahmed Sorour")
        assert result.approved_count == 1
        assert len(result.created_task_ids) == 1

        # Verify task was saved with assigned user and priority
        task = db_session.query(SmartTask).filter_by(task_id=result.created_task_ids[0]).first()
        assert task is not None
        assert task.assigned_user == "Clearance Team"
        assert task.priority == "Critical"
        assert task.due_date == "2026-09-30"
        assert task.created_by == "Ahmed Sorour" or task.updated_by == "Ahmed Sorour"


@pytest.fixture
def wal_listener_env(tmp_path):
    """Thread-safe SQLite WAL environment matching production PRAGMAs."""
    db_file = tmp_path / "listener_concurrency_wal.db"
    engine = create_engine(
        f"sqlite:///{db_file.as_posix()}",
        echo=False,
        pool_size=25,
        max_overflow=25,
        pool_timeout=30,
        connect_args={"check_same_thread": False, "timeout": 30},
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record):
        cursor = dbapi_connection.cursor()
        try:
            cursor.execute("PRAGMA journal_mode = WAL;")
            cursor.execute("PRAGMA synchronous = NORMAL;")
            cursor.execute("PRAGMA foreign_keys = ON;")
            cursor.execute("PRAGMA busy_timeout = 30000;")
        finally:
            cursor.close()

    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    seed = factory()
    try:
        user = User(
            username="listener_conc_admin",
            email="listener_conc_admin@example.com",
            hashed_password=hash_password(secrets.token_hex(12)),
            full_name="Listener Concurrency Admin",
            role="ADMIN",
            is_active=True,
        )
        seed.add(user)
        seed.commit()
        seed.refresh(user)
        token = create_access_token({"sub": str(user.user_id), "username": user.username, "role": user.role})
    finally:
        seed.close()

    def _override_get_db():
        session = factory()
        try:
            yield session
        finally:
            session.close()

    invalidate_permission_cache()
    main.app.dependency_overrides[get_db] = _override_get_db
    try:
        yield factory, {"Authorization": f"Bearer {token}"}
    finally:
        main.app.dependency_overrides.pop(get_db, None)
        invalidate_permission_cache()
        engine.dispose()


def _seed_files_for_listener(factory, count: int, prefix: str) -> list[tuple[int, str, str]]:
    seed = factory()
    try:
        company = ImportCompany(
            importer_name=f"{prefix} Importer",
            country="Egypt",
            address="Cairo",
            importer_id=f"IMP-{prefix}",
            importer_id_expiry=date.today() + timedelta(days=180),
            vat_id=f"VAT-{prefix}",
            vat_id_expiry=date.today() + timedelta(days=180),
            registration_number=f"REG-{prefix}",
            registration_expiry=date.today() + timedelta(days=180),
        )
        supplier = Supplier(
            company_name=f"{prefix} Supplier",
            supplier_code=f"SUP-{prefix}",
            supplier_type="Manufacturer",
            registration_type="CargoX",
            foreign_exporter_id=f"EXP-{prefix}",
            foreign_exporter_country="Germany",
            foreign_exporter_country_code="DE",
            address="Berlin",
        )
        seed.add_all([company, supplier])
        seed.flush()

        seeded = []
        for idx in range(count):
            imp = ImportFile(
                import_file_code=f"IMP-{prefix}-{idx:03d}",
                company_id=company.company_id,
                company_name=company.importer_name,
                supplier_id=supplier.supplier_id,
                supplier_name=supplier.company_name,
                status="Open",
            )
            seed.add(imp)
            seed.flush()
            bl_no = f"MSKU{prefix}{idx:05d}"
            seed.add(
                CustomsDeclarationDraft(
                    declaration_code=f"DEC-{prefix}-{idx:03d}",
                    import_file_id=imp.import_file_id,
                    acid_number=f"12345678901234{idx:05d}",
                    bl_number=bl_no,
                    declaration_status="Draft Prepared",
                )
            )
            seeded.append((imp.import_file_id, imp.import_file_code, bl_no))
        seed.commit()
        return seeded
    finally:
        seed.close()


class TestListenerTaskCodeConcurrency:
    def test_concurrent_batch_approve_and_route_tasks_api_produce_unique_arv_codes(self, wal_listener_env):
        factory, headers = wal_listener_env
        files = _seed_files_for_listener(factory, 10, "ARV")
        n_threads = len(files)
        barrier = threading.Barrier(n_threads, timeout=15)

        with TestClient(main.app, raise_server_exceptions=False) as client:
            def _worker(idx: int):
                fid, fcode, _ = files[idx]
                barrier.wait()
                resp = client.post(
                    "/api/v1/smart-email/approve-and-route-tasks",
                    json={
                        "tasks": [
                            {
                                "import_file_id": fid,
                                "import_file_code": fcode,
                                "title": f"Approve task #{idx}",
                                "priority": "High",
                                "reminder_type": "Arrival Notice Payment",
                            }
                        ]
                    },
                    headers=headers,
                )
                body = resp.json() if "application/json" in resp.headers.get("content-type", "") else resp.text
                return idx, resp.status_code, body

            with ThreadPoolExecutor(max_workers=n_threads) as pool:
                results = [f.result(timeout=60) for f in [pool.submit(_worker, i) for i in range(n_threads)]]

        failures = [(idx, st, body) for idx, st, body in results if st != 200]
        assert not failures, f"{len(failures)}/{n_threads} concurrent batch approve failed: {failures[:5]}"

        task_ids = [body["created_task_ids"][0] for _, _, body in results]
        check = factory()
        try:
            tasks = check.query(SmartTask).filter(SmartTask.task_id.in_(task_ids)).all()
            codes = sorted(t.task_code for t in tasks)
        finally:
            check.close()

        assert len(codes) == n_threads
        assert len(set(codes)) == n_threads
        assert all(re.match(r"^TSK-ARV-\d{5,}$", c) for c in codes), f"Unexpected code format: {codes}"

    def test_concurrent_incoming_email_api_produce_unique_arv_codes(self, wal_listener_env):
        factory, headers = wal_listener_env
        files = _seed_files_for_listener(factory, 10, "INB")
        n_threads = len(files)
        barrier = threading.Barrier(n_threads, timeout=15)

        with TestClient(main.app, raise_server_exceptions=False) as client:
            def _worker(idx: int):
                _, _, bl_no = files[idx]
                barrier.wait()
                resp = client.post(
                    "/api/v1/smart-email/incoming",
                    json={
                        "sender_email": f"carrier{idx}@shipping.com",
                        "subject": f"Arrival Notice B/L {bl_no}",
                        "body_text": f"Arrival notice\nB/L No: {bl_no}\nETA: 2026-10-15\nPlease settle D/O fees.",
                    },
                    headers=headers,
                )
                body = resp.json() if "application/json" in resp.headers.get("content-type", "") else resp.text
                return idx, resp.status_code, body

            with ThreadPoolExecutor(max_workers=n_threads) as pool:
                results = [f.result(timeout=60) for f in [pool.submit(_worker, i) for i in range(n_threads)]]

        failures = [(idx, st, body) for idx, st, body in results if st != 201]
        assert not failures, f"{len(failures)}/{n_threads} concurrent incoming failed: {failures[:5]}"

        codes = sorted(body["task_code"] for _, _, body in results)
        assert len(codes) == n_threads
        assert len(set(codes)) == n_threads
        assert all(c and re.match(r"^TSK-ARV-\d{5,}$", c) for c in codes), f"Unexpected code format: {codes}"

    def test_arv_code_survives_gaps_and_non_numeric_suffixes(self, wal_listener_env):
        factory, _ = wal_listener_env
        files = _seed_files_for_listener(factory, 2, "GAP")

        seed = factory()
        try:
            # 2 rows total, highest numeric ARV suffix is 00003: count()+1 would collide on TSK-ARV-00003.
            seed.add_all(
                [
                    SmartTask(task_code="TSK-ARV-00003", title="Existing gap task"),
                    SmartTask(task_code="TSK-ARV-CUSTOM", title="Custom suffix"),
                ]
            )
            seed.commit()
        finally:
            seed.close()

        db = factory()
        try:
            fid1, fcode1, _ = files[0]
            count, ids = repo.batch_approve_and_route_tasks(
                db,
                [{"import_file_id": fid1, "import_file_code": fcode1, "reminder_type": "A"}],
                user_name="Tester",
            )
            assert count == 1
            created_batch_task = db.get(SmartTask, ids[0])
            assert created_batch_task.task_code == "TSK-ARV-00004"

            fid2, _, bl2 = files[1]
            imp2 = db.get(ImportFile, fid2)
            created_do_task = repo.create_delivery_order_payment_task(db, imp2, bl_number=bl2)
            assert created_do_task.task_code == "TSK-ARV-00005"
        finally:
            db.close()
