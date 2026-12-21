import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_locales.dart';
import 'package:frontend/core/widgets/recalculate_button.dart';
import 'package:frontend/features/recalculation/models/recalculation_model.dart';
import 'package:frontend/features/recalculation/providers/recalculation_provider.dart';

import '../../helpers/localized_app.dart';

class _FakeRecalculationNotifier extends RecalculationNotifier {
  final DioException applyError;

  _FakeRecalculationNotifier(this.applyError) : super(Dio());

  @override
  Future<RecalculationPreviewResponse> preview({
    required String targetEntityType,
    required int targetEntityId,
    String sourcePage = 'Flutter',
  }) async {
    return const RecalculationPreviewResponse(
      targetEntityType: 'financial_settlement',
      targetEntityId: 42,
      items: [
        RecalculationPreviewItem(
          fieldName: 'total_fob_egp',
          labelAr: 'إجمالي FOB',
          labelEn: 'Total FOB',
          oldValue: 1000.0,
          newValue: 1200.0,
          varianceAmount: 200.0,
          variancePercentage: 20.0,
          isHardBlock: false,
          thresholdPercentage: 5.0,
          sourceEntityType: 'purchase_order',
          dependencyId: 1,
        ),
      ],
      hasAnyVariance: true,
      hasHardBlock: false,
      maxVariancePct: 20.0,
      blockedByStatus: false,
      currentEntityStatus: 'DRAFT',
      canApply: true,
      messageAr: 'يوجد فرق',
    );
  }

  @override
  Future<RecalculationApplyResult> apply({
    required String targetEntityType,
    required int targetEntityId,
    required String sourcePage,
    String? justification,
  }) async {
    throw applyError;
  }
}

void main() {
  testWidgets('RecalculateButton surfaces structured 409 error via ApiErrorText instead of raw Map', (tester) async {
    tester.view.physicalSize = const Size(1200, 900);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.reset);

    final req = RequestOptions(path: '/api/v1/recalculation/apply');
    final err = DioException(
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

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          recalculationProvider.overrideWithValue(_FakeRecalculationNotifier(err)),
        ],
        child: localizedApp(
          locale: AppLocales.arabic,
          home: const Scaffold(
            body: Center(
              child: RecalculateButton(
                entityType: 'financial_settlement',
                entityId: 42,
                sourcePage: 'SettlementTest',
                label: 'مزامنة الاختبار',
              ),
            ),
          ),
        ),
      ),
    );

    await tester.tap(find.text('مزامنة الاختبار'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 300));

    await tester.tap(find.text('تأكيد المزامنة'));
    await tester.pump();
    await tester.pump(const Duration(milliseconds: 300));

    expect(find.textContaining('لا يوجد سعر صرف مسجل للعملة'), findsOneWidget);
    expect(find.textContaining('SETTLEMENT_FX_RATE_MISSING'), findsNothing);
    expect(find.textContaining('{code:'), findsNothing);
  });
}
