"""Red -> Green tests for CBE tool hardening (Block 2 #1).

Covers:
1. Missing / unparseable effective date fails closed (422 / CBE_EFFECTIVE_DATE_MISSING)
   and never silently defaults to today().
2. Dry-run preview returns old vs new rates and actions (insert/update/skip/conflict)
   with ZERO DB writes (including when create_missing=True).
3. Manual rate protection: same-day manual rates are protected unless
   confirm_overwrite_manual=True; existing customs_rate is preserved (M5);
   seed/system/CBE sync rows are non-manual and updatable on same day.
4. Decimal precision with NO rounding in cbe_client.py and currencies/service.py
   (direct Decimal parsing, >4 decimal digits preserved in parser/preview/response JSON).
5. Cache invalidation on apply (and no mutation on dry-run).

NOTE: Real CBE golden-file test is BLOCKED because
F:\\sorour_program\\COORD\\GOLDEN\\inputs does not exist yet.
"""
from __future__ import annotations

import io
import sqlite3
from datetime import date
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

import openpyxl
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base, get_db
from main import app
from modules.auth.router import get_current_user
from modules.currencies.model import Currency, ExchangeRate
from modules.currencies.schemas import CurrencyCreate, ExchangeRateCreate
from modules.currencies.service import CurrencyService, clear_currency_cache
from modules.integrations.cbe_client import (
    CbeFetchError,
    _parse_rate_number,
    parse_cbe_excel,
    parse_cbe_html,
)
from modules.users.model import User

# Register FK target models
from modules.external_service_providers.model import ExternalServiceProvider  # noqa: F401
from modules.financial_approval.model import ImportBudgetApproval, PaymentRequestSession  # noqa: F401
from modules.import_files.model import ImportFile  # noqa: F401
from modules.purchase_orders.model import PurchaseOrder  # noqa: F401


def _build_xlsx(rows) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


HTML_NO_DATE = """
<!DOCTYPE html>
<html><body>
  <table>
    <thead><tr><th>Currency</th><th>Buy</th><th>Sell</th></tr></thead>
    <tbody>
      <tr><td>US Dollar</td><td>53.4869</td><td>53.6246</td></tr>
    </tbody>
  </table>
</body></html>
"""

HTML_UNPARSEABLE_PAGE_DATE = """
<!DOCTYPE html>
<html><body>
  <p>Rates for Date: 32/13/2026</p>
  <table>
    <thead><tr><th>Currency</th><th>Buy</th><th>Sell</th></tr></thead>
    <tbody>
      <tr><td>US Dollar</td><td>53.4869</td><td>53.6246</td></tr>
    </tbody>
  </table>
</body></html>
"""

HTML_HIGH_PRECISION = """
<!DOCTYPE html>
<html><body>
  <p>Rates for Date: 15/11/2026</p>
  <table>
    <thead><tr><th>Currency</th><th>Buy</th><th>Sell</th></tr></thead>
    <tbody>
      <tr><td>US Dollar</td><td>53.486912</td><td>53.624678</td></tr>
      <tr><td>Japanese Yen 100</td><td>33.612145</td><td>33.707125</td></tr>
      <tr><td>Euro</td><td>٥٩٫٥٥٧٦١٢</td><td>٥٩٫٧٢١٧٣٤</td></tr>
    </tbody>
  </table>
</body></html>
"""

HTML_WITH_DATE_USD_EUR = """
<!DOCTYPE html>
<html><body>
  <p>Rates for Date: 15/11/2026</p>
  <table>
    <thead><tr><th>Currency</th><th>Buy</th><th>Sell</th></tr></thead>
    <tbody>
      <tr><td>US Dollar</td><td>53.4869</td><td>53.6246</td></tr>
      <tr><td>Euro</td><td>59.5576</td><td>59.7217</td></tr>
    </tbody>
  </table>
</body></html>
"""


@pytest.fixture
def db_session():
    clear_currency_cache()
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)
        engine.dispose()
        clear_currency_cache()


def _seed_currencies(db_session):
    svc = CurrencyService(db_session)
    svc.create_currency(
        CurrencyCreate(
            currency_code="EGP",
            currency_name="Egyptian Pound",
            currency_symbol="EGP",
            is_base_currency=True,
            decimal_places=2,
        )
    )
    usd = svc.create_currency(
        CurrencyCreate(
            currency_code="USD",
            currency_name="US Dollar",
            currency_symbol="$",
            is_base_currency=False,
            decimal_places=2,
        )
    )
    eur = svc.create_currency(
        CurrencyCreate(
            currency_code="EUR",
            currency_name="Euro",
            currency_symbol="€",
            is_base_currency=False,
            decimal_places=2,
        )
    )
    jpy = svc.create_currency(
        CurrencyCreate(
            currency_code="JPY",
            currency_name="Japanese Yen",
            currency_symbol="¥",
            is_base_currency=False,
            decimal_places=0,
        )
    )
    return svc, usd, eur, jpy


# ── 1. Missing / unparseable effective date must fail closed ─────────────────


class TestMissingDateRejected:
    def test_html_without_date_raises_missing_date_error(self):
        with pytest.raises(CbeFetchError) as exc:
            parse_cbe_html(HTML_NO_DATE)
        assert getattr(exc.value, "code", None) == "CBE_EFFECTIVE_DATE_MISSING"

    def test_html_with_unparseable_page_date_raises(self):
        with pytest.raises(CbeFetchError) as exc:
            parse_cbe_html(HTML_UNPARSEABLE_PAGE_DATE)
        assert getattr(exc.value, "code", None) == "CBE_EFFECTIVE_DATE_MISSING"

    def test_xlsx_without_date_raises_missing_date_error(self):
        data = _build_xlsx([
            ["Currency", "Buy", "Sell"],
            ["US Dollar", "53.4869", "53.6246"],
        ])
        with pytest.raises(CbeFetchError) as exc:
            parse_cbe_excel(data, filename="no_date.xlsx")
        assert getattr(exc.value, "code", None) == "CBE_EFFECTIVE_DATE_MISSING"

    def test_xlsx_with_unparseable_row_date_raises(self):
        data = _build_xlsx([
            ["Date", "Currency", "Buy", "Sell"],
            ["not-a-date", "US Dollar", "53.4869", "53.6246"],
        ])
        with pytest.raises(CbeFetchError) as exc:
            parse_cbe_excel(data, filename="bad_date.xlsx")
        assert getattr(exc.value, "code", None) == "CBE_EFFECTIVE_DATE_MISSING"

    def test_csv_without_date_raises_missing_date_error(self):
        csv_bytes = b"Currency,Buy,Sell\nUS Dollar,53.4869,53.6246\n"
        with pytest.raises(CbeFetchError) as exc:
            parse_cbe_excel(csv_bytes, filename="no_date.csv")
        assert getattr(exc.value, "code", None) == "CBE_EFFECTIVE_DATE_MISSING"

    def test_csv_with_blank_date_and_no_header_date_raises(self):
        csv_bytes = b"Date,Currency,Buy,Sell\n,US Dollar,53.4869,53.6246\n"
        with pytest.raises(CbeFetchError) as exc:
            parse_cbe_excel(csv_bytes, filename="blank_date.csv")
        assert getattr(exc.value, "code", None) == "CBE_EFFECTIVE_DATE_MISSING"

    def test_import_cbe_excel_service_rejects_missing_date_with_422_and_zero_writes(self, db_session):
        svc, _, _, _ = _seed_currencies(db_session)
        csv_bytes = b"Currency,Buy,Sell\nUS Dollar,53.4869,53.6246\n"

        with pytest.raises(HTTPException) as exc:
            svc.import_cbe_excel(csv_bytes, filename="no_date.csv")
        assert exc.value.status_code == 422
        assert isinstance(exc.value.detail, dict)
        assert exc.value.detail["code"] == "CBE_EFFECTIVE_DATE_MISSING"
        assert db_session.query(ExchangeRate).count() == 0

    def test_import_cbe_excel_endpoint_rejects_missing_date_with_422(self, db_session):
        _seed_currencies(db_session)
        admin_user = User(user_id=1, username="admin_test", role="ADMIN", is_active=True)

        app.dependency_overrides[get_db] = lambda: (yield db_session)
        app.dependency_overrides[get_current_user] = lambda: admin_user
        try:
            with TestClient(app) as client:
                resp = client.post(
                    "/api/v1/currencies/import-cbe-excel",
                    files={"file": ("no_date.html", HTML_NO_DATE.encode("utf-8"), "text/html")},
                )
            assert resp.status_code == 422
            assert resp.json()["detail"]["code"] == "CBE_EFFECTIVE_DATE_MISSING"
            assert db_session.query(ExchangeRate).count() == 0
        finally:
            app.dependency_overrides.clear()

    def test_sync_from_cbe_rejects_html_without_date_and_does_not_default_to_today(self, db_session):
        svc, _, _, _ = _seed_currencies(db_session)
        fake_resp = type("Resp", (), {"status_code": 200, "text": HTML_NO_DATE})()

        with patch("modules.integrations.cbe_client.httpx.get", return_value=fake_resp):
            with pytest.raises(HTTPException) as exc:
                svc.sync_from_cbe()
        assert exc.value.status_code in (422, 502)
        assert isinstance(exc.value.detail, dict)
        assert exc.value.detail["code"] == "CBE_EFFECTIVE_DATE_MISSING"
        assert db_session.query(ExchangeRate).count() == 0


# ── 2. Preview (dry_run) shows old vs new with zero DB writes ────────────────


class TestPreviewDryRun:
    def test_preview_covers_insert_update_skip_conflict_with_zero_db_writes(self, db_session):
        svc, usd, eur, jpy = _seed_currencies(db_session)
        eff = date(2026, 11, 15)

        # USD: manual rate on same day -> conflict
        svc.add_exchange_rate(
            ExchangeRateCreate(
                currency_id=usd.currency_id,
                commercial_rate=51.00,
                customs_rate=48.25,
                effective_date=eff,
            ),
            actor="treasury_admin",
        )
        # EUR: non-manual CBE_AUTO_SYNC rate with different value -> update
        db_session.add(
            ExchangeRate(
                currency_id=eur.currency_id,
                commercial_rate=Decimal("58.5000"),
                customs_rate=Decimal("57.1000"),
                effective_date=eff,
                created_by="CBE_AUTO_SYNC",
                is_active=True,
            )
        )
        # JPY: non-manual rate with identical value -> skip
        db_session.add(
            ExchangeRate(
                currency_id=jpy.currency_id,
                commercial_rate=Decimal("0.3371"),
                customs_rate=Decimal("0.3300"),
                effective_date=eff,
                created_by="CBE_EXCEL_IMPORT",
                is_active=True,
            )
        )
        db_session.commit()
        before_rate_count = db_session.query(ExchangeRate).count()
        before_curr_count = db_session.query(Currency).count()

        csv_bytes = (
            "Date,Currency,Buy,Sell\n"
            "15/11/2026,USD,53.4869,53.6246\n"
            "15/11/2026,EUR,59.5576,59.7217\n"
            "15/11/2026,JPY,0.3361,0.3371\n"
            "15/11/2026,GBP,71.1803,71.3797\n"  # unregistered, create_missing=True -> preview insert (NO DB write!)
            "15/11/2026,CHF,60.0000,60.2000\n"
        ).encode("utf-8")

        resp = svc.import_cbe_excel(csv_bytes, filename="preview.csv", create_missing=True, dry_run=True)

        assert resp.status == "PREVIEW"
        assert resp.dry_run is True
        assert resp.synced_count == 0
        assert resp.has_manual_conflicts is True
        assert resp.manual_conflict_codes == ["USD"]

        by_code = {item.currency_code: item for item in resp.preview}
        assert by_code["USD"].action == "conflict"
        assert by_code["USD"].is_manual_override_required is True
        assert by_code["USD"].existing_created_by == "treasury_admin"
        assert by_code["USD"].old_commercial_rate == Decimal("51.0000")
        assert by_code["USD"].new_commercial_rate == Decimal("53.6246")
        assert by_code["USD"].old_customs_rate == Decimal("48.2500")
        assert by_code["USD"].new_customs_rate == Decimal("48.2500")

        assert by_code["EUR"].action == "update"
        assert by_code["EUR"].is_manual_override_required is False
        assert by_code["EUR"].existing_created_by == "CBE_AUTO_SYNC"
        assert by_code["EUR"].old_commercial_rate == Decimal("58.5000")
        assert by_code["EUR"].new_commercial_rate == Decimal("59.7217")
        assert by_code["EUR"].old_customs_rate == Decimal("57.1000")
        assert by_code["EUR"].new_customs_rate == Decimal("57.1000")

        assert by_code["JPY"].action == "skip"
        assert by_code["JPY"].is_manual_override_required is False
        assert by_code["JPY"].old_commercial_rate == Decimal("0.3371")
        assert by_code["JPY"].new_commercial_rate == Decimal("0.3371")

        assert by_code["GBP"].action == "insert"
        assert by_code["GBP"].old_commercial_rate is None
        assert by_code["GBP"].new_commercial_rate == Decimal("71.3797")
        assert by_code["GBP"].new_customs_rate == Decimal("71.3797")

        # ZERO DB writes!
        assert db_session.query(ExchangeRate).count() == before_rate_count
        assert db_session.query(Currency).count() == before_curr_count
        assert svc.repo.get_currency_by_code("GBP") is None

    def test_preview_unregistered_currency_without_create_missing_is_skip(self, db_session):
        svc, _, _, _ = _seed_currencies(db_session)
        csv_bytes = b"Date,Currency,Buy,Sell\n15/11/2026,GBP,71.1803,71.3797\n"
        resp = svc.import_cbe_excel(csv_bytes, filename="unreg.csv", create_missing=False, dry_run=True)
        assert resp.dry_run is True
        assert resp.skipped_codes == ["GBP"]
        assert len(resp.preview) == 1
        assert resp.preview[0].currency_code == "GBP"
        assert resp.preview[0].action == "skip"
        assert resp.preview[0].new_customs_rate is None
        assert db_session.query(ExchangeRate).count() == 0

    def test_preview_endpoint_dry_run_returns_old_vs_new_and_writes_nothing(self, db_session):
        svc, usd, _, _ = _seed_currencies(db_session)
        svc.add_exchange_rate(
            ExchangeRateCreate(
                currency_id=usd.currency_id,
                commercial_rate=50.50,
                customs_rate=48.00,
                effective_date=date(2026, 11, 15),
            ),
            actor="manual_user",
        )
        admin_user = User(user_id=1, username="admin_test", role="ADMIN", is_active=True)

        app.dependency_overrides[get_db] = lambda: (yield db_session)
        app.dependency_overrides[get_current_user] = lambda: admin_user
        try:
            with TestClient(app) as client:
                resp = client.post(
                    "/api/v1/currencies/import-cbe-excel?dry_run=true",
                    files={"file": ("rates.html", HTML_WITH_DATE_USD_EUR.encode("utf-8"), "text/html")},
                )
            assert resp.status_code == 200
            body = resp.json()
            assert body["status"] == "PREVIEW"
            assert body["dry_run"] is True
            assert body["has_manual_conflicts"] is True
            by_code = {item["currency_code"]: item for item in body["preview"]}
            assert by_code["USD"]["action"] == "conflict"
            assert Decimal(by_code["USD"]["old_commercial_rate"]) == Decimal("50.5")
            assert by_code["USD"]["new_commercial_rate"] == "53.6246"
            assert Decimal(by_code["USD"]["old_customs_rate"]) == Decimal("48")
            assert Decimal(by_code["USD"]["new_customs_rate"]) == Decimal("48")
            assert by_code["USD"]["existing_created_by"] == "manual_user"
            assert by_code["USD"]["is_manual_override_required"] is True
            assert by_code["EUR"]["action"] == "insert"
            assert db_session.query(ExchangeRate).count() == 1
        finally:
            app.dependency_overrides.clear()


# ── 3. Manual rate protection & seed-rate same-day behavior ──────────────────


class TestManualRateProtection:
    def test_manual_rate_blocked_atomically_without_confirmation(self, db_session):
        svc, usd, eur, _ = _seed_currencies(db_session)
        eff = date(2026, 11, 15)
        svc.add_exchange_rate(
            ExchangeRateCreate(
                currency_id=usd.currency_id,
                commercial_rate=50.50,
                customs_rate=48.10,
                effective_date=eff,
            ),
            actor="ahmed_treasury",
        )

        with pytest.raises(HTTPException) as exc:
            svc.import_cbe_excel(HTML_WITH_DATE_USD_EUR.encode("utf-8"), filename="cbe.html")

        assert exc.value.status_code == 409
        assert exc.value.detail["code"] == "CBE_MANUAL_RATE_CONFLICT"
        assert exc.value.detail["manual_conflict_codes"] == ["USD"]

        # USD manual rate untouched AND EUR was NOT partially written (atomic!)
        usd_rate = svc.repo.get_latest_rate(usd.currency_id, target_date=eff)
        assert usd_rate.commercial_rate == Decimal("50.5000")
        assert usd_rate.customs_rate == Decimal("48.1000")
        assert usd_rate.created_by == "ahmed_treasury"
        assert svc.repo.get_latest_rate(eur.currency_id, target_date=eff) is None

    def test_manual_rate_overwritten_with_confirmation_and_preserves_customs_rate(self, db_session):
        svc, usd, eur, _ = _seed_currencies(db_session)
        eff = date(2026, 11, 15)
        orig = svc.add_exchange_rate(
            ExchangeRateCreate(
                currency_id=usd.currency_id,
                commercial_rate=50.50,
                customs_rate=48.10,
                effective_date=eff,
            ),
            actor="ahmed_treasury",
        )

        resp = svc.import_cbe_excel(
            HTML_WITH_DATE_USD_EUR.encode("utf-8"),
            filename="cbe.html",
            confirm_overwrite_manual=True,
        )
        assert resp.status == "SUCCESS"
        assert resp.synced_count == 2

        old_row = svc.repo.get_rate_by_id(orig.rate_id)
        assert old_row.is_active is False
        assert old_row.version == 2

        usd_latest = svc.repo.get_latest_rate(usd.currency_id, target_date=eff)
        assert usd_latest.commercial_rate == Decimal("53.6246")
        assert usd_latest.customs_rate == Decimal("48.1000")  # M5 preserved!
        assert usd_latest.created_by == "CBE_EXCEL_IMPORT"

    def test_manual_rate_identical_value_not_overwritten_without_confirmation(self, db_session):
        svc, usd, _, _ = _seed_currencies(db_session)
        eff = date(2026, 11, 15)
        svc.add_exchange_rate(
            ExchangeRateCreate(
                currency_id=usd.currency_id,
                commercial_rate=53.6246,
                customs_rate=48.10,
                effective_date=eff,
            ),
            actor="ahmed_treasury",
        )
        csv_bytes = b"Date,Currency,Buy,Sell\n15/11/2026,USD,53.4869,53.6246\n"
        resp = svc.import_cbe_excel(csv_bytes, filename="same.csv", confirm_overwrite_manual=False)
        assert resp.status == "SUCCESS"
        usd_latest = svc.repo.get_latest_rate(usd.currency_id, target_date=eff)
        assert usd_latest.created_by == "ahmed_treasury"
        assert usd_latest.customs_rate == Decimal("48.1000")

    def test_manual_rate_on_earlier_date_does_not_block_new_date_and_preserves_customs(self, db_session):
        svc, usd, eur, _ = _seed_currencies(db_session)
        svc.add_exchange_rate(
            ExchangeRateCreate(
                currency_id=usd.currency_id,
                commercial_rate=50.00,
                customs_rate=48.25,
                effective_date=date(2026, 11, 14),
            ),
            actor="ahmed_treasury",
        )
        resp = svc.import_cbe_excel(HTML_WITH_DATE_USD_EUR.encode("utf-8"), filename="next_day.html")
        assert resp.status == "SUCCESS"
        usd_new = svc.repo.get_latest_rate(usd.currency_id, target_date=date(2026, 11, 15))
        assert usd_new.effective_date == date(2026, 11, 15)
        assert usd_new.commercial_rate == Decimal("53.6246")
        assert usd_new.customs_rate == Decimal("48.2500")

    @pytest.mark.parametrize(
        "non_manual_actor",
        ["System", "SYSTEM", "SEED", "CBE_SYNC", "CBE_AUTO_SYNC", "CBE_EXCEL_IMPORT", "NAFEZA_SYNC"],
    )
    def test_seed_and_system_same_day_rates_are_updated_without_confirmation(self, db_session, non_manual_actor):
        svc, usd, _, _ = _seed_currencies(db_session)
        eff = date(2026, 11, 15)
        db_session.add(
            ExchangeRate(
                currency_id=usd.currency_id,
                commercial_rate=Decimal("48.7000"),
                customs_rate=Decimal("48.5000"),
                effective_date=eff,
                created_by=non_manual_actor,
                is_active=True,
            )
        )
        db_session.commit()

        csv_bytes = b"Date,Currency,Buy,Sell\n15/11/2026,USD,53.4869,53.6246\n"
        resp = svc.import_cbe_excel(csv_bytes, filename="override_seed.csv", confirm_overwrite_manual=False)
        assert resp.status == "SUCCESS"
        assert resp.synced_count == 1
        latest = svc.repo.get_latest_rate(usd.currency_id, target_date=eff)
        assert latest.commercial_rate == Decimal("53.6246")
        assert latest.customs_rate == Decimal("48.5000")
        assert latest.created_by == "CBE_EXCEL_IMPORT"


# ── 4. Decimal with NO rounding ──────────────────────────────────────────────


class TestDecimalNoRounding:
    def test_parse_rate_number_returns_exact_decimal_and_rejects_bad_values(self):
        assert _parse_rate_number("53.624678") == Decimal("53.624678")
        assert isinstance(_parse_rate_number("53.624678"), Decimal)
        assert _parse_rate_number("٥٣٫٦٢٤٦٧٨") == Decimal("53.624678")
        assert _parse_rate_number("1,234.567890") == Decimal("1234.567890")
        assert _parse_rate_number(True) is None
        assert _parse_rate_number(False) is None
        assert _parse_rate_number("NaN") is None
        assert _parse_rate_number("Infinity") is None
        assert _parse_rate_number("-5.123456") is None
        assert _parse_rate_number("0") is None

    def test_html_parser_preserves_more_than_4_decimals(self):
        result = parse_cbe_html(HTML_HIGH_PRECISION)
        by_code = {e.currency_code: e for e in result.entries}
        assert by_code["USD"].sell_rate == Decimal("53.624678")
        assert by_code["USD"].buy_rate == Decimal("53.486912")
        assert by_code["JPY"].sell_rate == Decimal("0.33707125")
        assert by_code["JPY"].buy_rate == Decimal("0.33612145")
        assert by_code["EUR"].sell_rate == Decimal("59.721734")
        assert by_code["EUR"].buy_rate == Decimal("59.557612")

    def test_csv_and_xlsx_string_cells_preserve_more_than_4_decimals(self):
        csv_bytes = (
            "Date,Currency,Buy,Sell\n"
            "15/11/2026,USD,53.486912,53.624678\n"
            "15/11/2026,Japanese Yen 100,33.612145,33.707125\n"
        ).encode("utf-8")
        csv_res = parse_cbe_excel(csv_bytes, filename="prec.csv")
        csv_by_code = {e.currency_code: e for e in csv_res.entries}
        assert csv_by_code["USD"].sell_rate == Decimal("53.624678")
        assert csv_by_code["JPY"].sell_rate == Decimal("0.33707125")

        xlsx_bytes = _build_xlsx([
            ["Date", "Currency", "Buy", "Sell"],
            ["15/11/2026", "US Dollar", "53.486912", "53.624678"],
            ["15/11/2026", "Japanese Yen 100", "33.612145", "33.707125"],
        ])
        xlsx_res = parse_cbe_excel(xlsx_bytes, filename="prec.xlsx")
        xlsx_by_code = {e.currency_code: e for e in xlsx_res.entries}
        assert xlsx_by_code["USD"].sell_rate == Decimal("53.624678")
        assert xlsx_by_code["JPY"].sell_rate == Decimal("0.33707125")

    def test_service_and_api_json_preserve_exact_decimal_without_python_rounding(self, db_session):
        _seed_currencies(db_session)
        admin_user = User(user_id=1, username="admin_test", role="ADMIN", is_active=True)

        app.dependency_overrides[get_db] = lambda: (yield db_session)
        app.dependency_overrides[get_current_user] = lambda: admin_user
        try:
            with TestClient(app) as client:
                prev_resp = client.post(
                    "/api/v1/currencies/import-cbe-excel?dry_run=true",
                    files={"file": ("prec.html", HTML_HIGH_PRECISION.encode("utf-8"), "text/html")},
                )
                assert prev_resp.status_code == 200
                prev_by_code = {r["currency_code"]: r for r in prev_resp.json()["preview"]}
                assert prev_by_code["USD"]["new_commercial_rate"] == "53.624678"
                assert prev_by_code["JPY"]["new_commercial_rate"] == "0.33707125"

                save_resp = client.post(
                    "/api/v1/currencies/import-cbe-excel",
                    files={"file": ("prec.html", HTML_HIGH_PRECISION.encode("utf-8"), "text/html")},
                )
                assert save_resp.status_code == 200
                rates_by_code = {r["currency_code"]: r for r in save_resp.json()["rates"]}
                assert rates_by_code["USD"]["sell_rate"] == "53.624678"
                assert rates_by_code["JPY"]["sell_rate"] == "0.33707125"
        finally:
            app.dependency_overrides.clear()

    def test_raw_sqlite_stores_unrounded_value_while_orm_numeric_12_4_rounds_on_read(self):
        tmp_dir = Path("F:/wt/tmp/cbe-hardening")
        tmp_dir.mkdir(parents=True, exist_ok=True)
        db_file = tmp_dir / "test_cbe_precision_probe.db"
        if db_file.exists():
            db_file.unlink()

        engine = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
        Base.metadata.create_all(engine)
        SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
        session = SessionLocal()
        try:
            svc, usd, _, jpy = _seed_currencies(session)
            svc.import_cbe_excel(HTML_HIGH_PRECISION.encode("utf-8"), filename="prec.html")

            con = sqlite3.connect(str(db_file))
            try:
                raw_usd = con.execute(
                    "SELECT commercial_rate FROM exchange_rates WHERE currency_id = ? AND is_active = 1",
                    (usd.currency_id,),
                ).fetchone()[0]
                raw_jpy = con.execute(
                    "SELECT commercial_rate FROM exchange_rates WHERE currency_id = ? AND is_active = 1",
                    (jpy.currency_id,),
                ).fetchone()[0]
            finally:
                con.close()

            assert raw_usd == 53.624678
            assert raw_jpy == 0.33707125

            # Documented DB-column constraint: ExchangeRate.commercial_rate is Numeric(12, 4),
            # so SQLAlchemy's SQLite processor rounds ORM reads to 4 decimal places.
            orm_usd = svc.repo.get_latest_rate(usd.currency_id, target_date=date(2026, 11, 15))
            orm_jpy = svc.repo.get_latest_rate(jpy.currency_id, target_date=date(2026, 11, 15))
            assert orm_usd.commercial_rate == Decimal("53.6247")
            assert orm_jpy.commercial_rate == Decimal("0.3371")
        finally:
            session.close()
            engine.dispose()
            if db_file.exists():
                db_file.unlink()


# ── 5. Cache invalidation ────────────────────────────────────────────────────


class TestCacheInvalidation:
    def test_dry_run_keeps_cache_and_apply_invalidates_cache(self, db_session):
        svc, usd, _, _ = _seed_currencies(db_session)
        eff = date.today()
        db_session.add(
            ExchangeRate(
                currency_id=usd.currency_id,
                commercial_rate=Decimal("48.7000"),
                customs_rate=Decimal("48.5000"),
                effective_date=eff,
                created_by="System",
                is_active=True,
            )
        )
        db_session.commit()

        # Warm caches
        assert svc._get_rate_to_egp("USD", rate_type="commercial", as_of_date=eff)[0] == 48.7
        cached_list = svc.get_all_currencies()
        assert next(c for c in cached_list if c.currency_code == "USD").latest_commercial_rate == 48.7

        csv_bytes = f"Date,Currency,Buy,Sell\n{eff.strftime('%d/%m/%Y')},USD,53.4869,53.6246\n".encode("utf-8")

        # Dry-run MUST NOT mutate cache
        preview_resp = svc.import_cbe_excel(csv_bytes, filename="today.csv", dry_run=True)
        assert preview_resp.dry_run is True
        assert svc._get_rate_to_egp("USD", rate_type="commercial", as_of_date=eff)[0] == 48.7

        # Real apply MUST invalidate cache
        apply_resp = svc.import_cbe_excel(csv_bytes, filename="today.csv", dry_run=False)
        assert apply_resp.status == "SUCCESS"
        assert svc._get_rate_to_egp("USD", rate_type="commercial", as_of_date=eff)[0] == 53.6246
        fresh_list = svc.get_all_currencies()
        assert next(c for c in fresh_list if c.currency_code == "USD").latest_commercial_rate == 53.6246


# ── Round 1 review regressions (#1 - #8 + #10) ───────────────────────────────


class TestRound1ReviewFindings:
    # HIGH #1: _parse_cbe_date strict DMY/ISO & anchored regexes
    @pytest.mark.parametrize(
        "bad_date",
        ["115/11/2026", "15/11/20269", "05/13/2026", "12/31/2026", "2026-13-05", "32/01/2026"],
    )
    def test_h1_parse_cbe_date_rejects_mdy_and_unanchored_dates(self, bad_date):
        from modules.integrations.cbe_client import _parse_cbe_date

        assert _parse_cbe_date(bad_date) is None

    def test_h1_csv_with_mdy_date_rejected_with_missing_date_error(self):
        csv_bytes = b"Date,Currency,Buy,Sell\n12/31/2026,USD,53.4869,53.6246\n"
        with pytest.raises(CbeFetchError) as exc:
            parse_cbe_excel(csv_bytes, filename="mdy.csv")
        assert getattr(exc.value, "code", None) == "CBE_EFFECTIVE_DATE_MISSING"

    def test_h1_csv_with_valid_dmy_and_iso_dates_still_parse(self):
        from modules.integrations.cbe_client import _parse_cbe_date

        assert _parse_cbe_date("15/11/2026") == date(2026, 11, 15)
        assert _parse_cbe_date("2026-11-15") == date(2026, 11, 15)

    # HIGH #2: unattributed rates (None / "" / whitespace) fail closed as manual
    @pytest.mark.parametrize("unattributed_actor", [None, "", "   "])
    def test_h2_unattributed_rate_is_protected_as_manual(self, db_session, unattributed_actor):
        from sqlalchemy import text

        svc, usd, _, _ = _seed_currencies(db_session)
        eff = date(2026, 11, 15)
        row = ExchangeRate(
            currency_id=usd.currency_id,
            commercial_rate=Decimal("50.0000"),
            customs_rate=Decimal("48.0000"),
            effective_date=eff,
            created_by=unattributed_actor if unattributed_actor is not None else "PLACEHOLDER",
            is_active=True,
        )
        db_session.add(row)
        db_session.commit()
        if unattributed_actor is None:
            # ExchangeRate.created_by has ORM default="System"; force a true SQL NULL
            # to simulate a legacy/corrupt unattributed row.
            db_session.execute(
                text("UPDATE exchange_rates SET created_by = NULL WHERE rate_id = :rid"),
                {"rid": row.rate_id},
            )
            db_session.commit()
            db_session.expire_all()

        csv_bytes = b"Date,Currency,Buy,Sell\n15/11/2026,USD,53.4869,53.6246\n"
        preview = svc.import_cbe_excel(csv_bytes, filename="unattr.csv", dry_run=True)
        assert preview.has_manual_conflicts is True
        assert preview.preview[0].action == "conflict"
        assert preview.preview[0].is_manual_override_required is True

        with pytest.raises(HTTPException) as exc:
            svc.import_cbe_excel(csv_bytes, filename="unattr.csv", confirm_overwrite_manual=False)
        assert exc.value.status_code == 409
        assert exc.value.detail["code"] == "CBE_MANUAL_RATE_CONFLICT"

        still = svc.repo.get_latest_rate(usd.currency_id, target_date=eff)
        assert still.commercial_rate == Decimal("50.0000")

    # HIGH #3: action="skip" skips non-manual writes & synced_count excludes skipped rows
    def test_h3_unchanged_non_manual_rate_is_truly_skipped_without_db_write(self, db_session):
        svc, usd, eur, _ = _seed_currencies(db_session)
        eff = date(2026, 11, 15)
        usd_row = ExchangeRate(
            currency_id=usd.currency_id,
            commercial_rate=Decimal("53.6246"),
            customs_rate=Decimal("48.5000"),
            effective_date=eff,
            created_by="CBE_AUTO_SYNC",
            is_active=True,
        )
        db_session.add(usd_row)
        db_session.commit()
        orig_usd_id = usd_row.rate_id
        orig_usd_version = usd_row.version

        csv_bytes = (
            "Date,Currency,Buy,Sell\n"
            "15/11/2026,USD,53.4869,53.6246\n"  # unchanged -> skip
            "15/11/2026,EUR,59.5576,59.7217\n"  # new -> insert
        ).encode("utf-8")
        resp = svc.import_cbe_excel(csv_bytes, filename="mixed_skip.csv")

        assert resp.status == "SUCCESS"
        assert resp.synced_count == 1  # ONLY EUR inserted!
        assert [r.currency_code for r in resp.rates] == ["EUR"]
        assert "USD" in resp.skipped_codes
        preview_by_code = {p.currency_code: p for p in resp.preview}
        assert preview_by_code["USD"].action == "skip"
        assert preview_by_code["EUR"].action == "insert"

        # Existing USD row was NOT deactivated, NOT bumped, NOT duplicated
        db_session.expire_all()
        usd_rows = db_session.query(ExchangeRate).filter(ExchangeRate.currency_id == usd.currency_id).all()
        assert len(usd_rows) == 1
        assert usd_rows[0].rate_id == orig_usd_id
        assert usd_rows[0].is_active is True
        assert usd_rows[0].version == orig_usd_version

    # MEDIUM #4: multi-table HTML & multi-sheet XLSX do not mask CbeMissingDateError
    def test_m4_multitable_html_preserves_missing_date_error(self):
        html = """
        <!DOCTYPE html>
        <html><body>
          <table>
            <thead><tr><th>Currency</th><th>Buy</th><th>Sell</th></tr></thead>
            <tbody><tr><td>US Dollar</td><td>53.4869</td><td>53.6246</td></tr></tbody>
          </table>
          <table>
            <tr><td>Footer</td><td>Notes</td></tr>
          </table>
        </body></html>
        """
        with pytest.raises(CbeFetchError) as exc:
            parse_cbe_html(html)
        assert getattr(exc.value, "code", None) == "CBE_EFFECTIVE_DATE_MISSING"

    def test_m4_multisheet_xlsx_preserves_missing_date_error(self):
        wb = openpyxl.Workbook()
        ws1 = wb.active
        ws1.title = "Rates"
        ws1.append(["Currency", "Buy", "Sell"])
        ws1.append(["US Dollar", "53.4869", "53.6246"])
        ws2 = wb.create_sheet("Notes")
        ws2.append(["Info", "Source"])
        ws2.append(["CBE", "Portal"])
        buf = io.BytesIO()
        wb.save(buf)
        wb.close()

        with pytest.raises(CbeFetchError) as exc:
            parse_cbe_excel(buf.getvalue(), filename="multi.xlsx")
        assert getattr(exc.value, "code", None) == "CBE_EFFECTIVE_DATE_MISSING"

    # MEDIUM #5: invalid explicit page date does not fall through to a later pattern/footer date
    def test_m5_invalid_explicit_page_date_does_not_fall_through_to_footer(self):
        html = """
        <!DOCTYPE html>
        <html><body>
          <p>الأسعار لتاريخ: 32/13/2026</p>
          <table>
            <thead><tr><th>Currency</th><th>Buy</th><th>Sell</th></tr></thead>
            <tbody><tr><td>US Dollar</td><td>53.4869</td><td>53.6246</td></tr></tbody>
          </table>
          <footer>Date: 01/01/2020</footer>
        </body></html>
        """
        with pytest.raises(CbeFetchError) as exc:
            parse_cbe_html(html)
        assert getattr(exc.value, "code", None) == "CBE_EFFECTIVE_DATE_MISSING"

    # MEDIUM #6: soft-deleted currency + create_missing=True does not crash or mismatch preview
    def test_m6_inactive_currency_with_create_missing_skips_in_preview_and_apply(self, db_session):
        svc, _, _, _ = _seed_currencies(db_session)
        gbp = svc.create_currency(
            CurrencyCreate(
                currency_code="GBP",
                currency_name="British Pound",
                currency_symbol="£",
                is_base_currency=False,
                decimal_places=2,
            )
        )
        svc.soft_delete_currency(gbp.currency_id)

        csv_bytes = (
            "Date,Currency,Buy,Sell\n"
            "15/11/2026,GBP,71.1803,71.3797\n"
            "15/11/2026,USD,53.4869,53.6246\n"
        ).encode("utf-8")

        preview = svc.import_cbe_excel(csv_bytes, filename="inactive.csv", create_missing=True, dry_run=True)
        prev_by_code = {p.currency_code: p for p in preview.preview}
        assert prev_by_code["GBP"].action == "skip"
        assert "GBP" in preview.skipped_codes
        assert prev_by_code["USD"].action == "insert"

        applied = svc.import_cbe_excel(csv_bytes, filename="inactive.csv", create_missing=True, dry_run=False)
        assert applied.status == "SUCCESS"
        assert applied.synced_count == 1
        assert [r.currency_code for r in applied.rates] == ["USD"]
        assert "GBP" in applied.skipped_codes
        assert svc.repo.get_currency_by_code("GBP").is_active is False
        assert db_session.query(ExchangeRate).filter(ExchangeRate.currency_id == gbp.currency_id).count() == 0

    # MEDIUM #7: create_missing=True rolls back new currencies if batch upsert fails
    def test_m7_create_missing_rolls_back_currency_when_upsert_fails(self, db_session):
        svc, _, _, _ = _seed_currencies(db_session)
        csv_bytes = b"Date,Currency,Buy,Sell\n15/11/2026,GBP,71.1803,71.3797\n"

        with patch.object(
            svc.repo,
            "upsert_exchange_rates_batch",
            side_effect=RuntimeError("simulated batch failure"),
        ):
            with pytest.raises(RuntimeError, match="simulated batch failure"):
                svc.import_cbe_excel(csv_bytes, filename="fail_atomic.csv", create_missing=True)

        assert svc.repo.get_currency_by_code("GBP") is None
        assert db_session.query(ExchangeRate).count() == 0

    # MEDIUM #8: exact raw stored comparison avoids false 409 on >4-decimal identical re-import
    def test_m8_high_precision_manual_rate_reimport_identical_is_not_false_conflict(self, tmp_path):
        db_file = tmp_path / "test_cbe_m8_exact.db"

        engine = create_engine(f"sqlite:///{db_file.as_posix()}", connect_args={"check_same_thread": False})
        Base.metadata.create_all(engine)
        SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
        session = SessionLocal()
        try:
            svc, usd, _, _ = _seed_currencies(session)
            eff = date(2026, 11, 15)
            session.add(
                ExchangeRate(
                    currency_id=usd.currency_id,
                    commercial_rate=Decimal("53.624678"),
                    customs_rate=Decimal("48.123456"),
                    effective_date=eff,
                    created_by="treasury_manual",
                    is_active=True,
                )
            )
            session.commit()

            csv_bytes = b"Date,Currency,Buy,Sell\n15/11/2026,USD,53.486912,53.624678\n"

            # Preview must recognize exact equality -> skip, NOT conflict!
            preview = svc.import_cbe_excel(csv_bytes, filename="same_prec.csv", dry_run=True)
            assert preview.has_manual_conflicts is False
            assert preview.preview[0].action == "skip"
            assert preview.preview[0].old_commercial_rate == Decimal("53.624678")
            assert preview.preview[0].old_customs_rate == Decimal("48.123456")
            assert preview.preview[0].new_customs_rate == Decimal("48.123456")

            # Apply must succeed with 0 writes and preserve manual attribution!
            applied = svc.import_cbe_excel(csv_bytes, filename="same_prec.csv", dry_run=False)
            assert applied.status == "SUCCESS"
            assert applied.synced_count == 0
            assert "USD" in applied.skipped_codes
            assert session.query(ExchangeRate).filter(ExchangeRate.currency_id == usd.currency_id).count() == 1
            assert session.query(ExchangeRate).first().created_by == "treasury_manual"
        finally:
            session.close()
            engine.dispose()
            if db_file.exists():
                db_file.unlink()

    # LOW #10: check ALL active rows on (currency_id, effective_date), not just the newest
    def test_l10_older_active_manual_row_on_same_date_still_triggers_conflict(self, db_session):
        svc, usd, _, _ = _seed_currencies(db_session)
        eff = date(2026, 11, 15)
        from datetime import datetime, timezone, timedelta

        older_manual = ExchangeRate(
            currency_id=usd.currency_id,
            commercial_rate=Decimal("50.0000"),
            customs_rate=Decimal("48.0000"),
            effective_date=eff,
            created_by="treasury_manual",
            created_at=datetime.now(timezone.utc) - timedelta(hours=2),
            is_active=True,
        )
        newer_sync = ExchangeRate(
            currency_id=usd.currency_id,
            commercial_rate=Decimal("51.0000"),
            customs_rate=Decimal("48.0000"),
            effective_date=eff,
            created_by="CBE_AUTO_SYNC",
            created_at=datetime.now(timezone.utc),
            is_active=True,
        )
        db_session.add_all([older_manual, newer_sync])
        db_session.commit()

        csv_bytes = b"Date,Currency,Buy,Sell\n15/11/2026,USD,53.4869,53.6246\n"
        preview = svc.import_cbe_excel(csv_bytes, filename="dual_active.csv", dry_run=True)
        assert preview.has_manual_conflicts is True
        assert preview.preview[0].action == "conflict"
        assert preview.preview[0].existing_created_by == "treasury_manual"

        with pytest.raises(HTTPException) as exc:
            svc.import_cbe_excel(csv_bytes, filename="dual_active.csv", confirm_overwrite_manual=False)
        assert exc.value.status_code == 409
        assert exc.value.detail["code"] == "CBE_MANUAL_RATE_CONFLICT"

    def test_r2_dual_active_manual_matching_new_rate_still_requires_confirmation(self, db_session):
        svc, usd, _, _ = _seed_currencies(db_session)
        eff = date(2026, 11, 22)
        from datetime import datetime, timezone, timedelta

        older_manual = ExchangeRate(
            currency_id=usd.currency_id,
            commercial_rate=Decimal("52.5000"),
            customs_rate=Decimal("48.0000"),
            effective_date=eff,
            created_by="cfo",
            created_at=datetime.now(timezone.utc) - timedelta(hours=2),
            is_active=True,
        )
        newer_sync = ExchangeRate(
            currency_id=usd.currency_id,
            commercial_rate=Decimal("51.0000"),
            customs_rate=Decimal("48.0000"),
            effective_date=eff,
            created_by="CBE_AUTO_SYNC",
            created_at=datetime.now(timezone.utc),
            is_active=True,
        )
        db_session.add_all([older_manual, newer_sync])
        db_session.commit()

        csv_bytes = b"Date,Currency,Buy,Sell\n22/11/2026,USD,52.3000,52.5000\n"
        preview = svc.import_cbe_excel(csv_bytes, filename="dual_match.csv", dry_run=True)
        assert preview.has_manual_conflicts is True
        assert preview.preview[0].action == "conflict"
        assert preview.preview[0].is_manual_override_required is True
        assert preview.preview[0].existing_created_by == "cfo"

        with pytest.raises(HTTPException) as exc:
            svc.import_cbe_excel(csv_bytes, filename="dual_match.csv", confirm_overwrite_manual=False)
        assert exc.value.status_code == 409
        assert exc.value.detail["code"] == "CBE_MANUAL_RATE_CONFLICT"
        db_session.refresh(older_manual)
        assert older_manual.is_active is True
        assert older_manual.created_by == "cfo"

        applied = svc.import_cbe_excel(csv_bytes, filename="dual_match.csv", confirm_overwrite_manual=True)
        assert applied.synced_count == 1


