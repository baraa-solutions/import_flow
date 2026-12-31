from __future__ import annotations

import io
from datetime import date
from decimal import Decimal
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
from modules.users.model import User
from modules.auth.router import get_current_user
from modules.currencies.model import Currency, ExchangeRate
from modules.currencies.schemas import CurrencyCreate
from modules.currencies.service import CurrencyService, clear_currency_cache
from modules.integrations.cbe_client import (
    CbeFetchError,
    _normalize_label,
    _normalize_pdf_cell,
    _resolve_currency,
    parse_cbe_excel,
    parse_cbe_html,
    parse_cbe_pdf,
)

# Import models required for metadata FK resolution
from modules.external_service_providers.model import ExternalServiceProvider  # noqa: F401
from modules.financial_approval.model import ImportBudgetApproval, PaymentRequestSession  # noqa: F401
from modules.import_files.model import ImportFile  # noqa: F401
from modules.purchase_orders.model import PurchaseOrder  # noqa: F401


SAMPLE_CBE_HTML_EN = """
<!DOCTYPE html>
<html lang="en">
<body>
  <p>Rates for Date: 11/11/2026</p>
  <table class="table-comp layout-auto">
    <thead>
      <tr>
        <th>Currency</th>
        <th>Buy</th>
        <th>Sell</th>
      </tr>
    </thead>
    <tbody>
      <tr><td>US Dollar</td><td>53.4869</td><td>53.6246</td></tr>
      <tr><td>Euro</td><td>59.5576</td><td>59.7217</td></tr>
      <tr><td>Japanese Yen 100</td><td>33.6121</td><td>33.7071</td></tr>
      <tr><td>Chinese Yuan</td><td>8.0177</td><td>8.0393</td></tr>
    </tbody>
  </table>
</body>
</html>
"""

SAMPLE_CBE_HTML_AR = """
<!DOCTYPE html>
<html lang="ar">
<body>
  <p>الأسعار لتاريخ: 11/11/2026</p>
  <table>
    <thead>
      <tr><th>العملة</th><th>شراء</th><th>بيع</th></tr>
    </thead>
    <tbody>
      <tr><td>دولار أمريكى</td><td>53.4869</td><td>53.6246</td></tr>
      <tr><td>جنيــه إسترليـنى</td><td>71.1803</td><td>71.3797</td></tr>
      <tr><td>100 ين يابانى</td><td>33.6121</td><td>33.7071</td></tr>
      <tr><td>يوان صينى</td><td>8.0177</td><td>8.0393</td></tr>
    </tbody>
  </table>
</body>
</html>
"""


def _build_cbe_xlsx_bytes(rows) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    for row in rows:
        ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    wb.close()
    return buf.getvalue()


@pytest.fixture
def db_session():
    clear_currency_cache()
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(engine)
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
    svc.create_currency(
        CurrencyCreate(
            currency_code="USD",
            currency_name="US Dollar",
            currency_symbol="$",
            is_base_currency=False,
            decimal_places=2,
        )
    )
    svc.create_currency(
        CurrencyCreate(
            currency_code="JPY",
            currency_name="Japanese Yen",
            currency_symbol="¥",
            is_base_currency=False,
            decimal_places=0,
        )
    )
    return svc


class TestCbeClientParsers:
    def test_parse_cbe_html_en_extracts_sell_rate_and_jpy_divisor(self):
        result = parse_cbe_html(SAMPLE_CBE_HTML_EN)
        assert result.source == "CBE_LIVE"
        assert result.effective_date == date(2026, 11, 11)

        by_code = {e.currency_code: e for e in result.entries}
        assert by_code["USD"].sell_rate == Decimal("53.6246")
        assert by_code["USD"].buy_rate == Decimal("53.4869")
        assert by_code["EUR"].sell_rate == Decimal("59.7217")
        assert by_code["CNY"].sell_rate == Decimal("8.0393")
        assert by_code["JPY"].unit_divisor == 100
        assert by_code["JPY"].sell_rate == Decimal("0.337071")

    def test_parse_cbe_html_ar_normalizes_tatweel_and_variants(self):
        result = parse_cbe_html(SAMPLE_CBE_HTML_AR)
        by_code = {e.currency_code: e for e in result.entries}
        assert by_code["USD"].sell_rate == Decimal("53.6246")
        assert by_code["GBP"].sell_rate == Decimal("71.3797")
        assert by_code["JPY"].sell_rate == Decimal("0.337071")
        assert by_code["CNY"].sell_rate == Decimal("8.0393")

    def test_parse_cbe_html_waf_rejection_raises_cbe_fetch_error(self):
        waf_html = "<html><head><title>Request Rejected</title></head><body>The requested URL was rejected.</body></html>"
        with pytest.raises(CbeFetchError):
            parse_cbe_html(waf_html)

    def test_parse_cbe_excel_xlsx_historical_arabic_format(self):
        xlsx_bytes = _build_cbe_xlsx_bytes(
            [
                ["البيانات التاريخية لأسعار صرف البنك المركزي"],
                ["التاريخ", "العملة", "شراء", "بيع"],
                ["12/03/2026", "دولار أمريكى", 52.3831, 52.5214],
                ["12/03/2026", "100 ين يابانى", 33.6121, 33.7071],
            ]
        )
        result = parse_cbe_excel(xlsx_bytes, filename="cbe_rates.xlsx")
        assert result.source == "CBE_EXCEL"
        assert result.effective_date == date(2026, 3, 12)
        by_code = {e.currency_code: e for e in result.entries}
        assert by_code["USD"].sell_rate == Decimal("52.5214")
        assert by_code["USD"].buy_rate == Decimal("52.3831")
        assert by_code["USD"].effective_date == date(2026, 3, 12)
        assert by_code["JPY"].sell_rate == Decimal("0.337071")

    def test_parse_cbe_excel_html_wrapped_xls(self):
        result = parse_cbe_excel(SAMPLE_CBE_HTML_AR.encode("utf-8"), filename="cbe_daily.xls")
        assert result.source == "CBE_EXCEL"
        assert result.effective_date == date(2026, 11, 11)
        by_code = {e.currency_code: e for e in result.entries}
        assert by_code["USD"].sell_rate == Decimal("53.6246")

    def test_parse_cbe_excel_merged_row1_nine_currencies_incl_cny_and_jpy(self):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Exchange Rates"
        ws.merge_cells("A1:D1")
        ws["A1"] = ""
        ws.append(["التاريخ", "العملة", "شراء", "بيع"])
        sample_rows = [
            (date(2026, 12, 30), "دولار أمريكى", 50.1000, 50.2000),
            (date(2026, 12, 30), "يورو", 55.1000, 55.3500),
            (date(2026, 12, 30), "جنيه إسترلينى", 65.1000, 65.4000),
            (date(2026, 12, 30), "فرنك سويسرى", 60.1000, 60.3000),
            (date(2026, 12, 30), "100 ين يابانى", 31.2500, 31.4567),
            (date(2026, 12, 30), "ريال سعودى", 13.3000, 13.3500),
            (date(2026, 12, 30), "دينار كويتى", 162.1000, 162.5000),
            (date(2026, 12, 30), "درهم اماراتى", 13.6000, 13.6500),
            (date(2026, 12, 30), "اليوان الصينى", 7.1000, 7.1234),
        ]
        for row in sample_rows:
            ws.append(list(row))
        buf = io.BytesIO()
        wb.save(buf)
        wb.close()

        result = parse_cbe_excel(buf.getvalue(), filename="synthetic_cbe.xlsx")
        assert result.source == "CBE_EXCEL"
        assert result.effective_date == date(2026, 12, 30)
        assert len(result.entries) == 9
        by_code = {e.currency_code: e for e in result.entries}
        assert set(by_code.keys()) == {"USD", "EUR", "GBP", "CHF", "JPY", "SAR", "KWD", "AED", "CNY"}
        assert by_code["CNY"].sell_rate == Decimal("7.1234")
        assert by_code["CNY"].buy_rate == Decimal("7.1")
        assert by_code["JPY"].unit_divisor == 100
        assert by_code["JPY"].sell_rate == Decimal("0.314567")
        assert by_code["JPY"].buy_rate == Decimal("0.3125")

    @pytest.mark.parametrize(
        "label,expected",
        [
            ("اليوان الصيني", ("CNY", 1)),
            ("اليوان الصينى", ("CNY", 1)),
            ("الريال السعودي", ("SAR", 1)),
            ("الدينار الكويتي", ("KWD", 1)),
            ("الدرهم الاماراتي", ("AED", 1)),
            ("الفرنك السويسري", ("CHF", 1)),
            ("الين الياباني", ("JPY", 1)),
            ("100 الين الياباني", ("JPY", 100)),
            ("الين الياباني 100", ("JPY", 100)),
            ("﷼ سعودي", ("SAR", 1)),
            ("\uFDFC سعودى", ("SAR", 1)),
        ],
    )
    def test_resolve_currency_definite_article_and_rial_ligature(self, label, expected):
        assert _resolve_currency(label) == expected

    def test_normalize_pdf_cell_reverses_only_presentation_forms(self):
        # Normal English and normal Arabic MUST NOT be reversed
        assert _normalize_pdf_cell("US Dollar") == "US Dollar"
        assert _normalize_pdf_cell("دولار أمريكي") == "دولار أمريكي"
        assert _normalize_label(_normalize_pdf_cell("\uFDFC سعودي")) == "ريال سعودي"
        # Reversed RTL presentation forms MUST be reversed BEFORE NFKC
        assert _normalize_label(_normalize_pdf_cell("ىدوﻌﺳ \uFDFC")) == "ريال سعودي"
        assert _normalize_label(_normalize_pdf_cell("ﻰﻧﯾﺻﻟا ناوﯾﻟا")) == "اليوان الصيني"
        assert _normalize_label(_normalize_pdf_cell("ﻰﻧﺎﺑﺎﯾ نﯾ 100")) == "100 ين ياباني"

    def test_parse_cbe_pdf_handles_partial_table_and_reversed_rtl_text(self):
        # Synthetic reversed RTL presentation-form PDF where extract_tables() omits
        # alternating rows (5 of 9), while extract_text() contains all 9 rows.
        class FakePage:
            def extract_tables(self):
                return [
                    [
                        ["ﻊﯾﺑ", "ءارﺷ", "ﺔﻠﻣﻌﻟا", "ﺦﯾرﺎﺗﻟا"],
                        ["50.2000", "50.1000", "ﻰﻛﯾرﻣأ رﻻود", "30/12/2026"],
                        ["65.4000", "65.1000", "ﻰﻧﯾﻟرﺗﺳإ ﮫﯾﻧﺟ", "30/12/2026"],
                        ["31.4567", "31.2500", "ﻰﻧﺎﺑﺎﯾ نﯾ 100", "30/12/2026"],
                        ["162.5000", "162.1000", "ﻰﺗﯾوﻛ رﺎﻧﯾد", "30/12/2026"],
                        ["7.1234", "7.1000", "ﻰﻧﯾﺻﻟا ناوﯾﻟا", "30/12/2026"],
                    ]
                ]

            def extract_text(self):
                return "\n".join([
                    "ﻊﯾﺑ ءارﺷ ﺔﻠﻣﻌﻟا ﺦﯾرﺎﺗﻟا",
                    "50.2000 50.1000 ﻰﻛﯾرﻣأ رﻻود 30/12/2026",
                    "55.3500 55.1000 وروﯾ 30/12/2026",
                    "65.4000 65.1000 ﻰﻧﯾﻟرﺗﺳإ ﮫﯾﻧﺟ 30/12/2026",
                    "60.3000 60.1000 ىرﺳﯾوﺳ كﻧرﻓ 30/12/2026",
                    "31.4567 31.2500 ﻰﻧﺎﺑﺎﯾ نﯾ 100 30/12/2026",
                    "13.3500 13.3000 ىدوﻌﺳ \uFDFC 30/12/2026",
                    "162.5000 162.1000 ﻰﺗﯾوﻛ رﺎﻧﯾد 30/12/2026",
                    "13.6500 13.6000 ﻰﺗارﺎﻣا مھرد 30/12/2026",
                    "7.1234 7.1000 ﻰﻧﯾﺻﻟا ناوﯾﻟا 30/12/2026",
                ])

        class FakePdf:
            pages = [FakePage()]
            closed = False

            def __enter__(self):
                return self

            def __exit__(self, *args):
                FakePdf.closed = True
                return False

        with patch("pdfplumber.open", return_value=FakePdf()):
            res = parse_cbe_excel(b"%PDF-1.4\n%synthetic\n", filename="cbe_hist.pdf")

        assert FakePdf.closed is True
        assert res.source == "CBE_EXCEL"
        assert res.effective_date == date(2026, 12, 30)
        assert len(res.entries) == 9
        by_code = {e.currency_code: e for e in res.entries}
        assert by_code["USD"].sell_rate == Decimal("50.2000")
        assert by_code["USD"].buy_rate == Decimal("50.1000")
        assert by_code["SAR"].sell_rate == Decimal("13.3500")
        assert by_code["CNY"].sell_rate == Decimal("7.1234")
        assert by_code["JPY"].unit_divisor == 100
        assert by_code["JPY"].sell_rate == Decimal("0.314567")

    def test_parse_cbe_pdf_preserves_normal_english_ltr_order_and_rejects_corrupt_or_dateless(self):
        class FakeEnglishPage:
            def extract_tables(self):
                return []

            def extract_text(self):
                return "\n".join([
                    "Date Currency Buy Sell",
                    "30/12/2026 US Dollar 50.1000 50.2000",
                    "30/12/2026 Chinese Yuan 7.1000 7.1234",
                ])

        class FakePdf:
            def __init__(self, page):
                self.pages = [page]

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        with patch("pdfplumber.open", return_value=FakePdf(FakeEnglishPage())):
            res = parse_cbe_pdf(b"%PDF-1.4\n%en\n")
        by_code = {e.currency_code: e for e in res.entries}
        assert by_code["USD"].buy_rate == Decimal("50.1000")
        assert by_code["USD"].sell_rate == Decimal("50.2000")
        assert by_code["CNY"].sell_rate == Decimal("7.1234")

        class FakeNoDatePage:
            def extract_tables(self):
                return [[["Currency", "Buy", "Sell"], ["US Dollar", "50.10", "50.20"]]]

            def extract_text(self):
                return "Currency Buy Sell\nUS Dollar 50.10 50.20"

        with patch("pdfplumber.open", return_value=FakePdf(FakeNoDatePage())):
            with pytest.raises(CbeFetchError) as exc:
                parse_cbe_pdf(b"%PDF-1.4\n%nodate\n")
        assert getattr(exc.value, "code", None) == "CBE_EFFECTIVE_DATE_MISSING"

        with pytest.raises(CbeFetchError):
            parse_cbe_excel(b"%PDF-1.4 not a real pdf", filename="broken.pdf")


class TestCbeCurrencyServiceSync:
    def test_sync_from_cbe_locks_commercial_and_customs_to_sell_rate_and_is_idempotent(self, db_session):
        svc = _seed_currencies(db_session)
        parsed = parse_cbe_html(SAMPLE_CBE_HTML_EN)

        with patch("modules.integrations.cbe_client.fetch_live_rates", return_value=parsed):
            resp1 = svc.sync_from_cbe()
            resp2 = svc.sync_from_cbe()

        assert resp1.status == "SUCCESS"
        assert resp1.source == "CBE_LIVE"
        assert resp1.rate_basis == "SELL"
        assert resp1.effective_date == date(2026, 11, 11)
        assert resp1.synced_count == 2  # USD & JPY (EGP ignored; EUR/CNY skipped)
        assert set(resp1.skipped_codes) == {"EUR", "CNY"}

        usd = svc.repo.get_currency_by_code("USD")
        active_usd_rates = (
            db_session.query(ExchangeRate)
            .filter(ExchangeRate.currency_id == usd.currency_id, ExchangeRate.is_active.is_(True))
            .all()
        )
        assert len(active_usd_rates) == 1
        assert float(active_usd_rates[0].commercial_rate) == 53.6246
        assert float(active_usd_rates[0].customs_rate) == 53.6246
        assert active_usd_rates[0].created_by == "CBE_AUTO_SYNC"

        jpy = svc.repo.get_currency_by_code("JPY")
        jpy_latest = svc.repo.get_latest_rate(jpy.currency_id, target_date=date(2026, 11, 11))
        assert float(jpy_latest.commercial_rate) == 0.337071
        assert float(jpy_latest.customs_rate) == 0.337071
        assert resp2.synced_count == 0
        assert active_usd_rates[0].version == 1

    def test_import_cbe_excel_saves_sell_rates_and_rejects_invalid_bytes(self, db_session):
        svc = _seed_currencies(db_session)
        xlsx_bytes = _build_cbe_xlsx_bytes(
            [
                ["Date", "Currency", "Buy", "Sell"],
                ["12/03/2026", "US Dollar", 52.3831, 52.5214],
            ]
        )

        resp = svc.import_cbe_excel(xlsx_bytes, filename="cbe_hist.xlsx")
        assert resp.source == "CBE_EXCEL"
        assert resp.rate_basis == "SELL"
        assert resp.synced_count == 1
        assert resp.rates[0].sell_rate == Decimal("52.5214")

        usd = svc.repo.get_currency_by_code("USD")
        usd_latest = svc.repo.get_latest_rate(usd.currency_id, target_date=date(2026, 3, 12))
        assert float(usd_latest.commercial_rate) == 52.5214
        assert float(usd_latest.customs_rate) == 52.5214
        assert usd_latest.created_by == "CBE_EXCEL_IMPORT"

        with pytest.raises(HTTPException) as exc:
            svc.import_cbe_excel(b"", filename="empty.xlsx")
        assert exc.value.status_code == 422


class TestCbeCurrencyApiRoutes:
    def test_sync_cbe_requires_auth(self, db_session, monkeypatch):
        import modules.auth.permissions as auth_permissions

        monkeypatch.setattr(auth_permissions, "ALLOW_DEV_AUTH_BYPASS", False)

        def override_get_db():
            yield db_session

        app.dependency_overrides[get_db] = override_get_db
        try:
            with TestClient(app) as client:
                resp = client.post("/api/v1/currencies/sync-cbe")
                assert resp.status_code == 401
        finally:
            app.dependency_overrides.clear()

    def test_sync_cbe_and_import_excel_endpoints(self, db_session):
        _seed_currencies(db_session)
        admin_user = User(user_id=1, username="admin_test", role="ADMIN", is_active=True)

        def override_get_db():
            yield db_session

        app.dependency_overrides[get_db] = override_get_db
        app.dependency_overrides[get_current_user] = lambda: admin_user
        try:
            parsed = parse_cbe_html(SAMPLE_CBE_HTML_EN)
            with TestClient(app) as client:
                with patch("modules.integrations.cbe_client.fetch_live_rates", return_value=parsed):
                    sync_resp = client.post("/api/v1/currencies/sync-cbe")
                assert sync_resp.status_code == 200
                body = sync_resp.json()
                assert body["rate_basis"] == "SELL"
                assert body["synced_count"] == 2

                xlsx_bytes = _build_cbe_xlsx_bytes(
                    [
                        ["التاريخ", "العملة", "شراء", "بيع"],
                        ["12/03/2026", "دولار أمريكى", 52.3831, 52.5214],
                    ]
                )
                upload_resp = client.post(
                    "/api/v1/currencies/import-cbe-excel",
                    files={
                        "file": (
                            "cbe.xlsx",
                            xlsx_bytes,
                            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                        )
                    },
                )
                assert upload_resp.status_code == 200
                upload_body = upload_resp.json()
                assert upload_body["source"] == "CBE_EXCEL"
                assert upload_body["synced_count"] == 1
                assert upload_body["rates"][0]["sell_rate"] == "52.5214"

                # PDF upload through the same endpoint stores SELL rate (not BUY) and JPY/100
                class FakePage:
                    def extract_tables(self):
                        return []

                    def extract_text(self):
                        return "\n".join([
                            "ﻊﯾﺑ ءارﺷ ﺔﻠﻣﻌﻟا ﺦﯾرﺎﺗﻟا",
                            "50.9000 50.8000 ﻰﻛﯾرﻣأ رﻻود 30/12/2026",
                            "31.4567 31.2500 ﻰﻧﺎﺑﺎﯾ نﯾ 100 30/12/2026",
                            "7.1234 7.1000 ﻰﻧﯾﺻﻟا ناوﯾﻟا 30/12/2026",
                        ])

                class FakePdf:
                    pages = [FakePage()]

                    def __enter__(self):
                        return self

                    def __exit__(self, *args):
                        return False

                with patch("pdfplumber.open", return_value=FakePdf()):
                    pdf_resp = client.post(
                        "/api/v1/currencies/import-cbe-excel?create_missing=true",
                        files={"file": ("cbe.pdf", b"%PDF-1.4\n%synthetic\n", "application/pdf")},
                    )
                assert pdf_resp.status_code == 200
                pdf_body = pdf_resp.json()
                assert pdf_body["rate_basis"] == "SELL"
                assert pdf_body["effective_date"] == "2026-12-30"
                assert pdf_body["synced_count"] == 3
                rates_by_code = {r["currency_code"]: r for r in pdf_body["rates"]}
                assert rates_by_code["USD"]["sell_rate"] == "50.9000"
                assert rates_by_code["JPY"]["sell_rate"] == "0.314567"
                assert rates_by_code["CNY"]["sell_rate"] == "7.1234"
        finally:
            app.dependency_overrides.clear()
