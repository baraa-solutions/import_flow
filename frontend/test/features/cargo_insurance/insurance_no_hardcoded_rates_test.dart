import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_locales.dart';
import 'package:frontend/features/cargo_insurance/models/cargo_insurance_model.dart';
import 'package:frontend/features/cargo_insurance/widgets/insurance_form/insurance_calculation_column.dart';
import 'package:frontend/features/cargo_insurance/widgets/insurance_form/insurance_egyptian_fields.dart';
import 'package:frontend/features/cargo_insurance/widgets/insurance_form/insurance_form_controllers.dart';

import '../../helpers/localized_app.dart';

void main() {
  test('calculation result and model keep deemedInsuranceRate, deemedInsuranceAmountEgp, and exchangeRate nullable without invented defaults', () {
    final r = InsuranceCalculationResultModel.fromJson({});
    expect(r.baseRate, 0.0);
    expect(r.taxRate, 0.0);
    expect(r.issuanceFee, 0.0);
    expect(r.deemedInsuranceRate, isNull);
    expect(r.deemedInsuranceAmountEgp, isNull);
    expect(r.exchangeRate, isNull);
    expect(r.freightExchangeRate, isNull);

    final cert = CargoInsuranceModel.fromJson({});
    expect(cert.deemedInsuranceRate, isNull);
    expect(cert.deemedInsuranceAmountEgp, isNull);
    expect(cert.exchangeRate, isNull);
    expect(cert.freightExchangeRate, isNull);
  });

  testWidgets('InsuranceEgyptianFields renders generic label when rate unavailable and dynamic rate from backend', (tester) async {
    final controllers = InsuranceFormControllers()..isUninsured = true;

    await tester.pumpWidget(
      localizedApp(
        locale: AppLocales.english,
        home: Scaffold(
          body: SingleChildScrollView(
            child: InsuranceEgyptianFields(
              controllers: controllers,
              onLiveCalc: () {},
              onStateChanged: () {},
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.textContaining('0.5%'), findsNothing);
    expect(find.textContaining('2.5%'), findsNothing);
    expect(find.text('Uninsured Shipment (Deemed Customs Insurance)'), findsOneWidget);

    await tester.pumpWidget(
      localizedApp(
        locale: AppLocales.english,
        home: Scaffold(
          body: SingleChildScrollView(
            child: InsuranceEgyptianFields(
              controllers: controllers,
              onLiveCalc: () {},
              onStateChanged: () {},
              deemedRatePct: 1.0,
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.textContaining('0.5%'), findsNothing);
    expect(find.textContaining('2.5%'), findsNothing);
    expect(find.text('Uninsured Shipment (Deemed Customs Insurance 1.0%)'), findsOneWidget);
  });

  testWidgets('InsuranceCalculationColumn displays "—" when deemed fields are null and displays backend values when provided', (tester) async {
    final controllers = InsuranceFormControllers()..isUninsured = true;

    // Unknown / null deemed fields must render "—" and never an invented value
    final nullPreview = InsuranceCalculationResultModel(
      cifValue: 110000.0,
      markupPercentage: 0.0,
      insuredValue: 0.0,
      coverageClause: 'ICC_A',
      baseRate: 0.0,
      basePremium: 0.0,
      warRate: 0.0,
      warStrikesPremium: 0.0,
      netPremium: 0.0,
      issuanceFee: 0.0,
      taxRate: 0.0,
      taxAmount: 0.0,
      totalPayablePremium: 0.0,
      currency: 'USD',
      cifValueEgp: 5500000.0,
      isUninsured: true,
      deemedInsuranceRate: null,
      deemedInsuranceAmountEgp: null,
    );

    await tester.pumpWidget(
      ProviderScope(
        child: localizedApp(
          locale: AppLocales.english,
          home: Scaffold(
            body: SingleChildScrollView(
              child: InsuranceCalculationColumn(
                controllers: controllers,
                calculationPreview: nullPreview,
              ),
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('—'), findsNWidgets(2));
    expect(find.textContaining('0.5%'), findsNothing);
    expect(find.text('5500000.00 EGP'), findsOneWidget);
    // Payable to Insurer is 0.00 EGP, whereas Deemed Insurance EGP is '—' (not 0.00 EGP)
    expect(find.text('0.00 EGP'), findsOneWidget);

    final preview = InsuranceCalculationResultModel(
      cifValue: 110000.0,
      markupPercentage: 0.0,
      insuredValue: 0.0,
      coverageClause: 'ICC_A',
      baseRate: 0.0,
      basePremium: 0.0,
      warRate: 0.0,
      warStrikesPremium: 0.0,
      netPremium: 0.0,
      issuanceFee: 0.0,
      taxRate: 0.0,
      taxAmount: 0.0,
      totalPayablePremium: 0.0,
      currency: 'USD',
      cifValueEgp: 5500000.0,
      isUninsured: true,
      deemedInsuranceRate: 0.015,
      deemedInsuranceAmountEgp: 82500.0,
    );

    await tester.pumpWidget(
      ProviderScope(
        child: localizedApp(
          locale: AppLocales.english,
          home: Scaffold(
            body: SingleChildScrollView(
              child: InsuranceCalculationColumn(
                controllers: controllers,
                calculationPreview: preview,
              ),
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.textContaining('0.5%'), findsNothing);
    expect(find.textContaining('2.5%'), findsNothing);
    expect(find.text('Uninsured Shipment (Deemed Customs Insurance 1.5%)'), findsOneWidget);
    expect(find.text('1.5%'), findsOneWidget);
    expect(find.text('82500.00 EGP'), findsOneWidget);
  });
}
