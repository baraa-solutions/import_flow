import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_locales.dart';
import 'package:frontend/core/widgets/widgets.dart';
import 'package:frontend/features/logistics_invoices/models/logistics_invoice_models.dart';
import 'package:frontend/features/logistics_invoices/repositories/logistics_invoices_repository.dart';
import 'package:frontend/features/logistics_invoices/widgets/insurance_policy_dialog.dart';

import '../../helpers/localized_app.dart';

class _FakeInsurancePreviewRepo extends LogisticsInvoicesRepository {
  final DioException? previewError;
  final InsurancePreviewModel? previewResult;

  _FakeInsurancePreviewRepo({this.previewError, this.previewResult})
      : super(Dio());

  @override
  Future<InsurancePreviewModel> getInsurancePreview(
    int shipmentId, {
    double premiumRate = 0.35,
    String coverageType = 'all_risks',
  }) async {
    if (previewError != null) {
      throw previewError!;
    }
    return previewResult!;
  }
}

DioException _fx409Error() {
  final req = RequestOptions(path: '/api/v1/logistics-invoices/insurance/preview');
  return DioException(
    requestOptions: req,
    type: DioExceptionType.badResponse,
    response: Response(
      requestOptions: req,
      statusCode: 409,
      data: {
        'detail': {
          'code': 'SETTLEMENT_FX_RATE_MISSING',
          'currency': 'USD',
          'on_date': '2026-12-21',
        },
      },
    ),
  );
}

void main() {
  group('InsurancePolicyDialog fail-closed 409 and no hardcoded 48.5', () {
    testWidgets('displays localized ApiErrorText on 409 without 48.5 fallback and blocks issue', (tester) async {
      tester.view.physicalSize = const Size(1200, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.reset);

      final fakeRepo = _FakeInsurancePreviewRepo(previewError: _fx409Error());

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            logisticsInvoicesRepositoryProvider.overrideWithValue(fakeRepo),
          ],
          child: localizedApp(
            locale: AppLocales.arabic,
            home: const Scaffold(
              body: InsurancePolicyDialog(defaultShipmentId: 12),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('48.5'), findsNothing);
      expect(find.textContaining('لا يوجد سعر صرف مسجل للعملة'), findsAtLeastNWidgets(1));
      expect(find.textContaining('USD'), findsWidgets);
      expect(find.textContaining('2026'), findsAtLeastNWidgets(1));
      expect(find.text('غير متاح'), findsWidgets);

      final issueBtn = tester.widget<AppButton>(
        find.widgetWithText(AppButton, 'إصدار الوثيقة'),
      );
      expect(issueBtn.onPressed, isNull);
    });

    testWidgets('populates preview exchangeRate cleanly and enables Issue when valid', (tester) async {
      tester.view.physicalSize = const Size(1200, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.reset);

      final fakeRepo = _FakeInsurancePreviewRepo(
        previewResult: InsurancePreviewModel(
          shipmentId: 12,
          cifValueFx: 25000.0,
          insuredValueFx: 27500.0,
          currency: 'USD',
          exchangeRate: 50.25,
          premiumRate: 0.35,
          premiumAmountFx: 96.25,
          premiumAmountEgp: 4836.56,
          stampDutyEgp: 4.84,
          supervisoryFeeEgp: 580.39,
          netPremiumEgp: 5421.79,
        ),
      );

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            logisticsInvoicesRepositoryProvider.overrideWithValue(fakeRepo),
          ],
          child: localizedApp(
            locale: AppLocales.english,
            home: const Scaffold(
              body: InsurancePolicyDialog(defaultShipmentId: 12),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('50.25'), findsOneWidget);
      expect(find.text('48.5'), findsNothing);

      final issueBtn = tester.widget<AppButton>(
        find.widgetWithText(AppButton, 'Issue Policy'),
      );
      expect(issueBtn.onPressed, isNotNull);
    });
  });
}
