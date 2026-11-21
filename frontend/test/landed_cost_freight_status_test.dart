import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/features/financial_settlement/models/actual_landed_cost_model.dart';
import 'package:frontend/features/financial_settlement/widgets/actual/actual_landed_cost_summary.dart';
import 'package:frontend/features/financial_settlement/widgets/landed_cost/landed_cost_incoterm_rule_card.dart';

import 'helpers/localized_app.dart';

void main() {
  group('Landed Cost Freight Status Widget Tests (WP-1.7)', () {
    testWidgets('LandedCostIncotermRuleCard shows "freight not set" when freightStatus is MISSING',
        (WidgetTester tester) async {
      await tester.pumpWidget(
        localizedApp(
          home: const Scaffold(
            body: LandedCostIncotermRuleCard(
              incoterm: 'EXW',
              freightStatus: 'MISSING',
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('freight not set'), findsOneWidget);
      expect(find.byKey(const Key('freight_not_set_badge')), findsOneWidget);
    });

    testWidgets('LandedCostIncotermRuleCard hides "freight not set" when freightStatus is ACTUAL',
        (WidgetTester tester) async {
      await tester.pumpWidget(
        localizedApp(
          home: const Scaffold(
            body: LandedCostIncotermRuleCard(
              incoterm: 'CIF',
              freightStatus: 'ACTUAL',
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('freight not set'), findsNothing);
      expect(find.byKey(const Key('freight_not_set_badge')), findsNothing);
    });

    testWidgets('ActualLandedCostSummary shows "freight not set" banner when freightStatus is MISSING',
        (WidgetTester tester) async {
      final calc = ActualLandedCostCalculationResponseModel(
        importFileId: 101,
        importFileCode: 'IMP-2026-001',
        financialSettlementStatus: 'PENDING_SETTLEMENT',
        currency: 'USD',
        fxRate: 50.0,
        allocationPreference: 'Value-Based',
        totalFobEgp: 500000.0,
        totalActualExpensesEgp: 100000.0,
        actualTotalLandedCostEgp: 600000.0,
        actualMarkupFactor: 1.20,
        varianceStatus: 'ON_BUDGET',
        varianceStatusAr: 'مطابق للميزانية',
        categoriesBreakdown: [],
        itemsBreakdown: [],
        summaryNotes: 'Test summary',
        freightStatus: 'MISSING',
      );

      await tester.pumpWidget(
        localizedApp(
          home: Scaffold(
            body: SingleChildScrollView(
              child: ActualLandedCostSummary(calc: calc),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('freight not set'), findsOneWidget);
      expect(find.byKey(const Key('freight_not_set_banner')), findsOneWidget);
    });

    testWidgets('ActualLandedCostSummary hides "freight not set" banner when freightStatus is ACTUAL',
        (WidgetTester tester) async {
      final calc = ActualLandedCostCalculationResponseModel(
        importFileId: 101,
        importFileCode: 'IMP-2026-001',
        financialSettlementStatus: 'PENDING_SETTLEMENT',
        currency: 'USD',
        fxRate: 50.0,
        allocationPreference: 'Value-Based',
        totalFobEgp: 500000.0,
        totalActualExpensesEgp: 150000.0,
        actualTotalLandedCostEgp: 650000.0,
        actualMarkupFactor: 1.30,
        varianceStatus: 'ON_BUDGET',
        varianceStatusAr: 'مطابق للميزانية',
        categoriesBreakdown: [],
        itemsBreakdown: [],
        summaryNotes: 'Test summary',
        freightStatus: 'ACTUAL',
      );

      await tester.pumpWidget(
        localizedApp(
          home: Scaffold(
            body: SingleChildScrollView(
              child: ActualLandedCostSummary(calc: calc),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.text('freight not set'), findsNothing);
      expect(find.byKey(const Key('freight_not_set_banner')), findsNothing);
    });
  });
}
