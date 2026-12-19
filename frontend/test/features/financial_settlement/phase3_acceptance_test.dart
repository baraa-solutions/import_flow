import 'dart:convert';
import 'dart:io';
import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/api_error_text.dart';
import 'package:frontend/core/localization/app_locales.dart';
import 'package:frontend/core/localization/app_localizations_ar.dart';
import 'package:frontend/core/services/xlsx_workbook_builder.dart';
import 'package:frontend/features/customs_consultation/models/customs_consultation_model.dart';
import 'package:frontend/features/customs_consultation/services/customs_consultation_pdf_service.dart';
import 'package:frontend/features/customs_consultation/services/customs_export_service.dart';
import 'package:frontend/features/customs_consultation/services/nafeza_engine_breakdown_mapper.dart';
import 'package:frontend/features/customs_tariff/services/customs_pdf_service.dart';
import 'package:frontend/features/customs_tariff/widgets/duty_calculator/duty_calc_export_helper.dart';
import 'package:frontend/features/financial_settlement/models/actual_landed_cost_model.dart';
import 'package:frontend/features/financial_settlement/models/financial_settlement_model.dart';
import 'package:frontend/features/financial_settlement/providers/financial_settlement_provider.dart';
import 'package:frontend/features/financial_settlement/widgets/actual/actual_landed_cost_summary.dart';
import 'package:frontend/features/financial_settlement/widgets/actual_landed_cost_dialog.dart';
import 'package:frontend/features/import_documentation/services/customs_declaration46_calculator.dart';
import 'package:frontend/features/import_documentation/widgets/customs_declaration46/declaration46_calculation_helper.dart';
import 'package:pdf/widgets.dart' as pw;

import '../../helpers/localized_app.dart';

Map<String, dynamic> _referenceBreakdownPayload() {
  final itemizedFees = [
    {'code': '1', 'name_ar': 'ضريبة الوارد', 'collection_group': 'ضريبة جمارك', 'calculation_type': 'reference', 'calculated_amount': '145101.75'},
    {'code': '3', 'name_ar': 'رسم مصاريف إدارية', 'collection_group': 'ضريبة جمارك', 'calculation_type': 'flat', 'calculated_amount': '4500.00'},
    {'code': '60', 'name_ar': 'دمغة إقرار مميكن', 'collection_group': 'ضريبة جمارك', 'calculation_type': 'flat', 'calculated_amount': '4.50'},
    {'code': '74', 'name_ar': 'رسم خدمات مميكنة', 'collection_group': 'ضريبة جمارك', 'calculation_type': 'flat', 'calculated_amount': '20.00'},
    {'code': '107', 'name_ar': 'رسم تنمية محررات', 'collection_group': 'ضريبة جمارك', 'calculation_type': 'flat', 'calculated_amount': '2.00'},
    {'code': '250', 'name_ar': 'رسم طباعة بيان جمركي موحد', 'collection_group': 'ضريبة جمارك', 'calculation_type': 'flat', 'calculated_amount': '55.00'},
    {'code': '798', 'name_ar': 'رسم نموذج 19 ك م', 'collection_group': 'ضريبة جمارك', 'calculation_type': 'flat', 'calculated_amount': '35.00'},
    {'code': '32', 'name_ar': 'ضريبة قيمة مضافة', 'collection_group': 'ض.مبيعات', 'calculation_type': 'reference', 'calculated_amount': '426599.15'},
    {'code': '232', 'name_ar': 'تحت حساب قيمة مضافة', 'collection_group': 'ض.مبيعات', 'calculation_type': 'flat', 'calculated_amount': '100.00'},
    {'code': '37', 'name_ar': 'ضريبة أ.ت.ص', 'collection_group': 'أ.ت.ص', 'calculation_type': 'reference', 'calculated_amount': '29020.35'},
    {'code': '77', 'name_ar': 'ضريبة مهن حرة', 'collection_group': 'رسم مستخلص', 'calculation_type': 'flat', 'calculated_amount': '50.00'},
    {'code': '390', 'name_ar': 'خدمات جمركية', 'collection_group': 'رسوم النافذة الموحدة', 'calculation_type': 'flat', 'calculated_amount': '1081.00'},
    {'code': '392', 'name_ar': 'خدمات معلوماتية', 'collection_group': 'رسوم النافذة الموحدة', 'calculation_type': 'flat', 'calculated_amount': '3457.00'},
    {'code': '394', 'name_ar': 'ضريبة قيمة مضافة على خدمات نافذة', 'collection_group': 'رسوم النافذة الموحدة', 'calculation_type': 'derived', 'calculated_amount': '635.32'},
    {'code': '397', 'name_ar': 'صندوق تكريم الشهداء', 'collection_group': 'رسوم النافذة الموحدة', 'calculation_type': 'flat', 'calculated_amount': '5.00'},
    {'code': 'XRAY', 'name_ar': 'فحص أشعة', 'collection_group': 'فحص أشعة', 'calculation_type': 'flat', 'calculated_amount': '880.00'},
  ];

  return {
    'statement_no': 'REF-NAFEZA-2026',
    'currency': 'USD',
    'exchange_rate': '56.198624',
    'total_fob_egp': '2456104.66',
    'total_cif_egp': '2902035.00',
    'total_duty_egp': '145101.75',
    'total_vat_egp': '426599.15',
    'total_schedule_tax_egp': '0.00',
    'total_development_fee_egp': '0.00',
    'total_import_fee_egp': '0.00',
    'total_customs_service_fee_egp': '29020.35',
    'total_inspection_fees_egp': '880.00',
    'additional_fees_egp': '9944.82',
    'grand_total_payable_egp': '611546.07',
    'lines': [
      {
        'line_no': 1,
        'hs_code': '5602290000',
        'item_name': 'Nonwoven felt textile',
        'origin_country': 'CN',
        'quantity': '720',
        'unit': 'PCS',
        'value_fc': '43704.00',
        'fob_allocated_egp': '2456104.66',
        'freight_allocated_egp': '435539.34',
        'insurance_allocated_egp': '1591.00',
        'unloading_allocated_egp': '8800.00',
        'cif_value_egp': '2902035.00',
        'customs_duty_rate': '5.00',
        'duty_egp': '145101.75',
        'vat_rate': '14.00',
        'vat_egp': '426599.15',
        'schedule_tax_egp': '0.00',
        'customs_service_fee_egp': '29020.35',
        'development_fee_egp': '0.00',
        'line_total_duties_and_taxes_egp': '600721.25',
      }
    ],
    'fee_codes_breakdown': {
      'by_code': {
        '1': '145101.75',
        '3': '4500.00',
        '32': '426599.15',
        '37': '29020.35',
        '390': '1081.00',
        '392': '3457.00',
        '394': '635.32',
        '397': '5.00',
        'XRAY': '880.00',
      },
      'by_group': {
        'ضريبة جمارك': '149718.25',
        'ض.مبيعات': '426699.15',
        'أ.ت.ص': '29020.35',
        'رسم مستخلص': '50.00',
        'رسوم النافذة الموحدة': '5178.32',
        'فحص أشعة': '880.00',
      },
      'itemized_fees': itemizedFees,
      'grand_total': '611546.07',
    },
  };
}

pw.ThemeData _offlinePdfTheme() {
  final tahoma = File(r'C:\Windows\Fonts\tahoma.ttf');
  final tahomaBold = File(r'C:\Windows\Fonts\tahomabd.ttf');
  if (tahoma.existsSync()) {
    final reg = ByteData.sublistView(tahoma.readAsBytesSync());
    final bold = tahomaBold.existsSync()
        ? ByteData.sublistView(tahomaBold.readAsBytesSync())
        : reg;
    return pw.ThemeData.withFont(base: pw.Font.ttf(reg), bold: pw.Font.ttf(bold));
  }
  return pw.ThemeData.withFont(base: pw.Font.helvetica(), bold: pw.Font.helveticaBold());
}

String _pythonExe() => r'F:\Sorour_Logistics\.venv\Scripts\python.exe';

String _extractPdfTextWithFitz(String pdfPath) {
  final res = Process.runSync(
    _pythonExe(),
    [
      '-X',
      'utf8',
      '-c',
      'import sys, unicodedata, fitz; doc = fitz.open(sys.argv[1]); '
          'raw = "\\n".join(p.get_text("text") for p in doc); '
          'norm = unicodedata.normalize("NFKC", raw); '
          'norm_rev = "\\n".join(line[::-1] for line in norm.splitlines()); '
          'print(norm + "\\n---REV---\\n" + norm_rev)',
      pdfPath,
    ],
    stdoutEncoding: utf8,
  );
  expect(res.exitCode, 0, reason: 'PyMuPDF stderr: ${res.stderr}');
  return res.stdout.toString();
}

String _extractXlsxCellsWithOpenpyxl(String xlsxPath) {
  final res = Process.runSync(
    _pythonExe(),
    [
      '-X',
      'utf8',
      '-c',
      'import sys, openpyxl; wb = openpyxl.load_workbook(sys.argv[1], data_only=True); '
          'print("\\n".join(" | ".join("" if c is None else str(c) for c in row) for s in wb.sheetnames for row in wb[s].iter_rows(values_only=True)))',
      xlsxPath,
    ],
    stdoutEncoding: utf8,
  );
  expect(res.exitCode, 0, reason: 'openpyxl stderr: ${res.stderr}');
  return res.stdout.toString();
}

class _Phase3MockSettlementNotifier extends FinancialSettlementNotifier {
  final ActualLandedCostCalculationResponseModel calc;
  final Object? approveError;

  _Phase3MockSettlementNotifier(this.calc, {this.approveError}) : super(Dio()) {
    state = const AsyncValue.data(<LandedCostSettlementModel>[]);
  }

  @override
  Future<void> fetchSettlements({
    bool includeInactive = false,
    int? importFileId,
    String? status,
    String? search,
    int? skip,
    int? limit,
  }) async {
    state = const AsyncValue.data(<LandedCostSettlementModel>[]);
  }

  @override
  Future<ActualLandedCostCalculationResponseModel> calculateActualLandedCost(
    int importFileId, {
    String allocationPreference = 'Value-Based',
    String? notes,
  }) async {
    return calc;
  }

  @override
  Future<ApproveActualLandedCostResponseModel> approveActualLandedCost({
    required int importFileId,
    required String approvedBy,
    String allocationPreference = 'Value-Based',
    String? notes,
  }) async {
    if (approveError != null) throw approveError!;
    throw UnimplementedError();
  }
}

void main() {
  test('Generated PDFs and real .xlsx Excel contain exact reference numbers and Nafeza boxes 34/36/38', () async {
    final tmpDir = Directory.systemTemp.createTempSync('if_phase3_accept_');
    addTearDown(() => tmpDir.deleteSync(recursive: true));
    final breakdown = _referenceBreakdownPayload();
    final theme = _offlinePdfTheme();

    final session = CustomsConsultationModel(
      consultationId: 101,
      consultationCode: 'CONS-REF-101',
      title: 'Reference Study',
      brokerId: 1,
      brokerName: 'Broker',
      importFileId: 1,
      importFileCode: 'IMP-REF-2026',
      overallStatus: 'Finalized',
      estimatedDutiesEgp: 611546.07,
      createdAt: '2026-12-18T12:00:00',
      updatedAt: '2026-12-18T12:00:00',
      dutyBreakdownJson: breakdown,
    );

    // 1a. Consultation PDF generated & read via fitz
    final consPdfBytes = await CustomsConsultationPdfService.generateConsultationPdf(
      session,
      themeOverride: theme,
    );
    final consPdfFile = File('${tmpDir.path}\\consultation_ref.pdf')..writeAsBytesSync(consPdfBytes);
    final consPdfText = _extractPdfTextWithFitz(consPdfFile.path);
    for (final numStr in ['611546.07', '145101.75', '426599.15', '29020.35', '600721.25', '10824.82', '2902035.00']) {
      expect(consPdfText, contains(numStr), reason: 'Consultation PDF missing $numStr');
    }
    expect(consPdfText, contains('34'));
    expect(consPdfText, contains('36'));
    expect(consPdfText, contains('38'));
    expect(consPdfText.contains('275195.73'), isFalse);
    expect(consPdfText.contains('617740.89'), isFalse);

    // 1b. Tariff PDF generated & read via fitz
    final tariffPdfBytes = await CustomsPdfService.generateMultiItemCustomsPdf(
      currency: 'USD',
      exchangeRate: 56.198624,
      totalFobFc: 43704.00,
      totalFobEgp: 2456104.66,
      insuranceEgp: 1591.00,
      freightEgp: 435539.34,
      additionalFeesEgp: 9944.82,
      totalCifEgp: 2902035.00,
      insuranceMode: 'ACTUAL',
      freightMode: 'ACTUAL',
      result: breakdown,
      themeOverride: theme,
    );
    final tariffPdfFile = File('${tmpDir.path}\\tariff_ref.pdf')..writeAsBytesSync(tariffPdfBytes);
    final tariffPdfText = _extractPdfTextWithFitz(tariffPdfFile.path);
    for (final numStr in ['611546.07', '145101.75', '426599.15', '29020.35', '2902035.00', '4500.00', '880.00']) {
      expect(tariffPdfText, contains(numStr), reason: 'Tariff PDF missing $numStr');
    }

    // 2. Real .xlsx workbook generated via XlsxWorkbookBuilder & read via openpyxl
    final nafeza = NafezaEngineBreakdownMapper.buildNafezaFromEngineBreakdown(breakdown)!;
    final calcLines = NafezaEngineBreakdownMapper.buildCalcRowsFromEngineBreakdown(breakdown);
    const l10n = AppLocalizationsAr();
    final csvText = CustomsExportService.buildCustomsStudyCsvContent(
      l: l10n,
      isArabic: true,
      title: 'Reference Study',
      importFileCode: 'IMP-REF-2026',
      brokerName: 'Broker',
      currency: 'USD',
      exchangeRate: 56.198624,
      totalFreightEgp: 435539.34,
      totalInsuranceEgp: 1591.00,
      calcLines: calcLines,
      nafezaResult: nafeza,
      brokerQuoteItems: const [],
    );
    expect(csvText, contains('600721.25'));
    expect(csvText, contains('10824.82'));
    expect(csvText, contains('611546.07'));

    final xlsxBytes = XlsxWorkbookBuilder.build(
      sheetName: 'Nafeza_Reference',
      headers: const ['HS Code', 'Customs Value', 'Import Duty', 'VAT', 'ATS (37)', 'Box 34 Taxes', 'Box 36 Additional Fees', 'Box 38 Grand Total'],
      rows: <List<dynamic>>[
        ...calcLines.map((row) => [
              row.hsCode,
              row.cifEgp,
              row.dutyAmountEgp,
              row.vatAmountEgp,
              row.customsServiceFeeAmountEgp,
              row.totalTaxesAndDutiesEgp,
              double.parse((nafeza.grandTotal - row.totalTaxesAndDutiesEgp).toStringAsFixed(2)),
              nafeza.grandTotal,
            ]),
        ['Summary Metric', 'Nafeza Box', 'Amount EGP', '', '', '', '', ''],
        ['Item Taxes Total', '34', calcLines.fold<double>(0.0, (s, r) => s + r.totalTaxesAndDutiesEgp), '', '', '', '', ''],
        ['Additional Fees Total', '36', double.parse((nafeza.grandTotal - calcLines.fold<double>(0.0, (s, r) => s + r.totalTaxesAndDutiesEgp)).toStringAsFixed(2)), '', '', '', '', ''],
        ['Grand Total Nafeza Statement', '38', nafeza.grandTotal, '', '', '', '', ''],
      ],
      additionalSections: [
        XlsxWorkbookSection(
          title: 'Fee Codes',
          headers: const ['Code', 'Description', 'Group', 'Amount EGP'],
          rows: nafeza.groups
              .expand((g) => g.items.map((i) => <dynamic>[i.code, i.nameAr, g.groupName, i.calculatedAmount]))
              .toList(),
        ),
      ],
    );
    final xlsxFile = File('${tmpDir.path}\\nafeza_ref.xlsx')..writeAsBytesSync(xlsxBytes);
    final extractedXlsx = _extractXlsxCellsWithOpenpyxl(xlsxFile.path);
    for (final numStr in ['2902035', '145101.75', '426599.15', '29020.35', '600721.25', '10824.82', '611546.07', '4500', '880']) {
      expect(extractedXlsx, contains(numStr), reason: 'XLSX missing $numStr');
    }

    // 2b. Verify buildDutyCalculatorStatementTsv line total & fee items too
    final tsv = buildDutyCalculatorStatementTsv(
      result: breakdown,
      currency: 'USD',
      exchangeRate: 56.198624,
      fobEgp: 2456104.66,
      insEgp: 1591.00,
      frtEgp: 435539.34,
      additionalFeesEgp: 9944.82,
      cifEgp: 2902035.00,
      isArabic: true,
    );
    expect(tsv, contains('600721.25'));
    expect(tsv, contains('611546.07'));
  });

  test('Legacy record (duty_breakdown_json = null) PDF & CSV print ONLY known total + warning, zero estimated rows', () async {
    final tmpDir = Directory.systemTemp.createTempSync('if_phase3_legacy_');
    addTearDown(() => tmpDir.deleteSync(recursive: true));
    final legacySession = CustomsConsultationModel(
      consultationId: 102,
      consultationCode: 'CONS-LEGACY-102',
      title: 'Legacy Consultation',
      brokerId: 1,
      brokerName: 'Broker',
      importFileId: 1,
      importFileCode: 'IMP-LEGACY-01',
      overallStatus: 'Finalized',
      estimatedDutiesEgp: 611546.07,
      createdAt: '2026-12-01T00:00:00',
      updatedAt: '2026-12-01T00:00:00',
      dutyBreakdownJson: null,
    );

    final pdfBytes = await CustomsConsultationPdfService.generateConsultationPdf(
      legacySession,
      themeOverride: _offlinePdfTheme(),
    );
    final pdfFile = File('${tmpDir.path}\\consultation_legacy.pdf')..writeAsBytesSync(pdfBytes);
    final extracted = _extractPdfTextWithFitz(pdfFile.path);
    final normalizedPdf = extracted.replaceAll(RegExp(r'\s+'), ' ');
    expect(normalizedPdf, contains('611546.07'));
    expect(normalizedPdf, contains('التفصيل غير متاح'));
    for (final forbidden in ['275195.73', '61154.61', '617740.89', '750.00']) {
      expect(extracted.contains(forbidden), isFalse, reason: 'Legacy PDF printed fabricated $forbidden');
    }

    const l10n = AppLocalizationsAr();
    final csv = CustomsExportService.buildCustomsStudyCsvContent(
      l: l10n,
      isArabic: true,
      title: 'Legacy Study',
      importFileCode: 'IMP-LEGACY-01',
      brokerName: 'Broker',
      currency: 'USD',
      exchangeRate: 56.198624,
      totalFreightEgp: 435539.34,
      totalInsuranceEgp: 1591.00,
      calcLines: const [],
      nafezaResult: null,
      brokerQuoteItems: const [],
      knownEstimatedTotalEgp: 611546.07,
    );
    expect(csv, contains('التفصيل غير متاح'));
    expect(csv, contains('611546.07'));
    expect(csv.contains('275195.73'), isFalse);
  });

  test('Form 46 calculator & helper exclude ATS from VAT base and put discharge in CIF (exact 611,546.07, not 618,524.47)', () {
    final revCalc = Form46Calculator.calculateRevisedFigures(
      fobUsd: 43704.00,
      exchangeRate: 56.198624,
      bookingFreightUsd: 7750.00,
      insuranceEgp: 1591.00,
      unloadingEgp: 8800.00,
      dutyRateOverride: 5.0,
      vatRateOverride: 14.0,
      atsRateOverride: 1.0,
      extraFeesEgp: 10824.82,
    );
    expect(revCalc.cifEgp, closeTo(2902035.00, 0.01));
    expect(revCalc.importDutyEgp, closeTo(145101.75, 0.01));
    expect(revCalc.vatEgp, closeTo(426599.15, 0.01));
    expect(revCalc.atsEgp, closeTo(29020.35, 0.01));
    expect(revCalc.totalDutiesEgp, closeTo(611546.07, 0.01));

    final helper = Declaration46CalculationHelper.calculateRevised(
      fobForeign: 43704.00,
      fxRate: 56.198624,
      freight: 435539.34,
      insurance: 1591.00,
      discharge: 8800.00,
      newFees: 10824.82,
      dutyRate: 5.0,
      vatRate: 14.0,
      devRate: 0.0,
      serviceRate: 1.0,
      scheduleTaxRate: 0.0,
      importFeeRate: 0.0,
    );
    expect(helper.cif, closeTo(2902035.00, 0.01));
    expect(helper.vat, closeTo(426599.15, 0.01));
    expect(helper.total, closeTo(611546.07, 0.01));
  });

  testWidgets('ActualLandedCostSummary warns & ActualLandedCostDialog surfaces verbatim 409 error on missing components', (tester) async {
    tester.view.physicalSize = const Size(1400, 1000);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(() {
      tester.view.resetPhysicalSize();
      tester.view.resetDevicePixelRatio();
    });
    const mismatchMsg = SettlementMessageModel(
      code: 'SETTLEMENT_CUSTOMS_COMPONENTS_INCOMPLETE',
      severity: 'warning',
      params: {
        'invoice_no': '46-REF-01',
        'c_duty': 611546.07,
        'components_sum': 600721.25,
        'difference_egp': 10824.82,
        'missing_components': ['schedule_tax_amount', 'development_fee_amount', 'customs_service_fees', 'lab_service_fees'],
        'missing_components_ar': 'ضريبة الجدول (schedule_tax_amount)، رسم التنمية (development_fee_amount)، رسوم الخدمات الجمركية / نافذة (customs_service_fees)، رسوم الفحص والمعامل / م82 (lab_service_fees)',
        'missing_components_en': 'Schedule Tax (schedule_tax_amount), Customs Service Fees (customs_service_fees), Lab Fees (lab_service_fees)',
      },
    );

    final calc = ActualLandedCostCalculationResponseModel(
      importFileId: 1,
      importFileCode: 'IMP-REF-2026',
      financialSettlementStatus: 'INVOICES_SETTLED',
      currency: 'USD',
      fxRate: 56.198624,
      allocationPreference: 'Value-Based',
      totalFobEgp: 2456104.66,
      totalActualExpensesEgp: 611546.07,
      actualTotalLandedCostEgp: 3067650.73,
      actualMarkupFactor: 1.249,
      varianceStatus: 'MATCHED',
      varianceStatusAr: 'مطابق',
      summaryNotes: 'ملخص',
      categoriesBreakdown: const [],
      itemsBreakdown: const [],
      freightStatus: 'ACTUAL',
      messages: const [mismatchMsg],
    );

    // 1. Verify ActualLandedCostSummary banner renders component names + numeric diff
    await tester.pumpWidget(
      localizedApp(
        locale: AppLocales.arabic,
        home: Scaffold(body: ActualLandedCostSummary(calc: calc)),
      ),
    );
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('customs_components_mismatch_banner')), findsOneWidget);
    expect(find.textContaining('10,824.82'), findsOneWidget);
    expect(find.textContaining('customs_service_fees'), findsOneWidget);

    // 2. Verify ActualLandedCostDialog surfaces verbatim 409 detail.message on Approve click
    const backend409Msg =
        'لا يمكن اعتماد التسوية لعدم تطابق مكونات البيان الجمركي (46-REF-01): '
        'إجمالي الجمارك 611,546.07 ج.م ومجموع المكونات المدخلة 600,721.25 ج.م — '
        'الفرق +10,824.82 ج.م. المكونات الناقصة/غير المسجلة: customs_service_fees, lab_service_fees.';

    final err409 = DioException(
      requestOptions: RequestOptions(path: '/api/v1/financial-settlement/approve-actual-landed-cost'),
      type: DioExceptionType.badResponse,
      response: Response(
        requestOptions: RequestOptions(path: '/api/v1/financial-settlement/approve-actual-landed-cost'),
        statusCode: 409,
        data: {
          'detail': {
            'code': ApiErrorCode.settlementCustomsComponentsIncomplete,
            'message': backend409Msg,
            'message_en': 'Cannot approve settlement: components mismatch diff +10,824.82 EGP.',
            'difference_egp': 10824.82,
          },
        },
      ),
    );

    final notifier = _Phase3MockSettlementNotifier(calc, approveError: err409);
    await tester.pumpWidget(
      ProviderScope(
        overrides: [financialSettlementProvider.overrideWith((ref) => notifier)],
        child: localizedApp(
          locale: AppLocales.arabic,
          home: const Scaffold(
            body: ActualLandedCostDialog(
              importFileId: 1,
              importFileCode: 'IMP-REF-2026',
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    await tester.enterText(find.byKey(const Key('actualLandedCostApprovedByField')), 'Finance Auditor');
    await tester.tap(find.byKey(const Key('actualLandedCostApproveBtn')));
    await tester.pumpAndSettle();

    expect(find.byKey(const Key('actualLandedCostApproveErrorBanner')), findsOneWidget);
    expect(find.textContaining('10,824.82'), findsWidgets);
    expect(find.textContaining('customs_service_fees'), findsWidgets);
    expect(find.text(backend409Msg), findsWidgets);
  });
}
