import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/api_error_text.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/localization/app_localizations_ar.dart';
import 'package:frontend/core/localization/locale_provider.dart';
import 'package:frontend/core/network/api_client.dart';
import 'package:frontend/core/widgets/widgets.dart';
import 'package:frontend/features/auth/providers/current_permissions_provider.dart';
import 'package:frontend/features/currencies/models/currency_model.dart';
import 'package:frontend/features/currencies/providers/currencies_provider.dart';
import 'package:frontend/features/currencies/screens/currencies_screen.dart';
import 'package:frontend/features/currencies/widgets/cbe_sync_actions.dart';
import 'package:frontend/features/currencies/widgets/cbe_sync_preview_dialog.dart';
import 'package:frontend/features/currencies/widgets/currency_rate_update_dialog.dart';

class _TestCurrenciesNotifier extends CurrenciesNotifier {
  _TestCurrenciesNotifier(List<CurrencyModel> initial) : super(Dio()) {
    state = AsyncValue.data(initial);
  }

  @override
  Future<void> fetchCurrencies({bool includeInactive = true, String? search}) async {}
}

class _RecordedCall {
  final bool dryRun;
  final bool confirmOverwriteManual;
  final bool createMissing;

  const _RecordedCall({
    required this.dryRun,
    required this.confirmOverwriteManual,
    required this.createMissing,
  });
}

class _RecordedExcelCall {
  final List<int> bytes;
  final String filename;
  final bool dryRun;
  final bool confirmOverwriteManual;

  const _RecordedExcelCall({
    required this.bytes,
    required this.filename,
    required this.dryRun,
    required this.confirmOverwriteManual,
  });
}

class _FakeCbeSyncService extends CbeRateSyncService {
  final List<_RecordedCall> syncCalls = [];
  final List<_RecordedExcelCall> excelCalls = [];
  CbeSyncResult previewResult;
  CbeSyncResult commitResult;
  Object? previewError;
  Object? commitError;

  _FakeCbeSyncService(
    super.ref, {
    required this.previewResult,
    required this.commitResult,
  });

  @override
  Future<CbeSyncResult> syncFromCbe({
    bool createMissing = false,
    bool dryRun = false,
    bool confirmOverwriteManual = false,
  }) async {
    syncCalls.add(_RecordedCall(
      dryRun: dryRun,
      confirmOverwriteManual: confirmOverwriteManual,
      createMissing: createMissing,
    ));
    if (dryRun) {
      if (previewError != null) throw previewError!;
      return previewResult;
    }
    if (commitError != null) throw commitError!;
    return commitResult;
  }

  @override
  Future<CbeSyncResult> importCbeExcel({
    required List<int> bytes,
    required String filename,
    bool createMissing = false,
    bool dryRun = false,
    bool confirmOverwriteManual = false,
  }) async {
    excelCalls.add(_RecordedExcelCall(
      bytes: List<int>.from(bytes),
      filename: filename,
      dryRun: dryRun,
      confirmOverwriteManual: confirmOverwriteManual,
    ));
    if (dryRun) {
      if (previewError != null) throw previewError!;
      return previewResult;
    }
    if (commitError != null) throw commitError!;
    return commitResult;
  }
}

class _RecordingAdapter implements HttpClientAdapter {
  final List<RequestOptions> requests = [];
  final ResponseBody Function(RequestOptions options) handler;

  _RecordingAdapter(this.handler);

  @override
  void close({bool force = false}) {}

  @override
  Future<ResponseBody> fetch(
    RequestOptions options,
    Stream<Uint8List>? requestStream,
    Future<void>? cancelFuture,
  ) async {
    requests.add(options);
    return handler(options);
  }
}

ResponseBody _jsonBody(Object data, {int statusCode = 200}) {
  return ResponseBody.fromString(
    jsonEncode(data),
    statusCode,
    headers: {
      Headers.contentTypeHeader: ['application/json'],
    },
  );
}

DioException _dioError({
  required String path,
  required int statusCode,
  required Map<String, dynamic> detail,
}) {
  final req = RequestOptions(path: path);
  return DioException(
    requestOptions: req,
    type: DioExceptionType.badResponse,
    response: Response(
      requestOptions: req,
      statusCode: statusCode,
      data: {'detail': detail},
    ),
  );
}

CbeSyncResult _samplePreview({
  bool withConflict = false,
  String source = 'CBE_LIVE',
}) {
  return CbeSyncResult(
    status: 'PREVIEW',
    source: source,
    rateBasis: 'SELL',
    effectiveDate: '2026-12-30',
    syncedCount: 0,
    dryRun: true,
    hasManualConflicts: withConflict,
    skippedCodes: const ['EGP'],
    manualConflictCodes: withConflict ? const ['EUR'] : const [],
    message: 'Preview only',
    preview: [
      const CbePreviewRateItem(
        currencyCode: 'USD',
        currencyName: 'US Dollar',
        effectiveDate: '2026-12-30',
        oldCommercialRate: '50.1000',
        newCommercialRate: '50.123456',
        action: 'update',
      ),
      const CbePreviewRateItem(
        currencyCode: 'JPY',
        currencyName: 'Japanese Yen',
        effectiveDate: '2026-12-30',
        oldCommercialRate: null,
        newCommercialRate: '0.32145678',
        action: 'insert',
      ),
      if (withConflict)
        const CbePreviewRateItem(
          currencyCode: 'EUR',
          currencyName: 'Euro',
          effectiveDate: '2026-12-30',
          oldCommercialRate: '54.12345',
          newCommercialRate: '54.67891',
          existingCreatedBy: 'ahmed.ali',
          isManualOverrideRequired: true,
          action: 'conflict',
        ),
      const CbePreviewRateItem(
        currencyCode: 'GBP',
        currencyName: 'British Pound',
        effectiveDate: '2026-12-30',
        oldCommercialRate: '63.2500',
        newCommercialRate: '63.2500',
        action: 'skip',
      ),
      const CbePreviewRateItem(
        currencyCode: 'EGP',
        currencyName: 'Egyptian Pound',
        effectiveDate: '2026-12-30',
        oldCommercialRate: null,
        newCommercialRate: '1.0000',
        action: 'skip',
      ),
    ],
  );
}

void main() {
  final sampleCurrencies = [
    CurrencyModel(
      currencyId: 1,
      currencyCode: 'EGP',
      currencyName: 'Egyptian Pound',
      currencySymbol: 'EGP',
      isBaseCurrency: true,
      decimalPlaces: 2,
    ),
    CurrencyModel(
      currencyId: 2,
      currencyCode: 'USD',
      currencyName: 'US Dollar',
      currencySymbol: r'$',
      isBaseCurrency: false,
      decimalPlaces: 2,
      latestCommercialRate: 53.6246,
      latestCustomsRate: 53.6246,
    ),
  ];

  const sampleCommit = CbeSyncResult(
    status: 'SUCCESS',
    source: 'CBE_LIVE',
    rateBasis: 'SELL',
    effectiveDate: '2026-12-30',
    syncedCount: 2,
    dryRun: false,
    skippedCodes: [],
    message: 'Synced',
  );

  group('CBE models & rate precision', () {
    test('formatCbeRate preserves 5-8 decimal precision without 4dp truncation', () {
      expect(formatCbeRate(null), '-');
      expect(formatCbeRate(''), '-');
      expect(formatCbeRate('50'), '50.0000');
      expect(formatCbeRate('50.5'), '50.5000');
      expect(formatCbeRate('50.12340000'), '50.1234');
      expect(formatCbeRate('50.12345'), '50.12345');
      expect(formatCbeRate('50.123456'), '50.123456');
      expect(formatCbeRate('0.32145678'), '0.32145678');
      expect(formatCbeRate('54.12345000'), '54.12345');
    });

    test('formatCbeRate expands scientific notation and rejects invalid strings', () {
      expect(formatCbeRate('1E-7'), '0.0000001');
      expect(formatCbeRate('1.23E-5'), '0.0000123');
      expect(formatCbeRate('5E+1'), '50.0000');
      expect(formatCbeRate('-1.2E+3'), '-1200.0000');
      expect(formatCbeRate('0E-7'), '0.0000');
      expect(formatCbeRate('abc'), '-');
      expect(formatCbeRate('NaN'), '-');
      expect(formatCbeRate('Infinity'), '-');
      expect(formatCbeRate('-Infinity'), '-');
      expect(formatCbeRate('1E99999'), '-');
    });

    test('CbeSyncResult.fromJson parses full preview payload and preserves raw decimal strings', () {
      final result = CbeSyncResult.fromJson({
        'status': 'PREVIEW',
        'source': 'CBE_EXCEL',
        'rate_basis': 'SELL',
        'effective_date': '2026-03-12',
        'synced_count': 0,
        'dry_run': true,
        'has_manual_conflicts': true,
        'skipped_codes': ['DKK'],
        'manual_conflict_codes': ['USD'],
        'preview': [
          {
            'currency_code': 'USD',
            'currency_name': 'US Dollar',
            'effective_date': '2026-03-12',
            'old_commercial_rate': '50.123456',
            'new_commercial_rate': '50.98765432',
            'existing_created_by': 'manual.user',
            'is_manual_override_required': true,
            'action': 'conflict',
          },
        ],
        'message': 'preview',
      });
      expect(result.status, 'PREVIEW');
      expect(result.source, 'CBE_EXCEL');
      expect(result.dryRun, isTrue);
      expect(result.hasManualConflicts, isTrue);
      expect(result.requiresManualConfirmation, isTrue);
      expect(result.manualConflictCodes, ['USD']);
      expect(result.preview, hasLength(1));
      expect(result.preview.first.oldCommercialRate, '50.123456');
      expect(result.preview.first.newCommercialRate, '50.98765432');
      expect(result.preview.first.existingCreatedBy, 'manual.user');
    });
  });

  group('CbeRateSyncService query parameters & error propagation', () {
    test('syncFromCbe sends dry_run=true without refreshing list, then commits with confirm flag', () async {
      final adapter = _RecordingAdapter((options) {
        if (options.method == 'GET' && options.path.endsWith('/currencies')) {
          return _jsonBody([]);
        }
        final dryRun = options.queryParameters['dry_run'] == true;
        return _jsonBody({
          'status': dryRun ? 'PREVIEW' : 'SUCCESS',
          'source': 'CBE_LIVE',
          'rate_basis': 'SELL',
          'effective_date': '2026-12-30',
          'synced_count': dryRun ? 0 : 1,
          'dry_run': dryRun,
          'has_manual_conflicts': false,
          'skipped_codes': [],
          'manual_conflict_codes': [],
          'preview': [],
          'message': 'ok',
        });
      });

      final dio = Dio()..httpClientAdapter = adapter;
      final container = ProviderContainer(
        overrides: [
          dioProvider.overrideWithValue(dio),
          currenciesProvider.overrideWith((_) => _TestCurrenciesNotifier(sampleCurrencies)),
        ],
      );
      addTearDown(container.dispose);

      final service = container.read(cbeRateSyncServiceProvider);
      final preview = await service.syncFromCbe(dryRun: true);
      expect(preview.isPreview, isTrue);
      expect(adapter.requests.single.queryParameters['dry_run'], isTrue);
      expect(adapter.requests.single.queryParameters['confirm_overwrite_manual'], isFalse);

      final commit = await service.syncFromCbe(dryRun: false, confirmOverwriteManual: true);
      expect(commit.isPreview, isFalse);
      expect(adapter.requests.last.queryParameters['dry_run'], isFalse);
      expect(adapter.requests.last.queryParameters['confirm_overwrite_manual'], isTrue);
    });

    test('importCbeExcel sends dry_run flag and propagates CBE_EFFECTIVE_DATE_MISSING error', () async {
      final adapter = _RecordingAdapter((options) {
        return _jsonBody(
          {
            'detail': {
              'code': 'CBE_EFFECTIVE_DATE_MISSING',
              'message': 'تعذر تحديد تاريخ السعر من ملف البنك المركزي.',
            },
          },
          statusCode: 422,
        );
      });

      final dio = Dio()..httpClientAdapter = adapter;
      final container = ProviderContainer(
        overrides: [
          dioProvider.overrideWithValue(dio),
          currenciesProvider.overrideWith((_) => _TestCurrenciesNotifier(sampleCurrencies)),
        ],
      );
      addTearDown(container.dispose);

      final service = container.read(cbeRateSyncServiceProvider);
      try {
        await service.importCbeExcel(
          bytes: const [1, 2, 3],
          filename: 'cbe.xlsx',
          dryRun: true,
        );
        fail('Expected DioException');
      } on DioException catch (e) {
        expect(adapter.requests.single.queryParameters['dry_run'], isTrue);
        expect(ApiErrorText.code(e), 'CBE_EFFECTIVE_DATE_MISSING');
        expect(
          ApiErrorText.of(const AppLocalizationsAr(), e),
          contains('تعذر تحديد تاريخ السعر'),
        );
      }
    });
  });

  group('CurrenciesScreen & CbeSyncPreviewDialog widget tests', () {
    testWidgets('CBE sync calls dry_run=true first and Cancel writes nothing', (tester) async {
      tester.view.physicalSize = const Size(1366, 768);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      late _FakeCbeSyncService fakeSync;

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            currentPermissionsProvider.overrideWith((_) async => const PermissionSet({'*'})),
            localeProvider.overrideWith((ref) {
              final n = LocaleNotifier();
              n.setLocale(const Locale('ar'));
              return n;
            }),
            currenciesProvider.overrideWith((ref) => _TestCurrenciesNotifier(sampleCurrencies)),
            cbeRateSyncServiceProvider.overrideWith((ref) {
              fakeSync = _FakeCbeSyncService(
                ref,
                previewResult: _samplePreview(withConflict: false),
                commitResult: sampleCommit,
              );
              return fakeSync;
            }),
          ],
          child: MaterialApp(
            builder: (context, child) => AppLocalizationsProvider(
              locale: const Locale('ar'),
              child: Directionality(
                textDirection: TextDirection.rtl,
                child: child!,
              ),
            ),
            home: const CurrenciesScreen(),
          ),
        ),
      );
      await tester.pumpAndSettle();

      await tester.tap(find.text('تحديث من البنك المركزي'));
      await tester.pumpAndSettle();

      // Must call dry_run=true first and open preview dialog without committing
      expect(fakeSync.syncCalls, hasLength(1));
      expect(fakeSync.syncCalls.first.dryRun, isTrue);
      expect(find.byType(CbeSyncPreviewDialog), findsOneWidget);
      // 5-8dp rates displayed without truncation
      expect(find.text('50.123456'), findsOneWidget);
      expect(find.text('0.32145678'), findsOneWidget);

      // Cancel must NOT trigger a write call
      await tester.tap(find.text('إلغاء'));
      await tester.pumpAndSettle();

      expect(fakeSync.syncCalls, hasLength(1));
      expect(find.byType(CbeSyncPreviewDialog), findsNothing);
    });

    testWidgets('Manual-rate conflict disables Apply until explicitly confirmed', (tester) async {
      tester.view.physicalSize = const Size(1366, 768);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      late _FakeCbeSyncService fakeSync;

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            currentPermissionsProvider.overrideWith((_) async => const PermissionSet({'*'})),
            localeProvider.overrideWith((ref) {
              final n = LocaleNotifier();
              n.setLocale(const Locale('en'));
              return n;
            }),
            currenciesProvider.overrideWith((ref) => _TestCurrenciesNotifier(sampleCurrencies)),
            cbeRateSyncServiceProvider.overrideWith((ref) {
              fakeSync = _FakeCbeSyncService(
                ref,
                previewResult: _samplePreview(withConflict: true),
                commitResult: sampleCommit,
              );
              return fakeSync;
            }),
          ],
          child: MaterialApp(
            builder: (context, child) => AppLocalizationsProvider(
              locale: const Locale('en'),
              child: Directionality(
                textDirection: TextDirection.ltr,
                child: child!,
              ),
            ),
            home: const CurrenciesScreen(),
          ),
        ),
      );
      await tester.pumpAndSettle();

      await tester.tap(find.text('Sync CBE Rates'));
      await tester.pumpAndSettle();

      expect(find.byType(CbeSyncPreviewDialog), findsOneWidget);
      expect(find.text('54.12345'), findsOneWidget);
      expect(find.text('54.67891'), findsOneWidget);
      expect(find.textContaining('ahmed.ali'), findsOneWidget);

      // Checkbox starts unchecked; tapping Apply before checking does nothing
      final checkbox = tester.widget<CheckboxListTile>(find.byType(CheckboxListTile));
      expect(checkbox.value, isFalse);

      await tester.tap(find.text('Apply & Save Rates'));
      await tester.pumpAndSettle();
      expect(fakeSync.syncCalls, hasLength(1));

      // Check explicit confirmation and apply
      await tester.tap(find.byType(CheckboxListTile));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Apply & Save Rates'));
      await tester.pumpAndSettle();

      expect(fakeSync.syncCalls, hasLength(2));
      expect(fakeSync.syncCalls.last.dryRun, isFalse);
      expect(fakeSync.syncCalls.last.confirmOverwriteManual, isTrue);
      expect(find.byType(CbeSyncPreviewDialog), findsNothing);
    });

    testWidgets('409 stale preview shows coded error, single refresh button, refreshes, and commits with confirmOverwriteManual=true', (tester) async {
      tester.view.physicalSize = const Size(1366, 768);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      var refreshCount = 0;
      final commitConfirmFlags = <bool>[];
      CbeSyncResult? committed;

      await tester.pumpWidget(
        MaterialApp(
          builder: (context, child) => AppLocalizationsProvider(
            locale: const Locale('ar'),
            child: Directionality(
              textDirection: TextDirection.rtl,
              child: child!,
            ),
          ),
          home: Scaffold(
            body: Builder(
              builder: (context) => TextButton(
                onPressed: () async {
                  committed = await CbeSyncPreviewDialog.show(
                    context,
                    initialPreview: _samplePreview(withConflict: false, source: 'CBE_EXCEL'),
                    sourceTitle: 'معاينة استيراد ملف أسعار البنك المركزي',
                    filename: 'cbe_rates.xlsx',
                    onRefreshPreview: () async {
                      refreshCount += 1;
                      return _samplePreview(withConflict: true, source: 'CBE_EXCEL');
                    },
                    onCommit: ({required bool confirmOverwriteManual}) async {
                      commitConfirmFlags.add(confirmOverwriteManual);
                      if (commitConfirmFlags.length == 1) {
                        throw _dioError(
                          path: '/api/v1/currencies/import-cbe-excel',
                          statusCode: 409,
                          detail: {
                            'code': 'CBE_MANUAL_RATE_CONFLICT',
                            'message': 'يوجد أسعار صرف مُدخلة يدوياً لنفس التاريخ للعملات: EUR.',
                            'manual_conflict_codes': ['EUR'],
                          },
                        );
                      }
                      return sampleCommit;
                    },
                  );
                },
                child: const Text('OPEN_DIALOG'),
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      await tester.tap(find.text('OPEN_DIALOG'));
      await tester.pumpAndSettle();

      // First commit returns 409 -> dialog stays open, shows coded error, single Refresh Preview button (footer only)
      await tester.tap(find.text('اعتماد وحفظ الأسعار'));
      await tester.pumpAndSettle();

      expect(commitConfirmFlags, [false]);
      expect(find.textContaining('EUR'), findsWidgets);
      expect(find.textContaining('تغيرت البيانات بعد آخر معاينة'), findsOneWidget);
      expect(find.text('إعادة المعاينة'), findsOneWidget);

      // Apply stays blocked until refreshed
      await tester.tap(find.text('اعتماد وحفظ الأسعار'));
      await tester.pumpAndSettle();
      expect(commitConfirmFlags, [false]);

      // Refresh preview from the single footer button
      await tester.tap(find.text('إعادة المعاينة'));
      await tester.pumpAndSettle();

      expect(refreshCount, 1);
      expect(find.byType(CheckboxListTile), findsOneWidget);
      expect(tester.widget<CheckboxListTile>(find.byType(CheckboxListTile)).value, isFalse);

      // Confirm conflict overwrite and complete second commit with confirmOverwriteManual=true
      await tester.tap(find.byType(CheckboxListTile));
      await tester.pumpAndSettle();
      await tester.tap(find.text('اعتماد وحفظ الأسعار'));
      await tester.pumpAndSettle();

      expect(commitConfirmFlags, [false, true]);
      expect(committed?.syncedCount, 2);
      expect(find.byType(CbeSyncPreviewDialog), findsNothing);
    });

    testWidgets('Empty preview shows AppEmptyState and disables Apply', (tester) async {
      tester.view.physicalSize = const Size(1366, 768);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      var commitCount = 0;

      await tester.pumpWidget(
        MaterialApp(
          builder: (context, child) => AppLocalizationsProvider(
            locale: const Locale('en'),
            child: Directionality(
              textDirection: TextDirection.ltr,
              child: child!,
            ),
          ),
          home: Scaffold(
            body: CbeSyncPreviewDialog(
              initialPreview: const CbeSyncResult(
                status: 'PREVIEW',
                source: 'CBE_LIVE',
                rateBasis: 'SELL',
                effectiveDate: '2026-12-30',
                syncedCount: 0,
                dryRun: true,
                skippedCodes: [],
                preview: [],
                message: 'Empty preview',
              ),
              sourceTitle: 'Preview CBE Live Rate Sync',
              onRefreshPreview: () async => _samplePreview(withConflict: false),
              onCommit: ({required bool confirmOverwriteManual}) async {
                commitCount += 1;
                return sampleCommit;
              },
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(find.byType(AppEmptyState), findsOneWidget);
      await tester.tap(find.text('Apply & Save Rates'));
      await tester.pumpAndSettle();
      expect(commitCount, 0);
    });

    testWidgets('All-unchanged skip-only preview shows no-changes notice and disables Apply', (tester) async {
      tester.view.physicalSize = const Size(1366, 768);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      var commitCount = 0;

      await tester.pumpWidget(
        MaterialApp(
          builder: (context, child) => AppLocalizationsProvider(
            locale: const Locale('en'),
            child: Directionality(
              textDirection: TextDirection.ltr,
              child: child!,
            ),
          ),
          home: Scaffold(
            body: CbeSyncPreviewDialog(
              initialPreview: const CbeSyncResult(
                status: 'PREVIEW',
                source: 'CBE_LIVE',
                rateBasis: 'SELL',
                effectiveDate: '2026-12-30',
                syncedCount: 0,
                dryRun: true,
                skippedCodes: ['USD'],
                preview: [
                  CbePreviewRateItem(
                    currencyCode: 'USD',
                    currencyName: 'US Dollar',
                    effectiveDate: '2026-12-30',
                    oldCommercialRate: '50.1000',
                    newCommercialRate: '50.1000',
                    action: 'skip',
                  ),
                ],
                message: 'No changes',
              ),
              sourceTitle: 'Preview CBE Live Rate Sync',
              onRefreshPreview: () async => _samplePreview(withConflict: false),
              onCommit: ({required bool confirmOverwriteManual}) async {
                commitCount += 1;
                return sampleCommit;
              },
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      expect(
        find.text('No changes to save — all rates are unchanged or skipped'),
        findsOneWidget,
      );
      await tester.tap(find.text('Apply & Save Rates'));
      await tester.pumpAndSettle();
      expect(commitCount, 0);
    });

    testWidgets('Non-409 commit error keeps dialog open and allows immediate retry without refresh', (tester) async {
      tester.view.physicalSize = const Size(1366, 768);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      var commitCount = 0;
      CbeSyncResult? committed;

      await tester.pumpWidget(
        MaterialApp(
          builder: (context, child) => AppLocalizationsProvider(
            locale: const Locale('ar'),
            child: Directionality(
              textDirection: TextDirection.rtl,
              child: child!,
            ),
          ),
          home: Scaffold(
            body: Builder(
              builder: (context) => TextButton(
                onPressed: () async {
                  committed = await CbeSyncPreviewDialog.show(
                    context,
                    initialPreview: _samplePreview(withConflict: false),
                    sourceTitle: 'معاينة مزامنة أسعار البنك المركزي',
                    onRefreshPreview: () async => _samplePreview(withConflict: false),
                    onCommit: ({required bool confirmOverwriteManual}) async {
                      commitCount += 1;
                      if (commitCount == 1) {
                        throw _dioError(
                          path: '/api/v1/currencies/sync-cbe',
                          statusCode: 502,
                          detail: {
                            'code': 'CBE_FETCH_ERROR',
                            'message': 'تعذر الاتصال بخادم البنك المركزي مؤقتاً.',
                          },
                        );
                      }
                      return sampleCommit;
                    },
                  );
                },
                child: const Text('OPEN_DIALOG'),
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();
      await tester.tap(find.text('OPEN_DIALOG'));
      await tester.pumpAndSettle();

      await tester.tap(find.text('اعتماد وحفظ الأسعار'));
      await tester.pumpAndSettle();

      expect(commitCount, 1);
      expect(find.byType(CbeSyncPreviewDialog), findsOneWidget);
      expect(find.textContaining('تعذر الاتصال بخادم البنك المركزي مؤقتاً'), findsOneWidget);
      expect(find.textContaining('تغيرت البيانات بعد آخر معاينة'), findsNothing);

      // Immediate retry succeeds without requiring Refresh Preview
      await tester.tap(find.text('اعتماد وحفظ الأسعار'));
      await tester.pumpAndSettle();

      expect(commitCount, 2);
      expect(committed?.syncedCount, 2);
      expect(find.byType(CbeSyncPreviewDialog), findsNothing);
    });

    testWidgets('Excel import reuses bytes and filename across preview, refresh, and commit', (tester) async {
      tester.view.physicalSize = const Size(1366, 768);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      const sampleBytes = [80, 75, 3, 4, 42];
      const sampleName = 'cbe_daily_2026.xlsx';
      late _FakeCbeSyncService fakeSync;

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            currentPermissionsProvider.overrideWith((_) async => const PermissionSet({'*'})),
            currenciesProvider.overrideWith((ref) => _TestCurrenciesNotifier(sampleCurrencies)),
            cbeRateSyncServiceProvider.overrideWith((ref) {
              fakeSync = _FakeCbeSyncService(
                ref,
                previewResult: _samplePreview(withConflict: false, source: 'CBE_EXCEL'),
                commitResult: const CbeSyncResult(
                  status: 'SUCCESS',
                  source: 'CBE_EXCEL',
                  rateBasis: 'SELL',
                  effectiveDate: '2026-12-30',
                  syncedCount: 2,
                  dryRun: false,
                  skippedCodes: [],
                  message: 'Imported',
                ),
              );
              return fakeSync;
            }),
          ],
          child: MaterialApp(
            builder: (context, child) => AppLocalizationsProvider(
              locale: const Locale('en'),
              child: Directionality(
                textDirection: TextDirection.ltr,
                child: child!,
              ),
            ),
            home: Scaffold(
              body: Consumer(
                builder: (context, ref, _) => TextButton(
                  onPressed: () => CbeSyncActions.runExcelImport(
                    context: context,
                    ref: ref,
                    setLoading: (_) {},
                    pickFile: () async => (bytes: sampleBytes, filename: sampleName),
                  ),
                  child: const Text('TRIGGER_EXCEL'),
                ),
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      await tester.tap(find.text('TRIGGER_EXCEL'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Refresh Preview'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Apply & Save Rates'));
      await tester.pumpAndSettle();

      expect(fakeSync.excelCalls, hasLength(3));
      for (final call in fakeSync.excelCalls) {
        expect(call.bytes, sampleBytes);
        expect(call.filename, sampleName);
      }
      expect(fakeSync.excelCalls[0].dryRun, isTrue);
      expect(fakeSync.excelCalls[1].dryRun, isTrue);
      expect(fakeSync.excelCalls[2].dryRun, isFalse);
      expect(fakeSync.excelCalls[2].confirmOverwriteManual, isFalse);
    });

    testWidgets('CBE missing-date error is surfaced clearly via ApiErrorText', (tester) async {
      tester.view.physicalSize = const Size(1366, 768);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      late _FakeCbeSyncService fakeSync;

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            currentPermissionsProvider.overrideWith((_) async => const PermissionSet({'*'})),
            localeProvider.overrideWith((ref) {
              final n = LocaleNotifier();
              n.setLocale(const Locale('ar'));
              return n;
            }),
            currenciesProvider.overrideWith((ref) => _TestCurrenciesNotifier(sampleCurrencies)),
            cbeRateSyncServiceProvider.overrideWith((ref) {
              fakeSync = _FakeCbeSyncService(
                ref,
                previewResult: _samplePreview(withConflict: false),
                commitResult: sampleCommit,
              );
              fakeSync.previewError = _dioError(
                path: '/api/v1/currencies/sync-cbe',
                statusCode: 502,
                detail: {
                  'code': 'CBE_EFFECTIVE_DATE_MISSING',
                  'message': 'تعذر تحديد تاريخ السريان من بيانات البنك المركزي.',
                },
              );
              return fakeSync;
            }),
          ],
          child: MaterialApp(
            builder: (context, child) => AppLocalizationsProvider(
              locale: const Locale('ar'),
              child: Directionality(
                textDirection: TextDirection.rtl,
                child: child!,
              ),
            ),
            home: const CurrenciesScreen(),
          ),
        ),
      );
      await tester.pumpAndSettle();

      await tester.tap(find.text('تحديث من البنك المركزي'));
      await tester.pumpAndSettle();

      expect(fakeSync.syncCalls, hasLength(1));
      expect(fakeSync.syncCalls.first.dryRun, isTrue);
      expect(find.byType(CbeSyncPreviewDialog), findsNothing);
      expect(
        find.textContaining('تعذر تحديد تاريخ السريان من بيانات البنك المركزي'),
        findsOneWidget,
      );
    });

    testWidgets('CurrencyRateUpdateDialog locks customs rate to sell rate by default', (tester) async {
      tester.view.physicalSize = const Size(1366, 768);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            currenciesProvider.overrideWith((ref) => _TestCurrenciesNotifier(sampleCurrencies)),
          ],
          child: const MaterialApp(
            home: AppLocalizationsProvider(
              locale: Locale('ar'),
              child: Directionality(
                textDirection: TextDirection.rtl,
                child: Scaffold(
                  body: CurrencyRateUpdateDialog(preSelectedCurrencyId: 2),
                ),
              ),
            ),
          ),
        ),
      );
      await tester.pumpAndSettle();

      final fields = find.byType(TextFormField);
      expect(fields, findsNWidgets(2));

      await tester.enterText(fields.at(0), '53.6246');
      await tester.pump();

      final customsField = tester.widget<TextFormField>(fields.at(1));
      expect(customsField.controller?.text, '53.6246');

      await tester.tap(find.byType(CheckboxListTile));
      await tester.pump();
      await tester.enterText(fields.at(1), '54.0000');
      await tester.pump();
      expect(tester.widget<TextFormField>(fields.at(1)).controller?.text, '54.0000');
    });
  });
}
