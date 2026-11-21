"""
Unit Tests for WP-1.5: Non-Blocking Async Routes and Event Loop Responsiveness
tests/unit/test_async_unblocking.py
"""

import asyncio
import time
import pytest
from httpx import AsyncClient, ASGITransport
from starlette.concurrency import run_in_threadpool
from fastapi import FastAPI, UploadFile, File

from main import app


@pytest.mark.asyncio
async def test_event_loop_responsiveness_during_heavy_threadpool_call():
    """
    Timing test: Proves that the asyncio event loop remains fully responsive
    during a heavy blocking task running via threadpool (def or run_in_threadpool).
    A lightweight concurrent request completes while the heavy request is still executing.
    """
    test_app = FastAPI()

    # Route simulating the converted 'def' endpoints (executed in worker threadpool)
    @test_app.post("/heavy-blocking-upload")
    def heavy_blocking_upload():
        time.sleep(0.3)  # Heavy CPU / blocking I/O simulation
        return {"status": "heavy_done"}

    # Lightweight fast route
    @test_app.get("/lightweight-fast-route")
    async def lightweight_fast_route():
        return {"status": "fast_done"}

    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as client:
        start_time = time.monotonic()
        results = []

        async def run_heavy():
            resp = await client.post("/heavy-blocking-upload")
            results.append(("heavy", time.monotonic() - start_time))
            return resp

        async def run_lightweight():
            # Small delay to ensure heavy request starts first
            await asyncio.sleep(0.05)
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


def test_router_functions_are_synchronous_def():
    """Verify that identified blocking upload endpoints are defined as synchronous def functions."""
    import inspect
    from modules.customs_tariff.router import upload_customs_tariffs
    from modules.cargox.router import parse_supplier_invoice_excel
    from modules.transport_locations.router import import_excel_locations
    from modules.suppliers.router import import_excel_suppliers
    from modules.import_companies.router import import_excel_companies
    from modules.projects.router import import_excel_projects
    from modules.external_service_providers.router import import_excel_partners
    from modules.currencies.router import import_rates_from_cbe_excel

    # None of these must be coroutine functions (pure-blocking async def)!
    assert not inspect.iscoroutinefunction(upload_customs_tariffs)
    assert not inspect.iscoroutinefunction(parse_supplier_invoice_excel)
    assert not inspect.iscoroutinefunction(import_excel_locations)
    assert not inspect.iscoroutinefunction(import_excel_suppliers)
    assert not inspect.iscoroutinefunction(import_excel_companies)
    assert not inspect.iscoroutinefunction(import_excel_projects)
    assert not inspect.iscoroutinefunction(import_excel_partners)
    assert not inspect.iscoroutinefunction(import_rates_from_cbe_excel)
