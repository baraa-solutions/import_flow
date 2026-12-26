"""
Synthetic unit tests for DEC-EXT-05 / TASK-EXTRACT-002 Item 06 — CargoX Export Safety.

Covers:
1. 720 PCS in 72 Cartons exported and re-read in normal and reversed row order
   (including identical unit prices and reconciled-session source-row binding).
2. Same HS code with different qty_unit (PCS vs Carton) stays separate in invoice
   grouping, extraction grouping, and packing-list _structure_by_hs_code; Excel
   totals rows never hardcode "PCS" or sum incompatible units.
3. Same HS code and qty_unit with different country_of_origin stays separate
   (while equivalent origin aliases like "China" and "CN" normalize together).
4. Missing required data (no items, HS code, origin, price, weights, unit,
   description) fails closed with HTTP 422 without emitting fabricated fallbacks
   ("940310", "IT", "SET", 1000.0, 100.0, 90.0, "Standard Commercial Goods").
"""

from datetime import date
import io
from types import SimpleNamespace

import openpyxl
import pytest
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from database.database import Base
from modules.cargox.cargox_document_service import (
    CargoXExtractionEngine,
    CargoXStandardInvoiceService,
)
from modules.cargox.dual_extraction_service import PackingListExtractionEngine
from modules.cargox.excel_invoice_service import (
    generate_customs_packing_list_excel_bytes,
    generate_standard_invoice_excel_bytes,
    normalize_cargox_qty_unit,
    parse_standard_invoice_excel_bytes,
)
from modules.cargox.excel_packing_list_service import generate_packing_list_excel_bytes
from modules.cargox.schemas import (
    ExtractionRequest,
    PackingListLineItem,
    PackingListPayload,
    StandardInvoiceLineItem,
    StandardInvoicePayload,
)
from modules.customs_tariff.model import CustomsTariff
from modules.import_companies.model import ImportCompany
from modules.import_documentation.model import POPackingReconciliationSession
from modules.import_files.model import ImportFile
from modules.purchase_orders.model import POLineItem, PurchaseOrder
from modules.suppliers.model import Supplier


FABRICATED_SENTINELS = (
    "940310",
    "Standard Commercial Goods",
    "Imported Goods",
)


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


def _seed_base_entities(
    db,
    *,
    file_id: int = 1,
    supplier_country_code: str | None = "CN",
    estimated_cost: float | None = 9999.0,
):
    company = ImportCompany(
        company_id=file_id,
        importer_name="Sorour Import Test Co.",
        address="10 Nile St, Cairo",
        country="Egypt",
        importer_id=f"IMP-{file_id}",
        importer_id_expiry=date(2030, 1, 1),
        vat_id=f"VAT-{file_id}",
        vat_id_expiry=date(2030, 1, 1),
        registration_number=f"CR-{file_id}",
        registration_expiry=date(2030, 1, 1),
    )
    supplier = Supplier(
        supplier_id=file_id,
        supplier_code=f"SUP-{file_id}",
        company_name="Synthetic Exporter Ltd",
        supplier_type="Manufacturer",
        registration_type="Commercial Registration",
        foreign_exporter_id=f"EXP-{file_id}",
        foreign_exporter_country="China" if supplier_country_code == "CN" else "",
        foreign_exporter_country_code=supplier_country_code or "",
        address="1 Export Park, Shanghai",
    )
    imp_file = ImportFile(
        import_file_id=file_id,
        import_file_code=f"IMP-2026-S{file_id:03d}",
        company_id=file_id,
        company_name=company.importer_name,
        supplier_id=file_id,
        supplier_name=supplier.company_name,
        acid_number="7595528271020210010",
        estimated_cost=estimated_cost,
        estimated_cost_currency="USD",
        incoterm_code="FOB",
        port_of_loading="CNSHA",
        port_of_discharge="EGALY",
    )
    db.add_all([company, supplier, imp_file])
    db.flush()
    return company, supplier, imp_file


def _seed_tariff(db, hs_code: str, description: str = "Synthetic Tariff") -> CustomsTariff:
    existing = db.query(CustomsTariff).filter(CustomsTariff.hs_code == hs_code).first()
    if existing:
        return existing
    tariff = CustomsTariff(hs_code=hs_code, hs_description=description, is_active=True)
    db.add(tariff)
    db.flush()
    return tariff


def _seed_po(db, *, file_id: int = 1, po_id: int = 1, gross: float = 0.0, net: float = 0.0) -> PurchaseOrder:
    po = PurchaseOrder(
        po_id=po_id,
        po_number=f"PO-SYN-{po_id:03d}",
        proforma_invoice_number=f"INV-SYN-{po_id:03d}",
        import_file_id=file_id,
        project_id=1,
        company_id=file_id,
        supplier_id=file_id,
        incoterm_id=1,
        currency_id=1,
        order_date=date(2026, 8, 1),
        total_amount_fob=0.0,
        total_gross_weight_kg=gross,
        total_net_weight_kg=net,
        is_active=True,
    )
    db.add(po)
    db.flush()
    return po


def _assert_no_fabricated_values(exc_info):
    assert exc_info.value.status_code == 422
    detail_text = str(exc_info.value.detail)
    for sentinel in FABRICATED_SENTINELS:
        assert sentinel not in detail_text
    assert '"IT"' not in detail_text
    assert "1000.0" not in detail_text
    assert "100.0" not in detail_text
    assert "90.0" not in detail_text


# ---------------------------------------------------------------------------
# 1. 720 PCS in 72 Cartons — normal order AND reversed row order + re-read
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("reversed_order", [False, True])
@pytest.mark.parametrize("same_unit_price", [False, True])
def test_720_pcs_and_72_cartons_roundtrip_order_independent(db_session, reversed_order, same_unit_price):
    _seed_base_entities(db_session, file_id=1)
    tariff = _seed_tariff(db_session, "85044000", "Power Converters")
    _seed_po(db_session, file_id=1, po_id=1)

    pcs_price = 10.0
    ctn_price = 10.0 if same_unit_price else 100.0

    row_pcs = POLineItem(
        po_id=1,
        item_code="ITM-PCS",
        tariff_id=tariff.tariff_id,
        main_description="Acoustic Panel Pieces",
        description_en="Acoustic Panel Pieces",
        quantity=720.0,
        unit_of_measure="PCS",
        unit_price=pcs_price,
        total_price=720.0 * pcs_price,
        gross_weight_kg=360.0,
        net_weight_kg=320.0,
        country_of_origin="CN",
    )
    row_ctn = POLineItem(
        po_id=1,
        item_code="ITM-CTN",
        tariff_id=tariff.tariff_id,
        main_description="Acoustic Panel Cartons",
        description_en="Acoustic Panel Cartons",
        quantity=72.0,
        unit_of_measure="Carton",
        unit_price=ctn_price,
        total_price=72.0 * ctn_price,
        gross_weight_kg=360.0,
        net_weight_kg=320.0,
        country_of_origin="CN",
    )
    ordered_rows = [row_ctn, row_pcs] if reversed_order else [row_pcs, row_ctn]
    db_session.add_all(ordered_rows)
    db_session.commit()

    # Build snapshot, export Excel, re-read Excel
    snapshot = CargoXStandardInvoiceService.build_system_snapshot(db_session, 1)
    assert len(snapshot.items) == 2

    excel_bytes = generate_standard_invoice_excel_bytes(snapshot)
    parsed = parse_standard_invoice_excel_bytes(excel_bytes)
    assert len(parsed.items) == 2

    expected = {
        ("PCS", 720.0, pcs_price, "PCS", "CN", round(720.0 * pcs_price, 2)),
        ("Carton", 72.0, ctn_price, "Carton", "CN", round(72.0 * ctn_price, 2)),
    }
    actual_snapshot = {
        (it.qty_unit, it.quantity, it.unit_price, it.unit_price_basis, it.country_of_origin, it.total_amount)
        for it in snapshot.items
    }
    actual_parsed = {
        (it.qty_unit, it.quantity, it.unit_price, it.unit_price_basis, it.country_of_origin, it.total_amount)
        for it in parsed.items
    }
    assert actual_snapshot == expected
    assert actual_parsed == expected

    # Multi-path extraction engine (by_hs_code and by_price_group)
    for grouping_mode in ("by_hs_code", "by_price_group"):
        ext = CargoXExtractionEngine.extract(
            db_session,
            1,
            ExtractionRequest(mode="all_consolidated", grouping_mode=grouping_mode),
        )
        ext_items = ext.results[0].payload.items
        assert len(ext_items) == 2
        actual_ext = {
            (it.qty_unit, it.quantity, it.unit_price, it.unit_price_basis, it.country_of_origin, it.total_amount)
            for it in ext_items
        }
        assert actual_ext == expected


def test_reconciled_row_keeps_qty_unit_and_price_basis_from_same_source_row(db_session):
    _seed_base_entities(db_session, file_id=1)
    tariff = _seed_tariff(db_session, "5602290000", "Acoustic Felt")
    _seed_po(db_session, file_id=1, po_id=1)

    po_item = POLineItem(
        po_id=1,
        item_code="YH-625",
        tariff_id=tariff.tariff_id,
        main_description="Acoustic Panel 9mm",
        quantity=72.0,
        unit_of_measure="Carton",
        unit_price=100.0,
        total_price=7200.0,
        gross_weight_kg=500.0,
        net_weight_kg=450.0,
        country_of_origin="CN",
    )
    db_session.add(po_item)
    db_session.flush()

    rec_session = POPackingReconciliationSession(
        session_code="REC-DEC-EXT-05",
        import_file_id=1,
        reconciled_invoice_items=[
            {
                "po_item_id": po_item.item_id,
                "item_code": "YH-625",
                "hs_code": "5602290000",
                "description": "Acoustic Panel 9mm",
                "final_quantity": 720.0,
                "unit_of_measure": "PCS",
                "final_unit_price": 10.0,
                "unit_price_basis": "PCS",
                "country_of_origin": "CN",
                "final_gross_weight_kg": 500.0,
                "final_net_weight_kg": 450.0,
            }
        ],
        is_active=True,
    )
    db_session.add(rec_session)
    db_session.commit()

    snapshot = CargoXStandardInvoiceService.build_system_snapshot(db_session, 1)
    assert len(snapshot.items) == 1
    item = snapshot.items[0]
    assert item.quantity == 720.0
    assert item.qty_unit == "PCS"
    assert item.unit_price == 10.0
    assert item.unit_price_basis == "PCS"

    ext = CargoXExtractionEngine.extract(
        db_session, 1, ExtractionRequest(mode="all_consolidated", grouping_mode="by_price_group")
    )
    ext_item = ext.results[0].payload.items[0]
    assert ext_item.quantity == 720.0
    assert ext_item.qty_unit == "PCS"
    assert ext_item.unit_price == 10.0
    assert ext_item.unit_price_basis == "PCS"


def test_reconciled_row_with_qty_but_missing_unit_fails_closed_instead_of_borrowing_po_unit(db_session):
    _seed_base_entities(db_session, file_id=1)
    tariff = _seed_tariff(db_session, "5602290000", "Acoustic Felt")
    _seed_po(db_session, file_id=1, po_id=1)

    po_item = POLineItem(
        po_id=1,
        item_code="YH-625",
        tariff_id=tariff.tariff_id,
        main_description="Acoustic Panel 9mm",
        quantity=72.0,
        unit_of_measure="Carton",
        unit_price=100.0,
        total_price=7200.0,
        gross_weight_kg=500.0,
        net_weight_kg=450.0,
        country_of_origin="CN",
    )
    db_session.add(po_item)
    db_session.flush()

    rec_session = POPackingReconciliationSession(
        session_code="REC-NO-UNIT",
        import_file_id=1,
        reconciled_invoice_items=[
            {
                "po_item_id": po_item.item_id,
                "item_code": "YH-625",
                "hs_code": "5602290000",
                "description": "Acoustic Panel 9mm",
                "final_quantity": 720.0,
                "final_unit_price": 10.0,
                "country_of_origin": "CN",
                "final_gross_weight_kg": 500.0,
                "final_net_weight_kg": 450.0,
            }
        ],
        is_active=True,
    )
    db_session.add(rec_session)
    db_session.commit()

    with pytest.raises(HTTPException) as exc_info:
        CargoXStandardInvoiceService.build_system_snapshot(db_session, 1)
    _assert_no_fabricated_values(exc_info)
    assert "qty_unit" in str(exc_info.value.detail)


# ---------------------------------------------------------------------------
# 2. Packing list grouping & totals row unit safety
# ---------------------------------------------------------------------------

def test_packing_list_structure_by_hs_code_separates_units_and_origins():
    raw_items = [
        {
            "hs_code": "5602290000",
            "description": "Felt Panels PCS",
            "quantity": 720.0,
            "qty_unit": "PCS",
            "country_of_origin": "CN",
            "net_weight_kg": 300.0,
            "gross_weight_kg": 340.0,
        },
        {
            "hs_code": "5602.29.0000",
            "description": "Felt Panels Cartons",
            "quantity": 72.0,
            "qty_unit": "Carton",
            "country_of_origin": "CN",
            "net_weight_kg": 300.0,
            "gross_weight_kg": 340.0,
        },
        {
            "hs_code": "5602290000",
            "description": "Felt Panels DE",
            "quantity": 100.0,
            "qty_unit": "PCS",
            "country_of_origin": "DE",
            "net_weight_kg": 80.0,
            "gross_weight_kg": 90.0,
        },
        {
            "hs_code": "5602.29.0000",
            "description": "Felt Panels CN Extra",
            "quantity": 80.0,
            "qty_unit": "pcs",
            "country_of_origin": "China",
            "net_weight_kg": 40.0,
            "gross_weight_kg": 45.0,
        },
    ]

    result = PackingListExtractionEngine._structure_by_hs_code(raw_items)
    assert len(result) == 3

    qty_by_desc = {it.description: (it.quantity, it.qty_unit) for it in result}
    assert qty_by_desc["Felt Panels PCS"] == (800.0, "PCS")  # 720 PCS + 80 pcs same origin CN
    assert qty_by_desc["Felt Panels Cartons"] == (72.0, "Carton")
    assert qty_by_desc["Felt Panels DE"] == (100.0, "PCS")


def test_customs_packing_list_excel_totals_row_unit_safety():
    mixed_payload = StandardInvoicePayload(
        seller_name="Seller",
        buyer_name="Buyer",
        acid_number="7595528271020210010",
        items=[
            StandardInvoiceLineItem(
                index=1,
                hs_code="5602290000",
                country_of_origin="CN",
                description="Item PCS",
                quantity=720.0,
                qty_unit="PCS",
                unit_price=10.0,
                unit_price_basis="PCS",
                net_weight_kg=300.0,
                gross_weight_kg=340.0,
                total_amount=7200.0,
            ),
            StandardInvoiceLineItem(
                index=2,
                hs_code="5602290000",
                country_of_origin="CN",
                description="Item Carton",
                quantity=72.0,
                qty_unit="Carton",
                unit_price=100.0,
                unit_price_basis="Carton",
                net_weight_kg=300.0,
                gross_weight_kg=340.0,
                total_amount=7200.0,
            ),
        ],
    )
    wb_mixed = openpyxl.load_workbook(
        io.BytesIO(generate_customs_packing_list_excel_bytes(mixed_payload)),
        data_only=False,
    )
    ws_mixed = wb_mixed.active
    assert ws_mixed["H12"].value == "MIXED"
    assert ws_mixed["H12"].value != "PCS"
    assert ws_mixed["G12"].value in (None, "")

    uniform_payload = mixed_payload.model_copy(
        update={
            "items": [
                mixed_payload.items[1].model_copy(update={"index": 1}),
                mixed_payload.items[1].model_copy(update={"index": 2, "quantity": 28.0}),
            ]
        }
    )
    wb_uniform = openpyxl.load_workbook(
        io.BytesIO(generate_customs_packing_list_excel_bytes(uniform_payload)),
        data_only=False,
    )
    ws_uniform = wb_uniform.active
    assert ws_uniform["H12"].value == "Carton"
    assert ws_uniform["G12"].value == "=SUM(G10:G11)"

    missing_unit_item = mixed_payload.items[0].model_copy(update={"qty_unit": ""})
    missing_unit_payload = mixed_payload.model_copy(update={"items": [missing_unit_item]})
    wb_missing = openpyxl.load_workbook(
        io.BytesIO(generate_customs_packing_list_excel_bytes(missing_unit_payload)),
        data_only=False,
    )
    ws_missing = wb_missing.active
    assert ws_missing["H11"].value in (None, "")
    assert ws_missing["G11"].value in (None, "")


def test_excel_packing_list_service_does_not_default_missing_unit_to_pcs():
    from modules.cargox.excel_packing_list_service import _render_item_row

    empty_unit_item = PackingListLineItem(
        line_number=1,
        package_ref="PKG-01",
        hs_code="5602290000",
        description="Empty Unit Row",
        quantity=10.0,
        qty_unit="",
        net_weight_kg=100.0,
        gross_weight_kg=110.0,
    )
    none_unit_row = SimpleNamespace(
        hs_code="5602290000",
        description="None Unit Row",
        manufacturer="Mfg",
        quantity=20.0,
        qty_unit=None,
        net_weight_kg=100.0,
        gross_weight_kg=110.0,
        package_ref="PKG-02",
    )

    wb = openpyxl.Workbook()
    ws = wb.active
    _render_item_row(ws, row=1, row_num=1, itm=empty_unit_item, fill_color="FFFFFF")
    _render_item_row(ws, row=2, row_num=2, itm=none_unit_row, fill_color="FFFFFF")
    assert ws.cell(row=1, column=6).value in (None, "")
    assert ws.cell(row=2, column=6).value in (None, "")

    real_payload = PackingListPayload(
        seller_name="Seller",
        buyer_name="Buyer",
        total_packages=1,
        total_net_weight_kg=100.0,
        total_gross_weight_kg=110.0,
        items=[empty_unit_item],
    )
    wb_full = openpyxl.load_workbook(
        io.BytesIO(generate_packing_list_excel_bytes(real_payload)),
        data_only=False,
    )
    ws_full = wb_full.active
    assert ws_full.cell(row=12, column=6).value in (None, "")


# ---------------------------------------------------------------------------
# 3. Same HS code & unit, different country_of_origin stays separate
# ---------------------------------------------------------------------------

def test_same_hs_and_unit_different_origin_stays_separate(db_session):
    _seed_base_entities(db_session, file_id=1)
    tariff = _seed_tariff(db_session, "85044000", "Power Converters")
    _seed_po(db_session, file_id=1, po_id=1)

    db_session.add_all([
        POLineItem(
            po_id=1,
            item_code="CN-1",
            tariff_id=tariff.tariff_id,
            main_description="Converter CN",
            quantity=100.0,
            unit_of_measure="PCS",
            unit_price=50.0,
            total_price=5000.0,
            gross_weight_kg=100.0,
            net_weight_kg=90.0,
            country_of_origin="CN",
        ),
        POLineItem(
            po_id=1,
            item_code="DE-1",
            tariff_id=tariff.tariff_id,
            main_description="Converter DE",
            quantity=50.0,
            unit_of_measure="PCS",
            unit_price=50.0,
            total_price=2500.0,
            gross_weight_kg=60.0,
            net_weight_kg=55.0,
            country_of_origin="DE",
        ),
        POLineItem(
            po_id=1,
            item_code="CN-2",
            tariff_id=tariff.tariff_id,
            main_description="Converter China Alias",
            quantity=25.0,
            unit_of_measure="pcs",
            unit_price=50.0,
            total_price=1250.0,
            gross_weight_kg=25.0,
            net_weight_kg=22.0,
            country_of_origin="China",
        ),
    ])
    db_session.commit()

    snapshot = CargoXStandardInvoiceService.build_system_snapshot(db_session, 1)
    assert len(snapshot.items) == 2
    by_origin = {it.country_of_origin: it.quantity for it in snapshot.items}
    assert by_origin == {"CN": 125.0, "DE": 50.0}

    for mode in ("by_hs_code", "by_price_group"):
        ext = CargoXExtractionEngine.extract(
            db_session,
            1,
            ExtractionRequest(mode="all_consolidated", grouping_mode=mode),
        )
        items = ext.results[0].payload.items
        assert len(items) == 2
        assert {it.country_of_origin: it.quantity for it in items} == {"CN": 125.0, "DE": 50.0}


def test_normalize_cargox_qty_unit_never_invents_default():
    assert normalize_cargox_qty_unit(None) == ""
    assert normalize_cargox_qty_unit("") == ""
    assert normalize_cargox_qty_unit("   ") == ""
    assert normalize_cargox_qty_unit("pcs") == "PCS"
    assert normalize_cargox_qty_unit("Carton") == "CTN"
    assert normalize_cargox_qty_unit("CTN") == "CTN"


# ---------------------------------------------------------------------------
# 4. Missing required data fails closed (no fabricated fallbacks)
# ---------------------------------------------------------------------------

def test_no_line_items_fails_closed_without_fabricating_goods(db_session):
    _seed_base_entities(db_session, file_id=1, supplier_country_code=None, estimated_cost=1000.0)
    db_session.commit()

    with pytest.raises(HTTPException) as snap_exc:
        CargoXStandardInvoiceService.build_system_snapshot(db_session, 1)
    _assert_no_fabricated_values(snap_exc)
    assert "line_items" in str(snap_exc.value.detail)

    with pytest.raises(HTTPException) as ext_exc:
        CargoXExtractionEngine.extract(db_session, 1, ExtractionRequest())
    _assert_no_fabricated_values(ext_exc)
    assert "line_items" in str(ext_exc.value.detail)


@pytest.mark.parametrize(
    "missing_field,overrides",
    [
        ("hs_code", {"tariff_id": None}),
        ("country_of_origin", {"country_of_origin": None}),
        ("unit_price", {"unit_price": 0.0}),
        ("gross_weight_kg", {"gross_weight_kg": 0.0, "net_weight_kg": 0.0}),
        ("qty_unit", {"unit_of_measure": ""}),
        ("description", {"main_description": None, "description_ar": None, "description_en": None}),
    ],
)
def test_missing_required_po_line_fields_fail_closed(db_session, missing_field, overrides):
    _seed_base_entities(db_session, file_id=1, supplier_country_code="CN")
    tariff = _seed_tariff(db_session, "85044000", "Power Converters")
    _seed_po(db_session, file_id=1, po_id=1, gross=0.0, net=0.0)

    item_kwargs = {
        "po_id": 1,
        "item_code": "MISS-01",
        "tariff_id": tariff.tariff_id,
        "main_description": "Valid Description",
        "description_ar": "وصف صالح",
        "description_en": "Valid Description",
        "quantity": 10.0,
        "unit_of_measure": "PCS",
        "unit_price": 25.0,
        "total_price": 250.0,
        "gross_weight_kg": 50.0,
        "net_weight_kg": 45.0,
        "country_of_origin": "DE",
    }
    item_kwargs.update(overrides)
    db_session.add(POLineItem(**item_kwargs))
    db_session.commit()

    with pytest.raises(HTTPException) as snap_exc:
        CargoXStandardInvoiceService.build_system_snapshot(db_session, 1)
    _assert_no_fabricated_values(snap_exc)
    assert missing_field in str(snap_exc.value.detail)

    with pytest.raises(HTTPException) as ext_exc:
        CargoXExtractionEngine.extract(db_session, 1, ExtractionRequest())
    _assert_no_fabricated_values(ext_exc)
    assert missing_field in str(ext_exc.value.detail)


@pytest.mark.parametrize("missing_template", [False, True])
def test_generate_standard_invoice_excel_bytes_empty_items_fails_closed(
    tmp_path, monkeypatch, missing_template
):
    import modules.cargox.excel_invoice_service as eis

    if missing_template:
        missing_tpl = tmp_path / "missing_cargox_invoice_template.xlsx"
        monkeypatch.setattr(eis, "TEMPLATE_PATH", str(missing_tpl))
        monkeypatch.setattr(eis, "_warned_missing_template_paths", set(), raising=False)
        monkeypatch.setattr(eis, "app_base_dir", lambda: tmp_path)

    payload = StandardInvoicePayload(
        seller_name="Synthetic Exporter Ltd",
        buyer_name="Sorour Import Test Co.",
        invoice_number="INV-EMPTY-001",
        items=[],
    )

    with pytest.raises(HTTPException) as exc_info:
        generate_standard_invoice_excel_bytes(payload)

    _assert_no_fabricated_values(exc_info)
    detail = exc_info.value.detail
    assert isinstance(detail, dict)
    assert detail["code"] == "CARGOX_EXPORT_MISSING_REQUIRED_DATA"
    assert detail["missing_fields"] == ["line_items"]
    assert "SET" not in str(detail)
