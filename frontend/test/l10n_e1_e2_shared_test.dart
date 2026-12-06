import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_locales.dart';
import 'package:frontend/core/localization/app_localizations_ar.dart';
import 'package:frontend/core/localization/app_localizations_en.dart';
import 'package:frontend/features/cargo_insurance/models/cargo_insurance_model.dart';
import 'package:frontend/features/cargo_insurance/widgets/insurance_form/insurance_calculation_column.dart';
import 'package:frontend/features/cargo_insurance/widgets/insurance_form/insurance_egyptian_fields.dart';
import 'package:frontend/features/cargo_insurance/widgets/insurance_form/insurance_form_controllers.dart';
import 'package:frontend/features/customs_consultation/widgets/consultation_calc/consultation_calc_insurance_section.dart';
import 'package:frontend/features/customs_tariff/widgets/duty_calculator/duty_calc_freight_insurance_card.dart';
import 'package:frontend/features/customs_tariff/widgets/duty_calculator/duty_calculator_state.dart';
import 'package:frontend/features/split_shipments/split_shipments_provider.dart';
import 'package:frontend/features/split_shipments/widgets/unallocated_po_items_table.dart';
import 'package:frontend/features/trade_agreements/trade_agreements_provider.dart';
import 'package:frontend/features/trade_agreements/widgets/certificate_authenticity_checklist.dart';
import 'package:frontend/features/trade_agreements/widgets/provisional_escrow_calculator_card.dart';

import 'helpers/localized_app.dart';

void main() {
  test('Zero TODO(E-L10N) markers remain in split_shipments and trade_agreements', () {
    final dirs = [
      Directory('lib/features/split_shipments').existsSync()
          ? Directory('lib/features/split_shipments')
          : Directory('frontend/lib/features/split_shipments'),
      Directory('lib/features/trade_agreements').existsSync()
          ? Directory('lib/features/trade_agreements')
          : Directory('frontend/lib/features/trade_agreements'),
    ];
    final leftovers = <String>[];
    for (final dir in dirs) {
      expect(dir.existsSync(), isTrue, reason: 'Missing ${dir.path}');
      for (final entity in dir.listSync(recursive: true)) {
        if (entity is File && entity.path.endsWith('.dart')) {
          final content = entity.readAsStringSync();
          if (content.contains('TODO(E-L10N)')) {
            leftovers.add(entity.path);
          }
        }
      }
    }
    expect(leftovers, isEmpty, reason: 'Found remaining TODO(E-L10N) in: $leftovers');
  });

  testWidgets('E1 UnallocatedPoItemsTable renders English localized text when locale is en', (tester) async {
    await tester.binding.setSurfaceSize(const Size(1366, 768));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    final samplePoItem = UnallocatedPoItem(
      poItemId: 1,
      poId: 10,
      poNumber: 'PO-2026-900',
      itemSku: 'SKU-SOLAR-300',
      itemName: 'Solar Panel',
      totalQuantity: 100,
      allocatedQuantity: 40,
    );

    await tester.pumpWidget(
      ProviderScope(
        child: localizedApp(
          locale: AppLocales.english,
          home: Scaffold(
            body: UnallocatedPoItemsTable(
              items: [samplePoItem],
              onAllocate: (_) {},
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Allocate to B/L'), findsOneWidget);
    expect(find.text('Item SKU'), findsOneWidget);
    expect(find.text('Previously Allocated'), findsOneWidget);
    expect(find.text('Remaining for Split'), findsOneWidget);
  });

  testWidgets('E2 CertificateAuthenticityChecklist & ProvisionalEscrowCalculatorCard render English l10n', (tester) async {
    await tester.binding.setSurfaceSize(const Size(1366, 768));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    final item = TradeAgreementItem(
      id: 1,
      verificationCode: 'POV-2026-00001',
      importFileId: 5,
      agreementName: 'EFTA',
      certificateType: 'EUR.1',
      certificateNumber: 'EFTA-8899',
      issuingCountry: 'Switzerland',
      issuingDate: DateTime(2026, 1, 1),
      validityMonths: 4,
      submissionStatus: 'COPY_SUBMITTED',
      hasOriginalReceived: false,
      provisionalEscrowRequired: true,
      provisionalEscrowAmount: 50000.0,
      provisionalEscrowRefunded: false,
      directTransportCompliant: true,
      rulesOfOriginCriterion: 'VALUE_ADDED',
      isCertExpired: false,
      isEscrowAtRisk: true,
      daysUntilEscrowDeadline: 10,
    );

    await tester.pumpWidget(
      ProviderScope(
        child: localizedApp(
          locale: AppLocales.english,
          home: Scaffold(
            body: SingleChildScrollView(
              child: Column(
                children: [
                  CertificateAuthenticityChecklist(
                    item: item,
                    onVerifyOriginal: () {},
                  ),
                  ProvisionalEscrowCalculatorCard(
                    item: item,
                    onRecordRefund: () {},
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('EFTA Free Trade Agreement'), findsOneWidget);
    expect(find.text('Value-Added Criterion Met'), findsOneWidget);
    expect(find.text('Verify Original'), findsOneWidget);
    expect(find.textContaining('Urgent alert: Escrow refund deadline approaching'), findsOneWidget);
  });

  testWidgets('Shared request widgets render pure Arabic and dynamic rate without hardcoded 2.0%', (tester) async {
    await tester.binding.setSurfaceSize(const Size(1366, 768));
    addTearDown(() => tester.binding.setSurfaceSize(null));

    final ctrl = TextEditingController();
    addTearDown(ctrl.dispose);
    final insCtrls = InsuranceFormControllers()..isUninsured = true;
    addTearDown(insCtrls.dispose);
    final calcState = DutyCalculatorState(deemedInsurancePct: 1.0)
      ..setInsuranceType('deemed')
      ..setFreightType('deemed');
    addTearDown(calcState.dispose);

    await tester.pumpWidget(
      ProviderScope(
        child: localizedApp(
          locale: AppLocales.arabic,
          home: Scaffold(
            body: SingleChildScrollView(
              child: Column(
                children: [
                  ConsultationCalcInsuranceSection(
                    insuranceOption: 'Deemed',
                    onInsuranceOptionChanged: (_) {},
                    insuranceEgpController: ctrl,
                  ),
                  InsuranceEgyptianFields(
                    controllers: insCtrls,
                    onLiveCalc: () {},
                    onStateChanged: () {},
                    deemedRatePct: 1.0,
                  ),
                  InsuranceCalculationColumn(
                    controllers: insCtrls,
                    calculationPreview: InsuranceCalculationResultModel(
                      cifValue: 100000,
                      markupPercentage: 0,
                      insuredValue: 0,
                      coverageClause: 'ICC_A',
                      baseRate: 0,
                      basePremium: 0,
                      warRate: 0,
                      warStrikesPremium: 0,
                      netPremium: 0,
                      issuanceFee: 0,
                      taxRate: 0,
                      taxAmount: 0,
                      totalPayablePremium: 0,
                      currency: 'USD',
                      cifValueEgp: 5000000,
                      isUninsured: true,
                      deemedInsuranceRate: 0.015,
                      deemedInsuranceAmountEgp: 75000,
                    ),
                  ),
                  DutyCalcFreightInsuranceCard(
                    state: calcState,
                    isArabic: true,
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('التأمين الحكمي القياسي'), findsOneWidget);
    expect(find.text('نسبة النظام'), findsNothing); // helper shows dynamic or systemRate
    expect(find.textContaining('2.0%'), findsNothing);
    expect(find.textContaining('0.5%'), findsNothing);

    const ar = AppLocalizationsAr();
    const en = AppLocalizationsEn();
    expect(ar.isArabic, isTrue);
    expect(en.isArabic, isFalse);

    expect(ar.splitShipmentsCustomsPoolEgpLabel, contains('(ج.م)'));
    expect(ar.splitShipmentsCustomsPoolEgpLabel, isNot(contains('(جنيه)')));
    expect(ar.splitShipmentsFreightPoolEgpLabel, contains('(ج.م)'));
    expect(ar.splitShipmentsFreightPoolEgpLabel, isNot(contains('(جنيه)')));
    expect(ar.insuranceCfBaseLabel, contains('(ج.م)'));
    expect(ar.tradeAgreementsEscrowExpiredBanner, contains('خطر مصادرة الأمانة'));
    expect(ar.tradeAgreementsEscrowExpiredBanner, isNot(contains('السقوط والتحويل النهائي')));
    expect(en.tradeAgreementsEscrowExpiredBanner, contains('escrow forfeiture risk'));
  });
}
