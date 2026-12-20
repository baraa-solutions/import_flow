import 'dart:io';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_locales.dart';
import 'package:frontend/features/customs_tariff/providers/customs_tariff_provider.dart';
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

class _MockDutyAdapter implements HttpClientAdapter {
  final ResponseBody Function(RequestOptions options) handler;
  _MockDutyAdapter(this.handler);

  @override
  Future<ResponseBody> fetch(
    RequestOptions options,
    Stream<List<int>>? requestStream,
    Future<void>? cancelFuture,
  ) async {
    return handler(options);
  }

  @override
  void close({bool force = false}) {}
}

void main() {
  group('DutyCalculator No-Local-Financial-Calc Tests (B0)', () {
    test('DutyCalculatorState performs NO local financial calculations before backend response', () {
      final state = DutyCalculatorState(deemedInsurancePct: 1.0);
      state.exchangeRateCtrl.text = '50.0';
      (state.multiLines.first['value'] as TextEditingController).text = '2000';
      state.selectedFreightCurrency = 'USD';
      state.freightForeignCtrl.text = '400';
      state.freightExchangeRateCtrl.text = '50.0';
      state.setInsuranceType('deemed');
      state.setFreightType('deemed');

      // Must NOT compute deemed insurance (1020 / 1200), deemed freight (2000),
      // total FOB, or declared CIF locally in Flutter.
      expect(state.deemedInsuranceCtrl.text, isEmpty);
      expect(state.deemedFreightCtrl.text, isEmpty);
      expect(state.totalInvoiceFcCtrl.text, isEmpty);
      expect(state.declaredCifCtrl.text, isEmpty);

      state.setFreightType('actual');
      expect(state.multiFreightCtrl.text, isEmpty);

      state.dispose();
    });

    test('applySimulationResult populates exact backend values including deemed insurance/freight', () {
      final state = DutyCalculatorState();
      DutyCalcPayloadHelper.applySimulationResult(
        state: state,
        res: {
          'currency_code': 'USD',
          'exchange_rate': 50.0,
          'invoice_total_value_fc': 2000.0,
          'insurance_egp': 1234.56,
          'insurance_source': 'deemed',
          'freight_egp': 2000.0,
          'freight_source': 'deemed',
          'cif_base_egp': 103234.56,
          'lines': [],
        },
      );

      expect(state.insuranceType, equals('deemed'));
      expect(state.deemedInsuranceCtrl.text, equals('1234.56'));
      expect(state.insuranceCtrl.text, isEmpty);
      expect(state.freightType, equals('deemed'));
      expect(state.deemedFreightCtrl.text, equals('2000.00'));
      expect(state.multiFreightCtrl.text, isEmpty);
      expect(state.declaredCifCtrl.text, equals('103234.56'));
      expect(state.totalInvoiceFcCtrl.text, equals('2000.00'));
      state.dispose();
    });

    test('additional_fees_egp echoed from backend is not resent as manual unless user edits it', () {
      final state = DutyCalculatorState();
      expect(state.additionalFeesFromBackend, isFalse);

      DutyCalcPayloadHelper.applyEstimateResult(
        state: state,
        res: {
          'currency_code': 'USD',
          'exchange_rate': 50.0,
          'total_other_fees_egp': 4610.0,
          'additional_fees_egp': 4610.0,
          'additional_fees_nature': 'REFERENCE',
          'lines': [],
        },
      );

      expect(state.additionalFeesCtrl.text, equals('4610.00'));
      expect(state.additionalFeesFromBackend, isTrue);
      // Helper must expose 0.0 when the displayed value came from backend, not manual user entry.
      expect(state.manualAdditionalFeesInput, equals(0.0));

      // Clear calculated preview must also clear backend-populated additional fees.
      state.clearCalculatedPreview();
      expect(state.additionalFeesCtrl.text, isEmpty);
      expect(state.additionalFeesFromBackend, isFalse);

      // Re-apply backend response, then simulate manual user edit.
      DutyCalcPayloadHelper.applyEstimateResult(
        state: state,
        res: {
          'currency_code': 'USD',
          'exchange_rate': 50.0,
          'total_other_fees_egp': 4610.0,
          'lines': [],
        },
      );
      expect(state.additionalFeesFromBackend, isTrue);

      state.additionalFeesCtrl.text = '900.00';
      state.additionalFeesFromBackend = false;
      expect(state.manualAdditionalFeesInput, equals(900.0));

      // Clearing inputs resets flag cleanly.
      DutyCalcPayloadHelper.clearInputs(state);
      expect(state.additionalFeesCtrl.text, isEmpty);
      expect(state.additionalFeesFromBackend, isFalse);
      state.dispose();
    });

    testWidgets('DutyCalcFreightInsuranceCard shows pending calculation message before backend response and dynamic rate for display only', (tester) async {
      final state = DutyCalculatorState(deemedInsurancePct: 1.0);
      state.setInsuranceType('deemed');
      state.setFreightType('deemed');

      await tester.pumpWidget(
        ProviderScope(
          child: localizedApp(
            locale: AppLocales.english,
            home: Scaffold(
              body: SingleChildScrollView(
                child: DutyCalcFreightInsuranceCard(state: state, isArabic: false),
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.textContaining('2.5%'), findsNothing);
      expect(find.textContaining('0.5%'), findsNothing);
      expect(find.text('Deemed 1.0% ⚡'), findsOneWidget);
      expect(find.text('Calculated upon calculation'), findsWidgets);

      state.dispose();
    });

    testWidgets('DutyCalculatorDialog displays exact backend mock values upon calculate without local math', (tester) async {
      await tester.binding.setSurfaceSize(const Size(1280, 900));

      final stubService = _StubSystemParametersService(const [
        SystemParameterModel(
          paramKey: 'settlement.deemed_insurance_pct',
          paramValue: '1.0',
          isActive: true,
        ),
        SystemParameterModel(
          paramKey: 'settlement.deemed_freight_pct',
          paramValue: '2.0',
          isActive: true,
        ),
      ]);

      final dio = Dio(BaseOptions(baseUrl: 'http://localhost:8000/api/v1'));
      dio.httpClientAdapter = _MockDutyAdapter((options) {
        if (options.path.contains('/customs-tariff/estimate-multi')) {
          return ResponseBody.fromString(
            '''{
              "currency": "USD",
              "exchange_rate": 50.0,
              "invoice_total_value_fc": 2000.0,
              "fob_value_egp": 100000.0,
              "insurance_egp": 1777.88,
              "freight_egp": 2345.67,
              "cif_total_egp": 104123.55,
              "insurance_source": "deemed",
              "freight_source": "deemed",
              "additional_fees_egp": 150.0,
              "grand_total_payable_egp": 22222.0,
              "lines": [
                {
                  "line_no": 1,
                  "hs_code": "8536.41.00",
                  "origin_country": "CN",
                  "cif_value_egp": 104123.55,
                  "customs_duty_rate": 5.0,
                  "duty_egp": 5206.18,
                  "schedule_tax_egp": 0.0,
                  "customs_service_fee_egp": 1041.24,
                  "vat_egp": 15974.58
                }
              ]
            }''',
            200,
            headers: {
              Headers.contentTypeHeader: [Headers.jsonContentType],
            },
          );
        }
        return ResponseBody.fromString(
          '[]',
          200,
          headers: {
            Headers.contentTypeHeader: [Headers.jsonContentType],
          },
        );
      });

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            systemParametersServiceProvider.overrideWithValue(stubService),
            customsTariffProvider.overrideWith((ref) => CustomsTariffNotifier(
                  ref: ref,
                  showInactive: false,
                  search: '',
                  dio: dio,
                )),
          ],
          child: localizedApp(
            locale: AppLocales.arabic,
            home: const Scaffold(
              body: DutyCalculatorDialog(
                initialHsCode: '8536.41.00',
                initialCurrency: 'EGP',
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      // Switch to deemed insurance and enter line value
      await tester.tap(find.textContaining('حكمي 1.0%'));
      await tester.pumpAndSettle();
      expect(find.text('يُحسب بعد الحساب'), findsWidgets);

      final valueFields = find.byWidgetPredicate(
        (w) => w is TextField && (w.decoration?.labelText?.contains('القيمة (') ?? false),
      );
      await tester.enterText(valueFields.first, '2000');
      await tester.pumpAndSettle();

      // Still NOT locally calculated before clicking Calculate
      expect(find.text('1000.00'), findsNothing);
      expect(find.text('1020.00'), findsNothing);

      // Click Calculate button
      final calcBtn = find.text('حساب إجمالي الجمارك والإقرار الرسمي');
      await tester.ensureVisible(calcBtn);
      await tester.pumpAndSettle();
      await tester.tap(calcBtn);
      await tester.pumpAndSettle();

      // Exact backend mock values appear
      expect(find.text('1777.88'), findsOneWidget);
      expect(find.text('104123.55'), findsOneWidget);
    });

    test('Static text-scan guard: zero financial arithmetic in modified duty_calculator & consultation_calc files', () {
      final candidatePaths = [
        'lib/features/customs_tariff/widgets/duty_calculator/duty_calculator_state.dart',
        'lib/features/customs_tariff/widgets/duty_calculator/duty_calc_freight_insurance_card.dart',
        'lib/features/customs_tariff/widgets/duty_calculator/duty_calc_actions_bar.dart',
        'lib/features/customs_tariff/widgets/duty_calculator/duty_calc_payload_helper.dart',
        'lib/features/customs_tariff/widgets/duty_calculator/duty_calc_header.dart',
        'lib/features/customs_consultation/widgets/consultation_calc/consultation_calc_backend_state.dart',
      ];
      final forbiddenPatterns = [
        RegExp(r'computeTotalFobEgp'),
        RegExp(r'recalcDeemedInsurance'),
        RegExp(r'recalcDeemedFreight'),
        RegExp(r'fobEgp\s*[\*\+\/]'),
        RegExp(r'baseEgp\s*\*'),
        RegExp(r'totalFc\s*\*'),
        RegExp(r'fAmt\s*\*'),
        RegExp(r'0\.020'),
        RegExp(r'0\.025'),
        RegExp(r'0\.005'),
      ];

      for (final rel in candidatePaths) {
        final f = File(rel).existsSync() ? File(rel) : File('frontend/$rel');
        expect(f.existsSync(), isTrue, reason: 'Missing file $rel');
        final content = f.readAsStringSync();
        for (final pat in forbiddenPatterns) {
          expect(
            pat.hasMatch(content),
            isFalse,
            reason: 'Forbidden financial calculation pattern ${pat.pattern} found in $rel',
          );
        }
      }

      // Also verify consultation_calc_coordinator.dart has no candfBaseEgp * deemedRate
      final coordFile = File('lib/features/customs_consultation/widgets/consultation_calc/consultation_calc_coordinator.dart').existsSync()
          ? File('lib/features/customs_consultation/widgets/consultation_calc/consultation_calc_coordinator.dart')
          : File('frontend/lib/features/customs_consultation/widgets/consultation_calc/consultation_calc_coordinator.dart');
      expect(coordFile.existsSync(), isTrue);
      final coordContent = coordFile.readAsStringSync();
      expect(coordContent.contains('candfBaseEgp * deemedRate'), isFalse);
      expect(coordContent.contains('foreignAmt * rate'), isFalse);
      expect(coordContent.contains('totalFobEgp + totalFreightEgp'), isFalse);
    });
  });
}
