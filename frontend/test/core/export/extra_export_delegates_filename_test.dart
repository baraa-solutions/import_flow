import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/export/export_language.dart';
import 'package:frontend/core/export/export_language_resolver.dart';
import 'package:frontend/core/services/export_delegates/dynamic_report_export_delegate.dart';
import 'package:frontend/core/services/export_delegates/shipment_updates_export_delegate.dart';

void main() {
  final today = const ExportLanguageResolver(lang: ExportLanguage.en)
      .formatDate(DateTime.now());
  final datePattern = RegExp(r'^\d{4}-\d{2}-\d{2}$');

  group('DynamicReportExportDelegate filename and date formatting', () {
    test('uses ExportLanguageResolver.buildDynamicFileName with prefix', () {
      final csvAr = DynamicReportExportDelegate.buildFileName(
        fileNamePrefix: 'Reports_CUSTOM',
        templateTitle: 'Ignored Template',
        extension: 'csv',
        isAr: true,
      );
      final pdfEn = DynamicReportExportDelegate.buildFileName(
        fileNamePrefix: 'Reports_CUSTOM',
        templateTitle: 'Ignored Template',
        extension: '.pdf',
        isAr: false,
      );

      expect(csvAr, equals('Reports_CUSTOM_تقرير_ديناميكي_$today.csv'));
      expect(pdfEn, equals('Reports_CUSTOM_Dynamic_Report_$today.pdf'));
    });

    test('falls back to templateTitle then Sorour_Logistics', () {
      final fromTemplate = DynamicReportExportDelegate.buildFileName(
        fileNamePrefix: '   ',
        templateTitle: 'Monthly Summary',
        extension: 'csv',
        isAr: false,
      );
      final fromDefault = DynamicReportExportDelegate.buildFileName(
        fileNamePrefix: null,
        templateTitle: '',
        extension: 'pdf',
        isAr: true,
      );

      expect(fromTemplate, equals('Monthly_Summary_Dynamic_Report_$today.csv'));
      expect(fromDefault, equals('Sorour_Logistics_تقرير_ديناميكي_$today.pdf'));
    });

    test('sanitizes forbidden filename characters and whitespace', () {
      final sanitized = DynamicReportExportDelegate.buildFileName(
        fileNamePrefix: 'A/B:C*D?E"F<G>H|I   Report',
        extension: 'csv',
        isAr: false,
      );

      expect(
        sanitized,
        equals('A_B_C_D_E_F_G_H_I_Report_Dynamic_Report_$today.csv'),
      );
      expect(sanitized.contains(RegExp(r'[\\/:*?"<>|]')), isFalse);
    });

    test('standardizes exported dates to YYYY-MM-DD', () {
      expect(
        DynamicReportExportDelegate.formatDateSafe('2026-12-26 14:35:10'),
        equals('2026-12-26'),
      );
      expect(
        DynamicReportExportDelegate.formatDateSafe('2026-12-26T09:00:00Z'),
        equals('2026-12-26'),
      );
      expect(
        DynamicReportExportDelegate.formatDateSafe(DateTime(2026, 3, 5)),
        equals('2026-03-05'),
      );
      expect(DynamicReportExportDelegate.formatDateSafe(null), equals('-'));
      expect(DynamicReportExportDelegate.formatDateSafe(''), equals('-'));
      expect(datePattern.hasMatch(today), isTrue);
    });
  });

  group('ShipmentUpdatesExportDelegate filename and date formatting', () {
    test('uses ExportLanguageResolver.buildDynamicFileName with shipmentCode', () {
      final csvAr = ShipmentUpdatesExportDelegate.buildFileName(
        shipmentCode: 'IMP-2026-042',
        extension: 'csv',
        isAr: true,
      );
      final pdfEn = ShipmentUpdatesExportDelegate.buildFileName(
        shipmentCode: 'IMP-2026-042',
        extension: 'pdf',
        isAr: false,
      );

      expect(csvAr, equals('IMP-2026-042_تحديثات_الشحنات_$today.csv'));
      expect(pdfEn, equals('IMP-2026-042_Shipment_Updates_$today.pdf'));
    });

    test('falls back to Sorour_Logistics and sanitizes shipmentCode', () {
      final fallback = ShipmentUpdatesExportDelegate.buildFileName(
        shipmentCode: '  ',
        extension: 'csv',
        isAr: false,
      );
      final sanitized = ShipmentUpdatesExportDelegate.buildFileName(
        shipmentCode: 'SHP/2026:01 *Test*',
        extension: 'pdf',
        isAr: true,
      );

      expect(fallback, equals('Sorour_Logistics_Shipment_Updates_$today.csv'));
      expect(sanitized, equals('SHP_2026_01__Test__تحديثات_الشحنات_$today.pdf'));
    });

    test('builds sanitized slip PDF filename via ExportLanguageResolver', () {
      final slipAr = ShipmentUpdatesExportDelegate.buildSlipFileName(
        updateCode: 'UPD-100',
        isAr: true,
      );
      final slipEn = ShipmentUpdatesExportDelegate.buildSlipFileName(
        updateCode: 'UPD/100',
        isAr: false,
      );
      final slipFallback = ShipmentUpdatesExportDelegate.buildSlipFileName(
        updateCode: '',
        isAr: false,
      );

      expect(slipAr, equals('UPD-100_تحديث_الشحنة_$today.pdf'));
      expect(slipEn, equals('UPD_100_Shipment_Update_$today.pdf'));
      expect(
        slipFallback,
        equals('Sorour_Logistics_Shipment_Update_$today.pdf'),
      );
    });

    test('standardizes exported dates to YYYY-MM-DD', () {
      expect(
        ShipmentUpdatesExportDelegate.formatDateSafe('2026-12-26 08:15:00'),
        equals('2026-12-26'),
      );
      expect(
        ShipmentUpdatesExportDelegate.formatDateSafe(DateTime(2026, 11, 2)),
        equals('2026-11-02'),
      );
      expect(ShipmentUpdatesExportDelegate.formatDateSafe(null), equals('-'));
    });
  });
}
