import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/widgets/wht_subject_field.dart';
import 'package:frontend/features/external_service_providers/models/partner_model.dart';
import 'package:frontend/features/suppliers/models/supplier_model.dart';

void main() {
  test('WHT defaults from stored profile, foreign suppliers cannot submit true', () {
    for (final foreign in [true, false]) {
      final json = {'is_foreign': foreign, 'wht_subject': true};
      final supplier = SupplierModel.fromJson(json);
      final partner = PartnerModel.fromJson(json);
      expect(supplier.isForeign, foreign);
      expect(partner.isForeign, foreign);
      for (final map in [supplier.toJson(), partner.toJson()]) {
        expect(map['wht_subject'], !foreign);
        expect(map, isNot(contains('is_foreign')));
      }
    }
  });

  testWidgets('foreign lock wins over stale value, local input is editable',
      (tester) async {
    bool? changed;
    for (final foreign in [true, false]) {
      await tester.pumpWidget(MaterialApp(home: Scaffold(body: WhtSubjectField(
        value: true, isForeign: foreign, onChanged: (v) => changed = v,
      ))));
      final tile = tester.widget<CheckboxListTile>(find.byType(CheckboxListTile));
      expect(tile.value, !foreign);
      expect(tile.onChanged == null, foreign);
      await tester.tap(find.byType(CheckboxListTile));
      expect(changed, foreign ? isNull : isFalse);
    }
  });
}
