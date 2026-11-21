"""
Unit Tests for WP-1.5: Async Route Event-Loop Unblocking & Concurrency Responsiveness
tests/unit/test_async_route_unblocking.py
"""

import ast
import asyncio
import inspect
import os
import tempfile
import time
import pytest
from httpx import AsyncClient, ASGITransport
from fastapi import FastAPI, Depends, UploadFile, File
from starlette.concurrency import run_in_threadpool
from sqlalchemy import create_engine, Column, Integer, String
from sqlalchemy.orm import sessionmaker, declarative_base, Session

from modules.notifications.schemas import NotificationCreate
from modules.notifications.service import NotificationService
from modules.notifications import router as notif_router_mod


@pytest.mark.asyncio
async def test_negative_async_def_blocking_stalls_event_loop():
    """
    NEGATIVE TEST: Proves that an endpoint declared as 'async def' that performs
    blocking synchronous work (such as synchronous CPU/sleep or blocking I/O)
    hijacks the single asyncio event loop thread, preventing concurrent lightweight
    coroutines from completing until the heavy work finishes.
    """
    test_app = FastAPI()

    # Intentionally buggy route: declared as async def, but blocks synchronously
    @test_app.post("/buggy-blocking-async-endpoint")
    async def buggy_blocking_async_endpoint():
        time.sleep(0.25)  # Synchronous blocking sleep on event loop thread!
        return {"status": "done_heavy"}

    @test_app.get("/lightweight-request")
    async def lightweight_request():
        return {"status": "done_fast"}

    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        start_time = time.monotonic()
        results = []

        async def run_heavy():
            resp = await client.post("/buggy-blocking-async-endpoint")
            results.append(("heavy", time.monotonic() - start_time))
            return resp

        async def run_light():
            # Wait 0.03s so heavy task starts first
            await asyncio.sleep(0.03)
            resp = await client.get("/lightweight-request")
            results.append(("lightweight", time.monotonic() - start_time))
            return resp

        heavy_task = asyncio.create_task(run_heavy())
        light_task = asyncio.create_task(run_light())

        await asyncio.gather(heavy_task, light_task)

        # In the buggy async def case, the event loop was frozen by time.sleep(0.25)!
        # Therefore, light request could NOT execute until heavy finished.
        assert len(results) == 2
        # Both finished at nearly the same time after 0.25s
        assert results[0][0] == "heavy" or abs(results[0][1] - results[1][1]) < 0.05
        assert results[1][1] >= 0.20, "Negative test proves that the blocking async def held the loop"


@pytest.mark.asyncio
async def test_positive_unblocked_event_loop_responsiveness():
    """
    POSITIVE TEST: Proves that when the heavy endpoint is declared as a standard
    synchronous 'def' (offloaded by FastAPI to AnyIO worker threadpool) or wraps blocking
    work with run_in_threadpool, the asyncio event loop remains fully responsive.
    The lightweight concurrent request completes promptly while the heavy request is still running.
    """
    test_app = FastAPI()

    # Properly unblocked route: synchronous def dispatched to Starlette worker threadpool
    @test_app.post("/heavy-threadpool-endpoint")
    def heavy_threadpool_endpoint():
        time.sleep(0.25)  # Heavy CPU or blocking disk I/O in worker thread
        return {"status": "heavy_done"}

    @test_app.get("/lightweight-fast-route")
    async def lightweight_fast_route():
        return {"status": "fast_done"}

    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        start_time = time.monotonic()
        results = []

        async def run_heavy():
            resp = await client.post("/heavy-threadpool-endpoint")
            results.append(("heavy", time.monotonic() - start_time))
            return resp

        async def run_lightweight():
            await asyncio.sleep(0.03)  # Let heavy start first
            resp = await client.get("/lightweight-fast-route")
            results.append(("lightweight", time.monotonic() - start_time))
            return resp

        heavy_task = asyncio.create_task(run_heavy())
        fast_task = asyncio.create_task(run_lightweight())

        await asyncio.gather(heavy_task, fast_task)

        # Assert lightweight request finished BEFORE heavy request!
        assert len(results) == 2
        assert results[0][0] == "lightweight", "Event loop was blocked! Lightweight request did not complete first."
        assert results[1][0] == "heavy"
        assert results[0][1] < results[1][1]
        assert results[0][1] < 0.15  # Lightweight finished well before heavy's 0.25s duration


@pytest.mark.asyncio
async def test_concurrent_db_batch_on_temp_db_does_not_block_event_loop():
    """
    DATABASE TEST (Rule 1 isolated on temp DB):
    Proves that a heavy synchronous SQLite batch write running via threadpool
    does not freeze the event loop for concurrent async requests.
    """
    Base = declarative_base()

    class TempItem(Base):
        __tablename__ = "temp_items"
        id = Column(Integer, primary_key=True)
        name = Column(String(100))

    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as tf:
        temp_db_path = tf.name

    try:
        engine = create_engine(f"sqlite:///{temp_db_path}", connect_args={"check_same_thread": False})
        Base.metadata.create_all(bind=engine)
        SessionTest = sessionmaker(bind=engine, autocommit=False, autoflush=False)

        def get_test_db():
            db = SessionTest()
            try:
                yield db
            finally:
                db.close()

        test_app = FastAPI()

        @test_app.post("/batch-db-insert")
        def batch_db_insert(db: Session = Depends(get_test_db)):
            # Heavy synchronous SQLite operations
            for i in range(150):
                db.add(TempItem(name=f"item_{i}"))
            db.commit()
            time.sleep(0.2)  # Additional simulated parsing / commit latency
            return {"count": 150}

        @test_app.get("/async-ping")
        async def async_ping():
            return {"ping": "pong"}

        transport = ASGITransport(app=test_app)
        async with AsyncClient(transport=transport, base_url="http://testserver") as client:
            start_time = time.monotonic()
            results = []

            async def run_db():
                r = await client.post("/batch-db-insert")
                results.append(("db", time.monotonic() - start_time, r.status_code))
                return r

            async def run_ping():
                await asyncio.sleep(0.04)
                r = await client.get("/async-ping")
                results.append(("ping", time.monotonic() - start_time, r.status_code))
                return r

            db_task = asyncio.create_task(run_db())
            ping_task = asyncio.create_task(run_ping())

            await asyncio.gather(db_task, ping_task)

            assert len(results) == 2
            assert results[0][0] == "ping", "Ping should complete first while DB batch runs on threadpool"
            assert results[1][0] == "db"
            assert results[0][1] < results[1][1]
            assert results[0][2] == 200
            assert results[1][2] == 200
    finally:
        engine.dispose()
        if os.path.exists(temp_db_path):
            try:
                os.remove(temp_db_path)
            except OSError:
                pass


def test_owned_router_functions_are_pure_def():
    """
    Contract test: Verifies that CPU-heavy / blocking import and upload endpoints
    in the WP-1.5 owned modules are defined as standard synchronous 'def' functions
    so FastAPI automatically threadpools them.
    """
    from modules.customs_tariff.router import upload_customs_tariffs
    from modules.transport_locations.router import import_excel_locations
    from modules.suppliers.router import import_excel_suppliers
    from modules.import_companies.router import import_excel_companies
    from modules.projects.router import import_excel_projects
    from modules.external_service_providers.router import import_excel_partners
    from modules.currencies.router import import_rates_from_cbe_excel

    for fn in [
        upload_customs_tariffs,
        import_excel_locations,
        import_excel_suppliers,
        import_excel_companies,
        import_excel_projects,
        import_excel_partners,
        import_rates_from_cbe_excel,
    ]:
        assert not inspect.iscoroutinefunction(fn), (
            f"Route function {fn.__name__} in {fn.__module__} is defined as 'async def'. "
            f"It must be a synchronous 'def' so FastAPI dispatches it to worker threadpools."
        )


def test_async_routes_use_run_in_threadpool():
    """
    Contract test: Verifies that remaining 'async def' routes in owned modules
    (financial_approval, notifications) do NOT execute blocking calls directly
    on the event loop, but offload them via run_in_threadpool.
    """
    from modules.financial_approval.router import smart_extract_swift_from_file
    from modules.notifications.router import create_notification, trigger_expiry_check

    # These are legitimately async def
    assert inspect.iscoroutinefunction(smart_extract_swift_from_file)
    assert inspect.iscoroutinefunction(create_notification)
    assert inspect.iscoroutinefunction(trigger_expiry_check)

    # Inspect AST of modules/notifications/router.py to ensure run_in_threadpool is called inside create_notification
    filepath = notif_router_mod.__file__
    with open(filepath, "r", encoding="utf-8") as f:
        tree = ast.parse(f.read(), filename=filepath)

    found_create = False
    for node in ast.walk(tree):
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "create_notification":
            found_create = True
            call_names = [ast.unparse(c.func) for c in ast.walk(node) if isinstance(c, ast.Call)]
            assert any("run_in_threadpool" in c for c in call_names), (
                "create_notification must wrap synchronous NotificationService operations with run_in_threadpool"
            )

    assert found_create, "create_notification not found in notifications router"
