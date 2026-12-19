import 'dart:convert';
import 'dart:io';
import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/features/currencies/models/currency_model.dart';
import 'package:frontend/features/currencies/providers/currencies_provider.dart';
import 'package:frontend/features/customs_clearance/models/customs_clearance_model.dart';
import 'package:frontend/features/customs_clearance/providers/customs_clearance_provider.dart';
import 'package:frontend/features/customs_consultation/models/customs_consultation_model.dart';
import 'package:frontend/features/customs_consultation/providers/customs_consultation_provider.dart';
import 'package:frontend/features/comprehensive_report/services/comprehensive_report_export_service.dart';
import 'package:frontend/features/import_documentation/models/customs_declaration_assessment.dart';
import 'package:frontend/features/customs_consultation/utils/customs_estimate_payload_builder.dart';
import 'package:frontend/features/customs_tariff/models/customs_tariff_model.dart';
import 'package:frontend/features/customs_tariff/providers/customs_tariff_provider.dart';
import 'package:frontend/features/customs_tariff/services/customs_pdf_service.dart';
import 'package:frontend/features/customs_tariff/widgets/duty_calculator/duty_calc_export_helper.dart';
import 'package:frontend/features/customs_tariff/widgets/duty_calculator/duty_calc_payload_helper.dart';
import 'package:frontend/features/import_documentation/models/import_documentation_model.dart';
import 'package:frontend/features/import_documentation/providers/import_documentation_provider.dart';
import 'package:frontend/features/import_documentation/services/customs_declaration46_calculator.dart';
import 'package:frontend/features/import_documentation/widgets/customs_declaration46/declaration46_calculation_helper.dart';
import 'package:frontend/features/import_documentation/widgets/customs_declaration46/declaration46_form_controllers.dart';
import 'package:frontend/features/import_documentation/widgets/customs_declaration46/declaration46_form_service.dart';
import 'package:frontend/features/import_documentation/widgets/customs_declaration46/declaration46_save_delegate.dart';
import 'package:frontend/features/import_documentation/widgets/form46_three_column_panel.dart';
import 'package:frontend/features/import_files/models/import_file_model.dart';
import 'package:frontend/features/import_files/providers/import_files_provider.dart';
import 'package:frontend/features/purchase_orders/models/purchase_order_model.dart';
import 'package:frontend/features/purchase_orders/providers/purchase_orders_provider.dart';
import 'package:pdf/widgets.dart' as pw;

import '../../helpers/localized_app.dart';

class _FakeForm46Ref implements Ref {
  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _OfflineFailingCustomsTariffNotifier extends CustomsTariffNotifier {
  _OfflineFailingCustomsTariffNotifier(List<CustomsTariffModel> tariffs)
      : super(ref: _FakeForm46Ref(), showInactive: false, search: '', dio: Dio()) {
    state = AsyncValue.data(tariffs);
  }

  @override
  Future<void> fetchTariffs() async {}

  @override
  Future<Map<String, dynamic>?> estimateMultiItemDuty(Map<String, dynamic> payload) async {
    throw DioException(
      requestOptions: RequestOptions(path: '/customs-tariff/estimate-multi-item'),
      type: DioExceptionType.connectionError,
    );
  }
}

class _StubImportFilesNotifier extends ImportFilesNotifier {
  final List<ImportFileModel> _files;
  _StubImportFilesNotifier(this._files) : super(Dio()) {
    state = AsyncValue.data(_files);
  }
  @override
  Future<void> fetchImportFiles({
    bool includeInactive = false,
    String? search,
    int? companyId,
    int? supplierId,
    String? status,
    String? owner,
  }) async {
    state = AsyncValue.data(_files);
  }
}

class _StubPurchaseOrdersNotifier extends StateNotifier<PurchaseOrdersState>
    implements PurchaseOrdersNotifier {
  _StubPurchaseOrdersNotifier(List<PurchaseOrderModel> pos)
      : super(PurchaseOrdersState(purchaseOrders: pos));
  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

class _StubCurrenciesNotifier extends CurrenciesNotifier {
  final List<CurrencyModel> _currencies;
  _StubCurrenciesNotifier(this._currencies) : super(Dio()) {
    state = AsyncValue.data(_currencies);
  }
  @override
  Future<void> fetchCurrencies({bool includeInactive = true, String? search}) async {
    state = AsyncValue.data(_currencies);
  }
}

class _CapturingCustomsClearanceNotifier extends CustomsClearanceNotifier {
  final List<CustomsClearanceModel> _records;
  Map<String, dynamic>? lastPayload;

  _CapturingCustomsClearanceNotifier(this._records) : super(Dio()) {
    state = AsyncValue.data(_records);
  }

  @override
  Future<void> fetchRecords({
    bool includeInactive = false,
    int? importFileId,
    String? status,
    String? search,
  }) async {
    state = AsyncValue.data(_records);
  }

  @override
  Future<CustomsClearanceModel?> registerDeclaration46(Map<String, dynamic> payload) async {
    lastPayload = Map<String, dynamic>.from(payload);
    final saved = CustomsClearanceModel.fromJson({
      'customs_clearance_id': 99,
      'clearance_code': 'CLR-99',
      'import_file_id': payload['import_file_id'] ?? 1,
      'declaration_46_no': payload['declaration_46_no'],
      'declaration_46_date': payload['declaration_46_date'],
      'customs_office_name': payload['customs_office_name'] ?? 'Alexandria Port Customs',
      'channel_type': payload['channel_type'] ?? 'Green',
      'actual_duty_source': payload['revised_is_local_estimate'] == true ? 'LOCAL_ESTIMATE' : 'NAFEZA_ACTUAL',
      'revised_exchange_rate': payload['revised_exchange_rate'],
      'revised_freight_egp': payload['revised_freight_egp'],
      'revised_insurance_egp': payload['revised_insurance_egp'],
      'revised_unloading_egp': payload['revised_unloading_egp'],
      'revised_extra_fees_egp': payload['revised_extra_fees_egp'],
      'revised_cif_egp': payload['revised_cif_egp'],
      'revised_import_duty_egp': payload['revised_import_duty_egp'],
      'revised_vat_egp': payload['revised_vat_egp'],
      'revised_total_duties_egp': payload['revised_total_duties_egp'],
      'import_duty_amount': payload['import_duty_amount'],
      'vat_amount': payload['vat_amount'],
      'total_duty_payable': payload['total_duty_payable'],
      'actual_duty_total': payload['actual_duty_total'],
      'nafeza_claim_number': payload['nafeza_claim_number'],
      'status': 'Under Customs Clearance',
      'payment_status': 'Unpaid',
      'created_at': '2026-12-18T10:00:00Z',
      'updated_at': '2026-12-18T10:00:00Z',
    });
    return saved;
  }
}

class _StubDraftBLNotifier extends DraftBLNotifier {
  _StubDraftBLNotifier() : super(Dio()) {
    state = const AsyncValue.data(<DraftBLReviewModel>[]);
  }
  @override
  Future<void> fetchReviews({
    int? importFileId,
    String? search,
    bool? isDraft,
  }) async {
    state = const AsyncValue.data(<DraftBLReviewModel>[]);
  }
}

class _StubConsultationsNotifier extends CustomsConsultationNotifier {
  final List<CustomsConsultationModel> _items;
  _StubConsultationsNotifier(this._items) : super(Dio()) {
    state = AsyncValue.data(_items);
  }
  @override
  Future<void> fetchConsultations({
    bool includeInactive = false,
    String? search,
    int? brokerId,
    int? poId,
    int? projectId,
    String? status,
  }) async {
    state = AsyncValue.data(_items);
  }
}

class _OnlineEngineCustomsTariffNotifier extends CustomsTariffNotifier {
  final Map<String, dynamic> _engineResponse;
  _OnlineEngineCustomsTariffNotifier(List<CustomsTariffModel> tariffs, this._engineResponse)
      : super(ref: _FakeForm46Ref(), showInactive: false, search: '', dio: Dio()) {
    state = AsyncValue.data(tariffs);
  }
  @override
  Future<void> fetchTariffs() async {}
  @override
  Future<Map<String, dynamic>?> estimateMultiItemDuty(Map<String, dynamic> payload) async =>
      _engineResponse;
}

String _extractPdfTextStreams(List<int> pdfBytes) {
  final raw = latin1.decode(pdfBytes, allowInvalid: true);
  final buf = StringBuffer(raw);
  final streamRegex = RegExp(r'stream\r?\n([\s\S]*?)\r?\nendstream');
  for (final match in streamRegex.allMatches(raw)) {
    final chunk = match.group(1);
    if (chunk == null) continue;
    try {
      final decoded = zlib.decode(latin1.encode(chunk));
      buf.writeln(utf8.decode(decoded, allowMalformed: true));
    } catch (_) {}
  }
  return buf.toString();
}

Map<String, dynamic> _decimalStringEngineResponse() {
  return {
    'currency': 'USD',
    'exchange_rate': '56.198624',
    'invoice_total_value_fc': '43704.00',
    'fob_value_egp': '2456104.66',
    'insurance_egp': '1591.00',
    'freight_egp': '435539.34',
    'unloading_egp': '8800.00',
    'cif_total_egp': '2902035.00',
    'additional_fees_egp': '10824.82',
    'total_duty_egp': '145101.75',
    'total_schedule_tax_egp': '0.00',
    'total_vat_egp': '426599.15',
    'total_customs_service_fee_egp': '29020.35',
    'total_development_fee_egp': '0.00',
    'total_import_fee_egp': '0.00',
    'total_inspection_fees_egp': '0.00',
    'items_taxes_total_egp': '600721.25',
    'grand_total_payable_egp': '611546.07',
    'lines': [
      {
        'line_no': 1,
        'hs_code': '5602290000',
        'value_fc': '43704.00',
        'cif_value_egp': '2902035.00',
        'customs_duty_rate': '5.00',
        'duty_egp': '145101.75',
        'schedule_tax_egp': '0.00',
        'vat_rate': '14.00',
        'vat_egp': '426599.15',
        'development_fee_egp': '0.00',
        'import_fee_egp': '0.00',
        'customs_service_fee_egp': '29020.35',
        'inspection_fee_egp': '0.00',
      },
    ],
    'fee_codes_breakdown': {
      'itemized_fees': [
        {'code': '77', 'name_ar': 'ضريبة مهن حرة', 'collection_group': 'رسم مستخلص', 'calculation_type': 'flat', 'calculated_amount': 50.0},
        {'code': '1', 'name_ar': 'ضريبة الوارد', 'collection_group': 'ضريبة جمارك', 'calculation_type': 'reference', 'calculated_amount': 145101.75},
        {'code': '3', 'name_ar': 'رسم مصاريف إدارية', 'collection_group': 'ضريبة جمارك', 'calculation_type': 'flat', 'calculated_amount': 4500.0},
        {'code': '37', 'name_ar': 'ضريبة أ.ت.ص', 'collection_group': 'أ.ت.ص', 'calculation_type': 'reference', 'calculated_amount': 29020.35},
        {'code': '32', 'name_ar': 'ضريبة قيمة مضافة', 'collection_group': 'ض.مبيعات', 'calculation_type': 'reference', 'calculated_amount': 426599.15},
        {'code': '390', 'name_ar': 'خدمات جمركية', 'collection_group': 'رسوم النافذة الموحدة', 'calculation_type': 'flat', 'calculated_amount': 1081.0},
        {'code': '392', 'name_ar': 'خدمات معلوماتية', 'collection_group': 'رسوم النافذة الموحدة', 'calculation_type': 'flat', 'calculated_amount': 3457.0},
        {'code': '394', 'name_ar': 'ضريبة قيمة مضافة على خدمات نافذة', 'collection_group': 'رسوم النافذة الموحدة', 'calculation_type': 'derived', 'calculated_amount': 635.32},
        {'code': 'XRAY', 'name_ar': 'فحص أشعة', 'collection_group': 'فحص أشعة', 'calculation_type': 'flat', 'calculated_amount': 880.0},
      ],
      'grand_total': 611546.07,
      'non_tax_total': 10824.82,
    },
  };
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  group('Phase 2: Engine Unloading, Tariff Export Contract, and Form 46', () {
    test('CustomsPdfService accepts Decimal strings without type cast error and prints exact totals', () async {
      final res = _decimalStringEngineResponse();
      final pdfBytes = await CustomsPdfService.generateMultiItemCustomsPdf(
        currency: 'USD',
        exchangeRate: 56.198624,
        totalFobFc: 43704.0,
        totalFobEgp: 2456104.66,
        insuranceEgp: 1591.0,
        freightEgp: 435539.34,
        additionalFeesEgp: 10824.82,
        totalCifEgp: 2902035.0,
        insuranceMode: 'Actual',
        freightMode: 'Actual',
        result: res,
        themeOverride: pw.ThemeData.withFont(
          base: pw.Font.helvetica(),
          bold: pw.Font.helveticaBold(),
        ),
      );

      final text = _extractPdfTextStreams(pdfBytes);
      expect(text, contains('611546.07'));
      expect(text, contains('145101.75'));
      expect(text, contains('426599.15'));
      expect(text, contains('29020.35'));
      expect(text, contains('[394]'));
      expect(text, contains('635.32'));
    });

    test('buildDutyCalculatorStatementTsv computes real line total, itemized_fees, and marks missing as dash', () {
      final res = _decimalStringEngineResponse();
      final tsv = buildDutyCalculatorStatementTsv(
        result: res,
        currency: 'USD',
        exchangeRate: 56.198624,
        fobEgp: 2456104.66,
        insEgp: 1591.0,
        frtEgp: 435539.34,
        additionalFeesEgp: 10824.82,
        cifEgp: 2902035.0,
        isArabic: false,
      );
      expect(tsv, contains('1\t5602290000\t2902035.00\t145101.75\t426599.15\t600721.25'));
      expect(tsv, isNot(contains('426599.15\t0.00')));
      expect(tsv, contains('394\tضريبة قيمة مضافة على خدمات نافذة\t635.32'));
      expect(tsv, contains('XRAY\tفحص أشعة\t880.00'));
      expect(tsv, contains('Grand Total\t\t611546.07'));

      final missingFieldsTsv = buildDutyCalculatorStatementTsv(
        result: {
          'lines': [
            {'line_no': 1, 'hs_code': '5602290000'},
          ],
        },
        currency: 'USD',
        exchangeRate: 56.0,
        fobEgp: 1000.0,
        insEgp: 0.0,
        frtEgp: 0.0,
        additionalFeesEgp: 0.0,
        cifEgp: 1000.0,
        isArabic: false,
      );
      expect(missingFieldsTsv, contains('1\t5602290000\t—\t—\t—\t—'));
    });

    test('Payloads include unloading_egp when positive and omit when zero', () {
      final dutyPayloadWith = DutyCalcPayloadHelper.buildPayload(
        selectedCurrency: 'USD',
        rate: 56.198624,
        actualIns: 1591.0,
        actualFrt: 435539.34,
        selectedFreightCurrency: 'USD',
        freightForeignAmount: 7750.0,
        hasInsuranceDoc: true,
        hasFreightDoc: true,
        additionalFees: 0.0,
        unloadingEgp: 8800.0,
        linesData: const [{'line_no': 1, 'hs_code': '5602290000', 'value_fc': 43704.0}],
      );
      expect(dutyPayloadWith['unloading_egp'], 8800.0);

      final dutyPayloadWithout = DutyCalcPayloadHelper.buildPayload(
        selectedCurrency: 'USD',
        rate: 56.198624,
        actualIns: 1591.0,
        actualFrt: 435539.34,
        selectedFreightCurrency: 'USD',
        freightForeignAmount: 7750.0,
        hasInsuranceDoc: true,
        hasFreightDoc: true,
        additionalFees: 0.0,
        linesData: const [{'line_no': 1, 'hs_code': '5602290000', 'value_fc': 43704.0}],
      );
      expect(dutyPayloadWithout.containsKey('unloading_egp'), isFalse);

      final tariff = CustomsTariffModel.fromJson({
        'tariff_id': 1,
        'hs_code': '5602290000',
        'hs_description': 'Felt',
        'customs_duty_rate': 5.0,
        'vat_rate': 14.0,
        'effective_from': '2026-01-01',
        'is_active': true,
        'created_at': '2026-01-01T00:00:00Z',
        'updated_at': '2026-01-01T00:00:00Z',
      });
      final poLine = POLineItemModel.fromJson({
        'item_id': 1,
        'po_id': 1,
        'tariff_id': 1,
        'hs_code': '5602290000',
        'description_ar': 'Felt',
        'quantity': 720,
        'unit_price': 60.7,
        'total_price': 43704.0,
      });
      final estPayload = CustomsEstimatePayloadBuilder.buildPayload(
        lines: [poLine],
        tariffs: [tariff],
        currency: 'USD',
        exchangeRate: 56.198624,
        unloadingEgp: 8800.0,
      );
      expect(estPayload?['unloading_egp'], 8800.0);
    });

    test('Form 46 helper puts discharge inside CIF and reads customs_value_egp from Nafeza extractor', () {
      final rev = Declaration46CalculationHelper.calculateRevised(
        fobForeign: 43704.0,
        fxRate: 56.198624,
        freight: 435539.34,
        insurance: 1591.0,
        discharge: 8800.0,
        newFees: 10824.82,
        dutyRate: 5.0,
        vatRate: 14.0,
        devRate: 0.0,
        serviceRate: 1.0,
        scheduleTaxRate: 0.0,
        importFeeRate: 0.0,
      );
      expect(rev.cif, closeTo(2902035.00, 0.01));
      expect(rev.duty, closeTo(145101.75, 0.01));
      expect(rev.vat, closeTo(426599.15, 0.01));
      expect(rev.total, closeTo(611546.07, 0.01));

      final ctrls = Declaration46FormControllers();
      Declaration46CalculationHelper.applyNafezaExtractedData(
        ext: {
          'declaration_no': '46-9911',
          'customs_value_egp': '2902035.00',
          'import_duty_egp': '145101.75',
          'vat_egp': '426599.15',
          'ats_egp': '29020.35',
          'other_fees': '10824.82',
        },
        controllers: ctrls,
      );
      expect(ctrls.actualCifCtrl.text, '2902035.00');
      expect(ctrls.actualDutyCtrl.text, '145101.75');
      expect(ctrls.actualVatCtrl.text, '426599.15');
      expect(ctrls.actualOtherFeesCtrl.text, '39845.17');
      expect(ctrls.actualTotalDutiesCtrl.text, '611546.07');
      ctrls.dispose();
    });

    test('Form46Calculator.calculateRevisedFigures uses developmentFeeRate for devFee (not atsRate/atsEgp)', () {
      final tariffWithDevFee = CustomsTariffModel.fromJson({
        'tariff_id': 99,
        'hs_code': '7306300000',
        'hs_description': 'Steel tubes',
        'customs_duty_rate': 5.0,
        'vat_rate': 14.0,
        'schedule_tax_rate': 0.0,
        'development_fee_rate': 2.5,
        'import_fee_rate': 0.0,
        'customs_service_fee_rate': 1.0,
        'effective_from': '2026-01-01',
        'is_active': true,
        'created_at': '2026-01-01T00:00:00Z',
        'updated_at': '2026-01-01T00:00:00Z',
      });

      final rev = Form46Calculator.calculateRevisedFigures(
        fobUsd: 43704.0,
        exchangeRate: 56.198624,
        tariff: tariffWithDevFee,
        estimateDate: '2026-12-18',
      );
      // CIF = 2,456,104.66; 1% ATS = 24,561.05; 2.5% devFee = 61,402.62
      expect(rev.atsRate, 1.0);
      expect(rev.atsEgp, closeTo(24561.05, 0.01));
      expect(rev.devFeeRate, 2.5);
      expect(rev.devFeeEgp, closeTo(61402.62, 0.01));
    });

    test('Parity: Form46Calculator.compute (Col A) and local fallback WITHOUT pre-supplied extraFees vs engine 611,546.07', () {
      final refTariff = CustomsTariffModel.fromJson({
        'tariff_id': 1,
        'hs_code': '5602290000',
        'hs_description': 'Nonwoven felt',
        'customs_duty_rate': 5.0,
        'vat_rate': 14.0,
        'schedule_tax_rate': 0.0,
        'development_fee_rate': 0.0,
        'import_fee_rate': 0.0,
        'customs_service_fee_rate': 1.0,
        'effective_from': '2026-01-01',
        'is_active': true,
        'created_at': '2026-01-01T00:00:00Z',
        'updated_at': '2026-01-01T00:00:00Z',
      });

      // Column A (FOB-only baseline: omits freight, insurance, unloading, and Nafeza fixed fees)
      final colA = Form46Calculator.compute(
        fobForeign: 43704.0,
        customsFxRate: 56.198624,
        tariff: refTariff,
      );
      expect(colA.cifEgp, closeTo(2456104.66, 0.01));
      expect(colA.importDutyEgp, closeTo(122805.23, 0.01));
      expect(colA.vatEgp, closeTo(361047.38, 0.01));
      expect(colA.otherFeesEgp, closeTo(24561.05, 0.01));
      expect(colA.totalDutiesEgp, closeTo(508413.66, 0.01)); // Gap vs engine 611,546.07 = -103,132.41

      // Local fallback calculateRevisedFigures WITHOUT pre-supplied extraFeesEgp (extraFeesEgp defaults to 0.0)
      final revNoExtra = Form46Calculator.calculateRevisedFigures(
        fobUsd: 43704.0,
        exchangeRate: 56.198624,
        bookingFreightUsd: 7750.0,
        insuranceEgp: 1591.0,
        unloadingEgp: 8800.0,
        tariff: refTariff,
        estimateDate: '2026-12-18',
      );
      expect(revNoExtra.cifEgp, closeTo(2902035.00, 0.01));
      expect(revNoExtra.importDutyEgp, closeTo(145101.75, 0.01));
      expect(revNoExtra.vatEgp, closeTo(426599.15, 0.01));
      expect(revNoExtra.atsEgp, closeTo(29020.35, 0.01));
      expect(revNoExtra.totalDutiesEgp, closeTo(600721.25, 0.01)); // Gap vs engine 611,546.07 = -10,824.82
    });

    testWidgets('Real user flow: loadForFile Col A, resolveRevisedForForm fallback shows Local Estimate badge & save warning', (tester) async {
      tester.view.physicalSize = const Size(1400, 1000);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(() => tester.view.resetPhysicalSize());

      final refTariff = CustomsTariffModel.fromJson({
        'tariff_id': 1,
        'hs_code': '5602290000',
        'hs_description': 'Nonwoven felt',
        'customs_duty_rate': 5.0,
        'vat_rate': 14.0,
        'schedule_tax_rate': 0.0,
        'development_fee_rate': 0.0,
        'import_fee_rate': 0.0,
        'customs_service_fee_rate': 1.0,
        'effective_from': '2026-01-01',
        'is_active': true,
        'created_at': '2026-01-01T00:00:00Z',
        'updated_at': '2026-01-01T00:00:00Z',
      });
      final po = PurchaseOrderModel.fromJson({
        'po_id': 1,
        'po_number': 'PO-REF-01',
        'import_file_id': 1,
        'items': [
          {'item_id': 1, 'po_id': 1, 'hs_code': '5602290000', 'quantity': 720, 'unit_price': 60.7, 'total_price': 43704.0},
        ],
      });
      final importFile = ImportFileModel(
        importFileId: 1,
        importFileCode: 'IMP-REF-01',
        companyName: 'Delta Co',
        supplierId: 1,
        supplierName: 'China Supplier',
        shipmentMode: 'Sea FCL',
        incotermCode: 'EXW',
        priority: 'Normal',
        shipmentCategory: 'Commercial',
        portOfDischarge: 'Alexandria Port',
        acidNumber: '1234567890123456789',
        form4No: 'F4-001',
        customFileNumber: 'BL-001',
        estimatedCost: 43704.0,
        estimatedCostCurrency: 'USD',
        status: 'Active',
        owner: 'Admin',
        progressPercent: 50.0,
        currentModule: 'Customs Clearance',
        currentStage: 'Declaration 46',
        nextAction: 'Submit Form 46',
        invoicesData: [InvoiceItemModel(invoiceNo: 'INV-1', amount: 43704.0, currency: 'USD')],
        packingListsData: const [],
        projectIds: const [],
        skippedStages: const [],
        createdAt: '2026-12-01T00:00:00Z',
        updatedAt: '2026-12-01T00:00:00Z',
      );
      final usd = CurrencyModel(
        currencyCode: 'USD',
        currencyName: 'USD',
        currencySymbol: r'$',
        latestCustomsRate: 56.198624,
      );

      late WidgetRef capturedRef;
      late Form46LoadedData colAData;
      Form46RevisedEstimate? fallbackRevised;
      final ctrls = Declaration46FormControllers();
      addTearDown(() => ctrls.dispose());
      final formKey = GlobalKey<FormState>();

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            importFilesProvider.overrideWith((_) => _StubImportFilesNotifier([importFile])),
            customsTariffProvider.overrideWith((_) => _OfflineFailingCustomsTariffNotifier([refTariff])),
            purchaseOrdersProvider.overrideWith((_) => _StubPurchaseOrdersNotifier([po])),
            currenciesProvider.overrideWith((_) => _StubCurrenciesNotifier([usd])),
            draftBLReviewsProvider.overrideWith((_) => _StubDraftBLNotifier()),
            customsConsultationsProvider.overrideWith((_) => _StubConsultationsNotifier(const [])),
          ],
          child: localizedApp(
            home: Scaffold(
              body: Consumer(
                builder: (context, ref, _) {
                  capturedRef = ref;
                  return SingleChildScrollView(
                    child: Form(
                      key: formKey,
                      child: Form46ThreeColumnPanel(
                        studyFigures: null,
                        appliedTariff: refTariff,
                        revisedFxRateCtrl: ctrls.revisedFxRateCtrl,
                        approvedFreightCtrl: ctrls.approvedFreightCtrl,
                        actualInsuranceCtrl: ctrls.actualInsuranceCtrl,
                        dischargeExpensesCtrl: ctrls.dischargeExpensesCtrl,
                        newCustomsFeesCtrl: ctrls.newCustomsFeesCtrl,
                        revisedCifCtrl: ctrls.revisedCifCtrl,
                        revisedDutyCtrl: ctrls.revisedDutyCtrl,
                        revisedVatCtrl: ctrls.revisedVatCtrl,
                        revisedOtherFeesCtrl: ctrls.revisedOtherFeesCtrl,
                        revisedTotalDutiesCtrl: ctrls.revisedTotalDutiesCtrl,
                        onRevisedVariableChanged: () {},
                        revisedIsLocalEstimate: true,
                        actualCifCtrl: ctrls.actualCifCtrl,
                        actualDutyCtrl: ctrls.actualDutyCtrl,
                        actualVatCtrl: ctrls.actualVatCtrl,
                        actualOtherFeesCtrl: ctrls.actualOtherFeesCtrl,
                        actualTotalDutiesCtrl: ctrls.actualTotalDutiesCtrl,
                        nafezaClaimNoCtrl: ctrls.nafezaClaimNoCtrl,
                        nafezaClaimDateCtrl: ctrls.nafezaClaimDateCtrl,
                        onActualComponentChanged: () {},
                        onNafezaDataExtracted: (_) {},
                      ),
                    ),
                  );
                },
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      // Badge must appear explicitly when Column B falls back to local estimation
      expect(find.byKey(const Key('form46LocalEstimateBadge')), findsOneWidget);
      expect(find.text('تقدير محلي'), findsOneWidget);

      // 1. Load Column A when BOTH duty_breakdown_json and engine fail: NO fake numbers, NO over10 lock
      colAData = CustomsDeclaration46FormService.loadForFile(capturedRef, 1);
      expect(colAData.figures?.totalDutiesEgp, isNull);
      expect(colAData.cifEgp, '');
      expect(colAData.totalDutiesEgp, '');
      final engColA = await CustomsDeclaration46FormService.resolveStudyFromEngine(
        capturedRef,
        1,
        declarationDate: DateTime(2026, 12, 18),
        baseline: colAData.figures,
      );
      expect(engColA, isNull);
      expect(
        Declaration46CalculationHelper.isVarianceOver10(
          studyTot: null,
          revisedTot: 600721.25,
          actualTot: 900000.0,
        ),
        isFalse,
      );

      // applyFormData leaves Column B and Column C empty (never copies Column A)
      ctrls.applyFormData(colAData);
      expect(ctrls.revisedTotalDutiesCtrl.text, '');
      expect(ctrls.actualTotalDutiesCtrl.text, '');

      // Saving when BOTH Column B and Column C are empty is rejected with an input prompt
      final saveContext = tester.element(find.byType(Form46ThreeColumnPanel));
      final blockedEmptySave = await Declaration46SaveDelegate.saveDeclaration46(
        context: saveContext,
        ref: capturedRef,
        l: AppLocalizations.of(saveContext),
        formKey: formKey,
        controllers: ctrls,
        selectedImportFileId: 1,
        selectedOffice: 'Alexandria Port Customs',
        selectedChannel: 'Green',
        declarationDate: DateTime(2026, 12, 18),
        matchedTariffs: [refTariff],
        studyFigures: colAData.figures,
      );
      expect(blockedEmptySave, isFalse);
      await tester.pump();
      expect(find.textContaining('يرجى إدخال قيم التقدير المعدل'), findsOneWidget);

      // 2. Call resolveRevisedForForm WITHOUT pre-supplied newCustomsFees when engine throws connectionError
      ctrls.revisedFxRateCtrl.text = '56.198624';
      ctrls.approvedFreightCtrl.text = '435539.34';
      ctrls.actualInsuranceCtrl.text = '1591.00';
      ctrls.dischargeExpensesCtrl.text = '8800.00';
      ctrls.newCustomsFeesCtrl.text = '0';

      fallbackRevised = await Declaration46CalculationHelper.resolveRevisedForForm(
        ref: capturedRef,
        controllers: ctrls,
        matchedTariffs: [refTariff],
        declarationDate: DateTime(2026, 12, 18),
        fobForeign: 43704.0,
        fallbackFxRate: 56.198624,
        appliedDutyRate: 5.0,
      );
      expect(fallbackRevised.isLocalEstimate, isTrue);
      expect(fallbackRevised.cif, closeTo(2902035.00, 0.01));
      expect(fallbackRevised.duty, closeTo(145101.75, 0.01));
      expect(fallbackRevised.vat, closeTo(426599.15, 0.01));
      expect(fallbackRevised.total, closeTo(600721.25, 0.01)); // Omits 10,824.82 Nafeza fixed fees

      // 3. Verify save warning dialog fires when saving a local estimate without actual Nafeza numbers
      ctrls.revisedTotalDutiesCtrl.text = fallbackRevised.total.toStringAsFixed(2);
      ctrls.dutyVarianceReasonCtrl.text = 'Local fallback check';
      final saveFuture = Declaration46SaveDelegate.saveDeclaration46(
        context: saveContext,
        ref: capturedRef,
        l: AppLocalizations.of(saveContext),
        formKey: formKey,
        controllers: ctrls,
        selectedImportFileId: 1,
        selectedOffice: 'Alexandria Port Customs',
        selectedChannel: 'Green',
        declarationDate: DateTime(2026, 12, 18),
        matchedTariffs: [refTariff],
        studyFigures: colAData.figures,
        revisedIsLocalEstimate: true,
      );
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('form46LocalEstimateSaveWarningDialog')), findsOneWidget);
      await tester.tap(find.text(AppLocalizations.of(saveContext).cancel));
      await tester.pumpAndSettle();
      expect(await saveFuture, isFalse);
    });

    testWidgets('Column A reads duty_breakdown_json then engine (611,546.07), and save refuses empty B & C even when A exists', (tester) async {
      final refTariff = CustomsTariffModel.fromJson({
        'tariff_id': 1,
        'hs_code': '5602290000',
        'hs_description': 'Nonwoven felt',
        'customs_duty_rate': 5.0,
        'vat_rate': 14.0,
        'schedule_tax_rate': 0.0,
        'development_fee_rate': 0.0,
        'import_fee_rate': 0.0,
        'customs_service_fee_rate': 1.0,
        'effective_from': '2026-01-01',
        'is_active': true,
        'created_at': '2026-01-01T00:00:00Z',
        'updated_at': '2026-01-01T00:00:00Z',
      });
      final po = PurchaseOrderModel.fromJson({
        'po_id': 1,
        'po_number': 'PO-REF-01',
        'import_file_id': 1,
        'items': [
          {'item_id': 1, 'po_id': 1, 'tariff_id': 1, 'hs_code': '5602290000', 'quantity': 720, 'unit_price': 60.7, 'total_price': 43704.0},
        ],
      });
      final importFile = ImportFileModel(
        importFileId: 1,
        importFileCode: 'IMP-REF-01',
        companyName: 'Delta Co',
        supplierId: 1,
        supplierName: 'China Supplier',
        shipmentMode: 'Sea FCL',
        incotermCode: 'EXW',
        priority: 'Normal',
        shipmentCategory: 'Commercial',
        portOfDischarge: 'Alexandria Port',
        acidNumber: '1234567890123456789',
        form4No: 'F4-001',
        customFileNumber: 'BL-001',
        estimatedCost: 43704.0,
        estimatedCostCurrency: 'USD',
        status: 'Active',
        owner: 'Admin',
        progressPercent: 50.0,
        currentModule: 'Customs Clearance',
        currentStage: 'Declaration 46',
        nextAction: 'Submit Form 46',
        invoicesData: [InvoiceItemModel(invoiceNo: 'INV-1', amount: 43704.0, currency: 'USD')],
        packingListsData: const [],
        projectIds: const [],
        skippedStages: const [],
        createdAt: '2026-12-01T00:00:00Z',
        updatedAt: '2026-12-01T00:00:00Z',
      );
      final usd = CurrencyModel(
        currencyCode: 'USD',
        currencyName: 'USD',
        currencySymbol: r'$',
        latestCustomsRate: 56.198624,
      );
      final savedConsultation = CustomsConsultationModel(
        consultationId: 10,
        consultationCode: 'CONS-10',
        title: 'Saved Study',
        importFileId: 1,
        brokerId: 1,
        brokerName: 'Broker',
        overallStatus: 'Finalized',
        estimatedDutiesEgp: 611546.07,
        dutyBreakdownJson: _decimalStringEngineResponse(),
        createdAt: '2026-12-18T10:00:00Z',
        updatedAt: '2026-12-18T10:00:00Z',
      );

      // Part A: Consultation with duty_breakdown_json feeds Column A directly (611,546.07)
      late WidgetRef refWithCons;
      final ctrls = Declaration46FormControllers();
      addTearDown(() => ctrls.dispose());
      final formKey = GlobalKey<FormState>();

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            importFilesProvider.overrideWith((_) => _StubImportFilesNotifier([importFile])),
            customsTariffProvider.overrideWith((_) => _OfflineFailingCustomsTariffNotifier([refTariff])),
            purchaseOrdersProvider.overrideWith((_) => _StubPurchaseOrdersNotifier([po])),
            currenciesProvider.overrideWith((_) => _StubCurrenciesNotifier([usd])),
            draftBLReviewsProvider.overrideWith((_) => _StubDraftBLNotifier()),
            customsConsultationsProvider.overrideWith((_) => _StubConsultationsNotifier([savedConsultation])),
          ],
          child: localizedApp(
            home: Scaffold(
              body: Consumer(
                builder: (context, ref, _) {
                  refWithCons = ref;
                  return Form(key: formKey, child: const SizedBox());
                },
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      final fromCons = CustomsDeclaration46FormService.loadForFile(refWithCons, 1);
      expect(fromCons.figures?.cifEgp, closeTo(2902035.00, 0.01));
      expect(fromCons.figures?.importDutyEgp, closeTo(145101.75, 0.01));
      expect(fromCons.figures?.vatEgp, closeTo(426599.15, 0.01));
      expect(fromCons.figures?.otherFeesEgp, closeTo(39845.17, 0.01));
      expect(fromCons.figures?.totalDutiesEgp, closeTo(611546.07, 0.01));

      ctrls.applyFormData(fromCons);
      expect(ctrls.totalDutyAndTaxesCtrl.text, '611546.07');
      expect(ctrls.revisedTotalDutiesCtrl.text, '');
      expect(ctrls.actualTotalDutiesCtrl.text, '');

      final ctxA = tester.element(find.byType(Form));
      final blockedEvenWithCons = await Declaration46SaveDelegate.saveDeclaration46(
        context: ctxA,
        ref: refWithCons,
        l: AppLocalizations.of(ctxA),
        formKey: formKey,
        controllers: ctrls,
        selectedImportFileId: 1,
        selectedOffice: 'Alexandria Port Customs',
        selectedChannel: 'Green',
        declarationDate: DateTime(2026, 12, 18),
        matchedTariffs: [refTariff],
        studyFigures: fromCons.figures,
      );
      expect(blockedEvenWithCons, isFalse);

      // Part B: No consultation breakdown -> resolveStudyFromEngine populates exact 611,546.07 from backend engine
      late WidgetRef refEngineOnly;
      await tester.pumpWidget(
        ProviderScope(
          key: UniqueKey(),
          overrides: [
            importFilesProvider.overrideWith((_) => _StubImportFilesNotifier([importFile])),
            customsTariffProvider.overrideWith(
              (_) => _OnlineEngineCustomsTariffNotifier([refTariff], _decimalStringEngineResponse()),
            ),
            purchaseOrdersProvider.overrideWith((_) => _StubPurchaseOrdersNotifier([po])),
            currenciesProvider.overrideWith((_) => _StubCurrenciesNotifier([usd])),
            draftBLReviewsProvider.overrideWith((_) => _StubDraftBLNotifier()),
            customsConsultationsProvider.overrideWith((_) => _StubConsultationsNotifier(const [])),
          ],
          child: localizedApp(
            home: Scaffold(
              body: Consumer(
                builder: (context, ref, _) {
                  refEngineOnly = ref;
                  return const SizedBox();
                },
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      final syncNoCons = CustomsDeclaration46FormService.loadForFile(refEngineOnly, 1);
      expect(syncNoCons.figures?.totalDutiesEgp, isNull);
      final asyncEngine = await CustomsDeclaration46FormService.resolveStudyFromEngine(
        refEngineOnly,
        1,
        declarationDate: DateTime(2026, 12, 18),
        baseline: syncNoCons.figures,
      );
      await tester.pumpAndSettle();
      expect(asyncEngine?.cifEgp, closeTo(2902035.00, 0.01));
      expect(asyncEngine?.importDutyEgp, closeTo(145101.75, 0.01));
      expect(asyncEngine?.vatEgp, closeTo(426599.15, 0.01));
      expect(asyncEngine?.otherFeesEgp, closeTo(39845.17, 0.01));
      expect(asyncEngine?.totalDutiesEgp, closeTo(611546.07, 0.01));
    });
  });

  group('Form 46 Local-Estimate Draft Isolation & Protection', () {
    testWidgets('Saving local estimate excludes actuals, reopens with local badge & blank C, protects NAFEZA_ACTUAL, and sends explicit zero C', (tester) async {
      final refTariff = CustomsTariffModel.fromJson({
        'tariff_id': 1,
        'hs_code': '5602290000',
        'hs_description': 'Nonwoven felt',
        'customs_duty_rate': 5.0,
        'vat_rate': 14.0,
        'schedule_tax_rate': 0.0,
        'development_fee_rate': 0.0,
        'import_fee_rate': 0.0,
        'customs_service_fee_rate': 1.0,
        'effective_from': '2026-01-01',
        'is_active': true,
        'created_at': '2026-01-01T00:00:00Z',
        'updated_at': '2026-01-01T00:00:00Z',
      });
      final usd = CurrencyModel(
        currencyCode: 'USD',
        currencyName: 'US Dollar',
        currencySymbol: '\$',
        latestCustomsRate: 56.198624,
      );
      final importFile = ImportFileModel(
        importFileId: 1,
        importFileCode: 'IMP-LOC-1',
        companyId: 1,
        companyName: 'Delta Co',
        supplierId: 1,
        supplierName: 'Supplier Ltd',
        currentModule: 'Customs Clearance',
        currentStage: 'Declaration 46',
        nextAction: 'Save Form 46',
        acidNumber: '1234567890123456789',
        form4No: 'F4-001',
        customFileNumber: 'BL-001',
        incotermCode: 'EXW',
        invoicesData: [InvoiceItemModel(invoiceNo: 'INV-1', amount: 43704.0, currency: 'USD')],
        packingListsData: const [],
        projectIds: const [],
        skippedStages: const [],
        createdAt: '2026-12-18T00:00:00Z',
        updatedAt: '2026-12-18T00:00:00Z',
      );
      final po = PurchaseOrderModel.fromJson({
        'po_id': 1,
        'po_number': 'PO-LOC-1',
        'import_file_id': 1,
        'items': [
          {'item_id': 1, 'po_id': 1, 'hs_code': '5602290000', 'quantity': 720, 'unit_price': 60.7},
        ],
      });

      final clearanceNotifier = _CapturingCustomsClearanceNotifier(const []);
      final ctrls = Declaration46FormControllers();
      addTearDown(() => ctrls.dispose());
      final formKey = GlobalKey<FormState>();
      late WidgetRef capturedRef;

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            importFilesProvider.overrideWith((_) => _StubImportFilesNotifier([importFile])),
            customsTariffProvider.overrideWith((_) => _OfflineFailingCustomsTariffNotifier([refTariff])),
            purchaseOrdersProvider.overrideWith((_) => _StubPurchaseOrdersNotifier([po])),
            currenciesProvider.overrideWith((_) => _StubCurrenciesNotifier([usd])),
            draftBLReviewsProvider.overrideWith((_) => _StubDraftBLNotifier()),
            customsConsultationsProvider.overrideWith((_) => _StubConsultationsNotifier(const [])),
            customsClearanceProvider.overrideWith((_) => clearanceNotifier),
          ],
          child: localizedApp(
            home: Scaffold(
              body: Consumer(
                builder: (context, ref, _) {
                  capturedRef = ref;
                  return Form(key: formKey, child: const SizedBox());
                },
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      // 1. Save local estimate when Column C is empty -> ONLY revised_* + LOCAL_ESTIMATE sent; actual_* omitted
      ctrls.declaration46NoCtrl.text = '46-LOC-DRAFT';
      ctrls.revisedFxRateCtrl.text = '56.1986';
      ctrls.revisedCifCtrl.text = '2902035.00';
      ctrls.revisedDutyCtrl.text = '145101.75';
      ctrls.revisedVatCtrl.text = '426599.15';
      ctrls.revisedOtherFeesCtrl.text = '29020.35';
      ctrls.revisedTotalDutiesCtrl.text = '600721.25';
      ctrls.dutyVarianceReasonCtrl.text = 'Local fallback draft';

      final ctx = tester.element(find.byType(Form));
      final saveFuture = Declaration46SaveDelegate.saveDeclaration46(
        context: ctx,
        ref: capturedRef,
        l: AppLocalizations.of(ctx),
        formKey: formKey,
        controllers: ctrls,
        selectedImportFileId: 1,
        selectedOffice: 'Alexandria Port Customs',
        selectedChannel: 'Green',
        declarationDate: DateTime(2026, 12, 18),
        matchedTariffs: [refTariff],
        studyFigures: null,
        revisedIsLocalEstimate: true,
      );
      await tester.pumpAndSettle();
      await tester.tap(find.text(AppLocalizations.of(ctx).save));
      await tester.pumpAndSettle();
      expect(await saveFuture, isTrue);

      final sent = clearanceNotifier.lastPayload!;
      expect(sent['revised_total_duties_egp'], 600721.25);
      expect(sent['revised_is_local_estimate'], isTrue);
      expect(sent['estimate_source'], 'LOCAL_ESTIMATE');
      expect(sent.containsKey('actual_duty_total'), isFalse);
      expect(sent.containsKey('total_duty_payable'), isFalse);
      expect(sent.containsKey('import_duty_amount'), isFalse);
      expect(sent.containsKey('vat_amount'), isFalse);

      // 2. Reopening via loadForFile restores Column B + revisedIsLocalEstimate=true and clears Column C
      final savedDraftModel = CustomsClearanceModel.fromJson({
        'customs_clearance_id': 99,
        'clearance_code': 'CLR-99',
        'import_file_id': 1,
        'declaration_46_no': '46-LOC-DRAFT',
        'customs_office_name': 'Alexandria Port Customs',
        'channel_type': 'Green',
        'actual_duty_source': 'LOCAL_ESTIMATE',
        'revised_cif_egp': 2902035.00,
        'revised_import_duty_egp': 145101.75,
        'revised_vat_egp': 426599.15,
        'revised_total_duties_egp': 600721.25,
        'total_duty_payable': 600721.25,
        'actual_duty_total': 600721.25,
        'status': 'Under Customs Clearance',
        'payment_status': 'Unpaid',
        'created_at': '2026-12-18T10:00:00Z',
        'updated_at': '2026-12-18T10:00:00Z',
      });
      final reloadNotifier = _CapturingCustomsClearanceNotifier([savedDraftModel]);
      final reloadFormKey = GlobalKey<FormState>();
      late WidgetRef reloadRef;
      await tester.pumpWidget(
        ProviderScope(
          key: UniqueKey(),
          overrides: [
            importFilesProvider.overrideWith((_) => _StubImportFilesNotifier([importFile])),
            customsTariffProvider.overrideWith((_) => _OfflineFailingCustomsTariffNotifier([refTariff])),
            purchaseOrdersProvider.overrideWith((_) => _StubPurchaseOrdersNotifier([po])),
            currenciesProvider.overrideWith((_) => _StubCurrenciesNotifier([usd])),
            draftBLReviewsProvider.overrideWith((_) => _StubDraftBLNotifier()),
            customsConsultationsProvider.overrideWith((_) => _StubConsultationsNotifier(const [])),
            customsClearanceProvider.overrideWith((_) => reloadNotifier),
          ],
          child: localizedApp(
            home: Scaffold(
              body: Consumer(
                builder: (context, ref, _) {
                  reloadRef = ref;
                  return Form(key: reloadFormKey, child: const SizedBox());
                },
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      final reopened = CustomsDeclaration46FormService.loadForFile(reloadRef, 1);
      expect(reopened.revisedIsLocalEstimate, isTrue);
      expect(reopened.revisedTotalDutiesEgp, 600721.25);
      expect(reopened.actualTotalDutiesEgp, isNull);
      ctrls.applyFormData(reopened);
      expect(ctrls.revisedTotalDutiesCtrl.text, '600721.25');
      expect(ctrls.actualTotalDutiesCtrl.text, '');

      // Official report export refuses LOCAL_ESTIMATE clearance
      final exportCtx = tester.element(find.byType(Form));
      await ComprehensiveReportExportService.exportToExcel(
        context: exportCtx,
        file: importFile,
        clearance: savedDraftModel,
      );
      await tester.pump();
      expect(find.byType(SnackBar), findsOneWidget);

      // 3. Attempting to replace existing NAFEZA_ACTUAL with a local estimate draft returns false
      final blockedOverwrite = await Declaration46SaveDelegate.saveDeclaration46(
        context: exportCtx,
        ref: reloadRef,
        l: AppLocalizations.of(exportCtx),
        formKey: reloadFormKey,
        controllers: ctrls,
        selectedImportFileId: 1,
        selectedOffice: 'Alexandria Port Customs',
        selectedChannel: 'Green',
        declarationDate: DateTime(2026, 12, 18),
        matchedTariffs: [refTariff],
        studyFigures: null,
        revisedIsLocalEstimate: true,
        existingActualDutySource: 'NAFEZA_ACTUAL',
      );
      expect(blockedOverwrite, isFalse);

      // 4. Explicit zero entered in Column C sends 0.0 (never treated as missing)
      ctrls.actualDutyCtrl.text = '0';
      ctrls.actualVatCtrl.text = '0';
      ctrls.actualOtherFeesCtrl.text = '0';
      ctrls.actualTotalDutiesCtrl.text = '0.00';
      ctrls.nafezaClaimNoCtrl.text = 'NAF-EXEMPT-0';
      final zeroOk = await Declaration46SaveDelegate.saveDeclaration46(
        context: exportCtx,
        ref: reloadRef,
        l: AppLocalizations.of(exportCtx),
        formKey: reloadFormKey,
        controllers: ctrls,
        selectedImportFileId: 1,
        selectedOffice: 'Alexandria Port Customs',
        selectedChannel: 'Green',
        declarationDate: DateTime(2026, 12, 18),
        matchedTariffs: [refTariff],
        studyFigures: null,
        revisedIsLocalEstimate: false,
      );
      expect(zeroOk, isTrue);
      expect(reloadNotifier.lastPayload!['actual_duty_total'], 0.0);
      expect(reloadNotifier.lastPayload!['total_duty_payable'], 0.0);
      expect(reloadNotifier.lastPayload!['import_duty_amount'], 0.0);
      expect(reloadNotifier.lastPayload!['vat_amount'], 0.0);
      await tester.pump(const Duration(seconds: 5));
    });

    testWidgets('calculateAssessment & loadClonedAssessment prefer consultation duty_breakdown_json for Column A', (tester) async {
      final refTariff = CustomsTariffModel.fromJson({
        'tariff_id': 1,
        'hs_code': '5602290000',
        'hs_description': 'Nonwoven felt',
        'customs_duty_rate': 5.0,
        'vat_rate': 14.0,
        'schedule_tax_rate': 0.0,
        'development_fee_rate': 0.0,
        'import_fee_rate': 0.0,
        'customs_service_fee_rate': 1.0,
        'effective_from': '2026-01-01',
        'is_active': true,
        'created_at': '2026-01-01T00:00:00Z',
        'updated_at': '2026-01-01T00:00:00Z',
      });
      final usd = CurrencyModel(
        currencyCode: 'USD',
        currencyName: 'US Dollar',
        currencySymbol: '\$',
        latestCustomsRate: 56.198624,
      );
      final importFile = ImportFileModel(
        importFileId: 1,
        importFileCode: 'IMP-CONS-1',
        companyId: 1,
        companyName: 'Delta Co',
        supplierId: 1,
        supplierName: 'Supplier Ltd',
        currentModule: 'Customs Clearance',
        currentStage: 'Declaration 46',
        nextAction: 'Save Form 46',
        acidNumber: '1234567890123456789',
        form4No: 'F4-001',
        customFileNumber: 'BL-001',
        incotermCode: 'EXW',
        invoicesData: [InvoiceItemModel(invoiceNo: 'INV-1', amount: 43704.0, currency: 'USD')],
        packingListsData: const [],
        projectIds: const [],
        skippedStages: const [],
        createdAt: '2026-12-18T00:00:00Z',
        updatedAt: '2026-12-18T00:00:00Z',
      );
      final po = PurchaseOrderModel.fromJson({
        'po_id': 1,
        'po_number': 'PO-CONS-1',
        'import_file_id': 1,
        'items': [
          {'item_id': 1, 'po_id': 1, 'hs_code': '5602290000', 'quantity': 720, 'unit_price': 60.7},
        ],
      });
      final savedConsultation = CustomsConsultationModel(
        consultationId: 11,
        consultationCode: 'CONS-11',
        importFileId: 1,
        brokerId: 1,
        brokerName: 'Broker',
        overallStatus: 'Finalized',
        title: 'Engine breakdown',
        estimatedDutiesEgp: 611546.07,
        dutyBreakdownJson: _decimalStringEngineResponse(),
        createdAt: '2026-12-18T10:00:00Z',
        updatedAt: '2026-12-18T10:00:00Z',
      );

      late WidgetRef ref;
      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            importFilesProvider.overrideWith((_) => _StubImportFilesNotifier([importFile])),
            customsTariffProvider.overrideWith((_) => _OfflineFailingCustomsTariffNotifier([refTariff])),
            purchaseOrdersProvider.overrideWith((_) => _StubPurchaseOrdersNotifier([po])),
            currenciesProvider.overrideWith((_) => _StubCurrenciesNotifier([usd])),
            customsConsultationsProvider.overrideWith((_) => _StubConsultationsNotifier([savedConsultation])),
          ],
          child: localizedApp(
            home: Scaffold(
              body: Consumer(builder: (context, r, _) {
                ref = r;
                return const SizedBox();
              }),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      final l10n = AppLocalizations.of(tester.element(find.byType(SizedBox)));
      final assessed = CustomsDeclarationAssessmentHelper.calculateAssessment(
        importFile,
        l10n,
        cachedTariffs: [refTariff],
        cachedPos: [po],
        cachedCurrencies: [usd],
        cachedConsultations: [savedConsultation],
      );
      expect(assessed.totalDutiesEgp, closeTo(611546.07, 0.01));

      final staleCloned = assessed.copyWith(totalDutiesEgp: 111.0, cifEgp: 222.0);
      final clonedLoaded = CustomsDeclaration46FormService.loadClonedAssessment(ref, staleCloned);
      expect(clonedLoaded.data.figures?.totalDutiesEgp, closeTo(611546.07, 0.01));
    });
  });
}
