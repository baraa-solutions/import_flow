"""TASK-AI-001: Verify smart upload OCR helpers delegate to ocr_pipeline (mocked, synthetic data)."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

from modules.smart_document_upload.ocr_pipeline import DocumentTextResult
from modules.smart_document_upload.service import _ocr_image_object, _ocr_pdf_or_image


def test_ocr_pdf_or_image_delegates_to_ocr_pipeline():
    fake_result = DocumentTextResult(
        text="Synthetic OCR Text 123",
        kind="pdf",
        method="ocr",
        ocr_engine="rapidocr",
        pages_total=2,
        pages_processed=2,
        ocr_pages=2,
    )
    with patch(
        "modules.smart_document_upload.ocr_pipeline.extract_document_text",
        return_value=fake_result,
    ) as mock_extract:
        out = _ocr_pdf_or_image("synthetic.pdf", b"%PDF-1.4 fake")

    mock_extract.assert_called_once_with("synthetic.pdf", b"%PDF-1.4 fake")
    assert out == "Synthetic OCR Text 123"


def test_ocr_image_object_delegates_to_ocr_pipeline():
    fake_img = MagicMock()
    processed_img = MagicMock()
    with (
        patch(
            "modules.smart_document_upload.ocr_pipeline.preprocess_image_for_ocr",
            return_value=processed_img,
        ) as mock_pre,
        patch(
            "modules.smart_document_upload.ocr_pipeline.run_ocr_on_image",
            return_value=("١٢٣٤", "rapidocr"),
        ) as mock_run,
    ):
        out = _ocr_image_object(fake_img)

    mock_pre.assert_called_once_with(fake_img)
    mock_run.assert_called_once_with(processed_img)
    assert out == "1234"
