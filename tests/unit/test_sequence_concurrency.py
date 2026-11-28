"""
Concurrency tests for sequence code generation under SQLite WAL mode.

Reproduces and verifies the fix for concurrent code collisions when multiple
threads create records via ``next_yearly_code`` simultaneously (e.g. POST
/api/v1/smart-tasks and PurchaseOrder creation).
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
import re
import secrets
import threading
import time

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from database.database import Base, get_db
import main
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.security import create_access_token, hash_password
from modules.currencies.model import Currency
from modules.file_closure.file_closure_workflow_service import _insert_closure
from modules.file_closure.model import ImportFileClosureRecord
from modules.file_closure.service import get_closure_precheck_service
from modules.import_companies.model import ImportCompany
from modules.import_files.model import ImportFile
from modules.incoterms.model import Incoterm
from modules.projects.model import Project
from modules.purchase_orders.model import PurchaseOrder
from modules.smart_tasks.model import SmartTask
from modules.smart_tasks.schemas import SmartTaskCreate
import modules.smart_tasks.service as smart_task_service
from modules.suppliers.model import Supplier
from modules.users.model import Permission, Role, RolePermission, User


def _make_wal_session_factory(db_path):
    """Create a thread-safe SQLite WAL engine matching production PRAGMAs."""
    engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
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
    return engine, sessionmaker(autocommit=False, autoflush=False, bind=engine)


@pytest.fixture
def wal_env(tmp_path):
    db_file = tmp_path / "concurrency_wal.db"
    engine, factory = _make_wal_session_factory(db_file)

    seed = factory()
    try:
        role = Role(role_code="ADMIN", name_en="Admin", name_ar="مدير", is_active=True)
        seed.add(role)
        seed.flush()

        for perm_code in (
            "import_files.edit",
            "import_files.view",
            "purchase_orders.create",
            "purchase_orders.view",
        ):
            perm = Permission(
                permission_code=perm_code,
                module_name=perm_code.split(".")[0],
                action=perm_code.split(".")[-1],
                name_en=perm_code,
                name_ar=perm_code,
            )
            seed.add(perm)
            seed.flush()
            seed.add(RolePermission(role_id=role.role_id, permission_id=perm.permission_id))

        user = User(
            username="seq_concurrency_admin",
            email="seq_concurrency_admin@example.com",
            hashed_password=hash_password(secrets.token_hex(12)),
            full_name="Concurrency Test Admin",
            role="ADMIN",
            role_id=role.role_id,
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


def _run_parallel_api_smart_tasks(client: TestClient, headers: dict, n_threads: int):
    barrier = threading.Barrier(n_threads, timeout=15)

    def _worker(idx: int):
        barrier.wait()
        resp = client.post(
            "/api/v1/smart-tasks",
            json={
                "title": f"Concurrent Task #{idx}",
                "description": "Thread-safe sequence verification",
                "task_type": "Manual To-Do",
                "priority": "Medium",
            },
            headers=headers,
        )
        body = resp.json() if "application/json" in resp.headers.get("content-type", "") else resp.text
        return idx, resp.status_code, body

    with ThreadPoolExecutor(max_workers=n_threads) as pool:
        futures = [pool.submit(_worker, i) for i in range(n_threads)]
        return [f.result(timeout=60) for f in futures]


@pytest.mark.parametrize("n_threads", [10, 20])
def test_smart_tasks_concurrent_api_posts_produce_unique_codes(wal_env, n_threads):
    factory, headers = wal_env
    with TestClient(main.app, raise_server_exceptions=False) as client:
        results = _run_parallel_api_smart_tasks(client, headers, n_threads)

    failures = [(idx, code, body) for idx, code, body in results if code != 201]
    assert not failures, f"{len(failures)}/{n_threads} concurrent POST /api/v1/smart-tasks failed: {failures[:5]}"

    codes = [body["task_code"] for _, _, body in results]
    year = datetime.now().year
    pattern = re.compile(rf"^TSK-{year}-\d{{4,}}$")
    assert all(pattern.match(c) for c in codes), f"Unexpected code format: {codes}"
    assert len(codes) == n_threads
    assert len(set(codes)) == n_threads, f"Duplicate codes returned: {codes}"

    check = factory()
    try:
        db_count = check.query(SmartTask).count()
        assert db_count == n_threads
    finally:
        check.close()


def test_smart_tasks_concurrent_service_creates_produce_unique_codes(wal_env):
    factory, _ = wal_env
    n_threads = 20
    barrier = threading.Barrier(n_threads, timeout=15)

    def _worker(idx: int):
        db = factory()
        try:
            barrier.wait()
            task = smart_task_service.create_task_service(
                db,
                SmartTaskCreate(title=f"Service Concurrent Task #{idx}"),
                user_name="ConcurrencyTester",
            )
            return idx, None, task.task_code
        except Exception as exc:
            return idx, repr(exc), None
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=n_threads) as pool:
        results = [f.result(timeout=60) for f in [pool.submit(_worker, i) for i in range(n_threads)]]

    errors = [(idx, err) for idx, err, _ in results if err is not None]
    assert not errors, f"{len(errors)}/{n_threads} concurrent service creates failed: {errors[:5]}"

    codes = [code for _, _, code in results]
    assert len(codes) == n_threads
    assert len(set(codes)) == n_threads

    check = factory()
    try:
        assert check.query(SmartTask).count() == n_threads
    finally:
        check.close()


def test_smart_tasks_concurrent_preserves_existing_sequence_and_foreign_suffixes(wal_env):
    factory, headers = wal_env
    year = datetime.now().year
    seed = factory()
    try:
        seed.add_all(
            [
                SmartTask(task_code=f"TSK-{year}-0005", title="Existing task 5"),
                SmartTask(task_code=f"TSK-{year}-SPECIAL", title="Non-digit suffix task"),
                SmartTask(task_code=f"TSK-{year - 1}-0099", title="Previous year task"),
            ]
        )
        seed.commit()
    finally:
        seed.close()

    with TestClient(main.app, raise_server_exceptions=False) as client:
        results = _run_parallel_api_smart_tasks(client, headers, 10)

    failures = [(idx, code, body) for idx, code, body in results if code != 201]
    assert not failures, f"Failed: {failures}"
    codes = sorted(body["task_code"] for _, _, body in results)
    assert codes == [f"TSK-{year}-{n:04d}" for n in range(6, 16)]


def test_purchase_orders_concurrent_api_posts_produce_unique_codes(wal_env):
    factory, headers = wal_env
    seed = factory()
    try:
        company = ImportCompany(
            importer_name="Concurrency Co",
            country="Egypt",
            address="Cairo",
            importer_id="IMP-CONC-1",
            importer_id_expiry=date.today() + timedelta(days=180),
            vat_id="VAT-CONC-1",
            vat_id_expiry=date.today() + timedelta(days=180),
            registration_number="REG-CONC-1",
            registration_expiry=date.today() + timedelta(days=180),
            is_active=True,
        )
        supplier = Supplier(
            supplier_code="SUP-CONC-1",
            company_name="Supplier Conc",
            supplier_type="Manufacturer",
            registration_type="CargoX",
            foreign_exporter_id="EXP-CONC-1",
            foreign_exporter_country="Germany",
            foreign_exporter_country_code="DE",
            address="Berlin",
            is_active=True,
        )
        incoterm = Incoterm(incoterm_code="FOB", incoterm_name="Free On Board", is_active=True)
        currency = Currency(currency_code="USD", currency_name="US Dollar", currency_symbol="$", is_active=True)
        seed.add_all([company, supplier, incoterm, currency])
        seed.flush()

        project = Project(
            project_code="PRJ-2026-001",
            project_name="Conc Project",
            project_owner="Eng. Conc",
            company_id=company.company_id,
            supplier_id=supplier.supplier_id,
            incoterm_id=incoterm.incoterm_id,
            is_active=True,
        )
        seed.add(project)
        seed.commit()
        ids = {
            "project_id": project.project_id,
            "company_id": company.company_id,
            "supplier_id": supplier.supplier_id,
            "incoterm_id": incoterm.incoterm_id,
            "currency_id": currency.currency_id,
        }
    finally:
        seed.close()

    n_threads = 20
    barrier = threading.Barrier(n_threads, timeout=15)
    with TestClient(main.app, raise_server_exceptions=False) as client:

        def _worker(idx: int):
            barrier.wait()
            resp = client.post(
                "/api/v1/purchase-orders",
                json={
                    **ids,
                    "po_reference": f"CONC-PO-{idx}",
                    "exchange_rate": 50.0,
                },
                headers=headers,
            )
            body = resp.json() if "application/json" in resp.headers.get("content-type", "") else resp.text
            return idx, resp.status_code, body

        with ThreadPoolExecutor(max_workers=n_threads) as pool:
            results = [f.result(timeout=60) for f in [pool.submit(_worker, i) for i in range(n_threads)]]

    failures = [(idx, code, body) for idx, code, body in results if code != 201]
    assert not failures, f"{len(failures)}/{n_threads} concurrent POST /api/v1/purchase-orders failed: {failures[:5]}"

    year = datetime.now().year
    po_numbers = [body["po_number"] for _, _, body in results]
    pattern = re.compile(rf"^PO-{year}-\d{{3,}}$")
    assert all(pattern.match(n) for n in po_numbers), f"Unexpected PO number format: {po_numbers}"
    assert len(po_numbers) == n_threads
    assert len(set(po_numbers)) == n_threads, f"Duplicate PO numbers: {po_numbers}"
    assert sorted(po_numbers) == [f"PO-{year}-{i:03d}" for i in range(1, n_threads + 1)]

    check = factory()
    try:
        assert check.query(PurchaseOrder).count() == n_threads
    finally:
        check.close()


def _seed_import_files(factory, count: int, prefix: str) -> list[int]:
    seed = factory()
    try:
        company = ImportCompany(
            importer_name=f"{prefix} Co",
            country="Egypt",
            address="Cairo",
            importer_id=f"IMP-{prefix}",
            importer_id_expiry=date.today() + timedelta(days=180),
            vat_id=f"VAT-{prefix}",
            vat_id_expiry=date.today() + timedelta(days=180),
            registration_number=f"REG-{prefix}",
            registration_expiry=date.today() + timedelta(days=180),
            is_active=True,
        )
        seed.add(company)
        seed.flush()

        files = [
            ImportFile(
                import_file_code=f"IMP-{prefix}-{i:03d}",
                company_id=company.company_id,
                company_name=company.importer_name,
                supplier_name="Supplier Test",
                po_number=f"PO-{prefix}-{i:03d}",
                status="In Progress",
                progress_percent=95.0,
                is_active=True,
            )
            for i in range(count)
        ]
        seed.add_all(files)
        seed.commit()
        return [f.import_file_id for f in files]
    finally:
        seed.close()


def test_closure_precheck_does_not_block_concurrent_writers(wal_env):
    """Read-only GET /closure-precheck preview must not hold SQLite BEGIN IMMEDIATE."""
    factory, _ = wal_env
    file_id = _seed_import_files(factory, 1, "PRECHECK")[0]

    precheck_ready = threading.Event()
    writer_done = threading.Event()
    preview_result = {}
    writer_result = {}

    def _run_preview():
        preview_db = factory()
        try:
            resp = get_closure_precheck_service(preview_db, file_id)
            dbapi_conn = preview_db.connection().connection.dbapi_connection
            preview_result["code"] = resp.certificate_code_preview
            preview_result["in_tx"] = bool(getattr(dbapi_conn, "in_transaction", False))
            precheck_ready.set()
            # Keep the read-only session open while a concurrent writer runs.
            preview_result["writer_completed_while_open"] = writer_done.wait(timeout=1.0)
        finally:
            preview_db.close()

    def _run_writer():
        assert precheck_ready.wait(timeout=10), "Timed out waiting for precheck preview"
        writer_db = factory()
        try:
            t0 = time.perf_counter()
            task = smart_task_service.create_task_service(
                writer_db,
                SmartTaskCreate(title="Concurrent write during closure precheck"),
                user_name="ConcurrencyTester",
            )
            writer_result["elapsed"] = time.perf_counter() - t0
            writer_result["task_code"] = task.task_code
        except Exception as exc:
            writer_result["error"] = repr(exc)
        finally:
            writer_done.set()
            writer_db.close()

    t1 = threading.Thread(target=_run_preview)
    t2 = threading.Thread(target=_run_writer)
    t1.start()
    t2.start()
    t1.join(timeout=15)
    t2.join(timeout=15)

    year = datetime.now().year
    assert preview_result.get("code") == f"CLR-{year}-0001"
    assert "error" not in writer_result, f"Writer failed: {writer_result.get('error')}"
    assert not preview_result.get("in_tx"), "Read-only closure precheck opened a SQLite write transaction"
    assert preview_result.get("writer_completed_while_open"), (
        f"Concurrent write waited for open precheck session (blocked {writer_result.get('elapsed', -1):.3f}s)"
    )
    assert writer_result["elapsed"] < 0.5, (
        f"Concurrent writer blocked for {writer_result['elapsed']:.3f}s behind read-only precheck"
    )
    assert writer_result["task_code"].startswith(f"TSK-{year}-")


def test_insert_closure_still_acquires_lock_and_generates_unique_codes_concurrently(wal_env):
    """Write path _insert_closure keeps acquire_lock=True and serializes concurrent inserts."""
    factory, _ = wal_env
    file_ids = _seed_import_files(factory, 12, "CLOSURE")

    # 1) Verify _insert_closure acquires SQLite write transaction (blocks second writer until commit).
    holder_ready = threading.Event()
    writer2_done = threading.Event()
    lock_state = {}

    def _holder():
        db1 = factory()
        try:
            rec = _insert_closure(
                db1,
                {
                    "import_file_id": file_ids[0],
                    "closure_checklist": {},
                    "auditor_name": "Lock Holder",
                    "archive_location": "Vault A",
                    "status": "Draft",
                },
            )
            dbapi_conn = db1.connection().connection.dbapi_connection
            lock_state["holder_code"] = rec.closure_code
            lock_state["in_tx"] = bool(getattr(dbapi_conn, "in_transaction", False))
            holder_ready.set()
            lock_state["finished_while_held"] = writer2_done.wait(timeout=0.35)
            db1.commit()
        finally:
            db1.close()

    def _contender():
        assert holder_ready.wait(timeout=10)
        db2 = factory()
        try:
            t0 = time.perf_counter()
            rec2 = _insert_closure(
                db2,
                {
                    "import_file_id": file_ids[1],
                    "closure_checklist": {},
                    "auditor_name": "Contender",
                    "archive_location": "Vault B",
                    "status": "Draft",
                },
            )
            db2.commit()
            lock_state["contender_code"] = rec2.closure_code
            lock_state["contender_elapsed"] = time.perf_counter() - t0
        finally:
            writer2_done.set()
            db2.close()

    th1 = threading.Thread(target=_holder)
    th2 = threading.Thread(target=_contender)
    th1.start()
    th2.start()
    th1.join(timeout=15)
    th2.join(timeout=15)

    assert lock_state.get("in_tx") is True
    assert lock_state.get("finished_while_held") is False
    assert lock_state["contender_code"] != lock_state["holder_code"]

    # 2) Verify 10 parallel _insert_closure calls produce unique sequential CLR codes.
    concurrent_ids = file_ids[2:]
    barrier = threading.Barrier(len(concurrent_ids), timeout=15)

    def _worker(fid: int):
        db = factory()
        try:
            barrier.wait()
            rec = _insert_closure(
                db,
                {
                    "import_file_id": fid,
                    "closure_checklist": {},
                    "auditor_name": f"Auditor-{fid}",
                    "archive_location": "Vault Concurrent",
                    "status": "Draft",
                },
            )
            code = rec.closure_code
            db.commit()
            return fid, None, code
        except Exception as exc:
            db.rollback()
            return fid, repr(exc), None
        finally:
            db.close()

    with ThreadPoolExecutor(max_workers=len(concurrent_ids)) as pool:
        results = [f.result(timeout=60) for f in [pool.submit(_worker, fid) for fid in concurrent_ids]]

    errors = [(fid, err) for fid, err, _ in results if err is not None]
    assert not errors, f"Concurrent _insert_closure failures: {errors[:5]}"

    codes = [code for _, _, code in results]
    year = datetime.now().year
    pattern = re.compile(rf"^CLR-{year}-\d{{4,}}$")
    assert all(pattern.match(c) for c in codes), f"Unexpected closure codes: {codes}"
    assert len(set(codes)) == len(concurrent_ids)
    assert len({*codes, lock_state["holder_code"], lock_state["contender_code"]}) == 12

    check = factory()
    try:
        assert check.query(ImportFileClosureRecord).count() == 12
    finally:
        check.close()
