import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_locales.dart';
import 'package:frontend/features/customs_tariff/widgets/duty_calculator/duty_calc_freight_insurance_card.dart';
import 'package:frontend/features/customs_tariff/widgets/duty_calculator/duty_calc_payload_helper.dart';
import 'package:frontend/features/customs_tariff/widgets/duty_calculator_dialog.dart';
import 'package:frontend/features/system_parameters/models/system_parameter_model.dart';
import 'package:frontend/features/system_parameters/providers/system_parameters_provider.dart';
import 'package:frontend/features/system_parameters/services/system_parameters_service.dart';

import '../../helpers/localized_app.dart';

class _StubSystemParametersService extends SystemParametersService {
  final List<SystemParameterModel> _items;
  _StubSystemParametersService(this._items) : super(Dio());

  @override
  Future<List<SystemParameterModel>> getParameters() async => _items;
}

void main() {
  group('DutyCalculator CIF Deemed Insurance Alignment Tests', () {
    test('recalcDeemedInsurance uses (FOB + Freight) * rate from system parameters without 0.025 fallback', () {
      final state = DutyCalculatorState();
      state.exchangeRateCtrl.text = '50.0';
      (state.multiLines.first['value'] as TextEditingController).text = '2000'; // FOB = 100,000 EGP
      state.freightExchangeRateCtrl.text = '1.0';
      state.selectedFreightCurrency = 'EGP';
      state.freightForeignCtrl.text = '20000'; // Freight = 20,000 EGP
      state.setInsuranceType('deemed');

      // Without system parameter loaded, must not fabricate 2.5% fallback.
      expect(state.deemedInsuranceCtrl.text, isEmpty);

      // With settlement.deemed_insurance_pct = 1.0% -> (100,000 + 20,000) * 0.01 = 1,200.000
      state.setDeemedInsurancePct(1.0);
      expect(state.deemedInsuranceCtrl.text, equals('1200.000'));
      expect(state.declaredCifCtrl.text, equals('121200.00'));

      // Switching to deemed freight (2.0% of FOB = 2,000) updates base -> (100,000 + 2,000) * 0.01 = 1,020.000
      state.setFreightType('deemed');
      expect(state.deemedFreightCtrl.text, equals('2000.000'));
      expect(state.deemedInsuranceCtrl.text, equals('1020.000'));

      // Non-default system parameter (e.g., 1.5%) -> (100,000 + 2,000) * 0.015 = 1,530.000
      state.setDeemedInsurancePct(1.5);
      expect(state.deemedInsuranceCtrl.text, equals('1530.000'));

      state.dispose();
    });

    test('applySimulationResult handles backend insurance_source == "deemed"', () {
      final state = DutyCalculatorState();
      DutyCalcPayloadHelper.applySimulationResult(
        state: state,
        res: {
          'currency_code': 'USD',
          'exchange_rate': 50.0,
          'insurance_egp': 1200.0,
          'insurance_source': 'deemed',
          'freight_egp': 20000.0,
          'freight_source': 'actual',
          'cif_base_egp': 121200.0,
          'lines': [],
        },
      );

      expect(state.insuranceType, equals('deemed'));
      expect(state.deemedInsuranceCtrl.text, equals('1200.00'));
      expect(state.insuranceCtrl.text, isEmpty);
      expect(state.freightType, equals('actual'));
      state.dispose();
    });

    testWidgets('DutyCalcFreightInsuranceCard shows dynamic deemed rate on Goods + Freight without 2.5% or 0.5%', (tester) async {
      final state = DutyCalculatorState(deemedInsurancePct: 1.0);
      state.setInsuranceType('deemed');

      await tester.pumpWidget(
        localizedApp(
          locale: AppLocales.english,
          home: Scaffold(
            body: SingleChildScrollView(
              child: DutyCalcFreightInsuranceCard(state: state, isArabic: false),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.textContaining('2.5%'), findsNothing);
      expect(find.textContaining('0.5%'), findsNothing);
      expect(find.textContaining('of FOB'), findsNothing);
      expect(find.text('Deemed 1.0% ⚡'), findsOneWidget);
      expect(find.text('Deemed Insurance (EGP) — 1.0% of (Goods + Freight)'), findsOneWidget);

      state.dispose();
    });

    testWidgets('DutyCalculatorDialog reads settlement.deemed_insurance_pct from systemParametersProvider', (tester) async {
      await tester.binding.setSurfaceSize(const Size(1200, 900));

      final stubService = _StubSystemParametersService(const [
        SystemParameterModel(
          paramKey: 'settlement.deemed_insurance_pct',
          paramValue: '1.0',
          isActive: true,
        ),
      ]);

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            systemParametersServiceProvider.overrideWithValue(stubService),
          ],
          child: localizedApp(
            locale: AppLocales.english,
            home: const Scaffold(
              body: DutyCalculatorDialog(
                initialCurrency: 'EGP',
                initialFreightAmount: 0,
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.textContaining('2.5%'), findsNothing);
      expect(find.textContaining('0.5%'), findsNothing);
      expect(find.text('Deemed 1.0% ⚡'), findsOneWidget);
    });
  });
}
