import 'dart:io';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/export/export_language.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/localization/locale_provider.dart';
import 'package:frontend/core/network/api_client.dart';
import 'package:frontend/features/import_files/screens/import_files_screen.dart';
import 'package:shared_preferences/shared_preferences.dart';

class _RecordedRequest {
  final String method;
  final String path;
  final Map<String, dynamic> queryParameters;
  final ResponseType responseType;

  _RecordedRequest({
    required this.method,
    required this.path,
    required this.queryParameters,
    required this.responseType,
  });
}

Map<String, dynamic> _importFileJson(int id, String code) => {
      'import_file_id': id,
      'import_file_code': code,
      'company_name': 'Sorour Co $id',
      'supplier_name': 'Supplier $id',
      'shipment_mode': 'Sea FCL',
      'incoterm_code': 'CIF',
      'priority': 'High',
      'current_module': 'Customs Clearance',
      'current_stage': 'STAGE_10',
      'progress_percent': 60.0,
      'next_action': 'Proceed',
      'status': 'Open',
      'is_active': true,
      'created_at': '2026-11-01T10:00:00',
      'created_by': 'admin',
      'updated_at': '2026-11-01T10:00:00',
      'updated_by': 'admin',
      'po_number': 'PO-2026-$id',
      'pi_number': 'PI-2026-$id',
    };

Dio _buildMockExportDio({
  required List<_RecordedRequest> recorded,
  required List<Map<String, dynamic>> paginatedItems,
  int paginatedTotal = 1,
  int excelStatusCode = 200,
}) {
  final dio = Dio(BaseOptions(baseUrl: 'http://127.0.0.1:28080/api/v1'));
  dio.interceptors.add(
    InterceptorsWrapper(
      onRequest: (options, handler) {
        recorded.add(
          _RecordedRequest(
            method: options.method,
            path: options.path,
            queryParameters: Map<String, dynamic>.from(options.queryParameters),
            responseType: options.responseType,
          ),
        );

        final path = options.path;
        if (path.endsWith('/import-files/paginated')) {
          return handler.resolve(
            Response(
              requestOptions: options,
              statusCode: 200,
              data: {
                'items': paginatedItems,
                'total': paginatedTotal,
                'page': 1,
                'page_size': 50,
                'total_pages': paginatedTotal > 50 ? 3 : 1,
              },
            ),
          );
        }

        if (path.endsWith('/import-files/export-excel')) {
          if (excelStatusCode != 200) {
            return handler.reject(
              DioException(
                requestOptions: options,
                type: DioExceptionType.badResponse,
                response: Response(
                  requestOptions: options,
                  statusCode: excelStatusCode,
                  data: {'detail': 'Permission denied: reports.export required'},
                ),
              ),
            );
          }
          return handler.resolve(
            Response(
              requestOptions: options,
              statusCode: 200,
              data: <int>[0x50, 0x4B, 0x03, 0x04, 0x14, 0x00],
              headers: Headers.fromMap({
                'content-disposition': ['attachment; filename="Import_Files_Server_Full.xlsx"'],
              }),
            ),
          );
        }

        if (path.endsWith('/import-files/export-pdf')) {
          return handler.resolve(
            Response(
              requestOptions: options,
              statusCode: 200,
              data: '%PDF-1.4\n%MockFullExport\n'.codeUnits,
              headers: Headers.fromMap({
                'content-disposition': ['attachment; filename="Import_Files_Server_Full.pdf"'],
              }),
            ),
          );
        }

        if (path.endsWith('/import-files/export-csv')) {
          return handler.resolve(
            Response(
              requestOptions: options,
              statusCode: 200,
              data: 'File Code,Company\r\nIMP-2026-0001,Sorour\r\nIMP-2026-0099,Second\r\n'.codeUnits,
              headers: Headers.fromMap({
                'content-disposition': ['attachment; filename="Import_Files_Server_Full.csv"'],
              }),
            ),
          );
        }

        if (path.endsWith('/import-files') ||
            path.endsWith('/import-companies') ||
            path.endsWith('/purchase-orders') ||
            path.endsWith('/shipping-scenarios')) {
          return handler.resolve(Response(requestOptions: options, statusCode: 200, data: <dynamic>[]));
        }

        return handler.resolve(Response(requestOptions: options, statusCode: 200, data: <String, dynamic>{}));
      },
    ),
  );
  return dio;
}

Future<void> _pumpImportFilesScreen(
  WidgetTester tester, {
  required Dio dio,
  Locale locale = const Locale('ar'),
}) async {
  tester.view.physicalSize = const Size(1920, 1080);
  tester.view.devicePixelRatio = 1.0;
  addTearDown(tester.view.reset);

  await tester.pumpWidget(
    ProviderScope(
      overrides: [
        dioProvider.overrideWithValue(dio),
        localeProvider.overrideWith((ref) {
          final notifier = LocaleNotifier();
          notifier.setLocale(locale);
          return notifier;
        }),
      ],
      child: MaterialApp(
        localizationsDelegates: GlobalMaterialLocalizations.delegates,
        supportedLocales: const [Locale('ar'), Locale('en')],
        locale: locale,
        home: AppLocalizationsProvider(
          locale: locale,
          child: Directionality(
            textDirection: locale.languageCode == 'ar' ? TextDirection.rtl : TextDirection.ltr,
            child: const ImportFilesScreen(),
          ),
        ),
      ),
    ),
  );
  await tester.pumpAndSettle();
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  const filePickerChannel = MethodChannel('miguelruivo.flutter.plugins.filepicker');
  late Directory tempSaveDir;
  String? savedClipboardText;

  setUp(() {
    tempSaveDir = Directory.systemTemp.createTempSync('import_files_export_test_');
    savedClipboardText = null;
    SharedPreferences.setMockInitialValues({ExportLanguage.prefKeyDefaultLanguage: ExportLanguage.optionAr});

    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger.setMockMethodCallHandler(
      filePickerChannel,
      (call) async {
        if (call.method == 'save') {
          final args = call.arguments as Map<dynamic, dynamic>?;
          final fileName = (args?['fileName'] ?? 'export.bin').toString();
          return '${tempSaveDir.path}${Platform.pathSeparator}$fileName';
        }
        return null;
      },
    );

    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger.setMockMethodCallHandler(
      SystemChannels.platform,
      (call) async {
        if (call.method == 'Clipboard.setData') {
          final args = call.arguments as Map<dynamic, dynamic>?;
          savedClipboardText = args?['text']?.toString();
        }
        return null;
      },
    );
  });

  tearDown(() {
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger.setMockMethodCallHandler(filePickerChannel, null);
    TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger.setMockMethodCallHandler(SystemChannels.platform, null);
    if (tempSaveDir.existsSync()) {
      try {
        tempSaveDir.deleteSync(recursive: true);
      } catch (_) {}
    }
  });

  group('ImportFilesScreen server-side full exports', () {
    testWidgets(
      'Excel and PDF buttons hit /import-files/export-excel and /export-pdf even when paginatedImportFilesProvider.items is empty',
      (tester) async {
        final recorded = <_RecordedRequest>[];
        final dio = _buildMockExportDio(recorded: recorded, paginatedItems: const [], paginatedTotal: 0);

        await _pumpImportFilesScreen(tester, dio: dio);
        await tester.enterText(find.byType(TextField).first, 'SHIP-FILTER');
        await tester.pumpAndSettle();
        recorded.clear();

        final excelIcon = find.byIcon(Icons.table_chart);
        await tester.ensureVisible(excelIcon);
        await tester.tap(excelIcon);
        await tester.pumpAndSettle();
        await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 50)));

        final excelCalls = recorded.where((r) => r.path.endsWith('/import-files/export-excel')).toList();
        expect(excelCalls, hasLength(1));
        expect(excelCalls.single.method, 'GET');
        expect(excelCalls.single.queryParameters['lang'], 'ar');
        expect(excelCalls.single.responseType, ResponseType.bytes);
        expect(excelCalls.single.queryParameters.containsKey('search'), isFalse);
        expect(excelCalls.single.queryParameters.containsKey('status'), isFalse);

        final pdfIcon = find.byIcon(Icons.picture_as_pdf);
        await tester.ensureVisible(pdfIcon);
        await tester.tap(pdfIcon);
        await tester.pumpAndSettle();
        await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 50)));

        final pdfCalls = recorded.where((r) => r.path.endsWith('/import-files/export-pdf')).toList();
        expect(pdfCalls, hasLength(1));
        expect(pdfCalls.single.method, 'GET');
        expect(pdfCalls.single.queryParameters['lang'], 'ar');
        expect(pdfCalls.single.responseType, ResponseType.bytes);
      },
    );

    testWidgets(
      'Export CSV, Excel, and PDF ignore single-page paginatedImportFilesProvider.items limit, pass lang=en, and keep TSV clipboard copy local',
      (tester) async {
        SharedPreferences.setMockInitialValues({ExportLanguage.prefKeyDefaultLanguage: ExportLanguage.optionEn});
        final recorded = <_RecordedRequest>[];
        final dio = _buildMockExportDio(
          recorded: recorded,
          paginatedItems: [_importFileJson(1, 'IMP-2026-0001')],
          paginatedTotal: 120,
        );

        await _pumpImportFilesScreen(tester, dio: dio, locale: const Locale('en'));
        recorded.clear();

        // 1. Export Excel from toolbar icon -> server endpoint with lang=en (does not re-fetch paginated items)
        final excelIcon = find.byIcon(Icons.table_chart);
        await tester.ensureVisible(excelIcon);
        await tester.tap(excelIcon);
        await tester.pumpAndSettle();
        await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 50)));
        await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 50)));

        final excelCalls = recorded.where((r) => r.path.endsWith('/import-files/export-excel')).toList();
        expect(excelCalls, hasLength(1));
        expect(excelCalls.single.queryParameters['lang'], 'en');
        expect(recorded.where((r) => r.path.endsWith('/import-files/paginated')), isEmpty);
        expect(File('${tempSaveDir.path}${Platform.pathSeparator}Import_Files_Server_Full.xlsx').existsSync(), isTrue);

        // 2. Open More actions -> Export CSV -> server endpoint with lang=en
        final moreVert = find.byIcon(Icons.more_vert);
        await tester.ensureVisible(moreVert);
        await tester.tap(moreVert);
        await tester.pumpAndSettle();
        final csvItem = find.byIcon(Icons.description_outlined);
        expect(csvItem, findsOneWidget);
        await tester.tap(csvItem);
        await tester.pumpAndSettle();
        await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 50)));

        final csvCalls = recorded.where((r) => r.path.endsWith('/import-files/export-csv')).toList();
        expect(csvCalls, hasLength(1));
        expect(csvCalls.single.queryParameters['lang'], 'en');
        expect(csvCalls.single.responseType, ResponseType.bytes);
        final savedCsv = File('${tempSaveDir.path}${Platform.pathSeparator}Import_Files_Server_Full.csv');
        final csvContents = await tester.runAsync(() async {
          for (var i = 0; i < 40; i++) {
            if (savedCsv.existsSync() && savedCsv.lengthSync() > 0) {
              return savedCsv.readAsStringSync();
            }
            await Future<void>.delayed(const Duration(milliseconds: 25));
          }
          return savedCsv.existsSync() ? savedCsv.readAsStringSync() : '';
        });
        expect(savedCsv.existsSync(), isTrue);
        expect(csvContents, contains('IMP-2026-0099'));

        // 3. Copy Table (TSV) remains local clipboard copy without hitting backend export endpoints
        recorded.clear();
        await tester.tap(find.byIcon(Icons.more_vert));
        await tester.pumpAndSettle();
        await tester.tap(find.byIcon(Icons.content_copy));
        await tester.pumpAndSettle();

        expect(recorded.where((r) => r.path.contains('export-')), isEmpty);
        expect(savedClipboardText, isNotNull);
        expect(savedClipboardText, contains('IMP-2026-0001'));
      },
    );

    testWidgets(
      'HTTP 403 from server export surfaces localized permission message instead of silent/unhandled failure',
      (tester) async {
        final recorded = <_RecordedRequest>[];
        final dio = _buildMockExportDio(
          recorded: recorded,
          paginatedItems: const [],
          paginatedTotal: 0,
          excelStatusCode: 403,
        );

        await _pumpImportFilesScreen(tester, dio: dio);
        await tester.enterText(find.byType(TextField).first, 'SHIP-FILTER');
        await tester.pumpAndSettle();
        recorded.clear();

        await tester.tap(find.byIcon(Icons.table_chart));
        await tester.pumpAndSettle();

        expect(recorded.where((r) => r.path.endsWith('/import-files/export-excel')), hasLength(1));
        final ctx = tester.element(find.byType(ImportFilesScreen));
        expect(find.textContaining(AppLocalizations.of(ctx).apiNoPermission), findsOneWidget);
      },
    );
  });
}
