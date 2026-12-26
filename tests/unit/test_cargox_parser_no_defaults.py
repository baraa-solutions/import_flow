"""
Synthetic unit tests verifying parse_standard_invoice_excel_bytes preserves
blank/missing unit, basis, and quantity cells as '' / 0.0 instead of
fabricating 'PCS', 'PCE', or quantity 1.0.
"""

import io
from typing import Optional

import openpyxl
from openpyxl.worksheet.table import Table, TableStyleInfo

from modules.cargox.excel_invoice_service import parse_standard_invoice_excel_bytes


def _build_invoice_workbook(
    rows: list[list[object]],
    *,
    use_table: bool = True,
    new_layout: bool = True,
    sheet_name: str = "Invoice",
    include_headers_at_row12: bool = True,
) -> bytes:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet_name

    # Minimal header fields so empty-sheet guard passes
    ws["B1"] = "Synthetic Supplier Ltd"
    ws["C5"] = "Synthetic Buyer Co"
    ws["C9"] = "INV-SYNTH-001"
    ws["E7"] = "7595528271020210010"

    if new_layout:
        headers = [
            "Index",
            "ProductCode",
            "Manufacturer",
            "Brand",
            "Model",
            "HSCode",
            "Origin",
            "Description",
            "Quantity",
            "QtyUnit",
            "ExpiryDate",
            "UnitPrice",
            "GrossWeight",
            "NetWeight",
            "WeightUnit",
            "TotalAmount",
        ]
    else:
        headers = [
            "Index",
            "ProductCode",
            "Manufacturer",
            "Brand",
            "Model",
            "HSCode",
            "Origin",
            "Description",
            "Quantity",
            "QtyUnit",
            "ExpiryDate",
            "UnitPrice",
            "PriceBasis",
            "Gross",
            "Net",
            "TotalAmount",
        ]

    if include_headers_at_row12:
        for col_idx, text in enumerate(headers, start=1):
            ws.cell(row=12, column=col_idx, value=text)

    for offset, row_vals in enumerate(rows, start=1):
        row_idx = 12 + offset
        for col_idx, val in enumerate(row_vals, start=1):
            ws.cell(row=row_idx, column=col_idx, value=val)

    if use_table:
        last_row = 12 + len(rows)
        tbl = Table(displayName="InvoiceItems", ref=f"A12:P{last_row}")
        tbl.tableStyleInfo = TableStyleInfo(name="TableStyleMedium9", showRowStripes=True)
        ws.add_table(tbl)

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _make_row(
    index: int,
    hs_code: str,
    description: str,
    quantity: Optional[object],
    qty_unit: Optional[object],
    unit_price: Optional[object] = 0.0,
    col13: Optional[object] = None,
    col14: Optional[object] = None,
    col15: Optional[object] = None,
    total_amount: Optional[object] = None,
) -> list[object]:
    return [
        index,
        f"PRD-{index}",
        "Mfr",
        "Brand",
        "Mod",
        hs_code,
        "CN",
        description,
        quantity,
        qty_unit,
        None,
        unit_price,
        col13,
        col14,
        col15,
        total_amount,
    ]


def test_table_new_layout_blank_and_whitespace_cells_no_defaults():
    xlsx = _build_invoice_workbook(
        rows=[
            _make_row(1, "3920620000", "Blank unit/basis/qty", None, None, unit_price=100.0),
            _make_row(2, "3920620001", "Whitespace cells", "   ", "   ", unit_price=50.0),
            _make_row(3, "9403100000", "Explicit values", 5, "SET", unit_price=200.0, col13=10, col14=9, col15="KGM"),
        ],
        use_table=True,
        new_layout=True,
    )

    parsed = parse_standard_invoice_excel_bytes(xlsx)
    assert len(parsed.items) == 3

    blank_item = parsed.items[0]
    assert blank_item.quantity == 0.0
    assert blank_item.qty_unit == ""
    assert blank_item.unit_price_basis == ""
    assert blank_item.total_amount == 0.0

    ws_item = parsed.items[1]
    assert ws_item.quantity == 0.0
    assert ws_item.qty_unit == ""
    assert ws_item.unit_price_basis == ""
    assert ws_item.total_amount == 0.0

    explicit_item = parsed.items[2]
    assert explicit_item.quantity == 5.0
    assert explicit_item.qty_unit == "SET"
    assert explicit_item.unit_price_basis == "SET"
    assert explicit_item.total_amount == 1000.0


def test_table_legacy_and_shifted_rows_no_defaults():
    xlsx = _build_invoice_workbook(
        rows=[
            # Legacy layout with blank basis (col13) and blank qty/unit
            _make_row(1, "8415100000", "Legacy blank basis", None, "", unit_price=25.0, col13=None, col14=None, col15=None),
            # Shifted row: col13 is blank (non-numeric) while col14 & col15 are numeric
            _make_row(2, "8415100001", "Shifted blank basis", "", None, unit_price=40.0, col13="", col14=120.0, col15=100.0),
        ],
        use_table=True,
        new_layout=False,
    )

    parsed = parse_standard_invoice_excel_bytes(xlsx)
    assert len(parsed.items) == 2

    for item in parsed.items:
        assert item.quantity == 0.0
        assert item.qty_unit == ""
        assert item.unit_price_basis == ""


def test_fallback_scan_new_and_legacy_rows_no_defaults():
    xlsx_new = _build_invoice_workbook(
        rows=[
            _make_row(1, "3920620000", "Fallback new blank", None, None, unit_price=75.0),
            _make_row(2, "9403100000", "Fallback new explicit", 4, "CTN", unit_price=50.0, col13=20, col14=18, col15="KGM"),
        ],
        use_table=False,
        new_layout=True,
    )
    parsed_new = parse_standard_invoice_excel_bytes(xlsx_new)
    assert len(parsed_new.items) == 2
    assert parsed_new.items[0].quantity == 0.0
    assert parsed_new.items[0].qty_unit == ""
    assert parsed_new.items[0].unit_price_basis == ""
    assert parsed_new.items[0].total_amount == 0.0
    assert parsed_new.items[1].quantity == 4.0
    assert parsed_new.items[1].qty_unit == "CTN"
    assert parsed_new.items[1].unit_price_basis == "CTN"
    assert parsed_new.items[1].total_amount == 200.0

    xlsx_legacy = _build_invoice_workbook(
        rows=[
            _make_row(1, "8415100000", "Fallback legacy blank", None, None, unit_price=10.0, col13=None, col14=None, col15=None),
            _make_row(2, "8415100001", "Fallback shifted blank", None, "   ", unit_price=10.0, col13="   ", col14=50.0, col15=45.0),
        ],
        use_table=False,
        new_layout=False,
    )
    parsed_legacy = parse_standard_invoice_excel_bytes(xlsx_legacy)
    assert len(parsed_legacy.items) == 2
    for item in parsed_legacy.items:
        assert item.quantity == 0.0
        assert item.qty_unit == ""
        assert item.unit_price_basis == ""
        assert item.total_amount == 0.0
