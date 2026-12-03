import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/api_error_text.dart';
import 'package:frontend/core/localization/app_locales.dart';
import 'package:frontend/core/localization/app_localizations_ar.dart';
import 'package:frontend/core/localization/app_localizations_en.dart';
import 'package:frontend/core/localization/system_messages/system_message_catalog_ar.dart';
import 'package:frontend/core/localization/system_messages/system_message_catalog_en.dart';
import 'package:frontend/core/widgets/concurrency_conflict_dialog.dart';
import 'package:frontend/features/currencies/models/currency_model.dart';
import 'package:frontend/features/currencies/providers/currencies_provider.dart';
import 'package:frontend/features/currencies/widgets/currency_form_dialog.dart';
import 'package:frontend/features/currencies/widgets/currency_rate_update_dialog.dart';
import 'package:frontend/features/financial_settlement/models/financial_settlement_model.dart';
import 'package:frontend/features/import_files/models/import_file_model.dart';
import 'package:frontend/features/logistics_invoices/models/logistics_invoice_models.dart';

import 'helpers/localized_app.dart';

DioException _conflict409Error({
  String table = 'currencies',
  dynamic recordId = 42,
  int clientVersion = 1,
  int serverVersion = 2,
  String? updatedBy = 'other_user',
  String? updatedAt = '2026-12-03T10:00:00Z',
}) {
  final reqOpts = RequestOptions(path: '/api/v1/$table/$recordId');
  return DioException(
    requestOptions: reqOpts,
    type: DioExceptionType.badResponse,
    response: Response(
      requestOptions: reqOpts,
      statusCode: 409,
      data: {
        'detail': {
          'code': ApiErrorCode.recordVersionConflict,
          'message': 'Record modified by another user',
          'table': table,
          'record_id': recordId,
          'client_version': clientVersion,
          'server_version': serverVersion,
          if (updatedBy != null) 'last_updated_by': updatedBy,
          if (updatedAt != null) 'last_updated_at': updatedAt,
        },
      },
    ),
  );
}

class _ConflictCurrenciesNotifier extends StateNotifier<AsyncValue<List<CurrencyModel>>>
    implements CurrenciesNotifier {
  _ConflictCurrenciesNotifier(List<CurrencyModel> data)
      : super(AsyncValue.data(data));

  int fetchCount = 0;
  int historyFetchCount = 0;
  Map<String, dynamic>? lastUpdatePayload;
  Map<String, dynamic>? lastReplaceRatePayload;
  CurrencyModel? historyResult;

  @override
  Future<void> fetchCurrencies({bool includeInactive = true, String? search}) async {
    fetchCount++;
  }

  @override
  Future<CurrencyModel?> fetchCurrencyHistory(int currencyId) async {
    historyFetchCount++;
    return historyResult;
  }

  @override
  Future<bool> updateCurrency(int id, Map<String, dynamic> data) async {
    lastUpdatePayload = Map<String, dynamic>.from(data);
    throw _conflict409Error(
      table: 'currencies',
      recordId: id,
      clientVersion: (data['version'] as num?)?.toInt() ?? 1,
      serverVersion: 2,
      updatedBy: 'sara',
    );
  }

  @override
  Future<bool> addExchangeRate(ExchangeRateModel rate, {bool replace = false}) async {
    if (!replace) {
      final reqOpts = RequestOptions(path: '/api/v1/currencies/rates');
      throw DioException(
        requestOptions: reqOpts,
        type: DioExceptionType.badResponse,
        response: Response(
          requestOptions: reqOpts,
          statusCode: 409,
          data: {
            'detail': {'code': ApiErrorCode.currencyRateExists, 'message': 'Rate already exists'},
          },
        ),
      );
    }
    lastReplaceRatePayload = rate.toJson();
    throw _conflict409Error(
      table: 'exchange_rates',
      recordId: rate.rateId ?? rate.currencyId,
      clientVersion: rate.version,
      serverVersion: rate.version + 1,
      updatedBy: 'cbe_sync',
    );
  }

  @override
  dynamic noSuchMethod(Invocation invocation) => super.noSuchMethod(invocation);
}

void main() {
  group('Optimistic Locking 409 models & localization', () {
    test('models parse version with default 1 for legacy rows and serialize version', () {
      final legacyFile = ImportFileModel.fromJson({
        'import_file_id': 1,
        'import_file_code': 'IMP-1',
        'company_name': 'Co',
        'supplier_name': 'Sup',
        'current_module': 'M',
        'current_stage': 'S',
        'next_action': 'N',
        'created_at': '2026-12-01',
        'updated_at': '2026-12-01',
      });
      expect(legacyFile.version, 1);
      expect(legacyFile.toJson()['version'], 1);

      final vFile = ImportFileModel.fromJson({
        'import_file_id': 1,
        'import_file_code': 'IMP-1',
        'version': 4,
        'company_name': 'Co',
        'supplier_name': 'Sup',
        'current_module': 'M',
        'current_stage': 'S',
        'next_action': 'N',
        'created_at': '2026-12-01',
        'updated_at': '2026-12-01',
      });
      expect(vFile.version, 4);
      expect(vFile.toJson()['version'], 4);

      final fs = LandedCostSettlementModel.fromJson({
        'settlement_id': 10,
        'settlement_code': 'FS-10',
        'import_file_id': 1,
        'version': 3,
      });
      expect(fs.version, 3);
      expect(fs.toJson()['version'], 3);

      final inv = LogisticsInvoiceModel.fromJson({
        'invoice_id': 5,
        'invoice_code': 'LSI-5',
        'version': 2,
      });
      expect(inv.version, 2);
      expect(inv.toJson()['version'], 2);

      final curr = CurrencyModel.fromJson({
        'currency_id': 2,
        'currency_code': 'USD',
        'currency_name': 'US Dollar',
        'currency_symbol': '\$',
        'version': 5,
      });
      expect(curr.version, 5);
      expect(curr.toJson()['version'], 5);

      final rate = ExchangeRateModel.fromJson({
        'rate_id': 9,
        'currency_id': 2,
        'commercial_rate': 50.0,
        'customs_rate': 50.0,
        'effective_date': '2026-12-01',
        'version': 7,
      });
      expect(rate.version, 7);
      expect(rate.toJson()['version'], 7);
    });

    test('ApiErrorText renders RECORD_VERSION_CONFLICT in Arabic and English', () {
      final err = _conflict409Error();
      const ar = AppLocalizationsAr();
      const en = AppLocalizationsEn();

      expect(ApiErrorText.of(ar, err), systemMessageCatalogAr['RECORD_VERSION_CONFLICT']!['note']);
      expect(ApiErrorText.of(en, err), systemMessageCatalogEn['RECORD_VERSION_CONFLICT']!['note']);
      expect(ConcurrencyConflictDialog.isVersionConflict(err), isTrue);

      final nonConflict409 = DioException(
        requestOptions: RequestOptions(path: '/api/v1/currencies/rates'),
        type: DioExceptionType.badResponse,
        response: Response(
          requestOptions: RequestOptions(path: '/api/v1/currencies/rates'),
          statusCode: 409,
          data: {
            'detail': {'code': ApiErrorCode.currencyRateExists, 'message': 'Rate already exists'},
          },
        ),
      );
      expect(ConcurrencyConflictDialog.isVersionConflict(nonConflict409), isFalse);
    });
  });

  group('Optimistic Locking 409 UI & reload flow', () {
    testWidgets('CurrencyFormDialog sends version, displays localized 409 dialog, and reloads on Discard & Reload',
        (tester) async {
      tester.view.physicalSize = const Size(1280, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final currency = CurrencyModel(
        currencyId: 7,
        currencyCode: 'EUR',
        currencyName: 'Euro',
        currencySymbol: '€',
        version: 1,
      );
      final notifier = _ConflictCurrenciesNotifier([currency]);

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            currenciesProvider.overrideWith((ref) => notifier),
          ],
          child: localizedApp(
            locale: AppLocales.english,
            home: Builder(
              builder: (context) => Scaffold(
                body: Center(
                  child: ElevatedButton(
                    onPressed: () => CurrencyFormDialog.show(context, currency: currency),
                    child: const Text('Open Edit'),
                  ),
                ),
              ),
            ),
          ),
        ),
      );

      await tester.tap(find.text('Open Edit'));
      await tester.pumpAndSettle();

      // Submit edit -> sends version: 1 and receives 409 conflict
      const l10n = AppLocalizationsEn();
      await tester.tap(find.text(l10n.saveChangesSubmitBtn));
      await tester.pumpAndSettle();

      expect(notifier.lastUpdatePayload?['version'], 1);
      expect(find.byType(ConcurrencyConflictDialog), findsOneWidget);
      expect(find.text(systemMessageCatalogEn['RECORD_VERSION_CONFLICT']!['note']!), findsOneWidget);
      expect(find.textContaining('v2'), findsOneWidget);
      expect(find.textContaining('v1'), findsOneWidget);

      // Click Discard & Reload -> triggers fetchCurrencies() and closes edit dialog
      await tester.tap(find.text('Discard & Reload'));
      await tester.pumpAndSettle();

      expect(notifier.fetchCount, 1);
      expect(find.byType(ConcurrencyConflictDialog), findsNothing);
      expect(find.byType(CurrencyFormDialog), findsNothing);
    });

    testWidgets('ConcurrencyConflictDialog displays N/A for null updatedAt in English', (tester) async {
      tester.view.physicalSize = const Size(1280, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      await tester.pumpWidget(
        localizedApp(
          locale: AppLocales.english,
          home: Builder(
            builder: (context) => Scaffold(
              body: ElevatedButton(
                onPressed: () => ConcurrencyConflictDialog.showFromError(
                  context,
                  _conflict409Error(updatedAt: null),
                ),
                child: const Text('Show Conflict'),
              ),
            ),
          ),
        ),
      );

      await tester.tap(find.text('Show Conflict'));
      await tester.pumpAndSettle();

      expect(find.byType(ConcurrencyConflictDialog), findsOneWidget);
      expect(find.textContaining('N/A'), findsOneWidget);
      expect(find.textContaining('غير محدد'), findsNothing);
    });

    testWidgets('CurrencyRateUpdateDialog fetches history for replace version and handles 409 conflict',
        (tester) async {
      tester.view.physicalSize = const Size(1280, 900);
      tester.view.devicePixelRatio = 1.0;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);

      final todayStr = DateTime.now().toIso8601String().split('T').first;
      final listCurrency = CurrencyModel(
        currencyId: 7,
        currencyCode: 'EUR',
        currencyName: 'Euro',
        currencySymbol: '€',
        version: 2,
        exchangeRates: null,
      );
      final notifier = _ConflictCurrenciesNotifier([listCurrency])
        ..historyResult = CurrencyModel(
          currencyId: 7,
          currencyCode: 'EUR',
          currencyName: 'Euro',
          currencySymbol: '€',
          version: 2,
          exchangeRates: [
            ExchangeRateModel(
              rateId: 99,
              currencyId: 7,
              commercialRate: 52.0,
              customsRate: 52.0,
              effectiveDate: todayStr,
              isActive: true,
              version: 3,
            ),
          ],
        );

      await tester.pumpWidget(
        ProviderScope(
          overrides: [
            currenciesProvider.overrideWith((ref) => notifier),
          ],
          child: localizedApp(
            locale: AppLocales.english,
            home: Builder(
              builder: (context) => Scaffold(
                body: Center(
                  child: ElevatedButton(
                    onPressed: () => CurrencyRateUpdateDialog.show(
                      context,
                      preSelectedCurrencyId: 7,
                    ),
                    child: const Text('Update Rate'),
                  ),
                ),
              ),
            ),
          ),
        ),
      );

      await tester.tap(find.text('Update Rate'));
      await tester.pumpAndSettle();

      const l10n = AppLocalizationsEn();
      await tester.enterText(find.byType(TextFormField).first, '53.25');
      await tester.tap(find.text(l10n.saveRateSubmitBtn));
      await tester.pumpAndSettle();

      // First call throws CURRENCY_RATE_EXISTS -> confirmation dialog appears
      expect(find.text(l10n.confirm), findsOneWidget);
      await tester.tap(find.text(l10n.confirm));
      await tester.pumpAndSettle();

      // Should have fetched history and sent version: 3 on replace=true -> 409 dialog appears
      expect(notifier.historyFetchCount, 1);
      expect(notifier.lastReplaceRatePayload?['version'], 3);
      expect(find.byType(ConcurrencyConflictDialog), findsOneWidget);
      expect(find.textContaining('v4'), findsOneWidget);
      expect(find.textContaining('v3'), findsOneWidget);

      await tester.tap(find.text('Discard & Reload'));
      await tester.pumpAndSettle();

      expect(notifier.fetchCount, 1);
      expect(find.byType(ConcurrencyConflictDialog), findsNothing);
      expect(find.byType(CurrencyRateUpdateDialog), findsNothing);
    });
  });
}
