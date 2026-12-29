"""RTL Excel (.xlsx) export helper for the Shipment Lifecycle Audit Timeline (D12)."""

from __future__ import annotations

from datetime import date, datetime
from io import BytesIO
from typing import Any, Optional

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from modules.common.excel_safe import escape_excel_cell, write_excel_cell_safe

from .schemas import ShipmentAuditTimelineResponse


def _parse_iso_date_or_none(value: Optional[str]) -> Optional[date]:
    if not value:
        return None
    text_val = str(value).strip()[:10]
    try:
        return date.fromisoformat(text_val)
    except ValueError:
        return None


def _parse_iso_datetime_or_str(value: Any) -> Any:
    if isinstance(value, (date, datetime)):
        return value.replace(tzinfo=None) if isinstance(value, datetime) and value.tzinfo else value
    if not value:
        return None
    raw = str(value).strip()
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return dt.replace(tzinfo=None) if dt.tzinfo else dt
    except ValueError:
        return _parse_iso_date_or_none(raw) or raw


def build_shipment_timeline_workbook(timeline: ShipmentAuditTimelineResponse) -> Workbook:
    """Build an RTL XLSX workbook containing summary, milestones, tracking pulse, and audit revisions."""
    wb = Workbook()
    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")
    center = Alignment(horizontal="center", vertical="center")
    right = Alignment(horizontal="right", vertical="center", wrap_text=True)

    # Sheet 1: Summary
    ws_summary = wb.active
    ws_summary.title = "الملخص"
    ws_summary.sheet_view.rightToLeft = True
    summary_headers = ["البيان", "القيمة"]
    for col_idx, text_val in enumerate(summary_headers, start=1):
        c = ws_summary.cell(row=1, column=col_idx, value=text_val)
        c.fill = header_fill
        c.font = header_font
        c.alignment = center

    summary_rows = [
        ("كود الملف", timeline.import_file_code),
        ("الرقم المخصص للملف", timeline.custom_file_number or ""),
        ("الشركة المستوردة", timeline.company_name),
        ("المورد", timeline.supplier_name),
        ("الخط الملاحي", timeline.shipping_line_name or ""),
        ("رقم البوليصة / الحجز", timeline.bill_of_lading_no or ""),
        ("ميناء الشحن (POL)", timeline.port_of_loading or ""),
        ("ميناء الوصول (POD)", timeline.port_of_discharge or ""),
        ("الحاويات", timeline.containers_summary or ""),
        ("الحالة", timeline.status),
        ("أيام السماح - أرضيات الميناء", timeline.financial_radar.port_storage_free_days),
        ("بداية أرضيات الميناء", _parse_iso_date_or_none(timeline.financial_radar.port_storage_start_date)),
        ("أيام السماح - غرامات الخط", timeline.financial_radar.demurrage_free_days),
        ("بداية غرامات الخط", _parse_iso_date_or_none(timeline.financial_radar.demurrage_start_date)),
        ("تاريخ الوصول المتوقع للمخزن", _parse_iso_date_or_none(timeline.financial_radar.expected_warehouse_delivery_date)),
        ("تاريخ الوصول الفعلي للمخزن", _parse_iso_date_or_none(timeline.financial_radar.actual_warehouse_delivery_date)),
        ("توجيهات الاجتماع", timeline.meeting_directives or ""),
    ]
    for r_idx, (label, val) in enumerate(summary_rows, start=2):
        c_label = write_excel_cell_safe(ws_summary, r_idx, 1, label)
        c_label.alignment = right
        c_val = write_excel_cell_safe(ws_summary, r_idx, 2, val)
        if isinstance(val, date):
            c_val.number_format = "yyyy-mm-dd"
        c_val.alignment = center if isinstance(val, (int, float, date)) else right

    ws_summary.column_dimensions["A"].width = 34
    ws_summary.column_dimensions["B"].width = 40

    # Sheet 2: Milestones (36+ events)
    ws_miles = wb.create_sheet(title="خط السير")
    ws_miles.sheet_view.rightToLeft = True
    mile_headers = [
        "تسلسل",
        "الكود",
        "الحدث (عربي)",
        "الحدث (إنجليزي)",
        "المرحلة",
        "التاريخ المخطط / المتوقع",
        "التاريخ الفعلي",
        "الانحراف (أيام)",
        "الحالة",
        "الملاحظات",
    ]
    for col_idx, text_val in enumerate(mile_headers, start=1):
        c = ws_miles.cell(row=1, column=col_idx, value=text_val)
        c.fill = header_fill
        c.font = header_font
        c.alignment = center

    for r_idx, m in enumerate(timeline.milestones, start=2):
        planned_dt = _parse_iso_date_or_none(m.planned_date)
        actual_dt = _parse_iso_date_or_none(m.actual_date)
        write_excel_cell_safe(ws_miles, r_idx, 1, int(m.seq))
        write_excel_cell_safe(ws_miles, r_idx, 2, m.code)
        write_excel_cell_safe(ws_miles, r_idx, 3, m.name_ar)
        write_excel_cell_safe(ws_miles, r_idx, 4, m.name_en)
        write_excel_cell_safe(ws_miles, r_idx, 5, int(m.phase_number))
        c_plan = write_excel_cell_safe(ws_miles, r_idx, 6, planned_dt if planned_dt else (m.planned_date or ""))
        if planned_dt:
            c_plan.number_format = "yyyy-mm-dd"
        c_act = write_excel_cell_safe(ws_miles, r_idx, 7, actual_dt if actual_dt else (m.actual_date or ""))
        if actual_dt:
            c_act.number_format = "yyyy-mm-dd"
        write_excel_cell_safe(ws_miles, r_idx, 8, int(m.variance_days))
        write_excel_cell_safe(ws_miles, r_idx, 9, m.status)
        write_excel_cell_safe(ws_miles, r_idx, 10, m.notes or "")

    for idx, width in enumerate([8, 22, 36, 36, 10, 18, 16, 14, 15, 42], start=1):
        ws_miles.column_dimensions[get_column_letter(idx)].width = width

    # Sheet 3: Vessel Tracking Pulse
    ws_pulse = wb.create_sheet(title="تتبع الباخرة")
    ws_pulse.sheet_view.rightToLeft = True
    pulse_headers = ["تسلسل", "تاريخ التتبع", "موقع الباخرة", "الوصول المتوقع ETA", "أيام التأخير", "مؤكد ATA", "ملاحظات"]
    for col_idx, text_val in enumerate(pulse_headers, start=1):
        c = ws_pulse.cell(row=1, column=col_idx, value=text_val)
        c.fill = header_fill
        c.font = header_font
        c.alignment = center

    for r_idx, p in enumerate(timeline.vessel_tracking_pulse, start=2):
        c_eta = _parse_iso_date_or_none(p.current_eta)
        write_excel_cell_safe(ws_pulse, r_idx, 1, int(p.update_seq))
        write_excel_cell_safe(ws_pulse, r_idx, 2, _parse_iso_datetime_or_str(p.tracking_date))
        write_excel_cell_safe(ws_pulse, r_idx, 3, p.vessel_location or "")
        eta_cell = write_excel_cell_safe(ws_pulse, r_idx, 4, c_eta if c_eta else (p.current_eta or ""))
        if c_eta:
            eta_cell.number_format = "yyyy-mm-dd"
        write_excel_cell_safe(ws_pulse, r_idx, 5, int(p.delay_days))
        write_excel_cell_safe(ws_pulse, r_idx, 6, "نعم" if p.is_ata_confirmed else "لا")
        write_excel_cell_safe(ws_pulse, r_idx, 7, p.remarks or "")

    for idx, width in enumerate([8, 20, 28, 18, 14, 12, 42], start=1):
        ws_pulse.column_dimensions[get_column_letter(idx)].width = width

    # Sheet 4: Audit Revisions (append-only trail)
    ws_rev = wb.create_sheet(title="سجل التعديلات")
    ws_rev.sheet_view.rightToLeft = True
    rev_headers = [
        "رقم السجل",
        "الوقت",
        "الكيان",
        "الإجراء",
        "اسم الحقل",
        "القيمة القديمة",
        "القيمة الجديدة",
        "المستخدم",
        "كود السبب",
        "ملاحظة السبب",
        "ملخص التغيير",
    ]
    for col_idx, text_val in enumerate(rev_headers, start=1):
        c = ws_rev.cell(row=1, column=col_idx, value=text_val)
        c.fill = header_fill
        c.font = header_font
        c.alignment = center

    for r_idx, rev in enumerate(timeline.audit_revisions, start=2):
        dt_val = _parse_iso_datetime_or_str(rev.performed_at)
        write_excel_cell_safe(ws_rev, r_idx, 1, int(rev.log_id))
        c_dt = write_excel_cell_safe(ws_rev, r_idx, 2, dt_val)
        if isinstance(dt_val, datetime):
            c_dt.number_format = "yyyy-mm-dd hh:mm"
        write_excel_cell_safe(ws_rev, r_idx, 3, rev.entity_type)
        write_excel_cell_safe(ws_rev, r_idx, 4, rev.action)
        write_excel_cell_safe(ws_rev, r_idx, 5, rev.field_name or "")
        write_excel_cell_safe(ws_rev, r_idx, 6, rev.old_values or "")
        write_excel_cell_safe(ws_rev, r_idx, 7, rev.new_values or "")
        write_excel_cell_safe(ws_rev, r_idx, 8, rev.performed_by or "")
        write_excel_cell_safe(ws_rev, r_idx, 9, rev.reason_code or "")
        write_excel_cell_safe(ws_rev, r_idx, 10, rev.reason_note or "")
        write_excel_cell_safe(ws_rev, r_idx, 11, rev.changes_summary or "")

    for idx, width in enumerate([10, 20, 20, 14, 18, 28, 28, 16, 20, 32, 42], start=1):
        ws_rev.column_dimensions[get_column_letter(idx)].width = width

    return wb


def export_shipment_timeline_xlsx_bytes(timeline: ShipmentAuditTimelineResponse) -> bytes:
    """Serialize the shipment audit timeline workbook into raw XLSX bytes."""
    wb = build_shipment_timeline_workbook(timeline)
    buffer = BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def safe_export_filename(import_file_code: str) -> str:
    safe_code = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in str(escape_excel_cell(import_file_code) or "shipment"))
    return f"shipment_timeline_{safe_code}.xlsx"
