import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_locales.dart';
import 'package:frontend/features/financial_settlement/models/actual_landed_cost_model.dart';
import 'package:frontend/features/financial_settlement/models/estimated_landed_cost_model.dart';
import 'package:frontend/features/financial_settlement/models/invoices_aggregation_model.dart';
import 'package:frontend/features/financial_settlement/widgets/actual/actual_landed_cost_summary.dart';
import 'package:frontend/features/financial_settlement/widgets/estimated/est_landed_cost_summary.dart';
import 'package:frontend/features/financial_settlement/widgets/estimated/est_landed_cost_tables.dart';
import 'package:frontend/features/financial_settlement/widgets/invoices/final_settlement_invoices_table.dart';
import 'package:frontend/features/financial_settlement/widgets/invoices/final_settlement_kpis.dart';
import 'package:frontend/features/financial_settlement/widgets/invoices/final_settlement_signoff_form.dart';

import 'helpers/localized_app.dart';

void main() {
  group('FX B1/E Nullable Preview Models', () {
    test('EstimatedLandedCostSimulationModel & ExpenseItemModel preserve nulls from JSON', () {
      final model = EstimatedLandedCostSimulationModel.fromJson({
        'import_file_id': 1,
        'import_file_code': 'IMP-FX-1',
        'currency': null,
        'exchange_rate': 0.0,
        'incoterm': 'EXW',
        'total_fob_fc': 1000.0,
        'total_fob_egp': 0.0,
        'total_freight_egp': null,
        'total_expenses_egp': null,
        'total_landed_cost_egp': null,
        'total_landed_cost_fc': null,
        'average_markup_factor': null,
        'average_markup_percent': null,
        'executive_summary_ar': 'تعذر احتساب التكلفة التقديرية لغياب سعر الصرف.',
        'expenses_breakdown': [
          {
            'category': 'Ocean/Air Freight',
            'description': 'Estimated freight',
            'amount_fc': null,
            'currency': null,
            'amount_egp': null,
            'is_estimated': true,
          },
        ],
      });

      expect(model.currency, isNull);
      expect(model.totalFreightEgp, isNull);
      expect(model.totalExpensesEgp, isNull);
      expect(model.totalLandedCostEgp, isNull);
      expect(model.totalLandedCostFc, isNull);
      expect(model.averageMarkupFactor, isNull);
      expect(model.averageMarkupPercent, isNull);

      final exp = model.expensesBreakdown.single;
      expect(exp.amountFc, isNull);
      expect(exp.currency, isNull);
      expect(exp.amountEgp, isNull);
    });

    test('InvoicesAggregationResponseModel & AggregatedInvoiceItemModel preserve nulls from JSON', () {
      final agg = InvoicesAggregationResponseModel.fromJson({
        'import_file_id': 2,
        'import_file_code': 'IMP-FX-2',
        'supplier_name': 'Global Supplier',
        'currency': null,
        'exchange_rate': 0.0,
        'total_invoices_count': 1,
        'total_amount_egp': null,
        'total_paid_egp': 0.0,
        'total_remaining_egp': null,
        'total_net_payable_egp': null,
        'settlement_readiness_percent': null,
        'financial_settlement_status': 'PENDING_SETTLEMENT',
        'invoices': [
          {
            'invoice_id': 'COMM-1',
            'invoice_no': 'INV-NO-FX',
            'party_type': 'SUPPLIER',
            'party_type_ar': 'المورد الأجنبي',
            'party_name': 'Global Supplier',
            'category': 'Commercial Goods',
            'category_ar': 'قيمة البضاعة',
            'currency': null,
            'exchange_rate': null,
            'amount_fc': 5000.0,
            'amount_egp': null,
            'paid_amount_egp': 0.0,
            'remaining_amount_egp': null,
            'payment_status': 'UNPAID',
            'net_payable_egp': null,
          },
        ],
      });

      expect(agg.currency, isNull);
      expect(agg.totalAmountEgp, isNull);
      expect(agg.totalRemainingEgp, isNull);
      expect(agg.totalRemainingEgpKnown, isFalse);
      expect(agg.totalNetPayableEgp, isNull);
      expect(agg.settlementReadinessPercent, isNull);

      final inv = agg.invoices.single;
      expect(inv.currency, isNull);
      expect(inv.exchangeRate, isNull);
      expect(inv.amountEgp, isNull);
      expect(inv.remainingAmountEgp, isNull);
      expect(inv.netPayableEgp, isNull);
    });

    test('ActualLandedCostCalculationResponseModel preserves nulls from JSON', () {
      final calc = ActualLandedCostCalculationResponseModel.fromJson({
        'import_file_id': 3,
        'import_file_code': 'IMP-FX-3',
        'financial_settlement_status': 'DRAFT',
        'currency': null,
        'fx_rate': 0.0,
        'allocation_preference': 'Value-Based',
        'actual_total_fob_egp': null,
        'actual_total_expenses_egp': null,
        'actual_total_landed_cost_egp': null,
        'actual_markup_factor': null,
        'variance_status': 'NO_ESTIMATE',
        'variance_status_ar': 'لا يوجد تقدير',
        'categories_breakdown': const [],
        'items_breakdown': const [],
        'summary_notes': '',
      });

      expect(calc.currency, isNull);
      expect(calc.totalFobEgp, isNull);
      expect(calc.totalActualExpensesEgp, isNull);
      expect(calc.actualTotalLandedCostEgp, isNull);
      expect(calc.actualMarkupFactor, isNull);
    });
  });

  group('FX E Widgets Render Unavailable ("غير متاح" / "N/A") Instead of Zeros', () {
    testWidgets('EstLandedCostSummary & ExpensesTable render غير متاح for null preview totals', (tester) async {
      tester.view.physicalSize = const Size(1280, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final model = EstimatedLandedCostSimulationModel.fromJson({
        'import_file_id': 1,
        'import_file_code': 'IMP-FX-1',
        'currency': null,
        'exchange_rate': 0.0,
        'incoterm': 'FOB',
        'total_fob_fc': 1000.0,
        'total_fob_egp': 50000.0,
        'total_freight_egp': null,
        'total_expenses_egp': null,
        'total_landed_cost_egp': null,
        'total_landed_cost_fc': null,
        'average_markup_factor': null,
        'average_markup_percent': null,
        'freight_status': 'ESTIMATED',
        'executive_summary_ar': 'ملخص',
        'expenses_breakdown': [
          {
            'category': 'Freight',
            'description': 'نولون بدون سعر صرف',
            'amount_fc': null,
            'currency': null,
            'amount_egp': null,
          },
        ],
      });

      await tester.pumpWidget(
        localizedApp(
          locale: AppLocales.arabic,
          home: Scaffold(
            body: Builder(
              builder: (ctx) => SingleChildScrollView(
                child: Column(
                  children: [
                    EstLandedCostSummary(data: model),
                    EstLandedCostTables.buildExpensesTable(ctx, model),
                  ],
                ),
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      // Summary cards (freight/ins, landed cost, markup) + 2 expense cells display 'غير متاح'
      expect(find.text('غير متاح'), findsAtLeastNWidgets(4));
    });

    testWidgets('ActualLandedCostSummary renders غير متاح for null KPI values', (tester) async {
      tester.view.physicalSize = const Size(1280, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final calc = ActualLandedCostCalculationResponseModel.fromJson({
        'import_file_id': 3,
        'import_file_code': 'IMP-FX-3',
        'financial_settlement_status': 'DRAFT',
        'currency': null,
        'fx_rate': 0.0,
        'allocation_preference': 'Value-Based',
        'actual_total_fob_egp': null,
        'actual_total_expenses_egp': null,
        'actual_total_landed_cost_egp': null,
        'actual_markup_factor': null,
        'variance_status': 'NO_ESTIMATE',
        'variance_status_ar': 'لا يوجد تقدير',
        'categories_breakdown': const [],
        'items_breakdown': const [],
        'summary_notes': '',
      });

      await tester.pumpWidget(
        localizedApp(
          locale: AppLocales.arabic,
          home: Scaffold(
            body: SingleChildScrollView(
              child: ActualLandedCostSummary(calc: calc),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      // All 4 nullable KPI cards display 'غير متاح'
      expect(find.text('غير متاح'), findsNWidgets(4));
    });

    testWidgets('FinalSettlementKpis, InvoicesTable & SignoffForm show غير متاح and stay UNPAID on null',
        (tester) async {
      tester.view.physicalSize = const Size(1280, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final agg = InvoicesAggregationResponseModel.fromJson({
        'import_file_id': 2,
        'import_file_code': 'IMP-FX-2',
        'supplier_name': 'Global Supplier',
        'currency': null,
        'exchange_rate': 0.0,
        'total_invoices_count': 1,
        'total_amount_egp': null,
        'total_paid_egp': 0.0,
        'total_remaining_egp': null,
        'total_net_payable_egp': null,
        'settlement_readiness_percent': null,
        'financial_settlement_status': 'PENDING_SETTLEMENT',
        'invoices': [
          {
            'invoice_id': 'COMM-1',
            'invoice_no': 'INV-NO-FX',
            'party_type': 'SUPPLIER',
            'party_type_ar': 'المورد الأجنبي',
            'party_name': 'Global Supplier',
            'category': 'Commercial Goods',
            'category_ar': 'قيمة البضاعة',
            'currency': null,
            'exchange_rate': null,
            'amount_fc': 5000.0,
            'amount_egp': null,
            'paid_amount_egp': 0.0,
            'remaining_amount_egp': null,
            'payment_status': 'UNPAID',
            'net_payable_egp': null,
            'source_module': 'Commercial Invoice',
          },
        ],
      });

      final settledBy = TextEditingController();
      final notes = TextEditingController();
      addTearDown(settledBy.dispose);
      addTearDown(notes.dispose);

      await tester.pumpWidget(
        localizedApp(
          locale: AppLocales.arabic,
          home: Scaffold(
            body: SingleChildScrollView(
              child: Column(
                children: [
                  FinalSettlementKpis(data: agg),
                  FinalSettlementInvoicesTable(invoices: agg.invoices),
                  FinalSettlementSignoffForm(
                    settledByController: settledBy,
                    notesController: notes,
                    settlementReadinessPercent: agg.settlementReadinessPercent,
                    totalRemainingEgp: agg.totalRemainingEgp,
                    acknowledgeUnpaid: false,
                    onAcknowledgeChanged: (_) {},
                  ),
                ],
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      // KPI cards + table EGP/remaining cells display 'غير متاح'
      expect(find.text('غير متاح'), findsAtLeastNWidgets(5));
      // Unpaid invoice with null remaining_amount_egp must stay unpaid ("غير مسدد") and NOT "مسدد بالكامل"
      expect(find.text('مسدد بالكامل'), findsNothing);
      expect(find.text('غير مسدد'), findsOneWidget);
    });
  });
}
