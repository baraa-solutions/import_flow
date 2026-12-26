import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/features/purchase_orders/models/purchase_order_model.dart';
import 'package:frontend/features/purchase_orders/widgets/po_form/po_form_extractor.dart';
import 'package:frontend/features/purchase_orders/widgets/po_form/po_form_row_cloner.dart';

void main() {
  group('PoFormExtractor Two-Pass & Deduplication Tests', () {
    test('Deduplicates items by canonical item_code and reconciles packing specs', () {
      final ext = {
        'po_number': 'YH20260730-6',
        'items': [
          {'item_code': 'YH-652', 'quantity': 100.0, 'unit_price': 60.7, 'total_price': 6070.0, 'hs_code': '5602290000'},
          {'item_code': 'YH-644', 'quantity': 100.0, 'unit_price': 60.7, 'total_price': 6070.0, 'hs_code': '5602290000'},
          {'item_code': 'YH-610', 'quantity': 120.0, 'unit_price': 60.7, 'total_price': 7284.0, 'hs_code': '5602290000'},
          {'item_code': 'YH-612', 'quantity': 100.0, 'unit_price': 60.7, 'total_price': 6070.0, 'hs_code': '5602290000'},
          {'item_code': 'YH-646', 'quantity': 100.0, 'unit_price': 60.7, 'total_price': 6070.0, 'hs_code': '5602290000'},
          {'item_code': 'YH-656', 'quantity': 100.0, 'unit_price': 60.7, 'total_price': 6070.0, 'hs_code': '5602290000'},
          {'item_code': 'YH-658', 'quantity': 100.0, 'unit_price': 60.7, 'total_price': 6070.0, 'hs_code': '5602290000'},
          // Duplicated items from packing list section scan
          {'item_code': 'YH-652', 'quantity': 100.0, 'unit_price': 60.7, 'total_price': 6070.0},
          {'item_code': 'YH-644', 'quantity': 100.0, 'unit_price': 60.7, 'total_price': 6070.0},
          {'item_code': 'YH-610', 'quantity': 120.0, 'unit_price': 60.7, 'total_price': 7284.0},
          {'item_code': 'YH-612', 'quantity': 100.0, 'unit_price': 60.7, 'total_price': 6070.0},
          {'item_code': 'YH-646', 'quantity': 100.0, 'unit_price': 60.7, 'total_price': 6070.0},
          {'item_code': 'YH-656', 'quantity': 100.0, 'unit_price': 60.7, 'total_price': 6070.0},
        ],
        'packing_list_items': [
          {'item_code': 'YH-652', 'qty_pkg': 20.0, 'qty_pcs': 100.0, 'total_gross_weight_kg': 1459.7, 'total_net_weight_kg': 1400.0, 'total_cbm': 9.17},
          {'item_code': 'YH-644', 'qty_pkg': 20.0, 'qty_pcs': 100.0, 'total_gross_weight_kg': 1459.7, 'total_net_weight_kg': 1400.0, 'total_cbm': 9.17},
          {'item_code': 'YH-610', 'qty_pkg': 24.0, 'qty_pcs': 120.0, 'total_gross_weight_kg': 1751.7, 'total_net_weight_kg': 1680.0, 'total_cbm': 11.00},
          {'item_code': 'YH-612', 'qty_pkg': 20.0, 'qty_pcs': 100.0, 'total_gross_weight_kg': 1459.7, 'total_net_weight_kg': 1400.0, 'total_cbm': 9.17},
          {'item_code': 'YH-646', 'qty_pkg': 20.0, 'qty_pcs': 100.0, 'total_gross_weight_kg': 1459.7, 'total_net_weight_kg': 1400.0, 'total_cbm': 9.17},
          {'item_code': 'YH-656', 'qty_pkg': 20.0, 'qty_pcs': 100.0, 'total_gross_weight_kg': 1459.7, 'total_net_weight_kg': 1400.0, 'total_cbm': 9.17},
          {'item_code': 'YH-658', 'qty_pkg': 20.0, 'qty_pcs': 100.0, 'total_gross_weight_kg': 1459.7, 'total_net_weight_kg': 1400.0, 'total_cbm': 9.17},
        ],
      };

      final result = PoFormExtractor.extract(
        ext: ext,
        targetTab: 'all',
        companies: [],
        suppliers: [],
        incoterms: [],
        currencies: [],
        tariffs: [],
        existingItems: [],
      );

      // Phase 1B-02 / DEC-EXT-02: preserve all 13 declared rows (no silent collapse by item_code alone)
      expect(result.items?.length, 13);

      final totalQty = result.items!.fold<double>(0.0, (acc, it) => acc + it.quantity);
      expect(totalQty, 1340.0);

      final totalAmount = result.items!.fold<double>(0.0, (acc, it) => acc + it.totalPrice);
      expect(totalAmount, 81338.0);

      // Ambiguous duplicate codes (baseCounts == 2) are NOT auto-attached packing metrics
      final yh610Rows = result.items!.where((it) => it.itemCode == 'YH-610').toList();
      expect(yh610Rows.length, 2);
      expect(yh610Rows.every((it) => it.grossWeightKg == 0.0 && it.totalCbm == 0.0), isTrue);

      final yh652Rows = result.items!.where((it) => it.itemCode == 'YH-652').toList();
      expect(yh652Rows.length, 2);
      expect(yh652Rows.every((it) => it.grossWeightKg == 0.0 && it.totalCbm == 0.0), isTrue);

      // Unambiguous unique code (YH-658, 1:1 match) still reconciles packing metrics accurately
      final yh658 = result.items!.firstWhere((it) => it.itemCode == 'YH-658');
      expect(yh658.grossWeightKg, 1459.7);
      expect(yh658.netWeightKg, 1400.0);
      expect(yh658.totalCbm, 9.17);
      expect(yh658.cbmPerUnit, closeTo(9.17 / 100.0, 1e-4));
    });

    test('reconcileLineItems updates existing items by itemCode without duplicate appending', () {
      final existing = [
        POLineItemModel(itemCode: 'YH-652', descriptionAr: 'لوح صوتي 652', quantity: 100.0, unitPrice: 60.7),
        POLineItemModel(itemCode: 'YH-644', descriptionAr: 'لوح صوتي 644', quantity: 100.0, unitPrice: 60.7),
      ];

      final extractedWithPackaging = [
        POLineItemModel(
          itemCode: 'YH-652',
          descriptionAr: 'لوح صوتي 652',
          quantity: 100.0,
          unitPrice: 60.7,
          grossWeightKg: 1459.7,
          netWeightKg: 1400.0,
          cbmPerUnit: 0.0917,
          totalCbm: 9.17,
        ),
        POLineItemModel(
          itemCode: 'YH-644',
          descriptionAr: 'لوح صوتي 644',
          quantity: 100.0,
          unitPrice: 60.7,
          grossWeightKg: 1459.7,
          netWeightKg: 1400.0,
          cbmPerUnit: 0.0917,
          totalCbm: 9.17,
        ),
        POLineItemModel(
          itemCode: 'YH-610',
          descriptionAr: 'لوح صوتي 610',
          quantity: 120.0,
          unitPrice: 60.7,
          grossWeightKg: 1751.7,
          netWeightKg: 1680.0,
        ),
      ];

      final reconciled = PoFormExtractor.reconcileLineItems(
        existing: existing,
        extracted: extractedWithPackaging,
        isFullInvoice: false,
      );

      // 2 updated existing items + 1 newly added item = 3 items total (no duplicates)
      expect(reconciled.length, 3);
      expect(reconciled[0].itemCode, 'YH-652');
      expect(reconciled[0].grossWeightKg, 1459.7);
      expect(reconciled[0].netWeightKg, 1400.0);
      expect(reconciled[1].itemCode, 'YH-644');
      expect(reconciled[1].grossWeightKg, 1459.7);
      expect(reconciled[2].itemCode, 'YH-610');
      expect(reconciled[2].grossWeightKg, 1751.7);
    });

    test('PoFormRowCloner creates clone with copy suffixes and drops itemId', () {
      final original = POLineItemModel(
        itemId: 42,
        itemCode: 'YH-652',
        descriptionAr: 'لوح صوتي',
        quantity: 100.0,
        unitPrice: 60.7,
      );

      final cloned = PoFormRowCloner.cloneLineItem(original);
      expect(cloned.itemId, isNull);
      expect(cloned.itemCode, 'YH-652-COPY');
      expect(cloned.descriptionAr.contains(' (Copy)'), isTrue);
    });
  });
}
