"""Excel workbook export helpers for the document validity report."""

from __future__ import annotations

from datetime import date
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from .schemas import DocumentValidityReportResponse

STATUS_LABELS_AR = {
    "VALID": "ساري",
    "EXPIRING_SOON": "قارب على الانتهاء",
    "EXPIRED": "منتهي الصلاحية",
    "MISSING_DATE": "تاريخ مفقود",
}

DOC_TYPE_LABELS_AR = {
    "COO": "شهادة منشأ",
    "INSURANCE": "تأمين البضائع",
    "INSPECTION": "شهادة فحص ومطابقة",
}


def _sanitize_excel_cell(value: Any) -> Any:
    if isinstance(value, str) and value and value[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def build_document_validity_workbook(
    report: DocumentValidityReportResponse,
    *,
    report_date: date,
) -> Workbook:
    """Build the RTL Excel workbook for a document validity report."""
    wb = Workbook()
    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")
    center = Alignment(horizontal="center", vertical="center")
    right = Alignment(horizontal="right", vertical="center", wrap_text=True)

    # Summary Sheet
    ws_summary = wb.active
    ws_summary.title = "الملخص"
    ws_summary.sheet_view.rightToLeft = True
    ws_summary.append(["المؤشر", "القيمة"])
    for cell in ws_summary[1]:
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = center

    summary_rows = [
        ("تاريخ التقرير", report_date.isoformat()),
        ("إجمالي المستندات", report.summary.total),
        ("ساري", report.summary.valid),
        ("قارب على الانتهاء", report.summary.expiring_soon),
        ("منتهي الصلاحية", report.summary.expired),
        ("تاريخ مفقود", report.summary.missing_date),
        ("فحص قديم بدون طلب (غير محدد)", report.summary.unspecified_legacy_inspection),
    ]
    for label, value in summary_rows:
        ws_summary.append([label, value])
        ws_summary.cell(row=ws_summary.max_row, column=1).alignment = right
        ws_summary.cell(row=ws_summary.max_row, column=2).alignment = center

    ws_summary.column_dimensions["A"].width = 34
    ws_summary.column_dimensions["B"].width = 20

    # Details Sheet
    ws_details = wb.create_sheet(title="تقرير الصلاحية")
    ws_details.sheet_view.rightToLeft = True
    headers = [
        "كود ملف الاستيراد",
        "نوع المستند",
        "رقم المستند",
        "المرحلة",
        "تاريخ المرجع",
        "تاريخ الانتهاء",
        "الأيام المتبقية",
        "حالة الصلاحية",
        "كود طلب الفحص",
        "التنبيهات",
    ]
    ws_details.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws_details.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = center

    for item in report.items:
        ws_details.append(
            [
                _sanitize_excel_cell(item.import_file_code or ""),
                DOC_TYPE_LABELS_AR.get(item.document_type, item.document_type),
                _sanitize_excel_cell(item.document_number or ""),
                _sanitize_excel_cell(item.stage_code or ""),
                item.reference_date.isoformat() if item.reference_date else "",
                item.expiry_date.isoformat() if item.expiry_date else "",
                item.days_remaining if item.days_remaining is not None else "",
                STATUS_LABELS_AR.get(item.validity_status, item.validity_status),
                _sanitize_excel_cell(item.originating_request_code or ""),
                _sanitize_excel_cell(" | ".join(item.warnings)),
            ]
        )

    widths = [20, 18, 22, 16, 15, 15, 14, 18, 18, 48]
    for idx, width in enumerate(widths, start=1):
        ws_details.column_dimensions[get_column_letter(idx)].width = width

    return wb
