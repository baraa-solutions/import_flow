import 'dart:convert';
import 'dart:io';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_localizations_ar.dart';
import 'package:frontend/features/customs_consultation/models/customs_consultation_model.dart';
import 'package:frontend/features/customs_consultation/services/customs_consultation_pdf_service.dart';
import 'package:frontend/features/customs_consultation/services/customs_export_service.dart';
import 'package:frontend/features/customs_consultation/services/nafeza_engine_breakdown_mapper.dart';
import 'package:pdf/widgets.dart' as pw;

/// Extracts uncompressed + FlateDecode stream text from generated PDF bytes.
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
    } catch (_) {
      // Not Flate-compressed or font binary stream
    }
  }
  return buf.toString();
}

Map<String, dynamic> _referenceEngineBreakdown() {
  return {
    'currency': 'USD',
    'exchange_rate': '56.198624',
    'fob_value_egp': '2456104.66',
    'insurance_egp': '1591.00',
    'freight_egp': '435539.34',
    'cif_total_egp': '2902035.00',
    'additional_fees_egp': '10824.82',
    'total_duty_egp': '145101.75',
    'total_vat_egp': '426599.15',
    'total_schedule_tax_egp': '0.00',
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
        'hs_description': 'Nonwoven felt',
        'value_fc': '43704.00',
        'qty': '720.00',
        'cif_value_egp': '2902035.00',
        'customs_duty_rate': '5.00',
        'duty_egp': '145101.75',
        'vat_rate': '14.00',
        'vat_base_egp': '3047136.75',
        'vat_egp': '426599.15',
        'schedule_tax_rate': '0.00',
        'schedule_tax_egp': '0.00',
        'development_fee_rate': '0.00',
        'development_fee_egp': '0.00',
        'customs_service_fee_rate': '1.00',
        'customs_service_fee_egp': '29020.35',
        'import_fee_egp': '0.00',
        'inspection_fee_egp': '0.00',
      },
    ],
    'fee_codes_breakdown': {
      'by_code': {
        '77': 50.0,
        '1': 145101.75,
        '3': 4500.0,
        '37': 29020.35,
        '32': 426599.15,
        '232': 100.0,
        '390': 1081.0,
        '392': 3457.0,
        '394': 635.32,
        '397': 5.0,
      },
      'by_group': {
        'رسم مستخلص': 50.0,
        'ضريبة جمارك': 149718.25,
        'أ.ت.ص': 29020.35,
        'ض.مبيعات': 426699.15,
        'رسوم النافذة الموحدة': 5178.32,
        'فحص أشعة': 880.0,
      },
      'group_items': {
        'رسم مستخلص': [
          {'code': '77', 'name_ar': 'ضريبة مهن حرة', 'calculation_type': 'flat', 'calculated_amount': 50.0},
        ],
        'ضريبة جمارك': [
          {'code': '60', 'name_ar': 'دمغة إقرار مميكن', 'calculation_type': 'flat', 'calculated_amount': 4.5},
          {'code': '74', 'name_ar': 'رسم خدمات مميكنة', 'calculation_type': 'flat', 'calculated_amount': 20.0},
          {'code': '107', 'name_ar': 'رسم تنمية محررات', 'calculation_type': 'flat', 'calculated_amount': 2.0},
          {'code': '250', 'name_ar': 'رسم طباعة بيان جمركي موحد', 'calculation_type': 'flat', 'calculated_amount': 55.0},
          {'code': '798', 'name_ar': 'رسم نموذج 19 ك م', 'calculation_type': 'flat', 'calculated_amount': 35.0},
          {'code': '1', 'name_ar': 'ضريبة الوارد', 'calculation_type': 'reference', 'calculated_amount': 145101.75},
          {'code': '3', 'name_ar': 'رسم مصاريف إدارية', 'calculation_type': 'flat', 'calculated_amount': 4500.0},
        ],
        'أ.ت.ص': [
          {'code': '37', 'name_ar': 'ضريبة أ.ت.ص', 'calculation_type': 'reference', 'calculated_amount': 29020.35},
        ],
        'ض.مبيعات': [
          {'code': '232', 'name_ar': 'تحت حساب قيمة مضافة', 'calculation_type': 'flat', 'calculated_amount': 100.0},
          {'code': '32', 'name_ar': 'ضريبة قيمة مضافة', 'calculation_type': 'reference', 'calculated_amount': 426599.15},
        ],
        'رسوم النافذة الموحدة': [
          {'code': '397', 'name_ar': 'صندوق تكريم الشهداء', 'calculation_type': 'flat', 'calculated_amount': 5.0},
          {'code': '390', 'name_ar': 'خدمات جمركية', 'calculation_type': 'flat', 'calculated_amount': 1081.0},
          {'code': '392', 'name_ar': 'خدمات معلوماتية', 'calculation_type': 'flat', 'calculated_amount': 3457.0},
          {'code': '394', 'name_ar': 'ضريبة قيمة مضافة على خدمات نافذة', 'calculation_type': 'derived', 'calculated_amount': 635.32},
        ],
        'فحص أشعة': [
          {'code': 'XRAY', 'name_ar': 'فحص أشعة', 'calculation_type': 'flat', 'calculated_amount': 880.0},
        ],
      },
      'grand_total': 611546.07,
      'non_tax_total': 10824.82,
    },
  };
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  final asciiTheme = pw.ThemeData.withFont(
    base: pw.Font.helvetica(),
    bold: pw.Font.helveticaBold(),
  );

  group('Phase 1: Replace 45/45/10 with actual engine breakdown', () {
    test('NafezaEngineBreakdownMapper reconstructs exact engine items and rejects null for legacy', () {
      expect(NafezaEngineBreakdownMapper.buildNafezaFromEngineBreakdown(null), isNull);
      expect(NafezaEngineBreakdownMapper.buildNafezaFromEngineBreakdown({}), isNull);

      final result = NafezaEngineBreakdownMapper.buildNafezaFromEngineBreakdown(
        _referenceEngineBreakdown(),
      );
      expect(result, isNotNull);
      expect(result!.grandTotal, closeTo(611546.07, 0.001));

      final itemsByCode = {
        for (final g in result.groups)
          for (final item in g.items) item.code: item.calculatedAmount,
      };
      expect(itemsByCode['1'], closeTo(145101.75, 0.001));
      expect(itemsByCode['32'], closeTo(426599.15, 0.001));
      expect(itemsByCode['37'], closeTo(29020.35, 0.001));
      expect(itemsByCode['3'], closeTo(4500.0, 0.001));
      expect(itemsByCode['XRAY'], closeTo(880.0, 0.001));
      expect(itemsByCode['394'], closeTo(635.32, 0.001));
    });

    test('PDF generation uses actual engine breakdown and never prints 45/45/10', () async {
      final session = CustomsConsultationModel(
        consultationId: 10,
        consultationCode: 'CUS-2026-010',
        title: 'Reference Consultation',
        brokerId: 1,
        brokerName: 'Broker',
        overallStatus: 'Pending Review',
        estimatedDutiesEgp: 611546.07,
        dutyBreakdownJson: _referenceEngineBreakdown(),
        createdAt: '2026-12-18T10:00:00Z',
        updatedAt: '2026-12-18T10:00:00Z',
      );

      final pdfBytes = await CustomsConsultationPdfService.generateConsultationPdf(
        session,
        themeOverride: asciiTheme,
      );
      final defaultThemePdfBytes = await CustomsConsultationPdfService.generateConsultationPdf(session);
      expect(latin1.decode(defaultThemePdfBytes.take(5).toList()), '%PDF-');
      expect(defaultThemePdfBytes.length, greaterThan(1000));
      expect(pdfBytes.length, greaterThan(500));
      final rawPdf = latin1.decode(pdfBytes, allowInvalid: true);
      expect(rawPdf.startsWith('%PDF'), isTrue);
      final pdfText = _extractPdfTextStreams(pdfBytes);
      // Verify exact engine numbers appear and 45/45/10 fabricated numbers do NOT appear
      expect(pdfText, contains('611546.07'));
      expect(pdfText, contains('145101.75'));
      expect(pdfText, contains('426599.15'));
      expect(pdfText, contains('29020.35'));
      expect(pdfText, isNot(contains('275195.73')));
      expect(pdfText, isNot(contains('61154.61')));
    });

    test('Legacy consultation (null dutyBreakdownJson) prints only known total and no estimated items', () async {
      final legacy = CustomsConsultationModel(
        consultationId: 11,
        consultationCode: 'CUS-LEGACY-11',
        title: 'Legacy Consultation',
        brokerId: 1,
        brokerName: 'Broker',
        overallStatus: 'Pending Review',
        estimatedDutiesEgp: 611546.07,
        dutyBreakdownJson: null,
        createdAt: '2026-12-01T10:00:00Z',
        updatedAt: '2026-12-01T10:00:00Z',
      );

      final pdfBytes = await CustomsConsultationPdfService.generateConsultationPdf(
        legacy,
        themeOverride: asciiTheme,
      );
      final defaultLegacyPdfBytes = await CustomsConsultationPdfService.generateConsultationPdf(legacy);
      expect(latin1.decode(defaultLegacyPdfBytes.take(5).toList()), '%PDF-');
      final pdfText = _extractPdfTextStreams(pdfBytes);
      expect(pdfText, contains('611546.07'));
      expect(pdfText, isNot(contains('275195.73')));
      expect(pdfText, isNot(contains('61154.61')));
      expect(pdfText, isNot(contains('[390]')));
      expect(pdfText, isNot(contains('[32]')));

      const l10n = AppLocalizationsAr();
      final csvText = CustomsExportService.buildCustomsStudyCsvContent(
        l: l10n,
        isArabic: true,
        title: legacy.title,
        importFileCode: 'IMP-OLD',
        brokerName: legacy.brokerName,
        currency: 'EGP',
        exchangeRate: 1.0,
        totalFreightEgp: 0.0,
        totalInsuranceEgp: 0.0,
        calcLines: const [],
        nafezaResult: null,
        brokerQuoteItems: const [],
        knownEstimatedTotalEgp: legacy.estimatedDutiesEgp,
      );
      expect(csvText, contains('التفصيل غير متاح'));
      expect(csvText, contains('611546.07'));
      expect(csvText, isNot(contains('275195.73')));
      expect(csvText, isNot(contains('[390]')));
    });

    test('Consultation CSV export includes exact Nafeza boxes 34, 36, and 38 for reference breakdown', () {
      const l10n = AppLocalizationsAr();
      final breakdown = _referenceEngineBreakdown();
      final nafeza = NafezaEngineBreakdownMapper.buildNafezaFromEngineBreakdown(breakdown)!;
      final calcLines = NafezaEngineBreakdownMapper.buildCalcRowsFromEngineBreakdown(breakdown);

      final csvText = CustomsExportService.buildCustomsStudyCsvContent(
        l: l10n,
        isArabic: true,
        title: 'Reference Consultation Export',
        importFileCode: 'IMP-REF-01',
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
    });
  });
}
