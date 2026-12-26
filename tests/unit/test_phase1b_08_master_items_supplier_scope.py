"""Phase 1B-08: Scope sync_po_items lookup to (supplier_id, normalized_code) (synthetic data)."""
from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from modules.master_items.repository import ItemSupplierCatalogRepository
from modules.master_items.service import MasterItemService


def _make_po(supplier_id: int, lines: list[SimpleNamespace], po_id: int = 101):
    return SimpleNamespace(
        po_id=po_id,
        supplier_id=supplier_id,
        currency=SimpleNamespace(currency_code="USD"),
        exchange_rate=1.0,
        order_date=None,
        import_file_id=None,
        line_items=lines,
    )


def test_normalize_code_strips_punctuation_and_case():
    assert ItemSupplierCatalogRepository._normalize_code("  ab-123.c ") == "AB123C"


def test_sync_po_items_blocks_cross_supplier_merge():
    db = MagicMock()
    line = SimpleNamespace(master_item_id=None, item_code="SHARED-01", unit_price=99.0, quantity=5.0)
    po = _make_po(supplier_id=2, lines=[line])

    other_supplier_item = SimpleNamespace(item_id=10, description_en="Supplier 1 item")
    with (
        patch.object(ItemSupplierCatalogRepository, "find_by_supplier_and_code", return_value=[]),
        patch("modules.master_items.service.MasterItemRepository.get_by_code", return_value=other_supplier_item),
        patch.object(ItemSupplierCatalogRepository, "has_other_supplier_link", return_value=True),
    ):
        MasterItemService.sync_po_items(db, po)

    assert line.master_item_id is None
    db.add.assert_not_called()


def test_sync_po_items_skips_ambiguous_multiple_variants_under_one_model():
    db = MagicMock()
    line = SimpleNamespace(master_item_id=None, item_code="MOD-500", unit_price=40.0, quantity=10.0)
    po = _make_po(supplier_id=1, lines=[line])

    variant_a = SimpleNamespace(item_id=11)
    variant_b = SimpleNamespace(item_id=12)
    with patch.object(ItemSupplierCatalogRepository, "find_by_supplier_and_code", return_value=[variant_a, variant_b]):
        MasterItemService.sync_po_items(db, po)

    assert line.master_item_id is None
    db.add.assert_not_called()


def test_sync_po_items_links_unique_supplier_catalog_match_without_duplicate_po_overwrite():
    db = MagicMock()
    l1 = SimpleNamespace(master_item_id=None, item_code="MOD-700", unit_price=10.0, quantity=2.0)
    l2 = SimpleNamespace(master_item_id=None, item_code="mod 700", unit_price=20.0, quantity=3.0)
    po = _make_po(supplier_id=1, lines=[l1, l2])

    item = SimpleNamespace(item_id=77, description_en="Synthetic Item")
    with (
        patch.object(ItemSupplierCatalogRepository, "find_by_supplier_and_code", return_value=[SimpleNamespace(item_id=77)]),
        patch("modules.master_items.service.MasterItemRepository.get_by_id", return_value=item),
    ):
        MasterItemService.sync_po_items(db, po)

    # Both lines linked to the unique supplier match, but neither overwrites catalog price because PO has 2 variants.
    assert l1.master_item_id == 77
    assert l2.master_item_id == 77
    db.add.assert_not_called()
