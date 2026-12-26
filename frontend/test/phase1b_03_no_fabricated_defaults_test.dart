import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/features/purchase_orders/widgets/po_form/po_form_extractor.dart';
import 'package:frontend/features/purchase_orders/widgets/po_form/po_form_state.dart';

void main() {
  group('Phase 1B-03 Remove Fabricated PO Defaults', () {
    test('parseFlexDate returns null on missing or invalid date instead of DateTime.now()', () {
      expect(PoFormExtractor.parseFlexDate(null), isNull);
      expect(PoFormExtractor.parseFlexDate(''), isNull);
      expect(PoFormExtractor.parseFlexDate('not-a-date'), isNull);
      expect(PoFormExtractor.parseFlexDate('99/99/2026'), isNull);
      expect(PoFormExtractor.parseFlexDate('2026-05-10'), DateTime(2026, 5, 10));
    });

    test('PoFormInitialState does not invent placeholder items or Euro pallet packing rows', () {
      final state = PoFormInitialState.create(
        po: null,
        cloneFromPo: null,
        ext: null,
        defaultCompanyId: null,
        defaultSupplierId: null,
      );

      expect(state.items, isEmpty);
      expect(state.packingItems, isEmpty);
    });
  });
}
