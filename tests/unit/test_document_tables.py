"""Synthetic regression cases. Issuer names are data, never parser selectors."""
from io import BytesIO
from itertools import permutations

import pytest
from openpyxl import Workbook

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


def invoice(text):
    return extract_commercial_invoice_service(raw_text=text)["extracted_fields"]


def packing(text):
    return extract_packing_list_service(raw_text=text)["extracted_fields"]


@pytest.mark.parametrize("supplier", ["Steelcase", "Shaw", "New Issuer", "شركة تجريبية"])
@pytest.mark.parametrize("sep", [" | ", "\t", ";", "   "])
def test_supplier_is_only_metadata(supplier, sep):
    fields = ["Amount", "Product Code", "Qty", "Description", "Unit Price"]
    values = ["30,50", "0007", "2", "Mixed red fabric", "15,25"]
    text = f"Supplier: {supplier}\n" + sep.join(fields) + "\n" + sep.join(values)
    result = invoice(text)
    assert result["supplier_name"] == supplier
    assert result["items"] == [{
        "item_code": "0007", "description": "Mixed red fabric", "quantity": 2,
        "unit_price": 15.25, "total_price": 30.5,
    }]
    assert result["currency"] is None
    assert result["invoice_value"] is None


@pytest.mark.parametrize("labels,values,kind,expected", [
    (["SKU", "Quantity", "Unit price", "Line total"], ["0009", "2", "10.45", "20.90"],
     "invoice", {"item_code": "0009", "quantity": 2, "unit_price": 10.45, "total_price": 20.90}),
    (["CTNS", "GW (kg)", "SKU", "Qty (PCS)", "NW (kg)"], ["4", "15", "0009", "40", "12"],
     "packing", {"packages_count": 4, "gross_weight_kg": 15, "item_code": "0009", "quantity": 40,
                 "unit": "PCS", "net_weight_kg": 12}),
])
def test_every_column_order(labels, values, kind, expected):
    for order in permutations(range(len(labels))):
        text = "\n".join("|".join(row[i] for i in order) for row in (labels, values))
        parsed = read_document_tables(text)
        assert not parsed.warnings, order
        assert getattr(parsed, kind) == [expected], order


def test_repeated_headings_reordered_pages_mixed_document_and_real_duplicates():
    text = """Seller: Test Company
Commercial Invoice
SKU|Qty|Unit Price|Amount
AA|3|12.00|36.00
AA|3|12.00|36.00
Page 2
Amount|Quantity|Code|Unit Price
35,00|1|AA|35,00
Packing List
Gross Weight (kg)|Parcel No|Qty (PCS)|Cartons|Code|Volume (m3)
19.20|0000000190|7|2|AA|0.14
"""
    order = PurchaseOrderExtractor().extract(text, {})
    assert order["items"] == invoice(text)["items"] == extract_commercial_invoice_data(text)["items"]
    assert [i["quantity"] for i in order["items"]] == [3, 3, 1]
    assert all("gross_weight_kg" not in i for i in order["items"])
    rows = packing(text)["items"]
    assert rows == extract_packing_list_data(text)["items"]
    assert len(rows) == 1
    assert rows[0]["parcel_number"] == "0000000190"
    assert rows[0]["total_cbm"] == 0.14
    assert order["packing_list_items"][0]["qty_pkg"] == 2
    assert order["packing_list_items"][0]["qty_pcs"] == 7


def test_arabic_headers_digits_and_independent_totals():
    text = """المورد: مصنع النسيج
عدد الطرود|الوزن الصافي كجم|كود الصنف|الكمية|الوزن الإجمالي كجم
٢|٨٫٢٥|A-77|٢٠|٩٫٥
٣|١٢|B-88|٣٠|١٣
٥|٢٠٫٢٥|الإجمالي|٥٠|٢٢٫٥"""
    result = packing(text)
    assert result["supplier_name"] == "مصنع النسيج"
    assert result["items_count"] == 2
    assert result["total_packages"] == 5
    assert result["total_net_weight_kg"] == 20.25
    assert result["total_gross_weight_kg"] == 22.5


def test_arabic_invoice_with_eastern_digits_and_zero_price():
    result = invoice("سعر الوحدة|الكمية|الإجمالي|الوصف\n١٢٫٥٠|٤|٥٠|صنف\n٠|١|٠|عينة")
    assert result["items"] == [
        {"unit_price": 12.5, "quantity": 4, "total_price": 50, "description": "صنف"},
        {"unit_price": 0, "quantity": 1, "total_price": 0, "description": "عينة"},
    ]


def test_table_locale_is_local_and_unresolved_cells_remain_unknown():
    result = invoice("Code|Qty|Price\nA-01|2,000|6,50\nSKU|Qty|Amount\nB-02|2,000|6.50\nSKU|Qty|Price\nC-03|2,000|8")
    assert [r["quantity"] for r in result["items"]] == [2, 2000, None]
    assert result["requires_review"]
    assert any(w["line"] == 6 and w["column"] == "quantity" for w in result["extraction_warnings"])


@pytest.mark.parametrize("text,code", [
    ("Code|Qty|Price|Qty\nA|1|3|1", "DUPLICATE_TABLE_COLUMN"),
    ("Code|Qty|Price\nA|2|5|10", "TABLE_ROW_WIDTH"),
    ("Code|Qty|Amount\n", "TABLE_WITHOUT_ROWS"),
    ("SKU|CTNS|GW (kg)\nS1|5|10", "TABLE_DOCUMENT_TYPE_MISMATCH"),
])
def test_unsafe_tables_do_not_fall_through_to_positional_guesses(text, code):
    result = invoice(text)
    assert result["items"] == []
    assert result["requires_review"]
    assert code in {w["code"] for w in result["extraction_warnings"]}


def test_workbook_keeps_missing_price_and_multiple_sheets():
    book = Workbook()
    book.active.append(["Code", "Unit Price", "Qty", "Amount"])
    book.active.append(["000123", None, 10, 82.5])
    page = book.create_sheet()
    page.append(["Qty", "SKU", "Amount", "Sales price"])
    page.append([5, "NEW", 12, 2.4])
    buf = BytesIO()
    book.save(buf)
    result = extract_commercial_invoice_service(filename="synthetic.xlsx", content_bytes=buf.getvalue())
    first, second = result["items"]
    assert first == {"item_code": "000123", "quantity": 10, "total_price": 82.5}
    assert second == {"item_code": "NEW", "quantity": 5, "unit_price": 2.4, "total_price": 12}


def test_no_truncation_or_supplier_inference_from_product_description():
    text = "SKU|Description|Quantity|Amount\n" + "\n".join(
        f"{i:04}|Shaw or Steelcase accessory|1|25.00" for i in range(120)
    )
    result = PurchaseOrderExtractor().extract(text, {})
    assert len(result["items"]) == 120
    assert result["supplier_name"] is None
    assert result["items"][-1]["item_code"] == "0119"


def test_new_plain_text_and_quoted_csv_layouts():
    assert invoice('Qty,Description,SKU,Unit price\n3,"Fabric, blue",007,12.40')["items"][0]["description"] == "Fabric, blue"
    assert invoice("Qty Description SKU Amount\n2 Fabric soft blue X42 10.00")["items"] == [
        {"quantity": 2, "description": "Fabric soft blue", "item_code": "X42", "total_price": 10.0}
    ]


def test_package_count_is_not_a_piece_quantity():
    result = PurchaseOrderExtractor().extract("SKU|Qty|UOM|Gross Weight (kg)\nR-1|24|SQM|8.30", {})
    row = result["packing_list_items"][0]
    assert row["quantity"] == 24 and row["unit"] == "SQM"
    assert "qty_pcs" not in row and "qty_pkg" not in row
    assert row["total_gross_weight_kg"] == 8.3
    assert result["items"] == []


def test_numbered_invoice_and_parcel_blocks_are_shared_across_extractors():
    bill = """Seller: Other Supplier
Commercial Invoice
1  M-173
HEAVY WOOL FABRIC
HTS 51000000 Country of Origin Portugal
Item No: 100
  3 20.50 61.50 62.10
"""
    manifest = """Packing List
Parcel-No. Parcel Volume: m3 Gross weight: kg
Qty: Material Code: Description Code:
0000032091 0.40 41.17
3 MAT-01 Wool rolls 1 200 M-173
"""
    combined = PurchaseOrderExtractor().extract(bill + manifest, {})
    row = invoice(bill)["items"][0]
    assert row["description"] == "HEAVY WOOL FABRIC"
    assert row["total_price"] == combined["items"][0]["total_price"] == 61.5
    assert row["customs_value"] == 62.1
    pack = packing(manifest)["items"][0]
    assert pack["parcel_number"] == "0000032091"
    assert pack["gross_weight_kg"] == combined["packing_list_items"][0]["total_gross_weight_kg"] == 41.17
    assert "is_stackable" not in pack and "package_type" not in pack


def test_http_packing_workbook_with_empty_inner_cell():
    from fastapi.testclient import TestClient
    from main import app

    book = Workbook()
    book.active.append(["SKU", "Net Weight (kg)", "Cartons", "Gross Weight (kg)", "Qty (PCS)"])
    book.active.append(["AA-003", None, 2, 47.5, 35])
    buf = BytesIO()
    book.save(buf)
    response = TestClient(app).post(
        "/api/v1/smart-upload/extract/packing-list",
        files={"file": ("test.xlsx", buf.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    assert response.status_code == 200, response.text
    assert response.json()["items"] == [
        {"item_code": "AA-003", "packages_count": 2, "gross_weight_kg": 47.5, "quantity": 35, "unit": "PCS"}
    ]


def test_word_table_and_text_pdf_use_the_same_invoice_fields():
    import docx
    import fitz

    headers = ["Quantity", "Description", "SKU", "Amount"]
    row = ["4", "Blue roll", "S-04", "100.50"]
    document = docx.Document()
    table = document.add_table(rows=2, cols=4)
    for cells, values in zip(table.rows, (headers, row)):
        for cell, value in zip(cells.cells, values):
            cell.text = value
    stream = BytesIO()
    document.save(stream)
    with fitz.open() as pdf:
        page = pdf.new_page()
        for y, values in [(55, headers), (80, row)]:
            for x, value in zip([40, 140, 290, 425], values):
                page.insert_text((x, y), value)
        data = pdf.tobytes()
    for filename, binary in [("sample.docx", stream.getvalue()), ("sample.pdf", data)]:
        result = extract_commercial_invoice_service(filename=filename, content_bytes=binary)
        assert result["items"] == [
            {"quantity": 4, "description": "Blue roll", "item_code": "S-04", "total_price": 100.5}
        ], filename


def test_conflicting_totals_do_not_overwrite_the_first_page():
    result = invoice("SKU|Qty|Amount\nX-3|1|22\nTotal||22\nSKU|Qty|Amount\nX-4|1|24\nTotal||24")
    assert result["invoice_value"] is None
    assert result["requires_review"]
    assert any(w["code"] == "CONFLICTING_TABLE_TOTALS" for w in result["extraction_warnings"])


def test_multiple_units_multiple_languages_and_partial_packing():
    text = "Packing List\nCode|Quantité|Colis|Height (m)|Width (mm)|Length (cm)\nA-1|20|2|0.4|300|50"
    row = PurchaseOrderExtractor().extract(text, {})["packing_list_items"][0]
    assert row["calculated_cbm"] == pytest.approx(0.12)
    assert row["qty_pkg"] == 2 and row["quantity"] == 20
    assert "qty_pcs" not in row
    assert packing("Packing List\nSKU|Qty|Colour\nX-1|15|Blue")["items"] == [
        {"item_code": "X-1", "quantity": 15, "color": "Blue"}
    ]


def test_no_distribution_of_unmatched_packing_or_attachment_to_repeated_codes():
    items = [{"item_code": "ONE"}, {"item_code": "ONE"}, {"item_code": "OTHER"}]
    PurchaseOrderExtractor()._reconcile_items_with_packing(items, [{"item_code": "ONE", "total_gross_weight_kg": 80}])
    assert all("gross_weight_kg" not in row for row in items)


def test_unsupported_values_trigger_review_instead_of_becoming_zero():
    result = packing("Code|Cartons|Gross Weight (kg)\nC-2|5|25 lbs")
    assert result["items"][0]["gross_weight_kg"] is None
    assert result["requires_review"]
    assert result["extraction_warnings"][0]["column"] == "gross_weight_kg"
