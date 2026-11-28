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

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from database.database import Base, get_db
import main
from modules.auth.permissions import invalidate_permission_cache
from modules.auth.security import create_access_token, hash_password
from modules.currencies.model import Currency
from modules.import_companies.model import ImportCompany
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
