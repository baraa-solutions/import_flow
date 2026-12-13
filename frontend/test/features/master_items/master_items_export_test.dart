import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_locales.dart';
import 'package:frontend/core/theme/app_theme.dart';
import 'package:frontend/features/master_items/models/master_item_model.dart';
import 'package:frontend/features/master_items/providers/master_items_provider.dart';
import 'package:frontend/features/master_items/repositories/master_items_repository.dart';
import 'package:frontend/features/master_items/widgets/master_items_table_columns.dart';
import 'package:frontend/features/master_items/widgets/master_items_toolbar.dart';

class _CapturingAdapter implements HttpClientAdapter {
  RequestOptions? lastOptions;
  final List<int> responseBytes;

  _CapturingAdapter(this.responseBytes);

  @override
  Future<ResponseBody> fetch(
    RequestOptions options,
    Stream<List<int>>? requestStream,
    Future<void>? cancelFuture,
  ) async {
    lastOptions = options;
    return ResponseBody.fromBytes(
      responseBytes,
      200,
      headers: {
        Headers.contentTypeHeader: ['application/octet-stream'],
      },
    );
  }

  @override
  void close({bool force = false}) {}
}

class _StubMasterItemsNotifier extends MasterItemsNotifier {
  @override
  Future<MasterItemsState> build() async => const MasterItemsState();
}

void main() {
  const sampleItems = [
    MasterItemModel(
      itemId: 1,
      itemCode: 'CHILLER-50T',
      descriptionAr: 'وحدة تبريد مياه صناعية',
      descriptionEn: 'Industrial Chiller',
      tariffId: 101,
      hsCode: '8415.82.00',
      lastCustomsDutyPct: 5.0,
      lastVatPct: 14.0,
      defaultUom: 'SET (طقم)',
      defaultPkgType: 'Crate (صندوق)',
      cbmPerUnit: 4.5,
      grossWeightKg: 1200.0,
      netWeightKg: 1100.0,
      productCategory: 'Machinery & Equipment',
      isActive: true,
    ),
    MasterItemModel(
      itemId: 2,
      itemCode: 'VALVE-02',
      descriptionAr: 'صمام أمان',
      defaultUom: 'PCS',
      defaultPkgType: 'Carton',
      isActive: false,
    ),
  ];

  group('MasterItemsTableHelper export helpers', () {
    test('builds localized Arabic and English headers and cleans UOM rows', () {
      final arHeaders = MasterItemsTableHelper.buildExportHeaders(isArabic: true);
      final enHeaders = MasterItemsTableHelper.buildExportHeaders(isArabic: false);

      expect(arHeaders.length, enHeaders.length);
      expect(arHeaders, contains('كود الصنف'));
      expect(arHeaders, contains('بند التعريفة الجمركية'));
      expect(enHeaders, contains('Item Code'));
      expect(enHeaders, contains('Tariff HS Code'));

      final arRows = MasterItemsTableHelper.buildExportRows(sampleItems, isArabic: true);
      expect(arRows.length, 2);
      expect(arRows[0][0], 'CHILLER-50T');
      expect(arRows[0][1], 'وحدة تبريد مياه صناعية');
      expect(arRows[0][4], '8415.82.00');
      expect(arRows[0][7], 'SET');
      expect(arRows[0][8], 'Crate');
      expect(arRows[0][12], 'نشط');
      expect(arRows[1][12], 'معطل');

      final emptyRows = MasterItemsTableHelper.buildExportRows(const [], isArabic: true);
      expect(emptyRows, isEmpty);
    });
  });

  group('MasterItemsRepository.exportMasterItems', () {
    test('requests correct backend export paths and query parameters', () async {
      final adapter = _CapturingAdapter([0x50, 0x4B, 0x03, 0x04]);
      final dio = Dio(BaseOptions(baseUrl: 'http://localhost:8000/api/v1'));
      dio.httpClientAdapter = adapter;
      final repo = MasterItemsRepository(dio);

      final excelBytes = await repo.exportMasterItems(
        format: 'excel',
        lang: 'ar',
        search: 'CHILLER',
        category: 'Machinery & Equipment',
      );
      expect(excelBytes, [0x50, 0x4B, 0x03, 0x04]);
      expect(adapter.lastOptions?.path, endsWith('/master-items/export-excel'));
      expect(adapter.lastOptions?.queryParameters['lang'], 'ar');
      expect(adapter.lastOptions?.queryParameters['search'], 'CHILLER');
      expect(adapter.lastOptions?.queryParameters['category'], 'Machinery & Equipment');

      await repo.exportMasterItems(format: 'csv', lang: 'en', category: 'All');
      expect(adapter.lastOptions?.path, endsWith('/master-items/export-csv'));
      expect(adapter.lastOptions?.queryParameters['lang'], 'en');
      expect(adapter.lastOptions?.queryParameters.containsKey('category'), isFalse);

      await repo.exportMasterItems(format: 'pdf', lang: 'ar');
      expect(adapter.lastOptions?.path, endsWith('/master-items/export-pdf'));
    });
  });

  group('MasterItemsToolbar export menu wiring', () {
    testWidgets('exposes CSV, Excel, PDF, and Copy TSV actions in More Actions menu', (tester) async {
      tester.view.physicalSize = const Size(1366, 768);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      final searchCtrl = TextEditingController();
      addTearDown(searchCtrl.dispose);

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            masterItemsProvider.overrideWith(() => _StubMasterItemsNotifier()),
          ],
          child: MaterialApp(
            locale: const Locale('ar'),
            localizationsDelegates: AppLocales.localizationsDelegates,
            supportedLocales: AppLocales.supportedLocales,
            theme: AppTheme.lightTheme,
            home: Directionality(
              textDirection: TextDirection.rtl,
              child: Scaffold(
                body: MasterItemsToolbar(
                  searchController: searchCtrl,
                  items: sampleItems,
                ),
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      // Quick Excel button remains available
      expect(find.byTooltip('تصدير إكسل'), findsOneWidget);

      // More actions menu opens CSV, Excel, PDF, Copy TSV
      await tester.tap(find.byIcon(Icons.more_vert));
      await tester.pumpAndSettle();

      expect(find.text('تصدير ملف (CSV)'), findsOneWidget);
      expect(find.text('تصدير Excel'), findsOneWidget);
      expect(find.text('تصدير PDF'), findsOneWidget);
      expect(find.text('نسخ جدول البيانات'), findsOneWidget);
    });
  });
}
