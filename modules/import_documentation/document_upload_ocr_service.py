"""
OCR, spatial text parsing, and file content extraction service for uploaded documents.
"""

import io
import logging
import re
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

# OLE2 / BIFF legacy Excel (.xls) magic header
_OLE2_MAGIC = b"\xd0\xcf\x11\xe0"
_LEGACY_XLS_ERROR_MSG = (
    "Legacy binary .xls (OLE2/BIFF) format is not supported. "
    "Please re-save or convert the file to .xlsx."
)
_TRAILING_UNIT_RE = re.compile(
    r"^(.*?)\s*([\[(]\s*(?:kg[s]?|كجم|cbm|m[³3]|mm|cm|m|usd|eur|gbp|egp|cny|sar|aed|pcs|sqm|m[²2])\s*[\])])\s*$",
    re.I,
)

# Per-page PDF extraction & OCR guardrails (OCR cap mirrors smart_document_upload/ocr_pipeline.py)
MAX_PDF_PAGES = 50
MAX_OCR_PDF_PAGES = 3
MIN_PAGE_TEXT_CHARS = 25
PDF_OCR_RENDER_DPI = 200
MAX_OCR_LONG_EDGE_PX = 4000
MIN_PDF_RENDER_DPI = 10


def _meaningful_char_count(text: Optional[str]) -> int:
    """Count letters and digits so dot/line-only headers or blank pages trigger OCR."""
    if not text:
        return 0
    return sum(1 for ch in text if ch.isalnum())


def _is_two_column_doc(filename: str, two_column_table: bool = False) -> bool:
    lower = (filename or "").lower()
    return two_column_table or any(
        k in lower for k in ["price", "quotation", "rate", "مستخلص", "مقايسة", "عرض", "اسعار"]
    )


def _pdf_render_dpi(width_pt: float, height_pt: float) -> float:
    """Clamp render DPI so oversized PDF pages never exceed MAX_OCR_LONG_EDGE_PX."""
    long_edge_pt = max(float(width_pt), float(height_pt), 1.0)
    return min(float(PDF_OCR_RENDER_DPI), MAX_OCR_LONG_EDGE_PX * 72.0 / long_edge_pt)


def _extract_page1_spatial_boxes(page: Any, fitz_module: Any) -> Dict[str, str]:
    """Extract standard B/L spatial bounding boxes from page 1 using PyMuPDF."""
    boxes: Dict[str, str] = {}
    w = page.rect.width
    h = page.rect.height
    try:
        boxes["shipper_box"] = page.get_text("text", clip=fitz_module.Rect(0, 0.050 * h, 0.46 * w, 0.148 * h)) or ""
        boxes["consignee_box"] = page.get_text("text", clip=fitz_module.Rect(0, 0.145 * h, 0.46 * w, 0.212 * h)) or ""
        boxes["notify_box"] = page.get_text("text", clip=fitz_module.Rect(0, 0.210 * h, 0.46 * w, 0.285 * h)) or ""
        boxes["header_box"] = page.get_text("text", clip=fitz_module.Rect(0.48 * w, 0, w, 0.20 * h)) or ""
        boxes["vessel_ports_box"] = page.get_text("text", clip=fitz_module.Rect(0, 0.285 * h, w, 0.340 * h)) or ""
        boxes["cargo_table_box"] = page.get_text("text", clip=fitz_module.Rect(0, 0.33 * h, w, 0.82 * h)) or ""
        boxes["weight_column_box"] = page.get_text("text", clip=fitz_module.Rect(0.65 * w, 0.40 * h, w, 0.82 * h)) or ""
    except Exception as crop_err:
        logger.debug("fitz spatial crop note: %s", crop_err)
    return boxes


def _render_pdf_page_png(page: Any, fitz_module: Any) -> Optional[bytes]:
    """Render a single PDF page to PNG bytes within the OCR pixel budget."""
    dpi = _pdf_render_dpi(page.rect.width, page.rect.height)
    if dpi < MIN_PDF_RENDER_DPI:
        return None
    zoom = dpi / 72.0
    pixmap = page.get_pixmap(matrix=fitz_module.Matrix(zoom, zoom), colorspace=fitz_module.csRGB, alpha=False)
    return pixmap.tobytes("png")


def _ocr_single_pdf_page(
    filename: str,
    page_number: int,
    page: Any,
    fitz_module: Any,
    two_column_table: bool = False,
) -> Tuple[str, Optional[str]]:
    """Rasterize and OCR a single scanned/low-text PDF page via _ocr_pdf_or_image."""
    try:
        page_png = _render_pdf_page_png(page, fitz_module)
    except Exception as exc:
        logger.warning("PDF page %s render failed for '%s': %s", page_number, filename, exc)
        return "", f"page_{page_number}_render_failed: {type(exc).__name__}"

    if page_png is None:
        return "", f"page_{page_number}_too_large_for_ocr"

    try:
        ocr_text = _ocr_pdf_or_image(
            f"{filename}#page-{page_number}.png",
            page_png,
            two_column_table=two_column_table,
        )
        return ocr_text or "", None
    except Exception as exc:
        logger.warning("PDF page %s OCR failed for '%s': %s", page_number, filename, exc)
        return "", f"page_{page_number}_ocr_failed: {type(exc).__name__}"


def _finalize_pdf_text_source(meta: Dict[str, Any]) -> None:
    """Compute honest text_source and ocr_pages count from per-page extraction outcomes."""
    has_text = bool(meta["text_page_numbers"])
    has_ocr = bool(meta["ocr_page_numbers"])
    meta["ocr_pages"] = len(meta["ocr_page_numbers"])
    if has_text and has_ocr:
        meta["text_source"] = "mixed"
    elif has_ocr:
        meta["text_source"] = "ocr"
    elif has_text:
        meta["text_source"] = "text_layer"
    else:
        meta["text_source"] = "none"


def _extract_pdf_pypdf_fallback(
    filename: str,
    content_bytes: bytes,
    meta: Dict[str, Any],
    two_column_table: bool = False,
) -> str:
    """Fallback per-page text-layer extraction via pypdf when PyMuPDF is unavailable or fails."""
    try:
        import pypdf

        reader = pypdf.PdfReader(io.BytesIO(content_bytes))
        total_pages = len(reader.pages)
        meta["pages_total"] = total_pages
        parts: List[str] = []

        for page_idx in range(min(total_pages, MAX_PDF_PAGES)):
            page_num = page_idx + 1
            meta["pages_processed"] += 1
            page = reader.pages[page_idx]
            try:
                page_text = page.extract_text(extraction_mode="layout") or ""
            except Exception:
                page_text = page.extract_text() or ""

            if _meaningful_char_count(page_text) >= MIN_PAGE_TEXT_CHARS:
                meta["text_page_numbers"].append(page_num)
                parts.append(page_text)
            else:
                meta["low_text_page_numbers"].append(page_num)
                if page_text.strip():
                    parts.append(page_text)

        if total_pages > MAX_PDF_PAGES:
            meta["warnings"].append(f"pdf_truncated_to_{MAX_PDF_PAGES}_pages")

        text_content = "\n\n".join(parts)
        if meta["low_text_page_numbers"]:
            if not meta["text_page_numbers"]:
                # Entire document lacks embedded text: attempt bounded whole-PDF OCR fallback.
                ocr_target_pages = list(meta["low_text_page_numbers"][:MAX_OCR_PDF_PAGES])
                meta["ocr_attempted_pages"] = len(ocr_target_pages)
                ocr_text = _ocr_pdf_or_image(
                    filename,
                    content_bytes,
                    two_column_table=two_column_table,
                    max_pages=MAX_OCR_PDF_PAGES,
                    max_long_edge_px=MAX_OCR_LONG_EDGE_PX,
                )
                if _meaningful_char_count(ocr_text) > _meaningful_char_count(text_content):
                    text_content = ocr_text
                    meta["ocr_page_numbers"] = ocr_target_pages
                else:
                    meta["has_unrecovered_low_text_pages"] = True
                    meta["warnings"].append("pdf_ocr_no_text")
                for skipped_page in meta["low_text_page_numbers"][MAX_OCR_PDF_PAGES:]:
                    meta["has_unrecovered_low_text_pages"] = True
                    meta["warnings"].append(f"page_{skipped_page}_ocr_skipped_page_cap")
            else:
                # Mixed PDF cannot do selective per-page raster OCR without PyMuPDF.
                meta["has_unrecovered_low_text_pages"] = True
                meta["warnings"].append("pdf_ocr_skipped_pymupdf_unavailable")

        _finalize_pdf_text_source(meta)
        return text_content
    except Exception as e2:
        meta["has_unrecovered_low_text_pages"] = bool(meta["low_text_page_numbers"])
        meta["warnings"].append(f"pdf_extraction_failed: {type(e2).__name__}")
        _finalize_pdf_text_source(meta)
        return f"PDF Extraction Note: {str(e2)}"


def extract_pdf_with_metadata(
    filename: str, content_bytes: bytes, two_column_table: bool = False
) -> Tuple[str, dict, Dict[str, Any]]:
    """
    Extract PDF text page-by-page preserving original page order.

    Digital pages (>= MIN_PAGE_TEXT_CHARS alphanumeric chars) keep their native text layer
    without invoking OCR. Low-text / scanned pages trigger selective per-page OCR up to
    MAX_OCR_PDF_PAGES. Returns (text_content, spatial_boxes, extraction_meta).
    """
    is_two_col = _is_two_column_doc(filename, two_column_table=two_column_table)
    spatial_boxes: dict = {}
    meta: Dict[str, Any] = {
        "text_source": "none",
        "pages_total": 0,
        "pages_processed": 0,
        "text_page_numbers": [],
        "ocr_page_numbers": [],
        "ocr_pages": 0,
        "ocr_attempted_pages": 0,
        "ocr_page_cap": MAX_OCR_PDF_PAGES,
        "low_text_page_numbers": [],
        "has_unrecovered_low_text_pages": False,
        "warnings": [],
    }

    try:
        import fitz  # PyMuPDF
    except Exception as import_err:
        logger.warning("PyMuPDF unavailable (%s). Falling back to pypdf.", import_err)
        meta["warnings"].append(f"pdf_pymupdf_unavailable: {type(import_err).__name__}")
        text_content = _extract_pdf_pypdf_fallback(
            filename, content_bytes, meta, two_column_table=is_two_col
        )
        return text_content, spatial_boxes, meta

    try:
        doc = fitz.open(stream=content_bytes, filetype="pdf")
    except Exception as open_err:
        logger.warning("PyMuPDF failed to open PDF '%s': %s. Falling back to pypdf.", filename, open_err)
        meta["warnings"].append(f"pdf_pymupdf_failed: {type(open_err).__name__}")
        text_content = _extract_pdf_pypdf_fallback(
            filename, content_bytes, meta, two_column_table=is_two_col
        )
        return text_content, spatial_boxes, meta

    page_parts: List[str] = []
    pp_doc = None
    try:
        try:
            import pdfplumber

            pp_doc = pdfplumber.open(io.BytesIO(content_bytes), pages=list(range(1, MAX_PDF_PAGES + 1)))
            pp_pages = pp_doc.pages
        except Exception as pp_err:
            logger.warning("pdfplumber unavailable or failed for '%s': %s", filename, pp_err)
            meta["warnings"].append(f"pdf_pdfplumber_failed: {type(pp_err).__name__}")
            pp_pages = []

        total_pages = doc.page_count
        meta["pages_total"] = total_pages
        for page_idx in range(min(total_pages, MAX_PDF_PAGES)):
            page_num = page_idx + 1
            meta["pages_processed"] += 1
            try:
                page = doc.load_page(page_idx)
                if page_idx == 0:
                    spatial_boxes.update(_extract_page1_spatial_boxes(page, fitz))
                native_text = page.get_text("text", sort=True) or page.get_text("text") or ""
            except Exception as page_err:
                logger.warning("PDF page %s could not be read in '%s': %s", page_num, filename, page_err)
                meta["warnings"].append(f"page_{page_num}_unreadable: {type(page_err).__name__}")
                meta["has_unrecovered_low_text_pages"] = True
                continue

            native_chars = _meaningful_char_count(native_text)
            if native_chars >= MIN_PAGE_TEXT_CHARS:
                if page_idx < len(pp_pages):
                    table_text, pp_warn = _extract_pdf_page_with_pdfplumber(
                        pp_pages[page_idx], page
                    )
                    if pp_warn:
                        meta["warnings"].append(f"page_{page_num}_{pp_warn}")
                    if table_text:
                        native_text = table_text
                page_parts.append(native_text)
                meta["text_page_numbers"].append(page_num)
                continue

            # Scanned or low-text page: run selective per-page OCR within budget
            meta["low_text_page_numbers"].append(page_num)
            if meta["ocr_attempted_pages"] >= MAX_OCR_PDF_PAGES:
                meta["warnings"].append(f"page_{page_num}_ocr_skipped_page_cap")
                meta["has_unrecovered_low_text_pages"] = True
                if native_text.strip():
                    page_parts.append(native_text)
                continue

            meta["ocr_attempted_pages"] += 1
            ocr_text, ocr_warning = _ocr_single_pdf_page(
                filename, page_num, page, fitz, two_column_table=is_two_col
            )
            if ocr_warning:
                meta["warnings"].append(ocr_warning)

            ocr_chars = _meaningful_char_count(ocr_text)
            if ocr_text and ocr_chars > native_chars:
                page_parts.append(ocr_text)
                meta["ocr_page_numbers"].append(page_num)
            else:
                meta["has_unrecovered_low_text_pages"] = True
                if not ocr_warning:
                    meta["warnings"].append(f"page_{page_num}_ocr_no_text")
                if native_text.strip():
                    page_parts.append(native_text)

        if total_pages > MAX_PDF_PAGES:
            meta["warnings"].append(f"pdf_truncated_to_{MAX_PDF_PAGES}_pages")
    finally:
        if pp_doc is not None:
            try:
                pp_doc.close()
            except Exception as close_err:
                logger.debug("pdfplumber close note: %s", close_err)
        doc.close()

    _finalize_pdf_text_source(meta)
    return "\n\n".join(page_parts), spatial_boxes, meta


def _extract_pdf_page_with_pdfplumber(
    pp_page: Any, fitz_page: Any
) -> Tuple[Optional[str], Optional[str]]:
    """Extract ruled PDF tables via pdfplumber as pipe-delimited rows while preserving surrounding prose.

    Returns (combined_text, warning). If no valid bordered table is found, returns (None, None)
    so the caller keeps the PyMuPDF text-layer fallback.
    """
    try:
        found = pp_page.find_tables() or []
    except Exception as exc:
        logger.warning("pdfplumber table detection failed: %s", exc)
        return None, f"pdfplumber_table_error: {type(exc).__name__}"

    valid_tables: List[Tuple[Tuple[float, float, float, float], List[str]]] = []
    for tbl in found:
        try:
            raw_rows = tbl.extract() or []
        except Exception as exc:
            logger.warning("pdfplumber table extract failed: %s", exc)
            return None, f"pdfplumber_extract_error: {type(exc).__name__}"
        if len(raw_rows) < 2:
            continue
        max_cols = max((len(r) for r in raw_rows if r), default=0)
        if max_cols < 2:
            continue
        pipe_rows: List[str] = []
        multi_col_rows = 0
        has_multiline_block_cell = False
        has_degenerate_giant_cell = False
        for row in raw_rows:
            cells: List[str] = []
            non_empty_count = 0
            for c in row:
                if c is None:
                    cells.append("")
                    continue
                raw_c = str(c)
                if re.search(r"(?im)\bItem\s+N(?:°|o|r)\s*:|\bHTS\s+\d{4,10}\s+Country\s+of\s+Origin\b", raw_c):
                    has_multiline_block_cell = True
                cleaned_c = " ".join(raw_c.splitlines()).strip()
                if cleaned_c:
                    non_empty_count += 1
                cells.append(cleaned_c)
            if non_empty_count == 1:
                for c in row:
                    if c is not None and str(c).count("\n") >= 5:
                        has_degenerate_giant_cell = True
                        break
            if non_empty_count >= 2:
                multi_col_rows += 1
            # Pad short rows to table width so pipe delimiters preserve empty trailing cells
            if len(cells) < max_cols:
                cells.extend([""] * (max_cols - len(cells)))
            if any(cells):
                pipe_rows.append(" | ".join(cells))
        if has_multiline_block_cell or has_degenerate_giant_cell or multi_col_rows < 2:
            continue
        if len(pipe_rows) >= 2:
            valid_tables.append((tuple(float(v) for v in tbl.bbox), pipe_rows))

    if not valid_tables:
        return None, None

    # Gather prose words outside all detected table bounding boxes using PyMuPDF
    segments: List[Tuple[float, str]] = []
    for bbox, pipe_rows in valid_tables:
        segments.append((bbox[1], "\n".join(pipe_rows)))

    try:
        words = fitz_page.get_text("words", sort=True) or []
        outside_words = []
        for w in words:
            wx0, wy0, wx1, wy1, wtext = w[0], w[1], w[2], w[3], w[4]
            cx = (wx0 + wx1) / 2.0
            cy = (wy0 + wy1) / 2.0
            inside = any(
                (bx0 - 1.5) <= cx <= (bx1 + 1.5) and (by0 - 1.5) <= cy <= (by1 + 1.5)
                for (bx0, by0, bx1, by1), _ in valid_tables
            )
            if not inside and str(wtext).strip():
                outside_words.append((wy0, wx0, str(wtext)))

        if outside_words:
            outside_words.sort(key=lambda item: (item[0], item[1]))
            line_groups: List[List[Tuple[float, float, str]]] = []
            for item in outside_words:
                if not line_groups or abs(item[0] - line_groups[-1][0][0]) > 4.0:
                    line_groups.append([item])
                else:
                    line_groups[-1].append(item)
            for group in line_groups:
                group.sort(key=lambda item: item[1])
                y_line = group[0][0]
                line_text = " ".join(tok for _, _, tok in group)
                segments.append((y_line, line_text))
    except Exception as exc:
        logger.warning("Failed to extract prose outside PDF tables: %s", exc)
        return None, f"pdfplumber_prose_error: {type(exc).__name__}"

    segments.sort(key=lambda seg: seg[0])
    return "\n".join(text for _, text in segments if text.strip()), None


def _is_legacy_ole2_xls(content_bytes: bytes) -> bool:
    """Return True if bytes begin with the OLE2/BIFF legacy Excel (.xls) magic signature."""
    return bool(content_bytes) and content_bytes[:4] == _OLE2_MAGIC


def _combine_merged_header(parent: str, sub: str) -> str:
    """Combine a 2-row merged parent header with its child sub-header, keeping units trailing."""
    p = parent.strip()
    s = sub.strip()
    if not p:
        return s
    if not s:
        return p
    unit_match = _TRAILING_UNIT_RE.match(p)
    if unit_match:
        base, unit = unit_match.group(1).strip(), unit_match.group(2).strip()
        if base.upper() in {"DIMENSIONS", "DIMENSION", "SIZE", "MEASUREMENT", "MEAS"}:
            return f"{s} {unit}"
        return f"{s} {base} {unit}"
    if p.upper() in {"DIMENSIONS", "DIMENSION", "SIZE", "MEASUREMENT", "MEAS"}:
        return s
    return f"{s} {p}"


def _extract_xlsx_with_metadata(content_bytes: bytes) -> Tuple[str, Dict[str, Any]]:
    """Extract .xlsx text with sheet labels, merged-cell expansion, and 2-row merged headers.

    Rejects legacy binary .xls (OLE2/BIFF) explicitly instead of feeding error text to parsers.
    """
    if _is_legacy_ole2_xls(content_bytes):
        logger.warning("Rejected legacy binary .xls (OLE2/BIFF) upload.")
        return "", {
            "text_source": "none",
            "has_unrecovered_low_text_pages": True,
            "file_format_error": _LEGACY_XLS_ERROR_MSG,
            "warnings": ["unsupported_legacy_xls_format"],
        }

    meta: Dict[str, Any] = {
        "text_source": "spreadsheet",
        "sheets": [],
        "has_unrecovered_low_text_pages": False,
        "warnings": [],
    }
    try:
        import openpyxl
    except Exception as exc:
        logger.warning("openpyxl unavailable: %s", exc)
        meta["text_source"] = "none"
        meta["has_unrecovered_low_text_pages"] = True
        meta["warnings"].append(f"xlsx_openpyxl_unavailable: {type(exc).__name__}")
        return "", meta

    wb = None
    try:
        wb = openpyxl.load_workbook(io.BytesIO(content_bytes), data_only=True)
        parts: List[str] = []
        for sheet_name in wb.sheetnames:
            meta["sheets"].append(sheet_name)
            ws = wb[sheet_name]
            max_r = ws.max_row or 0
            max_c = ws.max_column or 0
            if max_r == 0 or max_c == 0:
                continue

            # Excel dimensions include distant cells with formatting only. Avoid expanding
            # a sparse sheet into a huge rectangle or silently returning a partial document.
            if max_r * max_c > 1_000_000:
                meta["has_unrecovered_low_text_pages"] = True
                meta["warnings"].append("xlsx_grid_too_large")
                return "", meta

            # Materialize raw cell values as strings (0-indexed grid)
            grid: List[List[str]] = [
                [
                    str(v).strip().replace("\n", " ") if v is not None else ""
                    for v in row
                ]
                for row in ws.iter_rows(min_row=1, max_row=max_r, min_col=1, max_col=max_c, values_only=True)
            ]

            # Track horizontal merged ranges (0-indexed rows/cols) for 2-row header combining
            horizontal_merges: List[Tuple[int, int, int]] = []
            banner_rows: Dict[int, str] = {}
            for rng in ws.merged_cells.ranges:
                r0, r1 = rng.min_row - 1, rng.max_row - 1
                c0, c1 = rng.min_col - 1, rng.max_col - 1
                if r0 < 0 or c0 < 0 or r0 >= len(grid) or c0 >= max_c:
                    continue
                val = grid[r0][c0]
                if r0 == r1 and c1 > c0:
                    # Check if this row is a full-width single-value banner/title row
                    non_empty_in_row = [i for i, cell in enumerate(grid[r0]) if cell]
                    if len(non_empty_in_row) == 1 and (c1 - c0 + 1) >= max(3, max_c - 1):
                        if val:
                            banner_rows[r0] = val
                        continue
                    horizontal_merges.append((r0, c0, c1))
                else:
                    # Expand vertical/block merges so data rows keep their shared value
                    for rr in range(r0, min(r1 + 1, len(grid))):
                        for cc in range(c0, min(c1 + 1, max_c)):
                            if not grid[rr][cc]:
                                grid[rr][cc] = val

            # Detect and combine 2-row merged headers (e.g. WEIGHT (KG) over NET | GROSS)
            merges_by_row: Dict[int, List[Tuple[int, int]]] = {}
            for r0, c0, c1 in horizontal_merges:
                merges_by_row.setdefault(r0, []).append((c0, c1))

            consumed_sub_rows: set[int] = set()
            for r0, spans in sorted(merges_by_row.items()):
                sub_r = r0 + 1
                combined_any = False
                if sub_r < len(grid) and sub_r not in banner_rows:
                    sub_row = grid[sub_r]
                    for c0, c1 in spans:
                        parent_val = grid[r0][c0]
                        sub_vals = [sub_row[c] for c in range(c0, min(c1 + 1, max_c))]
                        non_empty_subs = [v for v in sub_vals if v]
                        if parent_val and len(non_empty_subs) >= 2 and all(
                            any(ch.isalpha() for ch in value) for value in non_empty_subs
                        ):
                            for c in range(c0, min(c1 + 1, max_c)):
                                grid[r0][c] = _combine_merged_header(parent_val, sub_row[c])
                            combined_any = True
                        else:
                            for c in range(c0, min(c1 + 1, max_c)):
                                if not grid[r0][c]:
                                    grid[r0][c] = parent_val
                    if combined_any:
                        # Only consume sub-row if non-merged columns in sub_row are blank
                        merged_cols = {
                            c for c0, c1 in spans for c in range(c0, min(c1 + 1, max_c))
                        }
                        if all(
                            not sub_row[c] or sub_row[c] == grid[r0][c]
                            for c in range(max_c) if c not in merged_cols
                        ):
                            consumed_sub_rows.add(sub_r)
                else:
                    for c0, c1 in spans:
                        parent_val = grid[r0][c0]
                        for c in range(c0, min(c1 + 1, max_c)):
                            if not grid[r0][c]:
                                grid[r0][c] = parent_val

            # Strip trailing all-empty columns per sheet
            active_cols = 0
            for r_idx, row in enumerate(grid):
                if r_idx in consumed_sub_rows or r_idx in banner_rows:
                    continue
                for c_idx in range(len(row) - 1, -1, -1):
                    if row[c_idx]:
                        active_cols = max(active_cols, c_idx + 1)
                        break

            sheet_lines: List[str] = []
            for r_idx, row in enumerate(grid):
                if r_idx in consumed_sub_rows:
                    continue
                if r_idx in banner_rows:
                    sheet_lines.append(banner_rows[r_idx])
                    continue
                trimmed = row[:active_cols] if active_cols > 0 else []
                if any(trimmed):
                    sheet_lines.append(" | ".join(trimmed))

            if sheet_lines:
                parts.append(f"[Sheet: {sheet_name}]")
                parts.extend(sheet_lines)

        return "\n".join(parts), meta
    except Exception as exc:
        logger.warning("Excel extraction failed: %s", exc)
        meta["text_source"] = "none"
        meta["has_unrecovered_low_text_pages"] = True
        meta["file_format_error"] = f"Excel extraction failed: {type(exc).__name__}"
        meta["warnings"].append(f"xlsx_extraction_failed: {type(exc).__name__}")
        return "", meta
    finally:
        if wb is not None:
            try:
                wb.close()
            except Exception as close_err:
                logger.debug("openpyxl close note: %s", close_err)


def _group_ocr_boxes_into_lines(ocr_res, y_threshold: float = 15.0) -> List[str]:
    if not ocr_res:
        return []
    items = []
    for box, txt, conf in ocr_res:
        text_clean = str(txt).strip()
        if not text_clean:
            continue
        y_center = sum(pt[1] for pt in box) / 4.0
        x_min = min(pt[0] for pt in box)
        items.append({"y": y_center, "x": x_min, "txt": text_clean})
    if not items:
        return []

    items.sort(key=lambda item: (item["y"], item["x"]))
    lines = []
    current_line = []
    last_y = None

    for item in items:
        if last_y is None or abs(item["y"] - last_y) < y_threshold:
            current_line.append(item)
            if last_y is None:
                last_y = item["y"]
            else:
                last_y = (last_y * (len(current_line) - 1) + item["y"]) / len(current_line)
        else:
            current_line.sort(key=lambda i: i["x"])
            lines.append(" ".join(i["txt"] for i in current_line))
            current_line = [item]
            last_y = item["y"]

    if current_line:
        current_line.sort(key=lambda i: i["x"])
        lines.append(" ".join(i["txt"] for i in current_line))

    return lines


def _ocr_pdf_or_image(
    filename: str,
    content_bytes: bytes,
    two_column_table: bool = False,
    max_pages: Optional[int] = None,
    max_long_edge_px: Optional[int] = None,
) -> str:
    """
    High-accuracy optical character recognition (OCR) for scanned PDFs and images.
    Uses ArabicRapidOCREngine as the primary engine with RTL support and spatial line grouping,
    with fallback to pytesseract.
    """
    lower = filename.lower()
    is_two_col = _is_two_column_doc(filename, two_column_table=two_column_table)
    result_text = ""

    # 1. Primary Engine: Arabic RapidOCR Engine with RTL and spatial line grouping
    try:
        from modules.import_documentation.arabic_ocr_engine import extract_arabic_ocr_text
        ocr_kwargs: Dict[str, Any] = {"two_column_table": is_two_col}
        if max_pages is not None:
            ocr_kwargs["max_pages"] = max_pages
        if max_long_edge_px is not None:
            ocr_kwargs["max_long_edge_px"] = max_long_edge_px
        result_text = extract_arabic_ocr_text(filename, content_bytes, **ocr_kwargs)
    except Exception as e:
        logger.warning(f"Arabic OCR engine failed for '{filename}': {e}")
        result_text = ""

    # 2. Fallback to pytesseract if Arabic OCR produced insufficient output for images
    if len(result_text.strip()) < 15 and lower.endswith((".png", ".jpg", ".jpeg", ".tiff", ".bmp", ".webp")):
        try:
            import pytesseract
            from PIL import Image
            pil_img = Image.open(io.BytesIO(content_bytes))
            tes_text = pytesseract.image_to_string(pil_img, lang="eng+ara")
            if tes_text and len(tes_text.strip()) > len(result_text.strip()):
                result_text = tes_text
        except Exception as te:
            logger.debug(f"Pytesseract fallback note: {te}")

    return result_text


def extract_text_and_boxes_from_uploaded_file(
    filename: str, content_bytes: bytes, two_column_table: bool = False
) -> Tuple[str, dict]:
    """
    Extracts raw text and 2D spatial bounding boxes from uploaded PDF or files.
    Includes automatic OCR fallback for scanned documents and images.
    """
    lower_name = filename.lower()
    text_content = ""
    spatial_boxes: dict = {}

    if lower_name.endswith(".pdf"):
        text_content, spatial_boxes, meta = extract_pdf_with_metadata(
            filename, content_bytes, two_column_table=two_column_table
        )
        spatial_boxes["_extraction_meta"] = meta
        return text_content, spatial_boxes

    if lower_name.endswith(".xlsx") or lower_name.endswith(".xls"):
        text_content, xlsx_meta = _extract_xlsx_with_metadata(content_bytes)
        spatial_boxes["_extraction_meta"] = xlsx_meta
        return text_content, spatial_boxes

    text_content = extract_text_from_uploaded_file(filename, content_bytes)
    is_two_col = _is_two_column_doc(filename, two_column_table=two_column_table)
    if (not text_content or len(text_content.strip()) < 30) and lower_name.endswith(
        (".png", ".jpg", ".jpeg", ".tiff", ".bmp", ".webp")
    ):
        ocr_text = _ocr_pdf_or_image(filename, content_bytes, two_column_table=is_two_col)
        if ocr_text and len(ocr_text.strip()) > len(text_content.strip()):
            text_content = ocr_text

    return text_content, spatial_boxes


def extract_text_from_uploaded_file(filename: str, content_bytes: bytes) -> str:
    """
    Extracts raw text and table structures from uploaded PDF, Word (.docx), Excel (.xlsx), or Text files.
    """
    lower_name = filename.lower()
    text_content = ""

    if lower_name.endswith(".pdf"):
        text_content, _, _ = extract_pdf_with_metadata(filename, content_bytes)

    elif lower_name.endswith((".png", ".jpg", ".jpeg", ".tiff", ".bmp", ".webp")):
        text_content = _ocr_pdf_or_image(filename, content_bytes)

    elif lower_name.endswith(".docx") or lower_name.endswith(".doc"):
        try:
            import docx
            doc = docx.Document(io.BytesIO(content_bytes))
            parts = [p.text for p in doc.paragraphs if p.text]
            for tbl in doc.tables:
                for row in tbl.rows:
                    row_vals = [cell.text.strip().replace("\n", " ") for cell in row.cells]
                    if any(row_vals):
                        parts.append(" | ".join(row_vals))
            text_content = "\n".join(parts)
        except Exception as e:
            text_content = f"Word Document Extraction Note: {str(e)}"

    elif lower_name.endswith(".xlsx") or lower_name.endswith(".xls"):
        text_content, _ = _extract_xlsx_with_metadata(content_bytes)

    else:
        try:
            text_content = content_bytes.decode("utf-8")
        except UnicodeDecodeError:
            text_content = content_bytes.decode("latin-1", errors="ignore")

    return text_content


def parse_draft_bl_raw_text(raw_text: str, spatial_boxes: Optional[dict] = None) -> dict:
    from modules.import_documentation.ai_document_parser import extract_draft_bl_with_ai
    return extract_draft_bl_with_ai(raw_text, spatial_boxes=spatial_boxes)
