import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/services/export_delegates/demurrage_export_delegate.dart';
import 'package:frontend/core/utils/bidi_text.dart';
import 'package:frontend/features/demurrage_detention/models/demurrage_model.dart';

void main() {
  List<int> encodeLikeSaveText(String textContent) {
    final clean = stripBidiIsolates(textContent);
    return utf8.encode('\uFEFF$clean');
  }

  void expectValidUtf8WithBom(List<int> bytes, String expectedTextWithoutBom) {
    expect(bytes.take(3).toList(), [0xEF, 0xBB, 0xBF]);
    expect(bytes.skip(3).take(3).toList(), isNot([0xEF, 0xBB, 0xBF]));
    expect(bytes.every((b) => b >= 0 && b <= 255), isTrue);
    // Dart's utf8.decode discards a single leading UTF-8 BOM (U+FEFF).
    final decoded = utf8.decode(bytes);
    expect(decoded, expectedTextWithoutBom);
    expect(decoded.startsWith('\uFEFF'), isFalse);
  }

  group('DemurrageExportDelegate CSV UTF-8 encoding', () {
    test('buildTrackingsCsv emits clean Arabic CSV that round-trips as valid UTF-8 with single BOM', () {
      final tracking = DemurrageTrackingModel(
        trackingId: 1,
        trackingCode: '${lri}DEM-2026-001$pdi',
        billOfLadingNo: 'BL-"999"',
        carrierName: 'ميرسك "الخط الملاحي"',
        portName: 'ميناء الإسكندرية',
        dischargeDate: '2026-12-01T09:00:00Z',
        containers: const ['MSCU1234567'],
        totalDemurrageFx: 150.5,
        totalDetentionFx: 25.0,
        totalStorageEgp: 1200.0,
        currency: 'USD',
        exchangeRate: 49.5,
        totalCostEgp: 9872.25,
        status: 'تحت المتابعة',
        isPushedToSettlement: true,
        isActive: true,
      );

      final csv = DemurrageExportDelegate.buildTrackingsCsv([tracking], isAr: true);
      expect(csv.startsWith('\uFEFF'), isFalse);
      expect(csv.contains('\uFEFF'), isFalse);

      // UTF-16 codeUnits previously corrupted Arabic characters (> 255).
      expect(csv.codeUnits.any((u) => u > 255), isTrue);

      final bytes = encodeLikeSaveText(csv);
      final expectedClean = stripBidiIsolates(csv);
      expectValidUtf8WithBom(bytes, expectedClean);

      final decoded = utf8.decode(bytes);
      expect(decoded, contains('كود التتبع'));
      expect(decoded, contains('ميناء الإسكندرية'));
      expect(decoded, contains('لم تخرج بعد'));
      expect(decoded, contains('لم تُعد بعد'));
      expect(decoded, contains('تحت المتابعة'));
      expect(decoded, contains('نعم'));
      expect(decoded, contains('2026-12-01'));
      expect(decoded, contains('"BL-""999"""'));
      expect(decoded, contains('"ميرسك ""الخط الملاحي"""'));
      expect(decoded, contains('DEM-2026-001'));
      expect(decoded.contains(lri), isFalse);
      expect(decoded.contains(pdi), isFalse);
    });

    test('buildPoliciesCsv emits clean Arabic CSV that round-trips as valid UTF-8 with single BOM', () {
      final policy = DemurragePolicyModel(
        policyId: 1,
        carrierName: 'هاباج لويد',
        containerType: '40 قدم هاي كيوب',
        demurrageFreeDays: 14,
        detentionFreeDays: 7,
        portStorageFreeDays: 5,
        currency: 'USD',
        portStorageDailyRateEgp: 350.0,
        demurrageTiers: const [],
        detentionTiers: const [],
        isActive: true,
      );

      final csv = DemurrageExportDelegate.buildPoliciesCsv([policy], isAr: true);
      expect(csv.startsWith('\uFEFF'), isFalse);
      expect(csv.contains('\uFEFF'), isFalse);
      expect(csv.codeUnits.any((u) => u > 255), isTrue);

      final bytes = encodeLikeSaveText(csv);
      expectValidUtf8WithBom(bytes, csv);

      final decoded = utf8.decode(bytes);
      expect(decoded, contains('الخط الملاحي'));
      expect(decoded, contains('هاباج لويد'));
      expect(decoded, contains('40 قدم هاي كيوب'));
    });

    test('buildTrackingsCsv and buildPoliciesCsv support English headers without embedded BOM', () {
      final tracking = DemurrageTrackingModel(
        trackingId: 2,
        trackingCode: 'DEM-EN-002',
        billOfLadingNo: 'BL-100',
        carrierName: 'MSC',
        portName: 'Alexandria',
        dischargeDate: '2026-12-05',
        containers: const [],
        totalDemurrageFx: 0,
        totalDetentionFx: 0,
        totalStorageEgp: 0,
        currency: 'USD',
        totalCostEgp: 0,
        status: 'Active',
        isPushedToSettlement: false,
        isActive: true,
      );
      final policy = DemurragePolicyModel(
        policyId: 2,
        carrierName: 'MSC',
        containerType: '40HC',
        demurrageFreeDays: 10,
        detentionFreeDays: 5,
        portStorageFreeDays: 4,
        currency: 'USD',
        portStorageDailyRateEgp: 250.0,
        demurrageTiers: const [],
        detentionTiers: const [],
        isActive: true,
      );

      final trackingsCsv = DemurrageExportDelegate.buildTrackingsCsv([tracking], isAr: false);
      final policiesCsv = DemurrageExportDelegate.buildPoliciesCsv([policy], isAr: false);

      expect(trackingsCsv.startsWith('\uFEFF'), isFalse);
      expect(trackingsCsv, contains('Tracking Code'));
      expect(trackingsCsv, contains('Not Gated Out'));
      expect(trackingsCsv, contains('Not Returned'));
      expect(policiesCsv.startsWith('\uFEFF'), isFalse);
      expect(policiesCsv, contains('Shipping Line'));
    });
  });
}
