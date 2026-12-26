import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/features/purchase_orders/models/purchase_order_model.dart';
import 'package:frontend/features/purchase_orders/widgets/po_form/po_form_extractor.dart';

void main() {
  group('Phase 1B-02 PO Duplicate Line Preservation', () {
    test('extract preserves duplicate rows with identical item_code, qty, and price', () {
      final ext = {
        'po_number': 'SYN-PO-100',
        'items': [
          {'item_code': 'SYN-A', 'quantity': 10.0, 'unit_price': 25.0, 'total_price': 250.0, 'description': 'Order 1'},
          {'item_code': 'SYN-A', 'quantity': 10.0, 'unit_price': 25.0, 'total_price': 250.0, 'description': 'Order 2'},
        ],
      };

      final result = PoFormExtractor.extract(
        ext: ext,
        targetTab: 'invoice',
        companies: [],
        suppliers: [],
        incoterms: [],
        currencies: [],
        tariffs: [],
        existingItems: [],
      );

      expect(result.items?.length, 2);
      expect(result.items![0].itemCode, 'SYN-A');
      expect(result.items![1].itemCode, 'SYN-A');
    });

    test('reconcileLineItems preserves duplicate rows instead of collapsing by itemCode', () {
      final existing = [
        POLineItemModel(itemCode: 'SYN-A', descriptionAr: 'Spec 1', quantity: 10, unitPrice: 25),
      ];
      final extracted = [
        POLineItemModel(itemCode: 'SYN-A', descriptionAr: 'Spec 1', quantity: 10, unitPrice: 25, grossWeightKg: 50),
        POLineItemModel(itemCode: 'SYN-A', descriptionAr: 'Spec 2', quantity: 10, unitPrice: 25, grossWeightKg: 60),
      ];

      final merged = PoFormExtractor.reconcileLineItems(
        existing: existing,
        extracted: extracted,
        isFullInvoice: false,
      );

      expect(merged.length, 3);
    });
  });
}
