"""Dedicated XLSX export and import parser helpers for Batch 1 optional EGS tool (PR-1E).

Strictly uses exact 10 owner-specified headers and sanitizes string cells against Excel
formula injection. Re-import validation strictly checks magic bytes, file size, zip bomb
ceiling, and required headers before parsing.
"""

from __future__ import annotations

import io
import zipfile
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from modules.document_validity.report_export_service import _sanitize_excel_cell

from .validators import (
    EGS_MAX_UNCOMPRESSED_BYTES,
    EGS_MAX_UPLOAD_BYTES,
    EGS_XLSX_HEADERS,
    EGS_XLSX_MAGIC,
    egs_error,
    has_arabic_chars,
)

HEADER_TO_FIELD: Dict[str, str] = {
    "CodeType": "code_type",
    "ItemCode": "item_code",
    "CodeName": "code_name",
    "CodeName2Ar": "code_name_2_ar",
    "Description": "description",
    "DescriptionAr": "description_ar",
    "ActiveFrom": "active_from",
    "ActiveTo": "active_to",
    "GPCItemLinked": "gpc_item_linked",
    "EGSRelatedCode": "egs_related_code",
}


def _format_date(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


def build_egs_workbook(rows: List[Dict[str, Any]]) -> Workbook:
    """Build an .xlsx workbook with the exact 10 EGS headers and formula-injection guards."""
    wb = Workbook()
    ws = wb.active
    ws.title = "EGS Codes"

    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")
    center = Alignment(horizontal="center", vertical="center")

    ws.append(list(EGS_XLSX_HEADERS))
    for col_idx in range(1, len(EGS_XLSX_HEADERS) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = center

    for row in rows:
        ws.append(
            [
                _sanitize_excel_cell(row.get("code_type") or ""),
                _sanitize_excel_cell(row.get("effective_item_code") or ""),
                _sanitize_excel_cell(row.get("code_name") or ""),
                _sanitize_excel_cell(row.get("code_name_2_ar") or ""),
                _sanitize_excel_cell(row.get("description") or ""),
                _sanitize_excel_cell(row.get("description_ar") or ""),
                _format_date(row.get("active_from")),
                _format_date(row.get("active_to")),
                _sanitize_excel_cell(row.get("gpc_item_linked") or ""),
                _sanitize_excel_cell(row.get("egs_related_code") or ""),
            ]
        )

    widths = [12, 42, 28, 28, 36, 36, 14, 14, 18, 22]
    for idx, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(idx)].width = width

    return wb


def workbook_to_bytes(wb: Workbook) -> bytes:
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def validate_xlsx_upload(data: bytes, filename: Optional[str] = None) -> None:
    """Validate uploaded bytes are a genuine, bounded .xlsx workbook."""
    if len(data) > EGS_MAX_UPLOAD_BYTES:
        raise egs_error(413, "EGS_UPLOAD_TOO_LARGE")

    if filename is not None and filename.strip():
        if not filename.strip().lower().endswith(".xlsx"):
            raise egs_error(422, "EGS_UPLOAD_INVALID_XLSX")

    if not data or not data.startswith(EGS_XLSX_MAGIC):
        raise egs_error(422, "EGS_UPLOAD_INVALID_XLSX")

    try:
        with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
            names = zf.namelist()
            if "xl/workbook.xml" not in names:
                raise egs_error(422, "EGS_UPLOAD_INVALID_XLSX")
            total_uncompressed = sum(info.file_size for info in zf.infolist())
            if total_uncompressed > EGS_MAX_UNCOMPRESSED_BYTES:
                raise egs_error(413, "EGS_UPLOAD_TOO_LARGE")
    except zipfile.BadZipFile as exc:
        raise egs_error(422, "EGS_UPLOAD_INVALID_XLSX") from exc


def _parse_optional_date(raw: Any, field_name: str, warnings: List[Dict[str, Any]]) -> Optional[date]:
    if raw is None or raw == "":
        return None
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    text = str(raw).strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        warnings.append({"code": "INVALID_DATE_FORMAT", "field": field_name, "value": text})
        return None


def _parse_optional_text(raw: Any) -> Optional[str]:
    if raw is None:
        return None
    text = str(raw)
    if not text.strip():
        return None
    return text


def parse_egs_xlsx(data: bytes, filename: Optional[str] = None) -> List[Dict[str, Any]]:
    """Parse broker-returned .xlsx workbook rows into structured dicts."""
    validate_xlsx_upload(data, filename=filename)

    try:
        wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    except Exception as exc:
        raise egs_error(422, "EGS_UPLOAD_INVALID_XLSX") from exc

    try:
        ws = wb.active
        row_iter = ws.iter_rows(values_only=True)
        header_row = next(row_iter, None)
        if header_row is None:
            raise egs_error(422, "EGS_UPLOAD_INVALID_HEADERS", params={"missing_headers": ", ".join(EGS_XLSX_HEADERS)})

        header_index: Dict[str, int] = {}
        for idx, val in enumerate(header_row):
            if val is not None:
                name = str(val).strip()
                if name and name not in header_index:
                    header_index[name] = idx

        missing_headers = [h for h in EGS_XLSX_HEADERS if h not in header_index]
        if missing_headers:
            raise egs_error(
                422,
                "EGS_UPLOAD_INVALID_HEADERS",
                params={"missing_headers": ", ".join(missing_headers)},
            )

        parsed_rows: List[Dict[str, Any]] = []
        for row_number, raw_row in enumerate(row_iter, start=2):
            if raw_row is None:
                continue
            values_by_header: Dict[str, Any] = {}
            has_any_value = False
            for h in EGS_XLSX_HEADERS:
                col_idx = header_index[h]
                val = raw_row[col_idx] if col_idx < len(raw_row) else None
                if val is not None and str(val).strip() != "":
                    has_any_value = True
                values_by_header[h] = val
            if not has_any_value:
                continue

            row_warnings: List[Dict[str, Any]] = []
            parsed: Dict[str, Any] = {
                "row_number": row_number,
                "code_type": _parse_optional_text(values_by_header["CodeType"]),
                "item_code": _parse_optional_text(values_by_header["ItemCode"]),
                "code_name": _parse_optional_text(values_by_header["CodeName"]),
                "code_name_2_ar": _parse_optional_text(values_by_header["CodeName2Ar"]),
                "description": _parse_optional_text(values_by_header["Description"]),
                "description_ar": _parse_optional_text(values_by_header["DescriptionAr"]),
                "active_from": _parse_optional_date(values_by_header["ActiveFrom"], "active_from", row_warnings),
                "active_to": _parse_optional_date(values_by_header["ActiveTo"], "active_to", row_warnings),
                "gpc_item_linked": _parse_optional_text(values_by_header["GPCItemLinked"]),
                "egs_related_code": _parse_optional_text(values_by_header["EGSRelatedCode"]),
                "warnings": row_warnings,
            }

            for ar_field in ("code_name_2_ar", "description_ar"):
                val = parsed.get(ar_field)
                if val and not has_arabic_chars(val):
                    row_warnings.append(
                        {"code": "ARABIC_FIELD_MISSING_ARABIC_CHARS", "field": ar_field}
                    )

            parsed_rows.append(parsed)

        return parsed_rows
    finally:
        wb.close()


def extract_item_code_suffix(egs_item_code: Optional[str]) -> Optional[str]:
    """Extract the trailing `{item_code}` portion from `EG-{tax_no}-{country}*{reg_type}*{exporter_reg}_{item_code}`."""
    if not egs_item_code or not egs_item_code.startswith("EG-") or "_" not in egs_item_code:
        return None
    if egs_item_code.count("*") >= 2:
        tail = egs_item_code.split("*", 2)[2]
        if "_" in tail:
            return tail.split("_", 1)[1] or None
        return None
    return egs_item_code.rsplit("_", 1)[1] or None


def compute_row_diffs(existing_snapshot: Dict[str, Any], incoming_row: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """Compute field-level diffs between an existing mapping and an imported XLSX row."""
    diffs: Dict[str, Dict[str, Any]] = {}

    incoming_item_code = incoming_row.get("item_code")
    if incoming_item_code is not None and incoming_item_code != existing_snapshot.get("final_egs_code"):
        diffs["final_egs_code"] = {
            "old": existing_snapshot.get("final_egs_code"),
            "new": incoming_item_code,
        }

    for field in HEADER_TO_FIELD.values():
        inc_val = incoming_row.get(field)
        if inc_val is None:
            continue
        old_val = existing_snapshot.get(field)
        inc_cmp = _format_date(inc_val) if isinstance(inc_val, (date, datetime)) else inc_val
        old_cmp = _format_date(old_val) if isinstance(old_val, (date, datetime)) else old_val
        if inc_cmp != old_cmp:
            diffs[field] = {"old": old_cmp, "new": inc_cmp}

    return diffs


def match_incoming_row(
    incoming_item_code: Optional[str],
    candidates: List[Any],
) -> Tuple[str, Optional[Any]]:
    """Match an imported XLSX `ItemCode` to active mapping candidates without ambiguous guessing."""
    if not incoming_item_code or not candidates:
        return "UNMATCHED", None

    # 1. Exact match on final_egs_code
    exact_final = [c for c in candidates if c.final_egs_code == incoming_item_code]
    if len(exact_final) == 1:
        return "MATCHED", exact_final[0]
    if len(exact_final) > 1:
        return "AMBIGUOUS", None

    # 2. Exact match on generated_egs_code
    exact_gen = [c for c in candidates if c.generated_egs_code == incoming_item_code]
    if len(exact_gen) == 1:
        return "MATCHED", exact_gen[0]
    if len(exact_gen) > 1:
        return "AMBIGUOUS", None

    # 3. Exact match on raw supplier_item_code
    exact_raw = [c for c in candidates if c.supplier_item_code == incoming_item_code]
    if len(exact_raw) == 1:
        return "MATCHED", exact_raw[0]
    if len(exact_raw) > 1:
        return "AMBIGUOUS", None

    # 4. Exact match on item_code column
    exact_ic = [c for c in candidates if c.item_code == incoming_item_code]
    if len(exact_ic) == 1:
        return "MATCHED", exact_ic[0]
    if len(exact_ic) > 1:
        return "AMBIGUOUS", None

    # 5. Template suffix match (`EG-..._{supplier_item_code}`)
    suffix = extract_item_code_suffix(incoming_item_code)
    if suffix:
        suffix_hits = [c for c in candidates if c.supplier_item_code == suffix]
        if len(suffix_hits) == 1:
            return "MATCHED", suffix_hits[0]
        if len(suffix_hits) > 1:
            return "AMBIGUOUS", None

    return "UNMATCHED", None
