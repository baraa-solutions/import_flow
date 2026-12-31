"""Comprehensive regression tests for READERS-FIX (Commercial Invoice & Packing List readers).

All fixtures are 100% synthetic in-memory PDFs, Excel workbooks, or text blocks.
Covers CI-1..CI-7, PL-1..PL-4, PL-6, pdfplumber bordered tables, merged XLSX headers,
legacy OLE2 .xls rejection, and arithmetic sanity checks.
"""
from __future__ import annotations

import builtins
import io

import fitz
import openpyxl
import pytest

from modules.import_documentation import document_upload_ocr_service as ocr_service
from modules.import_documentation.ai_commercial_doc_parser import (
    extract_commercial_invoice_data,
    extract_packing_list_data,
)
from modules.import_documentation.document_tables import read_document_tables
from modules.smart_document_upload.extractors.purchase_order import PurchaseOrderExtractor
from modules.smart_document_upload.service import (
    extract_commercial_invoice_service,
    extract_packing_list_service,
)


def _make_positioned_pdf(rows: list[tuple[float, float, str]]) -> bytes:
    doc = fitz.open()
    try:
        page = doc.new_page(width=595, height=842)
        for x, y, text in rows:
            page.insert_text((x, y), text, fontsize=9, fontname="helv")
        return doc.tobytes()
    finally:
        doc.close()


def _make_bordered_table_pdf(
    header_lines: list[tuple[float, float, str]],
    table_rows: list[list[str]],
    col_widths: list[float],
    start_x: float = 40.0,
    start_y: float = 160.0,
    row_h: float = 22.0,
) -> bytes:
    """Draw a real ruled/bordered grid table PDF that pdfplumber.find_tables() extracts."""
    doc = fitz.open()
    try:
        page = doc.new_page(width=595, height=842)
        for x, y, text in header_lines:
            page.insert_text((x, y), text, fontsize=9, fontname="helv")

        total_w = sum(col_widths)
        total_h = row_h * len(table_rows)
        shape = page.new_shape()
        # Horizontal grid lines
        for r_idx in range(len(table_rows) + 1):
            y = start_y + r_idx * row_h
            shape.draw_line(fitz.Point(start_x, y), fitz.Point(start_x + total_w, y))
        # Vertical grid lines
        cx = start_x
        shape.draw_line(fitz.Point(cx, start_y), fitz.Point(cx, start_y + total_h))
        for w in col_widths:
            cx += w
            shape.draw_line(fitz.Point(cx, start_y), fitz.Point(cx, start_y + total_h))
        shape.finish(color=(0, 0, 0), width=0.7)
        shape.commit()

        for r_idx, row in enumerate(table_rows):
            cx = start_x
            ty = start_y + r_idx * row_h + 14.0
            for cell, w in zip(row, col_widths):
                if cell:
                    page.insert_text((cx + 4.0, ty), cell, fontsize=8, fontname="helv")
                cx += w

        return doc.tobytes()
    finally:
        doc.close()


# ─── CI-1: Hardened item_row_re fallback, bounded walk, arithmetic sanity ────


def test_ci1_fallback_rejects_phone_date_freight_insurance_bank_and_date_as_code():
    raw = """SHANGHAI INDUSTRIAL MACHINERY CO., LTD.
Address: Bldg 12 Room 408 200120 Shanghai China
Phone: 0086 21 55667788
COMMERCIAL INVOICE
Invoice No: SH-2026-0042 Date: 2026 12 18
MOD-101 Precision Gear Pump 84136000 10 PCS 250.00 2,500.00
MOD-202 Hydraulic Relief Valve 84812000 25 PCS 48.00 1,200.00
Subtotal 3,700.00
Ocean Freight Charge 1 500 500.00
Insurance Premium 1 100 100.00
TOTAL: USD 4,300.00
Bank Routing: 301 2900 123456
"""
    parsed = extract_commercial_invoice_data(raw)
    codes = [it["item_code"] for it in parsed["items"]]
    assert codes == ["MOD-101", "MOD-202"]
    assert parsed["invoice_number"] == "SH-2026-0042"
    # Descriptions must not scoop headers/previous rows
    assert "Phone" not in parsed["items"][0]["description"]
    assert "MOD-101" not in parsed["items"][1]["description"]
    assert "Subtotal" not in " ".join(it["description"] for it in parsed["items"])


def test_ci1_date_never_becomes_item_code_and_mismatch_flags_review():
    raw = """SUPPLIER: GLOBAL TECH GMBH
TEL: +49 30 123456
DATE: 2026-12-10
COMMERCIAL INVOICE
P1000 Motor Assembly 4 PCS 1000.00 4000.00
"""
    parsed = extract_commercial_invoice_data(raw)
    assert len(parsed["items"]) == 1
    assert parsed["items"][0]["item_code"] != "20261210"
    assert "TEL:" not in parsed["items"][0]["description"]
    assert "DATE:" not in parsed["items"][0]["description"]

    # Explicit arithmetic mismatch with UOM must flag requires_review=True
    bad_raw = """COMMERCIAL INVOICE
Invoice No: INV-BAD-1
Currency: USD
ABC-99 Industrial Valve 4 PCS 100.00 999.00
"""
    bad = extract_commercial_invoice_data(bad_raw)
    assert bad.get("requires_review") is True
    assert any(w.get("code") == "LINE_ARITHMETIC_MISMATCH" for w in bad.get("extraction_warnings", []))


# ─── CI-2 & CI-3: Dynamic _SIMPLE_HEADER & expanded aliases ─────────────────


def test_ci2_space_separated_total_amount_and_description_of_goods():
    text = """SHENZHEN CO LTD
Invoice No: INV-999
Currency: USD
Item Code Description of Goods Quantity Unit Price Total Amount
SKU100 Panel Light 500 12.50 6250.00
SKU200 Driver Unit 500 3.20 1600.00
"""
    tables = read_document_tables(text)
    assert not tables.warnings
    assert tables.kinds == {"invoice"}
    assert len(tables.invoice) == 2
    assert tables.invoice[0]["total_price"] == 6250.0
    assert tables.invoice[1]["total_price"] == 1600.0


def test_ci3_aliases_uprice_extprice_artno_pos_model_price_ext():
    text = """Exporter: ACME GLOBAL TRADING LTD.
Invoice No: INV-7788
Currency: USD
Item Code | Description | Qty | Unit | U/Price | Ext. Price
ACM-01 | Industrial Bearing | 100 | PCS | 15.00 | 1500.00
ACM-02 | Rubber Seal | 200 | PCS | 2.50 | 500.00
TOTAL | | | | | 2000.00
"""
    res = extract_commercial_invoice_service(filename="acme.txt", raw_text=text)
    assert res["items_count"] == 2
    assert res["items"][0]["unit_price"] == 15.0
    assert res["items"][0]["total_price"] == 1500.0
    assert res["extracted_fields"]["invoice_value"] == 2000.0

    # Space-separated Model / Price(USD) / Ext(USD) header
    text2 = """Model Description HS Qty UOM Price(USD) Ext(USD)
MOD-101 Precision Gear Pump 84136000 10 PCS 250.00 2,500.00
MOD-202 Hydraulic Relief Valve 84812000 25 PCS 48.00 1,200.00
"""
    t2 = read_document_tables(text2)
    assert t2.kinds == {"invoice"}
    assert not t2.warnings
    assert [r["item_code"] for r in t2.invoice] == ["MOD-101", "MOD-202"]
    assert [r["total_price"] for r in t2.invoice] == [2500.0, 1200.0]


# ─── CI-4: Integer-thousands arithmetic disambiguation ──────────────────────


def test_ci4_integer_thousands_resolved_by_arithmetic():
    text = """Exporter: ANADOLU MAKINA LTD.
Invoice No: TR-2026-551
Date: 12/12/2026
Currency: USD
Item Code | Description | Qty | Unit Price | Amount | Extra Notes
TR-100 | Steel Flange DN50 | 2,000 | 12 | 24,000 | Made in Turkey
TR-200 | Gasket Ring | 1,000 | 2 | 2,000 | Made in Turkey
Grand Total | | | | 26,000 |
"""
    res = extract_commercial_invoice_service(filename="tr.txt", raw_text=text)
    assert [i["quantity"] for i in res["items"]] == [2000.0, 1000.0]
    assert [i["total_price"] for i in res["items"]] == [24000.0, 2000.0]
    assert res["extracted_fields"]["invoice_value"] == 26000.0
    assert any(w.get("code") == "NUMBER_FORMAT_INFERRED" for w in res["extraction_warnings"])

    # Without total_price column, ambiguous token MUST remain None (no guessing)
    no_total = "SKU|Qty|Price\nC-03|2,000|8"
    res_no_total = extract_commercial_invoice_service(raw_text=no_total)
    assert res_no_total["items"][0]["quantity"] is None
    assert res_no_total["requires_review"] is True


# ─── CI-5, CI-6, CI-7: Invoice no, currency symbols, TOTAL rows ─────────────


def test_ci5_ci7_positioned_pdf_invoice_no_and_total_rows():
    cn_pdf = _make_positioned_pdf([
        (40, 50, "SHENZHEN BRIGHT LED LIGHTING CO., LTD."),
        (40, 90, "COMMERCIAL INVOICE"),
        (40, 110, "Invoice No: INV-2026-0891"), (350, 110, "Date: 15/12/2026"),
        (40, 160, "Currency: USD"),
        (40, 210, "No."), (70, 210, "Item Code"), (150, 210, "Description of Goods"),
        (330, 210, "Quantity"), (385, 210, "Unit"), (425, 210, "Unit Price"), (500, 210, "Total Amount"),
        (40, 232, "1"), (70, 232, "LED-60W"), (150, 232, "LED Panel Light 60W"),
        (330, 232, "500"), (385, 232, "PCS"), (425, 232, "12.50"), (500, 232, "6,250.00"),
        (40, 250, "2"), (70, 250, "DRV-60W"), (150, 250, "LED Driver 60W"),
        (330, 250, "500"), (385, 250, "PCS"), (425, 250, "3.20"), (500, 250, "1,600.00"),
        (330, 300, "Subtotal"), (500, 300, "7,850.00"),
        (330, 316, "Ocean Freight"), (425, 316, "1"), (500, 316, "1,200.00"),
        (330, 350, "TOTAL AMOUNT USD"), (500, 350, "9,050.00"),
    ])
    res = extract_commercial_invoice_service(filename="cn.pdf", content_bytes=cn_pdf)
    ef = res["extracted_fields"]
    assert ef["invoice_number"] == "INV-2026-0891"
    assert ef["invoice_value"] == 9050.0
    assert res["items_count"] == 2
    assert [i["total_price"] for i in res["items"]] == [6250.0, 1600.0]

    # EU invoice with Pos. / Art. No. / EU decimals
    eu_pdf = _make_positioned_pdf([
        (40, 50, "EUROMECCANICA S.p.A."),
        (40, 75, "COMMERCIAL INVOICE"),
        (40, 95, "Invoice No: V26/00145"), (350, 95, "Date: 10/12/2026"),
        (40, 110, "Currency: EUR"),
        (40, 150, "Pos."), (75, 150, "Art. No."), (150, 150, "Description"),
        (310, 150, "Q.ty"), (355, 150, "U.M."), (400, 150, "Unit Price"), (480, 150, "Amount"),
        (40, 172, "10"), (75, 172, "EM-4001"), (150, 172, "Hydraulic Pump A4"),
        (310, 172, "2"), (355, 172, "NR"), (400, 172, "1.250,00"), (480, 172, "2.500,00"),
        (40, 190, "20"), (75, 190, "EM-4002"), (150, 190, "Control Valve B2"),
        (310, 190, "5"), (355, 190, "NR"), (400, 190, "340,50"), (480, 190, "1.702,50"),
        (310, 220, "Total EUR"), (480, 220, "4.202,50"),
    ])
    res_eu = extract_commercial_invoice_service(filename="eu.pdf", content_bytes=eu_pdf)
    ef_eu = res_eu["extracted_fields"]
    assert ef_eu["invoice_number"] == "V26/00145"
    assert ef_eu["invoice_value"] == 4202.5
    assert [i["item_code"] for i in res_eu["items"]] == ["EM-4001", "EM-4002"]


@pytest.mark.parametrize("symbol,expected", [("$", "USD"), ("€", "EUR"), ("£", "GBP")])
def test_ci6_currency_symbols_detected_with_tables(symbol, expected):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Item Code", "Description", "Qty", "Unit Price", "Amount", None])
    ws.append(["SKU-1", "Widget A", 10, f"{symbol} 25.00", f"{symbol} 250.00", None])
    ws.append(["TOTAL", "", "", "", f"{symbol} 250.00", None])
    buf = io.BytesIO()
    wb.save(buf)
    res = extract_commercial_invoice_service(filename="sym.xlsx", content_bytes=buf.getvalue())
    assert res["extracted_fields"]["currency"] == expected
    assert res["extracted_fields"]["invoice_value"] == 250.0


def test_ci6_multiple_currency_symbols_still_warns_and_clears():
    text = "Item Code | Qty | Unit Price | Amount\nA-1 | 1 | $ 10.00 | € 10.00"
    res = extract_commercial_invoice_service(raw_text=text)
    assert res["extracted_fields"]["currency"] is None
    assert any(w.get("code") == "MULTIPLE_CURRENCIES" for w in res["extraction_warnings"])


# ─── PL-1: pdfplumber bordered PDF table + single-space packing headers ─────


def test_pl1_pdfplumber_extracts_real_bordered_pdf_table_preserving_empty_cells():
    pdf_bytes = _make_bordered_table_pdf(
        header_lines=[
            (40, 50, "SHENZHEN BRIGHT LED LIGHTING CO., LTD."),
            (40, 75, "PACKING LIST"),
            (40, 95, "Packing List No: PL-PDF-2026"),
        ],
        table_rows=[
            ["C/No", "Item Code", "Description", "CTNS", "QTY", "N.W.(KG)", "G.W.(KG)", "CBM"],
            ["1-50", "LED-60W", "LED Panel 60W", "50", "500", "450.00", "500.00", "2.50"],
            ["51-70", "DRV-60W", "LED Driver", "20", "500", "180.00", "200.00", "0.80"],
            ["TOTAL", "", "", "70", "1000", "630.00", "700.00", "3.30"],
        ],
        col_widths=[45, 70, 120, 45, 45, 65, 65, 50],
    )
    raw_text, boxes = ocr_service.extract_text_and_boxes_from_uploaded_file("bordered_pl.pdf", pdf_bytes)
    assert " | " in raw_text
    assert "PL-PDF-2026" in raw_text
    assert boxes["_extraction_meta"]["warnings"] == []

    res = extract_packing_list_service(filename="bordered_pl.pdf", content_bytes=pdf_bytes)
    ef = res["extracted_fields"]
    assert res["items_count"] == 2
    assert ef["total_packages"] == 70.0
    assert ef["total_net_weight_kg"] == 630.0
    assert ef["total_gross_weight_kg"] == 700.0
    assert ef["total_cbm"] == 3.3


def test_pl1_pdfplumber_failure_records_explicit_warning_and_falls_back(monkeypatch):
    pdf_bytes = _make_positioned_pdf([
        (40, 50, "SYNTHETIC EXPORTER CO., LTD."),
        (40, 80, "Packing List No: PL-FALLBACK-1"),
        (40, 110, "Some valid digital text for native fallback check."),
    ])
    real_import = builtins.__import__

    def _boom_pdfplumber(name, *args, **kwargs):
        if name == "pdfplumber":
            raise RuntimeError("pdfplumber simulated failure")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", _boom_pdfplumber)
    raw_text, boxes = ocr_service.extract_text_and_boxes_from_uploaded_file("fallback.pdf", pdf_bytes)
    assert "PL-FALLBACK-1" in raw_text
    assert any("pdf_pdfplumber_failed" in w for w in boxes["_extraction_meta"]["warnings"])


def test_pl1_single_space_packing_headers_and_no_hallucinated_totals():
    pl_carton = """SHENZHEN BRIGHT LED LIGHTING CO., LTD.
PACKING LIST
Packing List No: PL-2026-0891
Date: 15/12/2026
Carton No Description Qty NW GW CBM
1-50 LED Panel 500 450.0 500.0 2.50
51-70 LED Driver 500 180.0 200.0 0.80
TOTAL 1000 630.0 700.0 3.30
"""
    res = extract_packing_list_service(filename="pl.txt", raw_text=pl_carton)
    ef = res["extracted_fields"]
    assert res["items_count"] == 2
    assert ef["total_packages"] is None
    assert ef["total_net_weight_kg"] == 630.0
    assert ef["total_gross_weight_kg"] == 700.0
    assert ef["total_cbm"] == 3.3

    pl_cn = """NINGBO AUTO PARTS CO., LTD.
PACKING LIST
CTN NO PART NO DESCRIPTION Q'TY CTNS N.W.(KG) G.W.(KG) MEAS(CBM)
1-20 AP-100 Brake Pad Set 400 20 240.0 260.0 0.85
21-35 AP-200 Oil Filter 750 15 150.0 165.0 0.62
"""
    res2 = extract_packing_list_service(filename="pl_cn.txt", raw_text=pl_cn)
    assert res2["items_count"] == 2
    assert [i["item_code"] for i in res2["items"]] == ["AP-100", "AP-200"]
    assert [i["packages_count"] for i in res2["items"]] == [20.0, 15.0]


# ─── PL-2: No hallucinated packing totals across newlines or decimal tails ──


def test_pl2_newline_and_decimal_tail_never_hallucinate_totals():
    raw = """PACKING LIST
Carton Range CBM
1-50 0.80
TOTAL
"""
    parsed = extract_packing_list_data(raw)
    assert parsed.get("total_packages") is None
    assert parsed.get("total_cbm") is None


# ─── PL-3: T.N.W. / T.G.W. precedence over per-carton weights + MODEL ────────


def test_pl3_total_weights_preferred_over_per_carton_and_model_promoted():
    raw = """PACKING LIST
NO | MODEL | GOODS | CTN QTY | PCS/CTN | TOTAL PCS | N.W. | G.W. | T.N.W. | T.G.W. | CBM
1 | LED-1 | Panel | 10 | 20 | 200 | 5.0 | 5.5 | 50.0 | 55.0 | 0.80
2 | LED-2 | Bulb | 20 | 50 | 1000 | 3.0 | 3.4 | 60.0 | 68.0 | 0.50
"""
    res = extract_packing_list_service(filename="tgw.txt", raw_text=raw)
    assert res["items_count"] == 2
    first, second = res["items"]
    assert first["item_code"] == "LED-1"
    assert first["net_weight_kg"] == 50.0
    assert first["gross_weight_kg"] == 55.0
    assert first["net_weight_per_carton_kg"] == 5.0
    assert first["gross_weight_per_carton_kg"] == 5.5
    assert first["qty_per_carton"] == 20.0
    assert second["net_weight_kg"] == 60.0
    assert second["gross_weight_kg"] == 68.0


# ─── PL-4: XLSX merged 2-row headers, sheets, wb.close(), legacy .xls ────────


def test_pl4_xlsx_2row_merged_header_and_multi_sheet_and_close(monkeypatch):
    wb = openpyxl.Workbook()
    ws0 = wb.active
    ws0.title = "Summary"
    ws0.append(["COMMERCIAL SUMMARY"])
    ws0.append(["Invoice No", "INV-2026-0891"])
    ws1 = wb.create_sheet("PL")
    ws1.merge_cells("A1:G1")
    ws1["A1"] = "PACKING LIST — SHENZHEN"
    ws1["A2"] = "Code"
    ws1["B2"] = "Description"
    ws1["C2"] = "CTNS"
    ws1["D2"] = "QTY"
    ws1.merge_cells("E2:F2")
    ws1["E2"] = "WEIGHT (KG)"
    ws1["G2"] = "CBM"
    ws1["E3"] = "NET"
    ws1["F3"] = "GROSS"
    ws1.append(["LED-60W", "LED Panel", 50, 500, 450, 500, 2.5])
    ws1.append(["DRV-60W", "LED Driver", 20, 500, 180, 200, 0.8])
    buf = io.BytesIO()
    wb.save(buf)
    xlsx_bytes = buf.getvalue()

    closed = {"flag": False}
    real_load = openpyxl.load_workbook

    def _spy_load(*args, **kwargs):
        loaded = real_load(*args, **kwargs)
        orig_close = loaded.close

        def _tracked_close():
            closed["flag"] = True
            return orig_close()

        loaded.close = _tracked_close
        return loaded

    monkeypatch.setattr(openpyxl, "load_workbook", _spy_load)

    raw_text, _ = ocr_service.extract_text_and_boxes_from_uploaded_file("pl.xlsx", xlsx_bytes)
    assert closed["flag"] is True
    assert "[Sheet: Summary]" in raw_text
    assert "[Sheet: PL]" in raw_text
    assert "NET WEIGHT (KG)" in raw_text
    assert "GROSS WEIGHT (KG)" in raw_text
    # Banner must not repeat across columns
    assert raw_text.count("PACKING LIST — SHENZHEN") == 1

    res = extract_packing_list_service(filename="pl.xlsx", content_bytes=xlsx_bytes)
    assert res["items_count"] == 2
    assert res["items"][0]["net_weight_kg"] == 450.0
    assert res["items"][0]["gross_weight_kg"] == 500.0
    assert res["items"][1]["net_weight_kg"] == 180.0
    assert res["items"][1]["gross_weight_kg"] == 200.0


def test_pl4_legacy_ole2_xls_explicitly_rejected():
    fake_xls = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\x00" * 512
    raw_text, boxes = ocr_service.extract_text_and_boxes_from_uploaded_file("legacy.xls", fake_xls)
    assert raw_text == ""
    assert "Excel Extraction Note" not in raw_text
    assert "unsupported_legacy_xls_format" in boxes["_extraction_meta"]["warnings"]

    res = extract_packing_list_service(filename="legacy.xls", content_bytes=fake_xls)
    assert res["items_count"] == 0
    assert res["requires_review"] is True
    assert any(w.get("code") == "unsupported_legacy_xls_format" for w in res["extraction_warnings"])


# ─── PL-6: PurchaseOrderExtractor packing parser handles US thousands ───────


def test_pl6_po_packing_parser_preserves_us_thousands_and_eu_decimals():
    extractor = PurchaseOrderExtractor()
    us_text = """PACKING LIST
SKU-1 | Steel Flange | 1,200 | 1,500 | 1,650 | 2.4
"""
    rows_us = extractor._extract_packing_list_items(us_text)
    assert len(rows_us) == 1
    assert rows_us[0]["qty_pkg"] == 1200.0
    assert rows_us[0]["total_net_weight_kg"] == 1500.0
    assert rows_us[0]["total_gross_weight_kg"] == 1650.0
    assert rows_us[0]["total_cbm"] == 2.4

    eu_text = """PACKING LIST
SKU-2 | Metal Base | 4 | 46,00 | 51,95 | 0,86
"""
    rows_eu = extractor._extract_packing_list_items(eu_text)
    assert len(rows_eu) == 1
    assert rows_eu[0]["qty_pkg"] == 4.0
    assert rows_eu[0]["total_net_weight_kg"] == 46.0
    assert rows_eu[0]["total_gross_weight_kg"] == 51.95
    assert rows_eu[0]["total_cbm"] == 0.86

def _post_upload(route, filename, data, mime):
    from fastapi.testclient import TestClient
    from main import app

    response = TestClient(app).post(
        "/api/v1/smart-upload/extract/" + route, files={"file": (filename, data, mime)}
    )
    assert response.status_code == 200, response.text
    return response.json()


def _workbook(*rows):
    book = openpyxl.Workbook()
    output = io.BytesIO()
    try:
        for row in rows:
            book.active.append(row)
        book.save(output)
        return output.getvalue()
    finally:
        book.close()


@pytest.mark.parametrize("summary", [
    "Ocean Freight Charge 1 500 500",
    "Bank Routing 123 456 789",
    "Shipment Ref 123 456 789",
    "Insurance Premium 1 100 100",
    "Payment Due Date 2026 12 01",
])
def test_invoice_service_never_resurrects_metadata_as_the_only_item(summary):
    res = extract_commercial_invoice_service(raw_text=f"COMMERCIAL INVOICE\n{summary}")
    assert res["items"] == []


def test_table_mismatch_and_charges_are_never_silent_products():
    text = """SKU|Description|Qty|Unit Price|Total Amount
P10|Brass handle|5|4.00|22.00
|Ocean Freight Charge|1|500|500
|Insurance Premium|1|30|30
|VAT|1|75|75
TOTAL||||627"""
    res = extract_commercial_invoice_service(raw_text=text)
    assert [row["item_code"] for row in res["items"]] == ["P10"]
    assert res["requires_review"] is True
    assert any(w["code"] == "LINE_ARITHMETIC_MISMATCH" for w in res["extraction_warnings"])


def test_http_pdf_invoice_net_advance_origin_and_apply_round_trip():
    from database.database import SessionLocal
    from fastapi.testclient import TestClient
    from main import app
    from modules.import_files.model import ImportFile

    pdf = _make_bordered_table_pdf(
        header_lines=[
            (40, 50, "COMMERCIAL INVOICE"),
            (40, 75, "Invoice No: X-6311"), (335, 75, "Date: 22/12/2026"),
            (40, 103, "Currency: EUR"),
            (40, 316, "Origin tax included: EUR 140.00"),
            (40, 336, "Less advance payment: EUR 200.00"),
            (40, 356, "Net to pay: EUR 940.00"),
        ],
        table_rows=[
            ["Art. No.", "Description of Goods", "Qty", "U/Price", "Ext. Price"],
            ["P-101", "Coupling", "4", "250.00", "1000.00"],
            ["P-102", "Valve", "2", "70.00", "140.00"],
            ["TOTAL", "", "", "", "1140.00"],
        ],
        col_widths=[65, 180, 55, 70, 70],
    )
    res = _post_upload("commercial-invoice", "invoice.pdf", pdf, "application/pdf")
    fields = res["extracted_fields"]
    assert [r["item_code"] for r in res["items"]] == ["P-101", "P-102"]
    assert fields["invoice_number"] == "X-6311"
    assert fields["invoice_value"] == 940
    assert fields["advance_deducted_amount"] == 200
    assert fields["amount_is_net_after_advance"] is True
    assert fields["origin_tax_amount"] == 140
    assert fields["verification_status"] == "matched"
    assert not fields.get("requires_review")
    with SessionLocal() as db:
        record = ImportFile(import_file_code="READER-6311", company_name="QA", supplier_name="Supplier")
        db.add(record)
        db.commit()
        result = TestClient(app).post(
            "/api/v1/smart-upload/apply/commercial-invoice",
            json={"invoice_data": fields, "import_file_id": record.import_file_id},
        )
        assert result.status_code == 200, result.text
        db.refresh(record)
        row, = record.invoices_data
        assert row["amount"] == 940
        assert row["advance_deducted_amount"] == 200
        assert row["amount_is_net_after_advance"] is True
        assert row["origin_tax_amount"] == 140


def test_http_multicolumn_xlsx_packing_and_invoice():
    mime = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    manifest = _workbook(
        ["CTN NO", "PART NO", "DESCRIPTION", "Q'TY", "CTNS", "N.W.(KG)", "G.W.(KG)", "MEAS(CBM)"],
        ["1-4", "Q-10", "Hose", 40, 4, 100, 120, 2],
        ["5-8", "Q-21", "Pump", 4, 4, 80, 100, 3],
        ["TOTAL", None, None, 44, 8, 180, 220, 5],
    )
    res = _post_upload("packing-list", "manifest.xlsx", manifest, mime)
    assert [i["item_code"] for i in res["items"]] == ["Q-10", "Q-21"]
    assert res["extracted_fields"]["total_packages"] == 8
    assert res["extracted_fields"]["total_gross_weight_kg"] == 220

    invoice = _workbook(
        ["Item Code", "Description of Goods", "Qty", "U/Price", "Ext. Price"],
        ["Q-10", "Hose", 40, 10, 400],
        ["Q-21", "Pump", 4, 100, 400],
        ["Total", None, None, None, 800],
        ["Origin tax included", None, None, "EUR", 123],
        ["Net to pay", None, None, "EUR", 800],
    )
    fields = _post_upload("commercial-invoice", "invoice.xlsx", invoice, mime)["extracted_fields"]
    assert [i["item_code"] for i in fields["items"]] == ["Q-10", "Q-21"]
    assert fields["invoice_value"] == 800
    assert fields["origin_tax_amount"] == 123
    assert not fields.get("amount_is_net_after_advance")
    assert fields["verification_status"] == "matched"


@pytest.mark.parametrize("text", [
    "Less advance payment: EUR 77.50",
    "Less advance payment: EUR 77.50\nNet to pay: USD 2.50",
    "Less advance payment: EUR 77.50\nNet to pay: EUR 2.50\nNet to pay: EUR 3.00",
])
def test_uncertain_advance_is_never_automatically_applied(text):
    fields = extract_commercial_invoice_service(raw_text=text)["extracted_fields"]
    assert not fields.get("amount_is_net_after_advance")
    assert fields["requires_review"]
    assert any(w["code"] == "INVOICE_PAYMENT_REVIEW" for w in fields["extraction_warnings"])


def test_advance_payment_terms_are_not_a_deduction_or_an_origin_tax():
    text = """Invoice No: X-900
Currency: EUR
Payment Terms: 50% advance payment
VAT ID: 744550990
Grand Total: EUR 1.140,00
Net to pay: EUR 1.140,00"""
    result = extract_commercial_invoice_service(raw_text=text)["extracted_fields"]
    assert result["invoice_value"] == 1140
    assert not result.get("amount_is_net_after_advance")
    assert not result.get("advance_deducted_amount")
    assert not result.get("origin_tax_amount")


def test_http_po_file_reconciliation_preserves_source_metadata_and_warnings():
    from fastapi.testclient import TestClient
    from main import app

    pdf = _make_bordered_table_pdf(
        [(40, 60, "COMMERCIAL INVOICE"), (40, 90, "Invoice No: XY-800")],
        [["Art. No.", "Description", "Qty", "Unit Price", "Total Amount"],
         ["B-07", "Arm", "1", "30", "30"]],
        [70, 200, 45, 70, 90],
    )
    legacy = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + bytes(512)
    response = TestClient(app).post(
        "/api/v1/import-documentation/po-reconciliation/extract-files-and-compare",
        files={
            "invoice_file": ("invoice.pdf", pdf, "application/pdf"),
            "packing_file": ("manifest.xls", legacy, "application/vnd.ms-excel"),
        },
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["extracted_invoice_data"]["items"][0]["item_code"] == "B-07"
    assert result["extracted_invoice_data"]["extraction_meta"][0]["filename"] == "invoice.pdf"
    packing = result["extracted_packing_data"]
    assert packing["requires_review"] is True
    assert any(w["code"] == "unsupported_legacy_xls_format" for w in packing["extraction_warnings"])
    assert result["is_safe_for_certification"] is False


def test_explicit_full_advance_keeps_zero_balance_and_positive_valuation_basis():
    from modules.smart_document_upload.schemas import InvoiceApplyData

    fields = extract_commercial_invoice_service(raw_text="""Currency: EUR
SKU|Qty|Unit price|Amount
A1|1|250|250
TOTAL|||250
Less advance payment: EUR 250
Net to pay: EUR 0.00""")["extracted_fields"]
    assert fields["invoice_value"] == 0
    assert fields["advance_deducted_amount"] == 250
    assert fields["verification_status"] == "matched"
    parsed = InvoiceApplyData.model_validate(fields)
    assert parsed.invoice_value == 0 and parsed.amount_is_net_after_advance
    assert InvoiceApplyData(invoice_value=0).invoice_value is None


def test_payment_decimal_digits_and_inconsistent_deduction_data():
    from pydantic import ValidationError
    from modules.smart_document_upload.schemas import InvoiceApplyData

    fields = extract_commercial_invoice_service(raw_text="""Currency: USD
Less advance payment: USD 0.123456789012345678
Net to pay: USD 123456789.0123456789""")["extracted_fields"]
    assert str(fields["invoice_value"]) == "123456789.0123456789"
    assert str(fields["advance_deducted_amount"]) == "0.123456789012345678"
    with pytest.raises(ValidationError):
        InvoiceApplyData.model_validate({**fields, "amount_is_net_after_advance": False})
    with pytest.raises(ValidationError):
        InvoiceApplyData.model_validate({**fields, "advance_deducted_amount": -1})


def test_explicit_duplicate_codes_stay_distinct_with_no_description_bleed():
    fields = extract_commercial_invoice_service(raw_text="""Invoice No: DUP-1
DD-400 Second grade 1 PCS 10.00 10.00
DD-400 First grade 2 PCS 20.00 40.00""")
    assert [r["item_code"] for r in fields["items"]] == ["DD-400", "DD-400"]
    assert "Second" not in fields["items"][1]["description"]


def test_merged_sheet_with_vertical_headers_and_shared_item_identity():
    book = openpyxl.Workbook()
    ws = book.active
    ws.append(["SKU", "Qty", "WEIGHT (KG)"])
    ws.append([None, None, "NET", "GROSS"])
    ws.append(["XR-4", 2, 42, 46])
    ws.append([None, 4, 81, 89])
    for span in ("A1:A2", "B1:B2", "C1:D1", "A3:A4"):
        ws.merge_cells(span)
    out = io.BytesIO()
    book.save(out)
    book.close()
    result = extract_packing_list_service(filename="vertical.xlsx", content_bytes=out.getvalue())
    assert [row["item_code"] for row in result["items"]] == ["XR-4", "XR-4"]
    assert [row["gross_weight_kg"] for row in result["items"]] == [46, 89]
    assert not result["extraction_warnings"]


def test_column_aliases_are_unambiguous():
    from modules.import_documentation import document_tables

    meanings = {}
    for field, aliases in document_tables._LABELS.items():
        for alias in aliases.split("|"):
            key = document_tables._key(alias)
            assert meanings.setdefault(key, field) == field


# ─── Multi-page EU block invoice & multi-item parcel packing list (synthetic) ──


def test_eu_multi_order_inline_block_invoice_pdf_with_summary_and_glued_dim():
    """Synthetic multi-order EU invoice reproducing repeated letterhead, phone/IBAN,
    bordered multi-line item cells, digit-leading config lines, glued mm dimension,
    wrapped Country of Origin, HTS summary table, and 2-column Net to pay subtotals."""
    doc = fitz.open()
    try:
        # Page 1: bordered table with multi-line product block + letterhead/phone
        p1 = doc.new_page(width=595, height=842)
        p1_lines = [
            (40, 30, "Synthetic Furniture Corp. - Capital 10.000.000 EUR"),
            (40, 42, "Tel. +00 (0)1 22 33 44 55 - Fax +00 (0)1 22 99 88 77"),
            (40, 54, "IBAN : ZZ0011112222333344445555666 / SWIFT : SYNTZZPP"),
            (320, 74, "Invoice          No SYN-88001"),
            (320, 86, "of 15.05.2026"),
            (40, 100, "ACID: 1112223334445556667"),
            (40, 114, "Payment and invoicing currency EUR"),
            (40, 134, "Your order reference : PO-1001"),
        ]
        for x, y, txt in p1_lines:
            p1.insert_text((x, y), txt, fontsize=8, fontname="helv")

        # Draw bordered 6-column table on page 1
        cols = [35, 295, 35, 55, 55, 55]
        sx, sy = 35.0, 155.0
        row_hs = [20.0, 140.0, 140.0, 140.0]
        total_w, total_h = sum(cols), sum(row_hs)
        sh = p1.new_shape()
        cy = sy
        for rh in row_hs:
            sh.draw_line(fitz.Point(sx, cy), fitz.Point(sx + total_w, cy))
            cy += rh
        sh.draw_line(fitz.Point(sx, cy), fitz.Point(sx + total_w, cy))
        cx = sx
        for w in cols:
            sh.draw_line(fitz.Point(cx, sy), fitz.Point(cx, sy + total_h))
            cx += w
        sh.draw_line(fitz.Point(cx, sy), fitz.Point(cx, sy + total_h))
        sh.finish(color=(0, 0, 0), width=0.6)
        sh.commit()

        headers = ["Item", "Product", "Qty", "Unit price", "Net price", "Customs value"]
        cx = sx
        for h, w in zip(headers, cols):
            p1.insert_text((cx + 3, sy + 13), h, fontsize=7.5, fontname="helv")
            cx += w

        def _draw_item_row(row_y, idx_s, prod_lines, qty_s, up_s, np_s, cv_s):
            p1.insert_text((sx + 5, row_y + 13), idx_s, fontsize=7.5, fontname="helv")
            for li, pl in enumerate(prod_lines):
                p1.insert_text((sx + 38, row_y + 13 + li * 10), pl, fontsize=7, fontname="helv")
            xs = [sx + 333, sx + 368, sx + 423, sx + 478]
            for xv, val in zip(xs, [qty_s, up_s, np_s, cv_s]):
                p1.insert_text((xv, row_y + 13), val, fontsize=7.5, fontname="helv")

        _draw_item_row(
            sy + 20, "1",
            [
                "SYNCHAIR01",
                "340 340 C01 340 GM1 SL WZ1",
                "01 340 00 00 30 340 02 PB",
                "Synthetic Conference Chair",
                "Gross weight=35,500 KG Net weight=28,000 KG",
                "Unit net weight=14,000 KG V=1,200 M3",
                "HTS 94017100 Country of Origin Czech",
                "Republic",
                "Item N°: 000100",
            ],
            "2", "667,50", "1.335,00", "1.335,00",
        )
        _draw_item_row(
            sy + 160, "2",
            [
                "SYNDESK011.000 mm 600 mm 740 mm WY",
                "01 340 00 00 30",
                "Synthetic Modular Desk Unit",
                "Gross weight=1.000,500 KG Net weight=950,250 KG",
                "Unit net weight=950,250 KG V=2,300 M3",
                "HTS 94033019 Country of Origin Germany",
                "Item N°: 000200",
            ],
            "1", "23.000,06", "23.000,06", "23.000,06",
        )
        _draw_item_row(
            sy + 300, "3",
            [
                "000000460",
                "Master Key Set",
                "Gross weight=0,500 KG Net weight=0,250 KG",
                "Unit net weight=0,050 KG V=0,050 M3",
                "HTS 83016000 Country of Origin Spain",
                "Item N°: 000300",
            ],
            "5", "20,00", "100,00", "100,00",
        )
        p1.insert_text((40, 620), "Total net 24.435,06 24.435,06", fontsize=8, fontname="helv")
        p1.insert_text((40, 635), "Net to pay EUR 24.435,06 24.435,06", fontsize=8, fontname="helv")

        # Page 2: second order + grand total + HTS summary table
        p2 = doc.new_page(width=595, height=842)
        p2_lines = [
            (40, 30, "Synthetic Furniture Corp. - Capital 10.000.000 EUR"),
            (40, 42, "Tel. +00 (0)1 22 33 44 55 - Fax +00 (0)1 22 99 88 77"),
            (320, 60, "Invoice          No SYN-88001"),
            (40, 80, "Your order reference : PO-1002"),
            (40, 100, "Item   Product                    Qty   Unit price   Net price   Customs value"),
            (40, 115, "1      SYNPART99                  2     74,00        148,00      148,00"),
            (40, 128, "       Synthetic Spare Bracket"),
            (40, 141, "       Gross weight=4,000 KG Net weight=3,500 KG"),
            (40, 154, "       Unit net weight=1,750 KG V=0,100 M3"),
            (40, 167, "       HTS 39263000 Country of Origin France"),
            (40, 180, "       Item N°: 000400"),
            (40, 210, "Net to pay EUR 148,00 148,00"),
            (40, 240, "Invoice items summary"),
            (40, 255, "HTS code | Country of Origin | Net price | Customs value | Gross weight | Net Weight"),
            (40, 268, "94017100 | Czech Republic | 1.335,00 | 1.335,00 | 35,500 KG | 28,000 KG"),
            (40, 281, "94033019 | Germany | 23.000,06 | 23.000,06 | 1.000,500 KG | 950,250 KG"),
            (40, 310, "Delivery terms : FCA Free Carrier"),
            (40, 325, "Net to pay EUR 24.583,06 24.583,06"),
            (40, 340, "Nb of parcel : 12 Gross weight : 1.040,000 Net Weight : 982,000 KG Gross volume : 3,650 M3"),
        ]
        for x, y, txt in p2_lines:
            p2.insert_text((x, y), txt, fontsize=8, fontname="helv")
        pdf_bytes = doc.tobytes()
    finally:
        doc.close()

    res = extract_commercial_invoice_service(filename="syn_eu_multi.pdf", content_bytes=pdf_bytes)
    ef = res["extracted_fields"]
    assert res["items_count"] == 4
    assert [i["item_code"] for i in res["items"]] == ["SYNCHAIR01", "SYNDESK01", "000000460", "SYNPART99"]
    assert res["items"][0]["country_of_origin"] == "Czech Republic"
    assert res["items"][1]["hs_code"] == "94033019"
    assert sum(i["total_price"] for i in res["items"]) == pytest.approx(24583.06)
    assert ef["invoice_number"] == "SYN-88001"
    assert ef["invoice_date"] == "15.05.2026"
    assert ef["currency"] == "EUR"
    assert ef["invoice_value"] == pytest.approx(24583.06)
    assert ef["incoterms"] == "FCA"
    assert ef["acid_number"] == "1112223334445556667"
    assert ef["total_gross_weight_kg"] == pytest.approx(1040.0)
    assert ef["total_net_weight_kg"] == pytest.approx(982.0)
    assert ef["verification_status"] == "matched"
    assert not any(w.get("code") == "INVOICE_PAYMENT_REVIEW" for w in res.get("extraction_warnings", []))


def test_eu_invoice_fallback_float_never_truncates_thousands():
    """CommercialInvoiceExtractor must parse EU '24.583,06' as 24583.06, never 24.583."""
    text = """COMMERCIAL INVOICE
Invoice No: SYN-EU-77
Currency: EUR
Grand Total: 24.583,06
"""
    res = extract_commercial_invoice_service(raw_text=text)
    assert res["extracted_fields"]["invoice_value"] == pytest.approx(24583.06)


def test_parcel_pair_packing_list_multi_item_and_glued_codes():
    """Synthetic 2-row parcel packing list with single-item parcel, glued code/desc,
    pipe-delimited 3-item parcel, and 2-line summary totals (no double-counting)."""
    raw = """Synthetic Furniture Corp.
Packing List
SYN-PL-100
Incoterms: FCA
Date 15.05.2026 09:13
ACID: 1112223334445556667
Parcel-Volume:      Loading volume:      Gross weight:      Total Parcel Quantity:
  1,100 m3            2,500 m3             110,500 kg                 3
Parcel-No.   Parcel Volume: m3   Gross weight: kg   Your PO no.:   Our Order:
   Qty:   Material Code:   Description   Your Pos.   Our Pos.   Code:
1000000001   0,200   20,500   0001001   2000001
   2   MAT001   Synthetic Chair Frame   1   100   SYNCHAIR01
1000000002   0,400   40,000   0001001   2000001
   1   PW9RU_DRAWER_01Synthetic Drawer Unit   2   200   SYNDRAW01
1000000003   0,500   50,000   0001001   2000001
31 | TN97800069 | Cable spine H800 | 24 | 6900 | SYNSPINE01
10 | TN97800069 | Cable spine H800 | 86 | 24600 | SYNSPINE01
6 | TN97800069 | Cable spine H800 | 139 | 37800 | SYNSPINE01
"""
    res = extract_packing_list_service(filename="syn_pl.txt", raw_text=raw)
    ef = res["extracted_fields"]
    items = res["items"]
    assert ef["packing_list_number"] == "SYN-PL-100"
    assert ef["date"] == "15.05.2026"
    assert ef["incoterm"] == "FCA"
    assert ef["acid_number"] == "1112223334445556667"
    assert ef["total_packages"] == 3
    assert ef["total_gross_weight_kg"] == pytest.approx(110.5)
    assert ef["total_cbm"] == pytest.approx(1.1)
    assert len(items) == 5
    assert len({i["parcel_number"] for i in items}) == 3
    assert sum(i["packages_count"] for i in items) == 3
    assert sum(i["quantity"] for i in items) == pytest.approx(50.0)
    assert sum(i.get("gross_weight_kg") or 0 for i in items) == pytest.approx(110.5)
    assert sum(i.get("total_cbm") or 0 for i in items) == pytest.approx(1.1)
    assert not res.get("extraction_warnings")


def test_advance_with_multiple_differing_net_lines_still_flags_review():
    """Decision #2 safety: multiple differing Net to pay lines with an advance must stay flagged."""
    text = """Currency: EUR
Less advance payment: EUR 50.00
Net to pay: EUR 100.00
Net to pay: EUR 200.00
Net to pay: EUR 300.00
"""
    fields = extract_commercial_invoice_service(raw_text=text)["extracted_fields"]
    assert not fields.get("amount_is_net_after_advance")
    assert fields["requires_review"] is True
    assert any(w["code"] == "INVOICE_PAYMENT_REVIEW" for w in fields["extraction_warnings"])


# ─── Review polish: 4 MEDIUM fixes ──────────────────────────────────────────


def test_pl_range_values_do_not_backtrack_to_truncated_numbers():
    """GROSS WEIGHT: 10 - 20 kgs and CBM: 1.5 - 2.5 must not backtrack to 1.0 / 1."""
    raw = """PACKING LIST
GROSS WEIGHT: 10 - 20 kgs
NET WEIGHT: 8 - 16 kgs
TOTAL PACKAGES: 1 - 5
CBM: 1.5 - 2.5
"""
    parsed = extract_packing_list_data(raw)
    assert parsed.get("total_gross_weight_kg") is None
    assert parsed.get("total_net_weight_kg") is None
    assert parsed.get("total_packages") is None
    assert parsed.get("total_cbm") is None

    # Followed by explicit real totals: must skip ranges and capture real totals
    raw_with_totals = raw + "TOTAL GROSS WEIGHT: 500 kgs\nTOTAL NET WEIGHT: 450 kgs\nTOTAL PACKAGES: 10\nTOTAL CBM: 12.5\n"
    parsed2 = extract_packing_list_data(raw_with_totals)
    assert parsed2["total_gross_weight_kg"] == pytest.approx(500.0)
    assert parsed2["total_net_weight_kg"] == pytest.approx(450.0)
    assert parsed2["total_packages"] == 10
    assert parsed2["total_cbm"] == pytest.approx(12.5)


def test_nontable_currency_detection_and_dollar_prefix_guard():
    """Non-table invoices must detect currency symbols/conflicts, and A$/CA$/HK$/NZ$/SG$/R$ != USD."""
    # Multiple currency symbols on non-table invoice must flag MULTIPLE_CURRENCIES
    multi = "COMMERCIAL INVOICE\nInvoice No: NT-1\nSubtotal: $ 100.00\nTax: € 20.00\n"
    parsed_multi = extract_commercial_invoice_data(multi)
    assert parsed_multi.get("currency") is None
    assert any(w.get("code") == "MULTIPLE_CURRENCIES" for w in parsed_multi.get("extraction_warnings", []))

    # Non-USD dollar prefixes must not be misread as USD
    for prefix in ("A$", "CA$", "HK$", "NZ$", "SG$", "R$"):
        text = f"COMMERCIAL INVOICE\nInvoice No: NT-{prefix.strip('$')}\nGrand Total: {prefix} 100.00\n"
        parsed = extract_commercial_invoice_data(text)
        assert parsed.get("currency") is None, f"{prefix} should not resolve to USD"

    # Plain $ still resolves to USD on non-table invoice
    plain = "COMMERCIAL INVOICE\nInvoice No: NT-US\nGrand Total: $ 250.00\n"
    assert extract_commercial_invoice_data(plain)["currency"] == "USD"


def test_item_no_disambiguated_against_item_column():
    """'Item No | Item | Description | Qty | Price | Amount' must not fail DUPLICATE_TABLE_COLUMN."""
    text = """Item No | Item | Description | Qty | Price | Amount
1 | WID-10 | Steel Bracket | 5 | 10.00 | 50.00
2 | WID-20 | Brass Nut | 10 | 2.00 | 20.00
"""
    tables = read_document_tables(text)
    assert not tables.warnings
    assert len(tables.invoice) == 2
    assert [r["line_number"] for r in tables.invoice] == ["1", "2"]
    assert [r["item_code"] for r in tables.invoice] == ["WID-10", "WID-20"]

    # Genuine duplicate Item No | Item No must still warn DUPLICATE_TABLE_COLUMN
    dup = "Item No | Item No | Qty | Price\n1 | 2 | 5 | 10.00\n"
    dup_tables = read_document_tables(dup)
    assert any(w["code"] == "DUPLICATE_TABLE_COLUMN" for w in dup_tables.warnings)


def test_invoice_number_stops_before_label_colon_and_expanded_stoplist():
    """'Invoice No: 2026-01 Order: 999' and similar label-colon pairs must return '2026-01'."""
    for label in ("Order", "Due", "Status", "Proforma", "Draft", "Final", "Amount", "Total", "CustomLabel"):
        raw = f"COMMERCIAL INVOICE\nInvoice No: 2026-01 {label}: 999\n"
        parsed = extract_commercial_invoice_data(raw)
        assert parsed["invoice_number"] == "2026-01", f"failed for {label}"

    # Arabic label in CommercialInvoiceExtractor fallback
    ar = "رقم الفاتورة: INV-99 Order: 777\n"
    res = extract_commercial_invoice_service(raw_text=ar)
    assert res["extracted_fields"]["invoice_number"] == "INV-99"
