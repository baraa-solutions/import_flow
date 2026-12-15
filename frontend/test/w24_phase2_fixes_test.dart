import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter/material.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:frontend/core/localization/app_localizations.dart';
import 'package:frontend/core/localization/locale_provider.dart';
import 'package:frontend/core/network/api_client.dart';
import 'package:frontend/features/cargo_insurance/models/cargo_insurance_model.dart';
import 'package:frontend/features/cargo_insurance/providers/cargo_insurance_provider.dart';
import 'package:frontend/features/cargo_insurance/widgets/insurance_defer_activate_dialog.dart';
import 'package:frontend/features/currencies/models/currency_model.dart';
import 'package:frontend/features/currencies/providers/currencies_provider.dart';
import 'package:frontend/features/external_service_providers/models/partner_model.dart';
import 'package:frontend/features/external_service_providers/providers/partners_provider.dart';
import 'package:frontend/features/import_files/models/import_file_model.dart';
import 'package:frontend/features/import_files/providers/import_files_provider.dart';

class _MockAdapter implements HttpClientAdapter {
  final ResponseBody Function(RequestOptions options) handler;

  _MockAdapter(this.handler);

  @override
  Future<ResponseBody> fetch(
    RequestOptions options,
    Stream<Uint8List>? requestStream,
    Future<void>? cancelFuture,
  ) async =>
      handler(options);

  @override
  void close({bool force = false}) {}
}

class _FakeInsuranceNotifier extends CargoInsuranceNotifier {
  _FakeInsuranceNotifier(super.dio) {
    state = const AsyncValue.data(<CargoInsuranceModel>[]);
  }

  @override
  Future<void> fetchCertificates({int? importFileId, String? status, String? search}) async {}
}

class _StubImportFiles extends StateNotifier<AsyncValue<List<ImportFileModel>>> implements ImportFilesNotifier {
  _StubImportFiles() : super(const AsyncValue.data([]));
  @override
  dynamic noSuchMethod(Invocation i) => Future<void>.value();
}

class _StubPartners extends StateNotifier<AsyncValue<List<PartnerModel>>> implements PartnersNotifier {
  _StubPartners() : super(const AsyncValue.data([]));
  @override
  dynamic noSuchMethod(Invocation i) => Future<void>.value();
}

class _StubCurrencies extends StateNotifier<AsyncValue<List<CurrencyModel>>> implements CurrenciesNotifier {
  _StubCurrencies() : super(const AsyncValue.data([]));
  @override
  dynamic noSuchMethod(Invocation i) => Future<void>.value();
}

class _StubLocale extends LocaleNotifier {
  _StubLocale(Locale initial) {
    state = initial;
  }
}

void main() {
  testWidgets('Defer dialog rejects missing import_file_id locally in AR & EN without API call', (tester) async {
    tester.view.physicalSize = const Size(1440, 1000);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(() => tester.view.resetPhysicalSize());

    var deferCalls = 0;
    final dio = Dio();
    dio.httpClientAdapter = _MockAdapter((opts) {
      if (opts.path.contains('/defer')) deferCalls++;
      return ResponseBody.fromString(jsonEncode({}), 200);
    });

    Widget buildHost(Locale locale) {
      return ProviderScope(
        key: UniqueKey(),
        overrides: [
          dioProvider.overrideWithValue(dio),
          cargoInsuranceProvider.overrideWith((_) => _FakeInsuranceNotifier(dio)),
          importFilesProvider.overrideWith((_) => _StubImportFiles()),
          partnersProvider.overrideWith((_) => _StubPartners()),
          currenciesProvider.overrideWith((_) => _StubCurrencies()),
          localeProvider.overrideWith((_) => _StubLocale(locale)),
        ],
        child: AppLocalizationsProvider(
          locale: locale,
          child: MaterialApp(
            locale: locale,
            localizationsDelegates: const [
              GlobalMaterialLocalizations.delegate,
              GlobalWidgetsLocalizations.delegate,
              GlobalCupertinoLocalizations.delegate,
            ],
            supportedLocales: const [Locale('ar'), Locale('en')],
            home: Scaffold(
              body: Builder(
                builder: (ctx) => ElevatedButton(
                  key: const Key('openNewDeferDialogBtn'),
                  onPressed: () => InsuranceDeferActivateDialog.show(ctx, isActivate: false),
                  child: const Text('open'),
                ),
              ),
            ),
          ),
        ),
      );
    }

    // 1) Arabic RTL
    await tester.pumpWidget(buildHost(const Locale('ar')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('openNewDeferDialogBtn')));
    await tester.pumpAndSettle();

    await tester.enterText(find.byKey(const Key('deferredInsurerNameField')), 'شركة مصر للتأمين');
    await tester.enterText(find.byKey(const Key('deferredPremiumField')), '500');
    await tester.tap(find.byKey(const Key('confirmDeferInsuranceBtn')));
    await tester.pumpAndSettle();

    expect(deferCalls, 0);
    expect(find.textContaining('ملف الشحنة مطلوب'), findsWidgets);

    // 2) English LTR
    await tester.pumpWidget(buildHost(const Locale('en')));
    await tester.pumpAndSettle();
    await tester.tap(find.byKey(const Key('openNewDeferDialogBtn')));
    await tester.pumpAndSettle();

    await tester.enterText(find.byKey(const Key('deferredInsurerNameField')), 'Misr Insurance');
    await tester.enterText(find.byKey(const Key('deferredPremiumField')), '500');
    await tester.tap(find.byKey(const Key('confirmDeferInsuranceBtn')));
    await tester.pumpAndSettle();

    expect(deferCalls, 0);
    expect(find.textContaining('Import file is required'), findsWidgets);
  });
}
