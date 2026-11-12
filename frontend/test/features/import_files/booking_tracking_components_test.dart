import 'dart:convert';
import 'dart:typed_data';
import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/localization/locale_provider.dart';
import 'package:frontend/core/network/api_client.dart';
import 'package:frontend/core/providers/navigation_provider.dart';
import 'package:frontend/features/import_files/models/import_file_model.dart';
import 'package:frontend/features/import_files/widgets/file_details/file_details_booking_tracking_card.dart';
import 'package:frontend/features/import_files/widgets/master_report/master_report_carrier_tracking_matrix_card.dart';

class _MockHttpAdapter implements HttpClientAdapter {
  @override
  Future<ResponseBody> fetch(
    RequestOptions options,
    Stream<Uint8List>? requestStream,
    Future<void>? cancelFuture,
  ) async {
    return ResponseBody.fromString(
      jsonEncode([]),
      200,
      headers: {
        Headers.contentTypeHeader: [Headers.jsonContentType],
      },
    );
  }

  @override
  void close({bool force = false}) {}
}

ImportFileModel _createSampleFile() {
  return ImportFileModel(
    importFileId: 4,
    importFileCode: 'IMP-2026-0004',
    customFileNumber: 'PET Stock',
    companyId: 1,
    companyName: 'SCAS FOR CONSTRUCTION AND FINISHING',
    supplierId: 2,
    supplierName: 'SUZHOU YUHENG TEXTILE CO.,LTD',
    poNumber: 'PO-2026-0004',
    piNumber: 'PI-2026-0004',
    shipmentMode: 'Sea FCL',
    incotermCode: 'CIF',
    priority: 'High',
    currentModule: 'STEP_07 تخصيص وتوزيع الحاويات والـ VGM',
    currentStage: 'Phase 3: Booking & Doc Prep',
    progressPercent: 33.3,
    nextAction: 'تدقيق أوزان VGM واعتماد مسودات مستندات الشحن',
    bookingNo: 'WANHAI-BKG-9921',
    vesselName: 'WAN HAI 511',
    requiredEta: '2026-11-20',
    portOfLoading: 'Ningbo',
    portOfDischarge: 'Alexandria',
    selectedScenario: 'Wan Hai Lines Ltd.',
    status: 'In Progress',
    productCategory: 'PET Acoustic Panels',
    createdAt: '2026-08-18T10:00:00',
    updatedAt: '2026-09-14T10:00:00',
  );
}

void main() {
  late Dio dio;

  setUp(() {
    dio = Dio(BaseOptions(baseUrl: 'http://127.0.0.1:28080/api/v1'));
    dio.httpClientAdapter = _MockHttpAdapter();
  });

  testWidgets('FileDetailsBookingTrackingCard renders and triggers radar navigation', (tester) async {
    tester.view.physicalSize = const Size(1366, 768);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.resetPhysicalSize);

    final file = _createSampleFile();

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          dioProvider.overrideWithValue(dio),
          localeProvider.overrideWith((ref) {
            final n = LocaleNotifier();
            n.setLocale(const Locale('ar'));
            return n;
          }),
        ],
        child: Consumer(
          builder: (context, ref, child) {
            return MaterialApp(
              locale: const Locale('ar'),
              home: AppLocalizationsProvider(
                locale: const Locale('ar'),
                child: Scaffold(
                  body: FileDetailsBookingTrackingCard(
                    file: file,
                    isDark: false,
                    isAr: true,
                  ),
                ),
              ),
            );
          },
        ),
      ),
    );

    await tester.pumpAndSettle();

    expect(find.text('⏱️ الحجز الملاحي وموقف التتبع الدوري'), findsOneWidget);
    expect(find.text('WANHAI-BKG-9921'), findsOneWidget);
    expect(find.text('Wan Hai Lines Ltd.'), findsOneWidget);
    expect(find.text('WAN HAI 511'), findsOneWidget);
    expect(find.text('فتح رادار التتبع الدوري'), findsOneWidget);
  });

  testWidgets('MasterReportCarrierTrackingMatrixCard renders aggregated matrix table', (tester) async {
    tester.view.physicalSize = const Size(1366, 768);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.resetPhysicalSize);

    final file = _createSampleFile();

    await tester.pumpWidget(
      ProviderScope(
        overrides: [
          dioProvider.overrideWithValue(dio),
          localeProvider.overrideWith((ref) {
            final n = LocaleNotifier();
            n.setLocale(const Locale('ar'));
            return n;
          }),
        ],
        child: Consumer(
          builder: (context, ref, child) {
            return MaterialApp(
              locale: const Locale('ar'),
              home: AppLocalizationsProvider(
                locale: const Locale('ar'),
                child: Scaffold(
                  body: SingleChildScrollView(
                    child: MasterReportCarrierTrackingMatrixCard(
                      displayFiles: [file],
                      isDark: false,
                      onOpenRadar: (fileId) {
                        ref.read(navigationIndexProvider.notifier).state = 71;
                      },
                    ),
                  ),
                ),
              ),
            );
          },
        ),
      ),
    );

    await tester.pumpAndSettle();

    expect(find.text('⏱️ 4. الحجز الملاحي وموقف التتبع الدوري'), findsOneWidget);
    expect(find.text('WANHAI-BKG-9921'), findsOneWidget);
    expect(find.text('SUZHOU YUHENG TEXTILE CO.,LTD'), findsOneWidget);
    expect(find.text('فتح رادار التتبع الدوري'), findsOneWidget);
  });
}
