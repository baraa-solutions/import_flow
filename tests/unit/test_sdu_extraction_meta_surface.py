"""
Synthetic unit tests verifying Smart Document Upload preserves per-file
_extraction_meta, propagates OCR/page warnings into extraction_warnings,
and sets requires_review=True when has_unrecovered_low_text_pages is True.
"""

from modules.smart_document_upload import service as sdu_service
from modules.smart_document_upload.schemas import SmartUploadResponse


class _DummyExtractor:
    def extract(self, raw_text, spatial_boxes, **kwargs):
        return {
            "invoice_number": "INV-SYNTH-100",
            "extraction_warnings": [],
        }

    def compute_confidence(self, extracted):
        score = 1.0
        if extracted.get("requires_review"):
            score = min(score, 0.75)
        return score

    def missing_required(self, extracted):
        return []


def test_parse_uploaded_document_surfaces_meta_warnings_and_review(monkeypatch):
    meta = {
        "text_source": "mixed",
        "pages_total": 5,
        "pages_processed": 5,
        "text_page_numbers": [1, 2],
        "ocr_page_numbers": [3, 4],
        "low_text_page_numbers": [3, 4, 5],
        "has_unrecovered_low_text_pages": True,
        "warnings": ["page_5_ocr_skipped_page_cap"],
    }

    monkeypatch.setattr(
        sdu_service,
        "extract_raw_text_and_boxes",
        lambda filename, content_bytes: ("Synthetic invoice text", {"_extraction_meta": meta}),
    )
    monkeypatch.setitem(sdu_service._EXTRACTOR_MAP, "synthetic-test", _DummyExtractor())
    monkeypatch.setattr(
        sdu_service,
        "verify_extracted_entities",
        lambda db, fields: {
            "supplier_verified": None,
            "supplier_id": None,
            "supplier_code": None,
            "importer_verified": None,
            "importer_id": None,
            "importer_code": None,
        },
    )

    result = sdu_service.parse_uploaded_document(
        db=None,
        module_name="synthetic-test",
        filename="mixed_invoice.pdf",
        file_type="pdf",
        content_bytes=b"%PDF-synthetic",
        save_session=False,
    )

    assert result["requires_review"] is True
    assert result["extraction_status"] == "PARTIAL"
    assert result["confidence_score"] == 0.75
    assert len(result["extraction_meta"]) == 1
    assert result["extraction_meta"][0]["filename"] == "mixed_invoice.pdf"
    assert result["extraction_meta"][0]["has_unrecovered_low_text_pages"] is True
    assert any(
        w["code"] == "page_5_ocr_skipped_page_cap"
        and w["filename"] == "mixed_invoice.pdf"
        for w in result["extraction_warnings"]
    )
    assert "Unrecovered low-text/scanned pages" in result["extraction_notes"]

    # Verify Pydantic response schema preserves extraction_meta
    validated = SmartUploadResponse(**result)
    assert len(validated.extraction_meta) == 1
    assert validated.requires_review is True
    assert validated.extraction_warnings[0]["code"] == "page_5_ocr_skipped_page_cap"


def test_parse_multiple_documents_preserves_per_file_meta_without_overwrite(monkeypatch):
    meta_a = {
        "text_source": "mixed",
        "has_unrecovered_low_text_pages": True,
        "warnings": ["page_5_ocr_skipped_page_cap"],
    }
    meta_b = {
        "text_source": "text_layer",
        "has_unrecovered_low_text_pages": False,
        "warnings": [],
    }
    responses = {
        "invoice.pdf": ("Invoice text", {"box_a": 1, "_extraction_meta": meta_a}),
        "packing.pdf": ("Packing text", {"box_b": 2, "_extraction_meta": meta_b}),
    }
    seen_boxes = {}

    class _CapturingExtractor(_DummyExtractor):
        def extract(self, raw_text, spatial_boxes, **kwargs):
            seen_boxes.update(spatial_boxes)
            return super().extract(raw_text, spatial_boxes, **kwargs)

    monkeypatch.setattr(
        sdu_service,
        "extract_raw_text_and_boxes",
        lambda filename, content_bytes: responses[filename],
    )
    monkeypatch.setitem(sdu_service._EXTRACTOR_MAP, "synthetic-multi", _CapturingExtractor())
    monkeypatch.setattr(
        sdu_service,
        "verify_extracted_entities",
        lambda db, fields: {
            "supplier_verified": None,
            "supplier_id": None,
            "supplier_code": None,
            "importer_verified": None,
            "importer_id": None,
            "importer_code": None,
        },
    )

    result = sdu_service.parse_multiple_uploaded_documents(
        db=None,
        module_name="synthetic-multi",
        files_data=[
            ("invoice.pdf", "pdf", b"a"),
            ("packing.pdf", "pdf", b"b"),
        ],
        save_session=False,
    )

    # _extraction_meta must not collide/overwrite inside combined spatial boxes
    assert "_extraction_meta" not in seen_boxes
    assert seen_boxes == {"box_a": 1, "box_b": 2}

    # Both files' metadata preserved in order
    assert [m["filename"] for m in result["extraction_meta"]] == [
        "invoice.pdf",
        "packing.pdf",
    ]
    assert result["extraction_meta"][0]["text_source"] == "mixed"
    assert result["extraction_meta"][1]["text_source"] == "text_layer"
    assert result["requires_review"] is True
    assert result["confidence_score"] == 0.75
    assert any(
        w["code"] == "page_5_ocr_skipped_page_cap" and w["filename"] == "invoice.pdf"
        for w in result["extraction_warnings"]
    )
    # Original meta dicts must not be mutated
    assert "filename" not in meta_a
    assert "filename" not in meta_b


def test_clean_meta_does_not_flag_review(monkeypatch):
    meta_clean = {
        "text_source": "text_layer",
        "has_unrecovered_low_text_pages": False,
        "warnings": [],
    }
    monkeypatch.setattr(
        sdu_service,
        "extract_raw_text_and_boxes",
        lambda filename, content_bytes: ("Clean digital PDF", {"_extraction_meta": meta_clean}),
    )
    monkeypatch.setitem(sdu_service._EXTRACTOR_MAP, "synthetic-clean", _DummyExtractor())
    monkeypatch.setattr(
        sdu_service,
        "verify_extracted_entities",
        lambda db, fields: {
            "supplier_verified": None,
            "supplier_id": None,
            "supplier_code": None,
            "importer_verified": None,
            "importer_id": None,
            "importer_code": None,
        },
    )

    result = sdu_service.parse_uploaded_document(
        db=None,
        module_name="synthetic-clean",
        filename="clean.pdf",
        file_type="pdf",
        content_bytes=b"%PDF-clean",
        save_session=False,
    )

    assert result["requires_review"] is False
    assert result["extraction_status"] == "SUCCESS"
    assert result["confidence_score"] == 1.0
    assert result["extraction_warnings"] == []
    assert len(result["extraction_meta"]) == 1
    assert result["extraction_meta"][0]["text_source"] == "text_layer"


def test_unrecovered_pages_without_warning_strings_emits_fallback_warning(monkeypatch):
    meta_no_warn = {
        "text_source": "mixed",
        "has_unrecovered_low_text_pages": True,
        "warnings": [],
    }
    monkeypatch.setattr(
        sdu_service,
        "extract_raw_text_and_boxes",
        lambda filename, content_bytes: ("Partial text", {"_extraction_meta": meta_no_warn}),
    )
    monkeypatch.setattr(
        sdu_service.CommercialInvoiceExtractor,
        "extract",
        lambda self, raw_text, spatial_boxes: {"items": []},
    )

    result = sdu_service.extract_commercial_invoice_service(
        filename="partial.pdf",
        content_bytes=b"%PDF-partial",
    )

    assert result["requires_review"] is True
    assert len(result["extraction_meta"]) == 1
    assert any(
        w["code"] == "UNRECOVERED_LOW_TEXT_PAGES" and w["filename"] == "partial.pdf"
        for w in result["extraction_warnings"]
    )
