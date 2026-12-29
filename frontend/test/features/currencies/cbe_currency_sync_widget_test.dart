import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/localization/locale_provider.dart';
import 'package:frontend/features/auth/providers/current_permissions_provider.dart';
import 'package:frontend/features/currencies/models/currency_model.dart';
import 'package:frontend/features/currencies/providers/currencies_provider.dart';
import 'package:frontend/features/currencies/screens/currencies_screen.dart';
import 'package:frontend/features/currencies/widgets/currency_rate_update_dialog.dart';

class _TestCurrenciesNotifier extends CurrenciesNotifier {
  _TestCurrenciesNotifier(List<CurrencyModel> initial) : super(Dio()) {
    state = AsyncValue.data(initial);
  }

  @override
  Future<void> fetchCurrencies({bool includeInactive = true, String? search}) async {}
}

class _FakeCbeSyncService extends CbeRateSyncService {
  int syncCalls = 0;

  _FakeCbeSyncService(super.ref);

  @override
  Future<CbeSyncResult> syncFromCbe({bool createMissing = false}) async {
    syncCalls += 1;
    return const CbeSyncResult(
      status: 'SUCCESS',
      source: 'CBE_LIVE',
      rateBasis: 'SELL',
      effectiveDate: '2026-11-11',
      syncedCount: 2,
      skippedCodes: [],
      message: 'Synced',
    );
  }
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
      currencySymbol: '\$',
      isBaseCurrency: false,
      decimalPlaces: 2,
      latestCommercialRate: 53.6246,
      latestCustomsRate: 53.6246,
    ),
  ];

  test('CbeSyncResult.fromJson parses CBE sync payload', () {
    final result = CbeSyncResult.fromJson({
      'status': 'SUCCESS',
      'source': 'CBE_EXCEL',
      'rate_basis': 'SELL',
      'effective_date': '2026-03-12',
      'synced_count': 3,
      'skipped_codes': ['DKK'],
      'message': 'ok',
    });
    expect(result.status, 'SUCCESS');
    expect(result.source, 'CBE_EXCEL');
    expect(result.rateBasis, 'SELL');
    expect(result.effectiveDate, '2026-03-12');
    expect(result.syncedCount, 3);
    expect(result.skippedCodes, ['DKK']);
  });

  testWidgets('CurrenciesScreen shows 3-way CBE controls and triggers auto-sync', (tester) async {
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
            fakeSync = _FakeCbeSyncService(ref);
            return fakeSync;
          }),
        ],
        child: const MaterialApp(
          home: AppLocalizationsProvider(
            locale: Locale('ar'),
            child: Directionality(
              textDirection: TextDirection.rtl,
              child: CurrenciesScreen(),
            ),
          ),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('تحديث من البنك المركزي'), findsOneWidget);
    expect(find.text('رفع إكسل البنك المركزي'), findsOneWidget);
    expect(find.text('تحديث أسعار الصرف'), findsOneWidget);
    expect(find.text('إضافة عملة جديدة'), findsOneWidget);

    await tester.tap(find.text('تحديث من البنك المركزي'));
    await tester.pumpAndSettle();

    expect(fakeSync.syncCalls, 1);
    expect(find.textContaining('2'), findsWidgets);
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

    // Uncheck lock and verify customs field can be edited independently
    await tester.tap(find.byType(CheckboxListTile));
    await tester.pump();
    await tester.enterText(fields.at(1), '54.0000');
    await tester.pump();
    expect(tester.widget<TextFormField>(fields.at(1)).controller?.text, '54.0000');
  });
}
