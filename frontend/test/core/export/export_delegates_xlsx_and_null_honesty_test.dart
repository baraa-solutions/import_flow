import 'dart:convert';

import 'package:archive/archive.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/export/export_language.dart';
import 'package:frontend/core/services/export_delegates/audit_log_export_delegate.dart';
import 'package:frontend/core/services/export_delegates/demurrage_export_delegate.dart';
import 'package:frontend/core/services/export_delegates/helpers/export_delegate_helpers.dart';
import 'package:frontend/core/services/export_delegates/tariff_export_delegate.dart';
import 'package:frontend/features/audit_logs/models/audit_log_model.dart';
import 'package:frontend/features/customs_tariff/models/customs_tariff_model.dart';
import 'package:frontend/features/demurrage_detention/models/demurrage_model.dart';

void main() {
  void expectValidXlsx(List<int> bytes, {required bool expectRtl}) {
    expect(bytes.length, greaterThan(4));
    // ZIP local file header signature: PK\x03\x04
    expect(bytes.take(4).toList(), equals([0x50, 0x4B, 0x03, 0x04]));

    final archive = ZipDecoder().decodeBytes(bytes);
    final fileNames = archive.files.map((f) => f.name).toSet();
    expect(fileNames, contains('xl/workbook.xml'));
    expect(fileNames, contains('xl/worksheets/sheet1.xml'));

    final sheetFile =
        archive.files.firstWhere((f) => f.name == 'xl/worksheets/sheet1.xml');
    final sheetXml = utf8.decode(sheetFile.content as List<int>);
    if (expectRtl) {
      expect(sheetXml, contains('rightToLeft="1"'));
    } else {
      expect(sheetXml, isNot(contains('rightToLeft="1"')));
    }
  }

  group('Real OOXML .xlsx delegate builders', () {
    final now = DateTime(2026, 12, 26, 12, 0, 0);

    test('AuditLogExportDelegate.buildAuditLogsXlsxBytes builds valid RTL/LTR xlsx', () {
      final logs = [
        AuditLogModel(
          logId: 1,
          entityType: 'ImportFile',
          entityId: 10,
          entityCode: 'IMP-2026-0010',
          action: 'CREATE',
          changesSummary: 'إنشاء ملف استيراد',
          performedAt: now,
          performedBy: 'ops',
        ),
      ];

      expectValidXlsx(
        AuditLogExportDelegate.buildAuditLogsXlsxBytes(logs, lang: ExportLanguage.ar),
        expectRtl: true,
      );
      expectValidXlsx(
        AuditLogExportDelegate.buildAuditLogsXlsxBytes(logs, lang: ExportLanguage.en),
        expectRtl: false,
      );
    });

    test('TariffExportDelegate.buildTariffsXlsxBytes builds valid RTL xlsx', () {
      final tariffs = [
        CustomsTariffModel(
          tariffId: 1,
          hsCode: '3901.10.00',
          hsDescription: 'بولي إيثيلين',
          customsDutyRate: 5.0,
          vatRate: 14.0,
          scheduleTaxRate: 0.0,
          developmentFeeRate: 0.0,
          importFeeRate: 0.0,
          requiresCoo: false,
          requiresInspection: false,
          requiresAcid: true,
          effectiveFrom: now,
          isActive: true,
          createdAt: now,
          updatedAt: now,
        ),
      ];

      expectValidXlsx(
        TariffExportDelegate.buildTariffsXlsxBytes(tariffs, lang: ExportLanguage.ar),
        expectRtl: true,
      );
    });

    test('DemurrageExportDelegate.buildTrackingsXlsxBytes builds valid RTL/LTR xlsx', () {
      final trackings = [
        DemurrageTrackingModel(
          trackingId: 1,
          trackingCode: 'DEM-001',
          billOfLadingNo: 'BL-123',
          carrierName: 'MSC',
          portName: 'Alexandria',
          dischargeDate: '2026-12-01',
          containers: const [],
          totalDemurrageFx: 100.0,
          totalDetentionFx: 50.0,
          totalStorageEgp: 500.0,
          currency: 'USD',
          totalCostEgp: 8000.0,
          status: 'Active',
          isPushedToSettlement: false,
          isActive: true,
        ),
      ];

      expectValidXlsx(
        DemurrageExportDelegate.buildTrackingsXlsxBytes(trackings, isAr: true),
        expectRtl: true,
      );
      expectValidXlsx(
        DemurrageExportDelegate.buildTrackingsXlsxBytes(trackings, isAr: false),
        expectRtl: false,
      );
    });
  });

  group('Null / unknown numeric honesty in export delegates', () {
    final now = DateTime(2026, 12, 26);
    final sampleTariff = CustomsTariffModel(
      tariffId: 9,
      hsCode: '3901.10.00',
      hsDescription: 'Polyethylene',
      customsDutyRate: 5.0,
      vatRate: 14.0,
      scheduleTaxRate: 0.0,
      developmentFeeRate: 0.0,
      importFeeRate: 0.0,
      requiresCoo: false,
      requiresInspection: false,
      requiresAcid: true,
      effectiveFrom: now,
      isActive: true,
      createdAt: now,
      updatedAt: now,
    );

    test('TariffExportDelegate renders em-dash when reduction_percentage is null', () {
      expect(TariffExportDelegate.formatReductionPercentage(null), equals('—'));
      expect(TariffExportDelegate.formatReductionPercentage('invalid'), equals('—'));
      expect(TariffExportDelegate.formatReductionPercentage(''), equals('—'));
      expect(TariffExportDelegate.formatReductionPercentage(0.5), equals('50%'));
      expect(TariffExportDelegate.formatReductionPercentage('0.25'), equals('25%'));

      final agreements = [
        {'agreement_name': 'EUR1', 'reduction_percentage': null, 'origin_countries': 'EU'},
      ];
      final whatsapp = TariffExportDelegate.generateTariffWhatsAppText(sampleTariff, agreements);
      final email = TariffExportDelegate.generateTariffEmailBody(sampleTariff, agreements);

      expect(whatsapp, contains('—'));
      expect(whatsapp, isNot(contains('100%')));
      expect(email, contains('—'));
      expect(email, isNot(contains('100%')));
    });

    test('ExportDelegateHelpers.formatNumberOrDash keeps missing values as em-dash and preserves 0', () {
      expect(ExportDelegateHelpers.formatNumberOrDash(null, unit: 'days'), equals('—'));
      expect(ExportDelegateHelpers.formatNumberOrDash('', decimals: 2, unit: 'EGP'), equals('—'));
      expect(ExportDelegateHelpers.formatNumberOrDash(0, unit: 'days'), equals('0 days'));
      expect(ExportDelegateHelpers.formatNumberOrDash(0.0, decimals: 2, unit: 'EGP'), equals('0.00 EGP'));
    });
  });
}
