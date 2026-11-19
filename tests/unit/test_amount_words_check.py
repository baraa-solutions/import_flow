"""
Unit Tests for WP-4F: Invoice Amount in Words Check
tests/unit/test_amount_words_check.py
"""

from decimal import Decimal
import pytest

from modules.import_documentation.amount_words_check import check_amount_words
from modules.import_documentation.ai_commercial_doc_parser import extract_commercial_invoice_data


def test_reference_sentence_parses_to_39820():
    """
    Reference shipment invoice YH20260901-3:
    USD 39,820.
    'SAY TOTAL USD THIRTY-NINE THOUSAND EIGHT HUNDRED AND TWENTY ONLY.'
    Passes with no finding.
    """
    text = "SAY TOTAL USD THIRTY-NINE THOUSAND EIGHT HUNDRED AND TWENTY ONLY."
    finding = check_amount_words(39820, "USD", text)
    assert finding is None, f"Expected match, got: {finding}"


def test_different_casing_and_punctuation():
    """Tolerates lowercase, extra spaces, commas, lack of period or 'only'."""
    text1 = "thirty nine thousand, eight hundred and twenty"
    assert check_amount_words(39820.0, "USD", text1) is None

    text2 = "SAY TOTAL USD 39,820.00 ONLY."
    assert check_amount_words(39820, "USD", text2) is None


def test_wrong_words_warning():
    """
    Wrong amount in words returns INV_AMOUNT_WORDS_MISMATCH with WARNING severity.
    """
    # 43,704 in words vs 39,820 numeric
    text_wrong = "SAY TOTAL USD FORTY-THREE THOUSAND SEVEN HUNDRED AND FOUR ONLY."
    finding = check_amount_words(39820, "USD", text_wrong)

    assert finding is not None
    assert finding["code"] == "INV_AMOUNT_WORDS_MISMATCH"
    assert finding["severity"] == "WARNING"
    assert finding["expected_numeric"] == 39820.0
    assert finding["parsed_words_value"] == 43704.0
    assert "43,704.00" in finding["message_en"]
    assert "39,820.00" in finding["message_en"]


def test_cents_handling():
    """Handles amounts with cents (e.g. 39,820.50)."""
    text_cents = "SAY TOTAL USD THIRTY-NINE THOUSAND EIGHT HUNDRED AND TWENTY AND FIFTY CENTS ONLY."
    assert check_amount_words(39820.50, "USD", text_cents) is None

    text_frac = "THIRTY-NINE THOUSAND EIGHT HUNDRED AND TWENTY AND 50/100 US DOLLARS"
    assert check_amount_words(39820.50, "USD", text_frac) is None

    # Mismatch on cents: 39,820.50 vs .25
    text_diff_cents = "THIRTY-NINE THOUSAND EIGHT HUNDRED AND TWENTY AND TWENTY-FIVE CENTS"
    finding = check_amount_words(39820.50, "USD", text_diff_cents)
    assert finding is not None
    assert finding["code"] == "INV_AMOUNT_WORDS_MISMATCH"
    assert finding["parsed_words_value"] == 39820.25


def test_lc_cad_escalates_to_critical():
    """
    Under Letter of Credit (LC) or Cash Against Documents (CAD),
    amount in words mismatch is raised to CRITICAL (blocker).
    """
    text_wrong = "SAY TOTAL USD FORTY THOUSAND ONLY."
    finding_lc = check_amount_words(39820, "USD", text_wrong, payment_mode="LC")
    assert finding_lc is not None
    assert finding_lc["severity"] == "CRITICAL"

    finding_cad = check_amount_words(39820, "USD", text_wrong, payment_mode="CAD")
    assert finding_cad is not None
    assert finding_cad["severity"] == "CRITICAL"


def test_missing_text_no_finding():
    """Missing or empty text returns None."""
    assert check_amount_words(39820, "USD", "") is None
    assert check_amount_words(39820, "USD", None) is None


def test_invoice_extractor_extracts_amount_in_words():
    """Extractor captures the amount in words sentence from raw invoice text."""
    invoice_ocr = """
COMMERCIAL INVOICE
INV. NO. : YH20260901-3
DATE: September 1st, 2026
TOTAL: 39820.00 USD
SAY TOTAL USD THIRTY-NINE THOUSAND EIGHT HUNDRED AND TWENTY ONLY.
"""
    data = extract_commercial_invoice_data(invoice_ocr)
    assert "amount_in_words" in data
    assert "THIRTY-NINE THOUSAND EIGHT HUNDRED AND TWENTY" in data["amount_in_words"]
