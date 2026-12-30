import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/utils/app_format.dart';
import 'package:frontend/features/air_freight/widgets/air_shipment_form_dialog.dart';
import 'package:frontend/features/currencies/models/currency_model.dart';
import 'package:frontend/features/customs_tariff/widgets/duty_calculator/duty_calc_payload_helper.dart';
import 'package:frontend/features/customs_tariff/widgets/duty_calculator/duty_calculator_state.dart';
import 'package:frontend/features/financial_approval/widgets/estimated_budget/estimated_budget_form_state.dart';
import 'package:frontend/features/import_documentation/widgets/customs_declaration46/declaration46_calculation_helper.dart';
import 'package:frontend/features/import_documentation/widgets/customs_declaration46/declaration46_form_controllers.dart';
import 'package:frontend/features/import_documentation/widgets/customs_declaration46/declaration46_form_service.dart';
import 'package:frontend/features/import_documentation/widgets/po_reconciliation/po_reconciliation_client_extractor.dart';
import 'package:frontend/features/import_files/models/import_file_model.dart';
import 'package:frontend/features/purchase_orders/models/purchase_order_model.dart';
import 'package:frontend/features/shipping_scenarios/models/shipping_scenario_model.dart';
import 'package:frontend/features/shipping_scenarios/widgets/carrier_option_evaluation_tile.dart';

void main() {
  group('AppFormat.rateInput preserves full FX rate precision', () {
    test('keeps 4dp for exact <=4dp rates and preserves >4dp CBE rates', () {
      expect(AppFormat.rateInput(null), '');
      expect(AppFormat.rateInput(double.nan), '');
      expect(AppFormat.rateInput(double.infinity), '');
      expect(AppFormat.rateInput(double.negativeInfinity), '');
      expect(AppFormat.rateInput(0.0), '0.0000');
      expect(AppFormat.rateInput(-0.0), '0.0000');
      expect(AppFormat.rateInput(-49.5), '-49.5000');
      expect(AppFormat.rateInput(-56.198624), '-56.198624');
      expect(AppFormat.rateInput(49.5), '49.5000');
      expect(AppFormat.rateInput(50.1234), '50.1234');
      expect(AppFormat.rateInput(56.198624), '56.198624');
      expect(AppFormat.rateInput(0.00001234), '0.00001234');
      expect(AppFormat.rateInput(50.123456789), '50.123456789');
      expect(AppFormat.rateInput(1e-9), '1e-9');
      expect(
        () => AppFormat.rateInput(1.0, minDecimals: -1),
        throwsA(isA<AssertionError>()),
      );
      expect(
        () => AppFormat.rateInput(1.0, minDecimals: 5, maxDecimals: 3),
        throwsA(isA<AssertionError>()),
      );
    });
  });

  group('AirShipmentFormDialog.buildPayload', () {
    test('preserves unrounded freight_total_amount in API payload', () {
      final payload = AirShipmentFormDialog.buildPayload(
        importFileId: 7,
        masterAwb: '176-12345675',
        houseAwb: 'HAWB-1',
        airlineName: 'EgyptAir',
        flightNumber: 'MS985',
        originAirport: 'PVG',
        destinationAirport: 'CAI',
        actualWeightKg: 10.125,
        chargeableWeightKg: 12.345,
        ratePerKg: 3.456,
        currency: 'USD',
        status: 'DRAFT',
        notes: 'precision check',
      );

      expect(payload['freight_total_amount'], 12.345 * 3.456);
      expect(payload['freight_total_amount'], isNot(42.66));
    });
  });

  group('Declaration 46 unrounded engine handling & FX rate inputs', () {
    test('figuresFromEngineBreakdown preserves unrounded intermediate and total math', () {
      final figs = Declaration46CalculationHelper.figuresFromEngineBreakdown({
        'cif_total_egp': 1000.1234,
        'total_duty_egp': 50.006,
        'total_vat_egp': 147.0181,
        'total_schedule_tax_egp': 1.111,
        'total_development_fee_egp': 2.222,
        'total_customs_service_fee_egp': 3.333,
        'total_import_fee_egp': 0.0,
        'total_trade_remedy_duty_egp': 4.444,
        'total_inspection_fees_egp': 0.0,
        'additional_fees_egp': 5.555,
        'exchange_rate': 56.198624,
        'invoice_total_value_fc': 100.333,
      });

      expect(figs, isNotNull);
      expect(figs!.exchangeRate, 56.198624);
      expect(figs.fobEgp, 100.333 * 56.198624);
      expect(figs.vatBaseEgp, 1000.1234 + 50.006 + 4.444);
      const expectedGrand = 50.006 + 147.0181 + 1.111 + 2.222 + 3.333 + 4.444 + 5.555;
      expect(figs.totalDutiesEgp, closeTo(expectedGrand, 1e-12));
      expect(figs.otherFeesEgp, closeTo(expectedGrand - 50.006 - 147.0181, 1e-12));
    });

    test('Declaration46FormControllers keeps >4dp revised FX rate intact', () {
      final ctrls = Declaration46FormControllers();
      ctrls.applyFormData(Form46LoadedData(
        acidNumber: '',
        form4Number: '',
        blNumber: '',
        form46No: '46-1',
        declarationDate: DateTime(2026, 12, 18),
        selectedOffice: 'Alexandria Port Customs',
        matchedTariffs: const [],
        appliedDutyRate: null,
        figuresMissing: const [],
        cifEgp: '',
        importDutyEgp: '',
        vatEgp: '',
        otherFeesEgp: '',
        totalDutiesEgp: '',
        hasExemption: false,
        regulatoryApprovals: const [],
        revisedExchangeRate: 56.198624,
      ));

      expect(ctrls.revisedFxRateCtrl.text, '56.198624');
      ctrls.dispose();
    });
  });

  group('PO reconciliation fallback preserves unrounded variance params', () {
    test('stores exact unrounded variance_amount/pct and difference_qty/pct', () {
      final file = ImportFileModel(
        importFileId: 1,
        importFileCode: 'IMP-2026-0001',
        companyName: 'ECO ASSOCIATES',
        supplierName: 'SUPPLIER CO',
        currentModule: 'Import Documentation',
        currentStage: 'PO Reconciliation',
        nextAction: 'Review',
        estimatedCostCurrency: 'USD',
        createdAt: '2026-01-01T00:00:00Z',
        updatedAt: '2026-01-01T00:00:00Z',
      );
      final po = PurchaseOrderModel.fromJson({
        'po_id': 1,
        'po_number': 'PO-1',
        'import_file_id': 1,
        'currency_code': 'USD',
        'total_amount_fob': 1000.0,
        'total_gross_weight_kg': 300.0,
        'items': const [],
      });

      final result = PoReconciliationClientExtractor.performClientSideFallbackExtraction(
        invText: 'TOTAL INVOICE AMOUNT 1010.3456 USD',
        plText: 'Gross weight kg 310.789',
        currentFile: file,
        linkedPO: po,
        finalInvoiceNumber: 'INV-1',
        invoiceItems: const [],
        packingItems: const [],
      );

      final discrepancies = (result['header_discrepancies'] as List).cast<Map<String, dynamic>>();
      final amtRow = discrepancies.firstWhere((r) => r['field_name'] == 'total_amount');
      final amtParams = amtRow['details_params'] as Map<String, dynamic>;
      expect(amtParams['variance_amount'], closeTo(10.3456, 1e-9));
      expect(amtParams['variance_pct'], closeTo(1.03456, 1e-9));
      // Display text remains cleanly formatted to 2dp via SystemMessageRenderer.
      expect(amtRow['details'], contains('10.35'));

      final wtRow = discrepancies.firstWhere((r) => r['field_name'] == 'gross_weight');
      final wtParams = wtRow['details_params'] as Map<String, dynamic>;
      expect(wtParams['difference_qty'], closeTo(10.789, 1e-9));
      expect(wtParams['difference_pct'], closeTo(10.789 / 300.0 * 100.0, 1e-9));
      expect(wtRow['details'], contains('10.79'));
    });
  });

  group('CarrierOptionEvaluationTile.withComputedTotal', () {
    test('preserves fractional cents instead of rounding to whole integer', () {
      final item = ShippingScenarioItemModel(
        providerName: 'Test Line',
        vesselName: 'MV Test',
        sailingDate: '2026-12-01',
        estimatedArrivalDate: '2026-12-20',
        quotationCurrency: 'USD',
        container40ftApplicable: true,
        container40ftQty: 1,
        container40ftPrice: 1234.56,
        container40ftCurrency: 'USD',
        documentFeesApplicable: true,
        documentFeesPrice: 12.75,
        documentFeesCurrency: 'USD',
      );
      final usd = CurrencyModel(
        currencyCode: 'USD',
        currencyName: 'US Dollar',
        currencySymbol: r'$',
        latestCommercialRate: 50.123456,
      );

      final updated = CarrierOptionEvaluationTile.withComputedTotal(item, [usd]);
      expect(updated.totalQuotationAmount, closeTo(1247.31, 1e-9));
      expect(updated.totalQuotationAmount, isNot(1247.0));
    });
  });

  group('EstimatedBudgetFormState & DutyCalcPayloadHelper FX rate inputs', () {
    test('EstimatedBudgetFormState.rateText keeps >4dp FX rate precision', () {
      final state = EstimatedBudgetFormState();
      expect(state.rateText(56.198624), '56.198624');
      expect(state.rateText(49.5), '49.5000');
      expect(state.rateText(0), '');
      expect(state.rateText(null), '');
      state.dispose();
    });

    test('DutyCalcPayloadHelper.applyBackendResult keeps >4dp exchange_rate', () {
      final state = DutyCalculatorState();
      DutyCalcPayloadHelper.applyBackendResult(
        res: {'exchange_rate': 56.198624},
        state: state,
        replaceLines: false,
      );
      expect(state.exchangeRateCtrl.text, '56.198624');
      state.dispose();
    });
  });
}
