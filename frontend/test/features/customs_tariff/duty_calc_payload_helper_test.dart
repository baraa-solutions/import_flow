import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/features/customs_tariff/widgets/duty_calculator/duty_calc_payload_helper.dart';
import 'package:frontend/features/customs_tariff/widgets/duty_calculator/duty_calc_sample_data.dart';
import 'package:frontend/features/customs_tariff/widgets/duty_calculator/duty_calculator_state.dart';

void main() {
  group('FIX-07 / ACC1-T11: tri-state is_exemption_conditions_met', () {
    test('buildLinesPayload preserves null, true, and false', () {
      final lines = <Map<String, dynamic>>[
        {
          'hs': TextEditingController(text: '8471.30.00'),
          'value': TextEditingController(text: '1000'),
          'inspection': TextEditingController(text: '0'),
          'origin': 'JO',
          'exemption': null,
          'is_exemption_conditions_met': null,
        },
        {
          'hs': TextEditingController(text: '8536.41.00'),
          'value': TextEditingController(text: '2000'),
          'inspection': TextEditingController(text: '0'),
          'origin': 'DE',
          'exemption': null,
          'is_exemption_conditions_met': true,
        },
        {
          'hs': TextEditingController(text: '8537.10.90'),
          'value': TextEditingController(text: '3000'),
          'inspection': TextEditingController(text: '0'),
          'origin': 'CN',
          'exemption': null,
          'is_exemption_conditions_met': false,
        },
      ];

      addTearDown(() {
        for (final line in lines) {
          (line['hs'] as TextEditingController).dispose();
          (line['value'] as TextEditingController).dispose();
          (line['inspection'] as TextEditingController).dispose();
        }
      });

      final payload = DutyCalcPayloadHelper.buildLinesPayload(lines);

      expect(payload[0]['is_exemption_conditions_met'], isNull);
      expect(payload[1]['is_exemption_conditions_met'], isTrue);
      expect(payload[2]['is_exemption_conditions_met'], isFalse);
    });

    test('createDefaultLine and createLinesFromExtracted initialize flag as null', () {
      final defaultLine = DutyCalcLineFactory.createDefaultLine('8471.30.00');
      final extractedLines = DutyCalcLineFactory.createLinesFromExtracted([
        {'hs_code': '8536.41.00', 'total_price': 500, 'origin_country': 'JO'},
      ]);

      addTearDown(() {
        for (final line in [defaultLine, ...extractedLines]) {
          (line['hs'] as TextEditingController).dispose();
          (line['value'] as TextEditingController).dispose();
          (line['inspection'] as TextEditingController).dispose();
        }
      });

      expect(defaultLine['is_exemption_conditions_met'], isNull);
      expect(extractedLines.first['is_exemption_conditions_met'], isNull);

      final defaultPayload = DutyCalcPayloadHelper.buildLinesPayload([defaultLine]);
      expect(defaultPayload.first['is_exemption_conditions_met'], isNull);
    });

    test('DutyCalculatorState starts untouched line with null and updates tri-state values', () {
      final state = DutyCalculatorState(initialHsCode: '8471.30.00');
      addTearDown(state.dispose);

      expect(state.multiLines.first['is_exemption_conditions_met'], isNull);

      state.updateLineExemptionMet(0, true);
      expect(state.multiLines.first['is_exemption_conditions_met'], isTrue);

      state.updateLineExemptionMet(0, false);
      expect(state.multiLines.first['is_exemption_conditions_met'], isFalse);

      state.updateLineExemptionMet(0, null);
      expect(state.multiLines.first['is_exemption_conditions_met'], isNull);
    });
  });
}
