"""Unit tests for mixed-PDF per-page OCR and honest packing/variant extraction.

All test data is 100% synthetic (no real customer, supplier, or shipment data).
"""

from __future__ import annotations

import builtins
import io
from typing import List

import fitz
from PIL import Image

from modules.import_documentation import document_upload_ocr_service as ocr_service
from modules.import_documentation.document_tables import read_document_tables
from modules.import_documentation.packing_variants_service import validate_variant_sums
from modules.smart_document_upload.extractors.packing_list import PackingListExtractor


def _make_blank_png_bytes(width: int = 64, height: int = 64) -> bytes:
    """Create a tiny in-memory white PNG to simulate a scanned image-only page."""
    buf = io.BytesIO()
    Image.new("RGB", (width, height), color=(255, 255, 255)).save(buf, format="PNG")
    return buf.getvalue()


def _build_pdf_bytes(pages: List[str | None]) -> bytes:
    """Build a synthetic PDF in memory.

    String entries render digital text layers; ``None`` entries insert an image-only
    blank page with zero embedded text to simulate a scanned page.
    """
    doc = fitz.open()
    try:
        img_bytes = _make_blank_png_bytes()
        for entry in pages:
            page = doc.new_page(width=595, height=842)
            if entry is not None:
                page.insert_text((50, 72), entry, fontsize=11)
            else:
                page.insert_image(fitz.Rect(36, 36, 559, 806), stream=img_bytes)
        return doc.tobytes()
    finally:
        doc.close()


_DIGITAL_PAGE_1 = (
    "SYNTHETIC EXPORTER LTD.\n"
    "PACKING LIST\n"
    "Packing List No: SYN-PL-2026-001\n"
    "Supplier: Synthetic Exporter Ltd.\n"
    "Consignee: Synthetic Importer LLC\n"
    "Date: 26/12/2026\n"
)

_DIGITAL_PAGE_2 = (
    "Synthetic Shipment Notes Page 2\n"
    "Handling Instructions: Keep dry and store on flat pallets.\n"
    "Reference Code: SYN-REF-90001\n"
)

_OCR_SINGLE_ITEM_SEVEN_COLORS = (
    "Synthetic Modular Panel (12 CTNS / 120 PCS) Model: SYN-MP-01\n"
    "Color numbers\n"
    "SC-01 2 20\n"
    "SC-02 2 20\n"
    "SC-03 2 20\n"
    "SC-04 1 10\n"
    "SC-05 2 20\n"
    "SC-06 1 10\n"
    "SC-07 2 20\n"
    "TOTAL PACKAGES: 12\n"
    "TOTAL GROSS WEIGHT: 420.5 KG\n"
)

_OCR_TWO_ITEMS_UNASSIGNED_COLORS = (
    "Item Code | Description | Qty | Packages | Gross Weight\n"
    "SYN-A01 | Synthetic Panel Alpha | 60 | 6 | 210.0\n"
    "SYN-B02 | Synthetic Panel Beta | 60 | 6 | 210.5\n"
    "Color numbers\n"
    "SC-01 2 20\n"
    "SC-02 2 20\n"
    "SC-03 2 20\n"
    "SC-04 1 10\n"
    "SC-05 2 20\n"
    "SC-06 1 10\n"
    "SC-07 2 20\n"
    "TOTAL GROSS WEIGHT: 420.5 KG\n"
)


def test_mixed_two_page_pdf_preserves_native_and_ocr_text_and_seven_color_weights(monkeypatch):
    pdf_bytes = _build_pdf_bytes([_DIGITAL_PAGE_1, None])
    ocr_calls: List[str] = []

    def _fake_ocr(filename: str, content_bytes: bytes, two_column_table: bool = False) -> str:
        ocr_calls.append(filename)
        assert content_bytes.startswith(b"\x89PNG\r\n\x1a\n")
        return _OCR_SINGLE_ITEM_SEVEN_COLORS

    monkeypatch.setattr(ocr_service, "_ocr_pdf_or_image", _fake_ocr)

    raw_text, spatial_boxes = ocr_service.extract_text_and_boxes_from_uploaded_file(
        "synthetic_mixed_pl.pdf", pdf_bytes
    )

    assert len(ocr_calls) == 1
    assert "#page-2.png" in ocr_calls[0]

    # Page 1 digital text and page 2 OCR text must both be present in original order.
    assert "SYN-PL-2026-001" in raw_text
    assert "Synthetic Importer LLC" in raw_text
    assert "SC-01 2 20" in raw_text
    assert "SC-07 2 20" in raw_text
    assert raw_text.index("SYN-PL-2026-001") < raw_text.index("SC-01 2 20")

    meta = spatial_boxes["_extraction_meta"]
    assert meta["text_source"] == "mixed"
    assert meta["pages_total"] == 2
    assert meta["pages_processed"] == 2
    assert meta["text_page_numbers"] == [1]
    assert meta["ocr_page_numbers"] == [2]
    assert meta["ocr_pages"] == 1
    assert meta["ocr_attempted_pages"] == 1
    assert meta["low_text_page_numbers"] == [2]
    assert meta["has_unrecovered_low_text_pages"] is False
    assert meta["warnings"] == []

    # Downstream packing extraction: 1 item, 7 colors, 2 units (ctns & pcs), total weight only.
    extracted = PackingListExtractor().extract(raw_text, spatial_boxes)
    assert extracted["packing_list_number"] == "SYN-PL-2026-001"
    assert extracted["total_packages"] == 12
    assert extracted["total_gross_weight_kg"] == 420.5
    assert extracted["total_net_weight_kg"] is None
    assert len(extracted["items"]) == 1

    parent_item = extracted["items"][0]
    assert parent_item["packages_count"] == 12.0
    assert parent_item["quantity"] == 120.0
    variants = parent_item["variants"]
    assert len(variants) == 7
    assert [v["variant_code"] for v in variants] == [f"SC-0{i}" for i in range(1, 8)]
    for variant in variants:
        assert variant["net_weight_kg"] is None
        assert variant["gross_weight_kg"] is None
        assert variant["cbm"] is None

    assert validate_variant_sums(parent_item, variants) is None


def test_mixed_pdf_two_items_does_not_assign_seven_colors_blindly(monkeypatch):
    pdf_bytes = _build_pdf_bytes([_DIGITAL_PAGE_1, None])

    monkeypatch.setattr(
        ocr_service,
        "_ocr_pdf_or_image",
        lambda filename, content_bytes, two_column_table=False: _OCR_TWO_ITEMS_UNASSIGNED_COLORS,
    )

    raw_text, spatial_boxes = ocr_service.extract_text_and_boxes_from_uploaded_file(
        "synthetic_ambiguous_colors.pdf", pdf_bytes
    )

    assert spatial_boxes["_extraction_meta"]["text_source"] == "mixed"

    extracted = PackingListExtractor().extract(raw_text, spatial_boxes)
    assert len(extracted["items"]) == 2
    assert "variants" not in extracted["items"][0]
    assert "variants" not in extracted["items"][1]
    assert extracted.get("requires_review") is True

    unassigned = [
        w for w in extracted.get("extraction_warnings", [])
        if w.get("code") == "UNASSIGNED_PACKING_VARIANTS"
    ]
    assert len(unassigned) == 1
    assert len(unassigned[0]["variants"]) == 7
    for variant in unassigned[0]["variants"]:
        assert variant["net_weight_kg"] is None
        assert variant["gross_weight_kg"] is None
        assert variant["cbm"] is None


def test_packing_table_with_seven_colors_and_total_weight_only_invents_no_weights():
    table_text = (
        "Item Code | Color | Qty (PCS) | Packages\n"
        "SYN-MP-01 | Color-A | 20 | 2\n"
        "SYN-MP-01 | Color-B | 20 | 2\n"
        "SYN-MP-01 | Color-C | 20 | 2\n"
        "SYN-MP-01 | Color-D | 10 | 1\n"
        "SYN-MP-01 | Color-E | 20 | 2\n"
        "SYN-MP-01 | Color-F | 10 | 1\n"
        "SYN-MP-01 | Color-G | 20 | 2\n"
        "Total | | 120 | 12\n"
        "TOTAL GROSS WEIGHT: 420.5 KG\n"
    )

    tables = read_document_tables(table_text)
    assert len(tables.packing) == 7
    assert tables.totals["total_packages"] == 12.0
    for row in tables.packing:
        assert row.get("gross_weight_kg") is None
        assert row.get("net_weight_kg") is None

    extracted = PackingListExtractor().extract(table_text, {})
    assert extracted["total_packages"] == 12.0
    assert extracted["total_gross_weight_kg"] == 420.5
    assert extracted["total_net_weight_kg"] is None
    assert len(extracted["items"]) == 7
    for item in extracted["items"]:
        assert item.get("gross_weight_kg") is None
        assert item.get("net_weight_kg") is None


def test_all_digital_pdf_does_not_invoke_ocr(monkeypatch):
    pdf_bytes = _build_pdf_bytes([_DIGITAL_PAGE_1, _DIGITAL_PAGE_2])
    ocr_calls: List[str] = []

    def _fail_if_called(filename: str, content_bytes: bytes, two_column_table: bool = False) -> str:
        ocr_calls.append(filename)
        raise AssertionError(f"OCR must not be called for all-digital PDF: {filename}")

    monkeypatch.setattr(ocr_service, "_ocr_pdf_or_image", _fail_if_called)

    raw_text, spatial_boxes = ocr_service.extract_text_and_boxes_from_uploaded_file(
        "synthetic_digital.pdf", pdf_bytes
    )

    assert ocr_calls == []
    assert raw_text.index("SYN-PL-2026-001") < raw_text.index("SYN-REF-90001")

    meta = spatial_boxes["_extraction_meta"]
    assert meta["text_source"] == "text_layer"
    assert meta["pages_total"] == 2
    assert meta["text_page_numbers"] == [1, 2]
    assert meta["ocr_page_numbers"] == []
    assert meta["ocr_pages"] == 0
    assert meta["ocr_attempted_pages"] == 0
    assert meta["has_unrecovered_low_text_pages"] is False
    assert meta["warnings"] == []


def test_mixed_pdf_ocr_page_cap_reports_honest_warning(monkeypatch):
    # 1 digital page + 4 scanned pages (> MAX_OCR_PDF_PAGES = 3)
    pdf_bytes = _build_pdf_bytes([_DIGITAL_PAGE_1, None, None, None, None])
    ocr_calls: List[str] = []

    def _fake_ocr(filename: str, content_bytes: bytes, two_column_table: bool = False) -> str:
        ocr_calls.append(filename)
        return f"Synthetic OCR Content For {filename} Item Block"

    monkeypatch.setattr(ocr_service, "_ocr_pdf_or_image", _fake_ocr)

    raw_text, spatial_boxes = ocr_service.extract_text_and_boxes_from_uploaded_file(
        "synthetic_cap.pdf", pdf_bytes
    )

    assert len(ocr_calls) == ocr_service.MAX_OCR_PDF_PAGES
    meta = spatial_boxes["_extraction_meta"]
    assert meta["text_source"] == "mixed"
    assert meta["pages_total"] == 5
    assert meta["pages_processed"] == 5
    assert meta["text_page_numbers"] == [1]
    assert meta["ocr_page_numbers"] == [2, 3, 4]
    assert meta["ocr_pages"] == 3
    assert meta["low_text_page_numbers"] == [2, 3, 4, 5]
    assert meta["has_unrecovered_low_text_pages"] is True
    assert "page_5_ocr_skipped_page_cap" in meta["warnings"]
    assert raw_text.index("SYN-PL-2026-001") < raw_text.index("page-2.png")
    assert raw_text.index("page-2.png") < raw_text.index("page-4.png")


def test_extract_text_from_uploaded_file_preserves_mixed_pdf_order(monkeypatch):
    pdf_bytes = _build_pdf_bytes([_DIGITAL_PAGE_1, None])

    monkeypatch.setattr(
        ocr_service,
        "_ocr_pdf_or_image",
        lambda filename, content_bytes, two_column_table=False: _OCR_SINGLE_ITEM_SEVEN_COLORS,
    )

    raw_text = ocr_service.extract_text_from_uploaded_file("synthetic_mixed_text.pdf", pdf_bytes)

    assert "SYN-PL-2026-001" in raw_text
    assert "SC-01 2 20" in raw_text
    assert raw_text.index("SYN-PL-2026-001") < raw_text.index("SC-07 2 20")


def test_all_scanned_pdf_reports_ocr_text_source(monkeypatch):
    pdf_bytes = _build_pdf_bytes([None])

    monkeypatch.setattr(
        ocr_service,
        "_ocr_pdf_or_image",
        lambda filename, content_bytes, two_column_table=False: _OCR_SINGLE_ITEM_SEVEN_COLORS,
    )

    raw_text, spatial_boxes = ocr_service.extract_text_and_boxes_from_uploaded_file(
        "synthetic_scanned.pdf", pdf_bytes
    )

    assert "SC-01 2 20" in raw_text
    meta = spatial_boxes["_extraction_meta"]
    assert meta["text_source"] == "ocr"
    assert meta["text_page_numbers"] == []
    assert meta["ocr_page_numbers"] == [1]
    assert meta["ocr_pages"] == 1
    assert meta["has_unrecovered_low_text_pages"] is False


def test_pypdf_fallback_mixed_pdf_reports_honest_warning(monkeypatch):
    pdf_bytes = _build_pdf_bytes([_DIGITAL_PAGE_1, None])
    real_import = builtins.__import__

    def _block_fitz(name, *args, **kwargs):
        if name == "fitz":
            raise ImportError("PyMuPDF blocked for synthetic fallback test")
        return real_import(name, *args, **kwargs)

    ocr_calls: List[str] = []
    monkeypatch.setattr(builtins, "__import__", _block_fitz)
    monkeypatch.setattr(
        ocr_service,
        "_ocr_pdf_or_image",
        lambda filename, content_bytes, two_column_table=False: ocr_calls.append(filename) or "",
    )

    raw_text, spatial_boxes = ocr_service.extract_text_and_boxes_from_uploaded_file(
        "synthetic_pypdf_mixed.pdf", pdf_bytes
    )

    assert ocr_calls == []
    assert "SYN-PL-2026-001" in raw_text
    meta = spatial_boxes["_extraction_meta"]
    assert meta["text_source"] == "text_layer"
    assert meta["text_page_numbers"] == [1]
    assert meta["low_text_page_numbers"] == [2]
    assert meta["ocr_pages"] == 0
    assert meta["has_unrecovered_low_text_pages"] is True
    assert "pdf_ocr_skipped_pymupdf_unavailable" in meta["warnings"]


def test_pypdf_fallback_all_scanned_pdf_enforces_page_cap_and_long_edge_budget(monkeypatch):
    # 5 scanned pages (> MAX_OCR_PDF_PAGES = 3) with PyMuPDF unavailable.
    pdf_bytes = _build_pdf_bytes([None, None, None, None, None])
    real_import = builtins.__import__

    def _block_fitz(name, *args, **kwargs):
        if name == "fitz":
            raise ImportError("PyMuPDF blocked for synthetic fallback cap test")
        return real_import(name, *args, **kwargs)

    import modules.common.ocr_engine as common_ocr
    import pypdfium2 as pdfium

    render_scales: List[float] = []
    rendered_sizes: List[tuple] = []

    class _FakeBitmap:
        def __init__(self, size):
            self._size = size

        def to_pil(self):
            return Image.new("RGB", self._size, color=(255, 255, 255))

    class _FakePage:
        def __init__(self, idx: int):
            self._idx = idx

        def get_size(self):
            # Oversized page (5000 x 3000 pt) exceeds MAX_OCR_LONG_EDGE_PX at default scale=2.5.
            return (5000.0, 3000.0)

        def render(self, scale: float = 1.0):
            render_scales.append(scale)
            size = (max(1, int(round(5000.0 * scale))), max(1, int(round(3000.0 * scale))))
            rendered_sizes.append(size)
            return _FakeBitmap(size)

    class _FakePdfDocument:
        def __init__(self, _bytes: bytes):
            self._pages = [_FakePage(i) for i in range(5)]

        def __len__(self):
            return len(self._pages)

        def get_page(self, idx: int):
            return self._pages[idx]

    def _fake_engine(img_np):
        h, w = img_np.shape[:2]
        assert max(w, h) <= ocr_service.MAX_OCR_LONG_EDGE_PX
        return (
            [([[10, 10], [200, 10], [200, 30], [10, 30]], f"Synthetic scanned page text {w}x{h}", 0.99)],
            None,
        )

    monkeypatch.setattr(builtins, "__import__", _block_fitz)
    monkeypatch.setattr(pdfium, "PdfDocument", _FakePdfDocument)
    monkeypatch.setattr(common_ocr, "get_shared_ocr_engine", lambda: _fake_engine)

    raw_text, spatial_boxes = ocr_service.extract_text_and_boxes_from_uploaded_file(
        "synthetic_pypdf_all_scanned_cap.pdf", pdf_bytes
    )

    assert len(render_scales) == ocr_service.MAX_OCR_PDF_PAGES
    assert all(scale <= ocr_service.MAX_OCR_LONG_EDGE_PX / 5000.0 + 1e-9 for scale in render_scales)
    assert all(max(w, h) <= ocr_service.MAX_OCR_LONG_EDGE_PX for w, h in rendered_sizes)
    assert "--- PAGE 1 ---" in raw_text
    assert "--- PAGE 3 ---" in raw_text
    assert "--- PAGE 4 ---" not in raw_text

    meta = spatial_boxes["_extraction_meta"]
    assert meta["text_source"] == "ocr"
    assert meta["pages_total"] == 5
    assert meta["pages_processed"] == 5
    assert meta["text_page_numbers"] == []
    assert meta["low_text_page_numbers"] == [1, 2, 3, 4, 5]
    assert meta["ocr_attempted_pages"] == 3
    assert meta["ocr_page_numbers"] == [1, 2, 3]
    assert meta["ocr_pages"] == 3
    assert meta["has_unrecovered_low_text_pages"] is True
    assert "page_4_ocr_skipped_page_cap" in meta["warnings"]
    assert "page_5_ocr_skipped_page_cap" in meta["warnings"]


def test_pypdf_fallback_all_scanned_no_ocr_text_still_reports_skipped_pages(monkeypatch):
    pdf_bytes = _build_pdf_bytes([None, None, None, None])
    real_import = builtins.__import__

    def _block_fitz(name, *args, **kwargs):
        if name == "fitz":
            raise ImportError("PyMuPDF blocked for synthetic empty OCR test")
        return real_import(name, *args, **kwargs)

    seen_kwargs: List[dict] = []

    def _empty_ocr(filename: str, content_bytes: bytes, two_column_table: bool = False, **kwargs) -> str:
        seen_kwargs.append(kwargs)
        return ""

    monkeypatch.setattr(builtins, "__import__", _block_fitz)
    monkeypatch.setattr(ocr_service, "_ocr_pdf_or_image", _empty_ocr)

    _, spatial_boxes = ocr_service.extract_text_and_boxes_from_uploaded_file(
        "synthetic_pypdf_empty_ocr.pdf", pdf_bytes
    )

    assert seen_kwargs == [
        {
            "max_pages": ocr_service.MAX_OCR_PDF_PAGES,
            "max_long_edge_px": ocr_service.MAX_OCR_LONG_EDGE_PX,
        }
    ]
    meta = spatial_boxes["_extraction_meta"]
    assert meta["text_source"] == "none"
    assert meta["ocr_attempted_pages"] == 3
    assert meta["ocr_page_numbers"] == []
    assert meta["ocr_pages"] == 0
    assert meta["has_unrecovered_low_text_pages"] is True
    assert "pdf_ocr_no_text" in meta["warnings"]
    assert "page_4_ocr_skipped_page_cap" in meta["warnings"]
