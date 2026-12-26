"""
Synthetic unit tests ensuring residual CargoX defaults preserve empty/missing
values instead of silently inventing 'PCS', 'PCE', or quantity 1.0.
"""

from types import SimpleNamespace

from modules.cargox import router as cargox_router
from modules.cargox.schemas import (
    PackingListLineItem,
    PalletItemInput,
    StandardInvoiceLineItem,
)


def test_standard_invoice_line_item_empty_defaults():
    item = StandardInvoiceLineItem(
        hs_code="3920620000",
        country_of_origin="CN",
        description="Synthetic Film",
    )

    assert item.quantity == 0.0
    assert item.qty_unit == ""
    assert item.unit_price_basis == ""

    # Must remain compatible with PackingListLineItem(qty_unit: str)
    pl_item = PackingListLineItem(
        line_number=1,
        package_ref="PKG-01",
        hs_code=item.hs_code,
        description=item.description,
        quantity=item.quantity,
        qty_unit=item.qty_unit,
        net_weight_kg=item.net_weight_kg,
        gross_weight_kg=item.gross_weight_kg,
    )
    assert pl_item.qty_unit == ""


def test_standard_invoice_line_item_preserves_explicit_values():
    item = StandardInvoiceLineItem(
        hs_code="9403100000",
        country_of_origin="IT",
        description="Synthetic Desk",
        quantity=10.0,
        qty_unit="SET",
        unit_price_basis="SET",
    )

    assert item.quantity == 10.0
    assert item.qty_unit == "SET"
    assert item.unit_price_basis == "SET"


def test_pallet_item_input_empty_qty_unit_default():
    item = PalletItemInput(
        hs_code="6303929000",
        description="Synthetic Curtain",
        quantity=50.0,
        net_weight_kg=10.0,
        gross_weight_kg=12.0,
    )

    assert item.qty_unit == ""

    explicit = PalletItemInput(
        hs_code="6303929000",
        description="Synthetic Curtain",
        quantity=50.0,
        qty_unit="CTN",
        net_weight_kg=10.0,
        gross_weight_kg=12.0,
    )
    assert explicit.qty_unit == "CTN"


def test_export_packing_list_preserves_missing_and_empty_qty_unit(monkeypatch):
    captured = {}
    synthetic_track = SimpleNamespace(
        track_code="TRK-SYNTH-001",
        packing_list_mode="all_detailed",
        customs_packing_list_data={
            "items": [
                {
                    "hs_code": "3920620000",
                    "description": "Missing qty_unit",
                    "quantity": 5,
                    "net_weight_kg": 1.0,
                    "gross_weight_kg": 1.2,
                },
                {
                    "hs_code": "3920620000",
                    "description": "None qty_unit",
                    "quantity": 6,
                    "qty_unit": None,
                    "net_weight_kg": 1.0,
                    "gross_weight_kg": 1.2,
                },
                {
                    "hs_code": "3920620000",
                    "description": "Empty qty_unit",
                    "quantity": 7,
                    "qty_unit": "",
                    "net_weight_kg": 1.0,
                    "gross_weight_kg": 1.2,
                },
                {
                    "hs_code": "3920620000",
                    "description": "Whitespace qty_unit",
                    "quantity": 8,
                    "qty_unit": "   ",
                    "net_weight_kg": 1.0,
                    "gross_weight_kg": 1.2,
                },
                {
                    "hs_code": "3920620000",
                    "description": "Explicit qty_unit",
                    "quantity": 9,
                    "qty_unit": "SET",
                    "net_weight_kg": 1.0,
                    "gross_weight_kg": 1.2,
                },
            ]
        },
        customs_invoice_data=None,
    )

    monkeypatch.setattr(
        cargox_router.CargoXStandardInvoiceService,
        "get_customs_track_by_id",
        lambda db, track_id: synthetic_track,
    )

    def _fake_generate(payload, structure, track_code, mode_label):
        captured["payload"] = payload
        return b"synthetic-xlsx"

    monkeypatch.setattr(
        cargox_router,
        "generate_packing_list_excel_bytes",
        _fake_generate,
    )

    resp = cargox_router.export_customs_track_packing_list_excel(
        track_id=1,
        structure="flat",
        db=None,
        current_user=SimpleNamespace(username="tester"),
    )

    assert resp.body == b"synthetic-xlsx"
    units = [itm.qty_unit for itm in captured["payload"].items]
    assert units == ["", "", "", "", "SET"]


def test_export_packing_list_invoice_fallback_preserves_missing_qty_unit(monkeypatch):
    captured = {}
    synthetic_track = SimpleNamespace(
        track_code="TRK-SYNTH-002",
        packing_list_mode="all_consolidated",
        customs_packing_list_data=None,
        customs_invoice_data={
            "items": [
                {
                    "hs_code": "3920620000",
                    "country_of_origin": "CN",
                    "description": "Invoice fallback item without unit",
                }
            ]
        },
    )

    monkeypatch.setattr(
        cargox_router.CargoXStandardInvoiceService,
        "get_customs_track_by_id",
        lambda db, track_id: synthetic_track,
    )

    def _fake_generate(payload, structure, track_code, mode_label):
        captured["payload"] = payload
        return b"synthetic-xlsx"

    monkeypatch.setattr(
        cargox_router,
        "generate_packing_list_excel_bytes",
        _fake_generate,
    )

    resp = cargox_router.export_customs_track_packing_list_excel(
        track_id=2,
        structure="by_hs_code",
        db=None,
        current_user=SimpleNamespace(username="tester"),
    )

    assert resp.body == b"synthetic-xlsx"
    assert len(captured["payload"].items) == 1
    assert captured["payload"].items[0].quantity == 0.0
    assert captured["payload"].items[0].qty_unit == ""
