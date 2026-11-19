"""
Unit Tests for WP-1C: PO Line Items Optional Arabic Description & Display Precedence
tests/unit/test_po_optional_desc_ar.py
"""

import pytest
from modules.purchase_orders.model import POLineItem
from modules.purchase_orders.schemas import POLineItemCreate, POLineItemResponse
from modules.purchase_orders.display import display_description


def test_create_po_line_item_english_only_schema():
    """Verify POLineItemCreate accepts a row without Arabic description."""
    item = POLineItemCreate(
        item_code="YH-808",
        description_en="12mm Sound Acoustic Panel - Grey",
        quantity=100.0,
        unit_of_measure="PCS",
        unit_price=22.12,
    )
    assert item.description_ar is None
    assert item.description_en == "12mm Sound Acoustic Panel - Grey"
    dumped = item.model_dump()
    assert dumped["description_ar"] is None


def test_create_po_line_item_model_nullable():
    """Verify POLineItem ORM model allows description_ar to be None."""
    orm_line = POLineItem(
        item_code="YH-810",
        description_ar=None,
        description_en="12mm Sound Acoustic Panel - Charcoal",
        quantity=200.0,
        unit_price=22.12,
    )
    assert orm_line.description_ar is None
    assert orm_line.description_en == "12mm Sound Acoustic Panel - Charcoal"


def test_display_description_english_only_in_arabic_and_english():
    """When only English description exists, display_description falls back to English for both langs."""
    item = {
        "item_code": "YH-658",
        "description_ar": None,
        "description_en": "Polyester Acoustic Felt 12mm",
        "main_description": None,
    }
    # Reading in Arabic falls back to English
    assert display_description(item, lang="ar") == "Polyester Acoustic Felt 12mm"
    # Reading in English gives English
    assert display_description(item, lang="en") == "Polyester Acoustic Felt 12mm"


def test_display_description_arabic_only():
    """When only Arabic description exists, display_description falls back to Arabic for English reader."""
    item = {
        "item_code": "YH-815",
        "description_ar": "ألواح ألياف بوليستر عازلة للصوت 12 مم",
        "description_en": None,
    }
    assert display_description(item, lang="ar") == "ألواح ألياف بوليستر عازلة للصوت 12 مم"
    assert display_description(item, lang="en") == "ألواح ألياف بوليستر عازلة للصوت 12 مم"


def test_display_description_both_present():
    """When both exist, each language receives its respective description."""
    item = {
        "item_code": "YH-833",
        "description_ar": "بانل صوتي بوليستر 12 مم - أحمر",
        "description_en": "12mm Polyester Acoustic Panel - Red",
    }
    assert display_description(item, lang="ar") == "بانل صوتي بوليستر 12 مم - أحمر"
    assert display_description(item, lang="en") == "12mm Polyester Acoustic Panel - Red"


def test_display_description_fallback_to_main_and_code():
    """When both ar/en are None, falls back to main_description then item_code."""
    item_main = {
        "item_code": "YH-647",
        "description_ar": None,
        "description_en": None,
        "main_description": "Acoustic Wall Covering",
    }
    assert display_description(item_main, lang="ar") == "Acoustic Wall Covering"
    assert display_description(item_main, lang="en") == "Acoustic Wall Covering"

    item_code_only = {
        "item_code": "YH-646",
        "description_ar": None,
        "description_en": None,
        "main_description": None,
    }
    assert display_description(item_code_only, lang="ar") == "YH-646"
    assert display_description(item_code_only, lang="en") == "YH-646"


def test_export_serialization_with_none_does_not_crash():
    """Ensure serializing or formatting lines with None description_ar never raises TypeError/AttributeError."""
    lines = [
        POLineItem(item_code="YH-808", description_ar=None, description_en="Item 1"),
        POLineItem(item_code="YH-810", description_ar="صنف 2", description_en=None),
        POLineItem(item_code="YH-815", description_ar=None, description_en=None, main_description="Main 3"),
    ]
    # Export simulation: building TSV or string representation
    tsv_rows = []
    for l in lines:
        desc_ar = l.description_ar or ""
        desc_en = l.description_en or ""
        disp = display_description(l, "ar")
        tsv_rows.append(f"{l.item_code}\t{desc_ar}\t{desc_en}\t{disp}")

    assert len(tsv_rows) == 3
    assert "YH-808\t\tItem 1\tItem 1" in tsv_rows[0]
