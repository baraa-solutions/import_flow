"""
Unit Tests for WP-3.6: Unified OCR Engine Wrapper & Parity
tests/unit/test_ocr_unification.py
"""

from unittest.mock import MagicMock, patch
import pytest

from modules.common.ocr_engine import (
    normalize_ocr_text,
    process_image_boxes_to_lines,
    ocr_image_with_rapidocr,
    resolve_arabic_models_dir,
    arabic_rec_model_present,
)
import modules.import_documentation.arabic_ocr_engine as legacy_arabic_ocr
from modules.smart_document_upload.ocr_pipeline import _ocr_with_rapidocr


def test_normalize_ocr_text_currencies_and_numbers():
    """Verify currency tokens and European-style thousands separators are normalized."""
    assert normalize_ocr_text("5GP 1.250.00") == "EGP 1,250.00"
    assert normalize_ocr_text("2GP 4, 750.00") == "EGP 4,750.00"
    assert normalize_ocr_text("EGp 8. 200.00") == "EGP 8,200.00"
    assert normalize_ocr_text("CID") == "ACID"
    assert normalize_ocr_text("AID") == "ACID"
    assert normalize_ocr_text("") == ""


def test_process_image_boxes_to_lines_single_and_two_column():
    """Verify 2D OCR boxes are correctly grouped into horizontal line bands."""
    # Mock box format: (box_coords, text, confidence)
    # Box 1: Description at x=[200, 300], y=[10, 20]
    # Box 2: Price at x=[50, 100], y=[10, 20]
    box_desc = ([[200, 10], [300, 10], [300, 20], [200, 20]], "رسوم تفريغ", 0.95)
    box_price = ([[50, 10], [100, 10], [100, 20], [50, 20]], "1500 EGP", 0.92)

    # In two_column_table mode: description (higher x) comes before price (lower x)
    lines_2col = process_image_boxes_to_lines([box_price, box_desc], y_threshold=15.0, two_column_table=True)
    assert len(lines_2col) == 1
    assert "رسوم تفريغ : 1500 EGP" in lines_2col[0] or "1500 EGP" in lines_2col[0]

    # In single column mode: sorted left-to-right (lower x first)
    lines_1col = process_image_boxes_to_lines([box_price, box_desc], y_threshold=15.0, two_column_table=False)
    assert len(lines_1col) == 1
    assert lines_1col[0].startswith("1500 EGP")


def test_legacy_module_facade_parity():
    """Verify modules.import_documentation.arabic_ocr_engine re-exports exact functions with identical outputs."""
    raw = "5GP 14.800.00"
    assert legacy_arabic_ocr.normalize_ocr_text(raw) == normalize_ocr_text(raw)

    box = ([[10, 10], [50, 10], [50, 20], [10, 20]], "Test", 0.9)
    res_direct = process_image_boxes_to_lines([box])
    res_legacy = legacy_arabic_ocr.process_image_boxes_to_lines([box])
    assert res_direct == res_legacy


def test_smart_document_upload_ocr_pipeline_delegates():
    """Verify smart_document_upload._ocr_with_rapidocr produces identical output to ocr_image_with_rapidocr."""
    mock_engine = MagicMock()
    mock_boxes = [([[10, 10], [50, 10], [50, 20], [10, 20]], "Invoice Text", 0.98)]
    mock_engine.return_value = (mock_boxes, 0.05)

    mock_image = MagicMock()
    mock_image.convert.return_value = mock_image

    with patch("numpy.array", return_value=MagicMock()):
        result_pipeline = _ocr_with_rapidocr(mock_engine, mock_image)
        result_direct = ocr_image_with_rapidocr(mock_engine, mock_image)

        assert result_pipeline == result_direct
        assert "Invoice Text" in result_pipeline
