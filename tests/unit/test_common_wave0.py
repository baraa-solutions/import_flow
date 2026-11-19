"""
Unit Tests for Batch 1 Wave 0 Shared Foundations (modules/common)
tests/unit/test_common_wave0.py
"""

from datetime import date, datetime
from decimal import Decimal
import pytest
from unittest.mock import MagicMock

from modules.common.arabic_text import normalize_arabic, names_match_ar
from modules.common.amount_words import amount_to_words, parse_amount_words
from modules.common.doc_sequence import resolve_on_board_date, resolve_etd, is_before
from modules.common.incoterm_freight_rules import (
    IMPORTER_PAYS_FREIGHT,
    EXPORTER_PAYS_FREIGHT,
    blank_freight_with_importer_pays,
)


# ==============================================================================
# 1. Arabic Text Normalization & Matching Tests
# ==============================================================================

def test_normalize_arabic_diacritics_and_tatweel():
    raw = "شَرِكَةُ سُكَّاسٍ لِلتَّشْيِيدِ وَالْبِنَاءِ"
    normalized = normalize_arabic(raw, drop_corporate_suffixes=False)
    # Diacritics removed, alef unified
    assert "َ" not in normalized
    assert "ِ" not in normalized
    assert "ُ" not in normalized
    assert "ّ" not in normalized
    assert "سكاس" in normalized


def test_normalize_arabic_corporate_suffixes():
    raw = "شركة سكاس للمقاولات العامة والتشييد ش.م.م"
    normalized = normalize_arabic(raw, drop_corporate_suffixes=True)
    assert "ش.م.م" not in normalized
    assert "شركة" not in normalized
    assert "سكاس" in normalized


def test_names_match_ar_reference_importer():
    # Reference importer: SCAS FOR CONSTRUCTION AND FINISHING / سكاس للتشييد والبناء والتشطيبات
    name1 = "سكاس للتشييد والبناء والتشطيبات"
    name2 = "شركة سكاس للتشييد والبناء ش.م.م"
    assert names_match_ar(name1, name2, threshold=0.75) is True

    # Completely different company
    name3 = "العز لحديد التسليح"
    assert names_match_ar(name1, name3) is False

    # Empty inputs
    assert names_match_ar("", name1) is False
    assert names_match_ar(None, None) is False


# ==============================================================================
# 2. Amount to Words & Parser Tests
# ==============================================================================

def test_amount_to_words_en_reference_invoice():
    # Reference invoice: USD 39,820
    text_en = amount_to_words(39820, currency="USD", lang="en")
    assert "Thirty-Nine Thousand Eight Hundred Twenty" in text_en
    assert "US Dollars" in text_en

    # With fraction
    text_frac = amount_to_words(1250.75, currency="USD", lang="en")
    assert "One Thousand Two Hundred Fifty US Dollars" in text_frac
    assert "Seventy-Five Cents" in text_frac


def test_amount_to_words_ar():
    text_ar = amount_to_words(39820, currency="USD", lang="ar")
    assert "تسعة وثلاثون ألفاً" in text_ar or "تسعة وثلاثون ألف" in text_ar
    assert "ثمانمائة وعشرون" in text_ar
    assert "دولار أمريكي" in text_ar
    assert "فقط لا غير" in text_ar


def test_parse_amount_words_tolerant():
    # Number formatted
    assert parse_amount_words("39,820") == Decimal("39820")
    assert parse_amount_words("USD 39,820.00") == Decimal("39820.00")
    assert parse_amount_words("$39,820.50") == Decimal("39820.50")

    # English words with AND, ONLY, case, hyphens
    parsed_en = parse_amount_words("ONLY Thirty-Nine Thousand Eight Hundred AND Twenty US Dollars")
    assert parsed_en == Decimal("39820")

    # Arabic words
    parsed_ar = parse_amount_words("تسعة وثلاثون ألفاً وثمانمائة وعشرون دولار أمريكي فقط لا غير")
    assert parsed_ar == Decimal("39820")

    # Empty
    assert parse_amount_words("") == Decimal("0")
    assert parse_amount_words(None) == Decimal("0")


# ==============================================================================
# 3. Document Sequence & Date Resolution Tests
# ==============================================================================

def test_is_before_tolerant_of_none():
    assert is_before(None, date(2026, 10, 14)) is None
    assert is_before(date(2026, 10, 14), None) is None
    assert is_before(None, None) is None


def test_is_before_comparisons():
    d1 = date(2026, 10, 14)
    d2 = date(2026, 10, 22)
    dt1 = datetime(2026, 10, 14, 10, 30)

    assert is_before(d1, d2) is True
    assert is_before(d2, d1) is False
    assert is_before(d1, d1) is False
    # Mixed date and datetime
    assert is_before(dt1, d2) is True
    assert is_before(d1, dt1) is False  # same day


def test_resolve_on_board_date_getattr_guard():
    # Mock db and session
    mock_db = MagicMock()
    mock_query = MagicMock()
    mock_filter = MagicMock()
    mock_order = MagicMock()
    mock_db.query.return_value = mock_query
    mock_query.filter.return_value = mock_filter
    mock_filter.order_by.return_value = mock_order

    # Session mock WITH shipped_on_board_date attribute
    mock_session = MagicMock()
    mock_session.shipped_on_board_date = date(2026, 10, 14)
    mock_order.first.return_value = mock_session

    res = resolve_on_board_date(mock_db, 101)
    assert res == date(2026, 10, 14)

    # Session mock WITHOUT shipped_on_board_date (getattr fallback to booking)
    del mock_session.shipped_on_board_date
    mock_booking = MagicMock()
    mock_booking.shipped_on_board_date = date(2026, 10, 15)
    # Second query for booking returns mock_booking
    mock_order.first.side_effect = [mock_session, mock_booking]

    res2 = resolve_on_board_date(mock_db, 101)
    assert res2 == date(2026, 10, 15)


def test_resolve_etd():
    mock_db = MagicMock()
    mock_booking = MagicMock()
    mock_booking.etd = datetime(2026, 10, 10, 8, 0)
    mock_db.query.return_value.filter.return_value.order_by.return_value.first.return_value = mock_booking

    etd = resolve_etd(mock_db, 101)
    assert etd == datetime(2026, 10, 10, 8, 0)


# ==============================================================================
# 4. Incoterm & Freight Rules Tests
# ==============================================================================

def test_incoterms_sets():
    assert "EXW" in IMPORTER_PAYS_FREIGHT
    assert "FOB" in IMPORTER_PAYS_FREIGHT
    assert "FCA" in IMPORTER_PAYS_FREIGHT
    assert "FAS" in IMPORTER_PAYS_FREIGHT

    assert "CIF" in EXPORTER_PAYS_FREIGHT
    assert "CFR" in EXPORTER_PAYS_FREIGHT


def test_blank_freight_with_importer_pays():
    # EXW with blank freight -> True (anomalous blank freight)
    assert blank_freight_with_importer_pays("EXW", "") is True
    assert blank_freight_with_importer_pays("EXW", None) is True
    assert blank_freight_with_importer_pays("EXW", "—") is True
    assert blank_freight_with_importer_pays("EXW", "BLANK") is True
    assert blank_freight_with_importer_pays("FOB", "   ") is True

    # EXW with explicit freight term -> False (not blank)
    assert blank_freight_with_importer_pays("EXW", "FREIGHT COLLECT") is False
    assert blank_freight_with_importer_pays("EXW", "PREPAID") is False

    # CIF with blank freight -> False (seller pays freight, not importer pays)
    assert blank_freight_with_importer_pays("CIF", "") is False
    assert blank_freight_with_importer_pays("CIF", None) is False

    # Invalid / empty incoterm
    assert blank_freight_with_importer_pays("", "") is False
    assert blank_freight_with_importer_pays(None, None) is False
